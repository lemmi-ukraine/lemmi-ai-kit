"""`review_weight.py`: the weight of a stop, light or full, computed from git and a start record.

A light mode that the session chooses for itself becomes the default (decision A18), so the script
computes the weight from the task's own start record and only an exit 0 means light. These tests
drive the real script against real repositories, worktrees, branches and stashes built under
`tmp_path`, with a local identity and signing off, so none reaches the network or reads the
machine's git configuration. Each rule has a planted case that must be listed and a planted clean
stop that must not be; the ids are those of the spec's test plan.
"""

import ast
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = (
    _ROOT
    / "plugins"
    / "core"
    / "skills"
    / "post-task-review"
    / "scripts"
    / "review_weight.py"
)
_SLUG = "weight-check"
_WINDOWS = sys.platform == "win32"


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def _repo(tmp_path: Path, name: str = "repo") -> Path:
    """A repository with a shipped file, a tracked `.ai/` file, and `.specs/` and `.ai/tmp/` ignored."""
    root = tmp_path / name
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")
    _write(root, "src/a.py", "a = 1\n")
    _write(root, ".ai/keep.md", "keep\n")
    (root / ".git" / "info" / "exclude").write_text(
        ".specs/\n.ai/tmp/\n", encoding="utf-8"
    )
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    return root


def _run(
    cwd: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=120,
        env=env,
    )


