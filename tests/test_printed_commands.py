"""Every command a shipped file prints is the one form that runs where it is read.

A skill prints a command for a model to run, and an installed plugin is not a checkout. At
c02f235, the commit before this test, the printed lines had drifted into four shapes that
nothing parsed: a `NAME=value` in front of the command, the bare `python -m lemmi_ai_kit` that
only a source checkout can import, a `lint` or `audit-skills` with no `--project` (under `uv
--directory` the working directory is the plugin, so discovery starts there: a single-file lint
target exits 2 for a file that is not there, and `lint all` prints a pass having measured the
plugin's own directory), and `list learnings`, a mode the parser does not have. A fifth shape,
the console script a plugin install never places, was printed in no shipped file at that
commit; the scan reads it as a guard, beside the hygiene scan that forbids it in skills.

THE ONE FORM, for a command that reaches the support CLI from a skill:

    uv run --no-project --directory "${ROOT}/src" python -B -m lemmi_ai_kit <sub> <args> ...

with nothing before it. `ROOT` is `CLAUDE_PLUGIN_ROOT` in a core file and `KIT_CORE_PLUGIN_ROOT`
in any other pack, which locates core through its kit-setup skill. `KIT_PLUGIN_ROOT` is allowed
only in a file that assigns it, which is kit-setup. The one other form is the checkout form of
`new-pack`, printed in the pack template, which never installs.

THE SCRIPT FORM, for a command that runs a skill's own script, held in `tests/script_form.py`:

    uv tool run --python "~=3.11" python -B -E "<script path>" <args> ...

with nothing before it and the path in double quotes. `uv tool run` reads no `.venv`,
`.python-version`, `uv.toml` or `[tool.uv]` table of the consuming project or a folder above it, so
the project cannot choose the Python that runs the kit's code; `~=3.11` is the floor, and it
survives a shell that drops the quotes, where `>=` would become a redirect. `-B` keeps bytecode out
of the plugin, and `-E` makes Python ignore the `PYTHON*` variables, so a `PYTHONPATH` set for
the session cannot load a project's module first. It takes no
`--directory`, because a script reads the working directory as the project root, and no `-I`: `-I`
also takes the script's own folder off the import path, and a script that imports a module beside
it (`validate_register.py`, `validate_flow_map.py`) would fail. A call from one core skill to
another's script goes through `${CLAUDE_PLUGIN_ROOT}/skills/<skill>/scripts/`. A python call that
runs no script (`python -c`, `python -m`, a bare `python`) is not read by this rule, and the hooks
keep their own launcher form in the hooks files under `plugins/core/hooks/`, which this scan does
not read.

THE SCAN. The surface is two lists that must not overlap: every shipped markdown file outside
the assets tree, and every text file of the assets tree. A printed command is a fenced line or an
inline code span that holds `-m lemmi_ai_kit`, the console script or a python run of a script; a
span that opens with a subcommand and has arguments is parsed too, which is how `list learnings`
is caught though it names no module. Each is parsed with the kit's own parser, `_build_parser()`,
and each printed `drain_audit.py` line with that script's own `build_parser()`. FILE is also
checked before the options on the tokens, because Python 3.12 reads `lint handoffs --project DIR
FILE` and 3.11 refuses it, so a parse alone would pass on one and fail on the other. Every python
run of a script in an element is held to the script form, a run nested in a quoted argument
(`--cmd '...'`) included, because the called script runs it.

WHAT KEEPS IT HONEST. The surface is stated in numbers the test asserts and was cross-checked by
two instruments (git's list against a walk of the tree). The printed commands are cross-checked
the same way: a raw count of every mention of the module and of every python run of a script per
file against the count the extractor found, so a mention outside any code span fails by name
instead of being unseen. Each rule is fired at a planted positive before its silence on the real
files is believed.

THE USAGE TEXT. A skill script's module docstring is what `--help` prints for some scripts and
what a session copies from all of them, so every python run of a script in it is held to the
script form as well, no line of it opens a command with a `NAME=value`, and a pytest run in it
carries `-B` before `-m pytest` and `-p no:cacheprovider` after it, which keep `__pycache__` and
`.pytest_cache` out of the plugin. A line that ends in a backslash is read with the next, as a
shell reads it, so a run wrapped to fit a help's width is held to the form whole. Its surface is
every `.py` file under a skill's `scripts/` folder, git's list cross-checked by a walk.

THE RAW SCAN. A command can print the old script form where no element above holds a script
path: in prose (`Use uv run --no-project python -B for these tools`), in a script's usage text, in
a hook's command or in a server's argument list. So a second scan reads every text file under
`plugins/` as raw text, each JSON object's `command` and `args` joined into one line, and in a
`.py` file each list, tuple and `+` chain joined (a string as its text, a variable as its name,
since one named `uv` holds the uv to run, a list or tuple in a chain as its parts) and each string
whose value holds the form where its source lines do not (adjacent literals, as in wrapped usage
text). It refuses `uv`, `run`, `--no-project` and `python`, `python3` or `python3.N`, in that
order with only options between, and `uv`, `run`, such a python and `-m pytest`, which runs a
skill's tests on the project's Python and pytest, unless `--directory` is one of the options: that
is the support CLI's form, which stays. Not read: a command built any other way, such as a format
string filled at run time, a list built up by `append`, or a Python list in a markdown file; and a
skill's tests run through `uv run` in another shape, such as `uv run pytest "<path>"`,
`uv run -m pytest` or `uv run python -B -mpytest`, none of which is in the tree. Its exceptions
are a file and a number each. The files it reads are git's list,
cross-checked by a walk of the tree less what git ignores.

NOT SCANNED, and a decision for the operator: `docs/` and `AGENTS.md` print commands that run
from a clone of this repository (some behind an environment prefix), not from an installed
plugin, so the one-form rule was not extended to them.
"""

import argparse
import ast
import contextlib
import functools
import importlib.util
import io
import json
import re
import shlex
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import NamedTuple, cast

import pytest
from script_form import FORM

from lemmi_ai_kit.cli import _build_parser  # pyright: ignore[reportPrivateUsage]
from lemmi_ai_kit.manifest import PACKS, assets_root

pytestmark = pytest.mark.whole_surface

_REPO_ROOT = Path(__file__).resolve().parents[1]
_ASSETS = "plugins/core/src/lemmi_ai_kit/assets/"
_TEMPLATE = "plugins/_template/"
_ASSET_SUFFIXES = frozenset({".md", ".toml", ".txt", ".json", ".yaml", ".yml"})
_DRAIN_AUDIT = (
    _REPO_ROOT
    / "plugins"
    / "learning"
    / "skills"
    / "learning-consolidator"
    / "scripts"
    / "drain_audit.py"
)


# --- the scan surface ---------------------------------------------------------------------


@functools.cache
def _published() -> tuple[str, ...]:
    """Everything under `plugins/` that a publish would carry, as git sees it.

    Tracked files plus untracked ones that are not ignored, because an unignored file under
    `plugins/` reaches an adopter whether or not it was ever committed.
    """
    result = subprocess.run(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "plugins",
        ],
        cwd=_REPO_ROOT,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:  # pragma: no cover - not a work tree
        pytest.fail("not a git work tree, so the shipped set cannot be listed")
    return tuple(
        sorted(
            raw
            for raw in result.stdout.decode("utf-8").split("\0")
            if raw and (_REPO_ROOT / raw).is_file()
        )
    )


def _markdown_surface() -> list[str]:
    return [p for p in _published() if p.endswith(".md") and not p.startswith(_ASSETS)]


def _asset_surface() -> list[str]:
    return [
        p
        for p in _published()
        if p.startswith(_ASSETS) and Path(p).suffix in _ASSET_SUFFIXES
    ]


def _walked(root: Path, suffixes: frozenset[str]) -> set[str]:
    """The second instrument for the surface: a walk of the tree, with no git in it."""
    return {
        path.relative_to(_REPO_ROOT).as_posix()
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix in suffixes
        and "__pycache__" not in path.parts
    }


# --- reading the printed commands out of markdown -------------------------------------------


class _Element(NamedTuple):
    """One fenced command line (continuations joined) or one inline code span."""

    line: int
    text: str
    fenced: bool


_FENCE = re.compile(r"^\s*(?P<ticks>`{3,}|~{3,})(?P<rest>.*)$")
_SPAN = re.compile(
    r"(?<!`)(?P<ticks>`+)(?!`)(?P<body>.+?)(?<!`)(?P=ticks)(?!`)", re.DOTALL
)
_QUOTE = re.compile(r"^\s{0,3}(?:>\s?)+")
_NEWLINE = re.compile(r"\r?\n")


def _split_lines(text: str) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """(command lines of fenced blocks, prose lines), each with its 1-based line number.

    A fence labelled markdown holds a template that has inline spans of its own, so its
    lines are prose. A fence marker ends the paragraph it interrupts.
    """
    code: list[tuple[int, str]] = []
    prose: list[tuple[int, str]] = []
    opened: str | None = None
    template = False
    for number, raw in enumerate(_NEWLINE.split(text), 1):
        fence = _FENCE.match(raw)
        if fence is not None:
            ticks, rest = fence["ticks"], fence["rest"].strip()
            if opened is None:
                opened = ticks
                template = rest.split(" ")[0].lower() in {"markdown", "md"}
                prose.append((number, ""))
                continue
            if ticks[0] == opened[0] and len(ticks) >= len(opened) and not rest:
                opened = None
                template = False
                prose.append((number, ""))
                continue
        if opened is not None and not template:
            code.append((number, raw))
        else:
            prose.append((number, _QUOTE.sub("", raw)))
    return code, prose


def _printed_elements(text: str) -> list[_Element]:
    """Every fenced command line and every inline code span of `text`."""
    code, prose = _split_lines(text)
    found: list[_Element] = []
    index = 0
    while index < len(code):
        number, raw = code[index]
        parts = [raw.rstrip()]
        while parts[-1].endswith("\\") and index + 1 < len(code):
            parts[-1] = parts[-1][:-1]
            index += 1
            parts.append(code[index][1].strip())
        joined = " ".join(" ".join(parts).split())
        if joined and not joined.startswith("#"):
            found.append(_Element(number, joined, True))
        index += 1

    paragraph: list[tuple[int, str]] = []

    def flush() -> None:
        if not paragraph:
            return
        body = "\n".join(line for _, line in paragraph)
        for span in _SPAN.finditer(body):
            line = paragraph[0][0] + body.count("\n", 0, span.start())
            found.append(_Element(line, " ".join(span["body"].split()), False))
        paragraph.clear()

    for number, line in prose:
        if line.strip():
            paragraph.append((number, line))
        else:
            flush()
    flush()
    return sorted(found)


def _broken_continuations(text: str) -> list[int]:
    """Lines of fenced blocks that end a backslash continuation with a comment.

    The shell reads `\\` followed by spaces as an escaped space, then reads the `#` as a
    comment, so the next line runs as a command of its own.
    """
    return [
        number for number, raw in _split_lines(text)[0] if re.search(r"\\\s+#", raw)
    ]


# --- the parser the commands must satisfy ---------------------------------------------------


def _cli_subcommands() -> tuple[str, ...]:
    """Every subcommand the CLI declares, from the parser that declares them."""
    for action in _build_parser()._actions:  # pyright: ignore[reportPrivateUsage]
        choices = cast("dict[str, object] | None", getattr(action, "choices", None))
        if choices:
            return tuple(sorted(choices))
    raise AssertionError(
        "the CLI parser declares no subcommands -- the probe is broken"
    )


_SUBS = "|".join(re.escape(name) for name in _cli_subcommands())
_MODULE = re.compile(r"-m\s+lemmi_ai_kit\b")
_CONSOLE = re.compile(rf"\blemmi-ai-kit\s+(?:{_SUBS})\b")
_SUBCOMMAND_LED = re.compile(rf"^(?:{_SUBS})\s+\S")
_ENV_PREFIX = re.compile(r"""^(?:[A-Za-z_][A-Za-z0-9_]*=(?:"[^"]*"|'[^']*'|\S*)\s+)+""")
_CANONICAL = re.compile(
    r'^uv run --no-project --directory "\$\{(?P<root>[A-Z_]+)\}/src" '
    r"python -B -m lemmi_ai_kit(?: |$)"
)
_CHECKOUT = re.compile(r"^uv run python -B -m lemmi_ai_kit(?: |$)")
_SHELL_CONTROL = re.compile(r"^(?:\||\|\||&&|;|&|\d?>.*)$")
# A python run of a script: `python` or `python3`, its short flags, then a `$VAR` or a `.py` path,
# quoted or not. `python -c`, `python -m`, `python -X utf8`, a bare `python` and `python *` run no
# script and do not match, and neither does `python` inside a longer word or path.
_PYTHON_RUN = re.compile(
    r"""(?<![\w./-])python3?(?P<flags>(?:\s+-[A-Za-z]+)*)\s+["']?(?P<target>\$\{?\w+\}?[^\s"']*|[^\s"']*\.py\b)"""
)
# THE SCRIPT FORM from its one source: what stands before `python`, and python's first flags.
_SCRIPT_LAUNCHER, _PYTHON_WORD, _SCRIPT_FLAG_TEXT = FORM.partition(" python ")
assert _PYTHON_WORD, f"no ` python ` in the form {FORM!r}"
_SCRIPT_FORM = f"{_SCRIPT_LAUNCHER} "
_SCRIPT_FLAGS = _SCRIPT_FLAG_TEXT.split()


def _dummy(name: str) -> str:
    lowered = name.lower()
    for marker, value in (
        ("file", "HANDOFF.md"),
        ("project", "PROJECT"),
        ("skills", "SKILLS"),
        # `usage sweep` and `usage table` parse `--since` and `--until` as dates.
        ("yyyy-mm-dd", "2027-01-04"),
    ):
        if marker in lowered:
            return value
    return "ROOT"


def _fill(text: str) -> str:
    """Stand-ins for the placeholders a printed command carries: optional `[...]` tokens
    are dropped, `${VAR}` and `<name>` become a dummy word."""
    text = re.sub(r"\[[^\[\]]*\]", " ", text)
    text = re.sub(r"\$\{([A-Za-z_]+)\}", lambda match: _dummy(match[1]), text)
    return re.sub(r"<([^<>]+)>", lambda match: _dummy(match[1]), text)


def _tokens(text: str) -> tuple[list[str], str]:
    """The shell words of a filled command, cut at the first pipe or redirect."""
    try:
        words = shlex.split(_fill(text))
    except ValueError as error:
        return [], f"cannot be split into shell words: {error}"
    for index, word in enumerate(words):
        if _SHELL_CONTROL.match(word):
            return words[:index], ""
    return words, ""


def _parse(
    parser: argparse.ArgumentParser, argv: list[str]
) -> tuple[argparse.Namespace | None, str]:
    stderr = io.StringIO()
    try:
        with contextlib.redirect_stderr(stderr):
            return parser.parse_args(argv), ""
    except SystemExit:
        message = " ".join(stderr.getvalue().split())
        return None, message.rsplit("error: ", 1)[-1]


def _cli_namespace(command: str) -> tuple[list[str], argparse.Namespace | None, str]:
    """The kit parser's reading of what follows `-m lemmi_ai_kit` in `command`."""
    module = _MODULE.search(command)
    assert module is not None, f"not a module command: {command!r}"
    words, problem = _tokens(command[module.end() :])
    if problem:
        return words, None, problem
    namespace, error = _parse(_build_parser(), words)
    return words, namespace, error


