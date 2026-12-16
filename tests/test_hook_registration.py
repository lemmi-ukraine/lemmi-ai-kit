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

- the script is missing: the command exits 0 and prints nothing, in every shell;
- the script exists: its own stdout, its own exit code (a deny reply with 0, and an exit 2 with a
  message on stderr) and the bytes it read from stdin reach the harness unchanged, in every shell;
- PowerShell also gets the form the hooks reference says the harness writes into a PowerShell
  command, `${env:CLAUDE_PLUGIN_ROOT}`, which PowerShell resolves from the exported environment:
  the script is found and run, and a missing one is silent;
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

A shell that is not on this machine is a visible skip with its reason, never a pass. What the
registration still cannot protect (a `uv` that is missing or cannot find an interpreter) is pinned
as measured behaviour at the end, so the README's account of it stays true. The README reminder and
the compaction card end in `exit 0` rather than the shared tail, so a `uv` that exits 2 cannot
block a prompt through the reminder, or put a message on every compaction through the card,
switched on or off; that is pinned at the end too, beside a gate that still passes the 2 on.

Every launch is a `uv` start plus a shell start, which costs a second on some machines, so all the
launches run once, concurrently, from one module fixture, and the tests read their results.
"""

import ast
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple, cast

import pytest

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
# The hooks `hooks.json` registers, which Codex may offer as well; the reminder is not one of them.
_SHARED = (_DRAIN, _PREFIX, _NUDGE, _REMIND)
# The hooks the Claude-only file registers, each ending in `exit 0`.
_CLAUDE_ONLY = (_README_REMINDER, _COMPACT_CARD)

# The memory-lesson hook is registered once for each file tool, because the host's `if` field
# narrows a handler to matching paths and names one tool. The filter is the form tried in a
# live session: the memory folder of any project under the default configuration folder.
_FILE_TOOLS = ("Write", "Edit", "MultiEdit")
_NOTE_FILTER = "{tool}(~/.claude/projects/*/memory/*)"

_SHELLS = ("bash", "sh", "powershell", "pwsh")
_POWERSHELLS = ("powershell", "pwsh")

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
# gives for a Python it cannot find or a configuration file it cannot read.
_FAILING_UV = "#!/bin/sh\necho 'error: planted uv failure' >&2\nexit 2\n"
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
    on_failure: bool  # whether the handler has an `onFailure` key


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
                            "onFailure" in hook,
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


def _mode(mode: str, text: str = "") -> bytes:
    return json.dumps({"mode": mode, "text": text}, ensure_ascii=False).encode("utf-8")


# What the nudge prints for a project of 30 entries, no changelog and no retrospectives folder: both
# arms are due, and neither line depends on the day, so the registered string can be asked for them
# on any day.
_NUDGE_LINES = (
    "intake at 30 entries, no drain recorded -> run /lemmi-ai-kit-core:learning-consolidator\n"
    "no retrospective recorded -> run /lemmi-ai-kit-core:session-retrospective"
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
    both = _fixture_root(base, "both", _DRAIN, _PREFIX)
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
        jobs["script exits 2"] = _Job(drain, both, _mode("exit2"), {})
        jobs["script prints a deny reply"] = _Job(drain, both, _mode("deny"), {})
        jobs["script echoes stdin"] = _Job(drain, both, _mode("echo", text), {})
        jobs["real learnings guard"] = _Job(drain, real, drain_call, project_env)
        jobs["uv not on PATH"] = _Job(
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
        jobs["documented rewrite, script missing"] = _Job(
            prefix, empty, _mode("echo"), {}, True
        )
        jobs["documented rewrite, script present"] = _Job(
            prefix, both, _mode("echo", text), {}, True
        )
    if nudge is not None:
        jobs["script missing, drain nudge"] = _Job(nudge, empty, _mode("echo"), {})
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
    # cache it cannot use or a configuration file it cannot read: a folder first on PATH holds a
    # script of that name, which the POSIX shells find before the real one.
    failing_uv = base / "uv-exits-2"
    failing_uv.mkdir()
    (failing_uv / "uv").write_text(_FAILING_UV, encoding="utf-8", newline="\n")
    (failing_uv / "uv").chmod(0o755)
    failing_path = {"PATH": f"{failing_uv}{os.pathsep}{os.environ.get('PATH', '')}"}
    if drain is not None:
        jobs["uv exits 2, learnings guard"] = _Job(
            drain, both, _mode("echo"), failing_path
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


def _execute(shell: str, job: _Job) -> "subprocess.CompletedProcess[bytes]":
    """Run a registered string the way the harness does: the root substituted into the string and
    exported, the payload on stdin, one shell reading the whole string."""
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
    return subprocess.run(
        [*argv, command],
        input=job.stdin,
        capture_output=True,
        env=env,
        cwd=job.cwd,
        timeout=120,
        check=False,
    )


class _Results:
    """Every launch for every shell on this machine, done once and concurrently."""

    def __init__(self, base: Path) -> None:
        self.done: dict[tuple[str, str], subprocess.CompletedProcess[bytes]] = {}
        self.jobs: dict[str, _Job] = {}
        if shutil.which("uv") is None:
            return
        jobs = self.jobs = _jobs(base)
        shells = [name for name in _SHELLS if _shell_argv(name)[0] is not None]
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {
                (shell, name): pool.submit(_execute, shell, job)
                for shell in shells
                for name, job in jobs.items()
                if not job.documented_rewrite or shell in _POWERSHELLS
            }
        self.done = {key: future.result() for key, future in futures.items()}

    def get(self, shell: str, name: str) -> "subprocess.CompletedProcess[bytes]":
        _need(shell)
        found = self.done.get((shell, name))
        assert found is not None, (
            f"no launch was made for {name!r}: is its hook registered in a hooks file?"
        )
        return found


@pytest.fixture(scope="module")
def results(tmp_path_factory: pytest.TempPathFactory) -> _Results:
    return _Results(tmp_path_factory.mktemp("reg"))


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


_SHARED_TAIL = "; exit $LASTEXITCODE"
_EXIT_ZERO_TAIL = "; exit 0"


def test_every_entry_uses_one_fail_open_launcher_and_the_exit_code_tail() -> None:
    """The launcher is the same text in every entry, so a fix to it cannot reach only some hooks.

    The tails differ on purpose. The entries of `hooks.json` end with `exit $LASTEXITCODE`, which
    passes a script's own exit code on, and with it the 2 of a `uv` that starts but cannot run
    (in sh the variable is empty, so `exit` reports the last command's status). The README
    reminder ends with `exit 0`: its script exits 0 on every path, and on the prompt event an
    exit 2 blocks the prompt, so a `uv` in that state would refuse every prompt of every project,
    switched on or off. The compaction card ends with `exit 0` too: its script exits 0 on every
    path, and a `uv` that fails must cost the card alone. Their tail is the shared one with that one
    word changed, so the rest of the launcher is still the shared text."""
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
        ]
    ), "every registered entry must be a command hook"
    shapes = {
        item.command.replace(item.script, "<script>")
        for item in _registered()
        if item.script in _SHARED
    }
    assert len(shapes) == 1, f"the entries do not share a launcher: {sorted(shapes)}"
    (shape,) = shapes
    assert shape.endswith(_SHARED_TAIL), (
        "the tail that carries a script's own exit code through PowerShell is missing"
    )
    for script in _CLAUDE_ONLY:
        own = _entry(script).command.replace(script, "<script>")
        assert own == shape.removesuffix(_SHARED_TAIL) + _EXIT_ZERO_TAIL, (
            f"{script} must be the shared launcher ending in `exit 0`: {own!r}"
        )
    assert "os.path.isfile" in shape and "runpy.run_path" in shape, (
        "no check-then-run launcher"
    )
    assert "||" not in shape, "`||` is not valid in Windows PowerShell 5.1"
    assert "python -B -P -c" in shape, (
        "-P keeps the working directory off the import path: the behaviour is pinned by "
        "test_a_project_file_named_like_a_standard_module_is_not_run_by_the_hook"
    )
    # Both flags before `python` are load-bearing. `--no-project` keeps uv from reading or building
    # the consumer project's own environment, which is not the hook's to touch. `--python ">=3.11"`
    # is the floor that makes `-P` exist: an older interpreter rejects the flag and every call
    # would then run a launcher that failed to start.
    assert shape.startswith('uv run --no-project --python ">=3.11" python -B -P -c '), (
        "the launcher must run outside the consumer's project, on Python 3.11 or newer"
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
    for item in _registered():
        assert item.timeout is not None and 0 < item.timeout <= _TIMEOUT_CEILING, item


def test_no_hook_sets_on_failure_so_a_failing_hook_never_blocks() -> None:
    """`onFailure: "block"` turns a failing hook into a blocked call, or for the README reminder a
    blocked prompt; Core sets no `onFailure` on any handler. The prompt event takes no matcher, so
    the reminder's group has none."""
    assert [item.script for item in _registered() if item.on_failure] == []
    assert _entry(_README_REMINDER).matcher == ""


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
    done = results.get(shell, name)
    assert (done.returncode, done.stdout) == (0, b""), done.stderr[-300:]


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_script_that_exits_two_keeps_its_exit_code_and_its_message(
    shell: str, results: _Results
) -> None:
    """Not a thing these hooks do (they decide by their reply), but the registration must not
    be the reason a script's own verdict is lost: PowerShell's -Command alone reports 1 here."""
    done = results.get(shell, "script exits 2")
    assert done.returncode == 2, (done.returncode, done.stderr[-300:])
    assert b"blocked by fixture" in done.stderr
    assert done.stdout == b""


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
    silent, and a present one really runs, so the path was resolved and not merely absent."""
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

_NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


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


# ------------------------------------------------------------ what the registration cannot protect


@pytest.mark.parametrize("shell", _SHELLS)
def test_a_uv_that_is_not_on_the_path_is_not_made_safe_by_the_launcher(
    shell: str, results: _Results
) -> None:
    """Measured, so the README's statement stays true. The launcher runs inside Python, so it cannot
    help when `uv` itself does not start: a POSIX shell reports 127 (not a blocking code), and
    PowerShell reports 0 because the tail passes on `$LASTEXITCODE`, which `uv` never set."""
    done = results.get(shell, "uv not on PATH")
    assert done.stdout == b""
    if shell in ("bash", "sh"):
        assert done.returncode == 127
    else:
        assert done.returncode == 0


@pytest.mark.parametrize("shell", ["bash", "sh"])
def test_a_uv_that_exits_two_never_blocks_a_prompt_through_the_readme_reminder(
    shell: str, results: _Results
) -> None:
    """On the prompt event an exit 2 blocks the prompt (the hooks reference), and a `uv` that
    starts but cannot run exits 2 before the launcher can check anything. So the reminder's
    command ends with `exit 0`: switched on or off, a failing `uv` costs the prompt its line and
    nothing more. The stand-in is shown to run (its message is on stderr), and the control is a
    gate in `hooks.json` launched with the same stand-in, which still passes uv's 2 on, as before.
    The stand-in is a POSIX shell script, so the POSIX shells run it."""
    control = results.get(shell, "uv exits 2, learnings guard")
    assert (control.returncode, control.stdout) == (2, b""), control.stderr[-300:]
    assert _FAILING_UV_MESSAGE in control.stderr
    for state in ("off", "on"):
        done = results.get(shell, f"uv exits 2, README reminder switched {state}")
        assert (done.returncode, done.stdout) == (0, b""), (state, done.stderr[-300:])
        assert _FAILING_UV_MESSAGE in done.stderr, state


@pytest.mark.parametrize("shell", ["bash", "sh"])
def test_a_uv_that_exits_two_costs_the_compaction_card_and_nothing_more(
    shell: str, results: _Results
) -> None:
    """TC-10 (NFR-03): the card's command ends with `exit 0`, so a `uv` that starts and exits 2
    ends the registered string with exit 0 and no output, switched on or off; the stand-in is shown
    to run (its message is on stderr). The control is a gate in `hooks.json` launched with the same
    stand-in, which passes the 2 on, and the same string with a working `uv` prints the card (the
    test above)."""
    control = results.get(shell, "uv exits 2, learnings guard")
    assert (control.returncode, control.stdout) == (2, b""), control.stderr[-300:]
    for state in ("off", "on"):
        done = results.get(shell, f"uv exits 2, compaction card switched {state}")
        assert (done.returncode, done.stdout) == (0, b""), (state, done.stderr[-300:])
        assert _FAILING_UV_MESSAGE in done.stderr, state
