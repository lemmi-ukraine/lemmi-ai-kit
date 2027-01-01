"""`gate_run.py`: which files a check ran on and how it ended, noted before the check and behind it.

Each case runs the script as a session calls it, in a repository made for the case, and then reads the
record. Every repository
here holds a `.ai/` of its own, or stands in a made-up team project: the kit's project is looked for
upwards, and a folder above the tests' own must never get a record.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from test_kit_project import linked_worktree, team_layout
from test_settings import git, write

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/core/skills/post-task-review/scripts"
SLUG = "mean-of-rows"
CHECKS = f".ai/tmp/checks/{SLUG}"
CHECK = "python -m pytest tests/test_a.py"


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


@pytest.fixture(scope="module")
def gate_run() -> Iterator[ModuleType]:
    """The script as a module, for its functions that take a text or a file and ask no git."""
    name = "gate_run_for_its_tests"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "path", [str(SCRIPTS), *sys.path])  # its neighbours
        spec = importlib.util.spec_from_file_location(name, SCRIPTS / "gate_run.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        patch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        yield module


def commit_all(root: Path) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "work")


def project(tmp_path: Path, crlf: str = "false") -> Path:
    root = tmp_path / "work"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "core.autocrlf", crlf)
    write(root / ".gitignore", ".ai/tmp/\n")
    write(root / ".ai" / "README.md", "kit files\n")
    write(root / "src" / "a.py", "a = 1\n")
    write(root / "src" / "b.py", "b = 1\n")
    commit_all(root)
    return root


def gate(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "gate_run.py"), *args],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


def start(
    folder: Path, output: Path, *check: str, slug: str = SLUG
) -> subprocess.CompletedProcess[str]:
    words = ["start", "--slug", slug, "--output", str(output)]
    return gate(folder, *words, "--check", *(check or (CHECK,)))


def started(folder: Path, output: Path, *check: str) -> str:
    done = start(folder, output, *check)
    assert (done.returncode, done.stderr) == (0, ""), done
    return done.stdout


def end(
    folder: Path, output: Path, code: int = 0, slug: str = SLUG
) -> subprocess.CompletedProcess[str]:
    words = ["end", "--slug", slug, "--output", str(output), "--exit", str(code)]
    return gate(folder, *words)


def records(root: Path) -> list[dict[str, Any]]:
    """The records that lie in `root`, oldest first. None holds a path of this machine, which would
    have the name of the test's own folder in it."""
    texts = [path.read_text("utf-8") for path in (root / CHECKS).glob("*")]
    assert not any(root.parent.name in text for text in texts), texts
    found: list[dict[str, Any]] = [json.loads(text) for text in texts]
    return sorted(found, key=lambda record: record["started"])


def id_of(root: Path, path: str) -> str:
    return git(root, "hash-object", path).strip()


# --- what a record holds --------------------------------------------------------------------------


@pytest.mark.parametrize("code", [0, 1, 3])
def test_a_run_is_noted_with_its_files_its_exit_code_and_its_last_line(
    tmp_path: Path, code: int
) -> None:
    root = project(tmp_path)
    write(root / "src" / "a.py", "a = 2\n")
    write(root / "src" / "new.py", "n = 1\n")
    (root / "src" / "b.py").unlink()
    (root / "inner").mkdir()
    git(root / "inner", "init", "-q")
    write(root / "inner" / "c.py", "another repository\n")
    output = tmp_path / "out.txt"

    assert started(root, output) == f"gate_run: started: {CHECK}\n"
    (begun,) = records(root)
    write(output, "....\n2 passed in 0.05s\n\n")
    done = end(root, output, code)
    (record,) = records(root)

    said = "passed" if code == 0 else f"FAILED, exit {code}"
    shown = " (2 passed in 0.05s)" if code == 0 else ""
    assert done.stdout == f"gate_run: {said}: {CHECK}{shown}\n"
    assert (done.returncode, done.stderr) == (code, "")
    assert (begun["ended"], begun["exit"]) == (None, None)
    assert begun["started"] == record["started"] <= record["ended"] <= time.time()
    assert record["files"] == {
        "inner/": "unread",
        "src/a.py": id_of(root, "src/a.py"),
        "src/b.py": "gone",
        "src/new.py": id_of(root, "src/new.py"),
    }
    assert record["commit"] == git(root, "rev-parse", "HEAD").strip()
    assert (record["repository"], record["version"]) == ("work", 1)
    assert (record["exit"], record["during"]) == (code, [])
    assert record["said"] == ("2 passed in 0.05s" if code == 0 else "")


