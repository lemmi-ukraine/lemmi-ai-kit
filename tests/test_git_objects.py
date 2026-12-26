"""`git_objects.default_branch`: which branch of `origin` a repository knows as the default one
(team-progress-and-docs, design 1), and `last_fetch`: on which day `origin` last gave it a branch
(design 5). The readers beside them are tested through `team-project preflight` in
tests/test_team_project.py, which also scans the module for network commands.

Every state is one git itself leaves behind, made with real repositories: the host is a bare
repository in the test's own folder. An autouse fixture points git at a global configuration of
the test's own that allows no web address and starts no maintenance, whose lock file could appear
between two readings of a repository.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from test_team_project import NO_NETWORK, git, repository, snapshot

from lemmi_ai_kit import git_objects
from lemmi_ai_kit.git_objects import (
    BranchState,
    DefaultBranch,
    default_branch,
    last_fetch,
)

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


def deleted_on_the_host(root: Path, name: str = "main") -> Path:
    clone = cloned(root, name)
    source = root / "host.git"
    git(source, "branch", "trunk")
    git(source, "symbolic-ref", "HEAD", "refs/heads/trunk")
    git(source, "branch", "-D", name)
    git(clone, "fetch", "-q", "--prune")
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


def said_of(folder: Path) -> str:
    """The text for a default branch that is not known, without the way out, which names the folder."""
    way = git_objects.way_to_the_branch(folder)
    text = git_objects.branch_not_known(folder)
    assert text.endswith(f"; {way}"), text
    return text.removesuffix(f"; {way}")


# The last name has letters of another script, which mean nothing to a shell.
@pytest.mark.parametrize(
    "name", ["main", "release/v1.2", "\u0433\u0456\u043b\u043a\u0430"]
)
def test_the_text_names_a_deleted_branch_that_origin_head_still_names(
    tmp_path: Path, name: str
) -> None:
    folder = deleted_on_the_host(tmp_path, name)
    before = snapshot(tmp_path)
    said = said_of(folder)
    assert "origin/HEAD" in said and f" {name}," in said, said
    # The clone still has its own branch of that name: only origin's copy is gone.
    assert git(folder, "rev-parse", "--verify", f"refs/heads/{name}")
    assert "no remote-tracking copy of it is here" in said, said
    assert snapshot(tmp_path) == before


def test_the_text_names_the_old_name_of_a_branch_the_host_renamed(
    tmp_path: Path,
) -> None:
    said = said_of(renamed_and_the_old_copy_pruned(tmp_path))
    assert "origin/HEAD" in said and " main," in said, said


@pytest.mark.parametrize("name", ["x$(id)", "a`id`", "a!b", "a/-b", "it's"])
def test_a_gone_branch_that_a_shell_reads_as_more_is_not_shown(
    tmp_path: Path, name: str
) -> None:
    """As `team-project where` hides such a name: an agent may put a printed name into a command."""
    said = said_of(deleted_on_the_host(tmp_path, name))
    assert "origin/HEAD" in said and name not in said, said


def test_a_gone_branch_that_a_command_reads_as_an_option_is_not_shown(
    tmp_path: Path,
) -> None:
    """`git branch` makes no such name, and `origin/HEAD` can still hold one."""
    clone = cloned(tmp_path)
    git(clone, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/-rf")
    said = said_of(clone)
    assert "origin/HEAD names a branch," in said and "-rf" not in said, said


@pytest.mark.parametrize(
    "state",
    [
        after_a_first_push,
        fetched_by_a_git_that_does_not_set_it,
        naming_no_branch_of_origin,
    ],
)
def test_the_text_names_no_branch_when_origin_head_names_none_of_origin(
    tmp_path: Path, state: Callable[[Path], Path]
) -> None:
    said = said_of(state(tmp_path))
    assert said == "the default branch of origin is not known"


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


# --- the day of the last fetch --------------------------------------------------------------

DAY = date(2026, 11, 3)


def fetch_file(folder: Path) -> Path:
    return folder / git(folder, "rev-parse", "--git-path", "FETCH_HEAD").strip()


def fetched(folder: Path, *args: str, day: date = DAY) -> Path:
    """`git fetch <args>` in `folder`, which may fail, and the time of its file set to noon of `day`."""
    subprocess.run(
        ["git", "fetch", "-q", *args], cwd=folder, capture_output=True, check=False
    )
    noon = datetime(day.year, day.month, day.day, 12).timestamp()
    os.utime(fetch_file(folder), (noon, noon))
    return folder


def assert_failed(folder: Path, *args: str) -> None:
    command = ["git", "fetch", "-q", *args]
    done = subprocess.run(command, cwd=folder, capture_output=True, check=False)
    assert done.returncode != 0


def a_lock_is_left_behind(clone: Path) -> None:
    """As after a git that was stopped: no fetch can move the copy of `main`."""
    (clone / ".git" / "refs" / "remotes" / "origin" / "main.lock").write_text("")


def by_a_plain_fetch(root: Path) -> Path:
    return fetched(cloned(root))


def on_another_branch(root: Path) -> Path:
    """Git marks the line of a branch that a pull would not merge."""
    clone = cloned(root)
    git(root / "host.git", "branch", "other")
    git(clone, "fetch", "-q")
    git(clone, "switch", "-q", "other")
    fetched(clone)
    marks = [line.split("\t")[1] for line in fetch_file(clone).read_text().splitlines()]
    assert sorted(marks) == ["", "not-for-merge"]
    return clone


def by_a_fetch_of_every_remote(root: Path) -> Path:
    clone = cloned(root)
    git(root, "clone", "-q", "--bare", "--no-local", str(root / "seed"), "other.git")
    git(clone, "remote", "add", "other", str(root / "other.git"))
    return fetched(clone, "--all")


def from_an_address_with_a_slash_at_its_end(root: Path) -> Path:
    clone = cloned(root)
    git(clone, "remote", "set-url", "origin", f"{root / 'host.git'}//")
    return fetched(clone)


def through_a_rewritten_address(root: Path) -> Path:
    clone = cloned(root)
    git(clone, "remote", "set-url", "origin", "team:host.git")
    git(clone, "config", f"url.{root}/.insteadOf", "team:")
    return fetched(clone)


def in_a_submodule(root: Path) -> Path:
    outer = repository(root / "outer", commit=True)
    allowed = ("-c", "protocol.file.allow=always")
    git(outer, *allowed, "submodule", "--quiet", "add", str(host(root)), "clone")
    assert (outer / "clone" / ".git").is_file()
    return fetched(outer / "clone")


def new_on_the_host(root: Path, *options: str) -> None:
    """A commit made with `options` that the clone does not have, on the branch it follows."""
    seed = root / "seed"
    git(seed, "commit", "-q", "--allow-empty", "-m", "more", *options)
    git(seed, "push", "-q", "--force", str(root / "host.git"), "HEAD:main")


def then_an_own_push(root: Path) -> Path:
    """The push moves the copy of the branch on, past the commit that the fetch brought."""
    clone = by_a_plain_fetch(root)
    git(clone, "commit", "-q", "--allow-empty", "-m", "own")
    git(clone, "push", "-q", "origin", "HEAD:main")
    tips = git(clone, "rev-parse", "HEAD", "origin/main").split()
    assert tips[0] == tips[1] and tips[0] not in fetch_file(clone).read_text()
    return clone


def by_a_fetch_that_failed_on_another_branch(root: Path) -> Path:
    clone = cloned(root)
    git(root / "host.git", "branch", "other")
    git(clone, "fetch", "-q")
    git(root / "host.git", "branch", "-m", "other", "other/deeper")
    new_on_the_host(root)
    assert_failed(clone, "origin")
    return fetched(clone, "origin")


def in_a_worktree_that_fetched_itself(root: Path) -> Path:
    change = in_a_worktree(root)
    fetched(root / "clone", day=date(2026, 11, 1))
    return fetched(change)


def in_a_worktree_whose_main_checkout_fetched(root: Path) -> Path:
    change = in_a_worktree(root)
    fetched(root / "clone")
    assert not fetch_file(change).exists()
    return change


def in_a_worktree_whose_main_checkout_fetched_later(root: Path) -> Path:
    change = in_a_worktree(root)
    fetched(change, day=date(2026, 11, 1))
    fetched(root / "clone")
    return change


def in_a_worktree_whose_own_fetch_could_not_move_the_copy(root: Path) -> Path:
    """All worktrees of a clone have one copy of the branch: the main checkout's fetch made it."""
    change = in_a_worktree(root)
    fetched(root / "clone")
    new_on_the_host(root)
    a_lock_is_left_behind(root / "clone")
    assert_failed(change, "origin")
    return fetched(change, "origin", day=date(2026, 11, 9))


