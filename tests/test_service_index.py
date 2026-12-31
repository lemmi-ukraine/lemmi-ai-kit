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

import builtins
import dataclasses
import hashlib
import importlib.util
import io
import json
import os
import re
import runpy
import shlex
import shutil
import stat
import subprocess
import sys
import textwrap
import threading
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TypeVar, cast

import pytest
from reader_timing import measure_doubling, report_doubling
from test_shared_branch import not_reading, starts_recorded
from test_spec_check import (
    FOUR_LANGUAGE,
    MAP_FILE,
    SERVICES,
    THREE_SERVICE,
    W2_SERVICES,
    _link_to,  # pyright: ignore[reportPrivateUsage]
    _remove_tree,  # pyright: ignore[reportPrivateUsage]
    changed_since_read,
    copy_four_language,
    copy_three_service,
    freshness_workspace,
    git_init,
    imported_names,
    non_standard_imports,
    parent_layout,
    refuse_stat,
    snapshot,
    to_old_layout,
)

from lemmi_ai_kit import (
    checks,
    cli,
    provenance,
    service_index,
    spec_tables,
    team_project,
    workspace,
)
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import PACKS

REPO_ROOT = Path(__file__).resolve().parents[1]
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
# The header this release writes: the seven columns an earlier release wrote, which the
# fixtures' tables hold, and Clone URL appended last (team-project-collaboration, design C1).
WRITTEN_HEADER_ROW = HEADER_ROW + " Clone URL |"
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


def specs_layout(ws: Path, name: str = "specs") -> Path:
    """A child repository `name`, the workspace folder no repository; returns it."""
    specs = ws / name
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


# The dry run's last lines (team-project-collaboration design C3, AC-31): one per file it
# composes, saying whether a write would change it.
FILE_REPORT_RE = re.compile(r"\S+: (?:no change|changes)")


def file_report(run: Run) -> list[str]:
    """The run's last lines that are `<file>: no change` or `<file>: changes`, which a dry run
    ends with and a write never prints."""
    count = 0
    for line in reversed(run.lines):
        if FILE_REPORT_RE.fullmatch(line) is None:
            break
        count += 1
    return run.lines[len(run.lines) - count :]


def before_file_report(run: Run) -> list[str]:
    """The run's lines before `file_report`'s."""
    return run.lines[: len(run.lines) - len(file_report(run))]


def written(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def rows_of(text: str) -> dict[str, spec_tables.TeamMapRow]:
    """The team-map rows of `text`, a written map file or `AGENTS.md`, or a printed run, by
    service. It reads the first `team-map` block: a printed run proposes the table first and the
    pointer after it, a second `team-map` block that holds no table
    (team-map-on-demand-lookup#R21)."""
    document = spec_tables.parse_document(Path("AGENTS.md"), text)
    block = workspace.blocks_in(document, workspace.TEAM_MAP)[0]
    rows = spec_tables.read_team_map(document.path, block.body, block.begin_line)
    return {row.service: row for row in rows}


def block_lines(text: str, block: str) -> list[str]:
    """The lines of the one `block` block of `text`, its markers included."""
    document = spec_tables.parse_document(Path("AGENTS.md"), text)
    (found,) = workspace.blocks_in(document, block)
    return [line.text for line in document.lines[found.begin_line - 1 : found.end_line]]


def outside_blocks(text: str) -> list[str]:
    """`text` with the team-map and overview blocks cut out, and the provenance block below
    them where the text holds one, each whole, by its markers: the bytes the team owns."""
    kept: list[str] = []
    rest = text
    blocks = [(TEAM_MAP_BEGIN, TEAM_MAP_END), (OVERVIEW_BEGIN, OVERVIEW_END)]
    if provenance.BEGIN in text:
        blocks.append((provenance.BEGIN, provenance.END))
    for begin, end in blocks:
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


def snapshot_tree(tmp_path: Path, linked_file: bool = False) -> Path:
    """The tree the snapshot's own cases read: a file `f.txt`, an empty folder `gone/` and
    `swap`, a link to a folder outside the tree, empty unless `linked_file`."""
    tree, outside = tmp_path / "tree", tmp_path / "outside"
    outside.mkdir()
    if linked_file:
        write(outside / "inside.txt", "inside\n")
    write(tree / "f.txt", "one\n")
    (tree / "gone").mkdir()
    _link_to(tree / "swap", outside)
    return tree


@pytest.mark.parametrize("change", list("abcde"))
def test_the_snapshot_sees_a_folder_made_or_removed_a_link_swapped_and_a_byte_changed(
    tmp_path: Path, change: str
) -> None:
    """team-map-lookup-follow-ups#TC-11 (AC-08): the tree read, changed, read again. Nothing
    changed (a) reads equal; an empty folder made (b), an empty folder removed (c), the link
    replaced by a real folder of its name (d) and one byte of the file changed (e) each read
    different, and only in the changed name's entries. Red-first on the snapshot that hashed
    files only, which read (b) to (d) equal."""
    tree = snapshot_tree(tmp_path)
    first = snapshot(tree)
    expected: set[str] = set()
    if change == "b":
        (tree / "new").mkdir()
        expected = {"new/"}
    elif change == "c":
        (tree / "gone").rmdir()
        expected = {"gone/"}
    elif change == "d":
        (tree / "swap").unlink()  # the link itself, never its target
        (tree / "swap").mkdir()
        expected = {"swap", "swap/"}
    elif change == "e":
        write(tree / "f.txt", "One\n")
        expected = {"f.txt"}
    second = snapshot(tree)
    changed = {
        key for key in first.keys() | second.keys() if first.get(key) != second.get(key)
    }
    assert changed == expected, (first, second)
    if change == "d":
        assert (first["swap"], second["swap/"]) == ("link", "folder"), (first, second)


def _made_unlistable(folder: Path) -> bool:
    """Mode 000, and whether the system now refuses to list it: not on Windows, nor as root."""
    folder.chmod(0)
    try:
        os.listdir(folder)
    except PermissionError:
        return True
    return False


@pytest.mark.parametrize("row", list("fghi"))
def test_the_snapshot_keeps_its_guard_and_skip_and_never_enters_a_link(
    tmp_path: Path, row: str
) -> None:
    """team-map-lookup-follow-ups#TC-12 (D-05, R-03): a tree holding an empty folder and no
    file still fails the guard that a snapshot holds a file (f); a folder made under `skip`
    reads equal (g), where TC-11 (b) shows the same folder outside it differs; a link to a
    folder that holds a file is recorded as a link, with no entry below it (h); a folder the
    snapshot cannot list stops it with the system's error, never a reading that leaves the
    folder's contents out (i, CR-05)."""
    if row == "f":
        (tmp_path / "tree" / "empty").mkdir(parents=True)
        with pytest.raises(AssertionError, match="holds no file"):
            snapshot(tmp_path / "tree")
        return
    tree = snapshot_tree(tmp_path, linked_file=row == "h")
    if row == "i":
        blocked = tree / "gone"
        try:
            if not _made_unlistable(blocked):
                pytest.skip(
                    "a mode-000 folder can still be listed here: counted, never a pass"
                )
            with pytest.raises(PermissionError):
                snapshot(tree)
        finally:
            blocked.chmod(stat.S_IRWXU)
        return
    if row == "g":
        first = snapshot(tree, skip=tree / "gone")
        (tree / "gone" / "new").mkdir()
        assert snapshot(tree, skip=tree / "gone") == first
        return
    found = snapshot(tree)
    assert found.get("swap") == "link", found
    assert not [key for key in found if key.startswith("swap/")], found


def set_cell(path: Path, service: str, column: str, value: str) -> None:
    """Write `value` into one cell of the written team map, the way a team edits it."""
    lines = written(path).splitlines()
    position = service_index.KIT_COLUMNS.index(column)
    for index, line in enumerate(lines):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == len(service_index.KIT_COLUMNS) and cells[0] == service:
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


def test_the_parent_layout_writes_both_blocks_into_the_workspace_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-408, the blocks now in the workspace's map file
    (team-map-on-demand-lookup#D-07)."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    # Guard: the layout ignores the children and keeps `.specs/` and `.ai/`, as workspace mode
    # sets it up.
    assert git_exit(ws, "check-ignore", "-q", ".specs/probe") == 1
    assert git_exit(ws, "check-ignore", "-q", MAP_FILE.as_posix()) == 1
    assert git_exit(ws, "check-ignore", "-q", "orders/AGENTS.md") == 0
    assert not (ws / "AGENTS.md").exists()
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    lines = written(map_of(ws)).splitlines()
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
    """multi-service-specs#TC-409, the blocks now in the specs repository's map file
    (team-map-on-demand-lookup#D-07)."""
    ws = copy_four_language(tmp_path)
    specs = specs_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(specs), "--write")
    assert run.code == 0, run.out
    text = written(map_of(specs))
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


def test_a_specs_repository_named_with_a_backtick_is_refused_before_any_pointer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-lookup-follow-ups#TC-17 (NFR-03): the pointer names the specs repository by its
    folder name inside code spans, so a name that would break them is refused before any
    pointer is built. A specs repository named with a backtick, given as the tracked location,
    stops the write with exit 2 on the line saying its name cannot be written, and the tree
    stays as it was. The guard is `_usable`'s `_cell_safe` check; a mutant that drops it is
    this case's red."""
    ws = copy_four_language(tmp_path)
    tracked = ws / "sp`ecs"
    tracked.mkdir()
    git_init(tracked)
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert run.code == 2, run.out
    stop = stop_line(run)
    assert "sp`ecs" in stop and stop.endswith("its name cannot be written"), stop
    assert snapshot(ws) == before


def test_a_recorded_location_is_used_and_a_different_one_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-411 and team-map-on-demand-lookup#TC-68: a map file records its
    tracked location two levels up, so the specs layout's second write needs no flag."""
    # (a) the specs layout after its write: no flag needed, the blocks are rewritten there.
    ws = copy_four_language(tmp_path / "a")
    specs = specs_layout(ws)
    (specs / ".ai").mkdir()
    assert si(capsys, ws, "--tracked-location", str(specs), "--write").code == 0
    stray = "- a line the team added inside the overview"
    edit(specs / MAP_FILE, OVERVIEW_END, f"{stray}\n{OVERVIEW_END}")
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert stray not in written(specs / MAP_FILE)
    assert SPECS_LOCATION in written(specs / MAP_FILE).splitlines()
    assert SPECS_LOCATION in written(specs / "AGENTS.md").splitlines()
    assert not [
        line
        for line in written(specs / "AGENTS.md").splitlines()
        if line.startswith("|")
    ]
    assert not (ws / "AGENTS.md").exists() and not (ws / MAP_FILE).exists()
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
    text = written(map_of(ws))
    assert WRITTEN_HEADER_ROW in text.splitlines()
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
    # Only the workspace folder as the tracked location can be a monorepo.
    assert (LEAD_LIST in stop) is (row != "c"), stop
    assert not (tracked / "AGENTS.md").exists()
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_member_with_no_service_cloned_is_sent_to_the_clone_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The team map holds a row with a clone URL per service, and this member has cloned none.
    The dry run exits 2 naming `team-project status`, which prints the clone plan, and never the
    list of a monorepo's service folders, which could not help."""
    ws = team_folder(tmp_path)
    tracked = specs_layout(ws) if layout == "specs" else parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(tracked), "--write").code == 0
    for name in TEAM_REMOTES:
        _remove_tree(ws / name)
    run = si(capsys, ws)
    assert run.code == 2, run.out
    stop = stop_line(run)
    assert "no service repository" in stop and "team-project status" in stop, stop
    assert LEAD_LIST not in stop, stop


def test_the_scan_surface_names_each_repository_and_the_fields_to_fill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-418"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    # The fixture's scan-surface counts: folders walked, file names matched, files read, read
    # files hashed. The listed-only readers open every manifest the walk matches (a
    # pyproject.toml, a go.mod and a .csproj were matched by name only before) and every
    # AsyncAPI document, and orders' client package adds two folders. Each service holds three
    # read files (team-map-provenance's source classes).
    triples = {
        "orders": (3, 6, 6, 3),
        "billing": (4, 4, 4, 3),
        "shipping": (2, 5, 5, 3),
        "portal": (1, 5, 3, 3),
    }
    for service, (folders, matched, read, hashed) in triples.items():
        expected = (
            f"--- service-index {service}: walked {folders} folders, matched {matched} "
            f"file names, read {read} files, hashed {hashed} files ---"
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
        ({"Billing.sln": "\n", "src/Billing/Billing.csproj": "<Project />\n"}, "C#"),
        ({"go.mod": "module example.test/x\n"}, "Go"),
        ({"package.json": "{}\n", "tsconfig.json": "{}\n"}, "TypeScript"),
        ({"package.json": '{"devDependencies": {"typescript": "5"}}\n'}, "TypeScript"),
        ({"package.json": "{}\n"}, "JavaScript"),
        ({"README.md": "# x\n"}, "-"),
        ({"package.json": '{"dependencies": {"typescript": "5"}}\n'}, "TypeScript"),
        # A solution in a repository with no project file is no C# signal
        # (service-index-language-choice): Visual Studio solutions also hold Python, F# and C++
        # projects. Case e was this file alone.
        ({"Billing.sln": "\n"}, "-"),
    ],
    ids=list("abcdefghijkl"),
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


def test_the_cited_file_is_the_nearest_of_the_winning_language_then_the_first_in_path_order(
    tmp_path: Path,
) -> None:
    """multi-service-specs#TC-420, whose "first hit wins" order the root project rule replaced
    (service-index-language-choice): what it still pins is which file of the winning language
    is cited, and that an unparseable package.json is no hit."""
    # (a) three sources at one root: the root project file decides, never the walk's order.
    index = one_repository(
        tmp_path / "a",
        {
            "package.json": "{}\n",
            "tsconfig.json": "{}\n",
            "pyproject.toml": "[project]\n",
        },
    )
    assert index.cell("Language") == "Python"
    # Within one language: the shallowest path first, whatever the byte order says, then the
    # table's order, then the path's byte order.
    index = one_repository(
        tmp_path / "depth",
        {"a/x/pyproject.toml": "[project]\n", "b/pyproject.toml": "[project]\n"},
    )
    (language,) = found(index, "Language")
    assert spec_tables.shown(language.path, index.repository.path) == "b/pyproject.toml"
    index = one_repository(
        tmp_path / "depth-over-order",
        {"requirements.txt": "pytest\n", "api/pyproject.toml": "[project]\n"},
    )
    (language,) = found(index, "Language")
    assert spec_tables.shown(language.path, index.repository.path) == "requirements.txt"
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


# --- service-index-language-choice: the Language rule ----------------------------------------

MANIFEST_BODIES = {
    "pyproject.toml": "[project]\n",
    "go.mod": "module example.test/x\n",
    "package.json": "{}\n",
    "requirements.txt": "pytest\n",
    ".csproj": "<Project />\n",
    ".sln": "\n",
}
BROKEN_JSON = "{not json\n"
NOT_WRITTEN = "Language not written, the build files disagree"


def manifests(*paths: str) -> dict[str, str]:
    """Each path with the smallest content its file type needs to be read."""

    def body(path: str) -> str:
        pure = PurePosixPath(path)
        return MANIFEST_BODIES.get(pure.name) or MANIFEST_BODIES.get(pure.suffix, "\n")

    return {path: body(path) for path in paths}


def projects(count: int, folder: str = "src") -> list[str]:
    """`count` project files, each in a folder of its own."""
    return [f"{folder}/P{number}/P{number}.csproj" for number in range(count)]


def test_a_tools_folders_requirements_file_does_not_outvote_the_services_solution(
    tmp_path: Path,
) -> None:
    """service-index-language-choice#T1: the shape a real .NET service had. The solution sits one
    folder down, its projects and one Python tool folder's requirements file at the same depth
    below it, and the table's order used to put the Python file first."""
    index = one_repository(
        tmp_path,
        manifests(
            "Service/Service.sln",
            *projects(4, "Service"),
            "tools/load-tests/requirements.txt",
        ),
    )
    assert index.cell("Language") == "C#"
    # The solution is the cited file, not a project: it is the language's shallowest.
    (language,) = found(index, "Language")
    assert (
        spec_tables.shown(language.path, index.repository.path) == "Service/Service.sln"
    )


LANGUAGE_RULE_CASES = [
    pytest.param(
        manifests("package.json", *projects(4)),
        "C#",
        id="T2-a-root-tooling-file-over-four-nested-projects",
    ),
    pytest.param(
        manifests("go.mod", "pyproject.toml", "package.json"),
        "Go",
        id="T3-one-project-file-of-each-ecosystem-at-the-root",
    ),
    pytest.param(
        manifests("App.csproj", "go.mod"),
        "C#",
        id="T3b-a-tie-at-the-root-goes-to-csharp-first",
    ),
    pytest.param(
        manifests(
            "X.sln",
            *projects(1),
            "docs/package.json",
            "web/package.json",
            "e2e/package.json",
            "tools/package.json",
        ),
        "C#",
        id="T3c-a-root-solution-beats-a-nested-majority",
    ),
    pytest.param(
        manifests("go.mod", "package.json", "docs/package.json"),
        "Go",
        id="T4-a-root-project-file-beats-tooling-manifests",
    ),
    pytest.param(
        manifests(
            "pyproject.toml", "package.json", "infra/package.json", "web/package.json"
        ),
        "Python",
        id="T5-a-root-project-file-beats-a-nested-majority",
    ),
    pytest.param(
        manifests("src/X.sln", *projects(3), "docs/requirements.txt"),
        "C#",
        id="T6-no-root-file-and-a-clear-majority",
    ),
    pytest.param(
        manifests(*projects(7), "docs/requirements.txt", "tools/requirements.txt"),
        "C#",
        id="T6b-seven-to-two-is-more-than-three-times",
    ),
    pytest.param(
        manifests(
            "a/pyproject.toml",
            "b/pyproject.toml",
            "c/pyproject.toml",
            "d/pyproject.toml",
            "tools/go.mod",
            "docs/package.json",
        ),
        "Python",
        id="T6c-the-most-files-win-against-two-rivals",
    ),
    pytest.param(
        manifests(
            "package.json",
            "tsconfig.json",
            "web/package.json",
            "e2e/package.json",
            "docs/package.json",
            "api/pyproject.toml",
        ),
        "TypeScript",
        id="T9-typescript-through-the-majority",
    ),
    pytest.param(
        manifests("X.sln", "requirements.txt"),
        "Python",
        id="T13-a-solution-in-a-repository-with-no-project-is-no-csharp-signal",
    ),
    pytest.param(
        manifests("requirements.txt", *projects(4)),
        "C#",
        id="T14-a-root-requirements-file-is-no-project-file",
    ),
    pytest.param(
        manifests("setup.cfg", *projects(4)),
        "C#",
        id="T15-a-root-setup-cfg-is-no-project-file",
    ),
]


@pytest.mark.parametrize(("files", "language"), LANGUAGE_RULE_CASES)
def test_the_language_follows_the_root_project_file_then_a_clear_majority(
    tmp_path: Path, files: dict[str, str], language: str
) -> None:
    """service-index-language-choice#T2 to T6c, T9 and T13 to T15."""
    index = one_repository(tmp_path, files)
    assert index.cell("Language") == language
    assert "Language" not in fields_to_fill(index)


@pytest.mark.parametrize(
    ("files", "line"),
    [
        pytest.param(
            manifests(*projects(3), "tools/requirements.txt"),
            f"tools/requirements.txt: {NOT_WRITTEN}: C# 3, Python 1",
            id="T7-three-to-one-is-not-a-clear-majority",
        ),
        pytest.param(
            manifests(*projects(6), "docs/requirements.txt", "tools/requirements.txt"),
            f"docs/requirements.txt: {NOT_WRITTEN}: C# 6, Python 2",
            id="T7b-six-to-two-is-not-more-than-three-times",
        ),
        pytest.param(
            manifests("api/pyproject.toml", "admin/package.json", "e2e/package.json"),
            f"admin/package.json: {NOT_WRITTEN}: JavaScript or TypeScript 2, Python 1",
            id="T8-nothing-settles-it",
        ),
        pytest.param(
            manifests("package.json", "requirements-dev.txt"),
            f"package.json: {NOT_WRITTEN}: Python 1, JavaScript or TypeScript 1",
            id="T8b-a-tie-lists-python-before-javascript",
        ),
    ],
)
def test_a_language_the_build_files_do_not_settle_is_listed_and_not_written(
    tmp_path: Path, files: dict[str, str], line: str
) -> None:
    """service-index-language-choice#T7 and T8: the cell stays empty for the team, and the counts
    are listed under the nearest build file, then the first in path order. A `package.json` is
    not opened here, so its count reads JavaScript or TypeScript."""
    index = one_repository(tmp_path, files)
    assert index.cell("Language") == "-"
    assert "Language" in fields_to_fill(index)
    assert line in listed(index)


def test_a_contested_language_is_listed_in_the_run_and_leaves_the_exit_code_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """service-index-language-choice#T8, through the command: the value is left for the team and
    the run still ends 0, because a listed value is not a finding."""
    ws = tmp_path / "ws"
    contested = manifests(
        "api/pyproject.toml", "admin/package.json", "e2e/package.json"
    )
    for relative, content in contested.items():
        write(ws / "svc" / relative, content)
    git_init(ws / "svc")
    specs = ws / "specs"
    specs.mkdir()
    git_init(specs)
    run = si(capsys, ws, "--tracked-location", str(specs))
    assert run.code == 0, run.out
    assert (
        f"svc/admin/package.json: {NOT_WRITTEN}: JavaScript or TypeScript 2, Python 1"
    ) in run.lines
    assert "svc: fill Language (owner -)" in run.lines


def test_a_language_cell_the_team_wrote_stays_when_the_build_files_disagree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """service-index-language-choice#T8: files that do not settle a Language leave the cell the
    team wrote alone, and the run still lists the counts for the team to read beside it."""
    ws = tmp_path / "ws"
    contested = manifests(
        "api/pyproject.toml", "admin/package.json", "e2e/package.json"
    )
    for relative, content in contested.items():
        write(ws / "svc" / relative, content)
    git_init(ws / "svc")
    specs = ws / "specs"
    specs.mkdir()
    git_init(specs)
    assert si(capsys, ws, "--tracked-location", str(specs), "--write").code == 0
    map_file = map_of(specs)
    assert rows_of(written(map_file))["svc"].language == "-"
    set_cell(map_file, "svc", "Language", "Go")
    run = si(capsys, ws, "--tracked-location", str(specs), "--write")
    assert run.code == 0, run.out
    assert rows_of(written(map_file))["svc"].language == "Go"
    assert (
        f"svc/admin/package.json: {NOT_WRITTEN}: JavaScript or TypeScript 2, Python 1"
    ) in run.lines


def test_a_language_cell_the_kit_recorded_stays_when_the_build_files_come_to_disagree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """service-index-language-choice#T8 under team-map-provenance's ownership rule: a Language
    the provenance block records as the kit's is a value no source declares once the build
    files disagree, yet the disagreement lists it for its column, so the write keeps the cell
    instead of removing it, and says nothing is removed."""
    ws = tmp_path / "ws"
    write(
        ws / "svc" / "api" / "pyproject.toml",
        manifests("api/pyproject.toml")["api/pyproject.toml"],
    )
    git_init(ws / "svc")
    specs = ws / "specs"
    specs.mkdir()
    git_init(specs)
    assert si(capsys, ws, "--tracked-location", str(specs), "--write").code == 0
    map_file = map_of(specs)
    assert rows_of(written(map_file))["svc"].language == "Python"
    assert "kit Language Python" in written(map_file)
    for relative, content in manifests(
        "admin/package.json", "e2e/package.json"
    ).items():
        write(ws / "svc" / relative, content)
    run = si(capsys, ws, "--tracked-location", str(specs), "--write")
    assert run.code == 0, run.out
    assert rows_of(written(map_file))["svc"].language == "Python"
    assert not [
        line for line in run.lines if "Language" in line and "removed" in line
    ], run.out
    assert (
        f"svc/admin/package.json: {NOT_WRITTEN}: JavaScript or TypeScript 2, Python 1"
    ) in run.lines


def test_a_refused_package_json_counts_for_the_language_with_and_without_a_stamp(
    tmp_path: Path,
) -> None:
    """service-index-language-choice's counting rule under team-map-provenance's stamp: a
    `package.json` the digest refuses (a link to a file outside the workspace) still counts by
    its name for the Language and is opened by no reader, so a stamped run and an unstamped one
    reach the same verdict: here the build files disagree and no Language is written."""
    ws = tmp_path / "ws"
    repository = ws / "svc"
    repository.mkdir(parents=True)
    git_init(repository)
    write(
        repository / "api" / "pyproject.toml",
        manifests("api/pyproject.toml")["api/pyproject.toml"],
    )
    outside = tmp_path / "outside.json"
    write(outside, manifests("web/package.json")["web/package.json"])
    (repository / "web").mkdir()
    (repository / "web" / "package.json").symlink_to(outside)
    for stamp in (False, True):
        (index,) = service_index.index_workspace(ws, stamp=stamp)
        assert index.cell("Language") == "-", (stamp, index.found)
        assert [item.column for item in index.listed if NOT_WRITTEN in item.what] == [
            "Language"
        ], (stamp, index.listed)


def test_a_package_json_that_did_not_win_is_not_read_for_the_language(
    tmp_path: Path,
) -> None:
    """service-index-language-choice#T10: a repository whose project file decides opens no
    package.json for its Language, so a broken one is not a could-not-read finding. (Other
    readers still open it and report a parse failure under their own field.)"""
    index = one_repository(
        tmp_path,
        {"pyproject.toml": "[project]\n", "web/package.json": BROKEN_JSON},
    )
    assert index.cell("Language") == "Python"
    assert unread_paths(index) == []


def test_a_broken_nearest_package_json_leaves_the_language_to_the_next_one(
    tmp_path: Path,
) -> None:
    """service-index-language-choice#T11: the broken file is named, and the next package.json
    of the language decides TypeScript against JavaScript."""
    index = one_repository(
        tmp_path,
        {
            "package.json": BROKEN_JSON,
            "web/package.json": '{"devDependencies": {"typescript": "5"}}\n',
        },
    )
    assert index.cell("Language") == "TypeScript"
    assert unread_paths(index) == ["package.json"]


def test_when_javascript_wins_and_no_package_json_parses_the_other_hits_decide(
    tmp_path: Path,
) -> None:
    """service-index-language-choice#T12, multi-service-specs#CL-45: every package.json counts
    toward JavaScript; when none parses each is listed as could not read, and the Language comes
    from the other build files."""
    index = one_repository(
        tmp_path,
        {
            "package.json": BROKEN_JSON,
            "a/package.json": BROKEN_JSON,
            "b/package.json": BROKEN_JSON,
            "c/package.json": BROKEN_JSON,
            "tools/pyproject.toml": "[project]\n",
        },
    )
    assert index.cell("Language") == "Python"
    assert unread_paths(index) == [
        "package.json",
        "a/package.json",
        "b/package.json",
        "c/package.json",
    ]


def test_every_project_file_is_a_language_source() -> None:
    """service-index-language-choice: `PROJECT_FILES` and `LANGUAGE_SOURCES` hold one fact
    twice, which patterns name a language, so a pattern renamed in one cannot silently stop
    deciding."""
    patterns = {pattern for pattern, _ in service_index.LANGUAGE_SOURCES}
    assert set(service_index.PROJECT_FILES) <= patterns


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


_FIXTURE_PROTO = (
    'syntax = "proto3";\n\npackage billing.v1;\n\nservice BillingApi {\n}\n'
)


@pytest.mark.parametrize(
    ("path", "real"),
    [
        ("test/openapi.yaml", False),
        ("tests/fixtures/demo/openapi.yaml", False),
        ("web/__tests__/openapi.yaml", False),
        ("internal/testdata/openapi.yaml", False),
        ("spec/fixtures/openapi.yaml", False),
        ("src/test/resources/openapi.yaml", False),
        ("Tests/Data/openapi.yaml", False),
        ("tests/billing.proto", False),
        # The controls: the service's own document, a file only named after a test, and a folder
        # whose name only holds one of the words.
        ("api/openapi.yaml", True),
        ("api/tests.openapi.yaml", True),
        ("contest/openapi.yaml", True),
        ("proto/billing.proto", True),
    ],
)
def test_an_interface_below_a_test_folder_is_listed_and_never_written(
    tmp_path: Path, path: str, real: bool
) -> None:
    """An OpenAPI document or a `.proto` file below a test folder describes test data: its name
    and version are listed for the team, and Produces does not hold them. The service itself is
    called `tests`, below a workspace folder `fixtures`: a folder above the service's own files
    never counts."""
    proto = path.endswith(".proto")
    name = "BillingApi" if proto else "billing-api"
    content = _FIXTURE_PROTO if proto else _openapi("billing-api", "v1")
    index = one_repository(tmp_path / "fixtures", {path: content}, name="tests")
    assert index.cell("Produces") == (f"{name}@v1" if real else "-")
    lines = [line for line in listed(index) if line.startswith(f"{path}:")]
    assert len(lines) == (0 if real else 1), listed(index)
    assert all(f"name {name}, version v1" in line for line in lines), lines
    # The file still counts for the stamp, so an older kit and this one record the same files.
    assert [record.path for record in _stamp_of(tmp_path / "fixtures")] == [path]


def _stamp_of(tmp_path: Path) -> Sequence[service_index.StampRecord]:
    (index,) = service_index.index_workspace(tmp_path / "ws", stamp=True)
    return [record for record in index.stamp if record.kind == "file"]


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


@pytest.mark.parametrize(
    "escape",
    ["\\q", "\\UFFFFFFFF", "\\x+1", "\\x 4", "\\u00_4", "\\x\u0664\u0661"],
    ids=[
        "unknown-escape",
        "no-such-character",
        "sign-in-digits",
        "space-in-digits",
        "underscore-in-digits",
        "non-ascii-digits",
    ],
)
def test_a_title_holding_an_escape_that_does_not_decode_is_unread(
    tmp_path: Path, escape: str
) -> None:
    """index-and-masking-edge-cases item 6: with keys now decoded by the same function, a
    double-quoted title holding an escape the YAML table does not know, one whose digits
    name no character, or one whose digits are not all ASCII hex digits is could not
    measure, against a control whose escape decodes. Before, `int` read such digits anyway
    (`\\x+1` as 1, the Arabic-Indic digits four and one as 0x41), and on Python 3.11 and
    3.12 `\\UFFFFFFFF` stopped the whole run with an OverflowError."""
    control = one_repository(
        tmp_path / "control", {"openapi.yaml": _openapi('"orders\\x41pi"', "v1")}
    )
    assert control.cell("Produces") == "ordersApi@v1"
    text = _openapi(f'"orders{escape}"', "v1")
    index = one_repository(tmp_path / "plant", {"openapi.yaml": text})
    assert index.cell("Produces") == "-"
    assert unread_paths(index) == ["openapi.yaml"]
    assert listed(index) == [f"openapi.yaml:3: {INTERFACE_UNNAMED}"]


def test_write_writes_the_blocks_names_the_unread_source_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-437"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    _flow_style_billing(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 2, run.out
    text = written(map_of(ws))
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
    set_cell(map_of(ws), "billing", "Consumes", "orders-api@v1")
    # A version billing does not declare: only a match by name makes shipping its consumer.
    set_cell(map_of(ws), "shipping", "Consumes", "BillingApi@v2")
    assert any(row.consumes for row in rows_of(written(map_of(ws))).values())
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    return ws


def test_the_overview_holds_one_traced_line_per_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-438"""
    ws = _consumed_workspace(tmp_path, capsys)
    text = written(map_of(ws))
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
    text = written(map_of(ws))
    overview = [
        *block_lines(text, OVERVIEW)[1:-1],
        "- **ghost** (Go): produces ghost-api@v1.",
    ]
    assert untraced(overview, rows_of(text)) == ["ghost"]


def test_a_rewrite_replaces_the_overview_and_keeps_every_byte_outside_the_blocks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-440, on the map file, which holds the team map and the overview
    (team-map-on-demand-lookup#D-07), and the provenance block below them."""
    ws = _consumed_workspace(tmp_path, capsys)
    map_file = map_of(ws)
    added = "- **notes** (team): a line the team added."
    edit(map_file, OVERVIEW_END, f"{added}\n{OVERVIEW_END}")
    paragraph = "\nThe team keeps its own notes here.\n"
    map_file.write_text(written(map_file) + paragraph, encoding="utf-8", newline="\n")
    before = outside_blocks(written(map_file))
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    after = written(map_file)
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
    """multi-service-specs#TC-443. Once a team map exists a new git folder gets a row only
    when a write names it (team-project-collaboration design C3, AC-23), so the write that
    ends the drift names ledger with `--add`."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    (ws / "ledger").mkdir()
    git_init(ws / "ledger")
    # A source file, so that ledger has something to compare once the index has run: an empty
    # repository reads unknown, and its scan exits 2 (team-map-provenance#R-15).
    write(ws / "ledger" / "AGENTS.md", "# ledger\n")
    first = main(["spec-check", "--workspace", str(ws)])
    out = capsys.readouterr().out
    assert first == 1, out
    findings = [
        line for line in out.splitlines() if " MAJOR " in line or " BLOCKER " in line
    ]
    assert len(findings) == 1 and "repo-unmapped: ledger" in findings[0], out
    assert "0 blocker(s), 1 major(s)" in out
    run = si(capsys, ws, "--write", "--add", "ledger")
    assert run.code == 0, run.out
    text = written(map_of(ws))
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
    assert "portal" in rows_of(written(map_of(ws)))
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
def test_write_changes_only_the_tracked_map_file_and_agents_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """multi-service-specs#TC-446: the two files of the tracked location, the map file and
    `AGENTS.md`, and the workspace folder's `CLAUDE.md`, which holds the team block in both
    layouts (team-project-collaboration, design C1), and nothing else
    (team-map-on-demand-lookup, Task 5), besides the map file's folder `.ai/`, which the run
    makes (team-map-on-demand-lookup#TC-04 rows a, b)."""
    ws = copy_four_language(tmp_path)
    tracked = parent_layout(ws) if layout == "parent" else specs_layout(ws)
    before = snapshot(ws, skip=tracked / ".git")
    run = si(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert run.code == 0, run.out
    after = snapshot(ws, skip=tracked / ".git")
    agents = (tracked / "AGENTS.md").relative_to(ws).as_posix()
    team_map = map_of(tracked).relative_to(ws).as_posix()
    made = f"{map_of(tracked).parent.relative_to(ws).as_posix()}/"
    claude = "CLAUDE.md"
    assert set(after) - set(before) == {agents, team_map, made, claude}
    unchanged = {
        path: digest
        for path, digest in after.items()
        if path not in (agents, team_map, made, claude)
    }
    assert unchanged == before
    assert len(rows_of(written(map_of(tracked)))) == len(SERVICES)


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
    """multi-service-specs#TC-453 and team-map-on-demand-lookup#TC-77: the map file holds only
    what the block held, and `AGENTS.md`, the pointer, none of the withheld values."""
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
    file = written(ws / MAP_FILE)
    pointer = written(ws / "AGENTS.md")
    orders = rows_of(file)["orders"]
    if written_as is not None:
        assert orders.test_command == written_as
        return
    if row in "adf":
        assert f"{where}: unprintable value" in run.lines, run.out
        assert raw not in run.out and raw not in file and raw not in pointer
    else:
        assert any(line.startswith(f"{where}: Test command ") for line in run.lines), (
            run.out
        )
        assert raw not in file and raw not in pointer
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
    """multi-service-specs#TC-454 and team-map-on-demand-lookup#TC-02 (R12): in a scaffolded
    `AGENTS.md` holding neither block, the pointer goes under the title, where the first write
    put the table before the map file existed; the dry run's size of `AGENTS.md`, read from the
    line that names it (R14), is the size written."""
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
    size = size_in(size_line(run.lines, "AGENTS.md"))
    would_be = size_in(size_line(proposed.lines, "AGENTS.md"))
    assert would_be == size == agents.stat().st_size < 32768
    text = written(agents)
    after = text.splitlines()
    team = next(at for at, line in enumerate(after) if line.startswith(TEAM_MAP_BEGIN))
    assert team < after.index("## Commands") and team < after.index(begin)
    # At the top, under the file's own title, which stays its first line.
    assert after[0] == planted[0] == "# AGENTS.md"
    assert after[1:team] == [""], after[: team + 1]
    assert pointer_lines(text) and OVERVIEW_BEGIN not in text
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
    """multi-service-specs#TC-455; a refused run leaves the whole tree as it was, every file,
    folder and link (team-map-lookup-follow-ups#TC-13 row d, no `.ai/`)."""
    first = _filled_copy(tmp_path / "f0", 1000)
    run = si(capsys, first, "--tracked-location", str(first), "--write")
    assert run.code == 0, run.out
    size = (first / "AGENTS.md").stat().st_size
    assert _printed_size(run) == size
    filler = 1000 + (32767 - size)
    for offset, code, printed in ((0, 0, 32767), (1, 2, 32768), (2, 2, 32769)):
        ws = _filled_copy(tmp_path / f"f{offset + 1}", filler + offset)
        before = (ws / "AGENTS.md").read_bytes()
        tree = snapshot(ws)
        run = si(capsys, ws, "--tracked-location", str(ws), "--write")
        assert run.code == code, run.out
        assert _printed_size(run) == printed
        if code == 0:
            assert (ws / "AGENTS.md").stat().st_size == 32767
        else:
            assert (ws / "AGENTS.md").read_bytes() == before
            assert snapshot(ws) == tree


# --- C-421: the block writer -----------------------------------------------------------------


def test_write_creates_the_blocks_or_replaces_them_where_they_stand(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """multi-service-specs#TC-456, on the map file, which holds its three blocks, the provenance
    block last (team-map-provenance#UC-01 step 5); a new `AGENTS.md` is its header and the
    pointer (team-map-on-demand-lookup, Task 5)."""
    # (a) no map file and no tracked AGENTS.md: each file its header line, one line, then its
    # blocks, nothing else.
    ws = copy_four_language(tmp_path / "a")
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    text = written(map_of(ws))
    non_blank = [line for line in text.splitlines() if line.strip()]
    team = [line for line in block_lines(text, workspace.TEAM_MAP) if line.strip()]
    overview = [line for line in block_lines(text, OVERVIEW) if line.strip()]
    stamps = [line for line in block_lines(text, workspace.PROVENANCE) if line.strip()]
    assert non_blank[0] == service_index.MAP_HEADER[0]
    assert non_blank[2:] == team + overview + stamps
    assert len(non_blank) == 2 + len(team) + len(overview) + len(stamps)
    pointer = written(ws / "AGENTS.md")
    non_blank = [line for line in pointer.splitlines() if line.strip()]
    assert non_blank[:2] == [line for line in service_index.HEADER if line.strip()]
    assert non_blank[2:] == [line for line in pointer_lines(pointer) if line.strip()]
    # (b) blocks from an earlier run with team text around them: only the blocks change.
    ws = copy_four_language(tmp_path / "b")
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    map_file = map_of(ws)
    edit(map_file, TEAM_MAP_BEGIN, f"Team text before the blocks.\n\n{TEAM_MAP_BEGIN}")
    edit(
        map_file,
        OVERVIEW_END,
        f"- a stale line\n{OVERVIEW_END}\n\nTeam text after the blocks.",
    )
    before = outside_blocks(written(map_file))
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    assert "- a stale line" not in written(map_file)
    assert outside_blocks(written(map_file)) == before


@pytest.mark.parametrize("kept", [workspace.TEAM_MAP, OVERVIEW])
def test_write_creates_the_missing_block_beside_the_one_present(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kept: str
) -> None:
    """multi-service-specs#TC-456: one block present and the other absent, with team text
    right against the present one; the absent block is created beside it, and every team
    line is kept in order. The team map and the overview live in the map file now
    (team-map-on-demand-lookup#D-07); a map file whose table is gone takes the pointer with
    it, which would otherwise stop the run as a pointer with no map."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    agents = map_of(ws)
    if kept == OVERVIEW:
        (ws / "AGENTS.md").unlink()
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
    """multi-service-specs#TC-459 and team-map-on-demand-lookup#TC-75: `cli` and `spec_tables`
    join the scan, where the lookup's handler and the table reader live (R6); and
    team-map-provenance#TC-133: `provenance`, which holds the provenance block, joins it."""
    for module in (service_index, workspace, cli, spec_tables, provenance):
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
    a map with no team edit is written in the kit's columns, the seven and Clone URL last
    (team-project-collaboration, design C1), which a team column then follows."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    team_map = map_of(ws)
    first = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert first.code == 0, first.out
    assert table_header(team_map) == WRITTEN_HEADER_ROW
    language = rows_of(written(team_map))["billing"].language
    assert language not in ("", "-"), (
        "the fixture's billing row has no language to compare"
    )
    assert spec_tables.TEAM_MAP_COLUMNS[1:3] == ("Owner", "Language")

    def reorder(cells: list[str]) -> list[str]:
        cells[1], cells[2] = cells[2], cells[1]
        if cells[0] == "billing":
            cells[2] = "team-billing"  # the Owner column, now third
        return cells

    rewrite_team_table(team_map, reorder)
    swapped = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert swapped.code == 0, swapped.out
    reordered_header = (
        "| Service | Language | Owner | Rules file | Test command | Produces | Consumes "
        "| Clone URL |"
    )
    assert table_header(team_map) == reordered_header
    billing = rows_of(written(team_map))["billing"]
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

    rewrite_team_table(team_map, widen)
    widened = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert widened.code == 0, widened.out
    assert table_header(team_map) == reordered_header.removesuffix(" |") + " | Notes |"
    rows = rows_of(written(team_map))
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
    team_map = map_of(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    lines = written(team_map).splitlines()
    header = next(at for at, line in enumerate(lines) if line.startswith("| Service |"))
    end = lines.index(TEAM_MAP_END)
    lines[header] += " Tier \\| SLA |"
    lines[header + 1] += "---|"
    for at in range(header + 2, end):
        lines[at] += " gold |"
    team_map.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    before = rows_of(written(team_map))
    assert dict(before["billing"].cells)["Tier | SLA"] == "gold"
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    assert table_header(team_map).endswith("| Tier \\| SLA |"), table_header(team_map)
    after = rows_of(written(team_map))
    assert dict(after["billing"].cells)["Tier | SLA"] == "gold"


# --- declared-event-library-sources: AsyncAPI documents and sibling dependencies -------------
#
# Two listed-only sources. Each prints evidence lines directly under a service's
# `fill event contracts` and `fill shared-library contracts` lines, writes nothing into the team
# map, and changes no exit code: what a reader cannot read is a report-only `not read` line,
# never a `could not read` entry.

EVENTS = "event contracts"
LIBRARIES = "shared-library contracts"
OUTSIDE_LINE = f"path-outside-workspace: {workspace.NOT_OPENED}"
ESCAPE = "\x1b"
# A 3.x document in block style with one operation, `sendMade`, on line 9.
ASYNCAPI_3 = (
    "asyncapi: 3.0.0\n"
    "info:\n"
    "  title: Made events\n"
    "  version: 1.0.0\n"
    "channels:\n"
    "  made:\n"
    "    address: made\n"
    "operations:\n"
    "  sendMade:\n"
    "    action: send\n"
    "    channel:\n"
    "      $ref: '#/channels/made'\n"
)
SENDS_MADE = "  repo/asyncapi.yaml:9: sends made (AsyncAPI 3.0.0)"


def replaced(old: str, new: str) -> str:
    """ASYNCAPI_3 with its one `old` replaced by `new`."""
    assert ASYNCAPI_3.count(old) == 1, old
    return ASYNCAPI_3.replace(old, new)


def line_in(text: str, needle: str) -> int:
    """The number of the one line of `text` that holds `needle`."""
    numbers = [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if needle in line
    ]
    assert len(numbers) == 1, f"{needle!r}: lines {numbers}"
    return numbers[0]


def package_json(**fields: object) -> str:
    return json.dumps(fields, indent=2) + "\n"


def csproj_text(*items: str, package_id: str | None = None) -> str:
    """A `.csproj` holding `items` in one ItemGroup, with a PackageId when one is given."""
    properties = (
        "" if package_id is None else f"    <PackageId>{package_id}</PackageId>\n"
    )
    group = "".join(f"    {item}\n" for item in items)
    return (
        '<Project Sdk="Microsoft.NET.Sdk">\n'
        "  <PropertyGroup>\n"
        "    <TargetFramework>net8.0</TargetFramework>\n"
        f"{properties}"
        "  </PropertyGroup>\n"
        f"  <ItemGroup>\n{group}  </ItemGroup>\n"
        "</Project>\n"
    )


def plant_repository(ws: Path, name: str, files: Mapping[str, str | bytes]) -> None:
    """A service repository `name` inside `ws` holding `files`, `git init`-ed as the fixture's
    children are."""
    for relative, content in files.items():
        write(ws / name / relative, content)
    git_init(ws / name)


def proposal(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    repositories: Mapping[str, Mapping[str, str | bytes]],
) -> Run:
    """`service-index` over a workspace at `root/ws` that holds only `repositories` (the parent
    layout), printing and writing nothing."""
    ws = root / "ws"
    ws.mkdir(parents=True)
    for name, files in repositories.items():
        plant_repository(ws, name, files)
    parent_layout(ws)
    return si(capsys, ws, "--tracked-location", str(ws))


def under(run: Run, service: str, field: str) -> list[str]:
    """The evidence lines directly under `<service>: fill <field> (owner ...)`: the indented
    lines that follow it, two spaces kept, up to the first line that is not one."""
    head = f"{service}: fill {field} (owner "
    at = [position for position, line in enumerate(run.lines) if line.startswith(head)]
    assert len(at) == 1, (service, field, run.out)
    evidence: list[str] = []
    for line in run.lines[at[0] + 1 :]:
        if not line.startswith("  "):
            break
        evidence.append(line)
    return evidence


def surface_line(run: Run, service: str) -> str:
    (line,) = [
        line for line in run.lines if line.startswith(f"--- service-index {service}: ")
    ]
    return line


def section(run: Run, title: str, following: str) -> list[str]:
    """The lines of the `<title>` section, with the count its heading states checked against
    the heading of the `<following>` section."""
    head = next(
        at for at, line in enumerate(run.lines) if line.startswith(f"{title}: ")
    )
    count = int(run.lines[head].rpartition(": ")[2])
    assert run.lines[head + 1 + count].startswith(f"{following}: "), run.out
    return run.lines[head + 1 : head + 1 + count]


def test_an_asyncapi_3_document_is_listed_by_operation_under_the_event_contracts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-01"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    document = ws / "orders" / "asyncapi.yaml"
    sends = line_of(document, "publishOrderCreated:")
    receives = line_of(document, "consumePaymentSettled:")
    evidence = [
        f"  orders/asyncapi.yaml:{sends}: sends orderCreated (AsyncAPI 3.0.0)",
        f"  orders/asyncapi.yaml:{receives}: receives paymentSettled (AsyncAPI 3.0.0)",
    ]
    assert under(run, "orders", EVENTS) == evidence
    # The fill line stays, the section's count holds its evidence lines, and a service with no
    # AsyncAPI document has none (the control).
    listed = section(run, "listed for the team", "could not read")
    assert listed.count("orders: fill event contracts (owner -)") == 1
    assert [line for line in listed if line.startswith("  orders/")] == evidence
    assert under(run, "billing", EVENTS) == []
    assert under(run, "portal", EVENTS) == []
    # Nothing a listed-only source reads becomes a value: the document and the client package
    # are in no line of `values read`, which `kit values changed` follows
    # (team-map-provenance#D-23).
    values = section(run, "values read", "kit values changed")
    assert not any("asyncapi" in line or "clients/js" in line for line in values)


def test_an_asyncapi_2_channel_is_listed_with_no_direction(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-02"""
    ws = copy_four_language(tmp_path / "fl")
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    channel = line_of(ws / "shipping" / "asyncapi.yaml", "shipments/dispatched:")
    assert under(run, "shipping", EVENTS) == [
        f"  shipping/asyncapi.yaml:{channel}: channel shipments/dispatched "
        "(AsyncAPI 2.x: direction not stated)"
    ]
    # Both directions name a channel, and a channel that holds neither names nothing.
    text = (
        "asyncapi: 2.6.0\ninfo:\n  title: t\n  version: 1.0.0\nchannels:\n"
        "  made:\n    publish:\n      message: {}\n"
        "  heard:\n    subscribe:\n      message: {}\n"
        "  quiet:\n    description: no direction\n    parameters:\n      id: {}\n"
    )
    plant = proposal(tmp_path / "plant", capsys, {"repo": {"asyncapi.yaml": text}})
    stated = "(AsyncAPI 2.x: direction not stated)"
    assert under(plant, "repo", EVENTS) == [
        f"  repo/asyncapi.yaml:{line_in(text, 'made:')}: channel made {stated}",
        f"  repo/asyncapi.yaml:{line_in(text, 'heard:')}: channel heard {stated}",
    ]


def test_a_quoted_asyncapi_2_channel_key_is_read_without_its_quoting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-setup-walkthrough-gaps item 6: a double-quoted key is read with its escapes
    decoded, as YAML reads it; the name printed as `smart\\/lights` when the escape was kept.
    The plain channel beside it is the control: a key with nothing to decode is unchanged."""
    text = (
        "asyncapi: 2.6.0\ninfo:\n  title: t\n  version: 1.0.0\nchannels:\n"
        '  "smart\\/lights":\n    publish:\n      message: {}\n'
        "  plain:\n    subscribe:\n      message: {}\n"
    )
    plant = proposal(tmp_path / "plant", capsys, {"repo": {"asyncapi.yaml": text}})
    stated = "(AsyncAPI 2.x: direction not stated)"
    smart = line_in(text, "smart")
    plain = line_in(text, "plain:")
    assert under(plant, "repo", EVENTS) == [
        f"  repo/asyncapi.yaml:{smart}: channel smart/lights {stated}",
        f"  repo/asyncapi.yaml:{plain}: channel plain {stated}",
    ]


def test_a_quoted_asyncapi_2_channel_key_is_decoded_by_the_yaml_escape_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """index-and-masking-edge-cases item 6: a double-quoted key is decoded by the table a
    double-quoted value is read with, so `\\x21`, an escape JSON lacks, is decoded beside the
    `\\/`; the key printed as `smart\\/lights\\x21` when keys were decoded by JSON's rules."""
    text = (
        "asyncapi: 2.6.0\ninfo:\n  title: t\n  version: 1.0.0\nchannels:\n"
        '  "smart\\/lights\\x21":\n    publish:\n      message: {}\n'
    )
    plant = proposal(tmp_path / "plant", capsys, {"repo": {"asyncapi.yaml": text}})
    smart = line_in(text, "smart")
    assert under(plant, "repo", EVENTS) == [
        f"  repo/asyncapi.yaml:{smart}: channel smart/lights! "
        "(AsyncAPI 2.x: direction not stated)"
    ]


@pytest.mark.parametrize(
    "escape",
    ["\\q", "\\UFFFFFFFF", "\\x+1", "\\x 4", "\\u00_4"],
    ids=[
        "unknown-escape",
        "no-such-character",
        "sign-in-digits",
        "space-in-digits",
        "underscore-in-digits",
    ],
)
def test_a_quoted_asyncapi_2_channel_key_whose_escape_does_not_decode_is_listed_as_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], escape: str
) -> None:
    """index-and-masking-edge-cases item 6: a double-quoted key holding an escape the YAML
    table does not know, `\\q`, one whose digits name no character, `\\UFFFFFFFF`, or one
    whose digits are not all hex digits, such as `\\x+1`, which `int` alone reads as 1, is
    listed as written: its backslashes kept and nothing in it decoded, not even the `\\/`
    before the escape. On `\\UFFFFFFFF`, `chr` raises OverflowError on Python 3.11 and 3.12
    and ValueError on 3.13."""
    text = (
        "asyncapi: 2.6.0\ninfo:\n  title: t\n  version: 1.0.0\nchannels:\n"
        f'  "smart\\/lights{escape}":\n    publish:\n      message: {{}}\n'
    )
    plant = proposal(tmp_path / "plant", capsys, {"repo": {"asyncapi.yaml": text}})
    smart = line_in(text, "smart")
    assert under(plant, "repo", EVENTS) == [
        f"  repo/asyncapi.yaml:{smart}: channel smart\\/lights{escape} "
        "(AsyncAPI 2.x: direction not stated)"
    ]


def test_an_asyncapi_document_the_reader_cannot_read_is_named_and_changes_no_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-03"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    document = ws / "orders" / "asyncapi.yaml"
    read = si(capsys, ws, "--tracked-location", str(ws))
    assert len(under(read, "orders", EVENTS)) == 2, read.out  # Guard: the file reads.
    operations = line_of(document, "operations:")
    text = written(document)
    flow = "operations: {publishOrderCreated: {action: send, channel: {$ref: '#/channels/orderCreated'}}}\n"
    document.write_text(
        text[: text.index("operations:")] + flow, encoding="utf-8", newline="\n"
    )
    run = si(capsys, ws, "--tracked-location", str(ws))
    (evidence,) = under(run, "orders", EVENTS)
    assert evidence.startswith(f"  orders/asyncapi.yaml:{operations}: not read: ")
    assert "flow style" in evidence, evidence
    assert "orders: fill event contracts (owner -)" in run.lines
    assert "could not read: 0" in run.lines, run.out
    document.unlink()
    without = si(capsys, ws, "--tracked-location", str(ws))
    assert under(without, "orders", EVENTS) == []
    assert read.code == run.code == without.code == 0, run.out


@pytest.mark.parametrize(
    ("text", "line", "reason"),
    [
        pytest.param(
            replaced(
                "operations:\n  sendMade:\n    action: send\n    channel:\n      $ref: '#/channels/made'\n",
                "operations: {sendMade: {action: send, channel: {$ref: '#/channels/made'}}}\n",
            ),
            8,
            "block mapping",
            id="operations-in-flow-style",
        ),
        pytest.param(
            replaced(
                "info:\n  title: Made events\n  version: 1.0.0\n",
                "info: {title: Made events}\n",
            ),
            2,
            "block mapping",
            id="info-in-flow-style",
        ),
        pytest.param(
            replaced("channels:\n", "channels: &shared\n"),
            5,
            "block mapping",
            id="channels-with-an-anchor",
        ),
        pytest.param(
            replaced("asyncapi: 3.0.0\n", "asyncapi: >\n  3.0.0\n"),
            1,
            "multi-line",
            id="a-multi-line-version",
        ),
        pytest.param(
            replaced("action: send", "action: reply"),
            9,
            "action",
            id="an-action-other-than-send-or-receive",
        ),
        pytest.param(
            replaced("    action: send\n", ""),
            9,
            "action",
            id="an-operation-with-no-action",
        ),
        pytest.param(
            replaced("#/channels/made", "#/components/channels/made"),
            9,
            "$ref",
            id="a-ref-outside-the-channels",
        ),
        pytest.param(
            replaced("#/channels/made", "#/channels/made/messages/m"),
            9,
            "$ref",
            id="a-ref-into-a-channel",
        ),
        pytest.param(
            replaced("asyncapi: 3.0.0", "asyncapi: 1.2.0"),
            1,
            "version",
            id="a-version-that-is-neither-2-nor-3",
        ),
        pytest.param(
            replaced("asyncapi: 3.0.0\n", ""), None, "version", id="no-version"
        ),
        pytest.param(
            ASYNCAPI_3 + "operations:\n  again:\n    action: send\n",
            13,
            "second",
            id="a-second-operations-key",
        ),
        pytest.param(
            replaced(
                "    channel:\n      $ref: '#/channels/made'\n",
                "    channel: {$ref: '#/channels/made'}\n",
            ),
            11,
            "block mapping",
            id="a-channel-in-flow-style",
        ),
        pytest.param(
            replaced(
                "  sendMade:\n    action: send\n    channel:\n      $ref: '#/channels/made'\n",
                "  sendMade: {action: send}\n",
            ),
            9,
            "block mapping",
            id="an-operation-in-flow-style",
        ),
        pytest.param(
            replaced("action: send", "action: &verb send"),
            10,
            "flow style",
            id="an-anchor-on-the-action",
        ),
        pytest.param(
            replaced("    action: send\n", "\taction: send\n"),
            10,
            "tab",
            id="a-tab-indent",
        ),
        pytest.param(
            ASYNCAPI_3.encode() + b"\xff\n", 13, "UTF-8", id="a-document-not-in-utf-8"
        ),
    ],
)
def test_an_asyncapi_document_outside_the_bounded_reader_is_named_with_its_reason(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    text: str | bytes,
    line: int | None,
    reason: str,
) -> None:
    """declared-event-library-sources#TC-03: declared-event-library-sources#AC-03's forms, each one a change to the document
    that the control (the unchanged one, `SENDS_MADE`) reads."""
    run = proposal(tmp_path, capsys, {"repo": {"asyncapi.yaml": text}})
    where = "repo/asyncapi.yaml" if line is None else f"repo/asyncapi.yaml:{line}"
    (evidence,) = under(run, "repo", EVENTS)
    assert evidence.startswith(f"  {where}: not read: "), run.out
    assert reason in evidence, evidence
    assert "repo: fill event contracts (owner -)" in run.lines
    assert run.code == 0 and "could not read: 0" in run.lines, run.out


@pytest.mark.parametrize(
    "name",
    [
        "asyncapi.yaml",
        "asyncapi.yml",
        "asyncapi.json",
        "docs/orders.asyncapi.yaml",
        "docs/orders.asyncapi.yml",
        "docs/orders.asyncapi.json",
    ],
)
def test_an_asyncapi_document_is_found_by_each_of_its_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """declared-event-library-sources#TC-01: the file names of declared-event-library-sources#AC-01, at any depth."""
    if name.endswith(".json"):
        text = package_json(
            asyncapi="3.0.0",
            channels={"made": {"address": "made"}},
            operations={
                "sendMade": {"action": "send", "channel": {"$ref": "#/channels/made"}}
            },
        )
        line = line_in(text, '"sendMade"')
    else:
        text, line = ASYNCAPI_3, 9
    run = proposal(tmp_path, capsys, {"repo": {name: text}})
    assert under(run, "repo", EVENTS) == [
        f"  repo/{name}:{line}: sends made (AsyncAPI 3.0.0)"
    ]
    folders = 1 + name.count("/")
    assert (
        surface_line(run, "repo")
        == f"--- service-index repo: walked {folders} folders, matched 1 file names, read 1 files, hashed 0 files ---"
    )


@pytest.mark.parametrize(
    "name",
    ["asyncapi.txt", "my-asyncapi.yaml", "asyncapi.yaml.bak", "Asyncapi.yaml"],
)
def test_a_file_name_that_is_not_an_asyncapi_name_is_not_matched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """declared-event-library-sources#TC-01: the near misses of the names above, beside a control
    in a folder of its own (a case-folding system holds `Asyncapi.yaml` and `asyncapi.yaml`
    in one folder only once)."""
    files = {name: ASYNCAPI_3, "ctl/asyncapi.yaml": ASYNCAPI_3}
    run = proposal(tmp_path, capsys, {"repo": files})
    assert under(run, "repo", EVENTS) == [
        SENDS_MADE.replace("asyncapi.yaml", "ctl/asyncapi.yaml")
    ]
    assert (
        surface_line(run, "repo")
        == "--- service-index repo: walked 2 folders, matched 1 file names, read 1 files, hashed 0 files ---"
    )


def test_the_asyncapi_reader_reads_its_keys_and_skips_the_rest_wherever_it_sits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-01: what the bounded reader reads is the version, the
    shape of `info`, `operations`, `channels`, and one level of each operation; flow style,
    block scalars and indentless sequences anywhere else are skipped, not a reason to stop."""
    text = (
        "# a comment\n"
        "---\n"
        "asyncapi: '3.0.0'  # quoted, with a comment\n"
        "defaultContentType: application/json\n"
        "servers:\n"
        "  prod: {host: example.test, protocol: kafka}\n"
        "info:\n"
        "  title: Made events\n"
        "  description: |\n"
        "    a block scalar\n"
        "channels:\n"
        "  made:\n"
        "    messages:\n"
        "      made: {payload: {type: string}}\n"
        "operations:\n"
        "  sendMade:\n"
        "    title: A title\n"
        '    action: "send"\n'
        "    channel:\n"
        '      $ref: "#/channels/made"\n'
        "    messages:\n"
        "    - $ref: '#/channels/made/messages/made'\n"
        "    bindings: {kafka: {key: {type: string}}}\n"
        "  takeHeard:\n"
        "    action: receive # a trailing comment\n"
        "    channel:\n"
        "      $ref: '#/channels/heard'\n"
        "components:\n"
        "  messages: [one, two]\n"
    )
    run = proposal(tmp_path, capsys, {"repo": {"asyncapi.yaml": text}})
    assert under(run, "repo", EVENTS) == [
        f"  repo/asyncapi.yaml:{line_in(text, 'sendMade:')}: sends made (AsyncAPI 3.0.0)",
        f"  repo/asyncapi.yaml:{line_in(text, 'takeHeard:')}: receives heard (AsyncAPI 3.0.0)",
    ]
    assert run.code == 0 and "could not read: 0" in run.lines, run.out


def test_asyncapi_json_documents_are_listed_with_their_lines_and_named_when_unread(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-01, #TC-02 and #TC-03 for the JSON form."""
    three = package_json(
        asyncapi="3.0.0",
        info={"title": "t", "version": "1"},
        channels={"made": {"address": "made"}, "heard": {"address": "heard"}},
        operations={
            "sendMade": {"action": "send", "channel": {"$ref": "#/channels/made"}},
            "takeHeard": {"action": "receive", "channel": {"$ref": "#/channels/heard"}},
        },
    )
    two = package_json(
        asyncapi="2.6.0",
        channels={"made": {"publish": {}}, "quiet": {"description": "none"}},
    )
    run = proposal(
        tmp_path,
        capsys,
        {"three": {"asyncapi.json": three}, "two": {"asyncapi.json": two}},
    )
    sends = line_in(three, '"sendMade"')
    receives = line_in(three, '"takeHeard"')
    channel = line_in(two, '"made"')
    assert under(run, "three", EVENTS) == [
        f"  three/asyncapi.json:{sends}: sends made (AsyncAPI 3.0.0)",
        f"  three/asyncapi.json:{receives}: receives heard (AsyncAPI 3.0.0)",
    ]
    assert under(run, "two", EVENTS) == [
        f"  two/asyncapi.json:{channel}: channel made (AsyncAPI 2.x: direction not stated)"
    ]
    # declared-event-library-sources#AC-03: a shape the reader does not read, and a document that is no JSON, are named.
    bad = package_json(asyncapi="3.0.0", operations=["sendMade"])
    broken = '{"asyncapi": "3.0.0",\n'
    run = proposal(
        tmp_path / "bad",
        capsys,
        {"bad": {"asyncapi.json": bad}, "broken": {"asyncapi.json": broken}},
    )
    key = line_in(bad, '"operations"')
    (named,) = under(run, "bad", EVENTS)
    assert named.startswith(f"  bad/asyncapi.json:{key}: not read: "), named
    (named,) = under(run, "broken", EVENTS)
    assert named.startswith("  broken/asyncapi.json:1: not read: "), named
    assert run.code == 0 and "could not read: 0" in run.lines, run.out


def test_an_asyncapi_document_changes_nothing_the_run_writes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-04"""
    runs: dict[str, Run] = {}
    texts: dict[str, str] = {}
    for name in ("with", "without"):
        ws = copy_four_language(tmp_path / name)
        parent_layout(ws)
        if name == "without":
            (ws / "orders" / "asyncapi.yaml").unlink()
        runs[name] = si(capsys, ws, "--tracked-location", str(ws), "--write")
        assert runs[name].code == 0, runs[name].out
        texts[name] = written(map_of(ws))
    # Guard: the first run read the document, the second had none to read.
    assert len(under(runs["with"], "orders", EVENTS)) == 2, runs["with"].out
    assert under(runs["without"], "orders", EVENTS) == []
    for block in (workspace.TEAM_MAP, OVERVIEW):
        assert block_lines(texts["with"], block) == block_lines(texts["without"], block)
    assert "orderCreated" not in texts["with"] and "AsyncAPI" not in texts["with"]


def test_a_dependency_on_a_sibling_package_is_listed_under_the_shared_library_contracts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-05"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    plant_repository(
        ws,
        "models",
        {"package.json": package_json(name="@example/models", version="1")},
    )
    plant_repository(
        ws,
        "web",
        {
            "package.json": package_json(
                name="web", dependencies={"@example/models": "1.0.0"}
            )
        },
    )
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    declared = line_of(ws / "models" / "package.json", '"name"')
    used = line_of(ws / "web" / "package.json", '"@example/models"')
    assert under(run, "web", LIBRARIES) == [
        f"  web/package.json:{used}: depends on @example/models "
        f"(declared by models at models/package.json:{declared})"
    ]
    assert under(run, "models", LIBRARIES) == []  # the control: it depends on nothing
    assert "web: fill shared-library contracts (owner -)" in run.lines


def test_the_fixtures_sibling_dependency_is_listed_under_the_portal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-05: the fixture's own arrangement. The client package
    sits below the root of orders, so orders' Language and Test command stay as they were."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    declared = line_of(ws / "orders" / "clients" / "js" / "package.json", '"name"')
    used = line_of(ws / "portal" / "package.json", '"@example/orders-client"')
    assert under(run, "portal", LIBRARIES) == [
        f"  portal/package.json:{used}: depends on @example/orders-client "
        f"(declared by orders at orders/clients/js/package.json:{declared})"
    ]
    for service in ("orders", "billing", "shipping"):
        assert under(run, service, LIBRARIES) == []
    orders = rows_of(run.out)["orders"]
    assert (orders.language, orders.test_command) == ("Python", "`uv run pytest`")
    assert rows_of(run.out)["portal"].language == "TypeScript"


@pytest.mark.parametrize(
    ("section", "listed_one"),
    [
        ("dependencies", True),
        ("devDependencies", True),
        ("peerDependencies", True),
        ("optionalDependencies", False),
    ],
)
def test_the_three_npm_dependency_sections_are_read_and_no_other(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    section: str,
    listed_one: bool,
) -> None:
    """declared-event-library-sources#TC-05: `dependencies`, `devDependencies` and
    `peerDependencies`; any other section is not read."""
    web = package_json(name="web", **{section: {"@example/models": "1.0.0"}})
    run = proposal(
        tmp_path,
        capsys,
        {
            "models": {"package.json": package_json(name="@example/models")},
            "web": {"package.json": web},
        },
    )
    used = line_in(web, '"@example/models"')
    expected = (
        [
            f"  web/package.json:{used}: depends on "
            "@example/models (declared by models at models/package.json:2)"
        ]
        if listed_one
        else []
    )
    assert under(run, "web", LIBRARIES) == expected
    assert run.code == 0, run.out


def test_evidence_lines_of_every_kind_are_ordered_by_path_then_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-05: the lines come from separate lists (the siblings
    found, and what a source could not read), so the order of the lines is the sort's, not any
    list's: a line that could not be read sits between two that are."""
    reference = '<ProjectReference Include="..\\lib\\src\\Lib.csproj" />'
    project = csproj_text(reference)
    package = package_json(
        name="app",
        dependencies={"@example/models": "1", "@example/ui": "1"},
        devDependencies={"@example/models": "2"},
    )
    run = proposal(
        tmp_path,
        capsys,
        {
            "models": {"package.json": package_json(name="@example/models")},
            "ui": {"package.json": package_json(name="@example/ui")},
            "lib": {"src/Lib.csproj": csproj_text()},
            "app": {
                "a.csproj": project,
                "b.csproj": "<Project>\n",
                "package.json": package,
            },
        },
    )
    found = [line.split(":", 1)[0] for line in under(run, "app", LIBRARIES)]
    assert found == [
        "  app/a.csproj",
        "  app/b.csproj",
        "  app/package.json",
        "  app/package.json",
        "  app/package.json",
    ], run.out
    # The three lines of one file follow its own line order.
    lines = [line for line in under(run, "app", LIBRARIES) if "package.json" in line]
    numbers = [int(line.split(":")[1]) for line in lines]
    assert numbers == sorted(numbers) and len(set(numbers)) == 3, lines


def test_python_names_are_matched_after_pep_503_normalisation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-06"""
    analytics = (
        '[project]\nname = "analytics"\nversion = "1.0"\n'
        "dependencies = [\n"
        '  "Example_Models>=1",\n'
        "  \"requests[security]>=2; python_version >= '3.9'\",\n"
        '  "other.models @ https://example.test/other.whl",\n'
        "]\n"
        "\n[project.optional-dependencies]\n"
        'extra = ["example-models"]\n'
    )
    run = proposal(
        tmp_path,
        capsys,
        {
            "models": {"pyproject.toml": '[project]\nname = "example-models"\n'},
            "others": {"pyproject.toml": '[project]\nname = "Other_Models"\n'},
            "analytics": {"pyproject.toml": analytics},
        },
    )
    assert run.code == 0, run.out
    assert under(run, "analytics", LIBRARIES) == [
        f"  analytics/pyproject.toml:{line_in(analytics, 'Example_Models')}: depends on "
        "Example_Models (declared by models at models/pyproject.toml:2)",
        f"  analytics/pyproject.toml:{line_in(analytics, 'other.models')}: depends on "
        "other.models (declared by others at others/pyproject.toml:2)",
    ]


def test_go_requires_and_dotnet_project_references_are_listed_and_an_outside_project_is_never_opened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-07"""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    plant_repository(ws, "gomodels", {"go.mod": "module example.test/gomodels\n"})
    plant_repository(
        ws, "gocore", {"go.mod": 'module "example.test/gocore" // quoted\n'}
    )
    gomod = (
        "module example.test/goclient\n\ngo 1.22\n\n"
        "require example.test/gomodels v1.0.0\n\n"
        "require (\n"
        "\texample.test/gocore v0.3.0 // indirect\n"
        "\texample.org/third-party v2.0.0\n"
        ")\n\n"
        "replace example.test/gomodels => ../gomodels\n"
    )
    plant_repository(ws, "goclient", {"go.mod": gomod})
    plant_repository(ws, "dotlib", {"src/Lib/Lib.csproj": csproj_text()})
    token = "OUTSIDE-TOKEN-7731"
    write(tmp_path / "outside" / "Outside.csproj", csproj_text(package_id=token))
    inside = '<ProjectReference Include="..\\..\\..\\dotlib\\src\\Lib\\Lib.csproj" />'
    outside = '<ProjectReference Include="..\\..\\..\\..\\outside\\Outside.csproj" />'
    app = csproj_text(inside, outside)
    plant_repository(ws, "dotapp", {"src/App/App.csproj": app})
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert under(run, "goclient", LIBRARIES) == [
        f"  goclient/go.mod:{line_in(gomod, 'require example.test/gomodels')}: depends on "
        "example.test/gomodels (declared by gomodels at gomodels/go.mod:1)",
        f"  goclient/go.mod:{line_in(gomod, 'example.test/gocore v0.3.0')}: depends on "
        "example.test/gocore (declared by gocore at gocore/go.mod:1)",
    ]
    where = "dotapp/src/App/App.csproj"
    assert under(run, "dotapp", LIBRARIES) == [
        f"  {where}:{line_in(app, 'Lib.csproj')}: depends on Lib "
        "(declared by dotlib at dotlib/src/Lib/Lib.csproj)",
        f"  {where}:{line_in(app, 'Outside.csproj')}: {OUTSIDE_LINE}",
    ]
    assert token not in run.out
    # Never opened, never in the exit code: without the second reference the code and the scan
    # surface of dotapp are the same.
    write(ws / "dotapp" / "src" / "App" / "App.csproj", csproj_text(inside))
    control = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == control.code == 0
    assert surface_line(run, "dotapp") == surface_line(control, "dotapp")
    assert len(under(control, "dotapp", LIBRARIES)) == 1


def test_dotnet_names_and_package_references_are_read_by_local_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-07: a `.csproj` declares its PackageId, else its file
    name, and an MSBuild namespace or prefix does not hide an element."""
    prefixed = (
        '<msb:Project xmlns:msb="http://schemas.microsoft.com/developer/msbuild/2003">\n'
        "  <msb:PropertyGroup>\n"
        "    <msb:PackageId>Example.Contracts</msb:PackageId>\n"
        "  </msb:PropertyGroup>\n"
        "</msb:Project>\n"
    )
    app = (
        '<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003">\n'
        "  <ItemGroup>\n"
        '    <PackageReference Include="Example.Contracts" Version="1.0.0" />\n'
        '    <PackageReference Include="Newtonsoft.Json" Version="13.0.3" />\n'
        '    <PackageReference Include="Lib"\n'
        '                      Version="1.0.0" />\n'
        "  </ItemGroup>\n"
        "</Project>\n"
    )
    run = proposal(
        tmp_path,
        capsys,
        {
            "contracts": {"Contracts.csproj": prefixed},
            "lib": {"src/Lib.csproj": csproj_text()},
            "app": {"App.csproj": app},
        },
    )
    assert run.code == 0, run.out
    contracts = line_in(app, "Example.Contracts")
    lib = line_in(app, 'Include="Lib"')
    assert under(run, "app", LIBRARIES) == [
        f"  app/App.csproj:{contracts}: depends on "
        "Example.Contracts (declared by contracts at contracts/Contracts.csproj:3)",
        f"  app/App.csproj:{lib}: depends on Lib (declared by lib at lib/src/Lib.csproj)",
    ]


def test_a_package_id_written_as_an_msbuild_property_falls_back_to_the_file_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-setup-walkthrough-gaps item 7: `$(AssemblyName)` in a PackageId is an MSBuild
    property nothing here resolves, so the project is named by its file, as MSBuild names it
    by default, and a reference to that name still finds it."""
    app = csproj_text('<PackageReference Include="Lib" Version="1.0.0" />')
    run = proposal(
        tmp_path,
        capsys,
        {
            "lib": {"Lib.csproj": csproj_text(package_id="$(AssemblyName)")},
            "app": {"App.csproj": app},
        },
    )
    assert run.code == 0, run.out
    reference = line_in(app, 'Include="Lib"')
    assert under(run, "app", LIBRARIES) == [
        f"  app/App.csproj:{reference}: depends on Lib (declared by lib at lib/Lib.csproj)"
    ]


def test_a_dependency_no_workspace_repository_declares_is_not_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-08, with three more near misses: a name another
    ecosystem declares, a name the same repository declares, and a name only a sibling's
    dependencies hold."""
    run = proposal(
        tmp_path,
        capsys,
        {
            "shop": {
                "package.json": package_json(
                    name="shop", dependencies={"left-pad": "1.3.0"}
                ),
                "pyproject.toml": '[project]\nname = "shop"\ndependencies = ["requests>=2"]\n',
            },
            "pyshared": {"pyproject.toml": '[project]\nname = "shared"\n'},
            "webx": {
                "package.json": package_json(name="webx", dependencies={"shared": "1"})
            },
            "mono": {
                "apps/web/package.json": package_json(
                    name="@example/web", dependencies={"@example/ui": "1"}
                ),
                "packages/ui/package.json": package_json(name="@example/ui"),
            },
        },
    )
    assert run.code == 0, run.out
    for service in ("shop", "webx", "mono", "pyshared"):
        assert under(run, service, LIBRARIES) == [], service
    # The manifests were read: shop's package.json by the Test command read, its pyproject.toml
    # by the new reader.
    assert (
        surface_line(run, "shop")
        == "--- service-index shop: walked 1 folders, matched 2 file names, read 2 files, hashed 1 files ---"
    )


def test_a_sibling_dependency_changes_nothing_the_run_writes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-09"""
    runs: dict[str, Run] = {}
    texts: dict[str, str] = {}
    for name in ("with", "without"):
        ws = copy_four_language(tmp_path / name)
        parent_layout(ws)
        plant_repository(
            ws, "models", {"package.json": package_json(name="@example/models")}
        )
        dependencies = {"@example/models": "1"} if name == "with" else {}
        plant_repository(
            ws,
            "web",
            {"package.json": package_json(name="web", dependencies=dependencies)},
        )
        runs[name] = si(capsys, ws, "--tracked-location", str(ws), "--write")
        assert runs[name].code == 0, runs[name].out
        texts[name] = written(map_of(ws))
    # Guard: the first run listed the dependency, the second had none to list.
    assert len(under(runs["with"], "web", LIBRARIES)) == 1, runs["with"].out
    assert under(runs["without"], "web", LIBRARIES) == []
    for block in (workspace.TEAM_MAP, OVERVIEW):
        assert block_lines(texts["with"], block) == block_lines(texts["without"], block)
    assert "@example/models" not in texts["with"]


def test_a_csproj_holding_a_doctype_is_named_not_read_and_never_parsed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-10: (a). The planted dependent names the entity's text,
    so a parse that expanded the entity would match it and print it."""
    planted = "PLANTED-ENTITY-TEXT"
    entity = (
        '<?xml version="1.0"?>\n'
        f'<!DOCTYPE Project [<!ENTITY x "{planted}">]>\n'
        '<Project Sdk="Microsoft.NET.Sdk">\n'
        "  <PropertyGroup>\n"
        "    <PackageId>&x;</PackageId>\n"
        "  </PropertyGroup>\n"
        "</Project>\n"
    )
    dependent = csproj_text(f'<PackageReference Include="{planted}" Version="1" />')
    files = {
        "lib": {"Lib.csproj": entity},
        "app": {"App.csproj": dependent},
    }
    run = proposal(tmp_path / "plant", capsys, files)
    (evidence,) = under(run, "lib", LIBRARIES)
    doctype = line_in(entity, "<!DOCTYPE")
    assert evidence.startswith(f"  lib/Lib.csproj:{doctype}: not read: "), evidence
    assert "DOCTYPE" in evidence, evidence
    assert under(run, "app", LIBRARIES) == []
    assert planted not in run.out
    # Control: the same file without its DOCTYPE and entity is read, so the dependent matches.
    plain = entity.replace(f'<!DOCTYPE Project [<!ENTITY x "{planted}">]>\n', "")
    plain = plain.replace("&x;", planted)
    control = proposal(
        tmp_path / "control", capsys, {**files, "lib": {"Lib.csproj": plain}}
    )
    assert len(under(control, "app", LIBRARIES)) == 1
    assert planted in control.out
    # The exit code is the one the same workspace gives without the file.
    without = proposal(tmp_path / "without", capsys, {"app": files["app"]})
    assert run.code == without.code == 0, run.out


@pytest.mark.parametrize("version", ["3", "2"])
def test_a_control_character_in_a_channel_name_is_listed_as_unprintable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], version: str
) -> None:
    """declared-event-library-sources#TC-10: (b). The 0x1B byte is never printed, and a name
    outside ASCII is printed as every listed value is."""
    two = (
        "asyncapi: 2.6.0\ninfo:\n  title: t\n  version: 1.0.0\nchannels:\n"
        "  made:\n    publish:\n      message: {}\n"
    )
    for label, name in (("escape", f"made{ESCAPE}x"), ("accent", "café")):
        text = (
            two.replace("  made:", f"  {name}:")
            if version == "2"
            else replaced("channels/made'", f"channels/{name}'")
        )
        run = proposal(tmp_path / label, capsys, {"repo": {"asyncapi.yaml": text}})
        (evidence,) = under(run, "repo", EVENTS)
        assert run.out.isascii() and run.code == 0, run.out
        if label == "escape":
            assert ESCAPE not in run.out
            assert evidence.endswith(": unprintable value"), evidence
        else:
            assert " caf? " in evidence, evidence


@pytest.mark.parametrize(
    ("manifest", "text", "line"),
    [
        pytest.param(
            "package.json",
            '{"name": "repo", "dependencies": ["a"]}\n',
            1,
            id="npm-dependencies-not-an-object",
        ),
        pytest.param("package.json", '{"name": 1}\n', 1, id="npm-name-not-a-string"),
        pytest.param(
            "pyproject.toml",
            "[project\nname = 'repo'\n",
            None,
            id="toml-that-does-not-parse",
        ),
        pytest.param(
            "pyproject.toml",
            '[project]\nname = "repo"\ndependencies = "requests"\n',
            3,
            id="pep-621-dependencies-not-a-list",
        ),
        pytest.param(
            "pyproject.toml",
            '[project]\nname = "repo"\ndependencies = [1]\n',
            3,
            id="pep-621-dependency-not-a-string",
        ),
        pytest.param(
            "pyproject.toml",
            '[project]\nname = "repo"\ndependencies = [">=1"]\n',
            3,
            id="a-requirement-with-no-name",
        ),
        pytest.param("go.mod", 'module "example.test/repo\n', 1, id="go-open-quote"),
        pytest.param(
            "go.mod",
            "module example.test/repo\nrequire (\n\texample.test/a v1.0.0\n",
            2,
            id="go-block-never-closed",
        ),
        pytest.param(
            "go.mod",
            "module example.test/repo\nrequire example.test/a\n",
            2,
            id="go-require-with-no-version",
        ),
        pytest.param(
            "go.mod",
            "module example.test/repo\nmodule example.test/other\n",
            2,
            id="go-second-module-line",
        ),
        pytest.param(
            "repo.csproj", "<Project>\n  <ItemGroup>\n", 2, id="xml-never-closed"
        ),
        pytest.param(
            "repo.csproj",
            csproj_text(package_id="one").replace(
                "  </PropertyGroup>\n",
                "    <PackageId>two</PackageId>\n  </PropertyGroup>\n",
            ),
            5,
            id="two-package-ids",
        ),
        pytest.param(
            "repo.csproj",
            csproj_text().replace("<Project ", "<!doctype x><Project "),
            1,
            id="a-doctype-in-any-case",
        ),
    ],
)
def test_a_manifest_that_cannot_be_read_is_named_and_changes_no_exit_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    manifest: str,
    text: str,
    line: int | None,
) -> None:
    """declared-event-library-sources#TC-10: declared-event-library-sources#AC-04's manifests that cannot be parsed, one line
    each, report-only."""
    run = proposal(tmp_path, capsys, {"repo": {manifest: text}})
    where = f"repo/{manifest}" if line is None else f"repo/{manifest}:{line}"
    (evidence,) = under(run, "repo", LIBRARIES)
    assert evidence.startswith(f"  {where}: not read: "), run.out
    assert run.code == 0 and "could not read: 0" in run.lines, run.out


def test_a_nested_package_json_that_is_no_json_is_named_while_a_root_one_keeps_its_own_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-10: the Test command read opens the root package.json
    and reports it under `could not read` (exit 2, as before); the new reader adds no second
    line for it. A package.json that read never opens gets its own report-only line."""
    root = proposal(
        tmp_path / "root", capsys, {"repo": {"package.json": "{not json\n"}}
    )
    assert root.code == 2, root.out
    assert [
        line for line in root.lines if "package.json" in line and "could not" in line
    ] == ["repo/package.json:1: could not measure: the file is not valid JSON"]
    assert under(root, "repo", LIBRARIES) == []
    nested = proposal(
        tmp_path / "nested",
        capsys,
        {
            "repo": {
                "pyproject.toml": '[project]\nname = "repo"\n',
                "sub/package.json": "{not json\n",
            }
        },
    )
    assert nested.code == 0, nested.out
    (evidence,) = under(nested, "repo", LIBRARIES)
    assert evidence == "  repo/sub/package.json:1: not read: the file is not valid JSON"


def test_go_mod_lines_are_read_with_their_comments_and_quotes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-07: the go.mod forms the line reader reads, and the
    blocks of other directives it skips."""
    gomod = (
        "// a comment above the module\n"
        'module "example.test/client" // trailing\n\n'
        "go 1.22\n"
        "toolchain go1.22.1\n\n"
        "replace (\n"
        "\texample.test/core => ../core\n"
        ")\n\n"
        "require (\n"
        '\t"example.test/core" v1.0.0 // indirect\n'
        "\t`example.test/util` v1.1.0\n"
        ")\n"
        "exclude example.test/core v0.9.0\n"
    )
    run = proposal(
        tmp_path,
        capsys,
        {
            "core": {"go.mod": "module example.test/core\n"},
            "util": {"go.mod": "module example.test/util\n"},
            "client": {"go.mod": gomod},
        },
    )
    assert run.code == 0, run.out
    core = line_in(gomod, '"example.test/core" v1.0.0')
    util = line_in(gomod, "example.test/util")
    assert under(run, "client", LIBRARIES) == [
        f"  client/go.mod:{core}: depends on "
        "example.test/core (declared by core at core/go.mod:1)",
        f"  client/go.mod:{util}: depends on "
        "example.test/util (declared by util at util/go.mod:1)",
    ]
    assert under(run, "core", LIBRARIES) == []


def test_a_repository_index_built_with_its_five_fields_has_no_evidence() -> None:
    """declared-event-library-sources#NFR-03 and the data model: the fields the listed-only
    sources add come after the original five and each has a default, so a construction that
    names only the original five still works."""
    names = [item.name for item in dataclasses.fields(service_index.RepositoryIndex)]
    assert names[:5] == ["repository", "found", "listed", "unread", "surface"]
    assert len(names) > 5
    assert all(
        item.default is not dataclasses.MISSING
        or item.default_factory is not dataclasses.MISSING
        for item in dataclasses.fields(service_index.RepositoryIndex)[5:]
    )
    index = service_index.RepositoryIndex(
        workspace.Repository("repo", Path("repo")),
        (),
        (),
        (),
        service_index.Surface(0, 0, 0),
    )
    assert service_index.merge((), (index,)).rows[0].service == "repo"
    assert all(getattr(index, name) == () for name in names[5:])


def test_a_source_that_resolves_outside_is_listed_as_outside_never_opened_and_a_read_file_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#NFR-01: an AsyncAPI document and a manifest that are links
    out of the workspace are never opened: the line is report-only, and the token is never
    printed. The manifest is a `package.json`, a read file, so since team-map-provenance#CH-05
    and team-map-provenance#CH-12 the digest step lists it once under `could not read`, in
    place of its report-only line, and the run exits 2."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    before = si(capsys, ws, "--tracked-location", str(ws))
    outside = tmp_path / "leak"
    write(outside / "events.yaml", ASYNCAPI_3.replace("made", "leaked-token"))
    write(
        outside / "package.json",
        package_json(name="leaked-token", dependencies={"@example/orders-client": "1"}),
    )
    try:
        (ws / "shipping" / "leak.asyncapi.yaml").symlink_to(outside / "events.yaml")
        (ws / "billing" / "src" / "package.json").symlink_to(outside / "package.json")
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert f"  shipping/leak.asyncapi.yaml: {OUTSIDE_LINE}" in under(
        run, "shipping", EVENTS
    )
    assert under(run, "billing", LIBRARIES) == []
    assert run_section(run, "could not read") == [
        f"billing/src/package.json: could not measure: {OUTSIDE_LINE}"
    ]
    assert "leaked-token" not in run.out
    assert (before.code, run.code) == (0, 2)


def test_a_manifest_nested_past_the_parsers_limits_is_named_and_the_run_goes_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """declared-event-library-sources#TC-10: `tomllib` and `json` raise RecursionError on a
    document nested past the interpreter's limit. Left uncaught it ends the run with a
    traceback, and no exit code may follow from these files (declared-event-library-sources#NFR-03): each is one `not read`
    line. The same repository without them gives the same exit code (the control)."""
    depth = 1_000_000
    nested = "[" * depth + "]" * depth
    with pytest.raises(RecursionError):  # the premise, on the Python that runs the test
        json.loads(nested)
    files = {
        "pyproject.toml": f"[project]\nname = 'repo'\ndependencies = {nested}\n",
        "sub/package.json": '{"dependencies": {"a": ' + nested + "}}\n",
    }
    run = proposal(tmp_path / "plant", capsys, {"repo": files})
    toml, package = under(run, "repo", LIBRARIES)
    assert toml == "  repo/pyproject.toml: not read: the file is not valid TOML"
    assert package.startswith("  repo/sub/package.json: not read: "), package
    control = proposal(tmp_path / "control", capsys, {"repo": {"go.mod": "module x\n"}})
    assert run.code == control.code == 0, run.out


def text_of(*lines: str) -> str:
    """The lines as the text of a file, each ended by a newline."""
    return "".join(f"{line}\n" for line in lines)


@pytest.mark.parametrize(
    ("pyproject", "expected"),
    [
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                '  "alpha>=1",',
                '  "beta>=2",',
                "]",
            ),
            [("alpha", 4), ("beta", 5)],
            id="double-quoted",
        ),
        pytest.param(
            text_of(
                "[project]",
                "name = 'demo'",
                "dependencies = [",
                "  'alpha>=1',",
                "  \"beta>=2\", 'gamma>=3',",
                "]",
            ),
            [("alpha", 4), ("beta", 5), ("gamma", 5)],
            id="single-quoted-and-two-to-a-line",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                '  "alpha>=1",',
                '  "alpha>=1",',
                '  "beta>=2",',
                '  "alpha>=1",',
                "]",
            ),
            [("alpha", 4), ("alpha", 4), ("beta", 6), ("alpha", 7)],
            id="a-repeated-requirement",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                '  "alpha>=1",',
                '  "\\u0062eta>=2",',
                '  "gamma>=3; platform_machine == \\"x86_64\\"",',
                '  "delta>=4",',
                "]",
            ),
            [("alpha", 4), ("beta", None), ("gamma", None), ("delta", 7)],
            id="a-toml-escape-spells-the-requirement-differently",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                '  # pinned to "alpha>=1" until the fix ships',
                '  "alpha>=1",',
                "]",
            ),
            [("alpha", 4)],
            id="a-comment-above-the-real-line",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                'description = "alpha>=1"',
                "dependencies = [",
                '  "alpha>=1",',
                "]",
            ),
            [("alpha", 5)],
            id="the-same-text-above-the-dependencies-key",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                '  # "beta>=2" was dropped',
                '  "alpha>=1",',
                '  "beta>=2",',
                "]",
            ),
            [("alpha", 5), ("beta", 6)],
            id="a-comment-above-the-last-answer",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                "  \"alpha>=1; python_version < '3.9'\",",
                "  'beta>=2; sys_platform == \"win32\"',",
                '  "alpha>=1",',
                "]",
            ),
            [("alpha", 4), ("beta", 5), ("alpha", 6)],
            id="markers-quoted-the-other-way-and-a-requirement-that-starts-another",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                "  # the marker 'alpha>=1; python_version < ' is cut short here",
                "  \"alpha>=1; python_version < '3.9'\",",
                "]",
            ),
            [("alpha", 5)],
            id="a-comment-that-holds-only-the-start-of-a-requirement-with-a-quote",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                '  """alpha>=1; python_version >= "3.9" """,',
                '  "beta>=2",',
                "]",
            ),
            [("alpha", 4), ("beta", 5)],
            id="quotes-inside-a-multi-line-string",
        ),
        pytest.param(
            text_of(
                "[project]",
                'name = "demo"',
                "dependencies = [",
                "  # it's \"alpha>=1\" and that's all",
                '  "alpha>=1",',
                "]",
            ),
            [("alpha", 4)],
            id="apostrophes-around-a-quoted-text-in-a-comment",
        ),
    ],
)
def test_a_requirement_is_read_at_the_first_line_from_the_last_answer_that_spells_it(
    tmp_path: Path, pyproject: str, expected: list[tuple[str, int | None]]
) -> None:
    """declared-event-library-sources#TC-06: the line of a requirement is the first line, from
    the line of the last answer on (the `dependencies` key's before any), that holds it between
    two quotes. A comment line counts, a requirement repeated one line after itself gets that
    line again, and one a TOML escape spells differently from the file has none. Each row is a
    table and the lines the reader answered while it searched the table line by line, written
    out: the lookup that replaced that search answers the same. Some rows are there for a
    lookup built differently. `a-repeated-requirement`, `a-comment-above-the-last-answer` and
    `the-same-text-above-the-dependencies-key` break one that forgets the cursor or moves it
    wrongly; `quotes-inside-a-multi-line-string` and `apostrophes-around-a-quoted-text-in-a-comment`
    break one that lists only the `"..."` and `'...'` runs of each line; and
    `a-comment-that-holds-only-the-start-of-a-requirement-with-a-quote` breaks one that takes
    the start of a text for the text."""
    source = pyproject.splitlines()
    for name, line in expected:
        assert line is None or name in source[line - 1], f"{name} is not on line {line}"
    index = one_repository(tmp_path, {"pyproject.toml": pyproject})
    assert [(item.name, item.line) for item in index.dependencies] == expected


def _escaped_table(ws: Path, count: int) -> Callable[[], service_index.RepositoryIndex]:
    """A repository whose pyproject table holds `count` requirements written with a TOML
    escape and one plain one after them, and the read of it."""
    escaped = [f'  "\\u0062ar-{number}>=1",' for number in range(count)]
    pyproject = text_of(
        "[project]",
        'name = "big"',
        "dependencies = [",
        *escaped,
        '  "plain-last>=1",',
        "]",
    )
    assert '"bar-0>=1"' not in pyproject  # the plant is spelled with the escape
    write(ws / "repo" / "pyproject.toml", pyproject)
    git_init(ws / "repo")
    return lambda: service_index.index_repository(
        ws, workspace.Repository("repo", ws / "repo")
    )


def test_a_table_of_escaped_requirements_is_read_in_seconds(tmp_path: Path) -> None:
    """declared-event-library-sources#TC-06: a requirement written with a TOML escape is
    spelled in no line of the file, and the search for it ran to the end of the table before
    the search for the next began, so a table of N of them cost N squared. The time is the
    reader's alone: the files are written before it starts. The last requirement is plain, and
    is found at its own line after every lookup before it found nothing."""
    count = 20_000
    read = _escaped_table(tmp_path / "ws", count)
    start = time.perf_counter()
    index = read()
    elapsed = time.perf_counter() - start
    # The bound is wide on purpose: the search this replaced took minutes on this table, so
    # 5 s still tells the two apart by a wide margin, and a slow or busy machine does not
    # turn the case red.
    assert elapsed < 5.0, f"read in {elapsed:.1f} s"
    assert [item.name for item in index.dependencies] == [
        *(f"bar-{number}" for number in range(count)),
        "plain-last",
    ]
    assert [item.line for item in index.dependencies] == [*([None] * count), 4 + count]
    assert index.not_read == () and index.unread == ()

    report_doubling(
        "service_index.index_repository on escaped requirements",
        measure_doubling(
            lambda size: _escaped_table(tmp_path / f"ws{size}", size), count
        ),
        5.0,
    )


@pytest.mark.parametrize(
    "opening",
    [
        pytest.param("require (", id="spaced"),
        pytest.param("require(", id="no-space"),
        pytest.param("require( // direct", id="no-space-with-a-comment"),
    ],
)
def test_a_go_require_block_is_read_whether_or_not_its_parenthesis_has_a_space(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], opening: str
) -> None:
    """declared-event-library-sources#TC-07: Go's own lexer reads `(` and `)` as tokens of
    their own, so `require(` opens the block `require (` opens, and a `require` line after the
    `)` that closes it is read as the line it is. The spaced form is the control, and the lines
    under it are the lines every form must give."""
    gomod = text_of(
        "module example.test/client",
        "",
        opening,
        "\texample.test/core v1.0.0 // indirect",
        "\texample.test/util v1.1.0",
        ")",
        "require example.test/other v2.0.0",
    )
    run = proposal(
        tmp_path,
        capsys,
        {
            "core": {"go.mod": "module example.test/core\n"},
            "util": {"go.mod": "module example.test/util\n"},
            "other": {"go.mod": "module example.test/other\n"},
            "client": {"go.mod": gomod},
        },
    )
    assert run.code == 0, run.out
    assert under(run, "client", LIBRARIES) == [
        f"  client/go.mod:{line_in(gomod, 'example.test/core v1.0.0')}: depends on "
        "example.test/core (declared by core at core/go.mod:1)",
        f"  client/go.mod:{line_in(gomod, 'example.test/util v1.1.0')}: depends on "
        "example.test/util (declared by util at util/go.mod:1)",
        f"  client/go.mod:{line_in(gomod, 'require example.test/other')}: depends on "
        "example.test/other (declared by other at other/go.mod:1)",
    ]


@pytest.mark.parametrize(
    "block",
    [
        pytest.param(("require(example.test/core v1.0.0)",), id="no-space-on-one-line"),
        pytest.param(("require (example.test/core v1.0.0)",), id="spaced-on-one-line"),
        pytest.param(
            ("require (", "\texample.test/core v1.0.0)", ")"),
            id="a-closing-parenthesis-on-a-requirement",
        ),
    ],
)
def test_a_go_require_with_a_parenthesis_on_its_own_line_is_named_as_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], block: tuple[str, ...]
) -> None:
    """declared-event-library-sources#TC-07 and #NFR-03: `go` rejects these forms. Its grammar
    is `"require" ( RequireSpec | "(" newline { RequireSpec } ")" newline )`, and its parser
    takes a `(` that is followed by anything but the end of the line, and a `)` that is not
    first on a line, as ordinary tokens of that line, which then holds more than a module path
    and a version (`usage: require module/path v1.2.3`). So the reader names the file as not
    read, as it does any require line that does not parse, and lists nothing from it: before,
    the first form was passed over unnamed and the other two read a path with a parenthesis
    in it. The same dependency written without parentheses is listed (the control)."""
    gomod = text_of("module example.test/client", "", *block)
    siblings = {"core": {"go.mod": "module example.test/core\n"}}
    run = proposal(
        tmp_path / "plant", capsys, {**siblings, "client": {"go.mod": gomod}}
    )
    assert under(run, "client", LIBRARIES) == [
        f"  client/go.mod:{line_in(gomod, 'example.test/core')}: not read: "
        "a require line that does not parse"
    ]
    assert run.code == 0 and "could not read: 0" in run.lines, run.out
    plain = text_of(
        "module example.test/client", "", "require example.test/core v1.0.0"
    )
    control = proposal(
        tmp_path / "control", capsys, {**siblings, "client": {"go.mod": plain}}
    )
    assert under(control, "client", LIBRARIES) == [
        f"  client/go.mod:{line_in(plain, 'require example.test/core')}: depends on "
        "example.test/core (declared by core at core/go.mod:1)"
    ]


# --- team-map-on-demand-lookup: the map file and the pointer ---------------------------------
#
# `--write` puts the table and the overview into the tracked location's map file,
# `.ai/team-map.md`, and a pointer into its `AGENTS.md`: a `team-map` block that holds no table.
# A case that needs the old layout writes a literal one with `service_index`'s markers, or runs
# on B0O, the three-service fixture given `to_old_layout` (team-map-on-demand-lookup#R1). Sizes
# are read by the file their line names (team-map-on-demand-lookup#R14).

DELIMITER_ROW = "|---|---|---|---|---|---|---|"
WRITTEN_DELIMITER_ROW = DELIMITER_ROW + "---|"
# The rows the landing base writes for FL, in its order: a literal old layout's table.
FL_ROWS = (
    "| billing | - | C# | billing/AGENTS.md | `dotnet test` | BillingApi@v1 | - |",
    "| orders | - | Python | orders/AGENTS.md | `uv run pytest` | orders-api@v1 | - |",
    "| portal | - | TypeScript | portal/AGENTS.md | `npm test` | portal-api@v3 | - |",
    "| shipping | - | Go | shipping/AGENTS.md | `make test` | ShippingApi@v2 | - |",
)
# The same rows as this release writes them from an earlier release's table: each row's bytes,
# and its Clone URL cell, empty, appended after its last (team-project-collaboration, design
# C1). The fixture's services have no remote.
EMPTY_CLONE_CELL = " - |"
WRITTEN_FL_ROWS = tuple(row + EMPTY_CLONE_CELL for row in FL_ROWS)
# The bytes over the limit a refusal gives: the bytes to cut (team-map-on-demand-lookup#R8).
OVER_RE = re.compile(r"(?P<over>[0-9]+) bytes? over")
# The requirement's case past the room: refused even with only the pointer to add.
PAST_THE_ROOM = 32700
TITLE = "# AGENTS.md\n\n"


def map_of(tracked: Path) -> Path:
    """The map file of the tracked location `tracked` (team-map-on-demand-lookup#D-07)."""
    return tracked / MAP_FILE


def padded(path: Path, size: int) -> None:
    """Write `path` as `TITLE` and a line of `x`, `size` bytes in all."""
    write(path, f"{TITLE}{'x' * (size - len(TITLE) - 1)}\n")
    assert path.stat().st_size == size


def size_line(lines: Sequence[str], name: str) -> str:
    """The one printed line that starts `<name>: ` and gives a size in bytes."""
    found = [
        line
        for line in lines
        if line.startswith(f"{name}: ") and SIZE_RE.search(line) is not None
    ]
    assert len(found) == 1, f"{name}: size lines {found} in {list(lines)}"
    return found[0]


def size_in(line: str) -> int:
    """The size a size line gives, its first `<n> bytes`."""
    match = SIZE_RE.search(line)
    assert match is not None, line
    return int(match["size"])


def over_in(line: str) -> int | None:
    """The bytes over the limit a refusal line gives, or None when it gives none."""
    match = OVER_RE.search(line)
    return None if match is None else int(match["over"])


def stop_line(run: Run) -> str:
    """The run's one could-not-measure line."""
    found = [line for line in run.lines if "could not measure" in line]
    assert len(found) == 1, run.out
    return found[0]


def pointer_lines(text: str) -> list[str]:
    """The pointer of a written `AGENTS.md`: its one `team-map` block, which holds no table."""
    lines = block_lines(text, workspace.TEAM_MAP)
    assert not [line for line in lines if line.lstrip().startswith("|")], lines
    return lines


def services_named(pointer: Sequence[str]) -> list[str]:
    """The services a pointer's `Services:` line names, in its order."""
    (line,) = [line for line in pointer if line.startswith("Services: ")]
    return line.removeprefix("Services: ").split(", ")


def si_caught(
    capsys: pytest.CaptureFixture[str], ws: Path | str, *flags: str
) -> tuple[Run, str]:
    """`si`, and its stderr. A parser that refuses a flag exits through `SystemExit`, whose code
    is kept, so a case reads what was printed rather than ending at argparse."""
    try:
        code = main(["service-index", "--workspace", str(ws), *flags])
    except SystemExit as stopped:
        code = stopped.code if isinstance(stopped.code, int) else -1
    captured = capsys.readouterr()
    return Run(code, captured.out), captured.err


def fl_with_map_folder(tmp_path: Path, layout: str = "parent") -> tuple[Path, Path]:
    """FL in `layout` with its tracked location's `.ai/` made, as a scaffolded tracked location
    has one; the workspace and the tracked location."""
    ws = copy_four_language(tmp_path)
    tracked = parent_layout(ws) if layout == "parent" else specs_layout(ws)
    (tracked / ".ai").mkdir()
    return ws, tracked


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_write_puts_the_table_in_the_map_file_and_the_pointer_in_agents_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-on-demand-lookup#TC-01: the map file holds its title, the table and the
    overview; `AGENTS.md` the pointer and no overview; the map file's size line comes before
    `AGENTS.md`'s, the last line; no other file changes but the workspace folder's `CLAUDE.md`,
    which takes the team block in both layouts (team-project-collaboration, design C1)."""
    ws, tracked = fl_with_map_folder(tmp_path, layout)
    location = PARENT_LOCATION if layout == "parent" else SPECS_LOCATION
    before = snapshot(ws, skip=tracked / ".git")
    run = si(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert run.code == 0, run.out
    agents, map_file = tracked / "AGENTS.md", map_of(tracked)
    text = written(map_file)
    assert text.splitlines()[0].startswith("# "), text
    team = [line for line in block_lines(text, workspace.TEAM_MAP) if line.strip()]
    assert team[1:5] == [
        "## Team map",
        location,
        WRITTEN_HEADER_ROW,
        WRITTEN_DELIMITER_ROW,
    ], team
    assert len(team) == 6 + len(SERVICES), team
    assert sorted(rows_of(text)) == sorted(SERVICES)
    assert text.index(TEAM_MAP_END) < text.index(block_lines(text, OVERVIEW)[0])
    pointer = pointer_lines(written(agents))
    assert [line for line in pointer if line.strip()][1:3] == ["## Team map", location]
    assert sorted(services_named(pointer)) == sorted(SERVICES)
    assert OVERVIEW_BEGIN not in written(agents)
    shown_agents = agents.relative_to(ws).as_posix()
    shown_map = map_file.relative_to(ws).as_posix()
    assert (
        run.lines[-1] == f"{shown_agents}: {agents.stat().st_size} bytes after writing"
    )
    map_line = size_line(run.lines, shown_map)
    assert map_line == f"{shown_map}: {map_file.stat().st_size} bytes after writing"
    after = snapshot(ws, skip=tracked / ".git")
    changed = {path for path, digest in after.items() if before.get(path) != digest}
    assert changed == {shown_agents, shown_map, "CLAUDE.md"}
    assert set(before) <= set(after)
    if layout == "specs":
        assert not (ws / "AGENTS.md").exists() and not (ws / MAP_FILE).exists()


def test_a_second_write_merges_from_the_map_file_and_keeps_the_teams_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-03: the merge reads the team's table from the map file, as
    multi-service-specs#TC-441 pins it on the block: a team value stays, a cleared cell is
    filled again, a moved declaration is reported, and an unchanged row keeps its bytes."""
    ws, _ = fl_with_map_folder(tmp_path)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    map_file = map_of(ws)
    set_cell(map_file, "orders", "Owner", "team-orders")
    set_cell(map_file, "portal", "Produces", "-")
    untouched = {
        service: row.text
        for service, row in rows_of(written(map_file)).items()
        if service in ("billing", "shipping")
    }
    openapi = ws / "orders" / "openapi.yaml"
    edit(openapi, "version: v1", "version: v2")
    # The first write records orders-api@v1 as the kit's, which follows its source; without the
    # block the cell is the team's, kept and reported (team-map-provenance#AC-04 row 2).
    without_block(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    rows = rows_of(written(map_file))
    assert (rows["orders"].owner, rows["orders"].produces) == (
        "team-orders",
        ("orders-api@v1",),
    )
    assert rows["portal"].produces == ("portal-api@v3",)
    where = f"orders/openapi.yaml:{line_of(openapi, 'info:')}"
    assert (
        f"orders: Produces kept as orders-api@v1; {where} reads orders-api@v2"
        in run.lines
    ), run.out
    assert {service: rows[service].text for service in untouched} == untouched


@pytest.mark.parametrize("row", list("abcdefg"))
def test_write_makes_the_map_files_folder_only_after_every_check_passed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-on-demand-lookup#TC-04 (R2): FL has no `.ai/` at the workspace level. A run that
    writes the map file makes it and says so in its own line, named as every printed path is;
    a refused run (c, d), a `.ai` that is no folder or leads outside (e, f) and a dry run (g)
    make nothing and change nothing; in row f that includes the folder the link leads to, which
    the snapshot never enters (team-map-lookup-follow-ups#CR-04)."""
    ws = copy_four_language(tmp_path)
    tracked = specs_layout(ws) if row == "b" else parent_layout(ws)
    folder = tracked / ".ai"
    outside = tmp_path / "outside"
    assert not folder.exists()
    flags = ["--tracked-location", str(tracked), "--write"]
    if row == "c":
        padded(ws / "AGENTS.md", PAST_THE_ROOM)
    elif row == "d":
        (ws / ".gitignore").write_text("/*/\n!/.specs/\n", encoding="utf-8")
    elif row == "e":
        write(folder, "not a folder\n")
    elif row == "f":
        outside.mkdir()
        _link_to(folder, outside)
    elif row == "g":
        flags.remove("--write")
    before = snapshot(ws)
    run = si(capsys, ws, *flags)
    if row in "ab":
        assert run.code == 0, run.out
        assert f"created {folder.relative_to(ws).as_posix()}" in run.lines, run.out
        assert map_of(tracked).is_file()
        assert pointer_lines(written(tracked / "AGENTS.md"))
        return
    if row == "g":
        assert run.code == 0, run.out
        assert snapshot(ws) == before and not folder.exists()
        assert not [line for line in run.lines if line.startswith("created ")]
        return
    assert run.code == 2, run.out
    assert snapshot(ws) == before
    assert not [line for line in run.lines if line.startswith("created ")], run.out
    if row == "c":
        assert not folder.exists()
        assert size_in(size_line(run.lines, "AGENTS.md")) >= service_index.SIZE_LIMIT
    elif row == "d":
        assert not folder.exists()
        stop = stop_line(run)
        assert MAP_FILE.as_posix() in stop and "ignores" in stop, stop
    elif row == "e":
        assert folder.is_file()
        assert stop_line(run).startswith(".ai: could not measure: "), run.out
    else:
        assert workspace.is_link(folder)
        assert stop_line(run).startswith(".ai: could not measure: "), run.out
        assert list(outside.iterdir()) == []


def test_the_pointer_takes_the_place_of_an_overview_with_no_team_map_beside_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-05 (R12): an `AGENTS.md` holding an overview block with two
    lines of team text right against it and no `team-map` block. The overview leaves for the
    map file, the pointer stands where it stood, and every team line is kept in order."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    team_text = ["Team text against the block.", "More team text."]
    overview = [
        service_index.OVERVIEW_BEGIN,
        "## Workspace overview",
        "- a stale line",
        service_index.OVERVIEW_END,
    ]
    original = ["# AGENTS.md", "", "Rules the team wrote.", "", *team_text, *overview]
    original += ["", "Team text after."]
    write(agents, "\n".join(original) + "\n")
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    text = written(agents)
    assert OVERVIEW_BEGIN not in text and "- a stale line" not in text
    assert block_lines(written(map_of(ws)), OVERVIEW)
    lines = text.splitlines()
    pointer = pointer_lines(text)
    begin = lines.index(pointer[0])
    assert lines[begin - 2 : begin] == team_text, lines
    rest = iter(lines)
    assert all(line in rest for line in original if line not in overview), lines


def test_the_dry_run_proposes_the_map_then_the_pointer_and_both_sizes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-06: nothing written; the table first, which `rows_of`
    reads (R21), then the overview, then the pointer; the map file's would-be size, and
    `AGENTS.md`'s right before the per-file lines the dry run ends with (R14;
    team-project-collaboration design C3, AC-31)."""
    ws, _ = fl_with_map_folder(tmp_path)
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert snapshot(ws) == before
    assert sorted(rows_of(run.out)) == sorted(SERVICES)
    lines = run.lines
    assert lines[0] == service_index.TEAM_MAP_BEGIN, lines[0]
    team_end = lines.index(TEAM_MAP_END)
    overview = next(
        at for at, line in enumerate(lines) if line.startswith(OVERVIEW_BEGIN)
    )
    overview_end = lines.index(OVERVIEW_END)
    pointer = next(
        at
        for at in range(overview_end, len(lines))
        if lines[at].startswith(TEAM_MAP_BEGIN)
    )
    assert team_end < overview < overview_end < pointer
    pointer_end = lines.index(TEAM_MAP_END, pointer)
    assert not [line for line in lines[pointer:pointer_end] if line.startswith("|")]
    map_line = size_line(lines, MAP_FILE.as_posix())
    assert "would be" in map_line and lines.index(map_line) < len(lines) - 1
    assert file_report(run) == [
        "CLAUDE.md: changes",
        f"{MAP_FILE.as_posix()}: changes",
        "AGENTS.md: changes",
    ], run.out
    lines = before_file_report(run)
    assert lines[-1] == size_line(lines, "AGENTS.md") and "would be" in lines[-1]


def test_the_dry_run_runs_no_size_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-07: past the limit, the dry run still exits 0 and writes
    nothing; the size check runs only with `--write`."""
    ws, _ = fl_with_map_folder(tmp_path)
    padded(ws / "AGENTS.md", PAST_THE_ROOM)
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert snapshot(ws) == before
    assert size_in(size_line(run.lines, "AGENTS.md")) >= service_index.SIZE_LIMIT


def test_an_unread_source_still_writes_both_files_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-09: a declared source it cannot read is listed, and both
    files are written, each size line saying so."""
    ws, _ = fl_with_map_folder(tmp_path)
    _flow_style_billing(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 2, run.out
    assert rows_of(written(map_of(ws)))["billing"].produces == ()
    _could_not_read(run, "billing/openapi.yaml")
    agents = ws / "AGENTS.md"
    assert run.lines[-1] == f"AGENTS.md: {agents.stat().st_size} bytes after writing"
    map_line = size_line(run.lines, MAP_FILE.as_posix())
    assert map_line.endswith(f": {map_of(ws).stat().st_size} bytes after writing")


@pytest.mark.parametrize("row", list("abcdef"))
def test_broken_markers_in_agents_md_stop_the_write_before_the_map_file_is_made(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-on-demand-lookup#TC-10: multi-service-specs#TC-457's rows with `.ai/` made, so
    a run that wrote the map file first would show it. Rows d and e hold empty `team-map`
    blocks, pointers by their content: two of them are still two copies."""
    ws, _ = fl_with_map_folder(tmp_path)
    if row == "e":
        block = f"{TEAM_BEGIN_LINE}\n{TEAM_MAP_END}\n"
        planted = f"# AGENTS.md\n\n{block}"
        orders = ws / "orders" / "AGENTS.md"
        write(orders, written(orders) + f"\n{block}")
    else:
        planted = BROKEN[row]
    write(ws / "AGENTS.md", planted)
    markers = [
        number
        for number, line in enumerate(planted.splitlines(), start=1)
        if line.startswith("<!-- lemmi-ai-kit:")
    ]
    at = markers[1] if row == "b" else markers[0]
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 2, run.out
    assert snapshot(ws) == before and not map_of(ws).exists()
    assert stop_line(run).startswith(f"AGENTS.md:{at}: could not measure: "), run.out


@pytest.mark.parametrize(
    "fault", ["no-end", "second-begin", "no-begin", "two-blocks", "two-overviews"]
)
def test_broken_markers_in_the_map_file_stop_the_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fault: str
) -> None:
    """team-map-on-demand-lookup#TC-11: one fault per row in the map file a first write made;
    nothing is written, and the line names the map file and the line `blocks_in` or the search
    names. Two `team-map` blocks are named with every block the search found, at the first
    (EVIDENCE-a1, item 7); two overview blocks at the second."""
    ws, _ = fl_with_map_folder(tmp_path)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    map_file = map_of(ws)
    lines = written(map_file).splitlines()
    begin = lines.index(service_index.TEAM_MAP_BEGIN)
    end = lines.index(TEAM_MAP_END)
    overview = lines[lines.index(service_index.OVERVIEW_BEGIN) :]
    if fault == "no-end":
        lines = [*lines[:end], *lines[end + 1 :]]
        at, what = begin + 1, "a begin marker of team-map with no end marker"
    elif fault == "second-begin":
        lines = [*lines[: begin + 1], service_index.TEAM_MAP_BEGIN, *lines[begin + 1 :]]
        at = begin + 2
        what = f"a second begin marker of team-map before the end of the one at line {begin + 1}"
    elif fault == "no-begin":
        lines = [*lines[:begin], *lines[begin + 1 :]]
        at, what = end, "an end marker of team-map with no begin marker"
    elif fault == "two-blocks":
        lines = [*lines, "", *lines[begin : end + 1]]
        at, what = begin + 1, f"3 team-map blocks, at .ai/team-map.md:{begin + 1}, "
    else:
        at, what = len(lines) + 2, "two workspace-overview blocks"
        lines = [*lines, "", *overview]
    map_file.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    before = snapshot(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 2, run.out
    assert snapshot(ws) == before
    assert stop_line(run).startswith(
        f".ai/team-map.md:{at}: could not measure: {what}"
    ), run.out


@pytest.mark.parametrize(
    "flags", [("--write",), ("--write", "--in-agents-md")], ids=["write", "way-back"]
)
@pytest.mark.parametrize("fault", ["no-table", "second-table", "no-owner", "six-cells"])
def test_an_unreadable_table_in_the_map_file_stops_the_write(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    fault: str,
    flags: tuple[str, ...],
) -> None:
    """team-map-on-demand-lookup#TC-12 (its `service-index --write` row and its
    `--write --in-agents-md` row, UC-03 E2): B0, one fault per row in the map file's table,
    each refused with today's words at its line; no file changes, and no argparse refusal."""
    ws = copy_three_service(tmp_path)
    map_file = map_of(ws)
    lines = written(map_file).splitlines()
    header = next(at for at, line in enumerate(lines) if line.startswith("| Service |"))
    rows = [
        at for at, line in enumerate(lines) if line.startswith("| ") and at > header + 1
    ]
    if fault == "no-table":
        lines = [line for line in lines if not line.startswith("|")]
        at = lines.index(service_index.TEAM_MAP_BEGIN) + 1
        what = "no table under the team-map block"
    elif fault == "second-table":
        lines = [
            *lines[: rows[-1] + 1],
            "",
            *lines[header : header + 2],
            *lines[rows[-1] + 1 :],
        ]
        at, what = rows[-1] + 3, "a second table under the team-map block"
    elif fault == "no-owner":
        for number in (header, header + 1, *rows):
            cells = [
                cell.strip() for cell in lines[number].strip().strip("|").split("|")
            ]
            lines[number] = "| " + " | ".join([cells[0], *cells[2:]]) + " |"
        at, what = header + 1, "the table under the team-map block has no Owner column"
    else:
        cells = [cell.strip() for cell in lines[rows[1]].strip().strip("|").split("|")]
        lines[rows[1]] = "| " + " | ".join(cells[:6]) + " |"
        at = rows[1] + 1
        what = "a row of the table under the team-map block has 6 cells, its header 7"
    map_file.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    before = snapshot(tmp_path)
    run, err = si_caught(capsys, ws, *flags)
    assert "usage:" not in err and "unrecognized arguments" not in err, err
    assert run.code == 2, run.out
    assert snapshot(tmp_path) == before
    assert stop_line(run) == f".ai/team-map.md:{at}: could not measure: {what}", run.out
    assert not [line for line in run.lines if line.startswith("|")], run.out


def test_the_size_check_reads_agents_md_and_gives_the_bytes_over(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-16: multi-service-specs#TC-455's three sizes, each read from
    the line that names `AGENTS.md` (R14). At 32,768 and 32,769 neither file is written, the
    whole tree stays as it was, the empty `.ai/` included (team-map-lookup-follow-ups#TC-13
    row c), and the line gives the bytes to cut, 1 and 2 (R8)."""
    first = _filled_copy(tmp_path / "f0", 1000)
    (first / ".ai").mkdir()
    run = si(capsys, first, "--tracked-location", str(first), "--write")
    assert run.code == 0, run.out
    size = (first / "AGENTS.md").stat().st_size
    assert size_in(size_line(run.lines, "AGENTS.md")) == size
    filler = 1000 + (service_index.SIZE_LIMIT - 1 - size)
    for offset in (0, 1, 2):
        ws = _filled_copy(tmp_path / f"f{offset + 1}", filler + offset)
        (ws / ".ai").mkdir()
        before = (ws / "AGENTS.md").read_bytes()
        tree = snapshot(ws)
        run = si(capsys, ws, "--tracked-location", str(ws), "--write")
        line = size_line(run.lines, "AGENTS.md")
        assert size_in(line) == service_index.SIZE_LIMIT - 1 + offset, line
        if offset == 0:
            assert run.code == 0, run.out
            assert (ws / "AGENTS.md").stat().st_size == service_index.SIZE_LIMIT - 1
            continue
        assert run.code == 2, run.out
        assert (ws / "AGENTS.md").read_bytes() == before
        assert not map_of(ws).exists()
        assert snapshot(ws) == tree
        assert over_in(line) == offset, line


@pytest.mark.parametrize("row", list("abc"))
def test_an_ignored_map_path_stops_the_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-on-demand-lookup#TC-17 (UC-01 E4): a map file git ignores would never be shared,
    so the run stops and names the tracked location and the map file. TC-01's two rows are the
    controls, the map path not ignored."""
    ws = copy_four_language(tmp_path)
    if row == "a":  # the parent layout's .gitignore without its re-include of .ai/
        tracked = parent_layout(ws)
        (ws / ".gitignore").write_text("/*/\n!/.specs/\n", encoding="utf-8")
    elif row == "b":  # no .gitignore, .ai/ in .git/info/exclude
        tracked = ws
        git_init(ws)
        exclude = ws / ".git" / "info" / "exclude"
        exclude.parent.mkdir(exist_ok=True)
        with exclude.open("a", encoding="utf-8") as handle:
            handle.write("/.ai/\n")
    else:  # the specs layout, its own .gitignore holding .ai/
        tracked = specs_layout(ws)
        (tracked / ".gitignore").write_text(".ai/\n", encoding="utf-8")
    (tracked / ".ai").mkdir()
    # Guard: git itself ignores the map path, so the stop is the probe's answer.
    assert git_exit(tracked, "check-ignore", "-q", MAP_FILE.as_posix()) == 0
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert run.code == 2, run.out
    assert snapshot(ws) == before
    stop = stop_line(run)
    place = "the workspace folder" if row in "ab" else "specs"
    # The refusal's own clause: "git could not say whether ... ignores" names the same path.
    ignored = (
        f"ignores {MAP_FILE.as_posix()}, so the team map written there would never be"
    )
    assert place in stop and ignored in stop, stop


def test_git_that_cannot_say_whether_the_map_path_is_ignored_stops_the_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-on-demand-lookup#TC-18: `git check-ignore` of the map path exiting other than 0
    or 1 is no answer, so the run stops, as it stops for `.specs/`. The same run with git
    answering writes (the control)."""
    control, _ = fl_with_map_folder(tmp_path / "control")
    assert si(capsys, control, "--tracked-location", str(control), "--write").code == 0
    assert map_of(control).is_file()
    ws, _ = fl_with_map_folder(tmp_path / "plant")
    real = service_index._git  # pyright: ignore[reportPrivateUsage]

    def failing(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
        if "check-ignore" in args and args[-1].endswith(MAP_FILE.name):
            return subprocess.CompletedProcess(
                ["git", *args], 128, "", "fatal: no answer"
            )
        return real(folder, *args)

    # Replaces code, to prove the guard bites: git fails here only when its own state is
    # broken, which a test cannot make on every system.
    monkeypatch.setattr(service_index, "_git", failing)
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 2, run.out
    assert snapshot(ws) == before
    stop = stop_line(run)
    assert "git could not say whether" in stop and MAP_FILE.as_posix() in stop, stop


def test_a_map_file_with_no_agents_md_beside_it_is_read_and_the_write_adds_the_pointer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-21 (UC-01 E5): S3, a first write stopped after the map file
    and before `AGENTS.md`, built by taking away the `AGENTS.md` a real run wrote. No team value
    is lost: the lookup reads the map file, and the next write adds the pointer."""
    ws, _ = fl_with_map_folder(tmp_path)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    set_cell(map_of(ws), "orders", "Owner", "team-orders")
    (ws / "AGENTS.md").unlink()
    looked_up = main(["team-map", "--workspace", str(ws)])
    out = capsys.readouterr().out
    assert looked_up == 0, out
    # `read from` is the last line before the freshness tail (team-map-provenance#AC-06).
    lines = out.splitlines()
    at = lines.index(f"read from {MAP_FILE.as_posix()}")
    tail = [line.partition(": ")[0] for line in lines[at + 1 : -1]]
    assert tail == [f"freshness {name}" for name in rows_of(written(map_of(ws)))], out
    assert lines[-1] == provenance.BLIND_SPOT, out
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert pointer_lines(written(ws / "AGENTS.md"))
    assert rows_of(written(map_of(ws)))["orders"].owner == "team-orders"


def test_a_pointer_with_no_map_file_beside_it_stops_the_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-24 (its `service-index --write` row): B0 with its map file
    gone. The pointer holds no table, so a write would start an empty map; the run stops naming
    `AGENTS.md` and the missing map file, and writes nothing."""
    ws = copy_three_service(tmp_path)
    map_of(ws).unlink()
    before = snapshot(tmp_path)
    run = si(capsys, ws, "--write")
    assert run.code == 2, run.out
    assert snapshot(tmp_path) == before
    stop = stop_line(run)
    assert stop.startswith("AGENTS.md:") and MAP_FILE.as_posix() in stop, stop


# --- team-map-on-demand-lookup: the move and the interrupted move ----------------------------

# TC-28's old table: the team's column order and an added column, an unchanged row with
# irregular spacing (a writer that re-renders rows changes it), a row to fill whose list cell
# has no space after its comma (a writer that keeps bytes would leave it), and a row whose
# folder is gone.
TEAM_HEADER = "| Service | Language | Owner | Rules file | Test command | Produces | Consumes | Notes |"
TEAM_DELIMITER = "|---|---|---|---|---|---|---|---|"
TEAM_ROWS = (
    "|orders|Python|  team-orders |orders/AGENTS.md|`uv run pytest`|orders-api@v1|-|first|",
    "| billing | - | team-billing | billing/AGENTS.md | `dotnet test` | BillingApi@v1 "
    "| orders-api@v1,ShippingApi@v2 | note |",
    "| shipping | Go | - | shipping/AGENTS.md | `make test` | ShippingApi@v2 | - | |",
    "| ledger | Go | - | ledger/AGENTS.md | - | - | - | |",
)
# The rows the move then writes for billing, filled, and for portal, added after the old ones.
TEAM_BILLING = (
    "| billing | C# | team-billing | billing/AGENTS.md | `dotnet test` | BillingApi@v1 "
    "| orders-api@v1, ShippingApi@v2 | note |"
)
TEAM_PORTAL = (
    "| portal | TypeScript | - | portal/AGENTS.md | `npm test` | portal-api@v3 | - |  |"
)
BYTE_ORDER_MARK = b"\xef\xbb\xbf"


def old_layout(
    rows: Sequence[str] = FL_ROWS,
    *,
    header: str = HEADER_ROW,
    delimiter: str = DELIMITER_ROW,
    before: Sequence[str] = (),
    between: Sequence[str] = (),
    after: Sequence[str] = (),
    location: str = PARENT_LOCATION,
) -> str:
    """A literal old-layout `AGENTS.md`, written with `service_index`'s markers and no code under
    test: the title, `before`, the `team-map` block holding the table under the Spec location
    line `location`, `between`, a `workspace-overview` block with one stale line, and `after`, a
    blank line between parts."""
    team = [
        service_index.TEAM_MAP_BEGIN,
        "## Team map",
        "",
        location,
        "",
        header,
        delimiter,
        *rows,
        service_index.TEAM_MAP_END,
    ]
    overview = [
        service_index.OVERVIEW_BEGIN,
        "## Workspace overview",
        "- a stale line",
        service_index.OVERVIEW_END,
    ]
    parts = [["# AGENTS.md"], [*before], team, [*between], overview, [*after]]
    return "\n\n".join("\n".join(part) for part in parts if part) + "\n"


def team_layout(location: str = PARENT_LOCATION) -> str:
    """TC-28's old layout: its table with team text before, between and after the blocks,
    under the Spec location line `location`."""
    return old_layout(
        TEAM_ROWS,
        header=TEAM_HEADER,
        delimiter=TEAM_DELIMITER,
        before=["Team text before the blocks."],
        between=["Team text between the blocks."],
        after=["Team text after the blocks."],
        location=location,
    )


def names_path(line: str, path: str) -> bool:
    """Whether `line` names `path` as a whole path, not as the end of a longer one."""
    return re.search(rf"(?<![\w/.-]){re.escape(path)}", line) is not None


def move_lines(
    run: Run, agents: str = "AGENTS.md", map_file: str = MAP_FILE.as_posix()
) -> list[str]:
    """The printed lines that name both `agents` and `map_file`, the two files as the run shows
    them (the parent layout's by default): the move. Each is named whole, so the parent's
    `AGENTS.md` is not found inside the specs layout's `specs/AGENTS.md`."""
    return [
        line
        for line in run.lines
        if names_path(line, agents) and names_path(line, map_file)
    ]


def table_row(path: Path, service: str) -> str:
    """The one table line of `path` whose Service cell is `service`."""
    found = [
        line
        for line in written(path).splitlines()
        if line.startswith("|") and line.strip("|").split("|")[0].strip() == service
    ]
    assert len(found) == 1, f"{service}: rows {found} in {path.name}"
    return found[0]


def set_owner(path: Path, service: str, owner: str) -> None:
    """Write `owner` into the Owner cell, the kit's second column, of `service`'s row."""
    row = table_row(path, service)
    cells = row.strip("|").split("|")
    cells[1] = f" {owner} "
    edit(path, row, "|" + "|".join(cells) + "|")


def with_column(name: str, value: str) -> Callable[[list[str]], list[str]]:
    """A `rewrite_team_table` change that adds the column `name`, holding `value` in each row."""

    def change(cells: list[str]) -> list[str]:
        if cells[0] == "Service":
            return [*cells, name]
        if all(cell and set(cell) <= set("-:") for cell in cells):
            return [*cells, "---"]
        return [*cells, value]

    return change


def b0_s1(tmp_path: Path) -> Path:
    """TC-20's S1: B0O, the old table in `AGENTS.md`, beside the map file as the fixture stores
    it, which is what a move writes: two identical tables, one interrupted move."""
    ws = copy_three_service(tmp_path)
    to_old_layout(ws)
    map_of(ws).parent.mkdir()
    shutil.copyfile(THREE_SERVICE / MAP_FILE, map_of(ws))
    return ws


def test_the_dry_run_shows_the_move_of_an_old_layout_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-08 (UC-02 A2, D-03): an `AGENTS.md` written before the map
    file. The dry run, with no flag but the workspace, proposes the map file with the old
    table's rows, each with its empty Clone URL cell appended (team-project-collaboration,
    design C1), and the pointer, names the move, and writes nothing."""
    ws, _ = fl_with_map_folder(tmp_path)
    write(ws / "AGENTS.md", old_layout())
    before = snapshot(ws)
    run = si(capsys, ws)
    assert run.code == 0, run.out
    assert snapshot(ws) == before
    assert [row.text for row in rows_of(run.out).values()] == list(WRITTEN_FL_ROWS)
    overview_end = run.lines.index(OVERVIEW_END)
    assert any(line.startswith(TEAM_MAP_BEGIN) for line in run.lines[overview_end:])
    assert move_lines(run), run.out


@pytest.mark.parametrize("folder", ["made", "missing"])
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_the_first_write_moves_an_old_table_and_keeps_every_team_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, folder: str
) -> None:
    """team-map-on-demand-lookup#TC-28 (UC-02 steps 2 to 5, NFR-03): the team's header and
    column order, an unchanged row's bytes, a filled row rewritten in the header's order with
    its list cell joined by a comma and a space, a new row after the old ones, and a row whose
    folder is gone kept and listed. In `AGENTS.md` the pointer stands where the old block stood
    and the overview goes with the blank line before it; every other byte stays. Run in both
    layouts with the tracked location's `.ai/` made and missing
    (team-map-lookup-follow-ups#TC-15, AC-11): one move line names the row's two files, a
    `created` line names `.ai/` exactly when it was missing, the specs rows leave no map file
    and no `AGENTS.md` at the workspace level, and `AGENTS.md`'s size line is the last. The
    table gains Clone URL after the team's last column, and each row its empty cell after its
    last, an unchanged row's bytes kept before it (team-project-collaboration, design C1)."""
    if folder == "made":
        ws, tracked = fl_with_map_folder(tmp_path, layout)
    else:
        ws = copy_four_language(tmp_path)
        tracked = parent_layout(ws) if layout == "parent" else specs_layout(ws)
        assert not (tracked / ".ai").exists()
    location = PARENT_LOCATION if layout == "parent" else SPECS_LOCATION
    agents = tracked / "AGENTS.md"
    text = team_layout(location)
    write(agents, text)
    before = text[: text.index(service_index.TEAM_MAP_BEGIN)]
    between = text[
        text.index(TEAM_MAP_END) + len(TEAM_MAP_END) : text.index(OVERVIEW_BEGIN)
    ]
    after = text[text.index(OVERVIEW_END) + len(OVERVIEW_END) :]
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    table = [
        line
        for line in block_lines(written(map_of(tracked)), workspace.TEAM_MAP)
        if line.startswith("|")
    ]
    assert table[0] == TEAM_HEADER + " Clone URL |"
    orders, _, shipping, ledger = TEAM_ROWS
    assert table[2:] == [
        row + EMPTY_CLONE_CELL
        for row in (orders, TEAM_BILLING, shipping, ledger, TEAM_PORTAL)
    ], table
    assert "row-without-folder: ledger (its row is kept)" in run.lines, run.out
    pointer = pointer_lines(written(agents))
    assert [line for line in pointer if line.strip()][1:3] == ["## Team map", location]
    # The overview's own line end, and the blank line before it, go with it.
    expected = (
        before
        + "\n".join(pointer)
        + between.removesuffix("\n")
        + after.removeprefix("\n")
    )
    assert written(agents) == expected
    assert "- a stale line" not in written(agents)
    shown_agents = agents.relative_to(ws).as_posix()
    shown_map = map_of(tracked).relative_to(ws).as_posix()
    assert len(move_lines(run, shown_agents, shown_map)) == 1, run.out
    shown_folder = (tracked / ".ai").relative_to(ws).as_posix()
    made = [line for line in run.lines if line.startswith("created ")]
    assert made == ([f"created {shown_folder}"] if folder == "missing" else []), run.out
    if layout == "specs":
        assert not (ws / "AGENTS.md").exists() and not (ws / MAP_FILE).exists()
    assert (
        run.lines[-1] == f"{shown_agents}: {agents.stat().st_size} bytes after writing"
    ), run.out


# The line kits on `main` from 1b06286 (PR #26) until 859fa87 (PR #28) wrote on line 3 of an
# `AGENTS.md` they created (c7b9111's service_index.py, lines 171-172): plant data, a literal
# written once here, so a case that expects the run to name it imports nothing new to say so.
OLDER = (
    "This file holds the workspace's team map and overview, written by kit-setup's workspace "
    "mode."
)


def names_line_3(run: Run, agents: str = "AGENTS.md") -> list[str]:
    """The printed lines that name line 3 of `agents`, the file as the run shows it: named
    whole, as `names_path` names a path, and never as the start of line 30."""
    found = rf"(?<![\w/.-]){re.escape(agents)}:3(?![0-9])"
    return [line for line in run.lines if re.search(found, line) is not None]


def line_bytes(path: Path, number: int) -> bytes:
    """Line `number` of `path`, its line ending included."""
    return path.read_bytes().splitlines(keepends=True)[number - 1]


@pytest.mark.parametrize("row", list("abcd"))
def test_an_older_kits_line_3_is_named_once_before_the_size_line_and_kept(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-lookup-follow-ups#TC-07 (AC-04, NFR-02): line 3 of the tracked `AGENTS.md` is
    the line an older kit wrote there, saying the file holds the team map. The dry run (a), a
    write (b), a write of a file with CRLF endings and a byte order mark (c) and a write in the
    specs layout (d) each print one line that starts with the file's path and line 3 and says
    to edit it by hand, after the one move line, so that line names no map file, and right
    before the `AGENTS.md` size line, the last. Only the dry run, its move still pending, says
    what the file would hold (CR-01, CR-03). The dry run writes nothing; each write keeps line
    3's bytes, its line ending included. Red-first on the run that names no line 3."""
    layout = "specs" if row == "d" else "parent"
    ws, tracked = fl_with_map_folder(tmp_path, layout)
    location = SPECS_LOCATION if row == "d" else PARENT_LOCATION
    agents = tracked / "AGENTS.md"
    plant = old_layout(before=[OLDER], location=location)
    if row == "c":
        agents.write_bytes(BYTE_ORDER_MARK + plant.replace("\n", "\r\n").encode())
    else:
        write(agents, plant)
    planted = line_bytes(agents, 3)
    before = snapshot(ws)
    run = si(capsys, ws, *([] if row == "a" else ["--write"]))
    assert run.code == 0, run.out
    shown_agents = agents.relative_to(ws).as_posix()
    named = [line for line in run.lines if line.startswith(f"{shown_agents}:3 ")]
    assert len(named) == 1 and "by hand" in named[0], run.out
    assert ("would" in named[0]) == (row == "a"), named[0]
    if row == "d":
        assert not [line for line in run.lines if line.startswith("AGENTS.md:3")]
    # The dry run ends with its per-file lines (team-project-collaboration design C3,
    # AC-31); the size line and line 3's stand right before them, as they ended a write.
    assert bool(file_report(run)) == (row == "a"), run.out
    lines = before_file_report(run)
    assert lines[-1] == size_line(lines, shown_agents), run.out
    shown_map = map_of(tracked).relative_to(ws).as_posix()
    moved = move_lines(run, shown_agents, shown_map)
    assert len(moved) == 1, run.out
    assert lines.index(moved[0]) < lines.index(named[0]) == len(lines) - 2, run.out
    if row == "a":
        assert snapshot(ws) == before
    else:
        assert line_bytes(agents, 3) == planted


def test_a_refused_write_names_only_the_refusal_not_an_older_line_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-lookup-follow-ups#TC-08 (AC-13): TC-07 (b)'s plant, with team text after the
    blocks sized from a first dry run's would-be size, so that the composed `AGENTS.md` is
    32,768 bytes. The write is refused with its one byte over, the tree stays as it was, and
    no printed line names line 3: a refused write reports only the refusal."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    write(agents, old_layout(before=[OLDER], after=["x"]))
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    would_be = size_in(size_line(dry.lines, "AGENTS.md"))
    filler = "x" * (1 + service_index.SIZE_LIMIT - would_be)
    write(agents, old_layout(before=[OLDER], after=[filler]))
    before = snapshot(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 2, run.out
    line = size_line(run.lines, "AGENTS.md")
    assert (size_in(line), over_in(line)) == (service_index.SIZE_LIMIT, 1), line
    assert snapshot(ws) == before
    assert names_line_3(run) == [], run.out


@pytest.mark.parametrize("row", list("ab"))
def test_a_write_after_the_move_still_names_an_older_line_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-lookup-follow-ups#TC-09 (AC-05): TC-07 (b)'s state, reached here by its first
    write, which moves the table. A second write (a), with no move left to make, and a dry run
    (b), the state CH-01 added (CR-01), each still name line 3 once, saying the file holds the
    pointer, never that it would, right before the `AGENTS.md` size line, the last (CR-03),
    and line 3 keeps its bytes. Red-first on the run that names no line 3."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    write(agents, old_layout(before=[OLDER]))
    planted = line_bytes(agents, 3)
    assert si(capsys, ws, "--write").code == 0
    run = si(capsys, ws, *(["--write"] if row == "a" else []))
    assert run.code == 0, run.out
    assert move_lines(run) == [], run.out
    named = [line for line in run.lines if line.startswith("AGENTS.md:3 ")]
    assert len(named) == 1 and "by hand" in named[0], run.out
    assert "would" not in named[0], named[0]
    # The dry run ends with its per-file lines (team-project-collaboration design C3).
    assert bool(file_report(run)) == (row == "b"), run.out
    lines = before_file_report(run)
    assert lines[-1] == size_line(lines, "AGENTS.md"), run.out
    assert lines.index(named[0]) == len(lines) - 2, run.out
    assert line_bytes(agents, 3) == planted


@pytest.mark.parametrize("row", list("abcde"))
def test_no_other_line_3_and_no_kept_old_layout_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-lookup-follow-ups#TC-10 (AC-06, AC-07): no printed line names line 3 of
    `AGENTS.md` when line 3 holds today's header line (a), the team's own text (b), the older
    line with its last character changed (c), or team text with the older line on line 5
    instead (d), each through a write that moves the table, so the run reached the check; nor
    when `--in-agents-md` keeps the old layout, which makes the older line true (e). The
    planted positive is TC-07 (b), the same setup with the older line on line 3."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    plants = {
        "a": old_layout(before=[service_index.HEADER[2]]),
        "b": team_layout(),
        "c": old_layout(before=[f"{OLDER[:-1]}!"]),
        "d": old_layout(before=["Team text.", "", OLDER]),
        "e": old_layout(before=[OLDER]),
    }
    write(agents, plants[row])
    run = si(capsys, ws, "--write", *(["--in-agents-md"] if row == "e" else []))
    assert run.code == 0, run.out
    assert names_line_3(run) == [], run.out
    if row == "e":
        assert not map_of(ws).exists()
        assert sorted(rows_of(written(agents))) == sorted(SERVICES)
        assert (
            run.lines[-1] == f"AGENTS.md: {agents.stat().st_size} bytes after writing"
        )
    else:
        assert len(move_lines(run)) == 1, run.out


def test_a_dry_run_of_a_hand_edited_file_names_an_older_line_3_as_still_to_come(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-lookup-follow-ups#CR-02: an older kit's `AGENTS.md`, the older line on line 3,
    its `team-map` block deleted by hand and its overview block kept, so the file holds no
    table to move and no pointer. The dry run names line 3 once, saying the file would hold
    the pointer once written, and writes no pointer. Red-first on the run that chose the
    wording by the table it moves, which said the file holds the pointer."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    text = old_layout(before=[OLDER])
    team_map = text.index(service_index.TEAM_MAP_BEGIN)
    write(agents, text[:team_map] + text[text.index(OVERVIEW_BEGIN) :])
    assert service_index.POINTER_BEGIN not in written(agents)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    named = names_line_3(run)
    assert len(named) == 1, run.out
    assert "once written it would hold the pointer" in named[0], named[0]
    assert service_index.POINTER_BEGIN not in written(agents)


def test_a_crlf_file_with_a_byte_order_mark_keeps_both_through_the_move_and_a_rewrite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-29 (R-05, NFR-03): `AGENTS.md` keeps its byte order mark and
    CRLF on every line, the pointer's too; the new map file is LF with no mark; a map file the
    team gave CRLF and a mark keeps both on the next write; the lookup reads it, with the
    begin marker on its first line after the mark too, and prints no carriage return."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents, map_file = ws / "AGENTS.md", map_of(ws)
    agents.write_bytes(BYTE_ORDER_MARK + team_layout().replace("\n", "\r\n").encode())
    assert si(capsys, ws, "--write").code == 0
    data = agents.read_bytes()
    assert data.startswith(BYTE_ORDER_MARK)
    assert b"\n" not in data.replace(b"\r\n", b""), data
    assert f"{service_index.POINTER_BEGIN}\r\n".encode() in data
    made = map_file.read_bytes()
    assert not made.startswith(BYTE_ORDER_MARK) and b"\r" not in made
    map_file.write_bytes(BYTE_ORDER_MARK + made.replace(b"\n", b"\r\n"))
    assert si(capsys, ws, "--write").code == 0
    data = map_file.read_bytes()
    assert data.startswith(BYTE_ORDER_MARK)
    assert b"\n" not in data.replace(b"\r\n", b""), data
    for first_line in ("as written", "begin marker"):
        if first_line == "begin marker":
            lines = data.removeprefix(BYTE_ORDER_MARK).decode("utf-8").split("\r\n")
            begin = lines.index(service_index.TEAM_MAP_BEGIN)
            map_file.write_bytes(BYTE_ORDER_MARK + "\r\n".join(lines[begin:]).encode())
        code = main(["team-map", "--workspace", str(ws)])
        out = capsys.readouterr().out
        assert code == 0, (first_line, out)
        # `read from` is the last line before the freshness tail (team-map-provenance#AC-06).
        lines = out.splitlines()
        at = lines.index(f"read from {MAP_FILE.as_posix()}")
        tail = [line.partition(": ")[0] for line in lines[at + 1 : -1]]
        names = [row.strip("|").split("|")[0].strip() for row in lines[2:at]]
        assert names, (first_line, out)
        services = [f"freshness {name}" for name in names]
        assert "\r" not in out and tail == services, (first_line, out)
        assert lines[-1] == provenance.BLIND_SPOT, (first_line, out)


def test_a_move_frees_the_room_an_old_table_had_taken(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-85 (UC-02 main and A2, UC-01 E3): an old layout whose team
    text took `AGENTS.md` past the limit with today's two blocks, padded from their measured
    sizes. The dry run shows the move and a size under the limit; the write moves the table,
    each row with its empty Clone URL cell appended (team-project-collaboration, design C1),
    and leaves the pointer, under the limit. The landing base refuses this write."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    team_text = "Team text after the blocks."
    unpadded = old_layout(after=[team_text, ""])
    # Each block with its line ends and the blank line before it, as the move takes it out.
    blocks = sum(
        len("\n".join(block_lines(unpadded, block))) + 2
        for block in (workspace.TEAM_MAP, OVERVIEW)
    )
    pointer = (
        600 + 30 * len(SERVICES) + 2
    )  # NFR-01's budget, its line end, its blank line
    assert blocks > pointer, f"two blocks of {blocks} bytes free no room"
    size = service_index.SIZE_LIMIT + (blocks - pointer) // 2
    padding = "x" * (size - len(unpadded.encode()))
    write(agents, old_layout(after=[team_text, padding]))
    assert agents.stat().st_size == size >= service_index.SIZE_LIMIT
    before = snapshot(ws)
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    assert snapshot(ws) == before
    assert [row.text for row in rows_of(dry.out).values()] == list(WRITTEN_FL_ROWS)
    assert move_lines(dry), dry.out
    assert size_in(size_line(dry.lines, "AGENTS.md")) < service_index.SIZE_LIMIT
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert [row.text for row in rows_of(written(map_of(ws))).values()] == list(
        WRITTEN_FL_ROWS
    )
    assert pointer_lines(written(agents))
    written_size = agents.stat().st_size
    assert size_in(size_line(run.lines, "AGENTS.md")) == written_size
    assert written_size < service_index.SIZE_LIMIT


def test_an_interrupted_move_whose_map_file_is_fuller_is_finished_by_the_next_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-19 (UC-02 A1 and E3, UC-01 E5; R4, R19): S1 built from a
    real move by putting `AGENTS.md`'s old bytes back. The map file holds every old row and
    cell, plus portal's row and billing's language; billing's row reads differently, its list
    cell rewritten, and the same as the merge reads cells. The next write finishes the move
    from the fuller copy: shipping's owner, which only the map file holds (a team edit after
    the halted move, which no declared source gives back), is kept. Orders' row is as the
    first write left it, its empty Clone URL cell appended (team-project-collaboration, design
    C1)."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    billing = (
        "| billing | - | - | billing/AGENTS.md | `dotnet test` | BillingApi@v1 "
        "| orders-api@v1,ShippingApi@v2 |"
    )
    s0 = old_layout([billing, FL_ROWS[1], FL_ROWS[3]])
    write(agents, s0)
    assert si(capsys, ws, "--write").code == 0
    write(agents, s0)
    set_owner(map_of(ws), "shipping", "team-shipping")
    shipping = table_row(map_of(ws), "shipping")
    rows = rows_of(written(map_of(ws)))
    assert "portal" in rows and rows["billing"].language == "C#"
    assert rows["billing"].text != billing
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    text = written(agents)
    assert pointer_lines(text) and OVERVIEW_BEGIN not in text
    rows = rows_of(written(map_of(ws)))
    assert "portal" in rows and rows["billing"].language == "C#"
    assert rows["billing"].consumes == ("orders-api@v1", "ShippingApi@v2")
    assert rows["shipping"].owner == "team-shipping"
    assert [rows["orders"].text, rows["shipping"].text] == [
        WRITTEN_FL_ROWS[1],
        shipping,
    ]


@pytest.mark.parametrize(
    "difference", ["i-cell", "ii-rows", "iii-emptied", "iv-columns"]
)
def test_a_map_file_and_an_old_table_that_differ_stop_the_write_until_one_goes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], difference: str
) -> None:
    """team-map-on-demand-lookup#TC-22 (its `service-index --write` rows; UC-02 E1, D-05):
    neither table holds the other, so the write stops naming both and writes nothing; once the
    team deletes the old block, the write goes through."""
    ws = b0_s1(tmp_path)
    map_file, agents = map_of(ws), ws / "AGENTS.md"
    if difference == "i-cell":
        set_owner(map_file, "orders", "team-x")
    elif difference == "ii-rows":
        edit(map_file, table_row(map_file, "payments") + "\n", "")
        edit(agents, table_row(agents, "shipping") + "\n", "")
    elif difference == "iii-emptied":
        set_owner(map_file, "orders", "-")
        set_owner(agents, "shipping", "-")
    else:
        rewrite_team_table(map_file, with_column("Notes", "note"))
        rewrite_team_table(agents, with_column("Tier", "gold"))
    before = snapshot(tmp_path)
    run = si(capsys, ws, "--write")
    assert run.code == 2, run.out
    assert snapshot(tmp_path) == before
    stop = stop_line(run)
    assert names_path(stop, MAP_FILE.as_posix()) and names_path(stop, "AGENTS.md"), stop
    assert not [line for line in run.lines if line.startswith("|")], run.out
    text = written(agents)
    edit(agents, "\n".join(block_lines(text, workspace.TEAM_MAP)) + "\n", "")
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert pointer_lines(written(agents))


def test_a_map_file_and_an_old_table_in_two_folders_stop_the_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-23 (its `service-index --write` row): the one-copy exception
    holds in one folder only, so B0 with its table also planted in `billing/AGENTS.md` is two
    copies; the write names both and writes nothing."""
    ws = copy_three_service(tmp_path)
    stored = written(map_of(ws))
    rules = ws / "billing" / "AGENTS.md"
    block = "\n".join(block_lines(stored, workspace.TEAM_MAP))
    write(rules, f"{written(rules)}\n{block}\n")
    before = snapshot(tmp_path)
    run = si(capsys, ws, "--write")
    assert run.code == 2, run.out
    assert snapshot(tmp_path) == before
    stop = stop_line(run)
    assert (
        names_path(stop, f"{MAP_FILE.as_posix()}:") and "billing/AGENTS.md:" in stop
    ), stop


def test_a_table_where_the_pointer_stood_is_read_as_a_table_and_stops_the_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-25 (its `service-index --write` row; UC-02 E2): B0 with the
    pointer replaced by a block whose table's one row has 6 cells, beside the map file. A line
    with a pipe makes the block a table, which the reader refuses at that row, so the block is
    never taken for a pointer and nothing is written."""
    ws = copy_three_service(tmp_path)
    map_file = map_of(ws)
    agents = ws / "AGENTS.md"
    header, delimiter, row = (
        line
        for line in written(map_file).splitlines()
        if line.startswith(("| Service |", "|---", "| billing |"))
    )
    six = (
        "| " + " | ".join(cell.strip() for cell in row.strip("|").split("|")[:6]) + " |"
    )
    text = written(agents)
    pointer = "\n".join(block_lines(text, workspace.TEAM_MAP))
    table = [service_index.TEAM_MAP_BEGIN, "## Team map", "", header, delimiter, six]
    write(agents, text.replace(pointer, "\n".join([*table, TEAM_MAP_END])))
    at = line_of(agents, six)
    before = snapshot(tmp_path)
    run = si(capsys, ws, "--write")
    assert run.code == 2, run.out
    assert snapshot(tmp_path) == before
    stop = stop_line(run)
    assert stop.startswith(f"AGENTS.md:{at}: could not measure: "), stop
    assert stop.endswith("has 6 cells, its header 7"), stop


# --- team-map-on-demand-lookup: the way back, `--in-agents-md` -------------------------------

IN_AGENTS_MD = "--in-agents-md"
# TC-32's table: the kit's header and delimiter form, two columns swapped and a Notes column,
# each indexed cell holding the value FL declares, and team values in Owner and Consumes, so
# neither merge of a round trip has a cell to fill or a row to add.
ROUND_TRIP_ROWS = (
    "| billing | C# | team-billing | billing/AGENTS.md | `dotnet test` | BillingApi@v1 "
    "| orders-api@v1 | billing note |",
    "| orders | Python | team-orders | orders/AGENTS.md | `uv run pytest` | orders-api@v1 "
    "| - | orders note |",
    "| portal | TypeScript | team-portal | portal/AGENTS.md | `npm test` | portal-api@v3 "
    "| orders-api@v1, BillingApi@v1 | portal note |",
    "| shipping | Go | team-shipping | shipping/AGENTS.md | `make test` | ShippingApi@v2 "
    "| BillingApi@v1 | shipping note |",
)


def table_lines(text: str) -> list[str]:
    """The table lines of the one `team-map` block of `text`: header, delimiter and rows."""
    return [
        line for line in block_lines(text, workspace.TEAM_MAP) if line.startswith("|")
    ]


def first_write(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """TC-01's parent-layout result: the map file and the pointer, written once."""
    ws, _ = fl_with_map_folder(tmp_path)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    return ws


def with_billing_note(cells: list[str]) -> list[str]:
    """A `rewrite_team_table` change: a Notes column, `note` in billing's row."""
    if cells[0] == "Service":
        return [*cells, "Notes"]
    if all(cell and set(cell) <= set("-:") for cell in cells):
        return [*cells, "---"]
    return [*cells, "note" if cells[0] == "billing" else ""]


def way_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[Path, Run, str]:
    """TC-30: TC-01's result, a team owner and a Notes column put in the map file by hand and a
    rule after the pointer in `AGENTS.md`, then `--write --in-agents-md`. The workspace, the
    run, and `AGENTS.md` before it."""
    ws = first_write(tmp_path, capsys)
    agents, map_file = ws / "AGENTS.md", map_of(ws)
    set_cell(map_file, "orders", "Owner", "team-orders")
    rewrite_team_table(map_file, with_billing_note)
    write(agents, written(agents) + "\nA rule the team keeps after the pointer.\n")
    before = written(agents)
    run, err = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert "unrecognized arguments" not in err, err
    return ws, run, before


def test_the_way_back_returns_the_table_to_agents_md_and_removes_the_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-30 (UC-03 steps 1 to 5; D-04, D-10): the merged table and
    the overview stand where the pointer stood, with the team's header, owner and note; the map
    file is gone, so one copy remains; the bytes around the kit's blocks are kept. The header
    is the one the map file held, Clone URL before the team's Notes (team-project-collaboration,
    design C1)."""
    ws, run, before = way_back(tmp_path, capsys)
    assert run.code == 0, run.out
    agents = ws / "AGENTS.md"
    assert not map_of(ws).exists()
    text = written(agents)
    assert table_lines(text)[0] == WRITTEN_HEADER_ROW.removesuffix(" |") + " | Notes |"
    rows = rows_of(text)
    assert rows["orders"].owner == "team-orders"
    assert dict(rows["billing"].cells)["Notes"] == "note"
    assert block_lines(text, OVERVIEW)
    head = before[: before.index(service_index.POINTER_BEGIN)]
    tail = before[before.index(TEAM_MAP_END) + len(TEAM_MAP_END) :]
    assert text.startswith(head + service_index.TEAM_MAP_BEGIN), text
    assert text.endswith(OVERVIEW_END + tail), text
    assert run.lines[-1] == f"AGENTS.md: {agents.stat().st_size} bytes after writing"
    assert move_lines(run), run.out


def test_a_plain_write_after_the_way_back_moves_the_table_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-31 (UC-03 postcondition, D-11): the old layout stays only
    while each run passes the option; a plain `--write` moves the table again, unchanged."""
    ws, run, _ = way_back(tmp_path, capsys)
    assert run.code == 0, run.out
    agents = ws / "AGENTS.md"
    table = table_lines(written(agents))
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert pointer_lines(written(agents))
    assert table_lines(written(map_of(ws))) == table


@pytest.mark.parametrize("form", ["kit", "team"])
def test_a_move_and_the_way_back_give_the_table_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str
) -> None:
    """team-map-on-demand-lookup#TC-32 (NFR-03; R5): with nothing for either merge to fill or
    add, a move and the way back give back a table in the kit's header form byte for byte, but
    for the Clone URL column the move appends, empty in each row (team-project-collaboration,
    design C1). A delimiter written another way comes back as the kit writes it, every row line
    and team value and the column order kept."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    columns = TEAM_HEADER.count("|") - 1
    delimiter = TEAM_DELIMITER if form == "kit" else "| :--- " * columns + "|"
    write(agents, old_layout(ROUND_TRIP_ROWS, header=TEAM_HEADER, delimiter=delimiter))
    original = table_lines(written(agents))
    assert si(capsys, ws, "--write").code == 0
    assert pointer_lines(written(agents))
    run, err = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert "unrecognized arguments" not in err, err
    assert run.code == 0, run.out
    assert not map_of(ws).exists()
    table = table_lines(written(agents))
    assert original[2:] == list(ROUND_TRIP_ROWS)
    assert table[2:] == [row + EMPTY_CLONE_CELL for row in ROUND_TRIP_ROWS]
    assert table[:2] == [TEAM_HEADER + " Clone URL |", TEAM_DELIMITER + "---|"]
    if form == "kit":
        assert table == [
            original[0] + " Clone URL |",
            original[1] + "---|",
            *(row + EMPTY_CLONE_CELL for row in original[2:]),
        ]


@pytest.mark.parametrize("row", list("abcd"))
def test_in_agents_md_keeps_or_proposes_the_old_layout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-on-demand-lookup#TC-33 (R3, R2): the option means the old layout. With
    `--write` and no map file it is today's write, both blocks in `AGENTS.md`, from an old
    layout (a) or from nothing (b), and no `.ai/` is made; without `--write` it is today's
    proposal, from the map file (c) or an old layout (d), with no pointer and nothing written.
    A row of the old layout's table is proposed with its empty Clone URL cell appended
    (team-project-collaboration, design C1)."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    agents, folder = ws / "AGENTS.md", ws / ".ai"
    flags = ["--write", IN_AGENTS_MD] if row in "ab" else [IN_AGENTS_MD]
    if row in "ad":
        write(
            agents, old_layout(before=["Team text before."], after=["Team text after."])
        )
    elif row == "b":
        flags += ["--tracked-location", str(ws)]
    else:
        folder.mkdir()
        assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    old = written(agents) if agents.exists() else ""
    before = snapshot(ws)
    run, err = si_caught(capsys, ws, *flags)
    assert "usage:" not in err and "unrecognized arguments" not in err, err
    assert run.code == 0, run.out
    if row in "ab":
        assert not folder.exists() and not map_of(ws).exists()
        text = written(agents)
        assert (
            run.lines[-1] == f"AGENTS.md: {agents.stat().st_size} bytes after writing"
        )
        team = [line for line in block_lines(text, workspace.TEAM_MAP) if line.strip()]
        overview = [line for line in block_lines(text, OVERVIEW) if line.strip()]
        assert sorted(rows_of(text)) == sorted(SERVICES)
        if row == "a":
            assert outside_blocks(text) == outside_blocks(old)
        else:
            header = [line for line in service_index.HEADER if line.strip()]
            assert [line for line in text.splitlines() if line.strip()] == [
                *header,
                *team,
                *overview,
            ]
        return
    assert snapshot(ws) == before
    source = map_of(ws) if row == "c" else agents
    appended = EMPTY_CLONE_CELL if row == "d" else ""
    expected = [line.text + appended for line in rows_of(written(source)).values()]
    assert [line.text for line in rows_of(run.out).values()] == expected
    overview_end = run.lines.index(OVERVIEW_END)
    after = run.lines[overview_end + 1 :]
    assert not [line for line in after if line.startswith("<!--")], run.out
    # The dry run ends with its per-file lines (team-project-collaboration design C3):
    # from the map file (c) the way back takes the team block out of `CLAUDE.md` and
    # removes the map file.
    files = (
        ("CLAUDE.md", MAP_FILE.as_posix(), "AGENTS.md")
        if row == "c"
        else ("AGENTS.md",)
    )
    assert file_report(run) == [f"{name}: changes" for name in files], run.out
    lines = before_file_report(run)
    assert lines[-1] == size_line(lines, "AGENTS.md"), run.out
    assert "would be" in lines[-1]


def halted_way_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fill: bool
) -> tuple[Path, list[str]]:
    """W1: a way back whose map file, and the `.ai/` the run removed with it, are put back after
    the run, as if the run had stopped before removing them; with `fill`, the map file first
    gives billing's language up, so the way
    back's merge fills it, and then the team writes billing's owner into `AGENTS.md`: a value
    only that copy holds, which no declared source gives back. The workspace, and `AGENTS.md`'s
    table."""
    ws = first_write(tmp_path, capsys)
    agents, map_file = ws / "AGENTS.md", map_of(ws)
    if fill:
        set_cell(map_file, "billing", "Language", "-")
    else:
        set_cell(map_file, "orders", "Owner", "team-orders")
        rewrite_team_table(map_file, with_billing_note)
    kept = map_file.read_bytes()
    run, err = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert "unrecognized arguments" not in err, err
    assert run.code == 0, run.out
    map_file.parent.mkdir(exist_ok=True)
    map_file.write_bytes(kept)
    if fill:
        set_cell(agents, "billing", "Owner", "team-billing")
    return ws, table_lines(written(agents))


@pytest.mark.parametrize("fill", [False, True], ids=["TC-34", "TC-35"])
@pytest.mark.parametrize("then", ["way-back", "write", "lookup"])
def test_an_interrupted_way_back_is_finished_by_the_next_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], then: str, fill: bool
) -> None:
    """team-map-on-demand-lookup#TC-34 (UC-03 E3, UC-02 A1) and #TC-35 (R4): `AGENTS.md`
    written by a way back and the map file not removed. The tables are the same (TC-34), or
    `AGENTS.md`'s is the fuller (TC-35: billing's filled language and the owner the team wrote
    there). A run with the option finishes the way back; one without it finishes the move from
    the fuller copy; the lookup reads the fuller copy, the map file's when they are the same."""
    ws, table = halted_way_back(tmp_path, capsys, fill)
    agents, map_file = ws / "AGENTS.md", map_of(ws)
    if then == "lookup":
        code = main(["team-map", "--workspace", str(ws)])
        out = capsys.readouterr().out.splitlines()
        assert code == 0, out
        # `read from` is the last line before the freshness tail (team-map-provenance#AC-06).
        read = "read from AGENTS.md" if fill else f"read from {MAP_FILE.as_posix()}"
        at = out.index(read) + 1
        if fill:
            assert out[:at] == [*table, read]
        names = [row.strip().strip("|").split("|")[0].strip() for row in table[2:]]
        tail = [line.partition(": ")[0] for line in out[at:-1]]
        assert tail == [f"freshness {name}" for name in names], out
        assert out[-1] == provenance.BLIND_SPOT, out
        return
    flags = ["--write", IN_AGENTS_MD] if then == "way-back" else ["--write"]
    run, err = si_caught(capsys, ws, *flags)
    assert "unrecognized arguments" not in err, err
    assert run.code == 0, run.out
    if then == "way-back":
        assert not map_file.exists()
        assert table_lines(written(agents)) == table
    else:
        assert pointer_lines(written(agents))
        assert table_lines(written(map_file)) == table
    if fill:
        billing = rows_of(written(agents if then == "way-back" else map_file))[
            "billing"
        ]
        assert (billing.language, billing.owner) == ("C#", "team-billing")


# --- Task 14's fix round: the order of the two writes, the way back from a fuller map file and
# the team's own text in the map file -----------------------------------------------------------

# Notes a team keeps in its map file below the kit's blocks, which no run of the kit writes.
NOTES = "\n## Notes the team keeps here\n\n- billing owner rotates monthly\n"


def _made_unwritable(path: Path) -> bool:
    """Read only, and whether opening `path` to write is now refused: not as root, which writes
    a read-only file."""
    path.chmod(stat.S_IRUSR)
    try:
        with path.open("r+b"):
            pass
    except PermissionError:
        return True
    return False


def texts_of(text: str) -> dict[str, str]:
    """The team-map rows of `text` as written, by service."""
    return {service: row.text for service, row in rows_of(text).items()}


def test_a_move_stopped_after_its_first_write_leaves_a_pair_the_next_write_finishes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-86 (UC-02 E3, design point 4): `AGENTS.md` cannot be
    written, so the move stops after its first write, the map file's. The map file holds the
    table the dry run proposed, `AGENTS.md` keeps every byte and the run ends stopped partway
    with exit 2: the interrupted pair, which the next write finishes once `AGENTS.md` can be
    written. Written the other way round, the stop would leave no map file."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    write(agents, old_layout())
    old = agents.read_bytes()
    proposed = texts_of(si(capsys, ws).out)
    try:
        if not _made_unwritable(agents):
            pytest.skip("a read-only file is still written here: counted, never a pass")
        run = si(capsys, ws, "--write")
    finally:
        agents.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert run.code == 2, run.out
    assert run.lines[-1] == service_index.STOPPED_PARTWAY, run.out
    assert agents.read_bytes() == old
    assert texts_of(written(map_of(ws))) == proposed
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert pointer_lines(written(agents))
    assert texts_of(written(map_of(ws))) == proposed


def test_a_way_back_that_cannot_write_agents_md_removes_no_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-87 (UC-03, design point 4): the way back writes `AGENTS.md`
    and only then removes the map file, so with `AGENTS.md` read only it stops with exit 2
    having written and removed nothing: the table is still in the map file. In the other order
    the stop would leave the table in neither file."""
    ws = first_write(tmp_path, capsys)
    agents = ws / "AGENTS.md"
    before = snapshot(ws)
    try:
        if not _made_unwritable(agents):
            pytest.skip("a read-only file is still written here: counted, never a pass")
        run, err = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    finally:
        agents.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert "unrecognized arguments" not in err, err
    assert run.code == 2, run.out
    assert run.lines[-1] == service_index.STOPPED, run.out
    assert snapshot(ws) == before


def test_the_way_back_from_a_move_stopped_halfway_takes_the_fuller_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-88 (UC-03 E3, CH-10, R4): TC-19's S1, a move stopped after
    the map file, whose copy is the fuller one (portal's row, billing's language, and the owner
    the team then wrote for shipping, which no declared source gives back); and then the way
    back instead of the move. `AGENTS.md` takes the map file's table and the map file is
    removed; read from the old table, shipping's owner would be lost."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    billing = (
        "| billing | - | - | billing/AGENTS.md | `dotnet test` | BillingApi@v1 "
        "| orders-api@v1,ShippingApi@v2 |"
    )
    s0 = old_layout([billing, FL_ROWS[1], FL_ROWS[3]])
    write(agents, s0)
    assert si(capsys, ws, "--write").code == 0
    write(agents, s0)
    set_owner(map_of(ws), "shipping", "team-shipping")
    fuller = texts_of(written(map_of(ws)))
    run, err = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert "unrecognized arguments" not in err, err
    assert run.code == 0, run.out
    assert not map_of(ws).exists()
    assert texts_of(written(agents)) == fuller
    assert rows_of(written(agents))["shipping"].owner == "team-shipping"


def test_the_way_back_stops_on_text_the_team_wrote_in_the_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-89 (UC-03 E4, CH-14): notes the team keeps in the map file
    below its blocks would go with the file, so the way back stops, in its dry run too, naming
    the notes' first line and writing nothing. Once the team moves them out, the way back goes
    through: the map file's own header and blank lines are no reason to stop."""
    ws = first_write(tmp_path, capsys)
    agents, map_file = ws / "AGENTS.md", map_of(ws)
    with map_file.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(NOTES)
    line = line_of(map_file, "## Notes the team keeps here")
    before = snapshot(tmp_path)
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        run, err = si_caught(capsys, ws, *flags)
        assert "unrecognized arguments" not in err, err
        assert run.code == 2, run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        assert f"{MAP_FILE.as_posix()}:{line} holds text outside" in stop_line(run), (
            run.out
        )
        assert snapshot(tmp_path) == before
    edit(map_file, NOTES, "")
    run, _ = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert run.code == 0, run.out
    assert not map_file.exists()
    assert table_lines(written(agents))


def test_the_way_back_with_no_agents_md_writes_one_under_the_header_of_both_layouts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-90 (UC-03; Task 5, `HEADER`): a map file with no `AGENTS.md`
    beside it, the pointer's file deleted. The way back writes `AGENTS.md` as a file the run
    creates opens, under the header that holds in either layout, then the table and the
    overview, and removes the map file."""
    ws = first_write(tmp_path, capsys)
    agents, map_file = ws / "AGENTS.md", map_of(ws)
    table = table_lines(written(map_file))
    agents.unlink()
    run, err = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert "unrecognized arguments" not in err, err
    assert run.code == 0, run.out
    assert not map_file.exists()
    text = written(agents)
    assert text.splitlines()[: len(service_index.HEADER)] == list(service_index.HEADER)
    assert table_lines(text) == table
    assert OVERVIEW_BEGIN in text


@pytest.mark.parametrize("other", [False, True], ids=["emptied", "kept"])
def test_the_way_back_removes_the_ai_folder_the_map_file_leaves_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], other: bool
) -> None:
    """team-map-on-demand-lookup#TC-91 (UC-03 postconditions, CH-16): the way back removes `.ai/`
    when the map file was all it held, and says so on the line before `AGENTS.md`'s, the last;
    a `.ai/` that holds anything else stays, with what it holds, and the run names no removal."""
    ws = first_write(tmp_path, capsys)
    folder = map_of(ws).parent
    if other:
        write(folder / "learnings.md", "# Learnings\n")
    run, err = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert "unrecognized arguments" not in err, err
    assert run.code == 0, run.out
    assert not map_of(ws).exists()
    removed = f"removed {MAP_FILE.parent.as_posix()}, which the map file left empty"
    if other:
        assert written(folder / "learnings.md") == "# Learnings\n"
        assert removed not in run.lines, run.out
    else:
        assert not folder.exists()
        assert run.lines[-2] == removed, run.out


@contextmanager
def _folder_held(folder: Path) -> Generator[bool]:
    """Make the system refuse to remove `folder`, and say whether it does. Real state, no code
    replaced: on Windows a child process whose working directory it is; elsewhere its parent
    made read only, which root ignores."""
    if os.name == "nt":
        holder = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(120)"], cwd=folder
        )
        try:
            yield True
        finally:
            holder.kill()
            holder.wait()
        return
    parent = folder.parent
    mode = stat.S_IMODE(parent.stat().st_mode)
    parent.chmod(0o555)
    try:
        yield not os.access(parent, os.W_OK)
    finally:
        parent.chmod(mode)


def test_a_way_back_stopped_at_the_emptied_ai_folder_says_both_files_are_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-93 (UC-03, CH-16, CH-19): the emptied `.ai/` held, so the
    system refuses to remove it. The way back has still written `AGENTS.md` and removed the map
    file, and says so: the move-back line and `AGENTS.md`'s size line come before the stop line
    naming `.ai`, the last line says only what the lines above name was written, and it exits 2.
    Skipped where the hold does not hold (root): counted, never a pass."""
    ws = first_write(tmp_path, capsys)
    agents, map_file = ws / "AGENTS.md", map_of(ws)
    folder = map_file.parent
    if os.name != "nt":
        # The hold refuses every new file in the team's folder, a write's temporary file too: so
        # `AGENTS.md` links to a file in another folder, and no `CLAUDE.md` is there to write.
        rules = ws / "rules" / "AGENTS.md"
        rules.parent.mkdir()
        agents.rename(rules)
        agents.symlink_to(rules)
        (ws / "CLAUDE.md").unlink()
    with _folder_held(folder) as held:
        if not held:
            pytest.skip(
                "a read-only folder's child is still removed here: counted, never a pass"
            )
        run, err = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert "unrecognized arguments" not in err, err
    assert run.code == 2, run.out
    assert run.lines[-1] == service_index.STOPPED_PARTWAY, run.out
    assert not map_file.exists() and folder.is_dir()
    assert table_lines(written(agents))
    size = f"AGENTS.md: {agents.stat().st_size} bytes after writing"
    moved = [i for i, line in enumerate(run.lines) if "moved back to AGENTS.md" in line]
    stop = [
        i
        for i, line in enumerate(run.lines)
        if line.startswith(".ai: could not measure")
    ]
    assert moved and size in run.lines and stop, run.out
    assert moved[0] < run.lines.index(size) < stop[0], run.out


def test_a_service_name_with_a_pipe_stops_the_run_before_the_pointer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-92 (UC-01, CH-17): a row the team wrote for a service whose
    name holds an escaped pipe would put a pipe into the pointer's `Services:` line, and a line
    with a pipe reads as a table, so every later run would stop at the pointer. The run stops
    first, its dry run too, naming the row's line and writing nothing; the old layout, which
    writes no pointer, still goes through."""
    ws = first_write(tmp_path, capsys)
    map_file = map_of(ws)
    last = table_row(map_file, "shipping")
    # The map a write made has eight columns, Clone URL last (team-project-collaboration,
    # design C1), so the team's row holds eight cells.
    edit(map_file, last + "\n", last + "\n| a\\|b | - | - | - | - | - | - | - |\n")
    line = line_of(map_file, "| a\\|b |")
    before = snapshot(tmp_path)
    for flags in ([], ["--write"]):
        run, err = si_caught(capsys, ws, *flags)
        assert "unrecognized arguments" not in err, err
        assert run.code == 2, run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        stop = stop_line(run)
        assert f"{MAP_FILE.as_posix()}:{line}: the service " in stop, stop
        assert "holds a pipe" in stop, stop
        assert snapshot(tmp_path) == before
    run, _ = si_caught(capsys, ws, "--write", IN_AGENTS_MD)
    assert run.code == 0, run.out
    assert table_lines(written(ws / "AGENTS.md"))


# --- team-map-provenance: the way back past a provenance block ------------------------------
#
# The way back reads a provenance block whose markers are whole as the map file's own, beside the
# team-map and overview blocks, and never reads what it holds. A block whose markers are broken
# is not the kit's block, so its first line is text the team wrote. Each case starts from a
# write, which leaves its block below the overview, and puts a body of its own between that
# block's markers, breaks them, or adds a block or a line by hand.

TEAM_NOTE = "A note the team wrote."
# What a planted block holds: nothing, records as a write records them, and lines no record
# grammar accepts. The way back reads none of them.
PROVENANCE_BODIES: dict[str, tuple[str, ...]] = {
    "empty": (),
    "records": (
        "service billing",
        "kit Language C#",
        "kit Rules file billing/AGENTS.md",
        "file AGENTS.md sha256:4be2653cb6ba86c8",
        "file billing.csproj",
        "",
        "service orders",
        "kit Rules file orders/AGENTS.md",
        "file pyproject.toml",
    ),
    # Two marker lines of a conflict and no closing one: a whole conflict as git leaves
    # one is named by every reader since team-project-collaboration (design C3), the way
    # back too (`test_a_merge_conflict_in_the_map_file_stops_every_write`).
    "unparsed": ("<<<<<<< HEAD", "| not | a record |", "======= theirs"),
}
# Each kit block's markers: the provenance block's from its module, the other two as this file
# reads them.
KIT_MARKERS = {
    workspace.TEAM_MAP: (TEAM_MAP_BEGIN, TEAM_MAP_END),
    workspace.OVERVIEW: (OVERVIEW_BEGIN, OVERVIEW_END),
    workspace.PROVENANCE: (provenance.BEGIN, provenance.END),
}


def plant_provenance(map_file: Path, body: Sequence[str] | None = None) -> int:
    """The provenance block a write left below the overview of `map_file`, after a blank line,
    and last in the file, with `body` put between its markers by hand, or as written when `body`
    is None; the number of its first line, the begin marker."""
    lines = written(map_file).split("\n")
    begin = lines.index(provenance.BEGIN)
    assert lines[begin - 2 : begin] == [OVERVIEW_END, ""], lines
    assert lines[-2:] == [provenance.END, ""], lines
    if body is not None:
        lines[begin + 1 : -2] = body
        write(map_file, "\n".join(lines))
    return line_of(map_file, provenance.BEGIN)


def named_lines(stop: str) -> list[int]:
    """The map file's line numbers a stop line names."""
    found = re.findall(rf"{re.escape(MAP_FILE.as_posix())}:([0-9]+)", stop)
    return [int(number) for number in found]


@pytest.mark.parametrize("body", [*PROVENANCE_BODIES, "as written"])
def test_the_way_back_reads_a_whole_provenance_block_as_the_map_files_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], body: str
) -> None:
    """team-map-provenance#TC-129's control (team-map-provenance#UC-02 E1):
    team-map-on-demand-lookup#TC-01's result, copied, the copy keeping the provenance block the
    write left below the overview, as written or with another body, and the original's block
    deleted. The way back's dry run and the way back print the same lines and exit on the copy
    as on the original without the block, but for the block's line after the move
    (team-map-provenance#UC-02 step 5), whatever the block holds; the dry run writes nothing
    and the way back removes the map file, block and all."""
    plain = first_write(tmp_path / "plain", capsys)
    planted = tmp_path / "planted" / plain.name
    shutil.copytree(plain, planted, symlinks=True)
    without_block(plain)
    plant_provenance(map_of(planted), PROVENANCE_BODIES.get(body))
    before = snapshot(planted)
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        expected, _ = si_caught(capsys, plain, *flags)
        run, err = si_caught(capsys, planted, *flags)
        assert "unrecognized arguments" not in err, err
        assert expected.code == 0, expected.out
        shown = with_block_line(expected.lines, flags)
        assert (run.code, run.lines) == (expected.code, shown), run.out
        if flags == [IN_AGENTS_MD]:
            assert snapshot(planted) == before
    assert not map_of(planted).exists()
    assert written(planted / "AGENTS.md") == written(plain / "AGENTS.md")


def assert_stops_at_the_teams_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ws: Path, note: int
) -> None:
    """The way back's dry run and the way back on `ws` each stop with exit 2 at line `note` of
    the map file, naming no line of its one provenance block, and write nothing."""
    map_file = map_of(ws)
    begin, end = line_of(map_file, provenance.BEGIN), line_of(map_file, provenance.END)
    block = range(begin, end + 1)
    assert note not in block
    before = snapshot(tmp_path)
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        run, err = si_caught(capsys, ws, *flags)
        assert "unrecognized arguments" not in err, err
        assert run.code == 2, run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        stop = stop_line(run)
        assert (
            f"{MAP_FILE.as_posix()}:{note} holds text outside its header and its blocks, "
            "which the way back would remove with the file" in stop
        ), stop
        assert named_lines(stop) == [note], stop
        assert not set(named_lines(stop)) & set(block), stop
        assert snapshot(tmp_path) == before


# The kit's own form of the line, for a second specs repository that the team wrote down by hand.
MOBILE_LOCATION = (
    "Spec location: the specs repository `mobile-specs`, `mobile-specs/.specs/`"
)
# A line of the team's own in the block that holds the table, by where it stands: the line it stands
# before, or None for the block's end marker, and the lines planted there.
IN_THE_BLOCK: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "above the table": (HEADER_ROW.removesuffix(" |"), (TEAM_NOTE, "")),
    "below the table": (None, ("", TEAM_NOTE)),
    "in a code block below it": (None, ("```text", TEAM_NOTE, "```")),
    "a Spec location in a code block": (None, ("```text", PARENT_LOCATION, "```")),
    "after a Spec location": (
        HEADER_ROW.removesuffix(" |"),
        (f"{PARENT_LOCATION} {TEAM_NOTE}", ""),
    ),
    "a second Spec location": (
        HEADER_ROW.removesuffix(" |"),
        (MOBILE_LOCATION, ""),
    ),
    "another Spec location above the kit's": (PARENT_LOCATION, (MOBILE_LOCATION,)),
    "the kit's Spec location again": (None, ("", PARENT_LOCATION)),
}


@pytest.mark.parametrize("place", list(IN_THE_BLOCK))
@pytest.mark.parametrize("table", ["to be moved", "map file", "old layout", "way back"])
def test_a_line_the_team_wrote_in_the_maps_block_stops_a_run_and_is_never_dropped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], table: str, place: str
) -> None:
    """A write composes the block that holds the table anew, so a line in it that is no part of the
    table would be gone. The dry run and the write stop with exit 2 at that line and write nothing,
    wherever the table stands and wherever it goes. The line moved as the stop says, the write goes
    through and the line stands where it was moved to."""
    ws, tracked = fl_with_map_folder(tmp_path)
    old = table in ("to be moved", "old layout")
    path = ws / "AGENTS.md" if old else map_of(ws)
    if old:
        write(path, old_layout())
    else:
        flags = ("--tracked-location", str(tracked), "--write")
        assert si(capsys, ws, *flags).code == 0
    option = [IN_AGENTS_MD] if table in ("old layout", "way back") else []
    before, planted = IN_THE_BLOCK[place]
    lines = written(path).split("\n")
    end = TEAM_MAP_END if before is None else before
    at = next(at for at, line in enumerate(lines) if line.startswith(end))
    write(path, "\n".join([*lines[:at], *planted, *lines[at:]]))
    first = at + 1 + next(n for n, line in enumerate(planted) if line)
    # The way back removes the map file, so there the text has to leave the file.
    out = (
        "out of the map file" if table == "way back" else "below the block's end marker"
    )
    held = snapshot(tmp_path)
    for flags in ((), ("--write",)):
        run = si(capsys, ws, *option, *flags)
        assert run.code == 2, run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        assert stop_line(run) == (
            f"could not measure: {path.relative_to(ws).as_posix()}:{first} holds text inside the "
            "team-map block that is no part of its table, which a write would remove; move that "
            f"text {out}, then run again"
        )
        assert snapshot(tmp_path) == held
    write(path, "\n".join(lines))
    kept = ws / "AGENTS.md" if table == "way back" else path
    if kept == path:
        edit(path, TEAM_MAP_END, f"{TEAM_MAP_END}\n\n{TEAM_NOTE}")
    else:
        write(kept, f"{written(kept)}\n{TEAM_NOTE}\n")
    run = si(capsys, ws, *option, "--write")
    assert run.code == 0, run.out
    assert written(kept).count(TEAM_NOTE) == 1


def test_a_line_the_team_wrote_stops_a_run_also_where_the_move_stopped_halfway(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The table still stands in `AGENTS.md` beside a map file that holds every row of it: the next
    write puts the pointer in its place, so the team's line in it would go."""
    ws = first_write(tmp_path, capsys)
    path = ws / "AGENTS.md"
    write(path, old_layout().replace(TEAM_MAP_END, f"\n{TEAM_NOTE}\n{TEAM_MAP_END}"))
    held = snapshot(tmp_path)
    for flags in ((), ("--write",)):
        run = si(capsys, ws, *flags)
        assert run.code == 2, run.out
        said = (
            f"AGENTS.md:{line_of(path, TEAM_NOTE)} holds text inside the team-map block"
        )
        assert said in stop_line(run), run.out
        assert snapshot(tmp_path) == held
    write(path, old_layout())
    assert si(capsys, ws, "--write").code == 0
    assert "|" not in "".join(pointer_lines(written(path)))


# Lines of the team's own in the form of the kit's.
OLD_SERVICES = "Services: retired-billing, retired-orders"
OWN_KIT = "Team kit: 9.9.9, packs ours"
# A line of the team's own in the pointer, by where it stands: the line of the pointer it goes with,
# and what that line becomes.
IN_THE_POINTER: dict[str, tuple[str, tuple[str, ...]]] = {
    "above the heading": ("## Team map", (TEAM_NOTE, "", "## Team map")),
    "right below the services": ("Services: ", ("{line}", TEAM_NOTE)),
    "below the sentence": ("Their team map", ("{line}", "", TEAM_NOTE)),
    "in a comment": ("Their team map", ("{line}", "", f"<!-- {TEAM_NOTE} -->")),
    "in a code block": ("Their team map", ("{line}", "```text", TEAM_NOTE, "```")),
    "after the services": ("Services: ", (f"{{line}}. {TEAM_NOTE}",)),
    "after a service": ("Services: ", ("{line} (the team of the shop)",)),
    "around a service": (
        "Services: ",
        ("Services: [billing](https://example.test/billing), orders",),
    ),
    "a full stop after the services": ("Services: ", ("{line}.",)),
    "after the team kit": ("Team kit: ", (f"{{line}}. {TEAM_NOTE}",)),
    "after the sentence": ("Their team map", (f"{{line}} {TEAM_NOTE}",)),
    "a second Spec location": ("Spec location: ", ("{line}", MOBILE_LOCATION)),
    "a Spec location above the kit's": ("Spec location: ", (MOBILE_LOCATION, "{line}")),
    "a second Services line": ("Services: ", ("{line}", OLD_SERVICES)),
    "a Services line above the kit's": ("Services: ", (OLD_SERVICES, "{line}")),
    "a Services line in a paragraph of its own": (
        "Their team map",
        ("{line}", "", OLD_SERVICES),
    ),
    "a second Team kit line": ("Team kit: ", ("{line}", OWN_KIT)),
    "a Team kit line above the kit's": ("Team kit: ", (OWN_KIT, "{line}")),
}


@pytest.mark.parametrize(
    ("layout", "place"),
    [
        *(("parent", place) for place in IN_THE_POINTER),
        ("specs", "after the sentence"),
        ("specs", "a second Spec location"),
    ],
)
def test_a_line_the_team_wrote_in_the_pointer_stops_a_run_and_is_never_dropped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, place: str
) -> None:
    """A write composes the pointer anew too, and the way back puts the table in its place, so a
    line of the team's own in it would be gone. Each run stops with exit 2 at that line and writes
    nothing. The line moved as the stop says, the write goes through and the line stays."""
    ws, tracked = fl_with_map_folder(tmp_path, layout)
    kit = 'release = "1.4.0"\npacks = ["core", "python"]\n'
    write(tracked / team_project.TEAM_KIT_FILE, kit)
    flags = ("--tracked-location", str(tracked), "--write")
    assert si(capsys, ws, *flags).code == 0
    path = tracked / "AGENTS.md"
    whole = written(path)
    start, planted = IN_THE_POINTER[place]
    lines = whole.split("\n")
    (at,) = [at for at, line in enumerate(lines) if line.startswith(start)]
    becomes = [text.replace("{line}", lines[at]) for text in planted]
    write(path, "\n".join([*lines[:at], *becomes, *lines[at + 1 :]]))
    first = at + 1 + next(n for n, text in enumerate(becomes) if text not in lines)
    held = snapshot(tmp_path)
    for option in ((), ("--write",), (IN_AGENTS_MD,), (IN_AGENTS_MD, "--write")):
        run = si(capsys, ws, *option)
        assert run.code == 2, run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        assert stop_line(run) == (
            f"could not measure: {path.relative_to(ws).as_posix()}:{first} holds text inside the "
            "team-map block that is no part of the pointer, which a write would remove. Where the "
            "pointer holds two `Services:` or two `Team kit:` lines, look at both first: this one may "
            "be the kit's, and the other one your team's. Move your team's text below the block's end "
            "marker, delete an older line of the kit's, such as one that a merge kept, then run again"
        )
        assert snapshot(tmp_path) == held
    write(path, whole.replace(TEAM_MAP_END, f"{TEAM_MAP_END}\n\n{TEAM_NOTE}"))
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert written(path).count(TEAM_NOTE) == 1


@pytest.mark.parametrize("option", [(), ("--write",), (IN_AGENTS_MD,)])
@pytest.mark.parametrize(
    "line", [OLD_SERVICES, "Services: billing, portal, shipping, legacy", OWN_KIT]
)
def test_of_two_lines_of_one_form_a_stop_names_the_teams_after_the_map_or_the_kit_file_changed(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    line: str,
    option: tuple[str, ...],
) -> None:
    """A row went and the team moved to another release since the last write, so no line of the
    pointer is the one that this run writes. Whoever moved the line that the stop named, had it been
    the kit's, would lose the team's line to the next write."""
    ws, tracked = fl_with_map_folder(tmp_path)
    kit = tracked / team_project.TEAM_KIT_FILE
    write(kit, 'release = "1.4.0"\npacks = ["core", "python"]\n')
    flags = ("--tracked-location", str(tracked), "--write")
    assert si(capsys, ws, *flags).code == 0
    edit(map_of(ws), f"{table_row(map_of(ws), 'orders')}\n", "")
    edit(kit, "1.4.0", "1.4.1")
    path = ws / "AGENTS.md"
    start = line[: line.index(":") + 1]
    edit(path, f"\n{start}", f"\n{line}\n{start}")
    run = si(capsys, ws, *option)
    assert run.code == 2, run.out
    assert f"AGENTS.md:{line_of(path, line)} holds text inside" in stop_line(run)


# The pointer's lines below its Spec location line as each release from 1.1.0 on writes them: made
# with `service-index --write` from an export of each release's tag, never typed from memory. 1.1.0
# and 1.2.0 name the map file in one way, 1.3.0 and 1.4.0 in another, by layout; 1.5.0 adds the team
# kit. A release that rewords one adds its text here and keeps these.
POINTERS_IN_USE: dict[str, tuple[str, ...]] = {
    "1.1.0 and 1.2.0": (
        "Services: billing, orders",
        "",
        "Their team map is `.ai/team-map.md`, which no instruction file loads: before you classify "
        "or plan a task under the workspace, read the whole table there, or print it with the kit's "
        "`team-map` command.",
    ),
    "1.3.0 and 1.4.0, parent": (
        "Services: billing, orders",
        "",
        "Their team map, which no instruction file loads, is `.ai/team-map.md` in the workspace "
        "folder: before you classify or plan a task under the workspace, read the whole table "
        "there, or print it with the kit's `team-map` command.",
    ),
    "1.3.0 and 1.4.0, specs": (
        "Services: billing, orders",
        "",
        "Their team map, which no instruction file loads, is `.ai/team-map.md` in the specs "
        "repository `specs`, `specs/.ai/team-map.md` from the workspace folder: before you classify "
        "or plan a task under the workspace, read the whole table there, or print it with the kit's "
        "`team-map` command.",
    ),
    "1.5.0, parent": (
        "Services: billing, orders",
        "Team kit: 1.4.0, packs core, python, other plugins acme-tools, and a value that is no pack "
        "name",
        "",
        "Their team map, which no instruction file loads, is `.ai/team-map.md` in the workspace "
        "folder: before you classify or plan a task under the workspace, read the whole table "
        "there, or print it with the kit's `team-map` command.",
    ),
}
# What happens to a pointer that nobody edits by hand.
UNEDITED: dict[str, Callable[[str], str]] = {
    "as written": lambda text: text,
    "with CRLF": lambda text: text.replace("\n", "\r\n"),
    # A formatter that breaks long lines of text does it again after each write.
    "with long lines broken": lambda text: "\n".join(
        line
        if line.startswith("<!--")
        else textwrap.fill(line, 60, break_on_hyphens=False)
        for line in text.split("\n")
    ),
    # Its row was deleted from the map, or the specs repository has another name since.
    "with a service of old": lambda text: text.replace(
        "Services: billing", "Services: audit, billing"
    ),
    "with the older name of the specs repository": lambda text: text.replace(
        "`specs", "`old-specs"
    ),
    # Its row was deleted, and the team kit file names another release and packs since.
    "with the lines of an older map and kit file": lambda text: text.replace(
        "Services: billing", "Services: audit"
    ).replace("Team kit: 1.4.0, packs core, python", "Team kit: 1.3.0, packs core"),
    # No folder had a name that goes into a table cell, so the kit named no service.
    "with no service named": lambda text: text.replace(
        "Services: billing, orders", "Services: "
    ),
}


@pytest.mark.parametrize("release", list(POINTERS_IN_USE))
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_no_run_stops_at_a_pointer_that_only_the_kit_wrote(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, release: str
) -> None:
    """The pointer of each release, unedited, in either layout, since a team can move from one to
    the other: every run goes on, and the write brings today's pointer."""
    ws, tracked = fl_with_map_folder(tmp_path, layout)
    flags = ("--tracked-location", str(tracked), "--write")
    assert si(capsys, ws, *flags).code == 0
    path = tracked / "AGENTS.md"
    today = written(path)
    location = PARENT_LOCATION if layout == "parent" else SPECS_LOCATION
    begin, end = today.index(location), today.index(TEAM_MAP_END)
    older = "\n".join((location, "", *POINTERS_IN_USE[release], ""))
    for state, left in UNEDITED.items():
        write(path, left(f"{today[:begin]}{older}{today[end:]}").encode())
        for option in ((), (IN_AGENTS_MD,), ("--write",)):
            run = si(capsys, ws, *option)
            assert run.code == 0, (state, run.out)
        assert written(path).split() == today.split(), state


def test_a_service_whose_name_holds_a_blank_is_no_text_of_the_teams(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The pointer names it while it has a row, and still does once the row is deleted: then the
    map's record of the last write tells that the name is no text the team added."""
    ws, tracked = fl_with_map_folder(tmp_path)
    plant_repository(ws, "old shop", {"go.mod": "module example.test/shop\n"})
    flags = ("--tracked-location", str(tracked), "--write")
    assert si(capsys, ws, *flags).code == 0
    assert "old shop" in services_named(pointer_lines(written(ws / "AGENTS.md")))
    assert si(capsys, ws).code == 0
    _remove_tree(ws / "old shop")
    edit(map_of(ws), f"{table_row(map_of(ws), 'old shop')}\n", "")
    for option in ((), ("--write",)):
        run = si(capsys, ws, *option)
        assert run.code == 0, run.out
    assert "old shop" not in written(ws / "AGENTS.md")


@pytest.mark.parametrize("left", ["row", "folder"])
def test_a_name_with_a_blank_is_known_by_its_row_or_its_folder_where_the_map_holds_no_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], left: str
) -> None:
    """A map of 1.1.0 or 1.2.0 holds no record of a write. The kit's line in the pointer then stops
    no run while the service has its row, though nobody cloned it here, or its folder, though its
    row was deleted."""
    ws, tracked = fl_with_map_folder(tmp_path)
    plant_repository(ws, "old shop", {"go.mod": "module example.test/shop\n"})
    flags = ("--tracked-location", str(tracked), "--write")
    assert si(capsys, ws, *flags).code == 0
    text = written(map_of(ws))
    write(map_of(ws), text[: text.index(provenance.BEGIN)])
    if left == "row":
        _remove_tree(ws / "old shop")
    else:
        edit(map_of(ws), f"{table_row(map_of(ws), 'old shop')}\n", "")
    assert "old shop" in services_named(pointer_lines(written(ws / "AGENTS.md")))
    for option in ((), (IN_AGENTS_MD,)):
        run = si(capsys, ws, *option)
        assert run.code == 0, run.out


@pytest.mark.parametrize("gap", ["a blank line", "no blank line"])
def test_text_the_team_wrote_below_a_provenance_block_stops_the_way_back_at_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], gap: str
) -> None:
    """team-map-provenance#TC-129 (team-map-provenance#UC-02 E1;
    team-map-on-demand-lookup#UC-03 E4): a line the team wrote below a whole provenance block,
    after a blank line or on the line right after its end marker, is the first text the way back
    would remove with the map file. Both runs stop with exit 2 at that line, naming no line of
    the block, and write nothing. The control, the same copy without the line, is the case
    above."""
    ws = first_write(tmp_path, capsys)
    map_file = map_of(ws)
    plant_provenance(map_file, PROVENANCE_BODIES["records"])
    last = line_of(map_file, provenance.END)
    blank = "\n" if gap == "a blank line" else ""
    write(map_file, f"{written(map_file)}{blank}{TEAM_NOTE}\n")
    note = line_of(map_file, TEAM_NOTE)
    assert note == last + (2 if blank else 1)
    assert_stops_at_the_teams_line(tmp_path, capsys, ws, note)


def test_text_the_team_wrote_right_above_a_provenance_block_stops_the_way_back_at_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-129's other side (team-map-provenance#UC-02 E1): a line the team
    wrote on the line right above a whole provenance block's begin marker, no blank line
    between, stops both runs with exit 2 at that line, naming no line of the block."""
    ws = first_write(tmp_path, capsys)
    map_file = map_of(ws)
    plant_provenance(map_file, PROVENANCE_BODIES["records"])
    edit(map_file, f"\n{provenance.BEGIN}\n", f"\n{TEAM_NOTE}\n{provenance.BEGIN}\n")
    note = line_of(map_file, TEAM_NOTE)
    assert note == line_of(map_file, provenance.BEGIN) - 1
    assert_stops_at_the_teams_line(tmp_path, capsys, ws, note)


@pytest.mark.parametrize("broken", ["end deleted", "begin misspelt", "second begin"])
def test_a_provenance_block_with_a_broken_marker_stops_the_way_back_at_its_first_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], broken: str
) -> None:
    """team-map-provenance#TC-130 (a) and (b) (team-map-provenance#UC-02 E2): a provenance
    block whose end marker is deleted, whose begin marker's id is misspelt (an end with no
    begin) or that holds a second begin before its end is not the kit's block, so its first line
    is the team's text: both runs stop with exit 2 there, and never with the marker refusal of
    the provenance id. Nothing is written."""
    ws = first_write(tmp_path, capsys)
    map_file = map_of(ws)
    first = plant_provenance(map_file, PROVENANCE_BODIES["records"])
    if broken == "end deleted":
        edit(map_file, f"{provenance.END}\n", "")
    elif broken == "begin misspelt":
        provenanc = workspace.PROVENANCE[:-1]
        edit(map_file, f"begin {workspace.PROVENANCE} ", f"begin {provenanc} ")
    else:
        edit(map_file, "\nservice orders\n", f"\n{provenance.BEGIN}\nservice orders\n")
    before = snapshot(tmp_path)
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        run, err = si_caught(capsys, ws, *flags)
        assert "unrecognized arguments" not in err, err
        assert run.code == 2, run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        stop = stop_line(run)
        assert f"{MAP_FILE.as_posix()}:{first} holds text outside" in stop, stop
        assert named_lines(stop) == [first], stop
        assert f"marker of {workspace.PROVENANCE}" not in stop, stop
        assert snapshot(tmp_path) == before


@pytest.mark.parametrize("block", [workspace.OVERVIEW, workspace.TEAM_MAP])
def test_a_broken_marker_of_another_kit_block_beside_a_whole_provenance_block_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], block: str
) -> None:
    """team-map-provenance#TC-130 (c) (team-map-provenance#UC-02 E2): beside a whole provenance
    block, the overview's or the team map's end marker deleted still stops both runs with exit 2
    and today's refusal of that marker, never as the team's text. Nothing is written. The
    overview case guards `_team_text`'s own refusal. The team-map case guards an earlier one:
    `workspace.search_team_map` refuses the broken marker before `_team_text` runs, so no defect
    of `_team_text` can fail it; the function-level case below covers `_team_text` for that id."""
    ws = first_write(tmp_path, capsys)
    map_file = map_of(ws)
    plant_provenance(map_file, PROVENANCE_BODIES["records"])
    _, end = KIT_MARKERS[block]
    edit(map_file, f"{end}\n", "")
    before = snapshot(tmp_path)
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        run, err = si_caught(capsys, ws, *flags)
        assert "unrecognized arguments" not in err, err
        assert run.code == 2, run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        stop = stop_line(run)
        assert f"a begin marker of {block} with no end marker" in stop, stop
        assert "holds text outside" not in stop, stop
        assert snapshot(tmp_path) == before


# Parts a case puts below the overview, a blank line before each: a whole provenance block, one
# with a begin and no end, a stray end, one holding a second begin before its end, the team's line.
WHOLE = (provenance.BEGIN, "service billing", provenance.END)
OPEN = (provenance.BEGIN, "service orders")
STRAY = (provenance.END,)
TWICE = (*OPEN, provenance.BEGIN, "service web", provenance.END)
NOTE = (TEAM_NOTE,)
# Each case: its parts in order, and the part whose first line the stop names.
BESIDE_A_WHOLE_BLOCK: dict[str, tuple[tuple[tuple[str, ...], ...], int]] = {
    "whole, then a begin with no end": ((WHOLE, OPEN), 1),
    "whole, then a stray end": ((WHOLE, STRAY), 1),
    "whole, then a second begin": ((WHOLE, TWICE), 1),
    "whole, team text, then a begin with no end": ((WHOLE, NOTE, OPEN), 1),
    "a begin with no end, then whole": ((OPEN, WHOLE), 0),
}


def append_lines(path: Path, lines: Sequence[str]) -> int:
    """`lines` added at the end of `path`; the number of the first of them."""
    text = written(path)
    assert text.endswith("\n"), text
    write(path, text + "".join(f"{line}\n" for line in lines))
    return len(text.splitlines()) + 1


@pytest.mark.parametrize("gap", ["a blank line", "no blank line"])
@pytest.mark.parametrize("case", list(BESIDE_A_WHOLE_BLOCK))
def test_a_broken_provenance_block_beside_a_whole_one_stops_at_the_first_line_not_its_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str, gap: str
) -> None:
    """team-map-provenance#UC-02 E1 and E2 in one map file: a whole provenance block stays the
    file's own when another provenance block of the file is broken, and the broken block's lines
    count for nothing. Both runs stop with exit 2 at the first line that is not the file's own:
    the team's line before the broken block, else the broken block's first line (its begin, the
    stray end, the first of two begins); never at a line of the whole block, and never with the
    marker refusal of the provenance id. Nothing is written. A blank line stands between the
    parts, or none does, so that a refusal at the line right after a whole block's end marker is
    read again with that end marker kept."""
    ws = first_write(tmp_path, capsys)
    map_file = map_of(ws)
    begin = plant_provenance(map_file)
    written_block = set(range(begin, line_of(map_file, provenance.END) + 1))
    parts, stopped = BESIDE_A_WHOLE_BLOCK[case]
    lead = [""] if gap == "a blank line" else []
    starts = [append_lines(map_file, [*lead, *part]) + len(lead) for part in parts]
    first = starts[stopped]
    whole = written_block | {
        number
        for part, start in zip(parts, starts, strict=True)
        if part == WHOLE
        for number in range(start, start + len(part))
    }
    assert first not in whole
    before = snapshot(tmp_path)
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        run, err = si_caught(capsys, ws, *flags)
        assert "unrecognized arguments" not in err, err
        assert run.code == 2, run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        stop = stop_line(run)
        assert f"{MAP_FILE.as_posix()}:{first} holds text outside" in stop, stop
        assert named_lines(stop) == [first], stop
        assert not set(named_lines(stop)) & whole, stop
        assert f"marker of {workspace.PROVENANCE}" not in stop, stop
        assert snapshot(tmp_path) == before


def test_the_way_back_reads_two_whole_provenance_blocks_as_the_map_files_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#UC-02 E1 with a second whole block: the way back never reads a block,
    so every whole provenance block is the map file's own, and two of them change nothing. The
    copy keeps the block the write left and gets a second one below it; the dry run and the way
    back print the same lines and exit as on the original with its block deleted, but for the
    block's line after the move, printed once (team-map-provenance#UC-02 step 5), and the way
    back removes the map file with every block in it."""
    plain = first_write(tmp_path / "plain", capsys)
    planted = tmp_path / "planted" / plain.name
    shutil.copytree(plain, planted, symlinks=True)
    without_block(plain)
    map_file = map_of(planted)
    plant_provenance(map_file)
    last = line_of(map_file, provenance.END)
    second = append_lines(map_file, ["", *WHOLE]) + 1
    assert second > last
    assert written(map_file).count(provenance.BEGIN) == 2
    before = snapshot(planted)
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        expected, _ = si_caught(capsys, plain, *flags)
        run, err = si_caught(capsys, planted, *flags)
        assert "unrecognized arguments" not in err, err
        assert expected.code == 0, expected.out
        shown = with_block_line(expected.lines, flags)
        assert (run.code, run.lines) == (expected.code, shown), run.out
        if flags == [IN_AGENTS_MD]:
            assert snapshot(planted) == before
    assert not map_of(planted).exists()
    assert written(planted / "AGENTS.md") == written(plain / "AGENTS.md")


@pytest.mark.parametrize("block", list(KIT_MARKERS))
def test_only_the_provenance_id_reads_a_broken_block_as_the_teams_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], block: str
) -> None:
    """team-map-provenance#UC-02 E2 at the function the way back calls. The function level is
    added because the command line cannot reach the team-map half (team-map-provenance#CH-30):
    the run refuses a broken team-map marker before it reads the map file for the team's text,
    so only here can a case show that the refusal of each other id still reaches the caller. A
    begin marker with no end is the team's text at its line for the provenance id alone, and
    could not measure at that line, naming the id, for the other two."""
    ws = first_write(tmp_path, capsys)
    map_file = map_of(ws)
    plant_provenance(map_file, PROVENANCE_BODIES["records"])
    begin, end = KIT_MARKERS[block]
    at = line_of(map_file, begin)
    team_text = service_index._team_text  # pyright: ignore[reportPrivateUsage]
    assert team_text(ws, map_file) is None
    edit(map_file, f"{end}\n", "")
    if block == workspace.PROVENANCE:
        assert team_text(ws, map_file) == at
        return
    with pytest.raises(spec_tables.CouldNotMeasure) as refused:
        team_text(ws, map_file)
    assert refused.value.line == at, refused.value.what
    assert f"marker of {block} " in refused.value.what, refused.value.what


# --- team-map-provenance: one walk per service, the source classes and the stamp --------------
#
# A run without --in-agents-md digests every read file the walk found before any value is read,
# through the workspace guard and only when it is a regular file, and keeps the result on each
# repository's index as the stamp: paths relative to the service's folder, escaped as the
# provenance block records them, and the block's digest prefix.

_T = TypeVar("_T")
# The indexer's private reader and walk, which the pin and the one-walk cases reach.
Reader = service_index._Reader  # pyright: ignore[reportPrivateUsage]
Walk = service_index._Walk  # pyright: ignore[reportPrivateUsage]
# Seconds a run is given when a named pipe is planted (team-map-provenance#TC-18).
BOUND = 30.0
GRAPHQL_NAMES = (".graphql", ".gql")


def bounded(
    call: Callable[[], _T], pipes: Sequence[Path] = (), seconds: float = BOUND
) -> _T:
    """`call()` in a thread given `seconds` to end. An open of a pipe with no writer never
    returns, so a regression that opens one fails the case here instead of hanging the suite;
    each pipe is then opened for writing and closed, which ends such an open, and with it the
    thread."""
    results: list[_T] = []
    errors: list[BaseException] = []

    def target() -> None:
        try:
            results.append(call())
        except BaseException as error:  # handed back to the case's own thread below
            errors.append(error)

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        for _ in range(100):
            for pipe in pipes:
                with suppress(OSError):  # no reader waits on it at this moment
                    os.close(os.open(pipe, os.O_WRONLY | os.O_NONBLOCK))
            thread.join(0.1)
            if not thread.is_alive():
                break
        pytest.fail(f"the call did not end within {seconds:.0f} s: it opened a pipe")
    if errors:
        raise errors[0]
    return results[0]


def stamped(ws: Path, name: str) -> service_index.RepositoryIndex:
    """The index of the service `name` of `ws`, stamped, as a run without --in-agents-md asks."""
    repository = workspace.Repository(name, ws / name)
    return service_index.index_repository(ws, repository, stamp=True)


def stamped_repository(
    tmp_path: Path, files: Mapping[str, str | bytes], name: str = "repo"
) -> service_index.RepositoryIndex:
    """One initialised repository holding only `files`, indexed with a stamp."""
    ws = tmp_path / "ws"
    plant_repository(ws, name, files)
    return stamped(ws, name)


def stamped_files(index: service_index.RepositoryIndex) -> dict[str, str | None]:
    """The stamp's `file` records: escaped path to digest, None for a file with none."""
    return {
        record.path: record.digest
        for record in index.stamp
        if record.kind == service_index.FILE_RECORD
    }


def stamped_unread(index: service_index.RepositoryIndex) -> list[str]:
    """The escaped paths of the stamp's `unread` records, in their order."""
    return [
        record.path
        for record in index.stamp
        if record.kind == service_index.UNREAD_RECORD
    ]


def digest_of(data: bytes) -> str:
    """The stamp's digest of `data`, computed here: `sha256:` and the first 16 hex digits of
    SHA-256 over the bytes with every CRLF replaced by LF."""
    return "sha256:" + hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()[:16]


def parts_digest_of(parts: Mapping[str, object]) -> str:
    """The stamp's digest of a file's parts, computed here as the design's The digest fixes it
    (team-map-provenance#CH-39): the parts as JSON with sorted keys, `ensure_ascii` and the
    separators `,` and `:`, then `sha256:` and the first 16 hex digits of SHA-256 over its
    UTF-8 bytes."""
    text = json.dumps(parts, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def markdown_parts(
    test: str | None = None, routes: Sequence[str] = (), readable: bool = True
) -> dict[str, object]:
    """The parts of a root `AGENTS.md` or `README.md`, written out here with the design's kind
    tag: whether it could be read for its content, the command of its first `Test command:`
    line, and the lines of its Routes sections in document order."""
    return {
        "kind": "root-markdown",
        "readable": readable,
        "test": test,
        "routes": list(routes),
    }


def package_parts(
    parsed: bool = True, typescript: bool = False, test: str | None = None
) -> dict[str, object]:
    """The parts of a `package.json`, written out here with the design's kind tag: whether it
    parses as a JSON object, whether `typescript` is a key of its dependencies, and the root
    file's `scripts.test` string."""
    return {
        "kind": "package.json",
        "parsed": parsed,
        "typescript": typescript,
        "test": test,
    }


def run_section(run: Run, title: str) -> list[str]:
    """The lines of the run's `<title>` section, by the count its heading states."""
    (head,) = [at for at, line in enumerate(run.lines) if line.startswith(f"{title}: ")]
    count = int(run.lines[head].rpartition(": ")[2])
    return run.lines[head + 1 : head + 1 + count]


def surface_lines(run: Run) -> list[str]:
    return [line for line in run.lines if line.startswith("--- service-index")]


def test_each_service_is_walked_once_and_its_stamp_lists_that_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#UC-01 step 1 (team-map-provenance#D-19): one walk per service,
    handed to the reader, so the values and the stamp describe one listing. A recorder counts
    the walks; each stamp's `file` records are the source files of its service's one walk, less
    a `tsconfig.json` with no `package.json` in its folder (team-map-provenance#CH-39, rule 6;
    team-map-provenance#TC-174 plants one, which this fixture does not hold)."""
    ws = copy_four_language(tmp_path)
    walks: dict[str, list[list[Path]]] = {}
    real = service_index._walk  # pyright: ignore[reportPrivateUsage]

    def recorded(
        root: Path, inner: Sequence[Path] = (), left_out: Sequence[str] = ()
    ) -> Walk:
        walked = real(root, inner, left_out)
        walks.setdefault(root.name, []).append(list(walked.files))
        return walked

    # Replaces code with a recorder that calls through: the number of walks is the subject,
    # to prove the one-walk guard bites.
    monkeypatch.setattr(service_index, "_walk", recorded)
    indexes = service_index.index_workspace(ws, stamp=True)
    assert sorted(walks) == sorted(SERVICES), walks
    assert all(len(lists) == 1 for lists in walks.values()), walks
    for index in indexes:
        root = index.repository.path
        (files,) = walks[index.repository.name]
        names = {(path.parent, path.name) for path in files}
        sources = {
            path.relative_to(root).as_posix()
            for path in files
            if service_index.is_source(root, path)
            and (path.name != "tsconfig.json" or (path.parent, "package.json") in names)
        }
        assert sources, index.repository.name
        assert set(stamped_files(index)) == sources, index.repository.name


@pytest.mark.parametrize(
    ("plant", "proper", "text", "parts"),
    [
        pytest.param(
            "readme.md",
            "README.md",
            "# orders\n\nTest command: planted-readme-command\n",
            markdown_parts("planted-readme-command"),
            id="readme",
        ),
        pytest.param(
            "makefile",
            "Makefile",
            ".PHONY: test\n\ntest:\n\tplanted-make-command\n",
            None,
            id="makefile",
        ),
    ],
)
def test_a_root_file_named_in_another_case_gives_no_value_and_no_stamped_file(
    tmp_path: Path,
    plant: str,
    proper: str,
    text: str,
    parts: Mapping[str, object] | None,
) -> None:
    """team-map-provenance#R-13 (team-map-provenance#D-19): the readers find a root file by the
    walk's own name text, so a root `readme.md` or `makefile` is no source on any system: no
    value and no stamped file. The plant goes into orders, which holds no root `README.md` and
    no `Makefile` (a name written beside one that differs only by case keeps the first name on
    a volume that ignores case), with orders' own `Test command:` line taken out so that the
    plant would decide. The same text under the proper name, in a copy of its own, gives the
    value and is stamped (the control). Linux and macOS compare `Path` names exactly, so no
    system the build runs on shows R-13 by itself: the task's mutation run fires this case at a
    root-file lookup that ignores case and at one that opens a built path. The control's
    `README.md` is stamped with the digest of its parts, its command and no Routes line, and its
    `Makefile` with the digest of its bytes (team-map-provenance#CH-39)."""
    indexes: dict[str, service_index.RepositoryIndex] = {}
    for folder, name in (("plant", plant), ("control", proper)):
        ws = copy_four_language(tmp_path / folder)
        edit(ws / "orders" / "AGENTS.md", "Test command: uv run pytest\n", "")
        write(ws / "orders" / name, text)
        indexes[folder] = stamped(ws, "orders")
    planted, control = indexes["plant"], indexes["control"]
    # The value first: a reader that found the plant reads its command.
    assert found(planted, "Test command") == [], found(planted, "Test command")
    assert not [item for item in planted.found if item.path.name == plant]
    assert not [item for item in planted.listed if item.path.name == plant]
    assert plant not in stamped_files(planted), planted.stamp
    assert [item.path.name for item in found(control, "Test command")] == [proper]
    expected = digest_of(text.encode()) if parts is None else parts_digest_of(parts)
    assert stamped_files(control)[proper] == expected


@pytest.mark.parametrize(
    ("tsconfig", "language"),
    [
        pytest.param("tsconfig.json", "JavaScript", id="at-the-root"),
        pytest.param("web/tsconfig.json", "TypeScript", id="beside"),
    ],
)
def test_a_tsconfig_json_names_typescript_only_beside_the_package_json_that_decides(
    tmp_path: Path, tsconfig: str, language: str
) -> None:
    """team-map-provenance#R-13 at `_language`'s `tsconfig.json` test (the design's Source
    classes: only its presence beside a `package.json` decides TypeScript): the first Language
    hit is `web/package.json`, which declares no TypeScript dependency. A `tsconfig.json` at the
    service's root is not beside it, so the language is JavaScript; one in `web/` is, and the
    language is TypeScript (the control)."""
    index = one_repository(tmp_path, {"web/package.json": "{}\n", tsconfig: "{}\n"})
    (hit,) = found(index, "Language")
    shown = spec_tables.shown(hit.path, index.repository.path)
    assert (shown, hit.value) == ("web/package.json", language)


def test_a_read_file_edited_after_its_digest_keeps_the_older_digest_and_the_newer_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#R-02: every read file is digested before any value is read, so a
    file edited between its digest and its read leaves the stamp holding the digest of the bytes
    before the edit while the value read is the edited one, and the next lookup reads `changed
    since read`: the safe direction."""
    ws = copy_four_language(tmp_path)
    document = ws / "orders" / "openapi.yaml"
    before = document.read_bytes()
    after = before.replace(b"version: v1", b"version: v2")
    assert after != before
    real = checks.document_digest
    edited: list[bytes] = []

    def digest_then_edit(data: bytes) -> str:
        digest = real(data)
        if data == before and not edited:
            document.write_bytes(after)
            edited.append(data)
        return digest

    # Replaces code with a call-through that edits the file right after its digest: proving
    # the digest-first guard bites (team-map-provenance#TF-10).
    monkeypatch.setattr(checks, "document_digest", digest_then_edit)
    index = stamped(ws, "orders")
    assert edited, "the digest step never digested orders/openapi.yaml"
    assert index.cell("Produces") == "orders-api@v2", index.found
    assert stamped_files(index)["openapi.yaml"] == digest_of(before)
    assert digest_of(before) != digest_of(after)


def _made_unreadable(path: Path) -> bool:
    """Mode 000 on a file, and whether the system now refuses to read it: not on Windows, nor
    as root."""
    path.chmod(0)
    return not os.access(path, os.R_OK)


@pytest.mark.parametrize("plant", ["pipe", "dangling-link", "unreadable"])
def test_a_read_file_the_digest_cannot_read_is_listed_once_reaches_no_reader_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#UC-01 A3 and team-map-provenance#R1-02: a read file that is a named
    pipe (orders' `openapi.yaml`), a link that resolves to nothing (shipping's `Makefile`) or a
    file the system will not read (orders' `openapi.yaml`, mode 000) is an unread mark of the
    stamp with no digest, is printed under `could not read` once, reaches no reader (no listing
    names it) and makes a run without --in-agents-md exit 2. A pipe opened for reading with no
    writer never returns, so each run is given a bound and the pipe never blocks the suite
    (team-map-provenance#TC-18). Skipped and counted where the system cannot make the plant:
    a pipe on Windows, a link where links need a privilege, mode 000 on Windows and as root."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    target = ws / "orders" / "openapi.yaml"
    pipes: list[Path] = []
    if plant == "pipe":
        if not hasattr(os, "mkfifo"):
            pytest.skip("no named pipes here: counted, never a pass")
        target.unlink()
        os.mkfifo(target)
        pipes.append(target)
    elif plant == "dangling-link":
        target = ws / "shipping" / "Makefile"
        target.unlink()
        try:
            target.symlink_to("Makefile.gone")
        except OSError as error:
            pytest.skip(
                f"no symlinks here ({type(error).__name__}): counted, never a pass"
            )
    elif not _made_unreadable(target):
        target.chmod(stat.S_IRUSR | stat.S_IWUSR)
        pytest.skip("a mode-000 file can still be read here: counted, never a pass")
    shown = target.relative_to(ws).as_posix()
    service, relative = shown.split("/", 1)
    try:
        run = bounded(lambda: si(capsys, ws, "--tracked-location", str(ws)), pipes)
        index = bounded(lambda: stamped(ws, service), pipes)
    finally:
        if plant == "unreadable":
            target.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert run.code == 2, run.out
    unread = run_section(run, "could not read")
    assert len(unread) == 1 and unread[0].startswith(f"{shown}: "), unread
    assert not [
        line for line in run_section(run, "listed for the team") if shown in line
    ], run.out
    assert stamped_unread(index) == [relative], index.stamp
    assert stamped_files(index)[relative] is None, index.stamp
    assert [problem.path for problem in index.unread] == [target]


@pytest.mark.parametrize("plant", ["pipe", "unreadable", "outside-link"])
def test_a_package_json_the_digest_cannot_read_gives_no_language_or_test_command_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#R1-02, team-map-provenance#UC-01 A3 and team-map-provenance#CH-05 at
    the value readers: portal's root `package.json`, from which its Language and its Test
    command readers each take a value (the control, on a copy of its own), made a named pipe, a
    file the system will not read (mode 000) or a link to a `package.json` outside the workspace.
    The run ends within its bound and exits 2, names `portal/package.json` on one line only, its
    one line under `could not read`, and neither reader takes a value from the file; the stamp
    holds `unread package.json` and `file package.json` with no digest. Skipped and counted where
    the system cannot make the plant, as the case above."""
    control = stamped(copy_four_language(tmp_path / "control"), "portal")
    for column in ("Language", "Test command"):
        names = [item.path.name for item in found(control, column)]
        assert names == ["package.json"], control.found
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    target = ws / "portal" / "package.json"
    pipes: list[Path] = []
    if plant == "pipe":
        if not hasattr(os, "mkfifo"):
            pytest.skip("no named pipes here: counted, never a pass")
        target.unlink()
        os.mkfifo(target)
        pipes.append(target)
    elif plant == "outside-link":
        outside = tmp_path / "leak" / "package.json"
        write(outside, written(target))
        target.unlink()
        try:
            target.symlink_to(outside)
        except OSError as error:
            pytest.skip(
                f"no symlinks here ({type(error).__name__}): counted, never a pass"
            )
    elif not _made_unreadable(target):
        target.chmod(stat.S_IRUSR | stat.S_IWUSR)
        pytest.skip("a mode-000 file can still be read here: counted, never a pass")
    try:
        run = bounded(lambda: si(capsys, ws, "--tracked-location", str(ws)), pipes)
        index = bounded(lambda: stamped(ws, "portal"), pipes)
    finally:
        if plant == "unreadable":
            target.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert run.code == 2, run.out
    unread = run_section(run, "could not read")
    assert len(unread) == 1 and unread[0].startswith("portal/package.json: "), unread
    assert [line for line in run.lines if "portal/package.json" in line] == unread
    assert [problem.path for problem in index.unread] == [target]
    for column in ("Language", "Test command"):
        assert found(index, column) == [], index.found
    assert not [item for item in index.listed if item.path == target], index.listed
    assert stamped_unread(index) == ["package.json"], index.stamp
    assert stamped_files(index)["package.json"] is None, index.stamp


@pytest.mark.parametrize("plant", ["pipe", "unreadable"])
def test_a_file_counted_by_its_name_is_never_opened_for_a_digest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#R1-02 and team-map-provenance#AC-10: a file counted by its name alone
    is stamped with no digest and never opened for one. Portal's `tsconfig.json` made a named
    pipe, or its `package-lock.json` mode 000: the run ends within its bound, reads nothing it
    could not read and exits 0, and the stamp lists the file with no digest and no unread mark.
    Positive precondition: the names still decide, TypeScript beside the `tsconfig.json` and
    `npm test` from the lock file. Skipped and counted as the case above."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    pipes: list[Path] = []
    if plant == "pipe":
        target = ws / "portal" / "tsconfig.json"
        if not hasattr(os, "mkfifo"):
            pytest.skip("no named pipes here: counted, never a pass")
        target.unlink()
        os.mkfifo(target)
        pipes.append(target)
    else:
        target = ws / "portal" / "package-lock.json"
        if not _made_unreadable(target):
            target.chmod(stat.S_IRUSR | stat.S_IWUSR)
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
    try:
        run = bounded(lambda: si(capsys, ws, "--tracked-location", str(ws)), pipes)
        index = bounded(lambda: stamped(ws, "portal"), pipes)
    finally:
        if plant == "unreadable":
            target.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert run.code == 0, run.out
    assert run_section(run, "could not read") == [], run.out
    assert index.cell("Language") == "TypeScript"
    assert index.cell("Test command") == "`npm test`"
    assert stamped_files(index)[target.name] is None, index.stamp
    assert stamped_unread(index) == [] and index.unread == ()


# A file that is no regular file is opened by no reader (team-map-provenance#C-127): the digest
# step refuses a read file that is none, and both of the reader's open functions check before they
# open, in a run that takes a digest and in a run with --in-agents-md, which takes none. A value
# reader's file is listed under `could not read` and the run exits 2; a listed-only reader's file
# gets one `not read` line under its contract field and the exit stays.


def piped(target: Path) -> Path:
    """`target` replaced by a named pipe of the same name, which is no regular file; skipped
    and counted where the system makes no named pipe (Windows)."""
    if not hasattr(os, "mkfifo"):
        pytest.skip("no named pipes here: counted, never a pass")
    target.unlink()
    os.mkfifo(target)
    assert stat.S_ISFIFO(os.stat(target).st_mode), target
    return target


def opens_recorded(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Every path opened through `io.open` or `builtins.open` from now on, in order."""
    seen: list[Path] = []
    real_open = cast("Callable[..., object]", io.open)

    def recording_open(file: object, *args: object, **kwargs: object) -> object:
        if isinstance(file, (str, Path)):
            seen.append(Path(file))
        return real_open(file, *args, **kwargs)

    # Replaces code, to prove a guard bites: the regular-file check before every reader's open.
    # The paths a run opens are the subject, so the recorder passes every call through and
    # replaces none: the run is the real one.
    monkeypatch.setattr(io, "open", recording_open)
    monkeypatch.setattr(builtins, "open", recording_open)
    return seen


def opened_key(path: Path) -> str:
    """`path` as the recorder's paths are compared: resolved, its case as the system compares."""
    return os.path.normcase(str(path.resolve()))


def assert_never_opened(seen: Sequence[Path], ws: Path, pipe: Path) -> None:
    """The recorder saw no open of `pipe`, and saw `orders/AGENTS.md` opened, so it is not
    blind (the positive precondition)."""
    opened = {opened_key(path) for path in seen}
    assert opened_key(ws / "orders" / "AGENTS.md") in opened, sorted(opened)
    assert opened_key(pipe) not in opened, sorted(opened)


def read_count(run: Run, service: str) -> int:
    """The `read R files` count of `service`'s surface line."""
    (line,) = [
        line
        for line in surface_lines(run)
        if line.startswith(f"--- service-index {service}: ")
    ]
    match = re.search(r", read (\d+) files", line)
    assert match is not None, line
    return int(match.group(1))


def field_lines(run: Run, service: str, field: str) -> list[str]:
    """The evidence lines, two spaces in, printed under `service`'s `fill <field>` line."""
    (head,) = [
        at
        for at, line in enumerate(run.lines)
        if line.startswith(f"{service}: fill {field} (owner ")
    ]
    lines: list[str] = []
    for line in run.lines[head + 1 :]:
        if not line.startswith("  "):
            break
        lines.append(line)
    return lines


def test_a_pipe_named_like_a_graphql_schema_is_opened_by_no_reader_and_the_run_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-166 (a): W2's `orders/schema.graphql`, a file counted by its name
    that the GraphQL reader opens through `_document`, made a named pipe. The run and its write
    each end within the bound and exit 2 (team-map-provenance#UC-01 A3), their `could not read`
    section names the pipe once, as no regular file, and the pipe is never opened nor counted as
    read. Skipped and counted on Windows."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    control = si(capsys, ws)
    assert control.code == 0, control.out
    before = read_count(control, "orders")
    pipe = piped(ws / "orders" / "schema.graphql")
    seen = opens_recorded(monkeypatch)
    dry = bounded(lambda: si(capsys, ws), [pipe])
    wrote = bounded(lambda: si(capsys, ws, "--write"), [pipe])
    recorded = list(seen)
    for run in (dry, wrote):
        assert run.code == 2, run.out
        unread = run_section(run, "could not read")
        assert len(unread) == 1, run.out
        assert unread[0].startswith("orders/schema.graphql: "), unread
        assert unread[0].endswith(service_index.NOT_REGULAR), unread
        assert read_count(run, "orders") == before - 1, run.out
    assert_never_opened(recorded, ws, pipe)


@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("asyncapi.yaml", "event contracts"),
        ("pyproject.toml", "shared-library contracts"),
    ],
)
def test_a_pipe_named_like_a_listed_only_source_gets_one_not_read_line_and_the_exit_stays(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    field: str,
) -> None:
    """team-map-provenance#TC-166 (b) and (c): W2's `orders/asyncapi.yaml` or its
    `orders/pyproject.toml`, which the listed-only readers open through `_soft_document`, made a
    named pipe. The run and its write each end within the bound and exit 0, as W2 gives without
    the pipe; one `not read` line names the pipe, among the lines under orders' `fill <field>`,
    and no `could not read` line names it; the pipe is never opened nor counted as read.
    Skipped and counted on Windows."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    control = si(capsys, ws)
    assert control.code == 0, control.out
    before = read_count(control, "orders")
    pipe = piped(ws / "orders" / name)
    shown = f"orders/{name}"
    seen = opens_recorded(monkeypatch)
    dry = bounded(lambda: si(capsys, ws), [pipe])
    wrote = bounded(lambda: si(capsys, ws, "--write"), [pipe])
    recorded = list(seen)
    for run in (dry, wrote):
        assert run.code == 0, run.out
        assert run_section(run, "could not read") == [], run.out
        noted = [
            line
            for line in run.lines
            if line.startswith(f"  {shown}: {service_index.NOT_READ}: ")
        ]
        assert len(noted) == 1, run.out
        assert noted[0].endswith(service_index.NOT_REGULAR), noted
        under = field_lines(run, "orders", field)
        assert [line for line in under if shown in line] == noted, run.out
        assert read_count(run, "orders") == before - 1, run.out
    assert_never_opened(recorded, ws, pipe)


def test_a_pipe_named_like_a_read_file_in_a_run_with_in_agents_md_is_opened_by_no_reader(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-166 (d): W2's `orders/openapi.yaml`, a read file that the OpenAPI
    reader opens through `_document`, made a named pipe, in the way back's dry run
    (--in-agents-md), which takes no digest. The run ends within the bound and exits 2, its
    `could not read` section names the pipe once, as no regular file, the pipe is never opened
    nor counted as read, and the workspace is unchanged (team-map-provenance#NFR-03). Skipped and
    counted on Windows."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    control = si(capsys, ws, IN_AGENTS_MD)
    assert control.code == 0, control.out
    before = read_count(control, "orders")
    pipe = piped(ws / "orders" / "openapi.yaml")
    kept = snapshot(ws, skip=pipe)
    seen = opens_recorded(monkeypatch)
    run = bounded(lambda: si(capsys, ws, IN_AGENTS_MD), [pipe])
    recorded = list(seen)
    assert run.code == 2, run.out
    unread = run_section(run, "could not read")
    assert len(unread) == 1, run.out
    assert unread[0].startswith("orders/openapi.yaml: "), unread
    assert unread[0].endswith(service_index.NOT_REGULAR), unread
    assert read_count(run, "orders") == before - 1, run.out
    assert snapshot(ws, skip=pipe) == kept
    assert_never_opened(recorded, ws, pipe)


def test_a_pipe_two_value_readers_ask_for_is_listed_once_and_opened_by_neither(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#C-127, the refusal kept: W2's `billing/README.md`, which the Test
    command reader and the route-table reader both ask for, made a named pipe, in the way back's
    dry run (--in-agents-md), where no digest step refuses it first. The run ends within the
    bound and exits 2, and its `could not read` section names the pipe once: the second reader
    gets the first one's answer, so the file is neither opened nor reported again. Positive
    precondition: without the pipe both readers take something from the file. Skipped and
    counted on Windows."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    control = si(capsys, ws, IN_AGENTS_MD)
    assert control.code == 0, control.out
    taken = [line for line in control.lines if line.startswith("billing/README.md:")]
    assert [line for line in taken if " Test command " in line], control.out
    assert [line for line in taken if line.endswith(INTERFACE_UNNAMED)], control.out
    before = read_count(control, "billing")
    pipe = piped(ws / "billing" / "README.md")
    seen = opens_recorded(monkeypatch)
    run = bounded(lambda: si(capsys, ws, IN_AGENTS_MD), [pipe])
    recorded = list(seen)
    assert run.code == 2, run.out
    unread = run_section(run, "could not read")
    assert len(unread) == 1, run.out
    assert unread[0].startswith("billing/README.md: "), unread
    assert unread[0].endswith(service_index.NOT_REGULAR), unread
    assert read_count(run, "billing") == before - 1, run.out
    assert_never_opened(recorded, ws, pipe)


@pytest.mark.parametrize(
    ("name", "field"), [("schema.graphql", None), ("asyncapi.yaml", "event contracts")]
)
def test_a_link_to_a_pipe_named_like_a_source_is_refused_under_the_links_own_name(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    field: str | None,
) -> None:
    """team-map-provenance#TC-166 with a link in the pipe's place: W2's `orders/schema.graphql`
    (a value reader's file) or `orders/asyncapi.yaml` (a listed-only reader's), made a link of
    the same name to a named pipe `orders/feed.fifo` beside it. The dry run ends within the
    bound with the exit and the section of the plain pipe's case; its one line starts with the
    link's own path, the name the source was found under, and no line names the pipe the link
    points at; neither the link nor the pipe is opened nor counted as read. Skipped and counted
    where there are no named pipes or no links."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    control = si(capsys, ws)
    assert control.code == 0, control.out
    before = read_count(control, "orders")
    if not hasattr(os, "mkfifo"):
        pytest.skip("no named pipes here: counted, never a pass")
    pipe = ws / "orders" / "feed.fifo"
    os.mkfifo(pipe)
    link = ws / "orders" / name
    link.unlink()
    try:
        link.symlink_to(pipe.name)
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")
    assert link.is_symlink() and stat.S_ISFIFO(os.stat(link).st_mode), link
    seen = opens_recorded(monkeypatch)
    run = bounded(lambda: si(capsys, ws), [pipe])
    recorded = list(seen)
    shown = f"orders/{name}"
    if field is not None:
        assert run.code == 0, run.out
        assert run_section(run, "could not read") == [], run.out
        noted = [
            line
            for line in run.lines
            if line.startswith(f"  {shown}: {service_index.NOT_READ}: ")
        ]
        assert len(noted) == 1, run.out
        assert noted[0].endswith(service_index.NOT_REGULAR), noted
        under = field_lines(run, "orders", field)
        assert [line for line in under if shown in line] == noted, run.out
    else:
        assert run.code == 2, run.out
        unread = run_section(run, "could not read")
        assert len(unread) == 1, run.out
        assert unread[0].startswith(f"{shown}: "), unread
        assert unread[0].endswith(service_index.NOT_REGULAR), unread
    assert [line for line in run.lines if pipe.name in line] == [], run.out
    assert read_count(run, "orders") == before - 1, run.out
    assert_never_opened(recorded, ws, pipe)


def test_a_read_file_that_resolves_outside_the_workspace_is_an_unread_mark_of_the_stamp(
    tmp_path: Path,
) -> None:
    """team-map-provenance#CH-05 (team-map-provenance#TC-164 at the index): billing's
    `src/package.json` made a link to a `package.json` outside the workspace. No reader takes
    billing's Language from it (its `.csproj` decides first), yet the digest step's guard turns
    it away: one unread entry, the one `_document` records for such a file, and in the stamp
    `unread src/package.json` and `file src/package.json` with no digest. The control: shipping's
    `leak.asyncapi.yaml`, a link out of the workspace counted by its name, is stamped with no
    digest and is no unread mark. Skipped and counted where the system cannot make a file
    link."""
    ws = copy_four_language(tmp_path)
    outside = tmp_path / "leak"
    write(outside / "package.json", package_json(name="leaked-token"))
    write(outside / "events.yaml", ASYNCAPI_3.replace("made", "leaked-token"))
    link = ws / "billing" / "src" / "package.json"
    try:
        link.symlink_to(outside / "package.json")
        (ws / "shipping" / "leak.asyncapi.yaml").symlink_to(outside / "events.yaml")
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")
    billing = stamped(ws, "billing")
    assert [
        (problem.path, problem.line, problem.what) for problem in billing.unread
    ] == [(link, None, service_index.OUTSIDE)]
    assert stamped_unread(billing) == ["src/package.json"]
    assert stamped_files(billing)["src/package.json"] is None
    assert billing.surface.hashed == 3  # AGENTS.md, README.md, proto/billing.proto
    assert "leaked-token" not in repr(billing)
    shipping = stamped(ws, "shipping")
    assert stamped_files(shipping)["leak.asyncapi.yaml"] is None
    assert stamped_unread(shipping) == [] and shipping.unread == ()


def test_a_read_file_a_reader_cannot_read_is_stamped_unread_with_no_digest(
    tmp_path: Path,
) -> None:
    """team-map-provenance#UC-01 A3 (team-map-provenance#TC-15 at the index): an OpenAPI
    document holding a byte that is not UTF-8 is digested, then its reader cannot read it. Its
    one unread entry is the reader's, and the stamp holds `unread api/admin.openapi.yaml` and
    `file api/admin.openapi.yaml` with no digest, since no value was taken from it; the
    readable `openapi.yaml` beside it keeps its digest (the control). The records come in the
    stamp's order, files by path and then unread marks by path, which here is not the walk's
    order (the root's files before its folders)."""
    index = stamped_repository(
        tmp_path,
        {
            "openapi.yaml": _openapi("good-api", "v1"),
            "api/admin.openapi.yaml": _openapi("admin-api", "v1").encode() + b"\xff\n",
        },
    )
    assert [problem.path.name for problem in index.unread] == ["admin.openapi.yaml"]
    file, unread = service_index.FILE_RECORD, service_index.UNREAD_RECORD
    assert [(record.kind, record.path) for record in index.stamp] == [
        (file, "api/admin.openapi.yaml"),
        (file, "openapi.yaml"),
        (unread, "api/admin.openapi.yaml"),
    ]
    assert stamped_unread(index) == ["api/admin.openapi.yaml"]
    assert stamped_files(index) == {
        "api/admin.openapi.yaml": None,
        "openapi.yaml": digest_of(_openapi("good-api", "v1").encode()),
    }
    assert index.surface.hashed == 2
    assert index.cell("Produces") == "good-api@v1"


def test_a_service_folder_the_walk_cannot_list_is_stamped_unread_dot(
    tmp_path: Path,
) -> None:
    """team-map-provenance#CH-09, the input of the printed form VF-15: orders made mode 0o111,
    so the workspace scan still finds its `.git` and the walk cannot list the folder itself.
    The stamp holds one record, `unread .`, and no file. Skipped and counted where the folder
    can still be listed (Windows, root)."""
    ws = copy_four_language(tmp_path)
    folder = ws / "orders"
    folder.chmod(0o111)
    try:
        try:
            os.listdir(folder)
        except PermissionError:
            pass
        else:
            pytest.skip(
                "a mode-0o111 folder can still be listed here: counted, never a pass"
            )
        names = [item.name for item in workspace.scan_workspace(ws).repositories]
        index = stamped(ws, "orders")
    finally:
        folder.chmod(stat.S_IRWXU)
    assert "orders" in names, names
    assert stamped_unread(index) == ["."], index.stamp
    assert stamped_files(index) == {}
    assert index.surface.hashed == 0


def test_a_path_outside_the_service_folder_is_stamped_as_the_folder_itself(
    tmp_path: Path,
) -> None:
    """team-map-provenance#CH-09 and the stamp's paths: relative to the service's folder, `/`
    between segments, escaped as the provenance block records them, and `.` for the folder
    itself and for a path outside it."""
    root = tmp_path / "ws" / "orders"
    stamp_path = service_index._stamp_path  # pyright: ignore[reportPrivateUsage]
    assert stamp_path(root, root / "api" / "a b.yaml") == "api/a%20b.yaml"
    assert stamp_path(root, root) == "."
    assert stamp_path(root, tmp_path / "ws" / "billing" / "openapi.yaml") == "."
    assert stamp_path(root, tmp_path / "elsewhere") == "."


# Every kind of the design's Source classes table, and names near them that are no source.
READ_KINDS: dict[str, str] = {
    "openapi.yaml": _openapi("kinds-api", "v1"),
    "api/swagger.json": json.dumps(
        {"swagger": "2.0", "info": {"title": "kinds-b", "version": "v1"}}
    )
    + "\n",
    "api/c.openapi.yml": _openapi("kinds-c", "v1"),
    "proto/d.proto": 'syntax = "proto3";\npackage kinds.v1;\nservice Kinds {}\n',
    "package.json": package_json(name="kinds"),
    "web/package.json": package_json(name="kinds-web"),
    "AGENTS.md": "# kinds\n\nTest command: make check\n",
    "README.md": "# kinds\n",
    "Makefile": ".PHONY: test\n\ntest:\n\tmake check\n",
}
BY_NAME_KINDS: dict[str, str] = {
    "pyproject.toml": '[project]\nname = "kinds"\n',
    "setup.cfg": "[metadata]\n",
    "requirements-dev.txt": "pytest\n",
    "src/Kinds/Kinds.csproj": "<Project />\n",
    "Kinds.sln": "\n",
    "go.mod": "module example.test/kinds\n",
    "tsconfig.json": "{}\n",
    "package-lock.json": "{}\n",
    "pnpm-lock.yaml": "lockfileVersion: 9\n",
    "yarn.lock": "\n",
    "asyncapi.yaml": ASYNCAPI_3,
    "events/e.asyncapi.json": "{}\n",
    "schema.graphql": "type Query {\n  kinds: String\n}\n",
    "api/s.gql": "type Query {\n  s: String\n}\n",
}
NOT_SOURCES: dict[str, str] = {
    "docs/README.md": "Test command: not-a-source\n",
    "docs/AGENTS.md": "Test command: not-a-source\n",
    "tools/Makefile": "test:\n\tnot-a-source\n",
    "web/package-lock.json": "{}\n",
    "CLAUDE.md": "# kinds\n",
}
# The read kinds whose digest covers the parts the readers take (team-map-provenance#CH-39),
# their parts written out from the text above: no `typescript` key and no `scripts.test` in
# either `package.json`, the root `AGENTS.md`'s command, and no Routes section anywhere.
READ_PARTS: dict[str, dict[str, object]] = {
    "package.json": package_parts(),
    "web/package.json": package_parts(),
    "AGENTS.md": markdown_parts("make check"),
    "README.md": markdown_parts(),
}
# A `tsconfig.json` in a folder that holds no `package.json`: a source by its name, which the
# stamp leaves out (team-map-provenance#CH-39, rule 6).
LONE_TSCONFIG: dict[str, str] = {"tools/tsconfig.json": "{}\n"}


def test_every_source_kind_is_stamped_by_its_class(tmp_path: Path) -> None:
    """team-map-provenance#AC-10 (the design's Source classes): each read kind is stamped with
    its digest, a root `Makefile` after a `Test command:` line included, and each kind counted
    by its name alone with none; a name near a source's that the source rule does not accept is
    not stamped. A `package.json` and the root `AGENTS.md` and `README.md` carry the digest of
    the parts the readers take, the other read kinds that of their bytes; a `tsconfig.json`
    with no `package.json` beside it is in no record, though the class function, from the path
    alone, still gives it `BY_NAME` (team-map-provenance#CH-39). The class function gives each
    file the table's class, None for no source."""
    files = {**READ_KINDS, **BY_NAME_KINDS, **NOT_SOURCES, **LONE_TSCONFIG}
    index = stamped_repository(tmp_path, files)
    root = index.repository.path
    assert index.unread == (), [problem.render(root) for problem in index.unread]
    assert found(index, "Test command")[0].path.name == "AGENTS.md"
    expected: dict[str, str | None] = {
        path: parts_digest_of(READ_PARTS[path])
        if path in READ_PARTS
        else digest_of(text.encode())
        for path, text in READ_KINDS.items()
    }
    expected.update(dict.fromkeys(BY_NAME_KINDS))
    assert stamped_files(index) == expected
    assert not set(LONE_TSCONFIG) & set(stamped_files(index))
    assert stamped_unread(index) == []
    assert index.surface.hashed == len(READ_KINDS)
    classes = {path: service_index.source_class(root, root / path) for path in files}
    assert classes == {
        **dict.fromkeys(READ_KINDS, service_index.READ),
        **dict.fromkeys(BY_NAME_KINDS, service_index.BY_NAME),
        **dict.fromkeys(NOT_SOURCES),
        **dict.fromkeys(LONE_TSCONFIG, service_index.BY_NAME),
    }


def test_a_read_file_with_crlf_endings_has_the_digest_of_its_lf_form(
    tmp_path: Path,
) -> None:
    """team-map-provenance#AC-09 and team-map-provenance#NFR-01 at the stamp: one OpenAPI
    document with LF and with CRLF line endings, whose raw bytes differ (the positive
    precondition), is read alike and stamped with one digest."""
    lf = _openapi("crlf-api", "v1").encode()
    crlf = lf.replace(b"\n", b"\r\n")
    assert hashlib.sha256(lf).hexdigest() != hashlib.sha256(crlf).hexdigest()
    indexes = [
        stamped_repository(tmp_path / ending, {"openapi.yaml": data})
        for ending, data in (("lf", lf), ("crlf", crlf))
    ]
    assert [index.cell("Produces") for index in indexes] == ["crlf-api@v1"] * 2
    assert [stamped_files(index)["openapi.yaml"] for index in indexes] == [
        digest_of(lf)
    ] * 2


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        pytest.param(b"a\r\nb\r\n", b"a\nb\n", True, id="a-crlf"),
        pytest.param(b"a\rb\n", b"a\nb\n", False, id="b-lone-cr"),
        pytest.param(b"\xef\xbb\xbfa\n", b"a\n", False, id="c-byte-order-mark"),
    ],
)
def test_the_stamp_digest_reads_crlf_as_lf_and_keeps_a_lone_cr_and_a_byte_order_mark(
    first: bytes, second: bytes, same: bool
) -> None:
    """team-map-provenance#TC-131 (team-map-provenance#NFR-01): (a) CRLF and LF are one digest;
    (b) a lone CR is not, which universal newlines would make it; (c) a leading byte-order mark
    is not, which a reader that drops the mark would make it. Each digest is `sha256:` and 16
    lower-case hex digits, the prefix of SHA-256 over the bytes with every CRLF read as LF,
    computed here."""
    digests = [service_index.stamp_digest(data) for data in (first, second)]
    assert digests == [digest_of(first), digest_of(second)]
    assert all(re.fullmatch(r"sha256:[0-9a-f]{16}", digest) for digest in digests)
    assert (digests[0] == digests[1]) is same


# The three kinds digested by their parts, as team-map-provenance#TC-179 plants them.
PARTS_FILES: dict[str, str] = {
    "AGENTS.md": "# AGENTS.md\n\nTest command: uv run pytest\n",
    "README.md": (
        "# billing\n\nTest command: dotnet test\n\n## Routes\n\n"
        "| Method | Path |\n|---|---|\n| POST | /invoices |\n"
    ),
    "package.json": package_json(
        scripts={"test": "vitest run"}, devDependencies={"typescript": "5.4.5"}
    ),
}
# Their readable parts, written out here as the design's The digest gives them.
PARTS_EXPECTED: dict[str, dict[str, object]] = {
    "AGENTS.md": markdown_parts(test="uv run pytest"),
    "README.md": markdown_parts(
        test="dotnet test",
        routes=["", "| Method | Path |", "|---|---|", "| POST | /invoices |"],
    ),
    "package.json": package_parts(typescript=True, test="vitest run"),
}


def byte_forms(text: str) -> dict[str, bytes]:
    """`text` in the four byte forms of team-map-provenance#TC-179: LF, CRLF, a lone CR for each
    line feed, and LF after a leading byte-order mark."""
    lf = text.encode()
    return {
        "lf": lf,
        "crlf": lf.replace(b"\n", b"\r\n"),
        "lone-cr": lf.replace(b"\n", b"\r"),
        "byte-order-mark": b"\xef\xbb\xbf" + lf,
    }


@pytest.mark.parametrize("name", list(PARTS_FILES))
def test_the_parts_digest_is_one_for_lf_crlf_a_lone_cr_and_a_byte_order_mark(
    tmp_path: Path, name: str
) -> None:
    """team-map-provenance#TC-179 (team-map-provenance#NFR-01, team-map-provenance#AC-09;
    team-map-provenance#CH-39, rule 5): a root `AGENTS.md`, a root `README.md` with a Routes
    section and a root `package.json`, each in four byte forms, give the digest function the
    write and the verdict share one digest, `sha256:` and 16 lower-case hex digits: the parts
    come from the parsed text. Control: the whole-file digest of the LF form differs from that
    of the lone-CR form and from that of the marked form, so the files separate the two rules
    (team-map-provenance#TC-131 (b) and (c))."""
    forms = byte_forms(PARTS_FILES[name])
    digests: dict[str, str] = {}
    for form, data in forms.items():
        root = tmp_path / form
        write(root / name, data)
        digests[form] = service_index.digest_file(tmp_path, root, root / name)
    assert len(set(digests.values())) == 1, digests
    assert all(re.fullmatch(r"sha256:[0-9a-f]{16}", one) for one in digests.values())
    # The one digest is the file's readable parts, never a content fault's marker, which would
    # also make the four forms equal.
    assert digests["lf"] == parts_digest_of(PARTS_EXPECTED[name]), digests
    whole = {form: service_index.stamp_digest(data) for form, data in forms.items()}
    assert whole["lf"] != whole["lone-cr"], whole
    assert whole["lf"] != whole["byte-order-mark"], whole


# The readers' own functions, from which team-map-provenance#TC-180 derives a file's parts.
labelled = service_index._labelled  # pyright: ignore[reportPrivateUsage]
json_object = service_index._json_object  # pyright: ignore[reportPrivateUsage]
declares_typescript = service_index._declares_typescript  # pyright: ignore[reportPrivateUsage]


def readers_parts(root: Path, relative: str) -> dict[str, object]:
    """The parts of the file `relative` of the service folder `root`, derived here from the
    readers' own outputs (team-map-provenance#TC-180 (1)): `read_document`, then for a root
    Markdown file `_labelled`, and `spec_tables.sections` at levels 1 to 6 over the headings that
    hold `Routes`, each line once in document order; for a `package.json` `_json_object`,
    `_declares_typescript` and, for the root one only, the `scripts.test` string of the parsed
    object, as the Test command reader takes it. A file the reader refuses gives the fixed
    marker's parts."""
    path = root / relative
    if path.name == "package.json":
        try:
            package = json_object(spec_tables.read_document(path, markdown=False))
        except spec_tables.CouldNotMeasure:
            return package_parts(parsed=False)
        scripts = package.get("scripts")
        test = (
            cast("dict[str, object]", scripts).get("test")
            if isinstance(scripts, dict)
            else None
        )
        given = test if isinstance(test, str) and path.parent == root else None
        return package_parts(True, declares_typescript(package), given)
    try:
        document = spec_tables.read_document(path, markdown=True)
    except spec_tables.CouldNotMeasure:
        return markdown_parts(readable=False)
    label = labelled(document)
    inside = {
        line.number: line.text
        for level in range(1, 7)
        for section in spec_tables.sections(document.lines, level)
        if "Routes" in section.heading.text
        for line in section.lines
    }
    command = None if label is None else label[1]
    return markdown_parts(command, [inside[number] for number in sorted(inside)])


# team-map-provenance#TC-180's planted files, one service folder a row: the file and its text.
PINNED_FILES: dict[str, tuple[str, str]] = {
    "a": (
        "AGENTS.md",
        "# AGENTS.md\n\n```text\nTest command: fenced-command\n```\n\n"
        "Test command: second-command\n\n### Routes\n\n"
        "| Method | Path |\n|---|---|\n| GET | /orders |\n",
    ),
    "b": (
        "README.md",
        "# Routes\n\n| Method | Path |\n|---|---|\n| GET | /one |\n\n"
        "```text\n## Routes\nthe fenced heading is text\n```\n\n"
        "# Other\n\nProse no Routes section holds.\n\n#### Routes of the admin\n\n"
        "| Method | Path |\n|---|---|\n| POST | /admin |\n",
    ),
    "c": (
        "package.json",
        package_json(scripts={"test": "jest"}, dependencies={"typescript": "5.4.5"}),
    ),
    "d": ("web/package.json", package_json(name="web", scripts={"test": "vitest run"})),
    "e": ("AGENTS.md", "# AGENTS.md\n\n```text\nTest command: never-closed\n"),
    "f": ("package.json", "[]\n"),
}
# The rows whose file the reader refuses for its content, and the marker's parts each gives.
REFUSED_PARTS: dict[str, dict[str, object]] = {
    "e": markdown_parts(readable=False),
    "f": package_parts(parsed=False),
}


def pinned_folder(tmp_path: Path, row: str) -> tuple[Path, Path, str]:
    """The workspace, the service folder and the planted file of TC-180's row `row`."""
    relative, text = PINNED_FILES[row]
    ws = tmp_path / "ws"
    plant_repository(ws, "repo", {relative: text})
    return ws, ws / "repo", relative


@pytest.mark.parametrize("row", list(PINNED_FILES))
def test_the_parts_digest_is_the_digest_of_what_the_readers_take(
    tmp_path: Path, row: str
) -> None:
    """team-map-provenance#TC-180 (team-map-provenance#AC-10; team-map-provenance#CH-39, rules
    1 to 3; team-map-provenance#R-01): for each planted file, (1) its parts derived here from the
    readers' own outputs and digested as the design serializes them equal (2) the digest
    function the write and the verdict share, and (3) the stamp of a stamped index holds that
    digest: a first `Test command:` line inside a closed code block, Routes sections at levels
    1, 3 and 4, a `## Routes` line inside a code block, a root and a nested `scripts.test`, in
    (d) no test, since only the root `package.json` gives one. (e) and (f), a code block that
    never closes and a `package.json` that is a JSON array: the reader refuses the file, the
    shared function gives the fixed marker's digest, and the stamp holds no digest for it and an
    `unread` record of its path (rule 3). The pin's planted positive is the next case."""
    ws, root, relative = pinned_folder(tmp_path, row)
    parts = readers_parts(root, relative)
    shared = service_index.digest_file(ws, root, root / relative)
    assert shared == parts_digest_of(parts), parts
    index = stamped(ws, "repo")
    if row in REFUSED_PARTS:
        assert parts == REFUSED_PARTS[row], parts
        assert stamped_files(index) == {relative: None}, index.stamp
        assert stamped_unread(index) == [relative], index.stamp
    else:
        assert parts["readable" if relative.endswith(".md") else "parsed"] is True
        assert stamped_files(index)[relative] == shared, index.stamp
        assert stamped_unread(index) == [], index.stamp
    if row == "d":
        assert parts["test"] is None, parts


def raw_text_routes(document: spec_tables.Document) -> list[str]:
    """A Routes part re-implemented by a raw-text pattern: the lines below each line that starts
    `#` and holds `Routes`, up to the next line that starts `#`. It takes a `## Routes` line
    inside a code block for a heading, which the readers' own parse does not."""
    taken: list[str] = []
    inside = False
    for line in document.lines:
        if line.text.startswith("#"):
            inside = "Routes" in line.text
        elif inside:
            taken.append(line.text)
    return taken


def test_the_pin_of_the_parts_to_the_readers_kills_a_routes_part_found_by_raw_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-180's planted positive (team-map-provenance#R-01,
    team-map-provenance#NFR-12): on row (b)'s `README.md`, the parts derived from the readers'
    outputs give the shared digest; with the digest function's Routes part replaced by a
    raw-text search for lines that start `#` and hold `Routes`, which takes the `## Routes` line
    inside the code block for a heading, the two differ, so the pin fails for such a digest."""
    ws, root, relative = pinned_folder(tmp_path, "b")
    derived = parts_digest_of(readers_parts(root, relative))
    assert service_index.digest_file(ws, root, root / relative) == derived
    # Replaces code, to prove a guard bites: a digest that re-implements one reader.
    monkeypatch.setattr(service_index, "_routes_part", raw_text_routes)
    assert service_index.digest_file(ws, root, root / relative) != derived


def value_reader_opens(ws: Path) -> list[tuple[Path, Path]]:
    """Every service of `ws` indexed with a stamp, then every file its reader's `documents`
    cache holds, with the service's folder. `_document` writes every file a value reader opens
    into the cache and the listed-only read, `_soft_document`, never does, so no code is
    replaced to see the opens (team-map-provenance build decision B3)."""
    opened: list[tuple[Path, Path]] = []
    for repository in workspace.scan_workspace(ws).repositories:
        walked = service_index._walk(repository.path)  # pyright: ignore[reportPrivateUsage]
        reader = Reader(ws, repository, walked)
        reader.index(stamp=True)
        opened += [(repository.path, path) for path in reader.documents]
    return opened


def off_the_table(opened: Sequence[tuple[Path, Path]]) -> list[str]:
    """The names of the files a value reader opened that are not of the read class, a GraphQL
    schema excepted: `_graphql` reads a listing's text, never a value."""
    return [
        path.name
        for root, path in opened
        if service_index.source_class(root, path) != service_index.READ
        and not path.name.endswith(GRAPHQL_NAMES)
    ]


def test_the_class_table_is_pinned_to_what_the_value_readers_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-161 (team-map-provenance#AC-10, team-map-provenance#D-26): on
    copies of the four-language and the three-service fixtures, every file a value reader opens
    is of the read class, a GraphQL schema the one named exception, so no file counted by its
    name can change a value unseen. Fired first at a planted reader that also opens
    `pyproject.toml` through `_document`, which the check names. Positive precondition: the
    caches hold orders' `openapi.yaml`."""
    workspaces = [
        copy_four_language(tmp_path / "four"),
        copy_three_service(tmp_path / "three"),
    ]
    real = Reader._rules_file  # pyright: ignore[reportPrivateUsage]

    def opens_pyproject(reader: Reader) -> None:
        pyproject = [
            path
            for path in reader.files
            if path.name == "pyproject.toml" and path.parent == reader.root
        ]
        for path in pyproject:
            reader._document(path)  # pyright: ignore[reportPrivateUsage]
        real(reader)

    with monkeypatch.context() as patched:
        # Replaces one reader with one that also opens `pyproject.toml` through `_document`:
        # proving the pin bites.
        patched.setattr(Reader, "_rules_file", opens_pyproject)
        planted = [
            name for ws in workspaces for name in off_the_table(value_reader_opens(ws))
        ]
    assert "pyproject.toml" in planted, planted
    opened = [item for ws in workspaces for item in value_reader_opens(ws)]
    named = {(root.name, path.relative_to(root).as_posix()) for root, path in opened}
    assert ("orders", "openapi.yaml") in named, sorted(named)
    assert off_the_table(opened) == [], sorted(named)


def test_the_surface_line_counts_the_files_hashed_and_the_total_sums_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#UC-01 (the design's Printed forms): each repository's surface line
    ends `, read R files, hashed H files ---` and the total line sums both, `read` still
    counting every file a reader opened. On the four-language fixture each service holds three
    read files: its root `AGENTS.md`, and orders' `openapi.yaml` and client `package.json`,
    billing's `README.md` and `.proto`, shipping's `Makefile` and `.proto`, portal's
    `openapi.yaml` and `package.json`. The stamps agree (a second instrument) because no read
    fails in this tree: `hashed` counts every digest taken, and a digest a later failed read drops
    from the stamp still counts, the case
    `test_a_read_file_a_reader_cannot_read_is_stamped_unread_with_no_digest` holds."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    hashed = dict.fromkeys(SERVICES, 3)
    for service, count in hashed.items():
        assert surface_line(run, service).endswith(
            f" files, hashed {count} files ---"
        ), run.out
        index = stamped(ws, service)
        assert len([d for d in stamped_files(index).values() if d]) == count
    reads: list[int] = []
    for line in surface_lines(run)[:-1]:
        match = re.fullmatch(r".*, read (\d+) files, hashed \d+ files ---", line)
        assert match is not None, line
        reads.append(int(match[1]))
    total = surface_lines(run)[-1]
    assert total.startswith(f"--- service-index: {len(SERVICES)} repositories"), total
    assert total.endswith(
        f", read {sum(reads)} files, hashed {sum(hashed.values())} files ---"
    ), total


def test_the_total_surface_line_counts_hashed_files_when_the_run_digests_with_none_indexed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#UC-01 (the design's Printed forms): a run that takes digests ends its
    total line `, read R files, hashed H files ---` with H the sum, so one whose only repository
    gets no row (a folder named `a|b`, which no table cell can hold) says `hashed 0 files`; the
    same workspace with --in-agents-md takes no digest and its total line ends `read 0 files ---`
    (each half is the other's control). Skipped and counted where the system cannot make the
    name."""
    ws = tmp_path / "ws"
    try:
        write(ws / "a|b" / "AGENTS.md", "# a\n")
    except OSError as error:
        pytest.skip(
            f"no folder named a|b here ({type(error).__name__}): counted, never a pass"
        )
    git_init(ws / "a|b")
    parent_layout(ws)
    for flags, ending in (
        ((), ", read 0 files, hashed 0 files ---"),
        ((IN_AGENTS_MD,), ", read 0 files ---"),
    ):
        run = si(capsys, ws, "--tracked-location", str(ws), *flags)
        assert run.code == 2, run.out
        assert len(run_section(run, "could not read")) == 1, run.out
        (total,) = surface_lines(run)
        assert total.startswith("--- service-index: 0 repositories, "), total
        assert total.endswith(ending), (flags, total)


def test_a_run_in_the_old_layout_takes_no_digest_and_prints_its_surface_as_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#R1-01 (the design's Printed forms, CH-16): a run with --in-agents-md
    takes no digest. Its surface lines end `read N files ---` as before, and a `package.json`
    link out of the workspace stays the report-only line it was and the run exits 0. The same
    workspace without the option digests, so it lists the link under `could not read` and exits
    2 (the control, team-map-provenance#CH-05). Skipped and counted where the system cannot make
    a file link."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    outside = tmp_path / "leak" / "package.json"
    write(outside, package_json(name="leaked-token"))
    try:
        (ws / "billing" / "src" / "package.json").symlink_to(outside)
    except OSError as error:
        pytest.skip(f"no symlinks here ({type(error).__name__}): counted, never a pass")
    old = si(capsys, ws, "--tracked-location", str(ws), IN_AGENTS_MD)
    assert old.code == 0, old.out
    assert run_section(old, "could not read") == []
    assert under(old, "billing", LIBRARIES) == [
        f"  billing/src/package.json: {OUTSIDE_LINE}"
    ]
    lines = surface_lines(old)
    assert len(lines) == len(SERVICES) + 1, old.out
    assert all(re.fullmatch(r"--- .*, read \d+ files ---", line) for line in lines)
    new = si(capsys, ws, "--tracked-location", str(ws))
    assert new.code == 2, new.out
    assert all(", hashed " in line for line in surface_lines(new)), new.out


def test_the_new_fields_default_so_an_older_construction_and_an_unasked_index_work(
    tmp_path: Path,
) -> None:
    """team-map-provenance#R1-04: a `Listed` built from `path`, `line` and `what` has no
    column and no name; `Surface(0, 0, 0)` has no `hashed` count (no digest taken); the stamp is
    `RepositoryIndex`'s last field but the folders left out, and reads `()` when no stamp was asked for, as
    `index_workspace` and `index_repository` give by default. Asking stamps (the control)."""
    item = service_index.Listed(Path("x"), 1, "what")
    assert (item.column, item.name) == (None, None)
    assert service_index.Surface(0, 0, 0).hashed is None
    names = [field.name for field in dataclasses.fields(service_index.RepositoryIndex)]
    assert names[-2:] == ["stamp", "left_out"], names
    ws = copy_four_language(tmp_path)
    for index in service_index.index_workspace(ws):
        assert (index.stamp, index.surface.hashed) == ((), None), index.repository
        assert index.left_out == ()
    repository = workspace.Repository("orders", ws / "orders")
    assert service_index.index_repository(ws, repository).stamp == ()
    asked = stamped(ws, "orders")
    assert asked.stamp and asked.surface.hashed == 3


def test_a_listing_names_the_kit_column_it_stands_for_and_an_interface_its_declared_name(
    tmp_path: Path,
) -> None:
    """team-map-provenance's design, Technical Approach 3: `Listed.column` is set by each
    listing that stands for a kit column's value: build files that disagree for Language (whose
    column the refused-package test asserts), a `Test command:` line the kit cannot write and a
    `scripts.test` no single lock file names for Test command, an OpenAPI document, a `.proto`
    service, a GraphQL root type and a route table for Produces; `Listed.name` only by
    an OpenAPI or `.proto` listing, the declared name the kit could not write. Each branch that
    lists a `Test command:` line sets its column: one holding a character outside ASCII (a), a
    control character (c, BEL, in `AGENTS.md`) and a `|` (d, in `README.md`); an OpenAPI title
    holding a BEL (a) is listed as an unprintable value under its declared title. One listing
    per row: each repository is labelled, and the rows are compared with their counts."""
    test_command, produces = service_index.TEST_COMMAND, service_index.PRODUCES
    routes = "# a\n\n## Routes\n\n| Method | Path |\n|---|---|\n| GET | /a |\n"
    bel = chr(7)
    repositories = {
        "a": {
            "AGENTS.md": f"# a\n\nTest command: pyt{chr(0xE9)}st\n",
            "README.md": routes,
            "openapi.yaml": _openapi("a-api", None),
            "api/bel.openapi.yaml": _openapi(f"bel{bel}api", "v1"),
            "a.proto": "package a;\nservice AService {}\n",
            "schema.graphql": "type Query {\n  a: String\n}\n",
        },
        "b": {"package.json": package_json(name="b", scripts={"test": "vitest run"})},
        "c": {"AGENTS.md": f"# c\n\nTest command: make{bel}test\n"},
        "d": {"README.md": "# d\n\nTest command: make test | tee log\n"},
    }
    listed = [
        (label, item)
        for label, files in repositories.items()
        for item in stamped_repository(tmp_path / label, files).listed
    ]
    listings = [
        (label, item.path.name, item.column, item.name) for label, item in listed
    ]
    assert sorted(listings, key=repr) == sorted(
        [
            ("a", "AGENTS.md", test_command, None),
            ("a", "README.md", produces, None),
            ("a", "openapi.yaml", produces, "a-api"),
            ("a", "bel.openapi.yaml", produces, f"bel{bel}api"),
            ("a", "a.proto", produces, "AService"),
            ("a", "schema.graphql", produces, None),
            ("b", "package.json", test_command, None),
            ("c", "AGENTS.md", test_command, None),
            ("d", "README.md", test_command, None),
        ],
        key=repr,
    )
    unprintable = [
        (label, item.path.name)
        for label, item in listed
        if item.what == service_index.UNPRINTABLE
    ]
    assert sorted(unprintable) == [("a", "bel.openapi.yaml"), ("c", "AGENTS.md")]


def test_a_stamped_index_digests_the_files_it_reads_and_runs_nothing_they_hold(
    tmp_path: Path,
) -> None:
    """team-map-provenance#NFR-03 at the digest step: shipping's `Makefile` and portal's
    `package.json` hold commands that would leave a marker file if run. The control: each
    command, run for real in a copy of its service (`make test`, and the `scripts.test` line
    through the shell as npm runs it), leaves its marker, which is then deleted. The stamped index
    digests both (the positive precondition: the digest step read them) and no marker exists:
    the `Makefile` by its bytes, the `package.json` by its parts, which hold the planted script
    as its `scripts.test` string (team-map-provenance#CH-39). A control whose tool is missing
    here is skipped and counted, never a pass."""
    ws = copy_four_language(tmp_path)
    marker = tmp_path / "EXECUTED-MAKE"
    edit(
        ws / "shipping" / "Makefile", "\tgo test ./...", f"\ttouch {marker.as_posix()}"
    )
    npm = tmp_path / "EXECUTED-NPM"
    edit(
        ws / "portal" / "package.json",
        '"vitest run"',
        json.dumps(f"node -e \"require('fs').writeFileSync('{npm.as_posix()}','')\""),
    )
    script = json.loads(written(ws / "portal" / "package.json"))["scripts"]["test"]
    controls = (
        ("shipping", ("make", "touch"), ["make", "test"], False, marker),
        ("portal", ("node",), script, True, npm),
    )
    missing: list[str] = []
    for service, tools, command, shell, planted in controls:
        absent = [tool for tool in tools if shutil.which(tool) is None]
        if absent:
            missing.append(f"{service} (no {', '.join(absent)})")
            continue
        copy = shutil.copytree(ws / service, tmp_path / "control" / service)
        done = subprocess.run(
            command,
            cwd=copy,
            shell=shell,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert planted.is_file(), (service, done.returncode, done.stdout, done.stderr)
        planted.unlink()
    shipping, portal = stamped(ws, "shipping"), stamped(ws, "portal")
    assert stamped_files(shipping)["Makefile"] == digest_of(
        (ws / "shipping" / "Makefile").read_bytes()
    )
    assert stamped_files(portal)["package.json"] == parts_digest_of(
        package_parts(typescript=True, test=script)
    )
    assert not list(tmp_path.glob("EXECUTED-*"))
    if missing:
        pytest.skip(f"no control for {'; '.join(missing)}: counted, never a pass")


# --- team-map-provenance: the merge decides by ownership -------------------------------------
# Each case calls `merge` with rows read back as a later run reads them (`_block_with`), indexes
# built by hand, the values the provenance block records per service and the services that are
# fill-only in the run. The names the change adds are reached through the module and the
# result, so this file still imports on a tree without them.

LANGUAGE_COLUMN = service_index.LANGUAGE
RULES_COLUMN = service_index.RULES
TEST_COLUMN = service_index.TEST_COMMAND
PRODUCES_COLUMN = service_index.PRODUCES
KIT_CELL_COLUMNS = (LANGUAGE_COLUMN, RULES_COLUMN, TEST_COLUMN, PRODUCES_COLUMN)
UV_PYTEST = "`uv run pytest`"
MAKE_TEST = "`make test`"
# Orders' kit cells when a case changes one of them: nothing reads the other three, so each
# stays the team's, with no line and no record.
ORDERS_CELLS: Mapping[str, str] = {
    LANGUAGE_COLUMN: "Python",
    RULES_COLUMN: "orders/AGENTS.md",
    TEST_COLUMN: UV_PYTEST,
    PRODUCES_COLUMN: "orders-api@v1",
}


def read_at(
    column: str, value: str, path: str, line: int | None
) -> service_index.Found:
    """A value a source gave, `path` relative to the workspace folder as a report prints it."""
    return service_index.Found(column, value, Path(path), line)


def where(found: service_index.Found) -> str:
    """Where a value was read, as a report line names it: the path, and its line when it has
    one."""
    path = found.path.as_posix()
    return path if found.line is None else f"{path}:{found.line}"


MAKEFILE_READ = read_at(TEST_COLUMN, MAKE_TEST, "orders/Makefile", 3)
PYTHON_READ = read_at(LANGUAGE_COLUMN, "Python", "orders/pyproject.toml", None)
API_V1 = read_at(PRODUCES_COLUMN, "orders-api@v1", "orders/openapi.yaml", 2)
API_V2 = read_at(PRODUCES_COLUMN, "orders-api@v2", "orders/openapi.yaml", 2)
# The sources are read in sorted path order, so the admin document comes before the root one.
ADMIN_V1 = read_at(
    PRODUCES_COLUMN, "orders-admin@v1", "orders/api/admin.openapi.yaml", 2
)
UNWRITABLE_COMMAND = service_index.Listed(
    Path("orders/AGENTS.md"),
    6,
    "Test command pytest -q | tee out.log, not written: a | or a backtick would break the "
    "table cell",
    TEST_COLUMN,
)


def hand_index(
    service: str,
    read: Sequence[service_index.Found] = (),
    listed: Sequence[service_index.Listed] = (),
) -> service_index.RepositoryIndex:
    """An index of `service` built by hand: the values read in the order given, the listings,
    nothing unread."""
    return service_index.RepositoryIndex(
        workspace.Repository(service, Path(service)),
        tuple(read),
        tuple(listed),
        (),
        service_index.Surface(0, 0, 0),
    )


def kit_line(service: str, cells: Mapping[str, str], owner: str = "-") -> str:
    """A team-map row of `service` holding `cells` in the four kit columns, Consumes empty."""
    values = [cells[column] for column in KIT_CELL_COLUMNS]
    return "| " + " | ".join([service, owner, *values, "-"]) + " |"


def report_of(merge: service_index.Merge) -> tuple[tuple[str, ...], ...]:
    """The merge's records, each found value as the place it was read: the rewrites, the
    removals and the appends, then the differences, which the `kept as` lines print."""
    return (
        *(
            ("REWRITE", item.service, item.column, item.old, item.new, where(item.at))
            for item in merge.rewrites
        ),
        *(
            ("REMOVED", item.service, item.column, item.value)
            for item in merge.removals
        ),
        *(
            ("ADDED", item.service, item.interface, where(item.at))
            for item in merge.appends
        ),
        *(
            ("KEPT", item.service, item.column, item.kept, item.read, where(item.at))
            for item in merge.differences
        ),
    )


def kit_of(merge: service_index.Merge) -> dict[str, dict[str, tuple[str, ...]]]:
    """The kit's values the merge returns, by service and column."""
    return {service: dict(values) for service, values in merge.kit_values.items()}


@dataclass(frozen=True)
class Owned:
    """One kit cell of orders' row: what it holds, what the block records for it (None: the
    block has no entry for orders; `()`: an entry with no record of the cell), what the
    sources give and list, and whether the run is fill-only for orders; then the cell after the
    merge, the merge's records as `report_of` gives them, and the kit's values of the cell
    after it."""

    column: str
    cell: str
    recorded: tuple[str, ...] | None
    read: tuple[service_index.Found, ...]
    after: str
    report: tuple[tuple[str, ...], ...]
    kit: tuple[str, ...]
    listed: tuple[service_index.Listed, ...] = ()
    fill_only: bool = False


def assert_owned(example: Owned) -> None:
    """Merge orders' row holding `example.cell` and check the cell, the records and the kit's
    values exactly; the other three cells stay as they were, and a cell that keeps its value
    keeps the row's bytes."""
    line = kit_line(
        "orders", {**ORDERS_CELLS, example.column: example.cell}, "team-orders"
    )
    recorded: dict[str, dict[str, tuple[str, ...]]] = {}
    if example.recorded is not None:
        recorded["orders"] = (
            {example.column: example.recorded} if example.recorded else {}
        )
    merge = service_index.merge(
        _block_with([line]),
        (hand_index("orders", example.read, example.listed),),
        recorded=recorded,
        fill_only={"orders"} if example.fill_only else set[str](),
    )
    (row,) = merge.rows
    assert {
        column: row.cells[column]
        for column in KIT_CELL_COLUMNS
        if column != example.column
    } == {
        column: value
        for column, value in ORDERS_CELLS.items()
        if column != example.column
    }
    assert row.cells[example.column] == example.after
    assert report_of(merge) == example.report
    assert kit_of(merge) == {
        "orders": {example.column: example.kit} if example.kit else {}
    }
    if example.after == example.cell:
        assert row.text == line


AC_01_ROWS = [
    pytest.param(
        Owned(
            TEST_COLUMN,
            UV_PYTEST,
            (UV_PYTEST,),
            (MAKEFILE_READ,),
            MAKE_TEST,
            (
                (
                    "REWRITE",
                    "orders",
                    TEST_COLUMN,
                    UV_PYTEST,
                    MAKE_TEST,
                    "orders/Makefile:3",
                ),
            ),
            (MAKE_TEST,),
        ),
        id="team-map-provenance#AC-01-row-1",
    ),
    pytest.param(
        Owned(
            TEST_COLUMN,
            "`uv run pytest -x`",
            (UV_PYTEST,),
            (MAKEFILE_READ,),
            "`uv run pytest -x`",
            (
                (
                    "KEPT",
                    "orders",
                    TEST_COLUMN,
                    "`uv run pytest -x`",
                    MAKE_TEST,
                    "orders/Makefile:3",
                ),
            ),
            (),
        ),
        id="team-map-provenance#AC-01-row-2",
    ),
    pytest.param(
        Owned(
            TEST_COLUMN,
            MAKE_TEST,
            (UV_PYTEST,),
            (MAKEFILE_READ,),
            MAKE_TEST,
            (),
            (MAKE_TEST,),
        ),
        id="team-map-provenance#AC-01-row-3",
    ),
    # The same row with the cell typed without backticks: equal, so its bytes stay, and the
    # record is the value read, never the cell's bytes.
    pytest.param(
        Owned(
            TEST_COLUMN,
            "make test",
            (UV_PYTEST,),
            (MAKEFILE_READ,),
            "make test",
            (),
            (MAKE_TEST,),
        ),
        id="team-map-provenance#AC-01-row-3-without-backticks",
    ),
    pytest.param(
        Owned(LANGUAGE_COLUMN, "-", (), (PYTHON_READ,), "Python", (), ("Python",)),
        id="team-map-provenance#AC-01-row-4",
    ),
    pytest.param(
        Owned(
            RULES_COLUMN,
            "orders/AGENTS.md",
            ("orders/AGENTS.md",),
            (read_at(RULES_COLUMN, "orders/AGENTS.md", "orders/AGENTS.md", None),),
            "orders/AGENTS.md",
            (),
            ("orders/AGENTS.md",),
        ),
        id="team-map-provenance#AC-01-row-5",
    ),
    pytest.param(
        Owned(
            TEST_COLUMN,
            UV_PYTEST,
            (UV_PYTEST,),
            (),
            "-",
            (("REMOVED", "orders", TEST_COLUMN, UV_PYTEST),),
            (),
        ),
        id="team-map-provenance#AC-01-row-6",
    ),
    # Rows 7 and 8: the listing, the could-not-read line and the exit are the run's; the
    # merge reports nothing for the cell and keeps the value recorded.
    pytest.param(
        Owned(
            TEST_COLUMN,
            UV_PYTEST,
            (UV_PYTEST,),
            (),
            UV_PYTEST,
            (),
            (UV_PYTEST,),
            listed=(UNWRITABLE_COMMAND,),
        ),
        id="team-map-provenance#AC-01-row-7",
    ),
    pytest.param(
        Owned(
            TEST_COLUMN,
            UV_PYTEST,
            (UV_PYTEST,),
            (),
            UV_PYTEST,
            (),
            (UV_PYTEST,),
            fill_only=True,
        ),
        id="team-map-provenance#AC-01-row-8",
    ),
]

AC_02_ROWS = [
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (API_V2,),
            "orders-api@v2",
            (
                (
                    "REWRITE",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            ("orders-api@v2",),
        ),
        id="team-map-provenance#AC-02-row-1",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1, orders-events@v1",
            ("orders-api@v1",),
            (API_V2,),
            "orders-api@v2, orders-events@v1",
            (
                (
                    "REWRITE",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            ("orders-api@v2",),
        ),
        id="team-map-provenance#AC-02-row-2",
    ),
    # The kit's interface last in the cell: rewritten where it stands, not removed and appended.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-events@v1, orders-api@v1",
            ("orders-api@v1",),
            (API_V2,),
            "orders-events@v1, orders-api@v2",
            (
                (
                    "REWRITE",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            ("orders-api@v2",),
        ),
        id="team-map-provenance#AC-02-row-2-kit-interface-last",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1.1",
            ("orders-api@v1",),
            (API_V2,),
            "orders-api@v1.1",
            (
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1.1",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            (),
        ),
        id="team-map-provenance#AC-02-row-3",
    ),
    # Two read interfaces each kept out by a team interface of its name: one line each, in the
    # order read, each holding the whole cell.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1.1, orders-admin@v0",
            ("orders-api@v1",),
            (ADMIN_V1, API_V2),
            "orders-api@v1.1, orders-admin@v0",
            (
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1.1, orders-admin@v0",
                    "orders-admin@v1",
                    "orders/api/admin.openapi.yaml:2",
                ),
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1.1, orders-admin@v0",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            (),
        ),
        id="team-map-provenance#AC-02-row-3-two-names-kept-out",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v2",
            ("orders-api@v1",),
            (API_V2,),
            "orders-api@v2",
            (),
            ("orders-api@v2",),
        ),
        id="team-map-provenance#AC-02-row-4",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (ADMIN_V1, API_V1),
            "orders-api@v1, orders-admin@v1",
            (
                (
                    "ADDED",
                    "orders",
                    "orders-admin@v1",
                    "orders/api/admin.openapi.yaml:2",
                ),
            ),
            ("orders-api@v1", "orders-admin@v1"),
        ),
        id="team-map-provenance#AC-02-row-5",
    ),
    # Two new interfaces whose reading order is not their name order: appended as read.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (
                read_at(
                    PRODUCES_COLUMN, "orders-zeta@v1", "orders/api/a.openapi.yaml", 2
                ),
                read_at(
                    PRODUCES_COLUMN, "orders-alpha@v1", "orders/api/b.openapi.yaml", 2
                ),
                API_V1,
            ),
            "orders-api@v1, orders-zeta@v1, orders-alpha@v1",
            (
                ("ADDED", "orders", "orders-zeta@v1", "orders/api/a.openapi.yaml:2"),
                ("ADDED", "orders", "orders-alpha@v1", "orders/api/b.openapi.yaml:2"),
            ),
            ("orders-api@v1", "orders-zeta@v1", "orders-alpha@v1"),
        ),
        id="team-map-provenance#AC-02-row-5-in-the-order-read",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1, orders-admin@v1",
            ("orders-api@v1", "orders-admin@v1"),
            (API_V1,),
            "orders-api@v1",
            (("REMOVED", "orders", PRODUCES_COLUMN, "orders-admin@v1"),),
            ("orders-api@v1",),
        ),
        id="team-map-provenance#AC-02-row-6",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-events@v1",
            ("orders-api@v1",),
            (API_V1,),
            "orders-events@v1, orders-api@v1",
            (("ADDED", "orders", "orders-api@v1", "orders/openapi.yaml:2"),),
            ("orders-api@v1",),
        ),
        id="team-map-provenance#AC-02-row-7",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (),
            "orders-api@v1",
            (),
            ("orders-api@v1",),
            listed=(
                service_index.Listed(
                    Path("orders/openapi.yaml"),
                    2,
                    "name orders-api, version 2.0.0",
                    PRODUCES_COLUMN,
                    "orders-api",
                ),
            ),
        ),
        id="team-map-provenance#AC-02-row-8",
    ),
    # The twin: the unwritable declaration names another interface, so it keeps nothing.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (),
            "-",
            (("REMOVED", "orders", PRODUCES_COLUMN, "orders-api@v1"),),
            (),
            listed=(
                service_index.Listed(
                    Path("orders/openapi.yaml"),
                    2,
                    "name orders-public, version 2.0.0",
                    PRODUCES_COLUMN,
                    "orders-public",
                ),
            ),
        ),
        id="team-map-provenance#AC-02-row-8-another-name",
    ),
]

AC_03_ROWS = [
    pytest.param(
        Owned(TEST_COLUMN, "-", (), (MAKEFILE_READ,), MAKE_TEST, (), (MAKE_TEST,)),
        id="team-map-provenance#AC-03",
    ),
]

AC_04_ROWS = [
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            None,
            (API_V1,),
            "orders-api@v1",
            (),
            ("orders-api@v1",),
        ),
        id="team-map-provenance#AC-04-row-1",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            None,
            (API_V2,),
            "orders-api@v1",
            (
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            (),
        ),
        id="team-map-provenance#AC-04-row-2",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1, orders-events@v1",
            None,
            (ADMIN_V1, API_V1),
            "orders-api@v1, orders-events@v1, orders-admin@v1",
            (
                (
                    "ADDED",
                    "orders",
                    "orders-admin@v1",
                    "orders/api/admin.openapi.yaml:2",
                ),
            ),
            ("orders-api@v1", "orders-admin@v1"),
        ),
        id="team-map-provenance#AC-04-row-3",
    ),
    pytest.param(
        Owned(
            LANGUAGE_COLUMN,
            "Go",
            (),
            (read_at(LANGUAGE_COLUMN, "Go", "orders/go.mod", None),),
            "Go",
            (),
            ("Go",),
        ),
        id="team-map-provenance#AC-04-row-4",
    ),
    pytest.param(
        Owned(
            LANGUAGE_COLUMN,
            "Go",
            (),
            (PYTHON_READ,),
            "Go",
            (
                (
                    "KEPT",
                    "orders",
                    LANGUAGE_COLUMN,
                    "Go",
                    "Python",
                    "orders/pyproject.toml",
                ),
            ),
            (),
        ),
        id="team-map-provenance#AC-04-row-5",
    ),
]


@pytest.mark.parametrize(
    "example", [*AC_01_ROWS, *AC_02_ROWS, *AC_03_ROWS, *AC_04_ROWS]
)
def test_each_examples_row_gives_its_cell_its_report_and_its_record(
    example: Owned,
) -> None:
    """team-map-provenance#AC-01, team-map-provenance#AC-02, team-map-provenance#AC-03 and
    team-map-provenance#AC-04 at the function level, each Examples row cited by its id and row:
    the cell after the merge, the merge's rewrite, removal, append and difference records, and
    the kit's values it returns, all three exactly. Rows 7 and 8 of team-map-provenance#AC-01
    have no record here: their listing, could-not-read line and exit are the run's. Twins beside some rows separate a
    rule from its neighbour: the cell without backticks, the kit's interface last in the cell,
    two names kept out, two appends in the order read, a declaration of another name."""
    assert_owned(example)


def _single_value_rules(
    column: str, kit: str, read: str, team: str, path: str, line: int | None
) -> dict[str, Owned]:
    """The design's rules 1 to 9 for one single-value column, with the twins that separate each
    from its neighbour: `kit` is the value the block records, `read` another value a source
    gives at `path` and `line`, `team` a value the team typed."""
    found = read_at(column, read, path, line)
    same = read_at(column, kit, path, line)
    at = where(found)
    listing = service_index.Listed(Path(path), line, "listed", column)
    elsewhere = service_index.Listed(Path(path), line, "listed", PRODUCES_COLUMN)
    kept = (("KEPT", "orders", column, team, read, at),)
    removed = (("REMOVED", "orders", column, kit),)
    return {
        "1": Owned(column, "-", (), (found,), read, (), (read,)),
        "1-handed-back": Owned(column, "-", (kit,), (found,), read, (), (read,)),
        "1-fill-only": Owned(
            column, "-", (kit,), (found,), read, (), (read,), fill_only=True
        ),
        "2": Owned(column, kit, (), (same,), kit, (), (kit,)),
        "2-fill-only": Owned(column, kit, (), (same,), kit, (), (kit,), fill_only=True),
        "3": Owned(
            column,
            kit,
            (kit,),
            (found,),
            read,
            (("REWRITE", "orders", column, kit, read, at),),
            (read,),
        ),
        "4": Owned(
            column,
            kit,
            (kit,),
            (found,),
            kit,
            (("KEPT", "orders", column, kit, read, at),),
            (kit,),
            fill_only=True,
        ),
        "5": Owned(column, team, (kit,), (found,), team, kept, ()),
        "5-no-record": Owned(column, team, None, (found,), team, kept, ()),
        "5-fill-only": Owned(
            column, team, (kit,), (found,), team, kept, (), fill_only=True
        ),
        "6": Owned(column, kit, (kit,), (), kit, (), (kit,), listed=(listing,)),
        "6-a-listing-of-another-column": Owned(
            column, kit, (kit,), (), "-", removed, (), listed=(elsewhere,)
        ),
        "7": Owned(column, kit, (kit,), (), "-", removed, ()),
        "8": Owned(column, kit, (kit,), (), kit, (), (kit,), fill_only=True),
        "9": Owned(column, team, (kit,), (), team, (), ()),
        "9-no-record": Owned(column, team, None, (), team, (), ()),
    }


SINGLE_VALUE_RULES = [
    pytest.param(example, id=f"rule-{rule}-{column.lower().replace(' ', '-')}")
    for column, kit, read, team, path, line in (
        (LANGUAGE_COLUMN, "Python", "Go", "Rust", "orders/go.mod", None),
        (
            RULES_COLUMN,
            "orders/AGENTS.md",
            "orders/docs/AGENTS.md",
            "docs/RULES.md",
            "orders/docs/AGENTS.md",
            None,
        ),
        (TEST_COLUMN, UV_PYTEST, MAKE_TEST, "`tox`", "orders/Makefile", 3),
    )
    for rule, example in _single_value_rules(
        column, kit, read, team, path, line
    ).items()
]


@pytest.mark.parametrize("example", SINGLE_VALUE_RULES)
def test_each_single_value_rule_holds_for_language_rules_file_and_test_command(
    example: Owned,
) -> None:
    """team-map-provenance#C-28 and team-map-provenance#C-27 at the function level: the
    design's rules 1 to 9 of The merge for each of the three single-value columns, rule 9 (a
    value no record owns and no source declares, kept without a line) included. Each rule has
    a twin that differs by one fact: a record against none, fill-only against an ordinary
    write, a listing of the column against one of another column."""
    assert_owned(example)


PRODUCES_RULES = [
    # team-map-provenance#C-37: a kit interface whose name is read twice is removed, and both
    # reads appended.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (
                read_at(
                    PRODUCES_COLUMN, "orders-api@v3", "orders/api/v3.openapi.yaml", 2
                ),
                API_V2,
            ),
            "orders-api@v3, orders-api@v2",
            (
                ("REMOVED", "orders", PRODUCES_COLUMN, "orders-api@v1"),
                ("ADDED", "orders", "orders-api@v3", "orders/api/v3.openapi.yaml:2"),
                ("ADDED", "orders", "orders-api@v2", "orders/openapi.yaml:2"),
            ),
            ("orders-api@v3", "orders-api@v2"),
        ),
        id="name-read-twice",
    ),
    # team-map-provenance#C-37: a kit interface whose name stands twice in the cell is removed;
    # the team's one of that name keeps the read out, and its line holds the cell as the write
    # leaves it.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1, orders-api@v1.1",
            ("orders-api@v1",),
            (API_V2,),
            "orders-api@v1.1",
            (
                ("REMOVED", "orders", PRODUCES_COLUMN, "orders-api@v1"),
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1.1",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            (),
        ),
        id="name-twice-in-the-cell",
    ),
    # The `kept as` line of an ordinary write holds the cell as the write leaves it, an
    # interface appended in the same write included.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1.1",
            (),
            (ADMIN_V1, API_V2),
            "orders-api@v1.1, orders-admin@v1",
            (
                (
                    "ADDED",
                    "orders",
                    "orders-admin@v1",
                    "orders/api/admin.openapi.yaml:2",
                ),
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1.1, orders-admin@v1",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            ("orders-admin@v1",),
        ),
        id="kept-as-holds-the-cell-as-left",
    ),
    # A declared name holding a control character is compared, and never written or recorded.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (),
            "-",
            (("REMOVED", "orders", PRODUCES_COLUMN, "orders-api@v1"),),
            (),
            listed=(
                service_index.Listed(
                    Path("orders/openapi.yaml"),
                    2,
                    service_index.UNPRINTABLE,
                    PRODUCES_COLUMN,
                    f"orders-api{chr(7)}",
                ),
            ),
        ),
        id="a-name-with-a-control-character-keeps-nothing",
    ),
    # (d): a recorded interface the team took out, which no source declares, leaves the record.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-events@v1",
            ("orders-api@v1",),
            (),
            "orders-events@v1",
            (),
            (),
        ),
        id="d-a-recorded-interface-gone-from-the-cell",
    ),
    # A cell found empty is filled with every value read, all recorded, as a fill: no append.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "-",
            ("orders-api@v1",),
            (ADMIN_V1, API_V2),
            "orders-admin@v1, orders-api@v2",
            (),
            ("orders-admin@v1", "orders-api@v2"),
        ),
        id="an-empty-cell-is-filled",
    ),
    # Fill-only: (a) keeps a recorded interface against another version and keeps it recorded.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (API_V2,),
            "orders-api@v1",
            (
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1",
                    "orders-api@v2",
                    "orders/openapi.yaml:2",
                ),
            ),
            ("orders-api@v1",),
            fill_only=True,
        ),
        id="fill-only-a-keeps-the-kit-interface",
    ),
    # Fill-only: (a) does not remove a recorded interface no source declares.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1, orders-admin@v1",
            ("orders-api@v1", "orders-admin@v1"),
            (API_V1,),
            "orders-api@v1, orders-admin@v1",
            (
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1, orders-admin@v1",
                    "orders-api@v1",
                    "orders/openapi.yaml:2",
                ),
            ),
            ("orders-api@v1", "orders-admin@v1"),
            fill_only=True,
        ),
        id="fill-only-a-removes-nothing",
    ),
    # Fill-only: (c) appends nothing, and the cell gets today's one line with every value read.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            (ADMIN_V1, API_V1),
            "orders-api@v1",
            (
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1",
                    "orders-admin@v1, orders-api@v1",
                    "orders/api/admin.openapi.yaml:2",
                ),
            ),
            ("orders-api@v1",),
            fill_only=True,
        ),
        id="fill-only-c-appends-nothing",
    ),
    # Fill-only, two read interfaces a team interface of each name keeps out: one line for the
    # cell, not one per interface.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1.1, orders-admin@v0",
            (),
            (ADMIN_V1, API_V2),
            "orders-api@v1.1, orders-admin@v0",
            (
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1.1, orders-admin@v0",
                    "orders-admin@v1, orders-api@v2",
                    "orders/api/admin.openapi.yaml:2",
                ),
            ),
            (),
            fill_only=True,
        ),
        id="fill-only-one-kept-as-line-for-the-cell",
    ),
    # The move (team-map-provenance#UC-01 A6) with no block: the cell keeps its bytes, the
    # interface equal to a read one is adopted (b), and the cell's line is today's.
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1, orders-events@v1",
            None,
            (ADMIN_V1, API_V1),
            "orders-api@v1, orders-events@v1",
            (
                (
                    "KEPT",
                    "orders",
                    PRODUCES_COLUMN,
                    "orders-api@v1, orders-events@v1",
                    "orders-admin@v1, orders-api@v1",
                    "orders/api/admin.openapi.yaml:2",
                ),
            ),
            ("orders-api@v1",),
            fill_only=True,
        ),
        id="fill-only-b-adopts-on-the-move",
    ),
    pytest.param(
        Owned(
            PRODUCES_COLUMN,
            "-",
            ("orders-api@v1",),
            (ADMIN_V1, API_V2),
            "orders-admin@v1, orders-api@v2",
            (),
            ("orders-admin@v1", "orders-api@v2"),
            fill_only=True,
        ),
        id="fill-only-an-empty-cell-is-filled",
    ),
]


@pytest.mark.parametrize("example", PRODUCES_RULES)
def test_produces_is_merged_interface_by_interface(example: Owned) -> None:
    """team-map-provenance#C-36 and team-map-provenance#C-37 at the function level, and the
    design's Produces steps (a) to (d) beyond the Examples rows: a name read twice or standing
    twice in the cell removes the kit's interface and rewrites nothing; the ordinary write's
    `kept as` line holds the cell as the write leaves it (team-map-provenance#Q-12); a declared
    name is compared and never written; a recorded interface gone from the cell leaves the
    record; an empty cell is filled; and in fill-only (team-map-provenance#UC-01 A3 and A6)
    nothing is rewritten, removed or appended, recorded interfaces stay recorded, and a cell
    gets today's one `kept as` line with every value read (team-map-provenance#VF-10)."""
    assert_owned(example)


def test_one_call_merges_each_cell_by_its_own_rule_and_leaves_the_rest_alone() -> None:
    """team-map-provenance#C-03 at the function level: in one call orders' Language is
    rewritten, its Rules file stays the kit's, its Test command is removed, its Produces has
    the kit's interface rewritten in place and a new one appended beside the team's; billing's
    test command, the team's, stays with its `kept as` line; portal's Produces, cleared by the
    team, is filled and recorded with no append; shipping, whose every cell equals its
    source, keeps its bytes; a row whose folder is gone and a repeated Service's later copy
    keep theirs and get no record; a repository the table does not name gets a row that is all
    the kit's. The same inputs given in the other order give the same merge
    (team-map-provenance#NFR-05)."""
    lines = [
        "| orders | team-orders | Python | orders/AGENTS.md | `uv run pytest` "
        "| orders-api@v1, orders-events@v1 | - |",
        "| billing | team-billing | C# | billing/AGENTS.md | `dotnet test --no-build` "
        "| billing-api@v1 | orders-events@v1 |",
        "| portal | - | TypeScript | portal/AGENTS.md | `npm test` | - | - |",
        "|shipping| - |Go| shipping/AGENTS.md |`make test`|ShippingApi@v2|-|",
        "| ledger | - | Go | ledger/AGENTS.md | - | - | - |",
        "| billing | - | Go | - | - | - | - |",
    ]
    indexes = (
        hand_index(
            "orders",
            (
                read_at(LANGUAGE_COLUMN, "Go", "orders/go.mod", None),
                read_at(RULES_COLUMN, "orders/AGENTS.md", "orders/AGENTS.md", None),
                ADMIN_V1,
                API_V2,
            ),
        ),
        hand_index(
            "billing",
            (
                read_at(LANGUAGE_COLUMN, "C#", "billing/billing.csproj", None),
                read_at(RULES_COLUMN, "billing/AGENTS.md", "billing/AGENTS.md", None),
                read_at(TEST_COLUMN, "`dotnet test`", "billing/README.md", 5),
                read_at(PRODUCES_COLUMN, "billing-api@v1", "billing/openapi.yaml", 3),
            ),
        ),
        hand_index(
            "portal",
            (
                read_at(LANGUAGE_COLUMN, "TypeScript", "portal/package.json", None),
                read_at(RULES_COLUMN, "portal/AGENTS.md", "portal/AGENTS.md", None),
                read_at(TEST_COLUMN, "`npm test`", "portal/package.json", 6),
                read_at(PRODUCES_COLUMN, "portal-api@v3", "portal/openapi.yaml", 3),
            ),
        ),
        hand_index(
            "shipping",
            (
                read_at(LANGUAGE_COLUMN, "Go", "shipping/go.mod", None),
                read_at(RULES_COLUMN, "shipping/AGENTS.md", "shipping/AGENTS.md", None),
                read_at(TEST_COLUMN, MAKE_TEST, "shipping/Makefile", 3),
                read_at(
                    PRODUCES_COLUMN, "ShippingApi@v2", "shipping/shipping.proto", 5
                ),
            ),
        ),
        hand_index(
            "zeta",
            (
                read_at(LANGUAGE_COLUMN, "Python", "zeta/pyproject.toml", None),
                read_at(RULES_COLUMN, "zeta/AGENTS.md", "zeta/AGENTS.md", None),
                read_at(PRODUCES_COLUMN, "zeta-api@v1", "zeta/openapi.yaml", 2),
            ),
        ),
    )
    recorded: dict[str, dict[str, tuple[str, ...]]] = {
        "orders": {
            LANGUAGE_COLUMN: ("Python",),
            RULES_COLUMN: ("orders/AGENTS.md",),
            TEST_COLUMN: (UV_PYTEST,),
            PRODUCES_COLUMN: ("orders-api@v1",),
        },
        "billing": {
            LANGUAGE_COLUMN: ("C#",),
            RULES_COLUMN: ("billing/AGENTS.md",),
            PRODUCES_COLUMN: ("billing-api@v1",),
        },
        "portal": {
            LANGUAGE_COLUMN: ("TypeScript",),
            RULES_COLUMN: ("portal/AGENTS.md",),
            TEST_COLUMN: ("`npm test`",),
            PRODUCES_COLUMN: ("portal-api@v2",),
        },
        "shipping": {},
        "ledger": {LANGUAGE_COLUMN: ("Go",)},
    }
    rows = _block_with(lines)
    merge = service_index.merge(rows, indexes, recorded=recorded, fill_only=())
    texts = [row.text for row in merge.rows]
    assert texts[1:] == [
        lines[1],
        "| portal | - | TypeScript | portal/AGENTS.md | `npm test` | portal-api@v3 | - |",
        lines[3],
        lines[4],
        lines[5],
        "| zeta | - | Python | zeta/AGENTS.md | - | zeta-api@v1 | - |",
    ]
    assert {column: merge.rows[0].cells[column] for column in KIT_CELL_COLUMNS} == {
        LANGUAGE_COLUMN: "Go",
        RULES_COLUMN: "orders/AGENTS.md",
        TEST_COLUMN: "-",
        PRODUCES_COLUMN: "orders-api@v2, orders-events@v1, orders-admin@v1",
    }
    assert report_of(merge) == (
        ("REWRITE", "orders", LANGUAGE_COLUMN, "Python", "Go", "orders/go.mod"),
        (
            "REWRITE",
            "orders",
            PRODUCES_COLUMN,
            "orders-api@v1",
            "orders-api@v2",
            "orders/openapi.yaml:2",
        ),
        ("REMOVED", "orders", TEST_COLUMN, UV_PYTEST),
        ("ADDED", "orders", "orders-admin@v1", "orders/api/admin.openapi.yaml:2"),
        (
            "KEPT",
            "billing",
            TEST_COLUMN,
            "`dotnet test --no-build`",
            "`dotnet test`",
            "billing/README.md:5",
        ),
    )
    assert kit_of(merge) == {
        "orders": {
            LANGUAGE_COLUMN: ("Go",),
            RULES_COLUMN: ("orders/AGENTS.md",),
            PRODUCES_COLUMN: ("orders-api@v2", "orders-admin@v1"),
        },
        "billing": {
            LANGUAGE_COLUMN: ("C#",),
            RULES_COLUMN: ("billing/AGENTS.md",),
            PRODUCES_COLUMN: ("billing-api@v1",),
        },
        "portal": {
            LANGUAGE_COLUMN: ("TypeScript",),
            RULES_COLUMN: ("portal/AGENTS.md",),
            TEST_COLUMN: ("`npm test`",),
            PRODUCES_COLUMN: ("portal-api@v3",),
        },
        "shipping": {
            LANGUAGE_COLUMN: ("Go",),
            RULES_COLUMN: ("shipping/AGENTS.md",),
            TEST_COLUMN: (MAKE_TEST,),
            PRODUCES_COLUMN: ("ShippingApi@v2",),
        },
        "zeta": {
            LANGUAGE_COLUMN: ("Python",),
            RULES_COLUMN: ("zeta/AGENTS.md",),
            PRODUCES_COLUMN: ("zeta-api@v1",),
        },
    }
    assert merge.without_folder == ("ledger",)
    turned = service_index.merge(
        rows,
        tuple(reversed(indexes)),
        recorded=dict(reversed(recorded.items())),
        fill_only=(),
    )
    assert turned == merge


def test_a_fill_only_service_fills_only_empty_cells_and_keeps_its_records() -> None:
    """team-map-provenance#UC-01 A3 and A6, the old layout and the way back: a service that is
    fill-only changes no filled cell, fills an empty one with the value read, appends nothing,
    and keeps recorded the values rows 4 and 8 and step (a) keep
    (team-map-provenance#NFR-09); its rows and `kept as` lines are exactly those of the merge
    called as before this change, one line per cell. The control: the same inputs in an
    ordinary write rewrite the Test command, remove the Rules file and append to Produces."""
    line = kit_line(
        "orders",
        {
            LANGUAGE_COLUMN: "-",
            RULES_COLUMN: "orders/AGENTS.md",
            TEST_COLUMN: UV_PYTEST,
            PRODUCES_COLUMN: "orders-api@v1, orders-events@v1",
        },
        "team-orders",
    )
    rows = _block_with([line])
    indexes = (hand_index("orders", (PYTHON_READ, MAKEFILE_READ, ADMIN_V1, API_V2)),)
    recorded = {
        "orders": {
            RULES_COLUMN: ("orders/AGENTS.md",),
            TEST_COLUMN: (UV_PYTEST,),
            PRODUCES_COLUMN: ("orders-api@v1",),
        }
    }
    fill_only = service_index.merge(
        rows, indexes, recorded=recorded, fill_only={"orders"}
    )
    today = service_index.merge(rows, indexes)
    assert fill_only.rows == today.rows
    assert fill_only.differences == today.differences
    assert report_of(fill_only) == (
        ("KEPT", "orders", TEST_COLUMN, UV_PYTEST, MAKE_TEST, "orders/Makefile:3"),
        (
            "KEPT",
            "orders",
            PRODUCES_COLUMN,
            "orders-api@v1, orders-events@v1",
            "orders-admin@v1, orders-api@v2",
            "orders/api/admin.openapi.yaml:2",
        ),
    )
    (row,) = fill_only.rows
    assert row.cells[LANGUAGE_COLUMN] == "Python"
    assert kit_of(fill_only) == {
        "orders": {
            LANGUAGE_COLUMN: ("Python",),
            RULES_COLUMN: ("orders/AGENTS.md",),
            TEST_COLUMN: (UV_PYTEST,),
            PRODUCES_COLUMN: ("orders-api@v1",),
        }
    }
    ordinary = service_index.merge(rows, indexes, recorded=recorded, fill_only=())
    (control,) = ordinary.rows
    assert {column: control.cells[column] for column in KIT_CELL_COLUMNS} == {
        LANGUAGE_COLUMN: "Python",
        RULES_COLUMN: "-",
        TEST_COLUMN: MAKE_TEST,
        PRODUCES_COLUMN: "orders-api@v2, orders-events@v1, orders-admin@v1",
    }


def test_a_repeated_service_a_gone_folder_and_a_row_with_no_entry() -> None:
    """team-map-provenance#UC-01 A7, A4, A5 and A1: a Service the table repeats is merged at its
    first row, its later copy keeps its bytes and its empty cells, and the kit's values are the
    first row's; a row whose folder is gone gets no record, though the block records one for
    it; a row with a folder and no entry in the block is classified as with no block at all (a
    cell equal to its source adopted, a different one kept and reported, a new interface
    appended), while orders, which has an entry, follows it."""
    billing = (
        "| billing | team-billing | Go | billing/AGENTS.md | - | billing-api@v1 | - |"
    )
    copy = "| billing | - | Rust | - | - | - | - |"
    ghost = "| ghost | - | Go | ghost/AGENTS.md | - | - | - |"
    orders = kit_line("orders", ORDERS_CELLS, "team-orders")
    billing_index = hand_index(
        "billing",
        (
            read_at(LANGUAGE_COLUMN, "C#", "billing/billing.csproj", None),
            read_at(RULES_COLUMN, "billing/AGENTS.md", "billing/AGENTS.md", None),
            read_at(TEST_COLUMN, "`dotnet test`", "billing/README.md", 5),
            read_at(
                PRODUCES_COLUMN, "billing-admin@v1", "billing/api/admin.openapi.yaml", 2
            ),
            read_at(PRODUCES_COLUMN, "billing-api@v1", "billing/openapi.yaml", 3),
        ),
    )
    indexes = (hand_index("orders", (API_V2,)), billing_index)
    recorded = {
        "orders": {PRODUCES_COLUMN: ("orders-api@v1",)},
        "ghost": {LANGUAGE_COLUMN: ("Go",), RULES_COLUMN: ("ghost/AGENTS.md",)},
    }
    merge = service_index.merge(
        _block_with([orders, billing, copy, ghost]),
        indexes,
        recorded=recorded,
        fill_only=(),
    )
    assert [row.text for row in merge.rows][2:] == [copy, ghost]
    assert merge.rows[1].cells[TEST_COLUMN] == "`dotnet test`"
    assert merge.without_folder == ("ghost",)
    assert report_of(merge) == (
        (
            "REWRITE",
            "orders",
            PRODUCES_COLUMN,
            "orders-api@v1",
            "orders-api@v2",
            "orders/openapi.yaml:2",
        ),
        ("ADDED", "billing", "billing-admin@v1", "billing/api/admin.openapi.yaml:2"),
        ("KEPT", "billing", LANGUAGE_COLUMN, "Go", "C#", "billing/billing.csproj"),
    )
    assert kit_of(merge) == {
        "orders": {PRODUCES_COLUMN: ("orders-api@v2",)},
        "billing": {
            RULES_COLUMN: ("billing/AGENTS.md",),
            TEST_COLUMN: ("`dotnet test`",),
            PRODUCES_COLUMN: ("billing-api@v1", "billing-admin@v1"),
        },
    }
    alone = service_index.merge(
        _block_with([billing]), (billing_index,), recorded={}, fill_only=()
    )
    assert alone.rows[0] == merge.rows[1]
    assert kit_of(alone) == {"billing": kit_of(merge)["billing"]}
    assert report_of(alone) == report_of(merge)[1:]


IRREGULAR_ROW = (
    "|orders|team-orders|  Python |orders/AGENTS.md| make test "
    "|orders-api@v1 ,orders-events@v1|-|"
)
EQUAL_READS = (
    PYTHON_READ,
    read_at(RULES_COLUMN, "orders/AGENTS.md", "orders/AGENTS.md", None),
    MAKEFILE_READ,
    API_V1,
)
OTHER_READS = (
    read_at(LANGUAGE_COLUMN, "Go", "orders/go.mod", None),
    read_at(RULES_COLUMN, "orders/docs/AGENTS.md", "orders/docs/AGENTS.md", None),
    read_at(TEST_COLUMN, "`tox`", "orders/tox.ini", 1),
    API_V2,
)
ALL_RECORDED: Mapping[str, tuple[str, ...]] = {
    LANGUAGE_COLUMN: ("Python",),
    RULES_COLUMN: ("orders/AGENTS.md",),
    TEST_COLUMN: (MAKE_TEST,),
    PRODUCES_COLUMN: ("orders-api@v1",),
}


@pytest.mark.parametrize(
    ("recorded", "read", "listed", "fill_only"),
    [
        pytest.param(None, EQUAL_READS, (), False, id="no-block-every-cell-adopted"),
        pytest.param(
            ALL_RECORDED, EQUAL_READS, (), False, id="every-kit-value-read-again"
        ),
        pytest.param(ALL_RECORDED, OTHER_READS, (), True, id="fill-only-rules-4-and-a"),
        pytest.param(
            {}, OTHER_READS, (), False, id="team-values-rule-5-and-c-kept-out"
        ),
        pytest.param(ALL_RECORDED, (), (), True, id="fill-only-rule-8"),
        pytest.param(
            {
                TEST_COLUMN: (MAKE_TEST,),
                PRODUCES_COLUMN: ("orders-api@v1",),
            },
            (),
            (
                UNWRITABLE_COMMAND,
                service_index.Listed(
                    Path("orders/openapi.yaml"),
                    2,
                    "name orders-api, version 2.0.0",
                    PRODUCES_COLUMN,
                    "orders-api",
                ),
            ),
            False,
            id="listed-rule-6-and-a",
        ),
        pytest.param(
            {PRODUCES_COLUMN: ("orders-gone@v1",)}, (), (), False, id="rule-9-and-d"
        ),
    ],
)
def test_a_row_no_rule_changes_keeps_its_bytes(
    recorded: Mapping[str, tuple[str, ...]] | None,
    read: tuple[service_index.Found, ...],
    listed: tuple[service_index.Listed, ...],
    fill_only: bool,
) -> None:
    """team-map-provenance#AC-05 and team-map-provenance#NFR-05 at the function level: a row
    whose cells no rule changes keeps the bytes the team wrote, its spacing and a test command
    without backticks included, under each rule that changes nothing: adoption (rule 2, (b)),
    a kit value read again, fill-only (rules 4 and 8, (a)), a team value against its source
    (rule 5, (c) kept out), a listing (rule 6, (a) by its declared name), and rule 9 with (d).
    The merge then records no rewrite, removal or append."""
    merge = service_index.merge(
        _block_with([IRREGULAR_ROW]),
        (hand_index("orders", read, listed),),
        recorded={} if recorded is None else {"orders": recorded},
        fill_only={"orders"} if fill_only else (),
    )
    (row,) = merge.rows
    assert row.text == IRREGULAR_ROW
    assert (merge.rewrites, merge.removals, merge.appends) == ((), (), ())


def test_the_kit_values_are_the_values_left_in_each_cell_in_its_order() -> None:
    """team-map-provenance#NFR-09: the kit's values the merge returns are taken after the rules,
    exactly the values recorded or adopted that the cell still holds, in the cell's order and
    not the record's, each once: a recorded interface no longer in the cell is gone, a value
    rewritten is recorded as read, and the team's interface is not the kit's."""
    line = kit_line(
        "orders",
        {
            **ORDERS_CELLS,
            PRODUCES_COLUMN: "orders-events@v1, orders-api@v1, orders-admin@v1",
        },
        "team-orders",
    )
    merge = service_index.merge(
        _block_with([line]),
        (
            hand_index(
                "orders",
                (
                    read_at(LANGUAGE_COLUMN, "Go", "orders/go.mod", None),
                    ADMIN_V1,
                    API_V1,
                ),
                (UNWRITABLE_COMMAND,),
            ),
        ),
        recorded={
            "orders": {
                LANGUAGE_COLUMN: ("Python",),
                TEST_COLUMN: (UV_PYTEST,),
                PRODUCES_COLUMN: ("orders-admin@v1", "orders-gone@v1", "orders-api@v1"),
            }
        },
        fill_only=(),
    )
    assert kit_of(merge) == {
        "orders": {
            LANGUAGE_COLUMN: ("Go",),
            TEST_COLUMN: (UV_PYTEST,),
            PRODUCES_COLUMN: ("orders-api@v1", "orders-admin@v1"),
        }
    }


def test_a_merge_built_from_its_first_three_fields_records_nothing() -> None:
    """team-map-provenance#B2: the fields the change adds to `Merge` come after the existing
    ones, each with a default, so a construction that names the first three keeps working and
    holds no rewrite, removal, append or kit value."""
    merge = service_index.Merge((), (), ())
    assert (merge.rewrites, merge.removals, merge.appends) == ((), (), ())
    assert dict(merge.kit_values) == {}


def test_the_merge_without_the_new_arguments_is_fill_only_for_every_service() -> None:
    """team-map-provenance#B2: a call that passes neither new argument is fill-only for every
    service and starts from no recorded value, so it rewrites, removes and appends nothing and
    gives today's one `kept as` line for the cell; the fill-only default holds when the
    recorded values alone are passed. The control: the same inputs with no service fill-only
    append the new interface and remove the recorded Test command."""
    rows = _block_with([kit_line("orders", ORDERS_CELLS, "team-orders")])
    indexes = (hand_index("orders", (ADMIN_V1, API_V1)),)
    recorded = {
        "orders": {TEST_COLUMN: (UV_PYTEST,), PRODUCES_COLUMN: ("orders-api@v1",)}
    }
    line = (
        "KEPT",
        "orders",
        PRODUCES_COLUMN,
        "orders-api@v1",
        "orders-admin@v1, orders-api@v1",
        "orders/api/admin.openapi.yaml:2",
    )
    for merge in (
        service_index.merge(rows, indexes),
        service_index.merge(rows, indexes, recorded=recorded),
    ):
        assert [row.text for row in merge.rows] == [row.text for row in rows]
        assert report_of(merge) == (line,)
    ordinary = service_index.merge(rows, indexes, recorded=recorded, fill_only=())
    assert ordinary.rows[0].cells[PRODUCES_COLUMN] == "orders-api@v1, orders-admin@v1"
    assert ordinary.rows[0].cells[TEST_COLUMN] == "-"


def test_the_merge_called_as_today_gives_todays_rows_and_differences() -> None:
    """team-map-provenance#B2: a call that passes neither new argument keeps today's result: an
    empty cell is filled with every value read, a filled cell is kept with today's one `kept
    as` line, a row whose folder is gone and a repeated Service's later copy keep their bytes,
    and a repository the table does not name gets a row with every value read. It reads only
    what `Merge` held before the change, so it passes on the tree before it by design."""
    orders = kit_line(
        "orders",
        {**ORDERS_CELLS, LANGUAGE_COLUMN: "-", PRODUCES_COLUMN: "orders-api@v1"},
        "team-orders",
    )
    copy = "| orders | - | Go | - | - | - | - |"
    ghost = "| ghost | - | Go | ghost/AGENTS.md | - | - | - |"
    merge = service_index.merge(
        _block_with([orders, copy, ghost]),
        (
            hand_index("orders", (PYTHON_READ, MAKEFILE_READ, ADMIN_V1, API_V2)),
            hand_index(
                "zeta",
                (read_at(PRODUCES_COLUMN, "zeta-api@v1", "zeta/openapi.yaml", 2),),
            ),
        ),
    )
    assert [row.text for row in merge.rows] == [
        "| orders | team-orders | Python | orders/AGENTS.md | `uv run pytest` "
        "| orders-api@v1 | - |",
        copy,
        ghost,
        "| zeta | - | - | - | - | zeta-api@v1 | - |",
    ]
    assert [
        (item.service, item.column, item.kept, item.read, where(item.at))
        for item in merge.differences
    ] == [
        ("orders", TEST_COLUMN, UV_PYTEST, MAKE_TEST, "orders/Makefile:3"),
        (
            "orders",
            PRODUCES_COLUMN,
            "orders-api@v1",
            "orders-admin@v1, orders-api@v2",
            "orders/api/admin.openapi.yaml:2",
        ),
    ]
    assert merge.without_folder == ("ghost",)


# --- team-map-provenance: choices of the merge a neighbour could take unnoticed ---------------
# Each case pins one choice of the merge that the cases above leave open: the comparison by
# `_same` against exact text, a value recorded once, a value removed once, a blank cell left
# blank, the first file an interface is read from, the order of the lines, and a declared name
# compared trimmed.

API_V2_COPY = read_at(PRODUCES_COLUMN, "orders-api@v2", "orders/z/copy.openapi.yaml", 2)
ADMIN_V1_COPY = read_at(
    PRODUCES_COLUMN, "orders-admin@v1", "orders/z/admin.openapi.yaml", 2
)
TWICE_IN_THE_CELL = "orders-api@v1, orders-events@v1, orders-api@v1"


def _owned_through_same(
    column: str, cell: str, kit: str, found: service_index.Found
) -> dict[str, Owned]:
    """Rules 3, 7, 4 and 8 of The merge for a `cell` that equals its record `kit` only as
    `_same` compares them: `found` gives another value."""
    at = where(found)
    return {
        "3": Owned(
            column,
            cell,
            (kit,),
            (found,),
            found.value,
            (("REWRITE", "orders", column, cell, found.value, at),),
            (found.value,),
        ),
        "7": Owned(
            column, cell, (kit,), (), "-", (("REMOVED", "orders", column, cell),), ()
        ),
        "4": Owned(
            column,
            cell,
            (kit,),
            (found,),
            cell,
            (("KEPT", "orders", column, cell, found.value, at),),
            (kit,),
            fill_only=True,
        ),
        "8": Owned(column, cell, (kit,), (), cell, (), (kit,), fill_only=True),
    }


UNTICKED_RULES = [
    pytest.param(example, id=f"rule-{rule}")
    for rule, example in _owned_through_same(
        TEST_COLUMN, "uv run pytest", UV_PYTEST, MAKEFILE_READ
    ).items()
]
PADDED_RULES = [
    pytest.param(example, id=f"rule-{rule}")
    for rule, example in _owned_through_same(
        LANGUAGE_COLUMN,
        " Python ",
        "Python",
        read_at(LANGUAGE_COLUMN, "Go", "orders/go.mod", None),
    ).items()
]


@pytest.mark.parametrize("example", UNTICKED_RULES)
def test_a_test_command_typed_without_backticks_is_the_kits_by_its_record(
    example: Owned,
) -> None:
    """A Test command cell the team typed without backticks, as team-map-provenance#AC-01 row 3
    leaves it when the source gave the command, whose record holds the backticked value: the
    cell is the kit's, because `_same` compares it with its record. Rewritten when the source
    gives another command (rule 3), removed when nothing is read and nothing listed (rule 7);
    under fill-only kept with today's line (rule 4) or without one (rule 8), the record kept."""
    assert_owned(example)


def assert_owned_padded(example: Owned) -> None:
    """`assert_owned` for a Language cell held with spaces around it. The table reader trims
    every cell, so the row is read from its line with the cell trimmed and then given the cell
    as `example.cell` holds it."""
    assert example.column == LANGUAGE_COLUMN
    line = kit_line(
        "orders",
        {**ORDERS_CELLS, LANGUAGE_COLUMN: example.cell.strip()},
        "team-orders",
    )
    (read,) = _block_with([line])
    merge = service_index.merge(
        (dataclasses.replace(read, language=example.cell),),
        (hand_index("orders", example.read, example.listed),),
        recorded={"orders": {LANGUAGE_COLUMN: example.recorded or ()}},
        fill_only={"orders"} if example.fill_only else set[str](),
    )
    (row,) = merge.rows
    assert {column: row.cells[column] for column in KIT_CELL_COLUMNS} == {
        **ORDERS_CELLS,
        LANGUAGE_COLUMN: example.after,
    }
    assert report_of(merge) == example.report
    assert kit_of(merge) == {
        "orders": {LANGUAGE_COLUMN: example.kit} if example.kit else {}
    }
    if example.after == example.cell:
        assert row.text == line


@pytest.mark.parametrize("example", PADDED_RULES)
def test_a_language_cell_with_spaces_around_it_is_the_kits_by_its_record(
    example: Owned,
) -> None:
    """A Language cell held with spaces around it whose record is trimmed is the kit's,
    because `_same` compares the two trimmed: rewritten when the source gives another
    language (rule 3), removed when nothing is read and nothing listed (rule 7); under
    fill-only kept with today's line (rule 4) or without one (rule 8), the record kept."""
    assert_owned_padded(example)


@pytest.mark.parametrize(
    "example",
    [
        pytest.param(
            Owned(
                PRODUCES_COLUMN,
                TWICE_IN_THE_CELL,
                ("orders-api@v1",),
                (API_V1,),
                TWICE_IN_THE_CELL,
                (),
                ("orders-api@v1",),
            ),
            id="ordinary",
        ),
        pytest.param(
            Owned(
                PRODUCES_COLUMN,
                TWICE_IN_THE_CELL,
                ("orders-api@v1",),
                (API_V1,),
                TWICE_IN_THE_CELL,
                (
                    (
                        "KEPT",
                        "orders",
                        PRODUCES_COLUMN,
                        TWICE_IN_THE_CELL,
                        "orders-api@v1",
                        "orders/openapi.yaml:2",
                    ),
                ),
                ("orders-api@v1",),
                fill_only=True,
            ),
            id="fill-only",
        ),
    ],
)
def test_a_kit_interface_the_cell_holds_twice_is_recorded_once(example: Owned) -> None:
    """team-map-provenance#NFR-09: a recorded interface that is read and stands twice in the
    cell is kept, and the kit's values hold it once, in the cell's order, in an ordinary write
    and under fill-only alike."""
    assert_owned(example)


@pytest.mark.parametrize(
    "example",
    [
        pytest.param(
            Owned(
                PRODUCES_COLUMN,
                "orders-api@v1, orders-api@v1",
                ("orders-api@v1",),
                (),
                "-",
                (("REMOVED", "orders", PRODUCES_COLUMN, "orders-api@v1"),),
                (),
            ),
            id="nothing-read",
        ),
        pytest.param(
            Owned(
                PRODUCES_COLUMN,
                "orders-api@v1, orders-api@v1",
                ("orders-api@v1",),
                (API_V2,),
                "orders-api@v2",
                (
                    ("REMOVED", "orders", PRODUCES_COLUMN, "orders-api@v1"),
                    ("ADDED", "orders", "orders-api@v2", "orders/openapi.yaml:2"),
                ),
                ("orders-api@v2",),
            ),
            id="another-version-read",
        ),
    ],
)
def test_a_kit_interface_removed_twice_from_one_cell_is_one_removal(
    example: Owned,
) -> None:
    """team-map-provenance#C-37 and team-map-provenance#NFR-10: a recorded interface that stands
    twice in the cell is removed, not rewritten, and the removal is one record, so the report
    lists it once; an interface read under its name is appended after it."""
    assert_owned(example)


def test_blank_single_value_cells_with_nothing_read_keep_the_rows_bytes() -> None:
    """team-map-provenance#AC-05 and team-map-provenance#B2: a row whose Language, Rules file
    and Test command cells are blank, which the table reader keeps as blank text, and for
    which nothing is read keeps its line byte for byte and its cells blank, called with no
    record and no fill-only service and called as today."""
    line = "| orders | team-orders |  |  |  | orders-api@v1 | - |"
    rows = _block_with([line])
    indexes = (hand_index("orders"),)
    for merge in (
        service_index.merge(rows, indexes, recorded={}, fill_only=set[str]()),
        service_index.merge(rows, indexes),
    ):
        (row,) = merge.rows
        assert row.text == line
        assert [row.cells[column] for column in KIT_CELL_COLUMNS] == [
            "",
            "",
            "",
            "orders-api@v1",
        ]
        assert report_of(merge) == ()


@pytest.mark.parametrize(
    "example",
    [
        pytest.param(
            Owned(
                PRODUCES_COLUMN,
                "orders-api@v1, orders-events@v1",
                ("orders-api@v1",),
                (API_V2, API_V2_COPY),
                "orders-api@v2, orders-events@v1",
                (
                    (
                        "REWRITE",
                        "orders",
                        PRODUCES_COLUMN,
                        "orders-api@v1",
                        "orders-api@v2",
                        "orders/openapi.yaml:2",
                    ),
                ),
                ("orders-api@v2",),
            ),
            id="rewritten",
        ),
        pytest.param(
            Owned(
                PRODUCES_COLUMN,
                "orders-api@v1",
                ("orders-api@v1",),
                (ADMIN_V1, API_V1, ADMIN_V1_COPY),
                "orders-api@v1, orders-admin@v1",
                (
                    (
                        "ADDED",
                        "orders",
                        "orders-admin@v1",
                        "orders/api/admin.openapi.yaml:2",
                    ),
                ),
                ("orders-api@v1", "orders-admin@v1"),
            ),
            id="appended",
        ),
    ],
)
def test_an_interface_read_from_two_files_is_one_value_read_at_the_first(
    example: Owned,
) -> None:
    """team-map-provenance#AC-02 rows 1 and 5 for an interface two files declare: it is one
    read value, so a kit interface of its name is rewritten in its place, and a new one is
    appended once; the record names the first file read."""
    assert_owned(example)


def test_the_kept_as_lines_come_in_the_order_of_the_rows_and_their_cells() -> None:
    """team-map-provenance#NFR-10: the lines for the team's values a source contradicts come in
    the table's row order and, within a row, in its cells' order: orders' Language, then the
    read interface orders' team interface of its name keeps out, then billing's Language."""
    orders = kit_line(
        "orders",
        {**ORDERS_CELLS, LANGUAGE_COLUMN: "Rust", PRODUCES_COLUMN: "orders-api@v1.1"},
        "team-orders",
    )
    billing = kit_line(
        "billing",
        {
            LANGUAGE_COLUMN: "Go",
            RULES_COLUMN: "billing/AGENTS.md",
            TEST_COLUMN: MAKE_TEST,
            PRODUCES_COLUMN: "-",
        },
        "team-billing",
    )
    merge = service_index.merge(
        _block_with([orders, billing]),
        (
            hand_index(
                "billing",
                (read_at(LANGUAGE_COLUMN, "Python", "billing/pyproject.toml", None),),
            ),
            hand_index("orders", (PYTHON_READ, API_V2)),
        ),
        recorded={},
        fill_only=set[str](),
    )
    assert report_of(merge) == (
        ("KEPT", "orders", LANGUAGE_COLUMN, "Rust", "Python", "orders/pyproject.toml"),
        (
            "KEPT",
            "orders",
            PRODUCES_COLUMN,
            "orders-api@v1.1",
            "orders-api@v2",
            "orders/openapi.yaml:2",
        ),
        (
            "KEPT",
            "billing",
            LANGUAGE_COLUMN,
            "Go",
            "Python",
            "billing/pyproject.toml",
        ),
    )


def test_a_kit_interface_is_kept_for_a_declared_name_with_spaces_around_it(
    tmp_path: Path,
) -> None:
    """team-map-provenance#AC-02 row 8 with the name read as written: an OpenAPI title quoted
    with a space after it is listed under that name, and the name is compared trimmed, so the
    kit's interface of the name is kept and stays recorded."""
    index = one_repository(
        tmp_path, {"openapi.yaml": _openapi('"orders-api "', "v1")}, "orders"
    )
    assert [(item.column, item.name) for item in index.listed] == [
        (PRODUCES_COLUMN, "orders-api ")
    ]
    assert_owned(
        Owned(
            PRODUCES_COLUMN,
            "orders-api@v1",
            ("orders-api@v1",),
            tuple(index.found),
            "orders-api@v1",
            (),
            ("orders-api@v1",),
            listed=tuple(index.listed),
        )
    )


# --- team-map-provenance: the write records the provenance block -----------------------------
#
# Every run without --in-agents-md reads the map file's provenance block, merges each kit cell by
# whose value it holds, and puts the block, whole, into the map file as its third block, below
# the overview. Each case builds its workspace at test time with a real write
# (`freshness_workspace`: M1 is the four-language copy, W2 its two-service cut) and plants its
# edits after that write.

KIT_CHANGED = "kit values changed"
VALUES_READ = "values read"
LISTED = "listed for the team"
NOT_READ_SECTION = "could not read"
HINT = provenance.REPAIR
ORDERS_AGENTS, ORDERS_OPENAPI = (
    Path("orders", "AGENTS.md"),
    Path("orders", "openapi.yaml"),
)
UV_LINE = "Test command: uv run pytest\n"
ADMIN = Path("orders", "api", "admin.openapi.yaml")


def stop_at(line: int, defect: str) -> str:
    """The line a write and its dry run stop on over a block they cannot read
    (team-map-provenance#VF-06.w), naming the map file's `line` and the `defect`."""
    return (
        f"{MAP_FILE.as_posix()}:{line}: could not measure: the provenance block cannot be "
        f"read: {defect}; {HINT}"
    )


def provenance_lines(ws: Path) -> list[str]:
    """The map file's one provenance block, begin marker to end marker."""
    return block_lines(written(map_of(ws)), workspace.PROVENANCE)


def entry_of(ws: Path, service: str) -> list[str]:
    """The records of `service`'s entry in the map file's provenance block, its `service` line
    first, as the file holds them; [] when the block has no entry for it."""
    body = provenance_lines(ws)[1:-1]
    starts = [at for at, line in enumerate(body) if line == f"service {service}"]
    assert len(starts) <= 1, body
    if not starts:
        return []
    rest = body[starts[0] :]
    ends = [at for at, line in enumerate(rest) if at and not line.strip()]
    return rest[: ends[0] if ends else len(rest)]


def kit_records(ws: Path, service: str, column: str) -> list[str]:
    """The `kit` records of `column` in `service`'s entry, in the block's order."""
    return [line for line in entry_of(ws, service) if line.startswith(f"kit {column} ")]


def cell_of(ws: Path, service: str, column: str) -> str:
    """The text of one cell of `service`'s row in the map file, trimmed."""
    cells = table_row(map_of(ws), service).strip().strip("|").split("|")
    return cells[spec_tables.TEAM_MAP_COLUMNS.index(column)].strip()


def kit_changes(run: Run) -> list[str]:
    """The `kit values changed` section's lines, the section held to its place: once, right after
    the last line of `values read`, its count the number of its lines, and `listed for the team`
    right after them (team-map-provenance#D-23, team-map-provenance#VF-09)."""
    heads = [line for line in run.lines if line.startswith(f"{KIT_CHANGED}: ")]
    assert len(heads) == 1, run.out
    section(run, VALUES_READ, KIT_CHANGED)
    return section(run, KIT_CHANGED, LISTED)


def without_block(ws: Path) -> None:
    """team-map-provenance#P-noblock: the provenance block's lines and the blank line before
    them taken out of the map file, which then ends at the overview, as a kit older than this
    change wrote it."""
    lines = written(map_of(ws)).split("\n")
    begin, end = lines.index(provenance.BEGIN), lines.index(provenance.END)
    assert lines[begin - 1] == "", lines
    write(map_of(ws), "\n".join([*lines[: begin - 1], *lines[end + 1 :]]))
    assert written(map_of(ws)).endswith(f"{OVERVIEW_END}\n")


Plant = Callable[[Path], None]


def s_make(ws: Path) -> None:
    """S-make: orders' sources declare `make test`: the `Test command:` line taken out of its
    `AGENTS.md`, and a `Makefile` with its `test:` target on line 3."""
    edit(ws / ORDERS_AGENTS, UV_LINE, "")
    makefile = (FOUR_LANGUAGE / "shipping" / "Makefile").read_text(encoding="utf-8")
    write(ws / "orders" / "Makefile", makefile)


def p_edit(ws: Path) -> None:
    """team-map-provenance#P-edit of orders' OpenAPI document: its version `v1` made `v2`."""
    edit(ws / ORDERS_OPENAPI, "version: v1", "version: v2")


def admin_added(ws: Path) -> None:
    """`orders/api/admin.openapi.yaml`, title `orders-admin`, version `v1`, `info:` on line 2."""
    write(ws / ADMIN, _openapi("orders-admin", "v1"))


def no_uv_line(ws: Path) -> None:
    edit(ws / ORDERS_AGENTS, UV_LINE, "")


def cell_set(column: str, value: str, service: str = "orders") -> Plant:
    """A plant that writes `value` into one cell of the map file by hand."""
    return lambda ws: set_cell(map_of(ws), service, column, value)


def uv_line_as(text: str) -> Plant:
    """A plant that rewrites orders' `Test command:` line to `text`."""
    return lambda ws: edit(ws / ORDERS_AGENTS, UV_LINE, f"{text}\n")


def planted(*plants: Plant) -> Plant:
    def plant(ws: Path) -> None:
        for one in plants:
            one(ws)

    return plant


def unreadable_readme(ws: Path) -> None:
    """team-map-provenance#AC-01 row 8's source: orders' command moved to a root `README.md`
    that is not UTF-8 (its line 4 holds the byte 0xFF), so nothing is read for the cell and the
    file cannot be read."""
    no_uv_line(ws)
    write(
        ws / "orders" / "README.md", b"# orders\n\nTest command: uv run pytest\n\xff\n"
    )


@dataclass(frozen=True)
class Example:
    """One Examples row through `service-index --write`: the plant after the first write, and
    what the next write gives orders' `column`. Asserted exactly: the exit code, the cell, the
    `kit values changed` lines, every line from `values read` on that starts with orders and the
    column (`changed`, then `kept`), the entry's `kit` records of the column and the `could not
    read` section. Asserted held: `read` in `values read`, `listed` in `listed for the team`,
    `stamp` in orders' entry. `absent`: texts no line from `values read` on holds. `before` is a
    plant made before the first write."""

    column: str
    plant: Plant
    cell: str
    changed: tuple[str, ...] = ()
    kept: tuple[str, ...] = ()
    records: tuple[str, ...] = ()
    code: int = 0
    read: tuple[str, ...] = ()
    listed: tuple[str, ...] = ()
    unread: tuple[str, ...] = ()
    stamp: tuple[str, ...] = ()
    absent: tuple[str, ...] = ()
    before: Plant | None = None


UV, MAKE = "`uv run pytest`", "`make test`"
API1, API2 = "orders-api@v1", "orders-api@v2"
GONE = "removed: no source declares it"


def no_python(ws: Path) -> None:
    """team-map-provenance#TC-37's first state, made before the first write: orders keeps no
    Language source."""
    (ws / "orders" / "pyproject.toml").unlink()
    shutil.rmtree(ws / "orders" / "clients")


def python_back(ws: Path) -> None:
    shutil.copy2(FOUR_LANGUAGE / "orders" / "pyproject.toml", ws / "orders")


def go_mod(ws: Path) -> None:
    write(ws / "orders" / "go.mod", "module example.com/orders\n\ngo 1.22\n")


def removed(path: Path) -> Plant:
    return lambda ws: (ws / path).unlink()


def replaced_in(path: Path, old: str, new: str) -> Plant:
    return lambda ws: edit(ws / path, old, new)


CLI_AC_01: dict[str, Example] = {
    "AC-01-row-1": Example(
        TEST_COLUMN,
        s_make,
        MAKE,
        changed=(
            f"orders: Test command {UV} -> {MAKE}; orders/Makefile:3 reads {MAKE}",
        ),
        records=(f"kit Test command {MAKE}",),
    ),
    "AC-01-row-2": Example(
        TEST_COLUMN,
        planted(cell_set(TEST_COLUMN, "`uv run pytest -x`"), s_make),
        "`uv run pytest -x`",
        kept=(
            "orders: Test command kept as `uv run pytest -x`; orders/Makefile:3 reads "
            f"{MAKE}",
        ),
    ),
    "AC-01-row-3a": Example(
        TEST_COLUMN,
        planted(cell_set(TEST_COLUMN, MAKE), s_make),
        MAKE,
        records=(f"kit Test command {MAKE}",),
    ),
    "AC-01-row-3b": Example(
        TEST_COLUMN,
        planted(cell_set(TEST_COLUMN, "make test"), s_make),
        "make test",
        records=(f"kit Test command {MAKE}",),
    ),
    "AC-01-row-4": Example(
        LANGUAGE_COLUMN,
        python_back,
        "Python",
        records=("kit Language Python",),
        read=("orders/pyproject.toml: Language Python",),
        before=no_python,
    ),
    "AC-01-row-5": Example(
        RULES_COLUMN,
        planted(),
        "orders/AGENTS.md",
        records=("kit Rules file orders/AGENTS.md",),
        read=("orders/AGENTS.md: Rules file orders/AGENTS.md",),
    ),
    "AC-01-row-6": Example(
        TEST_COLUMN,
        no_uv_line,
        "-",
        changed=(f"orders: Test command {UV} {GONE}",),
        listed=("orders: fill Test command (owner -)",),
    ),
    "AC-01-row-7a": Example(
        TEST_COLUMN,
        uv_line_as("Test command: pytest -q | tee out.log"),
        UV,
        records=(f"kit Test command {UV}",),
        listed=(
            "orders/AGENTS.md:6: Test command pytest -q | tee out.log, not written: a | or a "
            "backtick would break the table cell",
        ),
    ),
    "AC-01-row-7b": Example(
        TEST_COLUMN,
        uv_line_as(f"Test command: uv run pytest {chr(0x2013)}x"),
        UV,
        records=(f"kit Test command {UV}",),
        listed=(
            "orders/AGENTS.md:6: Test command uv run pytest ?x, not written: it holds a "
            "character outside ASCII",
        ),
    ),
    "AC-01-row-7c": Example(
        TEST_COLUMN,
        uv_line_as(f"Test command: uv run pytest{chr(7)}"),
        UV,
        records=(f"kit Test command {UV}",),
        listed=("orders/AGENTS.md:6: unprintable value",),
    ),
    "AC-01-row-7d": Example(
        TEST_COLUMN,
        planted(
            no_uv_line,
            lambda ws: write(
                ws / "orders" / "package.json", '{"scripts": {"test": "jest"}}\n'
            ),
        ),
        UV,
        records=(f"kit Test command {UV}",),
        listed=(
            "orders/package.json:1: scripts.test is declared, but no lock file names the "
            "package manager that runs it",
        ),
    ),
    # team-map-provenance#TC-41's plant, an unclosed code block in orders/AGENTS.md, stops the
    # run at the team-map search, which reads every child's AGENTS.md; a README.md that is not
    # UTF-8 is a source of the cell the search never reads.
    "AC-01-row-8": Example(
        TEST_COLUMN,
        unreadable_readme,
        UV,
        code=2,
        records=(f"kit Test command {UV}",),
        unread=("orders/README.md:4: could not measure: the file is not UTF-8 text",),
        stamp=("file README.md", "unread README.md"),
    ),
    "AC-01-rule-9": Example(
        TEST_COLUMN, planted(cell_set(TEST_COLUMN, "`tox`"), no_uv_line), "`tox`"
    ),
    "AC-01-column-language": Example(
        LANGUAGE_COLUMN,
        planted(no_python, go_mod),
        "Go",
        changed=("orders: Language Python -> Go; orders/go.mod reads Go",),
        records=("kit Language Go",),
    ),
    "AC-01-column-rules": Example(
        RULES_COLUMN,
        removed(ORDERS_AGENTS),
        "-",
        changed=(
            f"orders: Rules file orders/AGENTS.md {GONE}",
            f"orders: Test command {UV} {GONE}",
        ),
        listed=(
            "orders: fill Rules file (owner -)",
            "orders: fill Test command (owner -)",
        ),
    ),
}
API_REWRITE = f"orders: Produces {API1} -> {API2}; orders/openapi.yaml:2 reads {API2}"
API_KEPT_V2 = (
    "orders: Produces kept as {cell}; orders/openapi.yaml:2 reads orders-api@v2"
)
ADMIN_ADDED = (
    "orders: Produces orders-admin@v1 added; orders/api/admin.openapi.yaml:2 reads it"
)
ORDERS_EVENTS = "orders-events@v1"
CLI_AC_02: dict[str, Example] = {
    "AC-02-row-1": Example(
        PRODUCES_COLUMN,
        p_edit,
        API2,
        changed=(API_REWRITE,),
        records=(f"kit Produces {API2}",),
    ),
    "AC-02-row-2a": Example(
        PRODUCES_COLUMN,
        planted(cell_set(PRODUCES_COLUMN, f"{API1}, {ORDERS_EVENTS}"), p_edit),
        f"{API2}, {ORDERS_EVENTS}",
        changed=(API_REWRITE,),
        records=(f"kit Produces {API2}",),
        absent=("orders-events",),
    ),
    "AC-02-row-2b": Example(
        PRODUCES_COLUMN,
        planted(cell_set(PRODUCES_COLUMN, f"{ORDERS_EVENTS}, {API1}"), p_edit),
        f"{ORDERS_EVENTS}, {API2}",
        changed=(API_REWRITE,),
        records=(f"kit Produces {API2}",),
        absent=("orders-events",),
    ),
    "AC-02-row-3a": Example(
        PRODUCES_COLUMN,
        planted(p_edit, cell_set(PRODUCES_COLUMN, "orders-api@v1.1")),
        "orders-api@v1.1",
        kept=(API_KEPT_V2.format(cell="orders-api@v1.1"),),
    ),
    "AC-02-row-3b": Example(
        PRODUCES_COLUMN,
        planted(
            p_edit,
            admin_added,
            cell_set(PRODUCES_COLUMN, "orders-api@v1.1, orders-admin@v0"),
        ),
        "orders-api@v1.1, orders-admin@v0",
        kept=(
            "orders: Produces kept as orders-api@v1.1, orders-admin@v0; "
            "orders/api/admin.openapi.yaml:2 reads orders-admin@v1",
            API_KEPT_V2.format(cell="orders-api@v1.1, orders-admin@v0"),
        ),
    ),
    "AC-02-row-4": Example(
        PRODUCES_COLUMN,
        planted(p_edit, cell_set(PRODUCES_COLUMN, API2)),
        API2,
        records=(f"kit Produces {API2}",),
        read=(f"orders/openapi.yaml:2: Produces {API2}",),
    ),
    "AC-02-row-5": Example(
        PRODUCES_COLUMN,
        admin_added,
        f"{API1}, orders-admin@v1",
        changed=(ADMIN_ADDED,),
        records=(f"kit Produces {API1}", "kit Produces orders-admin@v1"),
    ),
    "AC-02-row-5-read-order": Example(
        PRODUCES_COLUMN,
        planted(
            lambda ws: write(
                ws / "orders/api/a.openapi.yaml", _openapi("orders-zeta", "v1")
            ),
            lambda ws: write(
                ws / "orders/api/b.openapi.yaml", _openapi("orders-alpha", "v1")
            ),
        ),
        f"{API1}, orders-zeta@v1, orders-alpha@v1",
        changed=(
            "orders: Produces orders-zeta@v1 added; orders/api/a.openapi.yaml:2 reads it",
            "orders: Produces orders-alpha@v1 added; orders/api/b.openapi.yaml:2 reads it",
        ),
        records=(
            f"kit Produces {API1}",
            "kit Produces orders-zeta@v1",
            "kit Produces orders-alpha@v1",
        ),
    ),
    "AC-02-row-6": Example(
        PRODUCES_COLUMN,
        removed(ADMIN),
        API1,
        changed=(f"orders: Produces orders-admin@v1 {GONE}",),
        records=(f"kit Produces {API1}",),
        absent=("orders: fill Produces",),
        before=admin_added,
    ),
    "AC-02-row-7": Example(
        PRODUCES_COLUMN,
        cell_set(PRODUCES_COLUMN, ORDERS_EVENTS),
        f"{ORDERS_EVENTS}, {API1}",
        changed=(
            "orders: Produces orders-api@v1 added; orders/openapi.yaml:2 reads it",
        ),
        records=(f"kit Produces {API1}",),
    ),
    "AC-02-row-8": Example(
        PRODUCES_COLUMN,
        replaced_in(ORDERS_OPENAPI, "version: v1", "version: 2.0.0"),
        API1,
        records=(f"kit Produces {API1}",),
        listed=("orders/openapi.yaml:2: name orders-api, version 2.0.0",),
    ),
    "AC-02-row-8-other-name": Example(
        PRODUCES_COLUMN,
        planted(
            replaced_in(ORDERS_OPENAPI, "version: v1", "version: 2.0.0"),
            replaced_in(ORDERS_OPENAPI, "title: orders-api", "title: orders-public"),
        ),
        "-",
        changed=(f"orders: Produces {API1} {GONE}",),
        listed=(
            "orders: fill Produces (owner -)",
            "orders/openapi.yaml:2: name orders-public, version 2.0.0",
        ),
    ),
    "AC-02-name-read-twice": Example(
        PRODUCES_COLUMN,
        planted(
            p_edit,
            lambda ws: write(
                ws / "orders/api/v3.openapi.yaml", _openapi("orders-api", "v3")
            ),
        ),
        "orders-api@v3, orders-api@v2",
        changed=(
            f"orders: Produces {API1} {GONE}",
            "orders: Produces orders-api@v3 added; orders/api/v3.openapi.yaml:2 reads it",
            "orders: Produces orders-api@v2 added; orders/openapi.yaml:2 reads it",
        ),
        records=("kit Produces orders-api@v3", f"kit Produces {API2}"),
    ),
    "AC-02-name-twice-in-the-cell": Example(
        PRODUCES_COLUMN,
        planted(cell_set(PRODUCES_COLUMN, f"{API1}, orders-api@v1.1"), p_edit),
        "orders-api@v1.1",
        changed=(f"orders: Produces {API1} {GONE}",),
        kept=(API_KEPT_V2.format(cell="orders-api@v1.1"),),
    ),
}
CLI_AC_04: dict[str, Example] = {
    "AC-04-row-1": Example(
        PRODUCES_COLUMN,
        without_block,
        API1,
        records=(f"kit Produces {API1}",),
        read=(f"orders/openapi.yaml:2: Produces {API1}",),
    ),
    "AC-04-row-2": Example(
        PRODUCES_COLUMN,
        planted(without_block, p_edit),
        API1,
        kept=(API_KEPT_V2.format(cell=API1),),
    ),
    "AC-04-row-3": Example(
        PRODUCES_COLUMN,
        planted(
            without_block,
            cell_set(PRODUCES_COLUMN, f"{API1}, {ORDERS_EVENTS}"),
            admin_added,
        ),
        f"{API1}, {ORDERS_EVENTS}, orders-admin@v1",
        changed=(ADMIN_ADDED,),
        records=(f"kit Produces {API1}", "kit Produces orders-admin@v1"),
        absent=("orders-events",),
    ),
    "AC-04-row-4": Example(
        LANGUAGE_COLUMN,
        planted(cell_set(LANGUAGE_COLUMN, "Go"), go_mod),
        "Go",
        records=("kit Language Go",),
        before=no_python,
    ),
    "AC-04-row-5": Example(
        LANGUAGE_COLUMN,
        planted(cell_set(LANGUAGE_COLUMN, "Go"), python_back),
        "Go",
        kept=("orders: Language kept as Go; orders/pyproject.toml reads Python",),
        before=no_python,
    ),
}
EXAMPLES = {
    f"team-map-provenance#{name}": example
    for name, example in {**CLI_AC_01, **CLI_AC_02, **CLI_AC_04}.items()
}


def m1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], before: Plant | None = None
) -> Path:
    """M1, the four-language copy written once; with `before`, that plant made first."""
    if before is None:
        return freshness_workspace(tmp_path, capsys, "four-language")
    ws, _ = fl_with_map_folder(tmp_path)
    before(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    return ws


def from_values_read(run: Run) -> list[str]:
    """The run's lines from the `values read` heading on."""
    head = next(
        at for at, line in enumerate(run.lines) if line.startswith(f"{VALUES_READ}: ")
    )
    return run.lines[head:]


@pytest.mark.parametrize("example", list(EXAMPLES.values()), ids=list(EXAMPLES))
def test_a_write_merges_each_examples_row_and_records_the_kits_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], example: Example
) -> None:
    """team-map-provenance#AC-01, team-map-provenance#AC-02 and team-map-provenance#AC-04
    through `service-index --write`, one Examples row a case (team-map-provenance#TC-33 to
    team-map-provenance#TC-62), with the rules the Examples leave out (rule 9, the columns
    Language and Rules file, a name read twice or held twice). M1 is written once, the row's
    plant made, and the next write gives orders' cell, the `kit values changed` lines, the lines
    that name orders' column, and the entry's `kit` records of the column exactly. The case
    team-map-provenance#AC-01-row-5, M1 with nothing changed, is team-map-provenance#TC-11:
    exit 0, and `kit_changes(run) == []` holds `kit values changed: 0` once, right after the
    last line of `values read`, with `listed for the team` on the next line. The write names
    `--accept orders` (team-project-collaboration design C3): a plant that edits a source of
    orders makes its clone's stamp differ, and only an accepted write applies these rules
    there; one with no such edit merges the same with or without the flag."""
    ws = m1(tmp_path, capsys, example.before)
    example.plant(ws)
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == example.code, run.out
    assert cell_of(ws, "orders", example.column) == example.cell
    assert kit_changes(run) == list(example.changed), run.out
    expected = [*example.changed, *example.kept]
    named = f"orders: {example.column} "
    tail = from_values_read(run)
    assert [line for line in tail if line.startswith(named)] == [
        line for line in expected if line.startswith(named)
    ], run.out
    assert entry_of(ws, "orders")[:1] == ["service orders"]
    assert kit_records(ws, "orders", example.column) == list(example.records)
    read = section(run, VALUES_READ, KIT_CHANGED)
    assert [line for line in example.read if line not in read] == [], read
    listed = section(run, LISTED, NOT_READ_SECTION)
    assert [line for line in example.listed if line not in listed] == [], listed
    assert run_section(run, NOT_READ_SECTION) == list(example.unread), run.out
    stamp = entry_of(ws, "orders")
    assert [record for record in example.stamp if record not in stamp] == [], stamp
    assert [line for line in tail for text in example.absent if text in line] == []


# W2's block as team-map-provenance#TC-05 derives it outside the kit: each record, and for a read
# file the path whose digest the case computes itself.
W2_RECORDS: tuple[tuple[str, str | None], ...] = (
    ("service billing", None),
    ("kit Language C#", None),
    ("kit Rules file billing/AGENTS.md", None),
    ("kit Test command `dotnet test`", None),
    ("kit Produces BillingApi@v1", None),
    ("file AGENTS.md", "billing/AGENTS.md"),
    ("file README.md", "billing/README.md"),
    ("file proto/billing.proto", "billing/proto/billing.proto"),
    ("file src/Billing/Billing.csproj", None),
    ("", None),
    ("service orders", None),
    ("kit Language Python", None),
    ("kit Rules file orders/AGENTS.md", None),
    (f"kit Test command {UV}", None),
    (f"kit Produces {API1}", None),
    ("file AGENTS.md", "orders/AGENTS.md"),
    ("file asyncapi.yaml", None),
    ("file clients/js/package.json", "orders/clients/js/package.json"),
    ("file openapi.yaml", "orders/openapi.yaml"),
    ("file pyproject.toml", None),
    ("file schema.graphql", None),
)
# The parts of W2's four read files that are digested by their parts (team-map-provenance#CH-39),
# written out here from the fixture's text: billing's `AGENTS.md` holds no `Test command:` line
# and no Routes section; its `README.md` gives `dotnet test` and the five lines of its `## Routes`
# section; orders' `AGENTS.md` gives `uv run pytest`; `clients/js/package.json` parses, declares
# no `typescript` and, being no root file, gives no test.
W2_PARTS: dict[str, dict[str, object]] = {
    "billing/AGENTS.md": markdown_parts(),
    "billing/README.md": markdown_parts(
        "dotnet test",
        [
            "",
            "| Method | Path |",
            "|---|---|",
            "| POST | /invoices |",
            "| GET | /invoices/{id} |",
        ],
    ),
    "orders/AGENTS.md": markdown_parts("uv run pytest"),
    "orders/clients/js/package.json": package_parts(),
}


def w2_digest(ws: Path, path: str) -> str:
    """The digest TC-05 derives for W2's read file `path`: of its parts for the four files
    `W2_PARTS` holds, of its bytes with CRLF read as LF for the others."""
    if path in W2_PARTS:
        return parts_digest_of(W2_PARTS[path])
    return digest_of((ws / path).read_bytes())


def test_the_written_block_is_the_block_derived_outside_the_kit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-05 (team-map-provenance#UC-01 step 4): W2's map file holds, from
    the begin marker to the end marker, the block derived from the grammar, its order and the
    fixture's files, each digest computed here: from the file's bytes, CRLF read as LF, for the
    `.proto` file and the OpenAPI document, and from the parts written out in `W2_PARTS` for the
    two `AGENTS.md`, the `README.md` and the `package.json` (team-map-provenance#CH-39); and
    team-map-provenance#TC-88 (team-map-provenance#AC-15): the block's first line is the begin
    marker the module composes, below the overview's end marker, with no digest above it."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    records = [
        text if path is None else f"{text} {w2_digest(ws, path)}"
        for text, path in W2_RECORDS
    ]
    assert provenance_lines(ws) == [provenance.BEGIN, *records, provenance.END]
    lines = written(map_of(ws)).splitlines()
    begins = [
        at
        for at, line in enumerate(lines)
        if line.startswith(f"{provenance.BEGIN[:40]}")
    ]
    assert [lines[at] for at in begins] == [provenance.BEGIN], lines
    assert provenance.BEGIN.endswith(") -->")
    assert begins[0] > lines.index(OVERVIEW_END)
    assert not [line for line in lines[: begins[0]] if "sha256:" in line]


# The four record forms of the block's grammar, written out here (team-map-provenance#TC-147).
RECORD_FORMS = (
    re.compile(r"service [!-~](?:[ -~]*[!-~])?"),
    re.compile(
        r"kit (?:Language|Rules file|Test command|Produces) [!-~](?:[ -~]*[!-~])?"
    ),
    re.compile(r"file [A-Za-z0-9._%-][A-Za-z0-9._/%-]*(?: sha256:[0-9a-f]{16})?"),
    re.compile(r"unread [A-Za-z0-9._%-][A-Za-z0-9._/%-]*"),
)
# M1's source files per service, in the block's order (team-map-provenance#TC-01).
M1_FILES = {
    "orders": (
        "AGENTS.md",
        "asyncapi.yaml",
        "clients/js/package.json",
        "openapi.yaml",
        "pyproject.toml",
        "schema.graphql",
    ),
    "billing": (
        "AGENTS.md",
        "README.md",
        "proto/billing.proto",
        "src/Billing/Billing.csproj",
    ),
    "shipping": (
        "AGENTS.md",
        "Makefile",
        "api/shipping.proto",
        "asyncapi.yaml",
        "go.mod",
    ),
    "portal": (
        "AGENTS.md",
        "openapi.yaml",
        "package-lock.json",
        "package.json",
        "tsconfig.json",
    ),
}


def test_every_line_of_the_block_is_a_record_and_the_stamp_lists_each_source_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-147 (team-map-provenance#NFR-04) and team-map-provenance#TC-01
    (team-map-provenance#UC-01 step 1) on M1: every line between the markers that is not blank
    is one of the four records, paths relative to the service's folder; each entry's `file`
    records are exactly the service's source files, in path order, and none names `CLAUDE.md`
    or a file under `.ai/`."""
    ws = m1(tmp_path, capsys)
    body = [line for line in provenance_lines(ws)[1:-1] if line]
    kinds = {line.split(" ", 1)[0] for line in body}
    assert {"service", "kit", "file"} <= kinds, body
    assert [
        line for line in body if not any(f.fullmatch(line) for f in RECORD_FORMS)
    ] == []
    held = [
        line
        for line in body
        if str(tmp_path) in line or re.search(r"\b[A-Za-z]:", line)
    ]
    assert held == [], held
    for service, files in M1_FILES.items():
        paths = [
            line.split(" ")[1]
            for line in entry_of(ws, service)
            if line.startswith("file ")
        ]
        assert paths == list(files), (service, paths)


def printed_block(run: Run) -> list[str]:
    """The provenance block a dry run printed, begin marker to end marker."""
    begin, end = run.lines.index(provenance.BEGIN), run.lines.index(provenance.END)
    return run.lines[begin : end + 1]


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_the_dry_run_prints_the_block_the_write_writes_and_the_write_prints_no_digest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-provenance#TC-13 and team-map-provenance#TC-14 (team-map-provenance#UC-01 A2,
    team-map-provenance#NFR-04): with no map file yet, the dry run writes nothing and prints the
    team map, the overview, the would-be provenance block and the pointer in that order, the
    block with one blank line before it and one between its end marker and the pointer's begin
    marker, and the map file's would-be size N; the write that follows writes N bytes, and its
    block's lines are the printed ones. The dry run's output holds `sha256:` and the block's
    begin marker, the write's neither. The written block's first line is its begin marker
    (team-map-provenance#AC-15)."""
    ws, tracked = fl_with_map_folder(tmp_path, layout)
    before = snapshot(ws)
    dry = si(capsys, ws, "--tracked-location", str(tracked))
    assert dry.code == 0, dry.out
    assert snapshot(ws) == before
    starts = [
        next(at for at, line in enumerate(dry.lines) if line.startswith(marker))
        for marker in (TEAM_MAP_BEGIN, OVERVIEW_BEGIN, provenance.BEGIN)
    ]
    starts.append(dry.lines.index(service_index.POINTER_BEGIN))
    assert starts == sorted(starts), dry.out
    assert dry.lines[starts[2] - 2 : starts[2]] == [OVERVIEW_END, ""], dry.out
    block_end = dry.lines.index(provenance.END)
    after_block = dry.lines[block_end + 1 : block_end + 3]
    assert after_block == ["", service_index.POINTER_BEGIN], dry.out
    shown_map = (tracked / MAP_FILE).relative_to(ws).as_posix()
    size = size_in(size_line(dry.lines, shown_map))
    assert "sha256:" in dry.out
    wrote = si(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert wrote.code == 0, wrote.out
    assert (tracked / MAP_FILE).stat().st_size == size
    assert provenance_lines(tracked) == printed_block(dry)
    assert provenance_lines(tracked)[0] == provenance.BEGIN
    assert "sha256:" not in wrote.out
    assert workspace.PROVENANCE not in wrote.out


def events_added(ws: Path) -> None:
    """`orders/api/events.openapi.yaml`, title `orders-events`, version `v1`, `info:` on line 3."""
    write(
        ws / "orders/api/events.openapi.yaml",
        f"# events\n{_openapi('orders-events', 'v1')}",
    )


THREE_CHANGES = [
    "kit values changed: 3",
    f"orders: Test command {UV} -> {MAKE}; orders/Makefile:3 reads {MAKE}",
    f"orders: Produces orders-admin@v1 {GONE}",
    "orders: Produces orders-events@v1 added; orders/api/events.openapi.yaml:3 reads it",
]


@pytest.mark.parametrize("flags", [["--write"], []], ids=["write", "dry run"])
def test_a_rewrite_a_removal_and_an_append_are_listed_between_values_read_and_the_listings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: list[str]
) -> None:
    """team-map-provenance#TC-09 and team-map-provenance#TC-10 (team-map-provenance#UC-01 step
    8, team-map-provenance#NFR-10): orders' admin document written once and then deleted, an
    events document added and S-make. The write and the dry run print the four lines of the
    design's printed forms, consecutively, right after the last line of `values read`, with
    `listed for the team` after them; the dry run changes nothing. Both name `--accept
    orders`: the plants change orders' stamp, which only an accepted write follows
    (team-project-collaboration design C3)."""
    ws = m1(tmp_path, capsys, admin_added)
    planted(removed(ADMIN), events_added, s_make)(ws)
    before = snapshot(ws)
    run = si(capsys, ws, *flags, "--accept", "orders")
    assert run.code == 0, run.out
    assert ["kit values changed: 3", *kit_changes(run)] == THREE_CHANGES
    if not flags:
        assert snapshot(ws) == before


@pytest.mark.parametrize("plant", ["version bump", "new interface"])
def test_the_way_back_is_fill_only_and_prints_no_kit_values_changed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#TC-122 (team-map-provenance#UC-02 step 2) and
    team-map-provenance#NFR-10's last clause: on W2, a run with --in-agents-md, its dry run and
    its write, changes no filled cell and prints no `kit values changed` section and no digest.
    A version bump keeps orders' Produces with today's `kept as` line, while billing's cleared
    Test command is filled; a new interface is not appended, its one line the fill-only form.
    Both print, after the overview's end marker, one blank line and then `values read`: no
    block and no blank line of one."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    if plant == "version bump":
        p_edit(ws)
        set_cell(map_of(ws), "billing", TEST_COLUMN, "-")
        kept = API_KEPT_V2.format(cell=API1)
    else:
        admin_added(ws)
        kept = (
            f"orders: Produces kept as {API1}; orders/api/admin.openapi.yaml:2 reads "
            f"orders-admin@v1, {API1}"
        )
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        run = si(capsys, ws, *flags)
        assert run.code == 0, run.out
        assert kept in run.lines, run.out
        assert [line for line in run.lines if line.startswith(f"{KIT_CHANGED}")] == []
        assert [
            line for line in run.lines if " -> " in line or " added; " in line
        ] == []
        assert "sha256:" not in run.out
        assert workspace.PROVENANCE not in run.out
        end = run.lines.index(OVERVIEW_END)
        assert run.lines[end + 1] == "", run.out
        assert run.lines[end + 2].startswith(f"{VALUES_READ}: "), run.out
    rows = rows_of(written(ws / "AGENTS.md"))
    assert rows["orders"].produces == (API1,)
    assert rows["billing"].test_command == "`dotnet test`"


def test_after_the_way_back_agents_md_holds_nothing_of_the_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-124 (team-map-provenance#UC-02 step 3): W2's map file holds a
    written block (the positive precondition); after the way back `AGENTS.md` holds one
    `team-map` block with the table and one overview, and no line of the block."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    held = written(map_of(ws))
    assert workspace.PROVENANCE in held and "sha256:" in held
    assert {line.split(" ")[0] for line in held.splitlines()} >= {"kit", "file"}
    run = si(capsys, ws, "--write", IN_AGENTS_MD)
    assert run.code == 0, run.out
    agents = written(ws / "AGENTS.md")
    assert set(rows_of(agents)) == {"orders", "billing"}
    assert len(block_lines(agents, workspace.OVERVIEW)) > 2
    assert workspace.PROVENANCE not in agents and "sha256:" not in agents
    assert [
        line
        for line in agents.splitlines()
        if line.startswith(("kit ", "file ", "unread "))
    ] == []


BODY_DAMAGE = {
    "conflict marker": ("service orders", "<<<<<<< HEAD"),
    "unknown record": ("service orders", "kit Bogus x"),
    "path leaving the folder": ("service orders", "file ../x"),
}


@pytest.mark.parametrize("damage", list(BODY_DAMAGE))
def test_the_way_back_reads_nothing_inside_a_written_block_whose_markers_are_whole(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], damage: str
) -> None:
    """team-map-provenance#TC-121 (team-map-provenance#UC-02 step 1): W2's written block, its
    body damaged by hand and its markers whole, never stops the way back: exit 0, the map file
    removed, the table in `AGENTS.md`. The same damage stops an ordinary write (the E2 cases)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    after, line = BODY_DAMAGE[damage]
    edit(map_of(ws), f"\n{after}\n", f"\n{after}\n{line}\n")
    run = si(capsys, ws, "--write", IN_AGENTS_MD)
    assert run.code == 0, run.out
    assert not map_of(ws).exists()
    assert set(rows_of(written(ws / "AGENTS.md"))) == {"orders", "billing"}


@pytest.mark.parametrize("layout", ["parent", "specs", "parent, no block"])
def test_a_write_reads_the_block_of_the_tracked_locations_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-provenance#TC-03 (team-map-provenance#UC-01 step 2): the four-language copy
    written once in either layout, then orders' version bumped. The next write rewrites the
    kit's value in that layout's map file; with the block deleted first, the control, it keeps
    the value and reports it, so the rewrite came from the block the write read. The next
    write names `--accept orders`, which a stamp that differs needs
    (team-project-collaboration design C3)."""
    ws, tracked = fl_with_map_folder(tmp_path, layout.split(",")[0])
    assert si(capsys, ws, "--tracked-location", str(tracked), "--write").code == 0
    if layout.endswith("no block"):
        without_block(tracked)
    p_edit(ws)
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == 0, run.out
    if layout.endswith("no block"):
        assert cell_of(tracked, "orders", PRODUCES_COLUMN) == API1
        assert API_KEPT_V2.format(cell=API1) in run.lines, run.out
        assert kit_changes(run) == []
    else:
        assert cell_of(tracked, "orders", PRODUCES_COLUMN) == API2
        assert kit_changes(run) == [API_REWRITE]


def test_one_write_merges_each_cell_on_its_own_and_keeps_an_untouched_rows_bytes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-04 (team-map-provenance#UC-01 step 3): in one write orders' kit
    command is rewritten, billing's team owner and command kept with their line, portal's
    cleared Produces filled again, and shipping's row line is byte-identical. The write
    names `--accept orders`, whose stamp the plant changes (team-project-collaboration
    design C3); the other three are merged with their stamps equal."""
    ws = m1(tmp_path, capsys)
    s_make(ws)
    map_file = map_of(ws)
    set_owner(map_file, "billing", "team-billing")
    set_cell(map_file, "billing", TEST_COLUMN, "`dotnet test --no-build`")
    set_cell(map_file, "portal", PRODUCES_COLUMN, "-")
    shipping = table_row(map_file, "shipping")
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == 0, run.out
    assert cell_of(ws, "orders", TEST_COLUMN) == MAKE
    assert cell_of(ws, "billing", "Owner") == "team-billing"
    assert cell_of(ws, "billing", TEST_COLUMN) == "`dotnet test --no-build`"
    billing_kept = (
        "billing: Test command kept as `dotnet test --no-build`; billing/README.md:5 reads "
        "`dotnet test`"
    )
    assert billing_kept in section(run, LISTED, NOT_READ_SECTION)
    assert cell_of(ws, "portal", PRODUCES_COLUMN) == "portal-api@v3"
    assert table_row(map_file, "shipping") == shipping
    assert kit_changes(run) == [
        f"orders: Test command {UV} -> {MAKE}; orders/Makefile:3 reads {MAKE}"
    ]


def test_a_write_that_rewrites_the_block_leaves_agents_md_untouched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-07 (team-map-provenance#UC-01 step 6): W2, orders' document
    edited. The write gives its record a new digest (the positive precondition), and
    `AGENTS.md` keeps every byte and holds nothing of the block. The write names `--accept
    orders`, which records a stamp that differs (team-project-collaboration design C3)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    agents = (ws / "AGENTS.md").read_bytes()
    old = [
        line for line in entry_of(ws, "orders") if line.startswith("file openapi.yaml ")
    ]
    p_edit(ws)
    assert si(capsys, ws, "--write", "--accept", "orders").code == 0
    new = [
        line for line in entry_of(ws, "orders") if line.startswith("file openapi.yaml ")
    ]
    assert len(old) == len(new) == 1 and old != new, (old, new)
    assert (ws / "AGENTS.md").read_bytes() == agents
    assert b"workspace-provenance" not in agents and b"sha256:" not in agents


def test_the_block_is_written_with_the_table_before_agents_md_and_the_next_write_finishes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-08 (team-map-provenance#UC-01 step 7): with `AGENTS.md` read
    only, the first write stops partway with exit 2 after the map file, which holds its three
    blocks, and `AGENTS.md` keeps its bytes; once it can be written, the same command exits 0,
    gives back the map file's bytes and writes the pointer."""
    ws, _ = fl_with_map_folder(tmp_path)
    agents = ws / "AGENTS.md"
    write(agents, TITLE)
    old = agents.read_bytes()
    flags = ("--tracked-location", str(ws), "--write")
    try:
        if not _made_unwritable(agents):
            pytest.skip("a read-only file is still written here: counted, never a pass")
        run = si(capsys, ws, *flags)
    finally:
        agents.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert run.code == 2, run.out
    assert run.lines[-1] == service_index.STOPPED_PARTWAY, run.out
    assert agents.read_bytes() == old
    first = map_of(ws).read_bytes()
    document = spec_tables.parse_document(map_of(ws), first.decode("utf-8"))
    for block in (workspace.TEAM_MAP, workspace.OVERVIEW, workspace.PROVENANCE):
        assert len(workspace.blocks_in(document, block)) == 1, block
    run = si(capsys, ws, *flags)
    assert run.code == 0, run.out
    assert map_of(ws).read_bytes() == first
    assert pointer_lines(written(agents))


def a3_workspace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """team-map-provenance#TC-15's state: M1, then orders' version bumped, an admin document
    added that is not UTF-8, orders' Language cleared by hand, and billing's command changed in
    its README."""
    ws = m1(tmp_path, capsys)
    p_edit(ws)
    write(ws / ADMIN, f"{_openapi('orders-admin', 'v1')}".encode() + b"\xff\n")
    set_cell(map_of(ws), "orders", LANGUAGE_COLUMN, "-")
    edit(
        ws / "billing" / "README.md",
        "Test command: dotnet test",
        "Test command: dotnet test --nologo",
    )
    return ws


def test_a_service_with_something_unread_is_fill_only_and_its_stamp_records_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-15 (team-map-provenance#UC-01 A3, team-map-provenance#AC-01 row
    8): orders holds a document the run cannot read, so its kit value is neither rewritten nor
    removed and only its empty cell is filled; its entry keeps the value, marks the file unread
    and holds no digest for it; billing, with nothing unread, is rewritten in the same run, and
    the run exits 2. The write accepts both services, whose stamps the plants change
    (team-project-collaboration design C3)."""
    ws = a3_workspace(tmp_path, capsys)
    run = si(capsys, ws, "--write", "--accept", "orders", "--accept", "billing")
    assert run.code == 2, run.out
    unread = run_section(run, NOT_READ_SECTION)
    assert [line for line in unread if line.startswith(ADMIN.as_posix())] == unread, (
        unread
    )
    assert len(unread) == 1, unread
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1
    assert cell_of(ws, "orders", LANGUAGE_COLUMN) == "Python"
    assert [line for line in run.lines if line.startswith("orders: Produces ")] == [
        API_KEPT_V2.format(cell=API1)
    ]
    entry = entry_of(ws, "orders")
    assert f"kit Produces {API1}" in entry
    assert (
        "unread api/admin.openapi.yaml" in entry
        and "file api/admin.openapi.yaml" in entry
    )
    assert cell_of(ws, "billing", TEST_COLUMN) == "`dotnet test --nologo`"
    assert kit_changes(run) == [
        "billing: Test command `dotnet test` -> `dotnet test --nologo`; billing/README.md:5 "
        "reads `dotnet test --nologo`"
    ]


def _made_unlistable_but_passable(folder: Path) -> bool:
    """Mode 0o111, so a name inside the folder can still be reached (a service's `.git`), and
    whether the system now refuses to list it: not on Windows, nor as root."""
    folder.chmod(0o111)
    try:
        os.listdir(folder)
    except PermissionError:
        return True
    return False


@pytest.mark.parametrize(
    "folder", ["clients", "."], ids=["below orders", "orders itself"]
)
def test_a_folder_the_write_cannot_list_is_recorded_unread_and_never_as_a_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str
) -> None:
    """team-map-provenance#TC-16's write (team-map-provenance#UC-01 A3): M1 written once,
    orders' document edited, then a folder of orders made unlistable, `orders/clients` (mode
    000) or `orders` itself (mode 0o111, so the scan still finds its `.git`). The write exits 2,
    its `could not read` section names that folder, orders' Produces keeps its value, and
    orders' entry holds `unread clients` or `unread .` and no `file` record of that path or
    below it; the written block is one the module's own parser reads. Skipped and counted where
    the folder can still be listed (Windows, root)."""
    ws = m1(tmp_path, capsys)
    p_edit(ws)
    blocked = ws / "orders" / folder
    try:
        if folder == ".":
            refused = _made_unlistable_but_passable(blocked)
        else:
            refused = _made_unlistable(blocked)
        if not refused:
            pytest.skip(
                "an unlistable folder can still be listed here: counted, never a pass"
            )
        # Accepted: the edit and the folder change orders' stamp (team-project-collaboration
        # design C3), and only an accepted write records the new one.
        run = si(capsys, ws, "--write", "--accept", "orders")
    finally:
        blocked.chmod(stat.S_IRWXU)
    assert run.code == 2, run.out
    shown = Path("orders", folder).as_posix()
    unread = run_section(run, NOT_READ_SECTION)
    assert len(unread) == 1 and unread[0].startswith(f"{shown}: "), unread
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1
    entry = entry_of(ws, "orders")
    assert f"unread {folder}" in entry, entry
    files = [line.split(" ")[1] for line in entry if line.startswith("file ")]
    assert [p for p in files if p == folder or p.startswith(f"{folder}/")] == [], entry
    recorded = provenance.read(ws, map_of(ws))
    assert recorded is not None and recorded["orders"].unread == (folder,), recorded


@pytest.mark.parametrize(
    "state",
    [
        "clean write",
        "first write of a map with no block",
        "something unread",
        "control",
    ],
)
def test_a_write_that_finds_nothing_new_gives_back_the_bytes_block_included(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], state: str
) -> None:
    """team-map-provenance#TC-63 (team-map-provenance#AC-05, team-map-provenance#NFR-05): after
    a write, the next one gives back the map file's and `AGENTS.md`'s bytes: over M1, over the
    three-service copy whose block was deleted and then written once, and over
    team-map-provenance#TC-15's state, where both writes exit 2. The control, M1 with orders' document edited, changes the map
    file, so the comparison can see a difference."""
    code = 0
    if state == "first write of a map with no block":
        ws = copy_three_service(tmp_path)
        without_block(ws)
        assert si(capsys, ws, "--write").code == 0
    elif state == "something unread":
        ws, code = a3_workspace(tmp_path, capsys), 2
        assert si(capsys, ws, "--write").code == code
    else:
        ws = m1(tmp_path, capsys)
    assert workspace.PROVENANCE in written(map_of(ws))
    before = (map_of(ws).read_bytes(), (ws / "AGENTS.md").read_bytes())
    # The control accepts orders, whose stamp the edit changes (team-project-collaboration
    # design C3): a write that holds it would give the bytes back too.
    accept: list[str] = []
    if state == "control":
        p_edit(ws)
        accept = ["--accept", "orders"]
    run = si(capsys, ws, "--write", *accept)
    assert run.code == code, run.out
    after = (map_of(ws).read_bytes(), (ws / "AGENTS.md").read_bytes())
    if state == "control":
        assert after[0] != before[0]
    else:
        assert after == before


def test_two_copies_of_one_workspace_written_the_same_way_hold_the_same_bytes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#NFR-05: M1 built twice, in two folders, gives two map files and two
    `AGENTS.md` of the same bytes, the block included: it names no folder of the machine."""
    one = m1(tmp_path / "one", capsys)
    two = m1(tmp_path / "two", capsys)
    assert map_of(one).read_bytes() == map_of(two).read_bytes()
    assert (one / "AGENTS.md").read_bytes() == (two / "AGENTS.md").read_bytes()


def test_the_fixtures_stored_block_is_the_block_a_write_makes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The three-service fixture's map file holds the block a write of this kit makes
    (team-map-provenance#TC-12 (2)): the copy with its block deleted, written once, gives back
    the stored file byte for byte, its table lines unchanged but for the Clone URL column the
    write appends, empty in each row (the fixture's services have no remote;
    team-project-collaboration, design C1), and `kit values changed: 0`; the copy written as it
    is gives back the same bytes. Each service's one read file is its root `AGENTS.md`, which
    holds no `Test command:` line, no Routes section and no code block that never closes, so
    its record carries the digest of those parts, recomputed here, one value for the four
    (team-map-provenance#CH-39)."""
    stored = (THREE_SERVICE / MAP_FILE).read_bytes()
    assert workspace.PROVENANCE.encode() in stored
    plain = copy_three_service(tmp_path / "plain")
    without_block(plain)
    table = table_lines(written(map_of(plain)))
    assert table[0] == HEADER_ROW, "the stored map is no longer in the earlier form"
    run = si(capsys, plain, "--write")
    assert run.code == 0, run.out
    assert kit_changes(run) == []
    assert table_lines(written(map_of(plain))) == [
        WRITTEN_HEADER_ROW,
        WRITTEN_DELIMITER_ROW,
        *(row + EMPTY_CLONE_CELL for row in table[2:]),
    ]
    records = [line for line in provenance_lines(plain) if line.startswith("file ")]
    digested = [line for line in records if " sha256:" in line]
    agents = f"file AGENTS.md {parts_digest_of(markdown_parts())}"
    assert digested == [agents] * 4, records
    expected = with_clone_column(stored.decode("utf-8"), table).encode("utf-8")
    assert map_of(plain).read_bytes() == expected
    kept = freshness_workspace(tmp_path / "kept", capsys, "three-service")
    assert map_of(kept).read_bytes() == expected


def with_clone_column(text: str, table: Sequence[str]) -> str:
    """`text`, a map file an earlier release wrote whose table lines are `table`, with the
    Clone URL column a write of this release appends: after the header, the delimiter and each
    row, the rows' cells empty."""
    header, delimiter, *rows = table
    for old, new in (
        (header, WRITTEN_HEADER_ROW),
        (delimiter, WRITTEN_DELIMITER_ROW),
        *((row, row + EMPTY_CLONE_CELL) for row in rows),
    ):
        assert text.count(f"\n{old}\n") == 1, old
        text = text.replace(f"\n{old}\n", f"\n{new}\n")
    return text


def test_a_row_whose_folder_is_gone_is_kept_with_its_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-20 (team-map-provenance#UC-01 A4), as
    team-project-collaboration design C3 changes A4: W2 holds an entry for billing; with
    billing's folder removed, the write keeps its row byte for byte and reports it as today,
    and the block keeps orders' entry and billing's as it was recorded, values and stamp,
    saying so."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    billing = entry_of(ws, "billing")
    assert billing[:1] == ["service billing"], billing
    row = table_row(map_of(ws), "billing")
    _remove_tree(ws / "billing")
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert table_row(map_of(ws), "billing") == row
    assert "row-without-folder: billing (its row is kept)" in run.lines
    assert [line for line in run.lines if line.startswith("billing: no billing folder")]
    assert entry_of(ws, "orders")[:1] == ["service orders"]
    assert entry_of(ws, "billing") == billing


def test_a_hand_added_row_with_a_folder_is_classified_as_a_first_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-21 (team-map-provenance#UC-01 A5): a repository `ledger` and its
    row added by hand to W2. Ledger has no entry, so its cells are classified as by a first
    write: the Language its source contradicts is kept with its line and not recorded, the cells
    equal to their sources are recorded; orders, which has an entry, is rewritten in the run."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    files = {
        "AGENTS.md": "# ledger\n",
        "pyproject.toml": '[project]\nname = "ledger"\n',
        "openapi.yaml": _openapi("ledger-api", "v1"),
    }
    plant_repository(ws, "ledger", files)
    orders = table_row(map_of(ws), "orders")
    # Eight cells: the map a write made has Clone URL last (team-project-collaboration, C1).
    ledger = (
        "| ledger | team-ledger | Go | ledger/AGENTS.md | - | ledger-api@v1 | - | - |"
    )
    edit(map_of(ws), f"{orders}\n", f"{orders}\n{ledger}\n")
    p_edit(ws)
    # Accepted: the bump changes orders' stamp (team-project-collaboration design C3);
    # ledger has a row and no entry, so nothing holds it.
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == 0, run.out
    assert cell_of(ws, "ledger", LANGUAGE_COLUMN) == "Go"
    assert (
        "ledger: Language kept as Go; ledger/pyproject.toml reads Python" in run.lines
    )
    assert cell_of(ws, "ledger", TEST_COLUMN) == "-"
    assert [line for line in entry_of(ws, "ledger") if line.startswith("kit ")] == [
        "kit Rules file ledger/AGENTS.md",
        "kit Produces ledger-api@v1",
    ]
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API2
    assert kit_changes(run) == [API_REWRITE]


MOVE_LINE = (
    "AGENTS.md: the team map moved to .ai/team-map.md; AGENTS.md keeps the pointer"
)


def test_the_first_move_changes_no_filled_cell_and_the_next_write_applies_the_rules(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-22 and team-map-provenance#TC-23 (team-map-provenance#UC-01 A6,
    team-map-provenance#AC-04 row 3): an old-layout `AGENTS.md` whose orders row holds the
    team's extra interface and an empty Test command, and an admin document added. The move
    fills the empty cell, appends nothing, reports the cell in today's one line, records the
    cells equal to their sources and writes the block; the next write appends the admin
    interface with its line and records it."""
    ws, _ = fl_with_map_folder(tmp_path)
    old = f"| {UV} | {API1} |"
    rows = [row.replace(old, f"| - | {API1}, {ORDERS_EVENTS} |") for row in FL_ROWS]
    assert rows != list(FL_ROWS)
    write(ws / "AGENTS.md", old_layout(rows))
    admin_added(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert MOVE_LINE in run.lines, run.out
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == f"{API1}, {ORDERS_EVENTS}"
    assert cell_of(ws, "orders", TEST_COLUMN) == UV
    assert f"kit Test command {UV}" in entry_of(ws, "orders")
    assert kit_records(ws, "orders", PRODUCES_COLUMN) == [f"kit Produces {API1}"]
    assert [line for line in run.lines if line.startswith("orders: Produces ")] == [
        f"orders: Produces kept as {API1}, {ORDERS_EVENTS}; orders/api/admin.openapi.yaml:2 reads "
        f"orders-admin@v1, {API1}"
    ]
    assert kit_changes(run) == []
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert (
        cell_of(ws, "orders", PRODUCES_COLUMN)
        == f"{API1}, {ORDERS_EVENTS}, orders-admin@v1"
    )
    assert kit_changes(run) == [ADMIN_ADDED]
    assert kit_records(ws, "orders", PRODUCES_COLUMN) == [
        f"kit Produces {API1}",
        "kit Produces orders-admin@v1",
    ]


def test_a_move_begun_again_over_a_written_block_keeps_its_values_and_changes_no_cell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-24 (team-map-provenance#UC-01 A6): W2's map file kept aside, the
    way back run, and the copy put back: the pair an interrupted way back leaves, over a block
    that records orders-api@v1. With orders' version bumped, the move keeps the cell with
    today's one line and keeps the value recorded; the next write rewrites it."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    aside = map_of(ws).read_bytes()
    assert si(capsys, ws, "--write", IN_AGENTS_MD).code == 0
    write(map_of(ws), aside)
    p_edit(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert MOVE_LINE in run.lines, run.out
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1
    assert [line for line in run.lines if line.startswith("orders: Produces ")] == [
        API_KEPT_V2.format(cell=API1)
    ]
    assert kit_changes(run) == []
    assert kit_records(ws, "orders", PRODUCES_COLUMN) == [f"kit Produces {API1}"]
    # The move kept orders' entry, its stamp the one before the bump, so the next write
    # follows the source only when it accepts orders (team-project-collaboration, C3).
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == 0, run.out
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API2
    assert kit_changes(run) == [API_REWRITE]


def test_a_repeated_service_is_merged_at_its_first_row_and_has_one_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-25 (team-map-provenance#UC-01 A7): billing's row repeated below
    the last row, the copy's Test command cleared, and billing's command changed. The first
    row is rewritten, the copy keeps its bytes and its empty cell, and the block holds one
    entry for billing, recording the first row's value."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    map_file = map_of(ws)
    first = table_row(map_file, "billing")
    copy = first.replace("| `dotnet test` |", "| - |")
    assert copy != first
    orders = table_row(map_file, "orders")
    edit(map_file, f"{orders}\n", f"{orders}\n{copy}\n")
    edit(
        ws / "billing" / "README.md",
        "Test command: dotnet test",
        "Test command: dotnet test --nologo",
    )
    # Accepted: the edit changes billing's stamp (team-project-collaboration design C3).
    run = si(capsys, ws, "--write", "--accept", "billing")
    assert run.code == 0, run.out
    rows = [
        line
        for line in written(map_file).splitlines()
        if line.startswith("| billing |")
    ]
    assert len(rows) == 2, rows
    assert rows[0] == first.replace("`dotnet test`", "`dotnet test --nologo`")
    assert rows[1] == copy
    assert provenance_lines(ws).count("service billing") == 1
    assert kit_records(ws, "billing", TEST_COLUMN) == [
        "kit Test command `dotnet test --nologo`"
    ]


@pytest.mark.parametrize(
    "size", [service_index.SIZE_LIMIT - 1, service_index.SIZE_LIMIT]
)
def test_a_refused_write_changes_no_file_the_block_included(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], size: int
) -> None:
    """team-map-provenance#TC-29 (team-map-provenance#UC-01 E1): W2's `AGENTS.md` padded below
    the pointer to one byte under the limit, then to the limit, and orders' document edited.
    Under the limit the write records the new digest; at it the write is refused with today's
    line and no file under the workspace changes, the map file and its block included."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    agents = ws / "AGENTS.md"
    text = agents.read_bytes()
    write(agents, text + b"x" * (size - len(text) - 1) + b"\n")
    assert agents.stat().st_size == size
    p_edit(ws)
    before = snapshot(ws)
    # Accepted: the edit changes orders' stamp (team-project-collaboration design C3).
    run = si(capsys, ws, "--write", "--accept", "orders")
    record = [
        line for line in entry_of(ws, "orders") if line.startswith("file openapi.yaml ")
    ]
    if size < service_index.SIZE_LIMIT:
        assert run.code == 0, run.out
        assert record == [
            f"file openapi.yaml {digest_of((ws / ORDERS_OPENAPI).read_bytes())}"
        ]
        return
    assert run.code == 2, run.out
    assert snapshot(ws) == before
    refusal = size_line(run.lines, "AGENTS.md")
    assert f"not written: it would be {size} bytes" in refusal, refusal
    assert over_in(refusal) == 1, refusal


def inserted_after(lines: list[str], anchor: str, new: str) -> int:
    """`new` put on the line after the one line that starts with `anchor`; its line number."""
    (at,) = [index for index, line in enumerate(lines) if line.startswith(anchor)]
    lines.insert(at + 1, new)
    return at + 2


def damaged(ws: Path, damage: str) -> tuple[int, str]:
    """W2's map file with one defect of team-map-provenance#AC-21 or the parser's own family
    planted in its block; the line a stop names and the defect's text
    (team-map-provenance#VF-06.1 to team-map-provenance#VF-06.12)."""
    lines = written(map_of(ws)).split("\n")
    begin, end = lines.index(provenance.BEGIN) + 1, lines.index(provenance.END)
    openapi = next(line for line in lines if line.startswith("file openapi.yaml "))
    if damage == "begin marker with no end":
        del lines[end]
        found = (begin, "a begin marker of workspace-provenance with no end marker")
    elif damage == "second block":
        second = len(lines)
        lines[-1:] = ["", *lines[begin - 1 : end + 1], ""]
        found = (
            second + 1,
            f"a second workspace-provenance block; the first begins at line {begin}",
        )
    elif damage == "conflict marker":
        found = (inserted_after(lines, "service orders", "<<<<<<< HEAD"), CONFLICT_TEXT)
    elif damage == "path leaving its folder":
        at = lines.index(openapi)
        lines[at] = openapi.replace("openapi.yaml", "../billing/README.md")
        found = (at + 1, "a path that is absolute or leaves its service's folder")
    elif damage == "record before the first service":
        found = (
            inserted_after(lines, provenance.BEGIN, "kit Language Go"),
            "a record before the first service record",
        )
    elif damage == "service twice":
        found = (
            inserted_after(lines, "file schema.graphql", "service orders"),
            "a second service record of one name",
        )
    elif damage == "file path twice":
        found = (
            inserted_after(lines, openapi, openapi),
            "a file path twice in one entry",
        )
    elif damage == "column twice":
        found = (
            inserted_after(lines, "kit Language Python", "kit Language Python"),
            "a kit column twice in one entry",
        )
    elif damage == "unknown record":
        found = (
            inserted_after(lines, "service orders", "kit Bogus x"),
            "an unknown record or column",
        )
    elif damage == "malformed digest":
        at = lines.index(openapi)
        lines[at] = f"file openapi.yaml sha256:{'A' * 16}"
        found = (at + 1, "a digest that is not sha256: and 16 lower-case hex digits")
    elif damage == "escape never written":
        found = (
            inserted_after(lines, openapi, "file %41.yaml"),
            "a percent escape the writer never writes",
        )
    else:
        found = (
            inserted_after(lines, "service orders", f"kit Language Py{chr(9)}thon"),
            "a character outside printable ASCII",
        )
    write(map_of(ws), "\n".join(lines))
    return found


CONFLICT_TEXT = "a git merge-conflict marker"
DAMAGES = (
    "begin marker with no end",
    "second block",
    "conflict marker",
    "path leaving its folder",
    "record before the first service",
    "service twice",
    "file path twice",
    "column twice",
    "unknown record",
    "malformed digest",
    "escape never written",
    "character outside printable ASCII",
)


@pytest.mark.parametrize("damage", DAMAGES)
def test_a_block_the_write_cannot_read_stops_the_write_and_its_dry_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], damage: str
) -> None:
    """team-map-provenance#TC-30 (team-map-provenance#UC-01 E2, team-map-provenance#AC-21) with
    the parser's own family: W2 with orders' document edited and one defect planted in the
    block. The write and its dry run each stop with exit 2 on the line
    team-map-provenance#VF-06.w gives, naming the map file, the line and the remedy, then
    today's stop line; nothing under the workspace changes, and no line quotes a conflict
    marker."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    p_edit(ws)
    line, defect = damaged(ws, damage)
    before = snapshot(ws)
    for flags in (["--write"], []):
        run = si(capsys, ws, *flags)
        assert run.code == 2, run.out
        assert stop_line(run) == stop_at(line, defect), run.out
        assert run.lines[-1] == service_index.STOPPED, run.out
        assert "<<<<<<<" not in run.out
        assert snapshot(ws) == before


def test_deleting_a_block_the_write_cannot_read_lets_the_next_write_start_over(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-31 (team-map-provenance#UC-01 E2's remedy,
    team-map-provenance#AC-04 row 2): team-map-provenance#TC-30 (c)'s workspace, its block then
    deleted. The write exits 0 and writes a block again, classifying orders' bumped value as a first write does:
    kept with its line, and not recorded."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    p_edit(ws)
    damaged(ws, "conflict marker")
    assert si(capsys, ws, "--write").code == 2
    without_block(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1
    assert API_KEPT_V2.format(cell=API1) in run.lines, run.out
    assert entry_of(ws, "orders")[:1] == ["service orders"]
    assert kit_records(ws, "orders", PRODUCES_COLUMN) == []


def test_a_block_the_run_cannot_read_stops_it_before_the_scan_finds_no_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The block is read first, in every run without --in-agents-md: W2 written once, `kit
    Bogus x` planted after its first entry's `service` line, and every service's `.git`
    removed. The write and its dry run each stop with exit 2 on the block's refusal line
    (team-map-provenance#VF-06.w), not on the stop for a workspace with no service repository;
    with the block then deleted, the write stops on that one, so the workspace holds none."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    lines = written(map_of(ws)).split("\n")
    first = next(text for text in lines if text.startswith("service "))
    line = inserted_after(lines, first, "kit Bogus x")
    write(map_of(ws), "\n".join(lines))
    for name in ("orders", "billing"):
        shutil.rmtree(ws / name / ".git")
    for flags in (["--write"], []):
        run = si(capsys, ws, *flags)
        assert run.code == 2, run.out
        assert stop_line(run) == stop_at(line, "an unknown record or column"), run.out
    without_block(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 2, run.out
    assert "no service repository" in stop_line(run), run.out


def class_table_disagreement(ws: Path, kind: str) -> None:
    """One `file` record of orders' entry made to disagree with the source classes
    (team-map-provenance#CH-02, team-map-provenance#CH-14)."""
    lines = written(map_of(ws)).split("\n")
    openapi = next(line for line in lines if line.startswith("file openapi.yaml "))
    at = lines.index(openapi)
    if kind == "read file with no digest":
        lines[at] = "file openapi.yaml"
    elif kind == "by-name file with a digest":
        at = lines.index("file pyproject.toml")
        lines[at] = f"file pyproject.toml {openapi.rpartition(' ')[2]}"
    else:
        lines.insert(at, "file docs/notes.txt")
    write(map_of(ws), "\n".join(lines))


@pytest.mark.parametrize(
    "kind", ["read file with no digest", "by-name file with a digest", "no source file"]
)
def test_a_file_record_that_disagrees_with_the_class_table_stops_no_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """team-map-provenance#TC-163 (team-map-provenance#CH-02): W2's map file kept aside, then
    one `file` record of its block made to disagree with the source classes. The dry run does
    not stop and prints the block kept aside, line for line; the write exits 0, changes no kit
    value and writes the stamps whole, giving back the map file kept aside; and so does the next
    write. The parser's own defects stop a write (the case above). Since
    team-project-collaboration (design C3) a record that disagrees makes orders' stamp
    differ from its walk's: a plain dry run holds orders, stopping nothing, and the runs
    above accept it."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    aside = map_of(ws).read_bytes()
    kept = provenance_lines(ws)
    class_table_disagreement(ws, kind)
    assert map_of(ws).read_bytes() != aside
    held = si(capsys, ws)
    assert held.code == 0, held.out
    assert APPLY_ORDERS in held.lines, held.out
    dry = si(capsys, ws, "--accept", "orders")
    assert dry.code == 0, dry.out
    assert "could not measure" not in dry.out
    assert printed_block(dry) == kept
    for _ in range(2):
        run = si(capsys, ws, "--write", "--accept", "orders")
        assert run.code == 0, run.out
        assert run.lines[-1] != service_index.STOPPED, run.out
        assert kit_changes(run) == []
        assert map_of(ws).read_bytes() == aside


def test_a_cleared_cell_is_handed_back_and_then_follows_its_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-56 (team-map-provenance#AC-03): team-map-provenance#AC-01 row 2's
    result, the team's command, then the cell cleared by hand. The write fills it with the value read and records
    it as the kit's; with the source put back, the next write rewrites it as the kit's. The
    writes after a source change accept orders (team-project-collaboration design C3)."""
    ws = m1(tmp_path, capsys)
    planted(cell_set(TEST_COLUMN, "`uv run pytest -x`"), s_make)(ws)
    assert si(capsys, ws, "--write", "--accept", "orders").code == 0
    assert kit_records(ws, "orders", TEST_COLUMN) == []
    set_cell(map_of(ws), "orders", TEST_COLUMN, "-")
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert cell_of(ws, "orders", TEST_COLUMN) == MAKE
    assert f"orders/Makefile:3: Test command {MAKE}" in section(
        run, VALUES_READ, KIT_CHANGED
    )
    assert kit_changes(run) == []
    assert kit_records(ws, "orders", TEST_COLUMN) == [f"kit Test command {MAKE}"]
    (ws / "orders" / "Makefile").unlink()
    edit(ws / ORDERS_AGENTS, "## Commands\n\n", f"## Commands\n\n{UV_LINE}")
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == 0, run.out
    assert cell_of(ws, "orders", TEST_COLUMN) == UV
    assert kit_changes(run) == [
        f"orders: Test command {MAKE} -> {UV}; orders/AGENTS.md:6 reads {UV}"
    ]


LEDGER_ROOT_FILES = {
    "go.mod": "module example.com/ledger\n\ngo 1.22\n",
    "readme.md": "# ledger\n\nTest command: lower test\n",
    "makefile": ".PHONY: test\n\ntest:\n\tlower make\n",
}


@pytest.mark.parametrize("names", ["plant", "control"])
def test_a_root_readme_or_makefile_is_found_by_its_exact_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], names: str
) -> None:
    """team-map-provenance#TC-02 (team-map-provenance#R-13): a fifth repository `ledger` holding
    `go.mod`, a root `readme.md` that declares a command and a root `makefile` with a `test:`
    target. Neither lower-case name is a source on any system: the Test command cell stays
    empty, `values read` names neither file and the entry records `go.mod` alone. The control,
    the two files renamed to `README.md` and `Makefile` (never two names written into one
    folder, which a volume that ignores case would keep as the first), reads the command, so
    the plant's content is readable under the right name."""
    ws, _ = fl_with_map_folder(tmp_path)
    plant_repository(ws, "ledger", LEDGER_ROOT_FILES)
    if names == "control":
        os.rename(ws / "ledger" / "readme.md", ws / "ledger" / "README.md")
        os.rename(ws / "ledger" / "makefile", ws / "ledger" / "Makefile")
        assert {"README.md", "Makefile"} <= set(os.listdir(ws / "ledger"))
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    read = section(run, VALUES_READ, KIT_CHANGED)
    files = [
        line.split(" ")[1]
        for line in entry_of(ws, "ledger")
        if line.startswith("file ")
    ]
    if names == "plant":
        assert cell_of(ws, "ledger", TEST_COLUMN) == "-"
        assert [
            line
            for line in read
            if line.startswith(("ledger/readme", "ledger/makefile"))
        ] == []
        assert files == ["go.mod"]
    else:
        assert cell_of(ws, "ledger", TEST_COLUMN) == "`lower test`"
        assert files == ["Makefile", "README.md", "go.mod"]


def test_a_folder_whose_name_a_cell_cannot_hold_gets_no_entry_and_the_block_reads_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A row the team wrote whose Service, `caf` and an e with an acute accent, names a folder of
    the workspace that a cell cannot hold: the run lists the folder as it does today and exits
    2, and the block gets no entry for it, since every entry's name is an indexed folder's, never
    a row's. A second write reads the block back without a stop."""
    name = f"caf{chr(233)}"
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    plant_repository(ws, name, {"AGENTS.md": "# cafe\n"})
    orders = table_row(map_of(ws), "orders")
    row = f"| {name} | - | - | - | - | - | - | - |"  # eight cells: the map has Clone URL last
    edit(map_of(ws), f"{orders}\n", f"{orders}\n{row}\n")
    for _ in range(2):
        run = si(capsys, ws, "--write")
        assert run.code == 2, run.out
        assert run.lines[-1] != service_index.STOPPED, run.out
        assert run_section(run, NOT_READ_SECTION) == [
            "caf?: could not measure: its folder name cannot be written into a table cell; it "
            "gets no row"
        ]
        services = [
            line for line in provenance_lines(ws) if line.startswith("service ")
        ]
        assert services == ["service billing", "service orders"]
        entries = provenance.read(ws, map_of(ws))
        assert entries is not None and set(entries) == {"billing", "orders"}


# --- team-map-provenance: the way back's report, the old layout, and the block's stability ----
#
# The way back removes the map file with any provenance block it holds and says so on the line
# after the move-back line, in its dry run too; a run in the old layout writes no block and
# takes no digest; and two copies of one workspace write the same map file, its block within
# the size budget.

SHOWN_MAP = MAP_FILE.as_posix()
# team-map-provenance#BACK-DONE and team-map-provenance#BACK-DRY, the way back's printed form.
BACK_DONE = (
    f"{SHOWN_MAP}: its provenance block went with the file; the next write without "
    "--in-agents-md records the kit's values and the stamps again, classifying each cell as "
    "a first write does"
)
BACK_DRY = BACK_DONE.replace("went with the file", "would go with the file")
MOVED_BACK = f"{SHOWN_MAP}: the team map moved back to AGENTS.md; {SHOWN_MAP} removed"
WOULD_MOVE_BACK = f"{SHOWN_MAP}: the team map would move back to AGENTS.md"
EMPTIED = f"removed {MAP_FILE.parent.as_posix()}, which the map file left empty"
BLOCK_WORDS = "provenance block"


def older_line_3(ws: Path) -> None:
    """Line 3 of `AGENTS.md`, the header line a write gave it, made the line an older kit wrote
    there; a run that composes a map file names it (the positive the cases below fire first)."""
    edit(ws / "AGENTS.md", f"{service_index.HEADER[2]}\n", f"{OLDER}\n")
    assert written(ws / "AGENTS.md").splitlines()[2] == OLDER


def with_block_line(lines: Sequence[str], flags: Sequence[str]) -> list[str]:
    """`lines`, what the way back (`flags`) prints over a map file with no provenance block, with
    the block's line where the same run prints it over the file with one: right after the one
    line that says the table moved back, or would."""
    write_flag = "--write" in flags
    back = MOVED_BACK if write_flag else WOULD_MOVE_BACK
    (at,) = [n for n, line in enumerate(lines) if line.startswith(back)]
    return [*lines[: at + 1], BACK_DONE if write_flag else BACK_DRY, *lines[at + 1 :]]


@pytest.mark.parametrize("block", ["held", "deleted"])
def test_the_way_back_says_once_that_the_provenance_block_went_with_the_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], block: str
) -> None:
    """team-map-provenance#TC-125, team-map-provenance#TC-126 and team-map-provenance#TC-128
    (team-map-provenance#UC-02 steps 4 and 5, team-map-provenance#UC-02 A2): W2, its map file
    holding the block a write left, or with the block deleted (P-noblock), and line 3 of
    `AGENTS.md` an older kit's line. The dry run writes nothing and prints, right
    after the line that says the table would move back, the block's line in its would-be form,
    then the size line, the last. The way back writes the table and the overview into
    `AGENTS.md` and nothing of the block, removes the map file and the `.ai/` it leaves empty,
    and ends with the move back, the block's line, the folder's removal and the size line. The
    block's line is printed once, holds no digest, and only when the map file held a block; no
    run of the way back names line 3, which a plain dry run of the same copy names."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    map_file, agents = map_of(ws), ws / "AGENTS.md"
    if block == "deleted":
        without_block(ws)
    held = workspace.marked_blocks(ws, map_file, workspace.PROVENANCE)
    assert len(held) == (1 if block == "held" else 0)
    older_line_3(ws)
    assert names_line_3(si(capsys, ws)), "the positive: a plain dry run names line 3"
    table = table_lines(written(map_file))
    before = snapshot(ws)
    dry = si(capsys, ws, IN_AGENTS_MD)
    assert dry.code == 0, dry.out
    assert snapshot(ws) == before
    at = [n for n, line in enumerate(dry.lines) if line.startswith(WOULD_MOVE_BACK)]
    assert len(at) == 1, dry.out
    # The dry run ends with its per-file lines (team-project-collaboration design C3).
    assert file_report(dry)[-1] == "AGENTS.md: changes", dry.out
    tail = before_file_report(dry)[at[0] + 1 :]
    assert tail[:-1] == ([BACK_DRY] if block == "held" else []), dry.out
    run = si(capsys, ws, "--write", IN_AGENTS_MD)
    assert run.code == 0, run.out
    assert not map_file.exists() and not map_file.parent.exists()
    assert tail[-1] == f"AGENTS.md: would be {agents.stat().st_size} bytes", dry.out
    size = f"AGENTS.md: {agents.stat().st_size} bytes after writing"
    went = [BACK_DONE] if block == "held" else []
    assert run.lines[-3 - len(went) :] == [MOVED_BACK, *went, EMPTIED, size], run.out
    for printed in (dry, run):
        assert names_line_3(printed) == [], printed.out
        assert "sha256:" not in printed.out
        blocks = [line for line in printed.lines if BLOCK_WORDS in line]
        assert len(blocks) == len(went), printed.out
    text = written(agents)
    assert table_lines(text) == table
    assert len(workspace.marked_blocks(ws, agents, workspace.TEAM_MAP)) == 1
    assert len(workspace.marked_blocks(ws, agents, workspace.OVERVIEW)) == 1
    assert workspace.PROVENANCE not in text and "sha256:" not in text


def test_the_block_line_stands_right_before_the_size_line_when_the_folder_stays(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-126 (a) with `.ai/` holding another file (team-map-provenance#UC-02
    step 5): the folder stays with what it holds and no removal is named, so the way back ends
    with the move back, the block's line and the size line."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    other = map_of(ws).parent / "learnings.md"
    write(other, "# Learnings\n")
    run = si(capsys, ws, "--write", IN_AGENTS_MD)
    assert run.code == 0, run.out
    assert not map_of(ws).exists() and written(other) == "# Learnings\n"
    size = f"AGENTS.md: {(ws / 'AGENTS.md').stat().st_size} bytes after writing"
    assert run.lines[-3:] == [MOVED_BACK, BACK_DONE, size], run.out
    assert EMPTIED not in run.lines


@pytest.mark.parametrize(
    "flags", [["--write", IN_AGENTS_MD], ["--write", "--accept", "orders"]]
)
def test_the_way_back_keeps_a_filled_produces_cell_whose_source_gained_an_interface(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: list[str]
) -> None:
    """team-map-provenance#NFR-09 (team-map-provenance#UC-02 step 2): W2, then orders gains
    `orders/api/admin.openapi.yaml`, an interface of a new name. The way back is fill-only: the
    copy it writes keeps orders' Produces cell as the write left it, while it says the block
    went with the file. The control, an ordinary write of the same copy that accepts orders
    (team-project-collaboration design C3: the plant changes its stamp), appends the
    interface, so the plant is one a merge that is not fill-only takes."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1
    admin_added(ws)
    run = si(capsys, ws, *flags)
    assert run.code == 0, run.out
    if IN_AGENTS_MD in flags:
        assert not map_of(ws).exists()
        assert rows_of(written(ws / "AGENTS.md"))["orders"].produces == (API1,)
        assert run.lines.count(BACK_DONE) == 1, run.out
    else:
        assert cell_of(ws, "orders", PRODUCES_COLUMN) == f"{API1}, orders-admin@v1"
        assert BACK_DONE not in run.lines, run.out


def test_an_interrupted_way_back_over_a_block_is_finished_and_says_so_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-123 (team-map-provenance#UC-02 step 2, team-map-provenance#NFR-09;
    team-map-on-demand-lookup#UC-03 E3): W2's map file, its block in it, copied aside; the way
    back; the copy put back, the pair a way back stopped before the removal leaves. The way back
    again exits 0, removes the map file with its block, keeps `AGENTS.md`'s table and prints the
    block's line once."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    map_file, agents = map_of(ws), ws / "AGENTS.md"
    kept = map_file.read_bytes()
    assert workspace.PROVENANCE.encode() in kept
    first = si(capsys, ws, "--write", IN_AGENTS_MD)
    assert first.code == 0, first.out
    table = table_lines(written(agents))
    map_file.parent.mkdir()
    map_file.write_bytes(kept)
    run = si(capsys, ws, "--write", IN_AGENTS_MD)
    assert run.code == 0, run.out
    assert not map_file.exists()
    assert table_lines(written(agents)) == table
    assert run.lines.count(BACK_DONE) == 1, run.out
    assert run.lines.index(BACK_DONE) == run.lines.index(MOVED_BACK) + 1, run.out


@pytest.mark.parametrize("stray", ["end", "begin"])
def test_a_provenance_marker_inside_the_overview_is_its_text_and_no_block_on_the_way_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], stray: str
) -> None:
    """team-map-provenance#UC-02 steps 4 and 5 with no provenance block:
    team-map-on-demand-lookup#TC-01's result, its block deleted, copied, and the copy given a
    stray provenance marker, an end or a begin, on the line after the overview's begin marker.
    That line is the overview's text, not a provenance block: the way back's dry run and the
    way back each exit 0 and print the same lines on the copy as on the original, none naming a
    provenance block, and the way back removes the map file."""
    plain = first_write(tmp_path / "plain", capsys)
    without_block(plain)
    planted = tmp_path / "planted" / plain.name
    shutil.copytree(plain, planted, symlinks=True)
    marker = provenance.END if stray == "end" else provenance.BEGIN
    begin = service_index.OVERVIEW_BEGIN
    edit(map_of(planted), f"\n{begin}\n", f"\n{begin}\n{marker}\n")
    assert line_of(map_of(planted), marker) == line_of(map_of(planted), begin) + 1
    for flags in ([IN_AGENTS_MD], ["--write", IN_AGENTS_MD]):
        expected, _ = si_caught(capsys, plain, *flags)
        run, _ = si_caught(capsys, planted, *flags)
        assert expected.code == 0, expected.out
        assert (run.code, run.lines) == (expected.code, expected.lines), run.out
        assert [line for line in run.lines if BLOCK_WORDS in line] == [], run.out
    assert not map_of(planted).exists()


@pytest.mark.parametrize("flags", [[IN_AGENTS_MD], ["--write", IN_AGENTS_MD]])
def test_a_later_run_in_the_old_layout_writes_no_block_and_takes_no_digest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: list[str]
) -> None:
    """team-map-provenance#TC-127's run (team-map-provenance#UC-02 A1):
    team-map-provenance#TC-126 (a)'s result, the
    table in `AGENTS.md` and no map file, then orders' version bumped (P-edit). The way back's
    command again, and its dry run, keep the old layout: exit 0, no map file, no block in
    `AGENTS.md`, orders' Produces kept with today's line, no `kit values changed` section, every
    surface line without a `hashed` count, and no line about a block. The positive, an ordinary
    dry run of the same copy, prints the section and the counts these runs leave out.
    The lookup half of the case, its `freshness` line, is the verdicts' task."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    agents = ws / "AGENTS.md"
    assert si(capsys, ws, "--write", IN_AGENTS_MD).code == 0
    assert not map_of(ws).exists()
    p_edit(ws)
    plain = si(capsys, ws)
    assert plain.code == 0, plain.out
    assert [line for line in plain.lines if line.startswith(f"{KIT_CHANGED}: ")]
    assert all(", hashed " in line for line in surface_lines(plain)), plain.out
    run = si(capsys, ws, *flags)
    assert run.code == 0, run.out
    assert not map_of(ws).exists() and not map_of(ws).parent.exists()
    text = written(agents)
    assert workspace.PROVENANCE not in text and "sha256:" not in text
    assert rows_of(text)["orders"].produces == (API1,)
    assert API_KEPT_V2.format(cell=API1) in run.lines, run.out
    assert [line for line in run.lines if line.startswith(KIT_CHANGED)] == []
    surfaces = surface_lines(run)
    assert len(surfaces) == len(W2_SERVICES) + 1, run.out
    assert all(line.endswith(" files ---") for line in surfaces), run.out
    assert [line for line in surfaces if "hashed" in line] == []
    assert [line for line in run.lines if BLOCK_WORDS in line] == []
    assert "sha256:" not in run.out


def git_done(folder: Path, *args: str) -> None:
    """`git <args>` with `folder` as the working directory; fail loudly if git refuses."""
    done = subprocess.run(
        ["git", *args], cwd=folder, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, f"git {args[0]} in {folder.name}: {done.stderr}"


def w2_before_its_write(root: Path, clones_of: Path | None = None) -> Path:
    """W2's build before its write at `root/ws`: the four-language copy holding orders and
    billing only, each a repository, the parent layout and `.ai/`. With `clones_of`, orders and
    billing are clones of that workspace's two repositories, checked out with
    `core.autocrlf=true`, so a text file's line endings differ from the first copy's."""
    ws = root / "ws"
    shutil.copytree(FOUR_LANGUAGE, ws)
    for name in SERVICES:
        if name not in W2_SERVICES or clones_of is not None:
            shutil.rmtree(ws / name)
        if name not in W2_SERVICES:
            continue
        if clones_of is None:
            git_init(ws / name)
            git_done(ws / name, "add", "-A")
            git_done(
                ws / name,
                *("-c", "user.name=kit", "-c", "user.email=kit@example.invalid"),
                *("-c", "commit.gpgsign=false", "commit", "-q", "-m", "W2"),
            )
        else:
            source = str(clones_of / name)
            git_done(ws, "clone", "-q", "-c", "core.autocrlf=true", source, name)
    parent_layout(ws)
    (ws / ".ai").mkdir()
    return ws


def test_two_clones_of_the_same_commits_write_the_same_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-149 (team-map-provenance#NFR-05): W2 built at `a/ws`, its two
    repositories committed, and again at `b/ws` from clones of them that check text out with
    CRLF endings (the positive precondition: the two `orders/openapi.yaml` differ in raw bytes).
    A write in each gives two byte-identical map files, provenance blocks included, though the
    paths and the line endings differ. The control: one version bumped in the second copy, its
    next write gives another map file, so the comparison can tell two apart. The clones block is left out:
    only the second copy has a remote, and so a shared branch whose longest path it can hold."""

    def map_without_clones(ws: Path) -> bytes:
        begin = f"<!-- lemmi-ai-kit:begin {workspace.CLONES} ".encode()
        return map_of(ws).read_bytes().partition(begin)[0].rstrip()

    first = w2_before_its_write(tmp_path / "a")
    second = w2_before_its_write(tmp_path / "b", clones_of=first)
    document = Path("orders", "openapi.yaml")
    assert (first / document).read_bytes() != (second / document).read_bytes()
    assert b"\r\n" in (second / document).read_bytes()
    for ws in (first, second):
        run = si(capsys, ws, "--tracked-location", str(ws), "--write")
        assert run.code == 0, run.out
    held = map_without_clones(first)
    assert workspace.PROVENANCE.encode() in held and b"sha256:" in held
    assert map_without_clones(second) == held
    p_edit(second)
    # The control accepts orders, whose stamp the bump changes (team-project-collaboration
    # design C3).
    assert si(capsys, second, "--write", "--accept", "orders").code == 0
    assert map_without_clones(second) != held


# team-map-provenance#NFR-06's starting budget: bytes per `file` record and per entry.
PER_FILE, PER_ENTRY = 100, 200


def within_budget(size: int, files: int, entries: int) -> bool:
    return size <= PER_FILE * files + PER_ENTRY * entries


def block_size(ws: Path) -> tuple[int, int, int]:
    """The map file's one provenance block, measured: its bytes from the begin marker to the end
    marker, each line's line feed included, and its `file` records and its entries, counted by
    the block's own parser rather than by its text."""
    lines = written(map_of(ws)).split("\n")
    begin, end = lines.index(provenance.BEGIN), lines.index(provenance.END)
    size = sum(len(line.encode()) + 1 for line in lines[begin : end + 1])
    entries = provenance.read(ws, map_of(ws))
    assert entries, lines
    return size, sum(len(entry.files) for entry in entries.values()), len(entries)


def test_the_provenance_block_stays_within_its_size_budget_on_the_three_service_fixture(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-150 (team-map-provenance#NFR-06): the block the fixture stores and
    the block a write gives B0- (B0 with its block deleted) each measure at most 100 bytes per
    `file` record plus 200 per entry. The case prints each size beside its budget. The comparison
    is fired first at one byte over the budget, which it must refuse."""
    ws = copy_three_service(tmp_path)
    stored = block_size(ws)
    without_block(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    measured = block_size(ws)
    for size, files, entries in (stored, measured):
        budget = PER_FILE * files + PER_ENTRY * entries
        assert within_budget(budget, files, entries)
        assert not within_budget(budget + 1, files, entries)
        with capsys.disabled():
            print(f"\nprovenance block: {size} bytes; budget {budget}", end=" ")
            print(f"({files} file records, {entries} entries)")
        assert within_budget(size, files, entries), (size, budget)
    assert measured == stored


def test_a_map_file_past_the_agents_md_limit_is_written_and_only_its_size_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-151 (team-map-provenance#NFR-06): one service whose `api/` holds
    500 `.proto` files with no `service` in them, each named with 40 characters, so that the
    block alone passes 32,768 bytes. The write exits 0 and writes the map file, printing its
    size above the limit, because the refusal measures `AGENTS.md` alone, which stays below."""
    ws = tmp_path / "ws"
    api = ws / "protos" / "api"
    api.mkdir(parents=True)
    git_init(ws / "protos")
    for number in range(500):
        name = f"{number:04d}".rjust(40, "p")
        write(api / f"{name}.proto", 'syntax = "proto3";\n\npackage protos;\n')
    parent_layout(ws)
    (ws / ".ai").mkdir()
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    size = map_of(ws).stat().st_size
    assert block_size(ws)[0] > service_index.SIZE_LIMIT
    assert f"{SHOWN_MAP}: {size} bytes after writing" in run.lines, run.out
    agents = ws / "AGENTS.md"
    assert run.lines[-1] == f"AGENTS.md: {agents.stat().st_size} bytes after writing"
    assert agents.stat().st_size < service_index.SIZE_LIMIT


# --- team-map-provenance: each service's verdict (`verdicts`) ---------------------------------
#
# `verdicts` judges each service's freshness from the map file's provenance block and the files on
# disk now. Each case builds its workspace at test time, written once by a real write (W2, B0 or
# M1, or W2's build with a plant before its write), makes its change, and calls `verdicts` on the
# team map's block as the lookup finds it. The verdict's texts are `provenance.Verdict`'s; what is
# proven here is what `verdicts` gathers: the reason that holds for the whole map, each folder from
# the scan, the walk, the digests, and what it opens.

UNKNOWN = provenance.State.UNKNOWN
UNCHANGED = provenance.State.UNCHANGED
Reason = provenance.Reason
# The services of each built workspace (team-map-provenance#B1), as its table names them.
BUILT_SERVICES = {
    "three-service": ("billing", "orders", "payments", "shipping"),
    "four-language": SERVICES,
    "two-service": W2_SERVICES,
}
ORDERS_CLIENT = Path("orders", "clients", "js", "package.json")
# The read files of W2 a stamp holds a digest for, by service (team-map-provenance#TC-138).
W2_READ_FILES = {
    "orders": {"AGENTS.md", "clients/js/package.json", "openapi.yaml"},
    "billing": {"AGENTS.md", "README.md", "proto/billing.proto"},
}


def judged(
    ws: Path,
    services: Sequence[str] = W2_SERVICES,
    scan: workspace.WorkspaceScan | None = None,
    block: workspace.MarkedBlock | None = None,
) -> dict[str, provenance.Judged]:
    """`verdicts` of `services` over the team map's block as the lookup finds it, or over
    `block`, found before a recorder starts, so the search's own opens are not recorded."""
    found = workspace.find_team_map(ws) if block is None else block
    return service_index.verdicts(ws, found, services, scan)


def texts(found: Mapping[str, provenance.Judged]) -> dict[str, str]:
    """Each verdict's text after `freshness <service>: `, by service, in the order given."""
    return {service: verdict.text for service, verdict in found.items()}


def block_refused(line: int, defect: str, map_file: str = SHOWN_MAP) -> str:
    """Reason 3's verdict text (team-map-provenance#VF-06): the map file, the line, the defect."""
    return f"unknown: the provenance block cannot be read: {map_file}:{line}: {defect}; {HINT}"


def no_folder(service: str) -> str:
    """Reason 4's verdict text, naming the service."""
    return f"unknown: no service repository directly inside the workspace is named {service}"


def opened_under(seen: Sequence[Path], folder: Path) -> set[str]:
    """The files of `seen` that lie under `folder`, relative to it, as resolved paths."""
    root = Path(opened_key(folder))
    found: set[str] = set()
    for path in seen:
        resolved = Path(opened_key(path))
        if root in resolved.parents:
            found.add(resolved.relative_to(root).as_posix())
    return found


def entry_removed(ws: Path, service: str) -> None:
    """`service`'s entry, its `service` line and its records, deleted from the block by hand, with
    the blank line before it (team-map-provenance#TC-83 (a))."""
    lines = written(map_of(ws)).split("\n")
    start = lines.index(f"service {service}")
    assert lines[start - 1] == "", lines
    del lines[start - 1 : start + len(entry_of(ws, service))]
    write(map_of(ws), "\n".join(lines))


@pytest.mark.parametrize("fixture", list(BUILT_SERVICES))
def test_a_freshly_written_map_reads_unchanged_for_every_service(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fixture: str
) -> None:
    """team-map-provenance#TC-64 at the function level (team-map-provenance#AC-06,
    team-map-provenance#NFR-02): each built workspace, just written, gives `unchanged` for every
    service, keyed in the order the services are given, a name given twice once; nothing under
    the workspace changes (team-map-provenance#NFR-03)."""
    ws = freshness_workspace(tmp_path, capsys, fixture)
    services = BUILT_SERVICES[fixture]
    before = snapshot(ws)
    found = judged(ws, (*reversed(services), services[-1]))
    assert list(found) == list(reversed(services))
    assert {name: verdict.state for name, verdict in found.items()} == dict.fromkeys(
        services, UNCHANGED
    )
    assert snapshot(ws) == before


def deleted(path: Path) -> Plant:
    return lambda ws: (ws / path).unlink()


# orders' `Test command:` line, line 6 of its `AGENTS.md`, with another command: an edit inside a
# part the readers take (team-map-provenance#TC-66 as team-map-provenance#CH-39 words it).
ORDERS_COMMAND_EDITED = replaced_in(
    ORDERS_AGENTS, "Test command: uv run pytest\n", "Test command: uv run pytest -q\n"
)
# Each measured difference and the verdict of orders it gives (team-map-provenance#AC-07).
DIFFERENCES: dict[str, tuple[Plant, str]] = {
    "a read file edited": (p_edit, "orders/openapi.yaml (edited)"),
    "the rules file's test command edited": (
        ORDERS_COMMAND_EDITED,
        "orders/AGENTS.md (edited)",
    ),
    "a read file appeared": (admin_added, "orders/api/admin.openapi.yaml (appeared)"),
    "a file of another language appeared": (
        lambda ws: write(ws / "orders" / "go.mod", "module example.com/orders\n"),
        "orders/go.mod (appeared)",
    ),
    "a stamped file gone": (deleted(ORDERS_OPENAPI), "orders/openapi.yaml (gone)"),
    "all three at once": (
        planted(ORDERS_COMMAND_EDITED, admin_added, deleted(ORDERS_OPENAPI)),
        "orders/AGENTS.md (edited), orders/api/admin.openapi.yaml (appeared), "
        "orders/openapi.yaml (gone)",
    ),
}


@pytest.mark.parametrize("difference", list(DIFFERENCES))
def test_each_measured_difference_names_its_file_and_leaves_the_other_service_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], difference: str
) -> None:
    """team-map-provenance#TC-65 to team-map-provenance#TC-69 at the function level
    (team-map-provenance#AC-07 rows 1 to 5): W2, then one difference in orders, or three at once.
    Orders reads `changed since read`, naming each file with its change in the order of its
    printed path, and billing `unchanged`. The rules file's edit lies in its `Test command:`
    line, a part the readers take; prose outside the parts reads `unchanged`
    (team-map-provenance#TC-168, team-map-provenance#CH-39)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    plant, files = DIFFERENCES[difference]
    plant(ws)
    assert texts(judged(ws)) == {
        "orders": changed_since_read("orders", files),
        "billing": "unchanged",
    }


@pytest.mark.parametrize(
    ("folder", "verdict"),
    [
        ("dist", "unchanged"),
        (".cache", "unchanged"),
        ("api", changed_since_read("orders", "orders/api/openapi.yaml (appeared)")),
    ],
)
def test_a_source_named_file_in_a_folder_the_walk_never_enters_is_no_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str, verdict: str
) -> None:
    """team-map-provenance#TC-71 at the function level (team-map-provenance#AC-07 row 3): W2,
    then one OpenAPI document added in a build-output folder or a dot-folder, which the writer's
    walk never enters, or in `api/`, the control, which it enters."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    write(ws / "orders" / folder / "openapi.yaml", _openapi("orders-extra", "v1"))
    assert texts(judged(ws, ("orders",))) == {"orders": verdict}


def by_name_workspace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """team-map-provenance#TC-75's workspace: W2 built with portal's `package.json`,
    `package-lock.json` and `tsconfig.json` copied into orders' root before its write."""
    ws = w2_before_its_write(tmp_path)
    for name in ("package.json", "package-lock.json", "tsconfig.json"):
        shutil.copyfile(FOUR_LANGUAGE / "portal" / name, ws / "orders" / name)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    return ws


def by_name_edit(target: Path) -> None:
    """team-map-provenance#TC-75's edit of `target`, one of the files `by_name_workspace` copied
    into orders: a line feed appended to a file counted by its name, and for the control, the
    `package.json`, its `scripts.test` string `vitest run` made `vitest run --coverage`, a part
    the readers take (team-map-provenance#CH-39)."""
    if target.name == "package.json":
        edit(target, '"vitest run"', '"vitest run --coverage"')
    else:
        write(target, target.read_bytes() + b"\n")


@pytest.mark.parametrize(
    ("name", "verdict"),
    [
        ("package-lock.json", "unchanged"),
        ("tsconfig.json", "unchanged"),
        ("package.json", changed_since_read("orders", "orders/package.json (edited)")),
    ],
)
def test_an_edit_to_a_file_counted_by_its_name_is_no_change(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    verdict: str,
) -> None:
    """team-map-provenance#TC-75 and team-map-provenance#TC-76 at the function level
    (team-map-provenance#AC-10): orders' lock file or `tsconfig.json`, files counted by their
    name, edited after the write, leave orders `unchanged`, and neither is opened; the control
    edits the `scripts.test` of `package.json`, a read file of the same folder, in a part the
    readers take (`by_name_edit`). Positive preconditions: orders' entry holds both by-name
    files with no digest and `package.json` with one, and the edit changes the file's bytes."""
    ws = by_name_workspace(tmp_path, capsys)
    entry = entry_of(ws, "orders")
    assert {"file package-lock.json", "file tsconfig.json"} <= set(entry), entry
    assert any(line.startswith("file package.json sha256:") for line in entry), entry
    target = ws / "orders" / name
    before = target.read_bytes()
    by_name_edit(target)
    assert target.read_bytes() != before
    block = workspace.find_team_map(ws)
    seen = opens_recorded(monkeypatch)
    assert texts(judged(ws, ("orders",), block=block)) == {"orders": verdict}
    opened = opened_under(seen, ws / "orders")
    assert "openapi.yaml" in opened, sorted(opened)
    assert not {"package-lock.json", "tsconfig.json"} & opened, sorted(opened)


@pytest.mark.parametrize(
    "script",
    [pytest.param('"\\ud800"', id="lone-surrogate"), pytest.param('"x"', id="control")],
)
def test_a_lone_surrogate_in_scripts_test_is_written_with_exit_0_and_reads_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], script: str
) -> None:
    """team-map-provenance#TC-173 (team-map-provenance#UC-01 step 4, team-map-provenance#NFR-05;
    team-map-provenance#CH-39, rule 4): TC-171's workspace built with the `scripts.test` of
    `orders/package.json` written as the JSON text `"\\ud800"` before its first write, a lone
    surrogate that `json.loads` accepts and strict UTF-8 cannot encode; the control writes
    `"x"`. (1) The write exits 0, prints no traceback and no line that holds `unexpected`, and
    orders' entry holds `file package.json` with a digest. (2) Orders' lookup reads `unchanged`.
    (3) The write again exits 0 and gives back the map file's bytes."""
    ws = w2_before_its_write(tmp_path)
    for name in ("package.json", "package-lock.json", "tsconfig.json"):
        shutil.copyfile(FOUR_LANGUAGE / "portal" / name, ws / "orders" / name)
    edit(ws / "orders" / "package.json", '"vitest run"', script)
    code = main(
        [
            "service-index",
            "--workspace",
            str(ws),
            "--tracked-location",
            str(ws),
            "--write",
        ]
    )
    first = capsys.readouterr()
    assert code == 0, first
    assert "unexpected" not in first.out and "Traceback" not in first.err, first
    (record,) = [
        line for line in entry_of(ws, "orders") if line.startswith("file package.json")
    ]
    assert re.fullmatch(r"file package\.json sha256:[0-9a-f]{16}", record), record
    stored = map_of(ws).read_bytes()
    code = main(["team-map", "--workspace", str(ws), "--service", "orders"])
    looked = capsys.readouterr()
    assert code == 0, looked
    assert "freshness orders: unchanged" in looked.out.splitlines(), looked.out
    again = si(capsys, ws, "--write")
    assert again.code == 0, again.out
    assert map_of(ws).read_bytes() == stored


@pytest.mark.parametrize(
    ("layout", "reason"),
    [("old layout", Reason.OLD_LAYOUT), ("no block", Reason.NO_BLOCK)],
)
def test_a_map_that_holds_no_digests_reads_unknown_for_every_service(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    reason: provenance.Reason,
) -> None:
    """team-map-provenance#TC-77 and team-map-provenance#TC-78 at the function level
    (team-map-provenance#AC-11): W2 moved back to the old layout (`--write --in-agents-md`, so
    the team map's block stands in `AGENTS.md` and there is no map file), or W2's map file with
    its block taken out (P-noblock); orders' document edited in both, so that no `changed since
    read` is not vacuous. Every service reads `unknown` with the reason for the whole map."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    if layout == "old layout":
        assert si(capsys, ws, "--write", "--in-agents-md").code == 0
        assert not map_of(ws).exists()
    else:
        without_block(ws)
    p_edit(ws)
    found = judged(ws)
    assert {
        name: (verdict.state, verdict.reason) for name, verdict in found.items()
    } == (dict.fromkeys(W2_SERVICES, (UNKNOWN, reason)))


@pytest.mark.parametrize("damage", DAMAGES)
def test_a_block_the_parser_refuses_reads_unknown_by_reason_3_for_every_service(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], damage: str
) -> None:
    """team-map-provenance#TC-90 to team-map-provenance#TC-93 at the function level
    (team-map-provenance#AC-21), with the parser's own family: W2 with orders' document edited
    and one defect planted in the block (`damaged`). Both services read `unknown`, naming the
    map file, the line and the defect (team-map-provenance#VF-06.1 to
    team-map-provenance#VF-06.12), and no text quotes a conflict marker."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    p_edit(ws)
    line, defect = damaged(ws, damage)
    found = texts(judged(ws))
    assert found == dict.fromkeys(W2_SERVICES, block_refused(line, defect))
    assert not [text for text in found.values() if "<<<<<<<" in text]


@pytest.mark.parametrize("path", ["../billing/README.md", "/etc/hosts", "C:/x.proto"])
def test_a_recorded_path_that_leaves_its_folder_is_never_opened(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    path: str,
) -> None:
    """team-map-provenance#TC-93 (team-map-provenance#AC-21 row 4,
    team-map-provenance#NFR-03): orders' record of `openapi.yaml` rewritten by hand to name a
    path out of its folder, its digest kept. Both services read `unknown` at that record's line,
    and nothing a recorded path names is opened. Positive precondition: the recorder saw the map
    file opened, which the block is read from."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    edit(map_of(ws), "file openapi.yaml ", f"file {path} ")
    line = line_of(map_of(ws), f"file {path} ")
    block = workspace.find_team_map(ws)
    seen = opens_recorded(monkeypatch)
    found = texts(judged(ws, block=block))
    defect = "a path that is absolute or leaves its service's folder"
    assert found == dict.fromkeys(W2_SERVICES, block_refused(line, defect))
    opened = {opened_key(each) for each in seen}
    assert opened_key(map_of(ws)) in opened, sorted(opened)
    assert (
        opened_under(seen, ws / "orders") == set() == opened_under(seen, ws / "billing")
    )


# Each disagreement with the class table, the record it leaves, and its defect's text
# (team-map-provenance#VF-06.a to team-map-provenance#VF-06.c).
CLASS_DEFECTS = {
    "read file with no digest": (
        "file openapi.yaml",
        "a read file with no digest and no unread record of its path",
    ),
    "by-name file with a digest": (
        "file pyproject.toml ",
        "a file counted by its name with a digest",
    ),
    "no source file": (
        "file docs/notes.txt",
        "a file record whose path is no source file",
    ),
}


@pytest.mark.parametrize("kind", list(CLASS_DEFECTS))
def test_a_file_record_that_disagrees_with_the_class_table_reads_unknown_by_reason_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """team-map-provenance#TC-96 at the function level (team-map-provenance#AC-21,
    team-map-provenance#CH-14): W2 with orders' document edited, then one `file` record of
    orders' entry made to disagree with the source classes by hand. Every service reads
    `unknown`, naming the map file and that record's line, billing judged alone included, so no
    stamp is read under another table: without the third check (c) would read
    `orders/docs/notes.txt (gone)`. A dry run and a write over the same block stop on none of
    them (team-map-provenance#CH-02)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    p_edit(ws)
    class_table_disagreement(ws, kind)
    record, defect = CLASS_DEFECTS[kind]
    expected = block_refused(line_of(map_of(ws), record), defect)
    assert texts(judged(ws)) == dict.fromkeys(W2_SERVICES, expected)
    assert texts(judged(ws, ("billing",))) == {"billing": expected}
    for flags in ([], ["--write"]):
        run = si(capsys, ws, *flags)
        assert run.code == 0, run.out
        assert "could not measure" not in run.out


@pytest.mark.parametrize(
    "plant", ["in billing's entry, the first", "under a mark that covers it"]
)
def test_a_read_file_with_no_digest_reads_reason_3_in_any_entry_and_under_a_mark(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#TC-96 at two more records (team-map-provenance#VF-06.a): W2, then by
    hand billing's `file README.md` record with its digest taken off, billing's entry being the
    first of the block, so a check of the last entry alone would pass it; or orders given
    `unread clients` and its `file clients/js/package.json` record with its digest taken off: a
    mark that covers the path is no `unread` record of that path, so it excuses nothing. Every
    service reads `unknown`, naming the map file and that record's line, billing judged alone
    included."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    record = "file README.md"
    if plant == "under a mark that covers it":
        unread_marked(ws, "clients")
        record = "file clients/js/package.json"
    lines = written(map_of(ws)).split("\n")
    (at,) = [n for n, line in enumerate(lines) if line.startswith(f"{record} sha256:")]
    lines[at] = record
    write(map_of(ws), "\n".join(lines))
    defect = CLASS_DEFECTS["read file with no digest"][1]
    expected = block_refused(line_of(map_of(ws), record), defect)
    assert texts(judged(ws)) == dict.fromkeys(W2_SERVICES, expected)
    assert texts(judged(ws, ("billing",))) == {"billing": expected}


@pytest.mark.parametrize("plant", [".git removed", "folder removed"])
def test_a_service_whose_folder_is_no_repository_reads_unknown_by_reason_4(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#TC-79 at the function level (team-map-provenance#AC-12 row 1): W2,
    then orders' `.git` removed, or its whole folder. Orders reads `unknown`, naming its folder;
    billing reads `unchanged`."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    _remove_tree(ws / "orders" / ".git" if plant == ".git removed" else ws / "orders")
    assert texts(judged(ws)) == {"orders": no_folder("orders"), "billing": "unchanged"}


def test_the_scan_passed_in_decides_each_services_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#AC-12 row 1 through the scan (team-map-provenance#NFR-03): W2, a copy
    of orders' repository made at `orders-copy` before orders' document is edited. A scan passed
    in that omits orders gives orders reason 4 while its folder is on disk (the positive
    precondition); one that carries orders at `orders-copy` judges that folder, `unchanged`; the
    control, the workspace's own scan, gives orders' edit. A folder built from the row's text,
    or one the call scans for itself, would read the edit."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    shutil.copytree(ws / "orders", ws / "orders-copy")
    p_edit(ws)
    own = workspace.scan_workspace(ws, ws)
    billing = [repo for repo in own.repositories if repo.name == "billing"]
    without = dataclasses.replace(own, repositories=tuple(billing))
    elsewhere = dataclasses.replace(
        own,
        repositories=(*billing, workspace.Repository("orders", ws / "orders-copy")),
    )
    assert (ws / "orders" / ".git").is_dir()
    assert texts(judged(ws, scan=without)) == {
        "orders": no_folder("orders"),
        "billing": "unchanged",
    }
    assert texts(judged(ws, ("orders",), elsewhere)) == {"orders": "unchanged"}
    assert texts(judged(ws, ("orders",), own)) == {
        "orders": changed_since_read("orders", "orders/openapi.yaml (edited)")
    }


def test_the_specs_repository_is_never_a_service_and_its_map_file_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#AC-12 row 1 in the specs layout (team-map-provenance#NFR-03): M1
    written into the specs repository `specs`. `specs`, asked as a service, reads reason 4 though
    it is a repository directly inside the workspace, and orders `unchanged`. With a record the
    parser refuses planted in orders' entry, the reason names the map file as the run shows it,
    `specs/.ai/team-map.md`."""
    ws = copy_four_language(tmp_path)
    specs = specs_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(specs), "--write").code == 0
    assert texts(judged(ws, ("specs", "orders"))) == {
        "specs": no_folder("specs"),
        "orders": "unchanged",
    }
    lines = written(map_of(specs)).split("\n")
    line = inserted_after(lines, "service orders", "kit Bogus x")
    write(map_of(specs), "\n".join(lines))
    refused = block_refused(
        line, "an unknown record or column", "specs/.ai/team-map.md"
    )
    assert texts(judged(ws, ("orders",))) == {"orders": refused}


def test_a_row_names_a_folder_only_through_the_scan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-141 at the function level (team-map-provenance#NFR-03): W2, and
    `tmp_path/outside`, a git repository holding an OpenAPI document. A service named
    `../outside`, and one named `Orders`, the name of an existing folder in another case, each
    read reason 4, and no file under `outside` is opened; orders, the control, reads
    `unchanged` and its document is opened. A folder built from the row's text would find both
    (the second on a file system that ignores case)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    outside = tmp_path / "outside"
    write(outside / "openapi.yaml", _openapi("outside-api", "v1"))
    git_init(outside)
    block = workspace.find_team_map(ws)
    seen = opens_recorded(monkeypatch)
    assert texts(judged(ws, ("../outside", "Orders", "orders"), block=block)) == {
        "../outside": no_folder("../outside"),
        "Orders": no_folder("Orders"),
        "orders": "unchanged",
    }
    assert "openapi.yaml" in opened_under(seen, ws / "orders")
    assert opened_under(seen, outside) == set()


def test_a_service_with_a_folder_and_no_entry_reads_unknown_by_reason_5(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-83 at the function level (team-map-provenance#AC-12 row 5): W2
    with orders' entry deleted from the block by hand, and a repository `ledger` added after the
    write. Each reads `unknown`, naming the missing entry; billing reads `unchanged`."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    entry_removed(ws, "orders")
    plant_repository(ws, "ledger", {"AGENTS.md": "# ledger\n"})
    assert texts(judged(ws, ("orders", "billing", "ledger"))) == {
        "orders": "unknown: the provenance block has no entry for orders",
        "billing": "unchanged",
        "ledger": "unknown: the provenance block has no entry for ledger",
    }


def end_marker_deleted(ws: Path) -> None:
    lines = written(map_of(ws)).split("\n")
    lines.remove(provenance.END)
    write(map_of(ws), "\n".join(lines))


def orders_git_removed(ws: Path) -> None:
    _remove_tree(ws / "orders" / ".git")


def si_written(ws: Path, *flags: str) -> None:
    """`service-index --workspace <ws> --write [flags]`, which must exit 0; its output dropped."""
    code = main(["service-index", "--workspace", str(ws), "--write", *flags])
    assert code == 0


# Pairs of reasons that hold together (team-map-provenance#TC-85): the plants, and the reason
# that comes first in the Terms' order.
REASON_PAIRS = {
    "1 with 4": (
        planted(
            lambda ws: si_written(ws, "--in-agents-md"),
            lambda ws: _remove_tree(ws / "orders"),
        ),
        Reason.OLD_LAYOUT,
    ),
    "2 with 4": (planted(without_block, orders_git_removed), Reason.NO_BLOCK),
    "3 with 4": (
        planted(end_marker_deleted, orders_git_removed),
        Reason.BLOCK_UNREADABLE,
    ),
    "4 with 5": (
        planted(lambda ws: entry_removed(ws, "orders"), orders_git_removed),
        Reason.NO_FOLDER,
    ),
}


@pytest.mark.parametrize("pair", list(REASON_PAIRS))
def test_when_two_reasons_hold_the_earlier_in_the_terms_order_is_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], pair: str
) -> None:
    """team-map-provenance#TC-85 at the function level (team-map-provenance#AC-12,
    team-map-provenance#NFR-02): W2, then two reasons planted for orders at once: the way back
    and its folder removed; no block and its `.git` removed; the end marker deleted and its
    `.git` removed; its entry deleted and its `.git` removed. Orders reads the earlier reason;
    with reason 3 the line is the begin marker's (team-map-provenance#VF-06.1)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    begin = line_of(map_of(ws), provenance.BEGIN)
    plant, reason = REASON_PAIRS[pair]
    plant(ws)
    found = judged(ws, ("orders",))["orders"]
    assert (found.state, found.reason) == (UNKNOWN, reason)
    if reason is Reason.BLOCK_UNREADABLE:
        defect = "a begin marker of workspace-provenance with no end marker"
        assert found.text == block_refused(begin, defect)


def test_a_file_the_last_write_could_not_read_reads_unknown_by_reason_6_unopened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-82 at the function level (team-map-provenance#AC-12 row 4): W2's
    build with orders' document made no UTF-8 before its write, which exits 2. Positive
    precondition: orders' entry holds `unread openapi.yaml` and that file with no digest. Orders
    reads `unknown`, naming the file; the file, which the stamp holds no digest for, is never
    opened, while orders' rules file is (the recorder is not blind)."""
    ws = w2_before_its_write(tmp_path)
    write(ws / ORDERS_OPENAPI, f"{_openapi('orders-api', 'v1')}".encode() + b"\xff\n")
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 2
    entry = entry_of(ws, "orders")
    assert {"file openapi.yaml", "unread openapi.yaml"} <= set(entry), entry
    block = workspace.find_team_map(ws)
    seen = opens_recorded(monkeypatch)
    assert texts(judged(ws, block=block)) == {
        "orders": "unknown: the last service-index --write could not read orders/openapi.yaml",
        "billing": "unchanged",
    }
    opened = opened_under(seen, ws / "orders")
    assert "AGENTS.md" in opened and "openapi.yaml" not in opened, sorted(opened)


def unread_marked(ws: Path, mark: str, dropped: str | None = None) -> None:
    """A record `unread <mark>` added at the end of orders' entry by hand, and the `file` record
    of `dropped` taken out: the stamp a write makes when it cannot list that folder."""
    lines = written(map_of(ws)).split("\n")
    if dropped is not None:
        lines.remove(
            next(line for line in lines if line.startswith(f"file {dropped} "))
        )
    inserted_after(lines, "file schema.graphql", f"unread {mark}")
    write(map_of(ws), "\n".join(lines))


@pytest.mark.parametrize(
    ("plant", "verdict"),
    [
        (
            "a folder alone",
            "unknown: the last service-index --write could not read orders/clients",
        ),
        (
            "a folder beside an edit",
            changed_since_read(
                "orders", "orders/openapi.yaml (edited)", "orders/clients"
            ),
        ),
        (
            "a stamped file with a digest",
            "unknown: the last service-index --write could not read orders/openapi.yaml",
        ),
    ],
)
def test_a_source_file_under_a_path_the_stamp_marks_unread_waits_for_a_write(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    plant: str,
    verdict: str,
) -> None:
    """team-map-provenance#CH-04 (team-map-provenance#UC-01 A3): W2 with `unread clients` in
    orders' entry and no record under it, as a write that cannot list `orders/clients` leaves
    it, the folder listable again. `clients/js/package.json`, which the walk lists, is neither
    `appeared` nor `gone` and is never opened: orders reads reason 6, or, beside an edit of its
    document, `changed since read`. A third plant marks `openapi.yaml` unread while its record
    keeps its digest: that file is never opened either, nor read as gone."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    if plant == "a stamped file with a digest":
        unread_marked(ws, "openapi.yaml")
        waiting = "openapi.yaml"
    else:
        unread_marked(ws, "clients", dropped="clients/js/package.json")
        waiting = "clients/js/package.json"
    if plant == "a folder beside an edit":
        p_edit(ws)
    block = workspace.find_team_map(ws)
    seen = opens_recorded(monkeypatch)
    assert texts(judged(ws, block=block)) == {"orders": verdict, "billing": "unchanged"}
    opened = opened_under(seen, ws / "orders")
    assert "AGENTS.md" in opened and waiting not in opened, sorted(opened)


@pytest.mark.parametrize(
    ("mark", "verdict", "opened"),
    [
        ("clients", "orders/clients", {"AGENTS.md", "openapi.yaml"}),
        (".", "orders", set[str]()),
    ],
    ids=["a folder mark", "the folder itself"],
)
def test_a_stamped_file_with_a_digest_under_a_mark_that_covers_it_is_never_opened(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mark: str,
    verdict: str,
    opened: set[str],
) -> None:
    """team-map-provenance#CH-04 for a mark that covers a path without naming it: W2, then
    `unread clients` or `unread .` added to orders' entry by hand while every `file` record
    keeps its digest (a write drops the digest of a file under a mark, so only a hand edit makes
    such a block). Under `clients`, `clients/js/package.json` is edited on disk; under `.`,
    orders' document. Orders reads reason 6 for the mark and no edit is reported. The team map's
    block is found before the recorder starts, so that the search's own opens are not recorded:
    the files `verdicts` itself opens are the stamped ones outside the mark (orders' two other
    files under `clients`, none under `.`), and the positive precondition is that it does open
    billing's."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    unread_marked(ws, mark)
    edited = ws / (ORDERS_CLIENT if mark == "clients" else ORDERS_OPENAPI)
    write(edited, f"{written(edited)}\n")
    block = workspace.find_team_map(ws)
    seen = opens_recorded(monkeypatch)
    assert texts(judged(ws, block=block)) == {
        "orders": f"unknown: the last service-index --write could not read {verdict}",
        "billing": "unchanged",
    }
    assert opened_under(seen, ws / "billing"), sorted(seen)
    assert opened_under(seen, ws / "orders") == opened


@pytest.mark.parametrize(
    "folder", ["clients", "."], ids=["below orders", "orders itself"]
)
def test_a_folder_that_cannot_be_listed_now_reads_unknown_by_reason_7(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str
) -> None:
    """team-map-provenance#TC-80 at the function level (team-map-provenance#AC-12 row 2): W2
    (its stamp holds `clients/js/package.json` with a digest), then `orders/clients` made
    unlistable (mode 000), or `orders` itself (mode 0o111, so the scan still finds its `.git`).
    Orders reads `unknown`, naming the folder, and no stamped file under it is read as gone.
    Skipped and counted where the folder can still be listed (Windows, root)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    blocked = ws / "orders" / folder
    try:
        if folder == ".":
            refused = _made_unlistable_but_passable(blocked)
        else:
            refused = _made_unlistable(blocked)
        if not refused:
            pytest.skip(
                "an unlistable folder can still be listed here: counted, never a pass"
            )
        found = texts(judged(ws))
    finally:
        blocked.chmod(stat.S_IRWXU)
    shown = Path("orders", folder).as_posix()
    assert found == {
        "orders": f"unknown: {shown} cannot be listed now",
        "billing": "unchanged",
    }


def test_no_service_to_judge_scans_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#NFR-03: `verdicts` asked to judge no service answers `{}` and scans
    nothing. W2 with the team map's block found first, then the workspace folder made passable
    but not listable (mode 0o111), where a scan is refused with could not measure (the positive
    precondition). Skipped and counted where the folder can still be listed (Windows, root)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    block = workspace.find_team_map(ws)
    saved = ws.stat().st_mode
    try:
        if not _made_unlistable_but_passable(ws):
            pytest.skip(
                "an unlistable folder can still be listed here: counted, never a pass"
            )
        with pytest.raises(spec_tables.CouldNotMeasure):
            workspace.scan_workspace(ws, block.tracked_location)
        found = judged(ws, (), block=block)
    finally:
        ws.chmod(saved)
    assert found == {}


@pytest.mark.parametrize(
    "plant", ["mode 000", "named pipe", "link out of the workspace"]
)
def test_a_read_file_that_cannot_be_read_now_reads_unknown_by_reason_8(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    plant: str,
) -> None:
    """team-map-provenance#TC-81 and team-map-provenance#TC-142 at the function level
    (team-map-provenance#AC-12 row 3, team-map-provenance#NFR-03): W2, then orders' document
    made unreadable (mode 000), replaced by a named pipe, or replaced by a file link to a copy
    of its bytes outside the workspace. Orders reads `unknown`, naming the file, and the call
    ends within the bound; the pipe and the outside copy are never opened, which a call that
    opened the pipe or followed the link would (it would hang, or read `unchanged`). Each plant
    is skipped and counted where the system cannot make it."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    target = ws / ORDERS_OPENAPI
    pipes: list[Path] = []
    kept = tmp_path / "outside" / "openapi.yaml"
    if plant == "named pipe":
        pipes.append(piped(target))
    elif plant == "link out of the workspace":
        write(kept, target.read_bytes())
        target.unlink()
        try:
            target.symlink_to(kept)
        except OSError as error:
            pytest.skip(f"no file links here ({type(error).__name__}): counted")
    block = workspace.find_team_map(ws)
    seen = opens_recorded(monkeypatch)
    try:
        if plant == "mode 000" and not _made_unreadable(target):
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        found = texts(bounded(lambda: judged(ws, block=block), pipes))
    finally:
        if plant == "mode 000":
            target.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert found == {
        "orders": "unknown: orders/openapi.yaml cannot be read now",
        "billing": "unchanged",
    }
    opened = {opened_key(each) for each in seen}
    assert opened_key(ws / ORDERS_AGENTS) in opened, sorted(opened)
    if plant != "mode 000":
        assert not {opened_key(kept), opened_key(target)} & opened, sorted(opened)


def test_a_measured_difference_outranks_a_file_that_cannot_be_read_now(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-70 at the function level (team-map-provenance#AC-07 row 6): W2's
    build with a root `orders/README.md` before its write, so the stamp holds its digest; then
    orders' document edited and the README made unreadable (mode 000). Orders reads `changed
    since read`, naming the edit and then the file it could not read. Skipped and counted where
    a mode-000 file can still be read (Windows, root)."""
    ws = w2_before_its_write(tmp_path)
    write(ws / "orders" / "README.md", "# orders\n")
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    assert any(
        line.startswith("file README.md sha256:") for line in entry_of(ws, "orders")
    )
    p_edit(ws)
    target = ws / "orders" / "README.md"
    try:
        if not _made_unreadable(target):
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        found = texts(judged(ws))
    finally:
        target.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert found == {
        "orders": changed_since_read(
            "orders", "orders/openapi.yaml (edited)", "orders/README.md"
        ),
        "billing": "unchanged",
    }


def test_a_service_with_no_source_file_reads_unknown_by_reason_9_until_one_appears(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-84 at the function level (team-map-provenance#AC-12 row 6): W2's
    build with every file of orders replaced by one `notes.txt` before its write. Positive
    precondition: the block holds `service orders` and no `file` record under it. Orders reads
    `unknown`, nothing to compare; the control, `orders/AGENTS.md` added, reads `changed since
    read`, the file `appeared`."""
    ws = w2_before_its_write(tmp_path)
    for child in (ws / "orders").iterdir():
        if child.is_dir() and child.name != ".git":
            _remove_tree(child)
        elif child.is_file():
            child.unlink()
    write(ws / "orders" / "notes.txt", "notes\n")
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    entry = entry_of(ws, "orders")
    assert entry[:1] == ["service orders"], entry
    assert not [line for line in entry if line.startswith("file ")], entry
    assert texts(judged(ws, ("orders",))) == {
        "orders": "unknown: no source file of orders to compare: neither the block nor "
        "the folder lists one"
    }
    write(ws / ORDERS_AGENTS, "# orders\n")
    assert texts(judged(ws, ("orders",))) == {
        "orders": changed_since_read("orders", "orders/AGENTS.md (appeared)")
    }


def test_the_verdicts_open_only_the_stamped_read_files_of_the_services_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-138, team-map-provenance#TC-139 and team-map-provenance#TC-86 at
    the function level (team-map-provenance#NFR-03, team-map-provenance#AC-13): W2,
    `orders/api/admin.openapi.yaml` added, and `orders/dist/openapi.yaml` made on disk in a
    folder the walk never enters, with a record of it and its digest added to orders' entry by
    hand. A call-through recorder on `io.open` and `builtins.open` (replaces code, to prove a
    guard bites: what is opened is the subject). Judging orders alone opens nothing under
    billing, and under orders only stamped read files, its document among them (the positive
    precondition): never the file that appeared, the files counted by name, or the recorded path
    the walk does not find, which reads as gone. The control, both services judged, opens each of
    billing's read files, so the recorder can see them. Nothing under the workspace changes."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    admin_added(ws)
    dist = ws / "orders" / "dist" / "openapi.yaml"
    write(dist, _openapi("orders-dist", "v1"))
    edit(
        map_of(ws),
        "file openapi.yaml ",
        f"file dist/openapi.yaml {digest_of(dist.read_bytes())}\nfile openapi.yaml ",
    )
    before = snapshot(ws)
    block = workspace.find_team_map(ws)
    seen = opens_recorded(monkeypatch)
    assert texts(judged(ws, ("orders",), block=block)) == {
        "orders": changed_since_read(
            "orders",
            "orders/api/admin.openapi.yaml (appeared), orders/dist/openapi.yaml (gone)",
        )
    }
    assert opened_under(seen, ws / "billing") == set()
    orders = opened_under(seen, ws / "orders")
    assert "openapi.yaml" in orders and orders <= W2_READ_FILES["orders"], sorted(
        orders
    )
    seen.clear()
    judged(ws, block=block)
    assert opened_under(seen, ws / "billing") == W2_READ_FILES["billing"]
    assert opened_under(seen, ws / "orders") <= W2_READ_FILES["orders"]
    assert snapshot(ws) == before


def test_the_verdicts_run_nothing_a_service_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-140 at the function level (team-map-provenance#NFR-03, as
    freshness-shared-branch#NFR-02 changed it): W2's build with a root `orders/Makefile` whose
    `test` target would leave a marker file if run, written once. Positive precondition: the
    Makefile is a stamped read file, and judging opens it. Judging both services starts git alone,
    only with the commands that read a repository (`not_reading`), and leaves no marker; the
    control, a write, starts git with others (it asks about the tracked location), so the check is
    not blind."""
    ws = w2_before_its_write(tmp_path)
    marker = tmp_path / "EXECUTED"
    write(ws / "orders" / "Makefile", f"test:\n\ttouch {marker.as_posix()}\n")
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    assert any(
        line.startswith("file Makefile sha256:") for line in entry_of(ws, "orders")
    )
    block = workspace.find_team_map(ws)
    starts = starts_recorded(monkeypatch)
    seen = opens_recorded(monkeypatch)
    assert texts(judged(ws, block=block)) == dict.fromkeys(W2_SERVICES, "unchanged")
    assert "Makefile" in opened_under(seen, ws / "orders")
    assert starts and not_reading(starts) == []
    assert not marker.exists()
    assert si(capsys, ws, "--write").code == 0
    assert not_reading(starts)


def modules_under(folder: Path) -> set[str]:
    """The names of the modules in `sys.modules` whose file lies under `folder`."""
    root = Path(opened_key(folder))
    found: set[str] = set()
    for name, module in list(sys.modules.items()):
        file = getattr(module, "__file__", None)
        if isinstance(file, str) and root in Path(opened_key(Path(file))).parents:
            found.add(name)
    return found


def test_the_verdicts_import_nothing_a_service_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-140 at the function level (team-map-provenance#NFR-03), its
    imported half: W2's build with a root `orders/setup.py` and `orders/conftest.py`, whose
    first lines leave a marker file outside the service when the file is run or imported,
    written once. Positive control: a copy of `setup.py` run with `runpy` and a copy of
    `conftest.py` imported, from a scratch folder, each leave their marker, and the import shows
    in `sys.modules` under that folder; the markers are then removed. Judging both services
    leaves no module whose file lies under the workspace and no marker."""
    ws = w2_before_its_write(tmp_path)
    scratch = tmp_path / "scratch"
    markers = {name: tmp_path / f"RAN-{name}" for name in ("setup.py", "conftest.py")}
    for name, marker in markers.items():
        plant = f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\n"
        write(ws / "orders" / name, plant)
        write(scratch / name, plant)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    runpy.run_path(str(scratch / "setup.py"))
    spec = importlib.util.spec_from_file_location("planted", scratch / "conftest.py")
    assert spec is not None and spec.loader is not None
    sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(sys.modules[spec.name])
        assert modules_under(scratch) == {spec.name}
    finally:
        del sys.modules[spec.name]
    assert all(marker.exists() for marker in markers.values())
    for marker in markers.values():
        marker.unlink()
    block = workspace.find_team_map(ws)
    assert texts(judged(ws, block=block)) == dict.fromkeys(W2_SERVICES, "unchanged")
    assert modules_under(ws) == set()
    assert not any(marker.exists() for marker in markers.values())


@pytest.mark.parametrize(
    ("module", "name"),
    [
        (service_index, "_walk"),
        (service_index, "stamp_digest"),
        (service_index, "parts_digest"),
        (provenance, "compare"),
    ],
    ids=["the walk", "the digest", "the parts digest", "the comparison"],
)
def test_a_failure_that_maps_to_no_reason_leaves_verdicts(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    module: object,
    name: str,
) -> None:
    """team-map-provenance#TC-135 at the function level (team-map-provenance#NFR-02): W2, its
    verdicts first computed as `unchanged` (the positive precondition: the call answers on this
    workspace). Then the walk, the stamp's digest of a file's bytes (reached by W2's OpenAPI
    document and `.proto` file), its digest of a file's parts (reached by W2's `AGENTS.md`,
    `README.md` and `package.json`: team-map-provenance#CH-39) or the comparison is replaced by
    one that raises `RuntimeError`, which maps to no reason for `unknown`: the error leaves
    `verdicts`, so no defect of the kit reads as `unchanged` or as any other verdict."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    assert texts(judged(ws)) == dict.fromkeys(W2_SERVICES, "unchanged")

    def failing(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("planted")

    # Replaces code, to prove a guard bites: that only the failures that map to a reason are
    # caught, so an unexpected one ends the run as could not measure.
    monkeypatch.setattr(module, name, failing)
    with pytest.raises(RuntimeError, match="planted"):
        judged(ws)


@pytest.mark.parametrize("plant", ["mode 000", "link out of the workspace"])
def test_a_refusal_of_the_map_file_that_names_no_line_leaves_verdicts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#NFR-02: a refusal of the map file that names no line is no defect of
    the block at a line (reason 3 names one): it leaves `verdicts` and the lookup's caller
    reports could not measure, never a verdict. W2 with the team map's block found first, then
    the map file made mode 000, or replaced by a link to a copy of it outside the workspace,
    which the guard refuses. Each plant is skipped and counted where the system cannot make it
    (a mode-000 file that can still be read: root, Windows; no file links)."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    block = workspace.find_team_map(ws)
    target = map_of(ws)
    saved = target.stat().st_mode
    try:
        if plant == "mode 000" and not _made_unreadable(target):
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        if plant == "link out of the workspace":
            kept = tmp_path / "outside" / target.name
            write(kept, target.read_bytes())
            target.unlink()
            try:
                target.symlink_to(kept)
            except OSError as error:
                pytest.skip(f"no file links here ({type(error).__name__}): counted")
        with pytest.raises(spec_tables.CouldNotMeasure) as refused:
            judged(ws, block=block)
        assert refused.value.line is None, refused.value
    finally:
        if plant == "mode 000":
            target.chmod(saved)


def extra_checkout(tracked: Path, place: Path) -> workspace.MarkedBlock:
    """Everything of the team project `tracked` committed and checked out once more at `place`, a
    linked worktree, in which no service is cloned; the map's block there."""
    git_done(tracked, "add", "-A")
    assert git_exit(tracked, *FIRST_COMMIT) == 0
    git_done(tracked, "worktree", "add", "-q", "-b", "second", str(place))
    return workspace.marked_blocks(place, map_of(place), workspace.TEAM_MAP)[0]


@pytest.mark.parametrize("place", ["inside the project", "outside it"])
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_the_map_of_an_extra_checkout_is_judged_with_the_services_of_the_main_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, place: str
) -> None:
    """`verdicts` with `map_folder`: the map file is read in the folder of its own, a worktree of
    the team project, and the services are looked for where the main checkout has them. Without it
    a map outside the services' folder is refused, as before. What proves that this copy of the map
    is the one read: orders' entry taken out of it alone, and a damaged line of its block, which is
    named from its own folder."""
    ws = w2_before_its_write(tmp_path)
    tracked = ws
    if layout == "specs":
        for name in (".git", ".ai"):
            _remove_tree(ws / name)
        tracked = specs_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert run.code == 0, run.out
    extra = tmp_path / "second"
    if place == "inside the project":
        extra = tracked / ".worktrees" / "second"
    block = extra_checkout(tracked, extra)
    scan = service_index.service_scan(ws, tracked)

    def seen() -> dict[str, str]:
        return texts(
            service_index.verdicts(ws, block, W2_SERVICES, scan, map_folder=extra)
        )

    if place == "outside it":
        with pytest.raises(spec_tables.CouldNotMeasure, match="outside the workspace"):
            judged(ws, scan=scan, block=block)
    else:
        assert texts(judged(ws, scan=scan, block=block)) == seen()
    assert seen() == dict.fromkeys(W2_SERVICES, "unchanged")
    p_edit(ws)
    assert "orders/openapi.yaml (edited)" in seen()["orders"]
    entry_removed(extra, "orders")
    assert seen()["orders"] != texts(judged(ws))["orders"]
    assert seen()["billing"] == "unchanged"
    number = line_of(map_of(extra), "service billing")
    edit(map_of(extra), "service billing", "servise billing")
    refused = block_refused(number, provenance.UNKNOWN_RECORD)
    assert seen() == dict.fromkeys(W2_SERVICES, refused)


def test_a_source_file_named_outside_ascii_or_with_a_line_break_is_compared_by_its_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#NFR-12's two hard names at the verdict: W2's build with two `.proto`
    files in `orders/api/`, one named with an e with an acute accent and one with a line break
    (skipped and counted where the system cannot make such a name), written once. Orders reads
    `unchanged`, so the stamp and the walk name each file alike. Then the first edited and the
    second deleted: orders names both, by their escaped paths."""
    ws = w2_before_its_write(tmp_path)
    proto = 'syntax = "proto3";\n\npackage orders;\n'
    write(ws / "orders" / "api" / f"caf{chr(0xE9)}.proto", proto)
    try:
        write(ws / "orders" / "api" / "line\nbreak.proto", proto)
    except OSError as error:
        pytest.skip(
            f"no line break in a file name here ({type(error).__name__}): counted"
        )
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    assert texts(judged(ws)) == dict.fromkeys(W2_SERVICES, "unchanged")
    (accented,) = [
        name for name in os.listdir(ws / "orders" / "api") if name.startswith("caf")
    ]
    write(ws / "orders" / "api" / accented, f"{proto}// edited\n")
    (ws / "orders" / "api" / "line\nbreak.proto").unlink()
    found = judged(ws)["orders"].clone
    assert (found.state, found.changes) == (
        provenance.State.CHANGED,
        (
            provenance.ChangedFile(
                provenance.escape(f"api/{accented}"), provenance.Change.EDITED
            ),
            provenance.ChangedFile("api/line%0Abreak.proto", provenance.Change.GONE),
        ),
    )


# --- team-project-collaboration T5: team setup, the Clone URL column and the team block --------
#
# A team folder of two service repositories with TC-01's remotes, one of each form, made here;
# the parent layout's `.gitignore` is step 1's. The expected Clone URLs are the remotes the case
# sets, never values read back from the map.

ORDERS_REMOTE = "https://example.test/team/orders.git"
BILLING_REMOTE = "git@example.test:team/billing.git"
TEAM_REMOTES: dict[str, tuple[tuple[str, str], ...]] = {
    "orders": (("origin", ORDERS_REMOTE),),
    "billing": (("origin", BILLING_REMOTE),),
}
TEAM_BLOCK = "team-block"
LISTED_SECTION = "listed for the team"
# The map a write of the series tip made of the four-language fixture, before team setup, its
# billing Owner typed by the team (TC-28), and release 1.3.0's own table parser (TC-29).
EARLIER_MAP = REPO_ROOT / "tests" / "fixtures" / "earlier-map"
RELEASE_1_3_0_PARSER = (
    REPO_ROOT / "tests" / "fixtures" / "release-1.3.0" / "spec_tables.py"
)


def team_folder(
    tmp_path: Path,
    remotes: Mapping[str, Sequence[tuple[str, str]]] = TEAM_REMOTES,
) -> Path:
    """`tmp_path/team`, no repository, holding a git repository per entry of `remotes`, each
    with the remotes named."""
    ws = tmp_path / "team"
    for name, named in remotes.items():
        git_init(ws / name)
        for remote, address in named:
            assert git_exit(ws / name, "remote", "add", remote, address) == 0
    return ws


def si_all(
    capsys: pytest.CaptureFixture[str], ws: Path, *flags: str
) -> tuple[Run, str]:
    """`si`, with what the run printed on stderr too."""
    code = main(["service-index", "--workspace", str(ws), *flags])
    captured = capsys.readouterr()
    return Run(code, captured.out), captured.err


def team_block_of(folder: Path) -> list[str]:
    """The team block of `folder`'s `CLAUDE.md`, its markers included."""
    return block_lines(written(folder / "CLAUDE.md"), TEAM_BLOCK)


def clone_cell(row: spec_tables.TeamMapRow) -> str:
    return dict(row.cells)["Clone URL"]


def kit_file(folder: Path, release: str, packs: str = '["core"]') -> None:
    write(folder / ".ai" / "team-kit.toml", f'release = "{release}"\npacks = {packs}\n')


def own_release() -> str:
    release = team_project.installed_release()
    assert release is not None, "the kit could not read its own release"
    return release


def test_team_setup_writes_each_clone_url_last_and_the_team_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-01: after step 1's `git init` and `.gitignore`, a write
    leaves both services ignored, a row each whose last cell is its remote, and the parent
    `CLAUDE.md` holding a team block with the `## Team map` heading."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    assert git_exit(ws, "check-ignore", "orders", "billing") == 0
    rows = rows_of(written(map_of(ws)))
    assert sorted(rows) == ["billing", "orders"]
    assert {name: row.cells[-1] for name, row in rows.items()} == {
        "orders": ("Clone URL", ORDERS_REMOTE),
        "billing": ("Clone URL", BILLING_REMOTE),
    }
    assert "## Team map" in team_block_of(ws)


def test_the_dry_run_writes_nothing_and_names_the_column_and_the_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-02: before any write, the dry run exits 0, every file is
    byte-identical after it, and what it proposes names the Clone URL column and the team
    block."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    before = snapshot(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert snapshot(ws) == before
    added = run_section(run, "this release adds")
    assert any("Clone URL" in line for line in added), added
    assert any(TEAM_BLOCK in line for line in added), added
    assert any(
        line.startswith("+<!-- lemmi-ai-kit:begin team-block") for line in run.lines
    )


@pytest.mark.parametrize("nested", ["a repository", "a plain folder"])
def test_a_repository_one_level_deeper_is_named_and_a_plain_folder_is_not(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], nested: str
) -> None:
    """team-project-collaboration#TC-16, and its guard team-project-collaboration#TC-17: a git
    repository at `group/billing` is named as nested with its fix, exits 0 and gets no row; a
    folder `group/notes` holding no `.git` gets no such line."""
    ws = team_folder(tmp_path, {"orders": TEAM_REMOTES["orders"]})
    parent_layout(ws)
    if nested == "a repository":
        git_init(ws / "group" / "billing")
    else:
        (ws / "group" / "notes").mkdir(parents=True)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    named = [line for line in run.lines if line.startswith("not indexed: nested")]
    if nested == "a repository":
        assert len(named) == 1, run.out
        assert named[0].startswith("not indexed: nested (group/billing)"), named
        assert (
            "if it is a service, clone it directly into the team folder" in named[0]
        ), named
    else:
        assert named == [], run.out
    assert sorted(rows_of(run.out)) == ["orders"]


# An empty first commit, which a worktree needs, by no real person.
FIRST_COMMIT = (
    *("-c", "user.name=a", "-c", "user.email=a@example.test"),
    *("-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "first"),
)


def test_worktrees_are_counted_and_a_repository_among_them_is_still_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team-status-repairs task: three worktrees of orders and one of billing in one folder
    give one line with their counts and no advice. Among them a clone of its own and a worktree
    of a repository outside the workspace may be a service left out, so both are named, in one
    line with the fix."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    outside = tmp_path / "elsewhere"
    git_init(outside)
    for clone, copies in ((ws / "orders", 3), (ws / "billing", 1), (outside, 1)):
        assert git_exit(clone, *FIRST_COMMIT) == 0
        for number in range(copies):
            place = ws / "copies" / f"{clone.name}-{number}"
            branch = f"copy-{number}"
            added = git_exit(clone, "worktree", "add", "-q", "-b", branch, str(place))
            assert added == 0
    git_init(ws / "copies" / "catalog")
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, run.out
    assert [line for line in run.lines if line.startswith("not indexed: nested")] == [
        "not indexed: nested (copies): 2 repositories: catalog, elsewhere-0: if one is a "
        "service, clone it directly into the team folder",
        "not indexed: nested (copies): worktrees: 1 of billing, 3 of orders",
    ], run.out


@pytest.mark.parametrize(
    ("case", "remotes", "cell"),
    [
        ("TC-24", (), "-"),
        (
            "TC-25",
            (("upstream", ORDERS_REMOTE), ("fork", BILLING_REMOTE)),
            "-",
        ),
        (
            "TC-163",
            (("upstream", "https://bot:secret@example.test/team/orders.git"),),
            ORDERS_REMOTE,
        ),
        ("TC-188", (("origin", "/srv/repos/x.git"),), "-"),
    ],
    ids=["no-remote", "two-remotes-no-origin", "one-remote-not-origin", "local-origin"],
)
def test_the_clone_url_is_the_cleaned_remote_or_listed_as_none(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    remotes: tuple[tuple[str, str], ...],
    cell: str,
) -> None:
    """team-project-collaboration#TC-24, team-project-collaboration#TC-25,
    team-project-collaboration#TC-163 and team-project-collaboration#TC-188: no remote, two
    remotes and none named `origin`, and an `origin` that is a local path each leave the cell
    `-` and list the service as having no clone URL; the one remote of a service with no
    `origin` fills the cell, cleaned of its user information."""
    ws = team_folder(tmp_path, {"orders": remotes})
    parent_layout(ws)
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 0, (case, run.out)
    assert clone_cell(rows_of(run.out)["orders"]) == cell, (case, run.out)
    listed = run_section(run, LISTED_SECTION)
    none = [
        line for line in listed if line.startswith("orders/.git/config: no clone URL")
    ]
    assert len(none) == (1 if cell == "-" else 0), (case, listed)
    assert "secret" not in run.out


def test_a_credential_in_a_remote_is_written_nowhere_and_printed_nowhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-26: orders' https remote carries a user and a token, and
    billing's http remote a user and a password (positive precondition: the token is in
    orders' `.git/config`). The orders cell is the URL without them and the billing cell `-`,
    listed with its reason; after the write, `git grep` over the team project's index finds
    neither, and neither run printed them."""
    ws = team_folder(
        tmp_path,
        {
            "orders": (("origin", "https://alice:tok123@example.test/t/orders.git"),),
            "billing": (("origin", "http://alice:pw@example.test/t/billing.git"),),
        },
    )
    parent_layout(ws)
    assert "tok123" in written(ws / "orders" / ".git" / "config")
    dry, dry_err = si_all(capsys, ws, "--tracked-location", str(ws))
    assert dry.code == 0, dry.out
    run, run_err = si_all(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    rows = rows_of(written(map_of(ws)))
    assert clone_cell(rows["orders"]) == "https://example.test/t/orders.git"
    assert clone_cell(rows["billing"]) == "-"
    listed = run_section(dry, LISTED_SECTION)
    assert any(
        line.startswith("billing/.git/config: no clone URL: ") for line in listed
    ), listed
    assert git_exit(ws, "add", "-A") == 0
    assert git_exit(ws, "grep", "--cached", "-q", "-e", "tok123", "-e", "alice") == 1
    for printed in (dry.out, dry_err, run.out, run_err):
        for secret in ("tok123", "alice", "pw@"):
            assert secret not in printed, (secret, printed)


def test_a_token_in_a_remotes_query_is_written_nowhere_and_printed_nowhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """As TC-26, with the token in the query of orders' https remote, where no user information
    can be cut off: the cell is `-`, the remote is listed with its file, and neither the map
    file nor any line of the dry run or of the write holds the token."""
    ws = team_folder(
        tmp_path,
        {
            "orders": (
                ("origin", "https://example.test/t/orders.git?private_token=tok456"),
            )
        },
    )
    parent_layout(ws)
    assert "tok456" in written(ws / "orders" / ".git" / "config")
    dry, dry_err = si_all(capsys, ws, "--tracked-location", str(ws))
    run, run_err = si_all(capsys, ws, "--tracked-location", str(ws), "--write")
    assert (dry.code, run.code) == (0, 0), dry.out + run.out
    assert clone_cell(rows_of(written(map_of(ws)))["orders"]) == "-"
    listed = run_section(dry, LISTED_SECTION)
    assert any(
        line.startswith("orders/.git/config: no clone URL: ") for line in listed
    ), listed
    for text in (dry.out, dry_err, run.out, run_err, written(map_of(ws))):
        assert "tok456" not in text, text


@pytest.mark.parametrize("plant", ["a folder", "a line that does not parse"])
def test_a_git_config_that_cannot_be_read_leaves_the_cell_empty_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-project-collaboration#TC-27: billing's `.git/config` replaced by a folder, and
    separately given a line that does not parse. The cell stays `-`, the file is listed as a
    source the run could not read, and the run exits 2."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    config = ws / "billing" / ".git" / "config"
    if plant == "a folder":
        config.unlink()
        config.mkdir()
    else:
        with config.open("a", encoding="utf-8") as appended:
            appended.write("%% not git configuration\n")
    run = si(capsys, ws, "--tracked-location", str(ws))
    assert run.code == 2, run.out
    assert clone_cell(rows_of(run.out)["billing"]) == "-"
    unread = run_section(run, NOT_READ_SECTION)
    assert any(line.startswith("billing/.git/config") for line in unread), unread
    assert clone_cell(rows_of(run.out)["orders"]) == ORDERS_REMOTE


def test_a_map_an_earlier_release_wrote_is_shown_what_this_release_adds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-28: the four-language workspace with the map file and the
    `AGENTS.md` the series tip's writer made, billing's Owner typed by the team. The dry run
    lists, before any write, the Clone URL column, the team block, the `Team kit:` line and
    `.ai/team-kit.toml`; after the write the Owner cell still reads `payments-team`."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    for name in (MAP_FILE.as_posix(), "AGENTS.md"):
        write(ws / name, (EARLIER_MAP / name).read_bytes())
    assert "| Clone URL |" not in written(map_of(ws))
    before = snapshot(ws)
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    assert snapshot(ws) == before
    added = run_section(dry, "this release adds")
    for named in ("Clone URL", TEAM_BLOCK, "Team kit:", ".ai/team-kit.toml"):
        assert any(named in line for line in added), (named, added)
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert rows_of(written(map_of(ws)))["billing"].owner == "payments-team"


def test_release_1_3_0s_parser_reads_a_map_this_release_wrote(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-project-collaboration#TC-29: a map this release wrote, its Clone URL column and a
    monorepo row `apps/web` (written here in the writer's form until the monorepo rows are
    built), read by the committed copy of release 1.3.0's table parser: every row is read and
    no parse error is raised."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    path = map_of(ws)
    last = table_lines(written(path))[-1]
    edit(path, f"{last}\n", f"{last}\n| apps/web | - | - | - | - | - | - | - |\n")
    spec = importlib.util.spec_from_file_location(
        "spec_tables_1_3_0", RELEASE_1_3_0_PARSER
    )
    assert spec is not None and spec.loader is not None
    old = importlib.util.module_from_spec(spec)
    # Process state: a dataclass reads its module from `sys.modules` while it is made.
    monkeypatch.setitem(sys.modules, spec.name, old)
    # A `__pycache__` beside the fixture would be a file more to each later run over it.
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    spec.loader.exec_module(old)
    document = old.parse_document(path, written(path))
    texts = [line.text for line in document.lines]
    begin = next(at for at, text in enumerate(texts) if text.startswith(TEAM_MAP_BEGIN))
    end = texts.index(TEAM_MAP_END)
    columns, rows = old.read_team_map_table(
        path, document.lines[begin + 1 : end], begin + 1
    )
    assert columns[-1] == "Clone URL", columns
    assert [row.service for row in rows] == ["billing", "orders", "apps/web"]
    assert dict(rows[1].cells)["Clone URL"] == ORDERS_REMOTE


def test_the_team_block_holds_its_parts_in_order_and_no_machine_path(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-36: composed from a team project with a one-line
    `.ai/team-rules.md` and a team kit file, the block holds the `## Team map` heading, the Spec
    location line, the lookup command as an instruction the reader fills in, the line that keeps
    a service with no `.ai/` from getting one, the `Team kit:` line and the rule, in that order,
    and no line a `checks.PATH_PATTERNS` pattern matches, which one of them is first shown to match, and no `${`: a `CLAUDE.md` is never substituted,
    so a variable would reach the session unset. The command the lookup shows runs the kit's
    Python module, never `team-map` as a program of its own (CH-50)."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    write(ws / ".ai" / "team-rules.md", "Ask the lead before you change billing.\n")
    kit_file(ws, own_release())
    composed = service_index.composed_team_block(
        ws, ws, ["billing", "orders"], team_project.read_team_kit(ws)
    )
    assert composed.over is None, composed.over
    block = list(composed.lines)
    assert not [line for line in block if "${" in line], block
    order = [
        block.index("## Team map"),
        block.index(PARENT_LOCATION),
        next(at for at, line in enumerate(block) if "team-map --workspace" in line),
        block.index(service_index.AI_FOLDER_LINE),
        block.index(f"Team kit: {own_release()}, packs core"),
        block.index("Ask the lead before you change billing."),
    ]
    assert order == sorted(order) and len(set(order)) == len(order), block
    spans = re.findall(r"`([^`]+)`", block[order[2]])
    (command,) = [span for span in spans if "--workspace" in span]
    assert command.split()[:4] == ["python", "-m", "lemmi_ai_kit", "team-map"], command
    planted = (
        "/" + "Users" + "/someone/team"
    )  # built from parts: the hygiene scan refuses one
    assert any(pattern.search(planted) for pattern in checks.PATH_PATTERNS)
    assert not [
        line
        for line in block
        if any(pattern.search(line) for pattern in checks.PATH_PATTERNS)
    ], block


def rules_sized(base: Sequence[str], lines: int, size: int) -> str:
    """`.ai/team-rules.md` such that the team block, `base` with a one-line rules file `x`, is
    `lines` lines and `size` bytes, each line ended by a line feed, markers included."""
    fixed_lines = len(base) - 1
    fixed_bytes = sum(len(line.encode()) + 1 for line in base) - len(b"x\n")
    count = lines - fixed_lines
    last = size - fixed_bytes - 2 * (count - 1) - 1
    assert count >= 1 and last >= 1, (count, last)
    return "r\n" * (count - 1) + "y" * last + "\n"


@pytest.mark.parametrize(
    ("case", "lines", "size", "code"),
    [
        ("TC-38", 40, 4000, 0),
        ("TC-39", 41, 4000, 2),
        ("TC-40", 40, 4001, 2),
    ],
)
def test_a_team_block_over_its_limit_is_refused_and_nothing_written(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    lines: int,
    size: int,
    code: int,
) -> None:
    """team-project-collaboration#TC-38, team-project-collaboration#TC-39 and
    team-project-collaboration#TC-40: a block of exactly 40 lines and 4,000 bytes is written;
    one line more, or one byte more, stops the write with exit 2, the line naming both numbers,
    and `CLAUDE.md` stays byte for byte."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    rules = ws / ".ai" / "team-rules.md"
    write(rules, "x\n")
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    base = team_block_of(ws)
    write(rules, rules_sized(base, lines, size))
    before = (ws / "CLAUDE.md").read_bytes()
    run = si(capsys, ws, "--write")
    assert run.code == code, (case, run.out)
    if code == 0:
        block = team_block_of(ws)
        assert len(block) == 40, case
        assert sum(len(line.encode()) + 1 for line in block) == 4000, case
        return
    assert (ws / "CLAUDE.md").read_bytes() == before
    said = [line for line in run.lines if f"{lines:,} lines" in line]
    assert said, run.out
    assert f"{size:,} bytes" in said[0] and "40 lines" in said[0], said
    assert "4,000 bytes" in said[0], said


def claude_diff(run: Run) -> list[str]:
    """The dry run's diff of `CLAUDE.md`: from its `---` header to the blank line after it."""
    start = next(
        at for at, line in enumerate(run.lines) if line.startswith("--- CLAUDE.md")
    )
    end = run.lines.index("", start)
    return run.lines[start:end]


def test_a_team_written_claude_md_keeps_its_text_and_takes_only_the_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-41 and team-project-collaboration#TC-42: a `CLAUDE.md` the
    team wrote, 12 lines of its own and no kit block. The dry run's diff adds only the marked
    block and takes nothing out; after the write the 12 lines are byte for byte as they were
    and the block sits between its markers; a second write with no source changed leaves the
    file byte for byte."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    own = "".join(f"Team line {number}, the team's own.\n" for number in range(1, 13))
    write(ws / "CLAUDE.md", own)
    dry = si(capsys, ws, "--tracked-location", str(ws))
    assert dry.code == 0, dry.out
    diff = claude_diff(dry)
    assert not [line for line in diff[2:] if line.startswith("-")], diff
    added = [line[1:] for line in diff[2:] if line.startswith("+")]
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    text = written(ws / "CLAUDE.md")
    assert text.endswith(own), text
    block = team_block_of(ws)
    assert added == [*block, ""], added
    first = (ws / "CLAUDE.md").read_bytes()
    assert si(capsys, ws, "--write").code == 0
    assert (ws / "CLAUDE.md").read_bytes() == first


@pytest.mark.parametrize("release", ["0.0.1", "the installed one"])
def test_every_run_prints_the_release_line_status_prints(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], release: str
) -> None:
    """team-project-collaboration#TC-89 and team-project-collaboration#TC-160: a dry run prints
    the release lines `team-project status` prints, `differs` for 0.0.1 and `match` for the
    installed release, and its exit code stays 0: the check is report-only. A second run, which
    stops because `.ai/team-rules.md` cannot be read (a folder at its path), prints the same
    lines, and its exit code is the stop's own 2."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    kit_file(ws, own_release() if release == "the installed one" else release)
    assert main(["team-project", "status", "--project", str(ws)]) in (0, 1)
    status = [
        line
        for line in capsys.readouterr().out.splitlines()
        if line.startswith(("release:", "packs:"))
    ]
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    printed = [line for line in dry.lines if line.startswith(("release:", "packs:"))]
    assert printed == status and printed, (printed, status)
    state = "release: differs" if release == "0.0.1" else "release: match"
    assert printed[0].startswith(state), printed
    (ws / ".ai" / "team-rules.md").mkdir()
    stopped = si(capsys, ws)
    assert stopped.code == 2, stopped.out
    assert stopped.lines[-1] == service_index.STOPPED, stopped.out
    assert any(line.startswith(".ai/team-rules.md") for line in stopped.lines), (
        stopped.out
    )
    again = [line for line in stopped.lines if line.startswith(("release:", "packs:"))]
    assert again == status, (again, status)


def test_the_specs_layout_puts_the_block_in_the_workspace_folders_claude_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-165: the specs repository holds the map, the team kit
    file and the rules; the workspace folder holds the services. A write puts the team block,
    composed from the specs repository's files, into the workspace folder's `CLAUDE.md`."""
    ws = team_folder(tmp_path)
    specs = specs_layout(ws)
    write(specs / ".ai" / "team-rules.md", "A rule the specs repository holds.\n")
    kit_file(specs, own_release())
    run = si(capsys, ws, "--tracked-location", str(specs), "--write")
    assert run.code == 0, run.out
    block = team_block_of(ws)
    assert SPECS_LOCATION in block, block
    assert "A rule the specs repository holds." in block, block
    assert f"Team kit: {own_release()}, packs core" in block, block
    assert not (specs / "CLAUDE.md").exists()


@pytest.mark.parametrize("place", ["a service", "outside the workspace"])
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_team_rules_that_are_a_link_stop_every_write_and_no_line_of_the_file_shows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, place: str
) -> None:
    """`.ai/team-rules.md` is a link to a file the team never shares, a service's `.env` or a file
    outside the workspace folder. The index's dry run and write, and `parent-claude` in the specs
    layout, exit 2 naming the rules file; the linked file's text is printed nowhere and nothing is
    written. Skipped, and counted, where the system makes no link."""
    ws = team_folder(tmp_path)
    specs = layout == "specs"
    tracked = specs_layout(ws) if specs else parent_layout(ws)
    secret = "BILLING_KEY=planted-value"
    private = ws / "billing" / ".env" if place == "a service" else tmp_path / "private"
    write(private, f"{secret}\n")
    rules = tracked / ".ai" / "team-rules.md"
    rules.parent.mkdir(exist_ok=True)
    _link_to(rules, private)
    location = ("--tracked-location", str(tracked))
    before = snapshot(ws)
    for flags in ((), ("--write",)):
        run = si(capsys, ws, *location, *flags)
        assert run.code == 2, run.out
        assert ".ai/team-rules.md: could not measure: " in stop_line(run), run.out
        assert secret not in run.out
        assert snapshot(ws) == before
    if not specs:
        return
    rules.unlink()
    assert si(capsys, ws, *location, "--write").code == 0
    (ws / "CLAUDE.md").unlink()
    _link_to(rules, private)
    before = snapshot(ws)
    parent = team_project_run(capsys, "parent-claude", tracked, "--write")
    assert parent.code == 2, parent.out
    assert "team-rules.md" in parent.out and secret not in parent.out, parent.out
    assert snapshot(ws) == before


TEAM_BLOCK_END = f"<!-- lemmi-ai-kit:end {TEAM_BLOCK} -->"


def test_a_kit_marker_in_the_team_rules_stops_a_write_unless_a_code_fence_holds_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A map is written; then `.ai/team-rules.md` holds the team block's end marker on its line
    2. A write exits 2 naming that line, and `CLAUDE.md` stays byte for byte. The same marker
    inside a code fence is text: two writes in a row exit 0, so the first left a file the second
    can read."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    rules, claude = ws / ".ai" / "team-rules.md", ws / "CLAUDE.md"
    before = claude.read_bytes()
    write(rules, f"Ask the lead first.\n{TEAM_BLOCK_END}\n")
    refused = si(capsys, ws, "--write")
    assert refused.code == 2, refused.out
    assert stop_line(refused).startswith(".ai/team-rules.md:2: could not measure: ")
    assert claude.read_bytes() == before
    write(rules, f"Ask the lead first.\n```text\n{TEAM_BLOCK_END}\n```\n")
    for _ in range(2):
        run = si(capsys, ws, "--write")
        assert run.code == 0, run.out
    assert written(claude).count(TEAM_BLOCK_END) == 2, written(claude)


# The block kit-setup's workspace mode writes in the specs layout, in its marker form.
RULES_IMPORT = (
    "<!-- lemmi-ai-kit:begin workspace-import (workspace mode writes this block; refresh "
    "leaves it alone) -->\n@specs/AGENTS.md\n<!-- lemmi-ai-kit:end workspace-import -->\n"
)


@pytest.mark.parametrize("layout", ["specs", "parent"])
def test_a_claude_md_the_write_creates_imports_the_team_projects_rules(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-project-collaboration#TC-127, its run of `service-index --write` with no `CLAUDE.md`
    (CH-50): the created file is the title, the `workspace-import` block and the team block, and
    a second write changes nothing. The block imports `@specs/AGENTS.md` in the specs layout,
    where the file is byte for byte the one `parent-claude --write` creates, and `@AGENTS.md`,
    the file beside it, in the parent layout. The dry run before it names the import block among
    what the release adds, and the one after it does not. The way back takes the team block out
    and leaves the title and the import, which names the `AGENTS.md` that then holds the map."""
    ws = team_folder(tmp_path)
    tracked = specs_layout(ws) if layout == "specs" else parent_layout(ws)
    claude = ws / "CLAUDE.md"
    flags = ("--tracked-location", str(tracked), "--write")
    added = run_section(si(capsys, ws, *flags[:2]), "this release adds")
    named = [line for line in added if "workspace-import" in line]
    rules = "specs/AGENTS.md" if layout == "specs" else "AGENTS.md"
    assert len(named) == 1, added
    assert "CLAUDE.md: " in named[0] and named[0].endswith(f" {rules}"), named
    assert si(capsys, ws, *flags).code == 0
    block = "".join(f"{line}\n" for line in team_block_of(ws))
    kept = f"# CLAUDE.md\n\n{RULES_IMPORT}".replace("@specs/AGENTS.md", f"@{rules}")
    assert written(claude) == f"{kept}\n{block}"
    created = claude.read_bytes()
    again = si(capsys, ws, "--write")
    assert again.code == 0, again.out
    assert "workspace-import" not in again.out, again.out
    assert claude.read_bytes() == created
    if layout == "specs":
        claude.unlink()
        words = ["team-project", "parent-claude", "--project", str(tracked), "--write"]
        assert main(words) == 0, capsys.readouterr().out
        assert claude.read_bytes() == created
    assert si(capsys, ws, IN_AGENTS_MD, "--write").code == 0
    assert written(claude) == kept


@pytest.mark.parametrize(
    ("name", "line"),
    [
        ("specs.v2", "@specs.v2/AGENTS.md"),
        ("team specs", "@team\\ specs/AGENTS.md"),
        ("(specs)", "@./(specs)/AGENTS.md"),
    ],
)
def test_both_writers_and_status_agree_on_a_specs_folder_whose_name_needs_care(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, line: str
) -> None:
    """team-project-collaboration#TC-127 and team-project-collaboration#TC-198, end to end: from
    a workspace folder with no `CLAUDE.md`, `service-index --write` writes the import in the form
    Claude Code loads, and the path in it, a backslash before a space read as that space, is the
    specs repository's `AGENTS.md`; `parent-claude --write` then has nothing to write, and
    creates the same bytes in its place; `status` says the import is present."""
    ws = team_folder(tmp_path)
    specs = specs_layout(ws, name)
    claude = ws / "CLAUDE.md"
    run = si(capsys, ws, "--tracked-location", str(specs), "--write")
    assert run.code == 0, run.out
    created = claude.read_bytes()
    (said,) = (text for text in written(claude).splitlines() if text.startswith("@"))
    assert said == line
    path = ws / said[1:].replace("\\ ", " ")
    assert os.path.samefile(path, specs / "AGENTS.md")
    words = ["team-project", "parent-claude", "--project", str(specs), "--write"]
    assert main(words) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "parent-claude: current"
    claude.unlink()
    assert main(words) == 0
    assert claude.read_bytes() == created
    capsys.readouterr()
    main(["team-project", "status", "--project", str(specs)])
    out = capsys.readouterr().out
    assert f"rules import: present in {claude}" in out.splitlines(), out


# Folder names as the real client was measured on them: the import of each of the first loads, in
# the form the kit writes, and of each of the second in no form.
LOADED_NAMES = (
    "specs", "team specs", "a  b", " lead", "team (specs)", "specs.v2", "_specs", "a_b_c", "+specs",
    "@specs", "[specs]", "[a][b]", "[a](b c)", "<a", "a<b c>", "a<3>b", "*a", "a*b", "a**b",
    "a* b*", "_a _b", "a_ _b", "a`b", "a``b", "~~specs~~", "a&amp;b", "a|b", "a\u200bb",
)  # fmt: skip
NOT_LOADED_NAMES = (
    "a#b", "#a", "a\\b", "a\\ b", "a\tb", "a\u00a0b", "a\u2003b", "\ufeffa", "_specs_", "__specs__",
    "_a b_", "a _b_ c", "-_a_-", "*specs*", "**a**", "sp*e*cs", "a*b*c", "a*b*", "<specs>", "a<b>c",
    "[a](b)", "![a](b)", "`ab`", "a`b`c",
)  # fmt: skip


def test_a_name_gets_an_import_exactly_when_claude_code_was_seen_to_load_one() -> None:
    """team-project-collaboration#TC-127, the folder names the end-to-end cases cannot make on
    every system: the kit refuses each name of `NOT_LOADED_NAMES`, and of `LOADED_NAMES` none,
    since a team with such a folder would be told to rename it for nothing."""
    ws = Path("ws")
    refused = {
        name
        for name in (*LOADED_NAMES, *NOT_LOADED_NAMES)
        if service_index._name_refusal(ws / name)  # pyright: ignore[reportPrivateUsage]
    }
    assert refused == set(NOT_LOADED_NAMES)


def test_parent_claude_adds_the_import_when_its_own_write_drops_the_only_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The only import of the specs repository's rules stands in the team block, through a line of
    `.ai/team-rules.md`, and the lead takes that line out. One `parent-claude --write` leaves a
    `CLAUDE.md` that imports the rules, and the `status` after it says so."""
    ws = team_folder(tmp_path)
    specs = specs_layout(ws)
    rules, claude = specs / ".ai" / "team-rules.md", ws / "CLAUDE.md"
    write(rules, "Ask the lead first.\n\n@specs/AGENTS.md\n")
    write(claude, "# Our folder\n")
    assert si(capsys, ws, "--tracked-location", str(specs), "--write").code == 0
    imported = f"rules import: present in {claude}"
    before = team_project_run(capsys, "status", specs)
    assert imported in before.lines, before.out  # positive precondition
    assert written(claude).count("@specs/AGENTS.md") == 1
    write(rules, "Ask the lead first.\n")
    parent = team_project_run(capsys, "parent-claude", specs, "--write")
    assert parent.code == 0, parent.out
    after = team_project_run(capsys, "status", specs)
    assert imported in after.lines, after.out
    assert written(claude).count("@specs/AGENTS.md") == 1


def test_a_write_adds_no_import_to_a_claude_md_that_is_there(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-195 in the specs layout (CH-50): the workspace folder's
    `CLAUDE.md` is the team's own and imports nothing. `service-index --write` puts the team
    block in and no import, which workspace mode's own step adds on the lead's yes, and the way
    back gives the file back byte for byte."""
    ws = team_folder(tmp_path)
    specs = specs_layout(ws)
    claude = ws / "CLAUDE.md"
    first = "# Our folder\nThe team's own line.\n"
    write(claude, first)
    dry = si(capsys, ws, "--tracked-location", str(specs))
    added = run_section(dry, "this release adds")
    assert not any("workspace-import" in line for line in added), added
    run = si(capsys, ws, "--tracked-location", str(specs), "--write")
    assert run.code == 0, run.out
    assert team_block_of(ws)
    assert "workspace-import" not in written(claude)
    assert si(capsys, ws, IN_AGENTS_MD, "--write").code == 0
    assert written(claude) == first


@pytest.mark.parametrize("kind", ["symlink", "hard link"])
def test_a_claude_md_that_is_a_link_takes_no_block_and_stops_no_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """team-project-collaboration, design C1 (where the team block goes, a `CLAUDE.md` that is a
    link), at the edge a write must never stop at: a workspace whose `CLAUDE.md` is a link to
    its `AGENTS.md`, a symlink and then a hard link, the forms the scaffold keeps. The write
    exits 0 and writes the map and the pointer; the link stays a link, no team block is written
    through it, the dry run says so, and a dry run after the write proposes no change to
    `CLAUDE.md`. Skipped, and counted, where the system makes no such link."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    agents, claude = ws / "AGENTS.md", ws / "CLAUDE.md"
    write(agents, "# AGENTS.md\n")
    try:
        if kind == "symlink":
            claude.symlink_to("AGENTS.md")
        else:
            os.link(agents, claude)
    except OSError as error:
        pytest.skip(f"no file {kind} here ({type(error).__name__}): counted")
    assert os.path.samefile(claude, agents)  # positive precondition: one file
    dry = si(capsys, ws, "--tracked-location", str(ws))
    assert dry.code == 0, dry.out
    added = run_section(dry, "this release adds")
    assert any(line.startswith("CLAUDE.md: ") and "link" in line for line in added), (
        added
    )
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    assert os.path.samefile(claude, agents)
    assert pointer_lines(written(agents))
    assert TEAM_BLOCK not in written(agents)
    again = si(capsys, ws)
    assert again.code == 0, again.out
    assert not any(line.startswith("CLAUDE.md: the change") for line in again.lines), (
        again.out
    )


def test_an_agents_md_linked_to_claude_md_keeps_the_team_block_out_and_every_run_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A monorepo whose `AGENTS.md` is a link to its `CLAUDE.md`, so the two are one file and the
    write of each undid the other's. The write puts the pointer into it and no team block, and
    says that the block is not written because `AGENTS.md` is a link; a second write changes
    nothing; `status` names the link and its way out, and exits 1."""
    root = monorepo(tmp_path / "shop", {**MONOREPO_FILES, "CLAUDE.md": "# The shop\n"})
    agents, claude = root / "AGENTS.md", root / "CLAUDE.md"
    _link_to(agents, claude)
    where = ("--tracked-location", str(root))
    said = "CLAUDE.md: the team-block block, which is not written: AGENTS.md is a link"
    added = run_section(si(capsys, root, *where), "this release adds")
    assert [line for line in added if line.startswith(said)], added
    assert si(capsys, root, *where, "--write").code == 0
    assert agents.is_symlink() and pointer_lines(written(claude)), written(claude)
    assert TEAM_BLOCK not in written(claude) and "# The shop" in written(claude)
    first = snapshot(root)
    assert si(capsys, root, "--write").code == 0
    assert snapshot(root) == first
    status = team_project_run(capsys, "status", root)
    assert status.code == 1, status.out
    (line,) = [line for line in status.lines if line.startswith("team block:")]
    assert f"{agents}: it is a link" in line and "a file of its own" in line, line


def test_the_way_back_keeps_the_table_where_agents_md_is_a_link_to_claude_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A written map with an Owner the team typed; then the team puts its `AGENTS.md` into
    `CLAUDE.md` and links the one to the other. The way back moves the table into that one file:
    the row and its Owner are there, the lookup reads them, and the run says to take the old
    team block out by hand."""
    root = written_monorepo(tmp_path, capsys)
    set_cell(map_of(root), "apps/web", "Owner", "Payments team")
    agents, claude = root / "AGENTS.md", root / "CLAUDE.md"
    write(claude, f"{written(claude)}\n{written(agents)}")
    agents.unlink()
    _link_to(agents, claude)
    back = si(capsys, root, IN_AGENTS_MD, "--write")
    assert back.code == 0, back.out
    assert not map_of(root).exists()
    assert rows_of(written(claude))["apps/web"].owner == "Payments team", back.out
    by_hand = [line for line in back.lines if "take that block out by hand" in line]
    assert len(by_hand) == 1 and "AGENTS.md is a link" in by_hand[0], back.out
    assert main(["team-map", "--workspace", str(root)]) == 0, capsys.readouterr()


@pytest.mark.parametrize("state", ["ignored", "tracked all the same", "not ignored"])
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_claude_md_the_team_project_ignores_is_warned_about(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, state: str
) -> None:
    """The team project's `.gitignore` names `CLAUDE.md`, the file the team block goes into, so
    no other member would get it. The dry run and the write say so in one line with the rule that
    re-includes it, and exit 0. No line where git tracks the file all the same, where no rule
    names it, and in the specs layout, whose `CLAUDE.md` is in no repository by design."""
    ws = team_folder(tmp_path)
    tracked = specs_layout(ws) if layout == "specs" else parent_layout(ws)
    ignore = tracked / ".gitignore"
    before = written(ignore) if ignore.exists() else ""
    if state == "tracked all the same":
        write(tracked / "CLAUDE.md", "# CLAUDE.md\n")
        assert git_exit(tracked, "add", "CLAUDE.md") == 0
    if state != "not ignored":
        write(ignore, f"{before}CLAUDE.md\n")
    for flags in ((), ("--write",)):
        run = si(capsys, ws, "--tracked-location", str(tracked), *flags)
        assert run.code == 0, run.out
        said = [line for line in run.lines if "ignores CLAUDE.md" in line]
        warned = layout == "parent" and state == "ignored"
        assert len(said) == (1 if warned else 0), run.out
        assert not warned or "!/CLAUDE.md" in said[0], said


def block_bytes(lines: Sequence[str]) -> int:
    """The size the team block's limit counts: each line ended by a line feed."""
    return sum(len(line.encode()) + 1 for line in lines)


def test_a_large_team_keeps_its_write_and_only_long_rules_stop_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-192 and team-project-collaboration#TC-193: a team of 220
    services with synthetic names, whose names alone are more than the team block's 4,000
    bytes (positive precondition). A write exits 0 and writes the map, and the block's
    `Services:` line gives the count alone and fits the limit, while the pointer in `AGENTS.md`
    still names all 220. Then a `.ai/team-rules.md` of 41 lines keeps the block over its limit
    with the count: a write exits 2, its line naming the block's lines and bytes, the limit, and
    the rules file as the part that is over, and `CLAUDE.md` and the map file are byte for byte
    as they were."""
    names = [f"service-{number:03d}-orders" for number in range(220)]
    ws = team_folder(tmp_path, {name: () for name in names})
    parent_layout(ws)
    assert block_bytes([f"Services: {', '.join(names)}"]) > 4000
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out[-3000:]
    assert sorted(rows_of(written(map_of(ws)))) == names
    block = team_block_of(ws)
    assert "Services: 220 services; the lookup lists them" in block, block
    assert len(block) <= 40 and block_bytes(block) <= 4000, block
    assert sorted(services_named(pointer_lines(written(ws / "AGENTS.md")))) == names
    claude, team_map = (ws / "CLAUDE.md").read_bytes(), map_of(ws).read_bytes()
    rules = [f"Rule {number}: ask the lead first." for number in range(41)]
    write(ws / ".ai" / "team-rules.md", "".join(f"{rule}\n" for rule in rules))
    refused = si(capsys, ws, "--write")
    assert refused.code == 2, refused.out[-3000:]
    lines = len(block) + 1 + len(rules)
    size = block_bytes(block) + 1 + block_bytes(rules)
    said = [
        line for line in refused.lines if f"{lines:,} lines and {size:,} bytes" in line
    ]
    assert said, refused.out[-3000:]
    assert "40 lines and 4,000 bytes" in said[0], said
    assert ".ai/team-rules.md" in said[0].partition("4,000 bytes")[2], said
    assert (ws / "CLAUDE.md").read_bytes() == claude
    assert map_of(ws).read_bytes() == team_map


def test_with_no_team_rules_the_block_fits_its_limit_at_its_largest(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-193, why its line may name the rules file as the part over
    the limit: with no `.ai/team-rules.md` no part of the team block can take it over. Composed
    at its largest: a specs repository whose name is as long as a folder name may be (255
    bytes), 220 services with names that long, and a `Team kit:` line with a commit id and every
    pack. The block fits its 40 lines and 4,000 bytes, its `Services:` line giving the count."""
    longest = "s" * 255
    services = [f"{number:03d}{longest[3:]}" for number in range(220)]
    kit = team_project.TeamKit("", "0" * 40, "", tuple(PACKS), "")
    block = service_index.composed_team_block(
        tmp_path, tmp_path / longest, services, kit
    )
    assert "Services: 220 services; the lookup lists them" in block.lines, block.lines
    assert block.over is None, block.over
    assert len(block.lines) <= 40 and block_bytes(block.lines) <= 4000, block.lines


@pytest.mark.parametrize("claude", ["none", "the team's own"])
def test_the_old_layout_says_it_gets_no_team_block_and_writes_no_claude_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], claude: str
) -> None:
    """team-project-collaboration#TC-194: a fresh team folder with two service repositories. An
    `--in-agents-md` dry run, then a write, each exit 0 and print one line saying the old
    layout gets no team block; no `CLAUDE.md` is written: none is made where there was none,
    and one the team wrote, holding no team block, stays byte for byte (a run the way back
    must never stop or touch). The write itself happened: `AGENTS.md` holds the table."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    path = ws / "CLAUDE.md"
    if claude == "the team's own":
        write(path, "# CLAUDE.md\n\nThe team's own line.\n")
    before = path.read_bytes() if path.exists() else None
    for flags in ((), ("--write",)):
        run = si(capsys, ws, "--tracked-location", str(ws), IN_AGENTS_MD, *flags)
        assert run.code == 0, (flags, run.out)
        said = [
            line for line in run.lines if TEAM_BLOCK in line and "old layout" in line
        ]
        assert len(said) == 1, (flags, run.out)
        assert (path.read_bytes() if path.exists() else None) == before, flags
    assert sorted(rows_of(written(ws / "AGENTS.md"))) == ["billing", "orders"]


# A `CLAUDE.md` before the first write, in each place a write puts the team block, which the
# way back must give back byte for byte: the seeded file, its import right under the title; a
# team's file whose workspace-import block has the team's line right below it; a file with no
# title; and the seeded file with CRLF line endings and a byte order mark.
WAY_BACK_FORMS = {
    "seeded": b"# CLAUDE.md\n@AGENTS.md\n\nThe team's own line.\n",
    "workspace-import": (
        b"# CLAUDE.md\n\n<!-- lemmi-ai-kit:begin workspace-import (workspace mode writes this "
        b"block; refresh leaves it alone) -->\n@AGENTS.md\n"
        b"<!-- lemmi-ai-kit:end workspace-import -->\nThe team's own line.\n"
    ),
    "no title": b"@AGENTS.md\n\nThe team's own line.\n",
    "CRLF and a byte order mark": (
        b"\xef\xbb\xbf# CLAUDE.md\r\n@AGENTS.md\r\n\r\nThe team's own line.\r\n"
    ),
    "front matter": b"---\nowner: platform\n---\n@AGENTS.md\n\nThe team's own line.\n",
    "front matter and a title": (
        b"---\nowner: platform\n---\n\n# CLAUDE.md\n@AGENTS.md\n\nThe team's own line.\n"
    ),
}


# The top of a file that opens with front matter, and how much of it stays above the kit's block; then
# files that only look so, whose block goes to the top as before.
FRONT_MATTER = "---\nowner: platform\n---\n"
TOPS = {
    "text below it": (FRONT_MATTER, "Our own line.\n"),
    "a title below it": (f"{FRONT_MATTER}# Ours\n", "\nOur own line.\n"),
    "a blank line and a title below it": (
        f"{FRONT_MATTER}\n# Ours\n",
        "\nOur own line.\n",
    ),
    "nothing below it": (FRONT_MATTER, ""),
    "no last line end": (FRONT_MATTER.removesuffix("\n"), ""),
    "CRLF line ends": (FRONT_MATTER.replace("\n", "\r\n"), "Our own line.\r\n"),
    "a line that never ends it": ("", "---\nOur own line.\n"),
    "an end that is not certain": ("", "---\n# ---- ours\n---\nOur own line.\n"),
    "bare CR line ends, which open none": ("", FRONT_MATTER.replace("\n", "\r")),
}


@pytest.mark.parametrize("top", list(TOPS))
def test_a_first_write_puts_no_block_above_front_matter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], top: str
) -> None:
    """Front matter is front matter only on the first line of a file. The team block of a `CLAUDE.md`
    and the pointer of an `AGENTS.md` that open with some go below it, under the title when one is the
    first text there; every byte of the team's stays, and a second write changes nothing."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    above, below = TOPS[top]
    files = [ws / "CLAUDE.md", ws / "AGENTS.md"]
    for path in files:
        write(path, (above + below).encode())
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    after = [path.read_bytes().decode() for path in files]
    for text in after:
        head, marker, rest = text.partition("<!-- lemmi-ai-kit:begin ")
        assert marker and head.rstrip("\r\n") == above.rstrip("\r\n"), text
        assert rest.endswith(below), text
    assert si(capsys, ws, "--write").code == 0
    assert [path.read_bytes().decode() for path in files] == after


@pytest.mark.parametrize("form", list(WAY_BACK_FORMS))
def test_the_way_back_gives_claude_md_back_as_it_was_before_the_first_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str
) -> None:
    """team-project-collaboration#TC-195: a write put the team block into a `CLAUDE.md` (each
    form of `WAY_BACK_FORMS`). The way back's dry run changes nothing and its proposal names the
    block's removal; `--in-agents-md --write` then takes the block out with the blank lines the
    write put beside it, so `CLAUDE.md` is byte for byte the file before the first write, its
    line endings and byte order mark included, and removes the map file. A second way back
    leaves the file byte for byte."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    path = ws / "CLAUDE.md"
    first = WAY_BACK_FORMS[form]
    write(path, first)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    assert f"lemmi-ai-kit:begin {TEAM_BLOCK}".encode() in path.read_bytes()
    before = snapshot(ws)
    dry = si(capsys, ws, IN_AGENTS_MD)
    assert dry.code == 0, dry.out
    assert snapshot(ws) == before
    proposed = size_line(dry.lines, "CLAUDE.md")
    assert f"{TEAM_BLOCK} block taken out" in proposed, proposed
    assert any(
        line.startswith(f"-<!-- lemmi-ai-kit:begin {TEAM_BLOCK}") for line in dry.lines
    )
    run = si(capsys, ws, IN_AGENTS_MD, "--write")
    assert run.code == 0, run.out
    assert path.read_bytes() == first
    assert not map_of(ws).exists()
    done = size_line(run.lines, "CLAUDE.md")
    assert f"{TEAM_BLOCK} block taken out" in done, done
    again = si(capsys, ws, IN_AGENTS_MD, "--write")
    assert again.code == 0, again.out
    assert path.read_bytes() == first


def test_the_way_back_stops_at_a_fence_that_never_closes_above_the_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-195, its run with an unclosed fence: after a write, a line
    holding only three backticks is added under the title, above the team block, so a reader
    that takes it as it stands sees no block. The way back's dry run and its write each exit 2
    naming `CLAUDE.md`, and every file of the workspace is byte for byte as it was, the block
    and the map file kept; a forward write stops there too, as it did."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    path = ws / "CLAUDE.md"
    write(path, WAY_BACK_FORMS["seeded"])
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    edit(path, "# CLAUDE.md\n", "# CLAUDE.md\n```\n")
    before = snapshot(ws)
    for flags in ((), ("--write",)):
        run = si(capsys, ws, IN_AGENTS_MD, *flags)
        assert run.code == 2, (flags, run.out)
        assert run.lines[-1] == service_index.STOPPED, run.out
        assert any(line.startswith("CLAUDE.md:") for line in run.lines), run.out
        assert snapshot(ws) == before, flags
    assert si(capsys, ws, "--write").code == 2


def test_the_way_back_keeps_apart_the_lines_around_a_block_a_person_moved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-195, a block where no write puts one: after a write, a
    person moves the team block between two paragraphs of the team's text, a blank line on each
    side. The way back takes it out with one of those blank lines, so the paragraphs stay apart
    and `CLAUDE.md` is byte for byte the file before the first write."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    path = ws / "CLAUDE.md"
    first = (
        "# CLAUDE.md\n@AGENTS.md\n\nThe team's first line.\n\nThe team's second line.\n"
    )
    write(path, first)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    block = "".join(f"{line}\n" for line in team_block_of(ws))
    edit(path, f"\n{block}\n", "")
    assert written(path) == first
    edit(path, "first line.\n\n", f"first line.\n\n{block}\n")
    run = si(capsys, ws, IN_AGENTS_MD, "--write")
    assert run.code == 0, run.out
    assert written(path) == first


def test_a_team_kit_file_that_cannot_be_read_stops_the_run_and_keeps_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-196: after a write that put the `Team kit:` line into the
    team block and the pointer, `.ai/team-kit.toml` is replaced by a folder. The dry run and
    the write each exit 2 naming the kit file, and `CLAUDE.md`, `AGENTS.md` and the map file are
    byte for byte as they were, their `Team kit:` line kept. Who it must never stop: the old
    layout, which reads no value of the file, exits 0 with the folder there; and with the file
    gone rather than unreadable, a write exits 0."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    kit_file(ws, own_release())
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    kit_line = f"Team kit: {own_release()}, packs core"
    assert kit_line in team_block_of(ws)
    assert kit_line in pointer_lines(written(ws / "AGENTS.md"))
    files = [ws / "CLAUDE.md", ws / "AGENTS.md", map_of(ws)]
    before = [path.read_bytes() for path in files]
    kit = ws / ".ai" / "team-kit.toml"
    kit.unlink()
    kit.mkdir()
    for flags in ((), ("--write",)):
        run = si(capsys, ws, *flags)
        assert run.code == 2, (flags, run.out)
        assert run.lines[-1] == service_index.STOPPED, run.out
        assert any(line.startswith(".ai/team-kit.toml: ") for line in run.lines), (
            run.out
        )
        assert [path.read_bytes() for path in files] == before, flags
    assert si(capsys, ws, IN_AGENTS_MD).code == 0
    kit.rmdir()
    assert si(capsys, ws, "--write").code == 0


def test_a_clone_url_the_team_typed_is_kept_and_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-197: after a write, the team types a mirror URL into
    orders' Clone URL cell by hand. A second write keeps the team's URL, reports it `kept as`
    beside what the remote gives, and changes no other cell of any row."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    path = map_of(ws)
    mirror = "https://mirror.example.test/team/orders.git"
    edit(path, f"| {ORDERS_REMOTE} |", f"| {mirror} |")
    typed = {name: row.cells for name, row in rows_of(written(path)).items()}
    assert dict(typed["orders"])["Clone URL"] == mirror
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert {name: row.cells for name, row in rows_of(written(path)).items()} == typed
    listed = run_section(run, LISTED_SECTION)
    assert any(
        line.startswith(f"orders: Clone URL kept as {mirror}; ")
        and line.endswith(f" reads {ORDERS_REMOTE}")
        for line in listed
    ), listed


# --- team-project-collaboration, design C3: several writers ----------------------------------
#
# Each member writes the map from their own clones. W2 (orders and billing) written once is the
# last write; a plant then makes this member's clone differ from it, lack a folder, or hold a
# git folder the map has no row for.


# The sections of several writers, written out as design C3 words them, so a case fails on
# a run that prints none for its behaviour, not for a missing name.
HELD_SECTION = "held, your clone differs from the last write's"
KEPT_SECTION = "kept without a folder"
STRAY_SECTION = "git folders with no row"
NOT_IN_MAP = "not in the team map"
# The last line of a held orders, whose clone has no remote here: who may accept, then the flag.
# `test_writer_advice.py` holds the text for a service with one.
APPLY_ORDERS = (
    "orders: its `.git/config` names no remote, so this clone has no shared branch to compare or pull: "
    "if your team shares this service, accept nothing here; else look at the files named above. "
    "Accepting takes them all, so accept only when the map is to say what each of them holds, and none "
    "is a file in your clone that git ignores or does not track. "
    'To apply this and record your clone\'s stamp, write again with --accept "orders"'
)


def section_lines(run: Run, title: str) -> list[str]:
    """The lines of the run's `<title>` section, by the count its heading states; none when
    the run prints no such section."""
    heads = [at for at, line in enumerate(run.lines) if line.startswith(f"{title}: ")]
    if not heads:
        return []
    (head,) = heads
    count = int(run.lines[head].rpartition(": ")[2])
    return run.lines[head + 1 : head + 1 + count]


def held_lines(run: Run) -> list[str]:
    """The lines of the run's `held` section."""
    return section_lines(run, HELD_SECTION)


def test_a_row_with_no_folder_keeps_its_row_and_entry_and_the_dry_run_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-62: W2 with billing's row and its entry of 4 kit values;
    billing's folder removed. The dry run says billing's row, its 4 recorded values and its
    stamp are kept; after the write the row and the entry are byte-identical."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    entry = entry_of(ws, "billing")
    assert len([line for line in entry if line.startswith("kit ")]) == 4, entry
    row = table_row(map_of(ws), "billing")
    _remove_tree(ws / "billing")
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    assert section_lines(dry, KEPT_SECTION) == [
        "billing: no billing folder in this workspace; its row and its 4 recorded values "
        "and stamp are kept; clone it to check them"
    ], dry.out
    assert si(capsys, ws, "--write").code == 0
    assert table_row(map_of(ws), "billing") == row
    assert entry_of(ws, "billing") == entry


def test_a_value_the_members_clone_reads_differently_is_held_and_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-63: the recorded Produces of orders is `orders-api@v1`
    and this member's `orders/openapi.yaml` reads `orders-api@v2`. The dry run names the value
    that would be set back as not applied, with the file and line read, the clone-state cause
    and the flag; the write leaves the map file byte-identical."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    before = map_of(ws).read_bytes()
    p_edit(ws)
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    line = line_of(ws / ORDERS_OPENAPI, "version: v2")
    assert held_lines(dry) == [
        "orders: your clone differs from the last write's: orders/openapi.yaml (edited); "
        "this can mean your orders clone is at another commit than the last writer's, or "
        "holds uncommitted edits or a file git ignores there, such as a generated one; its row "
        "and recorded values are kept",
        f"orders: Produces {API1} -> {API2} not applied; "
        f"orders/openapi.yaml:{line - 2} reads {API2}",
        APPLY_ORDERS,
    ], dry.out
    assert kit_changes(dry) == []
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert map_of(ws).read_bytes() == before


def test_accept_applies_the_held_values_of_the_service_it_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-64: as TC-63, then `--write --accept orders`: the row
    reads `orders-api@v2` and the stamp records the document's new digest."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    p_edit(ws)
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == 0, run.out
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API2
    digest = digest_of((ws / ORDERS_OPENAPI).read_bytes())
    assert f"file openapi.yaml {digest}" in entry_of(ws, "orders")
    assert "held, your clone differs" not in run.out


def comment_added(ws: Path) -> None:
    """A comment line appended to orders' OpenAPI document: its bytes change, its values do
    not."""
    path = ws / ORDERS_OPENAPI
    write(path, written(path) + "# a comment the readers skip\n")


def test_a_stamp_that_differs_with_no_value_held_names_no_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-65: as TC-63, but only a comment line of orders'
    document changed. Orders is held, and the dry run names no value change for it."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    comment_added(ws)
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    held = held_lines(dry)
    assert held[1:] == [
        "orders: no value differs; only the stamp would change",
        APPLY_ORDERS,
    ], dry.out
    assert " not applied" not in dry.out


def test_a_hold_names_the_interface_a_clone_lost_and_the_one_it_gained(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """As TC-63, but this member's orders lost its OpenAPI document and gained another one with
    an interface of its own. The dry run names both files with what happened to each, and both
    interfaces, the lost one as not removed and the gained one as not added; the write leaves
    the map file byte-identical."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    before = map_of(ws).read_bytes()
    (ws / ORDERS_OPENAPI).unlink()
    admin_added(ws)
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    first, *rest = held_lines(dry)
    assert first.startswith(
        "orders: your clone differs from the last write's: "
        "orders/api/admin.openapi.yaml (appeared), orders/openapi.yaml (gone); "
    ), dry.out
    assert rest == [
        f"orders: Produces {API1} not removed, though no source in your clone declares it",
        "orders: Produces orders-admin@v1 not added; orders/api/admin.openapi.yaml:2 reads it",
        APPLY_ORDERS,
    ], dry.out
    assert si(capsys, ws, "--write").code == 0
    assert map_of(ws).read_bytes() == before


FIXTURE_OPENAPI = "orders/api/tests/openapi.yaml"  # sorts before the real one
FIXTURE_API = "fixture-api@v1"


def _older_kit_wrote(ws: Path, cell: str, *interfaces: str) -> None:
    """The map as a kit wrote it that took `interfaces` from test data: in orders' Produces cell
    and in its `kit` records."""
    path = map_of(ws)
    record = f"kit {PRODUCES_COLUMN} {API1}\n"
    assert record in written(path)
    set_cell(path, "orders", PRODUCES_COLUMN, cell)
    added = "".join(f"kit {PRODUCES_COLUMN} {value}\n" for value in interfaces)
    edit(path, record, record + added)


def test_an_interface_an_older_kit_took_from_test_data_stays_until_the_team_clears_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The map holds an interface that an older kit read below orders' test folder. This kit
    alone changes nothing: the service is not held, its row and its entry stay. Once the team
    takes the value out, no later write puts it back, and no line offers to."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    write(ws / FIXTURE_OPENAPI, _openapi("fixture-api", "v1"))
    assert si(capsys, ws, "--write", "--accept", "orders").code == 0
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1
    _older_kit_wrote(ws, f"{API1}, {FIXTURE_API}", FIXTURE_API)
    before = table_row(map_of(ws), "orders"), entry_of(ws, "orders")
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert held_lines(run) == [] and kit_changes(run) == [], run.out
    assert (table_row(map_of(ws), "orders"), entry_of(ws, "orders")) == before
    set_cell(map_of(ws), "orders", PRODUCES_COLUMN, API1)
    for _ in range(2):
        run = si(capsys, ws, "--write")
        assert run.code == 0, run.out
        assert kit_changes(run) == [], run.out
        assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1


@pytest.mark.parametrize("beside", ["nothing", "a real document", "an unreadable one"])
def test_the_line_of_test_data_says_when_nothing_else_declares_a_value_of_the_kits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], beside: str
) -> None:
    """orders deletes its own OpenAPI document and a copy stays below its test folder, so the map
    keeps the interface. The copy's line says so at every run, held or accepted, until the team
    clears the cell; a value the team typed there is its own. With another document that declares the
    name, in a form the kit cannot write, or that cannot be read, the line says nothing."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    write(ws / FIXTURE_OPENAPI, _openapi("orders-api", "v1"))
    says = (
        f"; the map still holds {API1}, which only test data declares now: take it out of the cell "
        "if the service no longer has it"
    )

    def copy_line(run: Run) -> str:
        listed = run_section(run, LISTED_SECTION)
        (line,) = (item for item in listed if item.startswith(f"{FIXTURE_OPENAPI}:"))
        head, _, rest = line.partition("not written: it lies below a test folder")
        assert head, line
        return rest

    run = si(capsys, ws, "--write", "--accept", "orders")
    assert (run.code, copy_line(run)) == (0, ""), run.out
    (ws / ORDERS_OPENAPI).unlink()
    other = ws / "orders" / "api" / "other.openapi.yaml"
    if beside == "a real document":
        write(other, _openapi("orders-api", "next one"))
    elif beside == "an unreadable one":
        write(other, "openapi: 3.0.3\ninfo: {title: orders-api, version: v1}\n")
    held = si(capsys, ws)
    accepted = si(capsys, ws, "--write", "--accept", "orders")
    later = si(capsys, ws)
    assert held_lines(held) and not held_lines(later)
    expected = says if beside == "nothing" else ""
    assert [copy_line(run) for run in (held, accepted, later)] == [expected] * 3
    if beside != "nothing":
        return
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1
    set_cell(map_of(ws), "orders", PRODUCES_COLUMN, "-")
    assert copy_line(si(capsys, ws, "--write")) == ""
    set_cell(map_of(ws), "orders", PRODUCES_COLUMN, API1)
    assert copy_line(si(capsys, ws, "--write")) == ""


def test_a_copy_of_the_own_document_in_test_data_does_not_keep_the_old_version(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """orders keeps a copy of its own OpenAPI document below its test folder. When the real one
    moves to v2, the accepted write puts v2 in the place of v1 and does not leave both."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    write(ws / FIXTURE_OPENAPI, _openapi("orders-api", "v1"))
    assert si(capsys, ws, "--write", "--accept", "orders").code == 0
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API1
    p_edit(ws)
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == 0, run.out
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == API2
    assert kit_records(ws, "orders", PRODUCES_COLUMN) == [
        f"kit {PRODUCES_COLUMN} {API2}"
    ]


def test_a_hold_names_a_file_the_member_can_no_longer_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """As TC-63, but this member's system refuses to read orders' OpenAPI document (mode 000).
    The held line names the document as unread now, no line says its interface is gone, the
    runs exit 2, and the write leaves the map file byte-identical. Skipped and counted where a
    mode-000 file can still be read: on Windows and as root."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    before = map_of(ws).read_bytes()
    target = ws / ORDERS_OPENAPI
    refused = _made_unreadable(target)
    try:
        if not refused:
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        dry = si(capsys, ws)
        run = si(capsys, ws, "--write")
    finally:
        target.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert (dry.code, run.code) == (2, 2), dry.out + run.out
    held = held_lines(dry)
    assert "orders/openapi.yaml (unread now)" in held[0], dry.out
    assert not [line for line in held if "not removed" in line], dry.out
    assert map_of(ws).read_bytes() == before


def test_a_held_service_listed_twice_keeps_both_rows_as_the_team_wrote_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The map lists orders twice, the second row with an Owner of its own, and this member's
    orders differs from the last write's. The write leaves each row in its place with its own
    Owner: the hold puts the first row back once, never over the second."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    set_cell(map_of(ws), "orders", "Owner", "first-team")
    first = table_row(map_of(ws), "orders")
    second = first.replace("first-team", "second-team")
    edit(map_of(ws), f"{first}\n", f"{first}\n{second}\n")
    p_edit(ws)
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert held_lines(run)[0].startswith("orders: your clone differs"), run.out
    kept = [
        line
        for line in written(map_of(ws)).splitlines()
        if line.startswith("| orders |")
    ]
    assert kept == [first, second], kept


@pytest.mark.parametrize("column", [TEST_COLUMN, PRODUCES_COLUMN])
def test_a_held_cell_a_source_would_now_fill_is_named_not_applied(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], column: str
) -> None:
    """team-project-collaboration#TC-65, its CH-28 runs: W2 written while orders' source gave
    no value of `column` (its `Test command:` line taken out of `AGENTS.md`, or its OpenAPI
    document removed), so the cell is `-`; then the source names one again (the line back, or a
    new `.proto`). Orders is held, the dry run names the cell as not applied with the file and
    line it read, and never says no value differs; the control, `--accept orders`, fills it."""
    ws = w2_before_its_write(tmp_path)
    if column == TEST_COLUMN:
        edit(ws / ORDERS_AGENTS, UV_LINE, "")
    else:
        (ws / ORDERS_OPENAPI).unlink()
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    assert cell_of(ws, "orders", column) == "-"
    if column == TEST_COLUMN:
        edit(ws / ORDERS_AGENTS, "## Commands\n\n", f"## Commands\n\n{UV_LINE}")
        new, where = (
            UV,
            f"orders/AGENTS.md:{line_of(ws / ORDERS_AGENTS, UV_LINE.strip())}",
        )
    else:
        proto = ws / "orders" / "api" / "orders.proto"
        write(proto, 'syntax = "proto3";\npackage orders.v1;\nservice OrdersApi {}\n')
        new, where = "OrdersApi@v1", "orders/api/orders.proto:3"
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    held = held_lines(dry)
    assert f"orders: {column} - -> {new} not applied; {where} reads {new}" in held, (
        dry.out
    )
    assert "orders: no value differs; only the stamp would change" not in held, dry.out
    assert cell_of(ws, "orders", column) == "-"
    assert si(capsys, ws, "--write", "--accept", "orders").code == 0
    assert cell_of(ws, "orders", column) == new


def test_accept_with_no_value_held_records_the_stamp_and_changes_no_cell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-158: as TC-65, then `--write --accept orders`: the stamp
    records the document's new digest, and no row of the table changes."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    rows = table_lines(written(map_of(ws)))
    comment_added(ws)
    run = si(capsys, ws, "--write", "--accept", "orders")
    assert run.code == 0, run.out
    digest = digest_of((ws / ORDERS_OPENAPI).read_bytes())
    assert f"file openapi.yaml {digest}" in entry_of(ws, "orders")
    assert table_lines(written(map_of(ws))) == rows


def test_with_equal_stamps_a_hand_edit_of_a_cell_takes_over(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-66: the stamps equal, the team edits orders' Owner cell
    and its Test command cell by hand; the write keeps both, the command reported `kept as`
    and no longer recorded as the kit's: the merge runs as before when nothing is held."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    map_file = map_of(ws)
    set_owner(map_file, "orders", "team-orders")
    set_cell(map_file, "orders", TEST_COLUMN, "`uv run pytest -x`")
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert "held, your clone differs" not in run.out
    assert cell_of(ws, "orders", "Owner") == "team-orders"
    assert cell_of(ws, "orders", TEST_COLUMN) == "`uv run pytest -x`"
    assert kit_records(ws, "orders", TEST_COLUMN) == []
    assert any(
        line.startswith("orders: Test command kept as `uv run pytest -x`; ")
        for line in run.lines
    ), run.out


def test_accept_names_a_service_and_leaves_every_other_held(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-159: orders held as in TC-63, and billing's declared
    README changed too. `--write --accept billing` applies billing; orders stays held, its row
    and its entry byte for byte. Its two CH-26 runs: `--write --accept bilings`, no service of
    the map, exits 2 naming it, every file byte-identical; then `--write --accept billing`
    again, billing now with nothing held (its stamp the one just recorded): one line saying so,
    and the run goes on, exit 0, orders still held."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    orders_row = table_row(map_of(ws), "orders")
    orders_entry = entry_of(ws, "orders")
    p_edit(ws)
    edit(
        ws / "billing" / "README.md",
        "Test command: dotnet test",
        "Test command: dotnet test --nologo",
    )
    run = si(capsys, ws, "--write", "--accept", "billing")
    assert run.code == 0, run.out
    assert cell_of(ws, "billing", TEST_COLUMN) == "`dotnet test --nologo`"
    assert table_row(map_of(ws), "orders") == orders_row
    assert entry_of(ws, "orders") == orders_entry
    assert held_lines(run)[0].startswith("orders: your clone differs"), run.out
    assert "nothing is held for" not in run.out
    before = snapshot(ws)
    typo = si(capsys, ws, "--write", "--accept", "bilings")
    assert typo.code == 2, typo.out
    assert typo.lines[-1] == service_index.STOPPED, typo.out
    assert stop_line(typo).startswith(
        'could not measure: --accept "bilings": the team map has no service bilings'
    ), typo.out
    assert snapshot(ws) == before
    again = si(capsys, ws, "--write", "--accept", "billing")
    assert again.code == 0, again.out
    said = [line for line in again.lines if "nothing is held for" in line]
    assert said == [
        '--accept "billing": nothing is held for billing, so the flag changes nothing; '
        "the run "
        "goes on"
    ], again.out
    assert held_lines(again)[0].startswith("orders: your clone differs"), again.out
    assert snapshot(ws) == before


def conflict_planted(map_file: Path, around: str) -> tuple[int, int]:
    """A git merge conflict as git leaves one, put in place of the one line of `map_file` that
    starts with `around`: that line on our side, the same line with `v1` made `v2` on theirs.
    Returns the numbers of its first and last lines."""
    lines = written(map_file).split("\n")
    (at,) = [n for n, line in enumerate(lines) if line.startswith(around)]
    theirs = lines[at].replace("v1", "v2")
    assert theirs != lines[at], lines[at]
    lines[at : at + 1] = [
        "<<<<<<< HEAD",
        lines[at],
        "=======",
        theirs,
        ">>>>>>> theirs",
    ]
    write(map_file, "\n".join(lines))
    return at + 1, at + 5


@pytest.mark.parametrize(
    "flags",
    [["--write"], [], ["--write", IN_AGENTS_MD]],
    ids=["write", "dry", "way back"],
)
def test_a_merge_conflict_in_the_map_file_stops_every_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: list[str]
) -> None:
    """team-project-collaboration#TC-68: W2 with a git merge conflict inside its provenance
    block (orders' Produces record on both sides). The write, its dry run and the way back
    each exit 2 naming the conflict's lines and the recovery, and write nothing."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    first, last = conflict_planted(map_of(ws), f"kit Produces {API1}")
    before = snapshot(ws)
    run = si(capsys, ws, *flags)
    assert run.code == 2, run.out
    assert run.lines[-1] == service_index.STOPPED, run.out
    stop = stop_line(run)
    assert stop.startswith(
        f"{MAP_FILE.as_posix()}:{first}: could not measure: a git merge conflict, "
        f"lines {first} to {last}; "
    ), stop
    assert '`git checkout "origin/<default branch>" -- .ai/team-map.md`' in stop, stop
    assert "`git add .ai/team-map.md`" in stop, stop
    assert snapshot(ws) == before


@pytest.mark.parametrize("flags", [["--write"], []], ids=["write", "dry"])
def test_a_merge_conflict_in_the_team_kit_file_stops_the_write_and_keeps_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: list[str]
) -> None:
    """A git merge conflict in `.ai/team-kit.toml`, which is then no TOML: the write and its dry
    run exit 2 naming the file, and no file changes, so the `Team kit:` line an earlier write put
    into `CLAUDE.md` and `AGENTS.md` stays in both."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    kit_file(ws, own_release())
    assert si(capsys, ws, "--write").code == 0
    for name in ("CLAUDE.md", "AGENTS.md"):
        assert f"Team kit: {own_release()}, packs core" in written(ws / name), name
    kit = ws / ".ai" / "team-kit.toml"
    ours = written(kit)
    write(kit, f"<<<<<<< HEAD\n{ours}=======\n{ours}>>>>>>> theirs\n")
    before = snapshot(ws)
    run = si(capsys, ws, *flags)
    assert run.code == 2, run.out
    assert stop_line(run).startswith(".ai/team-kit.toml: could not measure: "), run.out
    assert snapshot(ws) == before


@pytest.mark.parametrize("flags", [["--write"], []], ids=["write", "dry"])
def test_a_merge_conflict_in_the_team_rules_stops_the_write_naming_its_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: list[str]
) -> None:
    """A git merge conflict in `.ai/team-rules.md`, whose lines the team block quotes: the write
    and its dry run exit 2 naming the conflict's lines, and no file changes, so no conflict
    marker reaches the `CLAUDE.md` every session loads."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    rules = ws / ".ai" / "team-rules.md"
    write(rules, "The team's rules.\nBilling answers on v1 alone.\n")
    assert si(capsys, ws, "--write").code == 0
    first, last = conflict_planted(rules, "Billing answers")
    before = snapshot(ws)
    run = si(capsys, ws, *flags)
    assert run.code == 2, run.out
    assert stop_line(run).startswith(
        f".ai/team-rules.md:{first}: could not measure: a git merge conflict, lines "
        f"{first} to {last}"
    ), run.out
    assert snapshot(ws) == before


@pytest.mark.parametrize("place", ["over the team block", "below it"])
def test_a_conflict_in_claude_md_stops_a_write_only_over_the_team_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], place: str
) -> None:
    """team-project-collaboration#TC-68 on the parent `CLAUDE.md`, as design C3's "Which files"
    (CH-28) words it: a file the team also writes by hand. A conflict over the team block's
    `Services:` line stops the write with exit 2, naming `CLAUDE.md`'s range and a recovery by
    hand, never `git checkout`, and writes nothing; one below the block stops nothing, and the
    write exits 0 keeping the team's lines."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    claude = ws / "CLAUDE.md"
    if place == "below it":
        write(claude, f"{written(claude)}\nA note the team wrote.\n")
        starts = "A note the team wrote."
    else:
        starts = "Services:"
    lines = written(claude).split("\n")
    (at,) = [n for n, line in enumerate(lines) if line.startswith(starts)]
    lines[at : at + 1] = [
        "<<<<<<< HEAD",
        lines[at],
        "=======",
        f"{lines[at]} theirs",
        ">>>>>>> theirs",
    ]
    write(claude, "\n".join(lines))
    before = snapshot(ws)
    run = si(capsys, ws, "--write")
    if place == "below it":
        assert run.code == 0, run.out
        assert "merge conflict" not in run.out
        assert ">>>>>>> theirs" in written(claude)
        return
    assert run.code == 2, run.out
    stop = stop_line(run)
    assert stop.startswith(
        f"CLAUDE.md:{at + 1}: could not measure: a git merge conflict, lines {at + 1} to "
        f"{at + 5}, over its {TEAM_BLOCK} block; "
    ), stop
    assert "Resolve this conflict in CLAUDE.md by hand" in stop, stop
    assert "git checkout" not in stop, stop
    assert snapshot(ws) == before


def stray_added(ws: Path, name: str = "scratch") -> None:
    """A git folder of the member's own beside the services, with a source file."""
    git_init(ws / name)
    write(ws / name / "AGENTS.md", f"# {name}\n")


def test_a_git_folder_with_no_row_is_listed_and_gets_no_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-72: W2's map holds orders and billing; a git folder
    `scratch` is added. The dry run lists it as not in the team map; after the write there is
    no scratch row and no scratch entry."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    stray_added(ws)
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    assert section_lines(dry, STRAY_SECTION) == [
        "not in the team map: scratch: it gets a row only when a write names it: "
        '--add "scratch"'
    ], dry.out
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert sorted(rows_of(written(map_of(ws)))) == ["billing", "orders"]
    assert entry_of(ws, "scratch") == []


def test_the_printed_add_command_quotes_a_name_and_runs_as_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-72, its CH-28 run: as TC-72 with a git folder `my scratch`.
    The printed `--add` command quotes the name, and that command, split as a shell splits it
    and run as printed, writes the row."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    stray_added(ws, "my scratch")
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    (line,) = section_lines(dry, STRAY_SECTION)
    assert line == (
        "not in the team map: my scratch: it gets a row only when a write names it: "
        '--add "my scratch"'
    ), dry.out
    words = shlex.split(line.rpartition(": ")[2])
    assert words == ["--add", "my scratch"]
    run = si(capsys, ws, "--write", *words)
    assert run.code == 0, run.out
    assert sorted(rows_of(written(map_of(ws)))) == ["billing", "my scratch", "orders"]


@pytest.mark.parametrize(
    ("name", "said"),
    [
        ("caf\u00e9", "cannot be written into a table cell"),
        ("$(touch PWNED)", "a character that a shell reads"),
        ("100%", "a character that a shell reads"),
        ("(group) @scope", None),
    ],
)
def test_no_add_flag_is_printed_that_would_fail_or_that_a_shell_would_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, said: str | None
) -> None:
    """A git folder with no row whose name no table cell can hold, or holds a character some
    shell reads inside double quotes: the dry run and the write name the reason and the way out,
    a rename with a warning about the data volume that hangs on the old name, print no `--add`,
    and exit 0. The control, a name with a space and signs no shell reads there, keeps its
    flag."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    stray_added(ws, name)
    for flags in ((), ("--write",)):
        run = si(capsys, ws, *flags)
        assert run.code == 0, run.out
        (line,) = section_lines(run, STRAY_SECTION)
        if said is None:
            assert line.endswith(f'--add "{name}"'), line
        else:
            assert said in line and "; rename the folder" in line, line
            assert "Compose file" in line and "data volume" in line, line
            assert "--add" not in line


def test_a_held_service_whose_name_a_shell_reads_gets_no_accept_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A service named `$(touch PWNED)`, given a row by name, then held: its value is named as not
    applied, and the last line gives the reason no flag is printed in its place."""
    name = "$(touch PWNED)"
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    stray_added(ws, name)
    assert si(capsys, ws, "--write", "--add", name).code == 0
    write(ws / name / "AGENTS.md", "# x\n\nTest command: make check\n")
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    held = held_lines(dry)
    assert held[0].startswith(f"{name}: your clone differs"), held
    assert "a character that a shell reads" in held[-1], held
    assert "--accept" not in "\n".join(held), held


@pytest.mark.parametrize("flag", ["--add", "--accept"])
def test_the_flag_a_stop_line_echoes_runs_no_command_in_a_posix_shell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flag: str
) -> None:
    """A flag that names no service, its value holding `$(...)`, a backtick, a double quote and a
    backslash: the stop line echoes it quoted. Run through `sh`, the echoed words are the flag and
    the name as typed, and no command inside the name ran. Skipped, and counted, with no `sh`."""
    shell = shutil.which("sh")
    if shell is None:
        pytest.skip("no sh here: counted")
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    name = '$(touch PWNED)`touch PWNED`"\\'
    stop = stop_line(si(capsys, ws, "--write", flag, name))
    echoed = stop.removeprefix("could not measure: ").partition(": the team")[0]
    empty = tmp_path / "empty"
    empty.mkdir()
    done = subprocess.run(
        [shell],
        input=f"printf '%s|' {echoed}\n",
        cwd=empty,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (done.returncode, done.stdout) == (0, f"{flag}|{name}|"), done.stderr
    assert list(empty.iterdir()) == []


def test_add_gives_a_named_git_folder_a_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-73: as TC-72, then `--write --add scratch`: a scratch row
    exists, with its entry."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    stray_added(ws)
    run = si(capsys, ws, "--write", "--add", "scratch")
    assert run.code == 0, run.out
    assert sorted(rows_of(written(map_of(ws)))) == ["billing", "orders", "scratch"]
    assert entry_of(ws, "scratch")[:1] == ["service scratch"]
    assert NOT_IN_MAP not in run.out


def test_the_first_write_takes_every_child_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-74: no map yet; orders, billing and a git folder scratch.
    The first write gives three rows: before a map exists every child is a service. And so does
    the old layout, which design C3 keeps as before (CH-26): with the map written and a second
    git folder `notes` added, the way back (`--in-agents-md --write`) gives `notes` a row too,
    listing nothing as not in the team map."""
    ws, _ = fl_with_map_folder(tmp_path)
    for name in ("shipping", "portal"):
        _remove_tree(ws / name)
    stray_added(ws)
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    assert sorted(rows_of(written(map_of(ws)))) == ["billing", "orders", "scratch"]
    assert NOT_IN_MAP not in run.out
    stray_added(ws, "notes")
    back = si(capsys, ws, "--write", IN_AGENTS_MD)
    assert back.code == 0, back.out
    assert sorted(rows_of(written(ws / "AGENTS.md"))) == [
        "billing",
        "notes",
        "orders",
        "scratch",
    ]
    assert NOT_IN_MAP not in back.out


def test_add_of_a_name_that_is_no_folder_is_refused_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-166 (Q-03): as TC-72, then `--write --add scrach`, a
    name no folder of the team project has: exit 2, the line naming `scrach` as no folder of
    the team project, and the map file and the parent `CLAUDE.md` byte-identical. The positive
    precondition, in the same fixture: `--add scratch` writes a row."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    stray_added(ws)
    claude = ws / "CLAUDE.md"
    before = (map_of(ws).read_bytes(), claude.read_bytes())
    run = si(capsys, ws, "--write", "--add", "scrach")
    assert run.code == 2, run.out
    assert run.lines[-1] == service_index.STOPPED, run.out
    stop = stop_line(run)
    assert stop.startswith('could not measure: --add "scrach": '), stop
    assert "no folder scrach that is a service repository" in stop, stop
    assert (map_of(ws).read_bytes(), claude.read_bytes()) == before
    assert si(capsys, ws, "--write", "--add", "scratch").code == 0
    assert "scratch" in rows_of(written(map_of(ws)))


def test_a_dry_run_right_after_a_write_says_no_file_changes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-79 (AC-31): right after a write, the dry run ends with
    `<file>: no change` for each file it composes, and a second write leaves the map file,
    `AGENTS.md` and `CLAUDE.md` byte-identical. The control, an edit of orders accepted in the
    dry run, says the map file changes."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    files = (map_of(ws), ws / "AGENTS.md", ws / "CLAUDE.md")
    before = [path.read_bytes() for path in files]
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    assert file_report(dry) == [
        "CLAUDE.md: no change",
        f"{MAP_FILE.as_posix()}: no change",
        "AGENTS.md: no change",
    ], dry.out
    assert si(capsys, ws, "--write").code == 0
    assert [path.read_bytes() for path in files] == before
    p_edit(ws)
    control = si(capsys, ws, "--accept", "orders")
    assert f"{MAP_FILE.as_posix()}: changes" in file_report(control), control.out


def test_the_old_layout_names_a_linked_claude_md_that_still_holds_a_team_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-194, its CH-24 run: a team folder after a write, its
    `CLAUDE.md` holding the team block then given a second name (a hard link), so it is a link
    that still holds the block. An `--in-agents-md` dry run, then a write, each exit 0 and
    print one line saying the old layout gets no team block, that `CLAUDE.md` is a link left as
    it is with its block; `CLAUDE.md` is byte-identical. Skipped and counted where the system
    cannot make a hard link."""
    ws = team_folder(tmp_path)
    parent_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    path = ws / "CLAUDE.md"
    assert team_block_of(ws), "the positive precondition: the write left a team block"
    try:
        os.link(path, ws / "CLAUDE-second-name.md")
    except OSError as error:
        pytest.skip(f"no hard link here ({type(error).__name__}): counted")
    before = path.read_bytes()
    for flags in ((), ("--write",)):
        run = si(capsys, ws, IN_AGENTS_MD, *flags)
        assert run.code == 0, (flags, run.out)
        said = [
            line for line in run.lines if TEAM_BLOCK in line and "old layout" in line
        ]
        assert len(said) == 1, (flags, run.out)
        assert (
            "CLAUDE.md is a link, left as it is with the team-block block an earlier "
            "write left there" in said[0]
        ), said
        assert path.read_bytes() == before, flags


def test_a_held_cell_filled_from_two_files_names_each_file_with_its_own_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-65, its CH-29 run: W2 written while orders declared no
    interface (its OpenAPI document removed), so its Produces cell is `-`; then two `.proto`
    files each declare one service. Orders is held, and the line of that cell names each file
    and line with the value read there, never one file with the whole cell."""
    ws = w2_before_its_write(tmp_path)
    (ws / ORDERS_OPENAPI).unlink()
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    assert cell_of(ws, "orders", PRODUCES_COLUMN) == "-"
    proto = 'syntax = "proto3";\npackage orders.v1;\nservice {name} {{}}\n'
    write(ws / "orders" / "api" / "a.proto", proto.format(name="OrdersApi"))
    write(ws / "orders" / "api" / "b.proto", proto.format(name="RefundsApi"))
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    held = [line for line in held_lines(dry) if " not applied" in line]
    assert held == [
        "orders: Produces - -> OrdersApi@v1, RefundsApi@v1 not applied; "
        "orders/api/a.proto:3 reads OrdersApi@v1; orders/api/b.proto:3 reads RefundsApi@v1"
    ], dry.out


# --- team-project-collaboration, design C2: monorepo services ----------------------------------
#
# A monorepo is one repository whose service folders its own declarations, or the lead's list
# `.ai/service-folders.txt`, name. Each case builds one under `tmp_path`, `git add`s the files
# it says are tracked, and runs the discovery or `service-index` on its top folder.

SERVICE_FOLDERS_SECTION = "service folders"
LEAD_LIST = ".ai/service-folders.txt"


def monorepo(
    root: Path, files: Mapping[str, str], untracked: Sequence[str] = ()
) -> Path:
    """A repository at `root` holding `files`, every one of them tracked by git (`git add`)
    but those `untracked` names; returns `root`."""
    for relative, text in files.items():
        write(root / relative, text)
    git_init(root)
    tracked = [name for name in files if name not in untracked]
    for start in range(0, len(tracked), 500):
        done = subprocess.run(
            ["git", "-C", str(root), "add", "--", *tracked[start : start + 500]],
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
    return root


def package(name: str, test: str | None = None) -> str:
    """A `package.json` named `name`, with `scripts.test` when `test` is given."""
    body: dict[str, object] = {"name": name}
    if test is not None:
        body["scripts"] = {"test": test}
    return json.dumps(body, indent=2) + "\n"


def workspaces(*patterns: str) -> str:
    """A root `package.json` whose `workspaces` lists `patterns`."""
    return json.dumps({"name": "shop", "workspaces": list(patterns)}, indent=2) + "\n"


def discovered(root: Path) -> list[str]:
    """The service folders the discovery finds at `root`, by name."""
    repositories, _ = service_index.discover_service_folders(root)
    return [repository.name for repository in repositories]


def refusal(root: Path) -> str:
    """What stops the discovery at `root`: it must stop, listing no folder."""
    with pytest.raises(spec_tables.CouldNotMeasure) as stopped:
        service_index.discover_service_folders(root)
    return stopped.value.what


def test_npm_workspaces_with_an_exclusion_find_the_declared_folders(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-03: `package.json` `"workspaces": ["apps/*",
    "!apps/legacy"]`, and `apps/web`, `apps/admin` and `apps/legacy` each with a tracked
    `package.json`: `apps/admin` and `apps/web` are found, `apps/legacy` is not."""
    root = monorepo(
        tmp_path / "shop",
        {
            "package.json": workspaces("apps/*", "!apps/legacy"),
            "apps/web/package.json": package("web"),
            "apps/admin/package.json": package("admin"),
            "apps/legacy/package.json": package("legacy"),
        },
    )
    assert discovered(root) == ["apps/admin", "apps/web"]


def test_yarns_packages_object_form_is_read(tmp_path: Path) -> None:
    """team-project-collaboration#TC-04: `"workspaces": {"packages": ["services/*"]}` finds
    the tracked `services/api`."""
    root = monorepo(
        tmp_path / "shop",
        {
            "package.json": json.dumps({"workspaces": {"packages": ["services/*"]}}),
            "services/api/package.json": package("api"),
        },
    )
    assert discovered(root) == ["services/api"]


def test_a_pnpm_block_sequence_with_a_globstar_and_an_exclusion(tmp_path: Path) -> None:
    """team-project-collaboration#TC-05: `pnpm-workspace.yaml` `packages:` as a block sequence
    `- 'packages/**'` and `- '!**/test/**'`; `packages/core` and `packages/core/test` hold
    tracked manifests: `packages/core` is found, `packages/core/test` is not."""
    root = monorepo(
        tmp_path / "shop",
        {
            "pnpm-workspace.yaml": "packages:\n  - 'packages/**'\n  - '!**/test/**'\n",
            "packages/core/package.json": package("core"),
            "packages/core/test/package.json": package("core-test"),
        },
    )
    assert discovered(root) == ["packages/core"]


def test_lerna_packages_are_read(tmp_path: Path) -> None:
    """team-project-collaboration#TC-06: `lerna.json` `"packages": ["libs/*"]` finds the
    tracked `libs/a`."""
    root = monorepo(
        tmp_path / "shop",
        {
            "lerna.json": json.dumps({"packages": ["libs/*"]}),
            "libs/a/package.json": package("a"),
        },
    )
    assert discovered(root) == ["libs/a"]


def test_uv_members_and_exclude_and_the_root_is_only_noted(tmp_path: Path) -> None:
    """team-project-collaboration#TC-07: `[tool.uv.workspace]` `members = ["packages/*"]`,
    `exclude = ["packages/seeds"]`; `packages/billing` is found, `packages/seeds` is not, and
    the root is noted, never a row."""
    root = monorepo(
        tmp_path / "shop",
        {
            "pyproject.toml": (
                '[project]\nname = "shop"\n\n[tool.uv.workspace]\n'
                'members = ["packages/*"]\nexclude = ["packages/seeds"]\n'
            ),
            "packages/billing/pyproject.toml": '[project]\nname = "billing"\n',
            "packages/seeds/pyproject.toml": '[project]\nname = "seeds"\n',
        },
    )
    repositories, lines = service_index.discover_service_folders(root)
    assert [repository.name for repository in repositories] == ["packages/billing"]
    assert any(
        line.startswith("pyproject.toml: ") and "top folder" in line for line in lines
    ), lines


def test_cargo_members_with_a_question_mark_and_exclude(tmp_path: Path) -> None:
    """team-project-collaboration#TC-08: Cargo `members = ["crates/*", "tools/gen?"]`,
    `exclude = ["crates/old"]`: `crates/orders` and `tools/gen1` are found, `crates/old` is
    not."""
    crate = '[package]\nname = "{name}"\nversion = "0.1.0"\n'
    root = monorepo(
        tmp_path / "shop",
        {
            "Cargo.toml": (
                '[workspace]\nmembers = ["crates/*", "tools/gen?"]\n'
                'exclude = ["crates/old"]\n'
            ),
            "crates/orders/Cargo.toml": crate.format(name="orders"),
            "crates/old/Cargo.toml": crate.format(name="old"),
            "tools/gen1/Cargo.toml": crate.format(name="gen1"),
        },
    )
    assert discovered(root) == ["crates/orders", "tools/gen1"]


def test_go_work_uses_and_the_root_is_noted(tmp_path: Path) -> None:
    """team-project-collaboration#TC-09: `go.work` `use (./services/orders ./services/billing
    .)` with a `go.mod` in each folder: both services are found; `.` is noted as the root and
    is no row."""
    root = monorepo(
        tmp_path / "shop",
        {
            "go.work": "go 1.22\n\nuse (\n\t./services/orders\n\t./services/billing\n\t.\n)\n",
            "go.mod": "module example.test/shop\n",
            "services/orders/go.mod": "module example.test/orders\n",
            "services/billing/go.mod": "module example.test/billing\n",
        },
    )
    repositories, lines = service_index.discover_service_folders(root)
    assert [repository.name for repository in repositories] == [
        "services/billing",
        "services/orders",
    ]
    assert "go.work:6: . names the repository's top folder" in "\n".join(lines), lines


def test_an_untracked_manifest_adds_no_folder(tmp_path: Path) -> None:
    """team-project-collaboration#TC-12: as TC-03, plus `apps/scratch/package.json` that git
    does not track: `apps/scratch` is not found. The control, the same file tracked, is."""
    files = {
        "package.json": workspaces("apps/*", "!apps/legacy"),
        "apps/web/package.json": package("web"),
        "apps/admin/package.json": package("admin"),
        "apps/scratch/package.json": package("scratch"),
    }
    root = monorepo(tmp_path / "shop", files, untracked=["apps/scratch/package.json"])
    assert discovered(root) == ["apps/admin", "apps/web"]
    control = monorepo(tmp_path / "control", files)
    assert discovered(control) == ["apps/admin", "apps/scratch", "apps/web"]


def test_a_nested_service_folder_is_skipped_by_the_outer_ones_walk(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-152: `packages/core` and `packages/core/plugin` both
    declared, each with its own manifest and OpenAPI document: `packages/core`'s Language and
    Produces are read without the files under `packages/core/plugin`, which its own row
    reads."""
    api = "openapi: 3.0.0\ninfo:\n  title: {name}\n  version: v1\n"
    root = monorepo(
        tmp_path / "shop",
        {
            "package.json": workspaces("packages/core", "packages/core/plugin"),
            "packages/core/package.json": package("core"),
            "packages/core/openapi.yaml": api.format(name="core-api"),
            "packages/core/plugin/package.json": package("plugin"),
            "packages/core/plugin/pyproject.toml": '[project]\nname = "plugin"\n',
            "packages/core/plugin/openapi.yaml": api.format(name="plugin-api"),
        },
    )
    indexes = {
        index.repository.name: index
        for index in service_index.index_workspace(root, root)
    }
    assert sorted(indexes) == ["packages/core", "packages/core/plugin"]
    core = indexes["packages/core"]
    assert core.cell(service_index.PRODUCES) == "core-api@v1"
    assert core.cell(service_index.LANGUAGE) == "JavaScript"
    assert all("plugin" not in path.as_posix() for path in core_paths(core)), (
        core_paths(core)
    )
    plugin = indexes["packages/core/plugin"]
    assert plugin.cell(service_index.PRODUCES) == "plugin-api@v1"
    assert plugin.cell(service_index.LANGUAGE) == "Python"


def core_paths(index: service_index.RepositoryIndex) -> list[Path]:
    """Every file `index` took a value from or listed, relative to its folder."""
    root = index.repository.path
    return [item.path.relative_to(root) for item in (*index.found, *index.listed)]


def test_a_link_met_by_a_pattern_is_named_and_never_entered(tmp_path: Path) -> None:
    """team-project-collaboration#TC-134: `apps/linked` is a link to a folder outside the
    repository; pattern `apps/*`, and `apps/**`: the link is named and not entered, so no
    folder under it is listed. Skipped, and counted, where no link can be made."""
    outside = tmp_path / "outside"
    write(outside / "inner" / "package.json", package("inner"))
    root = monorepo(
        tmp_path / "shop",
        {
            "package.json": workspaces("apps/*"),
            "apps/web/package.json": package("web"),
        },
    )
    _link_to(root / "apps" / "linked", outside)
    skipped = frozenset({"node_modules"})
    for parts in (("apps", "*"), ("apps", "**")):
        expansion = workspace.expand_pattern(root, parts, skipped)
        assert expansion.links == ("apps/linked",), parts
        assert all(
            "linked" not in folder.relative_to(root).as_posix()
            for folder in expansion.folders
        ), (parts, expansion.folders)
    repositories, lines = service_index.discover_service_folders(root)
    assert [repository.name for repository in repositories] == ["apps/web"]
    assert any("meets the link apps/linked" in line for line in lines), lines


# Each refused shape, the file that holds it, and the words of its reason.
REFUSED_SHAPES = {
    "TC-132": ({"package.json": workspaces("../outside/*")}, "a .. segment"),
    "TC-133": ({"go.work": "go 1.22\n\nuse /abs/mod\n"}, "an absolute path"),
    "TC-135": (
        {"pnpm-workspace.yaml": "packages: &a\n  - 'apps/*'\n"},
        "an anchor",
    ),
    "TC-144": ({"package.json": workspaces("apps\\web")}, "a backslash"),
    "TC-145": ({"package.json": workspaces("apps/{a,b}")}, "braces"),
    "TC-146": ({"package.json": workspaces("apps/[ab]")}, "a character class"),
    "TC-147": ({"package.json": workspaces("apps/\u0007web")}, "a control character"),
    "TC-148": ({"pnpm-workspace.yaml": "packages: |\n  apps/*\n"}, "a block scalar"),
    "TC-149": (
        {"pnpm-workspace.yaml": "packages:\n  - *a\n"},
        "an anchor, an alias",
    ),
    "TC-150": ({"pnpm-workspace.yaml": "packages: !!str apps/*\n"}, "a tag"),
}


@pytest.mark.parametrize("case", sorted(REFUSED_SHAPES))
def test_a_refused_pattern_or_form_stops_the_discovery_naming_why(
    tmp_path: Path, case: str
) -> None:
    """team-project-collaboration#TC-132, #TC-133, #TC-135 and #TC-144 to #TC-150: each refused
    shape stops the discovery with its reason, and no folder is listed: a folder `apps/web`
    with a tracked `package.json` and `go.mod`, which a pattern the reader accepts finds (the
    control), is not returned. Nothing is listed outside the repository either: the `..` case's
    target holds a manifest of its own."""
    files, reason = REFUSED_SHAPES[case]
    write(tmp_path / "outside" / "evil" / "package.json", package("evil"))
    root = monorepo(
        tmp_path / "shop",
        {
            **files,
            "apps/web/package.json": package("web"),
            "apps/web/go.mod": "module example.test/web\n",
        },
    )
    assert reason in refusal(root), refusal(root)
    control = monorepo(
        tmp_path / "control",
        {
            "package.json": workspaces("apps/*"),
            "apps/web/package.json": package("web"),
        },
    )
    assert discovered(control) == ["apps/web"]


# TC-10's monorepo: two declared service folders, each with an `AGENTS.md` and a test script, and
# the root lock file that names npm.
MONOREPO_FILES: Mapping[str, str] = {
    "package.json": workspaces("apps/*", "services/api"),
    "package-lock.json": "{}\n",
    "apps/web/package.json": package("web", "vitest run"),
    "apps/web/AGENTS.md": "# web\n",
    "services/api/package.json": package("api", "jest"),
    "services/api/AGENTS.md": "# api\n",
}


def written_monorepo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], **extra: str
) -> Path:
    """TC-10's monorepo, with `extra` files, written once with `--write`."""
    root = monorepo(tmp_path / "shop", {**MONOREPO_FILES, **extra})
    run = si(capsys, root, "--tracked-location", str(root), "--write")
    assert run.code == 0, run.out
    return root


def test_a_monorepos_declared_folders_become_rows_and_the_root_claude_md_takes_the_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-10: a repository whose `package.json` declares `apps/web`
    and `services/api`, each with an `AGENTS.md` and a test script. `--write` gives 2 rows with
    Rules files `apps/web/AGENTS.md` and `services/api/AGENTS.md`, a test command each and
    Clone URL `-`; the repository root's `CLAUDE.md` holds the team block, and no service
    folder gets a `CLAUDE.md`."""
    root = written_monorepo(tmp_path, capsys)
    rows = rows_of(written(map_of(root)))
    assert list(rows) == ["apps/web", "services/api"]
    for name, row in rows.items():
        cells = dict(row.cells)
        assert cells["Rules file"] == f"{name}/AGENTS.md", cells
        assert cells["Test command"] == f"`npm test` in {name}", cells
        assert clone_cell(row) == "-", cells
    block = team_block_of(root)
    assert "## Team map" in block and "Services: apps/web, services/api" in block, block
    for name in rows:
        assert not (root / name / "CLAUDE.md").exists(), name


def test_the_leads_list_is_the_only_source_and_names_the_declaration_left_unread(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-11: as TC-10, plus `.ai/service-folders.txt` holding
    `apps/web`: the dry run proposes the row `apps/web` only and names `package.json` as a
    declaration it did not read."""
    root = monorepo(
        tmp_path / "shop",
        {**MONOREPO_FILES, LEAD_LIST: "# the lead's list\napps/web\n"},
    )
    dry = si(capsys, root, "--tracked-location", str(root))
    assert dry.code == 0, dry.out
    assert list(rows_of(dry.out)) == ["apps/web"], dry.out
    listed = run_section(dry, SERVICE_FOLDERS_SECTION)
    assert f"apps/web: from {LEAD_LIST}:2 apps/web" in listed, listed
    assert f"package.json: not read: {LEAD_LIST} is the only source" in listed, listed


def test_the_first_dry_run_lists_every_declared_folder_with_its_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-13: as TC-03, plus a tracked library member `packages/ui`
    declared by `"packages/*"`: the first dry run lists `packages/ui` among the candidates,
    naming `package.json` as its source."""
    root = monorepo(
        tmp_path / "shop",
        {
            "package.json": workspaces("apps/*", "!apps/legacy", "packages/*"),
            "apps/web/package.json": package("web"),
            "apps/admin/package.json": package("admin"),
            "apps/legacy/package.json": package("legacy"),
            "packages/ui/package.json": package("ui"),
        },
    )
    dry = si(capsys, root, "--tracked-location", str(root))
    assert dry.code == 0, dry.out
    listed = run_section(dry, SERVICE_FOLDERS_SECTION)
    line = line_of(root / "package.json", '"workspaces"')
    assert f"packages/ui: from package.json:{line} packages/*" in listed, listed
    assert not any(item.startswith("apps/legacy") for item in listed), listed


def test_a_repository_with_no_declaration_and_no_list_stops_naming_the_list_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-14: a repository with folders `a` and `b` and no
    declaration or `.ai/service-folders.txt`: `--write` exits 2, the stop line names the list
    file, and no file is created or changed."""
    root = monorepo(tmp_path / "shop", {"a/main.py": "", "b/main.py": ""})
    before = snapshot(root)
    run = si(capsys, root, "--tracked-location", str(root), "--write")
    assert run.code == 2, run.out
    stop = next(line for line in run.lines if "could not measure" in line)
    assert LEAD_LIST in stop, stop
    assert snapshot(root) == before


def test_flow_style_in_pnpm_workspace_stops_the_run_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-15: `pnpm-workspace.yaml` holding `packages: [a, b]`:
    `service-index` exits 2 with a line saying flow style is not read, and `--write` writes
    nothing."""
    root = monorepo(
        tmp_path / "shop",
        {
            "pnpm-workspace.yaml": "packages: [a, b]\n",
            "a/package.json": package("a"),
            "b/package.json": package("b"),
        },
    )
    before = snapshot(root)
    for flags in ((), ("--write",)):
        run = si(capsys, root, "--tracked-location", str(root), *flags)
        assert run.code == 2, run.out
        stop = next(line for line in run.lines if "could not measure" in line)
        assert "pnpm-workspace.yaml:1" in stop and "flow style" in stop, stop
        assert snapshot(root) == before


def test_a_service_folder_with_no_lock_file_reads_the_root_one_and_names_its_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-153: a root `pnpm-lock.yaml`, and `apps/web/package.json`
    with a `test` script and no lock file of its own: the dry run writes the row's test
    command, naming the folder it runs from. The control, no root lock file, lists it instead."""
    files = {
        "package.json": workspaces("apps/*"),
        "pnpm-lock.yaml": "lockfileVersion: '9.0'\n",
        "apps/web/package.json": package("web", "vitest run"),
    }
    root = monorepo(tmp_path / "shop", files)
    dry = si(capsys, root, "--tracked-location", str(root))
    assert dry.code == 0, dry.out
    assert dict(rows_of(dry.out)["apps/web"].cells)["Test command"] == (
        "`pnpm test` in apps/web"
    ), dry.out
    control = monorepo(
        tmp_path / "control",
        {name: text for name, text in files.items() if name != "pnpm-lock.yaml"},
    )
    unlocked = si(capsys, control, "--tracked-location", str(control))
    assert dict(rows_of(unlocked.out)["apps/web"].cells)["Test command"] == "-"


def test_a_root_lock_file_git_does_not_track_names_no_test_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A monorepo that tracks a lock file the kit does not know, and a member's own
    `package-lock.json` at the root that git does not track. The row's test command stays `-`,
    since the map is the team's and the stray file is one member's; `git add` of it, the control,
    gives the command."""
    root = monorepo(
        tmp_path / "shop",
        {
            "package.json": workspaces("apps/*"),
            "bun.lock": "{}\n",
            "package-lock.json": "{}\n",
            "apps/web/package.json": package("web", "vitest run"),
        },
        untracked=["package-lock.json"],
    )
    where = ("--tracked-location", str(root))
    dry = si(capsys, root, *where)
    assert dry.code == 0, dry.out
    assert dict(rows_of(dry.out)["apps/web"].cells)["Test command"] == "-", dry.out
    git_add_all(root)
    tracked = dict(rows_of(si(capsys, root, *where).out)["apps/web"].cells)
    assert tracked["Test command"] == "`npm test` in apps/web", tracked


def many_folders(root: Path, count: int, manifest: bool) -> None:
    """`count` folders `apps/s00001` and on under `root`, each with a `package.json` when
    `manifest`, else empty."""
    for number in range(1, count + 1):
        folder = root / "apps" / f"s{number:05}"
        folder.mkdir(parents=True)
        if manifest:
            (folder / "package.json").write_text(package(folder.name), encoding="utf-8")


def test_more_than_200_service_folders_stops_the_run_with_nothing_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-167: `"workspaces": ["apps/*"]` with 201 folders each
    holding a tracked `package.json`: `--write` exits 2, its line naming the pattern `apps/*`
    and the bound of 200 found, and every file is byte-identical. The positive precondition:
    the same fixture with 200 folders gives 200 candidates."""
    root = tmp_path / "shop"
    many_folders(root, 200, manifest=True)
    monorepo(root, {"package.json": workspaces("apps/*")})
    git_add_all(root)
    assert len(discovered(root)) == 200
    write(root / "apps" / "s00201" / "package.json", package("s00201"))
    git_add_all(root)
    before = snapshot(root)
    run = si(capsys, root, "--tracked-location", str(root), "--write")
    assert run.code == 2, run.out
    stop = next(line for line in run.lines if "could not measure" in line)
    assert "apps/*" in stop and "200" in stop, stop
    assert snapshot(root) == before


def git_add_all(root: Path) -> None:
    done = subprocess.run(
        ["git", "-C", str(root), "add", "-A"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr


def test_a_pattern_listing_more_than_20000_folders_stops_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-168: `"workspaces": ["apps/*"]`, one tracked
    `apps/web/package.json` and 20,000 empty folders under `apps/`, so `apps/*` lists 20,001:
    `--write` exits 2, its line naming the pattern `apps/*` and the bound of 20,000 listed,
    every file byte-identical. The positive precondition: with 19,999 empty folders (20,000
    listed) the run goes to the end."""
    root = monorepo(
        tmp_path / "shop",
        {"package.json": workspaces("apps/*"), "apps/web/package.json": package("web")},
    )
    many_folders(root, 19_999, manifest=False)
    dry = si(capsys, root, "--tracked-location", str(root))
    assert dry.code == 0, dry.out
    assert list(rows_of(dry.out)) == ["apps/web"]
    (root / "apps" / "s20000").mkdir()
    before = snapshot(root)
    run = si(capsys, root, "--tracked-location", str(root), "--write")
    assert run.code == 2, run.out
    stop = next(line for line in run.lines if "could not measure" in line)
    assert "apps/*" in stop and "20,000" in stop, stop
    assert snapshot(root) == before


def test_a_monorepo_service_folder_is_scaffolded_with_no_ai_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-30: a monorepo root with a folder `apps/web` holding only
    `package.json`: `scaffold --no-ai-folder "<abs>/apps/web"` writes `apps/web/AGENTS.md` and
    `apps/web/CLAUDE.md`, and `apps/web/.ai` does not exist. The control, the same scaffold
    with no option, places `.ai/`; and the option with `--team-pack` is refused, nothing
    written."""
    root = monorepo(
        tmp_path / "shop",
        {"package.json": workspaces("apps/*"), "apps/web/package.json": package("web")},
    )
    web = root / "apps" / "web"
    assert main(["scaffold", "--no-ai-folder", str(web)]) == 0
    capsys.readouterr()
    assert (web / "AGENTS.md").is_file() and (web / "CLAUDE.md").is_file()
    assert not (web / ".ai").exists()
    both = root / "apps" / "both"
    both.mkdir()
    assert main(["scaffold", "--no-ai-folder", "--team-pack", "core", str(both)]) == 2
    capsys.readouterr()
    assert list(both.iterdir()) == []
    control = root / "apps" / "admin"
    control.mkdir()
    assert main(["scaffold", str(control)]) == 0
    capsys.readouterr()
    assert (control / ".ai").is_dir()


UNTRACKED_NOTE = "not read: untracked; it changes no row"


def test_an_untracked_lead_list_is_named_and_the_tracked_declaration_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-11, its CH-34 run (AC-31): as TC-10, plus a member's
    `.ai/service-folders.txt` holding `apps/web` that git does not track. The dry run proposes
    both declared rows, as `package.json` gives them, and names the list `not read: untracked`;
    the control, the same list tracked, is TC-11's run: `apps/web` alone."""
    files = {**MONOREPO_FILES, LEAD_LIST: "apps/web\n"}
    root = monorepo(tmp_path / "shop", files, untracked=[LEAD_LIST])
    dry = si(capsys, root, "--tracked-location", str(root))
    assert dry.code == 0, dry.out
    assert list(rows_of(dry.out)) == ["apps/web", "services/api"], dry.out
    listed = run_section(dry, SERVICE_FOLDERS_SECTION)
    assert f"{LEAD_LIST}: {UNTRACKED_NOTE}" in listed, listed
    control = monorepo(tmp_path / "control", files)
    tracked = si(capsys, control, "--tracked-location", str(control))
    assert list(rows_of(tracked.out)) == ["apps/web"], tracked.out


def test_an_untracked_declaration_adds_no_row_and_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-12, its CH-34 run (AC-31): a repository whose only
    declaration, a root `package.json` declaring `apps/*`, is a member's file git does not
    track, with `apps/web` tracked. The run takes no row from it: it stops naming the list file,
    and names `package.json` as `not read: untracked`, nothing written. The control, the same
    file tracked, gives the row."""
    files = {
        "package.json": workspaces("apps/*"),
        "apps/web/package.json": package("web"),
    }
    root = monorepo(tmp_path / "shop", files, untracked=["package.json"])
    assert discovered(root) == []
    before = snapshot(root)
    run = si(capsys, root, "--tracked-location", str(root), "--write")
    assert run.code == 2, run.out
    stop = next(line for line in run.lines if "could not measure" in line)
    assert LEAD_LIST in stop and f"package.json: {UNTRACKED_NOTE}" in stop, stop
    assert snapshot(root) == before
    control = monorepo(tmp_path / "control", files)
    assert discovered(control) == ["apps/web"]


def test_a_lead_list_line_naming_no_tracked_folder_is_noted_with_its_spelling(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-11, its second CH-34 run: the lead's list names `apps/web`,
    `apps/wbe`, which is no folder, and `Apps/Admin`, a folder spelled `apps/admin` on disk.
    Only `apps/web` is a row, on every system: a literal line matches its folder's spelling
    exactly. Each other line gets a note naming the file and line, the second with the on-disk
    spelling; `apps/web`'s line gets none."""
    root = monorepo(
        tmp_path / "shop",
        {
            LEAD_LIST: "apps/web\napps/wbe\nApps/Admin\n",
            "apps/web/package.json": package("web"),
            "apps/admin/package.json": package("admin"),
        },
    )
    dry = si(capsys, root, "--tracked-location", str(root))
    assert dry.code == 0, dry.out
    assert list(rows_of(dry.out)) == ["apps/web"], dry.out
    listed = run_section(dry, SERVICE_FOLDERS_SECTION)
    dead = [line for line in listed if "names no folder git tracks" in line]
    assert dead == [
        f"{LEAD_LIST}:2: apps/wbe names no folder git tracks; it adds no row",
        f"{LEAD_LIST}:3: Apps/Admin names no folder git tracks; it adds no row; on disk "
        "it is spelled apps/admin",
    ], listed


# --- a repository inside a monorepo's root -----------------------------------------------------


def team_project_run(
    capsys: pytest.CaptureFixture[str], action: str, folder: Path, *flags: str
) -> Run:
    """`team-project <action> --project <folder> [flags]`, in-process."""
    code = main(["team-project", action, "--project", str(folder), *flags])
    return Run(code, capsys.readouterr().out)


def repository_inside(root: Path, name: str) -> Path:
    """A repository of its own at `<root>/<name>` with one commit, as a submodule or a member's
    clone is; `git add` in `root` would record it as a gitlink."""
    inside = root / name
    write(inside / "README.md", f"# {name}\n")
    git_init(inside)
    git_add_all(inside)
    git_done(
        inside,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
        "commit",
        "-q",
        "-m",
        "first",
    )
    return inside


@pytest.mark.parametrize("submodule", [True, False], ids=["submodule", "clone"])
def test_a_tracked_lead_list_keeps_a_monorepo_one_whatever_repository_sits_inside_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], submodule: bool
) -> None:
    """A monorepo whose lead's list git tracks holds a repository of its own at `tools`: the
    index gives the list's rows and none for `tools`, the lookup measures the service folder, and
    `team-project status` checks the team block and lists no service."""
    root = monorepo(tmp_path / "shop", {**MONOREPO_FILES, LEAD_LIST: "apps/web\n"})
    repository_inside(root, "tools")
    if submodule:
        git_add_all(root)
    run = si(capsys, root, "--tracked-location", str(root), "--write")
    assert run.code == 0, run.out
    assert list(rows_of(written(map_of(root)))) == ["apps/web"], run.out
    git_add_all(root)
    assert main(["team-map", "--workspace", str(root), "--service", "apps/web"]) == 0
    looked_up = capsys.readouterr()
    assert "freshness apps/web: unchanged" in looked_up.out, looked_up
    status = team_project_run(capsys, "status", root)
    assert "team block: current" in status.out, status.out
    assert "services in" not in status.out and "apps/web:" not in status.out, status.out


def test_a_repository_below_a_folder_of_a_monorepo_is_no_service_to_move(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A monorepo with a repository at `third_party/proto`: its services are the folders it names, so
    the run has no `not indexed: nested` line, which would say to clone that one into the top folder.
    The control: the same folders with no declaration are a parent layout, and there it has."""
    root = monorepo(tmp_path / "shop", MONOREPO_FILES)
    parent = tmp_path / "parent"
    for folder in (parent, parent / "orders"):
        git_init(folder)
    for folder in (root, parent):
        repository_inside(folder, "third_party/proto")
    nested = "not indexed: nested (third_party/proto)"
    run = si(capsys, root, "--tracked-location", str(root))
    assert run.code == 0 and list(rows_of(run.out)) == ["apps/web", "services/api"]
    assert nested not in run.out, run.out
    control = si(capsys, parent, "--tracked-location", str(parent))
    assert nested in control.out, control.out


@pytest.mark.parametrize("lead_list", [False, True], ids=["declaration", "lead-list"])
def test_status_lists_the_services_whose_rows_hold_a_clone_url_unless_the_lead_list_is_tracked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], lead_list: bool
) -> None:
    """A parent-layout team project whose root commits a `go.work` of its own, its one service not
    cloned yet: `team-project status` lists the service as missing with its clone line, since its
    row holds a clone URL. With the lead's list tracked too, the root is a monorepo and no service
    is listed."""
    address = "https://git.example.com/shop/orders.git"
    files = {
        "go.work": "go 1.22\n\nuse ./orders\n",
        ".ai/team-map.md": (
            "<!-- lemmi-ai-kit:begin team-map -->\n"
            f"{PARENT_LOCATION}\n\n{WRITTEN_HEADER_ROW}\n{'| --- ' * 8}|\n"
            f"| orders | - | - | - | - | - | - | {address} |\n{TEAM_MAP_END}\n"
        ),
    }
    if lead_list:
        files[LEAD_LIST] = "orders\n"
    root = monorepo(tmp_path / "team", files)
    status = team_project_run(capsys, "status", root)
    assert status.code == 1, status.out
    assert ("orders: missing" in status.lines) is not lead_list, status.out
    clone = f"git clone -c core.longpaths=true -- {address} orders"
    assert (clone in status.lines) is not lead_list
    assert f"team block: not current in {root / 'CLAUDE.md'}" in status.out, status.out


@pytest.mark.parametrize("untracked_list", [False, True], ids=["none", "untracked"])
def test_a_repository_inside_with_no_tracked_list_leaves_the_declaration_unread_and_names_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], untracked_list: bool
) -> None:
    """The same monorepo with no lead's list, or with one git does not track: the child
    repository is read as the one service, and one line names the declaration left unread and the
    list to commit, in the index and in `team-project status`. The control, no repository
    inside, prints no such line."""
    files = dict(MONOREPO_FILES)
    if untracked_list:
        files[LEAD_LIST] = "apps/web\n"
    root = monorepo(tmp_path / "shop", files, untracked=[LEAD_LIST])
    control = si(capsys, root, "--tracked-location", str(root), "--write")
    assert control.code == 0, control.out
    assert not [line for line in control.lines if "tools" in line], control.out
    repository_inside(root, "tools")
    dry = si(capsys, root, "--tracked-location", str(root))
    status = team_project_run(capsys, "status", root)
    for run in (dry, status):
        named = [line for line in run.lines if line.startswith("not read: ")]
        assert len(named) == 1, run.out
        assert "package.json" in named[0] and "tools" in named[0], named
        assert LEAD_LIST in named[0] and "commit" in named[0], named
