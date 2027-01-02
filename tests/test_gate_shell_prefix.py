"""The shell-prefix hook denies the shapes it names and lets everything else through.

`plugins/core/hooks/gate_shell_prefix.py` is switched on per project by a JSON file, and when
it is on it refuses the shell calls that move the persistent working directory, start with a
variable assignment, or shadow `cd`. Its table of shapes is the fixture list a consumer's own
hook grew over several review rounds: the original 50-shape probe, then the shapes each review
found. Every row states the decision it REQUIRES, and the ALLOW rows matter as much as the DENY
rows: a hook that blocks unrelated work is worse than no hook. The option `deny_misread_shell` has
a table of its own (`_MISREAD_ROWS`), because its decisions depend on the shell, and so have the
three options that read each command of a call (`_COMMAND_ROWS`) and the one on skipped git hooks
(`_SKIP_ROWS`), whose answer depends on the repository that the call works in.

Row = (name, tool, command, configuration, decision). The configuration names the project file
the row runs under (`_CONFIGS`); the decision is `allow`, a denial family (`move`, `shadow`,
`assign`), `warn` (the file is unusable, so the call is allowed with a message), or one of two
annotated forms:

- `allowed:<id>` is an ALLOW the hook states on purpose, or a shape it does not cover. The
  hook's header says why in an `ALLOWED <id>:` paragraph, and `test_the_header_and_the_table_name_the_same_limits`
  keeps the two lists equal in both directions, so a limit nobody wrote down and a limit nobody
  tests cannot both exist.
- `refused:<id>` is a DENY the hook makes although the shape is harmless; the header carries a
  `REFUSED <id>:` paragraph for it.

The three controls come first and are asserted on their own: a deny, an allow, and the default
(no file) allowing a shape the switched-on hook denies. A table that only ever passes proves
nothing, so `test_the_table_can_fail_both_ways` runs it against a hook that allows everything and
a hook that denies everything and demands failures on the right side of each.

The hook is a script. Most rows call its `decide` function in this process (the table is large and
a process per row costs most of a second on Windows); the tests that pin the contract run it as a
subprocess, the way the harness does, so a stray line on stdout, a crash or a reply that is not
JSON cannot hide.

Commands that need a drive, home or user-folder path are built from fragments: written whole they
are the machine-specific paths the repository's hygiene scans exist to keep out.
"""

import ast
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping
from functools import cache
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, cast

import pytest
from reader_timing import CountedReads
from test_kit_project import team_layout

_REPO_ROOT = Path(__file__).resolve().parents[1]
_HOOK = _REPO_ROOT / "plugins" / "core" / "hooks" / "gate_shell_prefix.py"
_README = _REPO_ROOT / "plugins" / "core" / "README.md"
_CONFIG_RELATIVE = Path(".ai") / "shell-prefix-hook.json"

# Built from fragments: written whole these read as machine paths, or as the name of the console
# encoding variable, to the repository's hygiene scans.
_DRIVE = "C" + ":"
_USERS = "Us" + "ers"
_ENCODING_VARIABLE = "PYTHON" + "IOENCODING"

Row = tuple[str, str, str, str, str]
Decide = Callable[[bytes, Mapping[str, str]], str]

# What the model reads after a denial, one opening per rule family, so the families can be told apart.
_OPENINGS: tuple[tuple[str, str], ...] = (
    ("Do not move the shell's working directory", "move"),
    ("Do not redefine", "shadow"),
    ("Drop the leading variable assignment", "assign"),
    ("Put braces around the name", "modifier"),
    ("Read the result of the command itself", "status"),
    ("zsh has no PIPESTATUS", "pipestatus"),
    ("Do not read a stored sign-in", "login"),
    ("Write the script to a file", "inline"),
    ("Nothing feeds this Python", "unfed"),
    ("Do not pipe this check into a filter", "piped"),
    ("Do not skip a git hook", "skip"),
)

_LAX_CONFIG: dict[str, Any] = {"enabled": True}
# The three options that read each command of a call. Their names stand in this file only here.
_LOGIN_KEY = "deny_stored_login"
_INLINE_KEY = "deny_inline_script"
_PIPED_KEY = "deny_piped_check"
_SKIP_KEY = "deny_skipped_git_hook"
_NONE = "none"
_OFF = "off"
_LAX = "lax"
_RELATIVE_CD = "relative-cd"
_SET_LOCATION = "set-location"
_PS_ASSIGN = "ps-assign"
_STRICT = "strict"
_POWERSHELL_FORM = "powershell-form"
_TWO_FORMS = "two-forms"

_STRICT_FORMS: list[dict[str, Any]] = [
    {"tool": "Bash", "folder": "app-dir", "then": ["build-tool"]}
]

# Configuration name -> the text of `.ai/shell-prefix-hook.json` (None: no such file).
_CONFIGS: dict[str, str | None] = {
    _NONE: None,
    _OFF: json.dumps({"enabled": False}),
    _LAX: json.dumps(_LAX_CONFIG),
    _RELATIVE_CD: json.dumps({"enabled": True, "deny_relative_cd": True}),
    _SET_LOCATION: json.dumps({"enabled": True, "deny_set_location": True}),
    _PS_ASSIGN: json.dumps({"enabled": True, "deny_powershell_assignment": True}),
    _STRICT: json.dumps(
        {
            "enabled": True,
            "deny_relative_cd": True,
            "deny_set_location": True,
            "deny_powershell_assignment": True,
            "allowed_forms": _STRICT_FORMS,
        }
    ),
    _POWERSHELL_FORM: json.dumps(
        {
            "enabled": True,
            "deny_relative_cd": True,
            "allowed_forms": [
                {"tool": "PowerShell", "folder": "app-dir", "then": ["build-tool"]}
            ],
        }
    ),
    _TWO_FORMS: json.dumps(
        {
            "enabled": True,
            "deny_relative_cd": True,
            "allowed_forms": [
                {"tool": "Bash", "folder": "app-dir", "then": ["build-tool"]},
                {
                    "tool": "Bash",
                    "folder": "lib-dir",
                    "then": ["lint-tool", "build-tool"],
                },
            ],
        }
    ),
    "unusable: not JSON": "{ this is not json",
    "unusable: unknown key": json.dumps({"enabled": True, "deny_relative_cds": True}),
    "unusable: wrong type": json.dumps({"enabled": "yes"}),
    "unusable: form without then": json.dumps(
        {
            "enabled": True,
            "allowed_forms": [{"tool": "Bash", "folder": "app-dir"}],
        }
    ),
}

# ------------------------------------------------------------------------------ the controls

_CONTROLS: list[Row] = [
    ("CONTROL deny: an absolute cd", "Bash", "cd /x && ls", _LAX, "move"),
    ("CONTROL allow: a plain command", "Bash", "ls -la", _LAX, "allow"),
    (
        "CONTROL default: no file allows what the switched-on hook denies",
        "Bash",
        "cd /x && ls",
        _NONE,
        "allow",
    ),
]

# ----------------------------------------------------------------- the 50-shape probe table

_PROBE: list[Row] = [
    ("cd abs posix", "Bash", "cd /c/" + _USERS + "/x && ls", _LAX, "move"),
    ("plain ls", "Bash", "ls -la", _LAX, "allow"),
    ("cd abs drive fwd", "Bash", f"cd {_DRIVE}/x && ls", _LAX, "move"),
    ("cd abs drive back", "Bash", f"cd {_DRIVE}\\x && ls", _LAX, "move"),
    ("cd home tilde", "Bash", "cd ~ && ls", _LAX, "move"),
    ("cd $HOME", "Bash", "cd $HOME/x && ls", _LAX, "move"),
    ("cd quoted abs", "Bash", 'cd "/c/x" && ls', _LAX, "move"),
    ("cd relative", "Bash", "cd backend && ls", _LAX, "allowed:relative-cd"),
    ("cd dot", "Bash", "cd . && ls", _LAX, "allowed:cd-dot"),
    ("cd dotdot", "Bash", "cd .. && ls", _LAX, "allowed:relative-cd"),
    ("cd alone", "Bash", "cd", _LAX, "move"),
    ("cd dash", "Bash", "cd - && ls", _LAX, "move"),
    ("cd $VAR path", "Bash", 'cd "$R" && ls', _LAX, "move"),
    ("leading spaces then cd abs", "Bash", "   cd /x && ls", _LAX, "move"),
    ("cd abs on the second line", "Bash", "echo hi\ncd /x\nls", _LAX, "move"),
    ("subshell cd abs", "Bash", "(cd /x && ls)", _LAX, "allowed:subshell-cd"),
    ("brace group cd abs", "Bash", "{ cd /x; ls; }", _LAX, "move"),
    ("pushd abs", "Bash", "pushd /x && ls", _LAX, "move"),
    ("builtin cd abs", "Bash", "builtin cd /x && ls", _LAX, "move"),
    ("command cd abs", "Bash", "command cd /x && ls", _LAX, "move"),
    ("time cd abs", "Bash", "time cd /x", _LAX, "move"),
    ("cd shadow function", "Bash", "cd() { :; }; cd /x", _LAX, "shadow"),
    ("alias cd", "Bash", "alias cd=true; cd /x", _LAX, "shadow"),
    ("FOO=bar cmd", "Bash", "FOO=bar ls", _LAX, "assign"),
    (
        "console encoding variable then python",
        "Bash",
        _ENCODING_VARIABLE + "=utf-8 python x.py",
        _LAX,
        "assign",
    ),
    ("dummy cd_unused=1;", "Bash", "cd_unused=1; ls", _LAX, "assign"),
    ("two assignments", "Bash", "A=1 B=2 ls", _LAX, "assign"),
    ("assignment alone", "Bash", "VAR=1", _LAX, "assign"),
    ("assignment then newline", "Bash", "VAR=1\nls", _LAX, "assign"),
    ("assignment with empty value", "Bash", "FOO= ls", _LAX, "assign"),
    ("assignment from substitution", "Bash", "x=$(date) && echo $x", _LAX, "assign"),
    ("assignment with quoted space", "Bash", 'FOO="a b" cmd', _LAX, "assign"),
    ("lowercase name", "Bash", "foo=bar ls", _LAX, "assign"),
    (
        "name starting with a digit",
        "Bash",
        "1A=b ls",
        _LAX,
        "allowed:not-an-assignment",
    ),
    ("dotted name", "Bash", "a.b=c ls", _LAX, "allowed:not-an-assignment"),
    ("export then assignment", "Bash", "export FOO=bar && ls", _LAX, "assign"),
    ("env then assignment", "Bash", "env FOO=bar ls", _LAX, "assign"),
    ("set -e", "Bash", "set -e; ls", _LAX, "allowed:set-builtin"),
    (
        "assignment after &&",
        "Bash",
        "ls && FOO=bar cmd",
        _LAX,
        "allowed:later-assignment",
    ),
    ("heredoc body names cd abs", "Bash", "cat <<'EOF'\ncd /x\nEOF", _LAX, "allow"),
    ("git -C abs", "Bash", "git -C /abs status", _LAX, "allow"),
    (
        "uv run python -X utf8",
        "Bash",
        "uv run --no-project python -X utf8 x.py",
        _LAX,
        "allow",
    ),
    ("echo a=b", "Bash", "echo a=b", _LAX, "allow"),
    ("git commit message with =", "Bash", 'git commit -m "a=b c"', _LAX, "allow"),
    ("empty command", "Bash", "", _LAX, "allow"),
    (
        "PowerShell $env:FOO='1'; ls",
        "PowerShell",
        "$env:FOO='1'; ls",
        _LAX,
        "assign",
    ),
    (
        "PowerShell $x = 1; ls",
        "PowerShell",
        "$x = 1; ls",
        _LAX,
        "allowed:ps-local-variable",
    ),
    (
        "PowerShell Set-Location abs",
        "PowerShell",
        f"Set-Location {_DRIVE}\\x; ls",
        _LAX,
        "move",
    ),
    ("PowerShell cd abs", "PowerShell", f"cd {_DRIVE}\\x; ls", _LAX, "move"),
    (
        "PowerShell leading NAME=value (bash shape)",
        "PowerShell",
        "FOO=bar ls",
        _LAX,
        "assign",
    ),
]

# ---------------------------------------- the shapes the reviews of that table found, and more

