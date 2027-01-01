"""Memory-routing join: count a project's memory-note writes, the memory-lesson hook's line on each,
and the intake writes that follow, from the host's own transcripts.

Core's memory-lesson hook adds one line to a session's context after it saves a memory note. This
script is the instrument that says whether the line arrived, session by session, so that a
hypothesis about the hook is judged on counts and not on an impression. It is report-only: it
changes no note, no transcript and no project file, and it decides and blocks nothing.

WHAT IT READS. Run it from the project's root, the folder its sessions are started in. It finds
the host's configuration directory (`CLAUDE_CONFIG_DIR`, else `.claude` in the home folder) and,
under its `projects` folder, the folder named after the working directory with every slash,
backslash and colon replaced by a hyphen, else that name with every character but an ASCII letter
or digit replaced too (the host's measured name); a folder found only by the second name is read when
one of its transcripts records the working directory as the one it started in. That folder holds
the main-session transcripts, the `*.jsonl` files directly in it, and the memory folder, `memory`.
Transcripts below that level, a sub-agent's, are not read.

Per transcript, in the window that opens at `--since`:

- the Core build it ran, read from the plugin cache paths its records cite. The build a session
  cites in most records is its build (the newer one on a tie). A build whose stamp, the run of
  digits that ends its version, is `--hook-build` or later carries the hook. A session that cites
  no build is counted apart, and so is one on an older build;
- each memory-note write: a Write, Edit or MultiEdit whose file is directly inside the `memory`
  folder of one per-project folder of the configuration directory, the index `MEMORY.md` left out.
  This is the hook's own test, held here as a copy because the scripts run as stand-alone files;
- whether the hook's line came back with that call: a hook-context record that carries the call's
  tool-use id and the line's marker. Another hook's context on the same call is not the line;
- whether an intake write followed: a later file-tool call of the same session on a path named
  with `--intake-file`, or on a file directly in a folder named with `--intake-dir`, that folder's
  README left out. An intake write is credited to the latest note write before it.

A record that repeats one already read (a resumed session copies its history) counts once, by its
`uuid` and by the tool-use id of a call. A line that is not a JSON record is skipped and counted.
A call whose result is an error wrote nothing and ran no hook: it is in no count of writes, and
the failed note writes and the failed index writes are printed apart, so that a count of calls
made by another instrument can be reconciled with these.

THE NOTE LIST. Every file directly in the memory folder, the index left out, that changed since
the window opened gets a row number and one of three states, joined to the calls by its name:
`written with the line` (every recorded write of it carried the line), `written without the line`
(a recorded write of it did not), or `changed by no recorded call` (a shell command or a process
outside the host wrote it, which no file-tool hook sees). The state follows the line's delivery
over every recorded write of the note, whatever build the write's session cited: a line that came
back in a session which cited no build did come back. The list file splits a note's writes by
that build (on one that carries the hook, or in any other session) and by delivery, so a reader
who counts only sessions on a build that carries the hook can do so, row by row.

WHAT IT PRINTS. Counts and its own row numbers only: never a note's name or text, a session id or
a path. The list that pairs each row number with a note's name goes to the file named with
`--list` and nowhere else. A list path inside a repository is refused unless git reports it
ignored, and one inside the host's configuration directory is refused always. Without `--list`
no list is written.

WHEN IT CANNOT SEE. It prints `NOT CHECKED:` with the cause, naming no note and no transcript, and
exits 2: no projects folder for this working directory (one found only by the second name
counts only when a transcript in it records this directory), no memory folder, no transcript in
the window, none that cites a build carrying the hook, or a transcript in the window that it
cannot read or decode. A zero is printed only for something it looked at.

NOT ESTABLISHED. The transcript format is the host's own and is not documented. This script
relies on four shapes seen in it: a `tool_use` block with `name`, `id` and `input.file_path`; a
`tool_result` block with `tool_use_id` and `is_error`; a record `timestamp`; and a hook-context
object of type `hook_additional_context` that carries the tool-use id and the text. If the host
changes one, the counts change with no error: note writes with no line at all on a build that
carries the hook is the sign to check the format before the hook. A note write through a shell
command is in no count, and neither is a session of another machine.

Pure stdlib, Python 3.9+. No hardcoded paths.

Usage:
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/memory_routing_join.py" --since <YYYY-MM-DD> --hook-build <stamp> [--intake-file <path>] [--intake-dir <path>] [--list <file>]
Exit codes: 0 measured (counts printed), 2 not checked, refused or misused.
"""

