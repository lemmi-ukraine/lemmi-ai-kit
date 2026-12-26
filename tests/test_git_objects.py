"""`git_objects.default_branch`: which branch of `origin` a repository knows as the default one
(team-progress-and-docs, design 1). The readers beside it are tested through `team-project
preflight` in tests/test_team_project.py, which also scans the module for network commands.

Every state is one git itself leaves behind, made with real repositories: the host is a bare
repository in the test's own folder. An autouse fixture points git at a global configuration of
the test's own that allows no web address and starts no maintenance, whose lock file could appear
between two readings of a repository.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from test_team_project import NO_NETWORK, git, repository, snapshot

from lemmi_ai_kit import git_objects
from lemmi_ai_kit.git_objects import BranchState, DefaultBranch, default_branch

NO_MAINTENANCE = "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n"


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


def in_a_partial_clone(root: Path) -> Path:
    source = host(root)
    git(source, "config", "uploadpack.allowFilter", "true")
    git(root, "clone", "-q", "--no-local", "--filter=blob:none", str(source), "clone")
    assert git(root / "clone", "config", "remote.origin.promisor") == "true\n"
    return root / "clone"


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


def never_published_with_settings_of_its_own(root: Path) -> Path:
    work = never_published(root)
    git(work, "config", "remote.origin.prune", "true")
    git(work, "config", "remote.origin.pushurl", str(root / "host.git"))
    assert git(work, "remote") == "origin\n"  # git names a remote that has no address
    return work


def never_published_with_a_setting_for_every_repository(root: Path) -> Path:
    git(root, "config", "--global", "remote.origin.prune", "true")
    work = never_published(root)
    assert git(work, "remote") == "origin\n"
    return work


def cloned_under_another_remote_name(root: Path) -> Path:
    source = str(host(root))
    git(root, "clone", "-q", "--no-local", "-o", "origin-old", source, "clone")
    git(root / "clone", "remote", "add", "old-origin", source)
    return root / "clone"


# Two states in which `git fetch` and `git remote set-head origin --auto` are not enough.


def on_a_branch_of_another_remote(root: Path) -> Path:
    """The host renamed its default branch once more after the last fetch, and a plain `git fetch`
    asks the other remote."""
    clone = renamed_and_the_old_copy_pruned(root)
    git(root, "clone", "-q", "--bare", "--no-local", str(root / "seed"), "other.git")
    git(clone, "remote", "add", "other", str(root / "other.git"))
    git(clone, "fetch", "-q", "other")
    git(clone, "switch", "-q", "-c", "change", "--track", "other/main")
    git(root / "host.git", "branch", "-m", "trunk", "next")
    return clone


def following_one_other_branch(root: Path) -> Path:
    source = host(root, "trunk")
    git(source, "branch", "change")
    one = ("--single-branch", "--branch", "change")
    git(root, "clone", "-q", "--no-local", *one, str(source), "clone")
    return root / "clone"


def in_a_plain_bare_clone(root: Path) -> Path:
    """It follows no branch: `git clone --bare` writes no rule for what a fetch brings."""
    git(root, "clone", "-q", "--bare", "--no-local", str(host(root, "trunk")), "clone")
    return root / "clone"


# --- the answers ----------------------------------------------------------------------------


def way_out(folder: Path) -> list[str]:
    """The commands the text for `folder` names, in the order it prints them: the one only a clone
    that follows one branch, or none, needs, the fetch, and the one that sets the branch."""
    text = git_objects.branch_not_known(folder)
    assert str(folder) in text and "\n" not in text, text
    found = re.findall(r"\b(git [^,;(]+)(?:\(([^)]*)\))?", text)
    commands = [command.strip() for command, _ in found]
    assert len(commands) == 3, text
    # The first one changes what every later fetch brings, so it has its condition beside it: a clone
    # that follows every branch needs only the other two, as the tests below show.
    conditions = [condition for _, condition in found]
    assert conditions[1:] == ["", ""], text
    assert re.match(r"only (?:if|when|for|in)\b.*\bone branch$", conditions[0]), text
    # The Windows command prompt quotes with `"` only and hands a `'` on to git.
    assert "'" not in "".join(commands), text
    return commands


def run(folder: Path, *commands: str) -> int:
    """Type `commands` in `folder` until one fails; the exit code of the last one that ran. A shell
    reads them, as it does for a person: it replaces an unquoted `*` by the names of the files."""
    for command in commands:
        done = subprocess.run(
            command, shell=True, cwd=folder, capture_output=True, check=False
        )
        if done.returncode:
            return done.returncode
    return 0


def on_the_host(root: Path) -> DefaultBranch:
    name = git(root / "host.git", "symbolic-ref", "--short", "HEAD").strip()
    return DefaultBranch(BranchState.KNOWN, name)


@pytest.mark.parametrize(
    ("state", "name"),
    [
        (cloned, "main"),
        (in_a_folder_of_the_host, "release/next"),
        (in_a_partial_clone, "main"),
        (in_a_worktree, "main"),
        # Nothing in the clone shows the rename, so the old name is the right answer here.
        (renamed_and_the_old_copy_kept, "main"),
    ],
)
def test_a_default_branch_the_clone_holds_is_known_by_its_name_on_the_host(
    tmp_path: Path, state: Callable[[Path], Path], name: str
) -> None:
    """team-progress-and-docs, design 1. Asking writes nothing."""
    folder = state(tmp_path)
    before = snapshot(tmp_path)
    assert default_branch(folder) == DefaultBranch(BranchState.KNOWN, name)
    assert snapshot(tmp_path) == before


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
    Asking writes nothing, and the commands the text names correct each state."""
    folder = state(tmp_path)
    before = snapshot(tmp_path)
    assert default_branch(folder) == DefaultBranch(BranchState.NOT_KNOWN)
    assert snapshot(tmp_path) == before

    _, fetch, set_head = way_out(folder)
    assert run(folder, fetch, set_head) == 0
    assert snapshot(tmp_path) != before  # the comparison above can fail
    assert default_branch(folder) == on_the_host(tmp_path)


