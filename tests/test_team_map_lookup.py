"""The team-map lookup and the one search behind it, on the three-service fixture in both layouts.

`team-map --workspace <dir> [--service <name>]` prints the team map's table, or one service's
row, and the file it read; it writes nothing. It finds the map through `workspace.find_team_map`,
the search spec-check, brief-check and service-index also call, so the search's own cases
(which copy is read, which pair is one copy, which is could not measure) run here through the
thinnest reader.

- **B0** is `copy_three_service`: the stored fixture, which holds the new layout, the table and
  the overview in `.ai/team-map.md` and in `AGENTS.md` the pointer service-index writes
  (team-map-on-demand-lookup#R1, the operator's answer to #Q-04).
- **B0O** is B0 with `to_old_layout` applied: the table and the overview back in the
  workspace's `AGENTS.md`, and no map file.

Every case runs the CLI in process, reads its exit code and stdout, and where the lookup must
write nothing compares a snapshot of every file before and after.

The file also holds the pointer service-index writes, held to design point 2; the first test of
the room the move frees, on FL, `tests/test_service_index.py`'s four-language copy, with the way
back that would give the room up; and three checks that keep the pointer within its room, out of
every import, and the stored one equal to the one service-index writes.
"""

from __future__ import annotations

import builtins
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest
from test_service_index import (
    CLASS_DEFECTS,
    DAMAGES,
    ORDERS_AGENTS,
    ORDERS_OPENAPI,
    PAST_THE_ROOM,
    REASON_PAIRS,
    REPO_ROOT,
    TITLE,
    W2_PARTS,
    W2_READ_FILES,
    _made_unlistable,  # pyright: ignore[reportPrivateUsage]
    _made_unreadable,  # pyright: ignore[reportPrivateUsage]
    _openapi,  # pyright: ignore[reportPrivateUsage]
    a3_workspace,
    admin_added,
    block_refused,
    bounded,
    by_name_edit,
    by_name_workspace,
    class_table_disagreement,
    damaged,
    digest_of,
    edit,
    entry_of,
    entry_removed,
    git_done,
    line_of,
    map_of,
    monorepo,
    no_folder,
    opened_key,
    opened_under,
    opens_recorded,
    over_in,
    p_edit,
    package,
    padded,
    parts_digest_of,
    piped,
    plant_repository,
    si,
    size_in,
    size_line,
    specs_layout,
    w2_before_its_write,
    without_block,
    workspaces,
    write,
    written,
    written_monorepo,
)
from test_spec_check import (
    CLONE_STATE,
    MAP_FILE,
    MAP_NAMED_PARENT,
    MAP_NAMED_SPECS,
    NO_TEAM_MAP_IN,
    SEARCHED_IN_B0,
    TEAM_MAP_BEGIN,
    TEAM_MAP_END,
    THREE_SERVICE,
    _guard_answering_with,  # pyright: ignore[reportPrivateUsage]
    _link_to,  # pyright: ignore[reportPrivateUsage]
    changed_since_read,
    copy_four_language,
    copy_three_service,
    freshness_workspace,
    git_init,
    parent_layout,
    repeat_line,
    row_number,
    scan_line,
    scan_of,
    snapshot,
    to_old_layout,
    to_specs_layout,
)
from test_spec_check import SERVICES as FL_SERVICES

from lemmi_ai_kit import provenance, scaffold, service_index, spec_tables, workspace
from lemmi_ai_kit.cli import main

# B0's services, in its table's order.
SERVICES = ("orders", "billing", "shipping", "payments")
READ_FROM_MAP = f"read from {MAP_FILE.as_posix()}"
# The reasons `read_table` and `blocks_in` give today, which the lookup prints unchanged.
NO_TABLE = "no table under the team-map block"
SECOND_TABLE = "a second table under the team-map block"
NO_OWNER = "the table under the team-map block has no Owner column"
SIX_CELLS = "a row of the table under the team-map block has 6 cells, its header 7"
NO_END = "a begin marker of team-map with no end marker"
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


# --- the copy, the layouts and the runs -------------------------------------------------------


@pytest.fixture(autouse=True)
def no_ambient_git_config(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every case reads git with no global or system configuration, as
    `tests/test_service_index.py` isolates it (team-map-on-demand-lookup#R20): a developer's
    global ignore of `.ai/` would otherwise turn the cases that probe the map path red.
    Environment variables only, process state the code reads."""
    config = tmp_path_factory.mktemp("git-config") / "config"
    config.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@dataclass(frozen=True)
class Run:
    code: int
    out: str
    err: str

    @property
    def lines(self) -> list[str]:
        return self.out.splitlines()

    @property
    def rows(self) -> list[str]:
        """Every printed line that is a table line, header and delimiter included."""
        return [line for line in self.lines if line.lstrip().startswith("|")]


def lookup(capsys: pytest.CaptureFixture[str], ws: Path | str, *flags: str) -> Run:
    """`team-map --workspace <ws> [flags]` in process. A parser that refuses the command exits
    through `SystemExit`, which is caught and its code kept, so a case reads what was printed
    rather than ending at argparse."""
    try:
        code = main(["team-map", "--workspace", str(ws), *flags])
    except SystemExit as stopped:
        code = stopped.code if isinstance(stopped.code, int) else -1
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def b0o(tmp_path: Path) -> Path:
    """B0O in the parent layout: the table and the overview in `<ws>/AGENTS.md`, no map file."""
    ws = copy_three_service(tmp_path)
    to_old_layout(ws)
    return ws


def s1(tmp_path: Path) -> Path:
    """TC-20's S1: B0O, the old table in `AGENTS.md`, with the map file as the fixture stores
    it put back beside it, which is what a move writes, so the two tables are identical."""
    ws = b0o(tmp_path)
    (ws / MAP_FILE).parent.mkdir()
    shutil.copyfile(THREE_SERVICE / MAP_FILE, ws / MAP_FILE)
    return ws


def lines_of(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def write_lines(path: Path, lines: Sequence[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def table_lines(path: Path) -> list[str]:
    """The one table of `path` as written: header, delimiter and rows."""
    found = [line for line in lines_of(path) if line.startswith("|")]
    assert len(found) >= 2, f"no table in {path.name}"
    return found


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def row_line(path: Path, service: str) -> str:
    """The one table line of `path` whose Service cell is `service`."""
    found = [line for line in table_lines(path)[2:] if cells(line)[0] == service]
    assert len(found) == 1, f"{service}: rows {found} in {path.name}"
    return found[0]


def replace_line(path: Path, old: str, new: Sequence[str]) -> int:
    """Replace the one line of `path` that reads `old` by `new`; the replaced line's number."""
    lines = lines_of(path)
    assert lines.count(old) == 1, f"{old!r} is not exactly one line of {path.name}"
    at = lines.index(old)
    write_lines(path, [*lines[:at], *new, *lines[at + 1 :]])
    return at + 1


def number_of(path: Path, text: str) -> int:
    lines = lines_of(path)
    assert lines.count(text) == 1, f"{text!r} is not exactly one line of {path.name}"
    return lines.index(text) + 1


def set_cell(path: Path, service: str, column: str, value: str) -> None:
    """Write `value` into one cell of the one table of `path`, as a team edits it."""
    header = cells(table_lines(path)[0])
    row = row_line(path, service)
    values = cells(row)
    values[header.index(column)] = value
    replace_line(path, row, ["| " + " | ".join(values) + " |"])


def add_column(path: Path, name: str, value: str) -> None:
    """Add a column `name` at the end of the one table of `path`, `value` in every row."""
    header, delimiter, *rows = table_lines(path)
    replace_line(path, header, [f"{header} {name} |"])
    replace_line(path, delimiter, [f"{delimiter}---|"])
    for row in rows:
        replace_line(path, row, [f"{row} {value} |"])


def only_line(run: Run) -> str:
    assert len(run.lines) == 1, f"not one line: {run.out!r}"
    return run.lines[0]


def names(line: str, path: str) -> bool:
    """Whether `line` names `path` as a whole path, not only as the end of a longer one
    (`AGENTS.md` inside `billing/AGENTS.md`, `.ai/team-map.md` inside `specs/.ai/...`)."""
    return re.search(rf"(?<![\w/.-]){re.escape(path)}", line) is not None


def assert_could_not_measure(run: Run, *named: str, at: str | None = None) -> str:
    """Exit 2 and one could-not-measure line, which starts `<at>: could not measure: ` when `at`
    is given and names each of `named` as a whole path; no table row, no argparse text."""
    assert run.code == 2, f"exit {run.code}: {run.out!r} {run.err!r}"
    line = only_line(run)
    assert ": could not measure: " in line or line.startswith("could not measure: "), (
        line
    )
    # The CLI's crash handler prints a could-not-measure line too: a crash is never the stop
    # line a case expects.
    assert not line.startswith("error: could not measure: unexpected "), line
    if at is not None:
        assert line.startswith(f"{at}: could not measure: "), (at, line)
    for name in named:
        assert names(line, name), f"{name!r} is not named in {line!r}"
    assert not run.rows, run.out
    assert "invalid choice" not in run.err and "usage:" not in run.err, run.err
    return line


# --- the first test: no map anywhere ----------------------------------------------------------


def test_the_lookup_with_no_map_names_every_path_it_searched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-40, red-first: on the landing base the code is 2 as well,
    argparse's for an unknown subcommand, so the red this case records is the missing list."""
    ws = copy_three_service(tmp_path)
    (ws / MAP_FILE).unlink()
    write_lines(ws / "AGENTS.md", ["# AGENTS.md"])
    run = lookup(capsys, ws)
    assert run.code == 2, run
    listed = [
        line.partition(NO_TEAM_MAP_IN)[2]
        for line in run.lines
        if NO_TEAM_MAP_IN in line
    ]
    assert listed == [SEARCHED_IN_B0], run
    assert not run.rows, run.out
    assert "invalid choice" not in run.err and "usage:" not in run.err, run.err


# --- what the lookup prints (C-14) -------------------------------------------------------------


def test_the_lookup_prints_the_whole_table_as_the_map_file_holds_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-36"""
    ws = copy_three_service(tmp_path)
    table = table_lines(ws / MAP_FILE)
    assert [cells(row)[0] for row in table[2:]] == list(SERVICES)
    run = lookup(capsys, ws)
    assert (run.code, run.err) == (0, ""), run
    assert without_tail(run, SERVICES) == [*table, READ_FROM_MAP]


def test_the_lookup_prints_one_service_under_the_header(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-37"""
    ws = copy_three_service(tmp_path)
    header, delimiter, *_ = table_lines(ws / MAP_FILE)
    run = lookup(capsys, ws, "--service", "billing")
    assert (run.code, run.err) == (0, ""), run
    billing = row_line(ws / MAP_FILE, "billing")
    assert without_tail(run, ["billing"]) == [header, delimiter, billing, READ_FROM_MAP]


@pytest.mark.parametrize("layout", ["new-specs", "old"])
def test_the_lookup_names_the_file_it_read_in_each_layout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-on-demand-lookup#TC-38: the new layout in the specs layout, and the old layout on
    B0O (NFR-06); its third row, the interrupted pair, is TC-20's case below."""
    ws = copy_three_service(tmp_path)
    if layout == "new-specs":
        to_specs_layout(ws)
        read = ws / "specs" / MAP_FILE
        expected = "read from specs/.ai/team-map.md"
    else:
        read = to_old_layout(ws)
        expected = "read from AGENTS.md"
    run = lookup(capsys, ws)
    assert (run.code, run.err) == (0, ""), run
    assert without_tail(run, SERVICES) == [*table_lines(read), expected]


def test_the_lookup_prints_the_teams_columns_in_the_teams_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-39"""
    ws = copy_three_service(tmp_path)
    path = ws / MAP_FILE
    header, delimiter, *rows = table_lines(path)
    order = [0, 2, 1, 3, 4, 5, 6]  # Language before Owner
    for line in [header, delimiter, *rows]:
        values = cells(line)
        replace_line(path, line, ["| " + " | ".join(values[at] for at in order) + " |"])
    add_column(path, "Notes", "kept")
    team_header, team_delimiter, *_ = table_lines(path)
    assert cells(team_header) == [
        "Service",
        "Language",
        "Owner",
        "Rules file",
        "Test command",
        "Produces",
        "Consumes",
        "Notes",
    ]
    run = lookup(capsys, ws, "--service", "billing")
    assert run.code == 0, run
    assert without_tail(run, ["billing"]) == [
        team_header,
        team_delimiter,
        row_line(path, "billing"),
        READ_FROM_MAP,
    ]


# --- the lookup never exits 0 without an answer (C-15) ----------------------------------------


def _plant_two_map_files(ws: Path) -> None:
    specs = ws / "specs"
    specs.mkdir()
    git_init(specs)
    (specs / MAP_FILE).parent.mkdir()
    shutil.copyfile(ws / MAP_FILE, specs / MAP_FILE)


@pytest.mark.parametrize(
    "fault", ["no-end", "six-cells", "two-map-files", "two-old-tables", "utf-16"]
)
def test_an_unreadable_map_is_could_not_measure_naming_every_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fault: str
) -> None:
    """team-map-on-demand-lookup#TC-41 (the pointer with no map is TC-24, the differing pair
    TC-22)"""
    ws = b0o(tmp_path) if fault == "two-old-tables" else copy_three_service(tmp_path)
    path = ws / MAP_FILE
    named: list[str] = []
    at: str | None = None
    reason = ""
    if fault == "no-end":
        at = f".ai/team-map.md:{number_of(path, TEAM_MAP_BEGIN)}"
        replace_line(path, TEAM_MAP_END, [])
        reason = NO_END
    elif fault == "six-cells":
        row = row_line(path, "billing")
        number = replace_line(path, row, ["| " + " | ".join(cells(row)[:6]) + " |"])
        at, reason = f".ai/team-map.md:{number}", SIX_CELLS
    elif fault == "two-map-files":
        _plant_two_map_files(ws)
        begin = number_of(path, TEAM_MAP_BEGIN)
        named = [f".ai/team-map.md:{begin}", f"specs/.ai/team-map.md:{begin}"]
    elif fault == "two-old-tables":
        agents = ws / "AGENTS.md"
        lines = lines_of(agents)
        block = lines[lines.index(TEAM_MAP_BEGIN) : lines.index(TEAM_MAP_END) + 1]
        rules = ws / "billing" / "AGENTS.md"
        write_lines(rules, [*lines_of(rules), "", *block])
        named = [
            f"AGENTS.md:{number_of(agents, TEAM_MAP_BEGIN)}",
            f"billing/AGENTS.md:{number_of(rules, TEAM_MAP_BEGIN)}",
        ]
    else:
        path.write_bytes(path.read_text(encoding="utf-8").encode("utf-16"))
        at = ".ai/team-map.md:1"
    before = snapshot(tmp_path)
    run = lookup(capsys, ws)
    line = assert_could_not_measure(run, *named, at=at)
    assert line.endswith(reason), line
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("service", ["ledger", "Billing"])
def test_a_service_the_map_lacks_exits_1_listing_the_maps_services(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], service: str
) -> None:
    """team-map-on-demand-lookup#TC-42: `Billing` misses because a service is its folder name,
    matched exactly."""
    ws = copy_three_service(tmp_path)
    run = lookup(capsys, ws, "--service", service)
    assert run.code == 1, run
    line = only_line(run)
    assert service in line, line
    for name in SERVICES:
        assert re.search(rf"(?<![\w-]){name}(?![\w-])", line), (name, line)
    assert not run.rows, run.out


@pytest.mark.parametrize("given", ["relative", "a-file"])
def test_a_relative_or_non_folder_workspace_is_refused_in_one_line(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    given: str,
) -> None:
    """team-map-on-demand-lookup#TC-43 (R18). The relative row sets the working directory to
    the workspace (process state), so a lookup that accepted the path would find the map."""
    ws = copy_three_service(tmp_path)
    if given == "relative":
        monkeypatch.chdir(ws)
        argument: Path | str = "."
    else:
        argument = ws / "AGENTS.md"
    run = lookup(capsys, argument)
    line = assert_could_not_measure(run, "--workspace")
    assert "invalid choice" not in run.out, line


@pytest.mark.parametrize("flags", [(), ("--service", "orders")])
def test_a_table_with_no_rows_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """team-map-on-demand-lookup#TC-44 (R9): a header is no answer."""
    ws = copy_three_service(tmp_path)
    path = ws / MAP_FILE
    for row in table_lines(path)[2:]:
        replace_line(path, row, [])
    assert len(table_lines(path)) == 2
    run = lookup(capsys, ws, *flags)
    line = assert_could_not_measure(run, ".ai/team-map.md")
    assert "has no rows" in line, line


def test_a_service_named_by_two_rows_is_could_not_measure_and_no_row_is_picked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-45 (R9)"""
    ws = copy_three_service(tmp_path)
    path = ws / MAP_FILE
    first, second = repeat_line(path, row_line(ws / MAP_FILE, "billing"))
    run = lookup(capsys, ws, "--service", "billing")
    line = assert_could_not_measure(run, ".ai/team-map.md")
    numbers = {int(number) for number in re.findall(r"(?<![\w.@-])\d+\b", line)}
    assert {first, second} <= numbers, line


# --- the output is ASCII (C-16) ---------------------------------------------------------------


@pytest.mark.parametrize("plant", ["outside-ascii", "control"])
def test_a_cell_that_cannot_print_prints_as_a_question_mark_and_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-on-demand-lookup#TC-46 (a character outside ASCII), #TC-47 (an ESC, R10); the
    other service's row is the control, which prints no such line."""
    ws = copy_three_service(tmp_path)
    path = ws / MAP_FILE
    planted, clean = (
        ("orders", "billing") if plant == "outside-ascii" else ("billing", "orders")
    )
    value = "Zoë" if plant == "outside-ascii" else "team\x1bbilling"
    set_cell(path, planted, "Owner", value)
    header, delimiter, *_ = table_lines(path)
    shown = row_line(path, planted).replace(
        value, "Zo?" if plant == "outside-ascii" else "team?billing"
    )
    run = lookup(capsys, ws, "--service", planted)
    assert run.code == 0, run
    assert run.out.isascii() and not any(
        CONTROL_RE.search(line) for line in run.lines
    ), run.out
    assert run.lines[:3] == [header, delimiter, shown], run.out
    head = without_tail(run, [planted])
    assert head[-1] == READ_FROM_MAP, run.out
    [extra] = head[3:-1]
    assert ".ai/team-map.md" in extra, extra
    control = lookup(capsys, ws, "--service", clean)
    assert without_tail(control, [clean]) == [
        header,
        delimiter,
        row_line(path, clean),
        READ_FROM_MAP,
    ]


# --- the lookup writes nothing and opens only the map's files (C-17) -------------------------


@pytest.mark.parametrize("state", ["b0", "b0o", "no-map", "differing-pair"])
def test_the_lookup_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], state: str
) -> None:
    """team-map-on-demand-lookup#TC-48: each run prints its rows or its stop line (the positive
    precondition), and every file under `tmp_path`, `.git` included, is as it was."""
    if state == "b0":
        ws = copy_three_service(tmp_path)
    elif state == "b0o":
        ws = b0o(tmp_path)
    elif state == "no-map":
        ws = copy_three_service(tmp_path)
        (ws / MAP_FILE).unlink()
        write_lines(ws / "AGENTS.md", ["# AGENTS.md"])
    else:
        ws = s1(tmp_path)
        set_cell(ws / MAP_FILE, "orders", "Owner", "team-x")
    before = snapshot(tmp_path)
    run = lookup(capsys, ws)
    if state in ("b0", "b0o"):
        assert run.code == 0 and len(run.rows) == 2 + len(SERVICES), run
    else:
        assert_could_not_measure(run)
    assert snapshot(tmp_path) == before


