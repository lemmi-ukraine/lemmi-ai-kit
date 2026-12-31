"""`spec-lists`: the lists one spec keeps by hand, held to each other.

A small spec about library loans, in the kit's own forms, is clean. Each fault is planted in a copy
of it, one at a time, and is reported alone; each trap is planted the same way and draws nothing.
"""

from __future__ import annotations

import contextlib
import io
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from lemmi_ai_kit import spec_lists
from lemmi_ai_kit.cli import main

TEMPLATES = Path(__file__).parents[1] / ".ai" / "templates"

CHANGES = "| Id | Date | Was → now | Why | Kind | Agreed | Updated |"
CH_01 = (
    "| CH-01 | 2026-01-10 | renewal by e-mail → on the loan page | members asked for it | "
    "design | agreed 2026-01-10 by the librarian | design.md Renewal; tasks.md Tasks 1 and 2; "
    "test-cases.md TC-04 |"
)
# A detail that names a criterion as its reason and a document that stays as it was.
CH_02 = (
    "| CH-02 | 2026-01-11 | one helper → two helpers | AC-02 needs both dates | detail | "
    "none needed | tasks.md Task 3 (not edited; the code holds it); `src/dates.py` |"
)
OVERVIEW = f"""# Overview: loan-renewal

## Changes after approval

<!-- One row per change. | CH-08 | is an example. -->

{CHANGES}
| --- | --- | --- | --- | --- | --- | --- |
{CH_01}
{CH_02}

## Human docs to update

None: searched docs/ for "renew".
"""

REQUIREMENTS = """# Requirements: loan-renewal

```gherkin
  @AC-01
  Scenario: A member renews an active loan
    Given an active loan

  @AC-02
  Scenario: A loan renewed twice is refused
    Given a loan renewed twice
```

### UC-01: The nightly job closes overdue loans

## Non-Functional Requirements

- **`NFR-01` Performance**: the loan page answers in 500 ms at p95
- **`NFR-02` Scalability**: N/A
"""

ENTRY = "- **CH-01**: renewal stands on the loan page (Task 1);"
TASK_1_TESTS = (
    "- **Test requirements**: TC-01, and TC-03 to TC-06: the due date moves by 14 days"
)
RED_FIRST = (
    "(red first: `references/tests-that-can-fail.md` in the `post-task-review` skill)"
)
TASK_2_TESTS = f"- **Test requirements** {RED_FIRST}: TC-02, TC-07"
TASKS = f"""# Tasks: loan-renewal

## Before you start

{ENTRY}
  its button is Task 2's.

## Task List

### Task 1: The renewal

- **Depends on**: None
- **Files to modify**: `src/loans/renew.py`
- **Acceptance criteria**:
  - [ ] A renewal moves the due date (AC-01, CH-01)
{TASK_1_TESTS}
- **Status**: [ ] Not started

### Task 2: The button and the job

- **Depends on**: Task 1
- **Files to modify**: `src/loans/page.py`
- **Acceptance criteria**:
  - [ ] The loan page shows the button (CH-01)
{TASK_2_TESTS}
- **Status**: [x] Done 2026-01-12T09:00Z, before the answer to CH-02

### Task 3: The guide

- **Depends on**: None
- **Files to modify**: `docs/loans.md`
- **Acceptance criteria**:
  - [ ] The guide names the button
- **Test requirements**: None: a page of text
- **Status**: [ ] Not started

## Notes

None.
"""

CASE_HEADER = "| ID | Preconditions | Input / action | Expected result | Source |"
TC_02 = "| TC-02 | a loan renewed twice | renew it | refused | `AC-02` |"
TC_07 = """#### TC-07 — The nightly job closes a loan a day overdue

- **Source**: `UC-01` main flow; design, The job
- **Expected**: the loan is closed (AC-02 is another matter)
"""
CASES = f"""# Test Cases: loan-renewal

## Test Conditions and Cases

### C-01 — A renewal moves the due date (`AC-01`)

{CASE_HEADER}
|----|---------------|----------------|-----------------|--------|
| TC-01 | an active loan | renew it | due in 14 days | `AC-01` |
{TC_02}
| TC-03 | a loan due today | renew it | due in 14 days | `AC-01` |
| TC-04 | a loan due tomorrow | press the button | due in 15 days | `AC-01`; D-01 |
| TC-05 | a loan of a child | renew it | due in 14 days | `AC-01` |
| TC-06 | a loan of two items | renew it | both due in 14 days | `AC-01` |

### C-02 — The nightly job (`UC-01`)

{TC_07}
## Non-Coverage

| Condition | Risk band | Why not covered | Accepted by |
|-----------|-----------|-----------------|-------------|
| TC-09, a loan of a closed branch | Low | no branch closes this year | the librarian |
"""

