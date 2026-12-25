"""The rules a team's shared kit-usage records follow (`usage_team`): whether a folder opts in,
which repository a run's records go to, how a team folder and a team file's lines are read, when
an `at` names a real time, and that this repository itself shares nothing.

Every case runs on real temporary folders and the real `git`. The team repositories are copies of
the three-service fixture (`copy_three_service`) turned into the parent layout (`parent_layout`),
the specs layout (`to_specs_layout`) or the old layout (`to_old_layout`). Each case that finds no
candidate has a twin, in the same test, that finds its one candidate, so an empty answer is the
rule's and not a fixture that finds nothing. Git reads a global config of this module's own and
no system config, so a developer's excludes, hooks or identity cannot decide a case.
"""

from __future__ import annotations

import contextlib
import datetime
import errno
import itertools
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tomllib
from collections.abc import Generator, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import FrameType

import pytest
from test_spec_check import (
    MAP_FILE,
    copy_three_service,
    git_init,
    parent_layout,
    to_old_layout,
    to_specs_layout,
)
from test_usage_ledger import _NOT_ROOT  # pyright: ignore[reportPrivateUsage]

from lemmi_ai_kit import usage_team
from lemmi_ai_kit.spec_tables import CouldNotMeasure, read_team_map_table
from lemmi_ai_kit.usage_ledger import (
    LedgerRecord,
    parse_ledger_lines,
    record_problem,
    session_record,
)
from lemmi_ai_kit.usage_report import read_mandated
from lemmi_ai_kit.usage_sweep import os_reason
from lemmi_ai_kit.usage_team import (
    NOT_A_BOOLEAN,
    DateProblem,
    LineKind,
    LineVerdict,
    Mistyped,
    OptIn,
    TeamCandidates,
    date_problems,
    kit_usage_path,
    read_opt_in,
    read_team_folder,
    team_candidates,
    team_file_lines,
    team_folder,
    team_folder_problem,
)
from lemmi_ai_kit.workspace import find_team_map

REPO_ROOT = Path(__file__).resolve().parents[1]
OPTS_IN = "share = true\n"
MAP_END = "<!-- lemmi-ai-kit:end team-map"
TEAM_FILE = ".ai/team-usage/2026-12/20261213T101010Z-close-0123abcd.jsonl"
# Deeper than `tomllib` follows on Python 3.11 to 3.15: it gives up from about 600 levels.
TOO_DEEP = "share = " + "[" * 3000 + "]" * 3000 + "\n"
_LINKS = pytest.mark.skipif(
    sys.platform == "win32",
    reason="making a symbolic link needs a privilege on Windows",
)
_FIFOS = pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFOs are POSIX only")


# --- fixtures -----------------------------------------------------------------------------------


