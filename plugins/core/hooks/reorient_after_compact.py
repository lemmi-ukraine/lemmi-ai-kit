"""SessionStart card after a compaction, for Claude Code: where this session's task stands, in at
most 2,000 characters. Off unless `.ai/compaction-card.json` holds `{"enabled": true}`. What the
card holds, and why, is in the Core README ("The compaction card hook"); this text is for a
maintainer of this file.

- Off, the default, it costs the launcher's start and nothing more: it starts no process and
  opens only switch files and, in a linked worktree, its `.git` file and the `commondir` file of
  the git folder that one names. Git is never started: those
  two files name the main worktree, which alone holds what a project keeps out of git, such as
  its notes and records. Outside a linked worktree it reads `CLAUDE_PROJECT_DIR`, then its kit
  project (`kit_folder`) when that is another folder, whose switch file is then a second one; a
  linked worktree reads itself, then its main worktree, and when that holds no `.ai/` of its own
  (`_kp_own`: none, or one of working files only) the kit project last. Finding it lists
  each `.ai/` it meets, to tell whether that holds only working files: once, but in a linked
  worktree the main worktree's up to twice (`decide` asks `_kp_own(main)`, then rule 2 of
  `kit_project` asks again). Where no folder from it up to its git top holds a `.ai/` of its own,
  it also lists the folder above the git top, for a linked worktree also the one above the main
  worktree, and reads the team map files there (and that folder's `CLAUDE.md` when an entry there
  cannot be read).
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
        # Resolved first: Windows takes a `..` and the name before it out of a path as text, so
        # behind a link to the worktree it would leave the link's own folder.
        gitdir = os.path.join(os.path.realpath(project), line[len("gitdir:") :].strip())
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
    slug on its `Task:` line. The project folder's notes come before the main worktree's, and those
    before the team project's."""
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


# --- kit project: begin ---------------------------------------------------------------------------
# A copy of the support CLI's lemmi_ai_kit.workspace.kit_project, byte for byte the same in every
# standalone file that holds this block (skill scripts and hooks), each of which imports only the
# standard library. tests/test_kit_project.py names them, holds them equal to one another and their
# answers equal to the support CLI's. Edit all of them together, or none.
class KitProjectUnknown(Exception):
    """The kit project cannot be measured: `path` names what could not be read, `what` says why.
    Which project a session's lessons and usage belong in is then unknown."""

    def __init__(self, path: str, what: str) -> None:
        super().__init__(f"{path}: could not measure: {what}")
        self.path = path
        self.what = what


# A line: its number from 1, its text, and whether it is fenced.
_KpLine = tuple[int, str, bool]
_KP_MAP_PARTS = (".ai", "team-map.md")
_KP_COLUMNS = (
    "Service",
    "Owner",
    "Language",
    "Rules file",
    "Test command",
    "Produces",
    "Consumes",
)
_KP_NOT_OPENED = "it resolves outside the workspace or cannot be resolved; not opened"
_KP_MAP_BYTES = 4 * 1024 * 1024  # workspace.MAP_BYTES
_KP_POINTER = b"gitdir: "  # workspace.GIT_POINTER
_KP_POINTER_BYTES = 64 * 1024  # workspace.GIT_POINTER_BYTES
# The patterns of workspace.MARKER_RE and spec_tables' fence, delimiter-row and cell readers, kept
# as text and compiled by `re`'s own cache, so no file gains a compiled pattern of its own.
_KP_MARKER = r"\s*<!--\s*lemmi-ai-kit:(?P<edge>begin|end)\s+(?P<id>[A-Za-z0-9_-]+)(?:\s.*?)?-->\s*"
_KP_FENCE = r"\s*(?P<run>`{3,}+(?!.*`)|~{3,})(?P<rest>.*)"
_KP_DELIMITER = r"\s*(?:\|\s*)?:?-+:?\s*(?:\|\s*:?-+:?\s*)*(?:\|\s*)?"
_KP_PIPE = r"(?<!\\)\|"
# The working folders of a `.ai/`, and what macOS writes in a folder opened in Finder
# (workspace.WORKING_FOLDERS, workspace.FINDER_FILE).
_KP_WORKING = frozenset({"handoffs", "retrospectives", "tasks", "tmp"})
_KP_FINDER = ".DS_Store"


