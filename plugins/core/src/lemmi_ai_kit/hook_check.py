"""Start each registered hook of this copy of Core once and say which ones answer on this computer.

For each hook script `report` plants a project in a throwaway folder, switches the hook on there and
hands the registered command one call that the hook has to answer, the way Claude Code does: through
its shell, with the plugin's folder filled in, the call on standard input and the registered time
limit. A hook is `confirmed` only when the answer that belongs to the planted call came back. Everything
else is `unproven`, with the reason, so that a hook which says nothing, or says something else, never
reads as one that works.

What that proves is the script, its launcher and the runner (`uv` and a Python) on this computer. It
does not prove that the client calls the hook: it can have hooks switched off, or hold an older copy of
the plugin in an open session. Nor can it report a missing `uv` when it is started through `uv` itself.

Nothing outside the throwaway folder is written. The hooks get a configuration folder and a temporary
folder of their own there. The home folder stays the person's, because `uv` keeps its Pythons below it.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, cast

from lemmi_ai_kit import __version__, checks
from lemmi_ai_kit.programs import find_program
from lemmi_ai_kit.usage_ledger import (
    _run_git,  # pyright: ignore[reportPrivateUsage]
    read_ledger,
)

PLACEHOLDER = "${CLAUDE_PLUGIN_ROOT}"
OLDEST_UV = (0, 5, 26)  # the first whose `uv tool run python` starts a Python
# The session counter may take ten minutes over many sessions; the planted one takes seconds.
LONGEST_WAIT = 60.0
KILL_WAIT = 10.0
CONFIRMED, UNPROVEN = "confirmed", "unproven"

_SCRIPT = re.compile(re.escape(PLACEHOLDER) + r"/hooks/([\w.-]+\.py)")
_OF_A_LAUNCHER = re.compile(r"because (its script (?:is missing|failed \(\w+\)))\.")
_NOW, _ENDED = (f"00000000-0000-4000-8000-00000000000{n}" for n in (1, 2))
_ENTRIES = (
    37  # planted lessons: a number that the reply can only have from the planted store
)
_NOTE = "planted-hook-check-note"


class Hook(NamedTuple):
    script: str
    command: str
    limit: float


class Place(NamedTuple):
    """The folders of one planted call."""

    project: Path
    config: Path
    tmp: Path

    def write(self, path: str, text: str) -> None:
        file = self.project / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="\n")

    def git(self, *args: str) -> None:
        code = _run_git(self.project, *args).returncode
        if code != 0:
            raise OSError(f"git {args[0]} ended with exit {code}")


class Answer(NamedTuple):
    """What one start gave back; `code` is None when it was stopped at its time limit."""

    code: int | None
    out: str
    err: str

    def fields(self) -> dict[str, Any]:
        """The reply, or its `hookSpecificOutput`; empty when it is none."""
        with contextlib.suppress(ValueError):
            reply: object = json.loads(self.out)
            if isinstance(reply, dict):
                inner = cast("dict[str, Any]", reply)
                own = inner.get("hookSpecificOutput")
                return cast("dict[str, Any]", own) if isinstance(own, dict) else inner
        return {}

    def context(self) -> str:
        text = self.fields().get("additionalContext")
        return text.strip() if isinstance(text, str) else ""


class Call(NamedTuple):
    """One planted call: what it makes and hands the hook, whether the answer belongs to it, and
    what the line of a confirmed hook says."""

    plant: Callable[[Place], dict[str, object]]
    answered: Callable[[Answer, Place], bool]
    said: str
    nothing: str = "printed nothing"


def _shell_call(command: str) -> dict[str, object]:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }


def _lessons(place: Place, count: int) -> None:
    entries = "".join(f"### [2026-01-01] Planted {n}\nbody\n\n" for n in range(count))
    place.write(".ai/learnings.md", f"# Learnings\n\n{entries}")


def _drain(place: Place) -> dict[str, object]:
    _lessons(place, 1)
    return _shell_call("rm .ai/learnings.md")


def _prefix(place: Place) -> dict[str, object]:
    place.write(".ai/shell-prefix-hook.json", '{"enabled": true}')
    return _shell_call("cd /planted")


def _nudge(place: Place) -> dict[str, object]:
    _lessons(place, _ENTRIES)
    # The team's lines, locked: a person's own `off` would silence a hook that works.
    place.write(
        ".ai/team-kit.toml",
        '[settings]\nremind-lessons = 25\nlocked = ["remind-lessons"]\n',
    )
    return {"hook_event_name": "SessionStart", "source": "startup"}


def _memory(place: Place) -> dict[str, object]:
    place.write(".ai/memory-lesson-hook.json", '{"enabled": true}')
    note = place.config / "projects" / "planted" / "memory" / "note.md"
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": str(note), "content": "body"},
    }


def _readme(place: Place) -> dict[str, object]:
    place.write(".ai/readme-reminder-hook.json", '{"enabled": true}')
    place.write("docs/README.md", "# Docs\n")
    place.git("init", "-q")
    place.git("add", "--", "docs/README.md")
    return {"hook_event_name": "UserPromptSubmit", "prompt": "Rename the option."}


def _card(place: Place) -> dict[str, object]:
    place.write(".ai/compaction-card.json", '{"enabled": true}')
    place.write(
        f".ai/handoffs/2026-01-02-{_NOTE}.md",
        f"Task: {_NOTE}\nSessions: {_NOW}\nWritten: 2026-01-02 09:00 by {_NOW}\n\n"
        "## Status\n**Status:** in-progress\n\n## Continue\nNext step: read the card.\n",
    )
    return {"hook_event_name": "SessionStart", "source": "compact"}


def _counter(place: Place) -> dict[str, object]:
    place.write(".ai/handoffs/README.md", "")
    place.git("init", "-q")
    store = place.config / "projects" / "planted"
    store.mkdir(parents=True)
    then = time.time() - 3600
    row = {
        "sessionId": _ENDED,
        "timestamp": datetime.fromtimestamp(then, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cwd": str(place.project),
    }
    call: dict[str, object] = {
        "type": "tool_use",
        "id": "toolu_1",
        "name": "Read",
        "input": {},
    }
    said: dict[str, object] = {"id": "msg_1", "role": "assistant", "content": [call]}
    rows: list[dict[str, object]] = [
        {**row, "type": "user", "message": {"role": "user", "content": "Planted."}},
        {**row, "type": "assistant", "message": said},
    ]
    ended = store / f"{_ENDED}.jsonl"
    lines = (json.dumps({**each, "uuid": str(n)}) for n, each in enumerate(rows))
    ended.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.utime(ended, (then, then))
    return {
        "hook_event_name": "SessionStart",
        "source": "startup",
        "transcript_path": str(store / f"{_NOW}.jsonl"),
    }


def _is_refused(answer: Answer, _: Place) -> bool:
    return answer.fields().get("permissionDecision") == "deny"


def _is_counted(_: Answer, place: Place) -> bool:
    return any(
        record.get("session") == _ENDED and record.get("measured") is True
        for record in read_ledger(place.project).records
    )


def _names_the_store(answer: Answer, _: Place) -> bool:
    return f"{_ENTRIES} entries" in answer.context()


def _gives_a_line(answer: Answer, _: Place) -> bool:
    return answer.context() != ""


def _shows_the_note(answer: Answer, _: Place) -> bool:
    return _NOTE in answer.out


CALLS: dict[str, Call] = {
    "gate_learnings_drain.py": Call(
        _drain, _is_refused, "refused a planted removal of the lessons file"
    ),
    "gate_shell_prefix.py": Call(_prefix, _is_refused, "refused a planted `cd`"),
    "nudge_learnings_drain.py": Call(
        _nudge,
        _names_the_store,
        f"named a planted store of {_ENTRIES} lessons at a session start",
    ),
    "remind_memory_lessons.py": Call(
        _memory,
        _gives_a_line,
        "gave its line after the write of a planted memory note",
    ),
    "remind_readme_reads.py": Call(
        _readme,
        _gives_a_line,
        "gave its line with a prompt, beside a planted folder README",
    ),
    "reorient_after_compact.py": Call(
        _card,
        _shows_the_note,
        "printed the card of a planted hand-off note",
    ),
    "record_session_usage.py": Call(
        _counter,
        _is_counted,
        "counted a planted session in the usage ledger",
        nothing="counted nothing",
    ),
}


# --------------------------------------------------------------------- what is registered, and with what


def registered(core: Path) -> list[Hook]:
    """Each registered script once, in the order of the two files. A file that cannot be read, or
    holds another shape, raises an OSError that names it."""
    files = ["hooks/hooks.json"]
    manifest = _table(core / ".claude-plugin" / "plugin.json")
    named = manifest.get("hooks")
    if isinstance(named, str):
        files.append(named)
    found: dict[str, Hook] = {}
    for file in files:
        path = core / file
        try:
            for groups in _table(path)["hooks"].values():
                for hook in (each for group in groups for each in group["hooks"]):
                    script = _SCRIPT.search(hook["command"])
                    if script is not None:
                        name = script.group(1)
                        limit = float(hook["timeout"])
                        found.setdefault(name, Hook(name, hook["command"], limit))
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise OSError(f"{path}: not a file of hooks ({error!r})") from error
    return list(found.values())


def _table(path: Path) -> dict[str, Any]:
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise OSError(f"{path}: {error}") from error
    if not isinstance(data, dict):
        raise OSError(f"{path}: not a JSON object")
    return cast("dict[str, Any]", data)


def shell() -> list[str]:
    """The shell that Claude Code hands a hook's command to, by its hooks page: `sh`, on Windows Git
    Bash, and PowerShell where there is none. A `bash` on the PATH there can be the one of WSL."""
    if os.name != "nt":
        return [find_program("sh"), "-c"]
    named = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if named and Path(named).is_file():
        return [named, "-c"]
    with contextlib.suppress(FileNotFoundError):
        for folder in Path(find_program("git")).resolve().parents:
            if (folder / "bin" / "bash.exe").is_file():
                return [str(folder / "bin" / "bash.exe"), "-c"]
    return [find_program("powershell"), "-NoProfile", "-NonInteractive", "-Command"]


# ------------------------------------------------------------------------------------------ one start


def _run(
    command: str, env: dict[str, str], folder: Path, stdin: str, limit: float
) -> Answer:
    process = subprocess.Popen(
        [*shell(), command],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=folder,
        start_new_session=os.name != "nt",
    )
    code: int | None = None
    out, err = b"", b""
    try:
        out, err = process.communicate(stdin.encode("utf-8"), timeout=limit)
        code = process.returncode
    except subprocess.TimeoutExpired:
        _end_tree(process)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.communicate(timeout=KILL_WAIT)
    except BaseException:
        _end_tree(process)
        raise
    return Answer(code, *(each.decode("utf-8", "replace") for each in (out, err)))


def _end_tree(process: subprocess.Popen[bytes]) -> None:
    """End the shell and all it started: `uv` and the Python below it would go on, and hold the
    throwaway folder."""
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        if os.name == "nt":
            taskkill = Path(os.environ["SYSTEMROOT"], "System32", "taskkill.exe")
            subprocess.run(
                [str(taskkill), "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                timeout=KILL_WAIT,
                check=False,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        process.kill()


def _try(hook: Hook, core: Path, base: Path) -> tuple[str, str]:
    """The verdict on one hook, and what its line says."""
    call = CALLS.get(hook.script)
    if call is None:
        return UNPROVEN, "this command holds no planted call for it"
    # Resolved: a temporary folder can stand behind a link, as on macOS, or have a short name.
    folder = (base / Path(hook.script).stem).resolve()
    place = Place(folder / "project", folder / "config", folder / "tmp")
    for each in place:
        each.mkdir(parents=True)
    try:
        event = call.plant(place)
    except OSError as error:
        return UNPROVEN, f"its planted project could not be made: {error}"
    # The slashes of a path as Git Bash takes them; PowerShell takes them too.
    root = core.as_posix()
    env = {
        **_environment(),
        "CLAUDE_PLUGIN_ROOT": root,
        "CLAUDE_PROJECT_DIR": str(place.project),
        "CLAUDE_CONFIG_DIR": str(place.config),
        "TMPDIR": str(place.tmp),
    }
    said = json.dumps({"session_id": _NOW, "cwd": str(place.project), **event})
    command = hook.command.replace(PLACEHOLDER, root)
    limit = min(hook.limit, LONGEST_WAIT)
    answer = _run(command, env, place.project, said, limit)
    if answer.code == 0 and call.answered(answer, place):
        return CONFIRMED, call.said
    return UNPROVEN, _why(answer, limit, call)


def _environment() -> dict[str, str]:
    """This process's variables without those that would lead git to another repository."""
    return {k: v for k, v in checks.git_environment().items() if k in os.environ}


