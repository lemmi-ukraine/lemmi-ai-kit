"""The readers every multi-service check shares, and the helpers the other new test files import.

`spec-check`, `brief-check` and `service-index` all start from one parse of each input:
`mermaid.py` reads design 4.3's Mermaid subset, `workspace.py` finds the one team map, and
`spec_tables.py` reads the fixed-heading tables. Their cases live here, beside two helpers
the other new test files import rather than copy:

- `copy_three_service` is B0, the copy of `tests/fixtures/three-service/` every automated
  case starts from: the fixture stores its spec under `specs-src/`, because this checkout
  ignores every folder named `.specs/`, so the copier moves it into place and asserts it
  arrived before any case plants anything.
- `non_standard_imports` holds a module to the standard library (NFR-07): every imported
  top-level name outside `sys.stdlib_module_names` and an allowed set, with the count of
  imports read, so a module that reads none cannot pass as clean.
"""

from __future__ import annotations

import ast
import difflib
import os
import shutil
import stat
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import pytest

from lemmi_ai_kit import mermaid, scaffold, spec_tables, workspace
from lemmi_ai_kit.manifest import load_manifest

REPO_ROOT = Path(__file__).resolve().parents[1]
THREE_SERVICE = REPO_ROOT / "tests" / "fixtures" / "three-service"
SLUG = "order-events-v2"
# The child repositories B0 initialises: three the change touches, and payments, which it does not.
CHILDREN = ("orders", "billing", "shipping", "payments")
# FF-7's four briefs.
BRIEFS = ("S1-contract-first.md", "S2-orders.md", "S3-billing.md", "S4-shipping.md")
TEAM_MAP_BEGIN = (
    "<!-- lemmi-ai-kit:begin team-map (service-index writes this block and keeps every "
    "value the team wrote) -->"
)
TEAM_MAP_END = "<!-- lemmi-ai-kit:end team-map -->"


# --- helpers the other new test files import -------------------------------------------------


def git_init(folder: Path) -> None:
    """`git init` in `folder`; fail loudly if git cannot."""
    done = subprocess.run(
        ["git", "init", "-q", str(folder)], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, f"git init {folder.name}: {done.stderr}"


def copy_three_service(tmp_path: Path) -> Path:
    """B0: the three-service fixture copied to `tmp_path/ws`, ready for one case's plant.

    The spec moves from `specs-src/<slug>/` to `<ws>/.specs/<slug>/`, and `git init` runs in
    the workspace and in orders, billing, shipping and payments. Before any plant it asserts
    that `design.md`, `tasks.md` and FF-7's four briefs exist, so a move that silently lost
    the spec fails here instead of turning every later case into a run over nothing.
    """
    ws = tmp_path / "ws"
    shutil.copytree(THREE_SERVICE, ws)
    spec = ws / ".specs" / SLUG
    spec.parent.mkdir()
    shutil.move(ws / "specs-src" / SLUG, spec)
    if not any((ws / "specs-src").iterdir()):
        (ws / "specs-src").rmdir()
    git_init(ws)
    for child in CHILDREN:
        git_init(ws / child)
    expected = ["design.md", "tasks.md", *(f"briefs/{name}" for name in BRIEFS)]
    missing = [name for name in expected if not (spec / name).is_file()]
    assert not missing, f"B0 lost {missing} from {spec}"
    return ws


def spec_of(ws: Path) -> Path:
    """`<spec>` of a B0 copy in the parent layout."""
    return ws / ".specs" / SLUG


def _remove_tree(path: Path) -> None:
    """`shutil.rmtree` that also removes git's read-only files on Windows."""

    def make_writable(
        function: Callable[[str], object], target: str, _info: object
    ) -> None:
        os.chmod(target, stat.S_IWRITE)
        function(target)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=make_writable)
    else:
        shutil.rmtree(path, onerror=make_writable)


