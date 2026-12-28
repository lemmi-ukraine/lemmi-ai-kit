"""The kit-project resolver (`workspace.kit_project`): the folder whose `.ai/` a session's lessons
and usage belong in. With `T` the git top of the folder asked about: (1) the nearest folder from it
up to `T` that holds `.ai/`; (2) for a `T` the team map at its parent lists as a service, the map's
tracked location, the team project; (3) otherwise `checks.find_project_root`.

WHAT KEEPS IT HONEST. Every case calls the real function on real temporary folders: copies of the
three-service fixture turned into the parent or the specs layout as tests/test_spec_check.py turns
them, a monorepo root and a lone repository, each with a real `git init`. The rule-2 case of the
specs layout has a control beside it, the answer `find_project_root` alone gives there, so the
case cannot pass by rule 3; an `.ai/` above every git top holds rule 1 to its bound, and two
team repositories side by side hold rule 2 to judging every map. The planted folders come from one function, `plant_kit_projects`, each
layout in a folder of its own so no map of one layout is near another, and it returns each folder
with the answer it must give: the standalone copies of the rule are held to the same folders.
Each copy is loaded from its own file, as it runs, and asked about those folders and about the maps
the kit refuses (`plant_refused_maps`) beside `kit_project`, a could not measure included; the eight
blocks are compared byte for byte, and the files found holding one are compared to the eight
recorded, so a scan that finds none fails.
"""

from __future__ import annotations

import datetime
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest
from test_spec_check import (
    CHILDREN,
    MAP_FILE,
    TEAM_MAP_BEGIN,
    TEAM_MAP_END,
    THREE_SERVICE,
    copy_three_service,
    git_init,
    parent_layout,
    to_specs_layout,
)

from lemmi_ai_kit.checks import find_project_root
from lemmi_ai_kit.spec_tables import CouldNotMeasure, read_team_map_table
from lemmi_ai_kit.workspace import (
    MAP_BYTES,
    KitProject,
    find_team_map,
    kit_project,
    resolve_kit_project,
    usage_project,
)

# The planted folders, by what each is (team-project-collaboration#TC-43 to #TC-47, #TC-137,
# #TC-138, #TC-173 and #TC-175, in that order).
PARENT_SERVICE = "a listed service's subfolder, parent layout"
OWN_KIT_SERVICE = "a listed service with its own .ai/, parent layout"
MONOREPO_FOLDER = "a monorepo service folder with no .ai/"
MONOREPO_OWN_KIT = "a monorepo service folder with its own .ai/"
UNLISTED_REPOSITORY = "a repository no team map lists"
SPECS_SERVICE = "a listed service's subfolder, specs layout"
SPECS_UNLISTED = "an unlisted repository beside the specs repository"
SPECS_UNDER_KIT = "a listed service's subfolder, specs layout under an .ai/ folder"
FIRST_OF_TWO_TEAMS = "a service the first of two team maps side by side lists"
SECOND_OF_TWO_TEAMS = "a service the second of two team maps side by side lists"
NEITHER_OF_TWO_TEAMS = "a repository neither of two team maps side by side lists"
BESIDE_A_TEAM_FOLDER = (
    "a repository beside a parent-layout team folder whose map names it"
)
# A service whose `.git` is a file, and linked worktrees: git's own files are read, never git.
GIT_FILE_SERVICE = "a listed service whose .git is a file, specs layout"
WORKTREE_INSIDE = "a linked worktree inside a listed service, specs layout"
WORKTREE_BESIDE = "a linked worktree beside its listed service, specs layout"
WORKTREE_RELATIVE = "a linked worktree whose .git file names a relative path"
WORKTREE_OWN_KIT = "a linked worktree beside a listed service with its own .ai/"
WORKTREE_IN_OWN_KIT = "a linked worktree inside a listed service with its own .ai/"
WORKTREE_OF_GIT_FILE = "a linked worktree of a service whose .git is a file"
WORKTREE_OF_BARE = "a linked worktree of a bare repository"
WORKTREE_OF_INNER_BARE = "a linked worktree of a bare repository in a listed service"
WORKTREE_MAIN_GONE = "a linked worktree whose main folder is gone"
GIT_FILE_JUNK = "a repository whose .git file names no path"
# kit-project-local-only#TC-05, and a first row of #TC-01 in a layout of its own: a kit folder that
# holds only working files is passed over.
PARENT_WORKING_ONLY = (
    "a listed service whose .ai/ holds only tmp and tasks, parent layout"
)
WORKTREE_OF_WORKING_ONLY = (
    "a linked worktree beside a listed service whose .ai/ holds only tasks"
)
MONOREPO_WORKING_ONLY = "a monorepo service folder whose .ai/ holds only tmp"


@dataclass(frozen=True)
class Planted:
    """One planted folder: the folder the resolver is asked about, and the answer it must give."""

    asked: Path
    answer: Path | None


def _repository(folder: Path) -> Path:
    """A real git repository at `folder`."""
    folder.mkdir(parents=True)
    git_init(folder)
    return folder


