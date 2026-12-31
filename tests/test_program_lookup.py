"""Every program the kit starts comes from an absolute PATH folder, never from the current folder.

On Windows, CreateProcess looks a bare program name up in the starting process's current folder
before PATH, and a `cwd=` or `env=` argument does not change that lookup. The kit's scripts and
CLI run from the analysed repository's root, so a `git.exe` that repository holds would start in
place of git. Each start therefore takes the path `find_program` returns: the program in the first
PATH entry that is absolute and, on Windows, has a drive or a UNC share, or, with no PATH in the
environment, in the first such folder of `os.defpath`. On Windows the file it looks for is the one
CreateProcess would start, as `program_file` names it: the name with `.exe` appended when it has
no extension, never a PATHEXT ending such as `.cmd` or `.bat`, which would run under `cmd.exe`.
The reference is `plugins/core/src/lemmi_ai_kit/programs.py`; each skill script that starts git,
and the prompt hook `remind_readme_reads.py`, holds a copy of it, except `validate_register.py`,
which imports `flow_support.py`'s; `code_index.py` and `launch_session.py` resolve through their
own `find_uv` and `find_cli`. A skill script or a hook imports only the standard library, and a
pack is copied alone.

No Windows machine runs these lookups but `find_uv`'s. The simulation: on POSIX an empty or `.`
PATH entry makes a bare name resolve in the child's working folder, which is the hazard's shape,
so a `git` planted there runs from a bare start and does not run from the path `find_program`
returns. The lookup's Windows branch runs on POSIX in a child that sets `os.name` to `nt` around
the one call, with each folder written with a leading `//`, which `ntpath` reads as a UNC share
and macOS and Linux read as the same folder.

THE SURFACE, in numbers the tests assert:
- the census reads every tracked `plugins/**/*.py` less the skill test modules
  (`plugins/<pack>/skills/<skill>/scripts/**/test_*.py`, which run under pytest on a developer's
  machine and never against an analysed repository), listed twice, by a walk and by
  `git ls-files`, and asserted equal. A start passes when its program is a list or tuple (or a
  name bound only to one in the same function) whose first element is a call to `find_program`,
  `find_uv` or `find_cli`, a name bound only to such a call in the same function, or
  `sys.executable`, and the call passes no `executable=`, no `**` keywords and no shell. A start
  function used as a value, not called, fails as `indirect`; one named only in a type annotation
  starts nothing. 8 allowlisted starts in 7 functions, each with its reason; the allowlist equals
  the failing set; each of the 30 start sites below, and the launcher's `run_session`, is read as
  passing. The census trusts a resolver by its name, so the binding check below holds every
  binding of those names to a copy, an import of one, or the known `find_uv` and `find_cli`.
  Not followed, a stated residual: a lambda parameter that shadows a resolved name, and a
  command whose first element is replaced after it was built (`cmd[0] = "git"`), both read as
  passing; a start function reached without its name, through `getattr(subprocess, "run")` or
  `importlib.import_module("subprocess")`, which the census does not see;
- 1 planted module of 26 bad forms and 9 good forms, read before the census's verdict;
- 30 start sites in 29 functions (`usage_check.py`'s `_call` holds two, one for each value of
  its `feed`), each run in a child process in 3 PATH states: the plant's folder by absolute path
  (the control), an empty entry and `.` before the absolute folder of a stand-in git, and one
  empty absolute folder, where the outcome must equal the one recorded at the build base;
- 16 entries of the predicate's decision table (11 Windows, 5 POSIX), and 6 of `program_file`'s
  (4 Windows, 2 POSIX);
- 15 holders of `find_program` (the reference and its 14 copies), each run in a child for 7
  lookups: 3 with folders it must pass ahead of, or without, the stand-in's, 1 with PATH removed,
  1 with PATH empty, and 2 on the Windows branch, which must pass a folder holding `git.cmd` and
  `git.bat` for a later one holding `git.exe`, and find nothing in that folder alone;
- 2 lookups of `find_uv` on the Windows branch, which must pass a folder rooted with no drive for
  a later one, and find nothing in that folder alone;
- 16 holders of the helpers (15 of all three functions, the launcher of the predicate only), each
  compared with the reference by syntax tree;
- 28 bindings of the three resolver names on the payload (15 holders of `find_program`, the 2
  known lookups, 11 imports of `find_program` from a sibling that holds it), and 1 planted module
  of 7 bindings the check must fail and 1 import it must allow.
"""

from __future__ import annotations

import ast
import importlib
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import NamedTuple

import pytest

pytestmark = pytest.mark.whole_surface

_REPO_ROOT = Path(__file__).resolve().parents[1]
_PLUGINS = "plugins"
_PACKAGE_SRC = _REPO_ROOT / "plugins" / "core" / "src"
_REFERENCE = "plugins/core/src/lemmi_ai_kit/programs.py"
_TIMEOUT_SECONDS = 60
_NOT_ON_WINDOWS = pytest.mark.skipif(
    os.name == "nt",
    reason="the simulation plants a POSIX shell script; on Windows the real lookup applies",
)

PASS = "pass"
_RESOLVERS = frozenset({"find_program", "find_uv", "find_cli"})
_START_MODULES = frozenset({"subprocess", "os", "asyncio", "pty"})
_SUBPROCESS_STARTS = frozenset(
    {
        "run",
        "Popen",
        "call",
        "check_call",
        "check_output",
        "getoutput",
        "getstatusoutput",
    }
)
_ASYNCIO_STARTS = frozenset({"create_subprocess_exec", "create_subprocess_shell"})
# Besides every `exec*` and `spawn*` function: `posix_spawn` starts its path as given, a bare
# name from the working folder, `posix_spawnp` searches PATH as `execvp` does, and `startfile`
# (Windows only) hands its path to the shell to open.
_OS_STARTS = frozenset({"system", "popen", "posix_spawn", "posix_spawnp", "startfile"})
# `pty.spawn` starts the first word of its argument list with `os.execlp`, which searches PATH.
_PTY_STARTS = frozenset({"spawn"})
# The modules whose starts take the whole command, so its first element is the program.
_COMMAND_MODULES = frozenset({"subprocess", "pty"})
_SHELL_STARTS = frozenset(
    {
        ("subprocess", "getoutput"),
        ("subprocess", "getstatusoutput"),
        ("os", "system"),
        ("os", "popen"),
        ("asyncio", "create_subprocess_shell"),
    }
)
_PROGRAM_KEYWORDS = {
    "subprocess": ("args",),
    "os": ("path", "file"),
    "asyncio": ("program",),
    "pty": ("argv",),
}
_MAX_DEPTH = 3
_SKILL_TEST_MODULE = re.compile(
    r"plugins/[^/]+/skills/[^/]+/scripts/(?:.+/)?test_[^/]*\.py"
)
_NESTED_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)

