"""`team-project where`: the team project a folder belongs to, and the typed answer behind it
(team-progress-and-docs, design 1 and the docs home of design 5).

Every case drives the real CLI against real repositories: the hosts are bare repositories in the
test's own folder, and every checkout is a clone of one. Each path holds a space and letters
outside ASCII, because the two skills hand the printed paths on. An autouse fixture points git at
a global configuration of the test's own that allows no web address and starts no maintenance,
whose lock file could appear between two readings of a repository.
"""

from __future__ import annotations

import io
import json
import os
import shlex
import sys
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_git_objects import NO_MAINTENANCE
from test_team_project import (
    NO_NETWORK,
    SPECS_LOCATION,
    WORKSPACE_IGNORE,
    Run,
    bare,
    git,
    kit_text,
    map_text,
    own_release,
    repository,
    snapshot,
    url,
    write,
)

from lemmi_ai_kit import team_project
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.spec_tables import CouldNotMeasure

SERVICES = ("api", "web")
LAYOUTS = ("parent", "specs", "monorepo")
MAP = ".ai/team-map.md"
KIT = ".ai/team-kit.toml"
SET_HEAD = "git remote set-head origin --auto"
NOT_FOUND = "where: no team project"
NOT_MEASURED = "where: could not measure"


@pytest.fixture(autouse=True)
def own_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    # Process state: git reads these two variables, so the developer's own git settings stay
    # out of every case.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The folder of every case, as the command prints it: links resolved."""
    folder = tmp_path.resolve() / "\u00c9quipe \u043e\u043f\u043b\u0430\u0442\u0430"
    folder.mkdir()
    return folder


@dataclass(frozen=True)
class Team:
    layout: str
    project: Path  # the team project's main checkout
    services: Path  # the folder its services lie in
    host: Path  # the bare repository the project was cloned from


def clone(host: Path, folder: Path) -> Path:
    folder.parent.mkdir(parents=True, exist_ok=True)
    git(folder.parent, "clone", "-q", "--no-local", str(host), folder.name)
    return folder


def add_submodule(repository: Path, host: Path, folder: str) -> None:
    allowed = ("-c", "protocol.file.allow=always")
    git(repository, *allowed, "submodule", "--quiet", "add", "-f", str(host), folder)


def service_files(name: str) -> dict[str, str]:
    """A service with a kit folder of its own, which must never make it the answer."""
    return {f"{name}/.ai/notes.md": "notes\n", f"{name}/src/app.py": "print()\n"}


def team_files(layout: str, kit: str = "") -> dict[str, str]:
    files = {KIT: kit_text(own_release()) + kit}
    if layout == "monorepo":
        for name in SERVICES:
            files |= service_files(name)
        files[".ai/service-folders.txt"] = "".join(f"{name}\n" for name in SERVICES)
        return files | {MAP: map_text([(name, "-") for name in SERVICES])}
    rows = [(name, url(name)) for name in SERVICES]
    if layout == "parent":
        return files | {MAP: map_text(rows), ".gitignore": WORKSPACE_IGNORE}
    return files | {MAP: map_text(rows, SPECS_LOCATION)}


def made(root: Path, layout: str, kit: str = "", cloned: bool = True) -> Team:
    """A published team project of `layout` as a member has it, its services cloned beside it or
    in it when `cloned`."""
    hosts = root / "hosts"
    hosts.mkdir()
    host = bare(hosts, "team", team_files(layout, kit))
    project = root / "team" / "specs" if layout == "specs" else root / "team"
    clone(host, project)
    services = project.parent if layout == "specs" else project
    if layout != "monorepo" and cloned:
        for name in SERVICES:
            seed = {
                path.removeprefix(f"{name}/"): text
                for path, text in service_files(name).items()
            }
            clone(bare(hosts, name, seed), services / name)
    return Team(layout, project, services, host)


def where(capsys: pytest.CaptureFixture[str], folder: Path) -> Run:
    code = main(["team-project", "where", "--from", str(folder)])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def answer(
    team: Team, project: Path | None = None, branch: str = "main", docs: str = "docs"
) -> list[str]:
    return [
        f"team project: {project or team.project}",
        f"layout: {team.layout}",
        f"default branch: {branch}",
        f"docs home: {docs}",
        f"services folder: {team.services}",
        "where: found",
    ]


def assert_found(run: Run, expected: list[str]) -> None:
    assert (run.code, run.lines) == (0, expected), run.out


def assert_no_team(run: Run, *named: str) -> None:
    """Exit 1, and the first line names what was looked at."""
    assert (run.code, run.lines[-1]) == (1, NOT_FOUND), run.out
    for name in named:
        assert name in run.lines[0], run.out


def assert_not_measured(run: Run, *named: str) -> None:
    assert (run.code, run.lines[-1]) == (2, NOT_MEASURED), run.out
    assert run.err == "", run.err
    for name in named:
        assert name in run.out, run.out


def assert_map_not_read(run: Run, project: Path) -> None:
    assert_not_measured(run, str((project / MAP).parent), "team-map.md")


# --- the four rules -------------------------------------------------------------------------

STARTS: dict[str, tuple[str, ...]] = {
    "parent": (".", ".ai", "api", "api/src", "web"),
    "specs": (".", "specs", "specs/.ai", "api", "api/src", "web"),
    "monorepo": (".", "api", "api/src", "web"),
}


@pytest.mark.parametrize(
    ("layout", "start"),
    [(layout, start) for layout, starts in STARTS.items() for start in starts],
)
def test_every_folder_of_a_team_gives_its_team_project(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, start: str
) -> None:
    """team-progress-and-docs#TC-01"""
    team = made(root, layout)
    before = snapshot(root)
    assert_found(where(capsys, root / "team" / start), answer(team))
    assert snapshot(root) == before


