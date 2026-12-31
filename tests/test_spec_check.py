"""The readers every multi-service check shares, and the helpers the other new test files import.

`spec-check`, `brief-check` and `service-index` all start from one parse of each input:
`mermaid.py` reads the Mermaid subset the checks accept, `workspace.py` finds the one team map, and
`spec_tables.py` reads the fixed-heading tables. Their cases live here, beside two helpers
the other new test files import rather than copy:

- `copy_three_service` is B0, the copy of `tests/fixtures/three-service/` every automated
  case starts from: the fixture stores its spec under `specs-src/`, because this checkout
  ignores every folder named `.specs/`, so the copier moves it into place and asserts it
  arrived before any case plants anything. The fixture holds the team map's new layout, the
  table and the overview in `.ai/team-map.md` and the pointer in `AGENTS.md`;
  `to_old_layout` gives a copy the old layout (B0O), and `to_specs_layout` the specs layout.
- `non_standard_imports` holds a module to the standard library (multi-service-specs#NFR-07):
  every imported top-level name outside `sys.stdlib_module_names` and an allowed set, with
  the count of imports read, so a module that reads none cannot pass as clean.

`spec-check`'s own cases follow the readers': the clean copy first, which is every plant's
negative control, then the could-not-measure inputs, the plants, the workspace scan, and last
the kind census, which holds `spec_check.KINDS` to the kinds the planted cases assert.
"""

from __future__ import annotations

import ast
import difflib
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

import pytest
from test_shared_branch import not_reading, starts_recorded
from test_team_project import git

from lemmi_ai_kit import (
    accepted_findings,
    mermaid,
    provenance,
    scaffold,
    service_index,
    spec_check,
    spec_tables,
    workspace,
)
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import load_manifest

REPO_ROOT = Path(__file__).resolve().parents[1]
THREE_SERVICE = REPO_ROOT / "tests" / "fixtures" / "three-service"
FOUR_LANGUAGE = REPO_ROOT / "tests" / "fixtures" / "four-language"
SERVICES = ("orders", "billing", "shipping", "portal")
SLUG = "order-events-v2"
# The child repositories B0 initialises: three the change touches, and payments, which it does not.
CHILDREN = ("orders", "billing", "shipping", "payments")
# The four briefs of multi-service-specs#FF-7.
BRIEFS = ("S1-contract-first.md", "S2-orders.md", "S3-billing.md", "S4-shipping.md")
TEAM_MAP_BEGIN = (
    "<!-- lemmi-ai-kit:begin team-map (service-index writes this block and keeps every "
    "value the team wrote) -->"
)
TEAM_MAP_END = "<!-- lemmi-ai-kit:end team-map -->"


# --- helpers the other new test files import -------------------------------------------------


# What a `changed since read` verdict says after its files since team-project-collaboration
# (design C3, AC-24), written out here so the cases owe it to the design, not to the code.
CLONE_STATE = (
    "this can mean your {service} clone is at another commit than the last writer's, or "
    "holds uncommitted edits or a file git ignores there, such as a generated one"
)


def changed_detail(service: str, files: str, unread: str | None = None) -> str:
    """What `service`'s `changed-since-read` finding says after the service: its files, then
    what could not be read when there is any. The clone-state sentence is the finding's note
    (`note_line`), never its subject, the key an accepted-findings file matches on (CH-33)."""
    return files if unread is None else f"{files}; could not read: {unread}"


def changed_since_read(service: str, files: str, unread: str | None = None) -> str:
    """The text of `service`'s `changed since read` verdict after `freshness <service>: `: its
    files, the clone-state sentence, and what could not be read when there is any."""
    said = f"changed since read: {files}; {CLONE_STATE.format(service=service)}"
    return said if unread is None else f"{said}; could not read: {unread}"


# What `row-without-folder` says of a row since team-project-collaboration (design C3, AC-24):
# a member need not clone every service. It is the finding's note, never its subject (CH-33).
NOT_CLONED = "this can mean the service is not cloned on this machine"
NO_ROW = (
    "this can be a folder that is no service, such as a tool of your own; service-index "
    "--write --add gives a service its row"
)


def note_line(text: str) -> str:
    """A finding's note as spec-check prints it, on its own line under the finding."""
    return f"  {text}"


def clone_note(service: str) -> str:
    """The note line of `service`'s `changed-since-read` finding."""
    return note_line(CLONE_STATE.format(service=service))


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
    that `design.md`, `tasks.md` and the four briefs exist, so a move that silently lost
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


