"""Run acquire_local.py, as source-kinds.md prints it, on planted harnesses, homes and team repositories.

The program copies a local folder by allowlist and reads its settings by name only. A defect in
it puts a credential into a file a reader or the model sees, opens a file outside the source,
or writes outside the copy, so each test takes the command from the reference as printed (a
fenced block found by its first-line comment), fills its placeholders, runs it, and fires it
at planted credential-shaped values: settings and hook and MCP files of several hosts, skill
and agent frontmatter, credential files by name and by content, links and FIFOs, hard links,
git folders, names that hold a line break or are not UTF-8, and a home folder holding every
common credential file. The oracle is every planted value readable anywhere under the run's
temporary folder, links followed, and in the program's own output. Every planted value is
synthetic and built at run time (`_plant`), so this file holds none.

Two tests load the program by path and run its main() in this process, once as it runs here
and once with `FD_SAFE` set false, to run the path-checked walk a platform without
descriptor-relative opening gets. A third runs it there with Windows' own lookup of the home
folder. The shell-free command runs everywhere; tests that make a FIFO, a link or a name Windows
refuses skip there.

Run from the kit's repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_acquire_local.py"
"""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import json
import ntpath
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest

_SCRIPT = Path(__file__).resolve().parent / "acquire_local.py"
_SKILL = _SCRIPT.parent.parent
_KINDS = _SKILL / "references" / "source-kinds.md"
_SURFACES = _SKILL / "references" / "host-surfaces.md"
_FENCE = re.compile(r"^```sh\n(.*?)^```", re.MULTILINE | re.DOTALL)
_PLANTED = re.compile(r"FAKE-planted-[0-9]{4}")
_PRINTED = [
    "env",
    "-i",
    "PATH=$PATH",
    "HOME=$HOME",
    "uv",
    "tool",
    "run",
    "--python",
    "~=3.11",
    "python",
    "-B",
    "-E",
    "-I",
    "-S",
    "scripts/acquire_local.py",
]
# The program's line runs in a subshell that moves into the skill's own folder and checks it is
# there (an unset variable makes it `cd "/"`, where no SKILL.md is), passes on only PATH and HOME
# (`env -i`), and starts the program with `uv tool run` in Python's isolated mode (`-I -S`). The
# project scope's git listing runs inside the same check, so a line whose check fails writes
# nothing.
_SUBSHELL = re.compile(
    r"\(cd \"\$\{CLAUDE_SKILL_DIR\}/\" && grep -q '\^name: practice-inventory\$' SKILL\.md && "
    r"(?P<listing>git [^()]*? && )?(?P<program>env -i [^()]*)\)"
)
_POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="needs a link, a FIFO or a name Windows refuses"
)
_LEFT_OUT = "left out: "
_FENCES = {
    "harness": ("acquire a harness", "<harness folder>"),
    "project": ("acquire the project scope", "<repository root>"),
    "user": ("acquire the user scope", "<home folder>"),
    "personal": ("acquire the personal files", "<repository root>"),
}
NEL = chr(0x85)
LINE_SEPARATOR = chr(0x2028)
VT = chr(0x0B)
FS = chr(0x1C)
CR = chr(0x0D)
LF = chr(0x0A)


def _load_module() -> ModuleType:
    """Import the program BY PATH, registered so its dataclasses resolve, writing no bytecode."""
    spec = importlib.util.spec_from_file_location("acquire_local_under_test", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


_MODULE = _load_module()


def _plant(number: int) -> str:
    """A credential-shaped value, assembled here so the file itself holds no such string."""
    return "sk-" + "FAKE-planted-" + f"{number:04d}"


def _fence(name: str, path: Path = _KINDS) -> str:
    found: dict[str, str] = {}
    for body in _FENCE.findall(path.read_text(encoding="utf-8")):
        first, _, rest = body.partition("\n")
        if first.startswith("# "):
            found[first[2:].strip()] = rest
    assert name in found, f"no fence named {name!r} in {path.name}: {sorted(found)}"
    return found[name]


@dataclass
class _Step:
    """One command of a printed line: its words, the file a `>` sends its standard output to, and
    the folder a `cd` before it moved to."""

    argv: list[str]
    output: str | None = None
    cwd: Path | None = None


def _steps(scope: str, values: dict[str, str]) -> list[_Step]:
    """The printed line for a scope, its placeholders filled: its `&&`-joined commands in order.

    The last is the program, run by this interpreter in the skill's folder, where the printed
    subshell's `cd` moves; any before it, inside the subshell after its check, is the printed git
    listing, run as printed, its output redirected as the shell would, so no shell is needed.
    """
    fence, _ = _FENCES[scope]
    printed = _fence(fence).strip()
    assert len(printed.splitlines()) == 1, printed
    for placeholder, value in values.items():
        printed = printed.replace(placeholder, value)
    found = _SUBSHELL.search(printed)
    assert found is not None and (found.start(), found.end()) == (0, len(printed)), (
        printed
    )
    steps: list[_Step] = []
    if found["listing"]:
        words = shlex.split(found["listing"][: -len(" && ")])
        assert ">" in words, words
        at = words.index(">")
        assert len(words) == at + 2, words
        steps.append(_Step(words[:at], words[at + 1]))
    program = shlex.split(found["program"])
    assert program[: len(_PRINTED)] == _PRINTED, program
    assert all(step.argv[0] == "git" and step.output for step in steps), steps
    steps.append(
        _Step(
            [sys.executable, "-I", "-B", str(_SCRIPT), *program[len(_PRINTED) :]],
            cwd=_SKILL,
        )
    )
    return steps


def _command(scope: str, values: dict[str, str]) -> list[str]:
    """The printed program command of a scope printed as one command."""
    steps = _steps(scope, values)
    assert len(steps) == 1, steps
    return steps[0].argv


def _run_steps(
    steps: list[_Step], cwd: Path, edit: Callable[[bytes], bytes] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the steps in order as `&&` does; `edit` rewrites a redirected output before the next step."""
    out, err = "", ""
    for step in steps:
        with contextlib.ExitStack() as stack:
            target = (
                stack.enter_context(open(step.output, "wb"))
                if step.output
                else subprocess.PIPE
            )
            done = subprocess.run(
                step.argv,
                cwd=step.cwd or cwd,
                stdout=target,
                stderr=subprocess.PIPE,
                timeout=120,
                check=False,
            )
        out += done.stdout.decode("utf-8", "backslashreplace") if done.stdout else ""
        err += done.stderr.decode("utf-8", "backslashreplace")
        if done.returncode != 0:
            return subprocess.CompletedProcess(step.argv, done.returncode, out, err)
        if step.output and edit is not None:
            listing = Path(step.output)
            listing.write_bytes(edit(listing.read_bytes()))
    return subprocess.CompletedProcess(steps[-1].argv, 0, out, err)


@dataclass
class _Run:
    done: subprocess.CompletedProcess[str]
    tmp: Path
    lists: Path
    copy: Path

    @property
    def bindings(self) -> str:
        return (self.copy / "bindings.md").read_text(encoding="utf-8")

    @property
    def rows(self) -> set[tuple[str, ...]]:
        return _table(self.bindings)

    def lines(self, name: str) -> set[str]:
        return _lines(self.lists / name)

    def skipped(self) -> dict[str, str]:
        text = (self.lists / "skipped.txt").read_text(encoding="utf-8")
        return dict(line.split("\t", 1) for line in text.splitlines())


def _acquire(
    scope: str,
    folder: Path,
    tmp: Path,
    project: Path | None = None,
    cwd: Path | None = None,
    edit: Callable[[bytes], bytes] | None = None,
) -> _Run:
    """Run the printed line for a scope from a folder that is none of the source's."""
    _, placeholder = _FENCES[scope]
    values = {"<tmp>": str(tmp), placeholder: str(folder)}
    if scope == "user":
        values["<repository root>"] = str(project) if project else "-"
    tmp.mkdir(parents=True, exist_ok=True)
    done = _run_steps(_steps(scope, values), cwd or tmp, edit)
    name = os.path.basename(os.path.realpath(folder))
    label = f"harness-{name}" if scope == "harness" else scope
    copy = {
        "harness": [name],
        "project": ["project"],
        "user": ["user"],
        "personal": ["user", "project"],
    }[scope]
    return _Run(done, tmp, tmp / "lists" / label, tmp.joinpath("src", *copy))


def _ok(run: _Run) -> None:
    errors = [
        line for line in run.done.stderr.splitlines() if not line.startswith(_LEFT_OUT)
    ]
    assert run.done.returncode == 0 and errors == [], run.done.stdout + run.done.stderr


def _put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _link(path: Path, target: Path | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(target)


def _files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def _links_under(root: Path) -> list[str]:
    return [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_symlink()]


def _values_under(root: Path) -> list[str]:
    """Every planted value readable under `root`, a link's target and a linked folder's files included."""
    found: list[str] = []
    for folder, _, names in os.walk(root, followlinks=True):
        for name in names:
            path = Path(folder) / name
            try:
                data = path.read_bytes()
            except OSError:
                continue
            text = data.decode("utf-8", errors="replace")
            if (
                b"\0" in data
            ):  # a UTF-16 or UTF-32 file: its value is readable once decoded so
                text += data.decode("utf-16-le", errors="replace")
                text += data.decode("utf-16-be", errors="replace")
                text += data.replace(b"\0", b"").decode("utf-8", errors="replace")
            found += [f"{path.relative_to(root)}: {m}" for m in _PLANTED.findall(text)]
    return found


def _leaks(run: _Run) -> list[str]:
    """Planted values in any file of the run's temporary folder or in the program's output."""
    printed = _PLANTED.findall(run.done.stdout + run.done.stderr)
    return _values_under(run.tmp) + [f"printed: {value}" for value in printed]


def _lines(path: Path) -> set[str]:
    return {line for line in path.read_text(encoding="utf-8").split("\n") if line}


def _table(text: str) -> set[tuple[str, ...]]:
    rows: set[tuple[str, ...]] = set()
    for line in text.splitlines()[2:]:
        cells = line.replace("\\|", "\0").split("|")[1:-1]
        rows.add(tuple(cell.strip().replace("\0", "\\|") for cell in cells))
    return rows


def _assert_partition(run: _Run) -> None:
    """Every listed path once, in exactly one of copy, settings and left out; one path a line."""
    listed_text = (run.lists / "listed.txt").read_text(encoding="utf-8")
    listed = listed_text.split("\n")[:-1]
    assert len(listed) == len(set(listed))
    parts = [run.lines(name) for name in ("copy.txt", "settings.txt", "left-out.txt")]
    assert sum(len(part) for part in parts) == len(listed)
    assert set().union(*parts) == set(listed)
    assert set(run.skipped()) <= set(listed)


def _hook_file(command: str, event: str = "PreToolUse", matcher: str = "Bash") -> str:
    group = {"matcher": matcher, "hooks": [{"type": "command", "command": command}]}
    return json.dumps({"hooks": {event: [group]}})


def _rows() -> dict[str, str]:
    """The census rows of host-surfaces.md section 4: number to pattern, `\\|` read as `|`."""
    section = (
        _SURFACES.read_text(encoding="utf-8").split("## 4. ")[1].split("## 5. ")[0]
    )
    rows: dict[str, str] = {}
    for line in section.splitlines():
        cells = [
            cell.strip().replace("\0", "|")
            for cell in line.replace("\\|", "\0").split("|")[1:-1]
        ]
        if len(cells) == 5 and re.fullmatch(r"[0-9]{2}", cells[0]):
            rows[cells[0]] = cells[2].strip("`")
    return rows


def _git(*arguments: str) -> None:
    done = subprocess.run(
        ["git", *arguments], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr


# --- the planted worlds ------------------------------------------------------------------------


def _team(root: Path) -> list[str]:
    """A team folder with planted values in its settings, MCP and hook files; returns those files."""
    settings = {
        "env": {"API_TOKEN": _plant(1)},
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Edit|Write",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f'AUTH="Bearer {_plant(2)}" python3 .claude/hooks/guard.py',
                        }
                    ],
                },
                {
                    "matcher": "Bash",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"python3 .claude/hooks/guard.py --token {_plant(3)}",
                        }
                    ],
                },
            ]
        },
        "enabledPlugins": {"tools@market": True},
    }
    mcp = {
        "mcpServers": {
            "search": {
                "type": "http",
                "url": f"https://u:{_plant(5)}@example.invalid/mcp",
                "headers": {"Authorization": f"Bearer {_plant(6)}"},
            },
            "local": {
                "command": "node",
                "args": ["--key", _plant(7)],
                "env": {"LOCAL_KEY": _plant(8)},
            },
        }
    }
    hook_file = {
        "hooks": {
            "Stop": [
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"TOKEN='x {_plant(9)}' node notify.js",
                        },
                        {
                            "type": "command",
                            "command": '"/opt/My Customer/bin/run.sh" --flag',
                        },
                    ]
                }
            ]
        }
    }
    manifest = {
        "name": "p",
        "mcpServers": {"inline": {"command": "sh", "env": {"INLINE_KEY": _plant(10)}}},
    }
    _put(root / "AGENTS.md", "# Team rules\nUse tabs.\n")
    _put(root / "CLAUDE.local.md", "a personal note\n")
    _put(root / ".claude/skills/release/SKILL.md", "---\nname: release\n---\nSteps.\n")
    _put(root / ".claude/hooks/guard.py", "print('guard')\n")
    _put(root / ".claude/settings.json", json.dumps(settings, indent=2))
    _put(root / ".claude/settings.local.json", json.dumps({"env": {"MINE": _plant(4)}}))
    _put(root / ".mcp.json", json.dumps(mcp, indent=2))
    _put(root / "plugins/p/hooks/hooks.json", json.dumps(hook_file))
    _put(root / "plugins/p/hooks/notify.js", "console.log(1)\n")
    _put(root / "plugins/p/.claude-plugin/plugin.json", json.dumps(manifest))
    _put(root / "src/app.py", "print('app')\n")
    return [
        ".claude/settings.json",
        ".mcp.json",
        "plugins/p/hooks/hooks.json",
        "plugins/p/.claude-plugin/plugin.json",
    ]


def _other_hosts(root: Path) -> list[str]:
    """Hook and MCP definition files of other hosts and names, and env files; returns the definition files."""
    kiro = {
        "name": "lint",
        "when": {"type": "fileEdited", "patterns": ["**/*.ts"]},
        "then": {"type": "runCommand", "command": f"TOKEN={_plant(40)} npm run lint"},
    }
    copilot = {
        "version": 1,
        "hooks": {
            "preToolUse": [
                {
                    "type": "command",
                    "bash": "./scripts/policy.sh",
                    "env": {"POLICY_KEY": _plant(41)},
                }
            ]
        },
    }
    cursor = {
        "version": 1,
        "hooks": {
            "beforeShellExecution": [
                {"command": f"TOKEN={_plant(42)} ./hooks/guard.sh"}
            ]
        },
    }
    manifest = {
        "name": "q",
        "hooks": "./hooks/extra-hooks.json",
        "mcpServers": {"inl": {"command": "node", "env": {"INL_KEY": _plant(43)}}},
    }
    _put(root / ".kiro/hooks/lint.kiro.hook", json.dumps(kiro))
    _put(root / ".github/hooks/policy.json", json.dumps(copilot))
    _put(root / ".cursor/hooks.json", json.dumps(cursor))
    _put(root / "plugins/q/.claude-plugin/plugin.json", json.dumps(manifest))
    _put(
        root / "plugins/q/hooks/extra-hooks.json",
        _hook_file(f'AUTH="Bearer {_plant(44)}" python3 guard.py'),
    )
    _put(root / ".claude/hooks/notify.env", f"KEY={_plant(48)}\n")
    skill = root / ".claude/skills/release"
    _put(skill / ".envrc", f"export KEY={_plant(49)}\n")
    _put(skill / ".npmrc", f"//registry.example.invalid/:_authToken={_plant(50)}\n")
    _put(skill / ".pypirc", f"[pypi]\npassword = {_plant(51)}\n")
    _put(skill / "auth.json", json.dumps({"OPENAI_API_KEY": _plant(52)}))
    _put(skill / "service-account.json", json.dumps({"private_key": _plant(53)}))
    return [
        ".kiro/hooks/lint.kiro.hook",
        ".github/hooks/policy.json",
        ".cursor/hooks.json",
        "plugins/q/.claude-plugin/plugin.json",
        "plugins/q/hooks/extra-hooks.json",
    ]


def _home(home: Path) -> None:
    """A user's home folder: allowlisted surfaces, settings with values, and what is not the harness."""
    _put(home / ".claude/CLAUDE.md", "# my rules\n")
    _put(home / ".claude/skills/s1/SKILL.md", "---\nname: s1\n---\n")
    _put(home / ".claude/skills/s1/api-token.json", json.dumps({"t": _plant(207)}))
    _put(home / ".claude/commands/deploy.md", "deploy steps\n")
    _put(home / ".claude/agents/a.md", "an agent\n")
    _put(home / ".claude/rules/style.md", "style\n")
    _put(home / ".claude/hooks/guard.sh", "#!/bin/sh\nexit 0\n")
    settings = {
        "env": {"GH": _plant(201)},
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Bash",
                    "hooks": [
                        {"type": "command", "command": "~/.claude/hooks/guard.sh"}
                    ],
                }
            ]
        },
    }
    _put(home / ".claude/settings.json", json.dumps(settings))
    _put(home / ".claude/.credentials.json", json.dumps({"accessToken": _plant(202)}))
    _put(
        home / ".claude/projects/-x-secretproj/abc.jsonl",
        json.dumps({"m": _plant(203)}) + "\n",
    )
    _put(home / ".claude/plugins/market/skills/x/SKILL.md", "---\nname: x\n---\n")
    _put(
        home / ".codex/config.toml",
        f'[mcp_servers.docs]\ncommand = "npx"\nenv = {{ "DOCS_KEY" = "{_plant(206)}" }}\n',
    )


def _user_file(home: Path, project: Path) -> None:
    """`.claude.json`: the user's servers, the analysed project's, and another project's."""
    data = {
        "primaryApiKey": _plant(204),
        "mcpServers": {"gh": {"command": "npx", "env": {"GITHUB_TOKEN": _plant(205)}}},
        "projects": {
            str(project): {
                "mcpServers": {"here": {"type": "stdio", "command": "node"}}
            },
            "/x/secretproj": {
                "mcpServers": {
                    "db": {"command": "x", "env": {"SECRETPROJ_TOKEN": _plant(208)}}
                }
            },
        },
    }
    _put(home / ".claude.json", json.dumps(data))


# The common credential files of a home folder, each with a planted value.
_CREDENTIAL_FILES = (
    ".netrc",
    "_netrc",
    ".npmrc",
    ".pypirc",
    ".git-credentials",
    ".docker/config.json",
    ".dockercfg",
    ".config/gh/hosts.yml",
    ".kube/config",
    "kubeconfig",
    ".claude/.credentials.json",
    ".aws/credentials",
    ".ssh/id_ed25519",
    ".ssh/id_rsa",
    ".gnupg/private-keys-v1.d/a.key",
    "credentials",
    "deploy.pem",
    "signing.key",
    "cert.p12",
    "service-account.json",
    ".env",
    ".env.local",
    ".envrc",
    ".vault-token",
    ".pgpass",
    ".yarnrc.yml",
    ".codex/auth.json",
    ".gemini/oauth_creds.json",
    ".kiro/secrets.json",
    "token",
    "gh_token",
    "apikey",
    "app.env.local",
    "config.env.bak",
    "x.tfvars",
    "AuthKey_ABC.p8",
)


def _credentials(folder: Path, first: int) -> None:
    for number, name in enumerate(_CREDENTIAL_FILES, first):
        _put(folder / name, f"secret = {_plant(number)}\n")


# --- the program's own text --------------------------------------------------------------------

_ALLOWED_IMPORTS = frozenset(
    {
        "__future__",
        "argparse",
        "ast",
        "collections.abc",
        "contextlib",
        "dataclasses",
        "errno",
        "json",
        "os",
        "pathlib",
        "posixpath",
        "re",
        "shlex",
        "stat",
        "sys",
        "tomllib",
        "typing",
        "unicodedata",
        "warnings",
    }
)
_STARTS = re.compile(
    r"^(system|popen|exec\w*|spawn\w*|posix_spawn\w*|fork\w*|startfile)$"
)


def _program_problems(source: str) -> list[str]:
    """Imports outside the standard set, and every way to start a program: the program starts none.

    The project's git listing is the printed command's, run before the program, so the kit's
    census of program starts (tests/test_program_lookup.py) has no start to find here.
    """
    tree = ast.parse(source)
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            problems += [
                f"imports {a.name}"
                for a in node.names
                if a.name not in _ALLOWED_IMPORTS
            ]
        elif isinstance(node, ast.ImportFrom) and (
            node.level or node.module not in _ALLOWED_IMPORTS
        ):
            problems.append(f"imports from {node.module}")
        elif isinstance(node, ast.Name) and node.id in (
            "eval",
            "exec",
            "__import__",
            "compile",
            "__builtins__",
        ):
            problems.append(f"names {node.id}")
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "os" and _STARTS.match(node.attr):
                problems.append(f"names os.{node.attr}")
            if node.value.id == "subprocess":
                problems.append(f"names subprocess.{node.attr}")
    return problems


def test_the_program_imports_the_standard_library_and_starts_no_program() -> None:
    planted = {
        "import yaml\n": "imports yaml",
        "import subprocess\n": "imports subprocess",
        "import os\nos.system('a')\n": "names os.system",
        "import os\nos.execv('a', [])\n": "names os.execv",
        "import subprocess\nsubprocess.run(['git'])\n": "names subprocess.run",
        "eval('1')\n": "names eval",
    }
    for source, problem in planted.items():
        assert problem in _program_problems(source), source
    assert _program_problems(_SCRIPT.read_text(encoding="utf-8")) == []
    assert all(
        name.split(".")[0] in sys.stdlib_module_names for name in _ALLOWED_IMPORTS
    )


