"""`learnings-file`: the one store file a session writes its lessons to, picked and created for it.

A session calls `learnings-file --task <slug>` (or `--topic <topic>` with no task) once, at its first
lesson, and writes only to the path it prints. It picks `.ai/learnings/<slug>.md` when that file is
absent and the tip of no ref holds it, creating it exclusively, or when it holds no uncommitted
change (an untracked file is one, and a file git cannot answer for is held); otherwise it gives the
first part file `<slug>--2.md` to `<slug>--9.md` that is there with no uncommitted change, or is
absent on every ref too and is created exclusively, and with all eight taken it creates no file and
exits 1. A folder it cannot read or
create exits 2, as a usage error does, before anything is written.

WHAT KEEPS IT HONEST. These drive the real command in real temporary folders, real git repositories
among them, and the session's part (appending the lesson) is done by the test as a session does it.
Every row checks the files it must leave alone byte for byte, and every refusal checks that no file
appeared. The two races run real processes started together, in a loop whose round count is
asserted above zero; the end state they assert holds for every interleaving, and the failed
exclusive create they depend on is reached deterministically: for a part file by the row whose part
files 2 to 8 are taken, and for the default file by the row whose peer creates it in the window
before this call's create.
"""

import os
import shlex
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from test_kit_project import (
    NO_BLOCK,
    OUTSIDE_LINK,
    OVER_THE_LIMIT,
    TEAM_BLOCK_CLAUDE,
    linked_worktree,
    refuse,
    specs_layout_with_an_unread_map,
    specs_team_layout,
    team_folder_inside,
    team_layout,
    team_repository,
)
from test_lint_learnings_store import commit_all, write_files

from lemmi_ai_kit import cli
from lemmi_ai_kit.checks import find_project_root
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.workspace import find_team_map

_SLUG = "alpha-task"
_FOLDER = ".ai/learnings"
_DEFAULT = f"{_FOLDER}/{_SLUG}.md"
_PEER = "## Common Pitfalls\n\n" + (
    "### [2026-12-01] A peer's lesson\n- **Context**: a peer\n- **Finding**: f\n"
    "- **Impact**: i\n- **Category**: pitfall\n\n"
)
_COMMITTED = "## Common Pitfalls\n\n" + (
    "### [2026-11-30] An earlier lesson\n- **Context**: an earlier task\n"
    "- **Finding**: f\n- **Impact**: i\n- **Category**: pitfall\n\n"
)


def _lesson(title: str) -> str:
    return (
        f"### [2026-12-01] {title}\n- **Context**: this session\n- **Finding**: f\n"
        "- **Impact**: i\n- **Category**: pitfall\n\n"
    )


def _part(number: int) -> str:
    return f"{_FOLDER}/{_SLUG}--{number}.md"


def _pick(
    capsys: pytest.CaptureFixture[str], root: Path, *flags: str
) -> tuple[int, str]:
    code = main(["learnings-file", *flags, "--project", str(root)])
    return code, capsys.readouterr().out


def _files(root: Path) -> dict[str, bytes]:
    """Every file under `root` outside `.git`, with its bytes."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def _folders(root: Path) -> set[str]:
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_dir() and ".git" not in path.relative_to(root).parts
    }


def _repo(root: Path, files: dict[str, str]) -> Path:
    """A committed project holding `files`, and a README so the first commit is never empty."""
    return commit_all(write_files(root, {"README.md": "# project\n", **files}))


def _append(root: Path, relative: str, text: str) -> None:
    """Add `text` as it is: with no `newline`, text mode writes CRLF on Windows, and the cases
    compare the file's bytes and commit them."""
    path = root.joinpath(*relative.split("/"))
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(text)


def _not_a_checkout(root: Path, ceiling: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`root` with no git answering for it. `GIT_CEILING_DIRECTORIES` is an input git reads, set
    as process state: it stops git looking for a checkout above the folder, so the answer does
    not depend on where this machine keeps its temporary files. The premise is asserted."""
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(ceiling))
    probe = subprocess.run(
        ["git", "rev-parse", "--git-dir"], cwd=root, capture_output=True, check=False
    )
    assert probe.returncode != 0, "this folder must not be inside a git checkout"
    return root


# --- TC-118: the default file, absent and committed clean --------------------------------------


def test_an_absent_default_file_is_created_and_a_committed_clean_one_is_appended_to(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-118, rows 1 and 2."""
    root = _repo(tmp_path / "absent", {})
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_DEFAULT}\n")
    assert _files(root) == {**before, _DEFAULT: b""}, "it creates the one file, empty"
    _append(root, _DEFAULT, "## Common Pitfalls\n\n" + _lesson("Row one"))
    assert set(_files(root)) - set(before) == {_DEFAULT}

    root = _repo(tmp_path / "clean", {_DEFAULT: _COMMITTED})
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_DEFAULT}\n")
    assert _files(root) == before, "a clean default file is used as it is"
    _append(root, _DEFAULT, _lesson("Row two"))
    after = _files(root)[_DEFAULT]
    assert after.startswith(_COMMITTED.encode("utf-8"))
    assert after == (_COMMITTED + _lesson("Row two")).encode("utf-8")


# --- TC-119 and TC-155: a held default file ----------------------------------------------------


@pytest.mark.parametrize(
    "held",
    ["a peer's uncommitted change", "never committed", "ignored", "no git answers"],
)
def test_a_held_default_file_sends_the_lesson_to_the_first_part_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    held: str,
) -> None:
    """TC-119 (rows 3 and 5) and TC-155 (row 8): the default file is left byte-identical, the
    peer's lines kept, and the lesson goes to `<slug>--2.md`. A file git ignores is held too: no
    commit holds its lines, so a peer may be writing them (a detail beyond the design's
    `git status --porcelain -- <file>`, which lists no ignored file)."""
    if held == "a peer's uncommitted change":
        root = _repo(tmp_path / "project", {_DEFAULT: _COMMITTED})
        _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    elif held == "never committed":
        root = _repo(tmp_path / "project", {})
        write_files(root, {_DEFAULT: _PEER})
    elif held == "ignored":
        root = _repo(tmp_path / "project", {".gitignore": f"{_FOLDER}/\n"})
        write_files(root, {_DEFAULT: _PEER})
        probe = subprocess.run(
            ["git", "-C", str(root), "check-ignore", "-q", _DEFAULT], check=False
        )
        assert probe.returncode == 0, "the premise: git ignores the default file"
    else:
        root = _not_a_checkout(tmp_path / "project", tmp_path, monkeypatch)
        write_files(root, {_DEFAULT: _COMMITTED})
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_part(2)}\n")
    assert _files(root) == {**before, _part(2): b""}
    _append(root, _part(2), "## Common Pitfalls\n\n" + _lesson("Mine"))
    assert _files(root)[_DEFAULT] == before[_DEFAULT]


# --- TC-120: the last part file, and none left ---------------------------------------------------


def test_the_ninth_part_file_is_the_last_and_with_none_free_nothing_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-120, rows 6 and 7: with parts 2 to 8 taken it creates `--9`; with 2 to 9 taken it
    creates and changes nothing, names the slug and the taken parts, and exits 1. A part is taken
    when it holds a change no commit holds, committed before or not."""
    root = _repo(tmp_path, {_DEFAULT: _COMMITTED, _part(2): "part 2\n"})
    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    _append(root, _part(2), "a peer's line\n")
    write_files(root, {_part(number): f"part {number}\n" for number in range(3, 9)})
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_part(9)}\n")
    assert _files(root) == {**before, _part(9): b""}

    write_files(root, {_part(9): "part 9\n"})
    before = _files(root)
    folders = _folders(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert code == 1, out
    assert _files(root) == before
    assert _folders(root) == folders
    assert out.startswith("no file picked: "), out
    assert f"'{_SLUG}'" in out
    assert "2 to 9" in out and "all taken" in out


_CHANGED = "holds a change no commit holds"


@pytest.mark.parametrize(
    ("default", "reason"),
    [
        ("an uncommitted change", _CHANGED),
        ("a folder", "is no regular file"),
        ("a link that names nothing", "is no regular file"),
        ("git cannot answer", "could not be checked"),
    ],
)
def test_with_every_part_file_taken_the_refusal_says_what_was_checked(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    default: str,
    reason: str,
) -> None:
    """The cold read's Minor F9: with parts 2 to 9 taken, the exit-1 reason names what the run
    found at the default path, as it decided on it: a change no commit holds, something there
    that is no regular file, or a git that could not answer. Must not say "holds a change no
    commit holds" of a folder, a link that names nothing or an unanswered git."""
    if default == "git cannot answer":
        root = _not_a_checkout(tmp_path / "project", tmp_path, monkeypatch)
        write_files(root, {_DEFAULT: _COMMITTED})
    else:
        root = _repo(tmp_path / "project", {_DEFAULT: _COMMITTED})
    write_files(root, {_part(n): f"part {n}\n" for n in range(2, 10)})
    path = root.joinpath(*_DEFAULT.split("/"))
    if default == "an uncommitted change":
        _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    elif default == "a folder":
        path.unlink()
        path.mkdir()
    elif default == "a link that names nothing":
        path.unlink()
        try:
            path.symlink_to("nowhere.md")
        except (OSError, NotImplementedError) as error:
            pytest.skip(
                f"this platform cannot make a symbolic link ({type(error).__name__})"
            )

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert code == 1, out
    assert out.startswith("no file picked: "), out
    assert f"{_DEFAULT} {reason}" in out, out
    if reason != _CHANGED:
        assert _CHANGED not in out, out