MATRIX_HEADER = "| Requirement | Cases | Level | Method | Status |"
ROW_AC_01 = "| `AC-01` | TC-01, TC-03 to TC-06 | unit | automated | Planned |"
ROW_AC_02 = "| `AC-02` | TC-02 | unit | automated | Planned |"
PLAN = f"""# Test Plan: loan-renewal

**Retired cases** (a number is never used again):

| Case | Retired on | Why, and where that was decided |
|---|---|---|
| TC-08 | 2026-01-09 | no fax any more |

## Traceability Matrix

{MATRIX_HEADER}
|-------------|-------|-------|--------|--------|
{ROW_AC_01}
{ROW_AC_02}
| `UC-01` | TC-07 | unit | automated | Planned |
| `NFR-01` | — | — | observability | Planned |
"""

CLEAN = {
    "overview.md": OVERVIEW,
    "requirements.md": REQUIREMENTS,
    "tasks.md": TASKS,
    "test-cases.md": CASES,
    "test-plan.md": PLAN,
}
READ = "read 2 changes, 3 tasks, 7 cases, 4 matrix rows, 4 requirements ---"
CLEAN_LINES = [f"--- spec-lists: 0 finding(s), 0 note(s); {READ}"]


@dataclass(frozen=True)
class Run:
    code: int
    lines: list[str]


def run(spec: Path) -> Run:
    """The command itself, as a shell starts it."""
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = main(["spec-lists", "--spec", str(spec)])
    return Run(code, out.getvalue().splitlines())


def write(folder: Path, documents: Mapping[str, str]) -> Path:
    folder.mkdir()
    for name, text in documents.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    return folder


def planted(tmp_path: Path, *edits: tuple[str, str, str]) -> Path:
    """The clean spec with each edit (document, old text, new text) made in it."""
    documents = dict(CLEAN)
    for name, old, new in edits:
        assert documents[name].count(old) == 1, (name, old)
        documents[name] = documents[name].replace(old, new)
    return write(tmp_path / "loan-renewal", documents)


def line_of(spec: Path, name: str, text: str) -> int:
    lines = (spec / name).read_text(encoding="utf-8").splitlines()
    found = [at for at, line in enumerate(lines, start=1) if text in line]
    assert len(found) == 1, (text, found)
    return found[0]


def assert_only(spec: Path, name: str, at: str, rest: str) -> None:
    """One finding, at the line of `name` that holds `at`, and exit 1."""
    got = run(spec)
    assert got.lines[:-1] == [f"{name}:{line_of(spec, name, at)}: {rest}"], got.lines
    assert got.code == 1
    assert got.lines[-1].startswith("--- spec-lists: 1 finding(s), 0 note(s); read ")


def test_the_clean_spec_has_no_finding(tmp_path: Path) -> None:
    assert run(planted(tmp_path)) == Run(0, CLEAN_LINES)


@pytest.mark.parametrize(
    ("template", "form"),
    [
        ("overview.md", CHANGES),
        ("test-cases.md", CASE_HEADER.removesuffix("|")),
        ("test-plan.md", MATRIX_HEADER),
        ("test-plan.md", "| Case | Retired on |"),
        ("test-plan.md", "## Traceability Matrix"),
        ("overview.md", "## Changes after approval"),
        ("tasks.md", f"- **Test requirements** {RED_FIRST}: "),
        ("spec.md", "\n  @AC-01\n"),
        ("spec.md", "\n- **`NFR-01` {Security"),
        ("requirements.md", "\n  @AC-01\n"),
        ("requirements.md", "\n### UC-{ID}: "),
        ("requirements.md", "\n- **`NFR-01` Performance**: "),
    ],
)
def test_the_spec_of_these_tests_is_written_in_the_kits_forms(
    template: str, form: str
) -> None:
    """A form that changes must turn this red, or the command reads a form nobody writes."""
    assert form in (TEMPLATES / template).read_text(encoding="utf-8")


