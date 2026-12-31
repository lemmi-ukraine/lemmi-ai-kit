"""`branch-switch` backs the tree up with a script that cannot overwrite and cannot half-succeed.

The skill's mandatory backup used to be a shell block. It opened with a variable assignment (a
shell guard in front of a model session denies a command that starts that way), wrote to a folder
no ignore rule covers, and named it with the DATE only, so a second backup the same day silently
overwrote the first. It is now `scripts/pre_switch_backup.py`, which writes under the git
directory and names the folder with a UTC stamp.

Each behaviour test runs the script as a process in a throwaway repository, the way a session
does. The repository is built here with plain git and sets what it depends on locally.
"""

import hashlib
import itertools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from script_form import FORM

_SKILL = (
    Path(__file__).resolve().parents[1]
    / "plugins"
    / "core"
    / "skills"
    / "branch-switch"
)
_SCRIPT = _SKILL / "scripts" / "pre_switch_backup.py"
_STAMP = "20261030T101500Z"
_BRANCH = "feature/x y"
_LEAF = f"{_STAMP}-feature-x-y"

# What each file must hold: the byte-for-byte output of this git command, run by the test.
_EXPECTED: dict[str, tuple[str, ...]] = {
    "unstaged-tracked.patch": ("diff", "--binary"),
    "staged-tracked.patch": ("diff", "--cached", "--binary"),
    "tracked-against-head.patch": ("diff", "--binary", "HEAD"),
    "untracked-inventory.txt": ("ls-files", "--others", "--exclude-standard"),
    "stash-list.txt": ("stash", "list"),
    "head-at-backup.txt": ("rev-parse", "HEAD"),
    "branch-at-backup.txt": ("rev-parse", "--abbrev-ref", "HEAD"),
    "unsaved-files.txt": ("status", "--porcelain=v1", "-z", "-uall"),
}


def _git(repo: Path, *args: str) -> "subprocess.CompletedProcess[bytes]":
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)


def _init(repo: Path) -> Path:
    repo.mkdir()
    _git(repo, "init", "-q")
    for key, value in (
        ("user.name", "tester"),
        ("user.email", "tester@example.invalid"),
        ("core.autocrlf", "false"),
        ("commit.gpgsign", "false"),
    ):
        _git(repo, "config", key, value)
    return repo


def _working_repo(tmp_path: Path) -> Path:
    """One commit, one older stash, then one of each thing the backup has to see."""
    repo = _init(tmp_path / "repo")
    (repo / "tracked.txt").write_text("one\n", encoding="utf-8")
    (repo / "staged.txt").write_text("one\n", encoding="utf-8")
    (repo / "image.bin").write_bytes(bytes(range(256)))
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "base")
    (repo / "tracked.txt").write_text("older work\n", encoding="utf-8")
    _git(repo, "stash", "push", "-q", "-m", "older work")
    (repo / "tracked.txt").write_text("one\ntwo\n", encoding="utf-8")
    (repo / "staged.txt").write_text("one\nthree\n", encoding="utf-8")
    _git(repo, "add", "staged.txt")
    (repo / "image.bin").write_bytes(bytes(reversed(range(256))))
    (repo / "untracked.txt").write_text("loose\n", encoding="utf-8")
    (repo / ".git" / "info" / "exclude").write_text("ignored.log\n", encoding="utf-8")
    (repo / "ignored.log").write_text("noise\n", encoding="utf-8")
    return repo


def _backup(
    repo: Path,
    env: dict[str, str] | None = None,
    mine: tuple[str, ...] = (),
    stamp: str = _STAMP,
) -> "subprocess.CompletedProcess[str]":
    named = ["--mine", *mine] if mine else []
    return subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), _BRANCH, "--stamp", stamp, *named],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )


def _folder(repo: Path) -> Path:
    return repo / ".git" / "pre-switch-backups" / _LEAF


def _hashes(folder: Path) -> dict[str, str]:
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.iterdir())
    }