def _kp_marks(folder: str, entry: str) -> bool:
    """Whether `folder`'s `.ai` or `.git` entry marks it a project: `.ai` a folder, `.git` a
    folder or a worktree's file (checks.marks_a_project)."""
    path = os.path.join(folder, entry)
    return os.path.isdir(path) or (entry == ".git" and os.path.isfile(path))


def _kp_own(folder: str) -> bool:
    """Whether `folder` holds a `.ai/` folder of its own for rules 1 and 2: one that is empty,
    cannot be listed, or holds a name besides `.DS_Store` that is no working folder. One that
    holds only working folders is passed over (workspace._working_only)."""
    if not _kp_marks(folder, ".ai"):
        return False
    try:
        with os.scandir(os.path.join(folder, ".ai")) as entries:
            names = {entry.name for entry in entries} - {_KP_FINDER}
    except OSError:
        return True
    return not names or not names <= _KP_WORKING


def _kp_bytes(opened: str, limit: int | None) -> bytes | None:
    """The bytes of the file at `opened` when it is a regular file of at most `limit` bytes (any
    size with no limit), else None: opened without waiting and statted open, so a named pipe or
    a device never holds a hook, and read no further than one byte past `limit`
    (workspace._bytes_within). OSError when it cannot be opened or read."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(opened, flags)
    try:
        if os.fstat(descriptor).st_mode & 0o170000 != 0o100000:  # not stat.S_ISREG
            return None
        with open(descriptor, "rb", closefd=False) as handle:
            data = handle.read(-1 if limit is None else limit + 1)
    finally:
        os.close(descriptor)
    return data if limit is None or len(data) <= limit else None


def _kp_seen(path: str, named: str) -> bool:
    """Whether anything sits at `path`, a link not followed; could not measure naming `named` when
    the system refuses to say."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"it could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return True


def _kp_is_file(path: str, named: str) -> bool:
    """Whether `path` is a regular file, links followed; could not measure naming `named`."""
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(named, why) from None
    return os.path.isfile(path)


def _kp_is_link(path: str) -> bool:
    """A symlink, or on Windows a junction (stat.IO_REPARSE_TAG_MOUNT_POINT)."""
    if os.path.islink(path):
        return True
    if sys.platform == "win32":
        try:
            return os.lstat(path).st_reparse_tag == 0xA0000003
        except OSError:
            return False
    return False


def _kp_same(first: str, second: str) -> bool:
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(
        os.path.abspath(second)
    )


def _kp_within(path: str, root: str) -> bool:
    path, root = os.path.normcase(path), os.path.normcase(root)
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # another drive
        return False


def _kp_guard(workspace: str, path: str) -> str | None:
    """`path` resolved, when it stays inside `workspace` read lexically and after its links are
    followed; None when it leaves (workspace.guard)."""
    root = os.path.normpath(os.path.abspath(workspace))
    lexical = os.path.normpath(os.path.join(root, path))
    if not _kp_within(lexical, root):
        return None
    try:
        resolved = os.path.realpath(lexical)
        real_root = os.path.realpath(root)
    except (OSError, ValueError):
        return None
    return resolved if _kp_within(resolved, real_root) else None


def _kp_fence(text: str) -> tuple[str, str] | None:
    match = re.fullmatch(_KP_FENCE, text)
    return None if match is None else (match["run"], match["rest"].strip())


def _kp_closes(run: str, opening: str) -> bool:
    return run[0] == opening[0] and len(run) >= len(opening)


def _kp_spans(texts: list[str]) -> list[tuple[int, int | None]]:
    """The fenced blocks among `texts`, each its opening index and its closing one, None for a
    block that runs to the end (spec_tables._fence_spans)."""
    spans: list[tuple[int, int | None]] = []
    opened: tuple[int, str] | None = None
    for index, text in enumerate(texts):
        fence = _kp_fence(text)
        if fence is None:
            continue
        if opened is None:
            opened = (index, fence[0])
        elif _kp_closes(fence[0], opened[1]) and not fence[1]:
            spans.append((opened[0], index))
            opened = None
    if opened is not None:
        spans.append((opened[0], None))
    return spans


def _kp_refuse_open_fences(path: str, texts: list[str]) -> None:
    for first, last in _kp_spans(texts):
        if last is None:
            raise KitProjectUnknown(path, "a code block that is never closed")
        opening = _kp_fence(texts[first])
        for text in texts[first + 1 : last]:
            inner = _kp_fence(text)
            if opening and inner and _kp_closes(inner[0], opening[0]):
                why = "a code block that holds the opening fence of another block"
                raise KitProjectUnknown(path, why)