from __future__ import annotations

import argparse
import errno
import json
import ntpath
import os
import posixpath
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WRITE_TOOLS = ("Write", "Edit", "MultiEdit")
MEMORY_FOLDER = "memory"
INDEX_NAME = "MEMORY.md"
README_STEM = "readme"

# The pack whose build carries the hook, as its plugin cache folder is named.
CORE_PLUGIN = "lemmi-ai-kit-core"
# <config>/plugins/cache/<marketplace>/<plugin>/<version>/, with either separator, single or
# doubled as a JSON string holds a backslash. Read from the raw line, so it is found wherever a
# record cites it.
BUILD_RE = re.compile(
    r"plugins[\\/]+cache[\\/]+[^\\/\"'\s]+[\\/]+"
    + re.escape(CORE_PLUGIN)
    + r"[\\/]+([^\\/\"'\s]+)"
)
STAMP_RE = re.compile(r"\d{8,}")

# The record the host writes for a hook's added context, the keys it may hold the call's id
# under, and what marks the text as the memory-lesson hook's line. A test fails when the hook's
# line holds none of the markers.
CONTEXT_TYPE = "hook_additional_context"
TOOL_USE_ID_KEYS = ("toolUseID", "toolUseId", "tool_use_id")
LINE_MARKERS = ("task-learnings Step",)

WITH_LINE = "written with the line"
WITHOUT_LINE = "written without the line"
NO_CALL = "changed by no recorded call"


class NotChecked(Exception):
    """The script cannot see its subject. The message is the cause, and names nothing private."""


# ---------------------------------------------------------------------------------- the paths


def _normal(path: str) -> str:
    """Separators as forward slashes and a drive letter in lower case: nothing else is changed."""
    text = path.replace("\\", "/")
    if len(text) >= 2 and text[1] == ":" and text[0].isascii() and text[0].isalpha():
        text = text[0].lower() + text[1:]
    return text


def is_memory_note(file_path: str, config_dir: str) -> bool:
    """Whether `file_path` is `<config_dir>/projects/<one folder>/memory/<file>` and not the index.

    The memory-lesson hook's own test, as a function of the two strings."""
    base = _normal(config_dir).rstrip("/")
    prefix = base + "/projects/"
    path = _normal(file_path)
    if not base or not path.startswith(prefix):
        return False
    parts = path[len(prefix) :].split("/")
    if len(parts) != 3:
        return False
    project, folder, name = parts
    return (
        project not in ("", ".", "..")
        and folder == MEMORY_FOLDER
        and name not in ("", ".", "..", INDEX_NAME)
    )


def is_memory_index(file_path: str, config_dir: str) -> bool:
    """Whether `file_path` is the index of a per-project memory folder."""
    if os.path.basename(_normal(file_path)) != INDEX_NAME:
        return False
    sibling = _normal(file_path)[: -len(INDEX_NAME)] + "note"
    return is_memory_note(sibling, config_dir)


def config_dir(environ: Mapping[str, str]) -> str:
    """The host's configuration directory: the variable when it is set, else `.claude` in the home
    folder, both read at run time."""
    return environ.get("CLAUDE_CONFIG_DIR") or os.path.join(
        os.path.expanduser("~"), ".claude"
    )


