"""Every test module that scans a whole surface of the repository carries `whole_surface`.

A targeted run picks test files by the paths an edit touched and adds `-m whole_surface` for
the tests that read by surface and not by name, so a scan with no marker is left out of it.

A scan is read from a module's syntax tree, never from its words: a recursive walk (`rglob`,
`walk`, or a `glob` that goes below one folder) or a `git ls-files` that starts at a whole
surface. That is the repository root, `assets_root()`, `skills_root()`, and a folder below them
that holds many things of one kind; a path that names one skill, or one folder of the root
other than `plugins/` and `docs/`, is not. A surface is followed to a plain name through
assignments, loops, `copytree`, and the arguments and defaults of a module's own functions. As
in Python, a function's own name hides the module's. A name that holds a surface once counts as
one in its whole function: give another folder a name of its own.

A scan with any other start is not seen: one at what a function or a fixture returns, at what a
method is given, at an attribute or a dictionary's value, or at the root written another way, as
with `.parent.parent`. Nor is a scan made by a kit function, one that takes each skill from the
manifest, one in a helper module under `tests/`, or a second scan with no marker in a module
that already marks a test.
"""

import ast
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

import pytest

from lemmi_ai_kit.manifest import PACKS

pytestmark = pytest.mark.whole_surface

_TESTS = Path(__file__).resolve().parent

# A path stays a whole surface below these folders: each holds many things of one kind.
_MANY: frozenset[str] = frozenset(
    {"plugins", "docs", "skills", "src", "hooks", "templates", "ai", *PACKS}
)
_ROOT_CALLS = frozenset({"assets_root", "skills_root", "repository_root"})
# Calls whose result is still what they were given.
_PASSES = frozenset({"list", "set", "sorted", "str", "tuple"})

# A module with a scan that needs no marker, and why. An entry that no longer applies fails.
_NEEDS_NO_MARKER: dict[str, str] = {
    "test_check_pushed.py": "git lists the hooks' folder, for the file modes",
    "test_cli.py": "it walks the pack template, a root the text does not spell out",
    "test_issue_forms.py": "git lists one folder, the issue forms",
    "test_pack_template.py": "it walks the pack template, as test_cli does",
    "test_pinned_rulings.py": "each ruling names its files, none a whole surface",
    "test_registry_ids.py": "it compares skill folder names and reads no file",
    "test_skill_script_tests.py": "it runs the skills' tests and judges no file's text",
}


def _scoped(node: ast.AST, scope: str = "") -> Iterator[tuple[str, ast.AST]]:
    """Every node below `node` with the function that holds it; `""` is the module."""
    for child in ast.iter_child_nodes(node):
        inner = child.name if isinstance(child, ast.FunctionDef) else scope
        yield inner, child
        yield from _scoped(child, inner)


def _called(call: ast.Call) -> str:
    match call.func:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case _:
            return ""


def _assigned(node: ast.AST) -> tuple[list[ast.expr], ast.expr] | None:
    """What an assignment writes to, and the value it gives."""
    match node:
        case ast.Assign(targets=targets, value=value):
            return targets, value
        case ast.AnnAssign(target=target, value=ast.expr() as value):
            return [target], value
        case _:
            return None