def _start(root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return _run(root, "start", "--slug", _SLUG, *flags)


def _check(root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    """Run `check` and hold it to the contract every run owes (NFR-04, TC-18)."""
    done = _run(root, "check", "--slug", _SLUG, *flags)
    _assert_contract(done)
    return done


def _assert_contract(done: subprocess.CompletedProcess[str]) -> None:
    last = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else ""
    assert done.returncode in (0, 1, 2), done
    assert last.startswith("Close weight:"), done
    assert (done.returncode == 0) == (last == "Close weight: light"), done
    assert "Traceback" not in done.stderr, done.stderr


def _record(root: Path) -> Path:
    return root / ".ai" / "tmp" / "review-starts" / f"{_SLUG}.json"


def _started(root: Path, *flags: str) -> Path:
    done = _start(root, *flags)
    assert done.returncode == 0, done.stderr
    return root


def _offenders(done: subprocess.CompletedProcess[str]) -> list[str]:
    return done.stdout.strip().splitlines()[:-1]


def test_start_records_every_worktree_with_its_head(tmp_path: Path) -> None:
    """TC-01 and TC-02."""
    root = _repo(tmp_path)
    linked = tmp_path / "linked"
    _git(root, "worktree", "add", "-q", "-b", "other", str(linked))
    before = time.time()
    done = _start(root)
    after = time.time()
    assert done.returncode == 0, done.stderr
    record = json.loads(_record(root).read_text(encoding="utf-8"))
    assert record["version"] == 1
    assert record["slug"] == _SLUG
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", record["started"])
    assert before <= record["started_epoch"] <= after
    head = _git(root, "rev-parse", "HEAD").strip()
    recorded = {
        Path(item["path"]).resolve(): item["head"]
        for item in record["repos"][0]["worktrees"]
    }
    assert recorded == {root.resolve(): head, linked.resolve(): head}
    assert (
        str(_record(root)) in done.stdout or str(_record(root).resolve()) in done.stdout
    )


def test_start_refuses_to_replace_a_record_without_force(tmp_path: Path) -> None:
    """TC-03."""
    root = _started(_repo(tmp_path))
    before = _record(root).read_bytes()
    refused = _start(root)
    assert refused.returncode == 2
    assert _record(root).read_bytes() == before
    replaced = _start(root, "--force")
    assert replaced.returncode == 0, replaced.stderr
    assert _record(root).read_bytes() != before


def test_start_outside_a_repository_writes_nothing(tmp_path: Path) -> None:
    """TC-04."""
    plain = tmp_path / "plain"
    plain.mkdir()
    done = _start(plain, "--repo", str(plain))
    assert done.returncode == 2
    assert not (plain / ".ai").exists()
    assert list(tmp_path.rglob("*.json")) == []


def test_start_records_two_repositories_and_a_detached_head(tmp_path: Path) -> None:
    """TC-05."""
    first = _repo(tmp_path, "first")
    second = _repo(tmp_path, "second")
    _git(second, "checkout", "-q", "--detach")
    done = _start(first, "--repo", str(first), "--repo", str(second))
    assert done.returncode == 0, done.stderr
    record = json.loads(_record(first).read_text(encoding="utf-8"))
    heads = {
        Path(item["path"]).resolve(): item["head"]
        for repo in record["repos"]
        for item in repo["worktrees"]
    }
    assert heads[second.resolve()] == _git(second, "rev-parse", "HEAD").strip()
    assert first.resolve() in heads


@pytest.mark.parametrize("slug", ["../x", "A_b", "a" * 41, "x\n"])
def test_a_slug_that_could_name_a_path_is_refused(tmp_path: Path, slug: str) -> None:
    """TC-27: nothing is written anywhere."""
    root = _repo(tmp_path)
    done = _run(root, "start", "--slug", slug)
    assert done.returncode == 2, done
    assert list(tmp_path.rglob("*.json")) == []
    assert not (root / ".ai" / "tmp").exists()


def test_the_record_lives_in_the_main_worktree_for_every_checkout(
    tmp_path: Path,
) -> None:
    """TC-33: start inside a linked worktree, check from the main one."""
    root = _repo(tmp_path)
    linked = tmp_path / "linked"
    _git(root, "worktree", "add", "-q", "-b", "other", str(linked))
    assert _start(linked).returncode == 0
    assert _record(root).is_file()
    assert not (linked / ".ai" / "tmp").exists()
    done = _check(root)
    assert done.returncode == 0, done.stdout


def test_a_prunable_worktree_is_left_out_by_both_runs(tmp_path: Path) -> None:
    """TC-38: a worktree folder deleted by hand is skipped at start and at check."""
    root = _repo(tmp_path)
    gone = tmp_path / "gone"
    _git(root, "worktree", "add", "-q", "-b", "gone", str(gone))
    shutil.rmtree(gone)
    assert _start(root).returncode == 0
    record = json.loads(_record(root).read_text(encoding="utf-8"))
    paths = [Path(item["path"]).resolve() for item in record["repos"][0]["worktrees"]]
    assert paths == [root.resolve()]
    done = _check(root)
    assert done.returncode == 0, done.stdout
    assert "gone" not in done.stdout


def test_a_planted_breach_is_listed_and_the_weight_is_full(tmp_path: Path) -> None:
    """TC-06: the planted positive."""
    root = _started(_repo(tmp_path))
    _write(root, "src/a.py", "a = 2\n")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert any(line.endswith("src/a.py") for line in _offenders(done)), done.stdout
    assert (
        done.stdout.strip()
        .splitlines()[-1]
        .startswith("Close weight: full - 1 path(s)")
    )


def test_a_planted_clean_stop_is_light(tmp_path: Path) -> None:
    """TC-07: the planted negative. Allowed folders and an ignored folder change; nothing else."""
    root = _started(_repo(tmp_path))
    _write(root, ".ai/keep.md", "changed\n")
    _write(root, ".specs/y.md", "an ignored spec\n")
    _write(root, "tasks/z.md", "an untracked task\n")
    done = _check(root)
    assert done.returncode == 0, done.stdout
    assert done.stdout.strip().splitlines() == ["Close weight: light"]


def test_a_new_untracked_file_outside_is_listed(tmp_path: Path) -> None:
    """TC-08."""
    root = _started(_repo(tmp_path))
    _write(root, "notes.txt", "n\n")
    done = _check(root)
    assert done.returncode == 1
    assert any(line.endswith("notes.txt") for line in _offenders(done))


def test_a_commit_since_the_start_counts_only_for_its_paths(tmp_path: Path) -> None:
    """TC-09."""
    root = _started(_repo(tmp_path))
    _write(root, ".ai/keep.md", "later\n")
    _git(root, "commit", "-q", "-am", "allowed only")
    assert _check(root).returncode == 0
    _write(root, "src/a.py", "a = 3\n")
    _git(root, "commit", "-q", "-am", "shipped")
    done = _check(root)
    assert done.returncode == 1
    assert any(line.endswith("src/a.py") for line in _offenders(done))


def test_a_rename_out_of_an_allowed_folder_is_listed(tmp_path: Path) -> None:
    """TC-10: the new path is outside, the old path was allowed."""
    root = _started(_repo(tmp_path))
    _git(root, "mv", ".ai/keep.md", "src/keep.md")
    done = _check(root)
    assert done.returncode == 1
    assert any(line.endswith("src/keep.md") for line in _offenders(done))


def test_a_worktree_added_after_the_start_is_an_offender(tmp_path: Path) -> None:
    """TC-11: even when nothing in it changed."""
    root = _started(_repo(tmp_path))
    late = tmp_path / "late"
    _git(root, "worktree", "add", "-q", "-b", "late", str(late))
    done = _check(root)
    assert done.returncode == 1
    assert any(
        "worktree added since the start" in line and "late" in line
        for line in _offenders(done)
    )


def test_a_workspace_file_changed_after_the_start_is_an_offender(
    tmp_path: Path,
) -> None:
    """TC-12: the workspace is recorded at start; `check` takes no flag."""
    root = _repo(tmp_path)
    workspace = tmp_path / "workspace"
    (workspace / ".ai").mkdir(parents=True)
    claude = workspace / "CLAUDE.md"
    claude.write_text("rules\n", encoding="utf-8")
    old = time.time() - 1000
    os.utime(claude, (old, old))
    assert _start(root, "--workspace", str(workspace)).returncode == 0
    assert _check(root).returncode == 0
    later = time.time() + 100
    os.utime(claude, (later, later))
    done = _check(root)
    assert done.returncode == 1
    assert any("CLAUDE.md" in line for line in _offenders(done))


def test_a_name_with_a_space_a_quote_and_a_newline_is_listed_whole(
    tmp_path: Path,
) -> None:
    """TC-13 and NFR-03: the path comes from NUL-separated output, never from echoed text."""
    if _WINDOWS:
        pytest.skip("a file name cannot hold a newline on Windows")
    root = _repo(tmp_path)
    name = 'we ird"na\nme.txt'
    _write(root, name, "x\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "odd name")
    _started(root)
    _write(root, name, "changed\n")
    done = _check(root)
    assert done.returncode == 1
    assert done.stdout.count(name) == 1, done.stdout


def test_without_a_record_the_weight_is_full_and_says_how_to_start(
    tmp_path: Path,
) -> None:
    """TC-14."""
    root = _repo(tmp_path)
    done = _check(root)
    assert done.returncode == 2
    last = done.stdout.strip().splitlines()[-1]
    assert last.startswith("Close weight: full - could not measure:"), last
    assert "review_weight.py start" in last


def test_a_record_that_does_not_check_out_is_never_light(tmp_path: Path) -> None:
    """TC-15, TC-34: not JSON, another version, a relative path, a missing field."""
    root = _started(_repo(tmp_path))
    good = json.loads(_record(root).read_text(encoding="utf-8"))
    relative = json.loads(json.dumps(good))
    relative["repos"][0]["worktrees"][0]["path"] = "relative/path"
    missing = json.loads(json.dumps(good))
    del missing["repos"][0]["worktrees"]
    version_two = {**good, "version": 2}
    for body in (
        "not json {",
        json.dumps(version_two),
        json.dumps(relative),
        json.dumps(missing),
    ):
        _record(root).write_text(body, encoding="utf-8")
        done = _check(root)
        assert done.returncode == 2, (body, done.stdout)
        assert "could not measure" in done.stdout


def test_a_recorded_worktree_that_is_gone_cannot_be_measured(tmp_path: Path) -> None:
    """TC-16."""
    root = _repo(tmp_path)
    linked = tmp_path / "linked"
    _git(root, "worktree", "add", "-q", "-b", "other", str(linked))
    _started(root)
    _git(root, "worktree", "remove", "--force", str(linked))
    done = _check(root)
    assert done.returncode == 2
    assert "linked" in done.stdout


def test_a_missing_or_failing_git_is_never_light(tmp_path: Path) -> None:
    """TC-17: a stated reason for the environment: simulate a missing and a failing tool."""
    if _WINDOWS:
        pytest.skip("the stub is a shell script")
    root = _started(_repo(tmp_path))
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    done = _run(root, "check", "--slug", _SLUG, env={"PATH": str(empty)})
    _assert_contract(done)
    assert done.returncode == 2 and "git is not installed" in done.stdout, done.stdout
    failing = tmp_path / "failing-bin"
    failing.mkdir()
    stub = failing / "git"
    stub.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    done = _run(root, "check", "--slug", _SLUG, env={"PATH": str(failing)})
    _assert_contract(done)
    assert done.returncode == 2


def test_every_exit_is_a_light_full_or_unmeasured_line(tmp_path: Path) -> None:
    """TC-18: the three outcomes each satisfy the contract (light only with exit 0)."""
    root = _repo(tmp_path)
    unmeasured = _check(root)
    _started(root)
    light = _check(root)
    _write(root, "src/a.py", "a = 4\n")
    full = _check(root)
    assert (unmeasured.returncode, light.returncode, full.returncode) == (2, 0, 1)


def test_a_committed_move_into_an_allowed_folder_still_lists_the_old_path(
    tmp_path: Path,
) -> None:
    """TC-28: `git diff --name-only` would print only the new path."""
    root = _started(_repo(tmp_path))
    _git(root, "mv", "src/a.py", ".ai/a.py")
    _git(root, "commit", "-q", "-m", "move")
    done = _check(root)
    assert done.returncode == 1
    assert any(line.endswith("src/a.py") for line in _offenders(done))


def test_a_commit_in_a_removed_worktree_is_still_seen(tmp_path: Path) -> None:
    """TC-29: status and the recorded worktrees look clean; the branch holds the commit."""
    root = _started(_repo(tmp_path))
    scratch = tmp_path / "scratch"
    _git(root, "worktree", "add", "-q", "-b", "build", str(scratch))
    _write(scratch, "src/a.py", "a = 5\n")
    _git(scratch, "commit", "-q", "-am", "work")
    _git(root, "worktree", "remove", str(scratch))
    done = _check(root)
    assert done.returncode == 1
    assert any(line.endswith("src/a.py") for line in _offenders(done))


def test_a_commit_on_a_side_branch_is_seen_after_switching_back(tmp_path: Path) -> None:
    """TC-30."""
    root = _started(_repo(tmp_path))
    _git(root, "switch", "-q", "-c", "side")
    _write(root, "src/a.py", "a = 6\n")
    _git(root, "commit", "-q", "-am", "side")
    _git(root, "switch", "-q", "-")
    done = _check(root)
    assert done.returncode == 1
    assert any(line.endswith("src/a.py") for line in _offenders(done))


def test_a_new_stash_counts_and_an_older_one_does_not(tmp_path: Path) -> None:
    """TC-31: a stash is named by its commit; `--glob=refs/stash` would match nothing."""
    root = _repo(tmp_path)
    _write(root, "src/a.py", "a = 7\n")
    _git(root, "stash", "-q")
    _started(root)
    assert _check(root).returncode == 0
    _write(root, "src/a.py", "a = 8\n")
    _git(root, "stash", "-q")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert any(line.endswith("src/a.py") for line in _offenders(done))
    _git(root, "stash", "drop", "-q")
    assert _check(root).returncode == 0


def test_workspace_entries_new_files_and_folders_are_judged_by_name(
    tmp_path: Path,
) -> None:
    """TC-32: a new file and a new folder `x` are offenders; a new `.specs` folder is allowed."""
    root = _repo(tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "CLAUDE.md").write_text("rules\n", encoding="utf-8")
    old = time.time() - 1000
    os.utime(workspace / "CLAUDE.md", (old, old))
    flags = ("--workspace", str(workspace), "--force")
    _started(root, *flags)
    (workspace / ".specs").mkdir()
    assert _check(root).returncode == 0
    (workspace / "x").mkdir()
    done = _check(root)
    assert done.returncode == 1 and any(
        line.endswith("x (new)") for line in _offenders(done)
    )
    shutil.rmtree(workspace / "x")
    _started(root, *flags)
    (workspace / "new.md").write_text("n\n", encoding="utf-8")
    done = _check(root)
    assert done.returncode == 1 and any(
        line.endswith("new.md (new)") for line in _offenders(done)
    )


def test_a_deleted_tracked_file_outside_is_listed(tmp_path: Path) -> None:
    """TC-35."""
    root = _started(_repo(tmp_path))
    (root / "src" / "a.py").unlink()
    done = _check(root)
    assert done.returncode == 1
    assert any(line.endswith("src/a.py") for line in _offenders(done))


def test_a_staged_change_outside_is_listed(tmp_path: Path) -> None:
    """TC-36."""
    root = _started(_repo(tmp_path))
    _write(root, "src/a.py", "a = 9\n")
    _git(root, "add", "--", "src/a.py")
    done = _check(root)
    assert done.returncode == 1
    assert any(line.endswith("src/a.py") for line in _offenders(done))


def test_the_script_imports_only_the_standard_library() -> None:
    """TC-25 and NFR-02."""
    tree = ast.parse(_SCRIPT.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
    assert imported, "the parse found no import at all"
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}, imported


def _branch_with(root: Path, name: str, rel: str, content: str) -> str:
    """A branch holding one more commit than the current one; the checkout is left where it was."""
    _git(root, "switch", "-q", "-c", name)
    _write(root, rel, content)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", f"work on {name}")
    sha = _git(root, "rev-parse", "HEAD").strip()
    _git(root, "switch", "-q", "-")
    return sha


def _listed(done: subprocess.CompletedProcess[str], name: str) -> bool:
    return any(line.endswith(name) for line in _offenders(done))


def test_a_fast_forward_to_a_commit_that_already_existed_is_seen(
    tmp_path: Path,
) -> None:
    """TC-40: no new commit is made, yet the shipped files changed."""
    root = _repo(tmp_path)
    _branch_with(root, "feature", "src/b.py", "b = 1\n")
    _started(root)
    _git(root, "merge", "-q", "--ff-only", "feature")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/b.py"), done.stdout


def test_a_reset_to_an_earlier_commit_is_seen(tmp_path: Path) -> None:
    """TC-41."""
    root = _repo(tmp_path)
    _write(root, "src/a.py", "a = 2\n")
    _git(root, "commit", "-q", "-am", "second")
    _started(root)
    _git(root, "reset", "-q", "--hard", "HEAD~1")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


def test_switching_to_another_existing_branch_is_seen(tmp_path: Path) -> None:
    """TC-42."""
    root = _repo(tmp_path)
    _branch_with(root, "other", "src/a.py", "a = 3\n")
    _started(root)
    _git(root, "switch", "-q", "other")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


def test_a_branch_deleted_since_the_start_is_an_offender(tmp_path: Path) -> None:
    """TC-43."""
    root = _repo(tmp_path)
    _git(root, "branch", "old")
    _started(root)
    _git(root, "branch", "-q", "-D", "old")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert any("deleted since the start" in line for line in _offenders(done))


def test_a_branch_moved_to_an_existing_commit_is_seen(tmp_path: Path) -> None:
    """TC-44: a ref that is not checked out moves to a commit made before the start."""
    root = _repo(tmp_path)
    _git(root, "branch", "other")
    _branch_with(root, "feature", "src/b.py", "b = 2\n")
    _started(root)
    _git(root, "branch", "-q", "-f", "other", "feature")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/b.py"), done.stdout


def test_git_settings_that_change_log_output_do_not_hide_a_commit(
    tmp_path: Path,
) -> None:
    """TC-45: `log.showRoot=false` hides a root commit's files and `log.diffMerges=combined` a clean merge's."""
    root = _repo(tmp_path)
    _git(root, "config", "log.showRoot", "false")
    _git(root, "config", "log.diffMerges", "combined")
    _branch_with(root, "feature", "src/b.py", "b = 3\n")
    _started(root)
    scratch = tmp_path / "scratch"
    _git(root, "worktree", "add", "-q", "-b", "merged", str(scratch))
    _git(scratch, "merge", "-q", "--no-ff", "-m", "merge", "feature")
    _git(root, "worktree", "remove", str(scratch))
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/b.py"), done.stdout
    _git(root, "branch", "-q", "-D", "merged")
    _started(root, "--force")
    _git(root, "switch", "-q", "--orphan", "fresh")
    _write(root, "src/z.py", "z = 1\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "a root commit")
    _git(root, "switch", "-q", "-f", "-")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/z.py"), done.stdout


def test_a_staged_move_into_an_allowed_folder_lists_the_old_path(
    tmp_path: Path,
) -> None:
    """TC-46: both paths of a rename count."""
    root = _started(_repo(tmp_path))
    _git(root, "mv", "src/a.py", ".ai/a.py")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


def test_a_commit_on_the_head_of_a_worktree_deleted_by_hand_is_seen(
    tmp_path: Path,
) -> None:
    """TC-47: only that worktree's detached HEAD holds the commit, and its folder is gone."""
    root = _started(_repo(tmp_path))
    scratch = tmp_path / "scratch"
    _git(root, "worktree", "add", "-q", "--detach", str(scratch))
    _write(scratch, "src/a.py", "a = 4\n")
    _git(scratch, "commit", "-q", "-am", "detached work")
    shutil.rmtree(scratch)
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


@pytest.mark.parametrize("name", ["tasks.py", ".aifile", ".specs-old/x.md"])
def test_an_allowed_prefix_needs_its_trailing_slash(tmp_path: Path, name: str) -> None:
    """TC-48: `tasks.py` is not under `tasks/`."""
    root = _started(_repo(tmp_path))
    _write(root, name, "x\n")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, name), done.stdout


def test_a_hand_edited_ref_value_is_refused_and_writes_nothing(tmp_path: Path) -> None:
    """TC-49: a value that is not an object id never reaches git as an option."""
    root = _started(_repo(tmp_path))
    body = json.loads(_record(root).read_text(encoding="utf-8"))
    target = tmp_path / "written-by-git.txt"
    first = next(iter(body["repos"][0]["refs"]))
    body["repos"][0]["refs"][first] = f"--output={target}"
    _record(root).write_text(json.dumps(body), encoding="utf-8")
    done = _check(root)
    assert done.returncode == 2, done.stdout
    assert not target.exists()


def test_a_workspace_entry_removed_since_the_start_is_an_offender(
    tmp_path: Path,
) -> None:
    """TC-50."""
    root = _repo(tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "CLAUDE.md").write_text("rules\n", encoding="utf-8")
    old = time.time() - 1000
    os.utime(workspace / "CLAUDE.md", (old, old))
    _started(root, "--workspace", str(workspace))
    (workspace / "CLAUDE.md").unlink()
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert any(line.endswith("CLAUDE.md (removed)") for line in _offenders(done))


def test_the_current_repository_is_recorded_whatever_repo_says(tmp_path: Path) -> None:
    """TC-51: `--repo` adds a repository; a plain folder inside one is refused."""
    first = _repo(tmp_path, "first")
    second = _repo(tmp_path, "second")
    _started(first, "--repo", str(second))
    _write(first, "src/a.py", "a = 5\n")
    assert _check(first).returncode == 1
    inside = first / "src"
    done = _start(first, "--repo", str(inside), "--force")
    assert done.returncode == 2, done


def test_a_bare_repository_needs_an_explicit_record_file(tmp_path: Path) -> None:
    """TC-52: the parent of its git folder is shared by every sibling."""
    root = _repo(tmp_path)
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    bare = tmp_path / "bare.git"
    _git(tmp_path, "clone", "-q", "--bare", str(root), str(bare))
    work = tmp_path / "work"
    _git(bare, "worktree", "add", "-q", str(work), branch)
    refused = _start(work)
    assert refused.returncode == 2, refused
    assert not (tmp_path / ".ai").exists()
    record = tmp_path / "chosen.json"
    accepted = _start(work, "--record", str(record))
    assert accepted.returncode == 0, accepted.stderr
    assert record.is_file()


def test_a_repository_that_is_not_in_the_record_cannot_be_measured(
    tmp_path: Path,
) -> None:
    """TC-53: a record is read from the repository that wrote it."""
    first = _started(_repo(tmp_path, "first"))
    second = _repo(tmp_path, "second")
    done = _run(second, "check", "--slug", _SLUG, "--record", str(_record(first)))
    _assert_contract(done)
    assert done.returncode == 2
    assert "not one of the record's repositories" in done.stdout


@pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])
def test_an_edit_that_git_is_told_not_to_show_is_not_light(
    tmp_path: Path, flag: str
) -> None:
    """TC-54."""
    root = _started(_repo(tmp_path))
    _git(root, "update-index", flag, "src/a.py")
    _write(root, "src/a.py", "a = 6\n")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


def test_a_record_with_a_bad_start_time_or_version_is_refused(tmp_path: Path) -> None:
    """TC-55: NaN, a time in the future and `true` for the version."""
    root = _started(_repo(tmp_path))
    good = json.loads(_record(root).read_text(encoding="utf-8"))
    bodies = [
        json.dumps({**good, "started_epoch": float("nan")}),
        json.dumps({**good, "started_epoch": time.time() + 10_000}),
        json.dumps({**good, "version": True}),
    ]
    for body, reason in zip(
        bodies, ("start time", "start time", "version"), strict=True
    ):
        _record(root).write_text(body, encoding="utf-8")
        done = _check(root)
        assert done.returncode == 2, (body[:60], done.stdout)
        assert reason in done.stdout, (body[:60], done.stdout)


def test_force_cannot_hide_a_change_but_replaces_a_clean_record(tmp_path: Path) -> None:
    """TC-56: a flag must not turn a full into a light."""
    root = _started(_repo(tmp_path))
    assert _start(root, "--force").returncode == 0
    _write(root, "src/a.py", "a = 7\n")
    refused = _start(root, "--force")
    assert refused.returncode == 2, refused
    assert "by hand" not in refused.stdout + refused.stderr, (
        "the refusal must not teach the bypass"
    )
    assert _check(root).returncode == 1
    _record(root).write_text("not json {", encoding="utf-8")
    assert _start(root, "--force").returncode == 0


@pytest.mark.parametrize("flags", [["--bogus"], []])
def test_an_argument_error_still_ends_with_a_weight_line(
    tmp_path: Path, flags: list[str]
) -> None:
    """TC-57: NFR-04 holds for a bad command line too."""
    root = _repo(tmp_path)
    done = _run(root, "check", *flags)
    _assert_contract(done)
    assert done.returncode == 2


@pytest.mark.parametrize("option", ["--slug", "--record"])
def test_an_option_given_twice_is_refused_by_name(tmp_path: Path, option: str) -> None:
    """argparse keeps the last value without a word: work done since the start was then light by the
    record of a task that began after it."""
    root = _repo(tmp_path)
    shared = [] if option == "--slug" else ["--slug", _SLUG]
    first, second, third = (
        [option, name if option == "--slug" else str(tmp_path / name)]
        for name in ("first", "second", "third")
    )
    assert _run(root, "start", *shared, *first).returncode == 0
    _write(root, "src/a.py", "a = 2\n")
    _git(root, "commit", "-q", "-a", "-m", "work")
    assert _run(root, "start", *shared, *second).returncode == 0
    assert _run(root, "check", *shared, *first).returncode == 1, (
        "control: work was done"
    )
    assert _run(root, "check", *shared, *second).returncode == 0, "control: none later"
    done = _run(root, "check", *shared, *first, *second)
    _assert_contract(done)
    said = f"{option} is given twice"
    assert done.returncode == 2 and said in done.stdout, done.stdout
    refused = _run(root, "start", *shared, *second, *third)
    assert refused.returncode == 2 and said in refused.stderr, refused
    assert _run(root, "check", *shared, *third).returncode == 2, "it recorded nothing"


def test_an_unborn_repository_can_start_and_is_light_until_it_changes(
    tmp_path: Path,
) -> None:
    """TC-58: HEAD is all zeros before the first commit."""
    root = tmp_path / "empty"
    root.mkdir()
    _git(root, "init", "-q")
    _started(root)
    assert _check(root).returncode == 0
    _write(root, "src/x.py", "x = 1\n")
    assert _check(root).returncode == 1


def test_a_renaming_commit_on_a_new_branch_lists_the_old_path(tmp_path: Path) -> None:
    """TC-59: only the commit listing sees a branch made after the start; renames must stay off."""
    root = _started(_repo(tmp_path))
    _git(root, "switch", "-q", "-c", "side")
    _git(root, "mv", "src/a.py", ".ai/a.py")
    _git(root, "commit", "-q", "-m", "move it")
    _git(root, "switch", "-q", "-")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


def test_a_commit_on_a_branch_deleted_before_the_check_is_seen(tmp_path: Path) -> None:
    """TC-60: only a reflog still names the commit; branch, tag, stash and worktree walks do not."""
    root = _started(_repo(tmp_path))
    _git(root, "switch", "-q", "-c", "short-lived")
    _write(root, "src/a.py", "a = 8\n")
    _git(root, "commit", "-q", "-am", "work")
    _git(root, "switch", "-q", "-")
    _git(root, "branch", "-q", "-D", "short-lived")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


_LONG_AGO = "2020-01-01T00:00:00Z"


def _git_dated_long_ago(root: Path, *args: str) -> None:
    """Run git with both commit dates set to before any task in these tests begins."""
    subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        check=True,
        capture_output=True,
        env={
            **os.environ,
            "GIT_COMMITTER_DATE": _LONG_AGO,
            "GIT_AUTHOR_DATE": _LONG_AGO,
        },
    )