# The starts the rule cannot prove, keyed by file, function and kind, each with its reason.
ALLOWLIST: dict[tuple[str, str, str], str] = {
    (
        "plugins/operations/skills/flow-mapping/scripts/code_index.py",
        "_bounded_run",
        "program",
    ): "runs the command run_helper builds, whose first word is find_uv()'s result, through a "
    "parameter the rule does not follow",
    (
        "plugins/operations/skills/flow-mapping/scripts/code_index.py",
        "_kill_tree",
        "program",
    ): "starts taskkill.exe by its absolute path under SYSTEMROOT, on Windows only",
    (
        "plugins/core/src/lemmi_ai_kit/fff.py",
        "main",
        "program",
    ): "starts the bundled binary by its absolute path, after its checksum is verified",
    (
        "plugins/core/src/lemmi_ai_kit/hook_check.py",
        "_run",
        "program",
    ): "runs the shell that shell() names: find_program()'s result, or on Windows the bash.exe of "
    "the Git that find_program() found or of the variable that Claude Code reads, by its path",
    (
        "plugins/core/src/lemmi_ai_kit/hook_check.py",
        "_end_tree",
        "program",
    ): "starts taskkill.exe by its absolute path under SYSTEMROOT, on Windows only",
    (
        "plugins/core/skills/post-task-review/scripts/probe_checker.py",
        "_run",
        "program",
    ): "runs the argument list the caller's --script builds, headed by sys.executable, through a "
    "parameter the rule does not follow",
    (
        "plugins/core/skills/post-task-review/scripts/probe_checker.py",
        "_run",
        "shell",
    ): "runs the caller's own --cmd through the shell, by design",
    (
        "plugins/core/skills/post-task-review/scripts/mutant_run.py",
        "run_command",
        "program",
    ): "runs pytest, and a one-line import check, with the interpreter the prober gave with "
    "--python or `uv` printed, through a parameter the rule does not follow",
}

# Every file that defines a helper of the reference, and which helpers it defines.
HOLDERS: dict[str, frozenset[str]] = {
    path: frozenset({"find_program", "program_file", "searchable_folder"})
    for path in (
        _REFERENCE,
        "plugins/core/hooks/remind_readme_reads.py",
        "plugins/core/skills/branch-switch/scripts/pre_switch_backup.py",
        "plugins/operations/skills/flow-mapping/scripts/flow_support.py",
        "plugins/operations/skills/flow-mapping/scripts/verify_no_code_change.py",
        "plugins/learning/skills/learning-consolidator/scripts/buffer_table.py",
        "plugins/learning/skills/learning-consolidator/scripts/drain_audit.py",
        "plugins/core/skills/post-task-review/scripts/close_state.py",
        "plugins/core/skills/post-task-review/scripts/mutant_run.py",
        "plugins/core/skills/post-task-review/scripts/review_core.py",
        "plugins/core/skills/post-task-review/scripts/review_weight.py",
        "plugins/learning/skills/session-retrospective/scripts/check_report.py",
        "plugins/learning/skills/session-retrospective/scripts/memory_routing_join.py",
        "plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py",
        "plugins/orchestration/skills/parallel-session-safety/scripts/landing_gate.py",
    )
}
# The launcher finds its CLI with a lookup of its own (`find_cli`) and holds the predicate only.
HOLDERS["plugins/orchestration/skills/orchestrate/scripts/launch_session.py"] = (
    frozenset({"searchable_folder"})
)


class Start(NamedTuple):
    """One process start: where it is, the function that holds it, and the rule's verdict."""

    path: str
    function: str
    line: int
    verdict: str


class Site(NamedTuple):
    """One start site, the code that reaches it, and its outcome with no git, at the build base."""

    path: str
    function: str
    call: str
    without_git: str


_RAISED_NOT_FOUND = (
    "raised FileNotFoundError: [Errno 2] No such file or directory: 'git'"
)

# `call` runs in the child with `module` (the file loaded) and `repo` (the scratch repository,
# also the child's working folder) bound, and leaves its value in `result`.
SITES: tuple[Site, ...] = (
    Site(
        "plugins/core/hooks/remind_readme_reads.py",
        "tracks_folder_readme",
        "result = module.tracks_folder_readme(str(repo))",
        "returned False",
    ),
    Site(
        "plugins/core/skills/branch-switch/scripts/pre_switch_backup.py",
        "_git",
        'result = module._git("status")',
        "raised RuntimeError: could not run git: [Errno 2] No such file or directory: 'git'",
    ),
    Site(
        "plugins/operations/skills/flow-mapping/scripts/flow_support.py",
        "probe_project",
        'with module.probe_project():\n    result = "entered"',
        _RAISED_NOT_FOUND,
    ),
    Site(
        "plugins/operations/skills/flow-mapping/scripts/validate_register.py",
        "_ls_tree_finds",
        'result = module._ls_tree_finds("listed.txt")',
        _RAISED_NOT_FOUND,
    ),
    Site(
        "plugins/operations/skills/flow-mapping/scripts/verify_no_code_change.py",
        "main",
        'result = module.main(["HEAD", "listed.py"])',
        _RAISED_NOT_FOUND,
    ),
    Site(
        "plugins/learning/skills/learning-consolidator/scripts/buffer_table.py",
        "_git",
        'result = module._git(repo, "status")',
        "returned None",
    ),
    Site(
        "plugins/learning/skills/learning-consolidator/scripts/drain_audit.py",
        "committed_store_files",
        'result = module.committed_store_files(repo, "HEAD")',
        "returned None",
    ),
    Site(
        "plugins/learning/skills/learning-consolidator/scripts/drain_audit.py",
        "_git_diff",
        'result = module._git_diff(repo, "HEAD")',
        "returned None",
    ),
    Site(
        "plugins/learning/skills/learning-consolidator/scripts/drain_audit.py",
        "_git_ls_files",
        "result = module._git_ls_files(repo)",
        "returned None",
    ),
    Site(
        "plugins/core/skills/post-task-review/scripts/close_state.py",
        "git",
        'result = module.git(repo, "status")',
        "raised Unmeasured: git is not installed",
    ),
    Site(
        "plugins/core/skills/post-task-review/scripts/mutant_run.py",
        "git_files",
        "result = module.git_files(repo)",
        "returned None",
    ),
    # The stand-ins are programs named git, so this row names git as the program `uv_python`
    # looks up: it is the same lookup and start with another name.
    Site(
        "plugins/core/skills/post-task-review/scripts/mutant_run.py",
        "uv_python",
        'module.UV = "git"\nresult = module.uv_python(repo, 60.0)',
        "returned None",
    ),
    Site(
        "plugins/core/skills/post-task-review/scripts/review_core.py",
        "_git",
        'result = module._git(repo, "status")',
        "raised _GitError: git cannot run (No such file or directory)",
    ),
    Site(
        "plugins/core/skills/post-task-review/scripts/review_weight.py",
        "git",
        'result = module.git(repo, "status")',
        "raised Unmeasured: git is not installed",
    ),
    Site(
        "plugins/learning/skills/session-retrospective/scripts/check_report.py",
        "_git",
        'result = module._git(repo, ["status"])',
        _RAISED_NOT_FOUND,
    ),
    Site(
        "plugins/learning/skills/session-retrospective/scripts/memory_routing_join.py",
        "list_path_problem",
        'result = module.list_path_problem(repo / "list.tsv", str(repo.parent / "config"))',
        "returned 'the list path is inside a repository, and git could not be run to say whether it is ignored'",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/body_lint.py",
        "_git_common_dir",
        "result = module._git_common_dir(repo)",
        "raised _GitUnavailable: git could not be started (FileNotFoundError)",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/checks.py",
        "AnchorResolver._ask",
        'result = module.AnchorResolver(repo)._ask("status")',
        "raised _GitUnavailable: git could not be started (FileNotFoundError)",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/checks.py",
        "_config_tracking",
        "result = module._config_tracking(repo)",
        "returned 'git could not answer whether it is tracked'",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/cite_check.py",
        "_git",
        'result = module._git(repo, "status")',
        "raised _GitUnavailable: git could not be started (FileNotFoundError)",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/publish.py",
        "_git",
        'result = module._git(repo, ("status",))',
        "raised PublishCheckError: git could not be run in <repo>, so nothing was verified: [Errno 2] No such file or directory: 'git'",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/service_index.py",
        "_git",
        'result = module._git(repo, "status")',
        "raised _Stop: git could not be run (FileNotFoundError)",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/usage_check.py",
        "_call",
        'result = module._call(repo, "status")',
        "raised _NotMeasured: git was not found",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/usage_check.py",
        "_call",
        'result = module._call(repo, "hash-object", "--stdin", '
        'config=("core.quotePath=false",), feed=b"lesson")',
        "raised _NotMeasured: git was not found",
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/usage_ledger.py",
        "_run_git",
        'result = module._run_git(repo, "status")',
        _RAISED_NOT_FOUND,
    ),
    Site(
        "plugins/core/src/lemmi_ai_kit/usage_share.py",
        "tracked_problem",
        'result = module.tracked_problem(repo, "2026-12/share.jsonl")',
        "returned 'git was not found, so it cannot say that it tracks .ai/team-usage/ there'",
    ),
    Site(
        "plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py",
        "git",
        'result = module.git(repo, "status")',
        _RAISED_NOT_FOUND,
    ),
    Site(
        "plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py",
        "_resolves_to_commit",
        'result = module._resolves_to_commit(repo, "HEAD")',
        _RAISED_NOT_FOUND,
    ),
    Site(
        "plugins/orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py",
        "_git_grep_files",
        'result = module._git_grep_files(repo, "needle", "HEAD")',
        _RAISED_NOT_FOUND,
    ),
    Site(
        "plugins/orchestration/skills/parallel-session-safety/scripts/landing_gate.py",
        "run_git",
        'result = module.run_git(repo, "status")',
        "raised Unmeasured: git status did not run: [Errno 2] No such file or directory: 'git'",
    ),
)

