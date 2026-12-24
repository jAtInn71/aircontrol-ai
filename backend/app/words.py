"""Whole-word signs: movement of one or two hands, relative to the face."""
from dataclasses import dataclass
from math import dist, hypot

import numpy as np

from .gestures import MIDDLE_MCP, WRIST, Point

FRAMES = 24  # every sign is resampled to this length
BAND = 6  # how far two signs may drift apart in speed, in frames
SHAPE_POINTS = [4, 8, 12, 16, 20, 5, 17]  # fingertips and both ends of the knuckles
HAND = 2 + 2 * len(SHAPE_POINTS)  # numbers for each hand
ABSENT = 2.5  # distance between "hand used" and "hand not used"

HANDS_DOWN = 0.3  # seconds without hands that end a sign
MIN_SIGN, MAX_SIGN = 0.35, 5.0  # seconds

MIN_EXAMPLES = 3
TARGET_EXAMPLES = 5
MAX_EXAMPLES = 12
MIN_LIMIT = 0.7  # distance always accepted as the same sign
CLEAR = 0.85  # the best word must be this much closer than the second


@dataclass
class Face:
    x: float
    y: float
    width: float


@dataclass
class Frame:
    time: float
    hands: list[list[float] | None]  # [left of picture, right of picture]


def hand_numbers(p: list[Point], face: Face) -> list[float]:
    palm = max(dist(p[WRIST], p[MIDDLE_MCP]), 1e-6)
    x, y = p[WRIST]
    place = [(x - face.x) / face.width, (y - face.y) / face.width]
    return place + [v for i in SHAPE_POINTS for v in ((p[i][0] - x) / palm, (p[i][1] - y) / palm)]


class HandTracker:
    """Gives each hand a fixed place in the data, even when hands come and go."""

    def __init__(self) -> None:
        self.last: list[tuple[float, Point] | None] = [None, None]

    def assign(
        self, hands: list[list[Point]], labels: list[str], now: float
    ) -> list[list[Point] | None]:
        if len(hands) == 2:  # the same hand is sometimes found twice
            palm = dist(hands[0][WRIST], hands[0][MIDDLE_MCP])
            apart = sum(dist(a, b) for a, b in zip(*hands)) / len(hands[0])
            if apart < 0.15 * palm:  # truly on top of each other, not just touching
                hands, labels = hands[:1], labels[:1]
        known = [t[1] if t and now - t[0] < 0.5 else None for t in self.last]
        slots: list[list[Point] | None] = [None, None]

        def cost(hand: int, slot: int) -> float:
            return dist(hands[hand][WRIST], known[slot]) if known[slot] else 0.0

        if len(hands) == 1:
            seen = [s for s in (0, 1) if known[s]]
            if seen:
                slot = min(seen, key=lambda s: cost(0, s))
            else:
                slot = 0 if labels[0] == "Left" else 1
            slots[slot] = hands[0]
        elif len(hands) == 2:
            if any(known):
                straight = cost(0, 0) + cost(1, 1)
                swapped = cost(0, 1) + cost(1, 0)
                order = (0, 1) if straight <= swapped else (1, 0)
            else:
                order = (0, 1) if hands[0][WRIST][0] <= hands[1][WRIST][0] else (1, 0)
            slots[0], slots[1] = hands[order[0]], hands[order[1]]
        for s in (0, 1):
            if slots[s]:
                self.last[s] = (now, slots[s][WRIST])
        return slots


class Segmenter:
    """Cuts the video into signs: a sign lasts from hands up to hands down."""

    def __init__(self) -> None:
        self.frames: list[Frame] = []
        self.too_long = False

    @property
    def signing(self) -> bool:
        return bool(self.frames)

    def update(self, hands: list[list[float] | None], now: float) -> list[Frame] | None:
        if any(hands):
            self.frames.append(Frame(now, hands))
            if now - self.frames[0].time > MAX_SIGN:
                self.too_long = True
                self.frames = self.frames[-1:]
            return None
        if not self.frames or now - self.frames[-1].time < HANDS_DOWN:
            return None
        done, self.frames = self.frames, []
        too_long, self.too_long = self.too_long, False
        if too_long or done[-1].time - done[0].time < MIN_SIGN or len(done) < 6:
            return None
        return done


def to_sequence(frames: list[Frame]) -> np.ndarray:
    """FRAMES x (used flag + numbers) for both hands, with short gaps filled in."""
    times = np.array([f.time for f in frames])
    steps = np.linspace(times[0], times[-1], FRAMES)
    parts = []
    for slot in (0, 1):
        seen = [i for i, f in enumerate(frames) if f.hands[slot]]
        block = np.zeros((FRAMES, HAND + 1))
        if len(seen) >= max(4, 0.3 * len(frames)):
            rows = np.array([frames[i].hands[slot] for i in seen])
            block[:, 0] = ABSENT
            for k in range(HAND):
                block[:, k + 1] = np.interp(steps, times[seen], rows[:, k])
        parts.append(block)
    return np.round(np.hstack(parts), 3)


