"""The accepted-findings file: the findings a team accepts as already there, kept in the tracked
location beside its `AGENTS.md`, and the rules by which `spec-check` and `brief-check` judge a
run with it (`--baseline`) and write it (`--write-baseline`).

The file is `accepted-findings.json` in the tracked location, the folder of the `AGENTS.md` that
holds the team map or its pointer, so it is reviewed and versioned with the team map. It is JSON
whose bytes are all ASCII: two fields at the top, `format` (1) and `entries`, and one entry per
line, sorted by check, file, kind and subject, each a finding's key and how many times it is
accepted:

    {"check": "spec-check", "file": "AGENTS.md", "kind": "row-without-folder", "subject": "ledger", "count": 1}

A finding's **key** is the check that printed it, the file it is printed against (relative to the
workspace, as every printed path is), its kind and its subject. The line is no part of it, since it
moves with every edit above the element, nor is the severity, which a run sets, nor is the
entry's reason (below). The key is built from the finding itself and never read back from a
printed line: a printed line is made ASCII, and a subject holding a control character prints as a
place, whose line moves too.

An entry can end with a `reason`, why the team accepts the finding, one line of text that a person
writes by hand after the count. A run prints it below each finding that the entry accepts and below the
entry's own line when it is stale or dropped, and a write keeps it for as long as it keeps the
entry. A kit from before the field refuses a file that holds one, so every member updates before
the first is written.

A run **judges** only the entries of its own check whose file it reads, its scope. A finding is
pre-existing when the file accepts its key at least as many times as the run finds it, and new in
full otherwise, because nothing tells an added finding from the old ones; an entry of the scope
that the run finds fewer times than it is accepted is stale. A **write** replaces the entries of its
scope by the run's findings and keeps every other entry as it was.

A scope can also **exempt kinds**, none by default. It is for a kind that only some runs of a check
look for: an entry of an exempt kind is no part of the scope, whatever file it names, so the run
neither judges it, nor counts it stale, nor drops it in a write, and a finding of that kind stops
the run, as a finding of any file outside its scope does. The line a run prints for a stale entry
can carry a **note** for its kind: a text that ends the line of every stale entry of that kind just
as it is given, its separator included. The line of any other kind is the same without it.

Nothing at the path means nothing is accepted. Anything that sits there is opened only by the path
the workspace guard returns, and a file that cannot be read to the format is could not measure,
never "nothing accepted". A write goes only over the file that the run read: one that changed
meanwhile, as by a reason that a person adds, stays as it is. An entry's `file` is compared as text and
never opened. Standard library only.
"""

from __future__ import annotations

import enum
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeGuard, cast

from lemmi_ai_kit import link_text, workspace
from lemmi_ai_kit.spec_tables import BYTE_ORDER_MARK, UNPRINTABLE_RE, CouldNotMeasure

FILE_NAME = "accepted-findings.json"
FORMAT = 1
SPEC_CHECK = "spec-check"
BRIEF_CHECK = "brief-check"
CHECKS = (SPEC_CHECK, BRIEF_CHECK)
TOP_FIELDS = ("format", "entries")
ENTRY_FIELDS = ("check", "file", "kind", "subject", "count")
OPTIONAL_FIELDS = ("reason",)
# The words that open the lines a run prints for the file.
PRE_EXISTING = "pre-existing: "
STALE = "stale"
DROPPED = "dropped"
UNPRINTABLE = "unprintable value"
BECAUSE = "  accepted because: "


class Mode(enum.Enum):
    """What a run does with the file: judge itself by it, or write its findings into it."""

    JUDGE = "--baseline"
    WRITE = "--write-baseline"


@dataclass(frozen=True, order=True)
class Key:
    """A finding as the file accepts it. The field order is the file's sort order. The entry's
    `reason` travels with its key and is no part of it: two keys that differ in it alone are
    equal, so a run's finding, which has none, finds the entry that has one."""

    check: str
    file: str
    kind: str
    subject: str
    reason: str = field(default="", compare=False)


@dataclass(frozen=True)
class Scope:
    """The entries a run judges, and a write replaces: those of `check` whose file is one of
    `files` or lies under one of `folders`, each written relative to the workspace, and whose
    kind is none of `exempt_kinds`, which the run leaves alone."""

    check: str
    files: frozenset[str]
    folders: tuple[str, ...] = ()
    exempt_kinds: frozenset[str] = frozenset()

    def holds(self, key: Key) -> bool:
        if key.check != self.check or key.kind in self.exempt_kinds:
            return False
        if key.file in self.files:
            return True
        return any(
            folder == "." or key.file.startswith(f"{folder}/")
            for folder in self.folders
        )