@pytest.fixture(autouse=True)
def no_ambient_git_config(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every case reads git with no global or system configuration: a developer's global ignore
    of `.specs/` turned nine cases red (multi-service-specs#TF-13). Environment variables only,
    process state the code reads."""
    config = tmp_path_factory.mktemp("git-config") / "config"
    config.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def copy_four_language(tmp_path: Path) -> Path:
    """The FL copy: the fixture at `tmp_path/ws`, `git init` in orders, billing, shipping and
    portal only. The copy is held to the fixture's own file list before any case plants
    anything, so a copy that lost a file fails here instead of reading as a missing value."""
    ws = tmp_path / "ws"
    shutil.copytree(FOUR_LANGUAGE, ws)
    for service in SERVICES:
        git_init(ws / service)
    source = sorted(
        path.relative_to(FOUR_LANGUAGE).as_posix()
        for path in FOUR_LANGUAGE.rglob("*")
        if path.is_file()
    )
    copied = sorted(
        path.relative_to(ws).as_posix()
        for path in ws.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(ws).parts
    )
    assert source, f"the fixture {FOUR_LANGUAGE} holds no file"
    assert copied == source, "the FL copy differs from the fixture"
    return ws


def parent_layout(ws: Path) -> Path:
    """The workspace folder a repository that drops every child folder but `.specs/` and
    `.ai/`; returns the tracked location, the workspace folder itself."""
    git_init(ws)
    (ws / ".gitignore").write_text("/*/\n!/.specs/\n!/.ai/\n", encoding="utf-8")
    return ws


def _walk_failed(error: OSError) -> None:
    """A folder the snapshot cannot list stops it, so a reading never silently drops part of
    the tree (`os.walk` ignores such an error unless told otherwise)."""
    raise error


def snapshot(folder: Path, skip: Path | None = None) -> dict[str, str]:
    """Everything under `folder` (`.git/` included), `skip` left out: each file by path and
    SHA-256, each folder as `<path>/` with the value `folder`, and each link
    (`workspace.is_link`: a symlink or a Windows junction) by path with the value `link`, never
    entered. The walk prunes links itself, because `os.walk` and `rglob` both enter a Windows
    junction (team-map-lookup-follow-ups#D-05)."""
    found: dict[str, str] = {}
    files = 0
    for top, folders, names in os.walk(folder, followlinks=False, onerror=_walk_failed):
        entered: list[str] = []
        for name in [*folders, *names]:
            path = Path(top, name)
            if skip is not None and (path == skip or skip in path.parents):
                continue
            relative = path.relative_to(folder).as_posix()
            if workspace.is_link(path):
                found[relative] = "link"
            elif name in folders:
                found[f"{relative}/"] = "folder"
                entered.append(name)
            else:
                found[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
                files += 1
        folders[:] = entered
    assert files, f"the snapshot of {folder} holds no file"
    return dict(sorted(found.items()))


# The built freshness workspaces (team-map-provenance#B1): B0, the three-service copy; M1, the
# four-language copy; W2, the four-language copy that holds orders and billing only
# (team-map-provenance#CH-10). Each is copied, given `git init` in each service and written once
# by a real `service-index --write`, so every digest of its provenance block is the kit's own and
# none is committed.
FRESHNESS = ("three-service", "four-language", "two-service")
W2_SERVICES = ("orders", "billing")


def freshness_workspace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fixture: str
) -> Path:
    """The built freshness workspace `fixture`, one of `FRESHNESS`, at `tmp_path/ws`, after one
    `service-index --write` that exits 0. B0 keeps the fixture's map file and pointer; the two
    four-language copies get the parent layout and `.ai/`, as a scaffolded tracked location has
    it, and are written with `--tracked-location`. W2's other two folders are removed before
    `git init` and before the write, so its table never names them. The write's output is read
    off `capsys`, so a case's own reads start empty."""
    assert fixture in FRESHNESS, fixture
    flags: list[str] = []
    if fixture == "three-service":
        ws = copy_three_service(tmp_path)
    else:
        if fixture == "four-language":
            ws = copy_four_language(tmp_path)
        else:
            ws = tmp_path / "ws"
            shutil.copytree(FOUR_LANGUAGE, ws)
            for name in SERVICES:
                if name in W2_SERVICES:
                    git_init(ws / name)
                else:
                    shutil.rmtree(ws / name)
        parent_layout(ws)
        (ws / ".ai").mkdir()
        flags = ["--tracked-location", str(ws)]
    code = main(["service-index", "--workspace", str(ws), *flags, "--write"])
    out = capsys.readouterr().out
    assert code == 0, out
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


# Where the team map's file sits under its tracked location (team-map-on-demand-lookup#D-07),
# written out here so the cases owe the place to the design, not to the search they check.
MAP_FILE = Path(".ai", "team-map.md")
MAP_SHOWN = MAP_FILE.as_posix()  # the map file as every check prints it, root-relative
# How the pointer's sentence names the map file in each layout, from the folder each path starts
# from (team-map-lookup-follow-ups#D-01, AC-01's Examples), written out for the same reason.
MAP_NAMED_PARENT = "`.ai/team-map.md` in the workspace folder"
MAP_NAMED_SPECS = (
    "`.ai/team-map.md` in the specs repository `specs`, "
    "`specs/.ai/team-map.md` from the workspace folder"
)


def to_specs_layout(ws: Path) -> Path:
    """F7c: turn a B0 copy into the specs layout and return the spec folder.

    `<ws>` stops being a repository and loses its `AGENTS.md`; a new child repository
    `specs/` takes it, the pointer in it, and the map file `.ai/team-map.md` beside it, each
    with the Spec location line naming `specs`, and the pointer's sentence naming the map file
    as the specs layout names it, so the pointer is the one service-index writes there
    (team-map-lookup-follow-ups#TC-05). Given `to_old_layout` first, there is no map file and
    no pointer, and `specs/AGENTS.md` holds both blocks. The spec moves to
    `specs/.specs/<slug>/`.
    """
    _remove_tree(ws / ".git")
    specs = ws / "specs"
    specs.mkdir()
    git_init(specs)
    parent_line = "Spec location: the workspace folder, `.specs/`"
    specs_line = "Spec location: the specs repository `specs`, `specs/.specs/`"
    moved = [Path("AGENTS.md"), *([MAP_FILE] if (ws / MAP_FILE).is_file() else [])]
    for part in moved:
        text = (ws / part).read_text(encoding="utf-8")
        assert parent_line in text, f"the Spec location line of {part.as_posix()} moved"
        if service_index.POINTER_BEGIN in text:
            assert MAP_NAMED_PARENT in text, f"the pointer of {part.as_posix()} moved"
        (specs / part).parent.mkdir(exist_ok=True)
        (specs / part).write_text(
            text.replace(parent_line, specs_line).replace(
                MAP_NAMED_PARENT, MAP_NAMED_SPECS
            ),
            encoding="utf-8",
            newline="\n",
        )
        (ws / part).unlink()
    if (ws / MAP_FILE.parent).is_dir() and not any((ws / MAP_FILE.parent).iterdir()):
        (ws / MAP_FILE.parent).rmdir()
    (specs / ".specs").mkdir()
    shutil.move(ws / ".specs" / SLUG, specs / ".specs" / SLUG)
    (ws / ".specs").rmdir()
    return specs / ".specs" / SLUG


def to_old_layout(tracked: Path) -> Path:
    """B0O (team-map-on-demand-lookup#R1, the operator's answer to #Q-04): a copy whose tracked
    location `tracked` holds the old layout; returns its `AGENTS.md`.

    The stored fixture holds the new layout: the table and the overview in
    `<tracked>/.ai/team-map.md`, the pointer in `<tracked>/AGENTS.md`. Here the two blocks of
    the map file go back, markers and all, into `AGENTS.md`: the `team-map` block where the
    pointer stood and the overview after it, placed by `workspace.placed_blocks`, the call
    service-index's way back makes, so this helper holds no copy of a block's text. Then the map
    file is removed, and `.ai/` with it when nothing else is left in it. Only the copy under
    `tracked` changes, never the stored fixture.
    """
    agents, map_file = tracked / "AGENTS.md", tracked / MAP_FILE
    lines = _lines(map_file)
    document = spec_tables.parse_document(map_file, "\n".join(lines) + "\n")
    blocks = [
        (block, lines[found.begin_line - 1 : found.end_line])
        for block in (workspace.TEAM_MAP, workspace.OVERVIEW)
        for found in workspace.blocks_in(document, block)
    ]
    assert [block for block, _ in blocks] == [workspace.TEAM_MAP, workspace.OVERVIEW], (
        f"{map_file} does not hold one team map and one overview"
    )
    agents.write_bytes(
        workspace.placed_blocks(tracked, agents, blocks, service_index.HEADER)
    )
    map_file.unlink()
    if not any(map_file.parent.iterdir()):
        map_file.parent.rmdir()
    return agents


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

    The check behind multi-service-specs#NFR-07: a kit module imports the standard library and
    `lemmi_ai_kit` only. The count is the caller's guard, because a source whose imports were
    never read has no outsiders either.
    """
    names = imported_names(source)
    permitted = set(sys.stdlib_module_names) | set(allowed)
    return tuple(imported for imported in names if imported.name not in permitted), len(
        names
    )


# --- mermaid.py: the subset it reads ----------------------------------------------------------

# A plant document holds one block: its fence opens on line 3, so the block's first line is 4.
PLANT = Path("plant.md")
FIRST_BLOCK_LINE = 4


def _block(lines: list[str]) -> spec_tables.Fence:
    """The one Mermaid fence of a plant document holding `lines`."""
    text = "\n".join(["# Plant", "", "```mermaid", *lines, "```", ""])
    fences = spec_tables.fences(spec_tables.parse_document(PLANT, text))
    assert len(fences) == 1 and fences[0].info == "mermaid"
    return fences[0]


# The solid C1 edge of the subset's first form, which every whitespace form must also give.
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


# --- mermaid.py: the examples of the page that teaches the subset -----------------------------

MULTI_SERVICE_REFERENCE = (
    REPO_ROOT
    / "plugins"
    / "planning"
    / "skills"
    / "spec-driven-dev"
    / "references"
    / "multi-service.md"
)
MERMAID_OPEN_RE = re.compile(r"\s*(?:`{3,}|~{3,})\s*mermaid(?:\s.*)?")
# Design 4.3's two block kinds, each with one form it rejects: the plant that shows a read fails.
REJECTED_FORM = {
    "flowchart": "orders --> billing & shipping",
    "sequenceDiagram": "box Aqua Orders",
}


def mermaid_examples(path: Path, text: str) -> dict[str, list[tuple[int, int]]]:
    """The first and last line of every `mermaid` fence of `text`, by block kind, each one read.

    A fence that opens with `sequenceDiagram` goes to the sequence reader and every other one
    to the flowchart reader, which refuses any header but `flowchart` or `graph`. So no fence
    is skipped for its kind, and a line outside the subset raises `CouldNotMeasure`
    naming it, as it does when `spec-check` reads a design. The fences read are held to the
    lines that open a `mermaid` fence, so an example another block swallowed cannot pass
    unread.
    """
    document = spec_tables.parse_document(path, text)
    examples: dict[str, list[tuple[int, int]]] = {kind: [] for kind in REJECTED_FORM}
    for fence in spec_tables.fences(document):
        if fence.info != "mermaid":
            continue
        content = (line.text.strip() for line in fence.body)
        header = next((own for own in content if own and not own.startswith("%%")), "")
        if header == mermaid.SEQUENCE_HEADER:
            kind = "sequenceDiagram"
            mermaid.read_sequence(fence)
        else:
            kind = "flowchart"
            mermaid.read_flowchart(fence)
        assert fence.close_line is not None, "the readers refuse a block never closed"
        examples[kind].append((fence.open_line, fence.close_line))
    read = sorted(first for spans in examples.values() for first, _ in spans)
    opened = [
        line.number for line in document.lines if MERMAID_OPEN_RE.fullmatch(line.text)
    ]
    assert read == opened, f"{path.name}: fences read at {read}, opened at {opened}"
    return examples


def test_the_multi_service_reference_shows_each_block_kind_in_accepted_forms() -> None:
    """multi-service-specs#TC-150"""
    text = MULTI_SERVICE_REFERENCE.read_text(encoding="utf-8")
    examples = mermaid_examples(MULTI_SERVICE_REFERENCE, text)
    counts = {kind: len(spans) for kind, spans in examples.items()}
    print(
        f"\n{MULTI_SERVICE_REFERENCE.name}: mermaid fences read with no error: {counts}"
    )
    assert min(counts.values()) >= 1, f"a block kind with no example: {counts}"

    # The controls, on copies of the same text. A rejected form planted as a block's last line
    # is named at that line, and without the blocks of one kind that kind counts zero.
    lines = spec_tables.split_lines(text)
    for kind, form in REJECTED_FORM.items():
        _, last = examples[kind][0]
        planted = [*lines[: last - 1], form, *lines[last - 1 :]]
        with pytest.raises(spec_tables.CouldNotMeasure) as caught:
            mermaid_examples(PLANT, "\n".join(planted))
        assert (caught.value.path, caught.value.line) == (PLANT, last)
        dropped = {
            number for first, end in examples[kind] for number in range(first, end + 1)
        }
        kept = [
            line for number, line in enumerate(lines, start=1) if number not in dropped
        ]
        without = mermaid_examples(PLANT, "\n".join(kept))
        assert {k: len(spans) for k, spans in without.items()} == {**counts, kind: 0}


# --- workspace.py: the team-map finder --------------------------------------------------------


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _write_lines(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _searched(ws: Path) -> tuple[Path, ...]:
    """Every file the finder searches in a B0 copy, in search order: `SEARCHED_IN_B0`
    (multi-service-specs#CL-35; team-map-on-demand-lookup#TC-40)."""
    return tuple(ws / part for part in SEARCHED_IN_B0.split(", "))


def _assert_in_order(text: str, parts: list[str]) -> None:
    """Each of `parts` appears in `text`, each after the one before it."""
    position = 0
    for part in parts:
        found = text.find(part, position)
        assert found >= 0, f"{part!r} missing after position {position} in {text!r}"
        position = found + len(part)


NO_TEAM_MAP_IN = "no team-map block in "
# What a B0 copy with no map lists after `no team-map block in `: the workspace folder, then
# each child repository by name, and in each the map file before `AGENTS.md`
# (team-map-on-demand-lookup#TC-40). Written out, so the oracle owes nothing to the search.
SEARCHED_IN_B0 = (
    ".ai/team-map.md, AGENTS.md, billing/.ai/team-map.md, billing/AGENTS.md, "
    "orders/.ai/team-map.md, orders/AGENTS.md, payments/.ai/team-map.md, payments/AGENTS.md, "
    "shipping/.ai/team-map.md, shipping/AGENTS.md"
)


def _assert_searched_list(line: str, ws: Path) -> None:
    """What follows `no team-map block in ` on `line` is every file searched, the workspace's
    first, joined by `, ` and nothing else. The line's own location prefix names the first of
    them, so a looser search for each path in order would pass with the workspace's own file
    lost from the list."""
    _, phrase, listed = line.partition(NO_TEAM_MAP_IN)
    assert phrase, f"{NO_TEAM_MAP_IN!r} is not in {line!r}"
    expected = ", ".join(path.relative_to(ws).as_posix() for path in _searched(ws))
    assert listed == expected, line


def drop_team_map(tracked: Path) -> None:
    """No team map in a copy whose tracked location `tracked` holds the new layout: the
    `team-map` block of the map file and the pointer in `AGENTS.md` taken out, every other line
    of each file kept, so the search reads every file it lists and finds no `team-map` block."""
    for path in (tracked / MAP_FILE, tracked / "AGENTS.md"):
        lines = _lines(path)
        document = spec_tables.parse_document(path, "\n".join(lines) + "\n")
        (block,) = workspace.blocks_in(document, workspace.TEAM_MAP)
        _write_lines(path, lines[: block.begin_line - 1] + lines[block.end_line :])


def test_the_finder_returns_the_workspace_block_in_the_parent_layout(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-301"""
    ws = copy_three_service(tmp_path)
    block = workspace.find_team_map(ws)
    assert block.path == ws / MAP_FILE
    lines = _lines(ws / MAP_FILE)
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
    assert block.path == ws / "specs" / MAP_FILE
    assert block.tracked_location == ws / "specs"
    assert _lines(block.path)[block.begin_line - 1] == TEAM_MAP_BEGIN


def test_no_team_map_is_could_not_measure_naming_every_path_searched(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-303"""
    ws = copy_three_service(tmp_path)
    lines = _lines(ws / MAP_FILE)
    begin, end = lines.index(TEAM_MAP_BEGIN), lines.index(TEAM_MAP_END)
    # Guard: a found block with nothing between its markers is a result, not "none": in the
    # map file it is the map, whose missing table its reader refuses later.
    _write_lines(ws / MAP_FILE, lines[: begin + 1] + lines[end:])
    empty = workspace.find_team_map(ws)
    assert (empty.path, empty.begin_line, empty.body) == (ws / MAP_FILE, begin + 1, ())
    _write_lines(ws / MAP_FILE, lines)
    drop_team_map(ws)
    with pytest.raises(spec_tables.CouldNotMeasure) as caught:
        workspace.find_team_map(ws)
    assert caught.value.paths == _searched(ws)
    rendered = caught.value.render(ws)
    assert "team-map" in rendered
    _assert_searched_list(rendered, ws)


@pytest.mark.parametrize("where", ["specs-repository", "same-file"])
def test_two_team_maps_are_could_not_measure_naming_both(
    tmp_path: Path, where: str
) -> None:
    """multi-service-specs#TC-304"""
    ws = copy_three_service(tmp_path)
    lines = _lines(ws / MAP_FILE)
    block = lines[lines.index(TEAM_MAP_BEGIN) : lines.index(TEAM_MAP_END) + 1]
    first = f"{MAP_FILE.as_posix()}:{lines.index(TEAM_MAP_BEGIN) + 1}"
    if where == "specs-repository":
        (ws / "specs" / MAP_FILE).parent.mkdir(parents=True)
        git_init(ws / "specs")
        _write_lines(ws / "specs" / MAP_FILE, ["# Team map", "", *block])
        # Every block the search found is named, the pointer beside the first map included.
        expected = (ws / MAP_FILE, ws / "AGENTS.md", ws / "specs" / MAP_FILE)
        second = f"specs/{MAP_FILE.as_posix()}:3"
    else:
        _write_lines(ws / MAP_FILE, [*lines, "", *block])
        expected = (ws / MAP_FILE, ws / "AGENTS.md")
        second = f"{MAP_FILE.as_posix()}:{len(lines) + 2}"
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
    clean = _lines(ws / MAP_FILE)
    planted = list(clean)
    if plant == "end-deleted":
        planted.remove(TEAM_MAP_END)
        line = clean.index(TEAM_MAP_BEGIN) + 1
    else:
        planted.insert(clean.index(TEAM_MAP_END), TEAM_MAP_BEGIN)
        line = clean.index(TEAM_MAP_END) + 1
    # Guard: the plant differs from the clean parent-layout copy by exactly one marker line.
    changed = [
        line for line in difflib.ndiff(clean, planted) if line[:2] in ("- ", "+ ")
    ]
    assert changed in (["- " + TEAM_MAP_END], ["+ " + TEAM_MAP_BEGIN])
    _write_lines(ws / MAP_FILE, planted)
    with pytest.raises(spec_tables.CouldNotMeasure) as caught:
        workspace.find_team_map(ws)
    assert (caught.value.path, caught.value.line, caught.value.paths) == (
        ws / MAP_FILE,
        line,
        (ws / MAP_FILE,),
    )
    assert caught.value.render(ws).startswith(
        f"{MAP_FILE.as_posix()}:{line}: could not measure"
    )


# --- scaffold: the CLAUDE.md the kit seeds imports the AGENTS.md beside it --------------------


def test_the_seeded_claude_md_imports_the_agents_md_beside_it(tmp_path: Path) -> None:
    """multi-service-specs#TC-306"""
    ws = tmp_path / "ws"
    ws.mkdir()
    git_init(ws)
    scaffold.scaffold(ws, load_manifest())
    assert "@AGENTS.md" in _lines(ws / "CLAUDE.md")
    assert (ws / "AGENTS.md").is_file()


# --- spec-check: running it and reading what it prints ----------------------------------------

FINDING_RE = re.compile(
    r"(?P<file>[^\s:]+):(?P<line>[0-9]+): (?P<severity>BLOCKER|MAJOR) "
    r"(?P<kind>[a-z]+(?:-[a-z]+)*): (?P<subject>.*)"
)
# Any line carrying a severity token is a finding line, well formed or not.
SEVERITY_TOKEN_RE = re.compile(r": (?:BLOCKER|MAJOR) ")
SCAN_PREFIX = "--- spec-check: "
SPEC = f".specs/{SLUG}"  # the spec folder as spec-check prints it, root-relative
DESIGN = f"{SPEC}/design.md"
TASKS = f"{SPEC}/tasks.md"
# multi-service-specs#TC-175's scan surface: S counts the Services rows and F every message line
# of both diagrams (multi-service-specs#CL-06).
CLEAN_SCAN = (
    "--- spec-check: 0 blocker(s), 0 major(s); read 3 services, 2 contracts, "
    "8 flow messages, 5 tasks, 4 briefs, 4 workspace repositories ---"
)
PARTICIPANTS = "non-service participants: customer"
WORKSPACE_ONLY = "spec: not given, workspace scan only"
TASKS_ABSENT = "tasks.md: absent, task, stream and merge-order checks not run"
NO_VERDICT = "no verdict: not a multi-service spec"
NO_GRAPH = "could not measure: no service dependency graph"
# The rows of multi-service-specs#FF-2, byte for byte, and of multi-service-specs#F7b.
TEAM_ROWS = {
    "billing": "| billing | - | C# | billing/AGENTS.md | `dotnet test` | billing-api@v1 "
    "| orders-events@v1 |",
    "payments": "| payments | team-payments | Python | payments/AGENTS.md "
    "| `uv run pytest` | payments-api@v1 | - |",
    "shipping": "| shipping | team-shipping | Go | shipping/AGENTS.md | `go test ./...` "
    "| - | orders-events@v1, billing-api@v1 |",
}
LEDGER_ROW = "| ledger | - | - | ledger/AGENTS.md | - | - | - |"
C2_ROW = (
    "| C2 | HTTP API | billing | shipping | v1 | v1 | yes | - | provider test at "
    "billing/tests/contracts/c2/; written by shipping; run by billing |"
)
ORDER_PLACED = "orders/docs/flows/order-placed.md"
INVOICE_ON_ORDER = "billing/docs/flows/invoice-on-order.md"
HOP_C1 = "`contract: C1 v2 -> billing`"

# The kinds each planted case asserts, by case. Every planted test reads its own row through
# `assert_kinds`, so a row cannot name a kind its test does not see printed; the kind census
# (multi-service-specs#TC-605) holds the union of the rows to `spec_check.KINDS`, so a kind
# declared without a plant turns the suite red. A kind added to the module adds its plants'
# rows here.
PLANTED_KINDS: dict[str, frozenset[str]] = {
    "multi-service-specs#TC-119": frozenset({"edge-style"}),
    "multi-service-specs#TC-120": frozenset({"edge-style"}),
    "multi-service-specs#TC-121": frozenset({"contract-not-drawn"}),
    "multi-service-specs#TC-122": frozenset({"edge-not-contract"}),
    "multi-service-specs#TC-123": frozenset(
        {"edge-not-contract", "contract-not-drawn"}
    ),
    "multi-service-specs#TC-124": frozenset(
        {"edge-not-contract", "contract-not-drawn"}
    ),
    "multi-service-specs#TC-125": frozenset({"wave-order"}),
    "multi-service-specs#TC-132": frozenset({"no-migration-steps"}),
    "multi-service-specs#TC-133": frozenset({"no-migration-steps"}),
    "multi-service-specs#TC-135": frozenset({"no-contract-test"}),
    "multi-service-specs#TC-140 control": frozenset({"message-without-contract"}),
    "multi-service-specs#TC-141 control": frozenset({"message-without-contract"}),
    "multi-service-specs#TC-142": frozenset({"message-without-contract"}),
    "multi-service-specs#TC-158": frozenset({"contract-first-order"}),
    "multi-service-specs#C-112 produces": frozenset({"contract-first-order"}),
    "multi-service-specs#TC-161": frozenset({"merge-before-producer"}),
    "multi-service-specs#TC-163": frozenset({"merge-before-producer"}),
    "multi-service-specs#TC-166": frozenset({"shared-write-path"}),
    "multi-service-specs#TC-169": frozenset({"contract-cycle"}),
    "multi-service-specs#TC-172": frozenset({"contract-cycle"}),
    "multi-service-specs#TC-179": frozenset({"task-repo-not-node"}),
    "multi-service-specs#TC-180": frozenset({"node-without-task"}),
    "multi-service-specs#TC-181a": frozenset(
        {"node-unmapped", "repo-unmapped", "brief-service-unknown"}
    ),
    "multi-service-specs#TC-181b": frozenset({"node-unmapped"}),
    "multi-service-specs#TC-182": frozenset({"brief-service-unknown"}),
    "multi-service-specs#TC-183a": frozenset({"node-not-party", "node-without-task"}),
    "multi-service-specs#TC-183b": frozenset({"node-not-party"}),
    "multi-service-specs#C-118 party of an unchanged contract": frozenset(
        {"node-not-party"}
    ),
    "multi-service-specs#TC-184": frozenset({"contract-not-drawn"}),
    "multi-service-specs#TC-185": frozenset({"edge-not-contract"}),
    "multi-service-specs#C-104 starts at a consumer": frozenset({"edge-not-contract"}),
    "multi-service-specs#C-104 ends at a non-consumer": frozenset(
        {"edge-not-contract"}
    ),
    "multi-service-specs#TC-186": frozenset({"contract-not-in-flows"}),
    "multi-service-specs#D-6": frozenset({"contract-not-in-flows"}),
    "multi-service-specs#D-8": frozenset({"contract-not-drawn"}),
    "multi-service-specs#D-8 producer": frozenset(
        {"contract-not-drawn", "edge-not-contract"}
    ),
    "multi-service-specs#TC-187": frozenset({"message-without-contract"}),
    "multi-service-specs#TC-188": frozenset({"no-migration-steps"}),
    "multi-service-specs#TC-189": frozenset({"no-contract-test"}),
    "multi-service-specs#TC-190": frozenset({"shared-write-path"}),
    "multi-service-specs#TC-191": frozenset({"shared-contract-change"}),
    "multi-service-specs#TC-192": frozenset({"merge-before-producer"}),
    "multi-service-specs#TC-193": frozenset({"graph-table-mismatch"}),
    "multi-service-specs#TC-194": frozenset(
        {"graph-table-mismatch", "node-not-party", "node-without-task"}
    ),
    "multi-service-specs#TC-129": frozenset({"duplicate-id"}),
    "multi-service-specs#TC-130": frozenset({"duplicate-id"}),
    "multi-service-specs#TC-131": frozenset({"duplicate-id"}),
    "multi-service-specs#TC-210": frozenset({"task-repo-not-node"}),
    "multi-service-specs#TC-211": frozenset({"message-without-contract"}),
    "multi-service-specs#TC-212": frozenset({"path-outside-workspace"}),
    "multi-service-specs#TC-212 control": frozenset({"brief-service-unknown"}),
    "multi-service-specs#TC-320": frozenset({"repo-unmapped"}),
    "multi-service-specs#TC-321a": frozenset({"row-without-folder"}),
    "multi-service-specs#TC-321b": frozenset({"repo-unmapped", "row-without-folder"}),
    "multi-service-specs#TC-322": frozenset({"repo-unmapped"}),
    "multi-service-specs#TC-323": frozenset({"repo-unmapped"}),
    "multi-service-specs#TC-324a": frozenset({"repo-unmapped"}),
    "multi-service-specs#TC-324b": frozenset({"row-without-folder"}),
    "multi-service-specs#TC-326": frozenset({"row-without-folder"}),
    "multi-service-specs#TC-328": frozenset({"repo-unmapped"}),
    "multi-service-specs#TC-507": frozenset({"unknown-contract"}),
    "multi-service-specs#TC-610": frozenset({"task-repo-not-node"}),
    "multi-service-specs#TC-633": frozenset(
        {
            "brief-service-unknown",
            "graph-table-mismatch",
            "contract-not-drawn",
            "task-repo-not-node",
        }
    ),
    "multi-service-specs#TC-634": frozenset({"row-without-folder"}),
    "team-map-provenance#TC-98": frozenset({"changed-since-read"}),
}


class _Kinded(Protocol):
    @property
    def kind(self) -> str: ...


def assert_kinds(case: str, findings: Iterable[_Kinded]) -> None:
    """The kinds of `findings` are exactly the plant table's row for `case`."""
    assert {finding.kind for finding in findings} == PLANTED_KINDS[case], case


@dataclass(frozen=True)
class Printed:
    """One finding line, `<file>:<line>: <SEVERITY> <kind>: <subject>`."""

    file: str
    line: int
    severity: str
    kind: str
    subject: str


@dataclass(frozen=True)
class Run:
    code: int
    out: str
    err: str

    @property
    def lines(self) -> list[str]:
        return self.out.splitlines()

    @property
    def findings(self) -> list[Printed]:
        found: list[Printed] = []
        for line in self.lines:
            match = FINDING_RE.fullmatch(line)
            if match is not None:
                found.append(
                    Printed(
                        match["file"],
                        int(match["line"]),
                        match["severity"],
                        match["kind"],
                        match["subject"],
                    )
                )
        return found

    @property
    def scan(self) -> str:
        """The scan-surface line; there must be exactly one."""
        scans = [line for line in self.lines if line.startswith(SCAN_PREFIX)]
        assert len(scans) == 1, f"not one scan-surface line: {self.out!r}"
        return scans[0]


def run_spec_check(capsys: pytest.CaptureFixture[str], *argv: str) -> Run:
    """`spec-check` in process, as `tests/test_cli.py` runs the CLI."""
    code = main(["spec-check", *argv])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def run_b0(capsys: pytest.CaptureFixture[str], ws: Path, *extra: str) -> Run:
    """The B0 form: `--workspace <ws> --spec <spec>`, both absolute."""
    return run_spec_check(
        capsys, "--workspace", str(ws), "--spec", str(spec_of(ws)), *extra
    )


def assert_no_finding(run: Run) -> None:
    printed = [line for line in run.lines if SEVERITY_TOKEN_RE.search(line)]
    assert not printed, f"finding lines printed: {printed}"


def assert_unmeasured(run: Run, *named: str) -> list[str]:
    """Exit 2, no finding line, and `could not measure` lines that name each of `named`
    (multi-service-specs#C-120: the words tell its cause from no verdict). Returns those lines."""
    assert run.code == 2, f"exit {run.code}: {run.out}"
    assert_no_finding(run)
    lines = [line for line in run.lines if "could not measure" in line]
    assert lines, f"no could-not-measure line: {run.out!r}"
    for name in named:
        assert any(name in line for line in lines), f"{name!r} is not named in {lines}"
    return lines


def plant_line(path: Path, old: str, new: Iterable[str]) -> int:
    """Replace the one line of `path` that reads exactly `old` by `new` (no line, one or
    several); return the replaced line's number."""
    lines = _lines(path)
    assert lines.count(old) == 1, f"{old!r} is not exactly one line of {path.name}"
    at = lines.index(old)
    _write_lines(path, [*lines[:at], *new, *lines[at + 1 :]])
    return at + 1


def insert_lines(path: Path, before: str, new: Iterable[str]) -> int:
    """Insert `new` before the one line that reads `before`; return the first new line's number."""
    lines = _lines(path)
    assert lines.count(before) == 1, (
        f"{before!r} is not exactly one line of {path.name}"
    )
    at = lines.index(before)
    _write_lines(path, [*lines[:at], *new, *lines[at:]])
    return at + 1


def repeat_line(path: Path, row: str) -> tuple[int, int]:
    """Repeat the one line reading `row` right below it; the two copies' line numbers."""
    first = plant_line(path, row, [row, row])
    return first, first + 1


def line_of(path: Path, text: str) -> int:
    lines = _lines(path)
    assert lines.count(text) == 1, f"{text!r} is not exactly one line of {path.name}"
    return lines.index(text) + 1


def plant_task_6(spec: Path, repository: str = "payments") -> tuple[int, int]:
    """multi-service-specs#TC-179's plant: a sixth task, in payments and stream S4. Returns the line of its
    heading and of its Repository bullet."""
    heading = insert_lines(
        spec / "tasks.md",
        "## Streams",
        [
            "### Task 6: Touch payments",
            "",
            f"- **Repository:** {repository}",
            "- **Write scope:** payments/src/, payments/.scratch/S4/ (scratch)",
            "- **Contracts:** produces none; consumes none; changes none",
            "- **Stream:** S4",
            "",
        ],
    )
    return heading, heading + 2


def remove_team_row(agents: Path, service: str) -> None:
    plant_line(agents, TEAM_ROWS[service], [])


def add_ledger_row(agents: Path) -> None:
    """F7b: a `ledger` row, with no `ledger` folder."""
    insert_lines(agents, TEAM_MAP_END, [LEDGER_ROW])


def found(report: spec_check.Report) -> list[tuple[str, str, str]]:
    """(kind, subject, severity) of every finding of a function-level run, in its order."""
    return [
        (finding.kind, finding.subject, finding.severity) for finding in report.findings
    ]


# --- spec-check: the clean copy, every plant's negative control ----------------------------


def test_the_clean_fixture_gives_no_finding_and_the_full_scan_surface(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-175"""
    ws = copy_three_service(tmp_path)
    run = run_b0(capsys, ws)
    assert (run.code, run.lines, run.err) == (0, [CLEAN_SCAN, PARTICIPANTS], "")


def test_before_tasks_md_exists_the_task_checks_are_named_as_not_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-177"""
    ws = copy_three_service(tmp_path)
    (spec_of(ws) / "tasks.md").unlink()
    shutil.rmtree(spec_of(ws) / "briefs")
    run = run_b0(capsys, ws)
    assert run.code == 0, run.out
    assert_no_finding(run)
    assert TASKS_ABSENT in run.scan
    assert "0 tasks, 0 briefs, 4 workspace repositories" in run.scan


def test_a_service_heading_with_text_after_service_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-178"""
    ws = copy_three_service(tmp_path)
    plant_line(
        spec_of(ws) / "briefs" / "S3-billing.md",
        "## Service",
        ["## Service (only in a brief for one stream of a multi-service plan)"],
    )
    run = run_b0(capsys, ws)
    # The read briefs are the positive precondition: the scan line still counts 4.
    assert (run.code, run.lines) == (0, [CLEAN_SCAN, PARTICIPANTS])


# --- spec-check: every input it cannot read is exit 2, named --------------------------------


def test_no_team_map_is_could_not_measure_naming_every_file_searched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-196"""
    ws = copy_three_service(tmp_path)
    drop_team_map(ws)
    unmeasured = assert_unmeasured(run_b0(capsys, ws), "team-map")
    [line] = [line for line in unmeasured if NO_TEAM_MAP_IN in line]
    _assert_searched_list(line, ws)


def test_a_second_team_map_in_a_child_is_could_not_measure_naming_both(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-197"""
    ws = copy_three_service(tmp_path)
    lines = _lines(ws / MAP_FILE)
    block = lines[lines.index(TEAM_MAP_BEGIN) : lines.index(TEAM_MAP_END) + 1]
    rules = ws / "billing" / "AGENTS.md"
    _write_lines(rules, [*_lines(rules), "", *block])
    unmeasured = assert_unmeasured(run_b0(capsys, ws), "billing/AGENTS.md:")
    _assert_in_order(
        "\n".join(unmeasured),
        [
            f"{MAP_FILE.as_posix()}:{lines.index(TEAM_MAP_BEGIN) + 1}",
            "billing/AGENTS.md:",
        ],
    )


def test_with_no_map_both_checks_list_every_file_the_search_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-67: TC-40's plant, no map anywhere, read by spec-check and
    brief-check; each lists the ten files of the search, in its order."""
    ws = copy_three_service(tmp_path)
    (ws / MAP_FILE).unlink()
    _write_lines(ws / "AGENTS.md", ["# AGENTS.md"])
    brief = spec_of(ws) / "briefs" / "S3-billing.md"
    spec_run = run_spec_check(capsys, "--workspace", str(ws))
    code = main(["brief-check", str(brief), "--workspace", str(ws)])
    captured = capsys.readouterr()
    runs = {
        "spec-check": spec_run,
        "brief-check": Run(code, captured.out, captured.err),
    }
    for name, run in runs.items():
        assert run.code == 2, f"{name}: exit {run.code}: {run.out}"
        listed = [
            line.partition(NO_TEAM_MAP_IN)[2]
            for line in run.lines
            if NO_TEAM_MAP_IN in line
        ]
        assert listed == [SEARCHED_IN_B0], f"{name}: {run.out}"


def test_the_specs_layout_is_clean_and_its_repository_is_not_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-198"""
    ws = copy_three_service(tmp_path)
    spec = to_specs_layout(ws)
    run = run_spec_check(capsys, "--workspace", str(ws), "--spec", str(spec))
    # 5 tasks, 4 briefs and 4 workspace repositories: specs is a fifth child, not counted.
    assert (run.code, run.lines) == (0, [CLEAN_SCAN, PARTICIPANTS])


@pytest.mark.parametrize("layout", ["new", "old"])
def test_a_map_file_records_the_folder_two_levels_up_as_its_tracked_location(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-on-demand-lookup#TC-65: B0 in the specs layout. Read as `specs/.ai`, the
    tracked location would make specs a counted repository and print `repo-unmapped: specs`.
    The old layout's half runs on B0O in the specs layout, where the table's own folder is the
    tracked location."""
    ws = copy_three_service(tmp_path)
    if layout == "old":
        to_old_layout(ws)
    spec = to_specs_layout(ws)
    holder = ws / "specs" / (MAP_FILE if layout == "new" else Path("AGENTS.md"))
    assert holder.is_file() and not (ws / "AGENTS.md").exists()
    assert (ws / "specs" / MAP_FILE).is_file() == (layout == "new")
    run = run_spec_check(capsys, "--workspace", str(ws), "--spec", str(spec))
    assert (run.code, run.lines) == (0, [CLEAN_SCAN, PARTICIPANTS])
    block = workspace.find_team_map(ws)
    assert block.path == holder
    assert block.tracked_location == ws / "specs"


def test_a_spec_without_design_md_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-199"""
    ws = copy_three_service(tmp_path)
    (spec_of(ws) / "design.md").unlink()
    assert_unmeasured(run_b0(capsys, ws), DESIGN)


@pytest.mark.parametrize(
    "plant", ["flowchart-deleted", "section-deleted", "text-fence"]
)
def test_a_design_without_its_graph_block_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """multi-service-specs#TC-200"""
    ws = copy_three_service(tmp_path)
    design = spec_of(ws) / "design.md"
    lines = _lines(design)
    fence = lines.index("```mermaid")  # the first Mermaid block is the flowchart
    if plant == "flowchart-deleted":
        planted = lines[:fence] + lines[lines.index("```", fence + 1) + 1 :]
    elif plant == "section-deleted":
        start = lines.index("## Service dependency graph")
        planted = lines[:start] + lines[lines.index("## Contract table") :]
    else:
        planted = [*lines[:fence], "```text", *lines[fence + 1 :]]
    _write_lines(design, planted)
    run = run_b0(capsys, ws)
    assert_unmeasured(run, NO_GRAPH)
    # still printed (multi-service-specs#NFR-06)
    assert run.scan.startswith(SCAN_PREFIX)


@pytest.mark.parametrize("plant", ["edge-list", "box"])
def test_a_mermaid_line_outside_the_subset_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """multi-service-specs#TC-201"""
    ws = copy_three_service(tmp_path)
    design = spec_of(ws) / "design.md"
    lines = _lines(design)
    if plant == "edge-list":
        at = lines.index("  billing -.->|C2 v1| shipping") + 1
        new = "  orders --> billing & shipping"
    else:
        at = lines.index("sequenceDiagram", lines.index("**After**")) + 1
        new = "  box Aqua Orders"
    _write_lines(design, [*lines[:at], new, *lines[at:]])
    assert_unmeasured(run_b0(capsys, ws), f"{DESIGN}:{at + 1}:")


def drop_column(path: Path, header: str, column: str) -> int:
    """Remove `column` from the table whose header row starts with `header`, from every row
    of it; return the header's line number."""
    lines = _lines(path)
    at = next(index for index, line in enumerate(lines) if line.startswith(header))
    cells = [cell.strip() for cell in lines[at].strip().strip("|").split("|")]
    position = cells.index(column)
    index = at
    while index < len(lines) and lines[index].startswith("|"):
        parts = lines[index].strip().strip("|").split("|")
        del parts[position]
        lines[index] = "|" + "|".join(parts) + "|"
        index += 1
    _write_lines(path, lines)
    return at + 1


@pytest.mark.parametrize(
    ("document", "header", "column", "heading"),
    [
        ("design.md", "| Service |", "Wave", "## Service dependency graph"),
        ("design.md", "| Id |", "Migration steps", "## Contract table"),
        ("tasks.md", "| Stream |", "Owner session", "## Streams"),
        ("tasks.md", "| Step |", "Waits for", "## Merge and deploy order"),
    ],
    ids=[
        "services-wave",
        "contracts-migration-steps",
        "streams-owner",
        "merge-waits-for",
    ],
)
def test_a_table_without_a_required_column_is_could_not_measure(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    document: str,
    header: str,
    column: str,
    heading: str,
) -> None:
    """multi-service-specs#TC-202"""
    ws = copy_three_service(tmp_path)
    line = drop_column(spec_of(ws) / document, header, column)
    unmeasured = assert_unmeasured(run_b0(capsys, ws), f"{SPEC}/{document}:{line}:")
    assert any(heading in text and column in text for text in unmeasured), unmeasured


@pytest.mark.parametrize(
    ("cell", "broken"),
    [
        (
            "Contract test",
            C2_ROW.replace("/; written by shipping; run by billing |", "/ |"),
        ),
        ("Producer", C2_ROW.replace("| HTTP API | billing |", "| HTTP API |  |")),
    ],
    ids=["contract-test-grammar", "producer-empty"],
)
def test_a_cell_that_breaks_the_grammar_is_could_not_measure_naming_its_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], cell: str, broken: str
) -> None:
    """multi-service-specs#TC-202"""
    assert broken != C2_ROW
    ws = copy_three_service(tmp_path)
    line = plant_line(spec_of(ws) / "design.md", C2_ROW, [broken])
    unmeasured = assert_unmeasured(run_b0(capsys, ws), f"{DESIGN}:{line}:")
    assert any(cell in text for text in unmeasured), unmeasured


def _made_unreadable(path: Path) -> bool:
    """Mode 000, and whether `open()` now refuses the file: not on Windows, nor as root."""
    path.chmod(0)
    try:
        path.read_bytes()
    except PermissionError:
        return True
    return False


def test_an_unreadable_tasks_md_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-203"""
    ws = copy_three_service(tmp_path)
    tasks = spec_of(ws) / "tasks.md"
    try:
        if not _made_unreadable(tasks):
            pytest.skip(
                "open() still reads a mode-000 file here: counted, never a pass"
            )
        assert_unmeasured(run_b0(capsys, ws), TASKS)
    finally:
        tasks.chmod(stat.S_IRUSR | stat.S_IWUSR)


def test_a_tasks_md_that_cannot_be_opened_is_could_not_measure_on_every_system(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-203, in a form that runs on every system

    A folder named `tasks.md` is a path every system refuses to open as a file, with no
    privilege and as any user, so the unreadable-file answer is executed on every platform,
    where the mode-000 case above skips on Windows and as root.
    """
    ws = copy_three_service(tmp_path)
    tasks = spec_of(ws) / "tasks.md"
    tasks.unlink()
    tasks.mkdir()
    run = run_b0(capsys, ws)
    lines = assert_unmeasured(run, TASKS)
    assert any(line.startswith(f"{TASKS}: could not measure") for line in lines), lines
    assert run.scan.startswith(SCAN_PREFIX)  # still printed on every run


# --- spec-check: a run that read nothing is could not measure, never clean --------------------


def _header_only(path: Path, header: str) -> None:
    """Keep the header row and separator of the one table of `path` whose header row starts
    with `header`, and drop its data rows. It asserts there was exactly one such table and
    that it held a row, so a plant that changed nothing fails here, not as a clean run."""
    lines = _lines(path)
    heads = [at for at, line in enumerate(lines) if line.startswith(header)]
    assert len(heads) == 1, f"{header!r} starts {len(heads)} lines of {path.name}"
    body = heads[0] + 2  # past the header row and its separator
    separator = lines[body - 1] if body - 1 < len(lines) else ""
    assert separator.startswith("|") and "-" in separator, (
        f"no separator under {header!r}"
    )
    assert set(separator) <= set("|-: "), f"no separator under {header!r}"
    end = body
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    assert end > body, f"the table at {header!r} in {path.name} holds no row"
    _write_lines(path, [*lines[:body], *lines[end:]])


def _type_line_only(path: Path) -> None:
    """Keep only the first line of each `mermaid` block of `path`, its diagram type, and
    drop the rest of the block. It asserts it found a block, that no block was empty, and
    that it dropped a line, so a plant that changed nothing fails here."""
    lines = _lines(path)
    kept: list[str] = []
    blocks = 0
    at = 0
    while at < len(lines):
        kept.append(lines[at])
        opens = lines[at].startswith("```mermaid")
        at += 1
        if opens:
            blocks += 1
            assert not lines[at].startswith("```"), (
                f"an empty mermaid block in {path.name}"
            )
            kept.append(lines[at])  # the diagram's type line
            at += 1
            while not lines[at].startswith("```"):  # drop the rest, up to the fence
                at += 1
    assert blocks, f"{path.name} holds no mermaid block"
    assert len(kept) < len(lines), (
        f"{path.name}: each mermaid block holds only its type line"
    )
    _write_lines(path, kept)


def _without_task_blocks(path: Path) -> None:
    """Drop each `### Task` block of `path`, up to the next level-2 or level-3 heading. It
    asserts it dropped at least one."""
    kept: list[str] = []
    dropped = 0
    inside = False
    for line in _lines(path):
        if line.startswith("### Task"):
            dropped += 1
            inside = True
        elif line.startswith(("## ", "### ")):
            inside = False
        if not inside:
            kept.append(line)
    assert dropped, f"{path.name} holds no task block"
    _write_lines(path, kept)


def test_a_workspace_run_that_read_no_repository_and_found_nothing_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-631

    The control is the clean workspace run (multi-service-specs#TC-327). The plant leaves the
    team map no row and the workspace no repository, so the run reads nothing and finds
    nothing: it said clean, and now says it could not measure, naming the empty input.
    """
    ws = copy_three_service(tmp_path)
    control = run_spec_check(capsys, "--workspace", str(ws))
    assert control.code == 0, control.out
    for child in CHILDREN:
        _remove_tree(ws / child)
    _header_only(ws / MAP_FILE, "| Service |")
    run = run_spec_check(capsys, "--workspace", str(ws))
    assert_unmeasured(run, "holds no service repository")
    assert run.scan == (
        "--- spec-check: 0 blocker(s), 0 major(s); read 0 services, 0 contracts, "
        "0 flow messages, 0 tasks, 0 briefs, 0 workspace repositories ---"
    )
    assert WORKSPACE_ONLY not in run.lines


def test_a_spec_run_that_read_no_service_and_found_nothing_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-632

    The plant empties the spec: every table keeps its header, every diagram its type line,
    and no task block and no brief is left, while the workspace keeps its four repositories.
    """
    ws = copy_three_service(tmp_path)
    assert_clean(run_b0(capsys, ws))
    spec = spec_of(ws)
    _header_only(spec / "design.md", "| Service |")
    _header_only(spec / "design.md", "| Id |")
    _type_line_only(spec / "design.md")
    _without_task_blocks(spec / "tasks.md")
    _header_only(spec / "tasks.md", "| Stream |")
    _header_only(spec / "tasks.md", "| Step |")
    shutil.rmtree(spec / "briefs")
    run = run_b0(capsys, ws)
    assert_unmeasured(run, DESIGN, "lists no service")
    assert run.scan.endswith(
        "read 0 services, 0 contracts, 0 flow messages, 0 tasks, 0 briefs, "
        "4 workspace repositories ---"
    )
    assert not any(line.startswith("non-service participants") for line in run.lines)


def test_an_empty_services_table_with_findings_keeps_them_and_exit_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-633

    A run that read no service but found something prints what it found and exits 1: the
    could-not-measure rule asks only for a run with no finding.
    """
    ws = copy_three_service(tmp_path)
    assert_clean(run_b0(capsys, ws))
    _header_only(spec_of(ws) / "design.md", "| Service |")
    run = run_b0(capsys, ws)
    assert run.code == 1, run.out
    assert not any("could not measure" in line for line in run.lines), run.out
    assert_kinds("multi-service-specs#TC-633", run.findings)
    assert "read 0 services, " in run.scan


def test_team_map_rows_with_no_repository_keep_their_findings_and_exit_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-634

    The same plant as the workspace case above, with the team map's rows kept: each row now
    names a folder that holds no repository, so the run found something and exits 1.
    """
    ws = copy_three_service(tmp_path)
    control = run_spec_check(capsys, "--workspace", str(ws))
    assert control.code == 0, control.out
    for child in CHILDREN:
        _remove_tree(ws / child)
    run = run_spec_check(capsys, "--workspace", str(ws))
    assert run.code == 1, run.out
    assert sorted((p.severity, p.kind, p.subject) for p in run.findings) == [
        ("MAJOR", "row-without-folder", name)
        for name in ("billing", "orders", "payments", "shipping")
    ]
    assert_kinds("multi-service-specs#TC-634", run.findings)
    assert run.scan.endswith(", 0 workspace repositories ---")
    assert run.lines[-1] == WORKSPACE_ONLY


SINGLE_REPOSITORY_DESIGN = [
    "# Design: order-history",
    "",
    "## Technical approach",
    "",
    "orders gains an order-history endpoint and the table behind it.",
]


def _no_verdict_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> Run:
    ws = copy_three_service(tmp_path)
    _write_lines(spec_of(ws) / "design.md", [*SINGLE_REPOSITORY_DESIGN, *extra])
    return run_b0(capsys, ws)


def test_a_single_repository_design_gets_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-204"""
    run = _no_verdict_run(tmp_path, capsys, [])
    assert run.code == 2
    assert NO_VERDICT in run.lines
    assert "could not measure" not in run.out + run.err
    assert_no_finding(run)


def test_the_three_headings_inside_a_fence_get_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-205"""
    fenced = [
        "",
        "```markdown",
        "## Service dependency graph",
        "",
        "| Service | Role | Wave |",
        "|---|---|---|",
        "| orders | touched | 1 |",
        "",
        "## Contract table",
        "",
        "## Cross-service flows",
        "```",
    ]
    single = _no_verdict_run(tmp_path / "single", capsys, [])
    assert single.code == 2 and NO_VERDICT in single.lines
    assert _no_verdict_run(tmp_path / "fenced", capsys, fenced) == single


@pytest.mark.parametrize("argument", ["workspace", "spec"])
def test_a_relative_path_argument_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    argument: str,
) -> None:
    """multi-service-specs#TC-206"""
    ws = copy_three_service(tmp_path)
    # Process state, not code: the working directory is set so that the relative value would
    # reach the clean fixture, so only the refusal can make this run exit 2.
    if argument == "workspace":
        monkeypatch.chdir(tmp_path)
        argv = ["--workspace", ws.name, "--spec", str(spec_of(ws))]
    else:
        monkeypatch.chdir(ws)
        argv = ["--workspace", str(ws), "--spec", SPEC]
    assert_unmeasured(run_spec_check(capsys, *argv), f"--{argument}")
    # Control: the same run with absolute paths is clean.
    assert run_b0(capsys, ws).code == 0


def test_a_run_without_workspace_is_refused_by_the_parser(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-207"""
    ws = copy_three_service(tmp_path)
    with pytest.raises(SystemExit) as stopped:
        main(["spec-check", "--spec", str(spec_of(ws))])
    assert stopped.value.code == 2
    err = capsys.readouterr().err
    assert "--workspace" in err and "required" in err, err
    assert "invalid choice" not in err


# --- spec-check: read-only, inside the workspace, no file content printed --------------------


def _hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@pytest.mark.parametrize("copy", ["clean", "multi-service-specs#TC-179"])
def test_a_run_changes_no_byte_of_the_workspace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], copy: str
) -> None:
    """multi-service-specs#TC-210"""
    ws = copy_three_service(tmp_path)
    heading = (
        plant_task_6(spec_of(ws))[0] if copy == "multi-service-specs#TC-179" else None
    )
    before = _hashes(ws)
    run = run_b0(capsys, ws)
    assert _hashes(ws) == before
    if heading is None:
        assert run.code == 0, run.out
    else:
        # Positive precondition: multi-service-specs#TC-179's run printed its finding.
        assert run.findings == [
            Printed(TASKS, heading, "BLOCKER", "task-repo-not-node", "payments")
        ]
        assert_kinds("multi-service-specs#TC-210", run.findings)


def test_no_file_content_beyond_ids_and_names_is_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-211"""
    ws = copy_three_service(tmp_path)
    line = plant_line(
        spec_of(ws) / "design.md",
        "  orders->>billing: C1 v2 OrderPlaced",
        ["  orders->>billing: OrderPlaced SENTINEL-c0ffee"],
    )
    run = run_b0(capsys, ws)
    assert run.code == 1, run.out
    assert run.findings == [
        Printed(
            DESIGN, line, "BLOCKER", "message-without-contract", "orders -> billing"
        )
    ]
    assert_kinds("multi-service-specs#TC-211", run.findings)
    assert "SENTINEL-c0ffee" not in run.out + run.err


def test_a_brief_that_resolves_outside_the_workspace_is_never_opened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-212"""
    ws = copy_three_service(tmp_path)
    brief = spec_of(ws) / "briefs" / "S3-billing.md"
    shown = f"{SPEC}/briefs/S3-billing.md"
    outside = tmp_path / "outside" / "S3-billing.md"
    outside.parent.mkdir()
    _write_lines(
        outside,
        [
            "- Repository: ledger" if line == "- Repository: billing" else line
            for line in _lines(brief)
        ],
    )
    # Control first: the same file copied into briefs/ is read, and names ledger.
    shutil.copyfile(outside, brief)
    control = run_b0(capsys, ws)
    assert control.findings == [
        Printed(
            shown,
            line_of(brief, "## Service"),
            "BLOCKER",
            "brief-service-unknown",
            "ledger",
        )
    ]
    assert_kinds("multi-service-specs#TC-212 control", control.findings)
    brief.unlink()
    try:
        brief.symlink_to(outside)
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")
    run = run_b0(capsys, ws)
    assert run.code == 1, run.out
    assert run.findings == [
        Printed(shown, 1, "BLOCKER", "path-outside-workspace", shown)
    ]
    assert_kinds("multi-service-specs#TC-212", run.findings)
    assert "ledger" not in run.out + run.err
    assert ", 3 briefs, " in run.scan


def test_a_brief_that_is_a_link_leading_out_is_path_outside_workspace_on_every_system(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-212, in a form that runs on every system

    A brief that is a link to a folder outside the workspace stays inside it as written and
    leaves it once the link is resolved, so only the guard's second step turns it away. A
    directory link needs no privilege on Windows (a junction), so that step is executed on
    every platform, where the file symlink above skips without the privilege.
    """
    ws = copy_three_service(tmp_path)
    brief = spec_of(ws) / "briefs" / "S3-billing.md"
    shown = f"{SPEC}/briefs/S3-billing.md"
    outside = tmp_path / "outside" / "S3-billing.md"
    outside.mkdir(parents=True)
    brief.unlink()
    _link_to(brief, outside)
    run = run_b0(capsys, ws)
    assert run.code == 1, run.out
    assert run.findings == [
        Printed(shown, 1, "BLOCKER", "path-outside-workspace", shown)
    ]
    assert_kinds("multi-service-specs#TC-212", run.findings)
    assert ", 3 briefs, " in run.scan


def test_a_spec_folder_outside_the_workspace_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-213"""
    ws = copy_three_service(tmp_path)
    elsewhere = tmp_path / "elsewhere" / SLUG
    shutil.copytree(spec_of(ws), elsewhere)
    plant_task_6(elsewhere)
    run = run_spec_check(capsys, "--workspace", str(ws), "--spec", str(elsewhere))
    assert_unmeasured(run, "--spec")
    assert "payments" not in run.out + run.err


def test_a_spec_folder_that_is_a_link_leading_out_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-213, with the folder outside reached through a link

    `--spec` names a path inside the workspace that leads out once the link is resolved, so
    only the guard's second step refuses it, and the copy outside is never read.
    """
    ws = copy_three_service(tmp_path)
    spec = spec_of(ws)
    elsewhere = tmp_path / "elsewhere" / SLUG
    elsewhere.parent.mkdir()
    shutil.move(spec, elsewhere)
    plant_task_6(elsewhere)
    _link_to(spec, elsewhere)
    run = run_b0(capsys, ws)
    assert_unmeasured(run, "--spec")
    assert "payments" not in run.out + run.err


# --- spec-check --flows: a flow document's contract ids against the contract table ---------


def _hops(path: Path) -> int:
    """`contract:` occurrences outside fenced blocks, counted with this test's own pattern."""
    count, fenced = 0, False
    for line in _lines(path):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced:
            count += line.count("contract:")
    return count


def _flows(ws: Path) -> list[str]:
    return ["--flows", str(ws / ORDER_PLACED), "--flows", str(ws / INVOICE_ON_ORDER)]


def test_only_a_hops_id_is_compared_and_a_fenced_hop_is_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-506"""
    ws = copy_three_service(tmp_path)
    document = ws / ORDER_PLACED
    lines = _lines(document)
    step = next(
        index
        for index, line in enumerate(lines)
        if line.startswith("| 3 |") and HOP_C1 in line
    )
    lines[step] = lines[step].replace(HOP_C1, "`contract: C1 v9 -> payments`")
    _write_lines(document, [*lines, "", "```text", "contract: C9 v1 -> billing", "```"])
    counts = [_hops(ws / name) for name in (ORDER_PLACED, INVOICE_ON_ORDER)]
    assert all(counts), counts  # the empty-population guard
    run = run_b0(capsys, ws, *_flows(ws))
    assert run.code == 0, run.out
    assert_no_finding(run)
    assert run.scan.endswith(f", 2 flow documents, {sum(counts)} hops ---"), run.scan


@pytest.mark.parametrize("where", ["path-step", "prose"])
def test_a_contract_id_the_table_does_not_define_is_unknown_contract(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], where: str
) -> None:
    """multi-service-specs#TC-507"""
    ws = copy_three_service(tmp_path)
    document = ws / ORDER_PLACED
    lines = _lines(document)
    hop = "contract: C9 v1 -> billing"
    if where == "path-step":
        at = next(i for i, line in enumerate(lines) if line.startswith("| OP-01 |"))
        lines[at] = lines[at].replace(HOP_C1, f"`{hop}`")
        assert hop in lines[at]
        _write_lines(document, lines)
        line = at + 1
    else:
        _write_lines(document, [*lines, "", hop])
        line = line_of(document, hop)
    run = run_b0(capsys, ws, *_flows(ws))
    assert run.code == 1, run.out
    assert run.findings == [
        Printed(ORDER_PLACED, line, "BLOCKER", "unknown-contract", "C9")
    ]
    assert_kinds("multi-service-specs#TC-507", run.findings)


def test_a_relative_flows_argument_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-508"""
    ws = copy_three_service(tmp_path)
    run = run_b0(capsys, ws, "--flows", ORDER_PLACED)
    unmeasured = assert_unmeasured(run, "--flows")
    assert any(ORDER_PLACED in line for line in unmeasured), unmeasured


@pytest.mark.parametrize("row", ["absent", "no-spec", "outside"])
def test_a_flows_document_spec_check_cannot_read_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """multi-service-specs#TC-509"""
    ws = copy_three_service(tmp_path)
    if row == "absent":
        absent = "orders/docs/flows/absent.md"
        run = run_b0(capsys, ws, "--flows", str(ws / absent))
        assert_unmeasured(run, absent)
    elif row == "no-spec":
        run = run_spec_check(
            capsys, "--workspace", str(ws), "--flows", str(ws / ORDER_PLACED)
        )
        assert_unmeasured(run, "--flows needs --spec")
    else:
        # A copy of multi-service-specs#TC-507's planted document, which names C9 if it is ever read.
        outside = tmp_path / "outside" / "order-placed.md"
        outside.parent.mkdir()
        _write_lines(
            outside, [*_lines(ws / ORDER_PLACED), "", "contract: C9 v1 -> billing"]
        )
        run = run_b0(capsys, ws, "--flows", str(outside))
        unmeasured = assert_unmeasured(run, "--flows")
        # The refusal names the document and says it is not opened; the folder holding it is
        # also called `outside`, so that word alone would pass for any path.
        assert any(
            "order-placed.md" in line and "it is not opened" in line
            for line in unmeasured
        ), unmeasured
    assert "unknown-contract" not in run.out


# --- spec-check prints no control character from a file it reads ----------------------------


def test_a_value_with_a_control_character_prints_as_unprintable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-610"""
    # Guard: multi-service-specs#TC-179's plant with a printable name prints its finding, so the line below
    # comes from the value.
    printable = copy_three_service(tmp_path / "printable")
    heading, _ = plant_task_6(spec_of(printable))
    assert run_b0(capsys, printable).findings == [
        Printed(TASKS, heading, "BLOCKER", "task-repo-not-node", "payments")
    ]
    ws = copy_three_service(tmp_path / "escaped")
    heading, _ = plant_task_6(spec_of(ws), "pay\x1bments")
    run = run_b0(capsys, ws)
    assert run.code != 0
    assert "\x1b" not in run.out + run.err
    cited = [
        int(match[1])
        for match in re.finditer(
            rf"{re.escape(TASKS)}:([0-9]+): unprintable value", run.out
        )
    ]
    # Task 6's block runs from its heading to its Stream bullet, five lines below.
    assert cited and all(heading <= number <= heading + 5 for number in cited), run.out
    assert_kinds("multi-service-specs#TC-610", run.findings)


# --- spec-check: duplicate-id in every master table ----------------------------------------


DUPLICATED_ROWS = {
    "services": ("design.md", "| billing | touched | 2 |", "billing"),
    "contracts": ("design.md", C2_ROW, "C2"),
    "streams": ("tasks.md", "| S2 | session-orders | not started | S1 |", "S2"),
    "team-map": (MAP_FILE.as_posix(), TEAM_ROWS["billing"], "billing"),
}


@pytest.mark.parametrize("table", [*DUPLICATED_ROWS, "task-ids"])
def test_a_key_in_two_rows_of_a_master_table_is_a_duplicate_id_blocker(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], table: str
) -> None:
    """multi-service-specs#TC-129"""
    ws = copy_three_service(tmp_path)
    if table == "task-ids":
        tasks = spec_of(ws) / "tasks.md"
        lines = _lines(tasks)
        start = lines.index("### Task 3: Move billing's invoices to C1 v2")
        end = lines.index("### Task 4: Move shipping's labels to C1 v2")
        _write_lines(tasks, [*lines[:end], *lines[start:end], *lines[end:]])
        shown, (first, second), key = TASKS, (start + 1, end + 1), "Task 3"
    else:
        document, row, key = DUPLICATED_ROWS[table]
        in_spec = table != "team-map"
        path = spec_of(ws) / document if in_spec else ws / document
        shown = f"{SPEC}/{document}" if in_spec else document
        first, second = repeat_line(path, row)
    run = run_b0(capsys, ws)
    assert run.code == 1, run.out
    assert run.findings == [
        Printed(
            shown, second, "BLOCKER", "duplicate-id", f"{key} (first at line {first})"
        )
    ]
    assert_kinds("multi-service-specs#TC-129", run.findings)


def test_a_repeated_merge_step_is_a_duplicate_id_keyed_by_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-130"""
    ws = copy_three_service(tmp_path)
    first, second = repeat_line(
        spec_of(ws) / "tasks.md",
        "| 2 | orders#41 | orders | S2 | add C1@v2 | orders#40 |",
    )
    run = run_b0(capsys, ws)
    assert run.code == 1, run.out
    assert run.findings == [
        Printed(
            TASKS, second, "BLOCKER", "duplicate-id", f"Step 2 (first at line {first})"
        )
    ]
    assert_kinds("multi-service-specs#TC-130", run.findings)


def test_a_repeated_team_map_row_is_major_in_a_workspace_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-131"""
    ws = copy_three_service(tmp_path)
    first, second = repeat_line(ws / MAP_FILE, TEAM_ROWS["billing"])
    run = run_spec_check(capsys, "--workspace", str(ws))
    assert run.code == 1, run.out
    assert run.findings == [
        Printed(
            MAP_FILE.as_posix(),
            second,
            "MAJOR",
            "duplicate-id",
            f"billing (first at line {first})",
        )
    ]
    assert_kinds("multi-service-specs#TC-131", run.findings)


# --- spec-check: the workspace scan, the team map against the child repositories -----------


def test_a_repository_with_no_team_map_row_is_repo_unmapped(tmp_path: Path) -> None:
    """multi-service-specs#TC-320"""
    ws = copy_three_service(tmp_path)
    assert (
        found(spec_check.check(ws)) == []
    )  # the guard: the clean copy (multi-service-specs#TC-327)
    remove_team_row(ws / MAP_FILE, "payments")
    assert (ws / "payments" / ".git").is_dir()
    assert (ws / "payments" / "AGENTS.md").is_file()
    report = spec_check.check(ws)
    assert found(report) == [("repo-unmapped", "payments", "MAJOR")]
    assert_kinds("multi-service-specs#TC-320", report.findings)


@pytest.mark.parametrize("plant", ["ledger-row", "Billing-row"])
def test_a_team_map_row_with_no_folder_is_row_without_folder(
    tmp_path: Path, plant: str
) -> None:
    """multi-service-specs#TC-321"""
    ws = copy_three_service(tmp_path)
    assert found(spec_check.check(ws)) == []
    map_file = ws / MAP_FILE
    if plant == "ledger-row":
        add_ledger_row(map_file)
        case, expected = (
            "multi-service-specs#TC-321a",
            [("row-without-folder", "ledger", "MAJOR")],
        )
    else:
        renamed = TEAM_ROWS["billing"].replace("| billing |", "| Billing |", 1)
        plant_line(map_file, TEAM_ROWS["billing"], [renamed])
        # A Service matches its folder name exactly, on every file system
        # (multi-service-specs#CL-36).
        case, expected = (
            "multi-service-specs#TC-321b",
            [
                ("repo-unmapped", "billing", "MAJOR"),
                ("row-without-folder", "Billing", "MAJOR"),
            ],
        )
    report = spec_check.check(ws)
    assert sorted(found(report)) == sorted(expected)
    assert_kinds(case, report.findings)


def test_a_scan_of_the_specs_repository_alone_is_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-36: started on the specs repository, with a spec and without one, the
    check names the folder to give and no service; started there, it finds nothing wrong."""
    ws = copy_three_service(tmp_path)
    spec = to_specs_layout(ws)
    for flags in ((), ("--spec", str(spec))):
        assert main(["spec-check", "--workspace", str(ws / "specs"), *flags]) == 2
        said = capsys.readouterr().out
        assert "row-without-folder" not in said
        assert "the folder above specs" in said and "--workspace" in said
        assert main(["spec-check", "--workspace", str(ws), *flags]) == 0
        capsys.readouterr()


def test_the_specs_repository_is_never_a_service(tmp_path: Path) -> None:
    """multi-service-specs#TC-322"""
    ws = copy_three_service(tmp_path)
    to_specs_layout(ws)
    assert found(spec_check.check(ws)) == []
    remove_team_row(ws / "specs" / MAP_FILE, "payments")
    report = spec_check.check(ws)
    # payments' finding shows the scan visited the children; none names specs.
    assert found(report) == [("repo-unmapped", "payments", "MAJOR")]
    assert_kinds("multi-service-specs#TC-322", report.findings)


def test_only_repositories_directly_inside_the_workspace_are_services(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-323"""
    ws = copy_three_service(tmp_path)
    (ws / "notes").mkdir()
    (ws / "tools" / "archive").mkdir(parents=True)
    git_init(ws / "tools" / "archive")
    assert found(spec_check.check(ws)) == []
    # Guard: the same copy with payments' row also removed gives exactly multi-service-specs#TC-320's finding.
    remove_team_row(ws / MAP_FILE, "payments")
    report = spec_check.check(ws)
    assert found(report) == [("repo-unmapped", "payments", "MAJOR")]
    assert_kinds("multi-service-specs#TC-323", report.findings)


@pytest.mark.parametrize("plant", ["payments-row-removed", "ledger-row-added"])
def test_a_mismatch_the_change_does_not_touch_is_major_in_a_spec_run(
    tmp_path: Path, plant: str
) -> None:
    """multi-service-specs#TC-324"""
    ws = copy_three_service(tmp_path)
    if plant == "payments-row-removed":
        remove_team_row(ws / MAP_FILE, "payments")
        case, expected = (
            "multi-service-specs#TC-324a",
            [("repo-unmapped", "payments", "MAJOR")],
        )
    else:
        add_ledger_row(ws / MAP_FILE)
        case, expected = (
            "multi-service-specs#TC-324b",
            [("row-without-folder", "ledger", "MAJOR")],
        )
    report = spec_check.check(ws, spec_of(ws))
    assert found(report) == expected
    assert_kinds(case, report.findings)


@pytest.mark.parametrize("role", ["touched", "party"])
def test_repo_unmapped_is_a_blocker_when_the_change_touches_the_repository(
    tmp_path: Path, role: str
) -> None:
    """multi-service-specs#TC-325"""
    ws = copy_three_service(tmp_path)
    remove_team_row(ws / MAP_FILE, "billing")
    if role == "party":
        plant_line(
            spec_of(ws) / "design.md",
            "| billing | touched | 2 |",
            ["| billing | party | 2 |"],
        )
    report = spec_check.check(ws, spec_of(ws))
    # A graph node, touched or party, is touched by the change (multi-service-specs#CL-34);
    # the exact set this plant fires by nature is multi-service-specs#TC-181's.
    assert [
        (finding.subject, finding.severity)
        for finding in report.findings
        if finding.kind == "repo-unmapped"
    ] == [("billing", "BLOCKER")]


def test_a_touched_row_whose_folder_is_missing_is_a_blocker(tmp_path: Path) -> None:
    """multi-service-specs#TC-326"""
    ws = copy_three_service(tmp_path)
    _remove_tree(ws / "billing")
    report = spec_check.check(ws, spec_of(ws))
    assert found(report) == [("row-without-folder", "billing", "BLOCKER")]
    assert_kinds("multi-service-specs#TC-326", report.findings)


@pytest.mark.parametrize("plant", ["ledger-row", "folder-removed"])
def test_row_without_folder_is_printed_at_its_team_map_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """multi-service-specs#TC-321, multi-service-specs#TC-326

    The finding is printed at the team-map row it is about, not at the block's begin marker,
    in a workspace run (Major) and in a spec run (Blocker): the cases above read the findings
    through `found`, which drops the file and the line.
    """
    ws = copy_three_service(tmp_path)
    map_file = ws / MAP_FILE
    if plant == "ledger-row":
        add_ledger_row(map_file)
        run = run_spec_check(capsys, "--workspace", str(ws))
        expected = Printed(
            MAP_FILE.as_posix(),
            line_of(map_file, LEDGER_ROW),
            "MAJOR",
            "row-without-folder",
            "ledger",
        )
    else:
        _remove_tree(ws / "billing")
        run = run_b0(capsys, ws)
        expected = Printed(
            MAP_FILE.as_posix(),
            line_of(map_file, TEAM_ROWS["billing"]),
            "BLOCKER",
            "row-without-folder",
            "billing",
        )
    assert run.code == 1, run.out
    assert run.findings == [expected], run.out
    assert expected.line != line_of(map_file, TEAM_MAP_BEGIN)  # the two places differ


def test_a_workspace_run_prints_its_scan_surface_and_says_no_spec_was_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-327"""
    ws = copy_three_service(tmp_path)
    shutil.rmtree(ws / ".specs")
    repositories = sorted(
        child.name for child in ws.iterdir() if (child / ".git").is_dir()
    )
    assert repositories == sorted(CHILDREN)
    run = run_spec_check(capsys, "--workspace", str(ws))
    assert (run.code, run.lines) == (
        0,
        [
            "--- spec-check: 0 blocker(s), 0 major(s); read 0 services, 0 contracts, "
            f"0 flow messages, 0 tasks, 0 briefs, {len(repositories)} workspace "
            f"repositories; freshness: {len(repositories)} unchanged, "
            "0 changed since read, 0 unknown ---",
            SENTENCE,
            WORKSPACE_ONLY,
        ],
    )


def test_a_workspace_run_with_a_finding_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-328. The finding's note says that a folder with no row may be no
    service, and what gives a service its row."""
    ws = copy_three_service(tmp_path)
    remove_team_row(ws / MAP_FILE, "payments")
    run = run_spec_check(capsys, "--workspace", str(ws))
    assert run.code == 1, run.out
    printed = [line for line in run.lines if SEVERITY_TOKEN_RE.search(line)]
    assert len(printed) == 1 and printed[0].endswith("MAJOR repo-unmapped: payments")
    assert run.lines[run.lines.index(printed[0]) + 1] == note_line(NO_ROW), run.out
    assert "0 blocker(s), 1 major(s)" in run.scan
    assert "4 workspace repositories" in run.scan
    assert_kinds("multi-service-specs#TC-328", run.findings)


@pytest.mark.parametrize(
    "stop", ["relative-workspace", "flows-without-spec", "no-team-map"]
)
def test_a_run_that_stopped_before_its_scan_does_not_say_a_workspace_scan_ran(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], stop: str
) -> None:
    """multi-service-specs#C-308

    The scan-surface line is printed on every run. The line below it says that no spec was
    given and the workspace scan ran alone, which is untrue of a run that stopped before
    its scan did.
    """
    ws = copy_three_service(tmp_path)
    # Control: a workspace run that completes says so.
    assert run_spec_check(capsys, "--workspace", str(ws)).lines[-1] == WORKSPACE_ONLY
    if stop == "relative-workspace":
        run = run_spec_check(capsys, "--workspace", ws.name)
    elif stop == "flows-without-spec":
        flows = str(ws / ORDER_PLACED)
        run = run_spec_check(capsys, "--workspace", str(ws), "--flows", flows)
    else:
        drop_team_map(ws)
        run = run_spec_check(capsys, "--workspace", str(ws))
    assert run.code == 2, run.out
    assert WORKSPACE_ONLY not in run.lines
    assert run.scan.startswith(SCAN_PREFIX)


@pytest.mark.parametrize(
    ("stop", "read"),
    [
        (
            "no-flows-section",
            "3 services, 2 contracts, 0 flow messages, 0 tasks, 0 briefs, "
            "4 workspace repositories",
        ),
        (
            "no-flowchart",
            "3 services, 0 contracts, 0 flow messages, 0 tasks, 0 briefs, "
            "4 workspace repositories",
        ),
        (
            "no-team-map",
            "0 services, 0 contracts, 0 flow messages, 0 tasks, 0 briefs, "
            "4 workspace repositories",
        ),
    ],
)
def test_the_scan_surface_counts_what_was_read_before_the_run_stopped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], stop: str, read: str
) -> None:
    """multi-service-specs#C-117

    Each count is set as soon as its input has been read, so a run that stops later still
    says what it read: the tables of a design with no flows section, the Services table of a
    design with no flowchart, and the child repositories whose AGENTS.md files were searched
    for a team map that is not there.
    """
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    lines = _lines(design)
    if stop == "no-flows-section":
        _write_lines(design, lines[: lines.index("## Cross-service flows")])
    elif stop == "no-flowchart":
        fence = lines.index("```mermaid")
        _write_lines(design, lines[:fence] + lines[lines.index("```", fence + 1) + 1 :])
    else:
        drop_team_map(ws)
    run = run_b0(capsys, ws)
    assert run.code == 2, run.out
    assert run.scan == f"{SCAN_PREFIX}0 blocker(s), 0 major(s); read {read} ---"


# --- spec-check and brief-check on both layouts of the team map -----------------------------
# The table and the overview sit in `<tracked location>/.ai/team-map.md`, and `AGENTS.md` keeps a
# pointer, a `team-map` block with no table (team-map-on-demand-lookup#D-07, #D-08). B0 holds that
# new layout, as the fixture stores it (team-map-on-demand-lookup#R1, the operator's answer to
# #Q-04), so every case above runs on it; the cases below run both checks on B0, on each place the
# one search may find a map, and on B0O, the old layout `to_old_layout` builds on a copy, where a
# case runs on both layouts.

# The table reader's reasons (`spec_tables.read_table`), which both checks print unchanged.
TABLE_FAULTS = {
    "no-table": "no table under the team-map block",
    "second-table": "a second table under the team-map block",
    "no-owner": "the table under the team-map block has no Owner column",
    "six-cells": "a row of the table under the team-map block has 6 cells, its header 7",
}


def copy_s1(tmp_path: Path) -> Path:
    """team-map-on-demand-lookup#TC-20's S1, a move stopped after the map file: B0O, its table
    still in `AGENTS.md`, and beside it the map file as the fixture stores it, which is what
    the move writes, so the two tables are identical."""
    ws = copy_three_service(tmp_path)
    to_old_layout(ws)
    (ws / MAP_FILE).parent.mkdir()
    shutil.copyfile(THREE_SERVICE / MAP_FILE, ws / MAP_FILE)
    return ws


def run_brief_check_on(
    capsys: pytest.CaptureFixture[str], ws: Path, brief: Path
) -> Run:
    """`brief-check <brief> --workspace <ws>` in process. A parser's refusal is caught and its
    code kept, so a case reads what was printed rather than ending at argparse."""
    try:
        code = main(["brief-check", str(brief), "--workspace", str(ws)])
    except SystemExit as stopped:
        code = stopped.code if isinstance(stopped.code, int) else 2
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def run_both_checks(
    capsys: pytest.CaptureFixture[str], ws: Path, spec: Path | None = None
) -> dict[str, Run]:
    """spec-check in the B0 form and brief-check on the billing brief, both on `ws`; `spec` is
    the spec folder, B0's in the parent layout when None."""
    folder = spec_of(ws) if spec is None else spec
    return {
        "spec-check": run_spec_check(
            capsys, "--workspace", str(ws), "--spec", str(folder)
        ),
        "brief-check": run_brief_check_on(capsys, ws, folder / "briefs" / BRIEFS[2]),
    }


def names_path(line: str, path: str) -> bool:
    """Whether `line` names `path` as a whole path, not only as the end of a longer one
    (`AGENTS.md` inside `billing/AGENTS.md`, `.ai/team-map.md` inside `specs/.ai/...`)."""
    return re.search(rf"(?<![\w/.-]){re.escape(path)}", line) is not None


def assert_one_stop(run: Run, *named: str, at: str | None = None) -> str:
    """Exit 2 and exactly one could-not-measure line, which starts `<at>: could not measure: `
    when `at` is given and names each of `named` as a whole path; no finding, no table row and
    no parser text. Returns that line. Each message holds the whole output, whose scan line
    says which check printed it."""
    assert run.code == 2, f"exit {run.code}: {run.out!r} {run.err!r}"
    assert_no_finding(run)
    stops = [line for line in run.lines if "could not measure: " in line]
    assert len(stops) == 1, f"not one could-not-measure line: {run.out!r}"
    line = stops[0]
    if at is not None:
        assert line.startswith(f"{at}: could not measure: "), (at, run.out)
    for name in named:
        assert names_path(line, name), f"{name!r} is not named in {run.out!r}"
    assert not [text for text in run.lines if text.lstrip().startswith("|")], run.out
    assert "invalid choice" not in run.err and "usage:" not in run.err, run.err
    return line


def table_lines(path: Path) -> list[str]:
    """The lines of the one table of `path`: header, delimiter and rows."""
    found = [line for line in _lines(path) if line.startswith("|")]
    assert len(found) >= 2, f"no table in {path.name}"
    return found


def plant_table_fault(path: Path, fault: str) -> str:
    """Plant `fault`, a key of `TABLE_FAULTS`, in the one table of `path`. Returns what a
    could-not-measure line about it holds after the file's name, `<line>: could not measure:
    <reason>`, the line read from the planted file."""
    header, delimiter, *rows = table_lines(path)
    if fault == "no-table":
        _write_lines(path, [line for line in _lines(path) if not line.startswith("|")])
        at = line_of(path, TEAM_MAP_BEGIN)
    elif fault == "second-table":
        plant_line(path, rows[-1], [rows[-1], "", header, delimiter])
        at = line_of(path, rows[-1]) + 2
    elif fault == "no-owner":
        without = [
            "| " + " | ".join(cells[:1] + cells[2:]) + " |"
            for cells in (_row_cells(line) for line in (header, delimiter, *rows))
        ]
        for line, planted in zip((header, delimiter, *rows), without, strict=True):
            plant_line(path, line, [planted])
        at = line_of(path, without[0])
    else:
        cells = _row_cells(rows[1])
        at = plant_line(path, rows[1], ["| " + " | ".join(cells[:6]) + " |"])
    return f"{at}: could not measure: {TABLE_FAULTS[fault]}"


def add_team_column(path: Path, name: str, value: str) -> None:
    """A column `name` at the end of the one table of `path`, `value` in every row."""
    header, delimiter, *rows = table_lines(path)
    plant_line(path, header, [f"{header} {name} |"])
    plant_line(path, delimiter, [f"{delimiter}---|"])
    for row in rows:
        plant_line(path, row, [f"{row} {value} |"])


@pytest.mark.parametrize("layout", ["new", "old"])
def test_each_layout_is_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-on-demand-lookup#TC-63: B0 in the B0 form, as multi-service-specs#TC-175 runs it,
    and its old-layout half on B0O."""
    ws = copy_three_service(tmp_path)
    if layout == "old":
        to_old_layout(ws)
    assert (ws / MAP_FILE).is_file() == (layout == "new")
    run = run_b0(capsys, ws)
    assert (run.code, run.lines, run.err) == (0, [CLEAN_SCAN, PARTICIPANTS], "")


@pytest.mark.parametrize(
    "plant", ["payments-row-removed", "ledger-row-added", "billing-row-repeated"]
)
@pytest.mark.parametrize("layout", ["new", "old"])
def test_a_finding_about_the_map_is_printed_in_the_file_that_holds_the_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, plant: str
) -> None:
    """team-map-on-demand-lookup#TC-64: a workspace run on B0 prints each finding about the
    map at `.ai/team-map.md` and its line, and on B0O, the old layout, at `AGENTS.md` (its
    rows are the retired TC-66's). Each layout is clean before its plant."""
    ws = copy_three_service(tmp_path)
    table = ws / MAP_FILE if layout == "new" else to_old_layout(ws)
    shown = MAP_SHOWN if layout == "new" else "AGENTS.md"
    clean = run_spec_check(capsys, "--workspace", str(ws))
    # The old layout keeps no digests: its clean run says so first and exits 2
    # (team-map-provenance#AC-18 row 3).
    code = 0 if layout == "new" else 2
    assert (clean.code, clean.findings, clean.lines[-1]) == (code, [], WORKSPACE_ONLY)
    if layout == "old":
        old_layout = reason_text(provenance.Reason.OLD_LAYOUT)
        services = "orders, billing, shipping, payments"
        first = could_not_measure((services, old_layout), file=shown)
        assert clean.lines[0] == first, clean.out
    if plant == "payments-row-removed":
        remove_team_row(table, "payments")
        expected = Printed(
            shown, line_of(table, TEAM_MAP_BEGIN), "MAJOR", "repo-unmapped", "payments"
        )
    elif plant == "ledger-row-added":
        add_ledger_row(table)
        expected = Printed(
            shown,
            line_of(table, LEDGER_ROW),
            "MAJOR",
            "row-without-folder",
            "ledger",
        )
    else:
        first, second = repeat_line(table, TEAM_ROWS["billing"])
        expected = Printed(
            shown, second, "MAJOR", "duplicate-id", f"billing (first at line {first})"
        )
    run = run_spec_check(capsys, "--workspace", str(ws))
    assert run.code == 1, run.out
    assert run.findings == [expected], run.out


@pytest.mark.parametrize("fault", list(TABLE_FAULTS))
def test_an_unreadable_table_in_the_map_file_stops_both_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fault: str
) -> None:
    """team-map-on-demand-lookup#TC-12 (its spec-check and brief-check rows): B0, one fault in
    the map file's table; each check stops at the map file's line with the reader's reason,
    and no file changes."""
    ws = copy_three_service(tmp_path)
    expected = f"{MAP_SHOWN}:{plant_table_fault(ws / MAP_FILE, fault)}"
    before = _hashes(tmp_path)
    runs = (
        run_spec_check(capsys, "--workspace", str(ws)),
        run_brief_check_on(capsys, ws, spec_of(ws) / "briefs" / BRIEFS[2]),
    )
    for run in runs:
        assert assert_one_stop(run) == expected, run.out
    assert _hashes(tmp_path) == before


@pytest.mark.parametrize("pair", ["identical", "map-file-fuller", "agents-md-fuller"])
def test_both_checks_read_the_copy_an_interrupted_move_leaves(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], pair: str
) -> None:
    """team-map-on-demand-lookup#TC-20 (its spec-check and brief-check rows), and #R4's fuller
    copy in each direction: a map file and a table in the `AGENTS.md` beside it, one holding
    every row of the other with every cell unchanged, are one copy, read from the fuller, the
    map file's when the two hold the same. A `ledger` row, which has no folder, marks the
    fuller copy: spec-check prints its finding in the file it read, and brief-check counts
    its five rows."""
    ws = copy_s1(tmp_path)
    map_file, agents = ws / MAP_FILE, ws / "AGENTS.md"
    assert table_lines(map_file) == table_lines(agents)
    if pair == "identical":
        spec = run_b0(capsys, ws)
        assert (spec.code, spec.lines, spec.err) == (0, [CLEAN_SCAN, PARTICIPANTS], "")
        rows = 4
    else:
        fuller = map_file if pair == "map-file-fuller" else agents
        add_ledger_row(fuller)
        spec = run_spec_check(capsys, "--workspace", str(ws))
        assert spec.code == 1, spec.out
        shown = fuller.relative_to(ws).as_posix()
        at = line_of(fuller, LEDGER_ROW)
        assert spec.findings == [
            Printed(shown, at, "MAJOR", "row-without-folder", "ledger")
        ], spec.out
        rows = 5
    brief = run_brief_check_on(capsys, ws, spec_of(ws) / "briefs" / BRIEFS[2])
    assert brief.code == 0, brief.out + brief.err
    assert_no_finding(brief)
    assert brief.lines[-1].endswith(f" {rows} team-map rows ---"), brief.out


@pytest.mark.parametrize(
    "difference", ["i-cell", "ii-rows", "iii-emptied", "iv-columns"]
)
def test_two_tables_that_differ_both_ways_stop_both_checks_naming_both(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], difference: str
) -> None:
    """team-map-on-demand-lookup#TC-22 (its spec-check and brief-check rows): neither table
    holds the other, so no copy is picked and nothing is written."""
    ws = copy_s1(tmp_path)
    map_file, agents = ws / MAP_FILE, ws / "AGENTS.md"
    if difference == "i-cell":
        edit_row(map_file, "orders", {"Owner": "team-x"})
    elif difference == "ii-rows":
        remove_team_row(map_file, "payments")
        remove_team_row(agents, "shipping")
    elif difference == "iii-emptied":
        edit_row(map_file, "orders", {"Owner": "-"})
        edit_row(agents, "shipping", {"Owner": "-"})
    else:
        add_team_column(map_file, "Notes", "note")
        add_team_column(agents, "Tier", "gold")
    before = _hashes(tmp_path)
    for run in run_both_checks(capsys, ws).values():
        assert_one_stop(run, MAP_SHOWN, "AGENTS.md")
    assert _hashes(tmp_path) == before


def test_a_map_file_and_an_old_table_in_two_folders_stop_both_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-23 (its spec-check and brief-check rows): the one-copy
    exception holds in one folder only."""
    ws = copy_three_service(tmp_path)
    stored = _lines(THREE_SERVICE / MAP_FILE)
    block = stored[stored.index(TEAM_MAP_BEGIN) : stored.index(TEAM_MAP_END) + 1]
    rules = ws / "billing" / "AGENTS.md"
    _write_lines(rules, [*_lines(rules), "", *block])
    before = _hashes(tmp_path)
    for run in run_both_checks(capsys, ws).values():
        assert_one_stop(run, f"{MAP_SHOWN}:", "billing/AGENTS.md:")
    assert _hashes(tmp_path) == before


def test_a_pointer_with_no_map_file_beside_it_stops_both_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-24 (its spec-check and brief-check rows): each stops at the
    pointer and names the map file it needs."""
    ws = copy_three_service(tmp_path)
    (ws / MAP_FILE).unlink()
    begin = line_of(ws / "AGENTS.md", service_index.POINTER_BEGIN)
    before = _hashes(tmp_path)
    for run in run_both_checks(capsys, ws).values():
        assert_one_stop(run, MAP_SHOWN, at=f"AGENTS.md:{begin}")
    assert _hashes(tmp_path) == before


def test_a_table_where_the_pointer_stood_is_read_as_a_table_by_both_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-25 (its spec-check and brief-check rows), the planted
    positive of the content rule: a `team-map` block in `AGENTS.md` holding a table whose one
    row has 6 cells, beside the map file, is refused at that row, never taken as a pointer."""
    ws = copy_three_service(tmp_path)
    agents = ws / "AGENTS.md"
    lines = _lines(agents)
    begin = lines.index(service_index.POINTER_BEGIN)
    end = lines.index(TEAM_MAP_END)
    header, delimiter, *_ = table_lines(ws / MAP_FILE)
    six = "| " + " | ".join(_row_cells(TEAM_ROWS["billing"])[:6]) + " |"
    block = [TEAM_MAP_BEGIN, "## Team map", "", header, delimiter, six]
    _write_lines(agents, [*lines[:begin], *block, *lines[end:]])
    at = line_of(agents, six)
    for run in run_both_checks(capsys, ws).values():
        line = assert_one_stop(run, at=f"AGENTS.md:{at}")
        assert line.endswith(TABLE_FAULTS["six-cells"]), run.out


def test_a_pointer_away_from_its_map_file_stops_both_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-26 (its spec-check and brief-check rows): B0 in the specs
    layout with its map file put back in `<ws>/.ai/`, so the pointer is in `specs/AGENTS.md` and
    the map file in the workspace folder; a pointer counts only beside a map file in its own
    folder."""
    ws = copy_three_service(tmp_path)
    spec = to_specs_layout(ws)
    (ws / MAP_FILE).parent.mkdir()
    shutil.move(ws / "specs" / MAP_FILE, ws / MAP_FILE)
    assert (ws / MAP_FILE).is_file() and not (ws / "specs" / MAP_FILE).exists()
    begin = line_of(ws / "specs" / "AGENTS.md", service_index.POINTER_BEGIN)
    for run in run_both_checks(capsys, ws, spec).values():
        assert_one_stop(run, f"specs/{MAP_SHOWN}", at=f"specs/AGENTS.md:{begin}")


def test_an_empty_block_beside_the_map_file_is_its_pointer_to_spec_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-27 (its spec-check row): a block with nothing between its
    markers holds no table, so it is a pointer, and beside its map file the map is read. An
    empty block in the map file itself is multi-service-specs#C-120's case below, and one with
    no map file beside it is TC-24's pointer with no map."""
    ws = copy_three_service(tmp_path)
    agents = ws / "AGENTS.md"
    lines = _lines(agents)
    begin, end = lines.index(service_index.POINTER_BEGIN), lines.index(TEAM_MAP_END)
    _write_lines(agents, [*lines[: begin + 1], *lines[end:]])
    run = run_b0(capsys, ws)
    assert (run.code, run.lines, run.err) == (0, [CLEAN_SCAN, PARTICIPANTS], "")


# --- spec-check with Core alone: a copied payload runs it -----------------------------------


def test_a_copied_core_payload_runs_the_drift_check(tmp_path: Path) -> None:
    """multi-service-specs#TC-391"""
    ws = copy_three_service(tmp_path)
    core = tmp_path / "core"
    shutil.copytree(
        REPO_ROOT / "plugins" / "core",
        core,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    assert sorted(child.name for child in tmp_path.iterdir()) == ["core", "ws"]
    env = {
        **os.environ,
        "PYTHONPATH": str(core / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    done = subprocess.run(
        [
            "uv",
            "run",
            "--no-project",
            "python",
            "-B",
            "-m",
            "lemmi_ai_kit",
            "spec-check",
            "--workspace",
            str(ws),
            "--spec",
            str(spec_of(ws)),
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=env,
        check=False,
        timeout=300,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert CLEAN_SCAN in done.stdout.splitlines()


# --- spec-check: the drift kinds, each plant's exact set and the controls of its negatives ----

EDGE_C1_BILLING = "  orders -->|C1 v2| billing"
EDGE_C1_SHIPPING = "  orders -->|C1 v2| shipping"
EDGE_C2 = "  billing -.->|C2 v1| shipping"
AFTER_C1_BILLING = "  orders->>billing: C1 v2 OrderPlaced"
AFTER_C1_SHIPPING = "  orders->>shipping: C1 v2 OrderPlaced"
C2_MESSAGE = "  shipping->>billing: C2 v1 GetInvoice"  # a line of both diagrams
SHIPPING_SERVICE = "| shipping | touched | 2 |"
PAYMENTS_PARTY = "| payments | party | 2 |"
# A contract payments produces and orders consumes, unchanged: payments is a party to it and
# to no changed contract.
C3_UNCHANGED_ROW = (
    "| C3 | HTTP API | payments | orders | v1 | v1 | yes | - | provider test at "
    "payments/tests/contracts/c3/; written by orders; run by payments |"
)
EDGE_C3_UNCHANGED = "  payments -.->|C3 v1| orders"
# A contract billing produces and shipping consumes that the change removes, and the one
# message of it that is in a flow's Before diagram.
C3_REMOVED_ROW = (
    "| C3 | event | billing | shipping | v1 | removed | yes | - | provider test at "
    "billing/tests/contracts/c3/; written by shipping; run by billing |"
)
EDGE_C3_REMOVED = "  billing -->|C3 v1| shipping"
REFUND_ISSUED = "billing->>shipping: C3 v1 RefundIssued"
MIGRATION = "Migration steps"
CONTRACT_TEST = "Contract test"
# A changed, incompatible contract from billing to orders, closing a cycle with C1.
C4_ROW = (
    "| C4 | HTTP API | billing | orders | v1 | v2 | no | expand: billing; migrate: orders; "
    "contract: billing | provider test at billing/tests/contracts/c4/; written by orders; "
    "run by billing |"
)
# A changed, incompatible contract from shipping to orders, closing two cycles with C1 and C2.
C5_ROW = (
    "| C5 | HTTP API | shipping | orders | v1 | v2 | no | expand: shipping; migrate: orders; "
    "contract: shipping | provider test at shipping/tests/contracts/c5/; written by orders; "
    "run by shipping |"
)
T3_CHANGES_C1 = "produces C2@v1; consumes C1@v2; changes C1"
T4_HEADING = "### Task 4: Move shipping's labels to C1 v2"
S2_SCOPE = (
    "- **Write scope:** orders/src/events/, orders/.scratch/S2/ (scratch)"  # T2's, T5's
)
STREAM_S4 = "| S4 | session-shipping | not started | S1 |"
STEP_2 = "| 2 | orders#41 | orders | S2 | add C1@v2 | orders#40 |"
STEP_3 = "| 3 | billing#17 | billing | S3 | move C1@v2 | orders#41 |"
STEP_4 = "| 4 | shipping#23 | shipping | S4 | move C1@v2 | orders#41 |"
SHIPPING_BRIEF = f"{SPEC}/briefs/S4-shipping.md"
REFUND = "shipping->>billing: C2 v1 RefundRequested"
WAVE_ORDER = "billing (wave 1) consumes C1 from orders (wave 2)"
CONTRACT_FIRST = "S4 uses C1 without its test's publisher S1 as a predecessor"
CONTRACT_FIRST_S5 = CONTRACT_FIRST.replace("S4", "S5")
MOVE_BEFORE_ADD = "S3 (move C1@v2) does not wait for S2 (add C1@v2)"
REMOVE_BEFORE_MOVE = "S2 (remove C1@v1) does not wait for S4 (move C1@v2)"
SHARED_C1 = "S2, S3 (C1)"
UNDER_EVENTS = "orders/src/events/publisher/"
SHARED_UNDER_EVENTS = "S2, S5 (orders/src/events/, orders/src/events/publisher/)"
# The clean copy's scan surface with one count changed by a plant that fires nothing.
NINE_MESSAGES = CLEAN_SCAN.replace("8 flow messages", "9 flow messages")
SIX_TASKS = CLEAN_SCAN.replace("5 tasks", "6 tasks")
THREE_CONTRACTS = NINE_MESSAGES.replace("2 contracts", "3 contracts")


def design_of(ws: Path) -> Path:
    return spec_of(ws) / "design.md"


def tasks_of(ws: Path) -> Path:
    return spec_of(ws) / "tasks.md"


def _row_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _row_index(lines: list[str], key: str) -> int:
    rows = [
        at
        for at, line in enumerate(lines)
        if line.startswith("|") and _row_cells(line)[0] == key
    ]
    assert len(rows) == 1, f"{key!r} keys {len(rows)} table rows"
    return rows[0]


def row_line(path: Path, key: str) -> int:
    """The line of the one table row of `path` whose first cell is `key`."""
    return _row_index(_lines(path), key) + 1


def edit_row(path: Path, key: str, cells: Mapping[str, str]) -> int:
    """Set `cells` (column -> value) in the one table row of `path` whose first cell is
    `key`; return the row's line number."""
    lines = _lines(path)
    at = delimiter = _row_index(lines, key)
    while not lines[delimiter].startswith("|---"):
        delimiter -= 1
    columns, values = _row_cells(lines[delimiter - 1]), _row_cells(lines[at])
    for column, value in cells.items():
        values[columns.index(column)] = value
    lines[at] = f"| {' | '.join(values)} |"
    _write_lines(path, lines)
    return at + 1


def edit_task(tasks: Path, task: int, bullet: str, value: str) -> int:
    """Set one of the four bullets of `### Task <task>`; return its line number."""
    lines = _lines(tasks)
    heading = next(
        at for at, line in enumerate(lines) if line.startswith(f"### Task {task}:")
    )
    at = next(
        at
        for at in range(heading, len(lines))
        if lines[at].startswith(f"- **{bullet}:**")
    )
    lines[at] = f"- **{bullet}:** {value}"
    _write_lines(tasks, lines)
    return at + 1


def delete_task(tasks: Path, task: int) -> None:
    lines = _lines(tasks)
    start = next(
        at for at, line in enumerate(lines) if line.startswith(f"### Task {task}:")
    )
    end = next(at for at in range(start + 1, len(lines)) if lines[at].startswith("#"))
    _write_lines(tasks, [*lines[:start], *lines[end:]])


def drop_lines(path: Path, *texts: str) -> None:
    """Delete every line of `path` that reads exactly one of `texts`; each must be there."""
    lines = _lines(path)
    missing = [text for text in texts if text not in lines]
    assert not missing, f"{missing} are no lines of {path.name}"
    _write_lines(path, [line for line in lines if line not in texts])


def plant_in_after(design: Path, old: str, new: Iterable[str]) -> int:
    """Replace the line reading `old` in B0's After diagram; return its number."""
    lines = _lines(design)
    at = lines.index(old, lines.index("**After**"))
    _write_lines(design, [*lines[:at], *new, *lines[at + 1 :]])
    return at + 1


def plant_refund_flow(design: Path, clean: list[str], mark: str, message: str) -> int:
    """The clean design with a flow `refund issued` appended: its `mark` side (Before or
    After) a diagram of `message` from shipping to billing, its other side the none-line of
    a created or a removed flow. Returns the message's line."""
    flow = ["", "### Flow: refund issued", ""]
    for side, none in (("Before", "none (new flow)"), ("After", "none (removed flow)")):
        if side != mark:
            flow += [f"**{side}:** {none}", ""]
            continue
        flow += [f"**{side}**", "", "```mermaid", "sequenceDiagram"]
        flow += [
            "  participant shipping",
            "  participant billing",
            f"  {message}",
            "```",
        ]
        flow += [""]
    _write_lines(design, [*clean, *flow])
    return line_of(design, f"  {message}")


def plant_stream_s5(ws: Path, write_scope: str, predecessors: str = "none") -> int:
    """A stream S5 in orders beside S2, with one task, Task 6, writing `write_scope`;
    returns the line of S5's Streams row."""
    tasks = tasks_of(ws)
    insert_lines(
        tasks,
        "## Streams",
        [
            "### Task 6: Publish order events from a second orders session",
            "",
            "- **Repository:** orders",
            f"- **Write scope:** {write_scope}, orders/.scratch/S5/ (scratch)",
            "- **Contracts:** produces none; consumes none; changes none",
            "- **Stream:** S5",
            "",
        ],
    )
    row = f"| S5 | session-orders-2 | not started | {predecessors} |"
    return plant_line(tasks, STREAM_S4, [STREAM_S4, row]) + 1


def plant_c4(ws: Path) -> None:
    """C4 changes incompatibly from billing to orders, drawn and on an After message, with
    billing moved to wave 1 so that wave-order cannot fire."""
    design = design_of(ws)
    plant_line(design, C2_ROW, [C2_ROW, C4_ROW])
    plant_line(design, EDGE_C2, [EDGE_C2, "  billing -->|C4 v2| orders"])
    plant_in_after(
        design, C2_MESSAGE, [C2_MESSAGE, "  orders->>billing: C4 v2 GetQuote"]
    )
    edit_row(design, "billing", {"Wave": "1"})


def plant_c5(ws: Path) -> None:
    """C2 changes compatibly and C5 incompatibly from shipping to orders, each drawn and on
    an After message, with every node in wave 1."""
    design = design_of(ws)
    plant_line(design, C2_ROW, [C2_ROW, C5_ROW])
    edit_row(design, "C2", {"Version to": "v2"})
    plant_line(
        design,
        EDGE_C2,
        ["  billing -->|C2 v2| shipping", "  shipping -->|C5 v2| orders"],
    )
    plant_in_after(
        design,
        C2_MESSAGE,
        [
            "  shipping->>billing: C2 v2 GetInvoice",
            "  orders->>shipping: C5 v2 GetLabel",
        ],
    )
    for service in ("orders", "billing", "shipping"):
        edit_row(design, service, {"Wave": "1"})


def set_waves(design: Path, orders: int, billing: int, shipping: int) -> dict[str, int]:
    """Set the three Wave cells; each Services row's line, by service."""
    waves = {"orders": orders, "billing": billing, "shipping": shipping}
    return {
        service: edit_row(design, service, {"Wave": str(wave)})
        for service, wave in waves.items()
    }


def blocker(file: str, line: int, kind: str, subject: str) -> Printed:
    return Printed(file, line, "BLOCKER", kind, subject)


def _order(printed: Printed) -> tuple[str, int, str, str]:
    return (printed.file, printed.line, printed.kind, printed.subject)


def assert_found(run: Run, case: str, *expected: Printed) -> None:
    """The case's exact set: exit 1, the printed findings are `expected` and nothing else,
    the scan line counts them, and their kinds are the plant table's row for `case`."""
    assert run.code == 1, run.out
    assert sorted(run.findings, key=_order) == sorted(expected, key=_order), run.out
    blockers = sum(printed.severity == "BLOCKER" for printed in expected)
    counts = f"{blockers} blocker(s), {len(expected) - blockers} major(s);"
    assert run.scan.startswith(SCAN_PREFIX + counts), run.scan
    assert_kinds(case, run.findings)


def assert_clean(run: Run, scan: str = CLEAN_SCAN) -> None:
    """No finding and exit 0, with the scan surface `scan`."""
    assert (run.code, run.lines) == (0, [scan, PARTICIPANTS]), run.out


# The graph's edges and nodes against the contract table and the Services table.


@pytest.mark.parametrize(
    ("case", "old", "new", "subject"),
    [
        (
            "multi-service-specs#TC-119",
            EDGE_C2,
            "  billing -->|C2 v1| shipping",
            "C2 (billing -> shipping): solid for an unchanged contract",
        ),
        (
            "multi-service-specs#TC-120",
            EDGE_C1_BILLING,
            "  orders -.->|C1 v2| billing",
            "C1 (orders -> billing): dotted for a changed contract",
        ),
    ],
    ids=["solid-unchanged", "dotted-changed"],
)
def test_an_edge_whose_style_disagrees_with_its_contract_is_edge_style(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    old: str,
    new: str,
    subject: str,
) -> None:
    """multi-service-specs#TC-119, multi-service-specs#TC-120"""
    ws = copy_three_service(tmp_path)
    line = plant_line(design_of(ws), old, [new])
    assert_found(run_b0(capsys, ws), case, blocker(DESIGN, line, "edge-style", subject))


def test_a_pair_of_a_contract_with_no_edge_is_contract_not_drawn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-121"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    plant_line(design, EDGE_C1_SHIPPING, [])
    # Both ends of the pair orders-shipping keep their Services rows, so stay on the graph.
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-121",
        blocker(
            DESIGN,
            row_line(design, "C1"),
            "contract-not-drawn",
            "C1 (orders -> shipping)",
        ),
    )


def test_a_contract_that_labels_no_edge_is_contract_not_drawn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-184"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    plant_line(design, EDGE_C2, [])
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-184",
        blocker(DESIGN, row_line(design, "C2"), "contract-not-drawn", "C2"),
    )


# payments is a service of the workspace (it has a team-map row and a repository) and no node
# of the graph: the Services table does not list it.


def test_a_consumer_of_a_changed_contract_that_is_no_graph_node_is_contract_not_drawn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#D-8"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = edit_row(design, "C1", {"Consumers": "billing, shipping, payments"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#D-8",
        blocker(
            DESIGN,
            line,
            "contract-not-drawn",
            "C1 (consumer payments is no node of the graph)",
        ),
    )


def test_a_producer_of_a_changed_contract_that_is_no_graph_node_is_contract_not_drawn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#D-8

    C1's two edges leave orders, which is no longer its producer, so they are
    edge-not-contract as well; the finding under test is the one at the contract's row.
    """
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = edit_row(design, "C1", {"Producer": "payments"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#D-8 producer",
        blocker(
            DESIGN,
            line,
            "contract-not-drawn",
            "C1 (producer payments is no node of the graph)",
        ),
        blocker(
            DESIGN,
            line_of(design, EDGE_C1_BILLING),
            "edge-not-contract",
            "C1 v2 (orders -> billing)",
        ),
        blocker(
            DESIGN,
            line_of(design, EDGE_C1_SHIPPING),
            "edge-not-contract",
            "C1 v2 (orders -> shipping)",
        ),
    )


def test_an_unchanged_contract_may_name_a_service_that_is_no_graph_node(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#D-8

    The rule is for a changed contract: C2 is unchanged, so its consumer payments, which is
    no graph node, is left alone as before.
    """
    ws = copy_three_service(tmp_path)
    edit_row(design_of(ws), "C2", {"Consumers": "shipping, payments"})
    assert_clean(run_b0(capsys, ws))


@pytest.mark.parametrize(
    ("case", "edge", "subject"),
    [
        (
            "multi-service-specs#TC-122",
            "  shipping -.->|C2 v1| orders",
            "C2 v1 (shipping -> orders)",
        ),
        (
            "multi-service-specs#TC-185",
            "  billing -.->|C9 v1| shipping",
            "C9 v1 (billing -> shipping)",
        ),
        # Each of the two ends alone: the first edge starts at a consumer of C1, the second
        # leaves C2's producer for a node that does not consume C2.
        (
            "multi-service-specs#C-104 starts at a consumer",
            "  billing -->|C1 v2| shipping",
            "C1 v2 (billing -> shipping)",
        ),
        (
            "multi-service-specs#C-104 ends at a non-consumer",
            "  billing -.->|C2 v1| orders",
            "C2 v1 (billing -> orders)",
        ),
    ],
    ids=["no-pair", "no-contract", "starts-at-a-consumer", "ends-at-a-non-consumer"],
)
def test_an_edge_of_no_pair_or_no_contract_is_edge_not_contract(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    edge: str,
    subject: str,
) -> None:
    """multi-service-specs#TC-122, multi-service-specs#TC-185, multi-service-specs#C-104"""
    ws = copy_three_service(tmp_path)
    line = plant_line(design_of(ws), EDGE_C2, [EDGE_C2, edge]) + 1
    assert_found(
        run_b0(capsys, ws), case, blocker(DESIGN, line, "edge-not-contract", subject)
    )


@pytest.mark.parametrize(
    ("case", "old", "new", "label", "pair"),
    [
        (
            "multi-service-specs#TC-123",
            EDGE_C2,
            "  shipping -.->|C2 v1| billing",
            "C2 v1 (shipping -> billing)",
            "C2 (billing -> shipping)",
        ),
        (
            "multi-service-specs#TC-124",
            EDGE_C1_BILLING,
            "  orders -->|C1 v2 C2| billing",
            "C1 v2 C2 (orders -> billing)",
            "C1 (orders -> billing)",
        ),
    ],
    ids=["reversed", "two-ids"],
)
def test_a_reversed_edge_or_a_label_of_two_ids_leaves_its_pair_undrawn(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    old: str,
    new: str,
    label: str,
    pair: str,
) -> None:
    """multi-service-specs#TC-123, multi-service-specs#TC-124"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = plant_line(design, old, [new])
    contract = pair.split()[0]
    assert_found(
        run_b0(capsys, ws),
        case,
        blocker(DESIGN, line, "edge-not-contract", label),
        blocker(DESIGN, row_line(design, contract), "contract-not-drawn", pair),
    )


def test_a_flowchart_node_missing_from_the_services_table_is_graph_table_mismatch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-193"""
    ws = copy_three_service(tmp_path)
    line = plant_line(design_of(ws), EDGE_C2, [EDGE_C2, "  payments"]) + 1
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-193",
        blocker(DESIGN, line, "graph-table-mismatch", "payments"),
    )


def test_a_services_row_missing_from_the_flowchart_is_graph_table_mismatch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-194"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = plant_line(design, SHIPPING_SERVICE, [SHIPPING_SERVICE, PAYMENTS_PARTY]) + 1
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-194",
        blocker(DESIGN, line, "graph-table-mismatch", "payments"),
        blocker(DESIGN, line, "node-not-party", "payments"),
        blocker(DESIGN, line, "node-without-task", "payments"),
    )


def test_a_node_drawn_through_its_text_matches_its_services_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-195"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    clean = _lines(design)
    # Control: a node line the Services table lacks fires on this copy.
    line = plant_line(design, EDGE_C2, [EDGE_C2, "  payments"]) + 1
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-193",
        blocker(DESIGN, line, "graph-table-mismatch", "payments"),
    )
    first = clean.index(EDGE_C1_BILLING)
    assert clean[first : first + 3] == [EDGE_C1_BILLING, EDGE_C1_SHIPPING, EDGE_C2]
    nodes = ["  o[orders]", "  b[billing]", "  s[shipping]"]
    edges = ["  o -->|C1 v2| b", "  o -->|C1 v2| s", "  b -.->|C2 v1| s"]
    _write_lines(design, [*clean[:first], *nodes, *edges, *clean[first + 3 :]])
    assert_clean(run_b0(capsys, ws))


# The graph's nodes against the tasks, the team map and the briefs.


def test_a_task_in_a_repository_that_is_no_node_is_task_repo_not_node(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-179"""
    ws = copy_three_service(tmp_path)
    heading, _ = plant_task_6(spec_of(ws))
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-179",
        blocker(TASKS, heading, "task-repo-not-node", "payments"),
    )


def test_a_node_that_no_task_names_is_node_without_task(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-180"""
    ws = copy_three_service(tmp_path)
    delete_task(tasks_of(ws), 4)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-180",
        blocker(
            DESIGN, row_line(design_of(ws), "shipping"), "node-without-task", "shipping"
        ),
    )


def test_a_node_with_no_team_map_row_is_node_unmapped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-181"""
    ws = copy_three_service(tmp_path)
    map_file = ws / MAP_FILE
    brief = spec_of(ws) / "briefs" / "S4-shipping.md"
    remove_team_row(map_file, "shipping")
    node = blocker(
        DESIGN, row_line(design_of(ws), "shipping"), "node-unmapped", "shipping"
    )
    run = run_b0(capsys, ws)
    assert_found(
        run,
        "multi-service-specs#TC-181a",
        node,
        blocker(
            MAP_SHOWN, line_of(map_file, TEAM_MAP_BEGIN), "repo-unmapped", "shipping"
        ),
        blocker(
            SHIPPING_BRIEF,
            line_of(brief, "## Service"),
            "brief-service-unknown",
            "shipping",
        ),
    )
    assert run.lines[-1] == "non-service participants: customer, shipping"
    # The isolated plant: no shipping folder and no shipping brief either.
    _remove_tree(ws / "shipping")
    brief.unlink()
    assert_found(run_b0(capsys, ws), "multi-service-specs#TC-181b", node)


@pytest.mark.parametrize("repository", ["payments", "ledger"])
def test_a_brief_for_a_service_that_is_no_node_or_unmapped_is_brief_service_unknown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], repository: str
) -> None:
    """multi-service-specs#TC-182"""
    ws = copy_three_service(tmp_path)
    brief = spec_of(ws) / "briefs" / "S4-shipping.md"
    plant_line(brief, "- Repository: shipping", [f"- Repository: {repository}"])
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-182",
        blocker(
            SHIPPING_BRIEF,
            line_of(brief, "## Service"),
            "brief-service-unknown",
            repository,
        ),
    )


def test_a_party_node_that_uses_no_changed_contract_is_node_not_party(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-183"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = plant_line(design, SHIPPING_SERVICE, [SHIPPING_SERVICE, PAYMENTS_PARTY]) + 1
    plant_line(design, EDGE_C2, [EDGE_C2, "  payments"])
    not_party = blocker(DESIGN, line, "node-not-party", "payments")
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-183a",
        not_party,
        blocker(DESIGN, line, "node-without-task", "payments"),
    )
    # The design gate: no tasks.md and no briefs, so no task check runs.
    (spec_of(ws) / "tasks.md").unlink()
    shutil.rmtree(spec_of(ws) / "briefs")
    run = run_b0(capsys, ws)
    assert_found(run, "multi-service-specs#TC-183b", not_party)
    assert TASKS_ABSENT in run.scan


def test_a_party_node_that_consumes_a_changed_contract_is_no_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-226"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    clean = design.read_bytes()
    # Control: a party node that uses no changed contract fires on this copy.
    line = plant_line(design, SHIPPING_SERVICE, [SHIPPING_SERVICE, PAYMENTS_PARTY]) + 1
    plant_line(design, EDGE_C2, [EDGE_C2, "  payments"])
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-183a",
        blocker(DESIGN, line, "node-not-party", "payments"),
        blocker(DESIGN, line, "node-without-task", "payments"),
    )
    design.write_bytes(clean)
    edit_row(design, "billing", {"Role": "party"})
    assert_clean(run_b0(capsys, ws))


