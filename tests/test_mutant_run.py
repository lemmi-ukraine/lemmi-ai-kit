"""`mutant_run.py`: the mutant runner's contract, a printed report and an exit code.

A reviewer proves a new test by planting a mutant, a one-line change that breaks the behaviour the
test guards, and checking that the test fails. Every task rebuilt its own loop for that, and those
loops produced false verdicts: a kill by a fixture error counted as a kill, a replaced text that
matched three sites, a stopped run's mutant taken for the baseline, a copy that was not what the
tests imported. The runner refuses each of those shapes, and these tests pin that.

Each test builds a small project under `tmp_path` (a module with `add`, two tests of it, a
definitions file) and runs the real script as a subprocess with `--python sys.executable`, so the
runner's own pytest runs in the kit's interpreter. The environment the runner gets is built, never
inherited: every `PYTEST_*` and `PYTHONPATH` entry is dropped, and a case adds what it needs.
Every case asserts the exit code and a distinguishing line of the report, because an exit code
alone cannot tell the reasons for 2 apart. The runner's pytest runs inside a copy of the project,
so the project's own files are only ever read.

Report contract
---------------

These are the report lines the tests pin, as substring or line-prefix matches. Stdout carries
every line but `error:`.

```
restored: <relative path>                       one line per file restored at start from the pristine snapshot
provenance: <module> imported from <path>       printed when probe_module is set; on a path outside the copy the
                                                line ends ", outside the copy" and no run follows
run <label>: exit <code>, <n> tests, <s> s: <the pytest command line>      one per pytest run; label is baseline, the plant id or a mutant id
baseline: green (<n> tests)
baseline: red: <node id>[, <node id>...]
baseline: collected no test (pytest exit code <code>)
plant <id>: killed by <node id>[, <node id>...]
plant <id>: not killed by <node id>[, <node id>...]     the named tests the plant did not reach
mutant <id>: killed by <node id>[, <node id>...]
mutant <id>: survived
mutant <id>: killed, not for its reason (failed: <node id>[, ...])
mutant <id>: unusable: <reason>                 reasons as the spec words them: collection error | errors, not failures |
                                                old text found <found> times, expected <declared> | timed out after <limit> s |
                                                run stopped early (<n> of <m> tests)
new tests no mutant failed: <node id>[, ...]    only when new_tests is set and some new test failed under no non-plant mutant
summary: <k> killed, <s> survived, <u> unusable, exit <code>
error: <message>                                one line on stderr for a refused definitions file, a refused --work or an
                                                unexpected exception; it names the file, the mutant id and the field
```

A test that needs "no mutant line appears" checks that no line starts with `mutant ` or `plant `.
A refusal is read from stdout and stderr together. The plant is not counted in the summary.
"""

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins"
    / "core"
    / "skills"
    / "post-task-review"
    / "scripts"
    / "mutant_run.py"
)

ADD_BODY = "return a + b"
MOD_SOURCE = f"def add(a, b):\n    {ADD_BODY}\n"
TEST_SOURCE = (
    "from mod import add\n"
    "\n\n"
    "def test_add():\n"
    "    assert add(1, 2) == 3\n"
    "\n\n"
    "def test_add_zero():\n"
    "    assert add(0, 0) == 0\n"
)
DEFAULT_FILES = {"mod.py": MOD_SOURCE, "test_mod.py": TEST_SOURCE}
TEST_ADD = "test_mod.py::test_add"
TEST_ADD_ZERO = "test_mod.py::test_add_zero"
BOTH_TESTS = [TEST_ADD, TEST_ADD_ZERO]
# What pytest 9.1.1 prints for `assert add(1, 2) == 3` when `add` returns 2, read from the
# fixture's own run (no runner involved): the failure message is
# "assert 2 == 3" then a "where 2 = add(1, 2)" line.
PYTEST_ASSERTION_TEXT = "assert 2 == 3"
DEFS_NAME = "mutants.toml"

TomlValue = str | int | Sequence[str]

