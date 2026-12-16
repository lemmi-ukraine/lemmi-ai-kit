"""A maintainers' tool: resolve one conflicted, append-at-top, dated log by keeping both sides.

`CHANGELOG.md`, `.ai/ai-changelog.md` and `.ai/improvement-hypotheses.md` each list entries
under `## YYYY-MM-DD` headings, newest first, and every branch adds its entries at the top,
so a merge or a restack conflicts there and the right answer is nearly always "keep both".
Run it on ONE conflicted file, from inside the clone, while the merge is open:

    uv run python -B tests/resolve_logs_by_date.py <file>

`-B` is not optional: this module imports `lemmi_ai_kit.programs`, which lives inside the
core payload, and an import without it writes `.pyc` files into the tree `publish-check`
measures. It lives in `tests/`, beside `check_staged.py` and `upstream_sync.py`, ships in no
pack, and uses the standard library and `find_program` only. It is a resolver a person runs,
not a git merge driver, and it touches no `.gitattributes`.

**It picks the rule by the shape of the conflict**, and refuses when the shape is neither.
Of the file's two sides, "ours" is the one the first marker line opens (`<<<<<<<`), and its
entries go first. In a merge of the layer below into this layer that is this layer; in a
rebase git names the branch being rebased onto "ours", so there it is the layer below. The
summary line names both marker labels.

* **Same date.** The hunk sits directly under a `## YYYY-MM-DD` heading and a blank line,
  and each side starts with a `### ` entry: both sides added entries under one date, and
  git kept the shared heading above the hunk. The result is ours, a blank line, then theirs.
  Its result is also proven against the three index stages: every non-blank line of the
  whole file is held as often as ours and theirs hold it, less the base, and a date heading
  once. That is what stops it keeping both versions of an entry one side changed in place.
* **By date.** Each side is a run of dated sections (it starts with a date heading, blank
  lines aside). The result lists every date once, newest first; under a date both sides hold,
  ours come first and then theirs, under one heading. This rule reads no index stage.

**It refuses, and leaves the file byte-identical, unless** the file is UTF-8 text with one
kind of line ending, holds exactly one conflict hunk, and the hunk has one of the two shapes;
each side's dates are unique and descend; the result holds every non-blank line of both
sides exactly as often as before, less one heading per shared date (`check_lines`); and the
whole file's date headings are unique and descend. A refusal prints
`REFUSE <code>: <path>: <why>` on stderr and exits 1; the codes are the values of `Reason`.
Exit 0 means resolved and written; 2 means the call was wrong or the file could not be read
or written.

**What it keeps and what it does not prove.** Blank lines are neither counted nor proven. The
same-date rule needs the index stages, so outside a merge, or with no git, it refuses
(`no-stages`); the by-date rule runs anywhere, and proves its result against the two sides
alone. It keeps both sides and removes nothing, so an entry both sides hold stays twice.
Pre-existing disorder elsewhere in the file (a date out of place outside the hunk) refuses
too, since the whole file's dates are checked. The stage proof counts a line that both sides
added identically, and that git then kept once outside the hunk, once for each side, so
such a file refuses (`stages-disagree`) and a person resolves it; date headings and blank
lines are exempt, which covers the heading both sides put above the hunk.

**Limits, stated because each was met or thought of.** Marker lines are the git default: seven
characters, `conflict-marker-size` not read, and a line that looks like one (`=======` under
an entry's title, a quoted `>>>>>>> `) at the start of a line anywhere in the file makes the
count of hunks wrong, so the tool refuses instead of guessing. A diff3 or zdiff3 conflict (it
has a `|||||||` base part) is refused: the base part is a third version the rules do not
read, and diff3 leaves in each side what the sides share, so the shapes above no longer hold;
make the conflict again in the default style. A file with CRLF line
endings is read and written back with CRLF; a file with both kinds is refused; a missing
final newline is kept. A heading with text after the date is not a date heading, and a
`## YYYY-MM-DD` line inside a code fence (a line starting with three backticks or tildes opens
and closes one) is not a heading either, so a quoted example never starts a section.
"""