def _old_unreferenced_commit(root: Path) -> str:
    """A commit on `src/a.py` dated long ago whose branch is deleted: only a reflog names it."""
    _git(root, "switch", "-q", "-c", "old-work")
    _write(root, "src/a.py", "a = 9\n")
    _git_dated_long_ago(root, "commit", "-q", "-am", "old work")
    sha = _git(root, "rev-parse", "HEAD").strip()
    _git(root, "switch", "-q", "-")
    _git(root, "branch", "-q", "-D", "old-work")
    return sha


def test_a_commit_on_a_branch_deleted_before_the_start_is_not_counted(
    tmp_path: Path,
) -> None:
    """TC-61: the reflog still names it, but it was made before the task began."""
    root = _repo(tmp_path)
    sha = _old_unreferenced_commit(root)
    assert sha in _git(root, "log", "--reflog", "--format=%H"), "the plant must show"
    root = _started(root)
    done = _check(root)
    assert done.returncode == 0, done.stdout


def test_a_branch_made_after_the_start_at_an_old_commit_is_counted(
    tmp_path: Path,
) -> None:
    """TC-62: no recorded tip held that commit and a reflog filter on the date would drop it."""
    root = _repo(tmp_path)
    sha = _old_unreferenced_commit(root)
    root = _started(root)
    assert _check(root).returncode == 0
    _git(root, "branch", "late", sha)
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


