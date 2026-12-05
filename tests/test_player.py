from mngr_backlight.pattern import Pattern
from mngr_backlight.player import Player


class FakeBacklight:
    def __init__(self, level: float) -> None:
        self.level = level
        self.is_idle_dimming_suspended = False
        self.writes: list[float] = []

    def set_level(self, level: float, fade_ms: int = 0) -> bool:
        self.level = level
        self.writes.append(level)
        return True

    def suspend_idle_dimming(self, is_suspended: bool) -> bool:
        self.is_idle_dimming_suspended = is_suspended
        return True


def test_nothing_waiting_never_touches_the_backlight():
    backlight = FakeBacklight(0.4)
    player = Player(backlight, Pattern())
    for frame in range(100):
        player.show(0, frame * 0.02)
    assert backlight.writes == []
    assert not backlight.is_idle_dimming_suspended


def test_waiting_pulses_then_restores_your_level():
    backlight = FakeBacklight(0.4)
    player = Player(backlight, Pattern())
    for frame in range(150):
        player.show(1, frame * 0.02)
    assert backlight.is_idle_dimming_suspended
    assert max(backlight.writes) > 0.95
    player.show(0, 3.0)
    assert backlight.level == 0.4
    assert not backlight.is_idle_dimming_suspended


def test_release_is_safe_to_call_twice():
    backlight = FakeBacklight(0.25)
    player = Player(backlight, Pattern())
    player.show(2, 0.0)
    player.release()
    player.release()
    assert backlight.level == 0.25
    assert backlight.writes.count(0.25) == 1
