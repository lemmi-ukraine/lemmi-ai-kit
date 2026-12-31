"""The clones block: the fourth kit-marked block of the map file, below the provenance block, which
only `service-index` writes. Per service it records what a member needs before the clone and what
the team agreed to leave out of the map's reading:

    service <name>                              starts the records of a service
    longest-path <characters>                   the length of the longest path that the service's
                                                shared branch holds, at most once
    left-out <path> <YYYY-MM-DD> <who>: <why>   a folder that could not be listed and that a run
                                                need not list, who accepted that, and when

It stands beside the provenance block and not in it, because a kit from before it stops at a record
it does not know there, while it keeps a block it does not know as it stands. A path is relative to
the service's folder and escaped as the provenance block's are (`provenance.escape`). The block is
written only when it holds a record.

A left-out folder hides nothing that can be read: a run still tries to list it, and only a folder
that cannot be listed goes unreported. So a member whose machine does list it reads it as any other,
and a folder below it that cannot be listed is reported: a record speaks for its own path alone.

`room` is the sum that a joining member needs: how long the folder's own path may be, for the longest
file of a service to stay within what Windows takes.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from lemmi_ai_kit import provenance, workspace
from lemmi_ai_kit.spec_tables import CouldNotMeasure

BEGIN = (
    f"<!-- lemmi-ai-kit:begin {workspace.CLONES} (service-index writes this block. To have a "
    "folder that was left out reported again, delete its left-out line, nothing else) -->"
)
END = f"<!-- lemmi-ai-kit:end {workspace.CLONES} -->"

# A path on Windows ends at this many characters for a program that does not ask for more.
LONGEST_ON_WINDOWS = 259

_SERVICE, _LONGEST, _LEFT_OUT = "service", "longest-path", "left-out"
_SERVICE_RE = re.compile(rf"{_SERVICE} (?P<name>[!-~](?:[ -~]*[!-~])?)")
_LONGEST_RE = re.compile(rf"{_LONGEST} (?P<length>[1-9][0-9]{{0,5}})")
_LEFT_OUT_RE = re.compile(
    rf"{_LEFT_OUT} (?P<path>[A-Za-z0-9._/%-]+) (?P<day>[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}) "
    r"(?P<who>[^:]+): (?P<why>.+)"
)
# What a person's name or a reason may hold: one line of ASCII that ends no comment and starts no
# table, since the block stands in a Markdown file.
_WORDS_RE = re.compile(r"[!-;=?-_a-{}~](?:[ -;=?-_a-{}~]*[!-;=?-_a-{}~])?")
NOT_WORDS = "it must be one line of ASCII text without `<`, `>`, `|` or a backtick"
NO_RECORD = "no record of this block, or one before the first service or twice"


@dataclass(frozen=True)
class LeftOut:
    path: str  # escaped
    day: str
    who: str
    why: str


@dataclass(frozen=True)
class Clone:
    """What the block holds of one service; `longest` is None when no write measured it."""

    longest: int | None = None
    left_out: tuple[LeftOut, ...] = ()


def words_refusal(text: str) -> str | None:
    """Why `text` cannot stand in a `left-out` record as a name or a reason; None when it can."""
    return None if _WORDS_RE.fullmatch(text) else NOT_WORDS


def characters(path: str) -> int:
    """The length of `path` as Windows counts it: a sign outside the first 65,536 counts twice."""
    return len(path.encode("utf-16-le", "surrogatepass")) // 2


def compose(clones: Mapping[str, Clone]) -> list[str]:
    """The block's lines, by service name, `[]` when no service has a record."""
    lines: list[str] = []
    for name in sorted(clones):
        clone = clones[name]
        records = [] if clone.longest is None else [f"{_LONGEST} {clone.longest}"]
        records += [
            f"{_LEFT_OUT} {item.path} {item.day} {item.who}: {item.why}"
            for item in sorted(clone.left_out, key=lambda item: item.path)
        ]
        if records:
            lines += [*([""] if lines else []), f"{_SERVICE} {name}", *records]
    return [BEGIN, *lines, END] if lines else []


def read(workspace_folder: Path, path: Path) -> dict[str, Clone]:
    """The block's records in the map file at `path`, by service; none without a block. Could not
    measure at the first line that is no record, and at a second block."""
    blocks = workspace.marked_blocks(workspace_folder, path, workspace.CLONES)
    if len(blocks) > 1:
        raise CouldNotMeasure(
            path, blocks[1].begin_line, f"a second {workspace.CLONES} block"
        )
    clones: dict[str, Clone] = {}
    name = None
    for line in blocks[0].body if blocks else ():
        if not line.text.strip():
            continue
        service = _SERVICE_RE.fullmatch(line.text)
        if service is not None and service["name"] not in clones:
            name = service["name"]
            clones[name] = Clone()
            continue
        after = None if name is None else _with(clones[name], line.text)
        if name is None or after is None:
            raise CouldNotMeasure(path, line.number, NO_RECORD)
        clones[name] = after
    return clones


def _with(clone: Clone, text: str) -> Clone | None:
    longest = _LONGEST_RE.fullmatch(text)
    if longest is not None and clone.longest is None:
        return replace(clone, longest=int(longest["length"]))
    found = _LEFT_OUT_RE.fullmatch(text)
    if found is None or found["path"] in (item.path for item in clone.left_out):
        return None
    if words_refusal(found["who"]) or words_refusal(found["why"]):
        return None
    try:
        date.fromisoformat(found["day"])
    except ValueError:
        return None
    item = LeftOut(found["path"], found["day"], found["who"], found["why"])
    return replace(clone, left_out=(*clone.left_out, item))


def without_unread(
    entry: provenance.Entry, left_out: Collection[str]
) -> provenance.Entry:
    """`entry` less each `unread` record of a folder of `left_out`, so that a folder which an earlier
    write could not list, and which is left out since, makes no clone differ from that write."""
    kept = tuple(path for path in entry.unread if path not in left_out)
    return replace(entry, unread=kept)


def room(
    folder: Path, services: Iterable[str], clones: Mapping[str, Clone]
) -> list[str]:
    """The lines on the room that `folder` leaves on Windows for the clones of `services` in it, for
    the one that needs the most, and on those whose longest path the map does not hold."""
    names = list(services)
    lines: list[str] = []
    needs = {
        # The folder, a separator, the service, a separator, its longest path.
        name: len(name) + longest + 2
        for name in names
        if (longest := clones.get(name, Clone()).longest) is not None
    }
    if needs:
        name = max(needs, key=lambda name: needs[name])
        left = LONGEST_ON_WINDOWS - needs[name]
        used = characters(str(folder))
        line = (
            f"room: the path of this folder may have {max(left, 0)} characters on Windows, for the "
            f"longest file of {name}, and has {used}"
        )
        if used > left:
            line += (
                f": {used - left} too many. git writes such a file all the same, but an editor "
                "or a build tool can stop at it: choose a shorter folder before you clone"
            )
        lines.append(line)
    unknown: Sequence[str] = [name for name in names if name not in needs]
    if unknown:
        lines.append(
            f"room: not known for {', '.join(unknown)}: the team map holds no length of a longest "
            "path; the team lead's next write of the map records it"
        )
    return lines
