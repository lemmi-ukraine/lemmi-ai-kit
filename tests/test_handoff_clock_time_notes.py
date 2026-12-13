"""A clock time in a hand-off note with no derivation beside it draws a note.

The rule "take a clock time from `date` or a file's mtime, never from a sense of elapsed time" was
written as prose, and a time typed from memory is among the items most often found wrong in a
hand-off later. The seam is `lint handoffs`, as for a count: a line of a note, outside code fences and HTML
comments, that holds a clock time (`H:MM` or `HH:MM`, standing as a token of its own) and no
backtick span draws one NOTE that quotes the time. A note is printed and never fails the run.

What each test holds: a time with no span draws one note on its line, and the same line with a span
draws none; each line the note leaves alone (a `Written:` line wherever it stands, the `Lessons:`
line, the Orchestrator summary, a fenced line, a comment) and each number pair that is part of a
larger token stays quiet; the times at the edges of the range fire; the exit code is the one it was
without the note; the directory run and the file run print the same one note; the shipped template
and stub draw none; and long lines built to make a scan backtrack are read in linear time.

WHAT KEEPS IT HONEST. Every quiet line sits in a note that also holds a line that fires, so a quiet
result is the rule's and not a check that never ran; each base note is asserted clean, so a plant
is what draws a note; and each plant made by replacing text is asserted to have changed the note.
"""

import time
from pathlib import Path

import pytest

from lemmi_ai_kit import checks
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root

_WORDS = "clock time without its derivation"

# A conforming note with no time in it. Status is its last section, so a test appends its lines to
# the end and a line's number is found in the text it built, never typed.
_BASE = """# Hand-off

## Scope
The one slice. Not the rest.

## Durable anchors
- branch `feature/thing`

## Preconditions
- `git status --short` -> clean tree

## Verification
- `pytest -q` -> 0 failed

## Status
in-progress. The second half is not done.
"""

# Made up in the shape of a session id; never a real one.
_WRITER = "11111111-2222-4333-8444-555555555555"
_WRITTEN = f"Written: 2026-12-10 09:28 by {_WRITER}"

# A conforming v3 note: its ledger's `Written:` line carries a time, as the contract asks.
_V3 = f"""<!-- handoff-contract: v3 -->
# Hand-off: example-task

Task: example-task
Sessions: {_WRITER}
{_WRITTEN}
Lessons: none
Delegation: none, because judgment is the work
Safe to close: no - pytest still running

## Scope
The one slice. Not the rest.

## Durable anchors
- branch `feature/thing`

## Preconditions
- `git status --short` -> clean tree

## Verification
- `pytest -q` -> 0 failed

## Status
in-progress. The second half is not done.

## Continue
Paste into a new session: `Read the note and follow it.`
Next step: one sentence.

## Orchestrator summary
Done: one thing. Open: one thing.
"""

# The line every quiet line sits beside: it fires wherever it is put in Status.
_FIRING = "The owner answered at 09:28."


def _with(*lines: str) -> str:
    return _BASE + "\n".join(lines) + "\n"


def _in_v3_status(base: str, *lines: str) -> str:
    """`base`, a v3 note, with `lines` added at the end of its `## Status`."""
    planted = base.replace(
        "\n## Continue\n", "\n" + "\n".join(lines) + "\n\n## Continue\n"
    )
    assert planted != base, "the plant must land in Status"
    return planted


def _findings(text: str) -> list[checks.LintFinding]:
    return checks.lint_handoff(text, "h.md")


def _time_note_lines(text: str) -> list[int]:
    return [f.line for f in _findings(text) if _WORDS in f.message]


def _line_of(text: str, line: str) -> int:
    """The number of the first line of `text` that is exactly `line`."""
    return text.splitlines().index(line) + 1


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _assert_one_note(text: str, line: str, clock: str) -> None:
    """`text` draws exactly one finding: a time note on `line` that quotes `clock`."""
    found = _findings(text)
    assert len(found) == 1, found
    assert found[0].note, "a time with no derivation must never fail the run"
    assert found[0].line == _line_of(text, line)
    assert _WORDS in found[0].message
    assert f"'{clock}'" in found[0].message, found[0].message


# --- the base notes, and the note itself --------------------------------------------------------


