# /// script
# requires-python = ">=3.11,<3.15"
# dependencies = [
#     "tree-sitter==0.26.1",
#     "tree-sitter-c-sharp==0.23.5",
#     "tree-sitter-go==0.25.0",
#     "tree-sitter-typescript==0.23.2",
# ]
#
# [tool.uv]
# exclude-newer = "2026-11-28T00:00:00Z"
# ///
"""Read the C#, Go and TypeScript declarations under a code root for the flow checks' code index.

The code index runs this script through uv, which installs the four packages pinned above from
the lock file beside it, and reads one JSON document from its stdout:

    {"languages": [<language>, ...],
     "files": [{"path": <path>, "language": <language>,
                "declarations": [{"names": [<dotted name>, ...], "kind": <kind>, "line": <n>}]}],
     "rejected": [{"path": <path>, "language": <language>}]}

A path is POSIX and relative to `--root`; `names` holds every dotted spelling a flow document may
cite for one declaration; a line is 1-based. Only names, kinds, paths and lines are printed: no
source text, literal or comment of the code read ever reaches the output. Every file read is
listed, with no declaration if it has none. A file whose syntax tree holds an ERROR or MISSING
node, or that is not UTF-8, is listed under `rejected` and contributes no declaration. The script
exits 0 once it has printed; any other exit means nothing it printed counts.

It imports no sibling script, so a run writes no bytecode beside it. The code index finds the
same files with its own copy of the skip rules below, which the tests hold equal to these.

A NOT CHECKED reason that cites uv holds only the first line uv printed. To see uv's whole
message, run this script from its own folder the way the code index does, with the language ids
comma-separated:

    uv run --locked --no-build --script ts_symbols.py --root <code root> --languages <ids>

Moving a pin: choose the newer release, at least 14 days old, and edit its version in the block
above; set `exclude-newer` to the day the pins were chosen; then run `uv lock --script
ts_symbols.py` in this folder, which rewrites `ts_symbols.py.lock` with the SHA-256 of every file
uv may install. Ship the script and its lock together: uv runs this script with `--locked`, so
while the two disagree every C#, Go and TypeScript symbol is reported NOT CHECKED. The suite holds
the lock's versions equal to the pins and runs each language's cases through the new grammar.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, NamedTuple

# The languages this script reads, by the id `--languages` uses, and their file suffixes.
LANGUAGES: dict[str, tuple[str, ...]] = {
    "csharp": (".cs",),
    "go": (".go",),
    "typescript": (".ts", ".tsx", ".mts", ".cts"),
}
# Every language's discovery skips dot-folders, dot-files and these folders.
SKIPPED_FOLDERS = frozenset({"node_modules", "__pycache__"})
# The folders and file-name endings one language's discovery skips besides: build output,
# generated code, vendored code and declaration-only files. Endings compare in lower case.
LANGUAGE_SKIPS: dict[str, tuple[frozenset[str], tuple[str, ...]]] = {
    "csharp": (frozenset({"bin", "obj"}), (".g.cs", ".designer.cs")),
    "go": (frozenset({"vendor"}), ()),
    "typescript": (frozenset({"build", "dist"}), (".d.ts", ".d.mts", ".d.cts")),
}
# The folders of a virtual environment, installed packages or a coverage report, and the file
# that marks a Python environment whatever its folder's name: no file there is the project's code.
ENVIRONMENT_FOLDERS = frozenset({"venv", "site-packages", "htmlcov"})
ENVIRONMENT_MARKER = "pyvenv.cfg"
UTF8_BOM = b"\xef\xbb\xbf"
DESCRIPTION = "Print the C#, Go and TypeScript declarations under a code root as JSON."


class Found(NamedTuple):
    """One declaration: its dotted spellings, its kind and the 1-based line of its name."""

    names: tuple[str, ...]
    kind: str
    line: int


Walker = Callable[[Any, str], list[Found]]


def text_of(node: Any) -> str:
    return bytes(node.text).decode("utf-8")


def line_of(node: Any) -> int:
    return int(node.start_point[0]) + 1


def spellings(*names: str | None) -> tuple[str, ...]:
    """The names given, without an empty one or a repeat, in order."""
    return tuple(dict.fromkeys(name for name in names if name))


def qualified(prefix: str, name: str) -> str | None:
    return f"{prefix}.{name}" if prefix else None


# --- C# ------------------------------------------------------------------------------------

CSHARP_TYPES = {
    "class_declaration": "class",
    "struct_declaration": "struct",
    "interface_declaration": "interface",
    "record_declaration": "record",
    "record_struct_declaration": "record",
    "enum_declaration": "enum",
    "delegate_declaration": "type",
}
CSHARP_MEMBERS = {
    "method_declaration": "method",
    "property_declaration": "property",
    "event_declaration": "field",
}
CSHARP_FIELDS = ("field_declaration", "event_field_declaration")
CSHARP_NO_MEMBERS = ("enum_declaration", "delegate_declaration")


def dotted_name(node: Any | None) -> str:
    """A namespace's name, `A.B` for `A . B`."""
    return "" if node is None else "".join(text_of(node).split())


