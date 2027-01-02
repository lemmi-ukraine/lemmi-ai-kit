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
every line but `error:`. What a terminal acts on in a name or a message is printed as its escape,
and the `--json` file holds the line without these escapes.

```
restored: <relative path>                       one line per file put back from the pristine snapshot, at start or before
                                                a pytest run, the baseline included
removed: <relative path>                        one line per file a run left in the copy that no manifest lists, removed
                                                before the next pytest run (what the test interpreter's own set-up
                                                made, its `.venv` too, is kept, a reused work folder too)
old version <id>: <file> as in commit <id>      one line for each `commit` in the definitions file (test_mutant_run_versions.py)
provenance: <module> imported from <path>       printed when probe_module is set; on a path outside the copy the
                                                line ends ", outside the copy" and no run follows
logs: <folder>                                  printed before the first run; ends " (removed at the end)" for a temporary
                                                work folder without --keep
judged: commit <id>                             the project's last commit; with changed or new files the line goes on
                                                " and <n> file(s) that differ from it: <path>[, <path>...]", ten of them named
judged: no commit known (<why>)                 a project without a commit, or no git
run <label>: exit <code>, <n> tests, <s> s: <the pytest command line>      one per pytest run; label is baseline, the plant id, a mutant id or closing
baseline: green (<n> tests)
to come: <n> runs, about <time> in all          behind a green baseline, from the time that it took
baseline: red: <node id>[, <node id>...]
baseline: collected no test (pytest exit code <code>)
plant <id>: killed by <node id>[, <node id>...]
plant <id>: not killed by <node id>[, <node id>...]     the named tests the plant did not reach
mutant <id>: killed by <node id>[, <node id>...]
mutant <id>: survived
mutant <id>: killed, not for its reason (failed: <node id>[, ...])
first message under <id>: <text>                behind the verdict on a fault from a commit under which a test failed: its first line, and behind " / " what
                                                was compared, or the two lines behind it, where the first does not say it; then, where it was so,
                                                "not counted under <id>, failed at no assertion: <node id>[, ...]" and "older tests fail under <id>
                                                too, so the old file does not fit today's code, or the fix changed these tests or made them green:
                                                <node id>[, ...]"
harmless <id>: green                            a version that is right too; or "red, so a test depends on how the code is written, or
                                                this version is not harmless: <node id>[, ...]", or "unusable: <reason>"
mutant <id>: unusable: <reason>                 reasons as the spec words them: collection error | errors, not failures |
                                                old text found <found> times, expected <declared> | timed out after <limit> s |
                                                run stopped early (<n> of <m> tests) |
                                                only tests failed that were not green in the baseline: <node id>[, ...] |
                                                the copy changed: <path>[, ...] | the mutated file is no longer valid Python
closing: not green again, so no kill above stands: <why>      only when the unchanged tests, run once more at the end, are not green
new tests no mutant failed: <node id>[, ...]    only when new_tests is set and some new test failed under no non-plant mutant
summary: <k> killed, <s> survived, <u> unusable, exit <code>      with harmless versions ", <g> of <n> harmless green" before the exit
error: <message>                                one line on stderr for a refused definitions file, a refused --work, a
                                                refused argument (an unknown option, a value that cannot be read) or an
                                                unexpected exception, or `error: interrupted` after SIGTERM, SIGHUP or
                                                Ctrl-C; it names the file, the mutant id and the field
```

A test that needs "no mutant line appears" checks that no line starts with `mutant ` or `plant `.
A refusal is read from stdout and stderr together. The plant is not counted in the summary.
"""

import ast
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from spellings import other_names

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


def runner_command(
    fx: Fixture, *flags: str, work: bool = True, python: bool = True
) -> list[str]:
    """The runner's command line; `python=False` leaves `--python` off so the runner picks its own."""
    assert SCRIPT.is_file(), f"{SCRIPT.name} not found"
    command = [
        sys.executable,
        "-B",
        str(SCRIPT),
        "--defs",
        str(fx.defs),
        "--project",
        str(fx.project),
    ]
    if python:
        command += ["--python", sys.executable]
    if work:
        command += ["--work", str(fx.work)]
    return [*command, *flags]


def run_runner(
    fx: Fixture,
    *flags: str,
    work: bool = True,
    python: bool = True,
    env: Mapping[str, str] | None = None,
    timeout: float = 120,
    cwd: Path | None = None,
) -> Report:
    """Run the real script; `work=False` leaves `--work` off so the runner makes its own folder."""
    done = subprocess.run(
        runner_command(fx, *flags, work=work, python=python),
        cwd=cwd or fx.root,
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
    assert [match["label"] for match in runs] == ["baseline", "P", "M1", "closing"]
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
    # The fixture calls the project's code, which the mutant breaks: a mutant in `conftest.py`
    # itself is refused as a test file.
    uses_fixture = "test_mod.py::test_add_with_numbers"
    fx = build(
        tmp_path,
        [
            plant(),
            mutant("M1", "return (1, 2)", 'raise RuntimeError("fixture broke")'),
        ],
        tests=[*BOTH_TESTS, uses_fixture],
        files={
            "mod.py": f"{MOD_SOURCE}\n\ndef numbers():\n    return (1, 2)\n",
            "test_mod.py": TEST_SOURCE
            + "\n\ndef test_add_with_numbers(numbers):\n    assert add(*numbers) == 3\n",
            "conftest.py": "import pytest\n\nimport mod\n\n\n@pytest.fixture\ndef numbers():\n    return mod.numbers()\n",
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
    """The runs that do come to their end need three seconds each on a busy computer, so the limit has room."""
    sleeps = f'__import__("time").sleep(300)\n    {ADD_BODY}'
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, sleeps)])
    started = time.monotonic()
    report = run_runner(fx, "--timeout", "12", timeout=280)
    elapsed = time.monotonic() - started
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "M1").startswith("unusable: timed out after 12 s")
    assert elapsed < 200, f"the runner took {elapsed:.1f} s"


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


def test_a_definitions_file_with_a_byte_order_mark_is_read(tmp_path: Path) -> None:
    """Windows PowerShell 5.1 writes one in front of a file that it saves as UTF-8, and the refusal named line 1,
    which looks right to everybody."""
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    fx.defs.write_bytes(b"\xef\xbb\xbf" + fx.defs.read_bytes())
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)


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


# ----------------------------------------------------------- shapes the first review found


POSIX_ONLY = pytest.mark.skipif(
    os.name == "nt",
    reason="a stand-in shell program, process groups and `ps`; the Windows stop path has not been run",
)
TMP_PATH_TEST = (
    "\n\ndef test_add_in_tmp(tmp_path):\n"
    "    (tmp_path / 'note.txt').write_text('x', encoding='utf-8')\n"
    "    assert add(1, 2) == 3\n"
)
TEST_ADD_IN_TMP = "test_mod.py::test_add_in_tmp"
WEAK_TEST_SOURCE = TEST_SOURCE.replace(
    "add(1, 2) == 3", "add(1, 2) is not None"
).replace("add(0, 0) == 0", "add(0, 0) is not None")
ADD_MESSAGE = "add lost a number"
MESSAGE_TEST_SOURCE = TEST_SOURCE.replace(
    "assert add(1, 2) == 3\n", f'assert add(1, 2) == 3, "{ADD_MESSAGE}"\n'
)
NOT_FOR_ITS_REASON = re.compile(r"killed, not for its reason \(failed: (?P<ids>.+)\)")


def test_a_project_whose_tests_use_tmp_path_is_measured(tmp_path: Path) -> None:
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=[*BOTH_TESTS, TEST_ADD_IN_TMP],
        files={**DEFAULT_FILES, "test_mod.py": TEST_SOURCE + TMP_PATH_TEST},
    )
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert line_with(report, "baseline:") == "baseline: green (3 tests)"
    assert killers(verdict_of(report, "M1")) == {*BOTH_TESTS, TEST_ADD_IN_TMP}


def test_a_reused_work_folder_is_refused_when_the_project_changed(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    first = run_runner(fx)
    assert first.returncode == 0, first.stdout + first.stderr
    assert killers(verdict_of(first, "M1")) == set(BOTH_TESTS)
    (fx.project / "test_mod.py").write_text(
        WEAK_TEST_SOURCE, encoding="utf-8", newline="\n"
    )
    before = snapshot(fx.work)
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(fx.work.name), r"test_mod\.py")
    assert run_labels(report) == []
    assert_no_measured_line(report)
    assert snapshot(fx.work) == before
    control = run_runner(replace(fx, work=tmp_path / "fresh-work"))
    assert control.returncode == 1, control.stdout + control.stderr
    assert verdict_of(control, "M1") == "survived"


