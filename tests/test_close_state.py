"""`close_state.py`: the close-state line computed from git instead of typed.

In the 2026-11-09 to 2026-12-03 window the operator had to ask whether work was committed, lessons
saved or the session safe to close in 8 of 8 deep-dived sessions, and one hand-typed "ready to
close" was false. The script says `no` for an uncommitted task path or declared running work, and
notes, never refuses, unpushed commits and the task's lessons: the operator pushes, and keeps the
shared lessons buffer uncommitted by choice.

Every repository is built under `tmp_path` with a local identity and signing off, and the remote
is a bare repository on disk, so no test reaches the network or the machine's configuration.
"""

import subprocess
import sys
from pathlib import Path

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