def encode_project(root: str) -> str:
    """A project's path with `/`, a backslash and `:` each replaced by `-`: the first name
    `project_folder_names` gives."""
    return re.sub(r"[/\\:]", "-", root)


def project_folder_names(root: str) -> list[str]:
    """The names to try for `root`'s folder, in order, each once: `encode_project(root)`, then
    that name with every character but an ASCII letter or digit replaced by `-` too, as the host
    was measured to name a path that holds a dot, a space, an underscore or an accented letter.
    Other punctuation was not measured, nor an accent stored apart from its letter, as some macOS
    folder names hold it."""
    first = encode_project(root)
    second = re.sub(r"[^A-Za-z0-9]", "-", first)
    return [first] if second == first else [first, second]


def find_project_folder(projects: Path, root: str) -> Path | None:
    """The folder of `root` under `projects`, found by name only: for each name of
    `project_folder_names(root)` in turn, the exact name first, then the one name that differs
    only in case (a drive letter's case differs between a shell and the host). Two folders that
    differ only in case from one name give None, as they always did, before the next name is
    tried. `borrowed_folder` says whether a folder found by the second name is `root`'s own."""
    for wanted in project_folder_names(root):
        exact = projects / wanted
        if exact.is_dir():
            return exact
        try:
            found = [
                child
                for child in projects.iterdir()
                if child.is_dir() and child.name.casefold() == wanted.casefold()
            ]
        except OSError:
            return None
        if found:
            return found[0] if len(found) == 1 else None
    return None


# `borrowed_folder`'s cause when a session it read started in another directory.
STARTED_ELSEWHERE = (
    "holds no readable session that records this directory as the one it started in "
    "(those that record one started in another one)"
)


def first_recorded_cwd(transcript: Path) -> str | None:
    """The first working directory (`cwd`) a transcript's records carry, or None when none
    carries one or the file cannot be read."""
    try:
        with open(transcript, "rb") as handle:
            for raw in handle:
                try:
                    cwd = json.loads(raw.decode("utf-8", errors="replace"))["cwd"]
                except (ValueError, RecursionError, LookupError, TypeError):
                    continue  # not a JSON object, or one that carries no `cwd`
                if isinstance(cwd, str) and cwd.strip():
                    return cwd
    except OSError:
        return None
    return None


def _same_directory(first: str, second: str) -> bool:
    """Whether two paths name one directory: the same file when both exist, else the same key."""
    try:
        return os.path.samefile(first, second)
    except (OSError, ValueError):
        return _key(first) == _key(second)


def borrowed_folder(folder: Path, root: str) -> str | None:
    """Why the folder found for `root` is not shown to be `root`'s own, or None when it is.

    A folder found by the first name (`encode_project`'s) is taken as the directory's own without
    a check, as before; it may be a twin's. One found only by the second name may
    be another directory's: the host gives `/w/a.b`, `/w/a-b` and `/w/a/b` one name. So it is
    `root`'s own only when a main-session transcript in it records `root` as the first working
    directory it carries. When none of them records one, nothing shows whose the folder is, and
    it is NOT CHECKED as well: what the script did before the second name existed, so no folder
    read before is lost and no other directory's is read."""
    if folder.name.casefold() == encode_project(root).casefold():
        return None
    try:
        transcripts = sorted(
            child for child in folder.glob("*.jsonl") if child.is_file()
        )
    except OSError:
        transcripts = []
    recorded = False
    for transcript in transcripts:
        started = first_recorded_cwd(transcript)
        if started is not None and _same_directory(started, root):
            return None
        recorded = recorded or started is not None
    if recorded:
        return STARTED_ELSEWHERE
    return "holds no readable session that records the directory it started in"


def _key(path: str) -> str:
    """A path as this machine compares paths: absolute, normalised, case folded where the system
    folds it."""
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


