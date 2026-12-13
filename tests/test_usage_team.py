"""The rules a team's shared kit-usage records follow (`usage_team`): whether a folder opts in,
which repository a run's records go to, and that this repository itself shares nothing.

Every case runs on real temporary folders and the real `git`. The team repositories are copies of
the three-service fixture (`copy_three_service`) turned into the parent layout (`parent_layout`),
the specs layout (`to_specs_layout`) or the old layout (`to_old_layout`). Each case that finds no
candidate has a twin, in the same test, that finds its one candidate, so an empty answer is the
rule's and not a fixture that finds nothing. Git reads a global config of this module's own and
no system config, so a developer's excludes, hooks or identity cannot decide a case.
"""

from __future__ import annotations

import shutil
import stat
import subprocess
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest
from test_service_index import parent_layout
from test_spec_check import (
    MAP_FILE,
    copy_three_service,
    git_init,
    to_old_layout,
    to_specs_layout,
)
from test_usage_ledger import _NOT_ROOT  # pyright: ignore[reportPrivateUsage]

from lemmi_ai_kit.spec_tables import CouldNotMeasure, read_team_map_table
from lemmi_ai_kit.usage_report import read_mandated
from lemmi_ai_kit.usage_team import (
    NOT_A_BOOLEAN,
    OptIn,
    TeamCandidates,
    kit_usage_path,
    read_opt_in,
    team_candidates,
)
from lemmi_ai_kit.workspace import find_team_map

REPO_ROOT = Path(__file__).resolve().parents[1]
OPTS_IN = "share = true\n"
MAP_END = "<!-- lemmi-ai-kit:end team-map"
TEAM_FILE = ".ai/team-usage/2026-12/20261213T101010Z-close-0123abcd.jsonl"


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
    folders = [absent, broken, mandated, true, false, text, number, plain, inner]
    folders += [folder_in_place, marked]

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
    ]
    assert not [mark for mark in ("/", "\\", tmp_path.name) if mark in NOT_A_BOOLEAN]
    # A file the opt-in skips silently is one the table's mandated part names.
    unnamed = [
        folder.name
        for folder in (broken, folder_in_place, marked)
        if not read_mandated(folder).problem
    ]
    assert unnamed == []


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


def _planted_pair(root: Path) -> tuple[Path, Path]:
    """A repository tracking a team file and an opt-in, and its negative twin: the same team
    file on disk but never added, and a tracked opt-in file holding `share = false`."""
    planted = _repo(root / "planted")
    _write(planted / TEAM_FILE, "{}\n")
    _opt_in(planted)
    _write(planted / "README.md", "sample\n")
    assert _git(planted, "add", "--", ".").returncode == 0
    quiet = _repo(root / "quiet")
    _write(quiet / TEAM_FILE, "{}\n")
    _opt_in(quiet, "share = false\n")
    _write(quiet / "README.md", "sample\n")
    added = _git(quiet, "add", "--", "README.md", ".ai/kit-usage.toml")
    assert added.returncode == 0
    return planted, quiet


def test_the_never_shares_check_reports_a_tracked_team_file_and_a_tracked_opt_in(
    tmp_path: Path,
) -> None:
    planted, quiet = _planted_pair(tmp_path)

    assert _tracked_sharing(planted) == _Tracked(3, (".ai/kit-usage.toml", TEAM_FILE))
    assert _tracked_sharing(quiet) == _Tracked(2, ())


def test_this_repository_tracks_no_team_file_and_no_file_that_opts_in(
    tmp_path: Path,
) -> None:
    planted, _ = _planted_pair(tmp_path)
    assert _tracked_sharing(planted).sharing == (".ai/kit-usage.toml", TEAM_FILE)
    top = _git(REPO_ROOT, "rev-parse", "--show-toplevel")
    assert top.returncode == 0, (
        "the checkout is no git repository, so what it tracks cannot be read: "
        f"could not measure, never a pass ({top.stderr.strip()})"
    )
    assert Path(top.stdout.strip()).resolve() == REPO_ROOT

    tracked = _tracked_sharing(REPO_ROOT)

    assert tracked.paths > 0, "git listed no tracked path, so nothing was checked"
    assert tracked.sharing == ()
