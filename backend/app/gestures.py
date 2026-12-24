"""Rule-based gesture recognition from the 21 MediaPipe hand landmarks."""
from collections import Counter, deque
from dataclasses import dataclass, field
from math import dist

Point = tuple[float, float]

GESTURES = ("pinch", "fist", "open_palm", "point", "two_fingers")
ACTIONS = ("none", "volume", "brightness", "mute_toggle")
# Volume and brightness need a gesture that can say "how much".
LEVEL_ACTIONS = ("volume", "brightness")
LEVEL_GESTURES = ("pinch", "two_fingers")
DEFAULT_MAPPINGS = {
    "pinch": "volume",
    "fist": "mute_toggle",
    "open_palm": "none",
    "point": "none",
    "two_fingers": "brightness",
}

WRIST, THUMB_TIP, INDEX_MCP, INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP = 0, 4, 5, 8, 9, 12
FINGERS = {"index": (6, 8), "middle": (10, 12), "ring": (14, 16), "little": (18, 20)}



@dataclass(frozen=True)
class Profile:
    """Limits that separate the gestures. Calibration fits them to one person."""

    # Fingertip reach (see measure) above which a finger counts as straight.
    finger_up: dict[str, float] = field(default_factory=lambda: dict.fromkeys(FINGERS, 1.1))
    # Below this the finger is folded into the palm, not just bent to pinch.
    index_bent: float = 0.95
    middle_bent: float = 0.95
    thumb_out: float = 0.6
    # Thumb-to-index distance, in palm lengths, that means 0% and 100%.
    pinch_closed: float = 0.2
    pinch_open: float = 1.1
    # Fingertips touch below the first and separate above the second.
    touch_on: float = 0.25
    touch_off: float = 0.4


DEFAULT_PROFILE = Profile()


def palm_length(p: list[Point]) -> float:
    return max(dist(p[WRIST], p[MIDDLE_MCP]), 1e-6)


def measure(p: list[Point]) -> dict[str, float]:
    """Sizes that do not depend on how far the hand is from the camera.

    Points must share one scale on both axes (pixels, not normalised).
    """
    palm = palm_length(p)
    # How far each fingertip reaches from the wrist compared with its middle joint.
    sizes = {
        name: dist(p[tip], p[WRIST]) / max(dist(p[pip], p[WRIST]), 1e-6)
        for name, (pip, tip) in FINGERS.items()
    }
    sizes["thumb_out"] = dist(p[THUMB_TIP], p[INDEX_MCP]) / palm
    sizes["thumb_index"] = dist(p[THUMB_TIP], p[INDEX_TIP]) / palm
    sizes["thumb_middle"] = dist(p[THUMB_TIP], p[MIDDLE_TIP]) / palm
    return sizes


def classify(p: list[Point], profile: Profile = DEFAULT_PROFILE) -> str | None:
    m = measure(p)
    up = {name: m[name] > limit for name, limit in profile.finger_up.items()}

    if all(up.values()):
        return "open_palm"
    if up["index"] and up["middle"] and not up["ring"] and not up["little"]:
        return "two_fingers"
    if not (up["middle"] or up["ring"] or up["little"]):
        if m["thumb_out"] > profile.thumb_out and m["index"] > profile.index_bent:
            return "pinch"
        if up["index"]:
            return "point"
        if m["index"] < profile.index_bent:
            return "fist"
    return None


def pinch_percent(p: list[Point], profile: Profile = DEFAULT_PROFILE) -> float:
    span = profile.pinch_open - profile.pinch_closed
    value = (measure(p)["thumb_index"] - profile.pinch_closed) / span
    return max(0.0, min(1.0, value)) * 100


class Stabilizer:
    """Reports a gesture once it dominates recent frames, and keeps it through brief misses."""

    def __init__(self, window: int = 8, needed: int = 6, keep: int = 4):
        self.frames: deque[str | None] = deque(maxlen=window)
        self.needed, self.keep = needed, keep
        self.current: str | None = None

    def clear(self) -> None:
        self.frames.clear()
        self.current = None

    def update(self, gesture: str | None) -> str | None:
        self.frames.append(gesture)
        name, count = Counter(self.frames).most_common(1)[0]
        if count >= self.needed:
            self.current = name
        elif self.current and self.frames.count(self.current) < self.keep:
            self.current = None
        return self.current