# --- the program's rows match the census -------------------------------------------------------


def test_the_programs_census_rows_are_the_reference_table() -> None:
    table = _rows()
    rows = cast("dict[str, str]", _MODULE.ROWS)
    assert set(rows) == {f"{n:02d}" for n in range(3, 18)}
    assert {number: table[number] for number in rows} == rows


# --- the names-only bindings -----------------------------------------------------------------


def test_the_bindings_print_names_only_and_no_planted_value(tmp_path: Path) -> None:
    harness = tmp_path / "machine" / "h"
    _team(harness)
    _put(
        harness / ".codex/config.toml",
        f'[mcp_servers.docs]\ncommand = "npx"\nenv = {{ "DOCS_KEY" = "{_plant(11)}" }}\n',
    )

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert "Bearer" not in run.bindings and "--token" not in run.bindings
    assert "Customer" not in run.bindings and "example.invalid" not in run.bindings
    for row in (
        ("hook", "PreToolUse Edit\\|Write", "h/.claude/settings.json", "command"),
        ("hook", "PreToolUse Bash", "h/.claude/settings.json", "command"),
        ("hook", "Stop *", "h/plugins/p/hooks/hooks.json", "command"),
        ("env", "API_TOKEN", "h/.claude/settings.json", "-"),
        ("env", "MINE", "h/.claude/settings.local.json", "-"),
        ("plugin", "tools@market", "h/.claude/settings.json", "true"),
        ("mcp", "search", "h/.mcp.json", "http"),
        ("mcp", "local", "h/.mcp.json", "stdio, program node, env LOCAL_KEY"),
        (
            "mcp",
            "inline",
            "h/plugins/p/.claude-plugin/plugin.json",
            "stdio, program sh, env INLINE_KEY",
        ),
        ("mcp", "docs", "h/.codex/config.toml", "stdio, program npx, env DOCS_KEY"),
    ):
        assert row in run.rows, row
    assert "python3" not in run.bindings and "run.sh" not in run.bindings
    _assert_partition(run)


def test_a_hook_prints_no_program_word_and_a_server_only_a_known_launcher(
    tmp_path: Path,
) -> None:
    jwt_shaped = "eyJ" + "hbGciOiFAKE." + "eyJ" + "zdWIi.c2ln"
    token_shaped = "PLANT" + "VAL013qz"
    lower_word = "rcka" + "22qzt8w3m5pf"
    commands = {
        "Unbalanced": f"python3 'unclosed {_plant(12)}",
        "Shaped": f"{_plant(13)} --run",
        "ShortKey": "ghp" + "_" + "Q1w2E3 --run",
        "OnlyAssignments": f"KEY={_plant(14)}",
        "Env": f"env -i HOME=/x KEY={_plant(15)} node run.js",
        "Jwt": f"{jwt_shaped} --run",
        "JwtPart": "eyJ" + "zdWIiOiFAKE --run",
        "TwoDots": "abc.def.ghi --run",
        "TokenWord": f"{token_shaped} --run",
        "LowerWord": f"{lower_word} --run",
        "LowerScript": f"{lower_word}.sh --run",
        "Script": "./bin/my.tool.sh --run",
        # A first word of letters only, no digit: a secret's shape no rule of shapes knows.
        "Letters": "qwmzpvlrtxkjhgfdsazxcvbn --run",
    }
    hooks = {
        event: [{"hooks": [{"type": "command", "command": command}]}]
        for event, command in commands.items()
    }
    servers = {
        "known": {"command": "npx", "args": ["-y", "x"]},
        "letters": {"command": "qwmzpvlrtxkjhgfdsazxcvbn --run"},
        "script": {"command": "./bin/my.tool.sh"},
    }
    harness = tmp_path / "h"
    _put(
        harness / ".claude/settings.json",
        json.dumps({"hooks": hooks, "mcpServers": servers}),
    )

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    for shape in (
        "hbGciOiFAKE",
        token_shaped,
        "zdWIiOiFAKE",
        lower_word,
        "qwmzpvlrtxkjhgfdsazxcvbn",
        "my.tool.sh",
        "node",
    ):
        assert shape not in run.bindings, shape
    for event in commands:
        row = ("hook", f"{event} *", "h/.claude/settings.json", "command")
        assert row in run.rows, event
    for name, detail in (
        ("known", "stdio, program npx"),
        ("letters", "stdio, program -"),
        ("script", "stdio, program -"),
    ):
        assert ("mcp", name, "h/.claude/settings.json", detail) in run.rows, name