def test_a_stash_made_after_the_start_is_counted_whatever_its_date(
    tmp_path: Path,
) -> None:
    """TC-63: the stash is walked by its commit id, not through the date-filtered reflog."""
    root = _started(_repo(tmp_path))
    _write(root, "src/a.py", "a = 10\n")
    _git_dated_long_ago(root, "stash", "push", "-q")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


def test_a_commit_on_a_removed_worktree_head_is_counted_whatever_its_date(
    tmp_path: Path,
) -> None:
    """TC-64: a worktree folder deleted by hand is still a walk start, dated or not."""
    root = _started(_repo(tmp_path))
    scratch = tmp_path / "scratch"
    _git(root, "worktree", "add", "-q", "--detach", str(scratch))
    _write(scratch, "src/a.py", "a = 11\n")
    _git_dated_long_ago(scratch, "commit", "-q", "-am", "detached work")
    shutil.rmtree(scratch)
    done = _check(root)
    assert done.returncode == 1, done.stdout
    assert _listed(done, "src/a.py"), done.stdout


def test_commits_a_fetch_brings_in_are_not_the_tasks_work(tmp_path: Path) -> None:
    """TC-65: a remote-tracking ref's reflog is not read, so another person's push cannot turn a stop full."""
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    root = _repo(tmp_path)
    _git(root, "remote", "add", "origin", str(remote))
    _git(root, "push", "-q", "origin", "HEAD")
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(remote), str(other))
    _git(other, "config", "user.name", "teammate")
    _git(other, "config", "user.email", "teammate@example.invalid")
    root = _started(root)
    _write(other, "src/a.py", "a = 12\n")
    _git(other, "commit", "-q", "-am", "teammate work")
    _git(other, "push", "-q", "origin", "HEAD")
    _git(root, "fetch", "-q", "origin")
    fetched = _git(root, "log", "--reflog", "--format=%s", "--remotes", "^HEAD")
    assert "teammate work" in fetched, (
        "the plant must be visible to a walk of every reflog"
    )
    done = _check(root)
    assert done.returncode == 0, done.stdout


def _aged(clone: Path) -> Path:
    """The clone committed long ago, with no reflog entry: what a test does there is all that is new."""
    _git_dated_long_ago(clone, "commit", "-q", "--amend", "--no-edit")
    _git(clone, "reflog", "expire", "--expire=now", "--all")
    return clone


def _workspace(tmp_path: Path, *clones: str) -> Path:
    """A repository that git-ignores the folders its clones are in, each clone committed long ago."""
    root = _repo(tmp_path)
    with (root / ".git" / "info" / "exclude").open("a", encoding="utf-8") as stream:
        stream.write("/svc-*\n/services/\n")
    for rel in clones:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        _aged(_repo(root, rel))
    return root


def _named(done: subprocess.CompletedProcess[str]) -> list[str]:
    """The last part of each path the check names in a repository the record does not hold."""
    label = "changed since the start, in a repository the record does not hold: "
    lines = [line for line in _offenders(done) if line.startswith(label)]
    return [Path(line.removeprefix(label)).name for line in lines]


def _set_start(root: Path, epoch: float) -> None:
    """Move the recorded start, in place of waiting for a file to be older than it."""
    body = json.loads(_record(root).read_text(encoding="utf-8"))
    body["started_epoch"] = epoch
    _record(root).write_text(json.dumps(body), encoding="utf-8")


@pytest.mark.parametrize(
    ("rel", "change"),
    [
        ("svc-a", "edit"),
        ("services/svc-a", "commit"),
        ("svc-a", "delete"),
        ("svc-a", "hidden"),
        ("svc-a", "submodule"),
        ("svc-a", "stash"),
        ("svc-a", "orphan"),
    ],
)
def test_a_change_in_a_repository_the_record_does_not_hold_is_named(
    tmp_path: Path, rel: str, change: str
) -> None:
    """git at the root reports nothing about it, and a forgotten --repo must not read as light."""
    root = _workspace(tmp_path, rel, "svc-b")
    clone = root / rel
    if change == "submodule":
        add = ("submodule", "add", "-q", str(root / "svc-b"), "src/lib")
        _git(clone, "-c", "protocol.file.allow=always", *add)
        _git_dated_long_ago(clone, "commit", "-q", "-m", "lib")
    _started(root)
    assert _check(root).returncode == 0, "control: untouched clones are light"
    if change == "delete":
        (clone / "src" / "a.py").unlink()
    elif change == "submodule":
        _write(clone, "src/lib/src/a.py", "a = 2\n")
        _set_start(root, time.time() + 10)  # `src/lib`, which git lists, stays older
    else:
        if change == "hidden":
            _git(clone, "update-index", "--skip-worktree", "src/a.py")
        _write(clone, "src/a.py", "a = 2\n")
        if not _WINDOWS:
            os.utime(clone / "src" / "a.py", (0, 0))  # as a tool that keeps times does
    if change in ("commit", "orphan"):
        _git(clone, "commit", "-qam", "w")
    if change == "orphan":
        # An empty branch with no commit: git reads no HEAD reflog there.
        _git(clone, "checkout", "-q", "--orphan", "pages")
        _git(clone, "rm", "-rfq", ".")
        assert _git(clone, "status", "--porcelain") == "", "control: a clean tree"
    if change == "stash":  # by path, which writes no HEAD reflog entry
        _git(clone, "stash", "push", "-q", "--", "src/a.py")
        assert _git(clone, "status", "--porcelain") + _git(clone, "reflog") == ""
    assert _git(root, "status", "--porcelain") == "", "control: git here shows nothing"
    done = _check(root)
    assert (done.returncode, _named(done)) == (1, ["svc-a"]), done.stdout
    forced = _start(root, "--force")
    assert forced.returncode == 2, "a new start must not hide the change"


def test_what_changes_no_file_of_an_unrecorded_repository_is_light(
    tmp_path: Path,
) -> None:
    """A fetch, a file edited and restored, and its own `.ai/` are no offence there, and neither is
    a repository with no commit yet, or one switched to an empty branch before the start."""
    root = _workspace(tmp_path, "svc-a", "svc-old")
    _git(root, "init", "-q", "svc-new")
    _git(root / "svc-old", "checkout", "-q", "--orphan", "pages")
    _git(root / "svc-old", "rm", "-rfq", ".")
    os.utime(root / "svc-old" / ".git" / "logs" / "HEAD", (10**9, 10**9))
    clone = root / "svc-a"
    source = tmp_path / "source"
    _git(tmp_path, "clone", "-q", str(clone), str(source))
    _git(clone, "remote", "add", "origin", str(source))
    _started(root)
    _write(source, "src/a.py", "a = 9\n")
    _git(source, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "w")
    _git(clone, "fetch", "-q", "origin")
    for body in ("a = 2\n", "a = 1\n"):
        _write(clone, "src/a.py", body)
    _write(clone, ".ai/keep.md", "changed\n")
    done = _check(root)
    assert done.returncode == 0, done.stdout


def test_work_dirty_before_the_start_counts_only_when_it_changes_again(
    tmp_path: Path,
) -> None:
    """Another person's uncommitted work must not make every stop full. The start is 10 s after the
    file, then half a second after it, as on a file system that keeps whole seconds, where a change
    made just after the start reads as just before it."""
    root = _workspace(tmp_path, "svc-a")
    _write(root, "svc-a/src/a.py", "a = 2\n")
    if not _WINDOWS:
        (root / "svc-a" / "data").symlink_to(tmp_path)
    _started(root)
    written = (root / "svc-a" / "src" / "a.py").stat().st_ctime
    for moved, code in ((10, 0), (0.5, 1)):
        _set_start(root, written + moved)
        assert _check(root).returncode == code, moved


def test_an_unrecorded_repository_git_cannot_read_is_never_light(
    tmp_path: Path,
) -> None:
    """With no HEAD in it git climbs to the repository around it, which the record does hold."""
    root = _workspace(tmp_path, "svc-a")
    clone = root / "svc-a"
    _started(root)
    head = clone / ".git" / "HEAD"
    kept = head.read_bytes()
    head.unlink()
    inner = _git(clone, "rev-parse", "--show-toplevel").strip()
    assert Path(inner).resolve() == root.resolve(), "control: git climbs out of it"
    done = _check(root)
    assert done.returncode == 2, done.stdout
    assert len(done.stdout.splitlines()) == 1 and "svc-a" in done.stdout, done.stdout
    head.write_bytes(kept)
    _write(clone, "src/a.py", "a = 2\n")
    done = _check(root)
    assert done.returncode == 1 and len(done.stdout.splitlines()) == 2, done.stdout


def test_a_change_in_a_repository_of_a_recorded_workspace_folder_is_named(
    tmp_path: Path,
) -> None:
    """The folder is no repository, so nothing there reports a service that `start` was not given."""
    parent = tmp_path / "parent"
    parent.mkdir()
    for name in ("svc-a", "svc-b", ".specs"):
        _aged(_repo(parent, name))
    root = _started(parent / "svc-a", "--workspace", str(parent))
    _write(parent, ".specs/src/a.py", "a = 2\n")
    done = _check(root)
    assert done.returncode == 0, f"control: only `.specs` changed: {done.stdout}"
    _write(parent, "svc-b/src/a.py", "a = 2\n")
    done = _check(root)
    assert (done.returncode, _named(done)) == (1, ["svc-b"]), done.stdout


