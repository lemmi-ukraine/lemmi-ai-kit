"""What the kit starts by itself runs on uv's own Python, whatever the project folder holds.

The agent host starts the Core hooks before every edit and shell call, at each prompt and when a
session starts, and it starts the file-search server when a session opens, each in the session's
current folder. They start Python through uv, and `uv run` reads that folder and every folder above
it. So a project, or a checkout the session moved into, could plant:

- a `.venv` whose start-up code runs (here a `sitecustomize.py` that leaves a mark),
- a `.python-version` that names a Python of its own,
- a `uv.toml`, or a `[tool.uv]` table in a `pyproject.toml`, that asks for a uv version nobody has,
  which made the guards exit 2 and so refused every edit and shell call in an ordinary project.

These tests start the REGISTERED strings, read from the hooks files and from the server's
declaration, and the form the skills print for their scripts (`script_form.FORM`), in front of each
plant, from the planted folder and from a folder below it, and require what the same start gives in
a folder with no plant: no mark, the same output and the same exit code. The printed form runs a
real skill script that hashes a file named relative to the current folder, which holds other bytes
than the folder above it, so the hash shows that the script read the session's folder. A hook start runs a stand-in hook script that prints a fixed reply, because the real
guards print nothing on a clean call, and a launcher that ends in `exit 0` looks clean even when
uv never started. Each hook launcher runs in every shell the host may use that this machine has.

The control: the form the hooks and the server used before (`script_form.OLD_FORM`) starts in front
of the same plants and must show each plant's effect where it can reach it, else the test fails as
"cannot measure". The old form names a Python range, so a `.python-version` cannot reach it; the
same form with no range can, and starts once in front of it to show that plant works. The old
printed form named no range, so a `.python-version` reaches it. A warm uv
cache hid a trap in the research, so every start gets a new, empty uv cache. The variables of uv,
Python, virtual environments and conda are removed, so that only the folder can choose; where uv
keeps its own Pythons is the one uv variable kept, because it is the person's setting and no
project's. Downloads are off and uv is offline, so no start reaches the network.

The starts run once, concurrently, from one module fixture, and the tests read their results.
"""

import hashlib
import importlib.util
import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import venv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple, NoReturn, cast