def test_a_run_writes_every_file_under_the_git_directory_and_prints_the_folder_last(
    tmp_path: Path,
) -> None:
    repo = _working_repo(tmp_path)
    done = _backup(repo)
    assert done.returncode == 0, done.stderr
    printed = Path(done.stdout.strip().splitlines()[-1])
    assert printed.resolve() == _folder(repo).resolve()
    assert sorted(path.name for path in printed.iterdir()) == sorted(_EXPECTED)
    for name, args in _EXPECTED.items():
        assert (printed / name).read_bytes() == _git(repo, *args).stdout, name
    inventory = (printed / "untracked-inventory.txt").read_text(encoding="utf-8")
    assert "untracked.txt" in inventory and "ignored.log" not in inventory
    assert "older work" in (printed / "stash-list.txt").read_text(encoding="utf-8")


def test_the_backup_is_of_the_repository_that_a_checkout_in_the_same_shell_moves(
    tmp_path: Path,
) -> None:
    """A shell that exports `GIT_DIR` and `GIT_WORK_TREE` makes every git in it, the checkout that
    follows the backup too, work on the repository they name and not on the one around the folder.
    That one is saved, and nothing is written into the other."""
    named = _working_repo(tmp_path)
    here = _init(tmp_path / "here")
    env = {**os.environ, "GIT_DIR": str(named / ".git"), "GIT_WORK_TREE": str(named)}
    done = _backup(here, env)
    assert done.returncode == 0, done.stderr
    moved = subprocess.run(
        ["git", "checkout", "-q", "-b", "next"], cwd=here, env=env, check=False
    )
    assert moved.returncode == 0
    assert _git(named, "branch", "--show-current").stdout.strip() == b"next"
    printed = Path(done.stdout.strip().splitlines()[-1])
    assert printed.resolve() == _folder(named).resolve()
    assert (printed / "unstaged-tracked.patch").read_bytes() == _git(
        named, "diff", "--binary"
    ).stdout
    assert (printed / "untracked-inventory.txt").read_bytes() == b"untracked.txt\n"
    assert not (here / ".git" / "pre-switch-backups").exists()


@pytest.mark.parametrize(
    "extra",
    [{}, {"GIT_LITERAL_PATHSPECS": "1"}],
    ids=["no-setting", "literal-pathspecs"],
)
def test_a_backup_started_in_a_subfolder_holds_what_one_at_the_top_holds(
    tmp_path: Path, extra: dict[str, str]
) -> None:
    """`git ls-files` by itself lists only what is below the folder it starts in, so the inventory
    of a switch made from a subfolder left out the untracked files above and beside it. With
    `GIT_LITERAL_PATHSPECS` set, git reads `:/` as a name and lists nothing, with exit 0."""
    repo = _working_repo(tmp_path)
    for name in ("sub/deep/below.txt", "other/beside.txt"):
        (repo / name).parent.mkdir(parents=True)
        (repo / name).write_text("loose\n", encoding="utf-8")
    done = _backup(repo / "sub", {**os.environ, **extra})
    assert done.returncode == 0, done.stderr
    printed = _folder(repo)
    inventory = (printed / "untracked-inventory.txt").read_text(encoding="utf-8")
    assert inventory.splitlines() == [
        "other/beside.txt",
        "sub/deep/below.txt",
        "untracked.txt",
    ]
    for name, args in _EXPECTED.items():
        assert (printed / name).read_bytes() == _git(repo, *args).stdout, name


def test_a_changed_binary_file_is_saved_as_a_patch_that_can_restore_it(
    tmp_path: Path,
) -> None:
    repo = _working_repo(tmp_path)
    plain = _git(repo, "diff").stdout
    assert b"GIT binary patch" not in plain, (
        "control: a plain diff does not carry the bytes"
    )
    done = _backup(repo)
    assert done.returncode == 0, done.stderr
    patch = (_folder(repo) / "unstaged-tracked.patch").read_bytes()
    assert b"GIT binary patch" in patch


# Settings that a user has for reading diffs. With each, `git diff --binary` prints something that
# `git apply` refuses, or that lacks a change.
_READING = {
    "diff.external": "echo",
    "diff.x.command": "echo",
    "diff.x.textconv": "echo same; :",
    "color.ui": "always",
    "diff.noprefix": "true",
    "diff.srcPrefix": "x/y/",
    "diff.dstPrefix": "x/y/",
    "diff.relative": "true",
    "diff.context": "0",
    "GIT_EXTERNAL_DIFF": "echo",
    "GIT_DIFF_OPTS": "-u0",
}


