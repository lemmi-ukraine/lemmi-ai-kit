"""The code index the flow checks ask about a repository's code.

The checks ask it three questions only: which files declare a dotted name (`files_for`), does a
name resolve (`resolves`) and is it callable (`is_callable`). Every language is read by a parser
behind those three questions, so no check learns a language: `PARSERS` is a tuple, and a parser
added to it is used by every check unchanged. Python is read with the standard library's `ast`,
which needs nothing fetched and always loads. C#, Go and TypeScript are read by the helper script
beside this one, `ts_symbols.py`, which uv runs once per index with pinned tree-sitter grammars
from its lock file, in the helper's own folder so the analysed repository's Python setup is not
read; the first run needs the network to fetch them, later runs reuse uv's cache.

What the index could not read is recorded in `not_checked`, never skipped silently: a language
whose files exist under the code root and that no parser reads, a parser that did not load, and
a file its parser rejected. A check that asked about a name and was answered no can then tell a
name that is missing from one that may be declared in code nobody read. The helper is guarded
here, so every script that builds an index passes through the same guards: no `uv` in an
absolute PATH folder (the current folder, the analysed repository's root, is never searched), no
lock file beside the helper (uv would install the pins with no digest checked), a run past
HELPER_TIMEOUT, and any outcome but exit 0 with one JSON document of the helper's form each make
every language the run was asked for not checked, with the reason.

A language counts only when files of it exist under the code root: a build file that declares a
language with no file of it starts nothing and prints nothing, so a repository whose source
files are all Python is indexed as it was before the other languages arrived. A file of any
language but Python in a virtual environment, an installed package or a coverage report is not
the project's code: no parser reads it and no search for an unread language counts it. The
Language sources below are a copy of the service indexer's table, held equal to it by a test,
because these scripts cannot import the kit package.

Standard library only.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import fnmatch
import json
import os
import re
import signal
import subprocess
import warnings
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import NamedTuple, Protocol, cast

from flow_support import searchable_folder

INLINE_CODE_RE = re.compile(r"`([^`]*)`")

PYTHON, CSHARP, GO, TYPESCRIPT, JAVASCRIPT = (
    "Python",
    "C#",
    "Go",
    "TypeScript",
    "JavaScript",
)
# The Language sources: a file-name pattern and the language it names. A `package.json` names
# TypeScript instead of JavaScript when a `tsconfig.json` sits beside it or it lists `typescript`
# among its dependencies or dev dependencies. A copy of the service indexer's table, held equal
# to it by a test; this index reads every hit, so the table's order decides nothing here.
LANGUAGE_SOURCES: tuple[tuple[str, str], ...] = (
    ("pyproject.toml", PYTHON),
    ("setup.cfg", PYTHON),
    ("requirements*.txt", PYTHON),
    ("*.csproj", CSHARP),
    ("*.sln", CSHARP),
    ("go.mod", GO),
    ("package.json", JAVASCRIPT),
)
PACKAGE_JSON = "package.json"
TSCONFIG = "tsconfig.json"
TYPESCRIPT_PACKAGE = "typescript"
DEPENDENCY_KEYS = ("dependencies", "devDependencies")

# The source suffixes the index knows and the language each is written in: the four languages
# a parser may read, then languages no parser reads. A file of one of them under the code root
# that no loaded parser reads puts its language in `not_checked`.
SOURCE_SUFFIXES: dict[str, str] = {
    ".py": PYTHON,
    ".cs": CSHARP,
    ".go": GO,
    ".ts": TYPESCRIPT,
    ".tsx": TYPESCRIPT,
    ".mts": TYPESCRIPT,
    ".cts": TYPESCRIPT,
    ".js": JAVASCRIPT,
    ".jsx": JAVASCRIPT,
    ".mjs": JAVASCRIPT,
    ".cjs": JAVASCRIPT,
    ".java": "Java",
    ".kt": "Kotlin",
    ".rs": "Rust",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".c": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".h": "C",
    ".scala": "Scala",
    ".ex": "Elixir",
}
# A parser's language id, as `--languages` and `files_read` spell it, and the name a NOT CHECKED
# line prints. A parser whose id is not listed is printed by its id.
LANGUAGE_NAMES = {
    "python": PYTHON,
    "csharp": CSHARP,
    "go": GO,
    "typescript": TYPESCRIPT,
}
# Folders no language's discovery enters, besides every dot-folder.
SKIPPED_FOLDERS = frozenset({"node_modules", "__pycache__"})
# The folders and file-name endings one language's discovery also skips: build output, generated
# code, vendored code and declaration-only files. Endings compare in lower case. The helper keeps
# a copy for the three languages it reads, which the tests hold equal to this one.
LANGUAGE_SKIPS: dict[str, tuple[frozenset[str], tuple[str, ...]]] = {
    CSHARP: (frozenset({"bin", "obj"}), (".g.cs", ".designer.cs")),
    GO: (frozenset({"vendor"}), ()),
    TYPESCRIPT: (frozenset({"build", "dist"}), (".d.ts", ".d.mts", ".d.cts")),
    JAVASCRIPT: (frozenset({"build", "dist"}), ()),
}
NO_SKIPS: tuple[frozenset[str], tuple[str, ...]] = (frozenset(), ())
# Folders that hold a virtual environment, installed packages or a coverage report, at any depth:
# files the project did not write (a virtual environment's C headers, a package's C# or
# TypeScript sources, coverage.py's JavaScript). A folder holding ENVIRONMENT_MARKER is a Python
# environment whatever its name. A file of any language but Python found there is not the
# project's code: no parser reads it and no search for an unread language counts it. Python's
# own reading is unchanged, every `*.py` file as before, so a Python repository indexes as it
# did. The helper keeps a copy of both, which the tests hold equal to these.
ENVIRONMENT_FOLDERS = frozenset({"venv", "site-packages", "htmlcov"})
ENVIRONMENT_MARKER = "pyvenv.cfg"

NO_PARSER = "no parser"
NOT_SELECTED = "parser not selected"
FILE_REJECTED = "file rejected"

# The helper that reads C#, Go and TypeScript, its lock, and how it is run and judged.
HELPER = Path(__file__).resolve().with_name("ts_symbols.py")
HELPER_LOCK = HELPER.with_name(f"{HELPER.name}.lock")
# Seconds a helper run may take before it is killed: a first run fetches the parsers.
HELPER_TIMEOUT = 120
# Seconds to wait for a killed helper's output to close.
KILL_WAIT = 10
UV_NOT_FOUND = "uv not found"
LOCK_MISSING = "lock file missing"
TIMED_OUT = "helper timed out"
DID_NOT_LOAD = "parser did not load"
NOT_STARTED = "the helper was not started for this code root"
# uv's refusal under `--locked` names a `uv.lock` and advises `uv lock`, which in an analysed
# uv project would rewrite that project's own lock: the reason printed names the helper's.
LOCK_REFUSED = "uv refused the helper's lock (its pins or this uv's lock format differ)"
# The PATHEXT endings a Windows command search tries when PATHEXT is not set.
DEFAULT_PATHEXT = ".COM;.EXE;.BAT;.CMD"
# The kinds a declaration may have, and the ones a caller can call.
KINDS = frozenset(
    {
        "class",
        "struct",
        "interface",
        "enum",
        "record",
        "type",
        "function",
        "method",
        "property",
        "field",
        "const",
    }
)
CALLABLE_KINDS = frozenset({"class", "struct", "record", "function", "method"})
HELPER_KEYS = frozenset({"languages", "files", "rejected"})
HELPER_FILE_KEYS = frozenset({"path", "language", "declarations"})
HELPER_REJECTED_KEYS = frozenset({"path", "language"})
HELPER_DECLARATION_KEYS = frozenset({"names", "kind", "line"})

# A printed value holding one of these prints as UNPRINTABLE: a file name can hold a line break,
# and printed raw it would end the line it is in and forge the next one.
UNPRINTABLE_RE = re.compile(r"[\x00-\x1f\x7f]")
UNPRINTABLE = "unprintable value"


def printable(value: str) -> str:
    return UNPRINTABLE if UNPRINTABLE_RE.search(value) else value


class ParserUnavailable(Exception):
    """A parser that cannot be loaded on this machine; the message is the reason printed."""


class Unparseable(Exception):
    """A file its parser rejected: the file contributes no declaration."""


@dataclass(frozen=True)
class Declaration:
    """One declaration a parser read: every dotted spelling a document may cite for it, its
    kind, whether it is callable, and its file (absolute, or relative to the code root) and
    line."""

    names: tuple[str, ...]
    kind: str
    callable: bool
    file: Path
    line: int


class LanguageParser(Protocol):
    """What the index needs of one language's parser."""

    language: str  # the id `--languages` and `files_read` use, such as `python`
    suffixes: tuple[str, ...]  # the file suffixes it reads, such as `.py`

    def load(self) -> None:
        """Make the parser ready to read, or raise ParserUnavailable with the reason."""
        ...

    def declarations(self, text: str, file: Path) -> list[Declaration]:
        """The declarations of `file`, whose contents are `text`; raise Unparseable when the
        parser rejects the file."""
        ...


