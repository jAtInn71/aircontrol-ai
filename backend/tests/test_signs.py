import random
from types import SimpleNamespace as NS

import pytest

from app.signs import TAUGHT, SignModel, SignReader, evaluate, features
from tests.test_gestures import hand


def shape(name):
    """A repeatable made-up hand shape for each letter (not the real sign)."""
    rng = random.Random(name)
    p = hand()
    for tip in (4, 8, 12, 16, 20):
        dx, dy = rng.uniform(-60, 60), rng.uniform(-60, 60)
        p[tip] = (p[tip][0] + dx, p[tip][1] + dy)
        p[tip - 1] = (p[tip - 1][0] + dx / 2, p[tip - 1][1] + dy / 2)
    return p


def frame(name, rng, scale=1.0, at=(320, 300), noise=1.5):
    points = [
        (x * scale + at[0] + rng.gauss(0, noise), y * scale + at[1] + rng.gauss(0, noise))
        for x, y in shape(name)
    ]
    return points, features([NS(x=x / 640, y=y / 480, z=0.0) for x, y in points], 640, 480)


def take(name, seed=0, n=60, **kw):
    rng = random.Random(f"{name}{seed}")
    return [frame(name, rng, **kw)[1] for _ in range(n)]


@pytest.fixture(scope="module")
def model():
    return SignModel({n: take(n) for n in TAUGHT})


def test_all_signs_are_told_apart_at_another_distance(model):
    for name in TAUGHT:
        rows = take(name, seed=7, n=20, scale=0.7, at=(200, 350))
        assert sum(model.predict(v)[0] == name for v in rows) >= 18, name


def test_unknown_shape_is_not_a_letter(model):
    far = [v * 3 for v in take("A", n=1)[0]]
    assert model.predict(far)[0] is None
    assert SignModel({}).predict(far) == (None, None)


def test_evaluate_reports_letters_that_look_the_same():
    result = evaluate({"A": [take("A")], "M": [take("M")], "N": [take("M", seed=5)]})
    assert result["accuracy"]["A"] == 1
    assert ["N", "M"] in result["confused"] or ["M", "N"] in result["confused"]


class Rig:
    def __init__(self, model):
        self.model, self.reader, self.now, self.text = model, SignReader(), 0.0, []
        self.rng = random.Random(1)

    def show(self, name, seconds, path=None):
        n = int(seconds * 25)
        for i in range(n):
            self.now += 0.04
            if name is None:
                state = self.reader.update(self.model, None, None, self.now)
            else:
                dx, dy = path(i / n) if path else (0, 0)
                points, vector = frame(name, self.rng, at=(320 + dx, 250 + dy))
                state = self.reader.update(self.model, vector, points, self.now)
            if state["typed"]:
                self.text.append(state["typed"])


def test_spelling_a_word_with_a_double_letter(model):
    rig = Rig(model)
    for name in "HEL":
        rig.show(name, 1.6)
    rig.show(None, 0.5)  # lower the hand to repeat a letter
    rig.show("L", 1.6)
    rig.show("O", 1.6)
    assert "".join(rig.text) == "HELLO"


def test_holding_types_once_and_passing_shapes_type_nothing(model):
    rig = Rig(model)
    rig.show("A", 5)
    rig.show("B", 0.5)
    rig.show("C", 0.5)
    assert rig.text == ["A"]


def test_i_and_j(model):
    rig = Rig(model)
    rig.show("I", 1.6)
    rig.show(None, 0.5)
    rig.show("I", 0.5)
    rig.show("I", 0.6, path=lambda t: (-60 * t * t, 90 * t))
    rig.show("I", 1.5, path=lambda _: (-60, 90))
    assert rig.text == ["I", "J"]


@pytest.mark.parametrize("mirror", [1, -1])
def test_z_needs_the_zigzag(model, mirror):
    def zigzag(t):
        if t < 1 / 3:
            return mirror * 270 * t, 0
        if t < 2 / 3:
            return mirror * (90 - 270 * (t - 1 / 3)), 270 * (t - 1 / 3)
        return mirror * 270 * (t - 2 / 3), 90

    rig = Rig(model)
    rig.show("Z", 1.6)
    assert rig.text == []
    rig.show("Z", 1.0, path=zigzag)
    assert rig.text == ["Z"]