def test_a_party_to_an_unchanged_contract_only_is_node_not_party_even_with_a_task(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-118

    One plant pins both qualifiers of the rule: payments is a party to an unchanged contract
    alone (a party to a changed one would be fine), and Task 6 names it (a task is no reason
    for a party to stay).
    """
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = plant_line(design, SHIPPING_SERVICE, [SHIPPING_SERVICE, PAYMENTS_PARTY]) + 1
    plant_line(design, C2_ROW, [C2_ROW, C3_UNCHANGED_ROW])
    plant_line(design, EDGE_C2, [EDGE_C2, EDGE_C3_UNCHANGED])
    plant_task_6(spec_of(ws))
    edit_task(
        tasks_of(ws), 6, "Contracts", "produces C3@v1; consumes none; changes none"
    )
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#C-118 party of an unchanged contract",
        blocker(DESIGN, line, "node-not-party", "payments"),
    )


# The flows: none-lines, participants, and the contract ids on their messages.


@pytest.mark.parametrize(
    ("mark", "control"),
    [
        ("After", "multi-service-specs#TC-140 control"),
        ("Before", "multi-service-specs#TC-141 control"),
    ],
    ids=["created", "removed"],
)
def test_a_created_or_a_removed_flow_is_read_through_its_one_diagram(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mark: str, control: str
) -> None:
    """multi-service-specs#TC-140, multi-service-specs#TC-141"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    clean = _lines(design)
    # Control: the message without its contract id fires, so the one diagram is read.
    line = plant_refund_flow(design, clean, mark, "shipping->>billing: RefundRequested")
    assert_found(
        run_b0(capsys, ws),
        control,
        blocker(DESIGN, line, "message-without-contract", "shipping -> billing"),
    )
    plant_refund_flow(design, clean, mark, REFUND)
    assert_clean(run_b0(capsys, ws), NINE_MESSAGES)


@pytest.mark.parametrize("form", ["alias", "implicit"])
def test_a_participant_is_a_service_by_its_id_or_its_alias(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str
) -> None:
    """multi-service-specs#TC-142"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    lines = _lines(design)
    after = lines.index("**After**")
    if form == "alias":
        message = "  orders->>B: OrderPlaced"
        swap = {
            "  participant billing": "  participant B as billing",
            AFTER_C1_BILLING: message,
            C2_MESSAGE: "  shipping->>B: C2 v1 GetInvoice",
        }
        tail = [swap.get(line, line) for line in lines[after:]]
    else:
        message = "  orders->>billing: OrderPlaced"
        tail = [
            message if line == AFTER_C1_BILLING else line
            for line in lines[after:]
            if not line.startswith("  participant ")
        ]
    _write_lines(design, [*lines[:after], *tail])
    run = run_b0(capsys, ws)
    assert_found(
        run,
        "multi-service-specs#TC-142",
        blocker(
            DESIGN,
            line_of(design, message),
            "message-without-contract",
            "orders -> billing",
        ),
    )
    assert run.lines[-1] == PARTICIPANTS


def test_a_message_from_a_service_to_itself_has_no_contract_rule(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-143"""
    ws = copy_three_service(tmp_path)
    plant_in_after(
        design_of(ws), C2_MESSAGE, [C2_MESSAGE, "  orders->>orders: validate order"]
    )
    assert_clean(run_b0(capsys, ws), NINE_MESSAGES)


def test_an_unchanged_contract_needs_no_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-144"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    clean = design.read_bytes()
    # Control: the changed C1 on no After message fires on this copy.
    drop_lines(design, AFTER_C1_BILLING, AFTER_C1_SHIPPING)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-186",
        blocker(DESIGN, row_line(design, "C1"), "contract-not-in-flows", "C1"),
    )
    design.write_bytes(clean)
    drop_lines(design, C2_MESSAGE)
    six = CLEAN_SCAN.replace("8 flow messages", "6 flow messages")
    assert_clean(run_b0(capsys, ws), six)