class Location(NamedTuple):
    """Where a declaration is: its file as the index stores it, its line and its kind."""

    file: str
    line: int
    kind: str


class Unread(NamedTuple):
    """Something the index could not read. The subject is a language's name, or the path of a
    file its parser rejected; the language is the one the subject is written in."""

    subject: str
    reason: str
    language: str

    def cause(self) -> str:
        """`<language>: <reason>`, naming the file when the entry is a file."""
        reason = printable(self.reason)
        if self.subject == self.language:
            return f"{self.language}: {reason}"
        return f"{self.language}: {reason}: {printable(self.subject)}"

    def note(self) -> str:
        """The line a run prints for this entry when no finding needed what it left unread."""
        return f"note: not checked {printable(self.subject)}: {printable(self.reason)}"


def causes(entries: Iterable[Unread]) -> str:
    """Every entry's cause in order, as a NOT CHECKED line's parenthesis lists them."""
    return "; ".join(entry.cause() for entry in entries)


def normalize_symbol(value: str) -> str:
    symbol = INLINE_CODE_RE.sub(r"\1", value).strip()
    if symbol.endswith("()"):
        symbol = symbol[:-2]
    return symbol


def assigned_names(node: ast.Assign | ast.AnnAssign) -> Iterable[str]:
    targets = list(node.targets) if isinstance(node, ast.Assign) else [node.target]
    for target in targets:
        if isinstance(target, ast.Name):
            yield target.id