def _kp_read(path: str, opened: str, markdown: bool) -> list[_KpLine]:
    """The lines of the file at `opened`, named `path`: could not measure when it cannot be read
    or is not UTF-8 text, and for a Markdown file when a code block cannot be closed
    (spec_tables.read_document)."""
    try:
        data = _kp_bytes(opened, None)
    except FileNotFoundError:
        raise KitProjectUnknown(path, "the file is absent") from None
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(path, why) from None
    if data is None:
        raise KitProjectUnknown(path, "the file is no regular file; not read")
    body = data.removeprefix(b"\xef\xbb\xbf")
    if b"\0" in body:
        why = "the file holds a NUL character, so it is not UTF-8 text"
        raise KitProjectUnknown(path, why)
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise KitProjectUnknown(path, "the file is not UTF-8 text") from None
    texts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if texts and not texts[-1]:
        texts.pop()
    if markdown:
        _kp_refuse_open_fences(path, texts)
    fenced = [False] * len(texts)
    for first, last in _kp_spans(texts):
        for index in range(first, len(texts) if last is None else last + 1):
            fenced[index] = True
    return [
        (number, line, mark)
        for number, (line, mark) in enumerate(zip(texts, fenced, strict=True), start=1)
    ]


def _kp_blocks(path: str, lines: list[_KpLine], block: str) -> list[list[_KpLine]]:
    """The bodies of every `block` block of `lines`; could not measure for a broken marker
    (workspace.blocks_in)."""
    found: list[list[_KpLine]] = []
    opened: int | None = None
    for number, text, fenced in lines:
        match = None if fenced else re.fullmatch(_KP_MARKER, text)
        if match is None or match["id"] != block:
            continue
        if match["edge"] == "begin":
            if opened is not None:
                why = f"a second begin marker of {block} before the end of the one at line {opened}"
                raise KitProjectUnknown(path, why)
            opened = number
            continue
        if opened is None:
            why = f"an end marker of {block} with no begin marker"
            raise KitProjectUnknown(path, why)
        found.append(lines[opened : number - 1])
        opened = None
    if opened is not None:
        raise KitProjectUnknown(path, f"a begin marker of {block} with no end marker")
    return found


def _kp_marked_blocks(workspace: str, path: str, block: str) -> list[list[_KpLine]]:
    """Every `block` block of the Markdown file at `path`; none when it is absent or no regular
    file (workspace.marked_blocks)."""
    if not _kp_seen(path, path):
        return []
    guarded = _kp_guard(workspace, path)
    if guarded is None:
        raise KitProjectUnknown(path, _KP_NOT_OPENED)
    if not _kp_is_file(guarded, path):
        return []
    return _kp_blocks(path, _kp_read(path, guarded, True), block)


def _kp_cells(text: str) -> list[str]:
    stripped = text.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(_KP_PIPE, stripped)]


def _kp_is_row(line: _KpLine) -> bool:
    return not line[2] and "|" in line[1] and bool(line[1].strip())


def _kp_piped(line: _KpLine) -> bool:
    return line[1].lstrip().startswith("|")


def _kp_is_folder_name(name: str) -> bool:
    return bool(name) and name not in (".", "..") and not ({"/", "\\"} & set(name))


def _kp_values(cell: str) -> list[str]:
    """The values of a list cell, split at each comma outside parentheses
    (spec_tables.split_values with the empty token `-`)."""
    text = cell.strip()
    if not text or text == "-":
        return []
    values: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char == "," and depth == 0:
            values.append("".join(current).strip())
            current = []
            continue
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        current.append(char)
    values.append("".join(current).strip())
    return values


def _kp_table_starts(lines: list[_KpLine]) -> list[int]:
    starts: list[int] = []
    index = 0
    while index + 1 < len(lines):
        header, delimiter = lines[index], lines[index + 1]
        if (
            _kp_is_row(header)
            and _kp_is_row(delimiter)
            and re.fullmatch(_KP_DELIMITER, delimiter[1])
        ):
            starts.append(index)
            index += 2
            while index < len(lines) and _kp_is_row(lines[index]):
                index += 1
            continue
        index += 1
    return starts


