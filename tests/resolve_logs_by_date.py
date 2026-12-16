"""A maintainers' tool: resolve one conflict in a dated log by keeping both sides, or refuse.

`CHANGELOG.md`, `.ai/ai-changelog.md` and `.ai/improvement-hypotheses.md` hold `### ` entries
under `## YYYY-MM-DD` headings, newest first, and every branch adds its entries at the top, so
merges and restacks conflict there. Run it on ONE conflicted file while the merge or rebase is
open, then read the file and `git add` it:

    uv run python -B tests/resolve_logs_by_date.py <file>

`-B`, because importing `lemmi_ai_kit` otherwise writes `.pyc` files into the core payload that
`publish-check` measures. It ships in no pack, and it is not a git merge driver.

**The rule.** A date heading directly above the conflict belongs to both sides, so it is put on
both. Each side is then a run of dated sections, and the two runs become one, newest first; under
a date both sides hold, ours stand above theirs. "Ours" is git's: the branch you are on in a
merge, but the branch you rebase onto in a rebase, so there the layer below comes first.

**The proof.** Nothing is written unless the whole result agrees with the three versions in
git's index: each date of ours and theirs, less one that a side removed, has one heading, newest
first, and every other line that is not blank stands under its date and its entry's `### ` line
(two entries with one title count as one) as often as in ours plus theirs less the base. So an
entry that a side edited, renamed, deleted or dated anew inside the conflict is refused, and so
is a line that both sides added and git kept once. So is an entry that one side renamed while
the other changed a line of it, even outside the conflict. An entry that both sides added, with both copies inside the conflict, stays twice. Blank
lines are not counted.

**Exit status.** 0: resolved and written. 1: refused, the file is byte-identical, and stderr
says `REFUSE <code>: <path>: <why>`; the codes are the values of `Reason`. 2: a wrong call, or a
file that could not be read or written.

Conflict markers are git's default seven characters. CRLF is kept, and so is a missing last
newline, unless the conflict is the end of the file.
"""

import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from itertools import pairwise
from pathlib import Path

from lemmi_ai_kit.programs import find_program

DATE_HEADING = re.compile(r"## (\d{4}-\d{2}-\d{2})[ \t]*")
SECTION_HEADING = re.compile(r" {0,3}#{1,2}(?:[ \t]|$)")
ENTRY = "### "
# An opening code fence, also as the first thing in a list item. A backtick later in the line
# makes it inline code.
FENCE = re.compile(r"\s*(?:(?:[-*+]|\d+[.)])\s+)*(`{3,}(?=[^`]*$)|~{3,})")
BARE_LF = re.compile(r"(?<!\r)\n")

START, BASE, SEPARATOR, END = "<<<<<<<", "|||||||", "=======", ">>>>>>>"

GIT_TIMEOUT_SECONDS = 60.0
SHOWN_WIDTH = 80


class Reason(Enum):
    """Why the tool refused; each value is the code printed after `REFUSE`."""

    NO_CONFLICT = "no-conflict"
    NOT_ONE_HUNK = "not-one-hunk"
    DIFF3_STYLE = "diff3-style"
    NOT_TEXT = "not-text"
    MIXED_LINE_ENDINGS = "mixed-line-endings"
    NO_SHAPE = "no-shape"
    DATES_NOT_DESCENDING = "dates-not-descending"
    LINES_LOST = "lines-lost"
    NO_STAGES = "no-stages"
    STAGES_DISAGREE = "stages-disagree"