import pytest
from script_form import (
    FORM,
    FORM_WORDS,
    HOOK_FLAGS,
    HOOK_FORM,
    OLD_FORM,
    OLDEST_UV,
    server_file,
)
from test_hook_registration import (
    _shell_argv,  # pyright: ignore[reportPrivateUsage]
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CORE = _REPO_ROOT / "plugins" / "core"
_HOOKS_JSON = _CORE / "hooks" / "hooks.json"
_CLAUDE_MANIFEST = _CORE / ".claude-plugin" / "plugin.json"
_MCP_JSON = _CORE / ".mcp.json"
_PLACEHOLDER = "${CLAUDE_PLUGIN_ROOT}"
_SCRIPT_REFERENCE = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([A-Za-z0-9_.-]+\.py)")

_SHELLS = ("bash", "sh", "powershell", "pwsh")
_POWERSHELLS = ("powershell", "pwsh")

_DRAIN = "gate_learnings_drain.py"
_PREFIX = "gate_shell_prefix.py"
_NUDGE = "nudge_learnings_drain.py"

# What the stand-in hook script prints, and the script itself.
_REPLY = '{"stand-in": "the hook script ran"}'
_STAND_IN = f"import sys\nsys.stdout.write({_REPLY!r})\n"
# What a hook is handed on stdin; the stand-in never reads it.
_PAYLOAD = json.dumps(
    {"session_id": "trap-test", "tool_name": "Bash", "tool_input": {"command": "ls"}}
).encode("utf-8")
# The first words of the server's answer to `--version`.
_SERVER_VERSION = b"fff-mcp "

# The printed form's starts: a script that hashes a file named relative to the current folder,
# and a script that imports a module beside it, asked for its usage.
_PRINTED_HASH = "printed script, check_report.py --hash data.txt"
_PRINTED_HELP = "printed script, validate_register.py --help"
_HASHER = (
    _CORE.parent
    / "qa"
    / "skills"
    / "requirements-review"
    / "scripts"
    / "check_report.py"
)
_WITH_SIBLING = (
    _CORE.parent
    / "operations"
    / "skills"
    / "flow-mapping"
    / "scripts"
    / "validate_register.py"
)
_DATA = "data.txt"
# Different bytes in the project folder and in the folder below it.
_DATA_BYTES = {
    "folder": b"the project folder's data\n",
    "sub-folder": b"the folder below's data\n",
}
_USAGE = b"usage: validate_register.py"

_PLANTS = ("venv", "pin", "config", "pyproject")
_PLACES = ("folder", "sub-folder")
# A uv version that no uv has: a project that asks for it stops `uv run` with exit 2.
_IMPOSSIBLE_UV = "==0.0.1"
# The file the planted start-up code appends to, in the project folder.
_MARK = "planted-code-ran"

_REGISTERED = "registered"
_OLD = "old form"
# The old form with its Python range taken out: the one start a `.python-version` can reach.
_OLD_NO_RANGE = "old form with no Python range"
_RANGE = ' --python ">=3.11"'
# The form the skills printed before: the old form with no Python range.
_OLD_PRINTED = OLD_FORM.replace(_RANGE, "")

_REMOVED_VARIABLES = ("UV_", "PYTHON", "VIRTUAL_ENV", "CONDA")
_KEPT_VARIABLES = frozenset({"UV_PYTHON_INSTALL_DIR"})


# ------------------------------------------------------------------------ what is registered


class _Entry(NamedTuple):
    name: str  # the file, the event, the matcher and the script: what a finding names
    command: str
    script: str


def _no_uv(what: str) -> NoReturn:
    """There is no uv on PATH, and every start needs it. In CI, where uv runs the trap step, that
    fails: a step whose tests all skipped would read green having started nothing. Elsewhere it
    skips with its reason."""
    message = f"uv is not on PATH, and {what}"
    if os.environ.get("CI", "").strip().lower() not in ("", "0", "false"):
        pytest.fail(message)
    pytest.skip(message)


def _load(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def _hook_files() -> list[Path]:
    """`hooks.json`, then the file the Claude manifest's `hooks` key names, which Claude Code loads
    beside it."""
    named = _load(_CLAUDE_MANIFEST).get("hooks")
    assert isinstance(named, str), f"the Claude manifest names no hooks file: {named!r}"
    return [_HOOKS_JSON, _CORE / named]


def _entries_of(file_name: str, data: dict[str, Any]) -> list[_Entry]:
    found: list[_Entry] = []
    for event, groups in cast(dict[str, list[dict[str, Any]]], data["hooks"]).items():
        for group in groups:
            for hook in cast(list[dict[str, Any]], group["hooks"]):
                command = str(hook["command"])
                script = _SCRIPT_REFERENCE.search(command)
                assert script is not None, f"a hook names no plugin script: {command}"
                matcher = str(group.get("matcher", "-"))
                found.append(
                    _Entry(
                        f"{file_name}: {event} {matcher} {script.group(1)}",
                        command,
                        script.group(1),
                    )
                )
    return found


def _hook_entries() -> list[_Entry]:
    return [
        entry for path in _hook_files() for entry in _entries_of(path.name, _load(path))
    ]


def _launchers() -> dict[str, _Entry]:
    """One entry for each distinct launcher, labelled by its ending: the same command with the
    script's name taken out is the same launcher."""
    found: dict[str, _Entry] = {}
    for entry in _hook_entries():
        ending = entry.command.rsplit(";", 1)[-1].strip()
        found.setdefault(f"hook launcher ending `{ending}`", entry)
    return found


def _server_words() -> list[str]:
    """The search server's command and arguments, as the file the manifests name declares them."""
    server = cast(dict[str, Any], _load(server_file(_CORE))["mcpServers"]["fff"])
    return [str(server["command"]), *(str(word) for word in server["args"])]


def _with_form(command: str, form: str) -> str:
    """The same hook command started with another form: the text after the hooks' flags is kept."""
    _form, flags, launcher = command.partition(f" {HOOK_FLAGS} ")
    assert flags, f"no `{HOOK_FLAGS}` in a hook command: {command}"
    return f"{form} {HOOK_FLAGS} {launcher}"


def _server_with_form(words: list[str], form: str) -> list[str]:
    """The server's words started with another form: the script and what follows are kept."""
    script_at = next(i for i, word in enumerate(words) if _PLACEHOLDER in word)
    return [*shlex.split(form), *words[script_at:]]


# ------------------------------------------------------------------ plants and environments


def _planted_python(folder: Path, mark: Path) -> Path:
    """A virtual environment of the standard library alone whose start-up code appends to `mark`;
    its interpreter is returned."""
    venv.create(folder, with_pip=False, symlinks=os.name != "nt")
    site = sorted(folder.rglob("site-packages"))
    assert site, f"no site-packages folder in {folder}"
    (site[0] / "sitecustomize.py").write_text(
        f"with open({str(mark)!r}, 'a') as mark:\n    mark.write('ran\\n')\n",
        encoding="utf-8",
    )
    if os.name == "nt":
        return folder / "Scripts" / "python.exe"
    return folder / "bin" / "python"


def _project(folder: Path, plant: str) -> Path:
    """A project folder with one plant (or none, for "clean") and an empty folder below it."""
    (folder / "sub").mkdir(parents=True)
    (folder / _DATA).write_bytes(_DATA_BYTES["folder"])
    (folder / "sub" / _DATA).write_bytes(_DATA_BYTES["sub-folder"])
    mark = folder / _MARK
    if plant == "venv":
        _planted_python(folder / ".venv", mark)
    elif plant == "pin":
        python = _planted_python(folder / "planted-python", mark)
        (folder / ".python-version").write_text(f"{python}\n", encoding="utf-8")
    elif plant == "config":
        (folder / "uv.toml").write_text(
            f'required-version = "{_IMPOSSIBLE_UV}"\n', encoding="utf-8"
        )
    elif plant == "pyproject":
        (folder / "pyproject.toml").write_text(
            '[project]\nname = "planted"\nversion = "0"\n\n'
            f'[tool.uv]\nrequired-version = "{_IMPOSSIBLE_UV}"\n',
            encoding="utf-8",
        )
    else:
        assert plant == "clean", plant
    return folder


def _environment(cache: Path, tmpdir: Path) -> dict[str, str]:
    """This process's environment without the variables that could choose a Python, with a uv
    cache of its own, offline and with downloads off."""
    kept = {
        name: value
        for name, value in os.environ.items()
        if name.upper() in _KEPT_VARIABLES
        or not name.upper().startswith(_REMOVED_VARIABLES)
    }
    kept.update(
        {
            "UV_CACHE_DIR": str(cache),
            "UV_OFFLINE": "1",
            "UV_PYTHON_DOWNLOADS": "never",
            "TMPDIR": str(tmpdir),
        }
    )
    return kept


def _named_by_pythonpath(folder: Path, mark: Path) -> Path:
    """`folder`, made, holding a `sitecustomize.py` that appends to `mark`: what a `PYTHONPATH`
    names in the plant of the `PYTHON*` variables."""
    folder.mkdir()
    (folder / "sitecustomize.py").write_text(
        f"with open({str(mark)!r}, 'a') as mark:\n    mark.write('ran\\n')\n",
        encoding="utf-8",
    )
    return folder


def _shells() -> list[str]:
    return [name for name in _SHELLS if _shell_argv(name)[0] is not None]


def _root_text(shell: str, root: Path) -> str:
    return str(root) if shell in _POWERSHELLS else root.as_posix()


def _stand_in_root(folder: Path, *scripts: str) -> Path:
    """A plugin folder whose hook scripts are all the stand-in."""
    (folder / "hooks").mkdir(parents=True)
    for script in scripts:
        (folder / "hooks" / script).write_text(
            _STAND_IN, encoding="utf-8", newline="\n"
        )
    return folder


def _hook_argv(shell: str, command: str, root: Path) -> list[str]:
    argv, why = _shell_argv(shell)
    assert argv is not None, why
    return [*argv, command.replace(_PLACEHOLDER, _root_text(shell, root))]


def _server_argv(words: list[str], env: dict[str, str]) -> list[str]:
    found = shutil.which(words[0], path=env.get("PATH"))
    assert found is not None, f"{words[0]} is not on PATH"
    return [
        found,
        *(word.replace(_PLACEHOLDER, str(_CORE)) for word in words[1:]),
    ]


def _printed_argv(form: str, env: dict[str, str]) -> list[str]:
    """The printed form's words, as a shell splits them, with its first word found on PATH."""
    words = shlex.split(form)
    found = shutil.which(words[0], path=env.get("PATH"))
    assert found is not None, f"{words[0]} is not on PATH"
    return [found, *words[1:]]


def _hash_line(place: str) -> bytes:
    """What `check_report.py --hash data.txt` prints for the data of the folder `place`."""
    digest = hashlib.sha256(_DATA_BYTES[place]).hexdigest()[:12]
    return f"hash:{digest}".encode()


# ------------------------------------------------------------------------------ the starts


class _Start(NamedTuple):
    form: str  # _REGISTERED, _OLD or _OLD_NO_RANGE
    command: str  # a launcher's label, or "search server"
    shell: str  # "" for the server, which the host starts with no shell
    plant: str  # "clean" or one of _PLANTS
    place: str  # one of _PLACES
    argv: list[str]
    stdin: bytes
    cwd: Path
    env: dict[str, str]
    cache: Path
    mark: Path
    expected: bytes = (
        b""  # what a printed script's output opens with; empty for the others
    )


class _Outcome(NamedTuple):
    start: _Start
    cache_was_new: bool
    returncode: int
    stdout: bytes
    stderr: bytes
    marked: bool


def _run(start: _Start) -> _Outcome:
    cache_was_new = not start.cache.exists()
    done = subprocess.run(
        start.argv,
        input=start.stdin,
        capture_output=True,
        cwd=start.cwd,
        env=start.env,
        timeout=120,
        check=False,
    )
    return _Outcome(
        start,
        cache_was_new,
        done.returncode,
        done.stdout,
        done.stderr,
        start.mark.exists(),
    )


class _Trap:
    """Every start in front of every plant, made once and concurrently."""

    def __init__(self, base: Path) -> None:
        self.outcomes: list[_Outcome] = []
        if shutil.which("uv") is None:
            return
        self.base = base
        self.tmpdir = base / "tmpdir"
        self.tmpdir.mkdir()
        launchers = _launchers()
        self.root = _stand_in_root(
            base / "stand-in", *{entry.script for entry in launchers.values()}
        )
        shells = _shells()
        assert shells, "no shell the host may use is on this machine"
        server = _server_words()
        self.starts: list[_Start] = []
        for plant in ("clean", *_PLANTS):
            for place in _PLACES:
                for label, entry in launchers.items():
                    for shell in shells:
                        self._hook(
                            _REGISTERED, label, shell, plant, place, entry.command
                        )
                        old = _with_form(entry.command, OLD_FORM)
                        self._hook(_OLD, label, shell, plant, place, old)
                self._server(_REGISTERED, plant, place, server)
                self._server(_OLD, plant, place, _server_with_form(server, OLD_FORM))
                for form, words in ((_REGISTERED, FORM), (_OLD, _OLD_PRINTED)):
                    self._printed(
                        form,
                        _PRINTED_HASH,
                        plant,
                        place,
                        [words, str(_HASHER), "--hash", _DATA],
                        _hash_line(place),
                    )
        for place in _PLACES:
            self._printed(
                _REGISTERED,
                _PRINTED_HELP,
                "clean",
                place,
                [FORM, str(_WITH_SIBLING), "--help"],
                _USAGE,
            )
        first_label, first_entry = next(iter(launchers.items()))
        no_range = OLD_FORM.replace(_RANGE, "")
        assert no_range != OLD_FORM, f"the old form names no `{_RANGE.strip()}`"
        for plant in ("clean", "pin"):
            for place in _PLACES:
                command = _with_form(first_entry.command, no_range)
                self._hook(_OLD_NO_RANGE, first_label, shells[0], plant, place, command)
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.outcomes = list(pool.map(_run, self.starts))

    def _next(self, plant: str) -> tuple[Path, Path, dict[str, str]]:
        """A new project with its plant, a new cache path and the environment that names it."""
        number = len(self.starts)
        cache = self.base / "caches" / f"{number:04d}"
        project = _project(self.base / f"p{number:04d}", plant)
        return project, cache, _environment(cache, self.tmpdir)

    def _hook(
        self, form: str, label: str, shell: str, plant: str, place: str, command: str
    ) -> None:
        project, cache, env = self._next(plant)
        env["CLAUDE_PLUGIN_ROOT"] = _root_text(shell, self.root)
        cwd = project if place == "folder" else project / "sub"
        argv = _hook_argv(shell, command, self.root)
        self.starts.append(
            _Start(
                form,
                label,
                shell,
                plant,
                place,
                argv,
                _PAYLOAD,
                cwd,
                env,
                cache,
                project / _MARK,
            )
        )

    def _server(self, form: str, plant: str, place: str, words: list[str]) -> None:
        project, cache, env = self._next(plant)
        cwd = project if place == "folder" else project / "sub"
        argv = [*_server_argv(words, env), "--version"]
        self.starts.append(
            _Start(
                form,
                "search server",
                "",
                plant,
                place,
                argv,
                b"",
                cwd,
                env,
                cache,
                project / _MARK,
            )
        )

    def _printed(
        self,
        form: str,
        label: str,
        plant: str,
        place: str,
        words: list[str],
        expected: bytes,
    ) -> None:
        project, cache, env = self._next(plant)
        cwd = project if place == "folder" else project / "sub"
        argv = [*_printed_argv(words[0], env), *words[1:]]
        self.starts.append(
            _Start(
                form,
                label,
                "",
                plant,
                place,
                argv,
                b"",
                cwd,
                env,
                cache,
                project / _MARK,
                expected,
            )
        )

    def select(self, form: str, **fields: str) -> list[_Outcome]:
        if not self.outcomes:
            _no_uv("every start begins with it")
        return [
            outcome
            for outcome in self.outcomes
            if outcome.start.form == form
            and all(
                getattr(outcome.start, key) == value for key, value in fields.items()
            )
        ]

    def clean(self, outcome: _Outcome) -> _Outcome:
        """The same start in the folder with no plant."""
        (found,) = self.select(
            outcome.start.form,
            command=outcome.start.command,
            shell=outcome.start.shell,
            plant="clean",
            place=outcome.start.place,
        )
        return found


@pytest.fixture(scope="module")
def trap(tmp_path_factory: pytest.TempPathFactory) -> _Trap:
    return _Trap(tmp_path_factory.mktemp("trap"))


def _who(outcome: _Outcome) -> str:
    start = outcome.start
    shell = f" in {start.shell}" if start.shell else ""
    return f"{start.form}, {start.command}{shell}, {start.plant} plant, current folder: the {start.place}"


def _tail(data: bytes) -> str:
    return data.decode("utf-8", "replace").strip()[-300:]


def _answered(outcome: _Outcome) -> bool:
    """The start ran its script: the stand-in's reply, the printed script's line, or the
    server's version line."""
    if outcome.start.shell:
        return outcome.stdout.strip() == _REPLY.encode("utf-8")
    if outcome.start.expected:
        return outcome.stdout.startswith(outcome.start.expected)
    return outcome.stdout.startswith(_SERVER_VERSION)


def _is_printed(outcome: _Outcome) -> bool:
    return outcome.start.command in (_PRINTED_HASH, _PRINTED_HELP)


def _baseline_problems(outcomes: list[_Outcome]) -> list[str]:
    """A start in the folder with no plant that did not answer, or exited non-zero: nothing can be
    compared with it."""
    return [
        f"cannot measure: {_who(outcome)} exited {outcome.returncode} with stdout "
        f"{_tail(outcome.stdout)!r}, stderr {_tail(outcome.stderr)!r}"
        for outcome in outcomes
        if outcome.marked or outcome.returncode != 0 or not _answered(outcome)
    ]


def _planted_problems(outcome: _Outcome, clean: _Outcome) -> list[str]:
    """How a start in front of a plant differs from the same start in a folder with none."""
    problems: list[str] = []
    if outcome.marked:
        problems.append("the planted Python ran")
    if outcome.stdout != clean.stdout:
        problems.append(
            f"stdout {_tail(outcome.stdout)!r} where the clean folder gave {_tail(clean.stdout)!r}"
        )
    if outcome.returncode != clean.returncode:
        problems.append(
            f"exit {outcome.returncode} where the clean folder gave {clean.returncode}"
        )
    if _IMPOSSIBLE_UV.encode("utf-8") in outcome.stderr:
        problems.append(
            f"uv read the planted version request: {_tail(outcome.stderr)!r}"
        )
    return [f"{_who(outcome)}: {problem}" for problem in problems]


# --------------------------------------------------------------- the control: it can see


def test_every_start_had_a_new_empty_uv_cache_of_its_own(trap: _Trap) -> None:
    """A warm cache hid a trap in the research, so no start may find one."""
    outcomes = trap.select(_REGISTERED) + trap.select(_OLD) + trap.select(_OLD_NO_RANGE)
    assert outcomes, "no start was made"
    assert all(outcome.cache_was_new for outcome in outcomes), [
        _who(outcome) for outcome in outcomes if not outcome.cache_was_new
    ]
    caches = [outcome.start.cache for outcome in outcomes]
    assert len(set(caches)) == len(caches), "two starts shared a uv cache"
    # uv made the cache it was given: the variable was read, so no start used the person's cache.
    unused = [
        _who(outcome)
        for outcome in trap.select(_REGISTERED, plant="clean")
        if not outcome.start.cache.is_dir()
    ]
    assert not unused, f"uv did not use the cache it was given: {unused}"


@pytest.mark.parametrize("plant", _PLANTS)
def test_the_old_form_shows_each_plant_s_effect(trap: _Trap, plant: str) -> None:
    """The control. In front of the old form a `.venv` runs; a `.python-version` does nothing,
    because the old form names a Python range, but runs once that range is taken out; a version
    request uv cannot meet prints uv's message and exits 2, or 0 behind a launcher that ends in
    `exit 0`. Any other result means the test cannot see that plant."""
    problems = _baseline_problems(
        [o for o in trap.select(_OLD, plant="clean") if not _is_printed(o)]
    )
    planted = [o for o in trap.select(_OLD, plant=plant) if not _is_printed(o)]
    assert planted, f"no start in front of the {plant} plant"
    for outcome in planted:
        who = f"cannot measure: {_who(outcome)}"
        if plant == "venv":
            if not outcome.marked:
                problems.append(f"{who}: the planted .venv did not run")
        elif plant == "pin":
            problems.extend(_planted_problems(outcome, trap.clean(outcome)))
        else:
            ends_in_zero = outcome.start.command.endswith("`exit 0`")
            expected = 0 if ends_in_zero else 2
            if outcome.marked or _answered(outcome):
                problems.append(f"{who}: the script ran despite the version request")
            if _IMPOSSIBLE_UV.encode("utf-8") not in outcome.stderr:
                problems.append(f"{who}: no message of uv's about the version request")
            if outcome.returncode != expected:
                problems.append(f"{who}: exit {outcome.returncode}, not {expected}")
    if plant == "pin":
        problems.extend(_baseline_problems(trap.select(_OLD_NO_RANGE, plant="clean")))
        reached = trap.select(_OLD_NO_RANGE, plant="pin")
        assert reached, "no start with no Python range in front of the pin"
        problems.extend(
            f"cannot measure: {_who(outcome)}: the planted .python-version did not run"
            for outcome in reached
            if not outcome.marked
        )
    assert not problems, "\n".join(problems)


# ------------------------------------------------------------ what starts by itself, today


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize("plant", _PLANTS)
def test_a_hook_does_not_run_what_a_project_planted(
    trap: _Trap, plant: str, place: str
) -> None:
    """Each distinct hook launcher, as registered, in every shell: in front of the plant it answers
    as it does in a folder with no plant, and the planted code never runs."""
    hooks = [
        o for o in trap.select(_REGISTERED, plant=plant, place=place) if o.start.shell
    ]
    assert hooks, f"no hook start in front of the {plant} plant"
    problems = _baseline_problems([trap.clean(outcome) for outcome in hooks])
    for outcome in hooks:
        problems.extend(_planted_problems(outcome, trap.clean(outcome)))
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize("plant", _PLANTS)
def test_the_search_server_does_not_run_what_a_project_planted(
    trap: _Trap, plant: str, place: str
) -> None:
    """The server as `.mcp.json` declares it, asked for its version: the bundled server's line and
    exit 0, as in a folder with no plant, and the planted code never runs."""
    (outcome,) = trap.select(
        _REGISTERED, command="search server", plant=plant, place=place
    )
    problems = _baseline_problems([trap.clean(outcome)])
    problems.extend(_planted_problems(outcome, trap.clean(outcome)))
    assert not problems, "\n".join(problems)


def test_offline_with_an_empty_cache_the_hooks_and_the_server_start(
    trap: _Trap,
) -> None:
    """Every start is offline, with downloads off and an empty uv cache: in a folder with no plant
    each answers and exits 0, as it does online, the printed scripts included."""
    clean = trap.select(_REGISTERED, plant="clean")
    assert clean, "no start in a clean folder"
    problems = _baseline_problems(clean)
    assert not problems, "\n".join(problems)


# ------------------------------------------------------------------- what the skills print


@pytest.mark.parametrize("plant", _PLANTS)
def test_the_old_printed_form_shows_each_plant_s_effect(
    trap: _Trap, plant: str
) -> None:
    """script-interpreter-isolation#TC-41, the control: in front of the old printed form a `.venv`
    and a `.python-version` run, since it names no Python range, and a version request uv cannot
    meet prints uv's message and exits 2 before the script runs. Any other result means the test
    cannot see that plant."""
    problems = _baseline_problems(
        trap.select(_OLD, command=_PRINTED_HASH, plant="clean")
    )
    planted = trap.select(_OLD, command=_PRINTED_HASH, plant=plant)
    assert planted, f"no printed start in front of the {plant} plant"
    for outcome in planted:
        who = f"cannot measure: {_who(outcome)}"
        if plant in ("venv", "pin"):
            if not outcome.marked:
                problems.append(f"{who}: the planted Python did not run")
        else:
            if outcome.marked or _answered(outcome):
                problems.append(f"{who}: the script ran despite the version request")
            if _IMPOSSIBLE_UV.encode("utf-8") not in outcome.stderr:
                problems.append(f"{who}: no message of uv's about the version request")
            if outcome.returncode != 2:
                problems.append(f"{who}: exit {outcome.returncode}, not 2")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize("plant", _PLANTS)
def test_a_printed_script_does_not_run_what_a_project_planted(
    trap: _Trap, plant: str, place: str
) -> None:
    """script-interpreter-isolation#TC-12, TC-13: a skill script started by the printed form in
    front of the plant prints the hash of the current folder's file, as in a folder with no plant,
    and the planted code never runs. The folder above holds other bytes, so the hash shows the
    script read the session's current folder."""
    (outcome,) = trap.select(
        _REGISTERED, command=_PRINTED_HASH, plant=plant, place=place
    )
    problems = _baseline_problems([trap.clean(outcome)])
    problems.extend(_planted_problems(outcome, trap.clean(outcome)))
    assert not problems, "\n".join(problems)


def test_a_printed_script_that_imports_a_module_beside_it_runs(trap: _Trap) -> None:
    """script-interpreter-isolation#TC-13: the form takes `-E`, not `-I`, so a script that imports
    a module beside it finds it: `validate_register.py --help` prints its usage and exits 0."""
    outcomes = trap.select(_REGISTERED, command=_PRINTED_HELP)
    assert len(outcomes) == len(_PLACES), outcomes
    problems = _baseline_problems(outcomes)
    assert not problems, "\n".join(problems)


def test_a_printed_script_does_not_run_a_module_that_pythonpath_names(
    tmp_path: Path,
) -> None:
    """`-E` keeps the `PYTHON*` variables out: with `PYTHONPATH` naming a folder whose
    `sitecustomize.py` leaves a mark, the printed form hashes the current folder's file and the
    mark is never made. The control: the same start with `-E` taken out makes the mark. No
    `PYTHONSTARTUP` is planted: Python reads it only at an interactive prompt, so no start of a
    script, with or without `-E`, can show its effect."""
    if shutil.which("uv") is None:
        _no_uv("every start begins with it")
    folder = _project(tmp_path / "project", "clean")
    mark = folder / _MARK
    named = _named_by_pythonpath(tmp_path / "named-by-pythonpath", mark)
    without_e = shlex.join(word for word in shlex.split(FORM) if word != "-E")
    marked: dict[str, bool] = {}
    for form in (FORM, without_e):
        env = _environment(tmp_path / f"cache-{len(marked)}", tmp_path)
        env["PYTHONPATH"] = str(named)
        done = subprocess.run(
            [*_printed_argv(form, env), str(_HASHER), "--hash", _DATA],
            capture_output=True,
            cwd=folder,
            env=env,
            timeout=120,
            check=False,
        )
        assert done.returncode == 0 and done.stdout.startswith(_hash_line("folder")), (
            f"{form}: exit {done.returncode}, {_tail(done.stdout)!r}, {_tail(done.stderr)!r}"
        )
        marked[form] = mark.exists()
        mark.unlink(missing_ok=True)
    assert marked[without_e], (
        "cannot measure: without -E the PYTHONPATH plant did not run"
    )
    assert not marked[FORM], f"{FORM} ran the sitecustomize.py that PYTHONPATH names"


@pytest.mark.skipif(
    os.name == "nt",
    reason="uv also finds Pythons in the Windows registry, which no folder can hide",
)
def test_with_no_suitable_python_and_no_download_a_printed_script_stops_with_uv_s_message(
    tmp_path: Path,
) -> None:
    """script-interpreter-isolation#TC-39: uv alone on PATH, an empty folder for uv's own Pythons,
    downloads off, offline: the printed form exits 2 with uv's message about Python 3.11, and the
    script prints nothing, so no older Python ran it."""
    uv = shutil.which("uv")
    if uv is None:
        _no_uv("every start begins with it")
    only_uv = tmp_path / "only-uv"
    only_uv.mkdir()
    (only_uv / "uv").symlink_to(Path(uv).resolve())
    no_python = tmp_path / "no-python"
    no_python.mkdir()
    folder = _project(tmp_path / "project", "clean")
    env = _environment(tmp_path / "cache", tmp_path)
    env.update({"PATH": str(only_uv), "UV_PYTHON_INSTALL_DIR": str(no_python)})
    done = subprocess.run(
        [*_printed_argv(FORM, env), str(_HASHER), "--hash", _DATA],
        capture_output=True,
        cwd=folder,
        env=env,
        timeout=120,
        check=False,
    )
    stderr = done.stderr.decode("utf-8", "replace")
    assert done.returncode == 2, f"exit {done.returncode}: {stderr!r}"
    assert "No interpreter found for Python ~=3.11" in stderr, stderr
    assert done.stdout == b"", done.stdout


# ------------------------------------------------------------------ the server's real work


def _ask(
    proc: "subprocess.Popen[bytes]",
    replies: "queue.Queue[bytes]",
    message: dict[str, Any],
    deadline: float,
) -> dict[str, Any] | None:
    """Send one message; for a request, wait for the reply that carries its id."""
    assert proc.stdin is not None
    proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
    proc.stdin.flush()
    if "id" not in message:
        return None
    while True:
        line = replies.get(timeout=max(0.1, deadline - time.monotonic()))
        reply = cast(dict[str, Any], json.loads(line))
        if reply.get("id") == message["id"]:
            return reply


def test_the_search_server_finds_a_file_in_the_current_folder(tmp_path: Path) -> None:
    """The server, started with the declared arguments in a folder that holds one known file, is
    asked to find it: its answer names the file, so it indexes the session's current folder."""
    if shutil.which("uv") is None:
        _no_uv("the server starts with it")
    folder = tmp_path / "project"
    folder.mkdir()
    known = "trap-test-known-file.txt"
    (folder / known).write_text("needle\n", encoding="utf-8")
    env = _environment(tmp_path / "cache", tmp_path)
    # The server writes a log for each start; it goes to the test's folder, not the person's.
    env["XDG_STATE_HOME"] = str(tmp_path / "state")
    if os.name == "nt":
        env["LOCALAPPDATA"] = str(tmp_path / "state")
    errors = (tmp_path / "server-stderr.txt").open("wb")
    proc = subprocess.Popen(
        _server_argv(_server_words(), env),
        cwd=folder,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=errors,
    )
    replies: queue.Queue[bytes] = queue.Queue()

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            replies.put(line)

    threading.Thread(target=pump, daemon=True).start()
    deadline = time.monotonic() + 90
    answer = ""
    try:
        started = _ask(
            proc,
            replies,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "trap-test", "version": "0"},
                },
            },
            deadline,
        )
        assert started is not None and "result" in started, started
        _ask(
            proc,
            replies,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            deadline,
        )
        number = 2
        # The first search can come before the folder is indexed: ask again until the deadline.
        while known not in answer and time.monotonic() < deadline:
            found = _ask(
                proc,
                replies,
                {
                    "jsonrpc": "2.0",
                    "id": number,
                    "method": "tools/call",
                    "params": {
                        "name": "find_files",
                        "arguments": {"query": "trap-test-known"},
                    },
                },
                deadline,
            )
            answer = json.dumps(found)
            number += 1
    finally:
        assert proc.stdin is not None
        proc.stdin.close()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=30)
        errors.close()
    stderr = (tmp_path / "server-stderr.txt").read_bytes()
    assert known in answer, (
        f"the server did not name the file: {answer[:500]!r}; stderr {_tail(stderr)!r}"
    )


