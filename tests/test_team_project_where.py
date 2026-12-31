"""`team-project where`: the team project a folder belongs to, and the typed answer behind it
(team-progress-and-docs, design 1 and the docs home of design 5).

Every case drives the real CLI against real repositories: the hosts are bare repositories in the
test's own folder, and every checkout is a clone of one. Each path holds a space and letters
outside ASCII, because the two skills hand the printed paths on. An autouse fixture points git at
a global configuration of the test's own that allows no web address and starts no maintenance,
whose lock file could appear between two readings of a repository.
"""

from __future__ import annotations

import errno
import io
import json
import os
import re
import shlex
import subprocess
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
    TEAM_URL,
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


def with_the_address_of_the_map(clone: Path, host: Path) -> Path:
    """`clone` with the Clone URL that a map here has for `host` as the address of its `origin`, which
    git turns back into the place of `host` on this machine."""
    git(clone, "remote", "set-url", "origin", url(host.stem))
    git(clone, "config", f"url.{host.parent.as_posix()}/.insteadOf", TEAM_URL)
    return clone


def clone(host: Path, folder: Path) -> Path:
    folder.parent.mkdir(parents=True, exist_ok=True)
    git(folder.parent, "clone", "-q", "--no-local", str(host), folder.name)
    return with_the_address_of_the_map(folder, host)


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
    """Exit 1; the first line names what was looked at, and the second where to ask instead."""
    assert (run.code, run.lines[-1]) == (1, NOT_FOUND), run.out
    assert len(run.lines) == 3 and run.lines[1].strip(), run.out
    for name in named:
        assert name in run.lines[0], run.out


def assert_not_measured(run: Run, *named: str) -> None:
    assert (run.code, run.lines[-1]) == (2, NOT_MEASURED), run.out
    assert run.err == "", run.err
    for name in named:
        assert name in run.out, run.out


def assert_map_not_read(run: Run, project: Path) -> None:
    assert_not_measured(run, f"in {project}, {MAP}")


@dataclass(frozen=True)
class Unread:
    """Exit 2, with the file or folder that the answer names, a map file from its repository's top
    folder."""

    path: Path

    @property
    def named(self) -> str:
        top = self.path.parent.parent
        if self.path == top / MAP:
            return f"in {top}, {MAP}"
        return f"in {self.path.parent}, {self.path.name}"


# What a folder is told: the lines of a team project (`answer`), what does not read, or None, that
# no team project was found.
Told = list[str] | Unread | None


def assert_told(run: Run, told: Told) -> None:
    if told is None:
        assert_no_team(run)
    elif isinstance(told, Unread):
        assert_not_measured(run, told.named)
    else:
        assert_found(run, told)


def assert_each_told(
    root: Path, capsys: pytest.CaptureFixture[str], told: Mapping[str, Told]
) -> None:
    for start, expected in told.items():
        assert (root / start).is_dir(), start
        assert_told(where(capsys, root / start), expected)


# --- the four rules -------------------------------------------------------------------------


def keep_in_the_rules_file(project: Path) -> None:
    """The old layout, committed."""
    (project / MAP).rename(project / "AGENTS.md")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "the map in the rules file")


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


NOTE = "note: the remote of api is not the Clone URL that the team map has for it: "
UNREAD_NOTE = (
    "note: the remote of api could not be read, and the team map has a Clone URL for it; make sure "
    "that it belongs to this team before you change the team project"
)


def assert_noted(run: Run, team: Team) -> None:
    """The team project all the same, and one note above the last line that shows no address."""
    expected = answer(team)
    assert (run.code, [*run.lines[:5], run.lines[-1]]) == (0, expected), run.out
    assert len(run.lines) == 7 and run.lines[5].startswith(NOTE), run.out
    for part in ("pass-word", "example.test", "api.git"):
        assert part not in run.out, run.out


@pytest.mark.parametrize("layout", ["parent", "specs"])
@pytest.mark.parametrize(
    "address", ["https://octocat:pass-word@example.test/octocat/api.git", "../api.git"]
)
def test_a_service_whose_remote_is_not_the_one_of_the_map_gets_a_note(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, address: str
) -> None:
    """It can be a repository of the member's own beside a project of another team. The controls: the
    team project itself, a service with the remote of the map, and that one written another way."""
    team = made(root, layout)
    api = team.services / "api"
    fix = root / "elsewhere" / "api-fix"
    git(api, "worktree", "add", "-q", "-b", "fix", str(fix))
    git(api, "remote", "set-url", "origin", "git@example.test:team/api.git")
    for folder in (api, fix):
        assert_found(where(capsys, folder), answer(team))
    git(api, "remote", "set-url", "origin", address)
    for folder in (api, api / "src", fix):
        assert_noted(where(capsys, folder), team)
    for folder in (team.project, team.services, team.services / "web"):
        assert_found(where(capsys, folder), answer(team))


def test_a_service_that_is_a_submodule_with_another_remote_gets_a_note_too(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its `.git` is a file, and git says where its settings lie."""
    team = made(root, "parent", cloned=False)
    bare(root / "hosts", "api", {"a.md": "a\n"})
    add_submodule(team.project, root / "hosts" / "api.git", "api")
    assert (team.project / "api" / ".git").is_file()  # positive precondition
    assert_noted(where(capsys, team.project / "api"), team)
    git(team.project / "api", "remote", "set-url", "origin", url("api"))
    assert_found(where(capsys, team.project / "api"), answer(team))


@pytest.mark.parametrize("state", ["no remote", "no clone url"])
def test_a_service_without_an_address_to_compare_gets_no_note(
    root: Path, capsys: pytest.CaptureFixture[str], state: str
) -> None:
    team = made(root, "parent")
    api = team.project / "api"
    if state == "no remote":
        git(api, "remote", "remove", "origin")
    else:
        git(api, "remote", "set-url", "origin", "https://example.test/octocat/api.git")
        write(team.project / MAP, map_text([("api", "-"), ("web", url("web"))]))
    assert_found(where(capsys, api), answer(team))


def unreadable_settings(repository: Path) -> None:
    """A name in another encoding, which git takes, in the settings of `repository`."""
    settings = repository / ".git" / "config"
    settings.write_bytes(settings.read_bytes() + b"[user]\n\tname = Andr\xe9\n")


@pytest.mark.parametrize("mapped", [True, False])
def test_a_service_whose_remote_could_not_be_read_gets_a_note(
    root: Path, capsys: pytest.CaptureFixture[str], mapped: bool
) -> None:
    """Nobody can say whose repository it is. The controls: the other service, the team project, and a
    map without an address to compare."""
    team = made(root, "parent")
    unreadable_settings(team.services / "api")
    if not mapped:
        write(team.project / MAP, map_text([("api", "-"), ("web", url("web"))]))
    lines = answer(team)
    noted = [*lines[:-1], *([UNREAD_NOTE] if mapped else []), lines[-1]]
    assert_found(where(capsys, team.services / "api"), noted)
    for folder in (team.project, team.services / "web"):
        assert_found(where(capsys, folder), lines)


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


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_repository_beside_the_services_is_told_which_team_project_to_ask(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """A new service that the map does not list yet, and a clone of one under another name: the answer
    names the folder to ask from, and that folder answers, also for a worktree of the new service that
    lies elsewhere. An extra checkout of the team project beside them is not named. The control: a
    repository elsewhere is told of no team project."""
    team = made(root, layout)
    new = repository(team.services / "billing", commit=True)
    renamed = clone(root / "hosts" / "web.git", team.services / "web-clone")
    away = root / "away" / "billing-change"
    git(new, "worktree", "add", "-q", "-b", "change", str(away))
    for extra in (False, True):
        if extra:
            checkout = str(team.services / "extra")
            git(team.project, "worktree", "add", "-q", "-b", "change", checkout)
        for folder, name in (
            (new, "billing"),
            (renamed, "web-clone"),
            (renamed / "src", "web-clone"),
            (away, away.name),
        ):
            run = where(capsys, folder)
            assert_no_team(run, name)
            named = f"own folder, which may be {team.project}: "
            assert named in run.lines[1], (extra, run.out)
    assert_found(where(capsys, team.project), answer(team))
    alone = where(capsys, repository(root / "alone", commit=True))
    assert_no_team(alone)
    assert str(team.project) not in alone.out, alone.out


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_the_checkout_that_holds_the_map_is_the_one_to_ask(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The main checkout of the team project stands on a commit without the map, and an extra
    checkout beside the services holds it: the answer names that one, which answers, and never the
    checkout that was asked. With the map back in the main checkout, that one is named again."""
    team = made(root, layout)
    new = repository(team.services / "billing", commit=True)
    extra = team.services / "extra"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(extra))
    git(team.project, "rm", "-q", MAP)
    git(team.project, "commit", "-q", "-m", "no map")
    named = f"own folder, which may be {extra}: "
    for folder in (new, team.project) if layout == "specs" else (new,):
        run = where(capsys, folder)
        assert_no_team(run, folder.name)
        assert named in run.lines[1], run.out
    assert f"team project: {extra}" in where(capsys, extra).lines
    git(team.project, "revert", "--no-edit", "HEAD")
    run = where(capsys, new)
    assert f"own folder, which may be {team.project}: " in run.lines[1], run.out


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
    for start in (".", "api", "web"):
        assert_found(where(capsys, team.services / start), answer(team))
    assert_found(where(capsys, change), answer(team, change))


