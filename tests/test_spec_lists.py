"""`spec-lists`: the lists one spec keeps by hand, held to each other.

A small spec about library loans, in the kit's own forms, is clean. Each fault is planted in a copy
of it, one at a time, and is reported alone; each trap is planted the same way and draws nothing.
"""

from __future__ import annotations

import contextlib
import io
import time
from collections.abc import Collection, Mapping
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


# --- what takes an id off its list, and what only looks so ------------------------------------------


def notes_of(got: Run) -> list[str]:
    return [line for line in got.lines if ": note: " in line]


def with_owners(owners: Mapping[str, str]) -> str:
    """The clean cases with a column Owner, filled in for the ids of `owners` alone."""

    def widened(line: str) -> str:
        if line == CASE_HEADER:
            return f"{line} Owner |"
        if line.startswith("|----|"):
            return f"{line}-------|"
        if line.startswith("| TC-0") and "branch" not in line:
            return f"{line} {owners.get(line[2:7], '')} |"
        return line

    return "\n".join(widened(line) for line in CASES.splitlines())


OURS = ("TC-01", "TC-02")
OTHERS = ("TC-03", "TC-04", "TC-05", "TC-06")


def owned(tmp_path: Path, others: str) -> Path:
    """TC-01 and TC-02 belong to the loans team, whose tasks cite them. No task cites TC-03 to
    TC-06, whose owner is `others`."""
    cases = with_owners(
        {one: "loans team" if one in OURS else others for one in (*OURS, *OTHERS)}
    )
    tasks = TASKS.replace(TASK_1_TESTS, "- **Test requirements**: TC-01")
    documents = {**CLEAN, "test-cases.md": cases, "tasks.md": tasks}
    return write(tmp_path / "owned", documents)


@pytest.mark.parametrize(
    "others",
    ["loans team", "**Loans team**", "loans team (at night)", "", "-", "\u2014"],
    ids=["ours", "in-bold", "with-a-remark", "empty", "hyphen", "dash"],
)
def test_an_owner_whose_cases_a_task_cites_is_no_way_out(
    tmp_path: Path, others: str
) -> None:
    """Such a team works on this spec, so each of its cases needs a task, like a case of nobody."""
    rest = "case-without-task: no task's Test requirements cite TC-03 to TC-06"
    assert_only(owned(tmp_path, others), "test-cases.md", "| TC-03 |", rest)


OWNERS_NOTE = (
    "note: no task cites any case of the owners of {}: right only when they are outside "
    "this spec or a Non-Coverage row leaves the cases out"
)


def test_cases_of_an_owner_whom_no_task_serves_are_a_note(tmp_path: Path) -> None:
    """No list says who is outside the spec, so the cases that rest on it are named."""
    spec = owned(tmp_path, "archive team")
    got = run(spec)
    line = line_of(spec, "test-cases.md", "| TC-03 |")
    said = OWNERS_NOTE.format("TC-03 to TC-06")
    assert (got.code, notes_of(got)) == (0, [f"test-cases.md:{line}: {said}"])
    assert got.lines[-1].startswith("--- spec-lists: 0 finding(s), 1 note(s); read ")


def test_tasks_that_cite_no_case_at_all_are_not_clean(tmp_path: Path) -> None:
    """With one owner for every row, nothing tells that owner from one outside the spec."""
    none = "- **Test requirements**: none yet"
    tasks = TASKS.replace(TASK_1_TESTS, none).replace(TASK_2_TESTS, none)
    left = "case-without-task: no task's Test requirements cite {}"
    spec = write(tmp_path / "no-owner", {**CLEAN, "tasks.md": tasks})
    rest = left.format("TC-01 to TC-07")
    assert_only(spec, "test-cases.md", "| TC-01 |", rest)
    cases = with_owners(dict.fromkeys((*OURS, *OTHERS), "loans team"))
    (spec / "test-cases.md").write_text(cases, encoding="utf-8")
    got = run(spec)
    assert (got.code, [line.split(": ", 1)[1] for line in got.lines[:-1]]) == (
        1,
        [left.format("TC-07"), OWNERS_NOTE.format("TC-01 to TC-06")],
    )


