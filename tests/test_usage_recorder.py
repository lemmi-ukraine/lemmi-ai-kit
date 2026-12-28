"""`usage_recorder` counts each ended session once, by itself, when the next one opens.

Each test plants transcripts in a session folder of its own, sets their times, and starts the hook
script as Claude Code does: a process that gets the hook's input on stdin. What it did is read from
the ledger it wrote.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from lemmi_ai_kit import usage_recorder, usage_sweep
from lemmi_ai_kit.usage_ledger import (
    append_records,
    ledger_path,
    only_recorder,
    read_ledger,
)
from lemmi_ai_kit.usage_sweep import sweep_usage

_HOOK = (
    Path(__file__).resolve().parents[1] / "plugins/core/hooks/record_session_usage.py"
)
_A = "aaaaaaaa-0000-4000-8000-000000000001"
_B = "bbbbbbbb-0000-4000-8000-000000000002"
_NOW = "cccccccc-0000-4000-8000-000000000003"
_HOUR = 3600.0


class _Place(NamedTuple):
    project: Path
    store: Path
    home: Path

    def session(self, name: str, *tools: str, quiet: float = _HOUR) -> Path:
        """A transcript with one operator turn and one call of each of `tools`, last written
        `quiet` seconds ago."""
        path = self.store / f"{name}.jsonl"
        stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        calls: list[dict[str, object]] = [
            {"type": "tool_use", "id": f"toolu_{n}", "name": tool, "input": {}}
            for n, tool in enumerate(tools)
        ]
        rows: list[dict[str, Any]] = [
            {"type": "user", "message": {"role": "user", "content": "PRIVATE WORDS"}},
            {
                "type": "assistant",
                "message": {"id": "msg_1", "role": "assistant", "content": calls},
            },
        ]
        common = {"sessionId": name, "timestamp": stamp, "cwd": str(self.project)}
        path.write_text(
            "".join(
                json.dumps({**row, **common, "uuid": f"{name}-{n}"}) + "\n"
                for n, row in enumerate(rows)
            )
        )
        then = time.time() - quiet
        os.utime(path, (then, then))
        return path

    def event(self) -> dict[str, object]:
        """The hook's input when a new session opens."""
        return {
            "session_id": _NOW,
            "transcript_path": str(self.store / f"{_NOW}.jsonl"),
            "cwd": str(self.project),
        }

    def start(self, said: bytes | None = None) -> "subprocess.CompletedProcess[bytes]":
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        env.pop("CLAUDE_PROJECT_DIR", None)
        return subprocess.run(
            [sys.executable, "-B", "-E", "-P", str(_HOOK)],
            input=json.dumps(self.event()).encode() if said is None else said,
            cwd=self.project,
            env=env,
            capture_output=True,
            timeout=120,
            check=False,
        )

    def records(self) -> list[dict[str, Any]]:
        return [dict(record) for record in read_ledger(self.project).records]


@pytest.fixture
def place(tmp_path: Path) -> _Place:
    project = tmp_path / "project"
    (project / ".ai").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    home = tmp_path / "home"
    return _Place(project, _store(home, project), home)


def _store(home: Path, folder: Path) -> Path:
    """The folder where Claude Code keeps the transcripts of `folder`."""
    name = "".join(c if c.isascii() and c.isalnum() else "-" for c in str(folder))
    store = home / ".claude" / "projects" / name
    store.mkdir(parents=True)
    return store


def _worktree(place: _Place, where: str) -> _Place:
    """The place of a new worktree at `where`, a path relative to the project's folder."""
    who = ("-c", "user.name=a", "-c", "user.email=a@example.invalid")
    git = ("git", "-C", str(place.project), *who)
    folder = (place.project / where).resolve()
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    command = [*git, "worktree", "add", "-q", "--detach", str(folder)]
    subprocess.run(command, check=True)
    return _Place(folder, _store(place.home, folder), place.home)