# --- a name the tip of a ref holds: a file made here would stop that branch's merge --------------

_ON_THE_BRANCH = "## Common Pitfalls\n\n" + _lesson("The other branch's lesson")


def _run_git(root: Path, *args: str) -> str:
    """`git <args>` in `root`, with an identity of its own; fails loudly when git refuses."""
    identity = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid")
    done = subprocess.run(
        ["git", "-C", str(root), *identity, "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"git {' '.join(args)} failed: {done.stderr}"
    return done.stdout.strip()


def _on_a_branch(root: Path, branch: str, *paths: str) -> str:
    """Commit `paths` on a new branch of the repository at `root`, and go back to the branch that
    was checked out, which holds none of them. Returns the new branch's commit."""
    _run_git(root, "checkout", "-q", "-b", branch)
    write_files(root, dict.fromkeys(paths, _ON_THE_BRANCH))
    _run_git(root, "add", "--", *paths)
    _run_git(root, "commit", "-q", "-m", f"lessons on {branch}")
    tip = _run_git(root, "rev-parse", "HEAD")
    _run_git(root, "checkout", "-q", "-")
    assert not any(root.joinpath(*path.split("/")).exists() for path in paths)
    return tip


def _pick_with_err(
    capsys: pytest.CaptureFixture[str], root: Path, *flags: str
) -> tuple[int, str, str]:
    code = main(["learnings-file", *flags, "--project", str(root)])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_the_branch_that_holds_the_name_still_merges_after_the_command_ran(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The fault itself: the task's file is on another branch and absent here. A file made here
    under that name is untracked, so git refuses the merge ("untracked working tree files would be
    overwritten"), and a session may not remove it."""
    root = _repo(tmp_path, {})
    _on_a_branch(root, "task", _DEFAULT)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)
    assert code == 0, out
    _append(root, out.strip(), "## Common Pitfalls\n\n" + _lesson("Mine"))
    _run_git(root, "merge", "-q", "--no-edit", "task")

    assert (out, err) == (f"{_part(2)}\n", "")
    assert _files(root)[_DEFAULT] == _ON_THE_BRANCH.encode("utf-8")
    assert b"Mine" in _files(root)[_part(2)]


@pytest.mark.parametrize(
    "ref",
    [
        "refs/heads/task",
        "refs/remotes/origin/task",
        "refs/backups/2026-12-01/task",
        "refs/tags/task",
    ],
)
def test_a_name_the_tip_of_any_one_ref_holds_is_taken(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ref: str
) -> None:
    """The one ref that holds the name is a local branch, a remote-tracking one, a backup, or an
    annotated tag, whose own object is no commit."""
    root = _repo(tmp_path, {})
    tip = _on_a_branch(root, "made-here", _DEFAULT)
    _run_git(root, "branch", "-q", "-D", "made-here")
    if ref.startswith("refs/tags/"):
        _run_git(root, "tag", "-a", "-m", "a tag", "task", tip)
    else:
        _run_git(root, "update-ref", ref, tip)
    assert _run_git(root, "for-each-ref", "--format=%(refname)", ref) == ref
    before = _files(root)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_part(2)}\n", "")
    assert _files(root) == {**before, _part(2): b""}


def test_a_part_a_ref_holds_is_taken_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The default on one branch and part 2 on another give part 3; with every name on a branch no
    file is made, the exit code is 1, and the reason says that a ref holds the default file."""
    root = _repo(tmp_path, {})
    _on_a_branch(root, "first", _DEFAULT)
    _on_a_branch(root, "second", _part(2))

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_part(3)}\n", "")

    root.joinpath(*_part(3).split("/")).unlink()
    _on_a_branch(root, "third", *(_part(number) for number in range(3, 10)))
    before = _files(root)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, err) == (1, ""), out
    assert _files(root) == before
    assert out.startswith("no file picked: "), out
    assert "2 to 9" in out and "all taken" in out, out
    assert f"{_DEFAULT} is not here, but the tip of a branch" in out, out
    assert _CHANGED not in out, out


def test_a_part_a_ref_holds_is_taken_too_while_the_default_file_is_here(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The second session on one task: the first one's file is here and not committed, and part 2 is
    on a branch, so part 3 is free."""
    root = _repo(tmp_path, {})
    _on_a_branch(root, "second", _part(2))
    write_files(root, {_DEFAULT: _PEER})
    before = _files(root)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_part(3)}\n", "")
    assert _files(root) == {**before, _part(3): b""}


def test_each_later_session_gets_the_one_part_file_that_is_here_and_committed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The task's file stands on another branch only, and ten sessions here write a lesson and
    commit it, one after the other. All get the one part file, as all would get the default file,
    so the names never run out, and the other branch still merges."""
    root = _repo(tmp_path, {})
    _on_a_branch(root, "task", _DEFAULT)
    before = set(_files(root))
    titles = [f"Session {number}" for number in range(1, 11)]

    for number, title in enumerate(titles):
        code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)
        assert (code, out, err) == (0, f"{_part(2)}\n", ""), title
        _append(root, _part(2), ("" if number else "## Notes\n\n") + _lesson(title))
        _run_git(root, "add", "--", _part(2))
        _run_git(root, "commit", "-q", "-m", title)

    assert set(_files(root)) == {*before, _part(2)}
    held = _files(root)[_part(2)].decode("utf-8")
    assert [title for title in titles if f"] {title}\n" in held] == titles
    _run_git(root, "merge", "-q", "--no-edit", "task")


def test_a_clean_part_file_is_given_past_the_names_that_are_taken(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The default file is only on a branch and so is part 2, part 3 holds a peer's uncommitted
    line, part 4 is here and committed: part 4 is given as it is, and nothing is created."""
    root = _repo(tmp_path, {_part(3): _COMMITTED, _part(4): _COMMITTED})
    _on_a_branch(root, "task", _DEFAULT, _part(2))
    _append(root, _part(3), _lesson("A peer's uncommitted lesson"))
    before = _files(root)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_part(4)}\n", "")
    assert _files(root) == before


def test_a_clean_part_file_that_another_branch_holds_with_other_lines_is_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What another ref holds matters only for a file that is not here: git knows this one, so once
    the session's lines are committed, a switch to that branch and back works and keeps them."""
    root = _repo(tmp_path, {_DEFAULT: _COMMITTED, _part(2): _COMMITTED})
    home = _run_git(root, "rev-parse", "--abbrev-ref", "HEAD")
    _run_git(root, "checkout", "-q", "-b", "other")
    write_files(root, {_part(2): _ON_THE_BRANCH})
    _run_git(root, "commit", "-q", "-m", "other lines", "--", _part(2))
    _run_git(root, "checkout", "-q", home)
    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_part(2)}\n", "")
    _append(root, _part(2), _lesson("Mine"))
    _run_git(root, "commit", "-q", "-m", "my lesson", "--", _DEFAULT, _part(2))
    _run_git(root, "checkout", "-q", "other")
    assert _files(root)[_part(2)] == _ON_THE_BRANCH.encode("utf-8")
    _run_git(root, "checkout", "-q", home)
    assert _files(root)[_part(2)] == (_COMMITTED + _lesson("Mine")).encode("utf-8")


def test_a_file_of_that_name_in_another_folder_of_a_ref_takes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The folders above the store, those beside it and one inside it are not the store."""
    root = _repo(tmp_path, {})
    folders = ("", ".ai/", ".ai/handoffs/", "docs/learnings/", f"{_FOLDER}/old/")
    _on_a_branch(root, "task", *(f"{folder}{_SLUG}.md" for folder in folders))

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_DEFAULT}\n", "")


def test_a_ref_on_which_ai_is_a_submodule_holds_no_name_and_nothing_is_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The entry `.ai` of that tip names a commit of another repository, which is never here."""
    root = _repo(tmp_path, {})
    _run_git(root, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},.ai")
    tree = _run_git(root, "write-tree")
    _run_git(root, "read-tree", "HEAD")
    commit = _run_git(root, "commit-tree", "-m", "a submodule", tree)
    _run_git(root, "update-ref", "refs/heads/other", commit)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_DEFAULT}\n", "")


def test_a_name_removed_on_every_tip_is_free_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the tips count, not the history: a clean-up that removed the file everywhere frees its
    name."""
    root = _repo(tmp_path, {})
    _on_a_branch(root, "task", _DEFAULT)
    _run_git(root, "merge", "-q", "--ff-only", "task")
    _run_git(root, "rm", "-q", "--", _DEFAULT)
    _run_git(root, "commit", "-q", "-m", "a clean-up")
    _run_git(root, "branch", "-q", "-f", "task", "HEAD")
    assert _run_git(root, "log", "--all", "--format=%s", "--", _DEFAULT) != ""

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_DEFAULT}\n", "")


def test_outside_a_git_repository_an_absent_name_is_free_and_nothing_is_said(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _not_a_checkout(tmp_path / "project", tmp_path, monkeypatch)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_DEFAULT}\n", "")


def test_the_dated_file_of_a_topic_follows_the_same_rule(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The branch holds the topic's file of today and of tomorrow, so a midnight does not fail
    it."""
    root = _repo(tmp_path, {})
    days = [(date.today() + timedelta(days=more)).isoformat() for more in (0, 1)]
    _on_a_branch(root, "task", *(f"{_FOLDER}/{day}-beta-topic.md" for day in days))

    code, out, err = _pick_with_err(capsys, root, "--topic", "beta-topic")

    assert (code, err) == (0, ""), out
    assert out in {f"{_FOLDER}/{day}-beta-topic--2.md\n" for day in days}


