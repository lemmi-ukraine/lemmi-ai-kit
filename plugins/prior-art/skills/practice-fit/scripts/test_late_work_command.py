"""Run the line prior-art-review prints to list the work added after its claim check, as printed.

The claim check reads the area files. After it, the plan's writer may add a `covers:` clause to a
catalogue row, or change one there, for a plan cell, and a phase 7 fix may add a whole row; neither
reaches the claims list. prior-art-review's run-protocol.md ("Work added after the claim check")
prints one line that compares the catalogue with the area files and lists both kinds, so the
coordinator can settle each. The line reads this skill's catalogue format, so its test lives here.

The line is taken from the reference as printed (the fenced block whose first line is its
`# work added after the claim check` comment), only `<run>` is filled with a planted run folder
under pytest's temporary folder, and it is fired at synthetic area files and catalogues. The shell
cases need a POSIX shell and awk; they are skipped on Windows, as practice-inventory's tests of its
printed commands are. The check that the fence is one command holding both inputs runs everywhere,
so a run on Windows still passes a test.

Run from the kit's repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_late_work_command.py"
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

_SKILL = Path(__file__).resolve().parent.parent
# The workflow's run protocol, in this pack: its phase 6 prints the line.
_RUN_PROTOCOL = _SKILL.parent / "prior-art-review" / "references" / "run-protocol.md"
_NAME = "work added after the claim check"
_POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="the printed line needs a POSIX shell and awk"
)
_FENCE = re.compile(r"^```sh\n(.*?)^```", re.MULTILINE | re.DOTALL)
_NUMBER = re.compile(r"\d+")

_HEADER = (
    "| Id | Area | Kind | Carrier | Practice | Source evidence | Grade | Kit status "
    "| Kit evidence | Action | Reason | Reopen trigger | Lands in |\n"
    "|---|---|---|---|---|---|---|---|---|---|---|---|---|\n"
)


def _fences(path: Path) -> dict[str, str]:
    """Each shell fence of a reference, keyed by its first line, a `# <name>` comment."""
    found: dict[str, str] = {}
    for body in _FENCE.findall(path.read_text(encoding="utf-8")):
        first, _, rest = body.partition("\n")
        if first.startswith("# "):
            found[first[2:].strip()] = rest
    return found


def _line() -> str:
    fences = _fences(_RUN_PROTOCOL)
    assert _NAME in fences, (
        f"no fence named {_NAME!r} in {_RUN_PROTOCOL.name}: {sorted(fences)}"
    )
    return fences[_NAME]


def _row(cell: str, kit_evidence: str, status: str = "have") -> str:
    """One synthetic catalogue row; `cell` is the whole Id cell, its spaces as written."""
    return (
        f"|{cell}| A | process | skill | a synthetic practice | src/guide.md:3 | B | {status} "
        f"| {kit_evidence} | skip | a synthetic reason | none | n/a |\n"
    )


def _table(*rows: str) -> str:
    return _HEADER + "".join(rows)


def _put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _pins(letter: str) -> str:
    return (
        f"# Area {letter}\n\n| Field | Value |\n|---|---|\n| Source | repository |\n"
        "| Pins | 0123abc |\n\n"
    )


# The area files the claim check read: five clauses on five of the eight rows, one row with a
# three-digit id, which the format allows beside two digits.
_HUNDRED = "covers: tool/ten.py:100 the surface of a three-digit row"
_AREA_A = _pins("A") + _table(
    _row(" A.01 ", "covers: tool/one.py:10 the first synthetic surface"),
    _row(" A.02 ", "covers: `tool/two files.py:20` the  second synthetic surface"),
    _row(" A.03 ", "tool/three.py:30", "partial"),
    _row(
        " A.04 ",
        "tool/four.py:40; covers: tool/four.py:40 the fourth synthetic surface",
    ),
    _row(" A.100 ", _HUNDRED),
)
_AREA_B = _pins("B") + _table(
    _row(" B.01 ", "covers: tool/seven.py:70 the seventh synthetic surface"),
    _row(" B.02 ", "tool/eight.py:80", "partial"),
    _row(" B.03 ", "tool/six.py:60", "partial"),
)

# Rows the catalogue copies from the area files, the re-quoted clause included.
_A01 = _row(" A.01 ", "covers: tool/one.py:10 the first synthetic surface")
_A02 = _row(" A.02 ", "covers: tool/two files.py:20 the second synthetic surface")
_B02 = _row(" B.02 ", "tool/eight.py:80", "partial")

_MERGE_RECORD = (
    "\n## Merge record\n\n| Merged row | Into |\n|---|---|\n| A.09 | A.01 |\n"
)

_ADDED = "covers: tool/three.py:30 the third synthetic surface"
_REWRITTEN = "covers: tool/seven.py:70 a surface the writer reworded"
_LATE = "covers: tool/nine.py:90 the surface of the late row"
_SECOND = "covers: tool/five.py:50 a second surface the writer added"
_BORROWED = "covers: tool/one.py:10 the first synthetic surface"
_THIRD_DIGIT = (
    "covers: tool/eleven.py:110 a clause the writer added to a three-digit row"
)

# The writer's catalogue: one clause added, one rewritten, a second clause after `; ` on a
# two-digit row and on the three-digit row, a clause another area row holds given to a row with
# none, a row the table repeats, and a phase 7 row no area file holds, written with no space
# around its id; then a merge record, not a catalogue row.
_CATALOGUE_LATE = (
    "# Catalogue\n\n"
    + _table(
        _A01,
        _A02,
        _row(" A.03 ", f"tool/three.py:30; {_ADDED}"),
        _row(
            " A.04 ",
            f"tool/four.py:40; covers: tool/four.py:40 the fourth synthetic surface; {_SECOND}",
        ),
        _row(" B.01 ", _REWRITTEN),
        _B02,
        _row(" B.03 ", f"tool/six.py:60; {_BORROWED}"),
        _B02,
        _row("C.01", f"tool/nine.py:90; {_LATE}"),
        _row(" A.100 ", f"{_HUNDRED}; {_THIRD_DIGIT}"),
    )
    + _MERGE_RECORD
)

# A catalogue that copies the area rows: nothing was added after the claim check.
_CATALOGUE_COPY = "# Catalogue\n\n" + _table(
    _A01,
    _A02,
    _row(" A.03 ", "tool/three.py:30", "partial"),
    _row(
        " A.04 ",
        "tool/four.py:40; covers: tool/four.py:40 the fourth synthetic surface",
    ),
    _row(" B.01 ", "covers: tool/seven.py:70 the seventh synthetic surface"),
    _B02,
    _row(" B.03 ", "tool/six.py:60", "partial"),
    _row(" A.100 ", _HUNDRED),
)


def _run_folder(base: Path, catalogue: str | None, areas: bool = True) -> Path:
    run = base / "run"
    (run / "areas").mkdir(parents=True)
    if areas:
        _put(run / "areas" / "a.md", _AREA_A)
        _put(run / "areas" / "b.md", _AREA_B)
    else:
        _put(run / "areas" / "notes.txt", "not an area file\n")
    if catalogue is not None:
        _put(run / "catalogue.md", catalogue)
    return run


def _fire(run: Path) -> subprocess.CompletedProcess[str]:
    line = _line().replace("<run>", str(run))
    return subprocess.run(
        ["sh", "-c", line], cwd=run.parent, capture_output=True, text=True, check=False
    )


def _split(done: subprocess.CompletedProcess[str]) -> tuple[list[str], list[int]]:
    """The listed items, and the numbers of the `read:` line that must end the output."""
    lines = done.stdout.splitlines()
    assert lines and lines[-1].startswith("read: "), done
    return lines[:-1], [int(n) for n in _NUMBER.findall(lines[-1])]


@_POSIX_ONLY
def test_it_lists_each_clause_and_row_added_after_the_claim_check(
    tmp_path: Path,
) -> None:
    """The added, rewritten, second and borrowed clauses, the three-digit row's added clause and
    the late row with its clause are listed, each led by its id; a copied or re-quoted clause, a
    repeated row and the merge record's id are not, and the repeated row is counted once."""
    done = _fire(_run_folder(tmp_path, _CATALOGUE_LATE))
    assert done.returncode == 0, done
    items, numbers = _split(done)
    assert len(items) == 7, items
    clauses = {item for item in items if ": covers: " in item}
    assert clauses == {
        f"A.03: {_ADDED}",
        f"B.01: {_REWRITTEN}",
        f"C.01: {_LATE}",
        f"A.04: {_SECOND}",
        f"B.03: {_BORROWED}",
        f"A.100: {_THIRD_DIGIT}",
    }, items
    rows = [item for item in items if item not in clauses]
    assert len(rows) == 1 and rows[0].startswith("C.01: "), items
    # files, area ids, catalogue ids, catalogue clauses, items listed
    assert numbers == [3, 8, 9, 10, 7], done.stdout


