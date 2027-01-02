"""`close_state.py`: the close-state line computed from git instead of typed.

In the 2026-11-09 to 2026-12-03 window the operator had to ask whether work was committed, lessons
saved or the session safe to close in 8 of 8 deep-dived sessions, and one hand-typed "ready to
close" was false. The script says `no` for an uncommitted task path or declared running work, and
notes, never refuses, unpushed commits and the task's lessons: the operator pushes, and keeps the
shared lessons buffer uncommitted by choice.

Every repository is built under `tmp_path` with a local identity and signing off, and the remote
is a bare repository on disk, so no test reaches the network or the machine's configuration.
"""

import ast
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from types import ModuleType

import pytest
from test_kit_project import (
    linked_worktree,
    load_copy,
    plant_kit_folder,
    specs_team_layout,
    team_layout,
)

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


@pytest.fixture(autouse=True)
def _planted_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty home folder for the script (state, not code): with `--finished` it reads the
    person's settings in `~/.lemmi-ai-kit.toml`, and a contributor's own file must not change a
    case (tests/test_settings.py)."""
    home = tmp_path / "planted-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))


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


_NOT_CHECKED = (
    "Not checked: size and reader. Add --finished when the task is finished\n"
)


def _run(
    root: Path, *flags: str, slug: str = _SLUG
) -> subprocess.CompletedProcess[str]:
    return _without_note(
        subprocess.run(
            [sys.executable, "-B", str(_SCRIPT), "--slug", slug, *flags],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=120,
        ),
        flags,
    )


def _without_note(
    done: subprocess.CompletedProcess[str], flags: tuple[str, ...] | list[str]
) -> subprocess.CompletedProcess[str]:
    """A call without `--finished` prints one line more, `Not checked: …`, above what it printed
    before. It is checked here, whole, and taken off, so that every test
    still compares the rest byte for byte; nothing is printed with exit 2, and so nothing is taken.
    With `--finished` the one line `Faults: …` is taken off the same way, and so are the lines
    `Checks: …`: their cases stand in test_close_state_faults.py and test_close_state_checks.py."""
    done.stdout = _without_note_text(done.stdout, flags)
    return done


def _without_note_text(stdout: str, flags: tuple[str, ...] | list[str]) -> str:
    """`_without_note` for output read some other way."""
    if "--finished" in flags and stdout:
        lines = stdout.splitlines(keepends=True)
        faults = [line for line in lines if line.startswith("Faults: ")]
        assert len(faults) == 1, stdout
        lines.remove(faults[0])
        return "".join(line for line in lines if not line.startswith("Checks"))
    if not stdout:
        return stdout
    assert stdout.startswith(_NOT_CHECKED), stdout
    return stdout.removeprefix(_NOT_CHECKED)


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


@pytest.mark.parametrize("form", ["alone", "group"])
def test_exported_git_settings_never_point_the_check_at_another_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    """A shell that exports GIT_DIR and GIT_WORK_TREE, as one for a dotfiles repository does, makes
    every git of the session read that repository: here a clean one with the same `task.py`. The
    task's own change, in the working folder's repository, still makes the line `no`."""
    root = _repo(tmp_path)
    other = _repo(tmp_path / "other")
    (root / "task.py").write_text("x = 2\n", encoding="utf-8", newline="\n")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    flags = ["--paths", "task.py", *(["--no-fetch"] if form == "alone" else [])]

    done = _run(root, *(["--repo", "."] if form == "group" else []), *flags)

    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("Safe to close: no - "), done.stdout
    assert "1 uncommitted task path(s): task.py; " in done.stdout, done.stdout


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


# --- The lessons store (learnings-storage-and-sharing, C-40) -----------------------------------
#
# A task's lessons live in the legacy buffer `.ai/learnings.md`, counted by Context as before, and
# in its own store files `.ai/learnings/<slug>.md` and `<slug>--<n>.md`, every entry counted. The
# fixture is S10-close: each wrong rule gives a count no other rule gives, so the expected values
# come from its construction and never from the script's output. For slug `alpha-task`:
#   right rule: 1 legacy entry by Context + 4 in alpha-task.md + 1 in alpha-task--2.md = 6;
#   the legacy buffer alone 1, the task's store files alone 5, a prefix match that also takes
#   alpha-task-extra.md 7, every legacy entry beside the task's files 8; counting by Context in
#   every file 2, or 3 with a plain prefix match that also takes alpha-task-extra.

_TASK = "alpha-task"
_STORE_NOTE = "lesson(s) for {slug} in .ai/learnings.md and .ai/learnings/"
# What the reason for `no` adds behind the name of a lessons file that is a pipe or a device.
_WAY_OUT = ": put a regular file in its place or remove it"


def _entry(title: str, context: str, category: str, extra: str = "") -> str:
    """One conforming `### [YYYY-MM-DD] title` block, every field synthetic."""
    return (
        f"### [2026-12-01] {title}\n"
        f"- **Context**: {context}\n"
        "- **Finding**: a synthetic finding\n"
        "- **Impact**: a synthetic impact\n"
        f"{extra}"
        f"- **Category**: `{category}`\n\n"
    )


_S10_CLOSE: dict[str, str] = {
    # 3 legacy entries in two sections; only the first one's Context opens with alpha-task.
    ".ai/learnings.md": (
        "# Project Learnings\n\nA synthetic legacy buffer.\n\n## Common Pitfalls\n\n"
        + _entry("Legacy lesson one", "alpha-task: the legacy part", "pitfall")
        + _entry(
            "Legacy lesson two", "delta-task: a task with no store file", "pitfall"
        )
        + "## Pattern Discoveries\n\n"
        + _entry("Legacy lesson three", "epsilon-task: another one", "pattern")
    ),
    # 4 entries, none whose Context opens with the slug, one title holding ": ".
    ".ai/learnings/alpha-task.md": (
        "## Pattern Discoveries\n\n"
        + _entry(
            "Gate: appends stay unmatched", "the gate's arms: `append_only`", "pattern"
        )
        + _entry("Store lesson two", "the writer's rule", "pattern")
        + _entry("Store lesson three", "the nudge's count", "pattern")
        + _entry("Store lesson four", "the table's key", "pattern")
    ),
    ".ai/learnings/alpha-task--2.md": (
        "## Common Pitfalls\n\n"
        + _entry("Part file lesson", "a held default file", "pitfall")
    ),
    # 2 entries: one repeats an alpha-task entry and its Context opens with alpha-task.
    ".ai/learnings/2026-12-01-beta-topic.md": (
        "## Pattern Discoveries\n\n"
        + _entry(
            "A repeated finding",
            "alpha-task: the gate's arms again: `append_only`",
            "pattern",
            "- **Repeats**: .ai/learnings/alpha-task.md: Gate: appends stay unmatched\n",
        )
        + _entry("Beta topic lesson", "delta-task: a topic note", "pattern")
    ),
    # Not store entries: README.md is left out, and notes.txt is not a `*.md` file.
    ".ai/learnings/README.md": (
        "# The lessons store\n\nOne file per task. An entry looks like this:\n\n"
        "### [YYYY-MM-DD] An example title\n\n"
        "### [YYYY-MM-DD] A second example title\n"
    ),
    ".ai/learnings/notes.txt": _entry(
        "A note, not an entry", "alpha-task: a note", "pattern"
    ),
    # A slug that shares alpha-task's prefix: another task's file.
    ".ai/learnings/alpha-task-extra.md": (
        "## Pattern Discoveries\n\n"
        + _entry("Extra task lesson", "alpha-task-extra: a neighbour", "pattern")
    ),
    "task.py": "x = 1\n",
}


def _s10_close(tmp_path: Path) -> Path:
    """S10-close, committed in a fresh repository: 11 entries, 6 of them alpha-task's."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")
    for relative, text in _S10_CLOSE.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    _git(root, "add", "--", ".")
    _git(root, "commit", "-q", "-m", "S10-close")
    return root


def _lessons_note(done: subprocess.CompletedProcess[str]) -> str:
    """The lessons note of a printed line, after asserting the line was printed and is one line."""
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert done.stdout.count("\n") == 1, done.stdout
    line = done.stdout.strip()
    assert line.startswith("Safe to close: yes - "), line
    notes = [note for note in line.split("; ") if "lesson" in note]
    assert len(notes) == 1, line
    return notes[0]


def _assert_counts(
    done: subprocess.CompletedProcess[str], slug: str, count: int
) -> None:
    note = _lessons_note(done)
    assert note == f"{count} " + _STORE_NOTE.format(slug=slug), note
    assert "unknown" not in note, note


def _assert_unknown(
    done: subprocess.CompletedProcess[str], slug: str, unreadable: str
) -> None:
    note = _lessons_note(done)
    assert note.startswith(f"lesson count for {slug} unknown"), note
    assert unreadable in note, note
    # No number for the count: not 0, and not the count of the files it could read.
    assert re.search(r"\d+ lesson", note) is None, note


def test_tc170_the_lessons_note_counts_the_legacy_buffer_and_the_tasks_store_files(
    tmp_path: Path,
) -> None:
    """TC-170 (a). The base script read the legacy buffer alone: 1."""
    root = _s10_close(tmp_path)

    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_counts(done, _TASK, 6)


def test_tc170_a_slug_with_no_store_file_is_counted_and_never_unknown(
    tmp_path: Path,
) -> None:
    """TC-170 (c), (d): the guard against reading a missing default file as one that cannot be
    read, which says unknown in both."""
    root = _s10_close(tmp_path)

    # (c) A legacy entry's slug that no store file carries: 1, not 2 (Context in every file).
    done = _run(root, "--paths", "task.py", "--no-fetch", slug="delta-task")
    _assert_counts(done, "delta-task", 1)

    # (d) A slug no entry names: 0. No store file of the slug while the folder exists is not a
    # file that cannot be read, so neither (c) nor (d) may say unknown.
    done = _run(root, "--paths", "task.py", "--no-fetch", slug="omega-task")
    _assert_counts(done, "omega-task", 0)


def test_tc170_without_the_legacy_buffer_the_store_files_still_count(
    tmp_path: Path,
) -> None:
    """TC-170 (b): 5, never the 0 the base script gave with the legacy buffer absent."""
    root = _s10_close(tmp_path)
    _git(root, "rm", "-q", "--", ".ai/learnings.md")
    _git(root, "commit", "-q", "-m", "drained", "--", ".ai/learnings.md")
    assert not (root / ".ai" / "learnings.md").exists()

    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_counts(done, _TASK, 5)


def test_tc171_a_folder_at_one_of_the_tasks_part_paths_makes_the_count_unknown(
    tmp_path: Path,
) -> None:
    """TC-171 (a): HELD's shape at `alpha-task--3.md`; skipping it would print 6."""
    root = _s10_close(tmp_path)
    (root / ".ai" / "learnings" / "alpha-task--3.md").mkdir()

    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_unknown(done, _TASK, ".ai/learnings/alpha-task--3.md")


def test_tc171_a_folder_in_place_of_the_legacy_buffer_makes_the_count_unknown(
    tmp_path: Path,
) -> None:
    """TC-171 (b): the base script printed 0 here (`is_file()` is false for a folder); skipping
    the folder would print 5."""
    root = _s10_close(tmp_path)
    (root / ".ai" / "learnings.md").unlink()
    (root / ".ai" / "learnings.md").mkdir()

    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_unknown(done, _TASK, ".ai/learnings.md")


def test_tc176_another_tasks_unreadable_file_leaves_the_count_a_number(
    tmp_path: Path,
) -> None:
    """TC-176 (a): HELD at `.ai/learnings/held.md` is not the task's, so the count is 6.

    The positive precondition: the same folder at one of the task's paths says unknown."""
    root = _s10_close(tmp_path)
    held = root / ".ai" / "learnings" / "held.md"
    held.mkdir()

    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_counts(done, _TASK, 6)

    shutil.move(held, root / ".ai" / "learnings" / "alpha-task--4.md")
    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_unknown(done, _TASK, ".ai/learnings/alpha-task--4.md")


def test_tc176_a_part_file_past_9_counts(tmp_path: Path) -> None:
    """TC-176 (b): 7. Part files `--2` to `--9` only give 6, a prefix match 8."""
    root = _s10_close(tmp_path)
    part = root / ".ai" / "learnings" / "alpha-task--10.md"
    part.write_text(
        "## Common Pitfalls\n\n" + _entry("Tenth part lesson", "a busy day", "pitfall"),
        encoding="utf-8",
        newline="\n",
    )
    _git(root, "add", "--", ".ai/learnings/alpha-task--10.md")
    _git(root, "commit", "-q", "-m", "part 10", "--", ".ai/learnings/alpha-task--10.md")

    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_counts(done, _TASK, 7)


def test_tc176_a_session_with_no_task_passes_its_files_stem(tmp_path: Path) -> None:
    """TC-176 (c): 2, the entries of `2026-12-01-beta-topic.md`; counting by Context alone gives
    0, since no entry's Context opens with that stem."""
    root = _s10_close(tmp_path)

    done = _run(root, "--paths", "task.py", "--no-fetch", slug="2026-12-01-beta-topic")
    _assert_counts(done, "2026-12-01-beta-topic", 2)


def test_a_file_at_ai_is_a_store_that_cannot_be_read_and_the_count_is_unknown(
    tmp_path: Path,
) -> None:
    """G-3 as written, by the coordinator's ruling of 2026-12-14, which reverses the earlier one
    (a file at `.ai` held no store and counted 0): a file standing at `.ai` makes reading the
    legacy buffer raise an `OSError` (`NotADirectoryError` on POSIX), so the count is unknown,
    naming the buffer, never 0, as the lint names it NOT CHECKED.

    The positive precondition: with no `.ai` at all there is no store and the count is 0, the
    answer a file at `.ai` must not give; a file at `.ai/learnings`, where the folder should be,
    says unknown as CH-35 rules."""
    root = _s10_close(tmp_path)
    store = root / ".ai" / "learnings"
    shutil.rmtree(store)
    store.write_text("not a folder\n", encoding="utf-8", newline="\n")
    assert store.is_file()

    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_unknown(done, _TASK, ".ai/learnings is a file")

    shutil.rmtree(root / ".ai")
    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_counts(done, _TASK, 0)

    (root / ".ai").write_text("not a folder\n", encoding="utf-8", newline="\n")
    assert (root / ".ai").is_file()

    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_unknown(done, _TASK, "cannot read .ai/learnings.md (")


@pytest.mark.skipif(not os.path.exists("/dev/fd"), reason="no /dev/fd on this system")
@pytest.mark.parametrize(
    "target",
    [
        "/dev/stdin",
        "/dev/stdout",
        "/dev/stderr",
        "/dev/fd/0",
        "/proc/self/fd/0",
        "relative",
        "a second link",
        "a link to /dev",
        "a link to /dev/fd",
        "back out of a link to /dev/fd",
        "other letters",
    ],
)
def test_a_link_to_what_the_caller_holds_open_is_a_no(
    tmp_path: Path, target: str
) -> None:
    """Behind such a link stands the caller's input. As the null device, which most callers give, it
    was a store with no lessons, and as a file its entries were counted: a `yes` both times. Git
    carries a link to a folder too, so the name can stand behind a second link."""
    root = _s10_close(tmp_path)
    lessons, sub = root / ".ai" / "learnings.md", root / "sub"
    lessons.unlink()
    if target == "relative":
        up = os.path.relpath("/dev/stdin", os.path.realpath(root / ".ai"))
        lessons.symlink_to(up)
    elif target == "a second link":
        (tmp_path / "second.md").symlink_to("/dev/stdin")
        lessons.symlink_to(tmp_path / "second.md")
    elif target == "a link to /dev":
        sub.symlink_to("/dev")
        lessons.symlink_to("../sub/fd/0")
    elif target == "a link to /dev/fd":
        sub.symlink_to("/dev/fd")
        lessons.symlink_to("../sub/0")
    elif target == "back out of a link to /dev/fd":
        sub.symlink_to("/dev/fd")
        lessons.symlink_to("../sub/../fd/0")
    elif target == "other letters":
        if not os.path.exists("/Dev/stdin"):
            pytest.skip("this system tells /Dev from /dev")
        lessons.symlink_to("/Dev/stdin")
    else:
        lessons.symlink_to(target)
    entry = tmp_path / "input.md"
    entry.write_text(_entry("Not ours", f"{_TASK}: x", "pitfall"), encoding="utf-8")
    out, errors = tmp_path / "out.txt", tmp_path / "errors.txt"

    for given in (Path(os.devnull), entry):
        with given.open("rb") as held, out.open("wb") as said, errors.open("wb") as bad:
            subprocess.run(
                [sys.executable, "-B", str(_SCRIPT), "--slug", _TASK]
                + ["--no-fetch", "--paths", "task.py"],
                cwd=root,
                stdin=held,
                stdout=said,
                stderr=bad,
                check=True,
                timeout=60,
            )
        line = _without_note_text(out.read_text(encoding="utf-8"), [])
        why = "cannot read .ai/learnings.md (not a regular file)"
        assert line.startswith(f"Safe to close: no - {why}{_WAY_OUT}; "), (given, line)
        assert re.search(r"\d+ lesson", line) is None, (given, line)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("form", ["alone", "groups"])
@pytest.mark.parametrize("buffer", ["a folder", "a dead link"])
def test_an_unreadable_buffer_hides_no_pipe_in_the_tasks_own_file(
    tmp_path: Path, buffer: str, form: str
) -> None:
    """The first file that could not be read ended the count, so nobody looked at the next. Control:
    without the pipe the buffer is named and the line is a `yes`, as before."""
    root = _s10_close(tmp_path)
    group = ["--repo", "."] if form == "groups" else ["--no-fetch"]
    (root / ".ai" / "learnings.md").unlink()
    if buffer == "a folder":
        (root / ".ai" / "learnings.md").mkdir()
    else:
        (root / ".ai" / "learnings.md").symlink_to("gone.md")
    done = _run(root, *group, "--paths", "task.py", slug=_TASK)
    _assert_unknown(done, _TASK, "cannot read .ai/learnings.md (")

    os.mkfifo(root / ".ai" / "learnings" / f"{_TASK}--7.md")
    done = _run(root, *group, "--paths", "task.py", slug=_TASK)
    kit = f" in the kit project {os.path.realpath(root)}" if form == "groups" else ""
    why = f"cannot read .ai/learnings/{_TASK}--7.md (not a regular file){kit}"
    assert done.stdout.startswith(f"Safe to close: no - {why}{_WAY_OUT}; "), done
    assert re.search(r"\d+ lesson", done.stdout) is None, done


def test_a_dead_link_at_ai_is_a_store_that_cannot_be_read(tmp_path: Path) -> None:
    """Under such a link every system raises `FileNotFoundError`, as for a missing file, so the
    count was 0. Control: a link at `.ai` to a folder with no store in it counts 0."""
    root = _s10_close(tmp_path)
    shutil.rmtree(root / ".ai")
    empty = tmp_path / "empty"
    empty.mkdir()
    _link(root / ".ai", empty)
    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_counts(done, _TASK, 0)

    empty.rmdir()
    done = _run(root, "--paths", "task.py", "--no-fetch", slug=_TASK)
    _assert_unknown(done, _TASK, "cannot read .ai/learnings.md (")


@pytest.mark.parametrize(
    ("above", "missing"),
    [
        ("nothing", True),
        ("a folder", True),
        ("a link to a folder", True),
        ("a file", False),
        ("a link to a file", False),
        ("a dead link", False),
    ],
)
def test_what_stands_above_a_path_decides_whether_it_is_missing(
    tmp_path: Path, above: str, missing: bool
) -> None:
    """Windows raises `FileNotFoundError` for a path under a file too, so the error alone made a file
    at `.ai` a store with 0 lessons there. The folder `learnings` is one level down, its files two."""
    module = load_copy(_SCRIPT.relative_to(_REPO_ROOT).as_posix())
    folder, file, store = tmp_path / "folder", tmp_path / "file", tmp_path / ".ai"
    folder.mkdir()
    file.touch()
    if above == "a folder":
        store.mkdir()
    elif above == "a file":
        store.touch()
    elif above != "nothing":
        targets = {"a link to a folder": folder, "a link to a file": file}
        _link(store, targets.get(above, tmp_path / "gone"))
    for path in ("learnings.md", "learnings", "learnings/alpha-task.md"):
        assert module.nothing_at(store / path) is missing, path


def test_a_dead_link_in_the_place_of_a_path_is_not_missing(tmp_path: Path) -> None:
    """The link stands there, though the system finds nothing behind it."""
    module = load_copy(_SCRIPT.relative_to(_REPO_ROOT).as_posix())
    _link(tmp_path / "learnings.md", tmp_path / "gone")
    assert module.nothing_at(tmp_path / "learnings.md") is False
    assert module.nothing_at(tmp_path / "other.md") is True


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("form", ["alone", "groups"])
@pytest.mark.parametrize(
    "shape", ["a named pipe", "a link to standard input", "a link to a device"]
)
@pytest.mark.parametrize("place", [".ai/learnings.md", ".ai/learnings/alpha-task.md"])
def test_a_lessons_file_that_is_no_regular_file_is_a_no_and_never_waited_for(
    tmp_path: Path, place: str, shape: str, form: str
) -> None:
    """Git carries a link to `/dev/stdin` into every clone, and a run that opened one read its own
    input, for ever where the caller holds it open; a named pipe waits for a writer. Guard: a run
    that waits fails at the time limit. Controls: a link to a regular file is read as the file, and
    one to the null device is an empty file, as for the lints."""
    root = _s10_close(tmp_path)
    group = ["--repo", "."] if form == "groups" else ["--no-fetch"]
    held_open, writer = os.pipe()

    def close() -> str:
        done = subprocess.run(
            [sys.executable, "-B", str(_SCRIPT), "--slug", _TASK]
            + [*group, "--paths", "task.py"],
            cwd=root,
            stdin=held_open,
            capture_output=True,
            encoding="utf-8",
            check=False,
            timeout=30,
        )
        assert (done.returncode, done.stderr) == (0, ""), done
        return _without_note_text(done.stdout, [])

    try:
        alone = close()
        moved = (root / place).rename(tmp_path / "moved.md")
        (root / place).symlink_to(moved)
        linked = close()
        (root / place).unlink()
        (root / place).symlink_to(os.devnull)
        emptied = close()
        (root / place).unlink()
        if shape == "a named pipe":
            os.mkfifo(root / place)
        elif shape == "a link to a device":
            (root / place).symlink_to(
                "/dev/ptmx"
            )  # a read of it waits, and gives nothing
        else:
            (root / place).symlink_to("/dev/stdin")
        refused = close()
    finally:
        os.close(held_open)
        os.close(writer)

    assert alone.startswith("Safe to close: yes - "), alone
    assert f"6 lesson(s) for {_TASK} in " in alone, alone
    assert linked == alone
    assert emptied.startswith("Safe to close: yes - "), emptied
    assert re.search(rf"\b[0-5] lesson\(s\) for {_TASK} in ", emptied), emptied
    kit = f" in the kit project {os.path.realpath(root)}" if form == "groups" else ""
    why = f"cannot read {place} (not a regular file){kit}"
    assert refused.startswith(f"Safe to close: no - {why}{_WAY_OUT}; "), refused
    assert f"lesson count for {_TASK} unknown: {why}" in refused, refused
    assert re.search(r"\d+ lesson", refused) is None, refused


# Uncommitted team usage files. A team's sharing run writes its records as a new file under
# `.ai/team-usage/` in the team repository, and someone must commit it: until then the line says
# `no` and names it. The script looks in the repository root, in the root's parent folder and in
# each git repository directly inside either. Each case builds its folders under `tmp_path`: the
# task's repository is `_repo`'s, the workspace folder around it is `ws`, a sibling repository is
# `service-b`, and the team file names follow the share's pattern with synthetic times and
# suffixes. Every expected line is written out whole, so a line that changes anywhere fails.

_NOTES = (
    "main has no upstream, not pushed (cached, not fetched); "
    f"1 lesson(s) for {_SLUG} in .ai/learnings.md and .ai/learnings/"
)
_UNCHANGED = f"{_NOT_CHECKED}Safe to close: yes - {_NOTES}\n"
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
    """The whole output, the line `Not checked: …` included: `tests/test_usage_check.py` compares
    it with `_UNCHANGED`. `_run` has checked that line and is given it back here."""
    done = _run(root, "--paths", "task.py", "--no-fetch")
    done.stdout = f"{_NOT_CHECKED}{done.stdout}" if done.stdout else done.stdout
    return done


