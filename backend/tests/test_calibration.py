import random

import pytest

from app.calibration import CalibrationError, accuracy, calibrate
from app.engine import pick_hand
from app.gestures import DEFAULT_PROFILE, Profile, classify, pinch_percent
from app.mouse import pose
from tests.test_gestures import hand

POSES = {
    "open_palm": dict(up=("index", "middle", "ring", "little"), thumb=(-90, -90)),
    "fist": dict(),
    "point": dict(up=("index",)),
    "pinch_closed": dict(thumb=(-60, -155), index_tip=(-50, -160)),
    "pinch_open": dict(up=("index",), thumb=(-130, -90)),
}


def shaky(points, rng, amount=2.0):
    return [(x + rng.gauss(0, amount), y + rng.gauss(0, amount)) for x, y in points]


def stiff(points):
    """Fingers that never straighten or fold fully, so the standard limits fail."""
    p = list(points)
    for tip, pip in ((8, 6), (12, 10), (16, 14), (20, 18)):
        if p[tip][1] < p[pip][1] - 40:  # straight
            p[tip] = (p[tip][0], p[pip][1] - 8)
    return p


def recordings(change=lambda p: p, seed=1, **replace):
    rng = random.Random(seed)
    poses = {**POSES, **replace}
    return {s: [shaky(change(hand(**k)), rng) for _ in range(40)] for s, k in poses.items()}


def test_normal_hand_stays_accurate():
    result = calibrate(recordings())
    assert min(result["after"].values()) >= 0.95


def test_calibration_helps_a_hand_the_standard_limits_miss():
    samples = recordings(stiff)
    assert accuracy(samples, DEFAULT_PROFILE)["open_palm"] < 0.5
    result = calibrate(samples)
    assert min(result["after"].values()) >= 0.9
    fresh = recordings(stiff, seed=99)  # frames that calibration never saw
    assert min(accuracy(fresh, Profile(**result["profile"])).values()) >= 0.9


def test_fitted_profile_covers_the_full_volume_range_and_mouse():
    profile = Profile(**calibrate(recordings())["profile"])
    assert pinch_percent(hand(**POSES["pinch_closed"]), profile) == 0
    assert pinch_percent(hand(**POSES["pinch_open"]), profile) == 100
    assert pose(hand(**POSES["pinch_closed"]), profile) == "click"
    assert pose(hand(**POSES["point"]), profile) == "move"
    assert pose(hand(), profile) is None
    assert classify(hand(up=("index", "middle")), profile) == "two_fingers"


@pytest.mark.parametrize(
    "replace,step",
    [
        ({"fist": POSES["open_palm"]}, "fist"),
        ({"pinch_open": POSES["pinch_closed"]}, "pinch_open"),
        ({"point": POSES["pinch_open"]}, "point"),
    ],
)
def test_wrong_pose_asks_to_redo_it(replace, step):
    with pytest.raises(CalibrationError) as error:
        calibrate(recordings(**replace))
    assert step in error.value.redo


def test_missing_recording():
    samples = recordings()
    del samples["fist"]
    with pytest.raises(CalibrationError) as error:
        calibrate(samples)
    assert error.value.redo == ["fist"]


def test_same_hand_keeps_control():
    near = [(x * 1.5 + 100, y * 1.5 + 400) for x, y in hand()]
    far = [(x + 500, y + 400) for x, y in hand()]
    assert pick_hand([far, near], None) == 1
    assert pick_hand([far, near], (505.0, 395.0)) == 0