class PythonParser:
    """Python, read with `ast`: each module-level function, class and assigned name, and each
    class's methods and assigned names, under its own name and under the file's module name."""

    language: str = "python"
    suffixes: tuple[str, ...] = (".py",)

    def load(self) -> None:
        """`ast` ships with Python: there is nothing to fetch and nothing that can fail."""

    def declarations(self, text: str, file: Path) -> list[Declaration]:
        try:
            # A warning about the project's code names no file (`<unknown>:2:`), so none is
            # shown; code the parser rejects still raises.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError) as error:
            # ValueError: a null byte, before Python 3.12; RecursionError: nesting too deep.
            raise Unparseable(file) from error
        module = file.stem
        found: list[Declaration] = []

        def add(node: ast.stmt, kind: str, callable_: bool, *names: str) -> None:
            found.append(Declaration(names, kind, callable_, file, node.lineno))

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                add(node, "function", True, node.name, f"{module}.{node.name}")
            elif isinstance(node, ast.ClassDef):
                add(node, "class", True, node.name, f"{module}.{node.name}")
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        add(
                            child,
                            "method",
                            True,
                            f"{node.name}.{child.name}",
                            f"{module}.{node.name}.{child.name}",
                        )
                    elif isinstance(child, (ast.Assign, ast.AnnAssign)):
                        for name in assigned_names(child):
                            add(
                                child,
                                "field",
                                False,
                                f"{node.name}.{name}",
                                f"{module}.{node.name}.{name}",
                            )
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                for name in assigned_names(node):
                    add(node, "const", False, name, f"{module}.{name}")
        return found


class HelperDeclaration(NamedTuple):
    """One declaration the helper printed: its dotted spellings, its kind and its line."""

    names: tuple[str, ...]
    kind: str
    line: int


# The declarations the helper read, by the file's POSIX path relative to the code root.
HelperFiles = dict[str, tuple[HelperDeclaration, ...]]