@pytest.mark.parametrize("kept_elsewhere", [False, True])
def test_a_repository_set_bare_over_its_files_is_never_light(
    tmp_path: Path, kept_elsewhere: bool
) -> None:
    """git lists it as bare and reports none of its files; when its git folder is kept elsewhere,
    git lists that folder. Two layouts are bare on purpose: a bare clone in `.git`, and a clone
    whose files were removed, which keeps its index; both have their files in a worktree."""
    root = _workspace(tmp_path, "svc-a", "svc-old")
    _git(root, "clone", "-q", "--bare", "svc-a", "svc-hub/.git")
    _git(root / "svc-old", "config", "core.bare", "true")
    for name in ("src", ".ai"):
        shutil.rmtree(root / "svc-old" / name)
    for name in ("svc-hub", "svc-old"):
        _git_dated_long_ago(root / name, "worktree", "add", "-q", "main", "-b", "wt")
    if kept_elsewhere:
        shutil.move(root / "svc-a" / ".git", tmp_path / "kept")
        _write(root, "svc-a/.git", f"gitdir: {(tmp_path / 'kept').as_posix()}\n")
    _started(root)
    done = _check(root)
    assert done.returncode == 0, f"control: bare on purpose: {done.stdout}"
    _write(root, "svc-a/src/a.py", "a = 2\n")
    _git(root / "svc-a", "config", "core.bare", "true")
    done = _check(root)
    assert done.returncode == 2, done.stdout
    assert "svc-a" in done.stdout and "core.bare" in done.stdout, done.stdout


def test_a_folder_set_bare_over_its_files_is_not_light_from_its_linked_worktree(
    tmp_path: Path,
) -> None:
    """Reached there, as the task's own repository or as a service of a workspace, the main folder
    is a bare entry of git's list, and its files are in no worktree git names. The controls are bare
    on purpose; `dot` keeps its git folder in `.bare`, with an index that names a file `config`."""
    root = _workspace(tmp_path)
    main, old, dot = (_repo(tmp_path, name) for name in ("main", "old", "dot"))
    _write(dot, "config", "a tracked file\n")
    _git(dot, "add", "config")
    for folder in (main, old, dot):
        _aged(folder)
    _git(tmp_path, "clone", "-q", "--bare", "main", "hub/.git")
    for folder in (old, dot):
        _git(folder, "config", "core.bare", "true")
        for name in ("src", ".ai"):
            shutil.rmtree(folder / name)
    (dot / "config").unlink()
    (dot / ".git").rename(dot / ".bare")
    _write(dot, ".git", "gitdir: ./.bare\n")
    for folder in (main, old, dot, tmp_path / "hub"):
        place = str(root / f"svc-{folder.name}")
        _git_dated_long_ago(folder, "worktree", "add", "-q", place, "-b", "wt")
    for folder in (root / "svc-old", root / "svc-hub", root):
        done = _check(_started(folder))
        assert done.returncode == 0, f"control: bare on purpose: {done.stdout}"
    _git(main, "config", "core.bare", "true")
    _write(main, "src/a.py", "a = 2\n")
    done = _check(root)
    assert done.returncode == 2, done.stdout
    said = "core.bare is set over checked-out files in "
    assert Path(done.stdout.strip().partition(said)[2]).name == "main", done.stdout
    refused = _start(root / "svc-main")
    assert refused.returncode == 2 and said in refused.stderr, refused
    assert not _record(main).exists(), "a start that cannot see them records nothing"


def _bare_around(root: Path, inner: str, tracked: str) -> Path:
    """A repository bare on purpose that kept its index, its one worktree in the folder `inner`."""
    hub = _repo(root, "svc-hub")
    _write(hub, tracked, "a = 1\n")
    _git(hub, "add", tracked)
    _aged(hub)
    _git(hub, "config", "core.bare", "true")
    (hub / tracked).unlink()
    for name in ("src", ".ai"):
        shutil.rmtree(hub / name)
    _git_dated_long_ago(hub, "worktree", "add", "-q", inner, "-b", "wt")
    return hub


@pytest.mark.parametrize(
    ("inner", "tracked", "filled"),
    [
        ("src", "a.py", "src/a.py"),
        ("SRC", "a.py", "src/a.py"),
        ("main", "main", "main"),
        ("fix/login", "fix", "fix"),
    ],
)
def test_a_worktree_inside_a_bare_folder_is_not_taken_for_its_files(
    tmp_path: Path, inner: str, tracked: str, filled: str
) -> None:
    """Named like a tracked folder and holding a file of the same name, in any letter case where the
    disk ignores it, or named like a tracked file or below one, as a branch name with a slash is,
    the worktree fills a place the index of the bare folder names. It is judged as a worktree; a file
    of the bare folder beside it still cannot be measured."""
    root = _workspace(tmp_path)
    hub = _bare_around(root, inner, tracked)
    apart = inner == "SRC" and not (hub / "src").exists()  # letter case counts here
    assert apart or os.path.lexists(hub / filled), "control: the place is filled"
    for folder in (hub / inner, root):
        done = _check(_started(folder))
        assert done.returncode == 0, done.stdout
    _write(hub / inner, "src/a.py", "a = 2\n")
    done = _check(root)
    assert (done.returncode, _named(done)) == (1, [Path(inner).name]), done.stdout
    _write(hub, ".ai/keep.md", "keep\n")
    done = _check(root)
    assert done.returncode == 2 and "core.bare is set over" in done.stdout, done.stdout


@pytest.mark.parametrize("locked", [False, True])
def test_a_folder_that_is_no_worktree_any_more_does_not_cover_files_of_a_bare_one(
    tmp_path: Path, locked: bool
) -> None:
    """git still lists it, but with its `.git` gone nothing reports the files in it. A locked one is
    not marked prunable, and git cannot read it."""
    root = _workspace(tmp_path)
    hub = _bare_around(root, "src", "a.py")
    _started(root)
    if locked:
        _git(hub, "worktree", "lock", "src")
    (hub / "src" / ".git").unlink()
    done = _check(root)
    assert done.returncode == 2, done.stdout
    assert locked or "core.bare is set over" in done.stdout, done.stdout


def test_a_folder_in_place_of_a_file_of_a_bare_one_counts_by_the_files_in_it(
    tmp_path: Path,
) -> None:
    """`git worktree remove` leaves the folder around the worktree, which is no checked-out file. A
    worktree there excuses only itself: one beside it that lost its `.git` is reported by nothing."""
    root = _workspace(tmp_path)
    hub = _bare_around(root, "fix/login", "fix")
    for name in ("fix/old", "other"):
        _git_dated_long_ago(hub, "worktree", "add", "-q", name, "-b", Path(name).name)
    _started(root)
    (hub / "fix" / "old" / ".git").unlink()
    done = _check(root)
    assert done.returncode == 2 and "core.bare is set over" in done.stdout, done.stdout
    shutil.rmtree(hub / "fix" / "old")
    _git(hub, "worktree", "remove", "fix/login")
    assert os.listdir(hub / "fix") == [], "control: the empty folder stays"
    done = _check(root)
    assert done.returncode == 0, done.stdout
    if not _WINDOWS:  # a link to a folder can be a tracked file itself
        (hub / "fix").rmdir()
        (hub / "fix").symlink_to("other")
        assert _check(root).returncode == 2


def test_a_worktree_around_a_bare_folder_does_not_cover_its_files(
    tmp_path: Path,
) -> None:
    """The worktree holds the folder, so every file there is inside a worktree, and none is its own."""
    main, outer = _repo(tmp_path, "main"), tmp_path / "outer"
    _git(main, "worktree", "add", "-q", str(outer), "-b", "wt")
    shutil.move(main, outer / "main")
    _git(outer / "main", "worktree", "repair", str(outer))
    assert _start(outer).returncode == 0, "control: the moved repository can be read"
    _git(outer / "main", "config", "core.bare", "true")
    refused = _start(outer, "--force")
    said = "core.bare is set over checked-out files"
    assert refused.returncode == 2 and said in refused.stderr, refused


@pytest.mark.skipif(sys.platform != "linux", reason="the system refuses such a name")
def test_a_repository_in_a_folder_whose_name_is_not_utf8_is_named(
    tmp_path: Path,
) -> None:
    """The name must lead back to the folder, or the folder is passed over without a word."""
    root = _workspace(tmp_path)
    clone = _aged(_repo(root, os.fsdecode(b"svc-\xe9")))
    _started(root)
    assert _check(root).returncode == 0, "control: an untouched clone is light"
    _write(clone, "src/a.py", "a = 2\n")
    done = _check(root)
    assert (done.returncode, len(_named(done))) == (1, 1), done.stdout


def test_every_worktree_of_an_unrecorded_repository_is_judged(tmp_path: Path) -> None:
    """One elsewhere, one beside a bare repository, one behind a link, one in a linked worktree's
    ignored folder, and two whose git folder is kept elsewhere, one as `.git`. Not named: a worktree
    whose folder is gone, one of a recorded repository, and a scratch clone in an allowed folder."""
    clones = (
        "svc-a",
        "svc-kept",
        "svc-dot",
        "svc-in",
        "svc-out",
        "svc-link",
        ".ai/tmp/scratch",
    )
    root = _workspace(tmp_path, *clones)
    for name in ("far", "gone"):
        place = str(tmp_path / name)
        _git_dated_long_ago(root / "svc-a", "worktree", "add", "-q", place, "-b", name)
    shutil.rmtree(tmp_path / "gone")
    (tmp_path / "dot").mkdir()
    for name, kept in (("svc-kept", "kept"), ("svc-dot", "dot/.git")):
        shutil.move(root / name / ".git", tmp_path / kept)
        _write(root, f"{name}/.git", f"gitdir: {(tmp_path / kept).as_posix()}\n")
    if not _WINDOWS:
        shutil.move(root / "svc-link", tmp_path / "svc-link")
        (root / "svc-link").symlink_to(tmp_path / "svc-link")
    _git(root, "clone", "-q", "--bare", "svc-a", "svc-bare/.bare")
    _write(root, "svc-bare/.git", "gitdir: ./.bare\n")
    _git_dated_long_ago(root / "svc-bare", "worktree", "add", "-q", "main", "far")
    _git(root, "worktree", "add", "-q", "svc-own", "-b", "own")
    _git(root, "worktree", "add", "-q", str(tmp_path / "wt"), "-b", "wt")
    shutil.move(root / "svc-in", tmp_path / "wt" / "svc-in")
    shutil.move(root / "svc-out", tmp_path / "out")
    tree = ("worktree", "add", "-q", str(root / "svc-tree"), "-b", "tree")
    _git_dated_long_ago(tmp_path / "out", *tree)
    _started(root)
    _write(root, ".ai/tmp/scratch/src/a.py", "a = 2\n")
    assert _check(root).returncode == 0
    changed = ("svc-kept", "svc-dot", "svc-link", "svc-bare/main")
    outside = (tmp_path / "far", tmp_path / "out", tmp_path / "wt" / "svc-in")
    for folder in (*outside, *(root / name for name in changed)):
        _write(folder, "src/a.py", "a = 2\n")
    done = _check(root)
    assert done.returncode == 1, done.stdout
    want = ["far", "main", "out", "svc-dot", "svc-in", "svc-kept", "svc-link"]
    assert sorted(_named(done)) == want, done.stdout


