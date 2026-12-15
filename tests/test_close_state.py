"""`close_state.py`: the close-state line computed from git instead of typed.

In the 2026-11-09 to 2026-12-03 window the operator had to ask whether work was committed, lessons
saved or the session safe to close in 8 of 8 deep-dived sessions, and one hand-typed "ready to
close" was false. The script says `no` for an uncommitted task path or declared running work, and
notes, never refuses, unpushed commits and the task's lessons: the operator pushes, and keeps the
shared lessons buffer uncommitted by choice.

Every repository is built under `tmp_path` with a local identity and signing off, and the remote
is a bare repository on disk, so no test reaches the network or the machine's configuration.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = (
    _REPO_ROOT
    / "plugins"
    / "core"
    / "skills"
    / "post-task-review"
    / "scripts"
    / "close_state.py"
)
_SLUG = "close-state-check"


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )


def _repo(tmp_path: Path) -> Path:
    """A repository with one committed task file and a lessons buffer holding one entry for the slug."""
    root = tmp_path / "repo"
    (root / ".ai").mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")
    (root / "task.py").write_text("x = 1\n", encoding="utf-8", newline="\n")
    (root / ".ai" / "learnings.md").write_text(
        f"# Learnings\n\n### [2031-01-01] a lesson\n- **Context**: {_SLUG}: a finding\n",
        encoding="utf-8",
        newline="\n",
    )
    _git(root, "add", "--", "task.py", ".ai")
    _git(root, "commit", "-q", "-m", "base", "--", "task.py", ".ai")
    return root


def _run(root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), "--slug", _SLUG, *flags],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=120,
    )


def test_a_clean_task_is_safe_to_close_with_its_notes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    done = _run(root, "--paths", "task.py", "--no-fetch")
    assert done.returncode == 0, done.stderr
    line = done.stdout.strip()
    assert line.startswith("Safe to close: yes - "), line
    assert f"1 lesson(s) for {_SLUG}" in line
    assert "no upstream, not pushed (cached, not fetched)" in line


def test_an_uncommitted_task_path_is_not_safe(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / "task.py").write_text("x = 2\n", encoding="utf-8", newline="\n")
    done = _run(root, "--paths", "task.py", "--no-fetch")
    assert done.stdout.startswith(
        "Safe to close: no - 1 uncommitted task path(s): task.py"
    ), done.stdout


def test_a_dirty_file_outside_the_task_does_not_count(tmp_path: Path) -> None:
    """The shared buffer stays uncommitted by the operator's choice: not the task's concern."""
    root = _repo(tmp_path)
    with (root / ".ai" / "learnings.md").open(
        "a", encoding="utf-8", newline="\n"
    ) as handle:
        handle.write("### [2031-01-02] another session's lesson\n")
    done = _run(root, "--paths", "task.py", "--no-fetch")
    assert done.stdout.startswith("Safe to close: yes - "), done.stdout


def test_declared_running_work_is_not_safe(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    done = _run(
        root, "--paths", "task.py", "--no-fetch", "--running", "the final gate run"
    )
    assert done.stdout.startswith(
        "Safe to close: no - still running: the final gate run"
    ), done.stdout


def test_unpushed_commits_are_a_note_and_not_a_no(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(root, "remote", "add", "origin", str(remote))
    _git(root, "push", "-q", "-u", "origin", "HEAD")
    (root / "task.py").write_text("x = 3\n", encoding="utf-8", newline="\n")
    _git(root, "commit", "-q", "-m", "local", "--", "task.py")
    done = _run(root, "--paths", "task.py")
    assert done.stdout.startswith("Safe to close: yes - 1 commit(s) not pushed"), (
        done.stdout
    )


def test_a_failed_fetch_says_the_push_state_is_unknown(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _git(root, "remote", "add", "origin", str(tmp_path / "no-such-remote.git"))
    done = _run(root, "--paths", "task.py")
    assert "push state unknown (fetch failed)" in done.stdout, done.stdout
    assert done.stdout.startswith("Safe to close: yes - "), done.stdout


def _commit(root: Path, text: str) -> None:
    (root / "task.py").write_text(text, encoding="utf-8", newline="\n")
    _git(root, "commit", "-q", "-m", text.strip(), "--", "task.py")


def _upstream(root: Path) -> str:
    """The branch's upstream, or "" when it has none."""
    done = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def test_the_push_note_counts_commits_no_remote_holds_not_those_ahead_of_the_upstream(
    tmp_path: Path,
) -> None:
    """A branch made from the remote's main tracks it, and `git push origin <branch>` without `-u`
    leaves it so: counted ahead of that upstream, work the remote held was called not pushed."""
    root = _repo(tmp_path)
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(root, "remote", "add", "origin", str(remote))
    _git(root, "push", "-q", "origin", "HEAD:refs/heads/main")
    _git(root, "fetch", "-q", "origin")

    # First, so a script that answers "pushed" for every branch fails here.
    _git(root, "switch", "-q", "-c", "never-pushed", "--track", "origin/main")
    _commit(root, "x = 10\n")
    _commit(root, "x = 11\n")
    done = _run(root, "--paths", "task.py")
    assert done.stdout.startswith("Safe to close: yes - 2 commit(s) not pushed;"), (
        done.stdout
    )

    _git(root, "switch", "-q", "-c", "tracks-main", "--track", "origin/main")
    _commit(root, "x = 20\n")
    _git(root, "push", "-q", "origin", "tracks-main")
    assert _upstream(root) == "origin/main"
    done = _run(root, "--paths", "task.py")
    assert done.stdout.startswith("Safe to close: yes - pushed;"), done.stdout

    _git(root, "switch", "-q", "-c", "no-upstream", "--no-track", "origin/main")
    _commit(root, "x = 30\n")
    _git(root, "push", "-q", "origin", "no-upstream")
    assert _upstream(root) == ""
    done = _run(root, "--paths", "task.py")
    assert done.stdout.startswith("Safe to close: yes - pushed;"), done.stdout


