"""Keep the usage figures that Claude Code hands to a status line in files that every session can read.

As part of the person's status line (the recipe: `references/limit-recovery.md`, "Keep the usage
figures in a file") it reads the host's JSON on standard input, saves each window's share and reset,
and prints one short line of them. It always ends with 0, and on any fault it prints nothing on
standard output, because the host blanks a status line whose command fails.

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/usage_status_line.py" --read

prints the newest reading for a session about to start a wave. Exit 0: a reading. Exit 2: none, with
the reason. A figure that last moved more than ten minutes ago, or whose window has been reset since,
is none, and so are two young readings whose weeks are reset at different times: two accounts.

Each session writes one file of its own, `usage-figures/<session id>.json` in Claude Code's
configuration folder (`CLAUDE_CONFIG_DIR`, else `~/.claude`), with two times: when the script last ran
and when a figure last moved. Only the second one gives the age, because an idle session goes on
repeating its last figures; for the same reason the newest reading is that of the session whose
figures moved last. It reads no sign-in and calls no address.

The input is `rate_limits.<window>.used_percentage` (0 to 100) and `.resets_at` (epoch seconds), for
subscribers and after a session's first answer, since Claude Code 2.1.80
(https://code.claude.com/docs/en/statusline, read 2026-12-31).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import NamedTuple, cast

FOLDER = "usage-figures"
OLDEST = 10 * 60  # seconds since a figure moved; an older reading counts as none
KEPT = 8 * 24 * 3600  # seconds; past the longest window a session's file says nothing
YEAR_3000 = 32_503_680_000  # a reset past it is not in seconds, so no reset is known
SAME_RESET = 3600  # seconds; weeks reset further apart than this are two accounts'
SHORT = {"five_hour": "5h", "seven_day": "7d", "spend_limit": "spend"}
SESSION = re.compile(r"[A-Za-z0-9-]{1,80}")


class Window(NamedTuple):
    share: float
    resets_at: float


class Reading(NamedTuple):
    windows: dict[str, Window]
    moved_at: float
    ran_at: float


def _object(value: object) -> dict[str, object]:
    return cast("dict[str, object]", value) if isinstance(value, dict) else {}


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def _windows(value: object) -> dict[str, Window]:
    """The windows that hold both figures; one without them is left out."""
    found: dict[str, Window] = {}
    for name, held in _object(value).items():
        share = _number(_object(held).get("used_percentage"))
        resets_at = _number(_object(held).get("resets_at"))
        if share is not None and resets_at is not None and resets_at < YEAR_3000:
            found[name] = Window(share, resets_at)
    return found


def folder() -> Path:
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config) if config else Path.home() / ".claude") / FOLDER


def load(path: Path) -> Reading | None:
    """What one session's file holds, or None when it cannot be read as such a file."""
    try:
        held = _object(json.loads(path.read_bytes()))
    except (OSError, ValueError):
        return None
    windows = _windows(held.get("windows"))
    moved_at, ran_at = _number(held.get("moved_at")), _number(held.get("ran_at"))
    if not windows or moved_at is None or ran_at is None:
        return None
    return Reading(windows, moved_at, ran_at)


def _readings() -> list[Reading]:
    return [r for path in folder().glob("*.json") if (r := load(path))]


def save(session: str, windows: dict[str, Window], now: float) -> None:
    place = folder()
    path = place / f"{session}.json"
    before = load(path)
    # A window that is gone has only been reset; one with a new figure came with an answer. A new
    # session may repeat the figures of an older one, so they are as old as that one's.
    moved_at = min(
        (
            known.moved_at
            for known in ([before] if before else _readings())
            if all(known.windows.get(name) == w for name, w in windows.items())
        ),
        default=now,
    )
    if not path.exists():
        place.mkdir(parents=True, exist_ok=True)
        for old in place.glob("*.json*"):
            if now - old.stat().st_mtime > KEPT:
                old.unlink(missing_ok=True)
    content = {
        "windows": {
            name: {"used_percentage": w.share, "resets_at": w.resets_at}
            for name, w in windows.items()
        },
        "moved_at": moved_at,
        "ran_at": now,
    }
    # Swapped in whole, so no reader meets half a file; only this session writes this name.
    fresh = path.with_suffix(".json.new")
    fresh.write_text(json.dumps(content), encoding="utf-8")
    fresh.replace(path)


def newest(now: float) -> Reading | None:
    """The reading of the session whose figures moved last, less each window reset since."""
    readings = _readings()
    if not readings:
        return None
    last = max(readings, key=lambda reading: reading.moved_at)
    open_ones = {name: w for name, w in last.windows.items() if w.resets_at > now}
    return last._replace(windows=open_ones)


def _two_accounts(now: float) -> bool:
    weeks = [
        week.resets_at
        for r in _readings()
        if now - r.moved_at <= OLDEST
        and (week := r.windows.get("seven_day"))
        and week.resets_at > now
    ]
    return bool(weeks) and max(weeks) - min(weeks) > SAME_RESET


def _clock(moment: float, now: float) -> str:
    form = "%H:%M" if moment - now < 24 * 3600 else "%a %d %b %H:%M"
    return time.strftime(form, time.localtime(moment))


def _share(window: Window) -> str:
    return f"{round(window.share, 1):g}%"


def status_line(now: float) -> str:
    """Save what standard input holds, and the line to print, empty when there is no figure."""
    given = _object(json.loads(sys.stdin.buffer.read()))
    windows = _windows(given.get("rate_limits"))
    if not windows:
        return ""
    session = given.get("session_id")
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        raise ValueError("no session id to name the file by")
    save(session, windows, now)
    reading = newest(now)
    if reading is None or not reading.windows:
        return ""
    parts = [
        f"{SHORT.get(name, name)} {_share(w)} until {_clock(w.resets_at, now)}"
        for name, w in reading.windows.items()
    ]
    age = now - reading.moved_at
    old = f" ({age / 60:.0f} min old)" if age > OLDEST else ""
    return "usage " + ", ".join(parts) + old


def read(now: float) -> int:
    reading = newest(now)
    age = now - reading.moved_at if reading else 0.0
    if reading is None:
        reason = f"no session has saved a figure in {folder()}"
    elif not reading.windows:
        reason = "each window has been reset since its last figure"
    elif not 0 <= age <= OLDEST:
        ran = (now - reading.ran_at) / 60
        reason = (
            f"the newest figures moved {age / 60:.0f} min ago, and that session's status line "
            f"last ran {ran:.0f} min ago"
        )
    elif _two_accounts(now):
        reason = "two accounts are in use"
    else:
        if "five_hour" not in reading.windows:
            print("five_hour: no reading")
        for name, w in reading.windows.items():
            left = (w.resets_at - now) / 60
            print(
                f"{name}: {_share(w)} used, resets in {left:.0f} min ({_clock(w.resets_at, now)})"
            )
        print(f"moved {age / 60:.0f} min ago")
        print(
            "from the session whose figures moved last; after a change of account it may be "
            "the other account's"
        )
        return 0
    print(f"NO READING: {reason}")
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Save a status line's usage figures, or --read the newest."
    )
    parser.add_argument("--read", action="store_true", help="print the newest reading")
    args = parser.parse_args(argv)
    now = time.time()
    if args.read:
        return read(now)
    try:
        line = status_line(now)
        if line:
            print(line)
    except Exception as error:
        # Whatever is wrong here, the person's own status line must not go blank for it.
        print(f"usage figures not saved: {type(error).__name__}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