# --- one fault of each kind -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entry", "said"),
    [
        ("(Task 1);", "2 only here"),
        ("(Tasks 1 to 3); with", "3 only at tasks.md:5"),
        ("(Task 1, T3); with", "2 only here, and task 3 only at tasks.md:5"),
    ],
    ids=["fewer", "more", "others"],
)
def test_a_change_that_names_other_tasks_in_each_document_is_reported(
    tmp_path: Path, entry: str, said: str
) -> None:
    spec = planted(
        tmp_path,
        ("tasks.md", f"{ENTRY}\n  its button is Task 2's.", ENTRY),
        ("tasks.md", "(Task 1);", entry),
    )
    rest = f"change-tasks: CH-01 names task {said}"
    assert_only(spec, "overview.md", "| CH-01 |", rest)


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        (
            "`src/dates.py` |",
            "requirements.md, Terms |",
            "its Updated cell names requirements.md",
        ),
        (
            "`src/dates.py` |",
            "spec.md; test-plan.md (levels) |",
            "its Updated cell names spec.md, test-plan.md",
        ),
        (
            "one helper → two helpers",
            "AC-02's limit of 2 → 3",
            "what it changed opens with AC-02",
        ),
        (
            "one helper → two helpers",
            "`NFR-01`: 500 ms → 800 ms",
            "what it changed opens with NFR-01",
        ),
    ],
    ids=["a-document", "two-documents", "a-criterion", "a-target"],
)
def test_a_detail_that_changes_what_was_approved_is_reported(
    tmp_path: Path, old: str, new: str, why: str
) -> None:
    spec = planted(tmp_path, ("overview.md", old, new))
    rest = f"detail-too-low: CH-02 is logged as a detail, but {why}, which makes it design or scope"
    assert_only(spec, "overview.md", "| CH-02 |", rest)


def test_a_row_that_misses_a_case_whose_source_names_it_is_reported(
    tmp_path: Path,
) -> None:
    spec = planted(tmp_path, ("test-cases.md", "`AC-01`; D-01", "`AC-01`; `AC-02`"))
    rest = "trace-row: the row of AC-02 misses TC-04, whose Source names it"
    assert_only(spec, "test-plan.md", "| `AC-02` |", rest)


def test_a_case_moved_to_another_criterion_is_reported_at_the_row_it_left_out(
    tmp_path: Path,
) -> None:
    spec = planted(
        tmp_path,
        ("test-plan.md", ROW_AC_01, ROW_AC_01.replace("TC-03 to TC-06", "TC-04 to 6")),
    )
    rest = "trace-row: the row of AC-01 misses TC-03, whose Source names it"
    assert_only(spec, "test-plan.md", "| `AC-01` |", rest)


NFR_ROW = "| `NFR-01` | — | — | observability | Planned |\n"


@pytest.mark.parametrize(
    ("lost", "at", "missing"),
    [
        (("test-plan.md", NFR_ROW, ""), "`NFR-01`", "NFR-01"),
        (
            (
                "requirements.md",
                "### UC-01: The nightly job",
                "### UC-01: The nightly job\n\n### UC-02: x",
            ),
            "### UC-02",
            "UC-02",
        ),
        (("requirements.md", "  @AC-02\n", "  @AC-02\n  @AC-03\n"), "@AC-03", "AC-03"),
    ],
    ids=["target", "use-case", "criterion"],
)
def test_a_requirement_with_no_row_is_reported_where_it_is_defined(
    tmp_path: Path, lost: tuple[str, str, str], at: str, missing: str
) -> None:
    rest = f"trace-row: {missing} has no row in the matrix and stands under no Non-Coverage"
    assert_only(planted(tmp_path, lost), "requirements.md", at, rest)


def test_a_matrix_written_by_condition_lists_each_case_once(tmp_path: Path) -> None:
    """One team's matrix has a column Condition. A case whose Source names two ids stands there in
    the row of its condition, which is no gap; a case that no row lists still is one."""
    plan = "\n".join(
        line.replace("| Cases |", "| Condition | Cases |")
        if line == MATRIX_HEADER
        else line.replace("|-------|", "|---|-------|", 1)
        if line.startswith("|-------------|")
        else line.replace("` |", "` | C-01 |", 1)
        if line.startswith(("| `AC-", "| `UC-", "| `NFR-"))
        else line
        for line in PLAN.splitlines()
    )
    documents = {
        **CLEAN,
        "test-plan.md": plan,
        "test-cases.md": CASES.replace("`AC-01`; D-01", "`AC-01`; `AC-02`"),
    }
    got = run(write(tmp_path / "by-condition", documents))
    assert (got.code, len(got.lines)) == (0, 2), got.lines
    assert ": note: the matrix has a column Condition: " in got.lines[0]
    documents["test-plan.md"] = plan.replace("TC-03 to TC-06", "TC-03, TC-05, TC-06")
    got = run(write(tmp_path / "with-a-gap", documents))
    assert [line.split(": ", 1)[1] for line in got.lines if "trace-row" in line] == [
        "trace-row: the row of AC-01 misses TC-04, whose Source names it",
        "trace-row: the row of AC-02 misses TC-04, whose Source names it",
    ]


@pytest.mark.parametrize(
    "cited",
    [
        "TC-03 through TC-06",
        "TC-03\u2013TC-06",
        "TC-03..06",
        "TC-03, 04, 05 and 06",
        "TC-03, 04 to 06",
        "`TC-03`/`04`/`05`, and 06",
        "TC-03 & 04, 05,\n  06",
    ],
)
def test_a_short_list_of_cases_is_read_in_full(tmp_path: Path, cited: str) -> None:
    spec = planted(tmp_path, ("tasks.md", "TC-03 to TC-06", cited))
    assert run(spec) == Run(0, CLEAN_LINES)


