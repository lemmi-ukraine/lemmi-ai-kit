"""`brief-check`, the brief lint: one brief cut for one stream of a multi-service plan, held to the
bullets of its Service section and to the workspace's team map.

Every case starts from B0, the three-service copy `tests/test_spec_check.py` makes, and runs the
CLI in process on one of the fixture's four briefs (multi-service-specs#FF-7). The clean runs come
first: they are the negative control of every plant below, so a lint that checks nothing cannot pass
both. Then one planted copy per kind and per field, each asserting the exact finding it gives; the
briefs that get no verdict and the inputs the lint cannot measure, each told apart from the other;
the paths that leave the workspace, which are reported and never opened; what the lint prints; and
last the kind census, which holds `brief_check.KINDS` to the kinds the planted cases assert.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

import pytest
from test_assets import _FORBIDDEN as HYGIENE  # pyright: ignore[reportPrivateUsage]
from test_spec_check import (
    BRIEFS,
    MAP_FILE,
    SPEC,
    Printed,
    Run,
    _link_to,  # pyright: ignore[reportPrivateUsage]
    assert_no_finding,
    assert_unmeasured,
    cases_no_test_names,
    copy_three_service,
    drop_team_map,
    git_init,
    kind_census,
    line_of,
    plant_line,
    refuse_stat,
    spec_of,
    to_old_layout,
    to_specs_layout,
)

from lemmi_ai_kit import brief_check, workspace
from lemmi_ai_kit.cli import (
    _build_parser,  # pyright: ignore[reportPrivateUsage]
    main,
)

S1, S2, S3, S4 = BRIEFS
S3_SHOWN = (
    f"{SPEC}/briefs/{S3}"  # the billing brief as brief-check prints it, root-relative
)
SERVICE_HEADING = "## Service"

# The lines of the billing brief the plants replace, exactly as the fixture writes them.
S3_GOAL = "billing reads OrderPlaced as C1 v2 and issues invoices from it."
S3_FILES = "- Files: `billing/AGENTS.md` (the repository's rules)"
S3_REPOSITORY = "- Repository: billing"
S3_TEAM_ROW = (
    "- Team-map row: | billing | - | C# | billing/AGENTS.md "
    "| `dotnet test` | billing-api@v1 | orders-events@v1 |"
)
S3_RULES = "- Rules file: billing/AGENTS.md"
S3_CONTRACTS = "- Contracts: produces C2@v1; consumes C1@v2 (changed)"
S3_TESTS = (
    "- Contract tests: C1: orders/tests/contracts/c1/ "
    "(written by billing, shipping; run by orders)"
)
S3_SCOPE = (
    "- Write scope: billing/src/invoices/, billing/tests/invoices/, "
    "billing/.scratch/S3/ (scratch)"
)
S3_PRS = (
    "- Predecessor pull requests: orders#40 (publishes C1's contract test), "
    "orders#41 (adds C1 v2)"
)
S3_REVISION = "- Spec revision: three-service@3f2a91c"
# And of the contract-first brief, which has no predecessor.
S1_CONTRACTS = "- Contracts: produces C1@v2 (changed); consumes none"
S1_STREAMS = "- Predecessor streams: none"
S1_PRS = "- Predecessor pull requests: none"
S1_TEAM_ROW = (
    "- Team-map row: | orders | team-orders | Python | orders/AGENTS.md "
    "| `uv run pytest` | orders-events@v1 | - |"
)
# The lookup bullet each fixture brief carries after its row (team-map-on-demand-lookup#R15): the
# kit's team-map command in a code span, every path filled in, as the orchestrator fills the brief
# template's; synthetic absolute POSIX paths, under no home folder and with no drive letter.
LOOKUP_FIELD = "- Team-map lookup: "
LOOKUP_COMMAND = (
    'uv run --no-project --directory "/opt/kit-core/src" python -B -m lemmi_ai_kit '
    'team-map --workspace "/srv/three-service"'
)
S1_LOOKUP = f"{LOOKUP_FIELD}`{LOOKUP_COMMAND} --service orders`"
S3_LOOKUP = f"{LOOKUP_FIELD}`{LOOKUP_COMMAND} --service billing`"

# multi-service-specs#F10: an ordinary brief, the skeleton of the brief template with no Service
# section, its Files bullet citing a path.
SINGLE_REPO_BRIEF = """\
# Brief: billing rounds an invoice once

## Goal (one concern)
billing rounds each invoice line once, at the end.
**Problem:** billing rounds every line, so a total can drift by a cent.
**Value:** an invoice totals exactly what the customer is charged.

## Context (so you don't re-explore the repo)
- Files: `{files}` (the path the work starts from)

## Definition of done (self-checkable)
- billing's tests pass.
"""

SCAN_PREFIX = "--- brief-check: "
# multi-service-specs#CL-24's scan-surface line, on a run that read its brief.
SCAN_RE = re.compile(
    r"--- brief-check: (?P<blockers>[0-9]+) blocker\(s\); read 1 brief, "
    r"(?P<fields>[0-9]+) fields, (?P<paths>[0-9]+) paths, (?P<rows>[0-9]+) team-map rows ---"
)
NO_VERDICT = "no verdict"
COULD_NOT_MEASURE = "could not measure"
TEAM_MAP_ROWS = "4"  # orders, billing, shipping and payments

# The kind each planted case asserts, by case. A planted test reads its own row through
# `assert_one_finding`, so a row cannot name a kind its test does not see printed; the kind census
# (multi-service-specs#TC-605) holds the union of the rows to `brief_check.KINDS`, so a kind
# declared without a plant turns the suite red. A kind added to the module adds its plants' rows
# here.
PLANTED_KINDS: dict[str, frozenset[str]] = {
    "multi-service-specs#TC-333": frozenset({"missing-field"}),
    "multi-service-specs#TC-334": frozenset({"missing-field"}),
    "multi-service-specs#TC-335": frozenset({"missing-field"}),
    "multi-service-specs#TC-336": frozenset({"missing-field"}),
    "multi-service-specs#TC-337": frozenset({"missing-field"}),
    "multi-service-specs#C-311 empty bullet": frozenset({"missing-field"}),
    "multi-service-specs#TC-338": frozenset({"unpinned-contract"}),
    "multi-service-specs#TC-339": frozenset({"unpinned-contract"}),
    "multi-service-specs#TC-340": frozenset({"unpinned-contract"}),
    "multi-service-specs#TC-341": frozenset({"no-contract-test"}),
    "multi-service-specs#C-313 two entries": frozenset({"unresolved-path"}),
    "multi-service-specs#TC-342": frozenset({"no-scratch"}),
    "multi-service-specs#TC-343": frozenset({"no-predecessor-prs"}),
    "multi-service-specs#TC-345": frozenset({"bad-revision"}),
    "multi-service-specs#TC-347": frozenset({"unresolved-path"}),
    "multi-service-specs#C-317 nested Files item": frozenset({"unresolved-path"}),
    "multi-service-specs#C-317 spans that are no path": frozenset({"unresolved-path"}),
    "multi-service-specs#C-317 fenced example": frozenset({"unresolved-path"}),
    "multi-service-specs#TC-348": frozenset({"unresolved-path"}),
    "multi-service-specs#TC-349": frozenset({"unresolved-path"}),
    "multi-service-specs#TC-351": frozenset({"path-without-repository"}),
    "multi-service-specs#TC-352": frozenset({"path-without-repository"}),
    "multi-service-specs#C-607 no repository folder": frozenset(
        {"path-without-repository"}
    ),
    "multi-service-specs#TC-362": frozenset({"path-outside-workspace"}),
    "multi-service-specs#TC-363": frozenset({"path-outside-workspace"}),
    "multi-service-specs#TC-364": frozenset({"path-outside-workspace"}),
    "multi-service-specs#TC-611": frozenset({"write-outside-repository"}),
    "team-map-on-demand-lookup#TC-57": frozenset({"missing-field"}),
    "team-map-on-demand-lookup#TC-58": frozenset({"missing-field"}),
    "team-map-on-demand-lookup#TC-59": frozenset({"lookup-service-unknown"}),
}


# --- running brief-check and reading what it prints -------------------------------------------


def run_brief_check(
    capsys: pytest.CaptureFixture[str], brief: Path | str, ws: Path | str
) -> Run:
    """`brief-check <brief> --workspace <ws>` in process, as `tests/test_cli.py` runs the CLI.

    A refusal by the parser comes back as its exit code with its message on stderr, so a case run
    where the subcommand does not exist fails on what it asserts instead of stopping the run."""
    try:
        code = main(["brief-check", str(brief), "--workspace", str(ws)])
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else 2
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def scan_of(run: Run) -> re.Match[str]:
    """The run's one scan-surface line, read in the form of a run that read its brief."""
    scans = [line for line in run.lines if line.startswith(SCAN_PREFIX)]
    assert len(scans) == 1, f"not one scan-surface line: {run.out!r}"
    match = SCAN_RE.fullmatch(scans[0])
    assert match is not None, scans[0]
    return match


