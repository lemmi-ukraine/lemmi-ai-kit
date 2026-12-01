"""`service-index`, the indexer behind kit-setup's workspace mode, on the four-language fixture.

Every case starts from a copy of `tests/fixtures/four-language/` (four service repositories: a
Python, a C#, a Go and a TypeScript one) that this file makes under `tmp_path`, with `git init`
in each child, because a nested repository cannot be committed. The two layouts are built at
test time: the parent layout makes the workspace folder a repository whose `.gitignore` drops
every child folder but `.specs/` and `.ai/`; the specs layout makes a child repository `specs`
and leaves the workspace folder no repository. Folders the checkout ignores (`dist/`, `build/`,
`.venv/`) and every link are made here too, never stored.

A function case calls `service_index` on the tree; a CLI case runs `main(["service-index", ...])`
in-process and reads stdout and the files. A case that expects nothing names its control.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_spec_check import (
    _link_to,  # pyright: ignore[reportPrivateUsage]
    _remove_tree,  # pyright: ignore[reportPrivateUsage]
    git_init,
    imported_names,
    non_standard_imports,
    refuse_stat,
)

from lemmi_ai_kit import service_index, spec_tables, workspace
from lemmi_ai_kit.cli import main

REPO_ROOT = Path(__file__).resolve().parents[1]
FOUR_LANGUAGE = REPO_ROOT / "tests" / "fixtures" / "four-language"
SERVICES = ("orders", "billing", "shipping", "portal")
OVERVIEW = "workspace-overview"
TEAM_MAP_BEGIN = "<!-- lemmi-ai-kit:begin team-map"
TEAM_MAP_END = "<!-- lemmi-ai-kit:end team-map -->"
OVERVIEW_BEGIN = "<!-- lemmi-ai-kit:begin workspace-overview"
OVERVIEW_END = "<!-- lemmi-ai-kit:end workspace-overview -->"
PARENT_LOCATION = "Spec location: the workspace folder, `.specs/`"
SPECS_LOCATION = "Spec location: the specs repository `specs`, `specs/.specs/`"
HEADER_ROW = (
    "| Service | Owner | Language | Rules file | Test command | Produces | Consumes |"
)
# The fields no declared source holds, listed for every service on every run.
ALWAYS_LISTED = ("Owner", "Consumes", "event contracts", "shared-library contracts")
INTERFACE_UNNAMED = "name none, version none"


# --- the copy, the layouts and the runs ------------------------------------------------------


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


def specs_layout(ws: Path) -> Path:
    """A child repository `specs`, the workspace folder no repository; returns `specs`."""
    specs = ws / "specs"
    specs.mkdir()
    git_init(specs)
    return specs


def git_exit(folder: Path, *args: str) -> int:
    done = subprocess.run(
        ["git", "-C", str(folder), *args], capture_output=True, text=True, check=False
    )
    return done.returncode


@dataclass(frozen=True)
class Run:
    code: int
    out: str

    @property
    def lines(self) -> list[str]:
        return self.out.splitlines()


def si(capsys: pytest.CaptureFixture[str], ws: Path | str, *flags: str) -> Run:
    """`service-index --workspace <ws> [flags]`, in-process."""
    code = main(["service-index", "--workspace", str(ws), *flags])
    return Run(code, capsys.readouterr().out)


def written(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def rows_of(text: str) -> dict[str, spec_tables.TeamMapRow]:
    """The team-map rows of `text`, a written AGENTS.md or a printed proposal, by service."""
    document = spec_tables.parse_document(Path("AGENTS.md"), text)
    (block,) = workspace.blocks_in(document, workspace.TEAM_MAP)
    rows = spec_tables.read_team_map(document.path, block.body, block.begin_line)
    return {row.service: row for row in rows}


def block_lines(text: str, block: str) -> list[str]:
    """The lines of the one `block` block of `text`, its markers included."""
    document = spec_tables.parse_document(Path("AGENTS.md"), text)
    (found,) = workspace.blocks_in(document, block)
    return [line.text for line in document.lines[found.begin_line - 1 : found.end_line]]


def outside_blocks(text: str) -> list[str]:
    """`text` with the team-map and overview blocks cut out: the bytes the team owns."""
    kept: list[str] = []
    rest = text
    for begin, end in ((TEAM_MAP_BEGIN, TEAM_MAP_END), (OVERVIEW_BEGIN, OVERVIEW_END)):
        before, found, after = rest.partition(begin)
        assert found, f"no {begin} in the text"
        kept.append(before)
        _, closed, rest = after.partition(end)
        assert closed, f"no {end} in the text"
    kept.append(rest)
    return kept


def line_of(path: Path, needle: str) -> int:
    """The number of the one line of `path` that holds `needle`."""
    numbers = [
        number
        for number, line in enumerate(written(path).splitlines(), start=1)
        if needle in line
    ]
    assert len(numbers) == 1, f"{needle!r} in {path.name}: lines {numbers}"
    return numbers[0]


def edit(path: Path, old: str, new: str) -> None:
    """Replace the one `old` of `path` with `new`."""
    text = written(path)
    assert text.count(old) == 1, (
        f"{old!r} occurs {text.count(old)} times in {path.name}"
    )
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8", newline="\n")


def snapshot(folder: Path, skip: Path | None = None) -> dict[str, str]:
    """Every file under `folder` (`.git/` included) by path and SHA-256, `skip` left out."""
    found: dict[str, str] = {}
    for path in sorted(folder.rglob("*")):
        if skip is not None and (path == skip or skip in path.parents):
            continue
        if path.is_file():
            relative = path.relative_to(folder).as_posix()
            found[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert found, f"the snapshot of {folder} holds no file"
    return found


def set_cell(path: Path, service: str, column: str, value: str) -> None:
    """Write `value` into one cell of the written team map, the way a team edits it."""
    lines = written(path).splitlines()
    position = spec_tables.TEAM_MAP_COLUMNS.index(column)
    for index, line in enumerate(lines):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == len(spec_tables.TEAM_MAP_COLUMNS) and cells[0] == service:
            cells[position] = value
            lines[index] = "| " + " | ".join(cells) + " |"
            break
    else:
        raise AssertionError(f"no {service} row in {path}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# --- function-level helpers ------------------------------------------------------------------


def indexed(
    ws: Path, tracked: Path | None = None
) -> dict[str, service_index.RepositoryIndex]:
    return {
        index.repository.name: index
        for index in service_index.index_workspace(ws, tracked)
    }


def one_repository(
    tmp_path: Path, files: Mapping[str, str | bytes], name: str = "repo"
) -> service_index.RepositoryIndex:
    """Index one initialised repository holding only `files`."""
    ws = tmp_path / "ws"
    repository = ws / name
    repository.mkdir(parents=True)
    git_init(repository)
    for relative, content in files.items():
        write(repository / relative, content)
    (index,) = service_index.index_workspace(ws)
    return index


def found(
    index: service_index.RepositoryIndex, column: str
) -> list[service_index.Found]:
    return [value for value in index.found if value.column == column]


def listed(index: service_index.RepositoryIndex) -> list[str]:
    """The index's listed entries as `<repo-relative path>[:<line>]: <what>`."""
    root = index.repository.path
    return [
        f"{spec_tables.shown(item.path, root)}{'' if item.line is None else f':{item.line}'}: {item.what}"
        for item in index.listed
    ]


def unread_paths(index: service_index.RepositoryIndex) -> list[str]:
    return [
        spec_tables.shown(problem.path, index.repository.path)
        for problem in index.unread
    ]


def fields_to_fill(index: service_index.RepositoryIndex) -> tuple[str, ...]:
    (row,) = service_index.merge((), (index,)).rows
    return service_index.to_fill(row)


def rows_from_block(lines: Sequence[str]) -> tuple[spec_tables.TeamMapRow, ...]:
    """The team-map rows of a block given as lines, as a later run reads them back."""
    document = spec_tables.parse_document(Path("AGENTS.md"), "\n".join(lines) + "\n")
    (block,) = workspace.blocks_in(document, workspace.TEAM_MAP)
    return spec_tables.read_team_map(document.path, block.body, block.begin_line)


def merged_cells(
    merge: service_index.Merge,
) -> dict[str, Mapping[str, str]]:
    return {row.service: row.cells for row in merge.rows}


# --- C-403: the tracked location -------------------------------------------------------------


def test_the_parent_layout_writes_both_blocks_into_the_workspace_agents_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-408"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    # Guard: the layout ignores the children and keeps `.specs/`, as workspace mode sets it up.
    assert git_exit(ws, "check-ignore", "-q", ".specs/probe") == 1
    assert git_exit(ws, "check-ignore", "-q", "orders/AGENTS.md") == 0
    assert not (ws / "AGENTS.md").exists()
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    lines = written(ws / "AGENTS.md").splitlines()
    begin = next(at for at, line in enumerate(lines) if line.startswith(TEAM_MAP_BEGIN))
    end = lines.index(TEAM_MAP_END)
    assert PARENT_LOCATION in lines[begin:end]
    overview = next(
        at for at, line in enumerate(lines) if line.startswith(OVERVIEW_BEGIN)
    )
    assert overview > end
    assert all(not line.strip() for line in lines[end + 1 : overview]), lines