def test_a_project_below_the_top_of_its_repository_asks_for_its_own_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A monorepo: a branch holds the name in the store of the service folder. Twin: a branch
    holds it in the store at the top alone, which is another project's, so it is free."""
    service = "services/orders"
    rows = (
        ("held", f"{service}/{_DEFAULT}", _part(2)),
        ("free", _DEFAULT, _DEFAULT),
    )
    for name, held, picked in rows:
        root = _repo(tmp_path / name, {f"{service}/.ai/keep.md": "kept\n"})
        _on_a_branch(root, "task", held)

        code, out, err = _pick_with_err(capsys, root / service, "--task", _SLUG)

        assert (code, out, err) == (0, f"{picked}\n", ""), held


def test_the_refs_asked_are_those_of_the_repository_that_holds_the_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A listed service's lessons go to its team project, a repository of its own. A branch of the
    service that holds the name takes nothing there; one of the team project does. Git's own
    variables, which a git hook that starts the command sets, point at the service, and change
    neither answer."""
    ws = specs_team_layout(tmp_path)
    orders, specs = ws / "orders", ws / "specs"
    commit_all(specs)
    _repo(orders, {})
    _on_a_branch(orders, "task", _TEAM_FILE)
    assert not (orders / ".ai").exists(), "a service with .ai/ keeps its own lessons"
    store = specs / ".ai" / "learnings"
    monkeypatch.setenv("GIT_DIR", str(orders / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(orders))

    code, out, _ = _team_pick(capsys, orders)

    assert (code, out) == (0, [str(store / f"{_TEAM_TASK}.md")])

    (store / f"{_TEAM_TASK}.md").unlink()
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_WORK_TREE")
    _on_a_branch(specs, "task", _TEAM_FILE)
    monkeypatch.setenv("GIT_DIR", str(orders / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(orders))

    code, out, _ = _team_pick(capsys, orders)

    assert (code, out) == (0, [str(store / f"{_TEAM_TASK}--2.md")])


def _partial_clone(source: Path, folder: Path, kept_out: str) -> Path:
    """A clone of `source` at `folder` made with `--filter=<kept_out>`."""
    _run_git(source, "config", "uploadpack.allowFilter", "true")
    options = ("--no-local", f"--filter={kept_out}")
    _run_git(source, "clone", "-q", *options, source.as_uri(), str(folder))
    return folder


def _held_here(root: Path, name: str) -> bool:
    """Whether the object `name` is in the repository at `root`, asked without a fetch."""
    done = subprocess.run(
        ["git", "-C", str(root), "cat-file", "-e", name],
        capture_output=True,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "_"},
        check=False,
    )
    return done.returncode == 0


def test_a_clone_without_file_contents_still_sees_the_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """In a clone made with `--filter=blob:none` git answers `missing` for a file of another
    branch by its name, since its content is not here. Its folder is here, and lists the name.
    Nothing is fetched."""
    source = _repo(tmp_path / "source", {})
    _on_a_branch(source, "task", _DEFAULT)
    root = _partial_clone(source, tmp_path / "clone", "blob:none")
    content = f"origin/task:{_DEFAULT}"
    assert not _held_here(root, content), "the premise: the content is not here"

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out, err) == (0, f"{_part(2)}\n", "")
    assert not _held_here(root, content), "the command fetched it"


# Clones that lack a folder on the way to the branch's file: the filter, and the first one missing.
_NO_FOLDERS = {
    "a clone without folders": ("tree:0", "origin/task^{tree}"),
    "a clone with the top folders alone": ("tree:1", "origin/task:.ai"),
    "a clone without the store's folder": ("tree:2", f"origin/task:{_FOLDER}"),
}


@pytest.mark.parametrize(
    "why", ["a ref's commit is gone", *_NO_FOLDERS, "no git program"]
)
def test_when_git_cannot_say_what_the_refs_hold_the_working_tree_decides_and_one_line_says_so(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    why: str,
) -> None:
    """The pick is the one of a run that asks no ref, exit 0, and stderr holds one line."""
    root = _repo(tmp_path / "source", {})
    if why in _NO_FOLDERS:
        kept_out, missing = _NO_FOLDERS[why]
        _on_a_branch(root, "task", _DEFAULT)
        root = _partial_clone(root, tmp_path / "clone", kept_out)
        assert not _held_here(root, missing)
    elif why == "a ref's commit is gone":
        ref = _run_git(root, "rev-parse", "--git-path", "refs/heads/gone")
        (root / ref).write_text("1" * 40 + "\n", encoding="utf-8", newline="\n")
    else:
        (tmp_path / "empty").mkdir()
        # The PATH the lookup of git reads: a folder that holds no program.
        monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_DEFAULT}\n"), err
    (line,) = err.splitlines()
    assert line.startswith("note: "), line
    assert "another branch" in line, line


# --- how git is asked about a file that is here: it starts no program, in the project's repository --

# The settings of a repository that can name a program for this question, each with the file the
# command then picks. `-c` cannot switch off a filter with `=` in its name, so git is not asked.
_NAMES_A_PROGRAM = {
    "core.fsmonitor": _DEFAULT,
    "filter.planted.clean": _DEFAULT,
    "filter.planted.process": _DEFAULT,
    "filter.a=b.clean": _part(2),
    "remote.origin.uploadpack": _DEFAULT,
}


def _program(path: Path, body: str) -> str:
    """A shell script at `path`, as a git setting names it."""
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8", newline="\n")
    path.chmod(0o755)
    return shlex.quote(path.as_posix())


def _changed_since_git_looked(root: Path, *names: str) -> None:
    """Give the default file, or each of `names`, another time than the one git noted, so that git
    reads it again."""
    for name in names or (_DEFAULT,):
        path = root.joinpath(*name.split("/"))
        earlier = path.stat().st_mtime - 5
        os.utime(path, (earlier, earlier))


def _filtered(root: Path, files: dict[str, str], covers: str = "*.md") -> Path:
    """A project whose files that match `covers` go through a filter in real use, such as one that
    encrypts: git keeps another form of each than the one here. `files` are committed, and git's own
    note of them is right."""
    _repo(root, {".gitattributes": f"{covers} filter=turned\n"})
    turn = _program(root / ".git" / "turn.sh", "tr 'a-z' 'n-za-m'")
    for key, value in {"clean": turn, "smudge": turn, "required": "true"}.items():
        _run_git(root, "config", f"filter.turned.{key}", value)
    write_files(root, files)
    # Older than the index: git reads a file again that is as new as its note.
    _changed_since_git_looked(root, *files)
    _run_git(root, "add", "-A")
    _run_git(root, "commit", "-q", "-m", "lessons")
    return root


@pytest.mark.parametrize("setting", _NAMES_A_PROGRAM)
def test_no_program_that_the_projects_git_settings_name_is_started(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    setting: str,
) -> None:
    """A project unpacked from an archive brings its `.git/config` along. The program planted there
    only leaves a mark. The control, a plain `git status`, starts it."""
    name = "a=b" if "=" in setting else "planted"
    attributes = {".gitattributes": f"*.md filter={name}\n"}
    root = _repo(tmp_path / "project", {_DEFAULT: _COMMITTED, **attributes})
    mark = tmp_path / "started"
    program = _program(tmp_path / "planted.sh", f": > {shlex.quote(mark.as_posix())}")
    settings = {setting: program}
    if setting.startswith("filter."):
        settings[f"filter.{name}.required"] = "true"
    if setting == "remote.origin.uploadpack":
        # The committed content is not here, as in a partial clone. Git reads it for its line ends,
        # and would fetch it.
        gone = _run_git(root, "rev-parse", f"HEAD:{_DEFAULT}")
        (root / ".git" / "objects" / gone[:2] / gone[2:]).unlink()
        settings |= {
            "core.autocrlf": "true",
            "core.repositoryFormatVersion": "1",
            "extensions.partialClone": "origin",
            "remote.origin.promisor": "true",
            "remote.origin.url": root.as_uri(),
        }
    for key, value in settings.items():
        _run_git(root, "config", key, value)
    _changed_since_git_looked(root)
    # `git config` alone reads the file it names, so a list of the filters would miss these.
    monkeypatch.setenv("GIT_CONFIG", os.devnull)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert not mark.exists(), "the command started the program"
    assert (code, out, err) == (0, f"{_NAMES_A_PROGRAM[setting]}\n", "")
    subprocess.run(["git", "status"], cwd=root, capture_output=True, check=False)
    assert mark.exists(), "the premise: git starts it"


def test_a_git_folder_in_the_projects_own_folder_starts_no_program_either(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The project is a folder below its repository's top and holds what a `.git` holds, `HEAD` and
    `config` among it: git takes it for a repository of its own and reads its settings. Such files
    can come with a clone, as any others."""
    top = _repo(tmp_path / "mono", {f"service/{_DEFAULT}": _COMMITTED})
    root = write_files(top / "service", {".gitattributes": "*.md filter=planted\n"})
    mark = tmp_path / "started"
    program = _program(tmp_path / "planted.sh", f": > {shlex.quote(mark.as_posix())}")
    _run_git(root, "init", "-q", "--bare", ".")
    _run_git(root, "config", "core.bare", "false")
    _run_git(root, "config", "core.worktree", str(root))
    _run_git(root, "add", _DEFAULT)
    _run_git(root, "commit", "-q", "-m", "a lesson")
    _run_git(root, "config", "filter.planted.clean", program)
    _changed_since_git_looked(root)

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    assert not mark.exists(), "the command started the program"
    assert (code, out, err) == (0, f"{_DEFAULT}\n", "")
    subprocess.run(["git", "status"], cwd=root, capture_output=True, check=False)
    assert mark.exists(), "the premise: git starts it"