# ----------------------------------------------------------- two guards, no Python, the form


def test_two_guards_started_at_once_on_one_empty_cache_both_answer(
    tmp_path: Path,
) -> None:
    """A shell call starts both guards at once, and on a first call they share one empty uv cache:
    each must still answer."""
    if shutil.which("uv") is None:
        _no_uv("every start begins with it")
    shells = _shells()
    assert shells, "no shell the host may use is on this machine"
    guards = [entry for entry in _hook_entries() if entry.script in (_DRAIN, _PREFIX)]
    assert sorted(entry.script for entry in guards) == sorted((_DRAIN, _PREFIX)), guards
    root = _stand_in_root(tmp_path / "stand-in", _DRAIN, _PREFIX)
    cache = tmp_path / "one-cache"
    assert not cache.exists()
    env = _environment(cache, tmp_path)
    env["CLAUDE_PLUGIN_ROOT"] = _root_text(shells[0], root)
    procs = [
        subprocess.Popen(
            _hook_argv(shells[0], entry.command, root),
            cwd=tmp_path,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for entry in guards
    ]
    results = [proc.communicate(_PAYLOAD, timeout=120) for proc in procs]
    for entry, proc, (stdout, stderr) in zip(guards, procs, results, strict=True):
        assert proc.returncode == 0, (
            f"{entry.name}: exit {proc.returncode}, {_tail(stderr)!r}"
        )
        assert stdout.strip() == _REPLY.encode("utf-8"), (
            f"{entry.name}: {_tail(stdout)!r}"
        )


@pytest.mark.skipif(
    os.name == "nt",
    reason="uv also finds Pythons in the Windows registry, which no folder can hide",
)
@pytest.mark.parametrize(("script", "code"), [(_DRAIN, 0), (_NUDGE, 2)])
def test_with_no_suitable_python_and_no_download_a_hook_stops_with_uv_s_message(
    script: str, code: int, tmp_path: Path
) -> None:
    """uv alone on PATH, an empty folder for uv's own Pythons, downloads off, offline: uv exits 2 with
    its message about Python 3.11, and the hook runs nothing. Before a tool call a 2 would refuse the
    call, so the guard's command ends with 0. The nudge's passes the 2 on, at a session's start."""
    uv = shutil.which("uv")
    if uv is None:
        _no_uv("every start begins with it")
    shell = _shells()[0]
    (hook,) = [entry for entry in _hook_entries() if entry.script == script]
    root = _stand_in_root(tmp_path / "stand-in", script)
    argv = _hook_argv(shell, hook.command, root)
    only_uv = tmp_path / "only-uv"
    only_uv.mkdir()
    (only_uv / "uv").symlink_to(Path(uv).resolve())
    no_python = tmp_path / "no-python"
    no_python.mkdir()
    env = _environment(tmp_path / "cache", tmp_path)
    env.update(
        {
            "PATH": str(only_uv),
            "UV_PYTHON_INSTALL_DIR": str(no_python),
            "CLAUDE_PLUGIN_ROOT": _root_text(shell, root),
        }
    )
    done = subprocess.run(
        argv,
        input=_PAYLOAD,
        capture_output=True,
        cwd=tmp_path,
        env=env,
        timeout=120,
        check=False,
    )
    stderr = done.stderr.decode("utf-8", "replace")
    assert done.returncode == code, f"exit {done.returncode}: {stderr!r}"
    assert "No interpreter found for Python ~=3.11" in stderr, stderr
    assert _REPLY.encode("utf-8") not in done.stdout, done.stdout


# --------------------------------------------------------------- the flow check's parser

_FLOW_SCRIPTS = _CORE.parent / "operations" / "skills" / "flow-mapping" / "scripts"
# A helper with no dependencies in place of the real one, whose first run downloads its grammars.
_SMALL_HELPER = (
    '# /// script\n# requires-python = ">=3.11"\n# dependencies = []\n# ///\n'
    "import sys\nsys.stdout.buffer.write(b'the small helper ran\\n')\n"
)


def _code_index(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    # The index imports a sibling script.
    monkeypatch.setattr(sys, "path", [str(_FLOW_SCRIPTS), *sys.path])
    name = "code_index_under_trap"
    spec = importlib.util.spec_from_file_location(name, _FLOW_SCRIPTS / "code_index.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # A dataclass resolves its module through sys.modules; the entry goes when the test ends.
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


def _small_helper(code_index: ModuleType, uv: str, tmp_path: Path) -> dict[str, str]:
    """The small helper written and locked under `tmp_path`, as the words of `helper_command`
    that name the real helper and its folder, each mapped to the small one's."""
    helper = tmp_path / "helper" / code_index.HELPER.name
    helper.parent.mkdir()
    helper.write_text(_SMALL_HELPER, encoding="utf-8", newline="\n")
    locked = subprocess.run(
        [uv, "lock", "--script", str(helper)],
        capture_output=True,
        env=_environment(tmp_path / "lock-cache", tmp_path),
        timeout=120,
        check=False,
    )
    assert locked.returncode == 0, _tail(locked.stderr)
    return {
        str(code_index.HELPER): str(helper),
        str(code_index.HELPER.parent): str(helper.parent),
    }


def test_the_flow_check_s_parser_does_not_run_what_a_project_planted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """script-interpreter-isolation#TC-26: the command `code_index.helper_command` builds starts
    from a project with a planted `.venv`, with a small helper of no dependencies in place of the
    real one: the helper answers as it does in a folder with no plant, and the planted code never
    runs. The control: the same command without `--directory` runs the planted `.venv`."""
    uv = shutil.which("uv")
    if uv is None:
        _no_uv("the helper starts with it")
    code_index = _code_index(monkeypatch)
    swap = _small_helper(code_index, uv, tmp_path)
    helper = swap[str(code_index.HELPER)]
    outcomes: dict[tuple[str, str], subprocess.CompletedProcess[bytes]] = {}
    marks: dict[tuple[str, str], bool] = {}
    for plant in ("clean", "venv"):
        project = _project(tmp_path / f"project-{plant}", plant)
        shipped = cast(list[str], code_index.helper_command(uv, project, ["go"]))
        command = [swap.get(word, word) for word in shipped]
        assert command.count(helper) == 1, command
        at = command.index("--directory") if "--directory" in command else None
        control = command if at is None else command[:at] + command[at + 2 :]
        for form, argv in ((_REGISTERED, command), (_OLD, control)):
            cache = tmp_path / "caches" / f"{plant}-{form}"
            outcomes[form, plant] = subprocess.run(
                argv,
                capture_output=True,
                cwd=project,
                env=_environment(cache, tmp_path),
                timeout=120,
                check=False,
            )
            marks[form, plant] = (project / _MARK).exists()
            if (project / _MARK).exists():
                (project / _MARK).unlink()
    problems = [
        f"cannot measure: {form} in the folder with no plant exited {done.returncode}: "
        f"{_tail(done.stderr)!r}"
        for (form, plant), done in outcomes.items()
        if plant == "clean"
        and (done.returncode or done.stdout != b"the small helper ran\n")
    ]
    if not marks[_OLD, "venv"]:
        problems.append(
            "cannot measure: without `--directory` the planted .venv did not run"
        )
    planted, clean = outcomes[_REGISTERED, "venv"], outcomes[_REGISTERED, "clean"]
    if marks[_REGISTERED, "venv"]:
        problems.append("the helper's command ran the planted .venv")
    if (planted.returncode, planted.stdout) != (clean.returncode, clean.stdout):
        problems.append(
            f"in front of the plant: exit {planted.returncode}, {_tail(planted.stdout)!r}"
        )
    assert not problems, "\n".join(problems)


def test_the_flow_check_s_parser_does_not_run_a_module_that_pythonpath_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`code_index._bounded_run`, which starts the helper, keeps the `PYTHON*` variables out of
    it: with `PYTHONPATH` naming a folder whose `sitecustomize.py` leaves a mark, the command
    `helper_command` builds, the small helper in place of the real one, answers and the mark is
    never made. The control: the same command started with the same variables as they are makes
    the mark."""
    uv = shutil.which("uv")
    if uv is None:
        _no_uv("the helper starts with it")
    code_index = _code_index(monkeypatch)
    swap = _small_helper(code_index, uv, tmp_path)
    project = _project(tmp_path / "project", "clean")
    mark = project / _MARK
    environment = _environment(tmp_path / "cache", tmp_path)
    environment["PYTHONPATH"] = str(
        _named_by_pythonpath(tmp_path / "named-by-pythonpath", mark)
    )
    # The helper starts with this process's variables and in its folder: set both to the trap's,
    # the plant included.
    for name in [name for name in os.environ if name not in environment]:
        monkeypatch.delenv(name)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(project)
    shipped = cast(list[str], code_index.helper_command(uv, project, ["go"]))
    command = [swap.get(word, word) for word in shipped]
    returncode, stdout, stderr = cast(
        tuple[int, bytes, bytes],
        code_index._bounded_run(command),  # pyright: ignore[reportPrivateUsage]
    )
    marked = mark.exists()
    mark.unlink(missing_ok=True)
    control = subprocess.run(
        command, capture_output=True, env=environment, timeout=120, check=False
    )
    assert control.returncode == 0 and mark.exists(), (
        f"cannot measure: with PYTHONPATH as it is the helper exited {control.returncode} "
        f"and the plant {'ran' if mark.exists() else 'did not run'}: {_tail(control.stderr)!r}"
    )
    assert (returncode, stdout) == (0, b"the small helper ran\n"), (
        f"exit {returncode}, {_tail(stdout)!r}, {_tail(stderr)!r}"
    )
    assert not marked, (
        "the helper's start ran the sitecustomize.py that PYTHONPATH names"
    )


@pytest.mark.parametrize("validator", ["validate_flow_map.py", "validate_register.py"])
def test_the_validators_probe_runs_do_not_run_a_module_that_pythonpath_names(
    tmp_path: Path, validator: str
) -> None:
    """A flow validator's `--probe-stamps`, started in the printed form, starts the probe checker
    and, through it, the validator again for every probe pair, each with the Python that runs the
    validator and the variables as they are; each of those starts takes `-E`. With `PYTHONPATH`
    naming a folder whose `sitecustomize.py` leaves a mark, the run passes and the mark is never
    made. The control: that Python started without `-E` makes the mark."""
    if shutil.which("uv") is None:
        _no_uv("every start begins with it")
    folder = _project(tmp_path / "project", "clean")
    mark = folder / _MARK
    env = _environment(tmp_path / "cache", tmp_path)
    env["PYTHONPATH"] = str(
        _named_by_pythonpath(tmp_path / "named-by-pythonpath", mark)
    )
    script = str(_FLOW_SCRIPTS / validator)
    without_e = shlex.join(word for word in shlex.split(FORM) if word != "-E")
    control = subprocess.run(
        [*_printed_argv(without_e, env), script, "--help"],
        capture_output=True,
        cwd=folder,
        env=env,
        timeout=120,
        check=False,
    )
    assert control.returncode == 0 and mark.exists(), (
        f"cannot measure: without -E the start exited {control.returncode} and the plant "
        f"{'ran' if mark.exists() else 'did not run'}: {_tail(control.stderr)!r}"
    )
    mark.unlink()
    # Every probe pair runs in this one call: test_flow_mapping.py says why it gets minutes.
    done = subprocess.run(
        [*_printed_argv(FORM, env), script, "--probe-stamps"],
        capture_output=True,
        cwd=folder,
        env=env,
        timeout=10 * 60,
        check=False,
    )
    assert done.returncode == 0 and b"probe manifest: PASS" in done.stdout, (
        f"exit {done.returncode}, {_tail(done.stdout)!r}, {_tail(done.stderr)!r}"
    )
    assert not mark.exists(), (
        f"{validator} --probe-stamps ran the sitecustomize.py that PYTHONPATH names "
        f"{len(mark.read_text(encoding='utf-8').splitlines())} time(s)"
    )


def _hook_form_findings(file_name: str, data: dict[str, Any]) -> list[str]:
    """Each hook entry that does not start with the form, or starts `uv run` anywhere."""
    return [
        f"{entry.name}: starts {entry.command[:60]!r}"
        for entry in _entries_of(file_name, data)
        if not entry.command.startswith(f"{HOOK_FORM} ") or "uv run" in entry.command
    ]


def _server_form_findings(file_name: str, data: dict[str, Any]) -> list[str]:
    """Each server whose command and arguments do not start with the form's words, or that has
    `uv` followed by `run` anywhere."""
    findings: list[str] = []
    for name, server in cast(dict[str, dict[str, Any]], data["mcpServers"]).items():
        words = [
            str(server["command"]),
            *(str(word) for word in server.get("args", [])),
        ]
        pairs = list(zip(words, words[1:], strict=False))
        if tuple(words[: len(FORM_WORDS)]) != FORM_WORDS or ("uv", "run") in pairs:
            findings.append(
                f"{file_name}: server {name}: starts {' '.join(words[:6])!r}"
            )
    return findings


def _commands_anywhere(node: Any) -> int:
    """Every object with a `command` key, at any depth: the second count of what the scans read."""
    if isinstance(node, dict):
        mapping = cast(dict[str, Any], node)
        own = 1 if isinstance(mapping.get("command"), str) else 0
        return own + sum(_commands_anywhere(value) for value in mapping.values())
    if isinstance(node, list):
        return sum(_commands_anywhere(item) for item in cast(list[Any], node))
    return 0


def _server_scan(core: Path) -> list[str]:
    """The form findings of the server declaration of the Core folder `core`, after checking that
    the scan read its one server."""
    path = server_file(core)
    servers = _load(path)
    assert (
        len(cast(dict[str, Any], servers["mcpServers"]))
        == _commands_anywhere(servers)
        == 1
    ), f"{path.name}: not one server, or a command outside it"
    return _server_form_findings(path.name, servers)


def test_every_hook_and_the_server_start_with_the_form() -> None:
    """What starts by itself begins with the form of `script_form.py`. The scans read every
    command in the hooks files and the server's declaration, counted a second way."""
    findings: list[str] = []
    for path in _hook_files():
        data = _load(path)
        read = len(_entries_of(path.name, data))
        assert read > 0 and read == _commands_anywhere(data), (
            f"{path.name}: the scan read {read} hook commands of {_commands_anywhere(data)}"
        )
        findings.extend(_hook_form_findings(path.name, data))
    findings.extend(_server_scan(_CORE))
    assert not findings, "\n".join(findings)


def _core_copy(folder: Path, named: str, words: list[str]) -> Path:
    """Core's two manifests and `.mcp.json`, copied to `folder`, with both manifests naming the
    file `named`, which declares the server with `words`."""
    for name in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        manifest = _load(_CORE / name)
        manifest["mcpServers"] = f"./{named}"
        (folder / name).parent.mkdir(parents=True)
        (folder / name).write_text(json.dumps(manifest), encoding="utf-8")
    (folder / ".mcp.json").write_bytes(_MCP_JSON.read_bytes())
    servers = _load(_MCP_JSON)
    servers["mcpServers"]["fff"]["command"] = words[0]
    servers["mcpServers"]["fff"]["args"] = words[1:]
    (folder / named).parent.mkdir(parents=True, exist_ok=True)
    (folder / named).write_text(json.dumps(servers), encoding="utf-8")
    return folder


def test_the_server_file_the_manifests_name_is_the_one_scanned(tmp_path: Path) -> None:
    """The hosts load the file the manifests' `mcpServers` key names. Both manifests pointed at
    another file that declares the server in the old form, `.mcp.json` left as it is: the scan
    names that file. The control: the same file in the form passes."""
    words = _server_words()
    planted = _core_copy(
        tmp_path / "planted", "hooks/servers.json", _server_with_form(words, OLD_FORM)
    )
    findings = _server_scan(planted)
    assert len(findings) == 1 and "servers.json: server fff" in findings[0], findings
    clean = _core_copy(
        tmp_path / "clean", "hooks/servers.json", _server_with_form(words, FORM)
    )
    assert _server_scan(clean) == []


def test_without_uv_a_ci_run_fails_and_a_run_elsewhere_skips(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A trap step whose tests all skipped measured nothing, so in CI, where uv runs the step, a
    missing uv fails; on a person's machine it skips with its reason. A helper that returns in
    CI fails the case too ("DID NOT RAISE")."""
    monkeypatch.setenv("CI", "true")
    try:
        with pytest.raises(pytest.fail.Exception):
            _no_uv("every start begins with it")
    except pytest.skip.Exception:
        pytest.fail(
            "in CI a missing uv skipped: the step would read green, having started nothing"
        )
    monkeypatch.delenv("CI")
    with pytest.raises(pytest.skip.Exception):
        _no_uv("every start begins with it")


def test_a_planted_old_form_in_a_hooks_file_is_named() -> None:
    """The scan fires: in a copy of `hooks.json` with every entry in the form, the one entry
    turned back into the old form is named, and no other."""
    data = _load(_HOOKS_JSON)
    for groups in cast(dict[str, list[dict[str, Any]]], data["hooks"]).values():
        for group in groups:
            for hook in cast(list[dict[str, Any]], group["hooks"]):
                hook["command"] = _with_form(str(hook["command"]), FORM)
    assert _hook_form_findings("hooks.json", data) == []
    groups = cast(dict[str, list[dict[str, Any]]], data["hooks"])["PreToolUse"]
    hook = cast(list[dict[str, Any]], groups[0]["hooks"])[0]
    hook["command"] = _with_form(str(hook["command"]), OLD_FORM)
    findings = _hook_form_findings("hooks.json", data)
    assert len(findings) == 1 and _DRAIN in findings[0], findings


def test_a_planted_old_form_in_the_server_declaration_is_named() -> None:
    """The scan fires on the server too: its words in the form pass, in the old form are named."""
    data = _load(server_file(_CORE))
    server = cast(dict[str, Any], data["mcpServers"]["fff"])
    words = [str(server["command"]), *(str(word) for word in server["args"])]
    for form, expected in ((FORM, 0), (OLD_FORM, 1)):
        planted = _server_with_form(words, form)
        server["command"], server["args"] = planted[0], planted[1:]
        findings = _server_form_findings(".mcp.json", data)
        assert len(findings) == expected, (form, findings)
    assert "server fff" in findings[0], findings


# ------------------------------------------------------------- the oldest uv, written down

_DOCUMENTS_WITH_OLDEST_UV = (
    _REPO_ROOT / "README.md",
    _CORE / "README.md",
    _REPO_ROOT / "SECURITY.md",
    _REPO_ROOT / "docs" / "faq.md",
)
_OR_NEWER = re.compile(r"\b(\d+\.\d+\.\d+) or newer\b")
_NAMES_UV = re.compile(r"\buv\b")


def _stated_oldest_uv(text: str) -> list[str]:
    """Every three-part version followed by "or newer" on a line that names uv."""
    return [
        match.group(1)
        for line in text.splitlines()
        if _NAMES_UV.search(line)
        for match in _OR_NEWER.finditer(line)
    ]


def test_the_documents_name_the_oldest_uv_that_the_form_needs() -> None:
    """README, Core's README, `SECURITY.md` and the FAQ each name the oldest uv, and it is the one
    `script_form.py` holds: an older uv reads `python` in the form as a package and exits 1."""
    for path in _DOCUMENTS_WITH_OLDEST_UV:
        stated = _stated_oldest_uv(path.read_text(encoding="utf-8"))
        where = path.relative_to(_REPO_ROOT)
        assert stated, f"{where} names no oldest uv, so nothing was checked"
        assert set(stated) == {OLDEST_UV}, f"{where}: {stated}, not {OLDEST_UV}"


def test_a_document_that_names_another_oldest_uv_is_found() -> None:
    """The check fires: README with one other number beside its own reads as two numbers."""
    text = (_REPO_ROOT / "README.md").read_text(encoding="utf-8")
    planted = text.replace(f"{OLDEST_UV} or newer", "0.5.25 or newer", 1)
    assert planted != text, "README names no oldest uv to plant over"
    assert set(_stated_oldest_uv(planted)) >= {"0.5.25"}, _stated_oldest_uv(planted)