NO_TASK_FOR_TC_07 = ("tasks.md", ", TC-07", "")
TC_07_LEFT = "case-without-task: no task's Test requirements cite TC-07"
MATRIX = "## Traceability Matrix"


@pytest.mark.parametrize(
    "edit",
    [
        (
            "test-cases.md",
            "| TC-09, a loan",
            "| the job at night | Low | covered elsewhere by TC-07 | the librarian |\n"
            "| TC-09, a loan",
        ),
        (
            "test-cases.md",
            "| TC-09, a loan",
            "| the job at night | Low | covered elsewhere by\nTC-07 | the librarian |\n"
            "| TC-09, a loan",
        ),
        (
            "test-cases.md",
            "## Non-Coverage\n",
            "## Non-Coverage\n\n- the job at night: covered elsewhere by TC-07\n",
        ),
        (
            "test-cases.md",
            "## Non-Coverage\n",
            "## Non-Coverage\n\n- the job at night: covered elsewhere by\n  TC-07 and its log\n",
        ),
        (
            "test-cases.md",
            "## Non-Coverage\n",
            "## Non-Coverage\n\n- the job at night\n  - TC-07 shows the same\n",
        ),
        (
            "test-cases.md",
            "## Non-Coverage\n",
            "## Non-Coverage\n\n| Condition | Covered by | Why |\n|---|---|---|\n"
            "| the job at night | TC-07 | it is the same job |\n",
        ),
        (
            "test-cases.md",
            "## Non-Coverage\n",
            "## Non-Coverage\n\nTC-07 shows the job at night as well.\n",
        ),
        (
            "test-plan.md",
            MATRIX,
            f"**Unowned cases**: None. TC-07 went to Task 2.\n\n{MATRIX}",
        ),
        (
            "test-plan.md",
            MATRIX,
            f"**Unowned cases:** none, and TC-07 is the last one.\n\n{MATRIX}",
        ),
        (
            "test-plan.md",
            MATRIX,
            "**Unowned cases**: TC-06, run by the archive team\n\n"
            f"TC-07 waits for its hour.\n\n{MATRIX}",
        ),
    ],
    ids=[
        "the-cover-in-a-row",
        "the-cover-in-a-row-that-wraps",
        "the-cover-in-an-item",
        "the-cover-in-an-item-that-wraps",
        "the-cover-in-an-item-below-another",
        "the-cover-in-a-column",
        "the-cover-in-a-sentence",
        "beside-none",
        "behind-none-and-a-comma",
        "below-the-unowned-cases",
    ],
)
def test_a_case_that_is_only_spoken_of_still_needs_a_task(
    tmp_path: Path, edit: tuple[str, str, str]
) -> None:
    """The form itself asks for `covered elsewhere by <id>`: the case named there is the cover."""
    spec = planted(tmp_path, NO_TASK_FOR_TC_07, edit)
    assert_only(spec, "test-cases.md", "#### TC-07", TC_07_LEFT)


def test_a_requirement_that_a_reason_names_still_needs_a_row(tmp_path: Path) -> None:
    row = "| the page at night | Low | covered elsewhere by `NFR-01` | the librarian |"
    spec = planted(
        tmp_path,
        ("test-plan.md", NFR_ROW, ""),
        ("test-cases.md", "| TC-09, a loan", f"{row}\n| TC-09, a loan"),
    )
    rest = "trace-row: NFR-01 has no row in the matrix and stands under no Non-Coverage"
    assert_only(spec, "requirements.md", "`NFR-01`", rest)


@pytest.mark.parametrize(
    "section",
    [
        "| # | Condition | Risk band | **Why not covered** |\n|---|---|---|---|\n"
        "| 1 | TC-07, the job at night | Low | TC-02 shows the same |",
        "| Id | Condition | Reason |\n|---|---|---|\n"
        "| N1 | TC-07, the job at night | TC-02 shows the same |",
        "| What | Accepted by |\n|---|---|\n| TC-07 | the librarian |",
        "- TC-07, the job at night: TC-02 shows the same",
        "1. **`TC-06`** and `TC-07`: TC-02 shows the same",
    ],
    ids=[
        "a-number-in-front",
        "an-id-in-front",
        "no-reason",
        "an-item",
        "a-list-of-ids",
    ],
)
def test_what_non_coverage_is_about_needs_no_task(tmp_path: Path, section: str) -> None:
    cases = f"{CASES.partition('## Non-Coverage')[0]}## Non-Coverage\n\n{section}\n"
    last = "TC-05" if "TC-06" in section else "TC-06"
    tasks = TASKS.replace(", TC-07", "").replace("TC-03 to TC-06", f"TC-03 to {last}")
    documents = {**CLEAN, "test-cases.md": cases, "tasks.md": tasks}
    assert run(write(tmp_path / "left-out", documents)) == Run(0, CLEAN_LINES)


