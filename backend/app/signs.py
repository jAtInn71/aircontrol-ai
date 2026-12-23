"""Finger-spelling: learns letters from the user's own recordings and turns signs into text."""
from collections import deque

import numpy as np

from .gestures import Point, Stabilizer, palm_length

LETTERS = "ABCDEFGHIKLMNOPQRSTUVWXY"  # held still
# J is the I shape drawn as a hook. Z is taught as a still shape, then drawn as a zigzag.
TAUGHT = (*LETTERS, "Z", "SPACE", "DELETE")

NEIGHBOURS = 5
MIN_MARGIN = 0.56  # 0.5 means two letters fit equally well
MIN_RADIUS = 1.2  # palm lengths over all measurements; further away is "no letter"

HOLD = 0.9  # seconds a letter must be held still
STILL = 0.3  # largest movement, in palm lengths, that counts as still
MOTION_WINDOW = 1.5

LITTLE_TIP, INDEX_TIP = 20, 8
# Joints whose distance from the thumb tip separates A, E, M, N, S and T.
THUMB_TO = [5, 6, 8, 9, 10, 12, 13, 14, 16, 17, 18, 20]


def features(landmarks, width: int, height: int) -> list[float]:
    """Hand shape and direction, independent of position and distance from the camera."""
    p = np.array([(lm.x * width, lm.y * height, lm.z * width) for lm in landmarks])
    p -= p[0]
    p /= max(float(np.linalg.norm(p[9, :2])), 1e-6)
    thumb = np.linalg.norm(p[THUMB_TO, :2] - p[4, :2], axis=1)
    p[:, 2] *= 0.5  # depth is a rough estimate
    return [round(float(v), 3) for v in (*p[1:].ravel(), *thumb)]


class SignModel:
    """Nearest-neighbour classifier: works from few examples and needs no training time."""

    def __init__(self, samples: dict[str, list[list[float]]]):
        self.names = sorted(samples)
        self.data = [np.asarray(samples[n], dtype=float) for n in self.names]
        self.radius = []
        for rows in self.data:
            spread = np.linalg.norm(rows - rows.mean(axis=0), axis=1)
            self.radius.append(max(2 * float(np.percentile(spread, 95)), MIN_RADIUS))

    def predict(self, vector: list[float]) -> tuple[str | None, str | None]:
        """Returns the letter, or None plus the closest guess when it is not certain."""
        if not self.names:
            return None, None
        v = np.asarray(vector, dtype=float)
        near = []
        for rows in self.data:
            d = np.sort(np.linalg.norm(rows - v, axis=1))[:NEIGHBOURS]
            near.append(float(d.mean()))
        order = np.argsort(near)
        best = int(order[0])
        if near[best] > self.radius[best]:
            return None, None
        if len(order) > 1:
            other = near[int(order[1])]
            if other / max(near[best] + other, 1e-9) < MIN_MARGIN:
                return None, f"{self.names[best]} or {self.names[int(order[1])]}"
        return self.names[best], None


def evaluate(takes: dict[str, list[list[list[float]]]]) -> dict:
    """Checks each letter on frames the model did not learn from."""
    train, test = {}, {}
    for name, recordings in takes.items():
        if len(recordings) > 1:  # a separate recording is the fairest check
            train[name] = [v for take in recordings[:-1] for v in take]
            test[name] = recordings[-1]
        else:
            cut = len(recordings[0]) * 2 // 3
            train[name], test[name] = recordings[0][:cut], recordings[0][cut:]
    model = SignModel(train)
    accuracy, confused = {}, []
    for name, rows in test.items():
        results = [model.predict(v) for v in rows]
        accuracy[name] = sum(r[0] == name for r in results) / len(rows)
        if accuracy[name] < 0.8:
            wrong = [r[0] for r in results if r[0] not in (None, name)]
            unsure = [
                part for r in results if r[1] for part in r[1].split(" or ") if part != name
            ]
            mixed = wrong + unsure
            if mixed:
                confused.append([name, max(set(mixed), key=mixed.count)])
    return {"accuracy": accuracy, "confused": confused}


class SignReader:
    """Turns a stream of recognised shapes into typed letters."""

    def __init__(self) -> None:
        self.stable = Stabilizer()
        self.letter: str | None = None
        self.since = 0.0
        self.waiting = False  # a letter was typed; the hand must change first
        self.palm = 0.0
        self.trail: deque[tuple[float, Point, Point]] = deque()

    def reset(self) -> None:
        self.__init__()

    def update(
        self, model: SignModel, vector: list[float] | None, points: list[Point] | None, now: float
    ) -> dict:
        raw, unsure = model.predict(vector) if vector else (None, None)
        letter = self.stable.update(raw)
        if points:
            self.trail.append((now, points[LITTLE_TIP], points[INDEX_TIP]))
            # Averaged, because jitter in the hand size would look like movement.
            palm = palm_length(points)
            self.palm = self.palm * 0.9 + palm * 0.1 if self.palm else palm
        else:
            self.trail.clear()
            self.palm = 0.0
        while self.trail and now - self.trail[0][0] > MOTION_WINDOW:
            self.trail.popleft()

        typed = None
        drawing = self.letter in ("I", "Z", "D") and not self.waiting
        if drawing and (motion := self._motion(self.letter)):
            typed = motion
        elif letter != self.letter:
            self.letter, self.since, self.waiting = letter, now, False
            if letter in ("I", "Z", "D"):
                self.trail.clear()
        elif letter and not self.waiting:
            if self._moving(now):
                self.since = now
            elif letter != "Z" and now - self.since >= HOLD:
                typed = letter

        if typed:
            self.waiting = True
            self.trail.clear()
        progress = 0.0
        if self.letter and self.letter != "Z":
            progress = 1.0 if self.waiting else min((now - self.since) / HOLD, 1.0)
        return {
            "letter": self.letter,
            "unsure": None if self.letter else unsure,
            "progress": round(progress, 2),
            "waiting": self.waiting,
            "typed": typed,
        }

    def _moving(self, now: float) -> bool:
        recent = [t[2] for t in self.trail if now - t[0] <= 0.4]
        if len(recent) < 2:
            return False
        xs, ys = [p[0] for p in recent], [p[1] for p in recent]
        return max(max(xs) - min(xs), max(ys) - min(ys)) > STILL * self.palm

    def _motion(self, shape: str) -> str | None:
        if len(self.trail) < 5:
            return None
        start = self.trail[0]

        def drawn(tip: int) -> list[Point]:
            """Fingertip path in palm lengths."""
            return [
                ((t[tip][0] - start[tip][0]) / self.palm, (t[tip][1] - start[tip][1]) / self.palm)
                for t in self.trail
            ]

        if shape == "I":  # J: the little finger draws down and sideways
            path = drawn(1)
            down = path[-1][1] - min(p[1] for p in path)
            side = max(p[0] for p in path) - min(p[0] for p in path)
            return "J" if down > 0.5 and side > 0.3 else None
        # Z: across, back down, across again
        path = drawn(2)
        turns, direction, edge = 0, 0, path[0][0]
        for x, _ in path:
            step = x - edge
            if direction == 0:
                if abs(step) > 0.4:
                    direction, edge = (1 if step > 0 else -1), x
            elif step * direction > 0:
                edge = x
            elif abs(step) > 0.4:
                turns, direction, edge = turns + 1, -direction, x
        fell = path[-1][1] - path[0][1] > 0.3
        return "Z" if turns >= 2 and fell else None
