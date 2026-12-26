"""The check-only pre-commit hook, driven the way a commit drives it.

Every case builds a throwaway repository, points its `core.hooksPath` at this checkout's
`.githooks/` (the shell wrapper, which runs `check_staged.py` from beside this file), and
runs a real `git commit`; the hook then runs the real `uv`, `ruff` and `basedpyright`.
Nothing is mocked. What is under test is what git hands a hook (during
`git commit -- <paths>` a temporary index, which is HEAD with only the named paths taken
from the working tree), and a stand-in for git would test the stand-in.

Two properties make a green "commit made" case mean something:

* **The banner.** The checker prints one banner line first on every run, and every case
  that expects a commit also expects it in git's output. A hook that did not run cannot
  pass: git skips a hook that is not executable, and a wrong `core.hooksPath` runs
  nothing. A refused commit is checked for the banner too, so a refusal that came from
  somewhere else cannot pass for the hook's.
* **A planted known positive.** The first case stages an unformatted file and expects a
  refusal, so a hook that checks nothing fails there instead of passing the cases after it.

The banner and the message fragments below are spelled out here rather than imported
from the checker, so the tests state the contract instead of echoing the module.

Isolation. Each case runs git with every `GIT_*` variable of the outer process removed,
with the global and system configuration pointed at an empty file (the system file of a
Windows install sets `core.autocrlf`, which would rewrite the fixtures), and with a
ceiling above the repository, so a temporary folder that sits inside another checkout
cannot be mistaken for a repository of its own. Files are written as bytes, so the
fixture's line endings are the same on every platform. `UV_PROJECT_ENVIRONMENT` points at this
suite's own environment, whatever the outer process names; the case about a clone that has
none removes it.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

_KIT_ROOT = Path(__file__).resolve().parents[1]
_HOOKS_DIR = _KIT_ROOT / ".githooks"
_WRAPPER = _HOOKS_DIR / "pre-commit"
_CHECKER = Path(__file__).resolve().with_name("check_staged.py")
_PYPROJECT = _KIT_ROOT / "pyproject.toml"

# What the checker prints, as the tests rely on it. The banner names the checker's own
# file, so no message of the `sh` wrapper (which stops before the checker runs) can pass
# for it.
_BANNER = "check-only pre-commit hook (tests/check_staged.py)"
_NO_PYTHON = "no Python file is staged for checking"
_CONTENDED = "contended verdict"
_DIFFERS = "working-tree copy differs"
_STAGED_LIST_UNREAD = "staged list could not be read"
_OPT_OUT = "git config --unset core.hooksPath"

# `ruff format` rewrites the first of these to the second; the third is formatted and
# carries one `F401`; the fourth is formatted and carries one type error.
_UNFORMATTED = "x=1\n"
_FORMATTED = "x = 1\n"
_UNUSED_IMPORT = "import os\n"
_TYPE_ERROR = 'def answer() -> int:\n    return "s"\n'
_CLEAN_FUNCTION = "def answer() -> int:\n    return 1\n"

_CACHE_NAMES = frozenset({"__pycache__", ".ruff_cache", ".pytest_cache"})

# A commit with the hook on starts `uv`, `ruff` and, under `tests/`, `basedpyright`. A
# bound turns a hang into a failure instead of a stuck suite.
_TIMEOUT_SECONDS = 300


@dataclass(frozen=True)
class _Outcome:
    returncode: int
    output: str  # stdout and stderr in the order they were written


@dataclass(frozen=True)
class _Repo:
    path: Path
    env: Mapping[str, str]


@dataclass(frozen=True)
class _Snapshot:
    files: Mapping[str, bytes]
    index: str
    status: str


def _isolated_env(folder: Path) -> dict[str, str]:
    """The environment every subprocess runs in; see the module docstring."""
    empty = folder / "empty-gitconfig"
    empty.write_text("", encoding="utf-8")
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("GIT_") and name != "VIRTUAL_ENV"
    }
    env.update(
        GIT_CONFIG_GLOBAL=str(empty),
        GIT_CONFIG_SYSTEM=str(empty),
        GIT_CEILING_DIRECTORIES=str(folder),
        PYTHONDONTWRITEBYTECODE="1",
        # An inherited value is dropped, and this suite's own environment named, as in
        # test_check_pushed: the hook of a checkout with no `.venv` needs one.
        UV_PROJECT_ENVIRONMENT=sys.prefix,
    )
    return env


def _run(argv: Sequence[str], *, cwd: Path, env: Mapping[str, str]) -> _Outcome:
    done = subprocess.run(
        list(argv),
        cwd=cwd,
        env=dict(env),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    return _Outcome(done.returncode, done.stdout.decode("utf-8", errors="replace"))


def _git(repo: _Repo, *argv: str) -> _Outcome:
    return _run(["git", *argv], cwd=repo.path, env=repo.env)


def _git_ok(repo: _Repo, *argv: str) -> str:
    outcome = _git(repo, *argv)
    if outcome.returncode != 0:  # pragma: no cover - fixture setup failure
        pytest.fail(
            f"fixture `git {' '.join(argv)}` exited {outcome.returncode}: "
            + outcome.output
        )
    return outcome.output


def _write(repo: _Repo, relative: str, text: str) -> None:
    target = repo.path / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))


def _stage(repo: _Repo, *relatives: str) -> None:
    _git_ok(repo, "add", "--", *relatives)


def _make_repo(
    folder: Path, *, files: Mapping[str, str] | None = None, hooks: bool = True
) -> _Repo:
    """A repository holding the kit's `pyproject.toml` (so ruff and basedpyright read the
    kit's own settings) and one commit; the hook is switched on last, so the setup is
    never judged by it."""
    path = folder / "repo"
    path.mkdir()
    repo = _Repo(path, _isolated_env(folder))
    _git_ok(repo, "init", "-q", "--initial-branch=main")
    _git_ok(repo, "config", "user.name", "hook test")
    _git_ok(repo, "config", "user.email", "hook-test@example.invalid")
    shutil.copyfile(_PYPROJECT, path / "pyproject.toml")
    committed = files or {}
    for relative, text in committed.items():
        _write(repo, relative, text)
    _stage(repo, "pyproject.toml", *committed)
    _git_ok(repo, "commit", "-q", "-m", "init")
    if hooks:
        _enable_hook(repo, _HOOKS_DIR)
    return repo


def _enable_hook(repo: _Repo, hooks_dir: Path) -> None:
    _git_ok(repo, "config", "core.hooksPath", hooks_dir.as_posix())


def _commit(repo: _Repo, *paths: str) -> _Outcome:
    """`git commit -m m`, with `-- <paths>` when paths are named."""
    argv = ["commit", "-q", "-m", "m"]
    if paths:
        argv += ["--", *paths]
    return _git(repo, *argv)


def _head(repo: _Repo) -> str:
    return _git_ok(repo, "rev-parse", "HEAD").strip()


def _head_names(repo: _Repo) -> list[str]:
    return sorted(_git_ok(repo, "show", "--name-only", "--format=", "HEAD").split())


def _staged_names(repo: _Repo) -> list[str]:
    return sorted(_git_ok(repo, "diff", "--cached", "--name-only").split())


def _stray_caches(root: Path) -> list[str]:
    """Every cache folder under `root` that a tool could leave, outside `.git`."""
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.name in _CACHE_NAMES and ".git" not in path.relative_to(root).parts
    )


def _snapshot(repo: _Repo) -> _Snapshot:
    files = {
        path.relative_to(repo.path).as_posix(): path.read_bytes()
        for path in sorted(repo.path.rglob("*"))
        if path.is_file() and path.relative_to(repo.path).parts[0] != ".git"
    }
    return _Snapshot(
        files=files,
        index=_git_ok(repo, "ls-files", "-s"),
        status=_git_ok(repo, "status", "--porcelain", "--untracked-files=all"),
    )


def _assert_made(repo: _Repo, before: str, outcome: _Outcome) -> None:
    assert outcome.returncode == 0, outcome.output
    assert _BANNER in outcome.output, outcome.output
    assert _head(repo) != before, "the commit left HEAD where it was"


def _assert_refused(repo: _Repo, before: str, outcome: _Outcome) -> None:
    assert outcome.returncode != 0, outcome.output
    assert _BANNER in outcome.output, outcome.output
    assert _head(repo) == before, "a refused commit moved HEAD"


def _assert_nothing_written(repo: _Repo, before: _Snapshot) -> None:
    """The hook only reads: bytes, index entries, untracked files and caches unchanged."""
    after = _snapshot(repo)
    assert after.files == before.files
    assert after.index == before.index
    assert after.status == before.status
    assert _stray_caches(repo.path) == []


def test_a_cache_probe_that_sees_nothing_would_prove_nothing(tmp_path: Path) -> None:
    """The cache probe behind the no-write assertions finds what is planted, and only that."""
    clean = tmp_path / "clean"
    (clean / "pkg").mkdir(parents=True)
    (clean / ".git").mkdir()
    (clean / ".git" / "__pycache__").mkdir()
    assert _stray_caches(clean) == []

    planted = tmp_path / "planted"
    for name in sorted(_CACHE_NAMES):
        (planted / "pkg" / name).mkdir(parents=True)
    assert len(_stray_caches(planted)) == len(_CACHE_NAMES)


# --- C-1: what is checked is what is committed ------------------------------------------


def test_an_unformatted_staged_file_refuses_the_commit(tmp_path: Path) -> None:
    """The planted known positive. (check-only-commit-hook#TC-01, also NFR-01)"""
    repo = _make_repo(tmp_path)
    _write(repo, "scripts/bad.py", _UNFORMATTED)
    _stage(repo, "scripts/bad.py")
    before_head, before = _head(repo), _snapshot(repo)

    outcome = _commit(repo)

    _assert_refused(repo, before_head, outcome)
    assert "scripts/bad.py" in outcome.output, outcome.output
    assert "ruff format" in outcome.output, outcome.output
    _assert_nothing_written(repo, before)


def test_a_formatted_staged_file_is_committed(tmp_path: Path) -> None:
    """(check-only-commit-hook#TC-02)"""
    repo = _make_repo(tmp_path)
    _write(repo, "scripts/good.py", _FORMATTED)
    _stage(repo, "scripts/good.py")
    before_head = _head(repo)

    outcome = _commit(repo)

    _assert_made(repo, before_head, outcome)
    assert _head_names(repo) == ["scripts/good.py"]


def test_a_lint_finding_in_a_staged_file_refuses_the_commit(tmp_path: Path) -> None:
    """(check-only-commit-hook#TC-03, also NFR-01)"""
    repo = _make_repo(tmp_path)
    _write(repo, "scripts/lint.py", _UNUSED_IMPORT)
    _stage(repo, "scripts/lint.py")
    before_head, before = _head(repo), _snapshot(repo)

    outcome = _commit(repo)

    _assert_refused(repo, before_head, outcome)
    assert "scripts/lint.py" in outcome.output, outcome.output
    assert "F401" in outcome.output, outcome.output
    _assert_nothing_written(repo, before)


def test_a_pathspec_commit_is_judged_on_its_own_paths_only(tmp_path: Path) -> None:
    """Another session's failing staged file is neither checked nor committed.
    (check-only-commit-hook#TC-04)"""
    repo = _make_repo(tmp_path)
    _write(repo, "scripts/bad.py", _UNFORMATTED)
    _write(repo, "scripts/good.py", _FORMATTED)
    _stage(repo, "scripts/bad.py", "scripts/good.py")
    before_head = _head(repo)

    outcome = _commit(repo, "scripts/good.py")

    _assert_made(repo, before_head, outcome)
    assert _head_names(repo) == ["scripts/good.py"]
    assert _staged_names(repo) == ["scripts/bad.py"]


def test_a_pathspec_commit_naming_the_failing_file_is_refused(tmp_path: Path) -> None:
    """(check-only-commit-hook#TC-05, also NFR-01)"""
    repo = _make_repo(tmp_path)
    _write(repo, "scripts/bad.py", _UNFORMATTED)
    _write(repo, "scripts/good.py", _FORMATTED)
    _stage(repo, "scripts/bad.py", "scripts/good.py")
    before_head, before = _head(repo), _snapshot(repo)

    outcome = _commit(repo, "scripts/bad.py")

    _assert_refused(repo, before_head, outcome)
    assert "scripts/bad.py" in outcome.output, outcome.output
    _assert_nothing_written(repo, before)


def test_the_staged_content_is_judged_not_the_working_tree_copy(tmp_path: Path) -> None:
    """A plain commit commits the index, so a failing index is refused even when the
    working-tree copy would pass. (check-only-commit-hook#TC-06)"""
    repo = _make_repo(tmp_path)
    _write(repo, "scripts/bad.py", _UNFORMATTED)
    _stage(repo, "scripts/bad.py")
    _write(repo, "scripts/bad.py", _FORMATTED)
    before_head = _head(repo)

    outcome = _commit(repo)

    _assert_refused(repo, before_head, outcome)
    assert "scripts/bad.py" in outcome.output, outcome.output


def test_a_passing_index_is_committed_whatever_the_working_tree_holds(
    tmp_path: Path,
) -> None:
    """The reverse of the case above. (check-only-commit-hook#TC-07)"""
    repo = _make_repo(tmp_path)
    _write(repo, "scripts/good.py", _FORMATTED)
    _stage(repo, "scripts/good.py")
    _write(repo, "scripts/good.py", _UNFORMATTED)
    before_head = _head(repo)

    outcome = _commit(repo)

    _assert_made(repo, before_head, outcome)
    assert _git_ok(repo, "show", "HEAD:scripts/good.py") == _FORMATTED


def test_a_pathspec_commit_is_judged_on_the_index_git_hands_the_hook(
    tmp_path: Path,
) -> None:
    """`git commit -- <path>` commits the working-tree copy through a temporary index,
    and the hook must read that index: a failing staged copy does not refuse a commit
    that carries the passing working-tree copy. (check-only-commit-hook#TC-08)"""
    repo = _make_repo(tmp_path)
    _write(repo, "scripts/bad.py", _UNFORMATTED)
    _stage(repo, "scripts/bad.py")
    _write(repo, "scripts/bad.py", _FORMATTED)
    before_head = _head(repo)

    outcome = _commit(repo, "scripts/bad.py")

    _assert_made(repo, before_head, outcome)
    assert _git_ok(repo, "show", "HEAD:scripts/bad.py") == _FORMATTED


def test_a_path_that_pyproject_excludes_from_ruff_is_not_judged(tmp_path: Path) -> None:
    """(check-only-commit-hook#TC-09)"""
    excluded = "tests/fixtures/demo/y.py"
    repo = _make_repo(tmp_path)
    _write(repo, excluded, _UNFORMATTED)
    _stage(repo, excluded)
    before_head = _head(repo)

    outcome = _commit(repo)

    _assert_made(repo, before_head, outcome)
    assert _head_names(repo) == [excluded]


def test_a_staged_deletion_of_a_python_file_is_not_checked(tmp_path: Path) -> None:
    """(check-only-commit-hook#TC-10)"""
    repo = _make_repo(tmp_path, files={"scripts/old.py": _FORMATTED})
    _git_ok(repo, "rm", "-q", "--", "scripts/old.py")
    before_head = _head(repo)

    outcome = _commit(repo)

    _assert_made(repo, before_head, outcome)
    assert _NO_PYTHON in outcome.output, outcome.output


# --- C-2: the type check is reported as contended ---------------------------------------


def test_a_type_error_is_reported_as_contended_and_never_refuses(
    tmp_path: Path,
) -> None:
    """(check-only-commit-hook#TC-11)"""
    repo = _make_repo(tmp_path)
    _write(repo, "tests/test_types.py", _TYPE_ERROR)
    _stage(repo, "tests/test_types.py")
    before_head = _head(repo)

    outcome = _commit(repo)

    _assert_made(repo, before_head, outcome)
    assert "reportReturnType" in outcome.output, outcome.output
    assert _CONTENDED in outcome.output, outcome.output
    assert _DIFFERS not in outcome.output, (
        "the staged copy and the working copy are equal"
    )


def test_the_type_check_names_a_staged_file_whose_working_copy_differs(
    tmp_path: Path,
) -> None:
    """The type checker reads the working tree, so the report says which staged files it
    read in a different state than the commit will carry, and only those."""
    repo = _make_repo(tmp_path)
    _write(repo, "tests/test_edited.py", _CLEAN_FUNCTION)
    _write(repo, "tests/test_same.py", _CLEAN_FUNCTION)
    _stage(repo, "tests/test_edited.py", "tests/test_same.py")
    _write(repo, "tests/test_edited.py", _CLEAN_FUNCTION + "# edited after staging\n")
    before_head = _head(repo)

    outcome = _commit(repo)

    _assert_made(repo, before_head, outcome)
    naming = [line for line in outcome.output.splitlines() if _DIFFERS in line]
    assert len(naming) == 1, outcome.output
    assert "tests/test_edited.py" in naming[0], naming
    assert "tests/test_same.py" not in naming[0], naming


# --- C-3: the hook's preconditions -------------------------------------------------------


def test_the_hook_runs_only_in_a_clone_that_opted_in(tmp_path: Path) -> None:
    """(check-only-commit-hook#TC-12) The banner's absence is asserted last, after the
    second step has shown that it appears whenever the hook does run."""
    repo = _make_repo(tmp_path, hooks=False)
    _write(repo, "scripts/first.py", _UNFORMATTED)
    _stage(repo, "scripts/first.py")
    first_before = _head(repo)
    first = _commit(repo)

    _enable_hook(repo, _HOOKS_DIR)
    _write(repo, "scripts/second.py", _UNFORMATTED)
    _stage(repo, "scripts/second.py")
    second_before = _head(repo)
    second = _commit(repo)

    _assert_refused(repo, second_before, second)
    assert first.returncode == 0, first.output
    assert _head(repo) != first_before
    assert _BANNER not in first.output, first.output


def test_a_staged_list_that_cannot_be_read_is_exit_two(tmp_path: Path) -> None:
    """Run directly, outside any repository: cannot-measure is never a pass.
    (check-only-commit-hook#TC-13)"""
    plain = tmp_path / "plain"
    plain.mkdir()

    outcome = _run(
        [sys.executable, "-B", str(_CHECKER)],
        cwd=plain,
        env=_isolated_env(tmp_path),
    )

    assert outcome.returncode == 2, outcome.output
    assert _BANNER in outcome.output, outcome.output
    assert _STAGED_LIST_UNREAD in outcome.output, outcome.output
    assert _OPT_OUT in outcome.output, outcome.output


def test_a_commit_staging_no_python_file_runs_nothing(tmp_path: Path) -> None:
    """(check-only-commit-hook#TC-14)"""
    repo = _make_repo(tmp_path)
    _write(repo, "README.md", "# readme\n")
    _stage(repo, "README.md")
    before_head = _head(repo)

    outcome = _commit(repo)

    _assert_made(repo, before_head, outcome)
    assert _NO_PYTHON in outcome.output, outcome.output
    lowered = outcome.output.lower()
    assert "ruff" not in lowered, outcome.output
    assert "basedpyright" not in lowered, outcome.output


def test_a_missing_ruff_is_exit_two_not_a_pass(tmp_path: Path) -> None:
    """The checker run by an interpreter with no ruff beside it: a tool that cannot run
    is a refusal with the opt-out in the message, never a pass."""
    folder = tmp_path / "bare-venv"
    built = subprocess.run(
        [sys.executable, "-m", "venv", "--without-pip", str(folder)],
        capture_output=True,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert built.returncode == 0, built.stderr.decode("utf-8", errors="replace")
    scripts = folder / ("Scripts" if os.name == "nt" else "bin")
    bare_python = scripts / ("python.exe" if os.name == "nt" else "python")
    repo = _make_repo(tmp_path, hooks=False)
    _write(repo, "scripts/good.py", _FORMATTED)
    _stage(repo, "scripts/good.py")

    outcome = _run([str(bare_python), "-B", str(_CHECKER)], cwd=repo.path, env=repo.env)

    assert outcome.returncode == 2, outcome.output
    assert _BANNER in outcome.output, outcome.output
    assert "ruff" in outcome.output, outcome.output
    assert _OPT_OUT in outcome.output, outcome.output


def test_the_hook_is_given_this_suites_environment_not_an_inherited_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other cases run the hook of this checkout, which may have no `.venv` of its own."""
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(tmp_path / "elsewhere"))
    assert _isolated_env(tmp_path)["UV_PROJECT_ENVIRONMENT"] == sys.prefix


def test_a_clone_without_an_environment_is_refused_without_creating_one(
    tmp_path: Path,
) -> None:
    """`uv run --no-sync` makes a `.venv` when a project has none, and the hook writes
    nothing: the wrapper stops before the checker runs and says how to sync. The kit
    folder holds a `pyproject.toml` so that uv would treat it as a project; without one
    uv falls back to some other interpreter and the checker's own refusal would pass for
    the wrapper's."""
    kit = tmp_path / "kit"
    (kit / ".githooks").mkdir(parents=True)
    (kit / "tests").mkdir()
    shutil.copy2(_WRAPPER, kit / ".githooks" / _WRAPPER.name)
    shutil.copy2(_CHECKER, kit / "tests" / _CHECKER.name)
    shutil.copyfile(_PYPROJECT, kit / "pyproject.toml")
    made = _make_repo(tmp_path, hooks=False)
    bare_env = {k: v for k, v in made.env.items() if k != "UV_PROJECT_ENVIRONMENT"}
    repo = _Repo(made.path, bare_env)
    _enable_hook(repo, kit / ".githooks")
    _write(repo, "scripts/good.py", _FORMATTED)
    _stage(repo, "scripts/good.py")
    before_head = _head(repo)

    outcome = _commit(repo)

    assert outcome.returncode != 0, outcome.output
    assert _head(repo) == before_head
    assert _BANNER not in outcome.output, "the checker ran, so nothing stopped it first"
    assert "uv sync --dev" in outcome.output, outcome.output
    assert _OPT_OUT in outcome.output, outcome.output
    assert not (kit / ".venv").exists(), "the hook created an environment"