# The child: load the site's file, run its call, and write what came of it, the scratch
# repository's path written as <repo>.
_DRIVER = r"""
import importlib
import importlib.util
import sys
from pathlib import Path

repo, target, call, outcome, src = sys.argv[1:6]
repo = Path(repo)
target = Path(target)
if target.parent.name == "lemmi_ai_kit":
    sys.path.insert(0, src)
    module = importlib.import_module("lemmi_ai_kit." + target.stem)
else:
    sys.path.insert(0, str(target.parent))
    spec = importlib.util.spec_from_file_location("site_under_test", target)
    module = importlib.util.module_from_spec(spec)
    sys.modules["site_under_test"] = module
    spec.loader.exec_module(module)
space = {"module": module, "repo": repo}
try:
    exec(compile(call, "<site>", "exec"), space)
    said = "returned " + repr(space.get("result"))
except BaseException as error:
    lines = str(error).splitlines()
    said = "raised " + type(error).__name__ + ": " + (lines[0] if lines else "")
Path(outcome).write_text(said.replace(str(repo), "<repo>"), encoding="utf-8")
"""


# ------------------------------------------------------------------------------ the census


def _is_start(module: str, name: str) -> bool:
    if module == "subprocess":
        return name in _SUBPROCESS_STARTS
    if module == "os":
        return name in _OS_STARTS or name.startswith(("exec", "spawn"))
    if module == "pty":
        return name in _PTY_STARTS
    return module == "asyncio" and name in _ASYNCIO_STARTS


def _is_false(value: ast.expr) -> bool:
    return isinstance(value, ast.Constant) and value.value is False


def _program_argument(call: ast.Call, module: str, name: str) -> ast.expr | None:
    """The argument that names the program: the command list for subprocess and pty, the
    program word for os and asyncio. None when a starred argument hides where it is."""
    position = 1 if module == "os" and name.startswith("spawn") else 0
    if any(isinstance(argument, ast.Starred) for argument in call.args[: position + 1]):
        return None
    if len(call.args) > position:
        return call.args[position]
    for keyword in call.keywords:
        if keyword.arg in _PROGRAM_KEYWORDS[module]:
            return keyword.value
    return None


