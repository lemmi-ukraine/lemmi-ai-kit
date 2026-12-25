"""A test module that scans a whole surface of the repository carries `whole_surface`.

A targeted run picks test files by the paths an edit touched and adds `-m whole_surface` for
the tests that read by surface and not by name, so a scan with no marker is left out of it.
This check finds the scans that the modules' text shows, and fails on one without the marker.

A scan is read from the syntax tree, never from the words: a recursive walk (`rglob`, `walk`,
or a `glob` that goes below one folder) or a `git ls-files` that starts at a whole surface.
That is the repository root, `assets_root()`, `skills_root()`, and a folder below them that
holds many things of one kind; a path that names one skill, or one folder of the root other
than `plugins/` and `docs/`, is not.

A surface is followed to a plain name through assignment statements, `for` loops,
comprehensions, `copytree`, and the arguments and defaults of a function called by its plain
name. A name is looked up in the function, lambda, comprehension or class body that reads it,
then in each function around that, then in the module, and through `from ... import` in the
file of this folder it comes from: a function that a module takes from another file here is
read as if the module held it. A name that holds a surface once counts as one in its whole
function: give another folder a name of its own.

Nothing else is followed. Not seen, for example: a scan that starts at what a function or a
fixture returns, at a `parametrize` value, at what a method is given, at an attribute or a
dictionary's value, or at the root written another way, as with `.parent.parent`; one made by a
kit function; one that takes each skill from the manifest; and a second scan with no marker in
a module that already marks a test.
"""

import ast
from collections.abc import Iterable, Mapping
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
    "test_pack_template.py": "it walks the pack template, and only lists the assets' paths",
    "test_pinned_rulings.py": "each ruling names its files, none a whole surface",
    "test_registry_ids.py": "it compares skill folder names and reads no file",
    "test_skill_script_tests.py": "it runs the skills' tests and judges no file's text",
}

# A name, with the scope that binds it: a module, class, function, lambda or comprehension.
_Name = tuple[ast.AST, str]

_Comprehension = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
_Function = ast.FunctionDef | ast.AsyncFunctionDef
_Scope = _Function | ast.ClassDef | ast.Lambda | _Comprehension

# The nodes that carry a surface on, or scan one.
_Telling = (
    _Function | ast.Assign | ast.AnnAssign | ast.For | ast.comprehension | ast.Call
)


def _read_outside(scope: _Scope) -> list[ast.expr]:
    """The parts of a scope that are read in the scope around it."""
    match scope:
        case ast.ClassDef(decorator_list=decorators):
            return decorators
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            return [*scope.decorator_list, *_defaults(scope.args).values()]
        case ast.Lambda(args=arguments):
            return [*_defaults(arguments).values()]
        case _:
            return [scope.generators[0].iter]


def _defaults(arguments: ast.arguments) -> dict[str, ast.expr]:
    """Each argument that has a default, with it."""
    named = [*arguments.posonlyargs, *arguments.args]
    last = named[len(named) - len(arguments.defaults) :]
    return {
        argument.arg: default
        for argument, default in zip(
            [*last, *arguments.kwonlyargs],
            [*arguments.defaults, *arguments.kw_defaults],
            strict=True,
        )
        if default
    }


