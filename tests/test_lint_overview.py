"""`lint overview FILE`: the rows of a spec overview whose cells are not as many as the header's, and
the rows that are in no table.

Real files in a temporary folder, the real CLI. A case reads the lines it planted, the two
counts, the exit code and the last line's verdict, never a sentence.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from lemmi_ai_kit import checks
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root

OK, BROKEN, NOT_CHECKED = "OVERVIEW OK", "OVERVIEW BROKEN", "OVERVIEW NOT CHECKED"
QUESTIONS = [
    "| Id | Question | Who answers | Blocks | Gate | Answer |",
    "| --- | --- | --- | --- | --- | --- |",
]
ANSWERED = "| Q-01 | Which? | the owner | T1 | implementation | option A, 2026-12-09 |"
# The answer was typed after the empty cell: seven cells, and a page shows the first six.
DOUBLED = "| Q-02 | Which? | the owner | T1 | implementation || option B, 2026-12-09 |"


def run(
    root: Path, capsys: pytest.CaptureFixture[str], lines: list[str], *extra: str
) -> tuple[int, list[str]]:
    (root / "overview.md").write_bytes(("\n".join(lines) + "\n").encode())
    code = main(["lint", "overview", "overview.md", "--project", str(root), *extra])
    return code, capsys.readouterr().out.splitlines()


def noted(lines: list[str]) -> list[tuple[int, int, int]]:
    """Each reported row: its line, its cells and its header's."""
    found = (
        re.match(r"overview\.md:(\d+): NOTE: (\d+) cell\(s\), its header (\d+)", line)
        for line in lines
    )
    return [(int(m[1]), int(m[2]), int(m[3])) for m in found if m]


@pytest.mark.parametrize(
    ("lines", "rows"),
    [
        pytest.param([*QUESTIONS, ANSWERED, DOUBLED], [(4, 7, 6)], id="doubled-pipe"),
        pytest.param(
            ["| A | B |", "|---|---|", "| 1 | `x|y` |"], [(3, 3, 2)], id="pipe-in-code"
        ),
        pytest.param(["| A | B |", "|---|---|", "| 1 |"], [(3, 1, 2)], id="too-few"),
        pytest.param(
            ["| A | B |", "|---|", "| 1 | 2 |"], [(2, 1, 2)], id="delimiter-row"
        ),
        pytest.param(
            [*QUESTIONS, ANSWERED, "", "| A | B |", "|---|---|", "| 1 | 2 | 3 |"],
            [(7, 3, 2)],
            id="second-table",
        ),
        pytest.param(
            ["A | B", "---|---", "1 | 2 | 3"], [(3, 3, 2)], id="no-outer-pipes"
        ),
        # A page takes a line without a pipe right under a row for one more row.
        pytest.param(
            [*QUESTIONS, ANSWERED, "of the owner", DOUBLED],
            [(4, 1, 6), (5, 7, 6)],
            id="below-a-wrapped-line",
        ),
        # The second header is a row of the first table there, so its rows are counted once.
        pytest.param(
            [*QUESTIONS, "of the owner", *QUESTIONS, DOUBLED],
            [(3, 1, 6), (6, 7, 6)],
            id="a-header-below-a-wrapped-line",
        ),
    ],
)
def test_a_row_with_another_number_of_cells_is_named_and_fails_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    lines: list[str],
    rows: list[tuple[int, int, int]],
) -> None:
    code, out = run(tmp_path, capsys, lines)
    assert noted(out) == rows, out
    assert code == 0 and out[-1].startswith(BROKEN), out


def loose(lines: list[str]) -> list[tuple[int, int]]:
    """Each run of lines in no table that is reported: its first line, and how many lines it has."""
    found = (
        re.match(r"overview\.md:(\d+): NOTE: (\d+) line\(s\) in no table", line)
        for line in lines
    )
    return [(int(m[1]), int(m[2])) for m in found if m]