def test_a_reused_work_folder_is_refused_for_another_project(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    first = run_runner(fx)
    assert first.returncode == 0, first.stdout + first.stderr
    other = tmp_path / "other-project"
    shutil.copytree(fx.project, other)
    report = run_runner(fx, "--project", str(other))
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(
        error_line(report), re.escape(fx.work.name), re.escape(str(other.resolve()))
    )
    assert run_labels(report) == []


def test_a_changed_project_is_named_by_at_most_ten_paths(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    first = run_runner(fx)
    assert first.returncode == 0, first.stdout + first.stderr
    for number in range(12):
        (fx.project / f"extra{number:02d}.txt").write_text(
            "new\n", encoding="utf-8", newline="\n"
        )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert len(re.findall(r"extra\d\d\.txt", error_line(report))) == 10
    assert run_labels(report) == []


def test_an_expected_message_that_only_the_tests_source_holds_is_not_for_its_reason(
    tmp_path: Path,
) -> None:
    # The mutant raises AttributeError, so the assertion that carries the message never fails; the
    # message still shows in the failure text as the quoted source line of the test.
    fx = build(
        tmp_path,
        [
            plant(),
            mutant(
                "M1",
                ADD_BODY,
                "return a.missing",
                expect_tests=[TEST_ADD],
                expect_message=ADD_MESSAGE,
            ),
        ],
        files={**DEFAULT_FILES, "test_mod.py": MESSAGE_TEST_SOURCE},
    )
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    match = NOT_FOR_ITS_REASON.fullmatch(verdict_of(report, "M1"))
    assert match is not None, report.stdout
    assert node_ids(match["ids"]) == set(BOTH_TESTS)


def test_an_expected_message_that_the_failure_prints_is_for_its_reason(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [
            plant(),
            mutant(
                "M1",
                ADD_BODY,
                "return a + b + 1",
                expect_tests=[TEST_ADD],
                expect_message=ADD_MESSAGE,
            ),
        ],
        files={**DEFAULT_FILES, "test_mod.py": MESSAGE_TEST_SOURCE},
    )
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)


STAND_IN_UV = """\
import json
import os
import shlex
import sys
from pathlib import Path

args = sys.argv[1:]
saw = {name: os.environ.get(name) for name in ("UV_PROJECT_ENVIRONMENT", "VIRTUAL_ENV")}
Path(os.environ["STAND_IN_RECORD"]).write_text(json.dumps(saw), encoding="utf-8")
if os.environ["STAND_IN_PRINTS"] == "outside":
    print(sys.executable)
else:
    interpreter = Path(args[args.index("--project") + 1]) / ".venv" / "bin" / "python"
    built = interpreter.exists()
    interpreter.parent.mkdir(parents=True, exist_ok=True)
    interpreter.write_text(
        "#!/bin/sh\\nexec " + shlex.quote(sys.executable) + ' "$@"\\n', encoding="utf-8"
    )
    interpreter.chmod(0o755)
    if not built:
        generated = interpreter.parents[2] / "generated.txt"
        generated.write_text("made by uv\\n", encoding="utf-8")
        if rewrites := os.environ.get("STAND_IN_REWRITES"):
            (interpreter.parents[2] / rewrites).write_text("READY = True\\n", encoding="utf-8")
    print(interpreter)
"""


@dataclass(frozen=True)
class StandInUv:
    """A `uv` the runner finds first on PATH. It records the `uv` variables it was given and prints
    either a program inside the copy's `.venv` (a shell wrapper around the test's own interpreter:
    a link to a virtual environment's python would not see that environment's packages), after it
    made a file in the copy outside `.venv` as an environment's set-up can (only the first time:
    a built environment is not built again), or the test's own
    interpreter, which lies outside the copy. With STAND_IN_REWRITES that first set-up also
    rewrites the named file of the copy."""

    record: Path
    env: dict[str, str]


def stand_in_uv(root: Path, prints: str) -> StandInUv:
    folder = root / "stand-in-bin"
    folder.mkdir()
    helper = root / "stand_in_uv.py"
    helper.write_text(STAND_IN_UV, encoding="utf-8", newline="\n")
    program = folder / "uv"
    program.write_text(
        f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(helper))} "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    program.chmod(0o755)
    record = root / "uv-saw.json"
    path = os.pathsep.join([str(folder), os.environ.get("PATH", os.defpath)])
    env = {"PATH": path, "STAND_IN_RECORD": str(record), "STAND_IN_PRINTS": prints}
    return StandInUv(record, env)


@POSIX_ONLY
def test_the_uv_variables_of_the_caller_never_reach_uv_and_the_copy_gets_its_own_environment(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        files={**DEFAULT_FILES, "uv.lock": "version = 1\n"},
    )
    stand_in = stand_in_uv(tmp_path, "inside")
    elsewhere = tmp_path / "elsewhere-env"
    virtual = tmp_path / "virtual-env"
    env = {
        **stand_in.env,
        "UV_PROJECT_ENVIRONMENT": str(elsewhere),
        "VIRTUAL_ENV": str(virtual),
    }
    report = run_runner(fx, python=False, env=env)
    assert report.returncode == 0, report.stdout + report.stderr
    copy = fx.work.resolve() / "copy"
    assert json.loads(stand_in.record.read_text(encoding="utf-8")) == {
        "UV_PROJECT_ENVIRONMENT": str(copy / ".venv"),
        "VIRTUAL_ENV": None,
    }
    assert not elsewhere.exists()
    assert not virtual.exists()
    assert run_lines(report)[0]["command"].startswith(
        str(copy / ".venv" / "bin" / "python")
    )
    assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)
    # What uv's own set-up put in the copy is not a run's leftover, so no run removes it.
    assert (copy / "generated.txt").is_file()
    assert not [line for line in report.out_lines if line.startswith("removed:")]


@POSIX_ONLY
def test_a_uv_interpreter_outside_the_copy_is_refused_before_any_run(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        files={**DEFAULT_FILES, "uv.lock": "version = 1\n"},
    )
    stand_in = stand_in_uv(tmp_path, "outside")
    report = run_runner(fx, python=False, env=stand_in.env)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(sys.executable))
    assert run_labels(report) == []
    assert_no_measured_line(report)


SLEEPS = f'__import__("time").sleep(120)\n    {ADD_BODY}'


def processes_holding(text: str) -> list[int]:
    """The pids of the processes whose command line holds `text`. `ps` lists every process of the
    machine, and one whose command line is not UTF-8 is no reason to fail."""
    done = subprocess.run(
        ["ps", "-axww", "-o", "pid=,command="],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    found: list[int] = []
    for line in done.stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit() and text in command:
            found.append(int(pid))
    return found


@dataclass(frozen=True)
class Started:
    process: subprocess.Popen[bytes]
    stdout: Path
    stderr: Path


@contextlib.contextmanager
def started_runner(fx: Fixture, *flags: str) -> Generator[Started]:
    """The runner as a child of the test. When the block ends, the runner and whatever still holds
    the work folder's path (a pytest child it left behind) are killed: those are this test's own."""
    out = fx.root / "started-stdout.txt"
    err = fx.root / "started-stderr.txt"
    with out.open("wb") as sink, err.open("wb") as problems:
        process = subprocess.Popen(
            runner_command(fx, *flags),
            cwd=fx.root,
            env=runner_env(),
            stdin=subprocess.DEVNULL,
            stdout=sink,
            stderr=problems,
        )
        try:
            yield Started(process, out, err)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=20)
            for pid in processes_holding(str(fx.work.resolve())):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)


def wait_until_running(fx: Fixture, label: str, started: Started) -> None:
    """Wait, up to 30 s, until a process runs pytest for `label`: its command line names the JUnit file."""
    needle = str(fx.work.resolve() / "junit" / f"{label}.xml")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if processes_holding(needle):
            return
        assert started.process.poll() is None, started.stdout.read_text(
            encoding="utf-8", errors="replace"
        ) + started.stderr.read_text(encoding="utf-8", errors="replace")
        time.sleep(0.1)
    raise AssertionError(f"no pytest run for {label} showed in 30 s")


@POSIX_ONLY
@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP", "SIGINT"])
def test_a_stop_from_outside_ends_the_pytest_run_removes_the_lock_and_says_so(
    tmp_path: Path, name: str
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, SLEEPS)])
    saved = tmp_path / "saved.json"
    with started_runner(fx, "--timeout", "300", "--json", str(saved)) as started:
        wait_until_running(fx, "M1", started)
        started.process.send_signal(getattr(signal, name))
        code = started.process.wait(timeout=20)
        left = processes_holding(str(fx.work.resolve()))
    stderr = started.stderr.read_text(encoding="utf-8", errors="replace")
    assert code == 2, f"exit {code}:\n{stderr}"
    assert [line for line in stderr.splitlines() if line.startswith("error:")] == [
        "error: interrupted"
    ]
    assert "Traceback" not in stderr
    assert not (fx.work / ".lock").exists()
    assert left == []
    assert (fx.work / "copy" / "mod.py").read_text(encoding="utf-8") == MOD_SOURCE
    report = json.loads(saved.read_text(encoding="utf-8"))
    assert (report["exit"], report["error"]) == (2, "error: interrupted")


@POSIX_ONLY
def test_a_run_nobody_stops_is_still_going_until_the_test_ends_it(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, SLEEPS)])
    with started_runner(fx, "--timeout", "300") as started:
        wait_until_running(fx, "M1", started)
        time.sleep(1)
        assert started.process.poll() is None
        assert processes_holding(str(fx.work.resolve() / "junit" / "M1.xml"))
    assert started.process.poll() is not None
    assert processes_holding(str(fx.work.resolve())) == []