def _kp_table(path: str, body: list[_KpLine]) -> tuple[list[str], list[list[str]]]:
    """The columns and the rows of the one table in a `team-map` block's body, with every refusal
    of the table reader (spec_tables.read_table)."""
    starts = _kp_table_starts(body)
    if len(starts) != 1:
        why = "no table" if not starts else "a second table"
        raise KitProjectUnknown(path, f"{why} under the team-map block")
    columns = _kp_cells(body[starts[0]][1])
    if len(_kp_cells(body[starts[0] + 1][1])) != len(columns):
        why = "the table under the team-map block has a delimiter row unlike its header"
        raise KitProjectUnknown(path, why)
    if len(set(columns)) != len(columns):
        why = "the table under the team-map block repeats a column"
        raise KitProjectUnknown(path, why)
    missing = [column for column in _KP_COLUMNS if column not in columns]
    if missing:
        why = f"the table under the team-map block has no {', '.join(missing)} column"
        raise KitProjectUnknown(path, why)
    rows: list[list[str]] = []
    after = starts[0] + 2
    while after < len(body) and _kp_is_row(body[after]):
        cells = _kp_cells(body[after][1])
        if len(cells) != len(columns):
            why = f"a row of the table under the team-map block has {len(cells)} cells"
            raise KitProjectUnknown(path, why)
        rows.append(cells)
        after += 1
    piped = all(_kp_piped(line) for line in body[starts[0] : after])
    for line in body[after:]:
        if _kp_is_row(line) and (_kp_piped(line) or not piped):
            why = "a row after the end of the table under the team-map block"
            raise KitProjectUnknown(path, why)
    return columns, rows


def _kp_services(path: str, body: list[_KpLine]) -> frozenset[str]:
    """The services a `team-map` block's table lists whose names each name one folder, with every
    refusal of the team map's reader (spec_tables.read_team_map_table)."""
    columns, rows = _kp_table(path, body)
    names: set[str] = set()
    for cells in rows:
        row = dict(zip(columns, cells, strict=True))
        service = row["Service"]
        if service in ("", "-") or "," in service:
            why = "the team-map block: a Service cell is empty or names more than one value"
            raise KitProjectUnknown(path, why)
        if "" in _kp_values(row["Produces"]) or "" in _kp_values(row["Consumes"]):
            why = "the team-map block: a list cell holds an empty value between two commas"
            raise KitProjectUnknown(path, why)
        if _kp_is_folder_name(service):
            names.add(service)
    return frozenset(names)


def _kp_names_listed(lines: list[_KpLine]) -> frozenset[str]:
    """The service names `lines` list, read leniently (workspace._names_listed)."""
    rows = [line[1] for line in lines if _kp_is_row(line)]
    header = next(
        (index for index, row in enumerate(rows) if "Service" in _kp_cells(row)), None
    )
    if header is None:
        return frozenset()
    column = _kp_cells(rows[header]).index("Service")
    names: set[str] = set()
    for row in rows[header + 1 :]:
        cells = _kp_cells(row)
        if re.fullmatch(_KP_DELIMITER, row) or column >= len(cells):
            continue
        if _kp_is_folder_name(cells[column]):
            names.add(cells[column])
    return frozenset(names)


def _kp_map_read_whole(parent: str, map_file: str) -> frozenset[str]:
    """The services of the map file `map_file` at `parent`, read with every refusal of the kit,
    a file with no `team-map` block or with two refused too (workspace._map_read_whole)."""
    blocks = _kp_marked_blocks(parent, map_file, "team-map")
    if len(blocks) != 1:
        why = f"the map file holds {len(blocks)} team-map blocks; it needs exactly one"
        raise KitProjectUnknown(map_file, why)
    return _kp_services(map_file, blocks[0])


def _kp_names_read_leniently(parent: str, map_file: str) -> frozenset[str]:
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        return frozenset()
    try:
        return _kp_names_listed(_kp_read(map_file, guarded, False))
    except KitProjectUnknown:
        return frozenset()


def _kp_has_repository(folder: str, services: frozenset[str]) -> bool:
    return any(os.path.lexists(os.path.join(folder, name, ".git")) for name in services)


def _kp_counts_at(parent: str, tracked: str, services: frozenset[str]) -> bool:
    """Whether a map at `tracked` listing `services` counts at `parent` (workspace._counts_at)."""
    if _kp_same(tracked, parent):
        return True
    return _kp_has_repository(parent, services) and not _kp_has_repository(
        tracked, services
    )


