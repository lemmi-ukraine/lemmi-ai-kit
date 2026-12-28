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
    repo: Path, env: dict[str, str] | None = None
) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), _BRANCH, "--stamp", _STAMP],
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
    repo, left = _stopped_merge(tmp_path)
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