def _why(answer: Answer, limit: float, call: Call) -> str:
    if answer.code is None:
        return (
            f"no answer within {limit:g} seconds, where the client stops it too; when uv was still "
            "fetching a Python, run this again"
        )
    message = answer.fields().get("systemMessage")
    of_a_launcher = _OF_A_LAUNCHER.search(message) if isinstance(message, str) else None
    if of_a_launcher is not None:
        return of_a_launcher.group(1)
    # Some registered commands end in `exit 0` whatever happened: then only stderr knows of a crash.
    last = (answer.err.strip().splitlines() or [""])[-1].strip()[:200]
    if not answer.out.strip():
        cause = f", and on stderr: {last}" if last else ""
        return f"no answer: it ended with exit {answer.code} and {call.nothing}{cause}"
    first = " ".join(answer.out.split())[:120]
    return f"another answer than the planted call asks for, with exit {answer.code}: {first}"


def _runner(base: Path) -> tuple[str, str | None]:
    """What the report says of `uv` as that shell finds it, and, when no hook can run with it, why."""
    oldest = ".".join(map(str, OLDEST_UV))
    needed = f"the hooks need uv {oldest} or newer"
    answer = _run("uv --version", _environment(), base, "", KILL_WAIT)
    version = re.search(r"\buv (\d+)\.(\d+)\.(\d+)", answer.out)
    if version is None:
        return f"no uv found ({needed})", f"that shell finds no uv, and {needed}"
    named = version.group(0)
    if tuple(map(int, version.groups())) < OLDEST_UV:
        return f"{named} ({needed})", f"the runner is too old: {named}, and {needed}"
    return f"{named} ({needed})", None