@pytest.mark.parametrize(
    ("layout", "start"), [("parent", "."), ("specs", "."), ("specs", "specs")]
)
def test_a_map_kept_in_the_rules_file_is_found_from_the_team_project(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, start: str
) -> None:
    """The old layout, which `service-index --in-agents-md` keeps."""
    team = made(root, layout)
    keep_in_the_rules_file(team.project)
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


def rename_in_the_map(team: Team, old: str, new: str) -> None:
    text = (team.project / MAP).read_text(encoding="utf-8")
    assert f"| {old} |" in text
    write(team.project / MAP, text.replace(f"| {old} |", f"| {new} |"))


def composed_in_the_map_and_decomposed_on_the_disk(team: Team) -> Path:
    rename_in_the_map(team, "api", "\u00e9quipe")
    (team.services / "api").rename(team.services / "e\u0301quipe")
    return team.services / "e\u0301quipe"


def by_a_path_in_the_map(team: Team) -> Path:
    rename_in_the_map(team, "api", "apps/api")
    (team.services / "apps").mkdir()
    return (team.services / "api").rename(team.services / "apps" / "api")


def in_the_old_layout(team: Team) -> Path:
    keep_in_the_rules_file(team.project)
    return team.services / "api"


@pytest.mark.parametrize(
    "state",
    [
        inside_a_service,
        beside_a_bare_store,
        behind_a_link,
        in_other_letter_case,
        composed_in_the_map_and_decomposed_on_the_disk,
        by_a_path_in_the_map,
        in_the_old_layout,
        deeper_in_the_team_folder,
    ],
)
def test_a_folder_no_rule_ties_to_a_team_is_told_what_was_looked_at(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    state: Callable[[Team], Path],
) -> None:
    """Each is part of a team, so the text may not deny that: it names the repository whose map and
    name were looked at, which behind a link lies elsewhere. The team project's own folder, where
    the text sends the member, answers."""
    team = made(root, "specs")
    start = state(team)
    assert_no_team(where(capsys, start), str(start), str(start.resolve()))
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


def no_begin_marker(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    write(path, re.sub("<!-- lemmi-ai-kit:begin team-map [^\n]*\n", "", text))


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


def rules_that_are_gone(folder: Path) -> None:
    """The same link, and nobody has the file it leads to."""
    (folder / "AGENTS.md").symlink_to(Path("..", "AGENTS.md"))


def closed_folder(folder: Path) -> None:
    """Such as the data folder of a database that runs in a container as another user."""
    (folder / "pgdata").mkdir()
    (folder / "pgdata").chmod(0)


CLOSES = pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0, reason="needs a folder the user cannot read"
)
PIPES = pytest.mark.skipif(
    not hasattr(os, "mkfifo"), reason="the platform has no named pipes"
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
        for folder in root.rglob("*pgdata"):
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
    """It may be, or hold, the map, so the answer is never that there is none. A closed folder may
    hold it only where that folder lies in the one asked about."""
    alone = repository(root / "repositories" / "alone", commit=True)
    assert where(capsys, alone).code == 1  # positive precondition
    with opened_again(root):
        harm(alone)
        for start in (".",) if named == "pgdata" else (".", ".git"):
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


def hide(monkeypatch: pytest.MonkeyPatch, *hidden: Path) -> None:
    """Refuse every look at `hidden` and at what lies below, as the sandbox of an agent does: the
    folder around them still lists their names, and of a name that is not there the system still
    says so. Replaces code, because a mode bit can close a folder and never hide it."""
    named = [os.path.normcase(os.path.abspath(path)) for path in hidden]

    def refusing(
        real: Callable[..., os.stat_result],
    ) -> Callable[..., os.stat_result]:
        def stat_unless_refused(
            path: object, *args: object, **kwargs: object
        ) -> os.stat_result:
            answer = real(path, *args, **kwargs)
            if isinstance(path, (str, Path)):
                asked = os.path.normcase(os.path.abspath(path))
                if any(asked == one or asked.startswith(one + os.sep) for one in named):
                    raise PermissionError(errno.EPERM, "not permitted", str(path))
            return answer

        return stat_unless_refused

    monkeypatch.setattr(os, "stat", refusing(os.stat))
    monkeypatch.setattr(os, "lstat", refusing(os.lstat))


@CLOSES
@pytest.mark.parametrize("asked", ["service", "neighbour"])
def test_a_git_link_into_a_closed_folder_is_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str], asked: str
) -> None:
    """`.git` is a link to a store that another tool keeps in a folder of its own, and the system does
    not say what is there. The answer names the link: no bare system error, as on Python 3.11 from the
    service, and no word that there is no team project, as on 3.14. The control: with the folder open
    the service is found."""
    team = made(root, "parent")
    alone = repository(root / "elsewhere" / "alone", commit=True)
    linked = team.services / "api"
    if asked == "neighbour":
        linked = repository(alone.parent / "store", commit=True)
    stores = root / "stores"
    stores.mkdir()
    (linked / ".git").rename(stores / "one.git")
    (linked / ".git").symlink_to(stores / "one.git", target_is_directory=True)
    start = linked if asked == "service" else alone
    assert where(capsys, start).code == (0 if asked == "service" else 1)
    stores.chmod(0)
    try:
        assert_not_measured(where(capsys, start), f"in {linked}, .git")
    finally:
        stores.chmod(0o755)


@pytest.mark.parametrize(
    ("name", "may_be_the_project"),
    [(".ssh", False), ("notes.md", False), ("photos", False), ("store", True)],
)
def test_a_neighbour_that_the_system_hides_does_not_stop_the_answer(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    may_be_the_project: bool,
) -> None:
    """The team project is found beside it. With none there, a hidden repository may be it, and a
    file, a plain folder and a folder whose name begins with a dot are passed over."""
    team = made(root, "parent")
    alone = repository(root / "elsewhere" / "alone", commit=True)
    hidden = [team.services / name, alone.parent / name]
    for path in hidden:
        if may_be_the_project:
            repository(path)
        elif path.suffix:
            path.write_text("private", encoding="utf-8")
        else:
            path.mkdir()
    assert where(capsys, alone).code == 1  # positive precondition
    hide(monkeypatch, *hidden)
    with pytest.raises(PermissionError):  # positive precondition
        os.lstat(hidden[0])
    for start in (".", "api", "web"):
        assert_found(where(capsys, team.services / start), answer(team))
    run = where(capsys, alone)
    if may_be_the_project:
        assert_not_measured(run, str(alone.parent), name)
    else:
        assert_no_team(run)
    assert "Errno" not in run.out + run.err