def test_a_folder_of_no_team_is_told_so_and_nothing_changes(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-02; the control is a service the map lists."""
    team = made(root, "parent")
    plain = root / "plain"
    plain.mkdir()
    unlisted = repository(team.services / "billing", commit=True)
    no_map = repository(root / "alone", commit=True)
    write(no_map / ".ai" / "notes.md", "notes\n")
    before = snapshot(root)
    for folder in (plain, unlisted, no_map):
        assert_no_team(where(capsys, folder), str(folder))
    assert snapshot(root) == before
    assert_found(where(capsys, team.services / "api"), answer(team))


def test_a_folder_that_only_holds_a_team_project_does_not_belong_to_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs, design 1, rule 2: only the folder the services lie in counts, also
    where two unrelated projects lie, each with a map of its own."""
    team = made(root, "parent")
    assert_no_team(where(capsys, root), str(root))
    shop = repository(root / "shop", str(team.host), commit=True)
    write(shop / ".ai" / "service-folders.txt", "web\n")
    write(shop / MAP, map_text([("web", "-")]))
    assert_no_team(where(capsys, root), str(root))
    assert_found(where(capsys, team.project), answer(team))


@pytest.mark.parametrize("start", [".", "specs"])
def test_the_specs_layout_is_found_before_any_service_is_cloned(
    root: Path, capsys: pytest.CaptureFixture[str], start: str
) -> None:
    team = made(root, "specs", cloned=False)
    assert_found(where(capsys, team.services / start), answer(team))


def test_the_specs_repository_is_found_beside_a_repository_with_a_map_of_its_own(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The other project keeps its services in itself, one of them under a name this team has too;
    a third keeps them beside itself, and none of them is here."""
    team = made(root, "specs")
    other = repository(team.services / "other", str(team.host), commit=True)
    write(other / MAP, map_text([("web", url("web"))]))
    third = repository(team.services / "third", str(team.host), commit=True)
    write(third / MAP, map_text([("billing", url("billing"))], SPECS_LOCATION))
    for start in (".", "specs", "api"):
        assert_found(where(capsys, team.services / start), answer(team))


def test_a_copy_of_the_specs_repository_without_git_is_no_team_project(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Such as an archive of it that was unpacked beside it."""
    team = made(root, "specs")
    write(
        team.services / "copy" / MAP, (team.project / MAP).read_text(encoding="utf-8")
    )
    for start in (".", "api"):
        assert_found(where(capsys, team.services / start), answer(team))


@pytest.mark.parametrize("with_a_service", [False, True])
def test_a_service_that_holds_the_specs_repository_as_a_submodule_is_no_team_folder(
    root: Path, capsys: pytest.CaptureFixture[str], with_a_service: bool
) -> None:
    """A change would be made in the submodule then, and every service read as not cloned."""
    team = made(root, "specs")
    api = team.services / "api"
    add_submodule(api, team.host, "specs")
    if with_a_service:
        add_submodule(api, root / "hosts" / "web.git", "web")
    for start in (".", "src"):
        assert_found(where(capsys, api / start), answer(team))
    # The same in a repository of no team.
    alone = clone(root / "hosts" / "api.git", root / "alone")
    add_submodule(alone, team.host, "specs")
    assert_no_team(where(capsys, alone), str(alone))


def test_a_plain_folder_with_a_map_inside_the_team_project_is_part_of_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Such as an example that a doc shows: the repository around the folder is asked first."""
    team = made(root, "specs")
    example = team.project / "docs" / "example"
    write(example / MAP, map_text([("web", url("web"))]))
    assert_found(where(capsys, example), answer(team))
    assert_found(where(capsys, team.project), answer(team))


@pytest.mark.parametrize("around", ["team", "."])
@pytest.mark.parametrize("folder", [".", "specs", "api"])
def test_a_repository_of_no_team_around_the_team_changes_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], around: str, folder: str
) -> None:
    """The team folder itself may be a repository, or lie in a home folder kept in git."""
    team = made(root, "specs")
    repository(root / around)
    assert_found(where(capsys, team.services / folder), answer(team))


def test_a_service_is_found_in_any_letter_case_the_disk_opens(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent")
    if not (team.services / "API").exists():
        pytest.skip("this disk tells letter cases apart")
    assert_found(where(capsys, team.services / "API"), answer(team))


def test_neither_a_file_of_a_service_nor_a_worktree_in_the_team_folder_hides_the_project(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent")
    write(team.services / "api" / "AGENTS.md", "```\na code block that never closes\n")
    change = team.project / "change"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    assert_found(where(capsys, team.project), answer(team))
    git(team.project, "worktree", "remove", str(change))
    assert_found(where(capsys, team.services / "web"), answer(team))


@pytest.mark.parametrize(
    ("layout", "start"), [("parent", "."), ("specs", "."), ("specs", "specs")]
)
def test_a_map_kept_in_the_rules_file_is_found_from_the_team_project(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, start: str
) -> None:
    """The old layout, which `service-index --in-agents-md` keeps."""
    team = made(root, layout)
    (team.project / MAP).rename(team.project / "AGENTS.md")
    assert_found(where(capsys, root / "team" / start), answer(team))


# --- exit 1: a folder that these rules cannot tie to a team -----------------------------------


def inside_a_service(team: Team) -> Path:
    api = team.services / "api"
    add_submodule(api, team.services.parent / "hosts" / "web.git", "vendor/lib")
    return api / "vendor" / "lib"


def beside_a_bare_store(team: Team) -> Path:
    """One worktree for each branch, and the git folder of the service beside them."""
    api = team.services / "api"
    store = api / ".bare"
    (api / ".git").rename(store)
    git(store, "config", "core.bare", "true")
    write(api / ".git", "gitdir: ./.bare\n")
    git(api, "worktree", "add", "-q", "-b", "fix", str(api / "fix"))
    return api / "fix"


def behind_a_link(team: Team) -> Path:
    api = team.services / "api"
    api.rename(team.services.parent / "elsewhere")
    api.symlink_to(team.services.parent / "elsewhere", target_is_directory=True)
    return api


def in_other_letter_case(team: Team) -> Path:
    (team.services / "api").rename(team.services / "between")
    (team.services / "between").rename(team.services / "API")
    return team.services / "API"


def deeper_in_the_team_folder(team: Team) -> Path:
    (team.services / "notes").mkdir()
    return team.services / "notes"


@pytest.mark.parametrize(
    ("state", "looked_at"),
    [
        (inside_a_service, "api/vendor/lib"),
        (beside_a_bare_store, "api/fix"),
        (behind_a_link, "elsewhere"),
        (in_other_letter_case, "API"),
        (deeper_in_the_team_folder, "notes"),
    ],
)
def test_a_folder_no_rule_ties_to_a_team_is_told_what_was_looked_at(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    state: Callable[[Team], Path],
    looked_at: str,
) -> None:
    """Each is part of a team, so the text may not deny that: it names the repository whose map and
    name were looked at. The team project's own folder, where it sends the member, answers."""
    team = made(root, "specs")
    start = state(team)
    assert_no_team(where(capsys, start), str(start), looked_at)
    assert_found(where(capsys, team.project), answer(team))


def test_a_link_gives_the_answer_of_the_folder_it_leads_to(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent")
    link = root / "link"
    link.symlink_to(team.services / "api" / "src", target_is_directory=True)
    assert_found(where(capsys, link), answer(team))


def test_two_team_projects_in_one_folder_each_answer_for_their_own_services(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "specs")
    other = repository(team.services / "other", str(team.host), commit=True)
    rows = [("billing", url("billing"))]
    write(other / MAP, map_text(rows, SPECS_LOCATION))
    repository(team.services / "billing", commit=True)
    assert_found(where(capsys, team.services / "api"), answer(team))
    assert f"team project: {other}" in where(capsys, team.services / "billing").lines
    # From the folder that holds both, no one of them is the answer.
    assert_not_measured(where(capsys, team.services), f"specs/{MAP}", f"other/{MAP}")


def test_two_maps_that_list_one_service_leave_open_which_is_its_project(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A worktree of the specs repository beside it. While one of the two does not read, the other
    is not the answer either: it may be the older one."""
    team = made(root, "specs")
    old = team.services / "specs-old"
    git(team.project, "worktree", "add", "-q", "-b", "old", str(old))
    starts = (team.services, team.services / "api", team.services / "api" / "src")
    for start in starts:
        assert_not_measured(where(capsys, start), f"specs/{MAP}", f"specs-old/{MAP}")
    no_end_marker(team.project / MAP)
    for start in starts:
        assert_map_not_read(where(capsys, start), team.project)


def test_of_two_maps_without_a_cloned_service_none_is_picked(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "specs", cloned=False)
    other = repository(team.services / "other", str(team.host), commit=True)
    rows = [("billing", url("billing"))]
    write(other / MAP, map_text(rows, SPECS_LOCATION))
    assert_not_measured(where(capsys, team.services), f"specs/{MAP}", f"other/{MAP}")
    no_end_marker(team.project / MAP)
    assert_map_not_read(where(capsys, team.services), team.project)


# --- what cannot be read is never "no team project" -----------------------------------------


def no_end_marker(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    write(path, text.replace("<!-- lemmi-ai-kit:end team-map -->\n", ""))


def no_markers(path: Path) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    write(path, "\n".join(line for line in lines if "lemmi-ai-kit:" not in line))


def two_maps(path: Path) -> None:
    write(path, path.read_text(encoding="utf-8") * 2)


def no_service_column(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    write(path, text.replace("| Service |", "| Name |"))


def no_location(path: Path) -> None:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    write(path, "".join(ln for ln in lines if not ln.startswith("Spec location:")))


def no_text(path: Path) -> None:
    path.write_bytes(path.read_text(encoding="utf-8").encode("utf-16"))


def no_file(path: Path) -> None:
    path.unlink()
    path.mkdir()


@pytest.mark.parametrize(
    "damage",
    [
        no_end_marker,
        no_markers,
        two_maps,
        no_service_column,
        no_location,
        no_text,
        no_file,
    ],
)
@pytest.mark.parametrize(
    ("layout", "start", "cloned"),
    [
        ("parent", ".", True),
        ("parent", "api", True),
        ("specs", ".", True),
        ("specs", ".", False),
        ("specs", "specs", True),
        ("specs", "api", True),
        ("monorepo", "api", True),
    ],
)
def test_a_team_map_that_does_not_read_is_could_not_measure_from_every_folder(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    start: str,
    cloned: bool,
    damage: Callable[[Path], None],
) -> None:
    """team-progress-and-docs#TC-03, for each way a map can be damaged and each rule."""
    team = made(root, layout, cloned=cloned)
    folder = root / "team" / start
    assert where(capsys, folder).code == 0  # positive precondition
    damage(team.project / MAP)
    assert_map_not_read(where(capsys, folder), team.project)


def open_code_block(folder: Path) -> None:
    write(folder / "AGENTS.md", "# Rules\n\n```\nuv run pytest\n")


def broken_marker(folder: Path) -> None:
    write(folder / "AGENTS.md", "<!-- lemmi-ai-kit:begin team-map -->\n# Rules\n")


def pointer_alone(folder: Path) -> None:
    """The block the kit keeps in the team project's own rules file, copied here with it."""
    marked = (
        "begin team-map -->\nThe map is in `.ai/team-map.md`.",
        "end team-map -->",
    )
    write(folder / "AGENTS.md", "\n".join(f"<!-- lemmi-ai-kit:{m}" for m in marked))


def another_encoding(folder: Path) -> None:
    (folder / "AGENTS.md").write_bytes(
        "# \u041f\u0440\u0430\u0432\u0438\u043b\u0430\n".encode("cp1251")
    )


def rules_of_the_team(folder: Path) -> None:
    """One rules file for every service: a link that leaves the service's folder."""
    write(folder.parent / "AGENTS.md", "# Rules\n")
    (folder / "AGENTS.md").symlink_to(Path("..", "AGENTS.md"))


def closed_folder(folder: Path) -> None:
    """Such as the data folder of a database that runs in a container as another user."""
    (folder / "pgdata").mkdir()
    (folder / "pgdata").chmod(0)


CLOSES = pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0, reason="needs a folder the user cannot read"
)
HARMS = [
    pytest.param(open_code_block, "AGENTS.md"),
    pytest.param(broken_marker, "AGENTS.md"),
    pytest.param(pointer_alone, "AGENTS.md"),
    pytest.param(another_encoding, "AGENTS.md"),
    pytest.param(rules_of_the_team, "AGENTS.md"),
    pytest.param(closed_folder, "pgdata", marks=CLOSES),
]


@contextmanager
def opened_again(root: Path) -> Generator[None]:
    """pytest cannot take a folder away that nobody may read."""
    try:
        yield
    finally:
        for folder in root.rglob("pgdata"):
            folder.chmod(0o755)


@pytest.mark.parametrize("layout", ["parent", "specs"])
@pytest.mark.parametrize(("harm", "named"), HARMS)
def test_what_does_not_read_in_a_service_does_not_hide_the_team_project(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    harm: Callable[[Path], None],
    named: str,
) -> None:
    team = made(root, layout)
    fix = root / "elsewhere" / "api-fix"
    git(team.services / "api", "worktree", "add", "-q", "-b", "fix", str(fix))
    starts = (".", "api", "api/src", "web", str(fix), str(fix / "src"))
    with opened_again(root):
        for folder in (team.services / "api", fix):
            harm(folder)
            assert os.path.lexists(folder / named)  # positive precondition
        for start in starts:
            assert_found(where(capsys, team.services / start), answer(team))


@pytest.mark.parametrize(("harm", "named"), HARMS)
def test_what_does_not_read_around_the_team_folder_does_not_hide_the_team_project(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    harm: Callable[[Path], None],
    named: str,
) -> None:
    """A home folder kept in git, and the team folder itself, plain, somewhere below it."""
    team = made(root, "specs")
    repository(root)
    with opened_again(root):
        harm(root)
        harm(team.services)
        assert os.path.lexists(root / named)  # positive precondition
        for start in (".", "specs", "api"):
            assert_found(where(capsys, team.services / start), answer(team))


@pytest.mark.parametrize(("harm", "named"), HARMS)
def test_what_does_not_read_is_named_when_no_team_project_is_found(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    harm: Callable[[Path], None],
    named: str,
) -> None:
    """It may be, or hold, the map, so the answer is never that there is none."""
    alone = repository(root / "repositories" / "alone", commit=True)
    assert where(capsys, alone).code == 1  # positive precondition
    with opened_again(root):
        harm(alone)
        for start in (".", ".git"):
            assert_not_measured(where(capsys, alone / start), str(alone), named)


@CLOSES
def test_a_neighbour_that_cannot_be_read_may_be_the_team_project(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Hooks pass such a folder over; this answer may not call it no team project. Asked about
    that folder itself, it cannot tell either. Beside a map that lists the service it changes
    nothing."""
    alone = repository(root / "alone", commit=True)
    team = made(root, "parent")
    assert where(capsys, alone).code == 1  # positive precondition
    with opened_again(root):
        closed_folder(root)
        for folder in (alone, root / "pgdata"):
            assert_not_measured(where(capsys, folder), str(root), "pgdata")
        closed_folder(team.services)
        for start in (".", "api", "web"):
            assert_found(where(capsys, team.services / start), answer(team))


@pytest.mark.parametrize(
    "damage",
    [no_end_marker, no_markers, two_maps, no_service_column, no_text, no_file],
)
def test_a_map_of_another_team_that_does_not_read_does_not_hide_the_team_project(
    root: Path, capsys: pytest.CaptureFixture[str], damage: Callable[[Path], None]
) -> None:
    team = made(root, "specs")
    other = repository(team.services / "other", str(team.host), commit=True)
    rows = [("billing", url("billing"))]
    write(other / MAP, map_text(rows, SPECS_LOCATION))
    damage(other / MAP)
    for start in (".", "api"):
        assert_found(where(capsys, team.services / start), answer(team))
    # From a repository neither of the two is known to list, that map is what is missing.
    unlisted = repository(team.services / "alone", commit=True)
    repository(team.services / "billing", commit=True)
    assert_map_not_read(where(capsys, team.services / "billing"), other)
    assert_map_not_read(where(capsys, unlisted), other)
    # Now that a service of the other team is here too, a service of this one still has its answer.
    assert_found(where(capsys, team.services / "api"), answer(team))


def test_of_two_files_that_do_not_read_the_map_is_named(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The rules file of the service is the least likely of the two to matter."""
    team = made(root, "parent")
    open_code_block(team.services / "api")
    no_text(team.project / MAP)
    assert_map_not_read(where(capsys, team.services / "api"), team.project)


def test_a_map_of_its_own_that_does_not_read_stops_a_service_too(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With a map file of its own the repository is a team project itself."""
    team = made(root, "parent")
    write(team.services / "api" / MAP, map_text([("lib", "-")]))
    no_end_marker(team.services / "api" / MAP)
    for start in ("api", "api/src"):
        assert_map_not_read(where(capsys, team.services / start), team.services / "api")


@pytest.mark.parametrize("name", ["../api", "/api", "C:/api", "a/../../api", "."])
def test_a_service_name_that_leads_out_of_the_services_folder_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """The later commands run git in the folder this name gives."""
    team = made(root, "parent")
    path = team.project / MAP
    lines = path.read_text(encoding="utf-8").splitlines()
    (row,) = (number for number, line in enumerate(lines) if line.startswith("| web |"))
    lines[row] = lines[row].replace("| web |", f"| {name} |")
    write(path, "\n".join(lines) + "\n")
    assert_not_measured(
        where(capsys, team.project), f"team-map.md:{row + 1}: ", "Service"
    )


# --- worktrees ------------------------------------------------------------------------------


@pytest.mark.parametrize("layout", LAYOUTS)
def test_from_a_worktree_of_the_team_project_the_services_lie_at_its_main_checkout(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-progress-and-docs, design 1: the project is the worktree, whose docs are read."""
    team = made(root, layout)
    change = team.project / ".ai" / "tmp" / "changes" / "payment-flow"
    git(team.project, "worktree", "add", "-q", "-b", "doc/payment-flow", str(change))
    assert_found(where(capsys, change), answer(team, change))
    assert_found(where(capsys, change / ".ai"), answer(team, change))


def a_worktree_of_it(team: Team) -> Path:
    git(team.project, "worktree", "add", "-q", "-b", "change", "change")
    return team.project / "change"


def a_submodule(team: Team) -> Path:
    add_submodule(team.project, team.host, "libs")
    return team.project


def a_repository_of_a_member(team: Team) -> Path:
    repository(team.project / "scratch", commit=True)
    return team.project


def a_closed_folder(team: Team) -> Path:
    closed_folder(team.project)
    return team.project


@pytest.mark.parametrize(
    "state",
    [
        a_worktree_of_it,
        a_submodule,
        a_repository_of_a_member,
        pytest.param(a_closed_folder, marks=CLOSES),
    ],
)
def test_a_monorepo_stays_one_whatever_else_lies_directly_in_it(
    root: Path, capsys: pytest.CaptureFixture[str], state: Callable[[Team], Path]
) -> None:
    """In a monorepo git runs in the one repository, so the layout is no matter of words."""
    team = made(root, "monorepo")
    with opened_again(root):
        project = state(team)
        for start in (".", "api"):
            assert_found(where(capsys, team.project / start), answer(team))
        assert_found(where(capsys, project), answer(team, project))


def test_a_root_that_declares_folders_is_no_monorepo_from_a_worktree_either(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A parent-layout project may commit a workspace declaration of its own; the repositories
    inside it, which only the main checkout has, tell it from a monorepo."""
    team = made(root, "parent")
    write(team.project / "package.json", '{"workspaces": ["tools/*"]}\n')
    git(team.project, "add", "package.json")
    git(team.project, "commit", "-q", "-m", "tools")
    change = root / "change"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    assert_found(where(capsys, team.project), answer(team))
    assert_found(where(capsys, change), answer(team, change))


def before_the_map(project: Path) -> None:
    """Leave `project` on the branch `old`, whose one commit has no team files."""
    git(project, "checkout", "-q", "--orphan", "old")
    git(project, "rm", "-rqf", ".")
    git(project, "commit", "-q", "--allow-empty", "-m", "before the map")


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_worktree_answers_by_its_own_files_whatever_the_main_checkout_is_on(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    team = made(root, layout)
    before_the_map(team.project)
    change = root / "change"
    git(team.project, "worktree", "add", "-q", str(change), "main")
    assert_found(where(capsys, change), answer(team, change))


def test_a_worktree_from_before_the_map_still_belongs_to_the_team_project(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent")
    before_the_map(team.project)
    git(team.project, "checkout", "-q", "main")
    old = root / "old"
    git(team.project, "worktree", "add", "-q", str(old), "old")
    assert not (old / MAP).exists()  # positive precondition
    assert_found(where(capsys, old), answer(team))


@pytest.mark.parametrize("layout", ["parent", "specs"])
@pytest.mark.parametrize("beside", [True, False])
def test_a_worktree_of_a_service_counts_by_the_name_of_its_main_checkout(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, beside: bool
) -> None:
    """team-progress-and-docs#TC-06, and the same for a worktree far from the services."""
    team = made(root, layout)
    fix = (team.services if beside else root / "elsewhere") / "api-fix"
    git(team.services / "api", "worktree", "add", "-q", "-b", "fix", str(fix))
    assert_found(where(capsys, fix / "src"), answer(team))
    # The control: a clone of its own in a folder of that name is no service of the map.
    other = clone(root / "hosts" / "api.git", team.services / "api-copy")
    assert where(capsys, other).code == 1


def test_a_service_that_is_a_worktree_itself_counts_by_its_own_name(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent", cloned=False)
    source = clone(bare(root / "hosts", "api", {"a.md": "a\n"}), root / "src" / "main")
    git(source, "worktree", "add", "-q", "-b", "work", str(team.services / "api"))
    assert_found(where(capsys, team.services / "api"), answer(team))


def test_a_worktree_of_a_bare_repository_has_no_main_checkout_to_look_at(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "specs")
    git(team.services, "clone", "-q", "--bare", "--no-local", str(team.host), "b.git")
    store = team.services / "b.git"
    git(store, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    git(store, "fetch", "-q")
    git(store, "remote", "set-head", "origin", "--auto")
    change = team.services / "change"
    git(store, "worktree", "add", "-q", "-b", "change", str(change))
    assert_found(where(capsys, change), answer(team, change))


def test_a_service_that_is_a_submodule_is_found(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent", cloned=False)
    add_submodule(team.project, bare(root / "hosts", "api", {"a.md": "a\n"}), "api")
    assert (team.services / "api" / ".git").is_file()  # positive precondition
    assert_found(where(capsys, team.services / "api"), answer(team))


def test_a_worktree_whose_main_checkout_git_cannot_name_is_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With the git folder kept apart, git names that folder in place of the checkout."""
    team = made(root, "specs")
    apart = ("--no-local", "--separate-git-dir", str(root / "store"))
    git(root, "clone", "-q", *apart, str(team.host), "checkout")
    change = root / "change"
    git(root / "checkout", "worktree", "add", "-q", "-b", "change", str(change))
    assert_not_measured(where(capsys, change), str(root), "change")


def test_a_worktree_that_lost_its_repository_is_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent")
    fix = team.services / "api-fix"
    git(team.services / "api", "worktree", "add", "-q", "-b", "fix", str(fix))
    (team.services / "api").rename(root / "moved")
    assert_not_measured(where(capsys, fix), str(team.services), "api-fix")


def test_a_service_that_lost_its_repository_still_counts_by_its_own_name(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A worktree under the service's own name, whose repository was moved away."""
    team = made(root, "parent", cloned=False)
    source = clone(bare(root / "hosts", "api", {"a.md": "a\n"}), root / "src" / "main")
    git(source, "worktree", "add", "-q", "-b", "work", str(team.services / "api"))
    source.rename(root / "src" / "moved")
    assert_found(where(capsys, team.services / "api"), answer(team))


def test_git_runs_in_no_service_but_a_worktree(
    root: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    team = made(root, "specs")
    fix = team.services / "api-fix"
    git(team.services / "api", "worktree", "add", "-q", "-b", "fix", str(fix))
    trace = root / "trace.jsonl"
    # Process state: an input git reads; it adds the repository of each call to that file.
    monkeypatch.setenv("GIT_TRACE2_EVENT", str(trace))

    def read_in(start: str) -> set[str]:
        trace.write_text("", encoding="utf-8")
        assert_found(where(capsys, team.services / start), answer(team))
        lines = trace.read_text(encoding="utf-8").splitlines()
        events: list[dict[str, object]] = [json.loads(line) for line in lines]
        return {str(event["worktree"]) for event in events if "worktree" in event}

    for start in (".", "specs", "api", "api/src", "web"):
        assert read_in(start) == {str(team.project)}, start
    # The trace does show a call in a service.
    assert read_in("api-fix") == {str(team.project), str(fix)}


# --- the default branch ---------------------------------------------------------------------


def fetch_and_set_head(project: Path) -> None:
    """The way out the message names, run in the folder it names."""
    git(project, "fetch", "-q", "origin")
    git(project, *shlex.split(SET_HEAD)[1:])


def assert_branch_not_known(run: Run, team: Team) -> None:
    """Only the branch is missing: every other line is there, and the reason names the folder."""
    assert_not_measured(run)
    expected = answer(team)
    assert [run.lines[0], run.lines[1], *run.lines[3:5]] == [
        *expected[:2],
        *expected[3:5],
    ], run.out
    assert run.lines[2].startswith("default branch: could not measure: "), run.out
    assert str(team.project) in run.lines[2], run.out


def test_the_default_branch_is_the_hosts_and_not_the_one_named_main(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-07"""
    team = made(root, "parent")
    git(team.host, "branch", "trunk")
    git(team.host, "symbolic-ref", "HEAD", "refs/heads/trunk")
    git(team.project, "fetch", "-q")
    git(team.project, "remote", "set-head", "origin", "--auto")
    held = git(team.project, "branch", "-r", "--format=%(refname:short)").split()
    assert "origin/main" in held  # positive precondition
    assert_found(where(capsys, team.project), answer(team, branch="trunk"))


def first_push(root: Path) -> Team:
    team = made(root, "parent")
    empty = root / "hosts" / "empty.git"
    git(root, "init", "-q", "--bare", "-b", "main", str(empty))
    git(team.project, "remote", "remove", "origin")
    git(team.project, "remote", "add", "origin", str(empty))
    git(team.project, "push", "-q", "origin", "main")
    return team


def fetched_by_a_git_that_does_not_set_it(root: Path) -> Team:
    team = first_push(root)
    git(team.project, "config", "remote.origin.followRemoteHEAD", "never")
    git(team.project, "fetch", "-q")
    return team


def renamed_on_the_host(root: Path) -> Team:
    team = made(root, "parent")
    git(team.host, "branch", "-m", "main", "trunk")
    git(team.project, "fetch", "-q", "--prune")
    return team


@pytest.mark.parametrize(
    ("state", "branch"),
    [
        (first_push, "main"),
        (fetched_by_a_git_that_does_not_set_it, "main"),
        (renamed_on_the_host, "trunk"),
    ],
)
def test_a_default_branch_that_is_not_known_is_never_guessed_and_its_way_out_works(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    state: Callable[[Path], Team],
    branch: str,
) -> None:
    """team-progress-and-docs#TC-08 (a) and (b) and #TC-09, whose control is TC-01, and #TC-146
    (b): asked from a service, the folder named is the team project's."""
    team = state(root)
    for folder in (team.project, team.services / "api"):
        run = where(capsys, folder)
        assert_branch_not_known(run, team)
        assert SET_HEAD in run.lines[2], run.out
    fetch_and_set_head(team.project)
    assert_found(where(capsys, team.project), answer(team, branch=branch))


def test_a_team_project_without_origin_is_told_to_publish_and_gets_no_command(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-146 (a)"""
    team = made(root, "parent")
    git(team.project, "remote", "remove", "origin")
    run = where(capsys, team.services / "web")
    assert_branch_not_known(run, team)
    assert "publish the team project first" in run.lines[2], run.out
    assert "set-head" not in run.out and "git fetch" not in run.out, run.out


@pytest.mark.parametrize("pushed", [False, True])
def test_an_origin_of_which_nothing_is_here_gets_both_ways_out(
    root: Path, capsys: pytest.CaptureFixture[str], pushed: bool
) -> None:
    """team-progress-and-docs, CH-05: nothing here tells a first push that was never made from a
    project that was never fetched."""
    team = made(root, "parent")
    address = team.host if pushed else root / "hosts" / "empty.git"
    if not pushed:
        git(root, "init", "-q", "--bare", "-b", "main", str(address))
    git(team.project, "remote", "remove", "origin")
    git(team.project, "remote", "add", "origin", str(address))
    run = where(capsys, team.project)
    assert_branch_not_known(run, team)
    for way_out in ("publish the team project first", "git fetch origin", SET_HEAD):
        assert way_out in run.lines[2], run.out
    if not pushed:
        git(team.project, "push", "-q", "origin", "main")
    fetch_and_set_head(team.project)
    assert_found(where(capsys, team.project), answer(team))


def test_a_team_folder_that_is_no_repository_yet_is_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = root / "team"
    for path, text in team_files("parent").items():
        write(folder / path, text)
    assert_not_measured(where(capsys, folder), str(folder), "not a git repository")
    # The reason alone names the folder too, for a caller that prints nothing else.
    with pytest.raises(CouldNotMeasure) as refused:
        team_project.project_branch(folder)
    assert str(folder) in refused.value.what


# --- the docs home --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "docs"),
    [
        ("", "docs"),
        ('docs-home = "handbook"\n', "handbook"),
        ('docs-home = "./handbook/team/"\n', "handbook/team"),
        ("docs-home = 'handbook\\team'\n", "handbook/team"),
        ('docs-home = "Довідник команди"\n', "Довідник команди"),
    ],
)
def test_the_recorded_docs_home_reaches_a_second_clone(
    root: Path, capsys: pytest.CaptureFixture[str], line: str, docs: str
) -> None:
    """team-progress-and-docs#TC-12, and other spellings of a folder inside the project."""
    team = made(root, "parent", line)
    second = clone(team.host, root / "second")
    expected = Team("parent", second, second, team.host)
    assert_found(where(capsys, second), answer(expected, docs=docs))


def test_a_project_without_a_team_kit_file_has_the_usual_docs_home(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent")
    (team.project / KIT).unlink()
    assert_found(where(capsys, team.project), answer(team))


@pytest.mark.parametrize(
    "value",
    [
        '"/srv/docs"',
        '"C:/docs"',
        "'C:docs'",
        "'\\docs'",
        '"../other"',
        '"a/../../other"',
        '"a/../b"',
        "'a\\..\\b'",
        '""',
        '"."',
        '"a\\nb"',
        '"docs\\u0085layout: specs"',
        '"docs\\u2028layout: specs"',
        '"docs\\u009B2J"',
        '"docs\\u200B"',
        '".git"',
        '".git/hooks"',
        '"docs/.GIT"',
        '".ai/tmp"',
        '".AI/handoffs/docs"',
        "7",
        '["docs"]',
    ],
)
def test_a_docs_home_that_is_no_folder_inside_the_project_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    """team-progress-and-docs#TC-13"""
    team = made(root, "parent", f"docs-home = {value}\n")
    for folder in (team.project, team.services / "api"):
        assert_not_measured(where(capsys, folder), "team-kit.toml", "docs-home")


@pytest.mark.parametrize(
    "inner", ["api", "api/docs", "libs/shared", "libs/shared/docs"]
)
def test_a_docs_home_in_another_repository_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], inner: str
) -> None:
    """The team project's commits never hold a file there. A worktree has none of the services in
    it, and gives the same answer."""
    team = made(root, "parent", f'docs-home = "{inner}"\n')
    repository(team.project / "libs" / "shared", commit=True)
    change = root / "change"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    for folder in (team.project, team.services / "web", change):
        assert_not_measured(where(capsys, folder), "team-kit.toml", "docs-home")


@pytest.mark.parametrize("target", [".git/pages", ".ai/tmp", "api/docs", "."])
def test_a_docs_home_that_a_link_leads_to_such_a_folder_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], target: str
) -> None:
    team = made(root, "parent")
    (team.project / target).mkdir(parents=True, exist_ok=True)
    (team.project / "docs").symlink_to(target, target_is_directory=True)
    assert_not_measured(where(capsys, team.project), "team-kit.toml", "docs-home")


def test_a_docs_home_that_is_the_folder_itself_is_refused_without_git_too(
    root: Path,
) -> None:
    """No `.git` is on the way there that would refuse it."""
    (root / "pages").mkdir()
    docs = root / "docs"
    docs.symlink_to("pages", target_is_directory=True)
    assert team_project.read_team_kit(root).docs_home == "docs"  # positive precondition
    docs.unlink()
    docs.symlink_to(".", target_is_directory=True)
    kit = team_project.read_team_kit(root)
    assert (kit.docs_home, "docs-home" in kit.docs_home_problem) == (None, True)


@pytest.mark.parametrize("line", ["", 'docs-home = "handbook/team"\n'])
def test_a_docs_home_that_leaves_through_a_link_is_refused_and_one_that_stays_is_not(
    root: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    """team-progress-and-docs#TC-13, the link; the usual docs home is held to the same rule."""
    team = made(root, "parent", line)
    outside = root / "outside"
    (outside / "team").mkdir(parents=True)
    inside = team.project / "pages"
    (inside / "team").mkdir(parents=True)
    link = team.project / ("handbook" if line else "docs")
    link.symlink_to(outside, target_is_directory=True)
    assert_not_measured(where(capsys, team.project), "team-kit.toml", "docs-home")
    if not line:
        # Without the file there is no line to correct, and the link still leads out.
        (team.project / KIT).rename(root / "team-kit.toml")
        assert_not_measured(where(capsys, team.project), "team-kit.toml", "docs-home")
        (root / "team-kit.toml").rename(team.project / KIT)
    link.unlink()
    link.symlink_to(inside, target_is_directory=True)
    docs = "handbook/team" if line else "docs"
    assert_found(where(capsys, team.project), answer(team, docs=docs))


def broken(path: Path) -> None:
    write(path, 'docs-home = "handbook\n')


def not_text(path: Path) -> None:
    path.write_bytes(b'docs-home = "\xff"\n')


@pytest.mark.parametrize("damage", [broken, not_text, no_file])
def test_a_team_kit_file_that_does_not_read_is_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str], damage: Callable[[Path], None]
) -> None:
    """The docs home it may name is not known then, so it is not taken to be `docs`."""
    team = made(root, "parent")
    damage(team.project / KIT)
    assert_not_measured(where(capsys, team.project), "team-kit.toml")


def test_a_release_that_does_not_read_does_not_hide_the_team_project(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control of the case above: only what this answer needs can stop it."""
    team = made(root, "parent")
    write(team.project / KIT, 'release = "next"\ndocs-home = "handbook"\n')
    assert_found(where(capsys, team.project), answer(team, docs="handbook"))


# --- the map a folder itself holds ------------------------------------------------------------


@pytest.mark.parametrize("name", [MAP, "AGENTS.md"])
def test_the_map_of_a_plain_folder_is_read_without_git(root: Path, name: str) -> None:
    """What a caller has who copied the files of one commit to a folder."""
    folder = root / "copied"
    write(folder / name, map_text([("api", url("api"))], SPECS_LOCATION))
    found = team_project.own_team_map(folder)
    assert found is not None
    assert (found.path, found.tracked_location) == (folder / name, folder)


def test_the_map_file_goes_before_the_rules_file(root: Path) -> None:
    write(root / MAP, map_text([("api", url("api"))]))
    open_code_block(root)
    found = team_project.own_team_map(root)
    assert found is not None and found.path == root / MAP


def test_a_folder_holds_no_map_of_another_folder(root: Path) -> None:
    team = made(root, "specs")
    for folder in (root / "nothing", root, team.services, team.services / "api"):
        assert team_project.own_team_map(folder) is None
    # Such a folder does have a rules file and `.ai/`, only no map in them.
    write(root / "AGENTS.md", "# Rules\n")
    write(root / ".ai" / "notes.md", "notes\n")
    assert team_project.own_team_map(root) is None


@pytest.mark.parametrize(
    "damage",
    [no_end_marker, two_maps, no_service_column, no_text, no_location],
)
@pytest.mark.parametrize("name", [MAP, "AGENTS.md"])
def test_a_map_of_the_folder_that_does_not_read_is_could_not_measure(
    root: Path, name: str, damage: Callable[[Path], None]
) -> None:
    write(root / name, map_text([("api", url("api"))]))
    assert team_project.own_team_map(root) is not None  # positive precondition
    damage(root / name)
    with pytest.raises(CouldNotMeasure) as refused:
        team_project.own_team_map(root)
    assert refused.value.path == root / name


@pytest.mark.parametrize("damage", [no_markers, no_file])
def test_a_map_file_without_a_map_is_could_not_measure(
    root: Path, damage: Callable[[Path], None]
) -> None:
    write(root / MAP, map_text([("api", url("api"))]))
    damage(root / MAP)
    with pytest.raises(CouldNotMeasure) as refused:
        team_project.own_team_map(root)
    assert refused.value.path == root / MAP


# --- the typed answer, the command line and the printed bytes --------------------------------


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_typed_answer_says_where_the_clone_of_each_service_is(
    root: Path, layout: str
) -> None:
    """What the page and the docs command take from it, for a service with no clone too."""
    team = made(root, layout, cloned=False)
    found = team_project.find_team_project(root / "team")
    assert found is not None
    assert (found.path, found.layout.value, found.docs_home, found.services_folder) == (
        team.project,
        layout,
        "docs",
        team.services,
    )
    services: Mapping[str, Path] = found.services
    assert services == {name: team.services / name for name in SERVICES}


def test_a_monorepos_service_is_named_by_its_path(root: Path) -> None:
    shop = repository(root / "shop")
    write(shop / ".ai" / "service-folders.txt", "apps/web\n")
    write(shop / MAP, map_text([("apps/web", "-")]))
    write(shop / "apps" / "web" / "app.py", "print()\n")
    git(shop, "add", "-A")
    found = team_project.find_team_project(shop / "apps" / "web")
    assert found is not None
    assert found.layout is team_project.Layout.MONOREPO
    assert found.services == {"apps/web": shop / "apps" / "web"}


@pytest.mark.parametrize("encoding", ["ascii", "cp1252"])
def test_the_paths_are_printed_letter_for_letter_whatever_the_console_writes(
    root: Path, monkeypatch: pytest.MonkeyPatch, encoding: str
) -> None:
    team = made(root, "parent")
    written = io.BytesIO()
    # Process state: a console with an encoding of its own, as Windows gives one.
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(written, encoding=encoding))
    code = main(["team-project", "where", "--from", str(team.services / "api")])
    assert (code, written.getvalue().decode("utf-8").splitlines()) == (0, answer(team))


@pytest.mark.parametrize(
    ("char", "shown"),
    [
        ("\x00", "?"),
        ("\t", "?"),
        ("\u009b", "?"),
        ("\u00ad", "?"),
        ("\u202e", "?"),
        ("\u2028", "?"),
        ("\u2029", "?"),
        # A byte of a name that is no UTF-8, as Python hands it on.
        ("\udc85", "?"),
        (" ", " "),
        ("\u00a0", "\u00a0"),
        ("\u200d", "\u200d"),
        ("\u00c9", "\u00c9"),
        ("?", "?"),
    ],
)
def test_a_character_that_does_not_print_is_shown_as_a_question_mark(
    char: str, shown: str
) -> None:
    assert team_project.printed(f"a{char}b") == f"a{shown}b"


@pytest.mark.skipif(os.name == "nt", reason="Windows allows no such folder name")
@pytest.mark.parametrize("cut", ["\n", "\r", "\u0085", "\u2028", "\u2029", "\u009b"])
def test_a_path_that_would_print_as_two_lines_is_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str], cut: str
) -> None:
    """Cut in two, the path would name another folder, and its rest could pass for a line. Asked
    from a worktree elsewhere, only the services folder holds the character."""
    team = made(root, "parent")
    forged = root / f"team{cut}layout: specs"
    team.project.rename(forged)
    change = root / "change"
    git(forged, "worktree", "add", "-q", "-b", "change", str(change))
    for start in (forged / "api", change):
        run = where(capsys, start)
        assert_not_measured(run)
        assert not [ln for ln in run.lines if ln.startswith("layout: ")], run.out
    # Nor does a reason that names such a folder give a line of its own.
    plain = root / f"plain{cut}layout: specs"
    plain.mkdir()
    run = where(capsys, plain)
    assert_no_team(run)
    assert not [ln for ln in run.lines if ln.startswith("layout: ")], run.out


@pytest.mark.parametrize(
    "name",
    [
        "\u5b9f\u52d9\u3000\u30c1\u30fc\u30e0",
        "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645",
    ],
)
def test_a_path_that_is_only_spelled_with_a_rare_character_is_printed(
    root: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """A wide space, and the joiner that Persian words are spelled with: neither cuts a line, and
    a member cannot rename the folder of a whole disk."""
    team = made(root, "parent")
    team.project.rename(root / name)
    moved = Team("parent", root / name, root / name, team.host)
    assert_found(where(capsys, root / name / "api"), answer(moved))


@pytest.mark.parametrize(
    "words",
    [
        ("where", "--from", "team"),
        ("where", "--from", "{root}/absent"),
        ("where", "--from", "{root}/a file"),
        ("where", "--project", "{root}/team"),
        ("status", "--from", "{root}/team"),
        ("where", "--from", "{root}/team", "--write"),
    ],
)
def test_a_folder_that_cannot_be_asked_about_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], words: tuple[str, ...]
) -> None:
    made(root, "parent")
    write(root / "a file", "text\n")
    before = snapshot(root)
    code = main(["team-project", *(word.format(root=root) for word in words)])
    run = Run(code, capsys.readouterr().out)
    assert (run.code, len(run.lines)) == (2, 1), run.out
    flag = "--write" if "--write" in words else words[1]
    assert flag in run.out, run.out
    assert snapshot(root) == before


@pytest.mark.parametrize("action", ["where", "status"])
def test_an_action_without_its_folder_is_refused_by_the_parser(
    capsys: pytest.CaptureFixture[str], action: str
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["team-project", action])
    assert stopped.value.code == 2
    assert "--from" in capsys.readouterr().err