@_POSIX_ONLY
def test_it_lists_nothing_when_the_catalogue_copies_the_area_rows(
    tmp_path: Path,
) -> None:
    """A catalogue that copies the area rows, a clause re-quoted and re-spaced included, lists
    nothing, and its `read:` line still counts what it compared."""
    done = _fire(_run_folder(tmp_path, _CATALOGUE_COPY))
    assert done.returncode == 0, done
    items, numbers = _split(done)
    assert items == [], items
    assert numbers == [3, 8, 8, 5, 0], done.stdout


@_POSIX_ONLY
def test_it_exits_non_zero_when_a_file_is_missing(tmp_path: Path) -> None:
    """A run folder with no `catalogue.md`, and one whose `areas/` holds no `.md` file, each
    exit non-zero: a line that could not read a file is never a pass."""
    no_catalogue = _fire(_run_folder(tmp_path / "one", None))
    assert no_catalogue.returncode != 0, no_catalogue
    no_areas = _fire(_run_folder(tmp_path / "two", _CATALOGUE_COPY, areas=False))
    assert no_areas.returncode != 0, no_areas


def test_the_line_is_one_command_that_names_both_inputs() -> None:
    """On every platform, no shell: the fence's body is one line, one command as the run
    protocol asks of every command it prints, and it holds both placeholders."""
    body = _line()
    assert len(body.splitlines()) == 1, body
    assert "<run>/areas/" in body and "<run>/catalogue.md" in body, body