def test_outside_a_repository_it_cannot_measure(tmp_path: Path) -> None:
    done = _run(tmp_path, "--paths", "task.py", "--no-fetch")
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert done.stdout == ""
    # The script's own refusal, not Python's: a missing script also exits 2 with no output.
    assert "could not measure: not a git repository" in done.stderr, done.stderr


def test_without_task_paths_it_cannot_measure(tmp_path: Path) -> None:
    """TC-22 (review-weight-predicate): no `--paths` is still exit 2."""
    root = _repo(tmp_path)
    done = _run(root, "--no-fetch")
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert done.stdout == ""
    assert "--paths" in done.stderr and "required" in done.stderr, done.stderr


# The cold read of 2026-12-03: `git status` answers nothing for a path that matches nothing, so a
# mistyped task path printed "yes" and looked computed. These are the cases it found.


def test_a_task_path_that_matches_nothing_cannot_be_measured(tmp_path: Path) -> None:
    """TC-21 (review-weight-predicate): a path that matches nothing is still exit 2."""
    root = _repo(tmp_path)
    done = _run(root, "--paths", "task.py", "no/such/tsak.py", "--no-fetch")
    assert done.returncode == 2, (done.stdout, done.stderr)
    assert done.stdout == ""
    assert "matches nothing: no/such/tsak.py" in done.stderr, done.stderr


