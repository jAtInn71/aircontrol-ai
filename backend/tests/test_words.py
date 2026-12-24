import random
from math import cos, pi, sin

import numpy as np
import pytest

from app.words import Face, HandTracker, WordModel, WordReader
from tests.test_signs import shape

# Made-up signs: (hand shape, path over 0..1 in face widths from the face, second hand mirrors)
SIGNS = {
    "hello": ("B", lambda t: (0.9 + 0.5 * sin(4 * pi * t), -0.3), False),
    "thank you": ("B", lambda t: (0.1 + 0.4 * t, 0.6 + 0.9 * t), False),
    "please": ("B", lambda t: (0.3 * cos(2 * pi * t), 2 + 0.3 * sin(2 * pi * t)), False),
    "sorry": ("A", lambda t: (0.3 * cos(2 * pi * t), 2 + 0.3 * sin(2 * pi * t)), False),
    "yes": ("S", lambda t: (1.0, 1.2 + 0.3 * sin(4 * pi * t)), False),
    "help": ("A", lambda t: (0.3, 2 - 0.8 * t), True),
    "more": ("O", lambda t: (0.7 - 0.5 * abs(sin(2 * pi * t)), 1.8), True),
}


def perform(name, rng, seconds=1.2, fps=25, size=60, at=(320, 140)):
    """Yields (hands, labels, face) for each frame; people never repeat a sign exactly."""
    letter, path, both = SIGNS[name]
    big, dx, dy = rng.uniform(0.85, 1.15), rng.gauss(0, 0.08), rng.gauss(0, 0.08)
    for i in range(int(seconds * fps)):
        t = i / (seconds * fps)
        x, y = path(t ** rng.choice([1.0]))
        hands, labels = [], []
        for side in (1, -1) if both else (1,):
            wx, wy = at[0] + side * (x * big + dx) * size, at[1] + (y * big + dy) * size
            k = size / 130
            hands.append(
                [(wx + side * px * k + rng.gauss(0, 1), wy + py * k + rng.gauss(0, 1)) for px, py in shape(letter)]
            )
            labels.append("Right" if side == 1 else "Left")
        if rng.random() < 0.08:  # the camera sometimes misses the hands
            hands, labels = [], []
        yield hands, labels, Face(at[0] + rng.gauss(0, 1), at[1] + rng.gauss(0, 1), size)


class Camera:
    def __init__(self):
        self.reader, self.now = WordReader(), 0.0

    def sign(self, name, rng, **kw):
        done = []
        frames = [*perform(name, rng, **kw), *[([], [], None)] * 12]
        for hands, labels, face in frames:
            self.now += 0.04
            sequence = self.reader.update(hands, labels, face, self.now)
            if sequence is not None:
                done.append(sequence)
        return done


@pytest.fixture(scope="module")
def model():
    camera, model = Camera(), WordModel()
    for name in SIGNS:
        for i in range(5):
            (sequence,) = camera.sign(name, random.Random(f"{name}{i}"))
            model.add(name, sequence)
    return model


def test_words_at_other_speeds_and_distances(model):
    camera, right, wrong = Camera(), 0, 0
    for name in SIGNS:
        for i, kw in enumerate(
            [dict(seconds=0.8), dict(seconds=2.0), dict(size=45, at=(250, 120)), dict(fps=15), {}]
        ):
            (sequence,) = camera.sign(name, random.Random(f"new{name}{i}"), **kw)
            found = model.predict(sequence)[0]
            right += found == name
            wrong += found not in (None, name)
    assert wrong == 0
    assert right >= 0.9 * 5 * len(SIGNS)


def test_unknown_movement_is_not_a_word(model):
    camera = Camera()
    SIGNS["other"] = ("L", lambda t: (-1.5 + 3 * t, 0.5 + 1.5 * t), False)
    try:
        (sequence,) = camera.sign("other", random.Random(1))
    finally:
        del SIGNS["other"]
    word, guesses = model.predict(sequence)
    assert word is None and len(guesses) == 3


def test_evaluate_and_forget(model):
    result = model.evaluate()
    assert min(result["accuracy"].values()) >= 0.8
    smaller = model.without("hello")
    assert "hello" not in smaller.counts() and smaller.counts()["yes"] == 5
    assert smaller.between.shape == (len(smaller.words),) * 2


def test_two_words_with_the_same_sign_are_reported():
    camera, model = Camera(), WordModel()
    for word in ("a", "b"):
        for i in range(5):
            model.add(word, camera.sign("hello", random.Random(f"{word}{i}"))[0])
    assert model.evaluate()["confused"]


def test_word_needs_three_examples():
    camera, model = Camera(), WordModel()
    for i in range(2):
        model.add("hello", camera.sign("hello", random.Random(i))[0])
    assert model.predict(camera.sign("hello", random.Random(9))[0]) == (None, [])


def test_very_short_or_endless_signs_are_ignored():
    camera = Camera()
    assert camera.sign("hello", random.Random(1), seconds=0.2) == []
    assert camera.sign("hello", random.Random(1), seconds=7) == []
    assert len(camera.sign("hello", random.Random(1))) == 1


def test_tracker_keeps_hands_apart():
    def at(x):
        return [(x + px, 300 + py) for px, py in shape("B")]

    tracker = HandTracker()
    left, right = at(200), at(400)
    assert tracker.assign([right, left], ["Right", "Left"], 0.0) == [left, right]
    # one disappears and the label flips: the hand keeps its place
    assert tracker.assign([at(395)], ["Left"], 0.1)[0] is None


def test_same_hand_found_twice_counts_once():
    a = [(200 + px, 300 + py) for px, py in shape("B")]
    b = [(x + 3, y) for x, y in a]
    slots = HandTracker().assign([a, b], ["Right", "Left"], 0.0)
    assert sum(s is not None for s in slots) == 1


def test_speed():
    import time

    model = WordModel()
    rng = np.random.default_rng(0)
    model.words = [f"w{i // 8}" for i in range(400)]
    model.data = rng.normal(size=(400, 24, 34))
    model.between = np.ones((400, 400))
    start = time.perf_counter()
    model.predict(rng.normal(size=(24, 34)))
    assert time.perf_counter() - start < 0.25
