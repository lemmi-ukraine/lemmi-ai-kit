"""No script and no command of the kit starts the program that a repository names as git's file monitor.

Git asks such a program which files changed, before it reads its list of them, and believes the answer. The
setting `core.fsmonitor` that names it lies in the repository: whoever packed a folder with its `.git`
chose it. An empty value on the command line, `-c core.fsmonitor=`, switches it off for one call. Each
place in a shipped Python file that starts git has it, but for a few that a list names. Three things are
held here, and a fourth of another program that a repository can name:

- The scan reads those files and finds each place by its `find_program("git")`, the only way a start of
  the kit names git (tests/test_program_lookup.py). A place without the switch stands in `EXCEPTIONS`,
  with the command that is written right there and why it needs none. A count of the same words in the
  text, taken apart from the scan, says that it saw every place.
- The twelve scripts and commands that had no switch before, and `service-index`, which had another
  spelling, are each started in a repository whose settings name a program. The control asks git once more
  what the script asked, without the switch, and the program runs. The others have such a test of their own.
- What a clone holds only in part is still fetched, which can start a program as well. The hooks switch
  that off too, because they run unasked and a list of files is all they need. Of the twelve, eight compare
  with another version or read the history, which such a clone has to fetch: `review_core.py`,
  `pre_switch_backup.py`, `landing_gate.py`, `audit_cleanup_targets.py`, `buffer_table.py`,
  `drain_audit.py`, `cite-check` and `publish-check`. The second and the third are not run in such a
  clone here. The other four, `mutant_run.py`,
  `memory_routing_join.py`, the check of the instruction files and the share of usage counts, ask for a
  list alone. There git fetches a folder that a sparse index holds as one entry, where its object is
  missing, and the answer that they get so today stays. `mutant_run.py` also reads a file as it stood at a
  commit that a person names, and fetches nothing for it (`test_mutant_run_versions.py`).
- With `log.showSignature` on, `git log` and `git reflog show` check the signature of each commit, by the
  program that `gpg.program` names in the repository. Each place that writes one of the two has
  `--no-show-signature`.
"""

from __future__ import annotations

import ast
import json
import re
import shlex
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple, cast

import pytest
from test_git_hook_environment import (
    _CASES,  # pyright: ignore[reportPrivateUsage]
    _CLEAN_UP,  # pyright: ignore[reportPrivateUsage]
    _CORE_SKILLS,  # pyright: ignore[reportPrivateUsage]
    _PASSES,  # pyright: ignore[reportPrivateUsage]
    _REVIEW,  # pyright: ignore[reportPrivateUsage]
    _asked,  # pyright: ignore[reportPrivateUsage]
    _Case,  # pyright: ignore[reportPrivateUsage]
    _environment,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _holding,  # pyright: ignore[reportPrivateUsage]
    _kit,  # pyright: ignore[reportPrivateUsage]
    _run,  # pyright: ignore[reportPrivateUsage]
    _script,  # pyright: ignore[reportPrivateUsage]
    _write,  # pyright: ignore[reportPrivateUsage]
)
from test_program_lookup import (
    _listed_surface,  # pyright: ignore[reportPrivateUsage]
)

_ROOT = Path(__file__).resolve().parents[1]
GIT = "git"
# One spelling for every place, the hooks' own.
SWITCH = ("-c", "core.fsmonitor=")

# --- the places that start git ------------------------------------------------------------------


class Place(NamedTuple):
    """One `find_program("git")`: where it is, whether the switch stands before the command, and the
    command, where that is written at the place itself."""

    path: str
    function: str
    line: int
    switched: bool
    command: str


def _options(words: Sequence[str | None]) -> tuple[bool, str]:
    """What the words after the program say: whether the switch is among git's own options, and the first
    word that is none, the command. A word that the scan cannot read ends the look."""
    switched, at = False, 0
    while at < len(words):
        word = words[at]
        if word in ("-c", "-C"):
            switched = switched or tuple(words[at : at + 2]) == SWITCH
            at += 2
        elif word is not None and word.startswith("-"):
            at += 1
        else:
            return switched, word or ""
    return switched, ""