_FOUND: list[Row] = [
    # a move in any statement, not only the first
    ("cd abs after &&", "Bash", "ls && cd /x && ls", _LAX, "move"),
    ("cd abs after a semicolon", "Bash", "ls; cd /x", _LAX, "move"),
    ("cd abs after ||", "Bash", "false || cd /x", _LAX, "move"),
    (
        "cd var inside a for loop",
        "Bash",
        'for d in a b; do cd "$d"; done',
        _LAX,
        "move",
    ),
    ("cd abs inside an if", "Bash", "if true; then cd /x; fi", _LAX, "move"),
    ("cd abs as the condition of an if", "Bash", "if cd /x; then ls; fi", _LAX, "move"),
    ("cd abs after a negation", "Bash", "! cd /x", _LAX, "move"),
    (
        "cd abs after a heredoc ends",
        "Bash",
        "cat <<'EOF' > f\ncd /x\nEOF\ncd /y",
        _LAX,
        "move",
    ),
    (
        "cd abs after a heredoc with a dash tag",
        "Bash",
        "cat <<-EOF\n\tcd /x\n\tEOF\ncd /y",
        _LAX,
        "move",
    ),
    ("cd -P abs", "Bash", "cd -P /x && ls", _LAX, "move"),
    ("cd -- abs", "Bash", "cd -- /x && ls", _LAX, "move"),
    ("pushd bare", "Bash", "pushd", _LAX, "move"),
    ("command cd in a later statement", "Bash", "ls && command cd /x", _LAX, "move"),
    (
        "cd with a command substitution",
        "Bash",
        "cd $(git rev-parse --show-toplevel)",
        _LAX,
        "move",
    ),
    ("cd then a redirect", "Bash", "cd /x > /dev/null", _LAX, "move"),
    ("command -p cd abs", "Bash", "command -p cd /x", _LAX, "move"),
    ("command -- cd abs", "Bash", "command -- cd /x", _LAX, "move"),
    ("time -p cd abs", "Bash", "time -p cd /x", _LAX, "move"),
    ("builtin -- cd abs", "Bash", "builtin -- cd /x", _LAX, "move"),
    ("a brace group after &&", "Bash", "ls && { cd /x; }", _LAX, "move"),
    ("a brace group after time", "Bash", "time { cd /x; }", _LAX, "move"),
    ("a cd after a background statement", "Bash", "ls & cd /x", _LAX, "move"),
    ("a cd after a pipeline", "Bash", "ls | cat; cd /x", _LAX, "move"),
    ("a cd on the line after a pipeline", "Bash", "ls | cat\ncd /x", _LAX, "move"),
    ("a cd split by a line continuation", "Bash", "c\\\nd /x", _LAX, "move"),
    ("a cd split by a CRLF continuation", "Bash", "c\\\r\nd /x", _LAX, "move"),
    ("a continued line then && cd", "Bash", "ls \\\n&& cd /x", _LAX, "move"),
    ("a CRLF line ending after a cd", "Bash", "cd /x\r\nls", _LAX, "move"),
    # a backslash before a letter only quotes it: the shell still runs cd
    (
        "a backslash before the command word still runs cd",
        "Bash",
        "\\cd /x",
        _LAX,
        "move",
    ),
    (
        "a backslash inside the command word still runs cd",
        "Bash",
        "c\\d /x",
        _LAX,
        "move",
    ),
    # a heredoc tag is any word, so the body is data and the line after it is code again
    (
        "heredoc tag with hyphens then cd",
        "Bash",
        "cat <<END-OF-FILE\nbody\nEND-OF-FILE\ncd /x",
        _LAX,
        "move",
    ),
    (
        "heredoc tag with a dot then cd",
        "Bash",
        "cat <<EOF.TXT\nbody\nEOF.TXT\ncd /x",
        _LAX,
        "move",
    ),
    (
        "heredoc with a backslash-quoted tag then cd",
        "Bash",
        "cat <<\\EOF\nbody\nEOF\ncd /x",
        _LAX,
        "move",
    ),
    (
        "heredoc with a quoted hyphenated tag then cd",
        "Bash",
        "cat <<'END-OF-FILE'\nbody\nEND-OF-FILE\ncd /x",
        _LAX,
        "move",
    ),
    (
        "hyphenated tag: the body naming cd is data",
        "Bash",
        "cat <<END-OF-FILE\ncd /x\nEND-OF-FILE",
        _LAX,
        "allow",
    ),
    (
        "quoted tag: the body naming cd is data",
        "Bash",
        "cat <<'END-OF-FILE'\ncd /x\nEND-OF-FILE",
        _LAX,
        "allow",
    ),
    (
        "a tag after a space: the body naming cd is data",
        "Bash",
        "cat << EOF\ncd /x\nEOF",
        _LAX,
        "allow",
    ),
    ("a here-string is not a heredoc", "Bash", 'cat <<< "cd /x"', _LAX, "allow"),
    (
        "apostrophe in a heredoc body then a relative cd",
        "Bash",
        "cat <<'EOF'\ndon't cd /x\nEOF\ncd backend",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "ANSI-C quote holding an escaped quote then cd",
        "Bash",
        "echo $'\\''; cd /x; echo ''",
        _LAX,
        "move",
    ),
    ("ANSI-C quote naming cd is data", "Bash", "echo $'cd /x'", _LAX, "allow"),
    (
        "ANSI-C quote with an escaped quote around cd is data",
        "Bash",
        "echo $'it\\'s; cd /x'",
        _LAX,
        "allow",
    ),
    # subshells, substitutions and backgrounded moves leave the persistent directory alone
    ("a cd in $( )", "Bash", "echo $(cd /x && pwd)", _LAX, "allowed:subshell-cd"),
    (
        "a subshell after a statement",
        "Bash",
        "ls && (cd /x && ls)",
        _LAX,
        "allowed:subshell-cd",
    ),
    ("a cd in backticks", "Bash", "echo `cd /x && pwd`", _LAX, "allowed:subshell-cd"),
    (
        "a separator inside backticks keeps the cd after it in the substitution",
        "Bash",
        "echo `ls; cd /x`",
        _LAX,
        "allowed:subshell-cd",
    ),
    ("a lone (cd /x)", "Bash", "(cd /x)", _LAX, "allowed:subshell-cd"),
    (
        "a cd in a background statement",
        "Bash",
        "cd /x &",
        _LAX,
        "allowed:background-cd",
    ),
    (
        "a background cd then wait",
        "Bash",
        "cd /x & wait",
        _LAX,
        "allowed:background-cd",
    ),
    (
        "a cd as a pipeline segment",
        "Bash",
        "cd /x | cat",
        _LAX,
        "allowed:pipeline-segment",
    ),
    (
        "a cd as the last pipeline segment",
        "Bash",
        "echo hi | cd /x",
        _LAX,
        "allowed:pipeline-segment",
    ),
    (
        "a lone closing brace is an argument",
        "Bash",
        "echo } cd /x",
        _LAX,
        "allowed:brace-argument",
    ),
    (
        "a lone opening brace is an argument",
        "Bash",
        "echo { cd /x",
        _LAX,
        "allowed:brace-argument",
    ),
    # relative targets
    (
        "cd relative after &&",
        "Bash",
        "ls && cd backend && ls",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "cd relative on the second line",
        "Bash",
        "echo hi\ncd backend\nls",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "cd with a colon in a relative name",
        "Bash",
        "cd dir:name",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "cd with an at sign in a relative name",
        "Bash",
        "cd @x",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "a continued line then a relative cd",
        "Bash",
        "ls \\\n  -la && cd backend",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "a spaced shift in an arithmetic expansion then cd",
        "Bash",
        "echo $((1 << n))\ncd /x",
        _LAX,
        "move",
    ),
    (
        "a shift after a name in an arithmetic expansion then cd",
        "Bash",
        "echo $((a<<n))\ncd /x",
        _LAX,
        "move",
    ),
    (
        "a shift in an arithmetic command then cd",
        "Bash",
        "(( x << n ))\ncd /x",
        _LAX,
        "move",
    ),
    (
        "a heredoc after an arithmetic expansion is still a heredoc",
        "Bash",
        "echo $((1 << 2)); cat <<EOF\ncd /x\nEOF",
        _LAX,
        "allow",
    ),
    (
        "arithmetic shift then a relative cd",
        "Bash",
        "echo $((1 << n))\ncd backend",
        _LAX,
        "allowed:relative-cd",
    ),
    # data that merely names a mover
    (
        "quoted multi-line string with a cd line",
        "Bash",
        'git commit -m "fix\ncd /x\nmore"',
        _LAX,
        "allow",
    ),
    (
        "single-quoted multi-line string with a cd line",
        "Bash",
        "echo 'a\ncd /x\nb'",
        _LAX,
        "allow",
    ),
    ("a comment line naming cd", "Bash", "# cd /x\nls", _LAX, "allow"),
    ("a trailing comment hides a cd", "Bash", "ls # note; cd /x", _LAX, "allow"),
    ("a comment hides an && and a cd", "Bash", "ls # a && cd /x", _LAX, "allow"),
    # spellings of an absolute target, and a hash that is not a comment (each was an unguarded gap)
    ("a hash inside a word is not a comment", "Bash", "echo a#b; cd /x", _LAX, "move"),
    (
        "a hash right after a closing quote is not a comment",
        "Bash",
        "echo 'x'#b; cd /x",
        _LAX,
        "move",
    ),
    ("cd to a single-quoted absolute target", "Bash", "cd '/x' && ls", _LAX, "move"),
    (
        "cd to a UNC path in double quotes",
        "Bash",
        'cd "\\\\\\\\server\\\\share" && ls',
        _LAX,
        "move",
    ),
    (
        "PowerShell Set-Location to a single-quoted absolute target",
        "PowerShell",
        "Set-Location '/x'; ls",
        _LAX,
        "move",
    ),
    (
        "PowerShell Set-Location to a UNC path",
        "PowerShell",
        "Set-Location \\\\server\\share; ls",
        _LAX,
        "move",
    ),
    (
        "PowerShell Set-Location to a root-relative backslash path",
        "PowerShell",
        "Set-Location \\x; ls",
        _LAX,
        "move",
    ),
    # constructs the lexer reads, each pinned by the shape that tells it from its absence
    (
        "PowerShell backtick continuation joins a Set-Location and its target",
        "PowerShell",
        "Set-Location `\n/x",
        _LAX,
        "move",
    ),
    (
        "PowerShell here-string body naming a mover is data",
        "PowerShell",
        "@'\nx\nSet-Location /x\n'@ | Out-Null",
        _LAX,
        "allow",
    ),
    (
        "PowerShell a here-string given to Set-Location is an unreadable target",
        "PowerShell",
        "Set-Location @'\n/x\n'@",
        _LAX,
        "move",
    ),
    (
        "PowerShell backtick-escaped colon in a quoted drive path",
        "PowerShell",
        'Set-Location "C`:\\x"',
        _LAX,
        "move",
    ),
    (
        "PowerShell a backtick escape in double quotes is resolved before the target is judged",
        "PowerShell",
        'Set-Location "`a/x"',
        _LAX,
        "allow",
    ),
    (
        "PowerShell a backtick before an ordinary letter of the command word still runs the mover",
        "PowerShell",
        f"Set-Locat`ion {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell an escaped quote keeps a mover inside the string, where it is data",
        "PowerShell",
        f'Write-Host "a`"; Set-Location {_DRIVE}\\x"',
        _LAX,
        "allow",
    ),
    (
        "PowerShell a mover after a string that holds an escaped quote is judged",
        "PowerShell",
        f'Write-Host "a`"b"; Set-Location {_DRIVE}\\x; Write-Host "c"',
        _LAX,
        "move",
    ),
    (
        "PowerShell a hash right after a quote is not a comment",
        "PowerShell",
        "Write-Output 'x'#y; Set-Location /x",
        _LAX,
        "move",
    ),
    (
        "cd then a both-streams redirect is not a background job",
        "Bash",
        "cd /x &>/dev/null",
        _LAX,
        "move",
    ),
    (
        "a function body that is never called is still judged",
        "Bash",
        "function f { cd /x; }",
        _LAX,
        "refused:unexecuted-code",
    ),
    (
        "a function definition body is judged like any statement",
        "Bash",
        "f() { cd /x; }",
        _LAX,
        "refused:unexecuted-code",
    ),
    (
        "a branch that is never taken is still judged",
        "Bash",
        "if false; then cd /x; fi",
        _LAX,
        "refused:unexecuted-code",
    ),
    ("cd inside double quotes", "Bash", 'echo "cd /x"', _LAX, "allow"),
    ("cd inside single quotes", "Bash", "grep -rn 'cd /x' dir", _LAX, "allow"),
    ("python -c with cd text", "Bash", "python -c \"print('cd /x')\"", _LAX, "allow"),
    (
        "docker exec sh -c cd",
        "Bash",
        "docker exec c sh -c 'cd /app && ls'",
        _LAX,
        "allow",
    ),
    ("ssh remote cd", "Bash", 'ssh host "cd /x; ls"', _LAX, "allow"),
    ("bash -c runs a child process", "Bash", "bash -c 'cd /x && ls'", _LAX, "allow"),
    ("command -v cd only looks the name up", "Bash", "command -v cd", _LAX, "allow"),
    ("command -V cd only looks the name up", "Bash", "command -V cd", _LAX, "allow"),
    ("command -pv cd only looks the name up", "Bash", "command -pv cd", _LAX, "allow"),
    ("command -p ls runs no mover", "Bash", "command -p ls", _LAX, "allow"),
    ("time -p ls runs no mover", "Bash", "time -p ls", _LAX, "allow"),
    ("type cd", "Bash", "type cd", _LAX, "allow"),
    ("git log -- cd", "Bash", "git log -- cd", _LAX, "allow"),
    ("echo cd", "Bash", "echo cd /tmp", _LAX, "allow"),
    ("a cd-named file as an argument", "Bash", "cat cd", _LAX, "allow"),
    # leading assignments and their disguises
    ("export alone sets nothing", "Bash", "export FOO", _LAX, "allow"),
    ("export -p lists variables", "Bash", "export -p", _LAX, "allow"),
    ("export -n then an assignment", "Bash", "export -n FOO=bar; ls", _LAX, "assign"),
    ("readonly then an assignment", "Bash", "readonly X=1; ls", _LAX, "assign"),
    ("readonly alone", "Bash", "readonly FOO", _LAX, "allow"),
    ("readonly -p lists variables", "Bash", "readonly -p", _LAX, "allow"),
    ("declare -x then an assignment", "Bash", "declare -x X=1; ls", _LAX, "assign"),
    ("typeset -x then an assignment", "Bash", "typeset -x X=1; ls", _LAX, "assign"),
    ("declare -rx then an assignment", "Bash", "declare -rx X=1; ls", _LAX, "assign"),
    ("declare -p lists variables", "Bash", "declare -p", _LAX, "allow"),
    ("declare -x without a value", "Bash", "declare -x FOO", _LAX, "allow"),
    (
        "declare -a with an array assignment stays allowed",
        "Bash",
        "declare -a arr=(1 2 3); echo ${arr[1]}",
        _LAX,
        "allow",
    ),
    ("env -u NAME then an assignment", "Bash", "env -u A X=1 ls", _LAX, "assign"),
    ("env with two unset options", "Bash", "env -u A -u B X=1 ls", _LAX, "assign"),
    ("env -C DIR then an assignment", "Bash", "env -C /x X=1 ls", _LAX, "assign"),
    (
        "env --unset=NAME then an assignment",
        "Bash",
        "env --unset=A X=1 ls",
        _LAX,
        "assign",
    ),
    (
        "env --unset NAME then an assignment",
        "Bash",
        "env --unset A X=1 ls",
        _LAX,
        "assign",
    ),
    ("env -u without an assignment", "Bash", "env -u A ls", _LAX, "allow"),
    ("env piped", "Bash", "env | sort", _LAX, "allow"),
    ("env -i without an assignment", "Bash", "env -i bash -c true", _LAX, "allow"),
    ("an appended assignment", "Bash", "FOO+=x ls", _LAX, "assign"),
    ("an array assignment", "Bash", "arr=(1 2) ls", _LAX, "assign"),
    (
        "a subshell with an assignment prefix",
        "Bash",
        "( X=1 ls )",
        _LAX,
        "allowed:subshell-assignment",
    ),
    (
        "a brace group with an assignment prefix",
        "Bash",
        "{ X=1 ls; }",
        _LAX,
        "allowed:group-assignment",
    ),
    (
        "an assignment on the second line",
        "Bash",
        "ls\nFOO=bar cmd",
        _LAX,
        "allowed:later-assignment",
    ),
    # the shadows
    ("cd () with a space", "Bash", "cd () { :; }; ls", _LAX, "shadow"),
    ("function cd", "Bash", "function cd { :; }; ls", _LAX, "shadow"),
    ("function cd with parentheses", "Bash", "function cd() { :; }", _LAX, "shadow"),
    ("a shadow after a statement", "Bash", "ls; cd() { :; }", _LAX, "shadow"),
    (
        "a function that is not cd",
        "Bash",
        'mkd() { mkdir -p "$1"; }; mkd x',
        _LAX,
        "allow",
    ),
    ("alias of another name", "Bash", "alias ll='ls -l'; ll", _LAX, "allow"),
    (
        "an alias whose name only starts with cd is not a shadow",
        "Bash",
        "alias cdx=ls",
        _LAX,
        "allow",
    ),
    ("an alias named cd is a shadow", "Bash", "alias cd=ls", _LAX, "shadow"),
    ("PowerShell function cd", "PowerShell", "function cd { }; ls", _LAX, "shadow"),
    # PowerShell
    (
        "PowerShell $x += 1",
        "PowerShell",
        "$x += 1; $x",
        _LAX,
        "allowed:ps-local-variable",
    ),
    (
        "PowerShell a lone local assignment",
        "PowerShell",
        "$ErrorActionPreference = 'Stop'",
        _LAX,
        "allowed:ps-local-variable",
    ),
    ("PowerShell env var with spaces", "PowerShell", "$env:FOO = 'a'", _LAX, "assign"),
    ("PowerShell env var append", "PowerShell", "$env:PATH += ';x'", _LAX, "assign"),
    (
        "PowerShell encoding variable then python",
        "PowerShell",
        "$env:" + _ENCODING_VARIABLE + "='utf-8'; python x.py",
        _LAX,
        "assign",
    ),
    (
        "PowerShell $Env: with a capital E",
        "PowerShell",
        "$Env:X='1'; ls",
        _LAX,
        "assign",
    ),
    ("PowerShell $ENV: in upper case", "PowerShell", "$ENV:X = 1; ls", _LAX, "assign"),
    ("PowerShell braced ${env:X}", "PowerShell", "${env:X}='1'; ls", _LAX, "assign"),
    (
        "PowerShell braced upper-case with an operator",
        "PowerShell",
        "${ENV:Path} += ';x'",
        _LAX,
        "assign",
    ),
    (
        "PowerShell braced name with a parenthesis",
        "PowerShell",
        "${env:ProgramFiles(x86)} = 'x'",
        _LAX,
        "assign",
    ),
    (
        "PowerShell $Env: read",
        "PowerShell",
        "Write-Output $Env:USERPROFILE",
        _LAX,
        "allow",
    ),
    (
        "PowerShell braced read",
        "PowerShell",
        "Write-Output ${env:USERPROFILE}",
        _LAX,
        "allow",
    ),
    ("PowerShell braced comparison", "PowerShell", "${env:X} -eq 1", _LAX, "allow"),
    (
        "PowerShell $Env: comparison in an if",
        "PowerShell",
        "if ($Env:X -eq 1) { ls }",
        _LAX,
        "allow",
    ),
    (
        "PowerShell comparison is not an assignment",
        "PowerShell",
        "$a -eq 1",
        _LAX,
        "allow",
    ),
    (
        "PowerShell member access is not an assignment",
        "PowerShell",
        "$x.Length",
        _LAX,
        "allow",
    ),
    (
        "PowerShell call by variable path",
        "PowerShell",
        "$env:USERPROFILE\\tools\\run.ps1",
        _LAX,
        "allow",
    ),
    (
        "PowerShell assignment after a statement",
        "PowerShell",
        "ls; $env:X = 1",
        _LAX,
        "allowed:later-assignment",
    ),
    (
        "PowerShell Set-Location -Path abs",
        "PowerShell",
        f"Set-Location -Path {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell Set-Location -LiteralPath abs",
        "PowerShell",
        f"Set-Location -LiteralPath {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    ("PowerShell sl abs", "PowerShell", f"sl {_DRIVE}\\x", _LAX, "move"),
    ("PowerShell chdir abs", "PowerShell", f"chdir {_DRIVE}\\x", _LAX, "move"),
    (
        "PowerShell Set-Location variable",
        "PowerShell",
        "Set-Location $PSScriptRoot",
        _LAX,
        "move",
    ),
    ("PowerShell Set-Location home", "PowerShell", "Set-Location ~", _LAX, "move"),
    (
        "PowerShell Set-Location after a statement",
        "PowerShell",
        f"Get-ChildItem; Set-Location {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell Set-Location in a script block",
        "PowerShell",
        f"if ($true) {{ Set-Location {_DRIVE}\\x }}",
        _LAX,
        "move",
    ),
    (
        "PowerShell Set-Location on the next line",
        "PowerShell",
        f"Get-ChildItem\nSet-Location {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell Push-Location abs",
        "PowerShell",
        f"Push-Location {_DRIVE}\\x; ls",
        _LAX,
        "move",
    ),
    ("PowerShell pushd abs", "PowerShell", f"pushd {_DRIVE}\\x; ls", _LAX, "move"),
    (
        "PowerShell Set-Location piped to Out-Null",
        "PowerShell",
        f"Set-Location {_DRIVE}\\x | Out-Null",
        _LAX,
        "move",
    ),
    (
        "PowerShell a block of another command",
        "PowerShell",
        f"ForEach-Object {{ Set-Location {_DRIVE}\\x }}",
        _LAX,
        "move",
    ),
    (
        "PowerShell a call operator before the mover",
        "PowerShell",
        f"& Set-Location {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell a mover in parentheses",
        "PowerShell",
        f"(Set-Location {_DRIVE}\\x)",
        _LAX,
        "move",
    ),
    (
        "PowerShell a mover in a subexpression",
        "PowerShell",
        f"$(Set-Location {_DRIVE}\\x)",
        _LAX,
        "move",
    ),
    (
        "PowerShell a mover in two pairs of parentheses",
        "PowerShell",
        f"((Set-Location {_DRIVE}\\x))",
        _LAX,
        "move",
    ),
    (
        "PowerShell Set-Location with a parenthesised target",
        "PowerShell",
        "Set-Location (Join-Path $PWD 'x')",
        _LAX,
        "move",
    ),
    (
        "PowerShell cd with a parenthesised target",
        "PowerShell",
        f"cd (Resolve-Path {_DRIVE}\\x)",
        _LAX,
        "move",
    ),
    (
        "PowerShell Set-Location with a subexpression target",
        "PowerShell",
        "Set-Location $(Get-Location).Path",
        _LAX,
        "move",
    ),
    (
        "PowerShell -Path with a parenthesised value",
        "PowerShell",
        "Set-Location -Path (Join-Path $a $b)",
        _LAX,
        "move",
    ),
    (
        "PowerShell -Path:value",
        "PowerShell",
        f"Set-Location -Path:{_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell -LiteralPath:value",
        "PowerShell",
        f"Set-Location -LiteralPath:{_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell -Path:$variable",
        "PowerShell",
        "Set-Location -Path:$target",
        _LAX,
        "move",
    ),
    (
        "PowerShell -Path: with a space before the value",
        "PowerShell",
        f"Set-Location -Path: {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell -Path:.. is relative",
        "PowerShell",
        "Set-Location -Path:..",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "PowerShell -LiteralPath:.\\sub is relative",
        "PowerShell",
        "Set-Location -LiteralPath:.\\sub",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "PowerShell Set-Location relative",
        "PowerShell",
        "Set-Location ..",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "PowerShell Set-Location relative name",
        "PowerShell",
        "Set-Location backend; ls",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "PowerShell Set-Location a dotted name",
        "PowerShell",
        "Set-Location .ai",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "PowerShell Set-Location an at sign inside a name",
        "PowerShell",
        "Set-Location a@b",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "PowerShell Set-Location with no path",
        "PowerShell",
        "Set-Location",
        _LAX,
        "allowed:ps-bare-set-location",
    ),
    (
        "PowerShell bare Set-Location then a statement",
        "PowerShell",
        "Set-Location; Get-ChildItem",
        _LAX,
        "allowed:ps-bare-set-location",
    ),
    (
        "PowerShell Set-Location -PassThru has no target",
        "PowerShell",
        "Set-Location -PassThru",
        _LAX,
        "allowed:ps-bare-set-location",
    ),
    (
        "PowerShell a registry provider path",
        "PowerShell",
        "Set-Location HKLM:/Software",
        _LAX,
        "move",
    ),
    ("PowerShell the Env provider", "PowerShell", "Set-Location Env:", _LAX, "move"),
    ("PowerShell a quoted provider", "PowerShell", "Set-Location 'Env:'", _LAX, "move"),
    (
        "PowerShell -Path with a provider path",
        "PowerShell",
        "Set-Location -Path HKLM:/Software",
        _LAX,
        "move",
    ),
    (
        "PowerShell a provider-qualified path",
        "PowerShell",
        f"Set-Location FileSystem::{_DRIVE}\\Windows",
        _LAX,
        "move",
    ),
    (
        "PowerShell an array expression",
        "PowerShell",
        "Set-Location @('x')",
        _LAX,
        "move",
    ),
    ("PowerShell splatted arguments", "PowerShell", "Set-Location @args", _LAX, "move"),
    (
        "PowerShell a provider path given to a command that is not a mover",
        "PowerShell",
        "Get-ChildItem HKLM:/Software",
        _LAX,
        "allow",
    ),
    (
        "PowerShell a parenthesis after a command that is not a mover",
        "PowerShell",
        "Get-ChildItem (Join-Path $a 'b')",
        _LAX,
        "allow",
    ),
    (
        "PowerShell a subexpression after a command that is not a mover",
        "PowerShell",
        "Write-Output $(Get-Location).Path",
        _LAX,
        "allow",
    ),
    (
        "PowerShell here-string naming cd",
        "PowerShell",
        f"Write-Output @'\ncd {_DRIVE}\\x\n'@",
        _LAX,
        "allow",
    ),
    (
        "PowerShell here-string, then a real mover",
        "PowerShell",
        f"Write-Output @'\ncd x\n'@\nSet-Location {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell string naming Set-Location",
        "PowerShell",
        f'Write-Output "Set-Location {_DRIVE}\\x"',
        _LAX,
        "allow",
    ),
    (
        "PowerShell single-quoted string naming a mover",
        "PowerShell",
        f"Write-Output 'Set-Location {_DRIVE}\\x'",
        _LAX,
        "allow",
    ),
    (
        "PowerShell block comment naming cd",
        "PowerShell",
        f"<# Set-Location {_DRIVE}\\x #>\nGet-ChildItem",
        _LAX,
        "allow",
    ),
    (
        "PowerShell line comment naming cd",
        "PowerShell",
        f"Get-ChildItem # Set-Location {_DRIVE}\\x",
        _LAX,
        "allow",
    ),
    (
        "PowerShell backtick continuation then a mover",
        "PowerShell",
        f"Get-ChildItem `\n; Set-Location {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell a statement after a block comment",
        "PowerShell",
        f"<# note #> Set-Location {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    # keywords that only introduce the command that follows them
    (
        "cd abs as the else branch of an if",
        "Bash",
        "if true; then ls; else cd /x; fi",
        _LAX,
        "move",
    ),
    (
        "cd abs as the condition of an elif",
        "Bash",
        "if false; then ls; elif cd /x; then ls; fi",
        _LAX,
        "move",
    ),
    (
        "cd abs as the condition of a while loop",
        "Bash",
        "while cd /x; do :; done",
        _LAX,
        "move",
    ),
    (
        "cd abs as the condition of an until loop",
        "Bash",
        "until cd /x; do :; done",
        _LAX,
        "move",
    ),
    ("cd abs in a case branch", "Bash", "case x in a) cd /x;; esac", _LAX, "move"),
    # a redirect that names a descriptor is not a background job
    ("cd then a descriptor redirect", "Bash", "cd /x 2>&1; ls", _LAX, "move"),
    (
        "cd then a descriptor sent to a file",
        "Bash",
        "cd /x 2>/dev/null; ls",
        _LAX,
        "move",
    ),
    # env options that take an argument, and env with nothing to assign
    (
        "env --chdir DIR then an assignment",
        "Bash",
        "env --chdir /x F=1 ls",
        _LAX,
        "assign",
    ),
    ("env -a NAME then an assignment", "Bash", "env -a name F=1 ls", _LAX, "assign"),
    (
        "env --argv0 NAME then an assignment",
        "Bash",
        "env --argv0 n F=1 ls",
        _LAX,
        "assign",
    ),
    ("env -S STRING then an assignment", "Bash", "env -S x F=1 ls", _LAX, "assign"),
    (
        "env --split-string STRING then an assignment",
        "Bash",
        "env --split-string x F=1 ls",
        _LAX,
        "assign",
    ),
    ("a bare env prints the environment", "Bash", "env", _LAX, "allow"),
    (
        "env with a command first: the assignment is its argument",
        "Bash",
        "env ls F=1",
        _LAX,
        "allow",
    ),
    # the shapes of an assignment name
    ("an assignment name with a digit", "Bash", "F1=1 ls", _LAX, "assign"),
    (
        "an assignment name with a leading underscore",
        "Bash",
        "_F=1 ls",
        _LAX,
        "assign",
    ),
    (
        "an assignment name with an underscore inside",
        "Bash",
        "F_1=1 ls",
        _LAX,
        "assign",
    ),
    # PowerShell parameters, parentheses, pipes, here-strings, comments and strings
    (
        "PowerShell -PSPath:value",
        "PowerShell",
        f"Set-Location -PSPath:{_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell -PSPath value",
        "PowerShell",
        f"Set-Location -PSPath {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell an abbreviated parameter with a space before its value",
        "PowerShell",
        f"Set-Location -Pat {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell a mover in an array expression",
        "PowerShell",
        f"@(Set-Location {_DRIVE}\\x)",
        _LAX,
        "move",
    ),
    (
        "PowerShell a mover in parentheses with spaces",
        "PowerShell",
        f"( Set-Location {_DRIVE}\\x )",
        _LAX,
        "move",
    ),
    (
        "PowerShell a mover on the right of a pipe",
        "PowerShell",
        f"Write-Output hi | Set-Location {_DRIVE}\\x",
        _LAX,
        "move",
    ),
    (
        "PowerShell a double-quoted here-string body naming a mover is data",
        "PowerShell",
        f'Write-Output @"\nSet-Location {_DRIVE}\\x\n"@',
        _LAX,
        "allow",
    ),
    (
        "PowerShell a double-quoted here-string, then a real mover",
        "PowerShell",
        f'Write-Output @"\nx\n"@\nSet-Location {_DRIVE}\\x',
        _LAX,
        "move",
    ),
    (
        "PowerShell a single-quoted here-string body holding a quote and a separator",
        "PowerShell",
        f"Write-Output @'\nit's; Set-Location {_DRIVE}\\x\n'@",
        _LAX,
        "allow",
    ),
    (
        "PowerShell a double-quoted here-string body holding a quote and a separator",
        "PowerShell",
        f'Write-Output @"\nit"s; Set-Location {_DRIVE}\\x\n"@',
        _LAX,
        "allow",
    ),
    (
        "PowerShell a CRLF continuation joins the next line to the command",
        "PowerShell",
        f"Write-Output a `\r\n  cd {_DRIVE}\\x",
        _LAX,
        "allow",
    ),
    (
        "a CRLF continuation joins the next line to the command",
        "Bash",
        "echo a \\\r\n  cd /x",
        _LAX,
        "allow",
    ),
    (
        "PowerShell a comment holding a separator and a mover",
        "PowerShell",
        f"Get-ChildItem # a; Set-Location {_DRIVE}\\x",
        _LAX,
        "allow",
    ),
    (
        "PowerShell a double-quoted string holding a separator and a mover",
        "PowerShell",
        f'Write-Output "a; Set-Location {_DRIVE}\\x"',
        _LAX,
        "allow",
    ),
    (
        "PowerShell a single-quoted string holding a separator and a mover",
        "PowerShell",
        f"Write-Output 'a; Set-Location {_DRIVE}\\x'",
        _LAX,
        "allow",
    ),
    (
        "PowerShell a CRLF continuation inside an ordinary command",
        "PowerShell",
        "Get-ChildItem `\r\n  -Force\r\nGet-Location",
        _LAX,
        "allow",
    ),
    # heredocs and continuations with CRLF line endings
    (
        "a heredoc with CRLF line endings, then a cd",
        "Bash",
        "cat <<EOF\r\ncd /x\r\nEOF\r\ncd /y",
        _LAX,
        "move",
    ),
    (
        "a heredoc with CRLF line endings: the body naming cd is data",
        "Bash",
        "cat <<EOF\r\ncd /x\r\nEOF\r\n",
        _LAX,
        "allow",
    ),
    (
        "a CRLF continuation inside an ordinary command",
        "Bash",
        "ls \\\r\n  -la\r\ngit status",
        _LAX,
        "allow",
    ),
    # what the shell itself does with two shapes that look like holes: both are right to allow
    (
        "an unquoted shift in let is a heredoc to the shell too",
        "Bash",
        "let x=1<<2\ncd /x",
        _LAX,
        "allow",
    ),
    (
        "command takes FOO=1 for a command name, not an assignment",
        "Bash",
        "command FOO=1 ls",
        _LAX,
        "allow",
    ),
    # a backtick target, and shadows in their other spellings
    ("cd with a backtick target", "Bash", "cd `pwd`", _LAX, "move"),
    (
        "alias with -- before the name",
        "Bash",
        "alias -- cd=true; ls",
        _LAX,
        "shadow",
    ),
    (
        "PowerShell Function with a capital F",
        "PowerShell",
        "Function cd { }; ls",
        _LAX,
        "shadow",
    ),
    (
        "PowerShell a function named CD",
        "PowerShell",
        "function CD { }; ls",
        _LAX,
        "shadow",
    ),
    (
        "a Bash function named CD is not cd",
        "Bash",
        "function CD { :; }; ls",
        _LAX,
        "allow",
    ),
    # `--` ends the options: what follows is the folder, even when it starts with a dash
    (
        "cd -- with a dash-led relative folder",
        "Bash",
        "cd -- -x",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "cd -- with a lone dash is the previous directory",
        "Bash",
        "cd -- -",
        _LAX,
        "move",
    ),
    ("cd -- with no folder goes home", "Bash", "cd --", _LAX, "move"),
    # a hash is a comment only at the start of a word: after `)` of a substitution it is not one
    (
        "a hash glued after a command substitution is not a comment",
        "Bash",
        "echo $(true)#x; cd /x",
        _LAX,
        "move",
    ),
    (
        "a hash glued after an arithmetic expansion is not a comment",
        "Bash",
        "echo $((1))#x; cd /x",
        _LAX,
        "move",
    ),
    (
        "a hash glued after a process substitution is not a comment",
        "Bash",
        "echo <(true)#x; cd /x",
        _LAX,
        "move",
    ),
    (
        "a hash after a closed substitution and a space is a comment",
        "Bash",
        "echo $(true) #x; cd /x",
        _LAX,
        "allow",
    ),
]

# ------------------------------------------------- ordinary work the hook must never fire on

_ORDINARY: list[Row] = [
    ("git status", "Bash", "git --no-optional-locks status --porcelain", _LAX, "allow"),
    ("git diff", "Bash", "git --no-optional-locks diff HEAD --stat", _LAX, "allow"),
    (
        "uv run pytest",
        "Bash",
        'uv run --no-project --python ">=3.11" --with pytest python -B -m pytest x -q',
        _LAX,
        "allow",
    ),
    ("grep -c -F", "Bash", 'grep -c -F "x" file', _LAX, "allow"),
    ("tr with octal", "Bash", "tr -cd '\\010' < file | wc -c", _LAX, "allow"),
    ("bash a script", "Bash", "bash scripts/run.sh", _LAX, "allow"),
    ("venv ruff", "Bash", ".venv/Scripts/ruff.exe check f.py", _LAX, "allow"),
    ("diff to a file", "Bash", "diff -U0 a b > out", _LAX, "allow"),
    ("printf", "Bash", "printf '%s\\n' x", _LAX, "allow"),
    ("a for loop without cd", "Bash", "for f in a b; do echo $f; done", _LAX, "allow"),
    ("a while read loop", "Bash", "while read l; do echo $l; done < f", _LAX, "allow"),
    ("a redirect with a descriptor", "Bash", "ls nope 2>&1 | head", _LAX, "allow"),
    (
        "a case statement without cd",
        "Bash",
        "case $x in a) echo a;; esac",
        _LAX,
        "allow",
    ),
    ("find with -exec", "Bash", "find . -name '*.py' -exec wc -l {} +", _LAX, "allow"),
    ("a here-string", "Bash", 'grep x <<< "$v"', _LAX, "allow"),
    ("a heredoc to a file", "Bash", "cat > f <<'EOF'\nline\nEOF\nls", _LAX, "allow"),
    (
        "a quoted path with spaces as an argument",
        "Bash",
        'ls "/some dir/x"',
        _LAX,
        "allow",
    ),
    (
        "PowerShell guard status",
        "PowerShell",
        '& "$env:USERPROFILE\\tools\\status.ps1"',
        _LAX,
        "allow",
    ),
    (
        "PowerShell Get-FileHash",
        "PowerShell",
        "Get-FileHash -Algorithm SHA256 -LiteralPath x",
        _LAX,
        "allow",
    ),
    ("PowerShell Get-ChildItem", "PowerShell", "Get-ChildItem", _LAX, "allow"),
    (
        "PowerShell a pipeline",
        "PowerShell",
        "Get-ChildItem | Where-Object { $_.Length -gt 1 }",
        _LAX,
        "allow",
    ),
    (
        "PowerShell a foreach over a list",
        "PowerShell",
        "foreach ($f in Get-ChildItem) { $f.Name }",
        _LAX,
        "allow",
    ),
]

# ------------------------------- refused shapes that stand behind something else, and their neighbours

_BEHIND: list[Row] = [
    # an assignment behind a comment or behind a statement that does nothing
    ("an assignment after a comment line", "Bash", "# note\nFOO=1 cmd", _LAX, "assign"),
    (
        "an assignment after two comment lines and an empty one",
        "Bash",
        "# note\n\n  # more\nFOO=1 cmd",
        _LAX,
        "assign",
    ),
    ("an assignment after true;", "Bash", "true; FOO=1 cmd", _LAX, "assign"),
    ("an assignment after :;", "Bash", ":; FOO=1 cmd", _LAX, "assign"),
    ("an assignment after true &&", "Bash", "true && FOO=1 cmd", _LAX, "assign"),
    (
        "an assignment after a colon with a comment",
        "Bash",
        ": # note\nFOO=1 cmd",
        _LAX,
        "assign",
    ),
    (
        "an export after a comment line",
        "Bash",
        "# note\nexport A=1; make",
        _LAX,
        "assign",
    ),
    (
        "PowerShell an environment assignment after a comment line",
        "PowerShell",
        "# note\n$env:X = 1; ls",
        _LAX,
        "assign",
    ),
    (
        "PowerShell an environment assignment after a block comment",
        "PowerShell",
        "<# note\nmore #> $env:X = 1; ls",
        _LAX,
        "assign",
    ),
    (
        "PowerShell a variable after a comment line, with the option",
        "PowerShell",
        "# note\n$x = 1; ls",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "PowerShell a variable after a comment line, without the option",
        "PowerShell",
        "# note\n$x = 1; ls",
        _LAX,
        "allowed:ps-local-variable",
    ),
    ("a comment that holds an assignment", "Bash", "# FOO=1 cmd\nls", _LAX, "allow"),
    ("nothing but a comment", "Bash", "# FOO=1", _LAX, "allow"),
    ("true before a plain command", "Bash", "true; ls", _LAX, "allow"),
    ("an assignment as an argument of true", "Bash", "true FOO=1", _LAX, "allow"),
    ("a default given with a colon", "Bash", ': "${X:=1}"; ls', _LAX, "allow"),
    ("an assignment that never runs", "Bash", "true || FOO=1 cmd", _LAX, "allow"),
    ("a word that opens with true", "Bash", "true-up; FOO=1 cmd", _LAX, "allow"),
    (
        "an assignment after a comment and a command",
        "Bash",
        "# note\nls && FOO=1 cmd",
        _LAX,
        "allowed:later-assignment",
    ),
    # a move in the string that eval or Invoke-Expression runs here
    ("eval of a move", "Bash", 'eval "cd /x"', _LAX, "move"),
    ("eval of a move and a command", "Bash", "eval 'cd /x && ls'", _LAX, "move"),
    ("eval of a later move", "Bash", 'eval "ls; cd /x"', _LAX, "move"),
    ("eval of a move given as words", "Bash", "eval cd /x", _LAX, "move"),
    ("builtin eval of a move", "Bash", "ls; builtin eval 'cd /x'", _LAX, "move"),
    ("eval of an eval of a move", "Bash", "eval \"eval 'cd /x'\"", _LAX, "move"),
    ("eval of a shadow", "Bash", "eval 'cd() { :; }'", _LAX, "shadow"),
    ("eval of a relative move", "Bash", "eval 'cd b'", _LAX, "allowed:relative-cd"),
    (
        "eval of a relative move, with the option",
        "Bash",
        "eval 'cd b'",
        _RELATIVE_CD,
        "move",
    ),
    (
        "Invoke-Expression of a move",
        "PowerShell",
        f"Invoke-Expression 'Set-Location {_DRIVE}\\x'",
        _LAX,
        "move",
    ),
    ("iex of a move", "PowerShell", f'iex "Set-Location {_DRIVE}\\x"', _LAX, "move"),
    (
        "Invoke-Expression of a move behind its parameter",
        "PowerShell",
        f"ls; Invoke-Expression -Command 'cd {_DRIVE}\\x'",
        _LAX,
        "move",
    ),
    (
        "a move piped into iex",
        "PowerShell",
        f"'Set-Location {_DRIVE}\\x' | iex",
        _LAX,
        "move",
    ),
    ("eval of an agent's output", "Bash", 'eval "$(ssh-agent -s)"', _LAX, "allow"),
    ("eval of a text about cd", "Bash", "eval \"echo 'cd /x'\"", _LAX, "allow"),
    (
        "eval of a move in a subshell",
        "Bash",
        "eval '(cd /x && ls)'",
        _LAX,
        "allowed:subshell-cd",
    ),
    (
        "eval of a move, itself in a subshell",
        "Bash",
        "(eval 'cd /x' && ls)",
        _LAX,
        "allowed:subshell-cd",
    ),
    ("eval of cd .", "Bash", "eval 'cd .'", _LAX, "allowed:cd-dot"),
    ("a message that names an eval", "Bash", "echo 'eval cd /x'", _LAX, "allow"),
    (
        "iex of a text about cd",
        "PowerShell",
        f"iex \"Write-Output 'cd {_DRIVE}\\x'\"",
        _LAX,
        "allow",
    ),
    (
        "iex of a script file's text",
        "PowerShell",
        "iex (Get-Content x.ps1 -Raw)",
        _LAX,
        "allow",
    ),
    ("iex of a download", "PowerShell", "irm https://x.test/i | iex", _LAX, "allow"),
    # a PowerShell mover whose target comes through the pipe
    (
        "a folder piped into Set-Location",
        "PowerShell",
        f"'{_DRIVE}\\x' | Set-Location",
        _LAX,
        "move",
    ),
    ("a folder piped into cd", "PowerShell", f'"{_DRIVE}\\x" | cd', _LAX, "move"),
    (
        "a folder piped into Push-Location over two lines",
        "PowerShell",
        f"'{_DRIVE}\\x' |\n  Push-Location -PassThru",
        _LAX,
        "move",
    ),
    (
        "a mover fed by a PowerShell pipeline",
        "PowerShell",
        "Get-Item .ai | Set-Location",
        _LAX,
        "move",
    ),
    (
        "a mover fed by a block",
        "PowerShell",
        "Get-ChildItem | Where-Object { $_.Name -eq 'x' } | Set-Location",
        _LAX,
        "move",
    ),
    (
        "a relative folder piped into Set-Location",
        "PowerShell",
        "'backend' | Set-Location",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "a relative folder piped into Set-Location, with the option",
        "PowerShell",
        "'backend' | Set-Location",
        _SET_LOCATION,
        "move",
    ),
    ("a dot piped into Set-Location", "PowerShell", "'.' | sl", _LAX, "allowed:cd-dot"),
    (
        "a mover that feeds a pipe and names nothing",
        "PowerShell",
        "Set-Location | Out-Null",
        _LAX,
        "allowed:ps-bare-set-location",
    ),
    (
        "a bare mover after a pipeline has ended",
        "PowerShell",
        "'x' | Write-Output; Set-Location",
        _LAX,
        "allowed:ps-bare-set-location",
    ),
    (
        "Get-Location in a pipe",
        "PowerShell",
        "Get-Location | select Path",
        _LAX,
        "allow",
    ),
]

# ----------------------------------------------------- shapes the hook does not cover, pinned

_LIMITS: list[Row] = [
    (
        "eval of what a command prints",
        "Bash",
        "eval \"$(printf 'cd /x')\"",
        _LAX,
        "allowed:eval-string",
    ),
    (
        "iex of a string held in a variable",
        "PowerShell",
        "iex $move",
        _LAX,
        "allowed:eval-string",
    ),
    (
        "a move four strings deep",
        "Bash",
        "eval ! eval ! eval ! eval cd /x",
        _LAX,
        "allowed:eval-string",
    ),
    ("a sourced script", "Bash", "source ./moves.sh", _LAX, "allowed:sourced-script"),
    ("a dot-sourced script", "Bash", ". ./moves.sh", _LAX, "allowed:sourced-script"),
    (
        "a mover command held in a variable",
        "Bash",
        'ls; "$c" /x',
        _LAX,
        "allowed:variable-held-command",
    ),
    ("popd", "Bash", "popd", _LAX, "allowed:other-mover-spelling"),
    (
        "Pop-Location",
        "PowerShell",
        "Pop-Location",
        _LAX,
        "allowed:other-mover-spelling",
    ),
    (
        "a PowerShell alias of Set-Location",
        "PowerShell",
        f"Set-Alias go Set-Location; go {_DRIVE}\\x",
        _LAX,
        "allowed:other-mover-spelling",
    ),
    (
        "Start-Job runs another process but is judged as a block",
        "PowerShell",
        f"Start-Job {{ cd {_DRIVE}\\x }}",
        _LAX,
        "refused:ps-job-block",
    ),
    # spellings of a mover or of its parameter that the hook does not read
    (
        "PowerShell cd glued to a backslash",
        "PowerShell",
        "cd\\",
        _LAX,
        "allowed:other-mover-spelling",
    ),
    (
        "PowerShell cd glued to two dots",
        "PowerShell",
        "cd..",
        _LAX,
        "allowed:other-mover-spelling",
    ),
    (
        "PowerShell a backtick before an escape letter breaks the name, and the call is refused",
        "PowerShell",
        f"Set-Loc`ation {_DRIVE}\\x",
        _LAX,
        "refused:ps-escape-letter-in-name",
    ),
    (
        "PowerShell an abbreviated parameter bound to its value by a colon",
        "PowerShell",
        f"Set-Location -Pat:{_DRIVE}\\x",
        _LAX,
        "allowed:other-mover-spelling",
    ),
    (
        "PowerShell a function named with a scope prefix",
        "PowerShell",
        "function global:cd { }; ls",
        _LAX,
        "allowed:other-mover-spelling",
    ),
    (
        "PowerShell a function that redefines Set-Location",
        "PowerShell",
        "function Set-Location { }; ls",
        _LAX,
        "allowed:other-mover-spelling",
    ),
    # a target quoted in the ANSI-C style, written with an escape sequence
    (
        "an ANSI-C target that writes its slash as a hex escape",
        "Bash",
        "cd $'\\x2fx'",
        _LAX,
        "allowed:ansi-c-target",
    ),
    (
        "an ANSI-C target that writes its slash as an octal escape",
        "Bash",
        "cd $'\\057x'",
        _LAX,
        "allowed:ansi-c-target",
    ),
    # a shift in the legacy arithmetic expansion reads as the start of a heredoc
    (
        "a legacy arithmetic expansion with a shift hides the next line",
        "Bash",
        "echo $[1<<2]\ncd /x",
        _LAX,
        "allowed:non-heredoc-shift",
    ),
    # an assignment that is the real first word of the command but not the first word of the text
    (
        "an assignment after a colon with a word of its own",
        "Bash",
        ": note; FOO=1 cmd",
        _LAX,
        "allowed:unread-leading-assignment",
    ),
    (
        "an assignment after time",
        "Bash",
        "time FOO=1 ls",
        _LAX,
        "allowed:unread-leading-assignment",
    ),
    (
        "an assignment after sudo",
        "Bash",
        "sudo FOO=1 ls",
        _LAX,
        "allowed:unread-leading-assignment",
    ),
    (
        "env -S with an assignment inside its string",
        "Bash",
        "env -S 'F=1 cmd'",
        _LAX,
        "allowed:unread-leading-assignment",
    ),
    (
        "PowerShell an assignment in parentheses",
        "PowerShell",
        "($env:X = 1); ls",
        _LAX,
        "allowed:unread-leading-assignment",
    ),
    (
        "PowerShell Set-Item on the Env provider",
        "PowerShell",
        "Set-Item Env:X 1",
        _LAX,
        "allowed:unread-leading-assignment",
    ),
    # a disguise reached through a path, command, builtin or a backslash is not read as one
    (
        "env called by its path then an assignment",
        "Bash",
        "/usr/bin/env X=1 cmd",
        _LAX,
        "allowed:wrapped-disguise",
    ),
    (
        "command env then an assignment",
        "Bash",
        "command env X=1 cmd",
        _LAX,
        "allowed:wrapped-disguise",
    ),
    (
        "command export then an assignment",
        "Bash",
        "command export A=1; make",
        _LAX,
        "allowed:wrapped-disguise",
    ),
    (
        "builtin export then an assignment",
        "Bash",
        "builtin export A=1; make",
        _LAX,
        "allowed:wrapped-disguise",
    ),
    (
        "a backslash before export then an assignment",
        "Bash",
        "\\export A=1; make",
        _LAX,
        "allowed:wrapped-disguise",
    ),
    (
        "command declare -x then an assignment",
        "Bash",
        "command declare -x A=1; make",
        _LAX,
        "allowed:wrapped-disguise",
    ),
    # a PowerShell mover that is not the first word of its statement
    (
        "PowerShell a mover after an assignment to $null",
        "PowerShell",
        f"$null = Set-Location {_DRIVE}\\x",
        _LAX,
        "allowed:ps-mover-not-first-word",
    ),
    (
        "PowerShell a mover inside a cast to void",
        "PowerShell",
        f"[void](Set-Location {_DRIVE}\\x)",
        _LAX,
        "allowed:ps-mover-not-first-word",
    ),
    (
        "PowerShell a mover as the parenthesised argument of another command",
        "PowerShell",
        f"Write-Output (Set-Location {_DRIVE}\\x)",
        _LAX,
        "allowed:ps-mover-not-first-word",
    ),
    (
        "PowerShell a mover as the condition of an if",
        "PowerShell",
        f"if (Set-Location {_DRIVE}\\x) {{ ls }}",
        _LAX,
        "allowed:ps-mover-not-first-word",
    ),
    # a backslash or a backtick before a newline is removed before the text is read
    (
        "a comment that ends in a backslash",
        "Bash",
        "# note \\\ncd /x",
        _LAX,
        "allowed:continuation-context",
    ),
    (
        "an escaped backslash before a newline",
        "Bash",
        "echo a \\\\\ncd /x",
        _LAX,
        "allowed:continuation-context",
    ),
    (
        "PowerShell a comment that ends in a backtick",
        "PowerShell",
        f"# note `\nSet-Location {_DRIVE}\\x",
        _LAX,
        "allowed:continuation-context",
    ),
    (
        "PowerShell a doubled backtick before a newline",
        "PowerShell",
        f"Write-Output a ``\nSet-Location {_DRIVE}\\x",
        _LAX,
        "allowed:continuation-context",
    ),
    # a hash glued after the `)` that closes a subshell is a comment to the shell
    (
        "a hash glued after the closing parenthesis of a subshell",
        "Bash",
        "(true)#x; cd /x",
        _LAX,
        "refused:glued-hash-after-paren",
    ),
    (
        "a hash glued after a stray closing parenthesis",
        "Bash",
        "echo a)#x; cd /x",
        _LAX,
        "refused:glued-hash-after-paren",
    ),
]

# --------------------------------------------------------------------- the options, on and off

_OPTION_ROWS: list[Row] = [
    (
        "no options: a relative cd is allowed",
        "Bash",
        "cd backend && ls",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "deny_relative_cd denies a relative cd",
        "Bash",
        "cd backend && ls",
        _RELATIVE_CD,
        "move",
    ),
    ("deny_relative_cd denies cd ..", "Bash", "cd .. && ls", _RELATIVE_CD, "move"),
    (
        "deny_relative_cd denies a later relative cd",
        "Bash",
        "ls && cd backend",
        _RELATIVE_CD,
        "move",
    ),
    (
        "deny_relative_cd denies pushd with a relative target",
        "Bash",
        "pushd backend",
        _RELATIVE_CD,
        "move",
    ),
    (
        "deny_relative_cd denies a PowerShell cd",
        "PowerShell",
        "cd backend; ls",
        _RELATIVE_CD,
        "move",
    ),
    (
        "deny_relative_cd leaves cd . alone",
        "Bash",
        "cd . && ls",
        _RELATIVE_CD,
        "allowed:cd-dot",
    ),
    (
        "deny_relative_cd still allows a subshell",
        "Bash",
        "(cd backend && ls)",
        _RELATIVE_CD,
        "allowed:subshell-cd",
    ),
    (
        "deny_relative_cd does not cover the Set-Location spelling",
        "PowerShell",
        "Set-Location backend",
        _RELATIVE_CD,
        "allowed:relative-cd",
    ),
    (
        "no options: a relative Set-Location is allowed",
        "PowerShell",
        "Set-Location backend",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "deny_set_location denies a relative Set-Location",
        "PowerShell",
        "Set-Location backend",
        _SET_LOCATION,
        "move",
    ),
    ("deny_set_location denies sl ..", "PowerShell", "sl ..", _SET_LOCATION, "move"),
    (
        "deny_set_location denies Push-Location",
        "PowerShell",
        "Push-Location backend",
        _SET_LOCATION,
        "move",
    ),
    (
        "deny_set_location denies -Path with a relative value",
        "PowerShell",
        "Set-Location -Path backend",
        _SET_LOCATION,
        "move",
    ),
    (
        "deny_set_location leaves a bare Set-Location alone",
        "PowerShell",
        "Set-Location",
        _SET_LOCATION,
        "allowed:ps-bare-set-location",
    ),
    (
        "deny_set_location does not cover the cd spelling",
        "PowerShell",
        "cd backend",
        _SET_LOCATION,
        "allowed:relative-cd",
    ),
    (
        "deny_set_location does not touch a Bash cd",
        "Bash",
        "cd backend && ls",
        _SET_LOCATION,
        "allowed:relative-cd",
    ),
    (
        "no options: a PowerShell local variable is allowed",
        "PowerShell",
        "$x = 1; ls",
        _LAX,
        "allowed:ps-local-variable",
    ),
    (
        "deny_powershell_assignment denies $x = 1",
        "PowerShell",
        "$x = 1; ls",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies $x=1",
        "PowerShell",
        "$x=1",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies a preference variable",
        "PowerShell",
        "$ErrorActionPreference = 'Stop'",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies $x += 1",
        "PowerShell",
        "$x += 1; $x",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies a scoped variable",
        "PowerShell",
        "$script:x = 1",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies a typed variable",
        "PowerShell",
        "[int]$x = 1",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment leaves a comparison alone",
        "PowerShell",
        "$a -eq 1",
        _PS_ASSIGN,
        "allow",
    ),
    (
        "deny_powershell_assignment leaves member access alone",
        "PowerShell",
        "$x.Length",
        _PS_ASSIGN,
        "allow",
    ),
    (
        "deny_powershell_assignment leaves a later assignment alone",
        "PowerShell",
        "ls; $x = 1",
        _PS_ASSIGN,
        "allowed:later-assignment",
    ),
    (
        "deny_powershell_assignment does not touch Bash",
        "Bash",
        "ls",
        _PS_ASSIGN,
        "allow",
    ),
    (
        "deny_powershell_assignment denies a Script-scoped variable in capitals",
        "PowerShell",
        "$Script:x = 1",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies a Global-scoped variable in capitals",
        "PowerShell",
        "$GLOBAL:y = 2",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies a Local-scoped variable",
        "PowerShell",
        "$local:z = 3",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies a Private-scoped variable",
        "PowerShell",
        "$private:w = 4",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment denies a Using-scoped variable",
        "PowerShell",
        "$using:u = 5",
        _PS_ASSIGN,
        "assign",
    ),
    (
        "deny_powershell_assignment does not read a multiple assignment",
        "PowerShell",
        "$a, $b = 1, 2",
        _PS_ASSIGN,
        "allowed:ps-local-variable",
    ),
    (
        "deny_powershell_assignment does not read Set-Variable",
        "PowerShell",
        "Set-Variable x 1",
        _PS_ASSIGN,
        "allowed:ps-local-variable",
    ),
    (
        "deny_powershell_assignment does not read New-Variable",
        "PowerShell",
        "New-Variable x 1",
        _PS_ASSIGN,
        "allowed:ps-local-variable",
    ),
    (
        "deny_relative_cd leaves cd ./ alone",
        "Bash",
        "cd ./ && ls",
        _RELATIVE_CD,
        "allowed:cd-dot",
    ),
    (
        "deny_relative_cd denies a dash-led relative folder after --",
        "Bash",
        "cd -- -x",
        _RELATIVE_CD,
        "move",
    ),
    (
        "enabled false: nothing is judged",
        "Bash",
        "cd /x && FOO=bar ls",
        _OFF,
        "allow",
    ),
]

# --------------------------------------------------- the strict project and the allowed forms

_STRICT_ROWS: list[Row] = [
    (
        "strict: the relative spelling of the one form",
        "Bash",
        "cd app-dir && build-tool test",
        _STRICT,
        "allow",
    ),
    (
        "strict: a trailing slash",
        "Bash",
        "cd app-dir/ && build-tool test",
        _STRICT,
        "allow",
    ),
    (
        "strict: a quoted folder",
        "Bash",
        'cd "app-dir" && build-tool test',
        _STRICT,
        "allow",
    ),
    (
        "strict: the absolute spelling",
        "Bash",
        "cd {root}/app-dir && build-tool test",
        _STRICT,
        "allow",
    ),
    (
        "strict: the absolute spelling with a trailing slash",
        "Bash",
        "cd {root}/app-dir/ && build-tool test",
        _STRICT,
        "allow",
    ),
    (
        "strict: the absolute spelling, quoted, with backslashes",
        "Bash",
        'cd "{root_backslash}\\app-dir" && build-tool test',
        _STRICT,
        "allow",
    ),
    (
        "strict: the absolute spelling with the drive letter in the other case",
        "Bash",
        "cd {root_drive_flipped}/app-dir && build-tool test",
        _STRICT,
        "allow",
    ),
    (
        "strict: the word followed by a pipe",
        "Bash",
        "cd app-dir && build-tool test | tail -5",
        _STRICT,
        "allow",
    ),
    (
        "strict: a later plain statement is judged on its own",
        "Bash",
        "cd app-dir && build-tool test\nls",
        _STRICT,
        "allow",
    ),
    (
        "strict: a later plain statement after &&",
        "Bash",
        "cd app-dir && build-tool test && echo done",
        _STRICT,
        "allow",
    ),
    (
        "strict: a third spelling, ./",
        "Bash",
        "cd ./app-dir && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a .. spelling of the folder",
        "Bash",
        "cd app-dir/../app-dir && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a .. spelling of the absolute folder",
        "Bash",
        "cd {root}/app-dir/../app-dir && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a .. spelling that reaches the folder from a sibling",
        "Bash",
        "cd {root}/other/../app-dir && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a different command word",
        "Bash",
        "cd app-dir && other-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a different folder",
        "Bash",
        "cd other-dir && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a folder that only starts with the name",
        "Bash",
        "cd {root}/app-dir-two && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a subfolder of the folder",
        "Bash",
        "cd app-dir/sub && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: the folder name in another case",
        "Bash",
        "cd APP-DIR && build-tool test",
        _STRICT,
        "move",
    ),
    ("strict: the form without its command", "Bash", "cd app-dir", _STRICT, "move"),
    (
        "strict: an extra word after the folder",
        "Bash",
        "cd app-dir extra && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a semicolon instead of &&",
        "Bash",
        "cd app-dir; build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: || instead of &&",
        "Bash",
        "cd app-dir || build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a trailing cd after a semicolon",
        "Bash",
        "cd app-dir && build-tool test; cd /x",
        _STRICT,
        "move",
    ),
    (
        "strict: a trailing cd after &&",
        "Bash",
        "cd app-dir && build-tool test && cd /x",
        _STRICT,
        "move",
    ),
    (
        "strict: a trailing relative cd on the next line",
        "Bash",
        "cd app-dir && build-tool test\ncd other-dir",
        _STRICT,
        "move",
    ),
    (
        "strict: the form after another statement",
        "Bash",
        "ls && cd app-dir && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: the form inside a brace group",
        "Bash",
        "{ cd app-dir && build-tool test; }",
        _STRICT,
        "move",
    ),
    (
        "strict: the form in the PowerShell tool",
        "PowerShell",
        "cd app-dir; build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: Set-Location in the PowerShell tool",
        "PowerShell",
        "Set-Location app-dir",
        _STRICT,
        "move",
    ),
    ("strict: sl in the PowerShell tool", "PowerShell", "sl app-dir", _STRICT, "move"),
    (
        "strict: an absolute cd with the allowed command",
        "Bash",
        "cd /x && build-tool test",
        _STRICT,
        "move",
    ),
    (
        "strict: a leading assignment",
        "Bash",
        "FOO=bar build-tool test",
        _STRICT,
        "assign",
    ),
    (
        "strict: a PowerShell variable assignment",
        "PowerShell",
        "$x = 1; ls",
        _STRICT,
        "assign",
    ),
    (
        "strict: a PowerShell env assignment",
        "PowerShell",
        "$env:X = 1; ls",
        _STRICT,
        "assign",
    ),
    ("strict: a shadow", "Bash", "cd() { :; }; build-tool test", _STRICT, "shadow"),
    ("strict: an ordinary command", "Bash", "build-tool test", _STRICT, "allow"),
    (
        "strict: git -C with the folder",
        "Bash",
        "git -C app-dir status",
        _STRICT,
        "allow",
    ),
    (
        "a PowerShell form: allowed in the PowerShell tool",
        "PowerShell",
        "cd app-dir && build-tool test",
        _POWERSHELL_FORM,
        "allow",
    ),
    (
        "a PowerShell form: not in the Bash tool",
        "Bash",
        "cd app-dir && build-tool test",
        _POWERSHELL_FORM,
        "move",
    ),
    (
        "two forms: the first folder and its word",
        "Bash",
        "cd app-dir && build-tool test",
        _TWO_FORMS,
        "allow",
    ),
    (
        "two forms: the second folder and its first word",
        "Bash",
        "cd lib-dir && lint-tool x",
        _TWO_FORMS,
        "allow",
    ),
    (
        "two forms: the second folder and its second word",
        "Bash",
        "cd lib-dir && build-tool x",
        _TWO_FORMS,
        "allow",
    ),
    (
        "two forms: the first folder with the second folder's word",
        "Bash",
        "cd app-dir && lint-tool x",
        _TWO_FORMS,
        "move",
    ),
    (
        "strict: a command word that only starts with the listed one",
        "Bash",
        "cd app-dir && build-tool-other test",
        _STRICT,
        "move",
    ),
    (
        "a PowerShell form: CD in capitals is the same command",
        "PowerShell",
        "CD app-dir && build-tool test",
        _POWERSHELL_FORM,
        "allow",
    ),
    (
        "lax: the relative spelling is allowed without any form",
        "Bash",
        "cd app-dir && build-tool test",
        _LAX,
        "allowed:relative-cd",
    ),
    (
        "lax: the absolute spelling is denied",
        "Bash",
        "cd {root}/app-dir && build-tool test",
        _LAX,
        "move",
    ),
]

# ----------------------------------------------------- a file the hook cannot use: allow and warn

_UNUSABLE_ROWS: list[Row] = [
    ("unusable file: not JSON", "Bash", "cd /x && ls", "unusable: not JSON", "warn"),
    (
        "unusable file: an unknown key",
        "Bash",
        "cd /x && ls",
        "unusable: unknown key",
        "warn",
    ),
    (
        "unusable file: a wrong type",
        "Bash",
        "cd /x && ls",
        "unusable: wrong type",
        "warn",
    ),
    (
        "unusable file: a form without then",
        "Bash",
        "cd /x && ls",
        "unusable: form without then",
        "warn",
    ),
    (
        "unusable file: an assignment is allowed too",
        "Bash",
        "FOO=bar ls",
        "unusable: not JSON",
        "warn",
    ),
    (
        "unusable file: a plain command still warns",
        "Bash",
        "ls",
        "unusable: not JSON",
        "warn",
    ),
]

_ALL_ROWS: list[Row] = (
    _CONTROLS
    + _PROBE
    + _FOUND
    + _ORDINARY
    + _BEHIND
    + _LIMITS
    + _OPTION_ROWS
    + _STRICT_ROWS
    + _UNUSABLE_ROWS
)


# ------------------------------------------------------------------------------- the machinery


@cache
def _hook() -> ModuleType:
    """The hook, loaded once from its file (it is a script, not a package)."""
    assert _HOOK.is_file(), f"the hook script does not exist: {_HOOK}"
    spec = importlib.util.spec_from_file_location("gate_shell_prefix", _HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _real_decide(raw: bytes, environ: Mapping[str, str]) -> str:
    return cast(str, _hook().decide(raw, environ))


def _payload(
    tool: str, command: str, cwd: Path | None = None, *, escaped: bool = False
) -> bytes:
    """The PreToolUse payload as UTF-8 bytes; `escaped` writes non-ASCII as \\u escapes instead."""
    body: dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": {"command": command},
    }
    if cwd is not None:
        body["cwd"] = str(cwd)
    return json.dumps(body, ensure_ascii=escaped).encode("utf-8")


def _write_config(project: Path, text: str | bytes | None) -> Path:
    target = project / _CONFIG_RELATIVE
    if text is None:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8") if isinstance(text, str) else text
    target.write_bytes(data)
    return target


def _family(out: str) -> str:
    """Name what the hook said: allow (nothing), warn (a message only) or a denial family."""
    if not out:
        return "allow"
    reply = cast(dict[str, Any], json.loads(out))
    if "hookSpecificOutput" not in reply:
        assert set(reply) == {"systemMessage"}, f"an unexpected reply: {reply}"
        return "warn"
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert inner["permissionDecision"] == "deny", inner
    reason = str(inner["permissionDecisionReason"])
    for opening, family in _OPENINGS:
        if reason.startswith(opening):
            return family
    raise AssertionError(f"a denial with an unknown opening: {reason[:80]!r}")


def _reason(out: str) -> str:
    reply = cast(dict[str, Any], json.loads(out))
    return str(reply["hookSpecificOutput"]["permissionDecisionReason"])


def _flip_drive_case(path: str) -> str:
    if len(path) > 1 and path[1] == ":":
        return path[0].swapcase() + path[1:]
    return path


def _fill(command: str, project: Path) -> str:
    """The row's command with the project root written in the spellings the strict rows use."""
    root = str(project)
    return (
        command.replace("{root_backslash}", root.replace("/", "\\"))
        .replace("{root_drive_flipped}", _flip_drive_case(project.as_posix()))
        .replace("{root}", project.as_posix())
    )


def _expected(decision: str) -> str:
    """The verdict a row's decision requires: an `allowed:` row allows, a `refused:` row is a move."""
    kind = decision.partition(":")[0]
    if kind == "allowed":
        return "allow"
    if kind == "refused":
        return "move"
    return kind


class _Projects:
    """One project folder per configuration name, each holding that configuration's file."""

    def __init__(self, base: Path) -> None:
        self.paths: dict[str, Path] = {}
        for index, (name, text) in enumerate(_CONFIGS.items()):
            project = base / f"p{index}"
            project.mkdir()
            _write_config(project, text)
            self.paths[name] = project


@pytest.fixture(scope="module")
def projects(tmp_path_factory: pytest.TempPathFactory) -> _Projects:
    return _Projects(tmp_path_factory.mktemp("proj"))


def _verdict(decide: Decide, row: Row, projects: _Projects) -> str:
    _name, tool, command, config, _decision = row
    project = projects.paths[config]
    out = decide(
        _payload(tool, _fill(command, project), project),
        {"CLAUDE_PROJECT_DIR": str(project)},
    )
    return _family(out)


def _failures(decide: Decide, projects: _Projects) -> list[str]:
    """The names of the rows `decide` gets wrong."""
    return [
        row[0]
        for row in _ALL_ROWS
        if _verdict(decide, row, projects) != _expected(row[4])
    ]


# ------------------------------------------------------------------------------- the table


@pytest.mark.parametrize("row", _ALL_ROWS, ids=[row[0] for row in _ALL_ROWS])
def test_the_hook_decides_each_shape(row: Row, projects: _Projects) -> None:
    got = _verdict(_real_decide, row, projects)
    want = _expected(row[4])
    assert got == want, f"{row[0]}: required {want}, got {got}\n{row[2]!r}"


def test_the_three_controls_come_first_and_discriminate(projects: _Projects) -> None:
    assert [row[0] for row in _ALL_ROWS[:3]] == [row[0] for row in _CONTROLS]
    deny, allow, default = _CONTROLS
    assert _verdict(_real_decide, deny, projects) == "move"
    assert _verdict(_real_decide, allow, projects) == "allow"
    assert _verdict(_real_decide, default, projects) == "allow"
    assert deny[2] == default[2], (
        "the default control must be the deny control's own command"
    )
    assert deny[3] != default[3]


def test_the_table_can_fail_both_ways(projects: _Projects) -> None:
    """A table that cannot fail has not been shown to work: run it against two wrong hooks."""

    def allow_everything(_raw: bytes, _environ: Mapping[str, str]) -> str:
        return ""

    def deny_everything(_raw: bytes, _environ: Mapping[str, str]) -> str:
        reply = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": _OPENINGS[0][0] + " (a stub)",
            }
        }
        return json.dumps(reply)

    by_name = {row[0]: row for row in _ALL_ROWS}
    missed = _failures(allow_everything, projects)
    assert missed, "a hook that allows everything passed the whole table"
    assert {by_name[name][4].partition(":")[0] for name in missed} >= {
        "move",
        "shadow",
        "assign",
        "warn",
    }
    assert not {
        name for name in missed if by_name[name][4].startswith(("allow", "allowed"))
    }
    overreached = _failures(deny_everything, projects)
    assert overreached, "a hook that denies everything passed the whole table"
    assert any(
        by_name[name][4] in ("allow", "warn") or by_name[name][4].startswith("allowed")
        for name in overreached
    )
    assert len(overreached) > len(_ALL_ROWS) // 4


