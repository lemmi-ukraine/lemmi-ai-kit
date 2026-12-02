"""A check-only pre-commit hook: it judges what is about to be committed and changes nothing.

`.githooks/pre-commit` runs this as `python -B tests/check_staged.py` from the root of the
clone being committed, which is where git runs a hook. It lives in `tests/`, beside its
test file, because basedpyright skips dot-folders: here the strict type check of the whole
suite covers it. It uses the standard library only and finds `ruff` and `basedpyright`
beside the interpreter that runs it, so the versions in the clone's own environment are
the ones that judge.

**What it reads.** The staged list is `git diff --cached --name-only --diff-filter=ACMR
-z`, kept to `*.py` and `*.pyi`, and each path's content is `git show :<path>`. Both read
the index git hands the hook, which is not always `.git/index`: during `git commit --
<paths>` git runs the hook on a temporary index that is HEAD with only the named paths
updated from the working tree. In a checkout several sessions share, such a commit
neither judges nor commits another session's staged files, and it judges the working-tree
copy of the paths it names, because that is what it commits.

**What it runs.** `ruff format --check` and `ruff check`, each as `--force-exclude
--stdin-filename <path> -`, so ruff judges the staged bytes under that path's own
settings and skips what `pyproject.toml` excludes. Then one basedpyright run over the
staged paths under the roots of `[tool.basedpyright] include`. Nothing here rewrites or
stages a file: no `--fix`, no `ruff format` without `--check`, no `git add`, and both
tools' stdin mode writes nothing.

**Exit status.** 0 when ruff finds nothing, whatever basedpyright says; 1 when ruff finds
something; 2 when the staged list or ruff could not run, because a check that cannot see
its subject is not a pass. The type check only reports. basedpyright reads imported
modules from the working tree, which in a shared checkout holds other sessions'
uncommitted files, so its verdict can be wrong in either direction, and a session cannot
fix a peer's file.
"""

import os
import re
import subprocess
import sys
import tomllib
import traceback
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

BANNER = (
    "check-only pre-commit hook (tests/check_staged.py): "
    "it reports, and never rewrites or stages a file"
)
OPT_OUT = "git config --unset core.hooksPath"
PYTHON_SUFFIXES = (".py", ".pyi")

TYPE_CHECK_LABEL = (
    "type check (basedpyright, contended verdict): it reads the shared working tree, "
    "where other sessions' uncommitted files live, so it can be wrong in either "
    "direction. It reports and never refuses a commit."
)
# What a staged file's working-tree copy is called when its bytes are not the staged ones.
DIFFERING_COPY = "working-tree copy differs from the staged content"

# basedpyright prints this line when it has checked; anything else is a tool that did not
# run, whatever its exit status was.
_RESULT_LINE = re.compile(r"\b\d+ errors?, \d+ warnings?\b")

# Long enough for a cold start on a busy machine, short enough that a hung checker does
# not hold a commit for ever; the type check reports and never refuses, so giving up is safe.
TYPE_CHECK_TIMEOUT_SECONDS = 180.0

# The two ruff runs per path: the label, its arguments, and what a finding means.
_RUFF_STEPS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("ruff format --check", ("format", "--check"), "would be reformatted"),
    ("ruff check", ("check",), "has findings"),
)


class CannotRun(Exception):
    """Something this hook depends on could not run, so the check could not finish."""


@dataclass(frozen=True)
class Finished:
    returncode: int
    stdout: bytes
    stderr: bytes

    @property
    def words(self) -> str:
        """What the command printed, stdout then stderr, decoded and trimmed."""
        return (self.stdout + self.stderr).decode("utf-8", errors="replace").strip()

    def brief(self, lines: int = 1) -> str:
        """The first non-empty lines of `words`, for a message that must stay short: git
        prints a whole usage text when it is run outside a work tree."""
        kept = [line.strip() for line in self.words.splitlines() if line.strip()]
        return " | ".join(kept[:lines]) or "no output"


@dataclass(frozen=True)
class Problem:
    path: str
    headline: str
    detail: str


def say(message: str = "") -> None:
    """Write one line as UTF-8 whatever code page the console uses, so that a character
    it cannot show is replaced and never fails the hook."""
    sys.stdout.buffer.write(f"{message}\n".encode("utf-8", errors="replace"))
    sys.stdout.buffer.flush()


def indented(text: str) -> str:
    return "\n".join(f"  {line}" if line else line for line in text.splitlines())


def describe(argv: Sequence[str]) -> str:
    """A command as a message names it: the tool's own name, not the path it ran from."""
    return " ".join([Path(argv[0]).stem, *argv[1:]])


def run(
    argv: Sequence[str], *, stdin: bytes = b"", timeout: float | None = None
) -> Finished:
    try:
        done = subprocess.run(
            list(argv), input=stdin, capture_output=True, check=False, timeout=timeout
        )
    except subprocess.TimeoutExpired as error:
        raise CannotRun(
            f"`{describe(argv)}` timed out after {error.timeout:g} s"
        ) from error
    except OSError as error:
        raise CannotRun(f"`{describe(argv)}` could not start: {error}") from error
    return Finished(done.returncode, done.stdout, done.stderr)


def tool(name: str) -> str:
    """A console script that sits beside this interpreter, so the clone's own pinned
    version runs; one that is not there is a tool that cannot run, never a pass."""
    suffix = ".exe" if sys.platform == "win32" else ""
    candidate = Path(sys.executable).parent / f"{name}{suffix}"
    if not candidate.is_file():
        raise CannotRun(
            f"`{name}` is not installed next to {sys.executable}; "
            "run `uv sync --dev` in the kit checkout"
        )
    return str(candidate)