class _Reading:
    """The places of one module. A name stands for the one value that it is given in a function around
    the place, or in the module."""

    def __init__(self, path: str, source: str) -> None:
        self.path = path
        self.tree = ast.parse(source)
        self.parents = {
            child: node
            for node in ast.walk(self.tree)
            for child in ast.iter_child_nodes(node)
        }

    def _around(self, node: ast.AST) -> list[ast.FunctionDef | ast.ClassDef]:
        found: list[ast.FunctionDef | ast.ClassDef] = []
        while (above := self.parents.get(node)) is not None:
            if isinstance(above, (ast.FunctionDef, ast.ClassDef)):
                found.append(above)
            node = above
        return found

    def _value(self, place: ast.AST, expression: ast.expr) -> ast.expr | None:
        if not isinstance(expression, ast.Name):
            return expression
        for scope in (*self._around(place), self.tree):
            given = [
                node.value
                for node in ast.walk(scope)
                if isinstance(node, ast.Assign)
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == expression.id
            ]
            if given:
                return given[0] if len(given) == 1 else None
        return None

    def _word(self, place: ast.AST, expression: ast.expr) -> str | None:
        value = self._value(place, expression)
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            return value.value
        return None

    def _words(self, place: ast.AST, elements: Sequence[ast.expr]) -> list[str | None]:
        words: list[str | None] = []
        for element in elements:
            if isinstance(element, ast.Starred):
                value = self._value(place, element.value)
                known = isinstance(value, (ast.List, ast.Tuple))
                words += self._words(place, value.elts) if known else [None]
            else:
                words.append(self._word(place, element))
        return words

    def places(self) -> list[Place]:
        """Every start of git, and every program whose name the scan cannot read, which may be git."""
        found: list[Place] = []
        for node in ast.walk(self.tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "find_program"
            ):
                continue
            program = self._word(node, node.args[0])
            if program not in (GIT, None):
                continue
            around, switched, command = self.parents[node], False, ""
            if (
                program == GIT
                and isinstance(around, (ast.List, ast.Tuple))
                and around.elts[0] is node
            ):
                switched, command = _options(self._words(node, around.elts[1:]))
            names = reversed([scope.name for scope in self._around(node)])
            found.append(
                Place(self.path, ".".join(names), node.lineno, switched, command)
            )
        return found

    def logs_that_check_signatures(self) -> list[int]:
        """The lines with a `log` or a `reflog` in a function, or a module, that never names the option."""
        found: list[int] = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Constant) and node.value in ("log", "reflog"):
                scope = (*self._around(node), self.tree)[0]
                words = [
                    each.value
                    for each in ast.walk(scope)
                    if isinstance(each, ast.Constant)
                ]
                if "--no-show-signature" not in words:
                    found.append(node.lineno)
        return sorted(found)


_PLANT = """\
GIT = "git"
OURS = ("-c", "core.fsmonitor=", "-c", "a.b=c")
OTHER = ("-c", "core.fsmonitor=false")


def on(folder, *args):
    run([find_program("git"), "-c", "core.fsmonitor=", *args])  # on
    run((find_program(GIT), "--no-optional-locks", *OURS, "-C", folder, "log"))  # on log
    run([find_program("uv"), "run", "git", "status"])


def off(folder, given, *args):
    run([find_program("git"), *args])  # off
    run([find_program("git"), "-C", folder, "status"])  # off status
    run([find_program("git"), *OTHER, "status"])  # off status
    run([find_program("git"), "grep", "-c", "core.fsmonitor="])  # off grep
    run([find_program("git"), *args, "-c", "core.fsmonitor="])  # off
    question = ("rev-parse", "HEAD")

    def answer():
        run([find_program(GIT), *question])  # off rev-parse

    program = find_program("git")  # off
    run([program, "-c", "core.fsmonitor=", "status"])
    run([find_program(given), "status"])  # off
"""