class _Module:
    """One test module, and its names that hold a whole surface as far as its text tells."""

    def __init__(self, source: str) -> None:
        self.tree = ast.parse(source)
        self.nodes = list(_scoped(self.tree))
        self.functions = {
            node.name: node
            for node in ast.walk(self.tree)
            if isinstance(node, ast.FunctionDef)
        }
        self.texts: dict[str, str] = {}
        self.of_this_file = {"__file__"}
        for node in self.tree.body:
            match _assigned(node):
                case ([ast.Name(id=name)], value):
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        self.texts[name] = value.value
                    if "__file__" in ast.unparse(value):
                        self.of_this_file.add(name)
                case _:
                    pass
        # The names each function binds itself, its parameters included.
        self.own: set[tuple[str, str]] = set()
        for scope, node in self.nodes:
            match node:
                case ast.Name(id=name, ctx=ast.Store()) | ast.arg(arg=name):
                    self.own.add((scope, name))
                case _:
                    pass
        self.held: set[tuple[str, str]] = set()
        self._follow()

    def _text(self, node: ast.expr) -> str | None:
        match node:
            case ast.Constant(value=str(text)):
                return text
            case ast.Name(id=name):
                return self.texts.get(name)
            case _:
                return None

    def _reaches(self, node: ast.expr, scope: str) -> bool:
        """Whether `node` is a whole surface, or holds one."""
        match node:
            case ast.Name(id=name):
                home = scope if (scope, name) in self.own else ""
                return (home, name) in self.held
            case ast.Call(func=func, args=args):
                called = _called(node)
                if called in _ROOT_CALLS:
                    return True
                if called in _PASSES:
                    return any(self._reaches(arg, scope) for arg in args)
                return (
                    called in ("iterdir", "resolve")
                    and isinstance(func, ast.Attribute)
                    and self._reaches(func.value, scope)
                )
            case ast.Subscript(
                value=ast.Attribute(value=base, attr="parents"),
                slice=ast.Constant(value=1),
            ):
                # From a module in `tests/`, the repository root.
                return any(
                    isinstance(name, ast.Name) and name.id in self.of_this_file
                    for name in ast.walk(base)
                )
            case ast.BinOp(left=left, op=ast.Div(), right=right):
                below = self._text(right)
                return self._reaches(left, scope) and (
                    below is None or set(below.split("/")) <= _MANY
                )
            case ast.Tuple(elts=parts) | ast.List(elts=parts):
                return any(self._reaches(part, scope) for part in parts)
            case ast.IfExp(body=first, orelse=second):
                return self._reaches(first, scope) or self._reaches(second, scope)
            case (
                ast.Starred(value=inner)
                | ast.GeneratorExp(elt=inner)
                | ast.ListComp(elt=inner)
            ):
                return self._reaches(inner, scope)
            case _:
                return False

    def _hold(self, scope: str, targets: Sequence[ast.expr]) -> None:
        self.held.update((scope, t.id) for t in targets if isinstance(t, ast.Name))

    def _follow(self) -> None:
        """Carry each surface to the names it is given, until no name is added."""
        known = -1
        while known != len(self.held):
            known = len(self.held)
            for scope, node in self.nodes:
                if (given := _assigned(node)) and self._reaches(given[1], scope):
                    self._hold(scope, given[0])
                match node:
                    case (
                        ast.For(target=target, iter=source)
                        | ast.comprehension(target=target, iter=source)
                    ):
                        if self._reaches(source, scope):
                            self._hold(scope, [target])
                    case ast.FunctionDef(name=name, args=arguments):
                        named = [*arguments.posonlyargs, *arguments.args]
                        with_default = named[len(named) - len(arguments.defaults) :]
                        for argument, default in zip(
                            [*with_default, *arguments.kwonlyargs],
                            [*arguments.defaults, *arguments.kw_defaults],
                            strict=True,
                        ):
                            if default and self._reaches(default, ""):
                                self.held.add((name, argument.arg))
                    case ast.Call():
                        self._follow_call(node, scope)
                    case _:
                        pass

    def _follow_call(self, call: ast.Call, scope: str) -> None:
        called = _called(call)
        if called == "copytree" and call.args and self._reaches(call.args[0], scope):
            self._hold(scope, call.args[1:2])
        if function := self.functions.get(called):
            names = [a.arg for a in [*function.args.posonlyargs, *function.args.args]]
            given = [
                *zip(names, call.args, strict=False),
                *((k.arg, k.value) for k in call.keywords if k.arg),
            ]
            self.held.update(
                (called, name) for name, value in given if self._reaches(value, scope)
            )

    def _is_scan(self, call: ast.Call, scope: str) -> bool:
        words = [*call.args]
        for arg in call.args:
            if isinstance(arg, ast.List | ast.Tuple):
                words.extend(arg.elts)
        if any(self._text(word) == "ls-files" for word in words):
            places = [*call.args, *(k.value for k in call.keywords if k.arg == "cwd")]
            return any(self._reaches(place, scope) for place in places)
        match call.func:
            case ast.Attribute(value=ast.Name(id="os"), attr="walk") if call.args:
                return self._reaches(call.args[0], scope)
            case ast.Attribute(value=start, attr="rglob" | "walk"):
                return self._reaches(start, scope)
            case ast.Attribute(value=start, attr="glob") if call.args:
                pattern = self._text(call.args[0])
                below = pattern is None or "/" in pattern or "**" in pattern
                return below and self._reaches(start, scope)
            case _:
                return False

    def scans(self) -> list[str]:
        return [
            f"line {node.lineno}: {ast.unparse(node)[:90]}"
            for scope, node in self.nodes
            if isinstance(node, ast.Call) and self._is_scan(node, scope)
        ]

    def is_marked(self) -> bool:
        """Whether the module's code, not its texts, names the marker: on itself, a class, a
        test or one case."""
        return any(
            isinstance(node, ast.Attribute) and node.attr == "whole_surface"
            for _, node in self.nodes
        )