@pytest.mark.parametrize("setting", list(_READING))
def test_the_patches_restore_every_change_whatever_the_user_set_for_reading_diffs(
    tmp_path: Path, setting: str
) -> None:
    repo = _working_repo(tmp_path)
    clean = tmp_path / "clean"
    _git(tmp_path, "clone", "-q", "-c", "core.autocrlf=false", str(repo), str(clean))
    (repo / ".git" / "info" / "attributes").write_text("* diff=x\n", encoding="utf-8")
    env = dict(os.environ)
    if setting.startswith("GIT_"):
        env[setting] = _READING[setting]
    else:
        _git(repo, "config", setting, _READING[setting])
    (repo / "below").mkdir()
    done = _backup(repo / "below", env)
    assert done.returncode == 0, done.stderr
    for name in ("staged-tracked.patch", "unstaged-tracked.patch"):
        _git(clean, "apply", str(_folder(repo) / name))
    for name in ("tracked.txt", "staged.txt", "image.bin"):
        assert (clean / name).read_bytes() == (repo / name).read_bytes(), name


@pytest.mark.parametrize(
    ("setting", "value"), [("diff.submodule", "log"), ("diff.ignoreSubmodules", "all")]
)
def test_a_moved_submodule_is_saved_whatever_the_user_set_for_submodules(
    tmp_path: Path, setting: str, value: str
) -> None:
    repo = _working_repo(tmp_path)
    head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
    _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head},inner")
    _git(repo, "config", setting, value)
    assert b"Subproject commit" not in _git(repo, "diff", "--cached").stdout, "control"
    done = _backup(repo)
    assert done.returncode == 0, done.stderr
    patch = (_folder(repo) / "staged-tracked.patch").read_text(encoding="utf-8")
    assert f"+Subproject commit {head}\n" in patch


def _stopped_merge(tmp_path: Path) -> tuple[Path, dict[str, bytes]]:
    """A merge that stopped at five files, each resolved in the working tree and not added, with an
    edit beside it. Also returns what each file of the working tree holds."""
    repo = _init(tmp_path / "repo")
    texts = {
        "both.txt": b"1\n2\n3\n",
        "gone_here.txt": b"a\n",
        "gone_there.txt": b"b\n",
    }
    for name, data in {**texts, "image.bin": b"a\0b", "beside.txt": b"g\n"}.items():
        (repo / name).write_bytes(data)
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "branch", "other")
    for side, gone, kept in (
        (b"main", "gone_here.txt", "gone_there.txt"),
        (b"other", "gone_there.txt", "gone_here.txt"),
    ):
        _git(repo, "checkout", "-q", "-B", f"side-{side.decode()}", "other")
        (repo / gone).unlink()
        for name in ("both.txt", kept, "added.txt"):
            (repo / name).write_bytes(side + b"\n")
        (repo / "image.bin").write_bytes(b"a\0" + side)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", side.decode())
    _git(repo, "checkout", "-q", "side-main")
    subprocess.run(
        ["git", "merge", "side-other"], cwd=repo, capture_output=True, check=False
    )
    left = {
        "both.txt": b"resolved\n",
        "added.txt": b"resolved too\n",
        "beside.txt": b"edited\n",
    }
    left |= {
        "image.bin": b"a\0resolved",
        "gone_here.txt": b"x\n",
        "gone_there.txt": b"y\n",
    }
    for name, data in left.items():
        (repo / name).write_bytes(data)
    return repo, left


def test_files_that_a_stopped_merge_left_unmerged_are_named_and_can_be_restored(
    tmp_path: Path,
) -> None:
    """Started in a subfolder, by a user whose diffs show only what lies below the current folder."""
    repo, left = _stopped_merge(tmp_path)
    _git(repo, "config", "diff.relative", "true")
    (repo / "below").mkdir()
    done = _backup(repo / "below")
    assert done.returncode == 0, done.stderr
    note = next(x for x in done.stdout.splitlines() if x.startswith("UNMERGED"))
    unmerged = sorted(set(left) - {"beside.txt"})
    assert f"UNMERGED: {len(unmerged)} file(s): {', '.join(unmerged)}." in note
    _git(repo, "merge", "--abort")
    _git(repo, "checkout", "-q", "-f", "side-main")
    assert (repo / "both.txt").read_bytes() == b"main\n", "control: the work is gone"
    _git(repo, "apply", str(_folder(repo) / "unstaged-tracked.patch"))
    assert (repo / "beside.txt").read_bytes() == left["beside.txt"]
    assert (repo / "both.txt").read_bytes() == b"main\n", "control: left out, exit 0"
    _git(repo, "checkout", "-q", "-f", "side-main")
    _git(repo, "apply", str(_folder(repo) / "tracked-against-head.patch"))
    assert {name: (repo / name).read_bytes() for name in left} == left