def _write(path: Path, text: str) -> Path:
    """LF bytes, so the file is what the test wrote and not what the platform translated."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


@pytest.fixture(scope="module", autouse=True)
def _git_home(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """Point every git call at a global config of this module's own, with an empty excludes file
    and no hooks, and at no system config, as tests/test_usage_ledger.py does."""
    home = tmp_path_factory.mktemp("git-home")
    hooks = home / "no-hooks"
    hooks.mkdir()
    excludes = _write(home / "no-excludes", "")
    config = _write(
        home / "gitconfig",
        f"[core]\n\texcludesFile = {excludes.as_posix()}\n"
        f"\thooksPath = {hooks.as_posix()}\n"
        "[user]\n\tname = Team Test\n\temail = team@example.invalid\n"
        "[init]\n\tdefaultBranch = main\n",
    )
    with pytest.MonkeyPatch.context() as patch:
        # Process state the code reads: git's config locations.
        patch.setenv("GIT_CONFIG_GLOBAL", str(config))
        patch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        yield home


def _repo(folder: Path) -> Path:
    """A real git repository at `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    git_init(folder)
    return folder


def _opt_in(folder: Path, text: str = OPTS_IN) -> Path:
    """Write `<folder>/.ai/kit-usage.toml`."""
    return _write(kit_usage_path(folder), text)


def _parent_layout(root: Path) -> Path:
    """The three-service fixture under `root` in the parent layout; returns the workspace folder,
    which is its own tracked location, with orders, billing, shipping and payments inside."""
    return parent_layout(copy_three_service(root))


def _specs_layout(root: Path) -> Path:
    """The fixture under `root` in the specs layout; returns the workspace folder, no repository,
    whose child repository `specs` holds the map file and the pointer beside it."""
    ws = copy_three_service(root)
    to_specs_layout(ws)
    return ws


def _list_service(tracked: Path, name: str) -> None:
    """Add a row naming `name` as the last row of the map file's table under `tracked`."""
    path = tracked / MAP_FILE
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    end = [index for index, line in enumerate(lines) if line.startswith(MAP_END)]
    assert len(end) == 1, f"{MAP_FILE.as_posix()} holds {len(end)} end markers"
    row = f"| {name} | - | Python | {name}/AGENTS.md | `uv run pytest` | - | - |\n"
    lines.insert(end[0], row)
    path.write_bytes("".join(lines).encode("utf-8"))


def _services(folder: Path) -> set[str]:
    """The services the kit's own search and table reader find at `folder`."""
    block = find_team_map(folder)
    return {
        row.service
        for row in read_team_map_table(block.path, block.body, block.begin_line)[1]
    }


def _commit(repo: Path) -> None:
    """One empty commit, so the repository can give a worktree."""
    done = _git(repo, "commit", "-q", "--allow-empty", "-m", "start")
    assert done.returncode == 0, done.stderr


def _worktree(repo: Path, path: Path) -> Path:
    """A linked worktree of `repo` at `path`, whose `.git` is a file."""
    _commit(repo)
    done = _git(repo, "worktree", "add", "-q", "--detach", str(path))
    assert done.returncode == 0, done.stderr
    assert (path / ".git").is_file(), "the worktree's .git is no file"
    return path


def _git_file(repo: Path, git_dir: Path) -> Path:
    """Move `repo`'s `.git` folder to `git_dir`, leaving the one-line `.git` file a worktree
    has (`git init --separate-git-dir` on an existing repository)."""
    git_dir.parent.mkdir(parents=True, exist_ok=True)
    done = _git(repo, "init", "-q", f"--separate-git-dir={git_dir}")
    assert done.returncode == 0, done.stderr
    assert (repo / ".git").is_file(), f"{repo.name}/.git is no file"
    return repo


class _StillWaitingError(Exception):
    """A call that went on past its time: not an `OSError` (as `TimeoutError` is), so no
    `except OSError` in the code under test swallows it."""


@contextlib.contextmanager
def _within(seconds: int) -> Generator[None]:
    """Fail the block that runs longer than `seconds`, never hang: opening a FIFO for reading
    waits for a writer for ever. Process state only, a signal handler restored after; POSIX."""

    def late(signum: int, frame: FrameType | None) -> None:
        raise _StillWaitingError(f"still waiting after {seconds} s (signal {signum})")

    previous = signal.signal(signal.SIGALRM, late)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _found(result: TeamCandidates) -> list[tuple[Path, str]]:
    return [(candidate.path, candidate.label) for candidate in result.candidates]


def _said(result: TeamCandidates) -> tuple[list[tuple[Path, str]], tuple[str, ...]]:
    """The candidates and the lines a run would print about them."""
    return _found(result), result.lines()


# --- the opt-in ---------------------------------------------------------------------------------


def test_only_the_boolean_true_in_a_repositorys_top_folder_opts_in(
    tmp_path: Path,
) -> None:
    absent = _repo(tmp_path / "absent")
    broken = _repo(tmp_path / "broken")
    _opt_in(broken, "this is not toml\n")
    mandated = _repo(tmp_path / "mandated")
    _opt_in(mandated, 'mandated = ["post-task-review"]\n')
    true = _repo(tmp_path / "true")
    _opt_in(true)
    false = _repo(tmp_path / "false")
    _opt_in(false, "share = false\n")
    text = _repo(tmp_path / "text")
    _opt_in(text, 'share = "true"\n')
    number = _repo(tmp_path / "number")
    _opt_in(number, "share = 1\n")
    plain = tmp_path / "plain"
    _opt_in(plain)
    inner = _repo(tmp_path / "outer") / "inner"
    _opt_in(inner)
    folder_in_place = _repo(tmp_path / "folder-in-place")
    kit_usage_path(folder_in_place).mkdir(parents=True)
    # The file a Windows editor saves with a byte-order mark: TOML does not parse it.
    marked = _repo(tmp_path / "marked")
    _write(kit_usage_path(marked), "﻿" + OPTS_IN)
    # A value nested deeper than the parser follows: it does not parse either.
    deep = _repo(tmp_path / "deep")
    _opt_in(deep, TOO_DEEP)
    # A linked worktree, whose `.git` is a one-line file.
    worktree = _worktree(_repo(tmp_path / "main"), tmp_path / "worktree")
    _opt_in(worktree)
    folders = [absent, broken, mandated, true, false, text, number, plain, inner]
    folders += [folder_in_place, marked, deep, worktree]

    verdicts = [read_opt_in(folder) for folder in folders]

    assert verdicts == [
        OptIn(False),
        OptIn(False),
        OptIn(False),
        OptIn(True),
        OptIn(False),
        OptIn(False, NOT_A_BOOLEAN),
        OptIn(False, NOT_A_BOOLEAN),
        OptIn(False),
        OptIn(False),
        OptIn(False),
        OptIn(False),
        OptIn(False),
        OptIn(True),
    ]
    assert not [mark for mark in ("/", "\\", tmp_path.name) if mark in NOT_A_BOOLEAN]
    # A file the opt-in skips silently is one the table's mandated part names.
    unnamed = [
        folder.name
        for folder in (broken, folder_in_place, marked, deep)
        if not read_mandated(folder).problem
    ]
    assert unnamed == []


@_FIFOS
@_LINKS
def test_only_a_regular_file_is_opened_as_the_opt_in_a_link_to_one_followed(
    tmp_path: Path,
) -> None:
    """A FIFO in the file's place, and a link to one, opt nothing in and are never opened: a
    read would wait for a writer for ever. Twin: a link to a regular file holding `share = true`
    is read, as the table reads its mandated list through it."""
    fifo = _repo(tmp_path / "fifo")
    kit_usage_path(fifo).parent.mkdir()
    os.mkfifo(kit_usage_path(fifo))
    elsewhere = _write(tmp_path / "elsewhere" / "kit-usage.toml", OPTS_IN)
    to_fifo = _repo(tmp_path / "to-fifo")
    kit_usage_path(to_fifo).parent.mkdir()
    kit_usage_path(to_fifo).symlink_to(kit_usage_path(fifo))
    to_file = _repo(tmp_path / "to-file")
    kit_usage_path(to_file).parent.mkdir()
    kit_usage_path(to_file).symlink_to(elsewhere)

    with _within(5):
        verdicts = [read_opt_in(folder) for folder in (fifo, to_fifo, to_file)]

    assert verdicts == [OptIn(False), OptIn(False), OptIn(True)]
    assert stat.S_ISFIFO(os.stat(kit_usage_path(to_fifo)).st_mode)
    assert read_mandated(to_file).problem == ""


# --- the team repository ------------------------------------------------------------------------


def test_a_parent_layout_workspace_that_opts_in_serves_itself_and_its_services(
    tmp_path: Path,
) -> None:
    ws = _parent_layout(tmp_path)
    _opt_in(ws)

    assert _said(team_candidates(ws)) == ([(ws, ".")], ())
    assert _said(team_candidates(ws / "orders")) == ([(ws, "..")], ())


def test_a_specs_repository_that_opts_in_serves_the_workspace_folder_its_services_and_itself(
    tmp_path: Path,
) -> None:
    ws = _specs_layout(tmp_path)
    specs = ws / "specs"
    _opt_in(specs)

    assert _said(team_candidates(ws)) == ([(specs, "specs")], ())
    assert _said(team_candidates(ws / "orders")) == ([(specs, "../specs")], ())
    assert _said(team_candidates(specs)) == ([(specs, ".")], ())


def test_one_repository_that_opts_in_with_no_map_anywhere_is_its_own_team_repository(
    tmp_path: Path,
) -> None:
    solo = _repo(tmp_path / "solo")
    _opt_in(solo)
    maps = list(tmp_path.rglob("team-map.md"))

    result = team_candidates(solo)

    assert maps == []
    assert _said(result) == ([(solo, ".")], ())
    assert result.team_repository == result.candidates[0]


def test_a_repository_the_map_does_not_list_shares_nothing(tmp_path: Path) -> None:
    ws = _parent_layout(tmp_path)
    _opt_in(ws)
    notes = _repo(ws / "scratch-notes")

    unlisted = team_candidates(notes)
    _list_service(ws, notes.name)
    listed = team_candidates(notes)

    assert _said(unlisted) == ([], ())
    assert notes.name in _services(ws)
    assert _said(listed) == ([(ws, "..")], ())


def test_a_sibling_that_opts_in_with_no_map_file_near_shares_nothing(
    tmp_path: Path,
) -> None:
    ws = _specs_layout(tmp_path)
    specs = ws / "specs"
    _opt_in(specs)

    with_map = team_candidates(ws / "orders")
    (specs / MAP_FILE).unlink()
    without_map = team_candidates(ws / "orders")

    assert _said(with_map) == ([(specs, "../specs")], ())
    assert _said(without_map) == ([], ())


def test_a_listed_service_whose_tracked_location_does_not_opt_in_shares_nothing(
    tmp_path: Path,
) -> None:
    ws = _parent_layout(tmp_path)

    quiet = team_candidates(ws / "orders")
    _opt_in(ws)
    opted = team_candidates(ws / "orders")

    assert _said(quiet) == ([], ())
    assert _said(opted) == ([(ws, "..")], ())


def test_a_team_workspace_kept_in_a_personal_folder_takes_nothing_from_that_folder(
    tmp_path: Path,
) -> None:
    # No service cloned inside the team workspace and none beside it.
    alone = tmp_path / "alone"
    team = _parent_layout(alone)
    _opt_in(team)
    for service in ("orders", "billing", "shipping", "payments"):
        shutil.rmtree(team / service)
    # Its services inside it, and beside it a personal repository named like one of them.
    code = tmp_path / "code"
    kept = _parent_layout(code)
    _opt_in(kept)
    personal = _repo(code / "orders")
    # The twin of both: the specs layout, whose services sit beside the tracked location.
    twin = _specs_layout(tmp_path / "twin")
    _opt_in(twin / "specs")

    runs = {
        "folder with a lone team workspace": team_candidates(alone),
        "folder with a team workspace and a namesake": team_candidates(code),
        "the namesake": team_candidates(personal),
    }

    assert {name: _said(result) for name, result in runs.items()} == {
        name: ([], ()) for name in runs
    }
    assert _said(team_candidates(twin)) == ([(twin / "specs", "specs")], ())


@_NOT_ROOT
def test_a_folder_nobody_may_enter_stops_the_map_search_silently(
    tmp_path: Path,
) -> None:
    ws = _parent_layout(tmp_path)
    orders = ws / "orders"
    locked = [ws / "locked", orders / "locked"]
    for folder in locked:
        folder.mkdir()
        folder.chmod(0)
    try:
        runs = {"orders": team_candidates(orders), "workspace": team_candidates(ws)}
        _opt_in(ws)
        runs["orders, the workspace opting in"] = team_candidates(orders)
        _opt_in(orders)
        twin = team_candidates(orders)
    finally:
        for folder in locked:
            folder.chmod(0o755)

    assert {name: _said(result) for name, result in runs.items()} == {
        name: ([], ()) for name in runs
    }
    assert _said(twin) == ([(orders, ".")], ())


@_NOT_ROOT
def test_a_workspace_folder_that_may_be_entered_but_not_listed_gives_no_candidate(
    tmp_path: Path,
) -> None:
    ws = _parent_layout(tmp_path)
    orders = ws / "orders"
    mode = stat.S_IMODE(ws.stat().st_mode)
    ws.chmod(0o100)
    try:
        quiet = team_candidates(orders)
        _opt_in(ws)
        opted = team_candidates(orders)
        _opt_in(orders)
        twin = team_candidates(orders)
    finally:
        ws.chmod(mode)

    assert _said(quiet) == ([], ())
    assert _said(opted) == ([], ())
    assert _said(twin) == ([(orders, ".")], ())


def test_two_folders_that_opt_in_for_one_run_share_nothing_and_name_both(
    tmp_path: Path,
) -> None:
    ws = _parent_layout(tmp_path)
    orders = ws / "orders"
    _opt_in(ws)
    _opt_in(orders)

    result = team_candidates(orders)

    assert _found(result) == [(orders, "."), (ws, "..")]
    assert result.team_repository is None
    assert len(result.lines()) == 1, result.lines()
    words = result.lines()[0].replace(";", " ").split()
    assert {".", ".."} <= set(words), result.lines()
    assert "share = true" in result.lines()[0]
    # A sweep's folder other than its project: the line names the folder held back as well.
    (held,) = result.lines("orders")
    assert held.startswith("nothing shared from orders: "), held
    assert {".", ".."} <= set(held.replace(";", " ").split()), held
    assert "share = true" in held


def test_an_old_layout_or_a_refused_map_shares_only_from_the_folder_itself(
    tmp_path: Path,
) -> None:
    old = _parent_layout(tmp_path / "old")
    to_old_layout(old)
    _opt_in(old)
    refused = _parent_layout(tmp_path / "refused")
    specs = _repo(refused / "specs")
    (specs / MAP_FILE).parent.mkdir()
    shutil.copyfile(refused / MAP_FILE, specs / MAP_FILE)
    _opt_in(refused)

    # The old layout holds a map the kit reads, in `AGENTS.md`, and no map file.
    assert not (old / MAP_FILE).exists()
    assert find_team_map(old).path == old / "AGENTS.md"
    with pytest.raises(CouldNotMeasure):
        find_team_map(refused)
    assert _said(team_candidates(old)) == ([(old, ".")], ())
    assert _said(team_candidates(old / "orders")) == ([], ())
    assert _said(team_candidates(refused)) == ([(refused, ".")], ())
    assert _said(team_candidates(refused / "orders")) == ([], ())
    # A map file in a folder that is no repository does not make the old layout's table count.
    shutil.copyfile(refused / MAP_FILE, _write(old / "notes" / MAP_FILE, ""))
    assert _said(team_candidates(old / "orders")) == ([], ())


def test_repositories_whose_git_entry_is_a_file_hold_the_map_and_the_services(
    tmp_path: Path,
) -> None:
    """The specs layout with `specs`, which holds the map file, and `orders` each keeping a
    one-line `.git` file, as a linked worktree does: the rule finds `specs` as with `.git`
    folders, from the workspace folder and from `orders`."""
    ws = _specs_layout(tmp_path / "team")
    specs = ws / "specs"
    _opt_in(specs)
    for repo in (specs, ws / "orders"):
        _git_file(repo, tmp_path / "git-dirs" / repo.name)

    assert _said(team_candidates(ws)) == ([(specs, "specs")], ())
    assert _said(team_candidates(ws / "orders")) == ([(specs, "../specs")], ())


def test_a_plain_folder_named_like_a_service_is_no_repository_of_the_workspace_rule(
    tmp_path: Path,
) -> None:
    """(1) The specs layout whose specs repository keeps a plain folder per service (`orders`,
    notes only): `specs` still serves the workspace folder and `orders`. (2) A folder holding a
    parent-layout team workspace with no service inside it, and beside it a plain folder named
    like a service: no candidate. Twin of (2): a repository by that name beside it, which the
    rule takes for the service (its named limit)."""
    ws = _specs_layout(tmp_path / "specs-case")
    specs = ws / "specs"
    _opt_in(specs)
    _write(specs / "orders" / "notes.md", "per-service notes\n")
    alone = tmp_path / "alone"
    team = _parent_layout(alone)
    _opt_in(team)
    for service in ("orders", "billing", "shipping", "payments"):
        shutil.rmtree(team / service)
    (alone / "orders").mkdir()

    plain = team_candidates(alone)
    _repo(alone / "orders")
    repository = team_candidates(alone)

    assert _said(team_candidates(ws)) == ([(specs, "specs")], ())
    assert _said(team_candidates(ws / "orders")) == ([(specs, "../specs")], ())
    assert _said(plain) == ([], ())
    assert _said(repository) == ([(team, team.name)], ())


def test_a_folder_whose_share_is_not_a_boolean_is_named_and_shares_nothing(
    tmp_path: Path,
) -> None:
    """A listed service whose `share` is the text "true", in a workspace that opts in: the run
    at the service finds the workspace alone and gives the line that names the service by its
    label; the workspace's own run gives no line."""
    ws = _parent_layout(tmp_path)
    orders = ws / "orders"
    _opt_in(ws)
    _opt_in(orders, 'share = "true"\n')

    result = team_candidates(orders)

    assert _found(result) == [(ws, "..")]
    assert result.team_repository == result.candidates[0]
    assert result.mistyped == (Mistyped(".", NOT_A_BOOLEAN),)
    assert result.lines() == (f"the folder . does not opt in: {NOT_A_BOOLEAN}",)
    assert _said(team_candidates(ws)) == ([(ws, ".")], ())


def test_a_map_row_that_names_no_single_folder_is_no_service(tmp_path: Path) -> None:
    """The specs layout's map with one more row, whose service is `.`, which the kit's table
    reader takes: `specs` still serves the workspace folder and `orders`, since `.` names no
    service folder and so is no service inside the tracked location."""
    ws = _specs_layout(tmp_path)
    specs = ws / "specs"
    _opt_in(specs)
    _list_service(specs, ".")

    assert "." in _services(ws)
    assert _said(team_candidates(ws)) == ([(specs, "specs")], ())
    assert _said(team_candidates(ws / "orders")) == ([(specs, "../specs")], ())


# --- reading a team folder ----------------------------------------------------------------------

_TEAM_NAME = "2026-12/20261213T101010Z-close-0123abcd.jsonl"


def _session(at: str = "2026-12-13T10:00:00Z", day: str = "2026-12-13") -> LedgerRecord:
    """A session record the gate accepts, its session id a made-up one of the right shape."""
    return session_record(
        session="zzsession-0001",
        slug="sample-task",
        event="close",
        date=day,
        at=at,
        measured=True,
        kit="0.0.0-test",
        cc=["9.9.1"],
        counts={},
        not_counted={},
    )


def _line(record: LedgerRecord) -> bytes:
    return json.dumps(record).encode("utf-8")


def _team_repo(root: Path, name: str) -> Path:
    """A repository whose team folder holds one team file of one record."""
    repo = _repo(root / name)
    _write(team_folder(repo) / _TEAM_NAME, _line(_session()).decode("utf-8") + "\n")
    return repo


def _outcome(repository: Path) -> tuple[str, int, int, int, bool]:
    """What a folder read says of the folder itself: its problem, team files read, entries
    unread, month folders unlisted, and whether it exists; and the same problem alone from
    `team_folder_problem`, which must agree."""
    read = read_team_folder(repository)
    assert team_folder_problem(repository) == read.problem
    return read.problem, read.files, read.unread, read.unlisted_months, read.exists


@_LINKS
def test_a_team_folder_says_why_it_could_not_be_read_and_follows_no_link(
    tmp_path: Path,
) -> None:
    """The team folder a link, the `.ai` folder that holds it a link (each to a folder that
    holds a team file), and a file in its place: each is one entry unread, with a reason that
    holds no path, and no team file is read through a link. Twins: the folder linked to is read
    directly (1 file), and a repository with no team folder is no problem and does not exist."""
    elsewhere = _team_repo(tmp_path, "elsewhere")
    linked = _repo(tmp_path / "linked")
    (linked / ".ai").mkdir()
    team_folder(linked).symlink_to(team_folder(elsewhere), target_is_directory=True)
    held = _repo(tmp_path / "held")
    (held / ".ai").symlink_to(elsewhere / ".ai", target_is_directory=True)
    filed = _repo(tmp_path / "filed")
    _write(team_folder(filed), "not a folder\n")
    none = _repo(tmp_path / "none")

    outcomes = {
        repo.name: _outcome(repo) for repo in (linked, held, filed, elsewhere, none)
    }

    assert outcomes == {
        "linked": ("the folder is a link, which is never followed", 0, 1, 0, True),
        "held": (
            "the .ai folder that holds it is a link, which is never followed",
            0,
            1,
            0,
            True,
        ),
        "filed": ("something other than a folder is in its place", 0, 1, 0, True),
        "elsewhere": ("", 1, 0, 0, True),
        "none": ("", 0, 0, 0, False),
    }
    assert not [text for text in outcomes if str(tmp_path) in outcomes[text][0]]


@_NOT_ROOT
def test_a_team_folder_nobody_may_list_differs_from_a_month_folder_or_file_nobody_may_read(
    tmp_path: Path,
) -> None:
    """(1) The team folder at mode 0: its reason, in the OS's words as the kit prints them
    (`usage_sweep.os_reason`), and no path. (2) Its `.ai` at mode 0: the folder cannot even be
    stat'ed. (3) A month folder at mode 0: counted unread and unlisted, no problem. (4) The one
    team file at mode 0: counted unread, no month folder unlisted, no problem. The modes are
    restored before pytest removes the folders."""
    unlisted = _team_repo(tmp_path, "unlisted")
    unstatted = _team_repo(tmp_path, "unstatted")
    month = _team_repo(tmp_path, "month")
    file = _team_repo(tmp_path, "file")
    locked = [
        team_folder(unlisted),
        unstatted / ".ai",
        (team_folder(month) / _TEAM_NAME).parent,
        team_folder(file) / _TEAM_NAME,
    ]
    for path in locked:
        path.chmod(0)
    try:
        with pytest.raises(PermissionError) as listing:
            os.scandir(team_folder(unlisted))
        with pytest.raises(PermissionError) as statting:
            os.lstat(team_folder(unstatted))
        outcomes = [_outcome(repo) for repo in (unlisted, unstatted, month, file)]
    finally:
        for path in locked:
            path.chmod(0o755)

    assert outcomes == [
        (f"the folder could not be listed: {os_reason(listing.value)}", 0, 1, 0, True),
        (f"the folder could not be read: {os_reason(statting.value)}", 0, 1, 0, True),
        ("", 0, 1, 1, True),
        ("", 0, 1, 0, True),
    ]
    assert not [outcome for outcome in outcomes if str(tmp_path) in outcome[0]]


def test_the_os_words_of_a_reason_are_the_ones_the_kit_prints(tmp_path: Path) -> None:
    """The team folder's reason words an OS error as `usage_sweep.os_reason` does, written again
    since `usage_team` may not import the sweep: its description on one line, cut, and the
    error's kind when it has none; never the path the error carries."""
    path = str(tmp_path / "private-folder")
    errors = [
        PermissionError(errno.EACCES, os.strerror(errno.EACCES), path),
        OSError(errno.EIO, "a description\nover  two lines", path),
        OSError(errno.EIO, "x" * 300, path),
        OSError(path),
    ]

    words = [usage_team._os_words(error) for error in errors]  # pyright: ignore[reportPrivateUsage]

    assert words == [os_reason(error) for error in errors]
    assert [len(word) for word in words][2] == 200
    assert not [word for word in words if path in word]


# --- a team file's lines ------------------------------------------------------------------------

_BOM = b"\xef\xbb\xbf"
# A made-up top-level `counts` key, which a refused record's gate reason quotes.
_KEY_MARK = "zzkeymark"


def test_each_line_of_a_team_file_has_its_number_and_verdict(tmp_path: Path) -> None:
    """A byte-order mark, then: a record, a blank line, a record of version 2, a record with one
    key too many, a record whose `counts` holds a value of the wrong kind under a made-up
    top-level key, a line that is not JSON, and a record without its final LF. Each line gets
    its number and verdict; the refused record's reason names fields only, though the gate's
    own reason quotes that key (the control that the cut can bite)."""
    record = _session()
    wrong_kind = {**record, "counts": {_KEY_MARK: "text"}}
    lines = [
        _line(record),
        b"  \t",
        _line({**record, "v": 2}),
        _line({**record, "extra": 1}),
        _line(wrong_kind),
        b"not json",
    ]
    data = _BOM + b"\n".join(lines) + b"\n" + _line(record)

    read = team_file_lines(data)

    assert read.bom
    assert [(line.number, line.kind, line.reason) for line in read.lines] == [
        (1, LineKind.RECORD, ""),
        (2, LineKind.BLANK, ""),
        (3, LineKind.OTHER_VERSION, ""),
        (
            4,
            LineKind.OTHER_SHAPE,
            "a session record with 1 key(s) not allowed and [] missing",
        ),
        (
            5,
            LineKind.OTHER_SHAPE,
            "field 'counts' refused: counts: key at depth 1: a str value is not a count, "
            "a list or an object",
        ),
        (6, LineKind.MALFORMED, ""),
        (7, LineKind.TORN, ""),
    ]
    first = read.lines[0].line
    assert first is not None and (first.number, first.data, first.record) == (
        1,
        _line(record),
        record,
    )
    assert _KEY_MARK in (record_problem(wrong_kind) or "")
    assert not [line for line in read.lines if _KEY_MARK in line.reason]


def _verdicts_as_ledger_counts(
    verdicts: tuple[LineVerdict, ...],
) -> tuple[object, ...]:
    """The verdicts in the ledger reader's terms: the records' lines, the malformed lines (a
    torn last line among them), and the counts of another version and of another shape."""
    return (
        tuple(verdict.line for verdict in verdicts if verdict.kind is LineKind.RECORD),
        tuple(
            verdict.number
            for verdict in verdicts
            if verdict.kind in (LineKind.MALFORMED, LineKind.TORN)
        ),
        sum(verdict.kind is LineKind.OTHER_VERSION for verdict in verdicts),
        sum(verdict.kind is LineKind.OTHER_SHAPE for verdict in verdicts),
    )


def test_the_line_verdicts_agree_with_the_ledgers_own_reader() -> None:
    """Every file of one to three lines drawn from eleven fragments, ending with an LF or not,
    with a leading byte-order mark or not (5,334 distinct files): the verdicts give exactly the
    records, malformed lines and counts `parse_ledger_lines` gives, number every line once, and
    report the mark. A file whose only bytes are a mark has no line."""
    record = _line(_session())
    fragments = [
        record,
        b"",
        b" \t\r",
        b"\x0c",
        b"not json",
        b"[]",
        _line({**_session(), "v": 2}),
        _line({**_session(), "extra": 1}),
        _BOM + record,
        record + b"\r",
        b'{"v": 1}',
    ]
    files = [
        bom + b"\n".join(parts) + end
        for size in range(1, 4)
        for parts in itertools.product(fragments, repeat=size)
        for end in (b"\n", b"")
        for bom in (b"", _BOM)
    ]

    verdicts = {data: team_file_lines(data).lines for data in files}
    disagree = [
        data
        for data, lines in verdicts.items()
        if _verdicts_as_ledger_counts(lines)
        != (
            (read := parse_ledger_lines(data)).lines,
            read.malformed_lines,
            read.unknown_version,
            read.unknown_shape,
        )
    ]
    misnumbered = [
        data
        for data, lines in verdicts.items()
        if [verdict.number for verdict in lines] != list(range(1, len(lines) + 1))
    ]

    assert len(verdicts) == 5334
    assert disagree == []
    assert misnumbered == []
    assert [team_file_lines(data).bom for data in (_BOM + record, record)] == [
        True,
        False,
    ]
    assert team_file_lines(_BOM).lines == () and team_file_lines(b"").lines == ()


# --- the date rules -----------------------------------------------------------------------------


def test_an_at_names_a_real_time_by_its_fields_on_every_python() -> None:
    """An `at` of the gate's shape at hour 24 (which `datetime.fromisoformat` reads as the next
    day's midnight from Python 3.14 on), minute 60, second 60 or on 30 February names no real
    time. Controls: the last second of a day, with a fraction to the nanosecond, names one; an
    `at` equal to the limit is not after it, and one a nanosecond later is."""
    limit = datetime.datetime(2027, 1, 1, tzinfo=datetime.UTC)
    unreal = [
        "2026-12-13T24:00:00Z",
        "2026-12-31T24:00:00Z",
        "2026-12-13T23:60:00Z",
        "2026-12-13T23:59:60Z",
        "2026-02-30T10:00:00Z",
    ]
    real = ["2026-12-13T23:59:59Z", "2026-12-13T23:59:59.999999999+00:00"]
    at_limit = "2027-01-01T00:00:00Z"
    after = "2027-01-01T00:00:00.000000001Z"

    unreal_problems = [date_problems(_session(at), limit) for at in unreal]
    real_problems = [date_problems(_session(at), limit) for at in real]

    assert unreal_problems == [(DateProblem.AT_NOT_A_TIME,)] * len(unreal)
    assert real_problems == [()] * len(real)
    assert date_problems(_session(at_limit, "2027-01-01"), limit) == ()
    assert date_problems(_session(after, "2027-01-01"), limit) == (
        DateProblem.AT_AFTER_LIMIT,
    )


def test_a_fraction_of_a_second_in_an_at_counts_at_its_place_value() -> None:
    """A fraction shorter than nine digits counts at its place value: `.5` is half a second,
    not 5 nanoseconds. So `00:00:05.5`, written with one, two or nine digits, is after a limit
    a microsecond short of half a second past 00:00:05, and not after the limit at that half
    second, which it equals."""
    short = datetime.datetime(2027, 1, 1, 0, 0, 5, 499_999, tzinfo=datetime.UTC)
    equal = datetime.datetime(2027, 1, 1, 0, 0, 5, 500_000, tzinfo=datetime.UTC)
    halves = [
        "2027-01-01T00:00:05.5Z",
        "2027-01-01T00:00:05.50Z",
        "2027-01-01T00:00:05.500000000+00:00",
    ]

    after_short = [date_problems(_session(at, "2027-01-01"), short) for at in halves]
    after_equal = [date_problems(_session(at, "2027-01-01"), equal) for at in halves]

    assert after_short == [(DateProblem.AT_AFTER_LIMIT,)] * len(halves)
    assert after_equal == [()] * len(halves)


# --- this repository shares nothing -------------------------------------------------------------

_TEAM_USAGE = (".ai", "team-usage")
_KIT_USAGE = (".ai", "kit-usage.toml")


@dataclass(frozen=True)
class _Tracked:
    """How many paths git tracks in a repository, and those that would make it share."""

    paths: int
    sharing: tuple[str, ...]


def _holds_share_true(path: Path) -> bool:
    """Whether the file parses as TOML whose top-level `share` is the boolean true."""
    try:
        return tomllib.loads(path.read_bytes().decode("utf-8")).get("share") is True
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return False


def _shares(relative: str, root: Path) -> bool:
    """A path under `.ai/team-usage/` (or that path itself), or a `.ai/kit-usage.toml` holding
    `share = true`, at any depth: stricter than the opt-in, which also needs a `.git` entry."""
    parts = PurePosixPath(relative).parts
    in_team_folder = any(
        parts[index : index + 2] == _TEAM_USAGE for index in range(len(parts))
    )
    return in_team_folder or (
        parts[-2:] == _KIT_USAGE and _holds_share_true(root / relative)
    )


def _tracked_sharing(root: Path) -> _Tracked:
    listed = _git(root, "ls-files", "-z")
    assert listed.returncode == 0, (
        f"git ls-files could not list what is tracked: {listed.stderr.strip()}"
    )
    paths = [path for path in listed.stdout.split("\0") if path]
    return _Tracked(len(paths), tuple(path for path in paths if _shares(path, root)))


NESTED = "nested"
# What the planted repository tracks that would make it share, in `git ls-files` order: at its
# top and one folder down.
PLANTED_SHARING = (
    ".ai/kit-usage.toml",
    TEAM_FILE,
    f"{NESTED}/.ai/kit-usage.toml",
    f"{NESTED}/{TEAM_FILE}",
)


def _planted_pair(root: Path) -> tuple[Path, Path]:
    """A repository tracking a team file and an opt-in, at its top and one folder down, and
    its negative twin: the same team files on disk but never added, and tracked opt-in files
    holding `share = false`."""
    planted = _repo(root / "planted")
    quiet = _repo(root / "quiet")
    for folder in (planted, planted / NESTED, quiet, quiet / NESTED):
        _write(folder / TEAM_FILE, "{}\n")
    for folder in (planted, planted / NESTED):
        _opt_in(folder)
    for folder in (quiet, quiet / NESTED):
        _opt_in(folder, "share = false\n")
    for repo in (planted, quiet):
        _write(repo / "README.md", "sample\n")
    assert _git(planted, "add", "--", ".").returncode == 0
    added = _git(
        quiet,
        "add",
        "--",
        "README.md",
        ".ai/kit-usage.toml",
        f"{NESTED}/.ai/kit-usage.toml",
    )
    assert added.returncode == 0
    return planted, quiet


def test_the_never_shares_check_reports_a_tracked_team_file_and_a_tracked_opt_in(
    tmp_path: Path,
) -> None:
    planted, quiet = _planted_pair(tmp_path)

    assert _tracked_sharing(planted) == _Tracked(5, PLANTED_SHARING)
    assert _tracked_sharing(quiet) == _Tracked(3, ())


@pytest.mark.whole_surface
def test_this_repository_tracks_no_team_file_and_no_file_that_opts_in(
    tmp_path: Path,
) -> None:
    planted, _ = _planted_pair(tmp_path)
    assert _tracked_sharing(planted).sharing == PLANTED_SHARING
    top = _git(REPO_ROOT, "rev-parse", "--show-toplevel")
    assert top.returncode == 0, (
        "the checkout is no git repository, so what it tracks cannot be read: "
        f"could not measure, never a pass ({top.stderr.strip()})"
    )
    assert Path(top.stdout.strip()).resolve() == REPO_ROOT

    tracked = _tracked_sharing(REPO_ROOT)

    assert tracked.paths > 0, "git listed no tracked path, so nothing was checked"
    assert tracked.sharing == ()
