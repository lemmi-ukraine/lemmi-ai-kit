"""A count in a hand-off note with no command beside it draws a note.

The rules "recompute every number at the moment you write it" and "never hand-write a count you
can derive" were written as prose, and prose is what they kept failing as. The seam is
`lint handoffs`, which runs whenever a note is written: a line of a note, outside code fences and
HTML comments, that states a count and holds no backtick span draws one NOTE. A count is a number,
then at most one word, then a noun the check counts. The command or the path in backticks beside
the figure is what a derivation looks like in a note, and any span on the line is enough. A note
is printed and never fails the run, because a new check that ships to every consumer starts
report-only.

What each test holds: a count with no span draws one note that names its line and quotes the count,
and the same line with a span draws none; each exemption (a date, a time, a version, an id, a line
reference, a step label, a unit, a placeholder, a noun the check does not count) is a pair of a line
that must stay quiet and the same sentence with a real count that must draw the note; every noun the
check counts, and the forms of a number it reads, fire once; a fence and a comment hide a count
and keep the line numbers true; one line is one note; the exit code is the one it was without the
note, and a note is not counted as a finding; the directory run and the file run read the same
notes; a message is ASCII whatever surrounds the count; and lines built to make a scan backtrack
are read in linear time.

WHAT KEEPS IT HONEST. Each exemption is asserted in one test beside the line that must fire, so a
quiet line is quiet because of its rule and not because the check never ran; the base note is
asserted clean, so a plant is what draws a note; and each planted line is asserted to differ from
its twin. The nouns the check counts are typed here, one case each, so a noun dropped from the
check turns a case red. The scan surface is stated in numbers where a test counts it: the files the
directory run read are counted again by a second glob, and are more than none.
"""

import time
from pathlib import Path

import pytest

from lemmi_ai_kit import checks
from lemmi_ai_kit.cli import main

_WORDS = "count without the command that derived it"

# A conforming note with no count in it. Status is its last section, so a test appends its lines
# to the end and a line's number is found in the text it built, never typed.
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


def _with(*lines: str) -> str:
    return _BASE + "\n".join(lines) + "\n"


def _findings(text: str) -> list[checks.LintFinding]:
    return checks.lint_handoff(text, "h.md")


def _line_of(text: str, line: str) -> int:
    """The number of the first line of `text` that is exactly `line`."""
    return text.splitlines().index(line) + 1


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _assert_one_note(text: str, line: str, claim: str) -> None:
    """`text` draws exactly one finding: a note on `line` that quotes `claim`."""
    found = _findings(text)
    assert len(found) == 1, found
    assert found[0].note, "a count with no derivation must never fail the run"
    assert found[0].line == _line_of(text, line)
    assert _WORDS in found[0].message
    assert f"'{claim}'" in found[0].message, found[0].message


# --- the base, and the note itself --------------------------------------------------------------


def test_the_base_note_is_clean_so_a_plant_is_what_draws_a_note() -> None:
    assert _findings(_BASE) == []


def test_a_count_with_no_span_draws_a_note_and_with_a_span_does_not() -> None:
    bare = "23 commits landed on the branch."
    derived = "23 commits landed on the branch, per `git rev-list --count main..HEAD`."

    assert _with(bare) != _with(derived)
    _assert_one_note(_with(bare), bare, "23 commits")
    assert _findings(_with(derived)) == []


def test_the_lessons_line_copies_titles_and_draws_no_note() -> None:
    """A `Lessons:` value is buffer titles copied verbatim, so a count in a title cannot take a
    span without breaking the title match: that line draws no note, while the same words on any
    other line still do."""
    title = "[2026-11-29] 23 commits landed before the restamp"
    ledger = _BASE.replace("# Hand-off\n", f"# Hand-off\nLessons: {title}\n", 1)
    assert ledger != _BASE, "the plant must land in the header block"
    assert [f for f in _findings(ledger) if _WORDS in f.message] == []
    _assert_one_note(_with(f"- {title}"), f"- {title}", "23 commits")


def test_the_orchestrator_summary_draws_no_note() -> None:
    """The template keeps `## Orchestrator summary` to plain lines with no ids and no jargon,
    so its figures are anchored in the sections above: a count there draws no note, while the
    same line in any other section still does."""
    line = "- 2552 passed and the gate is green."
    summary = _BASE.replace(
        "## Status", f"## Orchestrator summary\n{line}\n\n## Status", 1
    )
    assert summary != _BASE, "the plant must add the section"
    assert [f for f in _findings(summary) if _WORDS in f.message] == []
    _assert_one_note(_with(line), line, "2552 passed")