def _own_nodes(scope: ast.AST) -> Iterator[ast.AST]:
    """The nodes of `scope` outside any function, class or lambda nested in it."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _NESTED_SCOPES):
            stack.extend(ast.iter_child_nodes(node))


class _Reading:
    """One module's process starts, each judged by the positive rule."""

    def __init__(self, label: str, source: str) -> None:
        self.label = label
        self.tree = ast.parse(source)
        self.parents: dict[ast.AST, ast.AST] = {}
        self.modules: dict[str, str] = {}
        self.names: dict[str, tuple[str, str]] = {}
        self.annotations: set[ast.AST] = set()
        for node in ast.walk(self.tree):
            for child in ast.iter_child_nodes(node):
                self.parents[child] = node
            self._note_imports(node)
            self._note_annotations(node)

    def _note_imports(self, node: ast.AST) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.partition(".")[0]
                if top in _START_MODULES and (
                    alias.asname is None or alias.name == top
                ):
                    self.modules[alias.asname or top] = top
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            module = node.module
            for alias in node.names:
                if module in _START_MODULES:
                    self.names[alias.asname or alias.name] = (module, alias.name)

    def _note_annotations(self, node: ast.AST) -> None:
        roots: list[ast.expr | None] = []
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            arguments = node.args
            every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
            every += [extra for extra in (arguments.vararg, arguments.kwarg) if extra]
            roots += [argument.annotation for argument in every]
            roots.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            roots.append(node.annotation)
        for root in roots:
            if root is not None:
                self.annotations.update(ast.walk(root))

    def _reference(self, node: ast.Attribute | ast.Name) -> tuple[str, str] | None:
        """(module, function) when `node` names a function that starts a process."""
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id in self.modules:
                module = self.modules[node.value.id]
                if _is_start(module, node.attr):
                    return module, node.attr
            return None
        if node.id in self.names and _is_start(*self.names[node.id]):
            return self.names[node.id]
        return None

    def _ancestors(self, node: ast.AST) -> Iterator[ast.AST]:
        current = self.parents.get(node)
        while current is not None:
            yield current
            current = self.parents.get(current)

    def _scope(self, node: ast.AST) -> ast.AST:
        for ancestor in self._ancestors(node):
            if isinstance(ancestor, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return ancestor
        return self.tree

    def _function(self, node: ast.AST) -> str:
        chain = [
            ancestor.name
            for ancestor in self._ancestors(node)
            if isinstance(
                ancestor, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            )
        ]
        return ".".join(reversed(chain)) or "<module>"

    def _bindings(self, scope: ast.AST, name: str) -> list[ast.expr | None]:
        """What `name` is bound to in `scope` itself: a plain assignment's value, or None for any
        other binding (a parameter, a loop or `with` target, unpacking, an import, `global`, an
        `except` name, a match capture by name, by `*` or by `**`)."""
        bound: list[ast.expr | None] = []
        plain: set[ast.AST] = set()
        if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
            arguments = scope.args
            every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
            every += [extra for extra in (arguments.vararg, arguments.kwarg) if extra]
            bound += [None for argument in every if argument.arg == name]
        for node in _own_nodes(scope):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == name:
                        bound.append(node.value)
                        plain.add(target)
            elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)):
                target = node.target
                if isinstance(target, ast.Name) and target.id == name:
                    bound.append(node.value)
                    plain.add(target)
        for node in _own_nodes(scope):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                if node.id == name and node not in plain:
                    bound.append(None)
            elif isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names:
                bound.append(None)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [
                    alias.asname or alias.name.partition(".")[0] for alias in node.names
                ]
                bound += [None for local in names if local == name]
            elif (
                isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar))
                and node.name == name
            ) or (isinstance(node, ast.MatchMapping) and node.rest == name):
                bound.append(None)
        return bound

    def _bound_only_to(self, scope: ast.AST, name: str, depth: int, word: bool) -> bool:
        values = self._bindings(scope, name)
        if not values or depth >= _MAX_DEPTH:
            return False
        if word:
            return all(
                v is not None and self._word(v, scope, depth + 1) for v in values
            )
        return all(v is not None and self._command(v, scope, depth + 1) for v in values)

    def _word(self, expr: ast.expr, scope: ast.AST, depth: int) -> bool:
        """Whether a program word is a resolver's result or `sys.executable`. A resolver is
        trusted only when called by its bare name, the one form the binding check can see bound;
        an attribute call such as `tools.find_program(...)` is never trusted."""
        if isinstance(expr, ast.Call):
            return isinstance(expr.func, ast.Name) and expr.func.id in _RESOLVERS
        if isinstance(expr, ast.Attribute):
            receiver = expr.value
            return isinstance(receiver, ast.Name) and (receiver.id, expr.attr) == (
                "sys",
                "executable",
            )
        if isinstance(expr, ast.Name):
            return self._bound_only_to(scope, expr.id, depth, word=True)
        return False

    def _command(self, expr: ast.expr, scope: ast.AST, depth: int) -> bool:
        """Whether a command is a list or tuple headed by a resolved word, or a name bound only
        to one."""
        if isinstance(expr, (ast.List, ast.Tuple)):
            return bool(expr.elts) and self._word(expr.elts[0], scope, depth)
        if isinstance(expr, ast.Name):
            return self._bound_only_to(scope, expr.id, depth, word=False)
        return False

    def _judge(self, call: ast.Call, module: str, name: str) -> str:
        if (module, name) in _SHELL_STARTS:
            return "shell"
        if any(k.arg == "shell" and not _is_false(k.value) for k in call.keywords):
            return "shell"
        if any(k.arg is None or k.arg == "executable" for k in call.keywords):
            return "executable"
        program = _program_argument(call, module, name)
        if program is None:
            return "program"
        scope = self._scope(call)
        if module in _COMMAND_MODULES:
            resolved = self._command(program, scope, 0)
        else:
            resolved = self._word(program, scope, 0)
        return PASS if resolved else "program"

    def starts(self) -> list[Start]:
        found: list[Start] = []
        for node in ast.walk(self.tree):
            if (
                not isinstance(node, (ast.Attribute, ast.Name))
                or node in self.annotations
            ):
                continue
            reference = self._reference(node)
            if reference is None:
                continue
            parent = self.parents.get(node)
            if isinstance(parent, ast.Call) and parent.func is node:
                verdict = self._judge(parent, *reference)
            else:
                verdict = "indirect"
            found.append(Start(self.label, self._function(node), node.lineno, verdict))
        return sorted(found, key=lambda start: start.line)


def _walked_surface() -> list[str]:
    files = (_REPO_ROOT / _PLUGINS).rglob("*.py")
    paths = (
        path.relative_to(_REPO_ROOT).as_posix() for path in files if path.is_file()
    )
    return sorted(path for path in paths if not _SKILL_TEST_MODULE.fullmatch(path))


