import pytest

from app.mouse import MouseController, pose
from tests.test_gestures import hand

SIZE = (640, 480)
POINT = hand(up=("index",))
SCROLL = hand(up=("index", "middle"))
PINCH = hand(thumb=(-55, -158), index_tip=(-50, -160))
OPEN = hand(up=("index",), thumb=(-110, -90))
RIGHT = hand(up=("index",), thumb=(0, -160))
RIGHT[12] = (3, -165)


class FakePointer:
    def __init__(self):
        self.log, self.pos = [], (700.0, 400.0)

    def bounds(self): return (0, 0, 1440, 900)
    def position(self): return self.pos

    def move(self, pos, dragging=False):
        self.pos = pos
        self.log.append(("drag" if dragging else "move", pos))

    def down(self, pos, clicks=1): self.log.append(("down", clicks))
    def up(self, pos, clicks=1): self.log.append(("up", clicks))
    def right_click(self, pos): self.log.append(("right", pos))
    def scroll(self, pixels): self.log.append(("scroll", pixels))


class Rig:
    def __init__(self):
        self.out, self.actions, self.now = FakePointer(), [], 0.0
        self.mouse = MouseController(self.out, self.actions.append)

    def show(self, points, frames, at=(320, 340), enabled=True):
        for _ in range(frames):
            self.now += 1 / 30
            p = points and [(x + at[0], y + at[1]) for x, y in points]
            self.result = self.mouse.update(p, SIZE, self.now, enabled)

    def count(self, kind):
        return sum(1 for entry in self.out.log if entry[0] == kind)


@pytest.fixture
def rig():
    return Rig()


@pytest.mark.parametrize(
    "points,expected",
    [(POINT, "move"), (OPEN, "move"), (SCROLL, "scroll"), (PINCH, "click"),
     (RIGHT, "right_click"), (hand(), None),
     (hand(up=("index", "middle", "ring", "little"), thumb=(-90, -90)), None)],
)
def test_pose(points, expected):
    assert pose(points) == expected


def test_pointing_moves_and_stays_on_screen(rig):
    rig.show(POINT, 30, at=(320, 340))
    first = rig.out.pos
    rig.show(POINT, 60, at=(420, 340))
    assert rig.out.pos[0] > first[0] + 200
    rig.show(POINT, 120, at=(2000, 2000))
    x, y = rig.out.pos
    assert 1400 < x <= 1439 and 860 < y <= 899


def test_short_pinch_clicks_without_moving(rig):
    rig.show(POINT, 20)
    before = rig.out.pos
    rig.show(PINCH, 7)
    rig.show(OPEN, 1)
    assert [e for e in rig.out.log if e[0] != "move"] == [("down", 1), ("up", 1)]
    assert rig.out.pos == before


def test_two_quick_pinches_double_click(rig):
    rig.show(POINT, 30)
    for _ in range(2):
        rig.show(PINCH, 7)
        rig.show(OPEN, 5)
    assert rig.actions == ["click", "double_click"]
    assert ("down", 2) in rig.out.log


def test_long_pinch_drags_without_a_jump(rig):
    rig.show(PINCH, 20, at=(320, 340))
    drags = [e[1] for e in rig.out.log if e[0] == "drag"]
    assert drags and abs(drags[0][0] - 700) < 2
    rig.show(PINCH, 30, at=(400, 340))
    assert rig.out.pos[0] > 800
    rig.show(OPEN, 3)
    assert (rig.count("down"), rig.count("up")) == (1, 1)
    assert rig.actions == ["drag"]


@pytest.mark.parametrize("how", ["hand_lost", "control_off", "stopped"])
def test_button_is_always_released(rig, how):
    rig.show(PINCH, 20)
    assert (rig.count("down"), rig.count("up")) == (1, 0)
    if how == "hand_lost":
        rig.show(None, 15)
    elif how == "control_off":
        rig.show(PINCH, 1, enabled=False)
    else:
        rig.mouse.release()
    assert rig.count("up") == 1


def test_right_click_happens_once(rig):
    rig.show(RIGHT, 30)
    assert rig.count("right") == 1 and rig.count("down") == 0


def test_scroll_direction_and_rest(rig):
    rig.show(SCROLL, 20, at=(320, 340))
    assert rig.count("scroll") == 0
    rig.show(SCROLL, 15, at=(320, 290))
    assert sum(e[1] for e in rig.out.log if e[0] == "scroll") > 100
    rig.out.log.clear()
    rig.show(SCROLL, 15, at=(320, 390))
    assert sum(e[1] for e in rig.out.log if e[0] == "scroll") < -100


def test_practice_mode_touches_nothing(rig):
    for points in (POINT, PINCH, OPEN, RIGHT, OPEN, SCROLL):
        rig.show(points, 20, enabled=False)
    rig.show(SCROLL, 20, at=(320, 250), enabled=False)
    assert rig.out.log == [] and rig.actions == []


def test_switching_mode_turns_control_off(monkeypatch):
    from app import main

    monkeypatch.setattr("app.pointer.ensure_permission", lambda: None)
    e = main.engine
    e.set_control(True)
    e.set_mode("mouse")
    assert e.snapshot()["control_enabled"] is False
    e.set_control(True)
    e.set_mode("media")
    assert e.snapshot()["control_enabled"] is False


def test_missing_permission_keeps_control_off(monkeypatch):
    from app import main

    def deny():
        raise RuntimeError("no permission")

    monkeypatch.setattr("app.pointer.ensure_permission", deny)
    main.engine.set_mode("mouse")
    with pytest.raises(RuntimeError):
        main.engine.set_control(True)
    assert main.engine.snapshot()["control_enabled"] is False
    main.engine.set_mode("media")