def test_the_scan_reads_each_planted_place_as_what_it_is() -> None:
    """The guard, fired: another spelling, an option of the command, and a start that the scan cannot
    follow are each a place without the switch."""
    expected = {
        number: mark.split()
        for number, line in enumerate(_PLANT.splitlines(), start=1)
        for _, sign, mark in [line.partition("  # ")]
        if sign
    }
    found = {
        place.line: ["on" if place.switched else "off", *place.command.split()]
        for place in _Reading("PLANT", _PLANT).places()
    }
    assert len(expected) == 10 and found == expected


_SCRIPTS = "plugins/{}/skills/{}/scripts/{}.py"
_PACKAGE = "plugins/core/src/lemmi_ai_kit/{}.py"
_DRAIN_SCRIPTS = ("learning", "learning-consolidator")
_FLOW = ("operations", "flow-mapping")


class Exempt(NamedTuple):
    """Why a place needs no switch: the command written there, `reason`, and the run that shows it, a
    name in `_CASES` or `_PASSES`; none where no stranger's repository is asked."""

    command: str
    reason: str
    run: str = ""


_ASKS_FOR_FOLDERS = "asks where the git folder lies, and git reads no list of files"
EXCEPTIONS: dict[tuple[str, str], Exempt] = {
    # One function, of which five files hold a copy.
    **{
        (path, "another_git_dir.answer"): Exempt("rev-parse", _ASKS_FOR_FOLDERS, run)
        for path, run in {
            _PACKAGE.format("checks"): "lint instructions",
            _SCRIPTS.format(*_DRAIN_SCRIPTS, "buffer_table"): "buffer_table",
            _SCRIPTS.format(*_DRAIN_SCRIPTS, "drain_audit"): "drain_audit",
            _SCRIPTS.format(*_FLOW, "flow_support"): "validate_register",
            _SCRIPTS.format(*_FLOW, "verify_no_code_change"): "verify_no_code_change",
        }.items()
    },
    (_PACKAGE.format("body_lint"), "_git_common_dir"): Exempt(
        "rev-parse", _ASKS_FOR_FOLDERS, "lint body"
    ),
    (_SCRIPTS.format(*_FLOW, "validate_register"), "_ls_tree_finds"): Exempt(
        "ls-tree",
        "lists the files of a commit, not those of the index",
        "validate_register",
    ),
    (_SCRIPTS.format(*_FLOW, "verify_no_code_change"), "main"): Exempt(
        "show", "prints one file of a commit", "verify_no_code_change"
    ),
    (_SCRIPTS.format(*_FLOW, "flow_support"), "probe_project"): Exempt(
        "", "works in a repository of its own, which it makes in a temporary folder"
    ),
    (_PACKAGE.format("hook_check"), "shell"): Exempt(
        "",
        "starts no git: Git's own shell is looked for in the folder that git lies in",
    ),
    (
        _SCRIPTS.format("core", "post-task-review", "mutant_run"),
        "Runner.choose_interpreter",
    ): Exempt("", "starts the Python that `--python` names"),
}


@pytest.mark.whole_surface
def test_every_start_of_git_switches_the_file_monitor_off_or_says_why_not() -> None:
    """A second place in a function that stands in the list is one too many: its reason is the first's."""
    named = re.compile(r'find_program\((?:"git"|GIT|given)\)')
    sources = {
        path: source
        for path in _listed_surface()
        if "find_program(" in (source := (_ROOT / path).read_text(encoding="utf-8"))
    }
    places = [
        place
        for path, source in sources.items()
        for place in _Reading(path, source).places()
    ]
    assert len(places) == sum(len(named.findall(text)) for text in sources.values())
    without = [
        (place.path, place.function, place.command)
        for place in places
        if not place.switched
    ]
    assert sorted(without) == sorted(
        (*key, each.command) for key, each in EXCEPTIONS.items()
    ), (
        'write "-c", "core.fsmonitor=" right behind find_program("git"); a place that needs no '
        "switch goes into EXCEPTIONS with its reason"
    )
    assert all(each.reason for each in EXCEPTIONS.values())