def test_a_peers_change_holds_the_file_of_a_project_typed_in_other_letter_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A disk that ignores letter case opens `service` as the folder `Service`; git compares the
    paths it is asked about letter by letter."""
    top = _repo(tmp_path, {f"Service/{_DEFAULT}": _COMMITTED})
    _append(top / "Service", _DEFAULT, _lesson("A peer's uncommitted lesson"))
    typed = top / "service"
    if not typed.is_dir():
        pytest.skip("this disk tells letter case apart, so the path names nothing")

    held = (0, f"{_part(2)}\n", "")
    assert _pick_with_err(capsys, typed, "--task", _SLUG) == held


def test_a_change_in_a_folder_that_the_projects_name_matches_does_not_hold_its_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A project in a folder of its repository, `a[1]`, which as a pattern names `a1` too."""
    top = _repo(tmp_path, {f"{name}/{_DEFAULT}": _COMMITTED for name in ("a[1]", "a1")})
    _append(top / "a1", _DEFAULT, _lesson("A peer's uncommitted lesson"))

    default = (0, f"{_DEFAULT}\n", "")
    assert _pick_with_err(capsys, top / "a[1]", "--task", _SLUG) == default


def test_a_change_in_a_file_that_the_name_behind_a_link_matches_does_not_hold_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The default file is a link to `real[1].md`, which as a pattern names `real1.md` too."""
    names = ("real[1].md", "real1.md")
    root = _repo(tmp_path, {f"docs/{name}": _COMMITTED for name in names})
    _linked(root, _DEFAULT, "../../docs/real[1].md")
    _repo(root, {})
    _append(root, "docs/real1.md", _lesson("A peer's uncommitted lesson"))
    given = _pick_with_err(capsys, root, "--task", _SLUG)
    assert given == (0, f"{_DEFAULT}\n", "")

    _append(root, "docs/real[1].md", _lesson("A peer's uncommitted lesson"))
    given = _pick_with_err(capsys, root, "--task", _SLUG)
    assert given == (0, f"{_part(2)}\n", "")


def _linked(root: Path, name: str, to: str) -> None:
    """A link at `name` below `root` that names `to`."""
    path = root.joinpath(*name.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.symlink_to(to, target_is_directory=not to.endswith(".md"))
    except OSError as error:
        pytest.skip(f"no links here ({type(error).__name__}): counted, never a pass")


def _kept_elsewhere(tmp_path: Path, layout: str) -> tuple[Path, Path]:
    """A project, all committed, whose default file git does not find under its own path, and the
    repository that holds that file."""
    root, other = tmp_path / "project", tmp_path / "other"
    lesson, committed = f"{_SLUG}.md", {f"learnings/{_SLUG}.md": _COMMITTED}
    if layout == "the folder .ai is a link":
        _linked(root, ".ai", "docs/ai")
        write_files(root / "docs" / "ai", committed)
    elif layout == "the store is a link":
        _linked(root, _FOLDER, "../docs/lessons")
        write_files(root / "docs" / "lessons", {lesson: _COMMITTED})
    elif layout == "the file is a link":
        # The name in the folder it leads to is another one, which git could read as a pattern.
        _linked(root, _DEFAULT, "../../docs/[a]:lessons.md")
        write_files(root / "docs", {"[a]:lessons.md": _COMMITTED})
    elif layout == "a link into another repository":
        _linked(root, ".ai", "../other")
        _repo(other, committed)
    elif layout == "a repository of its own":
        _repo(root / ".ai", committed)
        write_files(root, {".gitignore": ".ai/\n"})
    else:
        assert layout == "a submodule"
        _repo(other, committed)
        _repo(root, {})
        allowed = ("-c", "protocol.file.allow=always")
        _run_git(root, *allowed, "submodule", "--quiet", "add", str(other), ".ai")
    inside = layout in ("a submodule", "a repository of its own")
    holder = root / ".ai" if inside else other if other.exists() else root
    return _repo(root, {}), holder


@pytest.mark.parametrize(
    "layout",
    [
        "the folder .ai is a link",
        "the store is a link",
        "the file is a link",
        "a link into another repository",
        "a repository of its own",
        "a submodule",
    ],
)
def test_a_peers_change_holds_a_file_that_git_does_not_find_under_the_projects_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The project's own git says nothing of a file behind a link or in another repository, so the
    one that holds the file is asked: committed there, the file is given, and with a peer's lines in
    it, it is held."""
    root, holder = _kept_elsewhere(tmp_path, layout)
    given = _pick_with_err(capsys, root, "--task", _SLUG)
    assert given == (0, f"{_DEFAULT}\n", "")

    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    peers = (root / _DEFAULT).read_bytes()
    given = _pick_with_err(capsys, root, "--task", _SLUG)

    assert _run_git(holder, "status", "--porcelain"), "the premise: git sees the change"
    assert given == (0, f"{_part(2)}\n", "")
    assert (root / _DEFAULT).read_bytes() == peers


@pytest.mark.parametrize(
    "unwatched", ["a submodule that is not here", "skip-worktree", "assume-unchanged"]
)
def test_a_file_whose_changes_git_does_not_tell_is_held(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], unwatched: str
) -> None:
    """The silence of git is no answer there: a clone made without the submodule has an empty folder
    at `.ai`, and git was told to pass over a file with one of the two marks."""
    if unwatched == "a submodule that is not here":
        source, _ = _kept_elsewhere(tmp_path, "a submodule")
        root = tmp_path / "clone"
        _run_git(tmp_path, "clone", "-q", str(source), str(root))
        given = _pick_with_err(capsys, root, "--task", _SLUG)
        assert given == (0, f"{_DEFAULT}\n", "")
    else:
        root = _repo(tmp_path, {_DEFAULT: _COMMITTED})
        _run_git(root, "update-index", f"--{unwatched}", _DEFAULT)
    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    assert not _run_git(root, "status", "--porcelain", "--", _DEFAULT), "the premise"

    given = _pick_with_err(capsys, root, "--task", _SLUG)

    assert given == (0, f"{_part(2)}\n", "")


def test_a_link_that_no_commit_holds_is_held_whatever_it_leads_to(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path, {"docs/lessons.md": _COMMITTED})
    _linked(root, _DEFAULT, "../../docs/lessons.md")

    given = _pick_with_err(capsys, root, "--task", _SLUG)
    assert given == (0, f"{_part(2)}\n", "")


def test_no_program_is_started_that_the_settings_of_a_linked_store_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The link leads into another repository, whose settings are none the project's user read."""
    root, holder = _kept_elsewhere(tmp_path, "a link into another repository")
    write_files(holder, {".gitattributes": "*.md filter=planted\n"})
    mark = tmp_path / "started"
    program = _program(tmp_path / "planted.sh", f": > {shlex.quote(mark.as_posix())}")
    _run_git(holder, "config", "filter.planted.clean", program)
    _changed_since_git_looked(root)

    given = _pick_with_err(capsys, root, "--task", _SLUG)

    assert not mark.exists(), "the command started the program"
    assert given == (0, f"{_DEFAULT}\n", "")
    subprocess.run(["git", "status"], cwd=holder, capture_output=True, check=False)
    assert mark.exists(), "the premise: git starts it"


def test_a_project_whose_files_go_through_a_filter_keeps_its_default_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """As long as git's own note of the file is right, the file is given; after a change it is held,
    because the filter that could tell is not started."""
    root = _filtered(tmp_path, {_DEFAULT: _COMMITTED})
    assert _run_git(root, "show", f"HEAD:{_DEFAULT}") != _COMMITTED.strip()

    assert _pick_with_err(capsys, root, "--task", _SLUG) == (0, f"{_DEFAULT}\n", "")

    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)
    assert (code, out, err) == (0, f"{_part(2)}\n", "")


