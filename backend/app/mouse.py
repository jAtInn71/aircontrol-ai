"""Mouse mode: turns hand landmarks into moving, clicking, dragging and scrolling."""
from collections.abc import Callable
from math import dist, exp, hypot, pi

from .gestures import (
    DEFAULT_PROFILE, INDEX_MCP, Point, Profile, Stabilizer, measure, palm_length,
)

# Part of the camera picture that maps to the whole screen (left, top, right, bottom).
ACTIVE_AREA = (0.2, 0.25, 0.8, 0.75)

DRAG_AFTER = 0.35  # a pinch held longer than this drags
LOST_HAND = 0.3  # let go of the mouse button when the hand is gone this long
DOUBLE_CLICK = 0.8
DOUBLE_CLICK_RADIUS = 45  # screen points

SCROLL_DEADZONE = 0.15  # palm lengths
SCROLL_SPEED = 1500  # points per second for each palm length of movement
SCROLL_MAX = 2000


def pose(p: list[Point], profile: Profile = DEFAULT_PROFILE) -> str | None:
    m = measure(p)
    up = {name: m[name] > limit for name, limit in profile.finger_up.items()}
    # A finger folded into the palm can also be near the thumb; that is not a pinch.
    index_pinch = m["thumb_index"] < profile.touch_on and m["index"] > profile.index_bent
    middle_pinch = m["thumb_middle"] < profile.touch_on and m["middle"] > profile.middle_bent

    if index_pinch and (not middle_pinch or m["thumb_index"] <= m["thumb_middle"]):
        return "click"
    if middle_pinch:
        return "right_click"
    if up["index"] and not up["ring"] and not up["little"]:
        return "scroll" if up["middle"] else "move"
    return None


class OneEuro:
    """Smooths strongly when the hand is still and lightly when it moves fast."""

    def __init__(self, min_cutoff: float = 1.2, beta: float = 0.006):
        self.min_cutoff, self.beta = min_cutoff, beta
        self.reset()

    def reset(self) -> None:
        self.pos: Point | None = None
        self.speed = 0.0

    def __call__(self, pos: Point, dt: float) -> Point:
        if self.pos is None:
            self.pos = pos
            return pos
        dt = max(dt, 1e-3)
        dx, dy = pos[0] - self.pos[0], pos[1] - self.pos[1]
        self.speed += (hypot(dx, dy) / dt - self.speed) * (1 - exp(-2 * pi * dt))
        amount = 1 - exp(-2 * pi * (self.min_cutoff + self.beta * self.speed) * dt)
        self.pos = (self.pos[0] + dx * amount, self.pos[1] + dy * amount)
        return self.pos


