"""What one team doc says of itself: its header lines, and the list of its changes.

    # Payment flow

    - Owner: octocat
    - Version: 2026-12-24
    - As of: api 1a2b3c4 src/orders, src/pay; web not checked

    ## Changes

    - 2026-12-24, octocat: first version, because three services share this flow

`read_doc` takes the name of one Markdown file and its text. It opens nothing and runs nothing. `As of`
has one entry per service, with the commit that was read and the paths that the doc covers, or only a day
for a doc about no code. Three rules hold:

1. **A line that only a person would read as a header line is named, never passed over.** So is a value
   that goes on below its line, a line given twice, and a value of another form, each with its line and
   how to fix it. Not seen: a header written as a table.
2. **A file without a header line is an older one, and no error.** Such a file often has `**Owner:** x`,
   so a line that is not typed as `- Owner:`, in small or capital letters, is only a note there. `As of`
   in any spelling makes a team doc, because nothing else uses it.
3. **A covered path is a plain name**, of a file or a folder inside the service, and never a pattern.

The texts of a `TeamDoc` that say what is wrong are ready to print: what a file holds is in them as code.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath, PureWindowsPath

from lemmi_ai_kit import spec_tables, task_header, team_project, usage_report
from lemmi_ai_kit.spec_tables import SourceLine
from lemmi_ai_kit.task_files import code, placed

OWNER, VERSION, AS_OF = "Owner", "Version", "As of"
CHANGES = "Changes"
_FORMS: Mapping[str, str] = {
    OWNER: "- Owner: octocat",
    VERSION: "- Version: 2026-12-24",
    AS_OF: "- As of: api 1a2b3c4 src/orders, src/pay; web not checked",
    CHANGES: "- 2026-12-24, octocat: what changed, because of what",
}

_FIELD_RE = re.compile(
    rf" {{0,3}}[-*+][ \t]+(?P<name>{OWNER}|{VERSION}|{AS_OF}) *:(?P<value>.*)"
)
# What a person takes for one of the three lines, however its name is typed. A Mac types the blank
# that keeps two words together very easily.
_NEAR_RE = re.compile(
    r"\s*(?P<mark>[-*+]\s+)?(?P<bold>[*_`]*)(?P<name>(?ai:owner|version|as[ \u00a0_-]of))[*_`]*\s*:.*"
)
# Below a list item, the start of something else than the rest of its text.
_BLOCK_RE = re.compile(r" {0,3}(?:[-*+>#<|]|[0-9]+[.)] )")
_ENTRY_RE = re.compile(
    r"(?P<service>.+?) +(?:not +checked|(?P<commit>[0-9A-Fa-f]{7,40}) +(?P<paths>.+))"
)
_ITEM_RE = re.compile(r"\s*[-*+](?:\s+(?P<text>.*))?")
_CHANGE_RE = re.compile(r"(?P<day>[0-9-]{10}) *, *(?P<what>[^:]*[^:\s] *: *\S.*)")
_LED_BY_A_DAY_RE = re.compile(r" ?(?:[0-9]+[.)]|\|)? *[0-9]{4}-[0-9]{2}-[0-9]{2}\b.*")


@dataclass(frozen=True)
class Covered:
    """One entry of `As of`. Without a commit the doc itself says that the service was not checked."""

    service: str
    commit: str = ""  # its first digits, 7 to 40 of them, in small letters
    paths: tuple[str, ...] = ()  # an empty text for the whole service


@dataclass(frozen=True)
class TeamDoc:
    name: str  # as it was given
    owner: str  # empty when it is not named, or not readable
    as_of: date | tuple[Covered, ...] | str  # a text says why it does not read
    faults: tuple[str, ...]  # of the other two header lines
    changes: tuple[tuple[date, str], ...]  # each day, with the person and the text
    change_faults: tuple[str, ...]


def _path(text: str) -> str | None:
    """`text` as a path below the folder of a service, empty for that folder, None when it is none."""
    read = PureWindowsPath(text)
    if not text or read.anchor or ".." in read.parts or re.search(r"[*\\]|^:", text):
        return None
    path = PurePosixPath(text).as_posix()
    return "" if path == "." else path


def _as_of(value: str) -> date | tuple[Covered, ...] | str:
    """What the value of `As of` says, or a text that says why it does not read."""
    fix = (
        f"to fix, write it as `{_FORMS[AS_OF]}`, or only a day for a doc about no code"
    )
    if not value:
        return f"`{AS_OF}` is empty; {fix}"
    if team_project.printed(value, "") != value or "`" in value:
        what = f"`{AS_OF}` holds a backtick, or a tab or another character that does not print"
        return f"{what}; to fix, take it out"
    try:
        return usage_report.parse_day(value)
    except ValueError:
        pass
    entries: dict[str, Covered] = {}
    for part in map(str.strip, value.split(";")):
        shown = task_header.shown_value(value, part) if part else "an empty entry"
        found = _ENTRY_RE.fullmatch(part)
        if found is None:
            return f"`{AS_OF}` holds {shown}, which is no entry for a service; {fix}"
        service = str(found["service"])
        if service in entries:
            what = f"`{AS_OF}` names {task_header.shown_value(value, service)} twice"
            return f"{what}; to fix, write one entry for it, with all its paths"
        if found["commit"] is None:
            entries[service] = Covered(service)
            continue
        paths = [_path(path.strip()) for path in str(found["paths"]).split(",")]
        read = tuple(dict.fromkeys(path for path in paths if path is not None))
        if None in paths:
            return (
                f"`{AS_OF}` holds {shown}, where a path is none; to fix, write each as a file or a "
                "folder inside the service, with `/`, no `..`, no `*` and no `:` before it, and for "
                "a name that holds a comma or a semicolon write its folder"
            )
        entries[service] = Covered(service, str(found["commit"]).lower(), read)
    return tuple(entries.values())


def _header_part(lines: Sequence[SourceLine]) -> Sequence[SourceLine]:
    """The lines where the header lines are looked for: from the first heading, the title, to the next
    one. Those above the first are the place when the title is missing or underlined."""
    if lines and lines[0].text.rstrip() == "---":  # the front matter of another tool
        ends = (
            at for at, line in enumerate(lines) if at and line.text.rstrip() == "---"
        )
        lines = lines[next(ends, -1) + 1 :]
    heads = [
        at
        for at, line in enumerate(lines)
        if not line.fenced and spec_tables.HEADING_RE.fullmatch(line.text)
    ]
    above = lines[: heads[0]] if heads else lines
    if any(_FIELD_RE.fullmatch(line.text) for line in above if not line.fenced):
        return above
    return lines[: heads[1]] if len(heads) > 1 else lines


def _indent(line: SourceLine) -> int:
    return len(line.text) - len(line.text.lstrip())


def _goes_on(lines: Sequence[SourceLine], at: int) -> bool:
    """Whether Markdown reads the text below the line at `at` as a part of that list item."""
    below = next((line for line in lines[at + 1 :] if line.text.strip()), None)
    if below is None or _NEAR_RE.fullmatch(below.text):
        return False
    if _indent(below) >= _indent(lines[at]) + 2:
        return True
    joined = below.number == lines[at].number + 1
    return joined and not below.fenced and _BLOCK_RE.match(below.text) is None


class _Header:
    """The header lines among `lines`, and what is wrong with each."""

    def __init__(self, lines: Sequence[SourceLine]) -> None:
        self.values: dict[str, str] = {}
        self.first: dict[str, int] = {}  # the number of the line of each value
        self.faults: dict[str, list[tuple[int, str]]] = {}
        self.near: list[tuple[int, str]] = []
        self.meant = False  # whether the file was meant as a team doc
        for at, line in enumerate(lines):
            if line.fenced:
                continue
            if (found := _FIELD_RE.fullmatch(line.text)) is not None:
                self._keep(str(found["name"]), str(found["value"]), lines, at)
            elif (alike := _NEAR_RE.fullmatch(line.text)) is not None:
                name = re.sub("[\u00a0_-]", " ", str(alike["name"])).capitalize()
                self.meant |= name == AS_OF or bool(alike["mark"] and not alike["bold"])
                what = f"this line is not read as `{name}`; to fix, write it as `{_FORMS[name]}`, "
                what += "or take it out when the doc has that line already"
                self.near.append((line.number, what))
                self._refuse(name, line.number, what)

    def _refuse(self, name: str, line: int, what: str) -> None:
        self.faults.setdefault(name, []).append((line, f"line {line}: {code(what)}"))

    def _keep(
        self, name: str, value: str, lines: Sequence[SourceLine], at: int
    ) -> None:
        self.meant = True
        number = lines[at].number
        if name in self.values:
            what = f"`{name}` is given twice, first on line {self.first[name]}; to fix, keep one of "
            self._refuse(name, number, f"{what}the two lines")
            return
        self.values[name] = value.strip()
        self.first[name] = number
        if _goes_on(lines, at):
            what = f"the value of `{name}` goes on below its line; to fix, write it whole on the "
            self._refuse(name, number, f"{what}line")

    def owner(self) -> str:
        value = self.values.get(OWNER, "")
        if OWNER in self.values and not task_header.is_login(value):
            shown = task_header.shown_value(value, value) if value else "nothing"
            what = f"`{OWNER}` holds {shown}, which is no login; to fix, write the login of one "
            what += "person on the git host, without `@`"
            self._refuse(OWNER, self.first[OWNER], what)
        return "" if OWNER in self.faults else value

    def check_version(self) -> None:
        if VERSION in self.values:
            try:
                usage_report.parse_day(self.values[VERSION])
            except ValueError:
                what = f"`{VERSION}` is no day; to fix, write it as `{_FORMS[VERSION]}`"
                self._refuse(VERSION, self.first[VERSION], what)

    def as_of(self) -> date | tuple[Covered, ...] | str:
        """What `As of` says. Its faults are in the answer, and no longer among the others."""
        if AS_OF not in self.faults and AS_OF in self.values:
            read = _as_of(self.values[AS_OF])
            if not isinstance(read, str):
                return read
            self._refuse(AS_OF, self.first[AS_OF], read)
        what = f"there is no such line; to fix, write `{_FORMS[AS_OF]}` under the title"
        return "; ".join(said for _, said in self.faults.pop(AS_OF, [(0, code(what))]))


def _items(lines: Sequence[SourceLine]) -> list[tuple[int, str]]:
    """The entries of each `## Changes` list with the number of their line. The text of one goes on over
    the lines below it, as in Markdown. A line that a day leads is one too, whatever is before the
    day, so that it is refused and not passed over."""
    items: list[tuple[int, list[str]]] = []
    inside = joins = False
    depth: int | None = None  # of the item above; none below a heading
    for line in lines:
        head = None if line.fenced else spec_tables.HEADING_RE.fullmatch(line.text)
        if head is not None:
            if len(head[1]) <= 2:
                inside = head.groups() == ("##", CHANGES)
            depth = None
        if head is not None or not line.text.strip():
            joins = False
        elif inside and not line.fenced:
            item = _ITEM_RE.fullmatch(line.text)
            if depth is not None and _indent(line) >= depth + 2:
                items[-1][1].append(line.text)
            elif item is not None or _LED_BY_A_DAY_RE.fullmatch(line.text):
                items.append((line.number, [item["text"] or "" if item else ""]))
                depth = _indent(line)
                joins = True
            elif joins:
                items[-1][1].append(line.text)
    return [(number, " ".join(" ".join(texts).split())) for number, texts in items]


def _changes(
    lines: Sequence[SourceLine],
) -> tuple[tuple[tuple[date, str], ...], tuple[str, ...]]:
    """The changes that the doc lists, and what is wrong with the list."""
    changes: list[tuple[date, str]] = []
    faults: list[str] = []
    items = _items(lines)
    for number, text in items:
        found = _CHANGE_RE.fullmatch(text)
        try:
            day = usage_report.parse_day(found["day"] if found else "")
        except ValueError:
            what = f"this is no change; to fix, write it as `{_FORMS[CHANGES]}`"
            faults.append(f"line {number}: {code(what)}")
        else:
            changes.append((day, str(found["what"]) if found else ""))
    if not items:
        what = f"there is no change below a line `## {CHANGES}`; to fix, write each there as "
        faults.append(code(f"{what}`{_FORMS[CHANGES]}`"))
    return tuple(changes), tuple(faults)


def read_doc(name: str, text: str, asked: bool = False) -> TeamDoc | tuple[str, ...]:
    """The team doc `name` that holds `text`, or, for a file without header lines, the notes about it,
    most often none. A file that was `asked` for by its name is a team doc in any case."""
    lines = spec_tables.parse_document(Path(name), text).lines
    header = _Header(_header_part(lines))
    if not header.meant and not asked:
        return tuple(placed(name, number, what) for number, what in header.near)
    owner = header.owner()
    header.check_version()
    as_of = header.as_of()
    changes, change_faults = _changes(lines)
    return TeamDoc(
        name=name,
        owner=owner,
        as_of=as_of,
        faults=tuple(
            said
            for _, said in sorted(
                fault for found in header.faults.values() for fault in found
            )
        ),
        changes=changes,
        change_faults=change_faults,
    )
