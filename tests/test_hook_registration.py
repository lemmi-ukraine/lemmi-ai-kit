"""The hooks the Core pack registers fail open, and pass a script's own verdict through.

`plugins/core/hooks/hooks.json` registers each hook as a shell command, and so does the hooks file the
`hooks` key of the Claude manifest names, which Claude Code loads beside `hooks.json` and Codex never
reads (it reads its own manifest, which names no hooks, and then `hooks.json` alone). The README
reminder and the compaction card are registered there, for Claude Code only. Running a hook's script
directly (as `test_gate_learnings_drain.py` and `test_gate_shell_prefix.py` do) proves the script
works and says nothing about what the harness sees when the script is not there: a plugin folder
that was moved, an update that renamed a file, a copy of the plugin with a file missing. The
registered command used to be `uv run ... python -B "<script>"`, and Python exits 2 when it cannot
open its script. Exit 2 is the code the hooks reference gives to a blocking error, so a missing file
turned a guard into a block on every call its matcher covers. That was found by running the string,
not by reading it, and it was not the same everywhere: Git Bash passed Python's 2 through, while
Windows PowerShell's `-Command` reported 1.

So these tests run the REGISTERED STRING, with `${CLAUDE_PLUGIN_ROOT}` replaced as the harness
replaces it, through every shell the harness may use that exists on this machine:

- the script is missing: the command exits 0 in every shell. With a session id in the payload it
  prints one `systemMessage` that names the script, once per session and script, kept to one by an
  empty marker folder in the temporary folder, and calls at once still print it once; with no
  usable session id, a marker that cannot be made or nobody reading the output, it prints nothing
  and still exits 0, and nothing is made in the project;
- the script exists: its own stdout (a deny reply with exit 0) and the bytes it read from stdin reach
  the harness unchanged, in every shell, and no marker is made. Its exit code reaches the harness only
  through a command whose event cannot block; every other command ends with 0;
- a script that is there and fails, a fault planted inside each: the call goes on with exit 0, and one
  `systemMessage` a session names the script, in the launcher's words for a missing one. The session
  counter is the exception: it runs in the background and hands its child's output to nobody;
- the launcher text holds no character a shell reads specially, each planted first;
- PowerShell also gets the form the hooks reference says the harness writes into a PowerShell
  command, `${env:CLAUDE_PLUGIN_ROOT}`, which PowerShell resolves from the exported environment:
  the script is found and run, and a missing one is silent for a payload with no session id;
- input a hook cannot use (empty, not JSON, not UTF-8, cut short) ends in exit 0 and no output, for
  every hook, in every shell;
- every hook script imports only the standard library, because the launcher keeps the script's own
  folder off the import path and a sibling module would not be found;
- the session-start nudge, registered on its own event, prints nothing until its project holds the
  switch file, and prints its lines once the file is there, in every shell;
- the memory-lesson hook, registered on the event that follows a file write, prints nothing for
  a memory-note write until its project holds the switch file, and once the file is there the
  registered string hands on the very bytes the script prints, in every shell;
- the README reminder, registered on the prompt event, prints nothing until its project holds the
  switch file, and once the file is there, in a project that tracks a README below its root, the
  registered string hands on the very bytes the script prints, in every shell;
- the compaction card, registered on the session-start event for the `compact` source alone,
  prints nothing until its project holds the switch file, and once the file is there, in a project
  whose hand-off note names the session, the registered string hands on the very bytes the script
  prints, in every shell;
- the layout that keeps the reminder and the card to Claude Code: the Claude manifest names the
  Claude-only file, the Codex manifest names no hooks, no root manifest stands in front of it,
  `hooks.json` registers the hooks it registered before and the Claude-only file registers the
  reminder and the card alone, each rule fired at a planted layout that breaks it first;
- the old, unwrapped command exits non-zero on a missing script, which is the control that shows
  this probe can see the failure at all.

A shell that is not on this machine is a visible skip with its reason, never a pass. With a `uv`
that is missing or cannot do its job no hook runs, and no registration can help that. What it costs is
pinned as measured behaviour, so the README's account of it stays true: the commands of the guards,
the README reminder and the compaction card end in `exit 0`, so such a `uv` stops no edit, no shell
call and no prompt and puts no message on a compaction, switched on or off; the nudge's command passes
the runner's exit code on, so in the terminal a session's start can show what is wrong.

The last tests count the modules that one start of each hook loads, against a ceiling that stands
beside the script's name.

Every launch is a `uv` start plus a shell start, which costs a second on some machines, so all the
launches run once, concurrently, from one module fixture, and the tests read their results. A launch
that runs out of time has no result: the tests that read it fail with its name and its shell, and
every other test keeps its own.
"""

import ast
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple, cast

import pytest
from script_form import HOOK_FLAGS, HOOK_FORM

_REPO_ROOT = Path(__file__).resolve().parents[1]
_HOOKS_DIR = _REPO_ROOT / "plugins" / "core" / "hooks"
_HOOKS_JSON = _HOOKS_DIR / "hooks.json"
_PLUGIN_ROOT = _REPO_ROOT / "plugins" / "core"
_CLAUDE_MANIFEST = _PLUGIN_ROOT / ".claude-plugin" / "plugin.json"
_CODEX_MANIFEST = _PLUGIN_ROOT / ".codex-plugin" / "plugin.json"
# A root manifest in the Agent Plugins format is the one Codex reads before `.codex-plugin/`.
_ROOT_MANIFEST = _PLUGIN_ROOT / "plugin.json"
# The value of the Claude manifest's `hooks` key: the file Claude Code merges with `hooks.json`.
_CLAUDE_ONLY_REF = "./hooks/claude-code-hooks.json"
_README = _REPO_ROOT / "plugins" / "core" / "README.md"
_PLACEHOLDER = "${CLAUDE_PLUGIN_ROOT}"
_SCRIPT_REFERENCE = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([A-Za-z0-9_.-]+\.py)")

_DRAIN = "gate_learnings_drain.py"
_PREFIX = "gate_shell_prefix.py"
_NUDGE = "nudge_learnings_drain.py"
_REMIND = "remind_memory_lessons.py"
_README_REMINDER = "remind_readme_reads.py"
_COMPACT_CARD = "reorient_after_compact.py"
_RECORDER = "record_session_usage.py"
# The hooks `hooks.json` registers, which Codex may offer as well; the reminder is not one of them.
_SHARED = (_DRAIN, _PREFIX, _NUDGE, _REMIND)
# The hooks the Claude-only file registers, each ending in `exit 0`.
_CLAUDE_ONLY = (_README_REMINDER, _COMPACT_CARD, _RECORDER)
# The hooks whose command passes the runner's exit code on. Every other command ends in `exit 0`.
_PASSING_ON = (_NUDGE, _REMIND)
# The events of these: an exit 2 blocks nothing there (the hooks reference, "Exit code 2 behavior per
# event", read on 2027-01-01). At a session's start the terminal shows the person what stands on stderr.
_CANNOT_BLOCK = {"SessionStart", "PostToolUse"}

# The memory-lesson hook is registered once for each file tool, because the host's `if` field
# narrows a handler to matching paths and names one tool. The filter is the form tried in a
# live session: the memory folder of any project under the default configuration folder.
_FILE_TOOLS = ("Write", "Edit", "MultiEdit")
_NOTE_FILTER = "{tool}(~/.claude/projects/*/memory/*)"

_SHELLS = ("bash", "sh", "powershell", "pwsh")
_POWERSHELLS = ("powershell", "pwsh")
_POSIX_SHELLS = ("bash", "sh")

# The hook timeout in hooks.json: a hook that stalls must not stall the call, so it is short.
_TIMEOUT_CEILING = 10

# What a denying hook prints: one JSON object, exit 0. The fixture prints exactly this text, so the
# test can demand the same bytes back from the launcher.
_DENY_REPLY = json.dumps(
    {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "denied by fixture",
        }
    }
)

# Files a project could hold at its root. Each is run, and exits 7, if Python imports it instead of the
# standard module of the same name: `runpy` is imported by the launcher itself, the others by the hook.
_SHADOWED_MODULES = ("runpy", "json", "dataclasses", "typing", "re")
_SHADOW_SOURCE = "import sys\nsys.exit(7)\n"

# Input a hook cannot use. Each must end in exit 0 and no output, through the registered string.
_MALFORMED_STDIN = {
    "empty stdin": b"",
    "not JSON": b"not json at all",
    "bytes that are not UTF-8": b"\xff\xfe\xfd\x00garbage",
    "truncated JSON": b'{"tool_name": "Bash", "tool_input": {"command": "cd /x"',
}

# A stand-in for either registered script: it does what its stdin says, so one fixture file can
# print a deny reply, exit 2 with a message or echo the non-ASCII text it was given.
_FIXTURE = f"""\
import json
import sys

data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
mode = data["mode"]
if mode == "exit2":
    sys.stderr.write("blocked by fixture")
    sys.exit(2)
elif mode == "deny":
    sys.stdout.write({_DENY_REPLY!r})
else:
    sys.stdout.write(json.dumps({{"seen": data["text"], "argv": sys.argv[1:], "name": __name__}}))
"""


# A stand-in for a `uv` that starts but cannot do its job: a message on stderr and exit 2, as uv
# gives for a Python it cannot find or a configuration file it cannot read. Windows cannot start the
# shell script as a program, and PowerShell launches with it alone ran out of time there. So a batch
# file stands beside it, which PowerShell takes first on Windows and no other shell looks for.
_FAILING_UV = {
    "uv": "#!/bin/sh\necho 'error: planted uv failure' >&2\nexit 2\n",
    "uv.cmd": "@echo error: planted uv failure 1>&2\n@exit /b 2\n",
}
_FAILING_UV_MESSAGE = b"planted uv failure"


class _Registered(NamedTuple):
    matcher: str  # "" when the group has none: the prompt event takes no matcher
    command: str
    script: str
    timeout: int | None
    kind: str
    event: str
    condition: str | None  # the handler's `if` field
    source: str  # the name of the hooks file it is registered in
    keys: frozenset[str]  # every key of the handler
    background: bool  # the handler's `async` field: the session does not wait for it