RUN_LINE = re.compile(
    r"^run (?P<label>\S+): exit (?P<code>\d+), (?P<tests>\d+) tests, "
    r"(?P<secs>\d+(?:\.\d+)?) s: (?P<command>\S.*)$"
)
SUMMARY_LINE = re.compile(
    r"^summary: (?P<killed>\d+) killed, (?P<survived>\d+) survived, "
    r"(?P<unusable>\d+) unusable, exit (?P<code>\d+)$"
)
FIRST_FAILURE_FLAG = re.compile(
    r"(^|\s)(-[a-zA-Z]*x[a-zA-Z]*|--exitfirst|--maxfail\S*)(\s|$)"
)


def toml_value(value: TomlValue) -> str:
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, int):
        return str(value)
    return "[" + ", ".join(json.dumps(item) for item in value) + "]"


def mutant(
    mutant_id: str, old: str, new: str, *, file: str = "mod.py", **more: TomlValue
) -> dict[str, TomlValue]:
    """One `[[mutant]]` table; `more` adds `kind`, `count`, `expect_tests`, `expect_message` or a stray key."""
    table: dict[str, TomlValue] = {
        "id": mutant_id,
        "file": file,
        "old": old,
        "new": new,
        "reason": "planted by the test",
    }
    table.update(more)
    return table


def defs_text(
    tests: Sequence[str],
    mutants: Sequence[Mapping[str, TomlValue]],
    **run: TomlValue,
) -> str:
    lines = ["[run]", f"tests = {toml_value(tests)}"]
    lines += [f"{key} = {toml_value(value)}" for key, value in run.items()]
    for table in mutants:
        lines += ["", "[[mutant]]"]
        lines += [f"{key} = {toml_value(value)}" for key, value in table.items()]
    return "\n".join(lines) + "\n"


def plant(*, file: str = "mod.py", **more: TomlValue) -> dict[str, TomlValue]:
    """The plant of the fixture project: it breaks `add` for every named test."""
    return mutant(
        "P", ADD_BODY, "raise SystemExit(99)", file=file, kind="plant", **more
    )


@dataclass(frozen=True)
class Fixture:
    root: Path
    project: Path
    defs: Path
    work: Path


def build(
    tmp_path: Path,
    mutants: Sequence[Mapping[str, TomlValue]],
    *,
    tests: Sequence[str] | None = None,
    files: Mapping[str, str] | None = None,
    **run: TomlValue,
) -> Fixture:
    """Write the project and its definitions file under `tmp_path`; `files` replaces the default two."""
    project = tmp_path / "project"
    for name, text in (DEFAULT_FILES if files is None else files).items():
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    defs = tmp_path / DEFS_NAME
    defs.write_text(
        defs_text(BOTH_TESTS if tests is None else tests, mutants, **run),
        encoding="utf-8",
        newline="\n",
    )
    return Fixture(tmp_path, project, defs, tmp_path / "probe-work")


@dataclass(frozen=True)
class Report:
    returncode: int
    stdout: str
    stderr: str

    @property
    def out_lines(self) -> list[str]:
        return self.stdout.splitlines()

    @property
    def all_lines(self) -> list[str]:
        return self.stdout.splitlines() + self.stderr.splitlines()


def runner_env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("PYTEST_") and key != "PYTHONPATH"
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra or {})
    return env