def to_specs_layout(ws: Path) -> Path:
    """F7c: turn a B0 copy into the specs layout and return the spec folder.

    `<ws>` stops being a repository and loses its `AGENTS.md`; a new child repository
    `specs/` holds both blocks, with the Spec location line naming it, and the spec moves to
    `specs/.specs/<slug>/`.
    """
    _remove_tree(ws / ".git")
    specs = ws / "specs"
    specs.mkdir()
    git_init(specs)
    text = (ws / "AGENTS.md").read_text(encoding="utf-8")
    parent_line = "Spec location: the workspace folder, `.specs/`"
    assert parent_line in text, "the fixture's Spec location line moved"
    specs_line = "Spec location: the specs repository `specs`, `specs/.specs/`"
    (specs / "AGENTS.md").write_text(
        text.replace(parent_line, specs_line), encoding="utf-8", newline="\n"
    )
    (ws / "AGENTS.md").unlink()
    (specs / ".specs").mkdir()
    shutil.move(ws / ".specs" / SLUG, specs / ".specs" / SLUG)
    (ws / ".specs").rmdir()
    return specs / ".specs" / SLUG


@dataclass(frozen=True)
class ImportedName:
    """One import statement's module, by its top-level name, and the line it is on."""

    name: str
    line: int


def imported_names(source: str) -> tuple[ImportedName, ...]:
    """Every module `source` imports, anywhere in it, by top-level name and in line order.

    `import a.b` and `from a.b import c` both give `a`. A relative import gives its dots and
    its module (`from . import x` gives `.`), which no standard-library name matches, so a
    caller allows one only by naming it. A dynamic `importlib.import_module` is not seen.
    """
    found: list[ImportedName] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend(
                ImportedName(alias.name.split(".")[0], node.lineno)
                for alias in node.names
            )
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            name = "." * node.level + module if node.level else module.split(".")[0]
            found.append(ImportedName(name, node.lineno))
    return tuple(sorted(found, key=lambda imported: (imported.line, imported.name)))


def non_standard_imports(
    source: str, allowed: Iterable[str] = ("lemmi_ai_kit",)
) -> tuple[tuple[ImportedName, ...], int]:
    """The imports of `source` outside the standard library and `allowed`, and how many it has.

    The check behind NFR-07: a kit module imports the standard library and `lemmi_ai_kit`
    only. The count is the caller's guard, because a source whose imports were never read
    has no outsiders either.
    """
    names = imported_names(source)
    permitted = set(sys.stdlib_module_names) | set(allowed)
    return tuple(imported for imported in names if imported.name not in permitted), len(
        names
    )


# --- mermaid.py: design 4.3's subset ----------------------------------------------------------

# A plant document holds one block: its fence opens on line 3, so the block's first line is 4.
PLANT = Path("plant.md")
FIRST_BLOCK_LINE = 4


def _block(lines: list[str]) -> spec_tables.Fence:
    """The one Mermaid fence of a plant document holding `lines`."""
    text = "\n".join(["# Plant", "", "```mermaid", *lines, "```", ""])
    fences = spec_tables.fences(spec_tables.parse_document(PLANT, text))
    assert len(fences) == 1 and fences[0].info == "mermaid"
    return fences[0]


# TC-145's solid edge, which TC-149's whitespace forms must also give.
EDGE_C1 = ("orders", "billing", True, "C1")


def _edges(chart: mermaid.Flowchart) -> list[tuple[str, str, bool, str]]:
    return [
        (edge.source, edge.target, edge.solid, edge.contract_id) for edge in chart.edges
    ]


NODE_ORDERS = ("orders", "orders")
NODE_BILLING = ("billing", "billing")