@dataclass(frozen=True)
class Intake:
    """The paths the caller names as the intake: files, and folders whose files count."""

    files: frozenset[str]
    folders: frozenset[str]

    def named(self) -> bool:
        return bool(self.files or self.folders)

    def holds(self, file_path: str) -> bool:
        key = _key(file_path)
        if key in self.files:
            return True
        stem = os.path.splitext(os.path.basename(key))[0]
        return os.path.dirname(key) in self.folders and stem.casefold() != README_STEM


# ----------------------------------------------------------------------------- the transcripts


def parse_time(value: object) -> datetime | None:
    """A record's timestamp as an aware time, or None when it holds none that can be read."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def parse_since(text: str) -> datetime:
    """The moment the window opens: a date, or a date and time, in local time unless it carries
    an offset."""
    try:
        parsed = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "a date such as 2026-01-31, or a date and time"
        ) from error
    return parsed.astimezone(timezone.utc)


def parse_stamp(text: str) -> int:
    """The stamp of a build: the last run of eight or more digits in its version."""
    found = STAMP_RE.findall(text)
    if not found:
        raise argparse.ArgumentTypeError(
            "the run of digits that ends the build's version, such as 20260131120000"
        )
    return int(found[-1])


def _stamp_of(version: str) -> int | None:
    found = STAMP_RE.findall(version)
    return int(found[-1]) if found else None


@dataclass
class Call:
    """One file-tool call: a memory-note write, an index write or an intake write."""

    call_id: str
    kind: str  # "note", "index" or "intake"
    name: str  # the file's name, for a note in this project's memory folder; else ""
    in_window: bool = False


@dataclass
class Item:
    """What one record holds that this script counts."""

    uuid: str | None
    when: datetime | None
    builds: frozenset[str]
    calls: list[Call] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    delivered: list[str] = field(default_factory=list)


@dataclass
class Transcript:
    """One transcript file: its countable records in file order, and how the reading went."""

    modified: float | None = None
    unreadable: bool = False
    lines: int = 0
    records: int = 0
    skipped: int = 0
    first: datetime | None = None
    last: datetime | None = None
    items: list[Item] = field(default_factory=list)
    # Filled when the transcripts are joined.
    calls: list[Call] = field(default_factory=list)
    cited: Counter[str] = field(default_factory=Counter)
    cited_in_window: Counter[str] = field(default_factory=Counter)

    def cannot_be_decoded(self) -> bool:
        return self.unreadable or (self.lines > 0 and self.records == 0)


def _objects(value: Any) -> Iterator[dict[str, Any]]:
    """Every JSON object inside `value`, itself included."""
    stack = [value]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            yield current
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)


def _strings(value: Any) -> Iterator[str]:
    stack = [value]
    while stack:
        current = stack.pop()
        if isinstance(current, str):
            yield current
        elif isinstance(current, dict):
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)


def _tool_use_id(holder: dict[str, Any]) -> str | None:
    for key in TOOL_USE_ID_KEYS:
        value = holder.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _lines_delivered(record: dict[str, Any]) -> list[str]:
    """The tool-use ids this record ties the memory-lesson hook's line to."""
    found: list[str] = []
    for holder in _objects(record):
        if holder.get("type") != CONTEXT_TYPE:
            continue
        call_id = _tool_use_id(holder) or _tool_use_id(record)
        if call_id is None:
            continue
        if any(marker in text for text in _strings(holder) for marker in LINE_MARKERS):
            found.append(call_id)
    return found