def test_the_look_at_logs_sees_one_without_the_option() -> None:
    """The guard, fired."""
    source = (
        'def good(ask):\n    ask("log", "--no-show-signature", "-1")\n\n\n'
        'def bad(ask):\n    ask("log", "-1")\n    ask("reflog", "show")\n'
    )
    assert _Reading("PLANT", source).logs_that_check_signatures() == [6, 7]


@pytest.mark.whole_surface
def test_no_read_of_the_history_starts_the_program_that_checks_signatures() -> None:
    found = {
        path: lines
        for path in _listed_surface()
        if path.endswith(".py")
        and (
            lines := _Reading(
                path, (_ROOT / path).read_text(encoding="utf-8")
            ).logs_that_check_signatures()
        )
    }
    assert found == {}, (
        'write "--no-show-signature" behind "log" and behind "reflog", "show"'
    )


# --- the scripts in a repository that names a program --------------------------------------------

_MUTANT = '[[mutant]]\nid = "{}"\nfile = "a.py"\nold = "1"\nnew = "{}"\nreason = "x"\n'
_NO_ID = "0" * 40
# What a run needs to come to the first list of files that its script asks git for.
_STARTS: dict[str, _Case] = {
    "review_core": _REVIEW,
    "pre_switch_backup": _Case(
        {"a.py": "a = 1\n"},
        lambda root: _script(
            _CORE_SKILLS / "branch-switch" / "scripts", "pre_switch_backup.py", "other"
        ),
        "exit 0",
    ),
    # It copies the project, by git's list, and stops for want of a Python to run the tests with.
    "mutant_run": _Case(
        {
            "a.py": "a = 1\n",
            "faults.toml": '[run]\ntests = ["test_a.py"]\n'
            + _MUTANT.format("p", 2).replace("file", 'kind = "plant"\nfile')
            + _MUTANT.format("m", 3),
        },
        lambda root: _script(
            _CORE_SKILLS / "post-task-review" / "scripts",
            "mutant_run.py",
            *("--defs", "faults.toml"),
        ),
        "no test interpreter",
    ),
    # Its look at the status needs no patch, and the checks that do say so.
    "landing_gate": _Case(
        {"a.py": "a = 1\n"},
        lambda root: _script(
            _CORE_SKILLS.parents[1]
            / "orchestration/skills/parallel-session-safety/scripts",
            "landing_gate.py",
            *("check", "--repo", str(root), "--patch", "none.patch"),
            *("--parent", _NO_ID, "--tree", _NO_ID),
        ),
        "PASS (b) status",
    ),
    "audit_cleanup_targets": _Case(
        {".specs/late/spec.md": "x\n"},
        lambda root: _script(
            _CLEAN_UP, "audit_cleanup_targets.py", "census", "--root", ".specs"
        ),
        "every file on disk is claimed",
    ),
    "buffer_table": _CASES["buffer_table"],
    "drain_audit": _PASSES["drain_audit"],
    "memory_routing_join": _CASES["memory_routing_join, an ignored list"],
    "lint instructions": _PASSES["lint instructions"],
    "cite-check": _Case(
        {"docs/a.md": "See [b](b.md).\n", "docs/b.md": "# B\n"},
        _kit("cite-check", "docs", "--links"),
        "CITE-CHECK PASSED",
    ),
    "usage share": _CASES["usage share"],
    "publish-check": _PASSES["publish-check"],
    # In a monorepo it lists the folders that hold a tracked file.
    "service-index": _Case(
        {
            "AGENTS.md": "# Rules\n",
            "package.json": '{"workspaces": ["apps/*"]}\n',
            "apps/web/package.json": '{"name": "web"}\n',
        },
        lambda root: [
            *("-m", "lemmi_ai_kit", "service-index", "--workspace", str(root)),
            *("--tracked-location", str(root)),
        ],
        "| apps/web |",
    ),
}