def assert_one_finding(
    run: Run, case: str, subject: str | None = None, line: int | None = None
) -> Printed:
    """Exit 1 and exactly one finding: a Blocker of the kind the plant table gives `case`, in the
    billing brief unless the caller reads another, naming `subject` and at `line` when given."""
    assert run.code == 1, f"exit {run.code}: {run.out}{run.err}"
    marked = [line for line in run.lines if " BLOCKER " in line or " MAJOR " in line]
    assert len(run.findings) == len(marked) == 1, run.out
    (finding,) = run.findings
    (kind,) = PLANTED_KINDS[case]
    assert (finding.severity, finding.kind) == ("BLOCKER", kind), (case, finding)
    if subject is not None:
        assert finding.subject == subject, (case, finding)
    if line is not None:
        assert finding.line == line, (case, finding)
    return finding


def assert_no_verdict(run: Run) -> None:
    """Exit 2 told apart from could not measure: the words say which (multi-service-specs#C-319)."""
    assert run.code == 2, f"exit {run.code}: {run.out}{run.err}"
    assert NO_VERDICT in run.out, run.out
    assert COULD_NOT_MEASURE not in run.out + run.err, run.out
    assert_no_finding(run)


def assert_unmeasured_brief(run: Run, *named: str) -> list[str]:
    """Exit 2, `could not measure` lines naming each of `named`, and no `no verdict`
    (multi-service-specs#C-320)."""
    lines = assert_unmeasured(run, *named)
    assert NO_VERDICT not in run.out, run.out
    return lines


