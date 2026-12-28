"""`team-map --view`, the lead's table: counts, then one row for each service of the team map with its
owner, its last change, where its values came from, its freshness and whether it is cloned here
(team-services-view).

Every test but two runs the command in process over a made-up team folder of real repositories, whose
map the kit writes itself, so the record of what it read is the kit's own. Each commit of the team
project has a fixed day; `Team.commit` gives that day and the commit's id as the view prints them, so
no expected cell depends on the day the suite runs. The two others are the words, from made-up answers
of a freshness, and the scan of the module's source.

What a shared branch answers, and when, is tests/test_shared_branch.py's subject, whose made-up hosts
are used here; how the map is found and read is tests/test_team_map_lookup.py's.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import pytest
from test_shared_branch import (
    HOOKS,
    PROGRAM_SETTINGS,
    Files,
    Link,
    Service,
    cloned,
    entries,
    hosted,
    planted_program,
    put,
    ways_to_start,
    written,
)
from test_team_project import (
    ANOTHER_REPOSITORY,
    IDENTITY,
    NO_MAINTENANCE,
    NO_NETWORK,
    WORKSPACE_IGNORE,
    c_locale,
    git,
    repository,
    url,
)

from lemmi_ai_kit import team_view
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.provenance import Judged, Shared, State, Verdict

MAP, RULES = ".ai/team-map.md", "AGENTS.md"
WRITTEN = "2026-11-03"
SERVICES = ("billing", "catalog", "orders")
GO: Files = {
    "go.mod": "module example.com/service\n",
    RULES: "# Rules\n\nTest command: `go test ./...`\n",
}
MAKE: Files = {RULES: "# Rules\n\nTest command: `make test`\n"}
AS_READ = "3 read, 0 typed, 3 empty"
MASKED = "a character outside ASCII or a control character is printed as ?"
CUT = "a name with ... is whole in the table team-map prints without --view"


@pytest.fixture(autouse=True)
def own_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """git reads a global configuration of the test's own, which allows no web address and starts
    no maintenance, and no system one: environment variables only, process state the code reads."""
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("LC_ALL", "C")
    for name in ANOTHER_REPOSITORY:
        monkeypatch.delenv(name, raising=False)


# --- the made-up team and what it prints --------------------------------------------------------


class Row(NamedTuple):
    service: str
    owner: str
    change: str
    values: str
    freshness: str
    cloned: str


@dataclass(frozen=True)
class View:
    """What a run printed: its lines, and the table's rows, cut where the line of dashes says each
    column stands, so a cell that is out of line reads wrong."""

    lines: list[str]

    @property
    def rows(self) -> list[Row]:
        at = next(n for n, line in enumerate(self.lines) if line.startswith("---"))
        spans = [found.span() for found in re.finditer("-+", self.lines[at])]
        table = self.lines[at + 1 : self.lines.index("", at)]
        return [Row(*(line[a:b].strip() for a, b in spans)) for line in table]

    def __getitem__(self, service: str) -> Row:
        (row,) = [row for row in self.rows if row.service == service]
        return row

    @property
    def changes(self) -> dict[str, str]:
        return {row.service: row.change for row in self.rows}

    @property
    def counts(self) -> dict[str, int]:
        said = next(line for line in self.lines if line.startswith("services: "))
        parts = (part.rsplit(": ", 1) for part in said.split("; "))
        return {name: int(count) for name, count in parts}


@dataclass(frozen=True)
class Team:
    """A team folder and the repository that holds its map, the same one unless `project` names
    another."""

    capsys: pytest.CaptureFixture[str]
    folder: Path
    project: Path
    map_file: str = MAP

    @property
    def map(self) -> Path:
        return self.project / self.map_file

    def commit(self, day: str, at: str = "12:00:00 +0000") -> str:
        """One commit of all that changed in the team project, made on `day`, or at the moment
        `day` names when `at` is empty: the cell of a row that it changed."""
        git(self.project, "add", "-A")
        moment = f"{day}T{at}" if at else day
        made = {f"GIT_{who}_DATE": moment for who in ("AUTHOR", "COMMITTER")}
        subprocess.run(
            # A line of the message that reads like one of the commit's own facts.
            [
                "git",
                *IDENTITY,
                "commit",
                "-q",
                "-m",
                "change",
                "-m",
                f"parent {'1' * 40}",
            ],
            cwd=self.project,
            env=c_locale() | made,
            check=True,
        )
        return f"{day} {git(self.project, 'rev-parse', 'HEAD')[:8]}"

    def rewrite(self, change: Callable[[list[str]], list[str]]) -> None:
        """The table's rows, the header left out, as `change` gives them back."""
        lines = self.map.read_text(encoding="utf-8").split("\n")
        first = next(n for n, line in enumerate(lines) if line.startswith("|--")) + 1
        end = next(n for n in range(first, len(lines)) if not lines[n].startswith("|"))
        lines[first:end] = change(lines[first:end])
        self.map.write_text("\n".join(lines), encoding="utf-8", newline="\n")

    def fill(self, service: str, **values: str) -> None:
        """Type each of `values` into its column of the service's row, a `_` for a space."""
        text = self.map.read_text(encoding="utf-8")
        header = next(line for line in text.split("\n") if line.startswith("| Service"))
        columns = [cell.strip() for cell in header.split("|")]

        def typed(line: str) -> str:
            cells = line.split("|")
            if cells[1].strip() == service:
                for column, value in values.items():
                    cells[columns.index(column.replace("_", " "))] = f" {value} "
            return "|".join(cells)

        self.rewrite(lambda rows: [typed(line) for line in rows])

    def printed(self, *flags: str, code: int = 0) -> list[str]:
        assert main(["team-map", "--workspace", str(self.folder), *flags]) == code
        said = self.capsys.readouterr()
        assert said.err == ""
        return said.out.splitlines()

    def view(self) -> View:
        return View(self.printed("--view"))


def team(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    *services: str,
    layout: tuple[str, ...] = (),
) -> tuple[Team, str]:
    """A team folder with a repository for each of `services`, the map written by the kit and
    committed on `WRITTEN`; and the cell of a row that no later commit changed."""
    folder = root / "ws"
    for name in services or SERVICES:
        put(repository(folder / name, url(name)), GO)
    repository(folder)
    put(folder, {".gitignore": WORKSPACE_IGNORE, RULES: "# Team rules\n"})
    written(capsys, folder, *layout)
    made = Team(capsys, folder, folder, RULES if layout else MAP)
    return made, made.commit(WRITTEN)


def monorepo(root: Path, capsys: pytest.CaptureFixture[str]) -> tuple[Team, str]:
    """The same for one repository with two service folders."""
    folder = repository(root / "ws")
    package = '{"name": "app", "scripts": {"test": "vitest"}}\n'
    services = ("apps/admin", "apps/web")
    put(folder, {f"{name}/package.json": package for name in services})
    put(folder, {".ai/service-folders.txt": "\n".join(services), RULES: "# Rules\n"})
    git(folder, "add", "-A")
    written(capsys, folder)
    made = Team(capsys, folder, folder)
    return made, made.commit(WRITTEN)


# --- the last change of a row -------------------------------------------------------------------


