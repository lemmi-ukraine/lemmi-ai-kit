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
   optional field is seen. Only below one of the six fields with nothing after its colon, whatever
   empty lines stand between, can a name with a colon be the value of that field. It is refused
   then: when it stands deeper than the field, or when a text follows its own colon with no space, as
   in `git.example.test:8443/team/api/pull/3`.
3. **A file that was meant as a task is never passed over.** A block with at least one of the six
   names, in small or capital letters, outside a code block, is a header, and then a missing closing
   line or a file name of another kind makes the file not readable, as does a byte that is not UTF-8
   text or a NUL. Every other file is without a header.
   One of the six names with a capital letter, as a phone types `Status`, is still not read, and the
   file is not readable: its author sees the field filled in, so the line and the spelling are named.
   Not seen: a `---` block below the first line, also when only an empty line stands above it. For a
   file without a header `header_below` says where one stands, so that the file can be named.

What needs another file is not checked here: whether the team map has a service, whether a task has
the slug that another waits for, and tasks that wait for each other.

A `Finding` shows the refused value, with `?` for each character that does not print. It is still text
from a file: whoever puts it on a page shows it as code, like a title or a wait. No message shows a
value, or a part of one, when the value holds `://` together with `@`, `?`, `#` or `;`: an address of
that shape may carry a password or a token. In `pull-requests` one of those four signs is enough. A
secret of any other shape is not known here, and is shown like any refused value.

The names in `services` are given as they were typed, because only the team map says which are right,
so one of them may be such an address. Whoever names one in a message takes its text from
`shown_value`, the one rule for every message.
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
_KNOWN_FIELD_RE = re.compile(
    rf"(?P<indent>\s*)(?P<name>{'|'.join(FIELDS)})\s*:(?P<value>.*)"
)
# One of the six names, whichever of its letters are capitals.
_NAME_IN_ANY_CASE_RE = re.compile(rf"\s*(?P<name>(?ai:{'|'.join(FIELDS)}))\s*:.*")
# Another name and a colon. Before `//` it is the start of an address that belongs to a line above.
_UNKNOWN_FIELD_RE = re.compile(
    r"(?P<indent>\s*)(?P<name>[^\W\d_][\w .-]*):(?!//)(?P<joined>\S?).*"
)
_EMPTY_LIST_RE = re.compile(r"\[\s*\]")
_QUOTED_RE = re.compile(r'"(?P<text>[^"]*)"')
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")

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
_MAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# Beside one of these an address may carry a password or a token.
_SECRET_SIGN_RE = re.compile(r"[@?#;]")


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

    slug: str | None  # None when the file's name is not that of a task file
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


def slug_of(file: str) -> str | None:
    """The slug in the name of a task file, None for any other name."""
    named = _FILE_NAME_RE.fullmatch(file)
    return None if named is None else str(named["slug"])


def _shown(value: str) -> str:
    """`value` as a message quotes it, with `?` for each character that does not print."""
    return "".join(char if char.isprintable() else "?" for char in value)


def shown_value(value: str, part: str) -> str:
    """`part` of a field's whole `value`, as a message names it: between backticks, or not at all when
    the value may hold a password. The whole value decides, because a comma inside a password cuts it
    into two entries; for a name in `services` that is all the names of the task, joined. So the part
    that is not shown may be another entry than the address, and the text says only that."""
    if "://" in value and _SECRET_SIGN_RE.search(value):
        return "a value (not shown, because the field holds an address that may hold a password)"
    return f"`{_shown(part)}`"


@dataclass(frozen=True)
class _Field:
    line: int
    value: str | None  # None: refused already, so nothing more is said about it