# What a row of Non-Coverage says in front of its reason, the cases that no task cites beside it, and
# those of them that the row only mentions.
MENTIONED: dict[str, tuple[str, tuple[str, ...], str]] = {
    "beyond-a-case": ("50 loans in one night, beyond TC-07 | Low", ("TC-07",), "TC-07"),
    "beside-the-band": ("the job on a holiday | Low, as TC-07", ("TC-07",), "TC-07"),
    "behind-another-case": (
        "TC-06 on a holiday, beyond TC-07 | Low",
        ("TC-06", "TC-07"),
        "TC-07",
    ),
    "behind-a-use-case": ("`UC-01` beyond TC-07 | Low", ("TC-07",), "TC-07"),
    "behind-a-colon": ("`UC-01`: TC-07 is one night | Low", ("TC-07",), "TC-07"),
    "in-brackets": ("`UC-01` (TC-07) on a holiday | Low", ("TC-07",), "TC-07"),
    "several": (
        "what TC-03 to TC-05 and TC-07 leave open | Low",
        ("TC-03", "TC-04", "TC-05", "TC-07"),
        "TC-03 to TC-05, TC-07",
    ),
    "a-number-in-a-title": (
        "TC-05 \u2014 7 loans of one child | Low",
        ("TC-05", "TC-06", "TC-07"),
        "TC-06, TC-07",
    ),
}
MENTIONED_NOTE = (
    "note: no task cites {}, which a cell under Non-Coverage only mentions: right only when the "
    "row leaves the case out, not when it says what the case covers"
)


def with_a_row(
    tmp_path: Path, front: str, uncited: Collection[str] = (), below: str = ""
) -> Path:
    """The clean spec with one more row under Non-Coverage, which opens with `front`, and `below`
    under it. Its tasks cite every case but `uncited`."""
    cited = [one for one in (*OURS, *OTHERS, "TC-07") if one not in uncited]
    tasks = TASKS.replace(
        TASK_1_TESTS, f"- **Test requirements**: {', '.join(cited)}"
    ).replace(TASK_2_TESTS, "- **Test requirements**: None: Task 1 has them")
    row = f"| {front} | not worth the time | the librarian |\n"
    cases = f"{CASES}{row}{below}"
    documents = {**CLEAN, "tasks.md": tasks, "test-cases.md": cases}
    return write(tmp_path / "with-a-row", documents)


@pytest.mark.parametrize(
    ("front", "uncited", "named"), MENTIONED.values(), ids=MENTIONED
)
def test_a_case_that_a_cell_only_mentions_is_a_note(
    tmp_path: Path, front: str, uncited: tuple[str, ...], named: str
) -> None:
    """Such a row says what the case covers, and then a task has to run it, or it leaves the case out.
    Only a reader can tell, so this sets no exit code."""
    spec = with_a_row(tmp_path, front, uncited)
    at = "#### TC-07" if named == "TC-07" else f"| {named[:5]} |"
    line = line_of(spec, "test-cases.md", at)
    assert run(spec) == Run(
        0,
        [
            f"test-cases.md:{line}: {MENTIONED_NOTE.format(named)}",
            f"--- spec-lists: 0 finding(s), 1 note(s); {READ}",
        ],
    )


@pytest.mark.parametrize(
    "condition",
    [
        "TC-06 and TC-07 at night",
        "`TC-06`, `07`: at night",
        "TC-06 to 07 at night",
        "TC-06 through TC-07, at night",
        "TC-06 \u2013 07 and their letters",
        "`AC-02a`; TC-06 or TC-07",
        "[TC-06/TC-07](#c-02) at night",
    ],
)
def test_the_cases_that_a_cell_opens_with_need_no_task(
    tmp_path: Path, condition: str
) -> None:
    spec = with_a_row(tmp_path, f"{condition} | Low", ("TC-06", "TC-07"))
    assert run(spec) == Run(0, CLEAN_LINES)