@pytest.mark.parametrize(
    ("lines", "nodes", "edges"),
    [
        (["flowchart LR"], [], []),
        (["graph TD"], [], []),
        (["flowchart LR", "orders"], [NODE_ORDERS], []),
        (["flowchart LR", "o[orders]"], [("o", "orders")], []),
        (
            ["flowchart LR", "orders -->|C1 v2| billing"],
            [NODE_ORDERS, NODE_BILLING],
            [EDGE_C1],
        ),
        (
            ["flowchart LR", "billing -.->|C2 v1| shipping"],
            [NODE_BILLING, ("shipping", "shipping")],
            [("billing", "shipping", False, "C2")],
        ),
        (["flowchart LR", "subgraph wave1", "orders", "end"], [NODE_ORDERS], []),
        (["flowchart LR", "classDef hot fill:#f96"], [], []),
        (["flowchart LR", "class orders hot"], [], []),
        (["flowchart LR", "style orders fill:#f96"], [], []),
        (["flowchart LR", "linkStyle 0 stroke:#f00"], [], []),
        (["flowchart LR", "%% note"], [], []),
    ],
    ids=[
        "flowchart-LR",
        "graph-TD",
        "node",
        "node-text",
        "solid-edge",
        "dotted-edge",
        "subgraph-end",
        "classDef",
        "class",
        "style",
        "linkStyle",
        "comment",
    ],
)
def test_the_flowchart_reader_accepts_each_form_of_the_subset(
    lines: list[str],
    nodes: list[tuple[str, str]],
    edges: list[tuple[str, str, bool, str]],
) -> None:
    """multi-service-specs#TC-145"""
    chart = mermaid.read_flowchart(_block(lines))
    assert (chart.line, chart.direction) == (FIRST_BLOCK_LINE, lines[0].split()[1])
    assert [(node.id, node.name) for node in chart.nodes] == nodes
    assert _edges(chart) == edges


@pytest.mark.parametrize(
    "form",
    [
        "orders --> billing & shipping",
        "orders -->|C1| billing -->|C2| shipping",
        "orders ==> billing",
        "orders --- billing",
        "orders -- C1 v2 --> billing",
        "orders --> billing",
        'click orders "https://example.invalid"',
        "orders@{ shape: rect }",
    ],
)
def test_the_flowchart_reader_names_the_line_of_a_form_outside_the_subset(
    form: str,
) -> None:
    """multi-service-specs#TC-146"""
    with pytest.raises(spec_tables.CouldNotMeasure) as caught:
        mermaid.read_flowchart(_block(["flowchart LR", "orders", form]))
    planted = FIRST_BLOCK_LINE + 2
    assert (caught.value.path, caught.value.line) == (PLANT, planted)
    assert caught.value.render(Path.cwd()).startswith(
        f"plant.md:{planted}: could not measure"
    )


ARROWS = ("->>", "-->>", "->", "-->", "-x", "--x", "-)", "--)")
MESSAGE_FORMS = [
    f"orders{arrow}{activation}billing: C1 v2 OrderPlaced"
    for arrow in ARROWS
    for activation in ("", "+", "-")
]


@pytest.mark.parametrize(
    "form",
    [
        "participant orders",
        "participant B as billing",
        "actor customer",
        "actor C as customer",
        *MESSAGE_FORMS,
        "Note over orders,billing: x",
        "activate orders",
        "deactivate orders",
        "autonumber",
        "loop",
        "alt",
        "else",
        "opt",
        "par",
        "and",
        "critical",
        "option",
        "break",
        "rect rgb(0,0,0)",
        "end",
        "%% note",
    ],
)
def test_the_sequence_reader_accepts_each_form_of_the_subset(form: str) -> None:
    """multi-service-specs#TC-147"""
    diagram = mermaid.read_sequence(_block(["sequenceDiagram", form]))
    assert diagram.line == FIRST_BLOCK_LINE
    if form in MESSAGE_FORMS:
        (message,) = diagram.messages
        assert (message.source, message.target, message.contract_id) == (
            "orders",
            "billing",
            "C1",
        )
        assert message.line == FIRST_BLOCK_LINE + 1
    elif form.startswith(("participant ", "actor ")):
        (participant,) = diagram.participants
        expected = {
            "participant orders": ("orders", None, False),
            "participant B as billing": ("B", "billing", False),
            "actor customer": ("customer", None, True),
            "actor C as customer": ("C", "customer", True),
        }[form]
        assert (participant.id, participant.alias, participant.actor) == expected
    else:
        assert diagram.messages == ()