def _load(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def _claude_only_file() -> Path:
    """The hooks file the Claude manifest's `hooks` key names. Claude Code loads it together with
    `hooks.json`; Codex reads `.codex-plugin/plugin.json` and never this manifest."""
    named = _load(_CLAUDE_MANIFEST).get("hooks")
    assert isinstance(named, str) and named.startswith("./"), (
        f"the Claude manifest names no hooks file: {named!r}"
    )
    return _PLUGIN_ROOT / named


def _hook_files() -> tuple[Path, ...]:
    """Every file Core registers hooks in: `hooks.json`, then the Claude-only file."""
    return (_HOOKS_JSON, _claude_only_file())


def _registered() -> list[_Registered]:
    """Every registration under every event of every hooks file, with the event it is under and
    the file it is in."""
    found: list[_Registered] = []
    for path in _hook_files():
        data = _load(path)
        for event, groups in cast(
            dict[str, list[dict[str, Any]]], data["hooks"]
        ).items():
            for group in groups:
                for hook in cast(list[dict[str, Any]], group["hooks"]):
                    command = str(hook["command"])
                    match = _SCRIPT_REFERENCE.search(command)
                    assert match is not None, (
                        f"a registered command names no plugin script: {command}"
                    )
                    found.append(
                        _Registered(
                            str(group.get("matcher", "")),
                            command,
                            match.group(1),
                            cast("int | None", hook.get("timeout")),
                            str(hook.get("type")),
                            event,
                            cast("str | None", hook.get("if")),
                            path.name,
                            frozenset(hook),
                            hook.get("async") is True,
                        )
                    )
    return found


def _entries(script: str) -> list[_Registered]:
    """Every registration of a script: one for most hooks, one per file tool for the
    memory-lesson hook."""
    return [item for item in _registered() if item.script == script]


def _entry(script: str) -> _Registered:
    matching = _entries(script)
    assert len(matching) == 1, (
        f"expected exactly one registration of {script}: {matching}"
    )
    return matching[0]


# ---------------------------------------------------------------------------------- the shells

_POWERSHELL_FLAGS = ["-NoProfile", "-NonInteractive", "-Command"]


def _git_bash() -> str | None:
    """Git Bash on Windows (the harness's default shell there), else the system bash."""
    override = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if override and Path(override).is_file():
        return override
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")
    if git is None:
        return None
    for parent in Path(git).resolve().parents:
        for relative in (("bin", "bash.exe"), ("usr", "bin", "bash.exe")):
            candidate = parent.joinpath(*relative)
            if candidate.is_file():
                return str(candidate)
    return None  # a bash.exe on PATH may be the WSL launcher, which is not the harness's shell


def _shell_argv(name: str) -> tuple[list[str] | None, str]:
    """The argument list that runs a command string in the shell, or None and why it is absent."""
    if name == "bash":
        found = _git_bash()
        return (
            [found, "-c"] if found else None
        ), "no bash (Git Bash on Windows) was found"
    if name == "sh":
        found = shutil.which("sh") if os.name != "nt" else None
        return (
            [found, "-c"] if found else None
        ), "sh is a separate harness shell on macOS and Linux only"
    if name == "powershell":
        found = shutil.which("powershell") if os.name == "nt" else None
        return (
            [found, *_POWERSHELL_FLAGS] if found else None
        ), "Windows PowerShell 5.1 (powershell.exe) exists on Windows only"
    found = shutil.which("pwsh")
    return (
        [found, *_POWERSHELL_FLAGS] if found else None
    ), "pwsh (PowerShell 7) is not installed"


def _need(name: str) -> list[str]:
    """The shell's argument list, or a skip that says what is missing."""
    if shutil.which("uv") is None:
        pytest.skip("uv is not on PATH, and the registered commands start with it")
    argv, why = _shell_argv(name)
    if argv is None:
        pytest.skip(f"{name} is not available on this machine: {why}")
    return argv


# ------------------------------------------------------------------------------ the launches


class _Job(NamedTuple):
    """One launch of a registered string: the string, the plugin root it is run with, the payload on
    stdin, and what to add to the environment. `documented_rewrite` runs the string the way the hooks
    reference says the harness writes it for PowerShell (the placeholder becomes `${env:NAME}` and is
    resolved from the exported environment), so it is launched in PowerShell only."""

    command: str
    root: Path
    stdin: bytes
    env: dict[str, str]
    documented_rewrite: bool = False
    cwd: Path | None = None


def _launch_shells(job: _Job) -> tuple[str, ...]:
    """The shells a job is launched in, where they exist."""
    return _POWERSHELLS if job.documented_rewrite else _SHELLS


def _mode(mode: str, text: str = "") -> bytes:
    return json.dumps({"mode": mode, "text": text}, ensure_ascii=False).encode("utf-8")


# What the nudge prints for a project of 30 entries, no changelog and no retrospectives folder: both
# arms are due, and neither line depends on the day, so the registered string can be asked for them
# on any day.
_NUDGE_LINES = (
    "The lessons store holds 30 entries, no drain recorded, so its sorting run, "
    "/lemmi-ai-kit-learning:learning-consolidator, is due (missing? install the plugin "
    "lemmi-ai-kit-learning@lemmi). The person wants to hear in the first reply when a run is due.\n"
    "No retrospective is recorded, so a first one, /lemmi-ai-kit-learning:session-retrospective, "
    "is due (missing? install the plugin lemmi-ai-kit-learning@lemmi). The person wants to hear in "
    "the first reply when a run is due."
)


def _nudge_project(path: Path, *, switched_on: bool) -> Path:
    """A project whose buffer holds 30 entries, above the threshold, with or without the switch file."""
    (path / ".ai").mkdir(parents=True)
    entries = "".join(f"### [2026-03-01] Entry {n}\nbody\n\n" for n in range(30))
    (path / ".ai" / "learnings.md").write_text(
        f"# Learnings\n\n{entries}", encoding="utf-8", newline="\n"
    )
    if switched_on:
        (path / ".ai" / "drain-nudge-hook.json").write_text(
            '{"enabled": true}', encoding="utf-8"
        )
    return path


def _session_start(project: Path) -> bytes:
    """What the harness hands a SessionStart hook on stdin."""
    return json.dumps(
        {"hook_event_name": "SessionStart", "source": "startup", "cwd": str(project)}
    ).encode("utf-8")


def _memory_note(config: Path) -> Path:
    """A memory note in a configuration directory made for the test: the folder is created, and
    the hook reads neither it nor the note."""
    note = config / "projects" / "some-project" / "memory" / "note.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    return note


def _remind_project(path: Path, *, switched_on: bool) -> Path:
    """A project with or without the memory-lesson hook's switch file."""
    (path / ".ai").mkdir(parents=True)
    if switched_on:
        (path / ".ai" / "memory-lesson-hook.json").write_text(
            '{"enabled": true}', encoding="utf-8"
        )
    return path


def _note_write(note: Path, project: Path) -> bytes:
    """What the harness hands a PostToolUse hook on stdin after a Write of `note`."""
    return json.dumps(
        {
            "hook_event_name": "PostToolUse",
            "tool_name": "Write",
            "tool_input": {"file_path": str(note), "content": "body"},
            "tool_response": {"filePath": str(note), "type": "create"},
            "cwd": str(project),
        }
    ).encode("utf-8")


def _readme_project(path: Path, *, switched_on: bool) -> Path:
    """A git repository that tracks `docs/README.md`, with or without the README reminder's switch
    file."""
    (path / "docs").mkdir(parents=True)
    (path / "docs" / "README.md").write_text("# Docs\n", encoding="utf-8")
    (path / ".ai").mkdir()
    if switched_on:
        (path / ".ai" / "readme-reminder-hook.json").write_text(
            '{"enabled": true}', encoding="utf-8"
        )
    for args in (
        ("init", "-q"),
        ("config", "user.name", "fixture"),
        ("config", "user.email", "fixture@example.invalid"),
        ("config", "commit.gpgsign", "false"),
        ("add", "--", "docs/README.md"),
        ("commit", "-q", "-m", "a folder README"),
    ):
        subprocess.run(
            ["git", *args], cwd=path, capture_output=True, check=True, timeout=60
        )
    return path


# A synthetic session id, in the shape of one, that the compaction card's fixture note names.
_CARD_SESSION = "a1a1a1a1-0000-4000-8000-000000000001"


def _card_project(path: Path, *, switched_on: bool) -> Path:
    """A project whose one hand-off note names `_CARD_SESSION`, with or without the compaction
    card's switch file."""
    (path / ".ai" / "handoffs").mkdir(parents=True)
    (path / ".ai" / "handoffs" / "2026-01-02-card-fixture.md").write_text(
        "Task: card-fixture\n"
        f"Sessions: {_CARD_SESSION}\n"
        f"Written: 2026-01-02 09:00 by {_CARD_SESSION}\n"
        "Safe to close: no - a fixture\n\n"
        "## Status\n**Status:** in-progress - a fixture\n\n"
        "## Continue\nNext step: read the card.\n",
        encoding="utf-8",
        newline="\n",
    )
    if switched_on:
        (path / ".ai" / "compaction-card.json").write_text(
            '{"enabled": true}', encoding="utf-8"
        )
    return path


def _compaction(project: Path) -> bytes:
    """What the harness hands a SessionStart hook on stdin after a compaction."""
    return json.dumps(
        {
            "hook_event_name": "SessionStart",
            "source": "compact",
            "session_id": _CARD_SESSION,
            "cwd": str(project),
        }
    ).encode("utf-8")


def _prompt(project: Path) -> bytes:
    """What the harness hands a UserPromptSubmit hook on stdin; the prompt is synthetic."""
    return json.dumps(
        {
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Rename the parser's option.",
            "cwd": str(project),
        }
    ).encode("utf-8")


def _fixture_root(base: Path, name: str, *scripts: str) -> Path:
    """A plugin folder holding the fixture under each script name given; with none, an empty folder."""
    root = base / name
    root.mkdir()
    if scripts:
        (root / "hooks").mkdir()
        for script in scripts:
            (root / "hooks" / script).write_text(
                _FIXTURE, encoding="utf-8", newline="\n"
            )
    return root


def _find(script: str) -> str | None:
    """The one command a script is registered with, or None when it is not registered or its
    registrations disagree: a hook registered once per file tool still has one command to
    launch."""
    commands = {item.command for item in _registered() if item.script == script}
    return commands.pop() if len(commands) == 1 else None


def _jobs(base: Path) -> dict[str, _Job]:
    """Every launch to make. An entry that is not registered gets no launch, so the tests for it
    fail by name instead of the whole fixture failing before any test can say why."""
    drain, prefix, nudge = _find(_DRAIN), _find(_PREFIX), _find(_NUDGE)
    remind, reminder = _find(_REMIND), _find(_README_REMINDER)
    card = _find(_COMPACT_CARD)
    old = f'uv run --no-project --python ">=3.11" python -B "{_PLACEHOLDER}/hooks/{_DRAIN}"'
    empty = _fixture_root(base, "empty")
    both = _fixture_root(base, "both", _DRAIN, _PREFIX, _NUDGE)
    no_path = _fixture_root(base, "nopath")
    real = _REPO_ROOT / "plugins" / "core"
    project = base / "project"
    (project / ".ai").mkdir(parents=True)
    (project / ".ai" / "shell-prefix-hook.json").write_text(
        '{"enabled": true}', encoding="utf-8"
    )
    project_env = {"CLAUDE_PROJECT_DIR": str(project)}
    # A project whose root holds files named like standard modules, which the hook is run from.
    shadow = base / "shadow"
    (shadow / ".ai").mkdir(parents=True)
    (shadow / ".ai" / "shell-prefix-hook.json").write_text(
        '{"enabled": true}', encoding="utf-8"
    )
    for module in _SHADOWED_MODULES:
        (shadow / f"{module}.py").write_text(
            _SHADOW_SOURCE, encoding="utf-8", newline="\n"
        )
    shadow_call = json.dumps(
        {
            "tool_name": "Bash",
            "tool_input": {"command": "cd /x && ls"},
            "cwd": str(shadow),
        }
    ).encode("utf-8")
    shell_call = json.dumps(
        {
            "tool_name": "Bash",
            "tool_input": {"command": "cd /x && ls"},
            "cwd": str(project),
        }
    ).encode("utf-8")
    drain_call = json.dumps(
        {
            "tool_name": "Bash",
            "tool_input": {"command": "rm .ai/learnings.md"},
            "cwd": str(project),
        }
    ).encode("utf-8")
    nudge_on = _nudge_project(base / "nudge_on", switched_on=True)
    nudge_off = _nudge_project(base / "nudge_off", switched_on=False)
    nudge_on_env = {"CLAUDE_PROJECT_DIR": str(nudge_on)}
    memory_config = base / "memory_config"
    note = _memory_note(memory_config)
    remind_on = _remind_project(base / "remind_on", switched_on=True)
    remind_off = _remind_project(base / "remind_off", switched_on=False)
    remind_on_env = {
        "CLAUDE_PROJECT_DIR": str(remind_on),
        "CLAUDE_CONFIG_DIR": str(memory_config),
    }
    reminder_on = _readme_project(base / "reminder_on", switched_on=True)
    reminder_off = _readme_project(base / "reminder_off", switched_on=False)
    reminder_on_env = {"CLAUDE_PROJECT_DIR": str(reminder_on)}
    card_on = _card_project(base / "card_on", switched_on=True)
    card_off = _card_project(base / "card_off", switched_on=False)
    card_on_env = {"CLAUDE_PROJECT_DIR": str(card_on)}
    text = "привіт ☃ plain"
    jobs: dict[str, _Job] = {
        "old command, script missing": _Job(old, empty, _mode("echo"), {})
    }
    # Each real hook, with its switch on, is handed input it cannot use: it must allow the call.
    for label, payload in _MALFORMED_STDIN.items():
        if prefix is not None:
            jobs[f"malformed stdin ({label}), shell-prefix hook"] = _Job(
                prefix, real, payload, project_env
            )
        if drain is not None:
            jobs[f"malformed stdin ({label}), learnings guard"] = _Job(
                drain, real, payload, project_env
            )
        if nudge is not None:
            jobs[f"malformed stdin ({label}), drain nudge"] = _Job(
                nudge, real, payload, nudge_on_env
            )
        if remind is not None:
            jobs[f"malformed stdin ({label}), memory-lesson hook"] = _Job(
                remind, real, payload, remind_on_env
            )
        if reminder is not None:
            jobs[f"malformed stdin ({label}), README reminder"] = _Job(
                reminder, real, payload, reminder_on_env
            )
        if card is not None:
            jobs[f"malformed stdin ({label}), compaction card"] = _Job(
                card, real, payload, card_on_env
            )
    # Each scenario runs on one entry; the entries share one launcher (asserted separately), and
    # the scripts are each exercised by the scenarios that matter to them.
    if drain is not None:
        jobs["script missing, learnings guard"] = _Job(drain, empty, _mode("echo"), {})
        jobs["script exits 2, learnings guard"] = _Job(drain, both, _mode("exit2"), {})
        jobs["script prints a deny reply"] = _Job(drain, both, _mode("deny"), {})
        jobs["script echoes stdin"] = _Job(drain, both, _mode("echo", text), {})
        jobs["real learnings guard"] = _Job(drain, real, drain_call, project_env)
        jobs["uv not on PATH, learnings guard"] = _Job(
            drain, both, _mode("echo"), {"PATH": str(no_path)}
        )
    if prefix is not None:
        jobs["script missing, shell-prefix hook"] = _Job(
            prefix, empty, _mode("echo"), {}
        )
        jobs["real shell-prefix hook"] = _Job(prefix, real, shell_call, project_env)
        jobs["real hook, shadowing files in the working directory"] = _Job(
            prefix,
            real,
            shadow_call,
            {"CLAUDE_PROJECT_DIR": str(shadow)},
            False,
            shadow,
        )
    if nudge is not None:
        jobs["script missing, drain nudge"] = _Job(nudge, empty, _mode("echo"), {})
        jobs["script exits 2, drain nudge"] = _Job(nudge, both, _mode("exit2"), {})
        jobs["documented rewrite, script missing"] = _Job(
            nudge, empty, _mode("echo"), {}, True
        )
        jobs["documented rewrite, script present"] = _Job(
            nudge, both, _mode("echo", text), {}, True
        )
        jobs["uv not on PATH, drain nudge"] = _Job(
            nudge, both, _mode("echo"), {"PATH": str(no_path)}
        )
        jobs["real drain nudge, switch file present"] = _Job(
            nudge, real, _session_start(nudge_on), nudge_on_env
        )
        jobs["real drain nudge, no switch file"] = _Job(
            nudge,
            real,
            _session_start(nudge_off),
            {"CLAUDE_PROJECT_DIR": str(nudge_off)},
        )
    if remind is not None:
        jobs["script missing, memory-lesson hook"] = _Job(
            remind, empty, _mode("echo"), {}
        )
        jobs["real memory-lesson hook, switch file present"] = _Job(
            remind, real, _note_write(note, remind_on), remind_on_env
        )
        jobs["real memory-lesson hook, no switch file"] = _Job(
            remind,
            real,
            _note_write(note, remind_off),
            {**remind_on_env, "CLAUDE_PROJECT_DIR": str(remind_off)},
        )
    # A `uv` that starts and exits 2, as one does with no Python 3.11 or newer to be found, a
    # cache it cannot use or a configuration file it cannot read: a folder first on PATH holds the
    # stand-in, which every shell finds before the real one.
    failing_uv = base / "uv-exits-2"
    failing_uv.mkdir()
    for name, source in _FAILING_UV.items():
        (failing_uv / name).write_text(source, encoding="utf-8", newline="\n")
        (failing_uv / name).chmod(0o755)
    failing_path = {"PATH": f"{failing_uv}{os.pathsep}{os.environ.get('PATH', '')}"}
    for label, command in (
        ("learnings guard", drain),
        ("shell-prefix hook", prefix),
        ("drain nudge", nudge),
    ):
        if command is not None:
            jobs[f"uv exits 2, {label}"] = _Job(
                command, both, _mode("echo"), failing_path
            )
    if reminder is not None:
        jobs["script missing, README reminder"] = _Job(
            reminder, empty, _mode("echo"), {}
        )
        for state, folder in (("off", reminder_off), ("on", reminder_on)):
            jobs[f"uv exits 2, README reminder switched {state}"] = _Job(
                reminder,
                real,
                _prompt(folder),
                {"CLAUDE_PROJECT_DIR": str(folder), **failing_path},
            )
        jobs["real README reminder, switch file present"] = _Job(
            reminder, real, _prompt(reminder_on), reminder_on_env
        )
        jobs["real README reminder, no switch file"] = _Job(
            reminder,
            real,
            _prompt(reminder_off),
            {"CLAUDE_PROJECT_DIR": str(reminder_off)},
        )
    if card is not None:
        jobs["script missing, compaction card"] = _Job(card, empty, _mode("echo"), {})
        for state, folder in (("off", card_off), ("on", card_on)):
            jobs[f"uv exits 2, compaction card switched {state}"] = _Job(
                card,
                real,
                _compaction(folder),
                {"CLAUDE_PROJECT_DIR": str(folder), **failing_path},
            )
        jobs["real compaction card, switch file present"] = _Job(
            card, real, _compaction(card_on), card_on_env
        )
        jobs["real compaction card, no switch file"] = _Job(
            card, real, _compaction(card_off), {"CLAUDE_PROJECT_DIR": str(card_off)}
        )
    return jobs


# The seconds one launch may take, far above the second or two it needs, and the seconds its
# processes get to be gone once they were ended.
_LAUNCH_LIMIT = 120.0
_KILL_WAIT = 10.0


class _Launch:
    """What one launch gave the harness. One that ran out of time gave nothing, so a test that reads
    any part of it fails there, by the launch's name and shell, and no other test does."""

    def __init__(
        self,
        name: str,
        shell: str,
        limit: float,
        done: "subprocess.CompletedProcess[bytes] | None",
    ) -> None:
        self._name = name
        self._shell = shell
        self._limit = limit
        self._done = done

    def _result(self) -> "subprocess.CompletedProcess[bytes]":
        if self._done is None:
            pytest.fail(
                f"no result to read: the launch {self._name!r} in {self._shell} ran out of its "
                f"{self._limit:g} seconds and was ended"
            )
        return self._done

    @property
    def returncode(self) -> int:
        return self._result().returncode

    @property
    def stdout(self) -> bytes:
        return self._result().stdout

    @property
    def stderr(self) -> bytes:
        return self._result().stderr


def _end_tree(process: "subprocess.Popen[bytes]") -> None:
    """End a shell and all it started: `uv` and the Python below it would go on beside the later
    launches, and hold the output open."""
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        if os.name == "nt":
            taskkill = Path(os.environ["SYSTEMROOT"], "System32", "taskkill.exe")
            subprocess.run(
                [str(taskkill), "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                timeout=_KILL_WAIT,
                check=False,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        process.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.communicate(timeout=_KILL_WAIT)


def _execute(
    shell: str,
    name: str,
    job: _Job,
    stdout: int = subprocess.PIPE,
    limit: float = _LAUNCH_LIMIT,
) -> _Launch:
    """Run a registered string the way the harness does: the root substituted into the string and
    exported, the payload on stdin, one shell reading the whole string. `stdout` is a pipe the test
    reads, unless a case hands it a pipe that nobody reads. A launch still running after `limit`
    seconds is ended with all it started, and its result is one that no test can read."""
    argv, _why = _shell_argv(shell)
    assert argv is not None
    root_text = (
        str(job.root) if shell in ("powershell", "pwsh") else job.root.as_posix()
    )
    if job.documented_rewrite:
        command = job.command.replace(_PLACEHOLDER, "${env:CLAUDE_PLUGIN_ROOT}")
    else:
        command = job.command.replace(_PLACEHOLDER, root_text)
    env = {
        **os.environ,
        "CLAUDE_PLUGIN_ROOT": root_text,
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    env.update(job.env)
    process = subprocess.Popen(
        [*argv, command],
        stdin=subprocess.PIPE,
        stdout=stdout,
        stderr=subprocess.PIPE,
        env=env,
        cwd=job.cwd,
        start_new_session=os.name != "nt",
    )
    try:
        out, err = process.communicate(job.stdin, timeout=limit)
    except subprocess.TimeoutExpired:
        _end_tree(process)
        return _Launch(name, shell, limit, None)
    except BaseException:
        _end_tree(process)
        raise
    done = subprocess.CompletedProcess(process.args, process.returncode, out, err)
    return _Launch(name, shell, limit, done)


class _Results:
    """Every launch for every shell on this machine, done once and concurrently. Each has a
    temporary folder of the test's in TMPDIR, so nothing a launcher makes there lands in the
    machine's own."""

    def __init__(self, base: Path) -> None:
        self.done: dict[tuple[str, str], _Launch] = {}
        self.jobs: dict[str, _Job] = {}
        if shutil.which("uv") is None:
            return
        jobs = self.jobs = _jobs(base)
        tmpdir = base / "tmpdir"
        tmpdir.mkdir()
        shells = [name for name in _SHELLS if _shell_argv(name)[0] is not None]
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {
                (shell, name): pool.submit(
                    _execute,
                    shell,
                    name,
                    job._replace(env={"TMPDIR": str(tmpdir), **job.env}),
                )
                for shell in shells
                for name, job in jobs.items()
                if shell in _launch_shells(job)
            }
        self.done = {key: future.result() for key, future in futures.items()}

    def get(self, shell: str, name: str) -> _Launch:
        _need(shell)
        found = self.done.get((shell, name))
        assert found is not None, (
            f"no launch was made for {name!r} in {shell}: is its hook registered in a hooks "
            "file, and is the job one for this shell?"
        )
        return found


@pytest.fixture(scope="module")
def results(tmp_path_factory: pytest.TempPathFactory) -> _Results:
    return _Results(tmp_path_factory.mktemp("reg"))


# ------------------------------------------------------- a launch with no result fails its readers


def test_a_launch_that_runs_out_of_time_fails_its_readers_and_leaves_nothing_running(
    tmp_path: Path,
) -> None:
    """One launch that hangs once cost every test of the module its result. Now `_execute` returns,
    each part of that launch fails its reader by the launch's name and shell, and the program the
    shell had started is ended too (looked for on POSIX, by its process id)."""
    _need("bash")
    started = tmp_path / "started"
    hang = f"sleep 60 & echo $! > '{started.as_posix()}'; wait"

    launch = _execute("bash", "a planted hang", _Job(hang, tmp_path, b"", {}), limit=5)

    for part in ("returncode", "stdout", "stderr"):
        with pytest.raises(
            pytest.fail.Exception, match=r"'a planted hang' in bash ran out of its 5 "
        ):
            getattr(launch, part)
    if os.name != "nt":
        pid = int(started.read_text(encoding="utf-8"))
        deadline = time.monotonic() + _KILL_WAIT
        with pytest.raises(ProcessLookupError):
            while time.monotonic() < deadline:
                os.kill(pid, 0)
                time.sleep(0.05)


def test_a_launch_that_was_never_made_fails_its_reader(results: _Results) -> None:
    with pytest.raises(
        AssertionError, match="no launch was made for 'left out' in bash"
    ):
        results.get("bash", "left out")


# ------------------------------------------------------------------------ what is registered


def test_every_registered_script_exists_and_every_hook_script_is_registered() -> None:
    registered = {item.script for item in _registered()}
    on_disk = {path.name for path in _HOOKS_DIR.glob("*.py")}
    assert registered == {*_SHARED, *_CLAUDE_ONLY}, registered
    assert registered == on_disk, (
        f"registered but absent: {sorted(registered - on_disk)}; present but not registered: {sorted(on_disk - registered)}"
    )


def test_each_command_names_its_script_through_the_plugin_root_variable_in_quotes() -> (
    None
):
    for item in _registered():
        assert item.command.count(_PLACEHOLDER) == 1, item.command
        assert f'"{_PLACEHOLDER}/hooks/{item.script}"' in item.command, (
            "the hooks reference says to wrap the placeholder in double quotes in shell form"
        )
        assert not re.search(r"[A-Za-z]:[\\/]", item.command), (
            "a registered path must be the variable, not a machine path"
        )


_PASSING_ON_TAIL = "; exit $LASTEXITCODE"
_EXIT_ZERO_TAIL = "; exit 0"


def test_every_entry_uses_one_fail_open_launcher_and_an_ending_for_its_event() -> None:
    """The launcher is the same text in every entry, so a fix to it cannot reach only some hooks.

    The endings differ on purpose. A `uv` that starts but cannot do its job exits 2, and where an event
    can block, the harness reads a 2 as a refusal: of every edit and shell call through the guards, of
    every prompt through the README reminder. So a command ends with `exit 0`, and only a script's own
    reply refuses. The nudge and the memory-lesson hook are registered on events that cannot block, and
    their commands end with `exit $LASTEXITCODE`, which passes the runner's exit code on (in sh the
    variable is empty, so `exit` reports the last command's status): through the nudge's, a session's
    start can show the person in the terminal that the runner is broken."""
    # `type` is required, and the hooks reference gives it five values; only a "command" entry runs
    # the shell string the launcher is. Asserted per script, so every entry is named.
    assert sorted((item.script, item.kind) for item in _registered()) == sorted(
        [
            (_DRAIN, "command"),
            (_PREFIX, "command"),
            (_NUDGE, "command"),
            *[(_REMIND, "command")] * len(_FILE_TOOLS),
            (_README_REMINDER, "command"),
            (_COMPACT_CARD, "command"),
            (_RECORDER, "command"),
        ]
    ), "every registered entry must be a command hook"
    shapes: set[str] = set()
    for item in _registered():
        passing_on = item.script in _PASSING_ON
        ending = _PASSING_ON_TAIL if passing_on else _EXIT_ZERO_TAIL
        assert item.command.endswith(f'"{ending}'), (
            f"{item.script} ({item.event}) must end in `{ending}`: {item.command[-60:]!r}"
        )
        assert item.event in _CANNOT_BLOCK or not passing_on, (
            f"{item.script}: on {item.event} the runner's own 2 would be a refusal"
        )
        shapes.add(item.command.removesuffix(ending).replace(item.script, "<script>"))
    assert len(shapes) == 1, f"the entries do not share a launcher: {sorted(shapes)}"
    (shape,) = shapes
    assert "os.path.isfile" in shape and "runpy.run_path" in shape, (
        "no check-then-run launcher"
    )
    assert "||" not in shape, "`||` is not valid in Windows PowerShell 5.1"
    assert f" {HOOK_FLAGS} " in shape, (
        "-P keeps the working directory off the import path: the behaviour is pinned by "
        "test_a_project_file_named_like_a_standard_module_is_not_run_by_the_hook"
    )
    # The form is read from tests/script_form.py, which says why each word is there. `uv tool run`
    # reads none of the project's uv settings, so the folder a session is in cannot choose the
    # Python (tests/test_interpreter_traps.py starts the hooks in front of each such file), and
    # `--python "~=3.11"` is the floor that makes `-P` exist: an older interpreter rejects the flag
    # and every call would then run a launcher that failed to start.
    assert shape.startswith(f"{HOOK_FORM} "), (
        "the launcher must start with the form of tests/script_form.py, on Python 3.11 or newer"
    )


def _imported_modules(source: str) -> set[str]:
    """The top-level modules a source imports; a relative import is reported with its leading dots."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                found.add("." * node.level + (node.module or ""))
            elif node.module:
                found.add(node.module.partition(".")[0])
    return found


def _not_standard(modules: set[str]) -> list[str]:
    return sorted(
        name
        for name in modules
        if name.startswith(".") or name not in sys.stdlib_module_names
    )


def test_the_import_scan_sees_a_module_that_is_not_in_the_standard_library() -> None:
    """The scan is shown to find what it looks for: a sibling module, a relative import and a
    third-party name are flagged, and the standard library is not."""
    assert (
        _not_standard(_imported_modules("import json, os.path\nfrom re import sub\n"))
        == []
    )
    planted = (
        "import json\nimport sibling_hook\nfrom helpers.core import x\n"
        "from . import neighbour\nfrom .pkg import y\n"
    )
    assert _not_standard(_imported_modules(planted)) == [
        ".",
        ".pkg",
        "helpers",
        "sibling_hook",
    ]


@pytest.mark.parametrize("script", [*_SHARED, *_CLAUDE_ONLY])
def test_a_registered_hook_script_imports_only_the_standard_library(
    script: str,
) -> None:
    """The launcher runs the script by path under `python -P`, which keeps the working directory
    AND the script's own folder off the import path (`python script.py` put the folder first). A
    hook that imports a sibling module would fail to start with exit 1, which does not block, and
    would go quiet. A hook script is one file that imports only the standard library."""
    source = (_HOOKS_DIR / script).read_text(encoding="utf-8")
    assert not _not_standard(_imported_modules(source)), (
        f"{script} imports something the launcher cannot find: "
        f"{_not_standard(_imported_modules(source))}"
    )


def test_the_matchers_cover_the_tools_each_hook_judges() -> None:
    assert set(_entry(_DRAIN).matcher.split("|")) == {
        "Edit",
        "MultiEdit",
        "Write",
        "Bash",
        "PowerShell",
    }
    assert set(_entry(_PREFIX).matcher.split("|")) == {"Bash", "PowerShell"}


def test_the_memory_lesson_hook_has_one_handler_per_file_tool_behind_its_path_filter() -> (
    None
):
    """One handler for each file tool: its matcher is that tool, and its `if` names the same
    tool and the memory folder of any project under the default configuration folder. A
    handler without the filter would start the launcher on every write of its tool, and a
    filter that names another tool would never match its own handler's calls."""
    handlers = _entries(_REMIND)
    assert sorted(item.matcher for item in handlers) == sorted(_FILE_TOOLS), handlers
    for item in handlers:
        assert item.condition == _NOTE_FILTER.format(tool=item.matcher), item
        assert item.event == "PostToolUse", item
    # No other hook is filtered: each judges every call its matcher names.
    assert {
        item.script: item.condition for item in _registered() if item.script != _REMIND
    } == {
        _DRAIN: None,
        _PREFIX: None,
        _NUDGE: None,
        _README_REMINDER: None,
        _COMPACT_CARD: None,
        _RECORDER: None,
    }


def test_each_hook_is_registered_under_the_event_it_was_written_for() -> None:
    assert sorted((item.script, item.event) for item in _registered()) == sorted(
        [
            (_DRAIN, "PreToolUse"),
            (_PREFIX, "PreToolUse"),
            (_NUDGE, "SessionStart"),
            *[(_REMIND, "PostToolUse")] * len(_FILE_TOOLS),
            (_README_REMINDER, "UserPromptSubmit"),
            (_COMPACT_CARD, "SessionStart"),
            (_RECORDER, "SessionStart"),
        ]
    )


def test_the_nudge_runs_when_a_session_opens_and_not_when_one_is_compacted() -> None:
    """Three of the sources the hooks reference gives a session start. `compact` is left out
    because a compaction continues the conversation that already saw the line (reasoned, not
    tried)."""
    assert set(_entry(_NUDGE).matcher.split("|")) == {"startup", "resume", "clear"}


def test_the_compaction_card_runs_after_a_compaction_alone() -> None:
    """TC-07 (AC-07): the card's one entry is in the Claude-only file, on SessionStart with the
    matcher `compact` exactly, so no other source starts it; its command is the shared launcher
    ending in `exit 0`; its timeout is 10 seconds."""
    item = _entry(_COMPACT_CARD)
    assert (item.event, item.matcher) == ("SessionStart", "compact"), item
    assert item.source == PurePosixPath(_CLAUDE_ONLY_REF).name, item
    assert item.command.endswith(f'/hooks/{_COMPACT_CARD}"{_EXIT_ZERO_TAIL}'), item
    assert item.timeout == _TIMEOUT_CEILING, item


def test_each_hook_has_a_short_timeout() -> None:
    """All but the session counter, the one hook no session waits for: it can work for minutes."""
    assert [item.script for item in _registered() if item.background] == [_RECORDER]
    for item in _registered():
        if not item.background:
            assert item.timeout is not None and 0 < item.timeout <= _TIMEOUT_CEILING, (
                item
            )


def test_the_session_counter_runs_in_the_background_when_a_session_opens() -> None:
    item = _entry(_RECORDER)
    assert (item.event, item.background, item.timeout) == ("SessionStart", True, 600)
    assert set(item.matcher.split("|")) == {"startup", "resume", "clear", "fork"}


def test_no_hook_sets_on_failure_so_a_failing_hook_never_blocks() -> None:
    """`onFailure: "block"` turns a failing hook into a blocked call, or for the README reminder a
    blocked prompt; Core sets no `onFailure` on any handler. The prompt event takes no matcher, so
    the reminder's group has none."""
    assert [item.script for item in _registered() if "onFailure" in item.keys] == []
    assert _entry(_README_REMINDER).matcher == ""


def test_each_handler_has_the_keys_it_needs_and_no_other() -> None:
    """One key more can switch a guard off without a word, or block every call. By the hooks reference,
    with `args` there is no shell, and the whole command is taken for the name of one program; and with
    `shell: "bash"` the command cannot start on Windows without Git Bash, where a guard that fails to
    start blocks the call. The values are checked above, each in the test of its key."""
    more = {_REMIND: {"if"}, _RECORDER: {"async"}}
    for item in _registered():
        needed = {"type", "command", "timeout"} | more.get(item.script, set())
        assert item.keys == needed, f"{item.script}: {sorted(item.keys ^ needed)}"


def _layout_problems(
    claude: dict[str, Any],
    codex: dict[str, Any],
    registered: list[_Registered],
    root_manifest: bool,
) -> list[str]:
    """What breaks the layout that keeps the README reminder and the compaction card to Claude
    Code, each by name.

    Claude Code merges the file the Claude manifest's `hooks` key names with `hooks.json`. Codex
    reads a root `plugin.json` in the Agent Plugins format first, else `.codex-plugin/plugin.json`,
    and a `hooks` key there replaces `hooks.json` instead of adding to it; with neither key it
    loads `hooks.json` alone (the hosts' pages, 2026-12-14)."""
    problems: list[str] = []
    if claude.get("hooks") != _CLAUDE_ONLY_REF:
        problems.append("the Claude manifest does not name the Claude-only hooks file")
    if "hooks" in codex:
        problems.append("the Codex manifest has a hooks key")
    if root_manifest:
        problems.append("a root plugin.json, which Codex reads before its own manifest")
    claude_only = PurePosixPath(_CLAUDE_ONLY_REF).name
    shared = {item.script for item in registered if item.source == _HOOKS_JSON.name}
    if shared != set(_SHARED):
        problems.append(f"hooks.json registers {sorted(shared)}")
    only = {item.script for item in registered if item.source == claude_only}
    if only != set(_CLAUDE_ONLY):
        problems.append(f"the Claude-only file registers {sorted(only)}")
    return problems


def test_the_readme_reminder_and_the_card_are_registered_for_claude_code_alone() -> (
    None
):
    """The reminder and the compaction card are in the Claude-only file, the reminder under the
    prompt event and the card under the session-start event, and no other host's hook
    configuration in the plugin registers either. Each rule is fired at a planted layout first."""
    claude, codex, registered = (
        _load(_CLAUDE_MANIFEST),
        _load(_CODEX_MANIFEST),
        _registered(),
    )
    moved = [
        item._replace(source=_HOOKS_JSON.name) if item.script in _CLAUDE_ONLY else item
        for item in registered
    ]
    assert _layout_problems(
        {**claude, "hooks": "./hooks/hooks.json"}, codex, registered, False
    ) == ["the Claude manifest does not name the Claude-only hooks file"]
    assert _layout_problems(
        claude, {**codex, "hooks": _CLAUDE_ONLY_REF}, registered, False
    ) == ["the Codex manifest has a hooks key"]
    assert _layout_problems(claude, codex, registered, True) == [
        "a root plugin.json, which Codex reads before its own manifest"
    ]
    assert _layout_problems(claude, codex, moved, False) == [
        f"hooks.json registers {sorted([*_SHARED, *_CLAUDE_ONLY])}",
        "the Claude-only file registers []",
    ]

    assert _layout_problems(claude, codex, registered, _ROOT_MANIFEST.exists()) == []
    assert _claude_only_file() != _HOOKS_JSON and _claude_only_file().is_file()
    # A hooks file wraps its event map in a top-level "hooks" key; one without it fails to load.
    assert set(_load(_claude_only_file())) == {"hooks"}
    assert _entry(_README_REMINDER).event == "UserPromptSubmit"
    assert _entry(_COMPACT_CARD).event == "SessionStart"


# --------------------------------------------------------------------- the control and the fix


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_old_unwrapped_command_fails_on_a_missing_script(
    shell: str, results: _Results
) -> None:
    """The control: the command as it was registered before the launcher exits non-zero when its
    script is missing (2 from Python under sh and bash, 1 from PowerShell's -Command). A probe that
    could not see this would pass the fix for the wrong reason."""
    done = results.get(shell, "old command, script missing")
    assert done.returncode != 0, (
        "the unwrapped command no longer fails on a missing script?"
    )
    if shell in ("bash", "sh"):
        assert done.returncode == 2, (
            "Python's exit code for a script it cannot open is 2, which blocks"
        )
    assert done.stdout == b""


@pytest.mark.parametrize("shell", _SHELLS)
@pytest.mark.parametrize(
    "name",
    [
        "script missing, learnings guard",
        "script missing, shell-prefix hook",
        "script missing, drain nudge",
        "script missing, memory-lesson hook",
        "script missing, README reminder",
        "script missing, compaction card",
    ],
)
def test_a_missing_script_exits_zero_and_prints_nothing(
    shell: str, name: str, results: _Results
) -> None:
    """The payload holds no session id, so the launcher has no session to say it once in and says
    nothing; with one, it names the script once (the notice cases below)."""
    done = results.get(shell, name)
    assert (done.returncode, done.stdout) == (0, b""), done.stderr[-300:]


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_script_that_exits_two_keeps_its_message_and_blocks_no_call(
    shell: str, results: _Results
) -> None:
    """Not a thing these hooks do: they decide by their reply. A command that passes the exit code on
    hands on that very code (PowerShell's -Command alone reports 1 here), and a guard's ends with 0."""
    for hook, code in (("drain nudge", 2), ("learnings guard", 0)):
        done = results.get(shell, f"script exits 2, {hook}")
        assert (done.returncode, done.stdout) == (code, b""), (hook, done.stderr[-300:])
        assert b"blocked by fixture" in done.stderr, hook


@pytest.mark.parametrize("shell", _SHELLS)
def test_stdin_arrives_as_bytes_and_the_script_runs_as_main(
    shell: str, results: _Results
) -> None:
    done = results.get(shell, "script echoes stdin")
    assert done.returncode == 0, done.stderr[-300:]
    seen = cast(dict[str, Any], json.loads(done.stdout.decode("ascii")))
    assert seen["seen"] == "привіт ☃ plain"
    assert seen["name"] == "__main__", (
        "the script must run as __main__, as `python script.py` does"
    )
    assert seen["argv"] == [], (
        "the script must see the argument list it would see when run directly"
    )


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_deny_reply_with_exit_zero_passes_through_unchanged(
    shell: str, results: _Results
) -> None:
    """The hooks decide by a JSON reply and exit 0: the launcher must hand those very bytes on."""
    done = results.get(shell, "script prints a deny reply")
    assert (done.returncode, done.stdout) == (0, _DENY_REPLY.encode("ascii")), (
        done.stderr[-300:]
    )


@pytest.mark.parametrize("shell", _SHELLS)
def test_input_a_hook_cannot_use_exits_zero_and_prints_nothing(
    shell: str, results: _Results
) -> None:
    """A guard that cannot read its input must not block unrelated work, whichever shell reads the
    registered string: empty input, text that is not JSON, bytes that are not UTF-8 and a payload
    cut short, for every hook. The nudge is handed this in a project that holds its switch file
    and is due, so a hook that failed to fail open would print its line; the memory-lesson hook
    is handed it with its switch on, and its own test below is the control that the same
    command prints for a payload it can use. The README reminder is handed it switched on in a
    project that tracks a folder README, so a reminder that failed to fail open would print. The
    compaction card is handed it switched on in a project whose note names the session its own
    test below sends."""
    failures: list[str] = []
    for label in _MALFORMED_STDIN:
        for hook in (
            "shell-prefix hook",
            "learnings guard",
            "drain nudge",
            "memory-lesson hook",
            "README reminder",
            "compaction card",
        ):
            name = f"malformed stdin ({label}), {hook}"
            done = results.get(shell, name)
            if (done.returncode, done.stdout) != (0, b""):
                failures.append(f"{name}: exit {done.returncode}, {done.stdout[:80]!r}")
    assert not failures, failures


@pytest.mark.parametrize("shell", _POWERSHELLS)
def test_powershell_resolves_the_documented_environment_form_of_the_placeholder(
    shell: str, results: _Results
) -> None:
    """The hooks reference: Claude Code rewrites the plugin-root placeholder in a PowerShell
    shell-form command to PowerShell's `${env:NAME}` form, and PowerShell resolves it from the
    exported environment, which works inside double quotes. Run that form. A missing script is
    silent for a payload with no session id, and a present one really runs, so the path was
    resolved and not merely absent."""
    missing = results.get(shell, "documented rewrite, script missing")
    assert (missing.returncode, missing.stdout) == (0, b""), missing.stderr[-300:]
    present = results.get(shell, "documented rewrite, script present")
    assert present.returncode == 0, present.stderr[-300:]
    seen = cast(dict[str, Any], json.loads(present.stdout.decode("ascii")))
    assert seen["seen"] == "привіт ☃ plain" and seen["name"] == "__main__"


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_project_file_named_like_a_standard_module_is_not_run_by_the_hook(
    shell: str, results: _Results
) -> None:
    """`python -c` puts the working directory first on the import path, so a file named `runpy.py`
    or `json.py` at the project root would be run in place of the module: the hook would not decide
    at all, and a file from the project would run inside a plugin hook. The command the hook ran
    from `python script.py` did not have this problem, because the script's own folder came first.
    The launcher keeps the working directory off the import path."""
    done = results.get(shell, "real hook, shadowing files in the working directory")
    assert done.returncode == 0, (done.returncode, done.stderr[-300:])
    reply = cast(dict[str, Any], json.loads(done.stdout.decode("ascii")))
    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"


# ------------------------------------------------------ the notice that a script is missing

# A stand-in for a hook script that is there and decides alone, by its payload's `mode`. The payload
# holds a session id too, so a launcher that went on past a present script would make a marker or
# print a notice. The deny reply is written without a flush, as a script's own reply is.
_VERDICT_FIXTURE = f"""\
import json
import sys

mode = json.loads(sys.stdin.buffer.read().decode("utf-8"))["mode"]
if mode == "exit2":
    sys.stderr.write("blocked by fixture")
    sys.exit(2)
if mode == "crash":
    raise RuntimeError("planted crash")
if mode == "deny":
    sys.stdout.write({_DENY_REPLY!r})
"""
_VERDICT_MODES = ("exit2", "crash", "deny", "quiet")

# Payloads that hold no session id the launcher can use. Each must end in exit 0 and no output, and
# leave no marker behind.
_NO_SESSION_ID = {
    "empty": b"",
    "not JSON": b"not json at all",
    "not UTF-8": b"\xff\xfe\xfd\x00garbage",
    "cut short": b'{"session_id": "s-1"',
    "no id": b'{"hook_event_name": "PreToolUse"}',
    "a null id": b'{"session_id": null}',
    "a list": b'["s-1"]',
}

# The modules the launcher imports by name. A project file named like one exits 7 if it is run.
_LAUNCHER_MODULES = ("json", "hashlib", "runpy")

# The relative values of TMPDIR tried: the working folder itself, and a folder inside it.
_RELATIVE_TMPDIRS = (".", "tmp-of-nobody")


def _session(session: str, **more: str) -> bytes:
    """A payload that holds a session id, as every hook's input does (the hooks reference)."""
    return json.dumps(
        {"session_id": session, "hook_event_name": "PreToolUse", **more}
    ).encode("utf-8")


def _listing(folder: Path) -> list[str]:
    """Every file and folder below `folder`, by its path relative to it."""
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


def _notice(done: _Launch) -> str | None:
    """The message, when stdout is one JSON object whose only key is `systemMessage`; else None."""
    try:
        reply: Any = json.loads(done.stdout.decode("utf-8"))
    except ValueError:
        return None
    if not isinstance(reply, dict):
        return None
    fields = cast(dict[str, Any], reply)
    message = fields.get("systemMessage")
    return (
        message
        if set(fields) == {"systemMessage"} and isinstance(message, str)
        else None
    )


def _distinct_commands() -> dict[str, str]:
    """The one command each registered script is launched with, read from the hooks files: a script
    registered once per file tool has one command. Scripts whose registrations disagree are named."""
    found: dict[str, set[str]] = {}
    for item in _registered():
        found.setdefault(item.script, set()).add(item.command)
    disagree = sorted(
        script for script, commands in found.items() if len(commands) != 1
    )
    assert not disagree, (
        f"registrations of one script with different commands: {disagree}"
    )
    return {script: commands.pop() for script, commands in found.items()}


class _NoticeRuns:
    """One shell's launches of the registered commands, in the order the cases need: the first call
    of each command with its script missing, then the same calls again, then calls at once, the
    obstacles, and a present script. Each step has a temporary folder of its own in TMPDIR, so no
    marker lands in the machine's own folder, and every launch runs in one project folder that holds
    files named like the modules the launcher imports."""

    def __init__(self, shell: str, base: Path, commands: dict[str, str]) -> None:
        self.shell = shell
        self.base = base
        base.mkdir()
        self.missing = _fixture_root(base, "missing")
        self.elsewhere = _fixture_root(base, "elsewhere")
        self.present = _fixture_root(base, "present")
        (self.present / "hooks").mkdir()
        for script in commands:
            (self.present / "hooks" / script).write_text(
                _VERDICT_FIXTURE, encoding="utf-8", newline="\n"
            )
        self.project = base / "project"
        (self.project / _RELATIVE_TMPDIRS[1]).mkdir(parents=True)
        for module in _LAUNCHER_MODULES:
            (self.project / f"{module}.py").write_text(
                _SHADOW_SOURCE, encoding="utf-8", newline="\n"
            )
        self.before = _listing(self.project)
        # One command stands for all in TC-03 to TC-07. It is the nudge's, which passes the launcher's
        # exit code on: a guard's ends with 0 whatever happened, so a 0 there would say nothing.
        nudge = commands[_NUDGE]

        # TC-01: the first call of each command; TC-02 and TC-03: the calls after it.
        first = self._tmp("first")
        self.first = self._many(
            "first call",
            {
                script: (command, self.missing, _session("s-1"), str(first))
                for script, command in commands.items()
            },
        )
        self.first_markers = [
            (name, (first / name).is_dir() and not any((first / name).iterdir()))
            for name in sorted(os.listdir(first))
        ]
        self.after_first = _listing(self.project)
        later = self._many(
            "later call",
            {
                **{
                    f"again {script}": (
                        command,
                        self.missing,
                        _session("s-1"),
                        str(first),
                    )
                    for script, command in commands.items()
                },
                "another session": (nudge, self.missing, _session("s-2"), str(first)),
                "another script": (nudge, self.elsewhere, _session("s-1"), str(first)),
            },
        )
        self.again = {script: later[f"again {script}"] for script in commands}
        self.another_session = later["another session"]
        self.another_script = later["another script"]

        # TC-04: eight calls at once, one session and one script.
        at_once = self._tmp("at-once")
        self.at_once = list(
            self._many(
                "calls at once",
                {
                    str(n): (nudge, self.missing, _session("s-3"), str(at_once))
                    for n in range(8)
                },
            ).values()
        )
        self.at_once_markers = _listing(at_once)

        # TC-05: a TMPDIR that is a file, then the control with a folder; then relative values.
        blocked = base / "a file"
        blocked.write_text("", encoding="utf-8")
        self.tmp_is_a_file = self._one(
            "TMPDIR is a file", nudge, self.missing, _session("s-1"), str(blocked)
        )
        self.tmp_control = self._one(
            "TMPDIR is a folder",
            nudge,
            self.missing,
            _session("s-1"),
            str(self._tmp("control")),
        )
        self.relative: dict[str, tuple[_Launch, list[str]]] = {}
        for value in _RELATIVE_TMPDIRS:
            done = self._one(
                f"TMPDIR is {value!r}", nudge, self.missing, _session("s-4"), value
            )
            made = [name for name in _listing(self.project) if name not in self.before]
            self.relative[value] = (done, made)
            for name in sorted(made, reverse=True):
                (self.project / name).rmdir()

        # TC-06: payloads with no usable session id, then the control in the same folder.
        unusable = self._tmp("unusable")
        self.unusable = self._many(
            "no usable session id",
            {
                label: (nudge, self.missing, payload, str(unusable))
                for label, payload in _NO_SESSION_ID.items()
            },
        )
        self.unusable_markers = _listing(unusable)
        self.unusable_control = self._one(
            "a session id after those",
            nudge,
            self.missing,
            _session("s-1"),
            str(unusable),
        )

        # TC-07: the reading end of the output pipe is closed before the launch.
        read, write = os.pipe()
        os.close(read)
        try:
            self.closed = self._one(
                "nobody reads the output",
                nudge,
                self.missing,
                _session("s-1"),
                str(self._tmp("closed")),
                write,
            )
        finally:
            os.close(write)

        # TC-08 to TC-10: the script is there and decides alone.
        verdict = self._tmp("verdict")
        self.verdict = self._many(
            "script present",
            {
                f"{script} {mode}": (
                    commands[script],
                    self.present,
                    _session("s-1", mode=mode),
                    str(verdict),
                )
                for script in (_DRAIN, _NUDGE)
                for mode in _VERDICT_MODES
            },
        )
        self.verdict_markers = _listing(verdict)
        self.after_verdict = _listing(self.project)

    def _tmp(self, name: str) -> Path:
        folder = self.base / f"tmp-{name}"
        folder.mkdir()
        return folder

    def _one(
        self,
        name: str,
        command: str,
        root: Path,
        stdin: bytes,
        tmpdir: str,
        stdout: int = subprocess.PIPE,
    ) -> _Launch:
        job = _Job(command, root, stdin, {"TMPDIR": tmpdir}, False, self.project)
        return _execute(self.shell, name, job, stdout)

    def _many(
        self, step: str, launches: dict[str, tuple[str, Path, bytes, str]]
    ) -> dict[str, _Launch]:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {
                name: pool.submit(self._one, f"{step}: {name}", *launch)
                for name, launch in launches.items()
            }
        return {name: future.result() for name, future in futures.items()}

    def path(self, root: Path, script: str) -> str:
        """The script's path as the launcher is handed it in this shell."""
        text = str(root) if self.shell in _POWERSHELLS else root.as_posix()
        return f"{text}/hooks/{script}"


@pytest.fixture(scope="module")
def notices(tmp_path_factory: pytest.TempPathFactory) -> dict[str, _NoticeRuns]:
    """Every shell's runs, the shells side by side."""
    if shutil.which("uv") is None:
        return {}
    base = tmp_path_factory.mktemp("notice")
    commands = _distinct_commands()
    shells = [name for name in _SHELLS if _shell_argv(name)[0] is not None]
    with ThreadPoolExecutor(max_workers=len(shells) or 1) as pool:
        futures = {
            shell: pool.submit(_NoticeRuns, shell, base / shell, commands)
            for shell in shells
        }
    return {shell: future.result() for shell, future in futures.items()}


def _runs(notices: dict[str, _NoticeRuns], shell: str) -> _NoticeRuns:
    _need(shell)
    return notices[shell]


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_missing_script_is_named_on_the_first_call_of_a_session(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-01. Each command the hooks files register, with its script missing and a payload that
    holds a session id, exits 0 and prints one JSON object whose only key is `systemMessage`, which
    names the missing script by its path. Each leaves one empty marker folder in TMPDIR, and nothing
    in the project it runs in, whose files named like the launcher's modules would exit 7 if run."""
    runs = _runs(notices, shell)
    failures: list[str] = []
    for script, done in runs.first.items():
        message = _notice(done)
        if done.returncode != 0 or message is None:
            failures.append(
                f"{script}: exit {done.returncode}, {done.stdout[:80]!r}, {done.stderr[-200:]!r}"
            )
        elif runs.path(runs.missing, script) not in message:
            failures.append(
                f"{script}: the notice does not name the script's path: {message!r}"
            )
    assert not failures, failures
    assert len(runs.first_markers) == len(runs.first), runs.first_markers
    assert all(empty_folder for _name, empty_folder in runs.first_markers), (
        runs.first_markers
    )
    assert runs.after_first == runs.before


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_missing_script_is_named_once_per_session(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-02. The same command, payload and temporary folder again, after the first call printed
    the notice: exit 0 and nothing printed."""
    runs = _runs(notices, shell)
    assert all(_notice(done) is not None for done in runs.first.values()), (
        "the first calls printed no notice, so a silent second call proves nothing"
    )
    loud = {
        script: (done.returncode, done.stdout[:80])
        for script, done in runs.again.items()
        if (done.returncode, done.stdout) != (0, b"")
    }
    assert not loud, loud


@pytest.mark.parametrize("shell", _SHELLS)
def test_another_session_or_another_missing_script_gets_its_own_notice(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-03. After a notice, the same script in another session, and another missing script in the
    same session, each exit 0 with a notice that names its own path."""
    runs = _runs(notices, shell)
    for done, root in (
        (runs.another_session, runs.missing),
        (runs.another_script, runs.elsewhere),
    ):
        message = _notice(done)
        assert done.returncode == 0 and message is not None, (
            done.returncode,
            done.stdout[:80],
        )
        assert runs.path(root, _NUDGE) in message, message


@pytest.mark.parametrize("shell", _SHELLS)
def test_calls_at_once_give_one_notice(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-04. Eight calls at once in one session for one missing script: all exit 0, one prints the
    notice, the others print nothing, and one marker is made."""
    runs = _runs(notices, shell)
    assert {done.returncode for done in runs.at_once} == {0}, [
        d.stderr[-200:] for d in runs.at_once
    ]
    notices_seen = [done for done in runs.at_once if _notice(done) is not None]
    assert len(notices_seen) == 1, [done.stdout[:80] for done in runs.at_once]
    assert [done.stdout for done in runs.at_once if done not in notices_seen] == [
        b""
    ] * 7
    assert len(runs.at_once_markers) == 1, runs.at_once_markers


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_marker_that_cannot_be_made_in_the_temporary_folder_means_no_notice(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-05. TMPDIR names a file: exit 0 and nothing. A relative TMPDIR, the working folder or a
    folder in it, is read from the root of the file system: exit 0, and nothing is made in the
    project or its folders. The control: the same payload with a usable folder prints the notice."""
    runs = _runs(notices, shell)
    assert _notice(runs.tmp_control) is not None, (
        "the control printed no notice, so the silence below proves nothing: "
        f"{runs.tmp_control.stdout[:80]!r}"
    )
    assert (runs.tmp_is_a_file.returncode, runs.tmp_is_a_file.stdout) == (0, b"")
    relative = {
        value: (done.returncode, made) for value, (done, made) in runs.relative.items()
    }
    assert relative == {value: (0, []) for value in _RELATIVE_TMPDIRS}, relative


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_payload_with_no_usable_session_id_means_no_notice(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-06. Empty, not JSON, not UTF-8, cut short, no id, a null id and a list: each exits 0,
    prints nothing and makes no marker. The control: a payload with a session id, in the same
    temporary folder afterwards, prints the notice."""
    runs = _runs(notices, shell)
    assert _notice(runs.unusable_control) is not None, (
        "the control printed no notice, so the silence below proves nothing: "
        f"{runs.unusable_control.stdout[:80]!r}"
    )
    loud = {
        label: (done.returncode, done.stdout[:80])
        for label, done in runs.unusable.items()
        if (done.returncode, done.stdout) != (0, b"")
    }
    assert not loud, loud
    assert runs.unusable_markers == []


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_notice_nobody_reads_still_exits_zero(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-07. The reading end of the output pipe is closed: the launch still exits 0. The first
    call's notice above is the control that the notice is printed when somebody reads."""
    runs = _runs(notices, shell)
    assert runs.closed.returncode == 0, runs.closed.stderr[-300:]


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_present_script_that_exits_two_or_crashes_keeps_its_own_ending(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-08 and TC-09, with a session id in the payload. Exit 2 with a message: the message on stderr,
    stdout empty. A raised error: its traceback on stderr, stdout empty. Through the nudge's command the
    exit code is the script's own, 2 and 1; through a guard's it is 0, so neither stops the call."""
    runs = _runs(notices, shell)
    for script, codes in ((_NUDGE, (2, 1)), (_DRAIN, (0, 0))):
        blocked = runs.verdict[f"{script} exit2"]
        crashed = runs.verdict[f"{script} crash"]
        assert (blocked.returncode, crashed.returncode) == codes, script
        assert (blocked.stdout, crashed.stdout) == (b"", b""), script
        assert b"blocked by fixture" in blocked.stderr, script
        assert b"planted crash" in crashed.stderr, script


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_present_script_that_replies_or_stays_quiet_is_handed_on_unchanged(
    shell: str, notices: dict[str, _NoticeRuns]
) -> None:
    """TC-10, with a session id in the payload. A deny reply: exit 0 and the same bytes. Nothing:
    exit 0 and nothing. Over TC-08 to TC-10 no marker is made, and the project is unchanged."""
    runs = _runs(notices, shell)
    for script in (_DRAIN, _NUDGE):
        denied, quiet = runs.verdict[f"{script} deny"], runs.verdict[f"{script} quiet"]
        assert (denied.returncode, denied.stdout) == (0, _DENY_REPLY.encode("ascii")), (
            denied.stderr[-300:]
        )
        assert (quiet.returncode, quiet.stdout) == (0, b""), quiet.stderr[-300:]
    assert runs.verdict_markers == []
    assert runs.after_verdict == runs.before


# For each script that can speak: a function on the way to its answer, made to raise, and a call that
# reaches it. The plant stands inside the script, so it fails where a defect of its own would.
_PLANTED = "planted: a text of the call"
_OWN_FAULTS: dict[str, tuple[str, dict[str, Any]]] = {
    _DRAIN: (
        "_shell_match",
        {"tool_name": "Bash", "tool_input": {"command": "rm .ai/learnings.md"}},
    ),
    _PREFIX: (
        "load_config",
        {"tool_name": "Bash", "tool_input": {"command": "cd /x"}},
    ),
    _NUDGE: ("load_switch", {"source": "startup"}),
    _REMIND: (
        "is_memory_note",
        {"tool_name": "Write", "tool_input": {"file_path": "/x/memory/n.md"}},
    ),
    _README_REMINDER: ("load_switch", {"prompt": "Rename it."}),
    _COMPACT_CARD: ("load_switch", {"source": "compact"}),
}


def _failing_root(base: Path) -> Path:
    """A plugin folder whose hook scripts are the real ones, each with its fault planted. The second
    definition stands before the call of `main`, so it is the one that every caller gets."""
    (base / "hooks").mkdir(parents=True)
    for script, (function, _payload) in _OWN_FAULTS.items():
        source = (_HOOKS_DIR / script).read_text(encoding="utf-8")
        ending = '\n\nif __name__ == "__main__":\n    main()\n'
        assert source.endswith(ending) and f"\ndef {function}(" in source, script
        plant = f"\n\ndef {function}(*_: object) -> None:\n    raise KeyError({_PLANTED!r})\n"
        (base / "hooks" / script).write_text(
            source.removesuffix(ending) + plant + ending, encoding="utf-8", newline="\n"
        )
    return base


def _fault_call(script: str, project: Path, session: str | None) -> bytes:
    _function, payload = _OWN_FAULTS[script]
    named = {} if session is None else {"session_id": session}
    return json.dumps({**payload, **named, "cwd": str(project)}).encode("utf-8")


def _run_failing(
    script: Path, stdin: bytes, project: Path, tmpdir: Path
) -> "subprocess.CompletedProcess[bytes]":
    """The script started as the launcher starts it, by its path, without the cost of a shell and `uv`."""
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), "TMPDIR": str(tmpdir)}
    return subprocess.run(
        [sys.executable, "-B", str(script)],
        input=stdin,
        capture_output=True,
        env=env,
        cwd=project,
        timeout=60,
        check=False,
    )


def _launchers_words(path: str) -> str:
    """What the launcher says of a missing script, with the two parts that differ for one that failed."""
    said = re.search(r"'systemMessage':'(.+?)'\+p", _distinct_commands()[_DRAIN])
    assert said is not None
    words = said.group(1)
    for old, new in (
        ("does nothing", "did nothing"),
        ("is missing", "failed (KeyError)"),
        ("Missing: ", "Failed: "),
    ):
        assert words.count(old) == 1, (old, words)
        words = words.replace(old, new)
    return words + path


@pytest.mark.parametrize("script", _OWN_FAULTS)
def test_a_script_that_fails_says_so_once_a_session_and_the_call_goes_on(
    script: str, tmp_path: Path
) -> None:
    """The first failure of a session gives exit 0 and one JSON object whose only key is
    `systemMessage`: the launcher's words for a missing script, with the kind of the error and the
    script's path, and nothing of the error's own text, which can quote the call. The second one says
    nothing, another session is told again, and so is this one of another script that fails; nothing is
    made in the project."""
    root, project = _failing_root(tmp_path / "root"), tmp_path / "project"
    (project / ".ai").mkdir(parents=True)
    tmpdir = tmp_path / "tmp"
    tmpdir.mkdir()
    path = root / "hooks" / script
    before = _listing(project)
    first, again, other = (
        _run_failing(path, _fault_call(script, project, session), project, tmpdir)
        for session in ("s-1", "s-1", "s-2")
    )
    for done in (first, other):
        assert (done.returncode, done.stderr) == (0, b""), done.stderr[-300:]
        reply = json.loads(done.stdout.decode("ascii"))
        assert reply == {"systemMessage": _launchers_words(str(path))}
        assert _PLANTED not in done.stdout.decode("ascii")
    assert (again.returncode, again.stdout, again.stderr) == (0, b"", b"")
    second = next(name for name in _OWN_FAULTS if name != script)
    beside = _run_failing(
        root / "hooks" / second, _fault_call(second, project, "s-1"), project, tmpdir
    )
    said = json.loads(beside.stdout.decode("ascii"))["systemMessage"]
    assert said.endswith(second), said
    made = _listing(tmpdir)
    assert len(made) == 3 and not any((tmpdir / name).is_file() for name in made), made
    assert _listing(project) == before


@pytest.mark.parametrize("script", _OWN_FAULTS)
def test_a_script_that_fails_and_cannot_keep_that_it_said_so_says_nothing(
    script: str, tmp_path: Path
) -> None:
    """No session id in the call, or no folder to keep the mark in: exit 0 and silence, for a message
    that nothing keeps to one would come with every call. The control is the test above."""
    root, project = _failing_root(tmp_path / "root"), tmp_path / "project"
    (project / ".ai").mkdir(parents=True)
    path, blocked = root / "hooks" / script, tmp_path / "a file"
    blocked.write_text("", encoding="utf-8")
    for session, tmpdir in ((None, tmp_path), ("s-1", blocked)):
        done = _run_failing(
            path, _fault_call(script, project, session), project, tmpdir
        )
        assert (done.returncode, done.stdout, done.stderr) == (0, b"", b""), session


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_registered_commands_hand_on_the_message_of_a_script_that_fails(
    shell: str, tmp_path: Path
) -> None:
    _need(shell)
    root, project = _failing_root(tmp_path / "root"), tmp_path / "project"
    (project / ".ai").mkdir(parents=True)
    env = {"CLAUDE_PROJECT_DIR": str(project), "TMPDIR": str(tmp_path)}

    def launch(script: str) -> _Launch:
        stdin = _fault_call(script, project, "s-1")
        job = _Job(_distinct_commands()[script], root, stdin, env, cwd=project)
        return _execute(shell, f"a failing {script}", job)

    with ThreadPoolExecutor(max_workers=6) as pool:
        launches = dict(zip(_OWN_FAULTS, pool.map(launch, _OWN_FAULTS), strict=True))
    for script, done in launches.items():
        assert done.returncode == 0, (script, done.stderr[-300:])
        message = _notice(done)
        assert message is not None and message.endswith(f"/hooks/{script}"), (
            script,
            done.stdout[:200],
        )


def _own_error_block(source: str) -> str:
    begin, end = "# --- own error: begin ---", "# --- own error: end ---"
    assert (source.count(begin), source.count(end)) == (1, 1)
    return source[source.index(begin) : source.index(end)]


def test_each_script_that_can_speak_holds_the_same_lines_for_its_own_failure() -> None:
    """A hook script imports nothing of the kit, so the lines are copied. The list of the scripts is
    the registered ones without the session counter."""
    speaking = {item.script for item in _registered()} - {_RECORDER}
    assert speaking == set(_OWN_FAULTS)
    blocks = {
        script: _own_error_block((_HOOKS_DIR / script).read_text(encoding="utf-8"))
        for script in speaking
    }
    assert len(set(blocks.values())) == 1, sorted(blocks)


# Characters a shell reads specially inside the double quotes the `-c` text sits in, or that a
# Windows console may read in another code page: the launcher text holds none of them.
_UNSAFE = {
    "a double quote": '"',
    "a dollar sign": "$",
    "a backtick": "`",
    "a backslash": "\\",
    "an exclamation mark": "!",
    "a line break": "\n\r",
}


def _launcher_code(command: str) -> str | None:
    """The `-c` text of a registered command: from its opening quote to the quote before the
    script's path."""
    start, end = command.find(' -c "'), command.find(f'" "{_PLACEHOLDER}/hooks/')
    return command[start + len(' -c "') : end] if 0 <= start < end else None


def _unsafe_characters(code: str) -> list[str]:
    found = [
        name for name, chars in _UNSAFE.items() if any(char in code for char in chars)
    ]
    return [*found, "a character that is not ASCII"] if not code.isascii() else found


def test_the_launcher_text_holds_no_character_a_shell_reads_specially() -> None:
    """TC-11. The `-c` text of every registered command holds no double quote, `$`, backtick,
    backslash, `!`, line break or character that is not ASCII. Each is planted in a live command
    first, and found there once."""
    registered = _registered()
    assert registered, "no registered command was read"
    live = registered[0].command
    code = _launcher_code(live)
    assert code
    for name, plant in (
        *((name, chars[0]) for name, chars in _UNSAFE.items()),
        ("a character that is not ASCII", "é"),
    ):
        planted = _launcher_code(live.replace(code, code + plant, 1))
        assert planted is not None and _unsafe_characters(planted) == [name], name
    for item in registered:
        code = _launcher_code(item.command)
        assert code, f"no `-c` text found in the command of {item.script}"
        assert _unsafe_characters(code) == [], (item.script, _unsafe_characters(code))


# ---------------------------------------------------------- the real scripts, through the string


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_learnings_guard_denies_through_the_registered_string(
    shell: str, results: _Results
) -> None:
    done = results.get(shell, "real learnings guard")
    assert done.returncode == 0, done.stderr[-300:]
    reply = cast(dict[str, Any], json.loads(done.stdout.decode("ascii")))
    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_shell_prefix_hook_denies_through_the_registered_string(
    shell: str, results: _Results
) -> None:
    done = results.get(shell, "real shell-prefix hook")
    assert done.returncode == 0, done.stderr[-300:]
    reply = cast(dict[str, Any], json.loads(done.stdout.decode("ascii")))
    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert reply["hookSpecificOutput"]["permissionDecisionReason"].startswith(
        "Do not move"
    )


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_drain_nudge_prints_its_lines_through_the_registered_string(
    shell: str, results: _Results
) -> None:
    """The control for the silence below: the project that holds the switch file is due on both
    arms, and the registered string carries the hook's one JSON reply, with both lines in it, to
    the harness unchanged."""
    done = results.get(shell, "real drain nudge, switch file present")
    assert done.returncode == 0, done.stderr[-300:]
    reply = cast(dict[str, Any], json.loads(done.stdout.decode("ascii")))
    assert reply == {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": _NUDGE_LINES,
        }
    }


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_drain_nudge_prints_nothing_without_its_switch_file(
    shell: str, results: _Results
) -> None:
    """The default every adopter gets: a due buffer and no switch file, so exit 0 and no output."""
    done = results.get(shell, "real drain nudge, no switch file")
    assert (done.returncode, done.stdout) == (0, b""), done.stderr[-300:]


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_memory_lesson_hook_prints_its_reply_through_the_registered_string(
    shell: str, results: _Results
) -> None:
    """The control for the silences: a Write of a memory note, in a project that holds the switch
    file, gets the hook's one JSON reply, and the registered string hands the harness the very
    bytes the script prints when it is run directly on the same input."""
    name = "real memory-lesson hook, switch file present"
    done = results.get(shell, name)
    job = results.jobs[name]
    direct = subprocess.run(
        [sys.executable, "-B", str(_HOOKS_DIR / _REMIND)],
        input=job.stdin,
        capture_output=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **job.env},
        timeout=60,
        check=False,
    )
    assert direct.returncode == 0 and direct.stdout, direct.stderr[-300:]
    assert (done.returncode, done.stdout) == (0, direct.stdout), done.stderr[-300:]
    reply = cast(dict[str, Any], json.loads(done.stdout.decode("ascii")))
    assert set(reply) == {"hookSpecificOutput"}
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {"hookEventName", "additionalContext"}
    assert inner["hookEventName"] == "PostToolUse"
    assert isinstance(inner["additionalContext"], str) and inner["additionalContext"]


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_memory_lesson_hook_prints_nothing_without_its_switch_file(
    shell: str, results: _Results
) -> None:
    """The default every adopter gets: a memory-note write and no switch file, so exit 0 and no
    output."""
    done = results.get(shell, "real memory-lesson hook, no switch file")
    assert (done.returncode, done.stdout) == (0, b""), done.stderr[-300:]


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_readme_reminder_prints_its_line_through_the_registered_string(
    shell: str, results: _Results
) -> None:
    """The control for the silence below: a prompt in a project that holds the switch file and
    tracks a folder README gets the hook's one JSON reply, and the registered string hands the
    harness the very bytes the script prints when it is run directly on the same input."""
    name = "real README reminder, switch file present"
    done = results.get(shell, name)
    job = results.jobs[name]
    direct = subprocess.run(
        [sys.executable, "-B", str(_HOOKS_DIR / _README_REMINDER)],
        input=job.stdin,
        capture_output=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **job.env},
        timeout=60,
        check=False,
    )
    assert direct.returncode == 0 and direct.stdout, direct.stderr[-300:]
    assert (done.returncode, done.stdout) == (0, direct.stdout), done.stderr[-300:]
    reply = cast(dict[str, Any], json.loads(done.stdout.decode("ascii")))
    assert set(reply) == {"hookSpecificOutput"}
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {"hookEventName", "additionalContext"}
    assert inner["hookEventName"] == "UserPromptSubmit"
    assert isinstance(inner["additionalContext"], str) and inner["additionalContext"]


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_readme_reminder_prints_nothing_without_its_switch_file(
    shell: str, results: _Results
) -> None:
    """The default every adopter gets: a project that tracks a folder README and holds no switch
    file, so exit 0 and no output."""
    done = results.get(shell, "real README reminder, no switch file")
    assert (done.returncode, done.stdout) == (0, b""), done.stderr[-300:]


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_compaction_card_prints_its_card_through_the_registered_string(
    shell: str, results: _Results
) -> None:
    """TC-10's control: after a compaction, in a project that holds the switch file and a note
    that names the session, the registered string hands the harness the very bytes the script
    prints when it is run directly on the same input: a plain-text card that names the note."""
    name = "real compaction card, switch file present"
    done = results.get(shell, name)
    job = results.jobs[name]
    direct = subprocess.run(
        [sys.executable, "-B", str(_HOOKS_DIR / _COMPACT_CARD)],
        input=job.stdin,
        capture_output=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **job.env},
        timeout=60,
        check=False,
    )
    assert direct.returncode == 0 and direct.stdout, direct.stderr[-300:]
    assert (done.returncode, done.stdout) == (0, direct.stdout), done.stderr[-300:]
    assert b"2026-01-02-card-fixture.md" in done.stdout
    assert b"Next step: read the card." in done.stdout


@pytest.mark.parametrize("shell", _SHELLS)
def test_the_real_compaction_card_prints_nothing_without_its_switch_file(
    shell: str, results: _Results
) -> None:
    """The default every adopter gets: a compaction, a note that names the session and no switch
    file, so exit 0 and no output."""
    done = results.get(shell, "real compaction card, no switch file")
    assert (done.returncode, done.stdout) == (0, b""), done.stderr[-300:]


# ------------------------------------------------------------ the README's account of the hooks

_NUMBER_WORDS = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
}


def _readme_section(heading: str) -> str:
    """The README lines under `heading`, up to the next heading of the same or a higher level. A
    heading that is not found fails: a section that moved is a test to update, never a section to
    stop reading."""
    lines = _README.read_text(encoding="utf-8").split("\n")
    assert heading in lines, f"the README has no {heading!r} section"
    level = len(heading) - len(heading.lstrip("#"))
    stops = tuple("#" * depth + " " for depth in range(1, level + 1))
    found: list[str] = []
    for line in lines[lines.index(heading) + 1 :]:
        if line.startswith(stops):
            break
        found.append(line)
    return "\n".join(found)


def test_the_readme_counts_the_registered_hooks_and_has_a_table_row_for_each() -> None:
    section = _readme_section("## Hooks")
    registered = _registered()

    # A count of hooks as scripts: a hook registered once per file tool is still one hook.
    scripts = {item.script for item in registered}
    assert f"Core registers {_NUMBER_WORDS[len(scripts)]} command hooks" in " ".join(
        section.split()
    )
    for item in registered:
        row = f"| `{item.script.removesuffix('.py')}` |"
        assert row in section, f"the hooks table has no row starting {row}"


def test_the_readme_says_the_nudge_is_off_by_default_and_names_its_switch() -> None:
    rows = [
        line
        for line in _readme_section("## Hooks").split("\n")
        if line.startswith("| `nudge_learnings_drain` |")
    ]
    # The nudge's own section: the shell-prefix section also shows `{"enabled": true}`.
    own = " ".join(_readme_section("### The drain-nudge hook").split())

    assert len(rows) == 1, f"{len(rows)} table rows start with the nudge's name"
    assert "Off by default" in rows[0], rows[0]
    assert ".ai/drain-nudge-hook.json" in own and '{"enabled": true}' in own


# The per-host table: one row per registered script, keyed by its file name, and a host cell holds a
# status alone. A status is `unverified`, or `verified <date>, <host version>` for one recorded run.
_HOST_HEADING = "### Hooks per host"
_HOST_ROW = re.compile(r"\| `([^`]+)` \|(.*)\|\s*")
_STATUS = re.compile(r"unverified|verified (\d{4}-\d{2}-\d{2}), \d+\.\d+\.\d+")


def _status_ok(cell: str) -> bool:
    match = _STATUS.fullmatch(cell)
    if match is None:
        return False
    if match[1] is None:
        return True
    try:
        date.fromisoformat(match[1])
    except ValueError:
        return False
    return True


def _host_rows(readme: str) -> dict[str, list[list[str]]] | None:
    """The per-host table's rows by the script each names, or None when the section or its rows are
    missing. The section runs to the next heading of its level or a higher one."""
    lines = readme.replace("\r\n", "\n").split("\n")
    if _HOST_HEADING not in lines:
        return None
    rows: dict[str, list[list[str]]] = {}
    for line in lines[lines.index(_HOST_HEADING) + 1 :]:
        if line.startswith(("# ", "## ", "### ")):
            break
        match = _HOST_ROW.fullmatch(line)
        if match:
            cells = [cell.strip() for cell in match[2].split("|")]
            rows.setdefault(match[1], []).append(cells)
    return rows or None


def _host_table_problems(readme: str, scripts: set[str]) -> list[str]:
    """What is wrong with the per-host table, each finding naming its script."""
    rows = _host_rows(readme)
    if rows is None:
        return [f"the Core README has no per-host table under {_HOST_HEADING!r}"]
    problems = [f"{script}: no row" for script in sorted(scripts - set(rows))]
    problems += [
        f"{script}: a row, and no hooks file registers it"
        for script in sorted(set(rows) - scripts)
    ]
    for script, found in sorted(rows.items()):
        if len(found) != 1:
            problems.append(f"{script}: {len(found)} rows")
        for cells in found:
            if len(cells) != 3:
                problems.append(f"{script}: {len(cells) + 1} cells, not four")
                continue
            problems += [
                f"{script}: the status {cell!r}"
                for cell in cells[:2]
                if not _status_ok(cell)
            ]
    return problems


def _replace_row(readme: str, script: str, row: str | None) -> str:
    """The README with the script's row replaced by `row`, or removed when `row` is None."""
    lines = readme.split("\n")
    (index,) = [n for n, line in enumerate(lines) if line.startswith(f"| `{script}` |")]
    lines[index : index + 1] = [] if row is None else [row]
    return "\n".join(lines)


def test_the_per_host_table_has_one_row_per_registered_script_and_a_status_per_host() -> (
    None
):
    """TC-12. The scripts come from the hooks files, so a hook added there is a missing row here
    until its row is written. Each fault is planted in the live README first, and found by name."""
    readme = _README.read_text(encoding="utf-8")
    scripts = {item.script for item in _registered()}
    assert _host_table_problems(readme, scripts) == []

    script = sorted(scripts)[0]
    (live_row,) = [
        line for line in readme.split("\n") if line.startswith(f"| `{script}` |")
    ]
    cells = live_row.split("|")
    ghost = live_row.replace(f"`{script}`", "`ghost_hook.py`", 1)
    assert _host_table_problems(_replace_row(readme, script, None), scripts) == [
        f"{script}: no row"
    ]
    assert _host_table_problems(
        _replace_row(readme, script, f"{live_row}\n{ghost}"), scripts
    ) == ["ghost_hook.py: a row, and no hooks file registers it"]
    assert _host_table_problems(
        _replace_row(readme, script, f"{live_row}\n{live_row}"), scripts
    ) == [f"{script}: 2 rows"]
    for status in ("works", "verified 2026-12-15", "verified 2026-13-40, 2.1.341"):
        planted = "|".join([*cells[:2], f" {status} ", *cells[3:]])
        assert _host_table_problems(_replace_row(readme, script, planted), scripts) == [
            f"{script}: the status {status!r}"
        ], status
    assert _host_table_problems(
        readme.replace(_HOST_HEADING, "### Other"), scripts
    ) == [f"the Core README has no per-host table under {_HOST_HEADING!r}"]


def test_the_drain_guard_gives_no_decision_on_a_codex_file_edit(tmp_path: Path) -> None:
    """TC-13, a known limit that the guard's docstring and its per-host row state. Codex reports a
    file edit as `apply_patch` (its hooks page, read and not run), and the guard does not inspect
    it: a patch that removes an entry gets no decision. The control: the same removal as an Edit is
    denied. When an `apply_patch` arm is built this turns red, and the docstring and the row change
    with it."""
    project = tmp_path / "project"
    (project / ".ai").mkdir(parents=True)
    buffer = project / ".ai" / "learnings.md"
    buffer.write_text(
        "# Learnings\n\n### [2026-03-01] One\nbody\n\n### [2026-03-01] Two\nbody\n",
        encoding="utf-8",
        newline="\n",
    )
    patch = (
        "*** Begin Patch\n*** Update File: .ai/learnings.md\n@@\n"
        "-### [2026-03-01] Two\n-body\n*** End Patch\n"
    )

    def run(
        tool: str, tool_input: dict[str, str]
    ) -> "subprocess.CompletedProcess[bytes]":
        payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(project)}
        return subprocess.run(
            [sys.executable, "-B", str(_HOOKS_DIR / _DRAIN)],
            input=json.dumps(payload).encode("utf-8"),
            capture_output=True,
            env={
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "CLAUDE_PROJECT_DIR": str(project),
            },
            timeout=60,
            check=False,
        )

    edit = run(
        "Edit",
        {
            "file_path": str(buffer),
            "old_string": "### [2026-03-01] Two\nbody\n",
            "new_string": "",
        },
    )
    assert edit.returncode == 0, edit.stderr[-300:]
    reply = cast(dict[str, Any], json.loads(edit.stdout.decode("utf-8")))
    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"
    patched = run("apply_patch", {"command": patch})
    assert (patched.returncode, patched.stdout) == (0, b""), patched.stderr[-300:]


# ------------------------------------------------------------ what the registration cannot protect


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_uv_that_is_not_on_the_path_is_not_made_safe_by_the_launcher(
    shell: str, results: _Results
) -> None:
    """Measured, so the README's statement stays true. The launcher runs inside Python, so it cannot
    help when `uv` itself does not start. Each shell then still comes to a guard's `exit 0`. Where the
    code is passed on, a POSIX shell reports its own 127, and PowerShell 0, because `uv` never set
    `$LASTEXITCODE`. Every shell names `uv` on stderr."""
    missing = 127 if shell in _POSIX_SHELLS else 0
    for hook, code in (("learnings guard", 0), ("drain nudge", missing)):
        done = results.get(shell, f"uv not on PATH, {hook}")
        assert (done.returncode, done.stdout) == (code, b""), (hook, done.stderr[-300:])
        assert b"uv" in done.stderr, hook


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_uv_that_exits_two_shows_at_a_session_s_start(
    shell: str, results: _Results
) -> None:
    """No hook runs then, and nothing else says so. At a session's start an exit 2 blocks nothing, and the
    terminal shows the person what stands on stderr (the hooks reference). So the nudge's command passes
    the runner's exit code on, switched on or off. This is the control of the cases below as well: the
    stand-in runs and does end with 2."""
    done = results.get(shell, "uv exits 2, drain nudge")
    assert (done.returncode, done.stdout) == (2, b""), done.stderr[-300:]
    assert _FAILING_UV_MESSAGE in done.stderr


@pytest.mark.parametrize("shell", _SHELLS)
@pytest.mark.parametrize("guard", ["learnings guard", "shell-prefix hook"])
def test_a_uv_that_exits_two_stops_no_edit_and_no_shell_call_through_a_guard(
    guard: str, shell: str, results: _Results
) -> None:
    """Before a tool call an exit 2 refuses the call (the hooks reference), and a `uv` that starts but
    cannot do its job exits 2 before the launcher can check anything, so it refused every edit and shell
    call of every project. A guard's command ends with `exit 0`: only the guard's own reply refuses."""
    done = results.get(shell, f"uv exits 2, {guard}")
    assert (done.returncode, done.stdout) == (0, b""), done.stderr[-300:]
    assert _FAILING_UV_MESSAGE in done.stderr


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_uv_that_exits_two_never_blocks_a_prompt_through_the_readme_reminder(
    shell: str, results: _Results
) -> None:
    """On the prompt event an exit 2 blocks the prompt (the hooks reference), and a `uv` that
    starts but cannot run exits 2 before the launcher can check anything. So the reminder's
    command ends with `exit 0`: switched on or off, a failing `uv` costs the prompt its line and
    nothing more. The stand-in is shown to run (its message is on stderr), and the control is the
    nudge's command launched with the same stand-in, which passes uv's 2 on."""
    control = results.get(shell, "uv exits 2, drain nudge")
    assert (control.returncode, control.stdout) == (2, b""), control.stderr[-300:]
    assert _FAILING_UV_MESSAGE in control.stderr
    for state in ("off", "on"):
        done = results.get(shell, f"uv exits 2, README reminder switched {state}")
        assert (done.returncode, done.stdout) == (0, b""), (state, done.stderr[-300:])
        assert _FAILING_UV_MESSAGE in done.stderr, state


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_uv_that_exits_two_costs_the_compaction_card_and_nothing_more(
    shell: str, results: _Results
) -> None:
    """TC-10 (NFR-03): the card's command ends with `exit 0`, so a `uv` that starts and exits 2
    ends the registered string with exit 0 and no output, switched on or off; the stand-in is shown
    to run (its message is on stderr). The control is the nudge's command launched with the same
    stand-in, which passes the 2 on, and the same string with a working `uv` prints the card (the
    test above)."""
    control = results.get(shell, "uv exits 2, drain nudge")
    assert (control.returncode, control.stdout) == (2, b""), control.stderr[-300:]
    for state in ("off", "on"):
        done = results.get(shell, f"uv exits 2, compaction card switched {state}")
        assert (done.returncode, done.stdout) == (0, b""), (state, done.stderr[-300:])
        assert _FAILING_UV_MESSAGE in done.stderr, state


# ---------------------------------------------------------------- what one start of a hook loads

_LS = {"tool_name": "Bash", "tool_input": {"command": "ls -la"}}
_EDIT = {
    "tool_name": "Edit",
    "tool_input": {"file_path": "/x/a.py", "old_string": "a", "new_string": "b"},
}
# For each hook: the most modules that one start may load beyond those of an empty Python, the launcher's
# included, and the calls it is counted with, about which the hook has nothing to say. Each number is the
# highest of the Pythons that CI runs, 3.11 and 3.15 on Linux and 3.11 on Windows, measured on 2027-01-01
# (3.11.18, 3.15.3 and 3.11.15) in a virtual environment and without one, where 3.15 counts one more.
# macOS was not measured. A count does not move with the load of the machine, as a time does. The edit was
# counted on Windows with 3.11.15 alone, where it loads the same modules as `ls -la`; neither of the two
# meets an import on its way, so the same number holds for both.
_LOADS: dict[str, tuple[int, list[dict[str, Any]]]] = {
    _DRAIN: (47, [_LS, _EDIT]),
    _PREFIX: (53, [_LS]),
    _NUDGE: (52, [{"source": "startup"}]),
    _REMIND: (42, [{"tool_name": "Write", "tool_input": {"file_path": "/x/n.md"}}]),
    _README_REMINDER: (56, [{"prompt": "Rename it."}]),
    _COMPACT_CARD: (42, [{"source": "compact"}]),
    _RECORDER: (53, [{"source": "startup"}]),
}
_SWITCH_FILES = (
    "shell-prefix-hook.json",
    "drain-nudge-hook.json",
    "memory-lesson-hook.json",
    "readme-reminder-hook.json",
    "compaction-card.json",
)
# Runs the text it is handed, as `python -c` would, and names every loaded module at the end.
_NAME_THE_MODULES = (
    "import atexit, sys; "
    "atexit.register(lambda: sys.stderr.write(' '.join(sys.modules))); "
    "exec(sys.argv.pop(1))"
)


def _quiet_project(folder: Path) -> Path:
    """A project with every switch on, in which no hook has anything to say: its one retrospective has a
    date in the future, which counts as today. It has the folder in which the guards keep their log."""
    (folder / ".ai" / "retrospectives").mkdir(parents=True)
    (folder / ".ai" / "tmp").mkdir()
    report = folder / ".ai" / "retrospectives" / "2999-01-01-retrospective.md"
    report.write_text("", encoding="utf-8")
    for name in _SWITCH_FILES:
        (folder / ".ai" / name).write_text('{"enabled": true}', encoding="utf-8")
    return folder


def _modules_of_a_start(
    command: str, script: Path, call: dict[str, Any], project: Path
) -> set[str]:
    """What one start of a registered command loads beyond an empty Python, in this Python and without the
    shell and `uv`. What `script` starts itself, as the session counter does, is not in it. The home
    folder is the project's too, because the nudge reads the person's own settings there."""
    launcher = _launcher_code(command)
    assert launcher is not None, command
    flags = HOOK_FORM.rpartition(" python ")[2].split()
    env = {
        **os.environ,
        "HOME": str(project),
        "USERPROFILE": str(project),
        "CLAUDE_PROJECT_DIR": str(project),
        "CLAUDE_CONFIG_DIR": str(project / "no-configuration"),
        "TMPDIR": str(project),
    }
    stdin = json.dumps({"session_id": "s-1", "cwd": str(project), **call}).encode()
    named: list[set[str]] = []
    for code in ("", launcher):
        done = subprocess.run(
            [sys.executable, *flags, _NAME_THE_MODULES, code, str(script)],
            input=stdin,
            capture_output=True,
            env=env,
            cwd=project,
            timeout=60,
            check=False,
        )
        assert (done.returncode, done.stdout) == (0, b""), (
            f"not a harmless call for {script.name}: {done.stdout[:300]!r}, {done.stderr[-300:]!r}"
        )
        named.append(set(done.stderr.decode("utf-8").split()))
    empty, whole = named
    return whole - empty


def _over_its_ceiling(script: str, loaded: set[str], ceiling: int) -> str:
    """What is wrong and what to do when a start loads more modules than its ceiling, else ""."""
    if len(loaded) <= ceiling:
        return ""
    return (
        f"one start of {script} loads {len(loaded)} modules, and its ceiling is {ceiling}. Each start of the "
        "hook pays for them. Import the new one inside the function that needs it. When every call needs "
        "it, or a newer Python loads more by itself, raise the number beside the script's name, and say "
        "why in the commit. Loaded: " + " ".join(sorted(loaded))
    )


@pytest.mark.parametrize("script", _LOADS)
def test_one_start_of_a_hook_loads_no_more_modules_than_its_ceiling(
    script: str, tmp_path: Path
) -> None:
    ceiling, calls = _LOADS[script]
    project = _quiet_project(tmp_path / "project")
    command = _distinct_commands()[script]
    for call in calls:
        loaded = _modules_of_a_start(command, _HOOKS_DIR / script, call, project)
        # Every script imports one of these. Without it the script did not run, and its count says nothing.
        assert loaded & {"json", "subprocess"}, loaded
        over = _over_its_ceiling(script, loaded, ceiling)
        assert not over, (over, call)


def test_a_hook_that_begins_to_load_more_is_named_with_what_to_do(
    tmp_path: Path,
) -> None:
    """The check is shown to fail: a guard with one more import at its top, which brings others along. And
    a hook that Core gains needs a ceiling here."""
    assert set(_LOADS) == {item.script for item in _registered()}
    ceiling, (call, *_) = _LOADS[_DRAIN]
    source = (_HOOKS_DIR / _DRAIN).read_text(encoding="utf-8")
    assert source.count("\nimport json\n") == 1
    heavier = tmp_path / _DRAIN
    heavier.write_text(
        source.replace("\nimport json\n", "\nimport json\nimport http.client\n"),
        encoding="utf-8",
        newline="\n",
    )
    project = _quiet_project(tmp_path / "project")
    loaded = _modules_of_a_start(_distinct_commands()[_DRAIN], heavier, call, project)
    over = _over_its_ceiling(_DRAIN, loaded, ceiling)
    assert over.startswith(f"one start of {_DRAIN} loads {len(loaded)} modules"), over
    assert "raise the number beside the script's name" in over and "http.client" in over