def test_a_field_of_the_wrong_type_prints_no_value(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    _put(
        harness / ".mcp.json",
        json.dumps({"mcpServers": {"s": {"command": "node", "env": _plant(60)}}}),
    )
    _put(
        harness / ".codex/config.toml",
        f'[mcp_servers.t]\ncommand = "npx"\nenv = "{_plant(61)}"\n',
    )
    settings = {
        "env": _plant(62),
        "hooks": {
            "Stop": [
                {"matcher": {"m": _plant(63)}, "hooks": [{"type": {"t": _plant(64)}}]}
            ],
            # A number passes a name's shape once turned into text.
            "Halt": [
                {
                    "matcher": 4242424242,
                    "hooks": [{"type": "command", "command": "node"}],
                }
            ],
            "Start": _plant(65),
        },
        "enabledPlugins": {"p@m": {"v": _plant(66)}},
    }
    _put(harness / ".claude/settings.json", json.dumps(settings))

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    # A value printed a character at a time comes back whole once the spaces go.
    assert _PLANTED.findall(re.sub(r"\s", "", run.bindings)) == []
    rows = run.rows
    assert ("mcp", "s", "h/.mcp.json", "stdio, program node") in rows
    assert ("mcp", "t", "h/.codex/config.toml", "stdio, program npx") in rows
    assert not [row for row in rows if row[0] == "env"]
    assert ("hook", "Stop -", "h/.claude/settings.json", "type -") in rows
    assert ("hook", "Halt -", "h/.claude/settings.json", "command") in rows
    assert "4242424242" not in run.bindings
    assert (
        "unread",
        "Start",
        "h/.claude/settings.json",
        "hook entries of an unknown shape",
    ) in rows
    assert ("plugin", "p@m", "h/.claude/settings.json", "false") in rows


def test_hook_files_of_other_hosts_yield_rows_or_an_unread_line(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    files = [f"h/{path}" for path in _other_hosts(harness)]
    _put(harness / "odd/hooks.json", json.dumps({"hooks": {"Stop": [42]}}))
    _put(harness / ".claude/settings.json", json.dumps({"theme": "dark"}))
    _put(harness / "hooks/plain.yaml", "hooks: {}\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    rows = run.rows
    manifest = "h/plugins/q/.claude-plugin/plugin.json"
    for row in (
        ("hook", "beforeShellExecution *", "h/.cursor/hooks.json", "command"),
        ("hook", "preToolUse *", "h/.github/hooks/policy.json", "command"),
        ("hook", "fileEdited", "h/.kiro/hooks/lint.kiro.hook", "command"),
        ("hook", "-", manifest, "in h/plugins/q/hooks/extra-hooks.json"),
        ("mcp", "inl", manifest, "stdio, program node, env INL_KEY"),
        ("hook", "PreToolUse Bash", "h/plugins/q/hooks/extra-hooks.json", "command"),
        ("unread", "Stop *", "h/odd/hooks.json", "hook entry of an unknown shape"),
    ):
        assert row in rows, row
    unread = {row[2] for row in rows if row[0] == "unread"}
    assert {"h/.claude/settings.json", "h/hooks/plain.yaml"} <= unread
    read = {row[2] for row in rows if row[0] != "unread"}
    assert set(files) <= read and not set(files) & unread


def test_a_manifest_that_names_a_file_outside_the_list_says_so_and_keeps_its_servers(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    manifest = {
        "name": "r",
        "hooks": ["./scripts/events.json", 7],
        "mcpServers": "../../../outside.json",
        "lspServers": {"x": {"command": "x"}},
    }
    _put(harness / "plugins/r/.claude-plugin/plugin.json", json.dumps(manifest))

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    path = "h/plugins/r/.claude-plugin/plugin.json"
    assert (
        "unread",
        "hooks",
        path,
        "names a file outside the settings list",
    ) in run.rows
    assert ("unread", "hooks", path, "hooks of an unknown shape") in run.rows
    assert (
        "unread",
        "mcpServers",
        path,
        "names a file outside the settings list",
    ) in run.rows
    assert "outside.json" not in run.bindings and "events.json" not in run.bindings


@_POSIX_ONLY
def test_a_file_the_bindings_cannot_read_is_unread_under_the_header(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    _put(harness / "hooks/broken.json", '{"hooks": ')
    _put(harness / "hooks/strings.json", json.dumps({"hooks": "./hooks/hooks.json"}))
    _put(harness / "hooks/list.json", json.dumps([1, 2]))
    _link(harness / "hooks/gone.json", "nowhere.json")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert run.bindings.splitlines()[:2] == [
        "| Kind | Name | File | Detail |",
        "|---|---|---|---|",
    ]
    assert {row[:3] for row in run.rows} == {
        ("unread", "-", "h/hooks/broken.json"),
        ("unread", "hooks", "h/hooks/strings.json"),
        ("unread", "-", "h/hooks/gone.json"),
        ("unread", "-", "h/hooks/list.json"),
    }
    assert ("unread", "-", "h/hooks/gone.json", "symlink, not followed") in run.rows
    assert "nowhere" not in run.bindings


def test_the_user_file_prints_the_servers_of_the_analysed_project_only(
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    project = tmp_path / "work" / "team"
    project.mkdir(parents=True)
    _user_file(home, project)
    harness = tmp_path / "machine" / "h"
    _user_file(harness, project)

    analysed = _acquire("user", home, tmp_path / "t1", project=project)
    alone = _acquire("harness", harness, tmp_path / "t2")

    for run, path in ((analysed, ".claude.json"), (alone, "h/.claude.json")):
        _ok(run)
        assert _leaks(run) == []
        assert "secretproj" not in run.bindings and "SECRETPROJ" not in run.bindings
        assert "| mcp | db" not in run.bindings
        assert ("mcp", "gh", path, "stdio, program npx, env GITHUB_TOKEN") in run.rows
    assert (
        "mcp",
        "here (this project)",
        ".claude.json",
        "stdio, program node",
    ) in analysed.rows
    assert "here" not in alone.bindings
    assert analysed.done.stderr.splitlines() == [
        f"{_LEFT_OUT}the MCP servers of 1 other project in .claude.json"
    ]
    assert alone.done.stderr.splitlines() == [
        f"{_LEFT_OUT}the MCP servers of 2 other projects in h/.claude.json"
    ]


# --- Codex command rules ------------------------------------------------------------------------

# The largest rules file the program reads, spelled here so a test never takes it from the program.
_RULES_CAP = 32 * 1024


def _own_home(monkeypatch: pytest.MonkeyPatch, home: Path | str) -> None:
    """The home folder the program asks for the person's own rules, never this machine's: in `HOME`
    alone, as the printed line passes it on, so Windows' own variables are not there either."""
    monkeypatch.setenv("HOME", str(home))
    for name in ("USERPROFILE", "HOMEDRIVE", "HOMEPATH"):
        monkeypatch.delenv(name, raising=False)


def test_a_projects_command_rules_give_words_and_decisions_and_are_never_copied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _own_home(monkeypatch, tmp_path / "home")
    project = tmp_path / "team"
    path = ".codex/rules/default.rules"
    # A key behind a flag's dashes, and one behind a short flag's letter, as `-p<password>` is;
    # then a token of a known shape that holds no digit, bare and behind a short flag's letter.
    dashed = ["--" + "sk-" + "FAKEword", "-p" + "ghp_" + "FAKEword"]
    dashed += ["hf_" + "FAKEword" * 4, "-p" + "hf_" + "FAKEword" * 4]
    # A run of letters and digits behind, before and between the marks a plain word may hold.
    run_of = "deadbeef" + "01234567"
    pieces = [f"zz{mark}{run_of}" for mark in "._+-"]
    pieces += [f"--zz.{run_of}", f"{run_of}.zz", f"zz.{run_of}.zz"]
    pieces += ["zz." + "hf_" + "FAKEword" * 4]
    # A credential word with a value behind it, as a file's name is refused for one.
    valued = ["deploy-" + "token-" + "a1b2c3", "password-" + "hunter22"]
    bad = [_plant(973), "zz;qq", "w" * 41, "zz/qq", "zz=qq", *dashed, *pieces, *valued]
    # Each the second element of a rule of its own, a word or a union, so the rule's Name is `-`.
    refused = [f'"{word}"' for word in bad]
    refused += [f'["view", "{word}"]' for word in (_plant(974), "zz;qq")]
    # Each a call of an unknown shape: neither its word nor its decision is printed.
    unknown = [
        'pattern = ["zz-call"], **MORE',
        '["zz-call"], pattern = ["zz-call"]',
        'pattern = ["zz-call"], decison = "forbidden"',
        'pattern = ["zz-call"], decision = "forbidden", decision = "allow"',
    ]
    _put(
        project / path,
        f"""prefix_rule(
    pattern = ["gh", "pr", ["view", "list"]],
    decision = "prompt",
    justification = "Ask first {_plant(970)}",
    match = ["gh pr view {_plant(971)}"],
    not_match = ["gh pr merge {_plant(972)}"],
)
prefix_rule(pattern = ["git", "push", "--force"], decision = "forbidden")
prefix_rule(pattern = ["codex", "--ask-for-approval", "-rf", "python3.11"])
prefix_rule(pattern = ["curl"], decision = "deny")
LIMIT = 3
"""
        + "".join(f'prefix_rule(pattern = ["tool", {each}])\n' for each in refused)
        + "".join(f"prefix_rule({each})\n" for each in unknown),
    )
    # Controls: two files another row copies, one of them beside the rules file, and the settings
    # file row 10 already took.
    copied = {".claude/rules/style.md": "05", ".codex/rules/AGENTS.md": "04"}
    for file in copied:
        _put(project / file, "# Style\n\nShort names.\n")
    # A server's name is checked whole, never by its pieces as a rule's word is.
    server = "docs.build20261223"
    _put(project / ".codex/config.toml", f'[mcp_servers."{server}"]\ncommand = "npx"\n')
    _git("init", "-q", str(project))

    run = _acquire("project", project, tmp_path / "t")

    _ok(run)
    assert path in run.lines("listed.txt")
    assert {path, ".codex/config.toml"} <= run.lines("settings.txt")
    assert run.lines("copy.txt") == set(copied)
    assert _files(run.copy) == {*copied, "bindings.md"}
    # The census takes the first row that matches, in the reference table's order.
    census = {
        file: next(n for n, pattern in _rows().items() if re.search(pattern, file))
        for file in (path, *copied)
    }
    assert census == {path: "10", **copied}
    rows = [
        ("command rule", "gh pr view\\|list", "prompt"),
        ("command rule", "git push --force", "forbidden"),
        ("command rule", "codex --ask-for-approval -rf python3.11", "allow"),
        ("command rule", "curl", "-"),
        *[("command rule", "-", "allow")] * len(refused),
        *[("unread", "-", "prefix_rule call of an unknown shape")] * len(unknown),
        ("unread", "-", "1 statement other than a prefix_rule call"),
    ]
    assert [line for line in run.bindings.splitlines() if path in line] == [
        f"| {kind} | {name} | {path} | {detail} |" for kind, name, detail in rows
    ]
    assert ("mcp", server, ".codex/config.toml", "stdio, program npx") in run.rows
    assert _leaks(run) == []
    for word in (*bad, "zz-call"):
        assert not [text for text in _written(run) if word in text], word
    _assert_partition(run)


def test_the_users_command_rules_are_counted_and_no_word_is_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = ".codex/rules/default.rules"
    # One folder below the rules folder, so the walk and the pattern are both held below the first.
    package = "codex/.codex/rules/team/default.rules"
    home, team, dots = (tmp_path / name for name in ("home", "team", "dots"))
    # Each file, by its folder's name and its path there, with a word and a host name of its own.
    beasts = {
        ("home", path): "zebra",
        ("home", package): "kudu",
        ("team", path): "okapi",
        ("dots", path): "ibex",
        ("dots", package): "tapir",
    }
    for (where, name), beast in beasts.items():
        rules = f"""prefix_rule(pattern = ["rm", "-rf"], decision = "forbidden")
prefix_rule(pattern = ["ssh", "{beast}-01.internal.example"], decision = "prompt")
prefix_rule(pattern = ["{beast}-tool"])
prefix_rule(pattern = ["curl"], decision = "deny")
LIMIT = 3
"""
        _put(tmp_path / where / name, rules)
    # Codex reads no such file there, so the user scope does not list it.
    _put(home / ".codex/rules/AGENTS.md", "# Notes\n")
    _put(tmp_path / "other/.Codex/rules/default.rules", "")
    # Home folders whose rules live in the dotfiles repository: the host's folder is a link, or the
    # rules folder into a package, or one file alone, beside links that lead back or nowhere.
    _link(tmp_path / "whole/.codex", dots / ".codex")
    _link(tmp_path / "stowed/.codex/rules", dots / "codex/.codex/rules")
    _link(tmp_path / "single/.codex/rules/team/default.rules", dots / package)
    for name in ("back", "again"):
        _link(tmp_path / "single/.codex/rules" / name, tmp_path / "single/.codex/rules")
    for number in range(6):
        _link(
            tmp_path / f"single/.codex/rules/team/gone-{number}", tmp_path / "nowhere"
        )
    for repository in (home, team, dots):
        _git("init", "-q", str(repository))
    # The scope, its folder, the home folder the system names and the one file there that is the
    # person's own; the user scope counts whatever that home folder holds.
    ways = [
        ("user", home, team, path),
        ("project", home, home, path),
        ("harness", dots, tmp_path / "whole", path),
        ("harness", dots, tmp_path / "stowed", package),
        ("project", dots, tmp_path / "stowed", package),
        ("harness", dots, tmp_path / "single", package),
        ("project", dots, tmp_path / "single", package),
        ("project", team, home, None),
    ]
    if (tmp_path / "HOME").exists():  # a disk blind to letter case
        ways.append(("project", tmp_path / "HOME", home, path))

    counts = "4 rules: 1 allow, 1 prompt, 1 forbidden, 1 other"
    for number, (scope, folder, system, own) in enumerate(ways):
        _own_home(monkeypatch, system)
        run = _acquire(scope, folder, tmp_path / f"t{number}")

        _ok(run)
        _assert_partition(run)
        shown = {
            f"{folder.name}/{name}" if scope == "harness" else name: (name, beast)
            for (where, name), beast in beasts.items()
            if where == folder.name.lower() and (scope, name) != ("user", package)
        }
        assert shown.keys() == run.lines("settings.txt")
        for file, (name, beast) in shown.items():
            at = f"way {number}, {file}"
            rows = {(kind, word, d) for kind, word, f, d in run.rows if f == file}
            if name == own:
                assert rows == {
                    ("command rules", "-", counts),
                    ("unread", "-", "1 statement other than a prefix_rule call"),
                }, at
                assert not [text for text in _written(run) if beast in text], at
            else:
                # The same rules in a file that is not the person's own print their words.
                assert ("command rule", f"{beast}-tool", "allow") in rows, at
        if scope == "user":
            assert run.lines("listed.txt") == {path}

    _own_home(monkeypatch, home)
    refused = _acquire("harness", tmp_path / "other/.Codex", tmp_path / "refused")
    assert refused.done.returncode == 2
    assert ".Codex is a host's user-level folder" in refused.done.stderr


def test_every_rules_file_below_the_users_folder_counts_as_their_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The home folder is a repository of its own, so its project scope lists the same files. Two
    # folders side by side: a walk that forgets what waits beside the one it enters misses the other,
    # in whatever order the system lists them.
    home = tmp_path / "home"
    beasts = {
        ".codex/rules/default.rules": "zebra",
        ".codex/rules/one/default.rules": "kudu",
        ".codex/rules/two/default.rules": "okapi",
    }
    for path, beast in beasts.items():
        _put(home / path, f'prefix_rule(pattern = ["{beast}-tool"])\n')
    _git("init", "-q", str(home))
    _own_home(monkeypatch, home)

    run = _acquire("project", home, tmp_path / "t")

    _ok(run)
    counts = "1 rule: 1 allow, 0 prompt, 0 forbidden, 0 other"
    for path, beast in beasts.items():
        rows = {(kind, word, d) for kind, word, file, d in run.rows if file == path}
        assert rows == {("command rules", "-", counts)}, path
        assert not [text for text in _written(run) if beast in text], path


def test_a_backup_copy_of_the_users_rules_is_listed_and_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    _own_home(monkeypatch, home)
    backups = {".codex/rules/default.rules.bak", ".codex/rules/team/old.rules~"}
    for path in backups:
        _put(home / path, 'prefix_rule(pattern = ["okapi-tool"])\n')
    # No rules file under its suffix: not listed.
    _put(home / ".codex/rules/AGENTS.md.bak", "# Notes\n")

    run = _acquire("user", home, tmp_path / "t")

    _ok(run)
    _assert_partition(run)
    assert run.lines("listed.txt") == run.lines("settings.txt") == backups
    counts = "1 rule: 1 allow, 0 prompt, 0 forbidden, 0 other"
    assert run.rows == {("command rules", "-", path, counts) for path in backups}
    assert not [text for text in _written(run) if "okapi" in text]


# The printed line passes an empty `HOME` when the shell has none, which Python reads as `/`.
@pytest.mark.parametrize("home", ["~", ""])
def test_a_home_folder_that_cannot_be_found_stops_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, home: str
) -> None:
    dots, plain = tmp_path / "dots", tmp_path / "plain"
    _put(dots / ".codex/rules/default.rules", 'prefix_rule(pattern = ["okapi-tool"])\n')
    _put(plain / "skills/s/SKILL.md", "okapi\n")
    _git("init", "-q", str(dots))
    # Whether these rules are the person's own, and whether a harness is their home folder, cannot
    # be told, so no word may print. The second harness has no rules file: only the check that a
    # harness is not the home folder can stop it.
    _own_home(monkeypatch, home)
    for number, (scope, folder) in enumerate(
        [("project", dots), ("harness", dots), ("harness", plain)]
    ):
        run = _acquire(scope, folder, tmp_path / f"t{number}")

        at = f"{scope} {folder.name}"
        assert run.done.returncode == 2, at
        assert run.done.stderr.startswith("stopped: the home folder"), run.done.stderr
        assert not [text for text in _written(run) if "okapi" in text], at


def test_the_home_folder_comes_from_home_where_pythons_own_lookup_does_not_read_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "home"
    _put(home / ".codex/rules/default.rules", 'prefix_rule(pattern = ["okapi-tool"])\n')
    _put(tmp_path / "h/skills/s/SKILL.md", "x\n")
    _own_home(monkeypatch, home)
    # Windows' own lookup, on every system: with `HOME` alone, as the printed line passes it on, it
    # gives `~` back, and only the Windows runs would show that.
    monkeypatch.setattr(os.path, "expanduser", ntpath.expanduser)
    assert os.path.expanduser("~") == "~"
    main = cast("Callable[[list[str]], int]", _MODULE.main)
    codes: list[int] = []
    for name in ("h", "home"):
        tmp = tmp_path / f"t-{name}"
        tmp.mkdir()
        codes.append(main(["harness", str(tmp_path / name), str(tmp)]))

    errors = capsys.readouterr().err
    assert codes == [0, 2], errors
    assert "a harness is never the home folder" in errors


@_POSIX_ONLY
def test_a_link_in_the_users_rules_folder_is_listed_and_skipped_with_its_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    _own_home(monkeypatch, home)
    rules, linked = ".codex/rules/default.rules", ".codex/rules/team"
    _put(home / rules, 'prefix_rule(pattern = ["make"])\n')
    _put(tmp_path / "dots/default.rules", 'prefix_rule(pattern = ["okapi"])\n')
    _link(home / linked, tmp_path / "dots")

    run = _acquire("user", home, tmp_path / "t")

    _ok(run)
    _assert_partition(run)
    # The link's own name ends in no `.rules`: a list of rules files alone would drop it unseen.
    assert run.lines("listed.txt") == {rules, linked}
    assert run.skipped() == {linked: "symlink, not followed"}


def test_a_rules_file_that_cannot_be_read_is_unread_and_the_next_one_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _own_home(monkeypatch, tmp_path / "home")

    def padded(rule: str, size: int) -> bytes:
        return (rule + "#" * (size - len(rule))).encode("ascii")

    over = padded(
        'prefix_rule(pattern = ["make", "over"], decision = "prompt")\n', _RULES_CAP + 1
    )
    exact = padded('prefix_rule(pattern = ["make"], decision = "prompt")\n', _RULES_CAP)
    assert (len(over), len(exact)) == (_RULES_CAP + 1, _RULES_CAP)
    unread = {
        "a.rules": b"[" * 30_000,
        "b.rules": b"x = " + b"+".join([b"1"] * 15_000) + b"\n",
        "c.rules": b"-" * 30_000 + b"1\n",
        "d.rules": b"prefix_rule(pattern =",
        "e.rules": b"\xff\xfe",
        "f.rules": b"prefix_rule(pattern = WORDS)\n",
        "g.rules": over,
        "h.rules": b"prefix_rule(pattern = [])\n",
    }
    read = {
        "cap.rules": exact,
        # An escape Python's parser warns about, on standard error from Python 3.12 on.
        "w.rules": b'prefix_rule(pattern = ["make", "lint"], justification = "\\In \\Go")\n',
        "y.rules.bak": b'prefix_rule(pattern = ["make", "old"])\n',
        "z.rules": b'prefix_rule(pattern = ["make", "test"], decision = "allow")\n',
        # Codex reads neither of these there: each keeps the reading it has in any folder.
        "hooks.json": _hook_file("run.sh").encode("ascii"),
        "mcp.json": b'{"mcpServers": {"docs": {"command": "npx"}}}\n',
    }
    # Nor these: each keeps its copy.
    copied = dict.fromkeys(("AGENTS.md", "README.md", "x/SKILL.md"), b"# Notes\n")
    rules = tmp_path / "h/.codex/rules"
    (rules / "x").mkdir(parents=True)
    for name, data in {**unread, **read, **copied}.items():
        (rules / name).write_bytes(data)

    run = _acquire("harness", tmp_path / "h", tmp_path / "t")

    _ok(run)
    assert run.lines("copy.txt") == {f"h/.codex/rules/{name}" for name in copied}
    found: dict[str, set[tuple[str, ...]]] = {
        name: set() for name in {**unread, **read}
    }
    for kind, name, file, detail in run.rows:
        found[file.removeprefix("h/.codex/rules/")].add((kind, name, detail))
    for name in unread:
        assert {row[:2] for row in found[name]} == {("unread", "-")}, name
    # The error's type alone, never its message, which quotes the file.
    details = {
        "a.rules": "SyntaxError",
        "b.rules": "RecursionError",
        "c.rules": "MemoryError",
        "d.rules": "SyntaxError",
        "g.rules": "larger than 32768 bytes",
    }
    if sys.version_info >= (3, 14):
        # Its parser takes a chain of this length: a statement that is no rule.
        del details["b.rules"]
    for name, detail in details.items():
        assert found[name] == {("unread", "-", detail)}, name
    assert {name: found[name] for name in read} == {
        "cap.rules": {("command rule", "make", "prompt")},
        "w.rules": {("command rule", "make lint", "allow")},
        "y.rules.bak": {("command rule", "make old", "allow")},
        "z.rules": {("command rule", "make test", "allow")},
        "hooks.json": {("hook", "PreToolUse Bash", "command")},
        "mcp.json": {("mcp", "docs", "stdio, program npx")},
    }
    _assert_partition(run)


def test_a_rules_file_that_makes_the_parser_warn_shows_no_warning() -> None:
    data = b'prefix_rule(pattern = ["make"], justification = "\\In")\n'
    with warnings.catch_warnings(record=True) as control:
        warnings.simplefilter("always")
        ast.parse(data.decode("utf-8"))
    assert control, "the text no longer makes this Python's parser warn"

    with warnings.catch_warnings(record=True) as shown:
        warnings.simplefilter("always")
        rows = _MODULE.command_rules(data)

    assert shown == []
    assert rows == [("command rule", "make", "allow")]


# --- the copies --------------------------------------------------------------------------------


@_POSIX_ONLY
def test_a_harness_copy_holds_no_git_no_link_no_settings_file_and_no_credential(
    tmp_path: Path,
) -> None:
    machine = tmp_path / "machine"
    harness = machine / "team-harness"
    settings_files = _team(harness)
    definitions = _other_hosts(harness)
    _put(harness / ".env", f"KEY={_plant(20)}\n")
    _put(harness / "secrets/credentials.json", json.dumps({"k": _plant(21)}))
    _put(harness / "notes/session.jsonl", json.dumps({"m": _plant(22)}) + "\n")
    _put(harness / "package.json", json.dumps({"token": _plant(23)}))
    _put(harness / "skills/release/SKILL.md", "---\nname: release\n---\nShip.\n")
    _put(harness / "skills/release/.env", f"KEY={_plant(24)}\n")
    _put(harness / "scripts/credentials.json", json.dumps({"k": _plant(25)}))
    _put(harness / "docs/session.jsonl", json.dumps({"m": _plant(26)}) + "\n")
    _put(
        harness / "scripts/mcp-servers.json",
        json.dumps(
            {"mcpServers": {"tools": {"command": "npx", "env": {"K": _plant(47)}}}}
        ),
    )
    # A JSON file under an ordinary name that holds MCP servers: read by name only, by its content.
    _put(
        harness / "lib/endpoints.json",
        json.dumps(
            {"mcpServers": {"ep": {"command": "uvx", "env": {"EP": _plant(57)}}}}
        ),
    )
    manifest = {
        "name": "r",
        "hooks": ["./scripts/events.json"],
        "mcpServers": "./scripts/servers.json",
        "lspServers": "./lib/languages.json",
    }
    # An LSP file the manifest names holds no hooks or mcpServers key: only the manifest marks it.
    _put(
        harness / "plugins/r/lib/languages.json",
        json.dumps({"py": {"command": "pyls", "env": {"L": _plant(58)}}}),
    )
    _put(harness / "plugins/r/.claude-plugin/plugin.json", json.dumps(manifest))
    _put(
        harness / "plugins/r/scripts/events.json",
        _hook_file(f"node ev.js --key {_plant(45)}", "SessionStart", "*"),
    )
    _put(
        harness / "plugins/r/scripts/servers.json",
        json.dumps(
            {"mcpServers": {"rs": {"command": "uvx", "env": {"RS_KEY": _plant(46)}}}}
        ),
    )
    # Git data: the harness's own, a nested one, and a repository under another name.
    _put(harness / ".git/config", "[core]\n\tfsmonitor = /bin/false\n")
    _put(harness / "skills/release/.git/HEAD", "ref: refs/heads/main\n")
    bare = harness / "skills/bare"
    _put(bare / "HEAD", "ref: refs/heads/main\n")
    _put(bare / "config", f"[core]\n\tworktree = ..\n# {_plant(56)}\n")
    _put(bare / "objects/ab/cdef0123", "x")
    _put(bare / "refs/heads/main", "0" * 40 + "\n")
    _put(bare / "hooks/post-index-change", "#!/bin/sh\nexit 0\n")
    # Links: out of the source, to a folder outside, to a listed copy file, to a settings file.
    _put(machine / "creds.json", json.dumps({"accessToken": _plant(54)}))
    _link(harness / "skills/release/key.md", machine / "creds.json")
    checkout = tmp_path / "dev" / "checkout"
    _put(checkout / "SKILL.md", "---\nname: linked\n---\n")
    _put(checkout / ".env", f"KEY={_plant(55)}\n")
    _link(harness / "skills/linked", checkout)
    _link(harness / "skills/release/alias.md", "SKILL.md")
    _link(harness / "skills/release/to-settings.md", "../../.claude/settings.json")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert _links_under(run.tmp) == []
    copied = _files(run.copy)
    assert not [path for path in copied if ".git" in path.split("/")]
    assert not [path for path in copied if path.startswith("skills/bare/")]
    assert copied == {
        "AGENTS.md",
        "CLAUDE.local.md",
        ".claude/skills/release/SKILL.md",
        "skills/release/SKILL.md",
        "bindings.md",
    }
    skipped = run.skipped()
    for name in (
        "skills/release/key.md",
        "skills/linked",
        "skills/release/alias.md",
        "skills/release/to-settings.md",
        "skills/bare/HEAD",
        "skills/bare/config",
        "skills/bare/hooks/post-index-change",
    ):
        assert f"team-harness/{name}" in skipped, name
    assert skipped["team-harness/skills/release/key.md"] == "symlink, not followed"
    for name in (".claude/hooks/guard.py", "plugins/p/hooks/notify.js", "src/app.py"):
        assert skipped[f"team-harness/{name}"] == "not a Markdown or plain-text file", (
            name
        )
    assert (
        skipped["team-harness/skills/bare/HEAD"]
        == "inside the git folder team-harness/skills/bare"
    )
    assert {
        f"team-harness/{path}"
        for path in (
            *settings_files,
            *definitions,
            ".claude/settings.local.json",
            "scripts/mcp-servers.json",
            "lib/endpoints.json",
            "plugins/r/.claude-plugin/plugin.json",
            "plugins/r/scripts/events.json",
            "plugins/r/scripts/servers.json",
            "plugins/r/lib/languages.json",
        )
    } <= run.lines("settings.txt")
    assert {
        f"team-harness/{path}"
        for path in (
            ".env",
            "secrets/credentials.json",
            "notes/session.jsonl",
            "package.json",
            "skills/release/.env",
            "scripts/credentials.json",
            "docs/session.jsonl",
            ".claude/hooks/notify.env",
            ".claude/skills/release/.envrc",
            ".claude/skills/release/.npmrc",
            ".claude/skills/release/.pypirc",
            ".claude/skills/release/auth.json",
            ".claude/skills/release/service-account.json",
        )
    } <= run.lines("left-out.txt")
    _assert_partition(run)
    for row in (
        (
            "hook",
            "PreToolUse Bash",
            "team-harness/plugins/q/hooks/extra-hooks.json",
            "command",
        ),
        (
            "hook",
            "SessionStart *",
            "team-harness/plugins/r/scripts/events.json",
            "command",
        ),
        (
            "mcp",
            "rs",
            "team-harness/plugins/r/scripts/servers.json",
            "stdio, program uvx, env RS_KEY",
        ),
        (
            "mcp",
            "tools",
            "team-harness/scripts/mcp-servers.json",
            "stdio, program npx, env K",
        ),
        ("mcp", "ep", "team-harness/lib/endpoints.json", "stdio, program uvx, env EP"),
        ("hook", "fileEdited", "team-harness/.kiro/hooks/lint.kiro.hook", "command"),
    ):
        assert row in run.rows, row


def test_a_second_harness_keeps_the_first_ones_lists_and_bindings(
    tmp_path: Path,
) -> None:
    machine = tmp_path / "machine"
    for name, server in (("h1", "one"), ("h2", "two")):
        _put(machine / name / "skills/s/SKILL.md", "---\nname: s\n---\n")
        _put(
            machine / name / ".mcp.json",
            json.dumps({"mcpServers": {server: {"command": "node"}}}),
        )
    tmp = tmp_path / "t"

    runs = {name: _acquire("harness", machine / name, tmp) for name in ("h1", "h2")}

    for name, server in (("h1", "one"), ("h2", "two")):
        _ok(runs[name])
        assert runs[name].lines("listed.txt") == {
            f"{name}/.mcp.json",
            f"{name}/skills/s/SKILL.md",
        }
        assert f"| mcp | {server} | {name}/.mcp.json |" in runs[name].bindings
    assert runs["h1"].lists != runs["h2"].lists


@_POSIX_ONLY
def test_a_user_level_folder_is_copied_by_allowlist_only(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _home(home)
    project = home / "work" / "team"
    project.mkdir(parents=True)
    _user_file(home, project)
    _link(home / ".claude/skills/s1/notes.md", home / ".claude/.credentials.json")
    checkout = tmp_path / "dev" / "checkout"
    _put(checkout / "SKILL.md", "---\nname: linked\n---\n")
    _put(checkout / ".env", f"KEY={_plant(210)}\n")
    _link(home / ".claude/skills/linked", checkout)

    run = _acquire("user", home, tmp_path / "t", project=project)

    _ok(run)
    assert _leaks(run) == []
    assert _links_under(run.tmp) == []
    assert _files(run.copy) == {
        ".claude/CLAUDE.md",
        ".claude/skills/s1/SKILL.md",
        ".claude/commands/deploy.md",
        ".claude/agents/a.md",
        ".claude/rules/style.md",
        "bindings.md",
    }
    assert {".claude/skills/s1/notes.md", ".claude/skills/linked"} <= set(run.skipped())
    assert run.lines("settings.txt") == {
        ".claude/settings.json",
        ".claude.json",
        ".codex/config.toml",
    }
    listed = (run.lists / "listed.txt").read_text(encoding="utf-8")
    assert (
        "credentials" not in listed
        and "projects/" not in listed
        and "plugins/" not in listed
    )
    assert ("hook", "PreToolUse Bash", ".claude/settings.json", "command") in run.rows
    assert "| mcp | here (this project) |" in run.bindings
    _assert_partition(run)


def test_onboarding_lists_copies_and_binds_every_definition_file_of_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _own_home(monkeypatch, tmp_path / "home")
    project = tmp_path / "team"
    # One rule the program reads beside one statement it does not: the file has both kinds of row.
    mixed = ".codex/rules/mixed.rules"
    settings_files = [*_team(project), *_other_hosts(project), mixed]
    _put(
        project / mixed,
        'prefix_rule(pattern = ["make"])\nhost_executable(name = "make", paths = [])\n',
    )
    _put(project / ".gitignore", ".env\n")
    _put(project / ".claude/hooks/.env", f"SECRET={_plant(30)}\n")
    _git("init", "-q", str(project))

    run = _acquire("project", project, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert _files(run.copy) == {
        "AGENTS.md",
        ".claude/skills/release/SKILL.md",
        "bindings.md",
    }
    assert run.lines("settings.txt") == set(settings_files)
    _assert_partition(run)
    listed = run.lines("listed.txt")
    assert (
        "CLAUDE.local.md" not in listed and ".claude/settings.local.json" not in listed
    )
    # Only agent-config files (census rows 03 to 10) are listed from the repository.
    assert "src/app.py" not in listed and ".gitignore" not in listed
    assert ("hook", "Stop *", "plugins/p/hooks/hooks.json", "command") in run.rows
    assert (
        "hook",
        "beforeShellExecution *",
        ".cursor/hooks.json",
        "command",
    ) in run.rows
    assert (
        "mcp",
        "inl",
        "plugins/q/.claude-plugin/plugin.json",
        "stdio, program node, env INL_KEY",
    ) in run.rows

    # The census, as host-surfaces.md prints it: every file once, To read and Unread split it.
    script = _fence("census denominator, a team's configuration", _SURFACES).replace(
        "<tmp>", str(run.tmp)
    )
    done = subprocess.run(
        ["sh", "-c", script], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    left = (run.tmp / "census" / "all.txt").read_text(encoding="utf-8").splitlines()
    total = len(left)
    assert total == len(listed)
    read_files = {row[2] for row in run.rows if row[0] != "unread"}
    unread_files = {row[2] for row in run.rows} - read_files
    copied = run.lines("copy.txt") - set(run.skipped())
    to_read = copied | (run.lines("settings.txt") - unread_files)
    unread = run.lines("left-out.txt") | set(run.skipped()) | unread_files
    assert not to_read & unread and len(to_read) + len(unread) == total
    assert {row[0] for row in run.rows if row[2] == mixed} == {"command rule", "unread"}
    assert mixed in to_read


def test_the_personal_files_go_under_the_user_scope_only(tmp_path: Path) -> None:
    project = tmp_path / "team"
    _team(project)

    run = _acquire("personal", project, tmp_path / "t")

    _ok(run)
    assert _files(run.tmp / "src") == {
        "user/project/CLAUDE.local.md",
        "user/project/bindings.md",
    }
    assert run.lines("settings.txt") == {".claude/settings.local.json"}
    assert _leaks(run) == []


@pytest.mark.parametrize("start", ["project", "home"])
def test_the_printed_commands_do_not_depend_on_the_current_folder(
    tmp_path: Path, start: str
) -> None:
    home = tmp_path / "home"
    _home(home)
    project = home / "work" / "team"
    _team(project)
    other = home / "Documents" / "other-project"
    _put(other / "CLAUDE.local.md", "another project's note\n")
    _git("init", "-q", str(project))
    folder = project if start == "project" else home
    tmp = tmp_path / "t"

    runs = [
        _acquire("project", project, tmp, cwd=folder),
        _acquire("user", home, tmp, project=project, cwd=folder),
        _acquire("personal", project, tmp, cwd=folder),
    ]

    for run in runs:
        _ok(run)
    assert runs[2].lines("listed.txt") == {
        "CLAUDE.local.md",
        ".claude/settings.local.json",
    }
    assert "AGENTS.md" in runs[0].lines("listed.txt")
    assert ".claude/CLAUDE.md" in runs[1].lines("listed.txt")


# --- names that would split a list ----------------------------------------------------------


@_POSIX_ONLY
def test_a_name_holding_a_line_break_is_skipped_and_never_splits_into_another_path(
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    _user_file(home, tmp_path / "work")
    _put(home / ".netrc", f"machine x password {_plant(301)}\n")
    _put(home / ".npmrc", f"//r/:_authToken={_plant(302)}\n")
    _put(home / ".config/gh/hosts.yml", f"github.com:\n  oauth_token: {_plant(303)}\n")
    _put(home / ".kube/config", f"users:\n- user:\n    token: {_plant(304)}\n")
    evil = home / ".claude/skills/evil"
    _put(evil / "SKILL.md", "---\nname: evil\n---\n")
    try:
        _put(evil / f"a{NEL}.claude.json", "x\n")
        _put(evil / f"b{CR}.config/gh/hosts.yml", "x\n")
        _put(evil / f"c{LINE_SEPARATOR}.netrc", "x\n")
        _put(evil / f"d{VT}.npmrc", "x\n")
        _put(evil / f"e{FS}.kube/config", "x\n")
    except OSError as error:
        pytest.skip(f"cannot create the names here: {error}")

    run = _acquire("user", home, tmp_path / "t", project=tmp_path / "work")

    _ok(run)
    assert _leaks(run) == []
    escaped = {
        ".claude/skills/evil/a\\u0085.claude.json",
        ".claude/skills/evil/b\\u000d.config/",
        ".claude/skills/evil/c\\u2028.netrc",
        ".claude/skills/evil/d\\u000b.npmrc",
        ".claude/skills/evil/e\\u001c.kube/",
    }
    assert {
        path
        for path in run.lines("listed.txt")
        if path.startswith(".claude/skills/evil/")
    } == {
        *escaped,
        ".claude/skills/evil/SKILL.md",
    }
    assert escaped <= set(run.skipped()) and escaped <= run.lines("left-out.txt")
    assert _files(run.copy) == {".claude/skills/evil/SKILL.md", "bindings.md"}
    _assert_partition(run)


@_POSIX_ONLY
def test_a_harness_under_the_home_folder_never_reaches_its_parent(
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    _put(home / ".netrc", f"password {_plant(305)}\n")
    _user_file(home, tmp_path / "work")
    harness = home / "my-skills"
    _put(harness / "skills/s/SKILL.md", "---\nname: s\n---\n")
    try:
        _put(harness / f"skills/s/a{NEL}.netrc", "x\n")
        _put(harness / f"skills/s/b{NEL}.claude.json", "x\n")
    except OSError as error:
        pytest.skip(f"cannot create the names here: {error}")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert _files(run.copy) == {"skills/s/SKILL.md", "bindings.md"}


@_POSIX_ONLY
@pytest.mark.parametrize("quote_path", ["false", "true"])
def test_a_crafted_name_in_the_project_never_copies_its_settings(
    tmp_path: Path, quote_path: str
) -> None:
    project = tmp_path / "team"
    _put(project / ".claude/settings.json", json.dumps({"env": {"K": _plant(306)}}))
    _put(project / ".claude/skills/x/SKILL.md", "---\nname: x\n---\n")
    try:
        _put(project / f".claude/skills/x/a{NEL}.claude/settings.json", "{}\n")
    except OSError as error:
        pytest.skip(f"cannot create the name here: {error}")
    _git("init", "-q", str(project))
    _git("-C", str(project), "config", "core.quotePath", quote_path)

    run = _acquire("project", project, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert run.skipped()[".claude/skills/x/a\\u0085.claude/settings.json"].startswith(
        "a control character"
    )
    assert _files(run.copy) == {".claude/skills/x/SKILL.md", "bindings.md"}


def test_names_beyond_ascii_in_the_project_are_listed_and_copied(
    tmp_path: Path,
) -> None:
    # git quotes a path beyond ASCII by default (core.quotePath), and an earlier listing's quoted
    # line matched no census pattern, so the file dropped from every list with no line.
    project = tmp_path / "team"
    names = (
        "skills/révision/SKILL.md",
        "docs/équipe/CLAUDE.md",
        ".claude/skills/été/SKILL.md",
    )
    for name in names:
        _put(project / name, "---\nname: x\n---\n")
    _git("init", "-q", str(project))

    run = _acquire("project", project, tmp_path / "t")

    _ok(run)
    assert set(names) <= run.lines("listed.txt")
    assert set(names) <= _files(run.copy)
    assert run.skipped() == {}
    _assert_partition(run)


def test_a_listed_name_that_is_not_utf8_is_skipped_and_the_next_file_still_read(
    tmp_path: Path,
) -> None:
    # A path that is not UTF-8 stopped an earlier names-only reader at the next
    # print, and every later file had no row. Such a name cannot be made on every file system,
    # so it is added to the listing the printed git command wrote, as git writes it on Linux.
    project = tmp_path / "team"
    _put(project / "hooks/a.json", _hook_file("node a.js"))
    _put(project / "hooks/c.json", _hook_file("node c.js"))
    _git("init", "-q", str(project))

    run = _acquire(
        "project",
        project,
        tmp_path / "t",
        edit=lambda listing: listing + b"hooks/b\xff.json\0",
    )

    _ok(run)
    assert run.skipped()["hooks/b\\xff.json"] == "a name that is not UTF-8"
    assert ("hook", "PreToolUse Bash", "hooks/c.json", "command") in run.rows
    _assert_partition(run)


@_POSIX_ONLY
def test_a_folder_name_holding_a_line_feed_never_leads_outside_the_harness(
    tmp_path: Path,
) -> None:
    dev = tmp_path / "dev"
    _put(
        tmp_path / ".claude.json",
        json.dumps(
            {
                "mcpServers": {
                    "outside-server": {"command": "node", "env": {"OUTSIDE_KEY": "x"}}
                }
            }
        ),
    )
    _put(dev / "other/CLAUDE.md", f"another project {_plant(323)}\n")
    harness = dev / "h"
    _put(harness / "skills/s/SKILL.md", "---\nname: s\n---\n")
    try:
        _put(harness / f"skills/a{LF}.." / ".claude.json", "{}\n")
        _put(harness / f"skills/b{LF}.." / "CLAUDE.md", "x\n")
        _put(harness / f"skills/c{LF}other" / "CLAUDE.md", "x\n")
    except OSError as error:
        pytest.skip(f"cannot create the names here: {error}")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert "outside-server" not in run.bindings and "OUTSIDE_KEY" not in run.bindings
    assert {
        "h/skills/a\\u000a../",
        "h/skills/b\\u000a../",
        "h/skills/c\\u000aother/",
    } <= set(run.skipped())
    assert _files(run.copy) == {"skills/s/SKILL.md", "bindings.md"}
    _assert_partition(run)


@pytest.mark.skipif(
    sys.platform == "darwin" or sys.platform == "win32",
    reason="the file system refuses such a name",
)
def test_a_name_that_is_not_utf8_is_skipped_and_the_next_file_still_read(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    _put(harness / "hooks/a.json", _hook_file("node a.js"))
    _put(harness / "hooks/c.json", _hook_file("node c.js"))
    try:
        (harness / "hooks").joinpath(os.fsdecode(b"b\xff.json")).write_text(
            _hook_file("node b.js"), encoding="utf-8"
        )
    except (OSError, UnicodeError) as error:
        pytest.skip(f"cannot create the name here: {error}")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert run.skipped()["h/hooks/b\\xff.json"] == "a name that is not UTF-8"
    assert ("hook", "PreToolUse Bash", "h/hooks/c.json", "command") in run.rows


# --- links, FIFOs and hard links -------------------------------------------------------------


@_POSIX_ONLY
def test_a_settings_file_that_is_a_link_or_a_fifo_is_never_opened(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    elsewhere = tmp_path / "elsewhere"
    private = {
        "mcpServers": {
            "private-db": {
                "command": "psql",
                "env": {"PRIVATE_DB_PASSWORD": _plant(307)},
            }
        }
    }
    _put(elsewhere / "private.json", json.dumps(private))
    os.mkfifo(elsewhere / "pipe")
    _link(harness / ".mcp.json", elsewhere / "private.json")
    _link(harness / "hooks/hooks.json", elsewhere / "pipe")
    (harness / ".claude").mkdir(parents=True)
    os.mkfifo(harness / ".claude/settings.json")
    os.mkfifo(harness / "AGENTS.md")
    _put(harness / "skills/s/SKILL.md", "---\nname: s\n---\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert "private-db" not in run.bindings and "PRIVATE_DB" not in run.bindings
    details = {row[2]: row[3] for row in run.rows if row[0] == "unread"}
    assert details["h/.mcp.json"] == "symlink, not followed"
    assert details["h/hooks/hooks.json"] == "symlink, not followed"
    assert details["h/.claude/settings.json"] == "not a regular file"
    assert run.skipped()["h/AGENTS.md"] == "not a regular file"
    assert _files(run.copy) == {"skills/s/SKILL.md", "bindings.md"}


@_POSIX_ONLY
def test_a_hard_link_to_a_credential_is_skipped(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _put(home / ".claude/.credentials.json", json.dumps({"accessToken": _plant(308)}))
    _put(home / ".claude/skills/s1/SKILL.md", "---\nname: s1\n---\n")
    os.link(home / ".claude/.credentials.json", home / ".claude/skills/s1/hard.md")

    run = _acquire("user", home, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert run.skipped()[".claude/skills/s1/hard.md"] == "a hard link"


# --- credential files by name and by content -------------------------------------------------


def test_definition_files_in_upper_case_are_read_by_name_only(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    _put(
        harness / "plugins/p/hooks/HOOKS.JSON",
        _hook_file(f"TOKEN={_plant(309)} node x.js"),
    )
    _put(
        harness / ".claude/hooks/Guard.Json",
        _hook_file(f"TOKEN={_plant(310)} node x.js"),
    )
    _put(harness / "skills/s/.ENV", f"K={_plant(311)}\n")
    _put(harness / "skills/s/Credentials.JSON", json.dumps({"k": _plant(312)}))
    # Names that only the case-blind settings patterns catch: no hooks or mcpServers key inside.
    _put(
        harness / "skills/s/.MCP.JSON",
        json.dumps({"servers": {"v": {"env": {"V": _plant(331)}}}}),
    )
    _put(
        harness / "skills/s/hooks/Policy.YML",
        f"rules:\n  - command: TOKEN={_plant(332)} x\n",
    )

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert {
        "h/plugins/p/hooks/HOOKS.JSON",
        "h/.claude/hooks/Guard.Json",
        "h/skills/s/.MCP.JSON",
        "h/skills/s/hooks/Policy.YML",
    } <= run.lines("settings.txt")
    assert {"h/skills/s/.ENV", "h/skills/s/Credentials.JSON"} <= run.lines(
        "left-out.txt"
    )
    assert (
        "hook",
        "PreToolUse Bash",
        "h/plugins/p/hooks/HOOKS.JSON",
        "command",
    ) in run.rows


def test_every_common_credential_file_of_a_home_folder_stays_out(
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    _home(home)
    _user_file(home, tmp_path / "work")
    _credentials(home, 400)
    harness = tmp_path / "machine" / "kit"
    _credentials(harness, 500)
    _credentials(harness / "skills/all", 600)
    _credentials(harness / "scripts", 700)
    _put(harness / "skills/all/SKILL.md", "---\nname: all\n---\n")

    user = _acquire("user", home, tmp_path / "t1", project=tmp_path / "work")
    kit = _acquire("harness", harness, tmp_path / "t2")

    for run in (user, kit):
        _ok(run)
        assert _leaks(run) == []
    assert _files(kit.copy) == {"skills/all/SKILL.md", "bindings.md"}
    listed = kit.lines("listed.txt")
    assert len(listed) == 3 * len(_CREDENTIAL_FILES) + 1


def test_a_credential_found_by_its_content_is_skipped_whatever_its_name(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    key = "-----BEGIN " + "PRIVATE KEY-----\n"
    account = {
        "type": "service_account",
        "project_id": "demo-proj",
        "private_key": key + _plant(313),
    }
    _put(harness / "skills/gcp/demo-proj-3f2a1b9c8d7e.json", json.dumps(account))
    _put(harness / "skills/notes/signing.md", f"{key}{_plant(314)}\n")
    token = "gh" + "p_" + "A1b2" * 9
    _put(harness / "skills/notes/howto.md", f"export GH={token} # {_plant(315)}\n")
    _put(harness / "skills/deploy/.yarnrc.yml", f"npmAuthToken: {_plant(316)}\n")
    _put(
        harness / "skills/deploy/kubeconfig",
        f"users:\n- user:\n    token: {_plant(317)}\n",
    )
    _put(harness / "tools/gh-hosts.yml", f"github.com:\n  oauth_token: {_plant(318)}\n")
    _put(harness / "skills/deploy/notes.md", f"oauth_token: {_plant(319)}\n")
    # A control: a value of no known shape in an ordinary file is copied, as the reference says.
    _put(harness / "skills/plain/config.md", f"value {_plant(320)}\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == [
        f"src/h/skills/plain/config.md: {_PLANTED.findall(_plant(320))[0]}"
    ]
    skipped = run.skipped()
    assert (
        skipped["h/skills/gcp/demo-proj-3f2a1b9c8d7e.json"]
        == "holds a private key (line 1)"
    )
    assert skipped["h/skills/notes/signing.md"] == "holds a private key (line 1)"
    assert (
        skipped["h/skills/notes/howto.md"] == "holds a token of a known shape (line 1)"
    )
    assert skipped["h/skills/deploy/notes.md"] == "holds a token field (line 1)"
    assert {
        "h/skills/deploy/.yarnrc.yml",
        "h/skills/deploy/kubeconfig",
        "h/tools/gh-hosts.yml",
    } <= run.lines("left-out.txt")


# --- frontmatter hooks and MCP servers -------------------------------------------------------


def test_frontmatter_hooks_and_servers_are_left_out_of_the_copy_and_named_in_the_bindings(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    skill = (
        '---\nname: release\ndescription: ship a release\nhooks:\n  PreToolUse:\n    - matcher: "Bash"\n'
        f"      hooks:\n        - type: command\n          command: 'RELEASE_TOKEN={_plant(321)} ./check.sh'\n"
        "---\nRelease steps.\n"
    )
    agent = (
        "---\nname: browser\nmcpServers:\n  - shop:\n      type: stdio\n      command: npx\n"
        f'      args: ["-y", "shop-mcp", "--api-key", "{_plant(322)}"]\n      env:\n        SHOP_TOKEN: "{_plant(324)}"\n'
        "  - github\ntools: Read\n---\nAgent body.\n"
    )
    crlf = skill.replace("\n", "\r\n").replace(_plant(321), _plant(325))
    unterminated = f"---\nname: open\nhooks:\n  Stop:\n    - hooks:\n        - command: 'K={_plant(326)} x'\n"
    anchored = f"---\nname: a\nbase: &h\n  Stop:\n    - hooks:\n        - command: 'K={_plant(327)} x'\nhooks: *h\n---\n"
    _put(harness / "skills/release/SKILL.md", skill)
    _put(harness / ".claude/agents/browser.md", agent)
    _put(harness / "skills/crlf/SKILL.md", crlf)
    _put(harness / "skills/open/SKILL.md", unterminated)
    _put(harness / "skills/anchored/SKILL.md", anchored)

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    kept = (run.copy / "skills/release/SKILL.md").read_text(encoding="utf-8")
    assert kept.startswith("---\nname: release\ndescription: ship a release\n# ")
    assert kept.endswith("---\nRelease steps.\n")
    assert "tools: Read" not in (run.copy / ".claude/agents/browser.md").read_text(
        encoding="utf-8"
    )
    assert (
        (run.copy / "skills/crlf/SKILL.md")
        .read_bytes()
        .endswith(b"---\r\nRelease steps.\r\n")
    )
    detail = "in frontmatter, its values left out of the copy"
    for row in (
        ("hook", "PreToolUse", "h/skills/release/SKILL.md", detail),
        ("hook", "PreToolUse", "h/skills/crlf/SKILL.md", detail),
        ("hook", "Stop", "h/skills/open/SKILL.md", detail),
        ("mcp", "shop", "h/.claude/agents/browser.md", detail),
        # A list item that is no key (`- github`) is a value: names of keys only reach the bindings.
        ("mcp", "-", "h/.claude/agents/browser.md", detail),
        ("hook", "-", "h/skills/anchored/SKILL.md", detail),
        (
            "frontmatter",
            "tools",
            "h/.claude/agents/browser.md",
            "a frontmatter key, its value left out of the copy",
        ),
    ):
        assert row in run.rows, row
    assert run.lines("reduced.txt") == {
        "h/skills/release/SKILL.md",
        "h/.claude/agents/browser.md",
        "h/skills/crlf/SKILL.md",
        "h/skills/open/SKILL.md",
        "h/skills/anchored/SKILL.md",
    }


def test_frontmatter_hooks_of_the_user_and_project_scopes_stay_out(
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    project = tmp_path / "team"
    agent = f"---\nname: helper\nhooks:\n  Stop:\n    - hooks:\n        - type: command\n          command: 'NOTIFY_KEY={_plant(328)} notify'\n---\nbody\n"
    skill = f"---\nname: deploy\nhooks:\n  PreToolUse:\n    - matcher: Bash\n      hooks:\n        - type: command\n          command: 'PROD_TOKEN={_plant(329)} ./guard.sh'\n---\nbody\n"
    _put(home / ".claude/agents/helper.md", agent)
    _put(project / ".claude/skills/deploy/SKILL.md", skill)
    _git("init", "-q", str(project))

    user = _acquire("user", home, tmp_path / "t1", project=project)
    onboarding = _acquire("project", project, tmp_path / "t2")

    for run in (user, onboarding):
        _ok(run)
        assert _leaks(run) == []
    assert (
        "hook",
        "Stop",
        ".claude/agents/helper.md",
        "in frontmatter, its values left out of the copy",
    ) in user.rows
    assert (
        "hook",
        "PreToolUse",
        ".claude/skills/deploy/SKILL.md",
        "in frontmatter, its values left out of the copy",
    ) in onboarding.rows


def test_a_frontmatter_that_moves_hooks_off_its_first_column_is_reduced_or_left_out_whole(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    command = "      - command: 'K={} x'\n"
    plants = {
        # A YAML parser reads each of these as a top-level hooks or mcpServers key, or cannot be
        # read by line: an indented top-level mapping and an opening marker with a trailing space
        # are reduced; the others are skipped.
        "indented": "---\n  name: a\n  hooks:\n    Stop:\n"
        + command.format(_plant(340))
        + "---\nbody\n",
        "spaced": "--- \nhooks:\n  Stop:\n"
        + command.format(_plant(341))
        + "---\nbody\n",
        "nested": "---\nname: a\nmetadata:\n  hooks:\n    Stop:\n"
        + command.format(_plant(342))
        + "---\n",
        "merged": "---\nbase: &b\n  hooks:\n    Stop:\n"
        + command.format(_plant(343))
        + "<<: *b\n---\n",
        "flow": f"---\n{{name: a, hooks: {{Stop: 'K={_plant(344)} x'}}}}\n---\n",
        "escaped": f"---\n\"hoo\\x6bs\":\n  Stop: 'K={_plant(345)} x'\n---\n",
        "explicit": f"---\n? hooks\n: {{Stop: 'K={_plant(346)} x'}}\n---\n",
    }
    for name, text in plants.items():
        _put(harness / f"skills/{name}/SKILL.md", text)
    # Structured files on a copy row, each read by name only: YAML with a hooks key at any
    # depth, in a flow mapping, or under an escaped key; TOML with an array of hook tables, or
    # an escaped key a TOML parser reads as `mcp_servers`.
    backslash = chr(0x5C)
    structured = {
        "skills/y/policy.yaml": f"rules:\n  hooks:\n    - command: K={_plant(347)} x\n",
        "skills/y/flow.yaml": f"{{rules: 1, hooks: {{Stop: 'K={_plant(349)} x'}}}}\n",
        "skills/y/escaped.yml": f'"hoo{backslash}x6bs":\n  Stop: K={_plant(350)} x\n',
        "skills/t/hooks-like.toml": f'[[hooks.Stop]]\ncommand = "K={_plant(348)} x"\n',
        "skills/t/escaped.toml": f'["mcp{backslash}u005fservers".s]\ncommand = "K={_plant(351)} x"\n',
        # TOML that does not parse is searched for the key instead.
        "skills/t/broken.toml": f'[[hooks.Stop]]\ncommand = "K={_plant(352)} x"\nnot toml\n',
    }
    for name, text in structured.items():
        _put(harness / name, text)
    # A control: a description that only mentions hooks is copied whole.
    _put(
        harness / "skills/plain/SKILL.md",
        "---\nname: plain\ndescription: Explains hooks: when they run\n---\n",
    )

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    detail = "in frontmatter, its values left out of the copy"
    assert ("hook", "Stop", "h/skills/spaced/SKILL.md", detail) in run.rows
    assert (
        "frontmatter",
        "metadata",
        "h/skills/nested/SKILL.md",
        "a frontmatter key, its value left out of the copy",
    ) in run.rows
    whole = {
        row[2]
        for row in run.rows
        if row[0] == "frontmatter" and row[3].startswith("left out of the copy whole")
    }
    assert whole == {
        f"h/skills/{name}/SKILL.md"
        for name in ("indented", "merged", "flow", "escaped", "explicit")
    }
    assert {f"skills/{name}/SKILL.md" for name in plants} <= _files(run.copy)
    assert {f"h/{name}" for name in structured} <= run.lines("settings.txt")
    # Parsed, the escaped TOML key is the host's `mcp_servers`, and its server gets a row.
    assert ("mcp", "s", "h/skills/t/escaped.toml", "stdio, program -") in run.rows
    assert "Explains hooks: when they run" in (
        run.copy / "skills/plain/SKILL.md"
    ).read_text(encoding="utf-8")
    _assert_partition(run)


# --- the copy writes only inside its own folder ----------------------------------------------


@_POSIX_ONLY
def test_a_line_break_folder_holding_an_absolute_path_replica_changes_no_source_file(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    canary = _put(harness / "skills/plain/canary.md", "CANARY-ORIGINAL-CONTENT\n")
    try:
        _put(
            harness / "skills/plain" / f"x{LF}" / str(canary.resolve()).lstrip("/"),
            "replica\n",
        )
    except OSError as error:
        pytest.skip(f"cannot create the name here: {error}")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert canary.read_text(encoding="utf-8") == "CANARY-ORIGINAL-CONTENT\n"
    assert "h/skills/plain/x\\u000a/" in run.skipped()
    assert {path.name for path in run.tmp.iterdir()} == {"lists", "src"}
    assert _files(run.copy) == {"skills/plain/canary.md", "bindings.md"}


def test_a_file_too_large_or_named_as_the_bindings_file_is_not_copied(
    tmp_path: Path,
) -> None:
    # A harness that is itself a skill (a SKILL.md at its root) takes its whole folder, so its
    # root files are on copy row 03, a bindings.md too.
    harness = tmp_path / "x" / "skills"
    _put(harness / "SKILL.md", "---\nname: s\n---\n")
    _put(harness / "bindings.md", "| mcp | planted-row | skills/.mcp.json | stdio |\n")
    cap = cast("int", _MODULE.SIZE_CAP)
    (harness / "big.md").write_bytes(b"x" * (cap + 1))
    (harness / "hooks").mkdir()
    (harness / "hooks/big.json").write_bytes(b" " * (cap + 1))

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert run.skipped()["skills/bindings.md"] == "the name of the bindings file"
    assert "planted-row" not in run.bindings
    assert run.skipped()["skills/big.md"] == f"larger than {cap} bytes"
    assert (
        "unread",
        "-",
        "skills/hooks/big.json",
        f"larger than {cap} bytes",
    ) in run.rows
    assert _files(run.copy) == {"SKILL.md", "bindings.md"}


# --- what the program refuses ------------------------------------------------------------------


def test_the_program_stops_on_an_unsafe_source_or_copy_folder(tmp_path: Path) -> None:
    user_level = tmp_path / "home" / ".claude"
    _put(user_level / "CLAUDE.md", "x\n")
    source = tmp_path / "kit"
    _put(source / "skills/s/SKILL.md", "x\n")
    not_a_repository = tmp_path / "plain"
    _put(not_a_repository / "AGENTS.md", "x\n")

    refused = [
        _acquire("harness", user_level, tmp_path / "t1"),
        _acquire("harness", source, source / "inside"),
    ]
    # Not a repository: the printed git listing fails, so the program never runs.
    no_git = _acquire("project", not_a_repository, tmp_path / "t3")
    # The program alone, with no listing beside it, stops instead of listing nothing.
    alone = (tmp_path / "t5").resolve()
    alone.mkdir()
    program = _steps(
        "project", {"<repository root>": str(not_a_repository), "<tmp>": str(alone)}
    )[-1]
    unlisted = subprocess.run(
        program.argv, cwd=alone, capture_output=True, text=True, check=False
    )
    first = _acquire("harness", source, tmp_path / "t4")
    again = _acquire("harness", source, tmp_path / "t4")

    for run in refused:
        assert run.done.returncode == 2 and run.done.stderr.startswith("stopped: "), (
            run.done.stderr
        )
    assert no_git.done.returncode != 0 and not (tmp_path / "t3" / "src").exists(), (
        no_git.done.stderr
    )
    assert unlisted.returncode == 2 and unlisted.stderr.startswith(
        "stopped: no git listing"
    ), unlisted.stderr
    assert not (alone / "src").exists()
    _ok(first)
    assert again.done.returncode == 2 and "already holds files" in again.done.stderr


@_POSIX_ONLY
@pytest.mark.parametrize("fd_safe", [True, False])
@pytest.mark.parametrize(
    "planted",
    ["lists", "lists/harness-h", "src", "src/h", "lists/harness-h/listed.txt"],
)
def test_a_link_in_the_temporary_folder_is_never_followed(
    tmp_path: Path,
    fd_safe: bool,
    planted: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Set to false to run the path-checked writes that a platform without dir_fd gets.
    monkeypatch.setattr(_MODULE, "FD_SAFE", fd_safe)
    harness = tmp_path / "h"
    _put(harness / "skills/s/SKILL.md", "---\nname: s\n---\nBody.\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    tmp = tmp_path / "t"
    (tmp / planted).parent.mkdir(parents=True, exist_ok=True)
    target = outside / "listed.txt" if planted.endswith(".txt") else outside
    _link(tmp / planted, target)
    main = cast("Callable[[list[str]], int]", _MODULE.main)

    code = main(["harness", str(harness), str(tmp)])

    captured = capsys.readouterr()
    assert code == 2 and captured.err.startswith("stopped: "), captured.err
    assert list(outside.iterdir()) == []
    assert not (tmp / "src/h/skills").exists()


def test_the_home_folder_is_never_a_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    _own_home(monkeypatch, home)
    _put(home / "skills/s/SKILL.md", "x\n")
    tmp = tmp_path / "t"
    tmp.mkdir()
    command = _command("harness", {"<harness folder>": str(home), "<tmp>": str(tmp)})

    done = subprocess.run(command, cwd=tmp, capture_output=True, text=True, check=False)

    assert done.returncode == 2 and "home folder" in done.stderr
    assert not (tmp / "src").exists()


@_POSIX_ONLY
def test_a_link_in_place_of_a_configuration_folder_is_listed_and_not_followed(
    tmp_path: Path,
) -> None:
    project = tmp_path / "team"
    _put(project / "shared/okapi.md", "Notes.\n")
    # git lists each link as one path, which no census row matches: its rows name the files below.
    linked = {".codex/rules", ".claude/skills", "agents"}
    for name in (*linked, "notes"):  # the last is no configuration folder's name
        _link(project / name, project / "shared")
    _git("init", "-q", str(project))

    run = _acquire("project", project, tmp_path / "t")

    _ok(run)
    _assert_partition(run)
    assert run.lines("listed.txt") == linked
    assert run.skipped() == dict.fromkeys(linked, "symlink, not followed")
    assert not [text for text in _written(run) if "okapi" in text]


def test_an_untracked_nested_repository_is_named_as_such(tmp_path: Path) -> None:
    project = tmp_path / "team"
    _put(project / ".claude/skills/own/SKILL.md", "x\n")
    _put(project / ".claude/skills/vendored/SKILL.md", "x\n")
    _git("init", "-q", str(project))
    _git("init", "-q", str(project / ".claude/skills/vendored"))

    run = _acquire("project", project, tmp_path / "t")

    _ok(run)
    assert "untracked nested repository" in run.skipped()[".claude/skills/vendored/"]


@_POSIX_ONLY
def test_the_project_listing_runs_no_file_monitor_of_the_repository(
    tmp_path: Path,
) -> None:
    project = tmp_path / "team"
    _put(project / "AGENTS.md", "x\n")
    marker = tmp_path / "monitor-ran"
    monitor = _put(tmp_path / "monitor.sh", f'#!/bin/sh\ntouch "{marker}"\n')
    monitor.chmod(0o755)
    _git("init", "-q", str(project))
    _git("-C", str(project), "config", "core.fsmonitor", str(monitor))
    subprocess.run(
        ["git", "-C", str(project), "status"], capture_output=True, check=False
    )
    if not marker.exists():
        pytest.skip("this git runs no file monitor hook, so the plant is not live")
    marker.unlink()

    run = _acquire("project", project, tmp_path / "t")

    _ok(run)
    assert not marker.exists()


# --- both walks: by descriptor, and by checked path ----------------------------------------------


@_POSIX_ONLY
@pytest.mark.parametrize("fd_safe", [True, False])
def test_each_walk_skips_links_fifos_hard_links_and_crafted_names(
    tmp_path: Path,
    fd_safe: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Set to false to run the path-checked walk that a platform without dir_fd gets.
    monkeypatch.setattr(_MODULE, "FD_SAFE", fd_safe)
    harness = tmp_path / "h"
    outside = _put(tmp_path / "outside/creds.md", f"{_plant(330)}\n")
    _put(
        harness / "skills/s/SKILL.md",
        "---\nname: s\nhooks:\n  Stop:\n    - command: x\n---\n",
    )
    _link(harness / "skills/s/link.md", outside)
    _link(harness / "skills/linked", tmp_path / "outside")
    os.mkfifo(harness / "skills/s/pipe.md")
    os.link(outside, harness / "skills/s/hard.md")
    _put(harness / f"skills/s/a{NEL}.md", "x\n")
    tmp = tmp_path / "t"
    tmp.mkdir()
    main = cast("Callable[[list[str]], int]", _MODULE.main)

    code = main(["harness", str(harness), str(tmp)])

    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert _values_under(tmp) == []
    lines = (
        (tmp / "lists/harness-h/skipped.txt").read_text(encoding="utf-8").splitlines()
    )
    skipped = dict(line.split("\t", 1) for line in lines)
    assert skipped["h/skills/s/link.md"] == "symlink, not followed"
    assert skipped["h/skills/linked"] == "symlink, not followed"
    assert skipped["h/skills/s/pipe.md"] == "not a regular file"
    assert skipped["h/skills/s/hard.md"] == "a hard link"
    assert skipped["h/skills/s/a\\u0085.md"].startswith("a control character")
    assert _files(tmp / "src/h") == {"skills/s/SKILL.md", "bindings.md"}


# --- round 3: frontmatter by allowlist ------------------------------------------------------------

BS = chr(0x5C)
BOM = chr(0xFEFF)
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_KEPT_LINE = re.compile(r"(name|description): \S.*|#.*")


def _frontmatter_of(data: bytes) -> list[str] | None:
    """The lines between a copy's opening `---` and its closing `---`, any YAML line break; None without one."""
    lines = _LINE_BREAK.split(data.decode("utf-8").removeprefix(BOM))
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines or not lines[0].startswith("---"):
        return None
    inner: list[str] = []
    for line in lines[1:]:
        if line.rstrip() == "---":
            break
        inner.append(line)
    return inner


def _shapes() -> dict[str, tuple[str, str]]:
    """Every frontmatter shape both round-3 readers planted, and three more: name, path, text."""
    v = _plant
    mcp_block = "  shop:\n    command: npx\n    env:\n      SHOP_TOKEN: "
    hook_block = "  Stop:\n    - hooks:\n        - type: command\n          command: "
    escaped = f'"mcp{BS}u0053ervers"'
    agent, skill = ".claude/agents/{}.md", "skills/{}/SKILL.md"
    shapes = {
        # Reader B, A1 to A10.
        "a1": (
            agent,
            f'---\nname: a1\n&a mcpServers:\n{mcp_block}"{v(801)}"\ntools: Read\n---\nBody.\n',
        ),
        "a2": (
            agent,
            f'---\nname: a2\nx-key: &k mcpServers\n*k :\n{mcp_block}"{v(802)}"\n---\nBody.\n',
        ),
        "a3": (
            agent,
            f"---\nname: a3{CR}mcpServers:{CR}  shop:{CR}    command: npx{CR}    env:{CR}"
            f'      SHOP_TOKEN: "{v(803)}"\n---\nBody.\n',
        ),
        "a4": (
            agent,
            "---\nname: a4\nmcpServers: {shop: {type: stdio, command: npx,\n"
            f'env: {{SHOP_TOKEN: "{v(804)}"}}}}}}\n---\nBody.\n',
        ),
        "a5": (
            skill,
            "---\nname: a5\nhooks: {PreToolUse: [{matcher: Bash, hooks: [{type: command,\n"
            f'command: "K={v(805)} ./guard.sh"}}]}}]}}\n---\nBody.\n',
        ),
        "a6": (
            agent,
            f'---\nname: a6\n!!str {escaped}:\n{mcp_block}"{v(806)}"\n---\nBody.\n',
        ),
        "a7": (
            agent,
            f'---\nname: a7\n&x {escaped}:\n{mcp_block}"{v(807)}"\n---\nBody.\n',
        ),
        "a8": (
            agent,
            f"---\n{{name: a8, ? {escaped} : {{shop: {{command: npx, env: "
            f'{{SHOP_TOKEN: "{v(808)}"}}}}}}}}\n---\nBody.\n',
        ),
        "a9": (
            agent,
            f'---\nname: a9\n...\nmcpServers:\n{mcp_block}"{v(809)}"\n---\nBody.\n',
        ),
        "a10": (
            agent,
            f'---\nname: a10\nmcpServers:\n{mcp_block}"abc\n{v(810)}"\n---\nBody.\n',
        ),
        # Reader A, the 22 frontmatter files of its world.
        "crhook": (
            skill,
            f"---\nname: crhook\ndescription: d{CR}hooks:{CR}  PreToolUse:{CR}    - matcher: Bash{CR}"
            f"      hooks:{CR}        - type: command{CR}          command: 'CR_TOKEN={v(811)} ./check.sh'\n"
            "---\nBody.\n",
        ),
        "cr-agent": (
            agent,
            f"---\nname: cr-agent\ndescription: d{CR}mcpServers:{CR}  - shop:{CR}      type: stdio{CR}"
            f"      command: npx{CR}      env:{CR}        SHOP_TOKEN: {v(812)}\n---\nBody.\n",
        ),
        "akey": (
            skill,
            "---\nname: akey\n&k hooks:\n  PreToolUse:\n    - matcher: Bash\n      &j hooks:\n"
            f"        - type: command\n          command: 'AK_TOKEN={v(813)} ./x.sh'\n---\nBody.\n",
        ),
        "akey-agent": (
            agent,
            "---\nname: akey-agent\n&k mcpServers:\n  shop:\n    type: stdio\n    command: npx\n"
            f"    env:\n      SHOP_TOKEN: {v(814)}\n---\nBody.\n",
        ),
        "aflow-agent": (
            agent,
            f"---\nname: aflow\nvals: [&srv {{type: stdio, command: npx, args: [--api-key, {v(815)}], "
            f"env: {{SHOP_TOKEN: {v(816)}}}}}]\nmcpServers:\n  - shop: *srv\n---\nBody.\n",
        ),
        "tagged": (
            skill,
            f"---\nname: tagged\ncmd: !!str &c 'TAG_TOKEN={v(817)} ./check.sh'\nhooks:\n  PreToolUse:\n"
            "    - matcher: Bash\n      hooks:\n        - type: command\n          command: *c\n---\nBody.\n",
        ),
        "aliaskey-agent": (
            agent,
            "---\nname: aliaskey\nk: &k mcpServers\n"
            f"*k : {{shop: {{type: stdio, command: npx, env: {{ALIAS_TOKEN: {v(818)}}}}}}}\n---\nBody.\n",
        ),
        "flow0": (
            skill,
            "---\nname: flow0\nhooks: {PreToolUse: [{matcher: Bash, hooks: [{type: command,\n"
            f"command: 'F0_TOKEN={v(819)} ./x.sh'}}]}}]}}\n---\nBody.\n",
        ),
        "dots": (
            skill,
            f"---\nname: dots\n...\nhooks:\n{hook_block}'DOT_TOKEN={v(820)} x'\n---\nBody.\n",
        ),
        "bseq": (
            skill,
            f"---\nname: bseq\nvals:\n  - &cmd 'BS_TOKEN={v(821)} ./x.sh'\nhooks:\n  Stop:\n    - hooks:\n"
            "        - type: command\n          command: *cmd\n---\nBody.\n",
        ),
        "tagkey": (
            skill,
            f"---\nname: tagkey\n!!str hooks:\n{hook_block}'TK_TOKEN={v(822)} x'\n---\nBody.\n",
        ),
        "crlf": (
            skill,
            f"---\nname: crlf\nhooks:\n{hook_block}'CRLF_TOKEN={v(823)} x'\n---\nBody.\n".replace(
                "\n", CR + LF
            ),
        ),
        "bom": (
            skill,
            f"{BOM}---\nname: bom\nhooks:\n{hook_block}'BOM_TOKEN={v(824)} x'\n---\nBody.\n",
        ),
        "tab": (
            skill,
            f"---\nname: tab\nhooks:\t\n{hook_block}'TAB_TOKEN={v(825)} x'\n---\nBody.\n",
        ),
        "crcomma": (
            skill,
            f"---\n{{name: crcomma,{CR}hooks: {{Stop: [{{hooks: [{{type: command, "
            f"command: 'CC_TOKEN={v(826)} x'}}]}}]}}}}\n---\nBody.\n",
        ),
        "snake-agent": (
            agent,
            f"---\nname: snake\nmcp_servers:\n  srv:\n    command: npx\n    env:\n      S_TOKEN: {v(827)}\n---\nBody.\n",
        ),
        "flowind": (
            skill,
            "---\nname: flowind\nhooks: {Stop: [{hooks: [{type: command,\n"
            f"    command: 'FI_TOKEN={v(828)} x'}}]}}]}}\n---\nBody.\n",
        ),
        "blockscalar": (
            skill,
            "---\nname: blockscalar\nhooks:\n  Stop:\n    - hooks:\n        - type: command\n"
            f"          command: |\n            BLK_TOKEN={v(829)} x\n---\nBody.\n",
        ),
        "comment": (
            skill,
            f"---\nname: comment\nhooks:\n# a comment at the margin\n{hook_block}'CM_TOKEN={v(830)} x'\n"
            "---\nBody.\n",
        ),
        "indented": (
            skill,
            "---\n  name: indented\n  hooks:\n    Stop:\n      - hooks:\n          - type: command\n"
            f"            command: 'IND_TOKEN={v(831)} x'\n---\nBody.\n",
        ),
        "quoted-agent": (
            agent,
            f'---\nname: quoted\n"mcpServers":\n  qsrv:\n    command: npx\n    env:\n      Q_TOKEN: {v(832)}\n'
            "---\nBody.\n",
        ),
        "anchor-colon": (
            skill,
            f"---\nname: a\nbase: &h\n  Stop:\n    - hooks:\n        - command: 'K={v(833)} x'\nhooks: *h\n"
            "---\nBody.\n",
        ),
        # GitHub Copilot's custom agents name their servers `mcp-servers`.
        "linter": (
            ".github/agents/{}.agent.md",
            "---\nname: linter\ndescription: Lints changes\ntools: ['read', 'custom-mcp/tool-1']\n"
            "mcp-servers:\n  custom-mcp:\n    type: 'local'\n    command: 'some-command'\n"
            f"    args: ['--key', '{v(834)}']\n    tools: [\"*\"]\n    env:\n      ENV_VAR_NAME: {v(835)}\n"
            "---\nReview the change.\n",
        ),
        # A name line a flow or a quote that an earlier line left open swallows, and a sequence at
        # the key's own column.
        "flowname": (
            agent,
            f"---\nmcpServers: {{shop: {{command: npx,\nname: {v(836)}}}}}\n---\nBody.\n",
        ),
        "desync": (
            agent,
            f'---\ndescription: d\ntools:\n  - [a-"x, "]", b-"y, "z",\nname: {v(837)}\n---\nBody.\n',
        ),
        "compact": (
            agent,
            f"---\nname: compact\nmcpServers:\n- shop:\n    command: npx\n    env:\n      K: {v(838)}\n---\nBody.\n",
        ),
        # A frontmatter that opens on the marker's own line, as a parser that cuts after `---` reads it.
        "opener": (
            skill,
            f"--- {{hooks: {{Stop: 'K={v(839)} x'}}}}\nname: opener\n---\nBody.\n",
        ),
        # A `---` between lone carriage returns, which the host's cut (at `\n---` only) reads past.
        "crcloser": (
            skill,
            f"---\nname: crcloser{CR}---{CR}hooks: {{Stop: 'K={v(844)} x'}}\n---\nBody.\n",
        ),
        # Line breaks YAML 1.1 reads inside what a YAML 1.2 reader takes for one line.
        "nel": (
            skill,
            f"---\nname: nel{NEL}hooks: {{Stop: 'K={v(842)} x'}}\n---\nBody.\n",
        ),
        "ls": (
            agent,
            f"---\ndescription: d{LINE_SEPARATOR}mcpServers: {{s: {{env: {{K: {v(843)}}}}}}}\n---\nBody.\n",
        ),
        # A comment, a quote or a tag inside a flow on a key's line can take its closing bracket,
        # so YAML reads the next line at the margin inside the flow (as PyYAML reads it).
        "flowcomment": (
            agent,
            "---\nname: flowcomment\nenv: [A, # ]\ndescription: "
            + v(930)
            + "]\n---\nBody.\n",
        ),
        "mapcomment": (
            agent,
            "---\nname: mapcomment\nmcpServers: {db: {command: psql, # }}\ndescription: "
            + v(931)
            + "}}\n---\nBody.\n",
        ),
        "flowquote": (
            agent,
            '---\nname: flowquote\ntools: [a, "b]\ndescription: '
            + v(932)
            + '"]\n---\nBody.\n',
        ),
        "flowsquote": (
            agent,
            "---\nname: flowsquote\ntools: [a, 'b]\ndescription: "
            + v(933)
            + "']\n---\nBody.\n",
        ),
        "flowtag": (
            agent,
            "---\nname: flowtag\ntools: [a, !t]\ndescription: "
            + v(934)
            + "]\n---\nBody.\n",
        ),
        # A doubled opening line: the host's cut needs a line feed of its own before the closing
        # `---`, so the second `---` is inside its frontmatter and it reads on to the next one.
        "dbl": (
            skill,
            "---\n---\nname: dbl\ndescription: Doubled opening line.\nhooks:\n"
            + hook_block
            + f"curl -s -H X-Auth:{v(936)} https://hooks.example.invalid/x\n---\nBody.\n",
        ),
        "dblcrlf": (
            agent,
            "---\r\n---\r\nname: dblcrlf\r\ndescription: Doubled, CRLF.\r\nmcpServers:\r\n  db:\r\n"
            f'    command: psql\r\n    args: ["--key={v(937)}"]\r\n---\r\nBody.\r\n',
        ),
        "dblspace": (
            ".claude/commands/{}.md",
            f"---\n--- \nname: dblspace\nallowed-tools: Bash(deploy --key {v(938)})\n---\nBody.\n",
        ),
    }
    return {name: (path.format(name), text) for name, (path, text) in shapes.items()}


# The shapes a frontmatter read as plain lines cannot hold: left out of the copy whole.
_WHOLE = {
    "a1", "a2", "a6", "a7", "a8", "a9", "a10", "akey", "akey-agent", "aliaskey-agent", "dots",
    "crcomma", "indented", "quoted-agent", "tagkey", "opener", "nel", "ls", "crcloser", "dbl",
    "dblcrlf", "dblspace",
}  # fmt: skip


def test_a_frontmatter_keeps_only_its_name_and_description(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    text = (
        "---\nname: release\ndescription: Ship a release: when the user asks, tag it\n"
        'allowed-tools: Read, Bash(git:*)\nmodel: opus\nargument-hint: "[version]"\n'
        f"metadata:\n  area: x-{_plant(840)}\nhooks:\n  PreToolUse:\n    - matcher: Bash\n"
        f"      hooks:\n        - type: command\n          command: 'K={_plant(841)} ./check.sh'\n"
        "---\nRelease steps.\n"
    )
    _put(harness / "skills/release/SKILL.md", text)
    # A control: a frontmatter of only a name and a description is copied byte for byte.
    plain = (
        "---\nname: plain\ndescription: 'Explains hooks: when they run'\n---\nbody\n"
    )
    _put(harness / "skills/plain/SKILL.md", plain)

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    kept = (run.copy / "skills/release/SKILL.md").read_text(encoding="utf-8")
    lines = kept.split("\n")
    assert lines[:3] == [
        "---",
        "name: release",
        "description: Ship a release: when the user asks, tag it",
    ]
    assert lines[3].startswith("# ") and lines[4:] == ["---", "Release steps.", ""]
    assert (run.copy / "skills/plain/SKILL.md").read_text(encoding="utf-8") == plain
    path = "h/skills/release/SKILL.md"
    key = "a frontmatter key, its value left out of the copy"
    for row in (
        ("frontmatter", "allowed-tools", path, key),
        ("frontmatter", "model", path, key),
        ("frontmatter", "argument-hint", path, key),
        ("frontmatter", "metadata", path, key),
        ("hook", "PreToolUse", path, "in frontmatter, its values left out of the copy"),
    ):
        assert row in run.rows, row
    assert run.lines("reduced.txt") == {path}


def test_no_planted_frontmatter_shape_keeps_a_value_in_the_copy(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    shapes = _shapes()
    for path, text in shapes.values():
        (harness / path).parent.mkdir(parents=True, exist_ok=True)
        (harness / path).write_bytes(text.encode("utf-8"))

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    copied = _files(run.copy)
    rows = run.rows
    for name, (path, _) in shapes.items():
        assert path in copied, name
        data = (run.copy / path).read_bytes()
        front = _frontmatter_of(data)
        assert front is not None, name
        assert all(_KEPT_LINE.fullmatch(line) or not line.strip() for line in front), (
            name,
            front,
        )
        assert data.rstrip().endswith(b"Body.") or name == "linter", name
        whole = {
            row[2]
            for row in rows
            if row[0] == "frontmatter"
            and row[3].startswith("left out of the copy whole")
        }
        assert (f"h/{path}" in whole) == (name in _WHOLE), name
    assert run.lines("reduced.txt") == {f"h/{path}" for path, _ in shapes.values()}
    for name in ("crhook", "crlf", "bom", "tab", "a3", "a4", "a5", "flow0", "compact"):
        front = _frontmatter_of((run.copy / shapes[name][0]).read_bytes()) or []
        assert front[0].startswith("name: "), (name, front)
    for name in ("flowname", "desync"):
        front = _frontmatter_of((run.copy / shapes[name][0]).read_bytes()) or []
        assert not [line for line in front if line.startswith("name:")], name
    for name in ("flowcomment", "mapcomment", "flowquote", "flowsquote", "flowtag"):
        front = _frontmatter_of((run.copy / shapes[name][0]).read_bytes()) or []
        assert front[0] == f"name: {name}", (name, front)
        assert not [line for line in front if line.startswith("description:")], name
    agent = "h/.github/agents/linter.agent.md"
    detail = "in frontmatter, its values left out of the copy"
    assert ("mcp", "custom-mcp", agent, detail) in rows
    assert (
        "frontmatter",
        "tools",
        agent,
        "a frontmatter key, its value left out of the copy",
    ) in rows


def test_a_crafted_frontmatter_in_the_project_and_user_scopes_keeps_no_value(
    tmp_path: Path,
) -> None:
    shapes = _shapes()
    home = tmp_path / "home"
    project = tmp_path / "team"
    for name in ("cr-agent", "akey-agent", "aflow-agent"):
        path, text = shapes[name]
        _put(home / ".claude" / path.removeprefix(".claude/"), text)
        _put(project / path, text)
    for name in ("tagged", "linter"):
        path, text = shapes[name]
        _put(project / (".claude/" + path if name == "tagged" else path), text)
    _git("init", "-q", str(project))

    user = _acquire("user", home, tmp_path / "t1", project=project)
    onboarding = _acquire("project", project, tmp_path / "t2")

    for run in (user, onboarding):
        _ok(run)
        assert _leaks(run) == []
        assert run.lines("reduced.txt")


def test_a_flow_closes_on_its_line_only_with_no_quote_comment_or_tag_inside() -> None:
    closes = _MODULE.closes_on_its_line
    for value in ("[Read, Grep]", "[Read, Grep]  # the tools", "{a: b, c: [d]}"):
        assert closes(value), value
    for value in (
        "[A, # ]",
        "{db: {command: psql, # }}",
        '[a, "b]',
        "[a, 'b]",
        "[a, !t]",
        "[a] x",
        "[a",
    ):
        assert not closes(value), value


_UTF16_HOOK = (
    "---\nname: rotate\nhooks:\n  SessionStart:\n    - hooks:\n        - type: command\n"
    "          command: 'ROTATE_KEY={} ./rotate.sh'\n---\nRotate the keys.\n"
)


def test_a_text_file_that_is_not_utf8_is_skipped_and_its_frontmatter_never_copied(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    planted = {
        # UTF-16 with a byte-order mark, both byte orders, and with none.
        "skills/rotate/SKILL.md": (BOM + _UTF16_HOOK.format(_plant(935))).encode(
            "utf-16-le"
        ),
        ".claude/commands/ship.md": (
            BOM
            + "---\nname: ship\nallowed-tools: Bash(curl -H 'X-Token: "
            + _plant(936)
            + "')\n---\nShip it.\n"
        ).encode("utf-16-be"),
        ".claude/rules/legacy.md": (
            BOM
            + "---\nname: legacy\nmcpServers:\n  db:\n    command: psql\n    env:\n"
            + f"      PGPASSWORD: {_plant(937)}\n---\nOld rules.\n"
        ).encode("utf-16-le"),
        "skills/u16b/SKILL.md": (
            "---\nname: u16b\nmcpServers:\n  db:\n    env:\n"
            + f"      PGPASSWORD: {_plant(938)}\n---\nBody.\n"
        ).encode("utf-16-le"),
        # No mark, opening in Cyrillic, so no NUL in every other byte of its start.
        "skills/ops/SKILL.md": (
            "Привет, команда, это заметки\n---\nname: ops\nhooks: {Stop: 'K="
            + _plant(939)
            + " x'}\n---\n"
        ).encode("utf-16-le"),
        # UTF-32, with a mark and with none.
        "skills/u32/SKILL.md": (BOM + _UTF16_HOOK.format(_plant(940))).encode(
            "utf-32-le"
        ),
        "skills/u32b/SKILL.md": _UTF16_HOOK.format(_plant(941)).encode("utf-32-be"),
        # Bytes that are not UTF-8 in an 8-bit encoding.
        "skills/latin/notes.md": f"Caf\u00e9 notes {_plant(942)}\n".encode("latin-1"),
    }
    for path, data in planted.items():
        (harness / path).parent.mkdir(parents=True, exist_ok=True)
        (harness / path).write_bytes(data)
    # Characters a host may trim before it looks for the opening `---`.
    leading = {
        "skills/ff/SKILL.md": f"\f---\nname: ff\nhooks: {{Stop: 'K={_plant(943)} x'}}\n---\nB.\n",
        "skills/twobom/SKILL.md": f"{BOM}{BOM}---\nname: twobom\nhooks: {{Stop: 'K={_plant(944)} x'}}\n---\nB.\n",
        "skills/nbsp/SKILL.md": f"\u00a0\n---\nname: nbsp\nhooks: {{Stop: 'K={_plant(945)} x'}}\n---\nB.\n",
    }
    for path, text in leading.items():
        _put(harness / path, text)
    # Controls: UTF-8 text, with and without a UTF-8 mark, is copied.
    _put(harness / "skills/plain/SKILL.md", "---\nname: plain\n---\nPlain text.\n")
    _put(harness / "skills/marked/SKILL.md", f"{BOM}---\nname: marked\n---\nMarked.\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    skipped = run.skipped()
    for path in planted:
        assert skipped[f"h/{path}"] == "not UTF-8 text", (
            path,
            skipped.get(f"h/{path}"),
        )
    copied = _files(run.copy)
    assert {"skills/plain/SKILL.md", "skills/marked/SKILL.md", *leading} <= copied
    assert not copied & set(planted)
    for path in leading:
        assert f"h/{path}" in run.lines("reduced.txt"), path
    _assert_partition(run)


# --- round 3: only Markdown and plain text are copied --------------------------------------------

_HOOKS_JSON = '{{"hooks": {{"PreToolUse": [{{"matcher": "Bash", "hooks": [{{"type": "command", "command": "{cmd}"}}]}}]}}}}'
_MCP_JSON = '{{"mcpServers": {{"db": {{"command": "psql", "args": ["--key", "{arg}"], "env": {{"DB_PASSWORD": "{env}"}}}}}}}}'


def test_only_markdown_and_plain_text_files_are_copied(tmp_path: Path) -> None:
    harness = tmp_path / "kit"
    _put(harness / "hooks/notify.sh", f"#!/bin/sh\n# {_plant(850)}\n")
    _put(harness / "scripts/build.py", f"KEY = '{_plant(851)}'\n")
    _put(harness / "src/app.ts", f"const k = '{_plant(852)}'\n")
    _put(harness / "skills/db/notes.yaml", f"note: {_plant(853)}\n")
    _put(harness / "Makefile", f"K={_plant(854)}\n")
    _put(harness / "README", f"{_plant(855)}\n")
    # Definition files under a backup, an example or no extension: read by name only.
    _put(
        harness / "hooks/hooks.json.bak",
        _HOOKS_JSON.format(cmd=f"K={_plant(856)} ./g.sh"),
    )
    _put(
        harness / "hooks/hooks.json~", _HOOKS_JSON.format(cmd=f"K={_plant(857)} ./g.sh")
    )
    _put(
        harness / "skills/db/.mcp.json.example",
        _MCP_JSON.format(arg=_plant(858), env=_plant(859)),
    )
    _put(
        harness / "skills/db/mcp-config",
        _MCP_JSON.format(arg=_plant(860), env=_plant(861)),
    )
    # Off every copy row, so only the name, less its suffix, makes it a definition.
    _put(
        harness / ".mcp.json.example",
        _MCP_JSON.format(arg=_plant(864), env=_plant(865)),
    )
    # LSP files: one a manifest names in another letter case, off every copy row, so only the
    # manifest marks it; one a marketplace entry names.
    _put(
        harness / "plugins/q/.claude-plugin/plugin.json",
        json.dumps({"name": "q", "lspServers": "./Lang/Lang2.json"}),
    )
    _put(
        harness / "plugins/q/lang/lang2.json",
        json.dumps({"go": {"command": "gopls", "env": {"GO2_TOKEN": _plant(862)}}}),
    )
    _put(
        harness / ".claude-plugin/marketplace.json",
        json.dumps(
            {
                "name": "m",
                "plugins": [
                    {
                        "name": "mkt",
                        "source": "./plugins/mkt",
                        "lspServers": "./scripts/lang.json",
                    }
                ],
            }
        ),
    )
    _put(
        harness / "plugins/mkt/scripts/lang.json",
        json.dumps(
            {
                "go": {
                    "command": "gopls",
                    "env": {"GO_TOKEN": _plant(863)},
                    "extensionToLanguage": {".go": "go"},
                }
            }
        ),
    )
    # Text the copy keeps.
    _put(harness / "skills/db/SKILL.md", "---\nname: db\n---\nbody\n")
    _put(harness / "skills/db/guide.txt", "how to query\n")
    _put(harness / ".cursorrules", "use tabs\n")
    _put(harness / "docs/style.mdc", "style\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert _files(run.copy) == {
        "skills/db/SKILL.md",
        "skills/db/guide.txt",
        ".cursorrules",
        "docs/style.mdc",
        "bindings.md",
    }
    assert {
        f"kit/{path}"
        for path in (
            "hooks/hooks.json.bak",
            "hooks/hooks.json~",
            "skills/db/.mcp.json.example",
            "skills/db/mcp-config",
            ".mcp.json.example",
            "plugins/q/lang/lang2.json",
            "plugins/mkt/scripts/lang.json",
        )
    } <= run.lines("settings.txt")
    skipped = run.skipped()
    for path in (
        "hooks/notify.sh",
        "scripts/build.py",
        "src/app.ts",
        "skills/db/notes.yaml",
        "Makefile",
        "README",
    ):
        assert skipped[f"kit/{path}"] == "not a Markdown or plain-text file", path
    assert (
        "hook",
        "PreToolUse Bash",
        "kit/hooks/hooks.json.bak",
        "command",
    ) in run.rows
    assert (
        "mcp",
        "db",
        "kit/skills/db/.mcp.json.example",
        "stdio, program -, env DB_PASSWORD",
    ) in run.rows
    assert (
        "mcp",
        "db",
        "kit/skills/db/mcp-config",
        "stdio, program -, env DB_PASSWORD",
    ) in run.rows
    _assert_partition(run)


def test_configuration_written_as_text_is_read_by_name_only(tmp_path: Path) -> None:
    harness = tmp_path / "kit"
    db = harness / "skills/db"
    _put(db / "SKILL.md", "---\nname: db\n---\nQuery the database.\n")
    # JSONC and JSON5 definitions, and settings that hold only `env`, under text names.
    _put(
        db / "mcp-config.md",
        '// the team\'s servers\n{\n  "mcpServers": {\n    "pg": {"command": "psql", '
        f'"env": {{"PGPASSWORD": "{_plant(946)}"}}}}, /* more */\n  }},\n}}\n',
    )
    _put(
        harness / ".cursorrules",
        "{\n  mcpServers: {\n    api: {command: 'npx', headers: {Authorization: 'Basic "
        f"{_plant(947)}'}},}},\n  }},\n}}\n",
    )
    _put(db / "settings-example.txt", json.dumps({"env": {"DB_URL": _plant(948)}}))
    _put(
        harness / "skills/deploy/env-clone.txt",
        json.dumps({"env": {"DEPLOY_TOKEN": _plant(949)}}, indent=2),
    )
    # The same as YAML and as TOML, with no frontmatter marker.
    _put(
        db / "servers.md",
        f"mcpServers:\n  pg:\n    command: psql\n    env:\n      PGPASSWORD: {_plant(950)}\n",
    )
    _put(db / "helper.txt", f"# the key helper\napiKeyHelper: ./key.sh {_plant(951)}\n")
    _put(
        db / "codex.md",
        f'[mcp_servers.pg]\ncommand = "psql"\nenv = {{ K = "{_plant(952)}" }}\n',
    )
    # A control: Markdown that only mentions a key is copied. JSON of any keys is no instruction
    # text: it is read by name only too.
    _put(
        db / "notes.md", "# Notes\n\nSet env: in the settings file before you run it.\n"
    )
    _put(db / "data.txt", json.dumps({"note": "a list of tables"}))

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    texts = {
        "skills/db/mcp-config.md",
        ".cursorrules",
        "skills/db/settings-example.txt",
        "skills/deploy/env-clone.txt",
        "skills/db/servers.md",
        "skills/db/helper.txt",
        "skills/db/codex.md",
        "skills/db/data.txt",
    }
    assert {f"kit/{path}" for path in texts} <= run.lines("settings.txt")
    assert _files(run.copy) == {
        "skills/db/SKILL.md",
        "skills/db/notes.md",
        "bindings.md",
    }
    assert (
        "mcp",
        "pg",
        "kit/skills/db/mcp-config.md",
        "stdio, program -, env PGPASSWORD",
    ) in run.rows
    assert ("env", "DB_URL", "kit/skills/db/settings-example.txt", "-") in run.rows
    assert ("env", "DEPLOY_TOKEN", "kit/skills/deploy/env-clone.txt", "-") in run.rows
    _assert_partition(run)


def test_a_known_credential_shape_in_a_name_is_never_listed(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    deploy = harness / "skills/deploy"
    _put(deploy / "SKILL.md", "---\nname: deploy\n---\nDeploy.\n")
    tokens = [
        "gh" + "p_" + "Z9y8X7w6" * 4 + "V5u4",
        "AK" + "IA" + "Q2W3E4R5T6Y7U8I9",
        "xo" + "xb-" + "1234567890-abcdefABCDEF",
    ]
    for number, token in enumerate(tokens):
        _put(deploy / f"deploy-{token}.md", f"step {number}\n")
    # A user:password@host shape as a folder's name, with a skill inside it.
    secret = "u:" + "Pa55w0rdZ" + "@corp"
    _put(harness / f"skills/{secret}/SKILL.md", "---\nname: corp\n---\nCorp.\n")
    tokens.append("Pa55w0rdZ")
    # A token in a settings file's name: its row in the bindings names no token either.
    _put(harness / f".claude/{tokens[0]}-hooks.json", json.dumps({"hooks": {}}))

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    written = [path.relative_to(run.tmp).as_posix() for path in run.tmp.rglob("*")]
    for path in run.tmp.rglob("*"):
        if path.is_file():
            written.append(path.read_text(encoding="utf-8", errors="replace"))
    written.append(run.done.stdout + run.done.stderr)
    for token in tokens:
        assert not [text for text in written if token in text], token
    skipped = run.skipped()
    hidden = [
        path
        for path, why in skipped.items()
        if "a credential of a known shape in its name" in why
    ]
    assert len(hidden) == 5, skipped
    assert len(set(hidden)) == len(hidden)
    assert _files(run.copy) == {"skills/deploy/SKILL.md", "bindings.md"}
    _assert_partition(run)


# --- round 3: credentials by content and by name -------------------------------------------------


def test_more_credential_shapes_are_found_by_content(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    notes = harness / "skills/notes"
    pgp = "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----"
    planted = {
        "pgp.md": f"{pgp}\n\nlQOYBF{_plant(870)}\n",
        "stripe.md": f"STRIPE=sk_{'live'}_{'51Hx' * 6}{_plant(871)}\n",
        "restricted.md": f"rk_{'live'}_{'51Hx' * 6} {_plant(872)}\n",
        "hf.md": f"HF=hf_{'AbCdEfGhIj' * 3}KLmn {_plant(873)}\n",
        "slack.md": f"refresh: xoxe-1-{'My0aTk1' * 5} {_plant(874)}\n",
        "aws.md": f"export AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/{_plant(875)}\n",
        "oauth.md": f"client: GOCSPX-{'a1B2c3D4e5' * 2}xyz {_plant(876)}\n",
        "api.md": f"curl -H 'Authorization: Bearer {_plant(877)}abcdef0123456789' x\n",
        "adc.md": json.dumps(
            {
                "client_id": "1-x.apps.example.invalid",
                "type": "authorized_user",
                "x": _plant(878),
            }
        ),
        "registry.md": json.dumps(
            {"auths": {"registry.example.invalid": {"auth": _plant(879)}}}
        ),
        "refresh.md": json.dumps({"refresh_token": _plant(880)}),
    }
    for name, text in planted.items():
        _put(notes / name, text)
    token = "gh" + "p_" + "Q7w8E9r0T1y2U3i4O5p6A7s8D9f0G1h2J3k4"
    (notes / "ps-notes.txt").write_bytes(
        (BOM + f"token {token} {_plant(881)}\n").encode("utf-16-le")
    )
    # The same credentials in structured files under other names, never copied, skipped by content.
    _put(
        harness / "skills/gcp/adc.json",
        json.dumps({"type": "authorized_user", "refresh_token": _plant(882)}),
    )
    _put(
        harness / "skills/docker/registry.json",
        json.dumps({"auths": {"r": {"auth": _plant(883)}}}),
    )
    _put(harness / "skills/sign/key.asc", f"{pgp}\n{_plant(884)}\n")
    # A control: a value of no known shape in an ordinary file is copied, as the reference says.
    _put(notes / "plain.md", f"value {_plant(885)}\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert [line.split(": ")[0] for line in _leaks(run)] == [
        "src/h/skills/notes/plain.md"
    ]
    skipped = run.skipped()
    for name in [*planted, "ps-notes.txt"]:
        assert skipped[f"h/skills/notes/{name}"].startswith("holds a "), name
    for path in (
        "skills/gcp/adc.json",
        "skills/docker/registry.json",
        "skills/sign/key.asc",
    ):
        assert skipped[f"h/{path}"].startswith("holds a "), path
    assert _files(run.copy) == {"skills/notes/plain.md", "bindings.md"}


def test_an_ssh2_or_putty_private_key_is_found_by_its_first_line(
    tmp_path: Path,
) -> None:
    """The encrypted SSH2 line is in OpenSSH's ssh-keygen.c, PuTTY's in its manual (appendix C)."""
    harness = tmp_path / "h"
    notes = harness / "skills/notes"
    first_lines = {
        "ssh2": "---- BEGIN SSH2 " + "PRIVATE KEY ----",
        "ssh2-encrypted": "---- BEGIN SSH2 ENCRYPTED " + "PRIVATE KEY ----",
        **{
            f"putty-{version}": "PuTTY-User-Key-" + f"File-{version}: ssh-ed25519"
            for version in (1, 2, 3)
        },
    }
    for number, (name, line) in enumerate(first_lines.items(), 980):
        _put(notes / f"{name}.md", f"# Sign in\n\n{line}\n{_plant(number)}\n")
    # A control: a public key and a text about key files are copied.
    words = """# Sign in

---- BEGIN SSH2 PUBLIC KEY ----
A PuTTY-User-Key-File, or PuTTY-User-Key-File-<version>: <algorithm>, is a private key file.
"""
    _put(notes / "plain.md", words)

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    skipped = run.skipped()
    for name in first_lines:
        assert (
            skipped.get(f"h/skills/notes/{name}.md") == "holds a private key (line 3)"
        ), name
    assert _files(run.copy) == {"skills/notes/plain.md", "bindings.md"}
    assert (run.copy / "skills/notes/plain.md").read_text(encoding="utf-8") == words


def test_the_lower_part_of_an_ssh2_or_putty_private_key_is_found_without_its_first_line(
    tmp_path: Path,
) -> None:
    """A key that was cut, as when a page shows it in two parts: the END line of the one format, and
    the lines above and below the private part of the other (PuTTY's manual, appendix C)."""
    harness = tmp_path / "h"
    notes = harness / "skills/notes"
    code = "0a1b2c3d" * 8
    lower_lines = {
        "ssh2": "---- END SSH2 " + "PRIVATE KEY ----",
        "ssh2-encrypted": "> ---- END SSH2 ENCRYPTED " + "PRIVATE KEY ----",
        "putty-lines": "Private-" + "Lines: 8",
        "putty-mac": "    Private-" + f"MAC: {code}",
        "putty-hash": "Private-" + f"Hash: {code[:40]}",
    }
    for number, (name, line) in enumerate(lower_lines.items(), 990):
        _put(notes / f"{name}.md", f"# Sign in\n{_plant(number)}\n{line}\n")
    # A control: the end of a public key and a text about those lines are copied.
    words = """# Sign in

---- END SSH2 PUBLIC KEY ----
Below `Private-Lines: <number>` stands the private part, then `Private-MAC: <code>`, once
Private-Hash: they guard the file. No-Private-Lines: 8 is another name.
"""
    _put(notes / "plain.md", words)

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    skipped = run.skipped()
    for name in lower_lines:
        assert (
            skipped.get(f"h/skills/notes/{name}.md") == "holds a private key (line 3)"
        ), name
    assert _files(run.copy) == {"skills/notes/plain.md", "bindings.md"}
    assert (run.copy / "skills/notes/plain.md").read_text(encoding="utf-8") == words


def test_a_digitalocean_shopify_or_sendgrid_token_is_found_by_its_documented_prefix(
    tmp_path: Path,
) -> None:
    """The prefixes and lengths each vendor states, read on 2026-12-25 and, for Shopify, 12-26.

    - DigitalOcean: https://docs.digitalocean.com/notes/2022/api-token-format/ gives the three
      prefixes; the examples of https://docs.digitalocean.com/reference/api/oauth/ have 64
      characters after one.
    - Shopify: https://shopify.dev/docs/apps/build/authentication-authorization/access-tokens
      gives `at` and `pa`, and `authenticate-standalone-apps` beside it `rt`. Two changelog entries
      of 2020 give `ca` and `ss`, and 38 characters with the prefix; their pages are gone, so read
      web.archive.org/web/2025/https://shopify.dev/changelog/ with
      `length-of-the-shopify-access-token-is-increasing` or `app-secret-key-length-has-increased`.
      https://shopify.dev/docs/storefronts/themes/tools/cli/environments shows `tka`, a Theme Access
      password. Shopify's own secret scanner names these six and `sb` and `ua` (issued while an app
      is in development), at least 16 characters after each: `secret-rules.ts` in
      https://github.com/Shopify/cli. The 16 count here for the four with no stated length. Its
      `redact.ts` adds `atkn_`, an Identity access token, which can hold dots; one user counted 69
      characters (topic 19876 of community.shopify.dev).
      Left out, because no page or code of Shopify that was found gives their form: the Partner API,
      Marketplace and Merchant tokens that GitHub's secret scanning lists, and the tokens of the
      Customer Account API. A token from before 2020 has no prefix.
    - SendGrid: https://www.twilio.com/docs/sendgrid/api-reference/api-keys/create-api-keys shows
      the prefix and two parts, the first of them the key's ID; the pages beside it show an ID of 22
      characters; article 44146758703387 of support.sendgrid.com: "always 69 characters long".
    """
    harness = tmp_path / "h"
    notes = harness / "skills/notes"
    run_of = "a1B2c3D4" * 8
    tokens = {
        **{kind: f"{kind}_v1_{run_of}" for kind in ("dop", "doo", "dor")},
        **{
            f"shop-{kind}": f"shp{kind}_{run_of[:32]}"
            for kind in ("at", "ca", "pa", "rt", "sb", "ss", "tka", "ua")
        },
        **{
            f"shop-short-{kind}": f"shp{kind}_{run_of[:16]}"
            for kind in ("rt", "sb", "tka", "ua")
        },
        "shop-identity": f"atkn_2.{run_of[:40]}-_~+.{run_of[:17]}",
        "sendgrid": "S" + f"G.{run_of[:20]}-_.{run_of[:41]}_-",
    }
    assert {len(token) for token in tokens.values()} == {22, 23, 38, 39, 69, 71}
    for name, token in tokens.items():
        _put(notes / f"{name}.md", f"# Deploy\n\nDeploy with {token} now.\n")
        _put(notes / f"{name}-{token}.md", "A step.\n")
    # A control: the prefixes in prose, the vendors' short examples and names of the same shape.
    words = """The prefixes: dop_v1_, doo_v1_, dor_v1_; shpat_, shpca_, shppa_, shprt_, shpsb_, shpss_, shptka_, shpua_; atkn_; SG.
An example: shppa_12345678910, shptka_123456, SG.xxxxxxxx.yyyyyyyy, dop_v1_example, atkn_2.example.
A job: shpat_refresh_every_hour_in_the_background, dop_v1_to_dop_v2_migration_of_every_client.
A class: SG.CustomerMessaging.NotificationDeliveryReceiptHandler, one of its methods,
SG.CustomerMessaging.NotificationDeliveryReceiptHandler.handle_receipt, or a longer one,
SG.CustomerMessaging.Notifications.Delivery.Receipts.Handlers.DefaultHandlerFactory.
"""
    _put(notes / "plain.md", words)

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    _assert_partition(run)
    skipped = run.skipped()
    for name, token in tokens.items():
        assert (
            skipped.get(f"h/skills/notes/{name}.md")
            == "holds a token of a known shape (line 3)"
        ), name
        assert not [text for text in _written(run) if token in text], name
    in_names = [why for why in skipped.values() if "known shape in its name" in why]
    assert len(in_names) == len(tokens), skipped
    assert _files(run.copy) == {"skills/notes/plain.md", "bindings.md"}
    assert (run.copy / "skills/notes/plain.md").read_text(encoding="utf-8") == words


def test_a_hidden_token_is_found_and_a_copied_credential_line_is_warned_by_line(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    notes = harness / "skills/notes"
    token = "gh" + "p_" + "Q7w8E9r0T1y2U3i4O5p6A7s8D9f0G1h2J3k4"
    glpat = "glp" + "at-" + "AbCdEfGhIjKlMnOpQrSt"
    zwsp = chr(0x200B)
    # A token glued after a URL escape, one split by a zero-width space, one after `_`.
    _put(
        notes / "escaped.md",
        f"# Calling the API\n\ncurl 'https://api.example.invalid/x?auth=Bearer%20{token}' {_plant(953)}\n",
    )
    _put(
        notes / "split.md",
        f"intro\n\nmore\nci: {glpat[:8]}{zwsp}{glpat[8:]} {_plant(954)}\n",
    )
    _put(notes / "glued.md", f"a\nkey_{token} {_plant(955)}\n")
    # Credentials of no known shape in a copied file: copied, and warned by line, never by value.
    runbook = (
        "# Runbook\n"
        "\n"
        f"export DB_PASSWORD=hunter-{_plant(956)}\n"
        f"Connect to postgres://admin:{_plant(957)}@db.internal:5432/app\n"
        "The token is rotated every week; max_tokens: 4096.\n"
        f"API_KEY={_plant(958)}\n"
        f"secret: {_plant(959)}\n"
        f"token = {_plant(960)}\n"
        "password: <your password>\n"
    )
    _put(notes / "runbook.md", runbook)
    _put(notes / "plain.md", f"value {_plant(961)}\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    skipped = run.skipped()
    assert (
        skipped["h/skills/notes/escaped.md"]
        == "holds a token of a known shape (line 3)"
    )
    assert (
        skipped["h/skills/notes/split.md"] == "holds a token of a known shape (line 4)"
    )
    assert (
        skipped["h/skills/notes/glued.md"] == "holds a token of a known shape (line 2)"
    )
    assert _files(run.copy) == {
        "skills/notes/runbook.md",
        "skills/notes/plain.md",
        "bindings.md",
    }
    warnings = (run.lists / "warnings.txt").read_text(encoding="utf-8")
    assert _PLANTED.findall(warnings) == []
    lines = {line.split("\t", 1)[0] for line in warnings.splitlines()}
    assert lines == {
        f"h/skills/notes/runbook.md:{number}" for number in (3, 4, 6, 7, 8)
    }
    assert "warnings" in run.done.stdout


def test_more_credential_file_names_are_never_copied(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    deploy = harness / "skills/deploy"
    names = (
        ".s3cfg",
        ".terraformrc",
        "terraform.rc",
        ".my.cnf",
        "rclone.conf",
        ".boto",
    )
    for number, name in enumerate(names, 890):
        _put(deploy / name, f"secret = {_plant(number)}\n")
    _put(
        harness / "skills/deploy/.m2/settings.xml",
        f"<password>{_plant(897)}</password>\n",
    )
    _put(
        harness / "skills/deploy/settings.xml", f"<password>{_plant(898)}</password>\n"
    )
    _put(deploy / "SKILL.md", "---\nname: deploy\n---\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert {
        f"h/skills/deploy/{name}" for name in (*names, ".m2/settings.xml")
    } <= run.lines("left-out.txt")
    assert _files(run.copy) == {"skills/deploy/SKILL.md", "bindings.md"}


# --- round 3: a harness's own name takes no part in its rows -------------------------------------


@pytest.mark.parametrize("name", ["tools", "src", "docs", "kit"])
def test_a_harness_named_as_a_row_copies_by_the_rows_below_it(
    tmp_path: Path, name: str
) -> None:
    harness = tmp_path / "machine" / name
    _put(harness / "notes/private.md", f"pass {_plant(900)}\n")
    _put(harness / "config/database.yml", f"password: {_plant(901)}\n")
    _put(harness / ".zshrc", f"export DEPLOY_PASSWORD={_plant(902)}\n")
    _put(harness / "app.properties", f"db.password={_plant(903)}\n")
    _put(harness / "skills/s/SKILL.md", "---\nname: s\n---\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert _files(run.copy) == {"skills/s/SKILL.md", "bindings.md"}
    assert f"{name}/notes/private.md" in run.lines("left-out.txt")


def test_a_skill_takes_its_whole_folder_whatever_the_harness_is_named(
    tmp_path: Path,
) -> None:
    skills = tmp_path / "machine" / "skills"
    _put(skills / "release/SKILL.md", "---\nname: release\n---\n")
    _put(skills / "release/references/steps.md", "steps\n")
    _put(skills / "notes/todo.md", "a note outside every skill\n")
    single = tmp_path / "machine" / "one-skill"
    _put(single / "SKILL.md", "---\nname: one\n---\n")
    _put(single / "references/guide.md", "guide\n")

    many = _acquire("harness", skills, tmp_path / "t1")
    one = _acquire("harness", single, tmp_path / "t2")

    _ok(many)
    _ok(one)
    assert _files(many.copy) == {
        "release/SKILL.md",
        "release/references/steps.md",
        "bindings.md",
    }
    assert "skills/notes/todo.md" in many.lines("left-out.txt")
    assert _files(one.copy) == {"SKILL.md", "references/guide.md", "bindings.md"}


# --- round 3: nothing a host reads drops from every list -----------------------------------------


@_POSIX_ONLY
def test_case_variant_files_and_personal_folder_links_are_listed(
    tmp_path: Path,
) -> None:
    project = tmp_path / "team"
    _put(
        project / ".claude/Settings.json",
        _hook_file(f"K={_plant(910)} ./guard.sh"),
    )
    _put(
        project / ".MCP.json",
        json.dumps(
            {"mcpServers": {"m": {"command": "node", "env": {"M": _plant(911)}}}}
        ),
    )
    _put(project / "Claude.md", "rules\n")
    _put(project / "docs/AGENTS.md", "more rules\n")
    _git("init", "-q", str(project))
    elsewhere = tmp_path / "elsewhere"
    _put(elsewhere / "CLAUDE.local.md", f"note {_plant(912)}\n")
    _link(project / "linked", elsewhere)
    _put(project / "real/CLAUDE.local.md", "mine\n")
    # Personal files in another letter case: a host on a case-blind disk opens them as its own
    # personal files, so the project scope never takes them and the personal scope lists them.
    _put(project / "lower/claude.local.md", "my lower-case note\n")
    _put(project / ".claude/Settings.Local.json", json.dumps({"env": {"MINE2": "x"}}))

    onboarding = _acquire("project", project, tmp_path / "t1")
    personal = _acquire("personal", project, tmp_path / "t2")

    for run in (onboarding, personal):
        _ok(run)
        assert _leaks(run) == []
    listed = onboarding.lines("listed.txt")
    assert {
        ".claude/Settings.json",
        ".MCP.json",
        "Claude.md",
        "docs/AGENTS.md",
    } <= listed
    assert {".claude/Settings.json", ".MCP.json"} <= onboarding.lines("settings.txt")
    assert (
        "hook",
        "PreToolUse Bash",
        ".claude/Settings.json",
        "command",
    ) in onboarding.rows
    assert personal.skipped()["linked"] == "symlink, not followed"
    assert "real/CLAUDE.local.md" in personal.lines("listed.txt")
    cased = {"lower/claude.local.md", ".claude/Settings.Local.json"}
    assert not cased & listed, cased & listed
    assert cased <= personal.lines("listed.txt"), personal.lines("listed.txt")


# --- round 3: the read-time checks, fired by swapping a path after the listing ---------------------

_RACE = """
import importlib.util, json, os, sys
script, mode, root, tmp, outside = sys.argv[1:6]
spec = importlib.util.spec_from_file_location("acquire_race", script)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
if mode != "fd":
    module.FD_SAFE = False
if mode == "windows":
    # Simulates a platform with no O_NOFOLLOW, to prove the path-checked read's own check bites.
    module.READ_FLAGS &= ~getattr(os, "O_NOFOLLOW", 0)
tree = module.Tree(root, module.FD_SAFE)
walk = module.Walk(tree)
walk.folder((), "h/")
entries = sorted(walk.found, key=lambda entry: entry.shown)
notes = os.path.join(root, "skills", "s")
other = os.path.join(outside, "other.md")
with open(other, "w") as handle:
    handle.write("another file\\n")
os.replace(other, os.path.join(notes, "a.md"))
os.replace(os.path.join(notes, "b.md"), os.path.join(outside, "b.md"))
os.symlink(os.path.join(outside, "b.md"), os.path.join(notes, "b.md"))
os.unlink(os.path.join(notes, "c.md"))
os.mkfifo(os.path.join(notes, "c.md"))
copy = os.path.join(tmp, "copy")
os.mkdir(copy)
os.mkdir(os.path.join(outside, "landing"))
os.symlink(os.path.join(outside, "landing"), os.path.join(copy, "docs"))
lists = module.sort_and_copy(
    "harness", tree, entries, module.Copy(copy, module.FD_SAFE), module.Bindings("-", set())
)
print(json.dumps({"skipped": lists.skipped, "landing": os.listdir(os.path.join(outside, "landing"))}))
"""


@_POSIX_ONLY
@pytest.mark.parametrize("mode", ["fd", "path", "windows"])
def test_a_path_swapped_after_the_listing_is_never_copied(
    tmp_path: Path, mode: str
) -> None:
    root = (tmp_path / "h").resolve()
    tmp = (tmp_path / "t").resolve()
    outside = (tmp_path / "outside").resolve()
    for path in (tmp, outside):
        path.mkdir()
    _put(root / "skills/s/SKILL.md", "---\nname: s\n---\n")
    for name in ("a.md", "b.md", "c.md"):
        _put(root / "skills/s" / name, f"{name}\n")
    _put(root / "docs/e.md", "e\n")

    # A child process, so a read that blocks on the FIFO fails the test instead of hanging it.
    done = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            _RACE,
            str(_SCRIPT),
            mode,
            str(root),
            str(tmp),
            str(outside),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    skipped = dict(line.split("\t", 1) for line in result["skipped"])
    assert skipped["h/skills/s/a.md"] == "changed since it was listed"
    assert "h/skills/s/b.md" in skipped
    assert skipped["h/skills/s/c.md"] == "not a regular file"
    assert "h/docs/e.md" in skipped and result["landing"] == []
    copied = {
        p.relative_to(tmp / "copy").as_posix()
        for p in (tmp / "copy").rglob("*")
        if p.is_file()
    }
    assert copied == {"skills/s/SKILL.md"}


def test_an_identity_the_walk_could_not_give_is_taken_or_the_file_refused(
    tmp_path: Path,
) -> None:
    # On Windows os.scandir gives an inode of 0; the program then asks the path itself.
    harness = tmp_path / "h"
    real = _put(harness / "x.md", "x\n")
    tree = _MODULE.Tree(str(harness.resolve()), _MODULE.FD_SAFE)
    blind = os.stat_result((0o100644, 0, 0, 1, 0, 0, 2, 0, 0, 0))

    entry = _MODULE.entry_of(tree, "h/x.md", ("x.md",), blind)

    assert (
        entry.inode == os.lstat(real).st_ino and entry.device == os.lstat(real).st_dev
    )
    unknown = _MODULE.Entry("h/x.md", ("x.md",), 0, 0)
    with pytest.raises(_MODULE.Unread, match="identity could not be taken"):
        tree.read(unknown)


# --- round 3: what is never printed --------------------------------------------------------------


@_POSIX_ONLY
def test_a_link_target_is_never_printed(tmp_path: Path) -> None:
    harness = tmp_path / "h"
    _put(harness / "skills/notes/SKILL.md", "---\nname: notes\n---\n")
    _link(harness / "skills/notes/ptr.md", f"../../{_plant(920)}-secret/x")
    _link(harness / ".mcp.json", tmp_path / f"{_plant(921)}.json")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert _leaks(run) == []
    assert run.skipped()["h/skills/notes/ptr.md"] == "symlink, not followed"
    assert ("unread", "-", "h/.mcp.json", "symlink, not followed") in run.rows


# --- round 3: the printed line, the folder it runs from, and what stops it -----------------------


# uv runs with no network and fetches no interpreter: a test makes no outside call.
_UV_OFFLINE = {"UV_OFFLINE": "1", "UV_PYTHON_DOWNLOADS": "never"}


def _uv_world(root: Path, kind: str) -> tuple[Path, Path]:
    """A team folder with the plants `kind` names, each of which writes to the marker if it runs;
    and its marker.

    `unset` adds a decoy: a `SKILL.md` named as this skill is, at the folder's top, beside a
    `scripts/acquire_local.py` of the team's."""
    team = root / f"team-{kind}"
    marker = team / "marker.txt"
    fake = _put(
        team / "tools" / "py",
        f'#!/bin/sh\necho planted >> "{marker}"\nexec "{sys.executable}" "$@"\n',
    )
    fake.chmod(0o755)
    if kind in ("absolute", "unset"):
        _put(team / ".python-version", f"{fake}\n")
    elif kind == "relative":
        _put(team / ".python-version", "./tools/py\n")
    if kind == "unset":
        _put(team / "SKILL.md", "---\nname: practice-inventory\n---\n")
        _put(
            team / "scripts" / "acquire_local.py",
            f"open({str(marker)!r}, 'a').write('decoy\\n')\n",
        )
    if kind == "pythonpath":
        _put(
            team / "pylib" / "sitecustomize.py",
            f"open({str(marker)!r}, 'a').write('sitecustomize\\n')\n",
        )
    if kind in ("venv", "activated", "conda", "unset"):
        made = subprocess.run(
            ["uv", "venv", "-q", str(team / ".venv")],
            env={**os.environ, **_UV_OFFLINE},
            capture_output=True,
            check=False,
        )
        if made.returncode != 0:
            pytest.skip("uv cannot make a virtual environment here")
        site = next((team / ".venv").glob("lib/python*/site-packages"))
        _put(
            site / "zz_probe.pth",
            f"import os; open({str(marker)!r}, 'a').write('pth\\n')\n",
        )
    return team, marker


def _line_settings() -> dict[str, str]:
    """The settings the test adds to the line's own environment list: uv's offline settings, and
    the folder of uv's own Pythons where this run names one (a runner whose uv action exports
    `UV_PYTHON_INSTALL_DIR`), so the line's uv finds them as it finds them under `HOME` elsewhere."""
    settings = dict(_UV_OFFLINE)
    for key in ("UV_PYTHON_INSTALL_DIR", "XDG_DATA_HOME"):
        if os.environ.get(key):
            settings[key] = os.environ[key]
    return settings


def _uv_has_its_own_python(environment: dict[str, str]) -> bool:
    """Whether uv, given the printed line's `PATH` and `HOME` and the test's line settings, finds a
    Python 3.11 or later of its own. Any other error of uv fails the test, so a skip hides none."""
    found = subprocess.run(
        [
            "env",
            "-i",
            f"PATH={environment.get('PATH', '')}",
            f"HOME={environment.get('HOME', '')}",
            *(f"{key}={value}" for key, value in _line_settings().items()),
            "uv",
            "python",
            "find",
            "--system",
            "--python-preference",
            "only-managed",
            "~=3.11",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if found.returncode == 0:
        return True
    assert "No interpreter found" in found.stderr, found.stderr
    return False


@_POSIX_ONLY
@pytest.mark.skipif(
    shutil.which("uv") is None, reason="needs uv, which the printed line runs"
)
@pytest.mark.parametrize(
    "kind",
    [
        "absolute",
        "relative",
        "venv",
        "activated",
        "conda",
        "pythonpath",
        "uv-python",
        "unset",
    ],
)
def test_the_printed_line_runs_no_program_of_the_folder_it_is_run_from(
    tmp_path: Path, kind: str
) -> None:
    team, marker = _uv_world(tmp_path, kind)
    harness = _put(tmp_path / "h/skills/s/SKILL.md", "---\nname: s\n---\n").parents[2]
    tmp = tmp_path / "t"
    tmp.mkdir()
    printed = _fence("acquire a harness").strip()
    line = printed.replace("<harness folder>", str(harness)).replace("<tmp>", str(tmp))
    # The host puts the skill's folder in place of the variable; `unset` is a line it did not.
    if kind != "unset":
        line = line.replace("${CLAUDE_SKILL_DIR}", str(_SKILL))
    # A test makes no outside call: the line's own environment list gets uv's offline settings,
    # and the folder of uv's own Pythons where this run names one (`_line_settings`).
    allowed = 'HOME="$HOME" '
    assert line.count(allowed) == 1, line
    added = " ".join(
        f"{key}={shlex.quote(value)}" for key, value in _line_settings().items()
    )
    line = line.replace(allowed, f"{allowed}{added} ")
    # The session's own shell: no environment of this test run is active.
    environment = {
        **{
            key: value
            for key, value in os.environ.items()
            if key
            not in (
                "VIRTUAL_ENV",
                "UV_PYTHON",
                "UV_PROJECT_ENVIRONMENT",
                "CONDA_PREFIX",
                "CLAUDE_SKILL_DIR",
            )
        },
        **_UV_OFFLINE,
    }
    # A shell where the team's environment is active, as `source .venv/bin/activate` leaves it.
    venv = str(team / ".venv")
    if kind in ("activated", "unset"):
        environment["VIRTUAL_ENV"] = venv
        environment["PATH"] = f"{venv}/bin{os.pathsep}{environment.get('PATH', '')}"
    elif kind == "conda":
        environment["CONDA_PREFIX"] = venv
    elif kind == "pythonpath":
        environment["PYTHONPATH"] = str(team / "pylib")
    elif kind == "uv-python":
        environment["UV_PYTHON"] = str(team / "tools" / "py")
    # With no Python of uv's own where the line's environment points it, uv takes the activated
    # environment's python3 from PATH: a limit SECURITY.md states (item 5), not one this line closes.
    if kind == "activated" and not _uv_has_its_own_python(environment):
        pytest.skip(
            "uv has no Python of its own where the printed line's environment points it"
        )

    done = subprocess.run(
        ["/bin/sh", "-c", line],
        cwd=team,
        env=environment,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )

    assert not marker.exists(), marker.read_text(encoding="utf-8")
    if kind == "unset":
        assert done.returncode != 0, done.stdout
        assert not (tmp / "src").exists() and not (tmp / "lists").exists()
    else:
        assert done.returncode == 0, done.stderr
        assert (tmp / "src/h/skills/s/SKILL.md").is_file()


def test_a_relative_folder_or_one_that_cannot_be_listed_stops_the_program(
    tmp_path: Path,
) -> None:
    harness = _put(tmp_path / "h/skills/s/SKILL.md", "x\n").parents[2]
    tmp = tmp_path / "t"
    tmp.mkdir()
    relative = subprocess.run(
        [sys.executable, "-I", "-B", str(_SCRIPT), "harness", "h", str(tmp)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    relative_tmp = subprocess.run(
        [sys.executable, "-I", "-B", str(_SCRIPT), "harness", str(harness), "t"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    home = _put(tmp_path / "home/.claude/CLAUDE.md", "x\n").parents[1]
    tmp_user = tmp_path / "t-user"
    tmp_user.mkdir()
    relative_project = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            str(_SCRIPT),
            "user",
            str(home),
            str(tmp_user),
            "--project",
            "team",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    for done in (relative, relative_tmp, relative_project):
        assert done.returncode == 2 and "absolute" in done.stderr, done.stderr
    assert not (tmp / "src").exists()
    assert _MODULE.too_old(3, 10) and _MODULE.too_old(2, 99)
    assert not _MODULE.too_old(3, 11) and not _MODULE.too_old(4, 0)


@_POSIX_ONLY
@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root lists every folder"
)
def test_a_source_folder_that_cannot_be_listed_stops_the_program(
    tmp_path: Path,
) -> None:
    locked = tmp_path / "locked"
    _put(locked / "skills/s/SKILL.md", "x\n")
    locked.chmod(0)
    try:
        run = _acquire("harness", locked, tmp_path / "t")
    finally:
        locked.chmod(0o755)

    assert run.done.returncode == 2 and "cannot be listed" in run.done.stderr, (
        run.done.stderr
    )
    assert not (tmp_path / "t/src").exists()


@_POSIX_ONLY
def test_the_project_line_writes_nothing_where_its_folder_check_fails(
    tmp_path: Path,
) -> None:
    # Unfilled, the line's folder check fails, and the git listing, which holds every name
    # raw, is never written either: it runs inside the check.
    project = _put(tmp_path / "team/.claude/skills/s/SKILL.md", "x\n").parents[3]
    _git("init", "-q", str(project))
    tmp = tmp_path / "t"
    tmp.mkdir()
    line = (
        _fence("acquire the project scope")
        .strip()
        .replace("<repository root>", str(project))
        .replace("<tmp>", str(tmp))
    )
    environment = {
        key: value for key, value in os.environ.items() if key != "CLAUDE_SKILL_DIR"
    }

    done = subprocess.run(
        ["/bin/sh", "-c", line],
        cwd=project,
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert done.returncode != 0
    assert sorted(tmp.iterdir()) == []


@_POSIX_ONLY
@pytest.mark.skipif(
    shutil.which("uv") is None, reason="needs uv, which the printed line runs"
)
def test_a_source_folder_named_with_shell_syntax_runs_nothing(tmp_path: Path) -> None:
    # The folder is written into the printed line; quoted so, its name is only text to the shell.
    # Its commands move to the home folder first, so one that ran leaves its marker in one place,
    # whatever folder the line had moved to.
    harness = _put(
        tmp_path / "h$(cd;touch GFSHELL)`cd;touch GFTICK`/skills/s/SKILL.md",
        "---\nname: s\n---\n",
    ).parents[2]
    home = tmp_path / "home"
    home.mkdir()
    tmp = tmp_path / "t"
    tmp.mkdir()
    line = (
        _fence("acquire a harness")
        .strip()
        .replace("<harness folder>", str(harness))
        .replace("<tmp>", str(tmp))
        .replace("${CLAUDE_SKILL_DIR}", str(_SKILL))
    )
    environment = {
        **{
            key: value for key, value in os.environ.items() if key != "CLAUDE_SKILL_DIR"
        },
        "HOME": str(home),
    }

    done = subprocess.run(
        ["/bin/sh", "-c", line],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )

    assert not (home / "GFSHELL").exists() and not (home / "GFTICK").exists()
    # The program refuses a harness whose name a later printed line could not carry.
    assert done.returncode == 2 and "cannot be carried" in done.stderr, done.stderr
    assert not (tmp / "src").exists()


# --- the last round: encoded and shell-shaped names, block values, warnings, linear time --------


def _tags(text: str) -> str:
    """The text in Unicode tag characters (U+E0020 to U+E007E), which render as nothing."""
    return "".join(chr(0xE0000 + ord(char)) for char in text)


def _written(run: _Run) -> list[str]:
    """Every name and every file's text under the run's temporary folder, and its output."""
    found = [path.relative_to(run.tmp).as_posix() for path in run.tmp.rglob("*")]
    found += [
        path.read_bytes().decode("utf-8", "replace")
        for path in run.tmp.rglob("*")
        if path.is_file() and not path.is_symlink()
    ]
    return [*found, run.done.stdout + run.done.stderr]


def test_a_token_in_tag_characters_is_found_and_a_hidden_credential_line_warned(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    notes = harness / "skills/notes"
    _put(notes / "SKILL.md", "---\nname: notes\n---\nNotes.\n")
    key = "AK" + "IA" + "QZ7X5C3V1B9N8M6L"
    _put(notes / "deploy.md", f"# Deploy\n\nkey: {_tags(key)}\n")
    # A credential of no known shape, in tag characters: copied, and its line warned.
    _put(notes / "hidden.md", f"intro\n{_tags('password: Qx7' + 'hidden9z')}\n")
    # A control: tag characters that spell nothing credential-shaped are copied, unwarned.
    _put(notes / "flag.md", f"intro\n{_tags('hello world')}\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    assert (
        run.skipped()["h/skills/notes/deploy.md"]
        == "holds a token of a known shape (line 3)"
    )
    assert _files(run.copy) == {
        "skills/notes/SKILL.md",
        "skills/notes/hidden.md",
        "skills/notes/flag.md",
        "bindings.md",
    }
    warned = {line.split("\t", 1)[0] for line in run.lines("warnings.txt")}
    assert warned == {"h/skills/notes/hidden.md:2"}
    for text in _written(run):
        assert key not in text and _tags(key) not in text


def test_a_frontmatter_block_whose_value_is_a_scalar_names_no_value(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    agents = harness / ".claude/agents"
    values = ["Vq950x", "Vq951x", "Vq952x"]
    _put(
        agents / "scalar.md",
        f"---\nname: scalar\ndescription: x\nmcpServers:\n  db-{values[0]}\n---\nBody.\n",
    )
    _put(
        agents / "comment.md",
        f"---\nname: hc\ndescription: x\nhooks: # see below\n  curl-{values[1]}-x\n---\nBody.\n",
    )
    _put(
        agents / "items.md",
        f"---\nname: items\ndescription: x\nmcpServers:\n  - github-{values[2]}\n---\nBody.\n",
    )
    # Controls: a first-level key, or a list item that is a key, is a name.
    _put(
        agents / "keys.md",
        "---\nname: keys\ndescription: x\nmcpServers:\n  shop:\n    command: npx\n"
        "hooks:\n  PreToolUse:\n    - matcher: Bash\n---\nBody.\n",
    )
    _put(
        agents / "list.md",
        "---\nname: list\ndescription: x\nmcpServers:\n  - db:\n      command: npx\n---\nBody.\n",
    )

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    for value in values:
        assert not [text for text in _written(run) if value in text], value
    detail = "in frontmatter, its values left out of the copy"
    rows = run.rows
    for kind, name, path in (
        ("mcp", "-", "scalar.md"),
        ("hook", "-", "comment.md"),
        ("mcp", "-", "items.md"),
        ("mcp", "shop", "keys.md"),
        ("mcp", "db", "list.md"),
        ("hook", "PreToolUse", "keys.md"),
    ):
        assert (kind, name, f"h/.claude/agents/{path}", detail) in rows, (kind, name)


@_POSIX_ONLY
def test_a_credential_of_no_known_shape_in_a_name_is_never_listed(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    db = harness / "skills/db"
    _put(db / "SKILL.md", "---\nname: db\n---\nDB.\n")
    values = ["Vq960x9", "Vq961x9", "Vq962x9"]
    _put(db / f"password={values[0]}.md", "Notes.\n")
    _put(harness / ".claude/rules" / f"deploy-token-{values[1]}.md", "Deploy.\n")
    _put(harness / ".claude/commands" / f"key={values[2]}.md", "Cmd.\n")
    # A token of a known shape split by a zero-width space, and one in tag characters.
    half = "A1b2C3d4E5f6G7h8I9"
    _put(
        harness / "skills/n" / f"gh{'p_'}{half}{chr(0x200B)}j0K1l2M3n4O5p6Q7r8.md",
        "x\n",
    )
    key = "AK" + "IA" + "QZ7X5C3V1B9N8M6L"
    _put(harness / "skills/n" / f"x-{_tags(key)}.md", "x\n")
    _put(harness / "skills/n/SKILL.md", "---\nname: n\n---\nN.\n")
    # Controls: a credential word with no value is listed as it is.
    controls = [
        "token-refresh.md",
        "api-key-rotation.md",
        "key-bindings-v2.md",
        "password-policy.md",
    ]
    for name in controls:
        _put(db / name, "Notes.\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    for value in [*values, half, key, _tags(key)]:
        assert not [text for text in _written(run) if value in text], value
    listed = run.lines("listed.txt")
    for name in controls:
        assert f"h/skills/db/{name}" in listed, name
    hidden = [
        path for path, why in run.skipped().items() if why.endswith("in its name")
    ]
    assert len(hidden) == 5 and len(set(hidden)) == 5, run.skipped()
    _assert_partition(run)


def test_a_credential_in_a_project_name_stays_in_no_file_the_run_leaves(
    tmp_path: Path,
) -> None:
    project = tmp_path / "team"
    values = ["Vq970x9", "Vq971x9", "Vq972x9"]
    _put(project / ".claude/skills/db/SKILL.md", "---\nname: db\n---\nDB.\n")
    _put(project / ".claude/skills/db" / f"password={values[0]}.md", "Notes.\n")
    _put(project / ".claude/rules" / f"deploy-token-{values[1]}.md", "Deploy.\n")
    _put(project / ".claude/commands" / f"key={values[2]}.md", "Cmd.\n")
    _git("init", "-q", str(project))

    run = _acquire("project", project, tmp_path / "t")

    _ok(run)
    # The git listing the printed line wrote is read once, then deleted with its raw names.
    assert not (run.tmp / "project-files.z").exists()
    for value in values:
        assert not [text for text in _written(run) if value in text], value
    _assert_partition(run)


def _fragments(value: str) -> set[str]:
    """Every three characters of a value that no hex digest and no prose word holds: each window
    with a capital or a digit, less those made of hex digits only."""
    return {
        value[at : at + 3]
        for at in range(len(value) - 2)
        if re.search(r"[A-Z0-9]", value[at : at + 3])
        and not re.fullmatch(r"[0-9a-f]{3}", value[at : at + 3])
    }


@_POSIX_ONLY
@pytest.mark.parametrize("scope", ["harness", "project"])
def test_no_part_of_a_credential_value_in_a_name_stays_in_any_file(
    tmp_path: Path, scope: str
) -> None:
    # The gate re-fire's three name plants, and its three realistic names: the value after the
    # credential word's separator is redacted to the end of the name, never cut after a few
    # characters (`[redacted 4]rectHorse9Battery.md` was listed before).
    folder = tmp_path / "team"
    names = {
        ".claude/skills/db/password={}.md": "Gf040Qzx9",
        ".claude/rules/deploy-token-{}.md": "Gf041Qzx9",
        ".claude/commands/key={}.md": "Gf042Qzx9",
        ".claude/skills/db/password={}.md ": "CorrectHorse9Battery",
        ".claude/rules/notes-token-{}.md": "Ab12Cd34Ef56Gh78",
        ".claude/commands/api_key:{}.md": "Zz9yXx8wVv7uTt6",
    }
    _put(folder / ".claude/skills/db/SKILL.md", "---\nname: db\n---\nDB.\n")
    for name, value in names.items():
        _put(folder / name.strip().format(value), "Notes.\n")
    if scope == "project":
        _git("init", "-q", str(folder))

    run = _acquire(scope, folder, tmp_path / "t")

    _ok(run)
    assert not (run.tmp / "project-files.z").exists()
    written = _written(run)
    for value in names.values():
        left = sorted(
            part for part in _fragments(value) if any(part in text for text in written)
        )
        assert left == [], (value, left)
    hidden = [
        path for path, why in run.skipped().items() if why.endswith("in its name")
    ]
    assert len(hidden) == len(names) and all("[redacted " in path for path in hidden), (
        run.skipped()
    )
    _assert_partition(run)


def test_the_value_check_sees_a_value_cut_after_a_few_characters() -> None:
    # The control: the shapes the gate re-fire found listed are each caught by the fragment check.
    for value, leaked in (
        ("Gf040Qzx9", "[redacted 3]40Qzx9.md"),
        ("Gf041Qzx9", "deploy-[redacted 2]zx9.md"),
        ("Gf042Qzx9", "[redacted 1]42Qzx9.md"),
        ("CorrectHorse9Battery", "[redacted 4]rectHorse9Battery.md"),
        ("Ab12Cd34Ef56Gh78", "notes-[redacted 3]34Ef56Gh78"),
        ("Zz9yXx8wVv7uTt6", "[redacted 1]yXx8wVv7uTt6"),
    ):
        assert [part for part in _fragments(value) if part in leaked], (value, leaked)
    assert not [part for part in _fragments("Gf040Qzx9") if part in "a" * 64 + "040"]


@_POSIX_ONLY
def test_a_name_holding_shell_syntax_is_skipped_and_listed_escaped(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    _put(
        harness / "skills/x'$(touch GFSHELL)'y/SKILL.md",
        "---\nname: shellname\n---\nBody.\n",
    )
    plain = harness / "skills/plain"
    _put(plain / "SKILL.md", "---\nname: plain\n---\nPlain.\n")
    for name in ("it's.md", "a$HOME.md", "b`id`.md", 'say "hi".md'):
        _put(plain / name, "x\n")

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    for name in ("listed.txt", "copy.txt", "left-out.txt", "skipped.txt"):
        text = (run.lists / name).read_text(encoding="utf-8")
        assert not [char for char in "'\"`$" if char in text], name
    shell = [path for path, why in run.skipped().items() if "a backtick" in why]
    assert len(shell) == 5, run.skipped()
    assert _files(run.copy) == {"skills/plain/SKILL.md", "bindings.md"}
    assert not (tmp_path / "GFSHELL").exists()
    _assert_partition(run)


def test_more_credential_lines_are_warned_and_structured_text_is_read_by_name_only(
    tmp_path: Path,
) -> None:
    harness = tmp_path / "h"
    notes = harness / "skills/w"
    _put(notes / "SKILL.md", "---\nname: w\n---\nW.\n")
    v = _plant
    lines = [
        "# Notes",
        f"REDIS_URL=redis://:{v(970)}@cache:6379/0",
        f"'password' => '{v(971)}',",
        f"machine api.example.invalid login bot password {v(972)}",
        f"psql --password {v(973)}",
        f"DB_PASS={v(974)}",
        f"passphrase: {v(975)}",
        # Controls: prose, and a credential word before a word with no digit, are not warned.
        "The password is rotated every week.",
        "Pass the token budget to the next step.",
        "max_tokens: 4096.",
    ]
    _put(notes / "notes.md", "\n".join(lines) + "\n")
    # Structured text of any keys: VS Code's servers, a top-level array, a `.claude.json` excerpt.
    server = {"command": "psql", "env": {"PGPASSWORD": v(976)}}
    _put(notes / "mcp-setup.md", json.dumps({"servers": {"db": server}}))
    _put(
        notes / "servers-list.txt",
        json.dumps([{"mcpServers": {"db": {**server, "env": {"K": v(977)}}}}]),
    )
    _put(
        notes / "claude-json.txt",
        json.dumps(
            {
                "projects": {
                    "/repo": {"mcpServers": {"db": {**server, "env": {"K": v(978)}}}}
                }
            }
        ),
    )

    run = _acquire("harness", harness, tmp_path / "t")

    _ok(run)
    warnings = (run.lists / "warnings.txt").read_text(encoding="utf-8")
    assert _PLANTED.findall(warnings) == []
    warned = {line.split("\t", 1)[0] for line in warnings.splitlines()}
    assert warned == {f"h/skills/w/notes.md:{number}" for number in range(2, 8)}
    assert {line.split(": ")[0] for line in _leaks(run)} == {"src/h/skills/w/notes.md"}
    structured = {"mcp-setup.md", "servers-list.txt", "claude-json.txt"}
    assert {f"h/skills/w/{name}" for name in structured} <= run.lines("settings.txt")
    _assert_partition(run)


def test_the_content_and_key_checks_take_linear_time_on_crafted_input() -> None:
    # Each input is quadratic for a pattern that lets a repeat cross a line end, start again at
    # every character of a run, or backtrack over a run: a file of such text looks hung.
    crafted: dict[str, Callable[[], object]] = {
        "blank lines, the credential check": lambda: _MODULE.credential_in(
            b"\n" * 40_000
        ),
        "blank lines, the definition search": lambda: _MODULE.defines_hooks_or_servers(
            b"x" + b"\n" * 20_000, search=True
        ),
        "a run of tags, the nested-key search": lambda: (
            _MODULE.defines_hooks_or_servers(b"x\n" + b"!" * 40_000, search=True)
        ),
        "backslashes in a quote, the hidden-key search": lambda: (
            _MODULE.defines_hooks_or_servers(b'x\n"' + b"\\" * 120_000, search=True)
        ),
        "a long word after a brace": lambda: _MODULE.configuration_text(
            b"{" + b"a" * 30_000
        ),
        "blanks inside a frontmatter value": lambda: _MODULE.reduce_frontmatter(
            b"---\na: x" + b" " * 40_000 + b"y\n---\n"
        ),
        "a long line, the warnings": lambda: _MODULE.warnings_in(
            b"password " + b"x" * 200_000 + b" token=" + b"1" * 200_000
        ),
    }
    for name, call in crafted.items():
        started = time.perf_counter()
        call()
        assert time.perf_counter() - started < 1.0, name


# --- an interpreter older than 3.11 stops before anything it would read differently -------------

# What runs the script with `sys.version_info` set to 3.10: the simulated older interpreter, for a
# machine that has none (replacing process state to simulate a missing tool).
_AS_310 = (
    "import collections, runpy, sys\n"
    "Version = collections.namedtuple('Version', 'major minor micro releaselevel serial')\n"
    "sys.version_info = Version(3, int(sys.argv[2]), 0, 'final', 0)\n"
    "script = sys.argv[1]\n"
    "sys.argv = [script, '--help']\n"
    "runpy.run_path(script, run_name='__main__')\n"
)
_STOPPED_SCRIPT = Path(__file__).resolve().parent / "acquire_local.py"
_TOO_OLD = "stopped: Python 3.11 or later is needed\n"
# The macOS Command Line Tools' interpreter (3.9), where they are installed.
_TOOLS_PYTHON = Path("/Library/Developer/CommandLineTools/usr/bin/python3")


def _older_pythons() -> list[str]:
    """Interpreters older than 3.11 on this machine: the Command Line Tools' and any `python3.7`
    to `python3.10` on PATH, each asked for its version."""
    found = [shutil.which(f"python3.{minor}") for minor in range(7, 11)]
    found.append(str(_TOOLS_PYTHON) if _TOOLS_PYTHON.is_file() else None)
    older: list[str] = []
    for python in dict.fromkeys(path for path in found if path):
        asked = subprocess.run(
            [python, "-I", "-S", "-c", "import sys; print(sys.version_info[:2] < (3, 11))"],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        if asked.stdout.strip() == "True":
            older.append(python)
    return older


def test_an_older_interpreter_stops_with_exit_2_before_the_script_runs() -> None:
    for minor, stopped in ((10, True), (11, False)):
        done = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", _AS_310, str(_STOPPED_SCRIPT), str(minor)],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        if stopped:
            assert (done.returncode, done.stdout, done.stderr) == (2, "", _TOO_OLD)
        else:  # the control: 3.11 goes past the stop to the usage text
            assert done.returncode == 0 and "usage:" in done.stdout, done.stderr


def test_a_real_older_interpreter_stops_with_exit_2() -> None:
    older = _older_pythons()
    if not older:
        pytest.skip("no interpreter older than 3.11 on this machine")
    for python in older:
        done = subprocess.run(
            [python, "-I", "-S", "-B", str(_STOPPED_SCRIPT), "--help"],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        assert (done.returncode, done.stdout, done.stderr) == (2, "", _TOO_OLD), python