def test_the_base_notes_are_clean_so_a_plant_is_what_draws_a_note() -> None:
    assert _findings(_BASE) == []
    assert _findings(_V3) == [], "the ledger's own time must draw nothing"


def test_a_time_with_no_span_draws_one_note_and_with_a_span_does_not() -> None:
    bare = "the owner answered at 09:28"
    derived = "the owner answered at 09:28, per `date`"

    assert _with(bare) != _with(derived)
    _assert_one_note(_with(bare), bare, "09:28")
    _assert_one_note(_with(bare, derived), bare, "09:28")
    assert _findings(_with(derived)) == []


@pytest.mark.parametrize("clock", ["9:05", "0:00", "23:59"])
def test_the_times_at_the_edges_of_the_range_draw_one_note(clock: str) -> None:
    line = f"Seen at {clock} today."
    _assert_one_note(_with(line), line, clock)


def test_one_line_is_one_note_quoting_its_first_time() -> None:
    line = "Started at 09:28 and stopped at 10:15."
    _assert_one_note(_with(line), line, "09:28")


# --- the lines the note leaves alone ------------------------------------------------------------


def test_a_written_line_below_the_first_heading_keeps_its_one_ledger_finding() -> None:
    """A misplaced `Written:` line already draws its ledger finding; the time on it draws no
    note beside that finding, while the firing line in the same note still does."""
    moved = _V3.replace(f"{_WRITTEN}\n", "", 1).replace(
        "The one slice. Not the rest.\n",
        f"The one slice. Not the rest.\n{_WRITTEN}\n",
        1,
    )
    assert moved != _V3 and moved.count(_WRITTEN) == 1
    planted = _in_v3_status(moved, _FIRING)

    others = [f.message for f in _findings(moved) if _WORDS not in f.message]

    assert len(others) == 1 and "'Written:'" in others[0], others
    assert _time_note_lines(moved) == []
    assert _time_note_lines(planted) == [_line_of(planted, _FIRING)]


def test_the_lessons_line_draws_no_note_and_its_title_elsewhere_does() -> None:
    title = "[2026-12-10] the 09:28 restart lost a run"
    ledger = _V3.replace("Lessons: none\n", f"Lessons: {title}\n", 1)
    assert ledger != _V3, "the plant must land in the ledger"
    planted = _in_v3_status(ledger, f"- {title}")

    assert _time_note_lines(planted) == [_line_of(planted, f"- {title}")]


def test_the_orchestrator_summary_draws_no_note() -> None:
    line = "Done: the gate went green at 09:28."
    summary = _V3.replace("Done: one thing. Open: one thing.\n", f"{line}\n", 1)
    assert summary != _V3, "the plant must land in the summary"
    planted = _in_v3_status(summary, _FIRING)

    assert _time_note_lines(planted) == [_line_of(planted, _FIRING)]


@pytest.mark.parametrize("fence", ("```", "~~~"))
def test_a_fence_hides_its_times_and_the_line_after_it_is_read(fence: str) -> None:
    text = _with(fence, "Seen at 10:15 today.", fence, _FIRING)

    assert _time_note_lines(text) == [_line_of(text, _FIRING)]


def test_a_comment_hides_its_times_and_keeps_the_line_numbers_true() -> None:
    text = _with("<!--", "Seen at 10:15 today.", "-->", _FIRING)

    assert _time_note_lines(text) == [_line_of(text, _FIRING)]
    # Text beside a comment on the same line is still read; the comment itself is not.
    beside = "<!-- at 10:15 --> and at 09:28"
    _assert_one_note(_with(beside), beside, "09:28")


# Each token holds a number pair that is part of a larger token, so the line stays quiet beside
# the firing line.
_NOT_A_TIME_OF_ITS_OWN = (
    pytest.param("2026-12-10T09:28", id="an ISO date-time"),
    pytest.param("+01:00", id="a time zone offset"),
    pytest.param("a:12:30", id="a line reference"),
    pytest.param("/12:30", id="a path"),
    pytest.param("#12:30", id="an anchor"),
    pytest.param("v1.12:30", id="a version"),
    pytest.param("8080:80", id="a port mapping"),
    pytest.param("12:30:45", id="a time with seconds"),
    pytest.param("24:00", id="an hour above 23"),
    pytest.param("9:5", id="a one-digit minute"),
    pytest.param("<at 09:00>", id="a placeholder in angle brackets"),
)