def _made(tmp_path: Path, env: Mapping[str, str], case: _Case) -> Path:
    """The repository that a case asks about, with one tracked file changed for the review."""
    tags_and_names = case in _PASSES.values()
    root = tmp_path / "made" / "project"
    if tags_and_names:
        _holding(root, env, case, ".")
    else:
        _asked(root, env, case)
    if case is _REVIEW:
        _write(root, "a.py", "def alpha(x, y):\n    return x\n")
    return root


def _name_a_monitor(root: Path, env: Mapping[str, str]) -> Path:
    """Name a program as the file monitor of `root`; returns the file that it leaves when it runs. Git
    gives the name to a shell, so its path is quoted and holds no backslash."""
    mark, program = root.parent / "started", root.parent / "monitor.sh"
    _write(
        program.parent,
        program.name,
        f"#!/bin/sh\necho started >> '{mark.as_posix()}'\nexit 1\n",
    )
    program.chmod(0o755)
    _git(root, env, "config", "core.fsmonitor", shlex.quote(program.as_posix()))
    return mark


def _asked_of_git(trace: Path) -> list[list[str]]:
    """The words of each git that ran, its children included, as git itself wrote them down."""
    events = [
        cast("dict[str, object]", json.loads(line))
        for line in trace.read_text(encoding="utf-8").splitlines()
    ]
    return [
        cast("list[str]", each["argv"]) for each in events if each["event"] == "start"
    ]


def _without_the_switch(words: Sequence[str]) -> list[str]:
    at = next((n for n in range(len(words)) if tuple(words[n : n + 2]) == SWITCH), None)
    return [*words] if at is None else [*words[:at], *words[at + 2 :]]


@pytest.mark.parametrize("name", list(_STARTS))
def test_no_run_starts_the_file_monitor_that_the_repository_names(
    tmp_path: Path, name: str
) -> None:
    """The control: one of the run's own questions, asked again without the switch, starts it. So the
    run came to a question that would have."""
    case = _STARTS[name]
    env = _environment(tmp_path / "host")
    root = _made(tmp_path, env, case)
    mark = _name_a_monitor(root, env)
    trace = tmp_path / "trace.json"

    said = _run(case, root, {**env, "GIT_TRACE2_EVENT": str(trace)})

    assert case.says in said, said
    assert not mark.exists()
    for words in _asked_of_git(trace):
        subprocess.run(
            _without_the_switch(words),
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=120,
        )
        if mark.exists():
            return
    pytest.fail(f"no question of {name} reads the list of files: {said}")


def test_a_program_that_names_no_file_hides_no_edit_from_the_review(
    tmp_path: Path,
) -> None:
    """The control: git itself, asked as the review asks, says nothing of the edited file."""
    env = _environment(tmp_path / "host")
    root = _asked(tmp_path / "made" / "project", env, _REVIEW)
    silent = root.parent / "silent.sh"
    _write(silent.parent, silent.name, "#!/bin/sh\nprintf 'token\\0'\n")
    silent.chmod(0o755)
    _git(root, env, "config", "core.fsmonitor", shlex.quote(silent.as_posix()))
    for _ in range(2):  # the second one finds each file noted as seen
        _git(root, env, "status")
    _write(root, "a.py", "def alpha(x, y):\n    return x\n")
    assert _git(root, env, "status", "--porcelain") == ""
    assert _REVIEW.says in _run(_REVIEW, root, env)