@pytest.mark.parametrize("name", ["GIT_DIR", "GIT_INDEX_FILE"])
def test_a_repository_the_environment_names_hides_no_other(
    tmp_path: Path, name: str
) -> None:
    """A hook sets them: git then reads one repository, or one index, in whatever folder. The two
    hold different files, so through the other one's index a service cannot be read."""
    root = _workspace(tmp_path, "svc-a")
    for folder, rel in ((root, "docs/w.md"), (root / "svc-a", "lib/s.py")):
        _write(folder, rel, f"{rel}\n" * 20)
        _git(folder, "add", rel)
        _git_dated_long_ago(folder, "commit", "-q", "-m", rel)
    _git(root / "svc-a", "reflog", "expire", "--expire=now", "--all")
    _started(root)
    pointed = root / ".git" if name == "GIT_DIR" else root / ".git" / "index"
    env = {**os.environ, name: str(pointed)}
    clean = _run(root, "check", "--slug", _SLUG, env=env)
    assert clean.returncode == 0, clean.stdout
    _write(root, "svc-a/src/a.py", "a = 2\n")
    done = _run(root, "check", "--slug", _SLUG, env=env)
    assert (done.returncode, _named(done)) == (1, ["svc-a"]), done.stdout


@pytest.mark.parametrize(
    ("file", "said"),
    [
        (None, "usb is not there"),
        ("drive", "usb is not there"),
        ("drive/usb", "usb is not a folder"),
    ],
)
def test_a_locked_worktree_that_is_not_there_is_named(
    tmp_path: Path, file: str | None, said: str
) -> None:
    """On a drive that is not attached: the reason must not send the reader to git. A start in a
    missing folder raises FileNotFoundError on POSIX and NotADirectoryError on Windows; a file in the
    drive's place stands in for Windows, since POSIX raises the second error there."""
    root = _workspace(tmp_path, "svc-a")
    usb = tmp_path / "drive" / "usb"
    _git(root / "svc-a", "worktree", "add", "-q", "--lock", str(usb))
    shutil.rmtree(tmp_path / "drive")
    if file is not None:
        _write(tmp_path, file, "")
    done = _check(_started(root))
    assert done.returncode == 2 and said in done.stdout, done.stdout


def test_a_check_writes_nothing_into_an_unrecorded_repository(tmp_path: Path) -> None:
    """A plain `git status` there rewrites a stale index, and starts a file-system monitor that
    writes into the git folder when the repository's settings ask for one."""
    root = _started(_workspace(tmp_path, "svc-a"))
    clone = root / "svc-a"
    _git(clone, "config", "core.fsmonitor", "true")
    os.utime(clone / "src" / "a.py")

    def held() -> dict[str, tuple[int, int]]:
        return {
            str(path): (path.lstat().st_mtime_ns, path.lstat().st_ino)
            for path in (clone / ".git").rglob("*")
        }

    before = held()
    assert _check(root).returncode == 0
    assert held() == before
    _git(clone, "-c", "core.fsmonitor=", "status")
    assert held() != before, "control: a plain status rewrites the index"


def test_an_ignored_folder_closed_to_the_user_does_not_stop_the_check(
    tmp_path: Path,
) -> None:
    """A database's data folder is one: nothing the task did can be in it."""
    if _WINDOWS or os.geteuid() == 0:
        pytest.skip("the folder cannot be closed to this user")
    root = _started(_workspace(tmp_path))
    closed = root / "services"
    closed.mkdir(mode=0)
    try:
        assert _check(root).returncode == 0
    finally:
        closed.chmod(0o755)


# --- the size limit at the close ----------------------------------------------------------------

_EFFORT_WEIGHTS = _SCRIPT.parents[1] / "references" / "effort-weights.md"
_LIMIT_TEXT = re.compile(r"\b(\d+) (?:or more changed lines|lines on)\b")


def _script_limit() -> int:
    """`SIZE_LIMIT` of the script, read from its source: the test runs no kit code."""
    tree = ast.parse(_SCRIPT.read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and [getattr(target, "id", None) for target in node.targets]
            == ["SIZE_LIMIT"]
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, int)
        ):
            return node.value.value
    raise AssertionError("SIZE_LIMIT not found")


def _text_limits(text: str) -> list[int]:
    return [int(found) for found in _LIMIT_TEXT.findall(text)]


def test_tc12_the_limit_of_the_texts_is_the_limit_of_the_script() -> None:
    limits = _text_limits(_EFFORT_WEIGHTS.read_text(encoding="utf-8"))
    assert len(limits) >= 2, limits  # section 2 and section 3 each name it
    assert set(limits) == {_script_limit()}, limits


def test_tc12_a_moved_limit_is_reported() -> None:
    text = _EFFORT_WEIGHTS.read_text(encoding="utf-8")
    assert "from 300 lines on" in text
    moved = text.replace("from 300 lines on", "from 250 lines on", 1)
    assert set(_text_limits(moved)) != {_script_limit()}
    assert 250 in _text_limits(moved)


# --- the lines of a file that git shows as binary --------------------------------------------------


def _numbers(count: int, times: int = 1) -> str:
    return "".join(f"v{n} = {n * times}\n" for n in range(count))