def _calls_and_failures(
    record: dict[str, Any], config: str, memory_key: str, intake: Intake
) -> tuple[list[Call], list[str]]:
    calls: list[Call] = []
    failed: list[str] = []
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return calls, failed
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_result":
            call_id = block.get("tool_use_id")
            if block.get("is_error") is True and isinstance(call_id, str):
                failed.append(call_id)
            continue
        if block.get("type") != "tool_use" or block.get("name") not in WRITE_TOOLS:
            continue
        tool_input = block.get("input")
        call_id = block.get("id")
        file_path = (
            tool_input.get("file_path") if isinstance(tool_input, dict) else None
        )
        if (
            not isinstance(call_id, str)
            or not isinstance(file_path, str)
            or not file_path
        ):
            continue
        if is_memory_note(file_path, config):
            here = _key(os.path.dirname(file_path)) == memory_key
            name = os.path.basename(_normal(file_path)) if here else ""
            calls.append(Call(call_id, "note", name))
        elif is_memory_index(file_path, config):
            calls.append(Call(call_id, "index", ""))
        elif intake.holds(file_path):
            calls.append(Call(call_id, "intake", ""))
    return calls, failed


def _take_line(
    transcript: Transcript, raw: bytes, config: str, memory_key: str, intake: Intake
) -> None:
    """Read one line of a transcript into it: a line that is no JSON record is skipped and
    counted, and a record is kept only when it holds something this script counts."""
    line = raw.strip()
    if not line:
        return
    transcript.lines += 1
    try:
        text = line.decode("utf-8")
        record = json.loads(text)
    except (ValueError, RecursionError):
        transcript.skipped += 1
        return
    if not isinstance(record, dict):
        transcript.skipped += 1
        return
    transcript.records += 1
    when = parse_time(record.get("timestamp"))
    if when is not None:
        transcript.first = transcript.first or when
        if transcript.last is None or when > transcript.last:
            transcript.last = when
    uuid = record.get("uuid")
    item = Item(
        uuid if isinstance(uuid, str) and uuid else None,
        when or transcript.last,
        frozenset(BUILD_RE.findall(text)),
    )
    item.calls, item.failed = _calls_and_failures(record, config, memory_key, intake)
    if CONTEXT_TYPE in text:
        item.delivered = _lines_delivered(record)
    if item.builds or item.calls or item.failed or item.delivered:
        transcript.items.append(item)


def read_transcript(
    path: Path, config: str, memory_key: str, intake: Intake
) -> Transcript:
    """One transcript, read line by line. Nothing raises: a file that cannot be opened or read is
    marked unreadable."""
    transcript = Transcript()
    try:
        transcript.modified = path.stat().st_mtime
        with open(path, "rb") as handle:
            for raw in handle:
                _take_line(transcript, raw, config, memory_key, intake)
    except OSError:
        transcript.unreadable = True
    return transcript


# ------------------------------------------------------------------------------------ the join


@dataclass
class Counts:
    transcripts: int = 0
    in_window: int = 0
    skipped: int = 0
    repeats: int = 0
    sessions: Counter[str] = field(default_factory=Counter)
    note_calls_all: int = 0
    index_calls_all: int = 0
    note_calls: int = 0
    with_line: int = 0
    without_line: int = 0
    followed: int = 0
    failed: int = 0
    failed_notes_all: int = 0
    failed_index_all: int = 0
    line_off_build: int = 0


@dataclass
class Row:
    """One listed note: its recorded writes, split by whether their session was on a build that
    carries the hook, and how many of each carried the line."""

    name: str
    hook_calls: int = 0
    with_line: int = 0
    other_calls: int = 0
    other_with_line: int = 0

    def state(self) -> str:
        """By delivery over every recorded write, in any session: the build a session cited says
        whether it is counted on the hook's build (see the counts and the list columns), and does
        not say whether a line came back."""
        calls = self.hook_calls + self.other_calls
        if calls == 0:
            return NO_CALL
        if self.with_line + self.other_with_line == calls:
            return WITH_LINE
        return WITHOUT_LINE