def test_the_probe_table_holds_the_fifty_probed_shapes() -> None:
    names = [row[0] for row in _PROBE]
    assert len(_PROBE) == 50 and len(set(names)) == 50
    tally: dict[str, int] = {}
    for row in _PROBE:
        family = _expected(row[4])
        tally[family] = tally.get(family, 0) + 1
    # The original probe allowed 30 of the 50. The hook's decision moves 14 of those to a denial
    # (assignments and moves the first guard did not see), so 18 shapes are moves, 14 are
    # assignments, 2 are shadows and 16 stay allowed.
    assert tally == {"move": 18, "shadow": 2, "assign": 14, "allow": 16}


def test_every_row_name_is_unique() -> None:
    names = [row[0] for row in _ALL_ROWS]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert not duplicates, f"rows share a name: {duplicates}"


def test_every_configuration_a_row_names_exists() -> None:
    unknown = sorted({row[3] for row in _ALL_ROWS} - set(_CONFIGS))
    assert not unknown, f"rows name configurations that do not exist: {unknown}"
    unused = sorted(set(_CONFIGS) - {row[3] for row in _ALL_ROWS})
    assert not unused, f"configurations no row uses: {unused}"


def test_the_table_states_its_own_surface() -> None:
    """Both polarities in both tools, and every denial family, or the table is one-sided."""
    for tool in ("Bash", "PowerShell"):
        decisions = {_expected(row[4]) for row in _ALL_ROWS if row[1] == tool}
        assert {"allow", "move", "assign"} <= decisions, f"{tool}: {sorted(decisions)}"
    assert {"shadow", "warn"} <= {_expected(row[4]) for row in _ALL_ROWS}
    # the strict rows reach the absolute spelling, so the placeholder must be in use
    assert any("{root}" in row[2] for row in _STRICT_ROWS)


def test_the_table_states_its_size_in_numbers() -> None:
    """A table that can lose rows unseen has not said what it covers: every table's size, the total
    and the split by tool are asserted, so a deleted row is a visible change to this test."""
    sizes = {
        "controls": len(_CONTROLS),
        "probe": len(_PROBE),
        "found": len(_FOUND),
        "ordinary": len(_ORDINARY),
        "behind": len(_BEHIND),
        "limits": len(_LIMITS),
        "options": len(_OPTION_ROWS),
        "strict": len(_STRICT_ROWS),
        "unusable": len(_UNUSABLE_ROWS),
    }
    assert sizes == {
        "controls": 3,
        "probe": 50,
        "found": 257,
        "ordinary": 22,
        "behind": 52,
        "limits": 41,
        "options": 39,
        "strict": 48,
        "unusable": 6,
    }
    assert len(_ALL_ROWS) == sum(sizes.values()) == 518
    assert dict(Counter(row[1] for row in _ALL_ROWS)) == {
        "Bash": 334,
        "PowerShell": 184,
    }


# ----------------------------------------------------------- the limits and the hook's header


def _header() -> str:
    tree = ast.parse(_HOOK.read_text(encoding="utf-8"))
    header = ast.get_docstring(tree)
    assert header is not None, "the hook has no header"
    return header


def _header_ids(kind: str) -> set[str]:
    return set(re.findall(rf"^\s*{kind} ([a-z0-9-]+):", _header(), flags=re.MULTILINE))


def test_the_header_and_the_table_name_the_same_limits() -> None:
    """A limit with no written reason looks like a forgotten gap; one with no row looks like a promise."""
    counts: dict[str, int] = {}
    for kind, prefix in (("ALLOWED", "allowed:"), ("REFUSED", "refused:")):
        in_table = {
            row[4][len(prefix) :]
            for row in (*_ALL_ROWS, *_MISREAD_ROWS, *_COMMAND_ROWS, *_SKIP_ROWS)
            if row[4].startswith(prefix)
        }
        in_header = _header_ids(kind)
        assert in_table, f"the table has no {kind} rows"
        assert in_table == in_header, (
            f"{kind}: table-only {sorted(in_table - in_header)}, header-only {sorted(in_header - in_table)}"
        )
        counts[kind] = len(in_header)
    # In numbers too: a limit dropped from the header and from the table together is still a change here.
    assert counts == {"ALLOWED": 49, "REFUSED": 13}, counts