def _assert_line(done: subprocess.CompletedProcess[str], expected: str) -> None:
    # Each runner has checked the line `Not checked: …` already; `_close` gives it back.
    expected = expected.removeprefix(_NOT_CHECKED)
    said = done.stdout.removeprefix(_NOT_CHECKED)
    assert (done.returncode, said, done.stderr) == (0, expected, ""), (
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


# --- A lessons path among the task's paths ------------------------------------------------------
#
# In the 2026-12-15 retrospective 213 of 281 runs passed the legacy lessons buffer among `--paths`,
# and 98 of 115 "no" lines named it, though the docstring says the task's lessons never keep a
# session open. A lessons path, the legacy buffer `.ai/learnings.md` or the store `.ai/learnings/`
# and every path in it, is never an uncommitted task path; the lessons note still counts what it
# holds. A path that only looks like one, by name or under another folder, is a task path.

_STORE_FILE = f".ai/learnings/{_SLUG}.md"
_THREE_LESSONS = (
    "main has no upstream, not pushed (cached, not fetched); "
    f"3 lesson(s) for {_SLUG} in .ai/learnings.md and .ai/learnings/"
)


def _uncommitted_lessons(root: Path) -> None:
    """One more lesson in the committed legacy buffer, and one in a new, untracked store file."""
    with (root / ".ai" / "learnings.md").open(
        "a", encoding="utf-8", newline="\n"
    ) as handle:
        handle.write(f"### [2031-01-02] b\n- **Context**: {_SLUG}: a second finding\n")
    (root / ".ai" / "learnings").mkdir()
    (root / _STORE_FILE).write_text(
        f"# Learnings\n\n### [2031-01-03] c\n- **Context**: {_SLUG}: a third finding\n",
        encoding="utf-8",
        newline="\n",
    )


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize(
    "paths",
    [
        (".ai/learnings.md",),
        ("./.ai/learnings.md",),
        (_STORE_FILE,),
        (".ai/learnings",),
        (".ai/learnings/",),
        (".ai/learnings.md", _STORE_FILE),
    ],
)
def test_uncommitted_lessons_passed_as_task_paths_are_safe_to_close(
    tmp_path: Path, paths: tuple[str, ...]
) -> None:
    """The legacy buffer changed and a store file untracked: each spelling of a lessons path is
    left out, and the line is the one a task with no path to commit prints, with no note added."""
    root = _repo(tmp_path)
    _uncommitted_lessons(root)
    _assert_line(
        _run(root, "--paths", *paths, "--no-fetch"),
        f"Safe to close: yes - {_THREE_LESSONS}\n",
    )


@pytest.mark.usefixtures("isolated_git")
def test_a_lessons_path_beside_an_uncommitted_task_file_names_only_the_task_file(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    _uncommitted_lessons(root)
    (root / "task.py").write_text("x = 2\n", encoding="utf-8", newline="\n")
    _assert_line(
        _run(root, "--paths", "task.py", ".ai/learnings.md", _STORE_FILE, "--no-fetch"),
        f"Safe to close: no - 1 uncommitted task path(s): task.py; {_THREE_LESSONS}\n",
    )


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("folder", [".ai", ".ai/", "."])
def test_a_folder_path_that_holds_the_lessons_counts_only_its_other_files(
    tmp_path: Path, folder: str
) -> None:
    """A folder passed whole is measured without the lessons in it: yes while they are its only
    change, and no, naming only the other file, once another file in it is uncommitted."""
    root = _repo(tmp_path)
    _uncommitted_lessons(root)
    _assert_line(
        _run(root, "--paths", folder, "--no-fetch"),
        f"Safe to close: yes - {_THREE_LESSONS}\n",
    )
    _plant(root, ".ai/notes.md")
    _assert_line(
        _run(root, "--paths", folder, "--no-fetch"),
        f"Safe to close: no - 1 uncommitted task path(s): .ai/notes.md; {_THREE_LESSONS}\n",
    )


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize(
    "lookalike",
    [
        ".ai/learnings-old.md",
        ".ai/learnings.md.bak",
        ".ai/learnings.d/notes.md",
        ".ai/old/learnings.md",
        "learnings.md",
        "docs/learnings/notes.md",
        "docs/.ai/learnings.md",
        "docs/.ai/learnings/notes.md",
    ],
)
def test_a_path_that_only_looks_like_a_lessons_path_still_counts(
    tmp_path: Path, lookalike: str
) -> None:
    """Named like the buffer or the store but not at either place: an uncommitted task path,
    named beside uncommitted lessons that are not."""
    root = _repo(tmp_path)
    _uncommitted_lessons(root)
    _plant(root, lookalike)
    _assert_line(
        _run(root, "--paths", lookalike, ".ai/learnings.md", "--no-fetch"),
        f"Safe to close: no - 1 uncommitted task path(s): {lookalike}; {_THREE_LESSONS}\n",
    )


@pytest.mark.usefixtures("isolated_git")
def test_a_lessons_path_that_matches_nothing_is_no_refusal(tmp_path: Path) -> None:
    """A task path that matches nothing exits 2, so that a mistyped one never reads as clean. A
    store file not yet written is no task path, and the line is as it was without it."""
    root = _repo(tmp_path)
    _assert_line(
        _run(root, "--paths", "task.py", _STORE_FILE, "--no-fetch"), _UNCHANGED
    )


@pytest.mark.usefixtures("isolated_git")
def test_a_task_path_spelled_through_the_store_is_still_a_task_path(
    tmp_path: Path,
) -> None:
    """`.ai/learnings/../../task.py` names `task.py`: the path is read after its `..` parts are
    resolved, so the changed task file is named, and not left out for the store in its text."""
    root = _repo(tmp_path)
    _uncommitted_lessons(root)
    (root / "task.py").write_text("x = 2\n", encoding="utf-8", newline="\n")
    _assert_line(
        _run(root, "--paths", ".ai/learnings/../../task.py", "--no-fetch"),
        f"Safe to close: no - 1 uncommitted task path(s): task.py; {_THREE_LESSONS}\n",
    )


# --- the kit project: a listed service's close counts its team project's lessons -----------------


@pytest.mark.usefixtures("isolated_git")
def test_a_listed_services_close_counts_the_team_projects_lessons(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-52: the parent layout of #TC-43, the session in
    `<team>/orders`, a listed service with no `.ai/`, its task path committed. Control: before the
    lesson is written, the line is `yes` and counts 0 lessons for `demo-task`. With one entry in
    `<team>/.ai/learnings/demo-task.md`, it counts 1 and names the team folder. With
    `<team>/.ai/team-map.md` not UTF-8, which project the lessons belong in is unknown: the line
    answers `no` and names the map, and so does the line over a `--repo` group. The service gains
    no `.ai/`."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    _git(orders, "config", "user.name", "fixture")
    _git(orders, "config", "user.email", "fixture@example.invalid")
    _git(orders, "add", "--", "AGENTS.md")
    _git(orders, "commit", "-q", "-m", "base", "--", "AGENTS.md")

    def close() -> str:
        done = _run(orders, "--paths", "AGENTS.md", "--no-fetch", slug="demo-task")
        assert (done.returncode, done.stderr) == (0, ""), (done.returncode, done.stderr)
        return done.stdout

    control = close()
    store = team / ".ai" / "learnings"
    store.mkdir()
    (store / "demo-task.md").write_text(
        _entry("A team lesson", "demo-task: a finding", "pitfall"),
        encoding="utf-8",
        newline="\n",
    )
    counted = close()
    team_map = team / ".ai" / "team-map.md"
    data = team_map.read_bytes()
    assert data.count(b"| orders | team-orders |") == 1
    team_map.write_bytes(
        data.replace(b"| orders | team-orders |", b"| orders | team-\xff-orders |")
    )
    refused = close()
    grouped = _run(orders, "--repo", ".", "--paths", "AGENTS.md", slug="demo-task")

    assert control.startswith("Safe to close: yes - "), control
    assert "0 lesson(s) for demo-task" in control, control
    assert counted.startswith("Safe to close: yes - "), counted
    assert "1 lesson(s) for demo-task" in counted and str(team) in counted, counted
    assert refused.startswith("Safe to close: no - "), refused
    assert str(team_map) in refused, refused
    assert re.search(r"\d+ lesson", refused) is None, refused
    assert grouped.stdout.startswith("Safe to close: no - kit project unknown: "), (
        grouped
    )
    assert str(team_map) in grouped.stdout, grouped
    assert re.search(r"\d+ lesson", grouped.stdout) is None, grouped
    assert not (orders / ".ai").exists()


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_pipe_in_the_team_projects_store_is_a_no_in_a_listed_service(
    tmp_path: Path,
) -> None:
    """The team project's store is read by the same rule as the root's, and the line names it."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    _git(orders, "config", "user.name", "fixture")
    _git(orders, "config", "user.email", "fixture@example.invalid")
    _git(orders, "add", "--", "AGENTS.md")
    _git(orders, "commit", "-q", "-m", "base", "--", "AGENTS.md")
    (team / ".ai" / "learnings").mkdir()
    os.mkfifo(team / ".ai" / "learnings" / "demo-task.md")
    why = "cannot read .ai/learnings/demo-task.md (not a regular file) in the kit project "

    for form in (["--no-fetch"], ["--repo", "."]):
        done = _run(orders, *form, "--paths", "AGENTS.md", slug="demo-task")
        assert done.stdout.startswith(f"Safe to close: no - {why}{team}{_WAY_OUT}; "), (
            done
        )
        assert f"lesson count for demo-task unknown: {why}{team}" in done.stdout, done

    # A store of the service that cannot be read hides no pipe in the team project's.
    (orders / ".ai").write_text("not a folder\n", encoding="utf-8", newline="\n")
    done = _run(orders, "--no-fetch", "--paths", "AGENTS.md", slug="demo-task")
    assert done.stdout.startswith(f"Safe to close: no - {why}{team}{_WAY_OUT}; "), done


@pytest.mark.usefixtures("isolated_git")
def test_a_close_in_a_worktree_of_a_listed_service_looks_in_the_team_project(
    tmp_path: Path,
) -> None:
    """The specs layout, the session in a linked worktree inside `orders`: its lessons and its
    team usage files go to the specs repository, which stands neither above the worktree nor
    beside it. The line counts the lessons there, and an uncommitted team file there makes it
    `no`, as it does for a session in `orders`. Control: with that file committed it is `yes`."""
    ws = specs_team_layout(tmp_path)
    orders, specs = ws / "orders", ws / "specs"
    for repository in (orders, specs):
        _git(repository, "config", "user.name", "fixture")
        _git(repository, "config", "user.email", "fixture@example.invalid")
        _git(repository, "add", "-A")
        _git(repository, "commit", "-q", "-m", "base")
    worktree = linked_worktree(orders, orders / ".claude" / "worktrees" / "fix")
    store = specs / ".ai" / "learnings"
    store.mkdir()
    (store / f"{_SLUG}.md").write_text(
        _entry("A team lesson", f"{_SLUG}: a finding", "pitfall"),
        encoding="utf-8",
        newline="\n",
    )
    _plant(specs, _FIRST)

    named: list[str] = []
    for folder, label in ((worktree, "../../../../specs"), (orders, "../specs")):
        done = _run(folder, "--paths", "AGENTS.md", "--no-fetch")
        assert done.stdout.startswith(
            f"Safe to close: no - 1 uncommitted team usage file(s) in {label}: {_FIRST}; "
        ), done
        named.append(done.stdout)
    assert all(f"1 lesson(s) for {_SLUG} in " in line for line in named), named

    _commit_team_files(specs, _FIRST)
    done = _run(worktree, "--paths", "AGENTS.md", "--no-fetch")
    assert done.stdout.startswith("Safe to close: yes - "), done


# --- Several repositories: one `--repo <dir> --paths ...` group each ------------------------------
#
# A task that changed the team project and two services closes with one line naming each
# repository. No fetch runs for a group, and in a group's folder git runs only as `status` and
# `ls-files`, both with `--no-optional-locks`, and `rev-list`: a service's refs and index stay as
# they were.

_TEAM_SLUG = "demo-task"


def _seeded_clone(tmp_path: Path, name: str, files: dict[str, str], into: Path) -> Path:
    """A bare remote `remotes/<name>.git` holding one commit of `files`, made in `seeds/<name>`
    (the "elsewhere" a later push comes from), and its clone at `into`, made with `--no-local`."""
    seed = _team_repo(tmp_path / "seeds" / name)
    for relative, text in files.items():
        (seed / relative).parent.mkdir(parents=True, exist_ok=True)
        (seed / relative).write_text(text, encoding="utf-8", newline="\n")
    _git(seed, "add", "--", *files)
    _git(seed, "commit", "-q", "-m", "files", "--", *files)
    bare = tmp_path / "remotes" / f"{name}.git"
    _git(tmp_path, "init", "-q", "--bare", str(bare))
    _git(seed, "remote", "add", "origin", str(bare))
    _git(seed, "push", "-q", "-u", "origin", "main")
    _git(tmp_path, "clone", "-q", "--no-local", str(bare), str(into))
    _git(into, "config", "user.name", "fixture")
    _git(into, "config", "user.email", "fixture@example.invalid")
    return into


def _three_repositories(tmp_path: Path) -> Path:
    """The team project `team` with 1 uncommitted file, `a.md`; `team/orders` with 1 commit not
    pushed, to `x.py`; `team/billing` clean. Each a clone of its own bare remote. Returns `team`."""
    team = _seeded_clone(
        tmp_path,
        "team",
        {"a.md": "a\n", "notes/n.md": "n\n"},
        tmp_path / "team",
    )
    orders = _seeded_clone(tmp_path, "orders", {"x.py": "x = 1\n"}, team / "orders")
    _seeded_clone(tmp_path, "billing", {"y.py": "y = 1\n"}, team / "billing")
    (team / "a.md").write_text("a changed\n", encoding="utf-8", newline="\n")
    (orders / "x.py").write_text("x = 2\n", encoding="utf-8", newline="\n")
    _git(orders, "commit", "-q", "-m", "local", "--", "x.py")
    return team.resolve()


def _groups(team: Path, *extra: str) -> list[str]:
    return [
        "--repo",
        str(team),
        "--paths",
        "a.md",
        "--repo",
        str(team / "orders"),
        "--paths",
        "x.py",
        "--repo",
        str(team / "billing"),
        "--paths",
        "y.py",
        *extra,
    ]


def _lessons_of(team: Path) -> str:
    return (
        f"0 lesson(s) for {_TEAM_SLUG} in .ai/learnings.md and .ai/learnings/ "
        f"of the kit project {team}"
    )


def _team_close(team: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return _run(team, *flags, slug=_TEAM_SLUG)


@pytest.mark.usefixtures("isolated_git")
def test_tc56_the_line_names_each_repository_with_its_uncommitted_and_unpushed_state(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-56: three repositories cloned from local bare remotes. The
    line is one `Safe to close:` line naming each by its folder name; it says `no` for the team
    project's uncommitted `a.md` and notes `orders`' 1 unpushed commit and `billing` pushed."""
    team = _three_repositories(tmp_path)
    expected = (
        "Safe to close: no - team: 1 uncommitted task path(s): a.md; "
        "team: pushed (cached, not fetched); "
        "orders: 1 commit(s) not pushed (cached, not fetched); "
        "billing: pushed (cached, not fetched); "
        f"{_lessons_of(team)}\n"
    )
    _assert_line(_team_close(team, *_groups(team)), expected)


@pytest.mark.usefixtures("isolated_git")
def test_tc56_with_the_team_project_committed_the_line_is_yes(tmp_path: Path) -> None:
    """team-project-collaboration#TC-56, its twin: with `a.md` committed the line is `yes`, and an
    unpushed commit stays a note. A path that matches nothing in a group is a reason, as a
    mistyped path is without groups, and never reads as clean."""
    team = _three_repositories(tmp_path)
    _git(team, "commit", "-q", "-m", "a", "--", "a.md")
    notes = (
        "team: 1 commit(s) not pushed (cached, not fetched); "
        "orders: 1 commit(s) not pushed (cached, not fetched); "
        "billing: pushed (cached, not fetched); "
        f"{_lessons_of(team)}\n"
    )
    _assert_line(_team_close(team, *_groups(team)), f"Safe to close: yes - {notes}")

    mistyped = _groups(team)
    mistyped[mistyped.index("y.py")] = "no/such/y.py"
    done = _team_close(team, *mistyped)
    reason = "Safe to close: no - billing: task path matches nothing: no/such/y.py ("
    assert (done.returncode, done.stderr) == (0, ""), done
    assert done.stdout.startswith(reason) and done.stdout.endswith(f"); {notes}"), done


@pytest.mark.usefixtures("isolated_git")
def test_tc56_running_work_and_uncommitted_team_usage_say_no_beside_clean_groups(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-56, the reasons that belong to no one group: with every
    repository clean (the twin above: `yes`), declared running work makes the line `no`, and so
    does an uncommitted team usage file of the kit project. Together, the running work is first."""
    team = _three_repositories(tmp_path)
    _git(team, "commit", "-q", "-m", "a", "--", "a.md")
    billing = ["--repo", str(team / "billing"), "--paths", "y.py"]
    notes = f"billing: pushed (cached, not fetched); {_lessons_of(team)}\n"
    running = ["--running", "the final gate run"]
    still = "still running: the final gate run"
    usage = f"1 uncommitted team usage file(s) in .: {_FIRST}"

    _assert_line(_team_close(team, *billing), f"Safe to close: yes - {notes}")
    _assert_line(
        _team_close(team, *billing, *running), f"Safe to close: no - {still}; {notes}"
    )
    _plant(team, _FIRST)
    _assert_line(_team_close(team, *billing), f"Safe to close: no - {usage}; {notes}")
    _assert_line(
        _team_close(team, *billing, *running),
        f"Safe to close: no - {still}; {usage}; {notes}",
    )


@pytest.mark.usefixtures("isolated_git")
def test_tc171_with_groups_a_store_that_cannot_be_read_makes_the_count_unknown(
    tmp_path: Path,
) -> None:
    """TC-171 (a) in the group form: a folder at the task's file in the kit project's store. The
    note names it and gives no number."""
    team = _three_repositories(tmp_path)
    (team / ".ai" / "learnings" / f"{_TEAM_SLUG}.md").mkdir(parents=True)

    done = _team_close(team, *_groups(team))

    assert f"lesson count for {_TEAM_SLUG} unknown: " in done.stdout, done
    assert f".ai/learnings/{_TEAM_SLUG}.md" in done.stdout, done
    assert re.search(r"\d+ lesson", done.stdout) is None, done


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize(
    ("flags", "message"),
    [
        (["--paths", "a.md", "--repo", "."], "--paths before the first --repo"),
        (["--repo", "."], "--repo . has no --paths after it"),
        (
            ["--repo", ".", "--paths", "a.md", "--paths", "b.md"],
            "--repo . has a second --paths",
        ),
    ],
    ids=["paths-before-groups", "repo-without-paths", "two-paths-for-one-repo"],
)
def test_tc56_groups_given_wrongly_cannot_be_measured(
    tmp_path: Path, flags: list[str], message: str
) -> None:
    """team-project-collaboration#TC-56, its command form: a `--paths` that belongs to no one
    repository, or a `--repo` with none, is exit 2 with nothing printed."""
    root = _repo(tmp_path)
    done = _run(root, *flags)
    assert (done.returncode, done.stdout) == (2, ""), (done.returncode, done.stdout)
    assert message in done.stderr, done.stderr


@pytest.mark.usefixtures("isolated_git")
def test_tc56_an_ignored_task_path_in_a_group_gets_the_note_it_gets_alone(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-56, git-ignored paths: the team project ignores `.specs/`,
    and the task's spec file there is on disk. In a group it reads as clean with the same
    git-ignored note the close without groups prints (control: that close, run first), never as
    an uncommitted path; the folder `.specs` given whole is named too. `notes`, which holds only
    files git ignores by a rule that matches their names one by one, is no ignored folder, so it
    is measured and not named, as `check-ignore` does not name it either."""
    team = _three_repositories(tmp_path)
    _git(team, "commit", "-q", "-m", "a", "--", "a.md")
    (team / ".git" / "info" / "exclude").write_text(
        ".specs/\n*.log\n", encoding="utf-8"
    )
    (team / ".specs" / "s").mkdir(parents=True)
    (team / ".specs" / "s" / "a.md").write_text("a spec\n", encoding="utf-8")
    (team / "notes" / "run.log").write_text("log\n", encoding="utf-8")
    note = "1 task path(s) git-ignored (kept on disk, never committed): .specs/s/a.md"

    alone = _team_close(team, "--paths", ".specs/s/a.md", "--no-fetch")
    assert alone.returncode == 0, alone.stderr
    assert alone.stdout.startswith(f"Safe to close: yes - {note}; "), alone.stdout

    pushed = (
        f"team: 1 commit(s) not pushed (cached, not fetched); {_lessons_of(team)}\n"
    )
    _assert_line(
        _team_close(team, "--repo", str(team), "--paths", ".specs/s/a.md", "notes"),
        f"Safe to close: yes - team: {note}; {pushed}",
    )
    _assert_line(
        _team_close(team, "--repo", str(team), "--paths", ".specs", "a.md"),
        "Safe to close: yes - team: 1 task path(s) git-ignored "
        f"(kept on disk, never committed): .specs; {pushed}",
    )


@pytest.mark.usefixtures("isolated_git")
def test_tc56_a_task_path_with_a_space_is_read_as_named_in_a_group(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-56, a space in a path: git status quotes such a path unless
    it runs with `-z`. The ignored `my run.log` gets the git-ignored note, the changed `a b.md` is
    named as uncommitted, and `c d.md`, renamed to `e f.md`, is named by both of its paths, never
    as a path that matches nothing."""
    team = _three_repositories(tmp_path)
    for name in ("a b.md", "c d.md"):
        (team / name).write_text("text\n", encoding="utf-8")
    _git(team, "add", "--", "a.md", "a b.md", "c d.md")
    _git(team, "commit", "-q", "-m", "spaces", "--", "a.md", "a b.md", "c d.md")
    (team / ".git" / "info" / "exclude").write_text("*.log\n", encoding="utf-8")
    (team / "my run.log").write_text("log\n", encoding="utf-8")
    (team / "a b.md").write_text("changed\n", encoding="utf-8")
    _git(team, "mv", "--", "c d.md", "e f.md")
    _assert_line(
        _team_close(
            team,
            *(
                "--repo",
                str(team),
                "--paths",
                "my run.log",
                "a b.md",
                "c d.md",
                "e f.md",
            ),
        ),
        "Safe to close: no - team: 2 uncommitted task path(s): a b.md, c d.md -> e f.md; "
        "team: 1 task path(s) git-ignored (kept on disk, never committed): my run.log; "
        f"team: 1 commit(s) not pushed (cached, not fetched); {_lessons_of(team)}\n",
    )


@pytest.mark.usefixtures("isolated_git")
def test_tc56_two_groups_whose_folders_share_a_name_are_told_apart(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-56, one folder name twice: `team/orders` and
    `elsewhere/orders` are two repositories. Each is named by its path from the working folder,
    the team project, so their states cannot be confused; `billing`, whose name no other group
    shares, keeps its folder name."""
    team = _three_repositories(tmp_path)
    _git(team, "commit", "-q", "-m", "a", "--", "a.md")
    _seeded_clone(
        tmp_path,
        "orders-elsewhere",
        {"z.py": "z = 1\n"},
        tmp_path / "elsewhere" / "orders",
    )
    other = os.path.join("..", "elsewhere", "orders")
    flags = [
        *("--repo", str(team / "orders"), "--paths", "x.py"),
        *("--repo", str(tmp_path / "elsewhere" / "orders"), "--paths", "z.py"),
        *("--repo", str(team / "billing"), "--paths", "y.py"),
    ]
    _assert_line(
        _team_close(team, *flags),
        "Safe to close: yes - "
        "orders: 1 commit(s) not pushed (cached, not fetched); "
        f"{other}: pushed (cached, not fetched); "
        "billing: pushed (cached, not fetched); "
        f"{_lessons_of(team)}\n",
    )


@pytest.mark.usefixtures("isolated_git")
def test_tc57_no_fetch_runs_for_a_group(tmp_path: Path) -> None:
    """team-project-collaboration#TC-57: after the clone, a new commit reaches `orders`' bare
    remote from elsewhere (positive precondition: `git ls-remote` shows it). The close reads the
    cached refs: each group's note says so, and `orders`' remote-tracking refs are unchanged."""
    team = _three_repositories(tmp_path)
    seed = tmp_path / "seeds" / "orders"
    _commit_team_files(seed, "later.py")
    _git(seed, "push", "-q", "origin", "main")
    pushed = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=seed,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    remote = subprocess.run(
        ["git", "ls-remote", str(tmp_path / "remotes" / "orders.git")],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert pushed in remote, remote

    def refs() -> str:
        return subprocess.run(
            ["git", "-C", str(team / "orders"), "for-each-ref", "refs/remotes"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    before = refs()
    assert before and pushed not in before, before
    done = _team_close(team, *_groups(team))
    assert done.returncode == 0, done.stderr
    assert "orders: 1 commit(s) not pushed (cached, not fetched)" in done.stdout, (
        done.stdout
    )
    assert done.stdout.count("(cached, not fetched)") == 3, done.stdout
    assert refs() == before


@pytest.mark.usefixtures("isolated_git")
def test_tc58_the_status_in_a_service_takes_no_optional_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-project-collaboration#TC-58: `orders/x.py`'s time changes, so a plain `git status`
    rewrites the index (control, on a copy of the fixture). Run with no `GIT_OPTIONAL_LOCKS` in
    the environment, so the flag alone is proved; the line names `orders`' unpushed commit, so
    status ran there, and `orders/.git/index` keeps its bytes and its time."""
    monkeypatch.delenv(
        "GIT_OPTIONAL_LOCKS", raising=False
    )  # process state the case names
    team = _three_repositories(tmp_path)
    orders = team / "orders"
    os.utime(orders / "x.py", (1_600_000_000, 1_600_000_000))

    copy = tmp_path / "copy-of-orders"
    shutil.copytree(orders, copy, symlinks=True)
    copied = copy / ".git" / "index"
    control = (copied.read_bytes(), copied.stat().st_mtime_ns)
    _git(copy, "status", "--porcelain")
    assert (copied.read_bytes(), copied.stat().st_mtime_ns) != control

    index = orders / ".git" / "index"
    before = (index.read_bytes(), index.stat().st_mtime_ns)
    done = _team_close(team, *_groups(team))
    assert done.returncode == 0, done.stderr
    assert "orders: 1 commit(s) not pushed (cached, not fetched)" in done.stdout, (
        done.stdout
    )
    assert (index.read_bytes(), index.stat().st_mtime_ns) == before


@pytest.mark.usefixtures("isolated_git")
def test_tc59_a_repository_git_cannot_read_is_state_unknown_and_never_yes(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-59: `--repo` names a folder whose `.git` is an empty file.
    The line holds `state unknown:` and git's own first error line, and says `no`. Control: the
    same close without that group says `yes`."""
    team = _three_repositories(tmp_path)
    _git(team, "commit", "-q", "-m", "a", "--", "a.md")
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / ".git").write_bytes(b"")
    told = subprocess.run(
        ["git", "-C", str(broken), "status"],
        capture_output=True,
        text=True,
        check=False,
    )
    first = told.stderr.splitlines()[0].strip()
    assert told.returncode != 0 and first, told.stderr
    billing = ["--repo", str(team / "billing"), "--paths", "y.py"]
    notes = f"billing: pushed (cached, not fetched); {_lessons_of(team)}\n"

    _assert_line(_team_close(team, *billing), f"Safe to close: yes - {notes}")
    _assert_line(
        _team_close(team, *billing, "--repo", str(broken), "--paths", "z"),
        f"Safe to close: no - broken: state unknown: {first}; {notes}",
    )


@pytest.mark.usefixtures("isolated_git")
def test_tc59_a_folder_that_is_gone_is_state_unknown_beside_the_others_reasons(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-59, a repository that is no longer there: a group names a
    worktree that was already removed, with a code path. That is one repository's `state unknown`,
    and the line still names the uncommitted work of the other."""
    team = _three_repositories(tmp_path)
    gone = ["--repo", str(tmp_path / "gone"), "--paths", "y.py"]
    done = _team_close(team, "--repo", ".", "--paths", "a.md", *gone)

    assert (done.returncode, done.stderr) == (0, ""), done
    assert done.stdout.startswith(
        "Safe to close: no - team: 1 uncommitted task path(s): a.md; gone: state unknown: "
    ), done.stdout


def _in_process(
    module: ModuleType, capsys: pytest.CaptureFixture[str], *flags: str
) -> str:
    """The line of a run in this process, which a limit lowered in `module` reaches."""
    main: Callable[[list[str]], int] = module.main
    assert main(["--slug", _TEAM_SLUG, *flags]) == 0
    return _without_note_text(capsys.readouterr().out, flags)


@pytest.mark.skipif(sys.platform == "win32", reason="the slow git is a shell script")
@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize(
    ("command", "slow", "quick"),
    [
        ("status", "status", "none"),
        ("ls-files", "ls-files", "none"),
        ("ls-files", "ls-files", "--with-tree=HEAD"),
        ("ls-files", "-m", "none"),
    ],
    ids=["status", "both-listings", "index-listing", "marked-file"],
)
def test_tc59_a_status_past_its_limit_is_state_unknown_and_never_yes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    slow: str,
    quick: str,
) -> None:
    """team-project-collaboration#TC-59, a repository too slow to answer: the `git` found first on
    PATH sleeps past the limit on `status`, on the two `ls-files` before it, on the second of them
    alone, or on the one that compares a marked file, and is the real one for the rest. The line
    names the command that was slow. Control: with the real `git` first, the same group says `yes`."""
    team = _three_repositories(tmp_path)
    _git(team / "billing", "update-index", "--assume-unchanged", "y.py")
    billing = ["--repo", str(team / "billing"), "--paths", "y.py"]
    module = load_copy(_SCRIPT.relative_to(_REPO_ROOT).as_posix())
    monkeypatch.chdir(team)  # process state the script reads: the session's folder
    assert _in_process(module, capsys, *billing).startswith("Safe to close: yes - ")

    real = shutil.which("git")
    assert real is not None
    stand_in = tmp_path / "slow" / "git"
    stand_in.parent.mkdir()
    stand_in.write_text(
        f'#!/bin/sh\ncase " $* " in *" {quick} "*) ;; '
        f'*" {slow} "*) exec sleep 60 ;; esac\nexec "{real}" "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    stand_in.chmod(0o755)
    monkeypatch.setenv("PATH", f"{stand_in.parent}{os.pathsep}{os.environ['PATH']}")
    # Lowered to prove the guard bites: the shipped limit is 60 s, and no fixture git is slower.
    monkeypatch.setitem(module.git.__kwdefaults__, "timeout", 1)

    assert _in_process(module, capsys, *billing) == (
        f"Safe to close: no - billing: state unknown: git {command} passed its limit; "
        f"{_lessons_of(team)}\n"
    )


@pytest.mark.usefixtures("isolated_git")
def test_tc59_a_folder_inside_another_repository_is_not_read_as_that_repository(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-59, a folder that is no repository's top: `team/notes` holds
    the team project's committed `n.md`. Read from there, git would answer for the team project
    and the line would be `yes`; it is `state unknown` and `no` instead."""
    team = _three_repositories(tmp_path)
    done = _team_close(team, "--repo", str(team / "notes"), "--paths", "n.md")
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("Safe to close: no - notes: state unknown: "), (
        done.stdout
    )
    assert "notes: pushed" not in done.stdout, done.stdout


def _services_inside(tmp_path: Path, *, ignored: bool = True) -> Path:
    """`_three_repositories` with the services named in the team project's `.gitignore`, or not,
    and `a.md` committed: only what a case changes can make the line `no`."""
    team = _three_repositories(tmp_path)
    if ignored:
        (team / ".gitignore").write_text(
            "orders/\nbilling/\n", encoding="utf-8", newline="\n"
        )
        _git(team, "add", "--", ".gitignore")
    _git(team, "commit", "-q", "-a", "-m", "team")
    return team


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("form", ["alone", "group"])
@pytest.mark.parametrize("ignored", [True, False], ids=["ignored", "not-ignored"])
@pytest.mark.parametrize("change", ["edited", "deleted", "new"])
def test_tc199_a_task_path_in_a_repository_below_the_root_is_measured_there(
    tmp_path: Path, form: str, ignored: bool, change: str
) -> None:
    """team-project-collaboration#TC-199: the team project's git lists nothing a service holds,
    so its uncommitted file read as clean, and the line was `yes`. It is `no`, naming the service
    and its own push state; with the change committed there it is `yes`."""
    team = _services_inside(tmp_path, ignored=ignored)
    name = {"edited": "y.py", "deleted": "y.py", "new": "new.py"}[change]
    target = team / "billing" / name
    if change == "deleted":
        target.unlink()
    else:
        target.write_text("y = 2\n", encoding="utf-8", newline="\n")
    flags = ["--paths", f"billing/{name}"]
    label = "billing"
    if form == "group":
        flags, label = ["--repo", ".", *flags], "team/billing"
    else:
        flags.append("--no-fetch")

    done = _team_close(team, *flags)
    assert done.stdout.startswith(
        f"Safe to close: no - {label}: 1 uncommitted task path(s): {name}; "
    ), done
    assert f"{label}: pushed (cached, not fetched)" in done.stdout, done.stdout

    _git(team / "billing", "add", "-A")
    _git(team / "billing", "commit", "-q", "-m", "done")
    if change == "deleted":
        return
    done = _team_close(team, *flags)
    assert done.stdout.startswith("Safe to close: yes - "), done
    assert f"{label}: 1 commit(s) not pushed (cached, not fetched)" in done.stdout


@pytest.mark.usefixtures("isolated_git")
def test_tc199_a_services_folder_as_the_task_path_is_never_only_git_ignored(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-199, the folder itself, the form a workspace root invites:
    relative, absolute, and absolute through a link to the workspace. The note that nothing there
    is ever committed is gone, and a task path of the team project beside it keeps its reading."""
    team = _services_inside(tmp_path)
    (team / "orders" / "x.py").write_text("x = 3\n", encoding="utf-8", newline="\n")
    forms = ["orders", "./orders/", str(team / "orders")]
    link = tmp_path / "link"
    try:
        link.symlink_to(team, target_is_directory=True)
        forms.append(str(link / "orders"))
    except OSError:
        pass  # Windows without the right to make links: the other forms still run
    for path in forms:
        for flags in (
            ["--paths", path, "--no-fetch"],
            ["--repo", ".", "--paths", path],
        ):
            done = _team_close(team, *flags)
            assert done.stdout.startswith("Safe to close: no - "), (path, done)
            assert "orders: 1 uncommitted task path(s): x.py" in done.stdout, done
            assert "git-ignored" not in done.stdout, (path, done)

    done = _team_close(team, "--paths", "a.md", "billing/y.py", "--no-fetch")
    assert done.stdout == (
        "Safe to close: yes - billing: pushed (cached, not fetched); "
        "team: 1 commit(s) not pushed (cached, not fetched); "
        f"0 lesson(s) for {_TEAM_SLUG} in .ai/learnings.md and .ai/learnings/\n"
    ), done


@pytest.mark.usefixtures("isolated_git")
def test_tc199_a_worktree_and_a_submodule_are_repositories_of_their_own(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-199, a `.git` that is a file: a linked worktree in an ignored
    folder of one repository, and a submodule. One git cannot read is `state unknown`, not `yes`."""
    root = _seeded_clone(
        tmp_path, "root", {".gitignore": "trees/\n"}, tmp_path / "root"
    )
    _git(root, "worktree", "add", "-q", "-b", "side", str(root / "trees" / "side"))
    _git(
        root,
        "-c",
        "protocol.file.allow=always",
        "submodule",
        "add",
        "-q",
        str(tmp_path / "remotes" / "root.git"),
        "sub",
    )
    _git(root, "commit", "-q", "-m", "submodule")
    for folder in ("trees/side", "sub"):
        path = f"{folder}/README.md"
        clean = _run(root, "--paths", path, "--no-fetch")
        assert clean.stdout.startswith("Safe to close: yes - "), clean
        (root / path).write_text("changed\n", encoding="utf-8", newline="\n")
        done = _run(root, "--paths", path, "--no-fetch")
        assert done.stdout.startswith(
            f"Safe to close: no - {folder}: 1 uncommitted task path(s): README.md; "
        ), done

    broken = root / "trees" / "broken"
    broken.mkdir()
    (broken / ".git").write_text("gitdir: nowhere\n", encoding="utf-8", newline="\n")
    (broken / "z.py").write_text("z = 1\n", encoding="utf-8", newline="\n")
    done = _run(root, "--paths", "trees/broken/z.py", "--no-fetch")
    assert done.stdout.startswith(
        "Safe to close: no - trees/broken: state unknown: "
    ), done


@pytest.mark.usefixtures("isolated_git")
def test_tc199_every_path_of_every_service_counts_and_a_clean_service_is_yes(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-199: two paths in one service and one in another, each the
    only change in turn. A service that nothing ignores reads as untracked in the team project;
    measured on its own and clean, it does not make the line `no`."""
    team = _services_inside(tmp_path, ignored=False)
    (team / "billing" / "z.py").write_text("z = 1\n", encoding="utf-8", newline="\n")
    _git(team / "billing", "add", "z.py")
    _git(team / "billing", "commit", "-q", "-m", "z")
    named = ["billing/y.py", "billing/z.py", "orders/x.py"]
    ways = [named, ["billing", "orders"], ["."]]
    forms: list[list[str]] = [["--paths", *way, "--no-fetch"] for way in ways]
    forms += [["--repo", ".", "--paths", *way] for way in ways]
    for flags in forms:
        done = _team_close(team, *flags)
        assert done.stdout.startswith("Safe to close: yes - "), (flags, done)
    for path in named:
        folder, name = path.split("/")
        before = (team / path).read_bytes()
        (team / path).write_text("changed = 1\n", encoding="utf-8", newline="\n")
        for flags in forms:
            done = _team_close(team, *flags)
            assert done.stdout.startswith("Safe to close: no - "), (path, flags, done)
            assert f"{folder}: 1 uncommitted task path(s): {name}; " in done.stdout, (
                done
            )
        (team / path).write_bytes(before)


def _link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("this user may not make links")


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("name", ["my billing", "\u0437\u0430\u043c\u043e\u0432"])
def test_tc199_a_clean_service_nothing_ignores_is_yes_whatever_its_name(
    tmp_path: Path, name: str
) -> None:
    """team-project-collaboration#TC-199: git quotes a folder name with a space or a letter outside
    ASCII, so the entry that only says "untracked repository" was not recognised."""
    team = _services_inside(tmp_path)
    (team / "billing").rename(team / name)
    for path in (name, f"{name}/y.py", "."):
        for flags in (
            ["--paths", path, "--no-fetch"],
            ["--repo", ".", "--paths", path],
        ):
            done = _team_close(team, *flags)
            assert done.stdout.startswith("Safe to close: yes - "), (flags, done)


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize(
    ("path", "reached"),
    [
        ("all", "group/inner"),
        ("away", "../away"),
        ("billing/back/a.md", "."),
    ],
)
def test_tc199_a_link_that_reaches_a_repository_is_refused(
    tmp_path: Path, path: str, reached: str
) -> None:
    """team-project-collaboration#TC-199: git lists nothing behind a link, so each is refused by
    name, and the file itself is measured."""
    team = _services_inside(tmp_path)
    _seeded_clone(tmp_path, "inner", {"y.py": "y = 1\n"}, team / "group" / "inner")
    _seeded_clone(tmp_path, "away", {"y.py": "y = 1\n"}, tmp_path / "away")
    (team / ".git" / "info" / "exclude").write_text(
        "group/\nall\naway\n", encoding="utf-8", newline="\n"
    )
    _link(team / "all", team / "group")
    _link(team / "away", tmp_path / "away")
    _link(team / "billing" / "back", team)
    (team / "billing" / "z.py").write_text("z = 1\n", encoding="utf-8", newline="\n")
    _git(team / "billing", "add", "z.py")
    _git(team / "billing", "commit", "-q", "-m", "z")
    (team / "billing" / "y.py").unlink()
    (team / "group" / "inner" / "y.py").unlink()

    alone = _team_close(team, "--paths", "a.md", path, "--no-fetch")
    assert (alone.returncode, alone.stdout) == (2, ""), alone
    group = _team_close(team, "--repo", ".", "--paths", "a.md", path)
    assert group.stdout.startswith("Safe to close: no - team: could not measure: "), (
        group
    )
    for text in (alone.stderr, group.stdout):
        assert (
            f"{path} goes through a link and can reach another repository: "
            f"{Path(reached)} (name the files"  # in the system's own separators
        ) in text, text

    done = _team_close(team, "--paths", "billing/y.py", "--no-fetch")
    assert done.stdout.startswith(
        "Safe to close: no - billing: 1 uncommitted task path(s): y.py; "
    ), done


@pytest.mark.usefixtures("isolated_git")
def test_tc199_a_link_that_stays_in_its_repository_is_measured(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-199, the control of the refusals: a link to a file beside it,
    in the team project and in a service, and a file given beside them."""
    team = _services_inside(tmp_path)
    for folder, target in ((team, "a.md"), (team / "billing", "y.py")):
        _link(folder / "LINK.md", folder / target)
        _git(folder, "add", "LINK.md")
        _git(folder, "commit", "-q", "-m", "link")
    paths = ["notes/n.md", "LINK.md", "billing/LINK.md"]
    forms = (["--paths", *paths, "--no-fetch"], ["--repo", ".", "--paths", *paths])
    for flags in forms:
        done = _team_close(team, *flags)
        assert done.stdout.startswith("Safe to close: yes - "), (flags, done)
    (team / "notes" / "n.md").write_text("changed\n", encoding="utf-8", newline="\n")
    for flags in forms:
        done = _team_close(team, *flags)
        assert "1 uncommitted task path(s): notes/n.md; " in done.stdout, (flags, done)


@pytest.mark.usefixtures("isolated_git")
def test_tc199_with_no_git_on_the_path_neither_form_prints_a_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-project-collaboration#TC-199: a refused task path is a `no` with groups, and a missing
    git is not one: nothing could be measured, so both forms exit 2."""
    team = _services_inside(tmp_path)
    monkeypatch.setenv("PATH", str(tmp_path / "remotes"))
    for flags in (["--paths", "a.md"], ["--repo", ".", "--paths", "a.md"]):
        done = _team_close(team, *flags)
        assert (done.returncode, done.stdout) == (2, ""), (flags, done)
        assert "git is not installed" in done.stderr, (flags, done)


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
def test_tc199_a_folder_that_cannot_be_listed_is_counted_in_a_note(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-199: a repository in it would not be found, so the note says
    that the folder was not searched, in both forms, and no run ends in a traceback."""
    team = _services_inside(tmp_path)
    locked = team / "notes" / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        for flags in (
            ["--paths", "notes", "--no-fetch"],
            ["--repo", ".", "--paths", "notes"],
        ):
            done = _team_close(team, *flags)
            assert "notes: 1 folder(s) in it cannot be listed; " in done.stdout, done
    finally:
        locked.chmod(0o755)


@pytest.mark.usefixtures("isolated_git")
def test_tc199_a_search_that_stops_at_its_limit_says_so_in_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-199: a repository past the limit would not be found, so the
    note says how many folders were searched, in both forms. Control: at the shipped limit, no
    such note."""
    team = _services_inside(tmp_path)
    (team / "notes" / "deep").mkdir()
    module = load_copy(_SCRIPT.relative_to(_REPO_ROOT).as_posix())
    monkeypatch.chdir(team)  # process state the script reads: the session's folder
    forms = (["--paths", "notes", "--no-fetch"], ["--repo", ".", "--paths", "notes"])
    for flags in forms:
        assert "folders searched" not in _in_process(module, capsys, *flags), flags

    # Lowered to prove the guard bites: the shipped limit is 20,000 folders.
    monkeypatch.setattr(module, "SEARCHED_FOLDERS", 1)
    note = "notes: only its first 1 folders searched for repositories; "
    for flags in forms:
        assert note in _in_process(module, capsys, *flags), flags


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("mode", [0, 0o111, 0o444], ids=["none", "enter", "list"])
def test_tc199_a_task_folder_that_cannot_be_listed_is_never_a_yes(
    tmp_path: Path, mode: int
) -> None:
    """team-project-collaboration#TC-199, the task folder itself: git lists nothing of a folder it
    may not read and still exits 0, so a new file in it read as clean and the line was `yes`. It is
    a task path that cannot be measured: exit 2 alone, `no` in a group. Control: with the mode
    restored, both forms name the file."""
    team = _services_inside(tmp_path)
    (team / "out").mkdir()
    (team / "out" / "new.md").write_text("n\n", encoding="utf-8", newline="\n")
    alone = ["--paths", "a.md", "out", "--no-fetch"]
    group = ["--repo", ".", "--paths", "a.md", "out"]
    (team / "out").chmod(mode)
    try:
        refused, unknown = _team_close(team, *alone), _team_close(team, *group)
    finally:
        (team / "out").chmod(0o755)

    assert (refused.returncode, refused.stdout) == (2, ""), refused
    assert "could not measure: out is a folder that cannot be listed" in refused.stderr
    assert unknown.stdout.startswith(
        "Safe to close: no - team: could not measure: out is a folder that cannot be listed"
    ), unknown
    for flags in (alone, group):
        done = _team_close(team, *flags)
        assert "1 uncommitted task path(s): out/new.md; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
def test_tc199_the_root_still_answers_for_what_its_own_index_holds(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-199: a folder the root tracks got a `.git` of its own. A change
    committed there and not in the root is still uncommitted in the root, in both forms."""
    root = _seeded_clone(tmp_path, "root", {"vend/v.c": "1\n"}, tmp_path / "root")
    _team_repo(root / "vend")
    (root / "vend" / "v.c").write_text("2\n", encoding="utf-8", newline="\n")
    _git(root / "vend", "add", "v.c")
    _git(root / "vend", "commit", "-q", "-m", "v")
    for flags in (
        ["--paths", "vend/v.c", "--no-fetch"],
        ["--repo", ".", "--paths", "vend/v.c"],
    ):
        done = _run(root, *flags)
        assert done.stdout.startswith("Safe to close: no - "), (flags, done)
        assert "1 uncommitted task path(s): vend/v.c; " in done.stdout, (flags, done)


@pytest.mark.usefixtures("isolated_git")
def test_tc199_a_repository_deeper_in_a_folder_is_named_and_not_measured(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-199: with `.` the services directly inside are measured, and
    any other repository with uncommitted work is named in a note: a worktree and a clone inside a
    service, and what a link stands for, here one repository beside the team project and the team
    project itself. The nearest repository holds a path: named itself, the worktree inside a
    service is measured, and the service is not."""
    team = _services_inside(tmp_path)
    billing = team / "billing"
    (billing / ".gitignore").write_text(
        "trees/\nback\ninner/\n", encoding="utf-8", newline="\n"
    )
    _link(billing / "back", team)
    _git(billing, "add", ".gitignore")
    _git(billing, "commit", "-q", "-m", "ignore")
    _git(
        billing, "worktree", "add", "-q", "-b", "side", str(billing / "trees" / "side")
    )
    (billing / "trees" / "side" / "y.py").write_text(
        "y = 9\n", encoding="utf-8", newline="\n"
    )

    for clone in (billing / "inner", tmp_path / "away"):
        _team_repo(clone)
        (clone / "new.py").write_text("n = 1\n", encoding="utf-8", newline="\n")
    (team / ".git" / "info" / "exclude").write_text(
        "away\n", encoding="utf-8", newline="\n"
    )
    _link(team / "away", tmp_path / "away")

    done = _team_close(team, "--paths", ".", "--no-fetch")
    assert done.stdout.startswith("Safe to close: yes - "), done
    assert (
        "billing: 3 repository(ies) inside . not measured: back, inner, trees/side; "
        "1 repository(ies) inside . not measured: away; "
    ) in done.stdout.replace(
        "orders: 1 commit(s) not pushed (cached, not fetched); ", ""
    ), done

    done = _team_close(team, "--paths", "billing/trees/side/y.py", "--no-fetch")
    assert done.stdout.startswith(
        "Safe to close: no - billing/trees/side: 1 uncommitted task path(s): y.py; "
    ), done
    assert "billing: pushed" not in done.stdout and "billing: 1 " not in done.stdout, (
        done
    )


# --- How a task path is spelled, and what cannot be read on the way to it --------------------------
#
# Git compares a task path letter by letter. A disk that ignores letter case opens `src/A.py` as
# the `src/a.py` git holds, so the file was found, git listed nothing for that spelling, and the
# line was `yes` over a changed file. On a disk that tells the two apart, the wrong spelling names
# nothing and is refused; a case that only one kind of disk can show is skipped on the other.

_FORMS = pytest.mark.parametrize("form", ["alone", "group"])


def _ignores_case(folder: Path) -> bool:
    """Whether the disk under `folder` opens a name typed in another letter case."""
    probe = folder / "case-probe"
    probe.touch()
    try:
        return (folder / "CASE-PROBE").exists()
    finally:
        probe.unlink()


def _close_of(root: Path, form: str, *paths: str) -> subprocess.CompletedProcess[str]:
    """The close over `paths` with no `--repo`, or as the one group of its folder."""
    if form == "group":
        return _run(root, "--repo", ".", "--paths", *paths)
    return _run(root, "--paths", *paths, "--no-fetch")


def _assert_refused(
    done: subprocess.CompletedProcess[str], form: str, why: str
) -> None:
    """Exit 2 with nothing on stdout, or in a group the reason of a `no`: never a yes, and never
    Python's own error."""
    if form == "group":
        assert (done.returncode, done.stderr) == (0, ""), done
        assert done.stdout.startswith("Safe to close: no - "), done
        assert why in done.stdout, done
    else:
        assert (done.returncode, done.stdout) == (2, ""), done
        assert done.stderr.startswith("close_state: could not measure: "), done
        assert why in done.stderr, done


# A name whose letters have two cases outside ASCII.
_NOT_ASCII = "\u0437\u0432\u0456\u0442.md"


def _spelled_repo(tmp_path: Path) -> Path:
    """One commit, then one change of each kind: `src/a.py` and `_NOT_ASCII` edited, `old/gone.py`
    deleted beside a file that stays, and `new.md` never added."""
    root = _team_repo(tmp_path / "repo")
    for name in ("src/a.py", "src/b.py", "old/gone.py", "old/kept.py", _NOT_ASCII):
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text("1\n", encoding="utf-8", newline="\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "files")
    for name in ("src/a.py", _NOT_ASCII, "new.md"):
        (root / name).write_text("2\n", encoding="utf-8", newline="\n")
    (root / "old" / "gone.py").unlink()
    return root


def _track(root: Path, name: str, text: str) -> None:
    """Commit `text` under exactly `name`, whatever the disk calls the file: `git add` would take
    the disk's spelling."""
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        cwd=root,
        input=text.encode("utf-8"),
        capture_output=True,
        check=True,
    ).stdout.decode("ascii")
    _git(root, "update-index", "--add", "--cacheinfo", f"100644,{blob.strip()},{name}")
    _git(root, "commit", "-q", "-m", f"track {name}")


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    ("typed", "spelled"),
    [
        ("src/A.py", "src/a.py"),
        ("SRC/a.py", "src/a.py"),
        ("Src", "src/a.py"),
        ("Old", "old/gone.py"),
        ("New.md", "new.md"),
        (_NOT_ASCII.upper(), _NOT_ASCII),
    ],
    ids=["file", "folder-above", "folder", "deleted-inside", "untracked", "not-ascii"],
)
def test_a_task_path_in_another_letter_case_is_measured_as_git_spells_it(
    tmp_path: Path, form: str, typed: str, spelled: str
) -> None:
    """The line is `no` and names the file as git does. Control: with everything committed, the
    same words are `yes`, so the other spelling alone is no reason."""
    root = _spelled_repo(tmp_path)
    if not _ignores_case(root):
        _assert_refused(_close_of(root, form, typed), form, f"matches nothing: {typed}")
        return

    done = _close_of(root, form, typed)
    assert done.stdout.startswith("Safe to close: no - "), done
    assert f"1 uncommitted task path(s): {spelled}; " in done.stdout, done

    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "done")
    done = _close_of(root, form, typed)
    assert done.stdout.startswith("Safe to close: yes - "), done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_folder_that_is_not_on_disk_is_measured_in_each_spelling_git_holds(
    tmp_path: Path, form: str
) -> None:
    """A sparse checkout left `src` out, and git holds a deleted file of the same folder as
    `SRC/b.py`. Neither spelling is on disk to compare, so the disk's own rule for letter case
    decides whether the two are one folder. Control: with that file left out too, no line names it."""
    root = _repo(tmp_path)
    _git(root, "config", "core.sparseCheckout", "true")
    (root / ".git" / "info" / "sparse-checkout").write_text("/.ai/\n", encoding="utf-8")
    _track(root, "src/a.py", "1\n")
    _track(root, "SRC/b.py", "1\n")
    _git(root, "update-index", "--skip-worktree", "src/a.py")
    named = "1 uncommitted task path(s): SRC/b.py; "
    done = _close_of(root, form, "src")
    assert (named in done.stdout) == _ignores_case(root), done
    _git(root, "update-index", "--skip-worktree", "SRC/b.py")
    done = _close_of(root, form, "src")
    assert done.stdout.startswith("Safe to close: ") and named not in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("held", ["src/a.py", "old/gone.py"], ids=["edited", "deleted"])
def test_a_file_typed_with_a_slash_at_its_end_is_measured(
    tmp_path: Path, form: str, held: str
) -> None:
    """Git reads the slash as "a folder" and lists nothing, so the changed file was a `yes`.
    Control: with everything committed, the edited file's same words are `yes`."""
    root = _spelled_repo(tmp_path)
    done = _close_of(root, form, f"{held}/")
    assert done.stdout.startswith("Safe to close: no - "), done
    assert f"1 uncommitted task path(s): {held}; " in done.stdout, done

    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "done")
    if (root / held).exists():
        done = _close_of(root, form, f"{held}/")
        assert done.stdout.startswith("Safe to close: yes - "), done


_COLON_NAMES = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows takes no `:` in a file's name"
)


@_COLON_NAMES
@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("change", ["edited", "deleted", "untracked", "ignored"])
@pytest.mark.parametrize("typed", ["from-the-root", "absolute", "bare"])
@pytest.mark.parametrize("name", [":x.txt", ":(x).md"])
def test_a_file_in_the_root_whose_name_starts_with_a_colon_is_measured(
    tmp_path: Path, form: str, change: str, typed: str, name: str
) -> None:
    """Git reads a `:` at the start of a path as an instruction: `:x.txt` as `x.txt`, a clean file
    here, so a changed `:x.txt` was a `yes`, and `:(x).md` as a form it does not know, so a file
    that is there was refused. Control: with everything committed, the same words are `yes`."""
    root = _team_repo(tmp_path / "repo")
    (root / "x.txt").write_text("1\n", encoding="utf-8", newline="\n")
    if change in ("edited", "deleted"):
        (root / name).write_text("1\n", encoding="utf-8", newline="\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "files")
    if change == "deleted":
        (root / name).unlink()
    else:
        (root / name).write_text("2\n", encoding="utf-8", newline="\n")
    path = {"from-the-root": f"./{name}", "absolute": str(root / name), "bare": name}
    if change == "ignored":
        exclude = root / ".git" / "info" / "exclude"
        exclude.write_text(f"{name}\n", encoding="utf-8", newline="\n")
        words = [(path[typed], path[typed])]
        if typed == "from-the-root" and _ignores_case(root):
            words.append((f"./{name.upper()}", name))
        for word, shown in words:
            done = _close_of(root, form, word)
            assert done.stdout.startswith("Safe to close: yes - "), done
            if typed != "absolute":  # a group has no such note for an absolute path
                note = "1 task path(s) git-ignored (kept on disk, never committed)"
                assert f"{note}: {shown}; " in done.stdout, done
        return

    done = _close_of(root, form, path[typed])
    assert done.stdout.startswith("Safe to close: no - "), done
    assert f"1 uncommitted task path(s): {name}; " in done.stdout, done
    assert "matches nothing" not in done.stdout, done

    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "done")
    if change != "deleted":
        done = _close_of(root, form, path[typed])
        assert done.stdout.startswith("Safe to close: yes - "), done


@_COLON_NAMES
@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    ("path", "named"),
    [
        (":d", "1 uncommitted task path(s): :d/f.md; "),
        (":d/f.md", "1 uncommitted task path(s): :d/f.md; "),
        ("billing/:x.txt", "billing: 1 uncommitted task path(s): :x.txt; "),
    ],
    ids=["deleted-folder", "deleted-file-in-it", "below-the-root"],
)
def test_a_colon_name_is_measured_for_a_deleted_folder_and_below_the_root(
    tmp_path: Path, form: str, path: str, named: str
) -> None:
    """The case above for a folder that is gone, itself and the file it held, beside a clean one
    that the misread name fits, and for a file of a repository below the root, whose own path starts
    where that folder ends."""
    root = _team_repo(tmp_path / "repo")
    (root / ".git" / "info" / "exclude").write_text("billing/\n", encoding="utf-8")
    home = _team_repo(root / "billing") if path.startswith("billing/") else root
    for name in ("x.txt", ":x.txt", "d/f.md", ":d/f.md"):
        (home / name).parent.mkdir(exist_ok=True)
        (home / name).write_text("1\n", encoding="utf-8", newline="\n")
    _git(home, "add", "-A")
    _git(home, "commit", "-q", "-m", "files")
    (home / ":x.txt").write_text("2\n", encoding="utf-8", newline="\n")
    shutil.rmtree(home / ":d")
    done = _close_of(root, form, path)
    assert done.stdout.startswith("Safe to close: no - "), done
    assert named in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    "path",
    [
        ":!docs",
        ":^docs",
        ":(exclude)docs",
        ":!/docs",
        ":(glob)src/**",
        ":(icase)SRC/A.PY",
        ":(top)src/a.py",
        ":(literal)src/a.py",
        ":/src/a.py",
        ":src/a.py",
        ":",
        ":/",
        ":!x/../src/b.py",
    ],
)
def test_a_path_that_starts_with_a_colon_and_is_no_name_is_refused(
    tmp_path: Path, form: str, path: str
) -> None:
    """Git reads each as an instruction: `:!docs` is everything but `docs`, so `src/a.py`, which is
    changed here, was a `yes` once the script asked about a file of that name too. No form is
    measured, not beside a plain path and not with everything committed, and the message says what
    to write."""
    root = _spelled_repo(tmp_path)
    (root / "docs").mkdir()
    _track(root, "docs/d.md", "1\n")
    (root / "docs" / "d.md").write_text("1\n", encoding="utf-8", newline="\n")
    why = (
        f"could not measure: {path} starts with `:`, which git reads as an instruction"
    )
    for paths in ([path], ["docs", path], [path, "."]):
        done = _close_of(root, form, *paths)
        _assert_refused(done, form, why)
        assert "name each file or folder itself, such as src/a.py" in (
            done.stdout + done.stderr
        ), done
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "done")
    _assert_refused(_close_of(root, form, path), form, why)


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_colon_further_on_in_a_path_is_a_letter_like_any_other(
    tmp_path: Path, form: str
) -> None:
    """`./:!docs` does not start with `:`, so it is a name, which nothing has. Below the root the
    path starts where the repository's folder ends, so there it does start with one."""
    root = _spelled_repo(tmp_path)
    inner = _team_repo(root / "billing")
    _commit_team_files(inner, "y.py")
    (inner / "y.py").write_text("2\n", encoding="utf-8", newline="\n")
    done = _close_of(root, form, "./:!docs")
    _assert_refused(done, form, "task path matches nothing: ./:!docs")
    done = _close_of(root, form, "billing/:!docs")
    assert done.stdout.startswith("Safe to close: no - "), done
    assert "billing: could not measure: :!docs starts with `:`" in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    "path",
    ["src/*.py", "*.py", "*", "**", "src/?.py", "src/[ab].py", "s*/a.py", "./src/*.py"]
    + ["bil*/y.py", "Src/*.py"],
)
def test_a_pattern_names_no_file_and_is_never_a_yes(
    tmp_path: Path, form: str, path: str
) -> None:
    """A task path is a plain name, so a pattern is not expanded, whatever it would match: a changed
    file, a clean one or one of another repository. It matches nothing, as any name that nothing has,
    and the message says what to give."""
    root = _spelled_repo(tmp_path)
    inner = _team_repo(root / "billing")
    _commit_team_files(inner, "y.py")
    (root / ".git" / "info" / "exclude").write_text("billing/\n", encoding="utf-8")
    hint = (
        " (a pattern is not expanded: give the folder, or name each file, a deleted one too; "
        "without quotes the shell leaves deleted files out)"
    )
    for _ in ("changed", "committed"):
        done = _close_of(root, form, "src/b.py", path)
        _assert_refused(done, form, f"task path matches nothing: {path}{hint}")
        done = _close_of(root, form, f"billing/{path}")  # measured there, so a `no`
        assert done.stdout.startswith("Safe to close: no - "), done
        assert (
            f"billing: task path matches nothing: {path.removeprefix('./')}{hint}"
            in (done.stdout)
        ), done
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "--allow-empty", "-m", "done")


_SIGNS = ["a[1].md", "[ab].md"] + (
    [] if sys.platform == "win32" else ["s*r.md", "q?.md", "back\\slash.md", "**"]
)


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("change", ["edited", "deleted", "untracked"])
@pytest.mark.parametrize("name", _SIGNS)
@pytest.mark.parametrize("folder", ["", "in/", "billing/"])
def test_a_file_whose_name_holds_a_sign_of_a_pattern_is_measured_as_that_file(
    tmp_path: Path, form: str, change: str, name: str, folder: str
) -> None:
    """Each name is a pattern to git, which fits the file beside it: a change of that file alone is
    none of the task's, and the deleted file itself was refused below a repository. Control: with
    the file committed, the same words are `yes` while the file beside it is still changed."""
    root = _spelled_repo(tmp_path)
    home = _team_repo(root / "billing") if folder == "billing/" else root
    (root / ".git" / "info" / "exclude").write_text("billing/\n", encoding="utf-8")
    here = home / ("in" if folder == "in/" else "")
    here.mkdir(exist_ok=True)
    fits = ["a1.md", "a.md", "star.md", "qa.md", "backslash.md"]
    for each in fits if change == "untracked" else [*fits, name]:
        (here / each).write_text("1\n", encoding="utf-8", newline="\n")
    _git(home, "add", "-A")
    _git(home, "commit", "-q", "-m", "files")
    for each in fits:
        (here / each).write_text("2\n", encoding="utf-8", newline="\n")
    if change == "deleted":
        (here / name).unlink()
    else:
        (here / name).write_text("2\n", encoding="utf-8", newline="\n")
    listed = f"{'in/' if folder == 'in/' else ''}{name}"
    done = _close_of(root, form, f"{folder}{name}")
    assert done.stdout.startswith("Safe to close: no - "), done
    assert f"1 uncommitted task path(s): {listed}; " in done.stdout, done

    if change != "deleted":
        _git(home, "--literal-pathspecs", "add", "--", listed)
        _git(home, "commit", "-q", "-m", "done")
        done = _close_of(root, form, f"{folder}{name}")
        assert done.stdout.startswith("Safe to close: yes - "), done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("kind", ["LITERAL", "GLOB", "NOGLOB", "ICASE"])
def test_an_exported_setting_never_changes_how_git_reads_a_task_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str, kind: str
) -> None:
    """With GIT_LITERAL_PATHSPECS exported git takes the form that says "exactly this name" for a
    part of the name, so the changed file would be a `yes`. The changed lessons in the folder
    given stay no task path either."""
    root = _repo(tmp_path)
    _uncommitted_lessons(root)
    monkeypatch.setenv(f"GIT_{kind}_PATHSPECS", "1")
    done = _close_of(root, form, ".")
    assert done.stdout.startswith("Safe to close: yes - "), done
    (root / "task.py").write_text("x = 2\n", encoding="utf-8", newline="\n")
    for path in ("task.py", "."):
        done = _close_of(root, form, path)
        assert "1 uncommitted task path(s): task.py; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_an_exported_setting_that_ignores_letter_case_adds_no_other_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    """With GIT_ICASE_PATHSPECS exported git lists the changed `TASK.PY` for `task.py`, which git
    holds letter for letter and which is clean. Control: the whole folder names that file."""
    root = _repo(tmp_path)
    _track(root, "TASK.PY", "y = 2\n")
    monkeypatch.setenv("GIT_ICASE_PATHSPECS", "1")
    done = _close_of(root, form, "task.py")
    assert done.stdout.startswith("Safe to close: yes - "), done
    done = _close_of(root, form, ".")
    assert "1 uncommitted task path(s): TASK.PY; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_an_empty_task_path_is_refused(tmp_path: Path, form: str) -> None:
    """An unset shell variable in quotes, which names no file: not the whole repository, which is
    what the folder it stands in would be."""
    root = _spelled_repo(tmp_path)
    _assert_refused(_close_of(root, form, "src/b.py", ""), form, "a task path is empty")


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    "path", ["link/../new.md", "gone/../src/b.py", "gone/../src/a.py"]
)
def test_a_path_that_the_disk_and_git_read_differently_is_refused(
    tmp_path: Path, form: str, path: str
) -> None:
    """The disk goes up from where the link leads, to `old/new.md`, a new file, and git from where
    it stands, to a name that nothing has. From a folder that is not there the disk goes nowhere.
    Windows takes `..` away in the text, as git does, so there each path has one reading: a name that
    nothing has, the clean `src/b.py` and the changed `src/a.py`. Control: `..` from a plain folder is
    measured."""
    root = _spelled_repo(tmp_path)
    (root / "old" / "in").mkdir()
    (root / "new.md").unlink()
    (root / "old" / "new.md").write_text("2\n", encoding="utf-8", newline="\n")
    _link(root / "link", root / "old" / "in")
    done = _close_of(root, form, path)
    if sys.platform != "win32":
        why = f"{path} goes up with `..` from a link or from a folder that is not there"
        _assert_refused(done, form, why)
    elif path.startswith("link/"):
        _assert_refused(done, form, f"task path matches nothing: {path}")
    elif path.endswith("b.py"):
        assert done.stdout.startswith("Safe to close: yes - "), done
    else:
        assert "1 uncommitted task path(s): src/a.py; " in done.stdout, done
    done = _close_of(root, form, "src/../old/new.md")
    assert "1 uncommitted task path(s): old/new.md; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_an_absolute_path_that_is_a_link_to_the_root_is_the_root(
    tmp_path: Path, form: str
) -> None:
    """The link itself is another entry of the disk than the folder it names, so the path was refused,
    with a reason about a `..` that it does not hold. Control: with all committed, `yes`."""
    root = _spelled_repo(tmp_path)
    _link(tmp_path / "link", root)
    link = str(tmp_path / "link")
    done, plain = _close_of(root, form, link), _close_of(root, form, ".")
    assert "4 uncommitted task path(s): " in done.stdout, done
    assert done.stdout == plain.stdout, (done, plain)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "all")
    done = _close_of(root, form, link)
    assert done.stdout.startswith("Safe to close: yes - "), done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("composed", ["true", "false"])
def test_a_task_path_with_its_accent_written_another_way_is_measured(
    tmp_path: Path, form: str, composed: str
) -> None:
    """A macOS disk opens a name whichever way its accent is written, and git compares the bytes
    when `core.precomposeunicode` is off: the changed file was a `yes`. The git-ignored file beside
    it is still named in the note, with either setting."""
    root = _spelled_repo(tmp_path)
    _git(root, "config", "core.precomposeunicode", composed)
    (root / ".git" / "info" / "exclude").write_text("*.log\n", encoding="utf-8")
    for name in ("\u0439.md", "\u0439.log"):
        (root / unicodedata.normalize("NFD", name)).write_text("n\n", encoding="utf-8")
    if not (root / "\u0439.md").exists():
        pytest.skip("this disk tells the two ways apart, so the path names nothing")
    done = _close_of(root, form, "\u0439.md", "\u0439.log")
    line = unicodedata.normalize("NFC", done.stdout)
    assert line.startswith("Safe to close: no - "), done
    assert "1 uncommitted task path(s): \u0439.md; " in line, done
    assert "1 task path(s) git-ignored" in line and ": \u0439.log; " in line, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_file_renamed_only_in_letter_case_is_measured_under_both_names(
    tmp_path: Path, form: str
) -> None:
    """The folder lists `src/B.py` and the index still holds `src/b.py`: where the disk ignores
    letter case git calls that one file, and lists its change under the index's name alone."""
    root = _spelled_repo(tmp_path)
    (root / "src" / "b.py").rename(root / "src" / "B.py")
    (root / "src" / "B.py").write_text("2\n", encoding="utf-8", newline="\n")
    listed = "src/b.py" if _ignores_case(root) else "src/B.py"
    done = _close_of(root, form, "src/B.py")
    assert done.stdout.startswith("Safe to close: no - "), done
    assert f"1 uncommitted task path(s): {listed}; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    ("old", "ignorecase"),
    [(_NOT_ASCII, "true"), (_NOT_ASCII, "false"), ("src/b.py", "false")],
    ids=["not-ascii", "not-ascii-strict", "ascii-strict"],
)
def test_the_old_name_of_a_file_renamed_in_letter_case_is_no_yes(
    tmp_path: Path, form: str, old: str, ignorecase: str
) -> None:
    """The index holds the old name as typed, and where the disk ignores letter case it still opens the
    file, so git lists the new name alone, as a new file, and nothing for the old one: a `yes`.
    Control: with the new name committed, the old one is `yes`, or matches nothing."""
    root = _spelled_repo(tmp_path)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "all")
    ignores = _ignores_case(root)
    if ignores:  # elsewhere git reads the setting as the disk's, which it is not
        _git(root, "config", "core.ignorecase", ignorecase)
    new = Path(old).with_name(Path(old).name.capitalize()).as_posix()
    (root / old).rename(root / new)
    done = _close_of(root, form, old)
    assert done.stdout.startswith("Safe to close: no - "), done
    assert f"1 uncommitted task path(s): {new if ignores else old}; " in done.stdout, (
        done
    )
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "renamed")
    done = _close_of(root, form, old)
    if ignores:
        assert done.stdout.startswith("Safe to close: yes - "), done
    else:
        _assert_refused(done, form, f"task path matches nothing: {old}")


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_task_path_the_index_holds_as_typed_is_not_read_as_its_twin(
    tmp_path: Path, form: str
) -> None:
    """Two tracked names that differ only in letter case share one file on a disk that ignores it,
    so git always lists one of them as changed. The one it calls clean, typed as git holds it, is
    `yes`; the other is `no`. That holds too where the folder lists the file by the other name."""
    root = _spelled_repo(tmp_path)
    _track(root, "src/B.py", "another text\n")
    for on_disk in ("b.py", "B.py") if _ignores_case(root) else ("b.py",):
        (root / "src" / "b.py").rename(root / "src" / on_disk)
        done = _close_of(root, form, "src/b.py")
        assert done.stdout.startswith("Safe to close: yes - "), (on_disk, done)
        done = _close_of(root, form, "src/B.py")
        assert "1 uncommitted task path(s): src/B.py; " in done.stdout, (on_disk, done)


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("folder", ["", "billing/"], ids=["root", "service"])
def test_the_removal_of_one_of_two_twin_names_is_never_a_yes(
    tmp_path: Path, form: str, folder: str
) -> None:
    """The last commit holds `y.py` and `Y.py`, and `Y.py` is removed in the index alone, as a clean
    up of two such names starts: neither the index nor the folder spells it so any more, and git
    still lists it. On a disk that ignores letter case the name opens `y.py`, which is clean, and on
    one that does not it opens nothing."""
    team = _services_inside(tmp_path)
    repository = team / folder
    if not folder:
        (team / "y.py").write_text("y = 1\n", encoding="utf-8", newline="\n")
        _git(team, "add", "--", "y.py")
    _track(repository, "Y.py", "another text\n")
    _git(repository, "rm", "-q", "--cached", "--", "Y.py")
    done = _close_of(team, form, f"{folder}Y.py")
    assert done.stdout.startswith("Safe to close: no - "), done
    assert "1 uncommitted task path(s): Y.py; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    ("removal", "typed"),
    [
        (["rm", "src/b.py"], "src/b.py"),
        (["rm", "src/b.py"], "./src/b.py"),
        (["rm", "-r", "-f", "src"], "src"),
        (["rm", "-r", "-f", "src"], "src/"),
        (["mv", "src/b.py", "src/c.py"], "src/b.py"),
    ],
    ids=["file", "dot", "folder", "folder-slash", "renamed"],
)
def test_a_deleted_file_is_a_no_until_its_removal_is_committed(
    tmp_path: Path, form: str, removal: list[str], typed: str
) -> None:
    """Without `--repo` a removal that was staged matched nothing, so a person who then left the name
    out got a `yes` over it. A name that the last commit alone holds is measured in both forms, also
    beside a clean path. Control: with the removal committed the name matches nothing, and the message
    says what to do: a folder above it is measured."""
    root = _spelled_repo(tmp_path)
    _git(root, *removal)
    for beside in ([], ["old/kept.py"]):
        done = _close_of(root, form, *beside, typed)
        assert (done.returncode, done.stderr) == (0, ""), done
        assert done.stdout.startswith("Safe to close: no - "), done
        assert "uncommitted task path(s): src/" in done.stdout, done
        assert "matches nothing" not in done.stdout, done
    _git(root, "commit", "-q", "-m", "removed")
    done = _close_of(root, form, typed)
    hint = (
        "check the name, or give a folder above it: for a deleted file that works also where "
        "its own name is refused, in a repository below the folder, written with ./ or as an "
        "absolute path, or without --base where the size needs one"
    )
    _assert_refused(done, form, f"task path matches nothing: {typed} ({hint})")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "the rest")
    done = _close_of(root, form, ".")
    assert done.stdout.startswith("Safe to close: yes - "), done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    ("work", "typed", "named"),
    [
        ("removed", "sub/x.py", "sub/x.py"),
        ("removed", "sub", "sub/x.py"),
        ("removed below", "sub/deep", "sub/deep/p.py"),
        ("changed", "sub/x.py", "sub/x.py"),
        ("added", "sub/n.py", "sub/n.py"),
    ],
)
def test_staged_work_outside_a_sparse_checkout_is_a_no(
    tmp_path: Path, form: str, work: str, typed: str, named: str
) -> None:
    """A sparse index holds a folder outside the checkout as one entry, and git status, asked for a
    file or a folder in it, listed nothing of what was staged there: a `yes`. The run leaves the index
    as it was, with no lock. Control: with the work committed the name is clean, or matches nothing."""
    root = _team_repo(tmp_path / "repo")
    (root / "e").mkdir()
    (root / "sub" / "deep").mkdir(parents=True)
    for name in ("e/a.py", "sub/x.py", "sub/y.py", "sub/deep/p.py", "sub/deep/q.py"):
        (root / name).write_text(f"{name}\n", encoding="utf-8", newline="\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "files")
    if work.startswith("removed"):
        _git(root, "rm", "-q", named)
    else:
        (root / named).write_text("2\n", encoding="utf-8", newline="\n")
        _git(root, "add", named)
    if not _folds(root, "e", "sub/"):
        pytest.skip("this git has no sparse index")
    index = root / ".git" / "index"
    before = index.read_bytes()
    done = _close_of(root, form, typed)
    assert done.stdout.startswith("Safe to close: no - "), done
    assert f"1 uncommitted task path(s): {named}; " in done.stdout, done
    assert (index.read_bytes(), _locks(root)) == (before, [])

    _git(root, "commit", "-q", "-m", "done")
    done = _close_of(root, form, typed)
    assert "uncommitted" not in done.stdout, done
    if form == "alone":
        gone = typed == named and work.startswith("removed")
        assert done.returncode == (2 if gone else 0), done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("cone", ["--cone", "--no-cone"])
def test_what_a_sparse_checkout_leaves_out_is_no_change(
    tmp_path: Path, form: str, cone: str
) -> None:
    """A committed file that the checkout leaves out is not on disk, and with `--repo` it matched
    nothing: a `no` over clean work. Git marks it as it marks a file that a person told it to skip.
    Control: one that a person marked and deleted, inside the checkout, is a `no`."""
    root = _spelled_repo(tmp_path)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "all")
    _git(root, "sparse-checkout", "set", cone, "old")
    assert not (root / "src").exists()
    for typed in ("src/a.py", "src", "."):
        done = _close_of(root, form, typed)
        assert done.stdout.startswith("Safe to close: yes - "), (typed, done)
    _git(root, "update-index", "--skip-worktree", "old/kept.py")
    (root / "old" / "kept.py").unlink()
    if not _knows_sparse_rules(root):
        pytest.skip("this git cannot say what a sparse checkout leaves out")
    done = _close_of(root, form, "old")
    named = "1 uncommitted task path(s): old/kept.py (git is told to skip it); "
    assert named in done.stdout, done


