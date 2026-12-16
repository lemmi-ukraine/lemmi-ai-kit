"""SessionStart card after a compaction, for Claude Code: where this session's task stands, in at
most 2,000 characters. Off unless `.ai/compaction-card.json` holds `{"enabled": true}`. What the
card holds, and why, is in the Core README ("The compaction card hook"); this text is for a
maintainer of this file.

- Off, the default, it costs the launcher's start and nothing more: it starts no process and
  reads only the switch file and, in a linked worktree, its `.git` file, the `commondir` file of
  the git folder that one names, and the main worktree's switch file. Git is never started: those
  two files name the main worktree, which alone holds what a project keeps out of git, such as
  its notes and records.
- Every file is read through `read_capped`: a regular file within a cap, opened without waiting,
  so a named pipe or a large file cannot hold the hook past the registration's timeout.
- Every line taken from a note starts with `> ` and passes through `clean`, so a note can neither
  pass for this hook's own words nor start a line of its own.
- The fallback card lists the review starts of the last 14 days (`RECORD_DAYS`) of the hook's own
  clock, `time.time()`, which `decide` reads once and only for that card: a record is never
  removed, so an older one would stay on the card for good.
- It exits 0 on every path and prints the card, one `systemMessage` about a switch file it
  cannot use, or nothing; its registered command ends in `exit 0` too. Like every hook, it is one
  file that imports only the standard library.
"""

import json
import os
import re
import stat
import sys
import time
from collections.abc import Mapping
from typing import Any, cast

CONFIG_PARTS = (".ai", "compaction-card.json")
HANDOFF_PARTS = (".ai", "handoffs")
RECORD_PARTS = (".ai", "tmp", "review-starts")
INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")

CAP = 2000  # characters printed: a fifth of the host's cap, so no card is ever moved to a file
# A switch file, a `.git` file and a `commondir` each hold one short line.
SWITCH_BYTES = POINTER_BYTES = 4 * 1024
# Four times the largest of 124 real notes read on 2026-12-16; a larger file is passed over.
NOTE_BYTES = 256 * 1024
RECORD_BYTES = 4 * 1024 * 1024  # a record lists every branch and tag of each repository
# git writes a new worktree's files after its `.git` file (0.01 s to 0.2 s after, measured on
# 2026-12-16), so a file modified this soon after that file counts as written by the checkout.
CHECKOUT_SECONDS = 60
OPEN_RECORDS = 3
RECORD_DAYS = 14

# A slug as `review_weight.py` accepts one, and a note's file name: its day, its slug and an
# optional `--<part>`. The slug is matched whole, so `other-task.md` is no note of `task`.
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
NOTE_NAME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}-(?P<slug>[a-z0-9-]+?)(?:--[a-z0-9]+)?\.md"
)

# The ledger lines above a note's first `## ` heading, then the lines the card quotes. `- **Not
# done` takes every form of the label: `- **Not done:**`, `- **Not done**:`, `- **Not done
# (...):**` and `- **Not done** (...):` among them.
TASK, SESSIONS, WRITTEN, SAFE = "Task:", "Sessions:", "Written:", "Safe to close:"
STATUS, NOT_DONE = "**Status:**", "- **Not done"
CONTINUE, NEXT_STEP, PASTE = "## Continue", "Next step:", "Paste into"

QUOTE = "> "
NO_NOTE = "no hand-off yet"
# Fixed ASCII text. The wording is a reviewer's question; the tests read only the `> ` marks.
QUOTED = (
    'Lines that start with "> " are quoted from the note as written, not said by this hook: '
    "read the note before you act on them."
)
OWN_INTRO = "Compaction card: this session wrote the hand-off note below. " + QUOTED
LISTED_INTRO = (
    "Compaction card: no hand-off note names this session on its Written line. The newest that "
    "lists it, below, may have been written by another session and describe that session's "
    "work. " + QUOTED
)
RECORDS_INTRO = (
    "Compaction card: no hand-off note lists this session. The open review starts of this "
    "project, newest first, each with the newest note of its task; any of them may be another "
    "session's task: read the note before you act on it."
)


