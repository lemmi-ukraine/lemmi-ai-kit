"""What one team doc says of itself: its header lines, and the list of its changes.

    # Payment flow

    - Owner: octocat
    - Version: 2026-12-24
    - As of: api 1a2b3c4 src/orders, src/pay; web not checked

    ## Changes

    - 2026-12-24, octocat: first version, because three services share this flow

`read_doc` takes the name of one Markdown file and its text. It opens nothing and runs nothing. `As of`
has one entry per service, with the commit that was read and the paths that the doc covers, or only a day
for a doc about no code. Four rules hold:

1. **A line that only a person would read as a header line is named, never passed over**, whatever mark is
   before it. So is a value that goes on below its line, a line given twice, and a value of another form,
   each with its line and how to fix it. Not seen: a header written as a table.
2. **A file without a header line is an older one, and no error.** Such a file often has `**Owner:** x` or
   `- Version: 3.2`, so a line that is not typed as `- Owner:`, in small or capital letters, and a version
   that is no day are only a note there. `As of` in any spelling makes a team doc. Below another heading,
   or in front matter, it is a note, and the file is no older one either (`OtherFile.elsewhere`).
   One line with these words is none of it: a plain `As of: <commit or day>` is the caption that the kit's
   rules for the docs people read ask for above a diagram or a table. So a doc about no code whose header
   stands in the wrong place and lacks its dashes is only counted as an older file. Right above a table or
   a code block it is the caption under the title too, whatever it says, but for one that names the paths
   of a service. With anything else below it, in a file with no header line `As of`, it is named there: it
   may be the header line without its dash.
3. **A change is never lost.** In the list of the changes a line that a day leads reads or is named.
4. **A covered path is a plain name**, of a file or a folder inside the service, and never a pattern.

The texts of a `TeamDoc` that say what is wrong are ready to print: what a file holds is in them as code.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath, PureWindowsPath

from lemmi_ai_kit import spec_tables, task_header, team_project, usage_report
from lemmi_ai_kit.spec_tables import (
    CouldNotMeasure,
    SourceLine,
    _refuse_open_fences,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.task_files import code, placed

OWNER, VERSION, AS_OF = "Owner", "Version", "As of"
CHANGES = "Changes"
_FORMS: Mapping[str, str] = {
    OWNER: "- Owner: octocat",
    VERSION: "- Version: 2026-12-24",
    AS_OF: "- As of: api 1a2b3c4 src/orders, src/pay; web not checked",
    CHANGES: "- 2026-12-24, octocat: what changed, because of what",
}

COMMA_ADVICE = "for a name that holds a comma or a semicolon write its folder"

# A code block, a text in code or a comment, whichever begins first: a mark of the others in it is text.
_HIDDEN_RE = re.compile(
    r"^(?P<marks>[ \t]*+(?:(?:[-*+]|[0-9]++[.)])[ \t]++)*+)(?P<fence>`{3,}+(?!.*`)|~{3,}+)"
    r".*+(?:\n(?![ \t]*(?P=fence)[`~]*[ \t]*$).*+)*+(?:\n.*+)?"
    r"|(?<!`)(?P<tick>`++)[^`\n]*+(?:(?!(?P=tick)(?!`))`++[^`\n]*+)*+(?P=tick)"
    r"|(?P<comment>^[ \t]*<!--(?s:(?!-->).)*+(?:-->)?|<!--(?:(?!-->).)*+(?:-->)?)",
    re.MULTILINE,
)
_FIELD_RE = re.compile(
    rf" {{0,3}}[-*+][ \t]+(?P<name>{OWNER}|{VERSION}|{AS_OF}) *:(?P<value>.*)"
)
# What a person passes over before the first word of a line: a tag, a ticked box, a number, any other mark.
_MARK = r"(?:<[^<>]*>|\[[xX]\]|[0-9]+[.)]|[\W_])"
# What a person takes for one of the three lines, however its name is typed. The other colon is the wide
# one of the keyboards for Chinese and Japanese.
_NEAR_RE = re.compile(
    rf"(?P<marks>{_MARK}*+)(?P<name>(?i:owner|version|as[\W_]*of))(?:<[^<>]*>|[*_`~\s])*[:\uff1a](?P<value>.*)"
)
_LIST_MARK_RE = re.compile(r"\s*[-*+]\s+")
_CAPTION_RE = re.compile(
    r"\s*As of: *(?P<code>`?)(?:[0-9A-Fa-f]{7,64}|[0-9]{4}-[0-9]{2}-[0-9]{2})(?P=code)\s*"
)
_ABOVE_RE = re.compile(r"\s*As of:(?P<value>.*)")
# A text in code with a colon in it, at the start of a line: an example, and no header line.
_EXAMPLE_RE = re.compile(
    r"(?:[0-9]+[.)]|[^\w`])*+(?P<fence>`++)[^`:\uff1a]*+[:\uff1a][^`]*+(?P=fence)"
)
_ELSEWHERE = (
    "header lines do not count here; to fix, put them as a list under the title, above the next "
    "heading, or leave this line when it is none"
)
# Below a list item, the start of something else than the rest of its text.
_BLOCK_RE = re.compile(r" {0,3}(?:[-*+>#<|]|[0-9]+[.)] )")
_ENTRY_RE = re.compile(
    r"(?P<service>.+?(?<! )) ++(?:not ++checked|(?P<commit>[0-9A-Fa-f]{7,64}) ++(?P<paths>.+))"
)
_ITEM_RE = re.compile(r"\s*[-*+](?:\s+(?P<text>.*))?")
_CHANGE_RE = re.compile(r"(?P<day>[0-9-]{10}) *, *(?P<what>[^:]*[^:\s] *: *\S.*)")
_DAY = r"(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}\.[0-9]{2}\.[0-9]{4})(?![0-9])"
_LED_BY_A_DAY_RE = re.compile(rf"(?:(?!{_DAY}){_MARK})*+{_DAY}.*")
# An address in a word such as `[#12](https://git.example.test/api/pull/12)`.
_ADDRESS_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://.*")
# One that ends with a place on its page, such as a comment, and has no other part that may be a secret.
_PLACE_ON_A_PAGE_RE = re.compile(
    r"https?://[A-Za-z0-9.-]+(?::[0-9]+)?/[^@?#;]*#[A-Za-z0-9_-]+[)\]>.,:]*"
)
_UNDERLINE_RE = re.compile(r" {0,3}(?:-+|=+)[ \t]*")


@dataclass(frozen=True)
class Covered:
    """One entry of `As of`. Without a commit the doc itself says that the service was not checked."""

    service: str
    commit: str = ""  # its first digits, 7 to 64 of them, in small letters
    paths: tuple[str, ...] = ()  # an empty text for the whole service


@dataclass(frozen=True)
class OtherFile:
    """A file that is no team doc."""

    notes: tuple[str, ...]
    elsewhere: bool  # whether it has an `As of` line where header lines do not count


@dataclass(frozen=True)
class TeamDoc:
    name: str  # as it was given
    owner: str  # empty when it is not named, or not readable
    as_of: date | tuple[Covered, ...] | str  # a text says why it does not read
    faults: tuple[str, ...]  # of the other two header lines
    changes: tuple[tuple[date, str], ...]  # each day, with the person and the text
    change_faults: tuple[str, ...]


def _without_comments(name: str, text: str) -> str:
    """`text` with each comment taken out and each line in its place: a template may hold examples in
    comments. One that begins a line may go on over others; elsewhere it ends on its line."""

    def shown(found: re.Match[str]) -> str:
        if found[
            "fence"
        ]:  # the reader of blocks does not know one on the line of a list mark
            marks = len(found["marks"])
            return " " * marks + found[0][marks:]
        if not found["comment"]:
            return found[0]
        if not found[0].endswith("-->"):
            if found.start() and found.string[found.start() - 1] != "\n":
                return found[0]
            line = found.string.count("\n", 0, found.start()) + 1
            raise CouldNotMeasure(Path(name), line, "a comment that is never closed")
        return "\n" * found[0].count("\n")

    return _HIDDEN_RE.sub(shown, "\n".join(spec_tables.split_lines(text)))


def _path(text: str) -> str | None:
    """`text` as a path below the folder of a service, empty for that folder, None when it is none."""
    read = PureWindowsPath(text)
    if (
        not text
        or read.anchor
        or ".." in read.parts
        or re.search(r"[*\\]|^:|://", text)
    ):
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
        if found is None or "://" in found["service"]:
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
                f"folder inside the service, with `/`, no `..`, no `*` and no `:` before it, and {COMMA_ADVICE}"
            )
        entries[service] = Covered(service, str(found["commit"]).lower(), read)
    return tuple(entries.values())


def _is_day(text: str) -> bool:
    try:
        usage_report.parse_day(text)
    except ValueError:
        return False
    return True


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


def _near(text: str) -> tuple[str, bool, str] | None:
    """Which header line a person takes `text` for, whether it has the mark of a list, and its value."""
    found = _NEAR_RE.fullmatch(text)
    if found is None:
        return None
    name = str(found["name"]).capitalize()
    listed = _LIST_MARK_RE.fullmatch(found["marks"]) is not None
    return name if name in _FORMS else AS_OF, listed, str(found["value"]).strip()


def _is_caption(lines: Sequence[SourceLine], at: int) -> bool:
    """Whether the line at `at` is the caption of the table or the code block right below it. One that
    says for a service which paths were read is a header line without its mark."""
    found = _ABOVE_RE.fullmatch(lines[at].text)
    if found is None:
        return False
    # No slice of the lines: a file may have many such lines.
    texts = (lines[n] for n in range(at + 1, len(lines)) if lines[n].text.strip())
    below = next(texts, None)
    if below is None or not (below.fenced or below.text.lstrip().startswith("|")):
        return False
    return not isinstance(_as_of(found["value"].strip()), tuple)


def _as_of_among(lines: Sequence[SourceLine]) -> int | None:
    """The number of the first line that a person takes for an `As of` line, none when there is none. An
    example in code is none, nor is the caption of a diagram or a table."""
    for at, line in enumerate(lines):
        if (
            line.fenced
            or _is_caption(lines, at)
            or _CAPTION_RE.fullmatch(line.text)
            or _EXAMPLE_RE.match(line.text)
        ):
            continue
        near = _near(line.text)
        if near is not None and near[0] == AS_OF:
            return line.number
    return None


def _said(faults: Sequence[tuple[int, str]]) -> tuple[str, ...]:
    """Each of `faults` ready to print, with its line when it has one."""
    return tuple(
        f"line {line}: {code(what)}" if line else code(what)
        for line, what in sorted(faults)
    )


class _Header:
    """The header lines among `lines`, and what is wrong with each."""

    def __init__(self, lines: Sequence[SourceLine]) -> None:
        self.values: dict[str, str] = {}
        self.first: dict[str, int] = {}  # the number of the line of each value
        self.faults: dict[str, list[tuple[int, str]]] = {}
        self.meant = False  # whether the file was meant as a team doc
        captions: list[int] = []
        alike: list[tuple[str, int]] = []
        for at, line in enumerate(lines):
            if line.fenced or _is_caption(lines, at) or _EXAMPLE_RE.match(line.text):
                continue
            if (found := _FIELD_RE.fullmatch(line.text)) is not None:
                self._keep(str(found["name"]), str(found["value"]), lines, at)
            elif _CAPTION_RE.fullmatch(line.text):
                captions.append(line.number)
            elif (near := _near(line.text)) is not None:
                name, listed, value = near
                self.meant |= name == AS_OF or listed and self._makes_one(name, value)
                alike.append((name, line.number))
        for (
            name,
            number,
        ) in alike:  # beside a line that reads, it is a sentence of the doc
            if name == AS_OF or name not in self.values:
                self._refuse_form(name, number)
        if captions and AS_OF not in self.values:
            self.meant = True
            self._refuse_form(AS_OF, captions[0])

    @staticmethod
    def _makes_one(name: str, value: str) -> bool:
        return name != VERSION or _is_day(value)

    def _refuse(self, name: str, line: int, what: str) -> None:
        self.faults.setdefault(name, []).append((line, what))

    def _refuse_form(self, name: str, line: int) -> None:
        what = f"this line is not read as `{name}`; to fix, write it as `{_FORMS[name]}`, or take it "
        self._refuse(name, line, f"{what}out when the doc has that line already")

    def _keep(
        self, name: str, value: str, lines: Sequence[SourceLine], at: int
    ) -> None:
        self.meant |= self._makes_one(name, value.strip())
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
        if VERSION in self.values and not _is_day(self.values[VERSION]):
            what = f"`{VERSION}` is no day; to fix, write it as `{_FORMS[VERSION]}`"
            self._refuse(VERSION, self.first[VERSION], what)

    def check_missing(self) -> None:
        for name in (OWNER, VERSION):
            if name not in self.values and name not in self.faults:
                what = f"there is no line `{name}`; to fix, write `{_FORMS[name]}` under the title"
                self._refuse(name, 0, what)

    def as_of(self, elsewhere: int | None) -> date | tuple[Covered, ...] | str:
        """What `As of` says. Its faults are in the answer, and no longer among the others. `elsewhere` is
        the number of such a line where header lines do not count."""
        if AS_OF not in self.faults and AS_OF in self.values:
            read = _as_of(self.values[AS_OF])
            if not isinstance(read, str):
                return read
            self._refuse(AS_OF, self.first[AS_OF], read)
        what = f"there is no such line; to fix, write `{_FORMS[AS_OF]}` under the title"
        missing = (0, what) if elsewhere is None else (elsewhere, _ELSEWHERE)
        return "; ".join(_said(self.faults.pop(AS_OF, [missing])))


def _items(lines: Sequence[SourceLine]) -> list[tuple[int, str]]:
    """The entries of each `## Changes` list with the number of their line. The text of one goes on over
    the lines below it, as in Markdown. A line or a heading that a day leads is always an entry of its
    own, whatever mark is before the day and however deep it stands, so that it reads or is refused, and
    is never passed over nor taken for the text of an older change."""
    items: list[tuple[int, list[str]]] = []
    inside = joins = False
    depth: int | None = None  # of the item above; none below a heading
    for line, below in zip(lines, (*lines[1:], None), strict=True):
        if line.fenced or not line.text.strip():
            joins = False
            continue
        head = spec_tables.HEADING_RE.fullmatch(line.text)
        dated = inside and _LED_BY_A_DAY_RE.fullmatch(line.text) is not None
        if head is not None and not dated:
            if len(head[1]) <= 2:
                inside = head.groups() == ("##", CHANGES)
            depth, joins = None, False
        elif inside:
            item = _ITEM_RE.fullmatch(line.text)
            nested = depth is not None and _indent(line) >= depth + 2
            if dated or item is not None and not nested:
                items.append((line.number, [item["text"] or "" if item else ""]))
                depth, joins = _indent(line), True
            elif nested or joins:
                items[-1][1].append(line.text)
            elif (
                below is not None
                and _UNDERLINE_RE.fullmatch(below.text)
                and _BLOCK_RE.match(line.text) is None
            ):
                # This text is a heading, of the first or the second level.
                inside = False
    return [(number, " ".join(" ".join(texts).split())) for number, texts in items]


def _without_password(text: str) -> str:
    """`text` with a note in the place of each address that may hold a password."""
    words = text.split(" ")
    for at, word in enumerate(words):
        address = _ADDRESS_RE.search(word)
        if address is None or _PLACE_ON_A_PAGE_RE.fullmatch(address[0]):
            continue
        shown = task_header.shown_value(address[0], word)
        if not shown.startswith("`"):
            words[at] = shown
    return " ".join(words)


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
            what = f"this is no change; to fix, write it as `{_FORMS[CHANGES]}`, or, when it goes on "
            what += "with the text above it, let it not begin with a day"
            faults.append(f"line {number}: {code(what)}")
        else:
            changes.append((day, _without_password(found["what"]) if found else ""))
    if not items:
        what = f"there is no change below a line `## {CHANGES}`; to fix, write each there as "
        faults.append(code(f"{what}`{_FORMS[CHANGES]}`"))
    return tuple(changes), tuple(faults)


def read_doc(name: str, text: str, asked: bool = False) -> TeamDoc | OtherFile:
    """What the file `name` that holds `text` is. One that was `asked` for by its name is a team doc in any
    case, and one with header lines then needs all three: its author checks an edit so. Raises `CouldNotMeasure` for a code block or a comment without an end, which would hide what is
    below it."""
    document = spec_tables.parse_document(Path(name), _without_comments(name, text))
    _refuse_open_fences(document)
    lines = document.lines
    part = _header_part(lines)
    header = _Header(part)
    header.check_version()
    looked_at = {line.number for line in part}
    elsewhere = _as_of_among([line for line in lines if line.number not in looked_at])
    faults = [fault for found in header.faults.values() for fault in found]
    if not header.meant and not asked:
        if elsewhere is not None:
            faults.append((elsewhere, _ELSEWHERE))
        notes = tuple(placed(name, line, what) for line, what in sorted(faults))
        return OtherFile(notes, elsewhere is not None)
    if header.meant and asked:
        header.check_missing()
    owner = header.owner()
    as_of = header.as_of(elsewhere)
    changes, change_faults = _changes(lines)
    return TeamDoc(
        name=name,
        owner=owner,
        as_of=as_of,
        faults=_said([fault for found in header.faults.values() for fault in found]),
        changes=changes,
        change_faults=change_faults,
    )