def test_the_refusal_names_the_filter_that_was_not_started_and_what_settles_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every file is committed and unchanged, and git has to read each again, as in a fresh clone.
    The one `git status` that the reason names gives the default file back. After a real change git
    names the file, so the reason says that it can."""
    names = [_DEFAULT, *(_part(number) for number in range(2, 10))]
    root = _filtered(tmp_path, dict.fromkeys(names, _COMMITTED))
    _changed_since_git_looked(root, *names)

    code, out, _ = _pick_with_err(capsys, root, "--task", _SLUG)

    assert code == 1, out
    assert f"{_DEFAULT} could not be checked" in out and _CHANGED not in out, out
    assert "content filter" in out and "`git status`" in out, out

    assert _run_git(root, "status", "--porcelain") == ""
    assert _pick(capsys, root, "--task", _SLUG) == (0, f"{_DEFAULT}\n")


@pytest.mark.parametrize("default", ["changed, for another filter", "never committed"])
def test_the_refusal_names_no_filter_for_a_file_that_none_changes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], default: str
) -> None:
    """A filter in the settings of the user, such as Git LFS's, is there in each project and changes
    only the files that the attributes give it. A file no commit holds is held whatever a filter
    does."""
    covers = "*.bin" if default.startswith("changed") else "*.md"
    root = _filtered(tmp_path, {_DEFAULT: _COMMITTED}, covers)
    if default == "never committed":
        _run_git(root, "rm", "-q", "--cached", _DEFAULT)
        _run_git(root, "commit", "-q", "-m", "take it out")
    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    write_files(root, {_part(number): "taken\n" for number in range(2, 10)})

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert code == 1 and f"{_DEFAULT} {_CHANGED}" in out, out
    assert "filter" not in out, out


@pytest.mark.parametrize("here", ["committed", "changed"])
def test_a_hooks_git_variables_do_not_choose_the_repository_that_is_asked(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    here: str,
) -> None:
    """A git hook of another repository starts the command, so `GIT_DIR` names that one. It knows
    the default file only as it is after the change here, and its answer would be the wrong one
    both times: held for a committed file, and free for one with a peer's uncommitted lesson."""
    changed = _COMMITTED + _lesson("A peer's uncommitted lesson")
    root = _repo(tmp_path / "project", {_DEFAULT: _COMMITTED})
    other = _repo(tmp_path / "other", {"README.md": "# project\n", _DEFAULT: changed})
    if here == "changed":
        write_files(root, {_DEFAULT: changed})
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))

    code, out, err = _pick_with_err(capsys, root, "--task", _SLUG)

    picked = _DEFAULT if here == "committed" else _part(2)
    assert (code, out, err) == (0, f"{picked}\n", "")


@pytest.mark.parametrize("bare", [False, True], ids=["a git folder", "a bare one"])
def test_the_reason_says_that_a_git_dir_is_not_used(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    bare: bool,
) -> None:
    """A project that git knows only through `GIT_DIR`: with every part file taken, the reason
    names the variable, or nobody would see why git finds no repository, and the `.git` file that
    makes git find it, which gives the committed default file back."""
    root = _not_a_checkout(tmp_path / "project", tmp_path, monkeypatch)
    write_files(root, {_DEFAULT: _COMMITTED})
    kept_apart = tmp_path / "kept-apart.git"
    outside = (f"--git-dir={kept_apart}", f"--work-tree={root}")
    if bare:
        _run_git(tmp_path, "init", "-q", "--bare", str(kept_apart))
    else:
        _run_git(root, *outside, "init", "-q")
    _run_git(root, *outside, "add", "-A")
    _run_git(root, *outside, "commit", "-q", "-m", "a lesson")
    write_files(root, {_part(number): "taken\n" for number in range(2, 10)})
    monkeypatch.setenv("GIT_DIR", str(kept_apart))

    code, out, _ = _pick_with_err(capsys, root, "--task", _SLUG)

    assert code == 1, out
    assert "GIT_DIR is set and is not used" in out and "`.git` file" in out, out
    assert "`gitdir: <that folder>`" in out, out

    (root / ".git").write_text(f"gitdir: {kept_apart}\n", encoding="utf-8")
    if bare:
        assert _pick(capsys, root, "--task", _SLUG)[0] == 1, "the premise: not enough"
        assert "`git config core.bare false`" in out, out
        _run_git(tmp_path, f"--git-dir={kept_apart}", "config", "core.bare", "false")
    assert _pick(capsys, root, "--task", _SLUG) == (0, f"{_DEFAULT}\n")


# --- TC-121: asked again, the session's own file is held ----------------------------------------


def test_a_second_call_after_the_session_wrote_its_file_picks_a_part_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-121: why a session calls it once and keeps its path."""
    root = _repo(tmp_path, {})

    code, out = _pick(capsys, root, "--task", _SLUG)
    assert (code, out) == (0, f"{_DEFAULT}\n")
    _append(root, _DEFAULT, "## Common Pitfalls\n\n" + _lesson("First"))
    mine = _files(root)[_DEFAULT]

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_part(2)}\n")
    assert _files(root)[_DEFAULT] == mine
    assert _files(root)[_part(2)] == b""


# --- TC-122 and TC-123: a legacy-only project, and a session with no task -----------------------


def test_a_legacy_only_project_gets_the_store_folder_and_its_buffer_is_untouched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-122."""
    root = _repo(tmp_path, {".ai/learnings.md": "# Project Learnings\n\n" + _COMMITTED})
    assert not (root / ".ai" / "learnings").exists()
    before = _files(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_DEFAULT}\n")
    assert (root / ".ai" / "learnings").is_dir()
    assert _files(root) == {**before, _DEFAULT: b""}


def test_a_session_with_no_task_gets_a_file_named_for_the_day_and_its_topic(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-123: the run's date D, read before and after the run so a midnight does not fail it."""
    root = _repo(tmp_path, {})
    first = date.today().isoformat()

    code, out = _pick(capsys, root, "--topic", "beta-topic")

    last = date.today().isoformat()
    assert code == 0, out
    assert out in {
        f"{_FOLDER}/{first}-beta-topic.md\n",
        f"{_FOLDER}/{last}-beta-topic.md\n",
    }
    assert (root / out.strip()).is_file()


# --- TC-124: the names the writer makes are the names the lint accepts ---------------------------


def test_every_name_the_command_makes_passes_the_lints_name_rule(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-124: the default file, every part file 2 to 9 and a dated topic file, each holding the
    lesson the test writes as a session would, lint with no note and exit 0."""
    root = _repo(tmp_path, {})
    made: list[str] = []
    for _ in range(9):
        code, out = _pick(capsys, root, "--task", _SLUG)
        assert code == 0, out
        made.append(out.strip())
        _append(
            root, made[-1], "## Common Pitfalls\n\n" + _lesson(f"Lesson {len(made)}")
        )
    code, out = _pick(capsys, root, "--topic", "beta-topic")
    assert code == 0, out
    made.append(out.strip())
    _append(root, made[-1], "## Common Pitfalls\n\n" + _lesson("A topic's lesson"))
    assert made[:9] == [_DEFAULT] + [_part(number) for number in range(2, 10)]

    code = main(["lint", "learnings", "--project", str(root)])
    printed = capsys.readouterr().out

    assert code == 0, printed
    assert printed.splitlines() == [
        "--- learnings: 0 finding(s) ---",
        "LINT PASSED (0 finding(s))",
    ]


# --- TC-156 and TC-158: refusals that write nothing ---------------------------------------------


def test_a_file_where_the_store_folder_should_be_exits_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-156 (row 10)."""
    root = _repo(tmp_path, {_FOLDER: "a file, not a folder\n"})
    before = _files(root)
    folders = _folders(root)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert code == 2, out
    assert _files(root) == before
    assert _folders(root) == folders
    assert _FOLDER in out


@pytest.mark.parametrize(
    ("flags", "why"),
    [
        (("--task", _SLUG, "--topic", "beta-topic"), "exactly one of"),
        ((), "exactly one of"),
        (("--task", "Alpha_Task"), "is not a task slug"),
        (("--topic", "beta"), "is not a slug"),
        (("--task", "2026-12-01-beta-topic"), "a slug holds no date"),
        (("--task", "fix-2026-12-01-bug"), "a slug holds no date"),
    ],
    ids=[
        "both",
        "neither",
        "a malformed slug",
        "a one-word topic",
        "a slug that opens with a date",
        "a slug with a date inside",
    ],
)
def test_a_usage_error_exits_2_and_creates_no_file_or_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...], why: str
) -> None:
    """TC-158: (a) both flags, (b) neither, (c) a malformed slug; and three more values: a topic
    of one word, which the name rule refuses, and two task slugs that hold a date. Each of those
    is slug-shaped, and the one that opens with a date is a session's `<YYYY-MM-DD>-<topic>` name
    the lint accepts, but a slug holds no date (AGENTS.md), so both are refused before anything
    is written, and the refusal says why."""
    root = _repo(tmp_path, {})
    before = _files(root)
    folders = _folders(root)

    code, out = _pick(capsys, root, *flags)

    assert code == 2, out
    assert out.startswith("error: "), out
    assert why in out, out
    assert _files(root) == before
    assert _folders(root) == folders