def _read(folder: Path) -> dict[str, _Module]:
    return {
        path.name: _Module(path.read_text(encoding="utf-8"))
        for path in sorted(folder.glob("test_*.py"))
    }


def _judge(
    modules: Mapping[str, _Module], excused: Mapping[str, str]
) -> tuple[dict[str, list[str]], list[str]]:
    """The scans of each module that lacks a marker, but for the excused ones, and the entries
    of `excused` that name no module with a scan and no marker. Prints what was read."""
    scanning = {name: found for name, m in modules.items() if (found := m.scans())}
    unmarked = {n: f for n, f in scanning.items() if not modules[n].is_marked()}
    print(
        f"test modules read: {len(modules)}; with a scan of a whole surface: "
        f"{len(scanning)}, {len(unmarked)} of them without the marker"
    )
    return (
        {name: found for name, found in unmarked.items() if name not in excused},
        sorted(set(excused) - set(unmarked)),
    )


def test_every_module_that_scans_a_whole_surface_is_marked() -> None:
    modules = _read(_TESTS)
    # A second count of the same files: a test module in a folder below would be left unread.
    below = {
        path.name
        for path in _TESTS.rglob("test_*.py")
        if "fixtures" not in path.relative_to(_TESTS).parts
    }
    assert set(modules) == below, sorted(set(modules) ^ below)
    # A scan this reading must keep seeing: without it an empty answer could mean blindness.
    assert modules["test_assets.py"].scans()
    missing, stale = _judge(modules, _NEEDS_NO_MARKER)
    assert not missing, (
        "a scan of a whole surface without `pytest.mark.whole_surface` (mark it, or say in "
        "_NEEDS_NO_MARKER why it needs none):\n"
        + "\n".join(f"{name}: {found}" for name, found in missing.items())
    )
    assert not stale, f"take out of _NEEDS_NO_MARKER, no longer true: {stale}"


_ROOT = "_ROOT = Path(__file__).resolve().parents[1]\n"