@pytest.mark.parametrize(
    "front", [front for front, _, _ in MENTIONED.values()], ids=MENTIONED
)
def test_a_case_that_a_task_cites_may_be_mentioned(tmp_path: Path, front: str) -> None:
    assert run(with_a_row(tmp_path, front)) == Run(0, CLEAN_LINES)


@pytest.mark.parametrize(
    "below",
    [
        "| TC-07, its letter | Low | it sends none yet | the librarian |\n",
        "\n- TC-07, its letter: it sends none yet\n",
        "\n**Unowned cases**: TC-07, run by the archive team\n",
    ],
    ids=["another-row", "an-item", "an-unowned-case"],
)
def test_a_case_that_the_spec_gives_up_as_well_may_be_mentioned(
    tmp_path: Path, below: str
) -> None:
    front = "50 loans in one night, beyond TC-07 | Low"
    assert run(with_a_row(tmp_path, front, ("TC-07",), below)) == Run(0, CLEAN_LINES)


@pytest.mark.parametrize(
    "condition", ["loans of a week, beyond TC-05", "TC-01, 03 loans in one week"]
)
def test_a_row_of_non_coverage_takes_no_case_from_its_owner(
    tmp_path: Path, condition: str
) -> None:
    """A mentioned case stays with its owner's others: either the owner is outside the spec or the
    row leaves the case out. A number in front of another word is no case at all."""
    spec = owned(tmp_path, "archive team")
    row = f"| {condition} | Low | not worth the time | the librarian |"
    with (spec / "test-cases.md").open("a", encoding="utf-8", newline="\n") as cases:
        cases.write(f"\n{row}\n")
    got = run(spec)
    said = [line.split(": ", 1)[1] for line in notes_of(got)]
    assert (got.code, said) == (0, [OWNERS_NOTE.format("TC-03 to TC-06")])


def test_a_note_on_one_case_hides_no_finding_on_another(tmp_path: Path) -> None:
    front = "50 loans in one night, beyond TC-07 | Low"
    got = run(with_a_row(tmp_path, front, ("TC-06", "TC-07")))
    assert (got.code, [line.split(": ", 1)[1] for line in got.lines[:-1]]) == (
        1,
        [
            "case-without-task: no task's Test requirements cite TC-06",
            MENTIONED_NOTE.format("TC-07"),
        ],
    )


UC_01 = "### UC-01: The nightly job closes overdue loans"
NFR_02 = "- **`NFR-02` Scalability**: N/A"