def distances(sequence: np.ndarray, examples: np.ndarray) -> np.ndarray:
    """Dynamic time warping against all examples at once: speed may differ, order may not."""
    # Average over the measurements of a hand, so two-handed signs are not "further apart".
    cost = np.sqrt(((sequence[None, :, None] - examples[:, None]) ** 2).sum(axis=3) / 4)
    count = len(examples)
    total = np.full((count, FRAMES + 1, FRAMES + 1), np.inf)
    total[:, 0, 0] = 0
    for i in range(1, FRAMES + 1):
        for j in range(max(1, i - BAND), min(FRAMES, i + BAND) + 1):
            before = np.minimum(
                np.minimum(total[:, i - 1, j], total[:, i, j - 1]), total[:, i - 1, j - 1]
            )
            total[:, i, j] = cost[:, i - 1, j - 1] + before
    return total[:, FRAMES, FRAMES] / FRAMES


class WordModel:
    """Remembers examples of each word and finds the most similar one."""

    def __init__(self, examples: list[tuple[str, list]] = ()):
        self.words: list[str] = []
        self.data = np.zeros((0, FRAMES, 2 * (HAND + 1)))
        self.between = np.zeros((0, 0))  # distances between all examples
        for word, sequence in examples:
            self.add(word, np.asarray(sequence, dtype=float))

    def add(self, word: str, sequence: np.ndarray) -> None:
        size = len(self.words)
        row = distances(sequence, self.data) if size else np.zeros(0)
        between = np.zeros((size + 1, size + 1))
        between[:size, :size] = self.between
        between[size, :size] = between[:size, size] = row
        self.between = between
        self.data = np.concatenate([self.data, sequence[None]])
        self.words = [*self.words, word]

    def without(self, word: str) -> "WordModel":
        keep = [i for i, w in enumerate(self.words) if w != word]
        model = WordModel()
        model.words = [self.words[i] for i in keep]
        model.data = self.data[keep]
        model.between = self.between[np.ix_(keep, keep)]
        return model

    def counts(self) -> dict[str, int]:
        return {w: self.words.count(w) for w in sorted(set(self.words))}

    def _limit(self, rows: list[int]) -> float:
        inside = self.between[np.ix_(rows, rows)] + np.diag([np.inf] * len(rows))
        return max(1.8 * float(np.median(inside.min(axis=1))), MIN_LIMIT)

    def _choose(self, near: np.ndarray, use: list[int]) -> tuple[str | None, list[str]]:
        groups: dict[str, list[int]] = {}
        for i in use:
            groups.setdefault(self.words[i], []).append(i)
        ranked = []
        for word, rows in groups.items():
            if len(rows) >= MIN_EXAMPLES - 1:
                ranked.append((float(np.sort(near[rows])[:2].mean()), word))
        if not ranked:
            return None, []
        ranked.sort()
        best, word = ranked[0]
        guesses = [w for _, w in ranked[:3]]
        clear = len(ranked) == 1 or best < CLEAR * ranked[1][0]
        return (word if clear and best <= self._limit(groups[word]) else None), guesses

    def predict(self, sequence: np.ndarray) -> tuple[str | None, list[str]]:
        """Returns the word (None when unsure) and the closest words, best first."""
        counts = self.counts()
        use = [i for i, w in enumerate(self.words) if counts[w] >= MIN_EXAMPLES]
        return self._choose(distances(sequence, self.data), use) if use else (None, [])

    def evaluate(self) -> dict:
        """Tests every example against all the others."""
        right: dict[str, int] = {}
        mixed: dict[str, list[str]] = {}
        everything = list(range(len(self.words)))
        counts = self.counts()
        for i, word in enumerate(self.words):
            if counts[word] < MIN_EXAMPLES:
                continue
            found, guesses = self._choose(self.between[i], [j for j in everything if j != i])
            right[word] = right.get(word, 0) + (found == word)
            if found != word:
                mixed.setdefault(word, []).extend(g for g in guesses[:2] if g != word)
        accuracy = {w: n / counts[w] for w, n in right.items()}
        confused = [
            [w, max(set(others), key=others.count)]
            for w, others in mixed.items()
            if others and accuracy[w] < 0.8
        ]
        return {"accuracy": accuracy, "confused": confused}


class WordReader:
    """Camera-side state: follows hands and face, and collects or recognises signs."""

    def __init__(self) -> None:
        self.tracker = HandTracker()
        self.segmenter = Segmenter()
        self.face: Face | None = None
        self.face_at = 0.0

    def update(
        self, hands: list[list[Point]], labels: list[str], face: Face | None, now: float
    ) -> np.ndarray | None:
        """Returns a finished sign, or None while nothing is complete."""
        if face:
            self.face_at = now
            if self.face and hypot(face.x - self.face.x, face.y - self.face.y) < self.face.width:
                for key in ("x", "y", "width"):  # steady the face, hands often cover it
                    setattr(self.face, key, getattr(self.face, key) * 0.8 + getattr(face, key) * 0.2)
            else:
                self.face = face
        if not self.face:
            return None
        slots = self.tracker.assign(hands, labels, now)
        numbers = [hand_numbers(p, self.face) if p else None for p in slots]
        frames = self.segmenter.update(numbers, now)
        return to_sequence(frames) if frames else None

    def face_visible(self, now: float) -> bool:
        return self.face is not None and now - self.face_at < 3