@pytest.mark.parametrize(
    ("name", "damage"),
    [
        *[(MAP, damage) for damage in (no_markers, no_file)],
        *[
            (name, damage)
            for name in (MAP, "AGENTS.md")
            for damage in (no_end_marker, two_maps, no_service_column, no_text)
        ],
    ],
)
def test_a_map_of_another_team_that_does_not_read_does_not_hide_the_team_project(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
    damage: Callable[[Path], None],
) -> None:
    """The kit's marker makes a rules file a map like the map file."""
    team = made(root, "specs")
    other = repository(team.services / "other", str(team.host), commit=True)
    rows = [("billing", url("billing"))]
    write(other / name, map_text(rows, SPECS_LOCATION))
    damage(other / name)
    for start in (".", "api"):
        assert_found(where(capsys, team.services / start), answer(team))
    # From a repository neither of the two is known to list, that map is what is missing.
    unlisted = repository(team.services / "alone", commit=True)
    repository(team.services / "billing", commit=True)
    unread = Unread(other / name)
    assert_told(where(capsys, team.services / "billing"), unread)
    assert_told(where(capsys, unlisted), unread)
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


@pytest.mark.parametrize(
    "harm",
    [open_code_block, another_encoding, rules_of_the_team, rules_that_are_gone],
)
def test_rules_without_the_kits_marker_are_no_map_of_a_neighbour(
    root: Path, capsys: pytest.CaptureFixture[str], harm: Callable[[Path], None]
) -> None:
    """Whatever does not read in them. Asked about itself that repository cannot tell."""
    team = made(root, "specs", cloned=False)
    other = repository(team.services / "other", commit=True)
    alone = repository(team.services / "alone", commit=True)
    harm(other)
    unread = Unread(other / "AGENTS.md")
    for start, told in ((".", answer(team)), ("alone", None), ("other", unread)):
        assert_told(where(capsys, team.services / start), told)
    (team.project).rename(root / "elsewhere")
    assert_told(where(capsys, team.services), None)
    assert_told(where(capsys, alone), None)


# --- a map says itself where its services lie ----------------------------------------------


def beside_a_monorepo(root: Path) -> dict[str, Told]:
    """A service of a monorepo is no repository, so a neighbour of that name is another thing."""
    found = answer(made(root, "monorepo"))
    repository(root / "web", commit=True)
    return {"web": None, ".": None, "team": found, "team/web": found}


def beside_a_project_that_has_no_clone_of_it_yet(root: Path) -> dict[str, Told]:
    found = answer(made(root, "parent", cloned=False))
    repository(root / "web", commit=True)
    return {"web": None, ".": None, "team": found}


def beside_a_monorepo_with_a_service_of_that_name(root: Path) -> dict[str, Told]:
    team = made(root, "specs")
    shop = repository(team.services / "shop", str(team.host), commit=True)
    write(shop / ".ai" / "service-folders.txt", "web\n")
    write(shop / MAP, map_text([("web", "-")]))
    found = answer(team)
    return {"team": found, "team/specs": found, "team/api": found, "team/web": found}


def a_submodule_of_the_specs_repository(root: Path) -> dict[str, Told]:
    """Under the name of a service, which then lies in two places."""
    team = made(root, "specs")
    add_submodule(team.project, root / "hosts" / "web.git", "web")
    starts = (".", "specs", "api", "api/src", "web")
    told: dict[str, Told] = {f"team/{start}": answer(team) for start in starts}
    return told | {"team/specs/web": None}


def a_worktree_of_a_service_in_the_specs_repository(root: Path) -> dict[str, Told]:
    team = made(root, "specs")
    inside = team.project / "web"
    git(team.services / "web", "worktree", "add", "-q", "-b", "fix", str(inside))
    starts = (".", "specs", "specs/web", "api", "web")
    return {f"team/{start}": answer(team) for start in starts}


def a_copy_of_the_map_in_a_service(root: Path) -> dict[str, Told]:
    team = made(root, "parent")
    write(team.services / "api" / MAP, (team.project / MAP).read_text(encoding="utf-8"))
    return {"team": answer(team), "team/web": answer(team)}


def a_folder_for_one_change(root: Path) -> dict[str, Told]:
    """With a worktree of each repository in it; `web` has none, and lies with the main ones."""
    team = made(root, "specs")
    for name in ("specs", "api"):
        there = root / "pay" / name
        git(team.services / name, "worktree", "add", "-q", "-b", "pay", str(there))
    there = answer(team, root / "pay" / "specs")
    here = answer(team)
    return {
        "pay": there,
        "pay/specs": there,
        "pay/api": there,
        "team": here,
        "team/specs": here,
        "team/api": here,
        "team/web": here,
    }


def a_change_with_a_worktree_of_a_service_in_it(root: Path) -> dict[str, Told]:
    team = made(root, "parent")
    change = root / "change"
    git(team.project, "worktree", "add", "-q", "-b", "pay", str(change))
    git(team.project / "api", "worktree", "add", "-q", "-b", "pay", str(change / "api"))
    there = answer(team, change)
    return {"change": there, "change/api": there, "team/api": answer(team)}


def two_teams_in_a_home_folder_kept_in_git(root: Path) -> dict[str, Told]:
    """The one lies in it directly, the other in a plain folder below."""
    here = answer(made(root, "specs"))
    repository(root / "team")
    work = root / "team" / "work"
    (work / "notes").mkdir(parents=True)
    there = answer(made(work, "specs"))
    return {
        "team": here,
        "team/specs": here,
        "team/api": here,
        "team/work": None,
        "team/work/notes": None,
        "team/work/team": there,
        "team/work/team/specs": there,
        "team/work/team/api": there,
    }


def a_team_folder_in_git_before_a_service_is_cloned(root: Path) -> dict[str, Told]:
    team = made(root, "specs", cloned=False)
    repository(team.services)
    (team.services / "notes").mkdir()
    found = answer(team)
    return {"team": found, "team/specs": found, "team/notes": None}


def a_submodule_of_a_team_folder_before_a_service_is_cloned(
    root: Path,
) -> dict[str, Told]:
    """A repository may hold the specs repository so for any reason."""
    team = made(root, "specs", cloned=False)
    team.project.rename(root / "elsewhere")
    repository(team.services)
    add_submodule(team.services, team.host, "specs")
    return {"team": None, "team/specs": answer(team)}


def a_worktree_in_a_team_folder_before_a_service_is_cloned(
    root: Path,
) -> dict[str, Told]:
    team = made(root, "specs")
    change = repository(root / "other") / "specs"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    return {"other": None, "other/specs": answer(team, change)}


def a_worktree_in_a_plain_folder_before_a_service_is_cloned(
    root: Path,
) -> dict[str, Told]:
    team = made(root, "specs")
    change = root / "pay" / "specs"
    git(team.project, "worktree", "add", "-q", "-b", "pay", str(change))
    there = answer(team, change)
    return {"pay": there, "pay/specs": there}


def a_submodule_in_a_plain_folder_of_no_team(root: Path) -> dict[str, Told]:
    team = made(root, "specs")
    alone = repository(root / "alone", commit=True)
    add_submodule(alone, team.host, "third_party/specs")
    return {"alone": None, "alone/third_party": None, "team": answer(team)}


def a_worktree_of_the_team_folders_own_repository(root: Path) -> dict[str, Told]:
    team = made(root, "specs")
    repository(team.services)
    git(team.services, "commit", "-q", "--allow-empty", "-m", "first")
    git(team.services, "worktree", "add", "-q", "-b", "other", str(root / "other"))
    return {"other": None, "team": answer(team)}