def test_the_lookup_reads_the_map_file_at_the_path_the_guard_returned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-on-demand-lookup#TC-49 (NFR-05): a guard answering with another file makes the
    difference visible; the file is still named where it sits."""
    ws = copy_three_service(tmp_path)
    path = ws / MAP_FILE
    control = lookup(capsys, ws)
    assert control.code == 0 and row_line(path, "payments") in control.lines, control
    answer = tmp_path / "answer" / "team-map.md"
    answer.parent.mkdir()
    payments = row_line(path, "payments")
    write_lines(answer, [line for line in lines_of(path) if line != payments])
    _guard_answering_with(monkeypatch, "team-map.md", answer)
    run = lookup(capsys, ws)
    assert run.code == 0, run
    assert not any(cells(row)[0] == "payments" for row in run.rows), run.out
    head = without_tail(run, [name for name in SERVICES if name != "payments"])
    assert head[-1] == READ_FROM_MAP and "answer" not in run.out, run.out


def test_a_map_file_that_resolves_outside_the_workspace_is_not_opened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-50 (NFR-05). The planted map is valid: copied into a second
    B0, it prints `outsider` (the control), so only the guard keeps it from printing here."""
    outside = tmp_path / "outside"
    outside.mkdir()
    planted = [
        TEAM_MAP_BEGIN,
        "## Team map",
        "",
        "Spec location: the workspace folder, `.specs/`",
        "",
        "| Service | Owner | Language | Rules file | Test command | Produces | Consumes |",
        "|---|---|---|---|---|---|---|",
        "| outsider | - | Go | outsider/AGENTS.md | - | - | - |",
        TEAM_MAP_END,
    ]
    write_lines(outside / "team-map.md", planted)
    control_ws = copy_three_service(tmp_path / "control")
    shutil.copyfile(outside / "team-map.md", control_ws / MAP_FILE)
    control = lookup(capsys, control_ws)
    assert control.code == 0 and "outsider" in control.out, control
    ws = copy_three_service(tmp_path / "linked")
    shutil.rmtree(ws / ".ai")
    _link_to(ws / ".ai", outside)
    assert workspace.is_link(ws / ".ai")
    run = lookup(capsys, ws)
    line = assert_could_not_measure(run, at=".ai/team-map.md")
    assert line.endswith(workspace.NOT_OPENED), line
    assert "outsider" not in run.out


def test_the_lookup_opens_only_files_of_the_search(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-on-demand-lookup#TC-51 (NFR-05): every file opened under `tmp_path` is one of the
    ten the search reads, and the map file is among them (the positive precondition)."""
    ws = copy_three_service(tmp_path)
    seen: list[Path] = []
    real_open = cast("Callable[..., object]", io.open)

    def recording_open(file: object, *args: object, **kwargs: object) -> object:
        if isinstance(file, Path):
            seen.append(file)
        elif isinstance(file, str):
            seen.append(Path(file))
        return real_open(file, *args, **kwargs)

    # Replaces code, to prove a guard bites: NFR-05's, that the lookup opens no file outside its
    # search. The recorder calls through, so the run is the real one; the paths it saw are the subject.
    monkeypatch.setattr(io, "open", recording_open)
    monkeypatch.setattr(builtins, "open", recording_open)
    run = lookup(capsys, ws)
    recorded = list(seen)
    assert run.code == 0, run

    def key(path: Path) -> str:
        return os.path.normcase(str(path.resolve()))

    root = key(tmp_path)
    opened = {key(path) for path in recorded if key(path).startswith(root + os.sep)}
    searched = {key(ws / part) for part in SEARCHED_IN_B0.split(", ")}
    assert key(ws / MAP_FILE) in opened, sorted(opened)
    assert opened <= searched, sorted(opened - searched)


# --- the search, through the lookup (C-08, C-09, C-10) ----------------------------------------


def test_identical_tables_side_by_side_are_one_copy_read_from_the_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-20 (its team-map row) and #TC-38 (its interrupted-pair
    row): an interrupted move whose two tables hold the same rows and cells."""
    ws = s1(tmp_path)
    assert table_lines(ws / MAP_FILE) == table_lines(ws / "AGENTS.md")
    run = lookup(capsys, ws)
    assert (run.code, run.err) == (0, ""), run
    assert without_tail(run, SERVICES) == [*table_lines(ws / MAP_FILE), READ_FROM_MAP]


@pytest.mark.parametrize("fuller", ["map-file", "agents-md", "same-normalised"])
def test_the_fuller_copy_of_an_interrupted_pair_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fuller: str
) -> None:
    """team-map-on-demand-lookup#R4 and #R19, the search's half of TC-19 and TC-35, built by
    editing S1's files: one table holds every row of the other with every non-empty cell
    unchanged, in either direction, cells compared as the merge normalises them."""
    ws = s1(tmp_path)
    map_file, agents = ws / MAP_FILE, ws / "AGENTS.md"
    if fuller == "map-file":
        # The map file adds a row and fills a cell the old table leaves empty.
        add_row = "| ledger | - | Go | ledger/AGENTS.md | - | - | - |"
        replace_line(map_file, TEAM_MAP_END, [add_row, TEAM_MAP_END])
        set_cell(map_file, "billing", "Owner", "team-billing")
        read, expected = map_file, READ_FROM_MAP
    elif fuller == "agents-md":
        # The old table holds a value the map file leaves empty.
        set_cell(agents, "billing", "Owner", "team-billing")
        read, expected = agents, "read from AGENTS.md"
    else:
        # Written as the merge would not write them, the same values: Consumes with no space
        # after its comma, Produces in another order.
        set_cell(agents, "shipping", "Consumes", "orders-events@v1,billing-api@v1")
        set_cell(map_file, "orders", "Produces", "orders-events@v1, orders-api@v1")
        set_cell(agents, "orders", "Produces", "orders-api@v1, orders-events@v1")
        read, expected = map_file, READ_FROM_MAP
    run = lookup(capsys, ws)
    assert (run.code, run.err) == (0, ""), run
    printed = [cells(row)[0] for row in table_lines(read)[2:]]
    assert without_tail(run, printed) == [*table_lines(read), expected]


@pytest.mark.parametrize(
    "difference", ["i-cell", "ii-rows", "iii-emptied", "iv-columns"]
)
def test_two_tables_that_differ_both_ways_are_could_not_measure_naming_both(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], difference: str
) -> None:
    """team-map-on-demand-lookup#TC-22 (its team-map rows): neither table holds the other, so no
    copy is picked."""
    ws = s1(tmp_path)
    map_file, agents = ws / MAP_FILE, ws / "AGENTS.md"
    if difference == "i-cell":
        set_cell(map_file, "orders", "Owner", "team-x")
    elif difference == "ii-rows":
        replace_line(map_file, row_line(map_file, "payments"), [])
        replace_line(agents, row_line(agents, "shipping"), [])
    elif difference == "iii-emptied":
        set_cell(map_file, "orders", "Owner", "-")
        set_cell(agents, "shipping", "Owner", "-")
    else:
        add_column(map_file, "Notes", "note")
        add_column(agents, "Tier", "gold")
    before = snapshot(tmp_path)
    run = lookup(capsys, ws)
    assert_could_not_measure(run, ".ai/team-map.md", "AGENTS.md")
    assert snapshot(tmp_path) == before