@pytest.mark.parametrize(
    "words", [", 14 days later", ", 14.5 of them", ", 2026.", " and 12 more"]
)
def test_a_number_behind_a_case_that_is_no_case_is_left_alone(
    tmp_path: Path, words: str
) -> None:
    spec = planted(tmp_path, ("tasks.md", ", TC-07", f", TC-07{words}"))
    assert run(spec) == Run(0, CLEAN_LINES)


@pytest.mark.parametrize(
    "updated",
    [
        "design.md stays as it was",
        "no edit to design.md",
        "design.md untouched",
        "design.md: no change",
        "tasks.md Task 3 ticked",
        "tasks.md (statuses)",
    ],
)
def test_a_document_that_a_detail_left_alone_draws_nothing(
    tmp_path: Path, updated: str
) -> None:
    spec = planted(tmp_path, ("overview.md", "`src/dates.py` |", f"{updated} |"))
    assert run(spec) == Run(0, CLEAN_LINES)


def test_a_source_that_names_an_id_with_no_row_is_reported(tmp_path: Path) -> None:
    spec = planted(
        tmp_path, ("test-cases.md", "`AC-01`; D-01", "`AC-01`; `AC-07`; D-01")
    )
    rest = "trace-row: AC-07 has no row in the matrix, and the Source of TC-04 names it"
    assert_only(spec, "test-cases.md", "| TC-04 |", rest)


def test_a_case_that_no_task_cites_is_reported(tmp_path: Path) -> None:
    spec = planted(
        tmp_path,
        ("tasks.md", TASK_2_TESTS, TASK_2_TESTS.replace(", TC-07", "")),
    )
    rest = "case-without-task: no task's Test requirements cite TC-07"
    assert_only(spec, "test-cases.md", "#### TC-07", rest)


def test_cases_that_no_task_cites_stand_in_one_line(tmp_path: Path) -> None:
    spec = planted(
        tmp_path, ("tasks.md", TASK_1_TESTS, "- **Test requirements**: TC-01")
    )
    rest = "case-without-task: no task's Test requirements cite TC-03 to TC-06"
    assert_only(spec, "test-cases.md", "| TC-03 |", rest)


def test_a_task_that_cites_a_case_nobody_wrote_is_reported(tmp_path: Path) -> None:
    spec = planted(tmp_path, ("tasks.md", ", TC-07", ", TC-07, TC-11"))
    rest = "case-not-defined: task 2 cites TC-11, which no case table defines"
    assert_only(spec, "tasks.md", "### Task 2", rest)


def test_a_row_that_lists_a_case_nobody_wrote_is_reported(tmp_path: Path) -> None:
    spec = planted(
        tmp_path, ("test-plan.md", "TC-03 to TC-06", "TC-03 to TC-06, TC-12")
    )
    rest = "case-not-defined: the matrix lists TC-12, which no case table defines"
    assert_only(spec, "test-plan.md", "| `AC-01` |", rest)


# --- what a person writes and is no fault -------------------------------------------------------------


@pytest.mark.parametrize(
    "edits",
    [
        [("tasks.md", f"{ENTRY}\n  its button is Task 2's.", "")],
        [("overview.md", "tasks.md Tasks 1 and 2;", "tasks.md;")],
        [
            (
                "tasks.md",
                ENTRY,
                ENTRY.replace("(Task 1)", "(Task 1, not T-9 or notes#T7)"),
            )
        ],
        [("overview.md", "`src/dates.py` |", "tasks.md T3's Status line |")],
        [
            (
                "overview.md",
                "`src/dates.py` |",
                "no document edited; requirements.md AC-02 |",
            )
        ],
        [
            (
                "overview.md",
                "`src/dates.py` |",
                "../fines/design.md; the fines spec's tasks.md |",
            )
        ],
        [("overview.md", "| detail |", "| design (first a detail) |")],
        [
            (
                "test-plan.md",
                "| `UC-01` | TC-07 |",
                "| `UC-01` main | — | - | manual | Planned |\n| `UC-01` E1 | TC-07 |",
            )
        ],
        [("test-plan.md", "| `AC-02` | TC-02 |", "| `AC-02` | every case of C-01 |")],
        [("test-plan.md", "| `NFR-01` | — |", "| `NFR-01` | TC-01 |")],
        [
            ("test-plan.md", NFR_ROW, ""),
            (
                "test-cases.md",
                "| TC-09, a loan",
                "| `NFR-01` | Low | no load yet | the librarian |\n| TC-09, a loan",
            ),
        ],
        [("test-plan.md", "| `AC-01` | TC-01,", "| `AC-01` | TC-01, fines#TC-40,")],
        [("test-plan.md", "| `AC-02` | TC-02 |", "| `AC-02` | TC-02, TC-02b |")],
        [("tasks.md", ", TC-07", ", TC-07 (TC-08 is retired, TC-09 not covered)")],
        [
            ("tasks.md", ", TC-07", ""),
            (
                "test-plan.md",
                "## Traceability Matrix",
                "**Unowned cases**: one, which is run by the archive team\nTC-07\n\n## Traceability Matrix",
            ),
        ],
        [
            ("tasks.md", ", TC-07", ""),
            (
                "test-cases.md",
                "#### TC-07 — The",
                "#### TC-07 — retired 2026-01-13: the",
            ),
        ],
    ],
    ids=[
        "no-entry-in-tasks",
        "a-row-that-names-no-task",
        "ids-that-are-no-task",
        "progress-of-a-task",
        "nothing-edited",
        "another-specs-document",
        "a-kind-with-a-note",
        "a-row-for-each-flow",
        "cases-named-in-words",
        "a-target-met-by-a-criterions-case",
        "a-target-not-covered-on-purpose",
        "another-specs-case",
        "a-part-of-a-case",
        "retired-and-not-covered",
        "owned-outside",
        "retired-in-its-own-title",
    ],
)
def test_what_is_no_fault_draws_nothing(
    tmp_path: Path, edits: list[tuple[str, str, str]]
) -> None:
    got = run(planted(tmp_path, *edits))
    assert (got.code, len(got.lines)) == (0, 1), got.lines


