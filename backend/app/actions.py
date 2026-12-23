"""Computer control. macOS only for now; Windows gets its own adapter later."""
import subprocess
import sys

SUPPORTED = sys.platform == "darwin"


def _osascript(script: str) -> str:
    if not SUPPORTED:
        raise RuntimeError("Computer control currently works on macOS only.")
    result = subprocess.run(
        ["osascript", "-e", script], capture_output=True, text=True, timeout=5
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "macOS refused the command.")
    return result.stdout.strip()


def get_volume() -> tuple[int | None, bool]:
    """Volume is None when the output device (e.g. HDMI) has no software volume."""
    out = _osascript(
        "set v to get volume settings\n"
        'return (output volume of v as text) & "," & (output muted of v as text)'
    )
    level, muted = out.split(",")
    return (int(level) if level.isdigit() else None), muted == "true"


def set_volume(percent: int) -> None:
    _osascript(f"set volume output volume {max(0, min(100, int(percent)))}")


def toggle_mute() -> bool:
    _, muted = get_volume()
    _osascript(f"set volume output muted {'false' if muted else 'true'}")
    return not muted