@pytest.mark.parametrize(
    "label",
    [
        "Run",
        "Case",
        "Line",
        "Session",
        "Attempt",
        "Layer",
        "Tier",
        "Level",
        "Item",
        "Task",
        "Day",
    ],
)
def test_a_word_that_numbers_a_position_is_not_a_count(label: str) -> None:
    """`Run 3 failed` names the third run, not three failures; the bare figure still fires."""
    quiet = f"{label} 3 failed in the old build."
    loud = "3 failed in the old build."
    assert [f for f in _findings(_with(quiet)) if _WORDS in f.message] == []
    _assert_one_note(_with(loud), loud, "3 failed")


# Each pair: what the pair shows, a line that must stay quiet, the same sentence with a real count
# that must draw the note, and the count the note quotes. The two lines differ in the one thing
# the rule is about.
_PAIRS = (
    pytest.param(
        "Run `git log` first: 23 commits landed.",
        "Run git log first: 23 commits landed.",
        "23 commits",
        id="a span before the count",
    ),
    pytest.param(
        "Taken 2026-11-09 notes below.",
        "Taken 9 notes below.",
        "9 notes",
        id="a date",
    ),
    pytest.param(
        "Seen at 09:30 errors began.",
        "Seen at 30 errors began.",
        "30 errors",
        id="a time",
    ),
    pytest.param(
        "Written for contract v3 notes only.",
        "Written for contract 3 notes only.",
        "3 notes",
        id="a version glued to its letter",
    ),
    pytest.param(
        "Written for version 3 notes only.",
        "Written for 3 notes only.",
        "3 notes",
        id="a version named by its word",
    ),
    pytest.param(
        "Closed AC-07 rows today.",
        "Closed 7 rows today.",
        "7 rows",
        id="an id",
    ),
    pytest.param(
        "Cited at README.md:12 notes below.",
        "Cited at README.md, 12 notes below.",
        "12 notes",
        id="a line reference",
    ),
    pytest.param(
        "Step 8 items are still open.",
        "8 items are still open.",
        "8 items",
        id="a step label",
    ),
    pytest.param(
        "The pass 5 return note follows.",
        "The 5 return note follows.",
        "5 return note",
        id="a pass label",
    ),
    pytest.param(
        "A 5 MB file was read.",
        "5 files were read.",
        "5 files",
        id="a size unit",
    ),
    pytest.param(
        "A 36 s call was slow.",
        "36 calls were slow.",
        "36 calls",
        id="a time unit",
    ),
    pytest.param(
        "<At most 10 plain lines for the reader>",
        "At most 10 plain lines for the reader",
        "10 plain lines",
        id="a placeholder in angle brackets",
    ),
    pytest.param(
        "The branch is 5 days old.",
        "The branch is 5 commits old.",
        "5 commits",
        id="a noun the check does not count",
    ),
)


@pytest.mark.parametrize(("quiet", "loud", "claim"), _PAIRS)
def test_each_exemption_is_what_silences_its_line(
    quiet: str, loud: str, claim: str
) -> None:
    assert quiet != loud
    assert [f for f in _findings(_with(quiet)) if _WORDS in f.message] == []
    _assert_one_note(_with(loud), loud, claim)


# Every noun the check counts, one case each, and the forms of a number it reads: the number
# alone, with one word between, after `of`, with a thousands separator.
_COUNTED = (
    "1 commit",
    "23 commits",
    "4 files",
    "5 tests",
    "6 entries",
    "1 entry",
    "7 lines",
    "8 sessions",
    "9 findings",
    "10 rows",
    "11 items",
    "12 hypotheses",
    "1 hypothesis",
    "13 agents",
    "14 workers",
    "15 passed",
    "16 failed",
    "17 skipped",
    "18 errors",
    "19 criteria",
    "20 notes",
    "21 calls",
    "22 denials",
    "23 verdicts",
    "37 new tests",
    "12 of 40 sessions",
    "6 of 8 deep-dived sessions",
    "2,000 lines",
    "1,424 files",
    "4399 passed",
)


@pytest.mark.parametrize("claim", _COUNTED)
def test_every_counted_noun_and_number_form_draws_one_note(claim: str) -> None:
    line = f"Counted {claim} in all."
    _assert_one_note(_with(line), line, claim)


# --- what the scan reads ------------------------------------------------------------------------


@pytest.mark.parametrize("fence", ("```", "~~~"))
def test_a_fence_hides_its_counts_and_the_line_after_it_is_read(fence: str) -> None:
    inside, after = "23 commits landed", "23 commits landed again"
    text = _with(fence, inside, fence, after)

    assert [f.line for f in _findings(text)] == [_line_of(text, after)]
    assert all(f.note for f in _findings(text))


def test_a_comment_hides_its_counts_and_keeps_the_line_numbers_true() -> None:
    after = "23 commits landed again"
    text = _with("<!--", "23 commits landed", "-->", after)

    assert [f.line for f in _findings(text)] == [_line_of(text, after)]
    # Text beside a comment on the same line is still read; the comment itself is not.
    beside = "<!-- 23 commits --> and 5 files"
    _assert_one_note(_with(beside), beside, "5 files")


