"""The gate in front of a session's first helper (`plugins/orchestration/hooks/gate_agent_launch.py`).

Every case starts the script as the launcher does, by its path, with a payload on stdin, in a planted
project with a planted record of the session. The registered command itself is started once in each shell
that is here. The record's rows have the form that Claude Code 2.1.358 writes (2026-12-30).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from test_hook_registration import (
    _SHELLS,  # pyright: ignore[reportPrivateUsage]
    _claude_only_file,  # pyright: ignore[reportPrivateUsage]
    _execute,  # pyright: ignore[reportPrivateUsage]
    _imported_modules,  # pyright: ignore[reportPrivateUsage]
    _Job,  # pyright: ignore[reportPrivateUsage]
    _modules_of_a_start,  # pyright: ignore[reportPrivateUsage]
    _need,  # pyright: ignore[reportPrivateUsage]
    _not_standard,  # pyright: ignore[reportPrivateUsage]
    _over_its_ceiling,  # pyright: ignore[reportPrivateUsage]
    _own_error_block,  # pyright: ignore[reportPrivateUsage]
)

_ROOT = Path(__file__).resolve().parents[1]
_PACK = _ROOT / "plugins" / "orchestration"
_SCRIPT = _PACK / "hooks" / "gate_agent_launch.py"
# The most modules one start of it may load, counted and dated as `_LOADS` of test_hook_registration.py is.
_CEILING = 43
_REGISTERED = _PACK / "hooks" / "claude-code-hooks.json"
_SWITCH = ".ai/agent-launch-hook.json"
_ON = {"enabled": True, "skills": ["orchestrate"]}
_SECRET = "a text of the call"


def _row(kind: str, content: object) -> dict[str, object]:
    return {"type": kind, "message": {"role": kind, "content": content}}


def _call(name: str, **given: str) -> dict[str, object]:
    block = {"type": "tool_use", "id": "toolu_1", "name": name, "input": given}
    return _row("assistant", [block])


_ASKED = _row("user", "Split this work up.")
_LOADED = _call("Skill", skill="lemmi-ai-kit-orchestration:orchestrate")
_TYPED = "<command-message>x</command-message>\n<command-name>/{}</command-name>"


def _result(text: str, **more: object) -> dict[str, object]:
    """What a tool gave back, as a turn of the person. A refusal by a hook has `is_error` in it."""
    return _row("user", [{"type": "tool_result", "content": text, **more}])


class _Project:
    """A planted project, with `.ai/tmp/`, and the record of one session in it."""

    def __init__(self, base: Path) -> None:
        self.folder = base / "a project"
        self.record = base / "record.jsonl"
        (self.folder / ".ai" / "tmp").mkdir(parents=True)
        self.said(_ASKED)

    def switch(self, content: object) -> None:
        text = content if isinstance(content, str) else json.dumps(content)
        (self.folder / _SWITCH).write_text(text, encoding="utf-8")

    def said(self, *rows: object) -> None:
        lines = (row if isinstance(row, str) else json.dumps(row) for row in rows)
        self.record.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def payload(self, tool: str = "Agent", **more: object) -> dict[str, object]:
        return {
            "session_id": "s-1",
            "transcript_path": str(self.record),
            "cwd": str(self.folder),
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": {"prompt": _SECRET},
            **more,
        }

    def ask(self, stdin: object, start: Path | None = None) -> dict[str, Any]:
        """The hook's reply to one call, {} for none. It exits 0 and says nothing on stderr, always."""
        raw = stdin if isinstance(stdin, bytes) else json.dumps(stdin).encode("utf-8")
        done = subprocess.run(
            [sys.executable, "-B", str(_SCRIPT)],
            input=raw,
            capture_output=True,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(start or self.folder)},
            timeout=60,
            check=False,
        )
        assert (done.returncode, done.stderr) == (0, b""), done.stderr[-500:]
        reply: dict[str, Any] = json.loads(done.stdout) if done.stdout else {}
        return reply.get("hookSpecificOutput", reply)

    def log(self) -> list[str]:
        path = self.folder / ".ai" / "tmp" / "hooks.log"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


@pytest.fixture
def project(tmp_path: Path) -> _Project:
    return _Project(tmp_path)


# ------------------------------------------------------------------------------ the skills first


@pytest.mark.parametrize("tool", ["Agent", "Task", "Workflow"])
def test_a_helper_is_held_back_until_the_skill_is_loaded(
    project: _Project, tool: str
) -> None:
    project.switch(_ON)
    held = project.ask(project.payload(tool))
    assert held["permissionDecision"] == "deny"
    assert "Not loaded yet: orchestrate." in held["permissionDecisionReason"]
    assert _SECRET not in str(held)
    project.said(_ASKED, _LOADED)
    assert project.ask(project.payload(tool)) == {}
    assert project.log() == []


