"""Name the test files that a change can reach, for the last run on this machine; the pipeline runs the whole suite.

    uv run pytest -q -n <processes> --basetemp <scratch>/pt $(uv run python -B tests/affected_tests.py [<base>])

Standard output holds test files and nothing else. It stays EMPTY when the whole suite has to run: pytest with no file
named runs everything, so each way this script can fail ends in the whole run, never in a smaller one. Standard error
is the log: the tip and whether its tree is clean, the base with the name it was given, the commit of this script, and
each file with its reason.

The change is everything between the merge base with `origin/main` and the working tree, untracked files included. A
branch that stands on another one names that branch as the one argument: else the files of the lower branch count as
this change. Chosen are:
- every changed test file, every test file that holds the name of one, and every test file that imports a changed
  Python file, step by step, but not through `cli.py`, which imports every command;
- every test file that holds the name of such a file, of its command, of its skill or of the folder of a program
  that a pack bundles, and every one that imports a helper module of `tests/` that holds one. Its package names
  `__main__.py`, which imports `cli.py`: so a change to `cli.py` brings the tests that start `python -m lemmi_ai_kit`;
- every test file with the mark `whole_surface`, because those read all shipped text and name no file;
- `test_commit_message_hygiene.py`, because no changed file stands for a commit message;
- `test_upstream_sync_notes.py` when a skill changed, because it reads the history of every skill and names none;
- `test_skill_script_tests.py`, which starts the tests that live inside the packs, when a skill is reached or
  one of those tests holds such a name.
This script and its own test do not count as tests that hold a name.
The whole suite runs when something changed that this script cannot follow (`_SHARED`: the set-up that tests share, the root
`conftest.py` with it, this script and every helper module of `tests/` too, and the pages of `plugins/_template/`, which a command copies), or a
file that is no Markdown page and that no test names.

It reads names and imports, not behaviour. A test that reaches the changed code in another way is not chosen: the
pipeline finds that one. So is a test that starts a command of two words, such as `lint body` for `body_lint.py`:
it holds no name of the module. The recipe is docs/working-on-the-kit.md's, "Tests that read every shipped file".
"""

import ast
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

_SHARED = re.compile(
    r"pyproject\.toml|uv\.lock|\.python-version|conftest\.py|\.github/workflows/.+|plugins/_template/.+"
    r"|tests/(?!fixtures/)(?:.*/)?(?!test_)[^/]+\.py"
)
_TEST = re.compile(r"tests/(?!fixtures/)(?:.*/)?test_[^/]+\.py")
_SKILL = re.compile(r"plugins/[^/]+/skills/([^/]+)/")
_FIXTURE = re.compile(r"tests/fixtures/([^/]+)")
# A program that a pack bundles: its tests name the folder, such as `fff`, and check each file by its digest.
_VENDOR = re.compile(r"plugins/[^/]+/vendor/([^/]+)/")
# The folder names these; `python -m <package>` runs the package's __main__.py.
_NAMELESS = ("SKILL.md", "README.md", "__init__.py", "__main__.py")
_SKILL_TESTS = "tests/test_skill_script_tests.py"
_MESSAGE_TESTS = "tests/test_commit_message_hygiene.py"
_SYNC_NOTE_TESTS = "tests/test_upstream_sync_notes.py"
_IN_PACK = re.compile(
    r"plugins/[^/]+/skills/(?:.*/)?test_[^/]+\.py"
)  # what _SKILL_TESTS starts
_SELF = ("tests/affected_tests.py", "tests/test_affected_tests.py")


def own_names(path: str) -> set[str]:
    """What a test would call this file: its name, a module's name, or the folder of a file many folders have."""
    parts = path.split("/")
    name = parts[-2] if parts[-1] in _NAMELESS and len(parts) > 1 else parts[-1]
    # `load_manifest` names manifest.toml, and the command `team-docs` is team_docs.py.
    stem = name.removesuffix(".py").removesuffix(".toml")
    names = {name, stem, stem.replace("_", "-")}
    if folder := _FIXTURE.match(path) or _VENDOR.match(path):
        names.add(folder[1])
    return names


