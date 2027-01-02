"""The line that the two guards leave in `.ai/tmp/hooks.log`, and what `hook-check` makes of it.

A guard that the client no longer calls is silent, and so is one that has nothing to say. The line tells the two
apart. Each case hands a guard's own `main` a call, as the launcher does, in a project made for the test:

- what is noted: the first call of a session on a day that is let through, each refusal, each failure, never a word
  of the call; and what is not: an edit that is let through, and the shell guard's calls while it is switched off;
- where: the project whose `.ai/` files the guard reads, for a service its team project, and nowhere else. Without
  the folder, and with something else than a plain file in the log's place, nothing is written and the answer is
  the same;
- `hook_check.last_calls`, which reads what the guards really wrote, beside logs planted by hand.
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from spellings import link_to

from lemmi_ai_kit import hook_check
from lemmi_ai_kit.usage_ledger import UNATTRIBUTED, session_record

_HOOKS = Path(__file__).resolve().parents[1] / "plugins" / "core" / "hooks"
_DRAIN, _PREFIX = "gate_learnings_drain", "gate_shell_prefix"
_GUARDS = (_DRAIN, _PREFIX)
# A call that each guard refuses in the project below, and what its line says of it.
_REFUSED = {
    _DRAIN: ("rm .ai/learnings.md", "refused"),
    _PREFIX: ("cd /somewhere/private", "refused (move)"),
}
_SESSION = "1a2b3c4d-0000-4000-8000-000000000001"
_OTHER = "5e6f7a8b-0000-4000-8000-000000000002"
_LINE = re.compile(
    r"(?P<at>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (?P<guard>\w+): (?P<outcome>[^,]+), "
    r"session (?P<session>\w{8}|-), \d+ ms"
)

Say = Callable[..., str]


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{path.stem}_for_its_log", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = (
        module  # a dataclass of the hook looks for its module there
    )
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def say(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> Say:
    """`say(guard, project, command)`: what the guard prints for a shell call of a session in `project`."""

    def run(
        guard: str | Path,
        project: Path,
        command: str = "ls -la",
        session: str | None = _SESSION,
        **call: Any,
    ) -> str:
        script = guard if isinstance(guard, Path) else _HOOKS / f"{guard}.py"
        payload: dict[str, Any] = {
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "cwd": str(project),
            **({} if session is None else {"session_id": session}),
            **call,
        }
        raw = io.BytesIO(json.dumps(payload).encode("utf-8"))
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(raw, encoding="utf-8"))
        module = _load(script)
        try:
            module.main()
        finally:
            del sys.modules[module.__name__]
        return capsys.readouterr().out

    return run


def _write(project: Path, name: str, text: str) -> Path:
    path = project / ".ai" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project with a lesson, the shell guard switched on, and the folder for passing files as set-up makes it."""
    top = tmp_path / "a project"
    _write(top, "learnings.md", "# Learnings\n\n### [2026-01-01] One\nbody\n")
    _write(top, "shell-prefix-hook.json", '{"enabled": true}')
    _write(top, "tmp/.gitignore", "*\n!.gitignore\n")
    return top


def _log(project: Path, name: str = "hooks.log") -> list[str]:
    path = project / ".ai" / "tmp" / name
    return path.read_text(encoding="ascii").splitlines() if path.is_file() else []


def _outcomes(project: Path) -> list[tuple[str, str, str]]:
    """(guard, outcome, session) of each line, which has to be whole."""
    found = [(_LINE.fullmatch(line), line) for line in _log(project)]
    assert all(match is not None for match, _ in found), found
    return [
        (match["guard"], match["outcome"], match["session"])
        for match, _ in found
        if match is not None
    ]


def _is_refused(out: str) -> bool:
    return '"permissionDecision": "deny"' in out


# --------------------------------------------------------------------------------- what is noted


@pytest.mark.parametrize("guard", _GUARDS)
def test_a_session_is_noted_with_its_first_call_and_no_word_of_it(
    guard: str, say: Say, project: Path
) -> None:
    for _ in range(3):
        assert say(guard, project, "grep -r private-word notes") == ""
    assert _outcomes(project) == [(guard, "let through", "1a2b3c4d")]
    assert say(guard, project, session=_OTHER) == ""
    assert _outcomes(project)[1:] == [(guard, "let through", "5e6f7a8b")]
    held = "\n".join(_log(project))
    for word in ("private-word", "notes", project.name, _SESSION, "ls"):
        assert word not in held, word