def test_a_test_id_that_selects_nothing_the_baseline_ran_is_refused_naming_it(
    tmp_path: Path,
) -> None:
    # The plant reaches only test_add_zero, the test named in plain form.
    reaches_zero = mutant("P", ADD_BODY, "return a + b if a else 7", kind="plant")
    dotted = "./test_mod.py::test_add"
    fx = build(
        tmp_path,
        [reaches_zero, mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=[dotted, TEST_ADD_ZERO],
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(DEFS_NAME), re.escape(dotted))
    assert_no_measured_line(report)


def test_a_plant_that_reaches_only_one_of_two_plainly_named_tests_stops_the_run(
    tmp_path: Path,
) -> None:
    reaches_zero = mutant("P", ADD_BODY, "return a + b if a else 7", kind="plant")
    fx = build(tmp_path, [reaches_zero, mutant("M1", ADD_BODY, "return a + b + 1")])
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "P", "plant") == f"not killed by {TEST_ADD}"


INHERITING_FILES = {
    "mod.py": MOD_SOURCE,
    "base_checks.py": (
        "from mod import add\n\n\nclass TestBase:\n"
        "    def test_zero(self):\n        assert add(0, 0) == 0\n"
    ),
    "test_mod.py": (
        "from base_checks import TestBase\n"
        "from mod import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n"
    ),
}


def test_a_plant_must_fail_every_baseline_test_not_only_those_the_ids_name(
    tmp_path: Path,
) -> None:
    # `test_mod.py` runs a test class it imports from another file, so that test's node id does
    # not start with the id the definitions name. The plant fails only `test_add`.
    reaches_add = mutant("P", ADD_BODY, "return a + b + a", kind="plant")
    fx = build(
        tmp_path,
        [reaches_add, mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=["test_mod.py"],
        files=INHERITING_FILES,
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    missed = verdict_of(report, "P", "plant")
    prefix = "not killed by "
    assert missed.startswith(prefix), missed
    assert [
        node for node in node_ids(missed[len(prefix) :]) if node.endswith("::test_zero")
    ] != []


def test_the_json_file_of_an_earlier_run_never_outlives_a_refused_one(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    saved = tmp_path / "saved.json"
    first = run_runner(fx, "--json", str(saved))
    assert first.returncode == 0, first.stdout + first.stderr
    earlier = json.loads(saved.read_text(encoding="utf-8"))
    assert earlier["exit"] == 0
    assert earlier["error"] is None
    assert earlier["lines"] == first.out_lines
    fx.defs.write_text("this is not toml\n", encoding="utf-8", newline="\n")
    second = run_runner(fx, "--json", str(saved))
    assert second.returncode == 2, second.stdout + second.stderr
    refused = json.loads(saved.read_text(encoding="utf-8"))
    assert refused["exit"] == 2
    assert refused["error"] == error_line(second)
    assert refused["lines"] == []


def test_a_test_entry_that_names_an_option_is_refused_and_the_project_is_untouched(
    tmp_path: Path,
) -> None:
    keep = tmp_path / "project" / "keepme"
    option = f"--basetemp={keep}"
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=[*BOTH_TESTS, TEST_ADD_IN_TMP, option],
        files={
            **DEFAULT_FILES,
            "test_mod.py": TEST_SOURCE + TMP_PATH_TEST,
            "keepme/data.txt": "keep\n",
        },
    )
    before = snapshot(fx.project)
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(DEFS_NAME), word("tests"), "basetemp")
    assert_nothing_ran(report, fx)
    assert snapshot(fx.project) == before
    assert (keep / "data.txt").read_text(encoding="utf-8") == "keep\n"


@pytest.mark.parametrize("field", ["tests", "new_tests", "expect_tests"])
def test_an_option_in_any_list_of_test_ids_is_refused_naming_the_field(
    tmp_path: Path, field: str
) -> None:
    tables = {
        "tests": mutant("M1", ADD_BODY, "return a + b + 1"),
        "new_tests": mutant("M1", ADD_BODY, "return a + b + 1"),
        "expect_tests": mutant("M1", ADD_BODY, "return a + b + 1", expect_tests=["-x"]),
    }
    fx = build(
        tmp_path,
        [plant(), tables[field]],
        tests=[TEST_ADD, "-x"] if field == "tests" else BOTH_TESTS,
        new_tests=["-x"] if field == "new_tests" else [],
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    line = error_line(report)
    assert_names(line, re.escape(DEFS_NAME), re.escape(f"field {field}:"), "-x")
    if field == "expect_tests":
        assert_names(line, word("M1"))
    assert_nothing_ran(report, fx)


@pytest.mark.parametrize("shape", ["absolute", "parent-folder"])
def test_a_test_id_outside_the_project_is_refused(tmp_path: Path, shape: str) -> None:
    entry = (
        f"{tmp_path / 'test_mod.py'}::test_add"
        if shape == "absolute"
        else "../test_mod.py::test_add"
    )
    fx = build(
        tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")], tests=[entry]
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(DEFS_NAME), re.escape("field tests:"))
    assert_nothing_ran(report, fx)


def test_a_definitions_file_with_only_the_plant_is_refused(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant()])
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(DEFS_NAME), word("mutant"))
    assert_nothing_ran(report, fx)


STATE_TEST = (
    "\n\ndef test_add_starts_clean():\n"
    "    marker = Path('state.json')\n"
    "    assert not marker.exists()\n"
    "    marker.write_text('{}', encoding='utf-8')\n"
    "    assert add(1, 2) == 3\n"
)
TEST_ADD_STARTS_CLEAN = "test_mod.py::test_add_starts_clean"


def test_every_run_starts_from_a_copy_without_what_an_earlier_run_left(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return b + a")],
        tests=[*BOTH_TESTS, TEST_ADD_STARTS_CLEAN],
        files={
            **DEFAULT_FILES,
            "test_mod.py": "from pathlib import Path\n" + TEST_SOURCE + STATE_TEST,
        },
    )
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    assert verdict_of(report, "M1") == "survived"
    lines = report.out_lines
    removed = [n for n, line in enumerate(lines) if line.startswith("removed:")]
    assert [lines[n] for n in removed] == ["removed: state.json"] * 3
    runs = {match["label"]: lines.index(match.string) for match in run_lines(report)}
    assert runs["baseline"] < removed[0] < runs["P"] < removed[1] < runs["M1"]
    assert runs["M1"] < removed[2] < runs["closing"]
    # The last run left its own file in the kept folder; the next session removes it before its baseline.
    assert (fx.work / "copy" / "state.json").is_file()
    second = run_runner(fx)
    assert second.returncode == 1, second.stdout + second.stderr
    again = second.out_lines
    removed_again = [n for n, line in enumerate(again) if line.startswith("removed:")]
    assert [again[n] for n in removed_again] == ["removed: state.json"] * 4
    baseline_line = next(
        m.string for m in run_lines(second) if m["label"] == "baseline"
    )
    assert removed_again[0] < again.index(baseline_line)


