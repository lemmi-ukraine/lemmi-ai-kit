"""`git_objects.default_branch`: which branch of `origin` a repository knows as the default one
(team-progress-and-docs, design 1). The readers beside it are tested through `team-project
preflight` in tests/test_team_project.py, which also scans the module for network commands.

Every state is one git itself leaves behind, made with real repositories: the host is a bare
repository in the test's own folder. An autouse fixture points git at a global configuration of
the test's own that allows no web address and starts no maintenance, whose lock file could appear
between two readings of a repository.
"""

from __future__ import annotations

import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from test_team_project import NO_NETWORK, git, repository, snapshot

from lemmi_ai_kit import git_objects
from lemmi_ai_kit.git_objects import BranchState, DefaultBranch, default_branch

NO_MAINTENANCE = "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n"
SET_HEAD = "git remote set-head origin --auto"


@pytest.fixture(autouse=True)
def own_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    # Process state: git reads these two variables, so the developer's own git settings stay
    # out of every case.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


# --- the states of `refs/remotes/origin/HEAD` -----------------------------------------------


def host(root: Path, branch: str = "main") -> Path:
    """The bare repository `host.git` in `root`: one commit on `branch`, its only branch."""
    seed = repository(root / "seed", commit=True)
    git(seed, "branch", "-m", branch)
    git(root, "clone", "-q", "--bare", "--no-local", str(seed), "host.git")
    return root / "host.git"


def cloned(root: Path, branch: str = "main") -> Path:
    git(root, "clone", "-q", "--no-local", str(host(root, branch)), "clone")
    return root / "clone"


def in_a_folder_of_the_host(root: Path) -> Path:
    return cloned(root, "release/next")


def in_a_worktree(root: Path) -> Path:
    git(cloned(root), "worktree", "add", "-q", "-b", "change", str(root / "change"))
    return root / "change"


def renamed_and_the_old_copy_kept(root: Path) -> Path:
    clone = cloned(root)
    git(root / "host.git", "branch", "-m", "main", "trunk")
    git(clone, "fetch", "-q")
    return clone


def renamed_and_the_old_copy_pruned(root: Path) -> Path:
    clone = cloned(root)
    git(root / "host.git", "branch", "-m", "main", "trunk")
    git(clone, "fetch", "-q", "--prune")
    # Not absent: git still keeps the old name.
    kept = git(clone, "symbolic-ref", "refs/remotes/origin/HEAD")
    assert kept == "refs/remotes/origin/main\n"
    return clone


def after_a_first_push(root: Path) -> Path:
    git(root, "init", "-q", "--bare", "-b", "main", "host.git")
    work = repository(root / "work", str(root / "host.git"), commit=True)
    git(work, "push", "-q", "origin", "main")
    return work


def fetched_by_a_git_that_does_not_set_it(root: Path) -> Path:
    work = after_a_first_push(root)
    git(work, "config", "remote.origin.followRemoteHEAD", "never")
    git(work, "fetch", "-q")
    return work


def naming_no_branch_of_origin(root: Path) -> Path:
    clone = cloned(root)
    git(clone, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/heads/main")
    return clone


def never_published(root: Path) -> Path:
    return repository(root / "work", commit=True)


def cloned_under_another_remote_name(root: Path) -> Path:
    git(root, "clone", "-q", "--no-local", "-o", "host", str(host(root)), "clone")
    return root / "clone"


# --- the answers ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "name"),
    [
        (cloned, "main"),
        (in_a_folder_of_the_host, "release/next"),
        (in_a_worktree, "main"),
        # Nothing in the clone shows the rename, so the old name is the right answer here.
        (renamed_and_the_old_copy_kept, "main"),
    ],
)
def test_a_default_branch_the_clone_holds_is_known_by_its_name_on_the_host(
    tmp_path: Path, state: Callable[[Path], Path], name: str
) -> None:
    """team-progress-and-docs, design 1"""
    folder = state(tmp_path)
    assert default_branch(folder) == DefaultBranch(BranchState.KNOWN, name)


@pytest.mark.parametrize(
    "state",
    [
        after_a_first_push,
        fetched_by_a_git_that_does_not_set_it,
        renamed_and_the_old_copy_pruned,
        naming_no_branch_of_origin,
    ],
)
def test_a_default_branch_that_is_not_known_is_not_guessed_and_its_text_names_the_way_out(
    tmp_path: Path, state: Callable[[Path], Path]
) -> None:
    """team-progress-and-docs, design 1: absent, and naming a branch that is gone, are one answer.
    Asking writes nothing, and the command the text names corrects each state."""
    folder = state(tmp_path)
    before = snapshot(folder)
    assert default_branch(folder) == DefaultBranch(BranchState.NOT_KNOWN)
    assert snapshot(folder) == before

    text = git_objects.branch_not_known(folder)
    assert SET_HEAD in text and str(folder) in text, text
    git(folder, *shlex.split(SET_HEAD)[1:])
    assert snapshot(folder) != before  # the comparison above can fail
    held = git(tmp_path / "host.git", "symbolic-ref", "--short", "HEAD").strip()
    assert default_branch(folder) == DefaultBranch(BranchState.KNOWN, held)


def test_the_way_out_fetches_first_because_a_branch_not_fetched_yet_cannot_be_set(
    tmp_path: Path,
) -> None:
    """The host renamed its default branch once more after the clone's last fetch."""
    clone = renamed_and_the_old_copy_pruned(tmp_path)
    git(tmp_path / "host.git", "branch", "-m", "trunk", "next")
    alone = subprocess.run(
        shlex.split(SET_HEAD), cwd=clone, capture_output=True, check=False
    )
    assert alone.returncode != 0
    text = git_objects.branch_not_known(clone)
    assert 0 <= text.find("git fetch") < text.find(SET_HEAD), text
    git(clone, "fetch", "-q")
    git(clone, *shlex.split(SET_HEAD)[1:])
    assert default_branch(clone) == DefaultBranch(BranchState.KNOWN, "next")


@pytest.mark.parametrize("state", [never_published, cloned_under_another_remote_name])
def test_a_repository_without_the_remote_origin_is_an_answer_of_its_own(
    tmp_path: Path, state: Callable[[Path], Path]
) -> None:
    """team-progress-and-docs, design 1: no command run there would make the branch known."""
    assert default_branch(state(tmp_path)) == DefaultBranch(BranchState.NO_ORIGIN)


def test_a_folder_git_cannot_read_is_an_error_and_never_a_state(tmp_path: Path) -> None:
    folder = tmp_path / "plain"
    folder.mkdir()
    with pytest.raises(git_objects._GitFailed) as raised:  # pyright: ignore[reportPrivateUsage]
        default_branch(folder)
    assert raised.value.line.startswith("git remote: ")