def _committed(root: Path) -> str:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "work")
    return _git(root, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize("tip", [None, "HEAD"])
def test_a_file_that_the_change_itself_marks_as_binary_counts_its_lines(
    tmp_path: Path, tip: str | None
) -> None:
    """One line of `.gitattributes` made 400 new lines of code a change of none."""
    root, base = _seeded(tmp_path)
    weight = _weight_module()
    _write(root, ".gitattributes", "src/big.py binary\n")
    _write(root, "src/big.py", _numbers(400))
    _committed(root)
    shown = _git(root, "diff", "--numstat", base, "HEAD").splitlines()
    assert "-\t-\tsrc/big.py" in shown, "the control: git counts nothing there"
    size = weight.measure(root, base, [], tip)
    assert (size.lines, size.top, size.top_lines) == (401, "src/big.py", 400)
    without_the_mark = weight.measure(root, base, [":(literal)src"], tip)
    assert without_the_mark.lines == 400, "the task paths need not name the mark"


def test_such_a_file_counts_before_it_is_committed_too(tmp_path: Path) -> None:
    root, base = _seeded(tmp_path)
    _write(root, ".gitattributes", "src/a.py binary\n")
    _write(root, "src/a.py", "a = 1\n" + _numbers(150))
    assert _weight_module().measure(root, base, []).lines == 151


@pytest.mark.parametrize("tip", [None, "HEAD"])
def test_a_file_marked_before_a_picture_and_wide_text_count_no_line(
    tmp_path: Path, tip: str | None
) -> None:
    """The mark that stood before is the project's word: a generated file written anew would owe the
    full closing review each time."""
    root, _ = _seeded(tmp_path)
    _write(root, ".gitattributes", "*.gen.ts binary\n")
    _write(root, "src/api.gen.ts", _numbers(600))
    base = _committed(root)
    _write(root, "src/api.gen.ts", _numbers(600, 2))
    (root / "src" / "a.png").write_bytes(b"\x89PNG\0\0" + b"\n" * 400)
    (root / "src" / "wide.py").write_bytes((_numbers(200)).encode("utf-16"))
    _write(root, "src/a.py", "a = 2\n")
    _committed(root)
    size = _weight_module().measure(root, base, [], tip)
    assert (size.lines, size.top) == (2, "src/a.py")
    assert "src/api.gen.ts" in size.tried, "the reader's list still sees its name"


def test_a_file_whose_mark_the_change_takes_away_counts_its_lines(
    tmp_path: Path,
) -> None:
    """Beside a picture, for which git is asked again by the marks of the base."""
    root, _ = _seeded(tmp_path)
    _write(root, ".gitattributes", "src/big.py binary\n")
    _write(root, "src/big.py", _numbers(200))
    base = _committed(root)
    (root / ".gitattributes").unlink()
    _write(root, "src/big.py", _numbers(200, 2))
    (root / "src" / "a.png").write_bytes(b"\x89PNG\0\0")
    _committed(root)
    # `v0 = 0` is the same in both; the mark's own line went.
    assert _weight_module().measure(root, base, []).lines == 2 * 199 + 1


def test_many_pictures_cost_git_one_question_more(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git is started once for all of them: one start a picture would be minutes on a slow computer."""
    root, base = _seeded(tmp_path)
    weight = _weight_module()
    starts: list[int] = []
    for count in (0, 1, 20):
        for n in range(count):
            (root / f"{n}.png").write_bytes(b"\x89PNG\0\0")
        _write(root, "src/a.py", f"a = {count}\n")
        _committed(root)
        trace = tmp_path / f"trace-{count}.json"
        monkeypatch.setenv("GIT_TRACE2_EVENT", str(trace))
        weight.measure(root, base, [])
        monkeypatch.delenv("GIT_TRACE2_EVENT")
        starts.append(trace.read_text(encoding="utf-8").count('"event":"start"'))
    none, one, many = starts
    assert none > 0 and (one, many) == (none + 1, none + 1), starts


# --- who gets a second reader -------------------------------------------------------------------
# The list of "The fresh reader", as far as a name or the size shows it (TC-19, TC-40): one planted
# path for each word, and names that look alike and are none.


def _weight_module() -> ModuleType:
    """The script loaded from its path as a module of its own, as it runs."""
    name = "review_weight_reader_copy"
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_SIGN_IN = "sign-in or permissions"
_AGENTS = "text that agents follow"
_STARTS = "what starts by itself"
_CHECKS = "settings of a check"
_KINDS = [
    *(
        (f"src/{word}/a.py", _SIGN_IN)
        for word in (
            "auth",
            "auth2",
            "oauth",
            "oauth2",
            "authn",
            "authz",
            "authentication",
            "authorization",
            "login",
            "logout",
            "signin",
            "signup",
            "signout",
            "signon",
            "password",
            "passwords",
            "passkey",
            "passkeys",
            "jwt",
            "sso",
            "permission",
            "permissions",
            "role",
            "roles",
            "log-in",
            "sign_in",
        )
    ),
    ("api/AuthController.cs", _SIGN_IN),
    ("web/LoginPage.tsx", _SIGN_IN),
    ("api/SSOLogin.cs", _SIGN_IN),
    ("src/password_reset.py", _SIGN_IN),
    ("api/OAuth2Client.cs", _SIGN_IN),
    ("src/user.auth.ts", _SIGN_IN),
    ("web/app.payments.ts", "money"),
    (".env.example", "secrets"),
    ("config/credentials.py", "secrets"),
    ("src/my_secret_store.py", "secrets"),
    *(
        (f"src/{word}/a.py", "money")
        for word in (
            "payment",
            "payments",
            "billing",
            "invoice",
            "invoices",
            "checkout",
        )
    ),
    ("scripts/delete_users.py", "deletion"),
    ("tools/purge-cache.sh", "deletion"),
    ("db/delete_old.sql", "deletion"),
    ("db/migrate/1.sql", "a change of already stored data"),
    ("app/migrations/0002_names.py", "a change of already stored data"),
    ("alembic/versions/a1.py", "a change of already stored data"),
    ("scripts/migrate_names.py", "a change of already stored data"),
    ("AGENTS.md", _AGENTS),
    ("CLAUDE.md", _AGENTS),
    ("x/skills/y/SKILL.md", _AGENTS),
    ("x/skills/y/page.md", _AGENTS),
    (".claude/rules/a.md", _AGENTS),
    (".ai/review-rules.md", _AGENTS),
    (".ai/templates/spec.md", _AGENTS),
    ("hooks/a.py", "hooks"),
    (".githooks/pre-push", "hooks"),
    (".husky/pre-commit", "hooks"),
    ("hooks.json", "hooks"),
    (".pre-commit-config.yaml", "hooks"),
    (".claude/settings.json", "hooks"),
    (".claude/settings.local.json", "hooks"),
    (".github/workflows/a.yml", "pipeline and deploy"),
    ("Dockerfile", "pipeline and deploy"),
    ("docker-compose.dev.yml", "pipeline and deploy"),
    ("cloudbuild-production.yaml", "pipeline and deploy"),
    (".gitlab-ci.yml", "pipeline and deploy"),
    ("Jenkinsfile", "pipeline and deploy"),
    ("deploy/run.sh", "pipeline and deploy"),
    ("infra/a.tf", "pipeline and deploy"),
    ("terraform/main.tf", "pipeline and deploy"),
    ("k8s/app.yaml", "pipeline and deploy"),
    ("helm/values.yaml", "pipeline and deploy"),
    ("package.json", "dependency files"),
    ("pyproject.toml", "dependency files"),
    ("requirements-dev.txt", "dependency files"),
    ("go.mod", "dependency files"),
    ("Cargo.toml", "dependency files"),
    ("api/Api.csproj", "dependency files"),
    ("uv.lock", "dependency files"),
    ("package-lock.json", "dependency files"),
    # Other languages and tools (the same kinds, more names)
    ("internal/authorize.go", _SIGN_IN),
    ("web/authenticate.ts", _SIGN_IN),
    ("src/pricing.py", "money"),
    ("AGENTS.override.md", _AGENTS),
    ("CLAUDE.local.md", _AGENTS),
    ("compose.yaml", "pipeline and deploy"),
    ("Dockerfile.prod", "pipeline and deploy"),
    (".circleci/config.yml", "pipeline and deploy"),
    ("azure-pipelines.yml", "pipeline and deploy"),
    ("main.tf", "pipeline and deploy"),
    ("pom.xml", "dependency files"),
    ("build.gradle.kts", "dependency files"),
    ("composer.json", "dependency files"),
    ("Gemfile", "dependency files"),
    ("Gemfile.lock", "dependency files"),
    ("Pipfile", "dependency files"),
    ("setup.py", "dependency files"),
    ("requirements/base.txt", "dependency files"),
    ("bun.lockb", "dependency files"),
    # What decides what a check sees, and what starts something by itself
    *(
        (path, _CHECKS)
        for path in (
            "conftest.py",
            "tests/conftest.py",
            "app/tests/unit/conftest.py",
            "pytest.ini",
            ".pytest.ini",
            "pytest.toml",
            ".pytest.toml",
            "tox.ini",
            ".coveragerc",
            "jest.config.js",
            "vitest.config.ts",
            "web/playwright.e2e.config.ts",
            "ruff.toml",
            ".ruff.toml",
            "mypy.ini",
            ".mypy.ini",
            "tsconfig.json",
            "web/tsconfig.build.json",
            ".eslintrc",
            ".eslintrc.json",
            ".eslintignore",
            "eslint.config.js",
            ".golangci.yml",
            ".golangci.yaml",
            ".golangci.toml",
            ".golangci.json",
            ".semgrepignore",
            ".gitleaksignore",
            ".trivyignore",
            ".gitattributes",
            "src/.gitattributes",
        )
    ),
    *(
        (path, _STARTS)
        for path in (
            ".mcp.json",
            ".codex/config.toml",
            ".cursor/mcp.json",
            ".vscode/mcp.json",
            ".vscode/tasks.json",
            ".gemini/settings.json",
            # a link, or a repository of its own
            ".claude",
            ".codex",
            ".cursor",
            ".gemini",
            ".vscode",
        )
    ),
    ("REVIEW.md", _AGENTS),
    ("docs/REVIEW.md", _AGENTS),
    ("GEMINI.md", _AGENTS),
    (".coderabbit.yaml", _AGENTS),
    (".cursorrules", _AGENTS),
    (".cursor/rules/a.mdc", _AGENTS),
    (".cursor/BUGBOT.md", _AGENTS),
    (".gitlab-ci.yaml", "pipeline and deploy"),
    (".gitlab/ci/build.yml", "pipeline and deploy"),
    ("azure-pipelines/build.yml", "pipeline and deploy"),
    (".azure-pipelines/build.yml", "pipeline and deploy"),
    ("Jenkinsfile.release", "pipeline and deploy"),
    ("deploy.sh", "pipeline and deploy"),
    ("scripts/deploy-all.ps1", "pipeline and deploy"),
    ("scripts/deploy.bash", "pipeline and deploy"),
    ("serverless.yml", "pipeline and deploy"),
    ("serverless.yaml", "pipeline and deploy"),
    ("fly.toml", "pipeline and deploy"),
    *(
        (path, "dependency files")
        for path in (
            ".npmrc",
            "pnpm-workspace.yaml",
            ".yarnrc.yml",
            "bunfig.toml",
            "uv.toml",
            "pip.conf",
            "renovate.json",
        )
    ),
    ("db/changelog/001.sql", "a change of already stored data"),
    ("src/authorship.py", None),
    ("src/composer.py", None),
    ("docs/compose.md", None),
    ("authors.md", None),
    ("rolesheet.css", None),
    ("hooks/useCart.ts", None),
    ("token_count.py", None),
    ("src/session.py", None),
    ("src/labels.py", None),
    ("docs/setup.md", None),
    ("CHANGELOG.md", None),
    ("src/conftest_helper.py", None),
    ("src/tsconfig.py", None),
    ("docs/review.md", None),
    ("docs/REVIEW-notes.md", None),
    ("docs/changelog/a.md", None),
    (".vscode/settings.json", None),
    ("config/tasks.json", None),
    ("src/deploy.py", None),
    (".gitlab/merge_request_templates/a.md", None),
    # A page or a picture beside the migrations changes no data.
    ("app/migrations/README.md", None),
    ("db/migrate/schema.png", None),
    ("db/migrate/plan.rst", None),
    ("db/migrate/schema.SVG", None),
    ("app/migrations/CLAUDE.md", _AGENTS),
]


@pytest.mark.parametrize(("path", "kind"), _KINDS)
def test_tc19_each_word_of_the_list_names_its_kind(path: str, kind: str | None) -> None:
    assert _weight_module().reader_kind(path) == kind


def test_tc19_the_first_kind_of_the_list_is_the_one_named() -> None:
    weight = _weight_module()
    found = [
        ("hooks", "hooks/a.py"),
        (_SIGN_IN, "src/login.py"),
        ("hooks", "a/hooks.json"),
    ]
    assert weight.owed_reason(found, 1, False) == f"{_SIGN_IN}: src/login.py"
    assert weight.owed_reason(
        [("hooks", "b/hooks.json"), ("hooks", "a/hooks.json")], 1, False
    ) == ("hooks: a/hooks.json")


@pytest.mark.parametrize(
    ("lines", "tests_only", "owed"),
    [
        (100, False, None),
        (101, False, "101 lines"),
        (1, True, "only tests"),
        (0, False, None),
    ],
)
def test_tc02_tc19_the_lines_from_101_and_only_tests_owe_a_reader(
    lines: int, tests_only: bool, owed: str | None
) -> None:
    assert _weight_module().owed_reason([], lines, tests_only) == owed


def _seeded(tmp_path: Path) -> tuple[Path, str]:
    root = _repo(tmp_path)
    _write(root, "pyproject.toml", '[project]\nname = "demo"\nversion = "1.0.0"\n')
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "seed")
    return root, _git(root, "rev-parse", "HEAD").strip()


def test_tc19_a_test_and_a_version_line_are_not_tried(tmp_path: Path) -> None:
    root, base = _seeded(tmp_path)
    weight = _weight_module()
    _write(root, "tests/test_login.py", "x = 1\n")
    _write(
        root,
        "pyproject.toml",
        '[project]\nname = "demo"\nversion = "1.0.1"\n',
    )
    size = weight.measure(root, base, [])
    assert (size.tests, size.tried, weight.reader_kinds(size)) == (True, [], [])
    _write(root, "hooks/a.py", "x = 1\n")  # counted or not, a changed path is tried
    _write(root, "uv.lock", "lock\n")
    size = weight.measure(root, base, [])
    assert sorted(weight.reader_kinds(size)) == [
        ("dependency files", "uv.lock"),
        ("hooks", "hooks/a.py"),
    ]
    assert sorted(size.paths) == [
        "hooks/a.py",
        "pyproject.toml",
        "tests/test_login.py",
        "uv.lock",
    ]


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("docker-compose.test.yml", "pipeline and deploy"),
        ("requirements_test.txt", "dependency files"),
        (".env.test.local", "secrets"),
        (".github/workflows/unit_test.yml", "pipeline and deploy"),
        ("cloudbuild.test.yaml", "pipeline and deploy"),
        ("helm/values.test.yaml", "pipeline and deploy"),
        ("db/migrate/fixtures/seed.sql", "a change of already stored data"),
        ("db/changelog/fixtures/seed.sql", "a change of already stored data"),
        ("db/migrate/fixtures/schema.md", None),
        (".githooks/pre_push_test.sh", "hooks"),
        ("fixtures/app/.npmrc", "dependency files"),
        # A check's settings, also where the name or a folder says something else; test data is none.
        ("web/tsconfig.spec.json", _CHECKS),
        ("integration_tests/conftest.py", _CHECKS),
        ("app/tests/migrations/conftest.py", _CHECKS),
        ("tests/hooks/conftest.py", _CHECKS),
        ("fixtures/app/tsconfig.json", None),
        ("fixtures/app/tsconfig.spec.json", None),
        ("fixtures/app/conftest.py", None),
        ("testdata/conftest.py", None),
        ("x/skills/y/scripts/fixtures/page.md", None),
        ("fixtures/AGENTS.md", None),
        ("src/auth.test.ts", None),
        ("src/test_payments.py", None),
        ("scripts/test_delete_users.py", None),
        ("scripts/test_migrate_names.py", None),
        ("src/credentials.spec.ts", None),
    ],
)
def test_tc19_a_test_file_is_tried_on_its_place_and_role_only(
    path: str, kind: str | None
) -> None:
    assert _weight_module().reader_kind(path) == kind


def test_tc40_a_test_file_in_a_prompt_folder_is_text_that_agents_follow() -> None:
    weight = _weight_module()
    assert weight.reader_kind("prompts/test_system.md", ["prompts"]) == _AGENTS
    assert weight.reader_kind("prompts/test_system.md") is None


def test_tc19_a_test_outside_a_test_folder_is_tried_and_one_inside_is_not(
    tmp_path: Path,
) -> None:
    root, base = _seeded(tmp_path)
    weight = _weight_module()
    _write(root, "docker-compose.test.yml", "x: 1\n")
    _write(root, "tests/fixtures/hooks/a.py", "x = 1\n")
    untracked = weight.measure(root, base, [])
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "work")
    committed = weight.measure(root, base, [], "HEAD")
    for size in (untracked, committed):
        assert (size.tests, size.changed, size.tried) == (
            True,
            False,
            ["docker-compose.test.yml"],
        )
        assert weight.reader_kinds(size) == [
            ("pipeline and deploy", "docker-compose.test.yml")
        ]


def test_a_conftest_is_tried_in_a_test_folder_too_and_its_lines_do_not_count(
    tmp_path: Path,
) -> None:
    """It decides which tests run. A test beside it, and a test's data of the same name, stay untried."""
    root, base = _seeded(tmp_path)
    weight = _weight_module()
    for name in (
        "tests/conftest.py",
        "tests/test_export.py",
        "tests/fixtures/hooks/conftest.py",
        "tests/fixtures/app/tsconfig.json",
    ):
        _write(root, name, "x = 1\n" * 200)
    untracked = weight.measure(root, base, [])
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "work")
    committed = weight.measure(root, base, [], "HEAD")
    for size in (untracked, committed, weight.measure(root, base, [])):
        assert (size.tests, size.lines, size.tried) == (True, 0, ["tests/conftest.py"])
        assert weight.reader_kinds(size) == [(_CHECKS, "tests/conftest.py")]


def test_a_settings_file_on_one_line_is_tried_when_more_than_its_version_changed(
    tmp_path: Path,
) -> None:
    """`.vscode/tasks.json` always holds a version: on one line with it a changed command was taken for a
    version line. A version line of its own is the control."""
    root, _ = _seeded(tmp_path)
    weight = _weight_module()
    one = '{"version": "2.0.0", "tasks": [{"label": "x", "command": "%s"}]}\n'
    _write(root, ".vscode/tasks.json", one % "true")
    _write(root, "package.json", '{\n  "version": "1.0.0",\n  "name": "a"\n}\n')
    base = _committed(root)
    _write(root, ".vscode/tasks.json", one % "false")
    _write(root, "package.json", '{\n  "version": "1.0.1",\n  "name": "a"\n}\n')
    assert weight.measure(root, base, []).tried == [".vscode/tasks.json"]


def _prompts(tmp_path: Path, text: str) -> list[str]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "AGENTS.md").write_text(text, encoding="utf-8")
    return _weight_module().prompt_folders(tmp_path)