class MouseController:
    """Used only by the camera thread, so button presses always get released."""

    def __init__(self, out, on_action: Callable[[str], None]):
        self.out, self.on_action = out, on_action
        self.profile = DEFAULT_PROFILE
        self.stable = Stabilizer(window=4, needed=3, keep=2)
        self.smooth = OneEuro()
        self.cursor: Point | None = None
        self.press: str | None = None  # pose that started the current pinch
        self.press_at = 0.0
        self.button_down = False
        self.offset = (0.0, 0.0)
        self.seen_at = 0.0
        self.updated_at: float | None = None
        self.last_click: tuple[float, Point, int] | None = None
        self.scroll_from: float | None = None
        self.scroll_rest = 0.0

    def _target(self, p: list[Point], size: tuple[int, int]) -> Point:
        # The index knuckle, not the fingertip: it stays still while pinching.
        left, top, right, bottom = ACTIVE_AREA
        fx = (p[INDEX_MCP][0] / size[0] - left) / (right - left)
        fy = (p[INDEX_MCP][1] / size[1] - top) / (bottom - top)
        x, y, w, h = self.out.bounds()
        return self._clamp((x + fx * w, y + fy * h), (x, y, w, h))

    @staticmethod
    def _clamp(pos: Point, bounds) -> Point:
        x, y, w, h = bounds
        return min(max(pos[0], x), x + w - 1), min(max(pos[1], y), y + h - 1)

    def release(self) -> None:
        """Let go of everything. Safe to call at any time."""
        if self.button_down:
            self.button_down = False
            self.out.up(self.cursor)
        self.press = None
        self.scroll_from = None
        self.smooth.reset()

    def update(
        self, p: list[Point] | None, size: tuple[int, int], now: float, enabled: bool
    ) -> str | None:
        dt = now - self.updated_at if self.updated_at is not None else 1 / 30
        self.updated_at = now
        if self.button_down and not enabled:
            self.release()
        if p is not None:
            self.seen_at = now

        if self.press:
            return self._pinching(p, size, now, dt, enabled)

        name = self.stable.update(pose(p, self.profile) if p else None)
        if name != "scroll":
            self.scroll_from = None
        if p is None or name is None:
            if p is None:
                self.smooth.reset()
            return None

        if name == "move":
            self.cursor = self.smooth(self._target(p, size), dt)
            if enabled:
                self.out.move(self.cursor)
        elif name == "scroll":
            self._scroll(p, dt, enabled)
        else:
            self._begin_pinch(name, now, enabled)
        return name

    def _begin_pinch(self, name: str, now: float, enabled: bool) -> None:
        self.press, self.press_at = name, now
        self.stable.clear()  # old pinch frames must not start a second click
        if not enabled:
            return
        self.cursor = self.out.position()  # click where the pointer really is
        if name == "right_click":
            self.out.right_click(self.cursor)
            self.on_action("right_click")

    def _pinching(self, p, size, now, dt, enabled) -> str | None:
        name = self.press
        if p is None:
            if now - self.seen_at > LOST_HAND:
                self.release()
                return None
            return name

        gap = measure(p)["thumb_index" if name == "click" else "thumb_middle"]
        if gap > self.profile.touch_off:
            clicked = name == "click" and not self.button_down and enabled
            self.release()
            if clicked:
                self._click(now)
            return None

        if name == "click" and enabled:
            target = self._target(p, size)
            if not self.button_down and now - self.press_at > DRAG_AFTER:
                # Drag from where the pointer is, without jumping to the hand.
                self.button_down = True
                self.offset = (self.cursor[0] - target[0], self.cursor[1] - target[1])
                self.smooth.reset()
                self.smooth(self.cursor, dt)
                self.out.down(self.cursor)
                self.on_action("drag")
            elif self.button_down:
                moved = (target[0] + self.offset[0], target[1] + self.offset[1])
                self.cursor = self.smooth(self._clamp(moved, self.out.bounds()), dt)
                self.out.move(self.cursor, dragging=True)
        return "drag" if self.button_down else name

    def _click(self, now: float) -> None:
        count = 1
        if self.last_click:
            at, pos, previous = self.last_click
            if (
                previous == 1
                and now - at < DOUBLE_CLICK
                and dist(pos, self.cursor) < DOUBLE_CLICK_RADIUS
            ):
                count, self.cursor = 2, pos
        self.out.down(self.cursor, count)
        self.out.up(self.cursor, count)
        self.last_click = (now, self.cursor, count)
        self.on_action("double_click" if count == 2 else "click")

    def _scroll(self, p, dt: float, enabled: bool) -> None:
        """Works like a joystick: further from the starting height scrolls faster."""
        height = p[INDEX_MCP][1]
        if self.scroll_from is None:
            self.scroll_from, self.scroll_rest = height, 0.0
            if enabled:
                self.on_action("scroll")
            return
        offset = (self.scroll_from - height) / palm_length(p)
        distance = max(abs(offset) - SCROLL_DEADZONE, 0) * SCROLL_SPEED
        speed = min(distance, SCROLL_MAX) * (1 if offset > 0 else -1)
        self.scroll_rest += speed * min(dt, 0.1)
        pixels = int(self.scroll_rest)
        if pixels and enabled:
            self.scroll_rest -= pixels
            self.out.scroll(pixels)
        elif not enabled:
            self.scroll_rest = 0.0