def _build_class(transcript: Transcript, hook_stamp: int) -> str:
    """`hook`, `older` or `unknown`: the build the transcript cites in most records, inside the
    window when it cites any there."""
    cited = transcript.cited_in_window or transcript.cited
    stamps: Counter[int] = Counter()
    for version, count in cited.items():
        stamp = _stamp_of(version)
        if stamp is not None:
            stamps[stamp] += count
    if not stamps:
        return "unknown"
    most = max(stamps.values())
    stamp = max(found for found, count in stamps.items() if count == most)
    return "hook" if stamp >= hook_stamp else "older"


def join(
    transcripts: list[Transcript], since: datetime, hook_stamp: int, notes: list[str]
) -> tuple[Counts, list[Row]]:
    """Count the transcripts, oldest first, so that a record a resumed session copied is counted
    in the session that wrote it."""
    counts = Counts(transcripts=len(transcripts))
    far = datetime.max.replace(tzinfo=timezone.utc)
    ordered = sorted(
        transcripts, key=lambda found: (found.first or far, found.modified or 0.0)
    )
    opened = since.timestamp()
    seen_records: set[str] = set()
    seen_calls: set[str] = set()
    failed: set[str] = set()
    delivered: set[str] = set()
    for transcript in ordered:
        counts.skipped += transcript.skipped
        by_file = transcript.modified is not None and transcript.modified >= opened
        for item in transcript.items:
            if item.uuid is not None:
                if item.uuid in seen_records:
                    counts.repeats += 1
                    continue
                seen_records.add(item.uuid)
            in_window = item.when >= since if item.when is not None else by_file
            for version in item.builds:
                transcript.cited[version] += 1
                if in_window:
                    transcript.cited_in_window[version] += 1
            for call in item.calls:
                if call.call_id in seen_calls:
                    counts.repeats += 1
                    continue
                seen_calls.add(call.call_id)
                call.in_window = in_window
                transcript.calls.append(call)
            failed.update(item.failed)
            delivered.update(item.delivered)

    rows = {name.casefold(): Row(name) for name in notes}
    for transcript in ordered:
        if transcript.last is not None:
            in_window = transcript.last >= since
        else:  # no record carries a time: the file's own time decides
            in_window = (
                transcript.records > 0 and (transcript.modified or 0.0) >= opened
            )
        if not in_window:
            continue
        counts.in_window += 1
        build = _build_class(transcript, hook_stamp)
        counts.sessions[build] += 1
        latest_note: Call | None = None
        followed: set[str] = set()
        for call in transcript.calls:
            if not call.in_window:
                continue
            if call.call_id in failed:
                # A failed call wrote nothing and ran no hook. It is in no count of writes and is
                # printed apart, so that a count of calls can be reconciled with these.
                if call.kind == "note":
                    counts.failed_notes_all += 1
                    if build == "hook":
                        counts.failed += 1
                elif call.kind == "index":
                    counts.failed_index_all += 1
                continue
            if call.kind == "index":
                counts.index_calls_all += 1
            elif call.kind == "intake":
                if latest_note is not None:
                    followed.add(latest_note.call_id)
            elif call.kind == "note":
                latest_note = call
                counts.note_calls_all += 1
                has_line = call.call_id in delivered
                row = rows.get(call.name.casefold()) if call.name else None
                if build == "hook":
                    counts.note_calls += 1
                    counts.with_line += int(has_line)
                    counts.without_line += int(not has_line)
                    if row is not None:
                        row.hook_calls += 1
                        row.with_line += int(has_line)
                else:
                    counts.line_off_build += int(has_line)
                    if row is not None:
                        row.other_calls += 1
                        row.other_with_line += int(has_line)
        if build == "hook":
            counts.followed += len(followed)
    return counts, [rows[name.casefold()] for name in notes]


# ------------------------------------------------------------------------------------ the list


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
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


# Set in a hook: with one of them, git reads the same repository or index whatever folder it runs in.
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def unused_git_dir() -> str:
    """What an answer adds when a `GIT_DIR` was left out: it may name the project's own git folder,
    which cannot be told from a hook of another repository."""
    return "; GIT_DIR is set and is not used" if "GIT_DIR" in os.environ else ""