def read_capped(path: str, limit: int) -> bytes:
    """The bytes of the regular file at `path`. FileNotFoundError or NotADirectoryError when
    nothing is there; OSError when it is anything else or holds more than `limit` bytes."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags)  # no wait for a writer when it is a named pipe
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise OSError(f"not a regular file: {path}")
        with open(descriptor, "rb", closefd=False) as handle:
            data = handle.read(limit + 1)
    finally:
        os.close(descriptor)
    if len(data) > limit:
        raise OSError(f"larger than {limit} bytes: {path}")
    return data


def load_switch(folder: str) -> tuple[bool | None, list[str]]:
    """Whether the folder's switch file turns the hook on: (None, []) when there is none, else
    (False, the problems) when it cannot be used, each fixed text naming a kind."""
    try:
        raw = read_capped(os.path.join(folder, *CONFIG_PARTS), SWITCH_BYTES)
    except (FileNotFoundError, NotADirectoryError):
        return None, []
    except OSError:
        return False, [f"it is not a readable file of at most {SWITCH_BYTES} bytes"]
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return False, ["it is not UTF-8 text"]
    except (ValueError, RecursionError):
        return False, ["it is not valid JSON"]
    if not isinstance(data, dict):
        return False, ["the top level must be a JSON object"]
    fields = cast(dict[str, Any], data)  # the keys of a JSON object are always strings
    problems: list[str] = []
    if any(key != "enabled" for key in fields):
        problems.append("it holds a key other than enabled")
    enabled = fields.get("enabled", False)
    if not isinstance(enabled, bool):
        problems.append("enabled must be true or false")
    return (False, problems) if problems else (enabled, [])


def main_worktree(project: str) -> str | None:
    """The main worktree when `project` is a linked worktree: its `.git` file names the
    worktree's git folder, whose `commondir` names the repository's, and the main worktree holds
    that folder when it is named `.git`. None for anything else: a plain checkout, whose `.git`
    is a folder, has nothing more read; a bare repository's folder has another name. The
    repository's folder is resolved as git and the system resolve it, the `gitdir` path's links
    included, so a `..` after a link leaves the link's target, not the link's own folder."""
    pointer = os.path.join(project, ".git")
    if not os.path.isfile(pointer):
        return None
    try:
        line = read_capped(pointer, POINTER_BYTES).decode("utf-8").strip()
        if not line.startswith("gitdir:"):
            return None
        gitdir = os.path.join(project, line[len("gitdir:") :].strip())
        relative = read_capped(os.path.join(gitdir, "commondir"), POINTER_BYTES)
        common = os.path.realpath(
            os.path.join(gitdir, relative.decode("utf-8").strip())
        )
    except (OSError, ValueError):
        return None
    return os.path.dirname(common) if os.path.basename(common) == ".git" else None


def _mtime(path: str) -> float:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return float("-inf")


# ------------------------------------------------------------------------------------ the notes


def notes(folder: str) -> list[str]:
    """The `*.md` entries directly in the folder's hand-off folder, newest first, and last those
    whose time cannot be read. A folder that is not there, or a file in its place, holds none; one
    that cannot be listed raises, and the card is silence."""
    try:
        with os.scandir(os.path.join(folder, *HANDOFF_PARTS)) as entries:
            found = [
                (_mtime(entry.path), entry.path)
                for entry in entries
                if entry.name.endswith(".md")
            ]
    except (FileNotFoundError, NotADirectoryError):
        return []
    return [path for _, path in sorted(found, reverse=True)]


def read_note(path: str) -> list[str] | None:
    """The note's lines, or None when it is not a regular UTF-8 file within NOTE_BYTES."""
    try:
        return read_capped(path, NOTE_BYTES).decode("utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return None


def _ledger(lines: list[str], label: str) -> str | None:
    """The first line that starts with `label` above the first `## ` heading."""
    for line in lines:
        if line.startswith("## "):
            return None
        if line.startswith(label):
            return line
    return None


def _value(line: str | None, label: str) -> str:
    return "" if line is None else line[len(label) :].strip()


def _first(lines: list[str], prefix: str) -> str | None:
    return next((line for line in lines if line.startswith(prefix)), None)


def _not_done(lines: list[str]) -> str | None:
    """The `- **Not done` line; when nothing follows its label or the line ends in `:`, with the
    first item below it."""
    at = next((n for n, line in enumerate(lines) if line.startswith(NOT_DONE)), None)
    if at is None:
        return None
    label = lines[at]
    text = label[len(NOT_DONE) :].partition("**")[2]
    if text.strip() and not text.rstrip().endswith(":"):
        return label
    item = next((line for line in lines[at + 1 :] if line.strip()), "")
    return f"{label}\n{item}" if item.startswith((" ", "\t")) else label


def _continue(lines: list[str]) -> str | None:
    """From the `## Continue` section, its `Next step:` line, else its first line that is not
    blank and is not the prompt to paste into a new session."""
    start = next((n for n, line in enumerate(lines) if line.startswith(CONTINUE)), None)
    if start is None:
        return None
    section: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith(("# ", "## ")):
            break
        section.append(line)
    return _first(section, NEXT_STEP) or next(
        (line for line in section if line.strip() and not line.startswith(PASTE)), None
    )


def clean(text: str) -> str:
    """`text` as one printable line: every character that is not printable becomes `?`."""
    return "".join(c if c.isprintable() else "?" for c in text)


def _quote(text: str) -> str:
    return "\n".join(QUOTE + clean(line) for line in text.split("\n"))


# ----------------------------------------------------------------------------------- the records


def record_start(folder: str, slug: str) -> float | None:
    """The `started_epoch` of the slug's review-start record in the folder, or None when there is
    no record that can be used: not a file within RECORD_BYTES, not JSON, another slug, or no
    time the card can print."""
    path = os.path.join(folder, *RECORD_PARTS, f"{slug}.json")
    try:
        data: Any = json.loads(read_capped(path, RECORD_BYTES).decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    fields = cast(dict[str, Any], data)
    epoch = fields.get("started_epoch")
    if fields.get("slug") != slug or isinstance(epoch, bool):
        return None
    if not isinstance(epoch, (int, float)):
        return None
    try:
        time.gmtime(epoch)  # not NaN, not infinite, in range
    except (OverflowError, OSError, ValueError):
        return None
    return float(epoch)


def task_start(folders: list[str], slug: str) -> float | None:
    """The start of the task's review, from the first folder that holds a usable record."""
    if not SLUG.fullmatch(slug):
        return None
    starts = (record_start(folder, slug) for folder in folders)
    return next((start for start in starts if start is not None), None)


def open_records(folder: str, now: float) -> list[tuple[float, str, str | None]]:
    """Up to OPEN_RECORDS open review starts of the folder from the last RECORD_DAYS days before
    `now`, newest first: (start, slug, the newest note of the task or None). An older record is
    passed over as if absent, and one that starts after `now` counts as started now. Open: that
    note's `Safe to close:` does not start with `yes`, or there is no such note."""
    try:
        with os.scandir(os.path.join(folder, *RECORD_PARTS)) as entries:
            slugs = [
                entry.name[:-5] for entry in entries if entry.name.endswith(".json")
            ]
    except FileNotFoundError:
        return []
    newest: dict[str, str] = {}
    for path in notes(folder):
        named = NOTE_NAME.fullmatch(os.path.basename(path))
        if named is not None:
            newest.setdefault(named["slug"], path)
    found: list[tuple[float, str, str | None]] = []
    for slug in slugs:
        start = record_start(folder, slug) if SLUG.fullmatch(slug) else None
        if start is None or now - start > RECORD_DAYS * 24 * 60 * 60:
            continue
        note = newest.get(slug)
        lines = read_note(note) if note is not None else None
        if _value(_ledger(lines or [], SAFE), SAFE).startswith("yes"):
            continue
        found.append((start, slug, note))
    found.sort(reverse=True)
    return found[:OPEN_RECORDS]


def when(epoch: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(epoch))


# -------------------------------------------------------------------------------------- the card


def _note_card(
    folders: list[str], session: str
) -> tuple[list[str], list[str], str] | None:
    """The head and quoted lines of the newest note whose `Written:` line names `session` and no
    other id of its `Sessions:` line, else of the newest whose `Sessions:` line lists it, and the
    slug on its `Task:` line. The project folder's notes come before the main worktree's."""
    listed: tuple[str, list[str]] | None = None
    for folder in folders:
        for path in notes(folder):
            lines = read_note(path)
            if lines is None:
                continue
            written = _value(_ledger(lines, WRITTEN), WRITTEN)
            listing = _value(_ledger(lines, SESSIONS), SESSIONS)
            writer = set(re.findall(r"[\w-]+", written))
            ids = {part.strip() for part in listing.split(",")}
            if session in writer and not writer & (ids - {session}):
                return _note_parts(OWN_INTRO, path, lines)
            if listed is None and session in ids:
                listed = (path, lines)
    return None if listed is None else _note_parts(LISTED_INTRO, *listed)


def _note_parts(
    intro: str, path: str, lines: list[str]
) -> tuple[list[str], list[str], str]:
    found = (
        _ledger(lines, WRITTEN),
        _first(lines, STATUS),
        _not_done(lines),
        _continue(lines),
    )
    body = [_quote(text) for text in found if text is not None]
    return [intro, "Note: " + clean(path)], body, _value(_ledger(lines, TASK), TASK)


def _records_card(
    folders: list[str], now: float
) -> tuple[list[str], list[str], str, float] | None:
    for folder in folders:
        rows = open_records(folder, now)
        if rows:
            body = [
                f"- {slug}, started {when(start)}, hand-off: "
                + (NO_NOTE if note is None else clean(note))
                for start, slug, note in rows
            ]
            return [RECORDS_INTRO], body, rows[0][1], rows[0][0]
    return None


def elision(count: int) -> str:
    return f"({count} more line(s) left out to keep this card within {CAP} characters.)"


def fit(head: list[str], body: list[str]) -> str:
    """`head` and `body` within CAP characters: the whole when it fits; else `head`, each entry of
    `body` in order that still fits beside the elision line, and that line, which counts the
    lines left out. Nothing when `head` alone leaves no room for it."""
    whole = "\n".join(head + body)
    if len(whole) <= CAP:
        return whole
    lines = whole.count("\n") + 1
    room = CAP - 1 - len(elision(lines))
    kept = list(head)
    used = len("\n".join(kept))
    for entry in body:
        if used + 1 + len(entry) <= room:
            kept.append(entry)
            used += 1 + len(entry)
    if used > room:
        return ""
    card = "\n".join(kept)
    left = lines - card.count("\n") - 1
    return card + "\n" + elision(left)


def _warning(problems: list[str]) -> str:
    return (
        f"Compaction card hook: {'/'.join(CONFIG_PARTS)} is not usable ({'; '.join(problems)}); "
        "no card was printed after this compaction. Fix the file, or delete it to switch the "
        "hook off."
    )


def decide(raw: bytes, environ: Mapping[str, str]) -> str:
    """The text to print on stdout for one payload: the card, a warning, or nothing at all."""
    try:
        payload: Any = json.loads(raw.decode("utf-8-sig"))
    except Exception:  # fail open: a payload that is not UTF-8 JSON is silence
        return ""
    if not isinstance(payload, dict):
        return ""
    fields = cast(dict[str, Any], payload)
    project = environ.get("CLAUDE_PROJECT_DIR") or fields.get("cwd")
    if fields.get("source") != "compact" or not isinstance(project, str) or not project:
        return ""
    main = main_worktree(project)
    folders = [project] if main is None else [project, main]
    enabled: bool | None = None
    problems: list[str] = []
    for folder in folders:
        enabled, problems = load_switch(folder)
        if enabled is not None:
            break
    if problems:
        return json.dumps({"systemMessage": _warning(problems)})
    if not enabled:
        return ""
    session = fields.get("session_id")
    card = (
        _note_card(folders, session) if isinstance(session, str) and session else None
    )
    if card is not None:
        head, body, slug = card
        start = task_start(folders, slug)
    else:
        records = _records_card(folders, time.time())
        if records is None:
            return ""
        head, body, slug, start = records
    if start is not None:
        since = start
        if main is not None:  # the checkout wrote the worktree's files when it was made
            since = max(start, _mtime(os.path.join(project, ".git")) + CHECKOUT_SECONDS)
        changed = [
            name
            for name in INSTRUCTION_FILES
            if _mtime(os.path.join(project, name)) > since
        ]
        if changed:
            body.append(
                f"Changed since {slug} started at {when(start)}: {' and '.join(changed)}"
            )
    return fit(head, body)


def main() -> None:
    try:
        out = decide(sys.stdin.buffer.read(), os.environ)
        if out:
            sys.stdout.buffer.write(out.encode("utf-8"))
            sys.stdout.buffer.flush()
    except Exception:  # fail open: a bug here must never get in the way of a session
        return


if __name__ == "__main__":
    main()