@pytest.mark.parametrize(
    ("lines", "runs", "rows"),
    [
        pytest.param(
            [*QUESTIONS, ANSWERED, "", DOUBLED], [(5, 1)], [], id="below-a-blank-line"
        ),
        pytest.param(
            [*QUESTIONS, ANSWERED, "", QUESTIONS[0], ANSWERED, DOUBLED],
            [(5, 3)],
            [],
            id="no-delimiter-row",
        ),
        pytest.param(
            [*QUESTIONS, "<!-- a note -->", ANSWERED, "", "   " + DOUBLED],
            [(4, 1), (6, 1)],
            [],
            id="below-a-comment-and-indented",
        ),
        pytest.param(
            ["| Questions |", *QUESTIONS, DOUBLED],
            [(1, 1)],
            [(4, 7, 6)],
            id="right-above-the-header",
        ),
        pytest.param(
            [DOUBLED, "", *QUESTIONS, DOUBLED, "", DOUBLED],
            [(1, 1), (7, 1)],
            [(5, 7, 6)],
            id="around-a-table",
        ),
    ],
)
def test_a_line_that_starts_with_a_pipe_in_no_table_is_named(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    lines: list[str],
    runs: list[tuple[int, int]],
    rows: list[tuple[int, int, int]],
) -> None:
    """A page shows it as text, and an answer in it is no answer of a table. The findings stand in the
    order of their lines."""
    code, out = run(tmp_path, capsys, lines)
    assert (loose(out), noted(out)) == (runs, rows), out
    assert code == 0 and out[-1].startswith(f"{BROKEN}: {len(runs + rows)} "), out
    numbers = [int(line.split(":")[1]) for line in out[:-1]]
    assert numbers == sorted(numbers), out


@pytest.mark.parametrize(
    ("comment", "line"),
    [
        pytest.param(["<!-- later", ""], 5, id="never-closed"),
        # The arrow closes the comment, so the block's closing fence opens one, down to the end.
        pytest.param(
            ["<!--", "```mermaid", "a --> b", "```", "-->"], 8, id="closed-by-an-arrow"
        ),
    ],
)
def test_a_comment_that_hides_the_lines_below_it_is_not_read_past(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], comment: list[str], line: int
) -> None:
    """A page shows none of the tables there."""
    lines = [*QUESTIONS, ANSWERED, "", *comment, "", *QUESTIONS, ANSWERED]
    code, out = run(tmp_path, capsys, lines)
    assert code == 2 and len(out) == 1, out
    assert out[0].startswith(f"{NOT_CHECKED}: overview.md:{line}: "), out


@pytest.mark.parametrize(
    "lines",
    [
        pytest.param([*QUESTIONS, ANSWERED], id="answered"),
        pytest.param(
            [*QUESTIONS, "| Q-01 | Which? | the owner | T1 | spec | |"], id="open"
        ),
        pytest.param(["| A | B |", "|---|---|", r"| 1 | `x\|y` |"], id="escaped-pipe"),
        pytest.param(
            [*QUESTIONS, ANSWERED, "", "```", *QUESTIONS, DOUBLED, "```"], id="fenced"
        ),
        pytest.param(
            [*QUESTIONS, ANSWERED, "", "<!--", *QUESTIONS, DOUBLED, "", DOUBLED, "-->"],
            id="commented-out",
        ),
        pytest.param(
            [*QUESTIONS, ANSWERED, "<!-- old:", DOUBLED, "| x --> | y |"],
            id="commented-out-right-below",
        ),
        pytest.param(
            [*QUESTIONS, ANSWERED, "", "```", "<!--", "```", "", *QUESTIONS, ANSWERED],
            id="comment-in-code",
        ),
        pytest.param(
            [*QUESTIONS, ANSWERED, "", "The shell reads `a || b`."], id="prose"
        ),
        pytest.param([*QUESTIONS, ANSWERED, "## Next"], id="heading-right-below"),
        pytest.param([*QUESTIONS, ANSWERED, "- a point"], id="list-right-below"),
        pytest.param(
            [*QUESTIONS, ANSWERED, "<!-- a note -->"], id="comment-right-below"
        ),
        pytest.param(
            [*QUESTIONS, ANSWERED, "", "   <!--", *QUESTIONS, DOUBLED, "-->"],
            id="commented-out-behind-three-spaces",
        ),
        # Four spaces make it a block of code, as a page shows it, and no comment.
        pytest.param(
            [*QUESTIONS, ANSWERED, "", "    <!--", "", *QUESTIONS, ANSWERED],
            id="comment-in-indented-code",
        ),
        pytest.param(
            [*QUESTIONS, ANSWERED, "", "    " + DOUBLED, "", "\t" + DOUBLED],
            id="row-in-indented-code",
        ),
        pytest.param([*QUESTIONS, ANSWERED, "---"], id="rule-right-below"),
        pytest.param([*QUESTIONS, ANSWERED, "> a quote"], id="quote-right-below"),
        pytest.param([*QUESTIONS, ANSWERED, "1. a step"], id="number-right-below"),
        pytest.param(
            [*QUESTIONS, ANSWERED, "```", "a | b", "```"], id="fence-right-below"
        ),
    ],
)
def test_a_sound_table_is_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], lines: list[str]
) -> None:
    code, out = run(tmp_path, capsys, lines)
    assert code == 0 and len(out) == 1 and out[0].startswith(OK), out


