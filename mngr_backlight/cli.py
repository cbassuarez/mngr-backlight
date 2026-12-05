"""``mngr backlight``: pulse the keyboard backlight while agents wait for you."""

from __future__ import annotations

import shutil
import signal
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import click
from imbue.concurrency_group.local_process import RunningProcess
from imbue.mngr.api.observe import (
    ObserveEventFollower,
    ObserveLockProbeError,
    get_default_events_base_dir,
    is_observe_writer_running,
)
from imbue.mngr.cli.common_opts import add_common_options, setup_command_context
from imbue.mngr.cli.output_helpers import write_human_line
from imbue.mngr.config.data_types import CommonCliOptions, MngrContext
from loguru import logger

from mngr_backlight.keyboard import BacklightUnavailable, KeyboardBacklight
from mngr_backlight.pattern import Pattern
from mngr_backlight.player import Player
from mngr_backlight.tracker import WaitingTracker

FRAME_SECONDS = 0.02
# How long to wait for an observer we launched to take its lock.
OBSERVER_START_TIMEOUT_SECONDS = 30.0


class BacklightCliOptions(CommonCliOptions):
    test: int | None = None
    floor: float = 0.0
    peak: float = 1.0
    max_pulses: int = 5


def _observe_is_running(events_base_dir: Path) -> bool:
    """Whether a ``mngr observe`` process is already writing events for this host dir."""
    try:
        return is_observe_writer_running(events_base_dir)
    except ObserveLockProbeError as error:
        # Unknown either way. Starting our own observer is safe: if one is in
        # fact running, ours fails to take the lock and exits, and we say so.
        logger.warning("Could not tell whether mngr observe is running: {}", error)
        return False


def _mngr_executable() -> str:
    # Prefer the mngr next to the interpreter running this plugin, so the
    # observer matches this install even when ~/.local/bin is not on PATH.
    beside = Path(sys.executable).with_name("mngr")
    if beside.exists():
        return str(beside)
    return shutil.which("mngr") or "mngr"


@contextmanager
def _ensure_observe(mngr_ctx: MngrContext, events_base_dir: Path) -> Iterator[RunningProcess | None]:
    """Start ``mngr observe`` in the background unless one is already running."""
    if _observe_is_running(events_base_dir):
        write_human_line("Using the mngr observe process that is already running")
        yield None
        return
    write_human_line("Starting mngr observe in the background...")
    process = mngr_ctx.concurrency_group.run_process_in_background(
        [_mngr_executable(), "observe", "--quiet"],
        is_checked_by_group=False,
    )
    try:
        yield process
    finally:
        process.terminate()


def _describe(waiting: tuple[str, ...]) -> str:
    if not waiting:
        return "No agents waiting"
    noun = "agent" if len(waiting) == 1 else "agents"
    return f"{len(waiting)} {noun} waiting: {', '.join(waiting)}"


class _SharedView:
    """The waiting agents, folded by mngr's follower thread and read by the light loop."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tracker = WaitingTracker()
        self._version = 0

    def on_line(self, line: str) -> None:
        with self._lock:
            # The follower starts every fold at a full snapshot, so the first line
            # always counts as news even when nobody is waiting.
            if self._tracker.apply_line(line) or self._version == 0:
                self._version += 1

    def read(self) -> tuple[int, tuple[str, ...]]:
        """A change counter (0 until the first snapshot) and the waiting agents."""
        with self._lock:
            return self._version, self._tracker.waiting()


def follow_and_show(
    events_base_dir: Path,
    player: Player,
    stop_event: threading.Event,
    observe_process: RunningProcess | None = None,
) -> None:
    """Follow the observer's event stream and show waiting agents until stopped."""
    if observe_process is not None:
        # Give an observer we just launched time to take its lock, so the follower's
        # first read finds it instead of reporting an outage and backing off.
        deadline = time.monotonic() + OBSERVER_START_TIMEOUT_SECONDS
        while (
            not stop_event.is_set()
            and observe_process.returncode is None
            and time.monotonic() < deadline
            and not _observe_is_running(events_base_dir)
        ):
            stop_event.wait(0.1)
    view = _SharedView()
    # require_writer=False: if the observer is still not up, keep going. The
    # follower logs the outage itself and attaches at the first tick that finds one.
    follower = ObserveEventFollower(events_base_dir=events_base_dir, on_line=view.on_line, require_writer=False)
    follower.start()
    shown_version = 0
    try:
        while not stop_event.is_set():
            now = time.monotonic()
            version, waiting = view.read()
            if version != shown_version:
                write_human_line(_describe(waiting))
                shown_version = version
            if observe_process is not None and observe_process.returncode is not None:
                write_human_line("mngr observe exited (code {}); stopping.", observe_process.returncode)
                stderr = observe_process.read_stderr().strip()
                if stderr:
                    write_human_line("observe said: {}", stderr[-2000:])
                return
            # Pulsing from a stream that has stopped would show stale news, so give the
            # keyboard back until it recovers (mngr logs the outage and the recovery).
            is_stream_healthy = follower.is_stream_healthy()
            player.show(len(waiting) if is_stream_healthy else 0, now)
            stop_event.wait(FRAME_SECONDS)
    finally:
        follower.stop()


