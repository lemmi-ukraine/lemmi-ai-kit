"""UserPromptSubmit reminder: at each prompt, say when to read a folder's README, in a project that
keeps READMEs below its root.

It is OFF until a project turns it on. When it is on, and git tracks a README.md below the project
root, at any depth, it adds one line to the session's context with each prompt:

  Before you edit files under a folder that has its own README.md, read that README first: it holds the rules and gotchas for that folder.

Why. A lesson that holds for one folder is kept in that folder's README, next to the code it is
about, and a README is loaded only when a session reads it: nothing loads it by place. A session
that edits under the folder without reading it repeats what the README already says. This hook
names the moment at every prompt. It only says: it never blocks, never writes a file and reads no
README.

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
`git ls-files -z -- '*/README.md'`. Git's `*` matches across folders, so a README.md that git
tracks at any depth below the project root counts, and the root's own does not. A README on disk
that git does not track does not count, and the name is matched as written. Nothing is read from
the files. When git is missing, fails, takes longer than GIT_TIMEOUT_SECONDS, or the folder is no
git work tree, the hook adds nothing and exits 0. Switched off, it starts no git at all.

WHAT IT DELIBERATELY DOES NOT DO. It does not name a folder or a README: the line is fixed text, so
nothing in it comes from the project, and the session decides which README its work needs. It
reads no prompt.

REGISTRATION. For Claude Code only: in the hooks file the `hooks` key of
`.claude-plugin/plugin.json` names, which Claude Code loads together with `hooks/hooks.json`, and
never in `hooks/hooks.json`, which Codex reads. It sets no `onFailure`, so a failure of the hook
does not block the prompt.

MEASUREMENT. The session extractor of `session-retrospective` counts README reads per session,
main thread and sub-agents apart (`knowledgeUse.homeReads`), so README reads before and after a
project switches this hook on can be compared.

Contract: reads the UserPromptSubmit payload on stdin and prints either one JSON object (the line,
or the warning about the switch file) or nothing. It exits 0 in every case, and a payload it cannot
use or a bug in it is silence: a hook that crashes must not get in the way of a prompt.
"""

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from typing import Any, cast

CONFIG_PARTS = (".ai", "readme-reminder-hook.json")
CONFIG_KEYS = ("enabled",)

# Git's pathspec: its `*` matches `/` as well, so this is a README.md at any depth below the folder
# git runs in, and never that folder's own.
README_PATHSPEC = "*/README.md"
# Under the registration's 10-second timeout, so a git that hangs costs this prompt its line only.
GIT_TIMEOUT_SECONDS = 5

# One line of at most 200 ASCII characters, with nothing in it from the project: a test holds the
# line to that. The wording is a reviewer's question.
LINE = (
    "Before you edit files under a folder that has its own README.md, read that README first: "
    "it holds the rules and gotchas for that folder."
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


def tracks_folder_readme(project_dir: str) -> bool:
    """Whether git tracks a README.md below `project_dir`, at any depth: one `git ls-files` call.
    False when git cannot answer: not installed, failing, too slow, or no work tree there."""
    try:
        done = subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "-C",
                project_dir,
                "ls-files",
                "-z",
                "--",
                README_PATHSPEC,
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