@pytest.mark.parametrize(
    "state",
    [
        by_a_plain_fetch,
        on_another_branch,
        by_a_fetch_of_every_remote,
        from_an_address_with_a_slash_at_its_end,
        through_a_rewritten_address,
        in_a_submodule,
        then_an_own_push,
        by_a_fetch_that_failed_on_another_branch,
        in_a_worktree_that_fetched_itself,
        in_a_worktree_whose_main_checkout_fetched,
        in_a_worktree_whose_main_checkout_fetched_later,
        in_a_worktree_whose_own_fetch_could_not_move_the_copy,
    ],
)
def test_the_day_origin_last_gave_a_branch_is_the_day_of_gits_file(
    tmp_path: Path, state: Callable[[Path], Path]
) -> None:
    """team-progress-and-docs, design 5. Asking writes nothing."""
    folder = state(tmp_path)
    before = snapshot(tmp_path)
    assert last_fetch(folder, "main") == DAY
    assert snapshot(tmp_path) == before


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in for ssh is a script")
@pytest.mark.parametrize(
    ("address", "written"),
    [
        ("git@example.test:team/api.git", "example.test:team/api"),
        ("example.test:team/api", "example.test:team/api"),
        ("ssh://git@example.test:22/team/api.git/", "ssh://example.test:22/team/api"),
        ("ssh://octocat:pw@example.test/api", "ssh://example.test/api"),
        # Git cuts at the first `@`, so a part of a password that holds one stays in its file.
        ("ssh://octocat:p@w@example.test/api", "ssh://w@example.test/api"),
        ("ssh://example.test/team/a@b.git", "ssh://example.test/team/a@b"),
        ("example.test:team/a@b.git", "example.test:team/a@b"),
    ],
)
def test_an_address_counts_in_the_form_git_writes_it_down(
    tmp_path: Path, address: str, written: str
) -> None:
    """Git leaves the user, the password and the ending out. Its ssh is a script here, which answers
    from the bare repository in the test's own folder."""
    clone = cloned(tmp_path)
    script = tmp_path / "ssh.sh"
    script.write_text(
        f"exec git upload-pack {shlex.quote(str(tmp_path / 'host.git'))}\n"
    )
    git(clone, "config", "core.sshCommand", f"sh {shlex.quote(str(script))}")
    git(clone, "remote", "set-url", "origin", address)
    fetched(clone)
    line = fetch_file(clone).read_text(encoding="utf-8")
    assert line.endswith(f"\tbranch 'main' of {written}\n"), line  # what git wrote
    assert last_fetch(clone, "main") == DAY