def test_the_header_names_the_switch_file_and_every_key() -> None:
    header = _header()
    assert ".ai/shell-prefix-hook.json" in header
    for key in cast(tuple[str, ...], _hook().CONFIG_KEYS):
        assert key in header, f"the header does not name the key {key!r}"
    assert cast(tuple[str, ...], _hook().CONFIG_KEYS) == (
        "enabled",
        "deny_relative_cd",
        "deny_set_location",
        "deny_powershell_assignment",
        "deny_misread_shell",
        _LOGIN_KEY,
        _INLINE_KEY,
        _SKIP_KEY,
        "allowed_forms",
        _PIPED_KEY,
    )


# The sentence about turning the switch on or off while other windows are open. What was recorded
# is one case in another consumer, with the delay not timed; for a plugin registration nothing is
# measured. So it must say that, and it must not state a delay as if it had been measured.
_SWITCH_SENTENCE_PHRASES = (
    "reached windows that were already open",
    "in one recorded case",
    "the delay was not timed",
    "unmeasured",
    "flip the switch when no peer session is mid-task",
)
_SWITCH_SENTENCE_FORBIDDEN = (
    "within about a minute",
    "binds windows that are already open",
)


def _switch_sentence_problems(text: str) -> list[str]:
    flat = " ".join(text.split())
    missing = [f"missing {p!r}" for p in _SWITCH_SENTENCE_PHRASES if p not in flat]
    claimed = [f"must not say {p!r}" for p in _SWITCH_SENTENCE_FORBIDDEN if p in flat]
    return missing + claimed


def test_the_switch_sentence_check_rejects_the_unqualified_claim() -> None:
    """The check is shown to fail: the sentence as first drafted breaks all six of its terms."""
    unqualified = (
        "A hook wired into a settings file binds windows that are already open, within "
        "about a minute, so flip the switch when no peer session is mid-task."
    )
    assert len(_switch_sentence_problems(unqualified)) == 6
    qualified = (
        "A hook wired into a settings file reached windows that were already open, on their "
        "next call, in one recorded case in another consumer: the delay was not timed, and "
        "for a plugin registration it is unmeasured. So flip the switch when no peer "
        "session is mid-task."
    )
    assert _switch_sentence_problems(qualified) == []


def test_the_header_states_what_it_follows_and_the_switch_sentence() -> None:
    header = _header()
    for phrase in (
        "CLAUDE_PLUGIN_ROOT",  # registered through a runtime path variable
        "fail-open",  # the registration, and the hook itself
        "JSON reply",  # decides by the reply, never by an exit code
        "bytes",  # reads stdin as bytes
        "script file",  # a remedy the denial texts name
        "read on every call",
    ):
        assert phrase in header, f"the header does not say {phrase!r}"
    assert not _switch_sentence_problems(header), _switch_sentence_problems(header)
    flat = " ".join(header.split())
    assert "python -P" in flat, (
        "the header must say that the launcher keeps the working directory off the import path"
    )
    for phrase in (
        "imports only the standard library",  # the launcher keeps a script's own folder off the path
        "/reload-plugins",  # what the plugin documentation says about an open window
        "not a boolean",  # `enabled` with any other value is an unusable file, not an off switch
    ):
        assert phrase in flat, f"the header does not say {phrase!r}"
    assert "needs a restart first" not in flat, (
        "the plugin documentation names a second way a registration reaches a window"
    )


def _readme_hooks_section() -> str:
    text = _README.read_text(encoding="utf-8")
    match = re.search(
        r"^## Hooks\s*$(.*?)(?=^## |\Z)", text, flags=re.MULTILINE | re.DOTALL
    )
    assert match is not None, "plugins/core/README.md has no 'Hooks' section"
    return match.group(1)


def test_the_readme_has_a_hooks_section_that_says_what_it_must() -> None:
    section = _readme_hooks_section()
    for phrase in (
        ".ai/shell-prefix-hook.json",
        "restart",
        "Codex",
    ):
        assert phrase in section, f"the Hooks section does not say {phrase!r}"
    assert not _switch_sentence_problems(section), _switch_sentence_problems(section)
    assert "python -P" in " ".join(section.split()), (
        "the Hooks section must say that the launcher keeps the working directory off the import path"
    )
    for key in cast(tuple[str, ...], _hook().CONFIG_KEYS):
        assert key in section, f"the Hooks section does not name the key {key!r}"
    for hook_name in ("gate_learnings_drain", "gate_shell_prefix"):
        assert hook_name in section, f"the Hooks section does not name {hook_name}"
    assert "off by default" in section


# What the Registration part of the README states about hosts, each checked against the document
# it comes from, so a sentence that the document contradicts cannot pass in silence again: the
# plugin documentation for an open window, the Codex plugin documentation for Codex, and the hooks
# reference for what a failing hook does.
_README_HOST_PHRASES = (
    "/reload-plugins",  # loads a change in a session that is already open
    "keeps the versions it already loaded",  # the running session
    "discovers `hooks/hooks.json` by default",  # Codex finds the registration without the manifest
    "reviews and trusts",  # and skips plugin hooks until the user does
    "have not been run in Codex",  # so nothing is claimed about how they behave there
    "standard library",  # a hook script is one file
    "Not protected",
    "127",  # uv missing from the PATH, in a POSIX shell
    "exits 2",  # uv starts but cannot do its job
    "only exit code 0 or 2",  # Windows without Git Bash: any other code blocks
    "onFailure",
    "other value makes the file unusable",  # `enabled` that is not a boolean
)
_README_HOST_FORBIDDEN = (
    "neither hook is registered",  # the Codex plugin documentation says otherwise
    "declares no hooks, so",
    "within about a minute",
)


def _host_sentence_problems(section: str) -> list[str]:
    flat = " ".join(section.split())
    missing = [f"missing {p!r}" for p in _README_HOST_PHRASES if p not in flat]
    claimed = [f"must not say {p!r}" for p in _README_HOST_FORBIDDEN if p in flat]
    return missing + claimed


def test_the_host_sentence_check_rejects_the_claim_the_codex_documentation_contradicts() -> (
    None
):
    """The check is shown to fail: the README's first account of Codex breaks its terms."""
    contradicted = (
        "The Codex manifest declares no hooks, so neither hook is registered for Codex; "
        "whether and how Codex registers plugin hooks is not established here."
    )
    problems = _host_sentence_problems(contradicted)
    assert "must not say 'neither hook is registered'" in problems
    assert "must not say 'declares no hooks, so'" in problems
    assert len(problems) == len(_README_HOST_PHRASES) + 2, problems
    # the other way: a text that holds every required phrase and none of the forbidden ones passes
    assert _host_sentence_problems(" ".join(_README_HOST_PHRASES)) == []


def test_the_readme_states_what_the_host_documents_say() -> None:
    problems = _host_sentence_problems(_readme_hooks_section())
    assert not problems, problems


# --------------------------------------------------------------- the switch and its problems


def _decide_in(
    project: Path, tool: str, command: str, environ: Mapping[str, str] | None = None
) -> str:
    return _real_decide(
        _payload(tool, command, project),
        {"CLAUDE_PROJECT_DIR": str(project)} if environ is None else environ,
    )


def test_no_file_means_the_hook_does_nothing(tmp_path: Path) -> None:
    assert _decide_in(tmp_path, "Bash", "cd /x && FOO=bar ls") == ""


@pytest.mark.parametrize(
    "text",
    [
        pytest.param({"enabled": False}, id="enabled false"),
        pytest.param({}, id="an empty object"),
        pytest.param({"deny_relative_cd": True}, id="options but no enabled"),
        pytest.param(
            {"enabled": False, "deny_relative_cd": True, "deny_set_location": True},
            id="options under enabled false",
        ),
    ],
)
def test_a_project_that_is_not_enabled_is_never_judged(
    tmp_path: Path, text: dict[str, Any]
) -> None:
    _write_config(tmp_path, json.dumps(text))
    assert _decide_in(tmp_path, "Bash", "cd /x && FOO=bar ls") == ""
    assert _decide_in(tmp_path, "PowerShell", "$env:X = 1") == ""


def test_the_file_is_read_on_every_call(tmp_path: Path) -> None:
    """Turning the switch on or off reaches the next call: nothing is cached between calls."""
    command = "cd /x && ls"
    assert _decide_in(tmp_path, "Bash", command) == ""
    _write_config(tmp_path, json.dumps({"enabled": True}))
    assert _family(_decide_in(tmp_path, "Bash", command)) == "move"
    _write_config(tmp_path, json.dumps({"enabled": False}))
    assert _decide_in(tmp_path, "Bash", command) == ""
    _write_config(tmp_path, json.dumps({"enabled": True, "deny_relative_cd": True}))
    assert _family(_decide_in(tmp_path, "Bash", "cd backend")) == "move"
    _write_config(tmp_path, json.dumps({"enabled": True}))
    assert _decide_in(tmp_path, "Bash", "cd backend") == ""
    (tmp_path / _CONFIG_RELATIVE).unlink()
    assert _decide_in(tmp_path, "Bash", command) == ""


def _form_file(folder: str = "app-dir", then: list[str] | None = None) -> str:
    """A switch file that is valid except for the one allowed form it carries."""
    form = {
        "tool": "Bash",
        "folder": folder,
        "then": ["build-tool"] if then is None else then,
    }
    return json.dumps({"enabled": True, "allowed_forms": [form]})


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("", id="empty file"),
        pytest.param("   \n", id="whitespace only"),
        pytest.param("{", id="truncated"),
        pytest.param("not json", id="not JSON"),
        pytest.param("[]", id="a list at the top level"),
        pytest.param('"enabled"', id="a string at the top level"),
        pytest.param("null", id="null at the top level"),
        pytest.param(json.dumps({"enabled": "true"}), id="enabled as a string"),
        pytest.param(json.dumps({"enabled": 1}), id="enabled as a number"),
        pytest.param(json.dumps({"enabled": None}), id="enabled as null"),
        pytest.param(
            json.dumps({"enabled": True, "deny_relative_cd": "yes"}),
            id="an option as a string",
        ),
        pytest.param(
            json.dumps({"enabled": True, "deny_set_location": 1}),
            id="an option as a number",
        ),
        pytest.param(
            json.dumps({"enabled": True, "deny_powershell_assignment": []}),
            id="an option as a list",
        ),
        pytest.param(json.dumps({"enabled": True, "extra": 1}), id="an unknown key"),
        pytest.param(
            json.dumps({"enabled": False, "extra": 1}),
            id="an unknown key under enabled false",
        ),
        pytest.param(
            json.dumps({"enabled": True, "Enabled": True}), id="a key in the wrong case"
        ),
        pytest.param(
            json.dumps({"enabled": True, "allowed_forms": {}}),
            id="allowed_forms as an object",
        ),
        pytest.param(
            json.dumps({"enabled": True, "allowed_forms": "x"}),
            id="allowed_forms as a string",
        ),
        pytest.param(
            json.dumps({"enabled": True, "allowed_forms": ["x"]}),
            id="a form as a string",
        ),
        pytest.param(
            json.dumps({"enabled": True, "allowed_forms": [{}]}), id="an empty form"
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [
                        {"tool": "Bash", "folder": "a", "then": ["b"], "x": 1}
                    ],
                }
            ),
            id="a form with an unknown key",
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [{"tool": "Zsh", "folder": "a", "then": ["b"]}],
                }
            ),
            id="a form for an unknown tool",
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [{"tool": "Bash", "folder": "", "then": ["b"]}],
                }
            ),
            id="an empty folder",
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [
                        {"tool": "Bash", "folder": "/abs/dir", "then": ["b"]}
                    ],
                }
            ),
            id="an absolute folder",
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [
                        {"tool": "Bash", "folder": "a/../b", "then": ["b"]}
                    ],
                }
            ),
            id="a folder with ..",
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [{"tool": "Bash", "folder": "a", "then": []}],
                }
            ),
            id="an empty then list",
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [{"tool": "Bash", "folder": "a", "then": "b"}],
                }
            ),
            id="then as a string",
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [{"tool": "Bash", "folder": "a", "then": ["b c"]}],
                }
            ),
            id="a command word with a space",
        ),
        pytest.param(
            json.dumps(
                {
                    "enabled": True,
                    "allowed_forms": [{"tool": "Bash", "folder": "a", "then": [1]}],
                }
            ),
            id="a command word that is a number",
        ),
        pytest.param(
            _form_file(folder=_DRIVE + "/app"), id="a folder that starts with a drive"
        ),
        pytest.param(_form_file(folder="~/app"), id="a folder under the home folder"),
        pytest.param(
            _form_file(folder="\\app"), id="a folder with a leading backslash"
        ),
        pytest.param(_form_file(folder="app$x"), id="a folder with a variable"),
        pytest.param(_form_file(folder="app`x"), id="a folder with a backtick"),
        pytest.param(_form_file(folder="."), id="a folder that is a dot"),
        pytest.param(_form_file(folder="./"), id="a folder that is a dot and a slash"),
        pytest.param(_form_file(folder="   "), id="a folder that is blank"),
        pytest.param(
            _form_file(folder="..\\x"),
            id="a folder that starts with .. and a backslash",
        ),
        pytest.param(
            _form_file(folder="a\\..\\b"),
            id="a folder with a .. segment and backslashes",
        ),
        pytest.param(_form_file(then=[""]), id="an empty command word"),
        pytest.param(_form_file(then=[" "]), id="a blank command word"),
        pytest.param(_form_file(then=["a", "b\tc"]), id="a tab inside a command word"),
    ],
)
def test_an_unusable_file_allows_the_call_and_says_so_once(
    tmp_path: Path, text: str
) -> None:
    """A broken switch must not block work, and must not pass in silence."""
    _write_config(tmp_path, text)
    for tool, command in (
        ("Bash", "cd /x && FOO=bar ls"),
        ("PowerShell", "Set-Location /x"),
        ("Bash", "ls"),
    ):
        out = _decide_in(tmp_path, tool, command)
        reply = cast(dict[str, Any], json.loads(out))
        assert set(reply) == {"systemMessage"}, f"{tool} {command!r}: {out}"
        message = str(reply["systemMessage"])
        assert ".ai/shell-prefix-hook.json" in message
        assert message.count("\n") == 0, "one message, on one line"
        assert 20 < len(message) < 2000
        assert out.count("systemMessage") == 1, (
            "the warning is one object with one message"
        )


def test_a_missing_ai_folder_or_an_unreadable_path_is_not_a_warning(
    tmp_path: Path,
) -> None:
    """Absent means off. A folder where the file should be is a problem the message names."""
    assert _decide_in(tmp_path, "Bash", "cd /x") == ""
    (tmp_path / ".ai").write_text("not a folder", encoding="utf-8")
    assert _decide_in(tmp_path, "Bash", "cd /x") == ""
    other = tmp_path / "other"
    (other / _CONFIG_RELATIVE).mkdir(parents=True)
    reply = cast(dict[str, Any], json.loads(_decide_in(other, "Bash", "cd /x")))
    assert set(reply) == {"systemMessage"}


def test_a_byte_order_mark_is_accepted(tmp_path: Path) -> None:
    """Editors on Windows write one, and a switch that silently stops working there is the worst kind."""
    _write_config(
        tmp_path, b"\xef\xbb\xbf" + json.dumps({"enabled": True}).encode("utf-8")
    )
    assert _family(_decide_in(tmp_path, "Bash", "cd /x")) == "move"


def test_a_file_that_is_not_utf8_is_unusable_not_a_crash(tmp_path: Path) -> None:
    _write_config(tmp_path, json.dumps({"enabled": True}).encode("utf-16"))
    reply = cast(dict[str, Any], json.loads(_decide_in(tmp_path, "Bash", "cd /x")))
    assert set(reply) == {"systemMessage"}


def test_a_file_nested_too_deeply_is_unusable_and_says_so(tmp_path: Path) -> None:
    """The JSON reader raises RecursionError, which is not a ValueError. Left uncaught it would end
    the call in the outer guard, which allows it in silence: a broken switch with no warning."""
    deep = '{"a":' * 1_000_000 + "1" + "}" * 1_000_000
    with pytest.raises(RecursionError):  # the premise, on the Python that runs the test
        json.loads(deep)
    _write_config(tmp_path, deep)
    reply = cast(dict[str, Any], json.loads(_decide_in(tmp_path, "Bash", "cd /x")))
    assert set(reply) == {"systemMessage"}
    assert "nested too deeply" in str(reply["systemMessage"])


def test_a_folder_written_with_a_trailing_slash_in_the_file_still_matches(
    tmp_path: Path,
) -> None:
    """The file is normalised like the command: `app-dir/` in the file is `app-dir`."""
    config = {
        "enabled": True,
        "deny_relative_cd": True,
        "allowed_forms": [
            {"tool": "Bash", "folder": "app-dir/", "then": ["build-tool"]}
        ],
    }
    _write_config(tmp_path, json.dumps(config))
    for command in ("cd app-dir && build-tool test", "cd app-dir/ && build-tool test"):
        assert _decide_in(tmp_path, "Bash", command) == "", command
    other = _decide_in(tmp_path, "Bash", "cd other-dir && build-tool test")
    assert _family(other) == "move", "the form must not match every folder"


def test_a_valid_file_prints_no_message(tmp_path: Path) -> None:
    _write_config(
        tmp_path,
        json.dumps(
            {"enabled": True, "deny_relative_cd": True, "allowed_forms": _STRICT_FORMS}
        ),
    )
    assert _decide_in(tmp_path, "Bash", "ls") == ""


def test_the_project_folder_comes_from_the_environment_then_from_the_payload(
    tmp_path: Path,
) -> None:
    enabled = tmp_path / "enabled"
    disabled = tmp_path / "disabled"
    _write_config(enabled, json.dumps({"enabled": True}))
    disabled.mkdir()
    command = "cd /x && ls"
    # the environment variable wins, even when the payload's folder says otherwise
    out = _real_decide(
        _payload("Bash", command, disabled), {"CLAUDE_PROJECT_DIR": str(enabled)}
    )
    assert _family(out) == "move"
    out = _real_decide(
        _payload("Bash", command, enabled), {"CLAUDE_PROJECT_DIR": str(disabled)}
    )
    assert out == ""
    # without the variable, the payload's folder is the project
    assert _family(_real_decide(_payload("Bash", command, enabled), {})) == "move"
    assert _real_decide(_payload("Bash", command, disabled), {}) == ""
    assert (
        _real_decide(_payload("Bash", command, enabled), {"CLAUDE_PROJECT_DIR": ""})
        != ""
    )
    # with neither, there is no project: nothing to judge
    assert _real_decide(_payload("Bash", command), {}) == ""
    # a shell that has moved into a sub-folder still finds the project through the variable
    sub = enabled / "sub"
    sub.mkdir()
    assert (
        _family(
            _real_decide(
                _payload("Bash", command, sub), {"CLAUDE_PROJECT_DIR": str(enabled)}
            )
        )
        == "move"
    )


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"not json", id="not JSON"),
        pytest.param(b"[]", id="a list"),
        pytest.param(b"{}", id="an empty object"),
        pytest.param(b'{"tool_name": "Bash"}', id="no tool_input"),
        pytest.param(
            b'{"tool_name": "Bash", "tool_input": null}', id="a null tool_input"
        ),
        pytest.param(
            b'{"tool_name": "Bash", "tool_input": []}', id="a list tool_input"
        ),
        pytest.param(b'{"tool_name": "Bash", "tool_input": {}}', id="no command"),
        pytest.param(
            b'{"tool_name": "Bash", "tool_input": {"command": 5}}',
            id="a numeric command",
        ),
        pytest.param(
            b'{"tool_name": "Bash", "tool_input": {"command": null}}',
            id="a null command",
        ),
        pytest.param(
            b'{"tool_name": 5, "tool_input": {"command": "cd /x"}}',
            id="a numeric tool name",
        ),
        pytest.param(
            b'{"tool_name": "Edit", "tool_input": {"command": "cd /x"}}',
            id="a tool the hook does not watch",
        ),
        pytest.param(
            b'{"tool_name": "bash", "tool_input": {"command": "cd /x"}}',
            id="a tool name in the wrong case",
        ),
        pytest.param(b"\xff\xfe\x00", id="bytes that are not text"),
        pytest.param(
            b'{"tool_name": "Bash", "tool_input": {"command": "cd /x"}',
            id="truncated JSON",
        ),
    ],
)
def test_a_payload_the_hook_cannot_use_is_allowed(tmp_path: Path, raw: bytes) -> None:
    _write_config(tmp_path, json.dumps({"enabled": True}))
    assert _real_decide(raw, {"CLAUDE_PROJECT_DIR": str(tmp_path)}) == ""


def test_a_non_ascii_command_is_judged(tmp_path: Path) -> None:
    """The payload may carry non-ASCII as raw UTF-8 or as \\u escapes: both are judged alike."""
    _write_config(tmp_path, json.dumps({"enabled": True}))
    cyrillic = "привіт"
    emoji = "☃"
    environ = {"CLAUDE_PROJECT_DIR": str(tmp_path)}
    for escaped in (False, True):
        for tool, command, want in (
            ("Bash", f"echo {cyrillic} {emoji}; cd /x", "move"),
            ("Bash", f"echo {cyrillic} {emoji} && ls", "allow"),
            ("PowerShell", f"Write-Output '{cyrillic}'; Set-Location /x", "move"),
            ("Bash", f"{cyrillic}=1 ls", "allow"),
            ("Bash", f"FOO={cyrillic} ls", "assign"),
        ):
            raw = _payload(tool, command, tmp_path, escaped=escaped)
            assert (raw.isascii()) == escaped
            assert _family(_real_decide(raw, environ)) == want, (escaped, tool, command)


# ---------------------------------------------------------------------- what the model reads


def _denial(
    tmp_path: Path, tool: str, command: str, config: dict[str, Any] | None = None
) -> str:
    _write_config(
        tmp_path, json.dumps(config if config is not None else {"enabled": True})
    )
    return _reason(_decide_in(tmp_path, tool, command))


def test_the_openings_tell_the_families_apart(
    repositories: dict[str, Path], tmp_path: Path
) -> None:
    """One text per rule family, and its first words say which family it is."""
    texts = {
        "move": _denial(tmp_path, "Bash", "cd /x"),
        "shadow": _denial(tmp_path, "Bash", "cd() { :; }"),
        "assign": _denial(tmp_path, "Bash", "FOO=bar ls"),
        "modifier": _misread_denial(tmp_path, 'git show "$ref:tests/x"'),
        "status": _misread_denial(tmp_path, "make | tail; echo $?"),
        "pipestatus": _misread_denial(tmp_path, "make | tail; echo $PIPESTATUS"),
    }
    _write_config(tmp_path, json.dumps(_COMMANDS_ON))
    for _name, tool, command, family, _limit in (
        _LOGIN_ROWS[0],
        _INLINE_ROWS[0],
        _UNFED_ROWS[0],
        _PIPED_ROWS[0],
    ):
        texts[family] = _reason(_decide_in(tmp_path, tool, command))
    _write_config(tmp_path, _SKIP_ON)
    skipped = _skip_verdict(repositories, tmp_path, *_SKIP_ROWS[0][1:3])
    texts["skip"] = _reason(skipped)
    for family in ("login", "inline", "unfed", "piped", "skip"):
        assert texts[family].isascii() and len(texts[family]) < 1400
    for opening, family in _OPENINGS:
        assert texts[family].startswith(opening), (family, texts[family][:60])
    assert len({text[:20] for text in texts.values()}) == len(texts)
    assert len(set(texts.values())) == len(texts)


def test_a_denial_names_remedies_that_work_and_none_that_do_not(tmp_path: Path) -> None:
    move = _denial(tmp_path, "Bash", "cd /x")
    assign = _denial(tmp_path, "Bash", "FOO=bar ls")
    shadow = _denial(tmp_path, "Bash", "cd() { :; }")
    for text in (move, shadow):
        assert "git -C" in text and "absolute" in text
    assert "script file" in move
    # The same text says that a prefix in front of the command defeats the permission rules, so it
    # must not offer one as the way out: `(cd <dir> && ls)` is a prefix.
    for text in (move, shadow):
        assert "subshell" not in text and "(cd " not in text
    for needle in ("inline", "script file", "-X utf8"):
        assert needle in assign, (
            f"the assignment text does not name the remedy {needle!r}"
        )
    assert "gone in the next" in assign, (
        "the text must say a variable does not survive to the next call"
    )
    for text in (move, assign, shadow):
        lowered = text.lower()
        for wrong in (
            "export in a previous call",
            "export in a prior call",
            "export in an earlier call",
            "in a previous call",
        ):
            assert wrong not in lowered, (
                f"the text recommends a remedy that cannot work: {wrong!r}"
            )
        assert text.isascii() and "\n" not in text and len(text) < 1400


def test_a_denial_does_not_quote_a_copyable_throwaway(tmp_path: Path) -> None:
    """An example in a denial text is an instruction: the text must not show a dummy assignment."""
    assign = _denial(tmp_path, "Bash", "FOO=bar ls")
    assert "cd_" not in assign and "any name" in assign


def test_the_strict_text_lists_the_allowed_forms_for_the_tool_that_was_denied(
    tmp_path: Path,
) -> None:
    config = json.loads(cast(str, _CONFIGS[_STRICT]))
    text = _denial(tmp_path, "Bash", "cd /x", config)
    assert "cd app-dir && build-tool" in text
    assert (tmp_path / "app-dir").as_posix() in text.replace("\\", "/")
    plain = _denial(tmp_path, "Bash", "cd /x")
    assert "This project allows only" not in plain
    powershell = _denial(tmp_path, "PowerShell", "Set-Location /x", config)
    assert "build-tool" not in powershell, (
        "a Bash form must not be offered to the PowerShell tool"
    )


def test_a_form_of_the_team_projects_switch_file_is_spelled_from_the_team_project(
    tmp_path: Path,
) -> None:
    """The switch file is the team project's and the session started in `orders`, a service it lists:
    a form's folder is a folder of the project whose file names it. From `orders` a `cd orders`
    fails, so the denial offers `<team>/orders` alone, quoted, since a path above it can hold a
    space, and the command it prints is allowed. In the team project itself both spellings work,
    and both are offered."""
    team = team_layout(tmp_path / "a folder")
    _write_config(team, _form_file("orders"))
    service = team / "orders"
    refused = f'cd "{service.as_posix()}" && other-tool'

    out = _decide_in(service, "Bash", refused)
    offered = re.findall(r'cd ("?)([^"&]+?)\1 && build-tool', _reason(out))

    assert _family(out) == "move"
    assert [(quote, Path(folder)) for quote, folder in offered] == [('"', service)]
    assert "spelled" not in _reason(out)
    form = f'cd "{offered[0][1]}" && build-tool test'
    assert _decide_in(service, "Bash", form) == ""

    at_home = _reason(_decide_in(team, "Bash", refused))
    assert "cd orders && build-tool" in at_home and "spelled orders or " in at_home


def test_a_target_with_dotdot_never_matches_even_when_the_project_path_has_one(
    tmp_path: Path,
) -> None:
    """Nothing is resolved. A target spelled with `..` never matches an allowed folder, even when the
    project folder was itself given with a `..` and the two strings are therefore equal."""
    config = cast(str, _CONFIGS[_STRICT])
    clean = tmp_path / "clean"
    _write_config(clean, config)
    allowed = f"cd {clean.as_posix()}/app-dir && build-tool test"
    assert _decide_in(clean, "Bash", allowed) == "", (
        "the control: the plain spelling is allowed"
    )
    (tmp_path / "a").mkdir()
    dotted = tmp_path / "a" / ".." / "p"
    _write_config(dotted, config)
    command = f"cd {dotted.as_posix()}/app-dir && build-tool test"
    assert ".." in command
    assert _family(_decide_in(dotted, "Bash", command)) == "move"


# ------------------------------------------------- `deny_misread_shell`, and the shell it is in

_ZSH = "/bin/zsh"
_BASH = "/bin/bash"
_MISREAD_ON: dict[str, Any] = {"enabled": True, "deny_misread_shell": True}

