"""The code index the flow checks ask about a repository's code.

The checks ask it three questions only: which files declare a dotted name (`files_for`), does a
name resolve (`resolves`) and is it callable (`is_callable`). Every language is read by a parser
behind those three questions, so no check learns a language: `PARSERS` is a tuple, and a parser
added to it is used by every check unchanged. Python is read with the standard library's `ast`,
which needs nothing fetched and always loads.

What the index could not read is recorded in `not_checked`, never skipped silently: a language
whose files exist under the code root and that no parser reads, a parser that did not load, and
a file its parser rejected. A check that asked about a name and was answered no can then tell a
name that is missing from one that may be declared in code nobody read.

A language counts only when files of it exist under the code root: a build file that declares a
language with no file of it starts nothing and prints nothing, so a repository whose source
files are all Python is indexed as it was before the other languages arrived. The Language
sources below are a copy of the service indexer's table, held equal to it by a test, because
these scripts cannot import the kit package.

Standard library only.
"""

from __future__ import annotations

import ast
import fnmatch
import json
import os
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import NamedTuple, Protocol, cast

INLINE_CODE_RE = re.compile(r"`([^`]*)`")

PYTHON, CSHARP, GO, TYPESCRIPT, JAVASCRIPT = (
    "Python",
    "C#",
    "Go",
    "TypeScript",
    "JavaScript",
)
# The Language sources in the order that decides between them: a file-name pattern and the
# language it names. A `package.json` names TypeScript instead of JavaScript when a
# `tsconfig.json` sits beside it or it lists `typescript` among its dependencies or dev
# dependencies. A copy of the service indexer's table, held equal to it by a test.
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

NO_PARSER = "no parser"
FILE_REJECTED = "file rejected"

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


PARSERS: tuple[LanguageParser, ...] = (PythonParser(),)


def _source_files(root: Path, suffixes: Iterable[str]) -> dict[str, list[Path]]:
    """The files under `root` with one of `suffixes`, by suffix, each list sorted. Dot-folders,
    dot-files and SKIPPED_FOLDERS are skipped, and a suffix compares as the file system compares
    names, so the files found for `.py` are the ones a `*.py` glob finds."""
    wanted = {os.path.normcase(suffix) for suffix in suffixes}
    found: dict[str, list[Path]] = {}
    for path in root.rglob("*"):
        if any(
            part.startswith(".") or part in SKIPPED_FOLDERS
            for part in path.relative_to(root).parts
        ):
            continue
        suffix = os.path.normcase(path.suffix)
        if suffix in wanted and path.is_file():
            found.setdefault(suffix, []).append(path)
    return {suffix: sorted(paths) for suffix, paths in found.items()}


def _json_object(value: object) -> dict[str, object] | None:
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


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
        known = [suffix for parser in parsers for suffix in parser.suffixes]
        sources = _source_files(root, [*known, *SOURCE_SUFFIXES])
        for parser in parsers:
            index._read(parser, sources)
        if detect_unparsed:
            index._detect_unparsed(root, known, sources)
        return index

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
        try:
            parser.load()
        except ParserUnavailable as error:
            self.not_checked.append(Unread(language, str(error), language))
            return
        for path in files:
            try:
                declarations = parser.declarations(
                    path.read_text(encoding="utf-8"), path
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
        found = {
            language
            for suffix, language in SOURCE_SUFFIXES.items()
            if sources.get(os.path.normcase(suffix))
        }
        for language in sorted(found | declared_languages(root, self.display_root)):
            # A language enters only when files of it exist under the code root and no parser
            # read them: a declared language with no file of it starts nothing.
            unread = {
                os.path.normcase(suffix)
                for suffix, named in SOURCE_SUFFIXES.items()
                if named == language
            } - read
            if any(sources.get(suffix) for suffix in unread):
                self.not_checked.append(Unread(language, NO_PARSER, language))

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
