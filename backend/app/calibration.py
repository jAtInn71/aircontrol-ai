"""Fits the gesture limits to one person's hand from five short recordings."""
from dataclasses import asdict
from statistics import median

from .gestures import DEFAULT_PROFILE, FINGERS, Point, Profile, classify, measure

# Recording step -> gesture it must be recognised as.
STEPS = {
    "open_palm": "open_palm",
    "fist": "fist",
    "point": "point",
    "pinch_closed": "pinch",
    "pinch_open": "pinch",
}
NAMES = {
    "open_palm": "Open palm",
    "fist": "Fist",
    "point": "Point",
    "pinch_closed": "Closed pinch",
    "pinch_open": "Wide pinch",
}
MIN_ACCURACY = 0.8

Samples = dict[str, list[list[Point]]]


class CalibrationError(ValueError):
    def __init__(self, message: str, redo: list[str]):
        super().__init__(message)
        self.redo = redo


def _between(low: float, high: float, gap: float, message: str, redo: list[str]) -> float:
    if high - low < gap:
        raise CalibrationError(message, redo)
    return (low + high) / 2


def fit(samples: Samples) -> Profile:
    # The median ignores a few bad frames.
    typical: dict[str, dict[str, float]] = {}
    for step in STEPS:
        rows = [measure(p) for p in samples[step]]
        typical[step] = {key: median(r[key] for r in rows) for key in rows[0]}

    palm, fist, point = typical["open_palm"], typical["fist"], typical["point"]
    closed, wide = typical["pinch_closed"], typical["pinch_open"]

    finger_up = {
        f: _between(
            fist[f], palm[f], 0.2,
            f"Your {f} finger looked almost the same in the open palm and the fist.",
            ["open_palm", "fist"],
        )
        for f in FINGERS
    }
    index_bent = _between(
        fist["index"], min(closed["index"], wide["index"]), 0.08,
        "Your closed pinch looked like a fist. Keep the index finger out of your palm.",
        ["fist", "pinch_closed"],
    )
    thumb_out = _between(
        point["thumb_out"], min(closed["thumb_out"], wide["thumb_out"]), 0.1,
        "Pointing looked like a pinch. Fold your thumb in when you point.",
        ["point", "pinch_closed", "pinch_open"],
    )
    travel = wide["thumb_index"] - closed["thumb_index"]
    if travel < 0.4:
        raise CalibrationError(
            "The closed and wide pinch were too similar. Touch the fingertips, then spread them fully.",
            ["pinch_closed", "pinch_open"],
        )
    touch_on = closed["thumb_index"] + 0.15 * travel
    return Profile(
        finger_up=finger_up,
        index_bent=index_bent,
        middle_bent=fist["middle"] + (index_bent - fist["index"]),
        thumb_out=thumb_out,
        # A little inside the real limits, so 0% and 100% are easy to reach.
        pinch_closed=closed["thumb_index"] + 0.05 * travel,
        pinch_open=wide["thumb_index"] - 0.08 * travel,
        touch_on=touch_on,
        touch_off=touch_on + 0.15 * travel,
    )


def accuracy(samples: Samples, profile: Profile) -> dict[str, float]:
    return {
        step: sum(classify(p, profile) == gesture for p in samples[step]) / len(samples[step])
        for step, gesture in STEPS.items()
    }


def calibrate(samples: Samples) -> dict:
    """Fits on the first half of each recording and checks on the second half."""
    missing = [s for s in STEPS if len(samples.get(s, [])) < 10]
    if missing:
        raise CalibrationError("Some recordings are missing.", missing)
    first = {s: samples[s][: len(samples[s]) // 2] for s in STEPS}
    second = {s: samples[s][len(samples[s]) // 2 :] for s in STEPS}

    profile = fit(first)
    before, after = accuracy(second, DEFAULT_PROFILE), accuracy(second, profile)
    weak = [s for s in STEPS if after[s] < MIN_ACCURACY]
    if weak:
        raise CalibrationError(
            "Not clear enough yet: " + ", ".join(NAMES[s] for s in weak) + ".", weak
        )
    better = sum(after.values()) >= sum(before.values())
    return {
        "profile": asdict(profile if better else DEFAULT_PROFILE),
        "before": before,
        "after": after if better else before,
        "changed": better,
    }
