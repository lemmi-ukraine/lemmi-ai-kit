"""PostToolUse reminder: after a session saves a memory note, say once that a lesson in it belongs
in the shared intake as well.

It is OFF until a project turns it on. When it is on it adds one line to the session's context
after a successful Write, Edit or MultiEdit whose file is a memory note:

  Lesson in this note (gotcha, method, ruling), even amid status? Also record it now via task-learnings Step 5, generalised: no people, session ids or project names. Status and preferences may stay.

Why. The host keeps its auto memory on one machine: no teammate, no other machine and no worker
reads it. `task-learnings` says that a project lesson goes to the intake and never to memory
alone, but only a session that loads that skill reads the rule, and a session can save a memory
note without ever loading it. This hook says it at the one moment every such note has, the write.
The hook only says: it never blocks, never writes a file and reads no note.

WHAT A MEMORY NOTE IS. A file directly inside the `memory` folder of one per-project folder of the
host's configuration directory, `<config>/projects/<one folder>/memory/<file>`, and not the index
`MEMORY.md`. `<config>` is `CLAUDE_CONFIG_DIR` when that is set, else `.claude` in the user's home
folder. The test is a comparison of strings: separators become forward slashes and a drive letter
becomes lower case on both sides, and nothing else is changed (`..` is never resolved, and no
other letter's case is folded). The index, a file in a subfolder, a `memory` folder anywhere else
and a sub-agent's memory folder are no note.

THE SWITCH. `.ai/memory-lesson-hook.json` in the project folder: `CLAUDE_PROJECT_DIR`, or the `cwd`
of the payload when the variable is absent. It is read only after a note is recognised, and at
every such write, so nothing is cached and a change needs no restart. It is a JSON object with one
optional key:

  enabled   true switches the hook on. Absent or false: the hook prints nothing at all. Any value
            that is not a boolean makes the file unusable, as below. (default false)

A file the hook cannot use (not UTF-8 JSON, not an object, a key other than `enabled`, a value
that is not a boolean) never blocks and never passes in silence: no line is added, and one
`systemMessage` names the kind of problem. The warning is fixed text. Nothing from the file is in
it, because a file that is wrong may hold anything.

THE LINE is a constant, so nothing in it can come from a note, and every note gets the same bytes.
It names a step of `task-learnings` and no file, so it stays true when the intake's storage
changes. A test reads the step number out of it and fails when that step of the skill no longer
holds the entry format.

WHAT IT DELIBERATELY DOES NOT DO. It does not read the note, so it cannot tell a lesson from
status: the line asks, and the session decides. It does not see a note written by a shell command
or by a process outside the host, because the host runs this hook for its file tools only. It
does not follow the host's `autoMemoryDirectory` setting: a memory folder kept elsewhere is any
other path here. It does not match a sub-agent's memory folder.

WHAT THE REGISTRATION ADDS. `hooks.json` registers this script once for each file tool, each time
behind the host's `if` filter for the path `~/.claude/projects/*/memory/*`. So the host starts the
launcher only for a write into a memory folder under the default configuration folder, and an
ordinary write pays no launcher start, whether or not the switch is on. This script's own test,
above, still decides. A configuration folder moved with `CLAUDE_CONFIG_DIR` is outside that
filter: no launcher starts there, although this script would recognise the note.

ESTABLISHED, in live sessions on one Windows machine: the line arrives next to the tool result for
a note's Write and for a note's Edit, and with the filter only a note path starts the launcher.
NOT ESTABLISHED: whether the host shows a PostToolUse `systemMessage`, which carries the warning
above, to the user; the filter on MultiEdit in a live session; any other system.

Contract: reads the PostToolUse payload on stdin and prints either one JSON object (the line, or
the warning about the switch file) or nothing. It exits 0 in every case, and a payload it cannot
use or a bug in it is silence: a hook that crashes must not get in the way of a write.
"""

import json
import os
import sys
from collections.abc import Mapping
from typing import Any, cast

CONFIG_PARTS = (".ai", "memory-lesson-hook.json")
CONFIG_KEYS = ("enabled",)

# The file tools the registration matches. The script checks again, so a registration that grew a
# tool cannot make it speak for one whose payload it does not know.
TOOLS = ("Write", "Edit", "MultiEdit")

MEMORY_FOLDER = "memory"
INDEX_NAME = "MEMORY.md"

# At most 200 ASCII characters on one line, with no path and no file name in it: a test holds the
# line to that and resolves the step it names. The wording is a reviewer's question.
LINE = (
    "Lesson in this note (gotcha, method, ruling), even amid status? Also record it now via "
    "task-learnings Step 5, generalised: no people, session ids or project names. Status and "
    "preferences may stay."
)