def test_only_a_commit_that_changes_a_row_gives_it_a_new_day(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-01: a new owner, committed late in the evening west of Greenwich.
    Then what moves no row: team-services-view#TC-02, another file; team-services-view#TC-03, a
    table aligned with spaces, and the CRLF line ends of a Windows checkout;
    team-services-view#TC-04, the rows in another order."""
    made, first = team(tmp_path, capsys)
    made.fill("orders", Owner="Team Red")
    owner = made.commit("2026-11-10", at="23:30:00 -0800")
    days = {"billing": first, "catalog": first, "orders": owner}
    assert made.view().changes == days
    put(made.project, {"notes.md": "Notes\n"})
    made.commit("2026-11-11")
    assert made.view().changes == days
    made.rewrite(lambda rows: [row.replace(" | ", "    | ") for row in rows])
    made.commit("2026-11-12")
    assert made.view().changes == days
    made.map.write_bytes(made.map.read_bytes().replace(b"\n", b"\r\n"))
    assert made.view().changes == days
    git(made.project, "checkout", "-q", "--", MAP)
    made.rewrite(lambda rows: rows[::-1])
    made.commit("2026-11-13")
    turned = made.view()
    assert [row.service for row in turned.rows] == ["orders", "catalog", "billing"]
    assert turned.changes == days


def test_a_short_row_that_moved_keeps_its_day(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-04, for rows with less text than git by itself takes for a move."""
    made, _ = monorepo(tmp_path, capsys)
    made.rewrite(
        lambda rows: [
            f"|{row.split('|')[1]}|{' - |' * (row.count('|') - 2)}" for row in rows
        ]
    )
    days = dict.fromkeys(made.view().changes, made.commit("2026-11-10"))
    made.rewrite(lambda rows: rows[::-1])
    made.commit("2026-11-13")
    turned = made.view()
    assert [row.service for row in turned.rows] == ["apps/web", "apps/admin"]
    assert turned.changes == days


def test_a_renamed_row_and_one_that_came_back_have_that_day(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-06, committed in the early morning east of Greenwich;
    team-services-view#TC-07"""
    made, first = team(tmp_path, capsys)
    made.fill("orders", Service="purchases")
    renamed = made.commit("2026-11-11", at="02:00:00 +0530")
    days = {"billing": first, "catalog": first, "purchases": renamed}
    assert made.view().changes == days
    whole = made.map.read_text(encoding="utf-8")
    made.rewrite(lambda rows: rows[:-1])
    made.commit("2026-11-12")
    assert "purchases" not in made.view().changes
    made.map.write_text(whole, encoding="utf-8")
    assert made.commit("2026-11-20") == made.view()["purchases"].change


def test_a_row_that_a_merge_brought_keeps_the_commit_of_its_branch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-08"""
    made, first = team(tmp_path, capsys)
    git(made.project, "switch", "-q", "-c", "other")
    made.fill("billing", Owner="Team Blue")
    theirs = made.commit("2026-11-13")
    git(made.project, "switch", "-q", "main")
    made.fill("orders", Owner="Team Red")
    ours = made.commit("2026-11-14")
    git(made.project, "merge", "-q", "--no-ff", "-m", "both", "other")
    days = {"billing": theirs, "catalog": first, "orders": ours}
    assert made.view().changes == days


def test_a_map_that_moved_to_its_own_file_keeps_the_days_of_its_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-05: the table in `AGENTS.md`, then in the map file.
    team-services-view#TC-16: in `AGENTS.md` there is no record of what the kit read."""
    made, first = team(tmp_path, capsys, layout=("--in-agents-md",))
    made.fill("orders", Owner="Team Red")
    days = dict.fromkeys(SERVICES, first) | {"orders": made.commit("2026-11-10")}
    old = made.view()
    assert old.changes == days
    assert {row.values for row in old.rows} == {"not known"}
    written(capsys, made.folder)
    moved = Team(capsys, made.folder, made.project)
    assert moved.map.is_file()
    moved.commit("2026-11-18")
    now = moved.view()
    assert (now.changes, now["billing"].values) == (days, AS_READ)


# --- a day that cannot be known -------------------------------------------------------------------


def test_a_row_in_no_commit_and_a_folder_with_no_history_have_their_own_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-09: a row edited, the edit staged, a repository with no commit, and one
    whose commit does not hold the map.
    team-services-view#TC-11: no repository."""
    made, first = team(tmp_path, capsys)
    made.fill("orders", Owner="Team Red")
    days = dict.fromkeys(SERVICES, first) | {"orders": "not committed yet"}
    assert made.view().changes == days
    git(made.project, "add", "-A")
    assert made.view().changes == days
    git(made.project, "rm", "-q", "--cached", MAP)
    git(made.project, "commit", "-q", "-m", "the map is out")
    assert made.view().changes == dict.fromkeys(SERVICES, "not committed yet")
    (made.project / ".git").rename(tmp_path / "gone")
    assert made.view().changes == dict.fromkeys(SERVICES, "no history")
    repository(made.project)
    assert made.view().changes == dict.fromkeys(SERVICES, "not committed yet")


def test_a_row_older_than_a_shallow_clone_reads_as_cut(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-10: depth 1, depth 2, and each with the setting that has git leave its
    mark on the oldest commit out; then the whole history, as the guide's next step fetches it."""
    made, first = team(tmp_path, capsys)
    made.fill("orders", Owner="Team Red")
    owner = made.commit("2026-11-10")
    made.fill("billing", Owner="Team Blue")
    last = made.commit("2026-11-17")
    source, copy = made.project.as_uri(), tmp_path / "copy"
    git(tmp_path, "clone", "-q", "--depth", "1", source, copy.name)
    shallow = Team(capsys, copy, copy)
    cut = dict.fromkeys(SERVICES, "history cut")
    assert shallow.view().changes == cut
    git(copy, "config", "blame.showRoot", "true")
    assert shallow.view().changes == cut
    git(copy, "fetch", "-q", "--depth", "2")
    assert shallow.view().changes == cut | {"billing": last}
    git(copy, "config", "--unset", "blame.showRoot")
    assert shallow.view().changes == cut | {"billing": last}
    git(copy, "fetch", "-q", "--unshallow")
    days = {"billing": last, "catalog": first, "orders": owner}
    assert shallow.view().changes == days


def test_a_partial_clone_gives_no_day_and_fetches_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-12, the partial clone: it holds the map's last content alone. `origin` can
    be reached, and the control, a plain `git blame`, does fetch from it."""
    made, _ = team(tmp_path, capsys)
    made.fill("orders", Owner="Team Red")
    made.commit("2026-11-10")
    git(made.project, "config", "uploadpack.allowFilter", "true")
    git(made.project, "config", "uploadpack.allowAnySHA1InWant", "true")
    source, copy = made.project.as_uri(), tmp_path / "copy"
    git(tmp_path, "clone", "-q", "--filter=blob:none", source, copy.name)
    before = entries(copy / ".git" / "objects")
    seen = Team(capsys, copy, copy).view()
    assert seen.changes == dict.fromkeys(SERVICES, "not known")
    assert any(
        line.startswith("last change not known: git blame:") for line in seen.lines
    )
    values = "3 read, 1 typed, 2 empty"
    row = Row("orders", "Team Red", "not known", values, "not measured", "no")
    assert seen["orders"] == row
    assert entries(copy / ".git" / "objects") == before
    git(copy, "blame", "HEAD", "--", MAP)
    assert entries(copy / ".git" / "objects") != before


def test_a_day_is_the_one_git_log_prints_and_one_that_is_none_costs_no_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-12, a date git cannot have meant: commits with a zone in a form other
    programs have written, each near midnight; two dated in milliseconds and in nanoseconds, so in
    a year no calendar here holds. The settings ask git for another encoding, in which no line would be text."""
    made, first = team(tmp_path, capsys)
    git(made.project, "config", "i18n.logOutputEncoding", "UTF-16")
    made.fill("orders", Owner="Team Red")
    made.commit("2026-11-10", at="23:30:00 +0000")
    held = git(made.project, "cat-file", "commit", "HEAD")
    for zone in ("+1345", "-1200", "+0", "-7", "+051800"):
        commit = subprocess.run(
            ["git", "hash-object", "-t", "commit", "-w", "--stdin", "--literally"],
            cwd=made.project,
            input=held.replace("+0000", zone).encode(),
            capture_output=True,
            check=True,
        ).stdout.decode()
        git(made.project, "update-ref", "HEAD", commit.strip())
        # What git prints in the encoding of the settings starts with two bytes of its own.
        utf8 = ("-c", "i18n.logOutputEncoding=UTF-8")
        day = git(made.project, *utf8, "log", "-1", "--format=%cs").strip()
        assert made.view().changes["orders"] == f"{day} {commit[:8]}", zone
    made.fill("orders", Owner="Team Blue")
    far = made.commit("@1764547200000 +0000", at="").rsplit(" ", 1)[1]
    made.fill("billing", Owner="Team Blue")
    farther = made.commit("@1764547200000000000 +0000", at="").rsplit(" ", 1)[1]
    seen = made.view()
    days = {"billing": "not known", "catalog": first, "orders": "not known"}
    assert seen.changes == days
    reason = "last change not known: no day can be read from commit"
    assert f"{reason} {farther}, {far}" in seen.lines


@pytest.mark.parametrize("gone", [f"HEAD:{MAP}", "HEAD^{tree}", "HEAD"])
def test_a_history_with_a_part_that_is_gone_is_not_taken_for_no_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], gone: str
) -> None:
    """team-services-view#TC-12, a damaged store: the map's content, the folder list or the commit
    itself is not on this machine, as after a fetch in a partial clone. `not committed yet` would
    tell the member to commit a map that is in a commit."""
    made, first = team(tmp_path, capsys)
    assert made.view().changes == dict.fromkeys(SERVICES, first)
    name = git(made.project, "rev-parse", gone).strip()
    (made.project / ".git" / "objects" / name[:2] / name[2:]).unlink()
    seen = made.view()
    assert seen.changes == dict.fromkeys(SERVICES, "not known")
    assert any(line.startswith("last change not known: git ") for line in seen.lines)


def test_a_history_that_stops_early_gives_no_row_a_later_day(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-12, a damaged history: the commit before the last is not on this
    machine; then a shallow clone lost the file that says so. `git blame` gives the last commit
    for every row then, and ends well."""
    made, _ = team(tmp_path, capsys)
    made.fill("orders", Owner="Team Red")
    made.commit("2026-11-10")
    source, copy = made.project.as_uri(), tmp_path / "copy"
    git(tmp_path, "clone", "-q", "--depth", "1", source, copy.name)
    (copy / ".git" / "shallow").unlink()
    before = git(made.project, "rev-parse", "HEAD^").strip()
    (made.project / ".git" / "objects" / before[:2] / before[2:]).unlink()
    reason = f"git cat-file could not read the object {before}: git said missing"
    for damaged in (made, Team(capsys, copy, copy)):
        seen = damaged.view()
        assert seen.changes == dict.fromkeys(SERVICES, "not known")
        assert f"last change not known: {reason}" in seen.lines


@pytest.mark.parametrize("held", ["", "no commit\n"])
def test_a_branch_git_cannot_read_is_not_taken_for_a_new_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], held: str
) -> None:
    """team-services-view#TC-12, a damaged branch: its file is empty, as after a power cut, or holds
    something else."""
    made, _ = team(tmp_path, capsys)
    put(made.project / ".git", {"refs/heads/main": held})
    seen = made.view()
    assert seen.changes == dict.fromkeys(SERVICES, "not known")
    reason = "last change not known: git symbolic-ref: "
    assert any(line.startswith(reason) for line in seen.lines)


def test_a_reason_git_gives_names_no_absolute_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-services-view#TC-12, the reason's own words: a folder that git takes for another
    owner's, by git's own switch for its tests, and a fault in the machine's git settings, whose
    file git names with the member's home folder in front."""
    made, _ = team(tmp_path, capsys)
    began = "last change not known: git rev-parse: fatal: "
    with monkeypatch.context() as patched:
        patched.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
        assert f"{began}detected dubious ownership in repository at 'ws'" in (
            made.view().lines
        )
    (tmp_path / "gitconfig").write_text("[broken\n", encoding="utf-8")
    seen = made.view()
    assert f"{began}bad config line 1 in file gitconfig" in seen.lines
    assert seen.changes == dict.fromkeys(SERVICES, "not known")


@pytest.mark.parametrize(
    ("layout", "link", "target"),
    [
        ((), MAP, "real.md"),
        ((), ".ai", "real"),
        (("--in-agents-md",), RULES, "CLAUDE.md"),
    ],
)
def test_a_map_behind_a_link_has_no_day(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    layout: tuple[str, ...],
    link: str,
    target: str,
) -> None:
    """team-services-view#TC-12, the links: the map file, the folder above it, and `AGENTS.md` in the
    old layout. The link is committed, so there is nothing a lead could commit."""
    made, _ = team(tmp_path, capsys, "orders", layout=layout)
    linked = made.project / link
    linked.rename(linked.parent / target)
    put(made.project, {link: Link(target)})
    made.commit("2026-11-10")
    seen = made.view()
    values = "not known" if layout else AS_READ
    assert seen["orders"] == Row(
        "orders", "-", "not known", values, "not measured", "yes"
    )
    assert "last change not known: the map file is a link" in seen.lines


def test_a_list_of_commits_for_blame_to_skip_moves_no_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-13"""
    made, first = team(tmp_path, capsys)
    made.fill("orders", Owner="Team Red")
    owner = made.commit("2026-11-10")
    put(made.project, {"skip": git(made.project, "rev-parse", "HEAD")})
    git(made.project, "config", "blame.ignoreRevsFile", "skip")
    days = {"billing": first, "catalog": first, "orders": owner}
    assert made.view().changes == days
    (made.project / "skip").unlink()
    lost = made.view()
    assert lost.changes == dict.fromkeys(SERVICES, "not known")
    (reason,) = [
        line for line in lost.lines if line.startswith("last change not known")
    ]
    assert "git blame" in reason and "skip" in reason


# --- where the values came from -------------------------------------------------------------------


def test_the_values_are_counted_by_where_they_came_from(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-14: the map as the kit wrote it. team-services-view#TC-15: an owner, two
    interfaces and a test command typed over, beside a clone URL and a column of the team's, which
    are not counted. A command without its backticks is the same value. A damaged record says
    nothing about any value."""
    made, _ = team(tmp_path, capsys)
    assert {row.values for row in made.view().rows} == {AS_READ}
    text = made.map.read_text(encoding="utf-8")
    assert url("orders") in text
    made.map.write_text(
        re.sub(
            r"(?m)^\|(--)?.*", lambda m: m[0] + ("--|" if m[1] else " Slack |"), text
        ),
        encoding="utf-8",
    )
    made.fill(
        "orders",
        Owner="Team Red",
        Produces="orders-http@v1, order-paid@v1",
        Test_command="`make test`",
    )
    seen = made.view()
    assert seen["orders"].values == "2 read, 4 typed, 1 empty"
    assert seen["billing"].values == AS_READ
    made.fill("billing", Test_command="go test ./...")
    assert made.view()["billing"].values == AS_READ
    text = made.map.read_text(encoding="utf-8")
    made.map.write_text(text.replace("kit Language", "kitLanguage"), encoding="utf-8")
    assert {row.values for row in made.view().rows} == {"not known"}


# --- the table and its counts ---------------------------------------------------------------------


GUIDE = Path(__file__).parents[1] / "docs" / "working-as-a-team.md"
GUIDE_SECTION = "\n### Which services need me? (the lead)\n"


def fetched_on(repo: Path, day: str) -> None:
    """A fetch from `origin`, whose note then has the time of `day` at noon on this machine."""
    git(repo, "fetch", "-q", "origin")
    noon = datetime.fromisoformat(f"{day}T12:00:00").timestamp()
    os.utime(repo / ".git" / "FETCH_HEAD", (noon, noon))


def without_ids(lines: list[str]) -> list[str]:
    """`lines` with a mark for the commit after each day."""
    return [re.sub(r"(\d{4}-\d\d-\d\d) [0-9a-f]{8}", r"\1 (commit)", x) for x in lines]


def test_the_guides_sample_is_what_the_command_prints(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-17: six services. Nothing is wrong with billing; catalog changed on its
    shared branch; orders is on a branch of the member's own; payments is not cloned; for search no
    shared branch is known, and it has no owner; the row of shipping is not committed.
    team-services-view#TC-31: the text of the whole output stands in the team guide, and only there."""
    names = ("billing", "catalog", "orders", "payments", "search", "shipping")
    days = ("2026-06-25", "2026-12-08", "2026-12-08", "", "", "2026-12-07")
    hosts = {name: hosted(tmp_path, GO, name) for name in names}
    for host in hosts.values():
        cloned(host)
    folder = hosts["billing"].ws
    put(folder, {".gitignore": WORKSPACE_IGNORE, RULES: "# Team rules\n"})
    written(capsys, folder)
    made = Team(capsys, folder, folder)
    made.commit(WRITTEN)
    made.fill("billing", Owner="Team Blue", Consumes="orders-http@v1")
    made.commit("2026-11-05")
    made.fill("catalog", Owner="Team Red")
    made.commit("2026-11-12")
    made.fill("orders", Owner="Team Red", Produces="orders-http@v1, order-paid@v1")
    made.commit("2026-11-19")
    made.fill("payments", Owner="Team Blue")
    made.commit("2026-12-02")
    git(tmp_path, "clone", "-q", "--bare", str(folder), "team.git")
    git(folder, "remote", "add", "origin", (tmp_path / "team.git").as_uri())
    fetched_on(folder, "2026-12-08")
    git(folder, "remote", "set-head", "origin", "main")
    made.fill("shipping", Owner="Team Green")
    hosts["catalog"].push(MAKE)
    hosts["catalog"].fetch()
    hosts["orders"].feature(MAKE)
    hosts["payments"].clone.rename(tmp_path / "gone")
    git(hosts["search"].clone, "remote", "set-head", "origin", "--delete")
    for host, day in zip(hosts.values(), days, strict=True):
        if day:
            fetched_on(host.clone, day)
    made = Team(capsys, folder.rename(tmp_path / "shop"), tmp_path / "shop")
    section = GUIDE.read_text(encoding="utf-8").split(GUIDE_SECTION)[1]
    sample = section.split("```text\n")[1].split("\n```")[0]
    assert without_ids(made.view().lines) == without_ids(sample.split("\n"))


def test_a_service_with_two_rows_shows_both_and_counts_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-18"""
    made, _ = team(tmp_path, capsys)
    made.rewrite(lambda rows: [*rows, rows[-1]])
    seen = made.view()
    names = [row.service for row in seen.rows]
    assert names == ["billing", "catalog", "orders", "orders"]
    assert (seen.counts["services"], seen.counts["without an owner"]) == (3, 3)


def test_long_names_are_cut_so_that_a_line_fits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-19: 60 services with long names; a table of 120 characters, which is
    printed whole, and one of 121; two names that differ in the part that is cut alone."""
    made, _ = team(tmp_path, capsys, "orders")

    def of(owner: str, *names: str) -> View:
        """The view of a map with a row like the one of orders for each name."""
        made.rewrite(
            lambda rows: [
                rows[0]
                .replace(rows[0].split("|")[1], f" {name} ", 1)
                .replace(rows[0].split("|")[2], f" {owner} ", 1)
                for name in names
            ]
        )
        made.commit("2026-11-10")
        return made.view()

    def widest(seen: View) -> int:
        return max(len(line) for line in seen.lines)

    long = [f"example-company-customer-platform-{n:02}-service" for n in range(60)]
    seen = of("Customer Platform and Integrations Team!", *long)
    assert (len(seen.rows), widest(seen), CUT in seen.lines) == (60, 120, True)
    for name, row in zip(long, seen.rows, strict=True):
        head, tail = row.service.split("...")
        assert name.startswith(head) and name.endswith(tail)
        assert row.owner == "Customer Plat..."
    owner = "Customer Integration"
    room = 120 - widest(of(owner, "n" * 10))
    whole = of(owner, "n" * (10 + room))
    assert (widest(whole), CUT in whole.lines) == (120, False)
    cut = of(owner, "n" * (11 + room))
    assert (widest(cut), CUT in cut.lines) == (120, True)
    alike = [f"{'a' * 40}{middle}{'z' * 40}" for middle in ("one", "two")]
    assert [row.service for row in of(owner, *alike).rows] == alike


# --- which team, and how old ----------------------------------------------------------------------


def test_each_clone_has_the_day_of_its_last_fetch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-38: a clone fetched half a year ago, one that was never fetched since it
    was made, whose word has a line of its own until it is fetched, and one with no `origin`."""
    hosts = [hosted(tmp_path, GO, name) for name in SERVICES]
    for host in hosts:
        cloned(host)
    folder, (old, new, none) = hosts[0].ws, (host.clone for host in hosts)
    written(capsys, folder)
    fetched_on(old, "2026-06-25")
    git(none, "remote", "remove", "origin")
    seen = Team(capsys, folder, folder).view()
    assert [(row.freshness, row.cloned) for row in seen.rows] == [
        ("unchanged", "yes, 2026-06-25"),
        ("unchanged", "yes, not noted"),
        ("unchanged", "yes"),
    ]
    assert sum("git fetch origin" in line for line in seen.lines) == 1
    fetched_on(new, "2026-12-08")
    seen = Team(capsys, folder, folder).view()
    assert seen["catalog"].cloned == "yes, 2026-12-08"
    assert not any("git fetch origin" in line for line in seen.lines)


def test_the_first_line_names_the_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-37: the specs layout, from above and from the specs repository, and a
    monorepo; the parent layout is the guide's sample."""
    above, _ = beside_the_services(tmp_path / "specs", capsys, "orders")
    assert above.view().lines[0] == "team folder: ws"
    inside = Team(capsys, above.project, above.project)
    assert inside.view().lines[0] == "team folder: team-specs"
    one, _ = monorepo(tmp_path / "mono", capsys)
    assert one.view().lines[0] == "team folder: ws"


@dataclass(frozen=True)
class SharedMap:
    """A member's team project, whose origin a teammate pushes to from a clone of their own."""

    mine: Team
    theirs: Team

    def push(self, day: str) -> None:
        self.theirs.commit(day)
        git(self.theirs.project, "push", "-q", "origin", "main")

    def fetch(self, day: str = "2026-12-01") -> None:
        fetched_on(self.mine.project, day)

    @property
    def read(self) -> str:
        """The view's line on the file it read, which ends with the day of the last fetch."""
        (line,) = (x for x in self.mine.view().lines if x.startswith("read from "))
        return line

    @property
    def said(self) -> list[str]:
        """What the view says of the member's copy of the map, right below the file it read."""
        lines = self.mine.view().lines
        at = next(n for n, line in enumerate(lines) if line.startswith("read from "))
        return [line for line in lines[at + 1 : -3] if "your copy" in line]


def shared_map(
    root: Path, capsys: pytest.CaptureFixture[str], *layout: str
) -> SharedMap:
    mine, _ = team(root, capsys, layout=layout)
    host = root / "host.git"
    git(root, "clone", "-q", "--bare", str(mine.project), str(host))
    git(mine.project, "remote", "add", "origin", host.as_uri())
    git(mine.project, "fetch", "-q", "origin")
    git(mine.project, "remote", "set-head", "origin", "main")
    git(root, "clone", "-q", host.as_uri(), "theirs")
    theirs = root / "theirs"
    return SharedMap(mine, Team(capsys, theirs, theirs, mine.map_file))


BEHIND = "behind origin/main (last fetched: 2026-12-01)"


def test_a_copy_of_the_map_that_lacks_the_teams_change_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-39: the shared branch goes on with another file, with a change of spaces,
    with a row of the map and with its record alone; the member commits a row of their own before and
    after that, and edits one. The day of the last fetch is there at each step, and most of all when a
    newer map was not fetched; a clone never fetched since it was made has none."""
    both = shared_map(tmp_path, capsys)
    assert both.said == []
    new = both.theirs.view().lines
    assert any(line.endswith("holds it (last fetched: not noted)") for line in new)
    assert sum("git fetch origin" in line for line in new) == 1
    put(both.theirs.project, {"notes.md": "Notes\n"})
    both.theirs.rewrite(lambda rows: [row.replace(" | ", "   | ") for row in rows])
    both.push("2026-11-10")
    both.fetch()
    assert both.said == []  # behind, and not by a value of the map
    both.mine.fill("billing", Owner="Team Blue")
    assert both.said == []  # an edit
    both.mine.commit("2026-11-11")
    assert both.said == []  # ahead with it
    both.fetch("2026-06-25")
    both.theirs.fill("orders", Owner="Team Red")
    both.push("2026-11-12")
    assert both.said == []  # not fetched
    assert both.read.endswith("holds it (last fetched: 2026-06-25)")
    both.fetch()
    (line,) = both.said  # behind, and ahead
    assert BEHIND in line
    assert both.read.endswith("holds it (last fetched: 2026-12-01)")
    assert both.mine.view()["orders"].owner == "-"
    git(both.mine.project, "reset", "-q", "--hard", "HEAD~1")
    (line,) = both.said  # behind alone
    assert BEHIND in line
    both.mine.fill("orders", Owner="Team Red")
    assert both.said == [line]  # and with an edit
    git(both.mine.project, "checkout", "-q", "--", MAP)
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    assert both.said == []
    assert both.mine.view()["orders"].owner == "Team Red"
    held = both.theirs.map.read_text(encoding="utf-8")
    record = re.sub(r"sha256:[0-9a-f]{4}", "sha256:0000", held, count=1)
    assert record != held
    both.theirs.map.write_text(record, encoding="utf-8", newline="\n")
    both.push("2026-11-13")
    both.fetch()
    assert both.said == [line]  # behind by what a write read, with the same rows


def test_a_map_in_another_file_on_the_shared_branch_is_compared_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-39, a map that stands in `AGENTS.md`: another text there changes, then a
    row; then a teammate moves the map to its own file. A pull brings each."""
    both = shared_map(tmp_path, capsys, "--in-agents-md")
    rules = both.theirs.map
    rules.write_text(f"{rules.read_text(encoding='utf-8')}\nMore.\n", encoding="utf-8")
    both.push("2026-11-10")
    both.fetch()
    assert both.said == []
    both.theirs.fill("orders", Owner="Team Red")
    both.push("2026-11-11")
    both.fetch()
    (line,) = both.said
    assert BEHIND in line
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    assert both.said == []
    written(capsys, both.mine.folder)
    moved = {name: (both.mine.project / name).read_bytes() for name in (MAP, RULES)}
    git(both.mine.project, "checkout", "-q", "--", RULES)
    (both.mine.project / MAP).unlink()
    put(both.theirs.project, moved)
    both.push("2026-11-12")
    both.fetch()
    (line,) = both.said
    assert BEHIND in line
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    assert both.said == []


def test_a_copy_that_cannot_be_compared_is_not_called_current(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-40: no default branch is known, then no commit is shared, which hides no
    damage of the team's map, nor the way out where the member's copies are damaged too; with no
    `origin`, and in a folder that is no repository, there is nothing to be behind of."""
    both = shared_map(tmp_path, capsys)
    git(both.mine.project, "remote", "set-head", "origin", "--delete")
    (line,) = both.said
    assert "not known" in line and "git remote set-head origin --auto" in line
    assert both.read.endswith("holds it")
    git(both.mine.project, "remote", "set-head", "origin", "main")
    both.theirs.fill("orders", Owner="Team Red")
    git(both.theirs.project, "checkout", "-q", "--orphan", "again")
    both.theirs.commit("2026-11-12")
    git(both.theirs.project, "push", "-q", "--force", "origin", "again:main")
    both.fetch()
    (line,) = both.said
    assert "not known" in line and "origin/main" in line and "git " not in line
    assert both.read.endswith("holds it (last fetched: 2026-12-01)")
    damaged = conflicted(both.theirs.map.read_text(encoding="utf-8"))
    both.theirs.map.write_text(damaged, encoding="utf-8", newline="\n")
    both.theirs.commit("2026-11-13")
    git(both.theirs.project, "push", "-q", "origin", "again:main")
    both.fetch()
    (line,) = both.said
    assert (
        "as origin/main (last fetched: 2026-12-01) holds it (.ai/team-map.md:" in line
    )
    whole = both.mine.map.read_text(encoding="utf-8")
    both.mine.map.write_text(without_the_end(whole), encoding="utf-8", newline="\n")
    both.mine.commit("2026-11-14")
    (line,) = both.said
    assert "as origin/main (last fetched: 2026-12-01) holds it" in line
    assert (
        "(`git log -p -- .ai/team-map.md`, run in the top folder of this checkout"
        in line
    )
    git(both.mine.project, "remote", "remove", "origin")
    assert both.said == [] and both.read.endswith("holds it")
    (both.mine.project / ".git").rename(tmp_path / "history")
    assert both.said == [] and both.read.endswith("holds it")


def conflicted(held: str) -> str:
    """The map's text with conflict marks round the row of orders, as a commit of them holds it."""
    (row,) = (line for line in held.split("\n") if line.startswith("| orders"))
    return held.replace(row, f"<<<<<<< HEAD\n{row}\n=======\n{row}\n>>>>>>> x")


def test_conflict_marks_on_the_shared_branch_call_for_no_command_on_a_whole_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-43: a teammate pushed conflict marks. The recovery for a conflict in
    the file on the disk would put them over the member's whole copy and drop an edit, so neither the
    view nor the lookup prints it. Then the member's own last commit holds them too, mended on the
    disk: the member can repair both; and once a teammate has, the member's file is still to commit."""
    both = shared_map(tmp_path, capsys)
    whole = both.theirs.map.read_text(encoding="utf-8")
    both.theirs.map.write_text(conflicted(whole), encoding="utf-8", newline="\n")
    both.push("2026-11-12")
    both.fetch()
    both.mine.fill("billing", Owner="Team Blue")
    (line,) = both.said
    assert (
        "not known" in line
        and "as origin/main (last fetched: 2026-12-01) holds it (.ai/team-map.md:"
        in line
    )
    assert "a git merge conflict, lines " in line and "git checkout" not in line
    assert (
        "the file on your disk is whole, and a pull would put that copy over it" in line
    )
    _, second = both.mine.printed("--service", "payments", code=1)
    assert second == line
    git(both.mine.project, "commit", "-qam", "own")
    git(both.mine.project, "merge", "-q", "-X", "theirs", "origin/main")
    both.mine.map.write_text(whole, encoding="utf-8", newline="\n")
    (line,) = both.said
    assert (
        "as origin/main (last fetched: 2026-12-01) holds it" in line
        and "commit it and share it" in line
    )
    assert "a pull would" not in line
    both.theirs.map.write_text(whole, encoding="utf-8", newline="\n")
    both.push("2026-11-13")
    both.fetch()
    (line,) = both.said
    assert "as your last commit holds it" in line and "git checkout" not in line
    assert "the file on your disk is whole: commit it" in line


def test_a_copy_that_holds_the_teams_rows_and_more_is_not_behind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-44: the member's branch is merged as one new commit, and the member
    commits one more row of their own. A row the team then changes, or takes out, is lacking."""
    both = shared_map(tmp_path, capsys)
    both.mine.fill("billing", Owner="Team Blue")
    both.mine.commit("2026-11-11")
    both.theirs.fill("billing", Owner="Team Blue")
    both.push("2026-11-12")
    both.fetch()
    both.mine.fill("orders", Owner="Team Red")
    both.mine.commit("2026-11-13")
    assert both.said == []
    both.theirs.fill("catalog", Owner="Team Green")
    both.push("2026-11-14")
    both.fetch()
    (line,) = both.said
    assert BEHIND in line
    both.mine.fill("catalog", Owner="Team Green")
    both.mine.commit("2026-11-15")
    assert both.said == []
    both.theirs.rewrite(lambda rows: [row for row in rows if "orders" not in row])
    both.push("2026-11-16")
    both.fetch()
    (line,) = both.said
    assert BEHIND in line


def test_a_map_that_the_shared_branch_no_longer_holds_is_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-45: a teammate emptied the map, took its markers out, then the file: a
    pull would take the member's out too, so the line does not ask for one. A map the member then
    makes anew, and has not pushed, is behind nothing. Then a teammate puts a link there, whose rows
    are not read."""
    both = shared_map(tmp_path, capsys)
    held = both.mine.map.read_bytes()
    unmarked = re.sub(rb"(?m)^<!-- lemmi-ai-kit:.*\n", b"", held)
    assert unmarked != held
    for gone in ("", unmarked, None):
        put(both.theirs.project, {MAP: gone})
        both.push("2026-11-10")
        both.fetch()
        (line,) = both.said
        assert line.startswith("origin/main holds no team map any more")
        assert "2026-12-01" in line and "ask your team before you pull" in line
        assert BEHIND not in line
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    put(both.mine.project, {MAP: held})
    assert both.said == []
    both.mine.commit("2026-11-11")
    assert both.said == []
    put(both.theirs.project, {MAP: Link("elsewhere.md")})
    both.push("2026-11-12")
    both.fetch()
    (line,) = both.said
    assert "not known: the map file is a link on origin/main" in line


@pytest.mark.parametrize("kind", ["a link", "a submodule"])
def test_a_map_folder_that_git_holds_as_one_entry_is_not_compared_and_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """No commit of the team project holds the map under its own path, so nothing can be compared:
    silence would read as a copy that is up to date."""
    made, _ = team(tmp_path, capsys)
    kept = made.folder / ".ai"
    if kind == "a link":
        kept.rename(made.folder / "shared")
        with (made.folder / ".gitignore").open("a", encoding="utf-8") as ignored:
            ignored.write("!/shared/\n")
        put(made.folder, {".ai": Link("shared")})
    else:
        host = repository(tmp_path / "kit")
        put(host, {path.name: path.read_bytes() for path in kept.iterdir()})
        git(host, "add", "-A")
        git(host, *IDENTITY, "commit", "-q", "-m", "map")
        git(made.folder, "rm", "-q", "-r", ".ai")
        shutil.rmtree(kept, ignore_errors=True)
        allowed = ("-c", "protocol.file.allow=always")
        git(made.folder, *allowed, "submodule", "--quiet", "add", str(host), ".ai")
    made.commit("2026-11-10")
    git(tmp_path, "clone", "-q", "--bare", str(made.folder), "host.git")
    git(made.folder, "remote", "add", "origin", (tmp_path / "host.git").as_uri())
    fetched_on(made.folder, "2026-12-01")
    git(made.folder, "remote", "set-head", "origin", "main")
    (line,) = SharedMap(made, made).said
    words = {"a link": "is a link", "a submodule": "lies in a submodule"}[kind]
    assert line.endswith(f"is not known: the map file {words} on origin/main")


def recorded(held: str, service: str, change: Callable[[str], str]) -> str:
    """The map's text with the record of `service` for its `AGENTS.md` as `change` gives it back."""
    before, found, after = held.partition(f"service {service}\n")
    assert found
    line = next(one for one in after.split("\n") if one.startswith(f"file {RULES} "))
    return before + found + after.replace(f"{line}\n", change(f"{line}\n"), 1)


def other_digest(line: str) -> str:
    return re.sub(r"sha256:[0-9a-f]+", f"sha256:{'0' * 16}", line)


def test_a_change_of_the_record_counts_for_the_service_it_stands_under(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two services hold the same `AGENTS.md`, and both get the same edit: a teammate accepts it for
    billing, the member for orders. Then a teammate's write only drops a file from the record, which
    the member has as it was, and then with an edit of their own. Then one of two equal rows goes."""
    both = shared_map(tmp_path, capsys)
    held = both.mine.map.read_text(encoding="utf-8")
    billing, orders = (
        recorded(held, name, other_digest) for name in ("billing", "orders")
    )
    both.theirs.map.write_text(billing, encoding="utf-8", newline="\n")
    both.push("2026-11-10")
    both.mine.map.write_text(orders, encoding="utf-8", newline="\n")
    both.mine.commit("2026-11-10")
    both.fetch()
    (line,) = both.said
    assert BEHIND in line
    accepted = recorded(orders, "billing", other_digest)
    both.mine.map.write_text(accepted, encoding="utf-8", newline="\n")
    both.mine.commit("2026-11-11")
    assert both.said == []
    dropped = recorded(billing, "catalog", lambda _: "")
    both.theirs.map.write_text(dropped, encoding="utf-8", newline="\n")
    both.push("2026-11-12")
    both.fetch()
    assert both.said == [line]
    edited = recorded(accepted, "catalog", lambda x: other_digest(x).replace("0", "1"))
    both.mine.map.write_text(edited, encoding="utf-8", newline="\n")
    both.mine.commit("2026-11-12")
    assert both.said == [line]
    git(both.mine.project, "reset", "-q", "--hard", "origin/main")
    both.theirs.rewrite(lambda rows: [*rows, rows[-1]])
    both.push("2026-11-13")
    both.fetch()
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    assert both.said == []
    both.theirs.rewrite(lambda rows: rows[:-1])
    both.push("2026-11-14")
    both.fetch()
    assert both.said == [line]


def without_the_end(held: str) -> str:
    """The map's text without the last marker, the one that ends its record."""
    lines = held.split("\n")
    last = max(
        n for n, line in enumerate(lines) if line.startswith("<!-- lemmi-ai-kit:end")
    )
    return "\n".join([*lines[:last], *lines[last + 1 :]])


def marks_without(at: int) -> Callable[[str], str]:
    """Conflict marks round the row of orders, resolved by half: one of the three is taken out."""

    def damaged(held: str) -> str:
        marks = ("<<<<<<< ", "=======", ">>>>>>> ")
        lines = conflicted(held).split("\n")
        return "\n".join(line for line in lines if not line.startswith(marks[at]))

    return damaged


def without_digest(line: str) -> str:
    return re.sub(r" sha256:[0-9a-f]+", "", line)


DAMAGES: dict[str, tuple[Callable[[str], str], str]] = {
    "no opening mark": (marks_without(0), "a row after the end of the table"),
    "no middle mark": (marks_without(1), "a git merge conflict, lines "),
    "no closing mark": (marks_without(2), "a row after the end of the table"),
    "no table": (lambda held: re.sub(r"(?m)^\|.*\n", "", held), "no table under"),
    "no row": (
        lambda held: re.sub(r"(?m)^\| (billing|catalog|orders) .*\n", "", held),
        "has no rows",
    ),
    "two maps": (lambda held: held + held, "a second team-map block"),
    "a record with no end": (without_the_end, "with no end marker"),
    "a record of another kit": (
        lambda held: recorded(held, "billing", lambda line: f"{line}sum 1\n"),
        "an unknown record or column",
    ),
    "a record with no digest": (
        lambda held: recorded(held, "billing", without_digest),
        "a read file with no digest",
    ),
    "another encoding": (lambda held: f"{held}\0", "is not UTF-8 text"),
}


@pytest.mark.parametrize("name", DAMAGES)
def test_a_shared_map_that_the_kit_cannot_read_calls_for_no_pull(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """A pull would put the damage over the member's whole copy. The line names the file, the line and
    the cause; once a teammate has repaired the map, the copy is behind as any other."""
    change, cause = DAMAGES[name]
    both = shared_map(tmp_path, capsys)
    whole = both.theirs.map.read_text(encoding="utf-8")
    both.theirs.map.write_text(change(whole), encoding="utf-8", newline="\n")
    both.push("2026-11-12")
    both.fetch()
    (line,) = both.said
    assert (
        "as origin/main (last fetched: 2026-12-01) holds it (.ai/team-map.md:" in line
        and cause in line
    )
    assert (
        "the file on your disk is whole, and a pull would put that copy over it" in line
    )
    assert BEHIND not in line
    both.theirs.map.write_text(whole, encoding="utf-8", newline="\n")
    both.theirs.fill("orders", Owner="Team Red")
    both.push("2026-11-13")
    both.fetch()
    (line,) = both.said
    assert BEHIND in line


def test_a_damaged_pointer_on_the_shared_branch_calls_for_no_pull(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The map file is whole there; `AGENTS.md` beside it, which every reader opens too, is not."""
    both = shared_map(tmp_path, capsys)
    rules = both.theirs.project / RULES
    held = rules.read_text(encoding="utf-8")
    assert "lemmi-ai-kit:end team-map" in held
    rules.write_text(
        re.sub(r"(?m)^<!-- lemmi-ai-kit:end team-map.*\n", "", held),
        encoding="utf-8",
        newline="\n",
    )
    both.push("2026-11-12")
    both.fetch()
    (line,) = both.said
    assert "as origin/main (last fetched: 2026-12-01) holds it (AGENTS.md:" in line
    assert "a pull would put that copy over it: wait until" in line
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    both.mine.printed("--view", code=2)


def test_a_damaged_record_on_the_disk_is_not_called_whole(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The member's file, their last commit and the shared branch lack the same marker. Then a
    teammate has repaired the map, and a pull is all that the member needs."""
    both = shared_map(tmp_path, capsys)
    whole = both.mine.map.read_text(encoding="utf-8")
    both.theirs.map.write_text(without_the_end(whole), encoding="utf-8", newline="\n")
    both.push("2026-11-12")
    both.fetch()
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    (line,) = both.said
    assert "is whole" not in line and "a pull would" not in line
    assert (
        "as origin/main (last fetched: 2026-12-01) holds it (.ai/team-map.md:" in line
    )
    assert "nor is the record in the file on your disk whole (.ai/team-map.md:" in line
    assert "write the map again" in line
    both.theirs.map.write_text(whole, encoding="utf-8", newline="\n")
    both.push("2026-11-13")
    both.fetch()
    (line,) = both.said
    assert "as your last commit holds it" in line and "is whole" not in line
    assert "origin/main (last fetched: 2026-12-01) holds a whole one: pull" in line
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    assert both.said == []


def test_a_record_on_the_disk_that_no_service_can_be_read_from_is_not_called_whole(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each line of it is one of the record's, but a file that is read has no digest there."""
    both = shared_map(tmp_path, capsys)
    whole = both.mine.map.read_text(encoding="utf-8")
    both.theirs.map.write_text(conflicted(whole), encoding="utf-8", newline="\n")
    both.push("2026-11-12")
    both.fetch()
    damaged = recorded(whole, "billing", without_digest)
    both.mine.map.write_text(damaged, encoding="utf-8", newline="\n")
    (line,) = both.said
    assert "nor is the record in the file on your disk whole (.ai/team-map.md:" in line
    assert "file on your disk is whole" not in line and "a pull would" not in line


@pytest.mark.parametrize("name", ["a record with no end", "a record with no digest"])
def test_a_repair_that_the_last_commit_holds_is_to_be_shared_and_not_waited_for(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """The member has mended the map that a teammate damaged and has committed it. A pull keeps that
    repair, also after a teammate has pushed another file and another row, so the damage that the
    team waits to see mended is mended in the member's own commit."""
    change, _ = DAMAGES[name]
    both = shared_map(tmp_path, capsys)
    whole = both.mine.map.read_text(encoding="utf-8")
    both.theirs.map.write_text(change(whole), encoding="utf-8", newline="\n")
    both.push("2026-11-12")
    both.fetch()
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    both.mine.map.write_text(whole, encoding="utf-8", newline="\n")
    (line,) = both.said
    assert "commit it and share it" in line
    both.mine.commit("2026-11-13")
    for more in ("nothing", "a file", "a row"):
        if more == "a file":
            put(both.theirs.project, {"notes.md": "Notes\n"})
        elif more == "a row":
            # Above the record, so the damage in it stands at another line.
            both.theirs.rewrite(lambda rows: [*rows, rows[-1]])
        if more != "nothing":
            both.push("2026-11-14")
            both.fetch()
        (line,) = both.said
        assert (
            "as origin/main (last fetched: 2026-12-01) holds it (.ai/team-map.md:"
            in line
        ), more
        assert "is whole, and so is your last commit: share that commit" in line, more
        assert "wait" not in line and "a pull would" not in line, more
    git(both.mine.project, *IDENTITY, "merge", "-q", "origin/main")
    assert both.said == [line]
    git(both.mine.project, "push", "-q", "origin", "HEAD:main")
    both.fetch()
    assert both.said == []


def test_new_damage_after_a_repair_that_both_sides_hold_is_to_be_waited_for(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team took the member's repair over as one new commit, so the last commit in both histories
    is damaged still; then a teammate pushed conflict marks. A merge would bring those."""
    both = shared_map(tmp_path, capsys)
    whole = both.mine.map.read_text(encoding="utf-8")
    both.theirs.map.write_text(without_the_end(whole), encoding="utf-8", newline="\n")
    both.push("2026-11-12")
    both.fetch()
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    both.mine.map.write_text(whole, encoding="utf-8", newline="\n")
    both.mine.commit("2026-11-13")
    for held in (whole, conflicted(whole)):
        both.theirs.map.write_text(held, encoding="utf-8", newline="\n")
        both.push("2026-11-14")
    both.fetch()
    (line,) = both.said
    assert "a git merge conflict, lines " in line and "share that commit" not in line
    assert "a pull would put that copy over it: wait until" in line
    git(both.mine.project, *IDENTITY, "merge", "-q", "origin/main")
    both.mine.printed("--view", code=2)


def test_damage_that_was_merged_as_one_new_commit_is_repaired_by_no_commit_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The member's own branch damaged the map and reached the shared branch as one new commit, so the
    last commit in both histories is whole, and a merge brings the damage back over a repair that is
    only committed. Each line is followed, and the last one leaves the team a whole map."""
    both = shared_map(tmp_path, capsys)
    whole = both.mine.map.read_text(encoding="utf-8")
    damaged = without_the_end(whole)
    both.mine.map.write_text(damaged, encoding="utf-8", newline="\n")
    both.mine.commit("2026-11-12")
    both.theirs.map.write_text(damaged, encoding="utf-8", newline="\n")
    both.push("2026-11-13")
    both.fetch()
    both.mine.map.write_text(whole, encoding="utf-8", newline="\n")
    (line,) = both.said
    assert "the file on your disk is whole: commit it, then look again" in line
    assert "share" not in line
    both.mine.commit("2026-11-14")
    (line,) = both.said
    assert "a pull would put that copy over it: wait until" in line
    assert "or merge it, repair the file by hand and share that" in line
    git(both.mine.project, *IDENTITY, "merge", "-q", "origin/main")
    (line,) = both.said
    assert "nor is the record in the file on your disk whole" in line
    both.mine.map.write_text(whole, encoding="utf-8", newline="\n")
    (line,) = both.said
    assert "the file on your disk is whole: commit it and share it" in line
    both.mine.commit("2026-11-15")
    git(both.mine.project, "push", "-q", "origin", "HEAD:main")
    both.fetch()
    assert both.said == []


def test_damage_that_only_the_last_commit_holds_is_not_repaired_by_a_pull(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The member committed a record with no end, which no other commit holds. A merge keeps it, so
    the line asks for a repair and for no pull; the way it names last settles it too."""
    both = shared_map(tmp_path, capsys)
    whole = both.mine.map.read_text(encoding="utf-8")
    both.mine.map.write_text(without_the_end(whole), encoding="utf-8", newline="\n")
    both.mine.commit("2026-11-12")
    (line,) = both.said
    assert "as your last commit holds it (.ai/team-map.md:" in line
    assert "repair it by hand" in line and "pull" not in line
    both.theirs.fill("billing", Owner="Team Red")
    both.push("2026-11-13")
    both.fetch()
    assert both.said == [line]
    git(both.mine.project, *IDENTITY, "merge", "-q", "origin/main")
    (line,) = both.said
    assert "repair it by hand" in line and "pull" not in line
    begun = "<!-- lemmi-ai-kit:begin workspace-provenance"
    held, found, _ = both.mine.map.read_text(encoding="utf-8").partition(begun)
    assert found
    both.mine.map.write_text(held, encoding="utf-8", newline="\n")
    where = ("--workspace", str(both.mine.folder))
    assert main(["service-index", *where, "--write"]) == 0
    capsys.readouterr()
    both.mine.commit("2026-11-14")
    assert both.said == []


RECORD_BEGINS = "<!-- lemmi-ai-kit:begin workspace-provenance"
RECORD_ENDS = "<!-- lemmi-ai-kit:end workspace-provenance -->"


def mended(both: SharedMap, line: str) -> str:
    """The member's map with its record put back by hand, as the first way in `line` shows it: the
    command it prints is run in the team project's top folder, and only the lines of the record are
    taken from its output, a file or the changes of one, the newest first."""
    held = both.mine.map.read_text(encoding="utf-8")
    first, found, _ = line.partition("delete")
    assert found, line
    (command,) = re.findall(r"`git ([^`]+)`", first)
    shown = git(both.mine.project, "--no-pager", *command.split())
    if command.startswith("log"):
        change = shown[shown.index("diff --git") :].split("\ncommit ")[0]
        lines = change[change.index("\n@@") :].split("\n")[2:]
        shown = "\n".join(one[1:] for one in lines if not one.startswith("+"))
        assert RECORD_ENDS in shown
        return f"{held.rstrip()}\n{RECORD_ENDS}\n"
    assert "take only its provenance block" in first
    record = shown[shown.index(RECORD_BEGINS) : shown.index(RECORD_ENDS)] + RECORD_ENDS
    return f"{held[: held.index(RECORD_BEGINS)]}{record}\n"


@pytest.mark.parametrize("damaged", ["my commit", "my file", "every copy"])
def test_the_first_way_out_of_a_damaged_record_loses_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], damaged: str
) -> None:
    """catalog is not cloned here, and orders changed its test command after the map was written. The
    record has lost its end marker in my last commit; or in my file and in the shared copy; or in all
    of them. Each line is followed, a shared copy that is damaged is merged, and then a teammate who has
    the three services reads what they read before: no record is gone, and orders is still `changed`.
    The way named last is followed too, and costs what the line says."""
    folder, project = local_team(tmp_path, capsys, "parent")
    git(tmp_path, "clone", "-q", "--bare", str(project), "host.git")
    git(project, "remote", "add", "origin", (tmp_path / "host.git").as_uri())
    fetched_on(project, "2026-12-01")
    git(project, "remote", "set-head", "origin", "main")
    git(tmp_path, "clone", "-q", (tmp_path / "host.git").as_uri(), "theirs")
    theirs = tmp_path / "theirs"
    for name in SERVICES:
        put(repository(theirs / name), GO)
    put(theirs / "orders", MAKE)
    both = SharedMap(Team(capsys, folder, project), Team(capsys, theirs, theirs))
    whole = both.mine.map.read_text(encoding="utf-8")
    before = {row.service: row[3:5] for row in both.theirs.view().rows}
    assert before == {
        "billing": (AS_READ, "unchanged"),
        "catalog": (AS_READ, "unchanged"),
        "orders": (AS_READ, "changed"),
    }
    if damaged != "my commit":
        both.theirs.map.write_text(
            without_the_end(whole), encoding="utf-8", newline="\n"
        )
        both.push("2026-11-12")
        both.fetch()
    if damaged == "every copy":
        git(project, "merge", "-q", "--ff-only", "origin/main")
    else:
        both.mine.map.write_text(without_the_end(whole), encoding="utf-8", newline="\n")
    if damaged == "my commit":
        both.mine.commit("2026-11-13")
    (line,) = both.said
    both.mine.map.write_text(mended(both, line), encoding="utf-8", newline="\n")
    assert both.mine.map.read_text(encoding="utf-8") == whole
    copy = {
        "my commit": "the last commit you both hold",
        "my file": "your last commit",
        "every copy": "what it held before",
    }[damaged]
    assert copy in line.partition("nor is the record")[2]
    assert "a service not cloned here then loses its record" in line
    assert "an old value counts as typed" in line
    (line,) = both.said
    if damaged == "my file":
        assert "or merge it, repair the file by hand and share that" in line
        git(project, *IDENTITY, "merge", "-q", "origin/main")
        (line,) = both.said
        both.mine.map.write_text(mended(both, line), encoding="utf-8", newline="\n")
        (line,) = both.said
    assert "the file on your disk is whole: commit it" in line
    both.mine.commit("2026-11-14")
    git(project, "push", "-q", "origin", "HEAD:main")
    both.fetch()
    assert both.said == []
    git(theirs, "pull", "-q")
    assert {row.service: row[3:5] for row in both.theirs.view().rows} == before
    kept = whole[: whole.index(RECORD_BEGINS)]
    both.mine.map.write_text(kept, encoding="utf-8", newline="\n")
    assert main(["service-index", "--workspace", str(folder), "--write"]) == 0
    capsys.readouterr()
    both.mine.commit("2026-11-15")
    git(project, "push", "-q", "origin", "HEAD:main")
    git(theirs, "pull", "-q")
    lost = {row.service: row[3:5] for row in both.theirs.view().rows}
    assert lost["catalog"] == ("0 read, 3 typed, 3 empty", "not measured")
    assert lost["orders"] == ("2 read, 1 typed, 3 empty", "unchanged")


@pytest.mark.parametrize("damaged", ["my commit", "my file", "every copy"])
def test_a_value_typed_since_the_last_commit_outlives_the_repair_of_the_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], damaged: str
) -> None:
    """The record has lost its end marker as in the test above, and I typed an owner after my last
    commit. The copy that the line's command prints has the older table, so the line asks for its
    provenance block alone: the owner stays, the record is whole again, and the next look says so. The
    command for the history takes the map's path from the top folder; in the map's own folder it prints
    nothing."""
    both = shared_map(tmp_path, capsys)
    project, held = both.mine.project, both.mine.map
    whole = held.read_text(encoding="utf-8")
    if damaged != "my commit":
        both.theirs.map.write_text(
            without_the_end(whole), encoding="utf-8", newline="\n"
        )
        both.push("2026-11-12")
        both.fetch()
    if damaged == "every copy":
        git(project, "merge", "-q", "--ff-only", "origin/main")
    else:
        held.write_text(without_the_end(whole), encoding="utf-8", newline="\n")
    if damaged == "my commit":
        both.mine.commit("2026-11-13")
    both.mine.fill("orders", Owner="Team Blue")
    (line,) = both.said
    if damaged == "every copy":
        command = "log", "-p", "--", ".ai/team-map.md"
        assert f"`git {' '.join(command)}`, run in the top folder" in line
        assert git(held.parent, *command) == ""
    else:
        assert "because its table can be older than yours" in line
    held.write_text(mended(both, line), encoding="utf-8", newline="\n")
    now = held.read_text(encoding="utf-8")
    assert "Team Blue" in now and "Team Blue" not in whole
    assert now[now.index(RECORD_BEGINS) :] == whole[whole.index(RECORD_BEGINS) :]
    (line,) = both.said
    assert "the file on your disk is whole" in line


def test_a_damaged_map_in_the_last_common_commit_is_no_ones_to_repair(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both sides repaired the map on their own and went on, so what the team changed since cannot be
    told; a merge of the shared branch settles it."""
    both = shared_map(tmp_path, capsys)
    whole = both.mine.map.read_text(encoding="utf-8")
    both.theirs.map.write_text(without_the_end(whole), encoding="utf-8", newline="\n")
    both.push("2026-11-12")
    both.fetch()
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    for side, owner in ((both.mine, "Team Blue"), (both.theirs, "Team Red")):
        side.map.write_text(whole, encoding="utf-8", newline="\n")
        side.fill("billing", Owner=owner)
    both.mine.commit("2026-11-13")
    both.push("2026-11-13")
    both.fetch()
    (line,) = both.said
    assert "as the last commit you both hold has it (.ai/team-map.md:" in line
    assert "pull, or merge origin/main into your branch" in line
    assert "repair" not in line and "whole" not in line
    git(both.mine.project, "merge", "-q", "-X", "ours", "origin/main")
    assert both.said == []


def shared_services(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], specs: bool = False
) -> tuple[SharedMap, dict[str, Service]]:
    """A member's team project with a shared branch, and its two services with one each."""
    hosts = {name: hosted(tmp_path, GO, name) for name in ("billing", "orders")}
    for host in hosts.values():
        cloned(host)
        host.fetch()
    folder = hosts["billing"].ws
    if specs:
        shutil.rmtree(folder / ".git")
        project = repository(folder / "team-specs")
        put(project, {RULES: "# Team rules\n", ".specs/README.md": "Specs\n"})
    else:
        project = folder
        put(folder, {".gitignore": WORKSPACE_IGNORE, RULES: "# Team rules\n"})
    where = ("--workspace", str(folder), "--tracked-location", str(project))
    assert main(["service-index", *where, "--write"]) == 0
    capsys.readouterr()
    mine = Team(capsys, folder, project)
    mine.commit(WRITTEN)
    git(tmp_path, "clone", "-q", "--bare", str(project), "team.git")
    git(project, "remote", "add", "origin", (tmp_path / "team.git").as_uri())
    fetched_on(project, "2026-12-01")
    git(project, "remote", "set-head", "origin", "main")
    git(tmp_path, "clone", "-q", (tmp_path / "team.git").as_uri(), "theirs")
    theirs = tmp_path / "theirs"
    return SharedMap(mine, Team(capsys, theirs, theirs)), hosts


@pytest.mark.parametrize("specs", [False, True], ids=["parent", "specs"])
def test_a_lookup_that_asks_for_a_pull_says_when_a_pull_would_bring_a_damaged_map(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], specs: bool
) -> None:
    """billing changed on its shared branch, so its line asks for a pull of the team project, and so
    does the note of `spec-check`: with a damaged map there, and with none there any more, a line says
    not to. No line for a service that asks for no pull, and none once the shared map reads."""
    both, hosts = shared_services(tmp_path, capsys, specs)
    mine, folder = both.mine, both.mine.folder
    whole = both.theirs.map.read_text(encoding="utf-8")

    def scanned(code: int) -> list[str]:
        assert main(["spec-check", "--workspace", str(folder)]) == code
        return capsys.readouterr().out.splitlines()

    calm = scanned(0), mine.printed()
    for held in (conflicted(whole), whole):
        both.theirs.map.write_text(held, encoding="utf-8", newline="\n")
        both.push("2026-11-11")
        both.fetch()
        assert (scanned(0), mine.printed()) == calm
    hosts["billing"].push(MAKE)
    hosts["billing"].fetch()
    before = {name: mine.printed("--service", name) for name in hosts}
    assert "pull the team project" in "\n".join(before["billing"])
    scan = scanned(0)
    for damaged, words in (
        (conflicted(whole), "a pull would put that copy"),
        ("", "before you pull"),
    ):
        both.theirs.map.write_text(damaged, encoding="utf-8", newline="\n")
        both.push("2026-11-12")
        both.fetch()
        (line,) = (one for one in mine.view().lines if words in one)
        assert set(mine.printed("--service", "billing")) - set(before["billing"]) == {
            line
        }
        assert line in mine.printed()
        assert mine.printed("--service", "orders") == before["orders"]
        (note,) = set(scanned(0)) - set(scan)
        assert note.endswith(f": note: {line}")
    both.theirs.map.write_text(whole, encoding="utf-8", newline="\n")
    both.theirs.fill("billing", Owner="Team Red")
    both.push("2026-11-13")
    both.fetch()
    assert mine.printed("--service", "billing") == before["billing"]
    assert scanned(0) == scan


@pytest.mark.parametrize(
    "there",
    ["a submodule", "a link", "not read here", "no default branch", "a damaged store"],
)
def test_a_lookup_that_asks_for_a_pull_says_when_the_shared_map_was_not_looked_at(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], there: str
) -> None:
    """The view says why the shared copy of the map is not known: it lies in a submodule, is a link,
    has a content that a partial clone lacks, no default branch is known, or git cannot read the
    member's last commit. The lookup of billing, whose line asks for a pull of the team project, and
    `spec-check` say the same, because that pull can take the map away. The control is orders, which
    asks for no pull, and a shared copy that is only newer."""
    both, hosts = shared_services(tmp_path, capsys)
    mine, theirs = both.mine, both.theirs
    hosts["billing"].push(MAKE)
    hosts["billing"].fetch()
    theirs.fill("orders", Owner="Team Red")
    both.push("2026-11-10")
    both.fetch()
    _, before = scan_of(capsys, mine.folder)
    asked = {name: mine.printed("--service", name) for name in hosts}
    assert "pull the team project" in "\n".join(asked["billing"])
    assert not any("your copy" in line for line in asked["billing"] + before)
    if there == "no default branch":
        git(mine.project, "remote", "set-head", "origin", "--delete")
    elif there == "a damaged store":
        gone = git(mine.project, "rev-parse", "HEAD^{tree}").strip()
        (mine.project / ".git" / "objects" / gone[:2] / gone[2:]).unlink()
    else:
        text = theirs.map.read_bytes()
        shutil.rmtree(theirs.project / ".ai")
        if there == "a submodule":
            host = repository(tmp_path / "kit")
            put(host, {"team-map.md": text})
            git(host, "add", "-A")
            git(host, *IDENTITY, "commit", "-q", "-m", "map")
            git(theirs.project, "rm", "-q", "-r", "--cached", ".ai")
            allowed = ("-c", "protocol.file.allow=always")
            added = ("submodule", "--quiet", "add", "-f", host.as_uri(), ".ai")
            git(theirs.project, *allowed, *added)
        elif there == "a link":
            put(theirs.project, {MAP: Link("elsewhere.md")})
        else:
            put(theirs.project, {MAP: without_the_end(text.decode("utf-8"))})
        both.push("2026-11-12")
        if there == "not read here":
            git(tmp_path / "team.git", "config", "uploadpack.allowFilter", "true")
            git(mine.project, "config", "remote.origin.promisor", "true")
            git(mine.project, "fetch", "-q", "--filter=blob:none", "origin")
        both.fetch()
    (line,) = both.said
    assert "is not known: " in line and "cannot be read" not in line
    now = mine.printed("--service", "billing")
    assert set(now) - set(asked["billing"]) == {line}
    assert mine.printed("--service", "orders") == asked["orders"]
    _, after = scan_of(capsys, mine.folder)
    (note,) = set(after) - set(before)
    assert note.endswith(f": note: {line}")


def test_a_lookup_that_finds_no_row_says_that_the_copy_is_behind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-41: a teammate added the row; a pull brings it."""
    both = shared_map(tmp_path, capsys)
    asked = ("--service", "payments")
    alone = both.mine.printed(*asked, code=1)
    assert len(alone) == 1
    both.theirs.rewrite(lambda rows: [*rows, rows[-1].replace("orders", "payments")])
    both.push("2026-11-12")
    both.fetch()
    first, second = both.mine.printed(*asked, code=1)
    assert [first] == alone and BEHIND in second
    assert BEHIND not in "\n".join(both.mine.printed())
    git(both.mine.project, "merge", "-q", "--ff-only", "origin/main")
    assert any(line.startswith("| payments |") for line in both.mine.printed(*asked))


# --- freshness and clones -------------------------------------------------------------------------

UNCHANGED, CHANGED, UNKNOWN = (
    Verdict("orders", state)
    for state in (State.UNCHANGED, State.CHANGED, State.UNKNOWN)
)
NOT_READ = Shared(reason="the default branch of origin is not known")


@pytest.mark.parametrize(
    ("clone", "shared", "word"),
    [
        (UNCHANGED, Shared(verdict=UNCHANGED), "unchanged"),
        (CHANGED, Shared(verdict=UNCHANGED), "only yours"),
        (UNCHANGED, Shared(verdict=CHANGED), "changed"),
        (CHANGED, Shared(verdict=CHANGED), "changed"),
        (UNCHANGED, Shared(verdict=UNKNOWN), "not measured"),
        (CHANGED, Shared(verdict=UNKNOWN), "not measured"),
        (UNCHANGED, NOT_READ, "not measured"),
        (CHANGED, NOT_READ, "not measured"),
        (UNCHANGED, None, "unchanged"),
        (CHANGED, None, "changed"),
        (UNKNOWN, None, "not measured"),
    ],
)
def test_each_answer_of_a_freshness_has_its_word(
    clone: Verdict, shared: Shared | None, word: str
) -> None:
    """team-services-view#TC-20: the clone agrees with the map, differs or cannot be judged; the
    shared branch agrees, differs, cannot be compared, is not known, or there is none to ask."""
    assert team_view.freshness(Judged(clone, shared)) == word


def test_in_a_monorepo_the_files_here_answer_until_its_folders_cannot_be_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-21, the monorepo: one of two services edited with no write of the map.
    team-services-view#TC-22: its list of service folders holds a refused pattern; the reason is the
    one the lookup gives."""
    made, first = monorepo(tmp_path, capsys)
    put(made.folder, {"apps/web/package.json": '{"scripts": {"test": "jest"}}\n'})
    seen = made.view()
    words = {row.service: (row.freshness, row.cloned) for row in seen.rows}
    assert words == {"apps/admin": ("unchanged", "yes"), "apps/web": ("changed", "yes")}
    assert (seen.counts["changed"], seen.counts["not measured"]) == (1, 0)
    put(made.folder, {".ai/service-folders.txt": "../outside\n"})
    stopped = made.view()
    assert [(row.change, *row[4:]) for row in stopped.rows] == [
        (first, "not measured", "not known")
    ] * 2
    counts = stopped.counts
    assert (counts["not measured"], counts["not cloned here"]) == (2, 0)
    (line,) = [one for one in stopped.lines if one.startswith("not measured: ")]
    reason = line.removeprefix("not measured: ")
    assert f"freshness apps/web: unknown: {reason}" in made.printed()
    put(made.folder, {".ai/service-folders.txt": "apps/admin\napps/web\n"})
    (made.folder / ".git" / "index").write_bytes(b"no index")
    reason = "the files git tracks could not be listed"
    assert any(one.startswith(f"not measured: {reason}") for one in made.view().lines)


def test_with_no_remote_named_origin_the_files_here_answer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-21, services of their own: two have no `origin`, one of them is edited,
    and the third has one that nobody fetched from."""
    made, _ = team(tmp_path, capsys)
    for name in ("billing", "orders"):
        git(made.folder / name, "remote", "remove", "origin")
    put(made.folder / "orders", MAKE)
    seen = made.view()
    words = {row.service: (row.freshness, row.cloned) for row in seen.rows}
    assert words == {
        "billing": ("unchanged", "yes"),
        "catalog": ("not measured", "yes"),
        "orders": ("changed", "yes"),
    }
    assert (seen.counts["changed"], seen.counts["not measured"]) == (1, 1)


def test_a_clone_under_another_name_is_not_a_missing_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-23"""
    made, _ = team(tmp_path, capsys)
    (made.folder / "catalog").rename(tmp_path / "gone")
    (made.folder / "orders").rename(made.folder / "orders-work")
    seen = made.view()
    cloned = {row.service: row.cloned for row in seen.rows}
    assert cloned == {"billing": "yes", "catalog": "no", "orders": "other name"}
    assert seen.counts["not cloned here"] == 1
    extra = extra_checkout(made.project, tmp_path / "extra")
    there = Team(capsys, extra, extra).view()
    assert {row.service: row.cloned for row in there.rows} == cloned


def test_a_folder_of_a_monorepo_is_no_clone_under_another_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-23, in a monorepo: the row of a service whose folder is gone has a clone
    URL, and a clone of it lies in the monorepo. A renamed folder would not make it a service."""
    made, _ = monorepo(tmp_path, capsys)
    made.fill("apps/web", Service="web", Clone_URL=url("web"))
    repository(made.folder / "web-old", url("web"))
    seen = made.view()
    assert (seen["web"].freshness, seen["web"].cloned) == ("not measured", "no")
    assert seen.counts["not cloned here"] == 1


def beside_the_services(
    root: Path, capsys: pytest.CaptureFixture[str], *services: str
) -> tuple[Team, str]:
    """The specs layout: the map stands in a repository of its own beside the `services`."""
    folder = root / "ws"
    for name in services:
        put(repository(folder / name, url(name)), GO)
    specs = repository(folder / "team-specs")
    put(specs, {RULES: "# Team rules\n", ".specs/README.md": "Specs\n"})
    where = ("--workspace", str(folder), "--tracked-location", str(specs))
    assert main(["service-index", *where, "--write"]) == 0
    capsys.readouterr()
    made = Team(capsys, folder, specs)
    return made, made.commit(WRITTEN)


def test_in_the_specs_layout_the_days_come_from_the_specs_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-24"""
    made, first = beside_the_services(tmp_path, capsys, "orders")
    seen = made.view()
    assert seen["orders"] == Row("orders", "-", first, AS_READ, "not measured", "yes")
    where_read = "read from team-specs/.ai/team-map.md, as your copy of the team project holds it"
    assert where_read in seen.lines


def test_the_day_of_the_team_project_stands_in_a_line_that_fits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-42: a specs repository and a default branch with long names. The day
    stands below the file read, and no line passes 120 characters."""
    made, _ = beside_the_services(tmp_path, capsys, "orders")
    specs = made.project.rename(made.folder / f"{'specs-' * 6}team")
    git(specs, "branch", "-m", "the-branch-" * 6)
    git(tmp_path, "clone", "-q", "--bare", str(specs), "host.git")
    git(specs, "remote", "add", "origin", (tmp_path / "host.git").as_uri())
    fetched_on(specs, "2026-06-25")
    git(specs, "remote", "set-head", "origin", "--auto")
    lines = Team(capsys, made.folder, specs).view().lines
    at = next(n for n, line in enumerate(lines) if line.startswith("read from "))
    assert lines[at].startswith(f"read from {specs.name}/")
    assert lines[at + 1] == "last fetched: 2026-06-25"
    assert max(map(len, lines)) <= 120


def test_a_run_on_the_specs_repository_calls_no_service_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-34: every service lies beside the specs repository, then one, then none,
    and that repository holds another one, which is no service of the map. The view and the lookup
    name the folder to give, and the rows still print."""
    above, first = beside_the_services(tmp_path, capsys, "billing", "orders")
    inside = Team(capsys, above.project, above.project)
    repository(inside.folder / "tool")
    for gone in (None, "billing", "orders"):
        if gone is not None:
            (above.folder / gone).rename(tmp_path / gone)
        seen = inside.view()
        assert [(row.change, *row[4:]) for row in seen.rows] == [
            (first, "not measured", "not known")
        ] * 2
        assert seen.counts["not cloned here"] == 0
        (line,) = [one for one in seen.lines if one.startswith("not measured: ")]
        assert "the folder above team-specs" in line and "--workspace" in line
        said = [one for one in inside.printed() if one.startswith("freshness ")]
        reason = line.removeprefix("not measured: ")
        assert said == [
            f"freshness {name}: unknown: {reason}" for name in ("billing", "orders")
        ]
        assert said[1] in inside.printed("--service", "orders")


@pytest.mark.parametrize(
    ("line", "gone"),
    [
        ("", SERVICES),
        ("Spec location: the specs repository `team-specs`, `x`", SERVICES[1:]),
    ],
)
def test_a_wrong_or_missing_location_line_hides_no_service_that_is_here(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    line: str,
    gone: tuple[str, ...],
) -> None:
    """team-services-view#TC-35: the parent layout, and a map whose Spec location line is gone, with no
    service cloned, or says what only the other layout's says, with one cloned."""
    made, _ = team(tmp_path, capsys)
    for name in gone:
        (made.folder / name).rename(tmp_path / name)
    before = made.printed("--view"), made.printed(), made.printed("--service", "orders")
    text = made.map.read_text(encoding="utf-8")
    known = "Spec location: the workspace folder, `.specs/`"
    assert known in text
    made.map.write_text(text.replace(known, line), encoding="utf-8", newline="\n")
    after = made.printed("--view"), made.printed(), made.printed("--service", "orders")
    assert after == before
    assert made.view().counts["not cloned here"] == len(gone)


# --- an extra checkout of the team project -------------------------------------------------------


def local_team(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> tuple[Path, Path]:
    """The folder the services sit in and the team project of `layout`, whose three services have no
    remote, so the files here answer for each; all committed, and orders changed since the map was
    written and catalog not cloned."""
    folder = root / "ws"
    for name in SERVICES:
        put(repository(folder / name), GO)
    project = repository(folder / "team-specs" if layout == "specs" else folder)
    kept = ".gitignore" if layout == "parent" else ".specs/README.md"
    put(project, {kept: WORKSPACE_IGNORE, RULES: "# Team rules\n"})
    where = ("--workspace", str(folder), "--tracked-location", str(project))
    assert main(["service-index", *where, "--write"]) == 0
    capsys.readouterr()
    Team(capsys, folder, project).commit(WRITTEN)
    put(folder / "orders", MAKE)
    (folder / "catalog").rename(root / "catalog")
    return folder, project


def extra_checkout(project: Path, place: Path) -> Path:
    git(project, "worktree", "add", "-q", "-b", place.name, str(place))
    return place


def scan_of(
    capsys: pytest.CaptureFixture[str], folder: Path, *flags: str
) -> tuple[int, list[str]]:
    """`spec-check` on `folder`, each line without the folder that the map file is named by."""
    code = main(["spec-check", "--workspace", str(folder), *flags])
    lines = capsys.readouterr().out.splitlines()
    return code, [re.sub(r"(?<![\w/])[\w/.-]*\.ai/", ".ai/", line) for line in lines]


AT_THE_MAIN = "the services were looked for {} the team project's main checkout"


@pytest.mark.parametrize("asked", ["the checkout", "the folder above it"])
@pytest.mark.parametrize("inside", [True, False], ids=["in it", "elsewhere"])
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_an_extra_checkout_finds_the_services_of_the_main_one(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    inside: bool,
    asked: str,
) -> None:
    """A linked worktree of the team project has a copy of the map and no service in it or beside it.
    The control is the answer from the main checkout: the same word for each service, one that is
    unchanged, one that changed and one that is not cloned. What the extra checkout has of its own is
    the map: a row that only it holds is one of its services."""
    folder, project = local_team(tmp_path, capsys, layout)
    repository(folder / "attic" / "tool")  # one folder too deep: both name it
    held = project / ".ai" / "tmp" / "changes" if inside else tmp_path / "elsewhere"
    extra = extra_checkout(project, held / "change")
    given = extra if asked == "the checkout" else extra.parent
    control, here = (Team(capsys, one, one) for one in (folder, given))
    (note,) = set(tail_of(here.printed())) - set(tail_of(control.printed()))
    assert AT_THE_MAIN.format("in" if layout == "parent" else "beside") in note
    assert set(tail_of(control.printed())) < set(tail_of(here.printed()))
    assert any("nested (attic/tool)" in line for line in here.printed())
    seen = {row.service: row[4:] for row in here.view().rows}
    assert seen == {row.service: row[4:] for row in control.view().rows}
    assert seen == {
        "billing": ("unchanged", "yes"),
        "catalog": ("not measured", "no"),
        "orders": ("changed", "yes"),
    }
    assert note in here.view().lines
    code, lines = scan_of(capsys, given)
    assert (code, [line for line in lines if line != note]) == scan_of(capsys, folder)
    assert note in lines and code == 1
    text = (extra / MAP).read_text(encoding="utf-8")
    row = next(line for line in text.split("\n") if line.startswith("| orders "))
    more = text.replace(row, f"{row}\n{row.replace('orders', 'payments')}")
    (extra / MAP).write_text(more, encoding="utf-8", newline="\n")
    assert here.view()["payments"][4:] == ("not measured", "no")
    assert "payments" not in {found.service for found in control.view().rows}


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_an_extra_checkout_that_lies_among_the_services_is_none_of_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """Two worktrees of the team project in the folder of the services: copies of it, whichever of the
    two is asked. The control is a repository of something else there, which has no row."""
    folder, project = local_team(tmp_path, capsys, layout)
    code, before = scan_of(capsys, folder)
    for name in ("fix", "other-fix"):
        extra_checkout(project, folder / name)
    after = scan_of(capsys, folder / "fix")
    assert (after[0], [x for x in after[1] if "main checkout" not in x]) == (
        code,
        before,
    )
    repository(folder / "tool")
    _, more = scan_of(capsys, folder / "fix")
    unmapped = [line.split()[-1] for line in more if "repo-unmapped" in line]
    assert unmapped == ["tool"]


def tail_of(lines: list[str]) -> list[str]:
    """The lines of a lookup below the file read."""
    at = next(n for n, line in enumerate(lines) if line.startswith("read from "))
    return lines[at + 1 :]


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_folder_that_holds_a_service_beside_its_own_checkout_answers_for_itself(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """A second full workspace: another checkout of the team project with clones of its own. They are
    judged, and not those of the main one, which differ."""
    _, project = local_team(tmp_path, capsys, layout)
    second = tmp_path / "second"
    place = second if layout == "parent" else second / "team-specs"
    place.parent.mkdir(exist_ok=True)
    git(project, "worktree", "add", "-q", "-b", "second", str(place))
    put(repository(second / "billing"), MAKE)
    put(repository(second / "orders"), GO)
    here = Team(capsys, second, place)
    seen = {row.service: row.freshness for row in here.view().rows}
    assert seen == {
        "billing": "changed",
        "catalog": "not measured",
        "orders": "unchanged",
    }
    told = [*here.view().lines, *here.printed(), *scan_of(capsys, second)[1]]
    assert not [line for line in told if "main checkout" in line]


@pytest.mark.parametrize("beside", [("billing", "catalog", "orders"), ("orders",)])
def test_an_extra_checkout_that_is_asked_itself_names_the_folder_of_the_services_beside_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], beside: tuple[str, ...]
) -> None:
    """The specs layout again, and the run gets the checkout in place of the folder above it. The
    control is the main checkout asked the same way, whose words stand here too: no service is called
    missing. With no service beside this checkout the main one's are the answer."""
    folder, project = local_team(tmp_path, capsys, "specs")
    (tmp_path / "catalog").rename(folder / "catalog")
    extra = tmp_path / "second" / "team-specs"
    extra.parent.mkdir()
    extra_checkout(project, extra)
    here, main_one = (Team(capsys, one, one) for one in (extra, project))
    assert here.view()["billing"].freshness == "unchanged"
    asked = tail_of(main_one.printed()), scan_of(capsys, project)
    for name in beside:
        (folder / name).rename(extra.parent / name)
    assert (tail_of(here.printed()), scan_of(capsys, extra)) == asked
    assert asked[1][0] == 2
    assert "give that folder as --workspace" in "\n".join(here.view().lines)
    above = Team(capsys, extra.parent, extra)
    assert {row.service for row in above.view().rows if row.cloned != "no"} == set(
        beside
    )


CLOSES = pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0, reason="needs a folder the user cannot read"
)


@CLOSES
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_closed_folder_beside_an_extra_checkout_does_not_stop_the_answer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The run is given the extra checkout. A folder nobody may read beside it, such as the data folder
    of a database that runs in a container, has no service's name, so it can hold no service of the
    map: the answer is the one without it, from the main checkout."""
    _, project = local_team(tmp_path, capsys, layout)
    extra = extra_checkout(project, tmp_path / "elsewhere" / "change")
    here = Team(capsys, extra, extra)
    asked = here.printed(), here.view().rows, scan_of(capsys, extra)
    closed = extra.parent / "pgdata"
    closed.mkdir()
    closed.chmod(0)
    try:
        assert (here.printed(), here.view().rows, scan_of(capsys, extra)) == asked
    finally:
        closed.chmod(0o755)


@CLOSES
def test_a_closed_folder_with_a_services_name_beside_an_extra_checkout_is_not_passed_over(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The specs layout. A folder beside the extra checkout under the name of a service may be its
    clone in a second workspace, so nothing is answered from the main checkout instead."""
    _, project = local_team(tmp_path, capsys, "specs")
    extra = extra_checkout(project, tmp_path / "elsewhere" / "change")
    closed = extra.parent / "orders"
    closed.mkdir()
    closed.chmod(0)
    try:
        code, lines = scan_of(capsys, extra)
        said = Team(capsys, extra, extra).printed("--service", "billing")
    finally:
        closed.chmod(0o755)
    assert code == 2 and "orders: could not measure" in "\n".join(lines), lines
    assert "freshness billing: unknown: orders: could not measure" in "\n".join(said)


def test_an_extra_checkout_of_a_monorepo_answers_for_its_own_folders(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its services are folders of the one repository, so each checkout holds them; with a clone of
    something else in the main one too."""
    made, _ = monorepo_with_a_clone(tmp_path, capsys)
    extra = extra_checkout(made.project, tmp_path / "extra")
    here = Team(capsys, extra, extra)
    put(made.folder / "apps/web", {"package.json": '{"name": "app"}\n'})
    assert made.view()["apps/web"].freshness == "changed"
    assert {row.freshness for row in here.view().rows} == {"unchanged"}
    put(extra / "apps/admin", {"package.json": '{"name": "app"}\n'})
    assert here.view()["apps/admin"].freshness == "changed"
    assert made.view()["apps/admin"].freshness == "unchanged"
    told = [*here.view().lines, *here.printed(), *scan_of(capsys, extra)[1]]
    assert not [line for line in told if "main checkout" in line]


def test_a_root_that_declares_folders_does_not_hide_the_services_from_an_extra_checkout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The root of a team project names a folder of its own, for which the map has a row too. In the
    extra checkout, which has no repository in it, that alone would read as a monorepo."""
    folder, project = local_team(tmp_path, capsys, "parent")
    put(
        project,
        {
            ".gitignore": "/*/\n!/.ai/\n!/tools/\n",
            "package.json": '{"name": "team", "workspaces": ["tools"]}\n',
            "tools/package.json": '{"name": "tools"}\n',
        },
    )
    made = Team(capsys, folder, project)
    made.rewrite(lambda rows: [*rows, rows[-1].replace("orders", "tools")])
    made.commit("2026-11-10")
    extra = extra_checkout(project, tmp_path / "extra")
    here = Team(capsys, extra, extra)
    seen = {row.service: row[4:] for row in here.view().rows}
    assert seen == {row.service: row[4:] for row in made.view().rows}
    assert seen["billing"] == ("unchanged", "yes")


def test_an_extra_checkout_whose_repository_was_moved_calls_no_service_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """git cannot name the main checkout, which says nothing about a service."""
    folder, project = local_team(tmp_path, capsys, "specs")
    extra = extra_checkout(project, tmp_path / "extra")
    folder.rename(tmp_path / "moved")
    here = Team(capsys, extra, extra)
    assert {row[4:] for row in here.view().rows} == {("not measured", "not known")}
    said = [line for line in here.printed() if line.startswith("freshness ")]
    assert len(said) == 3 and all(": unknown: git " in line for line in said), said
    code, lines = scan_of(capsys, extra)
    assert code == 2 and not [line for line in lines if "row-without-folder" in line]


def test_an_extra_checkout_with_no_location_line_says_that_the_place_is_not_known(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing there says whether the services sit in the main checkout or beside it."""
    _, project = local_team(tmp_path, capsys, "specs")
    extra = extra_checkout(project, tmp_path / "extra")
    lines = (extra / MAP).read_text(encoding="utf-8").split("\n")
    kept = [line for line in lines if not line.startswith("Spec location:")]
    assert len(kept) == len(lines) - 1
    (extra / MAP).write_text("\n".join(kept), encoding="utf-8", newline="\n")
    here = Team(capsys, extra, extra)
    assert {row.cloned for row in here.view().rows} == {"not known"}
    said = [line for line in here.printed() if line.startswith("freshness ")]
    assert len(said) == 3 and all("no Spec location line" in line for line in said)


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_an_extra_checkout_is_judged_by_the_findings_the_team_accepted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The accepted-findings file names each file as a run on the folder of the services prints it, in
    the specs layout below the specs repository's own name. A write from the extra checkout gives the
    same entries, in that checkout's own copy of the file."""
    folder, project = local_team(tmp_path, capsys, layout)
    accepted = "accepted-findings.json"
    assert scan_of(capsys, folder, "--write-baseline")[0] == 0
    Team(capsys, folder, project).commit("2026-11-10")
    # In a folder of its own: beside it no service may lie, and `local_team` puts one in `tmp_path`.
    extra = extra_checkout(project, tmp_path / "elsewhere" / "extra")
    before = (project / accepted).read_bytes()
    assert before.count(b'"check"') == 2  # catalog has no folder, and orders changed
    code, lines = scan_of(capsys, extra, "--baseline")
    assert code == scan_of(capsys, folder, "--baseline")[0] == 0, lines
    assert sum(line.startswith("pre-existing: ") for line in lines) == 2
    (extra / accepted).unlink()
    assert scan_of(capsys, extra, "--write-baseline")[0] == 0
    assert (extra / accepted).read_bytes() == before


# --- nothing else changes -------------------------------------------------------------------------


def test_the_view_of_one_service_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-25"""
    with pytest.raises(SystemExit) as ended:
        main(
            ["team-map", "--workspace", str(tmp_path), "--view", "--service", "orders"]
        )
    said = capsys.readouterr()
    assert (ended.value.code, said.out) == (2, "")
    assert "argument --service: not allowed with argument --view" in said.err


def test_a_map_that_cannot_be_read_gives_the_line_it_gave_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-26: conflict marks in the map, then no map."""
    made, _ = team(tmp_path, capsys, "orders")
    made.rewrite(
        lambda rows: ["<<<<<<< HEAD", *rows, "=======", *rows, ">>>>>>> other"]
    )
    conflict = made.printed("--view", code=2)
    assert conflict == made.printed(code=2) and len(conflict) == 1
    made.map.unlink()
    none = made.printed("--view", code=2)
    assert none == made.printed(code=2) and none != conflict


def monorepo_with_a_clone(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[Team, str]:
    """The monorepo with a member's clone of something else in it, so that the scan asks git
    whether the list of service folders is tracked."""
    made, first = monorepo(root, capsys)
    repository(made.folder / "tool", url("tool"))
    return made, first


@pytest.mark.parametrize("layout", [team, monorepo, monorepo_with_a_clone])
def test_no_program_that_the_team_projects_settings_name_is_started(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    layout: Callable[..., tuple[Team, str]],
) -> None:
    """team-services-view#TC-27: a program in each setting that can name one and in five hooks, the
    lists of tests/test_shared_branch.py, in the team project, with every file under the planted
    filter and text converter. In a monorepo the scan lists the files git tracks as well. The
    control, a plain `git blame`, starts one."""
    made, first = layout(tmp_path, capsys)
    days = made.view().changes
    assert set(days.values()) == {first}
    marker = tmp_path / "ran"
    program = planted_program(tmp_path / "planted.sh", marker)
    put(made.project / ".git", {"info/attributes": "* filter=planted diff=planted\n"})
    for setting in PROGRAM_SETTINGS:
        git(made.project, "config", setting, program)
    for hook in HOOKS:
        shutil.copy(program, made.project / ".git" / "hooks" / hook)
    assert made.view().changes == days
    assert not marker.exists()
    subprocess.run(
        ["git", "blame", "HEAD", "--", MAP], cwd=made.project, capture_output=True
    )
    assert marker.exists()


def test_the_module_starts_git_through_the_one_runner() -> None:
    """team-services-view#TC-28: with five commands, each of which only reads, and the runner's
    reader of objects. The scan finds a fetch planted in a copy of the source."""
    source = Path(team_view.__file__).read_text(encoding="utf-8")
    ways = [
        *("git rev-parse", "git symbolic-ref", "git ls-tree", "git blame"),
        "git merge-base",
    ]
    assert ways_to_start(source) == ways
    planted = f'{source}\n_git(Path("team"), "fetch", "origin")\n'
    assert ways_to_start(planted) == [*ways, "git fetch"]


def test_the_view_changes_no_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-29: a row is edited and a file has another time than git noted, so git
    has a reason to write its index anew."""
    made, _ = team(tmp_path, capsys)
    made.fill("orders", Owner="Team Red")
    made.map.touch()
    before = entries(tmp_path)  # one above the team folder, whose own time counts too
    made.view()
    assert entries(tmp_path) == before


def test_a_character_the_output_cannot_hold_is_a_question_mark(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-services-view#TC-30: letters outside ASCII, a control character, and neither."""
    made, first = team(tmp_path, capsys)
    for owner, shown in (("Équipe Été", "?quipe ?t?"), ("Team\x07Red", "Team?Red")):
        made.fill("orders", Owner=owner)
        changed = made.commit("2026-11-10")
        seen = made.view()
        assert (seen["orders"].owner, seen["orders"].change) == (shown, changed)
        assert seen["billing"].change == first
        assert MASKED in seen.lines
    made.fill("orders", Owner="Team Red")
    assert MASKED not in made.view().lines