def _git(folder: Path, *args: str) -> None:
    """Run git in `folder` with an identity of its own; fail loudly if git cannot."""
    identity = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid")
    done = subprocess.run(
        ["git", "-C", str(folder), *identity, "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, (args, done.stderr)


def linked_worktree(repository: Path, folder: Path) -> Path:
    """A real linked worktree of `repository` at `folder`, made by `git worktree add`. Returns
    `folder`, whose `.git` is a file, with no `.ai/`."""
    _git(repository, "worktree", "add", "-q", "--detach", str(folder))
    assert (folder / ".git").is_file() and not (folder / ".ai").exists()
    return folder


def _monorepo(folder: Path, *, web_kit: bool) -> Path:
    """A monorepo at `folder`: a repository holding `.ai/` and the service folder `apps/web`,
    which holds `.ai/` of its own when `web_kit`."""
    root = _repository(folder)
    (root / ".ai").mkdir()
    (root / "apps" / "web" / "src").mkdir(parents=True)
    if web_kit:
        (root / "apps" / "web" / ".ai").mkdir()
    return root


def team_layout(root: Path) -> Path:
    """The three-service fixture under `root` in the parent layout; returns the team folder, a
    repository holding the map file, which lists `orders`, `billing`, `shipping` and `payments`,
    each a repository inside it with no `.ai/`. The other test files build "the layout of
    team-project-collaboration#TC-43" with it."""
    team = parent_layout(copy_three_service(root.resolve()))
    assert not (team / "orders" / ".ai").exists(), "the fixture's orders holds .ai/"
    return team


def specs_team_layout(root: Path) -> Path:
    """The three-service fixture under `root` in the specs layout; returns the workspace
    folder, no repository and with no `.ai/`, which holds the specs repository `specs` (the
    map file, listing the four services) and the services, none with `.ai/`. There
    `checks.find_project_root(<ws>/orders)` answers `orders`, so only rule 2 picks `specs`."""
    ws = copy_three_service(root.resolve())
    to_specs_layout(ws)
    assert not (ws / ".ai").exists(), "the specs layout's workspace folder holds .ai/"
    return ws


def _listing_only(services: Sequence[str]) -> str:
    """The fixture's map file with only the table rows of `services` kept."""
    lines = (
        (THREE_SERVICE / MAP_FILE).read_text(encoding="utf-8").splitlines(keepends=True)
    )
    kept = [
        line
        for line in lines
        if not line.startswith("| ")
        or line.startswith("| Service ")
        or line.split("|")[1].strip() in services
    ]
    assert len(lines) - len(kept) == 4 - len(services), "a service row was not dropped"
    return "".join(kept)


def team_repository(folder: Path, services: Sequence[str]) -> Path:
    """A repository at `folder` whose map file lists `services` alone, and nothing else: none
    of the services is cloned anywhere."""
    repository = _repository(folder)
    (repository / MAP_FILE).parent.mkdir()
    (repository / MAP_FILE).write_bytes(_listing_only(services).encode("utf-8"))
    return repository


def two_teams_layout(root: Path, *, third: bool = False) -> Path:
    """A folder at `root` holding two team repositories side by side, `alpha` (its map lists
    `orders`) and `beta` (its map lists `billing`), and the repositories `orders`, `billing`
    and `notes`, none with `.ai/`; with `third`, also `gamma`, whose map lists `orders` too.
    Returns the folder."""
    folder = root.resolve()
    team_repository(folder / "alpha", ["orders"])
    team_repository(folder / "beta", ["billing"])
    if third:
        team_repository(folder / "gamma", ["orders"])
    for name in ("orders", "billing", "notes"):
        _repository(folder / name)
    return folder


def team_folder_inside(parent: Path) -> Path:
    """A parent-layout team folder at `<parent>/team`: the three-service fixture, a repository
    holding the map file, which lists `orders`, `billing`, `shipping` and `payments`, each a
    repository inside `team`. Its map counts at `team`, never at `parent`: its services sit
    inside its own folder. Returns the team folder."""
    team = parent.resolve() / "team"
    shutil.copytree(THREE_SERVICE, team)
    for name in CHILDREN:
        git_init(team / name)
    return parent_layout(team)


def plant_kit_folder(folder: Path, entries: Sequence[str]) -> Path:
    """`folder/.ai/` made, holding `entries`: an empty file for a name with a dot in it (such as
    `.DS_Store`, which macOS writes when the folder is opened in Finder), else an empty folder.
    Returns the kit folder."""
    kit = folder / ".ai"
    kit.mkdir()
    for name in entries:
        if "." in name:
            (kit / name).write_bytes(b"")
        else:
            (kit / name).mkdir()
    return kit


def plant_worktrees(root: Path) -> dict[str, Planted]:
    """The specs layout under `root` with linked worktrees and `.git` files, each with its answer:

    - `shipping`, its git folder moved out of it, so that its `.git` is a file as a submodule's
      is: `specs` (rule 2 takes a repository of either kind); a worktree of it answers itself,
      since its git folder names no main folder;
    - `orders`: a worktree inside it and one beside it both answer `specs`, as `orders` does, and
      so does one whose `.git` file names its git folder by a relative path, as
      `git worktree add --relative-paths` writes it;
    - `billing`, which holds an uncommitted `.ai/` and so is its own kit project: a worktree
      beside it answers itself and one inside it answers `billing` (rule 3), never `specs`;
    - a worktree of a bare repository, one of a bare repository inside `orders`, a listed service,
      and one of `payments`, whose main folder was then renamed: each answers itself;
    - a repository whose `.git` file holds bytes that are no path: itself, with nothing raised.
    """
    ws = specs_team_layout(root)
    orders, billing = ws / "orders", ws / "billing"
    shipping, payments = ws / "shipping", ws / "payments"
    for service in (orders, billing, shipping, payments):
        _git(service, "commit", "-q", "--allow-empty", "-m", "first")
    _git(shipping, "init", "-q", "--separate-git-dir", str(root / "git-of-shipping"))
    assert (shipping / ".git").is_file()
    (billing / ".ai").mkdir()
    bare = ws / "bare.git"
    _git(ws, "clone", "-q", "--bare", str(orders), str(bare))
    inner = orders / ".bare"
    _git(ws, "clone", "-q", "--bare", str(orders), str(inner))
    relative = linked_worktree(orders, ws / "orders-relative")
    pointer = relative / ".git"
    admin = pointer.read_text(encoding="utf-8").removeprefix("gitdir: ").rstrip("\n")
    pointer.write_text(
        f"gitdir: {Path(os.path.relpath(admin, relative)).as_posix()}\n",
        encoding="utf-8",
        newline="\n",
    )
    gone = linked_worktree(payments, ws / "payments-fix")
    payments.rename(ws / "payments-moved")
    junk = ws / "junk"
    junk.mkdir()
    (junk / ".git").write_bytes(b"gitdir: \x00\xff\n")
    alone = {
        WORKTREE_OWN_KIT: linked_worktree(billing, ws / "billing-fix"),
        WORKTREE_OF_GIT_FILE: linked_worktree(shipping, ws / "shipping-fix"),
        WORKTREE_OF_BARE: linked_worktree(bare, ws / "bare-fix"),
        WORKTREE_OF_INNER_BARE: linked_worktree(inner, orders / "main"),
        WORKTREE_MAIN_GONE: gone,
        GIT_FILE_JUNK: junk,
    }
    inside = Path(".claude") / "worktrees" / "fix"
    return {
        GIT_FILE_SERVICE: Planted(shipping, ws / "specs"),
        WORKTREE_INSIDE: Planted(
            linked_worktree(orders, orders / inside), ws / "specs"
        ),
        WORKTREE_BESIDE: Planted(
            linked_worktree(orders, ws / "orders-fix"), ws / "specs"
        ),
        WORKTREE_RELATIVE: Planted(relative, ws / "specs"),
        WORKTREE_IN_OWN_KIT: Planted(
            linked_worktree(billing, billing / inside), billing
        ),
        **{name: Planted(folder, folder) for name, folder in alone.items()},
    }


def plant_kit_projects(root: Path) -> dict[str, Planted]:
    """Every planted folder of the resolver's cases under `root`, by what it is, each with its
    answer:

    - the parent layout (the team folder, a repository holding the map file, with the services
      inside it): `orders/src` answers the team folder (rule 2); a second copy whose `orders`
      holds `.ai/` answers `orders` (rule 1);
    - a monorepo root holding `.ai/`: `apps/web` answers the root (rule 1), and in a second
      monorepo whose `apps/web` holds `.ai/`, `apps/web` itself (rule 1);
    - a lone repository: what `checks.find_project_root` answers (rule 3);
    - the specs layout (the workspace folder, no repository and no `.ai/`, holding the specs
      repository `specs` with the map file): `orders/src` answers `specs` (rule 2), and the
      repository `scratch` the map does not list answers itself (rule 3); a second copy with
      `.ai/` in the workspace folder, above every git top, still answers `specs` (rule 1 stops
      at the git top);
    - two team repositories side by side (`two_teams_layout`): `orders` answers `alpha`,
      `billing` answers `beta` (rule 2 judges every map there), `notes` what
      `checks.find_project_root` answers (rule 3);
    - a repository `orders` beside a parent-layout team folder (`team_folder_inside`) whose
      map lists an `orders` inside `team`: what `checks.find_project_root` answers (rule 3),
      since that map does not count at their parent;
    - a kit folder of working files only, passed over (kit-project-local-only): in the parent
      layout `orders` with `.ai/tmp` and `.ai/tasks` answers the team folder (rule 2), a linked
      worktree beside a listed `orders` whose `.ai/` holds only `tasks` answers `specs` (rule 2,
      by its main folder), and in a monorepo `apps/web` with only `.ai/tmp` answers the root
      (rule 1);
    - the linked worktrees and `.git` files of `plant_worktrees`.
    """
    root = root.resolve()
    team = team_layout(root / "parent")
    own = team_layout(root / "own-kit")
    (own / "orders" / ".ai").mkdir()
    shop = _monorepo(root / "monorepo" / "shop", web_kit=False)
    shop_own = _monorepo(root / "monorepo-own-kit" / "shop", web_kit=True)
    lone = _repository(root / "lone" / "notes")
    ws = specs_team_layout(root / "specs")
    scratch = _repository(ws / "scratch")
    under = specs_team_layout(root / "specs-under-kit")
    (under / ".ai").mkdir()
    two = two_teams_layout(root / "two-teams")
    beside = root / "beside-a-team"
    team_folder_inside(beside)
    namesake = _repository(beside / "orders")
    working = team_layout(root / "working-only")
    plant_kit_folder(working / "orders", ("tmp", "tasks"))
    shop_working = _monorepo(root / "monorepo-working" / "shop", web_kit=False)
    plant_kit_folder(shop_working / "apps" / "web", ("tmp",))
    ws_working = specs_team_layout(root / "worktree-working")
    orders_working = ws_working / "orders"
    _git(orders_working, "commit", "-q", "--allow-empty", "-m", "first")
    plant_kit_folder(orders_working, ("tasks",))
    beside_working = linked_worktree(orders_working, ws_working / "orders-fix")
    return {
        PARENT_SERVICE: Planted(team / "orders" / "src", team),
        OWN_KIT_SERVICE: Planted(own / "orders", own / "orders"),
        MONOREPO_FOLDER: Planted(shop / "apps" / "web", shop),
        MONOREPO_OWN_KIT: Planted(shop_own / "apps" / "web", shop_own / "apps" / "web"),
        UNLISTED_REPOSITORY: Planted(lone, find_project_root(lone)),
        SPECS_SERVICE: Planted(ws / "orders" / "src", ws / "specs"),
        SPECS_UNLISTED: Planted(scratch, scratch),
        SPECS_UNDER_KIT: Planted(under / "orders" / "src", under / "specs"),
        FIRST_OF_TWO_TEAMS: Planted(two / "orders", two / "alpha"),
        SECOND_OF_TWO_TEAMS: Planted(two / "billing", two / "beta"),
        NEITHER_OF_TWO_TEAMS: Planted(two / "notes", find_project_root(two / "notes")),
        BESIDE_A_TEAM_FOLDER: Planted(namesake, find_project_root(namesake)),
        PARENT_WORKING_ONLY: Planted(working / "orders" / "src", working),
        WORKTREE_OF_WORKING_ONLY: Planted(beside_working, ws_working / "specs"),
        MONOREPO_WORKING_ONLY: Planted(shop_working / "apps" / "web", shop_working),
        **plant_worktrees(root / "worktrees"),
    }


@pytest.fixture(scope="module", autouse=True)
def no_ambient_git() -> Iterator[None]:
    """Process state git reads, for the whole module and before any folder is planted: no global or
    system configuration and none of the developer's own git variables, so a setting such as
    `safe.bareRepository`, a hooks folder or an exported `GIT_DIR` decides no case."""
    with pytest.MonkeyPatch.context() as patch:
        for name in [name for name in os.environ if name.startswith("GIT_")]:
            patch.delenv(name)
        patch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
        patch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        yield


@pytest.fixture(scope="module")
def planted(tmp_path_factory: pytest.TempPathFactory) -> Mapping[str, Planted]:
    """The planted folders, built once for the module: no case here writes to them."""
    return plant_kit_projects(tmp_path_factory.mktemp("kit-projects"))


def _answers(
    planted: Mapping[str, Planted], name: str
) -> tuple[Path | None, Path | None]:
    """What `kit_project` answers for the planted folder `name`, and what it must answer."""
    case = planted[name]
    return kit_project(case.asked), case.answer


def test_a_listed_services_folder_resolves_to_the_team_folder(
    planted: Mapping[str, Planted],
) -> None:
    """team-project-collaboration#TC-43: the parent layout, `orders` with no `.ai/`, listed by the
    map; asked about `<team>/orders/src`, the answer is the team folder, the tracked location."""
    case = planted[PARENT_SERVICE]
    answer, expected = _answers(planted, PARENT_SERVICE)

    assert not (case.asked.parent / ".ai").exists()
    assert expected == case.asked.parent.parent
    assert answer == expected


def test_a_listed_service_with_its_own_kit_folder_is_its_own_kit_project(
    planted: Mapping[str, Planted],
) -> None:
    """team-project-collaboration#TC-44: the layout of #TC-43, with `orders/.ai/`: the service is its own kit
    project, though the map lists it."""
    answer, expected = _answers(planted, OWN_KIT_SERVICE)

    assert expected is not None and expected.name == "orders"
    assert answer == expected


def test_a_monorepo_service_folder_resolves_to_the_repository_root(
    planted: Mapping[str, Planted],
) -> None:
    """team-project-collaboration#TC-45: a monorepo root with `.ai/`, `apps/web` with none: the
    root."""
    answer, expected = _answers(planted, MONOREPO_FOLDER)

    assert expected is not None and (expected / ".ai").is_dir()
    assert answer == expected


def test_a_monorepo_service_folder_with_its_own_kit_folder_is_its_own_kit_project(
    planted: Mapping[str, Planted],
) -> None:
    """team-project-collaboration#TC-46: the monorepo of #TC-45, with `apps/web/.ai/`: the nearest `.ai/` up to
    the git top is `apps/web`'s own."""
    answer, expected = _answers(planted, MONOREPO_OWN_KIT)

    assert expected == planted[MONOREPO_OWN_KIT].asked
    assert answer == expected


def test_a_repository_no_team_map_lists_resolves_as_find_project_root_does(
    planted: Mapping[str, Planted],
) -> None:
    """team-project-collaboration#TC-47: a lone repository: the answer equals
    `checks.find_project_root`'s."""
    answer, expected = _answers(planted, UNLISTED_REPOSITORY)

    assert expected is not None
    assert answer == expected


def test_a_listed_services_folder_in_the_specs_layout_resolves_to_the_specs_repository(
    planted: Mapping[str, Planted],
) -> None:
    """team-project-collaboration#TC-137: the specs layout, `<ws>` holding no `.ai/`; asked about
    `<ws>/orders/src`, the answer is `<ws>/specs`. Control: `checks.find_project_root` alone
    answers `<ws>/orders`, the service."""
    case = planted[SPECS_SERVICE]
    ws = case.asked.parent.parent

    assert not (ws / ".ai").exists()
    assert find_project_root(case.asked) == ws / "orders"
    assert _answers(planted, SPECS_SERVICE) == (ws / "specs", case.answer)


def test_an_unlisted_repository_beside_the_specs_repository_is_its_own_kit_project(
    planted: Mapping[str, Planted],
) -> None:
    """team-project-collaboration#TC-138: the layout of #TC-137, plus the repository `scratch` the map does not
    list: the answer is `<ws>/scratch`."""
    answer, expected = _answers(planted, SPECS_UNLISTED)

    assert expected is not None and expected.name == "scratch"
    assert answer == expected


def test_an_ai_folder_above_the_git_top_does_not_take_a_listed_services_folder(
    planted: Mapping[str, Planted],
) -> None:
    """team-project-collaboration#TC-173: the layout of #TC-137 plus `.ai/` in the workspace folder,
    above every git top; asked about `<ws>/orders/src`, the answer is `<ws>/specs`, not `<ws>`: rule
    1 looks no higher than `orders`' git top. Control: `find_project_root` answers `<ws>`."""
    case = planted[SPECS_UNDER_KIT]
    ws = case.asked.parent.parent

    assert (ws / ".ai").is_dir()
    assert find_project_root(case.asked) == ws
    assert _answers(planted, SPECS_UNDER_KIT) == (ws / "specs", case.answer)


def test_two_team_repositories_side_by_side_each_serve_the_services_they_list(
    planted: Mapping[str, Planted], tmp_path: Path
) -> None:
    """team-project-collaboration#TC-175: `alpha` (its map lists `orders`) and `beta` (its map lists
    `billing`) side by side: `orders` answers `alpha`, `billing` answers `beta`, and `notes`, which
    neither lists, what `checks.find_project_root` answers. With a third map, `gamma`'s, that also
    lists `orders`, `kit_project(orders)` stops with could not measure naming both maps, while
    `billing` still answers `beta`. Further run: a repository `orders` beside a parent-layout
    team folder `team` whose map lists an `orders` inside `team` gets rule 3's answer, itself,
    not `team`: that map does not count at their parent. And the same with `team`'s map refused
    by the kit (its end marker removed) and the parent holding `.ai/`, a sign of a team: still
    rule 3's answer, since that map's names, read leniently, sit inside `team`, so its refusal
    stops nothing."""
    answers = [
        _answers(planted, name)
        for name in (FIRST_OF_TWO_TEAMS, SECOND_OF_TWO_TEAMS, NEITHER_OF_TWO_TEAMS)
    ]
    two = planted[FIRST_OF_TWO_TEAMS].asked.parent

    assert [expected for _, expected in answers] == [
        two / "alpha",
        two / "beta",
        two / "notes",
    ]
    assert [answer for answer, _ in answers] == [expected for _, expected in answers]

    three = two_teams_layout(tmp_path / "three", third=True)
    with pytest.raises(CouldNotMeasure) as stopped:
        kit_project(three / "orders")

    named = [three / "alpha" / MAP_FILE, three / "gamma" / MAP_FILE]
    assert list(stopped.value.paths) == named
    assert all(
        path.relative_to(three).as_posix() in stopped.value.what for path in named
    )
    assert kit_project(three / "billing") == three / "beta"
    shutil.rmtree(three / "gamma")
    assert kit_project(three / "orders") == three / "alpha"

    namesake = planted[BESIDE_A_TEAM_FOLDER].asked
    team = namesake.parent / "team"
    assert (team / "orders" / ".git").exists() and (team / MAP_FILE).is_file()
    assert _answers(planted, BESIDE_A_TEAM_FOLDER) == (namesake, namesake)

    shows = tmp_path / "shows-a-team"
    team_map = team_folder_inside(shows) / MAP_FILE
    beside = _repository(shows / "orders")
    (shows / ".ai").mkdir()
    end = b"<!-- lemmi-ai-kit:end team-map -->"
    data = team_map.read_bytes()
    assert data.count(end) == 1
    team_map.write_bytes(data.replace(end, b""))
    with pytest.raises(CouldNotMeasure):
        find_team_map(team_map.parent.parent)
    assert find_project_root(beside) == shows.resolve()
    assert kit_project(beside) == shows.resolve()


def test_a_linked_worktree_of_a_listed_service_resolves_to_the_services_team_project(
    planted: Mapping[str, Planted],
) -> None:
    """The specs layout, where only the team map leads from a service to `specs`: a session in a
    linked worktree of `orders`, inside it or beside it, its git folder named by an absolute or a
    relative path, belongs to the project a session in `orders` does, and the answer names
    `orders` as the service. Control: `find_project_root` alone answers the worktree."""
    for name in (WORKTREE_INSIDE, WORKTREE_BESIDE, WORKTREE_RELATIVE):
        case = planted[name]
        assert case.answer is not None and case.answer.name == "specs"
        assert find_project_root(case.asked) == case.asked
        assert resolve_kit_project(case.asked) == KitProject(case.answer, "orders")
        assert kit_project(case.answer.parent / "orders") == case.answer


def test_a_worktree_that_leads_to_no_listed_main_folder_answers_as_before(
    planted: Mapping[str, Planted],
) -> None:
    """Beside the worktrees that lead to `specs`: one of a service that is its own kit project, one
    of a repository whose git folder is not a `.git` in its main folder (moved out, or bare, a bare
    one that a listed service's folder holds included), one whose main folder is gone, and a
    `.git` file that names no path. Each answers what
    `checks.find_project_root` does, and none raises."""
    names = (
        WORKTREE_OWN_KIT,
        WORKTREE_IN_OWN_KIT,
        WORKTREE_OF_GIT_FILE,
        WORKTREE_OF_BARE,
        WORKTREE_OF_INNER_BARE,
        WORKTREE_MAIN_GONE,
        GIT_FILE_JUNK,
    )
    expected = {name: planted[name].answer for name in names}

    assert expected == {name: find_project_root(planted[name].asked) for name in names}
    assert {name: kit_project(planted[name].asked) for name in names} == expected
    assert _answers(planted, GIT_FILE_SERVICE)[0] == planted[GIT_FILE_SERVICE].answer


# --- a bare repository, read as git reads it ------------------------------------------------------

# The end of a repository's configuration, after an open `[core]` section, and whether git takes the
# repository for bare.
_BARE_FORMS = {
    "as git writes it": ("\tbare = true", True),
    "on the line of its section": ("[core] bare = true", True),
    "a number": ("\tbare = 2", True),
    "the key alone": ("\tbare", True),
    "false": ("\tbare = false", False),
    "a later line says false": ("\tbare = true\n[core]\n\tbare = false", False),
    "of another section": ("[other]\n\tbare = true", False),
    "a file it includes says true": (
        "\tbare = false\n[include]\n\tpath = included",
        False,
    ),
    "more than 64 KiB before it": (
        '[branch "b"]\n\tmerge = refs/heads/b\n' * 2000 + "[core]\n\tbare = true",
        True,
    ),
}


def _unlisted_with_a_worktree(tmp_path: Path) -> tuple[Path, Path]:
    """A repository in a team folder that no map lists, its git folder called `.git`, and a linked
    worktree of it."""
    team = tmp_path.resolve() / "team"
    (team / ".ai").mkdir(parents=True)
    private = _repository(team / "private")
    _git(private, "commit", "-q", "--allow-empty", "-m", "first")
    return private, linked_worktree(private, team / "fix")


def _git_takes_it_for_bare(repository: Path) -> bool:
    """What git itself says of the repository, asked in its folder."""
    asked = ["git", "rev-parse", "--is-bare-repository"]
    done = subprocess.run(asked, cwd=repository, capture_output=True, check=True)
    return done.stdout == b"true\n"


@pytest.mark.parametrize("form", _BARE_FORMS)
def test_whether_a_repository_is_bare_is_read_as_git_reads_it(
    tmp_path: Path, form: str
) -> None:
    """A bare one has no main folder, so its worktree keeps its own usage; of any other the main
    folder keeps it."""
    text, bare = _BARE_FORMS[form]
    private, fix = _unlisted_with_a_worktree(tmp_path)
    files = {
        "included": "[core]\n\tbare = true\n",
        "config": f"[core]\n\trepositoryformatversion = 0\n{text}\n",
    }
    for name, held in files.items():
        (private / ".git" / name).write_text(held, encoding="utf-8", newline="\n")
    assert _git_takes_it_for_bare(private) == bare, "the premise"

    assert usage_project(fix) == (fix if bare else private)


@pytest.mark.parametrize("switched_on", [True, False])
@pytest.mark.parametrize("says", [True, False])
def test_the_configuration_of_the_worktrees_overrules_once_it_is_switched_on(
    tmp_path: Path, says: bool, switched_on: bool
) -> None:
    """`config.worktree` says one thing and the repository's `config` the other. Git reads the first
    only once `extensions.worktreeConfig` says so."""
    private, fix = _unlisted_with_a_worktree(tmp_path)
    git_folder = private / ".git"
    _git(private, "config", "extensions.worktreeConfig", str(switched_on).lower())
    own = ("config", "--file", "config.worktree", "core.bare", str(says).lower())
    _git(git_folder, *own)
    _git(private, "config", "core.bare", str(not says).lower())
    bare = says if switched_on else not says
    assert _git_takes_it_for_bare(private) == bare, "the premise"

    assert usage_project(fix) == (fix if bare else private)


# --- maps the kit refuses ------------------------------------------------------------------------

# A map file that holds no `team-map` block at all: both of its marker lines removed.
NO_BLOCK = "both marker lines removed"
# Each way a map's bytes change so that the kit refuses the map, as pairs of the old bytes and the
# new, each pair applied once; the fixture's own map (tests/fixtures/three-service) holds each old
# string once.
REFUSALS: dict[str, tuple[tuple[bytes, bytes], ...]] = {
    "end marker removed": ((TEAM_MAP_END.encode("utf-8"), b""),),
    "Service column renamed": ((b"| Service |", b"| Name |"),),
    "bytes not UTF-8": (
        (b"| orders | team-orders |", b"| orders | team-\xff-orders |"),
    ),
    "a stray cell in the orders row": (
        (b"| orders-events@v1 | - |", b"| orders-events@v1 | - | stray |"),
    ),
    NO_BLOCK: (
        (TEAM_MAP_BEGIN.encode("utf-8") + b"\n", b""),
        (TEAM_MAP_END.encode("utf-8") + b"\n", b""),
    ),
}


def refuse(team_map: Path, refusal: str) -> None:
    """Change `team_map`'s bytes as `REFUSALS[refusal]` says, and show that the kit refuses the
    map now: its search or its table reader raises could not measure."""
    data = team_map.read_bytes()
    for old, new in REFUSALS[refusal]:
        assert data.count(old) == 1, refusal
        data = data.replace(old, new)
    team_map.write_bytes(data)
    with pytest.raises(CouldNotMeasure):
        block = find_team_map(team_map.parent.parent)
        read_team_map_table(block.path, block.body, block.begin_line)


# A team folder's `CLAUDE.md` after `parent-claude --write`: the kit's `team-block` block in it.
TEAM_BLOCK_CLAUDE = (
    "# Team\n\n"
    "<!-- lemmi-ai-kit:begin team-block (parent-claude writes this block) -->\n"
    "This folder is a team workspace.\n"
    "<!-- lemmi-ai-kit:end team-block -->\n"
)


# Each way a map the kit would take as written is one it does not read.
OUTSIDE_LINK = "a link to a file outside the workspace"
OVER_THE_LIMIT = "one byte over the limit"


def specs_layout_with_an_unread_map(root: Path, how: str) -> Path:
    """The specs layout under `root`, its workspace folder holding `.ai/`, a sign of a team, and
    its specs map, unchanged in what it lists, made `how`. Returns the workspace folder."""
    ws = specs_team_layout(root)
    (ws / ".ai").mkdir()
    team_map = ws / "specs" / MAP_FILE
    if how == OUTSIDE_LINK:
        team_map.symlink_to(team_map.rename(ws.parent / "the-map-outside.md"))
    else:
        data = team_map.read_bytes()
        assert data.endswith(b"\n")
        team_map.write_bytes(data + b"x" * (MAP_BYTES + 1 - len(data)))
    return ws


def plant_refused_maps(root: Path) -> dict[str, Path]:
    """The folders asked about where a map is refused or two maps list one service, each layout in
    a folder of its own under `root`, by what each is:

    - the specs layout with `<ws>/CLAUDE.md` holding the `team-block` block and the specs map
      refused in each way of `REFUSALS` but the stray cell (team-project-collaboration#TC-172):
      `kit_project` stops, naming the map;
    - the specs layout with no `CLAUDE.md` and no `.ai/` at `<ws>`, its map's `orders` row holding
      a stray cell, where only the map's rows, read leniently, show that it counts: it stops;
    - the specs layout under `.ai/` at `<ws>`, its map one the kit does not read (a link out of
      `<ws>`, where this system lets a test make one, and a map over the size limit): it stops;
    - the parent layout with the team folder's own map refused (its end marker removed): it stops;
    - three team repositories side by side whose maps list `orders` twice (#TC-175): it stops,
      naming both maps;
    - a lone team repository beside `notes`, its map listing services cloned nowhere near, not
      UTF-8 or with no `Service` column, in a folder with no sign of a team (#TC-189): rule 3's
      answer, `notes`.
    """
    root = root.resolve()
    asked: dict[str, Path] = {}
    for refusal in REFUSALS:
        ws = specs_team_layout(root / f"specs, {refusal}")
        if refusal != "a stray cell in the orders row":
            (ws / "CLAUDE.md").write_bytes(TEAM_BLOCK_CLAUDE.encode("utf-8"))
        refuse(ws / "specs" / MAP_FILE, refusal)
        asked[f"the specs map refused, {refusal}"] = ws / "orders" / "src"
    for how in (OUTSIDE_LINK, OVER_THE_LIMIT):
        if how == OUTSIDE_LINK and sys.platform == "win32":
            continue  # a link there needs a right most users do not have
        ws = specs_layout_with_an_unread_map(root / f"specs, {how}", how)
        asked[f"the specs map not read, {how}"] = ws / "orders" / "src"
    team = team_layout(root / "parent, end marker removed")
    refuse(team / MAP_FILE, "end marker removed")
    asked["the team folder's own map refused"] = team / "orders" / "src"
    asked["two maps that list one service"] = (
        two_teams_layout(root / "three-teams", third=True) / "orders"
    )
    for refusal in ("bytes not UTF-8", "Service column renamed"):
        parent = root / f"lone, {refusal}"
        notes = _repository(parent / "notes")
        lone = team_repository(parent / "team", ["orders", "billing"])
        refuse(lone / MAP_FILE, refusal)
        asked[f"a lone team repository's map refused, {refusal}"] = notes
    return asked


@pytest.fixture(scope="module")
def refused(tmp_path_factory: pytest.TempPathFactory) -> Mapping[str, Path]:
    """The folders of `plant_refused_maps`, built once for the module: no case here writes to
    them."""
    return plant_refused_maps(tmp_path_factory.mktemp("refused-maps"))


# --- the standalone copies of the rule --------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
# Every file that carries a copy of the rule, by its path from the repository root: the two skill
# scripts and the six hooks that read a file under the project's `.ai/`
# (team-project-collaboration#T2).
COPIES = (
    "plugins/core/hooks/gate_learnings_drain.py",
    "plugins/core/hooks/gate_shell_prefix.py",
    "plugins/core/hooks/nudge_learnings_drain.py",
    "plugins/core/hooks/remind_memory_lessons.py",
    "plugins/core/hooks/remind_readme_reads.py",
    "plugins/core/hooks/reorient_after_compact.py",
    "plugins/core/skills/post-task-review/scripts/close_state.py",
    "plugins/core/skills/session-retrospective/scripts/extract_sessions.py",
)
# The block's first and last lines start with these.
BLOCK_BEGIN = b"# --- kit project: begin "
BLOCK_END = b"# --- kit project: end "
ANSWER, UNKNOWN = "answer", "could not measure"


def blocks_found() -> dict[str, bytes]:
    """Every Python file under `plugins/` that holds a line starting with `BLOCK_BEGIN`, by its
    path from the repository root, with its block's bytes: the begin line through the end line.
    Lines are cut at LF alone, so a CR or a CRLF inside a block stays in its bytes and one copy's
    line ending cannot pass for another's. Each such file holds one begin line and one end line
    after it."""
    found: dict[str, bytes] = {}
    for path in sorted((REPO_ROOT / "plugins").rglob("*.py")):
        lines = path.read_bytes().split(b"\n")
        begins = [n for n, line in enumerate(lines) if line.startswith(BLOCK_BEGIN)]
        if not begins:
            continue
        ends = [n for n, line in enumerate(lines) if line.startswith(BLOCK_END)]
        relative = path.relative_to(REPO_ROOT).as_posix()
        assert len(begins) == len(ends) == 1 and begins[0] < ends[0], relative
        found[relative] = b"\n".join(lines[begins[0] : ends[0] + 1])
    return found


def load_copy(relative: str) -> ModuleType:
    """The file at `relative` loaded from its path as a module of its own, as it runs: nothing is
    imported from beside it."""
    path = REPO_ROOT / relative
    name = f"kit_project_copy_{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, relative
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def answer_of(folder: Path) -> tuple[str, Path | None]:
    """What `workspace.kit_project` answers for `folder`, or the path its could not measure names."""
    try:
        return ANSWER, kit_project(folder)
    except CouldNotMeasure as stopped:
        return UNKNOWN, stopped.path


def copy_answer_of(module: ModuleType, folder: Path) -> tuple[str, Path | None]:
    """What the copy in `module` answers for `folder`, as `answer_of` gives it."""
    resolve: Callable[[str], str | None] = module.kit_project
    unknown: type[Exception] = module.KitProjectUnknown
    try:
        found = resolve(str(folder))
    except unknown as stopped:
        return UNKNOWN, Path(vars(stopped)["path"])
    return ANSWER, None if found is None else Path(found)


@pytest.mark.whole_surface
def test_the_rule_is_copied_into_the_eight_standalone_files_byte_for_byte() -> None:
    """team-project-collaboration#TC-51, its guard: the files under `plugins/` that hold the
    block are the eight T2 records, two skill scripts and six hooks, none missing (a scan that finds
    nothing fails here) and none more; and the eight blocks are byte for byte one text."""
    found = blocks_found()

    assert sorted(found) == sorted(COPIES)
    assert len(set(found.values())) == 1, "the copies of the block differ"


def test_every_standalone_copy_answers_as_kit_project_does(
    planted: Mapping[str, Planted], refused: Mapping[str, Path]
) -> None:
    """team-project-collaboration#TC-51: each copy, loaded from its own file, is asked about the
    planted folders of #TC-43 to #TC-47, #TC-137, #TC-138, #TC-173 and #TC-175, and about the
    refused maps of #TC-172 and #TC-189 and the two maps of #TC-175 that list one service
    (`plant_refused_maps`), beside `workspace.kit_project`: every copy gives the same answer for
    every folder, a could not measure included, naming the same path. The answers include both
    kinds, and the copies loaded are the eight recorded."""
    folders = {
        **{name: case.asked for name, case in planted.items()},
        **refused,
    }
    expected = {name: answer_of(folder) for name, folder in folders.items()}
    copies = {relative: load_copy(relative) for relative in COPIES}

    assert Counter(kind for kind, _ in expected.values()) == {
        ANSWER: len(planted) + 2,
        UNKNOWN: len(refused) - 2,
    }
    assert sorted(copies) == sorted(blocks_found())
    assert [
        (relative, name, expected[name], answer)
        for relative, module in copies.items()
        for name, folder in folders.items()
        if (answer := copy_answer_of(module, folder)) != expected[name]
    ] == []


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="file modes decide the case: POSIX only, and root ignores them",
)
def test_a_workspace_folder_that_cannot_be_listed_stops_every_reader(
    tmp_path: Path,
) -> None:
    """The specs layout under `.ai/` at `<ws>`, which the user may enter but not list (mode 111):
    the specs repository is not found there, so which project `orders` belongs to is unknown.
    `workspace.kit_project` and every copy stop naming `<ws>`, and none answers `<ws>`, which rule
    3 gives. Control: with the mode restored, all answer `specs`."""
    ws = specs_team_layout(tmp_path / "unlistable")
    (ws / ".ai").mkdir()
    orders = ws / "orders"
    copies = [load_copy(relative) for relative in COPIES]

    def answers() -> set[tuple[str, Path | None]]:
        return {answer_of(orders), *(copy_answer_of(copy, orders) for copy in copies)}

    mode = ws.stat().st_mode
    ws.chmod(0o111)
    try:
        assert find_project_root(orders) == ws
        stopped = answers()
    finally:
        ws.chmod(mode)

    assert stopped == {(UNKNOWN, ws)}
    assert answers() == {(ANSWER, ws / "specs")}


# --- a kit folder of working files only (kit-project-local-only) ---------------------------------

# What a listed service's `.ai/` holds, as `plant_kit_folder` makes it: the rows of
# kit-project-local-only#AC-01, each passed over, and of #AC-02, each still a kit folder of the
# service's own.
PASSED_OVER: dict[str, tuple[str, ...]] = {
    "only tmp": ("tmp",),
    "only handoffs": ("handoffs",),
    "only retrospectives": ("retrospectives",),
    "only tasks": ("tasks",),
    "all four and .DS_Store": (
        "tmp",
        "handoffs",
        "retrospectives",
        "tasks",
        ".DS_Store",
    ),
}
STILL_COUNTS: dict[str, tuple[str, ...]] = {
    "nothing": (),
    "only .DS_Store": (".DS_Store",),
    "only usage": ("usage",),
    "tmp and usage": ("tmp", "usage"),
    "tmp and consolidation-gates": ("tmp", "consolidation-gates"),
    "tmp and an empty learnings": ("tmp", "learnings"),
    "tmp and learnings.md": ("tmp", "learnings.md"),
    "tmp and a switch file": ("tmp", "compaction-card.json"),
    "tmp and an unknown name": ("tmp", "notes"),
}
REVIEW_WEIGHT = (
    REPO_ROOT
    / "plugins"
    / "core"
    / "skills"
    / "post-task-review"
    / "scripts"
    / "review_weight.py"
)


@pytest.fixture(scope="module")
def copies() -> Mapping[str, ModuleType]:
    """The eight standalone copies, each loaded once for the module from its own file."""
    return {relative: load_copy(relative) for relative in COPIES}


def every_answer(
    copies: Mapping[str, ModuleType], folder: Path
) -> set[tuple[str, Path | None]]:
    """What `workspace.kit_project` and every copy answer for `folder`, as `answer_of` gives it:
    one element when all of them agree."""
    return {
        answer_of(folder),
        *(copy_answer_of(module, folder) for module in copies.values()),
    }


@pytest.mark.parametrize("held", sorted(PASSED_OVER))
def test_a_kit_folder_of_working_files_only_is_passed_over_by_every_reader(
    tmp_path: Path, copies: Mapping[str, ModuleType], held: str
) -> None:
    """kit-project-local-only#TC-01: the parent layout, `orders` listed, its `.ai/` holding one
    row of #AC-01. `workspace.kit_project` and every copy answer the team folder for
    `orders/src`, as with no `.ai/`, and so does `usage_project`: lessons and usage go one way.
    The rows of `test_any_other_kit_folder_still_makes_the_service_its_own_kit_project` are the
    controls, each one entry away from a row here."""
    team = team_layout(tmp_path / "layout")
    orders = team / "orders"
    plant_kit_folder(orders, PASSED_OVER[held])

    assert every_answer(copies, orders / "src") == {(ANSWER, team)}
    assert usage_project(orders / "src") == team


@pytest.mark.parametrize("held", sorted(STILL_COUNTS))
def test_any_other_kit_folder_still_makes_the_service_its_own_kit_project(
    tmp_path: Path, copies: Mapping[str, ModuleType], held: str
) -> None:
    """kit-project-local-only#TC-02: the same layout, `orders/.ai/` holding one row of #AC-02 (an
    empty folder, `.DS_Store` alone, a usage ledger, a record of an approved drain, a lessons
    folder or file, a switch file, a name the kit does not know). Every reader answers `orders`,
    as today, and so does `usage_project`."""
    team = team_layout(tmp_path / "layout")
    orders = team / "orders"
    plant_kit_folder(orders, STILL_COUNTS[held])

    assert every_answer(copies, orders / "src") == {(ANSWER, orders)}
    assert usage_project(orders / "src") == orders


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="file modes decide the case: POSIX only, and root ignores them",
)
def test_a_kit_folder_that_cannot_be_listed_still_counts_for_every_reader(
    tmp_path: Path, copies: Mapping[str, ModuleType]
) -> None:
    """kit-project-local-only#TC-03: `orders/.ai/` holds only `tmp`, at mode 111, so its entries
    cannot be listed. Unknown is never a reason to share: every reader answers `orders`, and none
    raises. Control: with the mode restored, all answer the team folder."""
    team = team_layout(tmp_path / "layout")
    orders = team / "orders"
    kit = plant_kit_folder(orders, ("tmp",))
    mode = kit.stat().st_mode
    kit.chmod(0o111)
    try:
        sealed = every_answer(copies, orders / "src")
    finally:
        kit.chmod(mode)

    assert sealed == {(ANSWER, orders)}
    assert every_answer(copies, orders / "src") == {(ANSWER, team)}