def test_a_mutant_file_that_is_not_utf8_ends_the_run_with_one_unexpected_error_line(
    tmp_path: Path,
) -> None:
    # `legacy.py` declares latin-1, so pytest imports it; the runner reads mutant files as UTF-8.
    fx = build(
        tmp_path,
        [
            plant(),
            mutant("M1", "ONE = 1", "ONE = 2", file="legacy.py"),
        ],
        files={
            **DEFAULT_FILES,
            "mod.py": f"from legacy import ONE\n\n\ndef add(a, b):\n    {ADD_BODY}\n",
        },
    )
    (fx.project / "legacy.py").write_bytes(
        b"# -*- coding: latin-1 -*-\n# caf\xe9\nONE = 1\n"
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert error_line(report).startswith("error: unexpected UnicodeDecodeError")
    assert verdict_of(report, "P", "plant").startswith("killed by")
    assert not [line for line in report.out_lines if line.startswith("mutant ")]


# ------------------------------------------------------------ shapes the second review found


def test_an_argument_refusal_takes_the_same_exit_path_and_rewrites_the_json_file(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    saved = tmp_path / "saved.json"
    first = run_runner(fx, "--json", str(saved))
    assert first.returncode == 0, first.stdout + first.stderr
    assert json.loads(saved.read_text(encoding="utf-8"))["exit"] == 0
    second = run_runner(fx, "--timeout", "abc", "--json", str(saved))
    assert second.returncode == 2, second.stdout + second.stderr
    line = error_line(second)
    assert_names(line, re.escape("--timeout"), "abc")
    refused = json.loads(saved.read_text(encoding="utf-8"))
    assert (refused["exit"], refused["error"]) == (2, line)


def test_help_prints_the_usage_and_exits_0(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    report = run_runner(fx, "--help", env={"COLUMNS": "80"})
    assert report.returncode == 0, report.stdout + report.stderr
    wide = [line for line in report.stdout.splitlines() if len(line) > 80]
    assert wide == [], wide
    assert report.stdout.startswith("usage:"), report.stdout
    assert "--defs" in report.stdout
    assert [line for line in report.all_lines if line.startswith("error:")] == []
    assert not fx.work.exists()


def test_an_unknown_flag_is_refused_with_one_error_line(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    report = run_runner(fx, "--frobnicate")
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape("--frobnicate"))
    assert_nothing_ran(report, fx)


def test_a_test_entry_that_names_an_argument_file_is_refused_and_the_project_is_untouched(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    keep = project / "keepme"
    arguments = project / "args.txt"
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=[*BOTH_TESTS, TEST_ADD_IN_TMP, f"@{arguments}"],
        files={
            **DEFAULT_FILES,
            "test_mod.py": TEST_SOURCE + TMP_PATH_TEST,
            "keepme/data.txt": "keep\n",
            "args.txt": f"--basetemp={keep}\n",
        },
    )
    before = snapshot(fx.project)
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(DEFS_NAME), re.escape("field tests:"))
    assert run_labels(report) == []
    assert_nothing_ran(report, fx)
    assert snapshot(fx.project) == before
    assert (keep / "data.txt").read_text(encoding="utf-8") == "keep\n"


GENERATED_TEST = (
    "\n\ndef test_add_with_the_generated_file():\n"
    "    assert Path('generated.txt').is_file()\n"
    "    assert add(1, 2) == 3\n"
)
TEST_ADD_GENERATED = "test_mod.py::test_add_with_the_generated_file"


@POSIX_ONLY
def test_a_reused_work_folder_keeps_what_the_interpreter_set_up_made(
    tmp_path: Path,
) -> None:
    # The stand-in uv makes `generated.txt` in the copy the first time it builds the environment,
    # as a build that writes a version file does, and not again once the environment exists.
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=[*BOTH_TESTS, TEST_ADD_GENERATED],
        files={
            **DEFAULT_FILES,
            "uv.lock": "version = 1\n",
            "test_mod.py": "from pathlib import Path\n" + TEST_SOURCE + GENERATED_TEST,
        },
    )
    stand_in = stand_in_uv(tmp_path, "inside")
    first = run_runner(fx, python=False, env=stand_in.env)
    assert first.returncode == 0, first.stdout + first.stderr
    second = run_runner(fx, python=False, env=stand_in.env)
    assert "removed: generated.txt" not in second.out_lines, second.stdout
    assert second.returncode == 0, second.stdout + second.stderr
    assert line_with(second, "baseline:") == "baseline: green (3 tests)"
    assert (fx.work / "copy" / "generated.txt").is_file()


@POSIX_ONLY
@pytest.mark.parametrize("pause", [0.0, 0.0003])
def test_signals_that_keep_coming_while_the_run_stops_still_end_it_cleanly(
    tmp_path: Path, pause: float
) -> None:
    # A signal every `pause` seconds, from the first until the runner has exited: some of them
    # land while the runner is stopping its pytest child.
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, SLEEPS)])
    with started_runner(fx, "--timeout", "300") as started:
        wait_until_running(fx, "M1", started)
        deadline = time.monotonic() + 5
        while started.process.poll() is None and time.monotonic() < deadline:
            started.process.send_signal(signal.SIGTERM)
            time.sleep(pause)
        code = started.process.wait(timeout=20)
        left = processes_holding(str(fx.work.resolve()))
    stderr = started.stderr.read_text(encoding="utf-8", errors="replace")
    assert code == 2, f"exit {code}:\n{stderr}"
    assert [line for line in stderr.splitlines() if line.startswith("error:")] == [
        "error: interrupted"
    ]
    assert left == []
    assert not (fx.work / ".lock").exists()
    assert (fx.work / "copy" / "mod.py").read_text(encoding="utf-8") == MOD_SOURCE


SKIPPED_TEST = (
    "\n\n@pytest.mark.skip(reason='not yet')\n"
    "def test_later():\n"
    "    assert add(2, 2) == 4\n"
)


def test_a_skipped_test_is_not_required_to_fail_under_the_plant(tmp_path: Path) -> None:
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=["test_mod.py"],
        files={
            **DEFAULT_FILES,
            "test_mod.py": "import pytest\n" + TEST_SOURCE + SKIPPED_TEST,
        },
    )
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert line_with(report, "baseline:") == "baseline: green (3 tests)"
    assert killers(verdict_of(report, "P", "plant")) == set(BOTH_TESTS)
    assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)


def test_a_plant_with_an_expected_message_is_refused_naming_the_plant(
    tmp_path: Path,
) -> None:
    fx = build(
        tmp_path,
        [
            plant(expect_message="boom"),
            mutant("M1", ADD_BODY, "return a + b + 1"),
        ],
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(
        error_line(report), re.escape(DEFS_NAME), word("P"), word("expect_message")
    )
    assert_nothing_ran(report, fx)


def test_a_json_path_that_is_the_definitions_file_is_refused_and_the_file_kept(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    before = fx.defs.read_bytes()
    report = run_runner(fx, "--json", str(fx.defs))
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), re.escape(DEFS_NAME))
    assert fx.defs.read_bytes() == before
    assert_nothing_ran(report, fx)