def test_the_shipped_template_is_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    template = assets_root() / "ai" / "templates" / "overview.md"
    text = template.read_text(encoding="utf-8")
    code, out = run(tmp_path, capsys, text.splitlines())
    assert code == 0 and out[-1].startswith(OK), out
    # One example row in each of its five tables, so the clean verdict read something.
    assert "5 row(s) in 5 table(s)" in out[-1], out


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(None, id="absent"),
        pytest.param(b"\xff\xfe|\x00", id="not-utf-8"),
        pytest.param(b"# Overview\n\nNo table here.\n", id="no-table"),
        pytest.param(b"| A | B |\n\n|---|---|\n| 1 | 2 | 3 |\n", id="broken-table"),
        pytest.param(b"```\n| A |\n|---|\n| 1 | 2 |\n", id="open-fence"),
    ],
)
def test_a_file_it_did_not_read_is_never_a_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], data: bytes | None
) -> None:
    if data is not None:
        (tmp_path / "overview.md").write_bytes(data)
    code = main(["lint", "overview", "overview.md", "--project", str(tmp_path)])
    out = capsys.readouterr().out.splitlines()
    assert code == 2 and out[-1].startswith(NOT_CHECKED), out
    assert "overview.md" in out[-1] and str(tmp_path) not in out[-1], out


def test_a_folder_is_not_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "spec").mkdir()
    code = main(["lint", "overview", "spec", "--project", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 2 and out.startswith(NOT_CHECKED), out


def test_it_needs_a_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["lint", "overview", "--project", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 2 and out.startswith("error: ") and "FILE" in out, out


@pytest.mark.parametrize(
    "extra",
    [
        ["--since", "2026-01-01"],
        ["--list-entries"],
        ["--resolve-anchors"],
        ["--list-commands"],
        ["--check-digests"],
        ["--print-digest", "overview.md"],
        ["--strict"],
        ["--no-attribution"],
    ],
)
def test_an_option_of_another_target_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    code, out = run(tmp_path, capsys, [*QUESTIONS, DOUBLED], *extra)
    assert code == 2 and len(out) == 1, out
    assert out[0].startswith("error: ") and extra[0] in out[0], out


def test_lint_all_does_not_read_an_overview(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """CODEX_HOME is an input the instructions target reads; it is set so the run stays off
    the developer machine's global file."""
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "none"))
    (tmp_path / "AGENTS.md").write_text("# AGENTS.md\n", encoding="utf-8")
    spec = tmp_path / ".specs" / "some-task"
    spec.mkdir(parents=True)
    (spec / "overview.md").write_bytes(b"\xff\xfe")
    assert main(["lint", "all", "--project", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "LINT PASSED" in out and "overview" not in out.lower(), out
    assert "overview" not in checks.LINT_TARGETS