def test_a_repository_no_map_lists_keeps_its_kit_folder_of_working_files(
    tmp_path: Path, copies: Mapping[str, ModuleType]
) -> None:
    """kit-project-local-only#TC-04 (#AC-03): a repository `private` inside the parent layout's
    team folder, which the map does not list. With no `.ai/` every reader answers the team folder
    (rule 3), the control, as today. With `.ai/` holding only `tmp` and `tasks` it answers itself,
    now by rule 3; with the team's map refused, every reader stops naming that map, as with no
    `.ai/`; once `private/.ai/learnings` is made, it answers itself again."""
    team = team_layout(tmp_path / "layout")
    private = _repository(team / "private")
    team_map = team / MAP_FILE

    control = every_answer(copies, private)
    plant_kit_folder(private, ("tmp", "tasks"))
    kept = every_answer(copies, private)
    refuse(team_map, "bytes not UTF-8")
    stopped = every_answer(copies, private)
    (private / ".ai" / "learnings").mkdir()

    assert control == {(ANSWER, team)}
    assert kept == {(ANSWER, private)}
    assert stopped == {(UNKNOWN, team_map)}
    assert every_answer(copies, private) == {(ANSWER, private)}


def test_a_worktree_and_a_monorepo_folder_pass_a_kit_folder_of_working_files_over(
    planted: Mapping[str, Planted],
) -> None:
    """kit-project-local-only#TC-05 (#AC-04, #AC-05): a linked worktree beside `orders`, whose
    `.ai/` holds only `tasks`, answers the specs repository, by `orders`' listing, with `orders`
    as the service; a monorepo's `apps/web` with only `.ai/tmp` answers the repository's root; and
    `orders` with `.ai/tmp` and `.ai/tasks` in the parent layout, the team folder.
    `test_every_standalone_copy_answers_as_kit_project_does` asks every copy about the same
    folders."""
    for name in (PARENT_WORKING_ONLY, WORKTREE_OF_WORKING_ONLY, MONOREPO_WORKING_ONLY):
        found, expected = _answers(planted, name)
        assert found == expected, name
    assert (
        resolve_kit_project(planted[WORKTREE_OF_WORKING_ONLY].asked).service == "orders"
    )


