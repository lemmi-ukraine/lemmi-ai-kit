"""SessionStart card after a compaction: where the session's task stands, in a few quoted lines.

It is OFF until a project turns it on. Claude Code runs it at SessionStart with the source
`compact`, after an automatic or a manual compaction. Switched on, it prints a card of at most
2,000 characters on stdout, which the host adds to the session's context:

- the newest `.ai/handoffs/*.md` note whose `Sessions:` line, above its first `## ` heading, holds
  the payload's `session_id` among its comma-separated ids: its path, then its `Written:` line,
  its `**Status:**` line, its `- **Not done` line and, from its `## Continue` section, the
  `Next step:` line, else the section's first line that is not blank. A line the note lacks is
  left out;
- when no note names the session, up to three open review starts, newest first by
  `started_epoch`: the records `.ai/tmp/review-starts/<slug>.json` that `review_weight.py start`
  of `post-task-review` writes, each with its start time and the newest note of its task,
  `<date>-<slug>.md` or `<date>-<slug>--<part>.md`, or `no hand-off yet`. A record is open while
  that note's `Safe to close:` does not start with `yes`, or while there is no such note;
- last, one line naming AGENTS.md or CLAUDE.md of the project folder when either was modified
  after the task started: the start of the record named by the printed note's `Task:` line, or
  the newest printed record's. With no record, no such line.

Why. After a compaction a session re-read its hand-off again and again (one session read one note
12 or more times across 8 compactions). The card puts where the work stands back into the context
once, with the note's path, so the session reads the note when it needs more.

WHAT IS QUOTED. Every line taken from a note starts with `> `, and the card's first line says so:
notes are written by hand, and their text must not pass for the hook's own words. A character that
is not printable (a control or format character, a tab, a separator other than a space) is printed
as `?`, so a note or a file name cannot start a line of its own.

THE CAP. 2,000 characters, a fifth of the host's 10,000-character cap, so the host never moves the
card into a file. When the lines found are longer, the card's own first line (and a note's path)
is kept, then each line in the order above that still fits, and one last line says how many were
left out. A line too long for the room left goes whole, so a shorter line after it may still fit.
When the kept lines alone leave no room for the last line, nothing is printed.

WHERE IT LOOKS. In the project folder (`CLAUDE_PROJECT_DIR`, else the payload's `cwd`), then in the
main worktree of the same repository: the parent of `git rev-parse --path-format=absolute
--git-common-dir` when that folder is named `.git`, because notes and records are ignored by git
and a linked worktree holds none. Each search (the switch file, the session's note, the open
records, a task's record) takes the first of the two folders where it finds something. Git is
asked once, only when a search reaches the main worktree; when it is missing, fails or takes longer
than GIT_TIMEOUT_SECONDS, only the project folder is read. Notes are taken newest first by
modification time. A note that cannot be used (not UTF-8, over NOTE_BYTES, a symbolic link that
leads nowhere, anything but a regular file) is passed over for the next one. A hand-off or record
folder that is there and cannot be listed prints nothing at all: no note can then be told absent.

THE SWITCH. `.ai/compaction-card.json`, read at every compaction, so a change needs no restart. It
is a JSON object with one optional key:

  enabled   true switches the hook on. Absent or false: the hook prints nothing at all. Any value
            that is not a boolean makes the file unusable, as below. (default false)

A file the hook cannot use (not UTF-8 JSON, not an object, a key other than `enabled`, a value
that is not a boolean) prints no card and one `systemMessage` that names the kind of problem in
fixed text, with nothing from the file in it. The switch is a copy of the README reminder's: a
hook is one file that imports only the standard library.

REGISTRATION. For Claude Code only, on SessionStart with the matcher `compact`, in the hooks file
the `hooks` key of `.claude-plugin/plugin.json` names, and never in `hooks/hooks.json`, which Codex
reads. Its command is the shared launcher ending in `exit 0`, as the README reminder's is: this
script exits 0 on every path, so a `uv` that fails costs the card and nothing more.

Contract: reads the SessionStart payload on stdin and prints the card as plain UTF-8 text, the
warning about the switch file as one JSON object, or nothing. It exits 0 in every case: a payload
it cannot use, or a bug in it, is silence.
"""

import errno
import json
import ntpath
import os
import posixpath
import re
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping
from typing import Any, cast

CONFIG_PARTS = (".ai", "compaction-card.json")
CONFIG_KEYS = ("enabled",)
HANDOFF_PARTS = (".ai", "handoffs")
RECORD_PARTS = (".ai", "tmp", "review-starts")
INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")

CAP = 2000  # characters printed: a fifth of the host's cap, so no card is ever moved to a file
# Four times the largest of 124 real notes read on 2026-12-16; a larger file is passed over.
NOTE_BYTES = 256 * 1024
RECORD_BYTES = 4 * 1024 * 1024  # a record lists every branch and tag of each repository
# Under the registration's 10-second timeout, so a git that hangs costs the main worktree only.
GIT_TIMEOUT_SECONDS = 5
OPEN_RECORDS = 3

