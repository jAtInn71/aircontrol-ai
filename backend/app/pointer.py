"""Sends mouse events to macOS. Windows gets its own version later."""
import sys

if sys.platform == "darwin":
    import Quartz

PERMISSION_HELP = (
    "AirControl may not use the mouse and keyboard yet. Open System Settings > Privacy & Security > "
    "Accessibility, turn it on for the app you started AirControl from (for example "
    "Terminal), then restart AirControl."
)


def ensure_permission() -> None:
    """macOS silently drops mouse events without this, so check before switching on."""
    if sys.platform != "darwin":
        raise RuntimeError("Mouse and typing control currently works on macOS only.")
    if not Quartz.CGPreflightPostEventAccess():
        Quartz.CGRequestPostEventAccess()  # shows the macOS prompt
        raise RuntimeError(PERMISSION_HELP)


DELETE_KEY = 51


def type_sign(sign: str) -> None:
    """Types into whichever app is in front."""
    for pressed in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(
            None, DELETE_KEY if sign == "DELETE" else 0, pressed
        )
        Quartz.CGEventSetFlags(event, 0)  # ignore keys the user is holding
        if sign != "DELETE":
            text = " " if sign == "SPACE" else sign
            Quartz.CGEventKeyboardSetUnicodeString(event, len(text), text)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


class MacPointer:
    def bounds(self) -> tuple[float, float, float, float]:
        b = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
        return b.origin.x, b.origin.y, b.size.width, b.size.height

    def position(self) -> tuple[float, float]:
        p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        return p.x, p.y

    def _post(self, kind, pos, button=0, clicks=0) -> None:
        event = Quartz.CGEventCreateMouseEvent(None, kind, pos, button)
        if clicks:
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, clicks)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def move(self, pos, dragging=False) -> None:
        self._post(
            Quartz.kCGEventLeftMouseDragged if dragging else Quartz.kCGEventMouseMoved, pos
        )

    def down(self, pos, clicks=1) -> None:
        self._post(Quartz.kCGEventLeftMouseDown, pos, clicks=clicks)

    def up(self, pos, clicks=1) -> None:
        self._post(Quartz.kCGEventLeftMouseUp, pos, clicks=clicks)

    def right_click(self, pos) -> None:
        self._post(Quartz.kCGEventRightMouseDown, pos, Quartz.kCGMouseButtonRight, 1)
        self._post(Quartz.kCGEventRightMouseUp, pos, Quartz.kCGMouseButtonRight, 1)

    def scroll(self, pixels: int) -> None:
        """Positive shows what is higher up on the page."""
        event = Quartz.CGEventCreateScrollWheelEvent(
            None, Quartz.kCGScrollEventUnitPixel, 1, pixels
        )
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