# One module per way a scan is written, each with no marker.
_UNMARKED_SCANS: dict[str, str] = {
    "test_through_names.py": """
def files(roots=None):
    scanned = (assets_root(), *(skills_root(p) for p in PACKS)) if roots is None else roots
    return [p for root in scanned for p in root.rglob("*")]
""",
    "test_through_a_spread.py": """
roots = [*(skills_root(p) for p in PACKS)]
found = [p for root in roots for p in root.rglob("*")]
""",
    "test_through_a_call.py": _ROOT
    + """
packs = sorted((_ROOT / "plugins").iterdir())
found = [p for pack in packs for p in pack.rglob("*")]
""",
    "test_through_a_list.py": """
roots = [skills_root(p) for p in PACKS]
found = [p for root in roots for p in root.rglob("*")]
""",
    "test_through_a_helper.py": _ROOT
    + """
def files(folder):
    return folder.rglob("*.py")

def test_all():
    assert files(_ROOT / "plugins")
""",
    "test_by_keyword.py": _ROOT
    + """
def files(*, folder):
    return folder.rglob("*.py")

def test_all():
    assert files(folder=_ROOT / "plugins")
""",
    "test_keyword_default.py": _ROOT
    + """
def files(*, folder=_ROOT):
    return folder.rglob("*.py")
""",
    "test_annotated.py": """
_HERE: Path = Path(__file__)
_BASE: Path = _HERE.resolve().parents[1]
found = list(_BASE.rglob("*.py"))
""",
    "test_os_walk.py": _ROOT + 'walked = list(os.walk(_ROOT / "docs"))\n',
    "test_glob_below.py": _ROOT
    + """
def files(root=_ROOT):
    return root.glob("plugins/*/skills/*/SKILL.md")
""",
    "test_git_lists.py": '"""Not marked `pytest.mark.whole_surface`."""\n'
    + _ROOT
    + 'listed = subprocess.run(["git", "ls-files", "-z"], cwd=_ROOT)\n',
    "test_of_a_copy.py": _ROOT
    + """
def test_copy(tmp_path):
    for pack in (_ROOT / "plugins").iterdir():
        copied = tmp_path / "copy"
        shutil.copytree(pack, copied)
        assert (copied / "skills").rglob("*.md")
""",
}

# Walks and listings that start at no whole surface.
_NO_SCANS = (
    _ROOT
    + """
_ONE = "demo"
names = [folder.name for folder in (_ROOT / "plugins").iterdir()]

def files(folder):
    return folder.rglob("*")

def test_scratch(tmp_path):
    files(tmp_path)
    git(tmp_path, "ls-files")
    ast.walk(ast.parse("git ls-files"))
    (_ROOT / "plugins" / "core" / "skills" / _ONE).rglob("*")
    (_ROOT / "tests").rglob("*")
    (_ROOT / "plugins" / "core" / "hooks").glob("*.py")
"""
)


def test_a_planted_scan_without_the_marker_is_reported(tmp_path: Path) -> None:
    for name, source in _UNMARKED_SCANS.items():
        (tmp_path / name).write_text(source, encoding="utf-8")
    missing, stale = _judge(_read(tmp_path), {})
    assert sorted(missing) == sorted(_UNMARKED_SCANS)
    assert stale == []


def test_a_marked_scan_and_a_narrow_walk_are_not_reported(tmp_path: Path) -> None:
    scan = _UNMARKED_SCANS["test_os_walk.py"]
    marked = {
        "module": "pytestmark = pytest.mark.whole_surface\n",
        "one_test": "@pytest.mark.whole_surface\ndef test_one():\n    pass\n",
        "one_method": """
class TestAll:
    @pytest.mark.whole_surface
    def test_one(self):
        pass
""",
    }
    for name, mark in marked.items():
        (tmp_path / f"test_{name}.py").write_text(scan + mark, encoding="utf-8")
    (tmp_path / "test_narrow.py").write_text(_NO_SCANS, encoding="utf-8")
    assert _judge(_read(tmp_path), {}) == ({}, [])


def test_an_excuse_that_no_longer_applies_is_reported(tmp_path: Path) -> None:
    scan = _UNMARKED_SCANS["test_os_walk.py"]
    marked = "pytestmark = pytest.mark.whole_surface\n" + scan
    (tmp_path / "test_still_needed.py").write_text(scan, encoding="utf-8")
    (tmp_path / "test_now_marked.py").write_text(marked, encoding="utf-8")
    (tmp_path / "test_now_narrow.py").write_text(_NO_SCANS, encoding="utf-8")
    names = ("still_needed", "now_marked", "now_narrow", "gone")
    excused = {f"test_{name}.py": "a reason" for name in names}
    assert _judge(_read(tmp_path), excused) == (
        {},
        ["test_gone.py", "test_now_marked.py", "test_now_narrow.py"],
    )