@pytest.mark.parametrize(
    ("old", "new", "missing"),
    [
        (UC_01, f"{UC_01}\n\n### UC-02: Renew a loan after a dropped call", "UC-02"),
        (UC_01, f"{UC_01}\n\n### UC-02: Retired members keep their loans", "UC-02"),
        (UC_01, f"{UC_01}\n\n### UC-02: Dropped, late and lost books", "UC-02"),
        (UC_01, f"{UC_01}\n\n### UC-02: Dropped-off books are returned", "UC-02"),
        (NFR_02, "- **`NFR-02` Calls**: a dropped one is back within 3 s", "NFR-02"),
        (NFR_02, "- **`NFR-02` Calls**: dropped ones are back within 3 s", "NFR-02"),
        (NFR_02, "- **`NFR-02` Calls**: dropped: at most 1 in 1,000", "NFR-02"),
        (NFR_02, "- **`NFR-02` Dates**: a loan without one shows N/A", "NFR-02"),
        (NFR_02, "| NFR-02 | Dates | none is empty | metric | N/A |", "NFR-02"),
    ],
    ids=[
        "inside-a-title",
        "opening-a-title",
        "opening-a-list",
        "opening-a-word",
        "inside-a-target",
        "opening-a-target",
        "the-name-of-a-number",
        "n-a-inside-a-target",
        "n-a-in-another-column",
    ],
)
def test_a_status_word_in_its_text_takes_no_requirement_off_the_list(
    tmp_path: Path, old: str, new: str, missing: str
) -> None:
    spec = planted(tmp_path, ("requirements.md", old, new))
    rest = f"trace-row: {missing} has no row in the matrix and stands under no Non-Coverage"
    assert_only(spec, "requirements.md", new.rpartition("\n")[2], rest)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (UC_01, f"{UC_01}\n\n### UC-02: retired 2026-01-13, the job does it"),
        (UC_01, f"{UC_01}\n\n### UC-02 (dropped, CH-02): The letter"),
        (UC_01, f"{UC_01}\n\n### UC-02 \u2014 withdrawn with CH-02"),
        (UC_01, f"{UC_01}\n\n### UC-02: The letter \u2014 dropped (CH-02)"),
        (NFR_02, "- **`NFR-02` retired.** One loan is renewed at a time."),
        (NFR_02, "- **`NFR-02` Scalability**: dropped on 2026-01-13"),
        (NFR_02, "- **`NFR-02` Scalability:** N/A: one loan at a time"),
        (NFR_02, "- `NFR-02` \u2014 Scalability: N/A (one loan at a time)"),
        (NFR_02, "- **NFR-02**: N/A beyond NFR-01"),
        (NFR_02, "| NFR-02 | Scalability | N/A |"),
        (
            NFR_02,
            f"{NFR_02}\n\nAC-03 was dropped with CH-02, and its scenario with it.",
        ),
    ],
    ids=[
        "a-date",
        "a-change-in-brackets",
        "a-change",
        "behind-the-title",
        "the-word-alone",
        "in-place-of-a-target",
        "n-a-with-a-reason",
        "n-a-behind-a-dash-and-a-name",
        "n-a-without-a-name",
        "n-a-in-a-row",
        "in-a-sentence",
    ],
)
def test_a_status_beside_its_id_takes_a_requirement_off_the_list(
    tmp_path: Path, old: str, new: str
) -> None:
    spec = planted(tmp_path, ("requirements.md", old, new))
    assert run(spec) == Run(0, CLEAN_LINES)


TC_07_TITLE = "#### TC-07 \u2014 The nightly job closes a loan a day overdue"


@pytest.mark.parametrize(
    ("title", "gone"),
    [
        ("Dropped calls: the nightly job goes on", False),
        ("Dropped by the network, the job goes on", False),
        ("retired 2026-01-13: the nightly job", True),
        ("dropped (CH-02): the nightly job", True),
        ("withdrawn", True),
    ],
)
def test_a_title_that_opens_with_a_status_word_is_told_from_a_status(
    tmp_path: Path, title: str, gone: bool
) -> None:
    new = f"#### TC-07 \u2014 {title}"
    spec = planted(tmp_path, NO_TASK_FOR_TC_07, ("test-cases.md", TC_07_TITLE, new))
    if gone:
        assert run(spec) == Run(0, CLEAN_LINES)
    else:
        assert_only(spec, "test-cases.md", new, TC_07_LEFT)


@pytest.mark.parametrize(
    ("cell", "gone"),
    [
        ("(dropped, CH-02) TC-06", True),
        ("TC-06 (retired)", True),
        ("~~TC-06~~ dropped 2026-01-13", True),
        ("TC-06, after a dropped call", False),
        ("TC-06, for fines#TC-40 (dropped)", False),
    ],
)
def test_a_row_is_gone_where_its_first_cell_puts_the_status_beside_the_id(
    tmp_path: Path, cell: str, gone: bool
) -> None:
    spec = planted(
        tmp_path,
        ("tasks.md", "TC-03 to TC-06", "TC-03 to TC-05"),
        ("test-cases.md", "| TC-06 |", f"| {cell} |"),
    )
    if gone:
        assert run(spec) == Run(0, CLEAN_LINES)
    else:
        rest = "case-without-task: no task's Test requirements cite TC-06"
        assert_only(spec, "test-cases.md", f"| {cell} |", rest)