def _knows_sparse_rules(root: Path) -> bool:
    """Whether this git has `sparse-checkout check-rules`, which came with 2.41."""
    command = ["git", "sparse-checkout", "check-rules"]
    done = subprocess.run(
        command, cwd=root, capture_output=True, input=b"", check=False
    )
    return done.returncode == 0


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("mark", ["--skip-worktree", "--assume-unchanged"])
@pytest.mark.parametrize("typed", ["src/b.py", "src", "."])
def test_a_file_that_git_was_told_not_to_look_at_is_compared(
    tmp_path: Path, form: str, mark: str, typed: str
) -> None:
    """Git status lists nothing for a marked file, so one that was edited or deleted was a `yes`. The
    comparison starts no hook and leaves the repository as it was. Control: a marked file that is as
    the index has it is a `yes`, also when only its time differs."""
    root = _spelled_repo(tmp_path)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "all")
    hook, ran = tmp_path / "hooks" / "post-index-change", tmp_path / "ran"
    hook.parent.mkdir()
    hook.write_text(f"#!/bin/sh\n: > '{ran}'\n", encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    _git(root, "update-index", mark, "src/b.py")
    _git(root, "config", "core.splitIndex", "true")
    _git(root, "config", "core.hooksPath", str(hook.parent))
    held = root / "src" / "b.py"
    os.utime(held, (1_600_000_000, 1_600_000_000))
    before = _files(root / ".git")

    done = _close_of(root, form, typed)
    assert done.stdout.startswith("Safe to close: yes - "), done
    held.write_text("2\n", encoding="utf-8", newline="\n")
    edited = _close_of(root, form, typed)
    held.unlink()
    deleted = _close_of(root, form, typed)
    for done in (edited, deleted):
        assert done.stdout.startswith("Safe to close: no - "), done
        named = "1 uncommitted task path(s): src/b.py (git is told to skip it); "
        assert named in done.stdout, done
        assert "matches nothing" not in done.stdout, done
    assert (_files(root / ".git"), ran.exists()) == (before, False)


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("mark", ["--skip-worktree", "--assume-unchanged"])
def test_a_marked_file_is_compared_where_git_marks_every_file_it_writes(
    tmp_path: Path, form: str, mark: str
) -> None:
    """`core.ignoreStat` marked the entries of the comparison's own index too, so an edited file was
    a `yes`. Control: a marked file that is as the index has it is a `yes`."""
    root = _spelled_repo(tmp_path)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "all")
    _git(root, "update-index", mark, "src/b.py")
    _git(root, "config", "core.ignoreStat", "true")
    done = _close_of(root, form, "src/b.py")
    assert done.stdout.startswith("Safe to close: yes - "), done
    (root / "src" / "b.py").write_text("2\n", encoding="utf-8", newline="\n")
    for typed in ("src/b.py", "src", "."):
        done = _close_of(root, form, typed)
        assert done.stdout.startswith("Safe to close: no - "), (typed, done)
        named = "1 uncommitted task path(s): src/b.py (git is told to skip it); "
        assert named in done.stdout, (typed, done)


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_the_line_says_what_to_do_about_a_file_that_git_is_told_to_skip(
    tmp_path: Path, form: str
) -> None:
    """A person keeps local settings in a tracked file and marks it. Given the folder above it, the
    line called it uncommitted and said no more, and to commit it would publish those settings. The
    way out that the line names, the task's own file, is a `yes`. Control: a changed file with no mark
    gets no such advice, and two marked files get it once."""
    root = _spelled_repo(tmp_path)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "all")
    _git(root, "update-index", "--skip-worktree", "src/b.py", "old/kept.py")
    advice = (
        "(git is told to skip it); never commit or unmark a file that git is told to skip just to "
        "make this line yes: if its change is to stay on this machine, name the task's own files in "
        "place of the folder; "
    )
    (root / "src" / "b.py").write_text("mine\n", encoding="utf-8", newline="\n")
    done = _close_of(root, form, "src")
    assert done.stdout.startswith("Safe to close: no - "), done
    assert advice in done.stdout, done
    done = _close_of(root, form, "src/a.py")
    assert done.stdout.startswith("Safe to close: yes - "), done

    (root / "old" / "kept.py").write_text("mine\n", encoding="utf-8", newline="\n")
    done = _close_of(root, form, ".")
    assert "2 uncommitted task path(s): " in done.stdout, done
    assert done.stdout.count("never commit or unmark") == 1, done
    (root / "src" / "a.py").write_text("3\n", encoding="utf-8", newline="\n")
    done = _close_of(root, form, "src/a.py")
    assert "1 uncommitted task path(s): src/a.py; " in done.stdout, done
    assert "never commit or unmark" not in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    "rules", ["missing", pytest.param("unreadable", marks=_NOT_ROOT)]
)
def test_a_marked_and_deleted_file_is_a_no_when_the_sparse_rules_cannot_be_read(
    tmp_path: Path, form: str, rules: str
) -> None:
    """Git fails when it cannot read what a sparse checkout leaves out, and that failure was read as
    "left out": a `yes`. Control: with the marked file in its place, `yes`."""
    root = _spelled_repo(tmp_path)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "all")
    _git(root, "sparse-checkout", "set", "--no-cone", "/*")
    if not _knows_sparse_rules(root):
        pytest.skip("this git cannot say what a sparse checkout leaves out")
    _git(root, "update-index", "--skip-worktree", "src/b.py")
    patterns = root / ".git" / "info" / "sparse-checkout"
    if rules == "missing":
        patterns.unlink()
    else:
        patterns.chmod(0)
    done = _close_of(root, form, "src/b.py")
    assert done.stdout.startswith("Safe to close: yes - "), done
    (root / "src" / "b.py").unlink()
    for typed in ("src/b.py", "src", "."):
        done = _close_of(root, form, typed)
        assert done.stdout.startswith("Safe to close: no - "), (typed, done)
        named = "1 uncommitted task path(s): src/b.py (git is told to skip it); "
        assert named in done.stdout, (typed, done)