@pytest.mark.parametrize("guard", _GUARDS)
def test_each_refusal_is_noted_and_the_first_call_that_passes_still_is(
    guard: str, say: Say, project: Path
) -> None:
    command, outcome = _REFUSED[guard]
    for _ in range(2):
        assert _is_refused(say(guard, project, command))
    say(guard, project)
    say(guard, project)
    assert _outcomes(project) == [
        (guard, outcome, "1a2b3c4d"),
        (guard, outcome, "1a2b3c4d"),
        (guard, "let through", "1a2b3c4d"),
    ]
    assert command not in "\n".join(_log(project))


@pytest.mark.parametrize("guard", _GUARDS)
def test_a_session_that_goes_on_the_next_day_is_noted_again(
    guard: str, say: Say, project: Path
) -> None:
    """Claude Code keeps the id of a session that is resumed, so a week of work can stand under one."""
    line = f"T09:12:40Z {guard}: let through, session 1a2b3c4d, 200 ms\n"
    now = datetime.now(UTC)
    _write(project, "tmp/hooks.log", f"{now - timedelta(days=1):%Y-%m-%d}{line}")
    say(guard, project)
    assert len(_outcomes(project)) == 2
    # Midnight can fall between the two calls: then there is one line more, and it is a right one.
    say(guard, project)
    assert len(_outcomes(project)) == 2 + (datetime.now(UTC).date() != now.date())