@pytest.mark.parametrize(
    ("form", "unread"),
    [
        ("- **TC-10**: the letter says no (`AC-02`)", "TC-10"),
        (
            "| Case | Expected | Source |\n|---|---|---|\n"
            "| TC-10 | the letter says no | `AC-02` |",
            "TC-10",
        ),
        (
            "| ID | Expected | Source |\n|---|---|---|\n"
            "| TC-10, TC-11 | two letters say no | `AC-02` |",
            "TC-10, TC-11",
        ),
        ("- **TC-07** and `TC-10`: the letter says no", "TC-10"),
        ("| Cases | Level |\n|---|---|\n| TC-07 to TC-10 | unit |", "TC-10"),
        ("#### The letter says no (TC-10)", "TC-10"),
        ("#### TC-08, TC-10 \u2014 Two letters say no", "TC-10"),
        ("#### Dropped calls (TC-10)", "TC-10"),
        ("#### Dropped: a call at night (TC-10)", "TC-10"),
    ],
    ids=[
        "an-item",
        "a-table-headed-otherwise",
        "a-row-for-two",
        "beside-one-that-is-read",
        "in-a-range-with-others",
        "a-heading-that-ends-with-it",
        "a-heading-for-two",
        "a-heading-that-opens-with-a-status-word",
        "a-status-word-that-is-not-beside-the-id",
    ],
)
def test_a_case_in_a_form_that_is_not_read_is_never_clean(
    tmp_path: Path, form: str, unread: str
) -> None:
    """No task and no row of the matrix cites it, which is the very gap this command looks for."""
    spec = planted(
        tmp_path, ("test-cases.md", "## Non-Coverage\n", f"{form}\n\n## Non-Coverage\n")
    )
    got = run(spec)
    line = line_of(spec, "test-cases.md", "TC-10")
    what = f"{unread} stands in a line that is neither a case's row nor its block"
    assert (got.code, got.lines[:-1]) == (
        2,
        [
            f"test-cases.md:{line}: could not measure: {what}",
            "not run: the matrix against the cases, the cases against the tasks",
        ],
    )


@pytest.mark.parametrize(
    "text",
    [
        "- TC-07 and TC-02 share a loan",
        "| Cases | Level |\n|---|---|\n| TC-01 to TC-06 | unit |",
        "- TC-02b is the second half of TC-02",
        "- TC-08 stood here",
        "- TC-09 waits for a closed branch",
        "- TC-10: dropped with CH-02",
        "#### (dropped, CH-02) TC-10",
        "TC-10 was dropped on 2026-01-13.",
        "```\nTC-10 is an example\n```",
        "- fines#TC-10 looks at the fee",
        "#### The fee, as in fines#TC-10",
    ],
    ids=[
        "defined",
        "a-range",
        "a-part-of-a-case",
        "retired",
        "not-covered",
        "marked-behind",
        "marked-in-front",
        "ended-in-a-sentence",
        "code",
        "another-specs",
        "another-specs-in-a-heading",
    ],
)
def test_a_line_that_opens_with_a_case_accounted_for_is_no_unread_form(
    tmp_path: Path, text: str
) -> None:
    spec = planted(
        tmp_path, ("test-cases.md", "## Non-Coverage\n", f"{text}\n\n## Non-Coverage\n")
    )
    assert run(spec) == Run(0, CLEAN_LINES)


@pytest.mark.parametrize(
    "title",
    ["14 days overdue, a loan is closed at night", "What TC-10 of old left open"],
    ids=["a-number", "another-case"],
)
def test_the_title_of_a_case_names_no_second_one(tmp_path: Path, title: str) -> None:
    """A dash and a number behind the id are no range, and a case that a title speaks of may be gone."""
    new = f"#### TC-07 \u2014 {title}"
    spec = planted(tmp_path, ("test-cases.md", TC_07_TITLE, new))
    assert run(spec) == Run(0, CLEAN_LINES)


# --- what is only a note ------------------------------------------------------------------------------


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
        "dropped" + " " * 40_000 + "x",
    ],
    ids=["ranges", "tasks", "documents", "parentheses", "spaces", "status"],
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
        ("test-cases.md", "| TC-06 |", f"| TC-06 {updated} |"),
        ("test-cases.md", "| TC-09, a", f"| TC-09 {updated}, a"),
        ("requirements.md", "Scalability**: N/A", f"Scalability**: {updated}"),
    )
    started = time.monotonic()
    run(spec)
    assert time.monotonic() - started < 20