@POSIX_ONLY
def test_a_run_killed_hard_leaves_no_json_file_of_an_earlier_run(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    saved = tmp_path / "saved.json"
    first = run_runner(fx, "--json", str(saved))
    assert first.returncode == 0, first.stdout + first.stderr
    assert json.loads(saved.read_text(encoding="utf-8"))["exit"] == 0
    fx.defs.write_text(
        defs_text(BOTH_TESTS, [plant(), mutant("M1", ADD_BODY, SLEEPS)]),
        encoding="utf-8",
        newline="\n",
    )
    with started_runner(fx, "--timeout", "300", "--json", str(saved)) as started:
        wait_until_running(fx, "M1", started)
        started.process.send_signal(signal.SIGKILL)
        started.process.wait(timeout=20)
    assert not saved.exists()


def test_a_pytest_config_and_conftest_above_the_work_folder_are_not_used(
    tmp_path: Path,
) -> None:
    # pytest looks for its rootdir and `conftest.py` upwards from the copy: here the folder that
    # holds the work folder has both, and the conftest fails every test.
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8", newline="\n")
    (tmp_path / "conftest.py").write_text(
        "import pytest\n\n\n@pytest.fixture(autouse=True)\n"
        "def outside():\n    raise RuntimeError('the outside conftest ran')\n",
        encoding="utf-8",
        newline="\n",
    )
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert line_with(report, "baseline:") == "baseline: green (2 tests)"
    assert killers(verdict_of(report, "M1")) == set(BOTH_TESTS)


# ------------------------------------------------------------- shapes the third review found


def in_capitals(path: Path) -> Path:
    """The path with its last part in capitals; skips the test on a disk that tells the two apart."""
    capitals = path.with_name(path.name.upper())
    if not capitals.exists():
        pytest.skip("this disk tells two letter cases of one name apart")
    return capitals


@pytest.mark.parametrize("shape", ["json", "work", "definitions"])
def test_a_path_written_in_another_letter_case_is_refused_like_the_path_itself(
    tmp_path: Path, shape: str
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    project = in_capitals(fx.project)
    flags = {
        "json": ("--json", str(project / "out.json")),
        "work": ("--work", str(project / "w")),
        "definitions": ("--json", str(in_capitals(fx.defs))),
    }[shape]
    before = snapshot(fx.project)
    definitions = fx.defs.read_bytes()
    report = run_runner(fx, *flags, work=shape != "work")
    assert snapshot(fx.project) == before
    assert fx.defs.read_bytes() == definitions
    assert report.returncode == 2, report.stdout + report.stderr
    reason = (
        "is the definitions file"
        if shape == "definitions"
        else "lies inside the project"
    )
    assert_names(error_line(report), flags[0], reason)
    assert_nothing_ran(report, fx)


def test_a_path_lies_inside_a_folder_by_the_disks_identity_not_by_its_spelling(
    tmp_path: Path,
) -> None:
    # The runner's options resolve links first, so the function is asked directly.
    spec = importlib.util.spec_from_file_location("mutant_run_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        project = tmp_path / "project"
        project.mkdir()
        for kind, other_name in other_names(project, tmp_path / "names").items():
            assert module.inside(other_name / "new" / "out.json", project), kind
            assert module.inside(project / "new" / "out.json", other_name), kind
        assert module.inside(project / "new" / "out.json", project)
        assert not module.inside(tmp_path / "project-2" / "out.json", project)
        assert not module.inside(tmp_path, project)
    finally:
        del sys.modules[spec.name]


READY_TEST = "\n\ndef test_ready():\n    assert flag.READY\n    assert add(1, 2) == 3\n"
TEST_READY = "test_mod.py::test_ready"


@POSIX_ONLY
def test_the_baseline_runs_on_the_projects_own_files_not_on_what_the_set_up_rewrote(
    tmp_path: Path,
) -> None:
    # The set-up turns `READY` to True in the copy. A baseline on that file is green while every
    # later run has the project's own file, so a mutant that changes nothing would read "killed".
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return b + a")],
        tests=[*BOTH_TESTS, TEST_READY],
        files={
            **DEFAULT_FILES,
            "uv.lock": "version = 1\n",
            "flag.py": "READY = False\n",
            "test_mod.py": "import flag\n" + TEST_SOURCE + READY_TEST,
        },
    )
    stand_in = stand_in_uv(tmp_path, "inside")
    env = {**stand_in.env, "STAND_IN_REWRITES": "flag.py"}
    report = run_runner(fx, python=False, env=env)
    assert report.returncode == 2, report.stdout + report.stderr
    assert line_with(report, "baseline:") == f"baseline: red: {TEST_READY}"
    assert_no_measured_line(report)
    lines = report.out_lines
    baseline_run = next(line for line in lines if line.startswith("run baseline:"))
    assert lines.index("restored: flag.py") < lines.index(baseline_run)


FAST_MOD = f"FAST = False\n\n\n{MOD_SOURCE}"
TEST_FAST = "test_mod.py::test_fast_path"
FAST_IS_SKIPPED = (
    "\n\n@pytest.mark.skipif(not mod.FAST, reason='no fast path')\n"
    "def test_fast_path():\n"
    "    raise RuntimeError('the fast path has no set-up here')\n"
)
FAST_IS_ABSENT = (
    "\n\nif mod.FAST:\n\n"
    "    def test_fast_path():\n"
    "        raise RuntimeError('the fast path has no set-up here')\n"
)


@pytest.mark.parametrize(
    "fast_test",
    [
        pytest.param(FAST_IS_SKIPPED, id="skipped-in-the-baseline"),
        pytest.param(FAST_IS_ABSENT, id="absent-from-the-baseline"),
    ],
)
def test_a_failure_of_a_test_that_never_passed_in_the_baseline_is_not_a_kill(
    tmp_path: Path, fast_test: str
) -> None:
    # The mutant turns the test on, and the test fails for a reason of its own: no test that was
    # green saw the mutant.
    fx = build(
        tmp_path,
        [plant(), mutant("M1", "FAST = False", "FAST = True")],
        tests=["test_mod.py"],
        new_tests=["test_mod.py::test_add"],
        files={
            "mod.py": FAST_MOD,
            "test_mod.py": "import mod\nimport pytest\n" + TEST_SOURCE + fast_test,
        },
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert killers(verdict_of(report, "P", "plant")) == set(BOTH_TESTS)
    verdict = verdict_of(report, "M1")
    assert verdict.startswith("unusable: "), verdict
    assert verdict.endswith(f"not green in the baseline: {TEST_FAST}"), verdict
    summary = summary_of(report)
    assert (summary["killed"], summary["survived"], summary["unusable"]) == (
        "0",
        "0",
        "1",
    )


def test_an_expected_message_of_a_test_that_never_passed_in_the_baseline_is_not_a_reason(
    tmp_path: Path,
) -> None:
    both = "FAST = False\n\n\ndef add(a, b):\n    return a + b"
    fx = build(
        tmp_path,
        [
            plant(),
            mutant(
                "M1",
                both,
                both.replace("False", "True") + " + 1",
                expect_message="the fast path has no set-up here",
            ),
        ],
        tests=["test_mod.py"],
        files={
            "mod.py": FAST_MOD,
            "test_mod.py": "import mod\nimport pytest\n"
            + TEST_SOURCE
            + FAST_IS_SKIPPED,
        },
    )
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    verdict = verdict_of(report, "M1")
    prefix = "killed, not for its reason (failed: "
    assert verdict.startswith(prefix), verdict
    assert node_ids(verdict[len(prefix) :].removesuffix(")")) == set(BOTH_TESTS)


@pytest.mark.parametrize("flag", ["--project", "--defs"])
def test_an_option_with_no_value_never_leaves_the_json_file_of_an_earlier_run(
    tmp_path: Path, flag: str
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    saved = tmp_path / "saved.json"
    first = run_runner(fx, "--json", str(saved))
    assert first.returncode == 0, first.stdout + first.stderr
    assert json.loads(saved.read_text(encoding="utf-8"))["exit"] == 0
    second = run_runner(fx, flag, "--json", str(saved), cwd=fx.project)
    assert second.returncode == 2, second.stdout + second.stderr
    line = error_line(second)
    assert_names(line, re.escape(flag), "expected one argument")
    refused = json.loads(saved.read_text(encoding="utf-8"))
    assert (refused["exit"], refused["error"]) == (2, line)


def test_help_writes_no_json_file_and_leaves_none_of_an_earlier_run(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    saved = tmp_path / "saved.json"
    first = run_runner(fx, "--json", str(saved))
    assert first.returncode == 0, first.stdout + first.stderr
    assert json.loads(saved.read_text(encoding="utf-8"))["exit"] == 0
    report = run_runner(fx, "--help", "--json", str(saved))
    assert report.returncode == 0, report.stdout + report.stderr
    assert not saved.exists(), saved.read_text(encoding="utf-8")


@dataclass(frozen=True)
class Leftover:
    """What a named test finds in the copy, and how it then leaves it changed for the next run."""

    finds: str
    expected: str
    leaves: str
    named: str = ""
    """The path the runner names when it cannot put the copy back."""


LEFTOVERS = {
    "a-file-the-set-up-made": Leftover(
        "Path('generated.txt').read_text()",
        "'made by uv\\n'",
        "Path('generated.txt').write_text('changed')",
        named="generated.txt",
    ),
    "a-new-ignored-file": Leftover(
        "Path('cache.txt').exists()", "False", "Path('cache.txt').write_text('x')"
    ),
    "a-new-file-in-the-environment": Leftover(
        "Path('.venv/new/cache.txt').exists()",
        "False",
        "Path('.venv/new').mkdir(); Path('.venv/new/cache.txt').write_text('x')",
    ),
    "a-files-mode": Leftover(
        "os.access('data.txt', os.X_OK)",
        "False",
        "Path('data.txt').chmod(0o755)",
        named="data.txt",
    ),
    "a-file-replaced-by-a-link": Leftover(
        "Path('data.txt').is_symlink()",
        "False",
        "Path('data.txt').unlink(); Path('data.txt').symlink_to('same.txt')",
    ),
    "a-folder-replaced-by-a-link": Leftover(
        "Path('data').is_symlink()",
        "False",
        "Path('data').rename('moved'); Path('data').symlink_to('moved')",
    ),
    "the-mode-of-the-copys-own-folder": Leftover(
        "Path('.').stat().st_mode & 0o777 == 0o700",
        "False",
        "Path('.').chmod(0o700)",
        named=".",
    ),
    "the-mutated-file-replaced-by-a-link-out-of-the-copy": Leftover(
        "Path('mod.py').is_symlink()",
        "False",
        "Path('mod.py').unlink(); Path('mod.py').symlink_to('../../outside.txt')",
    ),
}


@POSIX_ONLY
@pytest.mark.parametrize("name", LEFTOVERS)
def test_no_run_starts_from_what_an_earlier_run_left_whatever_made_the_file(
    tmp_path: Path, name: str
) -> None:
    # M1 and M2 change nothing, so a "killed" is the named test failing on its own leftover; two,
    # because a leftover that is half put back spoils only every second run.
    left = LEFTOVERS[name]
    leaving = (
        "\n\ndef test_leaves():\n"
        f"    found = {left.finds}\n"
        f"    {left.leaves}\n"
        f"    assert found == {left.expected}\n"
        "    assert add(1, 2) == 3\n"
    )
    fx = build(
        tmp_path,
        [
            plant(),
            mutant("M1", ADD_BODY, "return b + a"),
            mutant("M2", ADD_BODY, "return a + b + 0"),
        ],
        tests=["test_mod.py"],
        files={
            **DEFAULT_FILES,
            "uv.lock": "version = 1\n",
            ".gitignore": "cache.txt\n.venv/\n",
            "data.txt": "same\n",
            "same.txt": "same\n",
            "data/held.txt": "held\n",
            "test_mod.py": "import os\nfrom pathlib import Path\n"
            + TEST_SOURCE
            + leaving,
        },
    )
    subprocess.run(["git", "init", "-q", str(fx.project)], check=True)
    before = snapshot(fx.project)
    outside = tmp_path / "outside.txt"
    outside.write_text("outside\n", encoding="utf-8")
    stand_in = stand_in_uv(tmp_path, "inside")
    report = run_runner(fx, python=False, env=stand_in.env)
    assert line_with(report, "baseline:") == "baseline: green (3 tests)"
    assert snapshot(fx.project) == before
    assert outside.read_text(encoding="utf-8") == "outside\n"
    if not left.named:
        verdicts = [verdict_of(report, label) for label in ("M1", "M2")]
        assert verdicts == ["survived", "survived"], report.stdout
        assert report.returncode == 1, report.stdout + report.stderr
    else:
        changed = f"unusable: the copy changed: {left.named}"
        assert verdict_of(report, "P", "plant") == changed
        assert report.returncode == 2, report.stdout + report.stderr
        assert not [line for line in report.out_lines if line.startswith("mutant ")]


# -------------------------------------------------------- shapes the last two readers found


@pytest.mark.parametrize(
    "place",
    [
        pytest.param("{root}/seen.txt", id="elsewhere-on-the-disk"),
        pytest.param("../seen.txt", id="in-the-work-folder"),
        pytest.param("../bt/seen.txt", id="beside-the-runs-temporary-folders"),
    ],
)
def test_no_kill_stands_when_the_unchanged_tests_are_not_green_again(
    tmp_path: Path, place: str
) -> None:
    # The test is green once: it leaves a file out of the copy and fails on it ever after, so M1,
    # which changes nothing, looks killed.
    once = (
        f"\n\ndef test_once():\n    seen = Path({place.format(root=tmp_path)!r})\n"
        "    assert not seen.exists()\n    seen.write_text('x')\n    assert add(1, 2) == 3\n"
    )
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return b + a")],
        tests=["test_mod.py"],
        files={
            **DEFAULT_FILES,
            "test_mod.py": "from pathlib import Path\n" + TEST_SOURCE + once,
        },
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert (
        line_with(report, "closing:")
        == "closing: not green again, so no kill above stands: killed by test_mod.py::test_once"
    )
    summary = summary_of(report)
    assert (summary["killed"], summary["unusable"]) == ("0", "1")


ESCAPES = {
    "a-hard-link-to-the-mutated-file": (
        "if not Path('../../outside/hard.py').exists():\n"
        "        os.link('src/mod.py', '../../outside/hard.py')"
    ),
    "a-link-to-a-file-of-the-same-bytes": (
        "Path('src/mod.py').unlink()\n"
        "    Path('src/mod.py').symlink_to('../../../outside/same.py')"
    ),
    "a-folder-replaced-by-a-link": (
        "shutil.rmtree('src')\n    Path('src').symlink_to('../../outside')"
    ),
    "the-copy-itself-replaced-by-a-link": (
        "Path('../copy').rename('../old')\n    Path('../copy').symlink_to('../outside')"
    ),
}


@POSIX_ONLY
@pytest.mark.parametrize("name", ESCAPES)
def test_nothing_outside_the_copy_is_written_or_deleted_through_a_link_a_test_left(
    tmp_path: Path, name: str
) -> None:
    leaving = f"\n\ndef test_links():\n    assert add(1, 2) == 3\n    {ESCAPES[name]}\n"
    fx = build(
        tmp_path,
        [
            plant(file="src/mod.py", expect_tests=[TEST_ADD]),
            mutant("M1", ADD_BODY, "return b + a", file="src/mod.py"),
        ],
        tests=["test_mod.py"],
        files={
            "src/mod.py": MOD_SOURCE,
            "src/keep.py": "KEEP = 1\n",
            "test_mod.py": "import os\nimport shutil\nfrom pathlib import Path\n"
            + TEST_SOURCE
            + leaving,
        },
        import_roots=["src"],
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    for file, held in {
        "mod.py": "mine\n",
        "keep.py": "mine\n",
        "other.txt": "mine\n",
    }.items():
        (outside / file).write_text(held, encoding="utf-8")
    (outside / "same.py").write_text(MOD_SOURCE, encoding="utf-8")
    expected = snapshot(outside)
    if name == "a-hard-link-to-the-mutated-file":
        expected["hard.py"] = digest(fx.project / "src" / "mod.py")
    # Twice, because a second session starts from what the first one's last run left.
    for report in (run_runner(fx), run_runner(fx)):
        assert snapshot(outside) == expected, report.stdout + report.stderr
        assert report.returncode in (1, 2), report.stdout + report.stderr


@POSIX_ONLY
def test_what_a_run_started_does_not_outlive_it(tmp_path: Path) -> None:
    marker = str(tmp_path / "left-running")
    leaves = (
        "\n\ndef test_starts():\n    assert add(1, 2) == 3\n"
        "    code = 'import time; time.sleep(60)'\n"
        f"    subprocess.Popen([sys.executable, '-c', code, {marker!r}])\n"
    )
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=["test_mod.py"],
        files={
            **DEFAULT_FILES,
            "test_mod.py": "import subprocess\nimport sys\n" + TEST_SOURCE + leaves,
        },
    )
    report = run_runner(fx)
    running = processes_holding(marker)
    for pid in running:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
    assert running == []
    assert report.returncode == 0, report.stdout + report.stderr


@pytest.mark.parametrize(
    "broken",
    [
        pytest.param("def print(:", id="does-not-parse"),
        pytest.param("print(1", id="an-open-bracket"),
        # Each of these parses, and only the compiler refuses it.
        pytest.param("return print(2)", id="return-outside-a-function"),
        pytest.param("yield print(2)", id="yield-outside-a-function"),
        pytest.param("await print(2)", id="await-outside-a-function"),
        pytest.param("break", id="break-outside-a-loop"),
        pytest.param("continue", id="continue-outside-a-loop"),
        pytest.param("nonlocal sys", id="nonlocal-at-module-level"),
        pytest.param("def twice(a, a):\n    pass", id="a-duplicate-argument"),
        pytest.param("def late():\n    sys = 1\n    global sys", id="global-after-use"),
    ],
)
def test_a_mutant_that_is_no_longer_python_is_unusable_not_killed(
    tmp_path: Path, broken: str
) -> None:
    # The test starts the script as a program, so pytest never sees the broken file itself.
    script = "import sys\n\nprint(int(sys.argv[1]) + 1)\n"
    starts = (
        "import subprocess\nimport sys\n\n\ndef test_script():\n"
        "    done = subprocess.run([sys.executable, 'script.py', '1'], capture_output=True, text=True)\n"
        "    assert done.stdout == '2\\n'\n"
    )
    old = "print(int(sys.argv[1]) + 1)"
    fx = build(
        tmp_path,
        [
            mutant("P", old, "print(9)", file="script.py", kind="plant"),
            mutant("M1", old, broken, file="script.py"),
            mutant("M2", old, "print(int(sys.argv[1]) + 2)", file="script.py"),
        ],
        tests=["test_script.py"],
        files={"script.py": script, "test_script.py": starts},
    )
    report = run_runner(fx)
    assert (
        verdict_of(report, "M1")
        == "unusable: the mutated file is no longer valid Python"
    )
    assert killers(verdict_of(report, "M2")) == {"test_script.py::test_script"}
    assert report.returncode == 2, report.stdout + report.stderr


@pytest.mark.parametrize(
    "held", ["my notes\n", '{"project": "x", "files": {}}\n', "[]\n", None]
)
def test_the_json_option_replaces_nothing_but_an_earlier_report(
    tmp_path: Path, held: str | None
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    target = tmp_path / "notes"
    if held is None:
        target.mkdir()
    else:
        target.write_text(held, encoding="utf-8", newline="\n")
    report = run_runner(fx, "--json", str(target))
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), "--json", "not an earlier report")
    assert_nothing_ran(report, fx)
    if held is None:
        assert target.is_dir()
    else:
        assert target.read_text(encoding="utf-8") == held


def test_the_json_option_fills_an_empty_file(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    target = tmp_path / "made-by-mktemp"
    target.touch()
    report = run_runner(fx, "--json", str(target))
    assert report.returncode == 0, report.stdout + report.stderr
    assert json.loads(target.read_text(encoding="utf-8"))["lines"] == report.out_lines


@pytest.mark.parametrize("flags", [("--json", ""), ("--timeout", "nan")])
def test_an_option_whose_value_means_nothing_is_refused(
    tmp_path: Path, flags: tuple[str, str]
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    report = run_runner(fx, *flags)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), flags[0])
    assert_nothing_ran(report, fx)


def test_the_output_names_the_logs_folder_and_says_when_it_goes(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    logs = fx.work.resolve() / "logs"
    assert line_with(run_runner(fx), "logs:") == f"logs: {logs}"
    assert (logs / "M1.txt").is_file()
    removed = line_with(run_runner(fx, work=False), "logs:")
    assert re.search(r"[/\\]logs \(removed at the end\)$", removed), removed


def test_the_report_names_the_commit_and_the_changed_files_that_it_judged(
    tmp_path: Path,
) -> None:
    """Without them nobody can tell later which code a saved "9 killed" is about. Each run here ends at
    its baseline, which collects no test."""
    fx = build(tmp_path, [plant(), mutant("M1", "a", "b")], tests=["test_mod.py::gone"])

    def judged(env: Mapping[str, str] | None = None) -> str:
        return line_with(run_runner(fx, work=False, env=env), "judged: ")

    def git(*args: str) -> str:
        who = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid")
        command = ["git", *who, "-c", "commit.gpgsign=false", *args]
        return subprocess.run(
            command, cwd=fx.project, check=True, capture_output=True, text=True
        ).stdout.strip()

    no_commit = "the project is no git repository with a commit"
    assert judged() == f"judged: no commit known ({no_commit})"
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "work")
    commit = f"judged: commit {git('rev-parse', '--short=12', 'HEAD')}"
    assert judged() == commit
    (fx.project / "mod.py").write_text(MOD_SOURCE + "\n", encoding="utf-8")
    (fx.project / "a new file.txt").write_text("x\n", encoding="utf-8")
    both = "2 file(s) that differ from it: mod.py, a new file.txt"
    assert judged() == f"{commit} and {both}"
    for number in range(10, 20):
        (fx.project / f"n{number}.txt").write_text("x\n", encoding="utf-8")
    line = judged()
    assert line.startswith(
        f"{commit} and 12 file(s) that differ from it: mod.py, a new"
    )
    assert line.endswith(", n17.txt, and 2 more")
    (tmp_path / "empty").mkdir()
    nowhere = judged({"PATH": str(tmp_path / "empty")})
    assert nowhere == "judged: no commit known (git gave no answer)"


def test_the_runs_to_come_are_announced_with_the_time_they_take(tmp_path: Path) -> None:
    """A job of 86 mutants took 34 minutes, and nothing said so before its end."""
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    report = run_runner(fx)
    lines = report.out_lines
    at = lines.index("baseline: green (2 tests)") + 1
    said = re.fullmatch(r"to come: (\d+) runs, about (\d+) s in all", lines[at])
    assert said is not None, report.stdout
    assert int(said[1]) == sum(line.startswith("run ") for line in lines[at:]) == 3
    assert abs(int(said[2]) - 3 * float(run_lines(report)[0]["secs"])) <= 1
    spec = importlib.util.spec_from_file_location("mutant_run_for_its_times", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(sys.modules, spec.name, module)
        spec.loader.exec_module(module)
    assert [module.about(n) for n in (0.4, 89, 2040)] == ["0 s", "89 s", "34 min"]


def test_a_py_file_that_was_never_valid_python_is_judged_by_its_tests(
    tmp_path: Path,
) -> None:
    reads = (
        "from pathlib import Path\n\n\ndef test_template():\n"
        "    assert 'def {name}(' in Path('template.py').read_text()\n"
    )
    old = "def {name}("
    fx = build(
        tmp_path,
        [
            mutant("P", old, "gone", file="template.py", kind="plant"),
            mutant("M1", old, "def {other}(", file="template.py"),
        ],
        tests=["test_template.py"],
        files={"template.py": f"{old}):\n    pass\n", "test_template.py": reads},
    )
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert killers(verdict_of(report, "M1")) == {"test_template.py::test_template"}


@POSIX_ONLY
def test_a_work_folder_turned_into_a_link_leads_to_no_delete_outside(
    tmp_path: Path,
) -> None:
    # The test moves the runner's own work folder away and leaves a link to a folder shaped like
    # one, so the copy's path leads there while the runner still names it the same way.
    shaped = tmp_path / "shaped"
    canaries = {
        "copy/precious.txt": "mine\n",
        "copy/deep/precious.txt": "mine\n",
        ".lock": "another run's\n",
    }
    for name, held in {**canaries, "logs/baseline.txt": "1 passed\n"}.items():
        (shaped / name).parent.mkdir(parents=True, exist_ok=True)
        (shaped / name).write_text(held, encoding="utf-8")
    swaps = (
        "\n\ndef test_swaps():\n    assert add(1, 2) == 3\n"
        "    work = Path.cwd().parent\n"
        "    if not work.is_symlink():\n"
        "        work.rename(work.with_name(work.name + '-moved'))\n"
        f"        work.symlink_to({str(shaped)!r})\n"
    )
    fx = build(
        tmp_path,
        [plant(expect_tests=[TEST_ADD]), mutant("M1", ADD_BODY, "return b + a")],
        tests=["test_mod.py"],
        files={
            **DEFAULT_FILES,
            "test_mod.py": "from pathlib import Path\n" + TEST_SOURCE + swaps,
        },
    )
    report = run_runner(fx)
    for name, held in canaries.items():
        assert (shaped / name).read_text(encoding="utf-8") == held, report.stdout
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), "became a link")


# ------------------------------------------------------- shapes the last fix rounds' reader found

# The module is imported inside the test's body: imported at the top of the test file, a compile
# error is a collection error, which is unusable already.
IMPORTS_IN_ITS_BODY = (
    "def test_add():\n    from mod import add\n\n    assert add(1, 2) == 3\n"
)
NEW_WARNING = "unusable: the mutated file gives a new warning"


def test_a_mutant_that_compiles_only_with_a_new_warning_is_unusable_not_killed(
    tmp_path: Path,
) -> None:
    # The project makes every warning an error, so `x is 1`, which compiles with a warning, fails
    # the test that imports it while the behaviour is the same.
    fx = build(
        tmp_path,
        [
            mutant("P", "x == 1", "x == 0", kind="plant"),
            mutant("M1", "x == 1", "x is 1"),
        ],
        tests=["test_mod.py"],
        files={
            "pytest.ini": "[pytest]\nfilterwarnings = error\n",
            "mod.py": "def one(x):\n    return x == 1\n",
            "test_mod.py": "def test_one():\n    from mod import one\n\n"
            "    assert one(1)\n    assert not one(2)\n",
        },
    )
    report = run_runner(fx)
    assert verdict_of(report, "M1").startswith(NEW_WARNING), report.stdout
    assert report.returncode == 2, report.stdout + report.stderr


def test_a_file_that_warns_as_it_is_keeps_its_mutants_and_its_new_warnings_are_caught(
    tmp_path: Path,
) -> None:
    # The file gives a warning the project's filters let pass: a mutant that gives no other is
    # measured, and one that gives another, which the filters make an error, is unusable.
    fx = build(
        tmp_path,
        [
            plant(),
            mutant("M1", ADD_BODY, "return a + b + 1"),
            mutant("M2", ADD_BODY, f"assert (a, 'never')\n    {ADD_BODY}"),
        ],
        tests=["test_mod.py"],
        files={
            "pytest.ini": "[pytest]\nfilterwarnings =\n    error\n"
            '    ignore:"is" with:SyntaxWarning\n',
            "mod.py": f"{MOD_SOURCE}\n\ndef one(x):\n    return x is 1\n",
            "test_mod.py": IMPORTS_IN_ITS_BODY,
        },
    )
    report = run_runner(fx)
    assert killers(verdict_of(report, "M1")) == {TEST_ADD}, report.stdout
    assert verdict_of(report, "M2").startswith(NEW_WARNING), report.stdout
    assert report.returncode == 2, report.stdout + report.stderr


@POSIX_ONLY
@pytest.mark.parametrize("folder", ["junit", "logs", "bt"])
def test_a_folder_of_the_work_folder_turned_into_a_link_leads_to_no_delete_outside(
    tmp_path: Path, folder: str
) -> None:
    # The baseline's test leaves a link in place of one of the runner's own folders; the runs
    # after it would delete or truncate there a file named for their label (the test asks for
    # `tmp_path`, so pytest empties its `--basetemp` folder under `bt`).
    outside = tmp_path / "outside"
    canaries = {
        f"{label}{end}": "mine\n"
        for label in ("P", "M1", "closing")
        for end in (".xml", ".txt", ".compile.txt", "/keep.txt")
    }
    # The baseline's log is read back through the link, so the runner goes on to the plant.
    canaries["baseline.txt"] = "mine\n"
    for name, held in canaries.items():
        (outside / name).parent.mkdir(parents=True, exist_ok=True)
        (outside / name).write_text(held, encoding="utf-8")
    swaps = (
        "\n\ndef test_swaps(tmp_path):\n    assert add(1, 2) == 3\n"
        f"    folder = Path.cwd().parent / {folder!r}\n"
        "    if not folder.is_symlink():\n"
        "        folder.rename(folder.with_name(folder.name + '-moved'))\n"
        f"        folder.symlink_to({str(outside)!r})\n"
    )
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return b + a")],
        tests=["test_mod.py"],
        files={
            **DEFAULT_FILES,
            "test_mod.py": "from pathlib import Path\n" + TEST_SOURCE + swaps,
        },
    )
    report = run_runner(fx)
    for name, held in canaries.items():
        path = outside / name
        assert path.is_file(), f"{name} is gone:\n{report.stdout}"
        assert path.read_text(encoding="utf-8") == held, report.stdout
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), word(folder), "became a link")


