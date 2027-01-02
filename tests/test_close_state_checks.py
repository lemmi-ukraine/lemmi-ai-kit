"""The lines `Checks: ...` of `close_state.py --finished`: which checks ran, and on which files.

`gate_run.py` notes each check, and the close holds the notes against the files as they are. Each case
records its checks as a session does, with a made-up command and a made-up output, then changes the
project and runs the closing command. A line for a state stands beside the line for its opposite, so that
a close that always says `passed`, or never, fails.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from test_gate_run import CHECKS, SLUG, end, records, started
from test_kit_project import team_layout
from test_settings import CLOSE_STATE, commit, git, write

LINT, FORMAT, TESTS = "ruff check .", "ruff format --check .", "pytest tests/"
RULES = f"""# Rules

## Commands

```bash
python -m src.serve
# lint
{LINT}
# format check
{FORMAT}
# tests
{TESTS}
```
"""
OF_FOUR = "3 of its 4 commands; not marked: python -m src.serve; the records are the session's own"
RED = "a recorded check failed or has no result"
WHEN = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d")


@pytest.fixture(autouse=True)
def _own_surroundings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty home folder, a name for the commits, and no repository looked for above the test's own
    folder."""
    (tmp_path / "home").mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "fixture")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "fixture@example.invalid")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))


def project(tmp_path: Path, name: str = "repo", rules: str = RULES) -> Path:
    """A repository whose default branch is known, and in it a task's edit of one file."""
    root = tmp_path / name
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    for path, text in {
        "AGENTS.md": rules,
        ".ai/README.md": "kit files\n",
        ".gitignore": ".ai/tmp/\n__pycache__/\n",
        "src/other.py": "b = 1\n",
        "src/report.py": "a = 1\n",
    }.items():
        write(root / path, text)
    commit(root)
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    remote = "refs/remotes/origin/"
    git(root, "symbolic-ref", f"{remote}HEAD", f"{remote}main")
    write(root / "src" / "report.py", "a = 2\n")
    return root


def record(
    root: Path,
    check: str,
    code: int = 0,
    said: str = "ok",
    during: Callable[[], object] | None = None,
) -> None:
    output = root.parent / "output.txt"
    started(root, output, check)
    if during is not None:
        during()
    write(output, f"{said}\n")
    assert end(root, output, code).returncode == code