_KpJudged = tuple[tuple[str, frozenset[str]] | None, KitProjectUnknown | None]


def _kp_judged(parent: str, map_file: str) -> _KpJudged:
    """A map that reads and counts at `parent`, as its tracked location and services; or the
    refusal of a map of which nothing reads, as an entry that cannot be read; or neither. A map
    the kit refuses whose names, read leniently, count at `parent` raises its refusal
    (workspace._judged_map)."""
    tracked = os.path.dirname(os.path.dirname(map_file))
    try:
        services = _kp_map_read_whole(parent, map_file)
    except KitProjectUnknown as refusal:
        names = _kp_names_read_leniently(parent, map_file)
        if _kp_counts_at(parent, tracked, names):
            raise
        return (None, None) if names else (None, refusal)
    if not _kp_counts_at(parent, tracked, services):
        return None, None
    return (tracked, services), None


def _kp_folders_in(parent: str) -> list[str]:
    """The folders directly inside `parent` in name order, a dot-entry and a link never among them
    (workspace._folders_in)."""
    try:
        with os.scandir(parent) as entries:
            found = [
                entry.path
                for entry in entries
                if not entry.name.startswith(".")
                and entry.is_dir(follow_symlinks=False)
                and not _kp_is_link(entry.path)
            ]
    except OSError as error:
        why = f"the folder could not be listed ({type(error).__name__})"
        raise KitProjectUnknown(parent, why) from None
    return sorted(found, key=lambda path: os.path.normcase(os.path.basename(path)))


def _kp_map_file_of(parent: str, folder: str) -> str | None:
    """The map file of `folder` (`parent`, or a repository directly inside it), read whole, or None;
    could not measure for the entry, its `.ai/` or its map file, and for a map file that is no
    regular file or holds more than `_KP_MAP_BYTES` (workspace._map_file_of)."""
    kit = os.path.join(folder, ".ai")
    map_file = os.path.join(folder, *_KP_MAP_PARTS)
    if folder != parent and not _kp_seen(os.path.join(folder, ".git"), folder):
        return None
    if not _kp_seen(kit, folder) or not _kp_seen(map_file, kit):
        return None
    guarded = _kp_guard(parent, map_file)
    if guarded is None:
        raise KitProjectUnknown(map_file, _KP_NOT_OPENED)
    try:
        data = _kp_bytes(guarded, _KP_MAP_BYTES)
    except OSError as error:
        why = f"the file could not be read ({type(error).__name__})"
        raise KitProjectUnknown(map_file, why) from None
    if data is None:
        why = f"the file is no regular file of at most {_KP_MAP_BYTES} bytes; not read"
        raise KitProjectUnknown(map_file, why)
    return map_file


def _kp_claude_holds_team_block(folder: str) -> bool:
    """Whether `folder`'s `CLAUDE.md` holds a `team-block` marker outside a code fence; a broken one
    counts (workspace._claude_holds_team_block)."""
    path = os.path.join(folder, "CLAUDE.md")
    try:
        guarded = _kp_guard(folder, path) if _kp_seen(path, path) else None
        if guarded is None or not _kp_is_file(guarded, path):
            return False
        lines = _kp_read(path, guarded, True)
    except KitProjectUnknown:
        return False
    try:
        return bool(_kp_blocks(path, lines, "team-block"))
    except KitProjectUnknown:
        return True


def _kp_listing(repository: str) -> str | None:
    """Rule 2: the tracked location of the one map at `repository`'s parent that counts there and
    lists its folder name (workspace.listing_team_project)."""
    parent = os.path.dirname(repository)
    if parent == repository:
        return None
    maps: list[str] = []
    unread: list[KitProjectUnknown] = []
    try:
        folders = [parent, *_kp_folders_in(parent)]
    except KitProjectUnknown as problem:
        unread.append(problem)
        folders = [parent]
    for folder in folders:
        try:
            found = _kp_map_file_of(parent, folder)
        except KitProjectUnknown as problem:
            unread.append(problem)
            continue
        if found is not None:
            maps.append(found)
    judged = [_kp_judged(parent, map_file) for map_file in maps]
    counting = [found for found, _ in judged if found is not None]
    unread += [problem for _, problem in judged if problem is not None]
    if unread and (
        counting
        or os.path.isdir(os.path.join(parent, ".ai"))
        or _kp_claude_holds_team_block(parent)
    ):
        raise unread[0]
    name = os.path.basename(repository)
    listing = [tracked for tracked, services in counting if name in services]
    if len(listing) > 1:
        files = " and ".join(
            os.path.join(tracked, *_KP_MAP_PARTS) for tracked in listing
        )
        why = f"{len(listing)} team maps list {name} as a service, {files}; no map is picked"
        raise KitProjectUnknown(os.path.join(listing[0], *_KP_MAP_PARTS), why)
    return listing[0] if listing else None