def test_the_next_start_counts_each_ended_session_once(place: _Place) -> None:
    place.session(_A, "Bash", "Read")
    place.session(_B, "Skill", quiet=2 * _HOUR)
    done = place.start()
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    found = place.records()
    assert [(r["session"], r["event"], r["slug"], r["measured"]) for r in found] == [
        (_B, "sweep", "unattributed", True),
        (_A, "sweep", "unattributed", True),
    ]
    assert found[1]["counts"]["tools"]["main"] == {"Bash": 1, "Read": 1}
    place.start()
    assert len(place.records()) == 2


def test_an_open_session_waits_and_one_that_went_on_is_counted_again(
    place: _Place,
) -> None:
    place.session(_NOW, "Bash")  # the session that opens
    place.session(_A, "Bash", quiet=usage_recorder.QUIET_SECONDS / 2)
    place.start()
    assert place.records() == []
    path = place.session(_A, "Bash")
    place.start()
    # Its record is moved an hour back, and the session goes on with one more call.
    ledger = ledger_path(place.project)
    (row,) = place.records()
    row["at"] = "2026-01-01T00:00:00Z"
    ledger.write_text(json.dumps(row, separators=(",", ":")) + "\n")
    assert place.session(_A, "Bash", "Read") == path
    place.start()
    assert [sorted(r["counts"]["tools"]["main"]) for r in place.records()] == [
        ["Bash"],
        ["Bash", "Read"],
    ]


def test_a_newer_record_keeps_the_task_of_the_older_one(place: _Place) -> None:
    place.session(_A, "Bash")
    place.start()
    (row,) = place.records()
    row |= {"slug": "refund-status", "event": "close", "at": "2026-01-01T00:00:00Z"}
    ledger_path(place.project).write_text(json.dumps(row, separators=(",", ":")) + "\n")
    place.start()
    assert [r["slug"] for r in place.records()] == ["refund-status"] * 2