# A slug as `review_weight.py` accepts one, and a note's file name: its day, its slug and an
# optional `--<part>`. The slug is matched whole, so `other-task.md` is no note of `task`.
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
NOTE_NAME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}-(?P<slug>[a-z0-9-]+?)(?:--[a-z0-9]+)?\.md"
)

# The labels a hand-off carries: the ledger lines above its first `## ` heading, then the lines
# the card quotes. `- **Not done` takes the spellings real notes use (`- **Not done:**`,
# `- **Not done**:`, `- **Not done (...):**`).
TASK, SESSIONS, WRITTEN, SAFE = "Task:", "Sessions:", "Written:", "Safe to close:"
STATUS, NOT_DONE = "**Status:**", "- **Not done"
CONTINUE, NEXT_STEP = "## Continue", "Next step:"

QUOTE = "> "
NO_NOTE = "no hand-off yet"
# Fixed ASCII text. The wording is a reviewer's question; the tests read only the `> ` marks.
NOTE_INTRO = (
    "Compaction card: a hand-off note lists this session. Lines that start with "
    '"> " are quoted from the note as written, not said by this hook: read the note '
    "before you act on them."
)
RECORDS_INTRO = (
    "Compaction card: no hand-off note lists this session. Open review starts, newest "
    "first, each with the newest hand-off note of its task: read the note before you act."
)


# ----------------------------------------------------------------------------------- the switch


def load_switch(project_dir: str) -> tuple[bool | None, list[str]]:
    """Whether the folder's switch file turns the hook on, and what is wrong with the file.

    (None, []) when there is no file, (False, problems) when it cannot be used. Read on every
    call. Each problem is fixed text that names a kind: nothing read from the file is in it.
    """
    path = os.path.join(project_dir, *CONFIG_PARTS)
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except (FileNotFoundError, NotADirectoryError):
        return None, []
    except OSError:
        return False, ["it cannot be read"]
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return False, ["it is not UTF-8 text"]
    except RecursionError:
        return False, ["it is nested too deeply"]
    except ValueError:
        return False, ["it is not valid JSON"]
    if not isinstance(data, dict):
        return False, ["the top level must be a JSON object"]
    fields = cast(dict[str, Any], data)  # the keys of a JSON object are always strings
    problems: list[str] = []
    if any(key not in CONFIG_KEYS for key in fields):
        problems.append("it holds a key other than enabled")
    enabled = fields.get("enabled", False)
    if not isinstance(enabled, bool):
        problems.append("enabled must be true or false")
    if problems:
        return False, problems
    return enabled is True, []


# ------------------------------------------------------------------------------ the main worktree


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a hook imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