def test_a_changed_contract_on_no_after_message_is_contract_not_in_flows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-186"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    drop_lines(design, AFTER_C1_BILLING, AFTER_C1_SHIPPING)
    # Guard: C1 still labels both Before messages, so only After counts.
    assert "  orders->>billing: C1 v1 OrderPlaced" in _lines(design)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-186",
        blocker(DESIGN, row_line(design, "C1"), "contract-not-in-flows", "C1"),
    )


@pytest.mark.parametrize(
    ("side", "fires"),
    [("Before", False), ("After", True), (None, True)],
    ids=["before-message", "after-message-only", "no-message"],
)
def test_a_removed_contract_must_label_a_message_of_a_before_diagram(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], side: str | None, fires: bool
) -> None:
    """multi-service-specs#D-6

    A contract the change removes cannot be drawn in an After diagram, so it is held to the
    Before diagrams instead: one message of it in a Before diagram is enough, and one in an
    After diagram alone is not.
    """
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    plant_line(design, C2_ROW, [C2_ROW, C3_REMOVED_ROW])
    plant_line(design, EDGE_C2, [EDGE_C2, EDGE_C3_REMOVED])
    scan = CLEAN_SCAN.replace("2 contracts", "3 contracts")
    if side is not None:
        plant_refund_flow(design, _lines(design), side, REFUND_ISSUED)
        scan = THREE_CONTRACTS
    run = run_b0(capsys, ws)
    if fires:
        assert_found(
            run,
            "multi-service-specs#D-6",
            blocker(DESIGN, row_line(design, "C3"), "contract-not-in-flows", "C3"),
        )
    else:
        assert_clean(run, scan)


def test_a_message_between_services_with_no_contract_id_is_message_without_contract(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-187"""
    ws = copy_three_service(tmp_path)
    line = plant_line(
        design_of(ws), AFTER_C1_BILLING, ["  orders->>billing: OrderPlaced"]
    )
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-187",
        blocker(DESIGN, line, "message-without-contract", "orders -> billing"),
    )


# The contract table: waves, migration steps and contract tests.


def test_a_consumer_a_wave_before_its_changed_contracts_producer_is_wave_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-125"""
    ws = copy_three_service(tmp_path)
    rows = set_waves(design_of(ws), orders=2, billing=1, shipping=2)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-125",
        blocker(DESIGN, rows["billing"], "wave-order", WAVE_ORDER),
    )


@pytest.mark.parametrize(
    "waves", [(1, 1, 2), (1, 2, 1)], ids=["equal-wave", "unchanged-contract"]
)
def test_an_equal_wave_or_an_unchanged_contract_is_no_wave_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], waves: tuple[int, int, int]
) -> None:
    """multi-service-specs#TC-126, multi-service-specs#TC-127"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    # Control: billing a wave before orders fires on this copy.
    rows = set_waves(design, orders=2, billing=1, shipping=2)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-125",
        blocker(DESIGN, rows["billing"], "wave-order", WAVE_ORDER),
    )
    set_waves(design, *waves)
    assert_clean(run_b0(capsys, ws))


@pytest.mark.parametrize("wave", ["0", "two", ""], ids=["zero", "word", "empty"])
def test_a_wave_that_is_no_positive_integer_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], wave: str
) -> None:
    """multi-service-specs#TC-128"""
    ws = copy_three_service(tmp_path)
    line = edit_row(design_of(ws), "billing", {"Wave": wave})
    assert_unmeasured(run_b0(capsys, ws), f"{DESIGN}:{line}: could not measure", "Wave")


@pytest.mark.parametrize(
    ("case", "steps", "problem"),
    [
        (
            "multi-service-specs#TC-132",
            "expand: orders; contract: orders",
            "missing migrate",
        ),
        (
            "multi-service-specs#TC-133",
            "migrate: billing, shipping; expand: orders; contract: orders",
            "not in the order expand, migrate, contract",
        ),
        (
            "multi-service-specs#TC-133",
            "expand: ; migrate: billing, shipping; contract: orders",
            "expand without a service",
        ),
        ("multi-service-specs#TC-188", "-", "missing expand, migrate, contract"),
    ],
    ids=["missing-migrate", "out-of-order", "no-service", "none"],
)
def test_an_incompatible_contract_without_its_three_steps_is_no_migration_steps(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    steps: str,
    problem: str,
) -> None:
    """multi-service-specs#TC-132, multi-service-specs#TC-133, multi-service-specs#TC-188"""
    ws = copy_three_service(tmp_path)
    line = edit_row(design_of(ws), "C1", {MIGRATION: steps})
    assert_found(
        run_b0(capsys, ws),
        case,
        blocker(DESIGN, line, "no-migration-steps", f"C1 ({problem})"),
    )


@pytest.mark.parametrize(
    ("case", "cell"),
    [("multi-service-specs#TC-135", "none:"), ("multi-service-specs#TC-189", "-")],
    ids=["empty-reason", "dash"],
)
def test_a_changed_contract_with_no_test_mock_or_reason_is_no_contract_test(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str, cell: str
) -> None:
    """multi-service-specs#TC-135, multi-service-specs#TC-189"""
    ws = copy_three_service(tmp_path)
    line = edit_row(design_of(ws), "C1", {CONTRACT_TEST: cell})
    assert_found(
        run_b0(capsys, ws), case, blocker(DESIGN, line, "no-contract-test", "C1")
    )