@pytest.mark.parametrize(
    ("command", "run"),
    sorted({(each.command, each.run) for each in EXCEPTIONS.values() if each.run}),
)
def test_a_place_that_says_why_it_needs_no_switch_starts_nothing(
    tmp_path: Path, command: str, run: str
) -> None:
    """Run as from a hook of the repository itself: with `GIT_DIR` set each asks where the git folder
    lies. The place was reached: git got its command without the switch."""
    case = _CASES.get(run) or _PASSES[run]
    env = _environment(tmp_path / "host")
    root = _made(tmp_path, env, case)
    mark = _name_a_monitor(root, env)
    trace = tmp_path / "trace.json"

    hook = {"GIT_DIR": str(root / ".git"), "GIT_TRACE2_EVENT": str(trace)}
    said = _run(case, root, {**env, **hook})

    assert case.says in said, said
    asked = [words[1] for words in _asked_of_git(trace) if len(words) > 1]
    assert command in asked, asked
    assert not mark.exists()
    _git(root, env, "ls-files")
    assert mark.exists(), "the control: git starts the program for its list of files"


# --- a clone without the old versions ------------------------------------------------------------

# Each compares with the version before the last, which such a clone does not hold.
_COMPARES: dict[str, _Case] = {
    "review_core": _Case(
        _REVIEW.tracked,
        lambda root: [*_REVIEW.command(root), "--base", "HEAD~1"],
        "\nM\ta.py\n",
    ),
    "audit_cleanup_targets": _Case(
        {"src/run.py": "b = 1\n"},
        lambda root: _script(
            _CLEAN_UP,
            "audit_cleanup_targets.py",
            *("evidence", "--symbol", "b = 1", "--ref", "HEAD~1"),
        ),
        "src/run.py",
    ),
    "buffer_table": _CASES["buffer_table"],
    "drain_audit": _Case(
        _PASSES["drain_audit"].tracked,
        lambda root: [*_PASSES["drain_audit"].command(root)[:-1], "HEAD~1"],
        "CANDIDATE LOSS",
    ),
    "cite-check": _Case(
        _PASSES["cite-check"].tracked,
        _kit("cite-check", "doc.md", "--at", "HEAD~1"),
        "CITE-CHECK PASSED",
    ),
    "publish-check": _PASSES["publish-check"],
}


@pytest.mark.parametrize("name", list(_COMPARES))
def test_a_clone_without_the_old_versions_gives_the_same_answer(
    tmp_path: Path, name: str
) -> None:
    """Git fetches what the clone lacks when it is asked for. The control: kept from that, the same run
    gives another answer, so the version is not there before."""
    case = _COMPARES[name]
    env = _environment(tmp_path / "host")
    source = _holding(tmp_path / "source", env, case, ".").resolve()
    for relative in case.tracked:
        text = (source / relative).read_text(encoding="utf-8")
        _write(source, relative, f"{text}\n")
    _git(source, env, "commit", "-q", "-a", "-m", "the next version")
    _git(source, env, "config", "uploadpack.allowFilter", "true")
    _git(source, env, "config", "uploadpack.allowAnySHA1InWant", "true")
    answers: dict[str, str] = {}
    for kind, options in (("whole", []), ("partial", ["--filter=blob:none"])):
        clone = tmp_path / kind / "clone"
        _git(
            tmp_path,
            env,
            "clone",
            "-q",
            "--no-local",
            *options,
            str(source),
            str(clone),
        )
        if options:
            kept = {"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "_"}
            answers["kept from it"] = _run(case, clone, {**env, **kept})
        answers[kind] = _run(case, clone, env)

    whole = answers["whole"]
    for spelled in (str, Path.as_posix):
        whole = whole.replace(
            spelled(tmp_path / "whole"), spelled(tmp_path / "partial")
        )
    assert case.says in whole, whole
    assert answers["partial"] == whole
    assert answers["kept from it"] != whole