def list_path_problem(path: Path, config: str) -> str | None:
    """Why the note list may not be written to `path`, or None when it may."""
    target = Path(os.path.abspath(path))
    if target.is_dir():
        return "the list path is a folder"
    if target.exists() and not target.is_file():
        return "the list path is not a regular file"
    if not target.parent.is_dir():
        return "the folder of the list path does not exist"
    inside = _normal(_key(str(target))) + "/"
    if inside.startswith(_normal(_key(config)).rstrip("/") + "/"):
        return "the list path is inside the host's configuration directory"
    if not any((folder / ".git").exists() for folder in target.parents):
        return None  # outside every repository
    try:
        done = subprocess.run(
            [
                find_program("git"),
                "-c",
                "core.fsmonitor=",  # the repository can name any program as its file monitor
                "-C",
                str(target.parent),
                "check-ignore",
                "-q",
                "--",
                str(target),
            ],
            env={k: v for k, v in os.environ.items() if k not in PINNED},
            capture_output=True,
            check=False,
        )
    except OSError:
        return "the list path is inside a repository, and git could not be run to say whether it is ignored"
    if done.returncode == 0:
        return None  # git reports it ignored
    if done.returncode == 1:
        return (
            "the list path is inside a repository that does not ignore it"
            + unused_git_dir()
        )
    return (
        "the list path is inside a repository, and git could not say whether it is ignored"
        + unused_git_dir()
    )


def write_list(path: Path, rows: list[Row]) -> None:
    lines = [
        "row\tstate\tcalls on a build with the hook\tof those with the line"
        "\tcalls in other sessions\tof those with the line\tnote"
    ]
    lines += [
        f"{number}\t{row.state()}\t{row.hook_calls}\t{row.with_line}"
        f"\t{row.other_calls}\t{row.other_with_line}\t{row.name}"
        for number, row in enumerate(rows, start=1)
    ]
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


# ------------------------------------------------------------------------------------ the run


def changed_notes(memory: Path, since: datetime) -> list[str]:
    """The names of the notes changed since the window opened, sorted: files directly in the
    memory folder, the index left out."""
    opened = since.timestamp()
    try:
        return sorted(
            child.name
            for child in memory.iterdir()
            if child.is_file()
            and child.name != INDEX_NAME
            and child.stat().st_mtime >= opened
        )
    except OSError as error:
        raise NotChecked("the memory folder cannot be listed") from error