def _files(folder: Path) -> dict[str, bytes]:
    """Every file below a folder, with its bytes."""
    found = (path for path in folder.rglob("*") if path.is_file())
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in found}


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("setting", ["diff.ignoreSubmodules", "submodule.sub.ignore"])
def test_a_deleted_submodule_is_a_no_whatever_hides_it(
    tmp_path: Path, form: str, setting: str
) -> None:
    """Git status lists nothing for a submodule that it is told to ignore, so one whose folder is gone
    was a `yes`. Control: with its folder there, `yes`."""
    root = _spelled_repo(tmp_path)
    other = _team_repo(tmp_path / "other")
    allowed = ("-c", "protocol.file.allow=always")
    _git(root, *allowed, "submodule", "--quiet", "add", str(other), "sub")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "all")
    _git(root, "config", setting, "all")
    for typed in ("sub", "."):
        done = _close_of(root, form, typed)
        assert done.stdout.startswith("Safe to close: yes - "), (typed, done)
    shutil.rmtree(root / "sub")
    for typed in ("sub", "."):
        done = _close_of(root, form, typed)
        assert done.stdout.startswith("Safe to close: no - "), (typed, done)
        named = "1 uncommitted task path(s): sub (git is told to skip it); "
        assert named in done.stdout, (typed, done)


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_link_that_names_nothing_is_a_task_path_of_its_own(
    tmp_path: Path, form: str
) -> None:
    """Without `--repo` such a link matched nothing: exit 2, for one that git ignores and for a new one
    alike. The first is named in the note, the second is uncommitted, and once committed it is clean."""
    root = _spelled_repo(tmp_path)
    (root / ".git" / "info" / "exclude").write_text("kept\n", encoding="utf-8")
    for name in ("kept", "new"):
        _link(root / name, root / "nowhere")
    done = _close_of(root, form, "kept")
    assert done.stdout.startswith("Safe to close: yes - "), done
    assert (
        "1 task path(s) git-ignored (kept on disk, never committed): kept; "
        in done.stdout
    ), done
    done = _close_of(root, form, "new")
    assert "1 uncommitted task path(s): new; " in done.stdout, done
    _git(root, "add", "new")
    _git(root, "commit", "-q", "-m", "link")
    done = _close_of(root, form, "new")
    assert done.stdout.startswith("Safe to close: yes - "), done


def _folds(root: Path, kept: str, folded: str) -> bool:
    """Make the checkout sparse, with `kept` alone in it: whether the index holds `folded` as one."""
    for args in (
        ["sparse-checkout", "set", "--cone", "--sparse-index", kept],
        ["ls-files", "--sparse"],
    ):
        done = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=False
        )
    return folded in done.stdout.splitlines()


@pytest.mark.skipif(sys.platform == "win32", reason="the silent git is a shell script")
@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("typed", ["src/b.py", "src", "."])
def test_a_removal_is_a_no_also_when_git_status_lists_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str, typed: str
) -> None:
    """What the last commit holds and the index does not is a removal, whatever keeps git status
    silent: here the `git` found first on PATH, which answers every status with nothing. Control: a
    path beside it is a `yes`."""
    root = _spelled_repo(tmp_path)
    _git(root, "rm", "-q", "src/b.py")
    real = shutil.which("git")
    assert real is not None
    silent = tmp_path / "silent"
    silent.mkdir()
    (silent / "git").write_text(
        f'#!/bin/sh\ncase " $* " in *" status "*) exit 0 ;; esac\nexec "{real}" "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    (silent / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{silent}{os.pathsep}{os.environ['PATH']}")
    done = _close_of(root, form, typed)
    assert "1 uncommitted task path(s): src/b.py; " in done.stdout, done
    done = _close_of(root, form, "old/kept.py")
    assert done.stdout.startswith("Safe to close: yes - "), done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_removal_that_git_status_lists_is_named_once(
    tmp_path: Path, form: str
) -> None:
    """Git status gives a staged rename as one entry when both names are task paths, and a removed
    folder as its files."""
    root = _spelled_repo(tmp_path)
    _git(root, "mv", "src/b.py", "src/c.py")
    done = _close_of(root, form, "src/b.py", "src/c.py")
    assert "1 uncommitted task path(s): src/b.py -> src/c.py; " in done.stdout, done
    _git(root, "rm", "-q", "-r", "-f", "src")
    done = _close_of(root, form, "src", "src/b.py")
    assert "2 uncommitted task path(s): src/a.py, src/b.py; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_removal_typed_with_its_accent_written_another_way_is_a_no(
    tmp_path: Path, form: str
) -> None:
    """Git on macOS composes the accents of its arguments, so git itself has to say which removed
    file a name means: compared letter by letter the name matched nothing."""
    root = _spelled_repo(tmp_path)
    _git(root, "config", "core.precomposeunicode", "true")
    _track(root, "\u0439.md", "n\n")
    typed = unicodedata.normalize("NFD", "\u0439.md")
    command = ["git", "ls-files", "--", typed]
    if not subprocess.run(command, cwd=root, capture_output=True, check=True).stdout:
        pytest.skip("this git reads the two ways as two names")
    _git(root, "rm", "-q", "\u0439.md")
    done = _close_of(root, form, typed)
    assert "1 uncommitted task path(s): \u0439.md; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_folder_that_held_lessons_alone_is_no_yes_once_they_are_removed(
    tmp_path: Path, form: str
) -> None:
    """The last commit holds `.ai` and git status leaves the lessons in it out, so nothing is listed
    for the name. While the index holds it too, the folder is uncommitted; with the removal staged
    it matches nothing, as before. Control: with a second file in it, that file is the `no`."""
    root = _repo(tmp_path)
    shutil.rmtree(root / ".ai")
    done = _close_of(root, form, ".ai")
    assert done.stdout.startswith("Safe to close: no - "), done
    assert "1 uncommitted task path(s): .ai; " in done.stdout, done
    _git(root, "rm", "-q", "--", ".ai/learnings.md")
    _assert_refused(_close_of(root, form, ".ai"), form, "matches nothing: .ai")
    _git(root, "reset", "-q", "--hard")
    _track(root, ".ai/note.md", "1\n")
    _git(root, "rm", "-q", "-r", "-f", "--", ".ai")
    done = _close_of(root, form, ".ai")
    assert "1 uncommitted task path(s): .ai/note.md; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_two_folders_that_differ_in_letter_case_are_two_task_paths(
    tmp_path: Path, form: str
) -> None:
    """On a disk that tells them apart, `Src` is not `src`: the clean folder is `yes` beside the
    changed one, and only the changed one, typed itself, is `no`."""
    root = _spelled_repo(tmp_path)
    if _ignores_case(tmp_path):
        pytest.skip("this disk ignores letter case, so it cannot hold both folders")
    (root / "Src").mkdir()
    (root / "Src" / "b.py").write_text("1\n", encoding="utf-8", newline="\n")
    _track(root, "Src/b.py", "1\n")
    done = _close_of(root, form, "Src")
    assert done.stdout.startswith("Safe to close: yes - "), done
    done = _close_of(root, form, "src")
    assert "1 uncommitted task path(s): src/a.py; " in done.stdout, done