def main_worktree(project_dir: str) -> str | None:
    """The main worktree of the repository `project_dir` is in: the parent of git's common folder
    when that folder is named `.git`. None when git cannot say (not installed, failing, too slow,
    no repository there) or the folder has another name (a bare repository, a submodule)."""
    try:
        done = subprocess.run(
            [
                find_program("git"),
                "--no-optional-locks",
                "-C",
                project_dir,
                "rev-parse",
                "--path-format=absolute",
                "--git-common-dir",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):  # fail open: no git, or git hangs
        return None
    common = os.fsdecode(done.stdout).rstrip("\r\n")
    if done.returncode != 0 or os.path.basename(common) != ".git":
        return None
    return os.path.dirname(common)


class Places:
    """The folders a search reads, in order: the project folder, then the main worktree of its
    repository when that is another folder. Git is asked once, when a search first gets there."""

    def __init__(self, project: str) -> None:
        self.project = project
        self._rest: list[str] | None = None

    def __iter__(self) -> Iterator[str]:
        yield self.project
        if self._rest is None:
            main = main_worktree(self.project)
            same = main is not None and os.path.realpath(main) == os.path.realpath(
                self.project
            )
            self._rest = [] if main is None or same else [main]
        yield from self._rest


# ------------------------------------------------------------------------------------ the notes


def _modified(entry: "os.DirEntry[str]") -> float | None:
    """A regular file's modification time; None for anything else or a file gone meanwhile."""
    try:
        return entry.stat().st_mtime if entry.is_file() else None
    except OSError:
        return None


def notes(folder: str) -> list[str]:
    """The regular `*.md` files directly in the folder's hand-off folder, newest first. A folder
    that is not there holds none; one that cannot be listed raises, and the card is silence."""
    try:
        with os.scandir(os.path.join(folder, *HANDOFF_PARTS)) as entries:
            found = [
                (when, entry.path)
                for entry in entries
                if entry.name.endswith(".md") and (when := _modified(entry)) is not None
            ]
    except FileNotFoundError:
        return []
    return [path for _, path in sorted(found, reverse=True)]


def read_note(path: str) -> list[str] | None:
    """The note's lines, or None when it cannot be read as UTF-8 within NOTE_BYTES."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read(NOTE_BYTES + 1)
        if len(raw) > NOTE_BYTES:
            return None
        return raw.decode("utf-8-sig").splitlines()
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


def _next_step(lines: list[str]) -> str | None:
    """From the `## Continue` section, its `Next step:` line, else its first line not blank."""
    start = next((n for n, line in enumerate(lines) if line.startswith(CONTINUE)), None)
    if start is None:
        return None
    section: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith(("# ", "## ")):
            break
        section.append(line)
    return _first(section, NEXT_STEP) or next(
        (line for line in section if line.strip()), None
    )


def clean(text: str) -> str:
    """`text` as one printable line: every character that is not printable becomes `?`."""
    return "".join(c if c.isprintable() else "?" for c in text).rstrip()


# ----------------------------------------------------------------------------------- the records


def record_start(folder: str, slug: str) -> float | None:
    """The `started_epoch` of the slug's review-start record in the folder, or None when there is
    no record that can be used: not a file, not JSON, another slug, or no usable time."""
    path = os.path.join(folder, *RECORD_PARTS, f"{slug}.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as handle:
            raw = handle.read(RECORD_BYTES + 1)
        data: Any = (
            json.loads(raw.decode("utf-8")) if len(raw) <= RECORD_BYTES else None
        )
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
        time.gmtime(epoch)  # a time the card can print: not NaN, not infinite, in range
    except (OverflowError, OSError, ValueError):
        return None
    return float(epoch)


def task_start(places: "Places", slug: str) -> float | None:
    """The start of the task's review, from the first folder that holds a usable record."""
    if not SLUG.fullmatch(slug):
        return None
    return next(
        (
            start
            for folder in places
            if (start := record_start(folder, slug)) is not None
        ),
        None,
    )


def open_records(folder: str) -> list[tuple[float, str, str | None]]:
    """Up to OPEN_RECORDS open review starts of the folder, newest first: (start, slug, the
    newest note of the task or None)."""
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
        if start is None:
            continue
        note = newest.get(slug)
        lines = read_note(note) if note is not None else None
        if _value(_ledger(lines or [], SAFE), SAFE).startswith("yes"):
            continue
        found.append((start, slug, note))
    found.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return found[:OPEN_RECORDS]


def when(epoch: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(epoch))


# -------------------------------------------------------------------------------------- the card


def _note_card(places: Places, session: str) -> tuple[list[str], list[str], str] | None:
    """The head and quoted lines of the newest note that lists `session`, and its task's slug."""
    for folder in places:
        for path in notes(folder):
            lines = read_note(path)
            if lines is None:
                continue
            listed = _value(_ledger(lines, SESSIONS), SESSIONS).split(",")
            if session not in (part.strip() for part in listed):
                continue
            found = (
                _ledger(lines, WRITTEN),
                _first(lines, STATUS),
                _first(lines, NOT_DONE),
                _next_step(lines),
            )
            body = [QUOTE + clean(line) for line in found if line is not None]
            task = _value(_ledger(lines, TASK), TASK)
            return [NOTE_INTRO, "Note: " + clean(path)], body, task
    return None


def _records_card(places: Places) -> tuple[list[str], list[str], float] | None:
    for folder in places:
        rows = open_records(folder)
        if rows:
            body = [
                f"- {slug}, started {when(start)}, hand-off: "
                + (NO_NOTE if note is None else clean(note))
                for start, slug, note in rows
            ]
            return [RECORDS_INTRO], body, rows[0][0]
    return None


def changed_line(project: str, start: float) -> str | None:
    """One line naming each instruction file of the project modified after `start`, or None."""
    changed: list[str] = []
    for name in INSTRUCTION_FILES:
        try:
            if os.stat(os.path.join(project, name)).st_mtime > start:
                changed.append(name)
        except OSError:
            continue
    if not changed:
        return None
    return f"Changed since the task started at {when(start)}: {' and '.join(changed)}"


def elision(count: int) -> str:
    return (
        f"({count} more line{'' if count == 1 else 's'} left out to keep this card "
        f"within {CAP} characters.)"
    )


def fit(head: list[str], body: list[str]) -> str:
    """`head` and `body` within CAP characters: the whole when it fits; else `head`, each line of
    `body` in order that still fits beside the elision line, and that line. Nothing when `head`
    alone does not fit."""
    whole = "\n".join(head + body)
    if len(whole) <= CAP:
        return whole
    room = CAP - 1 - len(elision(len(body)))
    kept = list(head)
    used = len("\n".join(kept))
    for line in body:
        if used + 1 + len(line) <= room:
            kept.append(line)
            used += 1 + len(line)
    if used > room:
        return ""
    return "\n".join([*kept, elision(len(head) + len(body) - len(kept))])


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
    if not isinstance(project, str) or not project or "\x00" in project:
        return ""
    places = Places(project)
    enabled, problems = None, []
    for folder in places:
        enabled, problems = load_switch(folder)
        if enabled is not None:
            break
    if problems:
        return json.dumps({"systemMessage": _warning(problems)})
    if not enabled:
        return ""
    session = fields.get("session_id")
    start: float | None
    card = _note_card(places, session) if isinstance(session, str) and session else None
    if card is not None:
        head, body, task = card
        start = task_start(places, task)
    else:
        records = _records_card(places)
        if records is None:
            return ""
        head, body, start = records
    if start is not None and (line := changed_line(project, start)) is not None:
        body.append(line)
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