class Refusal(Exception):
    """The file is left as it was."""

    def __init__(self, reason: Reason, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class Hunk:
    """The conflict, with the lines above it (`head`) and below it (`tail`)."""

    head: list[str]
    ours: list[str]
    theirs: list[str]
    tail: list[str]
    ours_label: str
    theirs_label: str


def non_blank(lines: Iterable[str]) -> list[str]:
    return [line for line in lines if line.strip()]


def first_text(lines: Iterable[str]) -> str:
    return next(iter(non_blank(lines)), "")


def find_hunk(lines: Sequence[str]) -> Hunk:
    def at(marker: str) -> list[int]:
        return [
            index
            for index, line in enumerate(lines)
            if line == marker or (marker != SEPARATOR and line.startswith(f"{marker} "))
        ]

    starts, bases, separators, ends = at(START), at(BASE), at(SEPARATOR), at(END)
    if not (starts or bases or separators or ends):
        raise Refusal(Reason.NO_CONFLICT, "the file holds no conflict marker")
    if bases:
        raise Refusal(
            Reason.DIFF3_STYLE,
            "the conflict has a base part; make it again with `git checkout "
            "--conflict=merge -- <file>`",
        )
    if not (
        len(starts) == len(separators) == len(ends) == 1
        and starts[0] < separators[0] < ends[0]
    ):
        raise Refusal(
            Reason.NOT_ONE_HUNK,
            f"expected one conflict, found {len(starts)} start, {len(separators)} "
            f"separator and {len(ends)} end marker lines",
        )
    start, separator, end = starts[0], separators[0], ends[0]
    return Hunk(
        head=list(lines[:start]),
        ours=list(lines[start + 1 : separator]),
        theirs=list(lines[separator + 1 : end]),
        tail=list(lines[end + 1 :]),
        ours_label=lines[start][len(START) :].strip(),
        theirs_label=lines[end][len(END) :].strip(),
    )


def unfenced(lines: Sequence[str]) -> list[tuple[int, str]]:
    """The lines outside code fences, each with its index."""
    found: list[tuple[int, str]] = []
    fence = ""
    for index, line in enumerate(lines):
        text = line.strip()
        if fence:
            # Only a run of the opening character, at least as long and alone, closes it.
            if text.startswith(fence) and not text.strip(fence[0]):
                fence = ""
        elif opening := FENCE.match(line):
            fence = opening.group(1)
        else:
            found.append((index, line))
    if fence:
        raise Refusal(
            Reason.NO_SHAPE, "the conflict cuts a code fence, or a code fence is open"
        )
    return found


def date_headings(lines: Sequence[str]) -> dict[int, str]:
    """The date of each date heading, by the index of its line."""
    return {
        index: found.group(1)
        for index, line in unfenced(lines)
        if (found := DATE_HEADING.fullmatch(line))
    }


def sections(lines: Sequence[str]) -> dict[str, list[str]]:
    """The lines of each date, its heading line first; under "", those above the first date."""
    headings = date_headings(lines)
    date = ""
    found: dict[str, list[str]] = {date: []}
    for index, line in enumerate(lines):
        date = headings.get(index, date)
        found.setdefault(date, []).append(line)
    return found


def share_heading_above(hunk: Hunk) -> Hunk:
    """The hunk with the date heading that is the last text above it moved into both sides."""
    start = max(date_headings(hunk.head), default=len(hunk.head))
    above = hunk.head[start:]
    if not above or non_blank(above[1:]):
        return hunk
    return replace(
        hunk,
        head=hunk.head[:start],
        ours=[*above, *hunk.ours],
        theirs=[*above, *hunk.theirs],
    )


def check_dates(lines: Sequence[str], what: str) -> None:
    for above, below in pairwise(date_headings(lines).values()):
        if above <= below:
            raise Refusal(
                Reason.DATES_NOT_DESCENDING,
                f"each date once, newest first, but in {what} {below} follows {above}",
            )


def check_side(side: Sequence[str], name: str) -> None:
    """The side is a run of dated sections, with no other heading of level 1 or 2 in it."""
    if not DATE_HEADING.fullmatch(first_text(side)):
        raise Refusal(Reason.NO_SHAPE, f"{name} are empty or do not start at a date")
    for _, line in unfenced(side):
        if SECTION_HEADING.match(line) and not DATE_HEADING.fullmatch(line):
            raise Refusal(
                Reason.NO_SHAPE, f"{name} hold a heading that is no date: {line!r}"
            )
    check_dates(side, name)


def merge_by_date(hunk: Hunk) -> tuple[list[str], list[str]]:
    """Both sides as one run of dated sections, and the heading line of theirs left out for
    each date both sides hold."""
    ours, theirs = sections(hunk.ours), sections(hunk.theirs)
    merged: list[str] = []
    dropped: list[str] = []
    for date in sorted((ours.keys() | theirs.keys()) - {""}, reverse=True):
        parts = [side[date] for side in (ours, theirs) if date in side]
        if len(parts) == 2:
            for part in parts:
                if not first_text(part[1:]).startswith(ENTRY):
                    raise Refusal(
                        Reason.NO_SHAPE,
                        f"both sides hold {date}, and in one it is empty or starts with other "
                        "text than an entry",
                    )
            upper, (heading, *lower) = parts
            while not upper[-1].strip():
                upper.pop()
            parts = [upper, lower]
            dropped.append(heading)
        for part in parts:
            above = merged or hunk.head
            if above and above[-1].strip() and part[0].strip():
                merged.append("")
            merged += part
    return merged, dropped


def check_lines(
    merged: Sequence[str],
    ours: Sequence[str],
    theirs: Sequence[str],
    dropped: Sequence[str],
) -> None:
    """The merged lines hold every line of both sides that is not blank as often as the sides
    do, less the heading lines in `dropped`."""
    want = Counter(non_blank([*ours, *theirs]))
    want.subtract(non_blank(dropped))
    got = Counter(non_blank(merged))
    for line in {*got, *want}:
        if got[line] != want[line]:
            raise Refusal(
                Reason.LINES_LOST,
                f"{got[line]} and not {want[line]} of {line[:SHOWN_WIDTH]!r}",
            )


def check_stages(result: Sequence[str], stages: Sequence[Sequence[str]]) -> None:
    """The proof of the module docstring, less the order of the dates. `stages` are the base,
    ours and theirs."""
    base, ours, theirs, got = (sections(lines) for lines in (*stages, result))
    removed = base.keys() - (ours.keys() & theirs.keys())
    wrong = got.keys() ^ ((ours.keys() | theirs.keys()) - removed)
    if wrong:
        raise Refusal(
            Reason.STAGES_DISAGREE,
            "the result would not hold the dates the two sides leave, each once; look at "
            f"{sorted(wrong)}",
        )

    def placed(parts: dict[str, list[str]]) -> Counter[tuple[str, str, str]]:
        # By entry too: a line can be lost from one entry and stay in another of its date.
        found: Counter[tuple[str, str, str]] = Counter()
        for date, part in parts.items():
            entry = ""
            for line in non_blank(part[1:] if date else part):
                entry = line if line.startswith(ENTRY) else entry
                found[date, entry, line] += 1
        return found

    in_base, in_ours, in_theirs, held = map(placed, (base, ours, theirs, got))
    for key in sorted({*in_base, *in_ours, *in_theirs, *held}):
        if held[key] != in_ours[key] + in_theirs[key] - in_base[key]:
            raise Refusal(
                Reason.STAGES_DISAGREE,
                f"under {key[0] or 'no date'}, entry {key[1][:SHOWN_WIDTH]!r}, the result "
                f"would hold {held[key]}, where "
                f"ours hold {in_ours[key]}, theirs {in_theirs[key]} and the base "
                f"{in_base[key]}, of {key[2][:SHOWN_WIDTH]!r}",
            )


def read_stages(path: Path) -> list[list[str]]:
    """The base, ours and theirs of `path` in the index, as lines; a log that is new on both
    sides has an empty base. git runs in the file's folder."""

    def git(*arguments: str) -> bytes:
        try:
            return subprocess.run(
                [find_program("git"), "--literal-pathspecs", *arguments],
                cwd=path.parent,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=True,
                timeout=GIT_TIMEOUT_SECONDS,
            ).stdout
        except (OSError, subprocess.SubprocessError) as error:
            raise Refusal(
                Reason.NO_STAGES, f"git could not read the index stages: {error}"
            ) from error

    found: dict[bytes, list[str]] = {}
    listed = git("ls-files", "--unmerged", "-z", "--", path.name)
    for record in listed.split(b"\0")[:-1]:
        _mode, blob, stage = record.partition(b"\t")[0].split()
        # What is not UTF-8 becomes U+FFFD, which matches no line of the file.
        text = git("cat-file", "blob", blob.decode()).decode(errors="replace")
        found[stage] = text.replace("\r\n", "\n").split("\n")
    if not {b"2", b"3"} <= found.keys():
        raise Refusal(
            Reason.NO_STAGES, "no merge is open on this file: the index lacks a side"
        )
    return [found.get(b"1", []), found[b"2"], found[b"3"]]


def resolve(lines: Sequence[str], path: Path) -> tuple[list[str], str]:
    """The resolved lines, and what the summary says of them."""
    hunk = share_heading_above(find_hunk(lines))
    check_side(hunk.ours, "ours")
    check_side(hunk.theirs, "theirs")
    merged, dropped = merge_by_date(hunk)
    check_lines(merged, hunk.ours, hunk.theirs, dropped)
    result = [*hunk.head, *merged, *hunk.tail]
    check_dates(result, "the file")
    check_stages(result, read_stages(path))
    return result, (
        f"merged by date, ours ({hunk.ours_label}) above theirs ({hunk.theirs_label}), "
        f"{len(dropped)} shared date(s)"
    )


def decode(data: bytes) -> tuple[str, str]:
    """The text with `\\n` line ends, and the line ending to write it back with."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise Refusal(
            Reason.NOT_TEXT, f"the file is not UTF-8 text: {error}"
        ) from error
    if "\r\n" not in text:
        return text, "\n"
    if BARE_LF.search(text):
        raise Refusal(
            Reason.MIXED_LINE_ENDINGS, "the file has both CRLF and LF line endings"
        )
    return text.replace("\r\n", "\n"), "\r\n"


def say(message: str, *, error: bool = False) -> None:
    """One line as UTF-8 whatever code page the console uses, so that a character it cannot
    show never turns a finished run into a failed one."""
    stream = sys.stderr if error else sys.stdout
    stream.buffer.write(f"{message}\n".encode("utf-8", errors="replace"))
    stream.buffer.flush()


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 1:
        say("usage: resolve_logs_by_date.py <conflicted log file>", error=True)
        return 2
    path = Path(arguments[0])
    try:
        data = path.read_bytes()
    except OSError as error:
        say(f"cannot read {path}: {error}", error=True)
        return 2
    try:
        text, line_ending = decode(data)
        result, summary = resolve(text.split("\n"), path)
    except Refusal as refusal:
        say(f"REFUSE {refusal.reason.value}: {path}: {refusal}", error=True)
        return 1
    try:
        path.write_bytes(line_ending.join(result).encode("utf-8"))
    except OSError as error:
        say(
            f"cannot write {path}: {error}. It may be empty or cut now; "
            f"`git checkout -m -- {path}` brings the conflict back",
            error=True,
        )
        return 2
    say(f"resolved {path}: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