@pytest.mark.skipif(sys.platform == "win32", reason="the failing git is a shell script")
@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    ("fails", "works"),
    [
        ("ls-files", "none"),
        ("ls-files", "--with-tree=HEAD"),
        ("update-index", "none"),
        ("-m", "none"),
    ],
    ids=["both-listings", "index-listing", "marked-file-write", "marked-file-read"],
)
def test_an_index_git_cannot_list_is_never_a_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str, fails: str, works: str
) -> None:
    """With no tracked names there is no spelling to go by, without the index's own listing a removal
    reads as none, and a marked file that is not compared reads as clean: the `git` found first on
    PATH fails on one of these and is the real one for the rest. Control: with the real `git`, `yes`."""
    root = _spelled_repo(tmp_path)
    _git(root, "update-index", "--assume-unchanged", "src/b.py")
    done = _close_of(root, form, "src/b.py")
    assert done.stdout.startswith("Safe to close: yes - "), done

    real = shutil.which("git")
    assert real is not None
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "git").write_text(
        f'#!/bin/sh\ncase " $* " in\n*" {works} "*) ;;\n'
        f'*" {fails} "*) echo "fatal: no names" >&2; exit 128 ;;\nesac\n'
        f'exec "{real}" "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    (broken / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{broken}{os.pathsep}{os.environ['PATH']}")
    _assert_refused(_close_of(root, form, "src/b.py"), form, "fatal: no names")


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_path_in_another_letter_case_reaches_a_repository_below_the_root(
    tmp_path: Path, form: str
) -> None:
    """Every part is spelled as git does: the service's folder, which names it in the line, and
    the file in it."""
    team = _services_inside(tmp_path)
    if not _ignores_case(tmp_path):
        pytest.skip("this disk tells letter case apart, so the path names nothing")
    (team / "billing" / "y.py").write_text("y = 2\n", encoding="utf-8", newline="\n")
    label = "team/billing" if form == "group" else "billing"
    for typed in ("Billing/Y.py", "BILLING"):
        done = _close_of(team, form, typed)
        assert done.stdout.startswith(
            f"Safe to close: no - {label}: 1 uncommitted task path(s): y.py; "
        ), (typed, done)


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize(
    ("typed", "count"),
    [
        ("Docs", 2),
        ("docs", 2),
        ("DOCS", 2),
        ("docs/n.log", 1),
        ("docs/N.LOG", 1),
    ],
)
def test_a_staged_removal_is_measured_by_the_last_commits_spelling(
    tmp_path: Path, form: str, typed: str, count: int
) -> None:
    """The last commit holds `Docs/z.md` and `Docs/n.log`, the folder is `docs` by now, and both
    left the index, the second one staying on disk, ignored: neither the index nor the folder
    spells them as git still lists them. Control: with the removal committed, `yes`."""
    root = _spelled_repo(tmp_path)
    if not _ignores_case(tmp_path):
        pytest.skip("this disk tells letter case apart, so the path names nothing")
    (root / "docs").mkdir()
    for name in ("Docs/z.md", "Docs/n.log", "docs/kept.md"):
        (root / name).write_text("1\n", encoding="utf-8", newline="\n")
        _track(root, name, "1\n")
    (root / ".git" / "info" / "exclude").write_text("*.log\n", encoding="utf-8")
    _git(root, "rm", "-q", "--cached", "--", "Docs/z.md", "Docs/n.log")
    (root / "docs" / "z.md").unlink()
    done = _close_of(root, form, typed)
    assert done.stdout.startswith("Safe to close: no - "), done
    assert f"{count} uncommitted task path(s): Docs/" in done.stdout, done

    _git(root, "commit", "-q", "-m", "removed")
    done = _close_of(root, form, typed)
    assert done.stdout.startswith("Safe to close: yes - "), done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_repository_with_no_commit_yet_is_measured(tmp_path: Path, form: str) -> None:
    """There is no last commit to take a spelling from: the index alone holds the names."""
    root = tmp_path / "fresh"
    root.mkdir()
    _git(root, "init", "-q")
    (root / "new.md").write_text("n\n", encoding="utf-8", newline="\n")
    _git(root, "add", "new.md")
    typed = "New.md" if _ignores_case(root) else "new.md"
    done = _close_of(root, form, typed)
    assert "1 uncommitted task path(s): new.md; " in done.stdout, done
    _git(root, "rm", "-q", "-f", "new.md")
    _assert_refused(_close_of(root, form, "new.md"), form, "matches nothing: new.md")


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_clean_repository_whose_name_the_disk_spells_otherwise_is_a_yes(
    tmp_path: Path, form: str
) -> None:
    """Git prints the accent of an untracked repository's name composed and the folder lists it
    decomposed, so the repository measured on its own was counted as an untracked path too."""
    root = _spelled_repo(tmp_path)
    inner = _team_repo(root / unicodedata.normalize("NFD", "\u0439\u043e\u0434"))
    _commit_team_files(inner, "x.md")
    composed = unicodedata.normalize("NFC", inner.name)
    if not (root / composed).exists():
        pytest.skip("this disk tells the two ways apart, so the path names nothing")
    done = _close_of(root, form, composed)
    assert done.stdout.startswith("Safe to close: yes - "), done
    (inner / "x.md").write_text("changed\n", encoding="utf-8", newline="\n")
    done = _close_of(root, form, composed)
    assert "1 uncommitted task path(s): x.md; " in done.stdout, done


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_repository_in_a_folder_renamed_in_letter_case_is_named_once(
    tmp_path: Path, form: str
) -> None:
    """The index still holds `services/r.md` and the folder is now `Services`: one repository in
    it is one reason, under the name on disk."""
    root = _spelled_repo(tmp_path)
    (root / "services").mkdir()
    (root / "services" / "r.md").write_text("1\n", encoding="utf-8", newline="\n")
    _track(root, "services/r.md", "1\n")
    (root / "services").rename(root / "Services")
    inner = _team_repo(root / "Services" / "billing")
    _commit_team_files(inner, "y.md")
    (inner / "y.md").write_text("changed\n", encoding="utf-8", newline="\n")
    done = _close_of(root, form, "Services")
    assert (
        done.stdout.lower().count("billing: 1 uncommitted task path(s): y.md") == 1
    ), done
    assert done.stdout.lower().count("commit(s) not pushed") <= 2, done


@pytest.mark.usefixtures("isolated_git")
def test_a_lessons_path_in_another_letter_case_is_still_no_task_path(
    tmp_path: Path,
) -> None:
    """Left out as the plain spelling is, so not named as git-ignored either, which the store is
    here."""
    root = _repo(tmp_path)
    if not _ignores_case(tmp_path):
        pytest.skip("this disk tells letter case apart, so the path names nothing")
    _uncommitted_lessons(root)
    (root / ".git" / "info" / "exclude").write_text(
        ".ai/learnings/\n", encoding="utf-8"
    )
    _assert_line(
        _run(root, "--paths", ".ai/Learnings.md", ".AI/learnings", "--no-fetch"),
        f"Safe to close: yes - {_THREE_LESSONS}\n",
    )


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("mode", [0, 0o111, 0o444], ids=["none", "enter", "list"])
@pytest.mark.parametrize("path", ["out/new.md", "out/in/deep.md", "out/never.md"])
def test_a_task_path_inside_a_folder_that_cannot_be_listed_cannot_be_measured(
    tmp_path: Path, form: str, mode: int, path: str
) -> None:
    """The folder above the path, where the tests above take the folder itself. One that may not
    be entered ended in Python's PermissionError, exit 1; one that may be entered and not listed
    was a `yes` over a new file, because git lists nothing in it and exits 0. Control: with the
    mode restored, the file is named."""
    root = _spelled_repo(tmp_path)
    (root / "out" / "in").mkdir(parents=True)
    for name in ("new.md", "in/deep.md"):
        (root / "out" / name).write_text("n\n", encoding="utf-8", newline="\n")
    (root / "out").chmod(mode)
    try:
        done = _close_of(root, form, "src/b.py", path)
    finally:
        (root / "out").chmod(0o755)
    _assert_refused(
        done, form, "could not measure: out is a folder that cannot be listed"
    )
    if "never" not in path:
        done = _close_of(root, form, "src/b.py", path)
        assert f"1 uncommitted task path(s): {path}; " in done.stdout, done


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("held", [False, True], ids=["nothing-tracked", "tracked"])
@pytest.mark.parametrize("path", ["shut", "shut/a.py"])
def test_a_locked_folder_git_ignores_is_refused_as_any_other(
    tmp_path: Path, form: str, path: str, held: bool
) -> None:
    """The path is the folder or goes into it, so whether the file is there is not known, and git
    may ignore a folder and still hold a file in it, whose change it then cannot see."""
    root = _spelled_repo(tmp_path)
    (root / ".git" / "info" / "exclude").write_text("shut/\n", encoding="utf-8")
    shut = root / "shut"
    shut.mkdir()
    (shut / "a.py").write_text("1\n", encoding="utf-8", newline="\n")
    if held:
        _git(root, "add", "--force", "shut/a.py")
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", "held though ignored")
        (shut / "a.py").write_text("2\n", encoding="utf-8", newline="\n")
    shut.chmod(0)
    try:
        done = _close_of(root, form, path)
    finally:
        shut.chmod(0o755)
    _assert_refused(
        done, form, "could not measure: shut is a folder that cannot be listed"
    )


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
def test_a_folder_that_only_its_listing_shows_to_be_locked_is_never_a_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The system may answer that a folder can be read and then refuse to list it."""
    root = _spelled_repo(tmp_path)
    (root / "out").mkdir()
    (root / "out" / "new.md").write_text("n\n", encoding="utf-8", newline="\n")
    module = load_copy(_SCRIPT.relative_to(_REPO_ROOT).as_posix())
    monkeypatch.chdir(root)  # process state the script reads: the session's folder

    def says_yes(path: str, mode: int) -> bool:
        return True

    # Stands in for such a system, which no fixture can make: the listing below is the real one.
    monkeypatch.setattr(os, "access", says_yes)
    (root / "out").chmod(0o111)
    try:
        line = _in_process(module, capsys, "--repo", ".", "--paths", "out/new.md")
    finally:
        (root / "out").chmod(0o755)
    assert line.startswith(
        "Safe to close: no - repo: could not measure: out is a folder that cannot be listed; "
    ), line


@pytest.mark.usefixtures("isolated_git")
def test_a_name_that_opens_a_file_and_is_not_listed_is_never_a_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A disk may open a file by a name that no rule here derives, as Windows does by a short
    name: git holds the file under another, so its state is not known."""
    root = _spelled_repo(tmp_path)
    if not _ignores_case(tmp_path):
        pytest.skip("this disk opens no file by a name it does not list")
    module = load_copy(_SCRIPT.relative_to(_REPO_ROOT).as_posix())
    monkeypatch.chdir(root)  # process state the script reads: the session's folder

    def as_written(path: str) -> str:
        return path

    # Proves the refusal bites: without the rule for letter case, `A.py` is such a name.
    monkeypatch.setattr(module, "folded", as_written)
    line = _in_process(module, capsys, "--repo", ".", "--paths", "src/A.py")
    assert line.startswith(
        "Safe to close: no - repo: could not measure: src/A.py is not a name its folder lists; "
    ), line


@pytest.mark.usefixtures("isolated_git")
@_FORMS
@pytest.mark.parametrize("path", ["../outside.txt", "../shut/x.md", "../gone.txt"])
def test_a_task_path_outside_the_root_cannot_be_measured(
    tmp_path: Path, form: str, path: str
) -> None:
    """A file beside the repository, one in a folder there that may not be entered, and one that
    is not there: git in the repository answers for none of them, and the clean path given beside
    it does not make the line a `yes`."""
    root = _spelled_repo(tmp_path)
    (tmp_path / "outside.txt").write_text("o\n", encoding="utf-8", newline="\n")
    shut = tmp_path / "shut"
    shut.mkdir()
    (shut / "x.md").write_text("x\n", encoding="utf-8", newline="\n")
    shut.chmod(0)
    try:
        done = _close_of(root, form, "src/b.py", path)
    finally:
        shut.chmod(0o755)
    _assert_refused(done, form, path)


# --- An option given twice ------------------------------------------------------------------------
#
# argparse keeps the last value and drops the first without a word: a second `--paths` took the
# place of the first, whose changed file was then never measured, and the lessons were counted for
# the second `--slug`.


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize(
    ("flags", "message"),
    [
        (["--paths", "src/a.py", "--paths", "src/b.py"], "--paths is given twice"),
        (["--paths", "src/b.py", "--slug", "other"], "argument --slug: given twice"),
        (
            ["--repo", ".", "--paths", "src/b.py", "--slug", "other"],
            "argument --slug: given twice",
        ),
    ],
    ids=["paths", "slug", "slug-with-a-group"],
)
def test_an_option_that_takes_one_value_is_refused_when_given_twice(
    tmp_path: Path, flags: list[str], message: str
) -> None:
    done = _run(_spelled_repo(tmp_path), "--no-fetch", *flags)
    assert (done.returncode, done.stdout) == (2, ""), done
    assert message in done.stderr, done


@pytest.mark.usefixtures("isolated_git")
def test_running_work_is_named_once_for_each_time_it_is_given(tmp_path: Path) -> None:
    """The control of the refusals above: `--running` repeats by design, as `--repo` does."""
    running = ["--running", "one", "--running", "two"]
    done = _run(_spelled_repo(tmp_path), *running, "--paths", "src/b.py", "--no-fetch")
    assert done.stdout.startswith(
        "Safe to close: no - still running: one; still running: two; "
    ), done


# --- What the task leaves in its scratch folder -----------------------------------------------------
#
# Copies of a repository that builders and test runs made stayed behind, and three times in one month
# the disk was full, so that other sessions' checks failed. The close line is the one line a person
# reads at the end of each task, so what is left shows there. It is a note, whatever it finds.


def _scratch_notes(
    root: Path, scratch: Path | str, *more: str, form: str = "alone"
) -> str:
    """The note on `scratch` in the close of a clean task and of a changed one: the same words in
    both, at the end of a `yes` and of a `no`."""
    asked = ["--scratch", str(scratch), *more]
    plain = {path: _close_of(root, form, path) for path in ("src/b.py", "src/a.py")}
    found: list[str] = []
    for path, before in plain.items():
        paths = ["--paths", path]
        flags = ["--repo", ".", *paths] if form == "group" else [*paths, "--no-fetch"]
        done = _run(root, *flags, *asked)
        assert (done.returncode, done.stderr) == (0, ""), done
        line = before.stdout.rstrip("\n")
        assert done.stdout.startswith(f"{line}; "), (before, done)
        found.append(done.stdout.removeprefix(f"{line}; ").rstrip("\n"))
    assert plain["src/b.py"].stdout.startswith("Safe to close: yes - ")
    assert plain["src/a.py"].stdout.startswith("Safe to close: no - ")
    assert found[0] == found[1]
    return found[0]


def _planted(folder: Path, *repositories: str, worktree: str = "") -> Path:
    """`folder` with a repository at each name in it, and a linked worktree of the first one."""
    folder.mkdir()
    for name in repositories:
        _commit_team_files(_team_repo(folder / name), "a.md")
    if worktree:
        _git(folder / repositories[0], "worktree", "add", "-q", str(folder / worktree))
    return folder


_SMALL = "under 0.1 GB"


@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_the_copies_left_in_a_scratch_folder_are_a_note(
    tmp_path: Path, form: str
) -> None:
    """One clone; a linked worktree, whose `.git` is a file; and a clone inside a clone, which
    counts with the outer one."""
    root = _spelled_repo(tmp_path)
    one = _planted(tmp_path / "one", "clone")
    assert _scratch_notes(root, one, form=form) == (
        f"{one} holds {_SMALL}, 1 repository copy among it"
    )
    two = _planted(tmp_path / "two", "clone", worktree="run/tree")
    inner = _team_repo(two / "clone" / "in" / "deeper")
    assert (inner / ".git").is_dir() and (two / "run" / "tree" / ".git").is_file()
    assert _scratch_notes(root, two, "--scratch", str(one), form=form) == (
        f"{two} holds {_SMALL}, 2 repository copies among it; "
        f"{one} holds {_SMALL}, 1 repository copy among it"
    )


@pytest.mark.usefixtures("isolated_git")
def test_a_large_scratch_folder_with_no_repository_in_it_is_named_by_its_size(
    tmp_path: Path,
) -> None:
    """Most of what filled the disk lay in no repository: test runs' trees. A file with two names
    takes its space once, and what a link leads to, a clone and a large file outside, is not the
    folder's."""
    root = _spelled_repo(tmp_path)
    scratch = tmp_path / "scratch"
    (scratch / "pt" / "run").mkdir(parents=True)
    tree = scratch / "pt" / "run" / "tree.bin"
    tree.write_bytes(os.urandom(1_000_000) * 80)  # twice as much would be 0.2 GB
    if sys.platform != "win32":  # which gives a listed file no number of names
        os.link(tree, scratch / "again.bin")
    outside = _planted(tmp_path / "outside", "clone")
    shutil.copyfile(tree, outside / "large.bin")
    _link(scratch / "clone", outside / "clone")
    _link(scratch / "large", outside / "large.bin")
    _link(scratch / "round", scratch)
    try:
        note = _scratch_notes(root, scratch)
    finally:  # the runner keeps its folders, and this is what fills a disk
        shutil.rmtree(scratch)
        (
            outside / "large.bin"
        ).unlink()  # Windows refuses to remove git's read-only files
    assert note == f"{scratch} holds 0.1 GB, 0 repository copies among it"


@_NOT_ROOT
@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_scratch_folder_that_cannot_be_read_is_unknown_and_changes_no_answer(
    tmp_path: Path, form: str
) -> None:
    """An empty folder is the only one called empty. One that is missing, is a file or may not be
    listed is unknown, and one with a folder in it that may not be read holds "at least" the rest."""
    root = _spelled_repo(tmp_path)
    empty = tmp_path / "empty"
    empty.mkdir()
    assert _scratch_notes(root, empty, form=form) == f"{empty} is empty"

    said = "what {} holds is unknown: {}"
    gone, file = tmp_path / "gone", root / "task.py"
    file.write_text("x\n", encoding="utf-8")
    for folder in (gone, file, ""):
        note = _scratch_notes(root, folder, form=form)
        assert note.startswith(said.format(folder, "")), note
        assert len(note) > len(said.format(folder, "")), note

    shut = _planted(tmp_path / "part", "clone", "shut")
    for mode in (0, 0o444):
        (shut / "shut").chmod(mode)
        try:
            note = _scratch_notes(root, shut, form=form)
            unknown = _scratch_notes(root, shut / "shut", form=form)
        finally:
            (shut / "shut").chmod(0o755)
        assert note.startswith(f"{shut} holds at least 0.0 GB, at least "), note
        if mode == 0:
            assert note.endswith(" at least 1 repository copy among it"), note
            assert unknown == said.format(shut / "shut", "Permission denied"), unknown


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("limit", ["SCRATCH_ENTRIES", "SCRATCH_SECONDS"])
def test_a_search_of_a_scratch_folder_that_stops_says_at_least(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    limit: str,
) -> None:
    """Control: at the shipped limits the same folder is read whole."""
    root = _spelled_repo(tmp_path)
    scratch = _planted(tmp_path / "scratch", "clone", "other")
    module = load_copy(_SCRIPT.relative_to(_REPO_ROOT).as_posix())
    monkeypatch.chdir(root)  # process state the script reads: the session's folder
    flags = ("--repo", ".", "--paths", "src/b.py", "--scratch", str(scratch))
    line = _in_process(module, capsys, *flags)
    assert f"{scratch} holds {_SMALL}, 2 repository copies among it" in line, line

    # Lowered to prove the guard bites: the shipped ones are 1,000,000 entries and 10 seconds. Not 0
    # seconds: the clock moves in steps, on Windows of about 15 ms, and the search can end within one.
    monkeypatch.setattr(module, limit, 3 if limit == "SCRATCH_ENTRIES" else -1)
    line = _in_process(module, capsys, *flags)
    assert line.startswith("Safe to close: yes - "), line
    assert f"{scratch} holds at least 0.0 GB, at least " in line, line


# --- A run cut short ------------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no pipe in a folder")
@pytest.mark.usefixtures("isolated_git")
def test_a_status_cut_short_leaves_no_lock(tmp_path: Path) -> None:
    """git status held the index's lock while it looked for untracked files, and a signal in that
    time ended git before it could remove it: every later `git add`, also another session's, then
    stopped with "File exists" until a person deleted the file. Two named pipes stand here for
    ignore files. git waits at each until its other end is opened, so once the first is open it is
    inside that search, and stays there at the second."""
    root = _repo(tmp_path)
    pipes = [root / name / ".gitignore" for name in ("one", "two")]
    for pipe in pipes:
        pipe.parent.mkdir()
        os.mkfifo(pipe)
    closing = subprocess.Popen(
        [sys.executable, "-B", str(_SCRIPT), "--slug", _SLUG]
        + ["--paths", ".", "--no-fetch"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        until = time.monotonic() + 60
        reached = False
        while not reached:
            assert closing.poll() is None and time.monotonic() < until, "no search"
            for pipe in pipes:
                with suppress(OSError):  # nobody waits at the other end yet
                    os.close(os.open(pipe, os.O_WRONLY | os.O_NONBLOCK))
                    reached = True
                    break
            time.sleep(0.01)
        held = (root / ".git" / "index.lock").exists()
    finally:
        closing.terminate()  # the signal
        closing.wait(timeout=60)
    added = subprocess.run(
        ["git", "add", "task.py"], cwd=root, capture_output=True, text=True, check=False
    )
    assert (added.returncode, held) == (0, False), added.stderr


# --- What the fetch starts ------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="the ssh program is a shell script")
@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("end", ["the limit", "SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT"])
def test_a_fetch_cut_short_leaves_nothing_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: str
) -> None:
    """The remote answers over ssh, and a stand-in for that program waits without end. Git alone
    was ended at the limit, and the ssh it had started ran on. A signal goes to the script's own
    process, as `timeout`, or a program that runs the script, would send one. Once both have ended
    nothing is waited for: at the limit the wait after the first signal may last 1,000 seconds here."""
    root = _repo(tmp_path)
    _git(root, "remote", "add", "origin", "git@example.invalid:x.git")
    program, started = tmp_path / "ssh", tmp_path / "started"
    program.write_text(
        f"#!/bin/sh\necho $$ >> '{started}'\nexec sleep 100\n",
        encoding="utf-8",
        newline="\n",
    )
    program.chmod(0o755)
    monkeypatch.setenv("GIT_SSH_COMMAND", str(program))
    closing = _closing(root, 3 if end == "the limit" else None, wait=1000)
    waiting: list[int] = []
    try:
        waiting = [int(pid) for pid in _written(started, closing).split()]
        if end != "the limit":
            closing.send_signal(getattr(signal, end))
        output, errors = closing.communicate(timeout=60)
        until = time.monotonic() + 10
        while (left := _alive(waiting)) and time.monotonic() < until:
            time.sleep(0.05)
    finally:
        closing.kill()
        for pid in waiting:
            with suppress(OSError):
                os.kill(pid, signal.SIGKILL)

    assert left == [], f"still running: {left}\n{output}{errors}"
    if end == "the limit":
        assert "push state unknown (fetch timed out)" in output, (output, errors)
    elif end == "SIGINT":
        assert output == "" and "KeyboardInterrupt" in errors, (output, errors)
    else:
        assert (output, errors) == ("", ""), end
        assert closing.returncode == 128 + getattr(signal, end)


@pytest.mark.skipif(sys.platform == "win32", reason="the ssh program is a shell script")
@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("end", ["the limit", "SIGTERM", "SIGINT twice"])
def test_what_does_not_end_at_the_first_signal_is_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: str
) -> None:
    """git and its ssh end at SIGTERM, and a child of the ssh lets it pass. The wait for it is
    bounded, a second Ctrl-C cuts it short, and it is killed in the end. Until then git is not
    collected: its process number, which is also the group's, belongs to nobody else, so the last
    signal cannot reach a stranger's group."""
    root = _repo(tmp_path)
    _git(root, "remote", "add", "origin", "git@example.invalid:x.git")
    program, started = tmp_path / "ssh", tmp_path / "started"
    program.write_text(
        "#!/bin/sh\ntrap '' TERM\nsleep 1000 &\ntrap - TERM\n"
        f"echo $(ps -o pgid= -p $$) $$ $! >> '{started}'\nexec sleep 100\n",
        encoding="utf-8",
        newline="\n",
    )
    program.chmod(0o755)
    monkeypatch.setenv("GIT_SSH_COMMAND", str(program))
    closing = _closing(root, 3 if end == "the limit" else None, wait=5)
    waiting: list[int] = []
    guarded, again = True, False
    try:
        group, *waiting = (int(pid) for pid in _written(started, closing).split())
        if end != "the limit":
            closing.send_signal(getattr(signal, end.split()[0]))
        until = time.monotonic() + 60
        while closing.poll() is None and time.monotonic() < until:
            if not _alive([group]) and _alive(waiting):  # in this order
                time.sleep(2)  # one that has just got the last signal is gone by then
                guarded = guarded and not _alive(waiting)
            if end == "SIGINT twice" and not again and _state(group).startswith("Z"):
                closing.send_signal(signal.SIGINT)
                again = True
            time.sleep(0.02)
        assert closing.poll() is not None, "the wait has no end"
        output, errors = closing.communicate(timeout=60)
        until = time.monotonic() + 10
        while (left := _alive(waiting)) and time.monotonic() < until:
            time.sleep(0.05)
    finally:
        closing.kill()
        for pid in waiting:
            with suppress(OSError):
                os.kill(pid, signal.SIGKILL)

    assert left == [], f"still running: {left}\n{output}{errors}"
    assert guarded, "git was collected while its group still had to be ended"
    assert again == (end == "SIGINT twice"), "git did not end before the ssh's child"
    if end == "the limit":
        assert "push state unknown (fetch timed out)" in output, (output, errors)
    elif end == "SIGTERM":
        assert (output, errors, closing.returncode) == ("", "", 143)
    else:
        assert output == "" and "KeyboardInterrupt" in errors, (output, errors)


@pytest.mark.skipif(sys.platform == "win32", reason="the ssh program is a shell script")
@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("end", ["SIGINT", "SIGTERM"])
def test_a_signal_in_the_wait_after_the_limit_ends_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: str
) -> None:
    """A program in a session of its own, as an ssh master connection is, holds git's error output
    after git has ended, so the script waits. macOS refuses the last signal to a group that holds
    ended processes alone, and that error took the place of the interrupt: the run went on to a
    `yes`."""
    root = _repo(tmp_path)
    _git(root, "remote", "add", "origin", "git@example.invalid:x.git")
    program, started = tmp_path / "ssh", tmp_path / "started"
    program.write_text(
        f"#!/bin/sh\n'{sys.executable}' -c 'import os, time; os.setsid(); "
        f'print(os.getppid(), os.getpid(), file=open("{started}", "w"), flush=True); '
        "time.sleep(1000)' &\nexec sleep 1000\n",
        encoding="utf-8",
        newline="\n",
    )
    program.chmod(0o755)
    monkeypatch.setenv("GIT_SSH_COMMAND", str(program))
    closing = _closing(root, 3, wait=1000)
    waiting: list[int] = []
    try:
        waiting = [int(pid) for pid in _written(started, closing).split()]
        until = time.monotonic() + 60
        while _alive(waiting[:1]):  # the ssh, which ends with git at the limit
            assert closing.poll() is None and time.monotonic() < until, "no limit"
            time.sleep(0.05)
        time.sleep(0.5)
        assert closing.poll() is None, "nothing was waited for"
        closing.send_signal(getattr(signal, end))
        output, errors = closing.communicate(timeout=60)
        assert _alive(waiting[1:]), "the program ended, so it held nothing"
    finally:
        closing.kill()
        for pid in waiting:
            with suppress(OSError):
                os.kill(pid, signal.SIGKILL)

    assert output == "", (output, errors)
    assert closing.returncode == (143 if end == "SIGTERM" else -signal.SIGINT), errors


@pytest.mark.skipif(sys.platform == "win32", reason="the hook is a shell script")
@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize("end", ["the limit", "SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT"])
def test_a_fetch_cut_short_leaves_no_lock(tmp_path: Path, end: str) -> None:
    """A fetch locks every ref that it writes, and git asks a hook before it writes them: a hook
    that waits holds the fetch there. git ended by SIGKILL left the locks behind, and no later fetch
    could write those refs. What git started gets the time to clean up too: the hook has a lock of
    its own, and needs a moment to remove it."""
    other, root = _repo(tmp_path / "other"), _repo(tmp_path)
    _git(root, "remote", "add", "origin", str(other))
    hook, started = tmp_path / "hooks/reference-transaction", tmp_path / "started"
    hook.parent.mkdir()
    _git(root, "config", "core.hooksPath", str(hook.parent))
    hook.write_text(
        f"#!/bin/sh\n[ $1 = prepared ] || exit 0\nown='{root}/.git/hook.lock'\n"
        "trap 'sleep 0.5; rm \"$own\"; exit 1' TERM\n"
        f": > \"$own\"\necho $$ > '{started}'\nwhile :; do sleep 0.1; done\n",
        encoding="utf-8",
        newline="\n",
    )
    hook.chmod(0o755)
    closing = _closing(root, 3 if end == "the limit" else None)
    waiting: list[int] = []
    try:
        waiting = [int(_written(started, closing))]
        held = _locks(root)
        if end != "the limit":
            closing.send_signal(getattr(signal, end))
        closing.communicate(timeout=60)
    finally:
        closing.kill()
        for pid in waiting:
            with suppress(OSError):
                os.kill(pid, signal.SIGKILL)

    assert len(held) > 1 and "hook.lock" in held, held  # else this shows nothing
    assert _locks(root) == []
    hook.unlink()
    _git(root, "fetch", "-q")


# Starts git again and again, and sends one signal at the first line that Python runs of the start,
# then at the second, and so on, up to the wait for git's output. It prints each way a start ended.
_AT_EACH_LINE = """
import os, runpy, signal, sys, time
module = runpy.run_path(sys.argv[1])
number = getattr(signal, sys.argv[2])
waited, ends = False, []
def trace(frame, event, arg):
    global left, waited
    code = frame.f_code
    if code.co_name != "git" and os.path.basename(code.co_filename) != "subprocess.py":
        return None
    if event == "line":
        left -= 1
        waited = code.co_name == "communicate"
        if waited or not left:
            sys.settrace(None)
            while waited and not os.path.getsize(sys.argv[4]):
                time.sleep(0.01)
            signal.raise_signal(number)
    return trace
for moment in range(1, 1000):
    left = moment
    signal.signal(number, module["stop_run"])
    try:
        sys.settrace(trace)
        module["git"](sys.argv[3], "fetch")
    except BaseException as end:
        ends.append(repr(end))
    sys.settrace(None)
    if waited:
        break
print(waited, moment, len(ends), *sorted(set(ends)))
"""


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in is a shell script")
@pytest.mark.parametrize(
    ("end", "raised"),
    [("SIGINT", "KeyboardInterrupt()"), ("SIGTERM", "SystemExit(143)")],
)
def test_a_signal_while_git_starts_leaves_nothing_running(
    tmp_path: Path, end: str, raised: str
) -> None:
    """Between the moment in which git runs and the one in which the script holds its process, a signal
    ended the script alone, and a fetch ran on. The `git` found first on PATH writes its number and
    waits. The first moments are before git runs, and at the last, once that number is there, the
    script waits for its output."""
    stand_in, started = tmp_path / "first" / "git", tmp_path / "started"
    started.touch()
    stand_in.parent.mkdir()
    stand_in.write_text(
        f"#!/bin/sh\necho $$ >> '{started}'\nexec sleep 100\n",
        encoding="utf-8",
        newline="\n",
    )
    stand_in.chmod(0o755)
    done = subprocess.run(
        [sys.executable, "-B", "-c", _AT_EACH_LINE, str(_SCRIPT), end]
        + [str(tmp_path), str(started)],
        env={"PATH": f"{stand_in.parent}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=100,
    )
    time.sleep(1)  # one that was left behind has written its number by then
    waiting = [int(pid) for pid in started.read_text("utf-8").split()]
    left = _alive(waiting)
    for pid in left:
        with suppress(OSError):
            os.kill(pid, signal.SIGKILL)
    assert done.returncode == 0, done
    waited, moments, ended, *how = done.stdout.split()
    assert (left, waited, ended, how) == ([], "True", moments, [raised]), done
    assert int(moments) > 50, done  # else the start was not seen line by line


def _closing(root: Path, limit: int | None, wait: int = 1) -> subprocess.Popen[str]:
    """The close of `task.py` in `root` with its fetch, started and not waited for; `limit` stands
    in for the fetch's 30 seconds, and then `wait` for the 5 seconds after the first signal.

    A shell starts a background job with SIGINT and SIGQUIT ignored, and `nohup` does so with SIGHUP.
    A test run there passes that on: the runner sets each back to what a plain start has."""
    runner = (
        "import runpy, signal, sys; "
        "signal.signal(signal.SIGINT, signal.default_int_handler); "
        "signal.signal(signal.SIGHUP, signal.SIG_DFL); "
        "signal.signal(signal.SIGQUIT, signal.SIG_DFL); "
    )
    if limit is None:
        runner += "runpy.run_path(sys.argv.pop(1), run_name='__main__')"
    else:
        runner += (
            "module = runpy.run_path(sys.argv.pop(1)); "
            f"module['main'].__globals__.update(FETCH_SECONDS={limit}, END_SECONDS={wait}); "
            "signal.signal(signal.SIGTERM, module['stop_run']); "
            "sys.exit(module['main']())"
        )
    return subprocess.Popen(
        [sys.executable, "-B", "-c", runner, str(_SCRIPT)]
        + ["--slug", _SLUG, "--paths", "task.py"],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )


def _written(started: Path, closing: subprocess.Popen[str]) -> str:
    """The line that a program git started writes to `started`, once it is there."""
    until = time.monotonic() + 60
    while not started.exists() or not started.read_text("utf-8").endswith("\n"):
        assert closing.poll() is None and time.monotonic() < until, "nothing started"
        time.sleep(0.05)
    return started.read_text("utf-8")


def _locks(root: Path) -> list[str]:
    """Every lock file in the repository, by its path in `.git`."""
    found = (root / ".git").rglob("*.lock")
    return sorted(path.relative_to(root / ".git").as_posix() for path in found)


def _state(pid: int) -> str:
    """The state that ps shows for a process: "Z" for one that ended and is not collected yet."""
    return subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in is a shell script")
@pytest.mark.usefixtures("isolated_git")
def test_what_git_starts_reads_nothing_of_the_callers_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """git hands its own standard input to a helper that it starts: one that read it took what the
    caller had piped to the script, or waited for a line that nobody was to type. Here the `git`
    found first on PATH reads its input before it starts the real one."""
    root = _repo(tmp_path)
    stand_in, read = tmp_path / "first" / "git", tmp_path / "read"
    stand_in.parent.mkdir()
    stand_in.write_text(
        f"#!/bin/sh\ncat >> '{read}'\nexec '{shutil.which('git')}' \"$@\"\n",
        encoding="utf-8",
        newline="\n",
    )
    stand_in.chmod(0o755)
    monkeypatch.setenv("PATH", f"{stand_in.parent}{os.pathsep}{os.environ['PATH']}")
    done = subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), "--slug", _SLUG]
        + ["--paths", "task.py", "--no-fetch"],
        cwd=root,
        input="the caller's own",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    done = _without_note(done, [])
    assert done.stdout.startswith("Safe to close: yes - "), done
    assert read.read_text(encoding="utf-8") == "", "git read the caller's input"