def measure(args: argparse.Namespace) -> list[str]:
    """The lines to print. Raises NotChecked when the subject cannot be seen."""
    config = config_dir(os.environ)
    list_path: Path | None = args.list
    if list_path is not None:
        problem = list_path_problem(list_path, config)
        if problem is not None:
            raise NotChecked(f"{problem}; nothing was written")
    folder = find_project_folder(Path(config) / "projects", os.getcwd())
    if folder is None:
        raise NotChecked(
            "the host's configuration directory holds no projects folder for this working "
            "directory (run from the folder the project's sessions are started in)"
        )
    borrowed = borrowed_folder(folder, os.getcwd())
    if borrowed is not None:
        advice = (
            " (run from the folder the project's sessions are started in)"
            if borrowed == STARTED_ELSEWHERE
            else ""
        )
        raise NotChecked(
            "the projects folder found for this working directory, named with a hyphen for every "
            f"character but an ASCII letter or digit, {borrowed}, so it is not read{advice}"
        )
    memory = folder / MEMORY_FOLDER
    if not memory.is_dir():
        raise NotChecked("the project's folder holds no memory folder")
    intake = Intake(
        frozenset(_key(path) for path in args.intake_file),
        frozenset(_key(path) for path in args.intake_dir),
    )
    try:
        files = sorted(child for child in folder.glob("*.jsonl") if child.is_file())
    except OSError as error:
        raise NotChecked("the project's folder cannot be listed") from error
    since: datetime = args.since
    opened = since.timestamp()
    transcripts = [
        read_transcript(path, config, _key(str(memory)), intake) for path in files
    ]
    unseen = sum(
        1
        for transcript in transcripts
        if transcript.cannot_be_decoded()
        and (transcript.modified is None or transcript.modified >= opened)
    )
    if unseen:
        raise NotChecked(
            f"{unseen} transcript(s) changed inside the window cannot be read or decoded"
        )
    counts, rows = join(
        transcripts, since, args.hook_build, changed_notes(memory, since)
    )
    if counts.in_window == 0:
        raise NotChecked(
            f"none of the {counts.transcripts} transcript(s) holds a record inside the window"
        )
    if counts.sessions["hook"] == 0:
        raise NotChecked(
            f"none of the {counts.in_window} transcript(s) in the window cites a build that "
            "carries the hook"
        )
    followed = (
        str(counts.followed)
        if intake.named()
        else "not counted, no intake path was named"
    )
    lines = [
        "memory routing join (report-only: counts and row numbers, no names)",
        f"window opens: {since.isoformat()}",
        f"transcripts read: {counts.transcripts}",
        f"transcripts in the window: {counts.in_window}",
        f"lines skipped as not a JSON record: {counts.skipped}",
        f"repeated records left out, of those that hold a count: {counts.repeats}",
        f"sessions on a build that carries the hook: {counts.sessions['hook']}",
        f"sessions on an older build: {counts.sessions['older']}",
        f"sessions citing no build: {counts.sessions['unknown']}",
        f"note-write calls in the window, all sessions: {counts.note_calls_all}",
        f"index writes in the window, all sessions: {counts.index_calls_all}",
        "failed note-write calls in the window, all sessions, set apart: "
        f"{counts.failed_notes_all}",
        "failed index writes in the window, all sessions, set apart: "
        f"{counts.failed_index_all}",
        "on a build that carries the hook:",
        f"  note-write calls: {counts.note_calls}",
        f"  with the line: {counts.with_line}",
        f"  without the line: {counts.without_line}",
        f"  followed by an intake write: {followed}",
        f"  failed note-write calls, in no count above: {counts.failed}",
        f"lines delivered in a session not counted on such a build: {counts.line_off_build}",
        f"notes changed since the window opened: {len(rows)}",
    ]
    lines += [
        f"  row {number}: {row.state()}" for number, row in enumerate(rows, start=1)
    ]
    if list_path is None:
        lines.append("note list: not written, no list file was named")
    else:
        write_list(list_path, rows)
        lines.append(f"note list: {len(rows)} row(s) written to the file named")
    return lines


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Count memory-note writes, the memory-lesson hook's line on each and the "
        "intake writes that follow, from this project's transcripts. Report-only."
    )
    parser.add_argument(
        "--since",
        required=True,
        type=parse_since,
        help="the day the build that carries the hook was installed: the window opens here",
    )
    parser.add_argument(
        "--hook-build",
        required=True,
        type=parse_stamp,
        help="the stamp of the first Core build that carries the hook, the digits that end its version",
    )
    parser.add_argument(
        "--intake-file",
        action="append",
        default=[],
        metavar="PATH",
        help="a file a lesson is written to (may be given more than once)",
    )
    parser.add_argument(
        "--intake-dir",
        action="append",
        default=[],
        metavar="PATH",
        help="a folder whose files, its README left out, a lesson is written to (may be given more than once)",
    )
    parser.add_argument(
        "--list",
        type=Path,
        metavar="FILE",
        help="where to write the list that pairs each row number with a note's name",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        lines = measure(args)
    except NotChecked as cause:
        print(f"NOT CHECKED: {cause}")
        return 2
    except Exception as error:  # never a traceback: it could print a path or a name
        print(f"NOT CHECKED: the script failed ({type(error).__name__})")
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