# --- planting --------------------------------------------------------------------------------


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def write_lines(path: Path, lines: Iterable[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def brief_path(ws: Path, name: str) -> Path:
    return spec_of(ws) / "briefs" / name


def cite_in_files(brief: Path, *paths: str) -> int:
    """The billing brief's Files bullet with each of `paths` added as a backticked path; the
    bullet's line."""
    cited = "".join(f", `{path}`" for path in paths)
    return plant_line(brief, S3_FILES, [f"{S3_FILES}{cited}"])


def write_single_repo_brief(ws: Path, files: str) -> Path:
    """multi-service-specs#F10, at `<spec>/single-repo-brief.md`, its Files bullet citing `files`."""
    brief = spec_of(ws) / "single-repo-brief.md"
    brief.write_text(
        SINGLE_REPO_BRIEF.format(files=files), encoding="utf-8", newline="\n"
    )
    return brief


# --- the clean briefs ------------------------------------------------------------------------


@pytest.mark.parametrize("name", BRIEFS)
def test_each_fixture_brief_passes_with_no_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """multi-service-specs#TC-332

    The four briefs are the reachable rows of the case's decision table: no predecessor and one,
    a changed contract produced and consumed, a contract test marked as published and one that
    exists. Every plant below starts from one of them, so a lint that checks nothing cannot pass
    both this case and those.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, name)
    assert read_lines(brief).count(SERVICE_HEADING) == 1, (
        f"{name} has no Service section"
    )
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)
    assert scan_of(run)["rows"] == TEAM_MAP_ROWS


# --- one planted copy per field and kind ------------------------------------------------------


@pytest.mark.parametrize(
    ("case", "bullet", "label"),
    [
        ("multi-service-specs#TC-333", S3_REPOSITORY, "Repository"),
        ("multi-service-specs#TC-334", S3_RULES, "Rules file"),
        ("multi-service-specs#TC-335", S3_SCOPE, "Write scope"),
        ("multi-service-specs#TC-336", S3_REVISION, "Spec revision"),
    ],
)
def test_the_billing_brief_without_a_required_bullet_is_missing_field(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    bullet: str,
    label: str,
) -> None:
    """multi-service-specs#TC-333, multi-service-specs#TC-334, multi-service-specs#TC-335,
    multi-service-specs#TC-336

    Exactly one finding each: a missing Repository fires no `write-outside-repository`, a missing
    Write scope no `no-scratch` and a missing Spec revision no `bad-revision`, because each of
    those needs the bullet to judge. A missing bullet is reported at the Service heading.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    plant_line(brief, bullet, [])
    run = run_brief_check(capsys, brief, ws)
    finding = assert_one_finding(run, case, label, line_of(brief, SERVICE_HEADING))
    assert finding.file == S3_SHOWN, finding


@pytest.mark.parametrize(
    ("bullet", "label"),
    [
        (S1_CONTRACTS, "Contracts"),
        (S1_STREAMS, "Predecessor streams"),
        (S1_PRS, "Predecessor pull requests"),
        (S1_TEAM_ROW, "Team-map row"),
    ],
)
def test_the_contract_first_brief_without_a_required_bullet_is_missing_field(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bullet: str, label: str
) -> None:
    """multi-service-specs#TC-337

    The Team-map row is required too, and its content is not compared with the team map: a brief
    is frozen when it is dispatched (multi-service-specs#CL-26).
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S1)
    plant_line(brief, bullet, [])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#TC-337", label, line_of(brief, SERVICE_HEADING)
    )


def test_a_team_map_row_that_differs_from_the_team_map_is_not_compared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-337

    The row travels in the brief so that a worker started inside the repository can read it, and
    the brief is frozen at dispatch, so a row that differs from the team map's own in every cell
    is no finding (multi-service-specs#CL-26). Its Rules file cell names a file that does not
    exist: the row is no path the lint looks up. The brief without the bullet is the control above.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    row = (
        "- Team-map row: | billing | team-billing | Go | billing/RULES.md "
        "| `go test` | billing-api@v2 | - |"
    )
    plant_line(brief, S3_TEAM_ROW, [row])
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)


def test_an_empty_bullet_is_missing_field_at_its_own_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-311

    A bullet written with nothing after its colon carries no value, so it is missing; the
    finding is at the bullet, which is there to be filled.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_REPOSITORY, ["- Repository:"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#C-311 empty bullet", "Repository", line
    )


@pytest.mark.parametrize(
    ("case", "contracts", "named"),
    [
        (
            "multi-service-specs#TC-338",
            "- Contracts: produces C2; consumes C1@v2 (changed)",
            "C2",
        ),
        (
            "multi-service-specs#TC-339",
            "- Contracts: produces C2@v1; consumes C1 (changed)",
            "C1",
        ),
        (
            "multi-service-specs#TC-340",
            "- Contracts: produces C2@v1; consumes C1@latest (changed)",
            "C1",
        ),
    ],
)
def test_a_contract_without_a_pinned_version_is_unpinned_contract(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    contracts: str,
    named: str,
) -> None:
    """multi-service-specs#TC-338, multi-service-specs#TC-339, multi-service-specs#TC-340

    Only a version in the spec's version form pins a contract, so `@latest` pins nothing
    (multi-service-specs#CL-27). The billing brief's clean run is the negative.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_CONTRACTS, [contracts])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, case, named, line)


def test_a_changed_contract_without_a_contract_test_entry_is_no_contract_test(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-341

    Contract tests is not a required bullet, so its absence is no `missing-field`; the clean
    billing brief, with no entry for its unchanged C2, is the negative.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    plant_line(brief, S3_TESTS, [])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#TC-341", "C1", line_of(brief, S3_CONTRACTS)
    )


def test_two_entries_under_contract_tests_are_each_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-313

    Entries are separated by commas outside parentheses, so the commas inside an entry's own
    parentheses split nothing. Both contracts of the brief are marked changed and both have an
    entry, so the one finding is the second entry's path, which does not exist: that path was read.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    changed = "- Contracts: produces C2@v1 (changed); consumes C1@v2 (changed)"
    plant_line(brief, S3_CONTRACTS, [changed])
    second = "C2: billing/tests/contracts/c2/ (written by shipping; run by billing)"
    line = plant_line(brief, S3_TESTS, [f"{S3_TESTS}, {second}"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run,
        "multi-service-specs#C-313 two entries",
        "billing/tests/contracts/c2/",
        line,
    )


def test_a_write_scope_with_no_scratch_folder_is_no_scratch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-342"""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_SCOPE, [S3_SCOPE.removesuffix(" (scratch)")])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-342", "Write scope", line)


def test_predecessor_streams_with_no_predecessor_pull_requests_is_a_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-343

    The finding is on the bullet that says `none`, and names it by its label: the brief's own
    words are not echoed.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_PRS, ["- Predecessor pull requests: none"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#TC-343", "Predecessor pull requests", line
    )


def test_pull_requests_with_no_predecessor_stream_are_allowed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-344

    A stream may wait on pull requests from outside the plan (multi-service-specs#CL-28); the
    reverse fires, in the case above.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S1)
    assert S1_STREAMS in read_lines(brief)
    plant_line(
        brief, S1_PRS, ["- Predecessor pull requests: orders#39 (prepares events)"]
    )
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)


@pytest.mark.parametrize(
    "revision",
    [
        "three-service@3f2a91",
        "three-service@3f2a91c03f2a91c03f2a91c03f2a91c03f2a91c01",
        "three-service@3f2a91g",
        "3f2a91c",
    ],
    ids=["6 digits", "41 digits", "non-hex", "no repository"],
)
def test_a_spec_revision_outside_its_form_is_bad_revision(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], revision: str
) -> None:
    """multi-service-specs#TC-345"""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_REVISION, [f"- Spec revision: {revision}"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-345", "Spec revision", line)


@pytest.mark.parametrize(
    "revision",
    [
        "three-service@3f2a91c",
        "three-service@3f2a91c03f2a91c03f2a91c03f2a91c03f2a91c0",
        "three-service@3f2a91c (the tracked location's commit this brief was cut from)",
    ],
    ids=["7 digits", "40 digits", "with a note"],
)
def test_a_spec_revision_in_its_form_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], revision: str
) -> None:
    """multi-service-specs#TC-346

    Only the first word is parsed and the rest is a free note (multi-service-specs#CL-31). With
    the case above, the 6 and 7 digit pair and the 40 and 41 digit pair tell `<` from `<=`.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    plant_line(brief, S3_REVISION, [f"- Spec revision: {revision}"])
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)


# --- the paths a brief cites -----------------------------------------------------------------


def test_a_files_path_that_does_not_exist_is_unresolved_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-347"""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    assert not (ws / "billing" / "src" / "missing.py").exists()
    line = cite_in_files(brief, "billing/src/missing.py")
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#TC-347", "billing/src/missing.py", line
    )


def test_a_path_in_a_list_nested_under_the_files_bullet_is_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-317

    The Files bullet runs on through its indented lines, a nested list of files included, so a
    path written there is not skipped unread.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    nested = "  - `billing/src/missing.py` (a file the work adds)"
    line = plant_line(brief, S3_FILES, [S3_FILES, nested]) + 1
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run,
        "multi-service-specs#C-317 nested Files item",
        "billing/src/missing.py",
        line,
    )


def test_a_files_span_that_is_no_path_is_not_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-317

    A glob, a URL, a word of code, a file name with no slash and a phrase with a slash and a
    space (multi-service-specs#TF-11) are backticked spans too, and
    none is a path the lint can look up. The one real path among them, which is absent, is the
    positive control: the run reports it alone, so the others were read and left out, not missed.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = cite_in_files(
        brief,
        "billing/src/**/*.cs",
        "https://example.com/billing/spec",
        "Math.Round",
        "README.md",
        "billing/run the tests",
        "billing/src/missing.py",
    )
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run,
        "multi-service-specs#C-317 spans that are no path",
        "billing/src/missing.py",
        line,
    )


def test_a_path_in_a_code_fence_under_the_files_bullet_is_an_example(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-317

    Fenced lines are never content, so a path written in a fenced example under the bullet is not
    judged. The path written below the fence is the positive control: the run reports it alone.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    example = [
        S3_FILES,
        "  ```text",
        "  `billing/src/in-an-example.py`",
        "  ```",
        "  - `billing/src/missing.py`",
    ]
    line = plant_line(brief, S3_FILES, example) + 4
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run,
        "multi-service-specs#C-317 fenced example",
        "billing/src/missing.py",
        line,
    )


def test_a_rules_file_that_does_not_exist_is_unresolved_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-348"""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    assert not (ws / "billing" / "RULES.md").exists()
    line = plant_line(brief, S3_RULES, ["- Rules file: billing/RULES.md"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-348", "billing/RULES.md", line)


def test_an_unmarked_contract_test_path_that_does_not_exist_is_unresolved_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-349"""
    ws = copy_three_service(tmp_path)
    shutil.rmtree(ws / "orders" / "tests" / "contracts" / "c1")
    brief = brief_path(ws, S3)
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run,
        "multi-service-specs#TC-349",
        "orders/tests/contracts/c1/",
        line_of(brief, S3_TESTS),
    )