@pytest.mark.skipif(sys.platform == "win32", reason="the hook is a shell script")
@pytest.mark.usefixtures("isolated_git")
@_FORMS
def test_a_file_monitor_does_not_answer_for_git(tmp_path: Path, form: str) -> None:
    """Git asks a file monitor which files changed and looks at no other: one that names none made an
    edited file a `yes`, and git's own can hang at its start. Control: git itself, asked in the same
    way, lists nothing, so the monitor is what kept it silent."""
    root = _repo(tmp_path)
    hook = tmp_path / "monitor"
    hook.write_text("#!/bin/sh\nprintf 'token\\0'\n", encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    _git(root, "config", "core.fsmonitor", str(hook))
    status = ["git", "status", "--porcelain"]
    for _ in range(2):  # the second one finds each file marked as seen
        subprocess.run(status, cwd=root, capture_output=True, check=True)
    (root / "task.py").write_text("x = 20\n", encoding="utf-8", newline="\n")
    silent = subprocess.run(status, cwd=root, capture_output=True, check=True)
    assert silent.stdout == b"", silent
    done = _close_of(root, form, "task.py")
    assert "1 uncommitted task path(s): task.py; " in done.stdout, done


@pytest.mark.skipif(sys.platform == "win32", reason="Windows sends no such signal")
def test_a_second_signal_does_not_cut_the_first_ones_clean_up_short() -> None:
    """GNU `timeout` sends its signal to the script and then to its whole group: a second one that
    raised between the first and the end of git's group left the ssh running, or the script waiting
    for it. A SIGHUP that the caller has ignored, as `nohup` does, stays ignored, and so does a SIGQUIT,
    as in a background job of a shell. A SIGINT that is not ignored is the script's to answer."""
    runner = (
        "import runpy, signal, sys\n"
        "signal.signal(signal.SIGTERM, signal.SIG_DFL)\n"
        "signal.signal(signal.SIGINT, signal.default_int_handler)\n"
        "ignored = signal.SIGHUP, signal.SIGQUIT\n"
        "for each in ignored:\n"
        "    signal.signal(each, signal.SIG_IGN)\n"
        "try:\n"
        "    runpy.run_path(sys.argv[1], run_name='__main__')\n"
        "except SystemExit:\n"
        "    print(signal.getsignal(signal.SIGINT).__name__)\n"
        "    print(*{signal.getsignal(each).name for each in ignored})\n"
        "for each in ignored:\n"
        "    signal.signal(each, signal.getsignal(signal.SIGTERM))\n"
        "try:\n"
        "    signal.raise_signal(signal.SIGTERM)\n"
        "except SystemExit as first:\n"
        "    for each in (signal.SIGTERM, *ignored):\n"
        "        signal.raise_signal(each)\n"
        "    print('ended once', first.code)\n"
    )
    done = subprocess.run(
        [sys.executable, "-B", "-c", runner, str(_SCRIPT), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert done.stdout.endswith("\nstop_run\nSIG_IGN\nended once 143\n"), done


@pytest.mark.skipif(sys.platform == "win32", reason="Windows sends no such signal")
def test_a_signal_after_git_could_not_start_ends_the_run(tmp_path: Path) -> None:
    """A signal is kept while git starts. Where no git is found, that start is over too, and a signal
    after it must not be kept for a process that never comes."""
    runner = (
        "import runpy, signal, sys\n"
        "module = runpy.run_path(sys.argv[1])\n"
        "signal.signal(signal.SIGTERM, module['stop_run'])\n"
        "try:\n"
        "    module['git'](sys.argv[2], 'status')\n"
        "except module['Unmeasured'] as none:\n"
        "    print(none, flush=True)\n"
        "signal.raise_signal(signal.SIGTERM)\n"
        "print('kept')\n"
    )
    done = subprocess.run(
        [sys.executable, "-B", "-c", runner, str(_SCRIPT), str(tmp_path)],
        env={**os.environ, "PATH": str(tmp_path)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert (done.returncode, done.stdout) == (143, "git is not installed\n"), done


def _alive(pids: list[int]) -> list[int]:
    """Those of these processes that still run."""
    left: list[int] = []
    for pid in pids:
        with suppress(ProcessLookupError):
            os.kill(pid, 0)
            left.append(pid)
    return left


# --- the size at a finished task ---------------------------------------------------------------
# A finished task's lines outside tests, measured from where its branch left the default branch.
# The repositories are clones of a bare folder, so `origin/HEAD` names the default branch as it does
# in any clone; the ids are those of the spec's test plan.

_SIZE_NOTE = "more than a small task"


def _seeded_origin(tmp_path: Path, name: str) -> Path:
    """A clone `name` of a bare origin whose main holds `base.txt` and `pyproject.toml`, on the
    branch `work`."""
    seed = tmp_path / f"{name}-seed"
    seed.mkdir()
    _git(seed, "init", "-q", "-b", "main")
    _git(seed, "config", "user.name", "fixture")
    _git(seed, "config", "user.email", "fixture@example.invalid")
    (seed / "base.txt").write_text("base\n", encoding="utf-8", newline="\n")
    (seed / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.0.0"\n', encoding="utf-8", newline="\n"
    )
    _git(seed, "add", "-A")
    _git(seed, "commit", "-q", "-m", "base")
    _git(tmp_path, "clone", "-q", "--bare", str(seed), f"{name}-origin.git")
    _git(tmp_path, "clone", "-q", f"{name}-origin.git", name)
    root = tmp_path / name
    _git(root, "config", "user.name", "fixture")
    _git(root, "config", "user.email", "fixture@example.invalid")
    (root / ".git" / "info" / "exclude").write_text(".ai/tmp/\n", encoding="utf-8")
    _git(root, "switch", "-q", "-c", "work")
    return root


def _lines(root: Path, rel: str, count: int, start: int = 0) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.writelines(f"line {start + n}\n" for n in range(count))


def _commit_all(root: Path, message: str = "work") -> None:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", message)


def _head(root: Path, revision: str = "HEAD") -> str:
    return subprocess.run(
        ["git", "rev-parse", revision],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _finished(root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return _run(root, "--paths", ".", "--no-fetch", "--finished", *flags)


_OWED = ". Owed: the full closing review"


def _size_line(done: subprocess.CompletedProcess[str]) -> str | None:
    """The `Size:` line above the closing one, or None when there is none. A `Reader:` line may
    stand between them. The words `. Owed: the full closing review` end the line exactly when it
    says "more than a small task" or "could not measure", which is checked here; the line is given
    back without them."""
    assert done.returncode == 0, (done.stdout, done.stderr)
    lines = done.stdout.splitlines()
    assert lines and lines[-1].startswith("Safe to close: "), done.stdout
    above = lines[:-1]
    sizes = [line for line in above if line.startswith("Size: ")]
    readers = [line for line in above if line.startswith("Reader: ")]
    assert above == [*sizes, *readers] and len(sizes) <= 1 and len(readers) <= 1, (
        done.stdout
    )
    if not sizes:
        return None
    full = sizes[0].endswith(_OWED)
    line = sizes[0].removesuffix(_OWED)
    assert full == (
        line.startswith("Size: could not measure: ") or line.endswith(_SIZE_NOTE)
    ), sizes[0]
    return line


@pytest.mark.parametrize(("total", "files"), [(299, 1), (300, 1), (299, 12), (300, 12)])
def test_tc02_the_size_line_comes_from_300_lines_whatever_the_number_of_files(
    tmp_path: Path, total: int, files: int
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    each, rest = divmod(total, files)
    for number in range(files):
        _lines(root, f"src/m{number:02}.py", each + (rest if number == 0 else 0))
    _commit_all(root)
    base = _head(root, "origin/main")
    top = each + rest
    expected = (
        f"Size: {total} lines outside tests since {base[:8]}, {top} of them in src/m00.py: "
        f"{_SIZE_NOTE}"
        if total >= 300
        else None
    )
    assert _size_line(_finished(root)) == expected


def test_tc03_only_text_tools_in_test_folders_and_new_files_count(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "docs/guide.md", 10)  # a text file: counts
    _lines(root, "tests/test_thing.py", 100)  # a test
    _lines(root, "tests/fixtures/sample.json", 100)  # a test's data
    _lines(root, "pkg/__snapshots__/view.txt", 100)  # a test's data
    _lines(root, "web/button.spec.ts", 100)  # a test
    _lines(root, "tests/run.sh", 20)  # a tool in the test folder: counts
    _lines(root, "CHANGELOG.md", 100)
    _lines(root, "uv.lock", 100)
    _lines(root, ".ai/notes.md", 100)
    pyproject = root / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace('"1.0.0"', '"1.0.1"'),
        encoding="utf-8",
        newline="\n",
    )  # only the version line: not counted
    _commit_all(root)
    _lines(root, "src/new.py", 7)  # a new file not yet added: counts
    base = _head(root, "origin/main")
    line = _size_line(_finished(root, "--base", "origin/main"))
    assert (
        line == f"Size: 37 lines outside tests, measured from {base[:8]}, given by hand"
    )


def test_tc03_a_changed_setting_beside_the_version_counts(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    pyproject = root / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace('"demo"', '"demo-two"'),
        encoding="utf-8",
        newline="\n",
    )
    _commit_all(root)
    base = _head(root, "origin/main")
    line = _size_line(_finished(root, "--base", "origin/main"))
    assert (
        line == f"Size: 2 lines outside tests, measured from {base[:8]}, given by hand"
    )


@pytest.mark.parametrize(
    ("odd", "count"),
    [(b"\r\r\n", 1), (b"\n\x0c\n", 2)],
    ids=["doubled CR", "form feed"],
)
def test_tc03_a_setting_with_an_odd_line_end_is_counted_and_the_close_line_stays(
    tmp_path: Path, odd: bytes, count: int
) -> None:
    """A line end that Python's `splitlines` cuts and git does not leaves an empty piece, which
    once ended the script with no closing line."""
    root = _seeded_origin(tmp_path, "repo")
    (root / "settings.json").write_bytes(b'{"name": "demo"}' + odd)
    _commit_all(root)
    done = _finished(root, "--base", "origin/main")
    assert done.returncode == 0, done.stderr
    assert (_size_line(done) or "").startswith(f"Size: {count} lines outside tests")
    assert done.stdout.splitlines()[-1].startswith("Safe to close:")


def test_tc07_a_spec_or_requirements_takes_the_size_line_away(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 312)
    _commit_all(root)
    base = _head(root, "origin/main")
    assert _size_line(_finished(root)) == (
        f"Size: 312 lines outside tests since {base[:8]}, 312 of them in src/a.py: {_SIZE_NOTE}"
    )
    for name in ("spec.md", "requirements.md"):
        spec = root / ".specs" / _SLUG / name
        spec.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text("# Spec\n", encoding="utf-8")
        assert _size_line(_finished(root, "--base", "origin/main")) is None, name
        spec.unlink()


def test_tc07_lines_of_others_on_the_branch_are_counted_and_named(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 300)
    _commit_all(root, "somebody else's work")
    _lines(root, "src/a.py", 2, start=300)
    base = _head(root, "origin/main")
    assert _size_line(_finished(root)) == (
        f"Size: 302 lines outside tests since {base[:8]}, 302 of them in src/a.py: {_SIZE_NOTE}"
    )


def _two_repositories(tmp_path: Path, each: int) -> Path:
    for name in ("alpha", "beta"):
        root = _seeded_origin(tmp_path, name)
        _lines(root, "src/a.py", each)
        _commit_all(root)
    return tmp_path


def _both(folder: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return _run(
        folder,
        "--repo",
        "alpha",
        "--paths",
        "src",
        "--repo",
        "beta",
        "--paths",
        "src",
        "--finished",
        *extra,
    )


def test_tc07_tc37_two_repositories_are_added_up(tmp_path: Path) -> None:
    folder = _two_repositories(tmp_path, 160)
    assert _size_line(_both(folder)) == (
        f"Size: 320 lines outside tests in 2 repositories, 160 of them in alpha/src/a.py: {_SIZE_NOTE}"
    )


def test_tc37_two_small_parts_print_no_size(tmp_path: Path) -> None:
    folder = _two_repositories(tmp_path, 60)
    assert _size_line(_both(folder)) is None


def test_tc37_each_base_belongs_to_the_repository_before_it(tmp_path: Path) -> None:
    folder = _two_repositories(tmp_path, 60)
    _lines(folder / "beta", "src/a.py", 40, start=60)
    _commit_all(folder / "beta")
    done = _run(
        folder,
        "--repo",
        "alpha",
        "--paths",
        "src",
        "--repo",
        "beta",
        "--paths",
        "src",
        "--base",
        "HEAD~1",
        "--finished",
    )
    # alpha from where it left main (60), beta from its own base by hand (40).
    assert _size_line(done) == (
        "Size: 100 lines outside tests, measured in 2 repositories, given by hand"
    )


def test_tc37_one_repository_that_cannot_be_measured_makes_the_task_so(
    tmp_path: Path,
) -> None:
    folder = _two_repositories(tmp_path, 60)
    _git(folder / "beta", "remote", "set-head", "origin", "--delete")
    assert _size_line(_both(folder)) == (
        "Size: could not measure: beta: the default branch of origin is not known; "
        "give --base <commit before the work>"
    )


def test_tc09_no_change_is_no_size(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    assert _size_line(_finished(root)) == (
        "Size: could not measure: no change against origin/main; "
        "give --base <commit before the work>"
    )


def test_tc09_tc10_no_default_branch_and_no_guess(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 312)
    _commit_all(root)
    _git(root, "config", "remote.origin.followRemoteHEAD", "never")
    _git(root, "remote", "set-head", "origin", "--delete")
    assert _size_line(_finished(root)) == (
        "Size: could not measure: the default branch of origin is not known; "
        "give --base <commit before the work>"
    )
    assert _size_line(_finished(root, "--base", "nope")) == (
        "Size: could not measure: git knows no commit nope"
    )
    base = _head(root, "HEAD~1")
    assert _size_line(_finished(root, "--base", base)) == (
        f"Size: 312 lines outside tests since {base[:8]}, given by hand, 312 of them in "
        f"src/a.py: {_SIZE_NOTE}"
    )


def test_tc09_a_group_that_is_no_repository_cannot_be_measured(tmp_path: Path) -> None:
    folder = _two_repositories(tmp_path, 10)
    (folder / "plain").mkdir()
    (folder / "plain" / "x.py").write_text("x = 1\n", encoding="utf-8")
    done = _run(
        folder,
        "--repo",
        "alpha",
        "--paths",
        "src",
        "--repo",
        "plain",
        "--paths",
        "x.py",
        "--finished",
    )
    line = _size_line(done)
    assert line is not None and line.startswith("Size: could not measure: plain: "), (
        line
    )


_LINKS = pytest.mark.skipif(
    sys.platform == "win32", reason="links need rights on Windows"
)


@_LINKS
def test_a_new_link_counts_one_line_as_git_counts_it(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 10)
    _commit_all(root)
    (root / "src" / "folder").symlink_to(tmp_path, target_is_directory=True)
    (root / "src" / "nowhere").symlink_to(tmp_path / "nothing-here")
    base = _head(root, "origin/main")
    assert _size_line(_finished(root, "--base", "origin/main")) == (
        f"Size: 12 lines outside tests, measured from {base[:8]}, given by hand"
    )


@_NOT_ROOT
def test_a_new_file_that_cannot_be_read_cannot_be_measured(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/locked.py", 5)
    locked = root / "src" / "locked.py"
    locked.chmod(0)
    try:
        line = _size_line(_finished(root))
    finally:
        locked.chmod(0o600)
    assert line == (
        "Size: could not measure: src/locked.py cannot be read: Permission denied"
    )


def _cloned_inside(tmp_path: Path, folder: Path, lines: int) -> Path:
    """A clone of a seeded origin made at `folder`, on the branch `work`, with `lines` lines committed
    in `src/a.py`."""
    _seeded_origin(tmp_path, "nest")
    folder.parent.mkdir(parents=True, exist_ok=True)
    _git(tmp_path, "clone", "-q", str(tmp_path / "nest-origin.git"), str(folder))
    _git(folder, "config", "user.name", "fixture")
    _git(folder, "config", "user.email", "fixture@example.invalid")
    _git(folder, "switch", "-q", "-c", "work")
    _lines(folder, "src/a.py", lines)
    _commit_all(folder)
    return folder


def test_a_repository_below_a_task_folder_is_measured_on_its_own(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 20)
    _commit_all(root)
    _cloned_inside(tmp_path, root / "src" / "nest", 300)
    done = _run(root, "--paths", "src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: 320 lines outside tests in 2 repositories, 300 of them in "
        f"src/nest/src/a.py: {_SIZE_NOTE}"
    )
    # Its own lines alone, with no change of the top repository in the task path, are measured too.
    _git(root, "reset", "-q", "--hard", "origin/main")
    done = _run(root, "--paths", "src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: 300 lines outside tests in 2 repositories, 300 of them in "
        f"src/nest/src/a.py: {_SIZE_NOTE}"
    )


def test_a_repository_below_a_group_is_measured_on_its_own(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 20)
    _commit_all(root)
    _cloned_inside(tmp_path, root / "src" / "nest", 300)
    done = _run(
        tmp_path, "--repo", "repo", "--paths", "src", "--no-fetch", "--finished"
    )
    assert _size_line(done) == (
        "Size: 320 lines outside tests in 2 repositories, 300 of them in "
        f"repo/src/nest/src/a.py: {_SIZE_NOTE}"
    )


def test_the_lines_of_a_submodule_are_counted_not_its_pointer(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _seeded_origin(tmp_path, "nest")
    _git(
        root,
        "-c",
        "protocol.file.allow=always",
        "submodule",
        "add",
        "-q",
        str(tmp_path / "nest-origin.git"),
        "svc",
    )
    _commit_all(root, "submodule")
    svc = root / "svc"
    _git(svc, "config", "user.name", "fixture")
    _git(svc, "config", "user.email", "fixture@example.invalid")
    _lines(svc, "src/a.py", 400)
    _commit_all(svc)
    base = _head(svc, "origin/main")
    done = _run(root, "--paths", "svc", "--no-fetch", "--finished")
    assert _size_line(done) == (
        f"Size: 400 lines outside tests since {base[:8]}, 400 of them in svc/src/a.py: "
        f"{_SIZE_NOTE}"
    )


def test_a_repository_deeper_in_a_task_folder_cannot_be_measured(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 20)
    _commit_all(root)
    deep = root / "src" / "deep" / "nest"
    deep.mkdir(parents=True)
    _git(deep, "init", "-q")
    _lines(deep, "b.py", 400)
    done = _run(root, "--paths", "src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: could not measure: src/deep/nest is another repository: give it its own --repo"
    )


def test_a_submodule_deeper_in_a_task_folder_cannot_be_measured(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _seeded_origin(tmp_path, "nest")
    _git(
        root,
        "-c",
        "protocol.file.allow=always",
        "submodule",
        "add",
        "-q",
        str(tmp_path / "nest-origin.git"),
        "src/deep/svc",
    )
    _lines(root, "src/a.py", 20)
    _commit_all(root, "submodule")
    svc = root / "src" / "deep" / "svc"
    _git(svc, "config", "user.name", "fixture")
    _git(svc, "config", "user.email", "fixture@example.invalid")
    _lines(svc, "src/a.py", 400)
    _commit_all(svc)
    done = _run(root, "--paths", "src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: could not measure: src/deep/svc is another repository: give it its own --repo"
    )


def test_an_ignored_repository_deeper_in_a_task_folder_cannot_be_measured(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    (root / ".gitignore").write_text("src/x/\n", encoding="utf-8", newline="\n")
    _lines(root, "src/a.py", 20)
    _commit_all(root)
    _cloned_inside(tmp_path, root / "src" / "x" / "two", 400)
    done = _run(root, "--paths", "src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: could not measure: src/x/two is another repository: give it its own --repo"
    )


def test_a_repository_given_its_own_group_is_counted_once(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 20)
    _commit_all(root)
    _cloned_inside(tmp_path, root / "src" / "deep" / "nest", 300)
    # The advice for a repository deeper in a task folder: give it its own --repo.
    done = _run(
        tmp_path,
        "--repo",
        "repo",
        "--paths",
        "src",
        "--repo",
        "repo/src/deep/nest",
        "--paths",
        ".",
        "--no-fetch",
        "--finished",
    )
    assert _size_line(done) == (
        f"Size: 320 lines outside tests in 2 repositories, 300 of them in nest/src/a.py: "
        f"{_SIZE_NOTE}"
    )
    # A repository directly in a task folder, which the group above it measures, given as a group too.
    done = _run(
        tmp_path,
        "--repo",
        "repo",
        "--paths",
        "src/deep",
        "--repo",
        "repo/src/deep/nest",
        "--paths",
        ".",
        "--no-fetch",
        "--finished",
    )
    assert _size_line(done) == (
        f"Size: 300 lines outside tests in 2 repositories, 300 of them in nest/src/a.py: "
        f"{_SIZE_NOTE}"
    )


def test_tc34_the_start_record_moves_the_base_back_to_work_already_on_main(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _git(root, "switch", "-q", "main")
    started = _head(root)
    _weight_start(root)
    _lines(root, "src/a.py", 290)
    _commit_all(root)
    _git(root, "push", "-q", "origin", "main")
    _git(root, "switch", "-q", "-c", "next")
    _lines(root, "src/a.py", 15, start=290)
    _commit_all(root)
    assert _size_line(_finished(root)) == (
        f"Size: 305 lines outside tests since {started[:8]}, 305 of them in src/a.py: "
        f"{_SIZE_NOTE}"
    )


def test_the_users_diff_colours_do_not_enter_the_count(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _git(root, "config", "color.ui", "always")
    pyproject = root / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace('"1.0.0"', '"1.0.1"'),
        encoding="utf-8",
        newline="\n",
    )
    _lines(root, "src/a.py", 5)
    _commit_all(root)
    base = _head(root, "origin/main")
    assert _size_line(_finished(root, "--base", "origin/main")) == (
        f"Size: 5 lines outside tests, measured from {base[:8]}, given by hand"
    )


def _weight_start(root: Path, *extra: str) -> None:
    script = _SCRIPT.with_name("review_weight.py")
    done = subprocess.run(
        [sys.executable, "-B", str(script), "start", "--slug", _SLUG, *extra],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)


def test_tc34_work_committed_before_the_start_counts(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 290)
    _commit_all(root)
    _weight_start(root)
    _lines(root, "src/a.py", 15, start=290)
    _commit_all(root)
    base = _head(root, "origin/main")
    expected = f"Size: 305 lines outside tests since {base[:8]}, 305 of them in src/a.py: {_SIZE_NOTE}"
    assert _size_line(_finished(root)) == expected
    # main moves on and is merged into the branch: still the task's 305 lines.
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", "repo-origin.git", "other")
    _git(other, "config", "user.name", "fixture")
    _git(other, "config", "user.email", "fixture@example.invalid")
    _lines(other, "lib/b.py", 50)
    _commit_all(other, "other work on main")
    _git(other, "push", "-q", "origin", "main")
    _git(root, "fetch", "-q", "origin")
    _git(root, "merge", "-q", "--no-edit", "origin/main")
    moved = _head(root, "origin/main")
    assert _size_line(_finished(root)) == expected.replace(base[:8], moved[:8])


def test_tc34_work_already_on_the_default_branch_needs_a_base_by_hand(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    before = _head(root)
    _git(root, "switch", "-q", "main")
    _lines(root, "src/a.py", 290)
    _commit_all(root)
    _git(root, "push", "-q", "origin", "main")
    _git(root, "switch", "-q", "-c", "next")
    _weight_start(root)
    _lines(root, "src/a.py", 15, start=290)
    _commit_all(root)
    assert _size_line(_finished(root)) is None  # 15 lines
    assert _size_line(_finished(root, "--base", before)) == (
        f"Size: 305 lines outside tests since {before[:8]}, given by hand, 305 of them in "
        f"src/a.py: {_SIZE_NOTE}"
    )


@pytest.mark.parametrize(
    "flags",
    [
        ("--paths", "src", "--base", "HEAD", "--base", "HEAD"),
        ("--base", "HEAD", "--repo", "alpha", "--paths", "src"),
        ("--repo", "alpha", "--paths", "src", "--base", "HEAD", "--base", "HEAD"),
    ],
)
def test_a_base_given_twice_or_before_the_groups_is_refused(
    tmp_path: Path, flags: tuple[str, ...]
) -> None:
    folder = _two_repositories(tmp_path, 1)
    done = _run(
        folder / "alpha" if flags[0] == "--paths" else folder, *flags, "--finished"
    )
    assert (done.returncode, done.stdout) == (2, ""), done


def _push_to_main(root: Path) -> None:
    """The branch's commits reach the default branch, as a merge that was pushed does."""
    _git(root, "push", "-q", "origin", "HEAD:main")
    _git(root, "fetch", "-q", "origin")


def test_a_start_record_in_the_kit_project_moves_the_base_back(tmp_path: Path) -> None:
    # A listed service with no `.ai/` keeps its record in the team project (effort-weights.md § 3).
    team = tmp_path / "team"
    (team / ".ai").mkdir(parents=True)
    svc = _seeded_origin(team, "svc")
    _git(svc, "switch", "-q", "main")
    started = _head(svc)
    record = team / ".ai" / "tmp" / "review-starts" / f"{_SLUG}.json"
    _weight_start(svc, "--record", str(record))
    _lines(svc, "src/a.py", 290)
    _commit_all(svc)
    _git(svc, "push", "-q", "origin", "main")
    _git(svc, "switch", "-q", "-c", "next")
    _lines(svc, "src/a.py", 15, start=290)
    _commit_all(svc)
    done = _run(team, "--repo", "svc", "--paths", "src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        f"Size: 305 lines outside tests since {started[:8]}, 305 of them in src/a.py: "
        f"{_SIZE_NOTE}"
    )


def test_a_start_record_of_another_group_moves_the_base_back(tmp_path: Path) -> None:
    # `start --repo beta` in alpha writes the record in alpha's main checkout.
    alpha = _seeded_origin(tmp_path, "alpha")
    beta = _seeded_origin(tmp_path, "beta")
    _git(beta, "switch", "-q", "main")
    _weight_start(alpha, "--repo", str(beta))
    _lines(beta, "src/a.py", 290)
    _commit_all(beta)
    _git(beta, "push", "-q", "origin", "main")
    _git(beta, "switch", "-q", "-c", "next")
    _lines(beta, "src/a.py", 15, start=290)
    _commit_all(beta)
    _lines(alpha, "src/a.py", 10)
    _commit_all(alpha)
    assert _size_line(_both(tmp_path, "--no-fetch")) == (
        f"Size: 315 lines outside tests in 2 repositories, 305 of them in beta/src/a.py: {_SIZE_NOTE}"
    )


def test_a_start_record_that_cannot_be_read_cannot_be_measured(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 10)
    _commit_all(root)
    record = root / ".ai" / "tmp" / "review-starts" / f"{_SLUG}.json"
    record.parent.mkdir(parents=True)
    record.write_text("{not json", encoding="utf-8")
    line = _size_line(_finished(root))
    assert line is not None and line.startswith(
        f"Size: could not measure: the record {record.resolve()} cannot be read"
    ), line


def test_only_tests_or_uncounted_files_are_no_size(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 400)
    _commit_all(root)
    _push_to_main(root)  # the work is merged; its lessons stay uncommitted, by design
    _lines(root, f".ai/learnings/{_SLUG}.md", 3)
    only = (
        "Size: could not measure: only tests or uncounted files changed against origin/main; "
        "give --base <commit before the work>"
    )
    assert _size_line(_finished(root)) == only
    _lines(root, "tests/test_a.py", 50)
    assert _size_line(_finished(root)) == only
    # A group is given its task paths without the lessons, as one repository is.
    done = _run(
        tmp_path,
        "--repo",
        "repo",
        "--paths",
        "src",
        ".ai/learnings.md",
        f".ai/learnings/{_SLUG}.md",
        "--no-fetch",
        "--finished",
    )
    assert _size_line(done) == (
        "Size: could not measure: no change against origin/main; "
        "give --base <commit before the work>"
    )


def test_a_base_reaches_the_one_repository_below_the_task_paths(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    (root / ".gitignore").write_text("svc/\ntwo/\n", encoding="utf-8", newline="\n")
    _commit_all(root)
    svc = _cloned_inside(tmp_path, root / "svc", 400)
    first = _head(svc, "origin/main")
    _push_to_main(svc)
    _lines(svc, "src/a.py", 6, start=400)
    _commit_all(svc)
    done = _run(root, "--base", first, "--paths", "svc/src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        f"Size: 406 lines outside tests since {first[:8]}, given by hand, 406 of them in "
        f"svc/src/a.py: {_SIZE_NOTE}"
    )
    done = _run(
        root, "--base", "nosuch", "--paths", "svc/src", "--no-fetch", "--finished"
    )
    assert (
        _size_line(done) == "Size: could not measure: svc: git knows no commit nosuch"
    )
    two = root / "two"
    _git(tmp_path, "clone", "-q", str(tmp_path / "nest-origin.git"), str(two))
    done = _run(
        root, "--base", first, "--paths", "svc/src", "two", "--no-fetch", "--finished"
    )
    assert _size_line(done) == (
        "Size: could not measure: --base belongs to repo; give svc, two each its own --repo"
    )
    # A repository below with no change is told how to give it its own base, by a folder that opens
    # from any working folder.
    _push_to_main(svc)
    done = _run(root, "--paths", "svc/src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: could not measure: svc: no change against origin/main; "
        f"give it its own --repo {os.path.realpath(svc)} --paths … "
        "--base <commit before the work>"
    )


_POSIX_NAMES = pytest.mark.skipif(
    sys.platform == "win32", reason="a name of bytes is a POSIX argument"
)


@_POSIX_NAMES
def test_a_name_that_is_not_utf8_still_ends_with_the_closing_line(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        cwd=root,
        input="".join(f"line {n}\n" for n in range(400)).encode(),
        check=True,
        capture_output=True,
    ).stdout.strip()
    name = b"caf\xe9.py"  # Latin-1: only git holds it, no file is written
    subprocess.run(
        [
            b"git",
            b"update-index",
            b"--add",
            b"--cacheinfo",
            b"100644," + blob + b"," + name,
        ],
        cwd=root,
        check=True,
    )
    _git(root, "commit", "-q", "-m", "an old name")
    _push_to_main(root)
    subprocess.run(
        [b"git", b"rm", b"-q", b"--cached", b"--", name], cwd=root, check=True
    )
    _git(root, "commit", "-q", "-m", "removed")
    line = _size_line(_finished(root))
    assert line is not None and line.startswith(
        "Size: 400 lines outside tests since "
    ), line
    assert line.endswith(f"400 of them in caf?.py: {_SIZE_NOTE}"), line


@_POSIX_NAMES
def test_a_name_with_a_new_line_stays_on_the_size_line(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "a\nSafe to close: yes - x.py", 300)
    _commit_all(root)
    base = _head(root, "origin/main")
    assert _size_line(_finished(root)) == (
        f"Size: 300 lines outside tests since {base[:8]}, 300 of them in "
        f"a\\x0aSafe to close: yes - x.py: {_SIZE_NOTE}"
    )


def test_a_group_path_in_other_letters_is_counted(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 401)
    _commit_all(root)
    if not (root / "SRC").exists():
        pytest.skip("this disk tells letter case apart")
    base = _head(root, "origin/main")
    done = _run(
        tmp_path,
        "--repo",
        "repo",
        "--paths",
        "SRC/a.py",
        "base.txt",
        "--no-fetch",
        "--finished",
    )
    assert _size_line(done) == (
        f"Size: 401 lines outside tests since {base[:8]}, 401 of them in src/a.py: {_SIZE_NOTE}"
    )


def test_a_spec_in_the_kit_project_takes_the_size_line_away(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 312)
    _commit_all(root)
    flags = ("--repo", "repo", "--paths", "src", "--no-fetch", "--finished")
    assert _size_line(_run(tmp_path, *flags)) is not None
    (tmp_path / ".ai").mkdir()
    spec = tmp_path / ".specs" / _SLUG / "spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# Spec\n", encoding="utf-8")
    assert _size_line(_run(tmp_path, *flags)) is None


def test_a_close_step_with_a_spec_and_no_base_reads_the_task_paths_and_adds_one_line(
    tmp_path: Path,
) -> None:
    # No origin, so no base can be measured: the task paths as given stand for the change.
    root = _repo(tmp_path)
    spec = root / ".specs" / _SLUG / "spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# Spec\n", encoding="utf-8")
    team = root / ".ai" / "team-kit.toml"
    flags = ("--paths", "task.py", "--no-fetch", "--finished")
    team.write_text("[settings]\n", encoding="utf-8", newline="\n")
    _commit_all(root)
    before = _run(root, *flags)
    team.write_text(
        '[settings]\n\n[[settings.close-steps]]\nwhen = ["task.py"]\ndo = "Check it."\n',
        encoding="utf-8",
        newline="\n",
    )
    _commit_all(root)
    after = _run(root, *flags)
    assert (before.returncode, after.returncode) == (0, 0), after.stderr
    assert after.stdout.splitlines() == [
        "Project step (task.py): Check it. Say what came of it.",
        *before.stdout.splitlines(),
    ]


@_NOT_ROOT
def test_a_folder_that_cannot_be_listed_in_a_task_folder_cannot_be_measured(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 10)
    _commit_all(root)
    _lines(root, "src/closed/new.py", 400)
    closed = root / "src" / "closed"
    closed.chmod(0)
    try:
        done = _run(root, "--paths", "src", "--no-fetch", "--finished")
    finally:
        closed.chmod(0o700)
    # A base does not help there; narrower task paths do, and the line says so.
    assert _size_line(done) == (
        "Size: could not measure: src: 1 folder(s) in it cannot be listed; "
        "give --paths that leave it out"
    )


def test_one_repository_in_two_groups_is_counted_once(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 300)
    _commit_all(root)
    base = _head(root, "origin/main")
    groups = (
        "--repo",
        "repo",
        "--paths",
        "src",
        "--repo",
        "repo",
        "--paths",
        "src/a.py",
    )
    assert _size_line(_run(tmp_path, *groups, "--no-fetch", "--finished")) == (
        f"Size: 300 lines outside tests since {base[:8]}, 300 of them in src/a.py: {_SIZE_NOTE}"
    )
    done = _run(
        tmp_path,
        *groups[:4],
        "--base",
        "HEAD",
        *groups[4:],
        "--base",
        base,
        "--no-fetch",
        "--finished",
    )
    assert _size_line(done) == (
        "Size: could not measure: repo is given twice with two --base: give it once"
    )


def test_a_renamed_file_counts_its_old_and_new_lines(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 200)
    _commit_all(root)
    _push_to_main(root)
    base = _head(root)
    _git(root, "mv", "src/a.py", "src/b.py")
    _commit_all(root, "renamed")
    assert _size_line(_finished(root)) == (
        f"Size: 400 lines outside tests since {base[:8]}, 200 of them in src/a.py: {_SIZE_NOTE}"
    )


def test_others_work_on_the_default_branch_after_the_branch_left_it_is_not_counted(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    left = _head(root, "origin/main")
    _lines(root, "src/a.py", 300)
    _commit_all(root)
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", "repo-origin.git", "other")
    _git(other, "config", "user.name", "fixture")
    _git(other, "config", "user.email", "fixture@example.invalid")
    _lines(other, "lib/b.py", 300)
    _commit_all(other, "other work on main")
    _git(other, "push", "-q", "origin", "main")
    _git(root, "fetch", "-q", "origin")
    assert _size_line(_finished(root)) == (
        f"Size: 300 lines outside tests since {left[:8]}, 300 of them in src/a.py: {_SIZE_NOTE}"
    )


def test_a_task_path_with_a_pattern_character_is_that_file_alone(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/[a].py", 300)
    _lines(root, "src/a.py", 50)
    _commit_all(root)
    base = _head(root, "origin/main")
    done = _run(root, "--paths", "src/[a].py", "--no-fetch", "--finished")
    assert _size_line(done) == (
        f"Size: 300 lines outside tests since {base[:8]}, 300 of them in src/[a].py: {_SIZE_NOTE}"
    )


def test_a_spec_in_the_second_repository_takes_the_size_line_away(
    tmp_path: Path,
) -> None:
    folder = _two_repositories(tmp_path, 160)
    assert _size_line(_both(folder)) is not None
    spec = folder / "beta" / ".specs" / _SLUG / "spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# Spec\n", encoding="utf-8")
    assert _size_line(_both(folder)) is None


# --- the size place by place: the table of the `Size:` line in effort-weights.md section 3 --------
# Each test names its row of that table. A place is one repository the size measures.


def _team_and_service(tmp_path: Path, lines: int = 401) -> tuple[Path, Path]:
    """A team project and a service beside it, the service with `lines` code lines committed."""
    team = _seeded_origin(tmp_path, "team")
    svc = _seeded_origin(tmp_path, "svc")
    _lines(svc, "src/a.py", lines)
    _commit_all(svc)
    return team, svc


_TEAM_DOCUMENTS = ("tasks/FEATURE-x.md", ".ai/handoffs/2026-12-28-x.md", "CHANGELOG.md")


def _service_close(folder: Path, *team: str) -> subprocess.CompletedProcess[str]:
    return _run(
        folder,
        "--repo",
        "team",
        *team,
        "--repo",
        "svc",
        "--paths",
        "src",
        "--no-fetch",
        "--finished",
    )


def test_row1_row3_a_team_close_with_documents_only_gives_the_services_lines(
    tmp_path: Path,
) -> None:
    """A group where only task documents, hand-offs, a changelog or lessons
    changed made the service's known lines "could not measure", and `--base` did not help."""
    team, _ = _team_and_service(tmp_path)
    lessons_file = f".ai/learnings/{_SLUG}.md"
    for name in (*_TEAM_DOCUMENTS, lessons_file):
        _lines(team, name, 3)
    known = (
        "Size: 401 lines outside tests in 2 repositories, 401 of them in svc/src/a.py: "
        f"{_SIZE_NOTE}"
    )
    # Row 1: task paths that name only uncounted files, uncommitted.
    named = ("--paths", *_TEAM_DOCUMENTS, lessons_file)
    assert _size_line(_service_close(tmp_path, *named)) == known
    # Row 1: a group with only a lessons path has no task path left, and counts 0.
    assert _size_line(_service_close(tmp_path, "--paths", lessons_file)) == known
    # Row 1 with a base by hand: 0 lines in the sum, and the line says so.
    by_hand = (
        "Size: 401 lines outside tests in 2 repositories, given by hand, 401 of them in "
        f"svc/src/a.py: {_SIZE_NOTE}"
    )
    assert _size_line(_service_close(tmp_path, *named, "--base", "HEAD")) == by_hand
    # Row 3: given as a folder, the documents committed since the base.
    _commit_all(team)
    assert _size_line(_service_close(tmp_path, "--paths", ".")) == known


def test_row1_a_task_folder_that_never_counts_gives_the_services_lines(
    tmp_path: Path,
) -> None:
    """A folder all of whose files never count, named as a task path with its files uncommitted,
    is row 1 as its files are: 0 lines, and the service's lines stand."""
    team, _ = _team_and_service(tmp_path)
    _lines(team, "tasks/FEATURE-x.md", 3)
    assert _size_line(_service_close(tmp_path, "--paths", "tasks")) == (
        "Size: 401 lines outside tests in 2 repositories, 401 of them in svc/src/a.py: "
        f"{_SIZE_NOTE}"
    )


def test_row5_a_team_folder_git_does_not_see_is_said_with_a_base_too_and_its_names_measure_it(
    tmp_path: Path,
) -> None:
    """A group in row 5 is said with a `--base` too: nothing differs from that base, so it is not
    the commit before the work. Naming the files puts the group in row 1, 0 lines."""
    team, _ = _team_and_service(tmp_path)
    exclude = team / ".git" / "info" / "exclude"
    exclude.write_text(".ai/tmp/\ntasks/\n.ai/handoffs/\n", encoding="utf-8")
    _lines(team, "tasks/FEATURE-x.md", 3)
    _lines(team, ".ai/handoffs/2026-12-28-x.md", 3)
    # Row 5, said: given as `.`, the folder may hold code, and git sees nothing in it.
    assert _size_line(_service_close(tmp_path, "--paths", ".")) == (
        "Size: could not measure: team: no change against origin/main; "
        "give --base <commit before the work>"
    )
    assert _size_line(_service_close(tmp_path, "--paths", ".", "--base", "HEAD")) == (
        f"Size: could not measure: team: nothing differs from {_head(team)[:8]}: "
        "give an earlier commit, or leave out what the task did not change"
    )
    named = _service_close(tmp_path, "--paths", "tasks", ".ai/handoffs")
    assert _size_line(named) == (
        "Size: 401 lines outside tests in 2 repositories, 401 of them in "
        f"svc/src/a.py: {_SIZE_NOTE}"
    )


def test_row1_task_paths_that_never_count_are_0_lines_in_one_repository(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    base = _head(root, "origin/main")
    _lines(root, f".specs/{_SLUG}/notes.md", 40)
    _lines(root, "tasks/FEATURE-x.md", 10)
    _commit_all(root)
    flags = ("--no-fetch", "--finished")
    documents = ("--paths", f".specs/{_SLUG}", "tasks/FEATURE-x.md")
    assert _size_line(_run(root, *documents, *flags)) is None
    lessons = ("--paths", f".ai/learnings/{_SLUG}.md")
    assert _size_line(_run(root, *lessons, *flags)) is None
    assert _size_line(_run(root, *documents, "--base", base, *flags)) == (
        f"Size: 0 lines outside tests, measured from {base[:8]}, given by hand"
    )


def test_rows3_and_4_with_a_base_are_0_lines_and_row5_says_nothing_differs(
    tmp_path: Path,
) -> None:
    """Tests alone, with the right base given, are measured and are 0. Nothing at all differing from
    a base by hand is a wrong base, which cannot be measured, not 0 lines."""
    root = _seeded_origin(tmp_path, "repo")
    base = _head(root, "origin/main")
    measured = f"Size: 0 lines outside tests, measured from {base[:8]}, given by hand"
    # Row 5: no change.
    assert _size_line(_finished(root, "--base", base)) == (
        f"Size: could not measure: nothing differs from {base[:8]}: "
        "give an earlier commit, or leave out what the task did not change"
    )
    # Row 4: a test changed and not committed.
    _lines(root, "tests/test_a.py", 50)
    assert _size_line(_finished(root)) == (
        "Size: could not measure: only tests or uncounted files changed against origin/main; "
        "give --base <commit before the work>"
    )
    assert _size_line(_finished(root, "--base", base)) == measured
    # Row 3: committed since the base, so the base is the task's: 0 lines, nothing printed.
    _commit_all(root)
    assert _size_line(_finished(root)) is None
    assert _size_line(_finished(root, "--base", base)) == measured


def _merged_service_inside(tmp_path: Path) -> tuple[Path, Path]:
    """A repository with 3 own lines committed, and a service cloned inside it whose 400 lines are
    already on the service's default branch."""
    root = _seeded_origin(tmp_path, "repo")
    (root / ".gitignore").write_text("svc/\n", encoding="utf-8", newline="\n")
    _lines(root, "README.md", 3)
    _commit_all(root)
    svc = _cloned_inside(tmp_path, root / "svc", 400)
    _push_to_main(svc)
    return root, svc


def test_row5_a_repository_a_task_path_names_is_said_beside_own_paths(
    tmp_path: Path,
) -> None:
    """Own paths and a repository below in one call left the merged 400 lines
    of the repository below unmeasured and unsaid ("3 lines ... measured in 2 repositories")."""
    root, svc = _merged_service_inside(tmp_path)
    base = _head(root, "origin/main")
    said = (
        "Size: could not measure: svc: no change against origin/main; "
        f"give it its own --repo {os.path.realpath(svc)} --paths … "
        "--base <commit before the work>"
    )
    mixed = ("--paths", "README.md", "svc/src", "--no-fetch", "--finished")
    assert _size_line(_run(root, *mixed)) == said
    assert _size_line(_run(root, "--base", base, *mixed)) == said
    # The same as groups: the service given its own --repo inside the other group's task folder.
    done = _run(
        tmp_path,
        "--repo",
        "repo",
        "--paths",
        ".",
        "--repo",
        "repo/svc",
        "--paths",
        "src",
        "--no-fetch",
        "--finished",
    )
    assert _size_line(done) == (
        "Size: could not measure: svc: no change against origin/main; "
        "give --base <commit before the work>"
    )


def test_row5_a_repository_merely_found_in_a_task_folder_stays_quiet(
    tmp_path: Path,
) -> None:
    root, _ = _merged_service_inside(tmp_path)
    base = _head(root, "origin/main")
    done = _run(root, "--base", base, "--paths", ".", "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: 4 lines outside tests, measured in 2 repositories, given by hand"
    )


def test_a_repository_named_in_a_task_folder_with_lines_keeps_its_top_quiet(
    tmp_path: Path,
) -> None:
    """`--paths . svc/src`: the service stands directly in the top's task folder `.` and has
    counted lines, so the top's "no change" is quiet and the service's lines stand."""
    root = _seeded_origin(tmp_path, "repo")
    (root / ".gitignore").write_text("svc/\n", encoding="utf-8", newline="\n")
    _commit_all(root)
    _push_to_main(root)
    _cloned_inside(tmp_path, root / "svc", 401)
    done = _run(root, "--paths", ".", "svc/src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: 401 lines outside tests in 2 repositories, 401 of them in svc/src/a.py: "
        f"{_SIZE_NOTE}"
    )


def test_row6_a_start_record_without_this_worktree_cannot_be_measured(
    tmp_path: Path,
) -> None:
    """A start record that holds this repository but not this worktree, one
    added since the start, was dropped in silence, and the work already merged was not counted."""
    root = _seeded_origin(tmp_path, "repo")
    _git(root, "switch", "-q", "main")
    started = _head(root)
    _weight_start(root)
    _lines(root, "src/a.py", 500)
    _commit_all(root)
    _git(root, "push", "-q", "origin", "main")
    part = tmp_path / "part-two"
    _git(root, "worktree", "add", "-q", "-b", "part-two", str(part))
    _lines(part, "src/a.py", 10, start=500)
    _commit_all(part)
    starts = Path(os.path.realpath(root)) / ".ai" / "tmp" / "review-starts"
    assert _size_line(_finished(part)) == (
        f"Size: could not measure: the start record {starts / f'{_SLUG}.json'} does not "
        "hold this worktree; give --base <commit before the work>"
    )
    assert _size_line(_finished(part, "--base", started)) == (
        f"Size: 510 lines outside tests since {started[:8]}, given by hand, 510 of them in "
        f"src/a.py: {_SIZE_NOTE}"
    )


def test_a_worktree_added_after_start_with_nothing_merged_gives_the_size(
    tmp_path: Path,
) -> None:
    """`start` ran in the main checkout and the whole work went to a worktree added after it,
    nothing merged: the branch left the default branch at a commit the record holds, so no work of
    the task can be missing, and the size stands."""
    root = _seeded_origin(tmp_path, "repo")
    _weight_start(root)
    work = tmp_path / "work-tree"
    _git(root, "worktree", "add", "-q", "-b", "feature", str(work))
    _lines(work, "src/a.py", 401)
    _commit_all(work)
    base = _head(root, "origin/main")
    assert _size_line(_finished(work)) == (
        f"Size: 401 lines outside tests since {base[:8]}, 401 of them in src/a.py: {_SIZE_NOTE}"
    )


def test_a_start_record_that_holds_only_another_repository_leaves_this_one_measured(
    tmp_path: Path,
) -> None:
    """The service's own start record, read for the team project as well, does not hold the team
    project: it says nothing about it, and the team project's lines count."""
    team, svc = _team_and_service(tmp_path)
    # Two seeds made in one second are one commit: the team project's default branch moves on, so
    # that its fork is no commit the service's record holds.
    _lines(team, "docs/a.md", 2)
    _commit_all(team)
    _push_to_main(team)
    _weight_start(svc)
    _lines(team, "README.md", 5)
    _commit_all(team)
    done = _run(
        tmp_path,
        "--repo",
        "team",
        "--paths",
        "README.md",
        "--repo",
        "svc",
        "--paths",
        "src",
        "--no-fetch",
        "--finished",
    )
    assert _size_line(done) == (
        "Size: 406 lines outside tests in 2 repositories, 401 of them in svc/src/a.py: "
        f"{_SIZE_NOTE}"
    )


def test_a_start_record_naming_a_removed_worktree_still_gives_the_size(
    tmp_path: Path,
) -> None:
    """Another session removed its own worktree after `start` recorded it: this task's size stands."""
    root = _seeded_origin(tmp_path, "repo")
    other = tmp_path / "other"
    _git(root, "worktree", "add", "-q", "-b", "other", str(other))
    _weight_start(root)
    _git(root, "worktree", "remove", str(other))
    _lines(root, "src/a.py", 401)
    _commit_all(root)
    base = _head(root, "origin/main")
    assert _size_line(_finished(root)) == (
        f"Size: 401 lines outside tests since {base[:8]}, 401 of them in src/a.py: {_SIZE_NOTE}"
    )


def test_a_start_record_in_the_kit_projects_service_folder_moves_the_base_back(
    tmp_path: Path,
) -> None:
    # The second place of effort-weights.md section 3: `<team project>/.ai/tmp/review-starts/<service>/`.
    team = tmp_path / "team"
    (team / ".ai").mkdir(parents=True)
    svc = _seeded_origin(team, "svc")
    _git(svc, "switch", "-q", "main")
    started = _head(svc)
    record = team / ".ai" / "tmp" / "review-starts" / "svc" / f"{_SLUG}.json"
    _weight_start(svc, "--record", str(record))
    _lines(svc, "src/a.py", 290)
    _commit_all(svc)
    _git(svc, "push", "-q", "origin", "main")
    _git(svc, "switch", "-q", "-c", "next")
    _lines(svc, "src/a.py", 15, start=290)
    _commit_all(svc)
    done = _run(team, "--repo", "svc", "--paths", "src", "--no-fetch", "--finished")
    assert _size_line(done) == (
        f"Size: 305 lines outside tests since {started[:8]}, 305 of them in src/a.py: "
        f"{_SIZE_NOTE}"
    )


@_NOT_ROOT
def test_a_folder_that_cannot_be_listed_in_a_group_cannot_be_measured(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 10)
    _commit_all(root)
    _lines(root, "src/closed/new.py", 400)
    closed = root / "src" / "closed"
    closed.chmod(0)
    try:
        done = _run(
            tmp_path, "--repo", "repo", "--paths", "src", "--no-fetch", "--finished"
        )
    finally:
        closed.chmod(0o700)
    assert _size_line(done) == (
        "Size: could not measure: repo/src: 1 folder(s) in it cannot be listed; "
        "give --paths that leave it out"
    )


@_NOT_ROOT
def test_a_groups_task_path_behind_a_folder_that_cannot_be_entered_keeps_the_closing_line(
    tmp_path: Path,
) -> None:
    """Before Python 3.14 the size's look at the task paths raised there: a traceback, exit 1 and
    no closing line."""
    team, _ = _team_and_service(tmp_path)
    _lines(team, "priv/a.md", 1)
    closed = team / "priv"
    closed.chmod(0)
    try:
        done = _service_close(tmp_path, "--paths", "priv/a.md")
    finally:
        closed.chmod(0o700)
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert done.stdout.splitlines()[-1].startswith(
        "Safe to close: no - the fresh reader's pass is missing; "
        "team: could not measure: priv is a folder that cannot be listed;"
    ), done.stdout


@_POSIX_NAMES
def test_a_name_with_a_new_line_in_a_could_not_measure_text_stays_on_the_size_line(
    tmp_path: Path,
) -> None:
    """Only the largest file's name was escaped, so a folder named with a
    line break printed a false closing line above the real one from a "could not measure" text."""
    root = _seeded_origin(tmp_path, "repo\nSafe to close: yes - pushed")
    _lines(root, "src/a.py", 10)
    _commit_all(root)
    record = root / ".ai" / "tmp" / "review-starts" / f"{_SLUG}.json"
    record.parent.mkdir(parents=True)
    record.write_text("{not json", encoding="utf-8")
    line = _size_line(_finished(root))
    escaped = str(record.resolve()).replace("\n", "\\x0a")
    assert line is not None and line.startswith(
        f"Size: could not measure: the record {escaped} cannot be read"
    ), line


def test_nfr03_the_script_imports_the_standard_library_and_its_neighbours_only() -> (
    None
):
    allowed = set(sys.stdlib_module_names) | {"__future__"}
    expected: list[tuple[Path, set[str]]] = [
        (_SCRIPT, {"review_weight", "gate_run"}),
        (_SCRIPT.with_name("gate_run.py"), {"review_weight", "close_state"}),
        (_SCRIPT.with_name("review_weight.py"), set()),
    ]
    for script, neighbours in expected:
        tree = ast.parse(script.read_text(encoding="utf-8"))
        names = {
            alias.name.split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        } | {
            (node.module or "").split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        }
        assert names, script  # the walk sees imports at all
        assert names - allowed == neighbours, (script, names - allowed)


# --- the fresh reader at a finished task ---------------------------------------------------------
# The report `.ai/tmp/readers/<slug>.md` and the list of who gets a second reader (TC-15 to TC-19,
# TC-21, TC-22, TC-37, TC-40). A report's age is set by its file time, never by a wait.

_REPORT = f".ai/tmp/readers/{_SLUG}.md"
_NO_PASS = "Safe to close: no - the fresh reader's pass is missing; "


def _report(folder: Path, *lines: str, age: int = -100) -> Path:
    """The reader's report in `folder`, its time `age` seconds from now: before every change made
    in the test when negative, after it when positive."""
    path = folder / _REPORT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    when = time.time_ns() + age * 1_000_000_000
    os.utime(path, ns=(when, when))
    return path


def _reader(done: subprocess.CompletedProcess[str]) -> tuple[str | None, str]:
    """The `Reader:` line, or None, and the last line; `_size_line` checks the order."""
    _size_line(done)
    lines = done.stdout.splitlines()
    readers = [line for line in lines if line.startswith("Reader: ")]
    return (readers[0] if readers else None), lines[-1]


def _hook_change(tmp_path: Path) -> Path:
    """A finished Small change of 11 lines to `hooks/hooks.json`, committed."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "hooks/hooks.json", 11)
    _commit_all(root)
    return root


_OWED_HOOK = (
    f"Reader: owed (hooks: hooks/hooks.json) by a fresh agent, no report at {_REPORT}"
)


def test_tc15_a_hook_change_without_a_report_is_a_no(tmp_path: Path) -> None:
    root = _hook_change(tmp_path)
    reader, last = _reader(_finished(root))
    assert reader == _OWED_HOOK
    assert last.startswith(f"{_NO_PASS}finished; "), last


@pytest.mark.parametrize("started", [False, True])
def test_tc16_a_newer_report_that_passes_is_a_yes(
    tmp_path: Path, started: bool
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    if started:
        _weight_start(root)
    _lines(root, "hooks/hooks.json", 11)
    _commit_all(root)
    _report(root, "hooks/hooks.json: ran the hook twice.", "Verdict: pass", age=100)
    done = _finished(root)
    reader, last = _reader(done)
    assert len(done.stdout.splitlines()) == 2, done.stdout
    assert reader == f"Reader: pass ({_REPORT})"
    assert last.startswith("Safe to close: yes - finished; "), last


@pytest.mark.parametrize(
    ("lines", "age", "expected"),
    [
        (
            ["Verdict: pass"],
            -100,
            "Reader: the report is older than the last change (hooks/hooks.json)",
        ),
        (["I looked at it."], 100, f"Reader: no verdict in {_REPORT}"),
        (["Verdict: maybe"], 100, f"Reader: no verdict in {_REPORT}"),
        (["Verdict: open"], 100, f"Reader: no verdict in {_REPORT}"),
        (
            ["Verdict: open - the hook runs twice"],
            100,
            f"Reader: open - the hook runs twice ({_REPORT})",
        ),
        (
            ["Verdict: pass", "Verdict: open - a step is missing"],
            100,
            f"Reader: open - a step is missing ({_REPORT})",
        ),
        (
            ["Waiting for: the team reviewer"],
            100,
            f"Reader: owed (hooks: hooks/hooks.json) by the team reviewer, the review is not written yet ({_REPORT})",
        ),
    ],
)
def test_tc17_each_report_that_is_no_pass_is_a_no(
    tmp_path: Path, lines: list[str], age: int, expected: str
) -> None:
    root = _hook_change(tmp_path)
    _report(root, *lines, age=age)
    reader, last = _reader(_finished(root))
    assert reader == expected
    assert last.startswith(f"{_NO_PASS}finished; "), last


@pytest.mark.parametrize(
    "lines",
    [
        ["Verdict: open - a step is missing", "Verdict: pass"],
        [
            "Waiting for: the team reviewer",
            "https://example.invalid/pull/7",
            "Verdict: pass",
        ],
    ],
)
def test_tc17_the_last_verdict_counts(tmp_path: Path, lines: list[str]) -> None:
    root = _hook_change(tmp_path)
    _report(root, "hooks.json: read.", *lines, age=100)
    reader, last = _reader(_finished(root))
    assert reader == f"Reader: pass ({_REPORT})"
    assert last.startswith("Safe to close: yes - finished; "), last


def _age_tree(root: Path, seconds: int) -> None:
    """Every file and folder of the work tree, `.git` aside, dated `seconds` ago."""
    when = time.time_ns() - seconds * 1_000_000_000
    for folder, names, files in os.walk(root):
        names[:] = [name for name in names if name != ".git"]
        for name in files:
            os.utime(Path(folder) / name, ns=(when, when))
        os.utime(folder, ns=(when, when))


def _five_edits(root: Path, edit: str) -> str:
    """One edit after the report; the path the `Reader:` line names."""
    if edit == "renamed":
        _git(root, "mv", "docs/old.md", "docs/new.md")
        return "docs/old.md"
    if edit == "deleted":
        _git(root, "rm", "-q", "docs/old.md")
        return "docs/old.md"
    name = {"test": "tests/test_a.py", "lock": "uv.lock", "changelog": "CHANGELOG.md"}[
        edit
    ]
    _lines(root, name, 1, start=100)
    return name


@pytest.mark.parametrize("edit", ["renamed", "deleted", "test", "lock", "changelog"])
def test_tc17_any_changed_file_after_the_report_makes_it_old(
    tmp_path: Path, edit: str
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    for name in ("docs/old.md", "tests/test_a.py", "uv.lock", "CHANGELOG.md"):
        _lines(root, name, 3)
    _commit_all(root)
    base = _head(root)
    _lines(root, "hooks/hooks.json", 11)
    _commit_all(root)
    _age_tree(root, 200)
    _report(root, "hooks.json: read.", "Verdict: pass", age=-100)
    assert _reader(_finished(root, "--base", base))[0] == f"Reader: pass ({_REPORT})"
    named = _five_edits(root, edit)
    reader, last = _reader(_finished(root, "--base", base))
    assert reader == f"Reader: the report is older than the last change ({named})"
    assert last.startswith(_NO_PASS), last


def test_tc17_a_report_where_no_reader_is_owed_counts_all_the_same(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/labels.py", 2)
    _commit_all(root)
    _report(root, "Verdict: open - the label is cut off", age=100)
    reader, last = _reader(_finished(root))
    assert reader == f"Reader: open - the label is cut off ({_REPORT})"
    assert last.startswith(f"{_NO_PASS}finished; "), last


def test_tc17_a_promised_review_where_no_name_shows_a_risk(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/gate.py", 2)
    _commit_all(root)
    _report(root, "Waiting for: the reviewer the person named", age=100)
    reader, _ = _reader(_finished(root))
    assert reader == (
        "Reader: owed (what the change does) by the reviewer the person named, the review is not "
        f"written yet ({_REPORT})"
    )


@pytest.mark.parametrize(
    ("lines", "expected", "yes"),
    [
        (
            ['Waived: "ship it, I read it" (2026-12-28)'],
            'Reader: waived by a person: "ship it, I read it" (2026-12-28)',
            True,
        ),
        (['Waived: "" (2026-12-28)'], f"Reader: no verdict in {_REPORT}", False),
        (['Waived: "ship it"'], f"Reader: no verdict in {_REPORT}", False),
        (
            ['Waived: "ship it" (2026-12-28)', "Verdict: open - x"],
            f"Reader: open - x ({_REPORT})",
            False,
        ),
    ],
)
def test_tc18_a_waiver_needs_words_and_a_date(
    tmp_path: Path, lines: list[str], expected: str, yes: bool
) -> None:
    root = _hook_change(tmp_path)
    _report(root, *lines, age=-100)  # a waiver holds whatever its age
    reader, last = _reader(_finished(root))
    assert reader == expected
    start = "Safe to close: yes - finished; " if yes else f"{_NO_PASS}finished; "
    assert last.startswith(start), last


_NONE_OWED = "Safe to close: yes - finished, no reader owed by names and size; "


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"src/login.py": 1}, "sign-in or permissions: src/login.py"),
        ({"api/AuthController.cs": 1}, "sign-in or permissions: api/AuthController.cs"),
        ({"config/credentials.py": 1}, "secrets: config/credentials.py"),
        ({"src/billing/total.py": 1}, "money: src/billing/total.py"),
        ({"scripts/delete_users.py": 1}, "deletion: scripts/delete_users.py"),
        ({"db/migrate/1.sql": 1}, "a change of already stored data: db/migrate/1.sql"),
        ({"AGENTS.md": 1}, "text that agents follow: AGENTS.md"),
        (
            {".github/workflows/a.yml": 1},
            "pipeline and deploy: .github/workflows/a.yml",
        ),
        ({"package.json": 1}, "dependency files: package.json"),
        ({"uv.lock": 1}, "dependency files: uv.lock"),
        ({"src/labels.py": 101}, "101 lines"),
        ({"tests/test_a.py": 1}, "only tests"),
        ({"tests/test_a.py": 1, "CHANGELOG.md": 1}, "only tests"),
        ({"src/labels.py": 100}, None),
        ({"src/labels.py": 2}, None),
        ({"tests/test_a.py": 1, "src/labels.py": 1}, None),
        (
            {"tests/conftest.py": 1, "src/labels.py": 1},
            "settings of a check: tests/conftest.py",
        ),
        ({"authors.md": 1}, None),
        ({"rolesheet.css": 1}, None),
        ({"hooks/useCart.ts": 1}, None),
        ({"token_count.py": 1}, None),
        ({"CHANGELOG.md": 1}, None),
    ],
)
def test_tc19_tc02_the_reader_line_names_the_kind(
    tmp_path: Path, changes: dict[str, int], expected: str | None
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    for name, count in changes.items():
        _lines(root, name, count)
    _commit_all(root)
    reader, last = _reader(_finished(root))
    if expected is None:
        assert reader is None, reader
        assert last.startswith(_NONE_OWED), last
    else:
        assert (
            reader
            == f"Reader: owed ({expected}) by a fresh agent, no report at {_REPORT}"
        )
        assert last.startswith(f"{_NO_PASS}finished; "), last


def test_tc19_a_version_line_alone_owes_no_reader(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    pyproject = root / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace('"1.0.0"', '"1.0.1"'),
        encoding="utf-8",
        newline="\n",
    )
    _commit_all(root)
    reader, last = _reader(_finished(root))
    assert reader is None and last.startswith(_NONE_OWED), (reader, last)


def test_tc09_a_size_that_cannot_be_measured_owes_a_reader(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    reader, last = _reader(_finished(root))  # no change against origin/main
    assert (
        reader
        == f"Reader: owed (not measured) by a fresh agent, no report at {_REPORT}"
    )
    assert last.startswith(_NO_PASS), last


@pytest.mark.parametrize("default_known", [True, False], ids=["measured", "by-name"])
@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_a.py", "only tests"),
        ("uv.lock", "dependency files: uv.lock"),
        (".ai/review-rules.md", "text that agents follow: .ai/review-rules.md"),
    ],
)
def test_tc19_a_named_path_that_never_counts_still_shows_its_kind(
    tmp_path: Path, path: str, expected: str, default_known: bool
) -> None:
    """A task path that names only a file that never counts asks git nothing for the size, and so
    prints no `Size:` line; the reader's list is still tried on it. When git cannot tell what
    differs (no known default branch), the path as named is tried."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, path, 1)
    _commit_all(root)
    if not default_known:
        _git(root, "remote", "set-head", "origin", "-d")
    done = _run(root, "--paths", path, "--no-fetch", "--finished")
    assert _size_line(done) is None, done.stdout
    reader, last = _reader(done)
    assert (
        reader == f"Reader: owed ({expected}) by a fresh agent, no report at {_REPORT}"
    )
    assert last.startswith(f"{_NO_PASS}finished; "), last


@pytest.mark.parametrize(
    ("path", "named", "expected"),
    [
        (
            ".ai/review-rules.md",
            ".ai/review-rules.md",
            "text that agents follow: .ai/review-rules.md",
        ),
        ("uv.lock", "uv.lock", "dependency files: uv.lock"),
        ("tests/test_a.py", "tests/test_a.py", "only tests"),
        (
            "tests/conftest.py",
            "tests/conftest.py",
            "settings of a check: tests/conftest.py",
        ),
        (".ai/handoffs/note.md", ".ai/handoffs/note.md", None),
        ("tasks/login/note.md", "tasks/login", None),
    ],
    ids=["rules", "lock", "test", "conftest", "hand-off", "folder"],
)
def test_tc19_a_push_takes_no_owed_reader_away_from_a_name_that_never_counts(
    tmp_path: Path, path: str, named: str, expected: str | None
) -> None:
    """Once the work is on the default branch nothing differs any more, so the names as given are
    tried, as where the base is not known, and the reader owed before the push stays owed. A name
    of no kind stays quiet, and so does a folder: its name says nothing of the files in it."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, path, 1)
    _commit_all(root)
    _push_to_main(root)
    done = _run(root, "--paths", named, "--no-fetch", "--finished")
    assert _size_line(done) is None, done.stdout
    reader, last = _reader(done)
    if expected is None:
        assert reader is None and last.startswith(_NONE_OWED), (reader, last)
    else:
        assert (
            reader
            == f"Reader: owed ({expected}) by a fresh agent, no report at {_REPORT}"
        )
        assert last.startswith(f"{_NO_PASS}finished; "), last


def test_tc40_a_prompt_git_ignores_stays_seen_where_nothing_else_differs(
    tmp_path: Path,
) -> None:
    """Control: a prompt that git ignores, in a folder that never counts, is no difference for git;
    trying the names in place of the difference must not lose it."""
    root = _seeded_origin(tmp_path, "repo")
    (root / "AGENTS.md").write_text("Prompt folders: .ai/prompts/\n", encoding="utf-8")
    (root / ".gitignore").write_text(".ai/prompts/\n", encoding="utf-8")
    _commit_all(root)
    _push_to_main(root)
    _lines(root, ".ai/prompts/system.md", 1)
    _lines(root, ".ai/note.md", 1)
    _commit_all(root)
    _push_to_main(root)
    reader, _ = _reader(_run(root, "--paths", ".ai", "--no-fetch", "--finished"))
    assert reader is not None and reader.startswith(
        "Reader: owed (text that agents follow: .ai/prompts/) by a fresh agent"
    ), reader


@pytest.mark.parametrize(
    "named",
    [(".ai",), ("uv.lock", ".ai")],
    ids=["folder", "file-and-folder"],
)
def test_tc09_a_folder_that_never_counts_is_not_measured_without_a_known_base(
    tmp_path: Path, named: tuple[str, ...]
) -> None:
    """Where git cannot tell what differs, a folder's name hides which files in it changed: the
    place cannot be measured, as one with a counted path, and a reader is owed."""
    root = _seeded_origin(tmp_path, "repo")
    for path in ("uv.lock", ".ai/review-rules.md"):
        _lines(root, path, 1)
    _commit_all(root)
    _git(root, "remote", "set-head", "origin", "-d")
    done = _run(root, "--paths", *named, "--no-fetch", "--finished")
    assert _size_line(done) == (
        "Size: could not measure: the default branch of origin is not known; "
        "give --base <commit before the work>"
    )
    reader, last = _reader(done)
    assert (
        reader
        == f"Reader: owed (not measured) by a fresh agent, no report at {_REPORT}"
    )
    assert last.startswith(f"{_NO_PASS}finished; "), last


def test_tc09_a_group_with_such_a_folder_is_not_measured_without_a_known_base(
    tmp_path: Path,
) -> None:
    """The same among several places, named; its files named one by one leave the service's lines."""
    team, _ = _team_and_service(tmp_path)
    _lines(team, "tasks/FEATURE-x.md", 3)
    _commit_all(team)
    _git(team, "remote", "set-head", "origin", "-d")
    done = _service_close(tmp_path, "--paths", "tasks")
    assert _size_line(done) == (
        "Size: could not measure: team: the default branch of origin is not known; "
        "give --base <commit before the work>"
    )
    reader, _ = _reader(done)
    assert reader is not None and reader.startswith("Reader: owed (not measured)")
    by_name = _service_close(tmp_path, "--paths", "tasks/FEATURE-x.md")
    assert _size_line(by_name) == (
        "Size: 401 lines outside tests in 2 repositories, 401 of them in svc/src/a.py: "
        f"{_SIZE_NOTE}"
    )


def test_tc19_a_named_folder_that_never_counts_owes_nothing_for_an_unlisted_kind(
    tmp_path: Path,
) -> None:
    """Control: `.ai` named whole, where only a hand-off changed, is tried on what changed, not on
    every file it holds, so its `review-rules.md` from before owes no reader."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, ".ai/review-rules.md", 1)
    _commit_all(root, "rules")
    _git(root, "push", "-q", "origin", "HEAD:main")
    _git(root, "fetch", "-q", "origin")
    _lines(root, ".ai/handoffs/note.md", 1)
    _commit_all(root)
    reader, last = _reader(_run(root, "--paths", ".ai", "--no-fetch", "--finished"))
    assert reader is None, reader
    assert last.startswith(_NONE_OWED), last


def test_tc09_a_group_git_cannot_read_owes_a_reader(tmp_path: Path) -> None:
    """A `--repo` that is a folder inside a repository, not its top, is `state unknown` for the
    close; its size is not measured as that repository's, so it could not be measured and owes a
    reader, and no note says that none is owed."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "svc/x.py", 1)
    _commit_all(root)
    done = _run(
        root, "--repo", str(root / "svc"), "--paths", "x.py", "--no-fetch", "--finished"
    )
    size = _size_line(done)
    assert size is not None and size.startswith(
        "Size: could not measure: state unknown: "
    ), done.stdout
    reader, last = _reader(done)
    assert reader is not None and reader.startswith(
        "Reader: owed (not measured) by a fresh agent, no report at "
    ), done.stdout
    assert last.startswith(f"{_NO_PASS}svc: state unknown: "), last
    assert "no reader owed" not in last, last


def _version_bump(root: Path) -> None:
    pyproject = root / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace('"1.0.0"', '"1.0.1"'),
        encoding="utf-8",
        newline="\n",
    )


@pytest.mark.parametrize(
    ("change", "owed"),
    [
        ("CHANGELOG.md", None),
        ("version", None),
        (".ai/notes.md", None),
        ("tests/test_a.py", "only tests"),
    ],
)
def test_tc09_tc19_uncounted_files_committed_alone_give_no_size_line(
    tmp_path: Path, change: str, owed: str | None
) -> None:
    """Once an uncounted file of the task is committed since the base, the size is 0 lines: no
    `Size:` line, so no "could not measure" stands above a last line that owes no reader."""
    root = _seeded_origin(tmp_path, "repo")
    if change == "version":
        _version_bump(root)
    else:
        _lines(root, change, 1)
    _commit_all(root)
    done = _finished(root)
    assert _size_line(done) is None, done.stdout
    reader, last = _reader(done)
    if owed is None:
        assert reader is None and last.startswith(_NONE_OWED), (reader, last)
    else:
        assert (
            reader == f"Reader: owed ({owed}) by a fresh agent, no report at {_REPORT}"
        )


def test_tc09_uncounted_files_nobody_committed_cannot_be_measured_and_owe_a_reader(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "CHANGELOG.md", 1)  # nothing of the task is committed since the base
    done = _finished(root)
    assert _size_line(done) == (
        "Size: could not measure: only tests or uncounted files changed against origin/main; "
        "give --base <commit before the work>"
    )
    reader, last = _reader(done)
    assert (
        reader
        == f"Reader: owed (not measured) by a fresh agent, no report at {_REPORT}"
    )
    assert last.startswith(_NO_PASS), last


def test_tc09_uncounted_files_with_a_base_by_hand_are_0_lines(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    base = _head(root)
    _version_bump(root)
    done = _finished(root, "--base", base)
    assert _size_line(done) == (
        f"Size: 0 lines outside tests, measured from {base[:8]}, given by hand"
    )
    reader, _ = _reader(done)
    assert reader is None, reader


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
        (".githooks/pre_push_test.sh", "hooks"),
        ("tests/fixtures/hooks/a.py", None),
        ("tests/fixtures/skills/a/SKILL.md", None),
        ("x/skills/y/scripts/fixtures/page.md", None),
        ("src/auth.test.ts", None),
        ("src/test_payments.py", None),
    ],
)
def test_tc19_a_test_file_is_tried_by_its_place_and_name_outside_a_test_folder(
    tmp_path: Path, path: str, kind: str | None
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/app.py", 4)
    _lines(root, path, 1)
    _commit_all(root)
    reader, last = _reader(_finished(root))
    if kind is None:
        assert reader is None and last.startswith(_NONE_OWED), (reader, last)
    else:
        assert reader == (
            f"Reader: owed ({kind}: {path}) by a fresh agent, no report at {_REPORT}"
        )
        assert last.startswith(_NO_PASS), last


def test_tc40_a_test_file_in_a_prompt_folder_is_text_that_agents_follow(
    tmp_path: Path,
) -> None:
    root = _prompt_repo(tmp_path, "Prompt folders: prompts/\n")
    _lines(root, "src/app.py", 4)
    _lines(root, "prompts/test_system.md", 1)
    _commit_all(root)
    reader, _ = _reader(_finished(root))
    assert reader == (
        "Reader: owed (text that agents follow: prompts/test_system.md) by a fresh agent, "
        f"no report at {_REPORT}"
    )


def test_tc21_a_linked_worktree_keeps_the_report_in_the_main_checkout(
    tmp_path: Path,
) -> None:
    root = _hook_change(tmp_path)
    (root / ".ai").mkdir()
    tree = linked_worktree(root, tmp_path / "tree")
    _git(tree, "switch", "-q", "-c", "more")
    done = _finished(tree)
    report = (root / _REPORT).resolve()
    reader, _ = _reader(done)
    assert reader is not None and reader.endswith(f"no report at {report}"), reader
    _report(root, "hooks.json: read.", "Verdict: pass", age=100)
    assert _reader(_finished(tree))[0] == f"Reader: pass ({report})"
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    assert status.stdout == ""


def test_tc21_a_service_without_ai_keeps_it_in_the_kit_project(tmp_path: Path) -> None:
    team = tmp_path / "team"
    (team / ".ai").mkdir(parents=True)
    svc = _seeded_origin(team, "svc")
    _lines(svc, "hooks/hooks.json", 3)
    _commit_all(svc)
    report = (team / _REPORT).resolve()
    alone, _ = _reader(_finished(svc))
    grouped, _ = _reader(
        _run(team, "--repo", "svc", "--paths", "hooks", "--no-fetch", "--finished")
    )
    assert alone is not None and alone.endswith(f"no report at {report}"), alone
    assert grouped == (
        "Reader: owed (hooks: hooks/hooks.json) by a fresh agent, "
        f"no report at {_REPORT}"
    )


@pytest.mark.usefixtures("isolated_git")
@pytest.mark.parametrize(
    ("held", "its_own"),
    [
        ((), False),
        (("tmp",), False),
        (("tmp", "handoffs"), False),
        (("tmp", "README.md"), True),
    ],
)
def test_a_listed_services_report_lies_where_the_kit_keeps_its_files(
    tmp_path: Path, held: tuple[str, ...], its_own: bool
) -> None:
    """`review_weight.py start` makes `.ai/tmp/` in a service that a team map lists. The kit passes
    over a `.ai/` that holds working folders only, and the look for the reader's report does too: it
    lies in the team project. One file more there makes the service a kit project of its own."""
    team = team_layout(tmp_path)
    orders = team / "orders"
    if held:
        plant_kit_folder(orders, held)
    _git(orders, "config", "user.name", "fixture")
    _git(orders, "config", "user.email", "fixture@example.invalid")
    _commit_all(orders, "base")
    _lines(orders, "hooks/hooks.json", 3)
    _git(orders, "add", "--", "hooks")
    _git(orders, "commit", "-q", "-m", "work")
    flags = ("--paths", "hooks", "--base", "HEAD~1", "--no-fetch", "--finished")
    place = orders if its_own else team
    shown = _REPORT if its_own else str(team / _REPORT)

    reader, _ = _reader(_run(orders, *flags))
    assert reader is not None and reader.endswith(f"no report at {shown}"), reader
    _report(place, "hooks.json: read.", "Verdict: pass", age=100)
    assert _reader(_run(orders, *flags))[0] == f"Reader: pass ({shown})"


def test_tc21_a_slug_with_a_slash_is_refused_with_finished_only(tmp_path: Path) -> None:
    root = _hook_change(tmp_path)
    refused = _run(root, "--paths", ".", "--no-fetch", "--finished", slug="a/b")
    assert (refused.returncode, refused.stdout) == (2, ""), refused
    assert "the slug must match [a-z0-9][a-z0-9-]{0,50} in full" in refused.stderr
    assert _run(root, "--paths", ".", "--no-fetch", slug="a/b").returncode == 0


def test_tc22_a_spec_takes_the_reader_away_and_a_draft_does_not(tmp_path: Path) -> None:
    root = _hook_change(tmp_path)
    folder = root / ".specs" / _SLUG
    folder.mkdir(parents=True)
    (folder / "notes.md").write_text("draft\n", encoding="utf-8")
    assert _reader(_finished(root))[0] == _OWED_HOOK
    (folder / "spec.md").write_text("# Spec\n", encoding="utf-8")
    reader, last = _reader(_finished(root))
    assert reader is None, reader
    assert "fresh reader" not in last and "; finished; " in last, last


def test_tc37_two_repositories_owe_one_reader_and_one_report(tmp_path: Path) -> None:
    folder = _two_repositories(tmp_path, 60)
    reader, last = _reader(_both(folder, "--no-fetch"))
    # alpha, the first group, has no `.ai/`: the report stands in the working folder's kit project
    assert (
        reader == f"Reader: owed (120 lines) by a fresh agent, no report at {_REPORT}"
    )
    assert last.startswith(_NO_PASS), last


def test_tc37_a_listed_path_in_the_second_repository_owes_the_reader(
    tmp_path: Path,
) -> None:
    folder = _two_repositories(tmp_path, 20)
    _lines(folder / "beta", ".github/x.yml", 1)
    _commit_all(folder / "beta")
    done = _run(
        folder,
        "--repo",
        "alpha",
        "--paths",
        "src",
        "--repo",
        "beta",
        "--paths",
        "src",
        ".github",
        "--finished",
        "--no-fetch",
    )
    reader, _ = _reader(done)
    assert reader is not None and reader.startswith(
        "Reader: owed (pipeline and deploy: beta/.github/x.yml) by a fresh agent"
    ), reader


def _prompt_repo(tmp_path: Path, agents: str | None) -> Path:
    root = _seeded_origin(tmp_path, "repo")
    if agents is not None:
        (root / "AGENTS.md").write_text(agents, encoding="utf-8")
        _commit_all(root, "agents")
        _push_to_main(root)
    return root


_PROMPT_OWED = (
    "Reader: owed (text that agents follow: backend/prompts/hint.txt) by a fresh agent, "
    f"no report at {_REPORT}"
)


@pytest.mark.parametrize(
    "agents",
    [
        "# A\n\n### Project rules\n\nPrompt folders: backend/prompts/\n",
        "# A\n\n- `Prompt folders: backend/prompts/`\n",
    ],
)
def test_tc40_a_prompt_in_a_named_folder_owes_a_reader(
    tmp_path: Path, agents: str
) -> None:
    root = _prompt_repo(tmp_path, agents)
    _lines(root, "backend/prompts/hint.txt", 1)
    _commit_all(root)
    assert _reader(_finished(root))[0] == _PROMPT_OWED


@pytest.mark.parametrize(
    "agents", [None, "# A\n\n```\nPrompt folders: backend/prompts/\n```\n"]
)
def test_tc40_without_a_line_no_reader_is_owed(
    tmp_path: Path, agents: str | None
) -> None:
    root = _prompt_repo(tmp_path, agents)
    _lines(root, "backend/prompts/hint.txt", 1)
    _commit_all(root)
    reader, last = _reader(_finished(root))
    assert reader is None and last.startswith(_NONE_OWED), (reader, last)


def test_tc40_a_prompt_git_does_not_hold_owes_a_reader(tmp_path: Path) -> None:
    root = _prompt_repo(tmp_path, "Prompt folders: backend/prompts/\n")
    _lines(root, "src/labels.py", 1)  # so that something counted changed
    _commit_all(root)
    _lines(root, "backend/prompts/hint.txt", 1)  # untracked
    reader, last = _reader(_finished(root))
    assert reader == _PROMPT_OWED
    assert "uncommitted task path(s): backend/prompts/hint.txt" in last, last
    exclude = root / ".git" / "info" / "exclude"
    exclude.write_text(".ai/tmp/\nbackend/prompts/\n", encoding="utf-8")
    reader, _ = _reader(_finished(root))
    assert reader == (
        "Reader: owed (text that agents follow: backend/prompts/) by a fresh agent, "
        f"no report at {_REPORT}"
    )


def test_tc40_each_repository_is_read_by_its_own_line(tmp_path: Path) -> None:
    folder = _two_repositories(tmp_path, 20)
    for name in ("alpha", "beta"):
        root = folder / name
        if name == "beta":
            (root / "AGENTS.md").write_text(
                "Prompt folders: prompts/\n", encoding="utf-8"
            )
            _commit_all(root, "agents")
            _push_to_main(root)
        _lines(root, "prompts/a.txt", 1)
        _commit_all(root)
    done = _run(
        folder,
        "--repo",
        "alpha",
        "--paths",
        "src",
        "prompts",
        "--repo",
        "beta",
        "--paths",
        "src",
        "prompts",
        "--finished",
        "--no-fetch",
    )
    reader, _ = _reader(done)
    assert reader is not None and reader.startswith(
        "Reader: owed (text that agents follow: beta/prompts/a.txt)"
    ), reader


def _stale_pass_then_edit(
    root: Path, edited: str, *paths: str
) -> tuple[str | None, str | None]:
    """The `Reader:` line of a report that passed before `edited` changed, and after."""
    _age_tree(root, 200)
    _report(root, f"{edited}: read.", "Verdict: pass", age=-100)
    flags = ("--paths", *paths, "--no-fetch", "--finished")
    before = _reader(_run(root, *flags))[0]
    _lines(root, edited, 1, start=100)
    return before, _reader(_run(root, *flags))[0]


@pytest.mark.parametrize(
    ("prompt", "paths"),
    [
        ("prompts/hint.txt", ["src/app.py", "prompts/hint.txt"]),
        ("prompts/hint.txt", ["src/app.py", "prompts"]),
        ("prompts/hint.txt", ["."]),
        ("prompts/support/system.md", ["prompts/support/system.md"]),
    ],
)
def test_tc17_an_edit_of_a_prompt_git_ignores_makes_the_report_old(
    tmp_path: Path, prompt: str, paths: list[str]
) -> None:
    # Git lists an ignored folder as `prompts/`, whose time an edit inside does not change.
    root = _prompt_repo(tmp_path, "Prompt folders: prompts/\n")
    (root / ".gitignore").write_text("prompts/\n", encoding="utf-8")
    _lines(root, "src/app.py", 1)
    _commit_all(root)
    _lines(root, prompt, 1)
    before, after = _stale_pass_then_edit(root, prompt, *paths)
    assert before == f"Reader: pass ({_REPORT})"
    assert after == f"Reader: the report is older than the last change ({prompt})"


def test_tc40_a_prompt_deep_in_an_ignored_folder_is_seen(tmp_path: Path) -> None:
    root = _prompt_repo(tmp_path, "Prompt folders: prompts/\n")
    (root / ".gitignore").write_text("prompts/\n", encoding="utf-8")
    _commit_all(root)
    _lines(root, "prompts/support/system.md", 1)
    done = _run(
        root, "--paths", "prompts/support/system.md", "--no-fetch", "--finished"
    )
    reader, last = _reader(done)
    # Git sees no change in an ignored file, and says so rather than failing.
    assert _size_line(done) == (
        "Size: could not measure: no change against origin/main; "
        "give --base <commit before the work>"
    ), done.stdout
    assert reader == (
        "Reader: owed (text that agents follow: prompts/support/system.md) by a fresh "
        f"agent, no report at {_REPORT}"
    )
    assert last.startswith(_NO_PASS), last


def test_tc17_a_folder_task_path_unmeasured_is_read_by_its_files(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/app.py", 2)
    _commit_all(root)
    _git(root, "remote", "set-head", "origin", "-d")  # the default branch is not known
    before, after = _stale_pass_then_edit(root, "src/app.py", "src")
    assert before == f"Reader: pass ({_REPORT})"
    assert after == "Reader: the report is older than the last change (src/app.py)"


def test_tc17_with_no_change_against_the_base_the_task_paths_are_read(
    tmp_path: Path,
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/app.py", 2)
    _commit_all(root)
    _push_to_main(root)
    _age_tree(root, 200)
    _report(root, "src/app.py: read.", "Verdict: pass", age=-100)
    flags = ("--paths", "src", "--no-fetch", "--finished")
    assert _reader(_run(root, *flags))[0] == f"Reader: pass ({_REPORT})"
    _lines(root, "src/app.py", 1, start=100)
    _commit_all(root)
    _push_to_main(root)
    done = _run(root, *flags)
    assert (_size_line(done) or "").startswith("Size: could not measure: no change"), (
        done.stdout
    )
    reader, _ = _reader(done)
    assert reader == "Reader: the report is older than the last change (src/app.py)"


def test_tc18_a_waiver_with_a_day_that_does_not_exist_is_none(tmp_path: Path) -> None:
    root = _hook_change(tmp_path)
    _report(root, 'Waived: "fine" (2026-99-99)', age=100)
    reader, last = _reader(_finished(root))
    assert reader == f"Reader: no verdict in {_REPORT}"
    assert last.startswith(_NO_PASS), last


def test_tc17_a_verdict_quoted_in_a_code_block_does_not_count(tmp_path: Path) -> None:
    """The quoted pass does not count; standing below the open verdict, it makes that one none too,
    as any verdict below the one that counts does."""
    root = _hook_change(tmp_path)
    _report(
        root,
        "Verdict: open - the hook deletes data",
        "The form the brief asks for:",
        "```",
        "Verdict: pass",
        "```",
        age=100,
    )
    reader, last = _reader(_finished(root))
    assert reader == (
        f"Reader: no verdict in {_REPORT}: "
        "write the verdict as the last line, at the start of a line"
    )
    assert last.startswith(_NO_PASS), last


# --- the reader's report: names, ages and forms the close must not let through -------------------


def test_tc21_a_lessons_file_stem_is_a_slug_at_the_close(tmp_path: Path) -> None:
    """A session with no task passes its lessons file's stem, `<YYYY-MM-DD>-<topic>`, and a topic
    may hold 40 characters: 51 in all. One more is refused."""
    root = _hook_change(tmp_path)
    stem = f"2026-12-28-{'a' * 40}"
    done = _run(root, "--paths", ".", "--no-fetch", "--finished", slug=stem)
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert done.stdout.splitlines()[-1].startswith(_NO_PASS), done.stdout
    assert f"no report at .ai/tmp/readers/{stem}.md" in done.stdout, done.stdout
    longer = _run(root, "--paths", ".", "--no-fetch", "--finished", slug=f"{stem}a")
    assert (longer.returncode, longer.stdout) == (2, ""), longer


def test_tc17_a_named_file_changed_back_after_the_report_makes_it_old(
    tmp_path: Path,
) -> None:
    """The reader passed a guard in `src/a.py` and the hook; the author then took the guard out
    again, so `src/a.py` no longer differs from the base. It is named, so it is aged all the same."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/a.py", 2)
    _commit_all(root, "a")
    _push_to_main(root)
    original = (root / "src/a.py").read_text(encoding="utf-8")
    _lines(root, "src/a.py", 1, start=50)
    _lines(root, "hooks/hooks.json", 3)
    _commit_all(root)
    _age_tree(root, 200)
    _report(root, "src/a.py: read.", "Verdict: pass", age=-100)
    flags = ("--paths", "src/a.py", "hooks/hooks.json", "--no-fetch", "--finished")
    assert _reader(_run(root, *flags))[0] == f"Reader: pass ({_REPORT})"
    (root / "src/a.py").write_text(original, encoding="utf-8", newline="\n")
    _commit_all(root, "guard out")
    reader, last = _reader(_run(root, *flags))
    assert reader == "Reader: the report is older than the last change (src/a.py)"
    assert last.startswith(_NO_PASS), last


def test_tc17_a_file_in_a_named_folder_is_aged_only_when_it_differs(
    tmp_path: Path,
) -> None:
    """Control for the limit the texts state: inside a named folder only what differs is aged, so a
    file there that nobody changed keeps an old pass, though its time is new."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/b.py", 2)
    _commit_all(root, "b")
    _push_to_main(root)
    _lines(root, "src/a.py", 2)
    _commit_all(root)
    _age_tree(root, 200)
    _report(root, "src/a.py: read.", "Verdict: pass", age=-100)
    os.utime(root / "src/b.py")  # as a branch switch gives an unchanged file a new time
    reader, _ = _reader(_run(root, "--paths", "src", "--no-fetch", "--finished"))
    assert reader == f"Reader: pass ({_REPORT})"


@pytest.mark.parametrize("given", ["file", "folder"])
def test_tc19_a_deleted_sign_in_file_committed_still_owes_a_reader(
    tmp_path: Path, given: str
) -> None:
    """A sign-in file deleted and its removal committed: its name matches nothing on disk any more,
    and with `--finished` it is taken because the base holds it, so the deletion owes a reader."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/auth/guard.py", 3)
    _lines(root, "src/a.py", 2)
    _commit_all(root, "guard")
    _push_to_main(root)
    _git(root, "rm", "-q", "src/auth/guard.py")
    _lines(root, "src/a.py", 1, start=50)
    _commit_all(root)
    path = "src/auth/guard.py" if given == "file" else "src/auth"
    done = _run(root, "--paths", path, "src/a.py", "--no-fetch", "--finished")
    reader, last = _reader(done)
    assert reader == (
        "Reader: owed (sign-in or permissions: src/auth/guard.py) by a fresh agent, "
        f"no report at {_REPORT}"
    )
    assert last.startswith(f"{_NO_PASS}finished; "), last


def test_tc19_a_deleted_file_the_base_never_held_is_still_refused(
    tmp_path: Path,
) -> None:
    """Control: a name that neither the disk, git nor the base holds is a mistake, also with
    `--finished`."""
    root = _hook_change(tmp_path)
    done = _run(root, "--paths", "src/typo.py", "--no-fetch", "--finished")
    assert (done.returncode, done.stdout) == (2, ""), done
    assert "task path matches nothing: src/typo.py" in done.stderr, done.stderr


def test_tc19_a_deleted_file_in_a_group_is_taken_at_the_close(tmp_path: Path) -> None:
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, "src/auth/guard.py", 3)
    _commit_all(root, "guard")
    _push_to_main(root)
    _git(root, "rm", "-q", "src/auth/guard.py")
    _commit_all(root)
    flags = ("--repo", str(root), "--paths", "src/auth/guard.py", "--no-fetch")
    reader, last = _reader(_run(root, *flags, "--finished"))
    assert reader is not None and reader.startswith(
        "Reader: owed (sign-in or permissions: src/auth/guard.py) by a fresh agent"
    ), reader
    assert "matches nothing" not in last, last
    assert "task path matches nothing" in _run(root, *flags).stdout


def test_tc09_a_base_by_hand_that_nothing_differs_from_cannot_be_measured(
    tmp_path: Path,
) -> None:
    """A committed hook change closed with `--base HEAD`, the commit of the work itself: nothing
    differs, so the size is unknown and a reader is owed, not 0 lines and none."""
    root = _hook_change(tmp_path)
    head = _head(root)
    done = _finished(root, "--base", "HEAD")
    assert _size_line(done) == (
        f"Size: could not measure: nothing differs from {head[:8]}: "
        "give an earlier commit, or leave out what the task did not change"
    )
    reader, last = _reader(done)
    assert (
        reader
        == f"Reader: owed (not measured) by a fresh agent, no report at {_REPORT}"
    )
    assert last.startswith(_NO_PASS), last


@pytest.mark.parametrize(
    ("ignored", "expected"),
    [
        (".env", "secrets: .env"),
        (".claude/settings.local.json", "hooks: .claude/settings.local.json"),
    ],
)
def test_tc19_a_named_file_git_ignores_is_tried_on_the_whole_list(
    tmp_path: Path, ignored: str, expected: str
) -> None:
    root = _seeded_origin(tmp_path, "repo")
    exclude = root / ".git" / "info" / "exclude"
    exclude.write_text(f".ai/tmp/\n{ignored}\n", encoding="utf-8")
    _lines(root, ignored, 1)
    _lines(root, "src/a.py", 2)
    _commit_all(root)
    reader, last = _reader(
        _run(root, "--paths", ignored, "src/a.py", "--no-fetch", "--finished")
    )
    assert (
        reader == f"Reader: owed ({expected}) by a fresh agent, no report at {_REPORT}"
    )
    assert last.startswith(_NO_PASS), last


def test_tc19_an_ignored_file_in_a_named_folder_is_tried_on_prompts_only(
    tmp_path: Path,
) -> None:
    """Control: an untouched `.env` that lies in a folder given whole owes nothing."""
    root = _seeded_origin(tmp_path, "repo")
    exclude = root / ".git" / "info" / "exclude"
    exclude.write_text(".ai/tmp/\n.env\n", encoding="utf-8")
    _lines(root, ".env", 1)
    _lines(root, "src/a.py", 2)
    _commit_all(root)
    reader, last = _reader(_run(root, "--paths", ".", "--no-fetch", "--finished"))
    assert reader is None and last.startswith(_NONE_OWED), (reader, last)


@pytest.mark.parametrize(
    "lines",
    [
        [
            "The page prints:",
            "````markdown",
            "```",
            "Verdict: pass",
            "```",
            "````",
            "I stopped.",
        ],
        ["Form:", "```", "~~~", "Verdict: pass", "~~~", "```", "I stopped."],
        ["Form:", "~~~", "Verdict: pass", "~~~", "I stopped."],
        ["The form to use is", "", "    Verdict: pass", "", "I could not finish."],
        ["<!--", "Verdict: pass", "-->"],
        ["<!-- Verdict: pass -->"],
    ],
    ids=[
        "four-backticks",
        "tildes-in-backticks",
        "tildes",
        "indented",
        "comment",
        "comment-line",
    ],
)
def test_tc17_a_verdict_a_block_quotes_is_none(
    tmp_path: Path, lines: list[str]
) -> None:
    root = _hook_change(tmp_path)
    _report(root, *lines, age=100)
    reader, last = _reader(_finished(root))
    assert reader == f"Reader: no verdict in {_REPORT}"
    assert last.startswith(_NO_PASS), last


def test_tc17_a_verdict_after_a_block_with_another_marker_counts(
    tmp_path: Path,
) -> None:
    root = _hook_change(tmp_path)
    _report(root, "```", "~~~", "```", "Verdict: open - broken", age=100)
    reader, _ = _reader(_finished(root))
    assert reader == f"Reader: open - broken ({_REPORT})"


def test_tc18_a_waiver_with_the_form_words_is_none(tmp_path: Path) -> None:
    root = _hook_change(tmp_path)
    _report(root, 'Waived: "<their words>" (2026-12-28)', age=100)
    reader, last = _reader(_finished(root))
    assert reader == f"Reader: no verdict in {_REPORT}"
    assert last.startswith(_NO_PASS), last


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes here")
def test_tc17_a_named_pipe_in_the_place_of_the_report_is_no_verdict(
    tmp_path: Path,
) -> None:
    root = _hook_change(tmp_path)
    report = root / _REPORT
    report.parent.mkdir(parents=True)
    os.mkfifo(report)
    reader, last = _reader(_finished(root))
    assert reader == f"Reader: no verdict in {_REPORT}"
    assert last.startswith(_NO_PASS), last


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="needs file modes that bind"
)
def test_tc17_a_report_that_cannot_be_read_is_no_verdict(tmp_path: Path) -> None:
    root = _hook_change(tmp_path)
    report = _report(root, "Verdict: pass", age=100)
    report.chmod(0)
    try:
        reader, last = _reader(_finished(root))
    finally:
        report.chmod(0o600)
    assert reader == f"Reader: no verdict in {_REPORT}"
    assert last.startswith(_NO_PASS), last


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="needs file modes that bind"
)
def test_tc40_an_agents_file_that_cannot_be_read_cannot_be_measured(
    tmp_path: Path,
) -> None:
    root = _prompt_repo(tmp_path, "Prompt folders: backend/prompts/\n")
    _lines(root, "backend/prompts/hint.txt", 1)
    _commit_all(root)
    agents = root / "AGENTS.md"
    agents.chmod(0)
    try:
        done = _run(
            root, "--paths", "backend/prompts/hint.txt", "--no-fetch", "--finished"
        )
    finally:
        agents.chmod(0o600)
    size = _size_line(done)
    assert size is not None and size.startswith("Size: could not measure: "), (
        done.stdout
    )
    assert "AGENTS.md cannot be read" in size, size
    reader, last = _reader(done)
    assert reader is not None and reader.startswith("Reader: owed ("), reader
    assert last.startswith(_NO_PASS), last


def test_tc17_the_report_is_no_change_of_its_own_where_git_sees_it(
    tmp_path: Path,
) -> None:
    """A project that does not ignore `.ai/tmp/`: the report is an untracked file in `.`, newer than
    itself never, so a pass can still count."""
    root = _hook_change(tmp_path)
    (root / ".git" / "info" / "exclude").write_text("", encoding="utf-8")
    _report(root, "hooks.json: read.", "Verdict: pass", age=100)
    reader, last = _reader(_finished(root))
    assert reader == f"Reader: pass ({_REPORT})"
    assert last.startswith("Safe to close: no - "), (
        last
    )  # the report itself is uncommitted


_LAST_LINE = "write the verdict as the last line, at the start of a line"


@pytest.mark.parametrize(
    "later",
    [
        ["", "- the second look", "  Verdict: open - the hook runs twice"],
        ["   Waiting for: Bo"],
        ["````", "```", "Verdict: open - the hook runs twice"],
        ["````", "```", "Waiting for: Bo"],
        ["<!--", "Verdict: open - the hook runs twice"],
        ["<!--", "Waiting for: Bo"],
        ["## Round 2", "**Verdict: open - the hook runs twice**"],
        ["## Verdict: open - the hook runs twice"],
        ["- Verdict: open - the hook runs twice"],
        ["2. __Waiting for:__ Bo"],
        ["> `Verdict: open - the hook runs twice`"],
        ["verdict: open - the hook runs twice"],
        ["**Verdict**: open - the hook runs twice"],
        ["__Waiting for__: Bo"],
        ["`Verdict`: open - the hook runs twice"],
        ["**Verdict** : open - the hook runs twice"],
        ["1) Verdict: open - the hook runs twice"],
    ],
    ids=[
        "indented-open",
        "indented-waiting",
        "block-open",
        "block-waiting",
        "comment-open",
        "comment-waiting",
        "bold-open",
        "heading-open",
        "list-open",
        "numbered-waiting",
        "quote-open",
        "small-letters-open",
        "bold-word-open",
        "bold-word-waiting",
        "code-word-open",
        "space-before-colon-open",
        "bracket-number-open",
    ],
)
def test_tc17_a_verdict_below_the_pass_that_does_not_count_makes_it_none(
    tmp_path: Path, later: list[str]
) -> None:
    """A later verdict that does not start at the margin, that a block or an unclosed comment
    holds, or that stands behind Markdown signs or in small letters may be the reader's last
    word: the pass above it does not count, and the line says where to write the verdict."""
    root = _hook_change(tmp_path)
    _report(root, "The hook read.", "Verdict: pass", *later, age=100)
    reader, last = _reader(_finished(root))
    assert reader == f"Reader: no verdict in {_REPORT}: {_LAST_LINE}"
    assert last.startswith(_NO_PASS), last


@pytest.mark.parametrize(
    "lines",
    [
        ["hooks.json read.", "Verdict: pass"],
        [
            "hooks.json read.",
            "Verdict: pass",
            "",
            "The form asks for Verdict: open too.",
        ],
        ["hooks.json read.", "Verdict: pass", "", "**The verdict is above.**"],
        ["hooks.json read.", "Verdict: pass", "", "| Verdict: open | the form |"],
    ],
    ids=["plain", "words-after", "names-the-verdict", "table-cell"],
)
def test_tc17_a_pass_with_no_verdict_below_it_still_counts(
    tmp_path: Path, lines: list[str]
) -> None:
    root = _hook_change(tmp_path)
    _report(root, *lines, age=100)
    reader, _ = _reader(_finished(root))
    assert reader == f"Reader: pass ({_REPORT})"


@pytest.mark.parametrize("named", [".ai/review-rules.md", "uv.lock", "tests/test_a.py"])
def test_tc09_a_base_nothing_differs_from_cannot_be_measured_for_names_that_never_count(
    tmp_path: Path, named: str
) -> None:
    """The commit of the work given as the base, where every task path names a file that never
    counts: nothing differs, so the size is unknown and a reader is owed, not 0 lines and none."""
    root = _seeded_origin(tmp_path, "repo")
    _lines(root, named, 3)
    _commit_all(root)
    head = _head(root)
    done = _run(root, "--paths", named, "--base", "HEAD", "--no-fetch", "--finished")
    assert _size_line(done) == (
        f"Size: could not measure: nothing differs from {head[:8]}: "
        "give an earlier commit, or leave out what the task did not change"
    )
    reader, last = _reader(done)
    assert reader is not None and reader.startswith("Reader: owed ("), reader
    assert last.startswith(_NO_PASS), last


def test_tc09_the_right_base_for_a_name_that_never_counts_still_owes_its_reader(
    tmp_path: Path,
) -> None:
    """Control: the commit before the work, given by hand, measures 0 lines and the rules file
    still owes a reader by its kind."""
    root = _seeded_origin(tmp_path, "repo")
    base = _head(root)
    _lines(root, ".ai/review-rules.md", 3)
    _commit_all(root)
    flags = ("--paths", ".ai/review-rules.md", "--base", base, "--no-fetch")
    done = _run(root, *flags, "--finished")
    assert _size_line(done) == (
        f"Size: 0 lines outside tests, measured from {base[:8]}, given by hand"
    )
    reader, last = _reader(done)
    assert reader == (
        "Reader: owed (text that agents follow: .ai/review-rules.md) by a fresh agent, "
        f"no report at {_REPORT}"
    )
    assert last.startswith(_NO_PASS), last