# Every file a run writes in the work folder by its name, less the copy's own files: a second
# session of the same work folder writes the first two again.
RUN_FILES = (
    *("logs/provenance.txt", "logs/baseline.txt"),
    *(f"logs/{label}.txt" for label in ("P", "M1", "closing")),
    *("logs/P.compile.txt", "logs/M1.compile.txt"),
    *(f"junit/{label}.xml" for label in ("baseline", "P", "M1", "closing")),
)


@POSIX_ONLY
@pytest.mark.parametrize("link", ["symlink_to", "hardlink_to"])
def test_a_link_at_the_name_of_a_file_a_run_writes_leads_to_no_write_outside(
    tmp_path: Path, link: str
) -> None:
    # In each run a test puts a link at the name of every file the other runs write, and at the name
    # of the `--json` file; pytest itself writes the running one's report, so that name is left alone.
    outside = tmp_path / "outside"
    outside.mkdir()
    saved = tmp_path / "saved.json"
    # Joined to a folder, an absolute path stands alone.
    names = (*RUN_FILES, str(saved))
    for name in names:
        (outside / Path(name).name).write_text("mine\n", encoding="utf-8")
    expected = snapshot(outside)
    links = (
        "\n\ndef test_links(request):\n    assert add(1, 2) == 3\n"
        "    running = Path(request.config.option.xmlpath).stem\n"
        f"    for name in {names!r}:\n"
        "        path = Path.cwd().parent / name\n"
        "        if path.name.split('.')[0] != running:\n"
        "            path.unlink(missing_ok=True)\n"
        f"            path.{link}(Path({str(outside)!r}) / path.name)\n"
    )
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=["test_mod.py"],
        files={
            **DEFAULT_FILES,
            "test_mod.py": "from pathlib import Path\n" + TEST_SOURCE + links,
        },
        probe_module="mod",
    )
    for _ in range(2):
        report = run_runner(fx, "--json", str(saved))
        assert snapshot(outside) == expected, report.stdout + report.stderr
        assert report.returncode == 0, report.stdout + report.stderr
        assert run_labels(report) == ["baseline", "P", "M1", "closing"]
        assert not saved.is_symlink()
        assert json.loads(saved.read_text(encoding="utf-8"))["exit"] == 0