def test_the_way_out_asks_origin_on_a_branch_that_follows_another_remote(
    tmp_path: Path,
) -> None:
    clone = on_a_branch_of_another_remote(tmp_path)
    assert default_branch(clone) == DefaultBranch(BranchState.NOT_KNOWN)
    _, fetch, set_head = way_out(clone)
    assert run(clone, "git fetch", set_head) != 0
    assert run(clone, fetch, set_head) == 0
    assert default_branch(clone) == on_the_host(tmp_path)


@pytest.mark.parametrize("state", [following_one_other_branch, in_a_plain_bare_clone])
def test_the_way_out_of_a_clone_that_follows_one_branch_begins_with_every_branch(
    tmp_path: Path, state: Callable[[Path], Path]
) -> None:
    clone = state(tmp_path)
    assert default_branch(clone) == DefaultBranch(BranchState.NOT_KNOWN)
    commands = way_out(clone)
    assert run(clone, *commands[1:]) != 0
    assert os.listdir(clone) != [
        ".git"
    ]  # a file whose name an unquoted `*` would become
    assert run(clone, *commands) == 0
    assert default_branch(clone) == on_the_host(tmp_path)


@pytest.mark.parametrize(
    "state",
    [
        never_published,
        never_published_with_settings_of_its_own,
        never_published_with_a_setting_for_every_repository,
        cloned_under_another_remote_name,
    ],
)
def test_a_repository_without_the_remote_origin_is_an_answer_of_its_own(
    tmp_path: Path, state: Callable[[Path], Path]
) -> None:
    """team-progress-and-docs, design 1: no command run there would make the branch known. A
    setting for `origin` without an address is no remote."""
    assert default_branch(state(tmp_path)) == DefaultBranch(BranchState.NO_ORIGIN)


# How a caller may name a folder: the test's own folder, the folder to name, the test's monkeypatch.
Naming = Callable[[Path, Path, pytest.MonkeyPatch], Path]


def by_its_absolute_path(
    _root: Path, folder: Path, _monkeypatch: pytest.MonkeyPatch
) -> Path:
    return folder


def as_the_current_folder(
    _root: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    monkeypatch.chdir(folder)  # process state: the folder `.` names
    return Path(".")


def through_a_link(root: Path, folder: Path, _monkeypatch: pytest.MonkeyPatch) -> Path:
    link = root / "link"
    try:
        link.symlink_to(folder, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"no link can be made here ({type(error).__name__})")
    return link


def in_other_letter_case(
    root: Path, folder: Path, _monkeypatch: pytest.MonkeyPatch
) -> Path:
    named = root / folder.relative_to(root).as_posix().upper()
    if not named.exists():
        pytest.skip("this file system tells letter case apart")
    return named


def under_a_name_with_a_colon(
    root: Path, folder: Path, _monkeypatch: pytest.MonkeyPatch
) -> Path:
    clone, *below = folder.relative_to(root).parts
    try:
        (root / clone).rename(root / "a:b")
    except OSError as error:
        pytest.skip(f"no name can hold a colon here ({type(error).__name__})")
    return root.joinpath("a:b", *below)


def refusal(folder: Path) -> str:
    with pytest.raises(git_objects._GitFailed) as raised:  # pyright: ignore[reportPrivateUsage]
        default_branch(folder)
    return raised.value.line


@pytest.mark.parametrize(
    "named", [by_its_absolute_path, as_the_current_folder, through_a_link]
)
def test_a_plain_folder_inside_a_repository_never_gets_that_repositorys_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: Naming
) -> None:
    """The answer is for the folder that was given: git finds no repository there, which is an
    error and never a state."""
    plain = cloned(tmp_path) / "plain"
    plain.mkdir()
    assert refusal(named(tmp_path, plain, monkeypatch)).startswith("git rev-parse: ")