def csharp_member_names(member: Any) -> Iterable[tuple[Any, str]]:
    """Each name a member declares, with its kind: a field list declares one per variable."""
    if member.type in CSHARP_MEMBERS:
        name = member.child_by_field_name("name")
        if name is not None and name.type == "identifier":
            yield name, CSHARP_MEMBERS[member.type]
        return
    modifiers = {
        text_of(child) for child in member.named_children if child.type == "modifier"
    }
    kind = "const" if "const" in modifiers else "field"
    for declaration in member.named_children:
        if declaration.type != "variable_declaration":
            continue
        for declarator in declaration.named_children:
            if declarator.type == "variable_declarator":
                name = declarator.child_by_field_name("name")
                if name is not None:
                    yield name, kind


def csharp(root: Any, _module: str) -> list[Found]:
    """Types as `Type` and `Namespace.Type`, nested types as `Outer.Inner`, and members as
    `Type.Member` and `Namespace.Type.Member`. A partial class's members join under its name in
    whichever file declares them."""
    found: list[Found] = []

    def declare_type(node: Any, namespace: str, outer: tuple[str, ...]) -> None:
        name = node.child_by_field_name("name")
        if name is None or name.type != "identifier":
            return
        path = ".".join((*outer, text_of(name)))
        found.append(
            Found(
                spellings(path, qualified(namespace, path)),
                CSHARP_TYPES[node.type],
                line_of(name),
            )
        )
        body = node.child_by_field_name("body")
        if body is None or node.type in CSHARP_NO_MEMBERS:
            return
        for member in body.named_children:
            if member.type in CSHARP_TYPES:
                declare_type(member, namespace, (*outer, text_of(name)))
            elif member.type in CSHARP_MEMBERS or member.type in CSHARP_FIELDS:
                for member_name, kind in csharp_member_names(member):
                    spelled = f"{path}.{text_of(member_name)}"
                    found.append(
                        Found(
                            spellings(spelled, qualified(namespace, spelled)),
                            kind,
                            line_of(member_name),
                        )
                    )

    def declare_in(container: Any, namespace: str) -> None:
        for child in container.named_children:
            if child.type == "file_scoped_namespace_declaration":
                # The declarations after `namespace A.B;` are its siblings, not its children.
                namespace = dotted_name(child.child_by_field_name("name"))
            elif child.type == "namespace_declaration":
                body = child.child_by_field_name("body")
                inner = dotted_name(child.child_by_field_name("name"))
                if body is not None:
                    declare_in(body, f"{namespace}.{inner}" if namespace else inner)
            elif child.type in CSHARP_TYPES:
                declare_type(child, namespace, ())

    declare_in(root, "")
    return found


# --- Go --------------------------------------------------------------------------------------

GO_TYPE_KINDS = {"struct_type": "struct", "interface_type": "interface"}


def receiver_type(method: Any) -> str | None:
    """The type a method's receiver names: `T` for `(t T)`, `(t *T)` and `(t *T[K])`."""
    receiver = method.child_by_field_name("receiver")
    if receiver is None:
        return None
    for parameter in receiver.named_children:
        if parameter.type != "parameter_declaration":
            continue
        node = parameter.child_by_field_name("type")
        while node is not None and node.type in ("pointer_type", "parenthesized_type"):
            node = node.named_children[0] if node.named_children else None
        if node is not None and node.type == "generic_type":
            node = node.child_by_field_name("type")
        if node is not None and node.type == "type_identifier":
            return text_of(node)
    return None