def test_the_first_step_of_a_task_leaves_the_kit_project_of_a_service_as_it_was(
    tmp_path: Path,
) -> None:
    """kit-project-local-only#TC-07 (#AC-06): the parent layout, `orders` listed with no `.ai/`.
    The real `review_weight.py start`, run in `orders` without `--record`, makes `orders/.ai/tmp/`
    and nothing else there; the kit project of `orders` is the team folder before and after."""
    team = team_layout(tmp_path / "layout")
    orders = team / "orders"
    _git(orders, "commit", "-q", "--allow-empty", "-m", "first")
    before = kit_project(orders)

    done = subprocess.run(
        [sys.executable, "-B", str(REVIEW_WEIGHT), "start", "--slug", "demo-task"],
        cwd=orders,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert sorted(entry.name for entry in (orders / ".ai").iterdir()) == ["tmp"]
    assert (before, kit_project(orders)) == (team, team)


# --- a map that is a named pipe --------------------------------------------------------------------

# Asks one resolver about one folder in a process of its own and prints its answer: `workspace`
# for the support CLI's, else the path of a file that carries a copy, loaded from that path.
_ASK = """\
import importlib.util
import sys
from pathlib import Path

source, folder = sys.argv[1], sys.argv[2]
if source == "workspace":
    from lemmi_ai_kit.spec_tables import CouldNotMeasure as Unknown
    from lemmi_ai_kit.workspace import kit_project
else:
    spec = importlib.util.spec_from_file_location("kit_copy", source)
    module = importlib.util.module_from_spec(spec)
    sys.modules["kit_copy"] = module
    spec.loader.exec_module(module)
    kit_project, Unknown = module.kit_project, module.KitProjectUnknown
try:
    print("answer", kit_project(folder if source != "workspace" else Path(folder)))
except Unknown as stopped:
    print("could not measure", stopped.path)
"""


@pytest.mark.skipif(sys.platform == "win32", reason="a named pipe is POSIX only")
def test_a_map_that_is_a_named_pipe_is_an_entry_that_cannot_be_read_and_nothing_waits(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-51, its named-pipe run: a team repository `alpha` whose
    `.ai/team-map.md` is a named pipe no one writes to, beside the repository `orders`. Asked
    about `orders` in a process of its own with a time limit, `workspace.kit_project` and every
    copy answer at once: with no sign of a team at the parent, the pipe is passed over and the
    answer is `orders` (rule 3); with `.ai/` at the parent, a sign, it is an entry that cannot be
    read, and every one stops naming it. None waits for a writer."""
    parent = (tmp_path / "pipe").resolve()
    alpha = _repository(parent / "alpha")
    (alpha / ".ai").mkdir()
    os.mkfifo(alpha / MAP_FILE)
    orders = _repository(parent / "orders")
    script = tmp_path / "ask.py"
    script.write_text(_ASK, encoding="utf-8")
    sources = ["workspace", *(str(REPO_ROOT / relative) for relative in COPIES)]

    def answers() -> list[str]:
        found: list[str] = []
        for source in sources:
            done = subprocess.run(
                [sys.executable, "-B", str(script), source, str(orders)],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            assert done.returncode == 0, (source, done.stderr)
            found.append(done.stdout.strip())
        return found

    passed_over = answers()
    (parent / ".ai").mkdir()
    stopped = answers()

    assert passed_over == [f"answer {orders}"] * len(sources)
    assert stopped == [f"could not measure {alpha / MAP_FILE}"] * len(sources)


def test_a_long_run_of_spaces_in_place_of_a_maps_delimiter_row_holds_no_reader(
    tmp_path: Path,
) -> None:
    """The specs layout, the map's delimiter row replaced by 100,000 spaces and `x|`, which is no
    delimiter row: the hooks read this map on every call, so telling that must not take longer than
    reading the line. Asked in a process of its own with a time limit, `workspace.kit_project` and
    every copy stop at the refused map well inside it. Control: with the row as written, the
    answer is `specs`."""
    ws = specs_team_layout(tmp_path / "long")
    team_map = ws / "specs" / MAP_FILE
    script = tmp_path / "ask.py"
    script.write_text(_ASK, encoding="utf-8")

    def answers() -> set[str]:
        return {
            subprocess.run(
                [sys.executable, "-B", str(script), source, str(ws / "orders")],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            ).stdout.strip()
            for source in ("workspace", *(str(REPO_ROOT / copy) for copy in COPIES))
        }

    assert answers() == {f"answer {ws / 'specs'}"}
    lines = team_map.read_text(encoding="utf-8").splitlines(keepends=True)
    (row,) = (place for place, line in enumerate(lines) if set(line) == set("|-\n"))
    lines[row] = f"{' ' * 100_000}x|\n"
    team_map.write_bytes("".join(lines).encode("utf-8"))
    assert answers() == {f"could not measure {team_map}"}


# --- the hooks run through the rule --------------------------------------------------------------

HOOKS = REPO_ROOT / "plugins" / "core" / "hooks"
# A switch file every hook refuses (`enabled` must be a boolean), so a hook that reads it says so
# in a `systemMessage`, and one that reads no switch file prints nothing.
_BAD_SWITCH = '{"enabled": "yes"}'


@dataclass(frozen=True)
class HookCase:
    """One hook: its script, its switch file under `.ai/` (None for the drain gate, which reads
    its gate record instead) and the payload that reaches the read, the `cwd` added per run."""

    script: str
    switch: str | None
    payload: Mapping[str, object]


HOOK_CASES = {
    case.script: case
    for case in (
        HookCase(
            "gate_learnings_drain.py",
            None,
            {"tool_name": "Bash", "tool_input": {"command": "rm .ai/learnings.md"}},
        ),
        HookCase(
            "gate_shell_prefix.py",
            "shell-prefix-hook.json",
            {"tool_name": "Bash", "tool_input": {"command": "ls"}},
        ),
        HookCase(
            "nudge_learnings_drain.py",
            "drain-nudge-hook.json",
            {"hook_event_name": "SessionStart", "source": "startup"},
        ),
        HookCase(
            "remind_memory_lessons.py",
            "memory-lesson-hook.json",
            {"tool_name": "Write", "tool_input": {}},
        ),
        HookCase(
            "remind_readme_reads.py",
            "readme-reminder-hook.json",
            {"hook_event_name": "UserPromptSubmit", "prompt": "zz"},
        ),
        HookCase(
            "reorient_after_compact.py",
            "compaction-card.json",
            {
                "hook_event_name": "SessionStart",
                "source": "compact",
                "session_id": "zz",
            },
        ),
    )
}


def _hook_reply(case: HookCase, folder: Path, config: Path, launched: bool) -> str:
    """What the hook prints for a call in `folder`, its payload's `cwd`, run in a process of its
    own there; `CLAUDE_PROJECT_DIR` names `folder` when `launched`, and is unset otherwise. The
    memory-note hook's note lies under `config`, the host's configuration folder."""
    env = {
        key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"
    }
    env["CLAUDE_CONFIG_DIR"] = str(config)
    if launched:
        env["CLAUDE_PROJECT_DIR"] = str(folder)
    payload = {**case.payload, "cwd": str(folder)}
    if case.script == "remind_memory_lessons.py":
        note = config / "projects" / "zz" / "memory" / "note.md"
        payload["tool_input"] = {"file_path": str(note)}
    done = subprocess.run(
        [sys.executable, "-B", str(HOOKS / case.script)],
        input=json.dumps(payload).encode("utf-8"),
        cwd=folder,
        env=env,
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.decode("utf-8")


def _read_the_team_projects(case: HookCase, reply: str) -> bool:
    """Whether the reply shows the hook read the team project's file: the refused switch file's
    warning, or for the drain gate the gate record that lets the call through."""
    return reply == "" if case.switch is None else "systemMessage" in reply


@pytest.mark.parametrize("script", sorted(HOOK_CASES))
def test_each_hook_reads_the_kit_project_of_the_folder_its_session_started_in(
    tmp_path: Path, script: str
) -> None:
    """team-project-collaboration#TC-51, its hook runs: the parent layout of #TC-43, the hook's
    switch file (for the drain gate, today's gate record) only in `<team>/.ai/`, the session in
    `<team>/orders`. With `CLAUDE_PROJECT_DIR=<team>/orders` the hook reads the team's file;
    with only a payload `cwd`, it reads the folder as before and resolves nothing; with
    `<team>/.ai/team-map.md` not UTF-8 it falls back to `<team>/orders`, as before. A hook that
    reads `orders`' own `.ai/` finds no switch (prints nothing) and no gate record (denies). All
    three runs give the same in a linked worktree of `orders` that lies outside the team folder."""
    case = HOOK_CASES[script]
    team = team_layout(tmp_path / "layout")
    orders = team / "orders"
    config = tmp_path / "config"
    if case.switch is None:
        today = datetime.date.today().isoformat()
        record = team / ".ai" / "consolidation-gates" / f"{today}-plan-approved.md"
        record.parent.mkdir(parents=True)
        record.write_text("an approved plan for the drain. " * 10, encoding="utf-8")
    else:
        (team / ".ai" / case.switch).write_text(_BAD_SWITCH, encoding="utf-8")

    _git(orders, "commit", "-q", "--allow-empty", "-m", "first")
    folders = (orders, linked_worktree(orders, tmp_path / "orders-fix"))

    launched = [_hook_reply(case, each, config, launched=True) for each in folders]
    payload_cwd = [_hook_reply(case, each, config, launched=False) for each in folders]
    refuse(team / MAP_FILE, "bytes not UTF-8")
    fallen_back = [_hook_reply(case, each, config, launched=True) for each in folders]

    assert [_read_the_team_projects(case, reply) for reply in launched] == [True, True]
    for reply in (*payload_cwd, *fallen_back):
        assert not _read_the_team_projects(case, reply), reply
        assert '"deny"' in reply if case.switch is None else reply == ""
    assert not any((each / ".ai").exists() for each in folders)
