"""PreToolUse gate: in a project that wants it, no helper starts before the skills on handing out work
are loaded, and no workflow without the person's yes.

It is OFF until a project turns it on, and for Claude Code only.

Why. The pages on briefs, models and the size of a wave help a session only when it reads them before
the first helper starts. In the saved sessions of one project over eleven days, 119 of 175 sessions
that started a helper had loaded none of them by then.

THE SWITCH. `.ai/agent-launch-hook.json`, in the session's folder (`CLAUDE_PROJECT_DIR`, else the
payload's `cwd`) or in the nearest folder above it that holds that file. It is read at every call, so a
change needs no restart. A JSON object:

  enabled              true switches the hook on. Absent or false: it prints nothing. (default false)
  skills               the skills to load first, for example ["orchestrate"]; with or without the
                       plugin's name in front, which is not compared. (default none)
  ask_before_workflow  true puts each start of a workflow to the person as well. (default false)

A file the hook cannot use refuses nothing: one `systemMessage` names the kind of problem, in fixed
text with nothing from the file in it.

WHAT COUNTS AS LOADED. A call of the skill, or its name typed by the person as a command, anywhere in the
session's own record (`transcript_path`). The call counts and not its result, so a name that no installed
skill has cannot hold the helpers back for good: the first try lets them go. A session without the Skill
tool has no try to make: once the record holds two refusals of this hook, a start goes on with a line in
the log. Helpers started in one message are refused together, and each of these counts. A helper's own
calls (`agent_id`) pass: its session has been through the gate.

IN DOUBT THE CALL GOES ON. Input or a record that cannot be read, or a record in which no turn is
recognised, refuses nothing, and leaves one line, without a word of the call, in `.ai/tmp/hooks.log`
beside the switch file, when that folder is there. A workflow is put to the person all the same. A bug
in this script is one message a session (`own_error`), and the call goes on.

Contract: reads the PreToolUse payload on stdin, prints one JSON object or nothing, exits 0.
"""

import contextlib
import json
import os
import re
import sys
import time
from collections.abc import Mapping
from typing import Any, NamedTuple, cast

CONFIG_PARTS = (".ai", "agent-launch-hook.json")
CONFIG_KEYS = ("enabled", "skills", "ask_before_workflow")
LOG_PARTS = (".ai", "tmp", "hooks.log")
WORKFLOW = "Workflow"
TOOLS = ("Agent", "Task", WORKFLOW)  # `Task` is the older name of `Agent`

# A name goes into the reply as it stands in the switch file, so it is held to the form of one.
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_TYPED = re.compile(r"<command-name>/?([A-Za-z0-9_.:-]+)</command-name>")
# The start of a refusal, by which the session's record shows how often it was given.
_REFUSAL = "This project wants the skills on handing out work loaded before the first helper starts."
_ENOUGH = 2  # refusals in one session


class NotChecked(Exception):
    """The hook could not judge the call; its text is fixed and says why."""


class Switch(NamedTuple):
    skills: tuple[str, ...]
    ask: bool


# ----------------------------------------------------------------------------------- the switch


def find_switch(start: str) -> str | None:
    """The nearest folder from `start` up that holds the switch file, or None."""
    folder = os.path.abspath(start)
    while not os.path.lexists(os.path.join(folder, *CONFIG_PARTS)):
        up = os.path.dirname(folder)
        if up == folder:
            return None
        folder = up
    return folder