def preview(player: Player, pattern: Pattern, waiting: int, stop_event: threading.Event, cycles: int = 2) -> None:
    """Play the pattern for ``waiting`` agents a couple of times, without watching anything."""
    started = time.monotonic()
    duration = cycles * pattern.cycle_seconds(waiting)
    while not stop_event.is_set():
        now = time.monotonic()
        if now - started >= duration:
            return
        player.show(waiting, now)
        stop_event.wait(FRAME_SECONDS)


@click.command()
@click.option(
    "--test",
    type=click.IntRange(1, 9),
    default=None,
    help="Preview: play the pattern for N waiting agents twice, restore the backlight, and exit.",
)
@click.option(
    "--floor",
    type=click.FloatRange(0.0, 1.0),
    default=0.0,
    show_default=True,
    help="Backlight level between pulses while agents wait (0 is off, 1 is full).",
)
@click.option(
    "--peak",
    type=click.FloatRange(0.0, 1.0),
    default=1.0,
    show_default=True,
    help="Backlight level at the top of each pulse.",
)
@click.option(
    "--max-pulses",
    type=click.IntRange(1, 9),
    default=5,
    show_default=True,
    help="Most pulses per cycle; more waiting agents than this still show this many.",
)
@add_common_options
@click.pass_context
def backlight(ctx: click.Context, **kwargs: object) -> None:
    """Pulse the keyboard backlight once for each agent waiting for you.

    Watches the event stream from `mngr observe` (starting it if needed). While
    any agent is WAITING, the backlight pulses once per waiting agent and then
    rests; when none are, your own backlight level comes back. Nothing is saved
    as a setting, and Ctrl+C restores the keyboard.

    macOS only: it drives the built-in keyboard through CoreBrightness, the
    private framework behind the brightness keys.
    """
    mngr_ctx, _output_opts, opts = setup_command_context(
        ctx=ctx,
        command_name="backlight",
        command_class=BacklightCliOptions,
    )
    if opts.floor > opts.peak:
        raise click.BadParameter("--floor cannot be above --peak")
    try:
        keyboard = KeyboardBacklight()
    except BacklightUnavailable as error:
        write_human_line("Cannot drive the keyboard backlight: {}", error)
        ctx.exit(1)
        return

    pattern = Pattern(floor=opts.floor, peak=opts.peak, max_pulses=opts.max_pulses)
    player = Player(keyboard, pattern)
    stop_event = threading.Event()
    previous_sigterm = signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
    try:
        if opts.test is not None:
            write_human_line("Previewing the pattern for {} waiting agent(s)...", opts.test)
            preview(player, pattern, opts.test, stop_event)
            return
        events_base_dir = get_default_events_base_dir(mngr_ctx.config)
        write_human_line("Watching for agents waiting for you... (Ctrl+C to stop)")
        with _ensure_observe(mngr_ctx, events_base_dir) as observe_process:
            follow_and_show(
                events_base_dir=events_base_dir,
                player=player,
                stop_event=stop_event,
                observe_process=observe_process,
            )
    except KeyboardInterrupt:
        logger.debug("Received keyboard interrupt")
    finally:
        player.release()
        signal.signal(signal.SIGTERM, previous_sigterm)
    write_human_line("Stopped; keyboard backlight restored")
