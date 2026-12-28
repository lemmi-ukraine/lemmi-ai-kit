"""Turn each note of the sync record into a list of dated entries, one entry a line.

A note was one string, and every patch to a skill appends a sentence to it. Two branches
that each append one conflict on the whole line, so whoever merges rebuilds a line of
thousands of characters by hand. As a list, one dated entry a line, the same two branches
conflict on their two added lines, and keeping both, ours then theirs, is the resolution.

**The split.** A string note is cut before each `Local override, <YYYY-MM-DD>` and each
`Carried <YYYY-MM-DD>:` that starts the note or follows a sentence's end; text before the
first such entry stays the first entry. Entries keep the order they were written in, and
no date order is imposed. A list note keeps its entries and is only laid out one a line.

**The checks before it writes.** The new text must parse and load; every row must keep
its other fields; each note's entries, joined by one space, must equal the old note with
its whitespace runs collapsed, which is how the note check compares rows, so the
conversion changes no row there; every line outside the note lines must be unchanged; and
each list note must hold one entry a line. If any check fails it writes nothing. A comment
among a note's lines stops it too, before any check: those lines are rewritten, so the
comment would be lost.

**Repeatable.** It converts the record as it finds it, so on a new base the conversion
commit is made again by one run, never merged by hand, and a second run finds nothing to
do. It does not look at other branches: whoever runs it first checks that no open branch
adds to a note, because each such branch then conflicts with the conversion once.

Usage:

    uv run python tests/upstream_sync_note_entries.py [--record PATH] [--check]

Exit 0: the record was written, or holds nothing to convert. Exit 1: `--check` found a
note to convert. Exit 2: the record cannot be read, or a check before writing failed. Only
exit 0 without `--check` writes.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from upstream_sync import (
    RECORD_PATH,
    SyncRecordError,
    load_sync_record,
    note_layout_problems,
)

_ENTRY_START = re.compile(
    r"Local override, \d{4}-\d{2}-\d{2}|Carried \d{4}-\d{2}-\d{2}:"
)
_SENTENCE_END = (".", "!", "?")
_NOTE_KEY = re.compile(r"note\s*=")
_SKILLS_HEADER = "[[skills]]"
_INDENT = "    "


def split_note(note: str) -> tuple[str, ...]:
    """A string note's entries, cut before each dated entry that starts it or a sentence."""
    cuts = [0]
    for found in _ENTRY_START.finditer(note):
        before = note[: found.start()]
        if before[-1:].isspace() and before.rstrip().endswith(_SENTENCE_END):
            cuts.append(found.start())
    cuts.append(len(note))
    pieces = (
        note[start:end].strip() for start, end in zip(cuts, cuts[1:], strict=False)
    )
    return tuple(piece for piece in pieces if piece)


def _toml_string(text: str) -> str:
    """A TOML basic string. JSON's escapes are valid TOML; TOML also wants DEL escaped."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def _has_comment(text: str) -> bool:
    """Does this TOML text hold a comment, a `#` outside every string?"""
    index = 0
    while index < len(text):
        char = text[index]
        if char == "#":
            return True
        if char not in "\"'":
            index += 1
            continue
        quote = char * 3 if text.startswith(char * 3, index) else char
        index += len(quote)
        while index < len(text) and not text.startswith(quote, index):
            index += 2 if char == '"' and text[index] == "\\" else 1
        index += len(quote)
        # A multi-line string may end in up to two quotes of its own before its delimiter.
        extra = 0
        while len(quote) == 3 and extra < 2 and text.startswith(char, index):
            index += 1
            extra += 1
    return False


def render_note(entries: tuple[str, ...]) -> list[str]:
    """The `note` lines of a row: `note = [`, one entry a line, then `]`."""
    return ["note = [", *(f"{_INDENT}{_toml_string(entry)}," for entry in entries), "]"]


@dataclass(frozen=True)
class _Note:
    skill: str
    first: int
    """Index of the `note =` line."""
    end: int
    """Index of the line after the note's last line."""
    value: object


def _blocks(lines: list[str]) -> list[tuple[int, int]]:
    """The line ranges of the `[[skills]]` tables, each up to the next table header."""
    headers = [i for i, line in enumerate(lines) if line.startswith("[")]
    bounds = zip(headers, [*headers[1:], len(lines)], strict=True)
    return [(a, b) for a, b in bounds if lines[a].strip() == _SKILLS_HEADER]


