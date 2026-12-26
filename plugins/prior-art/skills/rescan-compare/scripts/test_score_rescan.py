"""Tests for score_rescan.py, the rescan scorer of the rescan-compare skill.

Every test builds its five input files in tmp_path from synthetic rows and drives the script's
main() with the script loaded by path. Nothing is mocked, and one function of the code under test
is replaced, once, to prove that an error nobody foresaw is exit 2. The clean set is the background of the scorer's scenarios: a reference list of 4 items
(E1 to E3 marked yes, E4 marked no), a new run of 5 findings (N1 to N5), a mapping in which N1,
N2 and N3 cover E1, E2 and E4 one each and N4 and N5 are new-only, and a judging sheet of three
items (J1 for N4, J2 for N5, J3 the planted control), each with the judge's reason line below the
judgments table. Each rule family is fired at a planted
positive, and the clean set is the negative every family shares. No test reads a skill's
wording.

Run with:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_score_rescan.py"
"""

import ast
import importlib.util
import shutil
import subprocess
import sys
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPTS = Path(__file__).resolve().parent


def _load(name: str) -> ModuleType:
    """Import the script BY PATH; it is registered so its dataclasses resolve."""
    spec = importlib.util.spec_from_file_location(
        f"{name}_under_test", _SCRIPTS / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


scorer = _load("score_rescan")

Rows = list[list[str]]

# The input headers, as the scorer's contract fixes them.
_HEADERS: dict[str, tuple[str, ...]] = {
    "reference": ("Ref", "Title", "Confirmed"),
    "new": ("New", "Title"),
    "mapping": ("New", "Ref"),
    "judgments": ("Item", "Verdict"),
    "key": ("Item", "New"),
    # Optional, and no argument: the scorer finds it beside the reference list.
    "inputs": ("Ref", "Input"),
}
# Every file opens with a title line and a blank line, so a table row's line is never its index.
_TITLE_LINES = 2
# The header and the separator follow the title; the first row is the line after them.
_FIRST_ROW_LINE = _TITLE_LINES + 3


def _row_line(index: int) -> int:
    """The file line of the row at `index` (from 0) in a file `_write` made."""
    return _FIRST_ROW_LINE + index


@dataclass
class Inputs:
    reference: Rows
    new: Rows
    mapping: Rows
    judgments: Rows
    key: Rows
    with_judging: bool = True
    # The judge's reason lines below the judgments table: None writes one for every row, as the
    # judge's brief asks; a list writes the lines given, each whole.
    reasons: list[str] | None = None


def _inputs() -> Inputs:
    """A fresh copy of the clean set described in the module docstring."""
    return Inputs(
        reference=[
            ["E1", "first change", "yes"],
            ["E2", "second change", "yes"],
            ["E3", "third change", "yes"],
            ["E4", "fourth change", "no"],
        ],
        new=[
            ["N1", "new first"],
            ["N2", "new second"],
            ["N3", "new third"],
            ["N4", "new fourth"],
            ["N5", "new fifth"],
        ],
        mapping=[
            ["N1", "E1"],
            ["N2", "E2"],
            ["N3", "E4"],
            ["N4", "-"],
            ["N5", "-"],
        ],
        judgments=[["J1", "valid"], ["J2", "invalid"], ["J3", "invalid"]],
        key=[["J1", "N4"], ["J2", "N5"], ["J3", "CONTROL"]],
    )


def _table(header: tuple[str, ...], rows: Rows) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def _reason_lines(rows: Rows) -> list[str]:
    """One reason line per judgments row with an item, in the judge's form `<Item>: <reason>`."""
    return [f"{row[0]}: the cited lines settle it" for row in rows if row and row[0]]


def _below(lines: list[str]) -> str:
    """Lines written below a table, after a blank line, as the judge's brief asks."""
    return "\n" + "".join(f"{line}\n" for line in lines) if lines else ""


def _write(tmp_path: Path, role: str, rows: Rows, tail: str = "") -> Path:
    path = tmp_path / f"{role}.md"
    path.write_text(
        f"# {role}\n\n{_table(_HEADERS[role], rows)}{tail}", encoding="utf-8"
    )
    return path


def _argv(tmp_path: Path, inputs: Inputs) -> list[str]:
    files: list[tuple[str, Rows]] = [
        ("reference", inputs.reference),
        ("new", inputs.new),
        ("mapping", inputs.mapping),
    ]
    if inputs.with_judging:
        files += [("judgments", inputs.judgments), ("key", inputs.key)]
    reasons = (
        _reason_lines(inputs.judgments) if inputs.reasons is None else inputs.reasons
    )
    argv: list[str] = []
    for role, rows in files:
        tail = _below(reasons) if role == "judgments" else ""
        argv += [f"--{role}", str(_write(tmp_path, role, rows, tail))]
    return argv


def _replace(rows: Rows, index: int, row: list[str]) -> None:
    rows[index] = row


def _drop(rows: Rows, index: int) -> None:
    del rows[index]


@dataclass(frozen=True)
class Result:
    code: int
    out: str
    err: str

    def lines(self) -> list[str]:
        return self.out.splitlines()


def _score(argv: list[str], capsys: pytest.CaptureFixture[str]) -> Result:
    code = scorer.main(argv)
    captured = capsys.readouterr()
    return Result(int(code), captured.out, captured.err)


def _starts(lines: list[str], prefix: str) -> list[str]:
    return [line for line in lines if line.startswith(prefix)]


# --- the clean set, the negative every rule family shares -------------------------------------


def test_a_clean_set_prints_recall_precision_control_and_the_bound(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = _score(_argv(tmp_path, _inputs()), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in lines
    assert "recall over yes and no: 3 of 4 (missed: E3)" in lines
    assert "rejected items matched: 0 of 0" in lines
    assert "new findings: 5; matched: 3; new-only: 2; judged: 2; unjudged: 0" in lines
    assert (
        "precision over judged new-only: 1 of 2 (valid of valid+invalid); unsure: 0"
        in lines
    )
    assert "control: refuted (judged invalid)" in lines
    assert "two-run bound (rough): n1 x n2 / m = 4 x 4 / 3 = 16/3, about 5" in lines
    assert "problems: 0" in lines
    assert not _starts(lines, "cannot measure")


def test_the_scan_surface_goes_to_standard_error_with_lines_and_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = _score(_argv(tmp_path, _inputs()), capsys)
    errors = result.err.splitlines()
    # Title and blank line, header and separator, then the rows; below the judgments table a
    # blank line and its three reason lines.
    assert f"read: reference {tmp_path / 'reference.md'}: 8 lines, 4 rows" in errors
    assert f"read: new {tmp_path / 'new.md'}: 9 lines, 5 rows" in errors
    assert f"read: mapping {tmp_path / 'mapping.md'}: 9 lines, 5 rows" in errors
    assert f"read: judgments {tmp_path / 'judgments.md'}: 11 lines, 3 rows" in errors
    assert f"read: key {tmp_path / 'key.md'}: 7 lines, 3 rows" in errors
    assert not _starts(result.lines(), "read:")


# --- the scorer's acceptance scenarios ----------------------------------------------------------


@pytest.mark.parametrize("verdict", ["valid", "unsure"])
def test_a_control_judged_valid_or_unsure_voids_precision_and_exits_2(
    verdict: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.judgments, 2, ["J3", verdict])
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert _starts(lines, "precision: cannot be measured")
    assert f"control: failed (judged {verdict})" in lines
    assert _starts(lines, "cannot measure:")
    # The figures that need no judge are still printed, both recall lines included.
    assert "recall over yes: 2 of 3 (missed: E3)" in lines
    assert "recall over yes and no: 3 of 4 (missed: E3)" in lines
    assert (
        "two-run bound (rough): not computable (precision cannot be measured)" in lines
    )


def _set_a() -> Inputs:
    """A second hand-computed set: an `unsure` and an unjudged finding among the new-only ones.

    Reference E1 to E4 `yes`, E5 and E6 `no`, E7 `rejected`. N1 covers E1 and E2, N2 covers E1,
    N3 covers E5, N4 covers E7; N5 to N8 are new-only. The sheet: J1 N5 `valid`, J2 N6 `unsure`,
    J3 N7 `invalid`, J4 the control `invalid`; N8 is on no sheet line, so it is unjudged.
    """
    return Inputs(
        reference=[
            ["E1", "a", "yes"],
            ["E2", "b", "yes"],
            ["E3", "c", "yes"],
            ["E4", "d", "yes"],
            ["E5", "e", "no"],
            ["E6", "f", "no"],
            ["E7", "g", "rejected"],
        ],
        new=[[f"N{n}", f"new {n}"] for n in range(1, 9)],
        mapping=[
            ["N1", "E1, E2"],
            ["N2", "E1"],
            ["N3", "E5"],
            ["N4", "E7"],
            ["N5", "-"],
            ["N6", "-"],
            ["N7", "-"],
            ["N8", "-"],
        ],
        judgments=[
            ["J1", "valid"],
            ["J2", "unsure"],
            ["J3", "invalid"],
            ["J4", "invalid"],
        ],
        key=[["J1", "N5"], ["J2", "N6"], ["J3", "N7"], ["J4", "CONTROL"]],
    )


def test_an_unsure_new_only_finding_is_judged_but_stays_out_of_precision(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = _score(_argv(tmp_path, _set_a()), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "recall over yes: 2 of 4 (missed: E3, E4)" in lines
    assert "recall over yes and no: 3 of 6 (missed: E3, E4, E6)" in lines
    assert "rejected items matched: 1 of 1 (E7)" in lines
    assert "new findings: 8; matched: 4; new-only: 4; judged: 3; unjudged: 1" in lines
    # Counted as invalid, the unsure N6 would make this 1 of 3.
    assert (
        "precision over judged new-only: 1 of 2 (valid of valid+invalid); unsure: 1"
        in lines
    )
    assert "control: refuted (judged invalid)" in lines
    # N8 has no verdict and N6 is unsure: both hold the bound back, neither counts as invalid.
    # The counts are disjoint, so "unjudged" means here what it means in the line above.
    assert "two-run bound (rough): not computed (1 unjudged, 1 unsure)" in lines


def test_an_unsure_finding_alone_still_holds_the_bound_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _set_a()
    inputs.key.append(["J5", "N8"])
    inputs.judgments.append(["J5", "valid"])
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "new findings: 8; matched: 4; new-only: 4; judged: 4; unjudged: 0" in lines
    assert "two-run bound (rough): not computed (0 unjudged, 1 unsure)" in lines


def test_the_bound_is_computed_once_every_new_only_finding_is_valid_or_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _set_a()
    _replace(inputs.judgments, 1, ["J2", "invalid"])
    inputs.key.append(["J5", "N8"])
    inputs.judgments.append(["J5", "valid"])
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "new findings: 8; matched: 4; new-only: 4; judged: 4; unjudged: 0" in lines
    # n1 = 6 (yes or no), m = 3 matched of them, n2 = 3 + 2 valid; 30/3 = 10.
    assert "two-run bound (rough): n1 x n2 / m = 6 x 5 / 3 = 30/3, about 10" in lines


def test_a_bound_is_never_printed_while_every_new_only_finding_is_unsure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.judgments, 0, ["J1", "unsure"])
    _replace(inputs.judgments, 1, ["J2", "unsure"])
    result = _score(_argv(tmp_path, inputs), capsys)
    assert result.code == 2, result.out
    assert (
        "two-run bound (rough): not computed (0 unjudged, 2 unsure)" in result.lines()
    )


@pytest.mark.parametrize("with_judging", [False, True], ids=["alone", "with judgments"])
def test_an_empty_new_findings_list_cannot_measure_recall(
    with_judging: bool, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Re-check B's E6: a run that found nothing and a new.md never filled read the same, so a
    # recall of 0 is never a pass; the figures are still printed.
    inputs = _inputs()
    inputs.new = []
    inputs.mapping = []
    inputs.key = [["J3", "CONTROL"]]
    inputs.judgments = [["J3", "invalid"]]
    inputs.with_judging = with_judging
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert "precision: not computed (0 new findings)" in lines, result.out
    assert "new findings: 0; matched: 0; new-only: 0; judged: 0; unjudged: 0" in lines
    assert "recall over yes: 0 of 3 (missed: E1, E2, E3)" in lines
    new = str(tmp_path / "new.md")
    assert [
        line
        for line in _starts(lines, "cannot measure:")
        if new in line and "no row" in line
    ], result.out


def test_judgments_that_are_all_unsure_cannot_measure_precision(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.judgments, 0, ["J1", "unsure"])
    _replace(inputs.judgments, 1, ["J2", "unsure"])
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert (
        "precision: not computable (0 new-only findings judged valid or invalid); "
        "unsure: 2" in lines
    )
    assert [line for line in _starts(lines, "cannot measure:") if "precision" in line]
    assert "recall over yes: 2 of 3 (missed: E3)" in lines


def test_a_reference_list_with_no_item_marked_yes_cannot_measure_the_headline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.reference = [[ref, title, "no"] for ref, title, _ in inputs.reference]
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert "recall over yes: not computable (0 items marked yes)" in lines
    assert "recall over yes and no: 3 of 4 (missed: E3)" in lines
    assert [line for line in _starts(lines, "cannot measure:") if "marked yes" in line]


def test_a_new_only_finding_with_no_judgment_is_unjudged_and_never_false(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _drop(inputs.judgments, 1)  # J2, the invalid judgment of N5
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "new findings: 5; matched: 3; new-only: 2; judged: 1; unjudged: 1" in lines
    # Counted as false, N5 would make this 1 of 2.
    assert (
        "precision over judged new-only: 1 of 1 (valid of valid+invalid); unsure: 0"
        in lines
    )


_ROWLESS = "key items with no judgments row read: "
_J1, _J2, _J3 = ["J1", "valid"], ["J2", "invalid"], ["J3", "invalid"]


@pytest.mark.parametrize(
    ("judgments", "named", "code"),
    [
        pytest.param([_J1, _J3], ["J2 (N5)"], 0, id="one row missing"),
        pytest.param([], ["J1 (N4), J2 (N5)"], 2, id="every finding's row missing"),
        pytest.param([_J1, [*_J2, "x"], _J3], ["J2 (N5)"], 1, id="a three-cell row"),
        pytest.param([_J1, _J2, _J3], [], 0, id="every item judged"),
        # The row was read, and a problem names its verdict.
        pytest.param([_J1, ["J2", "maybe"], _J3], [], 1, id="a faulty verdict"),
        # The control's own lines say that it was not judged.
        pytest.param([_J1, _J2], [], 2, id="the control's row missing"),
    ],
)
def test_a_key_item_with_no_judgments_row_read_is_named(
    judgments: Rows,
    named: list[str],
    code: int,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    inputs = _inputs()
    inputs.judgments = judgments
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    expected = [_ROWLESS + ids for ids in named]
    assert _starts(lines, _ROWLESS) == expected
    # It stands right after the bound, which its findings hold back, and moves no exit code.
    after = lines.index(_starts(lines, "two-run bound (rough):")[0]) + 1
    assert _starts(lines[after : after + 1], _ROWLESS) == expected
    assert result.code == code, result.out


def test_a_finding_left_off_the_sheet_is_unjudged_and_not_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _drop(inputs.judgments, 1)
    _drop(inputs.key, 1)
    lines = _score(_argv(tmp_path, inputs), capsys).lines()
    assert "new findings: 5; matched: 3; new-only: 2; judged: 1; unjudged: 1" in lines
    assert not _starts(lines, _ROWLESS)


def test_a_mapping_naming_an_unknown_reference_id_fails_with_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.mapping, 0, ["N1", "E1, E9"])
    result = _score(_argv(tmp_path, inputs), capsys)
    assert result.code == 1, result.out
    prefix = f"{tmp_path / 'mapping.md'}:{_row_line(0)}:"
    assert [line for line in _starts(result.lines(), prefix) if "E9" in line]
    assert "problems: 1" in result.lines()


# --- the optional inputs.md: recall over the items the run could reach --------------------------

_REACHABLE = "recall over reachable yes: "
_NONE_LEFT_OUT = "2 of 3 (left out: none)"
_LISTED = ["E3", "an issue thread"]


@pytest.mark.parametrize(
    ("rows", "figure"),
    [
        pytest.param([_LISTED], "2 of 2 (left out: E3)", id="an item the run missed"),
        pytest.param(
            [["E1", "a hosted page"]],
            "1 of 2 (left out: E1; found anyway, not counted here: E1)",
            id="an item the run found anyway",
        ),
        pytest.param(
            [_LISTED, ["E1", "a hosted page"]],
            "1 of 1 (left out: E1, E3; found anyway, not counted here: E1)",
            id="both, in the reference list's order",
        ),
    ],
)
def test_an_inputs_file_adds_one_line_below_the_headline_and_changes_no_other(
    rows: Rows, figure: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    without = _score(argv, capsys)
    _write(tmp_path, "inputs", rows)
    result = _score(argv, capsys)
    headline, *others = without.lines()
    assert headline == "recall over yes: 2 of 3 (missed: E3)"
    assert not _starts(others, _REACHABLE)
    assert result.lines() == [headline, _REACHABLE + figure, *others]
    assert (without.code, result.code) == (0, 0)


@pytest.mark.parametrize(
    ("rows", "tail", "line", "words", "figure"),
    [
        pytest.param(
            [_LISTED, ["E9", "a page"]], "", _row_line(1), "unknown Ref id E9",
            "2 of 2 (left out: E3)", id="an unknown item",
        ),
        pytest.param(
            [["E1, E3", "a page"]], "", _row_line(0), "unknown Ref id E1, E3",
            _NONE_LEFT_OUT, id="two items in one row",
        ),
        pytest.param(
            [_LISTED, _LISTED], "", _row_line(1), "duplicate Ref id E3",
            "2 of 2 (left out: E3)", id="an item listed twice",
        ),
        pytest.param(
            [["E4", "a page"]], "", _row_line(0), "E4 is marked no",
            _NONE_LEFT_OUT, id="an item not marked yes",
        ),
        pytest.param(
            [["E3", ""]], "", _row_line(0), "no input named for E3",
            _NONE_LEFT_OUT, id="an empty input",
        ),
        pytest.param(
            [["E3", "-"]], "", _row_line(0), "no input named for E3",
            _NONE_LEFT_OUT, id="the none mark as the input",
        ),
        pytest.param(
            [["E3", chr(0x200B)]], "", _row_line(0), "no input named for E3",
            _NONE_LEFT_OUT, id="an input no reader sees",
        ),
        pytest.param(
            [["E3", "a page", "x"]], "", _row_line(0), "3 cells",
            _NONE_LEFT_OUT, id="a row of three cells and no other",
        ),
        pytest.param(
            [_LISTED], "\n" + _table(_HEADERS["inputs"], [["E1", "a page"]]),
            _row_line(0) + 2, "a second table with the inputs header",
            "2 of 2 (left out: E3)", id="a second table",
        ),
        pytest.param(
            [], "", _TITLE_LINES + 1, "holds no row", _NONE_LEFT_OUT, id="no row",
        ),
    ],
)  # fmt: skip
def test_a_wrong_inputs_file_is_one_problem_with_its_line_and_leaves_out_no_faulty_row(
    rows: Rows,
    tail: str,
    line: int,
    words: str,
    figure: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = _argv(tmp_path, _inputs())
    path = _write(tmp_path, "inputs", rows, tail)
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    named = _starts(result.lines(), f"{path}:{line}: ")
    assert [problem for problem in named if words in problem], result.out
    assert "problems: 1" in result.lines(), result.out
    assert _REACHABLE + figure in result.lines(), result.out


def test_a_listed_item_with_a_faulty_confirmed_value_is_named_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.reference, 2, ["E3", "third change", "maybe"])
    argv = _argv(tmp_path, inputs)
    _write(tmp_path, "inputs", [_LISTED])
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert "problems: 1" in result.lines(), result.out
    assert _REACHABLE + "2 of 2 (left out: none)" in result.lines()


def _an_inputs_folder(path: Path) -> None:
    path.mkdir()


def _an_inputs_file_with_no_table(path: Path) -> None:
    path.write_text("# inputs\n\nE3: an issue thread\n", encoding="utf-8")


def _an_inputs_link_to_nothing(path: Path) -> None:
    try:
        path.symlink_to(path.parent / "gone.md")
    except OSError:
        # A host that refuses symlinks (Windows without the right) cannot make the link.
        pytest.skip("this host cannot make a symlink")


@pytest.mark.parametrize(
    "make",
    [_an_inputs_folder, _an_inputs_file_with_no_table, _an_inputs_link_to_nothing],
    ids=["a folder", "no table", "a link to nothing"],
)
def test_an_inputs_file_that_cannot_be_read_is_exit_2_and_leaves_the_headline(
    make: Callable[[Path], None], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    path = tmp_path / "inputs.md"
    make(path)
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert result.lines()[:2] == [
        "recall over yes: 2 of 3 (missed: E3)",
        _REACHABLE + "not computed (inputs.md could not be read)",
    ]
    reasons = _starts(result.lines(), "cannot measure:")
    assert len(reasons) == 1 and str(path) in reasons[0], result.out


@pytest.mark.parametrize(
    ("marked", "tail"),
    [
        ("yes", "left out: E1, E2, E3; found anyway, not counted here: E1, E2"),
        # The headline's own reason says that no item is marked yes, so no second one does.
        ("rejected", "left out: none"),
    ],
)
def test_no_reachable_item_left_is_exit_2_with_one_reason(
    marked: str, tail: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.reference = [[*row[:2], marked] for row in inputs.reference[:3]]
    inputs.mapping[2] = ["N3", "-"]
    inputs.with_judging = False
    argv = _argv(tmp_path, inputs)
    _write(tmp_path, "inputs", [[f"E{n}", "a page"] for n in (1, 2, 3)])
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    figure = f"{_REACHABLE}not computable (0 reachable items; {tail})"
    assert result.lines().count(figure) == 1, result.out
    assert len(_starts(result.lines(), "cannot measure:")) == 1, result.out
    assert f"problems: {0 if marked == 'yes' else 3}" in result.lines(), result.out


# --- every problem rule, each at its own plant ---------------------------------------------------


@dataclass(frozen=True)
class ProblemCase:
    name: str
    mutate: Callable[[Inputs], object]
    role: str
    line: int
    words: str
    count: int = (
        1  # the problems the plant causes: one cause, one problem, unless it cascades
    )


_PROBLEM_CASES: list[ProblemCase] = [
    ProblemCase(
        "duplicate reference id",
        lambda i: i.reference.append(["E1", "again", "yes"]),
        "reference",
        _row_line(4),
        "duplicate Ref id E1",
    ),
    ProblemCase(
        "empty reference id",
        lambda i: i.reference.append(["", "no id", "yes"]),
        "reference",
        _row_line(4),
        "empty Ref id",
    ),
    ProblemCase(
        "reference id holding a comma",
        lambda i: _replace(i.reference, 2, ["E3,x", "third change", "yes"]),
        "reference",
        _row_line(2),
        "comma",
    ),
    ProblemCase(
        "reference id that is the none mark",
        lambda i: i.reference.append(["-", "dash", "no"]),
        "reference",
        _row_line(4),
        "mark for none",
    ),
    ProblemCase(
        "confirmed value outside its vocabulary",
        lambda i: _replace(i.reference, 3, ["E4", "fourth change", "maybe"]),
        "reference",
        _row_line(3),
        "Confirmed `maybe`",
    ),
    ProblemCase(
        "row with more cells than its header",
        lambda i: _replace(i.reference, 1, ["E2", "second change", "yes", "extra"]),
        "reference",
        _row_line(1),
        "4 cells",
        # The unread row's id is then unknown to the mapping row that names it.
        count=2,
    ),
    ProblemCase(
        "duplicate new id",
        lambda i: i.new.append(["N1", "again"]),
        "new",
        _row_line(5),
        "duplicate New id N1",
    ),
    ProblemCase(
        "new id that is the control mark",
        lambda i: (i.new.append(["CONTROL", "x"]), i.mapping.append(["CONTROL", "-"])),
        "new",
        _row_line(5),
        "CONTROL",
    ),
    ProblemCase(
        "new finding missing from the mapping",
        lambda i: _drop(i.mapping, 4),
        "new",
        _row_line(4),
        "N5 is missing from the mapping",
    ),
    ProblemCase(
        "new id mapped twice",
        lambda i: i.mapping.append(["N1", "E2"]),
        "mapping",
        _row_line(5),
        "duplicate New id N1",
    ),
    ProblemCase(
        "empty new id in the mapping",
        lambda i: i.mapping.append(["", "-"]),
        "mapping",
        _row_line(5),
        "empty New id",
    ),
    ProblemCase(
        "unknown new id in the mapping",
        lambda i: i.mapping.append(["N9", "-"]),
        "mapping",
        _row_line(5),
        "unknown New id N9",
    ),
    ProblemCase(
        "empty Ref cell in the mapping",
        lambda i: _replace(i.mapping, 3, ["N4", ""]),
        "mapping",
        _row_line(3),
        "empty Ref cell",
    ),
    ProblemCase(
        "none mark among ids",
        lambda i: _replace(i.mapping, 0, ["N1", "E1, -"]),
        "mapping",
        _row_line(0),
        "stands alone",
    ),
    ProblemCase(
        "one reference id twice in a list",
        lambda i: _replace(i.mapping, 0, ["N1", "E1, E1"]),
        "mapping",
        _row_line(0),
        "E1 twice",
    ),
    ProblemCase(
        "duplicate key item",
        lambda i: i.key.append(["J1", "N4"]),
        "key",
        _row_line(3),
        "duplicate Item id J1",
    ),
    ProblemCase(
        "unknown new id in the key",
        lambda i: _replace(i.key, 0, ["J1", "N9"]),
        "key",
        _row_line(0),
        "unknown New id N9",
    ),
    ProblemCase(
        "key naming a matched finding",
        lambda i: _replace(i.key, 0, ["J1", "N1"]),
        "key",
        _row_line(0),
        "not new-only",
    ),
    ProblemCase(
        "one finding on two sheet items",
        lambda i: (i.key.append(["J4", "N4"]), i.judgments.append(["J4", "valid"])),
        "key",
        _row_line(3),
        "N4 named twice",
    ),
    ProblemCase(
        "second control row",
        lambda i: (
            i.key.append(["J4", "CONTROL"]),
            i.judgments.append(["J4", "invalid"]),
        ),
        "key",
        _row_line(3),
        "second CONTROL row",
    ),
    ProblemCase(
        "duplicate judgment item",
        lambda i: i.judgments.append(["J1", "invalid"]),
        "judgments",
        _row_line(3),
        "duplicate Item id J1",
    ),
    ProblemCase(
        "judgment of an item the key does not hold",
        lambda i: i.judgments.append(["J9", "valid"]),
        "judgments",
        _row_line(3),
        "unknown Item J9",
    ),
    ProblemCase(
        "verdict outside its vocabulary",
        lambda i: _replace(i.judgments, 0, ["J1", "probably"]),
        "judgments",
        _row_line(0),
        "Verdict `probably`",
    ),
]


@pytest.mark.parametrize(
    "case", _PROBLEM_CASES, ids=[case.name for case in _PROBLEM_CASES]
)
def test_each_problem_rule_fires_at_its_plant_with_file_and_line(
    case: ProblemCase, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    case.mutate(inputs)
    result = _score(_argv(tmp_path, inputs), capsys)
    assert result.code == 1, result.out
    prefix = f"{tmp_path / f'{case.role}.md'}:{case.line}:"
    assert [line for line in _starts(result.lines(), prefix) if case.words in line], (
        result.out
    )
    assert f"problems: {case.count}" in result.lines(), result.out
    # Figures computed from what survived are marked before they are read.
    assert result.lines()[0] == f"figures provisional: {case.count} problems below"


# --- strict reading: a table row is never dropped in silence ----------------------------------


def _reference_text(tail: str) -> str:
    """The clean reference file, with `tail` written after its table."""
    rows = _inputs().reference
    return f"# reference\n\n{_table(_HEADERS['reference'], rows)}{tail}"


@dataclass(frozen=True)
class Stray:
    name: str
    tail: str
    line: int  # the file line the problem must name
    words: str
    count: int = 1  # the problems the plant causes


# The clean reference table ends on line 8 (title, blank, header, separator, 4 rows).
_STRAYS: list[Stray] = [
    # E5 is marked yes and matched by nothing: dropped, recall would read 2 of 3, not 2 of 4.
    Stray("a row after a blank line", "\n| E5 | fifth | yes |\n", 10, "no table"),
    # The prose line right after the table is one more row to a renderer, and cuts E5 off.
    Stray("a row after a prose line", "text\n| E5 | fifth | yes |\n", 10, "cut off", 2),
    Stray("a row without its leading pipe", "E5 | fifth | yes |\n", 9, "leading |"),
    Stray(
        "a near-miss header in another case",
        "\n| ref | title | confirmed |\n|---|---|---|\n| E5 | fifth | yes |\n",
        10,
        "close to the reference header",
    ),
    Stray(
        "a near-miss header with one column missing",
        "\n| Ref | Title |\n|---|---|\n| E5 | fifth |\n",
        10,
        "close to the reference header",
    ),
    Stray(
        "a near-miss header with one column more",
        "\n| Ref | Title | Confirmed | Note |\n|---|---|---|---|\n| E5 | fifth | yes | x |\n",
        10,
        "close to the reference header",
    ),
    Stray(
        "a near-miss header in bold",
        "\n| **Ref** | **Title** | **Confirmed** |\n|---|---|---|\n| E5 | fifth | yes |\n",
        10,
        "close to the reference header",
    ),
    Stray(
        "a near-miss header with punctuation",
        "\n| Ref. | Title | Confirmed? |\n|---|---|---|\n| E5 | fifth | yes |\n",
        10,
        "close to the reference header",
    ),
    Stray(
        "a near-miss header with one column renamed",
        "\n| Ref | Name | Confirmed |\n|---|---|---|\n| E5 | fifth | yes |\n",
        10,
        "close to the reference header",
    ),
    # A column counts as held when its words hold the expected column's (the shared text).
    Stray(
        "a near-miss header whose columns gain a word",
        "\n| Ref id | Title | Confirmed status |\n|---|---|---|\n| E5 | fifth | yes |\n",
        10,
        "close to the reference header",
    ),
    # Invisible characters before the pipe (zero-width space, a byte-order mark left mid-file
    # by joining two files, a word joiner), and pipes that only look like one.
    Stray(
        "a zero-width space before the pipe",
        "\n\u200b| E5 | fifth | yes |\n",
        10,
        "U+200B",
    ),
    Stray(
        "a byte-order mark before the pipe",
        "\n\ufeff| E5 | fifth | yes |\n",
        10,
        "U+FEFF",
    ),
    Stray(
        "a word joiner before the pipe", "\n\u2060| E5 | fifth | yes |\n", 10, "U+2060"
    ),
    Stray(
        "a full-width pipe",
        "\n\uff5c E5 \uff5c fifth \uff5c yes \uff5c\n",
        10,
        "U+FF5C",
    ),
    Stray(
        "a box-drawing pipe right after the table",
        "\u2502 E5 \u2502 fifth \u2502 yes \u2502\n",
        9,
        "U+2502",
    ),
    # Right after the table the hidden character is named, not only the pipe it hides.
    Stray(
        "a zero-width space right after the table",
        "\u200b| E5 | fifth | yes |\n",
        9,
        "U+200B",
    ),
    # GitHub-flavoured Markdown renders a table whose lines do not start with a pipe.
    Stray(
        "a table without leading pipes under the header",
        "\nRef | Title | Confirmed\n--- | --- | ---\nE5 | fifth | yes\n",
        10,
        "without leading pipes",
    ),
    Stray(
        "a table without outer pipes under a bold header",
        "\n**Ref** | **Title** | **Confirmed**\n--- | --- | ---\nE5 | fifth | yes\n",
        10,
        "without leading pipes",
    ),
    # Only the separator lacks its pipe: the problem names that line (re-check B's T6).
    Stray(
        "a delimiter row without its leading pipe",
        "\n| Ref | Title | Confirmed |\n--- | --- | ---\n| E5 | fifth | yes |\n",
        10,
        "separator line 11 has no leading |",
    ),
    Stray(
        "a header in HTML tags",
        "\n| <b>Ref</b> | <b>Title</b> | <b>Confirmed</b> |\n|---|---|---|\n| E5 | fifth | yes |\n",
        10,
        "close to the reference header",
    ),
    Stray(
        "the header's columns in another order",
        "\n| Ref | Confirmed | Title |\n|---|---|---|\n| E5 | yes | fifth |\n",
        10,
        "close to the reference header",
    ),
    # A second table with the very header is ambiguous: a problem, the first table read.
    Stray(
        "a second table with the header",
        "\n| Ref | Title | Confirmed |\n|---|---|---|\n| E5 | fifth | yes |\n",
        10,
        "second table with the reference header",
    ),
]

# Characters outside category Cf that a reader does not see before a pipe: the combining
# grapheme joiner, a variation selector and one from its supplement, the Hangul fillers, the
# braille blank and an unassigned default-ignorable code point.
_BLANKS = tuple(
    chr(code)
    for code in (0x034F, 0xFE0F, 0xE0100, 0x115F, 0x3164, 0xFFA0, 0x2800, 0x2065)
)
_BLANK_STRAYS = [
    Stray(
        f"U+{ord(char):04X} before the pipe",
        f"\n{char}| E5 | fifth | yes |\n",
        10,
        f"U+{ord(char):04X}",
    )
    for char in _BLANKS
]
# Characters a reader takes for a pipe beyond the first list: the broken bar, the vertical bars
# of the dingbats, the vertical em dash, dashed and double box-drawing lines (no list names
# them: the box-drawing rule finds them), the integral extension and the danda.
_LOOKALIKES = tuple(
    chr(code)
    for code in (0x00A6, 0x2758, 0xFE31, 0x2506, 0x2551, 0x23AE, 0x0964, 0x2AFE)
)
_LOOKALIKE_STRAYS = [
    Stray(
        f"U+{ord(char):04X} in place of the pipe",
        f"\n{char} E5 {char} fifth {char} yes {char}\n",
        10,
        f"U+{ord(char):04X}",
    )
    for char in _LOOKALIKES
]
_ALL_STRAYS = _STRAYS + _BLANK_STRAYS + _LOOKALIKE_STRAYS


@pytest.mark.parametrize("case", _ALL_STRAYS, ids=[case.name for case in _ALL_STRAYS])
def test_a_table_line_outside_the_table_is_a_problem_naming_its_file_and_line(
    case: Stray, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text(case.tail), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    prefix = f"{reference}:{case.line}:"
    assert [line for line in _starts(result.lines(), prefix) if case.words in line], (
        result.out
    )
    assert f"problems: {case.count}" in result.lines(), result.out


@pytest.mark.parametrize(
    "tail",
    [
        # Another table with a header of its own, such as a side table of citations.
        "\n| Ref | Source paths | Kit paths |\n|---|---|---|\n| E1 | a.py | b.md |\n",
        # Reason lines below the table, the matcher's and the judge's form.
        "\nE1 matches because the same check is added.\n",
        # One pipe inside inline text that does not start a line, after a blank line.
        "\nThe columns are written `Ref | Title`.\n",
        # Escaped pipes are text, not cell boundaries.
        "\nA title may hold a pipe written \\| as in a \\| b \\| c.\n",
    ],
    ids=["another table", "reason lines", "a pipe in prose", "escaped pipes in prose"],
)
def test_text_and_other_tables_after_the_table_are_not_problems(
    tail: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    (tmp_path / "reference.md").write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in result.lines()


@pytest.mark.parametrize(
    "fenced",
    [
        # A longer fence holding a shorter one: the inner run does not close it.
        "````\n```text\n| Ref | Title | Confirmed |\n|---|---|---|\n| X1 | x | yes |\n```\n````\n",
        # A tilde fence holding a backtick line.
        "~~~\n```\n| Ref | Title | Confirmed |\n|---|---|---|\n| X1 | x | yes |\n~~~\n",
        # A closing run with an info string does not close.
        "```\n| Ref | Title | Confirmed |\n|---|---|---|\n| X1 | x | yes |\n```text\n```\n",
    ],
    ids=["longer opener", "tilde fence", "closer with info string"],
)
def test_fences_follow_commonmark(
    fenced: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(f"{fenced}\n{reference.read_text(encoding='utf-8')}", "utf-8")
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in result.lines()


def test_a_fence_left_open_hides_the_table_and_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(f"```\n{reference.read_text(encoding='utf-8')}", "utf-8")
    result = _score(argv, capsys)
    assert result.code == 2, result.out


def test_a_fence_left_open_after_the_table_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # E5, marked yes and matched by nothing, hides behind a stray fence line: recall would read
    # 2 of 3, where the list holds 4 items marked yes.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text("```\n| E5 | fifth | yes |\n"), "utf-8")
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert [
        line
        for line in _starts(result.lines(), "cannot measure:")
        if "line 9" in line and "never closed" in line
    ], result.out


def test_every_row_written_without_its_leading_pipe_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    tail = "E5 | fifth | yes |\nE6 | sixth | yes |\n\ntext\n"
    reference.write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert _starts(result.lines(), f"{reference}:9:")
    assert _starts(result.lines(), f"{reference}:10:")
    assert "problems: 2" in result.lines()


def test_a_hidden_pipe_inside_the_table_is_read_as_a_row_and_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A zero-width space before E5's pipe: a reader sees a row, so the scorer reads one, names
    # the character, and the rows below it stay in the table.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    rows = _inputs().reference
    text = _table(_HEADERS["reference"], rows[:2]) + chr(0x200B) + "| E5 | e | yes |\n"
    text += _table(_HEADERS["reference"], rows[2:]).split("\n", 2)[2]
    reference.write_text(f"# reference\n\n{text}", encoding="utf-8")
    result = _score(argv, capsys)
    lines = result.lines()
    assert result.code == 1, result.out
    assert [line for line in _starts(lines, f"{reference}:7:") if "U+200B" in line]
    assert "problems: 1" in lines
    assert "recall over yes: 2 of 4 (missed: E5, E3)" in lines
    assert f"read: reference {reference}: 9 lines, 5 rows" in result.err.splitlines()


@pytest.mark.parametrize(
    "tail",
    [
        "E5 matches because the same check is added.\n",
        # An inline tag opens no HTML block, so a renderer shows the line as one more row.
        "<b>E5</b> is new\n",
        # A line of an invisible character is not blank.
        chr(0x200B) + "\n",
    ],
    ids=["a reason line", "an inline tag", "an invisible line"],
)
def test_text_right_after_a_table_is_one_more_row_and_a_problem(
    tail: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert [
        line
        for line in _starts(result.lines(), f"{reference}:9:")
        if "one more" in line
    ], result.out
    assert "problems: 1" in result.lines()


@pytest.mark.parametrize(
    "tail",
    [
        "## Notes\n",
        "- E1: the same check, same place\n",
        "1. E1: the same check\n",
        "> quoted\n",
        "---\n",
        "<!-- a comment -->\n",
        "<details>\n",
    ],
    ids=[
        "heading",
        "list item",
        "ordered item",
        "block quote",
        "rule",
        "comment",
        "html",
    ],
)
def test_a_block_that_starts_right_after_a_table_ends_it(
    tail: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    (tmp_path / "reference.md").write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "problems: 0" in result.lines()


_TABLE = "| Ref | Title | Confirmed |\n|---|---|---|\n| E1 | first change | yes |\n"


def _indented(text: str) -> str:
    return "".join(f"    {line}\n" for line in text.splitlines())


def test_a_table_with_the_header_in_indented_code_is_a_problem_never_skipped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Indented after a blank line, the lines are code at the margin but a list item's content
    # inside a list, where a renderer shows a table: never skipped, never read as the data.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    example = _indented(_TABLE.replace("E1 | first change", "X1 | an example"))
    body = reference.read_text(encoding="utf-8")
    reference.write_text(f"Example:\n\n{example}\n{body}", encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert [
        line
        for line in _starts(result.lines(), f"{reference}:3:")
        if "list item" in line and "reference header" in line
    ], result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in result.lines()
    assert "problems: 1" in result.lines()


@dataclass(frozen=True)
class Nested:
    name: str
    tail: str  # written after the clean reference table, which ends on line 8
    line: int  # the file line the problem must name
    words: str


_NESTED: list[Nested] = [
    # Cold read B's S1: a second reference table in a block quote, its yes item E5 unread.
    Nested(
        "S1 a table in a block quote",
        "\n> | Ref | Title | Confirmed |\n> |---|---|---|\n> | E5 | fifth | yes |\n",
        10,
        "block quote",
    ),
    # Cold read B's S2: the same table in a list item, indented after a blank line.
    Nested(
        "S2 a table in a list item",
        "\n- More confirmed items:\n\n    | Ref | Title | Confirmed |\n    |---|---|---|\n"
        "    | E5 | fifth | yes |\n",
        12,
        "list item",
    ),
    Nested(
        "a near-miss header in a block quote",
        "\n> | ref | title | confirmed |\n> |---|---|---|\n> | E5 | fifth | yes |\n",
        10,
        "reference header",
    ),
    Nested(
        "a header-less row in a block quote",
        "\n> | E5 | fifth | yes |\n",
        10,
        "could be a row",
    ),
    Nested(
        "a header-less row in a list item",
        "\n- E5:\n\n    | E5 | fifth | yes |\n",
        12,
        "could be a row",
    ),
    # Four columns past the table's own indentation the line opens code and ends the table.
    Nested(
        "a row indented past the table",
        "    | E5 | fifth | yes |\n",
        9,
        "could be a row",
    ),
    # The fence interrupts paragraph text, so only its closing line lets the indent open code.
    Nested(
        "a table in indented code after a closed fence",
        "\ntext\n```\nx\n```\n    | Ref | Title | Confirmed |\n    |---|---|---|\n"
        "    | E5 | fifth | yes |\n",
        14,
        "list item",
    ),
    Nested(
        "a table in indented code after a thematic break",
        "\n***\n    | Ref | Title | Confirmed |\n    |---|---|---|\n    | E5 | fifth | yes |\n",
        11,
        "list item",
    ),
    # Cold read B: an HTML comment renders as nothing, but an agent reads its rows.
    Nested(
        "a table in an HTML comment",
        "\n<!--\n| Ref | Title | Confirmed |\n|---|---|---|\n| E5 | fifth | yes |\n-->\n",
        11,
        "HTML comment",
    ),
    # Re-check B's H1 to H3: a fence-like line a renderer does not take as a fence, or a
    # fence its container's end closes, never hides the rows below it.
    Nested(
        "H1 a backtick line indented as code in a quote",
        "\n>     ```\n> | Ref | Title | Confirmed |\n> |---|---|---|\n> | E5 | fifth | yes |\n",
        11,
        "block quote",
    ),
    Nested(
        "H2 a fence closed by the end of its quote in a list item",
        "\n- item:\n\n    > ```\n    > note\n\n    | Ref | Title | Confirmed |\n"
        "    |---|---|---|\n    | E5 | fifth | yes |\n",
        15,
        "list item",
    ),
    Nested(
        "H3 a backtick line in a list item's paragraph",
        "\n- item:\n\n    Note:\n        ```\n    | Ref | Title | Confirmed |\n"
        "    |---|---|---|\n    | E5 | fifth | yes |\n",
        14,
        "list item",
    ),
    # The same two with a fence line after the table, which an open fence would take as its end.
    Nested(
        "H1b a backtick line as code, a fence line after the table",
        "\n>     ```\n> | Ref | Title | Confirmed |\n> |---|---|---|\n> | E5 | fifth | yes |\n"
        "> ```\n",
        11,
        "block quote",
    ),
    Nested(
        "H2b a fence its quote ends, a fence line after the table",
        "\n- item:\n\n    > ```\n    > note\n\n    | Ref | Title | Confirmed |\n"
        "    |---|---|---|\n    | E5 | fifth | yes |\n    ```\n",
        15,
        "list item",
    ),
    # The same with a quoted fence line after the table, which the fence would take as its end.
    Nested(
        "H2c a fence its quote ends, a quoted fence line after the table",
        "\n- item:\n\n    > ```\n    > note\n\n    | Ref | Title | Confirmed |\n"
        "    |---|---|---|\n    | E5 | fifth | yes |\n    > ```\n",
        15,
        "list item",
    ),
    # Fails closed: a fence still open where its quote ends leaves its lines judged.
    Nested(
        "a fence left open in a quote",
        "\n> ```\n> | Ref | Title | Confirmed |\n> |---|---|---|\n> | E5 | fifth | yes |\n",
        11,
        "block quote",
    ),
    # A comment opened at four columns in a list item runs to its `-->` past the item's less
    # indented lines, and a renderer shows nothing of the table in it.
    Nested(
        "a reference table in a comment opened in a list item",
        "\n- item\n\n    <!--\n  | Ref | Title | Confirmed |\n  |---|---|---|\n"
        "  | E5 | fifth | yes |\n  -->\n",
        13,
        "HTML comment",
    ),
    # Re-check B's C5: a comment closed on a row's own line; what follows `-->` is no cell.
    Nested(
        "C5 a row whose line closes the comment",
        "\n<!--\n| E5 | fifth | yes | -->\n",
        11,
        "HTML comment",
    ),
    Nested(
        "a row in a comment opened and closed on its line",
        "\n<!-- | E5 | fifth | yes | -->\n",
        10,
        "HTML comment",
    ),
]


@pytest.mark.parametrize("case", _NESTED, ids=[case.name for case in _NESTED])
def test_a_table_or_row_nested_where_a_reader_sees_it_is_a_problem_never_skipped(
    case: Nested, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text(case.tail), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert [
        line
        for line in _starts(result.lines(), f"{reference}:{case.line}:")
        if case.words in line
    ], result.out
    # One cause, one problem; the table at the margin is read as before.
    assert "problems: 1" in result.lines(), result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in result.lines()


@pytest.mark.parametrize(
    "tail",
    [
        "\n> | Path | Why |\n> |---|---|\n> | a.md | x |\n",
        "\n- Sources:\n\n    | Path | Why |\n    |---|---|\n    | a.md | x |\n",
        "\n> quoted text | with a pipe\n",
        "\n> | a | b |\n",
        "\n## Example\n    | Id | Name | Note |\n    |---|---|---|\n    | X1 | x | y |\n",
        "\n<!--\nnotes | with a pipe\n\nmore\n-->\n",
        "\n- Example:\n  ```\n  | Ref | Title | Confirmed |\n  |---|---|---|\n"
        "  | X1 | x | yes |\n  ```\n",
        "\n<div>\nnote\n</div>\n\n```\n| Ref | Title | Confirmed |\n|---|---|---|\n"
        "| X1 | x | yes |\n```\n",
        "\n<pre>\nx\n</pre>\n```\n| Ref | Title | Confirmed |\n|---|---|---|\n"
        "| X1 | x | yes |\n```\n",
        # Re-check F1's control: the fence's content at its own indent, then a side table.
        "\n   ```\n   x\n   ```\n   | Path | Why |\n   |---|---|\n   | a.md | b |\n\nDone.\n",
    ],
    ids=[
        "a quote holding a table of its own",
        "a list item holding a table of its own",
        "a quote holding prose",
        "a quote row of another width",
        "an indented example of its own after a heading",
        "a comment holding prose",
        "a list item's fence holding an example at its own indent",
        "an HTML block, then a fenced example",
        "a pre block closed by its end tag, then a fenced example",
        "a fence at three spaces, then a table of its own",
    ],
)
def test_nested_examples_and_tables_of_their_own_raise_no_false_alarm(
    tail: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    (tmp_path / "reference.md").write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "problems: 0" in result.lines()


def test_indented_code_after_a_heading_is_no_table_and_the_real_one_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Cold read B's S3: an example under the heading, indented, is code (or a list item's
    # content), so the table below is the file's, not "a second table".
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    example = _indented(_TABLE.replace("E1 | first change", "X1 | an example"))
    body = _table(_HEADERS["reference"], _inputs().reference)
    reference.write_text(f"# reference\n{example}\n{body}", encoding="utf-8")
    result = _score(argv, capsys)
    lines = result.lines()
    assert result.code == 1, result.out
    assert [line for line in _starts(lines, f"{reference}:2:") if "list item" in line]
    assert "problems: 1" in lines
    assert not [line for line in lines if "second table" in line], result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in lines


@pytest.mark.parametrize(
    "before",
    ["> a quoted note\n\n", "<!-- a note\nover two lines -->\n\n"],
    ids=["a block quote", "an HTML comment"],
)
def test_a_region_before_the_table_ends_where_a_renderer_ends_it(
    before: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The quote ends at the blank line and the comment at `-->`: the table below is read.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    body = _table(_HEADERS["reference"], _inputs().reference)
    reference.write_text(f"# reference\n\n{before}{body}", encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in result.lines()


@pytest.mark.parametrize(
    ("text", "line", "where"),
    [
        # Cold read B's S2b: the only reference table is in a list item.
        (
            "- Items:\n\n" + _indented(_TABLE),
            3,
            "list item",
        ),
        # Cold read B's S5: the only reference table is in an HTML comment.
        ("# reference\n\n<!--\n\n" + _TABLE + "\n-->\n", 5, "HTML comment"),
        # Re-check B's H20b: the comment opens at four columns in a list item, the table at two.
        (
            "- item\n\n    <!--\n"
            + "".join(f"  {line}\n" for line in _TABLE.splitlines())
            + "\n  -->\n",
            4,
            "HTML comment",
        ),
    ],
    ids=[
        "S2b in a list item",
        "S5 in an HTML comment",
        "H20b in a list item's comment",
    ],
)
def test_a_file_whose_only_table_is_nested_cannot_be_measured(
    text: str,
    line: int,
    where: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(text, encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert [
        found
        for found in _starts(result.lines(), "cannot measure:")
        if f"line {line}" in found and where in found
    ], result.out


_HEADLESS = "| Ref | Title | Confirmed |\n| E5 | fifth | yes |\n"


def test_the_header_with_no_separator_line_after_the_table_is_a_second_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A renderer shows the header and E5's row as text. After the table read, practice-fit's
    # checker calls it a second table (exit 1), once, at its header line.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text(f"\n{_HEADLESS}"), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert [
        line
        for line in _starts(result.lines(), f"{reference}:10:")
        if "second table" in line and "no separator line" in line
    ], result.out
    assert "problems: 1" in result.lines()
    # Its control: a header of its own with no separator line: each line in no table.
    reference.write_text(
        _reference_text("\n| Path | Why | Note |\n| a.md | x | y |\n"), encoding="utf-8"
    )
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert "problems: 2" in result.lines()


@pytest.mark.parametrize(
    "text",
    [
        f"# reference\n\n{_HEADLESS}\n"
        + _table(_HEADERS["reference"], [["E1", "a", "yes"]]),
        f"# reference\n\n{_HEADLESS}",
    ],
    ids=["before the table", "with no table"],
)
def test_the_files_first_header_with_no_separator_line_cannot_be_measured(
    text: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The checker reads the file's first line with the header as its table: with no separator
    # line under it, nothing can be read (exit 2), whatever table follows.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(text, encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert [
        line
        for line in _starts(result.lines(), "cannot measure:")
        if "line 3" in line and "no separator line" in line
    ], result.out
    assert "problems: not checked (an input could not be read)" in result.lines()


@pytest.mark.parametrize(
    "tail",
    ["-x | y | z |\n", "#tag | x | y |\n", "1.5 | x | y |\n", "+1 | x | y |\n"],
    ids=["a dash with no space", "a hash with no space", "a decimal", "a plus sign"],
)
def test_a_line_that_only_looks_like_a_block_start_is_one_more_row(
    tail: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The block starts are the checker's: a heading, a quote, a list item and a thematic break
    # each need a space or the line's end after their marker; these lines start no block.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert _starts(result.lines(), f"{reference}:9:"), result.out
    assert "problems: 1" in result.lines()


@pytest.mark.parametrize(
    ("closer", "code"),
    [("   ```", 0), ("    ```", 2)],
    ids=["three spaces", "four spaces"],
)
def test_a_closing_fence_stands_after_at_most_three_spaces(
    closer: str, code: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Indented four spaces, the closing line is the fence's content and the fence stays open.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    body = reference.read_text(encoding="utf-8")
    reference.write_text(f"```\nexample\n{closer}\n\n{body}", encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == code, result.out
    if code == 0:
        assert "recall over yes: 2 of 3 (missed: E3)" in result.lines()


_SECOND = "| Ref | Title | Confirmed |\n|---|---|---|\n| E5 | fifth | yes |\n"


def _indent_lines(text: str, width: int = 4) -> str:
    return "".join(f"{' ' * width}{line}\n" for line in text.splitlines())


@pytest.mark.parametrize(
    ("tail", "code", "line", "words"),
    [
        # Re-check B's F1 and F1b: a fence opened in a list item ends with the item, at the
        # first line written at the margin; the item's closing fence line then opens a new one.
        (f"\n- Example of the format:\n  ```\n{_SECOND}  ```\n", 2, 15, "never closed"),
        (f"\n- Example of the format:\n  ```\n{_SECOND}```\n", 2, 15, "never closed"),
        (f"\n- Example of the format:\n  ```\n{_SECOND}", 1, 12, "second table"),
        # Re-check B's F2: a backtick line two columns past the item's paragraph ends at the
        # first line indented less than it.
        (
            f"\n- note\n\n    Example:\n      ```\n\n{_indent_lines(_SECOND)}\n      ```\n",
            1,
            15,
            "list item",
        ),
        # A fence-like line inside an HTML block opens no fence.
        (f"\n<div>\n```\n</div>\n\n{_SECOND}\n```\n", 2, 18, "never closed"),
        (f"\n<div>\n```\n</div>\n\n{_SECOND}", 1, 14, "second table"),
        (f"\n<pre>\n```\n</pre>\n\n{_SECOND}", 1, 14, "second table"),
        (
            f"\n- item\n\n    <div>\n    ```\n    </div>\n\n{_indent_lines(_SECOND)}\n    ```\n",
            1,
            16,
            "list item",
        ),
        # In an indented region a fence counts only three columns past the region's least
        # indentation, not its first line's; deeper, the lines are indented code, judged.
        (
            "\n- item\n\n        deep\n\n    text\n\n         ```\n"
            f"{_indent_lines(_SECOND, 9)}         ```\n",
            1,
            17,
            "list item",
        ),
        (
            f"\n- item\n\n    Note:\n\n        ```\n{_indent_lines(_SECOND, 8)}        ```\n",
            1,
            15,
            "list item",
        ),
        # A list item's fence closes three columns past the item's content, five spaces in; a
        # closer counted only from the margin would keep it open over the table below.
        (
            f"\n- Example:\n  ```\n  code\n     ```\n{_indent_lines(_SECOND, 2)}",
            1,
            14,
            "second table",
        ),
    ],
    ids=[
        "F1 a list item's fence, its closer at two spaces",
        "F1b a list item's fence, its closer at the margin",
        "a list item's fence ended by the item, no closer",
        "F2 a backtick line past a list item's paragraph",
        "a backtick line in an HTML block, a fence line after the table",
        "a backtick line in an HTML block",
        "a backtick line in a pre block",
        "a backtick line in an HTML block in a list item",
        "a backtick line past the region's least indentation",
        "a backtick line four columns past the region",
        "a list item's fence closed five spaces in",
    ],
)
def test_a_fence_ends_with_its_container_and_opens_nowhere_a_renderer_opens_none(
    tail: str,
    code: int,
    line: int,
    words: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Each table below renders; none may hide behind a fence-like line. As practice-fit's
    # checker reads them: a fence ends at a line indented less than its opener (its list item
    # ended), and a line in an HTML block opens no fence.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    lines = result.lines()
    assert result.code == code, result.out
    if code == 2:
        assert [
            found
            for found in _starts(lines, "cannot measure:")
            if f"line {line}" in found and words in found
        ], result.out
        return
    assert [
        found for found in _starts(lines, f"{reference}:{line}:") if words in found
    ], result.out
    assert "problems: 1" in lines, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in lines


_UNREAD = "in no table the scorer read"


def _quote_lines(text: str) -> str:
    return "".join(f"> {line}".rstrip() + "\n" for line in text.splitlines())


@pytest.mark.parametrize(
    ("tail", "flagged"),
    [
        # Re-check FX-U3-U6's F1 to F6: a fence the renderer keeps open past a line left of its
        # opener, or a closer-shaped line it counts as content, or a fence after a tag line in a
        # paragraph. A fence-following reading ends or opens it elsewhere, and the renderer's
        # closer then hides the table below; the backstop reads every table line no rule read.
        (f"\n   ```\nx\n   ```\n{_indent_lines(_SECOND, 3)}\nDone.\n", [13, 14, 15]),
        (
            "\n   ```\n   code\n      ```\n   more\n  ```\n"
            f"{_indent_lines(_SECOND, 2)}\nDone.\n",
            [15, 16, 17],
        ),
        (
            f"\nSome text\n<span>\n```\ncode\n\n  ```\n{_indent_lines(_SECOND, 2)}\nDone.\n",
            [16, 17, 18],
        ),
        (
            "\n"
            + _quote_lines(f"  ```\nx\n  ```\n{_indent_lines(_SECOND, 2)}\nDone.\n"),
            [13, 14, 15],
        ),
        (
            "\n- Notes:\n\n     ```\n    x\n     ```\n"
            f"{_indent_lines(_SECOND, 5)}\n    Done.\n",
            [15, 16, 17],
        ),
        (
            "\nSteps:\n\n   ```sh\nuv run check.py\n   ```\n\n"
            f"{_indent_lines(_SECOND, 3)}\nThat is all.\n",
            [16, 17, 18],
        ),
        # F2 with a fenced block after it: the closer-shaped line six spaces in must not close
        # the margin fence the backstop reads, or the next fence would hold the table.
        (
            "\n   ```\n   code\n      ```\n   more\n  ```\n"
            f"{_indent_lines(_SECOND, 2)}\nDone.\n\n```\nmore\n```\n",
            [15, 16, 17],
        ),
        # F1 with the table written without leading pipes: two `|` a line are enough.
        (
            "\n   ```\nx\n   ```\n   Ref | Title | Confirmed\n   --- | --- | ---\n"
            "   E5 | fifth | yes\n\nDone.\n",
            [13, 14, 15],
        ),
    ],
    ids=[
        "F1 content left of a three-space fence",
        "F2 a closer-shaped line six spaces in",
        "F3 a fence after a tag line in a paragraph",
        "F4 F1 in a block quote",
        "F5 F1 in a list item",
        "F6 an unindented command in a step's fence",
        "F2 with a fenced block after it",
        "F1 with a table written without leading pipes",
    ],
)
def test_a_table_line_that_no_rule_read_is_a_problem(
    tail: str,
    flagged: list[int],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    lines = result.lines()
    assert result.code == 1, result.out
    for number in flagged:
        assert [
            found
            for found in _starts(lines, f"{reference}:{number}:")
            if _UNREAD in found
        ], result.out
    assert f"problems: {len(flagged)}" in lines, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in lines


@pytest.mark.parametrize(
    ("tail", "flagged"),
    [
        ("\nThe header is written `| Ref | Title | Confirmed |`.\n", [10]),
        (
            "\n- Example:\n\n    ```\n    | Ref | Title | Confirmed |\n    |---|---|---|\n"
            "    | X1 | x | yes |\n    ```\n",
            [13, 14, 15],
        ),
        (
            "\n> ```\n> | Ref | Title | Confirmed |\n> |---|---|---|\n> | X1 | x | yes |\n"
            "> ```\n",
            [11, 12, 13],
        ),
    ],
    ids=[
        "table pipes in a code span in prose",
        "a fenced example in a list item",
        "a fenced example in a quote",
    ],
)
def test_the_false_alarms_the_backstop_accepts_name_their_lines(
    tail: str,
    flagged: list[int],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Only a fenced block at the margin keeps table lines out of the reading: one in a list item
    # or a quote, and table pipes in prose, are reported, as the price of a backstop that does
    # not trust any container or fence rule. The fix: an example goes in a fence at the margin.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(_reference_text(tail), encoding="utf-8")
    result = _score(argv, capsys)
    lines = result.lines()
    assert result.code == 1, result.out
    prefix = f"{reference}:"
    assert [
        int(found[len(prefix) :].split(":", 1)[0])
        for found in _starts(lines, prefix)
        if _UNREAD in found
    ] == flagged, result.out
    assert f"problems: {len(flagged)}" in lines, result.out


@pytest.mark.parametrize(
    "opener",
    ["<!-->", "<!--->", "<!-- a note -->"],
    ids=["<!-->", "<!--->", "a one-line comment"],
)
def test_a_comment_closed_on_its_opening_line_hides_nothing_after_it(
    opener: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # CommonMark closes a comment on the line that holds `-->`, counted from the opener's own
    # `--`, so `<!-->` and `<!--->` are whole comments; a later one-line comment closes itself.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    body = _table(_HEADERS["reference"], _inputs().reference)
    reference.write_text(
        f"# reference\n\n{opener}\n\n{body}\n<!-- generated -->\n", encoding="utf-8"
    )
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in result.lines()


def test_an_html_comment_never_closed_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Everything after an open comment renders as nothing: E5 would be read by an agent, by
    # no reader of the page, and by the scorer neither.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(
        _reference_text("\n<!--\n| E5 | fifth | yes |\n"), encoding="utf-8"
    )
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert [
        line
        for line in _starts(result.lines(), "cannot measure:")
        if "line 10" in line and "never closed" in line
    ], result.out


# Spaces a reader sees as blank but a renderer does not count as indentation: the no-break
# space, the ideographic space, the line separator and the next-line control.
_UNICODE_SPACES = (0x00A0, 0x3000, 0x2028, 0x0085)


@pytest.mark.parametrize(
    "code", _UNICODE_SPACES, ids=[f"U+{code:04X}" for code in _UNICODE_SPACES]
)
def test_a_unicode_space_before_a_rows_pipe_is_read_and_reported(
    code: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Cold read B's S4, S4b, S4c: the row is read as a reader sees it, and the space named.
    inputs = _inputs()
    argv = _argv(tmp_path, inputs)
    reference = tmp_path / "reference.md"
    text = reference.read_text(encoding="utf-8").replace("| E2 |", chr(code) + "| E2 |")
    reference.write_text(text, encoding="utf-8")
    result = _score(argv, capsys)
    lines = result.lines()
    assert result.code == 1, result.out
    assert [
        line
        for line in _starts(lines, f"{reference}:{_row_line(1)}:")
        if f"U+{code:04X}" in line
    ], result.out
    assert "problems: 1" in lines
    assert "recall over yes: 2 of 3 (missed: E3)" in lines


def test_spaces_before_a_rows_pipe_are_indentation_and_no_problem(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The control of the test above: plain spaces, fewer than four, indent the row.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    text = reference.read_text(encoding="utf-8").replace("| E2 |", "  | E2 |")
    reference.write_text(text, encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "problems: 0" in result.lines()


def test_an_id_holding_a_hidden_character_is_printed_with_it_escaped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Cold read B's S9: printed raw, `E<U+200B>1` reads as E1, an id the reference holds.
    inputs = _inputs()
    _replace(inputs.mapping, 0, ["N1", "E" + chr(0x200B) + "1"])
    result = _score(_argv(tmp_path, inputs), capsys)
    assert result.code == 1, result.out
    assert [line for line in result.lines() if "unknown Ref id E\\u200b1" in line], (
        result.out
    )
    assert chr(0x200B) not in result.out


# --- the judge's reason lines ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reasons", "missing"),
    [
        (["J2: the hook holds no such check", "J3: the cited file has no hook"], "J1"),
        # The planted item's reason decides whether the judge tested the claims at all.
        (["J1: the hook runs the check", "J2: the hook holds no such check"], "J3"),
        (
            ["J1: the hook runs the check", "J2:", "J3: the cited file has no hook"],
            "J2",
        ),
        (
            ["J1: the hook runs the check", "J2:   ", "J3: the cited file has no hook"],
            "J2",
        ),
        # A reason no reader of the rendered file sees is none (re-check B's plants).
        (
            [
                "J1: the hook runs the check",
                "J2: the hook holds no such check",
                "<!--",
                "J3: the cited file has no hook",
                "-->",
            ],
            "J3",
        ),
        (
            [
                "J1: the hook runs the check",
                "J2: the hook holds no such check",
                "```",
                "J3: the cited file has no hook",
                "```",
            ],
            "J3",
        ),
    ],
    ids=[
        "a new-only item",
        "the planted item",
        "an empty reason",
        "a blank reason",
        "a reason inside an HTML comment",
        "a reason inside a fenced block",
    ],
)
def test_a_judged_item_with_no_reason_line_voids_precision(
    reasons: list[str],
    missing: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    inputs = _inputs()
    inputs.reasons = reasons
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert "precision: not computed (missing reasons)" in lines
    assert (
        "two-run bound (rough): not computable (precision cannot be measured)" in lines
    )
    judgments = str(tmp_path / "judgments.md")
    assert [
        line
        for line in _starts(lines, "cannot measure:")
        if judgments in line and f"no reason line for {missing}" in line
    ], result.out
    # Recall and the counts need no judge.
    assert "recall over yes: 2 of 3 (missed: E3)" in lines
    assert "new findings: 5; matched: 3; new-only: 2; judged: 2; unjudged: 0" in lines


def test_reason_lines_above_the_table_are_not_the_judges_reasons(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.reasons = []
    argv = _argv(tmp_path, inputs)
    judgments = tmp_path / "judgments.md"
    above = "".join(f"{line}\n" for line in _reason_lines(inputs.judgments))
    table = _table(_HEADERS["judgments"], inputs.judgments)
    judgments.write_text(f"# judgments\n\n{above}\n{table}", encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert "precision: not computed (missing reasons)" in result.lines()


@pytest.mark.parametrize(
    "form",
    [
        "- {item}: {reason}",
        "1. {item}: {reason}",
        "{item}" + chr(0x200B) + ": {reason}",
        # Markup around the label, or a spaced dash for the colon (both re-checks' plants).
        "**{item}**: {reason}",
        "`{item}`: {reason}",
        "**{item}:** {reason}",
        "{item} - {reason}",
        "- {item} " + chr(0x2014) + " {reason}",
    ],
    ids=[
        "a list item",
        "an ordered item",
        "a hidden character in the label",
        "a bold label",
        "a label in a code span",
        "a bold label and colon",
        "a spaced hyphen",
        "a list item with a spaced em dash",
    ],
)
def test_reason_lines_in_list_form_or_with_a_hidden_character_are_read(
    form: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.reasons = [
        form.format(item=row[0], reason="the cited lines settle it")
        for row in inputs.judgments
    ]
    result = _score(_argv(tmp_path, inputs), capsys)
    assert result.code == 0, result.out
    assert (
        "precision over judged new-only: 1 of 2 (valid of valid+invalid); unsure: 0"
        in result.lines()
    )


def test_an_indented_table_right_after_text_is_no_code_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The control of the test above: with no blank line before it, the indent opens no code.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    example = _indented(_TABLE.replace("E1 | first change", "X1 | an example"))
    body = reference.read_text(encoding="utf-8")
    reference.write_text(f"Example:\n{example}\n{body}", encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert [line for line in result.lines() if "second table" in line], result.out


def test_a_separator_line_of_another_length_is_a_problem(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    text = _reference_text("").replace("|---|---|---|", "|---|---|", 1)
    reference.write_text(text, encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    assert [
        line for line in _starts(result.lines(), f"{reference}:4:") if "2 cells" in line
    ], result.out
    assert "problems: 1" in result.lines()


def test_a_table_without_leading_pipes_alone_is_named_where_it_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    pipeless = "Ref | Title | Confirmed\n--- | --- | ---\nE1 | first change | yes\n"
    reference.write_text(f"# reference\n\n{pipeless}", encoding="utf-8")
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert [
        line
        for line in _starts(result.lines(), "cannot measure:")
        if "line 3" in line and "without leading pipes" in line
    ], result.out


def test_a_separator_line_without_its_leading_pipe_is_named_by_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Re-check B's T6: a renderer shows it as a table; the scorer reads none written so, and
    # names the one line that lacks its pipe rather than calling the whole table pipe-less.
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    reference.write_text(
        "# reference\n\n| Ref | Title | Confirmed |\n---|---|---\n| E1 | first change | yes |\n",
        encoding="utf-8",
    )
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert [
        line
        for line in _starts(result.lines(), "cannot measure:")
        if "separator line 4 has no leading |" in line
    ], result.out


def test_an_error_nobody_foresaw_is_exit_2_never_a_traceback(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(_lines: object) -> None:
        raise RuntimeError("planted")

    # Replaced to prove the guard bites: no input is known to reach an unforeseen error.
    monkeypatch.setattr(scorer, "scan_tables", broken)
    result = _score(_argv(tmp_path, _inputs()), capsys)
    assert result.code == 2, result.out
    assert (
        "cannot measure: the scorer stopped on RuntimeError: planted" in result.lines()
    )


def _write_with_tail(tmp_path: Path, role: str, tail: str) -> int:
    """Write the clean set's file for `role` with `tail` after its table; the line `tail`'s
    first table starts on, when `tail` opens with one blank line."""
    rows = {
        "reference": _inputs().reference,
        "new": _inputs().new,
        "mapping": _inputs().mapping,
        "judgments": _inputs().judgments,
        "key": _inputs().key,
    }[role]
    # The judge's reason lines go last, so the line returned stays where the tail starts.
    reasons = _below(_reason_lines(rows)) if role == "judgments" else ""
    path = tmp_path / f"{role}.md"
    path.write_text(
        f"# {role}\n\n{_table(_HEADERS[role], rows)}{tail}{reasons}", encoding="utf-8"
    )
    return _row_line(len(rows)) + 1


# Tables of their own that share at most half of a two-column header's columns: the reasons
# tables a matcher or a judge may write. Not near misses.
_OWN_TABLES = [
    ("mapping", "\n| New | Why |\n|---|---|\n| N1 | the same check, same place |\n"),
    (
        "judgments",
        "\n| Item | Reason |\n|---|---|\n| J1 | the hook holds the check |\n",
    ),
    ("new", "\n| New | Source |\n|---|---|\n| N1 | plan.md |\n"),
    ("key", "\n| Item | Note |\n|---|---|\n| J1 | shuffled |\n"),
]


@pytest.mark.parametrize(
    ("role", "tail"), _OWN_TABLES, ids=[role for role, _ in _OWN_TABLES]
)
def test_a_table_sharing_half_of_a_two_column_header_is_a_table_of_its_own(
    role: str, tail: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    _write_with_tail(tmp_path, role, tail)
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "problems: 0" in result.lines()


# Two-column near misses: every expected column is there, once markup, case and order are set
# aside, so the rows below may be rows of the file's own table.
_TWO_COLUMN_NEAR_MISSES = [
    ("mapping", "\n| Ref | New |\n|---|---|\n| E3 | N9 |\n"),
    ("judgments", "\n| **Item** | **Verdict** |\n|---|---|\n| J9 | valid |\n"),
    ("key", "\n| <b>Item</b> | <b>New</b> |\n|---|---|\n| J9 | N9 |\n"),
    ("new", "\n| New | Title | Why |\n|---|---|---|\n| N9 | ninth | x |\n"),
    # An entity a reader sees as nothing (a soft hyphen) inside a column's word.
    ("mapping", "\n| New | R&shy;ef |\n|---|---|\n| N9 | E9 |\n"),
]


@pytest.mark.parametrize(
    ("role", "tail"),
    _TWO_COLUMN_NEAR_MISSES,
    ids=[role for role, _ in _TWO_COLUMN_NEAR_MISSES],
)
def test_a_two_column_near_miss_holds_every_expected_column(
    role: str, tail: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    line = _write_with_tail(tmp_path, role, tail)
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    prefix = f"{tmp_path / f'{role}.md'}:{line}:"
    assert [
        found
        for found in _starts(result.lines(), prefix)
        if f"close to the {role} header" in found
    ], result.out
    assert "problems: 1" in result.lines()


@pytest.mark.parametrize("ending", ["\r\n", "\r", "mixed"])
def test_cr_lf_and_a_lone_cr_each_end_a_line(
    ending: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.reference, 3, ["E4", "fourth change", "maybe"])
    argv = _argv(tmp_path, inputs)
    reference = tmp_path / "reference.md"
    lines = reference.read_text(encoding="utf-8").split("\n")[:-1]
    endings = ["\r\n", "\r"] if ending == "mixed" else [ending]
    joined = "".join(
        line + endings[number % len(endings)] for number, line in enumerate(lines)
    )
    reference.write_bytes(joined.encode("utf-8"))
    result = _score(argv, capsys)
    assert result.code == 1, result.out
    prefix = f"{reference}:{_row_line(3)}:"
    assert [line for line in _starts(result.lines(), prefix) if "maybe" in line]
    assert f"read: reference {reference}: 8 lines, 4 rows" in result.err.splitlines()


def test_a_problem_line_matches_grep_even_with_a_unicode_line_separator_in_a_cell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.reference, 0, ["E1", "first\u2028change", "yes"])
    _replace(inputs.reference, 3, ["E4", "fourth change", "maybe"])
    result = _score(_argv(tmp_path, inputs), capsys)
    assert result.code == 1, result.out
    prefix = f"{tmp_path / 'reference.md'}:{_row_line(3)}:"
    assert [line for line in _starts(result.lines(), prefix) if "maybe" in line]


# --- cannot measure: exit 2, never a pass -------------------------------------------------------


def test_zero_reference_items_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.reference = []
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert [line for line in _starts(lines, "cannot measure:") if "0 items" in line]
    assert "recall over yes: not computable (0 items marked yes)" in lines
    assert _starts(lines, "new findings: 5;")


def test_a_reference_list_of_rejected_items_only_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.reference = [[ref, title, "rejected"] for ref, title, _ in inputs.reference]
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert "recall over yes and no: not computable (0 items marked yes or no)" in lines
    assert "rejected items matched: 3 of 4 (E1, E2, E4)" in lines


def test_judgments_with_no_control_row_in_the_key_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _drop(inputs.key, 2)
    _drop(inputs.judgments, 2)
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert "control: missing (no CONTROL row in the key)" in lines
    assert _starts(lines, "precision: cannot be measured")
    assert "recall over yes: 2 of 3 (missed: E3)" in lines
    assert "recall over yes and no: 3 of 4 (missed: E3)" in lines


def test_a_control_left_unjudged_cannot_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _drop(inputs.judgments, 2)
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert "control: not judged" in lines
    assert _starts(lines, "precision: cannot be measured")


@dataclass(frozen=True)
class Unreadable:
    name: str
    spoil: Callable[[Path], object]


_UNREADABLE: list[Unreadable] = [
    Unreadable("missing file", lambda path: path.unlink()),
    Unreadable(
        "not UTF-8",
        lambda path: path.write_bytes(
            _TABLE.replace("first", "caf\xe9").encode("latin-1")
        ),
    ),
    Unreadable(
        "wrong header",
        lambda path: path.write_text(
            _TABLE.replace("| Title |", "| Name |"), encoding="utf-8"
        ),
    ),
    Unreadable(
        "the only table inside a fence",
        lambda path: path.write_text(f"```\n{_TABLE}```\n", encoding="utf-8"),
    ),
]


@pytest.mark.parametrize("case", _UNREADABLE, ids=[case.name for case in _UNREADABLE])
def test_an_input_that_cannot_be_read_is_never_a_pass(
    case: Unreadable, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    case.spoil(reference)
    result = _score(argv, capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert [
        line for line in _starts(lines, "cannot measure:") if str(reference) in line
    ]
    assert "problems: not checked (an input could not be read)" in lines


def _symlink_loop(tmp_path: Path) -> str:
    loop = tmp_path / "loop.md"
    try:
        loop.symlink_to(loop)
    except OSError:
        # A host that refuses symlinks (Windows without the right) cannot make the loop.
        pytest.skip("this host cannot make a symlink")
    return str(loop)


def _name_too_long(tmp_path: Path) -> str:
    return str(tmp_path / ("n" * 4096))


def _a_folder(tmp_path: Path) -> str:
    return str(tmp_path)


def _a_nul_in_the_path(tmp_path: Path) -> str:
    return str(tmp_path / "nul\x00byte.md")


@pytest.mark.parametrize(
    "make",
    [_symlink_loop, _name_too_long, _a_folder, _a_nul_in_the_path],
    ids=["symlink loop", "name too long", "a folder", "a NUL in the path"],
)
def test_a_path_that_cannot_be_opened_is_exit_2_not_a_crash(
    make: Callable[[Path], str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    argv[argv.index("--reference") + 1] = make(tmp_path)
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert _starts(result.lines(), "cannot measure:")


@pytest.mark.parametrize(
    "option", ["--reference", "--new", "--mapping", "--judgments", "--key"]
)
def test_a_relative_path_is_cannot_measure_since_the_printed_line_runs_in_the_skill(
    option: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The printed line moves into the skill's folder first, where a relative name is another
    # file or none. The file is really there under the working directory, so the refusal is the
    # path's form and not a missing file.
    argv = _argv(tmp_path, _inputs())
    absolute = Path(argv[argv.index(option) + 1])
    argv[argv.index(option) + 1] = absolute.name
    monkeypatch.chdir(tmp_path)  # process state the relative name is read against
    assert (Path.cwd() / absolute.name).is_file()

    result = _score(argv, capsys)

    assert result.code == 2, result.out
    refusal = _starts(result.lines(), "cannot measure:")
    assert len(refusal) == 1, result.out
    assert "absolute" in refusal[0] and option in refusal[0], refusal
    assert not _starts(result.lines(), "recall"), result.out
    assert not result.err, result.err
    # The same set with every path whole is the negative: it scores clean.
    assert _score(_argv(tmp_path, _inputs()), capsys).code == 0


@pytest.mark.parametrize("name", [".", "", "~/reference.md"])
def test_a_dot_an_empty_name_and_a_home_shorthand_are_relative_too(
    name: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    argv = _argv(tmp_path, _inputs())
    argv[argv.index("--new") + 1] = name
    monkeypatch.chdir(tmp_path)
    result = _score(argv, capsys)
    assert result.code == 2, result.out
    assert any(
        "absolute" in line for line in _starts(result.lines(), "cannot measure:")
    )


@pytest.mark.parametrize("role", ["judgments", "key"])
def test_an_unreadable_judgments_or_key_file_still_prints_recall(
    role: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    (tmp_path / f"{role}.md").unlink()
    result = _score(argv, capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in lines
    assert "recall over yes and no: 3 of 4 (missed: E3)" in lines
    assert _starts(lines, "precision: cannot be measured")
    assert (
        "two-run bound (rough): not computable (precision cannot be measured)" in lines
    )
    assert "problems: 0" in lines


@pytest.mark.parametrize("dropped", ["--key", "--judgments"])
def test_judgments_and_key_go_together(
    dropped: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    at = argv.index(dropped)
    del argv[at : at + 2]
    with pytest.raises(SystemExit) as stopped:
        scorer.main(argv)
    assert stopped.value.code == 2
    assert "--judgments" in capsys.readouterr().err


def test_cannot_measure_takes_precedence_over_problems(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.reference.append(["E1", "again", "yes"])
    _replace(inputs.judgments, 2, ["J3", "valid"])
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 2, result.out
    assert "problems: 1" in lines
    assert _starts(lines, "cannot measure:")


# --- the figures in other shapes ----------------------------------------------------------------


def test_without_judgments_the_other_figures_are_printed_and_it_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.with_judging = False
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "new findings: 5; matched: 3; new-only: 2; judged: 0; unjudged: 2" in lines
    assert "precision: not judged (no --judgments and --key given)" in lines
    assert "control: not run (no judgments)" in lines
    assert "two-run bound (rough): not computable (no judgments)" in lines


def test_the_bound_is_not_computable_when_no_reference_item_is_matched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.mapping = [[new, "-"] for new, _ in inputs.mapping]
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "recall over yes: 0 of 3 (missed: E1, E2, E3)" in lines
    assert "two-run bound (rough): not computable (0 reference items matched)" in lines


def test_no_reference_item_matched_and_no_judgments_still_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    inputs.mapping = [[new, "-"] for new, _ in inputs.mapping]
    inputs.with_judging = False
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "recall over yes: 0 of 3 (missed: E1, E2, E3)" in lines
    assert "two-run bound (rough): not computable (no judgments)" in lines


def test_one_finding_may_cover_several_items_and_several_findings_one_item(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.mapping, 0, ["N1", "E1, E3"])
    _replace(inputs.mapping, 1, ["N2", "E1"])
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "recall over yes: 2 of 3 (missed: E2)" in lines
    assert "recall over yes and no: 3 of 4 (missed: E2)" in lines
    assert "new findings: 5; matched: 3; new-only: 2; judged: 2; unjudged: 0" in lines


def test_matched_rejected_items_are_counted_apart_from_recall(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.reference, 3, ["E4", "fourth change", "rejected"])  # N3 covers it
    result = _score(_argv(tmp_path, inputs), capsys)
    lines = result.lines()
    assert result.code == 0, result.out
    assert "rejected items matched: 1 of 1 (E4)" in lines
    assert "recall over yes: 2 of 3 (missed: E3)" in lines
    assert "recall over yes and no: 2 of 3 (missed: E3)" in lines
    # n1 = 3 and m = 2 leave the rejected item out; 9/2 rounds half up.
    assert "two-run bound (rough): n1 x n2 / m = 3 x 3 / 2 = 9/2, about 5" in lines


def test_a_fenced_example_table_beside_the_real_one_is_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _argv(tmp_path, _inputs())
    reference = tmp_path / "reference.md"
    example = _TABLE.replace("E1 | first change", "X1 | an example")
    reference.write_text(
        f"```\n{example}```\n\n{reference.read_text(encoding='utf-8')}",
        encoding="utf-8",
    )
    result = _score(argv, capsys)
    assert result.code == 0, result.out
    assert "recall over yes: 2 of 3 (missed: E3)" in result.lines()
    # The fence, its 3-line table and the closing fence, a blank line, then the 8 lines.
    assert f"read: reference {reference}: 14 lines, 4 rows" in result.err.splitlines()


def test_an_escaped_pipe_in_a_title_stays_in_its_cell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = _inputs()
    _replace(inputs.reference, 0, ["E1", r"first \| change", "yes"])
    result = _score(_argv(tmp_path, inputs), capsys)
    assert result.code == 0, result.out
    assert "problems: 0" in result.lines()


# --- portability: the standard library only, and no program started ------------------------------

# An allow-list, not a deny-list: a module that can start a program by a path the list did not
# foresee (os, importlib, multiprocessing, pty, asyncio, webbrowser, ...) is simply not on it.
_ALLOWED_MODULES = frozenset(
    {
        "__future__",
        "argparse",
        "html",
        "io",
        "re",
        "sys",
        "unicodedata",
        "collections",
        "dataclasses",
        "pathlib",
    }
)
_DYNAMIC_CALLS = frozenset({"__import__", "exec", "eval", "compile"})


def _foreign_uses(source: str) -> list[str]:
    """Imports outside the allow-list, and calls that import or run code by name, in `source`;
    a relative import is the script's own and is not read."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules = [node.module]
        found += [
            f"import {module}"
            for module in modules
            if module.split(".")[0] not in _ALLOWED_MODULES
        ]
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _DYNAMIC_CALLS
        ):
            found.append(f"{node.func.id}()")
    return found


@pytest.mark.parametrize(
    "planted",
    [
        "import subprocess",
        "from subprocess import run",
        "import yaml",
        "import os\nos.system('x')",
        "from os import popen",
        "import os\nos.startfile('x')",
        "import os\nos.posix_spawn('x', [], {})",
        "import importlib\nimportlib.import_module('subprocess')",
        "__import__('subprocess')",
        "import multiprocessing",
        "import pty\npty.spawn('x')",
        "import asyncio\nasyncio.create_subprocess_exec('x')",
        "import webbrowser\nwebbrowser.open('x')",
    ],
)
def test_the_portability_scan_reports_each_plant(planted: str) -> None:
    assert _foreign_uses(planted), planted


def test_the_allow_list_holds_only_standard_library_modules() -> None:
    assert not _ALLOWED_MODULES - sys.stdlib_module_names - {"__future__"}


def test_the_scorer_imports_only_the_standard_library_and_starts_no_program() -> None:
    source = (_SCRIPTS / "score_rescan.py").read_text(encoding="utf-8")
    imported = [
        node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Import)
    ]
    assert imported, "the scan read no import, so it saw nothing"
    assert _foreign_uses(source) == []


# --- the scripts' own text: no character a reader does not see ----------------------------------

# A backslash-u escape typed into an editing tool can reach the file as the character itself, so
# a test that plants a zero-width space would carry one, unseen, into the shipped file. The
# scripts write such characters as escapes or with chr(), and this guard holds them to it.
_HIDDEN_CATEGORIES = frozenset(
    {"Cc", "Cf", "Co", "Cs", "Cn", "Zl", "Zp", "Zs", "Mn", "Me"}
)
_BLANK_CODES = frozenset({0x115F, 0x1160, 0x3164, 0xFFA0, 0x2800})


def _hidden_characters(text: str) -> list[str]:
    """The characters a reader does not see, written literally in `text`."""
    return [
        f"U+{ord(char):04X}"
        for char in text
        if char not in " \n\t"
        and (
            unicodedata.category(char) in _HIDDEN_CATEGORIES
            or ord(char) in _BLANK_CODES
        )
    ]


@pytest.mark.parametrize(
    "code", [0x200B, 0x2028, 0x0085, 0xFE0F, 0x3164, 0x00AD, 0x2800, 0xE0100]
)
def test_the_hidden_character_guard_fires_at_each_plant(code: int) -> None:
    plant = 'BLANK = "' + chr(code) + '"\n'
    assert _hidden_characters(plant) == [f"U+{code:04X}"]


def test_the_scripts_hold_no_hidden_character() -> None:
    names = sorted(path.name for path in _SCRIPTS.glob("*.py"))
    assert {"score_rescan.py", "test_score_rescan.py"} <= set(names), names
    for name in names:
        text = (_SCRIPTS / name).read_text(encoding="utf-8")
        assert _hidden_characters(text) == [], name


# --- an interpreter older than 3.11 stops before anything it would read differently -------------

# What runs the script with `sys.version_info` set to 3.10: the simulated older interpreter, for a
# machine that has none (replacing process state to simulate a missing tool).
_AS_310 = (
    "import collections, runpy, sys\n"
    "Version = collections.namedtuple('Version', 'major minor micro releaselevel serial')\n"
    "sys.version_info = Version(3, int(sys.argv[2]), 0, 'final', 0)\n"
    "script = sys.argv[1]\n"
    "sys.argv = [script, '--help']\n"
    "runpy.run_path(script, run_name='__main__')\n"
)
_STOPPED_SCRIPT = Path(__file__).resolve().parent / "score_rescan.py"
_TOO_OLD = "stopped: Python 3.11 or later is needed\n"
# The macOS Command Line Tools' interpreter (3.9), where they are installed.
_TOOLS_PYTHON = Path("/Library/Developer/CommandLineTools/usr/bin/python3")


def _older_pythons() -> list[str]:
    """Interpreters older than 3.11 on this machine: the Command Line Tools' and any `python3.7`
    to `python3.10` on PATH, each asked for its version."""
    found = [shutil.which(f"python3.{minor}") for minor in range(7, 11)]
    found.append(str(_TOOLS_PYTHON) if _TOOLS_PYTHON.is_file() else None)
    older: list[str] = []
    for python in dict.fromkeys(path for path in found if path):
        asked = subprocess.run(
            [python, "-I", "-S", "-c", "import sys; print(sys.version_info[:2] < (3, 11))"],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        if asked.stdout.strip() == "True":
            older.append(python)
    return older


def test_an_older_interpreter_stops_with_exit_2_before_the_script_runs() -> None:
    for minor, stopped in ((10, True), (11, False)):
        done = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", _AS_310, str(_STOPPED_SCRIPT), str(minor)],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        if stopped:
            assert (done.returncode, done.stdout, done.stderr) == (2, "", _TOO_OLD)
        else:  # the control: 3.11 goes past the stop to the usage text
            assert done.returncode == 0 and "usage:" in done.stdout, done.stderr


def test_a_real_older_interpreter_stops_with_exit_2() -> None:
    older = _older_pythons()
    if not older:
        pytest.skip("no interpreter older than 3.11 on this machine")
    for python in older:
        done = subprocess.run(
            [python, "-I", "-S", "-B", str(_STOPPED_SCRIPT), "--help"],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        assert (done.returncode, done.stdout, done.stderr) == (2, "", _TOO_OLD), python


@pytest.mark.parametrize(
    "option", ["--reference", "--new", "--mapping", "--judgments", "--key"]
)
def test_an_option_given_twice_is_refused(
    option: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """argparse would keep the last value silently: the run would score the second file
    and say nothing about the first."""
    argv = _argv(tmp_path, _inputs())
    with pytest.raises(SystemExit) as stopped:
        scorer.main([option, str(tmp_path / "earlier.md"), *argv])
    captured = capsys.readouterr()
    assert (stopped.value.code, captured.out) == (2, "")
    assert f"{option} is given twice" in captured.err