def test_each_listed_skill_is_wanted_and_the_missing_ones_are_named(
    project: _Project,
) -> None:
    project.switch({"enabled": True, "skills": ["my-pack:briefs", "orchestrate"]})
    project.said(_ASKED, _LOADED)
    reason = project.ask(project.payload())["permissionDecisionReason"]
    assert "Not loaded yet: my-pack:briefs. " in reason
    project.said(_ASKED, _LOADED, _call("Skill", skill="briefs"))
    assert project.ask(project.payload()) == {}


@pytest.mark.parametrize(
    "name", ["orchestrate", "lemmi-ai-kit-orchestration:orchestrate"]
)
@pytest.mark.parametrize("form", ["text", "blocks"])
def test_a_skill_that_the_person_typed_counts(
    project: _Project, name: str, form: str
) -> None:
    project.switch(_ON)
    said = _TYPED.format(name)
    content = said if form == "text" else [{"type": "text", "text": said}]
    project.said(_row("user", content))
    assert project.ask(project.payload()) == {}


def test_a_skill_typed_later_than_the_first_turn_counts(project: _Project) -> None:
    project.switch(_ON)
    typed = _row("user", _TYPED.format("orchestrate"))
    project.said(_ASKED, _row("assistant", [{"type": "text", "text": "How?"}]), typed)
    assert project.ask(project.payload()) == {}


@pytest.mark.parametrize(
    "row",
    [
        _call("Skill", skill="commit-message"),
        _call("Read", file_path="/skills/orchestrate/SKILL.md"),
        _row("assistant", [{"type": "text", "text": 'the "Skill" orchestrate'}]),
        _row(
            "user", [{"type": "tool_result", "content": _TYPED.format("orchestrate")}]
        ),
        _row("assistant", [{"type": "text", "text": _TYPED.format("orchestrate")}]),
    ],
    ids=[
        "another skill",
        "a file read",
        "a mention",
        "a quoted command",
        "said by the model",
    ],
)
def test_what_only_looks_like_the_skill_does_not_count(
    project: _Project, row: object
) -> None:
    project.switch(_ON)
    project.said(_ASKED, row)
    assert project.ask(project.payload())["permissionDecision"] == "deny"


def test_after_two_refusals_a_start_goes_on_and_leaves_one_line(
    project: _Project,
) -> None:
    """A session without the Skill tool has no way to load one: it must not be held back for good. The
    client writes a refusal as `PreToolUse:<tool> hook error: <reason>`, or as the reason alone."""
    project.switch(_ON)
    reason = project.ask(project.payload())["permissionDecisionReason"]
    refused = [_ASKED, _result(f"PreToolUse:Agent hook error: {reason}", is_error=True)]
    project.said(*refused)
    assert project.ask(project.payload())["permissionDecisionReason"] == reason
    assert project.log() == []
    project.said(*refused, _result(reason, is_error=True))
    assert project.ask(project.payload()) == {}
    (line,) = project.log()
    assert line.endswith(": not checked, refused twice, the skill was not loaded"), line


def test_a_refusal_says_what_a_session_without_the_skill_tool_can_do(
    project: _Project,
) -> None:
    project.switch(_ON)
    reason = project.ask(project.payload())["permissionDecisionReason"]
    assert "after a second refusal the start goes through" in reason
    pages = _PACK / "skills"
    assert f"read its SKILL.md by path; this plugin's own lie in {pages}" in reason
    assert (pages / "orchestrate" / "SKILL.md").is_file()


def test_what_only_looks_like_a_refusal_does_not_open_the_gate(
    project: _Project,
) -> None:
    project.switch(_ON)
    reason = project.ask(project.payload())["permissionDecisionReason"]
    said = _row("assistant", [{"type": "text", "text": reason}])
    # Another failure, in a line that is parsed for the command it quotes.
    failed = _result("<command-name>: exit code 1", is_error=True)
    for row in (_result(reason), failed, said):
        project.said(_ASKED, row, row, row)
        assert project.ask(project.payload())["permissionDecision"] == "deny", row


def test_a_helpers_own_calls_and_other_tools_pass(project: _Project) -> None:
    project.switch(_ON)
    assert project.ask(project.payload(agent_id="a-1", agent_type="Explore")) == {}
    assert project.ask(project.payload("Read")) == {}
    assert project.log() == []


# ------------------------------------------------------------------------------ in doubt it goes on