def test_a_backup_outside_a_merge_names_no_unmerged_file(tmp_path: Path) -> None:
    done = _backup(_working_repo(tmp_path))
    assert done.returncode == 0, done.stderr
    assert "UNMERGED" not in done.stdout


# How the script opens the list of what the session did not name, and that of the hooks.
_NOT_YOURS = "NOT NAMED AS YOURS"
_A_HOOK = "RUNS AS A HOOK"


def _shared_repo(tmp_path: Path) -> Path:
    """A tree with the unsaved work of two sessions: this one changed `mine.txt`; another changed
    `theirs.txt` and made `notes/theirs new.txt`."""
    repo = _init(tmp_path / "repo")
    for name in ("mine.txt", "theirs.txt", "calm.txt"):
        (repo / name).write_text("one\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "base")
    (repo / "mine.txt").write_text("my work\n", encoding="utf-8")
    (repo / "theirs.txt").write_text("their work\n", encoding="utf-8")
    (repo / "notes").mkdir()
    (repo / "notes" / "theirs new.txt").write_text("their note\n", encoding="utf-8")
    return repo


def _not_yours(done: "subprocess.CompletedProcess[str]") -> list[str]:
    """The files that the script says the session did not name, as it prints them."""
    lines = done.stdout.splitlines()
    at = next((n for n, line in enumerate(lines) if line.startswith(_NOT_YOURS)), None)
    if at is None:
        return []
    listed = [line.strip() for line in lines[at + 1 : -1] if line.startswith("  ")]
    assert f"{_NOT_YOURS}: {len(listed)} unsaved" in lines[at], lines[at]
    return listed


def test_unsaved_files_of_another_session_are_printed_by_name(tmp_path: Path) -> None:
    """Without a word on whose the files are, every unsaved one is named: a changed one and one that
    git does not know yet, wherever they lie and whatever the user set for `git status`."""
    repo = _shared_repo(tmp_path)
    _git(repo, "config", "status.showUntrackedFiles", "no")
    done = _backup(repo / "notes")
    assert done.returncode == 0, done.stderr
    for name in ("theirs.txt", "notes/theirs new.txt"):
        assert name in done.stdout, f"{name} is not named: {done.stdout}"
    assert "calm.txt" not in done.stdout
    assert _not_yours(done) == [
        "changed: mine.txt",
        "changed: theirs.txt",
        "untracked: notes/theirs new.txt",
    ]


@pytest.mark.parametrize("start", [".", "notes"], ids=["at-the-top", "in-a-subfolder"])
def test_a_file_that_the_session_names_as_its_own_is_left_out(
    tmp_path: Path, start: str
) -> None:
    repo = _shared_repo(tmp_path)
    mine = os.path.relpath(repo / "mine.txt", repo / start)
    done = _backup(repo / start, mine=(mine,))
    assert done.returncode == 0, done.stderr
    assert _not_yours(done) == [
        "changed: theirs.txt",
        "untracked: notes/theirs new.txt",
    ]


@pytest.mark.parametrize("setting", ["LITERAL", "GLOB", "NOGLOB", "ICASE"])
def test_a_setting_for_pathspecs_changes_no_answer(
    tmp_path: Path, setting: str
) -> None:
    """git refuses some pathspecs beside such a setting, and a run that ends there is no backup."""
    repo = _shared_repo(tmp_path)
    env = {**os.environ, f"GIT_{setting}_PATHSPECS": "1"}
    done = _backup(repo, env, mine=("mine.txt",))
    assert done.returncode == 0, done.stderr
    assert len(_not_yours(done)) == 2, done.stdout


def test_a_tree_with_nothing_of_another_session_gets_no_such_line(
    tmp_path: Path,
) -> None:
    """No foreign file, no question: a clean tree, and one whose unsaved files are all named."""
    repo = _shared_repo(tmp_path)
    named = _backup(repo, mine=("mine.txt", "theirs.txt", "notes"))
    assert named.returncode == 0, named.stderr
    assert _NOT_YOURS not in named.stdout
    clean = _init(tmp_path / "clean")
    _git(clean, "commit", "-q", "--allow-empty", "-m", "base")
    done = _backup(clean)
    assert done.returncode == 0, done.stderr
    assert _NOT_YOURS not in done.stdout


def test_a_second_mine_adds_to_the_first(tmp_path: Path) -> None:
    """Else the files behind the first one count as another session's, and the person is asked about
    this session's own work."""
    repo = _shared_repo(tmp_path)
    done = _backup(repo, mine=("mine.txt", "--mine", "theirs.txt"))
    assert done.returncode == 0, done.stderr
    assert _not_yours(done) == ["untracked: notes/theirs new.txt"]


def test_a_file_changed_inside_a_submodule_is_no_unsaved_file_here(
    tmp_path: Path,
) -> None:
    """A plain switch or stash of this repository leaves it alone, so nobody is asked about it. Once
    the submodule stands on another commit, that is a change here."""
    repo = _shared_repo(tmp_path)
    inner = _init(repo / "inner")
    (inner / "part.txt").write_text("one\n", encoding="utf-8")
    for place in (inner, repo):
        _git(place, "add", "." if place == inner else "inner")
        _git(place, "commit", "-q", "-m", "a part")
    (inner / "part.txt").write_text("their work\n", encoding="utf-8")
    assert b" M inner\n" in _git(repo, "status", "--porcelain").stdout, "control"
    done = _backup(repo, mine=("mine.txt",))
    assert done.returncode == 0, done.stderr
    assert _not_yours(done) == [
        "changed: theirs.txt",
        "untracked: notes/theirs new.txt",
    ]

    _git(inner, "commit", "-q", "-a", "-m", "their work")
    done = _backup(repo, mine=("mine.txt",), stamp="20260102T030405Z")
    assert done.returncode == 0, done.stderr
    assert "changed: inner" in _not_yours(done), done.stdout


def test_a_name_that_is_no_unsaved_file_is_said_and_hides_nothing(
    tmp_path: Path,
) -> None:
    """A misspelt name must not pass for a file that was looked at, nor may the first letters of
    a file that is unsaved or of its folder."""
    repo = _shared_repo(tmp_path)
    (repo / "notes" / "mine.txt").write_text("my note\n", encoding="utf-8")
    names = ("mine.txt", "notes/mine.txt", "calm.txt", "their.txt", "mine", "not")
    done = _backup(repo, mine=names)
    assert done.returncode == 0, done.stderr
    said = "--mine names what is not unsaved here: calm.txt, their.txt, mine, not"
    assert said in done.stdout.splitlines(), done.stdout
    assert len(_not_yours(done)) == 2, done.stdout


def test_a_pattern_behind_mine_is_a_name_and_hides_nothing(tmp_path: Path) -> None:
    """A shell that finds no match hands `*.txt` on as it stands. Read as a pattern it would take
    another session's files for this one's, and nobody would be asked about them."""
    repo = _shared_repo(tmp_path)
    done = _backup(repo, mine=("*.txt",))
    assert done.returncode == 0, done.stderr
    assert "not unsaved here: *.txt" in done.stdout
    assert len(_not_yours(done)) == 3, done.stdout


def test_a_renamed_file_is_printed_by_both_of_its_names(tmp_path: Path) -> None:
    """A switch or a stash meets both, so the session names both: one name alone leaves the other."""
    repo = _shared_repo(tmp_path)
    _git(repo, "mv", "calm.txt", "still.txt")
    others = ["changed: theirs.txt", "untracked: notes/theirs new.txt"]
    done = _backup(repo, mine=("mine.txt",))
    assert done.returncode == 0, done.stderr
    assert _not_yours(done) == ["changed: calm.txt", "changed: still.txt", *others]
    both = _backup(repo, mine=("mine.txt", "calm.txt", "still.txt"), stamp="second")
    assert both.returncode == 0, both.stderr
    assert _not_yours(both) == others


def test_a_run_says_which_repository_and_branch_it_looked_at(tmp_path: Path) -> None:
    """A team folder holds repositories of its own and tracks none of them. Started there, a run
    sees nothing of what stands unsaved in a service, so it says where it looked."""
    team = _init(tmp_path / "team")
    (team / ".gitignore").write_text("/*/\n", encoding="utf-8")
    service = _init(team / "billing")
    (service / "theirs.txt").write_text("one\n", encoding="utf-8")
    for repo, branch in ((team, "plans"), (service, "side/work")):
        _git(repo, "checkout", "-q", "-b", branch)
        _git(repo, "add", ".")
        _git(repo, "commit", "-q", "-m", "base")
    (service / "theirs.txt").write_text("their work\n", encoding="utf-8")
    above, inside = _backup(team), _backup(service)
    for done, repo, branch in ((above, team, "plans"), (inside, service, "side/work")):
        assert done.returncode == 0, done.stderr
        said = done.stdout.splitlines()[0]
        assert said == f"Looked at {repo.resolve()}, on the branch {branch}."
    assert _not_yours(above) == []
    assert _not_yours(inside) == ["changed: theirs.txt"]
    _git(service, "checkout", "-q", "--detach")
    (service / "src").mkdir()
    said = _backup(service / "src", stamp="second").stdout.splitlines()[0]
    assert said == f"Looked at {service.resolve()}, on no branch."


def test_a_run_leaves_the_index_as_it_is(tmp_path: Path) -> None:
    """git refreshes the index on the way through `status` and `diff`, and takes its lock for that:
    another session that commits here at this moment would fail."""
    repo = _shared_repo(tmp_path)
    # With another time git has to read the file again, and would note that it is the same.
    os.utime(repo / "calm.txt", (1, 1))
    index = repo / ".git" / "index"
    before = index.read_bytes()
    done = _backup(repo, mine=("mine.txt",))
    assert done.returncode == 0, done.stderr
    assert index.read_bytes() == before
    _git(repo, "status")
    assert index.read_bytes() != before, (
        "git had nothing to refresh, so this shows nothing"
    )


def test_the_backup_of_a_linked_worktree_outlives_it(tmp_path: Path) -> None:
    """What was moved aside lies in the backup folder too, and `git worktree remove` asks nobody."""
    repo = _shared_repo(tmp_path)
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", "-q", "-b", "side", str(linked))
    (linked / "calm.txt").write_text("in the worktree\n", encoding="utf-8")
    done = _backup(linked)
    assert done.returncode == 0, done.stderr
    printed = Path(done.stdout.strip().splitlines()[-1])
    assert printed.resolve() == _folder(repo).resolve()
    assert (printed / "branch-at-backup.txt").read_bytes() == b"side\n"
    _git(repo, "worktree", "remove", "--force", str(linked))
    assert b"in the worktree" in (printed / "unstaged-tracked.patch").read_bytes()


@pytest.mark.parametrize(("loose", "more"), [(60, 43), (18, 1)])
def test_many_files_are_cut_short_and_the_whole_list_is_in_the_folder(
    tmp_path: Path, loose: int, more: int
) -> None:
    """Twenty are printed. With one file more than that, that one is spoken of too."""
    repo = _shared_repo(tmp_path)
    for number in range(loose):
        (repo / "notes" / f"{number:02}.txt").write_text("loose\n", encoding="utf-8")
    done = _backup(repo)
    assert done.returncode == 0, done.stderr
    assert f"{_NOT_YOURS}: {loose + 3} unsaved" in done.stdout
    assert "notes/theirs new.txt" not in done.stdout
    assert f"  and {more} more in unsaved-files.txt" in done.stdout.splitlines()
    whole = (_folder(repo) / "unsaved-files.txt").read_text(encoding="utf-8")
    assert "?? notes/theirs new.txt\0" in whole and " M theirs.txt\0" in whole


def _runs_as_a_hook(done: "subprocess.CompletedProcess[str]") -> list[str]:
    """The files that the script says the host runs as hooks, as it prints them."""
    lines = done.stdout.splitlines()
    at = next((n for n, line in enumerate(lines) if line.startswith(_A_HOOK)), None)
    if at is None:
        return []
    listed = list(
        itertools.takewhile(lambda line: line.startswith("  "), lines[at + 1 :])
    )
    assert f"{_A_HOOK}: {len(listed)} file(s)" in lines[at], lines[at]
    return [line.strip() for line in listed]


def _hook(repo: Path, settings: str, command: str, says: str = "") -> None:
    """Let the host run `command` before each tool call, by the settings file of that name, and show
    the words `says` meanwhile."""
    hook = {"type": "command", "command": command, "statusMessage": says}
    text = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [hook]}]}}
    file = repo / ".claude" / settings
    file.parent.mkdir(exist_ok=True)
    file.write_text(json.dumps(text, ensure_ascii=False), encoding="utf-8")