# ------------------------------------------------------------------------------------- the path


def _normal(path: str) -> str:
    """Separators as forward slashes and a drive letter in lower case: nothing else is changed."""
    text = path.replace("\\", "/")
    if len(text) >= 2 and text[1] == ":" and text[0].isascii() and text[0].isalpha():
        text = text[0].lower() + text[1:]
    return text


def is_memory_note(file_path: str, config_dir: str) -> bool:
    """Whether `file_path` is `<config_dir>/projects/<one folder>/memory/<file>` and not the index.

    A function of the two strings: nothing is looked up on disk, so a Windows path is judged the
    same on every system."""
    base = _normal(config_dir).rstrip("/")
    prefix = base + "/projects/"
    path = _normal(file_path)
    if not base or not path.startswith(prefix):
        return False
    parts = path[len(prefix) :].split("/")
    if len(parts) != 3:
        return False
    project, folder, name = parts
    return (
        project not in ("", ".", "..")
        and folder == MEMORY_FOLDER
        and name not in ("", ".", "..", INDEX_NAME)
    )


def config_dir(environ: Mapping[str, str]) -> str:
    """The host's configuration directory: the variable when it is set, else `.claude` in the home
    folder, both read at run time."""
    return environ.get("CLAUDE_CONFIG_DIR") or os.path.join(
        os.path.expanduser("~"), ".claude"
    )


# ----------------------------------------------------------------------------------- the switch


def load_switch(project_dir: str) -> tuple[bool, list[str]]:
    """Whether the project's switch file turns the hook on, and what is wrong with the file.

    (False, []) when there is no file, (False, problems) when it cannot be used. Read on every
    call. Each problem is fixed text that names a kind: nothing read from the file is in it.
    """
    path = os.path.join(project_dir, *CONFIG_PARTS)
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except (FileNotFoundError, NotADirectoryError):
        return False, []
    except OSError:
        return False, ["it cannot be read"]
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return False, ["it is not UTF-8 text"]
    except RecursionError:
        return False, ["it is nested too deeply"]
    except ValueError:
        return False, ["it is not valid JSON"]
    if not isinstance(data, dict):
        return False, ["the top level must be a JSON object"]
    fields = cast(dict[str, Any], data)  # the keys of a JSON object are always strings
    problems: list[str] = []
    if any(key not in CONFIG_KEYS for key in fields):
        problems.append("it holds a key other than enabled")
    enabled = fields.get("enabled", False)
    if not isinstance(enabled, bool):
        problems.append("enabled must be true or false")
    if problems:
        return False, problems
    return enabled is True, []


# ----------------------------------------------------------------------------------- the reply


def _warning(problems: list[str]) -> str:
    return (
        f"memory-lesson hook: {'/'.join(CONFIG_PARTS)} is not usable ({'; '.join(problems)}); "
        "no line was added for this memory note. Fix the file, or delete it to switch the hook off."
    )


def decide(raw: bytes, environ: Mapping[str, str]) -> str:
    """The text to print on stdout for one payload: the line, a warning, or nothing at all."""
    try:
        payload: Any = json.loads(raw.decode("utf-8-sig"))
    except Exception:  # fail open: a payload that is not UTF-8 JSON is silence
        return ""
    if not isinstance(payload, dict):
        return ""
    fields = cast(dict[str, Any], payload)
    if fields.get("tool_name") not in TOOLS:
        return ""
    tool_input = fields.get("tool_input")
    if not isinstance(tool_input, dict):
        return ""
    file_path = cast(dict[str, Any], tool_input).get("file_path")
    if not isinstance(file_path, str) or not file_path or "\x00" in file_path:
        return ""
    if not is_memory_note(file_path, config_dir(environ)):
        return ""
    project = environ.get("CLAUDE_PROJECT_DIR") or fields.get("cwd")
    if not isinstance(project, str) or not project or "\x00" in project:
        return ""
    enabled, problems = load_switch(project)
    if problems:
        return json.dumps({"systemMessage": _warning(problems)})
    if not enabled:
        return ""
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": LINE,
            }
        }
    )


def main() -> None:
    try:
        out = decide(sys.stdin.buffer.read(), os.environ)
        if out:
            sys.stdout.write(out)  # ASCII only: json.dumps escapes everything else
            sys.stdout.flush()
    except Exception:  # fail open: a bug here must never get in the way of a write
        return


if __name__ == "__main__":
    main()