def load_switch(folder: str) -> tuple[Switch | None, list[str]]:
    """What the switch file asks for, None when it is off, and what is wrong with it."""
    path = os.path.join(folder, *CONFIG_PARTS)
    if not os.path.isfile(path):  # a folder, a dead link, or a pipe that would block
        return None, ["it cannot be read"]
    try:
        with open(path, "rb") as file:
            data = json.loads(file.read().decode("utf-8-sig"))
    except OSError:
        return None, ["it cannot be read"]
    except (ValueError, RecursionError):
        return None, ["it is not valid JSON"]
    if not isinstance(data, dict):
        return None, ["the top level must be a JSON object"]
    fields = cast(dict[str, Any], data)
    enabled, ask = fields.get("enabled", False), fields.get(CONFIG_KEYS[2], False)
    listed: object = fields.get("skills", [])
    skills = cast(list[object], listed) if isinstance(listed, list) else [None]
    problems: list[str] = []
    if any(key not in CONFIG_KEYS for key in fields):
        problems.append(f"it holds a key other than {', '.join(CONFIG_KEYS)}")
    if not isinstance(enabled, bool) or not isinstance(ask, bool):
        problems.append(f"enabled and {CONFIG_KEYS[2]} must be true or false")
    names = tuple(name for name in skills if isinstance(name, str))
    if len(names) != len(skills) or not all(map(_NAME.fullmatch, names)):
        problems.append("skills must be a list of skill names")
    elif enabled is True and not names and ask is False:
        problems.append("it is switched on and asks for nothing")
    if problems or enabled is not True:
        return None, problems
    return Switch(names, ask is True), []


# ----------------------------------------------------------------------------------- the record


def bare(name: str) -> str:
    return name.rpartition(":")[2]


def read_record(record: str) -> tuple[set[str], int]:
    """The bare name of each skill that the session called or the person typed, and the number of
    starts that this hook has refused in it."""
    found: set[str] = set()
    turns = refusals = 0
    marks = (b'"Skill"', b"<command-name>", _REFUSAL.encode())
    try:
        with open(record, "rb") as lines:
            for line in lines:
                # A long session's record has over 100 MB: once its form is known to be the one this
                # reads, only the lines that can name a skill or hold a refusal are parsed.
                if turns and not any(mark in line for mark in marks):
                    continue
                kind, content = _row(line)
                turns += kind in ("user", "assistant")
                said: list[Any] = [{"type": "text", "text": content}]
                if isinstance(content, list):
                    said = cast(list[Any], content)
                for block in said:
                    found.update(_named(kind, block))
                    refusals += _is_refusal(block)
    except OSError:
        raise NotChecked("the session's record could not be read") from None
    if not turns:
        raise NotChecked("no turn was recognised in the session's record")
    return found, refusals


def _row(line: bytes) -> tuple[object, Any]:
    with contextlib.suppress(ValueError, AttributeError, RecursionError):
        row = json.loads(line)
        return row.get("type"), row.get("message", {}).get("content")
    return None, None


def _named(kind: object, block: Any) -> list[str]:
    """The skills one block of a turn names: a call in the model's turn, a command in the person's. The
    result of a tool is a block of another type, so a file that quotes a command is not taken for one."""
    if not isinstance(block, dict):
        return []
    fields = cast(dict[str, Any], block)
    if kind == "assistant" and fields.get("name") == "Skill":
        given = fields.get("input")
        name = (
            cast(dict[str, Any], given).get("skill") if isinstance(given, dict) else 0
        )
        return [bare(name)] if isinstance(name, str) else []
    if kind == "user" and fields.get("type") == "text":
        return [bare(name) for name in _TYPED.findall(str(fields.get("text")))]
    return []


def _is_refusal(block: Any) -> bool:
    """A failed result of a tool with this hook's text: a file that quotes the text has not failed."""
    if not isinstance(block, dict):
        return False
    fields = cast(dict[str, Any], block)
    return fields.get("is_error") is True and _REFUSAL in str(fields.get("content"))


# ----------------------------------------------------------------------------------- the reply


def _reply(decision: str, reason: str) -> str:
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": reason,
            }
        }
    )


def held_back(call: dict[str, Any], switch: Switch) -> str:
    """The refusal of a start before the skills are loaded, or "". Raises NotChecked."""
    tool = call.get("tool_name")
    if not isinstance(tool, str):
        raise NotChecked("the call could not be read")
    if tool not in TOOLS or not switch.skills or call.get("agent_id"):
        return ""
    record = call.get("transcript_path")
    if not isinstance(record, str) or not record or "\0" in record:
        raise NotChecked("the call names no record of the session")
    called, refusals = read_record(os.path.expanduser(record))
    missing = [name for name in switch.skills if bare(name) not in called]
    if not missing:
        return ""
    if refusals >= _ENOUGH:
        raise NotChecked("refused twice, the skill was not loaded")
    pages = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills")
    return _reply(
        "deny",
        f"{_REFUSAL} Not loaded yet: {', '.join(missing)}. Load each with the Skill tool, fit the "
        "brief to what it says, then send this call again. One that this session does not have counts "
        "once you have tried it. In a session without the Skill tool, read its SKILL.md by path; this "
        f"plugin's own lie in {pages}. Reading does not count as loading, but after a second refusal the "
        f"start goes through. Set in {'/'.join(CONFIG_PARTS)}.",
    )


