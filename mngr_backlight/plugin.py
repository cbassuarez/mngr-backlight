"""mngr plugin entry point: registers ``mngr backlight``."""

from __future__ import annotations

from collections.abc import Sequence

import click
from imbue.mngr import hookimpl

from mngr_backlight.cli import backlight


@hookimpl
def register_cli_commands() -> Sequence[click.Command] | None:
    """Register the backlight command with mngr."""
    return [backlight]
