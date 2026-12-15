"""UserPromptSubmit reminder: at each prompt, say when to read a folder's README, in a project that
keeps READMEs below its root.

It is OFF until a project turns it on. When it is on, and git tracks a README.md below the project
root, at any depth and outside any `.ai/` folder, it adds one line to the session's context with
each prompt:

  Before you edit files under a folder that has its own README.md, read that README first: it may hold that folder's gotchas.

Why. A folder's README may hold that folder's gotchas, next to the code they are about (a rule for
one folder that only Claude Code sessions need may live in a `.claude/rules/` file instead, which
Claude Code loads by place), and a README is loaded only when a session reads it: nothing loads it
by place. A session that edits under the folder without reading it can repeat what the README
already says. This hook names the moment at every prompt. It only says: it never writes a file and
reads no README, and its registered command exits 0 whatever `uv` does (REGISTRATION below).

THE SWITCH. `.ai/readme-reminder-hook.json` in the project folder: `CLAUDE_PROJECT_DIR`, or the
`cwd` of the payload when the variable is absent. It is read at every prompt, so nothing is cached
and a change needs no restart. It is a JSON object with one optional key:

  enabled   true switches the hook on. Absent or false: the hook prints nothing at all. Any value
            that is not a boolean makes the file unusable, as below. (default false)

A file the hook cannot use (not UTF-8 JSON, not an object, a key other than `enabled`, a value
that is not a boolean, a folder at its path) never blocks and never passes in silence: no line is
added, and one `systemMessage` names the kind of problem. The warning is fixed text, with nothing
from the file in it. The switch is copied from the drain nudge's, not shared with it: a hook is one
file that imports only the standard library.

THE LISTING. Switched on, the hook asks git once, in the project folder:
`git ls-files -z -- '*/README.md' ':(exclude,glob)**/.ai/**'`. Git's `*` matches across folders,
so a README.md that git tracks at any depth below the project root counts, and the root's own does
not. One under a `.ai/` folder, the root's or a nested one, does not count either: the kit seeds
`.ai/learnings/README.md` in every project, so counting it would add the line everywhere, where
no code folder has a README. A README on disk that git does not track does not count, and the
name is matched as written. Nothing is read from the files. When git is missing, fails, takes
longer than GIT_TIMEOUT_SECONDS, or the folder is no git work tree, the hook adds nothing and exits
0. Switched off, it starts no git at all.

WHAT IT DELIBERATELY DOES NOT DO. It does not name a folder or a README: the line is fixed text, so
nothing in it comes from the project, and the session decides which README its work needs. It
reads no prompt.

REGISTRATION. For Claude Code only: in the hooks file the `hooks` key of
`.claude-plugin/plugin.json` names, which Claude Code loads together with `hooks/hooks.json`, and
never in `hooks/hooks.json`, which Codex reads. It sets no `onFailure`. Its command is the shared
launcher with one change: it ends in `exit 0` where the others pass the last exit code on. On this
event an exit 2 blocks the prompt, and a `uv` that starts but cannot run (no Python 3.11 or newer
to be found, a cache or a configuration file it cannot use) exits 2 before the launcher checks
anything, so the shared tail would refuse every prompt, switched on or off. This script exits 0 on
every path, so the tail loses nothing. A broken `uv` still blocks edits and shell calls through the
gates in `hooks/hooks.json`, as before.

MEASUREMENT. The session extractor of `session-retrospective` counts README reads per session,
main thread and sub-agents apart (`knowledgeUse.homeReads`), so README reads before and after a
project switches this hook on can be compared.

Contract: reads the UserPromptSubmit payload on stdin and prints either one JSON object (the line,
or the warning about the switch file) or nothing. It exits 0 in every case, and a payload it cannot
use or a bug in it is silence: a hook that crashes must not get in the way of a prompt.
"""

import errno
import json
import ntpath
import os
import posixpath
import subprocess
import sys
from collections.abc import Mapping
from typing import Any, cast

CONFIG_PARTS = (".ai", "readme-reminder-hook.json")
CONFIG_KEYS = ("enabled",)

# Git's pathspec: its `*` matches `/` as well, so this is a README.md at any depth below the folder
# git runs in, and never that folder's own.
README_PATHSPEC = "*/README.md"
# Beside it in the same call, every `.ai/` folder at any depth left out: the kit seeds
# `.ai/learnings/README.md` in every project, and it is no code folder's README. Under `glob`,
# a leading `**/` matches in every folder, the top one included.
AI_FOLDER_EXCLUDE = ":(exclude,glob)**/.ai/**"
# Under the registration's 10-second timeout, so a git that hangs costs this prompt its line only.
GIT_TIMEOUT_SECONDS = 5

# One line of at most 200 ASCII characters, with nothing in it from the project: a test holds the
# line to that. The wording is a reviewer's question.
LINE = (
    "Before you edit files under a folder that has its own README.md, read that README first: "
    "it may hold that folder's gotchas."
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


# ---------------------------------------------------------------------------------- the listing


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a hook imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


def tracks_folder_readme(project_dir: str) -> bool:
    """Whether git tracks a README.md below `project_dir`, at any depth and outside any `.ai/`
    folder: one `git ls-files` call. False when git cannot answer: not installed, failing, too
    slow, or no work tree there."""
    try:
        done = subprocess.run(
            [
                find_program("git"),
                "--no-optional-locks",
                "-C",
                project_dir,
                "ls-files",
                "-z",
                "--",
                README_PATHSPEC,
                AI_FOLDER_EXCLUDE,
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):  # fail open: no git, or git hangs
        return False
    return done.returncode == 0 and done.stdout.strip(b"\0") != b""


# ----------------------------------------------------------------------------------- the reply


def _warning(problems: list[str]) -> str:
    return (
        f"README reminder hook: {'/'.join(CONFIG_PARTS)} is not usable ({'; '.join(problems)}); "
        "no line was added to this prompt. Fix the file, or delete it to switch the hook off."
    )


def decide(raw: bytes, environ: Mapping[str, str]) -> str:
    """The text to print on stdout for one payload: the line, a warning, or nothing at all."""
    try:
        payload: Any = json.loads(raw.decode("utf-8-sig"))
    except Exception:  # fail open: a payload that is not UTF-8 JSON is silence
        return ""
    if not isinstance(payload, dict):
        return ""
    project = environ.get("CLAUDE_PROJECT_DIR") or cast(dict[str, Any], payload).get(
        "cwd"
    )
    if not isinstance(project, str) or not project or "\x00" in project:
        return ""
    enabled, problems = load_switch(project)
    if problems:
        return json.dumps({"systemMessage": _warning(problems)})
    if not enabled or not tracks_folder_readme(project):
        return ""
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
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
    except Exception:  # fail open: a bug here must never get in the way of a prompt
        return


if __name__ == "__main__":
    main()