class HelperRun:
    """The one helper run a build makes, over its code root, for every language it asked for:
    started by the first language that needs it, its outcome kept for the others."""

    def __init__(self, root: Path, languages: Sequence[str]) -> None:
        self.root = root
        self.languages = tuple(languages)
        self._files: HelperFiles | None = None
        self._failure: str | None = None

    def files(self) -> HelperFiles:
        """The helper's declarations by file; raise ParserUnavailable with the reason it gave
        none."""
        if self._files is None and self._failure is None:
            try:
                self._files = run_helper(self.root, self.languages)
            except ParserUnavailable as error:
                self._failure = str(error)
        if self._files is None:
            raise ParserUnavailable(self._failure or DID_NOT_LOAD)
        return self._files


@dataclass(frozen=True)
class HelperParser:
    """A language the helper reads with its pinned tree-sitter grammar. The entries of PARSERS
    have no run: `CodeIndex.build` gives each language with files the run they all share."""

    language: str
    suffixes: tuple[str, ...]
    run: HelperRun | None = None

    def load(self) -> None:
        if self.run is None:
            raise ParserUnavailable(NOT_STARTED)
        self.run.files()

    def declarations(self, text: str, file: Path) -> list[Declaration]:
        del text  # the helper read the file itself
        if self.run is None:
            raise Unparseable(file)
        try:
            name = file.relative_to(self.run.root).as_posix()
        except ValueError:
            raise Unparseable(file) from None
        found = self.run.files().get(name)
        if found is None:
            # Rejected by its grammar, or a file the helper did not read: either way unread.
            raise Unparseable(file)
        return [
            Declaration(
                item.names, item.kind, item.kind in CALLABLE_KINDS, file, item.line
            )
            for item in found
        ]


PARSERS: tuple[LanguageParser, ...] = (
    PythonParser(),
    HelperParser("csharp", (".cs",)),
    HelperParser("go", (".go",)),
    HelperParser("typescript", (".ts", ".tsx", ".mts", ".cts")),
)


def parsers_named(value: str) -> tuple[LanguageParser, ...]:
    """The parsers a `--languages` value names, comma-separated, in the order of PARSERS."""
    known = [parser.language for parser in PARSERS]
    names = {name.strip() for name in value.split(",") if name.strip()}
    unknown = sorted(names - set(known))
    if not names or unknown:
        raise argparse.ArgumentTypeError(
            f"expected one or more of {', '.join(known)}, comma-separated"
            + (f"; not a parser: {', '.join(unknown)}" if unknown else "")
        )
    return tuple(parser for parser in PARSERS if parser.language in names)


LANGUAGES_HELP = (
    "read the code with these parsers only ("
    + ", ".join(parser.language for parser in PARSERS)
    + "): 'python' alone indexes the code as the Python-only validator did and looks for no "
    "other language; any other selection reports code of a language it leaves out NOT "
    "CHECKED. Default: every parser, and code in a language no parser reads is reported "
    "NOT CHECKED"
)


def index_for(
    root: Path,
    languages: Sequence[LanguageParser] | None,
    display_root: Path | None = None,
) -> CodeIndex:
    """The index a script's `--languages` value asks for: every parser when it is None, else the
    named parsers. `python` alone is the way back to the Python-only index and looks for no other
    language; any other selection still finds the languages it leaves out."""
    if languages is None:
        return CodeIndex.build(root, display_root=display_root)
    python_only = [parser.language for parser in languages] == [PythonParser.language]
    return CodeIndex.build(
        root,
        parsers=languages,
        display_root=display_root,
        detect_unparsed=not python_only,
    )


def find_uv() -> str | None:
    """The `uv` in the first absolute PATH folder that holds one, never one in the current folder.

    `shutil.which("uv")` searches the current folder first on Windows (always before Python 3.12,
    and from 3.12 unless NoDefaultCurrentDirectoryInExePath is set), and an empty or relative PATH
    entry everywhere; the scripts run from the analysed repository's root, so a `uv.cmd` that
    repository holds would be started with the helper's arguments. Each folder
    `searchable_folder` accepts, absolute and on Windows with a drive or a UNC share, is
    searched alone, with the PATHEXT endings on Windows."""
    endings = [""]
    if os.name == "nt":
        pathext = os.environ.get("PATHEXT") or DEFAULT_PATHEXT
        endings = [ending for ending in pathext.split(os.pathsep) if ending]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not searchable_folder(entry, os.name == "nt"):
            continue
        folder = entry.strip().strip('"')
        for ending in endings:
            candidate = os.path.join(folder, f"uv{ending}")
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    return None