class _Names:
    """The names in a folder's Python files: the scope that reads each, and what binds it."""

    def __init__(self, folder: Path) -> None:
        self.trees = {
            path.stem: ast.parse(path.read_text(encoding="utf-8"))
            for path in sorted(folder.glob("*.py"))
        }
        self.scope: dict[ast.AST, ast.AST] = {}
        self.bound: set[_Name] = set()
        self.imported: dict[_Name, _Name] = {}
        self.functions: dict[_Name, _Function] = {}
        self.texts: dict[_Name, str] = {}
        self.of_a_file: set[_Name] = set()
        # The names of a module itself that hold a whole surface.
        self.held: set[_Name] = set()
        for tree in self.trees.values():
            self._place(tree, tree)
            self.of_a_file.add((tree, "__file__"))
        for node, scope in self.scope.items():
            self._bind(node, scope)

    def _place(self, node: ast.AST, scope: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            self.scope.setdefault(child, scope)
            if isinstance(child, _Scope):
                for part in _read_outside(child):
                    self.scope.setdefault(part, scope)
                    self._place(part, scope)
                self._place(child, child)
            else:
                self._place(child, scope)

    def _bind(self, node: ast.AST, scope: ast.AST) -> None:
        match node:
            case (
                ast.Name(id=name, ctx=ast.Store())
                | ast.arg(arg=name)
                | ast.ClassDef(name=name)
                | ast.alias(asname=str(name))
                | ast.alias(name=name)
            ):
                self.bound.add((scope, name))
            case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                self.bound.add((scope, name))
                self.functions[scope, name] = node
            case ast.ImportFrom(module=str(module), names=aliases) if (
                module in self.trees
            ):
                for alias in aliases:
                    self.imported[scope, alias.asname or alias.name] = (
                        self.trees[module],
                        alias.name,
                    )
            case (
                ast.Assign(targets=[ast.Name(id=name)], value=value)
                | ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value)
            ) if isinstance(scope, ast.Module):
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    self.texts[scope, name] = value.value
                if "__file__" in ast.unparse(value):
                    self.of_a_file.add((scope, name))
            case _:
                pass

    def home(self, name: ast.Name) -> _Name:
        """The name that `name` stands for, with the scope that binds it."""
        return self._home(self.scope[name], name.id)

    def _home(self, scope: ast.AST, name: str) -> _Name:
        while (scope, name) not in self.bound and scope in self.scope:
            scope = self.scope[scope]
            while isinstance(scope, ast.ClassDef):  # its names are not its methods'
                scope = self.scope[scope]
        origin = self.imported.get((scope, name))
        return self._home(*origin) if origin else (scope, name)

    def file_of(self, node: ast.AST) -> str:
        while node in self.scope:
            node = self.scope[node]
        return next(f"{stem}.py" for stem, tree in self.trees.items() if tree is node)


def _called(call: ast.Call) -> str:
    match call.func:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case _:
            return ""