@pytest.mark.parametrize(
    "form",
    [
        "box Aqua Orders",
        "create participant ledger",
        "destroy ledger",
        "link orders: Docs @ https://example.invalid",
    ],
)
def test_the_sequence_reader_names_the_line_of_a_form_outside_the_subset(
    form: str,
) -> None:
    """multi-service-specs#TC-148"""
    with pytest.raises(spec_tables.CouldNotMeasure) as caught:
        mermaid.read_sequence(_block(["sequenceDiagram", "participant orders", form]))
    planted = FIRST_BLOCK_LINE + 2
    assert (caught.value.path, caught.value.line) == (PLANT, planted)
    assert caught.value.render(Path.cwd()).startswith(
        f"plant.md:{planted}: could not measure"
    )


@pytest.mark.parametrize(
    "form", ["orders-->|C1 v2|billing", "orders   -->|C1 v2|   billing"]
)
def test_whitespace_around_an_arrow_and_its_label_is_ignored(form: str) -> None:
    """multi-service-specs#TC-149"""
    chart = mermaid.read_flowchart(_block(["flowchart LR", form]))
    assert _edges(chart) == [EDGE_C1]


# --- workspace.py: the team-map finder --------------------------------------------------------


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _write_lines(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _searched(ws: Path) -> tuple[Path, ...]:
    """Every AGENTS.md the finder searches in a B0 copy, in search order (CL-35)."""
    return (ws / "AGENTS.md", *(ws / child / "AGENTS.md" for child in sorted(CHILDREN)))


def _assert_in_order(text: str, parts: list[str]) -> None:
    """Each of `parts` appears in `text`, each after the one before it."""
    position = 0
    for part in parts:
        found = text.find(part, position)
        assert found >= 0, f"{part!r} missing after position {position} in {text!r}"
        position = found + len(part)


def test_the_finder_returns_the_workspace_block_in_the_parent_layout(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-301"""
    ws = copy_three_service(tmp_path)
    block = workspace.find_team_map(ws)
    assert block.path == ws / "AGENTS.md"
    lines = _lines(ws / "AGENTS.md")
    assert lines[block.begin_line - 1] == TEAM_MAP_BEGIN
    assert lines[block.end_line - 1] == TEAM_MAP_END
    assert [line.number for line in block.body] == list(
        range(block.begin_line + 1, block.end_line)
    )
    rows = spec_tables.read_team_map(block.path, block.body)
    assert [row.service for row in rows] == list(CHILDREN)
    assert all(lines[row.line - 1] == row.text for row in rows)


def test_the_finder_returns_the_specs_repository_block_in_the_specs_layout(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-302"""
    ws = copy_three_service(tmp_path)
    to_specs_layout(ws)
    assert not (ws / "AGENTS.md").exists() and not (ws / ".git").exists()
    block = workspace.find_team_map(ws)
    assert block.path == ws / "specs" / "AGENTS.md"
    assert block.tracked_location == ws / "specs"
    assert _lines(block.path)[block.begin_line - 1] == TEAM_MAP_BEGIN


def test_no_team_map_is_could_not_measure_naming_every_path_searched(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-303"""
    ws = copy_three_service(tmp_path)
    lines = _lines(ws / "AGENTS.md")
    begin, end = lines.index(TEAM_MAP_BEGIN), lines.index(TEAM_MAP_END)
    # Guard: a found block with nothing between its markers is a result, not "none".
    _write_lines(ws / "AGENTS.md", lines[: begin + 1] + lines[end:])
    empty = workspace.find_team_map(ws)
    assert (empty.path, empty.body) == (ws / "AGENTS.md", ())
    _write_lines(ws / "AGENTS.md", lines[:begin] + lines[end + 1 :])
    with pytest.raises(spec_tables.CouldNotMeasure) as caught:
        workspace.find_team_map(ws)
    assert caught.value.paths == _searched(ws)
    rendered = caught.value.render(ws)
    assert "team-map" in rendered
    _assert_in_order(
        rendered, [path.relative_to(ws).as_posix() for path in _searched(ws)]
    )


@pytest.mark.parametrize("where", ["specs-repository", "same-file"])
def test_two_team_maps_are_could_not_measure_naming_both(
    tmp_path: Path, where: str
) -> None:
    """multi-service-specs#TC-304"""
    ws = copy_three_service(tmp_path)
    lines = _lines(ws / "AGENTS.md")
    block = lines[lines.index(TEAM_MAP_BEGIN) : lines.index(TEAM_MAP_END) + 1]
    first = f"AGENTS.md:{lines.index(TEAM_MAP_BEGIN) + 1}"
    if where == "specs-repository":
        (ws / "specs").mkdir()
        git_init(ws / "specs")
        _write_lines(ws / "specs" / "AGENTS.md", ["# Specs", "", *block])
        expected = (ws / "AGENTS.md", ws / "specs" / "AGENTS.md")
        second = "specs/AGENTS.md:3"
    else:
        _write_lines(ws / "AGENTS.md", [*lines, "", *block])
        expected = (ws / "AGENTS.md",)
        second = f"AGENTS.md:{len(lines) + 2}"
    with pytest.raises(spec_tables.CouldNotMeasure) as caught:
        workspace.find_team_map(ws)
    assert caught.value.paths == expected
    _assert_in_order(caught.value.render(ws), [first, second])


@pytest.mark.parametrize("plant", ["end-deleted", "second-begin"])
def test_a_broken_marker_is_could_not_measure_naming_the_file(
    tmp_path: Path, plant: str
) -> None:
    """multi-service-specs#TC-305"""
    ws = copy_three_service(tmp_path)
    clean = _lines(ws / "AGENTS.md")
    planted = list(clean)
    if plant == "end-deleted":
        planted.remove(TEAM_MAP_END)
        line = clean.index(TEAM_MAP_BEGIN) + 1
    else:
        planted.insert(clean.index(TEAM_MAP_END), TEAM_MAP_BEGIN)
        line = clean.index(TEAM_MAP_END) + 1
    # Guard: the plant differs from TC-301's copy by exactly one marker line.
    changed = [
        line for line in difflib.ndiff(clean, planted) if line[:2] in ("- ", "+ ")
    ]
    assert changed in (["- " + TEAM_MAP_END], ["+ " + TEAM_MAP_BEGIN])
    _write_lines(ws / "AGENTS.md", planted)
    with pytest.raises(spec_tables.CouldNotMeasure) as caught:
        workspace.find_team_map(ws)
    assert (caught.value.path, caught.value.line, caught.value.paths) == (
        ws / "AGENTS.md",
        line,
        (ws / "AGENTS.md",),
    )
    assert caught.value.render(ws).startswith(f"AGENTS.md:{line}: could not measure")


# --- scaffold: the CLAUDE.md the kit seeds imports the AGENTS.md beside it --------------------


def test_the_seeded_claude_md_imports_the_agents_md_beside_it(tmp_path: Path) -> None:
    """multi-service-specs#TC-306"""
    ws = tmp_path / "ws"
    ws.mkdir()
    git_init(ws)
    scaffold.scaffold(ws, load_manifest())
    assert "@AGENTS.md" in _lines(ws / "CLAUDE.md")
    assert (ws / "AGENTS.md").is_file()