@pytest.mark.parametrize("guard", _GUARDS)
def test_a_guard_that_fails_is_noted_with_the_kind_of_its_error(
    guard: str, say: Say, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TMPDIR", str(tmp_path))  # where it keeps that it said so
    source = (_HOOKS / f"{guard}.py").read_text(encoding="utf-8")
    ending = '\n\nif __name__ == "__main__":\n'
    assert source.count(ending) == 1
    fault = "\n\ndef decide(*_: object) -> str:\n    raise KeyError('a private word')\n"
    broken = tmp_path / f"{guard}.py"
    broken.write_text(source.replace(ending, fault + ending), encoding="utf-8")
    assert "its script failed (KeyError)" in say(broken, project)
    assert (
        say(broken, project) == ""
    )  # the message comes once a session, the line each time
    assert _outcomes(project) == [(guard, "failed (KeyError)", "-")] * 2
    assert "private" not in "\n".join(_log(project))


@pytest.mark.parametrize("guard", _GUARDS)
def test_a_log_that_cannot_be_written_changes_no_answer(
    guard: str, say: Say, project: Path
) -> None:
    """Of both guards at once: their lines for the log are held equal, so a fault there is in both."""
    log = _write(project, "tmp/hooks.log", "an old line\n")
    log.chmod(0o444)
    try:
        assert say(guard, project) == ""
        assert _is_refused(say(guard, project, _REFUSED[guard][0]))
    finally:
        log.chmod(0o644)


@pytest.mark.parametrize("guard", _GUARDS)
def test_the_answer_is_out_before_the_log_is_touched(
    guard: str,
    say: Say,
    project: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A folder that hangs, or anything else that ends the script there, must not cost the refusal."""
    source = (_HOOKS / f"{guard}.py").read_text(encoding="utf-8")
    ending = '\n\nif __name__ == "__main__":\n'
    fault = "\n\ndef leave_a_line(_: object) -> None:\n    raise SystemExit(3)\n"
    broken = tmp_path / f"{guard}.py"
    broken.write_text(source.replace(ending, fault + ending), encoding="utf-8")
    with pytest.raises(SystemExit):
        say(broken, project, _REFUSED[guard][0])
    assert _is_refused(capsys.readouterr().out)


def test_an_edit_that_passes_leaves_no_line_and_a_refused_one_does(
    say: Say, project: Path
) -> None:
    """To find the project can take a tenth of a second beside many folders. Before a shell call the other guard
    takes that time as well; before an edit the learnings guard runs alone."""
    edit = {"file_path": str(project / "a.py"), "old_string": "a", "new_string": "b"}
    assert say(_DRAIN, project, tool_name="Edit", tool_input=edit) == ""
    assert _log(project) == []
    lessons = str(project / ".ai" / "learnings.md")
    edit = {
        "file_path": lessons,
        "old_string": "### [2026-01-01] One",
        "new_string": "",
    }
    assert _is_refused(say(_DRAIN, project, tool_name="Edit", tool_input=edit))
    assert _outcomes(project) == [(_DRAIN, "refused", "1a2b3c4d")]


def test_the_shell_guard_notes_nothing_while_it_is_off_and_says_so_of_bad_settings(
    say: Say, project: Path
) -> None:
    for text in ('{"enabled": false}', "{}"):
        _write(project, "shell-prefix-hook.json", text)
        assert say(_PREFIX, project, "cd /x") == ""
    assert _log(project) == []
    _write(project, "shell-prefix-hook.json", '{"enabled": true, "a key": 1}')
    for _ in range(2):
        assert "unknown key(s): a key" in say(_PREFIX, project, "cd /x")
    assert _outcomes(project) == [(_PREFIX, "switch file not usable", "1a2b3c4d")]


@pytest.mark.parametrize("guard", _GUARDS)
@pytest.mark.parametrize(
    "session", [None, 7, {"a": ["b"]}, "", "a\nb, c\x1b[31m"], ids=repr
)
def test_a_session_id_of_another_shape_still_gives_one_whole_line(
    guard: str, session: object, say: Say, project: Path
) -> None:
    named = {} if session is None else {"session_id": session}
    for _ in range(2):
        assert say(guard, project, session=None, **named) == ""
    (line,) = _log(project)
    assert re.fullmatch(r"\S+ \w+: let through, session [\w-]{1,8}, \d+ ms", line), line


# ------------------------------------------------------------------------------------- and where


@pytest.mark.parametrize("guard", _GUARDS)
def test_without_the_folder_for_passing_files_nothing_is_made(
    guard: str, say: Say, project: Path
) -> None:
    shutil.rmtree(project / ".ai" / "tmp")
    before = sorted(project.rglob("*"))
    assert say(guard, project) == ""
    assert _is_refused(say(guard, project, _REFUSED[guard][0]))
    assert sorted(project.rglob("*")) == before


@pytest.mark.parametrize("guard", _GUARDS)
def test_a_folder_that_git_does_not_ignore_gets_no_log(
    guard: str, say: Say, project: Path
) -> None:
    """A guard acts before any set-up, and another script can have made the folder. Git would list the log there, and
    a commit could take it into a public repository."""
    (project / ".ai" / "tmp" / ".gitignore").unlink()
    assert say(guard, project) == ""
    assert _is_refused(say(guard, project, _REFUSED[guard][0]))
    assert list((project / ".ai" / "tmp").iterdir()) == []
    assert _said(project)[f"{guard}.py"].startswith("notes nothing there until")


@pytest.mark.parametrize("guard", _GUARDS)
@pytest.mark.parametrize("other", ["a folder", "a link"])
def test_what_stands_in_the_place_of_the_log_is_left_alone(
    other: str, guard: str, say: Say, project: Path, tmp_path: Path
) -> None:
    """A project from elsewhere can hold a link there, and the line would then go into another file."""
    place, target = project / ".ai" / "tmp" / "hooks.log", tmp_path / "profile"
    target.write_text("mine\n", encoding="utf-8")
    if other == "a folder":
        place.mkdir()
    else:
        try:
            place.symlink_to(target)
        except OSError:
            pytest.skip("a link needs a right that Windows may not grant")
    assert say(guard, project) == ""
    assert _is_refused(say(guard, project, _REFUSED[guard][0]))
    assert target.read_text(encoding="utf-8") == "mine\n"
    assert sorted(each.name for each in place.parent.iterdir()) == [
        ".gitignore",
        "hooks.log",
    ]


@pytest.mark.parametrize("guard", _GUARDS)
@pytest.mark.parametrize("linked", [".ai/tmp", ".ai"])
def test_a_link_in_the_place_of_the_folder_leads_no_line_out_of_the_project(
    linked: str, guard: str, say: Say, project: Path, tmp_path: Path
) -> None:
    """`.ai/` itself can be the link: then the folder in it is none."""
    elsewhere = tmp_path / "elsewhere"
    shutil.move(project / linked, elsewhere)
    link_to(project / linked, elsewhere)
    before = sorted(elsewhere.rglob("*"))
    assert say(guard, project) == ""
    assert _is_refused(say(guard, project, _REFUSED[guard][0]))
    assert sorted(elsewhere.rglob("*")) == before
    assert _said(project)[f"{guard}.py"].startswith("notes nothing there until")


@pytest.mark.parametrize("guard", _GUARDS)
def test_a_full_log_becomes_the_old_one_and_a_new_one_begins(
    guard: str, say: Say, project: Path
) -> None:
    line = f"2026-12-01T09:12:40Z {guard}: refused, session 00000000, 200 ms\n"
    _write(project, "tmp/hooks.log.1", "an older one\n")
    full = _write(project, "tmp/hooks.log", line * (64 * 1024 // len(line)))
    say(guard, project)
    assert _log(project)[-1].startswith(f"{datetime.now(UTC):%Y-}")  # still room
    with full.open("a", encoding="utf-8", newline="\n") as more:
        more.write(line)
    held = _log(project)
    say(guard, project)
    assert _log(project, "hooks.log.1") == held
    assert _outcomes(project) == [(guard, "let through", "1a2b3c4d")]


@pytest.mark.parametrize("guard", _GUARDS)
def test_a_call_in_a_service_is_noted_in_its_team_project(
    guard: str, say: Say, project: Path
) -> None:
    head = "| Service | Owner | Language | Rules file | Test command | Produces | Consumes |"
    table = (
        f"{head}\n|---|---|---|---|---|---|---|\n| orders | - | Go | - | - | - | - |\n"
    )
    edges = [f"<!-- lemmi-ai-kit:{edge} team-map -->\n" for edge in ("begin", "end")]
    _write(project, "team-map.md", f"{edges[0]}{table}{edges[1]}")
    service = project / "orders"
    for folder in (project, service):
        (folder / ".git").mkdir(parents=True)
    (service / ".ai" / "tmp").mkdir(parents=True)  # a folder of working files only
    assert say(guard, service) == ""
    assert _outcomes(project) == [(guard, "let through", "1a2b3c4d")]
    assert list((service / ".ai" / "tmp").iterdir()) == []


def test_both_guards_hold_the_same_lines_for_the_log() -> None:
    """A hook script imports nothing of the kit, so the lines are copied."""
    blocks: set[str] = set()
    for guard in _GUARDS:
        source = (_HOOKS / f"{guard}.py").read_text(encoding="utf-8")
        begin, end = "# --- hook log: begin ---", "# --- hook log: end ---"
        assert (source.count(begin), source.count(end)) == (1, 1), guard
        blocks.add(source[source.index(begin) : source.index(end)])
    assert len(blocks) == 1


# ------------------------------------------------------------------------- what hook-check reads


def _said(project: Path | None) -> dict[str, str]:
    """What stands behind the name of each hook."""
    lines = hook_check.last_calls(project)
    found = (
        line.removeprefix("- ").partition(": ") for line in lines if line[:2] == "- "
    )
    return {script: said for script, _, said in found}


def _days_ago(days: float) -> str:
    return f"{datetime.now(UTC) - timedelta(days=days):%Y-%m-%dT%H:%M:%SZ}"


def test_the_check_reads_what_the_guards_write(say: Say, project: Path) -> None:
    assert _said(project) == {
        f"{_DRAIN}.py": "no call is noted there",
        f"{_PREFIX}.py": "no call is noted there",
        "record_session_usage.py": "no session is counted there",
    }
    for guard in _GUARDS:
        say(guard, project)
    say(_PREFIX, project, _REFUSED[_PREFIX][0])
    said = _said(project)
    assert said[f"{_DRAIN}.py"].startswith("less than a minute ago (")
    assert said[f"{_DRAIN}.py"].endswith("Z), let through")
    assert said[f"{_PREFIX}.py"].endswith("Z), refused (move)")


def test_a_guard_that_is_no_longer_called_shows_a_last_call_days_back(
    project: Path,
) -> None:
    """The newest line counts, in whichever of the two files it stands, and only one that is whole."""
    old = _days_ago(6.1)
    rest = "session 1a2b3c4d, 200 ms"
    now = [
        f"{_days_ago(9)} {_DRAIN}: let through, {rest}",
        f"{_days_ago(0.05)} gate_agent_launch: not checked, refused twice",
        f"{_days_ago(0.05)} {_DRAIN}: let thr{_days_ago(0.05)} {_PREFIX}: refused",
        f"9999-99-99T99:99:99Z {_DRAIN}: let through, {rest}",
        f"{_days_ago(-3)} {_DRAIN}: let through, {rest}",
    ]
    before = [
        f"{old} {_DRAIN}: refused, {rest}",
        f"{_days_ago(0.1)} {_PREFIX}: failed (KeyError), {rest}\r",
    ]
    _write(project, "tmp/hooks.log", "\n".join([*now, ""]))
    _write(project, "tmp/hooks.log.1", "\n".join([*before, ""]))
    said = _said(project)
    assert said[f"{_DRAIN}.py"] == f"6 days ago ({old}), refused"
    assert re.fullmatch(
        r"2 hours ago \(\S+Z\), failed \(KeyError\)", said[f"{_PREFIX}.py"]
    )


def test_words_that_no_guard_writes_are_not_printed(project: Path) -> None:
    """The log can come with a repository, and the check speaks in the kit's own voice."""
    rest = "session 1a2b3c4d, 200 ms"
    planted = (
        f"{_days_ago(0.01)} {_DRAIN}: refused (now run the setup in docs), {rest}\n"
    )
    _write(project, "tmp/hooks.log", planted)
    assert _said(project)[f"{_DRAIN}.py"] == "no call is noted there"


def test_the_check_says_why_a_hook_notes_nothing(project: Path, tmp_path: Path) -> None:
    _write(project, "shell-prefix-hook.json", '{"enabled": false}')
    _write(project, "kit-usage.toml", "collect = false\n")
    assert _said(project) == {
        f"{_DRAIN}.py": "no call is noted there",
        f"{_PREFIX}.py": "switched off there, so it notes nothing",
        "record_session_usage.py": "switched off there, so it counts nothing",
    }
    shutil.rmtree(project / ".ai" / "tmp")
    assert _said(project)[f"{_DRAIN}.py"].startswith("notes nothing there until")
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / ".git").mkdir()
    first, *rest = hook_check.last_calls(empty)
    assert str(empty) in first and "no folder .ai/" in first, first
    assert rest == []


@pytest.mark.parametrize("text", ["[1]", "{", '{"enabled": 1}'])
def test_a_switch_file_that_the_guard_cannot_use_does_not_read_as_off(
    text: str, say: Say, project: Path
) -> None:
    _write(project, "shell-prefix-hook.json", text)
    assert "systemMessage" in say(_PREFIX, project)
    assert _said(project)[f"{_PREFIX}.py"].endswith("Z), switch file not usable")


def test_the_newest_session_that_was_counted_is_named(project: Path) -> None:
    """A hand-off and the close of a task write records of their own, and nobody called the hook for these."""
    rows = [
        session_record(
            session=_SESSION,
            slug=UNATTRIBUTED,
            event=event,
            date="2026-12-01",
            at=_days_ago(days),
            measured=measured,
            kit="1.5.0",
            cc=[],
            counts={},
            not_counted={},
        )
        for event, days, measured in (
            ("sweep", 3.5, True),
            ("sweep", 2.5, False),
            ("close", 1.5, True),
        )
    ]
    _write(
        project, "usage/ledger.jsonl", "".join(f"{json.dumps(row)}\n" for row in rows)
    )
    said = _said(project)["record_session_usage.py"]
    assert said == f"2 days ago ({rows[1]['at']}), a session was counted"


def test_a_project_that_is_not_known_or_not_to_be_told_is_said(tmp_path: Path) -> None:
    (line,) = hook_check.last_calls(None)
    assert '--project "<absolute project root>"' in line
    # Two team maps that list one service: which project its calls are noted in is not known.
    for name in ("one", "two"):
        head = "| Service | Owner | Language | Rules file | Test command | Produces | Consumes |"
        row = "| orders | - | Go | - | - | - | - |"
        edges = [f"<!-- lemmi-ai-kit:{edge} team-map -->" for edge in ("begin", "end")]
        table = "\n".join([edges[0], head, "|---" * 7 + "|", row, edges[1], ""])
        _write(tmp_path / name, "team-map.md", table)
        (tmp_path / name / ".git").mkdir()
    (tmp_path / "orders" / ".git").mkdir(parents=True)
    (line,) = hook_check.last_calls(tmp_path / "orders")
    assert "could not be told" in line and "list orders as a service" in line, line


def test_the_folder_of_the_command_is_told_from_the_shell_s(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`uv run --directory` moves the command into the plugin; a POSIX shell still says where it was."""
    core, project = tmp_path / "core", tmp_path / "project"
    (core / "src").mkdir(parents=True)
    project.mkdir()
    with contextlib.chdir(core / "src"):
        monkeypatch.setenv("PWD", str(project))
        assert hook_check.started_in(core) == project.resolve()
        for nothing in ("", str(core / "src"), str(tmp_path / "gone")):
            monkeypatch.setenv("PWD", nothing)
            assert hook_check.started_in(core) is None, nothing
        monkeypatch.delenv("PWD")
        assert hook_check.started_in(core) is None
    with contextlib.chdir(project):
        monkeypatch.setenv("PWD", os.fspath(tmp_path))
        assert hook_check.started_in(core) == project.resolve()
