"""The header of a task file, `tasks/<PREFIX>-<slug>.md`: six fields that say where a task stands.

    ---
    status: blocked
    services: [api, web]
    owner: octocat
    depends-on: [refund-table, "the client's answer"]
    pull-requests: [https://github.com/example/api/pull/12]
    ---

`read_task` takes one file's name and its bytes, so a file on disk and a file of a commit read the
same way. It opens nothing, runs nothing and writes nothing. It gives one of three answers: a task
(`TeamTask`); None for a file without a header; or `Unreadable`, with every problem it found, each
with its line and how to fix it. Three rules hold, because the page counts what this reader gives it:

1. **A header is a small form of its own, not YAML.** One `field: value` a line, in any order,
   between two `---` lines, the first of them the first line of the file. People type it by hand, so
   spaces around a name or a value, empty lines, CRLF, a byte order mark and a list without its square
   brackets all read. In `depends-on` a bare word is the slug of a task, and a text in double quotes
   is a wait in words, which may hold commas. An empty value, `[]` too, is a field not filled in.
2. **What does not fit the form is refused, never guessed.** A field given twice, a value that goes on
   over the next line, a tab or another control character, a list with one bracket, an open quote or an
   empty entry, a value of another form, a field the status requires and that is empty, and a day in
   `closed` while the task is open. An unknown field is a note and the task still reads, so a misspelt
   optional field is seen.
3. **A file that was meant as a task is never passed over.** A block with at least one of the six
   fields is a header, and then a missing closing line or a file name of another kind makes the file
   not readable, as does any byte that is not UTF-8 text. Every other file is without a header.
   Not seen: a `---` block below an empty line, or one where every field name has a capital letter.

What needs another file is not checked here: whether the team map has a service, whether a task has
the slug that another waits for, and tasks that wait for each other.

A `Finding` shows the refused value, with `?` for each character that does not print. It is still text
from a file: whoever puts it on a page shows it as code, like a title or a wait. An address that may
hold a password or a token is not shown.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Literal

from lemmi_ai_kit import spec_tables
from lemmi_ai_kit.spec_tables import SourceLine

Status = Literal["in-progress", "blocked", "ready", "idea", "done", "dropped"]
# In the order the page shows them, the open ones first.
OPEN_STATUSES: tuple[Status, ...] = ("in-progress", "blocked", "ready", "idea")
STATUSES: tuple[Status, ...] = (*OPEN_STATUSES, "done", "dropped")

STATUS = "status"
SERVICES = "services"
OWNER = "owner"
DEPENDS_ON = "depends-on"
PULL_REQUESTS = "pull-requests"
CLOSED = "closed"
FIELDS = (STATUS, SERVICES, OWNER, DEPENDS_ON, PULL_REQUESTS, CLOSED)

# What each status needs filled in, besides `services`, which every header names.
_NEEDS: Mapping[Status, tuple[str, ...]] = {
    "in-progress": (OWNER,),
    "blocked": (DEPENDS_ON,),
    "done": (OWNER, CLOSED),
    "dropped": (CLOSED,),
}
_FIX_EMPTY: Mapping[str, str] = {
    OWNER: "write the login of the person who does it, or did it",
    DEPENDS_ON: "write what it waits for: the slug of a task, or a text in double quotes",
    CLOSED: "write the day it was closed, such as 2026-12-24",
}

_RULE = "---"  # the line above the header, and the one below it
_KNOWN_FIELD_RE = re.compile(rf"\s*(?P<name>{'|'.join(FIELDS)})\s*:(?P<value>.*)")
# Another name at the margin with a space after its colon. Without that space it may be an address
# that goes on from the line above, and indented it may belong to the value above.
_UNKNOWN_FIELD_RE = re.compile(r"(?P<name>[^\W\d_][\w .-]*):(?:\s.*)?")
_EMPTY_LIST_RE = re.compile(r"\[\s*\]")
_QUOTED_RE = re.compile(r'"(?P<text>[^"]*)"')

# Every form is matched whole (`fullmatch`), and names its characters: `\d` and `\w` would take the
# digits and letters of every script.
_SLUG = r"[a-z0-9][a-z0-9-]*"
_LOGIN = r"[A-Za-z0-9][A-Za-z0-9._-]*"
_SLUG_RE = re.compile(_SLUG)
_FILE_NAME_RE = re.compile(rf"[A-Z]+-(?P<slug>{_SLUG})\.md")
_LOGIN_RE = re.compile(_LOGIN)
_DAY_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ADDRESS_RE = re.compile(
    r"https://[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::[0-9]{1,5})?"
    r"(?:/(?:[A-Za-z0-9._-]|%[0-9A-Fa-f]{2})+)+/[0-9]+"
)
_GH_ADDRESS_RE = re.compile(
    rf"https://github\.com/{_LOGIN}/(?!\.\.?/)[A-Za-z0-9._-]+/pull/[0-9]+"
)
# Around one of these an address may carry a password or a token.
_SECRET_SIGN_RE = re.compile(r"[@?#]")


@dataclass(frozen=True)
class Finding:
    """A problem of one line of a task file, with its remedy, or a note about it."""

    file: str  # the name as it was given
    line: int
    text: str


@dataclass(frozen=True)
class PullRequest:
    address: str
    for_gh: bool  # what `may_go_to_gh` says of the address


@dataclass(frozen=True)
class TeamTask:
    slug: str
    title: str  # the first heading below the header, the slug when there is none
    status: Status
    services: tuple[str, ...]
    services_line: int
    owner: str | None
    depends_on: tuple[str, ...]  # the slugs in `depends-on`
    waits: tuple[str, ...]  # the waits in words there, without their quotes
    depends_on_line: int  # 1 when the field is not there
    pull_requests: tuple[PullRequest, ...]
    closed: date | None
    notes: tuple[Finding, ...]


@dataclass(frozen=True)
class Unreadable:
    """A file that is not readable: at least one problem, in the order of the lines."""

    problems: tuple[Finding, ...]
    notes: tuple[Finding, ...]


def is_login(value: str) -> bool:
    """Whether `value` has the form of a login on a git host: ASCII letters, digits, `-`, `_` and
    `.`, a letter or a digit first."""
    return _LOGIN_RE.fullmatch(value) is not None


def may_go_to_gh(address: str) -> bool:
    """Whether `address` may be put into a `gh` command: only the exact form
    `https://github.com/<owner>/<repository>/pull/<number>`."""
    return _GH_ADDRESS_RE.fullmatch(address) is not None


def _shown(value: str) -> str:
    """`value` as a message quotes it, with `?` for each character that does not print."""
    return "".join(char if char.isprintable() else "?" for char in value)


@dataclass(frozen=True)
class _Field:
    line: int
    value: str | None  # None: refused already, so nothing more is said about it


class _Header:
    """The fields of one header, and what is wrong with them so far."""

    def __init__(self, file: str) -> None:
        self.file = file
        self.fields: dict[str, _Field] = {}
        self.problems: list[Finding] = []
        self.notes: list[Finding] = []

    def refuse(self, line: int, what: str, fix: str) -> None:
        self.problems.append(Finding(self.file, line, f"{what}; to fix, {fix}"))

    def unreadable(self) -> Unreadable:
        problems = sorted(self.problems, key=lambda problem: problem.line)
        return Unreadable(tuple(problems), tuple(self.notes))

    def line(self, name: str) -> int:
        """The line of a field, the header's first when the field is not there."""
        found = self.fields.get(name)
        return 1 if found is None else found.line

    def value(self, name: str) -> str:
        """The value of a field; empty when it is not there or refused already."""
        found = self.fields.get(name)
        return "" if found is None or found.value is None else found.value

    def read_lines(self, lines: Sequence[SourceLine]) -> None:
        """Keeps each field, and refuses each line that is none. Lines that are none and follow one
        another are named once: they are one long value, or the text below a header whose closing
        line is missing. The field above them may lack a part of its value, so it is not judged."""
        above: str | None = None
        stray = False
        for line in lines:
            known = _KNOWN_FIELD_RE.fullmatch(line.text)
            unknown = None if known else _UNKNOWN_FIELD_RE.fullmatch(line.text)
            if known is not None:
                above = str(known["name"])
                stray = False
                self._keep(line.number, above, str(known["value"]).strip())
            elif unknown is not None:
                above = None
                stray = False
                self._note_unknown(line.number, str(unknown["name"]).strip())
            elif line.text.strip() and not stray:
                stray = True
                self.refuse(
                    line.number,
                    "this line is no `field: value`",
                    "write a value whole on the line of its field, or, when the header ends "
                    f"above this line, write `{_RULE}` there",
                )
                self._give_up(above)
            if spec_tables.UNPRINTABLE_RE.search(line.text):
                self.refuse(
                    line.number,
                    "the line holds a tab or another control character",
                    "write a space in its place",
                )
                self._give_up(above)

    def _keep(self, line: int, name: str, value: str) -> None:
        first = self.fields.get(name)
        if first is None:
            empty = _EMPTY_LIST_RE.fullmatch(value) is not None
            self.fields[name] = _Field(line, "" if empty else value)
            return
        self.refuse(
            line,
            f"`{name}` is given twice, first on line {first.line}",
            "keep one of the two lines",
        )
        self._give_up(name)

    def _give_up(self, name: str | None) -> None:
        if name is not None:
            self.fields[name] = replace(self.fields[name], value=None)

    def _note_unknown(self, line: int, name: str) -> None:
        text = (
            f"`{_shown(name)}` is no field of a task header and is not read; to fix, spell it as "
            f"one of {', '.join(FIELDS)}, or take the line out"
        )
        self.notes.append(Finding(self.file, line, text))

    def status(self) -> Status | None:
        """The status, None when it is refused."""
        found = self.fields.get(STATUS)
        if found is not None and found.value is None:
            return None
        value = self.value(STATUS)
        for status in STATUSES:
            if value == status:
                return status
        self.refuse(
            self.line(STATUS),
            f"`{STATUS}` is `{_shown(value)}`, which is no status"
            if value
            else f"there is no `{STATUS}`",
            f"write `{STATUS}: ` with one of {', '.join(STATUSES)}",
        )
        return None

    def check_needs(self, status: Status | None) -> None:
        """Refuses a header without `services`, a field that `status` needs and that is empty, and a
        day in `closed` while the task is open. With no status only the first is known."""
        if SERVICES not in self.fields:
            self.refuse(
                1,
                f"there is no `{SERVICES}`",
                f"write `{SERVICES}: []`, with the names of its services between the brackets",
            )
        if status is None:
            return
        for name in _NEEDS.get(status, ()):
            found = self.fields.get(name)
            if found is None or found.value == "":
                self.refuse(
                    self.line(STATUS if found is None else name),
                    f"`{name}` is not filled in, and a task that is `{status}` needs it",
                    _FIX_EMPTY[name],
                )
        if status in OPEN_STATUSES and self.value(CLOSED):
            self.refuse(
                self.line(CLOSED),
                f"`{CLOSED}` is filled in, and a task that is `{status}` is open",
                "take the day out, or write the status `done` or `dropped`",
            )
            self._give_up(CLOSED)

    def entries(self, name: str) -> tuple[str, ...]:
        """The entries of a list, each once, in order. A comma inside double quotes belongs to its
        entry."""
        value = self.value(name)
        if not value:
            return ()
        if value.startswith("[") != value.endswith("]"):
            self.refuse(
                self.line(name),
                f"`{name}` has one square bracket without the other",
                "write both on this line, or none",
            )
            return ()
        if value.startswith("["):
            value = value[1:-1]
        # Every second piece stands between two quotes. A line holds no line feed, so one can mark
        # the commas outside them.
        pieces = value.split('"')
        if len(pieces) % 2 == 0:
            self.refuse(
                self.line(name),
                f"`{name}` has a double quote that is never closed",
                "write a second one at the end of the text",
            )
            return ()
        pieces[::2] = [piece.replace(",", "\n") for piece in pieces[::2]]
        entries = [entry.strip() for entry in '"'.join(pieces).split("\n")]
        if "" in entries:
            self.refuse(
                self.line(name),
                f"`{name}` has an empty entry",
                "take the extra comma out",
            )
        return tuple(dict.fromkeys(entry for entry in entries if entry))

    def waits(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """What `depends-on` names: the slugs, and the waits in words."""
        slugs: list[str] = []
        words: list[str] = []
        for entry in self.entries(DEPENDS_ON):
            quoted = _QUOTED_RE.fullmatch(entry)
            text = "" if quoted is None else str(quoted["text"]).strip()
            if text:
                words.append(text)
            elif _SLUG_RE.fullmatch(entry):
                slugs.append(entry)
            else:
                self.refuse(
                    self.line(DEPENDS_ON),
                    f"`{DEPENDS_ON}` holds `{_shown(entry)}`, which is neither the slug of a task "
                    "nor a text in double quotes",
                    "write a slug, such as refund-table, or a wait in words, such as "
                    '"the client\'s answer"',
                )
        return tuple(slugs), tuple(words)

    def pull_requests(self) -> tuple[PullRequest, ...]:
        """The pull requests in order. An address that may carry a password or a token is refused
        before the list is cut at its commas, and nothing of the field is shown."""
        example = "such as https://github.com/example/api/pull/12"
        if _SECRET_SIGN_RE.search(self.value(PULL_REQUESTS)):
            self.refuse(
                self.line(PULL_REQUESTS),
                f"`{PULL_REQUESTS}` holds an address with a `@`, a `?` or a `#`",
                f"write the plain address, {example}, with no user before the host and nothing "
                "after the number",
            )
            return ()
        found: list[PullRequest] = []
        for address in self.entries(PULL_REQUESTS):
            if _ADDRESS_RE.fullmatch(address) is None:
                self.refuse(
                    self.line(PULL_REQUESTS),
                    f"`{PULL_REQUESTS}` holds `{_shown(address)}`, which is no address of a pull "
                    "request",
                    f"write https://, the host, the path and the number at its end, {example}",
                )
            found.append(PullRequest(address, may_go_to_gh(address)))
        return tuple(found)

    def owner(self) -> str | None:
        owner = self.value(OWNER)
        if owner and not is_login(owner):
            person, at, _ = owner.partition("@")
            mail = bool(person and at)
            self.refuse(
                self.line(OWNER),
                f"`{OWNER}` is `{_shown(owner)}`, which is "
                + ("an e-mail address" if mail else "no login"),
                "write only the part before the `@`, when that is the login on the git host"
                if mail
                else "write one login on the git host: letters, digits, `-`, `_` and `.`, a letter "
                "or a digit first",
            )
        return owner or None

    def closed(self) -> date | None:
        value = self.value(CLOSED)
        if not value:
            return None
        if _DAY_RE.fullmatch(value):
            try:
                return date.fromisoformat(value)
            except ValueError:  # the form of a day, and no calendar has it
                pass
        self.refuse(
            self.line(CLOSED),
            f"`{CLOSED}` is `{_shown(value)}`, which is no day",
            "write it as year, month and day, such as 2026-12-24",
        )
        return None


def _first_line_not_text(content: bytes) -> int | None:
    """The number of the first line with a byte that is not UTF-8 text, None when there is none. A
    NUL counts: UTF-16 text without a byte order mark holds one beside each letter, and would pass
    as a file without a header."""
    try:
        content.decode("utf-8")
        at = content.find(b"\0")
    except UnicodeDecodeError as error:
        at = error.start
    if at < 0:
        return None
    before = content[:at].decode("utf-8", errors="replace")
    return len(spec_tables.split_lines(f"{before}?"))


def _title(lines: Sequence[SourceLine]) -> str | None:
    """The first heading with a text that is not inside a code block."""
    for line in lines:
        heading = None if line.fenced else spec_tables.HEADING_RE.fullmatch(line.text)
        if heading is not None and heading[2]:
            return str(heading[2])
    return None


def read_task(name: str, content: bytes) -> TeamTask | Unreadable | None:
    """The task in the file called `name` that holds `content`; None when it has no header."""
    header = _Header(name)
    body = content.removeprefix(spec_tables.BYTE_ORDER_MARK)
    if (line := _first_line_not_text(body)) is not None:
        header.refuse(
            line, "the file is not UTF-8 text", "save it with the encoding UTF-8"
        )
        return header.unreadable()
    lines = spec_tables.parse_document(Path(name), body.decode("utf-8")).lines
    rules = [at for at, line in enumerate(lines) if line.text.rstrip() == _RULE]
    if not rules or rules[0] != 0:
        return None
    end = rules[1] if len(rules) > 1 else None
    inside = lines[1:end]
    if not any(_KNOWN_FIELD_RE.fullmatch(line.text) for line in inside):
        return None
    named = _FILE_NAME_RE.fullmatch(name)
    if named is None:
        header.refuse(
            1,
            f"`{_shown(name)}` is no name of a task file",
            "rename it to <PREFIX>-<slug>.md, such as FEATURE-online-payment.md: capital letters, "
            "a hyphen, then lower-case letters, digits and hyphens",
        )
    if end is None:  # where the header ends is not known, so its fields are not judged
        header.refuse(
            1,
            f"the header starts here and has no closing `{_RULE}`",
            f"write `{_RULE}` on a line of its own below the last field",
        )
        return header.unreadable()
    header.read_lines(inside)
    status = header.status()
    header.check_needs(status)
    services = header.entries(SERVICES)
    owner = header.owner()
    slugs, words = header.waits()
    pull_requests = header.pull_requests()
    closed = header.closed()
    if header.problems or named is None or status is None:
        return header.unreadable()
    slug = str(named["slug"])
    return TeamTask(
        slug=slug,
        title=_title(lines[end + 1 :]) or slug,
        status=status,
        services=services,
        services_line=header.line(SERVICES),
        owner=owner,
        depends_on=slugs,
        waits=words,
        depends_on_line=header.line(DEPENDS_ON),
        pull_requests=pull_requests,
        closed=closed,
        notes=tuple(header.notes),
    )
