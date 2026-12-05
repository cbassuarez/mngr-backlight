import pytest

from mngr_backlight.pattern import Pattern


def peaks(pattern: Pattern, waiting: int, step: float = 0.005) -> int:
    """Count local maxima over one cycle: the number of pulses a person would see."""
    cycle = pattern.cycle_seconds(waiting)
    levels = [pattern.level_at(i * step, waiting) for i in range(int(cycle / step))]
    return sum(1 for a, b, c in zip(levels, levels[1:], levels[2:]) if b > a and b >= c and b > 0.9)


@pytest.mark.parametrize("waiting", [1, 2, 3, 5])
def test_one_pulse_per_waiting_agent(waiting):
    assert peaks(Pattern(), waiting) == waiting


def test_pulses_are_capped():
    assert peaks(Pattern(max_pulses=3), 7) == 3


def test_nothing_waiting_has_no_cycle():
    pattern = Pattern()
    assert pattern.cycle_seconds(0) == 0.0
    assert pattern.level_at(1.0, 0) == pattern.floor


def test_pulse_shape_stays_between_floor_and_peak():
    pattern = Pattern(floor=0.2, peak=0.8)
    levels = [pattern.level_at(i * 0.01, 2) for i in range(1000)]
    assert min(levels) == pytest.approx(0.2)
    assert max(levels) == pytest.approx(0.8, abs=1e-3)


def test_pulse_starts_and_ends_at_floor_with_no_jump():
    pattern = Pattern()
    assert pattern.level_at(0.0, 1) == pytest.approx(0.0)
    assert pattern.level_at(pattern.pulse_seconds - 1e-6, 1) == pytest.approx(0.0, abs=1e-6)
    assert pattern.level_at(pattern.pulse_seconds / 2, 1) == pytest.approx(1.0)


def test_rest_follows_the_group():
    pattern = Pattern()
    rest_start = 2 * pattern.pulse_seconds + pattern.gap_seconds
    assert pattern.level_at(rest_start + pattern.rest_seconds / 2, 2) == pattern.floor


def test_invalid_levels_are_rejected():
    with pytest.raises(ValueError):
        Pattern(floor=0.9, peak=0.1)
