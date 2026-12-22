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
"""

from __future__ import annotations

import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_spec_check import (
    CHILDREN,
    MAP_FILE,
    THREE_SERVICE,
    copy_three_service,
    git_init,
    parent_layout,
    to_specs_layout,
)

from lemmi_ai_kit.checks import find_project_root
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.workspace import find_team_map, kit_project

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
      since that map does not count at their parent.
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
    }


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