def test_a_case_with_a_named_owner_needs_no_task(tmp_path: Path) -> None:
    owned = "\n".join(
        line
        + (
            " Owner |"
            if line == CASE_HEADER
            else "----|"
            if line.startswith("|--")
            else " archive team |"
        )
        if line.startswith(("| ID", "|----|----", "| TC-0")) and "branch" not in line
        else line
        for line in CASES.splitlines()
    )
    tasks = TASKS.replace(TASK_1_TESTS, "- **Test requirements**: TC-01")
    spec = write(
        tmp_path / "owned", {**CLEAN, "test-cases.md": owned, "tasks.md": tasks}
    )
    assert run(spec) == Run(0, CLEAN_LINES)


# --- what is only a note ------------------------------------------------------------------------------


def notes_of(got: Run) -> list[str]:
    return [line for line in got.lines if ": note: " in line]


def test_a_row_that_lists_a_case_whose_source_names_others_is_a_note(
    tmp_path: Path,
) -> None:
    """The case once named the id and its Source lost it: no other list still says so."""
    row = ROW_AC_02.replace("TC-02", "TC-02, TC-07")
    spec = planted(tmp_path, ("test-plan.md", ROW_AC_02, row))
    got = run(spec)
    line = line_of(spec, "test-plan.md", row)
    said = "note: the row of AC-02 lists TC-07, whose Source does not name it"
    assert (got.code, notes_of(got)) == (0, [f"test-plan.md:{line}: {said}"])


def test_a_case_belongs_to_the_condition_it_stands_under(tmp_path: Path) -> None:
    spec = planted(
        tmp_path, ("test-cases.md", "`AC-01`; D-01", "D-01, design, The page")
    )
    assert run(spec) == Run(0, CLEAN_LINES)


def test_a_task_without_the_tag_of_its_change_is_a_note(tmp_path: Path) -> None:
    spec = planted(tmp_path, ("tasks.md", "the button (CH-01)", "the button"))
    got = run(spec)
    line = line_of(spec, "overview.md", CH_01)
    said = "note: CH-01 names task 2, whose text carries no CH-01"
    assert (got.code, notes_of(got)) == (0, [f"overview.md:{line}: {said}"])
    assert got.lines[-1].startswith("--- spec-lists: 0 finding(s), 1 note(s); read ")


def test_a_tag_in_a_status_is_no_tag_of_the_task(tmp_path: Path) -> None:
    """A closing line may speak of many changes at once, none of which altered the task."""
    row = CH_02.replace("Task 3 (not edited; the code holds it)", "Task 2")
    spec = planted(
        tmp_path, ("overview.md", CH_02, row.replace("| detail |", "| design |"))
    )
    said = "note: CH-02 names task 2, whose text carries no CH-02"
    assert [line.split(": ", 1)[1] for line in notes_of(run(spec))] == [said]


CRITERION = "- [ ] The guide names the button"


@pytest.mark.parametrize("place", ["criterion", "test"])
def test_a_file_that_no_files_line_names_is_a_note(tmp_path: Path, place: str) -> None:
    old = CRITERION if place == "criterion" else "None: a page of text"
    spec = planted(tmp_path, ("tasks.md", old, f"{old}, as `docs/fines.md` does"))
    got = run(spec)
    line = line_of(spec, "tasks.md", "### Task 1")
    said = "note: no Files line names these files: task 3 uses docs/fines.md"
    assert (got.code, notes_of(got)) == (0, [f"tasks.md:{line}: {said}"])