def never_fetched(root: Path) -> Path:
    clone = cloned(root)
    assert not fetch_file(clone).exists()
    return clone


def after_a_fetch_that_failed(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    (root / "host.git").rename(root / "away.git")
    return fetched(clone)


def after_a_fetch_of_another_branch(root: Path) -> Path:
    clone = cloned(root)
    git(root / "host.git", "branch", "main-old")
    return fetched(clone, "origin", "main-old")


def after_a_fetch_from_another_remote(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    git(root, "clone", "-q", "--bare", "--no-local", str(root / "seed"), "other.git")
    git(clone, "remote", "add", "other", str(root / "other.git"))
    return fetched(clone, "other")


def after_a_fetch_from_a_remote_whose_address_goes_on(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    git(root, "clone", "-q", "--bare", "--no-local", str(root / "seed"), "host-old.git")
    git(clone, "remote", "add", "old", str(root / "host-old.git"))
    return fetched(clone, "old")


def before_the_address_changed(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    git(clone, "remote", "set-url", "origin", str(root / "moved.git"))
    return clone


def without_the_branch_on_the_host(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    git(root / "host.git", "branch", "-m", "main", "trunk")
    return fetched(clone)


def after_a_fetch_that_could_not_move_the_copy(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    new_on_the_host(root)
    a_lock_is_left_behind(clone)
    assert_failed(clone, "origin")
    return fetched(clone, "origin")


def after_one_that_kept_the_lines_of_the_fetch_before(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    new_on_the_host(root)
    a_lock_is_left_behind(clone)
    fetched(clone, "--append", "origin")
    assert fetch_file(clone).read_text().count("branch 'main' of ") == 2
    return clone


def after_an_update_that_was_refused(root: Path) -> Path:
    """The history was written anew on the host, and this clone takes only commits that follow."""
    clone = by_a_plain_fetch(root)
    follow = "refs/heads/*:refs/remotes/origin/*"
    git(clone, "config", "remote.origin.fetch", follow)
    new_on_the_host(root, "--amend")
    assert_failed(clone, "origin")
    return fetched(clone, "origin")


def after_a_fetch_from_the_address_typed_out(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    new_on_the_host(root)
    return fetched(clone, str(root / "host.git"), "main")


def after_a_fetch_from_a_second_name_of_the_host(root: Path) -> Path:
    clone = by_a_plain_fetch(root)
    new_on_the_host(root)
    git(clone, "remote", "add", "again", str(root / "host.git"))
    return fetched(clone, "again")


def with_a_folder_in_the_place_of_the_file(root: Path) -> Path:
    clone = cloned(root)
    fetch_file(clone).mkdir()
    return clone


def in_a_plain_folder_of_a_clone(root: Path) -> Path:
    plain = by_a_plain_fetch(root) / "plain"
    plain.mkdir()
    return plain


@pytest.mark.parametrize(
    "state",
    [
        never_fetched,
        after_a_fetch_that_failed,
        after_a_fetch_of_another_branch,
        after_a_fetch_from_another_remote,
        after_a_fetch_from_a_remote_whose_address_goes_on,
        before_the_address_changed,
        without_the_branch_on_the_host,
        after_a_fetch_that_could_not_move_the_copy,
        after_one_that_kept_the_lines_of_the_fetch_before,
        after_an_update_that_was_refused,
        after_a_fetch_from_the_address_typed_out,
        after_a_fetch_from_a_second_name_of_the_host,
        with_a_folder_in_the_place_of_the_file,
        in_a_plain_folder_of_a_clone,
        never_published,
    ],
)
def test_nothing_is_said_when_gits_file_does_not_say_that_origin_gave_the_branch(
    tmp_path: Path, state: Callable[[Path], Path]
) -> None:
    """team-progress-and-docs, design 5: an old clone never looks fresh. The control for each is the
    test above."""
    folder = state(tmp_path)
    before = snapshot(tmp_path)
    assert last_fetch(folder, "main") is None
    assert snapshot(tmp_path) == before


@pytest.fixture
def far_east(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A machine 14 hours ahead of UTC. Process state: the C library reads the zone from here."""
    if sys.platform == "win32":
        pytest.skip("this system has no time.tzset")
    with monkeypatch.context() as patch:
        patch.setenv("TZ", "<+14>-14")
        time.tzset()
        yield
    time.tzset()


@pytest.mark.usefixtures("far_east")
def test_the_day_is_the_one_on_the_calendar_of_this_machine(tmp_path: Path) -> None:
    clone = by_a_plain_fetch(tmp_path)
    late = datetime(2026, 11, 3, 23, 30, tzinfo=UTC).timestamp()
    os.utime(fetch_file(clone), (late, late))
    assert last_fetch(clone, "main") == date(2026, 11, 4)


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