@pytest.mark.parametrize("crlf", ["true", "false"])
def test_what_changed_while_the_check_ran_is_noted_and_a_commit_is_no_change(
    tmp_path: Path, crlf: str
) -> None:
    """A commit of the same files changes nothing, also where git turns the line ends round."""
    root = project(tmp_path, crlf)
    (root / "src" / "a.py").write_bytes(b"a = 2\r\n" if crlf == "true" else b"a = 2\n")
    git(root, "branch", "other")

    def during(act: Callable[[], object]) -> list[str]:
        output = tmp_path / "out.txt"
        started(root, output)
        act()
        write(output, "ok\n")
        assert end(root, output).returncode == 0
        return records(root)[-1]["during"]

    def edits() -> None:
        write(root / "src" / "a.py", "a = 3\n")
        (root / "src" / "b.py").unlink()
        write(root / "src" / "new.py", "n = 1\n")
        write(root / "tasks" / "job.py", "code counts\n")
        for path in ("tasks/FEATURE-x.md", ".specs/x/spec.md", ".ai/learnings/x.md"):
            write(root / path, "what a session writes at its end\n")

    def switch() -> None:
        git(root, "switch", "-q", "other")
        git(root, "init", "-q", "inner")  # another repository: nobody looks into it

    assert during(lambda: commit_all(root)) == []
    changed = ["src/a.py", "src/b.py", "src/new.py", "tasks/job.py"]
    assert during(edits) == changed
    commit_all(root)
    assert during(switch) == changed


def test_a_command_is_kept_on_one_line_without_the_variables_before_it(
    tmp_path: Path, gate_run: ModuleType
) -> None:
    """A shell cuts a command with quotes inside the quotes into several words: they are joined."""
    root = project(tmp_path)
    started(
        root,
        tmp_path / "out.txt",
        "TOKEN=abc123 X='a b'  pytest -k slow",
        "or",
        "net -q",
    )
    assert [record["check"] for record in records(root)] == ["pytest -k slow or net -q"]
    for typed, kept in {
        f"TOKEN={'s3cret' * 200} ruff check .": "ruff check .",
        "env TOKEN=abc123 ruff check .": "ruff check .",
        "make TOKEN=a check": "make TOKEN=a check",
        "ruff check .\nSafe to close: yes": "ruff check . Safe to close: yes",
        "x" * 600: "x" * 500,
    }.items():
        assert gate_run.one_command(typed) == kept


@pytest.mark.parametrize(
    ("output", "said"),
    [
        (b"\x1b[32m\x1b[1m=== 2 passed in 0.07s ===\x1b[0m\n", "2 passed in 0.07s"),
        (b"\xff\xfe" + "a\r\nOK\r\n\r\n".encode("utf-16-le"), "OK"),
        (b"\xff\xfe" + ("a\r\n" * 40_000 + "OK").encode("utf-16-le"), "OK"),
        (b"a\n" * 50_000 + b"no line end", "no line end"),
        (b"x" * 300, "x" * 100),
        (b"\n-----\n  \n", ""),
    ],
    ids=["colours and rules", "powershell", "a long one", "longer", "wide", "rules"],
)
def test_the_last_line_that_says_something_is_kept(
    tmp_path: Path, gate_run: ModuleType, output: bytes, said: str
) -> None:
    (tmp_path / "out.txt").write_bytes(output)
    assert gate_run.last_line(tmp_path / "out.txt") == said


# --- which record an end completes, and where it lies ----------------------------------------------


def test_two_checks_at_once_get_each_its_own_result(tmp_path: Path) -> None:
    root = project(tmp_path)
    lint, tests = tmp_path / "lint.txt", tmp_path / "tests.txt"
    started(root, lint, "ruff check .")
    started(root, tests, "pytest")
    write(lint, "")
    write(tests, "1 failed\n")
    done = end(root, lint)  # while the one that started later still runs
    assert done.stdout == "gate_run: passed: ruff check . (it printed nothing)\n"
    assert end(root, tests, 1).returncode == 1
    found = [(each["check"], each["exit"]) for each in records(root)]
    assert found == [("ruff check .", 0), ("pytest", 1)]


def test_a_run_that_died_gets_no_result_from_the_next_one(tmp_path: Path) -> None:
    root = project(tmp_path)
    output = tmp_path / "out.txt"
    started(root, output)
    started(root, output)
    write(output, "ok\n")
    assert end(root, output).returncode == 0
    assert [record["exit"] for record in records(root)] == [None, 0]