def put_to_the_person(call: dict[str, Any], switch: Switch) -> str:
    """The question before a workflow, or "". It needs nothing but the tool's name."""
    if not switch.ask or call.get("tool_name") != WORKFLOW:
        return ""
    return _reply(
        "ask",
        "This project asks you before each workflow, which can start many helpers at once "
        f"({'/'.join(CONFIG_PARTS)}).",
    )


def log(folder: str, why: str) -> None:
    """One line on a call that was let go unchecked, where the project keeps its passing files."""
    path = os.path.join(folder, *LOG_PARTS)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with contextlib.suppress(OSError):
        if os.path.isdir(os.path.dirname(path)):
            with open(path, "a", encoding="utf-8", newline="\n") as file:
                file.write(f"{now} gate_agent_launch: not checked, {why}\n")


def decide(raw: bytes, environ: Mapping[str, str]) -> str:
    """The text to print for one payload, or nothing at all."""
    call: dict[str, Any] = {}
    with contextlib.suppress(ValueError, RecursionError):
        payload = json.loads(raw.decode("utf-8-sig"))
        call = cast(dict[str, Any], payload) if isinstance(payload, dict) else {}
    start = environ.get("CLAUDE_PROJECT_DIR") or call.get("cwd")
    if not isinstance(start, str) or not start or "\0" in start:
        return ""
    folder = find_switch(start)
    if folder is None:
        return ""
    switch, problems = load_switch(folder)
    if problems:
        return json.dumps(
            {
                "systemMessage": f"lemmi-ai-kit-orchestration: {'/'.join(CONFIG_PARTS)} cannot be used: "
                f"{'; '.join(problems)}. Until it is mended, no start of a helper is held back."
            }
        )
    if switch is None:
        return ""
    refusal = ""
    try:
        refusal = held_back(call, switch)
    except NotChecked as why:
        log(folder, str(why))
    return refusal or put_to_the_person(call, switch)


# --- own error: begin ---
# These lines stand in each hook script that can speak, and tests/test_hook_registration.py holds them
# equal: a hook script is one file that imports nothing of the kit.
def own_error(raw: bytes, error: Exception) -> str:
    """The reply when this script itself fails: the launcher's message for a missing script, so that a
    hook that judged nothing does not look like a clean pass. Once a session, kept by an empty folder in
    the temporary one; "" when the payload names no session or that folder cannot be made, for the
    message would then come with every call. It names the kind of the error only: its text can quote the
    call."""
    try:
        import hashlib  # not at the top: it takes 20 to 40 ms, and every call would pay that

        session = json.loads(raw.decode("utf-8-sig", errors="replace"))["session_id"]
        mark = hashlib.sha256((session + __file__).encode()).hexdigest()
        folder = os.environ.get("TMPDIR") or os.environ.get("TEMP") or "/tmp"
        os.mkdir(os.path.join("/", folder, f"lemmi-ai-kit-failed-hook-{mark}"))
    except Exception:
        return ""
    return json.dumps(
        {
            "systemMessage": "lemmi-ai-kit-orchestration: this hook did nothing, because its script failed "
            f"({type(error).__name__}). Start a new session; if this message comes back, update or "
            f"reinstall the plugin. Failed: {__file__}"
        }
    )


# --- own error: end ---


def main() -> None:
    raw = b""
    try:
        raw = sys.stdin.buffer.read()
        out = decide(raw, os.environ)
    except Exception as error:
        # Fail open: a bug here must never hold a helper back.
        out = own_error(raw, error)
    try:
        if out:
            sys.stdout.write(out)  # ASCII only: json.dumps escapes everything else
            sys.stdout.flush()
    except OSError:  # nobody reads the reply
        return


if __name__ == "__main__":
    main()