def _loose(repo: Path, *names: str) -> None:
    for name in names:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text("pass\n", encoding="utf-8")


def test_a_file_that_the_host_runs_as_a_hook_is_named_whoever_made_it(
    tmp_path: Path,
) -> None:
    """Moved aside or stashed, such a file is missing at the next tool call of every session here:
    one that this session made, one of another session, by either settings file. A file whose name
    is only the end of a hook's name is none."""
    repo = _shared_repo(tmp_path)
    _loose(repo, ".claude/hooks/mine.py", ".claude/hooks/theirs.sh", "tools/guard.py")
    _hook(repo, "settings.json", 'python ".claude/hooks/mine.py"; tools/lifeguard.py')
    _hook(repo, "settings.local.json", "cd .claude/hooks && ./theirs.sh")
    done = _backup(repo, mine=("mine.txt", ".claude/hooks/mine.py"))
    assert done.returncode == 0, done.stderr
    assert _runs_as_a_hook(done) == [".claude/hooks/mine.py", ".claude/hooks/theirs.sh"]
    assert "untracked: tools/guard.py" in _not_yours(done)


@pytest.mark.parametrize(
    "command",
    [
        "python {file}",
        'python "$CLAUDE_PROJECT_DIR/{file}"',
        '"$CLAUDE_PROJECT_DIR"/{file} --strict',
        "bash -c '${{CLAUDE_PROJECT_DIR}}/{file}'",
        'python "%CLAUDE_PROJECT_DIR%\\{file}"',
        "python '{top}/{file}'",
        "python {file}; echo done",
        "python {file}&& echo done",
        "python {file}|tee log",
        "python {file}>log",
        "(python {file})",
    ],
)
def test_a_hook_that_git_ignores_is_named_by_the_path_in_its_command(
    tmp_path: Path, command: str
) -> None:
    """No other list of the script holds an ignored file. One that no hook runs stays unnamed, and
    so does a hook's file that a commit holds."""
    repo = _shared_repo(tmp_path)
    (repo / ".git" / "info" / "exclude").write_text("local/\n", encoding="utf-8")
    _loose(repo, "local/guard.py", "local/other.py")
    _hook(repo, "settings.json", command.format(file="local/guard.py", top=repo))
    _hook(repo, "settings.local.json", "cat calm.txt")
    done = _backup(repo / "notes")
    assert done.returncode == 0, done.stderr
    assert _runs_as_a_hook(done) == ["local/guard.py (git ignores it)"]