class _Header:
    """The fields of one header, and what is wrong with them so far."""

    def __init__(self, file: str) -> None:
        self.file = file
        self.slug = slug_of(file)
        self.fields: dict[str, _Field] = {}
        self.with_capitals: set[str] = (
            set()
        )  # the fields refused for a capital in their name
        self.problems: list[Finding] = []
        self.notes: list[Finding] = []

    def refuse(self, line: int, what: str, fix: str) -> None:
        self.problems.append(Finding(self.file, line, f"{what}; to fix, {fix}"))

    def refuse_missing(self, name: str, line: int, what: str, fix: str) -> None:
        """Refuses the header for the field `name`, which is not there or empty, unless a line that has
        the name with a capital letter is refused already: with the spelling of that one it is there."""
        if name in self.fields or name not in self.with_capitals:
            self.refuse(line, what, fix)

    def unreadable(self) -> Unreadable:
        problems = sorted(self.problems, key=lambda problem: problem.line)
        return Unreadable(self.slug, tuple(problems), tuple(self.notes))

    def line(self, name: str) -> int:
        """The line of a field, the header's first when the field is not there."""
        found = self.fields.get(name)
        return 1 if found is None else found.line

    def value(self, name: str) -> str:
        """The value of a field; empty when it is not there or refused already."""
        found = self.fields.get(name)
        return "" if found is None or found.value is None else found.value

    def shown(self, name: str, part: str) -> str:
        """`part` of the value of a field, as `shown_value` names it."""
        return shown_value(self.value(name), part)

    def read_lines(self, lines: Sequence[SourceLine]) -> None:
        """Keeps each field, and refuses each line that is none. Lines that are none and follow one
        another are named once: they are one long value, or the text below a header whose closing
        line is missing. The field above them may lack a part of its value, so it is not judged."""
        above: str | None = None
        # How deep the field above stands when nothing follows its colon. A name that stands deeper
        # (`services:`, then `  api: yes`), or that a text follows with no space after the colon (a
        # host with its port), is then its value on the next line, and no field.
        waiting: int | None = None
        stray = False
        for line in lines:
            known = _KNOWN_FIELD_RE.fullmatch(line.text)
            typed = None if known else _NAME_IN_ANY_CASE_RE.fullmatch(line.text)
            unknown = None if known or typed else _UNKNOWN_FIELD_RE.fullmatch(line.text)
            as_a_field = ""
            if unknown is not None and waiting is not None:
                deeper = len(unknown["indent"]) > waiting
                if unknown["joined"] and not deeper:
                    as_a_field = "or put a space after the colon, when it is a field, "
                if unknown["joined"] or deeper:
                    unknown = None
            if known is not None:
                above = str(known["name"])
                stray = False
                value = str(known["value"]).strip()
                waiting = None if value else len(known["indent"])
                self._keep(line.number, above, value)
            elif typed is not None:
                above = waiting = None
                stray = False
                self._refuse_capital(line.number, str(typed["name"]))
            elif unknown is not None:
                above = waiting = None
                stray = False
                self._note_unknown(line.number, str(unknown["name"]).strip())
            elif line.text.strip() and not stray:
                stray = True
                self.refuse(
                    line.number,
                    "this line is no `field: value`",
                    f"write a value whole on the line of its field, {as_a_field}or, when the "
                    f"header ends above this line, write `{_RULE}` there",
                )
                self._give_up(above)
            if _CONTROL_RE.search(line.text):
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

    def _refuse_capital(self, line: int, name: str) -> None:
        self.with_capitals.add(name.lower())
        what = f"`{name}` has a capital letter, so it is not read"
        fix = f"write `{name.lower()}`, or take the line out if the field is there already"
        self.refuse(line, what, fix)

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
        line = self.line(STATUS)
        fix = f"write `{STATUS}: ` with one of {', '.join(STATUSES)}"
        if value:
            what = f"`{STATUS}` is {self.shown(STATUS, value)}, which is no status"
            self.refuse(line, what, fix)
        else:
            self.refuse_missing(STATUS, line, f"there is no `{STATUS}`", fix)
        return None

    def check_needs(self, status: Status | None) -> None:
        """Refuses a header without `services`, a field that `status` needs and that is empty, and a
        day in `closed` while the task is open. With no status only the first is known."""
        if SERVICES not in self.fields:
            self.refuse_missing(
                SERVICES,
                1,
                f"there is no `{SERVICES}`",
                f"write `{SERVICES}: []`, with the names of its services between the brackets",
            )
        if status is None:
            return
        for name in _NEEDS.get(status, ()):
            found = self.fields.get(name)
            if found is None or found.value == "":
                self.refuse_missing(
                    name,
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
                    f"`{DEPENDS_ON}` holds {self.shown(DEPENDS_ON, entry)}, which is neither the "
                    "slug of a task nor a text in double quotes",
                    "write a slug of the letters a to z, the digits 0 to 9 and hyphens, a letter or "
                    "a digit first, such as refund-table, or a wait in words between double quotes, "
                    'such as "the client\'s answer"',
                )
        return tuple(slugs), tuple(words)

    def pull_requests(self) -> tuple[PullRequest, ...]:
        """The pull requests in order. An address that may carry a password or a token is refused
        before the list is cut at its commas, and nothing of the field is shown."""
        example = "such as https://github.com/example/api/pull/12"
        if _SECRET_SIGN_RE.search(self.value(PULL_REQUESTS)):
            self.refuse(
                self.line(PULL_REQUESTS),
                f"`{PULL_REQUESTS}` holds an address with a `@`, a `?`, a `#` or a `;`",
                f"write the plain address, {example}, with no user before the host and nothing "
                "after the number",
            )
            return ()
        found: list[PullRequest] = []
        for address in self.entries(PULL_REQUESTS):
            if _ADDRESS_RE.fullmatch(address) is None:
                self.refuse(
                    self.line(PULL_REQUESTS),
                    f"`{PULL_REQUESTS}` holds {self.shown(PULL_REQUESTS, address)}, which is no "
                    "address of a pull request",
                    "write https://, the host, a colon and one to five digits when it has a port, "
                    f"the path and the number at its end, {example}; the host holds only the letters "
                    "a to z and A to Z, the digits 0 to 9, `.` and `-`, a letter or a digit first "
                    "and last; the path holds only those letters and digits, `.`, `_`, `-`, one `/` "
                    "between two parts, and `%` with two hex digits for any other character",
                )
            found.append(PullRequest(address, may_go_to_gh(address)))
        return tuple(found)

    def owner(self) -> str | None:
        owner = self.value(OWNER)
        if owner and not is_login(owner):
            mail = _MAIL_RE.fullmatch(owner) is not None
            self.refuse(
                self.line(OWNER),
                f"`{OWNER}` is {self.shown(OWNER, owner)}, which is "
                + ("an e-mail address" if mail else "no login"),
                "write only the part before the `@`, when that is the login on the git host"
                if mail
                else "write one login on the git host: the letters a to z and A to Z, the digits 0 "
                "to 9, `-`, `_` and `.`, a letter or a digit first",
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
            f"`{CLOSED}` is {self.shown(CLOSED, value)}, which is no day",
            "write it as year, month and day in the digits 0 to 9, such as 2026-12-24",
        )
        return None