def spec_check_scope(
    team_map: str,
    spec: str | None,
    flows: Iterable[str],
    exempt_kinds: Iterable[str] = (),
) -> Scope:
    """A `spec-check` run's scope: the team map's file and, in a run that names a spec, every
    file under the spec folder and each flow document the run names, less the kinds in
    `exempt_kinds`, none by default."""
    return Scope(
        SPEC_CHECK,
        frozenset({team_map, *flows}),
        () if spec is None else (spec,),
        frozenset(exempt_kinds),
    )


def brief_check_scope(brief: str) -> Scope:
    """A `brief-check` run's scope: the one brief it reads."""
    return Scope(BRIEF_CHECK, frozenset({brief}))


def place(tracked_location: Path) -> Path:
    """Where the file sits: in the tracked location, beside its `AGENTS.md`."""
    return tracked_location / FILE_NAME


# --- judging and merging ------------------------------------------------------------------------


def because(reason: str) -> list[str]:
    """The line that a run prints below what `reason` belongs to; none for no reason."""
    if not reason:
        return []
    return [BECAUSE + (UNPRINTABLE if UNPRINTABLE_RE.search(reason) else reason)]


@dataclass(frozen=True)
class Change:
    """An entry of a run's scope that the run finds fewer times than the file accepts it."""

    key: Key
    accepted: int
    found: int

    def line(self, word: str) -> str:
        """`<word>: <file>: <kind>: <subject> (accepted <n>, found <m>)`; a subject holding a
        control character prints as `unprintable value`, so the place it would print as, whose
        line moves, is never needed."""
        subject = self.key.subject
        if UNPRINTABLE_RE.search(subject):
            subject = UNPRINTABLE
        return (
            f"{word}: {self.key.file}: {self.key.kind}: {subject} "
            f"(accepted {self.accepted}, found {self.found})"
        )


@dataclass(frozen=True)
class Judgement:
    """A run judged by the file: whether each key handed in, in its order, is pre-existing, the
    stale entries of the run's scope, sorted by key, and for each key handed in the reason it is
    accepted for, empty when the entry has none or the key is new."""

    pre_existing: tuple[bool, ...]
    stale: tuple[Change, ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Merge:
    """A write: the file's new entries, how many the run wrote, the entries of its scope that it
    removed or lowered (sorted by key), and how many entries outside its scope it kept."""

    entries: Mapping[Key, int]
    written: int
    dropped: tuple[Change, ...]
    kept: int


@dataclass(frozen=True)
class Outcome:
    """What a run did with the file, as it prints it: the segment that closes its scan line, the
    lines it prints above the scan line, and whether it wrote the file."""

    segment: str
    lines: tuple[str, ...] = ()
    wrote: bool = False


def _counted(keys: Iterable[Key], scope: Scope) -> Counter[Key]:
    """How many times the run found each key. Every finding a run prints lies in its own scope;
    one outside it would be judged by entries the run may not touch, so it stops the run."""
    found = Counter(keys)
    outside = [key for key in found if not scope.holds(key)]
    if outside:
        raise ValueError(f"{len(outside)} finding key(s) outside the run's own scope")
    return found


def judge(keys: Sequence[Key], scope: Scope, accepted: Mapping[Key, int]) -> Judgement:
    """Judge a run's finding `keys`, in the run's order, by the `accepted` entries of `scope`.

    A key found `m` times and accepted `n` times is pre-existing `m` times when `m <= n`, and
    new all `m` times when `m > n`; its entry is stale when `m < n`. An entry outside the scope
    is neither matched nor reported."""
    found = _counted(keys, scope)
    held = {key: count for key, count in accepted.items() if scope.holds(key)}
    reasons = {key: key.reason for key in held}
    pre_existing = tuple(found[key] <= held.get(key, 0) for key in keys)
    return Judgement(
        pre_existing,
        tuple(
            Change(key, count, found[key])
            for key, count in sorted(held.items())
            if found[key] < count
        ),
        tuple(
            reasons[key] if old else ""
            for key, old in zip(keys, pre_existing, strict=True)
        ),
    )


def merge(keys: Sequence[Key], scope: Scope, accepted: Mapping[Key, int]) -> Merge:
    """The entries a write leaves: every entry outside `scope` as it was, and one entry per key
    of the run's findings with its count, and with the reason the file held for it."""
    found = _counted(keys, scope)
    held = {key: key for key in accepted}
    kept = {key: count for key, count in accepted.items() if not scope.holds(key)}
    dropped = tuple(
        Change(key, count, found[key])
        for key, count in sorted(accepted.items())
        if scope.holds(key) and found[key] < count
    )
    own = {held.get(key, key): count for key, count in found.items()}
    return Merge({**kept, **own}, len(own), dropped, len(kept))


def judged(
    file: str,
    accepted: Mapping[Key, int] | None,
    judgement: Judgement,
    notes: Mapping[str, str] | None = None,
) -> Outcome:
    """What a run judged by the file printed as `file` adds to its output; `accepted` is None
    when nothing sits in the tracked location, so every finding is new.

    `notes` gives a text per kind that ends the stale line of every entry of that kind just as it
    is given, so it carries its own separator. With none, or for any other kind, the line is as
    it was."""
    if accepted is None:
        return Outcome(f"; baseline {file}: absent, every finding is new")
    count = sum(judgement.pre_existing)
    by_kind = notes or {}
    return Outcome(
        f"; baseline {file}: {count} pre-existing, {len(judgement.stale)} stale",
        tuple(
            line
            for change in judgement.stale
            for line in (
                change.line(STALE) + by_kind.get(change.key.kind, ""),
                *because(change.key.reason),
            )
        ),
    )


def written(file: str, done: Merge) -> Outcome:
    """What a run that wrote the file printed as `file` adds to its output."""
    return Outcome(
        f"; baseline {file} written: {done.written} for this run, "
        f"{len(done.dropped)} dropped, {done.kept} kept",
        tuple(
            line
            for change in done.dropped
            for line in (change.line(DROPPED), *because(change.key.reason))
        ),
        wrote=True,
    )


# --- reading -------------------------------------------------------------------------------------


class _Object:
    """A JSON object as the pairs it was written with, so a name written twice is seen: a dict
    would keep the last value and say nothing."""

    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        self.pairs = pairs


def read(workspace_folder: Path, path: Path) -> dict[Key, int] | None:
    """The entries of the file at `path`, or None when nothing sits there.

    Anything that sits there is opened only by the path the workspace guard returns. A path the
    guard turns away, anything but a regular file, and a file that cannot be read to the format
    are could not measure, naming the file and what is wrong; no value of the file is quoted."""
    data = held(workspace_folder, path)
    return None if data is None else _entries(path, data)


def held(workspace_folder: Path, path: Path) -> bytes | None:
    """The bytes of the file at `path`, or None when nothing sits there: what `write` asks for, taken
    before `read`, so that whatever comes between the two stops the write. Could not measure as `read`
    is, but for the format."""
    if not workspace.present(path):
        return None
    opened = workspace.guard(workspace_folder, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, workspace.NOT_OPENED)
    if not workspace.is_file(opened, path):
        raise CouldNotMeasure(path, None, "it is not a regular file")
    try:
        return opened.read_bytes()
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be read ({type(error).__name__})"
        ) from None