class _Module:
    """One file, with the functions it calls from the others, and its names that hold a whole
    surface as far as the text tells."""

    def __init__(self, names: _Names, tree: ast.Module) -> None:
        self.names = names
        # Whether the file's code, not its texts, names the marker: on itself, a class, a test
        # or one case.
        self.is_marked = any(
            isinstance(node, ast.Attribute) and node.attr == "whole_surface"
            for node in ast.walk(tree)
        )
        self.nodes: dict[_Telling, None] = {}
        self._take(tree)
        self.imported: set[_Function] = set()
        self.held: set[_Name] = set()

    def _take(self, tree: ast.AST) -> None:
        self.nodes.update(
            (node, None) for node in ast.walk(tree) if isinstance(node, _Telling)
        )

    def _text(self, node: ast.expr) -> str | None:
        match node:
            case ast.Constant(value=str(text)):
                return text
            case ast.Name():
                return self.names.texts.get(self.names.home(node))
            case _:
                return None

    def _reaches(self, node: ast.expr) -> bool:
        """Whether `node` is a whole surface, or holds one."""
        match node:
            case ast.Name():
                home = self.names.home(node)
                return home in self.held or home in self.names.held
            case ast.Call(func=func, args=args):
                called = _called(node)
                if called in _ROOT_CALLS:
                    return True
                if called in _PASSES:
                    return any(self._reaches(arg) for arg in args)
                return (
                    called in ("iterdir", "resolve")
                    and isinstance(func, ast.Attribute)
                    and self._reaches(func.value)
                )
            case ast.Subscript(
                value=ast.Attribute(value=base, attr="parents"),
                slice=ast.Constant(value=1),
            ):
                # From a file in `tests/`, the repository root.
                return any(
                    isinstance(name, ast.Name)
                    and self.names.home(name) in self.names.of_a_file
                    for name in ast.walk(base)
                )
            case ast.BinOp(left=left, op=ast.Div(), right=right):
                below = self._text(right)
                return self._reaches(left) and (
                    below is None or set(below.split("/")) <= _MANY
                )
            case ast.Tuple(elts=parts) | ast.List(elts=parts) | ast.Set(elts=parts):
                return any(self._reaches(part) for part in parts)
            case ast.IfExp(body=first, orelse=second):
                return self._reaches(first) or self._reaches(second)
            case (
                ast.Starred(value=inner)
                | ast.GeneratorExp(elt=inner)
                | ast.ListComp(elt=inner)
                | ast.SetComp(elt=inner)
            ):
                return self._reaches(inner)
            case _:
                return False

    def _hold(self, targets: Iterable[ast.expr]) -> None:
        for target in targets:
            if isinstance(target, ast.Name):
                home = self.names.home(target)
                of_a_module = isinstance(home[0], ast.Module)
                (self.names.held if of_a_module else self.held).add(home)

    def follow(self) -> bool:
        """Carry each surface one step on; whether that reached a new name or function."""
        known = len(self.held), len(self.names.held), len(self.nodes)
        for node in list(self.nodes):
            match node:
                case ast.Assign(targets=targets, value=value):
                    if self._reaches(value):
                        self._hold(targets)
                case ast.AnnAssign(target=target, value=ast.expr() as value):
                    if self._reaches(value):
                        self._hold([target])
                case (
                    ast.For(target=target, iter=source)
                    | ast.comprehension(target=target, iter=source)
                ):
                    if self._reaches(source):
                        self._hold([target])
                case (
                    ast.FunctionDef(args=arguments)
                    | ast.AsyncFunctionDef(args=arguments)
                ):
                    if node not in self.imported:
                        self._give(node, _defaults(arguments).items())
                case ast.Call(args=[source, target, *_]) if _called(node) == "copytree":
                    if self._reaches(source):
                        self._hold([target])
                case ast.Call(func=ast.Name() as name):
                    if function := self.names.functions.get(self.names.home(name)):
                        self._follow_call(node, function)
                case _:
                    pass
        return known != (len(self.held), len(self.names.held), len(self.nodes))

    def _follow_call(self, call: ast.Call, function: _Function) -> None:
        if function not in self.nodes:
            self.imported.add(function)
            self._take(function)
        arguments = function.args
        names = [a.arg for a in [*arguments.posonlyargs, *arguments.args]]
        if arguments.vararg:
            names += [arguments.vararg.arg] * len(call.args)
        given = [
            *zip(names, call.args, strict=False),
            *((k.arg, k.value) for k in call.keywords if k.arg),
        ]
        left = _defaults(arguments)
        for name, _ in given:
            left.pop(name, None)
        self._give(function, [*given, *left.items()])

    def _give(self, function: _Function, given: Iterable[tuple[str, ast.expr]]) -> None:
        self.held.update(
            (function, name) for name, value in given if self._reaches(value)
        )

    def _is_scan(self, call: ast.Call) -> bool:
        words = [*call.args]
        for arg in call.args:
            if isinstance(arg, ast.List | ast.Tuple):
                words.extend(arg.elts)
        if any(self._text(word) == "ls-files" for word in words):
            places = [*call.args, *(k.value for k in call.keywords if k.arg == "cwd")]
            return any(self._reaches(place) for place in places)
        match call.func:
            case ast.Attribute(value=ast.Name(id="os"), attr="walk") if call.args:
                return self._reaches(call.args[0])
            case ast.Attribute(value=start, attr="rglob" | "walk"):
                return self._reaches(start)
            case ast.Attribute(value=start, attr="glob") if call.args:
                pattern = self._text(call.args[0])
                below = pattern is None or "/" in pattern or "**" in pattern
                return below and self._reaches(start)
            case _:
                return False

    def scans(self) -> list[str]:
        return [
            f"{self.names.file_of(node)} line {node.lineno}: {ast.unparse(node)[:90]}"
            for node in self.nodes
            if isinstance(node, ast.Call) and self._is_scan(node)
        ]


def _read(folder: Path) -> dict[str, _Module]:
    """The test modules of `folder`, read together with its other Python files."""
    names = _Names(folder)
    files = {f"{stem}.py": _Module(names, tree) for stem, tree in names.trees.items()}
    while any([module.follow() for module in files.values()]):
        pass
    return {name: file for name, file in files.items() if name.startswith("test_")}