def test_a_contract_test_marked_as_published_by_a_stream_need_not_exist(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-350

    Guard: on the same copy the billing brief, whose entry for the same path is not marked,
    reports the path as missing.
    """
    ws = copy_three_service(tmp_path)
    shutil.rmtree(ws / "orders" / "tests" / "contracts" / "c1")
    guard = run_brief_check(capsys, brief_path(ws, S3), ws)
    assert_one_finding(
        guard, "multi-service-specs#TC-349", "orders/tests/contracts/c1/"
    )
    run = run_brief_check(capsys, brief_path(ws, S1), ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)


@pytest.mark.parametrize(
    ("case", "at_root"),
    [("multi-service-specs#TC-351", False), ("multi-service-specs#TC-352", True)],
)
def test_a_path_whose_first_segment_is_no_service_is_path_without_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str, at_root: bool
) -> None:
    """multi-service-specs#TC-351, multi-service-specs#TC-352

    The path exists inside billing, and in the second row at the workspace root too: existence
    is checked only for a path with a known repository, so neither row gives `unresolved-path`
    (multi-service-specs#CL-29), and `src` is no team-map service whatever exists.
    """
    ws = copy_three_service(tmp_path)
    (ws / "billing" / "src" / "events.py").write_text("EVENTS = ()\n", encoding="utf-8")
    if at_root:
        (ws / "src").mkdir()
        (ws / "src" / "events.py").write_text("EVENTS = ()\n", encoding="utf-8")
    brief = brief_path(ws, S3)
    line = cite_in_files(brief, "src/events.py")
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, case, "src/events.py", line)


def test_a_write_scope_path_in_another_service_is_write_outside_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-611

    A write-scope path need not exist, so the only finding is that orders is not the brief's
    repository. Negative: the billing brief's clean run, every write-scope path under billing.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_SCOPE, [f"{S3_SCOPE}, orders/src/shared/"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-611", "orders/src/shared/", line)


def test_a_write_scope_path_with_no_repository_folder_is_path_without_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-607

    A write-scope path whose first segment is no team-map service has no repository to be
    inside or outside of: it gets `path-without-repository` alone, as every cited path does, and
    no `write-outside-repository` beside it.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_SCOPE, [f"{S3_SCOPE}, src/shared/"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#C-607 no repository folder", "src/shared/", line
    )


def to_monorepo(ws: Path, brief: Path) -> None:
    """The workspace as a monorepo: each service folder under `apps/`, its team-map row named by
    that path, and every service and path of `brief` written so too."""
    names = "orders|billing|shipping|payments"
    (ws / "apps").mkdir()
    for name in names.split("|"):
        (ws / name).rename(ws / "apps" / name)
    named = re.compile(
        rf"(?<![\w./-])(?:(?<=\| )(?:{names})(?= \|)|(?:{names})(?=/)"
        rf"|(?<=Repository: )(?:{names})$|(?<=--service )(?:{names}))",
        re.MULTILINE,
    )
    for path in (ws / MAP_FILE, brief):
        text = path.read_text(encoding="utf-8")
        moved = named.sub(lambda match: f"apps/{match.group()}", text)
        path.write_text(moved, encoding="utf-8", newline="\n")


def test_a_monorepo_brief_passes_and_a_write_into_another_service_folder_does_not(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The billing brief of a monorepo, whose services are the folders `apps/billing` and on, each
    row named by its path: every path it cites lies in one, so it passes. A write-scope path of
    another service folder is `write-outside-repository`, multi-service-specs#TC-611's kind, and
    one in no service folder, though in `apps`, is `path-without-repository`,
    multi-service-specs#C-607's."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    to_monorepo(ws, brief)
    text = brief.read_text(encoding="utf-8")
    assert "- Repository: apps/billing\n" in text and "| apps/billing | - |" in text, (
        text
    )
    clean = run_brief_check(capsys, brief, ws)
    assert clean.code == 0, clean.out
    assert_no_finding(clean)
    scope = next(line for line in read_lines(brief) if line.startswith("- Write scope"))
    line = plant_line(brief, scope, [f"{scope}, apps/orders/src/shared/"])
    other = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        other, "multi-service-specs#TC-611", "apps/orders/src/shared/", line
    )
    plant_line(brief, read_lines(brief)[line - 1], [f"{scope}, apps/shared/"])
    nowhere = run_brief_check(capsys, brief, ws)
    case = "multi-service-specs#C-607 no repository folder"
    assert_one_finding(nowhere, case, "apps/shared/", line)


def test_a_monorepo_brief_takes_a_path_for_the_innermost_service_folder_that_holds_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The billing brief of a monorepo with one more service, `apps/billing/ledger`, inside its own
    folder: a write-scope path there is another service's, `write-outside-repository`,
    multi-service-specs#TC-611's kind. A path in `apps/billing-admin`, a folder that is no service
    and only begins with the name of one, is `path-without-repository`, multi-service-specs#C-607's.
    The control: a path directly in `apps/billing` is its own."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    to_monorepo(ws, brief)
    team_map = ws / MAP_FILE
    text = team_map.read_text(encoding="utf-8")
    (row,) = [x for x in text.splitlines() if x.startswith("| apps/shipping | ")]
    inner = row.replace("| apps/shipping |", "| apps/billing/ledger |", 1)
    team_map.write_text(text.replace(row, f"{row}\n{inner}"), encoding="utf-8")
    scope = next(line for line in read_lines(brief) if line.startswith("- Write scope"))
    line = plant_line(brief, scope, [f"{scope}, apps/billing/src/shared/"])
    own = run_brief_check(capsys, brief, ws)
    assert own.code == 0, own.out
    assert_no_finding(own)
    for path, case in (
        ("apps/billing/ledger/src/", "multi-service-specs#TC-611"),
        ("apps/billing-admin/src/", "multi-service-specs#C-607 no repository folder"),
    ):
        plant_line(brief, read_lines(brief)[line - 1], [f"{scope}, {path}"])
        assert_one_finding(run_brief_check(capsys, brief, ws), case, path, line)


# --- no verdict: an ordinary brief -----------------------------------------------------------


def test_a_brief_without_a_service_section_gets_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-353"""
    ws = copy_three_service(tmp_path)
    brief = write_single_repo_brief(ws, "billing/AGENTS.md")
    run = run_brief_check(capsys, brief, ws)
    assert_no_verdict(run)


def test_an_ordinary_brief_citing_an_outside_path_still_gets_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-354: no verdict judges no finding."""
    ws = copy_three_service(tmp_path)
    brief = write_single_repo_brief(ws, "../outside/notes.md")
    run = run_brief_check(capsys, brief, ws)
    assert_no_verdict(run)


def test_a_service_section_inside_a_code_fence_gets_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-355: a fenced heading is an example, not a section."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    lines = read_lines(brief)
    start, end = lines.index(SERVICE_HEADING), lines.index(S3_REVISION)
    write_lines(
        brief,
        [
            *lines[:start],
            "```markdown",
            *lines[start : end + 1],
            "```",
            *lines[end + 1 :],
        ],
    )
    run = run_brief_check(capsys, brief, ws)
    assert_no_verdict(run)


def test_a_service_heading_with_the_template_note_is_the_section(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-356

    The section is the level-2 heading whose text is `Service` or starts with `Service (`
    (multi-service-specs#CL-25); the brief with no such heading is the no-verdict case above.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    heading = "## Service (only in a brief for one stream of a multi-service plan)"
    plant_line(brief, SERVICE_HEADING, [heading])
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)


# --- could not measure -----------------------------------------------------------------------


def test_no_team_map_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-357"""
    ws = copy_three_service(tmp_path)
    drop_team_map(ws)
    run = run_brief_check(capsys, brief_path(ws, S3), ws)
    assert_unmeasured_brief(run, "team-map")


def test_two_team_maps_are_could_not_measure_naming_both(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-358"""
    ws = copy_three_service(tmp_path)
    specs = ws / "specs"
    (specs / MAP_FILE).parent.mkdir(parents=True)
    git_init(specs)
    shutil.copyfile(ws / MAP_FILE, specs / MAP_FILE)
    run = run_brief_check(capsys, brief_path(ws, S3), ws)
    lines = assert_unmeasured_brief(run, f"specs/{MAP_FILE.as_posix()}")
    # The workspace's own map file is named as a whole path, not only inside the specs one.
    assert any(
        re.search(r"(?<![\w/])\.ai/team-map\.md:[0-9]+", line) for line in lines
    ), lines


def test_a_missing_brief_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-359"""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, "S9-missing.md")
    assert not brief.exists()
    run = run_brief_check(capsys, brief, ws)
    assert_unmeasured_brief(run, "S9-missing.md")


@pytest.mark.parametrize("relative", ["brief", "workspace"])
def test_a_relative_path_argument_is_refused_naming_it(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    relative: str,
) -> None:
    """multi-service-specs#TC-360

    The working directory is the workspace (process state, set with `monkeypatch.chdir`), so
    each relative argument names a real file or folder: with the subcommand known, the exit 2
    can only be the refusal.
    """
    ws = copy_three_service(tmp_path)
    monkeypatch.chdir(ws)
    assert Path(S3_SHOWN).is_file()
    if relative == "brief":
        run = run_brief_check(capsys, S3_SHOWN, ws)
        named = S3_SHOWN
    else:
        run = run_brief_check(capsys, brief_path(ws, S3), ".")
        named = "--workspace ."
    assert run.code == 2, run.out + run.err
    assert "invalid choice" not in run.out + run.err, run.err
    assert_no_finding(run)
    assert named in run.out, run.out


def test_a_specs_repository_team_map_is_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-361

    In the specs layout the workspace holds no AGENTS.md; the team map is the specs
    repository's map file, beside its pointer, and its four rows are read.
    """
    ws = copy_three_service(tmp_path)
    spec = to_specs_layout(ws)
    assert not (ws / "AGENTS.md").exists()
    run = run_brief_check(capsys, spec / "briefs" / S3, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)
    assert scan_of(run)["rows"] == TEAM_MAP_ROWS


def test_a_brief_outside_the_workspace_is_could_not_measure_and_never_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-320

    The brief is opened only through the workspace guard. Its copy outside has no Service
    section, so a run that read it would answer no verdict.
    """
    ws = copy_three_service(tmp_path)
    outside = tmp_path / "outside" / S3
    outside.parent.mkdir()
    lines = read_lines(brief_path(ws, S3))
    write_lines(outside, [line for line in lines if line != SERVICE_HEADING])
    run = run_brief_check(capsys, outside, ws)
    assert_unmeasured_brief(run, S3)


@pytest.mark.parametrize(
    ("bullet", "planted", "at"),
    [
        (S3_CONTRACTS, ["- Contracts: consumes C1@v2 (changed)"], 0),
        (S3_TESTS, ["- Contract tests: orders/tests/contracts/c1/"], 0),
        (S3_TESTS, ["- Contract tests: C1: none"], 0),
        (S3_TESTS, ["- Contract tests: C1: none:"], 0),
        (
            S3_SCOPE,
            ["- Write scope: billing/src/invoices/, , billing/.scratch/S3/ (scratch)"],
            0,
        ),
        (S3_FILES, [S3_FILES, "- Files: `billing/src/Billing/InvoiceService.cs`"], 1),
    ],
    ids=[
        "contracts grammar",
        "contract test entry",
        "untested entry with no reason",
        "untested entry with an empty reason",
        "empty scope value",
        "second Files",
    ],
)
def test_a_bullet_the_lint_cannot_read_is_could_not_measure_at_its_line(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    bullet: str,
    planted: list[str],
    at: int,
) -> None:
    """multi-service-specs#C-320

    A Contracts bullet without its two sides, a contract-test entry with no id, an empty value
    between two commas and a second Files bullet cannot be read as the brief's grammar defines
    them, so the run names the line and judges nothing, rather than passing over what it could
    not read.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, bullet, planted) + at
    run = run_brief_check(capsys, brief, ws)
    lines = assert_unmeasured_brief(run)
    assert any(
        item.startswith(f"{S3_SHOWN}:{line}: {COULD_NOT_MEASURE}") for item in lines
    ), lines


@pytest.mark.parametrize(
    ("bullet", "name"),
    [(S3_SCOPE, "Write scope"), (S3_REPOSITORY, "Repository")],
    ids=["write scope", "repository"],
)
def test_a_list_nested_under_a_service_bullet_is_could_not_measure_at_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bullet: str, name: str
) -> None:
    """multi-service-specs#C-320

    Each bullet of the Service section is one line. A value written as a list nested under its
    bullet would be dropped unread and the bullet judged empty, so the run names the nested
    item and judges nothing. Control: the same bullet left empty with no list under it is a
    missing field.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    empty = f"- {name}:"
    line = plant_line(brief, bullet, [empty])
    control = run_brief_check(capsys, brief, ws)
    assert_one_finding(control, "multi-service-specs#C-311 empty bullet", name, line)
    plant_line(brief, empty, [empty, "  - billing/src/invoices/"])
    run = run_brief_check(capsys, brief, ws)
    lines = assert_unmeasured_brief(run, name)
    assert any(
        item.startswith(f"{S3_SHOWN}:{line + 1}: {COULD_NOT_MEASURE}") for item in lines
    ), lines


def test_a_list_nested_under_a_bullet_that_is_no_service_field_is_read_past(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-320

    The control of the case above: only the section's own fields are one line each. A note the
    author adds under the section may carry a nested list, and the brief still passes.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    note = [
        "- Notes: read these first",
        "  - the C1 contract test",
        "  - billing's rules",
    ]
    plant_line(brief, S3_REVISION, [S3_REVISION, *note])
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)


@pytest.mark.parametrize(
    "before",
    [SERVICE_HEADING, S3_CONTRACTS],
    ids=["above the section", "among the bullets"],
)
def test_a_code_block_that_is_never_closed_is_could_not_measure_at_its_opening_fence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], before: str
) -> None:
    """multi-service-specs#C-320

    A block with no closing fence hides every line below it. Above the Service section it
    would hide the section, and the brief would read as one with no verdict; among the bullets
    it would hide the ones below it, and each would read as missing. Either way the brief was
    not read, so the run says so at the block's opening fence.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, before, ["```bash", "dotnet test", "", before])
    run = run_brief_check(capsys, brief, ws)
    lines = assert_unmeasured_brief(run)
    assert any(
        item.startswith(f"{S3_SHOWN}:{line}: {COULD_NOT_MEASURE}") for item in lines
    ), lines


# --- paths that leave the workspace are reported and never opened ---------------------------


def test_a_path_that_leaves_the_workspace_lexically_is_reported_unopened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-362

    No `outside/` folder exists, and the one finding is `path-outside-workspace`: a path that was
    looked up would also be `unresolved-path` or `path-without-repository`.
    """
    ws = copy_three_service(tmp_path)
    assert not (tmp_path / "outside").exists()
    brief = brief_path(ws, S3)
    line = cite_in_files(brief, "../outside/notes.md")
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-362", "../outside/notes.md", line)