def test_the_specs_layout_writes_both_blocks_into_the_specs_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-409"""
    ws = copy_four_language(tmp_path)
    specs = specs_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(specs), "--write")
    assert run.code == 0, run.out
    text = written(specs / "AGENTS.md")
    assert SPECS_LOCATION in text.splitlines()
    assert block_lines(text, OVERVIEW)
    assert not (ws / "AGENTS.md").exists()
    rows = rows_of(text)
    assert sorted(rows) == sorted(SERVICES)
    assert "specs" not in rows


def _baseline(tmp_path: Path, layout: str) -> tuple[Path, list[str]]:
    """TC-408's or TC-409's workspace and the flags that write there."""
    ws = copy_four_language(tmp_path)
    if layout == "parent":
        return ws, ["--tracked-location", str(parent_layout(ws)), "--write"]
    return ws, ["--tracked-location", str(specs_layout(ws)), "--write"]


def _unusable(tmp_path: Path, row: str) -> tuple[Path, list[str], str]:
    """Row `row` of TC-410: the workspace, its flags, and the baseline it differs from."""
    ws = copy_four_language(tmp_path)
    if row == "a":  # the workspace folder is no repository
        return ws, ["--tracked-location", str(ws), "--write"], "parent"
    if row == "b":  # specs/ a plain folder inside the parent-layout repository
        parent_layout(ws)
        (ws / "specs").mkdir()
        return ws, ["--tracked-location", str(ws / "specs"), "--write"], "specs"
    if row == "c":  # specs/sub/ its own repository: deeper than a child
        (ws / "specs" / "sub").mkdir(parents=True)
        git_init(ws / "specs" / "sub")
        return ws, ["--tracked-location", str(ws / "specs" / "sub"), "--write"], "specs"
    if row == "d":  # a repository outside the workspace
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        git_init(elsewhere)
        return ws, ["--tracked-location", str(elsewhere), "--write"], "specs"
    if row == "e":  # no .gitignore, .specs/ in .git/info/exclude
        git_init(ws)
        exclude = ws / ".git" / "info" / "exclude"
        exclude.parent.mkdir(exist_ok=True)
        with exclude.open("a", encoding="utf-8") as handle:
            handle.write(".specs/\n")
        return ws, ["--tracked-location", str(ws), "--write"], "parent"
    if row == "f":  # the .gitignore drops !/.specs/
        git_init(ws)
        (ws / ".gitignore").write_text("/*/\n!/.ai/\n", encoding="utf-8")
        return ws, ["--tracked-location", str(ws), "--write"], "parent"
    if row == "g":  # a relative --tracked-location
        specs_layout(ws)
        return ws, ["--tracked-location", "specs", "--write"], "specs"
    if row == "h":  # a relative --workspace
        parent_layout(ws)
        return ws, ["--tracked-location", str(ws), "--write"], "parent"
    assert row == "i"  # no --tracked-location and no team map anywhere
    parent_layout(ws)
    return ws, ["--write"], "parent"


@pytest.mark.parametrize("row", list("abcdefghi"))
def test_an_unusable_tracked_location_exits_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """multi-service-specs#TC-410"""
    plant = tmp_path / "plant"
    ws, flags, layout = _unusable(plant, row)
    # Guard: the baseline's own flags write, so exit 2 is the changed condition's.
    base_ws, base_flags = _baseline(tmp_path / "baseline", layout)
    assert si(capsys, base_ws, *base_flags).code == 0
    if row in "ef":
        assert git_exit(ws, "check-ignore", "-q", ".specs/probe") == 0
    before = snapshot(plant)
    workspace_argument = "four-language" if row == "h" else str(ws)
    run = si(capsys, workspace_argument, *flags)
    assert run.code == 2, run.out
    assert snapshot(plant) == before
    if row in "ef":
        stop = next(line for line in run.lines if "could not measure" in line)
        assert "ignores .specs/," in stop, stop
    if row in "gh":
        # multi-service-specs#TF-1: the stop is the relative path's own, not a later one.
        given = (
            "--tracked-location specs" if row == "g" else "--workspace four-language"
        )
        assert any(f"{given} is a relative path" in line for line in run.lines), run.out