# (name, command, the decision in zsh, the decision in bash or an `allowed:`/`refused:` limit). The
# last column names a limit of the header, or is empty; such a row is decided as its columns say.
_MISREAD_ROWS: list[Row] = [
    # a modifier letter after `$name:`
    ("a path in quotes", 'git show "$ref:AGENTS.md"', "modifier", "allow", ""),
    ("a bare path", "git show $ref:tests/x", "modifier", "allow", ""),
    ("a push refspec", 'git push r "$new:refs/heads/x"', "modifier", "allow", ""),
    ("a positional parameter", 'git show "$1:tests/x"', "modifier", "allow", ""),
    ("the second word", 'echo "$a" b "c $ref:tests/x"', "modifier", "allow", ""),
    ("a value", "ls; x=$ref:tests/x", "modifier", "allow", ""),
    ("f with a modifier letter", "git show $ref:feature/x", "modifier", "allow", ""),
    ("g with a modifier letter", 'git show "$ref:gates/x"', "modifier", "allow", ""),
    ("w with a modifier letter", 'git show "$ref:web/x"', "modifier", "allow", ""),
    ("F with a modifier letter", 'git show "$ref:Features/x"', "modifier", "allow", ""),
    (
        "a shift in an arithmetic expansion",
        'echo "$((1 << 2))" $((1 << 2))\ngit show $ref:tests/x',
        "modifier",
        "allow",
        "",
    ),
    (
        "f and w with a modifier letter",
        "git show $ref:fwupd/x",
        "modifier",
        "allow",
        "",
    ),
    ("f with a plain letter", 'git show "$ref:file.txt"', "allow", "allow", ""),
    ("f and f with a plain letter", "git show $ref:ffmpeg/x", "allow", "allow", ""),
    ("a letter that is no modifier", 'git show "$ref:docs/x"', "allow", "allow", ""),
    ("a capital that is no modifier", "git show $ref:README.md", "allow", "allow", ""),
    ("a colon and a space", 'echo "$name: text" $name: text', "allow", "allow", ""),
    ("a colon and a slash", "run -v $PWD:/app $HOME/x:/x", "allow", "allow", ""),
    ("a colon and a variable", 'echo "$host:$port" $a:${b}', "allow", "allow", ""),
    ("a colon and a digit", "curl http://$host:8080/x", "allow", "allow", ""),
    ("braces", 'git show "${ref}:tests/x" ${ref}:tests', "allow", "allow", ""),
    ("a modifier inside braces", 'echo "${file:t}" ${file:h}', "allow", "allow", ""),
    ("quotes that end at the name", 'git show "$ref":tests/x', "allow", "allow", ""),
    ("single quotes", "echo '$ref:tests/x'", "allow", "allow", ""),
    ("ANSI-C quotes", "echo $'$ref:tests/x'", "allow", "allow", ""),
    ("an escaped dollar", 'echo \\$ref:tests "\\$ref:tests"', "allow", "allow", ""),
    ("an escaped backslash", 'echo "\\\\$ref:tests"', "modifier", "allow", ""),
    ("the shell's own number", 'echo "$$ref:tests"', "allow", "allow", ""),
    ("a comment", "ls # git show $ref:tests/x", "allow", "allow", ""),
    ("an apostrophe in quotes", 'echo "it\'s $ref:tests"', "modifier", "allow", ""),
    ("a run of `)`", 'echo "$(ls)) it\'s $ref:tests"', "modifier", "allow", ""),
    (
        "quotes in a substitution in quotes",
        'echo "$(git show "$ref:tests/x")"',
        "modifier",
        "allow",
        "",
    ),
    (
        "single quotes in a substitution in quotes",
        "echo \"$(awk '{print $ref:tests}' f)\"",
        "allow",
        "allow",
        "",
    ),
    (
        "a substitution in backticks",
        "echo `git show $r:tests`",
        "modifier",
        "allow",
        "",
    ),
    (
        "backticks in quotes",
        'echo "x `git show $ref:tests/x`"',
        "modifier",
        "allow",
        "",
    ),
    (
        "an escaped dollar in backticks",
        "echo `echo \\$ref:tests/x`",
        "modifier",
        "allow",
        "",
    ),
    (
        "single quotes in backticks",
        "echo \"`echo '$ref:tests/x'`\"",
        "allow",
        "allow",
        "",
    ),
    (
        "a heredoc with a quoted tag",
        "cat > f <<'EOF'\ngit show $ref:tests/x\nmake | tail; echo $?\nEOF\nls",
        "allow",
        "allow",
        "",
    ),
    (
        "a commit message in a quoted heredoc",
        'git commit -m "$(cat <<\'EOF\'\nThe "$ref:tests/x" form, it\'s $? too.\nEOF\n)"',
        "allow",
        "allow",
        "",
    ),
    (
        "after a commit message in a quoted heredoc",
        "git commit -m \"$(cat <<'EOF'\nit's \"one\nEOF\n)\" && git show $ref:tests/x",
        "modifier",
        "allow",
        "",
    ),
    (
        "a heredoc in a group in a group",
        "((make; ls) | tee f; cat <<'EOF'\ngit show $ref:tests/x\nEOF\n)",
        "allow",
        "allow",
        "",
    ),
    ("a quote that never closes", "echo it's $ref:tests/x", "allow", "allow", ""),
    ("a string that never closes", 'echo $ref:tests/x "a', "allow", "allow", ""),
    (
        "single quotes in a case in a substitution in quotes",
        "echo \"$(case $x in a) echo '$ref:tests';; esac)\"",
        "allow",
        "allow",
        "",
    ),
    (
        "single quotes after a case in a case in quotes",
        'echo "$(case $x in (a) case $y in (b) ls;; esac;; esac; '
        "case $z in a) echo '$ref:tests';; esac)\"",
        "allow",
        "allow",
        "",
    ),
    (
        "single quotes in a case of zsh in quotes",
        "echo \"$(case $x { a) ls ;; b) echo '$ref:tests' ;; })\"",
        "allow",
        "allow",
        "",
    ),
    (
        "single quotes after a case in a later pattern in quotes",
        'echo "$(case $x in a) ls;; (b) case $y in c) ls;; esac;; '
        "d) echo '$ref:tests';; esac)\"",
        "allow",
        "allow",
        "",
    ),
    # `$?` straight after a pipeline
    *(
        (f"{name} on one line", text, "allow", "allow", "")
        for name, text in (
            ("a case", "case $x in (a) echo $x | tee f; echo $?;; esac"),
            ("a loop", "for ((i=0;i<3;i++)) do echo $i | tee f; echo $?; done"),
            ("a loop after a pipe", "make | for ((;;)) do echo | tee f; echo $?; done"),
            ("a loop of zsh", "for i (a b) { echo $i | tee f; echo $? }"),
            ("an if of zsh", "if [[ -n $x ]] { echo $x | tee f; echo $? }"),
            ("a then of zsh", "if [[ -n $x ]] then echo $x | tee f; echo $?; fi"),
            ("a repeat of zsh", "repeat 2 { echo $x | tee f; echo $? }"),
            ("a foreach of zsh", "foreach i (a b) echo $i | tee f; echo $?; end"),
            ("an end of zsh", "foreach i (a b); echo $i; end | tee f; echo $?"),
            ("a case of zsh", "case $x { (a) echo $x | tee f; echo $? ;; }"),
            ("a function of zsh", "function f g { echo $x | tee l; echo $? }"),
        )
    ),
    *(
        (f"the exit after {name} of zsh", text, "allow", "allow", "")
        for name, text in (
            ("a test", "make | tail; if [[ -n $x ]] { echo $? }"),
            ("a test and then", "make | tail; if [[ -n $x ]] then echo $?; fi"),
            ("a repeat", "make | tail; repeat 2 { echo $? }"),
            ("a group", "make | tail; { ls } always { echo $? }"),
            (
                "a brace",
                "if [[ -n $x ]] { ls; make | tail } else { ls; echo $? }",
            ),
        )
    ),
    (
        "the exit in a test of two brackets",
        "make | tail; if [[ $? -ne 0 ]]; then ls; fi",
        "status",
        "status",
        "",
    ),
    (
        "the exit in an else",
        'if git push; then make | tail; else echo "failed $?"; fi',
        "allow",
        "allow",
        "",
    ),
    (
        "the exit in an elif",
        "if git push; then make | tail; elif [ $? -eq 2 ]; then ls; fi",
        "allow",
        "allow",
        "",
    ),
    (
        "a pipeline in an else",
        "if ls; then ls; else make | tail; echo $?; fi",
        "status",
        "status",
        "",
    ),
    (
        "the exit in a then",
        "if make | tail; then echo $?; fi",
        "status",
        "status",
        "",
    ),
    (
        "a function with the keyword after a pipeline",
        'make | tail; function die { echo "failed $?"; }; git push || die',
        "allow",
        "allow",
        "",
    ),
    (
        "a function after a pipeline",
        'make | tail; die() { echo "failed $?"; }; git push || die',
        "allow",
        "allow",
        "",
    ),
    ("the exit after tail", "make | tail -5; echo $?", "status", "status", ""),
    ("the exit in quotes", 'make 2>&1 | tail; echo "exit $?"', "status", "status", ""),
    ("the exit in braces", 'make | tail; echo "exit ${?}"', "status", "status", ""),
    (
        "the exit on the next line",
        "make | tail\n\n# n\necho $?",
        "status",
        "status",
        "",
    ),
    ("the exit after &&", "make | tail && echo $?", "status", "status", ""),
    ("the exit after ||", "make | tail || echo $?", "status", "status", ""),
    ("the exit kept", "make | tail; rc=$?; echo $rc", "status", "status", ""),
    (
        "the exit in a test",
        "make | tail; if [ $? -ne 0 ]; then ls; fi",
        "status",
        "status",
        "",
    ),
    (
        "the exit in a substitution",
        'make | tail; echo "$(echo $?)"',
        "status",
        "status",
        "",
    ),
    ("a pipeline over two lines", "make |\n  tail -5\necho $?", "status", "status", ""),
    ("a pipe for both streams", "make |& tail; echo $?", "status", "status", ""),
    ("three commands", "make | grep x | head -3; echo $?", "status", "status", ""),
    (
        "a command after a group",
        "(echo a) | make | tail; echo $?",
        "status",
        "status",
        "",
    ),
    # a compound command before the pipe is not judged: these are correct, those of the limit are not
    *(
        (f"{name} before the pipe", f"{text} | tee f; echo $?", "allow", "allow", "")
        for name, text in (
            ("parentheses that print", "(echo a; echo b)"),
            ("a group that prints", "{ echo a; echo b; } 2>&1"),
            ("a group that forgives", "{ make || true; }"),
            ("a loop that prints", "for i in 1 2; do echo $i; done"),
            ("a loop over a command", "while read l; do echo $l; done < <(make)"),
            ("an if that prints", "if [ -f g ]; then echo a; else :; fi"),
            ("a case that prints", "case $x in (a) echo a;; (*) ;; esac"),
        )
    ),
    (
        "a case that prints in parentheses",
        "(case $x in a) echo a;; esac | tee f; echo $?)",
        "allow",
        "allow",
        "",
    ),
    (
        "case patterns named like listed commands",
        "case $x in head|tail) echo $?;; esac",
        "allow",
        "allow",
        "",
    ),
    ("a pipeline in parentheses", "(make | tail; echo $?)", "status", "status", ""),
    ("a pipeline in a group", "{ make | tail; echo $?; }", "status", "status", ""),
    (
        "a pipeline in a function",
        "f() { make | tail; return $?; }",
        "status",
        "status",
        "",
    ),
    ("the exit in a group", "make | tail; { echo $?; }", "status", "status", ""),
    ("a brace that is an argument", "make { | tail; echo $?", "status", "status", ""),
    ("a lookup", "command -v make | head -1; echo $?", "status", "status", ""),
    (
        "a command from a substitution",
        "$(cat f) | tail; echo $?",
        "status",
        "status",
        "",
    ),
    (
        "a pipeline in a loop",
        "for i in 1 2; do make | tail; echo $?; done",
        "status",
        "status",
        "",
    ),
    (
        "an option from a substitution",
        "make | tail -n $(cat n); echo $?",
        "status",
        "status",
        "",
    ),
    (
        "a script on stdin",
        "python3 - <<'EOF' | tail -3\nprint('$?')\nEOF\necho \"exit $?\"",
        "status",
        "status",
        "",
    ),
    *(
        (f"the exit after {last}", f"make | {last}; echo $?", "status", "status", "")
        for last in (
            "head -1",
            "cat",
            "cut -c1-9",
            "sed -n 1p",
            "tr a b",
            "sort -u",
            "uniq",
            "tee f",
            "wc -l",
        )
    ),
    (
        "grep -q answers",
        "make | grep -q x; echo $?",
        "allow",
        "allow",
        "allowed:misread-last-command",
    ),
    *(
        (f"{last} answers", f"make | {last}; echo $?", "allow", "allow", "")
        for last in (
            "diff - want.txt",
            "cmp - want.txt",
            "xargs rm",
            "git apply --check",
            "python3 -m json.tool",
            "sort -c",
            "sort --check=quiet",
        )
    ),
    *(
        (f"{first} before the pipe", f"{first} | tee f; echo $?", "allow", "allow", "")
        for first in (
            "cat -",
            "cat -n",
            "cat 2>/dev/null",
            "echo x | tr a b",
            "for i in b a; do echo $i; done | sort",
            "print -r x",
            "/bin/echo x",
            "ls; LC_ALL=C printf x",
        )
    ),
    ("make by its path", "/usr/bin/make | tail; echo $?", "status", "status", ""),
    ("a variable for make", "ls; A=1 make | tail; echo $?", "status", "status", ""),
    ("cat in the middle", "make | cat | tail; echo $?", "status", "status", ""),
    (
        "a command held in a variable between",
        'make | tail; "$cmd"; echo $?',
        "allow",
        "allow",
        "",
    ),
    ("no pipeline", "make > f 2>&1; echo $?", "allow", "allow", ""),
    (
        "the form the text names",
        "make > f 2>&1; rc=$?; tail -5 f; echo $rc",
        "allow",
        "allow",
        "",
    ),
    ("a command between", "make | tail; ls; echo $?", "allow", "allow", ""),
    ("the exit before the pipe", '(make; echo "exit $?") | tail', "allow", "allow", ""),
    ("a pipeline in the background", "make | tail & echo $?", "allow", "allow", ""),
    ("an or, not a pipe", "make || cat log; echo $?", "allow", "allow", ""),
    ("the exit in single quotes", "make | tail; echo '$?'", "allow", "allow", ""),
    ("an escaped exit", 'make | tail; echo \\$? "\\$?"', "allow", "allow", ""),
    ("set -o pipefail", "set -o pipefail; make | tail; echo $?", "allow", "allow", ""),
    (
        "set -euo pipefail",
        "set -euo pipefail\nmake | tail\necho $?",
        "allow",
        "allow",
        "",
    ),
    (
        "setopt pipe_fail",
        "setopt pipe_fail; make | tail; echo $?",
        "allow",
        "allow",
        "",
    ),
    (
        "setopt PIPE_FAIL",
        "setopt PIPE_FAIL; make | tail; echo $?",
        "allow",
        "allow",
        "",
    ),
    (
        "pipefail before backticks",
        "set -o pipefail; echo `make | tail; echo $?`",
        "allow",
        "allow",
        "",
    ),
    (
        "both names around backticks",
        'a | tail; echo "${pipestatus[1]}" `echo $PIPESTATUS`',
        "allow",
        "allow",
        "",
    ),
    ("the exit in backticks", "echo `make | tail; echo $?`", "status", "status", ""),
    (
        "the exit read in backticks",
        "make | tail; echo `echo $?`",
        "status",
        "status",
        "",
    ),
    ("printf before the pipe", "printf x | tee f; echo $?", "allow", "allow", ""),
    (
        "echo before the pipe",
        "echo x | cat -A >/dev/null; echo $?",
        "allow",
        "allow",
        "",
    ),
    (
        "a heredoc before the pipe",
        "cat <<'E' | tee f\nx\nE\necho $?",
        "allow",
        "allow",
        "",
    ),
    (
        "a heredoc and a redirect before the pipe",
        "cat <<'E' 2>/dev/null | tee f\nx\nE\necho $?",
        "allow",
        "allow",
        "",
    ),
    (
        "a heredoc read by its dash",
        "cat - <<'E' | tee f\nx\nE\necho $?",
        "allow",
        "allow",
        "",
    ),
    (
        "a here-string before the pipe",
        'cat <<< "$x" | tee f; echo $?',
        "allow",
        "allow",
        "",
    ),
    (
        "a here-string that is a number",
        "cat - <<<5 | tee f; echo $?",
        "allow",
        "allow",
        "",
    ),
    ("cat of its own input", "cat | tee f; echo $?", "allow", "allow", ""),
    ("true before the pipe", "true | tee f; echo $?", "allow", "allow", ""),
    ("a colon before the pipe", ": | tee f; echo $?", "allow", "allow", ""),
    (
        "a heredoc for the command before",
        "cat <<'E' > g; make | tail; echo $?\nx\nE",
        "status",
        "status",
        "",
    ),
    (
        "echo before the pipe in a group",
        '{ echo x | tee f; echo "rc=$?"; }',
        "allow",
        "allow",
        "",
    ),
    (
        "echo before the pipe in a group after then",
        "if ls; then { echo x | tee f; echo $?; }; fi",
        "allow",
        "allow",
        "",
    ),
    (
        "printf before the pipe in a function",
        "log() { printf x | tee -a f; return $?; }",
        "allow",
        "allow",
        "",
    ),
    (
        "printf before the pipe in a function with the keyword",
        "function log { printf x | tee -a f; return $?; }",
        "allow",
        "allow",
        "",
    ),
    ("a group after the pipe", "make | { tail; echo $?; }", "allow", "allow", ""),
    # `PIPESTATUS`, which zsh does not have
    ("PIPESTATUS", 'make | tail; echo "${PIPESTATUS[0]}"', "pipestatus", "allow", ""),
    ("a bare PIPESTATUS", "make | grep x; rc=$PIPESTATUS", "pipestatus", "allow", ""),
    (
        "the length of PIPESTATUS",
        "make | tail; echo ${#PIPESTATUS[@]}",
        "pipestatus",
        "allow",
        "",
    ),
    (
        "PIPESTATUS with pipefail",
        "set -o pipefail; a | tail; echo ${PIPESTATUS[0]}",
        "pipestatus",
        "allow",
        "",
    ),
    ("pipestatus", 'make | tail; echo "${pipestatus[1]}"', "allow", "allow", ""),
    (
        "both names",
        'a | tail; echo "${PIPESTATUS[0]:-${pipestatus[1]}}"',
        "allow",
        "allow",
        "",
    ),
    ("both results", 'a | tail; echo "${pipestatus[1]} $?"', "allow", "allow", ""),
    ("PIPESTATUS in single quotes", "grep '${PIPESTATUS[0]}' f", "allow", "allow", ""),
    ("a longer name", "echo $PIPESTATUS_FILE", "allow", "allow", ""),
    (
        "the first mistake of two",
        "git show $ref:tests/x; make | tail; echo $?",
        "modifier",
        "status",
        "",
    ),
    # the older families keep their texts
    ("a move and a modifier", "cd /x && git show $ref:tests/x", "move", "move", ""),
    # the limits of the header
    (
        "a script file",
        "bash x.sh; source y.sh",
        "allow",
        "allow",
        "allowed:misread-in-script",
    ),
    (
        "an eval string",
        "eval 'git show $ref:tests/x'",
        "allow",
        "allow",
        "allowed:misread-in-string",
    ),
    (
        "a bash -c string",
        "bash -c 'make | tail; echo $?'",
        "allow",
        "allow",
        "allowed:misread-in-string",
    ),
    (
        "a bash -c string in double quotes",
        'bash -c "make | tail; echo \\$?"',
        "allow",
        "allow",
        "allowed:misread-in-string",
    ),
    (
        "a line after a shift in an arithmetic command",
        "(( f = 1 << 2 ))\ngit show $ref:tests/x",
        "allow",
        "allow",
        "allowed:non-heredoc-shift",
    ),
    *(
        (name, text, "allow", "allow", "allowed:misread-missed-status")
        for name, text in (
            ("the exit after a sum", 'make | tail; echo "$((1+1)) s, exit $?"'),
            ("a brace in single quotes", "make | tr -d '}'; echo $?"),
            (
                "a pipeline in a loop that starts on its line",
                "for ((i=0;i<3;i++)) do make | tail; echo $?; done",
            ),
        )
    ),
    (
        "a heredoc with a bare tag",
        "cat <<EOF\n$ref:tests/x\nEOF",
        "allow",
        "allow",
        "allowed:misread-in-heredoc",
    ),
    (
        "an element",
        "echo $list[1]:tests $@:tests",
        "allow",
        "allow",
        "allowed:misread-other-form",
    ),
    (
        "F before a character that comes again",
        "git show $ref:Fixtures/i.py",
        "allow",
        "allow",
        "allowed:misread-other-form",
    ),
    (
        "W before a character that comes again",
        "git show $ref:Web/etc",
        "allow",
        "allow",
        "allowed:misread-other-form",
    ),
    (
        "a pipeline in a case",
        "case $x in a) make | tail; echo $?;; esac",
        "allow",
        "allow",
        "allowed:misread-case",
    ),
    (
        "a modifier beside a case",
        "case $x in a) ls;; esac; git show $ref:tests/x",
        "allow",
        "allow",
        "allowed:misread-case",
    ),
    (
        "a missing file before the pipe",
        "cat f | tail; echo $?",
        "allow",
        "allow",
        "allowed:misread-listed-first",
    ),
    (
        "the exit of a condition that is a pipeline",
        "if make | tail; then ls; else echo $?; fi",
        "allow",
        "allow",
        "allowed:misread-later-status",
    ),
    (
        "the exit after a group",
        "{ make | tail; }; echo $?",
        "allow",
        "allow",
        "allowed:misread-later-status",
    ),
    (
        "the exit after parentheses",
        "(make | tail); echo $?",
        "allow",
        "allow",
        "allowed:misread-later-status",
    ),
    (
        "the exit after an assignment from a pipeline",
        "ls; x=$(make | tail -1); echo $?",
        "allow",
        "allow",
        "allowed:misread-later-status",
    ),
    (
        "the exit after a date",
        'make | tail; echo "$(date) $?"',
        "allow",
        "allow",
        "allowed:misread-later-status",
    ),
    (
        "the exit after a date in backticks",
        "make | tail; echo `date` $?",
        "allow",
        "allow",
        "allowed:misread-later-status",
    ),
    *(
        (name, f"{text} | tail; echo $?", "allow", "allow", "allowed:misread-compound")
        for name, text in (
            ("a failure in parentheses", "(cd x && make)"),
            ("a failure in a group", "{ echo a; make; } 2>&1"),
            ("a failure in a loop", "for f in a b; do make $f; done"),
            ("a failure in an if", "if ls; then make; fi"),
        )
    ),
    (
        "tail in parentheses",
        "make | (tail); echo $?",
        "allow",
        "allow",
        "allowed:misread-last-command",
    ),
    (
        "tail by its path",
        "make | /usr/bin/tail; echo $?",
        "allow",
        "allow",
        "allowed:misread-last-command",
    ),
    (
        "pipefail in a text",
        "make | tail; echo $? no pipefail",
        "allow",
        "allow",
        "allowed:misread-named-pipefail",
    ),
    (
        "a modifier that is meant",
        "echo $file:t",
        "modifier",
        "allow",
        "refused:meant-modifier",
    ),
    (
        "the result of the last command is meant",
        "seq 3 | tee f; echo $?",
        "status",
        "status",
        "refused:meant-last-status",
    ),
    (
        "the exit after || of the command before &&",
        "a && b | tail || echo $?",
        "status",
        "status",
        "refused:status-after-or",
    ),
    (
        "a lone parenthesis in braces in quotes",
        "echo \"$(echo ${x%)} '$ref:tests')\"",
        "modifier",
        "allow",
        "refused:misread-rare-form",
    ),
    (
        "an else with no space after it",
        "if ls; then make | tail; else(echo $?); fi",
        "status",
        "status",
        "refused:misread-rare-form",
    ),
    (
        "an emulated shell",
        "emulate sh; echo $ref:tests",
        "modifier",
        "allow",
        "refused:emulated-shell",
    ),
]


def _misread_denial(tmp_path: Path, command: str) -> str:
    _write_config(tmp_path, json.dumps(_MISREAD_ON))
    return _reason(_decide_in(tmp_path, "Bash", command, _environ(tmp_path, _ZSH)))


def _environ(project: Path, shell: str | None) -> dict[str, str]:
    environ = {"CLAUDE_PROJECT_DIR": str(project)}
    return environ if shell is None else {**environ, "SHELL": shell}


@pytest.mark.parametrize("row", _MISREAD_ROWS, ids=[row[0] for row in _MISREAD_ROWS])
def test_a_misread_command_is_decided_by_the_shell_it_runs_in(
    row: Row, tmp_path: Path
) -> None:
    _name, command, in_zsh, in_bash, _limit = row
    _write_config(tmp_path, json.dumps(_MISREAD_ON))
    got = [
        _family(_decide_in(tmp_path, "Bash", command, _environ(tmp_path, shell)))
        for shell in (_ZSH, _BASH)
    ]
    assert got == [in_zsh, in_bash], command


def test_without_the_key_no_misread_command_is_refused(tmp_path: Path) -> None:
    """Off by default, and off by `false`: what is left is what the older families refuse."""
    for config in (_LAX_CONFIG, {**_MISREAD_ON, "deny_misread_shell": False}):
        _write_config(tmp_path, json.dumps(config))
        for name, command, _in_zsh, in_bash, _limit in _MISREAD_ROWS:
            want = "move" if in_bash == "move" else "allow"
            out = _decide_in(tmp_path, "Bash", command, _environ(tmp_path, _ZSH))
            assert _family(out) == want, name


def test_the_misread_table_states_its_surface() -> None:
    names = [row[0] for row in _MISREAD_ROWS]
    assert len(set(names)) == len(names)
    assert dict(Counter(row[2] for row in _MISREAD_ROWS)) == {
        "allow": 135,
        "modifier": 24,
        "status": 44,
        "pipestatus": 4,
        "move": 1,
    }
    for _name, _command, in_zsh, in_bash, limit in _MISREAD_ROWS:
        assert in_bash in ("allow", "status", "move"), "the other two are of zsh only"
        assert not limit.startswith("allowed:") or in_zsh == "allow"
        assert not limit.startswith("refused:") or in_zsh != "allow"


@pytest.mark.parametrize(
    ("shell", "want"),
    [
        ("/opt/homebrew/bin/zsh", "modifier"),
        ("zsh", "modifier"),
        ("/bin/sh", "allow"),
        ("/opt/zsh/bin/fish", "allow"),
        ("", "allow"),
        (None, "allow"),
    ],
)
def test_the_shell_is_the_one_the_environment_names(
    shell: str | None, want: str, tmp_path: Path
) -> None:
    _write_config(tmp_path, json.dumps(_MISREAD_ON))
    environ = _environ(tmp_path, shell)
    out = _decide_in(tmp_path, "Bash", "git show $ref:tests/x", environ)
    assert _family(out) == want
    # `$?` does not depend on the shell
    out = _decide_in(tmp_path, "Bash", "make | tail; echo $?", environ)
    assert _family(out) == "status"


def test_the_powershell_tool_is_not_judged_by_the_misread_option(
    tmp_path: Path,
) -> None:
    _write_config(tmp_path, json.dumps(_MISREAD_ON))
    for command in ("git show $ref:tests/x", "make | sort; echo $?"):
        assert (
            _decide_in(tmp_path, "PowerShell", command, _environ(tmp_path, _ZSH)) == ""
        )


def test_a_misread_command_is_refused_in_a_process_of_its_own(tmp_path: Path) -> None:
    _write_config(tmp_path, json.dumps(_MISREAD_ON))
    payload = _payload("Bash", 'git show "$ref:tests/x"', tmp_path)
    for shell, want in ((_ZSH, "modifier"), (_BASH, "allow")):
        proc = _script(payload, tmp_path, {"SHELL": shell})
        assert (proc.returncode, proc.stderr) == (0, b"")
        assert _family(proc.stdout.decode("ascii")) == want


def _run_shell(shell: str, script: str) -> str:
    """What `shell`, with no startup file read, prints for `script`; skips when it is not installed.
    On Windows too: a `bash.exe` on the PATH there may be the WSL launcher."""
    found = None if os.name == "nt" else shutil.which(shell)
    if found is None:
        pytest.skip(f"{shell} is not installed")
    options = ["-f"] if shell == "zsh" else ["--noprofile", "--norc"]
    proc = subprocess.run(
        [found, *options, "-c", script], capture_output=True, timeout=60, check=False
    )
    return proc.stdout.decode("utf-8", errors="replace")


# A path that starts with the letter is what a command holds, so each letter is tried with two of
# them, and the four that take the modifier after them along with each other letter behind them.
_MODIFIER_LETTERS = "acehlqrstuAPQ"
_TAKING_THE_NEXT = "fgwF"
_LETTERS = [chr(code) for code in (*range(65, 91), *range(97, 123))]
_LETTER_WORDS = [
    *(first + tail for first in _LETTERS for tail in ("k/0", "ests/x")),
    *(
        first + second + "0/0"
        for first in _TAKING_THE_NEXT
        for second in _LETTERS
        if second not in _TAKING_THE_NEXT
    ),
    # and they stack: `$ref:fwupd/x`
    *(
        first + second + third + "0/0"
        for first in _TAKING_THE_NEXT
        for second in _TAKING_THE_NEXT
        for third in "ak"
    ),
]


def _loses_text(word: str) -> bool:
    return word.lstrip(_TAKING_THE_NEXT)[0] in _MODIFIER_LETTERS


def test_the_hook_refuses_the_letters_that_lose_text_and_no_other(
    tmp_path: Path,
) -> None:
    _write_config(tmp_path, json.dumps(_MISREAD_ON))
    for word in _LETTER_WORDS:
        for command in (f'git show "$ref:{word}"', f"git show $ref:{word}"):
            out = _decide_in(tmp_path, "Bash", command, _environ(tmp_path, _ZSH))
            want = "modifier" if _loses_text(word) else "allow"
            assert _family(out) == want, command