def a_name_that_begins_with_a_dot(root: Path) -> dict[str, Told]:
    team = made(root, "specs")
    dotted = team.project.rename(team.services / ".specs")
    found = answer(team, dotted)
    return {"team": found, "team/.specs": found, "team/api": found, "team/web": found}


def a_link_in_the_place_of_the_specs_repository(root: Path) -> dict[str, Told]:
    """A limit: its services are then looked for beside the place it leads to."""
    team = made(root, "specs")
    real = root / "elsewhere" / "specs"
    real.parent.mkdir()
    team.project.rename(real)
    team.project.symlink_to(real, target_is_directory=True)
    there = answer(Team("specs", real, real.parent, team.host))
    return {"team": None, "team/api": None, "team/specs": there}


def a_declaration_that_git_does_not_track(root: Path) -> dict[str, Told]:
    """It is no monorepo by that, also before the first clone of a service."""
    team = made(root, "parent", cloned=False)
    write(team.project / ".ai" / "service-folders.txt", "api\nweb\n")
    return {"team": answer(team)}


@pytest.mark.parametrize(
    "world",
    [
        beside_a_monorepo,
        beside_a_project_that_has_no_clone_of_it_yet,
        beside_a_monorepo_with_a_service_of_that_name,
        a_submodule_of_the_specs_repository,
        a_worktree_of_a_service_in_the_specs_repository,
        a_copy_of_the_map_in_a_service,
        a_folder_for_one_change,
        a_change_with_a_worktree_of_a_service_in_it,
        two_teams_in_a_home_folder_kept_in_git,
        a_team_folder_in_git_before_a_service_is_cloned,
        a_submodule_of_a_team_folder_before_a_service_is_cloned,
        a_worktree_in_a_team_folder_before_a_service_is_cloned,
        a_worktree_in_a_plain_folder_before_a_service_is_cloned,
        a_submodule_in_a_plain_folder_of_no_team,
        a_worktree_of_the_team_folders_own_repository,
        a_name_that_begins_with_a_dot,
        a_link_in_the_place_of_the_specs_repository,
        a_declaration_that_git_does_not_track,
    ],
)
def test_the_map_and_not_what_lies_around_decides(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    world: Callable[[Path], dict[str, Told]],
) -> None:
    """Each folder that can ask, with what it is told."""
    assert_each_told(root, capsys, world(root))


MAP_DAMAGES = [no_end_marker, two_maps, no_service_column, no_text, no_location]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("damage", MAP_DAMAGES)
def test_a_worktree_whose_own_map_does_not_read_is_not_answered_with_another_checkout(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    damage: Callable[[Path], None],
) -> None:
    """The old layout, in which every repository may have the file that holds the map."""
    team = made(root, layout)
    keep_in_the_rules_file(team.project)
    change = root / "change"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    damage(change / "AGENTS.md")
    assert_told(where(capsys, change), Unread(change / "AGENTS.md"))
    assert_told(where(capsys, change / ".ai"), Unread(change / "AGENTS.md"))
    assert_told(where(capsys, team.project), answer(team))


def open_at_the_end(path: Path) -> None:
    """A code block that never closes, below a sound map."""
    write(path, path.read_text(encoding="utf-8") + "\n```\nuv run pytest\n")


@pytest.mark.parametrize(
    ("damage", "names"),
    [
        *[
            (harm, True)
            for harm in (no_begin_marker, no_end_marker, two_maps, no_location)
        ],
        (open_at_the_end, True),
        # A limit: where no service name can be read, it is no more than any rules file.
        *[(harm, False) for harm in (no_service_column, no_text)],
    ],
)
def test_a_project_whose_own_map_does_not_read_is_not_answered_with_the_team_that_lists_it(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], None],
    names: bool,
) -> None:
    """A monorepo that is a service of one team and the project of another, in the old layout."""
    team = made(root, "specs")
    shop = team.services / "api"
    write(shop / ".ai" / "service-folders.txt", "src\n")
    write(shop / "AGENTS.md", map_text([("src", "-")]))
    git(shop, "add", "-A")
    git(shop, "commit", "-q", "-m", "a map of its own")
    own = answer(Team("monorepo", shop, shop, team.host))
    assert_each_told(team.services, capsys, {"api": own, "api/src": own})
    damage(shop / "AGENTS.md")
    told = Unread(shop / "AGENTS.md") if names else answer(team)
    others = {".": answer(team), "web": answer(team)}
    assert_each_told(team.services, capsys, {"api": told, "api/src": told, **others})


@pytest.mark.parametrize("harm", [pointer_alone, open_code_block, another_encoding])
def test_a_worktree_without_a_map_whose_rules_do_not_read_is_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str], harm: Callable[[Path], None]
) -> None:
    """The commit it is on may have kept the map there."""
    team = made(root, "parent")
    before_the_map(team.project)
    git(team.project, "checkout", "-q", "main")
    old = root / "old"
    git(team.project, "worktree", "add", "-q", str(old), "old")
    assert_told(where(capsys, old), answer(team))  # positive precondition
    harm(old)
    assert_told(where(capsys, old), Unread(old / "AGENTS.md"))


@pytest.mark.parametrize(
    "damage", [no_begin_marker, no_end_marker, two_maps, no_location]
)
def test_of_two_maps_in_rules_files_the_one_that_reads_is_not_picked(
    root: Path, capsys: pytest.CaptureFixture[str], damage: Callable[[Path], None]
) -> None:
    """The old layout again, and a worktree of the specs repository beside it: it may be the older
    one. The services can still be read in each of these maps."""
    team = made(root, "specs")
    keep_in_the_rules_file(team.project)
    old = team.services / "specs-old"
    git(team.project, "worktree", "add", "-q", "-b", "old", str(old))
    maps = f"specs{os.sep}AGENTS.md", f"specs-old{os.sep}AGENTS.md"
    for start in (".", "api"):
        run = where(capsys, team.services / start)
        assert_told(run, Unread(team.project / "AGENTS.md"))
        assert all(Path(name).as_posix() in run.out for name in maps), run.out
    damage(team.project / "AGENTS.md")
    unread = Unread(team.project / "AGENTS.md")
    told = {".": unread, "specs": unread, "api": unread, "web": unread}
    assert_each_told(team.services, capsys, {**told, "specs-old": answer(team, old)})


@pytest.mark.parametrize("damage", MAP_DAMAGES)
def test_a_map_that_may_list_the_repository_goes_before_a_project_found_inside_it(
    root: Path, capsys: pytest.CaptureFixture[str], damage: Callable[[Path], None]
) -> None:
    """A service that holds the specs repository and another service as submodules: a change would
    be made in the submodule."""
    team = made(root, "specs")
    api = team.services / "api"
    add_submodule(api, team.host, "specs")
    add_submodule(api, root / "hosts" / "web.git", "web")
    inside = answer(Team("specs", api / "specs", api, team.host))
    damage(team.project / MAP)
    unread = Unread(team.project / MAP)
    told = {".": unread, "api": unread, "api/src": unread, "api/specs": inside}
    assert_each_told(team.services, capsys, told)


@pytest.mark.parametrize(
    ("in_git", "service", "damage", "stops"),
    [
        (True, "billing", no_text, True),
        (True, "team", no_end_marker, True),
        # The names can be read, and the team folder's is none of them.
        (True, "billing", no_end_marker, False),
        (False, "billing", no_text, False),
        (False, "team", no_end_marker, False),
    ],
)
def test_a_map_that_does_not_read_beside_a_team_folder_counts_only_where_it_may_list_it(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    in_git: bool,
    service: str,
    damage: Callable[[Path], None],
    stops: bool,
) -> None:
    """The map of another team may list the repository around as a service; a plain folder is none."""
    team = made(root, "specs")
    other = repository(root / "other", commit=True)
    write(other / MAP, map_text([(service, url(service))], SPECS_LOCATION))
    damage(other / MAP)
    if in_git:
        repository(team.services)
    told = {start: answer(team) for start in ("specs", "api")}
    folder = {".": Unread(other / MAP) if stops else answer(team)}
    assert_each_told(team.services, capsys, {**told, **folder})