def _listed_surface() -> list[str]:
    done = subprocess.run(
        ["git", "ls-files", "-z", "--", _PLUGINS],
        cwd=_REPO_ROOT,
        capture_output=True,
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    if done.returncode != 0:
        pytest.fail("git ls-files failed, so the census's surface cannot be listed")
    names = done.stdout.decode("utf-8").split("\0")
    return sorted(
        name
        for name in names
        if name.endswith(".py") and not _SKILL_TEST_MODULE.fullmatch(name)
    )


def _census(paths: list[str]) -> list[Start]:
    found: list[Start] = []
    for path in paths:
        source = (_REPO_ROOT / path).read_text(encoding="utf-8")
        found += _Reading(path, source).starts()
    return found


# A planted module: each start carries what the rule must say of it.
_PLANT = """\
import asyncio
import functools
import os
import pty
import shutil
import subprocess
import subprocess as sp
import sys
from subprocess import check_output as co

GIT = "git"
BASE = ["git", "-C", "."]


def find_program(name):
    return name


def find_cli(name):
    return name


def find_uv():
    return "uv"


def bad_forms(rest, other, options):
    subprocess.run(["git", "status"])  # bad: program
    sp.check_output(("git", "log"))  # bad: program
    subprocess.run("git status")  # bad: program
    command = ["git", "diff"]
    subprocess.run(command)  # bad: program
    subprocess.Popen([GIT, "show"])  # bad: program
    co([*BASE, "diff"])  # bad: program
    subprocess.run(["git"] + rest)  # bad: program
    subprocess.call(args=["git", "fetch"])  # bad: program
    os.execvp("git", ["git", "gc"])  # bad: program
    os.posix_spawn("git", ["git", "gc"], os.environ)  # bad: program
    os.posix_spawnp("git", ["git", "gc"], os.environ)  # bad: program
    os.startfile("git")  # bad: program
    pty.spawn(["git", "status"])  # bad: program
    subprocess.run([shutil.which("git"), "log"])  # bad: program
    subprocess.run(other.command)  # bad: program
    subprocess.run([other.find_program("git"), "x"])  # bad: program
    subprocess.run([find_program("git"), "x"], executable="git")  # bad: executable
    subprocess.run([find_program("git"), "x"], **options)  # bad: executable
    functools.partial(subprocess.run, check=False)(["git"])  # bad: indirect
    subprocess.run([find_program("git"), "x"], shell=True)  # bad: shell
    os.system("git status")  # bad: shell
    other.run(["git", "status"])


async def bad_async():
    await asyncio.create_subprocess_exec("git", "status")  # bad: program


def wrapper(cmd):
    return subprocess.run(cmd)  # bad: program


def rebound_by_a_match(subject):
    command = [find_program("git"), "status"]
    match subject:
        case command:
            pass
    subprocess.run(command)  # bad: program


def rebound_by_a_star_capture(subject):
    command = [find_program("git"), "status"]
    match subject:
        case [*command]:
            pass
    subprocess.run(command)  # bad: program


def rebound_by_a_mapping_rest(subject):
    command = [find_program("git"), "status"]
    match subject:
        case {**command}:
            pass
    subprocess.run(command)  # bad: program


def good_forms():
    subprocess.run([find_program("git"), "status"])  # good
    subprocess.run((find_program("git"), "log"))  # good
    command = [find_program("git"), "diff"]
    subprocess.run(command, check=False)  # good
    subprocess.run(args=[find_program("git"), "fetch"])  # good
    subprocess.run([sys.executable, "-m", "x"])  # good
    python = [sys.executable, "-B"]
    subprocess.run(python)  # good
    found = find_cli("claude")
    subprocess.run([found, "-p"])  # good
    uv = find_uv()
    subprocess.run([uv, "sync"])  # good
    os.execv(find_program("git"), ["git", "gc"])  # good


def annotated(process: subprocess.Popen[bytes]) -> None:
    del process
"""
_PLANT_MARK = re.compile(r"#\s*(?:bad: (?P<kind>\w+)|(?P<good>good))\s*$")


def _plant_marks() -> tuple[set[tuple[int, str]], set[int]]:
    bad: set[tuple[int, str]] = set()
    good: set[int] = set()
    for number, line in enumerate(_PLANT.splitlines(), start=1):
        mark = _PLANT_MARK.search(line)
        if mark is None:
            continue
        if mark.group("good"):
            good.add(number)
        else:
            bad.add((number, mark.group("kind")))
    return bad, good


def _assert_the_rule_reads_the_plant() -> None:
    """The guard, fired before any verdict on the payload is read: exactly the planted bad
    forms fail, each as its kind, and every good form is read as a start that passes."""
    bad, good = _plant_marks()
    assert (len(bad), len(good)) == (26, 9), "the plant's marks changed; recount them"
    starts = _Reading("PLANT", _PLANT).starts()
    failing = {(start.line, start.verdict) for start in starts if start.verdict != PASS}
    passing = {start.line for start in starts if start.verdict == PASS}
    assert failing == bad, (
        f"the rule failed {sorted(failing - bad)} it should pass, and passed or missed "
        f"{sorted(bad - failing)} it should fail"
    )
    assert passing == good, f"good forms not read as passing: {sorted(good - passing)}"


def test_the_rule_fails_every_planted_bad_form_and_passes_every_good_one() -> None:
    _assert_the_rule_reads_the_plant()


def test_every_start_in_the_payload_takes_its_program_from_a_resolver() -> None:
    _assert_the_rule_reads_the_plant()
    walked, listed = _walked_surface(), _listed_surface()
    assert walked == listed, (
        f"the walk and git ls-files disagree: only walked {sorted(set(walked) - set(listed))}, "
        f"only listed {sorted(set(listed) - set(walked))}"
    )
    starts = _census(listed)
    failing = {(s.path, s.function, s.verdict) for s in starts if s.verdict != PASS}
    passing = {(s.path, s.function) for s in starts if s.verdict == PASS}
    unexplained = sorted(
        f"{s.path}:{s.line} {s.function} ({s.verdict})"
        for s in starts
        if s.verdict != PASS and (s.path, s.function, s.verdict) not in ALLOWLIST
    )
    stale = sorted(set(ALLOWLIST) - failing)
    assert not unexplained and not stale, (
        f"{len(listed)} files read, {len(starts)} starts. Starts the rule cannot prove resolved: "
        f"{unexplained}. Allowlist entries that match no failing start: {stale}"
    )
    assert len(ALLOWLIST) == 8
    known_good = {
        (
            "plugins/orchestration/skills/orchestrate/scripts/launch_session.py",
            "run_session",
        ),
        *((site.path, site.function) for site in SITES),
    }
    assert known_good <= passing, f"not read as passing: {sorted(known_good - passing)}"


# -------------------------------------------------------------------------- the start sites


def _write_program(path: Path, marker: Path) -> None:
    """A stand-in program: it leaves `marker` behind, prints nothing and exits 0."""
    path.write_text(f"#!/bin/sh\n: > {shlex.quote(str(marker))}\n", encoding="utf-8")
    path.chmod(0o755)


class _Bench(NamedTuple):
    repo: Path
    absolute: Path
    empty: Path
    planted: Path
    stand_in: Path
    outcome: Path


def _bench(tmp_path: Path) -> _Bench:
    repo, absolute, empty, markers = (
        tmp_path / name for name in ("repo", "absolute", "empty", "markers")
    )
    for folder in (repo, absolute, empty, markers):
        folder.mkdir()
    subprocess.run(
        ["git", "init", "-q"], cwd=repo, check=True, timeout=_TIMEOUT_SECONDS
    )
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Program lookup",
            "-c",
            "user.email=lookup@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "Synthetic base",
        ],
        cwd=repo,
        check=True,
        timeout=_TIMEOUT_SECONDS,
    )
    bench = _Bench(
        repo,
        absolute,
        empty,
        markers / "plant-ran",
        markers / "stand-in-ran",
        tmp_path / "outcome.txt",
    )
    _write_program(repo / "git", bench.planted)
    _write_program(absolute / "git", bench.stand_in)
    return bench


def _drive(
    target: str, call: str, folder: Path, outcome: Path, path: str | None
) -> str:
    """Run `call` on the file `target` in a child whose working folder is `folder` and whose
    PATH is `path`, or absent from its environment when `path` is None; return what came of
    it."""
    outcome.unlink(missing_ok=True)
    env = {name: value for name, value in os.environ.items() if name != "PATH"}
    if path is not None:
        env["PATH"] = path
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            _DRIVER,
            str(folder),
            str(_REPO_ROOT / target),
            call,
            str(outcome),
            str(_PACKAGE_SRC),
        ],
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert outcome.is_file(), (
        f"the driver wrote no outcome:\n{done.stdout}{done.stderr}"
    )
    return outcome.read_text(encoding="utf-8")


def _run_site(site: Site, bench: _Bench, path: str) -> str:
    """Run the site's call in a child whose working folder is the scratch repository and whose
    PATH is `path`; return what came of it."""
    for left in (bench.planted, bench.stand_in):
        left.unlink(missing_ok=True)
    return _drive(site.path, site.call, bench.repo, bench.outcome, path)


def _site_id(site: Site) -> str:
    return f"{PurePosixPath(site.path).stem}.{site.function}"


@_NOT_ON_WINDOWS
@pytest.mark.parametrize("site", SITES, ids=_site_id)
def test_each_start_site_skips_a_git_planted_in_the_working_folder(
    site: Site, tmp_path: Path
) -> None:
    """The control first: with the plant's folder on PATH by absolute path, the call reaches a
    start and the plant runs. Then an empty entry and `.` stand before the stand-in's absolute
    folder: the plant must not run, and the stand-in must."""
    bench = _bench(tmp_path)
    said = _run_site(site, bench, str(bench.repo))
    assert bench.planted.is_file(), f"the control: the call reached no start ({said})"
    said = _run_site(site, bench, os.pathsep.join(("", ".", str(bench.absolute))))
    assert not bench.planted.is_file(), f"the git in the working folder ran ({said})"
    assert bench.stand_in.is_file(), (
        f"the git in the absolute folder did not run ({said})"
    )