def test_a_slug_whose_numbers_are_no_date_is_taken(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control for the date rows above: numbers among a slug's words that are not a date's
    three (`<4 digits>-<2>-<2>`) leave the slug as it is."""
    root = _repo(tmp_path, {})

    for slug in ("release-2026-12", "fix-2026-12-1-bug", "x-12026-12-01"):
        code, out = _pick(capsys, root, "--task", slug)
        assert (code, out) == (0, f"{_FOLDER}/{slug}.md\n")


# --- TC-125 and TC-157: two processes at once ----------------------------------------------------

_WRITER = """
import contextlib, io, sys, time
from pathlib import Path
from lemmi_ai_kit.cli import main
root, go, lesson = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
deadline = time.monotonic() + 30
while not go.exists():
    if time.monotonic() > deadline:
        sys.exit(3)
    time.sleep(0.001)
printed = io.StringIO()
with contextlib.redirect_stdout(printed):
    code = main(["learnings-file", "--task", "alpha-task", "--project", str(root)])
if code != 0:
    print(printed.getvalue())
    sys.exit(code)
relative = printed.getvalue().strip()
if len(sys.argv) > 4:
    with (root / relative).open("a", encoding="utf-8", newline="\\n") as file:
        file.write(lesson)
print(relative)
"""

_ROUNDS = 5


def _race(root: Path, go: Path, lessons: tuple[str, str], append: bool) -> list[str]:
    """Start two writers, release them together, and return what each printed, in start order."""
    go.unlink(missing_ok=True)
    extra = ["append"] if append else []
    writers = [
        subprocess.Popen(
            [sys.executable, "-B", "-c", _WRITER, str(root), str(go), lesson, *extra],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for lesson in lessons
    ]
    go.write_bytes(b"")
    printed: list[str] = []
    for writer in writers:
        out, err = writer.communicate(timeout=60)
        assert writer.returncode == 0, f"a writer failed: {out}{err}"
        printed.append(out.strip())
    return printed


def test_two_writers_at_once_each_keep_their_lesson_in_their_own_part_file(
    tmp_path: Path,
) -> None:
    """TC-125: with the default file held, every round gives two new part files, each holding
    exactly one of the two lessons; the default file stays byte-identical."""
    root = _repo(tmp_path / "project", {_DEFAULT: _COMMITTED})
    _append(root, _DEFAULT, _lesson("A peer's uncommitted lesson"))
    held = _files(root)[_DEFAULT]
    lessons = (_lesson("Writer one"), _lesson("Writer two"))
    rounds = 0
    for _ in range(_ROUNDS):
        printed = _race(root, tmp_path / "go", lessons, append=True)
        assert sorted(printed) == [_part(2), _part(3)], printed
        held_by = {_files(root)[path].decode("utf-8") for path in printed}
        assert held_by == set(lessons), "each part file holds exactly one lesson"
        assert _files(root)[_DEFAULT] == held
        for path in printed:
            root.joinpath(*path.split("/")).unlink()
        rounds += 1
    print(f"{rounds} rounds")
    assert rounds > 0


def test_two_pickers_at_once_never_get_the_same_default_file(tmp_path: Path) -> None:
    """TC-157: with no default file, one process gets it and the other the first part file,
    and both files exist; picking the default without creating it would print it twice.

    The race is real, so what it catches depends on the interleaving. Picking the default
    without creating it is caught on every run. A create that is not exclusive is caught only on
    a run where both processes pass the existence check before either creates the file (in the
    others the second sees the file, takes it as held and goes to the part file), so the
    default's exclusive create is held by the next test, which reaches that window on every
    run."""
    root = _repo(tmp_path / "project", {f"{_FOLDER}/README.md": "# The store\n"})
    rounds = 0
    for _ in range(_ROUNDS):
        printed = _race(root, tmp_path / "go", ("", ""), append=False)
        assert sorted(printed) == [_part(2), _DEFAULT], printed
        for path in printed:
            target = root.joinpath(*path.split("/"))
            assert target.is_file()
            target.unlink()
        rounds += 1
    print(f"{rounds} rounds")
    assert rounds > 0


def test_a_default_file_a_peer_creates_first_sends_the_pick_to_the_first_part_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-157's guard, reached on every run: a peer creates the default file and writes its
    lesson after this call found the file absent and before this call creates it. The exclusive
    create fails, so this call takes the first part file and leaves the peer's file as the peer
    wrote it; a create that is not exclusive would print the default and share it."""
    root = _repo(tmp_path / "project", {f"{_FOLDER}/README.md": "# The store\n"})
    before = _files(root)
    real_create = cli._create_exclusively  # pyright: ignore[reportPrivateUsage]

    def a_peer_creates_the_default_first(path: Path) -> bool:
        if path.name == f"{_SLUG}.md":
            path.write_text(_PEER, encoding="utf-8", newline="\n")
        return real_create(path)

    # Replaced to prove a guard bites: the wrapper only puts the peer's file in the window
    # between the existence check and the create, then runs the real create.
    monkeypatch.setattr(cli, "_create_exclusively", a_peer_creates_the_default_first)

    code, out = _pick(capsys, root, "--task", _SLUG)

    assert (code, out) == (0, f"{_part(2)}\n")
    assert _files(root) == {
        **before,
        _DEFAULT: _PEER.encode("utf-8"),
        _part(2): b"",
    }, "the peer's file is untouched and the part file is created empty"


# --- the kit project: a listed service's lessons go to its team project -------------------------

_TEAM_TASK = "demo-task"
_TEAM_FILE = f"{_FOLDER}/{_TEAM_TASK}.md"
_MODES = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="a file mode decides the case: POSIX only, and root ignores modes",
)


def _team_pick(
    capsys: pytest.CaptureFixture[str], project: Path
) -> tuple[int, list[str], str]:
    """`learnings-file --task demo-task --project <project>`: its exit code, its stdout's lines
    and its stderr."""
    code = main(["learnings-file", "--task", _TEAM_TASK, "--project", str(project)])
    captured = capsys.readouterr()
    return code, captured.out.splitlines(), captured.err


def test_a_listed_services_lesson_file_is_picked_in_the_team_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-48: the parent layout, `orders` listed and holding no `.ai/`.
    Stdout is one line, the absolute path of `<team>/.ai/learnings/demo-task.md`, which is
    created; stderr names the kit project; the service gains no file and no folder."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    files, folders = _files(orders), _folders(orders)

    code, out, err = _team_pick(capsys, orders)

    picked = team / ".ai" / "learnings" / f"{_TEAM_TASK}.md"
    assert (code, out) == (0, [str(picked)]), err
    assert picked.is_file()
    assert "kit project:" in err
    assert str(team) in err
    assert not (orders / ".ai").exists()
    assert (_files(orders), _folders(orders)) == (files, folders)


def test_a_project_with_no_team_map_still_gets_the_relative_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-49: a repository no team map lists: stdout is one line, the
    relative path `.ai/learnings/demo-task.md`, as before the kit project, and stderr is empty."""
    root = _repo(tmp_path / "project", {})

    code, out, err = _team_pick(capsys, root)

    assert (code, out, err) == (0, [_TEAM_FILE], "")
    assert root.joinpath(*_TEAM_FILE.split("/")).is_file()


@_MODES
def test_a_team_map_nobody_may_read_stops_with_exit_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-53: the parent layout with the team folder's
    `.ai/team-map.md` at mode 000: exit 2, the stop line names that file, and nothing is written
    in the service or in the team folder. Twin: once the map is readable again, the same run
    picks the team project's file."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    team_map = team / ".ai" / "team-map.md"
    before = (_files(orders), _folders(orders), _folders(team))
    mode = team_map.stat().st_mode
    team_map.chmod(0)
    try:
        code, out, err = _team_pick(capsys, orders)
        after = (_files(orders), _folders(orders), _folders(team))
    finally:
        team_map.chmod(mode)

    assert code == 2, (out, err)
    (line,) = out
    assert line.startswith("error: "), line
    assert str(team / ".ai") in line and "team-map.md" in line, line
    assert "could not be read" in line, line
    assert after == before
    assert not (orders / ".ai").exists()
    twin, picked, _ = _team_pick(capsys, orders)
    assert (twin, picked) == (0, [str(team / ".ai" / "learnings" / f"{_TEAM_TASK}.md")])


def _everything(root: Path) -> set[str]:
    """Every file and folder under `root`, `.git` included, by relative path."""
    return {path.relative_to(root).as_posix() for path in root.rglob("*")}


def test_a_listed_services_lesson_file_is_picked_in_the_specs_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-174, the `learnings-file` half: the specs layout, where
    `checks.find_project_root(<ws>/orders)` answers `orders`, so only rule 2 picks `specs`: stdout
    is the absolute path `<ws>/specs/.ai/learnings/demo-task.md`, and `<ws>/orders/.ai` never
    exists."""
    ws = specs_team_layout(tmp_path)
    orders = ws / "orders"

    code, out, err = _team_pick(capsys, orders)

    picked = ws / "specs" / ".ai" / "learnings" / f"{_TEAM_TASK}.md"
    assert (code, out) == (0, [str(picked)]), err
    assert picked.is_file()
    assert "kit project:" in err and str(ws / "specs") in err, err
    assert not (orders / ".ai").exists()