def test_a_reason_in_the_contract_test_cell_is_enough(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-134"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    # Control: the same cell with an empty reason fires on this copy.
    line = edit_row(design, "C1", {CONTRACT_TEST: "none:"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-135",
        blocker(DESIGN, line, "no-contract-test", "C1"),
    )
    reason = "none: no schema registry exists for events yet"
    edit_row(design, "C1", {CONTRACT_TEST: reason})
    assert_clean(run_b0(capsys, ws))


def test_a_mock_is_a_contract_test_and_an_unchanged_contract_needs_its_cell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-136"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    clean = design.read_bytes()
    # Control: the changed C1 with a `-` cell is a finding, not could not measure.
    line = edit_row(design, "C1", {CONTRACT_TEST: "-"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-189",
        blocker(DESIGN, line, "no-contract-test", "C1"),
    )
    mock = (
        "mock at orders/tests/mocks/c1/ (published by S1); written by orders; "
        "run by billing"
    )
    edit_row(design, "C1", {CONTRACT_TEST: mock})
    assert_clean(run_b0(capsys, ws))
    design.write_bytes(clean)
    line = edit_row(design, "C2", {CONTRACT_TEST: "-"})
    run = run_b0(capsys, ws)
    assert_unmeasured(run, f"{DESIGN}:{line}: could not measure", CONTRACT_TEST)
    assert "no-contract-test" not in run.out


# The plan: contract-first streams, the merge order and side-by-side streams.


def test_a_stream_using_a_contract_before_its_test_is_published_is_contract_first_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-158"""
    ws = copy_three_service(tmp_path)
    line = edit_row(tasks_of(ws), "S4", {"Predecessors": "none"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-158",
        blocker(TASKS, line, "contract-first-order", CONTRACT_FIRST),
    )


def test_the_publishing_stream_reached_through_another_is_a_predecessor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-159"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    # Control: S4 without S1 among its predecessors fires on this copy.
    line = edit_row(tasks, "S4", {"Predecessors": "none"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-158",
        blocker(TASKS, line, "contract-first-order", CONTRACT_FIRST),
    )
    edit_row(tasks, "S4", {"Predecessors": "S3"})
    assert_clean(run_b0(capsys, ws))


def test_a_stream_producing_a_contract_before_its_test_is_published_is_contract_first_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-112

    The rule covers a stream that produces the contract as well as one that consumes it:
    S5 only produces C1, and is in order once S1 is among its predecessors.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    line = plant_stream_s5(ws, "orders/src/other/")
    edit_task(tasks, 6, "Contracts", "produces C1@v2; consumes none; changes none")
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#C-112 produces",
        blocker(TASKS, line, "contract-first-order", CONTRACT_FIRST_S5),
    )
    edit_row(tasks, "S5", {"Predecessors": "S1"})
    assert_clean(run_b0(capsys, ws), SIX_TASKS)


def test_a_publisher_that_is_no_streams_row_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#D-7

    `(published by S9)` names a stream the Streams table does not hold. The run stops,
    naming the contract's row and the stream, as it does for any other reference to a row
    that is not there; it prints no contract-first-order finding against the streams that
    use C1, S1, the real publisher, among them.
    """
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = row_line(design, "C1")
    row = _lines(design)[line - 1]
    assert "(published by S1)" in row
    plant_line(design, row, [row.replace("(published by S1)", "(published by S9)")])
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{DESIGN}:{line}", "C1", "S9")
    assert "contract-first-order" not in run.out
    # At the design gate there is no Streams table yet, and the stream may still be planned.
    (spec_of(ws) / "tasks.md").unlink()
    shutil.rmtree(spec_of(ws) / "briefs")
    gate = run_b0(capsys, ws)
    assert gate.code == 0 and TASKS_ABSENT in gate.scan, gate.out


def test_a_publisher_that_is_no_streams_row_stops_the_run_on_an_unchanged_contract_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#D-7

    The rule holds for every contract row, one the change leaves as it is included. C2 does
    not change and its Contract test names no publisher; `(published by S9)` planted there
    stops the run at C2's row, as it does at C1's in the case above, and prints no
    contract-first-order finding against the streams that use C2.
    """
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = row_line(design, "C2")
    row = _lines(design)[line - 1]
    written = "c2/; written by"
    assert row.count(written) == 1, row
    plant_line(design, row, [row.replace(written, "c2/ (published by S9); written by")])
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{DESIGN}:{line}", "C2", "S9")
    assert "contract-first-order" not in run.out


def test_a_move_step_that_does_not_wait_for_its_add_step_is_merge_before_producer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-192"""
    ws = copy_three_service(tmp_path)
    line = edit_row(tasks_of(ws), "3", {"Waits for": "none"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-192",
        blocker(TASKS, line, "merge-before-producer", MOVE_BEFORE_ADD),
    )


def test_a_move_step_waiting_for_its_add_step_through_another_is_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-160"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    clean = tasks.read_bytes()
    # Control: a move step that waits for nothing fires on this copy.
    line = edit_row(tasks, "3", {"Waits for": "none"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-192",
        blocker(TASKS, line, "merge-before-producer", MOVE_BEFORE_ADD),
    )
    tasks.write_bytes(clean)
    edit_row(tasks, "4", {"Waits for": "billing#17"})
    assert_clean(run_b0(capsys, ws))


def test_a_remove_step_that_does_not_wait_for_every_move_is_merge_before_producer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-161"""
    ws = copy_three_service(tmp_path)
    line = edit_row(tasks_of(ws), "5", {"Waits for": "billing#17"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-161",
        blocker(TASKS, line, "merge-before-producer", REMOVE_BEFORE_MOVE),
    )


def test_a_remove_step_waiting_for_a_move_through_another_is_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-162"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    # Control: the removal waiting for billing's move alone fires on this copy.
    line = edit_row(tasks, "5", {"Waits for": "billing#17"})
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-161",
        blocker(TASKS, line, "merge-before-producer", REMOVE_BEFORE_MOVE),
    )
    edit_row(tasks, "5", {"Waits for": "shipping#23"})
    edit_row(tasks, "4", {"Waits for": "billing#17"})
    assert_clean(run_b0(capsys, ws))


def test_a_move_with_no_add_step_is_merge_before_producer_naming_that(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-163"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    plant_line(tasks, STEP_2, [])
    lines = {step: edit_row(tasks, step, {"Waits for": "none"}) for step in ("3", "4")}
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-163",
        blocker(
            TASKS, lines["3"], "merge-before-producer", "S3 (move C1@v2): no add step"
        ),
        blocker(
            TASKS, lines["4"], "merge-before-producer", "S4 (move C1@v2): no add step"
        ),
    )


# One pull request on two rows, each with a Contract action of its own: step 3 split in two.
SPLIT_STEP_3 = {
    "action-on-the-second-row": (
        "| 3 | billing#17 | billing | S3 | none | none |",
        "| 6 | billing#17 | billing | S3 | move C1@v2 | orders#41 |",
    ),
    "wait-on-the-first-row": (
        "| 3 | billing#17 | billing | S3 | none | orders#41 |",
        "| 6 | billing#17 | billing | S3 | move C1@v2 | none |",
    ),
}


@pytest.mark.parametrize("plant", list(SPLIT_STEP_3))
def test_a_pull_request_on_two_merge_rows_waits_for_what_both_rows_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """multi-service-specs#C-113

    A pull request merges once, so it waits for every pull request either of its rows
    names, whichever row comes first: neither plant is a merge before its producer.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    first, second = SPLIT_STEP_3[plant]
    plant_line(tasks, STEP_3, [first])
    plant_line(tasks, STEP_5, [STEP_5, second])
    assert_clean(run_b0(capsys, ws))


def test_a_cycle_through_the_second_row_of_a_pull_request_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-113

    billing#17 waits for orders#42 on a second row, and orders#42 waits for billing#17: the
    cycle is found in the pull requests' union of waits, and named at billing#17's first row.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    plant_line(
        tasks, STEP_5, [STEP_5, "| 6 | billing#17 | billing | S3 | none | orders#42 |"]
    )
    run = run_b0(capsys, ws)
    assert_unmeasured_at(
        run, f"{TASKS}:{row_line(tasks, '3')}", "billing#17", "orders#42"
    )


# A sixth merge row in orders that moves C1 to v2. On orders#41 it shares its pull request with
# step 2, the add; on orders#42 with step 5, the remove; orders#43 is a pull request of its own.
MOVE_IN_ORDERS = "| 6 | {pull_request} | orders | S2 | move C1@v2 | {waits_for} |"
SAME_STREAM_MOVE_BEFORE_ADD = "S2 (move C1@v2) does not wait for S2 (add C1@v2)"
SAME_STREAM_REMOVE_BEFORE_MOVE = "S2 (remove C1@v1) does not wait for S2 (move C1@v2)"


@pytest.mark.parametrize(
    ("pull_request", "waits_for"),
    [("orders#41", "orders#40"), ("orders#42", "orders#41")],
    ids=["the-add-and-a-move", "a-move-and-the-remove"],
)
def test_two_steps_of_one_pull_request_are_in_order_with_each_other(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    pull_request: str,
    waits_for: str,
) -> None:
    """multi-service-specs#C-113

    A pull request on several merge rows merges once and carries every action of its rows. So
    a move on the pull request that adds the version, and a move on the pull request that
    removes the old one, is no merge before its producer: a pull request never waits for
    itself. The case below is the control: on a pull request of its own the same row fires.
    """
    ws = copy_three_service(tmp_path)
    row = MOVE_IN_ORDERS.format(pull_request=pull_request, waits_for=waits_for)
    plant_line(tasks_of(ws), STEP_5, [STEP_5, row])
    assert_clean(run_b0(capsys, ws))


@pytest.mark.parametrize(
    ("waits_for", "step_5_waits_for", "at_step", "case", "subject"),
    [
        (
            "orders#40",
            "billing#17, shipping#23, orders#43",
            "6",
            "multi-service-specs#TC-192",
            SAME_STREAM_MOVE_BEFORE_ADD,
        ),
        (
            "orders#41",
            "billing#17, shipping#23",
            "5",
            "multi-service-specs#TC-161",
            SAME_STREAM_REMOVE_BEFORE_MOVE,
        ),
    ],
    ids=["a-move-before-the-add", "the-remove-before-a-move"],
)
def test_two_steps_of_two_pull_requests_of_one_stream_are_still_held_to_waits_for(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    waits_for: str,
    step_5_waits_for: str,
    at_step: str,
    case: str,
    subject: str,
) -> None:
    """multi-service-specs#C-113

    The control of the case above: the same move on orders#43, a pull request of its own in
    the same stream, is a merge before its producer when it does not wait for the add, and
    so is the remove when it does not wait for that move. One stream on both sides of the
    finding is no exemption; one pull request is.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    row = MOVE_IN_ORDERS.format(pull_request="orders#43", waits_for=waits_for)
    plant_line(tasks, STEP_5, [STEP_5, row])
    edit_row(tasks, "5", {"Waits for": step_5_waits_for})
    assert_found(
        run_b0(capsys, ws),
        case,
        blocker(TASKS, row_line(tasks, at_step), "merge-before-producer", subject),
    )


def test_side_by_side_streams_that_change_one_contract_are_shared_contract_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-191"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    edit_task(tasks, 3, "Contracts", T3_CHANGES_C1)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-191",
        blocker(TASKS, row_line(tasks, "S3"), "shared-contract-change", SHARED_C1),
    )


@pytest.mark.parametrize("relation", ["predecessor", "one-stream"])
def test_streams_in_order_or_one_stream_may_change_one_contract(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], relation: str
) -> None:
    """multi-service-specs#TC-164, multi-service-specs#TC-165"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    edit_task(tasks, 3, "Contracts", T3_CHANGES_C1)
    # Control: S3 changing C1 side by side with S2 fires on this copy.
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-191",
        blocker(TASKS, row_line(tasks, "S3"), "shared-contract-change", SHARED_C1),
    )
    if relation == "predecessor":
        edit_row(tasks, "S3", {"Predecessors": "S1, S2"})
    else:
        edit_task(tasks, 3, "Stream", "S2")
    assert_clean(run_b0(capsys, ws))


@pytest.mark.parametrize(
    ("case", "write_scope", "subject"),
    [
        ("multi-service-specs#TC-166", UNDER_EVENTS, SHARED_UNDER_EVENTS),
        (
            "multi-service-specs#TC-190",
            "orders/src/events/",
            "S2, S5 (orders/src/events/)",
        ),
    ],
    ids=["under", "same"],
)
def test_side_by_side_streams_whose_write_paths_overlap_are_shared_write_path(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    write_scope: str,
    subject: str,
) -> None:
    """multi-service-specs#TC-166, multi-service-specs#TC-190"""
    ws = copy_three_service(tmp_path)
    line = plant_stream_s5(ws, write_scope)
    assert_found(
        run_b0(capsys, ws), case, blocker(TASKS, line, "shared-write-path", subject)
    )


def test_a_stream_after_another_may_write_its_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-167"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    clean = tasks.read_bytes()
    # Control: the same path written side by side fires on this copy.
    line = plant_stream_s5(ws, "orders/src/events/")
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-190",
        blocker(TASKS, line, "shared-write-path", "S2, S5 (orders/src/events/)"),
    )
    tasks.write_bytes(clean)
    plant_stream_s5(ws, "orders/src/events/", predecessors="S2")
    assert_clean(run_b0(capsys, ws), SIX_TASKS)


def test_a_stream_after_a_predecessor_of_a_predecessor_may_write_its_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-114

    Side by side follows predecessors through other streams: S5 comes after S3 and S3 after
    S2, so S5 may write the path S2 writes although S2 is no direct predecessor of S5.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    # Control: S5 after S3 alone, which does not come after S2, is side by side with S2.
    line = plant_stream_s5(ws, "orders/src/events/", predecessors="S3")
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-190",
        blocker(TASKS, line, "shared-write-path", "S2, S5 (orders/src/events/)"),
    )
    edit_row(tasks, "S3", {"Predecessors": "S1, S2"})
    assert_clean(run_b0(capsys, ws), SIX_TASKS)


def test_a_path_prefix_counts_by_whole_segments(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-168"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    clean = tasks.read_bytes()
    # Control: a path under orders/src/events/ written side by side fires on this copy.
    line = plant_stream_s5(ws, UNDER_EVENTS)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-166",
        blocker(TASKS, line, "shared-write-path", SHARED_UNDER_EVENTS),
    )
    tasks.write_bytes(clean)
    lines = _lines(tasks)
    assert lines.count(S2_SCOPE) == 2  # Task 2's and Task 5's
    no_slash = "- **Write scope:** orders/src/events, orders/.scratch/S2/ (scratch)"
    _write_lines(tasks, [no_slash if line == S2_SCOPE else line for line in lines])
    plant_stream_s5(ws, "orders/src/events-v2/")
    assert_clean(run_b0(capsys, ws), SIX_TASKS)


# Cycles of changed contracts.


def test_a_cycle_of_changed_contracts_with_an_incompatible_change_is_contract_cycle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-169"""
    ws = copy_three_service(tmp_path)
    plant_c4(ws)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-169",
        blocker(DESIGN, row_line(design_of(ws), "C1"), "contract-cycle", "C1, C4"),
    )


@pytest.mark.parametrize("variant", ["compatible", "unchanged"])
def test_a_cycle_without_an_incompatible_change_among_changed_contracts_is_no_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], variant: str
) -> None:
    """multi-service-specs#TC-170, multi-service-specs#TC-171"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    plant_c4(ws)
    # Control: the plant fires contract-cycle before this case's change.
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-169",
        blocker(DESIGN, row_line(design, "C1"), "contract-cycle", "C1, C4"),
    )
    compatible = {"Backward compatible": "yes", MIGRATION: "-"}
    if variant == "compatible":
        edit_row(design, "C1", compatible)
        edit_row(design, "C4", compatible)
    else:
        edit_row(design, "C4", {"Version to": "v1", **compatible})
        plant_line(
            design, "  billing -->|C4 v2| orders", ["  billing -.->|C4 v1| orders"]
        )
        plant_line(
            design,
            "  orders->>billing: C4 v2 GetQuote",
            ["  orders->>billing: C4 v1 GetQuote"],
        )
    assert_clean(run_b0(capsys, ws), THREE_CONTRACTS)


def test_one_contract_cycle_finding_per_component_names_its_changed_contracts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-172"""
    ws = copy_three_service(tmp_path)
    plant_c5(ws)
    assert_found(
        run_b0(capsys, ws),
        "multi-service-specs#TC-172",
        blocker(DESIGN, row_line(design_of(ws), "C1"), "contract-cycle", "C1, C2, C5"),
    )


# tasks.md inputs no kind names: a missing bullet, a dangling reference, a cycle.


@pytest.mark.parametrize(
    ("old", "new", "named"),
    [
        ("- **Repository:** shipping", [], ("task 4", "Repository")),
        ("- **Stream:** S4", [], ("task 4", "Stream")),
        ("- **Stream:** S4", ["- **Stream:** S9"], ("task 4", "S9")),
        (STREAM_S4, ["| S4 | session-shipping | not started | S9 |"], ("S4", "S9")),
        (STEP_4, [STEP_4.replace("orders#41", "orders#99")], ("step 4", "orders#99")),
    ],
    ids=["no-repository", "no-stream", "task-stream", "predecessor", "waits-for"],
)
def test_a_task_or_a_plan_row_whose_relations_cannot_be_computed_is_could_not_measure(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    old: str,
    new: list[str],
    named: tuple[str, str],
) -> None:
    """multi-service-specs#TC-173"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    heading = line_of(tasks, T4_HEADING)
    line = plant_line(tasks, old, new)
    # A missing bullet is named at its task's heading, a dangling value at its own line.
    at = line if new else heading
    assert_unmeasured(run_b0(capsys, ws), f"{TASKS}:{at}: could not measure", *named)


@pytest.mark.parametrize(
    ("rows", "named"),
    [
        ({"S1": {"Predecessors": "S3"}}, ("S1", "S3")),
        (
            {"3": {"Waits for": "shipping#23"}, "4": {"Waits for": "billing#17"}},
            ("billing#17", "shipping#23"),
        ),
    ],
    ids=["predecessors", "waits-for"],
)
def test_a_cycle_in_predecessors_or_waits_for_is_could_not_measure(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    rows: Mapping[str, Mapping[str, str]],
    named: tuple[str, str],
) -> None:
    """multi-service-specs#TC-174"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    first = [edit_row(tasks, key, cells) for key, cells in rows.items()][0]
    run = run_b0(capsys, ws)
    assert_unmeasured(run, f"{TASKS}:{first}: could not measure", "cycle", *named)
    assert run.scan.startswith(SCAN_PREFIX)  # the scan line is still printed


# --- spec-check: inputs the readers cannot read exactly, each one exit 2 naming where ----------
# A reader never skips, re-decodes or crashes on what it cannot read: it stops the run, and the
# line it prints names the file as it sits in the workspace and the line at fault.

# A Mermaid block that none of the readers looks at, and that holds a message and a `click`.
UNREAD_BLOCK = [
    "```mermaid",
    "sequenceDiagram",
    "  orders->>billing: OrderPlaced",
    "  click orders",
    "```",
    "",
]
TASK_5_HEADING = "### Task 5: Remove C1 v1 from the events orders publishes"
STEP_5 = "| 5 | orders#42 | orders | S2 | remove C1@v1 | billing#17, shipping#23 |"
S2_BRIEF = f"{SPEC}/briefs/S2-orders.md"  # the orders brief as spec-check prints it


def assert_unmeasured_at(run: Run, where: str, *named: str) -> list[str]:
    """`assert_unmeasured`, and one could-not-measure line starts `<where>: could not measure`."""
    lines = assert_unmeasured(run, *named)
    assert any(line.startswith(f"{where}: could not measure") for line in lines), lines
    return lines


def _link_to(link: Path, target: Path) -> None:
    """Make `link` a link to `target`: a symlink, or on Windows, where a symlink needs a
    privilege, a directory junction. Skips when neither can be made (counted, never a pass)."""
    try:
        link.symlink_to(target, target_is_directory=True)
        return
    except OSError as error:
        if sys.platform != "win32":
            pytest.skip(
                f"no symlinks here ({type(error).__name__}): counted, never a pass"
            )
    done = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        pytest.skip(f"no junctions here ({done.stderr.strip()}): counted, never a pass")


@pytest.mark.parametrize(
    "plant",
    ["flow-heading", "above-first-flow", "contract-table", "notes-heading", "control"],
)
def test_a_mermaid_block_outside_the_places_the_readers_look_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """multi-service-specs#TC-201

    A block under one of the three fixed headings that is not the graph block or a flow's
    Before or After diagram is read by no reader, so it is refused at its line. The `control`
    row is the one place that was refused already: a block after the After diagram.
    """
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    assert_clean(run_b0(capsys, ws))
    clean = _lines(design)
    if plant == "flow-heading":
        at = insert_lines(design, "**Before**", UNREAD_BLOCK)
    elif plant == "above-first-flow":
        at = insert_lines(design, "### Flow: order placed", UNREAD_BLOCK)
    elif plant == "contract-table":
        class_diagram = ["```mermaid", "classDiagram", "  class Orders", "```", ""]
        at = insert_lines(design, "## Cross-service flows", class_diagram)
    elif plant == "notes-heading":
        # A heading that is no flow is refused first, so it is the line named.
        _write_lines(design, [*clean, "", "### Notes", "", *UNREAD_BLOCK])
        at = len(clean) + 2
    else:
        _write_lines(design, [*clean, "", *UNREAD_BLOCK])
        at = len(clean) + 2
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{DESIGN}:{at}")
    assert run.scan.startswith(SCAN_PREFIX)


@pytest.mark.parametrize(
    "heading",
    [
        "### task 5: Remove C1 v1 from the events orders publishes",
        "### Tasks 5: Remove C1 v1 from the events orders publishes",
        "### TASK 5: Remove C1 v1 from the events orders publishes",
        "### T5: Remove C1 v1 from the events orders publishes",
        "### Task5: Remove C1 v1 from the events orders publishes",
        "### 5. Remove C1 v1 from the events orders publishes",
        "### **Task 5:** Remove C1 v1 from the events orders publishes",
    ],
    ids=["lower", "plural", "upper", "short", "no-space", "numbered", "bold"],
)
def test_a_task_heading_that_does_not_read_task_id_title_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], heading: str
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    edit_task(tasks, 5, "Repository", "payments")
    # Control: under its right heading the block is read, and its Repository is a finding.
    control = run_b0(capsys, ws)
    assert [(f.kind, f.subject) for f in control.findings] == [
        ("task-repo-not-node", "payments")
    ]
    line = plant_line(tasks, TASK_5_HEADING, [heading])
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{TASKS}:{line}")


@pytest.mark.parametrize(
    "heading",
    [
        "### flow: refund issued",
        "### Flows: refund issued",
        "### FLOW: refund issued",
        "### Refund issued flow",
        "### Notes",
    ],
    ids=["lower", "plural", "upper", "name-first", "notes"],
)
def test_a_flow_heading_that_does_not_read_flow_name_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], heading: str
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    plant_refund_flow(
        design, _lines(design), "After", "shipping->>billing: C9 v1 RefundRequested"
    )
    # Control: under its right heading the flow is read, and its message names no contract.
    control = run_b0(capsys, ws)
    assert [(f.kind, f.subject) for f in control.findings] == [
        ("message-without-contract", "shipping -> billing")
    ]
    line = plant_line(design, "### Flow: refund issued", [heading])
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{DESIGN}:{line}")


def test_a_list_item_nested_under_a_task_bullet_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-120"""
    # Control: written on the bullet's own line, the path overlaps S2's and is a finding.
    one_line = copy_three_service(tmp_path / "one-line")
    plant_stream_s5(one_line, UNDER_EVENTS)
    control = run_b0(capsys, one_line)
    assert [f.kind for f in control.findings] == ["shared-write-path"], control.out
    ws = copy_three_service(tmp_path / "nested")
    plant_stream_s5(ws, "orders/docs/")
    tasks = tasks_of(ws)
    scope = "- **Write scope:** orders/docs/, orders/.scratch/S5/ (scratch)"
    line = plant_line(tasks, scope, [scope, f"  - {UNDER_EVENTS}"])
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{TASKS}:{line + 1}", "Write scope")
    assert "shared-write-path" not in run.out


@pytest.mark.parametrize("bullet", spec_tables.TASK_FIELDS)
def test_a_list_item_nested_under_any_of_the_four_task_bullets_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bullet: str
) -> None:
    """multi-service-specs#C-120

    Each of the four bullets is one line, so an item nested under any of them would be dropped
    unread. Control: the fixture's own tasks nest an item under the template's Acceptance
    criteria bullet, which is none of the four, and read clean.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    assert (
        "  - [ ] billing issues an invoice for each C1 v2 OrderPlaced event."
        in _lines(tasks)
    )
    assert_clean(run_b0(capsys, ws))
    lines = _lines(tasks)
    heading = lines.index("### Task 3: Move billing's invoices to C1 v2")
    at = next(
        at
        for at in range(heading, len(lines))
        if lines[at].startswith(f"- **{bullet}:**")
    )
    _write_lines(tasks, [*lines[: at + 1], "  - an item under it", *lines[at + 1 :]])
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{TASKS}:{at + 2}", "task 3", bullet)


# The five master tables, and for each the file that holds it and its last row.
MASTER_TABLES = ["services", "contracts", "streams", "merge-order", "team-map"]
# Prose that quotes a shell pipe: it holds a pipe and is no table row.
PIPE_SENTENCE = "Run it with `dotnet test | tee c2.log` in billing."


def _last_row(ws: Path, table: str) -> tuple[Path, str]:
    return {
        "services": (design_of(ws), SHIPPING_SERVICE),
        "contracts": (design_of(ws), C2_ROW),
        "streams": (tasks_of(ws), STREAM_S4),
        "merge-order": (tasks_of(ws), STEP_5),
        "team-map": (ws / MAP_FILE, TEAM_ROWS["payments"]),
    }[table]


@pytest.mark.parametrize("table", MASTER_TABLES)
def test_a_table_row_after_a_blank_line_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], table: str
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    path, last = _last_row(ws, table)
    assert_clean(run_b0(capsys, ws))
    blank = insert_lines(path, last, [""])
    run = run_b0(capsys, ws)
    where = MAP_SHOWN if table == "team-map" else f"{SPEC}/{path.name}"
    assert_unmeasured_at(run, f"{where}:{blank + 1}")


@pytest.mark.parametrize("table", MASTER_TABLES)
def test_a_table_row_two_lines_below_its_table_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], table: str
) -> None:
    """multi-service-specs#C-120

    A blank line and a sentence lie between the table and its last row. The search for a
    stranded row goes on to the end of the section or block: it does not stop at the line
    after the table.
    """
    ws = copy_three_service(tmp_path)
    path, last = _last_row(ws, table)
    assert_clean(run_b0(capsys, ws))
    first = insert_lines(path, last, ["", "The last row follows below."])
    run = run_b0(capsys, ws)
    where = MAP_SHOWN if table == "team-map" else f"{SPEC}/{path.name}"
    assert_unmeasured_at(run, f"{where}:{first + 2}")


@pytest.mark.parametrize("table", MASTER_TABLES)
def test_a_sentence_holding_a_pipe_below_a_table_is_no_stranded_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], table: str
) -> None:
    """multi-service-specs#C-120

    A later line is a stranded row only when it starts with a pipe, as every line of these
    tables does. Prose below a table that quotes a shell pipe or an edge label is no row, so
    the run reads on. The two cases above are this one's control: a real row there is refused.
    """
    ws = copy_three_service(tmp_path)
    path, last = _last_row(ws, table)
    plant_line(path, last, [last, "", PIPE_SENTENCE])
    assert_clean(run_b0(capsys, ws))


@pytest.mark.parametrize("below", ["row", "sentence"])
def test_below_a_table_written_without_leading_pipes_a_line_holding_a_pipe_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], below: str
) -> None:
    """multi-service-specs#C-120

    A table may be written without its outer pipes, and then a row cannot be told from a
    sentence that holds a pipe. A row stranded below such a table must not be dropped without
    a word, so there any later line that holds a pipe stops the run. Control: the same table
    whole is read, and its step 5 is a finding.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    edit_row(tasks, "5", {"Waits for": "billing#17"})
    lines = _lines(tasks)
    start = lines.index("## Merge and deploy order")
    bare = [
        line.removeprefix("|").removesuffix("|").strip() for line in lines[start + 1 :]
    ]
    _write_lines(tasks, [*lines[: start + 1], *bare])
    control = run_b0(capsys, ws)
    assert [f.kind for f in control.findings] == ["merge-before-producer"], control.out
    (step_5,) = (line for line in bare if line.startswith("5 | "))
    if below == "row":
        at = insert_lines(tasks, step_5, [""]) + 1
    else:
        _write_lines(tasks, [*_lines(tasks), "", PIPE_SENTENCE])
        at = len(_lines(tasks))
    assert_unmeasured_at(run_b0(capsys, ws), f"{TASKS}:{at}")


def test_a_merge_step_after_a_blank_line_is_not_dropped_without_a_word(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-120

    The loss that nothing else shows: the scan line counts no merge steps, so a run that
    dropped step 5 printed the clean line. Control: step 5, read, is a finding.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    line = edit_row(tasks, "5", {"Waits for": "billing#17"})
    control = run_b0(capsys, ws)
    assert [(f.kind, f.line) for f in control.findings] == [
        ("merge-before-producer", line)
    ]
    blank = insert_lines(tasks, _lines(tasks)[line - 1], [""])
    assert_unmeasured_at(run_b0(capsys, ws), f"{TASKS}:{blank + 1}")


@pytest.mark.parametrize("document", ["design.md", "tasks.md"])
def test_a_spec_document_that_is_a_link_loop_is_could_not_measure_where_it_sits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], document: str
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    loop = spec_of(ws) / document
    loop.unlink()
    _link_to(loop, loop)
    # Run in process: a traceback out of `main` fails this test instead of printing a line.
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{SPEC}/{document}")
    assert run.scan.startswith(SCAN_PREFIX)


def test_an_agents_md_that_is_a_link_loop_is_could_not_measure_where_it_sits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    loop = ws / "AGENTS.md"
    loop.unlink()
    _link_to(loop, loop)
    run = run_spec_check(capsys, "--workspace", str(ws))
    assert_unmeasured_at(run, "AGENTS.md")


@pytest.mark.parametrize("linked", ["briefs", "tasks.md", "child-agents-md"])
def test_an_input_linked_out_of_the_workspace_is_named_where_it_sits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], linked: str
) -> None:
    """multi-service-specs#C-124

    The could-not-measure line names the refused input by the path it sits at, as a finding
    line does, not by its bare name or by the folder it leads to.
    """
    ws = copy_three_service(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    if linked == "briefs":
        shutil.rmtree(spec_of(ws) / "briefs")
        where, link = f"{SPEC}/briefs", spec_of(ws) / "briefs"
    elif linked == "tasks.md":
        where, link = TASKS, spec_of(ws) / "tasks.md"
        link.unlink()
    else:
        where, link = "billing/AGENTS.md", ws / "billing" / "AGENTS.md"
        link.unlink()
    _link_to(link, outside)
    assert_unmeasured_at(run_b0(capsys, ws), where, "outside the workspace")


@pytest.mark.parametrize(
    ("plant", "printable", "escaped"),
    [
        ("stream-bullet", "SX", "S\x1b[31mX"),
        ("predecessor-cell", "S1x", "S1\x7fx"),
    ],
)
def test_a_could_not_measure_line_prints_a_control_character_value_as_unprintable(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    plant: str,
    printable: str,
    escaped: str,
) -> None:
    """multi-service-specs#TC-610"""
    lines: dict[str, int] = {}
    runs: dict[str, Run] = {}
    for label, value in (("printable", printable), ("escaped", escaped)):
        ws = copy_three_service(tmp_path / label)
        tasks = tasks_of(ws)
        if plant == "stream-bullet":
            lines[label] = edit_task(tasks, 1, "Stream", value)
        else:
            lines[label] = edit_row(tasks, "S2", {"Predecessors": value})
        runs[label] = run_b0(capsys, ws)
    # Guard: a printable value is quoted, so the line below comes from the control character.
    quoted = assert_unmeasured_at(
        runs["printable"], f"{TASKS}:{lines['printable']}", printable
    )
    assert not any("unprintable" in line for line in quoted), quoted
    run = runs["escaped"]
    where = f"{TASKS}:{lines['escaped']}"
    unmeasured = assert_unmeasured_at(run, where)
    assert f"{where}: could not measure: unprintable value" in unmeasured
    assert "\x1b" not in run.out + run.err and "\x7f" not in run.out + run.err
    # No part of the value is echoed, not even the printable part around the character.
    assert "[31m" not in run.out and "S?" not in run.out and "1?x" not in run.out


def test_could_not_measure_prints_its_location_without_following_a_link(
    tmp_path: Path,
) -> None:
    """multi-service-specs#C-124"""
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = ws / "linked"
    _link_to(link, outside)
    problem = spec_tables.CouldNotMeasure(link, 7, "it is a link")
    # The location is where the link sits, not where it leads (and not its bare name).
    assert problem.render(ws) == "linked:7: could not measure: it is a link"
    assert spec_tables.shown(link / "x.md", ws) == "linked/x.md"
    assert spec_tables.shown(outside / "x.md", ws) == "x.md"


def _guard_answering_with(
    monkeypatch: pytest.MonkeyPatch, name: str, answer: Path
) -> None:
    """Make `workspace.guard` return `answer` as the path to open for every path called `name`
    that it lets through. Replaces code, to prove the readers open the path the guard returns:
    a guard that answers with another file makes the difference visible on every platform."""
    real = workspace.guard

    def guard(
        root: Path, cited: str | Path, base: Path | None = None
    ) -> workspace.GuardedPath:
        guarded = real(root, cited, base)
        if guarded.path is None or Path(cited).name != name:
            return guarded
        return workspace.GuardedPath(guarded.cited, answer, None)

    monkeypatch.setattr(workspace, "guard", guard)


@pytest.mark.parametrize(
    "target",
    ["design.md", "tasks.md", "S3-billing.md", "order-placed.md", "team-map.md"],
)
def test_every_reader_opens_the_path_the_guard_returned(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    """multi-service-specs#C-124"""
    ws = copy_three_service(tmp_path)
    spec = spec_of(ws)
    path = {
        "design.md": spec / "design.md",
        "tasks.md": spec / "tasks.md",
        "S3-billing.md": spec / "briefs" / "S3-billing.md",
        "order-placed.md": ws / ORDER_PLACED,
        "team-map.md": ws / MAP_FILE,
    }[target]
    extra = ["--flows", str(path)] if target == "order-placed.md" else []
    assert run_b0(capsys, ws, *extra).code == 0
    lines = _lines(path)
    planted = {
        "design.md": [
            "  orders->>billing: OrderPlaced" if line == AFTER_C1_BILLING else line
            for line in lines
        ],
        "tasks.md": [
            "- **Stream:** S9" if line == "- **Stream:** S4" else line for line in lines
        ],
        "S3-billing.md": [
            "- Repository: ledger" if line == "- Repository: billing" else line
            for line in lines
        ],
        "order-placed.md": [*lines, "", "contract: C9 v1 -> billing"],
        "team-map.md": ["# a map file with no team map"],
    }[target]
    answer = tmp_path / "answer" / target
    answer.parent.mkdir()
    _write_lines(answer, planted)
    _guard_answering_with(monkeypatch, target, answer)
    run = run_b0(capsys, ws, *extra)
    named = {
        "design.md": "message-without-contract",
        "tasks.md": "S9",
        "S3-billing.md": "brief-service-unknown",
        "order-placed.md": "unknown-contract",
        "team-map.md": "no team-map block",
    }[target]
    assert run.code != 0 and named in run.out, run.out
    # The file is still named where it sits, never by the path it was read from.
    assert "answer" not in run.out


def test_the_spec_folder_is_asked_about_at_the_path_the_guard_returned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#C-124

    The folder `--spec` names is asked about at the path the guard returned, as each reader
    above opens the path the guard returned. A guard that answers with a place where nothing
    sits makes the difference visible on every system: the run says the argument is no
    folder, where the folder as given is one. Control: the run before the guard is replaced.
    """
    ws = copy_three_service(tmp_path)
    assert_clean(run_b0(capsys, ws))
    _guard_answering_with(monkeypatch, SLUG, tmp_path / "answer")
    lines = assert_unmeasured(run_b0(capsys, ws), "--spec", SLUG)
    assert any("is not a folder" in line for line in lines), lines


def test_a_spec_argument_that_climbs_out_through_a_link_is_never_opened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-124

    `<ws>/link/../.specs/<slug>` reads as `<ws>/.specs/<slug>` to the guard. Where a dot-dot
    after a link leads out of the workspace (POSIX; Windows folds it first), the run must still
    read only what the guard checked: here that is nothing, the folder is not there.
    """
    if sys.platform == "win32":
        pytest.skip("Windows folds a dot-dot before it opens: counted, never a pass")
    ws = copy_three_service(tmp_path)
    outside = tmp_path / "outside"
    (outside / "dir").mkdir(parents=True)
    (outside / ".specs").mkdir()
    shutil.move(spec_of(ws), outside / ".specs" / SLUG)
    plant_task_6(outside / ".specs" / SLUG)
    (ws / "link").symlink_to(outside / "dir", target_is_directory=True)
    run = run_spec_check(
        capsys, "--workspace", str(ws), "--spec", f"{ws}/link/../.specs/{SLUG}"
    )
    assert_unmeasured(run, "--spec")
    assert "payments" not in run.out + run.err


def test_a_dot_dot_in_the_spec_argument_is_folded_before_any_path_is_probed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#C-124, in a form that runs on every system

    `<ws>/orders/../.specs/<slug>` names the spec folder through a dot-dot. The guard reads a
    path lexically, so the run folds the argument once and derives every later path from the
    result: no path it asks the system about, and none it hands to the guard, still holds a
    dot-dot for the system to follow.
    """
    ws = copy_three_service(tmp_path)
    seen: list[str] = []
    real_present, real_guard = workspace.present, workspace.guard

    def present(path: Path) -> bool:
        seen.append(str(path))
        return real_present(path)

    def guard(
        root: Path, cited: str | Path, base: Path | None = None
    ) -> workspace.GuardedPath:
        seen.extend(str(path) for path in (root, cited, base) if path is not None)
        return real_guard(root, cited, base)

    # Replaces code with recorders that call through, to keep a record of every path the run
    # probes or hands to the guard: the paths are the subject, and no outcome shows them.
    monkeypatch.setattr(workspace, "present", present)
    monkeypatch.setattr(workspace, "guard", guard)
    spec = f"{ws}{os.sep}orders{os.sep}..{os.sep}.specs{os.sep}{SLUG}"
    run = run_spec_check(capsys, "--workspace", str(ws), "--spec", spec)
    assert_clean(run)
    # The surface: the design, tasks.md, the briefs folder and each brief went through.
    for name in ("design.md", "tasks.md", "briefs", *BRIEFS):
        assert any(Path(path).name == name for path in seen), (name, seen)
    climbing = [path for path in seen if ".." in Path(path).parts]
    assert not climbing, climbing


def test_a_dangling_link_named_tasks_md_is_could_not_measure_not_absent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-120

    A link that leads nowhere is still an entry named `tasks.md`: the run must not take it
    for "no tasks.md yet" and leave the task checks out with exit 0. Control: with no entry
    there at all, that is what the run says.
    """
    ws = copy_three_service(tmp_path)
    tasks = tasks_of(ws)
    tasks.unlink()
    control = run_b0(capsys, ws)
    assert control.code == 0 and TASKS_ABSENT in control.scan, control.out
    gone = spec_of(ws) / "gone"
    gone.mkdir()
    _link_to(tasks, gone)
    gone.rmdir()
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, TASKS)
    assert TASKS_ABSENT not in run.out


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le"], ids=["bom", "no-bom"])
@pytest.mark.parametrize("target", ["design", "tasks", "brief", "flows", "agents"])
def test_an_input_in_another_encoding_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], target: str, encoding: str
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    spec = spec_of(ws)
    extra: list[str] = []
    kinds: list[str] = []
    if target == "design":
        path, shown_as = spec / "design.md", DESIGN
    elif target == "tasks":
        path, shown_as = spec / "tasks.md", TASKS
    elif target == "agents":
        # A child's rules file, which the team-map search reads: a second team map could hide
        # in it.
        path, shown_as = ws / "billing" / "AGENTS.md", "billing/AGENTS.md"
    elif target == "brief":
        path, shown_as = spec / "briefs" / "S2-orders.md", f"{SPEC}/briefs/S2-orders.md"
        plant_line(path, "- Repository: orders", ["- Repository: ledger"])
        kinds = ["brief-service-unknown"]
    else:
        path, shown_as = ws / ORDER_PLACED, ORDER_PLACED
        _write_lines(path, [*_lines(path), "", "contract: C9 v1 -> billing"])
        extra = ["--flows", str(path)]
        kinds = ["unknown-contract"]
    # Control: as UTF-8 the file is read, and a brief's or a flows document's planted defect
    # is a finding.
    control = run_b0(capsys, ws, *extra)
    assert [f.kind for f in control.findings] == kinds, control.out
    path.write_bytes(path.read_text(encoding="utf-8").encode(encoding))
    run = run_b0(capsys, ws, *extra)
    assert_unmeasured_at(run, f"{shown_as}:1")
    assert NO_VERDICT not in run.lines


def test_a_byte_that_is_not_utf8_is_named_at_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    line = line_of(design, "| orders | touched | 1 |")
    design.write_bytes(
        design.read_bytes().replace(b"| orders | touched", b"| ord\xffers | touched")
    )
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{DESIGN}:{line}")
    assert "?" not in run.out, run.out