def _notes(lines: list[str]) -> list[_Note]:
    """Each `[[skills]]` row's note with the lines it spans: the fewest that parse to it."""
    notes: list[_Note] = []
    for start, end in _blocks(lines):
        table = cast(dict[str, object], tomllib.loads("".join(lines[start:end])))
        row = cast(list[dict[str, object]], table["skills"])[0]
        if "note" not in row:
            continue
        skill = str(row.get("name", "?"))
        keys = [i for i in range(start, end) if _NOTE_KEY.match(lines[i])]
        if len(keys) != 1:
            raise ValueError(
                f"skill {skill}: expected one `note =` line, found {len(keys)}"
            )
        first = keys[0]
        for stop in range(first + 1, end + 1):
            try:
                parsed = tomllib.loads("".join(lines[first:stop]))
            except tomllib.TOMLDecodeError:
                continue
            if parsed == {"note": row["note"]}:
                notes.append(_Note(skill, first, stop, row["note"]))
                break
        else:
            raise ValueError(
                f"skill {skill}: the `note` lines do not parse on their own"
            )
    return notes


@dataclass(frozen=True)
class ConvertedNote:
    skill: str
    entries: tuple[str, ...]
    """Empty when the note was left as it was: an empty string or list, or not strings."""
    changed: bool


@dataclass(frozen=True)
class Conversion:
    text: str
    notes: tuple[ConvertedNote, ...]


def convert(text: str) -> Conversion:
    """The record's text with every note a list laid out one entry a line.

    Only the note lines change. Raises `tomllib.TOMLDecodeError` or `ValueError` when the
    record, or one row's note lines, cannot be read on their own, and `ValueError` when a
    note to be laid out holds a comment among its lines, which the rewrite would drop.
    """
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    converted: list[ConvertedNote] = []
    cursor = 0
    for note in _notes(lines):
        value = note.value
        entries: tuple[str, ...] = ()
        if isinstance(value, str):
            entries = split_note(value)
        elif isinstance(value, list):
            items = cast(list[object], value)
            entries = tuple(i for i in items if isinstance(i, str))
            if len(entries) != len(items):
                entries = ()
        if not entries:
            converted.append(ConvertedNote(note.skill, (), changed=False))
            continue
        if _has_comment("".join(lines[note.first : note.end])):
            raise ValueError(
                f"skill {note.skill}: a comment stands among the note's lines, which the"
                " conversion rewrites: move it above the row"
            )
        first_line = lines[note.first]
        ending = first_line[len(first_line.rstrip("\r\n")) :] or "\n"
        new = [line + ending for line in render_note(entries)]
        out.extend(lines[cursor : note.first])
        out.extend(new)
        cursor = note.end
        changed = new != lines[note.first : note.end]
        converted.append(ConvertedNote(note.skill, entries, changed))
    out.extend(lines[cursor:])
    return Conversion("".join(out), tuple(converted))


def _joined(value: object) -> str | None:
    """A note as one string with whitespace runs collapsed; None when it is neither form."""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, list):
        items = cast(list[object], value)
        if all(isinstance(i, str) for i in items):
            return " ".join(" ".join(cast(list[str], items)).split())
    return None


def _first_difference(old: str, new: str) -> str:
    old_words, new_words = old.split(), new.split()
    for number, (a, b) in enumerate(zip(old_words, new_words, strict=False), start=1):
        if a != b:
            return f"word {number} was {a!r}, is {b!r}"
    return f"{len(old_words)} words were, {len(new_words)} are"


def _outside_notes(lines: list[str]) -> list[str]:
    """The lines with each note's span replaced by one marker naming its skill."""
    kept: list[str] = []
    cursor = 0
    for note in _notes(lines):
        kept.extend(lines[cursor : note.first])
        kept.append(f"<the note of {note.skill}>\n")
        cursor = note.end
    kept.extend(lines[cursor:])
    return kept