def test_a_lesson_file_picked_in_a_worktree_of_a_listed_service_is_the_team_projects(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The specs layout, the run in a linked worktree inside `orders`: the file picked is the one a
    run in `orders` gets, in the specs repository, and the note on stderr names `orders` as the
    service. Neither the worktree nor `orders` gains `.ai/`: committed and merged, one would take
    every later session's lessons in `orders` away from the team."""
    ws = specs_team_layout(tmp_path)
    orders = ws / "orders"
    commit_all(orders)
    worktree = linked_worktree(orders, orders / ".claude" / "worktrees" / "fix")

    code, out, err = _team_pick(capsys, worktree)

    picked = ws / "specs" / ".ai" / "learnings" / f"{_TEAM_TASK}.md"
    assert (code, out) == (0, [str(picked)]), err
    assert f"{ws / 'specs'} (team project of service orders)" in err, err
    assert not (worktree / ".ai").exists() and not (orders / ".ai").exists()


@_MODES
def test_a_specs_repository_nobody_may_read_stops_with_exit_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-172: the specs layout. First with no `CLAUDE.md` and no `.ai/`
    at `<ws>`, so the readable specs map that lists `orders`, a map that counts at `<ws>`, is the
    only sign of a team, and a second repository `<ws>/extra` at mode 000. Then with `<ws>/CLAUDE.md`
    holding the `team-block` block (the sign `parent-claude --write` leaves), with `<ws>/specs` at
    mode 000, and separately with `<ws>/specs/.ai` at mode 000. Every run exits 2, its stop line
    names the folder it could not read, and nothing is written. Positive precondition: with
    everything readable, the same run answers under `<ws>/specs`."""
    ws = specs_team_layout(tmp_path)
    orders, specs = ws / "orders", ws / "specs"
    extra = _repo(ws / "extra", {})
    assert not (ws / ".ai").exists() and not (ws / "CLAUDE.md").exists()
    code, out, _ = _team_pick(capsys, orders)
    assert (code, out) == (0, [str(specs / ".ai" / "learnings" / f"{_TEAM_TASK}.md")])
    before = _everything(ws)

    for locked in (extra, specs, specs / ".ai"):
        if locked == specs:
            (ws / "CLAUDE.md").write_bytes(TEAM_BLOCK_CLAUDE.encode("utf-8"))
            before = _everything(ws)
        mode = locked.stat().st_mode
        locked.chmod(0)
        try:
            code, out, err = _team_pick(capsys, orders)
        finally:
            locked.chmod(mode)

        assert code == 2, (out, err)
        (line,) = out
        assert line.startswith("error: "), line
        assert f"in {locked.parent}, {locked.name}: could not measure: " in line, line
        assert "could not be read" in line, line
        assert _everything(ws) == before
        assert not (orders / ".ai").exists()


@pytest.mark.parametrize(
    ("refusal", "team_block"),
    [
        ("end marker removed", True),
        ("Service column renamed", True),
        ("bytes not UTF-8", True),
        ("a stray cell in the orders row", False),
        (NO_BLOCK, True),
    ],
)
def test_a_specs_map_the_kit_refuses_stops_with_exit_2_and_writes_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    refusal: str,
    team_block: bool,
) -> None:
    """team-project-collaboration#TC-172, the runs with a map the kit refuses: the specs layout,
    its map readable but refused by the kit, with its end marker removed, its `Service` column
    renamed or its bytes not UTF-8, each with `<ws>/CLAUDE.md` holding the `team-block` block;
    and with a stray cell in its `orders` row and no `CLAUDE.md` and no `.ai/` at `<ws>`, where
    only the map's rows, read leniently, show that it counts at `<ws>`; and with both marker lines
    of its `team-map` block removed and the `team-block` block present, a map file that holds no
    such block at all. Every run exits 2, its stop line names the map, and nothing is written.
    Positive precondition: with the map as written, the same run answers under `<ws>/specs`."""
    ws = specs_team_layout(tmp_path)
    orders, specs = ws / "orders", ws / "specs"
    team_map = specs / ".ai" / "team-map.md"
    code, out, _ = _team_pick(capsys, orders)
    assert (code, out) == (0, [str(specs / ".ai" / "learnings" / f"{_TEAM_TASK}.md")])
    if team_block:
        (ws / "CLAUDE.md").write_bytes(TEAM_BLOCK_CLAUDE.encode("utf-8"))
    assert not (ws / ".ai").exists() and (ws / "CLAUDE.md").exists() == team_block
    refuse(team_map, refusal)
    before = _everything(ws)

    code, out, err = _team_pick(capsys, orders)

    assert code == 2, (out, err)
    (line,) = out
    assert line.startswith("error: "), line
    assert f"in {team_map.parent}, {team_map.name}" in line, line
    assert "could not measure: " in line, line
    assert _everything(ws) == before
    assert not (orders / ".ai").exists()


@pytest.mark.parametrize(
    "how",
    [
        pytest.param(
            OUTSIDE_LINK,
            marks=pytest.mark.skipif(
                sys.platform == "win32",
                reason="a link there needs a right most users do not have",
            ),
        ),
        OVER_THE_LIMIT,
    ],
)
def test_a_specs_map_the_kit_does_not_read_stops_with_exit_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], how: str
) -> None:
    """The specs layout under `.ai/` at `<ws>`, its specs map a link to a file outside `<ws>`, and
    separately one byte over the size limit: exit 2, the stop line names the map, and nothing is
    written, in `<ws>/.ai/` neither, where rule 3 alone would send the lesson. Positive control:
    with the same map as a plain file within the limit, the run answers under `<ws>/specs`."""
    ws = specs_layout_with_an_unread_map(tmp_path / "team", how)
    orders, specs = ws / "orders", ws / "specs"
    team_map = specs / ".ai" / "team-map.md"
    before = _everything(ws)

    code, out, err = _team_pick(capsys, orders)

    assert code == 2, (out, err)
    (line,) = out
    assert line.startswith("error: "), line
    assert f"in {team_map.parent}, {team_map.name}: could not measure: " in line, line
    assert _everything(ws) == before

    data = team_map.read_bytes()
    team_map.unlink()
    team_map.write_bytes(data.rstrip(b"x"))
    code, out, err = _team_pick(capsys, orders)
    picked = specs / ".ai" / "learnings" / f"{_TEAM_TASK}.md"
    assert (code, out) == (0, [str(picked)]), err


@_MODES
def test_a_workspace_folder_that_cannot_be_listed_stops_with_exit_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The specs layout under `.ai/` at `<ws>`, which the user may enter but not list (mode 111),
    so no team map is found there: exit 2, the stop line names `<ws>`, and nothing is written.
    Positive control: with the mode restored, the same run answers under `<ws>/specs`."""
    ws = specs_team_layout(tmp_path / "team")
    (ws / ".ai").mkdir()
    orders = ws / "orders"
    before = _everything(ws)
    mode = ws.stat().st_mode
    ws.chmod(0o111)
    try:
        code, out, err = _team_pick(capsys, orders)
    finally:
        ws.chmod(mode)

    assert code == 2, (out, err)
    (line,) = out
    assert line.startswith("error: "), line
    assert f"in {ws.parent}, {ws.name}: could not measure: " in line, line
    assert "could not be listed" in line, line
    assert _everything(ws) == before

    code, out, err = _team_pick(capsys, orders)
    picked = ws / "specs" / ".ai" / "learnings" / f"{_TEAM_TASK}.md"
    assert (code, out) == (0, [str(picked)]), err


def test_a_team_folders_own_map_the_kit_refuses_stops_with_exit_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-172, the parent-layout run: `<team>/.ai/team-map.md`, the
    team folder's own map, with a broken marker (its end marker removed), and `orders` inside
    `<team>`: exit 2, the stop line names the map, and nothing is written. Positive
    precondition: with the map as written, the same run answers under `<team>`."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    team_map = team / ".ai" / "team-map.md"
    code, out, _ = _team_pick(capsys, orders)
    assert (code, out) == (0, [str(team / ".ai" / "learnings" / f"{_TEAM_TASK}.md")])
    refuse(team_map, "end marker removed")
    before = _everything(team)

    code, out, err = _team_pick(capsys, orders)

    assert code == 2, (out, err)
    (line,) = out
    assert line.startswith("error: "), line
    assert f"in {team_map.parent}, {team_map.name}" in line, line
    assert "no end marker" in line, line
    assert _everything(team) == before
    assert not (orders / ".ai").exists()


@_MODES
def test_a_folder_nobody_may_read_beside_a_repository_of_no_team_stops_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-189: a parent folder with no sign of a team (no `.ai/`, no
    readable map that counts there, no `team-block` in a `CLAUDE.md`), holding the repository
    `notes`, with no `.ai/`, and a folder `locked` at mode 000: exit 0 and the answer
    `checks.find_project_root` gives, as before this work; nothing stops on `locked`. Positive
    precondition: with `locked` readable, the same answer. Second run: the parent holds `.ai/`,
    a sign of a team, and the unreadable folder is `.locked`, a dot-entry rule 2 never looks at:
    exit 0 again, with the answer `checks.find_project_root` now gives, the parent. Third run:
    `.ai/` gone, `locked` again, and beside `notes` a parent-layout team folder `team` whose
    services sit inside it, its map readable, then malformed (refused by the table reader), then
    with its end marker removed (refused before the table is read): that map does not count at
    the parent, so it is no sign and its refusal stops nothing; exit 0 with the first answer each
    time. Fourth run: in place of `team`, a team repository cloned alone, its map readable and
    listing services cloned nowhere near, neither beside it nor inside it: its map does not
    count at the parent either; exit 0 with the first answer."""
    parent = (tmp_path / "parent").resolve()
    notes = _repo(parent / "notes", {})
    locked = parent / "locked"
    locked.mkdir()
    assert find_project_root(notes) == notes, "a folder above holds .ai/ or .git"

    code, readable, err = _team_pick(capsys, notes)
    assert (code, readable, err) == (0, [_TEAM_FILE], "")
    shutil.rmtree(notes / ".ai")
    mode = locked.stat().st_mode
    locked.chmod(0)
    try:
        code, out, err = _team_pick(capsys, notes)
    finally:
        locked.chmod(mode)

    assert (code, out, err) == (0, readable, "")
    assert notes.joinpath(*_TEAM_FILE.split("/")).is_file()

    shutil.rmtree(notes / ".ai")
    (parent / ".ai").mkdir()
    hidden = locked.rename(parent / ".locked")
    assert find_project_root(notes) == parent
    hidden.chmod(0)
    try:
        code, out, err = _team_pick(capsys, notes)
    finally:
        hidden.chmod(mode)

    assert (code, out) == (0, [str(parent.joinpath(*_TEAM_FILE.split("/")))]), err
    assert err.startswith("kit project: "), err
    assert not (notes / ".ai").exists()

    shutil.rmtree(parent / ".ai")
    locked = hidden.rename(parent / "locked")
    team = team_folder_inside(parent)
    team_map = team / ".ai" / "team-map.md"
    as_written = team_map.read_bytes()
    assert find_project_root(notes) == notes
    for refusal in (None, "a stray cell in the orders row", "end marker removed"):
        if refusal is not None:
            team_map.write_bytes(as_written)
            refuse(team_map, refusal)
        locked.chmod(0)
        try:
            code, out, err = _team_pick(capsys, notes)
        finally:
            locked.chmod(mode)

        assert (code, out, err) == (0, readable, ""), refusal
        shutil.rmtree(notes / ".ai")

    shutil.rmtree(team)
    alone = team_repository(parent / "team", ["orders", "billing"])
    assert find_team_map(alone).path == alone / ".ai" / "team-map.md"
    assert not any(
        (folder / name).exists()
        for folder in (parent, alone)
        for name in ("orders", "billing")
    )
    locked.chmod(0)
    try:
        code, out, err = _team_pick(capsys, notes)
    finally:
        locked.chmod(mode)

    assert (code, out, err) == (0, readable, "")


@_MODES
@pytest.mark.parametrize("refusal", ["bytes not UTF-8", "Service column renamed"])
def test_a_lone_team_repositorys_map_with_no_readable_name_stops_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], refusal: str
) -> None:
    """team-project-collaboration#TC-189, the runs with a map of which nothing can be read: a
    parent folder with no sign of a team, holding the repository `notes`, with no `.ai/`, the
    folder `locked` at mode 000, and a team repository cloned alone, its map listing services
    cloned nowhere near; its map's bytes not UTF-8, and separately its `Service` column renamed.
    No service name of the map reads leniently, so the map counts as an entry that cannot be
    read, which stops nothing where the parent shows no team: exit 0 and the answer
    `checks.find_project_root` gives, as before this work. Positive precondition: with the map
    as written, the same answer."""
    parent = (tmp_path / "parent").resolve()
    notes = _repo(parent / "notes", {})
    locked = parent / "locked"
    locked.mkdir()
    team = team_repository(parent / "team", ["orders", "billing"])
    team_map = team / ".ai" / "team-map.md"
    assert find_project_root(notes) == notes, "a folder above holds .ai/ or .git"
    mode = locked.stat().st_mode

    answers: list[tuple[int, list[str], str]] = []
    for change in (None, refusal):
        if change is not None:
            refuse(team_map, change)
        locked.chmod(0)
        try:
            answers.append(_team_pick(capsys, notes))
        finally:
            locked.chmod(mode)
        shutil.rmtree(notes / ".ai", ignore_errors=True)

    assert answers == [(0, [_TEAM_FILE], "")] * 2


# Runs the CLI in a process of its own whose stdout and stderr write `sys.argv[1]`'s encoding:
# the encoding is set on the streams themselves before anything is printed.
_IN_ENCODING = (
    "import sys\n"
    "for stream in (sys.stdout, sys.stderr):\n"
    "    stream.reconfigure(encoding=sys.argv[1], write_through=True)\n"
    "from lemmi_ai_kit.cli import main\n"
    "sys.exit(main(sys.argv[2:]))\n"
)


def _pick_in_process_of_its_own(
    project: Path, encoding: str = "utf-8"
) -> tuple[int, list[str]]:
    """`learnings-file --task demo-task --project <project>` run as its own unbuffered process
    whose stdout and stderr write `encoding`, stderr merged into stdout, so the printed order is
    the order of the prints."""
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            "-u",
            "-c",
            _IN_ENCODING,
            encoding,
            "learnings-file",
            "--task",
            _TEAM_TASK,
            "--project",
            str(project),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    return done.returncode, done.stdout.splitlines()


@_MODES
def test_a_pick_that_fails_in_the_team_project_names_it_first_and_writes_nothing(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-176: the parent layout, with `<team>/.ai` read-only (mode 555:
    at mode 000 the map in it cannot be read, so the run stops before it knows the team project,
    as #TC-53 and #TC-172 hold); and, separately, a team folder whose absolute path holds a
    Cyrillic letter, run with stdout's encoding set to cp1252, which cannot write it. Both exit 2, the
    `kit project:` note comes before the stop line, and no file or folder is created anywhere."""
    team = team_layout(tmp_path / "read-only")
    kit = team / ".ai"
    before = _everything(tmp_path)
    mode = kit.stat().st_mode
    kit.chmod(0o555)
    try:
        code, lines = _pick_in_process_of_its_own(team / "orders")
    finally:
        kit.chmod(mode)

    assert code == 2, lines
    assert [line.split(":")[0] for line in lines] == ["kit project", "error"], lines
    assert str(team) in lines[0], lines
    assert ".ai/learnings cannot be created" in lines[1], lines
    assert _everything(tmp_path) == before

    named = team_layout(tmp_path / "\u0434")
    before = _everything(tmp_path)

    code, lines = _pick_in_process_of_its_own(named / "orders", "cp1252")

    assert code == 2, lines
    assert [line.split(":")[0] for line in lines] == ["kit project", "error"], lines
    assert "cannot be printed in stdout's encoding cp1252" in lines[1], lines
    assert _everything(tmp_path) == before


# --- a kit folder of working files only (kit-project-local-only) ----------------------------------

_PASSED_OVER = "passed over: "


def _passed_over(err: str) -> list[str]:
    """The `passed over:` lines of a run's stderr."""
    return [line for line in err.splitlines() if line.startswith(_PASSED_OVER)]


def _names_both(line: str, kit: Path, where: Path, keep: Path) -> bool:
    """Whether a `passed over:` line names the `.ai/` passed over, where the lesson goes and the
    lessons folder that keeps lessons in place, in that order, each searched after the one before,
    so a path that is the start of another is not found inside it."""
    at = 0
    for path in (str(kit), str(where), str(keep / ".ai" / "learnings")):
        found = line.find(path, at)
        if found == -1:
            return False
        at = found + len(path)
    return True


def test_a_service_whose_kit_folder_holds_only_working_files_hears_where_its_lesson_goes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-project-local-only#TC-08 (#AC-07): the parent layout, `orders` listed, its `.ai/`
    holding only `tasks` and `tmp`. `learnings-file` there picks the team project's file; stderr
    holds the `kit project:` note and one `passed over:` line that names `orders/.ai` with what it
    holds, the team folder, and `orders/.ai/learnings/`. Once that folder is made, the same run
    prints the relative path in `orders` and nothing on stderr."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    for name in ("tmp", "tasks"):
        (orders / ".ai" / name).mkdir(parents=True)

    code, out, err = _team_pick(capsys, orders)

    picked = team / ".ai" / "learnings" / f"{_TEAM_TASK}.md"
    assert (code, out) == (0, [str(picked)]), err
    assert (
        f"kit project: {team} (team project of service orders)" in err.splitlines()
    ), err
    (line,) = _passed_over(err)
    assert "holds only tasks, tmp;" in line, line
    assert _names_both(line, orders / ".ai", team, orders), line
    (orders / ".ai" / "learnings").mkdir()
    assert _team_pick(capsys, orders) == (0, [_TEAM_FILE], "")
    assert orders.joinpath(*_TEAM_FILE.split("/")).is_file()


def test_in_a_linked_worktree_the_line_names_the_worktrees_own_lessons_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-project-local-only#TC-08, the worktree: the parent layout, `orders` listed with only
    `.ai/tasks`, and a linked worktree of `orders` with no `.ai/`. The run in the worktree picks
    the team project's file, and its `passed over:` line names `orders/.ai` and the worktree's
    `.ai/learnings/`: once that is made, the run picks the relative path in the worktree, nothing
    on stderr, and `orders` gains no lessons folder."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    commit_all(orders)
    (orders / ".ai" / "tasks").mkdir(parents=True)
    worktree = linked_worktree(orders, orders / ".claude" / "worktrees" / "fix")

    code, out, err = _team_pick(capsys, worktree)

    picked = team / ".ai" / "learnings" / f"{_TEAM_TASK}.md"
    assert (code, out) == (0, [str(picked)]), err
    (line,) = _passed_over(err)
    assert "holds only tasks;" in line, line
    assert _names_both(line, orders / ".ai", team, worktree), line
    (worktree / ".ai" / "learnings").mkdir(parents=True)
    assert _team_pick(capsys, worktree) == (0, [_TEAM_FILE], "")
    assert not (orders / ".ai" / "learnings").exists()


def test_no_line_is_printed_where_no_kit_folder_was_passed_over(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-project-local-only#TC-08, the two controls: in the parent layout, `billing`, listed with
    no `.ai/`, gets the team project's file and the `kit project:` note alone; `private`, a
    repository in the team folder that the map does not list, whose `.ai/` holds only `tmp` and
    `tasks`, is its own kit project (#TC-04): the relative path, and nothing on stderr."""
    team = team_layout(tmp_path)
    billing = team / "billing"
    private = _repo(team / "private", {})
    for name in ("tmp", "tasks"):
        (private / ".ai" / name).mkdir(parents=True)

    code, out, err = _team_pick(capsys, billing)

    assert (code, out) == (0, [str(team / ".ai" / "learnings" / f"{_TEAM_TASK}.md")]), (
        err
    )
    assert err.startswith("kit project: ") and _passed_over(err) == [], err
    assert _team_pick(capsys, private) == (0, [_TEAM_FILE], "")