def test_tc40_the_prompt_line_is_read_wherever_it_stands_outside_a_code_block(
    tmp_path: Path,
) -> None:
    under = "# A\n\n### Project rules\n\nPrompt folders: backend/prompts/\n"
    assert _prompts(tmp_path / "under", under) == ["backend/prompts"]
    plain = "# A\n\nSome text.\n\nPrompt folders: backend/prompts/\n"
    assert _prompts(tmp_path / "plain", plain) == ["backend/prompts"]
    fenced = "# A\n\n```text\nPrompt folders: backend/prompts/\n```\n"
    assert _prompts(tmp_path / "fenced", fenced) == []
    tilde = "~~~~\nPrompt folders: a/\n~~~\nstill inside\n~~~~\nPrompt folders: b/\n"
    assert _prompts(tmp_path / "tilde", tilde) == ["b"]
    marked = (
        "- `Prompt folders: `prompts/`, `api/prompts/``\n* Prompt folders: ./more/\n"
    )
    assert _prompts(tmp_path / "marked", marked) == ["prompts", "api/prompts", "more"]
    bold = "- **Prompt folders:** prompts/\n__Prompt folders:__ `more/`\n"
    assert _prompts(tmp_path / "bold", bold) == ["prompts", "more"]
    assert _weight_module().prompt_folders(tmp_path / "none") == []


def test_tc40_a_file_in_a_prompt_folder_is_text_that_agents_follow() -> None:
    weight = _weight_module()
    folders = ["backend/prompts"]
    assert weight.reader_kind("backend/prompts/hint.txt", folders) == _AGENTS
    assert weight.reader_kind("backend/prompts_old/hint.txt", folders) is None
    assert weight.reader_kind("backend/prompts/hint.txt") is None
    # git lists an ignored folder so
    assert weight.in_prompt_folder("backend/", folders)
    assert not weight.in_prompt_folder("front/", folders)


def test_tc40_a_prompt_that_git_ignores_is_tried(tmp_path: Path) -> None:
    root, base = _seeded(tmp_path)
    weight = _weight_module()
    (root / ".gitignore").write_text("backend/prompts/\n", encoding="utf-8")
    _git(root, "add", ".gitignore")
    _git(root, "commit", "-q", "-m", "ignore")
    base = _git(root, "rev-parse", "HEAD").strip()
    _write(root, "backend/prompts/hint.txt", "hint\n")
    size = weight.measure(root, base, [":(literal)backend"])
    assert size.lines == 0 and not size.changed
    assert weight.reader_kinds(size, ["backend/prompts"]) == [
        (_AGENTS, "backend/prompts/")
    ]
    assert weight.reader_kinds(size) == []


_READER_TEXT = re.compile(r"\bmore than (\d+) lines outside tests\b")


def _reader_limit() -> int:
    """`READER_LINES` of the script, read from its source as `_script_limit` reads its limit."""
    tree = ast.parse(_SCRIPT.read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and [getattr(target, "id", None) for target in node.targets]
            == ["READER_LINES"]
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, int)
        ):
            return node.value.value
    raise AssertionError("READER_LINES not found")


def test_tc12_the_reader_limit_of_the_texts_is_the_limit_of_the_script() -> None:
    text = _EFFORT_WEIGHTS.read_text(encoding="utf-8")
    limits = [int(found) for found in _READER_TEXT.findall(text)]
    assert limits and set(limits) == {_reader_limit()}, limits
    moved = text.replace(
        "more than 100 lines outside tests", "more than 80 lines outside tests"
    )
    assert {int(found) for found in _READER_TEXT.findall(moved)} != {_reader_limit()}


def test_tc40_a_task_path_deep_in_an_ignored_folder_is_listed(tmp_path: Path) -> None:
    # git 2.54 stops at `ls-files --directory` when every task path lies deeper in an ignored
    # folder than its top; the prompt is still seen.
    root, _ = _seeded(tmp_path)
    weight = _weight_module()
    (root / ".gitignore").write_text("prompts/\n", encoding="utf-8")
    _git(root, "add", ".gitignore")
    _git(root, "commit", "-q", "-m", "ignore")
    base = _git(root, "rev-parse", "HEAD").strip()
    _write(root, "prompts/support/system.md", "be brief\n")
    _write(root, "prompts/top.md", "hello\n")
    deep = weight.measure(root, base, [":(literal)prompts/support/system.md"])
    assert weight.reader_kinds(deep, ["prompts"]) == [
        (_AGENTS, "prompts/support/system.md")
    ]
    whole = weight.measure(root, base, [":(literal)."])
    assert weight.reader_kinds(whole, ["prompts"]) == [(_AGENTS, "prompts/")]