def _load(script: Path, name: str) -> ModuleType:
    """Import a script by path, without leaving bytecode inside the pack payload."""
    spec = importlib.util.spec_from_file_location(name, script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


@functools.cache
def _drain_audit_parser() -> argparse.ArgumentParser:
    module = _load(_DRAIN_AUDIT, "drain_audit_printed_commands")
    return cast(argparse.ArgumentParser, module.build_parser())


# --- the rules ------------------------------------------------------------------------------


class _Finding(NamedTuple):
    line: int
    rule: str
    message: str
    command: str


# `--project` names the consuming project. Under `uv --directory` the working directory is the
# plugin's `src/`, so a relative root resolves inside the plugin, and `lint all` then measures
# nothing and still prints a pass. A printed placeholder therefore says the root is absolute:
# `<absolute project root>`, `team-project`'s `<absolute team project>`, or the variable the
# other packs are told to keep absolute.
_ABSOLUTE_ROOT = re.compile(
    r"^(?:<absolute [^<>]*(?:root|project)>|\$\{KIT_PROJECT_ROOT\})$"
)
_PLAIN_ROOT = "<project root>"

# A printed `--project "<project root>"` that a file ships without the word absolute may be
# accepted where it stands, by file and by number. The list is empty: the three skills that
# the first wave shipped with the plain placeholder print the absolute one now, so nothing is
# accepted. An entry here is a file and how many plain placeholders it may print;
# `test_the_plain_project_placeholders_are_exactly_the_pending_ones` fails when a file prints
# more or fewer, so a listed file that is fixed must leave the list, and a file that goes back
# to the plain placeholder fails until it is fixed or listed.
_PENDING_PLAIN_ROOT: dict[str, int] = {}


def _raw_project(command: str) -> str | None:
    """The `--project` value as printed, before any placeholder is filled in."""
    module = _MODULE.search(command)
    if module is None:
        return None
    try:
        words = shlex.split(command[module.end() :])
    except ValueError:
        return None
    for index, word in enumerate(words):
        if word == "--project":
            return words[index + 1] if index + 1 < len(words) else None
        if word.startswith("--project="):
            return word.split("=", 1)[1]
    return None


# The multi-service subcommands' path flags run under the same `uv --directory`, so a relative
# path resolves inside the plugin there too, so every path argument is absolute. Their
# printed placeholders say so: `<absolute workspace folder>`, `<absolute spec folder>`,
# `<absolute flow document>`, `<absolute folder>` for service-index's tracked location. `--from`
# is the folder `team-project where` asks about, `--compare` the states file of `board --page`.
_PATH_FLAGS = (
    "--workspace",
    "--spec",
    "--flows",
    "--tracked-location",
    "--aggregate",
    "--from",
    "--compare",
)
_ABSOLUTE_PLACEHOLDER = re.compile(r"^<absolute [^<>]+>$")


def _raw_paths(command: str) -> list[tuple[str, str]]:
    """Every path flag of `command` with its value as printed, before any placeholder is
    filled in; `--flows` may repeat."""
    module = _MODULE.search(command)
    if module is None:
        return []
    try:
        words = shlex.split(command[module.end() :])
    except ValueError:
        return []
    found: list[tuple[str, str]] = []
    for index, word in enumerate(words):
        flag, equals, value = word.partition("=")
        if flag not in _PATH_FLAGS:
            continue
        if equals:
            found.append((flag, value))
        elif index + 1 < len(words):
            found.append((flag, words[index + 1]))
    return found


# A path a subcommand takes by position instead of by flag, named as a finding names it: the
# brief file of `brief-check`. An option takes the word after it as its value unless the parser
# declares that it takes none (`--baseline`), so a path printed after such an option is read too.
_PATH_POSITIONALS = {"brief-check": "the brief argument"}


def _raw_positionals(command: str) -> list[tuple[str, str]]:
    """The path a subcommand of `_PATH_POSITIONALS` takes by position, as printed: the first word
    after the subcommand that is neither an option nor an option's value."""
    module = _MODULE.search(command)
    if module is None:
        return []
    try:
        words = shlex.split(command[module.end() :])
    except ValueError:
        return []
    name = _PATH_POSITIONALS.get(words[0]) if words else None
    if name is None:
        return []
    without_value = _options_without_value(words[0])
    skip = False
    for word in words[1:]:
        if skip:
            skip = False
        elif word.startswith("-"):
            skip = "=" not in word and word not in without_value
        else:
            return [(name, word)]
    return []


def _expected_root(relative: str) -> str:
    """The plugin-root variable a printed command may use in this file."""
    pack = relative.split("/")[1]
    return "CLAUDE_PLUGIN_ROOT" if pack == "core" else "KIT_CORE_PLUGIN_ROOT"


def _module_problems(
    text: str, relative: str, assigned: frozenset[str]
) -> list[tuple[str, str]]:
    problems: list[tuple[str, str]] = []
    command = text
    prefix = _ENV_PREFIX.match(command)
    if prefix is not None:
        name = prefix.group(0).split("=", 1)[0]
        problems.append(
            (
                "env-prefix",
                f"sets {name} before the command; a printed command sets nothing first",
            )
        )
        command = command[prefix.end() :]

    canonical = _CANONICAL.match(command)
    checkout = _CHECKOUT.match(command)
    if canonical is None and checkout is None:
        problems.append(
            (
                "bare-module",
                "does not open with `uv run --no-project --directory "
                '"${ROOT}/src" python -B -m lemmi_ai_kit`, the one form that runs from '
                "an installed plugin",
            )
        )
    if canonical is not None:
        root = canonical["root"]
        if root == "KIT_PLUGIN_ROOT":
            if root not in assigned:
                problems.append(
                    (
                        "unassigned-variable",
                        "uses ${KIT_PLUGIN_ROOT}, which only a file that assigns it may "
                        "print (kit-setup does)",
                    )
                )
        elif root != _expected_root(relative):
            problems.append(
                (
                    "root-variable",
                    f"uses ${{{root}}}, but a file of this pack prints "
                    f"${{{_expected_root(relative)}}}",
                )
            )

    words, namespace, error = _cli_namespace(command)
    # From the tokens, before the parse: Python 3.11 fails the parse itself on this shape.
    problems += _positional_position_problems(words)
    if namespace is None:
        problems.append(("parse", f"the kit's parser refuses it: {error}"))
        return problems

    subcommand = cast(str, namespace.command)
    if checkout is not None and (
        not relative.startswith(_TEMPLATE) or subcommand != "new-pack"
    ):
        problems.append(
            (
                "checkout-form",
                "is the checkout form, which only the pack template prints for `new-pack`: "
                "it never installs",
            )
        )
    if canonical is not None:
        project_flag = {
            "lint": "project",
            "audit-skills": "project",
            "publish-check": "repo",
            "new-pack": "repo",
            "brief-check": "workspace",
            "spec-check": "workspace",
            "service-index": "workspace",
            "team-map": "workspace",
            "team-project": "project",
            "cite-check": "project",
            "board": "project",
            "usage": "project",
            "learnings-file": "project",
        }.get(subcommand)
        given = project_flag and getattr(namespace, project_flag)
        if subcommand == "team-project" and namespace.action == "where":
            project_flag, given = "from", namespace.start
        if project_flag and given is None:
            problems.append(
                (
                    "no-project",
                    f"has no --{project_flag}: under `uv --directory` the working directory "
                    "is the plugin, so the check measures that directory, not the project",
                )
            )
        if subcommand == "board" and not (namespace.plans or namespace.page):
            # The parser takes PLAN as optional, because `--page` has none; the command refuses this.
            problems.append(("no-plan", "names no PLAN and has no --page"))
        if subcommand == "scaffold" and cast(str, namespace.target) == ".":
            problems.append(
                (
                    "no-project",
                    "scaffolds `.`, which is the plugin under `uv --directory`; name the "
                    "project as the target",
                )
            )
        printed_root = _raw_project(command)
        if (
            printed_root is not None
            and not _ABSOLUTE_ROOT.match(printed_root)
            and not (printed_root == _PLAIN_ROOT and relative in _PENDING_PLAIN_ROOT)
        ):
            problems.append(
                (
                    "relative-project",
                    f"passes {printed_root!r} as the project root without saying it is "
                    "absolute: a relative root resolves inside the plugin under `uv "
                    "--directory`, so the check measures nothing and still passes. Print "
                    "`<absolute project root>`",
                )
            )
        problems += [
            (
                "relative-project",
                f"passes {value!r} to {flag} without saying it is absolute: a relative "
                "path resolves inside the plugin under `uv --directory`. Print an "
                "`<absolute ...>` placeholder",
            )
            for flag, value in (*_raw_paths(command), *_raw_positionals(command))
            if not _ABSOLUTE_PLACEHOLDER.match(value)
        ]
    return problems


def _subcommand_parser(name: str) -> argparse.ArgumentParser:
    """The kit parser's parser for the subcommand `name`."""
    for action in _build_parser()._actions:  # pyright: ignore[reportPrivateUsage]
        choices = cast(
            "dict[str, argparse.ArgumentParser] | None",
            getattr(action, "choices", None),
        )
        if choices and name in choices:
            return choices[name]
    raise AssertionError(
        f"the CLI parser declares no `{name}` subcommand -- the probe is broken"
    )


@functools.cache
def _valued_options() -> frozenset[str]:
    """The options of `lint` that take a value, read off the parser that declares them."""
    return frozenset(
        option
        for declared in _subcommand_parser("lint")._actions  # pyright: ignore[reportPrivateUsage]
        if declared.nargs != 0
        for option in declared.option_strings
    )


@functools.cache
def _options_without_value(name: str) -> frozenset[str]:
    """The options of the subcommand `name` that take no value, read off the parser that
    declares them, as `_valued_options` reads those of `lint`."""
    return frozenset(
        option
        for declared in _subcommand_parser(name)._actions  # pyright: ignore[reportPrivateUsage]
        if declared.nargs == 0
        for option in declared.option_strings
    )


def _positional_position_problems(words: list[str]) -> list[tuple[str, str]]:
    """The target and FILE of `lint` go before every option.

    Python 3.11 stops reading positionals at the first option, so `lint handoffs --project
    DIR FILE` is refused there and read from 3.12 on. A parse alone would pass on one
    interpreter and fail on the other, so the order is checked on the tokens.
    """
    if not words or words[0] != "lint":
        return []
    after_option = False
    skip = False
    for word in words[1:]:
        if skip:
            skip = False
        elif word.startswith("-"):
            after_option = True
            skip = word in _valued_options()
        elif after_option:
            return [
                (
                    "file-after-option",
                    f"writes {word!r} after an option; Python 3.11 refuses that and 3.12 "
                    "reads it, so write the target and FILE directly after `lint`",
                )
            ]
    return []


def _drain_audit_argv(text: str) -> tuple[list[str] | None, str]:
    """What follows `drain_audit.py` in a printed line, or None when the line only names it.

    The second element is a reason the line could not be read at all, or empty."""
    if "drain_audit.py" not in text:
        return None, ""
    words, problem = _tokens(text)
    if problem:
        return None, problem
    script = next(
        (i for i, word in enumerate(words) if word.endswith("drain_audit.py")), -1
    )
    if script < 0 or script + 1 >= len(words):
        return None, ""  # names the script and prints no command
    return words[script + 1 :], ""


def _drain_audit_problems(text: str) -> list[tuple[str, str]]:
    argv, problem = _drain_audit_argv(text)
    if problem:
        return [("drain-audit", problem)]
    if argv is None:
        return []
    _, error = _parse(_drain_audit_parser(), argv)
    if error:
        return [("drain-audit", f"drain_audit's own parser refuses it: {error}")]
    return []


def _script_problems(text: str) -> list[tuple[str, str]]:
    """Each python run of a script in `text`, held to THE SCRIPT FORM.

    A run nested in a quoted argument (`--cmd 'python ...'`) is read as well: the called script
    runs it, so it is a printed command all the same."""
    problems: list[tuple[str, str]] = []
    for run in _PYTHON_RUN.finditer(text):
        if not text[: run.start()].endswith(_SCRIPT_FORM):
            problems.append(
                (
                    "bare-script",
                    f"runs a script without `{_SCRIPT_LAUNCHER}` in front of `python "
                    f"{' '.join(_SCRIPT_FLAGS)}`, the one form that runs a skill script where "
                    "it is read and lets no project choose its Python",
                )
            )
        elif run["flags"].split()[: len(_SCRIPT_FLAGS)] != _SCRIPT_FLAGS:
            problems.append(
                (
                    "script-form",
                    f"runs a script under `{_SCRIPT_LAUNCHER}` without "
                    f"`{' '.join(_SCRIPT_FLAGS)}` as the first flags; `-B` keeps bytecode out "
                    "of the plugin and `-E` keeps the `PYTHON*` variables from choosing what "
                    "the script imports",
                )
            )
        if text[run.start("target") - 1] != '"':
            problems.append(
                (
                    "unquoted-path",
                    "does not put the script path in double quotes: unquoted, a path with a "
                    "space splits into two words, and in single quotes a `${VAR}` is not expanded",
                )
            )
        if text[: run.start()].endswith(_SCRIPT_FORM) and "/../" in (
            "/" + run["target"].replace("\\", "/")
        ):
            problems.append(
                (
                    "parent-step",
                    "steps up with `..` in the script path: the FAQ's `ask` rule "
                    "`Bash(uv tool run *..*)` matches it, so the run asks, and is refused where "
                    "nobody can answer; reach a skill of the same pack through "
                    "`${CLAUDE_PLUGIN_ROOT}/skills/<skill>`",
                )
            )
    return problems


def _element_problems(
    element: _Element, relative: str, assigned: frozenset[str]
) -> list[tuple[str, str]]:
    text = element.text
    problems: list[tuple[str, str]] = []
    if _CONSOLE.search(text):
        problems.append(
            (
                "console-script",
                "names the `lemmi-ai-kit` console script, which a plugin install never places",
            )
        )
    if _MODULE.search(text):
        problems += _module_problems(text, relative, assigned)
    elif (
        not element.fenced and _SUBCOMMAND_LED.match(text) and not _CONSOLE.search(text)
    ):
        words, problem = _tokens(text)
        error = problem or _parse(_build_parser(), words)[1]
        if error:
            problems.append(("parse", f"the kit's parser refuses it: {error}"))
    if "drain_audit.py" in text:
        problems += _drain_audit_problems(text)
    problems += _script_problems(text)
    return problems


def _findings(relative: str, text: str) -> list[_Finding]:
    """Every problem of every printed command in one markdown text."""
    assigned = frozenset(re.findall(r"^\s*(KIT_[A-Z_]+)=", text, re.MULTILINE))
    found = [
        _Finding(element.line, rule, message, element.text)
        for element in _printed_elements(text)
        for rule, message in _element_problems(element, relative, assigned)
    ]
    found += [
        _Finding(
            number,
            "broken-continuation",
            "ends a backslash continuation with a comment; the next line runs on its own",
            "",
        )
        for number in _broken_continuations(text)
    ]
    return sorted(found)


def _render(relative: str, finding: _Finding) -> str:
    shown = f" -- {finding.command[:100]!r}" if finding.command else ""
    return f"{relative}:{finding.line}: [{finding.rule}] {finding.message}{shown}"


def _is_module_command(element: _Element) -> bool:
    return bool(_MODULE.search(element.text) or _CONSOLE.search(element.text))


def _is_printed_command(element: _Element) -> bool:
    """Everything the rules read: a module or console-script command, a span that opens with a
    subcommand and has arguments, a `drain_audit.py` line that prints arguments, and a python
    run of a script."""
    return (
        _is_module_command(element)
        or (not element.fenced and bool(_SUBCOMMAND_LED.match(element.text)))
        or _drain_audit_argv(element.text)[0] is not None
        or bool(_PYTHON_RUN.search(element.text))
    )


def _mentions(text: str) -> int:
    return (
        len(_MODULE.findall(text))
        + len(_CONSOLE.findall(text))
        + len(_PYTHON_RUN.findall(text))
    )


def _mention_gap(text: str) -> tuple[int, int]:
    """(mentions of the module in the raw text, mentions inside the extracted elements)."""
    seen = sum(_mentions(element.text) for element in _printed_elements(text))
    return _mentions(text), seen


def _read(relative: str) -> str:
    return (_REPO_ROOT / relative).read_text(encoding="utf-8")


# Files that print a support-CLI command in a code span or a fence today. The scan must keep
# reading a command out of each, or it has gone blind on the file it is named for.
_PRINT_A_COMMAND: tuple[str, ...] = (
    "plugins/core/skills/ai-changelog/SKILL.md",
    "plugins/core/skills/ai-improvement-tracker/SKILL.md",
    "plugins/core/skills/kit-setup/SKILL.md",
    "plugins/core/skills/kit-setup/references/workspace-mode.md",
    "plugins/learning/skills/session-retrospective/SKILL.md",
    "plugins/core/skills/task-learnings/SKILL.md",
    "plugins/orchestration/README.md",
    "plugins/skill-authoring/README.md",
    "plugins/orchestration/skills/parallel-session-safety/SKILL.md",
    "plugins/_template/README.md",
)

# Files the scan must contain whether or not they print a command.
_MUST_BE_SCANNED: tuple[str, ...] = (
    "plugins/core/skills/task-learnings/references/learnings-format.md",
    "plugins/learning/skills/session-retrospective/references/report-template.md",
    "plugins/skill-authoring/skills/skill-reviewer/references/review-checklist.md",
    "plugins/orchestration/skills/agent-delegate/SKILL.md",
    "plugins/orchestration/skills/branch-diff-review/SKILL.md",
)
_MUST_BE_SCANNED_ASSETS: tuple[str, ...] = (
    "plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md",
    "plugins/core/src/lemmi_ai_kit/assets/templates/CLAUDE.md",
)


# --- the tests ------------------------------------------------------------------------------


def test_the_scan_surface_is_what_it_claims() -> None:
    """A guard states its scan surface in numbers it asserts, cross-checked two ways."""
    markdown = _markdown_surface()
    assets = _asset_surface()
    assert len(markdown) > 120, (
        f"only {len(markdown)} shipped markdown files in the scan"
    )
    assert len(assets) > 8, f"only {len(assets)} asset text files in the scan"
    assert not set(markdown) & set(assets), "the two surfaces must not overlap"

    plugins = _REPO_ROOT / "plugins"
    walked_markdown = {
        p for p in _walked(plugins, frozenset({".md"})) if not p.startswith(_ASSETS)
    }
    assert assets_root().resolve() == (_REPO_ROOT / _ASSETS).resolve(), (
        "the imported package is not this checkout's, so a walk of its assets would read "
        "another tree than the one git lists"
    )
    walked_assets = _walked(assets_root(), _ASSET_SUFFIXES)
    assert set(markdown) == walked_markdown, (
        f"git lists {len(markdown)} markdown files and a walk finds {len(walked_markdown)}; "
        f"only one sees {sorted(set(markdown) ^ walked_markdown)} -- an ignored or deleted "
        "file in the payload"
    )
    assert set(assets) == walked_assets, (
        f"git lists {len(assets)} asset text files and a walk finds {len(walked_assets)}; "
        f"only one sees {sorted(set(assets) ^ walked_assets)}"
    )

    for name in (*_PRINT_A_COMMAND, *_MUST_BE_SCANNED):
        assert name in markdown, f"{name} is no longer in the markdown scan"
    for name in _MUST_BE_SCANNED_ASSETS:
        assert name in assets, f"{name} is no longer in the asset scan"

    elements = [
        element
        for relative in (*markdown, *assets)
        for element in _printed_elements(_read(relative))
    ]
    commands = [element for element in elements if _is_module_command(element)]
    assert len(commands) > 20, f"only {len(commands)} printed commands were found"
    drain = [e for e in elements if _drain_audit_argv(e.text)[0] is not None]
    assert len(drain) > 3, (
        f"only {len(drain)} printed `drain_audit.py` lines were found, so the parse of "
        "that script's own parser would be close to vacuous"
    )
    scripts = sum(len(_PYTHON_RUN.findall(element.text)) for element in elements)
    assert scripts > 40, (
        f"only {scripts} printed python runs of a script were found, so the script form "
        "would be checked on close to nothing"
    )
    for name in _PRINT_A_COMMAND:
        mine = [e for e in _printed_elements(_read(name)) if _is_module_command(e)]
        assert mine, f"the scan reads no printed command out of {name}"


def test_the_extractor_and_a_raw_count_agree_on_every_file() -> None:
    """Two instruments: the mentions of the module per file against the commands extracted.

    A mention outside any code span is a command the extractor never sees, so the raw count
    runs ahead and the file is named.
    """
    disagree = {
        relative: gap
        for relative in (*_markdown_surface(), *_asset_surface())
        if (gap := _mention_gap(_read(relative)))[0] != gap[1]
    }
    assert not disagree, (
        "files whose mentions of the module are not all inside a code span or a fence "
        "(raw count, extracted count): "
        + ", ".join(f"{k} {v}" for k, v in disagree.items())
    )


def test_every_printed_command_has_the_one_form_and_parses() -> None:
    problems: list[str] = []
    commands = 0
    breaking = 0
    stray = 0
    for relative in (*_markdown_surface(), *_asset_surface()):
        text = _read(relative)
        commands += sum(1 for e in _printed_elements(text) if _is_printed_command(e))
        found = _findings(relative, text)
        breaking += len({finding.line for finding in found if finding.command})
        stray += sum(1 for finding in found if not finding.command)
        problems += [_render(relative, finding) for finding in found]
    assert not problems, (
        f"{breaking} of {commands} printed commands break the one form, and {stray} fenced "
        f"line(s) end a continuation with a comment ({len(problems)} problems in all):\n"
        + "\n".join(problems)
    )


_CORE = "plugins/core/skills/demo/SKILL.md"
_OTHER = "plugins/orchestration/skills/demo/SKILL.md"
_UV = 'uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit'
_UV_OTHER = 'uv run --no-project --directory "${KIT_CORE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit'


def _fence(*lines: str) -> str:
    return "```bash\n" + "\n".join(lines) + "\n```\n"


# `cite-check` resolves its document and its `--tasks` file against the project root it is given,
# so those print relative and only `--project` must be there. This is the plant of
# citation-resolver#TC-39: with no `--project` the root is searched for from the working directory,
# which is the plugin's `src/` under `uv --directory`, so the root it finds, if any, is the plugin's
# and never the project's.
_CITE_CHECK_NO_PROJECT = f'{_UV} cite-check "x.md"'


_PLANTED: tuple[tuple[str, str, str], ...] = (
    (
        "env-prefix",
        _CORE,
        _fence(f'PYTHONDONTWRITEBYTECODE=1 {_UV} lint all --project "<project root>"'),
    ),
    (
        "env-prefix",
        _CORE,
        'Run (`PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" python -m lemmi_ai_kit lint\n'
        "   learnings --list-entries`) now.\n",
    ),
    ("bare-module", _CORE, "Run `python -m lemmi_ai_kit lint learnings` now.\n"),
    (
        "bare-module",
        _CORE,
        'Run `uv run python -m lemmi_ai_kit audit-skills --project "<project root>"`.\n',
    ),
    ("console-script", _CORE, _fence("lemmi-ai-kit lint all")),
    ("parse", _CORE, "The count is printed by `list learnings`.\n"),
    ("parse", _CORE, f'Run `{_UV} lint nowhere --project "<project root>"`.\n'),
    ("no-project", _CORE, _fence(f"{_UV} lint learnings")),
    ("no-project", _CORE, _fence(f"{_UV} audit-skills --fail-on major")),
    ("no-project", _CORE, _fence(f"{_UV} scaffold")),
    ("no-project", _CORE, _fence(f"{_UV} publish-check")),
    ("no-project", _CORE, _fence(_CITE_CHECK_NO_PROJECT)),
    ("no-project", _CORE, _fence(f"{_UV} learnings-file --task alpha-task")),
    ("no-project", _CORE, _fence(f"{_UV} board --page")),
    ("no-plan", _CORE, _fence(f'{_UV} board --project "<absolute project root>"')),
    (
        "relative-project",
        _CORE,
        _fence(
            f'{_UV} board --page --project "<absolute team project>" --compare <file>'
        ),
    ),
    (
        "relative-project",
        _CORE,
        _fence(f'{_UV} lint all --project "<project root>"'),
    ),
    ("relative-project", _CORE, _fence(f"{_UV} audit-skills --project .")),
    (
        "relative-project",
        "plugins/learning/skills/hypothesis-validator/SKILL.md",
        _fence(f"{_UV_OTHER} lint hypotheses --project ."),
    ),
    (
        "file-after-option",
        _OTHER,
        _fence(f'{_UV_OTHER} lint handoffs --project "${{KIT_PROJECT_ROOT}}" <file>'),
    ),
    (
        "root-variable",
        _OTHER,
        _fence(f'{_UV} lint all --project "${{KIT_PROJECT_ROOT}}"'),
    ),
    (
        "root-variable",
        _CORE,
        _fence(f'{_UV_OTHER} lint all --project "<project root>"'),
    ),
    (
        "unassigned-variable",
        _CORE,
        _fence(
            'uv run --no-project --directory "${KIT_PLUGIN_ROOT}/src" python -B -m '
            'lemmi_ai_kit scaffold "<project root>"'
        ),
    ),
    (
        "checkout-form",
        _CORE,
        _fence("uv run python -B -m lemmi_ai_kit new-pack rust --skill x"),
    ),
    (
        "drain-audit",
        _CORE,
        _fence('python "${CLAUDE_SKILL_DIR}/scripts/drain_audit.py" <snapshot>.md'),
    ),
    (
        "broken-continuation",
        _CORE,
        _fence("python scripts/extract_sessions.py \\  # path of the script", "  out/"),
    ),
    (
        "bare-script",
        _CORE,
        _fence('python -B "${CLAUDE_SKILL_DIR}/scripts/x.py" <target-branch>'),
    ),
    (
        "bare-script",
        _CORE,
        'Run `python "${CLAUDE_SKILL_DIR}/scripts/x.py" --report <file>` now.\n',
    ),
    ("bare-script", _OTHER, _fence('python "$S" census --root .specs')),
    (
        "bare-script",
        _CORE,
        _fence('uv run python -B "${CLAUDE_SKILL_DIR}/scripts/x.py" <target-branch>'),
    ),
    (
        "bare-script",
        _CORE,
        _fence(
            f'{FORM} "${{CLAUDE_PLUGIN_ROOT}}/skills/demo/scripts/probe.py" \\',
            "  --cmd 'python \"${CLAUDE_SKILL_DIR}/scripts/x.py\" --report {file}'",
        ),
    ),
    (
        "bare-script",
        _CORE,
        _fence(
            'uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/x.py" <file>'
        ),
    ),
    (
        "script-form",
        _CORE,
        _fence(f'{_SCRIPT_FORM}python "${{CLAUDE_SKILL_DIR}}/scripts/x.py" <file>'),
    ),
    (
        "script-form",
        _CORE,
        _fence(f'{_SCRIPT_FORM}python -B "${{CLAUDE_SKILL_DIR}}/scripts/x.py" <file>'),
    ),
    (
        "unquoted-path",
        _CORE,
        _fence(f"{FORM} ${{CLAUDE_SKILL_DIR}}/scripts/x.py <file>"),
    ),
    (
        "parent-step",
        _CORE,
        _fence(f'{FORM} "${{CLAUDE_SKILL_DIR}}/../other-skill/scripts/x.py" <file>'),
    ),
)

_CLEAN: tuple[tuple[str, str], ...] = (
    *(
        (_CORE, _fence(f'{_UV} board {rest} --project "<absolute team project>"'))
        for rest in (
            ".specs/<slug>/tasks.md",
            "--page",
            "--page --check",
            "--page --write --date <YYYY-MM-DD>",
            "--page --ref default",
            '--page --compare "<absolute states file>"',
        )
    ),
    (
        _CORE,
        _fence(
            f'{_UV} lint learnings --list-entries --project "<absolute project root>"'
        ),
    ),
    (_CORE, f'Run `{_UV} lint all --project "<absolute project root>"` now.\n'),
    (
        _CORE,
        _fence(
            f'{_UV} learnings-file --task <slug> --project "<absolute project root>"'
        ),
    ),
    (
        _CORE,
        'Run (`uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m\n'
        '   lemmi_ai_kit audit-skills --project "<absolute project root>"`) now.\n',
    ),
    (
        "plugins/learning/skills/hypothesis-validator/SKILL.md",
        _fence(f'{_UV_OTHER} lint hypotheses --project "<absolute project root>"'),
    ),
    (
        _OTHER,
        _fence(
            f'{_UV_OTHER} lint handoffs <file> --resolve-anchors --project "${{KIT_PROJECT_ROOT}}"',
            f'{_UV_OTHER} lint handoffs <file> --list-commands --project "${{KIT_PROJECT_ROOT}}"',
        ),
    ),
    (
        _OTHER,
        _fence(
            f'{_UV_OTHER} audit-skills --project "${{KIT_PROJECT_ROOT}}" \\',
            '  --skills-dir "${KIT_SKILLS_DIR}" --fail-on major',
        ),
    ),
    (
        _CORE,
        'KIT_PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT}"\n'
        + _fence(
            'uv run --no-project --directory "${KIT_PLUGIN_ROOT}/src" python -B -m '
            'lemmi_ai_kit scaffold "<project root>"'
        ),
    ),
    (
        "plugins/_template/README.md",
        _fence("uv run python -B -m lemmi_ai_kit new-pack <pack> --skill <skill-name>"),
    ),
    (_CORE, _fence(f'{_UV} lint all --project "<absolute project root>" | tail -3')),
    (
        _CORE,
        f"Run `{FORM} "
        '"${CLAUDE_SKILL_DIR}/scripts/drain_audit.py" <snapshot>.md HEAD`.\n',
    ),
    (
        _CORE,
        "The `lint learnings` target and the `audit-skills` subcommand are read-only.\n",
    ),
    (
        _CORE,
        _fence(
            f"{_UV} lint all \\",
            '  --project "<absolute project root>"',
            "# a comment line between commands is not a continuation",
            "git status",
        ),
    ),
    (
        _CORE,
        _fence(
            f'{_UV} lint all --project "<absolute project root>" --since 2026-01-01'
        ),
    ),
    (
        "plugins/operations/skills/flow-mapping/SKILL.md",
        _fence(
            f'{FORM} "$FLOW_SKILL/scripts/validate_flow_map.py" '
            '--project-root "$PROJECT" --code-root "$CODE" docs/flows/<slug>.md'
        ),
    ),
    (
        "plugins/core/skills/post-task-review/references/claim-boundaries.md",
        _fence('python -c "import <the app\'s entry module>"'),
    ),
    (_CORE, "Allow `Bash(python *)` in the project settings.\n"),
    # `cite-check` in the two shapes the shipped skills print it: the document and `--tasks`
    # relative to the project root, `--project` absolute (citation-resolver#TC-39's negative).
    (
        _CORE,
        _fence(
            f'{_UV} cite-check ".specs/<task-name>/<document>" '
            '--project "<absolute project root>" '
            '--tasks ".specs/<task-name>/reviews/cite-tasks-<document>-<YYYY-MM-DD>.md"'
        ),
    ),
    (
        _OTHER,
        f'Run `{_UV_OTHER} cite-check "tasks/TECH-<slug>-review.md" '
        '--project "${KIT_PROJECT_ROOT}" --at "<HEAD SHA>"` now.\n',
    ),
)


def test_every_rule_fires_on_its_planted_positive() -> None:
    """A rule never shown to fire has not been shown to work: at least one planted text per
    rule, and a rule with none fails the set comparison below."""
    for rule, relative, text in _PLANTED:
        fired = [finding.rule for finding in _findings(relative, text)]
        assert rule in fired, (
            f"the {rule!r} rule did not fire on its planted positive {text!r}; "
            f"the rules that did: {fired}"
        )
    assert {rule for rule, _, _ in _PLANTED} == {
        "env-prefix",
        "bare-module",
        "console-script",
        "parse",
        "no-project",
        "no-plan",
        "relative-project",
        "file-after-option",
        "root-variable",
        "unassigned-variable",
        "checkout-form",
        "drain-audit",
        "broken-continuation",
        "bare-script",
        "script-form",
        "unquoted-path",
        "parent-step",
    }, "a rule of the scan has no planted positive, or a planted positive names no rule"


def test_clean_text_raises_no_finding() -> None:
    """The negative half: each form the skills may print passes, so no rule is over-broad."""
    for relative, text in _CLEAN:
        found = [_render(relative, finding) for finding in _findings(relative, text)]
        assert not found, f"clean text was flagged: {text!r}\n" + "\n".join(found)


# `brief-check` takes its brief by position, and the absolute-placeholder rule reads that word as it
# reads a path flag. Each plant must raise exactly that finding: any other would mean the rule
# never read the line (a `parse` finding) or read it twice.
_BRIEF_CHECK_PLANTED: tuple[tuple[str, str, str], ...] = (
    (
        "the brief argument",
        _CORE,
        _fence(
            f'{_UV} brief-check "<brief file>" '
            '--workspace "<absolute workspace folder>"'
        ),
    ),
    (
        "the brief argument",
        _CORE,
        _fence(
            f"{_UV} brief-check .specs/order-events-v2/briefs/S3-billing.md "
            '--workspace "<absolute workspace folder>"'
        ),
    ),
    (
        "--workspace",
        _CORE,
        _fence(
            f'{_UV} brief-check "<absolute brief file>" --workspace "<workspace folder>"'
        ),
    ),
)
_BRIEF_CHECK_CLEAN: tuple[tuple[str, str], ...] = (
    (
        _CORE,
        _fence(
            f'{_UV} brief-check "<absolute brief file>" '
            '--workspace "<absolute workspace folder>"'
        ),
    ),
    (
        _OTHER,
        _fence(
            f'{_UV_OTHER} brief-check "<absolute brief file>" '
            '--workspace "<absolute workspace folder>"'
        ),
    ),
)


def test_each_planted_brief_check_line_fires_one_finding_naming_its_path() -> None:
    """multi-service-specs#TC-370, multi-service-specs#TC-371"""
    for named, relative, text in _BRIEF_CHECK_PLANTED:
        found = _findings(relative, text)
        assert [finding.rule for finding in found] == ["relative-project"], (
            text,
            found,
        )
        assert named in found[0].message, found[0].message


def test_the_canonical_brief_check_lines_raise_no_finding() -> None:
    """multi-service-specs#TC-372, with the Core form beside it: the negative of the plants above"""
    for relative, text in _BRIEF_CHECK_CLEAN:
        found = [_render(relative, finding) for finding in _findings(relative, text)]
        assert not found, f"clean text was flagged: {text!r}\n" + "\n".join(found)


# `--baseline` takes no value, so the word printed after it is the brief, and the absolute-placeholder
# rule must still read it. The plant prints that brief without the word absolute; the control prints
# it with the word and the flag last.
_NO_VALUE_PLANTED = _fence(
    f'{_UV} brief-check --baseline "<brief file>" '
    '--workspace "<absolute workspace folder>"'
)
_NO_VALUE_CLEAN = _fence(
    f'{_UV} brief-check "<absolute brief file>" '
    '--workspace "<absolute workspace folder>" --baseline'
)


def test_an_option_that_takes_no_value_leaves_the_brief_argument_checked() -> None:
    """accepted-findings-baseline#TC-35 (a) the brief printed after `--baseline` fires the
    absolute-placeholder rule, (b) the control fires nothing"""
    found = _findings(_CORE, _NO_VALUE_PLANTED)
    assert [finding.rule for finding in found] == ["relative-project"], found
    assert "the brief argument" in found[0].message, found[0].message
    clean = [_render(_CORE, finding) for finding in _findings(_CORE, _NO_VALUE_CLEAN)]
    assert not clean, "\n".join(clean)


# `spec-check`'s printed forms. Its path flags take the absolute-placeholder
# rule that `--project` takes, so each plant of that rule must also parse: a `parse` finding
# would mean the rule never read the line.
_SPEC_CHECK = (
    f'{_UV} spec-check --workspace "<absolute workspace folder>" '
    '--spec "<absolute spec folder>"'
)
_SPEC_CHECK_PLANTED: tuple[tuple[str, str, str], ...] = (
    ("relative-project", _CORE, _fence(f"{_UV} spec-check --workspace .")),
    (
        "relative-project",
        _CORE,
        _fence(f'{_UV} spec-check --workspace "<workspace folder>"'),
    ),
    ("relative-project", _CORE, _fence(f'{_SPEC_CHECK} --flows "<flow document>"')),
    (
        "relative-project",
        _CORE,
        _fence(f"{_SPEC_CHECK} --flows docs/flows/order-placed.md"),
    ),
    (
        "relative-project",
        _CORE,
        _fence(
            f'{_UV} spec-check --workspace "<absolute workspace folder>" '
            "--spec .specs/order-events-v2"
        ),
    ),
    ("parse", _CORE, _fence(f'{_UV} spec-check --spec "<absolute spec folder>"')),
    (
        "root-variable",
        _CORE,
        _fence(
            f'{_UV_OTHER} spec-check --workspace "<absolute workspace folder>" '
            '--spec "<absolute spec folder>"'
        ),
    ),
)
_SPEC_CHECK_CLEAN: tuple[tuple[str, str], ...] = (
    (_CORE, _fence(_SPEC_CHECK)),
    (_CORE, _fence(f'{_SPEC_CHECK} --flows "<absolute flow document>"')),
    (
        _OTHER,
        _fence(
            f'{_UV_OTHER} spec-check --workspace "<absolute workspace folder>" '
            '--spec "<absolute spec folder>"'
        ),
    ),
)


def test_each_planted_spec_check_line_fires_the_rule_named_for_it() -> None:
    """multi-service-specs#TC-208"""
    for rule, relative, text in _SPEC_CHECK_PLANTED:
        fired = [finding.rule for finding in _findings(relative, text)]
        assert rule in fired, f"{rule!r} did not fire on {text!r}; fired: {fired}"
        if rule == "relative-project":
            assert "parse" not in fired, f"the parser refuses {text!r}: {fired}"


def test_the_canonical_spec_check_lines_raise_no_finding() -> None:
    """multi-service-specs#TC-209"""
    for relative, text in _SPEC_CHECK_CLEAN:
        found = [_render(relative, finding) for finding in _findings(relative, text)]
        assert not found, f"clean text was flagged: {text!r}\n" + "\n".join(found)


# `service-index`'s printed forms: its two path flags take the same absolute-placeholder rule.
_SERVICE_INDEX = f'{_UV} service-index --workspace "<absolute workspace folder>"'
_SERVICE_INDEX_PLANTED: tuple[str, ...] = (
    f'{_UV} service-index --workspace "<workspace folder>"',
    f"{_UV} service-index --workspace ./ws",
    f'{_SERVICE_INDEX} --tracked-location "<folder>"',
    f"{_UV} service-index --write",
)


def test_each_relative_or_missing_service_index_path_is_flagged() -> None:
    """multi-service-specs#TC-458"""
    for text in _SERVICE_INDEX_PLANTED:
        fired = [finding.rule for finding in _findings(_CORE, _fence(text))]
        assert fired, f"nothing fired on {text!r}"
        if "--workspace" in text:
            # A relative path fires the path rule itself, so the parser read the line.
            assert "relative-project" in fired and "parse" not in fired, (text, fired)
    write = f'{_SERVICE_INDEX} --tracked-location "<absolute folder>" --write'
    # team-map-on-demand-lookup#TC-73's control: the way back's option parses beside --write.
    for clean in (write, f"{write} --in-agents-md"):
        found = [_render(_CORE, finding) for finding in _findings(_CORE, _fence(clean))]
        assert not found, f"clean text was flagged: {clean!r}\n" + "\n".join(found)


# `team-map`'s printed forms: `--workspace` takes the same absolute-placeholder rule, and
# `--service` takes a name, not a path, so `_PATH_FLAGS` stays as it is.
_TEAM_MAP = f'{_UV} team-map --workspace "<absolute workspace folder>"'
_TEAM_MAP_PLANTED: tuple[tuple[str, str], ...] = (
    ("relative-project", f'{_UV} team-map --workspace "<workspace folder>"'),
    ("relative-project", f"{_UV} team-map --workspace ./ws"),
    ("parse", f"{_UV} team-map"),
)


def test_each_relative_or_missing_team_map_workspace_is_flagged() -> None:
    """team-map-on-demand-lookup#TC-73"""
    for rule, text in _TEAM_MAP_PLANTED:
        fired = [finding.rule for finding in _findings(_CORE, _fence(text))]
        assert rule in fired, f"{rule!r} did not fire on {text!r}; fired: {fired}"
        if rule == "relative-project":
            # A relative path fires the path rule itself, so the parser read the line.
            assert "parse" not in fired, (text, fired)
    clean = f"{_TEAM_MAP} --service <service>"
    found = [_render(_CORE, finding) for finding in _findings(_CORE, _fence(clean))]
    assert not found, f"clean text was flagged: {clean!r}\n" + "\n".join(found)


# `team-project`'s printed form, design C4's first line, for each action: `--project` names the
# team project, absolute, as `<absolute team project>`.
_TEAM_PROJECT_ACTIONS = ("status", "preflight")
_TEAM_PROJECT_WHERE = f'{_UV} team-project where --from "<absolute folder>"'
_TEAM_PROJECT_PLANTED: tuple[tuple[str, str], ...] = (
    ("relative-project", f'{_UV} team-project status --project "<team project>"'),
    ("relative-project", f"{_UV} team-project preflight --project ./team"),
    ("parse", f"{_UV} team-project status"),
    ("parse", f'{_UV} team-project join --project "<absolute team project>"'),
    ("relative-project", f'{_UV} team-project where --from "<folder>"'),
    ("relative-project", f"{_UV} team-project where --from ."),
    ("parse", f"{_UV} team-project where"),
    ("no-project", f'{_UV} team-project where --project "<absolute team project>"'),
    ("no-project", f'{_UV} team-project status --from "<absolute folder>"'),
)


def test_each_team_project_line_parses_and_a_bad_project_is_flagged() -> None:
    """team-project-collaboration, design C4's printed form (the Phase 1 exit criterion "the new
    commands print the one form"): each action's line in the one form parses with no finding,
    and a relative or missing `--project`, or an action the parser does not have, fires its
    rule. `where` takes `--from` in its place, held to the same rules."""
    lines = [
        f'{_UV} team-project {action} --project "<absolute team project>"'
        for action in _TEAM_PROJECT_ACTIONS
    ]
    for clean in (*lines, _TEAM_PROJECT_WHERE):
        found = [_render(_CORE, finding) for finding in _findings(_CORE, _fence(clean))]
        assert not found, f"clean text was flagged: {clean!r}\n" + "\n".join(found)
    for rule, text in _TEAM_PROJECT_PLANTED:
        fired = [finding.rule for finding in _findings(_CORE, _fence(text))]
        assert rule in fired, f"{rule!r} did not fire on {text!r}; fired: {fired}"
        if rule == "relative-project":
            # A relative path fires the path rule itself, so the parser read the line.
            assert "parse" not in fired, (text, fired)


# `cite-check`'s printed lines (citation-resolver). The `no-project` rule reads them through the
# root-flag map of `_module_problems`; what the tests below add is what the map cannot show on its
# own: the plant draws that finding and no other, and the scan found the lines the shipped skills
# print, because a scan that found none would pass every rule above on nothing.
def _cite_check_lines(text: str) -> list[_Element]:
    """The printed commands of one markdown text that run `cite-check`, read off the first word
    after the module, so a line the kit's parser refuses is still counted and then named."""
    return [
        element
        for element in _printed_elements(text)
        if _MODULE.search(element.text)
        and _cli_namespace(element.text)[0][:1] == ["cite-check"]
    ]


def test_a_cite_check_line_with_no_project_draws_one_no_project_finding() -> None:
    """citation-resolver#TC-39: only the missing `--project` is found. The document is relative,
    which `cite-check` resolves against the project root, so it draws no `relative-project`."""
    found = _findings(_CORE, _fence(_CITE_CHECK_NO_PROJECT))
    assert [finding.rule for finding in found] == ["no-project"], found
    assert "--project" in found[0].message, found[0].message


def test_every_shipped_cite_check_line_is_found_and_names_its_project() -> None:
    """citation-resolver#TC-38: plan-critic and branch-diff-review each print one line, so the
    scan finds at least two. The count is the guard against an empty population, which would
    pass the loop below having read nothing."""
    lines = [
        (relative, element)
        for relative in (*_markdown_surface(), *_asset_surface())
        for element in _cite_check_lines(_read(relative))
    ]
    assert len(lines) >= 2, (
        f"only {len(lines)} printed `cite-check` line(s) were found in the scan, and "
        "plan-critic and branch-diff-review each print one, so the `--project` rule "
        "would be checked on close to nothing"
    )
    for relative, element in lines:
        _, namespace, error = _cli_namespace(element.text)
        where = f"{relative}:{element.line}"
        assert namespace is not None, f"{where}: the kit's parser refuses it: {error}"
        assert namespace.project is not None, f"{where}: names no --project"


def test_the_cite_check_count_sees_each_shape_a_file_prints() -> None:
    """Planted: a fenced line and an inline span are counted, and a `lint` line and a sentence
    that only names the subcommand are not, so a count of two cannot be met by other text."""
    fenced = _fence(f'{_UV} cite-check "x.md" --project "<absolute project root>"')
    span = (
        f'Run `{_UV_OTHER} cite-check "x.md" --project "${{KIT_PROJECT_ROOT}}"` now.\n'
    )
    lint = _fence(f'{_UV} lint all --project "<absolute project root>"')
    prose = "The `cite-check` subcommand resolves line citations.\n"
    counts = [len(_cite_check_lines(text)) for text in (fenced, span, lint, prose)]
    assert counts == [1, 1, 0, 0], counts


# `usage`'s printed lines (kit-usage-analytics). The parser requires `--project`, so a line without
# it is refused as a `parse` finding, and `--aggregate` takes a path, so it takes the
# absolute-placeholder rule of `_PATH_FLAGS` like the other subcommands' path flags. Every plant
# below is read by the parser it is aimed at: a `relative-project` plant must raise that finding
# and no `parse` one, or the rule never read the line.
_USAGE_APPEND = (
    f'{_UV} usage append --aggregate "<absolute aggregate file>" '
    '--project "<absolute project root>" --slug <slug> --event close'
)
_USAGE_LESSONS = f'{_UV} usage lessons --project "<absolute project root>"'
_USAGE_NO_PROJECT: tuple[str, ...] = (
    f'{_UV} usage append --aggregate "<absolute aggregate file>" '
    "--slug <slug> --event close",
    f"{_UV} usage lessons",
)
_USAGE_RELATIVE_AGGREGATE: tuple[str, ...] = (
    f'{_UV} usage append --aggregate "<aggregate file>" '
    '--project "<absolute project root>" --slug <slug> --event close',
    f"{_UV} usage append --aggregate out/aggregate.json "
    '--project "<absolute project root>" --slug <slug> --event close',
)
_USAGE_BAD_EVENT = (
    f'{_UV} usage append --aggregate "<absolute aggregate file>" '
    '--project "<absolute project root>" --slug <slug> --event merge'
)


def _usage_lines(text: str) -> list[_Element]:
    """The printed commands of one markdown text that run `usage`, read off the first word after
    the module, so a line the kit's parser refuses is still counted and then named."""
    return [
        element
        for element in _printed_elements(text)
        if _MODULE.search(element.text)
        and _cli_namespace(element.text)[0][:1] == ["usage"]
    ]


def _walked_surface() -> list[str]:
    """The scan surface read by a walk of the tree, the instrument with no git in it, so the test
    below also runs in an export. `test_the_scan_surface_is_what_it_claims` holds this walk equal
    to git's list of the same files wherever git is there."""
    markdown = {
        path
        for path in _walked(_REPO_ROOT / "plugins", frozenset({".md"}))
        if not path.startswith(_ASSETS)
    }
    return sorted(markdown | _walked(assets_root(), _ASSET_SUFFIXES))


def test_every_shipped_usage_line_parses_and_names_its_project() -> None:
    """kit-usage-analytics#TC-89: each printed `usage` line parses with the real parser, names its `--project` and
    breaks no rule of the scan. The number found is printed: while it is 0 the loop below read
    nothing, and the planted lines of the next test are what shows the rules fire."""
    surface = _walked_surface()
    # Guard: a walk that saw nothing would pass the loop below on nothing.
    missing = sorted(set(_PRINT_A_COMMAND) - set(surface))
    assert surface and not missing, f"the walk lacks {missing} ({len(surface)} files)"
    lines = [
        (relative, element)
        for relative in surface
        for element in _usage_lines(_read(relative))
    ]
    print(
        f"kit-usage-analytics#TC-89 scan surface: {len(surface)} shipped markdown and asset text files "
        f"(a walk, no git), {len(lines)} printed `usage` line(s) found"
        + (
            " (zero today: no shipped skill or reference prints a usage command yet)"
            if not lines
            else ""
        )
    )
    for relative, element in lines:
        _, namespace, error = _cli_namespace(element.text)
        where = f"{relative}:{element.line}"
        assert namespace is not None, f"{where}: the kit's parser refuses it: {error}"
        assert namespace.project is not None, f"{where}: names no --project"
        breaking = [
            _render(relative, finding)
            for finding in _findings(relative, _read(relative))
            if finding.line == element.line and finding.command
        ]
        assert not breaking, "\n".join(breaking)


def test_each_planted_usage_line_is_caught_and_the_pinned_lines_are_clean() -> None:
    """kit-usage-analytics#TC-89: a `usage` line with no `--project` is caught (the parser refuses it, naming the
    flag), a relative `--aggregate` is caught (the path rule, and the parser read the line), a bad
    `--event` is caught, and the pinned lines raise nothing: the negative half."""
    for text in _USAGE_NO_PROJECT:
        found = _findings(_CORE, _fence(text))
        assert [finding.rule for finding in found] == ["parse"], (text, found)
        assert "--project" in found[0].message, found[0].message
    for text in _USAGE_RELATIVE_AGGREGATE:
        found = _findings(_CORE, _fence(text))
        assert [finding.rule for finding in found] == ["relative-project"], (
            text,
            found,
        )
        assert "--aggregate" in found[0].message, found[0].message
    bad_event = _findings(_CORE, _fence(_USAGE_BAD_EVENT))
    assert [finding.rule for finding in bad_event] == ["parse"], bad_event
    assert "merge" in bad_event[0].message, bad_event[0].message
    for text in (_USAGE_APPEND, _USAGE_LESSONS):
        clean = [_render(_CORE, finding) for finding in _findings(_CORE, _fence(text))]
        assert not clean, f"clean text was flagged: {text!r}\n" + "\n".join(clean)


def test_the_usage_line_count_sees_each_shape_a_file_prints() -> None:
    """kit-usage-analytics#TC-89's guard on its own count: a fenced line and an inline span are counted, and a `lint`
    line and a sentence that only names the subcommand are not, so a zero or a count of two
    cannot be met by other text."""
    fenced = _fence(_USAGE_APPEND)
    span = f"Run `{_USAGE_LESSONS}` now.\n"
    lint = _fence(f'{_UV} lint all --project "<absolute project root>"')
    prose = "The `usage` subcommand records a task's counts.\n"
    counts = [len(_usage_lines(text)) for text in (fenced, span, lint, prose)]
    assert counts == [1, 1, 0, 0], counts


# `usage sweep` and `usage table` (kit-usage-analytics#T7): the lines session-retrospective will
# print. `--since` and `--until` are dates, printed as the `<YYYY-MM-DD>` placeholder.
_USAGE_WINDOW = (
    '--project "<absolute project root>" --since <YYYY-MM-DD> --until <YYYY-MM-DD>'
)
_USAGE_SWEEP = f"{_UV} usage sweep {_USAGE_WINDOW}"
_USAGE_TABLE = f"{_UV} usage table {_USAGE_WINDOW}"


def test_the_sweep_and_table_lines_parse_and_their_plants_are_caught() -> None:
    """A printed `usage sweep` or `usage table` line parses with the real parser and raises no
    finding, and its window reads as two dates; the plants are caught: no `--project` (the
    parser refuses it), a relative project root, a `--since` that is no date, and no `--until`."""
    for text in (_USAGE_SWEEP, _USAGE_TABLE):
        words, namespace, error = _cli_namespace(text)
        assert namespace is not None, error
        assert words[:2] in (["usage", "sweep"], ["usage", "table"])
        assert (str(namespace.since), str(namespace.until)) == (
            "2027-01-04",
            "2027-01-04",
        )
        clean = [_render(_CORE, finding) for finding in _findings(_CORE, _fence(text))]
        assert not clean, f"clean text was flagged: {text!r}\n" + "\n".join(clean)
        assert len(_usage_lines(_fence(text))) == 1
        plants = {
            "parse --project": text.replace('--project "<absolute project root>" ', ""),
            "relative-project": text.replace("<absolute project root>", "proj"),
            "parse --since": text.replace(
                "--since <YYYY-MM-DD>", "--since <window start>"
            ),
            "parse --until": text.replace(" --until <YYYY-MM-DD>", ""),
        }
        for expected, plant in plants.items():
            rule, _, flag = expected.partition(" ")
            found = _findings(_CORE, _fence(plant))
            assert [finding.rule for finding in found] == [rule], (plant, found)
            assert flag in found[0].message, found[0].message


# `usage check`: the line kit-usage.md prints so that a member can run a sharing team's check
# before pushing. `--project` is the team repository's top folder, printed absolute as every
# `usage` line's is, and `--base` the branch a pull request targets. The parser requires both, so
# a line without `--base` is a `parse` finding.
_USAGE_CHECK = f'{_UV_OTHER} usage check --project "<absolute team repository root>" --base <base branch>'
_KIT_USAGE = "plugins/learning/skills/session-retrospective/references/kit-usage.md"


def test_the_usage_check_line_parses_and_one_without_base_is_caught() -> None:
    """The pinned `usage check` line parses with the real parser, names an absolute `--project`
    placeholder and raises no finding, and it is the one `usage check` line kit-usage.md prints,
    read by a walk with no git; a planted line without `--base` draws one `parse` finding that
    names the flag."""
    words, namespace, error = _cli_namespace(_USAGE_CHECK)
    assert namespace is not None, error
    assert words[:2] == ["usage", "check"]
    project = _raw_project(_USAGE_CHECK)
    assert project is not None and _ABSOLUTE_ROOT.match(project), project
    clean = [
        _render(_KIT_USAGE, finding)
        for finding in _findings(_KIT_USAGE, _fence(_USAGE_CHECK))
    ]
    assert not clean, f"clean text was flagged: {_USAGE_CHECK!r}\n" + "\n".join(clean)
    assert _KIT_USAGE in _walked_surface(), f"the walk lacks {_KIT_USAGE}"
    shipped = [
        element.text
        for element in _usage_lines(_read(_KIT_USAGE))
        if _cli_namespace(element.text)[0][:2] == ["usage", "check"]
    ]
    assert shipped == [_USAGE_CHECK], shipped
    planted = _USAGE_CHECK.replace(" --base <base branch>", "")
    assert planted != _USAGE_CHECK, "the plant did not remove --base"
    found = _findings(_KIT_USAGE, _fence(planted))
    assert [finding.rule for finding in found] == ["parse"], (planted, found)
    assert "--base" in found[0].message, found[0].message


# The `usage` subcommands the shipped skills run (design, Approach item 3): task-learnings runs
# `append` and `lessons`, session-retrospective `sweep`, `table` and `lessons`. A subcommand the
# parser adds that no skill runs needs no printed line, so the list is not read off the parser;
# the parser is read only to hold the list to names that exist.
_USAGE_RUN_BY_SKILLS: tuple[str, ...] = ("append", "lessons", "sweep", "table")


def _usage_subcommands() -> tuple[str, ...]:
    """Every subcommand of `usage`, from the parser that declares them."""
    for action in _subcommand_parser("usage")._actions:  # pyright: ignore[reportPrivateUsage]
        choices = cast("dict[str, object] | None", getattr(action, "choices", None))
        if choices:
            return tuple(sorted(choices))
    raise AssertionError(
        "the `usage` parser declares no subcommands -- the probe is broken"
    )


def _usage_lines_by_subcommand(texts: Mapping[str, str]) -> dict[str, list[str]]:
    """Per `usage` subcommand, where each of its printed lines stands (`file:line`), over the
    markdown texts given. The subcommand is the word after `usage`, read before the parse, so a
    line the parser refuses is still counted for the subcommand it names."""
    found: dict[str, list[str]] = {}
    for relative, text in texts.items():
        for element in _usage_lines(text):
            words = _cli_namespace(element.text)[0]
            name = words[1] if len(words) > 1 else ""
            found.setdefault(name, []).append(f"{relative}:{element.line}")
    return found


def _missing_usage_subcommands(texts: Mapping[str, str]) -> list[str]:
    """The subcommands of `_USAGE_RUN_BY_SKILLS` that no text prints a line for."""
    printed = _usage_lines_by_subcommand(texts)
    return [name for name in _USAGE_RUN_BY_SKILLS if not printed.get(name)]


def test_every_usage_subcommand_the_skills_run_has_a_printed_line() -> None:
    """kit-usage-analytics#TC-89, the every-subcommand row: `append`, `lessons`, `sweep` and `table` each have at
    least one printed line in the shipped skills and references. The number of `usage` lines found
    is printed (run with `-s` to see it): a count of 0 reads nothing, and the planted tree of the
    next test is what shows a missing subcommand is caught."""
    surface = _walked_surface()
    missing_files = sorted(set(_PRINT_A_COMMAND) - set(surface))
    assert surface and not missing_files, (
        f"the walk lacks {missing_files} ({len(surface)} files)"
    )
    assert set(_USAGE_RUN_BY_SKILLS) <= set(_usage_subcommands()), (
        f"the parser's `usage` subcommands {_usage_subcommands()} lack one of "
        f"{_USAGE_RUN_BY_SKILLS}"
    )
    printed = _usage_lines_by_subcommand({name: _read(name) for name in surface})
    total = sum(len(places) for places in printed.values())
    print(
        f"kit-usage-analytics#TC-89 every-subcommand row: {total} printed `usage` line(s) in {len(surface)} shipped "
        "files (a walk, no git): "
        + ", ".join(
            f"{name} {len(printed.get(name, []))}" for name in _USAGE_RUN_BY_SKILLS
        )
    )
    assert total, (
        "no printed `usage` line was found, so every subcommand reads as missing"
    )
    absent = [name for name in _USAGE_RUN_BY_SKILLS if not printed.get(name)]
    assert not absent, (
        f"no shipped skill or reference prints a `usage` line for {absent} "
        f"(lines found per subcommand: { {k: len(v) for k, v in sorted(printed.items())} })"
    )


def test_a_tree_missing_one_usage_subcommand_line_is_caught() -> None:
    """kit-usage-analytics#TC-89's guard fired at planted trees: with all four lines present nothing is missing, and
    with each one left out in turn exactly that subcommand is named. Text that only names a
    subcommand in prose, a `lint` line and a line of another subcommand print nothing for it."""
    lines = {
        "append": _USAGE_APPEND,
        "lessons": _USAGE_LESSONS,
        "sweep": _USAGE_SWEEP,
        "table": _USAGE_TABLE,
    }
    assert tuple(lines) == _USAGE_RUN_BY_SKILLS, "a plant is missing for a subcommand"
    whole = {_CORE: _fence(*lines.values())}
    assert _missing_usage_subcommands(whole) == []
    for dropped in _USAGE_RUN_BY_SKILLS:
        tree = {
            _CORE: _fence(*(line for name, line in lines.items() if name != dropped))
        }
        assert _missing_usage_subcommands(tree) == [dropped], dropped
        assert [len(v) for v in _usage_lines_by_subcommand(tree).values()] == [1, 1, 1]
    prose = "The `usage` command's `table` form prints the window's usage table.\n"
    lint = _fence(f'{_UV} lint all --project "<absolute project root>"')
    spread = {
        "plugins/core/skills/a/SKILL.md": _fence(_USAGE_APPEND, _USAGE_LESSONS),
        "plugins/core/skills/b/SKILL.md": _fence(_USAGE_SWEEP) + prose + lint,
    }
    assert _missing_usage_subcommands(spread) == ["table"]
    assert _missing_usage_subcommands({}) == list(_USAGE_RUN_BY_SKILLS)


def test_a_mention_outside_any_code_span_breaks_the_instrument_agreement() -> None:
    """Planted: a command in plain prose is invisible to the extractor and visible to the count."""
    bare = "To audit, run python -m lemmi_ai_kit audit-skills and read the result.\n"
    raw, seen = _mention_gap(bare)
    assert (raw, seen) == (1, 0)
    inside = (
        "To audit, run `python -m lemmi_ai_kit audit-skills` and read the result.\n"
    )
    assert _mention_gap(inside) == (1, 1)
    fenced = "```bash\npython -m lemmi_ai_kit lint all\n```\n"
    assert _mention_gap(fenced) == (1, 1)
    comment = "```bash\n# python -m lemmi_ai_kit lint all\n```\n"
    assert _mention_gap(comment) == (1, 0), "a mention inside a comment is a gap too"
    both = (
        "A `python -m lemmi_ai_kit lint` span, then python -m lemmi_ai_kit lint bare.\n"
    )
    assert _mention_gap(both) == (2, 1)
    script = 'Then run python -B "${CLAUDE_SKILL_DIR}/scripts/x.py" and read it.\n'
    assert _mention_gap(script) == (1, 0), "a script run in plain prose is a gap too"


def test_the_extractor_reads_spans_that_wrap_and_fences_that_continue() -> None:
    """The reading rules themselves, on shapes the shipped text has."""
    wrapped = (
        "(`PYTHONPATH=x python -m lemmi_ai_kit lint\n   learnings --list-entries`)\n"
    )
    assert [e.text for e in _printed_elements(wrapped)] == [
        "PYTHONPATH=x python -m lemmi_ai_kit lint learnings --list-entries"
    ]
    quoted = "> `python -m lemmi_ai_kit audit-skills` (read-only) and\n> more.\n"
    assert [e.text for e in _printed_elements(quoted)] == [
        "python -m lemmi_ai_kit audit-skills"
    ]
    template = "```markdown\nRun `python -m lemmi_ai_kit lint` here\n```\n"
    assert [(e.text, e.fenced) for e in _printed_elements(template)] == [
        ("python -m lemmi_ai_kit lint", False)
    ]
    continued = "```sh\nuv run x \\\n  python -m lemmi_ai_kit lint all\n```\n"
    assert [(e.line, e.text) for e in _printed_elements(continued)] == [
        (2, "uv run x python -m lemmi_ai_kit lint all")
    ]
    double = "A ``code `with` ticks`` and `lint learnings` span.\n"
    assert [e.text for e in _printed_elements(double)] == [
        "code `with` ticks",
        "lint learnings",
    ]
    fenced_tilde = "~~~\nlemmi-ai-kit lint\n~~~\nprose with `list` only\n"
    assert [(e.fenced, e.text) for e in _printed_elements(fenced_tilde)] == [
        (True, "lemmi-ai-kit lint"),
        (False, "list"),
    ]


def test_the_checkout_form_is_allowed_only_where_nothing_installs() -> None:
    """The template is the one file that prints the checkout form, so it must never ship."""
    assert "_template" not in PACKS
    for marketplace in (
        ".claude-plugin/marketplace.json",
        ".agents/plugins/marketplace.json",
    ):
        assert "_template" not in _read(marketplace), (
            f"{marketplace} lists the pack template, which prints the checkout form"
        )
    template = _read("plugins/_template/README.md")
    assert [
        finding.rule for finding in _findings("plugins/_template/README.md", template)
    ] == []
    printed = [e for e in _printed_elements(template) if _is_module_command(e)]
    assert printed, "the template prints no command, so its carve-out covers nothing"
    for element in printed:
        _, namespace, _ = _cli_namespace(element.text)
        assert namespace is not None and namespace.command == "new-pack", element.text


def _handoff_commands(relative: str) -> list[argparse.Namespace]:
    """The kit parser's reading of every `lint handoffs` command a file prints."""
    found: list[argparse.Namespace] = []
    for element in _printed_elements(_read(relative)):
        if _MODULE.search(element.text):
            _, namespace, _ = _cli_namespace(element.text)
            # A namespace has `target` only for the subcommands that take one: `cite-check`,
            # which branch-diff-review also prints, has none, so the subcommand is read first.
            if (
                namespace is not None
                and namespace.command == "lint"
                and namespace.target == "handoffs"
            ):
                found.append(namespace)
    return found


def test_agent_delegate_checks_the_anchors_of_the_one_hand_off_it_received() -> None:
    """Anchors resolve only under `--resolve-anchors`, and the command takes ONE file.

    The text told the reader to check that the anchors resolve in git and printed no way
    to do it. The check exists now: it names the hand-off, and the flag is what makes it
    look at the anchors at all.
    """
    namespaces = _handoff_commands(
        "plugins/orchestration/skills/agent-delegate/SKILL.md"
    )
    assert namespaces, "agent-delegate prints no `lint handoffs` command"
    assert any(n.file is not None and n.resolve_anchors for n in namespaces), (
        "no printed command lints the one hand-off the delegate returned with "
        "--resolve-anchors"
    )


# The stale claim is that checking your own hand-off lints everyone's. Saying that the target
# lints every hand-off when no file is named is true, and stays.
_LINTS_EVERY_HANDOFF = re.compile(
    r"lints\s+every\s+hand-?off,?\s+not\s+only\s+yours", re.IGNORECASE
)


def test_branch_diff_review_lints_the_hand_off_it_wrote() -> None:
    """The review writes one hand-off, so it names that file; it no longer says the target
    lints every hand-off, which was true before the command took a file."""
    relative = "plugins/orchestration/skills/branch-diff-review/SKILL.md"
    namespaces = _handoff_commands(relative)
    assert any(n.file is not None for n in namespaces), (
        "branch-diff-review prints no `lint handoffs` command that names the one file"
    )
    flat = " ".join(_read(relative).split())
    assert not _LINTS_EVERY_HANDOFF.search(flat), (
        "branch-diff-review still says the target lints every hand-off"
    )
    assert _LINTS_EVERY_HANDOFF.search("the target lints every handoff, not only yours")
    assert not _LINTS_EVERY_HANDOFF.search("lints the one hand-off you wrote")
    assert not _LINTS_EVERY_HANDOFF.search(
        "Leave `<file>` out and the target lints every hand-off in the directory"
    )


def _plain_root_counts(texts: dict[str, str]) -> dict[str, int]:
    """File -> how many of its printed commands pass `--project "<project root>"`, for the
    files that print any."""
    counts = {
        relative: sum(
            1
            for element in _printed_elements(text)
            if _raw_project(element.text) == _PLAIN_ROOT
        )
        for relative, text in texts.items()
    }
    return {relative: count for relative, count in counts.items() if count}


def _pending_drift(plain: dict[str, int], pending: dict[str, int]) -> str:
    """Why the accepted list is not the set of files that print the plain placeholder, or
    an empty string when it is."""
    if plain == pending:
        return ""
    return (
        f"files that print --project {_PLAIN_ROOT!r} (file: how many) are {plain}, and the "
        f"accepted list is {pending}. A printed project root says `<absolute project root>`; "
        "a listed file that has been fixed leaves the list"
    )


def test_the_plain_project_placeholders_are_exactly_the_pending_ones() -> None:
    """The exemption of `_PENDING_PLAIN_ROOT` is a list of files and a number each, both
    ways. The list is empty, so this says that no printed command passes the plain one."""
    surface = (*_markdown_surface(), *_asset_surface())
    plain = _plain_root_counts({relative: _read(relative) for relative in surface})
    drift = _pending_drift(plain, _PENDING_PLAIN_ROOT)
    assert not drift, drift


def test_the_count_of_plain_placeholders_sees_each_shape_a_file_prints() -> None:
    """Planted: an empty list passes only if the counter can see, so fire it at the shapes
    the three skills printed: two commands in one fence, one alone, and inline spans (one
    wrapped across lines) in running prose. The absolute placeholder is not counted."""
    fenced = _fence(
        f'{_UV} lint --project "<project root>"',
        f'{_UV} audit-skills --project "<project root>"',
    )
    alone = _fence(f'{_UV} lint hypotheses --project "<project root>"')
    spans = (
        "count intake entries (run\n"
        f'   `{_UV} lint learnings --list-entries --project "<project root>"`)\n'
        "and, further down, run\n"
        f'   `{_UV} lint learnings --project "<project root>"`.\n'
    )
    absolute = _fence(f'{_UV} lint all --project "<absolute project root>"')
    assert _plain_root_counts(
        {"fenced": fenced, "alone": alone, "spans": spans, "absolute": absolute}
    ) == {"fenced": 2, "alone": 1, "spans": 2}


def test_the_pending_list_is_compared_in_both_directions_and_by_number() -> None:
    """Planted: a file that went back to the plain placeholder, an entry that no file earns,
    and a wrong count each differ from the list; the exact match does not."""
    listed = {"plugins/core/skills/demo/SKILL.md": 2}
    assert _pending_drift({}, {}) == ""
    assert _pending_drift(listed, listed) == ""
    assert _pending_drift(listed, {}), "a file prints it and the list is empty"
    assert _pending_drift({}, listed), "an entry that no file earns is stale"
    more = {"plugins/core/skills/demo/SKILL.md": 3}
    assert _pending_drift(more, listed), "a file prints more than its entry allows"
    fewer = {"plugins/core/skills/demo/SKILL.md": 1}
    assert _pending_drift(fewer, listed), "a file prints fewer than its entry says"


# --- `lint learnings`: the verdict and the entry count are two different commands --------------

# With no flag `lint learnings` lints and prints a verdict; `--list-entries` prints the entry
# inventory INSTEAD of linting. So a sentence that asks for the count needs the flag, and one
# that asks for the verdict must not carry it. The verdict uses are the exceptions, each named
# by the words of the sentence that asks for it; every other printed `lint learnings` is a count.
_VERDICT_USES: dict[str, re.Pattern[str]] = {
    "plugins/core/skills/task-learnings/SKILL.md": re.compile(r"read\s+the\s+verdict"),
    "plugins/learning/skills/learning-consolidator/SKILL.md": re.compile(
        r"\(zero\s+findings\s+required\),\s+then\s+re-read"
    ),
}
# Lines between the words that ask for a verdict and the command that answers them.
_VERDICT_NEAR = 4


class _LearningsUse(NamedTuple):
    line: int
    verdict: bool
    flagged: bool


def _learnings_uses(relative: str, text: str) -> list[_LearningsUse]:
    """Each printed `lint learnings`: its line, whether the words of a verdict sentence stand
    within `_VERDICT_NEAR` lines of it, and whether it carries `--list-entries`."""
    pattern = _VERDICT_USES.get(relative)
    asked = (
        [text.count("\n", 0, match.start()) + 1 for match in pattern.finditer(text)]
        if pattern is not None
        else []
    )
    uses: list[_LearningsUse] = []
    for element in _printed_elements(text):
        if not _MODULE.search(element.text):
            continue
        _, namespace, _ = _cli_namespace(element.text)
        # `target` belongs to `lint` alone: `new-pack` and `scaffold` have none to read.
        if (
            namespace is None
            or namespace.command != "lint"
            or namespace.target != "learnings"
        ):
            continue
        uses.append(
            _LearningsUse(
                element.line,
                any(abs(element.line - line) <= _VERDICT_NEAR for line in asked),
                bool(namespace.list_entries),
            )
        )
    return uses


def _learnings_problems(relative: str, text: str) -> list[str]:
    uses = _learnings_uses(relative, text)
    problems = [
        f"{relative}:{use.line}: asks for the lint verdict but passes --list-entries, which "
        "prints the inventory INSTEAD of linting"
        for use in uses
        if use.verdict and use.flagged
    ]
    problems += [
        f"{relative}:{use.line}: prints `lint learnings` with no --list-entries, so it gives "
        "a verdict and not the entry count, and no sentence beside it asks for the verdict"
        for use in uses
        if not use.verdict and not use.flagged
    ]
    pattern = _VERDICT_USES.get(relative)
    if pattern is not None:
        asked = len(pattern.findall(text))
        beside = sum(1 for use in uses if use.verdict)
        if asked != beside:
            problems.append(
                f"{relative}: {asked} sentence(s) ask for the verdict and {beside} printed "
                "`lint learnings` stand beside them"
            )
    return problems


def test_lint_learnings_carries_the_flag_where_a_count_is_wanted() -> None:
    problems: list[str] = []
    counts = 0
    verdicts = 0
    for relative in (*_markdown_surface(), *_asset_surface()):
        text = _read(relative)
        uses = _learnings_uses(relative, text)
        counts += sum(1 for use in uses if not use.verdict)
        verdicts += sum(1 for use in uses if use.verdict)
        problems += _learnings_problems(relative, text)
    assert not problems, "\n".join(problems)
    assert verdicts == len(_VERDICT_USES), (
        f"{verdicts} printed verdict uses were found and the table names {len(_VERDICT_USES)}"
    )
    assert counts > 3, (
        f"only {counts} printed entry-count commands were found, so the flag check would "
        "be close to vacuous"
    )


_VERDICT_FILE = "plugins/core/skills/task-learnings/SKILL.md"
_LEARNINGS = f'{_UV} lint learnings --project "<absolute project root>"'
_LEARNINGS_COUNT = (
    f'{_UV} lint learnings --list-entries --project "<absolute project root>"'
)


def test_the_lint_learnings_check_fails_on_each_use_it_guards() -> None:
    """Planted: a count without the flag, a verdict with it, and verdict words with no command."""
    count_without = (
        f"The same lint with `--list-entries` (`{_LEARNINGS}`) prints the count.\n"
    )
    assert len(_learnings_problems(_CORE, count_without)) == 1
    count_with = f"The same lint with `--list-entries` (`{_LEARNINGS_COUNT}`) prints the count.\n"
    assert _learnings_problems(_CORE, count_with) == []

    ask = "Then run, and read the verdict.\n\n"
    verdict_with = ask + _fence(_LEARNINGS_COUNT)
    assert len(_learnings_problems(_VERDICT_FILE, verdict_with)) == 1
    verdict_without = ask + _fence(_LEARNINGS)
    assert _learnings_problems(_VERDICT_FILE, verdict_without) == []

    far = ask + "\n" * 8 + count_with
    assert len(_learnings_problems(_VERDICT_FILE, far)) == 1, (
        "verdict words with no command beside them must be reported"
    )
    both = ask + _fence(_LEARNINGS) + "\n" + "\n" * 8 + count_with
    assert _learnings_problems(_VERDICT_FILE, both) == []


# --- the usage text of the skills' own scripts ------------------------------------------------

_SCRIPT_SOURCE = re.compile(r"^plugins/[^/]+/skills/[^/]+/scripts/.+\.py$")
# Scripts whose usage text prints a run of the script itself today. The scan must keep reading a
# run out of each, or it has gone blind on the file it is named for. `mutant_run.py` wraps its run
# over backslash-continued lines to fit its help in 80 columns.
_USAGE_PRINTS_A_RUN: tuple[str, ...] = (
    "plugins/core/skills/post-task-review/scripts/mutant_run.py",
    "plugins/core/skills/post-task-review/scripts/review_core.py",
    "plugins/qa/skills/test-case-review/scripts/check_case_review.py",
    "plugins/orchestration/skills/parallel-session-safety/scripts/landing_gate.py",
)
_LEADS_A_COMMAND = re.compile(r"(?:uv|python3?)(?:\s|$)")
# A pytest run: `python` or `python3`, its short flags, then `-m pytest`. `-B` among the flags keeps
# `__pycache__` out of the plugin and `-p no:cacheprovider` keeps `.pytest_cache` out, so a run
# printed without either writes into an installed plugin when a session copies it.
_PYTEST_RUN = re.compile(
    r"(?<![\w./-])python3?(?P<flags>(?:\s+-[A-Za-z]+)*)\s+-m\s+pytest\b(?P<args>.*)"
)
_NO_CACHE_PROVIDER = re.compile(r"(?<!\S)-p\s*no:cacheprovider\b")


def _script_sources() -> list[str]:
    return [p for p in _published() if _SCRIPT_SOURCE.match(p)]


def _usage_text(source: str) -> tuple[int, str]:
    """The module docstring's source lines and the file line they open on, or (0, "") when there
    is none. The source lines, not the string's value: a backslash at a line's end joins two lines
    of the value, which would shift every file line after it."""
    body = ast.parse(source).body
    first = body[0] if body else None
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        end = first.end_lineno or first.lineno
        return first.lineno, "\n".join(source.splitlines()[first.lineno - 1 : end])
    return 0, ""


def _usage_commands(source: str) -> list[tuple[int, str]]:
    """The usage text's lines as (file line, words), a line that ends in a backslash read with the
    next as a shell reads a continued command, so a run wrapped to fit a help's width is read
    whole. In the source such a line ends in `\\\\` (a printed backslash) or `\\` (the string's
    own line continuation); the command goes on either way."""
    start, text = _usage_text(source)
    lines = text.splitlines()
    commands: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        number, parts = start + index, [lines[index].strip()]
        while parts[-1].endswith("\\") and index + 1 < len(lines):
            parts[-1] = parts[-1].rstrip("\\").rstrip()
            index += 1
            parts.append(lines[index].strip())
        commands.append((number, " ".join(part for part in parts if part)))
        index += 1
    return commands


def _usage_problems(source: str) -> list[tuple[int, str]]:
    """Each line of a script's usage text that opens a command with a `NAME=value`, and each
    command of it (continued lines joined, at its first line) that runs a script outside THE
    SCRIPT FORM or runs pytest without `-B` or `-p no:cacheprovider`, as (file line, rule)."""
    start, text = _usage_text(source)
    problems: list[tuple[int, str]] = []
    for offset, line in enumerate(text.splitlines()):
        words = line.strip()
        lead = _ENV_PREFIX.match(words)
        if lead and _LEADS_A_COMMAND.match(words[lead.end() :]):
            problems.append((start + offset, "assignment-led"))
    for number, words in _usage_commands(source):
        problems += [(number, rule) for rule, _ in _script_problems(words)]
        for run in _PYTEST_RUN.finditer(words):
            if "-B" not in run["flags"].split():
                problems.append((number, "pytest-bytecode"))
            if not _NO_CACHE_PROVIDER.search(run["args"]):
                problems.append((number, "pytest-cache"))
    return sorted(problems, key=lambda problem: problem[0])


def test_the_usage_text_scan_reads_every_skill_script() -> None:
    """The surface in numbers, git's list cross-checked by a walk of the tree."""
    scripts = _script_sources()
    walked = {
        path.relative_to(_REPO_ROOT).as_posix()
        for path in (_REPO_ROOT / "plugins").glob("*/skills/*/scripts/**/*.py")
        if "__pycache__" not in path.parts
    }
    assert set(scripts) == walked, (
        f"git lists {len(scripts)} skill scripts and a walk finds {len(walked)}; "
        f"only one sees {sorted(set(scripts) ^ walked)}"
    )
    assert len(scripts) > 20, f"only {len(scripts)} skill scripts in the scan"
    texts = [_usage_text(_read(relative))[1] for relative in scripts]
    documented = sum(1 for text in texts if text)
    assert documented > 20, f"only {documented} skill scripts carry usage text"
    runs = sum(len(_PYTHON_RUN.findall(text)) for text in texts)
    assert runs > 20, (
        f"only {runs} python runs of a script in the usage text, so the script form "
        "would be checked on close to nothing"
    )
    pytest_runs = sum(len(_PYTEST_RUN.findall(text)) for text in texts)
    raw = sum(text.count("-m pytest") for text in texts)
    assert pytest_runs == raw and pytest_runs > 0, (
        f"the pytest rule reads {pytest_runs} runs where a raw count finds {raw} "
        "`-m pytest` in the usage text"
    )
    for name in _USAGE_PRINTS_A_RUN:
        assert any(
            _PYTHON_RUN.search(words) for _, words in _usage_commands(_read(name))
        ), f"the scan reads no run of a script out of {name}'s usage text"


_PLANTED_USAGE = (
    '"""A demo script.\n'
    "\n"
    "USAGE\n"
    "    python demo.py --flag\n"
    '    python -B "${CLAUDE_SKILL_DIR}/scripts/demo.py" --flag\n'
    f"    {FORM} ${{CLAUDE_SKILL_DIR}}/scripts/demo.py --flag\n"
    "    PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -p no:cacheprovider -q scripts/test_demo.py\n"
    f'    MODE=fast {FORM} "${{CLAUDE_SKILL_DIR}}/scripts/demo.py" --flag\n'
    f'    {FORM} "${{CLAUDE_SKILL_DIR}}/scripts/demo.py" --flag\n'
    '    uv run python -B -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_demo.py"\n'
    '    python -c "import demo"\n'
    "    LIMIT=30 is the default cap.\n"
    '    uv run python -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_demo.py"\n'
    '    uv run python -B -m pytest -q "${CLAUDE_SKILL_DIR}/scripts/test_demo.py"\n'
    "    python -B -E \\\\\n"
    '        "${CLAUDE_SKILL_DIR}/scripts/demo.py" --flag\n'
    f"    {FORM} \\\\\n"
    '        "${CLAUDE_SKILL_DIR}/scripts/demo.py" --flag\n'
    '"""\n'
)


def test_each_usage_text_rule_fires_on_its_planted_line() -> None:
    """Planted: two bare runs, an unquoted path, two assignment-led lines; then five clean; then a
    pytest run without `-B` and one without `-p no:cacheprovider`; then a bare run wrapped after
    its flags, and a run in the form wrapped the same way, which is clean."""
    assert _usage_problems(_PLANTED_USAGE) == [
        (4, "bare-script"),
        (4, "unquoted-path"),
        (5, "bare-script"),
        (6, "unquoted-path"),
        (7, "assignment-led"),
        (8, "assignment-led"),
        (13, "pytest-bytecode"),
        (14, "pytest-cache"),
        (15, "bare-script"),
    ]
    assert _usage_problems("VALUE = 1\n") == [], (
        "a script with no docstring reads clean"
    )


def test_every_skill_script_prints_its_usage_in_the_script_form() -> None:
    problems = [
        f"{relative}:{line}: {rule}"
        for relative in _script_sources()
        for line, rule in _usage_problems(_read(relative))
    ]
    lines = len({problem.rsplit(": ", 1)[0] for problem in problems})
    assert not problems, (
        f"{lines} usage-text line(s) of the skill scripts break the script form, open "
        f"with a NAME=value or run pytest without -B or -p no:cacheprovider "
        f"({len(problems)} problems):\n" + "\n".join(problems)
    )


# --- the raw scan: the old script form anywhere under plugins/ ------------------------------

# Blanks, line ends and a backslash that continues a line; an option's value, quoted (with the
# quotes escaped, as in a JSON string) or bare; options, each with at most one value.
_GAP = r"(?:\s|\\(?=\r?\n))+"
_VALUE = r"""(?:"[^"\n]*"|'[^'\n]*'|\\"[^"\n]*?\\"|[^\s`'"\\-][^\s`]*)"""
_OPTIONS = rf"(?:{_GAP}-[\w-]+(?:=\S+)?(?:{_GAP}{_VALUE})?)*"
# `uv`, `run`, `--no-project` and `python`, `python3` or `python3.N`, with only options between
# any two of them; or `uv`, `run`, such a python and `-m pytest`, which lets the project choose the
# Python and the pytest that run a skill's own tests.
_PYTHON_NAME = r"python(?:3(?:\.\d+)?)?(?:\.exe)?"
_OLD_RUN = re.compile(
    rf"(?<![\w-])uv(?P<uv>{_OPTIONS}){_GAP}run(?P<run>{_OPTIONS})(?:{_GAP}--no-project(?![\w-])"
    rf"(?P<options>{_OPTIONS}){_GAP}{_PYTHON_NAME}(?![\w.-])"
    rf"|{_GAP}{_PYTHON_NAME}{_OPTIONS}{_GAP}-m{_GAP}pytest(?![\w.-]))"
)
_SUPPORT_CLI = re.compile(r"(?<![\w-])--directory(?![\w-])")
# Old forms that stay, as a file and their number. The Bruno step imports the project's own app
# with the project's Python on purpose; the extractor's test keeps the old printed form as a sample
# it must still count as a script run.
_RAW_EXCEPTIONS: dict[str, int] = {
    "plugins/core/skills/post-task-review/references/bruno-collection.md": 1,
    "plugins/core/skills/task-learnings/scripts/test_extract_sessions.py": 1,
}
_VENDOR_BINARY = re.compile(r"^plugins/core/vendor/fff/fff-mcp-[\w.-]+$")


class _RawFinding(NamedTuple):
    line: int  # 0 for a JSON object's command and arguments, which have no one line
    text: str


def _as_text(data: bytes) -> str | None:
    """The file's text, or None for a file that is not text: a NUL byte or no UTF-8."""
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _json_commands(node: object, where: str = "") -> list[tuple[str, str]]:
    """Each JSON object's `command` with its `args` joined into one line, with where it is."""
    found: list[tuple[str, str]] = []
    if isinstance(node, dict):
        mapping = cast(dict[str, object], node)
        command, args = mapping.get("command"), mapping.get("args")
        if isinstance(command, str) and isinstance(args, list):
            words = [str(word) for word in cast(list[object], args)]
            found.append((where or "the top", " ".join([command, *words])))
        for key, value in mapping.items():
            found += _json_commands(value, f"{where}/{key}")
    elif isinstance(node, list):
        for index, item in enumerate(cast(list[object], node)):
            found += _json_commands(item, f"{where}/{index}")
    return found


def _old_runs(text: str) -> list[tuple[int, str]]:
    """Each old-form start in `text` that is not the support CLI's, as (line, its text)."""
    return [
        (text.count("\n", 0, run.start()) + 1, " ".join(run.group(0).split()))
        for run in _OLD_RUN.finditer(text)
        if not _SUPPORT_CLI.search(run["uv"] + run["run"] + (run["options"] or ""))
    ]


def _python_part(node: ast.expr) -> str:
    """A part of a Python list or `+` chain as the scan reads it: a string's text, a name's
    identifier (a variable named `uv` holds the uv to run), a list or tuple as its parts joined,
    anything else one placeholder word."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.List | ast.Tuple):
        return f" {' '.join(_python_part(part) for part in node.elts)} "
    return node.id if isinstance(node, ast.Name) else " X "


def _added(node: ast.expr) -> list[ast.expr]:
    """The parts of a `+` chain, left to right; any other expression is one part."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [*_added(node.left), *_added(node.right)]
    return [node]


def _python_tree(text: str) -> ast.Module | None:
    """The source parsed, or None for one that does not parse, which the surface test refuses."""
    try:
        return ast.parse(text)
    except SyntaxError:
        return None


def _python_joins(text: str) -> list[tuple[int, str]]:
    """Each list or tuple, and each whole `+` chain, of Python source whose parts joined hold the
    old form where no part alone does, and each string whose value holds it more often than its
    source lines do, as adjacent literals joined (`"uv run --no-project " "python"`): its line. A
    part or a string whose source lines hold it is the raw text scan's."""
    tree = _python_tree(text)
    if tree is None:
        return []
    lines = text.splitlines()
    found: list[tuple[int, str]] = []
    joins: list[tuple[ast.expr, list[ast.expr], str]] = []
    inner: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            runs = _old_runs(node.value)
            source = lines[node.lineno - 1 : node.end_lineno or node.lineno]
            if runs and len(runs) > len(_old_runs("\n".join(source))):
                found += [(node.lineno, run) for _, run in runs]
        elif isinstance(node, ast.List | ast.Tuple):
            joins.append((node, node.elts, " "))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            inner.update(id(side) for side in (node.left, node.right))
            joins.append((node, _added(node), ""))
    for node, parts, glue in joins:
        if isinstance(node, ast.BinOp) and id(node) in inner:
            continue  # a part of a longer chain, read whole there
        words = [_python_part(part) for part in parts]
        if not any(_old_runs(word) for word in words):
            found += [(node.lineno, run) for _, run in _old_runs(glue.join(words))]
    return found


def _raw_findings(relative: str, text: str) -> list[_RawFinding]:
    """The old script form in one file's raw text; for JSON, in each command's arguments; for
    Python, in each list and `+` chain joined."""
    found = [_RawFinding(line, run) for line, run in _old_runs(text)]
    if relative.endswith(".json"):
        try:
            data: object = json.loads(text)
        except ValueError:
            data = None
        for where, line in _json_commands(data):
            found += [_RawFinding(0, f"{where}: {run}") for _, run in _old_runs(line)]
    if relative.endswith(".py"):
        found += [_RawFinding(line, run) for line, run in _python_joins(text)]
    return found


@functools.cache
def _raw_surface() -> tuple[dict[str, str], tuple[str, ...]]:
    """(the text of every text file git lists under plugins/, the files that are not text)."""
    texts: dict[str, str] = {}
    others: list[str] = []
    for relative in _published():
        text = _as_text((_REPO_ROOT / relative).read_bytes())
        if text is None:
            others.append(relative)
        else:
            texts[relative] = text
    return texts, tuple(others)


def _not_ignored(paths: set[str]) -> set[str]:
    """`paths` less the files git ignores, such as the `.DS_Store` that Finder writes: git's list
    leaves them out, and `publish-check` refuses any in the payload."""
    result = subprocess.run(
        ["git", "check-ignore", "-z", "--stdin"],
        cwd=_REPO_ROOT,
        input="".join(f"{path}\0" for path in sorted(paths)).encode("utf-8"),
        capture_output=True,
        check=False,
    )
    if result.returncode not in (0, 1):  # 1: none is ignored
        pytest.fail(f"git check-ignore could not run: {result.stderr!r}")
    return paths - set(result.stdout.decode("utf-8").split("\0"))


def test_the_raw_scan_reads_every_text_file_under_plugins() -> None:
    """The surface in numbers: git's list equals a walk of the tree less what git ignores, and
    every file the scan does not read is one of the bundled search server's binaries."""
    texts, others = _raw_surface()
    walked = _not_ignored(
        {
            path.relative_to(_REPO_ROOT).as_posix()
            for path in (_REPO_ROOT / "plugins").rglob("*")
            if path.is_file() and "__pycache__" not in path.parts
        }
    )
    listed = set(texts) | set(others)
    assert listed == walked, (
        f"git lists {len(listed)} files under plugins/ and a walk finds {len(walked)}; only one "
        f"sees {sorted(listed ^ walked)}"
    )
    not_binary = [name for name in others if not _VENDOR_BINARY.match(name)]
    assert not not_binary, f"files the raw scan cannot read as text: {not_binary}"
    assert len(texts) > 300, f"the raw scan reads only {len(texts)} text files"
    unparsed = [
        name
        for name, text in texts.items()
        if name.endswith(".py") and _python_tree(text) is None
    ]
    assert not unparsed, (
        f"Python files whose lists the raw scan cannot read: {unparsed}"
    )
    assert {name for name, text in texts.items() if _old_runs(text)} >= set(
        _RAW_EXCEPTIONS
    ), "an exception names a file in which the scan finds nothing"


def test_no_shipped_file_starts_a_script_in_the_old_form() -> None:
    """script-interpreter-isolation#TC-18: no text file under plugins/ holds the old form outside
    its exceptions, and each exception holds exactly its number."""
    texts, _others = _raw_surface()
    problems: list[str] = []
    for relative, text in sorted(texts.items()):
        found = _raw_findings(relative, text)
        if len(found) == _RAW_EXCEPTIONS.get(relative, 0):
            continue
        problems += [
            f"{relative}:{finding.line}: {finding.text[:110]}" for finding in found
        ]
        if relative in _RAW_EXCEPTIONS:
            problems.append(
                f"{relative}: {len(found)} old-form start(s), its exception allows "
                f"{_RAW_EXCEPTIONS[relative]}"
            )
    lines = sum(
        1 for problem in problems if ": " in problem and problem.split(":")[1].isdigit()
    )
    assert not problems, (
        f"{lines} line(s) start a script in the old form, `uv run --no-project ... python`, or "
        f"pytest as `uv run ... python -m pytest`, which lets the project choose the Python (in "
        f"{len(texts)} text files read; print `{FORM}` instead, with `--with pytest` before "
        f"`python` and `-P` after `-E` for pytest):\n" + "\n".join(problems)
    )


# One planted text for each place the old form can stand, with the line it must be named at.
_RAW_PLANTED: tuple[tuple[str, str, str, int], ...] = (
    (
        "a fenced command",
        "plugins/core/skills/demo/SKILL.md",
        "Run:\n\n"
        + _fence(
            'uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/x.py" --flag'
        ),
        4,
    ),
    (
        "an inline command with a script path",
        "plugins/core/skills/demo/SKILL.md",
        'Then run `uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/x.py"` once.\n',
        1,
    ),
    (
        "prose that gives the form with no script path",
        "plugins/core/skills/demo/SKILL.md",
        "Quote paths. Use `uv run --no-project python -B` for these\nstdlib tools.\n",
        1,
    ),
    (
        "prose wrapped inside the form",
        "plugins/core/skills/demo/SKILL.md",
        "Quote paths. Use uv run --no-project\npython -B for these stdlib tools.\n",
        1,
    ),
    (
        "the usage text of a script",
        "plugins/core/skills/demo/scripts/demo.py",
        '"""A demo.\n\nUSAGE\n    uv run --no-project python -B '
        '"${CLAUDE_SKILL_DIR}/scripts/demo.py" --flag\n"""\n',
        4,
    ),
    (
        "a hook command with an option between",
        "plugins/core/hooks/hooks.json",
        '{"hooks": {"PreToolUse": [{"hooks": [{"command": '
        '"uv run --no-project --python \\">=3.11\\" python -B -P -c \\"x\\""}]}]}}\n',
        1,
    ),
    (
        "a server's argument list",
        "plugins/core/.mcp.json",
        '{"mcpServers": {"fff": {"command": "uv", "args": '
        '["run", "--no-project", "python", "-B", "server.py"]}}}\n',
        0,
    ),
    (
        "an option before --no-project",
        "plugins/core/skills/demo/SKILL.md",
        'Run `uv run --python 3.12 --no-project python -B "x.py"` once.\n',
        1,
    ),
    (
        "a uv option before run",
        "plugins/core/skills/demo/SKILL.md",
        'Run `uv --quiet run --no-project python -B "x.py"` once.\n',
        1,
    ),
    (
        "python3",
        "plugins/core/skills/demo/SKILL.md",
        'Run `uv run --no-project python3 -B "x.py"` once.\n',
        1,
    ),
    (
        "python3.N",
        "plugins/core/skills/demo/SKILL.md",
        'Run `uv run --no-project python3.12 -B "x.py"` once.\n',
        1,
    ),
    (
        "a server's argument list with an option before --no-project",
        "plugins/core/.mcp.json",
        '{"mcpServers": {"fff": {"command": "uv", "args": '
        '["run", "--python", "3.12", "--no-project", "python", "server.py"]}}}\n',
        0,
    ),
    (
        "a Python list in a script",
        "plugins/core/skills/demo/scripts/demo.py",
        'import sys\nCOMMAND = ["uv", "run", "--no-project", "python", "-B", sys.argv[1]]\n',
        2,
    ),
    (
        "a Python list that starts with a variable named uv",
        "plugins/core/skills/demo/scripts/demo.py",
        'COMMAND = (uv, "run", "--no-project", "python3", "-B", script)\n',
        1,
    ),
    (
        "concatenated strings in a script",
        "plugins/core/skills/demo/scripts/demo.py",
        'print("uv run --no-project " + "python -B " + script)\n',
        1,
    ),
    (
        "a Python list whose one string holds the form, named once",
        "plugins/core/skills/demo/scripts/demo.py",
        'COMMANDS = ["uv run --no-project python -B x.py", "ls"]\n',
        1,
    ),
    (
        "adjacent strings in wrapped usage text",
        "plugins/core/skills/demo/scripts/demo.py",
        'USAGE = (\n    "Usage: uv run --no-project "\n    "python -B demo.py <file>"\n)\n',
        2,
    ),
    (
        "adjacent strings in a list",
        "plugins/core/skills/demo/scripts/demo.py",
        'COMMANDS = ["uv run --no-project " "python -B x.py", "ls"]\n',
        1,
    ),
    (
        "a list inside a + chain",
        "plugins/core/skills/demo/scripts/demo.py",
        'COMMAND = ["uv", "run"] + ["--no-project", "python", "-B", script]\n',
        1,
    ),
    (
        "a pytest run through uv run, in a test module's usage text",
        "plugins/core/skills/demo/scripts/test_demo.py",
        '"""Tests.\n\nRun with:\n\n    uv run python -B -m pytest -p no:cacheprovider -q '
        '"${CLAUDE_SKILL_DIR}/scripts/test_demo.py"\n"""\n',
        5,
    ),
)
_RAW_CLEAN: tuple[tuple[str, str], ...] = (
    (
        "plugins/core/skills/demo/SKILL.md",
        _fence(f'{FORM} "${{CLAUDE_SKILL_DIR}}/scripts/x.py"'),
    ),
    ("plugins/core/skills/demo/SKILL.md", _fence(f"{_UV} lint all --project PROJECT")),
    (
        "plugins/core/skills/demo/SKILL.md",
        "Run it as printed: `uv run --no-project` does not sync the\nproject, and python is fine.\n",
    ),
    (
        "plugins/core/skills/demo/SKILL.md",
        "Run `uv run --no-project pytest -q` there.\n",
    ),
    (
        "plugins/core/.mcp.json",
        '{"mcpServers": {"fff": {"command": "uv", "args": ["run", "--no-project", "--directory", '
        '"src", "python", "-B", "-m", "x"]}}}\n',
    ),
    (
        "plugins/core/.mcp.json",
        '{"mcpServers": {"fff": {"command": "uv", "args": '
        + json.dumps(list(shlex.split(FORM))[1:] + ["server.py"])
        + "}}}\n",
    ),
    (
        "plugins/core/skills/demo/SKILL.md",
        "Run `uv --quiet run --directory src --no-project python -B -m x` there.\n",
    ),
    (
        "plugins/core/skills/demo/scripts/demo.py",
        f"COMMAND = [uv, {', '.join(map(repr, shlex.split(FORM)[1:]))}, script]\n"
        'HELPER = [uv, "--quiet", "run", "--locked", "--script", helper]\n'
        'print("uv run " + "--no-project pytest -q")\n',
    ),
    (
        "plugins/core/skills/demo/scripts/test_demo.py",
        '"""Run with:\n\n    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest '
        '-q "x.py"\n\nand the project\'s own suite with `uv run pytest -q`.\n"""\n',
    ),
)


@pytest.mark.parametrize(
    ("place", "relative", "text", "line"),
    _RAW_PLANTED,
    ids=[place for place, *_ in _RAW_PLANTED],
)
def test_the_raw_scan_names_the_old_form_where_it_stands(
    place: str, relative: str, text: str, line: int
) -> None:
    """script-interpreter-isolation#TC-14 to TC-17: the old form in each place is named once, at
    its line (0 for a JSON command's arguments, which name the object instead)."""
    found = _raw_findings(relative, text)
    assert [finding.line for finding in found] == [line], (place, found)


@pytest.mark.parametrize(("relative", "text"), _RAW_CLEAN)
def test_the_raw_scan_passes_the_forms_that_stay(relative: str, text: str) -> None:
    """The negative half: the printed form, with pytest too, the support CLI's `--directory` form,
    prose that names `uv run --no-project` alone, and `uv run` of another program raise nothing."""
    assert _raw_findings(relative, text) == []


# --- what the kit's own shell guard says to the commands the kit prints ---------------------

_GUARD = _REPO_ROOT / "plugins" / "core" / "hooks" / "gate_shell_prefix.py"
_SHELL_LABELS = frozenset(
    {"", "text", "bash", "sh", "shell", "zsh", "console", "powershell"}
)
_WHOLE_FENCE = re.compile(
    r"^(?P<indent> *)(?P<ticks>`{3,})(?P<label>[^\s`]*)[^\n`]*\n(?P<body>.*?)^ *(?P=ticks)`* *$",
    re.MULTILINE | re.DOTALL,
)
# A read of a file on a remote's branch. Git Bash takes `origin/dev:.github/x` for a list of two paths
# and hands git another text; with `./` after the colon it leaves the argument alone.
_REMOTE_READ = re.compile(
    r"""\bgit\b[^`\n;|&]*?\sshow\s+(?P<quote>["'])(?P<branch>[^"':]+/[^"':]+):(?P<path>[^"']*)(?P=quote)"""
)
# A sentence that asks for a call which the guard refuses: one that opens with an assignment, or a `cd`
# that stands in a call of its own.
_ASKS_FOR_A_REFUSED_CALL = re.compile(
    r"(?:start|open|begin)\s+(?:every|each)\s+[^.]{0,80}\bwith\s+the\s+assignment"
    r"|\bthe\s+`cd`\s+in\s+(?:its|a\s+call\s+of\s+its)\s+own\b",
    re.IGNORECASE,
)


@functools.cache
def _guard() -> ModuleType:
    return _load(_GUARD, "gate_shell_prefix")


def _guard_config(*, options: bool) -> object:
    """The guard switched on, alone or with every option that is true or false."""
    keys = cast(tuple[str, ...], _guard()._FLAG_KEYS)
    switch = {key: options or key == "enabled" for key in keys}
    if options:  # a relative folder is how a printed example shows its work
        switch |= {"deny_relative_cd": False, "deny_set_location": False}
    config, problems = _guard()._validate(switch)
    assert config is not None and not problems, problems
    return config


def _refused_blocks(text: str) -> tuple[int, list[str]]:
    """How many shell blocks `text` prints, and those of which the guard refuses, as one call each."""
    seen, refused = 0, list[str]()
    for block in _WHOLE_FENCE.finditer(text):
        if block["label"].lower() not in _SHELL_LABELS:
            continue
        seen += 1
        lines = block["body"].split("\n")
        body = "\n".join(line.removeprefix(block["indent"]) for line in lines)
        tool = "PowerShell" if block["label"].lower() == "powershell" else "Bash"
        for options in (False, True):
            config = _guard_config(options=options)
            found = _guard().judge(body, tool, config, "/project")
            if found:
                number = text.count("\n", 0, block.start()) + 1
                refused.append(f"line {number}: {found[1]}: {body.strip()[:80]!r}")
                break
    return seen, refused


def test_every_printed_shell_block_passes_the_shell_guard() -> None:
    """A block is one call for whoever follows the page, so it is judged whole."""
    seen, refused = 0, list[str]()
    for relative in _markdown_surface():
        blocks, found = _refused_blocks(_read(relative))
        seen += blocks
        refused += [f"{relative}, {line}" for line in found]
    assert seen > 300, seen
    assert refused == []


@pytest.mark.parametrize(
    ("block", "rule"),
    [
        ("```bash\ncd /x && ls\n```", "absolute-cd"),
        ("```\nA=1 make\n```", "assignment"),
        ("- a step:\n\n  ```sh\n  # note\n  A=1 make\n  ```", "assignment"),
        ("```powershell\n$env:A = 1\n```", "powershell-env"),
        ("```bash\npython -c \"f('x')\"\n```", "inline"),
    ],
)
def test_a_printed_block_that_the_guard_refuses_is_found(block: str, rule: str) -> None:
    seen, refused = _refused_blocks(f"# Page\n\n{block}\n")
    assert seen == 1 and len(refused) == 1 and rule in refused[0], refused


def test_a_block_that_is_no_shell_call_is_left_out() -> None:
    assert _refused_blocks("```python\nA=1\n```\n\n```bash\nls\n```\n") == (1, [])


# A call that asks the host. Without the option git opens a sign-in window that nobody sees, and waits.
_ASKS_THE_HOST = re.compile(
    r"""\bgit(?P<options>(?:\s+-[cC]\s+(?:"[^"]*"|\S+))*)\s+(?:push|fetch|ls-remote)\s+\S"""
)
_ASKING_PAGES = {
    "plugins/team/skills/team-progress/references/sharing-a-change.md": 9,
    "plugins/core/skills/kit-setup/references/team-project.md": 12,
    "plugins/core/skills/branch-switch/SKILL.md": 2,
}
# What team-project.md names for a person to type, or as what somebody ran before.
_TYPED_BY_A_PERSON = (
    "git fetch origin",
    'git fetch --prune --no-prune-tags origin "+refs/heads/*:refs/remotes/origin/*"',
)


def _asks_and_waits(text: str) -> tuple[int, list[str]]:
    """How many printed calls ask the host, and those among them that would wait for a sign-in."""
    asking = [
        (element.text, call["options"])
        for element in _printed_elements(text)
        if element.text not in _TYPED_BY_A_PERSON
        for call in _ASKS_THE_HOST.finditer(element.text)
    ]
    waits = [
        line
        for line, options in asking
        if "credential.interactive=false" not in options
    ]
    return len(asking), waits


@pytest.mark.parametrize("relative", _ASKING_PAGES)
def test_a_printed_call_to_the_host_never_waits_for_a_sign_in(relative: str) -> None:
    asking, waits = _asks_and_waits(_read(relative))
    assert waits == []
    assert asking >= _ASKING_PAGES[relative], f"only {asking}: the scan has gone blind"


def test_a_call_to_the_host_that_would_wait_is_found() -> None:
    for wrong in (
        "git push -u origin main",
        'git -C "<team>" fetch origin && git -C "<team>" status',
        "git -c a.b=c ls-remote --heads origin",
    ):
        assert _asks_and_waits(f"Run `{wrong}` now.") == (1, [wrong])
    right = 'git -C "<a b>" -c credential.interactive=false push origin'
    assert _asks_and_waits(f"Run `{right}`, not a bare `git push`.") == (1, [])


def test_both_reads_of_a_release_standard_name_the_folder() -> None:
    intake = _read("plugins/qa/skills/release-readiness/references/intake.md")
    assert len(re.findall(r'-C "<the [^"]*folder>" show "<[^"]+>:\./<', intake)) == 2


def _wrong_remote_reads(text: str) -> list[str]:
    return [
        read.group()
        for read in _REMOTE_READ.finditer(text)
        if not read["path"].startswith("./")
    ]


def test_every_printed_read_of_a_remote_branch_works_in_git_bash() -> None:
    files = [*_markdown_surface(), "docs/adoption-guide.md"]
    texts = {relative: " ".join(_read(relative).split()) for relative in files}
    reads = sum(len(_REMOTE_READ.findall(text)) for text in texts.values())
    wrong = [
        f"{relative}: {read}"
        for relative, text in texts.items()
        for read in _wrong_remote_reads(text)
    ]
    assert wrong == []
    assert reads >= 7, f"only {reads} reads found: the scan has gone blind"


def test_a_read_without_the_folder_in_front_is_found() -> None:
    for wrong in (
        'git show "origin/<branch>:<file>"',
        "git -C \"<team>\" show 'origin/main:.github/x.yml'",
    ):
        assert _wrong_remote_reads(f"Read `{wrong}` first.") == [wrong]
    for right in (
        'git -C "<team>" show "origin/<branch>:./<file>"',
        'git show "<commit>:<path>"',
        'git show --stat "origin/main"',
    ):
        assert _wrong_remote_reads(f"Read `{right}` first.") == []


# A pattern that opens with a slash, given to git as an argument: Git Bash turns it into a folder of its
# own, and the search finds nothing. The page on Windows traps shows the form as the failing one.
_SLASH_PATTERN = re.compile(r"""\bgit\b[^`\n|]*?\sgrep\b[^`\n|]*?\s["']?/[\w<{:]""")
_SHOWS_THE_TRAP = "agent-delegate/references/windows-host-traps.md"


def test_no_page_hands_git_a_pattern_that_git_bash_rewrites() -> None:
    wrong = [
        f"{relative}, line {element.line}: {element.text}"
        for relative in _markdown_surface()
        if not relative.endswith(_SHOWS_THE_TRAP)
        for element in _printed_elements(_read(relative))
        if _SLASH_PATTERN.search(element.text)
    ]
    assert wrong == []


def test_a_pattern_that_opens_with_a_slash_is_found() -> None:
    assert _SLASH_PATTERN.search(
        'git grep -n -F --untracked -e "/orders/:id" -- "docs/"'
    )
    assert _SLASH_PATTERN.search("git -C <repo> grep /orders")
    piped = """printf '%s\\n' "/orders" | git grep -n -F -f - -- "docs/" """
    assert not _SLASH_PATTERN.search(piped)
    assert not _SLASH_PATTERN.search('git grep -n -F -e "orders/x" -- "<folder>/"')


def test_no_page_asks_for_a_call_that_the_shell_guard_refuses() -> None:
    asked = [
        f"{relative}: {found.group()}"
        for relative in _markdown_surface()
        for found in _ASKS_FOR_A_REFUSED_CALL.finditer(_read(relative))
    ]
    assert asked == []


@pytest.mark.parametrize(
    "text",
    [
        "start\nevery later call that reads it with the assignment and the check",
        "a command that needs the folder gets the `cd` in its own call",
    ],
)
def test_a_sentence_that_asks_for_a_refused_call_is_found(text: str) -> None:
    assert _ASKS_FOR_A_REFUSED_CALL.search(text)
    assert not _ASKS_FOR_A_REFUSED_CALL.search("start no call with an assignment")


# --- the permission rules the FAQ prints ----------------------------------------------------

_FAQ = _REPO_ROOT / "docs" / "faq.md"
_FAQ_HEADING = "## Can a skill run commands on my machine?"
_KIT_FOLDER = "<your home>/.claude/plugins/cache/lemmi/"
# What an `allow` rule may hold before its first `*`: the form, then the kit's folder, the path
# quoted or not. Anything shorter lets the agent run another Python.
_ALLOW_HEADS = frozenset({f'Bash({FORM} "{_KIT_FOLDER}', f"Bash({FORM} {_KIT_FOLDER}"})


class _OpenStart(NamedTuple):
    """A skill script with a start whose program the script itself does not fix."""

    rule: str | None  # the `ask` rule that keeps its line asking, or None
    line: str  # the words after the script's path that reach the start, or why none is needed


_ASKS_FOR_CORE_ROOT = "Bash(uv tool run *--cor*)"
# Every shipped skill script that starts something other than `find_program("<name>")`. A new one
# turns the scan below red until it stands here, with its `ask` rule or the reason it needs none.
_OPEN_STARTS = {
    "core/skills/post-task-review/scripts/mutant_run.py": _OpenStart(
        "Bash(uv tool run *mutant_run.py*)", "--defs m.toml --python /tmp/given"
    ),
    "core/skills/post-task-review/scripts/probe_checker.py": _OpenStart(
        "Bash(uv tool run *probe_checker.py*)", "--cmd 'given {file}'"
    ),
    "core/skills/post-task-review/scripts/review_core.py": _OpenStart(
        None, "git, looked up in the list that the start is given"
    ),
    "operations/skills/flow-mapping/scripts/code_index.py": _OpenStart(
        None, "uv with the helper file beside the script, and Windows' own taskkill"
    ),
    "operations/skills/flow-mapping/scripts/validate_flow_map.py": _OpenStart(
        _ASKS_FOR_CORE_ROOT, "--probe-stamps --core-root /tmp/given"
    ),
    "operations/skills/flow-mapping/scripts/validate_register.py": _OpenStart(
        _ASKS_FOR_CORE_ROOT, "--probe-stamps --cor /tmp/given"
    ),
    "orchestration/skills/orchestrate/scripts/launch_session.py": _OpenStart(
        "Bash(uv tool run *launch_session.py*)", "--cli given run brief.md"
    ),
}
_ASK_RULES = frozenset(
    {"Bash(uv tool run *..*)"}
    | {start.rule for start in _OPEN_STARTS.values() if start.rule is not None}
)
_STARTERS = frozenset(
    {"run", "Popen", "call", "check_call", "check_output", "system", "popen"}
)


def _open_starts(source: str) -> list[int]:
    """The line of each start in `source` whose program is not `find_program(<a fixed name>)`
    written in the call itself: a fixed name is a string, or a constant of the module."""
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        owner = node.func.value
        if not (isinstance(owner, ast.Name) and owner.id in {"subprocess", "os"}):
            continue
        if node.func.attr not in _STARTERS and not node.func.attr.startswith(
            ("exec", "spawn")
        ):
            continue
        command = node.args[0] if node.args else None
        first = (
            command.elts[0]
            if isinstance(command, ast.List | ast.Tuple) and command.elts
            else None
        )
        named = (
            first.args[0]
            if isinstance(first, ast.Call)
            and isinstance(first.func, ast.Name)
            and first.func.id == "find_program"
            and first.args
            else None
        )
        fixed = (isinstance(named, ast.Constant) and isinstance(named.value, str)) or (
            isinstance(named, ast.Name) and named.id.isupper()
        )
        if not fixed:
            found.append(node.lineno)
    return sorted(found)


def _rule_matches(rule: str, command: str) -> bool:
    """Whether `rule` covers `command`, `*` standing for any text and every other sign for itself."""
    words = rule.removeprefix("Bash(").removesuffix(")").split("*")
    return (
        re.fullmatch(".*".join(map(re.escape, words)), command, re.DOTALL) is not None
    )


def _faq_permissions() -> dict[str, list[str]]:
    """The `permissions` of the one JSON block under the FAQ's answer on running commands."""
    text = _FAQ.read_text(encoding="utf-8")
    assert text.count(_FAQ_HEADING) == 1, (
        f"{_FAQ_HEADING!r} is not one heading of the FAQ"
    )
    section = text.split(_FAQ_HEADING, 1)[1].split("\n## ", 1)[0]
    blocks = re.findall(r"^```json\n(.*?)^```", section, re.MULTILINE | re.DOTALL)
    assert len(blocks) == 1, f"{len(blocks)} JSON blocks under {_FAQ_HEADING!r}"
    loaded = cast(dict[str, dict[str, list[str]]], json.loads(blocks[0]))
    return loaded["permissions"]


def _permission_problems(permissions: Mapping[str, list[str]]) -> list[str]:
    """Each `allow` rule that does not stop at the kit's folder, and each `ask` rule missing."""
    allow = permissions.get("allow", [])
    problems = [
        f"an allow rule does not stop at the kit's folder before its first `*`: {rule}"
        for rule in allow
        if rule.split("*", 1)[0] not in _ALLOW_HEADS
    ]
    if not allow:
        problems.append("no allow rule, so nothing was checked")
    problems += [
        f"the ask rule {rule} is missing"
        for rule in sorted(_ASK_RULES - set(permissions.get("ask", [])))
    ]
    return problems


def test_the_faq_s_permission_rules_allow_the_kit_s_scripts_and_no_other_python() -> (
    None
):
    """script-interpreter-isolation#TC-44: the block the FAQ prints parses as JSON, each `allow`
    rule holds the form and the kit's folder before its first `*`, both spellings are there, and
    each `ask` rule is there: the one for `..`, and one for each script with an open start."""
    permissions = _faq_permissions()
    assert {rule.split("*", 1)[0] for rule in permissions["allow"]} == _ALLOW_HEADS
    assert _permission_problems(permissions) == []


def test_a_rule_that_lets_the_agent_run_any_python_is_found() -> None:
    """The check fires: a rule that ends at `-E *`, one that ends at the home folder, and a
    block with one `ask` rule dropped are each named."""
    permissions = _faq_permissions()
    for planted in (
        f"Bash({FORM} *)",
        f'Bash({FORM} "<your home>/*)',
        "Bash(uv tool run *)",
    ):
        found = _permission_problems({**permissions, "allow": [planted]})
        assert found and planted in found[0], (planted, found)
    dropped = sorted(_ASK_RULES)[0]
    ask = [rule for rule in permissions["ask"] if rule != dropped]
    assert _permission_problems({**permissions, "ask": ask}) == [
        f"the ask rule {dropped} is missing"
    ]


def _skill_scripts() -> dict[str, str]:
    """The source of each shipped skill script, by its path below `plugins/`, tests left out."""
    plugins = _REPO_ROOT / "plugins"
    return {
        path.relative_to(plugins).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(plugins.glob("*/skills/*/scripts/*.py"))
        if not path.name.startswith("test_")
    }


def test_each_script_that_starts_what_it_is_given_keeps_asking() -> None:
    """An `allow` rule lets every script of the kit run without a question, so a script whose start
    takes its program from its arguments or from a file would start anything unasked. Each has its
    `ask` rule, which covers the line that reaches the start and no line of another script."""
    scripts = _skill_scripts()
    assert len(scripts) >= 30, f"{len(scripts)} skill scripts read"
    assert {name for name, text in scripts.items() if _open_starts(text)} == set(
        _OPEN_STARTS
    )
    ask = _faq_permissions()["ask"]
    for name, start in _OPEN_STARTS.items():
        plain = f'{FORM} "<your home>/.claude/plugins/cache/lemmi/{name}"'
        line = f"{plain} {start.line}"
        covered = [rule for rule in ask if _rule_matches(rule, line)]
        if start.rule is None:
            assert not any(_rule_matches(rule, plain) for rule in ask), name
        else:
            assert covered == [start.rule], (name, covered)
    checked = f'{FORM} "<home>/operations/skills/flow-mapping/scripts/validate_flow_map.py" docs/flows/a.md'
    assert not any(_rule_matches(rule, checked) for rule in ask), (
        "a plain check of a flow document asks"
    )


@pytest.mark.parametrize(
    ("start", "is_open"),
    [
        ('subprocess.run([find_program("git"), "status"])', False),
        ("subprocess.run([find_program(GIT), *args])", False),
        ("subprocess.run([find_program(given), *args])", True),
        ("subprocess.run(command)", True),
        ("subprocess.Popen([args.python, '-m', 'pytest'])", True),
        ("subprocess.run(filled, shell=True)", True),
        ("os.system(given)", True),
        ("os.execvp(given, [given])", True),
    ],
)
def test_a_start_whose_program_is_given_is_found(start: str, is_open: bool) -> None:
    assert bool(_open_starts(start)) is is_open