@pytest.mark.parametrize("token", _NOT_A_TIME_OF_ITS_OWN)
def test_a_number_pair_inside_a_larger_token_draws_no_note(token: str) -> None:
    quiet = f"Seen at {token} today."
    text = _with(quiet, _FIRING)
    assert quiet != _FIRING

    assert _time_note_lines(text) == [_line_of(text, _FIRING)]


# --- the run ------------------------------------------------------------------------------------


def _project(tmp_path: Path) -> Path:
    (tmp_path / ".ai" / "handoffs").mkdir(parents=True)
    return tmp_path


def test_a_time_note_leaves_the_exit_code_as_it_was(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    where = root / ".ai" / "handoffs" / "2026-12-10-example-note.md"
    argv = ["lint", "handoffs", "--project", str(root)]
    broken = _BASE.replace("## Status\n", "## Elsewhere\n")
    assert broken != _BASE

    codes: list[tuple[int, int]] = []
    for base in (_BASE, broken):
        _write(where, base)
        without = main(argv)
        _write(where, base + _FIRING + "\n")
        codes.append((without, main(argv)))
        out = capsys.readouterr().out
        assert out.count(_WORDS) == 1, out

    assert codes == [(0, 0), (1, 1)]


def test_the_directory_run_and_the_file_run_print_the_same_one_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    line = "the owner answered at 09:28"
    text = _with(line)
    path = _write(root / ".ai" / "handoffs" / "2026-12-10-example-note.md", text)

    printed: list[list[str]] = []
    for argv in (
        ["lint", "handoffs", "--project", str(root)],
        ["lint", "handoffs", str(path), "--project", str(root)],
    ):
        assert main(argv) == 0
        printed.append(
            [out for out in capsys.readouterr().out.splitlines() if _WORDS in out]
        )

    expected = (
        f".ai/handoffs/2026-12-10-example-note.md:{_line_of(text, line)}: {_WORDS}"
    )
    assert len(printed[0]) == 1 and printed[0][0].startswith(expected), printed
    assert printed[1] == printed[0]


# --- the shipped notes --------------------------------------------------------------------------


_SHIPPED = (
    pytest.param(assets_root() / "ai" / "templates" / "handoff.md", id="the template"),
    pytest.param(
        Path(__file__).resolve().parents[1]
        / "plugins"
        / "orchestration"
        / "skills"
        / "agent-delegate"
        / "assets"
        / "handoff-stub.md",
        id="the agent-delegate stub",
    ),
)


@pytest.mark.parametrize("path", _SHIPPED)
def test_the_shipped_template_and_stub_draw_no_time_note(path: Path) -> None:
    if not path.is_file():
        pytest.fail(f"{path.name} does not exist")
    text = path.read_text(encoding="utf-8")
    planted = _in_v3_status(text, _FIRING)

    assert _time_note_lines(text) == []
    assert _time_note_lines(planted) == [_line_of(planted, _FIRING)]


# --- cost ---------------------------------------------------------------------------------------


# The length of each hostile line below, in characters, give or take a few.
_LONG = 100_000


def test_lines_built_to_make_the_scan_backtrack_are_read_in_linear_time() -> None:
    """A colon before a run of spaces, a run of numbers and spaces before a colon, and a run of
    number pairs glued together, each `_LONG` characters long. None holds a time of its own, so
    none draws a note; the line after them does, which shows the scan reached the end. A pattern
    with a nested quantifier, `(?:\\d+ ?)+:[0-5]\\d`, takes tens of seconds on the second line."""
    hostile = (
        "1:" + " " * _LONG,
        "1 " * (_LONG // 2) + ":",
        "12:3" * (_LONG // 4),
    )
    text = _with(*hostile, _FIRING)

    started = time.perf_counter()
    found = _findings(text)
    took = time.perf_counter() - started

    assert took < 1.0, (
        f"{took:.1f} s for {len(hostile)} lines of about {_LONG} characters"
    )
    assert [f.line for f in found] == [_line_of(text, _FIRING)]