@pytest.mark.parametrize(
    ("case", "why"),
    [
        ("not JSON", "the call could not be read"),
        ("a list", "the call could not be read"),
        ("no tool", "the call could not be read"),
        ("no record named", "the call names no record of the session"),
        ("no such record", "the session's record could not be read"),
        ("an empty record", "no turn was recognised in the session's record"),
        ("another form", "no turn was recognised in the session's record"),
    ],
)
def test_what_it_cannot_check_goes_on_and_leaves_one_line_without_the_call(
    project: _Project, case: str, why: str
) -> None:
    project.switch(_ON)
    call = project.payload()
    stdin: object = {
        "not JSON": f'{{"tool_name": "Agent", "{_SECRET}'.encode(),
        "a list": [call],
        "no tool": {**call, "tool_name": None},
        "no record named": {**call, "transcript_path": ""},
        "no such record": {**call, "transcript_path": str(project.folder / "gone")},
    }.get(case, call)
    if case == "an empty record":
        project.record.write_bytes(b"")
    if case == "another form":
        project.said({"event": "turn", "text": "Skill"}, "[]", '"x"', "not JSON")
    assert project.ask(stdin) == {}
    (line,) = project.log()
    assert line.endswith(f"Z gate_agent_launch: not checked, {why}"), line
    assert _SECRET not in line and project.record.name not in line


def test_a_broken_row_in_a_good_record_does_not_open_the_gate(
    project: _Project,
) -> None:
    project.switch(_ON)
    project.said(
        _ASKED, '{"type": "assistant", "Skill', '["Skill"]', '{"message": "Skill"}'
    )
    assert project.ask(project.payload())["permissionDecision"] == "deny"


def test_without_a_folder_for_passing_files_nothing_is_written(
    project: _Project,
) -> None:
    project.switch(_ON)
    (project.folder / ".ai" / "tmp").rmdir()
    assert project.ask(b"") == {}
    assert [path.name for path in (project.folder / ".ai").iterdir()] == [
        Path(_SWITCH).name
    ]


# ------------------------------------------------------------------------------ the switch


@pytest.mark.parametrize("content", [None, {}, {"enabled": False, "skills": ["x"]}])
def test_it_is_off_until_the_project_says_so(
    project: _Project, content: object
) -> None:
    if content is not None:
        project.switch(content)
    assert project.ask(project.payload()) == {}
    assert project.ask(b"not JSON") == {}
    assert project.log() == []


@pytest.mark.parametrize(
    ("content", "said"),
    [
        ("{", "it is not valid JSON"),
        ("[]", "the top level must be a JSON object"),
        ({**_ON, "secret": 1}, "it holds a key other than"),
        ({**_ON, "enabled": "yes"}, "must be true or false"),
        ({**_ON, "ask_before_workflow": 1}, "must be true or false"),
        ({**_ON, "skills": "orchestrate"}, "skills must be a list of skill names"),
        ({**_ON, "skills": ["orchestrate", 1]}, "skills must be a list of skill names"),
        ({**_ON, "skills": ["do this. Now"]}, "skills must be a list of skill names"),
        ({"enabled": True}, "it is switched on and asks for nothing"),
    ],
)
def test_a_switch_file_it_cannot_use_is_named_and_holds_nothing_back(
    project: _Project, content: object, said: str
) -> None:
    project.switch(content)
    reply = project.ask(project.payload())
    assert set(reply) == {"systemMessage"}
    assert said in reply["systemMessage"] and _SWITCH in reply["systemMessage"]
    assert "secret" not in reply["systemMessage"] and "do this" not in str(reply)


def test_a_folder_in_place_of_the_switch_file_is_named(project: _Project) -> None:
    (project.folder / _SWITCH).mkdir()
    assert "it cannot be read" in project.ask(project.payload())["systemMessage"]


def test_the_nearest_switch_file_from_the_sessions_folder_up_counts(
    project: _Project,
) -> None:
    """A service below the team's folder is held to the team's file, with an `.ai/` of its own too,
    until it has a file of its own."""
    project.switch(_ON)
    service = project.folder / "service"
    (service / "src").mkdir(parents=True)
    (service / ".ai").mkdir()
    held = project.ask(project.payload(), start=service / "src")
    assert held["permissionDecision"] == "deny"
    (service / _SWITCH).write_text('{"enabled": false}', encoding="utf-8")
    assert project.ask(project.payload(), start=service / "src") == {}


# ------------------------------------------------------------------------------ the person's yes


def test_a_workflow_is_put_to_the_person_once_the_skills_are_loaded(
    project: _Project,
) -> None:
    project.switch({**_ON, "ask_before_workflow": True})
    assert project.ask(project.payload("Workflow"))["permissionDecision"] == "deny"
    project.said(_ASKED, _LOADED)
    asked = project.ask(project.payload("Workflow"))
    assert asked["permissionDecision"] == "ask"
    assert _SECRET not in str(asked)
    assert project.ask(project.payload("Agent")) == {}
    # A helper can start one too, and nobody has asked the person about that one.
    assert project.ask(project.payload("Workflow", agent_id="a-1")) == asked