def test_the_files_of_every_task_stand_in_one_note(tmp_path: Path) -> None:
    shows = "- [ ] The loan page shows the button"
    spec = planted(
        tmp_path,
        ("tasks.md", shows, f"{shows} of `docs/a.md`"),
        ("tasks.md", CRITERION, f"{CRITERION} of `docs/b.md`, `docs/c.md`"),
    )
    said = "task 2 uses docs/a.md; task 3 uses docs/b.md, docs/c.md"
    assert [line.rsplit(": ", 1)[1] for line in notes_of(run(spec))] == [said]


@pytest.mark.parametrize(
    ("used", "listed"),
    [
        ("docs/loans.md", ""),
        ("src/loans/page.py", ""),
        ("docs/fines/fees.md", ", `docs/fines/`"),
        ("docs/fines/fees.md", ", `docs/fines/*.md`"),
        ("docs/fines/fees.md", ", `fees.md`"),
        ("fines/fees.md", ", `docs/fines/fees.md`"),
        ("feat/loan-renewal", ""),
        ("docs/fines/", ""),
        ("renew.due_date", ""),
    ],
    ids=[
        "its-own",
        "another-tasks",
        "a-folder",
        "a-pattern",
        "a-bare-name",
        "a-path-cut-short",
        "a-branch",
        "a-folder-used",
        "a-symbol",
    ],
)
def test_a_path_that_is_covered_or_is_no_file_draws_no_note(
    tmp_path: Path, used: str, listed: str
) -> None:
    spec = planted(
        tmp_path,
        ("tasks.md", "`docs/loans.md`", f"`docs/loans.md`{listed}"),
        ("tasks.md", CRITERION, f"{CRITERION}, `{used}`"),
    )
    assert run(spec) == Run(0, CLEAN_LINES)


def test_a_document_of_the_specs_own_folder_is_no_file_of_a_task(
    tmp_path: Path,
) -> None:
    spec = planted(
        tmp_path, ("tasks.md", CRITERION, f"{CRITERION}, `research/fees.md`")
    )
    assert len(notes_of(run(spec))) == 1
    (spec / "research").mkdir()
    (spec / "research" / "fees.md").write_text("fees\n", encoding="utf-8")
    assert run(spec) == Run(0, CLEAN_LINES)


def test_a_list_for_every_task_covers_each_of_them(tmp_path: Path) -> None:
    spec = planted(
        tmp_path,
        ("tasks.md", CRITERION, f"{CRITERION}, `docs/fines.md`"),
        (
            "tasks.md",
            "## Before you start\n",
            "## Before you start\n\nN1: `docs/fines.md`\n",
        ),
    )
    assert run(spec) == Run(0, CLEAN_LINES)


# --- a form that is not the kit's, and a document that is not there ----------------------------------