@pytest.mark.parametrize("named", [in_other_letter_case, under_a_name_with_a_colon])
def test_a_plain_folder_is_refused_where_git_finds_the_repository_above_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: Naming
) -> None:
    """Git compares the folder its search stops at letter by letter and splits the setting at a
    colon, so under these names the search goes on into the repository above."""
    plain = cloned(tmp_path) / "plain"
    plain.mkdir()
    folder = named(tmp_path, plain, monkeypatch)
    # Windows gives a resolved path its own letter case back, and there git refuses by itself.
    assert "repository" in refusal(folder)


@pytest.mark.parametrize(
    "named",
    [
        as_the_current_folder,
        through_a_link,
        in_other_letter_case,
        under_a_name_with_a_colon,
    ],
)
def test_a_repository_has_its_answer_however_its_folder_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: Naming
) -> None:
    folder = named(tmp_path, cloned(tmp_path), monkeypatch)
    assert default_branch(folder) == DefaultBranch(BranchState.KNOWN, "main")


def test_a_git_folder_in_the_environment_does_not_answer_for_another_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = cloned(tmp_path)
    other = never_published(tmp_path)
    # Process state: git reads this variable before it looks at the folder it runs in.
    monkeypatch.setenv("GIT_DIR", str(clone / ".git"))
    assert git(other, "remote") == "origin\n"
    assert default_branch(other) == DefaultBranch(BranchState.NO_ORIGIN)


# --- a transport that the repository names -------------------------------------------------


def as_an_empty_name(clone: Path, program: Path) -> str:
    """The address `::x` makes git run `git remote-`, which an alias defines. Returned is the list of
    allowed transports under which it does."""
    git(clone, "config", "remote.origin.url", "::x")
    git(clone, "config", "alias.remote-", f"!'{program}'")
    return ""


def as_a_near_name(clone: Path, program: Path) -> str:
    """Git has no `remote-_`, and with this setting it takes the near name that an alias defines."""
    git(clone, "config", "remote.origin.vcs", "_")
    git(clone, "config", "help.autocorrect", "-1")
    git(clone, "config", "alias.remote-a", f"!'{program}'")
    return "_"


@pytest.mark.skipif(sys.platform == "win32", reason="the planted program is a script")
@pytest.mark.parametrize("named", [as_an_empty_name, as_a_near_name])
def test_an_older_git_starts_no_program_that_a_repository_names_as_a_transport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    named: Callable[[Path, Path], str],
) -> None:
    """A git before 2.45 does not know GIT_NO_LAZY_FETCH and asks the remote of a partial clone for an
    object that is missing. A repository may bring the settings that name a program for this. The
    control is git itself, with the list of allowed transports alone."""
    source = host(tmp_path)
    git(source, "config", "uploadpack.allowFilter", "true")
    options = ("--no-local", "--no-checkout", "--filter=blob:none")
    git(tmp_path, "clone", "-q", *options, str(source), "clone")
    clone = tmp_path / "clone"
    missing = git(clone, "rev-parse", "HEAD:README.md").strip()
    mark, program = tmp_path / "mark", tmp_path / "program.sh"
    program.write_text(f"#!/bin/sh\n: > '{mark}'\n", encoding="utf-8")
    program.chmod(0o755)
    allowed = named(clone, program)
    older = tmp_path / "older" / "git"
    older.parent.mkdir()
    real = shutil.which("git")
    older.write_text(
        f"#!/bin/sh\nunset GIT_NO_LAZY_FETCH\nexec '{real}' \"$@\"\n", encoding="utf-8"
    )
    older.chmod(0o755)
    asks = [str(older), "cat-file", "blob", missing]
    subprocess.run(
        asks,
        cwd=clone,
        env={**os.environ, "GIT_ALLOW_PROTOCOL": allowed},
        capture_output=True,
        check=False,
    )
    assert mark.exists()
    mark.unlink()
    # Process state: the kit looks for git on the search path.
    monkeypatch.setenv("PATH", f"{older.parent}{os.pathsep}{os.environ['PATH']}")
    with pytest.raises(git_objects._GitFailed):
        git_objects._git(clone, *asks[1:])
    assert not mark.exists()