def test_zsh_changes_the_text_of_the_words_the_hook_refuses() -> None:
    """The same words in a real zsh, in double quotes and bare: the letters are a fact of zsh. F and W
    also change a word in which the character after them comes again, which the hook lets through."""
    script = "ref=abc123\n" + "".join(
        f"print -r -- \"$(eval 'print -r -- {quote}$ref:{word}{quote}' 2>/dev/null)\"\n"
        for word in _LETTER_WORDS
        for quote in ('"', "")
    )
    printed = _run_shell("zsh", script).splitlines()
    assert len(printed) == 2 * len(_LETTER_WORDS)
    for index, text in enumerate(printed):
        word = _LETTER_WORDS[index // 2]
        assert (text != f"abc123:{word}") == _loses_text(word), (word, text)
    again = _run_shell("zsh", 'ref=abc123; echo "$ref:Web/etc" "$ref:Fixie/x"')
    assert again == "abc123c abc123/x\n"


def test_the_spelling_with_braces_keeps_its_text_in_zsh() -> None:
    kept = _run_shell("zsh", 'ref=abc123; echo "${ref}:tests/x" ${ref}:AGENTS.md')
    assert kept == "abc123:tests/x abc123:AGENTS.md\n"
    # a modifier that is meant: without quotes it is right for a plain variable and for an array
    values = "file='/a/b c'; list=(/a/b /c/d); print -rl -- "
    assert _run_shell("zsh", values + "${file:t} ${list:t}") == "b c\nb\nd\n"
    assert _run_shell("zsh", values + '"${list:t}"') == "d\n"


@pytest.mark.parametrize("shell", ["zsh", "bash"])
def test_a_status_after_a_pipeline_is_that_of_its_last_command(shell: str) -> None:
    """The three facts the status texts state, in the shell itself."""
    after = 'echo "$? ${PIPESTATUS[0]-} ${pipestatus[1]-}"'
    want = {"zsh": "0  1\n", "bash": "0 1 \n"}[shell]
    assert _run_shell(shell, f"false | tail -1; {after}") == want
    assert _run_shell(shell, "false > /dev/null 2>&1; rc=$?; echo $rc") == "1\n"
    assert _run_shell(shell, "set -o pipefail; false | tail -1; echo $?") == "1\n"


@pytest.mark.parametrize("shell", ["zsh", "bash"])
def test_a_status_in_an_else_or_a_function_is_not_that_of_the_pipeline_before(
    shell: str,
) -> None:
    """Why `else`, `elif` and a function's body may read `$?` after a pipeline."""
    branch = "if (exit 5); then echo | tail -1; {word} {read}; fi"
    for word, read in (("else", "echo $?"), ("elif", "echo $?; then :")):
        script = branch.format(word=word, read=read)
        assert _run_shell(shell, script) == "5\n", script
    for head in ("function die", "die()"):
        script = f"echo | tail -1; {head} {{ echo $?; }}; (exit 5) || die"
        assert _run_shell(shell, script) == "\n5\n", script


# A correct command that the option refuses, `{0}` for the command before the `&&` and `{1}` for the
# one before the pipe, and the two spellings of it that pass.
_AFTER_OR = "{0} && {1} | tail -1 || echo $?"
_AFTER_OR_THAT_PASS = (
    f"set -o pipefail; {_AFTER_OR}",
    "if {0}; then {1} | tail -1; else echo $?; fi",
)


def test_known_limit_a_correct_status_after_or_is_refused(tmp_path: Path) -> None:
    """A limit that was accepted, not a wish: `status-after-or` of the header. The denial's reason is
    not true of this command, but a remedy it names, `set -o pipefail;`, passes and is right."""
    _write_config(tmp_path, json.dumps(_MISREAD_ON))
    refused = _AFTER_OR.format("git push", "git log")
    assert "set -o pipefail;" in _misread_denial(tmp_path, refused)
    for shell in (_ZSH, _BASH):
        environ = _environ(tmp_path, shell)
        assert _family(_decide_in(tmp_path, "Bash", refused, environ)) == "status"
        for form in _AFTER_OR_THAT_PASS:
            command = form.format("git push", "git log")
            assert _decide_in(tmp_path, "Bash", command, environ) == "", command


@pytest.mark.parametrize("shell", ["zsh", "bash"])
def test_a_status_after_or_is_that_of_the_command_before_the_pipeline(
    shell: str,
) -> None:
    """Why the refused command is correct, and what its two spellings print. Only the one with
    `pipefail` also tells of a failure before the pipe."""
    first_fails = ("(exit 5)", "echo")
    assert _run_shell(shell, _AFTER_OR.format(*first_fails)) == "5\n"
    for form in _AFTER_OR_THAT_PASS:
        assert _run_shell(shell, form.format(*first_fails)) == "5\n", form
    second_fails = ("true", "(exit 3)")
    assert _run_shell(shell, _AFTER_OR.format(*second_fails)) == ""
    printed = [_run_shell(shell, f.format(*second_fails)) for f in _AFTER_OR_THAT_PASS]
    assert printed == ["3\n", ""]


@pytest.mark.parametrize("shell", ["zsh", "bash"])
def test_pipefail_gives_141_when_the_reader_stops_early(
    shell: str, tmp_path: Path
) -> None:
    """Why the status text names the 141 and calls the form with the file the true one."""
    early = "seq 100000 | sed 1q; echo $?"
    assert _run_shell(shell, early) == "1\n0\n"
    assert _run_shell(shell, f"set -o pipefail; {early}") == "1\n141\n"
    kept = f"'{tmp_path}/kept'"
    whole = f"seq 100000 > {kept} 2>&1; rc=$?; sed 1q {kept}; echo $rc"
    assert _run_shell(shell, whole) == "1\n0\n"


def test_a_misread_denial_says_what_its_remedies_do_not_cover(tmp_path: Path) -> None:
    status = _misread_denial(tmp_path, "make | head -1; echo $?")
    assert "head or `sed 1q` a 141 then means only that the pipe was closed" in status
    modifier = _misread_denial(tmp_path, "echo $file:t")
    assert "without quotes: ${name:t}" in modifier
    assert '"${name:t}"' not in modifier


def test_a_misread_denial_names_the_spelling_to_use(tmp_path: Path) -> None:
    """Each text names its remedy, and the hook lets every one of them through."""
    remedies = {
        'git show "$ref:tests/x"': ("${name}:path", "${name:t}"),
        "make | tail; echo $?": ("<command> > <file> 2>&1; rc=$?", "set -o pipefail;"),
        "make | tail; echo $PIPESTATUS": (
            "${pipestatus[1]}",
            '<command> > <file> 2>&1; rc=$?; echo "exit $rc"',
        ),
    }
    for command, forms in remedies.items():
        text = _misread_denial(tmp_path, command)
        assert text.isascii() and "\n" not in text and len(text) < 700
        for form in forms:
            assert form in text, (command, form)
            tried = form.replace("<command>", "make").replace("<file>", "f")
            tried = f"{tried} make | tail; echo $?" if form.endswith(";") else tried
            environ = _environ(tmp_path, _ZSH)
            assert _decide_in(tmp_path, "Bash", f"ls; {tried}", environ) == "", tried


_MISREAD_HOSTILE: list[tuple[str, str]] = [
    ("nested strings and substitutions", '"$(' * 20000),
    ("nested and closed", '"$(' * 20000 + "a" + ')"' * 20000),
    ("nested backticks", "`" + "\\`" * 30000 + "`"),
    ("open backticks", "`a " * 30001),
    ("names and colons", "$a:x" * 20000),
    ("names and colons in a string", '"' + "$a:x" * 20000 + '"'),
    ("pipelines", "a | tail; " * 8000),
    ("pipelines in parentheses", "(a | tail; " * 6000 + ")" * 6000),
    ("a run of closing parentheses", "echo " + ")" * 200_000),
    ("strings closed in one run", '("$(' * 20000 + ')")' * 20000),
    ("braces that are arguments", "! " * 20000 + "x " + "{ " * 20000),
    ("groups in groups", "{ a | tail; " * 8000 + "} " * 8000),
    ("cases in cases", "case x in a) b | tail;; " * 6000),
    ("heredocs in substitutions", "\"$(cat <<'E'\nx\nE\n)\" " * 4000),
    ("an open string of escapes", '"' + "\\$" * 30000),
]


@pytest.mark.parametrize(
    ("name", "command"), _MISREAD_HOSTILE, ids=[row[0] for row in _MISREAD_HOSTILE]
)
def test_a_hostile_command_is_read_for_misreads_in_bounded_time(
    name: str, command: str, tmp_path: Path
) -> None:
    """The scan itself, called directly: `decide` would hide a crash behind an allow."""
    started = time.perf_counter()
    assert _hook()._MisreadScanner(command, True).run() is None, name
    late = _hook()._MisreadScanner(command + "\nls | cat; echo $?", True).run()
    elapsed = time.perf_counter() - started
    assert late in (None, "status"), name
    assert elapsed < _IN_PROCESS_BOUND, f"{name}: {elapsed:.2f}s"


# ------------------------------------------------------------- the contract, as a process


# ------------------------------------- the three options that read each command of a call

_CHECKS = [
    "pytest",
    "uv run pytest",
    "python -m pytest",
    "npm test",
    "npm publish --dry-run",
    "dotnet build",
]
_COMMANDS_ON: dict[str, Any] = {
    "enabled": True,
    _LOGIN_KEY: True,
    _INLINE_KEY: True,
    _PIPED_KEY: _CHECKS,
}
_VAULT = "Windows.Security" + ".Credentials.PasswordVault"

# Row = (name, tool, command, what the hook says with the three options on, limit).
_LOGIN_ROWS: list[Row] = [
    # one call for each kind of store, and its other spellings
    ("git's own question", "Bash", "git credential fill", "login", ""),
    (
        "git's question, fed and in a folder",
        "Bash",
        "printf 'host=x.test\\n' | git -C sub -c a.b=c credential fill",
        "login",
        "",
    ),
    ("a helper of git", "Bash", "git credential-manager get", "login", ""),
    (
        "a helper of git by its path",
        "Bash",
        "/usr/lib/git-core/git-credential-store --file f get",
        "login",
        "",
    ),
    ("the token of gh", "Bash", "gh auth token", "login", ""),
    ("the token of gh, for a host", "Bash", "ls; gh auth token -h x.test", "login", ""),
    ("the token in the status", "Bash", "gh auth status --show-token", "login", ""),
    (
        "the token through gh's helper",
        "Bash",
        "gh auth git-credential get",
        "login",
        "",
    ),
    (
        "the token inside a string",
        "Bash",
        'curl -H "Authorization: Bearer $(gh auth token)" https://x.test',
        "login",
        "",
    ),
    (
        "the token inside a string that holds quotes",
        "Bash",
        'echo "$(printf "host=x\\n" | git credential fill)"',
        "login",
        "",
    ),
    ("the token in backticks", "Bash", "echo `gh auth token`", "login", ""),
    ("the token behind an assignment", "Bash", "T=$(gh auth token) make", "login", ""),
    ("the token behind a wrapper", "Bash", "timeout 5 gh auth token", "login", ""),
    ("git's file", "Bash", "cat ~/.git-credentials", "login", ""),
    (
        "git's file in quotes, searched",
        "Bash",
        'grep -A 1 x.test "$HOME/.git-credentials"',
        "login",
        "",
    ),
    (
        "git's file as input",
        "Bash",
        "while read l; do ls; done < ~/.git-credentials",
        "login",
        "",
    ),
    ("git's file into a variable", "Bash", "ls; x=$(<~/.git-credentials)", "login", ""),
    ("git's other file", "Bash", "head -1 ~/.config/git/credentials", "login", ""),
    ("the file of gh", "Bash", "cat ~/.config/gh/hosts.yml", "login", ""),
    ("the netrc file", "Bash", "cp ~/.netrc /tmp/n", "login", ""),
    (
        "the keychain of macOS",
        "Bash",
        "security find-internet-password -s x.test -w",
        "login",
        "",
    ),
    ("a dump of the keychain", "Bash", "security dump-keychain -d", "login", ""),
    ("the keyring of Linux", "Bash", "secret-tool lookup host x.test", "login", ""),
    (
        "PowerShell the store of Windows",
        "PowerShell",
        "Get-StoredCredential -Target x.test",
        "login",
        "",
    ),
    (
        "PowerShell the store of Windows by its class",
        "PowerShell",
        f"(New-Object {_VAULT}).RetrieveAll()",
        "login",
        "",
    ),
    (
        "PowerShell the store of Windows by its type",
        "PowerShell",
        f"$v = [{_VAULT},Windows.Security.Credentials,ContentType=WindowsRuntime]::new()",
        "login",
        "",
    ),
    ("PowerShell the token of gh", "PowerShell", "$t = gh auth token", "login", ""),
    ("PowerShell the token, glued", "PowerShell", "$t=gh.exe auth token", "login", ""),
    (
        "PowerShell the token inside a string",
        "PowerShell",
        'curl.exe -H "Authorization: Bearer $(gh auth token)" https://x.test',
        "login",
        "",
    ),
    (
        "PowerShell the token as an argument",
        "PowerShell",
        "Write-Output (gh auth token)",
        "login",
        "",
    ),
    (
        "PowerShell git's file",
        "PowerShell",
        "Get-Content $HOME\\.git-credentials",
        "login",
        "",
    ),
    # PowerShell goes on after the parenthesis: a member or an index of what a command puts out
    *(
        (f"PowerShell part of {name}", "PowerShell", command, "login", "")
        for name, command in (
            ("the token", "$t = (gh auth token).Trim()"),
            ("the token for a header", "$h = 'Bearer ' + (gh auth token).Trim()"),
            ("git's answer", "(git credential fill).Trim()"),
            ("a stored entry", "(Get-StoredCredential).Password"),
            ("git's file", "(cat ~/.git-credentials).Trim()"),
            ("the netrc file", "(Get-Content $HOME\\.netrc)[0]"),
            ("a file in quotes", '(Get-Content "$HOME/.git-credentials").Length'),
            ("a file cut at a quote", "(gc $HOME\\.git-credentials).Split(':')"),
            ("the token in a string", '"Bearer $((gh auth token).Trim())"'),
        )
    ),
    ("the token without a variable", "Bash", "env -u T gh auth token", "login", ""),
    ("the token as somebody", "Bash", "sudo -u me gh auth token", "login", ""),
    (
        "the token behind the other wrappers",
        "Bash",
        "exec nohup nice -n 5 xargs -I {} gh auth token",
        "login",
        "",
    ),
    ("the token in the status, short", "Bash", "gh auth status -t", "login", ""),
    ("the keyring of Linux, searched", "Bash", "secret-tool search a b", "login", ""),
    ("the netrc file of Windows", "Bash", "cat ~/_netrc", "login", ""),
    (
        "PowerShell the file of gh",
        "PowerShell",
        'Get-Content "$env:APPDATA\\GitHub CLI\\hosts.yml"',
        "login",
        "",
    ),
    (
        "PowerShell the token inside a here-string",
        "PowerShell",
        '$b = @"\nBearer $(gh auth token)\n"@',
        "login",
        "",
    ),
    (
        "PowerShell git's file, glued to its parameter",
        "PowerShell",
        "Get-Content -Path:$HOME\\.git-credentials",
        "login",
        "",
    ),
    # a search that shows lines of the file, and a copy of it
    *(
        (f"lines of a login file {name}", tool, command, "login", "")
        for name, tool, command in (
            ("by a number", "Bash", "grep 443 ~/.git-credentials"),
            ("by a pattern behind -e", "Bash", "grep -ne machine ~/.netrc"),
            ("by a pattern glued to -e", "Bash", "grep -elogin ~/.netrc"),
            ("by a pattern behind --", "Bash", "grep -- -x ~/.netrc"),
            ("by a long option", "Bash", "grep --regexp=x ~/.netrc"),
            ("among other files", "Bash", "rg -g '*' machine ~/.netrc"),
            ("by their place", "Bash", "sed -n 1p ~/.netrc"),
            ("in PowerShell", "PowerShell", "sls machine $HOME\\.netrc"),
            (
                "behind -Path",
                "PowerShell",
                "Select-String -Path $HOME\\.netrc -Pattern machine",
            ),
        )
    ),
    ("a copy into a named folder", "Bash", "cp -t /tmp ~/.netrc", "login", ""),
    (
        "PowerShell a copy into this folder",
        "PowerShell",
        "Copy-Item $HOME\\.netrc",
        "login",
        "",
    ),
    (
        "PowerShell a copy whose target is named first",
        "PowerShell",
        "Copy-Item -Destination b -Path $HOME\\.netrc",
        "login",
        "",
    ),
    # a search for the file's name, whatever stands before it
    *(
        (f"a search for the name {name}", tool, command, "allow", "")
        for name, tool, command in (
            ("in one type of file", "Bash", "rg -t md '\\.netrc' docs"),
            ("in some files", "Bash", "rg -n -g '*.py' '\\.git-credentials' src"),
            ("in files named", "Bash", "grep -rn --include '*.py' '.netrc' src"),
            (
                "outside a folder",
                "Bash",
                "grep -r --exclude-dir node_modules '.netrc' .",
            ),
            ("up to a number", "Bash", "grep -rn -m 1 '.netrc' ."),
            ("beside another", "Bash", "grep -rn -e gitconfig -e '.netrc' ."),
            ("with findstr", "PowerShell", "findstr /s /i .netrc docs\\*.md"),
            (
                "in PowerShell",
                "PowerShell",
                "Select-String -Path docs\\*.md -Pattern '\\.netrc'",
            ),
            (
                "in a file as it is written",
                "PowerShell",
                "Select-String -LiteralPath README.md -Pattern '~/.netrc'",
            ),
            ("by its place", "PowerShell", "sls -Path *.md '\\.netrc'"),
        )
    ),
    # a login file is written, asked or changed in place
    ("a template becomes the file", "Bash", "cp netrc.tmpl ~/.netrc", "allow", ""),
    ("an example becomes it", "Bash", "cp .netrc.example .netrc", "allow", ""),
    (
        "PowerShell a template becomes the file",
        "PowerShell",
        "Copy-Item netrc.tmpl $HOME\\.netrc",
        "allow",
        "",
    ),
    (
        "PowerShell a template becomes the file named",
        "PowerShell",
        "Copy-Item netrc.tmpl -Destination $HOME\\.netrc",
        "allow",
        "",
    ),
    ("an entry is in the file", "Bash", "grep -q 'x.test' ~/.netrc", "allow", ""),
    ("the entries are counted", "Bash", "grep -c machine ~/.netrc", "allow", ""),
    ("an entry goes out", "Bash", "sed -i '/x.test/d' ~/.netrc", "allow", ""),
    (
        "PowerShell an entry is in the file",
        "PowerShell",
        "Select-String x.test $HOME\\.netrc -Quiet",
        "allow",
        "",
    ),
    # what uses a sign-in without showing it, or asks whether there is one
    ("a push", "Bash", "git push origin main", "allow", ""),
    (
        "a push with the helper of gh",
        "Bash",
        "git -c 'credential.helper=!gh auth git-credential' push",
        "allow",
        "",
    ),
    ("the status of gh", "Bash", "gh auth status", "allow", ""),
    ("the sign-in of gh", "Bash", "gh auth login", "allow", ""),
    ("a call of gh", "Bash", "gh api user --jq .login", "allow", ""),
    ("the helper's name", "Bash", "git config credential.helper", "allow", ""),
    ("a stored login is erased", "Bash", "git credential reject < f", "allow", ""),
    ("the file is there", "Bash", "ls -l ~/.git-credentials", "allow", ""),
    ("the file is removed", "Bash", "rm ~/.git-credentials", "allow", ""),
    ("the file is written", "Bash", "cat new > ~/.git-credentials", "allow", ""),
    (
        "an entry is there",
        "Bash",
        "security find-internet-password -s x.test > /dev/null && echo yes",
        "allow",
        "",
    ),
    ("the names in the store", "Bash", "cmdkey /list", "allow", ""),
    ("an environment file", "Bash", "cat .env.example", "allow", ""),
    ("another hosts file", "Bash", "cat deploy/hosts.yml", "allow", ""),
    # a text that names such a command
    ("a message that names it", "Bash", "echo 'run gh auth token'", "allow", ""),
    (
        "a commit message that names it",
        "Bash",
        'git commit -m "docs: never git credential fill, nor gh auth token"',
        "allow",
        "",
    ),
    (
        "a heredoc that names it",
        "Bash",
        "cat > n.md <<'EOF'\ngh auth token\ncat ~/.git-credentials\nEOF",
        "allow",
        "",
    ),
    ("a search for it", "Bash", "grep -rn 'gh auth token' docs", "allow", ""),
    ("a search for the file", "Bash", "grep -rn '~/.git-credentials' .", "allow", ""),
    ("a comment that names it", "Bash", "ls # gh auth token", "allow", ""),
    (
        "PowerShell a text that names it",
        "PowerShell",
        "Write-Output 'never $(gh auth token)'; git log --grep 'gh auth token'",
        "allow",
        "",
    ),
    (
        "PowerShell a here-string that names it",
        "PowerShell",
        "@'\ngh auth token\n'@ | Set-Content n.md",
        "allow",
        "",
    ),
    (
        "PowerShell an escaped call in a string",
        "PowerShell",
        'Write-Output "never `$(gh auth token)"',
        "allow",
        "",
    ),
    # what the option does not see
    (
        "PowerShell the token through cmd",
        "PowerShell",
        "cmd /c gh auth token",
        "allow",
        "allowed:login-in-program",
    ),
    (
        "PowerShell git's file through a method",
        "PowerShell",
        '[IO.File]::ReadAllText("$HOME/.git-credentials")',
        "allow",
        "allowed:login-other-reader",
    ),
    (
        "the file of gh in a program for its format",
        "Bash",
        "yq . ~/.config/gh/hosts.yml",
        "allow",
        "allowed:login-other-reader",
    ),
    (
        "the token before a quote that does not close",
        "Bash",
        "gh auth token; echo 'x",
        "allow",
        "allowed:command-not-placed",
    ),
    (
        "a program that reads the store",
        "Bash",
        "python tools/take_login.py",
        "allow",
        "allowed:login-in-program",
    ),
    (
        "the token in a string for another shell",
        "Bash",
        "bash -c 'gh auth token'",
        "allow",
        "allowed:login-in-program",
    ),
    (
        "the token of a cloud tool",
        "Bash",
        "gcloud auth print-access-token",
        "allow",
        "allowed:login-of-another-tool",
    ),
    (
        "the token through a variable",
        "Bash",
        "ls; $tool auth token",
        "allow",
        "allowed:variable-held-command",
    ),
    (
        "the token in a case",
        "Bash",
        "case $x in a) gh auth token;; esac",
        "allow",
        "allowed:command-not-placed",
    ),
]

_INLINE_ROWS: list[Row] = [
    ("python with a quote", "Bash", "python -c \"print('x')\"", "inline", ""),
    ("python with a double quote", "Bash", "python3 -c 'print(\"x\")'", "inline", ""),
    ("python with a backslash", "Bash", "python -c 'print(ord(b\\n))'", "inline", ""),
    (
        "python behind its options",
        "Bash",
        "python3.11 -X utf8 -W ignore -Ic \"print('x')\"",
        "inline",
        "",
    ),
    ("python by its path", "Bash", ".venv/bin/python -c \"a['b']\"", "inline", ""),
    (
        "python through uv",
        "Bash",
        "uv run --with rich python -c \"import rich; rich.print('x')\"",
        "inline",
        "",
    ),
    ("node with a pattern", "Bash", "node -e 'x.match(/a.*b/)'", "inline", ""),
    ("node with a quote", "Bash", "node --eval=\"f('x')\"", "inline", ""),
    ("node prints", "Bash", 'node -p "process.env[`x`]"', "inline", ""),
    ("bash with a quote", "Bash", "bash -lc 'ls \"$x\"'", "inline", ""),
    (
        "a heredoc for python",
        "Bash",
        "python - <<'EOF'\nprint('x')\nEOF",
        "inline",
        "",
    ),
    (
        "a heredoc for bash, and a pipe after it",
        "Bash",
        'bash <<EOF | tail -3\necho "$x"\nEOF',
        "inline",
        "",
    ),
    (
        "a heredoc piped into python",
        "Bash",
        "cat <<'EOF' | python3 -\nprint('x')\nEOF",
        "inline",
        "",
    ),
    ("a here-string for node", "Bash", "node <<< \"f('x')\"", "inline", ""),
    (
        "PowerShell python with a quote",
        "PowerShell",
        "python -c \"print('x')\"",
        "inline",
        "",
    ),
    (
        "PowerShell another PowerShell",
        "PowerShell",
        "powershell.exe -NoProfile -ExecutionPolicy Bypass -Command \"gc 'x'\"",
        "inline",
        "",
    ),
    (
        "PowerShell a here-string piped into python",
        "PowerShell",
        "@'\nprint('x')\n'@ | python -",
        "inline",
        "",
    ),
    (
        "PowerShell a here-string as the argument",
        "PowerShell",
        "node -e @'\nf('x')\n'@",
        "inline",
        "",
    ),
    *(
        (f"a script for {program}", "Bash", f"{program} -c 'f(\"x\")'", "inline", "")
        for program in ("py", "pypy3", "dash", "ksh", "zsh", "sh", "pwsh")
    ),
    *(
        (
            f"python through {runner}",
            "Bash",
            f"{runner} run python -c \"f('x')\"",
            "inline",
            "",
        )
        for runner in ("poetry", "pipenv", "pdm", "hatch")
    ),
    ("a pattern with a set", "Bash", "python -c 'f(b[^1])'", "inline", ""),
    ("a pattern with a look ahead", "Bash", "python -c 'f(?=x)'", "inline", ""),
    # a script with nothing that a shell can break, and one that lies in a file
    ("python with nothing to break", "Bash", 'python -c "print(1)"', "allow", ""),
    (
        "python, a version",
        "Bash",
        "python -c 'import sys; print(sys.version_info[:2])'",
        "allow",
        "",
    ),
    ("node, a version", "Bash", "node -p process.version", "allow", ""),
    ("bash with nothing to break", "Bash", "bash -c 'ls; pwd'", "allow", ""),
    (
        "a heredoc with nothing to break",
        "Bash",
        "python - <<EOF\nprint(1)\nEOF",
        "allow",
        "",
    ),
    ("python runs a file", "Bash", "python -X utf8 x.py \"it's\" 'a\\b'", "allow", ""),
    ("a file's own -c", "Bash", 'python x.py -c "it\'s"', "allow", ""),
    ("a module's own -c", "Bash", 'python -m x -c "it\'s"', "allow", ""),
    ("bash runs a file", "Bash", 'bash x.sh -c "it\'s"', "allow", ""),
    (
        "a heredoc as a file's input",
        "Bash",
        "python x.py <<EOF\nit's\nEOF",
        "allow",
        "",
    ),
    (
        "PowerShell runs a file",
        "PowerShell",
        "powershell -ExecutionPolicy Bypass -File x.ps1 'a b'",
        "allow",
        "",
    ),
    (
        "PowerShell runs a file under a configuration",
        "PowerShell",
        "pwsh -ConfigurationName x -File '.\\a b.ps1'",
        "allow",
        "",
    ),
    ("PowerShell a version", "PowerShell", "python --version", "allow", ""),
    # texts that are no script
    ("a commit message", "Bash", 'git commit -m "it\'s a \\"fix\\""', "allow", ""),
    (
        "a heredoc for a message",
        "Bash",
        "git commit -F - <<'EOF'\nit's \"done\"\nEOF",
        "allow",
        "",
    ),
    ("a heredoc for a file", "Bash", "cat > x.py <<'EOF'\nf('x')\nEOF", "allow", ""),
    ("a count with -c", "Bash", 'grep -c "it\'s" f', "allow", ""),
    ("a query", "Bash", "psql -c \"select 'x'\"", "allow", ""),
    ("a text about python", "Bash", "echo python -c \"print('x')\"", "allow", ""),
    ("sed", "Bash", "sed -E 's/\\r$//; s/a.*b//' f", "allow", ""),
    # what the option does not see, or refuses for nothing
    (
        "another interpreter",
        "Bash",
        "perl -pe 's/\\s+$//' f",
        "allow",
        "allowed:inline-not-listed",
    ),
    (
        "an interpreter that another program starts",
        "Bash",
        "docker exec app python -c \"print('x')\"",
        "allow",
        "allowed:inline-not-listed",
    ),
    (
        "a script that a command prints",
        "Bash",
        "echo \"print('x')\" | python -",
        "allow",
        "allowed:inline-from-a-command",
    ),
    (
        "PowerShell's script without -Command",
        "Bash",
        "powershell -NoProfile \"Write-Host 'x'\"",
        "allow",
        "allowed:inline-other-form",
    ),
    (
        "PowerShell's script in braces",
        "PowerShell",
        "powershell -Command { Write-Host 'x' }",
        "allow",
        "allowed:inline-other-form",
    ),
    (
        "a heredoc that uv runs",
        "Bash",
        "uv run - <<'EOF'\nprint('x')\nEOF",
        "allow",
        "allowed:inline-other-form",
    ),
    (
        "PowerShell a script file behind -Command",
        "PowerShell",
        "powershell -NoProfile -Command .\\scripts\\build.ps1",
        "inline",
        "refused:inline-unbroken",
    ),
    (
        "a script that would have come through whole",
        "Bash",
        "python -c 'print(\"ok\")'",
        "inline",
        "refused:inline-unbroken",
    ),
]

# `python -` reads its script from standard input. Beside each call that feeds it nothing stands one
# that differs only in the feed.
_UNFED_ROWS: list[Row] = [
    ("nothing to read", "Bash", "python -", "unfed", ""),
    (
        "nothing to read, behind options and in a loop",
        "Bash",
        "for p in a b; do echo $p; python -X utf8 - 2>/dev/null; ls $p; done",
        "unfed",
        "",
    ),
    ("nothing to read, with arguments", "Bash", "python3 - a b | tee f", "unfed", ""),
    ("nothing to read, through uv", "Bash", "uv run python -", "unfed", ""),
    ("nothing to read, in a substitution", "Bash", 'echo "$(python -)"', "unfed", ""),
    ("the null device", "Bash", "python - < /dev/null", "unfed", ""),
    ("the null device of Windows", "Bash", "python - <NUL", "unfed", ""),
    ("an empty heredoc", "Bash", "python - <<'EOF'\nEOF\nls", "unfed", ""),
    ("an empty heredoc, indented", "Bash", "python - <<-EOF\n\n\tEOF", "unfed", ""),
    ("an empty here-string", "Bash", "python - <<< ''", "unfed", ""),
    (
        "nothing to read, a loop fed from the null device",
        "Bash",
        "for p in a b; do python -; done < /dev/null",
        "unfed",
        "",
    ),
    ("PowerShell nothing to read", "PowerShell", "python -", "unfed", ""),
    ("PowerShell nothing, assigned", "PowerShell", "$x = python -u -", "unfed", ""),
    (
        "PowerShell nothing, in a block",
        "PowerShell",
        "Get-ChildItem | ForEach-Object { python - $_ }",
        "unfed",
        "",
    ),
    # something feeds it
    ("a file", "Bash", "python - < x.py", "allow", ""),
    ("what a command writes", "Bash", "python - < <(cat x.py)", "allow", ""),
    ("a pipe", "Bash", "cat x.py | python -", "allow", ""),
    ("a pipe through a wrapper", "Bash", "cat x | sudo -u me python -", "allow", ""),
    ("a here-string", "Bash", 'python - <<< "$script"', "allow", ""),
    ("a heredoc", "Bash", "python - a <<EOF\nprint(1)\nEOF", "allow", ""),
    ("a heredoc without its end", "Bash", "python - <<EOF\nprint(1)", "allow", ""),
    ("a fed loop", "Bash", "for p in a; do python -; done < x.py", "allow", ""),
    ("a fed group", "Bash", "{ python -; } <<EOF\nprint(1)\nEOF", "allow", ""),
    ("fed parentheses", "Bash", "(python -) < x.py", "allow", ""),
    ("a pipe into parentheses", "Bash", "cat x.py | (python -)", "allow", ""),
    ("PowerShell a pipe", "PowerShell", "Get-Content x.py | python -", "allow", ""),
    # a pipe out of a script block of PowerShell
    *(
        (
            f"PowerShell a pipe out of {name}",
            "PowerShell",
            f"{left} | python -",
            "allow",
            "",
        )
        for name, left in (
            ("ForEach-Object", "Get-ChildItem | ForEach-Object { $_.Name }"),
            ("its short form", '1..3 | % { "print($_)" }'),
            ("a block that is called", "& { 'print(1)'; 'print(2)' }"),
            ("Where-Object", "Get-Content x | Where-Object { $_ -ne '' }"),
            ("the short form of that", "Get-Content x | ? { $_ }"),
        )
    ),
    # another place of the call feeds it, or can
    (
        "a function whose caller feeds it",
        "Bash",
        "run() { python - \"$@\"; }\nrun a <<'EOF'\nprint(1)\nEOF",
        "allow",
        "",
    ),
    (
        "a function with its keyword, fed by a pipe",
        "Bash",
        'function py { uv run python - "$@"; }; cat x.py | py a',
        "allow",
        "",
    ),
    ("a copy of what goes by", "Bash", "cat x.py | tee >(python -) > f", "allow", ""),
    ("a file that exec opens", "Bash", "exec < x.py; python -", "allow", ""),
    ("a descriptor that exec opens", "Bash", "exec 3< x.py; python - <&3", "allow", ""),
    ("exec opens a file to write", "Bash", "exec > f; python -", "unfed", ""),
    ("exec opens the null device", "Bash", "exec < /dev/null; python -", "unfed", ""),
    (
        "a heredoc after a shift",
        "Bash",
        "((x = 1 << 2)); python - <<EOF\nprint(1)\nEOF",
        "allow",
        "",
    ),
    # another program's dash, and a text
    ("another program's dash", "Bash", "cat - ; python x.py -", "allow", ""),
    ("a module's dash", "Bash", "python -mjson.tool -", "allow", ""),
    ("a text about a dash", "Bash", 'echo "python -"', "allow", ""),
    # what is not seen, or refused for nothing
    ("a prompt", "Bash", "python", "allow", "allowed:unfed-other-form"),
    ("bash with a dash", "Bash", "bash - x.sh", "allow", "allowed:unfed-other-form"),
    (
        "nothing to read after a fed loop",
        "Bash",
        "for p in a; do cat; done < f; python -",
        "allow",
        "allowed:unfed-other-form",
    ),
    *(
        (f"nothing to read, {name}", tool, command, "allow", "allowed:unfed-other-form")
        for name, tool, command in (
            ("behind another runner", "Bash", "uvx python -"),
            ("through a pipe", "Bash", ": | python -"),
            ("a heredoc with a comment", "Bash", "python - <<EOF\n# later\nEOF"),
            ("PowerShell, through a pipe", "PowerShell", "$null | python -"),
        )
    ),
    (
        "another descriptor",
        "Bash",
        "python - <&3",
        "unfed",
        "refused:unfed-fed-from-afar",
    ),
    (
        "a pipe into a group that begins with another command",
        "Bash",
        "cat x.py | { date; python -; }",
        "unfed",
        "refused:unfed-fed-from-afar",
    ),
]

_PIPED_ROWS: list[Row] = [
    ("a check into tail", "Bash", "pytest -q | tail -5", "piped", ""),
    ("a check with its errors", "Bash", "pytest 2>&1 | grep -v ok", "piped", ""),
    ("a check into |&", "Bash", "npm test |& head", "piped", ""),
    ("a check over two lines", "Bash", "npm test |\n  tail -5", "piped", ""),
    ("a check after a move", "Bash", "ls && pytest | tail", "piped", ""),
    ("a check in a subshell", "Bash", "(ls; pytest | tail)", "piped", ""),
    ("a check in a string", "Bash", 'echo "$(pytest | tail -1)"', "piped", ""),
    ("a check by its path", "Bash", ".venv/bin/pytest | tail", "piped", ""),
    ("a check behind a variable", "Bash", "ls; A=1 pytest | tail", "piped", ""),
    ("a check behind a wrapper", "Bash", "timeout 60 pytest | tail", "piped", ""),
    (
        "a check with options between its words",
        "Bash",
        "uv run --no-sync --with x pytest -q | tail",
        "piped",
        "",
    ),
    ("a check that is a module", "Bash", "python -X dev -m pytest | tail", "piped", ""),
    (
        "PowerShell a check into Select-Object",
        "PowerShell",
        "dotnet build | Select-Object -Last 5",
        "piped",
        "",
    ),
    (
        "PowerShell a check into a block",
        "PowerShell",
        "$r = DotNet.exe build -c Release 2>&1 | ? { $_ -match 'error' }",
        "piped",
        "",
    ),
    ("PowerShell a check into sls", "PowerShell", "npm test | sls fail", "piped", ""),
    ("a check behind a signal", "Bash", "timeout -s KILL 9 pytest | tail", "piped", ""),
    (
        "PowerShell a check made one text on its way",
        "PowerShell",
        "npm test | Out-String -Stream | Select-String fail",
        "piped",
        "",
    ),
    (
        "a check that is listed as a dry run",
        "Bash",
        "npm publish --tag next --dry-run | tail",
        "piped",
        "",
    ),
    # a check that only asks
    *(
        (f"{check} {asks}", "Bash", f"{check} {asks} | head", "allow", "")
        for check, asks in (
            ("pytest", "-h"),
            ("pytest", "-V"),
            ("pytest -q", "--collect-only"),
            ("pytest", "--co"),
            ("pytest", "--fixtures"),
            ("pytest", "--markers"),
            ("npm test --", "--listTests"),
            ("npm test --", "--list-tests"),
            ("npm test --", "--dry-run"),
        )
    ),
    # a check whose result is read, and other pipes
    ("a check into a file", "Bash", "pytest > f 2>&1; rc=$?; tail f", "allow", ""),
    ("a check, then a filter", "Bash", "pytest && ls | tail", "allow", ""),
    ("a check with pipefail", "Bash", "set -o pipefail; pytest | tail", "allow", ""),
    ("a command nobody listed", "Bash", "npm run lint | tail", "allow", ""),
    ("a listed word as an argument", "Bash", "ls tests/pytest | tail", "allow", ""),
    ("a filter in front of a check", "Bash", "cat f | pytest", "allow", ""),
    ("the help of a check", "Bash", "pytest --help | grep x", "allow", ""),
    ("the version of a check", "Bash", "pytest --version | head -1", "allow", ""),
    ("a text about a check", "Bash", "echo 'pytest | tail'", "allow", ""),
    (
        "PowerShell a check whose exit code is read",
        "PowerShell",
        "npm test | Select-Object -Last 5; $LASTEXITCODE",
        "allow",
        "",
    ),
    (
        "PowerShell a check cut short, whose exit code is read",
        "PowerShell",
        "npm test | select -First 5; $LASTEXITCODE",
        "piped",
        "",
    ),
    *(
        (
            f"PowerShell a check cut short by {first}, whose exit code is read",
            "PowerShell",
            f"npm test | select {first} 5; $LASTEXITCODE",
            "piped",
            "",
        )
        for first in ("-f", "-fi")
    ),
    # what the option does not see, or refuses for nothing
    (
        "a check into a program of its own",
        "Bash",
        "pytest | python count.py",
        "allow",
        "allowed:piped-to-a-program",
    ),
    (
        "a check with one more program before the filter",
        "Bash",
        "npm test | ts | tail",
        "allow",
        "allowed:piped-through-another",
    ),
    (
        "a check in a group before the pipe",
        "Bash",
        "(ls; pytest) | tail",
        "allow",
        "allowed:piped-group",
    ),
    (
        "a check whose whole output is kept",
        "Bash",
        "pytest | tee log",
        "piped",
        "refused:piped-kept",
    ),
]

_COMMAND_ROWS: list[Row] = _LOGIN_ROWS + _INLINE_ROWS + _UNFED_ROWS + _PIPED_ROWS


@pytest.mark.parametrize("row", _COMMAND_ROWS, ids=[row[0] for row in _COMMAND_ROWS])
def test_the_three_options_decide_each_command(row: Row, tmp_path: Path) -> None:
    _name, tool, command, want, _limit = row
    _write_config(tmp_path, json.dumps(_COMMANDS_ON))
    assert _family(_decide_in(tmp_path, tool, command)) == want, command


def test_each_of_the_three_options_is_off_until_its_own_key_is_on(
    tmp_path: Path,
) -> None:
    """With `enabled` alone, with the three keys at their off values, and with the other two on, a
    refused row is no refusal of that option."""
    off: dict[str, Any] = {_LOGIN_KEY: False, _INLINE_KEY: False, _PIPED_KEY: []}
    families_of = {
        _LOGIN_KEY: ("login",),
        _INLINE_KEY: ("inline", "unfed"),
        _PIPED_KEY: ("piped",),
    }
    for key, value in off.items():
        for config in (
            _LAX_CONFIG,
            {**_LAX_CONFIG, **off},
            {**_COMMANDS_ON, key: value},
        ):
            _write_config(tmp_path, json.dumps(config))
            for name, tool, command, want, _limit in _COMMAND_ROWS:
                got = _family(_decide_in(tmp_path, tool, command))
                assert got not in families_of[key], (name, config)
                assert want != "allow" or got == "allow", (name, config)


def test_the_table_of_the_three_options_states_its_surface() -> None:
    names = [row[0] for row in _COMMAND_ROWS]
    assert len(set(names)) == len(names)
    for rows, family in (
        (_LOGIN_ROWS, "login"),
        (_INLINE_ROWS, "inline"),
        (_UNFED_ROWS, "unfed"),
        (_PIPED_ROWS, "piped"),
    ):
        said = Counter((row[1], row[3]) for row in rows)
        assert {decision for _tool, decision in said} == {family, "allow"}
        assert min(said[(tool, family)] for tool in ("Bash", "PowerShell")) >= 3
        assert min(said[(tool, "allow")] for tool in ("Bash", "PowerShell")) >= 1
    for row in _COMMAND_ROWS:
        assert not row[4].startswith("allowed:") or row[3] == "allow"
        assert not row[4].startswith("refused:") or row[3] != "allow"


def test_a_stored_login_is_named_before_the_older_families(tmp_path: Path) -> None:
    """The text on a leading assignment says to inline the value, which is no advice for a token."""
    command = "TOKEN=$(gh auth token) make"
    _write_config(tmp_path, json.dumps(_COMMANDS_ON))
    assert _family(_decide_in(tmp_path, "Bash", command)) == "login"
    _write_config(tmp_path, json.dumps(_LAX_CONFIG))
    assert _family(_decide_in(tmp_path, "Bash", command)) == "assign"


@pytest.mark.parametrize(
    "value", [True, "pytest", [""], ["  "], [5], [["pytest"]], {"pytest": True}]
)
def test_the_listed_checks_are_a_list_of_commands(value: Any, tmp_path: Path) -> None:
    _write_config(tmp_path, json.dumps({"enabled": True, _PIPED_KEY: value}))
    out = _decide_in(tmp_path, "Bash", "cd /x")
    assert _family(out) == "warn"
    assert _PIPED_KEY in json.loads(out)["systemMessage"]


@pytest.mark.parametrize(
    ("command", "phrases"),
    [
        ("gh auth token", ("signs in", "for this one task", "leave the step undone")),
        ("python -c \"f('x')\"", ("run it by its path", "file tool", "-File in place")),
        ("python -", ("has run nothing", "run it by its path", "< <file>")),
        ("pytest | tail", ("> <file> 2>&1; rc=$?", "$LASTEXITCODE", "filter's result")),
    ],
)
def test_a_denial_of_the_three_options_names_the_way_left(
    command: str, phrases: tuple[str, ...], tmp_path: Path
) -> None:
    _write_config(tmp_path, json.dumps(_COMMANDS_ON))
    reason = _reason(_decide_in(tmp_path, "Bash", command))
    assert not [phrase for phrase in phrases if phrase not in reason], reason


def test_a_printed_line_that_keeps_a_result_also_prints_it() -> None:
    """`<command> > <file> 2>&1; rc=$?` sent as one call prints nothing and ends with 0, whatever the
    command said. So each place that prints it goes on to print the result."""
    texts = cast(dict[str, str], _hook()._TEXTS)
    pages = {
        **texts,
        "header": _header(),
        "README": _README.read_text(encoding="utf-8"),
    }
    kept = {
        name: re.findall(r"; rc=\$\?(.{0,17})", " ".join(page.split()))
        for name, page in pages.items()
    }
    assert {name for name, found in kept.items() if found} == {
        *("status", "pipestatus", "piped", "header", "README")
    }
    for name, found in kept.items():
        for after in found:
            assert after.startswith(('; echo "exit $rc"', " and then print")), name


def test_the_way_left_for_a_piped_check_passes(tmp_path: Path) -> None:
    _write_config(tmp_path, json.dumps(_COMMANDS_ON))
    for tool, command in (
        ("Bash", "pytest > f 2>&1; rc=$?; tail -5 f; echo $rc"),
        ("PowerShell", "npm test > f; $LASTEXITCODE; Get-Content f -Tail 5"),
    ):
        assert _family(_decide_in(tmp_path, tool, command)) == "allow", command


@pytest.mark.parametrize(
    "row", [_LOGIN_ROWS[0], _INLINE_ROWS[0], _UNFED_ROWS[0], _PIPED_ROWS[0]]
)
def test_each_of_the_three_options_refuses_in_a_process_of_its_own(
    row: Row, tmp_path: Path
) -> None:
    _write_config(tmp_path, json.dumps(_COMMANDS_ON))
    done = _script(_payload(row[1], row[2], tmp_path), tmp_path)
    assert done.returncode == 0, done.stderr
    assert _family(done.stdout.decode("ascii")) == row[3]


_COMMAND_HOSTILE: list[tuple[str, str, str]] = [
    *((name, "Bash", command) for name, command in _MISREAD_HOSTILE),
    ("a long word before a slash", "Bash", "a" * 60_000 + "/ | tail"),
    ("options of an interpreter", "Bash", "python " + "-B " * 60_000 + "x.py"),
    ("interpreters with nothing", "Bash", "python -; " * 10_000 + "}" * 20_000),
    ("a blank heredoc", "Bash", "python - <<A\n" + " \n" * 60_000 + "A"),
    ("wrappers", "Bash", "env " * 40_000 + "ls"),
    ("filters", "Bash", "sort | " * 20_000 + "tail"),
    ("heredocs of one line", "Bash", "python <<A; " * 5_000 + "\n" + "x" * 60_000),
    (
        "heredocs of one command",
        "Bash",
        "python" + " <<A" * 8_000 + "\n" + "x" * 60_000,
    ),
    ("strings in PowerShell", "PowerShell", '"$(" ' * 20_000),
    ("substitutions in PowerShell", "PowerShell", '"$(a)" ' * 20_000),
    ("parentheses in PowerShell", "PowerShell", "(" * 60_000 + "ls"),
    ("words in PowerShell", "PowerShell", "$a = (b) " * 10_000),
]


@pytest.mark.parametrize(
    ("name", "tool", "command"),
    _COMMAND_HOSTILE,
    ids=[row[0] for row in _COMMAND_HOSTILE],
)
def test_a_hostile_command_is_read_by_the_three_options_in_bounded_time(
    name: str, tool: str, command: str, tmp_path: Path
) -> None:
    _write_config(tmp_path, json.dumps(_COMMANDS_ON))
    started = time.perf_counter()
    _decide_in(tmp_path, tool, command)
    elapsed = time.perf_counter() - started
    assert elapsed < _SCRIPT_BOUND, f"{name}: {elapsed:.2f}s, {len(command)} long"


# --------------------------------------------- a commit or a push that tells git to run no hook

# Row = (name, tool, command, what the hook says with the option on, limit). Each call is made in the repository
# `hooked`, which has the hooks in its git folder, but for those in `_SKIP_FROM`. What the others are, the fixture
# `repositories` says; their paths stand in the places of `{own}` and the like.
_SKIP_FROM = {"a move to a repository with hooks before": "bare_of_hooks"}
_SKIP_ROWS: list[Row] = [
    ("a commit, the long option", "Bash", "git commit --no-verify -m x", "skip", ""),
    (
        "a commit, behind the message",
        "Bash",
        "git commit -m 'a b' --no-verify",
        "skip",
        "",
    ),
    ("a commit, the option cut short", "Bash", "git commit --no-veri -m x", "skip", ""),
    ("a commit, the letter", "Bash", "git commit -n -m x", "skip", ""),
    ("a commit, the letter among others", "Bash", "git commit -anm x", "skip", ""),
    (
        "a commit, behind a letter with a value",
        "Bash",
        "git commit -am 'x' -n",
        "skip",
        "",
    ),
    (
        "a commit, its message from a heredoc",
        "Bash",
        "git commit -n -F - <<'EOF'\nx\nEOF",
        "skip",
        "",
    ),
    (
        "a commit without a hooks folder",
        "Bash",
        "git -c core.hooksPath=/dev/null commit -m x",
        "skip",
        "",
    ),
    (
        "a commit, the setting empty",
        "Bash",
        "git -c core.hookspath= commit -m x",
        "skip",
        "",
    ),
    (
        "a commit, the setting twice",
        "Bash",
        "git -c core.hooksPath=.git/hooks -c core.hooksPath=/dev/null commit -m x",
        "skip",
        "",
    ),
    ("a push, the long option", "Bash", "git push --no-verify", "skip", ""),
    (
        "a push, behind its words",
        "Bash",
        "git push origin main --no-verify",
        "skip",
        "",
    ),
    (
        "a push with another hooks folder",
        "Bash",
        "git -c core.hooksPath=.other push",
        "skip",
        "",
    ),
    ("a commit after a command", "Bash", "ls && git commit -n -m x", "skip", ""),
    ("a commit in a subshell", "Bash", "(git commit -n -m x)", "skip", ""),
    ("a commit behind a wrapper", "Bash", "timeout 60 git commit -n -m x", "skip", ""),
    ("a commit by git's path", "Bash", "/usr/bin/git commit -n -m x", "skip", ""),
    ("a commit from a subfolder", "Bash", "git -C docs commit -n -m x", "skip", ""),
    (
        "a commit, two folders deep",
        "Bash",
        "git -C docs -C deep commit -n -m x",
        "skip",
        "",
    ),
    ("a linked worktree", "Bash", "git -C {worktree} commit -n -m x", "skip", ""),
    (
        "a commit, an option of git with a value before it",
        "Bash",
        "git --namespace a --attr-source HEAD commit -n -m x",
        "skip",
        "",
    ),
    (
        "a hooks folder in the settings",
        "Bash",
        "git -C {own}/docs commit -n -m x",
        "skip",
        "",
    ),
    (
        "the settings' folder left for another",
        "Bash",
        "git -C {own} -c core.hooksPath=.git/hooks commit -m x",
        "skip",
        "",
    ),
    ("PowerShell a commit", "PowerShell", "git commit --no-verify -m x", "skip", ""),
    (
        "PowerShell a commit, the letter",
        "PowerShell",
        "git.exe commit -n -m 'a b'",
        "skip",
        "",
    ),
    ("PowerShell a push", "PowerShell", "$r = git push --no-verify 2>&1", "skip", ""),
    (
        "PowerShell a commit without a hooks folder",
        "PowerShell",
        "git -c core.hooksPath=NUL commit -m x",
        "skip",
        "",
    ),
    # nothing is skipped
    ("a plain commit", "Bash", "git commit -m x && git push", "allow", ""),
    ("a message that is the letter", "Bash", "git commit -m -n", "allow", ""),
    ("a message that begins with the letter", "Bash", "git commit -mno", "allow", ""),
    (
        "a message behind the long option that begins with a dash",
        "Bash",
        'git commit --message "- a new line"',
        "allow",
        "",
    ),
    ("no untracked files", "Bash", "git commit -uno -m x", "allow", ""),
    (
        "a message about the option",
        "Bash",
        "git commit -m 'no --no-verify'",
        "allow",
        "",
    ),
    (
        "a heredoc about the option",
        "Bash",
        "git commit -F - <<'EOF'\ngit commit --no-verify\nEOF",
        "allow",
        "",
    ),
    ("a file of that name", "Bash", "git commit -m x -- -n", "allow", ""),
    (
        "another option that begins so",
        "Bash",
        "git commit --no-edit --amend",
        "allow",
        "",
    ),
    ("a push that is a dry run", "Bash", "git push -n origin main", "allow", ""),
    ("another command with the letter", "Bash", "git log -n 5", "allow", ""),
    ("a text about a commit", "Bash", "echo 'git commit --no-verify'", "allow", ""),
    (
        "the hooks folder that is in force",
        "Bash",
        "git -C {own} -c core.hooksPath=.githooks commit -m x",
        "allow",
        "",
    ),
    ("no hook is there", "Bash", "git -C {bare_of_hooks} commit -n -m x", "allow", ""),
    (
        "no hook for a push is there",
        "Bash",
        "git -C {own} push --no-verify",
        "allow",
        "",
    ),
    ("no repository", "Bash", "git -C .. commit -n -m x", "allow", ""),
    ("PowerShell a plain commit", "PowerShell", "git commit -m '-n'", "allow", ""),
    # what the option does not see
    (
        "a merge that skips its hook",
        "Bash",
        "git merge --no-verify side",
        "allow",
        "allowed:skipped-other-command",
    ),
    (
        "an alias of a commit",
        "Bash",
        "git ci -n -m x",
        "allow",
        "allowed:skipped-other-command",
    ),
    (
        "a commit in a string",
        "Bash",
        'bash -c "git commit -n -m x"',
        "allow",
        "allowed:skipped-other-command",
    ),
    (
        "PowerShell a commit in a string",
        "PowerShell",
        'cmd /c "git commit -n -m x"',
        "allow",
        "allowed:skipped-other-command",
    ),
    (
        "a commit behind a program outside the list",
        "Bash",
        "stdbuf -oL git commit -n -m x",
        "allow",
        "allowed:skipped-other-command",
    ),
    (
        "the option out of a variable",
        "PowerShell",
        "$o = '--no-verify'; git commit $o -m x",
        "allow",
        "allowed:skipped-by-a-switch",
    ),
    (
        "the switch of a hook manager",
        "Bash",
        "ls && HUSKY=0 git commit -m x",
        "allow",
        "allowed:skipped-by-a-switch",
    ),
    (
        "the setting, changed before",
        "Bash",
        "git config core.hooksPath /dev/null && git commit -m x",
        "allow",
        "allowed:skipped-by-a-switch",
    ),
    (
        "the setting out of a variable",
        "Bash",
        "git --config-env=core.hooksPath=NONE commit -m x",
        "allow",
        "allowed:skipped-by-a-switch",
    ),
    (
        "a folder in a variable",
        "Bash",
        'git -C "$R" commit -n -m x',
        "allow",
        "allowed:skipped-folder-not-known",
    ),
    (
        "a move to a repository with hooks before",
        "Bash",
        "cd ../../hooked/top && git commit -n -m x",
        "allow",
        "allowed:skipped-folder-not-known",
    ),
    (
        "a hooks folder in the person's own settings",
        "Bash",
        "git -C {by_the_person} commit -n -m x",
        "allow",
        "allowed:skipped-hook-not-seen",
    ),
    # what it refuses although nothing is lost by the skip
    (
        "a hook that has nothing to do",
        "Bash",
        "git -C {idle} push --no-verify",
        "skip",
        "refused:skipped-idle-hook",
    ),
]


def _git_ok(folder: Path, *args: str) -> str:
    who = ("-c", "user.name=T", "-c", "user.email=t@example.invalid")
    done = subprocess.run(
        ["git", *who, *args], cwd=folder, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def _add_hooks(folder: Path, *names: str) -> None:
    """Hooks that say that they ran, in a file above the repository."""
    folder.mkdir(parents=True, exist_ok=True)
    ran = (folder.parents[1] / "ran.txt").as_posix()
    for name in names:
        hook = folder / name
        hook.write_text(f"#!/bin/sh\necho {name} >> '{ran}'\n", newline="\n")
        hook.chmod(0o755)


@pytest.fixture(scope="module")
def repositories(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Made by git: `hooked` has the three hooks in its git folder; `worktree` is linked to it; the settings
    of `own` name a hooks folder of its own, without a hook for a push; `bare_of_hooks` has the samples
    that git puts there; the hooks of `by_the_person` lie in a folder that only global settings name; and
    `idle` has a hook for a push that does nothing."""
    base = tmp_path_factory.mktemp("repositories")
    found: dict[str, Path] = {}
    for name in ("hooked", "own", "bare_of_hooks", "by_the_person", "idle"):
        found[name] = base / name / "top"
        (found[name] / "docs" / "deep").mkdir(parents=True)
        _git_ok(found[name], "init", "-q", "-b", "main")
        _git_ok(found[name], "commit", "-q", "--allow-empty", "-m", "first")
    assert (found["bare_of_hooks"] / ".git/hooks/pre-commit.sample").is_file()
    found["worktree"] = base / "worktree"
    _git_ok(found["hooked"], "worktree", "add", "-q", str(found["worktree"]))
    _add_hooks(
        found["hooked"] / ".git" / "hooks", "pre-commit", "commit-msg", "pre-push"
    )
    _git_ok(found["own"], "config", "core.hooksPath", ".githooks")
    _add_hooks(found["own"] / ".githooks", "pre-commit")
    idle = found["idle"] / ".git" / "hooks" / "pre-push"
    idle.write_text("#!/bin/sh\nexit 0\n", newline="\n")
    idle.chmod(0o755)
    return found


def _skip_verdict(
    repositories: dict[str, Path],
    project: Path,
    tool: str,
    command: str,
    start: str = "hooked",
) -> str:
    """What the hook prints for `command`, in a session of `project` whose shell stands in `start`."""
    for name, folder in repositories.items():
        command = command.replace(f"{{{name}}}", folder.as_posix())
    return _real_decide(
        _payload(tool, command, repositories[start]),
        {"CLAUDE_PROJECT_DIR": str(project)},
    )


_SKIP_ON = json.dumps({"enabled": True, _SKIP_KEY: True})


@pytest.mark.parametrize("row", _SKIP_ROWS, ids=[row[0] for row in _SKIP_ROWS])
def test_a_call_that_skips_a_git_hook_is_refused_where_one_is_installed(
    row: Row, repositories: dict[str, Path], tmp_path: Path
) -> None:
    name, tool, command, want, _limit = row
    _write_config(tmp_path, _SKIP_ON)
    start = _SKIP_FROM.get(name, "hooked")
    assert _family(_skip_verdict(repositories, tmp_path, tool, command, start)) == want


def test_the_option_on_git_hooks_is_off_until_its_key_is_on(
    repositories: dict[str, Path], tmp_path: Path
) -> None:
    for config in (
        _LAX_CONFIG,
        {**_LAX_CONFIG, _SKIP_KEY: False},
        {_SKIP_KEY: True},
        _COMMANDS_ON,
    ):
        _write_config(tmp_path, json.dumps(config))
        for name, tool, command, _want, _limit in _SKIP_ROWS:
            said = _family(_skip_verdict(repositories, tmp_path, tool, command))
            assert said != "skip", (name, config)


@pytest.mark.parametrize(
    ("args", "skips"),
    [
        (["commit", "--no-verify", "-m", "x"], True),
        (["commit", "--no-veri", "-m", "x"], True),
        (["commit", "-n", "-m", "x"], True),
        (["commit", "-anm", "x"], True),
        (["-c", "core.hookspath=", "commit", "-m", "x"], True),
        (["-c", "core.hooksPath=.other", "commit", "-m", "x"], True),
        (["commit", "-m", "-n"], False),
        (["commit", "-mno"], False),
        (["commit", "-uno", "-m", "x"], False),
        (["push", "--no-verify", "../remote.git", "main"], True),
        (["push", "-n", "../remote.git", "main"], False),
    ],
)
def test_git_itself_passes_over_the_hook_in_each_refused_form(
    args: list[str], skips: bool, tmp_path: Path
) -> None:
    """And runs it in the forms that hold the letter and mean something else."""
    top = tmp_path / "repository"
    top.mkdir()
    _git_ok(tmp_path, "init", "-q", "--bare", "remote.git")
    _git_ok(top, "init", "-q", "-b", "main")
    _git_ok(top, "commit", "-q", "--allow-empty", "-m", "first")
    _add_hooks(top / ".git" / "hooks", "pre-commit", "commit-msg", "pre-push")
    (top / "a.md").write_text("one\n")
    _git_ok(top, "add", "a.md")
    _git_ok(top, *args)
    ran = top / "ran.txt"
    assert ran.exists() is not skips, args
    project = tmp_path / "project"
    _write_config(project, _SKIP_ON)
    said = _real_decide(
        _payload("Bash", " ".join(["git", *args]), top),
        {"CLAUDE_PROJECT_DIR": str(project)},
    )
    assert _family(said) == ("skip" if skips else "allow")


def test_a_refusal_names_the_hooks_and_the_way_left(
    repositories: dict[str, Path], tmp_path: Path
) -> None:
    """An agent that is refused sends the same call without the option, and that one passes."""
    _write_config(tmp_path, _SKIP_ON)
    for command, hooks in (
        ("git commit --no-verify -m x", "pre-commit and commit-msg"),
        ("git push --no-verify", "pre-push"),
        ("git -C {own} commit -n -m x", "pre-commit"),
    ):
        reason = _reason(_skip_verdict(repositories, tmp_path, "Bash", command))
        assert reason.endswith(f" Installed here: {hooks}."), reason
        for phrase in ("the same command without it", "repair what it names"):
            assert phrase in reason, phrase
        assert "tell the person" in reason
        left = command.replace(" --no-verify", "").replace(" -n ", " ")
        assert _skip_verdict(repositories, tmp_path, "Bash", left) == ""


@pytest.mark.skipif(
    os.name == "nt", reason="git on Windows runs a hook without that mark"
)
def test_a_hook_that_git_would_not_run_is_none(tmp_path: Path) -> None:
    """git passes over a file that is not executable and says so."""
    top = tmp_path / "repository"
    top.mkdir()
    _git_ok(top, "init", "-q")
    _add_hooks(top / ".git" / "hooks", "pre-commit")
    _write_config(top, _SKIP_ON)
    assert _family(_decide_in(top, "Bash", "git commit -n -m x")) == "skip"
    (top / ".git" / "hooks" / "pre-commit").chmod(0o644)
    assert _decide_in(top, "Bash", "git commit -n -m x") == ""


def test_the_last_hooks_folder_of_the_settings_counts_in_quotes_and_in_the_home_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As git reads them: the last of two lines, without the quotes, and `~` for the home folder."""
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    _add_hooks(tmp_path / "home" / "my #hooks", "pre-commit")
    top = tmp_path / "repository"
    top.mkdir()
    _git_ok(top, "init", "-q")
    _git_ok(top, "config", "core.hooksPath", ".nothing")
    _git_ok(top, "config", "--add", "core.hooksPath", "~/my #hooks")
    assert '"~/my #hooks"' in (top / ".git" / "config").read_text(encoding="utf-8")
    _write_config(top, _SKIP_ON)
    assert _family(_decide_in(top, "Bash", "git commit -n -m x")) == "skip"


@pytest.mark.skipif(
    os.name != "nt", reason="only Windows has the drive as Git Bash spells it"
)
def test_a_folder_as_git_bash_spells_it_is_found(
    repositories: dict[str, Path], tmp_path: Path
) -> None:
    _write_config(tmp_path, _SKIP_ON)
    drive, _, rest = repositories["hooked"].as_posix().partition(":")
    command = f"git -C /{drive.lower()}{rest} commit -n -m x"
    said = _skip_verdict(repositories, tmp_path, "Bash", command, "bare_of_hooks")
    assert _family(said) == "skip"


def test_a_folder_of_one_letter_in_a_path_is_no_drive(tmp_path: Path) -> None:
    """`-C libs/a`, and the same from the drive on: only a `/c` at the beginning is a drive of Git Bash. Read as
    one, the path leads nowhere, and the hooks of the repository around it are asked."""
    _write_config(tmp_path, _SKIP_ON)
    outer = tmp_path / "x" / "outer"
    for name, hooks in (("libs/a", ("pre-commit",)), ("libs/b", ())):
        inner = outer / name
        inner.mkdir(parents=True)
        _git_ok(inner, "init", "-q")
        _add_hooks(inner / ".git" / "hooks", *hooks)
    _git_ok(outer, "init", "-q")
    _add_hooks(outer / ".git" / "hooks", "commit-msg")
    for folder, want in (("libs/a", "pre-commit."), ("libs/b", "")):
        for spelled in (folder, (outer / folder).as_posix()):
            call = _payload("Bash", f"git -C {spelled} commit -n -m x", outer)
            said = _real_decide(call, {"CLAUDE_PROJECT_DIR": str(tmp_path)})
            assert (_reason(said) if said else "").endswith(want), spelled
            assert bool(said) is bool(want), spelled


@pytest.mark.skipif(
    os.name != "nt", reason="only Windows opens another computer behind two slashes"
)
@pytest.mark.parametrize(
    "folder", ["//other/share", "'\\\\other\\share'", "//./pipe/x"]
)
def test_a_folder_on_another_computer_is_not_opened(
    folder: str,
    repositories: dict[str, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The hook runs before anybody has allowed the call, and Windows sends the person's name and a proof
    of the password to a computer whose folder is opened."""
    _write_config(tmp_path, _SKIP_ON)
    opened: list[str] = []
    far = ("//", "\\\\")
    for name in ("isdir", "isfile"):
        real = getattr(os.path, name)

        def look(path: str, real: Callable[[str], bool] = real) -> bool:
            opened.append(str(path))
            return not str(path).startswith(far) and real(path)

        monkeypatch.setattr(os.path, name, look)
    for option in (f"-C {folder}", f"-C docs -C {folder}", f"-C {folder} -C sub"):
        command = f"git {option} commit -n -m x"
        assert _skip_verdict(repositories, tmp_path, "Bash", command) == ""
    assert opened, "the recorder saw nothing at all"
    assert not [path for path in opened if path.startswith(far)]


@pytest.mark.skipif(
    os.name != "nt", reason="only Windows opens another computer behind two slashes"
)
@pytest.mark.parametrize("file", ["settings", "pointer"])
def test_a_repository_that_leads_to_another_computer_is_not_followed(
    file: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same reason holds for what the repository's own files name: an unpacked folder can bring them along."""
    top = tmp_path / "unpacked"
    top.mkdir()
    if file == "settings":
        (top / ".git").mkdir()
        (top / ".git" / "config").write_text("[core]\n\thooksPath = //other/share\n")
    else:
        (top / ".git").write_text("gitdir: //other/share\n")
    _write_config(tmp_path, _SKIP_ON)
    opened: list[str] = []
    for module, name in ((os.path, "isdir"), (os.path, "isfile"), (os, "open")):
        real = getattr(module, name)

        def look(path: Any, *rest: Any, real: Callable[..., Any] = real) -> Any:
            opened.append(str(path))
            if str(path).startswith(("//", "\\\\")):
                raise FileNotFoundError(str(path))
            return real(path, *rest)

        monkeypatch.setattr(module, name, look)
    call = _payload("Bash", "git commit -n -m x", top)
    assert _real_decide(call, {"CLAUDE_PROJECT_DIR": str(tmp_path)}) == ""
    assert opened, "the recorder saw nothing at all"
    assert not [path for path in opened if path.startswith(("//", "\\\\"))]


@pytest.mark.parametrize(
    "pointer",
    [b"", b"gitdir: ", b"gitdir: ../nowhere\n", b"\xff\xfe\0", b"gitdir: a\0b\n"],
)
def test_a_git_folder_that_cannot_be_read_lets_the_call_pass(
    pointer: bytes, tmp_path: Path
) -> None:
    """The guard says nothing of a repository that it cannot read, and git will say it by itself."""
    top = tmp_path / "repository"
    top.mkdir()
    (top / ".git").write_bytes(pointer)
    _write_config(top, _SKIP_ON)
    assert _decide_in(top, "Bash", "git commit -n -m x") == ""


def test_a_skipped_hook_is_refused_in_a_process_of_its_own(
    repositories: dict[str, Path], tmp_path: Path
) -> None:
    _write_config(tmp_path, _SKIP_ON)
    call = _payload("Bash", "git commit -n -m x", repositories["hooked"])
    done = _script(call, tmp_path)
    assert (done.returncode, done.stderr) == (0, b"")
    assert _family(done.stdout.decode("ascii")) == "skip"


def _script(
    stdin: bytes,
    project: Path | None,
    env: Mapping[str, str] | None = None,
    timeout: float = 60,
) -> "subprocess.CompletedProcess[bytes]":
    """Run the hook the way the harness does: a process that reads stdin and prints JSON or nothing."""
    base = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    base["PYTHONDONTWRITEBYTECODE"] = "1"
    if project is not None:
        base["CLAUDE_PROJECT_DIR"] = str(project)
    base.update(env or {})
    return subprocess.run(
        [sys.executable, "-B", str(_HOOK)],
        input=stdin,
        capture_output=True,
        env=base,
        cwd=project,
        timeout=timeout,
        check=False,
    )


def test_a_denial_is_one_json_object_and_nothing_else(tmp_path: Path) -> None:
    _write_config(tmp_path, json.dumps({"enabled": True}))
    proc = _script(_payload("Bash", "cd /x && ls", tmp_path), tmp_path)
    assert (proc.returncode, proc.stderr) == (0, b""), (
        "the decision is the reply, never the exit code"
    )
    text = proc.stdout.decode("ascii")
    reply = cast(dict[str, Any], json.loads(text))
    assert set(reply) == {"hookSpecificOutput"}
    inner = cast(dict[str, Any], reply["hookSpecificOutput"])
    assert set(inner) == {
        "hookEventName",
        "permissionDecision",
        "permissionDecisionReason",
    }
    assert (
        inner["hookEventName"] == "PreToolUse" and inner["permissionDecision"] == "deny"
    )
    assert text.strip() == text, "nothing around the object but the object"


def test_an_allowed_call_prints_nothing_and_exits_zero(tmp_path: Path) -> None:
    _write_config(tmp_path, json.dumps({"enabled": True}))
    proc = _script(_payload("Bash", "ls -la", tmp_path), tmp_path)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, b"", b"")


def test_a_project_with_no_file_prints_nothing(tmp_path: Path) -> None:
    proc = _script(_payload("Bash", "cd /x && FOO=bar ls", tmp_path), tmp_path)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, b"", b"")


def test_an_unusable_file_prints_one_message_object_and_exits_zero(
    tmp_path: Path,
) -> None:
    _write_config(tmp_path, "{ nope")
    proc = _script(_payload("Bash", "cd /x", tmp_path), tmp_path)
    assert (proc.returncode, proc.stderr) == (0, b"")
    reply = cast(dict[str, Any], json.loads(proc.stdout.decode("ascii")))
    assert set(reply) == {"systemMessage"}


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize(
    ("config", "command", "family"),
    [
        pytest.param(_LAX_CONFIG, "cd /x", "move", id="a move"),
        pytest.param(_MISREAD_ON, "make | tail; echo $?", "status", id="a misread"),
    ],
)
def test_a_named_pipe_in_place_of_the_switch_file_does_not_hold_the_call(
    config: dict[str, Any], command: str, family: str, tmp_path: Path
) -> None:
    """A hook that waits for the pipe's writer holds every shell call until the host kills it, 10
    seconds later. The pipe gets the warning a folder in its place gets. The control is a regular
    file, read whole whatever its size."""
    call = _payload("Bash", command, tmp_path)
    switch = _write_config(tmp_path, json.dumps(config) + " " * 100_000)
    assert _family(_script(call, tmp_path).stdout.decode("ascii")) == family
    switch.unlink()
    switch.mkdir()
    folder = _script(call, tmp_path).stdout.decode("ascii")
    assert _family(folder) == "warn"
    switch.rmdir()
    os.mkfifo(switch)
    proc = _script(call, tmp_path, timeout=10)
    assert (proc.returncode, proc.stderr) == (0, b"")
    assert proc.stdout.decode("ascii") == folder


@pytest.mark.parametrize(
    "stdin",
    [
        pytest.param(b"", id="empty stdin"),
        pytest.param(b"not json at all", id="not JSON"),
        pytest.param(b"\xff\xfe\xfd\x00garbage", id="bytes that are not UTF-8"),
        pytest.param(
            b'{"tool_name":"Bash","tool_input":{"command":5}}',
            id="a command that is not text",
        ),
    ],
)
def test_a_crash_or_unusable_stdin_is_an_allow(tmp_path: Path, stdin: bytes) -> None:
    _write_config(tmp_path, json.dumps({"enabled": True}))
    proc = _script(stdin, tmp_path)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, b"", b"")


def test_a_non_ascii_payload_is_judged_under_a_legacy_console_encoding(
    tmp_path: Path,
) -> None:
    """Stdin is read as bytes: a host whose default console encoding is not UTF-8 changes nothing."""
    _write_config(tmp_path, json.dumps({"enabled": True}))
    cyrillic = "привіт ☃"
    legacy = {_ENCODING_VARIABLE: "cp1252:surrogateescape", "PYTHONUTF8": "0"}
    denied = _script(_payload("Bash", f"echo {cyrillic}; cd /x"), tmp_path, legacy)
    assert (denied.returncode, denied.stderr) == (0, b"")
    assert _family(denied.stdout.decode("ascii")) == "move"
    allowed = _script(_payload("Bash", f"echo {cyrillic} && ls"), tmp_path, legacy)
    assert (allowed.returncode, allowed.stdout, allowed.stderr) == (0, b"", b"")


def test_bytes_that_are_not_utf8_inside_a_command_do_not_hide_it(
    tmp_path: Path,
) -> None:
    _write_config(tmp_path, json.dumps({"enabled": True}))
    raw = b'{"tool_name":"Bash","tool_input":{"command":"echo \xff\xfe; cd /x"}}'
    proc = _script(raw, tmp_path)
    assert (proc.returncode, proc.stderr) == (0, b"")
    assert _family(proc.stdout.decode("ascii")) == "move"


def test_a_non_ascii_folder_in_an_allowed_form_is_read_as_utf8_bytes(
    tmp_path: Path,
) -> None:
    """The verdict here depends on the decoded characters. Read as text under a legacy console
    encoding, a Cyrillic folder name would turn into other characters and the form would not match;
    read as UTF-8 bytes it matches. A different Cyrillic folder is the control: it is refused."""
    folder = "папка"
    config = {
        "enabled": True,
        "deny_relative_cd": True,
        "allowed_forms": [{"tool": "Bash", "folder": folder, "then": ["build-tool"]}],
    }
    _write_config(tmp_path, json.dumps(config))
    legacy = {_ENCODING_VARIABLE: "cp1252:surrogateescape", "PYTHONUTF8": "0"}
    allowed = _script(
        _payload("Bash", f"cd {folder} && build-tool test"), tmp_path, legacy
    )
    assert (allowed.returncode, allowed.stdout, allowed.stderr) == (0, b"", b"")
    other = _script(_payload("Bash", "cd другая && build-tool test"), tmp_path, legacy)
    assert (other.returncode, other.stderr) == (0, b"")
    assert _family(other.stdout.decode("ascii")) == "move"


def test_a_bug_in_the_scanner_is_an_allow_and_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The header's contract: a payload it cannot use, or a bug in the scanner, is an allow, because a
    guard that crashes must not block unrelated work. The control: the same call, with the scanner
    intact, is a denial."""
    _write_config(tmp_path, json.dumps({"enabled": True}))
    module = _hook()
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))

    def give_stdin() -> None:
        stdin = SimpleNamespace(
            buffer=io.BytesIO(_payload("Bash", "cd /x && ls", tmp_path))
        )
        monkeypatch.setattr(sys, "stdin", stdin)

    give_stdin()
    module.main()
    assert _family(capsys.readouterr().out) == "move"

    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("a bug in the scanner")

    monkeypatch.setattr(module, "judge", broken)
    give_stdin()
    module.main()
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "")


# ------------------------------------------------------------ very long and hostile commands

# The hook's registered timeout is 10 seconds. These bounds are a quarter of that, in a process,
# and a few times the measured worst case in this one, so a slow runner does not make them flake.
_SCRIPT_BOUND = 5.0
_IN_PROCESS_BOUND = 2.0

_PAD_60K = "x" * 60000

_HOSTILE: list[tuple[str, str, str]] = [
    ("a run of spaces", "Bash", " " * 30000 + "ls"),
    ("a run of semicolons", "Bash", ";" * 30000),
    ("a run of ampersands", "Bash", "&" * 30000),
    ("alternating ampersands and pipes", "Bash", "&|" * 30000),
    ("a run of newlines", "Bash", "\n" * 30000 + "ls"),
    ("pairs of single quotes", "Bash", "''" * 30000),
    ("pairs of double quotes", "Bash", '""' * 30000),
    ("one open single quote and a long tail", "Bash", "'" + "a" * 30000),
    ("one open double quote and a long tail", "Bash", '"' + "a " * 30000),
    ("an odd run of single quotes", "Bash", "'" * 30001),
    ("an odd run of double quotes", "Bash", '"' * 30001),
    ("an odd run of backticks", "Bash", "`" * 30001),
    ("a run of escaped quotes", "Bash", '"' + '\\"' * 30000),
    ("a run of backslashes", "Bash", "\\" * 30001),
    ("a run of ANSI-C openers", "Bash", "$'" * 30000),
    ("a run of substitution openers", "Bash", "$(" * 30000),
    ("a run of parentheses", "Bash", "(" * 30000 + ")" * 30000),
    ("a run of braces", "Bash", "{ " * 30000),
    ("a run of heredoc markers", "Bash", "cat <<A " * 8000),
    ("heredoc markers on separate lines, none closed", "Bash", "cat <<A\n" * 8000),
    ("a run of here-string markers", "Bash", "cat <<< x " * 6000),
    ("a run of comment starts", "Bash", "# " * 30000 + "\nls"),
    ("many short statements", "Bash", "a;" * 30000),
    ("many pipeline segments", "Bash", "a|" * 30000),
    ("many assignment-looking words", "Bash", "a=b " * 15000),
    ("a long word of digits then a redirect", "Bash", "1" * 30000 + ">x"),
    ("a long digit run with no redirect", "Bash", "1" * 30000 + "x"),
    ("a long line with a late cd", "Bash", "echo " + _PAD_60K + "; cd /x"),
    ("PowerShell: a run of here-string openers", "PowerShell", "@'\n" * 15000),
    ("PowerShell: a run of block comment openers", "PowerShell", "<#" * 30000),
    ("PowerShell: a run of double quotes", "PowerShell", '"' * 30001),
    ("PowerShell: a run of single quotes", "PowerShell", "'" * 30001),
    ("PowerShell: a run of backticks", "PowerShell", "`" * 30001),
    ("PowerShell: a run of braces", "PowerShell", "{}" * 30000),
    ("PowerShell: many short statements", "PowerShell", "a;" * 30000),
    (
        "PowerShell: a long line with a late mover",
        "PowerShell",
        "Write-Output " + _PAD_60K + "; Set-Location /x",
    ),
]


@pytest.mark.parametrize(
    ("name", "tool", "command"), _HOSTILE, ids=[row[0] for row in _HOSTILE]
)
def test_a_hostile_command_is_judged_in_bounded_time(
    name: str, tool: str, command: str, tmp_path: Path
) -> None:
    _write_config(
        tmp_path,
        json.dumps(
            {"enabled": True, "deny_relative_cd": True, "deny_set_location": True}
        ),
    )
    started = time.perf_counter()
    out = _decide_in(tmp_path, tool, command)
    elapsed = time.perf_counter() - started
    assert elapsed < _IN_PROCESS_BOUND, (
        f"{name}: {elapsed:.2f}s for {len(command)} characters"
    )
    if out:
        _family(out)  # a reply, if any, is a well-formed one


# A run of the words that only introduce a command (`!`, `if`, the options of `time` and `command`,
# PowerShell's `&` and bare parentheses) is read word by word. The cost must grow with the length
# of the run and not with its square: at 200 KB a quadratic reading takes several seconds to tens of
# seconds (the hook's own timeout is 10), a linear one a fraction of a second, so the in-process
# bound tells the two apart. One row per place that walks such a run: the Bash keyword loop, the
# options of `time`, `command` and `builtin`, and the PowerShell loop (its `&` and its parentheses
# are different tests inside it).
_PREFIX_RUNS: list[tuple[str, str, str]] = [
    ("negations", "Bash", "! " * 100_000 + "cd /x"),
    ("command options", "Bash", "command " + "-p " * 66_000 + "cd /x"),
    ("PowerShell call operators", "PowerShell", "& " * 100_000 + f"cd {_DRIVE}\\x"),
    ("PowerShell bare parentheses", "PowerShell", "( " * 100_000 + f"cd {_DRIVE}\\x"),
    ("statements that do nothing", "Bash", "true;" * 40_000 + "cd /x"),
    ("evals", "Bash", "eval " * 40_000 + "cd /x"),
]


@pytest.mark.parametrize(
    ("name", "tool", "command"), _PREFIX_RUNS, ids=[row[0] for row in _PREFIX_RUNS]
)
def test_a_long_run_of_introducing_words_is_judged_in_linear_time(
    name: str, tool: str, command: str, tmp_path: Path
) -> None:
    assert len(command) >= 190_000, (
        "the run must be long enough to tell the two costs apart"
    )
    _write_config(tmp_path, json.dumps({"enabled": True}))
    started = time.perf_counter()
    out = _decide_in(tmp_path, tool, command)
    elapsed = time.perf_counter() - started
    assert _family(out) == "move", f"{name}: the mover after the run was not found"
    assert elapsed < _IN_PROCESS_BOUND, (
        f"{name}: {elapsed:.2f}s for {len(command)} characters"
    )


def _cut_at_each_word(words: list[str]) -> list[str]:
    """The plant: the reader that the walk by index replaced."""
    while words[0] in ("!", "&", "("):
        words = words[1:]
    return words


@pytest.mark.parametrize(
    ("opening", "word", "powershell"),
    [
        ((), "!", False),
        (("command",), "-p", False),
        ((), "&", True),
        ((), "(", True),
    ],
    ids=["negations", "options", "call operators", "bare parentheses"],
)
def test_the_words_that_introduce_a_command_are_taken_a_fixed_number_of_times(
    opening: tuple[str, ...], word: str, powershell: bool
) -> None:
    """Counted and not timed, so the limit is the same on a full computer: three times for a word, where a reader that
    cuts the list at each word takes half the square of their number. The test above times the whole guard."""
    count, rest = 2_000, ["cd", "/x"]
    words = CountedReads([*opening, *[word] * count, *rest])

    assert _hook()._skip_prefixes(words, powershell) == rest
    assert words.reads <= 3 * count + 6, words.reads

    if not opening:
        plant = CountedReads([*[word] * count, *rest])
        assert _cut_at_each_word(plant) == rest
        assert plant.reads > count * count / 2, plant.reads


def test_a_line_of_sixty_kilobytes_is_judged_in_full_and_not_guessed_at(
    tmp_path: Path,
) -> None:
    """No length limit: the scan is linear, so a cd after 60 KB of text is still found, and a
    long line with nothing to find is allowed. Decided here so it is not left to a default."""
    _write_config(tmp_path, json.dumps({"enabled": True}))
    started = time.perf_counter()
    late = _decide_in(tmp_path, "Bash", "echo " + _PAD_60K + "; cd /x")
    quiet = _decide_in(tmp_path, "Bash", "echo " + _PAD_60K)
    early = _decide_in(tmp_path, "Bash", "cd /x && echo " + _PAD_60K)
    elapsed = time.perf_counter() - started
    assert _family(late) == "move" and quiet == "" and _family(early) == "move"
    assert elapsed < _IN_PROCESS_BOUND, f"{elapsed:.2f}s for three 60 KB commands"


def test_a_line_of_sixty_kilobytes_runs_inside_the_bound_as_a_process(
    tmp_path: Path,
) -> None:
    _write_config(tmp_path, json.dumps({"enabled": True}))
    started = time.perf_counter()
    long_line = _script(_payload("Bash", "echo " + _PAD_60K + "; cd /x"), tmp_path)
    hostile = _script(
        _payload("Bash", "'" * 60001 + ";" * 60000 + " " * 60000), tmp_path
    )
    elapsed = time.perf_counter() - started
    assert (long_line.returncode, long_line.stderr) == (0, b"")
    assert _family(long_line.stdout.decode("ascii")) == "move"
    assert (hostile.returncode, hostile.stderr) == (0, b"")
    assert elapsed < _SCRIPT_BOUND, (
        f"{elapsed:.2f}s for two long commands, as processes"
    )


def test_a_disabled_project_does_almost_nothing_even_for_a_huge_command(
    tmp_path: Path,
) -> None:
    """Off means: read stdin, look for one file, exit. The command is never scanned."""
    _write_config(tmp_path, json.dumps({"enabled": False}))
    started = time.perf_counter()
    out = _decide_in(tmp_path, "Bash", "echo " + "x" * 3_000_000)
    elapsed = time.perf_counter() - started
    assert out == "" and elapsed < 1.0, f"{elapsed:.2f}s"


# ------------------------------------------------------------------ rule-level pins

_RULE_PINS: list[tuple[str, str, str, str, str]] = [
    # (tool, command, configuration text, family, rule)
    ("Bash", "cd /x", '{"enabled": true}', "move", "absolute-cd"),
    ("Bash", "cd", '{"enabled": true}', "move", "bare-cd"),
    (
        "Bash",
        "cd backend",
        '{"enabled": true, "deny_relative_cd": true}',
        "move",
        "relative-cd",
    ),
    (
        "PowerShell",
        "Set-Location backend",
        '{"enabled": true, "deny_set_location": true}',
        "move",
        "relative-set-location",
    ),
    ("Bash", "cd() { :; }", '{"enabled": true}', "shadow", "shadow"),
    ("Bash", "function cd { :; }", '{"enabled": true}', "shadow", "shadow"),
    ("Bash", "alias cd=true", '{"enabled": true}', "shadow", "shadow"),
    ("Bash", "eval 'cd /x'", '{"enabled": true}', "move", "absolute-cd"),
    ("Bash", "eval 'cd'", '{"enabled": true}', "move", "bare-cd"),
    ("PowerShell", "iex 'cd /x'", '{"enabled": true}', "move", "absolute-cd"),
    ("PowerShell", "'/x' | cd", '{"enabled": true}', "move", "absolute-cd"),
    ("PowerShell", "ls | cd", '{"enabled": true}', "move", "absolute-cd"),
    ("Bash", "FOO=bar ls", '{"enabled": true}', "assign", "assignment"),
    ("Bash", "true; A=1 ls", '{"enabled": true}', "assign", "assignment"),
    ("Bash", "export FOO=bar", '{"enabled": true}', "assign", "export"),
    ("Bash", "readonly FOO=bar", '{"enabled": true}', "assign", "export"),
    ("Bash", "declare -x FOO=bar", '{"enabled": true}', "assign", "declare"),
    ("Bash", "typeset -x FOO=bar", '{"enabled": true}', "assign", "declare"),
    ("Bash", "env FOO=bar ls", '{"enabled": true}', "assign", "env"),
    ("PowerShell", "$env:FOO = 1", '{"enabled": true}', "assign", "powershell-env"),
    (
        "PowerShell",
        "$x = 1",
        '{"enabled": true, "deny_powershell_assignment": true}',
        "assign",
        "powershell-variable",
    ),
]


@pytest.mark.parametrize(
    ("tool", "command", "config_text", "family", "rule"),
    _RULE_PINS,
    ids=[f"{pin[0]}: {pin[1]} -> {pin[4]}" for pin in _RULE_PINS],
)
def test_each_rule_fires_by_its_own_name(
    tool: str, command: str, config_text: str, family: str, rule: str, tmp_path: Path
) -> None:
    """The family says what the model reads; the rule says which check fired, so a check that
    another one happens to cover cannot be deleted without a test noticing."""
    _write_config(tmp_path, config_text)
    config, problems = _hook().load_config(str(tmp_path))
    assert config is not None and not problems, problems
    found = _hook().judge(command, tool, config, str(tmp_path))
    assert found == (family, rule), found


def test_the_judge_never_raises_on_any_row(projects: _Projects) -> None:
    """decide() fails open, so a crash in the judge looks exactly like an allow: call it directly."""
    judge = _hook().judge
    for row in _ALL_ROWS:
        _name, tool, command, config_name, _decision = row
        if config_name.startswith("unusable"):
            continue
        project = projects.paths[config_name]
        config, problems = _hook().load_config(str(project))
        if config is None:
            assert not problems, (row[0], problems)
            continue
        if not config.enabled:
            continue  # the switch is decide()'s to read; the judge does not look at it
        found = judge(_fill(command, project), tool, config, str(project))
        denied = found is not None
        want = _expected(row[4]) not in ("allow", "warn")
        assert denied == want, (
            f"{row[0]}: expected denial={want}, the judge said {found!r}"
        )