@dataclass(frozen=True)
class InATestFile:
    """A project whose mutant M1 is planted in a test file, and how the runner can know it is one."""

    file: str
    tests: str
    files: Mapping[str, str]
    new_tests: tuple[str, ...] = ()


THREE_FROM_A_FIXTURE = TEST_SOURCE.replace("== 3", "== three").replace(
    "def test_add()", "def test_add(three)"
)
TEST_FILES = {
    "named-by-tests": InATestFile("checks.py", "checks.py", {"checks.py": TEST_SOURCE}),
    "named-by-new-tests": InATestFile(
        "tests/check_mod.py",
        "tests",
        {
            "pytest.ini": "[pytest]\npython_files = check_*.py\n",
            "tests/check_mod.py": TEST_SOURCE,
        },
        ("tests/check_mod.py::test_add",),
    ),
    "test_-prefix": InATestFile(
        "tests/test_mod.py", "tests", {"tests/test_mod.py": TEST_SOURCE}
    ),
    "_test-suffix": InATestFile(
        "checks/mod_test.py", "checks", {"checks/mod_test.py": TEST_SOURCE}
    ),
    "conftest": InATestFile(
        "conftest.py",
        "test_mod.py",
        {
            "test_mod.py": THREE_FROM_A_FIXTURE,
            "conftest.py": "import pytest\n\n\n@pytest.fixture\ndef three():\n    return 3\n",
        },
    ),
}