def _imports(text: str) -> set[str]:
    """The last part of each name that a Python text imports."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            found |= {alias.name.rpartition(".")[2] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add((node.module or "").rpartition(".")[2])
            found |= {alias.name for alias in node.names}
    return found


def reached(changed: Sequence[str], python: Mapping[str, str]) -> dict[str, str]:
    """The changed files, then each Python file that imports one of them, step by step, with the reason.

    `cli.py` is left out: it imports every command, so through it each change would reach everything.
    """
    imports = {
        path: _imports(text)
        for path, text in python.items()
        if not path.endswith("/cli.py")
    }
    found = dict.fromkeys(changed, "changed")
    while True:
        stems = {Path(path).stem for path in found if path.endswith(".py")}
        more = {
            path: f"imports {min(hits)}"
            for path in imports
            if path not in found and (hits := imports[path] & stems)
        }
        if not more:
            return found
        found |= more


def _held(names: Iterable[str], text: str) -> str:
    """The longest of the names that the text holds."""
    return max((name for name in names if name in text), key=len, default="")


def choose(
    changed: Sequence[str], sources: Mapping[str, str], python: Mapping[str, str]
) -> tuple[dict[str, str], str]:
    """The test files to run, each with its reason, and one line on the whole; no file means the whole suite.

    `sources` holds the text of each Python file of `tests/` and of each test that lives inside a pack, `python` these
    and every Python file of the packs.
    """
    tests = [path for path in sources if _TEST.fullmatch(path)]
    # This script and its test hold whole names of the files they speak of, and neither runs a test of them.
    namers = {path: text for path, text in sources.items() if path not in _SELF}
    if not changed:
        return {}, "whole suite: nothing changed against the base"
    if shared := [path for path in changed if _SHARED.fullmatch(path)]:
        return {}, f"whole suite: shared set-up changed ({', '.join(shared)})"
    found = reached(changed, python)
    others = [path for path in found if not _TEST.fullmatch(path)]
    names = {name for path in others for name in own_names(path)}
    names |= {skill[1] for path in others if (skill := _SKILL.match(path))}
    # A test file can be read as text or loaded by its name, which no import shows.
    names |= {Path(path).stem for path in changed if _TEST.fullmatch(path)}
    # A helper module that holds a name stands for it, so the tests that import the helper follow.
    for _ in range(2):
        names |= {
            Path(path).stem
            for path in namers
            if path not in tests and _held(names, namers[path])
        }
    for path in others:
        if (
            not path.endswith(".md")
            and not _IN_PACK.fullmatch(path)
            and not any(_held(own_names(path), text) for text in namers.values())
        ):
            return {}, f"whole suite: no test names {path}"
    # A test inside a pack that holds a name runs only through _SKILL_TESTS.
    in_pack = next(
        (
            f"starts {path}, which names {name}"
            for path in sorted(namers)
            if _IN_PACK.fullmatch(path)
            and (name := _held(names - {Path(path).stem}, namers[path]))
        ),
        "",
    )
    chosen: dict[str, str] = {}
    for path in sorted(tests):
        if path in found:
            chosen[path] = found[path]
        elif "mark.whole_surface" in sources[path]:
            chosen[path] = "reads every shipped file"
        elif path == _MESSAGE_TESTS:
            chosen[path] = "reads the commit messages"
        elif path == _SYNC_NOTE_TESTS and any(_SKILL.match(item) for item in changed):
            chosen[path] = "reads the sync note of each changed skill"
        elif path == _SKILL_TESTS and any(_SKILL.match(item) for item in found):
            chosen[path] = "starts the tests inside the packs"
        elif path == _SKILL_TESTS and in_pack:
            chosen[path] = in_pack
        elif name := _held(names, sources[path]):
            chosen[path] = f"names {name}"
    if not chosen:
        return {}, "whole suite: no test file is chosen"
    left = len(tests) - len(chosen)
    return (
        chosen,
        f"affected area: {len(chosen)} of {len(tests)} test files; {left} are left to the pipeline",
    )


def _git(root: Path, *arguments: str) -> list[str]:
    done = subprocess.run(
        ["git", "-C", str(root), *arguments],
        capture_output=True,
        check=True,
        encoding="utf-8",
    )
    return [part for part in done.stdout.strip("\n").split("\0") if part]


def read(root: Path) -> tuple[dict[str, str], dict[str, str]]:
    """The two mappings that `choose` reads, from the files of a working tree."""
    texts = {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for path in [*(root / "tests").rglob("*.py"), *root.glob("plugins/**/*.py")]
    }
    python = {
        path: text
        for path, text in texts.items()
        if not path.startswith("tests/fixtures/") and "/assets/" not in path
    }
    return {
        path: text
        for path, text in python.items()
        if path.startswith("tests/") or _IN_PACK.fullmatch(path)
    }, python


def main(arguments: Sequence[str]) -> int:
    if len(arguments) > 1 or any(argument.startswith("-") for argument in arguments):
        print("usage: affected_tests.py [base commit]", file=sys.stderr)
        return 2
    try:
        root = Path(_git(Path(), "rev-parse", "--show-toplevel")[0])
        name = arguments[0] if arguments else "origin/main"
        base = _git(root, "merge-base", name, "HEAD")[0]
        tip = _git(root, "rev-parse", "HEAD")[0]
        script = _git(root, "log", "-1", "--format=%h", "--", "tests/affected_tests.py")
        dirty = _git(
            root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all"
        )
        changed = _git(root, "diff", "--name-only", "--no-renames", "-z", base)
        changed += _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    except (OSError, subprocess.CalledProcessError, IndexError) as error:
        print(f"whole suite: git could not name the change ({error})", file=sys.stderr)
        return 2
    try:
        chosen, summary = choose(changed, *read(root))
    # A half-written or undecodable file: the reason, not a traceback.
    except (OSError, SyntaxError, ValueError) as error:
        print(f"whole suite: a file could not be read ({error!r})", file=sys.stderr)
        return 2
    tree = f"tree NOT clean, {len(dirty)} files" if dirty else "clean tree"
    print(
        f"tip {tip}, {tree}; base {name} at {base}; script {''.join(script) or 'not committed'}",
        *(f"{path}: {reason}" for path, reason in chosen.items()),
        summary,
        sep="\n",
        file=sys.stderr,
    )
    if chosen:
        print("\n".join(chosen))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