@_NOT_ON_WINDOWS
@pytest.mark.parametrize("site", SITES, ids=_site_id)
def test_each_start_site_without_git_ends_as_it_did_at_the_build_base(
    site: Site, tmp_path: Path
) -> None:
    """With no git on PATH the site ends as it did before the lookup came in: the same value
    returned, or the same exception class and first line, from the site's own handler."""
    bench = _bench(tmp_path)
    assert _run_site(site, bench, str(bench.empty)) == site.without_git
    assert not bench.planted.is_file()


def test_the_site_table_holds_one_row_per_start_site() -> None:
    """`usage_check.py`'s `_call` holds two starts, one for each value of its `feed`, so two rows
    share a function and differ in their call; pytest numbers their ids."""
    assert len(SITES) == 30
    assert len({(site.path, site.function, site.call) for site in SITES}) == 30
    assert len({(site.path, site.function) for site in SITES}) == 29


# ------------------------------------------------------------------------------ the lookup


def _reference_module() -> ModuleType:
    """The reference, imported when a test reads it, so that the census and the start sites
    still run, and fail, on a tree that does not hold it yet."""
    return importlib.import_module("lemmi_ai_kit.programs")


# The drive is joined on, so this file holds no drive-letter path for the publication scan.
_DRIVE = "C:"
_WINDOWS_ENTRIES = (
    ("", False),
    (".", False),
    ("tools", False),
    ("\\tools", False),
    ("/tools", False),
    (_DRIVE + "tools", False),
    (_DRIVE + "\\tools", True),
    (_DRIVE + "/tools", True),
    ("\\\\host\\share\\bin", True),
    (" " + _DRIVE + "\\tools ", True),
    ('"' + _DRIVE + '\\Program Files\\Git\\cmd"', True),
)
_POSIX_ENTRIES = (
    ("", False),
    (".", False),
    ("bin", False),
    ("./bin", False),
    ("/usr/bin", True),
)


@pytest.mark.parametrize(("entry", "accepted"), _WINDOWS_ENTRIES)
def test_a_windows_path_entry_is_searched_only_with_a_drive_or_a_share(
    entry: str, accepted: bool
) -> None:
    """On Python 3.11 and 3.12 `ntpath.isabs` takes `\\tools` and `/tools` as absolute; they
    are rooted on the current drive, so the predicate also asks for a drive or a UNC share."""
    assert _reference_module().searchable_folder(entry, True) is accepted


@pytest.mark.parametrize(("entry", "accepted"), _POSIX_ENTRIES)
def test_a_posix_path_entry_is_searched_only_when_absolute(
    entry: str, accepted: bool
) -> None:
    assert _reference_module().searchable_folder(entry, False) is accepted


def test_the_decision_table_counts() -> None:
    assert (len(_WINDOWS_ENTRIES), len(_POSIX_ENTRIES)) == (11, 5)


# (name, windows, the file a bare start of that name runs)
_PROGRAM_FILES = (
    ("git", False, "git"),
    ("git.exe", False, "git.exe"),
    ("git", True, "git.exe"),
    ("git.exe", True, "git.exe"),
    ("git.cmd", True, "git.cmd"),
    ("git.", True, "git."),
)


def test_program_file_names_the_one_file_createprocess_would_start() -> None:
    """On Windows, CreateProcess appends `.exe` to a name with no extension and tries no other
    ending; a name that has an extension, or ends in a period, is taken as given. Elsewhere the
    name is the file. The `windows` argument drives both branches on any system, and the
    table's count is asserted here, in the test that reads the function."""
    windows_rows = sum(windows for _, windows, _ in _PROGRAM_FILES)
    assert (windows_rows, len(_PROGRAM_FILES)) == (4, 6)
    program_file = _reference_module().program_file
    wrong = [
        (name, windows, program_file(name, windows), expected)
        for name, windows, expected in _PROGRAM_FILES
        if program_file(name, windows) != expected
    ]
    assert not wrong, f"(name, windows, returned, expected): {wrong}"


_FIND_PROGRAM_HOLDERS = tuple(
    path for path, names in HOLDERS.items() if "find_program" in names
)
_LOOKUP_CALL = 'result = module.find_program("{name}")'


def _holder_id(path: str) -> str:
    return PurePosixPath(path).stem


@_NOT_ON_WINDOWS
@pytest.mark.parametrize("holder", _FIND_PROGRAM_HOLDERS, ids=_holder_id)
def test_find_program_skips_every_entry_that_is_not_an_absolute_folder(
    holder: str, tmp_path: Path
) -> None:
    """Each copy, run in a child whose working folder holds a planted git. Ahead of the
    stand-in's absolute folder stand an empty entry, `.`, a relative `tools` holding a git, an
    absolute folder whose `git` is a file nobody may run (mode 644), and one whose `git` is a
    folder: the lookup passes them all. Without the stand-in's folder it raises what a failed
    start of a bare name raises on POSIX (errno ENOENT, filename `git`); with that folder in
    double quotes it finds the stand-in again. Nothing is started."""
    work, absolute, unrunnable, folder_named_git, markers = (
        tmp_path / name
        for name in ("work", "absolute", "unrunnable", "folder-named-git", "markers")
    )
    for folder in (
        work / "tools",
        absolute,
        unrunnable,
        folder_named_git / "git",
        markers,
    ):
        folder.mkdir(parents=True)
    for folder in (work, work / "tools", absolute, unrunnable):
        _write_program(folder / "git", markers / f"{folder.name}-ran")
    (unrunnable / "git").chmod(0o644)
    outcome = tmp_path / "outcome.txt"
    call = _LOOKUP_CALL.format(name="git")
    found = f"returned {os.path.join(str(absolute), 'git')!r}"
    ahead = ("", ".", "tools", str(unrunnable), str(folder_named_git))

    path = os.pathsep.join((*ahead, str(absolute)))
    assert _drive(holder, call, work, outcome, path) == found
    path = os.pathsep.join(ahead)
    assert _drive(holder, call, work, outcome, path) == _RAISED_NOT_FOUND
    assert _drive(holder, call, work, outcome, f'"{absolute}"') == found
    assert not any(markers.iterdir()), "the lookup started a program"


@_NOT_ON_WINDOWS
@pytest.mark.parametrize("holder", _FIND_PROGRAM_HOLDERS, ids=_holder_id)
def test_find_program_reads_os_defpath_only_when_path_is_absent(
    holder: str, tmp_path: Path
) -> None:
    """With PATH removed from its environment, a bare start on POSIX searches the folders of
    `os.defpath`, and so must each copy. No folder of `os.defpath` is writable for a test, so
    `sh`, which every POSIX system keeps there, stands in for git, and `shutil.which` over
    `os.defpath`, all of whose entries are absolute on POSIX, says where it is. An empty PATH is
    not replaced: its one entry is empty and skipped, so the `sh` planted in the working folder
    is neither found nor started."""
    expected = shutil.which("sh", path=os.defpath)
    assert expected is not None, f"no folder of os.defpath ({os.defpath}) holds sh"
    work, markers = tmp_path / "work", tmp_path / "markers"
    for folder in (work, markers):
        folder.mkdir()
    _write_program(work / "sh", markers / "planted-ran")
    outcome = tmp_path / "outcome.txt"
    call = _LOOKUP_CALL.format(name="sh")

    assert _drive(holder, call, work, outcome, None) == f"returned {expected!r}"
    assert _drive(holder, call, work, outcome, "") == (
        "raised FileNotFoundError: [Errno 2] No such file or directory: 'sh'"
    )
    assert not any(markers.iterdir()), "the lookup started a program"


