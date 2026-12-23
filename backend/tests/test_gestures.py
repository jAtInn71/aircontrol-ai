import pytest

from app.gestures import Stabilizer, classify, pinch_percent


def hand(up=(), thumb=(-10, -60), index_tip=None):
    """Upright hand in pixels: wrist at the origin, knuckles 100 px above it."""
    p = [(0.0, 0.0)] * 21
    p[1], p[2], p[3], p[4] = (-20, -20), (-30, -45), (-30, -60), thumb
    for i, (name, x) in enumerate(
        [("index", -25), ("middle", 0), ("ring", 22), ("little", 42)]
    ):
        base = 5 + i * 4
        p[base], p[base + 1] = (x, -100), (x, -140)
        p[base + 2] = (x, -165 if name in up else -115)
        p[base + 3] = (x, -190 if name in up else -90)
    if index_tip:
        p[8] = index_tip
    return p


@pytest.mark.parametrize(
    "points,expected",
    [
        (hand(up=("index", "middle", "ring", "little"), thumb=(-90, -90)), "open_palm"),
        (hand(), "fist"),
        (hand(up=("index",)), "point"),
        (hand(up=("index", "middle")), "two_fingers"),
        (hand(up=("index",), thumb=(-110, -90)), "pinch"),
        (hand(thumb=(-60, -155), index_tip=(-50, -160)), "pinch"),
        (hand(up=("ring",)), None),
    ],
)
def test_classify(points, expected):
    assert classify(points) == expected


def test_result_does_not_depend_on_distance_from_camera():
    small = [(x * 0.3, y * 0.3) for x, y in hand(up=("index",), thumb=(-110, -90))]
    big = hand(up=("index",), thumb=(-110, -90))
    assert classify(small) == classify(big)
    assert pinch_percent(small) == pytest.approx(pinch_percent(big))


def test_pinch_range():
    closed = hand(thumb=(-55, -158), index_tip=(-50, -160))
    wide = hand(up=("index",), thumb=(-130, -90))
    assert pinch_percent(closed) == 0
    assert pinch_percent(wide) == 100


def test_stabilizer_ignores_a_single_wrong_frame():
    s = Stabilizer()
    for _ in range(5):
        assert s.update("fist") is None
    assert s.update("fist") == "fist"
    assert s.update("point") == "fist"


def test_stabilizer_keeps_a_flickering_gesture_but_lets_go():
    s = Stabilizer()
    for _ in range(8):
        s.update("pinch")
    assert all(s.update(g) == "pinch" for g in [None, "pinch", None, "pinch"] * 5)
    for _ in range(5):
        s.update(None)
    assert s.current is None