def helper_command(uv: str, root: Path, languages: Sequence[str]) -> list[str]:
    """The command that runs the helper over `root` for `languages` with the `uv` found. uv starts
    in the helper's own folder (`--directory`), so a `.venv`, a `.python-version` or a uv setting
    of the analysed repository, which is the current folder, cannot choose the Python that runs
    the helper; `--root` is therefore absolute."""
    return [
        uv,
        "--quiet",
        "run",
        "--locked",
        "--no-build",
        "--directory",
        str(HELPER.parent),
        "--script",
        str(HELPER),
        "--root",
        str(root.resolve()),
        "--languages",
        ",".join(languages),
    ]


def run_helper(root: Path, languages: Sequence[str]) -> HelperFiles:
    """Run the helper over `root` for `languages` and return what it read, by file. Each guard
    that stops it raises ParserUnavailable with the reason a NOT CHECKED line names."""
    uv = find_uv()
    if uv is None:
        raise ParserUnavailable(UV_NOT_FOUND)
    # Checked before uv is called: without its lock, uv installs the pins with no digest checked.
    if not HELPER_LOCK.is_file():
        raise ParserUnavailable(LOCK_MISSING)
    returncode, stdout, stderr = _bounded_run(helper_command(uv, root, languages))
    files = helper_files(stdout, languages) if returncode == 0 else None
    if files is None:
        said = _first_line(stderr)
        if returncode and "`--locked`" in said:
            said = LOCK_REFUSED
        if not said:
            said = (
                f"the helper exited {returncode}"
                if returncode
                else "the helper printed no JSON of its form"
            )
        raise ParserUnavailable(f"{DID_NOT_LOAD}: {said}")
    return files


def _bounded_run(command: Sequence[str]) -> tuple[int, bytes, bytes]:
    """Run `command` for at most HELPER_TIMEOUT seconds, killing it and every process it started
    on expiry. uv's own environment variable for an active project and the `PYTHON*` variables,
    through which a `PYTHONPATH` could load a project's module into the helper, are dropped, and
    colour is off, so stderr holds only what the run had to say."""
    environment = {
        key: value
        for key, value in os.environ.items()
        if key != "VIRTUAL_ENV" and not key.upper().startswith("PYTHON")
    }
    environment["NO_COLOR"] = "1"
    try:
        process = subprocess.Popen(
            list(command),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            start_new_session=os.name != "nt",
        )
    except OSError as error:
        raise ParserUnavailable(f"{DID_NOT_LOAD}: {printable(str(error))}") from None
    try:
        stdout, stderr = process.communicate(timeout=HELPER_TIMEOUT)
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.communicate(timeout=KILL_WAIT)
        raise ParserUnavailable(TIMED_OUT) from None
    return process.returncode, stdout, stderr