def run_runner(
    fx: Fixture,
    *flags: str,
    work: bool = True,
    env: Mapping[str, str] | None = None,
    timeout: float = 120,
) -> Report:
    """Run the real script; `work=False` leaves `--work` off so the runner makes its own folder."""
    assert SCRIPT.is_file(), f"{SCRIPT.name} not found"
    command = [
        sys.executable,
        "-B",
        str(SCRIPT),
        "--defs",
        str(fx.defs),
        "--project",
        str(fx.project),
        "--python",
        sys.executable,
    ]
    if work:
        command += ["--work", str(fx.work)]
    command += flags
    done = subprocess.run(
        command,
        cwd=fx.root,
        env=runner_env(env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout,
    )
    return Report(done.returncode, done.stdout, done.stderr)


def line_with(report: Report, prefix: str) -> str:
    """The one stdout line that starts with `prefix`."""
    found = [line for line in report.out_lines if line.startswith(prefix)]
    assert len(found) == 1, (
        f"expected one stdout line starting {prefix!r}, found {found!r} in:\n{report.stdout}"
        f"\n--- stderr:\n{report.stderr}"
    )
    return found[0]


def verdict_of(report: Report, label: str, kind: str = "mutant") -> str:
    prefix = f"{kind} {label}: "
    return line_with(report, prefix)[len(prefix) :]


def node_ids(text: str) -> set[str]:
    return {item.strip() for item in text.split(",") if item.strip()}


def killers(verdict: str) -> set[str]:
    prefix = "killed by "
    assert verdict.startswith(prefix), verdict
    return node_ids(verdict[len(prefix) :])


def run_lines(report: Report) -> list[re.Match[str]]:
    parsed: list[re.Match[str]] = []
    for line in report.out_lines:
        if line.startswith("run "):
            match = RUN_LINE.match(line)
            assert match is not None, f"a run line that breaks the contract: {line!r}"
            parsed.append(match)
    return parsed


def run_labels(report: Report) -> list[str]:
    return [match["label"] for match in run_lines(report)]


def summary_of(report: Report) -> re.Match[str]:
    match = SUMMARY_LINE.match(line_with(report, "summary:"))
    assert match is not None, report.stdout
    assert int(match["code"]) == report.returncode, report.stdout
    return match


def error_line(report: Report) -> str:
    """The one `error:` line of a refusal, read from stdout and stderr together; never a traceback."""
    found = [line for line in report.all_lines if line.startswith("error:")]
    assert len(found) == 1, (
        f"expected one error line, found {found!r}:\n{report.stdout}\n--- stderr:\n{report.stderr}"
    )
    assert "Traceback" not in report.stdout + report.stderr
    return found[0]


def assert_names(line: str, *patterns: str) -> None:
    for pattern in patterns:
        assert re.search(pattern, line), f"{pattern!r} is not in {line!r}"


def word(text: str) -> str:
    return rf"\b{re.escape(text)}\b"


def assert_no_measured_line(report: Report) -> None:
    measured = [
        line for line in report.out_lines if line.startswith(("mutant ", "plant "))
    ]
    assert measured == [], report.stdout


def assert_nothing_ran(report: Report, fx: Fixture) -> None:
    ran = [
        line
        for line in report.out_lines
        if line.startswith(("run ", "baseline", "plant ", "mutant "))
    ]
    assert ran == [], report.stdout
    assert not (fx.work / "junit").exists()


def snapshot(folder: Path, skip: Path | None = None) -> dict[str, str]:
    """Every path under `folder` with its sha-256 (a folder is marked), less `skip`."""
    state: dict[str, str] = {}
    for path in sorted(folder.rglob("*")):
        if skip is not None and (path == skip or skip in path.parents):
            continue
        state[path.relative_to(folder).as_posix()] = (
            "<folder>"
            if path.is_dir()
            else hashlib.sha256(path.read_bytes()).hexdigest()
        )
    return state


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def non_stdlib_imports(source: str) -> list[str]:
    """Top-level modules that `source` imports and the standard library does not provide."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules = [node.module]
        else:
            continue
        found.update(
            top
            for top in (name.split(".")[0] for name in modules)
            if top not in sys.stdlib_module_names
        )
    return sorted(found)


def test_a_mutant_every_named_test_fails_under_is_killed_by_all_of_them(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)
    assert killers(verdict_of(report, "P", "plant")) == set(BOTH_TESTS)
    assert line_with(report, "baseline:") == "baseline: green (2 tests)"
    runs = run_lines(report)
    assert [match["label"] for match in runs] == ["baseline", "P", "M1"]
    for match in runs:
        assert "pytest" in match["command"], match.string
        assert FIRST_FAILURE_FLAG.search(match["command"]) is None, match.string
    assert int(next(m for m in runs if m["label"] == "M1")["tests"]) == 2
    summary = summary_of(report)
    assert (summary["killed"], summary["survived"], summary["unusable"]) == (
        "1",
        "0",
        "0",
    )


def test_a_project_option_that_stops_at_the_first_failure_never_gives_a_one_test_kill(
    tmp_path: Path,
) -> None:
    stop_at_first = '[tool.pytest.ini_options]\naddopts = "-x"\n'
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        files={**DEFAULT_FILES, "pyproject.toml": stop_at_first},
    )
    report = run_runner(fx)
    if report.returncode == 0:
        # The runner took the option out of its runs: both tests must show as killers.
        assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)
    else:
        # The runner saw that the run stopped early, and says so instead of reporting a kill.
        assert report.returncode == 2, report.stdout + report.stderr
        assert "run stopped early (1 of 2 tests)" in report.stdout, report.stdout
        assert not [
            line for line in report.out_lines if line.startswith("mutant M1: killed")
        ]


def test_a_mutant_no_named_test_fails_under_survives_and_the_run_exits_1(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return b + a")])
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    assert verdict_of(report, "M1") == "survived"
    summary = summary_of(report)
    assert (summary["killed"], summary["survived"], summary["unusable"]) == (
        "0",
        "1",
        "0",
    )


def test_a_red_baseline_is_named_and_no_mutant_is_run(tmp_path: Path) -> None:
    test_wrong = "test_mod.py::test_wrong"
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=[*BOTH_TESTS, test_wrong],
        files={
            **DEFAULT_FILES,
            "test_mod.py": TEST_SOURCE
            + "\n\ndef test_wrong():\n    assert add(1, 2) == 4\n",
        },
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert line_with(report, "baseline:") == f"baseline: red: {test_wrong}"
    assert_no_measured_line(report)


@pytest.mark.parametrize(
    ("selection", "extra_files", "code"),
    [
        pytest.param(
            "test_mod.py::test_missing", {}, 4, id="a-node-id-that-does-not-exist"
        ),
        pytest.param(
            "test_empty.py", {"test_empty.py": "X = 1\n"}, 5, id="a-file-with-no-test"
        ),
    ],
)
def test_a_baseline_that_collects_no_test_is_reported_with_pytests_exit_code(
    tmp_path: Path, selection: str, extra_files: dict[str, str], code: int
) -> None:
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=[selection],
        files={**DEFAULT_FILES, **extra_files},
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert (
        line_with(report, "baseline:")
        == f"baseline: collected no test (pytest exit code {code})"
    )
    assert_no_measured_line(report)


def test_a_mutant_that_breaks_collection_is_unusable_and_not_counted_killed(
    tmp_path: Path,
) -> None:
    # Measured with pytest 9.1.1: named by node id, a module that fails to import makes pytest
    # exit 4 ("found no collectors"), and named by file it exits 2; both write one `error`
    # element, "collection failure", and no `failure`. The verdict must not depend on which.
    fx = build(tmp_path, [plant(), mutant("M1", "def add(a, b):", "def add(a, b)")])
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "M1").startswith("unusable: collection error")
    summary = summary_of(report)
    assert (summary["killed"], summary["survived"], summary["unusable"]) == (
        "0",
        "0",
        "1",
    )


def test_a_mutant_that_only_breaks_a_fixture_is_unusable_not_killed(
    tmp_path: Path,
) -> None:
    uses_fixture = "test_mod.py::test_add_with_numbers"
    fx = build(
        tmp_path,
        [
            plant(),
            mutant(
                "M1",
                "return (1, 2)",
                'raise RuntimeError("fixture broke")',
                file="conftest.py",
            ),
        ],
        tests=[*BOTH_TESTS, uses_fixture],
        files={
            "mod.py": MOD_SOURCE,
            "test_mod.py": TEST_SOURCE
            + "\n\ndef test_add_with_numbers(numbers):\n    assert add(*numbers) == 3\n",
            "conftest.py": "import pytest\n\n\n@pytest.fixture\ndef numbers():\n    return (1, 2)\n",
        },
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "M1").startswith("unusable: errors, not failures")
    assert summary_of(report)["killed"] == "0"


def test_an_old_text_that_is_absent_makes_the_mutant_unusable_and_untouched(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", "return a - b", "return a * b")])
    report = run_runner(fx, "--keep")
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "M1").startswith(
        "unusable: old text found 0 times, expected 1"
    )
    assert "M1" not in run_labels(report)
    assert digest(fx.work / "copy" / "mod.py") == digest(fx.project / "mod.py")


def test_an_old_text_found_twice_makes_the_mutant_unusable(tmp_path: Path) -> None:
    twice = MOD_SOURCE + f"\n\ndef add_again(a, b):\n    {ADD_BODY}\n"
    fx = build(
        tmp_path,
        [
            plant(count=2),
            mutant("M1", ADD_BODY, "return a + b + 1"),
        ],
        files={**DEFAULT_FILES, "mod.py": twice},
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "M1").startswith(
        "unusable: old text found 2 times, expected 1"
    )
    assert "M1" not in run_labels(report)


def test_a_mutant_that_changes_nothing_is_refused_before_any_run(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("m-no-change", ADD_BODY, ADD_BODY)])
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), word("m-no-change"), re.escape(DEFS_NAME))
    assert_nothing_ran(report, fx)


def test_a_plant_that_leaves_named_tests_passing_stops_the_run(tmp_path: Path) -> None:
    blind_plant = mutant("P", "return 0", "return 1", file="other.py", kind="plant")
    fx = build(
        tmp_path,
        [blind_plant, mutant("M1", ADD_BODY, "return a + b + 1")],
        files={**DEFAULT_FILES, "other.py": "def unused():\n    return 0\n"},
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    missed = verdict_of(report, "P", "plant")
    prefix = "not killed by "
    assert missed.startswith(prefix), missed
    assert node_ids(missed[len(prefix) :]) == set(BOTH_TESTS)
    for line in report.out_lines:
        if line.startswith("mutant M1:"):
            assert "killed" not in line and "survived" not in line, line


SRC_FILES = {"src/mod.py": MOD_SOURCE, "test_mod.py": TEST_SOURCE}


def test_a_module_imported_from_outside_the_copy_stops_the_run_before_any_run(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [
            plant(file="src/mod.py"),
            mutant("M1", ADD_BODY, "return a + b + 1", file="src/mod.py"),
        ],
        files=SRC_FILES,
        probe_module="mod",
        import_roots=[],
    )
    original = fx.project / "src"
    report = run_runner(fx, env={"PYTHONPATH": str(original)})
    assert report.returncode == 2, report.stdout + report.stderr
    provenance = line_with(report, "provenance:")
    match = re.fullmatch(
        r"provenance: mod imported from (?P<path>.+), outside the copy", provenance
    )
    assert match is not None, provenance
    assert Path(match["path"]).resolve() == (original / "mod.py").resolve()
    assert run_labels(report) == []
    assert_no_measured_line(report)


def test_an_import_root_makes_the_copy_the_import_and_the_run_proceeds(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [
            plant(file="src/mod.py"),
            mutant("M1", ADD_BODY, "return a + b + 1", file="src/mod.py"),
        ],
        files=SRC_FILES,
        probe_module="mod",
        import_roots=["src"],
    )
    report = run_runner(fx, env={"PYTHONPATH": str(fx.project / "src")})
    assert report.returncode == 0, report.stdout + report.stderr
    provenance = line_with(report, "provenance:")
    match = re.fullmatch(r"provenance: mod imported from (?P<path>.+)", provenance)
    assert match is not None, provenance
    assert "outside the copy" not in provenance
    assert Path(match["path"]).resolve().is_relative_to((fx.work / "copy").resolve())
    assert killers(verdict_of(report, "P", "plant")) == set(BOTH_TESTS)
    assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)


def test_a_kill_by_a_test_that_was_not_expected_to_fail_is_not_for_its_reason(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [
            plant(),
            mutant("M1", ADD_BODY, "return a * b", expect_tests=[TEST_ADD_ZERO]),
        ],
    )
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    match = re.fullmatch(
        r"killed, not for its reason \(failed: (?P<ids>.+)\)", verdict_of(report, "M1")
    )
    assert match is not None, report.stdout
    assert node_ids(match["ids"]) == {TEST_ADD}


def test_a_kill_without_the_expected_message_is_not_for_its_reason(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [
            plant(),
            mutant(
                "M1",
                ADD_BODY,
                "return a * b",
                expect_tests=[TEST_ADD],
                expect_message="boom",
            ),
        ],
    )
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    match = re.fullmatch(
        r"killed, not for its reason \(failed: (?P<ids>.+)\)", verdict_of(report, "M1")
    )
    assert match is not None, report.stdout
    assert node_ids(match["ids"]) == {TEST_ADD}


def test_a_kill_with_the_expected_test_and_message_is_killed(tmp_path: Path) -> None:
    fx = build(
        tmp_path,
        [
            plant(),
            mutant(
                "M1",
                ADD_BODY,
                "return a * b",
                expect_tests=[TEST_ADD],
                expect_message=PYTEST_ASSERTION_TEXT,
            ),
        ],
    )
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert killers(verdict_of(report, "M1")) == {TEST_ADD}


def test_a_work_folder_left_by_a_stopped_run_is_restored_before_the_baseline(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    first = run_runner(fx, "--keep")
    assert first.returncode == 0, first.stdout + first.stderr
    assert not [line for line in first.out_lines if line.startswith("restored:")]
    stopped_copy = fx.work / "copy" / "mod.py"
    stopped_copy.write_text(
        MOD_SOURCE.replace(ADD_BODY, "return a + b + 1"), encoding="utf-8", newline="\n"
    )
    second = run_runner(fx)
    assert second.returncode == 0, second.stdout + second.stderr
    restored = [line for line in second.out_lines if line.startswith("restored:")]
    assert restored == ["restored: mod.py"]
    baseline = line_with(second, "baseline:")
    assert baseline == "baseline: green (2 tests)"
    assert second.out_lines.index(restored[0]) < second.out_lines.index(baseline)
    assert stopped_copy.read_text(encoding="utf-8") == MOD_SOURCE


def test_a_work_folder_holding_unrelated_files_is_refused_and_left_untouched(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    fx.work.mkdir()
    (fx.work / "notes.txt").write_text(
        "not the runner's\n", encoding="utf-8", newline="\n"
    )
    before = snapshot(fx.work)
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert fx.work.name in error_line(report)
    assert snapshot(fx.work) == before
    assert run_labels(report) == []


def test_a_work_folder_with_a_lock_is_refused_naming_its_pid(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    first = run_runner(fx, "--keep")
    assert first.returncode == 0, first.stdout + first.stderr
    lock = fx.work / ".lock"
    lock.write_text("424242\n", encoding="utf-8", newline="\n")
    stopped_copy = fx.work / "copy" / "mod.py"
    mutated = MOD_SOURCE.replace(ADD_BODY, "return a + b + 1")
    stopped_copy.write_text(mutated, encoding="utf-8", newline="\n")
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), word("424242"))
    assert not [line for line in report.out_lines if line.startswith("restored:")]
    assert stopped_copy.read_text(encoding="utf-8") == mutated
    assert lock.read_text(encoding="utf-8") == "424242\n"
    assert run_labels(report) == []


def test_a_new_test_that_no_mutant_fails_is_named_without_changing_the_exit(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a * b")],
        new_tests=[TEST_ADD_ZERO, TEST_ADD],
    )
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert killers(verdict_of(report, "M1")) == {TEST_ADD}
    unfired = line_with(report, "new tests no mutant failed:")
    prefix = "new tests no mutant failed: "
    # Only the new test that failed under no mutant but the plant: test_add failed under M1.
    assert node_ids(unfired[len(prefix) :]) == {TEST_ADD_ZERO}


def test_a_run_that_exceeds_the_time_limit_is_unusable(tmp_path: Path) -> None:
    sleeps = f'__import__("time").sleep(30)\n    {ADD_BODY}'
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, sleeps)])
    started = time.monotonic()
    report = run_runner(fx, "--timeout", "3", timeout=60)
    elapsed = time.monotonic() - started
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "M1").startswith("unusable: timed out after 3 s")
    assert elapsed < 20, f"the runner took {elapsed:.1f} s"


@dataclass(frozen=True)
class Refusal:
    """A definitions file the runner must refuse, and what its error line must name."""

    defs: Callable[[Path], str]
    names: tuple[str, ...]


def _not_toml(project: Path) -> str:
    # The parse error sits on line 3 of this text.
    return '[run]\ntests = ["test_mod.py::test_add"]\nthis is not toml\n'


def _without_old(project: Path) -> str:
    bad = mutant("m-no-old", ADD_BODY, "return a + b + 1")
    del bad["old"]
    return defs_text(BOTH_TESTS, [plant(), bad])


def _with_a_stray_key(project: Path) -> str:
    return defs_text(
        BOTH_TESTS, [plant(), mutant("m-typo", ADD_BODY, "return a + b + 1", olde="x")]
    )


def _with_an_absolute_file(project: Path) -> str:
    bad = mutant(
        "m-absolute", ADD_BODY, "return a + b + 1", file=str(project / "mod.py")
    )
    return defs_text(BOTH_TESTS, [plant(), bad])


def _without_a_plant(project: Path) -> str:
    return defs_text(BOTH_TESTS, [mutant("M1", ADD_BODY, "return a + b + 1")])


def _with_two_plants(project: Path) -> str:
    first = mutant("plant-one", ADD_BODY, "raise SystemExit(99)", kind="plant")
    second = mutant("plant-two", ADD_BODY, "raise SystemExit(98)", kind="plant")
    return defs_text(BOTH_TESTS, [first, second])


def _with_a_file_outside_the_project(project: Path) -> str:
    bad = mutant("m-escape", ADD_BODY, "return a + b + 1", file="../outside.py")
    return defs_text(BOTH_TESTS, [plant(), bad])


@pytest.mark.parametrize(
    "refusal",
    [
        pytest.param(Refusal(_not_toml, (r"\bline 3\b|:3\b",)), id="not-toml"),
        pytest.param(
            Refusal(_without_old, (word("m-no-old"), word("old"))), id="no-old"
        ),
        pytest.param(
            Refusal(_with_a_stray_key, (word("m-typo"), word("olde"))), id="stray-key"
        ),
        pytest.param(
            Refusal(_with_an_absolute_file, (word("m-absolute"), word("file"))),
            id="absolute-file",
        ),
        pytest.param(Refusal(_without_a_plant, (word("kind"),)), id="no-plant"),
        pytest.param(
            Refusal(_with_two_plants, (word("plant-one"), word("plant-two"))),
            id="two-plants",
        ),
        pytest.param(
            Refusal(_with_a_file_outside_the_project, (word("m-escape"), word("file"))),
            id="file-outside-the-project",
        ),
    ],
)
def test_an_invalid_definitions_file_is_refused_naming_file_mutant_and_field(
    tmp_path: Path, refusal: Refusal
) -> None:
    fx = build(tmp_path, [plant()])
    fx.defs.write_text(refusal.defs(fx.project), encoding="utf-8", newline="\n")
    (tmp_path / "outside.py").write_text(
        f"{ADD_BODY}\n", encoding="utf-8", newline="\n"
    )
    before = snapshot(tmp_path, skip=fx.work)
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(DEFS_NAME), *refusal.names)
    assert_nothing_ran(report, fx)
    assert snapshot(tmp_path, skip=fx.work) == before


def test_a_run_never_writes_the_project(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    scratch = tmp_path / "scratch-tmp"
    scratch.mkdir()
    project_before = snapshot(fx.project)
    around_before = snapshot(tmp_path, skip=scratch)
    report = run_runner(fx, work=False, env={"TMPDIR": str(scratch)})
    assert report.returncode == 0, report.stdout + report.stderr
    assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)
    assert snapshot(fx.project) == project_before
    assert snapshot(tmp_path, skip=scratch) == around_before


def test_a_survivor_and_an_unusable_mutant_together_exit_2_not_1(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [
            plant(),
            mutant("M1", ADD_BODY, "return b + a"),
            mutant("M2", "return a - b", "return a * b"),
        ],
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "M1") == "survived"
    assert verdict_of(report, "M2").startswith(
        "unusable: old text found 0 times, expected 1"
    )
    summary = summary_of(report)
    assert (summary["killed"], summary["survived"], summary["unusable"]) == (
        "0",
        "1",
        "1",
    )


def test_the_runner_imports_only_the_standard_library() -> None:
    planted = "import os\nimport requests.adapters\nfrom yaml import safe_load\nimport tomllib\n"
    assert non_stdlib_imports(planted) == ["requests", "yaml"]
    assert non_stdlib_imports("import os\nfrom pathlib import Path\n") == []
    assert SCRIPT.is_file(), f"{SCRIPT.name} not found"
    assert non_stdlib_imports(SCRIPT.read_text(encoding="utf-8")) == []


def test_an_unexpected_error_exits_2_with_one_error_line_and_no_traceback(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    fx.work.write_text("a file, not a folder\n", encoding="utf-8", newline="\n")
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert error_line(report).startswith("error:")
    assert_no_measured_line(report)
    assert run_labels(report) == []