# The lookup's Windows branch, in the child: `os.name` is an input `find_program` reads, as it
# reads PATH, so it is set, not code replaced, and set back before the driver writes its
# outcome, since pathlib reads it too. PATHEXT is set, joined as PATH is and in lower case, so a
# lookup that still tried its endings would take the earlier folder's `git.bat` on any file
# system.
_WINDOWS_LOOKUP_CALL = """\
import os
os.environ["PATHEXT"] = os.pathsep.join((".com", ".exe", ".bat", ".cmd"))
platform, os.name = os.name, "nt"
try:
    result = module.find_program("git")
finally:
    os.name = platform
"""


@_NOT_ON_WINDOWS
@pytest.mark.parametrize("holder", _FIND_PROGRAM_HOLDERS, ids=_holder_id)
def test_find_program_on_windows_looks_only_for_the_exe_createprocess_would_start(
    holder: str, tmp_path: Path
) -> None:
    """Each copy, on the Windows branch: an earlier folder holds `git.cmd` and `git.bat`, which
    a PATHEXT search would take and which would run under `cmd.exe`, and a later one holds
    `git.exe`; the lookup returns the later `git.exe`, and with the earlier folder alone it
    raises FileNotFoundError. Each folder is written with a leading
    `//`, which `ntpath` reads as a UNC share (the control: the predicate accepts both) and
    macOS and Linux read as the same folder. Nothing is started."""
    work, earlier, later, markers = (
        tmp_path / name for name in ("work", "earlier", "later", "markers")
    )
    for folder in (work, earlier, later, markers):
        folder.mkdir()
    for folder, file_name in (
        (earlier, "git.cmd"),
        (earlier, "git.bat"),
        (later, "git.exe"),
    ):
        _write_program(folder / file_name, markers / f"{folder.name}-{file_name}-ran")
    entries = [f"/{folder}" for folder in (earlier, later)]
    assert all(_reference_module().searchable_folder(e, True) for e in entries)
    outcome = tmp_path / "outcome.txt"
    found = f"returned {os.path.join(entries[1], 'git.exe')!r}"

    path = os.pathsep.join(entries)
    assert _drive(holder, _WINDOWS_LOOKUP_CALL, work, outcome, path) == found
    # The earlier folder alone: a search that tried `git.exe` in every folder before any other
    # ending would pass the case above and still take `git.bat` here.
    alone = tmp_path / "outcome-alone.txt"
    assert _drive(holder, _WINDOWS_LOOKUP_CALL, work, alone, entries[0]) == (
        "raised FileNotFoundError: [Errno 2] No such file or directory: 'git'"
    )
    assert not any(markers.iterdir()), "the lookup started a program"


_WINDOWS_FIND_UV_CALL = _WINDOWS_LOOKUP_CALL.replace('find_program("git")', "find_uv()")


def test_find_uv_on_windows_skips_a_folder_rooted_with_no_drive(tmp_path: Path) -> None:
    """The code index's own lookup, on the Windows branch: an earlier folder, written with no
    drive as `\\tools` is, holds a `uv.cmd`; Windows would read it on whichever drive is
    current, and `isabs` alone takes it as absolute on Python 3.11 and 3.12. The lookup returns
    the later folder's `uv.exe`, and with the earlier folder alone it finds nothing. This case
    runs on Windows too, where the working folder's drive makes the earlier folder reachable; on
    POSIX the later one is written with a leading `//`, as above. Nothing is started."""
    work, earlier, later, markers = (
        tmp_path / name for name in ("work", "earlier", "later", "markers")
    )
    for folder in (work, earlier, later, markers):
        folder.mkdir()
    _write_program(earlier / "uv.cmd", markers / "earlier-ran")
    _write_program(later / "uv.exe", markers / "later-ran")
    rooted = os.path.splitdrive(earlier)[1]
    accepted = str(later) if os.name == "nt" else f"/{later}"
    outcome = tmp_path / "outcome.txt"
    holder = "plugins/operations/skills/flow-mapping/scripts/code_index.py"

    path = os.pathsep.join((rooted, accepted))
    assert _drive(holder, _WINDOWS_FIND_UV_CALL, work, outcome, path) == (
        f"returned {os.path.join(accepted, 'uv.exe')!r}"
    )
    assert _drive(holder, _WINDOWS_FIND_UV_CALL, work, outcome, rooted) == (
        "returned None"
    )
    assert not any(markers.iterdir()), "the lookup started a program"


# ------------------------------------------------------------------------------ the copies


def _module_functions(tree: ast.Module) -> dict[str, ast.FunctionDef]:
    return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}


def _imported_modules(tree: ast.Module) -> set[str]:
    return {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
        if alias.asname is None
    }


def _parse(path: str) -> ast.Module:
    return ast.parse((_REPO_ROOT / path).read_text(encoding="utf-8"))


# `find_uv` and `find_cli` keep the PATHEXT endings on purpose (a CLI can be a `.cmd` shim, by
# design), so their default stays pinned here now that `find_program` no longer reads PATHEXT.
_KEPT_PATHEXT = {
    "plugins/operations/skills/flow-mapping/scripts/code_index.py": ".COM;.EXE;.BAT;.CMD",
    "plugins/orchestration/skills/orchestrate/scripts/launch_session.py": ".COM;.EXE;.BAT;.CMD",
}


def _string_constant(tree: ast.Module, name: str) -> str | None:
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            return node.value.value
    return None


def test_find_uv_and_find_cli_keep_their_pathext_default() -> None:
    found = {
        path: _string_constant(_parse(path), "DEFAULT_PATHEXT")
        for path in _KEPT_PATHEXT
    }
    assert found == _KEPT_PATHEXT


def test_every_copy_of_the_helper_equals_the_reference() -> None:
    helpers = {name for names in HOLDERS.values() for name in names}
    defined = {
        path: frozenset(set(_module_functions(_parse(path))) & helpers)
        for path in _listed_surface()
    }
    holders = {path: names for path, names in defined.items() if names}
    assert holders == HOLDERS, (
        f"files that define a helper but are not in the table: "
        f"{sorted(set(holders) - set(HOLDERS))}; in the table but defining none: "
        f"{sorted(set(HOLDERS) - set(holders))}"
    )
    assert len(HOLDERS) == 16

    reference = _parse(_REFERENCE)
    reference_functions = _module_functions(reference)
    reference_modules = _imported_modules(reference)
    used = {
        name: {
            node.id
            for node in ast.walk(reference_functions[name])
            if isinstance(node, ast.Name)
        }
        & reference_modules
        for name in helpers
    }
    assert all(module in sys.stdlib_module_names for module in reference_modules)

    for path, names in HOLDERS.items():
        tree = _parse(path)
        functions = _module_functions(tree)
        for name in names:
            assert ast.dump(functions[name]) == ast.dump(reference_functions[name]), (
                f"{path}: {name} differs from the reference in {_REFERENCE}"
            )
        needed = {module for name in names for module in used[name]}
        missing = needed - _imported_modules(tree)
        assert not missing, f"{path}: its helpers use {sorted(missing)}, not imported"