import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from lemmi_ai_kit.programs import find_program

DATE_HEADING = re.compile(r"^## (\d{4}-\d{2}-\d{2})[ \t]*$")
ENTRY_PREFIX = "### "
BARE_LF = re.compile(r"(?<!\r)\n")
FENCES = ("```", "~~~")

START = "<<<<<<<"
BASE = "|||||||"
SEPARATOR = "======="
END = ">>>>>>>"

GIT_TIMEOUT_SECONDS = 60.0
SHOWN_LINES = 3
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
    DATE_TWICE = "date-twice"
    DATES_OUT_OF_ORDER = "dates-out-of-order"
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
    head: list[str]
    ours: list[str]
    theirs: list[str]
    tail: list[str]
    ours_label: str
    theirs_label: str


@dataclass(frozen=True)
class Stages:
    """The three versions of the file in the index, as lines."""

    base: list[str]
    ours: list[str]
    theirs: list[str]


@dataclass(frozen=True)
class Outcome:
    lines: list[str]
    summary: str


def is_marker(line: str, marker: str) -> bool:
    if marker == SEPARATOR:
        return line == SEPARATOR
    return line == marker or line.startswith(f"{marker} ")


def non_blank(lines: Iterable[str]) -> list[str]:
    return [line for line in lines if line.strip()]


def shown(lines: Iterable[str]) -> str:
    return "; ".join(repr(line[:SHOWN_WIDTH]) for line in list(lines)[:SHOWN_LINES])


def date_of(line: str) -> str | None:
    found = DATE_HEADING.match(line)
    return found.group(1) if found else None


def heading_dates(lines: Sequence[str]) -> list[tuple[int, str]]:
    """The index and date of every date heading that is not inside a code fence: a log
    entry may quote a heading in a fenced example, and that line starts no section."""
    found: list[tuple[int, str]] = []
    fenced = False
    for index, line in enumerate(lines):
        if line.lstrip().startswith(FENCES):
            fenced = not fenced
        elif not fenced:
            date = date_of(line)
            if date is not None:
                found.append((index, date))
    return found


def dates_in(lines: Sequence[str]) -> list[str]:
    return [date for _, date in heading_dates(lines)]


def trim_blank_tail(lines: Sequence[str]) -> list[str]:
    kept = list(lines)
    while kept and not kept[-1].strip():
        kept.pop()
    return kept