# ------------------------------------------------------------------------------------------ the report


def report(core: Path) -> tuple[list[str], int]:
    """The lines to print, and the exit code: 0 when every hook is confirmed, else 1."""
    hooks = registered(core)
    lines = [f"hook-check: the hooks of {core}, version {__version__}"]
    verdicts: dict[str, tuple[str, str]] = {}
    with tempfile.TemporaryDirectory(
        prefix="lemmi-ai-kit-hook-check-", ignore_cleanup_errors=True
    ) as folder:
        base = Path(folder)
        runner, too_old = _runner(base)
        lines.append(f"runner: {runner}, started through {shell()[0]}")
        for hook in hooks:
            verdict, said = _try(hook, core, base)
            if verdict == UNPROVEN and too_old is not None:
                said = too_old
            verdicts[hook.script] = (verdict, said)
    for script in CALLS:
        verdicts.setdefault(script, (UNPROVEN, "it is not registered in this copy"))
    lines += [
        f"{verdict} {script}: {said}" for script, (verdict, said) in verdicts.items()
    ]
    confirmed = sum(verdict == CONFIRMED for verdict, _ in verdicts.values())
    lines.append(
        f"{confirmed} of {len(verdicts)} confirmed. That proves the scripts and their runner on this "
        "computer, each switched on in a throwaway project, and not that your agent client calls them. "
        "How to see that in a session: README.md of the folder above, `After an update of the host`."
    )
    return lines, 0 if confirmed == len(verdicts) else 1
