"""Computer control. macOS only for now; Windows gets its own adapter later."""
import ctypes
import subprocess
import sys

SUPPORTED = sys.platform == "darwin"
MIN_BRIGHTNESS = 5  # never turn the screen black


def _require_mac() -> None:
    if not SUPPORTED:
        raise RuntimeError("Computer control currently works on macOS only.")


def _osascript(script: str) -> str:
    _require_mac()
    result = subprocess.run(
        ["osascript", "-e", script], capture_output=True, text=True, timeout=5
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "macOS refused the command.")
    return result.stdout.strip()


# --- Sound: CoreAudio directly, because starting osascript takes too long to follow a hand. ---

if SUPPORTED:
    _audio = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")


class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


def _address(selector: str, scope: str):
    return ctypes.byref(
        _Address(int.from_bytes(selector.encode(), "big"), int.from_bytes(scope.encode(), "big"), 0)
    )


def _audio_get(device: int, selector: str, kind, scope: str = "outp"):
    value, size = kind(), ctypes.c_uint32(ctypes.sizeof(kind))
    failed = _audio.AudioObjectGetPropertyData(
        ctypes.c_uint32(device), _address(selector, scope), 0, None,
        ctypes.byref(size), ctypes.byref(value),
    )
    return None if failed else value.value


def _audio_set(selector: str, value) -> bool:
    return not _audio.AudioObjectSetPropertyData(
        ctypes.c_uint32(_output_device()), _address(selector, "outp"), 0, None,
        ctypes.c_uint32(ctypes.sizeof(value)), ctypes.byref(value),
    )


def _output_device() -> int:
    return _audio_get(1, "dOut", ctypes.c_uint32, "glob") or 0


def get_volume() -> tuple[int | None, bool]:
    """Volume is None when the output device (e.g. HDMI) has no software volume."""
    _require_mac()
    device = _output_device()
    level = _audio_get(device, "vmvc", ctypes.c_float)
    muted = _audio_get(device, "mute", ctypes.c_uint32)
    if level is not None and muted is not None:
        return round(level * 100), bool(muted)
    out = _osascript(
        "set v to get volume settings\n"
        'return (output volume of v as text) & "," & (output muted of v as text)'
    )
    text, muted_text = out.split(",")
    return (int(text) if text.isdigit() else None), muted_text == "true"


def set_volume(percent: int) -> None:
    """Also unmutes when the volume is above zero, like the volume keys do."""
    _require_mac()
    percent = max(0, min(100, int(percent)))
    if not _audio_set("vmvc", ctypes.c_float(percent / 100)):
        _osascript(f"set volume output volume {percent}")
    if percent and get_volume()[1]:
        set_muted(False)


def set_muted(muted: bool) -> None:
    _require_mac()
    if not _audio_set("mute", ctypes.c_uint32(muted)):
        _osascript(f"set volume output muted {'true' if muted else 'false'}")


def toggle_mute() -> bool:
    _, muted = get_volume()
    set_muted(not muted)
    return not muted


# --- Screen: macOS has no public call for this, so it uses the one its own settings use. ---


def _screen():
    _require_mac()
    try:
        import Quartz

        services = ctypes.CDLL(
            "/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices"
        )
        _, displays, _ = Quartz.CGGetActiveDisplayList(16, None, None)
        for display in displays:
            if Quartz.CGDisplayIsBuiltin(display):
                return services, ctypes.c_uint32(display)
    except (ImportError, OSError):
        pass
    raise RuntimeError("The brightness of this screen cannot be changed. Only the Mac's own screen works.")


def get_brightness() -> int:
    services, display = _screen()
    value = ctypes.c_float()
    if services.DisplayServicesGetBrightness(display, ctypes.byref(value)):
        raise RuntimeError("macOS did not report the screen brightness.")
    return round(value.value * 100)


def set_brightness(percent: int) -> None:
    services, display = _screen()
    percent = max(MIN_BRIGHTNESS, min(100, int(percent)))
    if services.DisplayServicesSetBrightness(display, ctypes.c_float(percent / 100)):
        raise RuntimeError("macOS refused to change the screen brightness.")