def go(root: Any, _module: str) -> list[Found]:
    """Functions as `Func` and `pkg.Func`, types as `Type` and `pkg.Type`, constants as `Name`
    and `pkg.Name`, and a method as `Type.Method` and `pkg.Type.Method`, in whichever file of
    the package it sits."""
    package = ""
    for child in root.named_children:
        if child.type == "package_clause":
            package = next(
                (
                    text_of(c)
                    for c in child.named_children
                    if c.type == "package_identifier"
                ),
                "",
            )
    found: list[Found] = []

    def add(name: Any, spelled: str, kind: str) -> None:
        found.append(
            Found(spellings(spelled, qualified(package, spelled)), kind, line_of(name))
        )

    for child in root.named_children:
        name = child.child_by_field_name("name")
        if child.type == "function_declaration" and name is not None:
            add(name, text_of(name), "function")
        elif child.type == "method_declaration" and name is not None:
            owner = receiver_type(child)
            if owner is not None:
                add(name, f"{owner}.{text_of(name)}", "method")
        elif child.type == "type_declaration":
            for spec in child.named_children:
                spec_name = spec.child_by_field_name("name")
                if spec.type in ("type_spec", "type_alias") and spec_name is not None:
                    shape = spec.child_by_field_name("type")
                    kind = GO_TYPE_KINDS.get(
                        "" if shape is None else shape.type, "type"
                    )
                    add(spec_name, text_of(spec_name), kind)
        elif child.type == "const_declaration":
            for spec in child.named_children:
                if spec.type == "const_spec":
                    for const_name in spec.children_by_field_name("name"):
                        add(const_name, text_of(const_name), "const")
    return found


# --- TypeScript ------------------------------------------------------------------------------

TS_NAMES = ("identifier", "type_identifier", "property_identifier")
TS_FUNCTION_VALUES = (
    "arrow_function",
    "function_expression",
    "function",
    "generator_function",
)
TS_CLASSES = ("class_declaration", "abstract_class_declaration")
TS_FUNCTIONS = ("function_declaration", "generator_function_declaration")
TS_TYPES = {
    "interface_declaration": "interface",
    "type_alias_declaration": "type",
    "enum_declaration": "enum",
}
TS_VARIABLES = ("lexical_declaration", "variable_declaration")
TS_METHODS = ("method_definition", "abstract_method_signature")
# A class declared with `declare` has signatures for methods; elsewhere a signature is an
# overload whose implementation follows, so it is read only there.
TS_AMBIENT_METHODS = (*TS_METHODS, "method_signature")


def ts_member(member: Any, ambient: bool) -> tuple[Any, str] | None:
    """A class member's name and kind: a method, an accessor as a property, a field holding a
    function as a method, any other field as a field. A constructor is not a member here."""
    name = member.child_by_field_name("name")
    if name is None or name.type not in TS_NAMES:
        return None
    if member.type in (TS_AMBIENT_METHODS if ambient else TS_METHODS):
        if text_of(name) == "constructor":
            return None
        accessor = any(child.type in ("get", "set") for child in member.children)
        return name, "property" if accessor else "method"
    if member.type == "public_field_definition":
        value = member.child_by_field_name("value")
        callable_ = value is not None and value.type in TS_FUNCTION_VALUES
        return name, "method" if callable_ else "field"
    return None


def typescript(root: Any, module: str) -> list[Found]:
    """Top-level declarations as `name` and `module.name`, class members as `Class.member` and
    `module.Class.member`, the module being the file name without its last extension. A constant
    holding an arrow function or a function expression is a function; a declaration made with
    `declare` counts as one made without it."""
    found: list[Found] = []

    def add(name: Any, spelled: str, kind: str) -> None:
        found.append(
            Found(spellings(spelled, f"{module}.{spelled}"), kind, line_of(name))
        )

    def declare(node: Any, ambient: bool = False) -> None:
        if node.type == "ambient_declaration":
            for inner in node.named_children:
                declare(inner, ambient=True)
            return
        name = node.child_by_field_name("name")
        if node.type in TS_CLASSES and name is not None:
            add(name, text_of(name), "class")
            body = node.child_by_field_name("body")
            for member in [] if body is None else list(body.named_children):
                named = ts_member(member, ambient)
                if named is not None:
                    add(named[0], f"{text_of(name)}.{text_of(named[0])}", named[1])
        elif name is not None and (
            node.type in TS_FUNCTIONS or (ambient and node.type == "function_signature")
        ):
            add(name, text_of(name), "function")
        elif node.type in TS_TYPES and name is not None:
            add(name, text_of(name), TS_TYPES[node.type])
        elif node.type in TS_VARIABLES:
            for declarator in node.named_children:
                variable = declarator.child_by_field_name("name")
                if declarator.type != "variable_declarator" or variable is None:
                    continue
                if variable.type != "identifier":
                    continue  # a destructuring pattern names no one declaration
                value = declarator.child_by_field_name("value")
                function = value is not None and value.type in TS_FUNCTION_VALUES
                add(variable, text_of(variable), "function" if function else "const")

    for child in root.named_children:
        if child.type == "export_statement":
            declaration = child.child_by_field_name("declaration")
            if declaration is not None:
                declare(declaration)
        else:
            declare(child)
    return found


WALKERS: dict[str, Walker] = {"csharp": csharp, "go": go, "typescript": typescript}


# --- files, parsers and the document ----------------------------------------------------------