def _kill_tree(process: subprocess.Popen[bytes]) -> None:
    """Kill the helper and what it started: uv runs the script in a child process of its own,
    which would keep the output open after uv alone was killed."""
    with contextlib.suppress(OSError):
        if os.name == "nt":
            system_root = os.environ.get("SYSTEMROOT")
            if system_root:
                subprocess.run(
                    [
                        str(Path(system_root, "System32", "taskkill.exe")),
                        "/F",
                        "/T",
                        "/PID",
                        str(process.pid),
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=KILL_WAIT,
                )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        process.kill()


def _first_line(stderr: bytes) -> str:
    """The first line of `stderr` that holds anything, as it may be printed."""
    for line in stderr.decode("utf-8", errors="replace").splitlines():
        if line.strip():
            return printable(line.strip())
    return ""


def helper_files(stdout: bytes, languages: Sequence[str]) -> HelperFiles | None:
    """The declarations by file in the helper's one JSON document, or None when stdout is not
    one document of its form for exactly `languages`: then nothing in it counts."""
    try:
        loaded: object = json.loads(stdout.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    document = _json_object(loaded)
    if document is None or set(document) != HELPER_KEYS:
        return None
    listed, rejected = _json_list(document["files"]), _json_list(document["rejected"])
    if document["languages"] != list(languages) or listed is None or rejected is None:
        return None
    files: HelperFiles = {}
    for value in listed:
        entry = _json_object(value)
        if entry is None or set(entry) != HELPER_FILE_KEYS:
            return None
        path, declared = entry["path"], _json_list(entry["declarations"])
        if (
            not isinstance(path, str)
            or path in files
            or entry["language"] not in languages
            or declared is None
        ):
            return None
        found = [_helper_declaration(item) for item in declared]
        if None in found:
            return None
        files[path] = tuple(item for item in found if item is not None)
    for value in rejected:
        entry = _json_object(value)
        if (
            entry is None
            or set(entry) != HELPER_REJECTED_KEYS
            or not isinstance(entry["path"], str)
            or entry["path"] in files
            or entry["language"] not in languages
        ):
            return None
    return files


def _helper_declaration(value: object) -> HelperDeclaration | None:
    item = _json_object(value)
    if item is None or set(item) != HELPER_DECLARATION_KEYS:
        return None
    names, kind, line = _json_list(item["names"]), item["kind"], item["line"]
    if (
        not names
        or not all(isinstance(name, str) and name for name in names)
        or kind not in KINDS
        or not isinstance(line, int)
        or isinstance(line, bool)
        or line < 1
    ):
        return None
    return HelperDeclaration(tuple(cast("list[str]", names)), cast("str", kind), line)


def _skipped(relative: Path, suffix: str) -> bool:
    """Whether a file's place skips it: under a dot-folder or one of SKIPPED_FOLDERS, a dot-file,
    or in a folder or with a name ending its language's discovery skips."""
    parts = relative.parts
    if any(part.startswith(".") or part in SKIPPED_FOLDERS for part in parts):
        return True
    folders, endings = LANGUAGE_SKIPS.get(SOURCE_SUFFIXES.get(suffix, ""), NO_SKIPS)
    return any(
        part in folders for part in parts[:-1]
    ) or relative.name.lower().endswith(endings)


def _source_files(root: Path, suffixes: Iterable[str]) -> dict[str, list[Path]]:
    """The files under `root` with one of `suffixes`, by suffix, each list sorted. Dot-folders,
    dot-files, SKIPPED_FOLDERS and each language's own skips are passed over, and a suffix
    compares as the file system compares names, so the files found for `.py` are the ones a
    `*.py` glob finds."""
    wanted = {os.path.normcase(suffix) for suffix in suffixes}
    found: dict[str, list[Path]] = {}
    environments: dict[Path, bool] = {}
    for path in root.rglob("*"):
        suffix = os.path.normcase(path.suffix)
        if suffix not in wanted or _skipped(path.relative_to(root), suffix):
            continue
        if SOURCE_SUFFIXES.get(suffix) != PYTHON and _in_environment(
            root, path, environments
        ):
            continue
        if path.is_file():
            found.setdefault(suffix, []).append(path)
    return {suffix: sorted(paths) for suffix, paths in found.items()}


def _in_environment(root: Path, path: Path, seen: dict[Path, bool]) -> bool:
    """Whether `path` lies under an ENVIRONMENT_FOLDERS name, or in a folder holding
    ENVIRONMENT_MARKER from its own up to `root`; `seen` keeps each folder's answer."""
    if any(part in ENVIRONMENT_FOLDERS for part in path.relative_to(root).parts[:-1]):
        return True
    folder = path.parent
    while True:
        marked = seen.get(folder)
        if marked is None:
            marked = (folder / ENVIRONMENT_MARKER).is_file()
            seen[folder] = marked
        if marked:
            return True
        if folder == root or folder == folder.parent:
            return False
        folder = folder.parent


def _json_object(value: object) -> dict[str, object] | None:
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def _json_list(value: object) -> list[object] | None:
    return cast("list[object]", value) if isinstance(value, list) else None


def _package_language(folder: Path) -> str | None:
    """The language the `package.json` in `folder` declares, or None when it is no JSON object."""
    try:
        loaded: object = json.loads((folder / PACKAGE_JSON).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None
    package = _json_object(loaded)
    if package is None:
        return None
    beside = (folder / TSCONFIG).is_file()
    listed = any(
        TYPESCRIPT_PACKAGE in (_json_object(package.get(key)) or {})
        for key in DEPENDENCY_KEYS
    )
    return TYPESCRIPT if beside or listed else JAVASCRIPT


def _with_helper_run(
    parsers: Sequence[LanguageParser], root: Path, sources: dict[str, list[Path]]
) -> list[LanguageParser]:
    """The parsers, each helper language with files under `root` given the one run they share.
    A language with no file is asked for nothing, so a repository with no file the helper reads
    starts no helper and needs no uv."""
    requested = [
        parser.language
        for parser in parsers
        if isinstance(parser, HelperParser)
        and any(sources.get(os.path.normcase(suffix)) for suffix in parser.suffixes)
    ]
    if not requested:
        return list(parsers)
    run = HelperRun(root, requested)
    return [
        replace(parser, run=run)
        if isinstance(parser, HelperParser) and parser.language in requested
        else parser
        for parser in parsers
    ]


def declared_languages(code_root: Path, project_root: Path | None) -> set[str]:
    """Every language a Language source declares in the code root or a folder above it, up to
    the project root: every hit, not the first."""
    folders = [code_root.resolve()]
    top = folders[0] if project_root is None else project_root.resolve()
    while folders[-1] != top and top in folders[-1].parents:
        folders.append(folders[-1].parent)
    languages: set[str] = set()
    for folder in folders:
        try:
            names = sorted(entry.name for entry in folder.iterdir() if entry.is_file())
        except OSError:
            continue
        for name in names:
            language = next(
                (
                    named
                    for pattern, named in LANGUAGE_SOURCES
                    if fnmatch.fnmatchcase(name, pattern)
                ),
                None,
            )
            if name == PACKAGE_JSON:
                language = _package_language(folder)
            if language is not None:
                languages.add(language)
    return languages


class CodeIndex:
    """Which files declare each dotted name, from every parser that read the code root."""

    def __init__(self, root: Path, display_root: Path | None = None) -> None:
        self.root = root.resolve()
        self.display_root = None if display_root is None else display_root.resolve()
        self._symbols: dict[str, set[str]] = {}
        self._callables: set[str] = set()
        self._locations: dict[str, set[Location]] = {}
        # The language each suffix is written in: the table's, then each parser's own.
        self._languages = {
            os.path.normcase(suffix): language
            for suffix, language in SOURCE_SUFFIXES.items()
        }
        self.not_checked: list[Unread] = []
        self.files_read: dict[str, int] = {}
        self._read_suffixes: set[str] = set()

    @classmethod
    def build(
        cls,
        root: Path,
        parsers: Sequence[LanguageParser] = PARSERS,
        display_root: Path | None = None,
        *,
        detect_unparsed: bool = True,
    ) -> CodeIndex:
        """Read `root` with each parser. Every stored file name is the POSIX path relative to
        `display_root`, else to `root`. With `detect_unparsed` off, a language no parser reads
        is not looked for, so nothing but the parsers' own failures enters `not_checked`."""
        index = cls(root, display_root)
        # The resolved root: a relative one would be joined to itself when a path is shown.
        root = index.root
        known = [suffix for parser in parsers for suffix in parser.suffixes]
        sources = _source_files(root, [*known, *SOURCE_SUFFIXES])
        for parser in _with_helper_run(parsers, root, sources):
            index._read(parser, sources)
        if detect_unparsed:
            index._detect_unparsed(root, known, sources)
        return index

    def code_suffixes(self) -> set[str]:
        """The suffixes, without the dot, of the parsers other than Python that read a file
        under the code root: a cited file of one of them is this repository's code."""
        return set(self._read_suffixes)

    def _display_path(self, path: Path) -> str:
        resolved = (self.root / path).resolve()
        if self.display_root is not None:
            try:
                return resolved.relative_to(self.display_root).as_posix()
            except ValueError:
                pass
        try:
            return resolved.relative_to(self.root).as_posix()
        except ValueError:
            # A link that leads outside both roots: named by its file name.
            return path.name

    def _read(self, parser: LanguageParser, sources: dict[str, list[Path]]) -> None:
        language = LANGUAGE_NAMES.get(parser.language, parser.language)
        suffixes = {os.path.normcase(suffix) for suffix in parser.suffixes}
        self._languages.update(dict.fromkeys(suffixes, language))
        self.files_read.setdefault(parser.language, 0)
        files = sorted(
            {path for suffix in suffixes for path in sources.get(suffix, [])}
        )
        if not files:
            return  # a language with no file under the code root starts nothing
        if parser.language != PythonParser.language:
            self._read_suffixes.update(
                suffix.lstrip(".").lower() for suffix in parser.suffixes
            )
        try:
            parser.load()
        except ParserUnavailable as error:
            self.not_checked.append(Unread(language, str(error), language))
            return
        for path in files:
            try:
                declarations = parser.declarations(
                    # utf-8-sig: some Windows editors start a file with a byte-order mark
                    path.read_text(encoding="utf-8-sig"),
                    path,
                )
            except (OSError, UnicodeDecodeError, Unparseable):
                shown = self._display_path(path)
                self.not_checked.append(Unread(shown, FILE_REJECTED, language))
                continue
            shown_as: dict[Path, str] = {}
            for declaration in declarations:
                if declaration.file not in shown_as:
                    shown_as[declaration.file] = self._display_path(declaration.file)
                self._add(declaration, shown_as[declaration.file])
            self.files_read[parser.language] += 1

    def _detect_unparsed(
        self, root: Path, known: Sequence[str], sources: dict[str, list[Path]]
    ) -> None:
        read = {os.path.normcase(suffix) for suffix in known}
        # The sources hold no file of an environment folder but Python's (`_source_files`).
        project = {
            suffix: paths for suffix, paths in sources.items() if suffix not in read
        }
        found = {
            language
            for suffix, language in SOURCE_SUFFIXES.items()
            if project.get(os.path.normcase(suffix))
        }
        parsed = {
            LANGUAGE_NAMES.get(parser.language, parser.language) for parser in PARSERS
        }
        for language in sorted(found | declared_languages(root, self.display_root)):
            # A language enters only when files of it exist under the code root and no parser
            # read them: a declared language with no file of it starts nothing.
            unread = {
                os.path.normcase(suffix)
                for suffix, named in SOURCE_SUFFIXES.items()
                if named == language
            } - read
            if any(project.get(suffix) for suffix in unread):
                reason = NOT_SELECTED if language in parsed else NO_PARSER
                self.not_checked.append(Unread(language, reason, language))

    def _add(self, declaration: Declaration, file_name: str) -> None:
        place = Location(file_name, declaration.line, declaration.kind)
        for symbol in declaration.names:
            self._symbols.setdefault(symbol, set()).add(file_name)
            self._locations.setdefault(symbol, set()).add(place)
            if declaration.callable:
                self._callables.add(symbol)

    def files_for(self, raw_symbol: str) -> set[str]:
        symbol = normalize_symbol(raw_symbol)
        direct = self._symbols.get(symbol)
        if direct:
            return set(direct)

        parts = symbol.split(".")
        candidates: set[str] = set()
        for key, files in self._symbols.items():
            if (
                key == symbol
                or key.endswith(f".{symbol}")
                or (len(parts) >= 2 and key.endswith(f".{parts[-2]}.{parts[-1]}"))
            ):
                candidates.update(files)
        return candidates

    def resolves(self, raw_symbol: str) -> bool:
        return bool(self.files_for(raw_symbol))

    def is_callable(self, raw_symbol: str) -> bool:
        symbol = normalize_symbol(raw_symbol)
        if symbol in self._callables:
            return True
        return any(
            key.endswith(f".{symbol}") or key.endswith(symbol)
            for key in self._callables
        )

    def locate(self, raw_symbol: str) -> list[Location]:
        """Where the declarations behind `files_for`'s answer are, by the same lookup: the exact
        name's when it is indexed, else every looser match's, sorted by file and line."""
        symbol = normalize_symbol(raw_symbol)
        direct = self._locations.get(symbol)
        if direct:
            return sorted(direct)
        parts = symbol.split(".")
        found: set[Location] = set()
        for key, places in self._locations.items():
            if (
                key == symbol
                or key.endswith(f".{symbol}")
                or (len(parts) >= 2 and key.endswith(f".{parts[-2]}.{parts[-1]}"))
            ):
                found.update(places)
        return sorted(found)

    def is_unread(self, file_name: str) -> bool:
        """Whether a cited file is one the index could not read: a file its parser rejected, or
        a file of a language in `not_checked`."""
        language = self._languages.get(
            os.path.normcase(PurePosixPath(file_name).suffix)
        )
        return any(
            entry.subject == file_name or entry.subject == entry.language == language
            for entry in self.not_checked
        )