def test_a_map_file_and_an_old_table_in_two_folders_are_two_copies(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-23 (its team-map row): the one-copy exception holds in one
    folder only."""
    ws = copy_three_service(tmp_path)
    stored = lines_of(THREE_SERVICE / MAP_FILE)
    block = stored[stored.index(TEAM_MAP_BEGIN) : stored.index(TEAM_MAP_END) + 1]
    rules = ws / "billing" / "AGENTS.md"
    write_lines(rules, [*lines_of(rules), "", *block])
    before = snapshot(tmp_path)
    run = lookup(capsys, ws)
    assert_could_not_measure(run, ".ai/team-map.md:", "billing/AGENTS.md:")
    assert snapshot(tmp_path) == before


def test_a_pointer_with_no_map_file_beside_it_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-24 (its team-map row)"""
    ws = copy_three_service(tmp_path)
    (ws / MAP_FILE).unlink()
    begin = number_of(ws / "AGENTS.md", service_index.POINTER_BEGIN)
    before = snapshot(tmp_path)
    run = lookup(capsys, ws)
    assert_could_not_measure(run, ".ai/team-map.md", at=f"AGENTS.md:{begin}")
    assert snapshot(tmp_path) == before


def test_a_block_holding_a_table_in_agents_md_is_read_as_a_table_not_a_pointer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-25 (its team-map row): the planted positive for the content
    rule, a table whose one row has 6 cells where the pointer stood, beside the map file."""
    ws = copy_three_service(tmp_path)
    agents = ws / "AGENTS.md"
    lines = lines_of(agents)
    begin = lines.index(service_index.POINTER_BEGIN)
    end = lines.index(TEAM_MAP_END)
    header, delimiter, *_ = table_lines(ws / MAP_FILE)
    row = row_line(ws / MAP_FILE, "billing")
    body = [
        "## Team map",
        "",
        header,
        delimiter,
        "| " + " | ".join(cells(row)[:6]) + " |",
    ]
    write_lines(agents, [*lines[:begin], TEAM_MAP_BEGIN, *body, *lines[end:]])
    number = number_of(agents, body[-1])
    run = lookup(capsys, ws)
    line = assert_could_not_measure(run, at=f"AGENTS.md:{number}")
    assert line.endswith(SIX_CELLS), line


def test_a_pointer_away_from_its_map_file_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-26 (its team-map row): B0 in the specs layout with its map
    file put back in `<ws>/.ai/`, so the pointer is in `specs/AGENTS.md` and the map file in the
    workspace folder; a pointer counts only beside a map file in its own folder."""
    ws = copy_three_service(tmp_path)
    to_specs_layout(ws)
    (ws / MAP_FILE).parent.mkdir()
    shutil.move(ws / "specs" / MAP_FILE, ws / MAP_FILE)
    assert (ws / MAP_FILE).is_file() and not (ws / "specs" / MAP_FILE).exists()
    begin = number_of(ws / "specs" / "AGENTS.md", service_index.POINTER_BEGIN)
    run = lookup(capsys, ws)
    assert_could_not_measure(
        run, "specs/.ai/team-map.md", at=f"specs/AGENTS.md:{begin}"
    )


def test_an_empty_block_beside_the_map_file_reads_as_its_pointer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-27 (its team-map row): a block with nothing between its
    markers holds no table, so it is a pointer, and beside its map file the map reads."""
    ws = copy_three_service(tmp_path)
    agents = ws / "AGENTS.md"
    lines = lines_of(agents)
    begin, end = lines.index(service_index.POINTER_BEGIN), lines.index(TEAM_MAP_END)
    write_lines(agents, [*lines[: begin + 1], *lines[end:]])
    run = lookup(capsys, ws)
    assert (run.code, run.err) == (0, ""), run
    assert without_tail(run, SERVICES) == [*table_lines(ws / MAP_FILE), READ_FROM_MAP]


@pytest.mark.parametrize("fault", ["no-table", "second-table", "no-owner", "six-cells"])
def test_an_unreadable_table_in_the_map_file_stops_the_lookup(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fault: str
) -> None:
    """team-map-on-demand-lookup#TC-12 (its team-map row)"""
    ws = copy_three_service(tmp_path)
    path = ws / MAP_FILE
    header, delimiter, *rows = table_lines(path)
    if fault == "no-table":
        for line in table_lines(path):
            replace_line(path, line, [])
        expected = f"{number_of(path, TEAM_MAP_BEGIN)}: could not measure: {NO_TABLE}"
    elif fault == "second-table":
        replace_line(path, rows[-1], [rows[-1], "", header, delimiter])
        expected = f"{number_of(path, rows[-1]) + 2}: could not measure: {SECOND_TABLE}"
    elif fault == "no-owner":
        for line in (header, delimiter, *rows):
            values = cells(line)
            replace_line(
                path, line, ["| " + " | ".join(values[:1] + values[2:]) + " |"]
            )
        at = next(
            number
            for number, line in enumerate(lines_of(path), start=1)
            if line.startswith("| Service |")
        )
        expected = f"{at}: could not measure: {NO_OWNER}"
    else:
        at = replace_line(path, rows[1], ["| " + " | ".join(cells(rows[1])[:6]) + " |"])
        expected = f"{at}: could not measure: {SIX_CELLS}"
    before = snapshot(tmp_path)
    run = lookup(capsys, ws)
    assert only_line(run).startswith(f".ai/team-map.md:{expected}"), run.out
    assert_could_not_measure(run)
    assert snapshot(tmp_path) == before


# --- the pointer and an older kit's reader (C-18, C-25) ---------------------------------------


def assert_pointer(
    text: str, location: str, named: str, services: Sequence[str], ws: Path
) -> None:
    """`text`, one `team-map` block begin marker to end marker, is the pointer design point 2
    describes: in order the heading, `location`, a `Services:` line naming `services` and no
    other, and the module's one sentence, its last line before the end marker, naming the map
    file as `named`, from the folder each path starts from (team-map-lookup-follow-ups#TC-01);
    no pipe at all, so no table, no absolute path, no `@` import. The pipe check is fired
    first at the pointer with one pipe put mid-line."""
    lines = text.splitlines()
    assert (
        lines[0].startswith("<!-- lemmi-ai-kit:begin team-map")
        and lines[-1] == TEAM_MAP_END
    )
    body = [line for line in lines[1:-1] if line.strip()]
    assert body[:2] == ["## Team map", location], body
    assert body[2].startswith("Services: "), body
    assert body[2].removeprefix("Services: ").split(", ") == list(services), body
    sentence = lines[-2]
    assert named in sentence, sentence
    filled = service_index.POINTER_SENTENCE.replace("{map_location}", named)
    assert body[3:] == [sentence] == [filled], body
    middle = len(sentence) // 2
    planted = text.replace(sentence, f"{sentence[:middle]}|{sentence[middle:]}", 1)
    assert planted.count("|") == 1 and text.count("|") == 0, text
    assert re.search(r"[A-Za-z]:[\\/]", text) is None, text
    assert not [word for word in text.split() if word.startswith("/")], text
    assert str(ws) not in text and ws.as_posix() not in text, text
    assert ws.parent.name not in text, text
    assert "@" not in text, text


def test_the_composed_pointer_holds_the_heading_location_services_and_sentence(
    tmp_path: Path,
) -> None:
    """team-map-on-demand-lookup#TC-52 (row a): the pointer service-index's composer builds for
    B0's map, from its Spec location line, the map file as `map_location` names it in B0's
    parent layout, and its service names. TC-84 holds the pointer the fixture stores equal to
    the one `--write` writes."""
    ws = copy_three_service(tmp_path)
    path = ws / MAP_FILE
    (block,) = workspace.blocks_in(spec_tables.read_document(path), workspace.TEAM_MAP)
    rows = spec_tables.read_team_map(path, block.body, block.begin_line)
    location = next(
        line.text for line in block.body if line.text.startswith("Spec location:")
    )
    services = [row.service for row in rows]
    named = service_index.map_location(ws, ws)
    composed = "\n".join(service_index.pointer_block(location, named, services))
    assert_pointer(composed, location, MAP_NAMED_PARENT, services, ws)


def test_the_pointer_names_the_file_the_search_reads(tmp_path: Path) -> None:
    """team-map-on-demand-lookup#D-07: the map file's place is written twice, as the search's
    constant and inside the pointer's begin marker, and the sentence names it through
    `map_location`; the copies are held equal, and to the design's place. The sentence holds
    its one slot and no pipe, and `map_location` fills it from the folder each path starts
    from, the parent layout's first (team-map-lookup-follow-ups#TC-02)."""
    assert MAP_FILE.as_posix() == workspace.MAP_FILE
    sentence = service_index.POINTER_SENTENCE
    assert sentence.count("{map_location}") == 1 and "|" not in sentence, sentence
    specs = tmp_path / "specs"
    specs.mkdir()
    named = [
        service_index.map_location(tmp_path, folder) for folder in (tmp_path, specs)
    ]
    assert named == [MAP_NAMED_PARENT, MAP_NAMED_SPECS], named
    assert service_index.POINTER_BEGIN.endswith(f" {workspace.MAP_FILE}) -->")


def test_a_kit_older_than_the_map_file_refuses_the_pointer(tmp_path: Path) -> None:
    """team-map-on-demand-lookup#TC-70: what an older kit meets on a moved map. Its reader,
    unchanged here, finds no table under the pointer and stops at its begin marker."""
    ws = copy_three_service(tmp_path)
    agents = ws / "AGENTS.md"
    (pointer,) = workspace.blocks_in(
        spec_tables.read_document(agents), workspace.TEAM_MAP
    )
    with pytest.raises(spec_tables.CouldNotMeasure) as caught:
        spec_tables.read_team_map_table(agents, pointer.body, pointer.begin_line)
    assert (caught.value.what, caught.value.line) == (NO_TABLE, pointer.begin_line)
    assert pointer.begin_line == number_of(agents, service_index.POINTER_BEGIN)


# --- the pointer service-index writes (C-18) ---------------------------------------------------


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_the_written_pointer_holds_the_heading_location_services_and_sentence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-on-demand-lookup#TC-52 (row b, the pointer `--write` puts in the tracked
    `AGENTS.md`, in both layouts), held to the map file `--write` wrote beside it; its
    sentence names the map file from the folder each path starts from, the parent layout's
    from the workspace folder, the specs layout's from the specs repository and from the
    workspace folder (team-map-lookup-follow-ups#TC-01, AC-01)."""
    ws = copy_four_language(tmp_path)
    tracked = parent_layout(ws) if layout == "parent" else specs_layout(ws)
    named = MAP_NAMED_PARENT if layout == "parent" else MAP_NAMED_SPECS
    run = indexed_run(capsys, ws, "--tracked-location", str(tracked), "--write")
    assert (run.code, run.err) == (0, ""), run
    text = "\n".join(lines_of(tracked / "AGENTS.md"))
    begin = text.index(service_index.POINTER_BEGIN)
    end = text.index(TEAM_MAP_END, begin) + len(TEAM_MAP_END)
    path = tracked / MAP_FILE
    (block,) = workspace.blocks_in(spec_tables.read_document(path), workspace.TEAM_MAP)
    rows = spec_tables.read_team_map(path, block.body, block.begin_line)
    location = next(
        line.text for line in block.body if line.text.startswith("Spec location:")
    )
    assert_pointer(text[begin:end], location, named, [row.service for row in rows], ws)


# --- the room the move frees (C-06): the first test -------------------------------------------
#
# FL, `tests/test_service_index.py`'s four-language copy, in the parent layout. The two cases
# and their helpers below are also run on the landing base, whose service-index writes both
# blocks into `AGENTS.md` (team-map-on-demand-lookup, Task 5's first test), so they use no name
# that tree lacks, apart from what a run there never reaches.


def indexed_run(capsys: pytest.CaptureFixture[str], ws: Path, *flags: str) -> Run:
    """`service-index --workspace <ws> [flags]` in process. A parser that refuses a flag exits
    through `SystemExit`, whose code is kept, as `lookup` keeps it."""
    try:
        code = main(["service-index", "--workspace", str(ws), *flags])
    except SystemExit as stopped:
        code = stopped.code if isinstance(stopped.code, int) else -1
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def printed_block(run: Run, begin: str, end: str) -> list[str]:
    """The first printed block whose first line starts with `begin`, to its line `end`."""
    first = next(at for at, line in enumerate(run.lines) if line.startswith(begin))
    return run.lines[first : run.lines.index(end, first) + 1]


def room_size(capsys: pytest.CaptureFixture[str], ws: Path) -> int:
    """The size to pad `<ws>/AGENTS.md` to so that today's two blocks take it to the limit or
    past it, and the pointer, at NFR-01's budget, leaves it under: the file lands halfway
    between. The blocks are measured from a dry run's output, never written here; each goes
    under the title after a blank line of its own, as `placed_blocks` puts it."""
    dry = indexed_run(capsys, ws, "--tracked-location", str(ws))
    assert dry.code == 0, dry.out
    team = printed_block(dry, TEAM_MAP_BEGIN, TEAM_MAP_END)
    overview = printed_block(
        dry, service_index.OVERVIEW_BEGIN, service_index.OVERVIEW_END
    )
    blocks = sum(len("\n".join(lines).encode()) + 2 for lines in (team, overview))
    # NFR-01's budget for FL's four services, with its line end and its blank line.
    pointer = 600 + 30 * len(FL_SERVICES) + 2
    assert blocks > pointer, f"two blocks of {blocks} bytes free no room"
    return service_index.SIZE_LIMIT - (blocks + pointer) // 2


def test_the_room_the_move_frees_lets_the_write_through(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-13, red-first (requirements, Dependencies and Constraints:
    the room): `AGENTS.md` padded, from measured block sizes, so that today's two blocks would
    take it past 32,767 bytes and the pointer would not. The landing base refuses the write;
    with the table in the map file it goes through."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    (ws / ".ai").mkdir()
    agents = ws / "AGENTS.md"
    padded(agents, room_size(capsys, ws))
    run = indexed_run(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 0, run.out
    size = agents.stat().st_size
    assert size_in(size_line(run.lines, "AGENTS.md")) == size < service_index.SIZE_LIMIT
    path = ws / MAP_FILE
    (block,) = workspace.blocks_in(spec_tables.read_document(path), workspace.TEAM_MAP)
    rows = spec_tables.read_team_map(path, block.body, block.begin_line)
    assert sorted(row.service for row in rows) == sorted(FL_SERVICES)
    assert agents.read_text(encoding="utf-8").startswith(TITLE)


def test_a_file_past_the_room_is_still_refused_with_the_bytes_over(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-15 (requirements, Dependencies and Constraints: the 32,700
    case): with only the pointer to add the write still refuses, so the size check still
    guards, and neither file is written, nor anything else in the tree, the empty `.ai/`
    included (team-map-lookup-follow-ups#TC-13 row b). The line gives the would-be size n
    first, then the bytes over, n less 32,767 (R8); on the landing base all but that figure
    already holds."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    (ws / ".ai").mkdir()
    agents = ws / "AGENTS.md"
    padded(agents, PAST_THE_ROOM)
    before = agents.read_bytes()
    tree = snapshot(ws)
    run = indexed_run(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == 2, run.out
    assert agents.read_bytes() == before
    assert not (ws / MAP_FILE).exists()
    assert snapshot(ws) == tree
    line = size_line(run.lines, "AGENTS.md")
    would_be = size_in(line)
    assert would_be >= service_index.SIZE_LIMIT, line
    assert over_in(line) == would_be - (service_index.SIZE_LIMIT - 1), line


def test_the_way_back_over_the_limit_is_refused_and_changes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-14 (UC-03 E1; R8): on the workspace TC-13 wrote, the way
    back would put today's two blocks into `AGENTS.md` and cross the limit, so it is refused,
    both files as they were, and the whole tree with them (team-map-lookup-follow-ups#TC-13
    row a, `.ai/` holding the map); the line gives the would-be size, then the bytes to cut.
    The exit 2 is the refusal's, not argparse's: stderr holds no refusal of the option. It
    shows, in this tree, that today's layout crosses the limit at TC-13's padding."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    (ws / ".ai").mkdir()
    agents = ws / "AGENTS.md"
    padded(agents, room_size(capsys, ws))
    assert indexed_run(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    files = (agents, ws / MAP_FILE)
    before = [path.read_bytes() for path in files]
    tree = snapshot(ws)
    run = indexed_run(capsys, ws, "--write", "--in-agents-md")
    assert "unrecognized arguments" not in run.err, run.err
    assert run.code == 2, run.out
    assert [path.read_bytes() for path in files] == before
    assert snapshot(ws) == tree
    line = size_line(run.lines, "AGENTS.md")
    would_be = size_in(line)
    assert would_be >= service_index.SIZE_LIMIT, line
    assert over_in(line) == would_be - (service_index.SIZE_LIMIT - 1), line


# --- not loaded, the pointer's size, the helper's pointer (C-24, C-30) -------------------------

# The `@` import token, as `scaffold` reads `@AGENTS.md`: it starts a line or follows
# whitespace and ends at whitespace or the line's end.
IMPORT_RE = re.compile(r"(?<!\S)@(?P<path>\S+)(?!\S)")
# Three ways a file could import the map file, the planted positives.
MAP_IMPORTS = ("@.ai/team-map.md", "@./.ai/team-map.md", "@specs/.ai/team-map.md")
WORKSPACE_MODE = (
    REPO_ROOT / "plugins/core/skills/kit-setup/references/workspace-mode.md"
)
SEEDED_CLAUDE = REPO_ROOT / "plugins/core/src/lemmi_ai_kit/assets/templates/CLAUDE.md"


def imports(text: str) -> list[str]:
    """The paths `text` imports with `@`, read as Claude Code reads a `CLAUDE.md`: code spans,
    fences and comments masked, by the rule `scaffold` holds for `@AGENTS.md`."""
    visible = scaffold._visible_lines(text)  # pyright: ignore[reportPrivateUsage]
    return [match["path"] for line in visible for match in IMPORT_RE.finditer(line)]


def map_imports(text: str) -> list[str]:
    """The imports of `text` that name a map file."""
    return [path for path in imports(text) if path.endswith(MAP_FILE.as_posix())]


def block_of(text: str, begin: str, end: str) -> str:
    """The lines of `text` from the one line starting with `begin` to the next line `end`."""
    lines = text.splitlines()
    (first,) = [at for at, line in enumerate(lines) if line.startswith(begin)]
    return "\n".join(lines[first : lines.index(end, first) + 1]) + "\n"


def written_pointer(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> str:
    """The pointer `--write` puts in the tracked `AGENTS.md` of FL in the parent layout (TC-01)."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    run = indexed_run(capsys, ws, "--tracked-location", str(ws), "--write")
    assert (run.code, run.err) == (0, ""), run
    text = (ws / "AGENTS.md").read_text(encoding="utf-8")
    return block_of(text, service_index.POINTER_BEGIN, TEAM_MAP_END)


def test_no_file_the_kit_writes_or_seeds_imports_the_map_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-78 (NFR-12, design point 11): the pointer `--write` writes,
    the `workspace-import` block kit-setup puts in the parent `CLAUDE.md`, and the seeded
    `CLAUDE.md` import no `.ai/team-map.md`. Fired first: a planted import in a copy of each,
    each of three spellings, is found; the pointer's backticked mention with no `@` is not."""
    texts = {
        "pointer": written_pointer(capsys, tmp_path),
        "workspace-import": block_of(
            WORKSPACE_MODE.read_text(encoding="utf-8"),
            "<!-- lemmi-ai-kit:begin workspace-import",
            "<!-- lemmi-ai-kit:end workspace-import -->",
        ),
        "seeded CLAUDE.md": SEEDED_CLAUDE.read_text(encoding="utf-8"),
    }
    for name, text in texts.items():
        for planted in MAP_IMPORTS:
            assert map_imports(f"{text}\n{planted}\n") == [planted.removeprefix("@")], (
                name,
                planted,
            )
    mention = f"`{MAP_FILE.as_posix()}`"
    assert mention in texts["pointer"] and map_imports(f"{mention}\n") == []
    # The search sees each text: the two that import `AGENTS.md` show that import.
    assert imports(texts["workspace-import"]) == ["AGENTS.md"]
    assert imports(texts["seeded CLAUDE.md"]) == ["AGENTS.md"]
    for name, text in texts.items():
        assert map_imports(text) == [], name


def pointer_bytes(path: Path) -> bytes:
    """The pointer in the `AGENTS.md` at `path`, from the first byte of its begin marker to the
    last byte of its end marker: the measure requirements.md gives the fixture's blocks."""
    data = path.read_bytes()
    begin = data.index(service_index.POINTER_BEGIN.encode())
    return data[begin : data.index(TEAM_MAP_END.encode(), begin) + len(TEAM_MAP_END)]


def over_the_room(pointer: bytes, services: int) -> int:
    """The bytes `pointer` takes past NFR-01's room for `services` services, 600 bytes and 30
    a service; 0 when it fits."""
    return max(0, len(pointer) - (600 + 30 * services))


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_the_pointer_fits_its_room_on_the_fixture(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-on-demand-lookup#TC-69 (NFR-01): `--write` on B0, the fixture as stored, leaves a
    pointer of at most 600 + 30 x 4 = 720 bytes, in the parent layout and, given
    `to_specs_layout`, in the specs layout, whose block names the folder `specs` and so is the
    larger (team-map-lookup-follow-ups#TC-06). Fired first at a planted pointer one byte over
    the room."""
    room = 600 + 30 * len(SERVICES)
    ends = len(service_index.POINTER_BEGIN) + len(TEAM_MAP_END) + 2
    planted = (
        f"{service_index.POINTER_BEGIN}\n{'x' * (room + 1 - ends)}\n{TEAM_MAP_END}"
    )
    assert over_the_room(planted.encode(), len(SERVICES)) == 1
    ws = copy_three_service(tmp_path)
    agents = ws / "AGENTS.md"
    if layout == "specs":
        to_specs_layout(ws)
        agents = ws / "specs" / "AGENTS.md"
    run = indexed_run(capsys, ws, "--write")
    assert (run.code, run.err) == (0, ""), run
    pointer = pointer_bytes(agents)
    if layout == "specs":
        assert b"Spec location: the specs repository `specs`" in pointer, pointer
    print(f"the pointer on B0, {layout} layout: {len(pointer)} bytes, its room {room}")
    assert over_the_room(pointer, len(SERVICES)) == 0, len(pointer)


def first_difference(first: bytes, second: bytes) -> int | None:
    """The offset of the first byte where `first` and `second` differ; None when they are the
    same bytes."""
    if first == second:
        return None
    return next(
        (at for at, (a, b) in enumerate(zip(first, second, strict=False)) if a != b),
        min(len(first), len(second)),
    )


@pytest.mark.parametrize("layout", ["new", "old", "specs"])
def test_the_stored_pointer_is_the_one_the_kit_writes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-map-on-demand-lookup#TC-84 (R1, R7): the pointer the fixture stores and the one
    `--write` writes for a copy of the fixture are the same bytes, so every case on B0 runs
    on what the kit writes. The copy is B0, where the write puts the pointer back in place, and
    B0O, where it composes the pointer anew as it moves the table. In the specs layout the
    stored pointer is the one `to_specs_layout` leaves in `specs/AGENTS.md`, held the same way
    to what the write puts there, so the helper's specs pointer is one the kit writes
    (team-map-lookup-follow-ups#TC-05). Fired first at a planted difference, one service name
    changed in the stored pointer's bytes."""
    stored = pointer_bytes(THREE_SERVICE / "AGENTS.md")
    ws = copy_three_service(tmp_path) if layout != "old" else b0o(tmp_path)
    assert (ws / MAP_FILE).is_file() == (layout != "old")
    agents = ws / "AGENTS.md"
    if layout == "specs":
        to_specs_layout(ws)
        agents = ws / "specs" / "AGENTS.md"
        stored = pointer_bytes(agents)
    planted = stored.replace(b"payments", b"paymants", 1)
    run = indexed_run(capsys, ws, "--write")
    assert (run.code, run.err) == (0, ""), run
    written = pointer_bytes(agents)
    assert planted != stored and first_difference(written, planted) is not None
    assert first_difference(written, stored) is None, (written, stored)


# The sentence the pointer held before team-map-lookup-follow-ups (53877b4's service_index.py,
# lines 263-267, 200 bytes): plant data, written once, for a pointer an earlier kit wrote.
EARLIER_SENTENCE = (
    "Their team map is `.ai/team-map.md`, which no instruction file loads: before you classify "
    "or plan a task under the workspace, read the whole table there, or print it with the "
    "kit's `team-map` command."
)


def outside_pointer(data: bytes) -> tuple[bytes, bytes]:
    """The bytes of an `AGENTS.md` before the pointer's begin marker and after its end marker."""
    begin = data.index(service_index.POINTER_BEGIN.encode())
    end = data.index(TEAM_MAP_END.encode(), begin) + len(TEAM_MAP_END)
    return data[:begin], data[end:]


def test_a_rewrite_replaces_an_earlier_sentence_in_place_and_keeps_every_other_byte(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-lookup-follow-ups#TC-03 (AC-02, NFR-02): B0 whose pointer holds the sentence an
    earlier kit wrote, with a line of team text after the end marker. `--write` puts the new
    sentence on that line, the earlier one nowhere in the file, the begin marker on its line,
    and every byte before the begin marker and after the end marker as the plant had them.
    Checked first: the plant holds no `in the workspace folder`. Red-first on the constant that
    kept the sentence."""
    ws = copy_three_service(tmp_path)
    agents = ws / "AGENTS.md"
    lines = agents.read_text(encoding="utf-8").splitlines()
    end = lines.index(TEAM_MAP_END)
    lines[end - 1] = EARLIER_SENTENCE
    lines.insert(end + 1, "Team text after the pointer.")
    plant = "\n".join(lines) + "\n"
    assert len(EARLIER_SENTENCE.encode()) == 200
    assert "in the workspace folder" not in plant
    agents.write_text(plant, encoding="utf-8", newline="\n")
    begin_line = number_of(agents, service_index.POINTER_BEGIN)
    run = indexed_run(capsys, ws, "--write")
    assert (run.code, run.err) == (0, ""), run
    text = agents.read_text(encoding="utf-8")
    sentence = text.splitlines()[end - 1]
    assert MAP_NAMED_PARENT in sentence, sentence
    filled = service_index.POINTER_SENTENCE.replace("{map_location}", MAP_NAMED_PARENT)
    assert sentence == filled, sentence
    assert EARLIER_SENTENCE not in text, text
    assert number_of(agents, service_index.POINTER_BEGIN) == begin_line
    assert outside_pointer(agents.read_bytes()) == outside_pointer(plant.encode())


# --- team-map-provenance: the lookup prints each service's freshness --------------------------
#
# On its exit-0 path only, after `read from`, the lookup prints one `freshness` line per printed
# service, in the order of its first row, then the blind-spot sentence once. Each case builds its
# workspace at test time with a real `service-index --write` (`freshness_workspace`: W2, the
# two-service cut of the four-language fixture; B0; or W2's build with a plant before its write)
# and plants its change after it. The verdict texts are `provenance.Verdict`'s, judged by
# `service_index.verdicts`; what is proven here is the printed tail, its place and its exit code.

SENTENCE = provenance.BLIND_SPOT
# W2's table, as its write orders the rows: billing first.
W2_ORDER: tuple[str, ...] = ("billing", "orders")
UNCHANGED_W2: dict[str, str] = dict.fromkeys(W2_ORDER, "unchanged")
NOTE_END = "a character outside ASCII or a control character is printed as ?"


def freshness(service: str, text: str) -> str:
    return f"freshness {service}: {text}"


def unknown(service: str, reason: provenance.Reason) -> str:
    """The text of `service`'s `unknown` verdict for a reason that names no path, as the module
    words it (one fact, held by `provenance` alone)."""
    return provenance.Verdict(service, provenance.State.UNKNOWN, reason=reason).text


def assert_clean(run: Run) -> None:
    """Every printed line is ASCII with no control character and holds no digest
    (team-map-provenance#NFR-04)."""
    assert run.out.isascii(), run.out
    assert not any(CONTROL_RE.search(line) for line in run.lines), run.out
    assert "sha256:" not in run.out, run.out


def assert_tail(
    run: Run,
    ws: Path,
    verdicts: Mapping[str, str],
    service: str | None = None,
    read: Path | None = None,
) -> None:
    """Exit 0; the table as the file `read` (the map file by default) holds it, all of it or
    `service`'s row under the header, and `read from`, as today; then one `freshness` line per
    entry of `verdicts`, in its order, and the sentence, once, last."""
    path = ws / MAP_FILE if read is None else read
    table = table_lines(path)
    if service is not None:
        table = [*table[:2], row_line(path, service)]
    where = f"read from {path.relative_to(ws).as_posix()}"
    tail = [freshness(name, text) for name, text in verdicts.items()]
    assert (run.code, run.err) == (0, ""), run
    assert run.lines == [*table, where, *tail, SENTENCE], run.out
    assert_clean(run)


def without_tail(run: Run, services: Sequence[str]) -> list[str]:
    """The printed lines before the freshness tail, which a reader can drop, the tail held to its
    form: one `freshness` line for each of `services`, in that order, then the sentence. The
    cases of the search compare what is left with what they compared before the tail."""
    cut = len(run.lines) - len(services) - 1
    assert cut >= 0, run.out
    tail = run.lines[cut:]
    named = [line.partition(": ")[0] for line in tail[:-1]]
    assert named == [f"freshness {service}" for service in services], run.out
    assert tail[-1] == SENTENCE, run.out
    return run.lines[:cut]


def assert_no_tail(run: Run, code: int) -> None:
    """Exit `code` with one line, as today: no `freshness` line and no sentence."""
    assert run.code == code, run
    only_line(run)
    assert not [line for line in run.lines if line.startswith("freshness")], run.out
    assert SENTENCE not in run.out, run.out


def w2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """W2 as built (team-map-provenance#B1), with its table's order held: billing, orders."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    assert [cells(row)[0] for row in table_lines(map_of(ws))[2:]] == list(W2_ORDER)
    return ws


def w2_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], code: int = 0
) -> Path:
    """W2's build with whatever the caller planted at `tmp_path/ws` (`w2_before_its_write`)
    written once by a real write, which must exit `code`."""
    ws = tmp_path / "ws"
    run = si(capsys, ws, "--tracked-location", str(ws), "--write")
    assert run.code == code, run.out
    return ws


@pytest.mark.parametrize("flags", [(), ("--service", "orders")])
def test_a_freshly_written_map_prints_unchanged_below_read_from(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    """team-map-provenance#TC-64 (team-map-provenance#AC-06) and its `--service` form: W2 just
    written. The table and `read from` print as today, then `unchanged` for each printed service
    and the sentence; nothing under the workspace changes (team-map-provenance#NFR-03)."""
    ws = w2(tmp_path, capsys)
    before = snapshot(ws)
    run = lookup(capsys, ws, *flags)
    if flags:
        assert_tail(run, ws, {"orders": "unchanged"}, service="orders")
    else:
        assert_tail(run, ws, UNCHANGED_W2)
    assert snapshot(ws) == before


def test_the_whole_three_service_table_prints_by_first_row_within_five_seconds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#NFR-07 and the order of the tail: B0 written once, whose table's
    order (orders, billing, shipping, payments) is not the names' order (the positive
    precondition). The whole-table lookup prints a verdict per service in its first row's order
    and finishes in under 5 seconds; the measured time is printed beside the target."""
    ws = freshness_workspace(tmp_path, capsys, "three-service")
    order = [cells(row)[0] for row in table_lines(ws / MAP_FILE)[2:]]
    assert order == list(SERVICES) != sorted(SERVICES)
    started = time.perf_counter()
    run = lookup(capsys, ws)
    took = time.perf_counter() - started
    with capsys.disabled():
        print(f"\nthe whole-table lookup took {took:.3f} s; the target is under 5 s")
    assert_tail(run, ws, dict.fromkeys(SERVICES, "unchanged"))
    assert took < 5.0, took


def committed(folder: Path, message: str) -> None:
    """Every change in the repository `folder` committed, the identity passed with `-c`."""
    git_done(folder, "add", "-A")
    git_done(
        folder,
        *("-c", "user.name=kit", "-c", "user.email=kit@example.invalid"),
        *("-c", "commit.gpgsign=false", "commit", "-q", "-m", message),
    )


def ac07_workspace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> Path | None:
    """The workspace of team-map-provenance#AC-07's row `row`, its change made; None when the
    system cannot make the plant (a mode-000 file it can still read)."""
    if row == "committed edit":
        w2_before_its_write(tmp_path)
        ws = w2_written(tmp_path, capsys)
        p_edit(ws)
        committed(ws / "orders", "v2")
    elif row == "go service, new requirements.txt":
        ws = w2_before_its_write(tmp_path)
        (ws / "orders" / "pyproject.toml").unlink()
        shutil.rmtree(ws / "orders" / "clients")
        write(ws / "orders" / "go.mod", "module example.com/orders\n\ngo 1.22\n")
        w2_written(tmp_path, capsys)
        assert cells(row_line(map_of(ws), "orders"))[2] == "Go"
        write(ws / "orders" / "requirements.txt", "requests\n")
    elif row == "edit beside an unreadable file":
        ws = w2_before_its_write(tmp_path)
        write(ws / "orders" / "README.md", "# orders\n")
        w2_written(tmp_path, capsys)
        assert any(
            line.startswith("file README.md sha256:") for line in entry_of(ws, "orders")
        )
        p_edit(ws)
        if not _made_unreadable(ws / "orders" / "README.md"):
            return None
    else:
        ws = w2(tmp_path, capsys)
        if row == "uncommitted test command":
            edit(ws / ORDERS_AGENTS, ORDERS_COMMAND, "Test command: uv run pytest -q\n")
        elif row == "new source file":
            admin_added(ws)
        else:
            (ws / ORDERS_OPENAPI).unlink()
    return ws


# orders' `Test command:` line, line 6 of its `AGENTS.md`.
ORDERS_COMMAND = "Test command: uv run pytest\n"
AC07_ROWS = {
    "committed edit": "orders/openapi.yaml (edited)",
    "uncommitted test command": "orders/AGENTS.md (edited)",
    "new source file": "orders/api/admin.openapi.yaml (appeared)",
    "deleted": "orders/openapi.yaml (gone)",
    "go service, new requirements.txt": "orders/requirements.txt (appeared)",
    "edit beside an unreadable file": "orders/openapi.yaml (edited)",
}
# What a row's verdict names as could not read, after the clone-state sentence.
AC07_UNREAD = {"edit beside an unreadable file": "orders/README.md"}


@pytest.mark.parametrize("row", list(AC07_ROWS))
def test_a_changed_source_file_is_named_in_orders_tail_and_billing_reads_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-65 to team-map-provenance#TC-70 (team-map-provenance#AC-07, each
    row): the whole-table lookup prints the table and `read from` as today, then billing
    `unchanged` and orders `changed since read`, naming each file. The uncommitted edit lies in
    orders' `Test command:` line, a part the readers take (team-map-provenance#TC-66 as
    team-map-provenance#CH-39 words it). The unreadable row is skipped and counted where a
    mode-000 file can still be read (Windows, root)."""
    readme = tmp_path / "ws" / "orders" / "README.md"
    try:
        ws = ac07_workspace(tmp_path, capsys, row)
        if ws is None:
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        run = lookup(capsys, ws)
    finally:
        if readme.exists():
            readme.chmod(0o600)
    expected = {
        "billing": "unchanged",
        "orders": changed_since_read("orders", AC07_ROWS[row], AC07_UNREAD.get(row)),
    }
    assert_tail(run, ws, expected)


@pytest.mark.parametrize(
    ("folder", "verdict"),
    [
        ("dist", "unchanged"),
        (".cache", "unchanged"),
        ("api", changed_since_read("orders", "orders/api/openapi.yaml (appeared)")),
    ],
)
def test_a_source_named_file_the_walk_never_reaches_prints_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str, verdict: str
) -> None:
    """team-map-provenance#TC-71 (team-map-provenance#AC-07 row 3): W2, one OpenAPI document
    added in a build-output folder or a dot-folder, which the writer's walk never enters, or in
    `api/`, the control, which it enters."""
    ws = w2(tmp_path, capsys)
    write(ws / "orders" / folder / "openapi.yaml", _openapi("orders-extra", "v1"))
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": verdict}, service="orders")


def test_a_committed_change_outside_the_source_files_prints_unchanged_and_the_sentence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-72 (team-map-provenance#AC-08): W2 with orders' files committed,
    then a new `orders/src/app.py` and an edit to `orders/CLAUDE.md`, neither a source file,
    both committed. Positive precondition: git names both as changed by that commit. The
    output's lines are exactly the header, the delimiter, orders' row, `read from`, orders
    `unchanged` and the sentence."""
    w2_before_its_write(tmp_path)
    ws = w2_written(tmp_path, capsys)
    write(ws / "orders" / "src" / "app.py", "print('orders')\n")
    write(ws / "orders" / "CLAUDE.md", written(ws / "orders" / "CLAUDE.md") + "More.\n")
    committed(ws / "orders", "code")
    changed = subprocess.run(
        ["git", "diff", "--name-only", "HEAD~1", "HEAD"],
        cwd=ws / "orders",
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert sorted(changed) == ["CLAUDE.md", "src/app.py"], changed
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": "unchanged"}, service="orders")


def raw_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_a_crlf_copy_of_an_lf_written_workspace_prints_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-73 (team-map-provenance#AC-09, team-map-provenance#NFR-01): W2,
    written from files with LF line ends (asserted), copied whole to `ws2`, where every read
    file of orders is rewritten with CRLF, as a CRLF checkout holds it. Positive precondition:
    each holds CRLF and its raw SHA-256 differs from the LF file's. A digest of the raw bytes
    would print `changed since read`."""
    ws = w2(tmp_path, capsys)
    ws2 = tmp_path / "ws2"
    shutil.copytree(ws, ws2, symlinks=True)
    for name in sorted(W2_READ_FILES["orders"]):
        lf, crlf = ws / "orders" / name, ws2 / "orders" / name
        assert b"\r" not in lf.read_bytes(), name
        crlf.write_bytes(lf.read_bytes().replace(b"\n", b"\r\n"))
        assert b"\r\n" in crlf.read_bytes() and raw_sha256(crlf) != raw_sha256(lf)
    run = lookup(capsys, ws2, "--service", "orders")
    assert_tail(run, ws2, {"orders": "unchanged"}, service="orders")


def test_a_crlf_map_file_prints_unchanged_and_its_write_changes_no_kit_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-74 (team-map-provenance#AC-09, team-map-provenance#NFR-01): W2
    with `.ai/team-map.md` rewritten with CRLF line ends, as a CRLF checkout of the tracked
    location holds it (positive precondition: it holds CRLF). The lookup prints both services
    `unchanged`; the write after it exits 0 and changes no kit value."""
    ws = w2(tmp_path, capsys)
    data = map_of(ws).read_bytes()
    map_of(ws).write_bytes(data.replace(b"\n", b"\r\n"))
    assert b"\r\n" in map_of(ws).read_bytes()
    assert_tail(lookup(capsys, ws), ws, UNCHANGED_W2)
    run = si(capsys, ws, "--write")
    assert run.code == 0, run.out
    assert "kit values changed: 0" in run.out.splitlines(), run.out


@pytest.mark.parametrize(
    ("name", "verdict"),
    [
        ("package-lock.json", "unchanged"),
        ("tsconfig.json", "unchanged"),
        ("package.json", changed_since_read("orders", "orders/package.json (edited)")),
    ],
)
def test_an_edit_to_a_file_counted_by_its_name_prints_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, verdict: str
) -> None:
    """team-map-provenance#TC-75 and team-map-provenance#TC-76 (team-map-provenance#AC-10):
    orders' lock file or `tsconfig.json`, counted by its name alone, edited after the write; the
    control edits the `scripts.test` of `package.json`, a read file of the same folder, in a
    part the readers take (`by_name_edit`; team-map-provenance#TC-75 (b) as
    team-map-provenance#CH-39 words it). Positive preconditions: the entry holds the two
    by-name files with no digest and `package.json` with one, and the edit changes the file's
    bytes."""
    ws = by_name_workspace(tmp_path, capsys)
    entry = entry_of(ws, "orders")
    assert {"file package-lock.json", "file tsconfig.json"} <= set(entry), entry
    assert any(line.startswith("file package.json sha256:") for line in entry), entry
    target = ws / "orders" / name
    before = target.read_bytes()
    by_name_edit(target)
    assert target.read_bytes() != before
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": verdict}, service="orders")


@pytest.mark.parametrize("flags", [(), ("--service", "orders")])
@pytest.mark.parametrize("layout", ["no block", "old layout"])
def test_a_map_that_holds_no_digests_prints_unknown_for_every_service(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    flags: tuple[str, ...],
) -> None:
    """team-map-provenance#TC-77, team-map-provenance#TC-78 (team-map-provenance#AC-11) and
    team-map-provenance#TC-127 (team-map-provenance#UC-02 A1): W2's map file with its block
    taken out, or W2 moved back to the old layout by the way back (`read from AGENTS.md`, as
    today); orders' document edited in both, so that no `changed since read` is not vacuous.
    Every printed service reads `unknown` with the reason for the whole map, exit 0."""
    ws = w2(tmp_path, capsys)
    read = ws / MAP_FILE
    reason = provenance.Reason.NO_BLOCK
    if layout == "old layout":
        assert si(capsys, ws, "--write", "--in-agents-md").code == 0
        assert not map_of(ws).exists()
        read, reason = ws / "AGENTS.md", provenance.Reason.OLD_LAYOUT
    else:
        without_block(ws)
    p_edit(ws)
    run = lookup(capsys, ws, *flags)
    printed = ["orders"] if flags else list(W2_ORDER)
    expected = {name: unknown(name, reason) for name in printed}
    assert_tail(run, ws, expected, service="orders" if flags else None, read=read)
    assert "changed since read" not in run.out


def ledger_row(ws: Path) -> None:
    """A repository `ledger` and its row added by hand after the write (team-map-provenance#TC-83
    (b)), the row last in the table."""
    plant_repository(ws, "ledger", {"AGENTS.md": "# ledger\n"})
    last = table_lines(map_of(ws))[-1]
    # Eight cells: a write's map has Clone URL last (team-project-collaboration, design C1).
    replace_line(
        map_of(ws),
        last,
        [last, "| ledger | - | Go | ledger/AGENTS.md | - | - | - | - |"],
    )


def nothing_but_notes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """team-map-provenance#TC-84's workspace: W2's build with every file of orders replaced by
    one `notes.txt` before its write. Positive precondition: orders' entry holds no `file`
    record."""
    ws = w2_before_its_write(tmp_path)
    for child in (ws / "orders").iterdir():
        if child.name == ".git":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    write(ws / "orders" / "notes.txt", "notes\n")
    w2_written(tmp_path, capsys)
    entry = entry_of(ws, "orders")
    assert entry[:1] == ["service orders"], entry
    assert not [line for line in entry if line.startswith("file ")], entry
    return ws


AC12_ROWS = {
    ".git removed": no_folder("orders"),
    "folder removed": no_folder("orders"),
    "a folder cannot be listed": "unknown: orders/clients cannot be listed now",
    "a read file cannot be read": "unknown: orders/openapi.yaml cannot be read now",
    "the last write could not read it": (
        "unknown: the last service-index --write could not read orders/openapi.yaml"
    ),
    "no entry": "unknown: the provenance block has no entry for orders",
    "a row added since the write": (
        "unknown: the provenance block has no entry for ledger"
    ),
    "no source file": (
        "unknown: no source file of orders to compare: neither the block nor the folder "
        "lists one"
    ),
    "no source file, then one": changed_since_read(
        "orders", "orders/AGENTS.md (appeared)"
    ),
}


@pytest.mark.parametrize("row", list(AC12_ROWS))
def test_a_verdict_that_cannot_be_computed_prints_unknown_and_the_row_as_held(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-79 to team-map-provenance#TC-84 (team-map-provenance#AC-12, each
    row, both forms of row 1 and of row 5, and row 6's control): `--service` prints the row as
    the file holds it, `read from`, the one verdict naming the reason, and the sentence; exit 0.
    The mode-000 rows are skipped and counted where the system still lists or reads the plant
    (Windows, root); no row reads `(gone)` for a stamped file under a folder it cannot list."""
    service = "ledger" if row == "a row added since the write" else "orders"
    blocked: Path | None = None
    if row == "the last write could not read it":
        ws = w2_before_its_write(tmp_path)
        write(ws / ORDERS_OPENAPI, _openapi("orders-api", "v1").encode() + b"\xff\n")
        w2_written(tmp_path, capsys, code=2)
        assert "unread openapi.yaml" in entry_of(ws, "orders")
    elif row.startswith("no source file"):
        ws = nothing_but_notes(tmp_path, capsys)
        if row.endswith("then one"):
            write(ws / ORDERS_AGENTS, "# orders\n")
    else:
        ws = w2(tmp_path, capsys)
        if row == ".git removed":
            shutil.rmtree(ws / "orders" / ".git")
        elif row == "folder removed":
            shutil.rmtree(ws / "orders")
        elif row == "no entry":
            entry_removed(ws, "orders")
        elif row == "a row added since the write":
            ledger_row(ws)
        elif row == "a folder cannot be listed":
            blocked = ws / "orders" / "clients"
        else:
            blocked = ws / ORDERS_OPENAPI
    try:
        if blocked is not None:
            made = (
                _made_unlistable(blocked)
                if blocked.is_dir()
                else _made_unreadable(blocked)
            )
            if not made:
                pytest.skip(
                    "a mode-000 plant can still be read here: counted, never a pass"
                )
        run = lookup(capsys, ws, "--service", service)
    finally:
        if blocked is not None:
            blocked.chmod(0o700)
    assert_tail(run, ws, {service: AC12_ROWS[row]}, service=service)
    assert "(gone)" not in run.out


@pytest.mark.parametrize("pair", list(REASON_PAIRS))
def test_when_two_reasons_hold_the_lookup_prints_the_earlier(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], pair: str
) -> None:
    """team-map-provenance#TC-85 (team-map-provenance#AC-12, team-map-provenance#NFR-02): W2,
    then two reasons planted for orders at once (the way back and its folder removed; no block
    and its `.git` removed; the block's end marker deleted and its `.git` removed; its entry
    deleted and its `.git` removed). Orders' one line gives the earlier reason, exit 0."""
    ws = w2(tmp_path, capsys)
    begin = line_of(map_of(ws), provenance.BEGIN)
    plant, reason = REASON_PAIRS[pair]
    plant(ws)
    capsys.readouterr()
    read = ws / "AGENTS.md" if reason is provenance.Reason.OLD_LAYOUT else None
    texts = {
        provenance.Reason.OLD_LAYOUT: unknown("orders", provenance.Reason.OLD_LAYOUT),
        provenance.Reason.NO_BLOCK: unknown("orders", provenance.Reason.NO_BLOCK),
        provenance.Reason.BLOCK_UNREADABLE: block_refused(
            begin, "a begin marker of workspace-provenance with no end marker"
        ),
        provenance.Reason.NO_FOLDER: no_folder("orders"),
    }
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": texts[reason]}, service="orders", read=read)


def test_the_service_flag_judges_one_service_and_opens_no_other_services_read_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-86 (team-map-provenance#AC-13, team-map-provenance#NFR-03), the
    recorder of team-map-on-demand-lookup#TC-51 on `io.open` and `builtins.open` (replaces code,
    to prove a guard bites: what is opened is the subject; it calls through). W2, whose billing
    holds read files the search does not open (`README.md`, `proto/billing.proto`). Fired first
    at its positive control, the whole-table lookup, which opens them, so the check fails there.
    Then `--service orders` prints one verdict, and opens under billing only the search's files,
    while it opens orders' document (the positive precondition)."""
    ws = w2(tmp_path, capsys)
    searched = {"AGENTS.md", ".ai/team-map.md"}
    seen = opens_recorded(monkeypatch)
    control = lookup(capsys, ws)
    assert_tail(control, ws, UNCHANGED_W2)
    opened = opened_under(seen, ws / "billing")
    assert {"README.md", "proto/billing.proto"} <= opened, sorted(opened)
    assert not opened <= searched
    seen.clear()
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": "unchanged"}, service="orders")
    assert "openapi.yaml" in opened_under(seen, ws / "orders"), sorted(seen)
    opened = opened_under(seen, ws / "billing")
    assert opened <= searched, sorted(opened)


def provenance_bytes(path: Path) -> bytes:
    """The provenance block of `path`, begin marker to end marker, as bytes."""
    data = path.read_bytes()
    begin = data.index(provenance.BEGIN.encode())
    end = data.index(provenance.END.encode(), begin) + len(provenance.END)
    return data[begin:end]


def test_a_write_by_an_older_kit_keeps_the_block_so_the_edit_still_prints(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-87 (team-map-provenance#AC-14, team-map-provenance#NFR-08): W2,
    orders' document edited, then the map file recomposed and written back as an older kit's
    write leaves it: `workspace.placed_blocks` given the file's own team-map block, with
    orders' Owner cell changed, and its overview block and the map header, and no third block.
    Positive preconditions: the cell changed, and the provenance block's bytes are those from
    before and still stand below the overview. Orders' row prints with the new cell and its
    verdict still names the edit."""
    ws = w2(tmp_path, capsys)
    p_edit(ws)
    path = map_of(ws)
    kept = provenance_bytes(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    document = spec_tables.parse_document(path, "\n".join(lines) + "\n")
    blocks: list[tuple[str, Sequence[str]]] = []
    for block in (workspace.TEAM_MAP, workspace.OVERVIEW):
        (found,) = workspace.blocks_in(document, block)
        blocks.append((block, lines[found.begin_line - 1 : found.end_line]))
    orders = row_line(path, "orders")
    team = [
        line.replace(orders, orders.replace("| - |", "| team-x |", 1))
        for line in blocks[0][1]
    ]
    assert team != list(blocks[0][1])
    blocks[0] = (workspace.TEAM_MAP, team)
    path.write_bytes(
        workspace.placed_blocks(ws, path, blocks, service_index.MAP_HEADER)
    )
    assert cells(row_line(path, "orders"))[1] == "team-x"
    data = path.read_bytes()
    assert provenance_bytes(path) == kept
    assert data.index(service_index.OVERVIEW_END.encode()) < data.index(kept)
    run = lookup(capsys, ws, "--service", "orders")
    edited = {"orders": changed_since_read("orders", "orders/openapi.yaml (edited)")}
    assert_tail(run, ws, edited, service="orders")


def path_record(path: str) -> Callable[[Path], tuple[int, str]]:
    """team-map-provenance#TC-93's plant: orders' record of `openapi.yaml` rewritten by hand to
    name `path`, its digest kept; the record's line and the defect."""

    def plant(ws: Path) -> tuple[int, str]:
        edit(map_of(ws), "file openapi.yaml ", f"file {path} ")
        defect = "a path that is absolute or leaves its service's folder"
        return line_of(map_of(ws), f"file {path} "), defect

    return plant


def class_record(kind: str) -> Callable[[Path], tuple[int, str]]:
    """team-map-provenance#TC-96's plant: one `file` record of orders made to disagree with the
    source classes; the record's line and the defect."""

    def plant(ws: Path) -> tuple[int, str]:
        class_table_disagreement(ws, kind)
        record, defect = CLASS_DEFECTS[kind]
        return line_of(map_of(ws), record), defect

    return plant


# The four defects of team-map-provenance#AC-21 (`damaged`), the other two forms of its fourth
# (team-map-provenance#TC-93) and the three class-table disagreements (team-map-provenance#TC-96).
BLOCK_DEFECTS: dict[str, Callable[[Path], tuple[int, str]]] = {
    **{damage: (lambda ws, d=damage: damaged(ws, d)) for damage in DAMAGES[:4]},
    "absolute path": path_record("/etc/hosts"),
    "drive letter": path_record("C:/x.proto"),
    **{kind: class_record(kind) for kind in CLASS_DEFECTS},
}


@pytest.mark.parametrize("defect", list(BLOCK_DEFECTS))
def test_a_block_the_lookup_cannot_read_prints_the_table_and_unknown_for_every_service(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str
) -> None:
    """team-map-provenance#TC-90 to team-map-provenance#TC-93 (team-map-provenance#AC-21, each
    row) and team-map-provenance#TC-96: W2 with orders' document edited, then one defect planted
    in the block. The table and `read from` print as the file holds them, every service reads
    `unknown`, naming the map file and the defect's line, exit 0; no line quotes a conflict
    marker."""
    ws = w2(tmp_path, capsys)
    p_edit(ws)
    line, text = BLOCK_DEFECTS[defect](ws)
    run = lookup(capsys, ws)
    assert_tail(run, ws, dict.fromkeys(W2_ORDER, block_refused(line, text)))
    assert "<<<<<<<" not in run.out


def test_a_repeated_service_prints_one_verdict_and_its_service_flag_exits_2_as_today(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-26 and team-map-provenance#TC-27 (team-map-provenance#UC-01 A7,
    team-map-provenance#NFR-08): W2 with billing's row repeated below the last row, then
    written. The whole table prints both billing rows, one verdict line for billing and one for
    orders, and the sentence once; `--service billing` exits 2 with its one line, today's, and
    no verdict."""
    ws = w2(tmp_path, capsys)
    last = table_lines(map_of(ws))[-1]
    replace_line(map_of(ws), last, [last, row_line(map_of(ws), "billing")])
    assert si(capsys, ws, "--write").code == 0
    rows = [cells(row)[0] for row in table_lines(map_of(ws))[2:]]
    assert rows == ["billing", "orders", "billing"], rows
    first, second = (
        number
        for number, line in enumerate(lines_of(map_of(ws)), start=1)
        if line.startswith("| billing |")
    )
    run = lookup(capsys, ws)
    assert_tail(run, ws, UNCHANGED_W2)
    assert len([line for line in run.lines if line.startswith("| billing |")]) == 2
    repeated = lookup(capsys, ws, "--service", "billing")
    assert_no_tail(repeated, 2)
    assert repeated.lines[0].endswith("no row is picked"), repeated.out
    assert f"at lines {first}, {second}" in repeated.lines[0], (first, second)


def test_every_exit_but_0_prints_its_lines_as_today_and_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-153 (team-map-provenance#NFR-08) with the lookup's other stops:
    B0 written once and its block taken out (B0-). `--service orders` exits 0 with orders' row,
    `read from`, orders `unknown` by the reason that the map holds no digests, and the sentence;
    a service the map lacks exits 1, a table with no row, a map file that cannot be found, a
    relative workspace and a workspace that is a file exit 2, each with one line, today's, and
    no verdict and no sentence."""
    ws = freshness_workspace(tmp_path, capsys, "three-service")
    without_block(ws)
    run = lookup(capsys, ws, "--service", "orders")
    reason = unknown("orders", provenance.Reason.NO_BLOCK)
    assert_tail(run, ws, {"orders": reason}, service="orders")
    missing = lookup(capsys, ws, "--service", "nosuch")
    assert_no_tail(missing, 1)
    assert missing.lines[0].startswith(".ai/team-map.md: no row for the service nosuch")
    assert_no_tail(lookup(capsys, ws / "AGENTS.md"), 2)
    monkeypatch.chdir(ws)
    assert_no_tail(lookup(capsys, "."), 2)
    rows = table_lines(map_of(ws))[2:]
    for row in rows:
        replace_line(map_of(ws), row, [])
    assert_no_tail(lookup(capsys, ws), 2)
    map_of(ws).unlink()
    write_lines(ws / "AGENTS.md", ["# AGENTS.md"])
    lost = lookup(capsys, ws)
    assert lost.code == 2 and NO_TEAM_MAP_IN in lost.out, lost
    assert not [line for line in lost.lines if line.startswith("freshness")], lost.out
    assert SENTENCE not in lost.out, lost.out


def test_a_file_name_with_a_line_break_or_outside_ascii_is_named_with_question_marks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#NFR-04, team-map-provenance#NFR-12 and the printed form
    team-map-provenance#VF-13: W2's build with two `.proto` files in `orders/api/`, one named
    with an e with an acute accent and one with a line break (skipped and counted where the
    system cannot make such a name), written once; then the first edited and the second
    deleted. Orders' verdict names each with one `?` per character that cannot print, once
    masked; the table holds no such character, so no note is printed, and no line holds a
    digest."""
    ws = w2_before_its_write(tmp_path)
    proto = 'syntax = "proto3";\n\npackage orders;\n'
    api = ws / "orders" / "api"
    write(api / f"caf{chr(0xE9)}.proto", proto)
    try:
        write(api / "line\nbreak.proto", proto)
    except OSError as error:
        pytest.skip(
            f"no line break in a file name here ({type(error).__name__}): counted"
        )
    w2_written(tmp_path, capsys)
    (accented,) = [name for name in os.listdir(api) if name.startswith("caf")]
    write(api / accented, f"{proto}// edited\n")
    (api / "line\nbreak.proto").unlink()
    shown = "caf" + "?" * (len(accented) - len("caf.proto")) + ".proto"
    run = lookup(capsys, ws, "--service", "orders")
    verdict = changed_since_read(
        "orders", f"orders/api/{shown} (edited), orders/api/line?break.proto (gone)"
    )
    assert_tail(run, ws, {"orders": verdict}, service="orders")


def test_a_service_name_outside_ascii_is_masked_in_its_verdict_as_in_its_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#VF-13 (team-map-provenance#NFR-04): W2 with a row added by hand for a
    service named with an e with a diaeresis, which no folder carries. Its row prints with `?`
    and the note once, after the table and before `read from`, as today; its verdict line names
    it with the same `?`, in the reason too; the other services print as before."""
    ws = w2(tmp_path, capsys)
    name = f"ord{chr(0xEB)}rs"
    last = table_lines(map_of(ws))[-1]
    # Eight cells: a write's map has Clone URL last (team-project-collaboration, design C1).
    replace_line(map_of(ws), last, [last, f"| {name} | - | Go | - | - | - | - | - |"])
    table = [line.replace(name, "ord?rs") for line in table_lines(map_of(ws))]
    run = lookup(capsys, ws)
    assert (run.code, run.err) == (0, ""), run
    assert run.lines[: len(table)] == table, run.out
    note, read, *tail = run.lines[len(table) :]
    assert note.startswith(".ai/team-map.md: ") and note.endswith(NOTE_END), note
    assert read == READ_FROM_MAP
    assert tail == [
        freshness("billing", "unchanged"),
        freshness("orders", "unchanged"),
        freshness("ord?rs", no_folder("ord?rs")),
        SENTENCE,
    ], run.out
    assert_clean(run)


def test_a_failure_inside_the_verdict_that_maps_to_no_reason_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#R2-06 (the design, The verdict: no defect reads as `unchanged`): W2,
    whose lookup prints its verdicts first (the positive precondition). Then the comparison
    inside `verdicts` raises `RuntimeError`, which maps to no reason for `unknown` and is no
    `OSError`, which an earlier handler prints with its text: the lookup prints only
    `main`'s line for a defect of the kit, with the type's name, exits 2, and the traceback on
    stderr shows the planted error raised inside the lookup."""
    ws = w2(tmp_path, capsys)
    assert_tail(lookup(capsys, ws), ws, UNCHANGED_W2)

    def failing(*_args: object, **_kwargs: object) -> provenance.Verdict:
        raise RuntimeError("planted")

    # Replaces code, to prove a guard bites: an exception that maps to no reason is not caught
    # as a verdict and reaches `main`'s handler for a defect of the kit.
    monkeypatch.setattr(provenance, "compare", failing)
    run = lookup(capsys, ws)
    assert run.code == 2, run
    assert run.lines == [
        "error: could not measure: unexpected RuntimeError, traceback on stderr"
    ], run.out
    assert "RuntimeError: planted" in run.err and "_team_map_lookup" in run.err, run.err


@pytest.mark.parametrize("flags", [(), ("--service", "orders")])
@pytest.mark.parametrize("state", ["as built", "edited", "no block"])
def test_the_lookup_with_its_tail_writes_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    state: str,
    flags: tuple[str, ...],
) -> None:
    """team-map-provenance#TC-136 (team-map-provenance#NFR-03): W2 as built, with orders'
    document edited, and with its block taken out; each form of the lookup exits 0 and prints a
    line that starts `freshness orders: ` (the positive precondition), and every file under
    `tmp_path`, `.git` included, is as it was."""
    ws = w2(tmp_path, capsys)
    if state == "edited":
        p_edit(ws)
    elif state == "no block":
        without_block(ws)
    before = snapshot(tmp_path)
    run = lookup(capsys, ws, *flags)
    assert run.code == 0, run
    assert [line for line in run.lines if line.startswith("freshness orders: ")], (
        run.out
    )
    assert snapshot(tmp_path) == before


def searched_in_w2(ws: Path) -> set[str]:
    """The files the team-map search of W2 may open: the map file and `AGENTS.md` of the
    workspace folder and of each child repository."""
    return {
        opened_key(folder / name)
        for folder in (ws, ws / "orders", ws / "billing")
        for name in ("AGENTS.md", MAP_FILE.as_posix())
    }


def test_the_whole_lookup_opens_only_the_search_and_the_stamped_read_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-138 (team-map-provenance#NFR-03): W2 with
    `orders/api/admin.openapi.yaml` added, and the recorder of team-map-on-demand-lookup#TC-51
    (replaces code, to prove a guard bites; it calls through). Every file opened under the
    workspace is one of the search's or one of the six read files the stamp holds a digest
    for; never the file that appeared or a file counted by its name. Positive precondition:
    orders' document was opened, and the output names the file that appeared."""
    ws = w2(tmp_path, capsys)
    admin_added(ws)
    seen = opens_recorded(monkeypatch)
    run = lookup(capsys, ws)
    appeared = changed_since_read("orders", "orders/api/admin.openapi.yaml (appeared)")
    assert_tail(run, ws, {"billing": "unchanged", "orders": appeared})
    stamped = {
        opened_key(ws / service / name)
        for service, names in W2_READ_FILES.items()
        for name in names
    }
    root = opened_key(ws)
    opened = {key for key in map(opened_key, seen) if key.startswith(root + os.sep)}
    assert opened_key(ws / ORDERS_OPENAPI) in opened, sorted(opened)
    assert opened <= searched_in_w2(ws) | stamped, sorted(opened)
    never = [
        "orders/api/admin.openapi.yaml",
        "orders/pyproject.toml",
        "orders/asyncapi.yaml",
    ]
    never += ["orders/schema.graphql", "billing/src/Billing/Billing.csproj"]
    assert not {opened_key(ws / name) for name in never} & opened, sorted(opened)


def test_a_path_read_from_the_block_is_never_opened_and_reads_gone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-139 (team-map-provenance#NFR-03): W2, a file
    `orders/dist/openapi.yaml` made on disk in a folder the walk never enters, and by hand a
    record of it with its digest in orders' entry; the recorder. The lookup prints it `gone`
    and never opens it, while it opens orders' document (the positive precondition)."""
    ws = w2(tmp_path, capsys)
    dist = ws / "orders" / "dist" / "openapi.yaml"
    write(dist, _openapi("orders-dist", "v1"))
    record = f"file dist/openapi.yaml {digest_of(dist.read_bytes())}"
    edit(map_of(ws), "file openapi.yaml ", f"{record}\nfile openapi.yaml ")
    seen = opens_recorded(monkeypatch)
    run = lookup(capsys, ws, "--service", "orders")
    gone = {"orders": changed_since_read("orders", "orders/dist/openapi.yaml (gone)")}
    assert_tail(run, ws, gone, service="orders")
    opened = {opened_key(path) for path in seen}
    assert opened_key(ws / ORDERS_OPENAPI) in opened, sorted(opened)
    assert opened_key(dist) not in opened, sorted(opened)


def test_a_row_names_a_folder_only_through_the_scan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-141 (team-map-provenance#NFR-03): W2 with rows added by hand for
    `../outside`, where `tmp_path/outside` is a git repository holding an OpenAPI document, and
    for `Orders`, the name of an existing folder in another case; the recorder. Each prints its
    row and `unknown`, its folder named, in the order of its row, and nothing under `outside`
    is opened, while orders' document is (the positive precondition)."""
    ws = w2(tmp_path, capsys)
    outside = tmp_path / "outside"
    write(outside / "openapi.yaml", _openapi("outside-api", "v1"))
    git_init(outside)
    last = table_lines(map_of(ws))[-1]
    # Eight cells: a write's map has Clone URL last (team-project-collaboration, design C1).
    added = [
        f"| {name} | - | Go | - | - | - | - | - |" for name in ("../outside", "Orders")
    ]
    replace_line(map_of(ws), last, [last, *added])
    seen = opens_recorded(monkeypatch)
    run = lookup(capsys, ws)
    expected = {
        **UNCHANGED_W2,
        "../outside": no_folder("../outside"),
        "Orders": no_folder("Orders"),
    }
    assert_tail(run, ws, expected)
    assert "openapi.yaml" in opened_under(seen, ws / "orders"), sorted(seen)
    assert opened_under(seen, outside) == set()


def test_a_row_named_for_the_specs_repository_prints_unknown_its_folder_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Beside team-map-provenance#TC-141 (team-map-provenance#NFR-03): the four-language copy
    in the specs layout, written once, then a row named `specs` added by hand to the map file in
    the specs repository. The scan the lookup judges by leaves out the tracked location, so the
    specs repository is no service's folder: the row prints the verdict of a row whose folder
    the scan does not carry (`provenance`'s own text for it, not typed here), where a scan that
    counted the specs repository would print that the block has no entry for it."""
    ws = copy_four_language(tmp_path)
    specs = specs_layout(ws)
    assert si(capsys, ws, "--tracked-location", str(specs), "--write").code == 0
    path = map_of(specs)
    last = table_lines(path)[-1]
    # Eight cells: a write's map has Clone URL last (team-project-collaboration, design C1).
    replace_line(path, last, [last, "| specs | - | Go | - | - | - | - | - |"])
    run = lookup(capsys, ws, "--service", "specs")
    expected = {"specs": unknown("specs", provenance.Reason.NO_FOLDER)}
    assert_tail(run, ws, expected, service="specs", read=path)


def test_a_workspace_path_through_a_link_and_a_parent_step_reads_as_its_normal_form(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The lookup judges the workspace in the form it reads it: W2 at `<tmp>/c/ws`, and
    `<tmp>/c/lnk`, a link to `<tmp>/c/elsewhere/inner`. The path `<tmp>/c/lnk/../ws` names, by
    the kit's own normal form, the workspace `<tmp>/c/ws`, while the system resolves it to
    `<tmp>/c/elsewhere/ws`, which does not exist: the lookup prints what the plain path prints,
    exit code, error text and every line, the tail included. A call that judged the path as
    given would find no workspace there. Skipped and counted where the system folds the parent
    step before it follows the link (a junction on Windows), since the two paths then name one
    folder and the case could not fail."""
    ws = w2(tmp_path / "c", capsys)
    inner = tmp_path / "c" / "elsewhere" / "inner"
    inner.mkdir(parents=True)
    link = tmp_path / "c" / "lnk"
    _link_to(link, inner)
    if os.path.isdir(link / ".." / "ws"):
        pytest.skip("the system folds the parent step here: counted, never a pass")
    plain = lookup(capsys, ws)
    assert_tail(plain, ws, UNCHANGED_W2)
    through = lookup(capsys, link / ".." / "ws")
    assert (through.code, through.err, through.lines) == (
        plain.code,
        plain.err,
        plain.lines,
    )


@pytest.mark.parametrize("plant", ["link out of the workspace", "named pipe"])
def test_a_read_file_that_is_no_regular_file_prints_unknown_within_the_bound(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    plant: str,
) -> None:
    """team-map-provenance#TC-142 (team-map-provenance#NFR-03): after W2's write, orders'
    document replaced by a file link to a copy of its bytes outside the workspace, or by a named
    pipe; the recorder. Orders reads `unknown`, the file cannot be read now, and the run ends
    within 30 seconds; neither the outside copy nor the pipe is opened. Each plant is skipped
    and counted where the system cannot make it."""
    ws = w2(tmp_path, capsys)
    target = ws / ORDERS_OPENAPI
    kept = tmp_path / "outside" / "openapi.yaml"
    pipes: list[Path] = []
    if plant == "named pipe":
        pipes.append(piped(target))
    else:
        write(kept, target.read_bytes())
        target.unlink()
        try:
            target.symlink_to(kept)
        except OSError as error:
            pytest.skip(f"no file links here ({type(error).__name__}): counted")
    seen = opens_recorded(monkeypatch)
    run = bounded(lambda: lookup(capsys, ws, "--service", "orders"), pipes)
    cannot = {"orders": "unknown: orders/openapi.yaml cannot be read now"}
    assert_tail(run, ws, cannot, service="orders")
    opened = {opened_key(path) for path in seen}
    assert opened_key(ws / ORDERS_AGENTS) in opened, sorted(opened)
    assert not {opened_key(kept), opened_key(target)} & opened, sorted(opened)


# --- the lookup halves of the write's cases ----------------------------------------------------


def test_a_map_with_no_block_reads_unknown_until_its_first_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-12 (1) and (3) (team-map-provenance#UC-01 A1,
    team-map-provenance#AC-11 row 1): B0 written once and its block taken out (B0-). The
    lookup prints every service `unknown`, the map holding no digests, in the table's order;
    after one write, every service `unchanged`."""
    ws = freshness_workspace(tmp_path, capsys, "three-service")
    without_block(ws)
    run = lookup(capsys, ws)
    reasons = {name: unknown(name, provenance.Reason.NO_BLOCK) for name in SERVICES}
    assert_tail(run, ws, reasons)
    assert si(capsys, ws, "--write").code == 0
    assert_tail(lookup(capsys, ws), ws, dict.fromkeys(SERVICES, "unchanged"))


def test_a_file_the_write_could_not_read_reads_unknown_until_a_write_reads_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-15 and team-map-provenance#TC-19 (team-map-provenance#UC-01 A3):
    the first case's state written (exit 2), then orders' lookup names the admin document the write
    could not read; with its 0xFF byte removed, a write exits 0 and orders reads `unchanged`.
    Both writes accept orders, whose stamp each changes (team-project-collaboration design
    C3)."""
    ws = a3_workspace(tmp_path, capsys)
    assert si(capsys, ws, "--write", "--accept", "orders").code == 2
    unread = "unknown: the last service-index --write could not read "
    run = lookup(capsys, ws, "--service", "orders")
    admin = {"orders": f"{unread}orders/api/admin.openapi.yaml"}
    assert_tail(run, ws, admin, service="orders")
    path = ws / "orders" / "api" / "admin.openapi.yaml"
    path.write_bytes(path.read_bytes().replace(b"\xff\n", b""))
    assert si(capsys, ws, "--write", "--accept", "orders").code == 0
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": "unchanged"}, service="orders")


def test_a_folder_the_write_could_not_list_reads_unknown_by_the_last_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-16 (team-map-provenance#UC-01 A3, team-map-provenance#AC-12 row
    4): M1, orders' document edited and `orders/clients` made unlistable, written (exit 2);
    with the folder still refused, orders' lookup names the folder the last write could not
    read, the first reason that holds. Skipped and counted where the folder can still be listed
    (Windows, root)."""
    ws = freshness_workspace(tmp_path, capsys, "four-language")
    p_edit(ws)
    clients = ws / "orders" / "clients"
    try:
        if not _made_unlistable(clients):
            pytest.skip(
                "an unlistable folder can still be listed here: counted, never a pass"
            )
        # Accepted: the edit and the folder change orders' stamp (team-project-collaboration
        # design C3), and only an accepted write records the new one.
        assert si(capsys, ws, "--write", "--accept", "orders").code == 2
        run = lookup(capsys, ws, "--service", "orders")
    finally:
        clients.chmod(0o700)
    text = "unknown: the last service-index --write could not read orders/clients"
    assert_tail(run, ws, {"orders": text}, service="orders")


def test_after_the_first_move_over_a_written_block_orders_reads_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-24 (2) (team-map-provenance#UC-01 A6): W2's map file kept aside,
    the way back run, the copy put back, orders' document edited, and the move written (exit
    0): the move accepts orders, whose stamp the edit changes (team-project-collaboration
    design C3), and writes the block anew, so orders reads `unchanged`."""
    ws = w2(tmp_path, capsys)
    aside = map_of(ws).read_bytes()
    assert si(capsys, ws, "--write", "--in-agents-md").code == 0
    write(map_of(ws), aside)
    p_edit(ws)
    assert si(capsys, ws, "--write", "--accept", "orders").code == 0
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": "unchanged"}, service="orders")


def test_a_file_edited_between_its_digest_and_its_read_prints_changed_since_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-32 (team-map-provenance#UC-01 step 1, team-map-provenance#R-02): the
    four-language copy in the parent layout with no map, written once while the digest function
    is wrapped by a call-through that, once it has digested `orders/openapi.yaml`, rewrites it
    to `version: v2` (replaces code, to prove a guard bites: the digest-first order). Orders'
    Produces reads the value read after the edit, and its lookup prints the edit. A run that
    read first and digested second would keep the value read before the edit, and its lookup
    would print `changed since read` too, so the cell assertion is what proves the digest-first
    order. The wrapper takes the digest function's arguments as they come, the file's path
    last, so it follows the entry point under its name (team-map-provenance#CH-39 adds the
    service's folder to them)."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    (ws / ".ai").mkdir()
    real = service_index.digest_file

    def digest_then_edit(*arguments: Path) -> str:
        digest = real(*arguments)
        path = arguments[-1]
        if path == ws / ORDERS_OPENAPI and "version: v1" in written(path):
            edit(path, "version: v1", "version: v2")
        return digest

    monkeypatch.setattr(service_index, "digest_file", digest_then_edit)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    # This cell proves digest-first: a read-first write keeps the version read before the edit.
    assert "orders-api@v2" in cells(row_line(map_of(ws), "orders"))[5]
    run = lookup(capsys, ws, "--service", "orders")
    edited = {"orders": changed_since_read("orders", "orders/openapi.yaml (edited)")}
    assert_tail(run, ws, edited, service="orders")


@pytest.mark.parametrize("plant", ["an entry for no service", "a file record missing"])
def test_a_stale_or_thinned_block_prints_what_it_still_measures(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """team-map-provenance#TC-156 (1) (team-map-provenance#NFR-09): W2 with, by hand, an entry
    for `ghost`, a service the table does not hold, or orders' `pyproject.toml` record deleted.
    No line names `ghost` and both services read `unchanged`; or orders names the file that
    appeared."""
    ws = w2(tmp_path, capsys)
    if plant == "an entry for no service":
        ghost = (
            "service ghost\nfile AGENTS.md sha256:0000000000000000\n\nservice orders\n"
        )
        edit(map_of(ws), "service orders\n", ghost)
        expected = UNCHANGED_W2
    else:
        lines = lines_of(map_of(ws))
        (record,) = [line for line in lines if line.startswith("file pyproject.toml")]
        replace_line(map_of(ws), record, [])
        appeared = changed_since_read("orders", "orders/pyproject.toml (appeared)")
        expected = {"billing": "unchanged", "orders": appeared}
    run = lookup(capsys, ws)
    assert_tail(run, ws, expected)
    assert "ghost" not in run.out


@pytest.mark.parametrize("kind", list(CLASS_DEFECTS))
def test_after_a_write_over_a_class_table_disagreement_every_service_reads_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """team-map-provenance#TC-163 (4) (team-map-provenance#CH-02): W2 with one `file` record of
    orders made to disagree with the source classes, which the lookup reads as a block it
    cannot read (the positive precondition), then written: the write, which accepts orders
    (the record makes its stamp differ, team-project-collaboration design C3), rewrites the
    stamps whole, and both services read `unchanged`."""
    ws = w2(tmp_path, capsys)
    class_table_disagreement(ws, kind)
    refused = lookup(capsys, ws)
    assert (
        refused.code == 0
        and "unknown: the provenance block cannot be read" in refused.out
    )
    assert si(capsys, ws, "--write", "--accept", "orders").code == 0
    assert_tail(lookup(capsys, ws), ws, UNCHANGED_W2)


def test_a_read_file_linked_out_of_the_workspace_reads_unknown_by_the_last_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-164 (3) (team-map-provenance#UC-01 A3,
    team-map-provenance#NFR-03): M1 with `billing/src/package.json` made a link to a
    `package.json` outside the workspace whose name is `leaked-token`, and billing's command
    changed in its README; the write exits 2. Billing's lookup names the file the last write
    could not read, and no line holds `leaked-token`. Skipped and counted where the system
    cannot make a file link."""
    ws = freshness_workspace(tmp_path, capsys, "four-language")
    outside = tmp_path / "outside" / "package.json"
    write(outside, '{"name": "leaked-token", "scripts": {"test": "jest"}}\n')
    try:
        (ws / "billing" / "src" / "package.json").symlink_to(outside)
    except OSError as error:
        pytest.skip(f"no file links here ({type(error).__name__}): counted")
    readme = ws / "billing" / "README.md"
    edit(readme, "Test command: dotnet test", "Test command: dotnet test --nologo")
    # Accepted: the plants change billing's stamp (team-project-collaboration design C3).
    assert si(capsys, ws, "--write", "--accept", "billing").code == 2
    run = lookup(capsys, ws, "--service", "billing")
    text = "unknown: the last service-index --write could not read billing/src/package.json"
    assert_tail(run, ws, {"billing": text}, service="billing")
    assert "leaked-token" not in run.out


# --- team-map-provenance CH-39: the stamp covers what the readers take -------------------------
#
# A `package.json` and the root `AGENTS.md` and `README.md` are digested by the parts the value
# readers take, and a `tsconfig.json` counts only beside a `package.json`
# (team-map-provenance#CH-39, `research/ch39/design-ch39.md`). Each case builds its workspace
# with a real write and plants its edit after it; the lookup's printed tail is what is proven.

BILLING_README = Path("billing", "README.md")
PROSE = "One more line of prose.\n"


def below_line(path: Path, number: int, text: str) -> None:
    """`text`, one or more whole lines, inserted directly below line `number` of `path`."""
    lines = written(path).splitlines(keepends=True)
    write(path, "".join([*lines[:number], text, *lines[number:]]))


def p_prose(path: Path) -> None:
    """team-map-provenance#P-prose for a root `AGENTS.md` or `README.md`: one line of prose
    inserted directly below the file's first line, outside every Routes section and on no
    `Test command:` line, so every line below it moves down by one."""
    below_line(path, 1, PROSE)


def both(billing: str = "unchanged", orders: str = "unchanged") -> dict[str, str]:
    """W2's two verdicts, in its table's order."""
    return {"billing": billing, "orders": orders}


PROSE_EDITS: dict[str, tuple[Path, Callable[[Path], None]]] = {
    "a-prose-in-orders-agents-md": (ORDERS_AGENTS, p_prose),
    "b-prose-in-billing-readme": (BILLING_README, p_prose),
    "c-a-second-test-command": (
        ORDERS_AGENTS,
        lambda target: below_line(target, 6, "Test command: make check\n"),
    ),
}


@pytest.mark.parametrize("row", list(PROSE_EDITS))
def test_an_edit_outside_the_parts_the_readers_take_prints_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-168 (team-map-provenance#AC-10 row 3; team-map-provenance#CH-39):
    W2, then (a) P-prose of `orders/AGENTS.md`, (b) P-prose of `billing/README.md`, which moves
    its `Test command:` line from line 5 to line 6 and its Routes section down by one line, or
    (c) a second `Test command:` line below orders' first. Positive precondition: the file's
    bytes differ, and so does their digest with CRLF read as LF, so a whole-file digest would
    read the edit. Both services read `unchanged`, the sentence last: the parts hold no line
    numbers, no prose outside a Routes section and only the first `Test command:` line."""
    ws = w2(tmp_path, capsys)
    relative, plant = PROSE_EDITS[row]
    target = ws / relative
    before = target.read_bytes()
    plant(target)
    assert target.read_bytes() != before
    assert digest_of(target.read_bytes()) != digest_of(before)
    if relative == BILLING_README:
        assert line_of(target, "Test command: dotnet test") == 6
    assert_tail(lookup(capsys, ws), ws, UNCHANGED_W2)


COMMAND_EDITS: dict[str, tuple[Path, str, str, dict[str, str]]] = {
    "a-orders-command-changed": (
        ORDERS_AGENTS,
        ORDERS_COMMAND,
        "Test command: uv run pytest -q\n",
        both(orders=changed_since_read("orders", "orders/AGENTS.md (edited)")),
    ),
    "b-billing-command-changed": (
        BILLING_README,
        "Test command: dotnet test\n",
        "Test command: dotnet test --nologo\n",
        both(billing=changed_since_read("billing", "billing/README.md (edited)")),
    ),
    "c-orders-command-deleted": (
        ORDERS_AGENTS,
        ORDERS_COMMAND,
        "",
        both(orders=changed_since_read("orders", "orders/AGENTS.md (edited)")),
    ),
    "d-control-command-in-backticks": (
        ORDERS_AGENTS,
        ORDERS_COMMAND,
        "Test command: `uv run pytest`\n",
        both(),
    ),
}


@pytest.mark.parametrize("row", list(COMMAND_EDITS))
def test_an_edit_to_the_first_test_commands_command_prints_changed_since_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-169 (team-map-provenance#AC-07 row 2; team-map-provenance#CH-39):
    W2, then (a) orders' `Test command:` line given another command, (b) billing's, in its
    `README.md`, or (c) orders' line deleted, so its file holds none: the file reads `edited`
    and the other service `unchanged`. The control (d) writes orders' command in backticks,
    which leaves the command `_labelled` gives equal: both read `unchanged`, the part being the
    command or its absence, not the line."""
    ws = w2(tmp_path, capsys)
    relative, old, new, verdicts = COMMAND_EDITS[row]
    before = (ws / relative).read_bytes()
    edit(ws / relative, old, new)
    assert (ws / relative).read_bytes() != before
    assert_tail(lookup(capsys, ws), ws, verdicts)


def test_a_readme_command_counts_where_the_rules_files_command_wins(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-169 (e) (team-map-provenance#CH-39, design-ch39 "What still
    counts"): W2 with an `orders/README.md` holding its own `Test command:` line before the
    write, so orders' `AGENTS.md` command wins the cell. Editing only the README's command
    then reads `changed since read`, naming the README, though the README gives no value: each
    file's parts are its own, whichever file gives the value."""
    ws = w2_before_its_write(tmp_path)
    readme = ws / "orders" / "README.md"
    write(readme, "# orders\n\nTest command: make readme-test\n")
    w2_written(tmp_path, capsys)
    assert cells(row_line(map_of(ws), "orders"))[4] == "`uv run pytest`"
    assert_tail(lookup(capsys, ws), ws, both())
    edit(
        readme, "Test command: make readme-test\n", "Test command: make readme-check\n"
    )
    assert_tail(
        lookup(capsys, ws),
        ws,
        both(orders=changed_since_read("orders", "orders/README.md (edited)")),
    )


ROUTES_EDITS: dict[str, Callable[[Path], None]] = {
    "a-a-row-appended-to-the-table": lambda target: write(
        target, written(target) + "| DELETE | /invoices/{id} |\n"
    ),
    "b-prose-inside-the-routes-section": lambda target: write(
        target, written(target) + "Every route needs a token.\n"
    ),
    "c-the-heading-renamed": lambda target: edit(
        target, "## Routes\n", "## Endpoints\n"
    ),
}


@pytest.mark.parametrize("row", list(ROUTES_EDITS))
def test_an_edit_inside_a_routes_section_prints_changed_since_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-170 (team-map-provenance#AC-07 row 2; team-map-provenance#CH-39):
    W2, then in `billing/README.md` (a) a row appended to its Routes table, (b) a line of prose
    appended inside its Routes section, below the table, or (c) its heading `## Routes` renamed
    `## Endpoints`, so no section is a Routes section. None changes a Method and Path header,
    and each reads `changed since read`: a line inside a Routes section counts, and so does an
    edit that makes or unmakes one."""
    ws = w2(tmp_path, capsys)
    target = ws / BILLING_README
    before = target.read_bytes()
    ROUTES_EDITS[row](target)
    assert target.read_bytes() != before
    edited = both(billing=changed_since_read("billing", "billing/README.md (edited)"))
    assert_tail(lookup(capsys, ws), ws, edited)


ORDERS_PACKAGE = Path("orders", "package.json")
ORDERS_CLIENT = Path("orders", "clients", "js", "package.json")


def json_rewritten(target: Path, indent: int) -> None:
    """`target` rewritten as `json.dumps` of its own object with `indent`, and a last line
    feed: the same object in other whitespace and on other lines."""
    write(target, json.dumps(json.loads(written(target)), indent=indent) + "\n")


def client_with(target: Path, **fields: object) -> None:
    """The nested `package.json` at `target` rewritten with `fields` over its own object."""
    data = cast("dict[str, object]", json.loads(written(target)))
    write(target, json.dumps({**data, **fields}, indent=2) + "\n")


UNREAD_PACKAGE_EDITS: dict[str, tuple[Path, Callable[[Path], None]]] = {
    "a-a-dependency-version": (
        ORDERS_PACKAGE,
        lambda target: edit(
            target,
            '"@example/orders-client": "1.0.0"',
            '"@example/orders-client": "1.1.0"',
        ),
    ),
    "b-another-script": (
        ORDERS_PACKAGE,
        lambda target: edit(
            target,
            '"test": "vitest run"',
            '"test": "vitest run",\n    "lint": "eslint ."',
        ),
    ),
    "c-other-whitespace-and-lines": (
        ORDERS_PACKAGE,
        lambda target: json_rewritten(target, 4),
    ),
    "d-a-nested-name-version-and-test": (
        ORDERS_CLIENT,
        lambda target: client_with(
            target,
            name="@example/orders-client-next",
            version="2.0.0",
            scripts={"test": "jest"},
        ),
    ),
}


def assert_package_records(ws: Path) -> None:
    """team-map-provenance#TC-171's positive precondition: orders' entry holds
    `file package.json` and `file clients/js/package.json`, each with a digest."""
    entry = entry_of(ws, "orders")
    for name in ("package.json", "clients/js/package.json"):
        assert any(line.startswith(f"file {name} sha256:") for line in entry), entry


@pytest.mark.parametrize("row", list(UNREAD_PACKAGE_EDITS))
def test_an_edit_to_a_package_json_outside_the_parts_prints_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-171 (team-map-provenance#AC-10 row 4; team-map-provenance#CH-39):
    TC-75's workspace, then (a) a dependency's version in `orders/package.json` changed, (b) a
    script added beside its `test`, (c) the file rewritten in other whitespace and on other
    lines, or (d) the nested `orders/clients/js/package.json` given another `name` and
    `version` and a `scripts.test`, which no reader takes from a nested file. Positive
    precondition: the file's bytes differ. Orders reads `unchanged`."""
    ws = by_name_workspace(tmp_path, capsys)
    assert_package_records(ws)
    relative, plant = UNREAD_PACKAGE_EDITS[row]
    before = (ws / relative).read_bytes()
    plant(ws / relative)
    assert (ws / relative).read_bytes() != before
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": "unchanged"}, service="orders")


READ_PACKAGE_EDITS: dict[str, tuple[Path, Callable[[Path], None]]] = {
    "a-the-root-test-script": (
        ORDERS_PACKAGE,
        lambda target: edit(target, '"vitest run"', '"vitest run --coverage"'),
    ),
    "b-the-root-test-script-removed": (
        ORDERS_PACKAGE,
        lambda target: edit(
            target, '"build": "tsc",\n    "test": "vitest run"', '"build": "tsc"'
        ),
    ),
    "c-typescript-removed": (
        ORDERS_PACKAGE,
        lambda target: edit(target, '"typescript": "5.4.5",\n    ', ""),
    ),
    "d-typescript-added-to-the-nested-file": (
        ORDERS_CLIENT,
        lambda target: client_with(target, devDependencies={"typescript": "5.4.5"}),
    ),
}


@pytest.mark.parametrize("row", list(READ_PACKAGE_EDITS))
def test_an_edit_to_a_part_of_a_package_json_prints_changed_since_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-172 (team-map-provenance#AC-07; team-map-provenance#CH-39):
    TC-171's workspace, then (a) the root `scripts.test` changed, (b) removed with the `build`
    script kept, (c) `typescript` removed from the root file's dev dependencies, or (d) a
    `devDependencies` holding `typescript` added to the nested file: the `typescript` key of any
    `package.json` counts, though here it decides no Language. The file reads `edited`."""
    ws = by_name_workspace(tmp_path, capsys)
    assert_package_records(ws)
    relative, plant = READ_PACKAGE_EDITS[row]
    plant(ws / relative)
    shown = relative.as_posix()
    run = lookup(capsys, ws, "--service", "orders")
    edited = {"orders": changed_since_read("orders", f"{shown} (edited)")}
    assert_tail(run, ws, edited, service="orders")


# Orders' `file` records in W2 (team-map-provenance#TC-05), by escaped path.
W2_ORDERS_FILES = (
    "AGENTS.md",
    "asyncapi.yaml",
    "clients/js/package.json",
    "openapi.yaml",
    "pyproject.toml",
    "schema.graphql",
)
LONE_TSCONFIG = Path("orders", "web", "tsconfig.json")


def file_records(ws: Path, service: str) -> list[str]:
    """The paths of `service`'s `file` records, in the block's order."""
    return [
        line.split(" ")[1] for line in entry_of(ws, service) if line.startswith("file ")
    ]


def lone_tsconfig_workspace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """team-map-provenance#TC-174's workspace: W2 built with `orders/web/tsconfig.json` holding
    `{}`, in a folder with no `package.json`, before its write. Positive precondition: orders'
    `file` records are TC-05's six, and none names `tsconfig.json`."""
    ws = w2_before_its_write(tmp_path)
    write(ws / LONE_TSCONFIG, "{}\n")
    w2_written(tmp_path, capsys)
    assert file_records(ws, "orders") == list(W2_ORDERS_FILES)
    return ws


LONE_EDITS: dict[str, Callable[[Path], None]] = {
    "a-a-second-lone-one": lambda ws: write(
        ws / "orders" / "tools" / "tsconfig.json", "{}\n"
    ),
    "b-its-folder-renamed": lambda ws: os.rename(
        ws / "orders" / "web", ws / "orders" / "site"
    ),
    "c-edited": lambda ws: write(ws / LONE_TSCONFIG, '{"compilerOptions": {}}\n'),
    "d-deleted": lambda ws: (ws / LONE_TSCONFIG).unlink(),
}


@pytest.mark.parametrize("row", list(LONE_EDITS))
def test_a_tsconfig_json_with_no_package_json_beside_it_is_in_no_record_and_no_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-174 (team-map-provenance#AC-10 rows 5 and 6,
    team-map-provenance#UC-01 step 1; team-map-provenance#CH-39, rule 6): TC-174's workspace,
    whose dry run first prints orders' surface as the walk saw it, the lone `tsconfig.json`
    counted among the file names matched as it was at `7a13954` (`Surface` keeps the walk's
    count). Then (a) a second lone one added, (b) its folder renamed, which moves it with
    identical bytes, (c) it edited, or (d) it deleted: (1) orders' lookup reads `unchanged` and
    no line names `tsconfig.json`; (2) the scan exits 0 with SCAN(0, 0, 2; 2, 0, 0); (3) a write
    exits 0, changes no kit value and records no `tsconfig.json`."""
    ws = lone_tsconfig_workspace(tmp_path, capsys)
    dry = si(capsys, ws)
    assert dry.code == 0, dry.out
    (surface,) = [
        line for line in dry.lines if line.startswith("--- service-index orders:")
    ]
    digested = [line for line in entry_of(ws, "orders") if " sha256:" in line]
    matched = len(W2_ORDERS_FILES) + 1  # the six records and the lone `tsconfig.json`
    assert f"matched {matched} file names" in surface, surface
    assert surface.endswith(f", hashed {len(digested)} files ---"), surface
    LONE_EDITS[row](ws)
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": "unchanged"}, service="orders")
    assert "tsconfig.json" not in run.out
    scan = scan_of(capsys, ws)
    assert (scan.code, scan.lines[0]) == (0, scan_line(0, 2, (2, 0, 0))), scan.out
    again = si(capsys, ws, "--write")
    assert again.code == 0, again.out
    assert "kit values changed: 0" in again.lines, again.out
    assert not [name for name in file_records(ws, "orders") if "tsconfig" in name]


@pytest.mark.parametrize(
    "row",
    [
        "a-beside-the-nested-package-json",
        "b-a-package-json-added",
        "c-it-removed-again",
    ],
)
def test_a_tsconfig_json_beside_a_package_json_appears_and_goes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-175 (team-map-provenance#AC-07 row 5; team-map-provenance#CH-39,
    rule 6): (a) W2, then a `tsconfig.json` added beside the nested `orders/clients/js/
    package.json`: it appeared. (b) TC-174's workspace, then a `package.json` added beside the
    lone `tsconfig.json`: both appeared, the `tsconfig.json` now a source counted by its name.
    (c) After (b) and a write that records both, the `package.json` deleted: both are gone, the
    `tsconfig.json` alone again and out of the walk list."""
    if row.startswith("a-"):
        ws = w2(tmp_path, capsys)
        write(ws / "orders" / "clients" / "js" / "tsconfig.json", "{}\n")
        verdict = changed_since_read(
            "orders", "orders/clients/js/tsconfig.json (appeared)"
        )
    else:
        ws = lone_tsconfig_workspace(tmp_path, capsys)
        web = ws / "orders" / "web" / "package.json"
        write(web, '{"name": "web"}\n')
        change = "appeared"
        if row.startswith("c-"):
            # Accepted: the new file changes orders' stamp (team-project-collaboration,
            # design C3), and only an accepted write records both.
            assert si(capsys, ws, "--write", "--accept", "orders").code == 0
            records = file_records(ws, "orders")
            assert {"web/package.json", "web/tsconfig.json"} <= set(records), records
            web.unlink()
            change = "gone"
        verdict = changed_since_read(
            "orders",
            f"orders/web/package.json ({change}), orders/web/tsconfig.json ({change})",
        )
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": verdict}, service="orders")


CONTENT_FAULTS: dict[str, tuple[Callable[[Path], None], bool]] = {
    "a-a-code-block-never-closed": (
        lambda target: write(target, written(target) + "```\n"),
        True,
    ),
    "b-a-byte-that-is-no-utf-8": (
        lambda target: write(target, target.read_bytes() + b"\xff"),
        True,
    ),
    "c-control-a-closed-code-block": (
        lambda target: below_line(target, 1, "```\n```\n"),
        False,
    ),
}


@pytest.mark.parametrize("row", list(CONTENT_FAULTS))
def test_a_content_fault_in_a_root_readme_prints_changed_since_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-176 (team-map-provenance#AC-07; team-map-provenance#CH-39, rule
    3): W2, then in `billing/README.md` (a) a line of three backticks appended, a code block
    that never closes, or (b) the byte 0xFF appended (P-notutf8): (1) billing reads `changed
    since read`, the parts being the fixed marker, never reason 8, and orders `unchanged`; (2)
    the scan exits 1 with billing's `changed-since-read` finding. The control (c), a closed code
    block outside every part, reads `unchanged` and the scan exits 0."""
    ws = w2(tmp_path, capsys)
    plant, faulty = CONTENT_FAULTS[row]
    target = ws / BILLING_README
    before = target.read_bytes()
    plant(target)
    assert target.read_bytes() != before
    edited = changed_since_read("billing", "billing/README.md (edited)")
    verdicts = both(billing=edited) if faulty else UNCHANGED_W2
    assert_tail(lookup(capsys, ws), ws, verdicts)
    scan = scan_of(capsys, ws)
    finding = (
        f"{MAP_FILE.as_posix()}:{row_number(ws, 'billing')}: MAJOR changed-since-read: "
        "billing: billing/README.md (edited)"
    )
    # The clone-state sentence is the finding's note line, right under it (CH-33).
    note = f"  {CLONE_STATE.format(service='billing')}"
    if faulty:
        assert scan.code == 1 and finding in scan.lines, scan.out
        assert scan.lines[scan.lines.index(finding) + 1] == note, scan.out
    else:
        assert scan.code == 0, scan.out


PACKAGE_FAULTS: dict[str, tuple[Callable[[Path], None], str]] = {
    "a-a-json-array": (
        lambda target: write(target, "[]\n"),
        changed_since_read("orders", "orders/package.json (edited)"),
    ),
    "b-no-json": (
        lambda target: write(target, '{"name": '),
        changed_since_read("orders", "orders/package.json (edited)"),
    ),
    "c-control-its-keys-reversed": (
        lambda target: write(
            target,
            json.dumps(
                dict(
                    reversed(
                        list(
                            cast(
                                "dict[str, object]", json.loads(written(target))
                            ).items()
                        )
                    )
                ),
                indent=2,
            )
            + "\n",
        ),
        "unchanged",
    ),
}


@pytest.mark.parametrize("row", list(PACKAGE_FAULTS))
def test_a_package_json_that_is_no_json_object_prints_changed_since_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], row: str
) -> None:
    """team-map-provenance#TC-177 (team-map-provenance#AC-07; team-map-provenance#CH-39, rules
    3 and 4): TC-171's workspace, then `orders/package.json` rewritten (a) as a JSON array or
    (b) as text that does not parse: the fixed marker, so orders reads `changed since read`.
    The control (c), the same object with its keys in the reverse order, reads `unchanged`: the
    parts are serialized with sorted keys and hold no map of the file's own."""
    ws = by_name_workspace(tmp_path, capsys)
    plant, verdict = PACKAGE_FAULTS[row]
    target = ws / ORDERS_PACKAGE
    before = target.read_bytes()
    plant(target)
    assert target.read_bytes() != before
    run = lookup(capsys, ws, "--service", "orders")
    assert_tail(run, ws, {"orders": verdict}, service="orders")


def guard_refusing(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    """team-map-provenance#P-unreadable's guard form: the workspace guard answers "not opened"
    for `target` alone. Replaces code, to simulate what Windows cannot make: a read file the
    system refuses to open."""
    real = workspace.guard

    def guard(
        root: Path, cited: str | Path, base: Path | None = None
    ) -> workspace.GuardedPath:
        guarded = real(root, cited, base)
        if guarded.path is None or Path(cited) != target:
            return guarded
        return workspace.GuardedPath(guarded.cited, None, "lexically")

    monkeypatch.setattr(workspace, "guard", guard)


ACCESS_FAULTS: dict[str, tuple[Path, dict[str, str]]] = {
    "a-billing-readme": (
        BILLING_README,
        both(billing="unknown: billing/README.md cannot be read now"),
    ),
    "b-orders-nested-package-json": (
        ORDERS_CLIENT,
        both(orders="unknown: orders/clients/js/package.json cannot be read now"),
    ),
}


@pytest.mark.parametrize("form", ["mode 000", "guard"])
@pytest.mark.parametrize("row", list(ACCESS_FAULTS))
def test_an_access_fault_in_a_parts_kind_prints_unknown_by_reason_8(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    row: str,
    form: str,
) -> None:
    """team-map-provenance#TC-178 (team-map-provenance#AC-12 row 3; team-map-provenance#CH-39,
    rule 3): W2, then P-unreadable of (a) `billing/README.md` or (b)
    `orders/clients/js/package.json`, in both of the plant's forms: the file's service reads
    `unknown`, the file cannot be read now (reason 8), the other `unchanged`, and no line holds
    `changed since read`: an access fault raises, never the marker. The mode-000 form is
    skipped and counted where such a file can still be read (Windows, root)."""
    ws = w2(tmp_path, capsys)
    relative, verdicts = ACCESS_FAULTS[row]
    target = ws / relative
    try:
        if form == "guard":
            guard_refusing(monkeypatch, target)
        elif not _made_unreadable(target):
            pytest.skip("a mode-000 file can still be read here: counted, never a pass")
        run = lookup(capsys, ws)
    finally:
        target.chmod(0o600)
    assert_tail(run, ws, verdicts)
    assert "changed since read" not in run.out


def test_a_parts_kind_edited_between_its_digest_and_its_read_prints_changed_since_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-map-provenance#TC-181 (team-map-provenance#UC-01 step 1, team-map-provenance#R-02;
    team-map-provenance#CH-39, rule 1): the four-language copy in the parent layout with no
    map, written once while the digest function is wrapped by a call-through that, once it has
    digested `orders/AGENTS.md`, rewrites its line 6 to `Test command: uv run pytest -q`
    (replaces code, to prove a guard bites: the digest-first order for a parts kind). Orders'
    Test command reads the value read after the edit, and its lookup prints the edit. A run that
    read first and digested second would keep the command read before the edit, and its lookup
    would print `changed since read` too, so the cell assertion is what proves the digest-first
    order. The wrapper takes the digest function's arguments as they come, the file's path last."""
    ws = copy_four_language(tmp_path)
    parent_layout(ws)
    (ws / ".ai").mkdir()
    real = service_index.digest_file
    agents = ws / ORDERS_AGENTS

    def digest_then_edit(*arguments: Path) -> str:
        digest = real(*arguments)
        path = arguments[-1]
        if path == agents and ORDERS_COMMAND in written(path):
            edit(path, ORDERS_COMMAND, "Test command: uv run pytest -q\n")
        return digest

    monkeypatch.setattr(service_index, "digest_file", digest_then_edit)
    assert si(capsys, ws, "--tracked-location", str(ws), "--write").code == 0
    # This cell proves digest-first: a read-first write keeps the command read before the edit.
    assert cells(row_line(map_of(ws), "orders"))[4] == "`uv run pytest -q`"
    run = lookup(capsys, ws, "--service", "orders")
    edited = {"orders": changed_since_read("orders", "orders/AGENTS.md (edited)")}
    assert_tail(run, ws, edited, service="orders")


# The four records team-map-provenance#TC-182 gives the whole-file digest, by service and path.
WHOLE_FILE_RECORDS = (
    ("billing", "AGENTS.md"),
    ("billing", "README.md"),
    ("orders", "AGENTS.md"),
    ("orders", "clients/js/package.json"),
)


def whole_file_block(ws: Path) -> None:
    """team-map-provenance#TC-182's block, rewritten by hand as the build at `7a13954` wrote it:
    the four records of `WHOLE_FILE_RECORDS` given the whole-file digest computed here (SHA-256
    over the bytes, CRLF read as LF, the first 16 hex digits), and a record
    `file web/tsconfig.json` with no digest added to orders' entry in path order. Positive
    precondition: each of the four digests differs from the one the write recorded."""
    lines = written(map_of(ws)).split("\n")
    service, inside, done = "", False, 0
    rewritten: list[str] = []
    for line in lines:
        if line == provenance.BEGIN or line == provenance.END:
            inside = line == provenance.BEGIN
        fields = line.split(" ")
        if inside and fields[0] == "service":
            service = fields[1]
        if (
            inside
            and fields[0] == "file"
            and (service, fields[1]) in WHOLE_FILE_RECORDS
        ):
            whole = digest_of((ws / service / fields[1]).read_bytes())
            assert whole != fields[2], line
            line = f"file {fields[1]} {whole}"
            done += 1
        rewritten.append(line)
        if inside and service == "orders" and line == "file schema.graphql":
            rewritten.append("file web/tsconfig.json")
    assert done == len(WHOLE_FILE_RECORDS), lines
    assert "file web/tsconfig.json" in rewritten, lines
    write(map_of(ws), "\n".join(rewritten))


def test_a_block_written_before_ch_39_reads_changed_since_read_until_one_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-182 (team-map-provenance#AC-07, team-map-provenance#NFR-09;
    team-map-provenance#CH-39, rule 7): TC-174's workspace with its block rewritten as the build
    at `7a13954` wrote it (`whole_file_block`). (1) The lookup exits 0: billing reads `changed
    since read` for its `AGENTS.md` and `README.md`, orders for its `AGENTS.md` and nested
    `package.json`, and its lone `tsconfig.json` is gone, the safe direction; no verdict reads
    `unknown`, the record format being unchanged and a `tsconfig.json` record classed from its
    path alone. (2) One write exits 0, changes no kit value, records no `tsconfig.json`, and
    the four records hold the parts digests again. (3) Both services read `unchanged`. The
    write accepts both services: their stamps differ from the older build's
    (team-project-collaboration design C3)."""
    ws = lone_tsconfig_workspace(tmp_path, capsys)
    whole_file_block(ws)
    first = lookup(capsys, ws)
    stale = both(
        billing=changed_since_read(
            "billing", "billing/AGENTS.md (edited), billing/README.md (edited)"
        ),
        orders=changed_since_read(
            "orders",
            "orders/AGENTS.md (edited), orders/clients/js/package.json (edited), "
            "orders/web/tsconfig.json (gone)",
        ),
    )
    assert_tail(first, ws, stale)
    assert "unknown" not in first.out
    again = si(capsys, ws, "--write", "--accept", "billing", "--accept", "orders")
    assert again.code == 0, again.out
    assert "kit values changed: 0" in again.lines, again.out
    assert "web/tsconfig.json" not in file_records(ws, "orders")
    for service, name in WHOLE_FILE_RECORDS:
        record = f"file {name} {parts_digest_of(W2_PARTS[f'{service}/{name}'])}"
        assert record in entry_of(ws, service), entry_of(ws, service)
    assert_tail(lookup(capsys, ws), ws, UNCHANGED_W2)


# --- team-project-collaboration, design C3: a merge conflict, and the clone-state sentence ----

CONFLICT_SIDES = ("<<<<<<< HEAD", "=======", ">>>>>>> theirs")


def conflict_in(path: Path, starts: str) -> tuple[int, int]:
    """A git merge conflict as git leaves one, in place of the one line of `path` that starts
    with `starts`: that line on our side, the same line with `v1` made `v2` on theirs. The
    numbers of its first and last lines."""
    lines = path.read_text(encoding="utf-8").split("\n")
    (at,) = [n for n, line in enumerate(lines) if line.startswith(starts)]
    theirs = lines[at].replace("v1", "v2")
    assert theirs != lines[at], lines[at]
    ours, middle, end = CONFLICT_SIDES
    lines[at : at + 1] = [ours, lines[at], middle, theirs, end]
    write(path, "\n".join(lines))
    return at + 1, at + 5


def test_the_lookup_names_a_merge_conflict_in_the_table_and_its_recovery(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-67: W2's table holds a git merge conflict around orders'
    row. The lookup exits 2 with one line: the map file at the conflict's first line, `a git
    merge conflict, lines <first> to <last>`, and the recovery in its order: `git checkout`
    of the pushed version, then the write, then `git add`."""
    ws = w2(tmp_path, capsys)
    first, last = conflict_in(map_of(ws), "| orders |")
    run = lookup(capsys, ws)
    assert run.code == 2, run.out
    (line,) = run.lines
    assert line.startswith(
        f"{MAP_FILE.as_posix()}:{first}: could not measure: a git merge conflict, "
        f"lines {first} to {last}; "
    ), line
    order = [
        '`git checkout "origin/<default branch>" -- .ai/team-map.md`',
        "run the team-map write again",
        "`git add .ai/team-map.md`",
    ]
    assert all(part in line for part in order), line
    assert [line.index(part) for part in order] == sorted(
        line.index(part) for part in order
    )


def test_a_service_agents_md_in_the_middle_of_a_merge_never_stops_the_lookup(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-71: orders' own `AGENTS.md`, which the search reads,
    holds a git merge conflict; the map file is clean. The lookup exits 0 and prints the table:
    a file that holds no team-map marker is not the map's, whatever it holds."""
    ws = w2(tmp_path, capsys)
    agents = ws / ORDERS_AGENTS
    assert agents in workspace.search_team_map(ws).searched
    ours, middle, end = CONFLICT_SIDES
    write(agents, f"{written(agents)}{ours}\nours\n{middle}\ntheirs\n{end}\n")
    run = lookup(capsys, ws)
    assert run.code == 0, run.out
    table = table_lines(map_of(ws))
    assert run.lines[: len(table)] == table, run.out
    assert "merge conflict" not in run.out


def conflict_document(lines: Sequence[str]) -> spec_tables.Document:
    """A map file's text: the team-map block holding `lines` after its heading."""
    text = "\n".join([TEAM_MAP_BEGIN, "## Team map", *lines, TEAM_MAP_END, ""])
    return spec_tables.parse_document(Path(MAP_FILE), text)


def conflict_named(document: spec_tables.Document) -> str | None:
    """What `blocks_in` says of `document`'s team-map block: the conflict text it stops on, or
    None when it finds the block, which it must then find once."""
    try:
        found = workspace.blocks_in(document, workspace.TEAM_MAP)
    except spec_tables.CouldNotMeasure as refused:
        return f"{refused.line}: {refused.what}"
    assert len(found) == 1, found
    return None


def test_conflict_markers_inside_a_code_fence_are_an_example() -> None:
    """team-project-collaboration#TC-69: `<<<<<<<` and `>>>>>>>` lines inside a fenced code
    block of the map file are an example: `blocks_in` reports no conflict and finds the block.
    The control, the same lines outside the fence, is a conflict at its first line, line 3."""
    ours, middle, end = CONFLICT_SIDES
    example = [ours, "ours", middle, "theirs", end]
    assert conflict_named(conflict_document(["```", *example, "```"])) is None
    named = conflict_named(conflict_document(example))
    assert named is not None and named.startswith(
        "3: a git merge conflict, lines 3 to 7;"
    )


@pytest.mark.parametrize(
    ("lines", "conflict"),
    [
        pytest.param(["======="], False, id="a-lone-middle"),
        pytest.param(["<<<<<<< HEAD", "ours"], False, id="b-an-open-and-no-end"),
        pytest.param([">>>>>>> theirs", "<<<<<<< HEAD"], False, id="c-the-end-first"),
        pytest.param(["<<<<<<< HEAD", ">>>>>>> theirs"], True, id="d-the-control"),
    ],
)
def test_only_an_open_and_a_later_end_marker_are_a_conflict(
    lines: list[str], conflict: bool
) -> None:
    """team-project-collaboration#TC-70: a lone `=======` line is no conflict, and neither is an
    open marker with no later end nor an end before the open; an open and a later end (d), the
    control, are."""
    named = conflict_named(conflict_document(lines))
    assert (named is not None) == conflict, named
    if conflict:
        assert named is not None and ": a git merge conflict, lines 3 to 4;" in named


def test_the_changed_since_read_verdict_names_the_members_clone_as_a_cause(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-76 (AC-24): orders' OpenAPI document edited after the
    write. Orders' lookup prints its verdict with the clone-state sentence after the file;
    billing, the control, reads `unchanged` with none."""
    ws = w2(tmp_path, capsys)
    p_edit(ws)
    run = lookup(capsys, ws)
    assert run.code == 0, run.out
    assert (
        "freshness orders: changed since read: orders/openapi.yaml (edited); this can mean "
        "your orders clone is at another commit than the last writer's, or holds "
        "uncommitted edits or a file git ignores there, such as a generated one"
        in run.lines
    ), run.out
    assert "freshness billing: unchanged" in run.lines, run.out


# --- team-project-collaboration, design C1 and C2: the nested note, monorepo freshness --------


def test_the_lookup_names_a_nested_repository_as_the_dry_run_does(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-16, the lookup's run (CH-19, design C1): W2 written, then a
    git repository at `group/billing`, one folder too deep to be a service. The lookup's notes
    hold `not indexed: nested (group/billing)` with its fix, before the blind-spot sentence,
    the line the dry run prints; the control, `group/notes` with no `.git`, adds no such
    note."""
    ws = w2(tmp_path, capsys)
    (ws / "group" / "notes").mkdir(parents=True)
    control = lookup(capsys, ws)
    assert control.code == 0, control.out
    assert not any("not indexed: nested" in line for line in control.lines), control.out
    git_init(ws / "group" / "billing")
    run = lookup(capsys, ws)
    assert run.code == 0, run.out
    note = "not indexed: nested (group/billing): if it is a service, clone it directly into the team folder"
    assert run.lines[-2:] == [note, provenance.BLIND_SPOT], run.out
    dry = si(capsys, ws)
    assert note in dry.lines, dry.out


def test_a_monorepo_lookup_judges_each_service_folder_from_the_same_scan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-151: TC-10's monorepo written, then `apps/web`'s declared
    `package.json` edited. The lookup reads `freshness apps/web: changed since read` with the
    file named, and `freshness services/api: unchanged`."""
    root = written_monorepo(tmp_path, capsys)
    path = root / "apps" / "web" / "package.json"
    write(path, package("web", "vitest run --coverage"))
    run = lookup(capsys, root)
    assert run.code == 0, run.out
    web = next(line for line in run.lines if line.startswith("freshness apps/web: "))
    assert web.startswith("freshness apps/web: changed since read: "), web
    assert "apps/web/package.json (edited)" in web, web
    assert "freshness services/api: unchanged" in run.lines, run.out


def test_a_monorepo_names_no_repository_inside_it_as_a_service_to_clone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-10's monorepo written, then a repository of its own at `third_party/proto`, as a
    submodule sits: neither the lookup nor the dry run names it as one folder too deep, and the
    verdicts stay, since the services are the folders the declaration names."""
    root = written_monorepo(tmp_path, capsys)
    git_init(root / "third_party" / "proto")
    run = lookup(capsys, root)
    assert run.code == 0, run.out
    assert "freshness apps/web: unchanged" in run.lines, run.out
    dry = si(capsys, root)
    assert dry.code == 0, dry.out
    for out in (run.out, dry.out):
        assert "third_party" not in out, out


@pytest.mark.parametrize("cause", ["a refused pattern", "no git repository"])
def test_a_monorepo_whose_folders_cannot_be_listed_still_prints_its_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], cause: str
) -> None:
    """TC-10's monorepo written, then its `package.json` declares a pattern the kit refuses, or
    git can no longer say what it tracks. The map is committed and readable, so the lookup prints
    the row and exits 0; the service's freshness is `unknown`, with what could not be measured,
    and nothing goes to stderr."""
    root = written_monorepo(tmp_path, capsys)
    row = next(
        line for line in written(map_of(root)).splitlines() if "| apps/web |" in line
    )
    if cause == "a refused pattern":
        write(root / "package.json", workspaces("apps/{web,admin}"))
        said = "package.json:"
    else:
        (root / ".git").rename(root / "git-away")
        said = "the files git tracks could not be listed"
    assert main(["team-map", "--workspace", str(root), "--service", "apps/web"]) == 0
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert row in lines, captured.out
    (fresh,) = [line for line in lines if line.startswith("freshness ")]
    assert fresh.startswith("freshness apps/web: unknown: ") and said in fresh, fresh
    assert lines[-1] == provenance.BLIND_SPOT, captured.out
    assert captured.err == ""


def test_the_blind_spot_sentence_names_a_monorepo_services_root_lock_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-154: as TC-153, written; the lookup's blind-spot sentence
    names files outside the service folder, the root lock file among them. Its control: the
    root lock file edited, the verdict still reads `unchanged`, which is the blind spot the
    sentence names."""
    root = monorepo(
        tmp_path / "shop",
        {
            "package.json": workspaces("apps/*"),
            "pnpm-lock.yaml": "lockfileVersion: '9.0'\n",
            "apps/web/package.json": package("web", "vitest run"),
        },
    )
    assert si(capsys, root, "--tracked-location", str(root), "--write").code == 0
    write(root / "pnpm-lock.yaml", "lockfileVersion: '9.1'\n")
    run = lookup(capsys, root)
    assert run.code == 0, run.out
    assert "freshness apps/web: unchanged" in run.lines, run.out
    sentence = run.lines[-1]
    assert sentence == provenance.BLIND_SPOT, run.out
    assert "outside the service's folder" in sentence and "root lock file" in sentence
