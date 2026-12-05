"""Plays the pulse pattern on a keyboard and gives the backlight back afterwards."""

from __future__ import annotations

from typing import Protocol

from mngr_backlight.pattern import Pattern


class Backlight(Protocol):
    @property
    def level(self) -> float: ...

    def set_level(self, level: float, fade_ms: int = 0) -> bool: ...

    def suspend_idle_dimming(self, is_suspended: bool) -> bool: ...


class Player:
    """Shows ``waiting`` agents on the backlight, frame by frame.

    The first frame with agents waiting saves the level you had set and keeps
    macOS from dimming an idle keyboard. When nothing is waiting, or on
    ``release()``, the saved level comes back and idle dimming resumes.
    """

    def __init__(self, backlight: Backlight, pattern: Pattern, frame_ms: int = 20) -> None:
        self._backlight = backlight
        self._pattern = pattern
        self._frame_ms = frame_ms
        self._saved_level: float | None = None
        self._started_at = 0.0
        self._waiting = 0
        self._last_level: float | None = None

    @property
    def is_showing(self) -> bool:
        return self._saved_level is not None

    def show(self, waiting: int, now: float) -> None:
        if waiting <= 0:
            self.release()
            return
        if self._saved_level is None:
            self._saved_level = self._backlight.level
            self._backlight.suspend_idle_dimming(True)
            self._started_at = now
        elif waiting != self._waiting:
            self._started_at = now  # start a fresh cycle so the count reads cleanly
        self._waiting = waiting
        level = round(self._pattern.level_at(now - self._started_at, waiting), 3)
        if level != self._last_level:
            self._backlight.set_level(level, fade_ms=self._frame_ms)
            self._last_level = level

    def release(self) -> None:
        if self._saved_level is None:
            return
        self._backlight.set_level(self._saved_level, fade_ms=300)
        self._backlight.suspend_idle_dimming(False)
        self._saved_level = None
        self._last_level = None
        self._waiting = 0