def test_a_path_through_a_service_prefix_that_leaves_is_reported_though_its_target_exists(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-363: lexical normalisation first, so an existing outside target is
    still a finding."""
    ws = copy_three_service(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "AGENTS.md").write_text("# Outside rules\n", encoding="utf-8")
    brief = brief_path(ws, S3)
    cited = "billing/../../outside/AGENTS.md"
    line = plant_line(brief, S3_RULES, [f"- Rules file: {cited}"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-363", cited, line)


def test_a_symlink_inside_that_resolves_outside_is_path_outside_workspace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-364

    The path stays inside as written and leaves once the link is resolved, so only the guard's
    second step turns it away. Where no symlink can be made the case skips, counted, never a pass.
    """
    ws = copy_three_service(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "notes.md").write_text("notes\n", encoding="utf-8")
    try:
        (ws / "billing" / "docs" / "notes.md").symlink_to(outside / "notes.md")
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")
    brief = brief_path(ws, S3)
    line = cite_in_files(brief, "billing/docs/notes.md")
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-364", "billing/docs/notes.md", line)


def test_a_folder_link_inside_that_resolves_outside_is_path_outside_workspace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-364, in a form that runs on every system

    A folder link needs no privilege on Windows (a junction), so the guard's second step is
    executed on every platform, where the file symlink above skips without the privilege.
    """
    ws = copy_three_service(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "notes.md").write_text("notes\n", encoding="utf-8")
    _link_to(ws / "billing" / "shared", outside)
    brief = brief_path(ws, S3)
    line = cite_in_files(brief, "billing/shared/notes.md")
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#TC-364", "billing/shared/notes.md", line
    )


# --- what the lint prints --------------------------------------------------------------------


def test_a_finding_line_has_the_house_form(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-365: the file root-relative, every kind a Blocker."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    plant_line(brief, S3_SCOPE, [S3_SCOPE.removesuffix(" (scratch)")])
    run = run_brief_check(capsys, brief, ws)
    finding = assert_one_finding(run, "multi-service-specs#TC-342")
    assert finding.file == S3_SHOWN, finding
    assert not Path(finding.file).is_absolute(), finding


def test_no_file_content_beyond_ids_names_and_paths_is_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-366

    Guard: the `no-scratch` line shows the brief was read and judged.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    plant_line(brief, S3_SCOPE, [S3_SCOPE.removesuffix(" (scratch)")])
    plant_line(brief, S3_GOAL, [f"{S3_GOAL} SENTINEL-41f7"])
    rules = ws / "billing" / "AGENTS.md"
    rules.write_text(
        rules.read_text(encoding="utf-8") + "SENTINEL-9b3e\n", encoding="utf-8"
    )
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-342")
    for sentinel in ("SENTINEL-41f7", "SENTINEL-9b3e"):
        assert sentinel not in run.out + run.err, sentinel


def test_a_non_ascii_path_prints_as_ascii(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-367"""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = cite_in_files(brief, "billing/src/résumé.md")
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-347", line=line)
    assert all(ord(char) < 0x80 for char in run.out + run.err), run.out


def test_a_path_holding_a_control_character_prints_as_unprintable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-368

    Whether the line keeps its severity and kind is not asserted; that the value is never echoed
    is (multi-service-specs#CL-32).
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = cite_in_files(brief, "billing/src/notes\x1b[31m.md")
    run = run_brief_check(capsys, brief, ws)
    assert run.code != 0, run.out
    assert "\x1b" not in run.out + run.err
    where = f"{S3_SHOWN}:{line}"
    assert any(
        where in printed and "unprintable value" in printed for printed in run.lines
    ), run.out


@pytest.mark.parametrize(
    "run_of",
    [
        "multi-service-specs#TC-332",
        "multi-service-specs#TC-342",
        "multi-service-specs#TC-353",
        "multi-service-specs#TC-357",
    ],
)
def test_each_run_prints_one_scan_surface_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], run_of: str
) -> None:
    """multi-service-specs#TC-369

    A clean run, a run with a finding, a no-verdict run and a could-not-measure run each print
    one scan-surface line, its blocker count equal to the BLOCKER lines above it; the runs that
    read the team map count its four rows.
    """
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    if run_of.endswith("TC-342"):
        plant_line(brief, S3_SCOPE, [S3_SCOPE.removesuffix(" (scratch)")])
    elif run_of.endswith("TC-353"):
        brief = write_single_repo_brief(ws, "billing/AGENTS.md")
    elif run_of.endswith("TC-357"):
        drop_team_map(ws)
    run = run_brief_check(capsys, brief, ws)
    scan = scan_of(run)
    blockers = sum(" BLOCKER " in line for line in run.lines)
    assert int(scan["blockers"]) == blockers == len(run.findings), run.out
    if run_of.endswith(("TC-332", "TC-342")):
        assert scan["rows"] == TEAM_MAP_ROWS, run.out
    if run_of.endswith("TC-342"):
        assert blockers == 1, run.out