def find_hunk(lines: Sequence[str]) -> Hunk:
    """The one conflict hunk of the file, split into the lines before it, its two sides and
    the lines after it."""

    def at(marker: str) -> list[int]:
        return [index for index, line in enumerate(lines) if is_marker(line, marker)]

    starts, bases, separators, ends = at(START), at(BASE), at(SEPARATOR), at(END)
    if not (starts or bases or separators or ends):
        raise Refusal(Reason.NO_CONFLICT, "the file holds no conflict marker")
    if bases:
        raise Refusal(
            Reason.DIFF3_STYLE,
            "a diff3-style conflict has a base part; make the conflict again in the "
            "default style",
        )
    if not (
        len(starts) == len(separators) == len(ends) == 1
        and starts[0] < separators[0] < ends[0]
    ):
        raise Refusal(
            Reason.NOT_ONE_HUNK,
            f"expected one conflict hunk, found {len(starts)} start, "
            f"{len(separators)} separator and {len(ends)} end marker lines",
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


def under_a_date(head: Sequence[str]) -> bool:
    """Whether the lines before the hunk end with a date heading and a blank line."""
    return (
        len(head) >= 2
        and not head[-1].strip()
        and DATE_HEADING.match(head[-2]) is not None
    )


def starts_with_entry(block: Sequence[str]) -> bool:
    return bool(block) and block[0].startswith(ENTRY_PREFIX)


def starts_with_date(block: Sequence[str]) -> bool:
    """Whether the first line of the block that is not blank is a date heading."""
    for line in block:
        if line.strip():
            return DATE_HEADING.match(line) is not None
    return False


def require_descending(block: Sequence[str], side: str) -> None:
    dates = dates_in(block)
    if len(set(dates)) != len(dates) or dates != sorted(dates, reverse=True):
        raise Refusal(
            Reason.DATES_NOT_DESCENDING,
            f"the dates of {side} are not unique and newest first: {dates}",
        )


def sections(block: Sequence[str]) -> dict[str, list[str]]:
    """The dated sections of a block that starts with a date heading, each as its heading
    line and the lines up to the next heading."""
    found: dict[str, list[str]] = {}
    current: list[str] | None = None
    heading_at = dict(heading_dates(block))
    for index, line in enumerate(block):
        if index in heading_at:
            current = [line]
            found[heading_at[index]] = current
        elif current is not None:
            current.append(line)
    return found


def merge_by_date(hunk: Hunk) -> tuple[list[str], list[str]]:
    """Every date of both sides once, newest first, ours above theirs under a shared date.
    Returns the merged lines and the heading line of theirs dropped for each shared date."""
    mine, below = sections(hunk.ours), sections(hunk.theirs)
    merged: list[str] = []
    dropped: list[str] = []
    for date in sorted(mine.keys() | below.keys(), reverse=True):
        if date in mine and date in below:
            lower = below[date]
            section = trim_blank_tail(mine[date])
            if lower[1:2] != [""]:
                section.append("")
            section += lower[1:]
            dropped.append(lower[0])
        else:
            section = mine.get(date) or below[date]
        # A side's last blank line is often the one both sides share, which git leaves
        # below the hunk, so a section may end on text with another section next.
        if merged and merged[-1].strip():
            merged.append("")
        merged += section
    return merged, dropped


def check_lines(
    merged: Sequence[str],
    ours: Sequence[str],
    theirs: Sequence[str],
    dropped: Sequence[str],
) -> None:
    """The merged lines hold every non-blank line of both blocks as often as the blocks do,
    less the one heading line `dropped` names for each date both blocks hold."""
    want = Counter(non_blank(ours)) + Counter(non_blank(theirs))
    want.subtract(non_blank(dropped))
    got = Counter(non_blank(merged))
    if got != want:
        wrong = sorted(((got - want) + (want - got)).elements())
        raise Refusal(
            Reason.LINES_LOST,
            f"the merged lines are not both sides' lines, each as often as before: "
            f"{shown(wrong)}",
        )


def check_dates(result: Sequence[str]) -> None:
    dates = dates_in(result)
    repeated = sorted({date for date in dates if dates.count(date) > 1})
    if repeated:
        raise Refusal(
            Reason.DATE_TWICE, f"the date heading appears twice in the file: {repeated}"
        )
    if dates != sorted(dates, reverse=True):
        raise Refusal(
            Reason.DATES_OUT_OF_ORDER,
            f"the date headings of the file would not be newest first: {dates[:6]}",
        )


def check_stages(result: Sequence[str], stages: Stages) -> None:
    """Every non-blank line of the whole result is held as often as ours and theirs hold it
    in the index, less the base; a date heading is held once if either side holds it."""
    base, mine, below, got = (
        Counter(non_blank(lines))
        for lines in (stages.base, stages.ours, stages.theirs, result)
    )
    for line in sorted(set(base) | set(mine) | set(below) | set(got)):
        if DATE_HEADING.match(line):
            want = 1 if mine[line] or below[line] else 0
        else:
            want = mine[line] + below[line] - base[line]
        if got[line] != want:
            raise Refusal(
                Reason.STAGES_DISAGREE,
                f"a line is held {got[line]} times, the index stages say {want}: "
                f"{shown([line])}",
            )


def run_git(
    arguments: Sequence[str], folder: Path
) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            [find_program("git"), *arguments],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refusal(Reason.NO_STAGES, f"git could not run: {error}") from error


def read_stages(path: Path) -> Stages:
    """The base, ours and theirs versions of `path` from the index of the merge in progress.
    git runs in the file's own folder and names each stage `:N:./<name>`, which it reads
    relative to that folder, so a file in any folder of the clone, called by any path, works."""
    folder = path.parent
    listed = run_git(
        ["--literal-pathspecs", "ls-files", "--unmerged", "-z", "--", path.name], folder
    )
    if listed.returncode != 0:
        raise Refusal(Reason.NO_STAGES, "the file is not inside a git work tree")
    present = {
        int(record.partition(b"\t")[0].split()[-1])
        for record in listed.stdout.split(b"\0")
        if record
    }
    if not {2, 3} <= present:
        raise Refusal(
            Reason.NO_STAGES,
            "the index holds no ours and theirs versions of this file: no merge is "
            "open on it",
        )

    def stage(number: int) -> list[str]:
        if number not in present:
            return []
        done = run_git(["cat-file", "blob", f":{number}:./{path.name}"], folder)
        if done.returncode != 0:
            raise Refusal(Reason.NO_STAGES, f"index stage {number} could not be read")
        try:
            text = done.stdout.decode("utf-8")
        except UnicodeDecodeError as error:
            raise Refusal(
                Reason.NO_STAGES, f"index stage {number} is not UTF-8 text"
            ) from error
        return text.replace("\r\n", "\n").split("\n")

    return Stages(base=stage(1), ours=stage(2), theirs=stage(3))


def resolve(lines: Sequence[str], stages: Callable[[], Stages]) -> Outcome:
    hunk = find_hunk(lines)
    same_date = (
        under_a_date(hunk.head)
        and starts_with_entry(hunk.ours)
        and starts_with_entry(hunk.theirs)
    )
    by_date = starts_with_date(hunk.ours) and starts_with_date(hunk.theirs)
    if not (same_date or by_date):
        raise Refusal(
            Reason.NO_SHAPE,
            "the hunk is neither two sides of entries under one date heading nor two "
            "runs of dated sections",
        )
    require_descending(hunk.ours, "ours")
    require_descending(hunk.theirs, "theirs")
    dropped: list[str] = []
    if same_date:
        merged = [*trim_blank_tail(hunk.ours), "", *hunk.theirs]
        rule = "same date"
    else:
        merged, dropped = merge_by_date(hunk)
        rule = f"by date, {len(dropped)} shared date(s)"
    check_lines(merged, hunk.ours, hunk.theirs, dropped)
    result = [*hunk.head, *merged, *hunk.tail]
    check_dates(result)
    if same_date:
        check_stages(result, stages())
    return Outcome(
        result,
        f"{rule}: ours ({hunk.ours_label or 'no label'}) above theirs "
        f"({hunk.theirs_label or 'no label'}), every line of both sides kept, a shared "
        "date heading once",
    )


def decode(data: bytes) -> tuple[str, str]:
    """The text with `\\n` line ends, and the line ending to write it back with."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise Refusal(
            Reason.NOT_TEXT, f"the file is not UTF-8 text: {error}"
        ) from error
    if "\r\n" in text and BARE_LF.search(text):
        raise Refusal(
            Reason.MIXED_LINE_ENDINGS, "the file has both CRLF and LF line endings"
        )
    if "\r\n" in text:
        return text.replace("\r\n", "\n"), "\r\n"
    return text, "\n"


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
        outcome = resolve(text.split("\n"), lambda: read_stages(path))
    except Refusal as refusal:
        say(f"REFUSE {refusal.reason.value}: {path}: {refusal}", error=True)
        return 1
    resolved = "\n".join(outcome.lines).replace("\n", line_ending)
    try:
        path.write_bytes(resolved.encode("utf-8"))
    except OSError as error:
        say(f"cannot write {path}: {error}", error=True)
        return 2
    say(f"resolved {path}: {outcome.summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