def _entries(path: Path, data: bytes) -> dict[Key, int]:
    # A leading byte order mark is dropped, as the readers of every other document drop it.
    body = data.removeprefix(BYTE_ORDER_MARK)
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as error:
        line = body[: error.start].count(b"\n") + 1
        raise CouldNotMeasure(path, line, "the file is not UTF-8 text") from None
    try:
        parsed: object = json.loads(text, object_pairs_hook=_Object)
    except json.JSONDecodeError as error:
        raise CouldNotMeasure(
            path, error.lineno, f"the file is not JSON ({error.msg})"
        ) from None
    except RecursionError:
        raise CouldNotMeasure(
            path, None, "the file is nested too deeply to read"
        ) from None
    except ValueError:
        # Not a decode error, which the clause above took: the interpreter refuses to convert a
        # whole number of more digits than its limit.
        raise CouldNotMeasure(
            path, None, "the file holds a whole number of too many digits to read"
        ) from None
    top = _fields(path, parsed, "the top level", TOP_FIELDS)
    if not _is_count(top["format"]) or top["format"] != FORMAT:
        raise CouldNotMeasure(path, None, f"the format is not {FORMAT}")
    listed = top["entries"]
    if not isinstance(listed, list):
        raise CouldNotMeasure(path, None, "`entries` is not a list")
    entries: dict[Key, int] = {}
    first: dict[Key, int] = {}
    for number, value in enumerate(cast("list[object]", listed), start=1):
        key, count = _entry(path, value, number)
        if key in first:
            raise CouldNotMeasure(
                path, None, f"entries {first[key]} and {number} hold one key"
            )
        first[key] = number
        entries[key] = count
    return entries


def _listed(names: Sequence[str]) -> str:
    return ", ".join(f"`{name}`" for name in names[:-1]) + f" and `{names[-1]}`"