def test_a_service_whose_map_is_in_the_rules_file_is_no_team_folder_either(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "specs")
    api = team.services / "api"
    add_submodule(api, team.host, "specs")
    add_submodule(api, root / "hosts" / "web.git", "web")
    keep_in_the_rules_file(team.project)
    told = {".": answer(team), "api": None, "api/src": None}
    assert_each_told(team.services, capsys, told)
    # The first line has a second part, on what lies in the folder, only where that was asked:
    # here `api/specs` does hold the map of a service that lies there.
    fix = root / "fix"
    git(api, "worktree", "add", "-q", "-b", "fix", str(fix))
    for start in (api, api / "src", fix):
        assert ";" not in where(capsys, start).lines[0]
    assert ";" in where(capsys, repository(root / "alone", commit=True)).lines[0]


@pytest.mark.parametrize("layout", ["parent", "specs"])
@pytest.mark.parametrize("name", [".ai", MAP])
def test_a_link_of_a_service_to_the_teams_map_stands_in_the_way_of_that_service_alone(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, name: str
) -> None:
    """Without the link, which the answer names, that service has its answer too. No service is
    known by the link, so a repository that the team's map does not list is still told so."""
    team = made(root, layout)
    repository(team.services / "mine", commit=True)
    api = team.services / "api"
    (api / ".ai").rename(root / "kept apart")
    (api / name).parent.mkdir(exist_ok=True)
    link = api / name
    link.symlink_to(os.path.relpath(team.project / name, link.parent))
    project = os.path.relpath(team.project, team.services)
    others: dict[str, Told] = {
        start: answer(team) for start in (".", project, "web", "web/src")
    }
    others["mine"] = None
    assert_each_told(team.services, capsys, others)
    for start in ("api", "api/src"):
        run = where(capsys, team.services / start)
        assert_told(run, Unread(api / MAP))
        assert f" {name} " in run.out, run.out
    link.unlink()
    assert_each_told(team.services, capsys, {**others, "api": answer(team)})


@pytest.mark.parametrize("target", [".ai", "../../elsewhere", "absent"])
def test_a_link_of_a_service_that_leads_to_no_map_stops_that_service_alone(
    root: Path, capsys: pytest.CaptureFixture[str], target: str
) -> None:
    """In a circle, to a folder of no team, and nowhere."""
    team = made(root, "specs")
    api = team.services / "api"
    (api / ".ai").rename(root / "kept apart")
    write(root / "elsewhere" / "team-map.md", "# Notes\n")
    (api / ".ai").symlink_to(target)
    told: dict[str, Told] = {start: answer(team) for start in (".", "specs", "web")}
    assert_each_told(team.services, capsys, told)
    told = {"api": answer(team) if target == "absent" else Unread(api / MAP)}
    assert_each_told(team.services, capsys, told)


