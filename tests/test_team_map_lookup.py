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
import io
import os
import re
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest
from test_service_index import (
    PAST_THE_ROOM,
    REPO_ROOT,
    TITLE,
    copy_four_language,
    over_in,
    padded,
    parent_layout,
    size_in,
    size_line,
    snapshot,
    specs_layout,
)
from test_service_index import SERVICES as FL_SERVICES
from test_spec_check import (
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
    copy_three_service,
    git_init,
    repeat_line,
    to_old_layout,
    to_specs_layout,
)

from lemmi_ai_kit import scaffold, service_index, spec_tables, workspace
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
    assert run.lines == [*table, READ_FROM_MAP]


def test_the_lookup_prints_one_service_under_the_header(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-on-demand-lookup#TC-37"""
    ws = copy_three_service(tmp_path)
    header, delimiter, *_ = table_lines(ws / MAP_FILE)
    run = lookup(capsys, ws, "--service", "billing")
    assert (run.code, run.err) == (0, ""), run
    billing = row_line(ws / MAP_FILE, "billing")
    assert run.lines == [header, delimiter, billing, READ_FROM_MAP]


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
    assert run.lines == [*table_lines(read), expected]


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
    assert run.lines == [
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
    assert run.lines[-1] == READ_FROM_MAP, run.out
    [extra] = run.lines[3:-1]
    assert ".ai/team-map.md" in extra, extra
    control = lookup(capsys, ws, "--service", clean)
    assert control.lines == [header, delimiter, row_line(path, clean), READ_FROM_MAP]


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
    assert run.lines[-1] == READ_FROM_MAP and "answer" not in run.out, run.out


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
    assert run.lines == [*table_lines(ws / MAP_FILE), READ_FROM_MAP]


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
    assert run.lines == [*table_lines(read), expected]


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
    assert run.lines == [*table_lines(ws / MAP_FILE), READ_FROM_MAP]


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