def test_the_sweep_gives_a_counted_session_its_task_once_a_handoff_names_it(
    place: _Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    place.session(_A, "Bash")
    place.start()
    notes = place.project / ".ai" / "handoffs"
    notes.mkdir()
    (notes / "2026-01-02-refund-status.md").write_text(
        f"# Hand-off\n\nTask: refund-status\nSessions: {_A}\n\n## State\n"
    )
    monkeypatch.setenv("HOME", str(place.home))
    monkeypatch.setenv("USERPROFILE", str(place.home))
    today = datetime.now(UTC).date()
    for _ in range(2):
        sweep_usage(project=str(place.project), since=date(2026, 1, 1), until=today)
    assert [r["slug"] for r in place.records()] == ["unattributed", "refund-status"]


def test_no_words_of_a_session_stay(place: _Place) -> None:
    place.session(_A, "Bash")
    place.start()
    left = [path for path in (place.project / ".ai").rglob("*") if path.is_file()]
    assert ledger_path(place.project) in left
    assert not [path for path in left if b"PRIVATE" in path.read_bytes()]
    assert not (place.project / ".ai/tmp/usage-recorder").exists()
    status = subprocess.run(
        ["git", "-C", str(place.project), "status", "--short", "-uall"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert status.stdout.split() == ["??", ".ai/usage/.gitignore"]


@pytest.mark.skipif(os.name == "nt", reason="the planted program is a shell script")
@pytest.mark.parametrize("route", ["file monitor", "missing object"])
def test_the_projects_git_settings_start_no_program(place: _Place, route: str) -> None:
    """Both ways a cloned project's `.git` can make a git call that only reads start a program;
    the same call without the guard starts it, so the plant works."""
    ran = place.home / "ran"
    program = place.home / "program"
    program.write_text(f"#!/bin/sh\necho ran >> '{ran}'\nexit 1\n")
    program.chmod(0o755)

    def git(*args: str) -> str:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        command = ["git", "-C", str(place.project), *args]
        done = subprocess.run(
            command, env=env, capture_output=True, text=True, check=False
        )
        return done.stdout.strip()

    if route == "file monitor":
        git("config", "core.fsmonitor", str(program))
        git("add", "-A")
    else:
        git("config", "core.repositoryformatversion", "1")
        git("config", "extensions.partialClone", "origin")
        git("config", "remote.origin.url", "ssh://example.invalid/x")
        git("config", "remote.origin.promisor", "true")
        git("config", "core.sshCommand", str(program))
        lacking = f"100644,{'1' * 40},.ai/usage/.gitignore"
        git("update-index", "--add", "--cacheinfo", lacking)
        git("update-index", "--skip-worktree", ".ai/usage/.gitignore")
    ran.unlink(missing_ok=True)
    git("check-ignore", "-q", "--", ".ai/usage/ledger.jsonl")
    assert ran.exists()
    ran.unlink()
    place.session(_A, "Bash")
    assert place.start().returncode == 0
    assert not ran.exists()


@pytest.mark.parametrize("text", ["collect = false\n", 'collect = "no"\n', "collect ="])
def test_switched_off_nothing_is_counted(place: _Place, text: str) -> None:
    (place.project / ".ai/kit-usage.toml").write_text(text)
    place.session(_A, "Bash")
    place.start()
    assert not (place.project / ".ai/usage").exists()


def test_a_folder_without_the_kit_is_left_alone(place: _Place) -> None:
    (place.project / ".ai").rmdir()
    place.session(_A, "Bash")
    assert place.start().returncode == 0
    assert not (place.project / ".ai").exists()


@pytest.mark.parametrize("said", [b"", b"{", b"[]", b"{}", b"\xff"])
def test_an_input_it_cannot_use_does_nothing_and_says_nothing(
    place: _Place, said: bytes
) -> None:
    place.session(_A, "Bash")
    done = place.start(said)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    assert place.records() == []


def test_a_second_recorder_leaves_at_once(place: _Place) -> None:
    place.session(_A, "Bash")
    with only_recorder(place.project) as alone:
        assert alone
        place.start()
        assert place.records() == []
    place.start()
    assert len(place.records()) == 1


def test_a_session_that_cannot_be_measured_is_tried_once(
    place: _Place, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Once with no operator turn, which the extractor names itself, once with an extractor that
    fails. The sweep of the retrospective tries both again."""
    empty = place.session(_A)
    empty.write_text("{}\n")
    then = time.time() - _HOUR
    os.utime(empty, (then, then))
    for _ in range(2):
        place.start()
    assert [(r["session"], r["measured"]) for r in place.records()] == [(_A, False)]

    place.session(_B, "Bash")
    calls = tmp_path / "calls"
    failing = tmp_path / "failing.py"
    failing.write_text(f"open({str(calls)!r}, 'a').write('x')\nraise SystemExit(1)\n")
    monkeypatch.setattr(usage_sweep, "EXTRACTOR", failing)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    for _ in range(2):
        usage_recorder.record_ended(place.event(), time.time())
    assert calls.read_text() == "x"
    assert [(r["session"], r["measured"]) for r in place.records()] == [
        (_A, False),
        (_B, False),
    ]


def test_a_stopped_run_leaves_whole_records_and_the_next_start_does_the_rest(
    place: _Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (_A, _B):
        place.session(name, "Bash")

    def stop_after_one(folder: Path, decide: Any) -> Any:
        append_records(folder, decide)
        raise KeyboardInterrupt

    monkeypatch.setattr(usage_recorder, "append_records", stop_after_one)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    with pytest.raises(KeyboardInterrupt):
        usage_recorder.record_ended(place.event(), time.time())
    assert len(place.records()) == 1
    place.start()
    assert sorted(r["session"] for r in place.records()) == [_A, _B]


def test_a_projects_own_files_are_not_run(place: _Place) -> None:
    ran = place.home / "ran"
    (place.project / "json.py").write_text(f"open({str(ran)!r}, 'w').close()\n")
    place.session(_A, "Bash")
    place.start()
    assert not ran.exists()
    assert len(place.records()) == 1


def test_git_ignores_the_readers_output(
    place: _Place, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """What `git add -A` would take while the session reader works, or after a hard kill."""
    seen = tmp_path / "seen"
    reader = tmp_path / "reader.py"
    reader.write_text(
        "import pathlib, subprocess, sys\n"
        "out = pathlib.Path(sys.argv[2])\n"
        "out.mkdir(parents=True, exist_ok=True)\n"
        "(out / 'page.md').write_text('PRIVATE')\n"
        "command = ['git', 'status', '--short', '-uall']\n"
        f"pathlib.Path({str(seen)!r}).write_bytes(subprocess.check_output(command))\n"
    )
    monkeypatch.setattr(usage_sweep, "EXTRACTOR", reader)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    place.session(_A, "Bash")
    usage_recorder.record_ended(place.event(), time.time())
    assert seen.read_text().split() == ["??", ".ai/usage/.gitignore"]


def test_a_persons_own_ignore_file_is_never_changed(place: _Place) -> None:
    rule = place.project / ".ai/usage/.gitignore"
    rule.parent.mkdir()
    rule.write_text("other\n")
    place.session(_A, "Bash")
    place.start()
    assert rule.read_text() == "other\n"
    assert place.records() == []


@pytest.mark.skipif(os.name == "nt", reason="a link needs a right on Windows")
@pytest.mark.parametrize("git", [True, False])
@pytest.mark.parametrize(
    ("where", "counted"),
    [
        (".ai", 0),
        (".ai/usage", 0),
        (".ai/usage/ledger.jsonl", 0),
        (".ai/usage/ledger.jsonl.lock", 0),
        (".ai/usage/recorder.lock", 0),
        (".ai/tmp", 0),
        (".ai/tmp/usage-recorder", 0),
        # Inside the counter's own folder, which each run makes anew.
        (".ai/tmp/usage-recorder/.gitignore", 1),
        (".ai/tmp/usage-recorder/sessions", 1),
    ],
)
def test_a_link_leads_the_counter_nowhere(
    place: _Place, tmp_path: Path, where: str, counted: int, git: bool
) -> None:
    """A cloned project can hold a link, here to the same place in a folder outside of it."""
    other = tmp_path / "other"
    output = other / ".ai/tmp/usage-recorder"
    (output / "sessions").mkdir(parents=True)
    (other / ".ai/usage").mkdir()
    (other / ".ai/usage/ledger.jsonl").touch()
    for name in (".gitignore", "aggregate.json", "sessions/notes.md"):
        (output / name).write_text("mine\n")

    def outside() -> dict[Path, bytes]:
        return {p: p.read_bytes() for p in other.rglob("*") if p.is_file()}

    before = outside()
    (place.project / ".ai").rmdir()
    if not git:
        shutil.rmtree(place.project / ".git")
    link = place.project / where
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(other / where)
    (place.project / ".ai").mkdir(exist_ok=True)
    place.session(_A, "Bash")
    done = place.start()
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    assert outside() == before
    assert len(place.records()) == counted


@pytest.mark.parametrize(
    "where", [".ai", ".ai/usage", ".ai/tmp", ".ai/tmp/usage-recorder"]
)
def test_a_file_in_a_folders_place_stays(place: _Place, where: str) -> None:
    (place.project / ".ai").rmdir()
    file = place.project / where
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("mine\n")
    place.session(_A, "Bash")
    done = place.start()
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    assert file.read_text() == "mine\n"
    assert not ledger_path(place.project).exists()


@pytest.mark.parametrize("where", ["../beside", ".claude/worktrees/w1"])
def test_the_sessions_of_every_worktree_are_counted_in_the_main_folder(
    place: _Place, where: str
) -> None:
    """From a start in either; also where `.ai/` is committed, so that the worktree holds one."""
    worktree = _worktree(place, where)
    (worktree.project / ".ai").mkdir()
    place.session(_A, "Bash")
    worktree.session(_B, "Read", quiet=2 * _HOUR)
    worktree.start()
    assert [r["session"] for r in place.records()] == [_B, _A]
    assert worktree.records() == []
    place.start()
    assert len(place.records()) == 2


def test_a_worktree_that_claude_code_removed_is_still_counted(place: _Place) -> None:
    folder = place.project / ".claude/worktrees/w1"
    _Place(folder, _store(place.home, folder), place.home).session(_A, "Bash")
    place.start()
    assert [r["session"] for r in place.records()] == [_A]


def test_a_worktree_counts_its_own_where_the_main_folder_has_no_kit(
    place: _Place,
) -> None:
    worktree = _worktree(place, "../beside")
    (place.project / ".ai").rename(worktree.project / ".ai")
    place.session(_A, "Bash")
    worktree.session(_B, "Read")
    worktree.start()
    assert [r["session"] for r in worktree.records()] == [_B]
    assert not (place.project / ".ai").exists()


@pytest.mark.skipif(os.name == "nt", reason="a link needs a right on Windows")
def test_a_folder_that_is_a_link_in_the_main_folder_only_leads_the_counter_nowhere(
    place: _Place, tmp_path: Path
) -> None:
    """A real folder in a worktree and a link in the main folder, to a folder with `.ai/`: the
    start in the worktree's folder counts in that folder, never through the link."""
    worktree = _worktree(place, "../beside")
    other = tmp_path / "other"
    (other / ".ai/tmp/usage-recorder").mkdir(parents=True)
    (other / ".ai/tmp/usage-recorder/notes.md").write_text("mine\n")
    (place.project / "sub").symlink_to(other)
    folder = worktree.project / "sub"
    (folder / ".ai").mkdir(parents=True)
    sub = _Place(folder, _store(place.home, folder), place.home)
    sub.session(_A, "Bash")

    def outside() -> dict[Path, bytes | None]:
        return {p: p.read_bytes() if p.is_file() else None for p in other.rglob("*")}

    before = outside()
    done = sub.start()
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    assert outside() == before
    assert [r["session"] for r in sub.records()] == [_A]


def test_a_file_whose_name_is_no_session_id_is_never_due(place: _Place) -> None:
    """No record can name `notes.jsonl`, so it would be read at every start."""
    place.session("notes", "Bash")
    place.session(_A, "Bash")
    due = usage_recorder.due_sessions([place.store], _NOW, [], time.time())
    assert [path.stem for path in due] == [_A]


def test_a_project_that_ignores_the_ledger_by_name_does_not_see_the_counters_lock(
    place: _Place,
) -> None:
    """A project set up by an older kit, with rules for the ledger and its lock alone."""
    (place.project / ".gitignore").write_text(".ai/usage/ledger.jsonl*\n")
    place.session(_A, "Bash")
    place.start()
    seen = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=place.project,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert sorted(seen) == ["?? .ai/usage/.gitignore", "?? .gitignore"]
    assert [r["session"] for r in place.records()] == [_A]


def test_switched_off_during_a_run_it_stops_before_the_next_session(
    place: _Place, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A person who writes `collect = false` while a long first run goes on."""
    switch = place.project / ".ai/kit-usage.toml"
    reader = tmp_path / "reader.py"
    reader.write_text(
        f"open({str(switch)!r}, 'w').write('collect = false\\n')\nraise SystemExit(1)\n"
    )
    monkeypatch.setattr(usage_sweep, "EXTRACTOR", reader)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    place.session(_A, "Bash")
    place.session(_B, "Bash", quiet=2 * _HOUR)
    usage_recorder.record_ended(place.event(), time.time())
    assert [(r["session"], r["measured"]) for r in place.records()] == [(_B, False)]