def source_files(root: Path, language: str) -> list[Path]:
    """The files of `language` under `root`, sorted, as the code index finds them: by suffix as
    the file system compares names, past every skipped folder and file-name ending."""
    suffixes = {os.path.normcase(suffix) for suffix in LANGUAGES[language]}
    folders, endings = LANGUAGE_SKIPS[language]
    found: list[Path] = []
    marker = os.path.normcase(ENVIRONMENT_MARKER)
    for folder, subfolders, names in os.walk(root):
        if any(os.path.normcase(name) == marker for name in names):
            subfolders[:] = []
            continue
        subfolders[:] = [
            name
            for name in subfolders
            if not name.startswith(".")
            and name not in SKIPPED_FOLDERS
            and name not in folders
            and name not in ENVIRONMENT_FOLDERS
        ]
        for name in names:
            if name.startswith(".") or name in SKIPPED_FOLDERS:
                continue
            if name.lower().endswith(endings):
                continue
            if os.path.normcase(os.path.splitext(name)[1]) in suffixes:
                found.append(Path(folder, name))
    return sorted(found)


def load_parsers(languages: Sequence[str]) -> dict[str, Any]:
    """A parser for each suffix of `languages`. The packages are imported here, not at the top,
    so a failure to load them becomes the one line `main` prints."""
    import tree_sitter

    grammars: dict[str, Callable[[], Any]] = {}
    if "csharp" in languages:
        import tree_sitter_c_sharp

        grammars[".cs"] = tree_sitter_c_sharp.language
    if "go" in languages:
        import tree_sitter_go

        grammars[".go"] = tree_sitter_go.language
    if "typescript" in languages:
        import tree_sitter_typescript

        grammars[".ts"] = tree_sitter_typescript.language_typescript
        grammars[".tsx"] = tree_sitter_typescript.language_tsx
        # ES-module and CommonJS TypeScript files use the plain TypeScript grammar.
        grammars[".mts"] = tree_sitter_typescript.language_typescript
        grammars[".cts"] = tree_sitter_typescript.language_typescript
    return {
        suffix: tree_sitter.Parser(tree_sitter.Language(grammar()))
        for suffix, grammar in grammars.items()
    }


def read(path: Path, parser: Any, walker: Walker) -> list[Found] | None:
    """The declarations of one file, or None when the file is rejected: unreadable, not UTF-8,
    or parsed into a syntax tree that holds an ERROR or MISSING node."""
    try:
        data = path.read_bytes()
        data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if data.startswith(UTF8_BOM):
        data = data[len(UTF8_BOM) :]
    tree = parser.parse(data)
    if tree.root_node.has_error:
        return None
    return walker(tree.root_node, os.path.splitext(path.name)[0])


def document(
    root: Path, languages: Sequence[str], parsers: dict[str, Any]
) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for language in languages:
        for path in source_files(root, language):
            shown = path.relative_to(root).as_posix()
            suffix = os.path.normcase(path.suffix)
            found = read(path, parsers[suffix], WALKERS[language])
            if found is None:
                rejected.append({"path": shown, "language": language})
                continue
            files.append(
                {
                    "path": shown,
                    "language": language,
                    "declarations": [
                        {
                            "names": list(item.names),
                            "kind": item.kind,
                            "line": item.line,
                        }
                        for item in found
                    ],
                }
            )
    return {"languages": list(languages), "files": files, "rejected": rejected}


def language_list(value: str) -> list[str]:
    names = [name.strip() for name in value.split(",") if name.strip()]
    unknown = sorted(set(names) - set(LANGUAGES))
    if not names or unknown:
        raise argparse.ArgumentTypeError(
            f"expected one or more of {', '.join(LANGUAGES)}, comma-separated"
        )
    return [language for language in LANGUAGES if language in names]


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the
    last value silently, so a second --root would decide, unseen, which code is read."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} is given twice")
        setattr(namespace, self.dest, values)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument(
        "--root", type=Path, action=_Once, required=True, help="the code root to read"
    )
    parser.add_argument(
        "--languages",
        action=_Once,
        type=language_list,
        required=True,
        metavar="LANGUAGE[,LANGUAGE...]",
        help=f"the languages to read: {', '.join(LANGUAGES)}",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not root.is_dir():
        print(f"ts_symbols: code root not found: {args.root}", file=sys.stderr)
        return 2
    try:
        parsers = load_parsers(args.languages)
    except (
        Exception
    ) as error:  # any failure to import or load a grammar: one line, exit 1
        print(f"ts_symbols: the parsers did not load: {error!r}", file=sys.stderr)
        return 1
    result = document(root, args.languages, parsers)
    sys.stdout.write(
        json.dumps(result, ensure_ascii=True, separators=(",", ":")) + "\n"
    )
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