# --- the optional Team-map lookup bullet -----------------------------------------------------
# After its row a brief may carry the kit's command that prints the row from the team map
# (team-map-on-demand-lookup#D-09). It is optional, so a brief written before it still passes;
# the row stays required; the service its `--service` names must be one of the map's; and its
# value is a command, never a path the lint judges.


def lookup_words(bullet: str) -> list[str]:
    """The words of a lookup bullet's command as a shell splits them, its code span dropped."""
    return shlex.split(bullet.removeprefix(LOOKUP_FIELD).strip("`"))


def flag_value(words: list[str], flag: str) -> str:
    """The word after the one `flag` among `words`."""
    assert words.count(flag) == 1, (flag, words)
    return words[words.index(flag) + 1]


def hygiene_reasons(text: str) -> list[str]:
    """Why `text` breaks the publication-hygiene contract, by the patterns `tests/test_assets.py`
    defines and `tests/test_publication_hygiene.py` applies to every tracked file."""
    return [why for pattern, why in HYGIENE if pattern.search(text)]


@pytest.mark.parametrize("name", BRIEFS)
@pytest.mark.parametrize("layout", ["old", "new"])
def test_each_fixture_brief_carries_its_lookup_bullet_and_passes_in_both_layouts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, name: str
) -> None:
    """team-map-on-demand-lookup#TC-55, the control of the lookup kind's plant: each brief carries
    one lookup bullet right after its row, naming its own service and a synthetic absolute POSIX
    workspace (#R15), and passes on B0, the new layout as stored, and on B0O, the old layout,
    reading the map's four rows. Its B0 half is also multi-service-specs#TC-332 above."""
    ws = copy_three_service(tmp_path)
    if layout == "old":
        to_old_layout(ws)
    brief = brief_path(ws, name)
    lines = read_lines(brief)
    at = [index for index, line in enumerate(lines) if line.startswith(LOOKUP_FIELD)]
    assert len(at) == 1, f"{name} has {len(at)} lookup bullets"
    assert lines[at[0] - 1].startswith("- Team-map row: "), lines[at[0] - 1]
    words = lookup_words(lines[at[0]])
    assert words[words.index("lemmi_ai_kit") + 1] == "team-map", words
    repository = [line for line in lines if line.startswith("- Repository: ")]
    assert repository == [f"- Repository: {flag_value(words, '--service')}"], words
    folder = flag_value(words, "--workspace")
    assert PurePosixPath(folder).is_absolute(), folder
    assert re.match(r"[A-Za-z]:", folder) is None, folder
    assert hygiene_reasons(lines[at[0]]) == [], lines[at[0]]
    # Control: the same bullet under a home folder, the path built from parts so that this
    # file holds none, breaks the hygiene contract.
    home = "/".join(("", "home", "dev", ""))
    planted = lines[at[0]].replace("/srv/", home)
    assert hygiene_reasons(planted) == ["absolute Linux home path"], planted
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)
    assert scan_of(run)["rows"] == TEAM_MAP_ROWS


