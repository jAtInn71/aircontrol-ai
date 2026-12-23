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


def test_gestures_drive_volume_and_mute(monkeypatch):
    shown = {"points": hand(up=("index",), thumb=(-130, -90))}  # wide pinch
    fake_vision(monkeypatch, shown)
    volumes, mutes, events = [], [], []
    monkeypatch.setattr(engine_module.actions, "set_volume", volumes.append)
    monkeypatch.setattr(engine_module.actions, "toggle_mute", lambda: mutes.append(1) or True)

    e = engine_module.Engine(lambda *event: events.append(event))
    e.start()
    try:
        assert wait_for(lambda: e.snapshot()["gesture"] == "pinch")
        assert volumes == []  # control is still off
        e.set_control(True)
        assert wait_for(lambda: volumes and volumes[-1] == 100)
        shown["points"] = hand(thumb=(-55, -158), index_tip=(-50, -160))  # closed pinch
        assert wait_for(lambda: volumes[-1] <= 3)
        shown["points"] = hand()  # fist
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