def test_a_workflow_is_put_to_the_person_when_the_skills_were_not_checked(
    project: _Project,
) -> None:
    """Neither two refusals nor a record that cannot be read is the person's yes."""
    project.switch({**_ON, "ask_before_workflow": True})
    call = project.payload("Workflow")
    refused = _result(project.ask(call)["permissionDecisionReason"], is_error=True)
    project.said(_ASKED, refused, refused)
    assert project.ask(call)["permissionDecision"] == "ask"
    unread = {**call, "transcript_path": ""}
    assert project.ask(unread)["permissionDecision"] == "ask"
    assert len(project.log()) == 2


def test_the_question_alone_needs_no_record(project: _Project) -> None:
    project.switch({"enabled": True, "ask_before_workflow": True})
    call = project.payload("Workflow", transcript_path="")
    assert project.ask(call)["permissionDecision"] == "ask"
    assert project.log() == []


# ------------------------------------------------------------------------------ how it is registered


def _command(path: Path, event: str) -> str:
    (group,) = json.loads(path.read_text(encoding="utf-8"))["hooks"][event]
    (handler,) = group["hooks"]
    assert (handler["type"], handler["timeout"], len(handler)) == ("command", 10, 3)
    return handler["command"]


def test_the_pack_registers_it_for_claude_code_alone_with_cores_launcher() -> None:
    """The launcher is Core's, with this pack's name in its message. A tail of `exit 0`: a `uv` that
    starts and fails exits 2, which would refuse every helper of every project."""
    manifests = [
        json.loads((_PACK / host / "plugin.json").read_text(encoding="utf-8"))
        for host in (".claude-plugin", ".codex-plugin")
    ]
    assert [manifest.get("hooks") for manifest in manifests] == [
        f"./hooks/{_REGISTERED.name}",
        None,
    ]
    assert sorted(
        path.name for path in _REGISTERED.parent.iterdir() if path.is_file()
    ) == [
        _REGISTERED.name,
        _SCRIPT.name,
    ]
    events = json.loads(_REGISTERED.read_text(encoding="utf-8"))["hooks"]
    assert [(event, group["matcher"]) for event, (group,) in events.items()] == [
        ("PreToolUse", "Agent|Task|Workflow")
    ]
    own = _command(_REGISTERED, "PreToolUse").replace(_SCRIPT.name, "<script>")
    cores = _command(_claude_only_file(), "UserPromptSubmit")
    assert own == cores.replace("remind_readme_reads.py", "<script>").replace(
        "lemmi-ai-kit-core", "lemmi-ai-kit-orchestration"
    )


def test_the_script_imports_the_standard_library_alone_and_holds_cores_own_error() -> (
    None
):
    source = _SCRIPT.read_text(encoding="utf-8")
    assert _not_standard(_imported_modules(source)) == []
    core = _ROOT / "plugins" / "core" / "hooks" / "remind_readme_reads.py"
    assert _own_error_block(source) == _own_error_block(
        core.read_text(encoding="utf-8")
    ).replace("lemmi-ai-kit-core", "lemmi-ai-kit-orchestration")


def test_one_start_of_the_gate_loads_no_more_modules_than_its_ceiling(
    project: _Project,
) -> None:
    """Core's check of its own hooks, with a helper that the gate lets start."""
    project.switch(_ON)
    project.said(_ASKED, _LOADED)
    command = _command(_REGISTERED, "PreToolUse")
    loaded = _modules_of_a_start(command, _SCRIPT, project.payload(), project.folder)
    over = _over_its_ceiling(_SCRIPT.name, loaded, _CEILING)
    assert not over, over


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_registered_command_holds_a_helper_back_and_says_when_it_fails(
    project: _Project, shell: str, tmp_path: Path
) -> None:
    _need(shell)
    project.switch(_ON)
    broken = tmp_path / "broken pack"
    (broken / "hooks").mkdir(parents=True)
    source = _SCRIPT.read_text(encoding="utf-8")
    assert source.count("def find_switch(") == 1
    fault = source.replace("def find_switch(", "def _never(", 1)
    (broken / "hooks" / _SCRIPT.name).write_text(fault, encoding="utf-8", newline="\n")
    stdin = json.dumps(project.payload()).encode("utf-8")
    env = {"CLAUDE_PROJECT_DIR": str(project.folder), "TMPDIR": str(tmp_path)}
    command = _command(_REGISTERED, "PreToolUse")
    held, failed = (
        _execute(shell, name, _Job(command, root, stdin, env))
        for name, root in (("the gate", _PACK), ("a failing gate", broken))
    )
    assert (held.returncode, failed.returncode) == (0, 0)
    assert json.loads(held.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    message = json.loads(failed.stdout)["systemMessage"]
    assert message.startswith("lemmi-ai-kit-orchestration: this hook did nothing")
    assert "failed (NameError)" in message