def _fields(
    path: Path,
    value: object,
    what: str,
    names: tuple[str, ...],
    optional: tuple[str, ...] = (),
) -> dict[str, object]:
    """The fields of the JSON object `value`, which holds each of `names` once, each of
    `optional` at most once, and no other."""
    if not isinstance(value, _Object):
        raise CouldNotMeasure(path, None, f"{what} is not an object")
    seen: dict[str, object] = {}
    for name, given in value.pairs:
        if name in seen:
            twice = f"`{name}`" if name in (*names, *optional) else "one field"
            raise CouldNotMeasure(path, None, f"{what} names {twice} twice")
        seen[name] = given
    for name in names:
        if name not in seen:
            raise CouldNotMeasure(path, None, f"{what} has no `{name}` field")
    if not seen.keys() <= {*names, *optional}:
        raise CouldNotMeasure(
            path, None, f"{what} has a field other than {_listed((*names, *optional))}"
        )
    return seen


def _is_count(value: object) -> TypeGuard[int]:
    """A JSON integer; `true` is none, although Python counts a bool as an int."""
    return type(value) is int


def _text(path: Path, fields: Mapping[str, object], name: str, what: str) -> str:
    value = fields[name]
    if not isinstance(value, str):
        raise CouldNotMeasure(path, None, f"{what} has a `{name}` that is not a string")
    if not value:
        raise CouldNotMeasure(path, None, f"{what} has an empty `{name}`")
    return value


def _reason(path: Path, fields: Mapping[str, object], what: str) -> str:
    """The entry's reason, empty when it has none. It prints as one line, so one with a line break in
    it, which would print as `unprintable value`, is refused like an empty one."""
    if "reason" not in fields:
        return ""
    reason = _text(path, fields, "reason", what)
    if reason.isspace():
        raise CouldNotMeasure(path, None, f"{what} has a `reason` of blanks only")
    if reason.splitlines() != [reason]:
        raise CouldNotMeasure(path, None, f"{what} has a `reason` with a line break")
    return reason


def _entry(path: Path, value: object, number: int) -> tuple[Key, int]:
    what = f"entry {number}"
    fields = _fields(path, value, what, ENTRY_FIELDS, OPTIONAL_FIELDS)
    check = fields["check"]
    if not isinstance(check, str) or check not in CHECKS:
        raise CouldNotMeasure(
            path, None, f"{what} names a check other than {_listed(CHECKS)}"
        )
    file, kind, subject = (
        _text(path, fields, name, what) for name in ("file", "kind", "subject")
    )
    count = fields["count"]
    if not _is_count(count):
        raise CouldNotMeasure(
            path, None, f"{what} has a count that is not a whole number"
        )
    if count < 1:
        raise CouldNotMeasure(path, None, f"{what} has a count below 1")
    return Key(check, file, kind, subject, _reason(path, fields, what)), count


# --- writing -------------------------------------------------------------------------------------


def _escaped(char: str) -> str:
    """One character of a JSON string as ASCII: a quote and a backslash escaped, and anything
    outside printable ASCII, a control character included, written as a `\\u` escape."""
    if char in '"\\':
        return "\\" + char
    if " " <= char <= "~":
        return char
    code = ord(char)
    if code > 0xFFFF:  # outside the basic plane: a surrogate pair, as JSON spells one
        code -= 0x10000
        return f"\\u{0xD800 | (code >> 10):04x}\\u{0xDC00 | (code & 0x3FF):04x}"
    return f"\\u{code:04x}"


def _quoted(value: str) -> str:
    return '"' + "".join(_escaped(char) for char in value) + '"'


def _row(key: Key, count: int) -> str:
    named = ", ".join(
        f'"{name}": {_quoted(value)}'
        for name, value in (
            ("check", key.check),
            ("file", key.file),
            ("kind", key.kind),
            ("subject", key.subject),
        )
    )
    why = f', "reason": {_quoted(key.reason)}' if key.reason else ""
    return f'    {{{named}, "count": {count}{why}}}'


def serialized(entries: Mapping[Key, int]) -> bytes:
    """The file's bytes for `entries`: one byte sequence for one set of entries, whatever their
    order, every byte ASCII, LF line ends and one final newline."""
    rows = [_row(key, entries[key]) for key in sorted(entries)]
    listed = "[]" if not rows else "[\n" + ",\n".join(rows) + "\n  ]"
    return f'{{\n  "format": {FORMAT},\n  "entries": {listed}\n}}\n'.encode("ascii")


def write(
    workspace_folder: Path, path: Path, entries: Mapping[Key, int], was: bytes | None
) -> None:
    """Write the whole file through the workspace guard. A file that no longer holds `was` (`held`), a
    path the guard turns away, a write the
    system refuses, or a name that git keeps as a link and this checkout holds as text (`link_text`),
    also one deleted without a commit, is could not measure naming the file."""
    if link_text.takes_no_write(path):
        raise CouldNotMeasure(path, None, f"it {link_text.AS_TEXT}")
    workspace.write_file(workspace_folder, path, serialized(entries), was)