def _row_problems(
    old_rows: list[dict[str, object]], new_rows: list[dict[str, object]]
) -> list[str]:
    old_names = [row.get("name") for row in old_rows]
    if old_names != [row.get("name") for row in new_rows]:
        return ["the rows, or their names or order, changed"]
    problems: list[str] = []
    for old, new in zip(old_rows, new_rows, strict=True):
        skill = old.get("name")
        others = {k: v for k, v in old.items() if k != "note"}
        if others != {k: v for k, v in new.items() if k != "note"}:
            problems.append(f"skill {skill}: a field other than `note` changed")
        if ("note" in old) != ("note" in new):
            problems.append(f"skill {skill}: the `note` key was added or removed")
            continue
        if "note" not in old:
            continue
        before, after = _joined(old["note"]), _joined(new["note"])
        if before is None or after is None:
            problems.append(
                f"skill {skill}: the note is not a string or a list of strings"
            )
        elif before != after:
            problems.append(
                f"skill {skill}: the entries joined by one space differ from the old note:"
                f" {_first_difference(before, after)}"
            )
        elif before and not isinstance(new["note"], list):
            problems.append(f"skill {skill}: the note is still one string")
    return problems


def _loads_problems(new_text: str) -> list[str]:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "upstream-sync.toml"
        _ = path.write_text(new_text, encoding="utf-8")
        try:
            _ = load_sync_record(path)
        except SyncRecordError as exc:
            return [f"the converted record does not load: {exc}"]
    return []


def verify(old_text: str, new_text: str) -> list[str]:
    """Every way the converted text differs from the old other than in its notes' form.

    Empty when nothing was lost: each note's entries joined equal its old words, no other
    field or line changed, each list note is laid out one entry a line, and the record
    loads. Written apart from `convert`, so that a fault in the split shows here.
    """
    try:
        old = cast(dict[str, object], tomllib.loads(old_text))
        new = cast(dict[str, object], tomllib.loads(new_text))
    except tomllib.TOMLDecodeError as exc:
        return [f"a text does not parse as TOML: {exc}"]
    problems: list[str] = []
    if {k: v for k, v in old.items() if k != "skills"} != {
        k: v for k, v in new.items() if k != "skills"
    }:
        problems.append("a table other than [[skills]] changed")
    problems += _row_problems(
        cast(list[dict[str, object]], old.get("skills", [])),
        cast(list[dict[str, object]], new.get("skills", [])),
    )
    try:
        before = _outside_notes(old_text.splitlines(keepends=True))
        after = _outside_notes(new_text.splitlines(keepends=True))
    except ValueError as exc:
        return [*problems, f"a note's lines cannot be read on their own: {exc}"]
    if before != after:
        changed = next(
            (
                n
                for n, (a, b) in enumerate(zip(before, after, strict=False), start=1)
                if a != b
            ),
            min(len(before), len(after)) + 1,
        )
        problems.append(
            f"a line outside the notes changed: line {changed} of the text with each note"
            " counted as one line"
        )
    problems += note_layout_problems(new_text)
    return problems + _loads_problems(new_text)


def _write(path: Path, text: str) -> None:
    """Replace the file in one step, so an interrupted write leaves the old record.

    The new file keeps the old one's mode: `mkstemp` makes it readable by its owner alone.
    """
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
        _ = stream.write(text)
    shutil.copymode(path, temporary)
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="upstream_sync_note_entries",
        description="Turn each note of the sync record into a list of dated entries, one a line.",
    )
    _ = parser.add_argument(
        "--record",
        default=None,
        help=f"path to the sync record (default: {RECORD_PATH.name} in docs/)",
    )
    _ = parser.add_argument(
        "--check",
        action="store_true",
        help="name the notes that would change and write nothing",
    )
    args = parser.parse_args(argv)
    record_arg = cast("str | None", args.record)
    path = Path(record_arg) if record_arg else RECORD_PATH
    check_only = cast(bool, args.check)

    try:
        old_text = path.read_text(encoding="utf-8")
        conversion = convert(old_text)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError) as exc:
        print(f"cannot read {path}: {exc}\nnothing written", file=sys.stderr)
        return 2
    problems = verify(old_text, conversion.text)
    if problems:
        print("\n".join([*problems, "nothing written"]), file=sys.stderr)
        return 2

    changed = [note for note in conversion.notes if note.changed]
    for note in conversion.notes:
        state = "converted" if note.changed else "unchanged"
        print(f"{note.skill}: {len(note.entries)} entries, {state}")
    entries = sum(len(note.entries) for note in conversion.notes)
    print(
        f"notes: {len(conversion.notes)}; entries: {entries}; to convert: {len(changed)}"
    )
    if not changed:
        print("every note is a list laid out one entry a line: nothing to write")
        return 0
    if check_only:
        print("nothing written (--check)")
        return 1
    _write(path, conversion.text)
    print(f"written: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
