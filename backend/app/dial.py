"""Turns hand movement into a level from 0 to 100, without jumps."""
from collections import deque

SETTLE = 0.25  # seconds a gesture must last before it changes anything
SPEED = 90  # fastest change by pinching, percent per second
DEADBAND = 2  # smaller differences are hand jitter
UNDO = 0.3  # seconds taken back on release: letting go moves the fingers too
PER_PALM = 40  # percent for moving the hand up by one palm length
TOO_FAST = 6  # palm lengths per second: the hand is leaving, not adjusting


class Dial:
    def __init__(self, start: float, now: float):
        """Starts from the current level, so taking hold never changes it."""
        self.start = round(start)
        self.level = float(start)
        self.started = self.previous = now
        self.y: float | None = None
        self.history = deque([(now, self.level)])

    def _move(self, change: float, now: float) -> int:
        if now - self.started >= SETTLE:
            self.level = max(0.0, min(100.0, self.level + change))
        self.previous = now
        self.history.append((now, self.level))
        while len(self.history) > 1 and self.history[1][0] <= now - UNDO:
            self.history.popleft()
        return round(self.level)

    def pinch(self, percent: float, now: float) -> int:
        """Glides to the finger distance. Both ends are widened so 0 and 100 are easy to reach."""
        target = max(0.0, min(100.0, (percent - 8) / 0.84))
        gap = target - self.level
        if abs(gap) < DEADBAND and 0 < target < 100:
            gap = 0
        limit = SPEED * min(now - self.previous, 0.1)
        return self._move(max(-limit, min(limit, gap)), now)

    def slide(self, y: float, palm: float, now: float) -> int:
        """Raising the hand raises the level. y grows downwards, in pixels like palm."""
        if self.y is None:
            self.y = y
        passed = max(now - self.previous, 1e-3)
        if abs(self.y - y) / palm / passed > TOO_FAST:
            self.y = y  # skip this movement
        smooth = self.y * 0.6 + y * 0.4
        change = (self.y - smooth) / palm * PER_PALM
        self.y = smooth
        return self._move(change, now)

    def release(self) -> int:
        """The level from just before the hand began to let go."""
        return round(self.history[0][1])