def test_one_line_is_one_note_however_many_counts_it_holds() -> None:
    line = "12 commits, 30 files and 4 errors landed."
    _assert_one_note(_with(line), line, "12 commits")


def test_a_message_is_ascii_whatever_surrounds_the_count() -> None:
    dash, accent, han = chr(0x2014), chr(0xE9), chr(0x4E2D)
    around = f"23 commits landed {dash} see the log {accent} {han}"
    # A digit and a letter that only a Unicode-aware pattern reads as part of a count: an Arabic-Indic
    # three and a Kelvin sign. They draw no note, so no message of theirs can be anything but ASCII.
    foreign = (
        f"{chr(0x663)} commits landed",
        f"23 {chr(0x212A)}nown commits landed",
    )

    found = _findings(_with(around))
    assert len(found) == 1
    assert found[0].message.isascii(), ascii(found[0].message)
    for line in foreign:
        assert all(f.message.isascii() for f in _findings(_with(line))), ascii(line)


# --- the run ------------------------------------------------------------------------------------


def _project(tmp_path: Path) -> Path:
    (tmp_path / ".ai" / "handoffs").mkdir(parents=True)
    return tmp_path


def test_a_note_never_fails_the_run_and_is_not_counted_as_a_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    where = root / ".ai" / "handoffs" / "2026-11-29-example-note.md"
    argv = ["lint", "handoffs", "--project", str(root)]
    line = "23 commits landed on the branch."

    _write(where, _BASE)
    assert main(argv) == 0
    clean = capsys.readouterr().out
    assert "--- handoffs: 0 finding(s), 1 file(s) ---" in clean
    assert _WORDS not in clean

    planted = _with(line)
    _write(where, planted)
    assert main(argv) == 0, "the exit code is the one it was without the note"
    out = capsys.readouterr().out
    expected = (
        f".ai/handoffs/2026-11-29-example-note.md:{_line_of(planted, line)}: {_WORDS}"
    )
    assert expected in out
    assert "ERROR count" not in out, "a note is printed without the ERROR prefix"
    assert "--- handoffs: 0 finding(s), 1 file(s) ---" in out
    assert "LINT PASSED (0 finding(s))" in out
    assert out.isascii()

    broken = planted.replace("## Status\n", "## Elsewhere\n")
    _write(where, broken)
    assert main(argv) == 1, "a real finding still fails the run beside the note"
    out = capsys.readouterr().out
    assert _WORDS in out
    assert "--- handoffs: 1 finding(s), 1 file(s) ---" in out, "the note is not counted"


def test_the_directory_run_and_the_file_run_read_the_same_notes(tmp_path: Path) -> None:
    root = _project(tmp_path)
    folder = root / ".ai" / "handoffs"
    first = _write(folder / "2026-11-29-first-note.md", _with("23 commits landed."))
    _write(folder / "2026-11-29-second-note.md", _BASE)
    # A folder note is not a hand-off: the directory run skips it, so its count draws nothing.
    _write(folder / "README.md", "# Folder note\n\n23 commits landed.\n")

    on_disk = [path for path in folder.glob("*.md") if path.name != "README.md"]
    findings, scanned = checks.lint_handoff_dir(root)

    assert len(on_disk) > 0
    assert scanned == len(on_disk)
    assert [(f.where, f.note) for f in findings] == [
        (".ai/handoffs/2026-11-29-first-note.md", True)
    ]
    assert findings == checks.lint_handoff_file(first, root)


# --- cost ---------------------------------------------------------------------------------------


# The length of each hostile line below, in characters, give or take a few.
_LONG = 40_000


def test_lines_built_to_make_the_scan_backtrack_are_read_in_linear_time() -> None:
    """A run of spaces after a number, a run of numbers, a word of letters after a number, a run of
    `of`s, an angle bracket that never closes and a run of thousands groups, each `_LONG`
    characters long. None holds a counted noun, so none draws a note; the line after them does,
    which shows the scan reached the end."""
    hostile = (
        "1" + " " * _LONG + "x",
        "1 " * (_LONG // 2),
        "1 " + "a" * _LONG,
        "1 of " * (_LONG // 5),
        "<" + "a" * _LONG,
        "1" + ",000" * (_LONG // 4) + "x",
    )
    sentinel = "23 commits landed"
    text = _with(*hostile, sentinel)

    started = time.perf_counter()
    found = _findings(text)
    took = time.perf_counter() - started

    assert [f.line for f in found] == [_line_of(text, sentinel)]
    assert took < 1.0, (
        f"{took:.1f} s for {len(hostile)} lines of about {_LONG} characters"
    )