def _kp_main_worktree(top: str) -> str | None:
    """The main folder of the repository that `top` is a linked worktree of, read from its `.git`
    file and the `commondir` file that one leads to; None, never an error, for anything else
    (workspace.main_worktree)."""
    try:
        named = _kp_bytes(os.path.join(top, ".git"), _KP_POINTER_BYTES)
        if named is None or not named.startswith(_KP_POINTER):
            return None
        own = os.path.join(
            top, os.fsdecode(named.removeprefix(_KP_POINTER).rstrip(b"\r\n"))
        )
        shared = _kp_bytes(os.path.join(own, "commondir"), _KP_POINTER_BYTES)
        if shared is None:
            return None
        common = os.path.realpath(
            os.path.join(own, os.fsdecode(shared.rstrip(b"\r\n")))
        )
    except (OSError, ValueError):  # ValueError: bytes that are no path
        return None
    return os.path.dirname(common) if os.path.basename(common) == ".git" else None


def _kp_find_project_root(chain: list[str]) -> str | None:
    """The nearest folder of `chain` holding `.ai/`, else `.git` (checks.find_project_root)."""
    for entry in (".ai", ".git"):
        for folder in chain:
            if _kp_marks(folder, entry):
                return folder
    return None


def kit_project(folder: str) -> str | None:
    """The folder whose `.ai/` the lessons and usage of a session at `folder` belong in, resolved,
    with `T` the git top, the nearest folder from `folder` up holding `.git`: (1) the nearest folder
    from `folder` up to `T` holding a `.ai/` of its own (`_kp_own`); (2) the tracked location of
    the one team map at `T`'s parent that counts there and lists `T`'s folder name, or, when none
    does and `T` is a linked worktree whose main folder holds no `.ai/` of its own, the same of
    its main folder; (3) else the nearest
    folder from `folder` up holding `.ai/`, else `.git`. None when no folder up holds either. Raises
    KitProjectUnknown where the support CLI's could not measure."""
    chain = [os.path.realpath(folder)]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    top = next((up for up in chain if _kp_marks(up, ".git")), None)
    if top is None:
        return _kp_find_project_root(chain)
    own = next((up for up in chain[: chain.index(top) + 1] if _kp_own(up)), None)
    if own is not None:
        return own
    found = _kp_listing(top)
    if found is None:
        main = _kp_main_worktree(top)
        if main is not None and not _kp_own(main):
            found = _kp_listing(main)
    return found or _kp_find_project_root(chain)


def kit_folder(folder: str, launched: str | None) -> str:
    """The folder a hook reads its `.ai/` files in: `kit_project(folder)` when `folder` is
    `launched`, the folder `CLAUDE_PROJECT_DIR` names, where the session started. Otherwise
    `folder` as given: a payload's `cwd`, which is where the shell stands now, is read as before;
    and so is `folder` when its kit project is the same place, when no folder up holds `.ai/` or
    `.git`, or when it cannot be measured or fails: a hook never blocks or goes quiet for its own
    failure."""
    if not launched or folder != launched:
        return folder
    try:
        found = kit_project(folder)
    except Exception:
        return folder
    if found is None or found == os.path.realpath(folder):
        return folder
    return found


# --- kit project: end -----------------------------------------------------------------------------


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
    launched = environ.get("CLAUDE_PROJECT_DIR")
    if main is None:
        # the start folder first, as in a linked worktree, then its kit project
        folders = list(dict.fromkeys([project, kit_folder(project, launched)]))
    elif _kp_own(main):  # the main worktree is a kit project of its own
        folders = [project, main]
    else:  # one of a listed service: its notes and records go to the team project
        folders = list(dict.fromkeys([project, main, kit_folder(project, launched)]))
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
