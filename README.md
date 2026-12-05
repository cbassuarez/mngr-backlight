# mngr-backlight

A [mngr](https://github.com/imbue-ai/mngr) plugin that pulses your MacBook's
keyboard backlight once for each agent waiting for you.

One agent waiting: the keyboard breathes once, then rests. Three waiting:
three pulses, then a rest. You can count blocked agents from across the room
without opening a terminal, and when nothing is waiting your backlight goes
back to the level you had.

## Install

Needs mngr 0.3.1 or later, which needs Python 3.12 or later:

```bash
uv tool install imbue-mngr --python 3.12   # skip if `mngr --version` already says 0.3.1+
mngr plugin add --git https://github.com/cbassuarez/mngr-backlight.git
```

If uv picks Python 3.11, it quietly installs mngr 0.2.2, the last release for
3.11, and this plugin will refuse to install.

## Use

```bash
mngr backlight            # watch until Ctrl+C
mngr backlight --test 3   # preview the pattern for 3 waiting agents, then exit
```

| Option | Default | What it does |
| --- | --- | --- |
| `--floor` | `0.0` | Backlight level between pulses while agents wait (0 is off, 1 is full) |
| `--peak` | `1.0` | Backlight level at the top of each pulse |
| `--max-pulses` | `5` | Most pulses per cycle |
| `--test N` | | Play the pattern for N waiting agents twice, restore, exit |

## How it works

`mngr backlight` follows the event stream that `mngr observe` writes, through
mngr's own `ObserveEventFollower`, and starts an observer if none is running.
It folds three events: `AGENTS_FULL_STATE` snapshots (at startup and every five
minutes) replace the whole picture, `AGENT_STATE` updates one agent, and
`AGENT_REMOVED` drops a destroyed one. An agent counts as waiting when mngr
reports it `WAITING`: its process is alive but it is not working, usually
because it needs your input. If the stream stops (the observer dies), the
keyboard goes back to your level instead of pulsing stale news.

The light is as quick as `mngr observe`. Agents whose hooks append an
activity event when a turn starts or ends, as mngr's Claude hooks do, show up
within a second: in testing, the keyboard started pulsing 0.7 to 0.8 s after
an agent finished its turn. An agent that reports no activity is caught at the
next full snapshot, within five minutes.

The backlight is driven through `KeyboardBrightnessClient` in Apple's private
CoreBrightness framework, the same interface the brightness keys use, called
through the Objective-C runtime with ctypes. A write takes about 10
microseconds, so the pulse is drawn at 50 frames a second.

The plugin never saves a setting. Brightness writes pass `commit: NO`, idle
dimming is suspended only while agents wait, and your level and idle dimming
come back when nothing is waiting, on Ctrl+C, and on SIGTERM.

## Limits

- macOS on a Mac with a backlit built-in keyboard. Elsewhere it says so and exits.
- CoreBrightness is private, so a macOS update could change it. Tested on
  macOS 27.2 (MacBook Pro, M4 Pro) with mngr 0.3.1.
- If you change the backlight yourself while it pulses, the level you had
  before the pulsing started comes back.

## Development

```bash
uv run --no-project --with pytest python -m pytest
mngr plugin add --path .
```

MIT license.