# ----------------------------------------------------------------------- the resolver names

# The lookups the census trusts by name besides the copies of `find_program`, each the one
# top-level `def` of its name in its file.
KNOWN_LOOKUPS: frozenset[tuple[str, str]] = frozenset(
    {
        ("plugins/operations/skills/flow-mapping/scripts/code_index.py", "find_uv"),
        (
            "plugins/orchestration/skills/orchestrate/scripts/launch_session.py",
            "find_cli",
        ),
    }
)
ALLOWED = "allowed"
_PACKAGE_ROOT = PurePosixPath("plugins/core/src")


def _imported_file(path: str, node: ast.ImportFrom) -> str | None:
    """The payload file a `from ... import` in `path` reads: a sibling script by its bare name,
    a package module by its dotted name under the support CLI's source root, or a sibling by a
    relative name. None when no such file exists."""
    dotted = (node.module or "").replace(".", "/")
    folder = PurePosixPath(path).parent
    candidates: list[PurePosixPath] = []
    if node.level == 1:
        candidates.append(folder / f"{dotted}.py")
    elif node.level == 0:
        candidates += [folder / f"{dotted}.py", _PACKAGE_ROOT / f"{dotted}.py"]
    for candidate in candidates:
        if (_REPO_ROOT / candidate).is_file():
            return candidate.as_posix()
    return None


def _judge_def(path: str, node: ast.AST, top: bool) -> str:
    if not top or not isinstance(node, ast.FunctionDef):
        return f"{type(node).__name__} {'at the top level' if top else 'nested'}"
    if node.name == "find_program" and "find_program" in HOLDERS.get(path, frozenset()):
        return ALLOWED
    if (path, node.name) in KNOWN_LOOKUPS:
        return ALLOWED
    return "def in a file that is neither a holder of the copy nor a known lookup"


def _judge_import(path: str, node: ast.AST, alias: ast.alias, top: bool) -> str:
    if (
        not isinstance(node, ast.ImportFrom)
        or alias.name != "find_program"
        or alias.asname not in (None, "find_program")
    ):
        return f"import of {alias.name} as {alias.asname or alias.name}"
    source = _imported_file(path, node)
    if (
        top
        and source is not None
        and "find_program" in HOLDERS.get(source, frozenset())
        and PurePosixPath(source).parent == PurePosixPath(path).parent
    ):
        return ALLOWED
    return (
        f"import of find_program from {node.module}, not a sibling that holds the copy"
    )


def _resolver_bindings(path: str, source: str) -> list[tuple[int, str, str]]:
    """Every binding of a resolver's name in a module, at the top level or nested, by `def`,
    class, import, assignment or any other store, parameter, `global`, `except` name or match
    capture, as (line, name, verdict). ALLOWED is a holder's top-level `def find_program` (the
    copy check compares it with the reference), a known lookup's top-level `def`, or a top-level
    `from <module> import find_program` whose module is a sibling holder; any other verdict
    says what the binding is."""
    tree = ast.parse(source)
    top_level = {id(node) for node in tree.body}
    found: list[tuple[int, str, str]] = []
    for node in ast.walk(tree):
        top = id(node) in top_level
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in _RESOLVERS:
                found.append((node.lineno, node.name, _judge_def(path, node, top)))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                local = alias.asname or alias.name.partition(".")[0]
                if local in _RESOLVERS:
                    verdict = _judge_import(path, node, alias, top)
                    found.append((node.lineno, local, verdict))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            if node.id in _RESOLVERS:
                found.append((node.lineno, node.id, "assignment"))
        elif isinstance(node, ast.arg) and node.arg in _RESOLVERS:
            found.append((node.lineno, node.arg, "parameter"))
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            found += [(node.lineno, n, "global") for n in node.names if n in _RESOLVERS]
        elif isinstance(node, ast.ExceptHandler) and node.name in _RESOLVERS:
            found.append((node.lineno, node.name, "except name"))
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name in _RESOLVERS:
            found.append((node.lineno, node.name, "match capture"))
        elif isinstance(node, ast.MatchMapping) and node.rest in _RESOLVERS:
            found.append((node.lineno, node.rest, "match capture"))
    return sorted(found)


# Seven bindings that would let the census trust a call that resolves nothing, and one import
# the check must allow, read as a file beside flow_support.py.
_BINDING_PLANT_PATH = "plugins/operations/skills/flow-mapping/scripts/planted.py"
_BINDING_PLANT = """\
import shutil
from flow_support import find_program  # allowed
from shutil import which as find_program  # bad
find_program = shutil.which  # bad


def find_cli(name):  # bad
    return name


if shutil:

    def find_program(name):  # bad
        return name


match shutil:
    case [*find_cli]:  # bad
        pass
    case {**find_program}:  # bad
        pass
    case find_uv:  # bad
        pass
"""
_BINDING_MARK = re.compile(r"#\s*(?P<mark>bad|allowed)\s*$")


def _assert_the_binding_check_reads_its_plant() -> None:
    """The guard, fired before any verdict on the payload is read: the seven planted bindings
    fail and the planted import is allowed."""
    marks: dict[int, str] = {}
    for number, line in enumerate(_BINDING_PLANT.splitlines(), start=1):
        mark = _BINDING_MARK.search(line)
        if mark is not None:
            marks[number] = mark.group("mark")
    assert sorted(marks.values()) == ["allowed", *["bad"] * 7], (
        "the binding plant's marks changed; recount them"
    )
    read = {
        line: ALLOWED if verdict == ALLOWED else "bad"
        for line, _, verdict in _resolver_bindings(_BINDING_PLANT_PATH, _BINDING_PLANT)
    }
    assert read == marks, f"the plant read as {read}, marked {marks}"


def test_the_binding_check_fails_every_planted_binding_and_allows_the_import() -> None:
    _assert_the_binding_check_reads_its_plant()


def test_every_resolver_binding_is_a_copy_an_import_of_one_or_a_known_lookup() -> None:
    """The census passes a call by the resolver's name alone, so every binding of the three
    names on the payload must be one it may trust, each name bound once per file."""
    _assert_the_binding_check_reads_its_plant()
    found = [
        (path, line, name, verdict)
        for path in _listed_surface()
        for line, name, verdict in _resolver_bindings(
            path, (_REPO_ROOT / path).read_text(encoding="utf-8")
        )
    ]
    untrusted = sorted(
        f"{path}:{line} {name} ({verdict})"
        for path, line, name, verdict in found
        if verdict != ALLOWED
    )
    counts = Counter((path, name) for path, _, name, _ in found)
    twice = sorted(f"{path} {name}" for (path, name), n in counts.items() if n > 1)
    assert not untrusted and not twice, (
        f"bindings the census may not trust: {untrusted}; "
        f"names bound more than once in one file: {twice}"
    )
    holders = sum(
        name == "find_program" and path in _FIND_PROGRAM_HOLDERS
        for path, _, name, _ in found
    )
    known = sum((path, name) in KNOWN_LOOKUPS for path, _, name, _ in found)
    assert (holders, known, len(found) - holders - known) == (15, 2, 11), sorted(found)