@pytest.mark.parametrize(
    ("command", "local"),
    [
        ('python "{outside}"', "python local/guard.py"),
        ('python "{outside}" local/guard.py', "cat calm.txt"),
    ],
    ids=["in-a-command-of-its-own", "in-the-same-command"],
)
def test_a_hook_outside_the_repository_hides_none_inside_it(
    tmp_path: Path, command: str, local: str
) -> None:
    repo = _shared_repo(tmp_path)
    (repo / ".git" / "info" / "exclude").write_text("local/\n", encoding="utf-8")
    _loose(tmp_path, "everywhere.py")
    _loose(repo, "local/guard.py")
    outside = (tmp_path / "everywhere.py").as_posix()
    _hook(repo, "settings.json", command.format(outside=outside))
    _hook(repo, "settings.local.json", local)
    done = _backup(repo)
    assert done.returncode == 0, done.stderr
    assert _runs_as_a_hook(done) == ["local/guard.py (git ignores it)"]


def test_the_settings_are_read_as_utf_8_whatever_the_system_reads_by_itself(
    tmp_path: Path,
) -> None:
    """Windows has a code page of its own, and elsewhere the locale decides. Read with one that lacks
    a letter of the hook's words, the whole file would count as naming no hook."""
    repo = _shared_repo(tmp_path)
    _loose(repo, "tools/guard.py")
    _hook(repo, "settings.json", "python tools/guard.py", says="Идёт проверка с начала")
    plain = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    done = _backup(repo, {**os.environ, **plain})
    assert done.returncode == 0, done.stderr
    assert _runs_as_a_hook(done) == ["tools/guard.py"]