@pytest.mark.parametrize(
    ("edit", "at", "what", "not_run"),
    [
        (
            ("overview.md", "Was → now | Why | Kind", "Before | Why | Type"),
            "| Id |",
            "the table under ## Changes after approval has no Was → now, Kind columns",
            "the kind of each change, the changes against the tasks",
        ),
        (
            ("overview.md", "| detail |", "| small |"),
            "| CH-02 |",
            "## Changes after approval: the Kind cell opens with none of detail, design, scope",
            "the kind of each change, the changes against the tasks",
        ),
        (
            ("tasks.md", TASK_2_TESTS, "- **Tests**: TC-02, TC-07"),
            "### Task 2",
            "task 2 has no Test requirements bullet",
            "the changes against the tasks, the cases against the tasks",
        ),
        (
            ("tasks.md", "### Task 3: The guide", "### The guide"),
            "### The guide",
            "a level-3 heading under ## Task List that reads neither `### Task <id>: <title>` "
            "nor `### T<n>: <title>`",
            "the changes against the tasks, the cases against the tasks",
        ),
        (
            ("test-plan.md", "| Requirement | Cases |", "| Requirement | Tests |"),
            "| Requirement |",
            "the table under ## Traceability Matrix has no Cases column",
            "the matrix against the cases, the matrix against the requirements",
        ),
        (
            ("test-cases.md", "| TC-05 |", "\n| TC-05 |"),
            "| TC-05 |",
            "a row after the end of the table under the header row at line 7: a line that is not "
            "a row ends a table, and the rows below it are not read",
            "the matrix against the cases, the cases against the tasks",
        ),
        (
            ("test-cases.md", "| TC-05 |", "| TC-04 |"),
            "a loan of a child",
            "a second TC-04; the first is at line 12",
            "the matrix against the cases, the cases against the tasks",
        ),
        (
            ("test-cases.md", "#### TC-07 —", "1. TC-07:"),
            "TC-07:",
            "TC-07 stands in a line that is neither a case's row nor its block",
            "the matrix against the cases, the cases against the tasks",
        ),
        (
            ("test-cases.md", "#### TC-07 — The nightly", "#### The nightly (TC-07)"),
            "(TC-07)",
            "TC-07 stands in a line that is neither a case's row nor its block",
            "the matrix against the cases, the cases against the tasks",
        ),
        (
            ("requirements.md", "  @AC-02\n", "- **AC-02**: twice is refused\n"),
            "**AC-02**",
            "AC-02 opens a line that is no form of a requirement",
            "the matrix against the requirements",
        ),
        (
            ("requirements.md", "### UC-01: The", "| UC-01 | The"),
            "| UC-01 |",
            "UC-01 opens a line that is no form of a requirement",
            "the matrix against the requirements",
        ),
    ],
    ids=[
        "columns-of-the-changes",
        "a-kind-nobody-knows",
        "tests-under-another-name",
        "a-heading-that-is-no-task",
        "columns-of-the-matrix",
        "a-row-cut-off",
        "a-case-twice",
        "a-case-in-an-unknown-form",
        "a-case-inside-a-heading",
        "a-criterion-in-an-unknown-form",
        "a-use-case-in-an-unknown-form",
    ],
)
def test_a_changed_form_is_could_not_measure_and_never_clean(
    tmp_path: Path, edit: tuple[str, str, str], at: str, what: str, not_run: str
) -> None:
    spec = planted(tmp_path, edit)
    got = run(spec)
    line = f"{edit[0]}:{line_of(spec, edit[0], at)}: could not measure: {what}"
    assert (got.code, got.lines[:-1]) == (2, [line, f"not run: {not_run}"])


def test_a_table_without_a_source_still_holds_the_cases_to_the_tasks(
    tmp_path: Path,
) -> None:
    """The medium plan of one project: its case tables are headed `TC` and name no Source."""
    cases = CASES.replace("| ID |", "| TC |").replace("| Source |", "| Guard |")
    cases = cases.replace(TC_07, "")
    spec = write(
        tmp_path / "medium",
        {
            **{name: text for name, text in CLEAN.items() if name != "test-cases.md"},
            "test-plan.md": PLAN.replace("| TC-07 |", "| — |")
            + "\n"
            + cases.partition("\n")[2],
            "tasks.md": TASKS.replace(", TC-07", "").replace("TC-02", "TC-01"),
        },
    )
    got = run(spec)
    first = line_of(spec, "test-plan.md", "| TC-01 | an")
    assert got.lines[0] == (
        f"test-plan.md:{first}: could not measure: TC-01 to TC-06: no Source is named, so no row "
        "of the matrix is held to it"
    )
    assert got.lines[1] == (
        f"test-plan.md:{line_of(spec, 'test-plan.md', '| TC-02 | a')}: case-without-task: "
        "no task's Test requirements cite TC-02"
    )
    assert got.code == 2


def test_one_case_without_a_source_leaves_the_others_judged(tmp_path: Path) -> None:
    spec = planted(
        tmp_path,
        ("test-cases.md", "- **Source**: `UC-01` main flow; design, The job\n", ""),
        ("test-plan.md", ROW_AC_02, ROW_AC_02.replace("TC-02", "—")),
    )
    got = run(spec)
    assert [line.split(": ", 1)[1] for line in got.lines[:-1]] == [
        "could not measure: TC-07: no Source is named, so no row of the matrix is held to it",
        "trace-row: the row of AC-02 misses TC-02, whose Source names it",
    ]
    assert got.code == 2


@pytest.mark.parametrize(
    ("gone", "not_run"),
    [
        (["overview.md"], "the kind of each change, the changes against the tasks"),
        (["tasks.md"], "the changes against the tasks, the cases against the tasks"),
        (["requirements.md"], "the matrix against the requirements"),
        (
            ["test-cases.md", "test-plan.md"],
            "the matrix against the cases, the matrix against the requirements, "
            "the cases against the tasks",
        ),
    ],
    ids=["overview", "tasks", "requirements", "verification-plan"],
)
def test_a_missing_document_is_named_with_the_checks_it_left_out(
    tmp_path: Path, gone: list[str], not_run: str
) -> None:
    spec = planted(tmp_path)
    for name in gone:
        (spec / name).unlink()
    got = run(spec)
    assert got.code == 0
    assert got.lines[:-1] == [f"not run: {not_run}; absent: {', '.join(gone)}"]