def not_text(content: bytes) -> tuple[int, str, str] | None:
    """The first line with a byte that is not UTF-8 or with a NUL, what is wrong and how to fix it;
    None when there is none. UTF-16 text without a byte order mark holds a NUL beside each plain
    letter: its bytes are UTF-8, and it would pass as a file without a header."""
    nul = content.find(b"\0")
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as error:
        at = error.start if nul < 0 else min(nul, error.start)
        what = "the file is not UTF-8 text"
        fix = "save it with the encoding UTF-8"
    else:
        if nul < 0:
            return None
        at = nul
        what = "the line holds a NUL character, which no text needs"
        fix = "take it out, or, when the file is in another encoding, save it as UTF-8"
    before = content[:at].decode("utf-8", errors="replace")
    return len(spec_tables.split_lines(f"{before}?")), what, fix


def _title(lines: Sequence[SourceLine]) -> str | None:
    """The first heading with a text that is not inside a code block."""
    for line in lines:
        heading = None if line.fenced else spec_tables.HEADING_RE.fullmatch(line.text)
        if heading is not None and heading[2]:
            return str(heading[2])
    return None


def header_below(content: bytes) -> int | None:
    """The line where a header starts that is not at the top of the file, for `content` that `read_task`
    finds without a header; None when there is none. It is a block between two `---` lines, outside a
    code block, that begins with a name and a colon and holds one of the six names. So a line across the
    page above a text is none, and neither is a block of other names."""
    body = content.removeprefix(spec_tables.BYTE_ORDER_MARK).decode("utf-8")
    lines = [
        line
        for line in spec_tables.parse_document(Path(), body).lines
        if not line.fenced
    ]
    rules = [at for at, line in enumerate(lines) if line.text.rstrip() == _RULE]
    opened = 0
    while opened + 1 < len(rules):
        start, end = rules[opened], rules[opened + 1]
        inside = [line.text for line in lines[start + 1 : end] if line.text.strip()]
        if not inside or _UNKNOWN_FIELD_RE.fullmatch(inside[0]) is None:
            opened += 1
        elif any(map(_NAME_IN_ANY_CASE_RE.fullmatch, inside)):
            return lines[start].number
        else:  # its last line opens no other block
            opened += 2
    return None


def read_task(name: str, content: bytes) -> TeamTask | Unreadable | None:
    """The task in the file called `name` that holds `content`; None when it has no header."""
    header = _Header(name)
    body = content.removeprefix(spec_tables.BYTE_ORDER_MARK)
    if (fault := not_text(body)) is not None:
        header.refuse(*fault)
        return header.unreadable()
    lines = spec_tables.parse_document(Path(name), body.decode("utf-8")).lines
    rules = [at for at, line in enumerate(lines) if line.text.rstrip() == _RULE]
    if not rules or rules[0] != 0:
        return None
    end = rules[1] if len(rules) > 1 else None
    inside = lines[1:end]
    if not any(
        _NAME_IN_ANY_CASE_RE.fullmatch(line.text) for line in inside if not line.fenced
    ):
        return None
    if header.slug is None:
        header.refuse(
            1,
            f"`{_shown(name)}` is no name of a task file",
            "rename it to <PREFIX>-<slug>.md, such as FEATURE-online-payment.md: the capital "
            "letters A to Z, a hyphen, then a slug of the letters a to z, the digits 0 to 9 and "
            "hyphens, a letter or a digit first",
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
    if header.problems or header.slug is None or status is None:
        return header.unreadable()
    return TeamTask(
        slug=header.slug,
        title=_title(lines[end + 1 :]) or header.slug,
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