def test_a_byte_order_mark_and_crlf_line_ends_read_as_the_same_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-120

    The control of the encoding cases: the two forms a Windows editor writes are still read.
    """
    ws = copy_three_service(tmp_path)
    for path in (design_of(ws), tasks_of(ws), spec_of(ws) / "briefs" / "S2-orders.md"):
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes().replace(b"\n", b"\r\n"))
    assert_clean(run_b0(capsys, ws))


@pytest.mark.parametrize("first_line", ["graph-heading", "team-map-marker"])
def test_a_byte_order_mark_before_a_first_line_the_readers_need_is_dropped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], first_line: str
) -> None:
    """multi-service-specs#C-120

    The mark sits on the first line, so only a file whose first line is read can show that it
    was dropped: a design that opens with the graph heading, and a map file that opens with
    the team map's begin marker. Left in place, the mark makes that line no heading and
    no marker. Control: the same file without the mark reads clean.
    """
    ws = copy_three_service(tmp_path)
    if first_line == "graph-heading":
        path, opening = design_of(ws), "## Service dependency graph"
    else:
        path, opening = ws / MAP_FILE, TEAM_MAP_BEGIN
    lines = _lines(path)
    _write_lines(path, lines[lines.index(opening) :])
    assert_clean(run_b0(capsys, ws))
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert path.read_bytes().startswith(b"\xef\xbb\xbf" + opening.encode()[:8])
    assert_clean(run_b0(capsys, ws))


def _made_unsearchable(folder: Path) -> bool:
    """Mode 000, and whether the system now refuses to look inside it: not on Windows, nor as
    root."""
    folder.chmod(0)
    try:
        (folder / ".git").stat()
    except PermissionError:
        return True
    except OSError:
        return False
    return False


def test_a_child_folder_the_run_cannot_search_is_could_not_measure_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    data = ws / "pgdata"  # not a repository: a container volume next to the services
    data.mkdir()
    try:
        if not _made_unsearchable(data):
            pytest.skip("a mode-000 folder is searchable here: counted, never a pass")
        run = run_b0(capsys, ws)
        assert_unmeasured_at(run, "pgdata")
        assert "Errno" not in run.out + run.err
    finally:
        data.chmod(stat.S_IRWXU)


@pytest.mark.parametrize(
    "entry",
    [
        "child-folder",
        "child-agents-md",
        "tasks-md",
        "brief",
        "workspace-folder",
        "spec-folder",
    ],
)
def test_an_entry_the_system_refuses_to_stat_is_could_not_measure_naming_it(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    entry: str,
) -> None:
    """multi-service-specs#C-120

    The last two rows are the folders the path arguments name: a refused stat of one is could
    not measure naming the argument, never an error line that prints the machine's path.
    """
    ws = copy_three_service(tmp_path)
    if entry == "child-folder":
        (ws / "pgdata").mkdir()
    refused, where = {
        "child-folder": (ws / "pgdata" / ".git", "pgdata"),
        "child-agents-md": (ws / "billing" / "AGENTS.md", "billing/AGENTS.md"),
        "tasks-md": (tasks_of(ws), TASKS),
        "brief": (spec_of(ws) / "briefs" / "S2-orders.md", S2_BRIEF),
        "workspace-folder": (ws, "--workspace"),
        "spec-folder": (spec_of(ws), "--spec"),
    }[entry]
    # The entry as the run is given it and as the guard resolves it: a reader may hold either.
    named = {
        os.path.normcase(os.path.abspath(refused)),
        os.path.normcase(os.path.realpath(refused)),
    }

    def refusing(
        real: Callable[..., os.stat_result],
    ) -> Callable[..., os.stat_result]:
        def stat_unless_refused(
            path: object, *args: object, **kwargs: object
        ) -> os.stat_result:
            # A file descriptor or bytes goes through to the real call.
            if (
                isinstance(path, (str, Path))
                and os.path.normcase(os.path.abspath(path)) in named
            ):
                raise PermissionError(errno.EACCES, "Permission denied", str(path))
            return real(path, *args, **kwargs)

        return stat_unless_refused

    # Replaces code, to simulate what Windows cannot make: an entry the run may not look at, as
    # a folder without search permission is on Linux (the chmod case above is the real one).
    monkeypatch.setattr(os, "stat", refusing(os.stat))
    monkeypatch.setattr(os, "lstat", refusing(os.lstat))
    run = run_b0(capsys, ws)
    if where.startswith("--"):
        # A path argument is named by its flag and its folder's own name.
        lines = assert_unmeasured(run, where)
        named_as = f"the {where} folder {refused.name}: "
        assert any(named_as in line for line in lines), lines
    else:
        assert_unmeasured_at(run, where)
    assert "Errno" not in run.out + run.err
    assert str(tmp_path) not in run.out + run.err


@pytest.mark.parametrize("table", ["services", "merge-order"])
def test_a_wave_or_a_step_of_thousands_of_digits_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], table: str
) -> None:
    """multi-service-specs#C-120"""
    column, key = ("Wave", "orders") if table == "services" else ("Step", "5")
    lines: dict[str, int] = {}
    runs: dict[str, Run] = {}
    # Control: a long but sane number is read (the waves keep their order, so nothing fires).
    for label, value in (("control", "100000"), ("plant", "9" * 4400)):
        ws = copy_three_service(tmp_path / label)
        path = design_of(ws) if table == "services" else tasks_of(ws)
        if table == "services":
            set_waves(path, 1, 100001, 100001)
        lines[label] = edit_row(path, key, {column: value})
        runs[label] = run_b0(capsys, ws)
    assert runs["control"].code == 0, runs["control"].out
    where = f"{SPEC}/{'design' if table == 'services' else 'tasks'}.md:{lines['plant']}"
    assert_unmeasured_at(runs["plant"], where, column)


def test_an_empty_team_map_block_is_could_not_measure_at_its_begin_marker(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#C-120"""
    ws = copy_three_service(tmp_path)
    lines = _lines(ws / MAP_FILE)
    begin, end = lines.index(TEAM_MAP_BEGIN), lines.index(TEAM_MAP_END)
    _write_lines(ws / MAP_FILE, lines[: begin + 1] + lines[end:])
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{MAP_SHOWN}:{begin + 1}", "team-map")


@pytest.mark.parametrize("block", ["graph", "last-diagram"])
def test_a_code_block_that_is_never_closed_is_named_at_its_opening_fence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], block: str
) -> None:
    """multi-service-specs#C-120

    One missing closing fence turns every later fence the other way round, so the sections
    after it vanish; the fault is named where it is, not as a missing section.
    """
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    lines = _lines(design)
    openers = [at for at, line in enumerate(lines) if line == "```mermaid"]
    opening = openers[0] if block == "graph" else openers[-1]
    closing = lines.index("```", opening + 1)
    _write_lines(design, [*lines[:closing], *lines[closing + 1 :]])
    run = run_b0(capsys, ws)
    assert_unmeasured_at(run, f"{DESIGN}:{opening + 1}")


# A code block with no closing fence, and no Mermaid block.
NEVER_CLOSED = ["```bash", "uv run pytest"]


def _plan_tables_first(tasks: Path) -> None:
    """Move `## Streams` and `## Merge and deploy order` above `## Task List`: an order the
    readers accept, in which a block left open in a task hides the tasks below it and nothing
    else."""
    lines = _lines(tasks)
    task_list, streams = lines.index("## Task List"), lines.index("## Streams")
    _write_lines(
        tasks,
        [*lines[:task_list], *lines[streams:], "", *lines[task_list:streams]],
    )


def _second_team_map(ws: Path) -> list[str]:
    """The workspace's team-map block, to plant as a second one in a child's AGENTS.md."""
    lines = _lines(ws / MAP_FILE)
    return lines[lines.index(TEAM_MAP_BEGIN) : lines.index(TEAM_MAP_END) + 1]


@pytest.mark.parametrize(
    "document",
    [
        "design",
        "tasks",
        "brief",
        "brief-before-another-block",
        "flows",
        "workspace-agents",
        "child-agents",
    ],
)
def test_a_code_block_that_is_never_closed_is_could_not_measure_in_every_document(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], document: str
) -> None:
    """multi-service-specs#C-120

    A block with no closing fence hides every line below it, so each document the readers
    parse refuses it at its opening fence: the design, `tasks.md`, a brief, a flow document
    and each `AGENTS.md` searched for the team map. Each control runs first and shows what the
    block would hide: a finding, a second team map, or nothing (the clean line). In
    `brief-before-another-block` a whole block follows the open one, whose opening fence
    must not be taken for the missing closing fence.
    """
    ws = copy_three_service(tmp_path)
    spec = spec_of(ws)
    extra: list[str] = []
    kinds: list[str] = []
    refused = ""  # what the control's own could-not-measure line names, when it has one
    if document == "design":
        path, shown_as = design_of(ws), DESIGN
        lines = _lines(path)
        planted, at = [*lines, "", *NEVER_CLOSED], len(lines) + 2
    elif document == "tasks":
        path, shown_as = tasks_of(ws), TASKS
        _plan_tables_first(path)
        edit_task(path, 5, "Repository", "payments")
        kinds = ["task-repo-not-node"]
        lines = _lines(path)
        at = lines.index(TASK_5_HEADING) + 1
        planted = [*lines[: at - 1], *NEVER_CLOSED, "", *lines[at - 1 :]]
    elif document in ("brief", "brief-before-another-block"):
        path, shown_as = spec / "briefs" / "S2-orders.md", S2_BRIEF
        plant_line(path, "- Repository: orders", ["- Repository: ledger"])
        kinds = ["brief-service-unknown"]
        lines = _lines(path)
        at = lines.index("## Service") + 1
        planted = [*lines[: at - 1], *NEVER_CLOSED, "", *lines[at - 1 :]]
        if document == "brief-before-another-block":
            planted += ["", "```text", "an example", "```"]
    elif document == "flows":
        path, shown_as = ws / ORDER_PLACED, ORDER_PLACED
        hop = ["", "contract: C9 v1 -> billing"]
        lines = _lines(path)
        _write_lines(path, [*lines, *hop])
        extra = ["--flows", str(path)]
        kinds = ["unknown-contract"]
        planted, at = [*lines, "", *NEVER_CLOSED, *hop], len(lines) + 2
    elif document == "workspace-agents":
        path, shown_as = ws / "AGENTS.md", "AGENTS.md"
        lines = _lines(path)
        planted, at = [*lines, "", *NEVER_CLOSED], len(lines) + 2
    else:
        path, shown_as = ws / "billing" / "AGENTS.md", "billing/AGENTS.md"
        lines, block = _lines(path), _second_team_map(ws)
        _write_lines(path, [*lines, "", *block])
        refused = "team-map blocks"  # the map file, the pointer and this copy
        planted, at = [*lines, "", *NEVER_CLOSED, "", *block], len(lines) + 2
    control = run_b0(capsys, ws, *extra)
    if refused:
        assert_unmeasured(control, refused)
    else:
        assert [f.kind for f in control.findings] == kinds, control.out
        assert control.code == (1 if kinds else 0), control.out
    _write_lines(path, planted)
    assert planted[at - 1] == NEVER_CLOSED[0]
    run = run_b0(capsys, ws, *extra)
    assert_unmeasured_at(run, f"{shown_as}:{at}")
    if refused:
        assert refused not in run.out, run.out


LONGER_FENCE = [
    "````markdown",
    "```mermaid",
    "flowchart LR",
    "  orders -->|C9| ledger",
    "```",
    "````",
]
OTHER_FENCE = ["~~~markdown", "```bash", "uv run pytest", "```", "~~~"]


@pytest.mark.parametrize(
    ("example", "place"),
    [
        (LONGER_FENCE, "under-the-last-flow"),
        (OTHER_FENCE, "under-the-last-flow"),
        (LONGER_FENCE, "above-the-sections"),
        (LONGER_FENCE, "tasks"),
    ],
    ids=["longer-fence", "other-character", "above-the-sections", "tasks"],
)
def test_an_example_block_inside_a_longer_or_another_fence_is_one_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], example: list[str], place: str
) -> None:
    """multi-service-specs#C-120

    A fence closes only on a fence line of its own character, at least as long as the line
    that opened it and with nothing after it. So four backticks around an example that
    itself holds a three-backtick block, or tildes around one, are one block: its lines are
    an example, an edge in it is no edge of the graph, and the run reads on.
    """
    ws = copy_three_service(tmp_path)
    if place == "tasks":
        path = tasks_of(ws)
        _write_lines(path, [*_lines(path), "", *example])
    elif place == "under-the-last-flow":
        path = design_of(ws)
        _write_lines(path, [*_lines(path), "", *example])
    else:
        insert_lines(design_of(ws), "## Service dependency graph", [*example, ""])
    assert_clean(run_b0(capsys, ws))


@pytest.mark.parametrize(
    ("lines", "blocks"),
    [
        (LONGER_FENCE, [(1, 6, "markdown")]),
        (OTHER_FENCE, [(1, 5, "markdown")]),
        (["```text", "a", "`````", "b"], [(1, 3, "text")]),
        (["````text", "a", "```", "b"], [(1, None, "text")]),
        (["```text", "~~~", "a", "```"], [(1, 4, "text")]),
        (["```text", "```bash", "a", "```"], [(1, 4, "text")]),
        (["```", "a", "```  ", "```bash", "b", "```"], [(1, 3, ""), (4, 6, "bash")]),
        (["   ```text", "a", "  ```"], [(1, 3, "text")]),
        (["```make test``` runs the tests", "a"], []),
        (["~~~text `x`", "a", "~~~"], [(1, 3, "text")]),
    ],
    ids=[
        "shorter-inside",
        "other-character-inside",
        "a-longer-fence-closes",
        "a-shorter-fence-does-not",
        "another-character-does-not",
        "an-info-string-does-not",
        "two-blocks",
        "indented",
        "inline-code-opens-none",
        "a-tilde-fence-may-hold-backticks",
    ],
)
def test_a_fence_closes_on_a_bare_fence_line_of_its_character_and_length(
    lines: list[str], blocks: list[tuple[int, int | None, str]]
) -> None:
    """multi-service-specs#C-120

    The blocks the readers see, and the lines they skip as fenced: every line of a block, its
    fence lines included, and no line outside one.
    """
    document = spec_tables.parse_document(PLANT, "\n".join(lines) + "\n")
    read = [
        (fence.open_line, fence.close_line, fence.info)
        for fence in spec_tables.fences(document)
    ]
    assert read == blocks
    inside = {
        number
        for first, last, _ in blocks
        for number in range(first, (last or len(lines)) + 1)
    }
    assert {line.number for line in document.lines if line.fenced} == inside


# --- the shipped modules cite no id of the plan they were built from --------------------------

# The ids a plan numbers its parts with: an acceptance criterion, a requirement, a
# clarification, a test case, a decision, a use case or a change after approval
# (`multi-service-specs#AC-21`), a gap (`G-<n>`), a condition to test (`C-<n>`), a design section, a
# question or a risk, and a stream's decision (`S<n>-D<n>`, a stream id and a decision id joined by a
# hyphen). That plan is never committed here, so an id of it in a shipped module points at a document
# no reader can open; a module says the rule in plain words instead.
SPEC_ID_RE = re.compile(
    r"\b(?:AC|NFR|CL|TC|D|UC|CH|G|C)-\d+|\bdesign \d+(?:\.\d+)?\b|\b[QR]\d+\b|\bS\d+-D\d+\b"
)
# One of each form of id, built from parts so that this file holds none of them bare.
PLANTED_IDS = tuple(
    "".join(parts)
    for parts in (
        ("AC", "-21"),
        ("NFR", "-08"),
        ("CL", "-18"),
        ("TC", "-150"),
        ("D", "-6"),
        ("UC", "-03"),
        ("CH", "-12"),
        ("G", "-5"),
        ("C", "-02"),
        ("design", " 5.2"),
        ("design", " 10.1"),
        ("design", " 13"),
        ("Q", "6"),
        ("R", "15"),
        ("S", "5-D43"),
    )
)
# Text that sits beside an id's shape in the modules and is none: a file name, a gate, an
# example heading, ids of the contracts and streams a spec declares, an encoding, a stream id
# or a decision number on its own, and a stream's decision id with a letter run into either end.
NOT_IDS = (
    "reads `design.md` and the design gate",
    "an example heading `### Task 1: <title>`",
    "`C1 v2 OrderPlaced` and the stream S1",
    "the file is not UTF-8 text",
    "wave 2 and step 4",
    "the stream S5, then a bare D43",
    "stream S5 and decision D 43",
    "the tag X" + "S" + "5-D43" + " in a hash",
    "the tag " + "S" + "5-D43" + "x in a hash",
    "the form `CH-<n>` and the prefix `UC-`",
    "the forms `G-<n>` and `C-<n>`",
    "the rows RC-2 and BC-2 of a report, and the encoding LATIN-1",
)
# The one id-shaped example the shipped sources carry on purpose: `checks.py` says a count is
# never read out of an id, and shows one.
ID_EXAMPLES = {"checks.py": "an id (`AC-07`)"}
# An id that a line break cuts at its space, in a docstring and in a comment: the two lines as
# written, and the first line's number. Built from parts, as the ids above are.
WRAPPED_IDS = (
    (
        [
            "    a cell that breaks " + "design",
            "    " + "4.2's grammar, or a task block",
        ],
        1,
    ),
    (["x = 1", "# the kinds, in " + "design", "# " + "5.2's order."], 2),
)


def _continued(line: str) -> str:
    """A line as it continues the one above it: its indentation and comment marker dropped."""
    return line.strip().removeprefix("#").strip()


def spec_id_lines(source: str) -> list[tuple[int, str]]:
    """Every line of `source` that holds an id of a plan, with its number and its text.

    An id that a line break cuts in two (`design`, then its number on the next line) is found
    too: each line is also read joined to the next one by a single space, the next line's
    indentation and comment marker dropped, and a match that spans the join counts for the
    first of the two lines, with both lines as its text. The joined read comes first, so that
    an id that is whole on the first line does not hide the cut one.
    """
    lines = source.splitlines()
    found: list[tuple[int, str]] = []
    for at, line in enumerate(lines):
        head = line.rstrip()
        tail = _continued(lines[at + 1]) if at + 1 < len(lines) else ""
        spans = (match.span() for match in SPEC_ID_RE.finditer(f"{head} {tail}"))
        if any(start < len(head) < end for start, end in spans):
            found.append((at + 1, f"{line.strip()} {tail}"))
        elif SPEC_ID_RE.search(line):
            found.append((at + 1, line.strip()))
    return found


# Every skill script is held to the same rule: it ships like the modules under `src/`, and an
# adopter reads it in the same public repository. A script is named here, by its path from the
# repository root, only while it holds an id the scan flags: a test fails once it holds none, so
# a name cannot outlive its ids. When an exempt script is next edited, rewrite its ids as plain
# statements and take its name out of this mapping in that change.
EXEMPT_SKILL_SCRIPTS = {
    "plugins/operations/skills/flow-mapping/scripts/generate_flow_projections.py": (
        "decision ids (`D-<n>`) of a plan no reader can open"
    ),
    "plugins/operations/skills/flow-mapping/scripts/validate_register.py": (
        "a finding of an earlier review cited by its id (`P<n>-R<n> F<n>`), a review no reader can open"
    ),
}
# A skill's checkers number their own rules `R<n>`, and its `references/checker.md` defines
# them: such an id is no plan's, so a skill script may hold one that file names.
RULE_ID_RE = re.compile(r"[QR]\d+")


def shipped_sources(root: Path = REPO_ROOT) -> list[Path]:
    """Every Python module under a pack's `src/` and `hooks/`, the code an adopter installs."""
    return sorted(
        path
        for folder in ("src", "hooks")
        for path in root.glob(f"plugins/*/{folder}/**/*.py")
    )


def skill_scripts() -> list[Path]:
    """Every skill script, the code a skill ships beside its `SKILL.md`."""
    return sorted(REPO_ROOT.glob("plugins/*/skills/*/scripts/*.py"))


def own_id_prefixes(script: Path) -> frozenset[str]:
    """The prefixes of the row ids a skill's test module may hold: its checker's `id_prefixes`.

    The list is read from the `vocabulary.json` beside the script, and for a `test_*.py` only,
    whose data holds rows of the skill's report. Every other script keeps the whole pattern. A
    plan's id with one of these prefixes passes in that test module: the scan cannot tell it
    from a row's.
    """
    vocabulary = script.with_name("vocabulary.json")
    if not script.name.startswith("test_") or not vocabulary.is_file():
        return frozenset()
    lists = json.loads(vocabulary.read_text(encoding="utf-8"))["vocabularies"]
    return frozenset(entry["prefix"] for entry in lists.get("id_prefixes", ()))


def skill_script_id_lines(path: Path) -> list[tuple[int, str]]:
    """The lines of a skill script that hold an id of a plan.

    The scan of `spec_id_lines`, less a line whose every id is the skill's own: a `[QR]<n>` rule
    id that the skill's `references/checker.md` names as a word of its own, or a row id of its
    report (see `own_id_prefixes`). That proves the id has a meaning a reader can open, not that
    the script uses it so. A module under `src/` and a hook keep the whole pattern.
    """
    reference = path.parents[1] / "references" / "checker.md"
    checker = reference.read_text(encoding="utf-8") if reference.is_file() else ""
    prefixes = own_id_prefixes(path)

    def own(found: str) -> bool:
        if RULE_ID_RE.fullmatch(found):
            return bool(re.search(rf"\b{found}\b", checker))
        return found.rstrip("0123456789") in prefixes

    return [
        (number, text)
        for number, text in spec_id_lines(path.read_text(encoding="utf-8"))
        if not all(own(found.group()) for found in SPEC_ID_RE.finditer(text))
    ]


@pytest.mark.parametrize("planted", PLANTED_IDS)
def test_the_id_scan_finds_each_form_of_id(planted: str) -> None:
    """multi-service-specs#NFR-13

    The planted positive: the scan below is shown to see each form before its zero counts.
    """
    line = f"    x = 1  # the rule of {planted}"
    assert spec_id_lines(f"import os\n{line}\n") == [(2, line.strip())]


@pytest.mark.parametrize(("lines", "number"), WRAPPED_IDS, ids=["docstring", "comment"])
def test_the_id_scan_finds_an_id_cut_by_a_line_break(
    lines: list[str], number: int
) -> None:
    """multi-service-specs#NFR-13

    The planted positive of the joined read: an id whose two halves sit on two lines is found
    at the first of them, and neither half alone is an id.
    """
    assert [SPEC_ID_RE.search(line) for line in lines] == [None] * len(lines)
    found = spec_id_lines("\n".join(lines) + "\n")
    assert [at for at, _ in found] == [number], found


@pytest.mark.parametrize("text", NOT_IDS)
def test_the_id_scan_leaves_the_text_beside_an_id_alone(text: str) -> None:
    """multi-service-specs#NFR-13: the control of the planted positives."""
    assert spec_id_lines(f"# {text}\n") == []
    # Nor does the joined read make an id of the text across a line break.
    words = text.split(" ")
    for cut in range(1, len(words)):
        broken = f"# {' '.join(words[:cut])}\n# {' '.join(words[cut:])}\n"
        assert spec_id_lines(broken) == [], broken


# Three rule ids and one other id, built from parts as the planted ids above are.
PLANT_R12, PLANT_R99, PLANT_Q3, PLANT_AC = (
    "R" + "12",
    "R" + "99",
    "Q" + "3",
    "AC" + "-07",
)
# The text of a skill's checker reference (None: the skill has none), a skill script's comment
# and whether the scan flags the line, in the order of the test's parameters.
RULE_ID_CASES = (
    pytest.param(f"`{PLANT_R12}` rejects a gap", PLANT_R12, False, id="defined"),
    pytest.param(f"`{PLANT_Q3}` asks one", PLANT_Q3, False, id="defined-question"),
    pytest.param(f"`{PLANT_R12}` rejects", PLANT_R99, True, id="not-defined"),
    pytest.param(
        f"`{PLANT_R12}0` rejects", PLANT_R12, True, id="defined-only-as-a-prefix"
    ),
    pytest.param(None, PLANT_R12, True, id="no-checker-reference"),
    pytest.param(
        f"{PLANT_R12} and {PLANT_AC}", PLANT_AC, True, id="other-form-not-excused"
    ),
    pytest.param(
        f"{PLANT_R12} and {PLANT_AC}",
        f"{PLANT_R12} and {PLANT_AC}",
        True,
        id="rule-id-shelters-no-other-id",
    ),
)


def planted_skill_script(
    folder: Path, name: str, comment: str, shipped: Mapping[str, str | None]
) -> Path:
    """A skill's script `name` with `comment` on its second line, and the files in `shipped`.

    `shipped` holds each file's text by its path in the skill; a file whose text is None is left
    out.
    """
    skill = folder / "plugins" / "core" / "skills" / "demo"
    script = skill / "scripts" / name
    texts = {f"scripts/{name}": f"import os\n# {comment}\n", **shipped}
    for relative, text in texts.items():
        if text is not None:
            (skill / relative).parent.mkdir(parents=True, exist_ok=True)
            (skill / relative).write_text(text, encoding="utf-8")
    return script


@pytest.mark.parametrize(("checker", "comment", "flagged"), RULE_ID_CASES)
def test_the_id_scan_reads_a_skill_scripts_rule_ids_by_their_checker(
    tmp_path: Path, checker: str | None, comment: str, flagged: bool
) -> None:
    """multi-service-specs#NFR-13

    For a skill script only, a `[QR]<n>` id is no finding when the same skill's
    `references/checker.md` names it as a word of its own, and any other id, or one that file
    does not name, is. That proves the id is defined somewhere a reader can open, not that the
    script uses it as defined. A module under `src/` keeps the whole pattern. The planted
    positives are the ids the reference does not define, the controls the ones it does.
    """
    script = planted_skill_script(
        tmp_path, "check_demo.py", comment, {"references/checker.md": checker}
    )
    line = f"# {comment}"
    assert skill_script_id_lines(script) == ([(2, line)] if flagged else [])
    # The whole pattern still sees the line, so only the skill-script rule lets it through.
    assert spec_id_lines(script.read_text(encoding="utf-8")) == [(2, line)]


# A change row, a use case and a stream's decision, built from parts as the ids above are.
PLANT_CH12, PLANT_UC03, PLANT_S5 = "CH" + "-12", "UC" + "-03", "S" + "5-D43"


def vocabulary_text(*prefixes: str) -> str:
    """The text of a skill's `vocabulary.json` whose `id_prefixes` list holds `prefixes`."""
    rows = [{"key": prefix, "prefix": prefix} for prefix in prefixes]
    return json.dumps({"format": 1, "vocabularies": {"id_prefixes": rows}})


# A script's name, the text of the `vocabulary.json` beside it (None: there is none), the
# script's comment and whether the scan flags the line, in the order of the test's parameters.
ROW_ID_CASES = (
    pytest.param(
        "test_demo.py", vocabulary_text("S-", "CH-"), PLANT_CH12, False, id="own-row"
    ),
    pytest.param(
        "check_demo.py",
        vocabulary_text("CH-"),
        PLANT_CH12,
        True,
        id="not-a-test-module",
    ),
    pytest.param(
        "test_demo.py", vocabulary_text("CH-"), PLANT_UC03, True, id="another-prefix"
    ),
    pytest.param(
        "test_demo.py",
        vocabulary_text("XCH-", "H-"),
        PLANT_CH12,
        True,
        id="not-the-prefix",
    ),
    pytest.param(
        "test_demo.py",
        vocabulary_text("D-", "S-"),
        PLANT_S5,
        True,
        id="streams-decision",
    ),
    pytest.param("test_demo.py", None, PLANT_CH12, True, id="no-vocabulary"),
    pytest.param(
        "test_demo.py", '{"vocabularies": {}}', PLANT_CH12, True, id="no-prefix-list"
    ),
    pytest.param(
        "test_demo.py",
        vocabulary_text("CH-"),
        f"{PLANT_CH12} and {PLANT_UC03}",
        True,
        id="own-row-shelters-no-other-id",
    ),
)


@pytest.mark.parametrize(("name", "words", "comment", "flagged"), ROW_ID_CASES)
def test_the_id_scan_reads_a_test_modules_row_ids_by_its_checkers_vocabulary(
    tmp_path: Path, name: str, words: str | None, comment: str, flagged: bool
) -> None:
    """In a skill's `test_*.py` only, an id is no finding when its prefix is in the `id_prefixes`
    list the skill's checker runs on. A reference that writes the form of an id opens nothing."""
    shipped = {
        "scripts/vocabulary.json": words,
        "references/report-format.md": "a plan's change is `CH-<n>`, its use case `UC-<n>`\n",
    }
    script = planted_skill_script(tmp_path, name, comment, shipped)
    line = f"# {comment}"
    assert skill_script_id_lines(script) == ([(2, line)] if flagged else [])
    assert spec_id_lines(script.read_text(encoding="utf-8")) == [(2, line)]


@pytest.mark.parametrize("own", [PLANT_CH12, PLANT_R12], ids=["row-id", "rule-id"])
def test_a_skills_own_id_hides_no_id_the_line_break_cuts(
    tmp_path: Path, own: str
) -> None:
    """The control is the same line with nothing cut after it, which is no finding."""
    shipped = {
        "scripts/vocabulary.json": vocabulary_text("CH-"),
        "references/checker.md": f"`{PLANT_R12}` rejects a gap\n",
    }
    cut = f"a row {own} as in " + "design\n# " + "5.2's order"
    script = planted_skill_script(tmp_path, "test_demo.py", cut, shipped)
    assert [at for at, _ in skill_script_id_lines(script)] == [2]
    whole = cut.replace("5.2's", "that")
    script = planted_skill_script(tmp_path, "test_demo.py", whole, shipped)
    assert skill_script_id_lines(script) == []


@pytest.mark.parametrize(
    ("skill", "prefix"),
    [
        ("release-readiness", "CH-"),
        ("requirements-review", "D-"),
        ("test-case-review", "D-"),
    ],
)
def test_the_id_scan_spares_a_real_skills_own_rows_in_its_test_module_alone(
    tmp_path: Path, skill: str, prefix: str
) -> None:
    """Each report numbers rows with a prefix a plan uses too. Its test module holds such rows
    and none is a finding; a use-case id planted in a copy of it is, and so is a row id planted
    in a copy of the checker, where no report row belongs."""
    (shipped,) = REPO_ROOT.glob(f"plugins/*/skills/{skill}")
    shutil.copytree(shipped, tmp_path / skill)
    (module,) = (tmp_path / skill / "scripts").glob("test_check_*.py")
    checker = module.with_name(module.name.removeprefix("test_"))
    rows = spec_id_lines(module.read_text(encoding="utf-8"))
    assert any(re.search(rf"\b{prefix}\d", text) for _, text in rows), "no row to spare"
    for path, planted in ((module, PLANT_UC03), (checker, f"{prefix}43")):
        assert skill_script_id_lines(path) == []
        line = f"# the order of {planted}"
        source = path.read_text(encoding="utf-8")
        path.write_text(f"{source}{line}\n", encoding="utf-8")
        assert [text for _, text in skill_script_id_lines(path)] == [line]


def test_the_id_scan_reads_a_packs_hooks(tmp_path: Path) -> None:
    """The planted positive of the hooks: one that cites a plan's id is in the scan and found."""
    hook = tmp_path / "plugins" / "core" / "hooks" / "gate_demo.py"
    hook.parent.mkdir(parents=True)
    line = f"# the order of {PLANT_UC03}"
    hook.write_text(f"import os\n{line}\n", encoding="utf-8")
    assert shipped_sources(tmp_path) == [hook]
    assert spec_id_lines(hook.read_text(encoding="utf-8")) == [(2, line)]


@pytest.mark.parametrize("script", sorted(EXEMPT_SKILL_SCRIPTS))
def test_the_id_scan_still_flags_an_exempt_script(script: str) -> None:
    """multi-service-specs#NFR-13: an exemption names a script that holds an id, or it is removed."""
    path = REPO_ROOT / script
    assert path.is_file(), f"{script} is gone: take it out of EXEMPT_SKILL_SCRIPTS"
    assert skill_script_id_lines(path), (
        f"{script} holds no id: take it out of EXEMPT_SKILL_SCRIPTS"
    )


@pytest.mark.whole_surface
def test_no_shipped_module_cites_an_id_of_the_plan_it_was_built_from() -> None:
    """multi-service-specs#NFR-13

    An adopter reads these modules in a public repository that never holds the plan, so a
    docstring or a comment that points at the plan by id leaves the rule it carried out of
    reach. Every module under a pack's `src/`, every hook and every skill script is scanned, the
    skill scripts but for the few named in `EXEMPT_SKILL_SCRIPTS`; the scan surface is printed
    and each list is held to a second count of the same files. Python that a skill ships under
    its `assets/`, as flow-mapping's probe project, is not scanned.
    """
    sources = shipped_sources()
    walked = sorted(
        Path(folder, name)
        for pack in (REPO_ROOT / "plugins").iterdir()
        for place in ("src", "hooks")
        for folder, _, names in os.walk(pack / place)
        for name in names
        if name.endswith(".py")
    )
    assert sources == walked, "two counts of the shipped modules disagree"
    named = {"spec_check.py", "spec_tables.py", "mermaid.py", "workspace.py"}
    assert named <= {path.name for path in sources}, "a spec module is outside the scan"
    hooks = [path for path in sources if path.parent.name == "hooks"]
    assert "gate_learnings_drain.py" in {path.name for path in hooks}
    # The skill scripts ship too, outside any `src/`: one folder of scripts under each skill.
    scripts = skill_scripts()
    walked_scripts = sorted(
        Path(folder, name)
        for pack in (REPO_ROOT / "plugins").iterdir()
        for folder, _, names in os.walk(pack / "skills")
        if Path(folder).name == "scripts"
        and Path(folder).parent.parent == pack / "skills"
        for name in names
        if name.endswith(".py")
    )
    assert scripts == walked_scripts, "two counts of the skill scripts disagree"
    # Two scan surfaces, each judged by its own rule: they must share no file.
    assert not set(sources) & set(scripts), "a file is in both scan surfaces"
    # A shipped `.py` in a new place is not left unread: the rest are a skill's assets.
    shipped = set((REPO_ROOT / "plugins").rglob("*.py")) - set(sources) - set(scripts)
    unread = [path for path in shipped if "assets" not in path.parts]
    assert unread == [], "a shipped Python file is in neither scan surface"
    scanned = {path.relative_to(REPO_ROOT).as_posix() for path in scripts}
    assert set(EXEMPT_SKILL_SCRIPTS) <= scanned, "an exempt script is outside the scan"
    flow_mapping = "plugins/operations/skills/flow-mapping/scripts/"
    assert {flow_mapping + "code_index.py", flow_mapping + "ts_symbols.py"} <= scanned
    print(
        f"\nshipped modules scanned: {len(sources) + len(scripts)}, {len(scripts)} of them"
        f" skill scripts and {len(hooks)} hooks"
    )
    print(f"skill scripts exempt by name: {len(EXEMPT_SKILL_SCRIPTS)}")
    found: list[str] = []
    for path in sources:
        example = ID_EXAMPLES.get(path.name)
        for number, text in spec_id_lines(path.read_text(encoding="utf-8")):
            if example is None or example not in text:
                found.append(
                    f"{path.relative_to(REPO_ROOT).as_posix()}:{number}: {text}"
                )
    for path in scripts:
        name = path.relative_to(REPO_ROOT).as_posix()
        if name not in EXEMPT_SKILL_SCRIPTS:
            found.extend(f"{name}:{n}: {t}" for n, t in skill_script_id_lines(path))
    assert found == [], f"{len(found)} lines cite a plan's id:\n" + "\n".join(found)