def test_an_ignored_hook_with_a_name_outside_ascii_is_named(tmp_path: Path) -> None:
    """It is looked for by the name in the settings, so one read wrongly is the name of no file."""
    repo = _shared_repo(tmp_path)
    (repo / ".git" / "info" / "exclude").write_text("local/\n", encoding="utf-8")
    _loose(repo, "local/сторож.py")
    _hook(repo, "settings.json", "python local/сторож.py")
    done = _backup(repo)
    assert done.returncode == 0, done.stderr
    assert _runs_as_a_hook(done) == ["local/сторож.py (git ignores it)"]


def test_a_tree_whose_hooks_are_all_committed_gets_no_such_line(tmp_path: Path) -> None:
    repo = _shared_repo(tmp_path)
    _loose(repo, "tools/guard.py")
    _hook(repo, "settings.json", "python tools/guard.py")
    _git(repo, "add", "tools", ".claude")
    _git(repo, "commit", "-q", "-m", "a hook")
    done = _backup(repo)
    assert done.returncode == 0, done.stderr
    assert _A_HOOK not in done.stdout


def test_a_second_run_with_the_same_stamp_refuses_and_leaves_the_first_backup_intact(
    tmp_path: Path,
) -> None:
    repo = _working_repo(tmp_path)
    assert _backup(repo).returncode == 0
    before = _hashes(_folder(repo))
    (repo / "tracked.txt").write_text(
        "changed between the two runs\n", encoding="utf-8"
    )
    second = _backup(repo)
    assert second.returncode != 0
    assert second.stdout == "", "a refused run must not print a folder to quote"
    assert "already exists" in second.stderr
    assert _hashes(_folder(repo)) == before