def test_a_new_untracked_task_file_is_not_safe_even_when_git_hides_untracked_files(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    _git(root, "config", "status.showUntrackedFiles", "no")
    (root / "new").mkdir()
    (root / "new" / "module.py").write_text("y = 1\n", encoding="utf-8", newline="\n")
    done = _run(root, "--paths", "task.py", "new/module.py", "--no-fetch")
    assert done.stdout.startswith(
        "Safe to close: no - 1 uncommitted task path(s): new/module.py"
    ), done.stdout


def test_the_lessons_note_counts_a_slug_in_backticks_or_followed_by_a_label(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    with (root / ".ai" / "learnings.md").open(
        "a", encoding="utf-8", newline="\n"
    ) as handle:
        handle.write(
            f"### [2031-01-02] b\n- **Context**: `{_SLUG}`: a second finding\n"
        )
        handle.write(
            f"### [2031-01-03] c\n- **Context**: {_SLUG} (T3): a third finding\n"
        )
        handle.write(
            f"### [2031-01-04] d\n- **Context**: {_SLUG}-extra: another task\n"
        )
    done = _run(root, "--paths", "task.py", "--no-fetch")
    assert f"3 lesson(s) for {_SLUG}" in done.stdout, done.stdout


def test_without_a_fetch_the_push_note_says_it_is_cached(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(root, "remote", "add", "origin", str(remote))
    _git(root, "push", "-q", "-u", "origin", "HEAD")
    done = _run(root, "--paths", "task.py", "--no-fetch")
    assert "pushed (cached, not fetched)" in done.stdout, done.stdout


def test_ignored_task_paths_are_named_and_still_measured(tmp_path: Path) -> None:
    """TC-19 (review-weight-predicate): a task whose paths git ignores still gets a line.

    `.specs/` is ignored here by ruling, so a stop that changed only a spec used to exit 2 with
    nothing printed. The uncommitted tracked file outside `--paths` is planted so that a build
    that scans the whole repository instead of the task's paths cannot pass."""
    root = _repo(tmp_path)
    (root / ".git" / "info" / "exclude").write_text(".specs/\n", encoding="utf-8")
    (root / ".specs").mkdir()
    (root / ".specs" / "a.md").write_text("a spec\n", encoding="utf-8", newline="\n")
    (root / "task.py").write_text("x = 9\n", encoding="utf-8", newline="\n")
    done = _run(root, "--paths", ".specs/a.md", "--no-fetch")
    assert done.returncode == 0, done.stderr
    line = done.stdout.strip()
    assert line.startswith("Safe to close: yes - "), line
    assert (
        "1 task path(s) git-ignored (kept on disk, never committed): .specs/a.md"
        in line
    ), line
    assert "task.py" not in line, line


def test_a_dirty_tracked_path_still_says_no_beside_an_ignored_one(
    tmp_path: Path,
) -> None:
    """TC-20 (review-weight-predicate): the ignored path is named, the tracked one is measured."""
    root = _repo(tmp_path)
    (root / ".git" / "info" / "exclude").write_text(".specs/\n", encoding="utf-8")
    (root / ".specs").mkdir()
    (root / ".specs" / "a.md").write_text("a spec\n", encoding="utf-8", newline="\n")
    (root / "task.py").write_text("x = 9\n", encoding="utf-8", newline="\n")
    done = _run(root, "--paths", "task.py", ".specs/a.md", "--no-fetch")
    assert done.returncode == 0, done.stderr
    line = done.stdout.strip()
    assert line.startswith("Safe to close: no - 1 uncommitted task path(s): task.py"), (
        line
    )
    assert (
        "1 task path(s) git-ignored (kept on disk, never committed): .specs/a.md"
        in line
    ), line


def test_a_staged_change_of_an_ignored_path_still_says_no(tmp_path: Path) -> None:
    """TC-39 (review-weight-predicate): ignored is not the same as clean.

    A file that was tracked, then removed from the index and excluded, shows as a staged deletion;
    an exit 0 that said `yes` there was the defect a blind reader found."""
    root = _repo(tmp_path)
    (root / "local.env").write_text("A=1\n", encoding="utf-8", newline="\n")
    _git(root, "add", "--", "local.env")
    _git(root, "commit", "-q", "-m", "track it", "--", "local.env")
    _git(root, "rm", "-q", "--cached", "--", "local.env")
    (root / ".git" / "info" / "exclude").write_text("local.env\n", encoding="utf-8")
    done = _run(root, "--paths", "local.env", "--no-fetch")
    assert done.returncode == 0, done.stderr
    line = done.stdout.strip()
    assert line.startswith(
        "Safe to close: no - 1 uncommitted task path(s): local.env"
    ), line
    assert "1 task path(s) git-ignored" in line, line


# Uncommitted team usage files. A team's sharing run writes its records as a new file under
# `.ai/team-usage/` in the team repository, and someone must commit it: until then the line says
# `no` and names it. The script looks in the repository root, in the root's parent folder and in
# each git repository directly inside either. Each case builds its folders under `tmp_path`: the
# task's repository is `_repo`'s, the workspace folder around it is `ws`, a sibling repository is
# `service-b`, and the team file names follow the share's pattern with synthetic times and
# suffixes. Every expected line is written out whole, so a line that changes anywhere fails.

_NOTES = (
    "main has no upstream, not pushed (cached, not fetched); "
    f"1 lesson(s) for {_SLUG} in .ai/learnings.md"
)
_UNCHANGED = f"Safe to close: yes - {_NOTES}\n"
_TEAM_MONTH = ".ai/team-usage/2031-01"
_FIRST = f"{_TEAM_MONTH}/20310101T000001Z-close-0000000a.jsonl"
_SECOND = f"{_TEAM_MONTH}/20310101T000002Z-close-0000000b.jsonl"
_THIRD = f"{_TEAM_MONTH}/20310101T000003Z-close-0000000c.jsonl"
_FOURTH = f"{_TEAM_MONTH}/20310101T000004Z-close-0000000d.jsonl"
_LEFTOVER = f"{_TEAM_MONTH}/.20310101T000005Z-close-0000000e.jsonl.tmp"

_NOT_ROOT = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="file modes decide the case: POSIX only, and root ignores them",
)


@pytest.fixture(scope="module")
def isolated_git_config(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A global git config of these tests' own: an empty excludes file, an empty hooks folder and
    `main` as the first branch, so a developer's global ignore file (one that ignores `.ai/` or
    `*.jsonl` would hide every team file), hooks or default branch cannot decide a case."""
    home = tmp_path_factory.mktemp("git-home")
    hooks = home / "no-hooks"
    hooks.mkdir()
    excludes = home / "no-excludes"
    excludes.write_text("", encoding="utf-8", newline="\n")
    config = home / "gitconfig"
    config.write_text(
        f"[core]\n\texcludesFile = {excludes.as_posix()}\n"
        f"\thooksPath = {hooks.as_posix()}\n"
        "[init]\n\tdefaultBranch = main\n",
        encoding="utf-8",
        newline="\n",
    )
    return config


@pytest.fixture
def isolated_git(
    isolated_git_config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Process state git reads, for the test that asks for it, the script's git calls included:
    the config above, no system config, and no repository looked for above the test's own folder,
    so a folder a case makes no repository is none even when the temporary folder sits inside a
    checkout."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(isolated_git_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))


def _team_repo(folder: Path) -> Path:
    """A git repository at `folder` with one commit, made as `_repo` makes its own."""
    folder.mkdir(parents=True, exist_ok=True)
    _git(folder, "init", "-q")
    _git(folder, "config", "user.name", "fixture")
    _git(folder, "config", "user.email", "fixture@example.invalid")
    (folder / "README.md").write_text("a repository\n", encoding="utf-8", newline="\n")
    _git(folder, "add", "--", "README.md")
    _git(folder, "commit", "-q", "-m", "base", "--", "README.md")
    return folder


def _plant(folder: Path, *names: str) -> None:
    """Team files at `names`, relative to `folder`; the script never reads their lines."""
    for name in names:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n", encoding="utf-8", newline="\n")


def _commit_team_files(folder: Path, *names: str) -> None:
    _plant(folder, *names)
    _git(folder, "add", "--", *names)
    _git(folder, "commit", "-q", "-m", "team files", "--", *names)


def _close(root: Path) -> subprocess.CompletedProcess[str]:
    return _run(root, "--paths", "task.py", "--no-fetch")


def _assert_line(done: subprocess.CompletedProcess[str], expected: str) -> None:
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, ""), (
        done.returncode,
        done.stdout,
        done.stderr,
    )


@pytest.mark.usefixtures("isolated_git")
def test_with_no_team_usage_folder_near_the_repository_the_line_is_unchanged(
    tmp_path: Path,
) -> None:
    """The whole line, stdout and stderr, as it was before the team check existed."""
    root = _repo(tmp_path)
    _assert_line(_close(root), _UNCHANGED)


@pytest.mark.usefixtures("isolated_git")
def test_committed_team_files_add_no_reason(tmp_path: Path) -> None:
    """A workspace repository with the task's repository inside it, and a sibling repository,
    each holding only committed team files: the line is as it was. Then one untracked file in each
    is the control that the three folders were read: each is named once, its committed file not
    counted, in the order root, parent, sibling."""
    workspace = _team_repo(tmp_path / "ws")
    root = _repo(workspace)
    sibling = _team_repo(workspace / "service-b")
    _commit_team_files(workspace, _FIRST)
    _commit_team_files(root, _SECOND)
    _commit_team_files(sibling, _THIRD)
    _assert_line(_close(root), _UNCHANGED)

    for folder in (workspace, root, sibling):
        _plant(folder, _FOURTH)
    expected = (
        f"Safe to close: no - 1 uncommitted team usage file(s) in .: {_FOURTH}; "
        f"1 uncommitted team usage file(s) in ..: {_FOURTH}; "
        f"1 uncommitted team usage file(s) in ../service-b: {_FOURTH}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_the_status_of_a_team_folder_takes_no_optional_lock(tmp_path: Path) -> None:
    """A committed team file whose time changed makes a plain `git status` rewrite the index; the
    script's status there leaves it as it was. The plain status after it is the control that shows
    the index comparison can fail."""
    workspace = _team_repo(tmp_path / "ws")
    root = _repo(workspace)
    _commit_team_files(workspace, _FIRST)
    os.utime(workspace / _FIRST, (1_600_000_000, 1_600_000_000))
    index = workspace / ".git" / "index"
    before = index.read_bytes()

    _assert_line(_close(root), _UNCHANGED)
    assert index.read_bytes() == before

    _git(workspace, "status", "--porcelain", "--", ".ai/team-usage")
    assert index.read_bytes() != before


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize(
    "kit_usage",
    [None, 'mandated = ["post-task-review"]\n'],
    ids=["no-settings-file", "sharing-not-switched-on"],
)
def test_untracked_team_files_in_the_workspace_say_no_with_three_paths_shown(
    tmp_path: Path, kit_usage: str | None
) -> None:
    """Four untracked files in the workspace's team folder: the count is four, exactly three
    paths are shown, relative to the workspace repository, and the label is `..`. The workspace's
    sharing setting is not read: a settings file that does not switch sharing on changes nothing."""
    workspace = _team_repo(tmp_path / "ws")
    root = _repo(workspace)
    _plant(workspace, _FOURTH, _THIRD, _SECOND, _FIRST)
    if kit_usage is not None:
        (workspace / ".ai" / "kit-usage.toml").write_text(
            kit_usage, encoding="utf-8", newline="\n"
        )
    expected = (
        "Safe to close: no - 4 uncommitted team usage file(s) in ..: "
        f"{_FIRST}, {_SECOND}, {_THIRD}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_an_untracked_team_file_in_the_repository_itself_is_named_once(
    tmp_path: Path,
) -> None:
    """The root's own team folder is labelled `.`, and the root, which its parent lists again
    beside the other entries, gives one reason, not two."""
    workspace = _team_repo(tmp_path / "ws")
    root = _repo(workspace)
    _plant(root, _FIRST)
    expected = (
        "Safe to close: no - 1 uncommitted team usage file(s) in .: "
        f"{_FIRST}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_a_leftover_temporary_team_file_in_a_sibling_repository_is_named(
    tmp_path: Path,
) -> None:
    """A share that crashed can leave its temporary file behind; it is uncommitted like any other
    file, and the sibling's label is relative to the root."""
    workspace = _team_repo(tmp_path / "ws")
    root = _repo(workspace)
    sibling = _team_repo(workspace / "service-b")
    _plant(sibling, _LEFTOVER)
    expected = (
        "Safe to close: no - 1 uncommitted team usage file(s) in ../service-b: "
        f"{_LEFTOVER}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_an_untracked_team_file_in_a_specs_repository_beside_the_root_is_named(
    tmp_path: Path,
) -> None:
    """The specs layout: the workspace folder is no repository, and the team folder is in the
    `specs` repository beside the task's."""
    workspace = tmp_path / "ws"
    root = _repo(workspace)
    specs = _team_repo(workspace / "specs")
    _plant(specs, _FIRST)
    expected = (
        "Safe to close: no - 1 uncommitted team usage file(s) in ../specs: "
        f"{_FIRST}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_an_untracked_team_file_in_a_repository_inside_the_root_is_named(
    tmp_path: Path,
) -> None:
    """A repository directly inside the root is labelled by its name."""
    root = _repo(tmp_path)
    tools = _team_repo(root / "tools")
    _plant(tools, _FIRST)
    expected = (
        "Safe to close: no - 1 uncommitted team usage file(s) in tools: "
        f"{_FIRST}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_an_untracked_team_file_in_a_linked_worktree_beside_the_root_is_named(
    tmp_path: Path,
) -> None:
    """A linked worktree, whose `.git` is a file and not a folder, is a repository beside the
    root too: its untracked team file is named, with its label."""
    workspace = tmp_path / "ws"
    root = _repo(workspace)
    worktree = workspace / "service-b"
    origin = _team_repo(tmp_path / "service-b-main")
    _git(origin, "worktree", "add", "-q", "--detach", str(worktree))
    assert (worktree / ".git").is_file(), "the worktree's .git is no file"
    _plant(worktree, _FIRST)
    expected = (
        "Safe to close: no - 1 uncommitted team usage file(s) in ../service-b: "
        f"{_FIRST}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_a_committed_team_file_changed_in_the_working_tree_is_named(
    tmp_path: Path,
) -> None:
    workspace = _team_repo(tmp_path / "ws")
    root = _repo(workspace)
    _commit_team_files(workspace, _FIRST)
    (workspace / _FIRST).write_text("{}\n{}\n", encoding="utf-8", newline="\n")
    expected = (
        "Safe to close: no - 1 uncommitted team usage file(s) in ..: "
        f"{_FIRST}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_a_deleted_and_a_staged_team_file_are_named_and_a_committed_one_is_not(
    tmp_path: Path,
) -> None:
    workspace = _team_repo(tmp_path / "ws")
    root = _repo(workspace)
    _commit_team_files(workspace, _FIRST, _SECOND)
    (workspace / _SECOND).unlink()
    _plant(workspace, _THIRD)
    _git(workspace, "add", "--", _THIRD)
    expected = (
        "Safe to close: no - 2 uncommitted team usage file(s) in ..: "
        f"{_SECOND}, {_THIRD}; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_a_team_folder_in_a_parent_that_is_no_repository_could_not_be_checked(
    tmp_path: Path,
) -> None:
    """Git fails there, and a found team folder git cannot read is never a pass."""
    workspace = tmp_path / "ws"
    root = _repo(workspace)
    _plant(workspace, _FIRST)
    expected = (
        f"Safe to close: no - team usage files could not be checked in ..; {_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@pytest.mark.usefixtures("isolated_git")
def test_a_team_folder_in_a_repository_git_cannot_read_could_not_be_checked(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "ws"
    root = _repo(workspace)
    sibling = _team_repo(workspace / "service-b")
    _plant(sibling, _FIRST)
    (sibling / ".git" / "index").write_bytes(b"garbage, not an index\n" * 4)
    expected = (
        "Safe to close: no - team usage files could not be checked in ../service-b; "
        f"{_NOTES}\n"
    )
    _assert_line(_close(root), expected)


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
def test_a_sibling_folder_the_user_cannot_enter_is_skipped_silently(
    tmp_path: Path,
) -> None:
    """With no team folder anywhere, a repository beside the root that the user may not enter
    adds nothing: the line, stderr and the exit code are as they were."""
    root = _repo(tmp_path)
    locked = _team_repo(tmp_path / "locked")
    assert os.path.lexists(locked / ".git")
    locked.chmod(0)
    try:
        assert not os.path.lexists(locked / ".git"), "the folder's mode did not bite"
        done = _close(root)
    finally:
        locked.chmod(0o755)
    _assert_line(done, _UNCHANGED)


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
def test_a_parent_the_user_may_enter_but_not_list_is_skipped_silently(
    tmp_path: Path,
) -> None:
    """The mode a parent folder owned by another user at 0711 gives this user: enter, not list."""
    workspace = tmp_path / "ws"
    root = _repo(workspace)
    workspace.chmod(0o100)
    try:
        with pytest.raises(PermissionError):
            os.listdir(workspace)
        done = _close(root)
    finally:
        workspace.chmod(0o755)
    _assert_line(done, _UNCHANGED)


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
def test_a_team_folder_in_an_ai_folder_the_user_cannot_enter_is_skipped_silently(
    tmp_path: Path,
) -> None:
    """A sibling repository's `.ai`, which holds an untracked team file, at mode 0: its team
    folder cannot be stat'ed, so no team folder is found there, and the line, stderr and the
    exit code are as they were. Twin: with the mode restored, the same file is named."""
    workspace = tmp_path / "ws"
    root = _repo(workspace)
    sibling = _team_repo(workspace / "service-b")
    _plant(sibling, _FIRST)
    holder = sibling / ".ai"
    holder.chmod(0)
    try:
        assert not os.path.lexists(holder / "team-usage"), (
            "the folder's mode did not bite"
        )
        done = _close(root)
    finally:
        holder.chmod(0o755)
    _assert_line(done, _UNCHANGED)
    _assert_line(
        _close(root),
        "Safe to close: no - 1 uncommitted team usage file(s) in ../service-b: "
        f"{_FIRST}; {_NOTES}\n",
    )