def test_a_folder_with_no_document_is_no_pass(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    got = run(empty)
    assert got.code == 2
    assert got.lines[0].startswith("not run: the kind of each change, ")
    assert run(empty / "gone") == Run(
        2,
        [
            "could not measure: --spec is no folder",
            "not run: " + ", ".join(spec_lists.CHECKS),
            "--- spec-lists: 0 finding(s), 0 note(s); read nothing ---",
        ],
    )


def test_a_relative_folder_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = planted(tmp_path)
    monkeypatch.chdir(tmp_path)
    got = run(Path(spec.name))
    assert got.code == 2
    assert got.lines[0] == "could not measure: --spec is no absolute path"


def test_a_pipe_that_lacks_a_letter_still_gets_every_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows gives a pipe cp1252, which has neither the arrow of the form's column nor Greek."""
    spec = planted(
        tmp_path,
        ("overview.md", "Was → now", "Before"),
        ("tasks.md", CRITERION, f"{CRITERION}, `docs/\u03b4.md`"),
    )
    pipe = io.BytesIO()
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(pipe, encoding="cp1252"))
    assert main(["spec-lists", "--spec", str(spec)]) == 2
    printed = pipe.getvalue().decode()
    assert "has no Was → now column" in printed
    assert "docs/\u03b4.md" in printed


def test_the_run_writes_nothing(tmp_path: Path) -> None:
    spec = planted(tmp_path)
    before = {path.name: path.read_bytes() for path in spec.iterdir()}
    run(spec)
    assert {path.name: path.read_bytes() for path in spec.iterdir()} == before


def test_a_spec_with_no_change_yet_has_nothing_to_compare_there(tmp_path: Path) -> None:
    for name, table in (
        ("header", f"{CHANGES}\n|---|---|---|---|---|---|---|"),
        ("words", "None yet."),
    ):
        overview = f"# Overview\n\n## Changes after approval\n\n{table}\n"
        spec = write(tmp_path / name, {**CLEAN, "overview.md": overview})
        assert run(spec).code == 0


# --- a Medium spec on one page ------------------------------------------------------------------------


def test_a_medium_spec_keeps_its_requirements_and_cases_in_other_documents(
    tmp_path: Path,
) -> None:
    documents = {name: text for name, text in CLEAN.items() if name != "test-cases.md"}
    documents["spec.md"] = documents.pop("requirements.md")
    documents["test-plan.md"] = PLAN + "\n" + CASES.partition("\n")[2]
    spec = write(tmp_path / "medium", documents)
    assert run(spec) == Run(0, CLEAN_LINES)
    text = documents["spec.md"].replace("@AC-02", "@AC-02\n  @AC-03")
    (spec / "spec.md").write_text(text, encoding="utf-8")
    rest = "trace-row: AC-03 has no row in the matrix and stands under no Non-Coverage"
    assert_only(spec, "spec.md", "@AC-03", rest)


# --- what is printed, and hostile input --------------------------------------------------------------


def test_cases_are_printed_with_the_digits_the_spec_writes(tmp_path: Path) -> None:
    wide = {name: text.replace("TC-0", "TC-00") for name, text in CLEAN.items()}
    wide["tasks.md"] = wide["tasks.md"].replace(", TC-007", "")
    got = run(write(tmp_path / "wide", wide))
    assert got.lines[0].endswith("cite TC-007"), got.lines


def test_no_text_of_the_spec_and_no_control_character_is_printed(
    tmp_path: Path,
) -> None:
    spec = planted(
        tmp_path,
        (
            "tasks.md",
            "### Task 2: The button and the job",
            "### Task 2\x1b[31m: Sentinel",
        ),
        ("tasks.md", TASK_2_TESTS, "- **Test requirements**: TC-99 Sentinel"),
    )
    printed = "\n".join(run(spec).lines)
    assert "TC-99" in printed
    assert "\x1b" not in printed
    assert "Sentinel" not in printed


@pytest.mark.parametrize(
    "text",
    [
        "TC-1 to " * 40_000,
        "Tasks " + "1, " * 40_000,
        "tasks.md " * 40_000,
        "(" * 40_000 + ";" * 40_000,
        "Source: a\n" + " " * 40_000 + "x",
    ],
    ids=["ranges", "tasks", "documents", "parentheses", "spaces"],
)
def test_a_long_cell_is_read_in_one_pass(tmp_path: Path, text: str) -> None:
    """Each took under a second when this was written; a second pass for each character takes
    minutes."""
    updated = text.replace("\n", " ")
    spec = planted(
        tmp_path,
        ("overview.md", "`src/dates.py` |", f"{updated} |"),
        ("tasks.md", "its button is", f"{updated} its button is"),
        (
            "test-cases.md",
            "- **Expected**: the loan",
            f"{text}\n- **Expected**: the loan",
        ),
    )
    started = time.monotonic()
    run(spec)
    assert time.monotonic() - started < 20