def test_the_id_scan_reads_programs_and_no_page() -> None:
    """A page may number things of its own in the same shapes, as the template of the test cases
    and the brief's page do: it is in neither scan surface."""
    pages = {
        "plugins/core/src/lemmi_ai_kit/assets/ai/templates/test-cases.md": "C",
        "plugins/orchestration/skills/orchestrate/references/brief-template.md": "G",
    }
    for page, letter in pages.items():
        lines = spec_id_lines((REPO_ROOT / page).read_text(encoding="utf-8"))
        assert any(re.search(rf"\b{letter}-\d", text) for _, text in lines), page
    assert {path.suffix for path in (*shipped_sources(), *skill_scripts())} == {".py"}


def test_the_one_id_shaped_example_is_still_in_the_shipped_sources() -> None:
    """multi-service-specs#NFR-13: an exemption names text that exists, or it is removed."""
    for name, example in ID_EXAMPLES.items():
        (path,) = (path for path in shipped_sources() if path.name == name)
        lines = spec_id_lines(path.read_text(encoding="utf-8"))
        assert any(example in text for _, text in lines), f"{name}: {example!r} is gone"


# --- spec-check: the workspace scan judges each service's freshness ---------------------------
# Each case builds its workspace at test time from the fixtures with a real `service-index
# --write` (`freshness_workspace`: W2, the two-service cut of the four-language fixture, or B0)
# and plants its change after it. The verdict texts are `provenance`'s; what is proven here is
# what the scan prints and the exit code it gives (team-map-provenance#AC-16 to
# team-map-provenance#AC-20, team-map-provenance#AC-25).

SENTENCE = provenance.BLIND_SPOT
# W2's services, in the order of their rows (team-map-provenance#VF-03).
W2_ROWS = "billing, orders"
ORDERS_OPENAPI = Path("orders", "openapi.yaml")
PROTO = 'syntax = "proto3";\n\npackage orders;\n'


def scan_line(
    majors: int, repositories: int, counts: tuple[int, int, int] | None
) -> str:
    """SCAN of team-map-provenance's test-cases.md: a run without `--spec` that found `majors`
    Majors, with the freshness segment after the repositories count when `counts` (unchanged,
    changed since read, unknown) is given, and today's line when it is not."""
    read = (
        "0 services, 0 contracts, 0 flow messages, 0 tasks, 0 briefs, "
        f"{repositories} workspace repositories"
    )
    if counts is not None:
        unchanged, changed, unknown = counts
        read += (
            f"; freshness: {unchanged} unchanged, {changed} changed since read, "
            f"{unknown} unknown"
        )
    return f"{SCAN_PREFIX}0 blocker(s), {majors} major(s); read {read} ---"


def could_not_measure(*groups: tuple[str, str], file: str = MAP_SHOWN) -> str:
    """CNM of team-map-provenance's test-cases.md: the could-not-measure line of `file`, each
    group its services, joined by `, `, and their reason (team-map-provenance#VF-03,
    team-map-provenance#VF-04)."""
    named = "; ".join(f"{services}: {reason}" for services, reason in groups)
    return f"{file}: could not measure: the freshness of {named}"


def reason_text(
    reason: provenance.Reason,
    service: str = "orders",
    defect: provenance.BlockDefect | None = None,
) -> str:
    """The text of a reason that names no path, as `provenance` words it (one fact, held there)."""
    unknown = provenance.State.UNKNOWN
    return provenance.Verdict(service, unknown, reason=reason, defect=defect).detail


def scan_of(capsys: pytest.CaptureFixture[str], ws: Path, *flags: str) -> Run:
    """`spec-check --workspace <ws>` with no spec, in process."""
    return run_spec_check(capsys, "--workspace", str(ws), *flags)


def row_number(ws: Path, service: str, table: Path = MAP_FILE) -> int:
    """The line of the first table row of `table` whose Service is `service`."""
    lines = _lines(ws / table)
    return next(
        at for at, line in enumerate(lines, 1) if line.startswith(f"| {service} |")
    )


def bumped(ws: Path, part: Path = ORDERS_OPENAPI) -> None:
    """team-map-provenance#P-edit: the one `version: v1` of `part` made `version: v2`."""
    text = (ws / part).read_text(encoding="utf-8")
    assert text.count("version: v1") == 1, text
    changed = text.replace("version: v1", "version: v2")
    (ws / part).write_text(changed, encoding="utf-8", newline="\n")


def appended(path: Path, text: str = "One more line.\n") -> None:
    """`text` added at the end of `path`, whose bytes then differ."""
    path.write_bytes(path.read_bytes() + text.encode("utf-8"))


# A `Test command:` line, which a root `AGENTS.md` of B0 does not hold: a part the readers take
# (team-map-provenance#CH-39).
UV_COMMAND_LINE = "Test command: uv run pytest\n"


def orders_command_changed(ws: Path) -> None:
    """W2's orders `Test command:` line, line 6 of its `AGENTS.md`, given another command: an
    edit inside a part the readers take (team-map-provenance#TC-66 as team-map-provenance#CH-39
    words it)."""
    plant_line(
        ws / "orders" / "AGENTS.md",
        "Test command: uv run pytest",
        ["Test command: uv run pytest -q"],
    )


def without_provenance(map_file: Path) -> None:
    """team-map-provenance#P-noblock: the provenance block's lines, and the blank line before
    them, taken out of `map_file`, as a kit older than this change wrote it."""
    lines = _lines(map_file)
    begin, end = lines.index(provenance.BEGIN), lines.index(provenance.END)
    assert lines[begin - 1] == "", lines
    _write_lines(map_file, [*lines[: begin - 1], *lines[end + 1 :]])
    assert workspace.PROVENANCE not in map_file.read_text(encoding="utf-8")


def commit_all(folder: Path) -> None:
    """Every change in the repository `folder` committed, the identity passed with `-c`."""
    identity = ("-c", "user.name=kit", "-c", "user.email=kit@example.invalid")
    for args in (
        ("add", "-A"),
        (*identity, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "change"),
    ):
        done = subprocess.run(
            ["git", *args], cwd=folder, capture_output=True, text=True, check=False
        )
        assert done.returncode == 0, f"git {args[0]} in {folder.name}: {done.stderr}"


@pytest.mark.parametrize("link", [False, True])
def test_a_scan_of_unchanged_services_is_clean_and_counts_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], link: bool
) -> None:
    """team-map-provenance#TC-97 (team-map-provenance#AC-16, team-map-provenance#NFR-03): W2
    just written. No finding; the scan line counts both services unchanged after the
    repositories count, the sentence follows it once, and nothing under the workspace changes.
    (b) a child link to orders: its segment stands after the freshness segment."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    expected = scan_line(0, 2, (2, 0, 0))
    if link:
        _link_to(ws / "orders-alias", ws / "orders")
        expected = (
            expected.removesuffix(" ---")
            + "; child links not entered: orders-alias ---"
        )
    before = snapshot(ws)
    run = scan_of(capsys, ws)
    assert (run.code, run.lines, run.err) == (
        0,
        [expected, SENTENCE, WORKSPACE_ONLY],
        "",
    )
    assert snapshot(ws) == before


def test_a_changed_service_is_one_major_finding_at_its_first_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-98 (team-map-provenance#AC-17, team-map-provenance#NFR-03): W2,
    orders committed, then its OpenAPI document edited and committed. One Major
    `changed-since-read` finding for orders at its row, naming the file; none for billing;
    exit 1; the scan writes nothing. The finding is keyed by the service alone. No printed line
    holds a digest of the map file (team-map-provenance#TC-146 (2), team-map-provenance#NFR-04;
    positive precondition: the map file holds some)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    commit_all(ws / "orders")
    bumped(ws)
    commit_all(ws / "orders")
    before = snapshot(ws)
    digests = re.findall(r"sha256:([0-9a-f]+)", (ws / MAP_FILE).read_text("utf-8"))
    assert digests
    run = scan_of(capsys, ws)
    assert "sha256:" not in run.out
    assert not [digest for digest in digests if digest in run.out], run.out
    finding = (
        f"{MAP_SHOWN}:{row_number(ws, 'orders')}: MAJOR changed-since-read: "
        f"orders: {changed_detail('orders', 'orders/openapi.yaml (edited)')}"
    )
    expected = [
        finding,
        clone_note("orders"),
        scan_line(1, 2, (1, 1, 0)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    assert (run.code, run.lines, run.err) == (1, expected, ""), run.out
    assert_kinds("team-map-provenance#TC-98", run.findings)
    assert snapshot(ws) == before
    (found_one,) = spec_check.check(ws).findings
    assert spec_check.key_of(found_one, ws).subject == "orders"


# The defect of a block with no end marker (team-map-provenance#VF-06.1).
NO_END_DEFECT = "a begin marker of workspace-provenance with no end marker"


def ac18_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> tuple[Run, list[str]]:
    """The scan of team-map-provenance#AC-18's row `row` on W2, and the lines it must print."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    map_file = ws / MAP_FILE
    whole = could_not_measure((W2_ROWS, reason_text(provenance.Reason.NO_BLOCK)))
    tail = [SENTENCE, WORKSPACE_ONLY]
    if row == "no block":
        without_provenance(map_file)
        expected = [whole, scan_line(0, 2, (0, 0, 2)), *tail]
    elif row == "no block, billing gone":
        without_provenance(map_file)
        billing = row_number(ws, "billing")
        _remove_tree(ws / "billing")
        finding = f"{MAP_SHOWN}:{billing}: MAJOR row-without-folder: billing"
        expected = [
            whole,
            finding,
            note_line(NOT_CLONED),
            scan_line(1, 1, (0, 0, 2)),
            *tail,
        ]
    elif row == "old layout":
        written = main(
            ["service-index", "--workspace", str(ws), "--write", "--in-agents-md"]
        )
        assert (written, map_file.exists()) == (0, False), capsys.readouterr().out
        capsys.readouterr()
        old = reason_text(provenance.Reason.OLD_LAYOUT)
        first = could_not_measure((W2_ROWS, old), file="AGENTS.md")
        expected = [first, scan_line(0, 2, (0, 0, 2)), *tail]
    elif row == "unreadable":
        if not _made_unreadable(ws / ORDERS_OPENAPI):
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        first = could_not_measure(("orders", "orders/openapi.yaml cannot be read now"))
        expected = [first, scan_line(0, 2, (1, 0, 1)), *tail]
    else:
        begin = line_of(map_file, provenance.BEGIN)
        plant_line(map_file, provenance.END, [])
        defect = provenance.BlockDefect(MAP_SHOWN, begin, NO_END_DEFECT)
        reason = reason_text(provenance.Reason.BLOCK_UNREADABLE, defect=defect)
        expected = [
            could_not_measure((W2_ROWS, reason)),
            scan_line(0, 2, (0, 0, 2)),
            *tail,
        ]
    return scan_of(capsys, ws), expected


AC18_ROWS = {  # each row: its exit code
    "no block": 2,
    "no block, billing gone": 1,
    "old layout": 2,
    "unreadable": 2,
    "no end marker": 2,
}


@pytest.mark.parametrize("row", list(AC18_ROWS))
def test_freshness_that_cannot_be_measured_is_said_first_and_hides_no_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-99 to team-map-provenance#TC-103 (team-map-provenance#AC-18, each
    row; team-map-provenance#UC-02 A1, reason 1, in the old layout): the could-not-measure line
    is the first line, names its services in the order of their rows and their reason, and in
    the old layout names `AGENTS.md`; every other check still runs and prints; the scan line
    counts them unknown and the sentence follows it. The unreadable row is skipped and counted
    where a mode-000 file can still be read (Windows, root)."""
    try:
        run, expected = ac18_run(tmp_path, capsys, row)
    finally:
        target = tmp_path / "ws" / ORDERS_OPENAPI
        if target.exists():
            target.chmod(0o644)
    assert (run.code, run.lines, run.err) == (AC18_ROWS[row], expected, ""), run.out


def without_entry(map_file: Path, service: str) -> None:
    """The provenance block's entry for `service` taken out of `map_file` by hand, with the
    blank line that separates it from its neighbour."""
    lines = _lines(map_file)
    start = lines.index(f"service {service}")
    end = next(
        at
        for at in range(start, len(lines))
        if not lines[at].strip() or lines[at] == provenance.END
    )
    if lines[start - 1] == "":
        kept = [*lines[: start - 1], *lines[end:]]
    else:  # the first entry follows the begin marker, and the blank line after it goes
        assert lines[end] == "", lines
        kept = [*lines[:start], *lines[end + 1 :]]
    assert f"service {service}" not in kept and len(kept) < len(lines), lines
    _write_lines(map_file, kept)


def test_two_reasons_group_their_services_in_the_order_of_their_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-105 (team-map-provenance#AC-18, team-map-provenance#VF-03): W2
    with orders' entry deleted from the block by hand and billing's `proto` folder one the run
    cannot enter (`refuse_stat`, which replaces code to prove a guard bites).
    One could-not-measure line holds two groups, billing's first because its row is, each with
    its own reason; exit 2."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    without_entry(ws / MAP_FILE, "orders")
    refuse_stat(monkeypatch, ws / "billing" / "proto")
    run = scan_of(capsys, ws)
    first = could_not_measure(
        ("billing", "billing/proto cannot be listed now"),
        ("orders", reason_text(provenance.Reason.NO_ENTRY)),
    )
    expected = [first, scan_line(0, 2, (0, 0, 2)), SENTENCE, WORKSPACE_ONLY]
    assert (run.code, run.lines) == (2, expected), run.out


@pytest.mark.parametrize("row", ["one reason, two texts", "text order, not row order"])
def test_the_groups_of_one_line_are_by_reason_text_and_in_the_order_of_their_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """Beside team-map-provenance#TC-105 (team-map-provenance#AC-18, team-map-provenance#VF-03):
    W2 with two services unknown for reasons the one case cannot tell apart. Row one: billing's
    `proto/billing.proto` and orders' `openapi.yaml` both unreadable, so one reason and two
    texts: two groups, each service named with its own text. Row two: billing's entry taken out
    of the block and orders' `openapi.yaml` unreadable: billing's group stands first because
    its row does, though its text sorts after orders'. Skipped and counted where a mode-000
    file can still be read."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    proto = ws / "billing" / "proto" / "billing.proto"
    orders = ws / ORDERS_OPENAPI
    if row == "one reason, two texts":
        unreadable = [proto, orders]
        billing = ("billing", "billing/proto/billing.proto cannot be read now")
    else:
        without_entry(ws / MAP_FILE, "billing")
        unreadable = [orders]
        billing = ("billing", reason_text(provenance.Reason.NO_ENTRY, "billing"))
    try:
        if not all([_made_unreadable(path) for path in unreadable]):
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        run = scan_of(capsys, ws)
    finally:
        for path in unreadable:
            path.chmod(0o644)
    first = could_not_measure(
        billing, ("orders", "orders/openapi.yaml cannot be read now")
    )
    expected = [first, scan_line(0, 2, (0, 0, 2)), SENTENCE, WORKSPACE_ONLY]
    assert (run.code, run.lines) == (2, expected), run.out


def test_a_run_that_names_a_spec_asks_for_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Beside team-map-provenance#TC-107 (team-map-provenance#AC-19): B0 with a counter around
    `service_index.verdicts`. The scan alone asks for the verdicts once, the positive control;
    the same workspace with `--spec` asks for none, so a run that names a spec computes no
    freshness it then throws away."""
    ws = copy_three_service(tmp_path)
    real = service_index.verdicts
    asked: list[Sequence[str]] = []

    def counted(
        workspace_folder: Path,
        block: workspace.MarkedBlock,
        services: Sequence[str],
        scan: workspace.WorkspaceScan | None = None,
        *,
        map_folder: Path | None = None,
    ) -> dict[str, provenance.Judged]:
        asked.append(services)
        return real(workspace_folder, block, services, scan, map_folder=map_folder)

    # Replaces code, to prove a guard bites: a run that names a spec asks for no verdict; each
    # call goes through to the real function.
    monkeypatch.setattr(service_index, "verdicts", counted)
    alone = scan_of(capsys, ws)
    assert (alone.code, len(asked)) == (0, 1), alone.out
    asked.clear()
    run = run_b0(capsys, ws)
    assert (run.code, run.lines, len(asked)) == (0, [CLEAN_SCAN, PARTICIPANTS], 0)


@pytest.mark.parametrize("plant", ["nothing", "billing not cloned"])
def test_a_spec_in_an_extra_checkout_is_held_to_the_services_of_the_main_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """B0 with its team files committed and checked out once more, elsewhere: the spec is read there,
    and the services where they are. The control is the run on the main checkout, line for line."""
    ws = copy_three_service(tmp_path)
    git(ws, "add", "--", MAP_FILE.as_posix(), "AGENTS.md", ".specs")
    git(ws, "commit", "-q", "-m", "team files")
    extra = tmp_path / "extra"
    git(ws, "worktree", "add", "-q", "-b", "extra", str(extra))
    if plant != "nothing":
        (ws / "billing").rename(tmp_path / "billing")
    control = run_b0(capsys, ws)
    run = run_b0(capsys, extra)
    (place,) = [line for line in run.lines if "main checkout" in line]
    rest = [line for line in run.lines if line != place]
    assert (run.code, rest) == (control.code, control.lines), run.out
    assert control.code == (0 if plant == "nothing" else 1), control.out


FRESHNESS_WORDS = ("freshness", "changed-since-read", "could not measure", SENTENCE)


@pytest.mark.parametrize("plant", ["no block", "orders changed"])
def test_a_run_that_names_a_spec_prints_no_freshness_and_keeps_its_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#TC-107 (team-map-provenance#AC-19) and team-map-provenance#TC-154 (2)
    (team-map-provenance#NFR-08): B0 with its block taken out, or with the line `Test command:
    uv run pytest` appended to orders' `AGENTS.md`, which holds no such line, a part the readers
    take (team-map-provenance#CH-39). Positive precondition: the scan alone says so, (a) exit 2,
    every service named in the order of the fixture's rows, (b) exit 1 with orders' finding. With
    `--spec` the run prints exactly what the clean fixture prints today and exits 0, and its
    report carries no freshness."""
    ws = copy_three_service(tmp_path)
    if plant == "no block":
        without_provenance(ws / MAP_FILE)
        services = "orders, billing, shipping, payments"
        alone = scan_of(capsys, ws)
        first = could_not_measure((services, reason_text(provenance.Reason.NO_BLOCK)))
        assert (alone.code, alone.lines[0]) == (2, first), alone.out
    else:
        appended(ws / "orders" / "AGENTS.md", UV_COMMAND_LINE)
        alone = scan_of(capsys, ws)
        assert alone.code == 1, alone.out
        assert [(p.kind, p.subject) for p in alone.findings] == [
            (
                "changed-since-read",
                f"orders: {changed_detail('orders', 'orders/AGENTS.md (edited)')}",
            )
        ], alone.out
    run = run_b0(capsys, ws)
    assert (run.code, run.lines, run.err) == (0, [CLEAN_SCAN, PARTICIPANTS], "")
    assert not [line for line in run.lines if any(w in line for w in FRESHNESS_WORDS)]
    report = spec_check.check(ws, spec_of(ws))
    assert (report.findings, report.freshness) == ((), None)