def test_a_brief_without_the_lookup_bullet_passes_as_one_written_before_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-56: the bullet is optional, so a brief written before it
    passes. The scan line counts one field less and the same paths: the bullet's value is no
    path the lint judges."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    with_bullet = run_brief_check(capsys, brief, ws)
    assert with_bullet.code == 0, with_bullet.out + with_bullet.err
    plant_line(brief, S3_LOOKUP, [])
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)
    before, after = scan_of(with_bullet), scan_of(run)
    assert int(after["fields"]) == int(before["fields"]) - 1, (before[0], after[0])
    assert after["paths"] == before["paths"], (before[0], after[0])


def test_the_lookup_bullet_does_not_stand_in_for_the_team_map_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-57: the row stays required beside the bullet, because a
    worker started inside a repository may not be able to run the kit's command."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S1)
    assert S1_LOOKUP in read_lines(brief)
    plant_line(brief, S1_TEAM_ROW, [])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run,
        "team-map-on-demand-lookup#TC-57",
        "Team-map row",
        line_of(brief, SERVICE_HEADING),
    )


def test_a_brief_with_neither_the_row_nor_the_bullet_misses_the_row_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-58: the one finding is the missing row; none is about the
    lookup bullet."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S1)
    plant_line(brief, S1_TEAM_ROW, [])
    plant_line(brief, S1_LOOKUP, [])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run,
        "team-map-on-demand-lookup#TC-58",
        "Team-map row",
        line_of(brief, SERVICE_HEADING),
    )


@pytest.mark.parametrize(
    ("layout", "written"),
    [
        ("new", "--service ledger"),
        ("old", "--service ledger"),
        ("old", "--service=ledger"),
    ],
)
def test_a_lookup_bullet_naming_a_service_the_map_lacks_is_lookup_service_unknown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, written: str
) -> None:
    """team-map-on-demand-lookup#TC-59, the kind's planted positive (TC-55 is its control): on
    B0, the new layout as stored, and on B0O, the old layout, a bullet naming `ledger`, which no
    row names, is one Blocker on the bullet's line. The third row writes the value after `=`,
    which the command's parser reads too."""
    ws = copy_three_service(tmp_path)
    if layout == "old":
        to_old_layout(ws)
    brief = brief_path(ws, S3)
    planted = S3_LOOKUP.replace("--service billing", written)
    line = plant_line(brief, S3_LOOKUP, [planted])
    run = run_brief_check(capsys, brief, ws)
    finding = assert_one_finding(run, "team-map-on-demand-lookup#TC-59", "ledger", line)
    assert finding.file == S3_SHOWN, finding


def test_the_flag_brief_check_reads_is_the_one_the_lookup_command_takes() -> None:
    """team-map-on-demand-lookup#TC-59's reading of the bullet, two copies of one fact held equal:
    the flag whose value brief-check judges is the one the kit's parser gives the `team-map`
    subcommand, written either way that parser reads it. Control: a flag the subcommand does
    not define is left unread, so a renamed flag cannot pass here."""
    parser = _build_parser()
    flag = brief_check.SERVICE_FLAG
    command = ["team-map", "--workspace", "/srv/three-service"]
    for written in ([flag, "billing"], [f"{flag}=billing"]):
        args, unread = parser.parse_known_args([*command, *written])
        assert (args.service, unread) == ("billing", []), written
    args, unread = parser.parse_known_args([*command, f"{flag}s", "billing"])
    assert (args.service, unread) == (None, [f"{flag}s", "billing"])


@pytest.mark.parametrize(
    "written",
    ['--service "billing"', "--service orders"],
    ids=["quoted", "another-service"],
)
def test_a_lookup_bullet_reads_the_service_as_the_shell_passes_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], written: str
) -> None:
    """team-map-on-demand-lookup#TC-60 (#R11): a quoted name is the name the shell passes, and
    the service need not be the brief's own Repository, so billing's brief may print orders'
    row."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    plant_line(brief, S3_LOOKUP, [S3_LOOKUP.replace("--service billing", written)])
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)


@pytest.mark.parametrize(
    ("written", "stops"),
    [("", False), (' --service "billing', True), (" --service", True)],
    ids=["no-service", "unclosed-quote", "service-with-no-name"],
)
def test_a_lookup_bullet_without_a_service_passes_and_an_unreadable_one_stops(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], written: str, stops: bool
) -> None:
    """team-map-on-demand-lookup#TC-61 (#R11): with no `--service` the command asks for the whole
    table, which raises nothing; a command that cannot be split into words is could not measure
    at the bullet's line. The third row, a `--service` with no name after it, is a command the
    lint cannot read either, which the cases do not list."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    planted = S3_LOOKUP.replace(" --service billing", written)
    line = plant_line(brief, S3_LOOKUP, [planted])
    run = run_brief_check(capsys, brief, ws)
    if not stops:
        assert run.code == 0, run.out + run.err
        assert_no_finding(run)
        return
    lines = assert_unmeasured_brief(run, "Team-map lookup")
    assert any(
        item.startswith(f"{S3_SHOWN}:{line}: {COULD_NOT_MEASURE}") for item in lines
    ), lines


def test_a_list_nested_under_the_lookup_bullet_is_could_not_measure_at_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-62: the bullet is one of the Service section's own fields,
    each one line, so a value written as a list under it would be dropped unread; the run names
    the nested item. The bullet with no list under it is TC-55's control."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_LOOKUP, [S3_LOOKUP, "  - --service ledger"])
    run = run_brief_check(capsys, brief, ws)
    lines = assert_unmeasured_brief(run, "Team-map lookup")
    assert any(
        item.startswith(f"{S3_SHOWN}:{line + 1}: {COULD_NOT_MEASURE}") for item in lines
    ), lines


# --- a map file that holds a provenance block --------------------------------------------------


def without_provenance_block(ws: Path) -> None:
    """B0- (team-map-provenance's setups): the map file's one provenance block, found by its
    markers, deleted with the blank line before it, as a kit older than that block wrote it."""
    map_file = ws / MAP_FILE
    (block,) = workspace.marked_blocks(ws, map_file, workspace.PROVENANCE)
    lines = read_lines(map_file)
    assert lines[block.begin_line - 2] == "", lines
    write_lines(map_file, [*lines[: block.begin_line - 2], *lines[block.end_line :]])
    assert workspace.marked_blocks(ws, map_file, workspace.PROVENANCE) == []


