"""Runs the real camera loop with fake frames and fake hand landmarks."""
import time
from types import SimpleNamespace as NS

import numpy as np

from app import engine as engine_module
from tests.test_gestures import hand
from tests.test_mouse import FakePointer


class FakeCamera:
    def read(self):
        time.sleep(0.01)
        return True, np.zeros((480, 640, 3), np.uint8)

    def release(self):
        pass


def wait_for(check, seconds=4):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


def fake_vision(monkeypatch, shown):
    class FakeHands:
        def __init__(self, **_): ...
        def __enter__(self): return self
        def __exit__(self, *_): ...
        def process(self, _):
            marks = [NS(x=(x + 320) / 640, y=(y + 400) / 480, z=0.0) for x, y in shown["points"]]
            return NS(
                multi_hand_landmarks=[NS(landmark=marks)],
                multi_handedness=[NS(classification=[NS(score=0.98)])],
            )

    monkeypatch.setattr(engine_module.mp_hands, "Hands", FakeHands)
    monkeypatch.setattr(engine_module.mp_draw, "draw_landmarks", lambda *_: None)
    monkeypatch.setattr(engine_module, "open_camera", lambda _: FakeCamera())


def fake_levels(monkeypatch, volume=50, brightness=50):
    calls = {"volume": [], "brightness": [], "mute": []}
    monkeypatch.setattr(engine_module.actions, "get_volume", lambda: (volume, False))
    monkeypatch.setattr(engine_module.actions, "get_brightness", lambda: brightness)
    monkeypatch.setattr(engine_module.actions, "set_volume", calls["volume"].append)
    monkeypatch.setattr(engine_module.actions, "set_brightness", calls["brightness"].append)
    monkeypatch.setattr(engine_module.actions, "toggle_mute", lambda: calls["mute"].append(1) or True)
    return calls


def test_two_fingers_change_brightness_by_moving(monkeypatch):
    two = hand(up=("index", "middle"))
    shown = {"points": two}
    fake_vision(monkeypatch, shown)
    calls = fake_levels(monkeypatch)
    e = engine_module.Engine(lambda *_: None)
    e.start()
    try:
        assert wait_for(lambda: e.snapshot()["gesture"] == "two_fingers")
        e.set_control(True)
        time.sleep(0.5)
        assert calls["brightness"] == []  # holding still changes nothing
        for step in range(1, 21):
            shown["points"] = [(x, y - 3 * step) for x, y in two]
            time.sleep(0.03)
        assert wait_for(lambda: calls["brightness"] and calls["brightness"][-1] > 60)
        assert calls["volume"] == []
    finally:
        e.stop()


def test_missing_volume_control_is_reported(monkeypatch):
    fake_vision(monkeypatch, {"points": hand(up=("index",), thumb=(-130, -90))})
    calls = fake_levels(monkeypatch, volume=None)
    e = engine_module.Engine(lambda *_: None)
    e.start()
    try:
        assert wait_for(lambda: e.snapshot()["gesture"] == "pinch")
        e.set_control(True)
        assert wait_for(lambda: "no volume control" in (e.snapshot()["error"] or ""))
        assert calls["volume"] == []
    finally:
        e.stop()


def test_gestures_drive_volume_and_mute(monkeypatch):
    shown = {"points": hand(up=("index",), thumb=(-130, -90))}  # wide pinch
    fake_vision(monkeypatch, shown)
    calls, events = fake_levels(monkeypatch), []
    volumes, mutes = calls["volume"], calls["mute"]

    e = engine_module.Engine(lambda *event: events.append(event))
    e.start()
    try:
        assert wait_for(lambda: e.snapshot()["gesture"] == "pinch")
        assert volumes == []  # control is still off
        e.set_control(True)
        assert wait_for(lambda: volumes and volumes[-1] == 100)
        assert volumes[0] < 60  # it glides from 50, it does not jump
        shown["points"] = hand(thumb=(-55, -158), index_tip=(-50, -160))  # closed pinch
        assert wait_for(lambda: volumes[-1] <= 3)
        shown["points"] = hand()  # fist
        assert wait_for(lambda: e.snapshot()["gesture"] == "fist")
        time.sleep(0.6)
        assert not mutes  # a closing pinch looks like a fist for a moment
        assert wait_for(lambda: mutes)
        time.sleep(0.5)
        assert len(mutes) == 1  # holding the fist does not toggle again
        assert any(ev[:2] == ("action", "volume") for ev in events)
    finally:
        e.stop()
    assert e.snapshot()["status"] == "stopped"
    assert e.snapshot()["control_enabled"] is False


def test_mouse_mode_moves_drags_and_lets_go_on_stop(monkeypatch):
    shown = {"points": hand(up=("index",))}
    fake_vision(monkeypatch, shown)
    monkeypatch.setattr(engine_module.pointer, "ensure_permission", lambda: None)
    volumes = []
    monkeypatch.setattr(engine_module.actions, "set_volume", volumes.append)

    e = engine_module.Engine(lambda *_: None)
    e.pointer = FakePointer()
    e.set_mode("mouse")
    e.start()
    try:
        assert wait_for(lambda: e.snapshot()["gesture"] == "move")
        assert e.pointer.log == []  # control is still off
        e.set_control(True)
        assert wait_for(lambda: any(x[0] == "move" for x in e.pointer.log))
        shown["points"] = hand(thumb=(-55, -158), index_tip=(-50, -160))
        assert wait_for(lambda: ("down", 1) in e.pointer.log)
        assert ("up", 1) not in e.pointer.log
    finally:
        e.stop()
    assert ("up", 1) in e.pointer.log
    assert volumes == []  # a pinch must not touch the volume in Mouse mode