def test_a_recorded_location_is_used_and_a_different_one_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-411"""
    # (a) the specs layout after its write: no flag needed, the blocks are rewritten there.
    ws = copy_four_language(tmp_path / "a")
    specs = specs_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(specs), "--write").code == 0
    stray = "- a line the team added inside the overview"
    edit(specs / "AGENTS.md", OVERVIEW_END, f"{stray}\n{OVERVIEW_END}")
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert stray not in written(specs / "AGENTS.md")
    assert SPECS_LOCATION in written(specs / "AGENTS.md").splitlines()
    assert not (ws / "AGENTS.md").exists()
    # (b) the parent layout's map, then a specs repository named instead: both are named.
    ws = copy_four_language(tmp_path / "b")
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    specs_layout(ws)
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(ws / "specs"), "--write")
    assert run.code == 2, run.out
    stop = next(line for line in run.lines if "could not measure" in line)
    assert "the workspace folder" in stop and "specs" in stop, stop
    assert snapshot(ws) == before


# --- C-405: one row per service repository ---------------------------------------------------


def test_one_row_per_service_in_the_seven_columns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-415"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert all((ws / service / ".git").is_dir() for service in SERVICES)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    text = written(ws / "AGENTS.md")
    assert HEADER_ROW in text.splitlines()
    rows = rows_of(text)
    assert sorted(rows) == sorted(SERVICES)
    for row in rows.values():
        assert (row.owner, row.consumes) == ("-", ()), row.text
    for service in SERVICES:
        for field in ("Owner", "Consumes"):
            assert f"{service}: fill {field} (owner -)" in run.lines
    assert any(
        line.startswith(f"--- service-index: {len(SERVICES)} repositories")
        for line in run.lines
    ), run.out


def test_only_a_child_repository_gets_a_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-416"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    write(ws / "notes" / "pyproject.toml", '[project]\nname = "notes"\n')
    (ws / "ledger").mkdir()
    git_init(ws / "ledger")
    git_init(ws / "vault")
    write(ws / "vault" / "docs" / "AGENTS.md", "# AGENTS.md\n")
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    rows = rows_of(run.out)
    assert "notes" not in rows
    ledger = rows["ledger"]
    assert (
        ledger.owner,
        ledger.language,
        ledger.rules_file,
        ledger.test_command,
        ledger.produces,
        ledger.consumes,
    ) == ("-", "-", "-", "-", (), ())
    for field in spec_tables.TEAM_MAP_COLUMNS[1:]:
        assert f"ledger: fill {field} (owner -)" in run.lines
    assert rows["vault"].rules_file == "-"
    assert "vault: fill Rules file (owner -)" in run.lines


@pytest.mark.parametrize("row", ["a", "b", "c"])
def test_a_workspace_with_no_service_repository_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """multi-service-specs#TC-417"""
    ws = tmp_path / "ws"
    ws.mkdir()
    if row == "a":  # empty
        tracked = parent_layout(ws)
    elif row == "b":  # plain folders only
        shutil.copytree(FOUR_LANGUAGE, ws, dirs_exist_ok=True)
        tracked = parent_layout(ws)
    else:  # only the specs repository
        tracked = specs_layout(ws)
    before = snapshot(tmp_path)
    run = si(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert run.code == 2, run.out
    # Guard: the tracked location is usable, so the one cause is the missing service.
    stop = next(line for line in run.lines if "could not measure" in line)
    assert "no service repository" in stop, stop
    assert not (tracked / "AGENTS.md").exists()
    assert snapshot(tmp_path) == before


def test_the_scan_surface_names_each_repository_and_the_fields_to_fill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-418"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    # The fixture's scan-surface triples: folders walked, file names matched, files read.
    triples = {
        "orders": (1, 4, 3),
        "billing": (4, 4, 3),
        "shipping": (2, 4, 3),
        "portal": (1, 5, 3),
    }
    for service, (folders, matched, read) in triples.items():
        expected = (
            f"--- service-index {service}: walked {folders} folders, matched {matched} "
            f"file names, read {read} files ---"
        )
        assert expected in run.lines, run.out
    totals = [line for line in run.lines if line.startswith("--- service-index: ")]
    assert len(totals) == 1 and f"{len(SERVICES)} repositories" in totals[0], totals
    assert "orders: fill Owner (owner -)" in run.lines


# --- C-406: the Language reader --------------------------------------------------------------


@pytest.mark.parametrize(
    ("files", "language"),
    [
        ({"pyproject.toml": "[project]\n"}, "Python"),
        ({"setup.cfg": "[metadata]\n"}, "Python"),
        ({"requirements-dev.txt": "pytest\n"}, "Python"),
        ({"src/Billing/Billing.csproj": "<Project />\n"}, "C#"),
        ({"Billing.sln": "\n"}, "C#"),
        ({"go.mod": "module example.test/x\n"}, "Go"),
        ({"package.json": "{}\n", "tsconfig.json": "{}\n"}, "TypeScript"),
        ({"package.json": '{"devDependencies": {"typescript": "5"}}\n'}, "TypeScript"),
        ({"package.json": "{}\n"}, "JavaScript"),
        ({"README.md": "# x\n"}, "-"),
        ({"package.json": '{"dependencies": {"typescript": "5"}}\n'}, "TypeScript"),
    ],
    ids=list("abcdefghijk"),
)
def test_the_language_comes_from_declared_build_files_only(
    tmp_path: Path, files: dict[str, str], language: str
) -> None:
    """multi-service-specs#TC-419"""
    index = one_repository(tmp_path, files)
    assert index.cell("Language") == language
    if language == "-":
        assert "Language" in fields_to_fill(index)
    else:
        assert "Language" not in fields_to_fill(index)


def test_the_first_hit_follows_the_source_order_then_depth_then_path(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-420"""
    # (a) three sources at one root: the source order decides, never the walk's order.
    index = one_repository(
        tmp_path / "a",
        {
            "package.json": "{}\n",
            "tsconfig.json": "{}\n",
            "pyproject.toml": "[project]\n",
        },
    )
    assert index.cell("Language") == "Python"
    # Within one source: the shallowest path, then the path's byte order.
    index = one_repository(
        tmp_path / "depth",
        {"svc/x/pyproject.toml": "[project]\n", "api/pyproject.toml": "[project]\n"},
    )
    (language,) = found(index, "Language")
    assert (
        spec_tables.shown(language.path, index.repository.path) == "api/pyproject.toml"
    )
    index = one_repository(
        tmp_path / "order",
        {"b/go.mod": "module b\n", "a/go.mod": "module a\n"},
    )
    (language,) = found(index, "Language")
    assert spec_tables.shown(language.path, index.repository.path) == "a/go.mod"
    # (b) an unparseable package.json is could not read, and no other hit names a language.
    index = one_repository(
        tmp_path / "b", {"package.json": "{not json\n", "tsconfig.json": "{}\n"}
    )
    assert unread_paths(index) == ["package.json"]
    assert index.cell("Language") == "-"
    assert "Language" in fields_to_fill(index)


# --- C-407: the Test command reader ----------------------------------------------------------

PACKAGE_WITH_TEST = '{\n  "scripts": {\n    "test": "vitest run"\n  }\n}\n'


@pytest.mark.parametrize(
    ("files", "command"),
    [
        ({"AGENTS.md": "# x\n\nTest command: uv run pytest\n"}, "`uv run pytest`"),
        ({"README.md": "# x\n\nTest command: dotnet test\n"}, "`dotnet test`"),
        (
            {"package.json": PACKAGE_WITH_TEST, "package-lock.json": "{}\n"},
            "`npm test`",
        ),
        (
            {"package.json": PACKAGE_WITH_TEST, "pnpm-lock.yaml": "x: 1\n"},
            "`pnpm test`",
        ),
        ({"package.json": PACKAGE_WITH_TEST, "yarn.lock": "\n"}, "`yarn test`"),
        ({"Makefile": "test: build\n\tgo test ./...\n"}, "`make test`"),
        ({"Makefile": ".PHONY: test\n\nbuild:\n\tgo build\n"}, "-"),
        ({}, "-"),
        (
            {
                "tox.ini": "[testenv]\ncommands = pytest\n",
                "noxfile.py": "def tests(session):\n    session.run('pytest')\n",
                ".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n      - run: |\n          pytest\n",
            },
            "-",
        ),
    ],
    ids=list("abcdefghi"),
)
def test_a_test_command_is_found_verbatim_or_as_the_tools_own_invocation(
    tmp_path: Path, files: dict[str, str], command: str
) -> None:
    """multi-service-specs#TC-421"""
    index = one_repository(tmp_path, files)
    assert index.cell("Test command") == command
    assert "vitest run" not in index.cell("Test command")
    if command == "-":
        assert "Test command" in fields_to_fill(index)
        assert not any("pytest" in value.value for value in index.found)


def test_the_test_command_reader_edge_cases(tmp_path: Path) -> None:
    """multi-service-specs#TC-422"""
    # (a) scripts.test with no lock file, (b) with two: listed for the team, never written.
    for name, locks in (
        ("a", {}),
        ("b", {"package-lock.json": "{}\n", "yarn.lock": "\n"}),
    ):
        index = one_repository(
            tmp_path / name, {"package.json": PACKAGE_WITH_TEST, **locks}
        )
        assert index.cell("Test command") == "-"
        line = line_of(index.repository.path / "package.json", '"test"')
        assert any(
            entry.startswith(f"package.json:{line}: ") for entry in listed(index)
        )
    # (c) AGENTS.md, the first file read, wins over README.md.
    index = one_repository(
        tmp_path / "c",
        {
            "AGENTS.md": "Test command: uv run pytest\n",
            "README.md": "Test command: make check\n",
        },
    )
    assert index.cell("Test command") == "`uv run pytest`"
    # (d) in a fence, in a bullet, in backticks: the marker, backticks and fence are ignored.
    for name, text in (
        ("fence", "# x\n\n```text\nTest command: uv run pytest\n```\n"),
        ("bullet", "# x\n\n- Test command: uv run pytest\n"),
        ("backticks", "# x\n\nTest command: `uv run pytest`\n"),
    ):
        index = one_repository(tmp_path / name, {"AGENTS.md": text})
        assert index.cell("Test command") == "`uv run pytest`", name
    # (e) a pipe or a backtick would break the cell: listed, never written.
    for name, command in (("pipe", "pytest | tee log"), ("tick", "run a`b")):
        index = one_repository(
            tmp_path / name, {"AGENTS.md": f"Test command: {command}\n"}
        )
        assert index.cell("Test command") == "-", name
        assert listed(index) == [
            f"AGENTS.md:1: Test command {command}, not written: a | or a backtick would break the table cell"
        ]


# --- C-408: one case per language ------------------------------------------------------------


def _row_and_sources(
    tmp_path: Path, service: str
) -> tuple[Mapping[str, str], service_index.RepositoryIndex]:
    ws = copy_four_language(tmp_path)
    indexes = indexed(ws)
    cells = merged_cells(service_index.merge((), tuple(indexes.values())))
    return cells[service], indexes[service]


def _source(index: service_index.RepositoryIndex, column: str) -> str:
    (value,) = found(index, column)
    return spec_tables.shown(value.path, index.repository.path.parent)


def test_the_python_repository(tmp_path: Path) -> None:
    """multi-service-specs#TC-423"""
    row, index = _row_and_sources(tmp_path, "orders")
    assert (
        row["Language"],
        row["Rules file"],
        row["Test command"],
        row["Produces"],
    ) == (
        "Python",
        "orders/AGENTS.md",
        "`uv run pytest`",
        "orders-api@v1",
    )
    assert _source(index, "Test command") == "orders/AGENTS.md"
    assert _source(index, "Produces") == "orders/openapi.yaml"


def test_the_csharp_repository(tmp_path: Path) -> None:
    """multi-service-specs#TC-424"""
    row, index = _row_and_sources(tmp_path, "billing")
    assert (
        row["Language"],
        row["Rules file"],
        row["Test command"],
        row["Produces"],
    ) == (
        "C#",
        "billing/AGENTS.md",
        "`dotnet test`",
        "BillingApi@v1",
    )
    assert _source(index, "Test command") == "billing/README.md"
    assert _source(index, "Produces") == "billing/proto/billing.proto"


def test_the_go_repository(tmp_path: Path) -> None:
    """multi-service-specs#TC-425"""
    row, index = _row_and_sources(tmp_path, "shipping")
    assert (
        row["Language"],
        row["Rules file"],
        row["Test command"],
        row["Produces"],
    ) == (
        "Go",
        "shipping/AGENTS.md",
        "`make test`",
        "ShippingApi@v2",
    )
    assert _source(index, "Test command") == "shipping/Makefile"


def test_the_typescript_repository(tmp_path: Path) -> None:
    """multi-service-specs#TC-426"""
    row, index = _row_and_sources(tmp_path, "portal")
    assert (
        row["Language"],
        row["Rules file"],
        row["Test command"],
        row["Produces"],
    ) == (
        "TypeScript",
        "portal/AGENTS.md",
        "`npm test`",
        "portal-api@v3",
    )
    assert _source(index, "Test command") == "portal/package.json"


# --- C-409: GraphQL schemas and route tables are listed, never written -----------------------


def test_a_graphql_root_type_is_listed_by_name_with_no_version(tmp_path: Path) -> None:
    """multi-service-specs#TC-427"""
    ws = copy_four_language(tmp_path / "fl")
    orders = indexed(ws)["orders"]
    query = line_of(ws / "orders" / "schema.graphql", "type Query")
    assert f"schema.graphql:{query}: name Query, version none" in listed(orders)
    assert orders.cell("Produces") == "orders-api@v1"
    mutation = one_repository(
        tmp_path / "gql", {"schema.gql": "type Mutation {\n  pay: Boolean\n}\n"}
    )
    assert listed(mutation) == ["schema.gql:1: name Mutation, version none"]
    subscription = one_repository(
        tmp_path / "sub",
        {"schema.graphql": "type Subscription {\n  paid: Boolean\n}\n"},
    )
    assert listed(subscription) == ["schema.graphql:1: name Subscription, version none"]


def _route_listing(index: service_index.RepositoryIndex, document: str) -> None:
    path = index.repository.path / document
    heading = line_of(path, "## Routes")
    last = len(written(path).splitlines())
    entries = [entry for entry in listed(index) if entry.startswith(f"{document}:")]
    assert len(entries) == 1, listed(index)
    where, _, what = entries[0].partition(": ")
    assert what == INTERFACE_UNNAMED
    assert heading <= int(where.split(":")[1]) <= last
    assert all(value.path.name != document for value in found(index, "Produces"))


def test_a_route_table_in_a_readme_is_listed(tmp_path: Path) -> None:
    """multi-service-specs#TC-428"""
    billing = indexed(copy_four_language(tmp_path))["billing"]
    _route_listing(billing, "README.md")
    assert billing.cell("Produces") == "BillingApi@v1"


def test_a_route_table_in_agents_md_is_listed(tmp_path: Path) -> None:
    """multi-service-specs#TC-429"""
    shipping = indexed(copy_four_language(tmp_path))["shipping"]
    _route_listing(shipping, "AGENTS.md")
    assert shipping.cell("Produces") == "ShippingApi@v2"


def test_near_misses_of_graphql_and_route_tables_are_not_listed(tmp_path: Path) -> None:
    """multi-service-specs#TC-430: the positives are TC-427 to TC-429."""
    table = "| Method | Path |\n|---|---|\n| GET | /x |\n"
    for name, files in (
        ("a", {"schema.graphql": "type Order {\n  id: ID!\n}\n"}),
        ("b", {"README.md": f"# x\n\n## Endpoints\n\n{table}"}),
        (
            "c",
            {
                "AGENTS.md": "# x\n\n## Routes\n\n| Method | Verb |\n|---|---|\n| GET | x |\n"
            },
        ),
    ):
        index = one_repository(tmp_path / name, files)
        assert listed(index) == [], name
        assert index.cell("Produces") == "-", name


# A route table below a code block; the block's closing fence is `{closing}`, or nothing.
ROUTES_BELOW_A_BLOCK = (
    "# x\n\n```bash\nmake run\n{closing}\n## Routes\n\n"
    "| Method | Path |\n|---|---|\n| GET | /orders |\n"
)


@pytest.mark.parametrize("document", ["README.md", "AGENTS.md"])
def test_a_code_block_that_is_never_closed_makes_a_markdown_source_unread(
    tmp_path: Path, document: str
) -> None:
    """multi-service-specs#C-412

    A block with no closing fence above a route table hides the table, and its interface would
    go unlisted without a word. So the file is a source the indexer could not read, named at
    the block's opening fence. Control: with the block closed, the table is listed.
    """
    closed = one_repository(
        tmp_path / "closed", {document: ROUTES_BELOW_A_BLOCK.format(closing="```\n")}
    )
    assert listed(closed) == [f"{document}:9: {INTERFACE_UNNAMED}"]
    assert unread_paths(closed) == []
    left_open = one_repository(
        tmp_path / "open", {document: ROUTES_BELOW_A_BLOCK.format(closing="")}
    )
    assert [(problem.path.name, problem.line) for problem in left_open.unread] == [
        (document, 3)
    ]
    assert listed(left_open) == []


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    [
        (
            "schema.graphql",
            '"""\nAn example query:\n```graphql\nquery { orders }\n"""\n'
            "type Query {\n  orders: [ID]\n}\n",
            ["schema.graphql:6: name Query, version none"],
        ),
        (
            "openapi.yaml",
            "openapi: 3.0.3\ninfo:\n  title: orders-api\n  version: v1\n"
            "x-example: |\n  ```json\n  {}\npaths: {}\n",
            [],
        ),
    ],
    ids=["graphql", "openapi"],
)
def test_a_source_that_is_not_markdown_is_not_held_to_code_blocks(
    tmp_path: Path, name: str, text: str, expected: list[str]
) -> None:
    """multi-service-specs#C-412

    The control of the case above. A fence line means nothing in a GraphQL schema or an
    OpenAPI file, so one with no partner hides nothing there: the file is read, and its
    interface is listed or written as it is without that line.
    """
    fences = [line for line in text.splitlines() if line.lstrip().startswith("```")]
    assert len(fences) == 1, fences
    index = one_repository(tmp_path, {name: text})
    assert unread_paths(index) == []
    assert listed(index) == expected
    if not expected:
        assert index.cell("Produces") == "orders-api@v1"


# --- C-410: an interface name is written only when it fits -----------------------------------


def _openapi(title: str | None, version: str | None) -> str:
    info = "".join(
        f"  {key}: {value}\n"
        for key, value in (("title", title), ("version", version))
        if value is not None
    )
    return f"openapi: 3.0.3\ninfo:\n{info}paths:\n  /x:\n    get: {{}}\n"


@pytest.mark.parametrize(
    ("title", "version", "listing"),
    [
        ("billing-api", "v1", None),
        ("Billing API", "v1", "name Billing API, version v1"),
        ("billing.api", "v1", "name billing.api, version v1"),
        ("2billing", "v1", "name 2billing, version v1"),
        ("billing-api", None, "name billing-api, version none"),
        ("billing\u00e1-api", "v1", "name billing\u00e1-api, version v1"),
    ],
    ids=list("abcdeh"),
)
def test_an_openapi_name_is_written_only_when_it_fits_the_id_grammar(
    tmp_path: Path, title: str, version: str | None, listing: str | None
) -> None:
    """multi-service-specs#TC-431"""
    index = one_repository(tmp_path, {"openapi.yaml": _openapi(title, version)})
    if listing is None:
        assert index.cell("Produces") == "billing-api@v1"
        assert listed(index) == []
        return
    assert index.cell("Produces") == "-"
    assert listed(index) == [f"openapi.yaml:2: {listing}"]


def test_a_proto_service_and_the_other_file_names_and_forms(tmp_path: Path) -> None:
    """multi-service-specs#TC-431"""
    # (f) the Go repository's planted defect: a package with no vN segment.
    ws = copy_four_language(tmp_path / "fl")
    edit(
        ws / "shipping" / "api" / "shipping.proto",
        "package shipping.v2;",
        "package shipping;",
    )
    shipping = indexed(ws)["shipping"]
    service = line_of(ws / "shipping" / "api" / "shipping.proto", "service ShippingApi")
    routes = line_of(ws / "shipping" / "AGENTS.md", "| Method")
    assert sorted(listed(shipping)) == sorted(
        [
            f"api/shipping.proto:{service}: name ShippingApi, version none",
            f"AGENTS.md:{routes}: {INTERFACE_UNNAMED}",
        ]
    )
    assert shipping.cell("Produces") == "-"
    # (g) the service is the name and the vN segment its version; the package is never a name.
    proto = 'syntax = "proto3";\n\npackage billing.v1;\n\nservice BillingApi {\n}\n'
    index = one_repository(tmp_path / "g", {"proto/billing.proto": proto})
    assert index.cell("Produces") == "BillingApi@v1"
    assert not any("billing@" in value.value for value in index.found)
    assert listed(index) == []
    # (i) to (k): swagger.*, *.openapi.* and the JSON form.
    info = {"title": "billing-api", "version": "v1"}
    for name, files in (
        (
            "i",
            {
                "swagger.yaml": 'swagger: "2.0"\ninfo:\n  title: billing-api\n  version: v1\n'
            },
        ),
        ("j", {"billing.openapi.yaml": _openapi("billing-api", "v1")}),
        (
            "k",
            {
                "openapi.json": json.dumps({"openapi": "3.0.3", "info": info}, indent=2)
                + "\n"
            },
        ),
    ):
        index = one_repository(tmp_path / name, files)
        assert index.cell("Produces") == "billing-api@v1", name
        assert listed(index) == [], name


def test_a_version_outside_the_grammar_is_listed_and_two_interfaces_share_a_cell(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-432 multi-service-specs#D-2"""
    # (a) a version of digits and dots is listed for the team to pin, never written.
    index = one_repository(
        tmp_path / "a", {"openapi.yaml": _openapi("billing-api", "1.0.0")}
    )
    assert index.cell("Produces") == "-"
    assert listed(index) == ["openapi.yaml:2: name billing-api, version 1.0.0"]
    # (b) a package segment v1beta1 is outside the grammar too: listed with the service name.
    proto = "package billing.v1beta1;\n\nservice BillingApi {\n}\n"
    index = one_repository(tmp_path / "b", {"billing.proto": proto})
    assert index.cell("Produces") == "-"
    (entry,) = listed(index)
    assert entry.startswith("billing.proto:3: name BillingApi, version "), entry
    # (c) two interfaces that both fit share one cell, separated by a comma and a space.
    proto = "package billing.v1;\n\nservice BillingApi {\n}\n"
    index = one_repository(
        tmp_path / "c",
        {"openapi.yaml": _openapi("billing-api", "v1"), "proto/billing.proto": proto},
    )
    assert index.cell("Produces") == "billing-api@v1, BillingApi@v1"


# --- C-411: values no declared source holds --------------------------------------------------


def _assert_always_listed(run: Run) -> None:
    for service in SERVICES:
        for field in ALWAYS_LISTED:
            assert f"{service}: fill {field} (owner -)" in run.lines, (service, field)


def test_a_value_no_source_holds_stays_empty_and_the_parent_claude_md_is_never_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-433"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    edit(ws / "billing" / "README.md", "Test command: dotnet test\n", "")
    write(
        ws / "CLAUDE.md",
        "billing is owned by team-billing-hand.\nbilling tests with dotnet test --from-parent.\n",
    )
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert rows_of(run.out)["billing"].test_command == "-"
    assert "billing: fill Test command (owner -)" in run.lines
    _assert_always_listed(run)
    assert "team-billing-hand" not in run.out
    assert "--from-parent" not in run.out
    # Guard: billing's README was read, since its route table is listed.
    routes = line_of(ws / "billing" / "README.md", "| Method")
    assert f"billing/README.md:{routes}: {INTERFACE_UNNAMED}" in run.lines


def test_an_owner_or_a_consumer_beside_the_test_command_is_never_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-434"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    edit(
        ws / "billing" / "README.md",
        "Test command: dotnet test\n",
        "Owner: team-x\nTest command: dotnet test\nConsumes: orders-api@v1\n",
    )
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    billing = rows_of(run.out)["billing"]
    assert (billing.owner, billing.consumes) == ("-", ())
    assert "billing: fill Owner (owner -)" in run.lines
    assert "billing: fill Consumes (owner -)" in run.lines
    # Guard: the Test command was read from the same file.
    assert billing.test_command == "`dotnet test`"


# --- C-412: a declared source that cannot be read --------------------------------------------


def _flow_style_billing(ws: Path) -> None:
    """TC-435's plant: billing's .proto gone, an OpenAPI file whose info is a flow mapping."""
    (ws / "billing" / "proto" / "billing.proto").unlink()
    write(
        ws / "billing" / "openapi.yaml",
        "openapi: 3.0.3\ninfo: {title: billing-api, version: v1}\npaths: {}\n",
    )


def _could_not_read(run: Run, relative: str) -> None:
    assert any(
        line.startswith(relative) and "could not measure" in line for line in run.lines
    ), run.out


def _other_rows_as_read(rows: Mapping[str, spec_tables.TeamMapRow]) -> None:
    expected = {
        "orders": ("Python", "`uv run pytest`", ("orders-api@v1",)),
        "shipping": ("Go", "`make test`", ("ShippingApi@v2",)),
        "portal": ("TypeScript", "`npm test`", ("portal-api@v3",)),
    }
    for service, (language, command, produces) in expected.items():
        row = rows[service]
        assert (row.language, row.test_command, row.produces) == (
            language,
            command,
            produces,
        )


def test_an_unreadable_interface_file_is_could_not_measure_and_its_values_are_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-435"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    _flow_style_billing(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 2, run.out
    rows = rows_of(run.out)
    assert rows["billing"].produces == ()
    _could_not_read(run, "billing/openapi.yaml")
    assert any(
        line.startswith("billing/openapi.yaml") and line.endswith(INTERFACE_UNNAMED)
        for line in run.lines
    ), run.out
    assert "billing: fill Produces (owner -)" in run.lines
    _assert_always_listed(run)
    assert rows["billing"].test_command == "`dotnet test`"
    _other_rows_as_read(rows)


def _unreadable_plant(ws: Path, row: str) -> None:
    openapi = ws / "orders" / "openapi.yaml"
    proto = ws / "billing" / "proto" / "billing.proto"
    if row == "a":
        edit(
            openapi,
            "  title: orders-api\n  version: v1\n",
            "  title: 'orders-api'\n  version: 'v1'\n",
        )
    elif row == "b":
        edit(
            openapi,
            "  title: orders-api\n  version: v1\n",
            '  title: "orders-api"\n  version: "v1"\n',
        )
    elif row == "c":
        text = written(openapi)
        openapi.write_text(
            text[: text.index("paths:")] + "paths: {}\n", encoding="utf-8"
        )
    elif row == "d":
        edit(openapi, "info:\n", "info: &meta\n")
    elif row == "e":
        edit(openapi, "  title: orders-api\n", "  title: >\n    orders-api\n")
    elif row == "f":
        openapi.unlink()
        write(
            ws / "orders" / "openapi.json",
            '{"openapi": "3.0.3", "info": {"title": "orders-api",\n',
        )
    elif row == "g":
        write(ws / "portal" / "package.json", '{"scripts": {"test": "vitest run"}\n')
    elif row == "h":
        edit(proto, "package billing.v1;", "package ;")
    else:
        assert row == "i"
        proto.write_bytes(proto.read_bytes().replace(b"BillingApi", b"Billing\xffApi"))


@pytest.mark.parametrize("row", list("abcdefghi"))
def test_the_bounded_readers_accept_their_forms_and_name_the_rest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """multi-service-specs#TC-436"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    _unreadable_plant(ws, row)
    run = si(capsys, ws, "--tracked-location", str(ws))
    rows = rows_of(run.out)
    if row in "abc":
        assert run.code == 0, run.out
        assert rows["orders"].produces == ("orders-api@v1",)
        return
    assert run.code == 2, run.out
    if row in "def":
        assert rows["orders"].produces == ()
        _could_not_read(
            run, "orders/openapi.json" if row == "f" else "orders/openapi.yaml"
        )
    elif row == "g":
        _could_not_read(run, "portal/package.json")
        assert rows["portal"].test_command == "-"
    else:
        _could_not_read(run, "billing/proto/billing.proto")
        assert rows["billing"].produces == ()


@pytest.mark.parametrize(
    "value",
    ["&name orders-api", "*name", "!!str orders-api", "{x: 1}", "[orders-api]", "|"],
)
@pytest.mark.parametrize("key", ["title", "version"])
def test_an_anchor_alias_tag_flow_or_block_value_on_title_or_version_is_unread(
    tmp_path: Path, key: str, value: str
) -> None:
    """multi-service-specs#TC-436: the forms the bounded reader does not read, on the two
    values it reads, each against a control that reads."""
    control = one_repository(
        tmp_path / "control", {"openapi.yaml": _openapi("orders-api", "v1")}
    )
    assert control.cell("Produces") == "orders-api@v1"
    text = _openapi("orders-api", "v1").replace(
        f"  {key}: {'orders-api' if key == 'title' else 'v1'}\n", f"  {key}: {value}\n"
    )
    assert text != _openapi("orders-api", "v1")
    index = one_repository(tmp_path / "plant", {"openapi.yaml": text})
    assert index.cell("Produces") == "-"
    assert unread_paths(index) == ["openapi.yaml"]
    line = 3 if key == "title" else 4
    assert listed(index) == [f"openapi.yaml:{line}: {INTERFACE_UNNAMED}"]


def test_write_writes_the_blocks_names_the_unread_source_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-437"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    _flow_style_billing(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 2, run.out
    text = written(ws / "AGENTS.md")
    assert rows_of(text)["billing"].produces == ()
    assert block_lines(text, OVERVIEW)
    _could_not_read(run, "billing/openapi.yaml")


# --- C-413: the overview ---------------------------------------------------------------------

BULLET_RE = re.compile(
    r"- \*\*(?P<service>[^*]+)\*\* \((?P<language>[^)]*)\): produces (?P<rest>.*)"
)
TAIL_RE = re.compile(r"(?P<what>.*?)\. Rules (?P<rules>.*); tests (?P<tests>.*)\.")


def untraced(
    overview: Sequence[str], rows: Mapping[str, spec_tables.TeamMapRow]
) -> list[str]:
    """Every fact of the overview's bullets that no team-map row holds: the tracer."""
    problems: list[str] = []
    for line in overview:
        if not line.startswith("- "):
            continue
        bullet = BULLET_RE.fullmatch(line)
        if bullet is None:
            problems.append(line)
            continue
        service = bullet["service"]
        row = rows.get(service)
        if row is None:
            problems.append(service)
            continue
        if bullet["language"] != row.language:
            problems.append(f"{service}: language")
        tail = TAIL_RE.fullmatch(bullet["rest"])
        if tail is None:
            problems.append(f"{service}: {bullet['rest']}")
            continue
        produced: list[str] = []
        consumers: list[str] = []
        if tail["what"] != "no interface":
            interfaces, _, consumed = tail["what"].partition(", consumed by ")
            produced = [value.strip() for value in interfaces.split(",")]
            if consumed != "no service":
                consumers = [value.strip() for value in consumed.split(",")]
        problems += [
            f"{service}: produces {value}"
            for value in produced
            if value not in row.produces
        ]
        names = {value.split("@")[0] for value in produced}
        for consumer in consumers:
            other = rows.get(consumer)
            if other is None or not any(
                value.split("@")[0] in names for value in other.consumes
            ):
                problems.append(f"{service}: consumed by {consumer}")
        if tail["rules"] != row.rules_file:
            problems.append(f"{service}: rules")
        if tail["tests"] != row.test_command:
            problems.append(f"{service}: tests")
    return problems


def _consumed_workspace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """TC-438's workspace: a first write, then two Consumes cells the team fills, rewritten."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    set_cell(ws / "AGENTS.md", "billing", "Consumes", "orders-api@v1")
    # A version billing does not declare: only a match by name makes shipping its consumer.
    set_cell(ws / "AGENTS.md", "shipping", "Consumes", "BillingApi@v2")
    assert any(row.consumes for row in rows_of(written(ws / "AGENTS.md")).values())
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    return ws


def test_the_overview_holds_one_traced_line_per_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-438"""
    ws = _consumed_workspace(tmp_path, capsys)
    text = written(ws / "AGENTS.md")
    rows = rows_of(text)
    overview = block_lines(text, OVERVIEW)[1:-1]
    assert overview[0] == "## Workspace overview"
    bullets = overview[1:]
    services: list[str] = []
    for line in bullets:
        bullet = BULLET_RE.fullmatch(line)
        assert bullet is not None, line
        services.append(bullet["service"])
    assert services == list(rows) and len(rows) == len(SERVICES)
    by_service = {line.split("**")[1]: line for line in bullets}
    assert "consumed by billing." in by_service["orders"], by_service["orders"]
    assert "consumed by shipping." in by_service["billing"], by_service["billing"]
    assert untraced(overview, rows) == []


def test_the_tracer_reports_a_fact_no_row_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-439"""
    ws = _consumed_workspace(tmp_path, capsys)
    text = written(ws / "AGENTS.md")
    overview = [
        *block_lines(text, OVERVIEW)[1:-1],
        "- **ghost** (Go): produces ghost-api@v1.",
    ]
    assert untraced(overview, rows_of(text)) == ["ghost"]


def test_a_rewrite_replaces_the_overview_and_keeps_every_byte_outside_the_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-440"""
    ws = _consumed_workspace(tmp_path, capsys)
    agents = ws / "AGENTS.md"
    added = "- **notes** (team): a line the team added."
    edit(agents, OVERVIEW_END, f"{added}\n{OVERVIEW_END}")
    paragraph = "\nThe team keeps its own notes here.\n"
    agents.write_text(written(agents) + paragraph, encoding="utf-8", newline="\n")
    before = outside_blocks(written(agents))
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    after = written(agents)
    assert added not in after
    assert outside_blocks(after) == before


# --- C-414: the merge ------------------------------------------------------------------------


def _block_with(rows: Sequence[str]) -> tuple[spec_tables.TeamMapRow, ...]:
    return rows_from_block(
        [
            service_index.TEAM_MAP_BEGIN,
            "## Team map",
            "",
            PARENT_LOCATION,
            "",
            HEADER_ROW,
            "|---|---|---|---|---|---|---|",
            *rows,
            service_index.TEAM_MAP_END,
        ]
    )


def test_the_merge_keeps_the_teams_values_and_fills_only_empty_cells(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-441"""
    ws = copy_four_language(tmp_path)
    first = tuple(indexed(ws).values())
    edit(ws / "orders" / "openapi.yaml", "version: v1", "version: v2")
    bumped = tuple(indexed(ws).values())
    orders = "| orders | {owner} | Python | orders/AGENTS.md | `uv run pytest` | {produces} | - |"
    shipping = (
        "| shipping | - | Go | shipping/AGENTS.md | {command} | ShippingApi@v2 | - |"
    )
    # T1: an empty cell takes the declared value.
    merge = service_index.merge(
        _block_with([orders.format(owner="-", produces="-")]), first
    )
    assert merged_cells(merge)["orders"]["Produces"] == "orders-api@v1"
    assert merge.differences == ()
    # T2: a value from an earlier run stays when the declaration moves; the move is reported.
    merge = service_index.merge(
        _block_with([orders.format(owner="-", produces="orders-api@v1")]), bumped
    )
    assert merged_cells(merge)["orders"]["Produces"] == "orders-api@v1"
    (difference,) = merge.differences
    assert (
        difference.service,
        difference.column,
        difference.kept,
        difference.read,
    ) == (
        "orders",
        "Produces",
        "orders-api@v1",
        "orders-api@v2",
    )
    # T3: the team clears the cell, and the next run fills it with the declared value.
    merge = service_index.merge(
        _block_with([orders.format(owner="-", produces="-")]), bumped
    )
    assert merged_cells(merge)["orders"]["Produces"] == "orders-api@v2"
    # T4: a test command the team wrote stays against the declared one, and is reported.
    merge = service_index.merge(
        _block_with([shipping.format(command="`make check`")]), first
    )
    assert merged_cells(merge)["shipping"]["Test command"] == "`make check`"
    (difference,) = merge.differences
    assert (difference.service, difference.column) == ("shipping", "Test command")
    assert (difference.kept, difference.read) == ("`make check`", "`make test`")
    # T5: an owner the team wrote is kept: no reader writes Owner.
    merge = service_index.merge(
        _block_with([orders.format(owner="team-orders", produces="-")]), first
    )
    assert merged_cells(merge)["orders"]["Owner"] == "team-orders"


def test_the_merge_adds_a_new_row_and_keeps_a_row_whose_folder_is_gone(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-442"""
    ws = copy_four_language(tmp_path)
    location = PARENT_LOCATION
    first = service_index.merge((), tuple(indexed(ws).values()))
    block = service_index.team_map_block(first.rows, location)
    write(ws / "ledger" / "AGENTS.md", "# AGENTS.md\n")
    write(ws / "ledger" / "pyproject.toml", '[project]\nname = "ledger"\n')
    git_init(ws / "ledger")
    _remove_tree(ws / "portal")
    second = service_index.merge(rows_from_block(block), tuple(indexed(ws).values()))
    services = [row.service for row in second.rows]
    assert "ledger" in services and "portal" in services
    assert second.without_folder == ("portal",)
    before = {row.service: row.text for row in first.rows}
    after = {row.service: row.text for row in second.rows}
    for service in ("orders", "billing", "shipping"):
        assert after[service] == before[service], service


# --- C-415: the drift check meets the rows the indexer wrote ---------------------------------


def test_the_drift_check_reports_a_new_service_until_the_index_runs_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-443"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    (ws / "ledger").mkdir()
    git_init(ws / "ledger")
    first = main(["spec-check", "--workspace", str(ws)])
    out = capsys.readouterr().out
    assert first == 1, out
    findings = [
        line for line in out.splitlines() if " MAJOR " in line or " BLOCKER " in line
    ]
    assert len(findings) == 1 and "repo-unmapped: ledger" in findings[0], out
    assert "0 blocker(s), 1 major(s)" in out
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    text = written(ws / "AGENTS.md")
    assert "ledger" in rows_of(text)
    assert any(line.startswith("- **ledger**") for line in block_lines(text, OVERVIEW))
    second = main(["spec-check", "--workspace", str(ws)])
    out = capsys.readouterr().out
    assert second == 0, out
    assert "0 blocker(s), 0 major(s)" in out


def test_a_row_whose_folder_is_gone_is_kept_and_listed_with_exit_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-444"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    _remove_tree(ws / "portal")
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert "portal" in rows_of(written(ws / "AGENTS.md"))
    assert any("row-without-folder" in line and "portal" in line for line in run.lines)


# --- C-416: what the run writes --------------------------------------------------------------


def test_without_write_nothing_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-445"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert snapshot(ws) == before
    assert not (ws / "AGENTS.md").exists()
    # Guard: the run did propose the team map.
    assert len(rows_of(run.out)) == len(SERVICES)


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_write_changes_only_the_tracked_agents_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """multi-service-specs#TC-446"""
    ws = copy_four_language(tmp_path)
    tracked = parent_layout(ws) if layout == "parent" else specs_layout(ws)
    before = snapshot(ws, skip=tracked / ".git")
    run = si(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert run.code == 0, run.out
    after = snapshot(ws, skip=tracked / ".git")
    agents = (tracked / "AGENTS.md").relative_to(ws).as_posix()
    assert set(after) - set(before) == {agents}
    assert {path: digest for path, digest in after.items() if path != agents} == before
    assert len(rows_of(written(tracked / "AGENTS.md"))) == len(SERVICES)


# --- C-418: the walk -------------------------------------------------------------------------

SKIPPED = (
    ".hidden",
    "node_modules",
    "vendor",
    "bin",
    "obj",
    "dist",
    "build",
    "target",
    ".venv",
    "venv",
)


def test_the_walk_skips_dot_build_and_dependency_folders(tmp_path: Path) -> None:
    """multi-service-specs#TC-449"""
    ws = copy_four_language(tmp_path)
    for folder in SKIPPED:
        write(ws / "orders" / folder / "openapi.yaml", _openapi("skipped-api", "v9"))
    # Control: the same plant in a folder the walk reads is read.
    write(ws / "orders" / "api2" / "openapi.yaml", _openapi("control-api", "v9"))
    orders = indexed(ws)["orders"]
    assert "control-api@v9" in orders.cell("Produces")
    seen = [value.value for value in orders.found] + listed(orders)
    assert not any("skipped-api" in value for value in seen), seen


@pytest.mark.parametrize("row", ["a", "b", "c", "d"])
def test_links_are_not_followed_out_and_nothing_is_executed(
    tmp_path: Path, row: str
) -> None:
    """multi-service-specs#TC-450"""
    ws = copy_four_language(tmp_path)
    if row == "a":
        outside = tmp_path / "outside"
        write(outside / "openapi.yaml", _openapi("outside-api", "v9"))
        _link_to(ws / "orders" / "linked", outside)
        assert "outside-api" not in indexed(ws)["orders"].cell("Produces")
        # Control: the same folder copied in as a real folder is read.
        shutil.copytree(outside, ws / "orders" / "copied")
        assert "outside-api@v9" in indexed(ws)["orders"].cell("Produces")
    elif row == "b":
        _link_to(ws / "orders" / "shared", ws / "billing" / "proto")
        assert "BillingApi" not in indexed(ws)["orders"].cell("Produces")
    elif row == "c":
        try:
            (ws / "shipping" / "openapi.yaml").symlink_to(
                ws / "portal" / "openapi.yaml"
            )
        except OSError as error:
            pytest.skip(
                f"no symlinks here ({type(error).__name__}): counted, never a pass"
            )
        assert "portal-api@v3" in indexed(ws)["shipping"].cell("Produces")
    else:
        marker = tmp_path / "EXECUTED-MAKE"
        edit(
            ws / "shipping" / "Makefile",
            "\tgo test ./...",
            f"\ttouch {marker.as_posix()}",
        )
        npm = (tmp_path / "EXECUTED-NPM").as_posix()
        edit(
            ws / "portal" / "package.json",
            '"vitest run"',
            json.dumps(f"node -e \"require('fs').writeFileSync('{npm}','')\""),
        )
        indexes = indexed(ws)
        assert not list(tmp_path.glob("EXECUTED-*"))
        assert indexes["shipping"].cell("Test command") == "`make test`"
        assert indexes["portal"].cell("Test command") == "`npm test`"


def test_a_source_that_resolves_outside_is_never_opened_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-451"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    outside = tmp_path / "leak" / "openapi.yaml"
    write(outside, _openapi("leaked-api", "v1"))
    try:
        (ws / "billing" / "openapi.yaml").symlink_to(outside)
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 2, run.out
    assert any(
        line.startswith("billing/openapi.yaml") and "path-outside-workspace" in line
        for line in run.lines
    ), run.out
    assert "leaked-api" not in run.out


# --- C-419: what the run prints --------------------------------------------------------------


def test_the_run_prints_values_with_their_sources_and_nothing_else(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-452"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    edit(
        ws / "billing" / "README.md",
        "Test command: dotnet test\n",
        "Test command: dotnet test\ncanary-not-a-value-5150\n",
    )
    edit(
        ws / "orders" / "openapi.yaml",
        "  version: v1\n",
        "  version: v1\n  description: canary-description-5150\n",
    )
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert "canary-" not in run.out
    sources = (
        ("orders/AGENTS.md", "Test command:", "Test command `uv run pytest`"),
        ("billing/README.md", "Test command:", "Test command `dotnet test`"),
        ("portal/package.json", '"test"', "Test command `npm test`"),
        ("shipping/Makefile", "test:", "Test command `make test`"),
        ("orders/openapi.yaml", "info:", "Produces orders-api@v1"),
        ("billing/proto/billing.proto", "service BillingApi", "Produces BillingApi@v1"),
    )
    expected = [
        f"{relative}:{line_of(ws / relative, needle)}: {value}"
        for relative, needle, value in sources
    ]
    # A value found by a file's name prints its path and no line.
    expected += [
        "orders/pyproject.toml: Language Python",
        "orders/AGENTS.md: Rules file orders/AGENTS.md",
    ]
    for line in expected:
        assert line in run.lines, (line, run.out)
    assert str(tmp_path) not in run.out
    assert run.out.isascii()


@pytest.mark.parametrize(
    ("row", "command", "written_as"),
    [
        ("a", "make\x1ftest", None),
        ("b", "make test", "`make test`"),
        ("c", "make test ARGS=~fast", "`make test ARGS=~fast`"),
        ("d", "make\x7ftest", None),
        ("e", "make tes\u00e9", None),
        ("f", None, None),
    ],
)
def test_a_value_with_a_control_or_non_ascii_character_is_listed_never_written(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    row: str,
    command: str | None,
    written_as: str | None,
) -> None:
    """multi-service-specs#TC-453"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    if command is not None:
        edit(
            ws / "orders" / "AGENTS.md",
            "Test command: uv run pytest",
            f"Test command: {command}",
        )
        where = (
            f"orders/AGENTS.md:{line_of(ws / 'orders' / 'AGENTS.md', 'Test command:')}"
        )
        raw = command
    else:
        edit(
            ws / "orders" / "openapi.yaml",
            "title: orders-api",
            "title: orders\x1b[31m-api",
        )
        where = (
            f"orders/openapi.yaml:{line_of(ws / 'orders' / 'openapi.yaml', 'info:')}"
        )
        raw = "\x1b"
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    assert run.out.isascii()
    file = written(ws / "AGENTS.md")
    orders = rows_of(file)["orders"]
    if written_as is not None:
        assert orders.test_command == written_as
        return
    if row in "adf":
        assert f"{where}: unprintable value" in run.lines, run.out
        assert raw not in run.out and raw not in file
    else:
        assert any(line.startswith(f"{where}: Test command ") for line in run.lines), (
            run.out
        )
        assert raw not in file
    if row == "f":
        assert orders.produces == ()
    else:
        assert orders.test_command == "-"


# --- C-420: the size limit -------------------------------------------------------------------

SIZE_RE = re.compile(r"(?P<size>[0-9]+) bytes")


def _printed_size(run: Run) -> int:
    sizes = [match["size"] for line in run.lines if (match := SIZE_RE.search(line))]
    assert sizes, run.out
    return int(sizes[-1])


def test_the_size_is_printed_and_the_blocks_go_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-454"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert main(["scaffold", str(ws)]) == 0
    capsys.readouterr()
    agents = ws / "AGENTS.md"
    lines = written(agents).splitlines()
    commands = lines.index("## Commands")
    following = next(
        at for at in range(commands + 1, len(lines)) if lines[at].startswith("## ")
    )
    begin = "<!-- lemmi-ai-kit:begin commands (planted by the test) -->"
    planted = [
        *lines[:commands],
        begin,
        *lines[commands:following],
        "<!-- lemmi-ai-kit:end commands -->",
        *lines[following:],
    ]
    agents.write_text("\n".join(planted) + "\n", encoding="utf-8", newline="\n")
    proposed = si(capsys, ws, "--tracked-location", str(ws))
    assert proposed.code == 0, proposed.out
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    size = _printed_size(run)
    assert _printed_size(proposed) == size == agents.stat().st_size < 32768
    after = written(agents).splitlines()
    team = next(at for at, line in enumerate(after) if line.startswith(TEAM_MAP_BEGIN))
    assert team < after.index("## Commands") and team < after.index(begin)
    # At the top, under the file's own title, which stays its first line.
    assert after[0] == planted[0] == "# AGENTS.md"
    end = after.index(TEAM_MAP_END)
    overview = next(
        at for at, line in enumerate(after) if line.startswith(OVERVIEW_BEGIN)
    )
    assert all(not line.strip() for line in after[end + 1 : overview])
    kept = iter(after)
    assert all(line in kept for line in planted), "an original line was lost or moved"


def _filled_copy(tmp_path: Path, filler: int) -> Path:
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    write(ws / "AGENTS.md", f"# AGENTS.md\n\n{'x' * filler}\n")
    return ws


def test_write_refuses_at_32768_bytes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-455"""
    first = _filled_copy(tmp_path / "f0", 1000)
    run = si(capsys, first, "--tracked-location", str(first), "--write")
    assert run.code == 0, run.out
    size = (first / "AGENTS.md").stat().st_size
    assert _printed_size(run) == size
    filler = 1000 + (32767 - size)
    for offset, code, printed in ((0, 0, 32767), (1, 2, 32768), (2, 2, 32769)):
        ws = _filled_copy(tmp_path / f"f{offset + 1}", filler + offset)
        before = (ws / "AGENTS.md").read_bytes()
        run = si(capsys, ws, "--tracked-location", str(ws), "--write")
        assert run.code == code, run.out
        assert _printed_size(run) == printed
        if code == 0:
            assert (ws / "AGENTS.md").stat().st_size == 32767
        else:
            assert (ws / "AGENTS.md").read_bytes() == before


# --- C-421: the block writer -----------------------------------------------------------------


def test_write_creates_the_blocks_or_replaces_them_where_they_stand(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-456"""
    # (a) no tracked AGENTS.md: the header line, one line, the two blocks, nothing else.
    ws = copy_four_language(tmp_path / "a")
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    text = written(ws / "AGENTS.md")
    non_blank = [line for line in text.splitlines() if line.strip()]
    team = [line for line in block_lines(text, workspace.TEAM_MAP) if line.strip()]
    overview = [line for line in block_lines(text, OVERVIEW) if line.strip()]
    assert non_blank[0] == "# AGENTS.md"
    assert non_blank[2:] == team + overview
    assert len(non_blank) == 2 + len(team) + len(overview)
    # (b) blocks from an earlier run with team text around them: only the blocks change.
    ws = copy_four_language(tmp_path / "b")
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    agents = ws / "AGENTS.md"
    edit(agents, TEAM_MAP_BEGIN, f"Team text before the blocks.\n\n{TEAM_MAP_BEGIN}")
    edit(
        agents,
        OVERVIEW_END,
        f"- a stale line\n{OVERVIEW_END}\n\nTeam text after the blocks.",
    )
    before = outside_blocks(written(agents))
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    assert "- a stale line" not in written(agents)
    assert outside_blocks(written(agents)) == before


@pytest.mark.parametrize("kept", [workspace.TEAM_MAP, OVERVIEW])
def test_write_creates_the_missing_block_beside_the_one_present(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kept: str
) -> None:
    """multi-service-specs#TC-456: one block present and the other absent, with team text
    right against the present one; the absent block is created beside it, and every team
    line is kept in order."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    agents = ws / "AGENTS.md"
    text = written(agents)
    dropped = OVERVIEW if kept == workspace.TEAM_MAP else workspace.TEAM_MAP
    removed = "\n".join(block_lines(text, dropped)) + "\n"
    assert text.count(removed) == 1
    team_text = ["Team text against the block.", "More team text."]
    if kept == workspace.TEAM_MAP:
        text = text.replace(removed, "").replace(
            f"{TEAM_MAP_END}\n", f"{TEAM_MAP_END}\n{team_text[0]}\n{team_text[1]}\n"
        )
    else:
        text = text.replace(removed, "").replace(
            OVERVIEW_BEGIN, f"{team_text[0]}\n{team_text[1]}\n{OVERVIEW_BEGIN}"
        )
    agents.write_text(text, encoding="utf-8", newline="\n")
    original = text.splitlines()
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    after = written(agents)
    lines = after.splitlines()
    team = lines.index(TEAM_MAP_END)
    overview = next(
        at for at, line in enumerate(lines) if line.startswith(OVERVIEW_BEGIN)
    )
    assert team < overview
    assert all(not line.strip() for line in lines[team + 1 : overview]), lines
    assert block_lines(after, dropped)
    rest = iter(lines)
    assert all(line in rest for line in original if line.strip()), lines
    # The created block stands apart from the team text by a blank line.
    if kept == workspace.TEAM_MAP:
        end = lines.index(OVERVIEW_END)
        assert lines[end + 1 : end + 3] == ["", team_text[0]], lines
    else:
        begin = next(
            at for at, line in enumerate(lines) if line.startswith(TEAM_MAP_BEGIN)
        )
        assert lines[begin - 2 : begin] == [team_text[1], ""], lines


TEAM_BEGIN_LINE = service_index.TEAM_MAP_BEGIN
BROKEN = {
    "a": f"# AGENTS.md\n\n{TEAM_BEGIN_LINE}\n## Team map\n",
    "b": f"# AGENTS.md\n\n{TEAM_BEGIN_LINE}\n## Team map\n{TEAM_BEGIN_LINE}\n{TEAM_MAP_END}\n",
    "c": f"# AGENTS.md\n\n{service_index.OVERVIEW_BEGIN}\n## Workspace overview\n",
    "d": f"# AGENTS.md\n\n{TEAM_BEGIN_LINE}\n{TEAM_MAP_END}\n\n{TEAM_BEGIN_LINE}\n{TEAM_MAP_END}\n",
    "f": f"# AGENTS.md\n\n{TEAM_MAP_END}\n",
}


@pytest.mark.parametrize("row", list("abcdef"))
def test_broken_or_repeated_markers_are_refused_and_nothing_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """multi-service-specs#TC-457"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    if row == "e":
        block = f"{TEAM_BEGIN_LINE}\n{TEAM_MAP_END}\n"
        write(ws / "AGENTS.md", f"# AGENTS.md\n\n{block}")
        write(
            ws / "orders" / "AGENTS.md",
            written(ws / "orders" / "AGENTS.md") + f"\n{block}",
        )
    else:
        write(ws / "AGENTS.md", BROKEN[row])
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 2, run.out
    assert snapshot(ws) == before
    stop = next(line for line in run.lines if "could not measure" in line)
    if row == "d":
        assert stop.count("AGENTS.md:") >= 2, stop
    elif row == "e":
        assert "orders/AGENTS.md" in stop and stop.count("AGENTS.md") >= 2, stop


# --- C-422: the module imports only the standard library -------------------------------------


def test_the_indexer_and_the_writer_import_only_the_standard_library() -> None:
    """multi-service-specs#TC-459"""
    for module in (service_index, workspace):
        assert module.__file__ is not None
        source = Path(module.__file__).read_text(encoding="utf-8")
        outsiders, count = non_standard_imports(source)
        assert count >= 1, f"no import read from {module.__name__}"
        assert outsiders == (), outsiders
    # The planted positive: a third-party import is named.
    planted, count = non_standard_imports("import os\nimport packaging.version\n")
    assert count == 2
    assert [imported.name for imported in planted] == ["packaging"]
    assert [name.name for name in imported_names("import packaging.version\n")] == [
        "packaging"
    ]


# --- C-608: a service repository named as the tracked location -------------------------------


def test_a_tracked_location_holding_a_language_source_is_warned_about(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-612"""
    ws = copy_four_language(tmp_path / "orders-tracked")
    run = si(capsys, ws, "--tracked-location", str(ws / "orders"))
    assert run.code == 0, run.out
    warnings = [line for line in run.lines if line.startswith("warning:")]
    assert len(warnings) == 1 and "orders" in warnings[0], run.out
    assert "specs repository" in warnings[0]
    assert sorted(rows_of(run.out)) == ["billing", "portal", "shipping"]
    # Negative: a specs repository with no Language source gives no warning.
    ws = copy_four_language(tmp_path / "specs")
    specs = specs_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(specs))
    assert run.code == 0, run.out
    assert not any(line.startswith("warning:") for line in run.lines), run.out


# --- the cold read's fixes ------------------------------------------------------------------


def rewrite_team_table(path: Path, change: Callable[[list[str]], list[str]]) -> None:
    """Apply `change` to the cells of every line of the written team-map table (header,
    delimiter and rows), the way a team edits its table by hand."""
    lines = written(path).splitlines()
    begin = next(at for at, line in enumerate(lines) if line.startswith(TEAM_MAP_BEGIN))
    end = lines.index(TEAM_MAP_END)
    header = next(at for at in range(begin, end) if lines[at].startswith("| Service |"))
    for at in range(header, end):
        cells = [cell.strip() for cell in lines[at].strip().strip("|").split("|")]
        lines[at] = "| " + " | ".join(change(cells)) + " |"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def table_header(path: Path) -> str:
    return next(
        line for line in written(path).splitlines() if line.startswith("| Service |")
    )


def test_a_team_map_the_team_reordered_or_widened_keeps_its_columns_on_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#CC-1: a team that swaps two columns, then adds one, keeps its header
    on each `--write`: every value stays under its own column, a row the indexer fills keeps the
    team's added cell, and the map stays readable. The first write's kit header is the control:
    a map with no team edit is written in the kit's seven columns."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    agents = ws / "AGENTS.md"
    first = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert first.code == 0, first.out
    assert table_header(agents) == HEADER_ROW
    language = rows_of(written(agents))["billing"].language
    assert language not in ("", "-"), (
        "the fixture's billing row has no language to compare"
    )
    assert spec_tables.TEAM_MAP_COLUMNS[1:3] == ("Owner", "Language")

    def reorder(cells: list[str]) -> list[str]:
        cells[1], cells[2] = cells[2], cells[1]
        if cells[0] == "billing":
            cells[2] = "team-billing"  # the Owner column, now third
        return cells

    rewrite_team_table(agents, reorder)
    swapped = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert swapped.code == 0, swapped.out
    reordered_header = "| Service | Language | Owner | Rules file | Test command | Produces | Consumes |"
    assert table_header(agents) == reordered_header
    billing = rows_of(written(agents))["billing"]
    assert (billing.owner, billing.language) == ("team-billing", language)

    def widen(cells: list[str]) -> list[str]:
        if cells[0] == "Service":
            return [*cells, "Notes"]
        if all(cell and set(cell) <= set("-:") for cell in cells):
            return [*cells, "---"]
        if cells[0] == "billing":
            cells[1] = (
                "-"  # the Language column: the indexer fills it, so the row is rewritten
            )
            return [*cells, "note for billing"]
        return [*cells, ""]

    rewrite_team_table(agents, widen)
    widened = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert widened.code == 0, widened.out
    assert table_header(agents) == reordered_header.removesuffix(" |") + " | Notes |"
    rows = rows_of(written(agents))
    billing = rows["billing"]
    assert (billing.owner, billing.language) == ("team-billing", language)
    assert dict(billing.cells)["Notes"] == "note for billing"
    assert all(
        dict(row.cells)["Notes"] == ""
        for name, row in rows.items()
        if name != "billing"
    )


def test_a_workspace_folder_the_system_refuses_to_stat_stops_the_index_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#CC-5: a stat of the `--workspace` folder the system refuses stops
    the run naming the argument, as spec-check names it, never an error line holding the
    machine's path. The same run without the refusal reads the workspace (the control)."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    clean = si(capsys, ws, "--tracked-location", str(ws))
    assert clean.code == 0, clean.out
    refuse_stat(monkeypatch, ws)
    code = main(
        ["service-index", "--workspace", str(ws), "--tracked-location", str(ws)]
    )
    captured = capsys.readouterr()
    printed = captured.out + captured.err
    assert code == 2, printed
    reason = "the folder could not be read (PermissionError)"
    assert f"the --workspace folder {ws.name}: {reason}" in printed, printed
    assert "Errno" not in printed and str(tmp_path) not in printed


def test_a_child_link_is_never_entered_and_stops_no_index_and_the_output_names_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#CC-3, as the fix read's F3 ruled: a child link to a folder inside the
    workspace or out of it is not entered and stops no run; the output names each. The run with
    no link names none (the control)."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    before = si(capsys, ws, "--tracked-location", str(ws))
    assert before.code == 0, before.out
    assert not any(line.startswith("child links not entered") for line in before.lines)
    _link_to(ws / "billing-alias", ws / "billing")
    outside = tmp_path / "ledger"
    outside.mkdir()
    git_init(outside)
    _link_to(ws / "ledger", outside)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    at = run.lines.index("child links not entered: 2")
    assert run.lines[at + 1 : at + 3] == ["billing-alias", "ledger"], run.out


ADVERSARIAL_LINES = (
    ("HEADING_RE", "# Notes" + " " * 100_000 + "x"),
    ("LABEL_RE", " " * 100_000 + "x"),
    ("YAML_KEY_RE", "a" + " " * 100_000 + "x"),
)


@pytest.mark.parametrize(
    ("name", "text"), ADVERSARIAL_LINES, ids=[name for name, _ in ADVERSARIAL_LINES]
)
def test_a_long_run_of_spaces_is_read_in_linear_time(name: str, text: str) -> None:
    """multi-service-specs#CC-4: a line of 100,000 spaces is matched in well under a second
    (each pattern rescanned the run from every position, about 30 s on one README line); what
    the groups hold on an ordinary line is unchanged (the control)."""
    pattern = {
        "HEADING_RE": spec_tables.HEADING_RE,
        "LABEL_RE": service_index.LABEL_RE,
        "YAML_KEY_RE": service_index.YAML_KEY_RE,
    }[name]
    start = time.perf_counter()
    pattern.fullmatch(text)
    assert time.perf_counter() - start < 1.0, name
    heading = spec_tables.HEADING_RE.fullmatch("## Notes  and more   ")
    assert heading is not None and heading.groups() == ("##", "Notes  and more")
    label = service_index.LABEL_RE.fullmatch("- Test command: `uv run pytest`  ")
    assert label is not None and label["command"] == "`uv run pytest`"
    key = service_index.YAML_KEY_RE.fullmatch("title:   Orders API  ")
    assert key is not None and (key["key"], key["value"]) == ("title", "Orders API")


def test_git_that_cannot_say_whether_specs_is_ignored_stops_the_index(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TF-3: `git check-ignore` exiting other than 0 or 1 is no answer, so
    the run stops naming the tracked location, never reading "not ignored". The run before git
    is made to fail writes nothing and passes (the control)."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws)).code == 0
    real = service_index._git  # pyright: ignore[reportPrivateUsage]

    def failing(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
        if "check-ignore" in args:
            return subprocess.CompletedProcess(
                ["git", *args], 128, "", "fatal: no answer"
            )
        return real(folder, *args)

    # Replaces code, to prove the guard bites: git fails here only when its own state is
    # broken, which a test cannot make on every system.
    monkeypatch.setattr(service_index, "_git", failing)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 2, run.out
    assert any("git could not say whether" in line for line in run.lines), run.out


def test_a_dot_dot_in_the_workspace_argument_is_folded_before_the_index_reads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """multi-service-specs#TF-5: `--workspace <ws>/orders/..` is folded once, so no path the run
    hands the scan or the guard still holds a dot-dot; it reads what the plain argument gives."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    seen: list[str] = []
    real_guard, real_scan = workspace.guard, workspace.scan_workspace

    def guard(
        root: Path, cited: str | Path, base: Path | None = None
    ) -> workspace.GuardedPath:
        seen.extend(str(path) for path in (root, cited, base) if path is not None)
        return real_guard(root, cited, base)

    def scan(folder: Path, tracked: Path | None = None) -> workspace.WorkspaceScan:
        seen.extend(str(path) for path in (folder, tracked) if path is not None)
        return real_scan(folder, tracked)

    # Replaces code with recorders that call through: the paths are the subject.
    monkeypatch.setattr(workspace, "guard", guard)
    monkeypatch.setattr(workspace, "scan_workspace", scan)
    climbing = f"{ws}{os.sep}orders{os.sep}.."
    run = si(capsys, climbing, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert seen, "neither the scan nor the guard was asked"
    assert not [path for path in seen if ".." in Path(path).parts], seen


def test_a_team_column_whose_name_holds_a_pipe_keeps_its_header_on_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The fix read's F1: a column the team named with an escaped pipe is written back escaped,
    as a cell is, so the map stays readable; the map before the write reads (the control)."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    agents = ws / "AGENTS.md"
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    lines = written(agents).splitlines()
    header = next(at for at, line in enumerate(lines) if line.startswith("| Service |"))
    end = lines.index(TEAM_MAP_END)
    lines[header] += " Tier \\| SLA |"
    lines[header + 1] += "---|"
    for at in range(header + 2, end):
        lines[at] += " gold |"
    agents.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    before = rows_of(written(agents))
    assert dict(before["billing"].cells)["Tier | SLA"] == "gold"
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    assert table_header(agents).endswith("| Tier \\| SLA |"), table_header(agents)
    after = rows_of(written(agents))
    assert dict(after["billing"].cells)["Tier | SLA"] == "gold"
