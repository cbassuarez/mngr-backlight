"""The pulse pattern: one pulse per waiting agent, then a rest.

With one agent waiting the keyboard breathes once and rests; with three it
pulses three times and rests, so you can count blocked agents from across
the room without opening anything.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Pattern:
    pulse_seconds: float = 0.7
    gap_seconds: float = 0.25
    rest_seconds: float = 1.6
    max_pulses: int = 5
    floor: float = 0.0
    peak: float = 1.0

    def __post_init__(self) -> None:
        if not 0.0 <= self.floor <= self.peak <= 1.0:
            raise ValueError("expected 0 <= floor <= peak <= 1")
        if self.pulse_seconds <= 0 or self.gap_seconds < 0 or self.rest_seconds < 0:
            raise ValueError("pulse must be positive; gap and rest cannot be negative")
        if self.max_pulses < 1:
            raise ValueError("max_pulses must be at least 1")

    def pulses_for(self, waiting: int) -> int:
        """How many pulses a cycle has: one per waiting agent, capped at max_pulses."""
        return min(max(waiting, 0), self.max_pulses)

    def cycle_seconds(self, waiting: int) -> float:
        pulses = self.pulses_for(waiting)
        if pulses == 0:
            return 0.0
        return pulses * self.pulse_seconds + (pulses - 1) * self.gap_seconds + self.rest_seconds

    def level_at(self, elapsed: float, waiting: int) -> float:
        """The backlight level ``elapsed`` seconds into the pattern for ``waiting`` agents."""
        pulses = self.pulses_for(waiting)
        if pulses == 0:
            return self.floor
        within_cycle = max(elapsed, 0.0) % self.cycle_seconds(waiting)
        slot = self.pulse_seconds + self.gap_seconds
        index = int(within_cycle // slot)
        if index >= pulses:
            return self.floor
        within_pulse = within_cycle - index * slot
        if within_pulse >= self.pulse_seconds:
            return self.floor
        # A raised cosine rises from the floor to the peak and back, with no hard edges.
        shape = 0.5 - 0.5 * math.cos(2.0 * math.pi * within_pulse / self.pulse_seconds)
        return self.floor + (self.peak - self.floor) * shape