def test_a_row_without_folder_has_no_freshness_unless_the_whole_map_has_a_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-115 (team-map-provenance#AC-25 row 1) beside its twin
    team-map-provenance#TC-100 (team-map-provenance#AC-18 row 2): W2 with billing's folder
    removed, its entry still in the block. Billing's `row-without-folder` is printed as today
    and billing has no freshness: not in the counts, no could-not-measure line; exit 1. Then the
    block taken out: a reason for the whole map names billing too, and the run still exits 1."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    finding = (
        f"{MAP_SHOWN}:{row_number(ws, 'billing')}: MAJOR row-without-folder: billing"
    )
    _remove_tree(ws / "billing")
    run = scan_of(capsys, ws)
    expected = [
        finding,
        note_line(NOT_CLONED),
        scan_line(1, 1, (1, 0, 0)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    assert (run.code, run.lines) == (1, expected), run.out
    without_provenance(ws / MAP_FILE)
    twin = scan_of(capsys, ws)
    first = could_not_measure((W2_ROWS, reason_text(provenance.Reason.NO_BLOCK)))
    expected = [
        first,
        finding,
        note_line(NOT_CLONED),
        scan_line(1, 1, (0, 0, 2)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    assert (twin.code, twin.lines) == (1, expected), twin.out


def test_a_scan_that_judges_no_service_prints_todays_scan_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-118 (team-map-provenance#AC-25, team-map-provenance#CH-03): W2 with
    `orders/.git` and `billing/.git` removed and the rows kept. Each row is
    `row-without-folder`, as today, and no service is judged: the scan line is today's, with no
    freshness segment, no sentence and no could-not-measure line; exit 1."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    rows = {service: row_number(ws, service) for service in ("billing", "orders")}
    for service in rows:
        _remove_tree(ws / service / ".git")
    run = scan_of(capsys, ws)
    findings = [
        printed
        for service, line in rows.items()
        for printed in (
            f"{MAP_SHOWN}:{line}: MAJOR row-without-folder: {service}",
            note_line(NOT_CLONED),
        )
    ]
    expected = [*findings, scan_line(2, 0, None), WORKSPACE_ONLY]
    assert (run.code, run.lines) == (1, expected), run.out
    assert spec_check.check(ws).freshness is None


def test_a_repeated_service_gets_one_verdict_at_its_first_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-28 (team-map-provenance#UC-01 A7, team-map-provenance#AC-17): W2
    with billing's row repeated by hand and the `Test command:` line of `billing/README.md`
    given another command, a part the readers take (team-map-provenance#CH-39). Billing gets one
    `changed-since-read` finding, at its first row, beside today's `duplicate-id` at the second;
    the scan line counts two services, not three rows."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    map_file = ws / MAP_FILE
    row = _lines(map_file)[row_number(ws, "billing") - 1]
    first, second = repeat_line(map_file, row)
    readme = ws / "billing" / "README.md"
    plant_line(
        readme, "Test command: dotnet test", ["Test command: dotnet test --no-build"]
    )
    run = scan_of(capsys, ws)
    expected = [
        f"{MAP_SHOWN}:{first}: MAJOR changed-since-read: "
        f"billing: {changed_detail('billing', 'billing/README.md (edited)')}",
        clone_note("billing"),
        f"{MAP_SHOWN}:{second}: MAJOR duplicate-id: billing (first at line {first})",
        scan_line(2, 2, (1, 1, 0)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    assert (run.code, run.lines) == (1, expected), run.out


@pytest.mark.parametrize("plant", ["edited", "unreadable"])
def test_a_file_name_that_cannot_print_is_named_with_question_marks_in_the_scan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#TC-145 (3) and (4) (team-map-provenance#NFR-04,
    team-map-provenance#NFR-12): W2 written again with two `.proto` files in `orders/api/`, one
    named with an e with an acute accent and one with a line break (skipped and counted where
    the system cannot make such a name). The clean negative: both read unchanged, exit 0. Then
    both edited (one finding) or both unreadable (the could-not-measure line): each name has a
    `?` for each character that cannot print, never `unprintable value`."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    api = ws / "orders" / "api"
    api.mkdir()
    (api / f"caf{chr(0xE9)}.proto").write_text(PROTO, encoding="utf-8", newline="\n")
    try:
        (api / "line\nbreak.proto").write_text(PROTO, encoding="utf-8", newline="\n")
    except OSError as error:
        pytest.skip(
            f"no line break in a file name here ({type(error).__name__}): counted"
        )
    # Accepted: the two new files change orders' stamp (team-project-collaboration design
    # C3), and only an accepted write records them.
    written = ["service-index", "--workspace", str(ws), "--write", "--accept", "orders"]
    assert main(written) == 0
    capsys.readouterr()
    clean = scan_of(capsys, ws)
    assert (clean.code, clean.lines[0]) == (0, scan_line(0, 2, (2, 0, 0))), clean.out
    files = sorted(api.iterdir())
    (accented,) = [path.name for path in files if path.name.startswith("caf")]
    shown_name = "caf" + "?" * (len(accented) - len("caf.proto")) + ".proto"
    names = f"orders/api/{shown_name}, orders/api/line?break.proto"
    try:
        if plant == "edited":
            for path in files:
                appended(path, "// edited\n")
            run = scan_of(capsys, ws)
            first = (
                f"{MAP_SHOWN}:{row_number(ws, 'orders')}: MAJOR changed-since-read: "
                f"orders: {changed_detail('orders', names.replace(',', ' (edited),') + ' (edited)')}"
            )
        else:
            if not all([_made_unreadable(path) for path in files]):
                pytest.skip(
                    "a mode-000 file can still be read here: counted, never a pass"
                )
            run = scan_of(capsys, ws)
            first = could_not_measure(("orders", f"{names} cannot be read now"))
    finally:
        for path in files:
            path.chmod(0o644)
    assert (run.code, run.lines[0]) == (1 if plant == "edited" else 2, first), run.out
    assert run.out.isascii() and "unprintable value" not in run.out, run.out


def within_budget(seconds: float) -> bool:
    """team-map-provenance#NFR-07's budget for a check: under 5 seconds, so 5.0 fails it."""
    return seconds < 5.0


def test_the_scan_of_the_three_service_fixture_finishes_within_five_seconds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-152 (b) (team-map-provenance#NFR-07): B0 written once. Positive
    precondition: the scan exits 0 and counts four services unchanged. The scan alone, after the
    setup, finishes in under 5 seconds; the measured time is printed beside the target, into
    the CI log. The comparison is fired first at the boundary, 5.0, which fails it."""
    assert not within_budget(5.0) and within_budget(4.999)
    ws = freshness_workspace(tmp_path, capsys, "three-service")
    started = time.perf_counter()
    code = main(["spec-check", "--workspace", str(ws)])
    took = time.perf_counter() - started
    lines = capsys.readouterr().out.splitlines()
    with capsys.disabled():
        print(f"\nthe workspace scan took {took:.3f} s; the target is under 5 s")
    assert code == 0, lines
    assert lines[0].endswith(
        "4 workspace repositories; freshness: 4 unchanged, 0 changed since read, 0 unknown ---"
    ), lines
    assert within_budget(took), took


def test_an_accepted_changed_service_stays_accepted_through_a_later_edit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-108 (team-map-provenance#AC-20): W2, orders' OpenAPI document
    edited, and the finding written into the accepted-findings file (positive precondition: its
    one entry is keyed by the service alone). Then a second file of orders edited, its
    `Test command:` line, a part the readers take (team-map-provenance#CH-39): the finding, now
    naming both files, prints after `pre-existing:`, no new finding, exit 0, and the file is
    byte-identical."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    bumped(ws)
    wrote = scan_of(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    file = ws / accepted_findings.FILE_NAME
    key = accepted_findings.Key("spec-check", MAP_SHOWN, "changed-since-read", "orders")
    assert accepted_findings.read(ws, file) == {key: 1}
    held = file.read_bytes()
    orders_command_changed(ws)
    run = scan_of(capsys, ws, "--baseline")
    row = row_number(ws, "orders")
    old = (
        f"{accepted_findings.PRE_EXISTING}{MAP_SHOWN}:{row}: MAJOR changed-since-read: "
        f"orders: {changed_detail('orders', 'orders/AGENTS.md (edited), orders/openapi.yaml (edited)')}"
    )
    segment = f"; baseline {accepted_findings.FILE_NAME}: 1 pre-existing, 0 stale ---"
    scan = scan_line(0, 2, (1, 1, 0)).removesuffix(" ---") + segment
    expected = [old, clone_note("orders"), scan, SENTENCE, WORKSPACE_ONLY]
    assert (run.code, run.lines) == (0, expected), run.out
    assert file.read_bytes() == held


def test_could_not_measure_for_another_reason_stays_first_above_the_freshness_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The design's rule for `unmeasured` set by something else than freshness
    (team-map-provenance#AC-18): W2 with no block and an accepted-findings file that is no JSON,
    run with `--baseline`. The file's could-not-measure line stays first, the freshness line
    follows it, the counts and the sentence print, and `spec: not given` stays dropped; exit 2.
    The control: the same file with the block in place prints the file's line and no freshness
    line."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    (ws / accepted_findings.FILE_NAME).write_text("not json\n", encoding="utf-8")
    control = scan_of(capsys, ws, "--baseline")
    assert control.code == 2, control.out
    assert accepted_findings.FILE_NAME in control.lines[0], control.out
    assert control.lines[1:] == [scan_line(0, 2, (2, 0, 0)), SENTENCE], control.out
    without_provenance(ws / MAP_FILE)
    run = scan_of(capsys, ws, "--baseline")
    first = could_not_measure((W2_ROWS, reason_text(provenance.Reason.NO_BLOCK)))
    expected = [control.lines[0], first, scan_line(0, 2, (0, 0, 2)), SENTENCE]
    assert (run.code, run.lines) == (2, expected), run.out


def ledger_repository(ws: Path, files: Mapping[str, str]) -> None:
    """A third repository `ledger` directly inside the workspace, holding `files`."""
    for name, text in files.items():
        (ws / "ledger" / name).parent.mkdir(parents=True, exist_ok=True)
        (ws / "ledger" / name).write_text(text, encoding="utf-8", newline="\n")
    git_init(ws / "ledger")


def test_a_service_that_cannot_be_measured_never_hides_an_unrelated_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-104 (team-map-provenance#AC-18): W2 with orders' read file
    unreadable and a third repository `ledger` with no row. The could-not-measure line names
    orders alone, `repo-unmapped` is printed as today and decides exit 1; ledger, having no row,
    has no verdict. Skipped and counted where a mode-000 file can still be read."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    ledger_repository(ws, {"AGENTS.md": "# ledger\n"})
    begin = line_of(ws / MAP_FILE, TEAM_MAP_BEGIN)
    try:
        if not _made_unreadable(ws / ORDERS_OPENAPI):
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        run = scan_of(capsys, ws)
    finally:
        (ws / ORDERS_OPENAPI).chmod(0o644)
    expected = [
        could_not_measure(("orders", "orders/openapi.yaml cannot be read now")),
        f"{MAP_SHOWN}:{begin}: MAJOR repo-unmapped: ledger",
        note_line(NO_ROW),
        scan_line(1, 3, (1, 0, 1)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    assert (run.code, run.lines) == (1, expected), run.out


def test_a_service_with_nothing_to_compare_keeps_the_scan_at_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-106 (team-map-provenance#AC-18, team-map-provenance#R-15): W2 with
    a third repository `ledger` holding only `notes.txt`, its row added by hand, then written.
    Ledger reads `unknown` by a reason a write cannot clear: the scan exits 2, and so does the
    same run with `--baseline`."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    ledger_repository(ws, {"notes.txt": "notes\n"})
    # Eight cells: a write's map has Clone URL last (team-project-collaboration, design C1).
    insert_lines(ws / MAP_FILE, TEAM_MAP_END, [LEDGER_ROW + " - |"])
    assert main(["service-index", "--workspace", str(ws), "--write"]) == 0
    capsys.readouterr()
    reason = "no source file of ledger to compare: neither the block nor the folder lists one"
    expected = [
        could_not_measure(("ledger", reason)),
        scan_line(0, 3, (2, 0, 1)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    run = scan_of(capsys, ws)
    assert (run.code, run.lines) == (2, expected), run.out
    judged = scan_of(capsys, ws, "--baseline")
    assert judged.code == 2, judged.out
    assert judged.lines[0] == expected[0], judged.out


def baseline_segment() -> str:
    """The segment of a judged run with one pre-existing finding, which closes the scan line."""
    return f"; baseline {accepted_findings.FILE_NAME}: 1 pre-existing, 0 stale ---"


def test_unknown_freshness_keeps_a_run_whose_every_finding_is_accepted_at_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-109 (team-map-provenance#AC-18 with `--baseline`): W2 with a third
    repository `ledger` and no row for it, its `repo-unmapped` written into the
    accepted-findings file. The control: `--baseline` exits 0. Then the block taken out: the
    could-not-measure line comes first, the accepted finding prints after `pre-existing:`
    below it, and the run exits 2."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    ledger_repository(ws, {"AGENTS.md": "# ledger\n"})
    assert scan_of(capsys, ws, "--write-baseline").code == 0
    accepted = json.loads((ws / accepted_findings.FILE_NAME).read_text("utf-8"))
    (entry,) = accepted["entries"]
    assert (entry["kind"], entry["subject"]) == ("repo-unmapped", "ledger")  # no note
    control = scan_of(capsys, ws, "--baseline")
    assert control.code == 0, control.out
    without_provenance(ws / MAP_FILE)
    run = scan_of(capsys, ws, "--baseline")
    begin = line_of(ws / MAP_FILE, TEAM_MAP_BEGIN)
    expected = [
        could_not_measure((W2_ROWS, reason_text(provenance.Reason.NO_BLOCK))),
        f"{accepted_findings.PRE_EXISTING}{MAP_SHOWN}:{begin}: MAJOR repo-unmapped: ledger",
        note_line(NO_ROW),
        scan_line(0, 3, (0, 0, 2)).removesuffix(" ---") + baseline_segment(),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    assert (run.code, run.lines) == (2, expected), run.out


def accepted_file(ws: Path, *keys: tuple[str, str]) -> Path:
    """An accepted-findings file written by hand in the tracked location of a W2 copy, each
    (kind, subject) accepted once at the map file."""
    entries = [
        {"check": "spec-check", "file": MAP_SHOWN, "kind": k, "subject": s, "count": 1}
        for k, s in keys
    ]
    file = ws / accepted_findings.FILE_NAME
    file.write_text(
        json.dumps({"format": 1, "entries": entries}, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return file


@pytest.mark.parametrize("option", ["--baseline", "--write-baseline"])
def test_an_accepted_row_without_folder_reaches_exit_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], option: str
) -> None:
    """team-map-provenance#TC-116 and team-map-provenance#TC-117 (team-map-provenance#AC-25
    rows 2 and 3): W2 with billing's folder removed and a file that accepts its
    `row-without-folder` (and, for the write, an entry the run does not find). Billing has no
    freshness, so nothing keeps the run from exit 0: `--baseline` prints the finding as
    pre-existing, and `--write-baseline` writes the one entry and drops the other."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    billing = row_number(ws, "billing")
    _remove_tree(ws / "billing")
    accepted = [("row-without-folder", "billing")]
    if option == "--write-baseline":
        accepted.append(("repo-unmapped", "ghost"))
    file = accepted_file(ws, *accepted)
    run = scan_of(capsys, ws, option)
    assert run.code == 0, run.out
    assert not [line for line in run.lines if "could not measure" in line], run.out
    old = f"{MAP_SHOWN}:{billing}: MAJOR row-without-folder: billing"
    if option == "--baseline":
        scan = scan_line(0, 1, (1, 0, 0)).removesuffix(" ---") + baseline_segment()
        expected = [
            accepted_findings.PRE_EXISTING + old,
            note_line(NOT_CLONED),
            scan,
            SENTENCE,
            WORKSPACE_ONLY,
        ]
        assert run.lines == expected, run.out
    else:
        key = accepted_findings.Key("spec-check", MAP_SHOWN, *accepted[0])
        assert accepted_findings.read(ws, file) == {key: 1}
        dropped = f"dropped: {MAP_SHOWN}: repo-unmapped: ghost"
        assert [line for line in run.lines if line.startswith(dropped)], run.out
        written = (
            f"; baseline {accepted_findings.FILE_NAME} written: "
            "1 for this run, 1 dropped, 0 kept ---"
        )
        assert run.scan.endswith(written), run.out
        assert "; freshness: 1 unchanged, 0 changed since read, 0 unknown" in run.scan


@pytest.mark.parametrize("file", ["holds an entry the write would drop", "absent"])
def test_a_write_over_unknown_freshness_writes_nothing_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], file: str
) -> None:
    """team-map-provenance#TC-110 (team-map-provenance#AC-22 row 2): team-map-provenance#TC-109's
    state after the block is taken out, with (a) one more entry written by hand that the run
    does not find, or (b) no accepted-findings file. The write is refused: the run prints the
    freshness line first, no finding line, a scan line with no baseline segment, the sentence
    and `spec: not given`, and exits 2; (a) the file keeps its bytes, (b) no file is made."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    ledger_repository(ws, {"AGENTS.md": "# ledger\n"})
    place = ws / accepted_findings.FILE_NAME
    assert scan_of(capsys, ws, "--write-baseline").code == 0
    ledger = accepted_findings.Key("spec-check", MAP_SHOWN, "repo-unmapped", "ledger")
    assert accepted_findings.read(ws, place) == {ledger: 1}
    without_provenance(ws / MAP_FILE)
    if file == "absent":
        place.unlink()
    else:
        accepted_file(ws, ("repo-unmapped", "ledger"), ("repo-unmapped", "ghost"))
    held = place.read_bytes() if place.exists() else None
    run = scan_of(capsys, ws, "--write-baseline")
    expected = [
        could_not_measure((W2_ROWS, reason_text(provenance.Reason.NO_BLOCK))),
        scan_line(0, 3, (0, 0, 2)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    assert (run.code, run.lines, run.err) == (2, expected, ""), run.out
    if held is None:
        assert not place.exists()
    else:
        assert place.read_bytes() == held


def test_one_service_whose_freshness_cannot_be_measured_stops_a_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#AC-22 row 2 at its edge, one service of three: the workspace of
    team-map-provenance#TC-106, where ledger alone reads `unknown` by a reason a write cannot clear
    (team-map-provenance#R-15). `--write-baseline` writes no file and exits 2, its first line
    naming ledger alone."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    ledger_repository(ws, {"notes.txt": "notes\n"})
    # Eight cells: a write's map has Clone URL last (team-project-collaboration, design C1).
    insert_lines(ws / MAP_FILE, TEAM_MAP_END, [LEDGER_ROW + " - |"])
    assert main(["service-index", "--workspace", str(ws), "--write"]) == 0
    capsys.readouterr()
    reason = "no source file of ledger to compare: neither the block nor the folder lists one"
    expected = [
        could_not_measure(("ledger", reason)),
        scan_line(0, 3, (2, 0, 1)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    run = scan_of(capsys, ws, "--write-baseline")
    assert (run.code, run.lines) == (2, expected), run.out
    assert not (ws / accepted_findings.FILE_NAME).exists()


def test_a_write_over_an_unreadable_file_and_unknown_freshness_names_the_file_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The design's rule for `unmeasured` set by something else than freshness, with
    `--write-baseline` (team-map-provenance#AC-22): W2 with no block and an accepted-findings
    file that is no JSON. The file's could-not-measure line stays first and the freshness line
    follows it; `spec: not given` stays dropped, exit 2, and the file keeps its bytes. The
    control: the same file with the block in place prints the file's line and no freshness
    line."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    place = ws / accepted_findings.FILE_NAME
    place.write_text("not json\n", encoding="utf-8")
    held = place.read_bytes()
    control = scan_of(capsys, ws, "--write-baseline")
    assert control.code == 2, control.out
    assert control.lines[0].startswith(f"{accepted_findings.FILE_NAME}:"), control.out
    assert control.lines[1:] == [scan_line(0, 2, (2, 0, 0)), SENTENCE], control.out
    without_provenance(ws / MAP_FILE)
    run = scan_of(capsys, ws, "--write-baseline")
    first = could_not_measure((W2_ROWS, reason_text(provenance.Reason.NO_BLOCK)))
    expected = [control.lines[0], first, scan_line(0, 2, (0, 0, 2)), SENTENCE]
    assert (run.code, run.lines) == (2, expected), run.out
    assert place.read_bytes() == held


def test_a_write_over_an_empty_input_and_unknown_freshness_names_the_empty_input_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Beside team-map-provenance#TC-110 (team-map-provenance#AC-22): W2 with both service
    repositories removed and its provenance block taken out, so the run reads no repository
    and every service reads unknown. `--write-baseline` writes nothing and exits 2: the line
    naming the empty input stays first and the freshness line follows it, and no
    accepted-findings file is made."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    _remove_tree(ws / "orders")
    _remove_tree(ws / "billing")
    without_provenance(ws / MAP_FILE)
    run = scan_of(capsys, ws, "--write-baseline")
    empty = "could not measure: the workspace holds no service repository"
    assert run.lines[0].startswith(empty), run.out
    freshness = could_not_measure((W2_ROWS, reason_text(provenance.Reason.NO_BLOCK)))
    expected = [freshness, scan_line(0, 0, (0, 0, 2)), SENTENCE]
    assert (run.code, run.lines[1:]) == (2, expected), run.out
    assert not (ws / accepted_findings.FILE_NAME).exists()


def test_the_scan_writes_nothing_but_the_accepted_findings_file_on_a_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-137 (team-map-provenance#NFR-03): W2 with orders' OpenAPI
    document edited. The scan alone and the scan with `--baseline` leave the workspace as it
    was; with `--write-baseline` it exits 0 and the one path that differs is the
    accepted-findings file."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    bumped(ws)
    for flags in ((), ("--baseline",)):
        before = snapshot(ws)
        run = scan_of(capsys, ws, *flags)
        assert run.code == 1, run.out
        assert snapshot(ws) == before, flags
    before = snapshot(ws)
    run = scan_of(capsys, ws, "--write-baseline")
    assert run.code == 0, run.out
    after = snapshot(ws)
    differ = sorted(
        path for path in {*before, *after} if before.get(path) != after.get(path)
    )
    assert differ == [accepted_findings.FILE_NAME], differ


def test_an_error_the_verdict_does_not_expect_ends_the_scan_as_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-135 (b) (team-map-provenance#NFR-02): W2, whose scan exits 0
    (the positive precondition); then the comparison replaced by one that raises
    `RuntimeError`, which maps to no reason for `unknown`. The scan exits 2 with `main`'s line
    for an unexpected error and the traceback on stderr; no printed line holds `unchanged`."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    assert scan_of(capsys, ws).code == 0

    def failing(*_args: object, **_kwargs: object) -> provenance.Verdict:
        raise RuntimeError("planted")

    # Replaces code, to prove a guard bites: no defect of the kit reads as a verdict.
    monkeypatch.setattr(provenance, "compare", failing)
    run = scan_of(capsys, ws)
    line = "error: could not measure: unexpected RuntimeError, traceback on stderr"
    assert (run.code, run.lines) == (2, [line]), run.out
    assert "RuntimeError" in run.err and "unchanged" not in run.out


def test_the_scan_starts_git_alone_and_only_to_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-140 (2) (team-map-provenance#NFR-03, as
    freshness-shared-branch#NFR-02 changed it): W2 with orders changed. The scan starts git, and
    only with the commands that read a repository (`not_reading`); the control,
    `service-index --write`, starts git with others, so the check is not blind."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    bumped(ws)
    starts = starts_recorded(monkeypatch)
    assert scan_of(capsys, ws).code == 1
    assert starts and not_reading(starts) == []
    assert main(["service-index", "--workspace", str(ws), "--write"]) == 0
    capsys.readouterr()
    assert not_reading(starts)


def test_a_finding_names_every_changed_file_sorted_and_none_cut(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-157 (2) (team-map-provenance#NFR-10): W2 with orders' OpenAPI
    document edited, its `pyproject.toml` deleted and twelve `.proto` files added. The one
    finding names all fourteen, sorted by path, each with its change."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    bumped(ws)
    (ws / "orders" / "pyproject.toml").unlink()
    (ws / "orders" / "api").mkdir()
    added = [f"orders/api/n{number:02}.proto" for number in range(1, 13)]
    for name in added:
        (ws / name).write_text(PROTO, encoding="utf-8", newline="\n")
    run = scan_of(capsys, ws)
    files = [
        *(f"{name} (appeared)" for name in added),
        "orders/openapi.yaml (edited)",
        "orders/pyproject.toml (gone)",
    ]
    finding = (
        f"{MAP_SHOWN}:{row_number(ws, 'orders')}: MAJOR changed-since-read: "
        f"orders: {changed_detail('orders', ', '.join(files))}"
    )
    assert (run.code, run.lines[0]) == (1, finding), run.out


CLASS_TABLE_DEFECTS = {  # team-map-provenance#VF-06.a and team-map-provenance#VF-06.b
    "digest taken off a read file": (
        "file openapi.yaml",
        "a read file with no digest and no unread record of its path",
    ),
    "digest put on a file counted by its name": (
        "file pyproject.toml",
        "a file counted by its name with a digest",
    ),
}


@pytest.mark.parametrize("plant", list(CLASS_TABLE_DEFECTS))
def test_a_stamp_that_disagrees_with_the_class_table_is_unreadable_for_every_service(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#TC-162 (2) (team-map-provenance#AC-21, team-map-provenance#AC-18):
    W2 with orders' `file openapi.yaml` record changed by hand, its digest taken off or copied
    onto `file pyproject.toml`. The block cannot be read, so the could-not-measure line names
    both services with the record's line; exit 2; the scan writes nothing."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    map_file = ws / MAP_FILE
    lines = _lines(map_file)
    (read,) = [line for line in lines if line.startswith("file openapi.yaml ")]
    (by_name,) = [line for line in lines if line.startswith("file pyproject.toml")]
    digest = read.split(" ")[2]
    if plant == "digest taken off a read file":
        plant_line(map_file, read, ["file openapi.yaml"])
    else:
        plant_line(map_file, by_name, [f"file pyproject.toml {digest}"])
    start, defect = CLASS_TABLE_DEFECTS[plant]
    at = next(n for n, line in enumerate(_lines(map_file), 1) if line.startswith(start))
    reason = reason_text(
        provenance.Reason.BLOCK_UNREADABLE,
        defect=provenance.BlockDefect(MAP_SHOWN, at, defect),
    )
    before = snapshot(ws)
    run = scan_of(capsys, ws)
    expected = [
        could_not_measure((W2_ROWS, reason)),
        scan_line(0, 2, (0, 0, 2)),
        SENTENCE,
        WORKSPACE_ONLY,
    ]
    assert (run.code, run.lines) == (2, expected), run.out
    assert snapshot(ws) == before


@pytest.mark.parametrize(
    ("folder", "edited"),
    [("orders/clients", False), ("orders/clients", True), ("orders", False)],
)
def test_what_the_last_write_could_not_read_is_named_until_a_write_reads_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str, edited: bool
) -> None:
    """team-map-provenance#TC-17 (2) and team-map-provenance#TC-165 (2), the scan's half
    (team-map-provenance#UC-01 A3): W2 written again while `folder` could not be listed (mode
    0o111: `orders/.git` is still found), then listable again. The scan names what the write
    could not read and exits 2; with orders' `Test command:` line given another command, a part
    the readers take (team-map-provenance#CH-39), the measured difference outranks it, the
    finding names both, and the run exits 1. Skipped and counted
    where a mode-0o111 folder can still be listed (Windows, root)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    target = ws / folder
    target.chmod(0o111)
    try:
        try:
            os.listdir(target)
        except PermissionError:
            pass
        else:
            pytest.skip("a mode-0o111 folder can still be listed here: counted")
        # Accepted: the folder changes orders' stamp (team-project-collaboration design
        # C3), and only an accepted write records what it could not read.
        written = ["service-index", "--workspace", str(ws), "--write"]
        assert main([*written, "--accept", "orders"]) == 2
    finally:
        target.chmod(0o755)
    capsys.readouterr()
    if edited:
        orders_command_changed(ws)
    run = scan_of(capsys, ws)
    if edited:
        first = (
            f"{MAP_SHOWN}:{row_number(ws, 'orders')}: MAJOR changed-since-read: "
            f"orders: {changed_detail('orders', 'orders/AGENTS.md (edited)', folder)}"
        )
        expected = [
            first,
            clone_note("orders"),
            scan_line(1, 2, (1, 1, 0)),
            SENTENCE,
            WORKSPACE_ONLY,
        ]
    else:
        reason = f"the last service-index --write could not read {folder}"
        first = could_not_measure(("orders", reason))
        expected = [first, scan_line(0, 2, (1, 0, 1)), SENTENCE, WORKSPACE_ONLY]
    assert (run.code, run.lines) == (1 if edited else 2, expected), run.out


# --- spec-check: the kind census -----------------------------------------------------------


def kind_census(
    declared: Iterable[str], planted: Mapping[str, frozenset[str]]
) -> tuple[list[str], list[str]]:
    """(declared kinds no planted case asserts, asserted kinds the module does not declare)."""
    kinds = set(declared)
    asserted = set[str]().union(*planted.values())
    return sorted(kinds - asserted), sorted(asserted - kinds)


def cases_no_test_names(source: str, planted: Iterable[str]) -> list[str]:
    """The planted cases no collected test of `source` names: a case counts toward the kind
    census only while a `test_` function holds its id in a string, so a row whose test was
    removed, or renamed out of collection, no longer keeps its kind counted."""
    strings: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            strings += [
                inner.value
                for inner in ast.walk(node)
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str)
            ]
    return sorted(
        case
        for case in planted
        if not any(re.search(re.escape(case) + r"(?![\w-])", text) for text in strings)
    )


def test_every_kind_spec_check_declares_has_a_planted_case() -> None:
    """multi-service-specs#TC-605"""
    assert spec_check.KINDS, "spec_check declares no kind"
    assert len(set(spec_check.KINDS)) == len(spec_check.KINDS), spec_check.KINDS
    assert kind_census(spec_check.KINDS, PLANTED_KINDS) == ([], [])
    # Control: a declared kind with no planted case is named, so a kind added without a
    # plant turns the suite red.
    assert kind_census((*spec_check.KINDS, "planted-kind"), PLANTED_KINDS) == (
        ["planted-kind"],
        [],
    )
    # multi-service-specs#TF-8: each planted case is named by a test that still runs, and a
    # case whose test is renamed out of collection is named here (the control).
    source = Path(__file__).read_text(encoding="utf-8")
    assert cases_no_test_names(source, PLANTED_KINDS) == []
    renamed = "def _gone(\n    tmp_path: Path) -> None:\n    case = 'planted-case'\n"
    assert cases_no_test_names(renamed, ["planted-case"]) == ["planted-case"]


# --- the cold read's fixes -------------------------------------------------------------------


def refuse_stat(
    monkeypatch: pytest.MonkeyPatch, refused: Path, *, lstat: bool = True
) -> None:
    """Make every stat and every `os.scandir` listing of `refused` raise PermissionError, as a
    folder the run may not look at does. Replaces code to prove a guard bites: the run's
    handling of such a folder, on every system and Python, where the chmod cases above make
    one only where the system allows it."""
    named = os.path.normcase(os.path.abspath(refused))

    def refusing(
        real: Callable[..., os.stat_result],
    ) -> Callable[..., os.stat_result]:
        def stat_unless_refused(
            path: object, *args: object, **kwargs: object
        ) -> os.stat_result:
            # A file descriptor or bytes goes through to the real call.
            if (
                isinstance(path, (str, Path))
                and os.path.normcase(os.path.abspath(path)) == named
            ):
                raise PermissionError(errno.EACCES, "Permission denied", str(path))
            return real(path, *args, **kwargs)

        return stat_unless_refused

    monkeypatch.setattr(os, "stat", refusing(os.stat))
    if lstat:
        monkeypatch.setattr(os, "lstat", refusing(os.lstat))
    # From Python 3.14 `Path.is_symlink` answers False where the stat is refused, so a walk
    # goes on to list the folder: the folder refuses that too, as it does on a real system.
    real_scandir = os.scandir

    def scandir_unless_refused(path: object = ".") -> Iterator[os.DirEntry[str]]:
        if (
            isinstance(path, (str, Path))
            and os.path.normcase(os.path.abspath(path)) == named
        ):
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real_scandir(cast(str, path))

    monkeypatch.setattr(os, "scandir", scandir_unless_refused)


def test_a_brief_named_with_an_upper_case_suffix_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#CC-7: brief-check reads a brief named `S3-billing.MD`, so spec-check
    reads it too and the clean run still counts four briefs, as the fixture's own names give
    (the control)."""
    ws = copy_three_service(tmp_path)
    assert_clean(run_b0(capsys, ws))
    brief = spec_of(ws) / "briefs" / "S3-billing.md"
    brief.rename(brief.with_name("S3-billing.MD"))
    assert_clean(run_b0(capsys, ws))


def test_a_child_link_is_never_entered_and_stops_no_run_and_the_scan_line_names_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#CC-3, as the fix read's F3 ruled: a child of the workspace that is a
    link, to a folder inside it or out of it, is never entered and stops no run; the scan line
    names each. A team-map service behind such a link is a row without a folder, so nothing it
    holds passes unseen (the planted row); the clean fixture is the control of the names."""
    ws = copy_three_service(tmp_path)
    assert_clean(run_b0(capsys, ws))
    _link_to(ws / "billing-alias", ws / "billing")
    outside = tmp_path / "ledger"
    outside.mkdir()
    git_init(outside)
    _link_to(ws / "ledger", outside)
    named = (
        CLEAN_SCAN.removesuffix(" ---")
        + "; child links not entered: billing-alias, ledger ---"
    )
    assert_clean(run_b0(capsys, ws), named)
    payments = (
        "| payments | team-payments | Python | payments/AGENTS.md | `uv run pytest` "
        "| payments-api@v1 | - |"
    )
    ledger = "| ledger | - | Python | ledger/AGENTS.md | `uv run pytest` | - | - |"
    plant_line(ws / MAP_FILE, payments, [payments, ledger])
    run = run_b0(capsys, ws)
    assert [(f.kind, f.subject) for f in run.findings] == [
        ("row-without-folder", "ledger")
    ], run.out


def test_the_briefs_folder_is_listed_at_the_path_the_guard_returned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TF-12: the briefs folder is listed at the path the guard returned,
    as every reader opens the path the guard returned. A guard that answers with an empty folder
    makes the difference visible on every system: no brief is read. The clean run, four briefs,
    is the control."""
    ws = copy_three_service(tmp_path)
    assert_clean(run_b0(capsys, ws))
    answer = tmp_path / "answer"
    answer.mkdir()
    _guard_answering_with(monkeypatch, "briefs", answer)
    run = run_b0(capsys, ws)
    assert ", 0 briefs, " in run.scan, run.out


C1_ROW_HEAD = "| C1 | event | orders | billing, shipping | v1 | v2 | no |"


def test_a_move_needs_an_add_of_the_same_version(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TF-14: the merge order's add of C1 at another version than the moves
    of C1@v2 below it leaves each move with no add step. The clean fixture is the control."""
    ws = copy_three_service(tmp_path)
    assert_clean(run_b0(capsys, ws))
    plant_line(tasks_of(ws), STEP_2, [STEP_2.replace("add C1@v2", "add C1@v3")])
    run = run_b0(capsys, ws)
    assert run.code == 1, run.out
    assert [(f.kind, f.subject) for f in run.findings] == [
        ("merge-before-producer", "S3 (move C1@v2): no add step"),
        ("merge-before-producer", "S4 (move C1@v2): no add step"),
    ], run.out


def test_a_contract_a_service_consumes_from_itself_is_no_cycle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TF-14: a producer named among its own contract's consumers is an edge
    the graph does not draw, the one finding; a cycle needs two services or more."""
    ws = copy_three_service(tmp_path)
    design = design_of(ws)
    lines = design.read_text(encoding="utf-8").splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith(C1_ROW_HEAD))
    lines[at] = lines[at].replace(
        "| orders | billing, shipping |", "| orders | orders, billing, shipping |"
    )
    design.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    run = run_b0(capsys, ws)
    assert [(f.severity, f.kind, f.subject) for f in run.findings] == [
        ("BLOCKER", "contract-not-drawn", "C1 (orders -> orders)")
    ], run.out


# --- team-project-collaboration, design C3: a merge conflict, and two wordings -----------------


def test_spec_check_names_a_merge_conflict_in_the_table_with_its_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-143: as TC-67, W2's table holding a git merge conflict
    around orders' row: the scan exits 2, its first line naming the map file at the conflict's
    first line and `a git merge conflict, lines <first> to <last>`, as the lookup does (one
    seam, `workspace.blocks_in`)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    lines = _lines(ws / MAP_FILE)
    (at,) = [n for n, line in enumerate(lines) if line.startswith("| orders |")]
    theirs = lines[at].replace("v1", "v2")
    lines[at : at + 1] = [
        "<<<<<<< HEAD",
        lines[at],
        "=======",
        theirs,
        ">>>>>>> theirs",
    ]
    (ws / MAP_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    first, last = at + 1, at + 5
    run = scan_of(capsys, ws)
    assert run.code == 2, run.out
    assert run.lines[0].startswith(
        f"{MAP_SHOWN}:{first}: could not measure: a git merge conflict, "
        f"lines {first} to {last}; "
    ), run.out
    assert (
        '`git checkout "origin/<default branch>" -- .ai/team-map.md`' in run.lines[0]
    ), run.out


def test_a_changed_service_finding_names_the_members_clone_and_stays_major(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-77 (AC-24, team-map-provenance#D-22 standing): as TC-76,
    orders' OpenAPI document edited after the write. The scan's finding is `MAJOR
    changed-since-read`, its subject as before, with the clone-state sentence on its note line
    right under it (CH-33), and the run exits 1, as before."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    path = ws / "orders" / "openapi.yaml"
    text = path.read_text(encoding="utf-8")
    assert text.count("version: v1") == 1
    path.write_text(text.replace("version: v1", "version: v2"), encoding="utf-8")
    run = scan_of(capsys, ws)
    assert run.code == 1, run.out
    finding = (
        f"{MAP_SHOWN}:{row_number(ws, 'orders')}: MAJOR changed-since-read: orders: "
        "orders/openapi.yaml (edited)"
    )
    at = run.lines.index(finding)
    assert run.lines[at + 1] == (
        "  this can mean your orders clone is at another commit than the last writer's, "
        "or holds uncommitted edits or a file git ignores there, such as a generated one"
    ), run.out


def test_row_without_folder_says_the_service_may_not_be_cloned_here(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-78: W2 with billing's folder absent. The
    `row-without-folder` finding adds that this can mean the service is not cloned on this
    machine, on its note line right under the finding; its severity is Major and the run exits
    1, as before. Its CH-33 run: an accepted-findings file that accepts that finding as an
    earlier release wrote it, subject `billing`: `--baseline` reports it `pre-existing`,
    never new, and exits 0."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    _remove_tree(ws / "billing")
    run = scan_of(capsys, ws)
    assert run.code == 1, run.out
    finding = (
        f"{MAP_SHOWN}:{row_number(ws, 'billing')}: MAJOR row-without-folder: billing"
    )
    at = run.lines.index(finding)
    assert run.lines[at + 1] == (
        "  this can mean the service is not cloned on this machine"
    ), run.out
    report = spec_check.check(ws)
    (found,) = report.findings
    assert spec_check.key_of(found, ws).subject == "billing"
    accepted_file(ws, ("row-without-folder", "billing"))
    judged = scan_of(capsys, ws, "--baseline")
    assert judged.code == 0, judged.out
    assert accepted_findings.PRE_EXISTING + finding in judged.lines, judged.out
    assert finding not in judged.lines, judged.out


CONFLICT_SIDES = ("<<<<<<< HEAD", "=======", ">>>>>>> theirs")


def conflict_around(
    path: Path, starts: str, ours_first: Sequence[str] = ()
) -> tuple[int, int]:
    """A git merge conflict as git leaves one in place of the one line of `path` that starts
    with `starts`: `ours_first` and that line on our side, the line with a word added on theirs.
    The numbers of its first and last lines."""
    lines = _lines(path)
    (at,) = [n for n, line in enumerate(lines) if line.startswith(starts)]
    ours, middle, end = CONFLICT_SIDES
    side = [*ours_first, lines[at]]
    lines[at : at + 1] = [ours, *side, middle, f"{lines[at]} theirs", end]
    _write_lines(path, lines)
    return at + 1, at + len(side) + 4


def lookup_of(capsys: pytest.CaptureFixture[str], ws: Path) -> Run:
    """`team-map --workspace <ws>` in process."""
    code = main(["team-map", "--workspace", str(ws)])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


@pytest.mark.parametrize(
    "plant", ["agents-md outside the pointer", "agents-md inside the pointer"]
)
def test_a_conflict_in_the_tracked_agents_md_stops_only_over_the_pointer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-project-collaboration#TC-143, its CH-28 runs on the tracked `AGENTS.md`, which the
    team also writes by hand: a conflict below the pointer block stops nothing, spec-check and
    the lookup exiting 0 as before this work; one over the pointer's `Spec location:` line stops
    both with exit 2, naming `AGENTS.md`'s range and a recovery by hand, never `git checkout
    --theirs`, which would drop the member's own edits to the file."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    agents = ws / "AGENTS.md"
    if plant.endswith("outside the pointer"):
        _write_lines(agents, [*_lines(agents), "", "A note the team wrote."])
        first, last = conflict_around(agents, "A note the team wrote.")
    else:
        first, last = conflict_around(agents, "Spec location:")
    for run in (scan_of(capsys, ws), lookup_of(capsys, ws)):
        if plant.endswith("outside the pointer"):
            assert run.code == 0, run.out
            assert "merge conflict" not in run.out
            continue
        assert run.code == 2, run.out
        (line,) = [line for line in run.lines if "merge conflict" in line]
        assert line.startswith(
            f"AGENTS.md:{first}: could not measure: a git merge conflict, lines {first} to "
            f"{last}, over its team-map block; "
        ), line
        assert "Resolve this conflict in AGENTS.md by hand" in line, line
        assert "git checkout" not in line and "--theirs" not in line, line


def test_a_conflict_whose_side_opens_an_unclosed_fence_is_named_as_a_conflict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-143, its CH-28 fenced run: W2's map holds a conflict
    around orders' row whose one side opens a code fence it never closes. spec-check exits 2
    naming the conflict and its lines, not the open code block; the control, the same fence
    line with no conflict, is the open code block."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    map_file = ws / MAP_FILE
    clean = _lines(map_file)
    first, last = conflict_around(map_file, "| orders |", ours_first=["```text"])
    run = scan_of(capsys, ws)
    assert run.code == 2, run.out
    assert run.lines[0].startswith(
        f"{MAP_SHOWN}:{first}: could not measure: a git merge conflict, lines {first} to "
        f"{last}; "
    ), run.out
    assert "never closed" not in run.out
    at = next(n for n, line in enumerate(clean) if line.startswith("| orders |"))
    _write_lines(map_file, [*clean[:at], "```text", *clean[at:]])
    control = scan_of(capsys, ws)
    assert control.code == 2, control.out
    assert "a code block that is never closed" in control.lines[0], control.out


def test_spec_check_takes_a_monorepos_service_folders_as_service_index_writes_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-151, spec-check's run (design C2: `spec_check._read` takes
    the same scan): a monorepo whose `package.json` declares `apps/*`, written by service-index.
    spec-check counts its 2 service folders, finds no `row-without-folder` and no
    `repo-unmapped`, and judges both `unchanged`; once `apps/web`'s `package.json` is edited it
    judges that one changed since read. The control, a third declared folder added and tracked,
    is a `repo-unmapped` finding: the scan is the monorepo's, not the workspace's child
    repositories, of which it holds none."""
    root = tmp_path / "shop"
    files = {
        "package.json": '{"name": "shop", "workspaces": ["apps/*"]}\n',
        "package-lock.json": "{}\n",
        "apps/web/package.json": '{"name": "web", "scripts": {"test": "vitest"}}\n',
        "apps/admin/package.json": '{"name": "admin"}\n',
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    git_init(root)
    assert (
        subprocess.run(["git", "-C", str(root), "add", "-A"], check=False).returncode
        == 0
    )
    written = main(
        [
            "service-index",
            "--workspace",
            str(root),
            "--tracked-location",
            str(root),
            "--write",
        ]
    )
    assert written == 0, capsys.readouterr().out
    capsys.readouterr()
    clean = scan_of(capsys, root)
    assert clean.code == 0, clean.out
    assert "row-without-folder" not in clean.out and "repo-unmapped" not in clean.out
    assert "2 workspace repositories" in clean.scan, clean.out
    assert "freshness: 2 unchanged, 0 changed since read" in clean.scan, clean.out
    (root / "apps" / "web" / "package.json").write_text(
        '{"name": "web", "scripts": {"test": "vitest run"}}\n', encoding="utf-8"
    )
    edited = scan_of(capsys, root)
    assert "freshness: 1 unchanged, 1 changed since read" in edited.scan, edited.out
    assert "apps/web" in edited.out, edited.out
    (root / "apps" / "new").mkdir()
    (root / "apps" / "new" / "package.json").write_text("{}\n", encoding="utf-8")
    assert (
        subprocess.run(["git", "-C", str(root), "add", "-A"], check=False).returncode
        == 0
    )
    control = scan_of(capsys, root)
    assert "repo-unmapped" in control.out and "apps/new" in control.out, control.out


# --- spec-check: two folders of contract tests, and a wait on a pull request of another spec ------

TWO_TESTS = (
    "provider test at billing/tests/contracts/c2/, shipping/tests/contracts/c2/; "
    "written by shipping; run by billing"
)
OUTSIDE = "payments#9 (outside)"


@pytest.mark.parametrize(
    "cell",
    [
        TWO_TESTS,
        TWO_TESTS.replace(", shipping", " , shipping"),
        TWO_TESTS.replace("c2/;", "c2/ (published by S1);"),
    ],
    ids=["comma", "space-before-the-comma", "published-by"],
)
def test_a_contract_tested_in_two_folders_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], cell: str
) -> None:
    ws = copy_three_service(tmp_path)
    edit_row(design_of(ws), "C2", {CONTRACT_TEST: cell})
    # C2 is published by S1 in the third cell, and each stream that uses it comes after S1.
    assert_clean(run_b0(capsys, ws))
    design = spec_tables.read_design(spec_tables.read_document(design_of(ws)))
    test = next(row for row in design.contracts or () if row.id == "C2").contract_test
    assert isinstance(test, spec_tables.ContractTestAt)
    assert test.paths == ("billing/tests/contracts/c2/", "shipping/tests/contracts/c2/")


@pytest.mark.parametrize(
    "joined",
    [" and ", ", ,", ", the folder "],
    ids=["and", "empty-between-two-commas", "words-in-the-second"],
)
def test_a_second_test_path_that_is_no_path_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], joined: str
) -> None:
    ws = copy_three_service(tmp_path)
    cell = TWO_TESTS.replace(", ", joined, 1)
    line = edit_row(design_of(ws), "C2", {CONTRACT_TEST: cell})
    assert_unmeasured_at(run_b0(capsys, ws), f"{DESIGN}:{line}", CONTRACT_TEST)


def test_a_wait_marked_as_outside_is_printed_as_declared_and_sets_no_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = copy_three_service(tmp_path)
    line = edit_row(tasks_of(ws), "3", {"Waits for": f"orders#41, {OUTSIDE}"})
    run = run_b0(capsys, ws)
    said = f"step 3 waits for {OUTSIDE}, a pull request of another spec: declared, not checked"
    note = f"{TASKS}:{line}: note: {said}"
    assert (run.code, run.lines) == (0, [note, CLEAN_SCAN, PARTICIPANTS]), run.out


def test_a_wait_marked_as_outside_stands_for_no_wait_inside_the_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = copy_three_service(tmp_path)
    line = edit_row(tasks_of(ws), "3", {"Waits for": OUTSIDE})
    run = run_b0(capsys, ws)
    assert run.code == 1, run.out
    assert run.findings == [
        blocker(TASKS, line, "merge-before-producer", MOVE_BEFORE_ADD)
    ]
    assert f"step 3 waits for {OUTSIDE}, a pull request of another spec" in run.out


@pytest.mark.parametrize(
    ("wait", "named"),
    [
        ("payments#9", "which is no pull request of the table"),
        ("orders#41 (outside)", "which is a pull request of the table"),
        ("payments#9 (elsewhere)", "which is no pull request of the table"),
        ("(outside)", "which is no pull request of the table"),
    ],
    ids=["unmarked", "marked-but-in-the-table", "another-mark", "the-mark-alone"],
)
def test_a_wait_that_is_not_marked_right_still_stops_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], wait: str, named: str
) -> None:
    ws = copy_three_service(tmp_path)
    line = edit_row(tasks_of(ws), "3", {"Waits for": wait})
    assert_unmeasured_at(run_b0(capsys, ws), f"{TASKS}:{line}", "step 3", named)