def _judge(
    modules: Mapping[str, _Module], excused: Mapping[str, str]
) -> tuple[dict[str, list[str]], list[str]]:
    """The scans of each module that lacks a marker, but for the excused ones, and the entries
    of `excused` that name no module with a scan and no marker. Prints what was read."""
    scanning = {name: found for name, m in modules.items() if (found := m.scans())}
    unmarked = {n: f for n, f in scanning.items() if not modules[n].is_marked}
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

# A file that the planted modules import from. It is no test module, so it is not judged.
_SUPPORT = (
    _ROOT
    + """
def files(folder):
    skills = folder / "skills"
    return skills.rglob("*.py")

def files_of_all(folder=_ROOT):
    return files(folder)
"""
)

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
    "test_through_a_set.py": """
roots = {*{skills_root(p) for p in PACKS}}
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
    "test_of_many_roots.py": _ROOT
    + """
def files(suffix, *roots):
    return [p for root in roots for p in root.rglob(suffix)]

def test_all(tmp_path):
    assert files("*.py", tmp_path, _ROOT / "plugins")
""",
    "test_of_an_import.py": """
from support import _ROOT as root, files as listed

def test_all():
    assert listed(root / "plugins")
""",
    "test_of_an_import_alone.py": """
from support import files_of_all

def test_all():
    assert files_of_all()
""",
    "test_beside_a_comprehension.py": _ROOT
    + """
root = _ROOT / "plugins"

def test_all():
    assert [root.name for root in root.rglob("*")]
    assert sorted(ONE, key=lambda root: root.name)
""",
    "test_after_a_comprehension.py": _ROOT
    + """
root = _ROOT / "plugins"

def test_all():
    names = [root.name for root in ONE]
    assert root.rglob("*")
""",
    "test_after_a_lambda.py": _ROOT
    + """
root = _ROOT / "plugins"

def test_all():
    names = sorted(ONE, key=lambda root: root.name)
    assert root.rglob("*")
""",
    "test_in_a_decorator.py": _ROOT
    + """
root = _ROOT / "plugins"

@pytest.mark.parametrize("path", root.rglob("*"))
def test_all(path, root):
    assert path
""",
    "test_in_a_default.py": _ROOT
    + """
root = _ROOT / "plugins"

def files(root=root):
    return root.rglob("*")
""",
    "test_in_a_nested_function.py": _ROOT
    + """
def test_all():
    root = _ROOT / "plugins"

    def files():
        return root.rglob("*")

    assert files()
""",
    "test_in_a_method.py": _ROOT
    + """
root = _ROOT / "plugins"

class TestAll:
    root = "a name of the class, which its methods do not read"

    def test_all(self):
        assert root.rglob("*")
""",
}

# Walks and listings that start at no whole surface.
_NO_SCANS = (
    _ROOT
    + """
from support import files as listed, files_of_all

_ONE = "demo"
for folder in (_ROOT / "plugins").iterdir():
    assert folder.name

def files(folder):
    def below():
        return folder.rglob("*")

    return [*folder.rglob("*"), *below()]

def test_scratch(tmp_path):
    files(tmp_path)
    listed(tmp_path)
    files_of_all(tmp_path)
    git(tmp_path, "ls-files")
    ast.walk(ast.parse("git ls-files"))
    (_ROOT / "tests").rglob("*")
    (_ROOT / "plugins" / "core" / "hooks").glob("*.py")

one = _ROOT / "plugins" / "core" / "skills" / _ONE

class TestOne:
    one = _ROOT / "plugins"

    def test_one(self):
        one.rglob("*")
"""
)


def test_a_planted_scan_without_the_marker_is_reported(tmp_path: Path) -> None:
    for name, source in _UNMARKED_SCANS.items():
        (tmp_path / name).write_text(source, encoding="utf-8")
    (tmp_path / "support.py").write_text(_SUPPORT, encoding="utf-8")
    missing, stale = _judge(_read(tmp_path), {})
    assert sorted(missing) == sorted(_UNMARKED_SCANS)
    assert stale == []


def test_a_marked_scan_and_a_narrow_walk_are_not_reported(tmp_path: Path) -> None:
    # The narrow module gives a scratch folder to the function that this scan gives a surface.
    scan = _UNMARKED_SCANS["test_of_an_import.py"]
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
    (tmp_path / "support.py").write_text(_SUPPORT, encoding="utf-8")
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