def close(root: Path, *flags: str) -> list[str]:
    """Every line of a finished close, each time of day written as <when>."""
    given = flags or ("--paths", "src/report.py")
    command = [sys.executable, "-B", str(CLOSE_STATE), "--slug", SLUG, "--no-fetch"]
    done = subprocess.run(
        [*command, *given, "--finished"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)
    lines = [WHEN.sub("<when>", line) for line in done.stdout.splitlines()]
    assert lines[-1].startswith("Safe to close: "), lines
    return lines


def checks(root: Path, *flags: str) -> list[str]:
    """What stands behind `Checks: ` in a finished close."""
    lines = [line for line in close(root, *flags) if line.startswith("Checks")]
    return [line.removeprefix("Checks: ") for line in lines]


@pytest.mark.parametrize("crlf", ["true", "false"])
def test_a_line_says_how_a_check_ended_and_whether_the_files_are_still_the_same(
    tmp_path: Path, crlf: str
) -> None:
    root = project(tmp_path)
    git(root, "config", "core.autocrlf", crlf)
    line_end = b"\r\n" if crlf == "true" else b"\n"
    (root / "src" / "report.py").write_bytes(b"a = 2" + line_end)
    record(root, LINT, said="All checks passed!")
    record(root, TESTS, 1, "1 failed")
    missing = f"no record of {FORMAT} (AGENTS.md marks {OF_FOUR})"
    expected = [
        f"passed: {LINT} (All checks passed!; <when>)",
        f"FAILED: {TESTS} (exit 1, <when>)",
        missing,
    ]
    assert checks(root) == expected

    commit(root)
    lines = close(root)
    assert [line for line in lines if line.startswith("Checks")] == [
        f"Checks: {line}" for line in expected
    ]
    finished = "Safe to close: yes - finished, no reader owed by names and size; "
    assert lines[-1].startswith(f"{finished}{RED}; "), lines[-1]

    (root / "src" / "report.py").write_bytes(b"a = 3" + line_end)
    commit(root)
    lines = close(root)
    assert [line for line in lines if line.startswith("Checks")] == [
        f"Checks: FAILED, before src/report.py changed: {TESTS} (exit 1, <when>)",
        f"Checks: passed before src/report.py changed: {LINT}",
        f"Checks: {missing}",
    ]
    assert lines[-1].startswith(finished) and RED not in lines[-1]


def test_the_newest_run_counts_and_hides_an_old_pass_of_the_same_check(
    tmp_path: Path,
) -> None:
    """The tests of one file are the same check as all tests. The old passes of other checks stay."""
    root = project(tmp_path)
    for check in (LINT, TESTS, "pytest tests/test_report.py", FORMAT):
        record(root, check)
    write(root / "src" / "report.py", "a = 3\n")
    record(root, TESTS)
    assert checks(root) == [
        f"passed: {TESTS} (ok; <when>)",
        f"passed before src/report.py changed: {LINT}",
        f"passed before src/report.py changed: {FORMAT}",
        f"every check that AGENTS.md marks stands above ({OF_FOUR})",
    ]


def block(*commands: str) -> str:
    return "\n".join(
        ["# Rules", "", "## Commands", "", "```bash", *commands, "```", ""]
    )


def test_a_marked_check_that_ran_in_another_form_is_named_with_that_form(
    tmp_path: Path,
) -> None:
    """All tests ran before the last edit and one file's tests behind it: what stands above is the one
    file."""
    root = project(tmp_path, rules=block("# tests", TESTS))
    record(root, TESTS)
    write(root / "src" / "report.py", "a = 3\n")
    record(root, "pytest tests/test_report.py")
    own = "(1 of its 1 commands; the records are the session's own)"
    form = f"in another form: pytest tests/test_report.py for {TESTS}"
    assert checks(root) == [
        "passed: pytest tests/test_report.py (ok; <when>)",
        f"every check that AGENTS.md marks stands above, {form} {own}",
    ]
    record(root, TESTS)
    assert checks(root)[-1] == f"every check that AGENTS.md marks stands above {own}"


def test_each_marked_script_is_a_check_of_its_own(tmp_path: Path) -> None:
    scripts = [f"bash scripts/{name}.sh" for name in ("lint", "test", "types")]
    rules = block("npm ci", *(f"{each}  # CI gate" for each in scripts))
    root = project(tmp_path, rules=rules)
    of = "(AGENTS.md marks 3 of its 4 commands; not marked: npm ci; the records are the session's own)"
    assert checks(root) == [f"no record of {', '.join(scripts)} {of}"]
    record(root, scripts[0])
    assert checks(root)[-1] == f"no record of {', '.join(scripts[1:])} {of}"


def test_a_zero_over_counted_failures_is_named_in_the_last_line(tmp_path: Path) -> None:
    root = project(tmp_path)
    record(root, TESTS, said="1 failed, 2 passed in 0.30s")
    lines = close(root)
    doubtful = "ended with 0, but its last line counts failures"
    assert f"Checks: {doubtful}: {TESTS} (1 failed, 2 passed in 0.30s; <when>)" in lines
    assert f"; {RED}; " in lines[-1]


def test_work_that_stands_on_the_default_branch_still_misses_its_checks(
    tmp_path: Path,
) -> None:
    """Without `--base` the close finds nothing that differs: the task paths stand for the change."""
    root = project(tmp_path)
    commit(root)
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    missing = f"no record of {LINT}, {FORMAT}, {TESTS} (AGENTS.md marks {OF_FOUR})"
    assert checks(root) == [missing]


def test_a_check_without_an_end_has_no_result(tmp_path: Path) -> None:
    root = project(tmp_path)
    commit(root)
    started(root, tmp_path / "output.txt", LINT)
    lines = close(root)
    assert f"Checks: no result: {LINT} (started <when>)" in lines
    assert lines[-1].startswith("Safe to close: yes - ") and f"; {RED}; " in lines[-1]
    record(root, LINT)
    assert checks(root)[0] == f"passed: {LINT} (ok; <when>)"


def test_a_file_outside_the_task_is_counted_and_makes_no_pass_old(
    tmp_path: Path,
) -> None:
    """Another session works in the same checkout. What lies under `--paths` is the task's."""
    root = project(tmp_path)
    record(root, LINT)
    record(root, TESTS, 1)
    write(root / "src" / "other.py", "b = 2\n")
    git(root, "commit", "-q", "-m", "another task", "--", "src/other.py")
    beside = "; since its start 1 file(s) outside the task changed"
    assert checks(root)[:2] == [
        f"passed: {LINT} (ok; <when>){beside}",
        f"FAILED: {TESTS} (exit 1, <when>){beside}",
    ]
    write(root / "src" / "new.py", "c = 1\n")
    old = "before src/new.py and 1 more changed"
    assert checks(root, "--paths", "src")[:2] == [
        f"FAILED, {old}: {TESTS} (exit 1, <when>)",
        f"passed {old}: {LINT}",
    ]


def test_a_run_during_which_a_file_was_another_is_no_pass_of_the_files_now(
    tmp_path: Path,
) -> None:
    """A second session switches the branch while the tests run, and back."""
    root = project(tmp_path)
    commit(root)
    record(root, TESTS, during=lambda: git(root, "switch", "-q", "--detach", "HEAD~1"))
    git(root, "switch", "-q", "main")
    assert checks(root)[0] == f"passed before src/report.py changed: {TESTS}"


def test_a_check_that_failed_and_then_passed_on_the_same_files_says_so(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    record(root, TESTS, 1)
    record(root, TESTS)
    passed = f"passed: {TESTS} (ok; <when>)"
    assert checks(root)[0] == f"{passed}; before that it failed on the same files"
    commit(root)
    assert checks(root)[0] == f"{passed}; before that it failed on the same files"
    write(root / "src" / "report.py", "a = 3\n")
    record(root, TESTS, 1)
    write(root / "src" / "report.py", "a = 4\n")
    record(root, TESTS)
    assert checks(root)[0] == passed


def test_a_red_run_that_an_edit_met_is_no_failure_on_the_same_files(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    edited = root / "src" / "report.py"
    record(root, TESTS, 1, during=lambda: write(edited, "a = (\n"))
    write(edited, "a = 2\n")
    record(root, TESTS)
    assert checks(root)[0] == f"passed: {TESTS} (ok; <when>)"


def test_what_a_session_writes_at_its_end_makes_no_check_old(tmp_path: Path) -> None:
    root = project(tmp_path)
    record(root, LINT)
    passed = f"passed: {LINT} (ok; <when>)"
    for path in (".ai/learnings/x.md", ".specs/x/spec.md", "tasks/FEATURE-x.md"):
        write(root / path, "written after the check\n")
    everything = ("--paths", ".")
    assert checks(root, *everything)[0] == passed
    write(root / "tasks" / "job.py", "code\n")
    old = f"passed before tasks/job.py changed: {LINT}"
    assert checks(root, *everything)[0] == old


def test_an_edit_that_is_undone_after_the_check_is_a_change(tmp_path: Path) -> None:
    root = project(tmp_path)
    record(root, LINT)
    git(root, "checkout", "-q", "--", "src/report.py")
    write(root / "src" / "other.py", "b = 2\n")
    line = checks(root, "--paths", "src/other.py", "src/report.py")[0]
    assert line == f"passed before src/other.py and 1 more changed: {LINT}"


def test_a_deleted_file_stays_as_it_was_whatever_appears_beside_it(
    tmp_path: Path,
) -> None:
    """A time of the folder would say that something changed there: a cache folder did."""
    root = project(tmp_path)
    (root / "src" / "other.py").unlink()
    record(root, LINT)
    write(root / "src" / "__pycache__" / "report.pyc", "cache\n")
    commit(root)
    assert checks(root, "--paths", "src")[0] == f"passed: {LINT} (ok; <when>)"


def test_a_check_in_a_worktree_holds_once_its_branch_is_merged(tmp_path: Path) -> None:
    root = project(tmp_path)
    git(root, "checkout", "-q", "--", "src/report.py")
    tree = tmp_path / "tree"
    git(root, "worktree", "add", "-q", "-b", "task", str(tree))
    write(tree / "src" / "report.py", "a = 2\n")
    record(tree, LINT)
    commit(tree)
    git(root, "merge", "-q", "--no-ff", "-m", "merge", "task")
    git(root, "worktree", "remove", "--force", str(tree))
    assert checks(root)[0] == f"passed: {LINT} (ok; <when>)"


def test_each_repository_has_its_own_lines_in_their_place_among_the_others(
    tmp_path: Path,
) -> None:
    """The second one has no `.ai/` of its own: where its records lie is for it to say, not for the
    folder in which the close runs."""
    first = project(tmp_path, "first")
    second = project(tmp_path, "second", RULES.replace(LINT, "ruff check src"))
    git(second, "rm", "-q", "-r", ".ai")
    write(first / "hooks" / "hooks.json", "{}\n")
    commit(first)
    commit(second)
    record(first, LINT)
    record(second, "ruff check src", 1)
    groups = [
        *("--repo", str(first), "--paths", "src", "hooks", "--base", "HEAD~1"),
        *("--repo", str(second), "--paths", "src", "--base", "HEAD~1"),
    ]
    lines = close(first, *groups)
    assert [line for line in lines if line.startswith("Checks")] == [
        f"Checks (first): passed: {LINT} (ok; <when>)",
        f"Checks (first): no record of {FORMAT}, {TESTS} (AGENTS.md marks {OF_FOUR})",
        "Checks (second): FAILED: ruff check src (exit 1, <when>)",
        f"Checks (second): no record of {FORMAT}, {TESTS} (AGENTS.md marks {OF_FOUR})",
    ]
    assert [line.split(" ")[0] for line in lines] == [
        "Size:",
        *["Checks"] * 4,
        "Reader:",
        "Faults:",
        "Safe",
    ]
    assert lines[-1].count(RED) == 1


def test_services_that_share_the_team_projects_folder_share_no_record(
    tmp_path: Path,
) -> None:
    team = team_layout(tmp_path)
    groups: list[str] = []
    for name in ("orders", "billing"):
        git(team / name, "commit", "-q", "--allow-empty", "-m", "base")
        write(team / name / "price.py", "a = 1\n")
        groups += ["--repo", name, "--paths", "price.py", "--base", "HEAD"]
    record(team / "orders", "pytest", 1)
    lines = [line for line in close(team, *groups) if "pytest" in line]
    assert lines == ["Checks (orders): FAILED: pytest (exit 1, <when>)"]


def test_a_task_with_a_spec_has_the_lines_and_a_stop_before_the_finish_has_none(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    write(root / ".specs" / SLUG / "spec.md", "# Spec\n")
    record(root, LINT)
    assert len(checks(root)) == 2
    command = [sys.executable, "-B", str(CLOSE_STATE), "--slug", SLUG, "--no-fetch"]
    done = subprocess.run(
        [*command, "--paths", "src"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Checks" not in done.stdout and RED not in done.stdout


def test_a_record_that_cannot_be_read_is_counted_and_the_others_have_their_lines(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    record(root, FORMAT)
    (path,) = (root / CHECKS).iterdir()
    gone = path.read_text("utf-8").replace(records(root)[0]["commit"], "1" * 40)
    write(root / CHECKS / "gone.json", gone.replace(FORMAT, TESTS))
    for name, text in {"a": "", "b": '{"version": 1}', "c": "[1]", "d": "7"}.items():
        write(root / CHECKS / f"{name}.json", text)
    write(root / CHECKS / "e.json", gone.replace('"version": 1', '"version": 2'))
    assert checks(root) == [
        f"passed: {FORMAT} (ok; <when>)",
        "6 record(s) of this task cannot be read",
        f"no record of {LINT}, {TESTS} (AGENTS.md marks {OF_FOUR})",
    ]
    good = path.read_text("utf-8")
    for files in ("7", "[]"):
        write(path, re.sub(r'"files": \{[^}]*\}', f'"files": {files}', good))
        (line,) = checks(root)
        assert line.startswith("could not be read: "), line


def test_rules_that_cannot_be_opened_are_said_and_are_not_read_as_none(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    record(root, LINT)
    (root / "AGENTS.md").unlink()
    (root / "AGENTS.md").mkdir()
    passed, rules = checks(root)
    assert passed.startswith(f"passed: {LINT} (ok; <when>)")
    assert rules.startswith("AGENTS.md cannot be read ("), rules


NO_SECTION = (
    "AGENTS.md holds no command below a heading `## Commands`, the only place that is read: put the "
    "project's checks there, with `# lint`, `# type check` or `# tests` above each"
)


@pytest.mark.parametrize(
    ("rules", "line"),
    [
        (
            re.sub(r"(?m)^# (?!Rules).*\n", "", RULES),
            "AGENTS.md marks no command as a check (4 read): write `# lint`, `# type check` or "
            "`# tests` above each that is one",
        ),
        (None, NO_SECTION),
        (RULES.replace("## Commands", "## Development"), NO_SECTION),
        (
            RULES.replace(
                "```bash",
                "> TODO(project): replace with this project's real commands.\n\n```bash",
            ),
            "AGENTS.md still holds the kit's example commands (the line `TODO(project)`), so none counts "
            "as a check: write the project's own there, then take that line out",
        ),
    ],
    ids=["none marked", "no rules", "marks below another heading", "the kit's example"],
)
def test_where_no_command_is_marked_the_line_says_what_to_write(
    tmp_path: Path, rules: str | None, line: str
) -> None:
    root = project(tmp_path, rules=rules or "x\n")
    if rules is None:
        git(root, "rm", "-q", "AGENTS.md")
    assert checks(root) == [line]


def test_where_only_a_task_file_changed_no_check_is_missed(tmp_path: Path) -> None:
    root = project(tmp_path)
    write(root / "tasks" / "FEATURE-x.md", "done\n")
    assert checks(root, "--paths", "tasks/FEATURE-x.md") == []
    assert checks(root, "--paths", "src", "tasks/FEATURE-x.md") != []


def test_a_command_writes_no_line_of_its_own(tmp_path: Path) -> None:
    root = project(tmp_path)
    record(
        root, "ruff \x1b[2J check\nSafe to close: yes - all", said="done \x1b]0;x\x07"
    )
    lines = close(root)
    assert lines[0] == (
        r"Checks: passed: ruff \x1b[2J check Safe to close: yes - all "
        r"(done \x1b]0;x\x07; <when>)"
    )
    assert sum(line.startswith("Safe to close: ") for line in lines) == 1
