from app.dial import Dial


def run(dial, move, values, start=0.0, step=1 / 30):
    now, levels = start, []
    for value in values:
        now += step
        levels.append(move(value, now))
    return levels, now


def test_taking_hold_does_not_change_the_level():
    dial = Dial(40, 0)
    levels, _ = run(dial, lambda v, now: dial.pinch(v, now), [100] * 6)
    assert set(levels) == {40}


def test_pinch_glides_and_reaches_both_ends():
    dial = Dial(40, 0)
    levels, now = run(dial, lambda v, now: dial.pinch(v, now), [95] * 60)
    assert levels[-1] == 100
    assert max(b - a for a, b in zip(levels, levels[1:])) <= 4
    levels, _ = run(dial, lambda v, now: dial.pinch(v, now), [5] * 60, now)
    assert levels[-1] == 0


def test_jitter_does_not_move_a_steady_level():
    dial = Dial(50, 0)
    _, now = run(dial, lambda v, now: dial.pinch(v, now), [50] * 30)
    levels, _ = run(dial, lambda v, now: dial.pinch(v, now), [51, 49, 50, 51] * 10, now)
    assert len(set(levels)) == 1


def test_letting_go_restores_the_level_from_before():
    dial = Dial(50, 0)
    _, now = run(dial, lambda v, now: dial.pinch(v, now), [70] * 60)
    steady = round(dial.level)
    run(dial, lambda v, now: dial.pinch(v, now), [60, 40, 20, 5, 0], now)
    assert dial.level < steady - 5
    assert dial.release() == steady


def test_sliding_follows_the_hand_but_not_a_dropped_hand():
    dial = Dial(50, 0)
    slide = lambda y, now: dial.slide(y, 100, now)
    levels, now = run(dial, slide, [300] * 15)
    assert levels[-1] == 50
    levels, now = run(dial, slide, [300 - 4 * i for i in range(26)] + [200] * 15, now)
    assert 85 <= levels[-1] <= 92  # one palm length up
    levels, _ = run(dial, slide, [260, 320, 380, 440], now)
    assert levels[-1] == round(dial.level) and levels[-1] >= 85