def test_a_failing_step_exits_non_zero_prints_no_path_and_says_the_folder_is_incomplete(
    tmp_path: Path,
) -> None:
    repo = _init(tmp_path / "unborn")  # no commit, so `git rev-parse HEAD` fails midway
    done = _backup(repo)
    assert done.returncode == 1
    assert done.stdout == ""
    assert "INCOMPLETE" in done.stderr and "rev-parse" in done.stderr
    left = _folder(repo)
    assert (left / "stash-list.txt").is_file()
    assert not (left / "head-at-backup.txt").exists()


def test_the_script_says_what_it_does_not_save_before_it_prints_the_folder(
    tmp_path: Path,
) -> None:
    done = _backup(_working_repo(tmp_path))
    assert done.returncode == 0, done.stderr
    *said, _path = done.stdout.strip().splitlines()
    not_saved = next((line for line in said if line.startswith("NOT saved")), "")
    assert "untracked" in not_saved and "--include-untracked" in not_saved
    assert "ignored" in not_saved


def _fenced_blocks(markdown: str) -> list[str]:
    return re.findall(
        r"^```[^\n]*\n(.*?)^```", markdown, flags=re.DOTALL | re.MULTILINE
    )


def _assignment_led(block: str) -> list[str]:
    """Lines that open with `NAME=value`: the shape a shell guard denies as a command start."""
    return [
        line
        for line in block.splitlines()
        if re.match(r"\s*[A-Za-z_][A-Za-z0-9_]*=", line)
    ]


def test_the_assignment_detector_sees_the_old_block_shape() -> None:
    assert _assignment_led('D="x"\nmkdir -p "$D"\ngit diff > "$D/a.patch"') == ['D="x"']
    assert (
        _assignment_led('python -B "${CLAUDE_SKILL_DIR}/scripts/x.py" <branch>') == []
    )


def test_the_skill_prints_one_command_that_starts_with_the_script() -> None:
    text = (_SKILL / "SKILL.md").read_text(encoding="utf-8")
    blocks = _fenced_blocks(text)
    naming = [block for block in blocks if "pre_switch_backup.py" in block]
    assert len(naming) == 1, f"{len(naming)} fenced blocks name the backup script"
    first = next(line for line in naming[0].splitlines() if line.strip())
    assert first.startswith(
        f'{FORM} "${{CLAUDE_SKILL_DIR}}/scripts/pre_switch_backup.py" '
    )
    assert _SCRIPT.is_file(), "the printed command points at a script that is not there"
    offenders = [line for block in blocks for line in _assignment_led(block)]
    assert offenders == [], f"a printed block opens with an assignment: {offenders}"
    assert ".ai/pre-switch-backups" not in text, (
        "the backup folder is not under .ai/ any more"
    )