def test_a_map_file_holding_a_provenance_block_reads_as_one_without(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-154 (1) (team-map-provenance#NFR-08): brief-check on each fixture
    brief prints and exits on B0, whose map file holds the provenance block, as on the same copy
    with the block deleted (B0-). The control: one row then deleted from the copy's table
    changes what every run prints, so the comparison can tell two maps apart."""
    ws = copy_three_service(tmp_path)
    briefs = [brief_path(ws, name) for name in BRIEFS]

    def runs() -> list[tuple[int, str, str]]:
        found = [run_brief_check(capsys, brief, ws) for brief in briefs]
        return [(run.code, run.out, run.err) for run in found]

    held = runs()
    assert [code for code, _, _ in held] == [0] * len(BRIEFS), held
    without_provenance_block(ws)
    assert runs() == held
    map_file = ws / MAP_FILE
    rows = read_lines(map_file)
    kept = [row for row in rows if not row.startswith("| payments |")]
    assert len(kept) == len(rows) - 1, rows
    write_lines(map_file, kept)
    changed = runs()
    assert all(new != old for new, old in zip(changed, held, strict=True)), changed


# --- the kind census -------------------------------------------------------------------------


def test_every_kind_brief_check_declares_has_a_planted_case() -> None:
    """multi-service-specs#TC-605, the half for brief_check"""
    assert brief_check.KINDS, "brief_check declares no kind"
    assert len(set(brief_check.KINDS)) == len(brief_check.KINDS), brief_check.KINDS
    assert kind_census(brief_check.KINDS, PLANTED_KINDS) == ([], [])
    # multi-service-specs#TF-8: each planted case is named by a test that still runs.
    source = Path(__file__).read_text(encoding="utf-8")
    assert cases_no_test_names(source, PLANTED_KINDS) == []
    # Control: a declared kind with no planted case is named, so a kind added without a plant
    # turns the suite red.
    assert kind_census((*brief_check.KINDS, "planted-kind"), PLANTED_KINDS) == (
        ["planted-kind"],
        [],
    )


# --- the cold read's fixes -------------------------------------------------------------------

NO_TEST_ENTRY = (
    "- Contract tests: C1: none: the consumer runs only against live traffic"
)


def test_a_changed_contract_no_test_is_possible_for_takes_a_none_entry_with_its_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#CC-2: the spec's contract table writes `none: <reason>` when no test
    is possible, so the brief's entry `<id>: none: <reason>` covers the changed contract and
    cites no path. No entry at all stays `no-contract-test` (multi-service-specs#TC-341, the
    control), and a `none` with no reason is could not measure (the unreadable-bullet case)."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    plant_line(brief, S3_TESTS, [NO_TEST_ENTRY])
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)


def test_a_backticked_none_is_the_empty_token_on_either_predecessor_bullet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#CC-6: the template writes the empty token `none` in backticks, so a
    brief may keep them. Pull requests `none` in backticks beside a predecessor stream is the
    finding a plain `none` gives (multi-service-specs#TC-343); streams `none` in backticks beside
    pull requests `none` is no finding, as a plain `none` is not (the clean contract-first brief,
    the control)."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    line = plant_line(brief, S3_PRS, ["- Predecessor pull requests: `none`"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#TC-343", "Predecessor pull requests", line
    )
    first = brief_path(ws, S1)
    clean = run_brief_check(capsys, first, ws)
    assert clean.code == 0, clean.out + clean.err
    plant_line(first, S1_STREAMS, ["- Predecessor streams: `none`"])
    ticked = run_brief_check(capsys, first, ws)
    assert ticked.code == 0, ticked.out + ticked.err
    assert_no_finding(ticked)


def test_a_workspace_folder_the_system_refuses_to_stat_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#CC-5: a stat of the `--workspace` folder the system refuses is could
    not measure naming the argument, as spec-check names it, never an error line holding the
    machine's path. The same run without the refusal passes (the control)."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    clean = run_brief_check(capsys, brief, ws)
    assert clean.code == 0, clean.out + clean.err
    refuse_stat(monkeypatch, ws)
    run = run_brief_check(capsys, brief, ws)
    printed = run.out + run.err
    assert run.code == 2, printed
    reason = "the folder could not be read (PermissionError)"
    assert f"the --workspace folder {ws.name}: {reason}" in printed, printed
    assert "Errno" not in printed and str(tmp_path) not in printed


def test_a_write_scope_path_that_climbs_into_another_service_is_write_outside_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TF-4: `billing/../orders/src/shared/` starts with billing as written
    and lands in orders once its dot-dot is folded, which is the folder the rule reads."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    climbing = "billing/../orders/src/shared/"
    line = plant_line(brief, S3_SCOPE, [f"{S3_SCOPE}, {climbing}"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(run, "multi-service-specs#TC-611", climbing, line)


def test_a_cited_path_whose_lookup_the_system_refuses_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TF-2: a path the brief cites that the system refuses to look up is
    could not measure at its line, never read as present. The same citation without the refusal
    passes (the control)."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    cited = "billing/src/Billing/InvoiceService.cs"
    line = cite_in_files(brief, cited)
    clean = run_brief_check(capsys, brief, ws)
    assert clean.code == 0, clean.out + clean.err
    refuse_stat(monkeypatch, ws / cited, lstat=False)
    run = run_brief_check(capsys, brief, ws)
    lines = assert_unmeasured_brief(run)
    expected = f"{S3_SHOWN}:{line}: {COULD_NOT_MEASURE}: {cited} could not be looked up"
    assert any(item.startswith(expected) for item in lines), lines


def test_a_dot_dot_in_the_path_arguments_is_folded_before_any_path_is_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TF-5: `--workspace <ws>/orders/..` and a brief named through a
    dot-dot are folded once, so no path the run hands the guard still holds a dot-dot for the
    system to follow; the run reads what the plain arguments give (the control: a clean run)."""
    ws = copy_three_service(tmp_path)
    seen: list[str] = []
    real_guard = workspace.guard

    def guard(
        root: Path, cited: str | Path, base: Path | None = None
    ) -> workspace.GuardedPath:
        seen.extend(str(path) for path in (root, cited, base) if path is not None)
        return real_guard(root, cited, base)

    # Replaces code with a recorder that calls through: the paths are the subject, and no
    # outcome shows them.
    monkeypatch.setattr(workspace, "guard", guard)
    climbing = f"{ws}{os.sep}orders{os.sep}.."
    brief = f"{ws}{os.sep}billing{os.sep}..{os.sep}{brief_path(ws, S3).relative_to(ws)}"
    run = run_brief_check(capsys, brief, climbing)
    assert run.code == 0, run.out + run.err
    assert seen, "the guard was never asked"
    assert not [path for path in seen if ".." in Path(path).parts], seen


def test_a_no_test_reason_may_hold_a_comma(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The fix read's F4: a no-test reason is prose, so its commas do not split it; an entry
    after it is still read as its own (the control: its absent path is the one finding)."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, S3)
    reason = (
        "- Contract tests: C1: none: the provider has no sandbox, and no stub exists"
    )
    plant_line(brief, S3_TESTS, [reason])
    run = run_brief_check(capsys, brief, ws)
    assert run.code == 0, run.out + run.err
    assert_no_finding(run)
    changed = "- Contracts: produces C2@v1 (changed); consumes C1@v2 (changed)"
    plant_line(brief, S3_CONTRACTS, [changed])
    second = "C2: billing/tests/contracts/c2/ (written by shipping; run by billing)"
    line = plant_line(brief, reason, [f"{reason}, {second}"])
    both = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        both,
        "multi-service-specs#C-313 two entries",
        "billing/tests/contracts/c2/",
        line,
    )


def test_a_backticked_none_is_the_empty_token_on_contracts_and_contract_tests(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The fix read's F5: the template writes the empty token `none` in backticks, so a side of
    Contracts and the Contract tests bullet read it as a plain `none` does: the contract-first
    brief stays clean, and a changed contract with Contract tests `none` is the finding a plain
    `none` gives (multi-service-specs#TC-341)."""
    ws = copy_three_service(tmp_path)
    first = brief_path(ws, S1)
    plant_line(
        first, S1_CONTRACTS, ["- Contracts: produces C1@v2 (changed); consumes `none`"]
    )
    clean = run_brief_check(capsys, first, ws)
    assert clean.code == 0, clean.out + clean.err
    assert_no_finding(clean)
    brief = brief_path(ws, S3)
    plant_line(brief, S3_TESTS, ["- Contract tests: `none`"])
    run = run_brief_check(capsys, brief, ws)
    assert_one_finding(
        run, "multi-service-specs#TC-341", "C1", line_of(brief, S3_CONTRACTS)
    )