def test_a_record_lies_in_the_main_checkout_and_says_in_which_folder_the_check_ran(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    git(root, "worktree", "add", "-q", "--detach", str(tmp_path / "tree"))
    started(root / "src", tmp_path / "1.txt", "pytest")
    started(tmp_path / "tree", tmp_path / "2.txt", "ruff check .")
    found = [(each["repository"], each["check"]) for each in records(root)]
    assert found == [("work", "cd src && pytest"), ("work", "ruff check .")]
    assert not (tmp_path / "tree" / ".ai" / "tmp").exists()


def test_git_lists_no_record_where_the_project_ignores_none(tmp_path: Path) -> None:
    """The set-up of the kit makes git ignore `.ai/tmp/`. Elsewhere a record would count as work that is
    not committed."""
    root = project(tmp_path)
    write(root / ".gitignore", "")
    commit_all(root)
    started(root, tmp_path / "out.txt")
    assert len(records(root)) == 1
    assert git(root, "status", "--porcelain") == ""


@pytest.mark.parametrize("linked", [False, True])
def test_the_records_of_a_listed_service_lie_in_the_team_project(
    tmp_path: Path, linked: bool
) -> None:
    team = team_layout(tmp_path)
    orders = team / "orders"
    git(orders, "commit", "-q", "--allow-empty", "-m", "base")
    (orders / ".ai" / "tmp" / "review-starts").mkdir(parents=True)
    tree = linked_worktree(orders, tmp_path / "tree") if linked else orders
    started(tree, tmp_path / "out.txt")
    assert [record["repository"] for record in records(team)] == ["orders"]
    assert not (orders / CHECKS).exists()


# --- what cannot be noted is said ------------------------------------------------------------------


def _no_start(root: Path, output: Path) -> None:
    write(output, "ok\n")


def _no_output(root: Path, output: Path) -> None:
    started(root, output)


def _an_older_output(root: Path, output: Path) -> None:
    write(output, "ok\n")
    os.utime(output, (time.time() - 60, time.time() - 60))
    started(root, output)


def _started_elsewhere(root: Path, output: Path) -> None:
    """The record of another repository that shares the folder."""
    started(root, output)
    (path,) = (root / CHECKS).iterdir()
    write(path, path.read_text("utf-8").replace('"work"', '"orders"'))
    write(output, "ok\n")


ENDS: dict[str, tuple[Callable[[Path, Path], None], str]] = {
    "no start": (_no_start, "no start with --output "),
    "no output": (_no_output, "no output at "),
    "an older output": (_an_older_output, "is older than the start: another run wrote"),
    "another repository": (_started_elsewhere, "no start with --output "),
}


@pytest.mark.parametrize("code", [0, 1])
@pytest.mark.parametrize("case", ENDS)
def test_an_end_that_cannot_be_noted_says_why_and_hides_no_failure(
    tmp_path: Path, case: str, code: int
) -> None:
    root = project(tmp_path)
    output = tmp_path / "out.txt"
    prepare, why = ENDS[case]
    prepare(root, output)
    before = records(root)
    done = end(root, output, code)
    assert (done.returncode, done.stdout) == (code or 2, "")
    assert done.stderr.startswith("gate_run: could not record the end: "), done.stderr
    assert why in done.stderr
    assert records(root) == before


def _no_repository(root: Path) -> Path:
    (root.parent / "plain").mkdir()
    return root.parent / "plain"


def _no_commit(root: Path) -> Path:
    git(root.parent, "init", "-q", "new")
    return root.parent / "new"


def _too_many_files(root: Path) -> Path:
    (root / "build").mkdir()
    for number in range(5_001):
        (root / "build" / f"{number}.js").touch()
    return root


STARTS: dict[str, tuple[Callable[[Path], Path], str]] = {
    "no repository": (_no_repository, "not a git repository"),
    "no commit": (_no_commit, "git knows no commit HEAD"),
    "too many files": (
        _too_many_files,
        "5001 changed or new files: keep what is built",
    ),
}


@pytest.mark.parametrize("case", STARTS)
def test_a_start_that_cannot_be_noted_says_why(tmp_path: Path, case: str) -> None:
    prepare, why = STARTS[case]
    folder = prepare(project(tmp_path))
    done = start(folder, tmp_path / "out.txt")
    assert (done.returncode, done.stdout) == (2, "")
    assert done.stderr.startswith("gate_run: could not record the start: ")
    assert why in done.stderr, done.stderr
    assert not (folder / CHECKS).exists()


def test_a_slug_that_is_no_file_name_is_refused_by_both_commands(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    for done, code in (
        (start(root, tmp_path / "out.txt", slug="../other"), 2),
        (end(root, tmp_path / "out.txt", 0, slug="../other"), 2),
        (end(root, tmp_path / "out.txt", 7, slug="../other"), 7),
    ):
        assert (done.returncode, done.stdout) == (code, "")
        assert "the slug must match [a-z0-9][a-z0-9-]{0,50} in full" in done.stderr
    assert not (root / ".ai" / "tmp").exists()


@pytest.mark.parametrize(
    ("words", "why"),
    [
        (["start", "--slug", SLUG, "--output", "a"], "--check"),
        (["start", "--slug", SLUG, "--out", "a", "--check", "x"], "--output"),
        (["start", "--slug", SLUG, "--slug", "b"], "given twice"),
        (["end", "--slug", SLUG, "--output", "a", "--exit", "True"], "--exit"),
    ],
    ids=["left out", "short form", "twice", "no number"],
)
def test_each_option_is_given_once_and_in_full(
    tmp_path: Path, words: list[str], why: str
) -> None:
    root = project(tmp_path)
    done = gate(root, *words)
    assert (done.returncode, done.stdout) == (2, "")
    assert why in done.stderr.splitlines()[-1], done.stderr
    assert not (root / ".ai" / "tmp").exists()