@pytest.mark.parametrize("shape", TEST_FILES)
def test_a_mutant_in_a_test_file_is_refused_before_any_run(
    tmp_path: Path, shape: str
) -> None:
    # A changed test fails, which would read as a kill of the code it tests.
    case = TEST_FILES[shape]
    old, new = ("return 3", "return 4") if shape == "conftest" else ("== 3", "== 4")
    more: dict[str, TomlValue] = {"new_tests": case.new_tests} if case.new_tests else {}
    fx = build(
        tmp_path,
        [plant(), mutant("M1", old, new, file=case.file)],
        tests=[case.tests],
        files={"mod.py": MOD_SOURCE, **case.files},
        **more,
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), word("M1"), word("file"), "test file")
    assert_nothing_ran(report, fx)


PARSED_FILES = {
    "json": ("data.json", '{"n": 3}\n', "json.loads", '{"n": 3,}'),
    "toml": ("data.toml", "n = 3\n", "tomllib.loads", "n = = 3"),
}


@pytest.mark.parametrize("kind", PARSED_FILES)
def test_a_data_file_that_no_longer_parses_is_unusable_not_killed(
    tmp_path: Path, kind: str
) -> None:
    name, held, parse, broken = PARSED_FILES[kind]
    reads = (
        f"import {parse.partition('.')[0]}\nfrom pathlib import Path\n\n\n"
        f"def test_n():\n    assert {parse}(Path({name!r}).read_text())['n'] == 3\n"
    )
    old = held.strip()
    fx = build(
        tmp_path,
        [
            mutant("P", old, old.replace("3", "5"), file=name, kind="plant"),
            mutant("M1", old, broken, file=name),
            mutant("M2", old, old.replace("3", "4"), file=name),
        ],
        tests=["test_data.py"],
        files={name: held, "test_data.py": reads},
    )
    report = run_runner(fx)
    assert verdict_of(report, "M1") == (
        f"unusable: the mutated file is no longer valid {kind.upper()}"
    ), report.stdout
    assert killers(verdict_of(report, "M2")) == {"test_data.py::test_n"}
    assert report.returncode == 2, report.stdout + report.stderr


def test_a_check_that_fails_before_a_mutants_run_still_puts_the_mutated_file_back(
    tmp_path: Path,
) -> None:
    # The baseline's test leaves a folder where M1's compile log goes, so the compile check stops
    # with an error after M1 is written: the copy must not keep the mutant.
    blocks = (
        "\n\ndef test_blocks():\n    assert add(1, 2) == 3\n"
        "    (Path.cwd().parent / 'logs' / 'M1.compile.txt').mkdir(exist_ok=True)\n"
    )
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        tests=["test_mod.py"],
        files={
            **DEFAULT_FILES,
            "test_mod.py": "from pathlib import Path\n" + TEST_SOURCE + blocks,
        },
    )
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert error_line(report).startswith("error: unexpected "), report.stderr
    assert "M1" not in run_labels(report)
    copied = fx.work / "copy" / "mod.py"
    assert copied.read_text(encoding="utf-8") == MOD_SOURCE


# Letters of another alphabet, which stay as they are, and behind them what a terminal acts on. Every system takes
# `\x9b`, which opens a sequence as an escape does, in a file's name, and Windows takes none of the others there: those
# stand in a test id, in an argument and in code.
LETTERS = "\u0436\u0443\u043a\u0438"
ODD = f"{LETTERS}\x9b2J"
ODD_SHOWN = rf"{LETTERS}\x9b2J"
ODD_LINE = f"{LETTERS}\x1b[2J\nerror: none"
ODD_LINE_SHOWN = rf"{LETTERS}\x1b[2J\nerror: none"
# Whatever the console's character set, the output can hold each of them.
UTF_8 = {"PYTHONUTF8": "1"}


def raw_controls(text: str) -> list[str]:
    """The control characters of an output, less its line ends."""
    return [
        char for char in text if char != "\n" and unicodedata.category(char) == "Cc"
    ]


def test_what_a_terminal_acts_on_is_written_out_and_the_json_file_keeps_it(
    tmp_path: Path,
) -> None:
    # In the name of the test file, in the folder that `--keep` leaves, and in what the interpreter says of the code of
    # M2: it quotes the escape that stands behind a backslash there.
    test_file, shown = f"test_{ODD}.py", f"test_{ODD_SHOWN}.py"
    fx = build(
        tmp_path,
        [
            plant(),
            mutant("M1", ADD_BODY, "return a + b + 1"),
            mutant("M2", ADD_BODY, f'{ADD_BODY} + len("\\\x1b") - 2'),
        ],
        tests=[test_file],
        files={"mod.py": MOD_SOURCE, test_file: TEST_SOURCE},
    )
    folder = tmp_path / f"temp{ODD}"
    folder.mkdir()
    saved = tmp_path / "saved.json"
    report = run_runner(
        fx,
        *("--keep", "--json", str(saved)),
        work=False,
        env={**UTF_8, "TMPDIR": str(folder)},
    )
    assert report.returncode == 2, report.stdout + report.stderr
    assert raw_controls(report.stdout + report.stderr) == []
    both = f"{shown}::test_add, {shown}::test_add_zero"
    assert verdict_of(report, "M1") == f"killed by {both}"
    assert r"\x1b" in verdict_of(report, "M2"), report.stdout
    assert f"temp{ODD_SHOWN}" in line_with(report, "work folder kept: ")

    written = saved.read_bytes()
    assert raw_controls(written.decode("ascii")) == [], "JSON writes them out itself"
    lines = json.loads(written)["lines"]
    assert f"mutant M1: killed by {both.replace(ODD_SHOWN, ODD)}" in lines
    assert [line.partition(":")[0] for line in lines if "\x1b" in line] == ["mutant M2"]


@pytest.mark.parametrize(
    ("flags", "new_tests"),
    [
        (("--project", ODD_LINE), ()),
        ((f"--{ODD_LINE}",), ()),
        ((), (TEST_ADD + ODD_LINE,)),
    ],
    ids=["a path", "an option", "a test id"],
)
def test_a_refusal_stays_one_line_whatever_it_names(
    tmp_path: Path, flags: tuple[str, ...], new_tests: tuple[str, ...]
) -> None:
    fx = build(
        tmp_path,
        [plant(), mutant("M1", ADD_BODY, "return a + b + 1")],
        new_tests=new_tests,
    )
    saved = tmp_path / "saved.json"
    report = run_runner(fx, *flags, "--json", str(saved), env=UTF_8)
    assert report.returncode == 2, report.stdout + report.stderr
    assert ODD_LINE_SHOWN in error_line(report)
    assert raw_controls(report.stdout + report.stderr) == []
    assert ODD_LINE in json.loads(saved.read_text(encoding="utf-8"))["error"]


def test_a_json_file_that_cannot_be_written_is_named_with_its_control_characters_written_out(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), mutant("M1", ADD_BODY, "return a + b + 1")])
    saved = tmp_path / f"not-there{ODD}" / "saved.json"
    report = run_runner(fx, "--timeout", "0", "--json", str(saved), env=UTF_8)
    assert report.returncode == 2, report.stdout + report.stderr
    assert raw_controls(report.stderr) == []
    last = report.stderr.splitlines()[-1]
    assert f"not-there{ODD_SHOWN}" in last and "cannot be written" in last