def staged_python_paths() -> list[str]:
    argv = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"]
    try:
        done = run(argv)
    except CannotRun as error:
        raise CannotRun(f"the staged list could not be read: {error}") from error
    if done.returncode != 0:
        raise CannotRun(
            f"the staged list could not be read: `{describe(argv)}` exited "
            f"{done.returncode}: {done.brief()} (run this from inside a git work "
            "tree, as git runs a hook)"
        )
    names = [os.fsdecode(name) for name in done.stdout.split(b"\0") if name]
    return [name for name in names if name.endswith(PYTHON_SUFFIXES)]


def staged_content(path: str) -> bytes:
    done = run(["git", "show", f":{path}"])
    if done.returncode != 0:
        raise CannotRun(
            f"the staged content of {path} could not be read: `git show :{path}` "
            f"exited {done.returncode}: {done.brief()}"
        )
    return done.stdout


def judge_with_ruff(path: str, source: bytes) -> list[Problem]:
    ruff = tool("ruff")
    problems: list[Problem] = []
    for label, arguments, finding in _RUFF_STEPS:
        done = run(
            [ruff, *arguments, "--force-exclude", "--stdin-filename", path, "-"],
            stdin=source,
        )
        if done.returncode == 1:
            problems.append(Problem(path, f"{label}: {path} {finding}", done.words))
        elif done.returncode != 0:
            raise CannotRun(
                f"`{label}` could not process {path} (exit {done.returncode}): "
                f"{done.brief(3)}"
            )
    return problems


def member(value: object, key: str) -> object:
    """`value[key]` for a parsed TOML table, and None for anything else."""
    if isinstance(value, dict):
        return cast("dict[str, object]", value).get(key)
    return None


def include_roots() -> list[str]:
    try:
        parsed = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise CannotRun(f"pyproject.toml could not be read: {error}") from error
    include = member(member(member(parsed, "tool"), "basedpyright"), "include")
    if not isinstance(include, list):
        raise CannotRun("pyproject.toml has no [tool.basedpyright] include list")
    return [root for root in cast("list[object]", include) if isinstance(root, str)]


def is_under_a_root(path: str, roots: Sequence[str]) -> bool:
    """Whether `path` sits under one of the plain folder roots of an include list."""
    for root in roots:
        folder = root.removeprefix("./").rstrip("/")
        if folder in ("", ".") or path == folder or path.startswith(f"{folder}/"):
            return True
    return False


def differing_copies(paths: Sequence[str], staged: Mapping[str, bytes]) -> list[str]:
    differing: list[str] = []
    for path in paths:
        try:
            working = Path(path).read_bytes()
        except OSError:
            differing.append(path)
            continue
        if working != staged[path]:
            differing.append(path)
    return differing


def report_type_check(staged: Mapping[str, bytes]) -> None:
    """One basedpyright run over the staged paths under its include roots, as a report.

    A path outside the roots is left out so that the hook does not report what CI's own
    run would not; a path inside them that `exclude` names is skipped by basedpyright.
    Whatever happens here, the exit status of the hook does not change.
    """
    try:
        roots = include_roots()
        scope = [path for path in staged if is_under_a_root(path, roots)]
        if not scope:
            say("type check: no staged file is under basedpyright's include roots")
            return
        done = run(
            [tool("basedpyright"), "--pythonpath", sys.executable, *scope],
            timeout=TYPE_CHECK_TIMEOUT_SECONDS,
        )
    except CannotRun as error:
        say(f"type check NOT CHECKED: {error}")
        return
    if done.returncode not in (0, 1) or _RESULT_LINE.search(done.words) is None:
        say(
            f"type check NOT CHECKED: basedpyright exited {done.returncode} "
            f"without a result: {done.brief()}"
        )
        return
    say(TYPE_CHECK_LABEL)
    differing = differing_copies(scope, staged)
    if differing:
        say(f"  {DIFFERING_COPY}: {', '.join(differing)}")
    say(indented(done.words))


def run_checks() -> int:
    paths = staged_python_paths()
    if not paths:
        say("no Python file is staged for checking")
        return 0
    staged = {path: staged_content(path) for path in paths}
    problems = [
        problem for path in paths for problem in judge_with_ruff(path, staged[path])
    ]
    for problem in problems:
        say(problem.headline)
        if problem.detail:
            say(indented(problem.detail))
    report_type_check(staged)
    if problems:
        refused = sorted({problem.path for problem in problems})
        say(
            f"ruff found problems in {len(refused)} of {len(paths)} staged Python "
            "file(s), so the commit is refused. This hook changed nothing: fix the "
            "files, stage the fixes and commit again."
        )
        return 1
    say(
        f"ruff: no findings in {len(paths)} staged Python file(s) "
        "(a path pyproject.toml excludes is skipped by ruff)"
    )
    return 0


def main() -> int:
    say(BANNER)
    try:
        return run_checks()
    except CannotRun as error:
        say(f"COULD NOT RUN: {error}")
    except Exception:
        # A defect in this checker must not read as "ruff found something" (exit 1).
        say(
            f"COULD NOT RUN: unexpected failure in the checker:\n{traceback.format_exc()}"
        )
    say(
        "The check could not finish, so the commit is refused: a check that cannot "
        f"run is not a pass. To opt out of this hook: {OPT_OUT}"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