def test_a_map_that_a_link_of_the_specs_repository_leads_out_to_is_not_read(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It lies in a plain folder, so no other repository answers for it."""
    team = made(root, "specs")
    (team.project / ".ai").rename(team.services / "shared")
    (team.project / ".ai").symlink_to(Path("..", "shared"))
    unread = Unread(team.project / MAP)
    told = {start: unread for start in (".", "specs", "api")}
    assert_each_told(team.services, capsys, told)


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_link_to_the_teams_rules_file_is_no_map_of_the_service_that_holds_it(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The old layout: from a service its map is not found, and the link changes nothing in that."""
    team = made(root, layout)
    keep_in_the_rules_file(team.project)
    rules = Path("..", os.path.relpath(team.project / "AGENTS.md", team.services))
    api = team.services / "api"
    (api / "AGENTS.md").symlink_to(rules)
    told = {".": answer(team), "web": None, "api": Unread(api / "AGENTS.md")}
    assert_each_told(team.services, capsys, told)
    if layout == "specs":
        # Before a service of the map is cloned, and another repository has the link.
        api.rename(team.services / "mine")
        (team.services / "web").rename(root / "kept apart")
        assert_told(where(capsys, team.services), answer(team))


@pytest.mark.parametrize("layout", ["parent", "specs"])
@pytest.mark.parametrize("name", [".ai", MAP, "AGENTS.md"])
def test_a_map_of_a_repository_inside_a_service_is_not_the_map_of_that_service(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, name: str
) -> None:
    """The team project as a submodule of a service, and a link to its map. A link of the rules file
    alone is as good as none, since every repository may share its rules so."""
    team = made(root, layout)
    api = team.services / "api"
    alone = clone(root / "hosts" / "api.git", root / "alone")
    for holder in (api, alone):
        add_submodule(holder, team.host, "shared")
        if name == "AGENTS.md":
            keep_in_the_rules_file(holder / "shared")
        (holder / ".ai").rename(root / f"{holder.name} kept apart")
        link = holder / name
        link.parent.mkdir(exist_ok=True)
        link.symlink_to(os.path.relpath(holder / "shared" / name, link.parent))
    in_rules = name == "AGENTS.md"
    project = os.path.relpath(team.project, team.services)
    told: dict[str, Told] = {start: answer(team) for start in (".", project, "web")}
    told |= {
        start: answer(team) if in_rules else Unread(api / MAP)
        for start in ("api", "api/src")
    }
    assert_each_told(team.services, capsys, told)
    run = where(capsys, alone)
    assert_told(run, None if in_rules else Unread(alone / MAP))
    if not in_rules:  # The link itself is named, since it is what has to go.
        assert f" {name} " in run.out, run.out


@pytest.mark.parametrize("in_git", [True, False])
def test_a_team_folder_that_links_to_the_map_of_the_specs_repository_is_no_team_project(
    root: Path, capsys: pytest.CaptureFixture[str], in_git: bool
) -> None:
    team = made(root, "specs")
    if in_git:
        repository(team.services)
    link = team.services / ".ai"
    link.symlink_to(Path("specs", ".ai"))
    told: dict[str, Told] = {start: answer(team) for start in ("specs", "api", "web")}
    assert_each_told(team.services, capsys, {**told, ".": Unread(team.services / MAP)})
    link.unlink()
    assert_told(where(capsys, team.services), answer(team))


def test_a_kit_folder_that_is_a_submodule_holds_the_projects_own_map(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No link leads to it: it lies where the team project has its map."""
    team = made(root, "specs")
    files = {
        path.removeprefix(".ai/"): text
        for path, text in team_files("specs").items()
        if path.startswith(".ai/")
    }
    git(team.project, "rm", "-rq", ".ai")
    add_submodule(team.project, bare(root / "hosts", "kit", files), ".ai")
    assert (team.project / ".ai" / ".git").is_file()  # positive precondition
    told = {start: answer(team) for start in (".", "specs", "api")}
    assert_each_told(team.services, capsys, told)


def test_services_of_a_map_that_a_link_leads_to_in_a_submodule_are_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody can tell whose map that is, so no service is told that it has no team."""
    team = made(root, "specs")
    files = {"team-map.md": (team.project / MAP).read_text(encoding="utf-8")}
    add_submodule(team.project, bare(root / "hosts", "kit", files), "kit")
    assert_found(where(capsys, team.services / "api"), answer(team))  # the control
    (team.project / MAP).unlink()
    (team.project / MAP).symlink_to(Path("..", "kit", "team-map.md"))
    told = Unread(team.project / MAP)
    starts = (".", "specs", "api", "web")
    assert_each_told(team.services, capsys, dict.fromkeys(starts, told))


def test_a_service_with_a_copied_pointer_and_a_table_of_its_own_keeps_its_answer(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Any table may have a `Service` column. Inside the markers it is the team map's."""
    team = made(root, "specs")
    api = team.services / "api"
    pointer_alone(api)
    rules = (api / "AGENTS.md").read_text(encoding="utf-8")
    table = "\n| Service | Port |\n| --- | --- |\n| postgres | 5432 |\n"
    told: dict[str, Told] = {start: answer(team) for start in (".", "api", "web")}
    twice = f"{rules}\n{table}\n{rules}"
    for text in (f"{rules}\n{table}", f"{table}\n{rules}", twice):
        write(api / "AGENTS.md", text)
        assert_each_told(team.services, capsys, told)
    write(
        api / "AGENTS.md",
        rules.replace("\n<!-- lemmi-ai-kit:end", f"{table}\n<!-- lemmi-ai-kit:end"),
    )
    assert_told(where(capsys, api), Unread(api / "AGENTS.md"))


def test_a_service_whose_rules_are_the_teams_own_file_keeps_its_answer(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team's rules file still has the older map beside the map file, a move that stopped half
    way. The link leads out of the service, so nothing in that file is the service's own."""
    team = made(root, "specs")
    older = (team.project / MAP).read_text(encoding="utf-8")
    write(team.project / "AGENTS.md", older)
    told: dict[str, Told] = {s: answer(team) for s in (".", "specs", "api", "web")}
    assert_each_told(team.services, capsys, told)  # the control
    rules = team.services / "api" / "AGENTS.md"
    rules.symlink_to(Path("..", "specs", "AGENTS.md"))
    assert_each_told(team.services, capsys, told)


def test_a_neighbour_whose_map_lies_in_its_submodule_takes_no_answer_from_a_team_folder(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "specs")
    repository(team.services)
    told: dict[str, Told] = {s: answer(team) for s in (".", "specs", "api", "web")}
    assert_each_told(team.services, capsys, told)  # the control
    other = repository(root / "other", commit=True)
    files = {"team-map.md": map_text([("billing", url("billing"))], SPECS_LOCATION)}
    add_submodule(other, bare(root / "hosts", "kit", files), "kit")
    (other / ".ai").mkdir()
    (other / MAP).symlink_to(Path("..", "kit", "team-map.md"))
    assert_each_told(team.services, capsys, told)
    assert_told(where(capsys, other), Unread(other / MAP))


def test_the_command_that_an_answer_prints_works_in_the_folder_that_it_names(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs, CH-05: two members changed one row of the map."""
    team = made(root, "specs")
    row = (team.project / MAP).read_text(encoding="utf-8")
    git(team.project, "checkout", "-q", "-b", "theirs")
    write(team.project / MAP, row.replace("| api | - |", "| api | One |"))
    git(team.project, "commit", "-q", "-am", "one")
    git(team.project, "checkout", "-q", "main")
    write(team.project / MAP, row.replace("| api | - |", "| api | Two |"))
    git(team.project, "checkout", "-q", "-m", "theirs")  # merges, and says no error
    for start in (team.services, team.services / "api", team.project):
        run = where(capsys, start)
        assert_map_not_read(run, team.project)
    found = re.match(rf"in (.+), {re.escape(MAP)}:.*?`git ([^`]*)`", run.out)
    assert found is not None, run.out
    command = found[2].replace("<default branch>", "main")
    git(Path(found[1]), *shlex.split(command))
    assert_found(where(capsys, team.project), answer(team))


def where_within_a_minute(folder: Path) -> Run:
    """In a process of its own: a run that waits for a pipe would hold the tests for ever."""
    words = ("-B", "-m", "lemmi_ai_kit", "team-project", "where", "--from", str(folder))
    done = subprocess.run(
        [sys.executable, *words],
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    return Run(done.returncode, done.stdout, done.stderr)


@PIPES
@pytest.mark.parametrize("name", [MAP, "AGENTS.md"])
def test_a_named_pipe_in_the_place_of_a_map_holds_no_run(root: Path, name: str) -> None:
    team = made(root, "specs")
    (team.project / MAP).unlink()
    os.mkfifo(team.project / name)
    told = Unread(team.project / name) if name == MAP else None
    for start in (".", "specs", "api"):
        assert_told(where_within_a_minute(team.services / start), told)


@CLOSES
def test_a_closed_folder_of_the_desktop_is_no_repository_nobody_could_read(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its name begins with a dot, as that of the trash on a disk does. A folder with a name of its
    own may be the team project."""
    plain = root / "plain"
    alone = repository(plain / "alone", commit=True)
    with opened_again(root):
        (plain / ".pgdata").mkdir(mode=0)
        assert_each_told(root, capsys, {"plain": None, "plain/alone": None})
        closed_folder(plain)
        for folder in (plain, alone):
            assert_told(where(capsys, folder), Unread(plain / "pgdata" / ".git"))


@CLOSES
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_team_folder_that_cannot_be_listed_may_hold_the_team_project(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """In the parent layout the map lies in the folder itself, and no list of it is needed."""
    team = made(root, layout)
    team.services.chmod(0o311)
    told = answer(team) if layout == "parent" else Unread(team.services)
    try:
        for start in (".", "api"):
            assert_told(where(capsys, team.services / start), told)
        assert_told(where(capsys, team.project), answer(team))
    finally:
        team.services.chmod(0o755)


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


def a_service_with_a_repository_of_its_own(team: Team) -> Path:
    """The lead's list is in git, so it decides here as it does for `status`."""
    git(team.project / "web", "init", "-q", "-b", "main")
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
        a_service_with_a_repository_of_its_own,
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


def test_a_map_with_a_clone_url_is_no_monorepo_before_the_first_clone_either(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`status` lists the same services as missing. The controls: a map without a clone URL, and one
    with a row for a folder of the project itself, are a monorepo's as before."""
    team = made(root, "parent", cloned=False)
    write(team.project / "package.json", '{"workspaces": ["tools"]}\n')
    write(team.project / "tools" / "lint.js", "lint()\n")
    git(team.project, "add", "-f", "package.json", "tools/lint.js")
    git(team.project, "commit", "-q", "-m", "tools")
    assert_found(where(capsys, team.project), answer(team))
    assert main(["team-project", "status", "--project", str(team.project)]) == 1
    assert "api: missing" in capsys.readouterr().out.splitlines()
    monorepo = Team("monorepo", team.project, team.services, team.host)
    for rows in ([("tools", "-")], [("tools", "-"), ("api", url("api"))]):
        write(team.project / MAP, map_text(rows))
        assert_found(where(capsys, team.project), answer(monorepo))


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


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_worktree_inside_a_checkout_of_a_bare_repository_has_the_services_of_that_one(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """A member who keeps the project as a bare store with worktrees, and the skills, which make each
    change in a worktree inside the project. The last one lies in another change."""
    team = made(root, layout, cloned=False)
    team.project.rename(root / "kept apart")
    store = root / "store.git"
    git(root, "clone", "-q", "--bare", "--no-local", str(team.host), store.name)
    git(store, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    git(store, "fetch", "-q")
    git(store, "remote", "set-head", "origin", "--auto")
    git(store, "worktree", "add", "-q", str(team.project), "main")
    for name in SERVICES:
        clone(bare(root / "hosts", name, {"a.md": "a\n"}), team.services / name)
    change = team.project / ".ai" / "tmp" / "changes" / "payment-flow"
    again = change / ".ai" / "tmp" / "changes" / "again"
    for number, folder in enumerate((change, again)):
        git(store, "worktree", "add", "-q", "-b", f"change-{number}", str(folder))
    for folder in (team.project, change, again):
        assert_found(where(capsys, folder), answer(team, folder))
    for folder in (team.services / "api", team.services / "web"):
        assert_found(where(capsys, folder), answer(team))


@pytest.mark.parametrize("store", [".git", ".bare", "store.git", "."])
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_worktrees_beside_their_bare_store_have_the_services_of_their_own_place(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, store: str
) -> None:
    """git lists a store in `kept/.git` as `kept`, which is no worktree and has no services."""
    host = made(root, layout, cloned=False).host
    kept = root / "kept"
    kept.mkdir()
    git(kept, "clone", "-q", "--bare", "--no-local", str(host), store)
    if store == ".bare":
        write(kept / ".git", "gitdir: ./.bare\n")
    git(
        kept / store,
        "config",
        "remote.origin.fetch",
        "+refs/heads/*:refs/remotes/origin/*",
    )
    git(kept / store, "fetch", "-q", "origin")
    git(kept / store, "remote", "set-head", "origin", "--auto")
    main, fix = kept / "main", kept / "fix"
    change = main / ".ai" / "tmp" / "changes" / "payment-flow"
    git(kept / store, "worktree", "add", "-q", str(main), "main")
    for folder in (fix, change):
        git(kept / store, "worktree", "add", "-q", "-b", folder.name, str(folder))
    services = {f: f if layout == "parent" else kept for f in (main, fix)}
    for name in SERVICES:
        clone(bare(root / "hosts", name, {"a.md": "a\n"}), services[main] / name)
    for folder, checkout in ((main, main), (fix, fix), (change, main)):
        team = Team(layout, folder, services[checkout], host)
        assert_found(where(capsys, folder), answer(team))


def test_a_worktree_inside_one_that_lost_its_git_file_stands_for_itself(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Git still lists the lost one, but it is a plain folder now."""
    team = made(root, "specs", cloned=False)
    store = root / "store.git"
    git(root, "clone", "-q", "--bare", "--no-local", str(team.host), store.name)
    git(store, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    git(store, "fetch", "-q")
    git(store, "remote", "set-head", "origin", "--auto")
    lost = root / "other" / "lost"
    change = lost / "changes" / "payment-flow"
    for number, folder in enumerate((lost, change)):
        git(store, "worktree", "add", "-q", "-b", f"change-{number}", str(folder))
    around = Team(team.layout, change, lost.parent, team.host)
    assert_found(where(capsys, change), answer(around))
    (lost / ".git").unlink()
    alone = Team(team.layout, change, change.parent, team.host)
    assert_found(where(capsys, change), answer(alone))


def test_a_service_that_is_a_submodule_is_found(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent", cloned=False)
    host = bare(root / "hosts", "api", {"a.md": "a\n"})
    add_submodule(team.project, host, "api")
    with_the_address_of_the_map(team.services / "api", host)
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
    """A worktree under the service's own name, whose repository was moved away, its remote with it."""
    team = made(root, "parent", cloned=False)
    source = clone(bare(root / "hosts", "api", {"a.md": "a\n"}), root / "src" / "main")
    git(source, "worktree", "add", "-q", "-b", "work", str(team.services / "api"))
    source.rename(root / "src" / "moved")
    lines = answer(team)
    assert_found(
        where(capsys, team.services / "api"), [*lines[:-1], UNREAD_NOTE, lines[-1]]
    )


def test_git_runs_in_no_service_but_a_worktree(
    root: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    team = made(root, "specs")
    fix = team.services / "api-fix"
    git(team.services / "api", "worktree", "add", "-q", "-b", "fix", str(fix))
    trace = root / "trace.jsonl"
    # Process state: an input git reads; it adds the repository of each call to that file.
    monkeypatch.setenv("GIT_TRACE2_EVENT", str(trace))

    def read_in(start: str) -> set[Path]:
        trace.write_text("", encoding="utf-8")
        assert_found(where(capsys, team.services / start), answer(team))
        lines = trace.read_text(encoding="utf-8").splitlines()
        events: list[dict[str, object]] = [json.loads(line) for line in lines]
        # As paths, because git writes them with `/` on Windows too.
        return {Path(str(event["worktree"])) for event in events if "worktree" in event}

    for start in (".", "specs", "api", "api/src", "web"):
        assert read_in(start) == {team.project}, start
    # The trace does show a call in a service.
    assert read_in("api-fix") == {team.project, fix}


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


@pytest.mark.parametrize(
    "name",
    [
        *("x$(touch${IFS}pwned)", "a`id`", "a!b", "100%", "a/-b", "a\u200bb"),
        *("a\u201eb", "it's", "l\u2019api"),
    ],
)
def test_a_default_branch_that_a_shell_reads_as_more_is_not_shown_and_its_way_out_works(
    root: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """The two skills put the printed name into their commands. The control, after the way out, has
    letters outside ASCII and signs that mean nothing between quotes."""
    team = made(root, "parent")
    git(team.host, "branch", "-m", "main", name)
    fetch_and_set_head(team.project)
    for folder in (team.project, team.services / "api"):
        run = where(capsys, folder)
        assert_branch_not_known(run, team)
        assert name not in run.out and "rename that branch" in run.lines[2], run.out
        assert SET_HEAD in run.lines[2], run.out
    good = "\u0433\u0456\u043b\u043a\u0430/v1.2_x-y+R&D\u02bcs;(#1),@x"
    git(team.host, "branch", "-m", name, good)
    fetch_and_set_head(team.project)
    assert_found(where(capsys, team.project), answer(team, branch=good))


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


def test_an_only_branch_that_the_host_deleted_is_named_and_not_called_unfetched(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """After `git fetch --prune` no branch of origin is left here, and `origin/HEAD` still names the one
    that was: the project was pushed, so nobody is told to publish it. With a new branch on the host the
    way out works."""
    team = made(root, "parent")
    git(team.host, "update-ref", "-d", "refs/heads/main")
    git(team.project, "fetch", "-q", "--prune")
    assert git(team.project, "for-each-ref", "refs/remotes/origin/") == ""
    run = where(capsys, team.services / "api")
    assert_branch_not_known(run, team)
    assert "origin/HEAD names the branch main" in run.lines[2], run.out
    assert "publish" not in run.out and "fetched here yet" not in run.out, run.out
    git(team.project, "push", "-q", "origin", "main:trunk")
    git(team.host, "symbolic-ref", "HEAD", "refs/heads/trunk")
    fetch_and_set_head(team.project)
    assert_found(where(capsys, team.project), answer(team, branch="trunk"))


def test_a_worktree_of_a_plain_bare_clone_gets_a_way_out_that_works(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A bare clone follows no branch, so a fetch alone brings nothing of origin."""
    team = made(root, "specs")
    git(root, "clone", "-q", "--bare", "--no-local", str(team.host), "store.git")
    change = team.services / "change"
    git(root / "store.git", "worktree", "add", "-q", "-b", "change", str(change))
    run = where(capsys, change)
    assert_not_measured(run, str(change))
    commands = re.findall(r"\b(git [^,;(]+)", run.lines[2])
    assert len(commands) == 3, run.out
    for command in commands:
        git(change, *shlex.split(command)[1:])
    assert_found(where(capsys, change), answer(team, change))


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
    "name",
    [
        *("$(touch pwned)", "`touch pwned`", "${HOME}", 'the "docs"', "docs!"),
        *("\u201cdocs", "docs\u201d", "docs\u201e", "%PATH%"),
        # The search for an open change holds the name between single quotes.
        *("doc'; echo X; echo '", "it's", "l\u2019\u00e9quipe", "\u2018docs"),
        *("docs\u201a", "docs\u201b"),
        # The bash of a Mac expands it inside "$(... "<file>")".
        "{a,b}",
        *("-rf", "docs/-rf", ":(exclude)docs", "docs*", "docs?", "docs [a-z]"),
    ],
)
def test_a_docs_home_that_a_shell_reads_as_more_than_a_folder_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """The two skills put the printed name into their commands. The refusal has a way out and does not
    show the name, also where such a folder is there already."""
    team = made(root, "parent", f"docs-home = {json.dumps(name)}\n")
    for folder in (team.project, team.services / "api"):
        run = where(capsys, folder)
        assert_not_measured(run, "team-kit.toml", "docs-home", "rename the folder")
        assert name not in run.out, run.out


@pytest.mark.parametrize(
    "name",
    [
        "docs_v1.2-final/a b",
        # Letters apart from their accents, and scripts whose words hold marks and joiners.
        "e\u0301quipe",
        "\u0926\u0938\u094d\u0924\u093e\u0935\u0947\u091c\u093c",
        "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645",
        "\u30c1\u30fc\u30e0\u3000\u8cc7\u6599",
        "2027/docs",
        # Signs that mean nothing between quotes, in no shell, and nothing to git.
        *("R&D", "Docs (internal)", "docs+adr", "l\u02bc\u00e9quipe", "a, b"),
        *("docs#1", "docs@team", "docs;id", "docs|id", "docs>id", "~/docs", "a^=]"),
        *("\U0001f4da docs", "\U0001f468\u200d\U0001f4bb docs"),
    ],
)
def test_a_docs_home_with_letters_of_any_language_and_harmless_signs_is_taken(
    root: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    team = made(root, "parent", f'docs-home = "{name}"\n')
    assert_found(where(capsys, team.project), answer(team, docs=name))


@pytest.mark.parametrize("cloned", [True, False])
@pytest.mark.parametrize(
    "inner", ["api", "api/docs", "API/docs", "libs/shared", "libs/shared/docs"]
)
def test_a_docs_home_in_another_repository_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], inner: str, cloned: bool
) -> None:
    """The team project's commits never hold a file there. A worktree has none of the services in
    it, and a member may have cloned none of them yet: each gives the same answer."""
    team = made(root, "parent", f'docs-home = "{inner}"\n', cloned)
    repository(team.project / "libs" / "shared", commit=True)
    change = root / "change"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    services = (team.services / "web",) if cloned else ()
    for folder in (team.project, *services, change):
        assert_not_measured(where(capsys, folder), "team-kit.toml", "docs-home")


@pytest.mark.parametrize(
    ("layout", "docs"),
    [
        # Of a service's name only the beginning.
        ("parent", "api-docs"),
        # Beside the specs repository lies the service, in it only a folder of that name.
        ("specs", "api"),
        # In a monorepo a service's folder is part of the one repository.
        ("monorepo", "api/docs"),
    ],
)
def test_a_docs_home_that_only_looks_like_a_service_is_taken(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, docs: str
) -> None:
    team = made(root, layout, f'docs-home = "{docs}"\n')
    for folder in (team.project, team.services / "web"):
        assert_found(where(capsys, folder), answer(team, docs=docs))


@pytest.mark.parametrize(
    ("name", "docs"), [("./api", "api/docs"), ("apps\\api", "apps/api/docs")]
)
def test_a_docs_home_in_a_service_is_refused_however_the_map_writes_its_folder(
    root: Path, capsys: pytest.CaptureFixture[str], name: str, docs: str
) -> None:
    """Not cloned yet, so only the map says that a service lies there."""
    team = made(root, "parent", f'docs-home = "{docs}"\n', cloned=False)
    rename_in_the_map(team, "api", name)
    assert_not_measured(where(capsys, team.project), "team-kit.toml", "docs-home")


def commit_a_link(project: Path, name: str, target: str) -> None:
    (project / name).symlink_to(target, target_is_directory=True)
    git(project, "add", "-f", name)
    git(project, "commit", "-q", "-m", "a link")


@pytest.mark.parametrize("target", [".git/pages", ".ai/tmp", "api/docs", "."])
def test_a_docs_home_that_a_link_leads_to_such_a_folder_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], target: str
) -> None:
    """The link is committed, so a worktree has it too, though no service."""
    team = made(root, "parent")
    (team.project / target).mkdir(parents=True, exist_ok=True)
    commit_a_link(team.project, "docs", target)
    change = root / "change"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    for folder in (team.project, team.services / "web", change):
        assert_not_measured(where(capsys, folder), "team-kit.toml", "docs-home")


def a_file(path: Path) -> None:
    write(path, "text\n")


def a_link_to_a_file(path: Path) -> None:
    a_file(path.parent / "page.md")
    path.symlink_to("page.md")


def a_named_pipe(path: Path) -> None:
    os.mkfifo(path)


@pytest.mark.parametrize("docs", ["handbook", "handbook/team"])
@pytest.mark.parametrize(
    "what", [a_file, a_link_to_a_file, pytest.param(a_named_pipe, marks=PIPES)]
)
def test_a_docs_home_where_no_folder_can_be_is_refused(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    what: Callable[[Path], None],
    docs: str,
) -> None:
    team = made(root, "parent", f'docs-home = "{docs}"\n')
    # Positive precondition: a folder that is not there yet is fine.
    assert_found(where(capsys, team.project), answer(team, docs=docs))
    what(team.project / "handbook")
    for folder in (team.project, team.services / "api"):
        assert_not_measured(where(capsys, folder), "team-kit.toml", "docs-home")


def test_a_worktree_has_the_docs_home_of_its_own_team_kit_file(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "specs")
    change = root / "change"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    write(change / KIT, 'docs-home = "handbook"\n')
    assert_found(where(capsys, change), answer(team, change, docs="handbook"))
    assert_found(where(capsys, team.project), answer(team))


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


@pytest.mark.skipif(os.name == "nt", reason="Windows allows no such folder name")
def test_a_path_of_the_project_alone_that_would_print_as_two_lines_is_could_not_measure(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The specs repository and a worktree of it: the services folder of both prints well."""
    team = made(root, "specs")
    change = root / "change\u2028layout: parent"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    run = where(capsys, change)
    assert_not_measured(run)
    assert not [ln for ln in run.lines if ln.startswith("layout: ")], run.out
    assert_found(where(capsys, team.project), answer(team))
    git(team.project, "worktree", "remove", str(change))
    team.project.rename(team.services / "specs\u2028layout: parent")
    for start in (".", "api"):
        run = where(capsys, team.services / start)
        assert_not_measured(run)
        assert not [ln for ln in run.lines if ln.startswith("layout: ")], run.out


def test_a_folder_that_has_to_be_renamed_is_looked_into_for_a_database_first(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A mark without width, which every system allows in a name. The line that asks for the rename
    warns of the data volume that hangs on the old name."""
    team = made(root, "parent")
    team.project.rename(root / "te\u00adam")
    run = where(capsys, root / "te\u00adam" / "api")
    assert_not_measured(run, "; rename that folder; ", "Compose file", "data volume")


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


@pytest.mark.skipif(sys.platform == "win32", reason="the planted program is a script")
@pytest.mark.parametrize(
    "command",
    [
        ("team-project", "where", "--from", "{project}/web"),
        ("team-project", "preflight", "--project", "{project}"),
        ("board", "--page", "--project", "{project}"),
        ("team-docs", "stale", "--project", "{project}"),
    ],
)
def test_no_command_starts_the_program_that_a_repository_names_for_its_file_list(
    root: Path, capsys: pytest.CaptureFixture[str], command: tuple[str, ...]
) -> None:
    """Git's setting `core.fsmonitor` names a program, which `git ls-files` and `git status` start. A
    repository may bring such a setting with it, and the kit only reads. The control is git itself."""
    team = made(root, "monorepo")
    write(team.project / "docs" / "one.md", "# A doc\n")
    write(team.project / "tasks" / "NOTES.md", "# Notes\n")
    mark, program = root / "mark", root / "program.sh"
    program.write_text(f"#!/bin/sh\n: > {shlex.quote(str(mark))}\n", encoding="utf-8")
    program.chmod(0o755)
    git(team.project, "config", "core.fsmonitor", shlex.quote(str(program)))
    for asked in ("ls-files", "status"):
        git(team.project, asked)
        assert mark.exists(), asked
        mark.unlink()
    code = main([part.format(project=team.project) for part in command])
    assert code == 0, capsys.readouterr()
    assert not mark.exists()
