"""`team-project`: a team member's read-only checks of a team project, and the checks every value
a team map hands to a printed command passes (team-project-collaboration, design C4 and the
untrusted-value checks).

Every case drives the real CLI in process (`main([...])`) or the module's own functions, against
real temporary folders and the real `git`. The team map is written by hand in the design's
data-model form, the `Clone URL` column after `Consumes`, because the writer of that column comes
in a later task; `status` on a map that writer wrote is that task's case.

An autouse fixture points git at a global configuration of the test's own and turns the
system one off: process state, so no developer's git settings (an excludes file, a URL rewrite, a
default branch) change what git lists here. It also clears the variables that point git at another
repository, which a git hook sets, and has git speak in the C locale. The join cases (the plan's TS-02) write into that file
the `insteadOf` rewrite that sends `https://example.test/team/<name>.git` to a local bare
repository, so no case contacts a remote.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest
from test_secret_forms import (  # a made-up value of each form
    _ONE_EACH,  # pyright: ignore[reportPrivateUsage]
)

import lemmi_ai_kit
from lemmi_ai_kit import (
    git_objects,
    leak_check,
    scaffold,
    service_index,
    spec_tables,
    team_project,
    workspace,
)
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.secret_forms import EXAMPLE_ENDINGS, FORMS, LIMITS, REFUSED_NAMES

TEAM_URL = "https://example.test/team/"
SERVICES = ("orders", "billing")
HEADER = (
    "| Service | Owner | Language | Rules file | Test command | Produces | Consumes "
    "| Clone URL |"
)
DELIMITER = "|---|---|---|---|---|---|---|---|"
PARENT_LOCATION = "Spec location: the workspace folder, `.specs/`"
WORKSPACE_IGNORE = "/*/\n!/.specs/\n!/.ai/\n"
IDENTITY = ("-c", "user.name=kit", "-c", "user.email=kit@example.invalid")
# The global configuration every case starts from: no transport but git's own and file://, so a
# URL the join's rewrite missed is refused by git itself and never reaches the network.
NO_NETWORK = '[protocol "https"]\n\tallow = never\n[protocol "http"]\n\tallow = never\n'
# A commit starts `git maintenance run --auto --detach`, whose process holds
# `.git/objects/maintenance.lock` and can end after the commit does, so a listing of a
# repository taken right after one could hold that file or not.
NO_MAINTENANCE = "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n"
# The variables that point git at another repository. git sets them for a hook it runs, so with
# them a suite started from a hook would commit into the developer's own repository.
ANOTHER_REPOSITORY = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
)


def c_locale() -> dict[str, str]:
    """The environment as it is now, the fixture's variables included, with git's own words in
    the C locale."""
    return {**os.environ, "LC_ALL": "C"}


needs_sh = pytest.mark.skipif(
    os.name == "nt", reason="the printed line is one of a shell"
)


@dataclass(frozen=True)
class Run:
    code: int
    out: str
    err: str = ""

    @property
    def lines(self) -> list[str]:
        return self.out.splitlines()


@pytest.fixture(autouse=True)
def own_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A global git configuration of the test's own that allows no http or https transport and
    starts no maintenance, the system one turned off."""
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    # Process state: git reads these variables, so the developer's own git settings, repository
    # and language stay out of every case.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("LC_ALL", "C")
    for name in ANOTHER_REPOSITORY:
        monkeypatch.delenv(name, raising=False)
    return config


def url(name: str) -> str:
    return f"{TEAM_URL}{name}.git"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # The line ends of `text` on every system: Windows would write `\r\n` for each `\n`.
    path.write_text(text, encoding="utf-8", newline="")


def git(folder: Path, *args: str) -> str:
    """`git <args>` in `folder`; fail loudly if git refuses."""
    done = subprocess.run(
        ["git", *IDENTITY, *args],
        cwd=folder,
        capture_output=True,
        encoding="utf-8",  # what git writes on every system, Windows included
        env=c_locale(),
        check=False,
    )
    assert done.returncode == 0, f"git {args[0]} in {folder.name}: {done.stderr}"
    return done.stdout


def repository(folder: Path, origin: str | None = None, commit: bool = False) -> Path:
    """A git repository at `folder`, with `origin` as its remote and one commit when asked."""
    folder.mkdir(parents=True, exist_ok=True)
    git(folder, "init", "-q", "-b", "main")
    if origin is not None:
        git(folder, "remote", "add", "origin", origin)
    if commit:
        write(folder / "README.md", f"{folder.name}\n")
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "first")
    return folder


def map_text(rows: Sequence[tuple[str, str]], location: str = PARENT_LOCATION) -> str:
    """A map file in the design's data-model form: one row per (service, Clone URL)."""
    body = [
        f"| {name} | - | Python | {name}/AGENTS.md | `uv run pytest` | - | - | {clone} |"
        for name, clone in rows
    ]
    return "\n".join(
        [
            "# Team map",
            "",
            "<!-- lemmi-ai-kit:begin team-map (service-index writes this block and keeps "
            "every value the team wrote) -->",
            "## Team map",
            "",
            location,
            "",
            HEADER,
            DELIMITER,
            *body,
            "<!-- lemmi-ai-kit:end team-map -->",
            "",
        ]
    )


def own_release() -> str:
    """The installed kit's release, which a matching team kit file holds."""
    release = team_project.installed_release()
    assert release is not None, "the kit could not read its own release"
    return release


def kit_text(release: str, packs: str = '["core"]') -> str:
    return f'release = "{release}"\npacks = {packs}\n'


def team(
    root: Path,
    rows: Sequence[tuple[str, str]],
    release: str | None = None,
    packs: str = '["core"]',
) -> Path:
    """A parent-layout team project at `root/team`: a git repository that ignores every service
    folder, holding the map and the team kit file."""
    project = repository(root / "team")
    write(project / ".gitignore", WORKSPACE_IGNORE)
    write(project / ".ai" / "team-map.md", map_text(rows))
    write(
        project / ".ai" / "team-kit.toml",
        kit_text(own_release() if release is None else release, packs),
    )
    return project


def with_team_block(project: Path, *services: str) -> Path:
    """The parent-layout team project `project`, its `CLAUDE.md` holding the import of the
    `AGENTS.md` beside it and the team block a write of the map puts there for `services`."""
    if not (project / "CLAUDE.md").exists():
        write(project / "CLAUDE.md", "# CLAUDE.md\n@AGENTS.md\n")
    after = service_index.parent_claude(project, project, services).after
    (project / "CLAUDE.md").write_bytes(after)
    return project


def ready_team(root: Path, release: str | None = None, packs: str = '["core"]') -> Path:
    """A team project whose one service, orders, is present with the map's remote, and whose
    `CLAUDE.md` holds the current team block."""
    project = team(root, [("orders", url("orders"))], release, packs)
    repository(project / "orders", origin=url("orders"))
    return with_team_block(project, "orders")


def cli(capsys: pytest.CaptureFixture[str], action: str, project: Path) -> Run:
    code = main(["team-project", action, "--project", str(project)])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def snapshot(folder: Path) -> dict[str, bytes | None]:
    """Every entry under `folder`, a file with its bytes, a folder with None."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        if path.is_file()
        else None
        for path in sorted(folder.rglob("*"))
    }


# A printed clone command up to its two values: with git's setting for a long path, which other
# systems than Windows take and do not use.
CLONE = ("git", "clone", "-c", "core.longpaths=true", "--")


def clone_commands(run: Run) -> list[list[str]]:
    return [shlex.split(line) for line in run.lines if line.startswith("git clone ")]


def release_line(run: Run) -> str:
    states = (
        "release: match",
        "release: differs",
        "release: unknown",
        "release: could not measure",
    )
    (line,) = (line for line in run.lines if line.startswith(states))
    return line


# --- cleaning a remote's address (Function) -------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "cleaned"),
    [
        ("https://alice:tok123@example.test/t/x.git", "https://example.test/t/x.git"),
        ("https://tok123@example.test/t/x.git", "https://example.test/t/x.git"),
        ("ssh://git:pw@example.test/t/x.git", "ssh://git@example.test/t/x.git"),
        ("git@example.test:t/x.git", "git@example.test:t/x.git"),
    ],
    ids=[
        "TC-18 user and token",
        "TC-19 token alone",
        "TC-21 ssh password",
        "TC-22 scp-like",
    ],
)
def test_cleaning_drops_credentials_and_keeps_an_ssh_user(
    raw: str, cleaned: str
) -> None:
    """team-project-collaboration#TC-18, team-project-collaboration#TC-19,
    team-project-collaboration#TC-21, team-project-collaboration#TC-22: an https URL loses its
    user information, an ssh URL keeps its user and loses its password, an scp-like address is
    unchanged; each cleaned value then passes `check_clone_value`."""
    assert team_project.clean_clone_url(raw) == cleaned
    assert team_project.check_clone_value(cleaned, "x", ()) is None


def test_an_http_url_is_refused_and_the_reason_names_no_credential() -> None:
    """team-project-collaboration#TC-20: http is no allowed form, before and after cleaning, and
    the reason holds neither the user nor the password."""
    raw = "http://alice:pw@example.test/t/x.git"
    cleaned = team_project.clean_clone_url(raw)
    assert cleaned == "http://example.test/t/x.git"
    for value in (raw, cleaned):
        reason = team_project.check_clone_value(value, "x", ())
        assert reason is not None, value
        assert "alice" not in reason and "pw" not in reason, reason


@pytest.mark.parametrize("raw", ["/srv/repos/x.git", "file:///srv/repos/x.git"])
def test_a_local_path_or_a_file_url_gives_no_clone_url(raw: str) -> None:
    """team-project-collaboration#TC-23: a path on this machine and a `file://` URL give no
    clone URL (None, written `-`); the dry run's line is team-project-collaboration#TC-188's."""
    assert team_project.clean_clone_url(raw) is None


@pytest.mark.parametrize(
    "clone",
    [
        "ssh://-oFoo@example.test/x.git",
        "git@example.test:-oFoo",
        "ssh://.x@example.test/x.git",
    ],
)
def test_the_forms_alone_refuse_a_user_or_path_ssh_reads_as_an_option(
    monkeypatch: pytest.MonkeyPatch, clone: str
) -> None:
    """team-project-collaboration#TC-181, the forms behind it: with the leading-dash rule taken
    out, an ssh user that starts with `-` or `.` and an scp-like path that starts with `-` still
    fail the allowed forms, so each rule stands on its own."""

    def no_dash_rule(*_args: object, **_kwargs: object) -> bool:
        return False

    # Replaces code to prove a guard bites: the form rule alone, the dash rule turned off.
    monkeypatch.setattr(team_project, "_dash_part", no_dash_rule)
    reason = team_project.check_clone_value(clone, "x", ())
    assert reason is not None and reason.startswith(
        "the clone URL is not an allowed form"
    ), reason


# --- status: the services and the clone plan (CLI) ------------------------------------------


def test_status_lists_a_present_service_and_a_missing_one_with_its_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-114"""
    project = team(tmp_path, [(name, url(name)) for name in SERVICES])
    repository(project / "orders", origin=url("orders"))
    run = cli(capsys, "status", project)
    assert run.code == 1, run.out
    assert "orders: present" in run.lines
    assert "billing: missing" in run.lines
    assert clone_commands(run) == [[*CLONE, url("billing"), "billing"]]


def test_a_folder_with_another_remote_is_reported_and_left_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-115"""
    project = team(tmp_path, [("billing", url("billing"))])
    billing = repository(
        project / "billing", "https://example.test/other/billing.git", True
    )
    before = snapshot(billing)
    run = cli(capsys, "status", project)
    assert run.code == 1, run.out
    assert "billing: present, other remote" in run.lines
    assert clone_commands(run) == []
    assert snapshot(billing) == before


def test_a_clone_under_another_name_is_named_and_not_cloned_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team-status-repairs task: billing's clone sits in `billing-work`, whose address is
    the row's written another way. `status` names that folder and prints no clone command, which
    would make a second copy. A second such clone is named too and none is picked. The line that
    asks for a rename warns about the data volume that hangs on the old name. The controls, each
    still `missing` with its command: a folder of another address, one another row names, here in
    another letter case, a link to a clone, and a worktree, whose address is not read. The folders
    are only read."""
    project = team(tmp_path, [(name, url(name)) for name in SERVICES])
    repository(project / "Orders", origin=url("billing"))
    repository(project / "billing-fork", origin="https://other.test/team/billing.git")
    outside = repository(tmp_path / "outside", origin=url("billing"), commit=True)
    if os.name != "nt":  # Windows needs a privilege to make a link
        (project / "billing-link").symlink_to(outside, target_is_directory=True)
    git(outside, "worktree", "add", "-q", "-b", "beside", str(project / "a-worktree"))
    control = cli(capsys, "status", project)
    assert "billing: missing" in control.lines, control.out
    assert clone_commands(control) == [[*CLONE, url("billing"), "billing"]]
    held = repository(
        project / "billing-work", "git@example.test:team/billing.git", True
    )
    before = snapshot(held)
    one = cli(capsys, "status", project)
    (line,) = [text for text in one.lines if text.startswith("billing: ")]
    assert line.startswith(
        "billing: present, other folder: billing-work: a clone of its address; rename it to "
        "billing, the name the kit finds the service by"
    ), one.out
    assert "Compose file" in line and "data volume" in line, line
    assert clone_commands(one) == [], one.out
    assert one.code == 1, one.out
    assert snapshot(held) == before
    repository(project / "billing-2", origin=url("billing"))
    two = cli(capsys, "status", project)
    (line,) = [text for text in two.lines if text.startswith("billing: ")]
    assert line.startswith(
        "billing: present, other folder: billing-2, billing-work: a clone of its address; "
        "rename one of them to billing, the name the kit finds the service by"
    ), two.out
    assert "Compose file" in line and "data volume" in line, line
    assert clone_commands(two) == [], two.out


def test_a_folder_name_that_does_not_print_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team-status-blind-spots task: the command prints ASCII, so a clone's folder named in
    other letters shows as question marks. Its line says why; a plain name beside it does not."""
    project = team(tmp_path, [("billing", url("billing"))])
    repository(project / "\u0440\u0430\u0445", origin=url("billing"))
    repository(project / "billing-2", origin=url("billing"))
    run = cli(capsys, "status", project)
    (line,) = [x for x in run.lines if x.startswith("billing: present, other folder")]
    assert line.count("cannot print") == 1, run.out
    assert "billing-2, ??? (" in line, run.out


def test_status_names_the_services_whose_lessons_stay_in_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team-status-blind-spots task: `status` names a service exactly when `learnings-file`,
    run there, picks a file inside it: an `.ai/` with one empty folder of a name the kit does not
    know, and one git ignores. It counts neither as left. The controls: `plain` has no `.ai/`, and
    `working` one with only task notes, which is passed over (kit-project-local-only#TC-10), so
    neither is named and the lessons of both go to the team project."""
    names = ("plain", "empty", "ignored", "working")
    project = team(tmp_path, [(name, url(name)) for name in names])
    for name in names:
        repository(project / name, origin=url(name), commit=True)
    (project / "empty" / ".ai" / "notes").mkdir(parents=True)
    (project / "working" / ".ai" / "tasks").mkdir(parents=True)
    write(project / "ignored" / ".gitignore", ".ai/\n")
    write(project / "ignored" / ".ai" / "note.md", "a note\n")
    with_team_block(project, *names)
    run = cli(capsys, "status", project)
    said = {x.split(":")[0] for x in run.lines if ".ai/ folder" in x}
    assert "plain: present" in run.lines, run.out
    assert (run.lines[-1], run.code) == ("status: ready", 0), run.out
    kept: set[str] = set()
    for name in names:
        where = ("--task", "a-made-task", "--project", str(project / name))
        assert run_cli(capsys, "learnings-file", *where).code == 0
        if (project / name / ".ai" / "learnings").exists():
            kept.add(name)
    assert said == kept == {"empty", "ignored"}, run.out


@pytest.mark.parametrize(
    ("beside", "stops"),
    [
        ("lists orders", True),
        ("lists another service", True),
        ("holds no block", True),
        ("holds no block, each service its own .ai/", False),
        ("is no repository", False),
    ],
)
def test_status_is_not_ready_where_a_session_in_a_service_stops(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], beside: str, stops: bool
) -> None:
    """The team-status-blind-spots task: a second team project lies beside the first one. `status`
    says ready exactly when `team-map` for the workspace folder and `learnings-file` in a service
    both answer, and else names the second one's map and counts it. The controls: its folder is no
    repository, which both pass over, and services with an `.ai/` of their own, whose sessions
    ask no map where to write."""
    workspace_folder, specs = specs_team(tmp_path)
    for name in SERVICES:
        repository(workspace_folder / name, origin=url(name))
        if "own .ai/" in beside:
            (workspace_folder / name / ".ai").mkdir()
    assert parent_claude(capsys, specs, "--write").code == 0
    ready = cli(capsys, "status", specs)
    assert ready.lines[-1] == "status: ready", ready.out
    old = workspace_folder / "team-old"
    if beside != "is no repository":
        repository(old)
    listed = "shipping" if beside == "lists another service" else "orders"
    text = map_text([(listed, url(listed))], SPECS_LOCATION)
    write(old / ".ai/team-map.md", "# x\n" if "no block" in beside else text)
    where = ("--task", "a-made-task", "--project", str(workspace_folder / "orders"))
    answers = (
        run_cli(capsys, "team-map", "--workspace", str(workspace_folder)).code,
        run_cli(capsys, "learnings-file", *where).code,
    )
    assert any(answers) == stops, answers  # precondition
    run = cli(capsys, "status", specs)
    named = [x for x in run.lines if "team-old/.ai/team-map.md" in x]
    last = "status: 1 left" if stops else "status: ready"
    assert (len(named), run.lines[-1], run.code) == (stops, last, stops), run.out


def test_status_says_in_the_parent_layout_that_the_team_block_is_not_current(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team-status-repairs task: with no `CLAUDE.md`, `status` names the file, the command
    and who runs it, and counts it as left, on the team's release and on another. With a block of
    another text, here of a map one service shorter, it says so, tells nobody to write on this
    machine and is ready, since another build of the kit may have written it; after the lead's
    write it reads `current`. A member on another release gets no comparison of the text. The
    control: a map in `AGENTS.md`, the old layout, which has no team block, gets no such line."""
    project = team(tmp_path, [(name, url(name)) for name in SERVICES])
    for name in SERVICES:
        repository(project / name, origin=url(name))
    stale = (
        f"team block: not current in {project / 'CLAUDE.md'}; service-index --write writes "
        "it; the team lead runs it and commits the file, and members pull"
    )
    absent = cli(capsys, "status", project)
    assert absent.lines[-2:] == [stale, "status: 1 left"], absent.out
    assert absent.code == 1, absent.out
    with_team_block(project, "orders")
    older = cli(capsys, "status", project)
    assert older.lines[-2:] == [
        f"team block: in {project / 'CLAUDE.md'}, with another text than the installed kit "
        "writes: pull, and write nothing here; if this line stays, tell the team lead, who runs "
        "status and, when it says the same there, service-index --write, and commits the file",
        "status: ready",
    ], older.out
    assert older.code == 0, older.out
    written = run_cli(capsys, "service-index", "--workspace", str(project), "--write")
    assert written.code == 0, written.out
    ready = cli(capsys, "status", project)
    assert ready.lines[-2:] == [
        f"team block: current in {project / 'CLAUDE.md'}",
        "status: ready",
    ], ready.out
    kit_file = project / ".ai" / "team-kit.toml"
    same = kit_file.read_text(encoding="utf-8")
    with_team_block(project, "orders")
    write(kit_file, kit_text("99.0.0"))
    ahead = cli(capsys, "status", project)
    assert ahead.lines[-2:] == [
        "team block: not compared: each release writes its own text, and the installed kit is "
        "not at the team's release",
        "status: 1 left",
    ], ahead.out
    (project / "CLAUDE.md").unlink()
    gone = cli(capsys, "status", project)
    assert gone.lines[-2:] == [stale, "status: 2 left"], gone.out
    write(kit_file, same)
    back = run_cli(
        capsys,
        "service-index",
        "--workspace",
        str(project),
        "--in-agents-md",
        "--write",
    )
    assert back.code == 0, back.out
    assert not (project / ".ai" / "team-map.md").exists()
    old_layout = cli(capsys, "status", project)
    assert "team block:" not in old_layout.out, old_layout.out
    assert old_layout.code == 0, old_layout.out


@pytest.mark.parametrize(
    ("body", "left"),
    [
        ("", True),
        ("  \n\n", True),
        ("<!-- later\non -->\n", True),
        ("## Team map\n", True),
        ("Ask Ann.\n", False),
    ],
)
def test_a_team_block_that_says_nothing_is_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], body: str, left: bool
) -> None:
    """The team-status-blind-spots task: a team block of blank lines, a comment or a heading loads
    no rule and counts as left. The control: any other text may be a newer kit's, so it is named
    and is not left."""
    project = ready_team(tmp_path)
    claude = project / "CLAUDE.md"
    block = team_block_text(project).splitlines(keepends=True)
    write(claude, f"# CLAUDE.md\n\n{block[0]}{body}{block[-1]}")
    run = cli(capsys, "status", project)
    last = ("status: 1 left", 1) if left else ("status: ready", 0)
    assert (run.lines[-1], run.code) == last, run.out
    assert any(x.startswith("team block: ") for x in run.lines), run.out


HTTPS_8443 = "https://example.test:8443/team/orders.git"
SSH_2222 = "ssh://git@example.test:2222/team/orders.git"


@pytest.mark.parametrize(
    ("mapped", "origin", "same"),
    [
        (url("orders"), "git@example.test:team/orders.git", True),
        (url("orders"), "ssh://git@example.test:2222/team/orders.git", True),
        (url("orders"), "https://example.test/team/orders", True),
        (url("orders"), "https://example.test/team/orders.git/", True),
        (url("orders"), "https://EXAMPLE.test/team/orders.git", True),
        ("git@example.test:team/orders.git", url("orders"), True),
        (url("orders"), "https://other.test/team/orders.git", False),
        (url("orders"), "git@example.test:other/orders.git", False),
        (url("orders"), "https://example.test/team/Orders.git", False),
        (url("orders"), "../orders.git", False),
        # Two ports for one scheme are two servers, and https without a port means 443.
        (HTTPS_8443, "https://example.test:9443/team/orders.git", False),
        (HTTPS_8443, url("orders"), False),
        (HTTPS_8443, "https://git@EXAMPLE.test:8443/team/orders", True),
        (url("orders"), "https://example.test:443/team/orders.git", True),
        (SSH_2222, "ssh://git@example.test:2200/team/orders.git", False),
        # The port of an ssh address without one can stand in the settings of ssh.
        (SSH_2222, "ssh://git@example.test/team/orders.git", True),
        (SSH_2222, "git@example.test:team/orders.git", True),
        # One server takes https and ssh on two ports.
        (HTTPS_8443, SSH_2222, True),
    ],
)
def test_the_forms_of_one_address_are_one_remote(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    mapped: str,
    origin: str,
    same: bool,
) -> None:
    """team-project-collaboration#TC-114, team-project-collaboration#TC-115: a member who cloned
    over ssh what the map names by https, or the other way round, has the map's repository. The
    controls: another host, another path, a path in another letter case, a local path and another
    port."""
    project = team(tmp_path, [("orders", mapped)])
    repository(project / "orders", origin=origin)
    with_team_block(project, "orders")
    run = cli(capsys, "status", project)
    state = "present" if same else "present, other remote"
    assert f"orders: {state}" in run.lines, run.out
    assert run.code == (0 if same else 1), run.out


AZURE = "https://dev.azure.com/acme/Shop/_git/api"
SHORT = "https://dev.azure.com/acme/_git/api"
SCM = "https://git.example.test/scm/shop/api.git"


@pytest.mark.parametrize(
    ("mapped", "origin", "same"),
    [
        # Azure DevOps: over ssh, with the user it puts in, and at its older hosts.
        (AZURE, "git@ssh.dev.azure.com:v3/acme/Shop/api", True),
        ("git@ssh.dev.azure.com:v3/acme/Shop/api", AZURE, True),
        (AZURE, "ssh://git@ssh.dev.azure.com/v3/acme/Shop/api", True),
        (AZURE, "https://acme@dev.azure.com/acme/Shop/_git/api", True),
        (AZURE, "https://acme.visualstudio.com/Shop/_git/api", True),
        (AZURE, "https://acme.visualstudio.com/DefaultCollection/Shop/_git/api", True),
        (AZURE, "acme@vs-ssh.visualstudio.com:v3/acme/Shop/api", True),
        (AZURE, "https://dev.azure.com/Acme/shop/_git/API", True),
        # Without a project it is the one of the repository's name.
        (SHORT, "git@ssh.dev.azure.com:v3/acme/api/api", True),
        (SHORT, "https://acme.visualstudio.com/_git/api", True),
        (SHORT, AZURE, False),
        (SHORT, "git@ssh.dev.azure.com:v3/acme/Shop/api", False),
        (SHORT, "https://acme.visualstudio.com/DefaultCollection/_git/api", False),
        # Another project, organization, repository or host, and a part of a path.
        (AZURE, "git@ssh.dev.azure.com:v3/acme/Store/api", False),
        (AZURE, "git@ssh.dev.azure.com:v3/octocat/Shop/api", False),
        (AZURE, "git@ssh.dev.azure.com:v3/acme/Shop/web", False),
        (AZURE, "https://octocat.visualstudio.com/Shop/_git/api", False),
        (AZURE, "git@example.test:v3/acme/Shop/api", False),
        (AZURE, "https://dev.azure.com.example.test/acme/Shop/_git/api", False),
        (AZURE, "https://acme.visualstudio.com.example.test/Shop/_git/api", False),
        (AZURE, "https://example.test/acme/Shop/_git/api", False),
        (AZURE, "git@ssh.dev.azure.com:v3/acme/Shop/api/more", False),
        # Bitbucket Server: `scm` stands before the project over https alone.
        (SCM, "ssh://git@git.example.test:7999/shop/api.git", True),
        ("ssh://git@git.example.test:7999/shop/api.git", SCM, True),
        (SCM, "ssh://git@git.example.test:7999/store/api.git", False),
        (SCM, "ssh://git@git.example.test:7999/~octocat/api.git", False),
        (SCM, "ssh://git@other.example.test:7999/shop/api.git", False),
        (SCM, "ssh://git@git.example.test:7999/SHOP/api.git", False),
        # Elsewhere `scm` is an owner or a group like any other.
        (SCM, "git@git.example.test:shop/api.git", False),
        (SCM, "ssh://git@git.example.test:2222/shop/api.git", False),
        (SCM, "https://git.example.test/shop/api.git", False),
        (SCM, "git@git.example.test:scm/shop/api.git", True),
        ("https://github.com/scm/api", "git@github.com:api", False),
        ("https://github.com/scm/api", "ssh://git@github.com:7999/api", False),
        # That port says nothing more of a host without `scm`: as before, no port does.
        (
            "https://git.example.test/shop/api",
            "ssh://git@git.example.test:7999/shop/api",
            True,
        ),
        # The ssh of a host on the port of https.
        (
            "https://gitlab.com/acme/shop/api",
            "ssh://git@altssh.gitlab.com:443/acme/shop/api.git",
            True,
        ),
        (
            "https://bitbucket.org/acme/api",
            "ssh://git@altssh.bitbucket.org:443/acme/api/",
            True,
        ),
        (
            "https://bitbucket.org/acme/api",
            "ssh://git@altssh.gitlab.com:443/acme/api.git",
            False,
        ),
        (
            "https://github.com/acme/api",
            "ssh://git@ssh.github.com:443/acme/api.git",
            True,
        ),
        (
            "https://github.com/acme/api",
            "ssh://git@ssh.github.com:443/acme/web.git",
            False,
        ),
        (
            "ssh://git@github.com:22/acme/api.git",
            "ssh://git@ssh.github.com:443/acme/api.git",
            True,
        ),
        (
            "https://example.test/acme/api",
            "ssh://git@ssh.example.test:443/acme/api.git",
            False,
        ),
        # Letter case, on the hosts that ignore it alone.
        ("https://github.com/acme/api", "git@github.com:Acme/API.git", True),
        ("https://gitlab.com/acme/shop/api", "git@gitlab.com:Acme/Shop/API.git", True),
        ("https://bitbucket.org/acme/api", "git@bitbucket.org:Acme/API.git", True),
        (
            "https://gitlab.example.test/acme/api",
            "git@gitlab.example.test:Acme/API.git",
            False,
        ),
        ("https://github.com/acme/api", "https://gitlab.com/acme/api", False),
    ],
)
def test_a_second_form_of_a_git_host_names_the_same_repository_and_no_other(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    mapped: str,
    origin: str,
    same: bool,
) -> None:
    """Two repositories that count as one would be the worse mistake: a doc would be called unchanged
    over the clone of a stranger."""
    project = team(tmp_path, [("orders", mapped)])
    repository(project / "orders", origin=origin)
    run = cli(capsys, "status", project)
    state = "present" if same else "present, other remote"
    assert f"orders: {state}" in run.lines, run.out


@pytest.mark.parametrize(
    ("remotes", "state"),
    [
        ({"team": url("orders"), "mine": url("fork")}, "present"),
        ({"mine": url("fork"), "team": url("orders")}, "present"),
        ({"mine": url("fork"), "other": url("other")}, "present, other remote"),
        # A remote called `origin` is the one that counts, whatever stands beside it.
        ({"origin": url("fork"), "team": url("orders")}, "present, other remote"),
    ],
)
def test_without_an_origin_any_remote_with_the_address_of_the_map_counts(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    remotes: dict[str, str],
    state: str,
) -> None:
    project = team(tmp_path, [("orders", url("orders"))])
    repository(project / "orders")
    for name, address in remotes.items():
        git(project / "orders", "remote", "add", name, address)
    assert f"orders: {state}" in cli(capsys, "status", project).lines


def test_a_folder_that_is_no_repository_is_reported_and_left_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-116"""
    project = team(tmp_path, [("billing", url("billing"))])
    write(project / "billing" / "notes.md", "kept as it is\n")
    before = snapshot(project / "billing")
    run = cli(capsys, "status", project)
    assert run.code == 1, run.out
    assert "billing: present, not a repository" in run.lines
    assert clone_commands(run) == []
    assert snapshot(project / "billing") == before


def shared(tmp_path: Path) -> Path:
    """A repository whose second file has a filter that a clone can be told to fail at."""
    source = repository(tmp_path / "source")
    write(source / ".gitattributes", "z.txt filter=broken\n")
    write(source / "a.txt", "first\n")
    write(source / "z.txt", "last\n")
    git(source, "add", ".")
    git(source, "commit", "-q", "-m", "two files")
    return source


def half_clone(source: Path, folder: Path) -> None:
    """A clone at which git ends with "Clone succeeded, but checkout failed": here at a filter, on
    Windows at a file name that is too long."""
    broken = ["-c", "filter.broken.required=true", "-c", "filter.broken.smudge=false"]
    done = subprocess.run(
        ["git", *broken, "clone", "-q", str(source), str(folder)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "Clone succeeded, but checkout failed" in done.stderr, done.stderr
    git(folder, "remote", "set-url", "origin", url("orders"))


def service_line(run: Run, service: str = "orders") -> str:
    return next(line for line in run.lines if line.startswith(f"{service}: "))


def printed_git(line: str) -> list[list[str]]:
    """The git commands a line of `status` names, in the order it names them."""
    return [command.split() for command in re.findall(r"`git ([^`]+)`", line)]


def run_git(folder: Path, *args: str) -> int:
    done = subprocess.run(
        ["git", *args], cwd=folder, capture_output=True, text=True, check=False
    )
    return done.returncode


def test_a_clone_whose_checkout_failed_is_not_called_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """git keeps such a folder, with its remote and without some or all of its files. The
    commands of the line write what is missing and keep what a member has changed meanwhile."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    half_clone(shared(tmp_path), orders)
    write(orders / "a.txt", "changed by the member\n")
    before = snapshot(orders)
    run = cli(capsys, "status", project)
    assert run.code == 1, run.out
    line = service_line(run)
    assert line.startswith("orders: present, without its files: "), run.out
    assert (
        run.lines[-1] == "status: 2 left"
    )  # and the team block, which `team` leaves out
    assert clone_commands(run) == []
    assert snapshot(orders) == before
    commands = printed_git(line)
    assert commands == [
        ["config", "core.longpaths", "true"],
        ["read-tree", "HEAD"],
        ["checkout-index", "--all", "--quiet"],
        ["status"],
        ["restore", "--", "<file>"],
    ]
    for command in commands[
        :-1
    ]:  # `checkout-index` ends with 1 at a file that is there.
        run_git(orders, *command)
    assert (orders / "a.txt").read_text(encoding="utf-8") == "changed by the member\n"
    assert (orders / "z.txt").read_text(encoding="utf-8") == "last\n"
    run = cli(capsys, "status", project)
    assert "orders: present" in run.lines, run.out
    assert run.lines[-1] == "status: 1 left"


@pytest.mark.parametrize("then", ["nothing", "status"])
def test_a_repair_that_fails_at_the_same_file_is_not_called_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], then: str
) -> None:
    """`read-tree` writes git's file list, so from there on the list is no sign that its files were
    written. The cause of the first failure is still there when the member runs the commands."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    half_clone(shared(tmp_path), orders)
    git(orders, "config", "filter.broken.required", "true")
    git(orders, "config", "filter.broken.smudge", "false")
    git(orders, "read-tree", "HEAD")
    assert run_git(orders, "checkout-index", "--all", "--quiet") != 0
    if then != "nothing":
        run_git(orders, then)  # git notes when it wrote each file that is there
    run = cli(capsys, "status", project)
    line = service_line(run)
    assert line.startswith("orders: present, without its files: "), run.out
    assert "1 of the files git lists are not there, z.txt first" in line
    commands = printed_git(line)
    assert ["read-tree", "HEAD"] not in commands  # it would drop what is staged
    git(orders, "config", "--remove-section", "filter.broken")
    for command in commands[:-1]:
        run_git(orders, *command)
    assert "orders: present" in cli(capsys, "status", project).lines


def test_a_clone_with_none_of_its_files_is_not_called_ready_after_a_reset(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """After a reset one missing file is mostly one a member deleted, but not all of them."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    git(tmp_path, "clone", "-q", "--no-checkout", str(shared(tmp_path)), str(orders))
    git(orders, "remote", "set-url", "origin", url("orders"))
    git(orders, "reset", "-q")
    line = service_line(cli(capsys, "status", project))
    assert "3 of the files git lists are not there, .gitattributes first" in line
    for command in printed_git(line)[:-1]:
        run_git(orders, *command)
    assert "orders: present" in cli(capsys, "status", project).lines


def test_a_path_the_system_refuses_is_a_file_not_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """As on Windows with a path that is too long: a name this system cannot hold, on any system."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    source = shared(tmp_path)
    blob = git(source, "rev-parse", "HEAD:a.txt").strip()
    name = "n" * 300
    git(
        source,
        "-c",
        "core.longpaths=true",
        "update-index",
        "--add",
        "--cacheinfo",
        f"100644,{blob},{name}",
    )
    git(source, "commit", "-q", "-m", "a long name")
    run_git(tmp_path, "clone", "-q", str(source), str(orders))
    git(orders, "remote", "set-url", "origin", url("orders"))
    git(orders, "read-tree", "HEAD")
    run_git(orders, "checkout-index", "--all", "--quiet")
    line = service_line(cli(capsys, "status", project))
    assert line.startswith("orders: present, without its files: "), line
    assert "1 of the files" in line


def deleted(orders: Path) -> None:
    (orders / "a.txt").unlink()


def deleted_and_reset(orders: Path) -> None:
    (orders / "a.txt").unlink()
    git(orders, "reset", "-q")


def deleted_and_stashed(orders: Path) -> None:
    (orders / "a.txt").unlink()
    git(orders, "stash", "-q")
    git(orders, "stash", "pop", "-q")


def deletion_staged_and_reset(orders: Path) -> None:
    git(orders, "rm", "-q", "a.txt")
    git(orders, "reset", "-q")


def folder_renamed_and_reset(orders: Path) -> None:
    write(orders / "sub" / "b.txt", "b\n")
    git(orders, "add", ".")
    git(orders, "commit", "-q", "-m", "a folder")
    (orders / "sub").rename(orders / "other")
    git(orders, "add", "-A")
    git(orders, "reset", "-q")


def only_file_deleted_after_a_commit(orders: Path) -> None:
    git(orders, "rm", "-q", ".gitattributes", "z.txt")
    git(orders, "commit", "-q", "-m", "one file")
    git(orders, "rm", "-q", "a.txt")
    git(orders, "restore", "--staged", "a.txt")


def everything_left_out(orders: Path) -> None:
    git(orders, "sparse-checkout", "set", "--no-cone", "/nothing")
    assert not (orders / "a.txt").exists()
    git(orders, "reset", "-q")


def named_and_deleted(orders: Path) -> None:
    write(orders / "n.txt", "n\n")
    git(orders, "add", "-N", "n.txt")
    (orders / "n.txt").unlink()


def sparse(orders: Path) -> None:
    write(orders / "sub" / "b.txt", "b\n")
    git(orders, "add", ".")
    git(orders, "commit", "-q", "-m", "a folder")
    git(orders, "sparse-checkout", "set", "nothing")
    git(orders, "read-tree", "HEAD")
    git(orders, "sparse-checkout", "reapply")


def in_conflict(orders: Path) -> None:
    git(orders, "switch", "-q", "-c", "other")
    git(orders, "rm", "-q", "a.txt")
    git(orders, "commit", "-q", "-m", "without it")
    git(orders, "switch", "-q", "-")
    write(orders / "a.txt", "changed\n")
    git(orders, "commit", "-q", "-am", "changed")
    assert run_git(orders, "merge", "-q", "other") != 0
    (orders / "a.txt").unlink()


def unborn(orders: Path) -> None:
    git(orders, "switch", "-q", "--orphan", "new")


def cut_list(orders: Path) -> None:
    index = orders / ".git" / "index"
    index.write_bytes(index.read_bytes()[:90])


def empty_list(orders: Path) -> None:
    (orders / ".git" / "index").write_bytes(b"")


def bare_with_worktrees(orders: Path) -> None:
    git(orders, "config", "core.bare", "true")
    (orders / ".git" / "index").unlink()


def bare_by_the_worktrees_file(orders: Path) -> None:
    git(orders, "config", "extensions.worktreeConfig", "true")
    git(orders, "config", "--unset", "core.bare")
    git(orders, "config", "--worktree", "core.bare", "true")
    (orders / ".git" / "index").unlink()


def submodule_not_fetched(orders: Path) -> None:
    head = git(orders, "rev-parse", "HEAD").strip()
    git(orders, "update-index", "--add", "--cacheinfo", f"160000,{head},module")


@pytest.mark.parametrize(
    "change",
    [
        deleted,
        deleted_and_reset,
        deleted_and_stashed,
        deletion_staged_and_reset,
        folder_renamed_and_reset,
        only_file_deleted_after_a_commit,
        everything_left_out,
        named_and_deleted,
        sparse,
        in_conflict,
        unborn,
        cut_list,
        empty_list,
        bare_with_worktrees,
        bare_by_the_worktrees_file,
        submodule_not_fetched,
    ],
)
def test_a_clone_that_was_finished_is_present_whatever_the_member_did(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[Path], None],
) -> None:
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    git(tmp_path, "clone", "-q", str(shared(tmp_path)), str(orders))
    git(orders, "remote", "set-url", "origin", url("orders"))
    change(orders)
    run = cli(capsys, "status", project)
    assert "orders: present" in run.lines, run.out


def test_a_deletion_staged_and_taken_back_in_a_new_clone_is_named_as_one_of_two_causes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """git leaves no sign that tells this from a file it never wrote, so the line says both."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    git(tmp_path, "clone", "-q", str(shared(tmp_path)), str(orders))
    git(orders, "remote", "set-url", "origin", url("orders"))
    git(orders, "rm", "-q", "a.txt")
    git(orders, "restore", "--staged", "a.txt")
    line = service_line(cli(capsys, "status", project))
    assert "a.txt first" in line
    assert "or somebody deleted them here, and then leave it so" in line
    git(orders, "commit", "-q", "-am", "without it")
    assert "orders: present" in cli(capsys, "status", project).lines


def test_a_list_of_a_repository_with_long_ids_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    source = tmp_path / "source"
    git(tmp_path, "init", "-q", "--object-format=sha256", str(source))
    write(source / "a.txt", "a\n")
    write(source / "b.txt", "b\n")
    git(source, "add", ".")
    git(source, "commit", "-q", "-m", "two files")
    git(tmp_path, "clone", "-q", str(source), str(orders))
    git(orders, "remote", "set-url", "origin", url("orders"))
    assert "orders: present" in cli(capsys, "status", project).lines
    (orders / ".git" / "index").unlink()
    git(orders, "read-tree", "HEAD")
    (orders / "b.txt").unlink()
    line = service_line(cli(capsys, "status", project))
    assert "1 of the files git lists are not there, b.txt first" in line, line


def test_a_file_cut_off_by_a_killed_clone_is_found_by_the_printed_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No command writes over a file that is there, a cut one included, and the check itself reads no
    file's content: `git status`, the last command, names it, and the line says what to do then."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    half_clone(shared(tmp_path), orders)
    write(orders / "a.txt", "fir")
    commands = printed_git(service_line(cli(capsys, "status", project)))
    for command in commands[:-2]:
        run_git(orders, *command)
    assert commands[-2:] == [["status"], ["restore", "--", "<file>"]]
    assert git(orders, "status", "--short") == " M a.txt\n"
    git(orders, "restore", "--", "a.txt")
    assert (orders / "a.txt").read_text(encoding="utf-8") == "first\n"
    assert git(orders, "status", "--short") == ""


def killed(store: Path) -> None:
    """What a clone killed in its fetch leaves, by git 2.54."""
    (store / "HEAD").write_text("ref: refs/heads/.invalid\n", encoding="utf-8")
    write(store / "objects" / "pack" / "tmp_pack_Ab12Cd", "part of a pack")


def killed_by_an_older_git(store: Path) -> None:
    write(store / "objects" / "pack" / "tmp_pack_Ab12Cd", "part of a pack")


def killed_before_the_pack(store: Path) -> None:
    (store / "HEAD").write_text("ref: refs/heads/.invalid\n", encoding="utf-8")


@pytest.mark.parametrize("remote", ["origin", "up"])
@pytest.mark.parametrize(
    "kill", [killed, killed_by_an_older_git, killed_before_the_pack]
)
def test_a_clone_killed_in_its_fetch_is_finished_by_the_printed_commands(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    kill: Callable[[Path], None],
    remote: str,
) -> None:
    """git notes which branches to fetch only later, so the clone has its address and no more."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    source = shared(tmp_path)
    git(tmp_path, "init", "-q", str(orders))
    git(orders, "config", f"remote.{remote}.url", url("orders"))
    kill(orders / ".git")
    run = cli(capsys, "status", project)
    line = service_line(run)
    assert line.startswith("orders: present, without its files: "), run.out
    # A clone that is still fetching looks the same. The words name no command, so none is taken for one.
    assert (
        "wait while a git clone still runs in the folder, then run in that folder"
        in line
    )
    assert run.code == 1
    commands = printed_git(line)
    assert commands == [
        ["config", "core.longpaths", "true"],
        ["remote", "set-branches", "--add", remote, '"*"'],
        ["fetch", remote],
        ["switch", "<branch>"],
    ]
    git(orders, "config", f"remote.{remote}.url", str(source))
    for command in commands[:-1]:
        git(orders, *shlex.split(" ".join(command)))
    git(orders, "config", f"remote.{remote}.url", url("orders"))
    # Fetched and still without a file: the state stays until a branch is checked out.
    line = service_line(cli(capsys, "status", project))
    assert line.startswith("orders: present, without its files: "), line
    assert "set-branches" not in line
    git(orders, "switch", "-q", git(source, "branch", "--show-current").strip())
    assert "orders: present" in cli(capsys, "status", project).lines


@pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0,
    reason="mode 000 does not stop root, and Windows has no such mode",
)
@pytest.mark.parametrize(
    ("folder", "mode"), [("objects", 0), ("objects", 0o444), ("objects/pack", 0)]
)
def test_a_clone_killed_in_its_fetch_is_not_ready_where_its_packs_may_not_be_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str, mode: int
) -> None:
    """The part of a pack is all that such a clone has. The answer is one on every version of Python:
    `Path.glob` gives nothing for a folder it may not list, from 3.13 on below a closed one too. The
    folder is named on that service's line, and the run goes on to the other services."""
    project = team(tmp_path, [("orders", url("orders")), ("billing", url("billing"))])
    orders = project / "orders"
    repository(orders, origin=url("orders"))
    repository(project / "billing", origin=url("billing"))
    with_team_block(project, "orders", "billing")
    assert cli(capsys, "status", project).lines[-1] == "status: ready"
    killed_by_an_older_git(orders / ".git")
    line = service_line(cli(capsys, "status", project))
    assert line.startswith("orders: present, without its files: "), line
    closed = orders / ".git" / folder
    before = closed.stat().st_mode
    closed.chmod(mode)
    try:
        run = cli(capsys, "status", project)
    finally:
        closed.chmod(before)
    assert service_line(run) == (
        "orders: could not measure: orders/.git/objects/pack: it could not be listed "
        "(PermissionError)"
    ), run.out
    assert service_line(run, "billing") == "billing: present", run.out
    assert run.lines[-1] == "status: could not measure", run.out
    assert run.code == 2, run.out


def test_a_head_that_names_nothing_readable_stops_no_other_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(tmp_path, [("orders", url("orders")), ("billing", url("billing"))])
    git(
        tmp_path,
        "clone",
        "-q",
        "--no-checkout",
        str(shared(tmp_path)),
        str(project / "orders"),
    )
    git(project / "orders", "remote", "set-url", "origin", url("orders"))
    (project / "orders" / ".git" / "HEAD").write_bytes(b"ref: \0\xff\0\n")
    run = cli(capsys, "status", project)
    assert service_line(run).startswith("orders: present, without its files: ")
    assert "billing: missing" in run.lines, run.out


def test_a_configuration_that_does_not_read_stops_no_check_of_the_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team project's own, and a service's whose row names no address: nothing compares either."""
    project = team(tmp_path, [("orders", "-")])
    git(project, "add", ".")
    git(tmp_path, "clone", "-q", str(shared(tmp_path)), str(project / "orders"))
    for folder in (project, project / "orders"):
        with (folder / ".git" / "config").open("ab") as config:
            config.write(b"[user]\n\tname = \xcf\xe5\n")
    run = cli(capsys, "status", project)
    assert "orders: present" in run.lines, run.out
    assert run.code == 1, run.out


def test_a_git_that_may_still_work_there_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A clone holds `index.lock` while it writes the files, and leaves it when it is killed."""
    project = team(tmp_path, [("orders", url("orders"))])
    half_clone(shared(tmp_path), project / "orders")
    assert "index.lock" not in service_line(cli(capsys, "status", project))
    write(project / "orders" / ".git" / "index.lock", "")
    assert "index.lock" in service_line(cli(capsys, "status", project))


@pytest.mark.parametrize("map_written", [True, False])
def test_the_team_projects_own_clone_is_checked_the_same_way(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], map_written: bool
) -> None:
    """The join clones the team project first, and that clone can stop half-way too. Without the
    map's file the answer would else be read as a team set-up nobody has merged yet."""
    project = team(tmp_path, [])
    git(project, "add", ".")
    git(project, "commit", "-q", "-m", "the team files")
    whole = cli(capsys, "status", project)
    assert "team project: " not in whole.out
    (project / ".git" / "index").unlink()
    if not map_written:
        (project / ".ai" / "team-map.md").unlink()
    run = cli(capsys, "status", project)
    line = next(line for line in run.lines if line.startswith("team project: "))
    assert line.startswith("team project: present, without its files: ")
    assert ["read-tree", "HEAD"] in printed_git(line)
    assert run.code == (1 if map_written else 2), run.out
    if map_written:
        assert run.lines[-1] != whole.lines[-1]


@pytest.mark.parametrize("head", ["branch", "packed branch", "commit"])
def test_a_clone_without_a_checkout_is_named_wherever_its_commit_is_noted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], head: str
) -> None:
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    git(tmp_path, "clone", "-q", "--no-checkout", str(shared(tmp_path)), str(orders))
    git(orders, "remote", "set-url", "origin", url("orders"))
    if head == "packed branch":
        git(orders, "pack-refs", "--all")
    if head == "commit":
        git(orders, "update-ref", "--no-deref", "HEAD", "HEAD")
    run = cli(capsys, "status", project)
    assert any(
        line.startswith("orders: present, without its files: ") for line in run.lines
    ), run.out
    assert run.code == 1


SPLIT = (
    "orders: present: whether all its files are there was not checked, since git keeps a part of "
    "its list of files in a second file (core.splitIndex); `git status` there lists as deleted "
    "each one that is missing"
)


@pytest.mark.parametrize("half", [True, False])
def test_a_split_list_of_files_is_not_taken_for_the_whole_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], half: bool
) -> None:
    """With `core.splitIndex` the names of the files lie partly in a second file, which the kit does
    not read. It then says nothing about which files are there, for a clone whose checkout failed and
    for a finished one alike, and says that it did not check."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    broken = ["-c", "filter.broken.required=true", "-c", "filter.broken.smudge=false"]
    done = subprocess.run(
        [
            "git",
            *(broken if half else []),
            "clone",
            "-q",
            str(shared(tmp_path)),
            str(orders),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ("Clone succeeded, but checkout failed" in done.stderr) is half, done.stderr
    # git writes a clone's first list whole; a later write of the list, this one or any, splits it.
    git(orders, "update-index", "--split-index")
    assert list((orders / ".git").glob("sharedindex.*")), "no split list to test with"
    git(orders, "remote", "set-url", "origin", url("orders"))
    run = cli(capsys, "status", project)
    assert service_line(run) == SPLIT, run.out


def test_the_line_on_a_split_list_stays_beside_the_one_on_an_own_ai_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(tmp_path, [("orders", url("orders"))])
    orders = project / "orders"
    git(tmp_path, "clone", "-q", str(shared(tmp_path)), str(orders))
    git(orders, "remote", "set-url", "origin", url("orders"))
    git(orders, "update-index", "--split-index")
    (orders / ".ai" / "unknown").mkdir(parents=True)
    run = cli(capsys, "status", project)
    assert service_line(run) == (
        f"{SPLIT}; sessions there use its own .ai/ folder for lessons and usage, not the team "
        "project's (not counted as left)"
    ), run.out


def test_a_clone_of_a_repository_with_no_commit_lacks_no_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(tmp_path, [("orders", url("orders"))])
    git(tmp_path, "init", "-q", "--bare", "empty.git")
    git(tmp_path, "clone", "-q", "empty.git", str(project / "orders"))
    git(project / "orders", "remote", "set-url", "origin", url("orders"))
    run = cli(capsys, "status", project)
    assert "orders: present" in run.lines, run.out


def test_a_half_clone_under_another_name_is_not_cloned_a_second_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(tmp_path, [("orders", url("orders"))])
    half_clone(shared(tmp_path), project / "orders-old")
    run = cli(capsys, "status", project)
    assert any(
        line.startswith("orders: present, other folder: orders-old: ")
        for line in run.lines
    ), run.out
    assert clone_commands(run) == []


def test_a_row_with_no_clone_url_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-117"""
    project = team(tmp_path, [("billing", "-")])
    run = cli(capsys, "status", project)
    assert run.code == 1, run.out
    assert any(line.startswith("billing: no clone URL") for line in run.lines), run.out
    assert clone_commands(run) == []


# Each hostile value of the team map, the rule it breaks as the refusal names it, and the
# entry the team folder already holds where the rule needs one. A drive letter is built from
# parts, as the repository's hygiene scan asks of a path shape in a tracked file.
DRIVE = "C" + ":"
REFUSED: tuple[tuple[str, str, str, str, str | None], ...] = (
    ("TC-118", "billing", "-oProxyCommand=x", "the clone URL starts with -", None),
    ("TC-119", "billing", "ext::sh -c x", "the clone URL is not an allowed form", None),
    ("TC-120", "../x", url("x"), "the folder name holds a / or a \\", None),
    ("TC-121", DRIVE + "\\x", url("x"), "the folder name holds a / or a \\", None),
    (
        "TC-121",
        DRIVE + "x",
        url("x"),
        "the folder name starts with a drive letter",
        None,
    ),
    ("TC-122", "a\\b", url("x"), "the folder name holds a / or a \\", None),
    ("TC-123", ".git", url("x"), "the folder name starts with .", None),
    ("TC-123", ".claude", url("x"), "the folder name starts with .", None),
    (
        "TC-124",
        "Orders",
        url("orders"),
        "the folder name differs only in case from an entry of the team folder",
        "orders",
    ),
    (
        "TC-125",
        "CON",
        url("x"),
        "the folder name is a device name Windows reserves",
        None,
    ),
    (
        "TC-139",
        "billing",
        "https://u:tok123@example.test/t/billing.git",
        "the clone URL carries user information or a password",
        None,
    ),
)


@pytest.mark.parametrize(
    ("case", "folder", "clone", "reason", "existing"),
    REFUSED,
    ids=[f"{case} {folder}" for case, folder, *_ in REFUSED],
)
def test_a_hostile_value_is_refused_with_its_rule_and_gets_no_command(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    folder: str,
    clone: str,
    reason: str,
    existing: str | None,
) -> None:
    """team-project-collaboration#TC-118 to team-project-collaboration#TC-125 and
    team-project-collaboration#TC-139: each value is refused, the line names the rule and never
    the value, and no clone command is printed. TC-139's token is in no output at all."""
    project = team(tmp_path, [(folder, clone)])
    if existing is not None:
        repository(project / existing, origin=url(existing))
    run = cli(capsys, "status", project)
    assert run.code == 1, (case, run.out)
    assert any(line.startswith(f"{folder}: refused: {reason}") for line in run.lines), (
        case,
        run.out,
    )
    assert clone_commands(run) == [], (case, run.out)
    assert clone not in run.out, (case, run.out)
    assert "tok123" not in run.out, (case, run.out)


def test_a_map_file_that_is_a_folder_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-155"""
    project = ready_team(tmp_path)
    (project / ".ai" / "team-map.md").unlink()
    (project / ".ai" / "team-map.md").mkdir()
    run = cli(capsys, "status", project)
    assert run.code == 2, run.out
    assert any("could not measure" in line for line in run.lines), run.out
    assert not any(line.startswith("orders:") for line in run.lines), run.out
    assert clone_commands(run) == []


# --- status: the release check (CLI) --------------------------------------------------------


def test_the_release_reads_match_when_the_team_release_is_the_installed_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-85"""
    run = cli(capsys, "status", ready_team(tmp_path))
    assert release_line(run).startswith("release: match"), run.out
    assert run.code == 0, run.out


def test_a_release_that_differs_prints_both_and_the_hosts_command_to_move(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-86: both releases, Claude Code's steps from the adoption
    guide (save `claude plugin list --json` first, remove, add the release, reinstall each pack
    with its own scope, in that order), Codex's `--ref` line marked unverified, and the line that
    the move applies to all the member's projects."""
    run = cli(capsys, "status", ready_team(tmp_path, release="0.0.1"))
    assert (
        release_line(run) == f"release: differs: installed {own_release()}, team 0.0.1"
    )
    steps = (
        "claude plugin list --json",
        "claude plugin marketplace remove lemmi",
        "claude plugin marketplace add lemmi-ukraine/lemmi-ai-kit@0.0.1",
        "claude plugin install lemmi-ai-kit-core@lemmi --scope",
    )
    at = [
        next((n for n, line in enumerate(run.lines) if step in line), -1)
        for step in steps
    ]
    assert -1 not in at and at == sorted(at), (at, run.out)
    (codex,) = (line for line in run.lines if "codex plugin" in line)
    assert "--ref 0.0.1" in codex and "unverified" in codex, codex
    assert any("this applies to all your projects" in line for line in run.lines)
    assert run.code == 1, run.out


def test_a_plugin_that_is_no_kit_pack_is_named_and_reaches_no_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-88, as the team-status-repairs task changed it: the kit's
    own pack is kept beside a name that is none, `status` names the other as a plugin of its
    own, a write keeps the `Team kit:` line with both, and no command to move to the team
    release installs it: the line after those commands says that the list leaves it out."""
    packs = '["core", "company-base"]'
    project = ready_team(tmp_path, release="0.0.1", packs=packs)
    run = cli(capsys, "status", project)
    assert (
        "packs: core; other plugins, no packs of the installed kit: company-base"
        in run.lines
    ), run.out
    commands = [line for line in run.lines if "claude plugin" in line]
    assert any("lemmi-ai-kit-core@lemmi" in line for line in commands), run.out
    assert not any("company-base" in line for line in commands), run.out
    at = run.lines.index(
        "release:     not in this list: company-base: a pack of the kit's release 0.0.1, or a "
        "plugin of the team's own; look in that release first, then in the team's rules"
    )
    assert "claude plugin install" in run.lines[at - 1], run.out
    write(project / ".ai" / "team-kit.toml", kit_text("0.0.1", '["company-base"]'))
    alone = cli(capsys, "status", project)
    instead = run.lines[at].replace("not in this list", "no command here for")
    assert instead in alone.lines, alone.out
    assert "claude plugin install" not in alone.out, alone.out
    write(project / ".ai" / "team-kit.toml", kit_text("0.0.1", "[]"))
    none = cli(capsys, "status", project)
    assert "claude plugin install <plugin of each pack>@lemmi" in none.out, none.out
    write(project / ".ai" / "team-kit.toml", kit_text("0.0.1", packs))
    written = run_cli(capsys, "service-index", "--workspace", str(project), "--write")
    assert written.code == 0, written.out
    line = "Team kit: 0.0.1, packs core, other plugins company-base"
    assert line in team_block_body(project), team_block_body(project)
    assert line in (project / "AGENTS.md").read_text(encoding="utf-8").splitlines()


def test_a_pack_written_by_its_plugin_name_is_that_pack(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team-status-blind-spots task: `lemmi-ai-kit-python`, the name the host shows, is the
    pack `python`, once, also beside that name, and the commands to move install it."""
    packs = '["core", "lemmi-ai-kit-python", "python"]'
    run = cli(capsys, "status", ready_team(tmp_path, release="0.0.1", packs=packs))
    assert "packs: core, python" in run.lines, run.out
    assert run.out.count("claude plugin install lemmi-ai-kit-python@lemmi") == 1


def test_the_lead_moving_the_team_release_turns_a_match_into_a_difference(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-90: a committed match, then the release edited to 99.0.0
    and committed."""
    project = ready_team(tmp_path)
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "team kit")
    before = cli(capsys, "status", project)
    assert release_line(before).startswith("release: match"), before.out
    write(project / ".ai" / "team-kit.toml", kit_text("99.0.0"))
    git(project, "commit", "-q", "-am", "move the team")
    after = cli(capsys, "status", project)
    assert (
        release_line(after)
        == f"release: differs: installed {own_release()}, team 99.0.0"
    )
    assert any("lemmi-ukraine/lemmi-ai-kit@99.0.0" in line for line in after.lines)
    assert (before.code, after.code) == (0, 1)


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (None, "no .ai/team-kit.toml"),
        ('release = "1.4.0\n', ".ai/team-kit.toml is not TOML"),
    ],
    ids=["missing", "not TOML"],
)
def test_a_team_kit_file_that_cannot_be_read_is_unknown_never_match(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: str | None, reason: str
) -> None:
    """team-project-collaboration#TC-161"""
    project = ready_team(tmp_path)
    kit = project / ".ai" / "team-kit.toml"
    if content is None:
        kit.unlink()
    else:
        write(kit, content)
    run = cli(capsys, "status", project)
    assert release_line(run) == f"release: unknown: {reason}", run.out
    assert not any(line.startswith("release: match") for line in run.lines)
    # The team block cannot be composed from a file that is no TOML, in any layout.
    assert run.code == (1 if content is None else 2), run.out


# --- preflight: the first commit (CLI) ------------------------------------------------------


def set_up(root: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """A parent-layout team project right after setup: the scaffold's files, the workspace
    `.gitignore`, the map and the team kit file in a new repository, beside two service
    repositories with a commit each, which that `.gitignore` ignores."""
    project = root / "team"
    project.mkdir()
    assert main(["scaffold", str(project)]) == 0
    capsys.readouterr()
    git(project, "init", "-q", "-b", "main")
    with (project / ".gitignore").open("a", encoding="utf-8") as ignore:
        ignore.write(WORKSPACE_IGNORE)
    write(
        project / ".ai" / "team-map.md",
        map_text([(name, url(name)) for name in SERVICES]),
    )
    write(project / ".ai" / "team-kit.toml", kit_text(own_release()))
    for name in SERVICES:
        repository(project / name, origin=url(name), commit=True)
    return project


def listed(run: Run) -> list[str]:
    return [line[2:] for line in run.lines if line.startswith("  ")]


def refused(run: Run) -> list[str]:
    return [line for line in run.lines if line.startswith("refused: ")]


# How a refusal of a file for the folder it lies in ends.
STAYS_HERE = (
    "; take it out of the index and of the commits that were not pushed, and name the folder in "
    ".gitignore"
)


def in_a_mapped_folder(path: str, folder: str, place: str = "") -> str:
    """What `preflight` says when no repository lies there: the folder can be part of this one."""
    return (
        f"refused: {path}: a file under the service folder {folder}{place}; if the folder is part "
        "of this repository, name each service folder of this repository in "
        ".ai/service-folders.txt, which git must track; if not,"
        f"{STAYS_HERE.removeprefix(';')}"
    )


def in_a_service(path: str, folder: str, place: str = "") -> str:
    return (
        f"refused: {path}: a file under the service folder {folder}{place}{STAYS_HERE}"
    )


def in_local_only(path: str, folder: str, place: str = "") -> str:
    return f"refused: {path}: a file under the local-only folder {folder}{place}{STAYS_HERE}"


def test_preflight_right_after_setup_lists_the_team_files_and_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-94"""
    run = cli(capsys, "preflight", set_up(tmp_path, capsys))
    expected = {
        "AGENTS.md",
        "CLAUDE.md",
        ".gitignore",
        ".ai/team-map.md",
        ".ai/team-kit.toml",
        ".ai/tmp/.gitignore",
        ".ai/usage/.gitignore",
    }
    assert expected <= set(listed(run)), run.out
    assert not any(path.split("/")[0] in SERVICES for path in listed(run)), run.out
    assert refused(run) == [], run.out
    assert run.code == 0, run.out


def test_preflight_names_a_team_file_git_ignores_and_stays_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """team-project-collaboration#TC-94, the lead's own excludes file ignores every team file: a line
    for each, with the rule's command and the way out, and still ready, since a team may mean it.
    The way out followed, no line is left. The control: with no such rule there is none."""
    assert team_project.TEAM_RULES_FILE == service_index.TEAM_RULES_FILE
    names = (
        ".ai/service-folders.txt",
        ".ai/team-kit.toml",
        ".ai/team-map.md",
        ".ai/team-rules.md",
        "AGENTS.md",
        "CLAUDE.md",
    )
    team_files = team_project._TEAM_FILES  # pyright: ignore[reportPrivateUsage]
    assert set(names) == set(team_files)
    project = set_up(tmp_path, capsys)
    write(project / ".ai" / "team-rules.md", "- Always run the contract tests.\n")
    write(project / ".ai" / "service-folders.txt", "orders\nbilling\n")
    control = cli(capsys, "preflight", project)
    assert "left out" not in control.out, control.out
    excludes = tmp_path / "excludes"
    write(excludes, "".join(f"/{name}\n" for name in (*names, "notes.md")))
    write(project / "notes.md", "a note of the lead's own\n")
    with own_git_config.open("a", encoding="utf-8") as settings:
        settings.write(f'[core]\n\texcludesFile = "{excludes.as_posix()}"\n')
    run = cli(capsys, "preflight", project)
    assert [line for line in run.lines if line.startswith("left out")] == [
        f"left out: {name}: git ignores it, so no member gets it; git check-ignore -v {name} "
        f"names the rule, git add -f {name} adds it"
        for name in names
    ], run.out
    assert not set(names) & set(listed(run)), run.out
    assert run.lines[-1] == "preflight: ready" and run.code == 0, run.out
    for name in names:
        assert "excludes:" in git(project, "check-ignore", "-v", name)
        git(project, "add", "-f", name)
    after = cli(capsys, "preflight", project)
    assert "left out" not in after.out and set(names) <= set(listed(after)), after.out


@pytest.mark.parametrize(
    "folder", ["orders", "scratch"], ids=["mapped", "not in the map"]
)
def test_preflight_refuses_a_service_folder_added_to_the_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str
) -> None:
    """team-project-collaboration#TC-95; the second variant is a repository directly in the
    team folder that the map does not name, refused by its `.git` alone."""
    project = set_up(tmp_path, capsys)
    if folder not in SERVICES:
        repository(project / folder, commit=True)
    git(project, "add", "-f", folder)
    assert git(project, "ls-files", "--stage", folder).startswith("160000 ")
    run = cli(capsys, "preflight", project)
    assert refused(run) == [in_a_service(folder, folder)], run.out
    assert run.code == 1, run.out


@pytest.mark.parametrize(
    "folder",
    [*(f".ai/{name}" for name in team_project.LOCAL_ONLY_FOLDERS), ".AI/Handoffs"],
)
def test_preflight_refuses_a_hand_off_forced_into_the_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folder: str
) -> None:
    """team-project-collaboration#TC-96, each local-only folder, and one in another letter
    case, which a file system that ignores case takes for the same folder."""
    project = set_up(tmp_path, capsys)
    write(project / folder / "note.md", "a note that stays here\n")
    git(project, "add", "-f", f"{folder}/note.md")
    assert git(project, "ls-files").split() == [f"{folder}/note.md"]  # precondition
    run = cli(capsys, "preflight", project)
    assert refused(run) == [in_local_only(f"{folder}/note.md", folder)], run.out
    assert run.code == 1, run.out


def test_preflight_refuses_a_service_folder_in_another_letter_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-179: the map names `orders`, and the commit would hold a
    file under `Orders`, the same folder where the file system ignores case."""
    project = set_up(tmp_path, capsys)
    shutil.rmtree(project / "orders")
    write(project / "Orders" / "main.py", "print('orders')\n")
    git(project, "add", "-f", "Orders/main.py")
    run = cli(capsys, "preflight", project)
    assert refused(run) == [in_a_mapped_folder("Orders/main.py", "Orders")], run.out


@pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0,
    reason="mode 000 does not stop root, and Windows has no such mode",
)
def test_preflight_never_passes_over_a_file_it_may_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-156, an untracked file at mode 000 that holds a credential:
    could not measure, naming the file, never ready."""
    project = set_up(tmp_path, capsys)
    closed = project / "closed.md"
    write(closed, "clone https://u:p@example.test/x.git\n")
    closed.chmod(0)
    try:
        run = cli(capsys, "preflight", project)
    finally:
        closed.chmod(0o644)
    assert run.code == 2, run.out
    assert run.lines == [
        "closed.md: could not measure: it could not be read (PermissionError)",
        "preflight: could not measure",
    ], run.out


def test_preflight_never_passes_over_a_merge_it_cannot_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-156, git's file on a merge in progress: a folder at its path,
    which no system reads as a file, is could not measure, not a merge of nothing."""
    project = set_up(tmp_path, capsys)
    (project / ".git" / "MERGE_HEAD").mkdir()
    run = cli(capsys, "preflight", project)
    assert run.code == 2, run.out
    assert run.lines[0].startswith(
        ".git/MERGE_HEAD: could not measure: it could not be read ("
    ), run.out
    assert run.lines[1:] == ["preflight: could not measure"], run.out


def test_a_git_that_gives_no_answer_in_time_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-project-collaboration#TC-156, the time limit: no git answers within 0 s."""
    project = set_up(tmp_path, capsys)
    # Lowers a limit to reach the branch behind it, which no real repository reaches quickly.
    monkeypatch.setattr(git_objects, "_GIT_TIMEOUT_SECONDS", 0)
    run = cli(capsys, "preflight", project)
    assert run.lines == [
        "could not measure: git rev-parse gave no answer within 0 s",
        "preflight: could not measure",
    ], run.out
    assert run.code == 2, run.out


@pytest.mark.parametrize("name", ["GIT_INDEX_FILE", "GIT_DIR"])
def test_preflight_reads_the_team_project_whatever_repository_git_is_pointed_at(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    """team-project-collaboration#TC-96 with a variable set that points git at an earlier copy of
    the repository or of its index, as a git hook can set it: the hand-off staged since is
    refused."""
    project = set_up(tmp_path, capsys)
    git(project, "add", "-A")
    earlier = tmp_path / "earlier"
    shutil.copytree(project / ".git", earlier)
    write(project / ".ai" / "handoffs" / "note.md", "a note that stays here\n")
    git(project, "add", "-f", ".ai/handoffs/note.md")
    # Process state: git and the command under test read it, as in a hook.
    monkeypatch.setenv(
        name, str(earlier / "index" if name == "GIT_INDEX_FILE" else earlier)
    )
    run = cli(capsys, "preflight", project)
    held = in_local_only(".ai/handoffs/note.md", ".ai/handoffs")
    assert refused(run) == [held], run.out


def test_preflight_refuses_a_url_with_a_credential_and_allows_an_ssh_user(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-97, a password in a URL of another scheme, and a placeholder in its
    place, which passes unless a default value stands behind the name."""
    project = set_up(tmp_path, capsys)
    lines = {
        "remote-a.md": "clone https://u:p@example.test/x.git\n",
        "remote-b.md": "clone git@example.test:x.git\n",
        "remote-c.md": "clone ssh://git@example.test/x.git\n",
        "remote-d.md": "clone ssh://git:p@example.test/x.git\n",
        "remote-e.md": "connect to postgres://app:p@db.example.test/orders\n",
        "remote-f.md": "connect to postgres://app:${DB_PASSWORD}@db.example.test/orders\n",
        "remote-g.md": "connect to postgres://app:${DB_PASSWORD:-p}@db.example.test/orders\n",
    }
    for name, line in lines.items():
        write(project / name, line)
    run = cli(capsys, "preflight", project)
    assert set(lines) <= set(listed(run)), run.out
    assert refused(run) == [
        holds_a_url(f"remote-{letter}.md") for letter in ("a", "d", "e", "g")
    ], run.out
    assert run.code == 1, run.out


def test_preflight_reads_a_password_that_holds_a_slash_and_a_url_with_escaped_ones(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-97, a password with a `/`, `?`, `#` or quote left unencoded,
    which clients of other schemes than http take, one that begins as a port or a placeholder does,
    and a URL in JSON whose writer escapes each slash. The controls, not refused: an escaped URL with
    no user, a port, a list of hosts with ports, or a port that a program fills in, each with an `@`
    after it, and a regular expression that masks credentials."""
    project = set_up(tmp_path, capsys)
    held = {
        "amqp.txt": "amqp://u:p?q@mq.example.test\n",
        "digits.txt": "postgres://app:12,ab/cd@db.example.test/orders\n",
        "dollar.txt": "postgres://app:$ecret/cd@db.example.test/orders\n",
        "escaped-signs.json": '{"origin": "https:\\/\\/u:p(x.*@example.test\\/x.git"}\n',
        "escaped-user.json": '{"origin": "https:\\/\\/tok123@example.test\\/x.git"}\n',
        "escaped.json": '{"origin": "https:\\/\\/u:p@example.test\\/x.git"}\n',
        "hash.txt": "postgres://app:pa#ss@db.example.test/orders\n",
        "quote.txt": "postgres://app:pa'ss@db.example.test/orders\n",
        "slash.txt": "postgres://app:ab/cd+ef==@db.example.test/orders\n",
    }
    free = {
        "clean.json": '{"origin": "https:\\/\\/example.test\\/x.git"}\n',
        "digest.txt": "docker://reg.example.test:5000/image@sha256:aa\n",
        "groups.js": "url.replace(/https:\\/\\/([^:]+):([^@]+)@/, 'https://')\n",
        "hosts.yml": "hosts: mongodb://h1:27017,h2:27017/app?appName=a@b\n",
        "mask.js": "url.replace(/https:\\/\\/.*@/, 'https://')\n",
        "mask-amqp.js": "url.replace(/amqp:\\/\\/.*:.*@/, 'amqp://')\n",
        "named-port.txt": "http://localhost:PORT/@vite/client\n",
        "port.txt": "http://localhost:8080/a@b https://localhost:8443/a@b\n",
        "query.txt": "redis://localhost:6379/0?name=a@b\n",
        "template.ts": "const client = `ws://${host}:${port}/@vite/client`\n",
    }
    for name, text in {**held, **free}.items():
        write(project / name, text)
    run = cli(capsys, "preflight", project)
    assert set(held) | set(free) <= set(listed(run)), run.out
    assert refused(run) == [holds_a_url(name) for name in held], run.out


def test_preflight_refuses_a_committed_home_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-98"""
    project = set_up(tmp_path, capsys)
    # Built from parts: the repository's hygiene scan refuses a home path in a tracked file.
    write(project / "paths.md", "the repo sits at " + "/" + "Users" + "/someone/repo\n")
    git(project, "add", "paths.md")
    git(project, "commit", "-q", "-m", "paths")
    run = cli(capsys, "preflight", project)
    assert refused(run) == [holds_a_home("paths.md", place=sent_by(project, "HEAD"))], (
        run.out
    )
    assert run.code == 1, run.out


def test_preflight_takes_no_folder_named_home_for_a_home_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-98, the forms of a home path and what looks like one. Not
    refused, a folder named `home` that a relative path or a web address passes through: one that
    starts with a name, `.`, `~` or, in quotes, `@/` or `#/`, or stands behind the `)`, `]` or `}` of
    a route's group or of a part that is filled in, and an http or https address, with a port, a
    hash route or another address in it. Refused, an absolute path at any depth: below a mounted
    drive, a volume or a data folder, on another host, in a URL of another scheme, after an option,
    an escape, a colour code or Markdown's `_`, behind an `@` that names a file to import or to
    read, and as a value of an address's query."""
    project = set_up(tmp_path, capsys)
    # Built from parts: the repository's hygiene scan refuses a home path in a tracked file.
    home, users = "/" + "home", "/" + "Users"
    free = {
        "address.md": f"see https://example.invalid{home}/about\n",
        "alias.ts": f"import {{ Home }} from '@{home}/HomePage'\n",
        "archive.md": f"https://a.invalid/2020/https://b.invalid{home}/about\n",
        "diff.txt": f"diff --git a{home}/index.ts b{home}/index.ts\n",
        "filled.html": f'<a href="{{{{ base }}}}{home}/about">\n',
        "glob.json": f'{{"include": ["src/**{home}/index.ts"]}}\n',
        "group.md": f"app/(site){home}/page.tsx\n",
        "hash.md": f"http://localhost:3000/#{home}/about\n",
        "import.ts": f"import Home from './pages{home}/Home'\n",
        "locale.md": f"app/[locale]{home}/page.tsx\n",
        "parent.md": f"see ..{home}/index.ts and src{home}/index.ts\n",
        "reference.json": f'{{"$ref": "#/components{users}/x", "to": "#{home}/x"}}\n',
        "tabs.ts": f"export {{ default }} from '../(tabs){home}/index'\n",
        "template.ts": f"fetch(`${{API_URL}}{home}/stats`)\n",
        "tilde.md": f"cd ~{home}/notes\n",
    }
    held = {
        "bold.md": f"see __{home}/someone/repo__\n",
        "colour.txt": f"\\u001b[0m{home}/someone/x\n",
        "data.md": f"rsync /data{home}/someone/x .\n",
        "drive.md": f"/mnt/c{users}/someone/repo\n",
        "erase.txt": f"\x1b[35m\x1b[K{home}/someone/x.c\n",
        "escape.txt": f'"failed\\n{home}/someone/repo"\n',
        "escaped-space.md": f"cd /data/My\\ Files{home}/someone\n",
        "fedora.md": f"/var{home}/someone/repo\n",
        "file.md": f"file://{home}/someone/repo\n",
        "freebsd.md": f"/usr{home}/someone/repo\n",
        "host-file.md": f"file://localhost{home}/someone/repo\n",
        "import.md": f"@{users}/someone/.claude/rules.md\n",
        "italics.md": f"see _{home}/someone/repo_\n",
        "later.md": f"see src{home}/index.ts\n\nand {home}/someone/repo\n",
        "linux.md": f"cd {home}/someone/repo\n",
        "mac-var.md": f"/private/var{home}/someone/repo\n",
        "mount.env": f"DATA=/mnt{home}/someone/data\n",
        "net.md": f"/net{users}/someone/repo\n",
        "nfs.md": f"/nfs{home}/someone/repo and nas:{home}/someone\n",
        "option.md": f"cc -I{home}/someone/include\n",
        "port.md": f"ssh://git@example.test:2222{home}/someone/repo.git\n",
        "query.md": f"https://example.invalid/open?file={home}/someone/repo\n",
        "read.md": f"curl -d @{home}/someone/x.json -F file=@{users}/someone/x.pdf\n",
        "real-colour.txt": f"\x1b[32m{home}/someone/x\n",
        "shell.md": f"curl https://example.invalid/x&&{home}/someone/run\n",
        "srv.md": f"/srv{home}/someone/repo\n",
        "ssh.md": f"git clone ssh://git@example.test{home}/someone/repo.git\n",
        "volume.md": f"/Volumes/Macintosh HD{users}/someone/repo\n",
        "wsl-new.json": f'{{"path": "//wsl.localhost/Ubuntu{home}/someone/repo"}}\n',
        "wsl-old.json": f'{{"path": "//wsl$/Ubuntu{home}/someone/repo"}}\n',
        "wsl.code-workspace": f'{{"uri": "vscode-remote://wsl+ubuntu{home}/someone/r"}}\n',
    }
    for name, text in {**free, **held}.items():
        write(project / name, text)
    run = cli(capsys, "preflight", project)
    assert set(free) | set(held) <= set(listed(run)), run.out
    assert refused(run) == [
        holds_a_home(name, 3 if name == "later.md" else 1) for name in held
    ], run.out


def two_branches(names: str) -> str:
    """What `preflight` says of the local branches `names` before a first push."""
    return (
        f"more than one branch to push ({names}); the first push sends exactly one: for each branch "
        "that is not pushed run git tag --no-sign <tag> refs/heads/<branch> && git branch -D <branch>, "
        "which keeps its commits"
    )


def in_a_shell(folder: Path, command: str) -> None:
    """Run the printed `command` in `folder` as an agent does: in a shell, with no editor. The name and
    the address of `IDENTITY` go along, because a printed `git merge` makes a commit, and a machine
    that runs the tests may have neither."""
    name, address = (each.partition("=")[2] for each in IDENTITY[1::2])
    who = {
        f"GIT_{role}_{part}": value
        for role in ("AUTHOR", "COMMITTER")
        for part, value in (("NAME", name), ("EMAIL", address))
    }
    done = subprocess.run(
        ["/bin/sh", "-c", command],
        cwd=folder,
        env={**c_locale(), **who, "GIT_EDITOR": "false"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"{command}: {done.stderr}"


def keep_as_tag(folder: Path, said: str, tag: str, branch: str) -> None:
    """Do for `branch` what the refusal `said` prints."""
    (command,) = re.findall(r" run (git tag .*?), which", said)
    in_a_shell(folder, command.replace("<tag>", tag).replace("<branch>", branch))


@needs_sh
def test_preflight_refuses_more_than_one_branch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-99, and the way out that the refusal prints: the other branch
    stands behind a tag, its commit is still there, and the project is ready. An older tag with the
    branch's own name, which git reads before the branch, does not take its place."""
    project = set_up(tmp_path, capsys)
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "team files")
    git(project, "branch", "other")
    git(project, "tag", "--no-sign", "other", "main")
    write(project / "mine.md", "a note\n")
    git(project, "switch", "-q", "other")
    mine = committed(project, {"mine.md": "a note\n"})
    git(project, "switch", "-q", "main")
    run = cli(capsys, "preflight", project)
    assert refused(run) == [f"refused: {two_branches('main, other')}"], run.out
    assert run.code == 1, run.out
    keep_as_tag(project, refused(run)[0], "kept/other", "other")
    after = cli(capsys, "preflight", project)
    assert (after.code, refused(after)) == (0, []), after.out
    assert git(project, "rev-parse", "kept/other").strip() == mine


def test_preflight_does_not_count_a_branch_a_remote_already_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-99 (the pushed default branch): a monorepo's `main` is
    already on its remote, cloned with `--no-local`, and a member adds the team files on a new
    branch. `main` is not counted and nothing is refused; nor is a second unpushed branch, the
    member's own, which the push of the checked-out branch does not send."""
    (tmp_path / "lead").mkdir()
    lead = set_up(tmp_path / "lead", capsys)
    git(lead, "add", "-A")
    git(lead, "commit", "-q", "-m", "monorepo")
    remote = tmp_path / "remote.git"
    git(tmp_path, "clone", "-q", "--bare", "--no-local", str(lead), str(remote))
    member = tmp_path / "member"
    git(tmp_path, "clone", "-q", "--no-local", str(remote), str(member))
    git(member, "switch", "-q", "-c", "team-files")
    write(member / "notes.md", "the team's notes\n")
    git(member, "add", "notes.md")
    git(member, "commit", "-q", "-m", "team files")
    assert git(member, "branch", "--format=%(refname:short)").split() == [
        "main",
        "team-files",
    ]
    run = cli(capsys, "preflight", member)
    assert refused(run) == [], run.out
    assert run.code == 0, run.out
    git(member, "branch", "second")
    beside = cli(capsys, "preflight", member)
    assert refused(beside) == [], beside.out
    assert beside.code == 0, beside.out


def pushed_member(root: Path, files: Mapping[str, str] | None = None) -> Path:
    """A member's clone of a team project whose `main` is pushed, a file named `HEAD` in it, and
    `files`."""
    remotes = root / "remotes"
    remotes.mkdir()
    team_map = map_text([(name, url(name)) for name in SERVICES])
    held = {".ai/team-map.md": team_map, "HEAD": "a file\n", **(files or {})}
    remote = bare(remotes, "team", held)
    member = root / "member"
    git(root, "clone", "-q", "--no-local", str(remote), str(member))
    return member


# Built from parts: the repository's hygiene scan refuses a home path in a tracked file.
HOME_LINE = "the repo sits at /" + "Users" + "/someone/repo\n"


def test_preflight_after_a_push_reads_what_head_would_send_and_no_other_branch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-191, with a remote-tracking ref: a home path committed on a
    second local branch alone is not read, and the answer is the one without that branch. The
    same file in an unpushed commit of `main`, below the new branch, is refused: the push of
    the new branch sends that commit too."""
    member = pushed_member(tmp_path)
    git(member, "switch", "-q", "-c", "team-files")
    write(member / "notes.md", "the team's notes\n")
    git(member, "add", "notes.md")
    git(member, "commit", "-q", "-m", "team files")
    alone = cli(capsys, "preflight", member)
    assert alone.code == 0, alone.out
    git(member, "switch", "-q", "-c", "mine", "main")
    write(member / "mine.md", HOME_LINE)
    git(member, "add", "mine.md")
    git(member, "commit", "-q", "-m", "my own")
    git(member, "switch", "-q", "team-files")
    assert not (
        member / "mine.md"
    ).exists()  # positive precondition: in that commit alone
    beside = cli(capsys, "preflight", member)
    assert (beside.code, beside.out) == (0, alone.out)
    git(member, "switch", "-q", "main")
    git(member, "merge", "-q", "--ff-only", "mine")
    git(member, "rm", "-q", "mine.md")
    git(member, "commit", "-q", "-m", "mine dropped")
    git(member, "switch", "-q", "-c", "above-main")
    below = cli(capsys, "preflight", member)
    assert refused(below) == [
        holds_a_home("mine.md", place=sent_by(member, "HEAD~1"))
    ], below.out
    assert below.code == 1, below.out


@pytest.mark.parametrize("push", ["first", "later"])
def test_preflight_reads_the_message_of_each_commit_the_push_sends(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], push: str
) -> None:
    """team-project-collaboration#TC-97, team-project-collaboration#TC-98: a URL with a password
    and a home path in the body of a commit below the newest one, each refused by the commit's id
    and never printed. The controls: the same commits with a clean message, and, once `origin`
    holds the commit, the next push."""
    member = pushed_member(tmp_path)
    if push == "first":
        git(member, "remote", "remove", "origin")
    committed(member, {"one.md": "one\n"})
    clean = cli(capsys, "preflight", member)
    assert (clean.code, refused(clean)) == (0, []), clean.out
    write(member / "two.md", "two\n")
    git(member, "add", "two.md")
    git(member, "commit", "-q", "-m", "add two", "-m", f"{SECRET_LINE}{HOME_LINE}")
    held = git(member, "rev-parse", "--short", "HEAD").strip()
    committed(member, {"three.md": "three\n"})
    run = cli(capsys, "preflight", member)
    assert refused(run) == [
        f"refused: commit {held}: its message {reason}{hint(reason)}"
        for reason in OTHER_REASONS
    ], run.out
    assert run.code == 1, run.out
    assert "u:p@" not in run.out and "someone" not in run.out, run.out
    if push == "later":
        git(member, "push", "-q", "origin", "main")
        pushed = cli(capsys, "preflight", member)
        assert (pushed.code, refused(pushed)) == (0, []), pushed.out


def test_preflight_after_a_push_refuses_a_detached_head_and_reads_its_commits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-99, with a remote-tracking ref and no branch checked out:
    refused, naming the command that makes one, and the commits `HEAD` alone holds are read: the
    file they add is deleted in the second one, so no other copy of it is there. That
    command run, only what they hold is refused. A new branch with no commit yet has nothing to
    send and is not refused."""
    member = pushed_member(tmp_path)
    git(member, "switch", "-q", "--detach")
    write(member / "mine.md", HOME_LINE)
    git(member, "add", "mine.md")
    git(member, "commit", "-q", "-m", "my own")
    git(member, "rm", "-q", "mine.md")
    git(member, "commit", "-q", "-m", "mine dropped")
    detached = cli(capsys, "preflight", member)
    home, head = refused(detached)
    held = sent_by(member, "HEAD~1")
    assert home == holds_a_home("mine.md", place=held), detached.out
    assert "detached" in head and "; run git switch -c <branch>" in head, head
    assert detached.code == 1, detached.out
    git(member, "switch", "-q", "-c", "team-files")
    assert refused(cli(capsys, "preflight", member)) == [home]
    git(member, "switch", "-q", "--orphan", "fresh")
    git(member, "checkout", "-q", "origin/main", "--", ".")
    unborn = cli(capsys, "preflight", member)
    assert refused(unborn) == [], unborn.out
    assert unborn.code == 0, unborn.out


def test_a_first_push_from_a_detached_head_is_refused_and_its_commits_are_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-99, as on a later push: `git push origin HEAD:refs/heads/main`
    would send commits that no branch holds. Here one adds a home path and the next takes it out. The
    way out is taken as it is printed, first for the detached `HEAD`, then for the two branches that
    are there now, and what is left is the home path."""
    member = pushed_member(tmp_path)
    git(member, "remote", "remove", "origin")
    git(member, "switch", "-q", "--detach")
    first = committed(member, {"mine.md": HOME_LINE})
    committed(member, {"mine.md": None})
    home = holds_a_home("mine.md", place=sent_by(member, first))
    run = cli(capsys, "preflight", member)
    held, head = refused(run)
    assert held == home and run.code == 1, run.out
    assert "detached" in head and "; run git switch -c <branch>" in head, head
    git(member, "branch", "mine")
    several = refused(cli(capsys, "preflight", member))
    assert several == [home, head, f"refused: {two_branches('main, mine')}"], several
    git(member, "branch", "-D", "mine")
    git(member, "switch", "-q", "-c", "team-files")
    two = refused(cli(capsys, "preflight", member))
    assert two == [home, f"refused: {two_branches('main, team-files')}"], two
    git(member, "tag", "kept", "main")
    git(member, "branch", "-D", "main")
    assert refused(cli(capsys, "preflight", member)) == [home]


def test_preflight_reads_what_only_another_remote_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-191, with a second remote: the push goes to `origin`, so
    commits that only the remote `backup` holds are read, and a home path one of them adds and
    the next deletes is refused. The control: `origin` holds them too, and nothing is refused.
    With `origin` renamed and a new one added, no ref of `origin` is left: a first push, for
    which every local branch is read and more than one is refused, whatever `old` holds."""
    member = pushed_member(tmp_path)
    git(member, "switch", "-q", "-c", "team-files")
    write(member / "mine.md", HOME_LINE)
    git(member, "add", "mine.md")
    git(member, "commit", "-q", "-m", "my own")
    git(member, "rm", "-q", "mine.md")
    git(member, "commit", "-q", "-m", "mine dropped")
    backup = tmp_path / "backup.git"
    git(tmp_path, "init", "-q", "--bare", str(backup))
    git(member, "remote", "add", "backup", str(backup))
    git(member, "push", "-q", "backup", "team-files")
    home = holds_a_home("mine.md", place=sent_by(member, "HEAD~1"))
    unread = cli(capsys, "preflight", member)
    assert refused(unread) == [home], unread.out
    assert unread.code == 1, unread.out
    git(member, "push", "-q", "origin", "team-files")
    held = cli(capsys, "preflight", member)
    assert (held.code, refused(held)) == (0, []), held.out
    git(member, "remote", "rename", "origin", "old")
    git(member, "remote", "add", "origin", str(tmp_path / "new.git"))
    first = cli(capsys, "preflight", member)
    assert refused(first) == [
        home,
        f"refused: {two_branches('main, team-files')}",
    ], first.out
    assert first.code == 1, first.out


def line_that_prunes() -> str:
    """The line that kit-setup's page on the publish gives for a branch deleted on the host."""
    root = Path(__file__).resolve().parents[1]
    page = root / "plugins/core/skills/kit-setup/references/team-project.md"
    (line,) = re.findall(
        r"`(git fetch --prune[^`]*)`", page.read_text(encoding="utf-8")
    )
    return line


def test_a_branch_the_host_deleted_counts_as_held_until_a_fetch_that_prunes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-191, as kit-setup's page on the publish says: the host holds the
    commit no more, and this clone's record of the branch says that it does."""
    member = pushed_member(tmp_path)
    git(member, "switch", "-q", "-c", "feature")
    commit = committed(member, {"mine.md": HOME_LINE})
    git(member, "push", "-q", "origin", "feature")
    git(tmp_path / "remotes" / "team.git", "branch", "-D", "feature")
    git(member, "fetch", "-q", "origin")
    held = cli(capsys, "preflight", member)
    assert (held.code, refused(held)) == (0, []), held.out
    git(member, *shlex.split(line_that_prunes())[1:])
    run = cli(capsys, "preflight", member)
    home = holds_a_home("mine.md", place=sent_by(member, commit))
    assert (run.code, refused(run)) == (1, [home]), run.out


@needs_sh
@pytest.mark.parametrize(
    "setting",
    [
        ("fetch.pruneTags", "true"),
        ("remote.origin.pruneTags", "true"),
        ("remote.origin.fetch", "+refs/tags/*:refs/tags/*"),
    ],
    ids=" ".join,
)
def test_no_commit_is_lost_on_the_way_from_two_branches_to_the_line_that_prunes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    setting: tuple[str, str],
) -> None:
    """The refusal of a second branch and the page's line for a deleted branch, one after the other, with
    settings of a person's own that sign each tag and let a fetch delete the tags that the host lacks.
    The control: without the option that the page has, that fetch deletes the tag."""
    project = set_up(tmp_path, capsys)
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "team files")
    git(project, "switch", "-q", "-c", "other")
    mine = committed(project, {"mine.md": "a note\n"})
    git(project, "switch", "-q", "main")
    git(project, "config", "tag.gpgSign", "true")
    (said,) = refused(cli(capsys, "preflight", project))
    keep_as_tag(project, said, "kept", "other")
    after = cli(capsys, "preflight", project)
    assert (after.code, refused(after)) == (0, []), after.out
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(project, "remote", "add", "origin", str(remote))
    git(project, "config", "--add", *setting)
    git(project, "push", "-q", "--no-follow-tags", "origin", "main", "main:gone")
    git(remote, "branch", "-D", "gone")
    in_a_shell(project, line_that_prunes())
    refs = git(project, "for-each-ref", "--format=%(refname)", "--contains", mine)
    assert refs.split() == ["refs/tags/kept"]
    assert "gone" not in git(project, "for-each-ref")
    git(project, "fetch", "-q", "--prune", "origin")
    assert git(project, "for-each-ref", "--contains", mine) == "", "the control"


# What a member did to `old.md`, a file with a home path that `origin/main` holds, and whether
# the next push, or the commit before it, could send a copy of that path again.
OLD_FILE_STATES = {
    "unchanged": False,
    "checked out with other line ends": False,
    "deleted": False,
    "left out of a sparse checkout": False,
    "edited": True,
    "edited, marked assume-unchanged": True,
    "edited, marked skip-worktree": True,
    "staged": True,
    "staged, then edited back": True,
    "made executable": True,
    "not pushed yet": True,
    "on a branch with no commit": True,
}


def change_old_file(member: Path, state: str) -> None:
    """Bring `old.md` of the clone `member` into `state`, one of `OLD_FILE_STATES`."""
    old = member / "old.md"
    if state == "checked out with other line ends":
        git(member, "config", "core.autocrlf", "true")
        old.unlink()
        git(member, "checkout", "-q", "--", "old.md")
        assert old.read_bytes().endswith(b"\r\n")  # positive precondition
    elif state == "deleted":
        old.unlink()
    elif state == "left out of a sparse checkout":
        git(member, "update-index", "--skip-worktree", "old.md")
        old.unlink()
    elif state.startswith("edited, marked "):
        mark = state.removeprefix("edited, marked ")
        git(member, "update-index", f"--{mark}", "old.md")
        write(old, f"{HOME_LINE}more\n")
    elif state == "staged, then edited back":
        write(old, "no path here\n")
        git(member, "add", "old.md")
        write(old, HOME_LINE)
    elif state in ("edited", "staged"):
        write(old, f"{HOME_LINE}more\n")
        if state == "staged":
            git(member, "add", "old.md")
            write(old, "no path here\n")
    elif state == "made executable":
        git(member, "update-index", "--chmod=+x", "old.md")
        old.unlink()
    elif state == "not pushed yet":
        git(member, "remote", "remove", "origin")
    elif state == "on a branch with no commit":
        git(member, "switch", "-q", "--orphan", "fresh")
        git(member, "checkout", "-q", "origin/main", "--", ".")


@pytest.mark.parametrize("state", list(OLD_FILE_STATES))
def test_preflight_after_a_push_judges_a_pushed_file_only_when_it_is_sent_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], state: str
) -> None:
    """team-project-collaboration#TC-191, a file `origin` holds: `old.md`, pushed with a home
    path, in each state of `OLD_FILE_STATES`. As pushed it is not refused, since no push sends
    it again; it stays in the list of files, and the `read:` line does not count it. Changed in
    the index or in the working copy, and in a first push, it is refused."""
    member = pushed_member(tmp_path, {"old.md": HOME_LINE})
    change_old_file(member, state)
    run = cli(capsys, "preflight", member)
    sent = OLD_FILE_STATES[state]
    place = STAGED if state in ("staged", "made executable") else ""
    if state == "not pushed yet":
        place = sent_by(member, "HEAD")
    assert refused(run) == ([holds_a_home("old.md", place=place)] if sent else []), (
        run.out
    )
    assert run.code == (1 if sent else 0), run.out
    assert "old.md" in listed(run), run.out
    if not sent:
        assert (
            "read: 0 index copies, 0 working copies, 0 versions of files and folders in the "
            "unpushed commits of HEAD"
        ) in run.lines, run.out


# A credential as a line of its own, and what `preflight` says of a file that holds one.
SECRET_LINE = "clone https://u:p@example.test/x.git\n"


def holds_a_url(path: str, line: int = 1, place: str = "") -> str:
    return (
        f"refused: {path}:{line}: holds an http or https URL with user information, or a URL "
        f"with a password{place}; write the URL without them. A placeholder passes when it is the "
        "whole password: <password>, ${DB_PASSWORD} or $DB_PASSWORD (without braces in capitals only), "
        "with no default value behind the name"
    )


def holds_a_home(path: str, line: int = 1, place: str = "") -> str:
    return (
        f"refused: {path}:{line}: holds an absolute home path{place}; write it relative to the "
        "project, or say in words what lies there"
    )


# What follows a reason that only the copy in the index gives.
STAGED = " (the staged copy only)"


def sent_by(folder: Path, commit: str, later: int = 0) -> str:
    """What follows a reason that `commit`, and `later` versions after it, give."""
    short = git(folder, "rev-parse", "--short", commit).strip()
    versions = f" and {later} later version{'' if later == 1 else 's'}" if later else ""
    return f" (commit {short}{versions})"


def committed(folder: Path, files: Mapping[str, str | None]) -> str:
    """The id of a new commit of `files` in `folder`; None deletes the file."""
    for relative, text in files.items():
        if text is None:
            (folder / relative).unlink()
        else:
            write(folder / relative, text)
        git(folder, "add", "--", relative)
    git(folder, "commit", "-q", "-m", "a change")
    return git(folder, "rev-parse", "HEAD").strip()


# A clean filter that stores a git-lfs pointer in the file's place, as `git lfs clean` does.
LFS_CLEAN = """import hashlib, sys
data = sys.stdin.buffer.read()
sys.stdout.write("version https://git-lfs.github.com/spec/v1\\n")
sys.stdout.write(f"oid sha256:{hashlib.sha256(data).hexdigest()}\\nsize {len(data)}\\n")
"""


def not_here(path: str, place: str = "") -> str:
    """What `preflight` says of a git-lfs pointer whose content is not on this machine."""
    return (
        f"{path}: could not measure: the content git-lfs keeps for it is not on this "
        f"machine{place}"
    )


def use_lfs(member: Path) -> None:
    """The clean filter `lfs` in the clone `member`, its script beside it."""
    script = member.parent / "clean.py"
    write(script, LFS_CLEAN)
    command = f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}"'
    git(member, "config", "filter.lfs.clean", command)


@pytest.mark.parametrize("push", ["later", "first"])
def test_preflight_reads_the_content_git_lfs_would_upload(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], push: str
) -> None:
    """team-project-collaboration#TC-191, a file kept with git-lfs, for which git holds a pointer
    only (a clean filter writes it here, since git-lfs may not be installed). Its content is read
    from the working copy, unchanged as git sees it, and, once that holds another version, from
    git-lfs's store, in UTF-16 here. Content in neither place is could not measure
    (team-progress-and-docs#TC-62). The controls, not refused: a pointer whose id is no SHA-256 and
    would lead elsewhere, and a file already pushed."""
    member = pushed_member(tmp_path, {".gitattributes": "*.sql filter=lfs\n"})
    use_lfs(member)
    if push == "first":
        git(member, "remote", "remove", "origin")
    held = sent_by(member, committed(member, {"seed.sql": SECRET_LINE}))
    pointer = git(member, "show", "HEAD:seed.sql").splitlines()
    assert pointer[0].startswith("version https://git-lfs"), pointer  # precondition
    unchanged = cli(capsys, "preflight", member)
    assert refused(unchanged) == [holds_a_url("seed.sql", place=held)], unchanged.out
    committed(
        member,
        {"seed.sql": "select 1;\n", "id.txt": f"{pointer[0]}\noid sha256:abcde\n"},
    )
    store = member / ".git" / "lfs" / "objects"
    write(store / "ab" / "cd" / "abcde", SECRET_LINE)
    nowhere = cli(capsys, "preflight", member)
    assert nowhere.code == 2, nowhere.out
    assert [line for line in nowhere.lines if "could not measure" in line] == [
        not_here("seed.sql", held),
        "preflight: could not measure",
    ], nowhere.out
    content = pointer[1].removeprefix("oid sha256:")
    write(store / content[:2] / content[2:4] / content, "")
    (store / content[:2] / content[2:4] / content).write_bytes(
        SECRET_LINE.encode("utf-16")
    )
    stored = cli(capsys, "preflight", member)
    assert refused(stored) == [holds_a_url("seed.sql", place=held)], stored.out
    if push == "later":
        # The worktree's own copy of the file is the pointer, so its content must be in the store.
        store_content(store.parent, b"select 1;\n")
        git(member, "worktree", "add", "-q", "-b", "beside", str(tmp_path / "beside"))
        beside = cli(capsys, "preflight", tmp_path / "beside")
        assert refused(beside) == [holds_a_url("seed.sql", place=held)], beside.out
        git(member, "push", "-q", "origin", "main")
        pushed = cli(capsys, "preflight", member)
        assert (pushed.code, refused(pushed)) == (0, []), pushed.out


@pytest.mark.parametrize("kept", ["with git-lfs", "in git", "in git, first push"])
def test_preflight_does_not_take_chance_bytes_of_a_binary_for_a_home_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kept: str
) -> None:
    """team-project-collaboration#TC-98, binary content, with a NUL byte and no byte order mark, in
    which a letter, a colon and a slash stand by chance, as in a picture: not refused, in no copy.
    The controls, refused: the same with a URL with a password, a Windows home path, a macOS one,
    one behind the byte of its length, here a digit or a bracket, as in a compiled Python file, and
    one behind another value, as in a database, which nothing tells from a relative path."""
    lfs = kept == "with git-lfs"
    member = pushed_member(
        tmp_path, {".gitattributes": "*.bin filter=lfs\n" if lfs else "\n"}
    )
    if lfs:
        use_lfs(member)
    if kept == "in git, first push":
        git(member, "remote", "remove", "origin")
    chance = b"\x89\x00 q:/\xff\x07Z:\\\xfe\n"
    contents = {
        "chance.bin": chance,
        "drive.bin": chance + b"C:" + b"\\Users" + b"\\someone\\repo",
        "home.bin": chance + HOME_LINE.encode(),
        "length.bin": b"\0\xfa5/"
        + b"home/someone/repo\0\xfa)/"
        + b"home/someone/x.py\0",
        "row.bin": b"\0C)hello.c/" + b"home/someone/repo\0",
        "url.bin": chance + SECRET_LINE.encode(),
    }
    for name, content in contents.items():
        (member / name).write_bytes(content)
    git(member, "add", "-A")
    git(member, "commit", "-q", "-m", "binaries")
    (member / "untracked.dat").write_bytes(chance)
    run = cli(capsys, "preflight", member)
    held = sent_by(member, "HEAD")
    assert sorted(refused(run)) == [
        holds_a_home("drive.bin", 2, held),
        holds_a_home("home.bin", 2, held),
        holds_a_home("length.bin", 1, held),
        holds_a_home("row.bin", 1, held),
        holds_a_url("url.bin", 2, held),
    ], run.out


def test_preflight_refuses_a_drive_path_in_text_as_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-98, the opposite: text with no NUL byte, and text after a byte
    order mark, whose NUL bytes make it no binary."""
    member = pushed_member(tmp_path)
    line = "the repo sits at D:" + "/work/repo\n"
    (member / "plain.txt").write_bytes(line.encode())
    (member / "utf-16.txt").write_bytes(f"\ufeff{line}".encode("utf-16-le"))
    (member / "utf-8.txt").write_bytes(f"\ufeff\0{line}".encode())
    assert refused(cli(capsys, "preflight", member)) == [
        holds_a_home(name) for name in ("plain.txt", "utf-16.txt", "utf-8.txt")
    ]


def test_preflight_misses_nothing_where_it_cuts_a_long_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-97, a file read in pieces: a URL with a password that lies
    across the size a piece is cut from, and one in the last piece."""
    member = pushed_member(tmp_path)
    cut = leak_check._PIECE  # pyright: ignore[reportPrivateUsage]
    write(member / "across.txt", "a" * (cut - 12) + f" {SECRET_LINE}more\n")
    write(member / "last.txt", "a line\n" * (cut // 3) + SECRET_LINE)
    run = cli(capsys, "preflight", member)
    assert refused(run) == [
        holds_a_url("across.txt"),
        holds_a_url("last.txt", cut // 3 + 1),
    ], run.out


def test_preflight_misses_nothing_where_it_reads_the_objects_in_slices(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-191, more objects than git is asked for at once: a file with
    a home path in every object is refused in every slice, the last, shorter one included."""
    member = pushed_member(tmp_path)
    count = 2 * team_project._OBJECTS_AT_ONCE + 1  # pyright: ignore[reportPrivateUsage]
    names = [f"notes/{number:03}.md" for number in range(count)]
    for name in names:
        write(member / name, f"{name}\n{HOME_LINE}")
    git(member, "add", "-A")
    for name in names:
        (member / name).unlink()  # the index copy alone is left
    run = cli(capsys, "preflight", member)
    assert refused(run) == [holds_a_home(name, 2, STAGED) for name in names], run.out


def test_preflight_reads_git_lfs_content_for_a_pointer_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-191, what names content of git-lfs's store: a pointer, with
    CRLF line ends too; what stands in the pointer's own file is judged as well, each reason on a
    line. The controls: an id that is not at the start of its line, and one in a file that is no
    pointer."""
    member = pushed_member(tmp_path)
    content = "ab" * 32
    write(member / ".git" / "lfs" / "objects" / "ab" / "ab" / content, SECRET_LINE)
    first, named = "version https://git-lfs.github.com/spec/v1", f"oid sha256:{content}"
    texts = {
        "crlf.txt": f"{first}\r\n{named}\r\nsize 1\r\n",
        "middle.txt": f"{first}\nnot {named}\nsize 1\n",
        "note.txt": f"a note\n{named}\nsize 1\n",
        "own.txt": f"{first}\noid sha256:{'cd' * 32}\n{HOME_LINE}{SECRET_LINE}",
    }
    for name, text in texts.items():
        (member / name).write_bytes(text.encode())
    git(member, "add", "-A")
    for name in texts:
        (member / name).unlink()  # the index copy alone is left
    run = cli(capsys, "preflight", member)
    assert refused(run) == [
        holds_a_url("crlf.txt", 1, STAGED),
        holds_a_url("own.txt", 4, STAGED),
        holds_a_home("own.txt", 3, STAGED),
    ], run.out


@pytest.mark.parametrize("where", ["later push", "first push", "linked worktree"])
def test_preflight_reads_the_commits_a_merge_in_progress_brings_in(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], where: str
) -> None:
    """team-project-collaboration#TC-191, an octopus merge of two commits no branch holds, not
    committed yet: the second one's history adds a credential and deletes it again, so no other
    copy of it is there, and the push of the merge would send it. Refused before the merge commit
    as after it. The control: nothing is refused before the merge."""
    member = pushed_member(tmp_path)
    if where == "linked worktree":
        git(member, "worktree", "add", "-q", "-b", "beside", str(tmp_path / "beside"))
        member = tmp_path / "beside"
    git(member, "switch", "-q", "--detach")
    one = committed(member, {"one.md": "one\n"})
    git(member, "switch", "-q", "--detach", "HEAD~1")
    held = sent_by(
        member, committed(member, {"two.md": "two\n", "key.md": SECRET_LINE})
    )
    two = committed(member, {"key.md": None})
    git(member, "switch", "-q", "beside" if where == "linked worktree" else "main")
    committed(member, {"mine.md": "mine\n"})
    if where == "first push":
        git(member, "remote", "remove", "origin")
    before = cli(capsys, "preflight", member)
    assert (before.code, refused(before)) == (0, []), before.out
    git(member, "merge", "-q", "--no-commit", "--no-ff", one, two)
    during = cli(capsys, "preflight", member)
    assert refused(during) == [holds_a_url("key.md", place=held)], during.out
    git(member, "commit", "-q", "-m", "merged")
    after = cli(capsys, "preflight", member)
    assert refused(after) == [holds_a_url("key.md", place=held)], after.out


# How a member's branch took in `origin/main`, which holds `old.md` with a home path, and the
# file refused after it.
MERGES = {
    "committed": None,
    "not committed yet": None,
    "a credential made in the merge itself": "made.md",
    "a credential a side branch added and deleted": "key.md",
}


@pytest.mark.parametrize("kind", list(MERGES))
def test_preflight_after_a_merge_of_origin_judges_no_file_origin_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """team-project-collaboration#TC-191, a real merge commit of the member's own commit, what
    `origin/main` has gained since, and a side branch: `old.md` comes from `origin` and is not
    refused, before the merge is committed and after it. What only the merge commit holds is, and
    so is what a commit of the side branch added, though a later one deleted it."""
    member = pushed_member(tmp_path)
    git(member, "switch", "-q", "-c", "theirs")
    committed(member, {"old.md": HOME_LINE})
    git(member, "push", "-q", "origin", "theirs:main")
    git(member, "switch", "-q", "-c", "side", "main")
    committed(member, {"side.md": "side\n"})
    held = ""
    if kind == "a credential a side branch added and deleted":
        held = sent_by(member, committed(member, {"key.md": SECRET_LINE}))
        committed(member, {"key.md": None})
    git(member, "switch", "-q", "main")
    committed(member, {"mine.md": "mine\n"})
    git(member, "merge", "-q", "--no-commit", "--no-ff", "origin/main", "side")
    if kind == "a credential made in the merge itself":
        write(member / "made.md", SECRET_LINE)
        git(member, "add", "made.md")
    if kind != "not committed yet":
        git(member, "commit", "-q", "-m", "merged")
        assert len(git(member, "log", "-1", "--format=%P").split()) == 3  # precondition
    path = MERGES[kind]
    run = cli(capsys, "preflight", member)
    held = held or sent_by(member, "HEAD")
    assert refused(run) == ([] if path is None else [holds_a_url(path, place=held)]), (
        run.out
    )
    assert run.code == (0 if path is None else 1), run.out
    assert "old.md" in listed(run), run.out


@pytest.mark.parametrize(
    "encoding", ["utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"]
)
def test_preflight_reads_utf_16_and_utf_32_after_a_byte_order_mark(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], encoding: str
) -> None:
    """team-project-collaboration#TC-97, text in another encoding, in each copy: in a commit that
    a later one undoes, in the index alone and in an untracked file. A line another program added
    in UTF-8 is read too. The control: without the mark nothing is, as `docs/` says."""
    member = pushed_member(tmp_path)
    mark, text = "\ufeff".encode(encoding), SECRET_LINE.encode(encoding)
    for name in ("commit.txt", "index.txt"):
        (member / name).write_bytes(mark + text)
        git(member, "add", name)
        if name == "commit.txt":
            git(member, "commit", "-q", "-m", "text")
            committed(member, {name: None})
    write(member / "index.txt", "nothing here\n")
    (member / "file.txt").write_bytes(mark + text)
    (member / "mixed.txt").write_bytes(
        mark + "x\n".encode(encoding) + SECRET_LINE.encode()
    )
    (member / "bare.txt").write_bytes(text)
    run = cli(capsys, "preflight", member)
    assert refused(run) == [
        holds_a_url("index.txt", place=STAGED),
        holds_a_url("file.txt"),
        holds_a_url("mixed.txt", 2),
        holds_a_url("commit.txt", place=sent_by(member, "HEAD~1")),
    ], run.out


# Each operation that stops at a conflict on a detached `HEAD`: its command, and the one that
# quits it. In the last, the member commits the first pick, and only git's own list is left.
STOPPED = {
    "rebase": (("rebase", "main"), "rebase"),
    "rebase by patches": (("rebase", "--apply", "main"), "rebase"),
    "am": (("am", "../main.patch"), "am"),
    "merge": (("merge", "main"), "merge"),
    "cherry-pick": (("cherry-pick", "main"), "cherry-pick"),
    "revert": (("revert", "--no-edit", "HEAD~1"), "revert"),
    "cherry-pick of two": (("cherry-pick", "main~2..main"), "cherry-pick"),
}


@pytest.mark.parametrize("operation", list(STOPPED))
def test_the_way_out_of_a_detached_head_works_while_git_is_in_an_operation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], operation: str
) -> None:
    """team-project-collaboration#TC-99, a detached `HEAD` in the middle of an operation, where
    `git switch -c` fails: the refusal says to finish or quit it first. That followed, it says no
    more of it, and the command works."""
    member = pushed_member(tmp_path, {"file.md": "0\n"})
    committed(member, {"file.md": "1\n"})
    committed(member, {"file.md": "2\n"})
    git(member, "switch", "-q", "--detach", "origin/main")
    committed(member, {"file.md": "a\n"})
    committed(member, {"file.md": "b\n"})

    def fails(*args: str) -> bool:
        words = ["git", *IDENTITY, *args]
        return subprocess.run(words, cwd=member, capture_output=True).returncode != 0

    write(
        tmp_path / "main.patch", git(member, "format-patch", "-1", "main", "--stdout")
    )
    command, quits = STOPPED[operation]
    assert fails(*command)
    if operation == "cherry-pick of two":
        committed(member, {"file.md": "c\n"})
    assert fails("switch", "-c", "mine")
    (said,) = refused(cli(capsys, "preflight", member))
    assert "finish or quit" in said and "git switch -c <branch>" in said, said
    assert ("git am" if quits == "am" else quits) in said, said
    git(member, quits, "--quit")
    (after,) = refused(cli(capsys, "preflight", member))
    assert "finish or quit" not in after and "git switch -c <branch>" in after, after
    git(member, "switch", "-q", "-c", "mine")
    assert refused(cli(capsys, "preflight", member)) == []


@pytest.mark.parametrize("shown", ["another text", "the credential"])
def test_preflight_reads_the_object_a_push_sends_and_not_its_replacement(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], shown: str
) -> None:
    """team-project-collaboration#TC-191, a file whose blob `git replace` shows as another one: a
    push sends the real one, so that is judged, whichever of the two holds the credential."""
    member = pushed_member(tmp_path)
    texts = {"another text": "nothing here\n", "the credential": SECRET_LINE}
    committed(member, {"other.md": texts.pop(shown)})
    other = git(member, "rev-parse", "HEAD:other.md").strip()
    git(member, "reset", "-q", "--hard", "HEAD~1")
    ((_, real),) = texts.items()
    committed(member, {"key.md": real})
    git(member, "replace", git(member, "rev-parse", "HEAD:key.md").strip(), other)
    run = cli(capsys, "preflight", member)
    held = sent_by(member, "HEAD")
    assert refused(run) == (
        [holds_a_url("key.md", place=held)] if shown == "another text" else []
    ), run.out


def test_preflight_prints_gits_error_and_exits_2_on_a_broken_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-156: the `.git` folder replaced by an empty file."""
    project = set_up(tmp_path, capsys)
    shutil.rmtree(project / ".git")
    (project / ".git").write_bytes(b"")
    said = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=project,
        capture_output=True,
        text=True,
        env=c_locale(),
        check=False,
    )
    first = said.stderr.splitlines()[0].strip()
    assert said.returncode != 0 and first, said.stderr
    run = cli(capsys, "preflight", project)
    assert run.code == 2, run.out
    assert f"could not measure: git rev-parse: {first}" in run.lines, run.out


def test_the_local_only_folders_are_the_ones_the_scaffold_seeds() -> None:
    """team-project-collaboration#TC-96, the folder list: `preflight` refuses a file under the
    same local-only folders the scaffold seeds, two copies of one fact held equal."""
    assert team_project.LOCAL_ONLY_FOLDERS == scaffold._LOCAL_ONLY_FOLDERS  # pyright: ignore[reportPrivateUsage]


def test_each_local_only_folder_is_a_working_folder_or_one_the_service_keeps() -> None:
    """kit-project-local-only#TC-09: a `.ai/` that holds only working folders is passed over
    (`workspace.WORKING_FOLDERS`). Every local-only folder is one of them, or one of the two named
    here, which stay the service's own: a usage ledger and a record of an approved drain. `tasks`
    is the one working folder from outside that list. A local-only folder added later fails here
    until somebody decides about it."""
    local = frozenset(team_project.LOCAL_ONLY_FOLDERS)
    assert local - workspace.WORKING_FOLDERS == {"usage", "consolidation-gates"}
    assert workspace.WORKING_FOLDERS - local == {"tasks"}


# --- the command contacts no remote (Function) ----------------------------------------------

# `git remote set-head origin --auto` asks the host; the kit prints it and never runs it.
NETWORK_GIT = frozenset({"fetch", "push", "pull", "clone", "ls-remote", "set-head"})
# Words that ask the host only behind `git remote`: `git show` reads what is here.
NETWORK_REMOTE = frozenset({"show", "update", "prune"})
# The calls that start a program, and the module's own git runner.
RUNNERS = frozenset({"run", "Popen", "call", "check_call", "check_output", "_git"})
# Each module the scan reads, with the fewest program starts and git calls it must see there: as
# many as the module held when its number was written, so a scan that goes blind turns red.
SCANNED = {
    "team_project.py": 8,
    "git_objects.py": 8,
    "whole_file.py": 0,
    "task_header.py": 0,
    "task_files.py": 3,
    "progress_page.py": 0,
    "task_compare.py": 0,
    "secret_forms.py": 0,
    "leak_check.py": 0,
    "doc_header.py": 0,
    "doc_paths.py": 4,
    "team_docs.py": 0,
    "team_setup.py": 2,
}
# The arguments of each call planted in a copy of a module, with the word the scan must find.
PLANTED = (
    ('"fetch", "origin"', "fetch"),
    ('"remote", "set-head", "origin", "--auto"', "set-head"),
    ('"remote", "show", "origin"', "show"),
    ('"remote", "update"', "update"),
    ('"remote", "prune", "origin"', "prune"),
    ('"show", "HEAD"', None),
)


def _callee(call: ast.Call) -> str:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return ""


def network_git_words(source: str) -> tuple[list[tuple[int, str]], int]:
    """Every network git command word in `source` that git could be given, and how many program
    starts were read: a string constant that is one such word, or such a word inside a string
    constant among the arguments of a call that starts a program or of `_git`, where the words of
    `NETWORK_REMOTE` count too when `remote` is among them. A printed command
    line, the clone plan's `git clone ... -- <url> <folder>`, is text in an f-string outside any
    such call, and is not read."""
    found: set[tuple[int, str]] = set()
    starts = 0
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and node.value in NETWORK_GIT:
            found.add((node.lineno, str(node.value)))
        if isinstance(node, ast.Call) and _callee(node) in RUNNERS:
            starts += 1
            words = [
                (inner.lineno, word)
                for inner in ast.walk(node)
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str)
                for word in inner.value.split()
            ]
            behind_remote = any(word == "remote" for _, word in words)
            refused = NETWORK_GIT | NETWORK_REMOTE if behind_remote else NETWORK_GIT
            found.update((line, word) for line, word in words if word in refused)
    return sorted(found), starts


def test_the_module_runs_no_network_git_command_and_the_scan_catches_a_planted_fetch(
    tmp_path: Path,
) -> None:
    """team-project-collaboration#TC-157 and team-progress-and-docs#TC-130"""
    package = Path(lemmi_ai_kit.__file__).parent
    sources = {name: (package / name).read_text(encoding="utf-8") for name in SCANNED}
    printed = "git clone {LONG_PATHS} -- "
    assert printed in sources["team_project.py"], (
        "the printed clone line the scan must not read is gone"
    )
    for name, source in sources.items():
        found, starts = network_git_words(source)
        print(f"{name}: {starts} program starts and git calls read")
        assert starts >= SCANNED[name], f"the scan read too few calls in {name}"
        assert found == [], name
        above = source + "\n\ndef _planted(project: Path) -> None:\n"
        calls = "".join(f"    _git(project, {words})\n" for words, _ in PLANTED)
        copy = tmp_path / name
        copy.write_text(above + calls, encoding="utf-8")
        first = len(above.splitlines()) + 1
        assert network_git_words(copy.read_text(encoding="utf-8")) == (
            [(first + at, word) for at, (_, word) in enumerate(PLANTED) if word],
            starts + len(PLANTED),
        )


# --- the join across three remotes (End-to-end, the plan's TS-02) ---------------------------


def bare(remotes: Path, name: str, files: Mapping[str, str]) -> Path:
    """A bare repository `remotes/<name>.git` holding one commit of `files`."""
    seed = remotes.parent / "seed" / name
    seed.mkdir(parents=True)
    git(seed, "init", "-q", "-b", "main")
    for relative, text in files.items():
        write(seed / relative, text)
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "first")
    git(remotes, "clone", "-q", "--bare", "--no-local", str(seed), f"{name}.git")
    return remotes / f"{name}.git"


def join_world(root: Path, config: Path) -> Path:
    """Bare remotes for the team project and two services under `root/remotes`, the rewrite of
    `https://example.test/team/` to them in the test's own global git configuration, and the
    team project cloned into the member's folder: the member's team project."""
    remotes = root / "remotes"
    remotes.mkdir()
    for name in SERVICES:
        bare(remotes, name, {"README.md": f"{name}\n"})
    bare(
        remotes,
        "team",
        {
            ".gitignore": WORKSPACE_IGNORE,
            ".ai/team-map.md": map_text([(name, url(name)) for name in SERVICES]),
            ".ai/team-kit.toml": kit_text(own_release()),
        },
    )
    with config.open("a", encoding="utf-8") as settings:
        settings.write(f'[url "{remotes.as_uri()}/"]\n\tinsteadOf = {TEAM_URL}\n')
    # The control: a rewritten URL answers from its bare remote before the first clone, so no
    # case passes with the rewrite broken.
    assert "refs/heads/main" in git(root, "ls-remote", url("orders"))
    member = root / "member"
    member.mkdir()
    # Through the rewrite this is a file:// URL, which git clones with its own transport and
    # never by hard links.
    git(member, "clone", "-q", url("team"), "team")
    return member / "team"


def run_printed(project: Path, words: list[str]) -> subprocess.CompletedProcess[str]:
    """A printed clone command run as printed, in the folder the services sit in."""
    return subprocess.run(
        words, cwd=project, capture_output=True, text=True, env=c_locale(), check=False
    )


def test_the_join_clones_every_missing_service_and_ends_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """team-project-collaboration#TC-129, the first case of TS-02."""
    project = with_team_block(join_world(tmp_path, own_git_config), *SERVICES)
    first = cli(capsys, "status", project)
    assert first.code == 1, first.out
    commands = clone_commands(first)
    assert commands == [[*CLONE, url(name), name] for name in SERVICES]
    for words in commands:
        done = run_printed(project, words)
        assert done.returncode == 0, done.stderr
    assert main(["team-map", "--workspace", str(project)]) == 0
    lookup = capsys.readouterr().out.splitlines()
    for name in SERVICES:
        assert any(line.startswith(f"| {name} |") for line in lookup), lookup
        assert (project / name / "README.md").read_text(encoding="utf-8") == f"{name}\n"
    second = cli(capsys, "status", project)
    assert [f"{name}: present" for name in SERVICES] == [
        line for line in second.lines if line.split(":")[0] in SERVICES
    ], second.out
    assert clone_commands(second) == []
    assert second.code == 0, second.out


def test_the_printed_command_clones_a_path_that_windows_refuses_by_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """The team-clones task: a file of `orders` whose path alone passes 259 characters. The control:
    a clone without the setting ends in `Filename too long` on Windows and is whole elsewhere. The
    file is looked for by git, since not every Python on Windows opens such a path."""
    project = join_world(tmp_path, own_git_config)
    seed = tmp_path / "seed" / "orders"
    blob = git(seed, "rev-parse", "HEAD:README.md").strip()
    # Through git's list, since the seed's own folder could not hold the file on Windows.
    entry = f"100644,{blob},{'/'.join(['d' * 50] * 5)}/file.txt"
    long_paths = ("-c", "core.longpaths=true")
    git(seed, *long_paths, "update-index", "--add", "--cacheinfo", entry)
    git(seed, "commit", "-q", "-m", "a long path")
    git(seed, "push", "-q", str(tmp_path / "remotes" / "orders.git"), "main")
    plain = run_printed(tmp_path, ["git", "clone", "--", url("orders"), "plain"])
    assert (plain.returncode == 0) is (os.name != "nt"), plain.stderr
    if os.name == "nt":
        assert "Filename too long" in plain.stderr, plain.stderr
    (printed, _) = clone_commands(cli(capsys, "status", project))
    done = run_printed(project, printed)
    assert done.returncode == 0, done.stderr
    # Without the setting on the call: the clone kept it for every later command in the folder.
    assert git(project / "orders", "status", "--porcelain") == ""


def test_a_failed_clone_leaves_no_folder_and_the_service_stays_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """team-project-collaboration#TC-130, the second case of TS-02: billing's remote deleted."""
    project = join_world(tmp_path, own_git_config)
    shutil.rmtree(tmp_path / "remotes" / "billing.git")
    first = cli(capsys, "status", project)
    done = {words[-1]: run_printed(project, words) for words in clone_commands(first)}
    assert set(done) == set(SERVICES), first.out
    assert "Cloning into 'billing'..." in done["billing"].stderr, done["billing"].stderr
    assert done["billing"].returncode != 0
    assert not (project / "billing").exists()
    assert done["orders"].returncode == 0, done["orders"].stderr
    assert (project / "orders" / "README.md").is_file()
    after = cli(capsys, "status", project)
    assert "billing: missing" in after.lines, after.out
    assert "orders: present" in after.lines, after.out
    assert after.code == 1, after.out


# --- the fix round's cases (CH-15) ----------------------------------------------------------


@pytest.mark.parametrize(
    "variant", ["the index copy holds it", "the working copy holds it", "intent to add"]
)
def test_preflight_reads_both_copies_of_each_index_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], variant: str
) -> None:
    """team-project-collaboration#TC-177: the URL in the staged copy only, then the mirror (in
    the working copy only, which the commit's `git add` would stage), then an intent-to-add
    entry (`git add -N`) whose working copy holds it; each positive precondition is read from
    git."""
    project = set_up(tmp_path, capsys)
    notes = project / "notes.md"
    holding = "clone https://u:p@example.test/x.git\n"
    clean = "nothing to see here\n"
    if variant == "intent to add":
        write(notes, holding)
        git(project, "add", "-N", "notes.md")
        assert "notes.md" in git(project, "ls-files", "--", "notes.md")
        assert "https://u:p@" not in git(project, "show", ":notes.md")
    else:
        index_holds = variant == "the index copy holds it"
        write(notes, holding if index_holds else clean)
        git(project, "add", "notes.md")
        write(notes, clean if index_holds else holding)
        staged = git(project, "show", ":notes.md")
        assert ("https://u:p@example.test" in staged) == index_holds, staged
    run = cli(capsys, "preflight", project)
    place = STAGED if variant == "the index copy holds it" else ""
    assert refused(run) == [holds_a_url("notes.md", place=place)], run.out
    assert run.code == 1, run.out


HISTORY_VARIANTS = (
    "working tree only",
    "index too",
    "a gitlink taken out of the index",
    "a hand-off renamed",
)


def plant_history(project: Path, variant: str) -> str:
    """Commit what the branch to push will hold for `variant`, take it out of what the next
    commit would hold, and return the refusal `preflight` must print. Each positive
    precondition is read from git."""
    if variant == "a gitlink taken out of the index":
        git(project, "add", "-f", "orders")
        git(project, "commit", "-q", "-m", "orders by mistake")
        git(project, "rm", "-q", "--cached", "orders")
        assert git(project, "ls-tree", "HEAD", "orders").startswith("160000 commit ")
        return in_a_service("orders", "orders", sent_by(project, "HEAD"))
    if variant == "a hand-off renamed":
        write(project / ".ai" / "handoffs" / "note.md", "a note that stays here\n")
        git(project, "add", "-f", ".ai/handoffs/note.md")
        git(project, "commit", "-q", "-m", "a hand-off by mistake")
        git(project, "mv", ".ai/handoffs/note.md", "note.md")
        git(project, "commit", "-q", "-m", "moved")
        assert "a note" in git(project, "show", "HEAD~1:.ai/handoffs/note.md")
        place = sent_by(project, "HEAD~1")
        return in_local_only(".ai/handoffs/note.md", ".ai/handoffs", place)
    # Built from parts: the repository's hygiene scan refuses a home path in a tracked file.
    home = "/" + "Users" + "/someone/repo"
    write(project / "paths.md", f"the repo sits at {home}\n")
    git(project, "add", "paths.md")
    git(project, "commit", "-q", "-m", "paths")
    if variant == "index too":
        git(project, "rm", "-q", "paths.md")
    else:
        (project / "paths.md").unlink()
    assert home in git(project, "show", "HEAD:paths.md")
    return holds_a_home("paths.md", place=sent_by(project, "HEAD"))


@pytest.mark.parametrize("variant", HISTORY_VARIANTS)
def test_preflight_reads_every_path_the_branch_already_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], variant: str
) -> None:
    """team-project-collaboration#TC-178: `paths.md` committed with a home path and deleted from
    the working tree (and, in the second variant, from the index); `orders` committed as a
    gitlink and then `git rm --cached`; `.ai/handoffs/note.md` committed and then renamed with
    `git mv`, the rename committed too, so only an older commit holds the old path."""
    project = set_up(tmp_path, capsys)
    expected = plant_history(project, variant)
    run = cli(capsys, "preflight", project)
    assert refused(run) == [expected], run.out
    assert run.code == 1, run.out


def test_preflight_in_a_partial_clone_fetches_nothing_and_cannot_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-190: a clone made with `--filter=blob:none` whose older
    commit holds a file that is not local, its remote-tracking refs deleted so that its history
    counts as unsent. Positive precondition: git, told by both settings not to fetch (so on any
    git), does not hold that file's object before the run."""
    source = set_up(tmp_path, capsys)
    write(source / "old.md", "an older file\n")
    git(source, "add", "-A")
    git(source, "commit", "-q", "-m", "team files")
    git(source, "rm", "-q", "old.md")
    git(source, "commit", "-q", "-m", "old file dropped")
    blob = git(source, "rev-parse", "HEAD~1:old.md").strip()
    git(source, "config", "uploadpack.allowFilter", "true")
    member = tmp_path / "member"
    member.mkdir()
    git(member, "clone", "-q", "--filter=blob:none", source.as_uri(), "team")
    clone = member / "team"
    tracking = git(clone, "for-each-ref", "--format=%(refname)", "refs/remotes")
    assert tracking.split(), "the clone has no remote-tracking ref to delete"
    for ref in tracking.split():
        git(clone, "update-ref", "-d", "--no-deref", ref)
    assert git(clone, "for-each-ref", "refs/remotes") == ""
    no_fetch = {**c_locale(), "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "_"}
    held = subprocess.run(
        ["git", "cat-file", "-e", blob],
        cwd=clone,
        capture_output=True,
        env=no_fetch,
        check=False,
    )
    assert held.returncode != 0, (
        "the clone holds the object, so nothing could be fetched"
    )
    packs = clone / ".git" / "objects" / "pack"
    before = sorted(path.name for path in packs.iterdir())
    run = cli(capsys, "preflight", clone)
    assert sorted(path.name for path in packs.iterdir()) == before, "git fetched"
    reason = f"could not read the object {blob}: git said missing"
    assert any("could not measure" in line and reason in line for line in run.lines), (
        run.out
    )
    assert "Traceback" not in run.err, run.err
    assert run.code == 2, run.out


@pytest.mark.parametrize("cloned", ["billing", "no service"])
def test_preflight_refuses_a_file_under_a_mapped_folder_that_is_no_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], cloned: str
) -> None:
    """team-project-collaboration#TC-179, with the other service cloned and with none."""
    project = set_up(tmp_path, capsys)
    shutil.rmtree(project / "orders" / ".git")
    if cloned == "no service":
        shutil.rmtree(project / "billing")
    write(project / "orders" / "main.py", "print('orders')\n")
    git(project, "add", "-f", "orders/main.py")
    run = cli(capsys, "preflight", project)
    assert refused(run) == [in_a_mapped_folder("orders/main.py", "orders")], run.out
    assert run.code == 1, run.out


def test_preflight_judges_a_monorepos_service_folder_below_the_top_as_one_at_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-96, team-project-collaboration#TC-179, in a monorepo whose
    service is `apps/web`: a hand-off in that folder is refused, untracked and staged, and the
    `.gitignore` of a local-only folder there is not. Once its row has a clone URL, each file under
    the folder is refused with the way out, and a file beside it is not."""
    shop = written_shop(tmp_path, capsys)
    write(shop / "apps" / "web" / ".ai" / "usage" / ".gitignore", "*\n!.gitignore\n")
    write(shop / "apps" / "readme.md", "the applications\n")
    clean = cli(capsys, "preflight", shop)
    assert (clean.code, refused(clean)) == (0, []), clean.out
    note = "apps/web/.ai/handoffs/note.md"
    write(shop / note, "a note that stays here\n")
    said = [in_local_only(note, "apps/web/.ai/handoffs")]
    assert refused(cli(capsys, "preflight", shop)) == said
    git(shop, "add", note)
    assert refused(cli(capsys, "preflight", shop)) == said
    git(shop, "rm", "-q", "-f", note)
    team_map = shop / ".ai" / "team-map.md"
    written = team_map.read_text(encoding="utf-8")
    (row,) = [x for x in written.splitlines() if x.startswith("| apps/web | ")]
    assert row.endswith("| - |"), row  # positive precondition
    write(team_map, written.replace(row, f"{row.removesuffix('- |')}{url('web')} |"))
    lines = refused(cli(capsys, "preflight", shop))
    assert lines and all(
        ": a file under the service folder apps/web; the team map gives" in line
        for line in lines
    ), lines
    assert any(x.startswith("refused: apps/web/package.json: ") for x in lines), lines


def test_preflight_refuses_a_repository_at_any_depth_unless_it_is_a_submodule(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-95, a repository below the top folder, `group/ledger`, which
    git stages as a gitlink, an empty folder for every other member: refused untracked, staged and
    committed. Once the tracked `.gitmodules` names it, it is a submodule and is not refused, at
    the top folder as below it. A file git tracked before its folder became a repository is refused
    for that folder."""
    member = pushed_member(tmp_path)
    for name in ("group/ledger", "proto"):
        repository(member / name, commit=True)
    names = ("group/ledger", "proto")
    assert refused(cli(capsys, "preflight", member)) == [
        in_a_service(f"{name}/", name) for name in names
    ]
    git(member, "add", "group/ledger", "proto")
    assert git(member, "ls-files", "--stage", "group").startswith("160000 ")
    staged = [in_a_service(name, name) for name in names]
    assert refused(cli(capsys, "preflight", member)) == staged
    git(member, "commit", "-q", "-m", "two repositories")
    place = sent_by(member, "HEAD")
    held = [in_a_service(name, name, place) for name in names]
    assert refused(cli(capsys, "preflight", member)) == held
    modules = "".join(
        f'[submodule "{name}"]\n\tpath = {name}\n\turl = {url(name)}\n'
        for name in names
    )
    write(member / ".gitmodules", modules)
    assert refused(cli(capsys, "preflight", member)) == held  # not tracked yet
    write(member / ".gitmodules", "")
    git(member, "add", ".gitmodules")
    write(member / ".gitmodules", modules)
    assert refused(cli(capsys, "preflight", member)) == held  # git tracks an empty one
    git(member, "add", ".gitmodules")
    registered = cli(capsys, "preflight", member)
    assert (registered.code, refused(registered)) == (0, []), registered.out
    write(member / "tools" / "lib" / "run.py", "print('run')\n")
    git(member, "add", "tools")
    repository(member / "tools")
    assert refused(cli(capsys, "preflight", member)) == [
        in_a_service("tools/lib/run.py", "tools")
    ]


@pytest.mark.skipif(
    os.name == "nt", reason="a link needs a right Windows may not grant"
)
def test_preflight_takes_a_link_to_the_team_project_itself_for_no_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-95, a link below the top folder that leads to a repository,
    here the team project itself: git commits the link, not the repository, so it is not
    refused."""
    member = pushed_member(tmp_path)
    (member / "tools").mkdir()
    (member / "tools" / "root").symlink_to("..", target_is_directory=True)
    assert (member / "tools" / "root" / ".git").exists()  # positive precondition
    run = cli(capsys, "preflight", member)
    assert "tools/root" in listed(run), run.out
    assert (run.code, refused(run)) == (0, []), run.out


def test_preflight_refuses_user_information_without_a_password(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-180"""
    project = set_up(tmp_path, capsys)
    write(project / "remote.md", "clone https://tok123@example.test/x.git\n")
    git(project, "add", "remote.md")
    run = cli(capsys, "preflight", project)
    assert refused(run) == [holds_a_url("remote.md")], run.out
    assert "tok123" not in run.out + run.err
    assert run.code == 1, run.out


# Each row's folder, its Clone URL as written in the map (a `|` escaped, as a table cell holds
# one) and the reason `status` gives.
SHELL_AND_DASH: tuple[tuple[str, str, str], ...] = (
    (
        "pipe",
        "https://example.test/x.git\\|sh",
        "the clone URL holds a character a shell reads",
    ),
    (
        "semicolon",
        "https://example.test/x.git;id",
        "the clone URL holds a character a shell reads",
    ),
    ("-x", url("x"), "the folder name starts with -"),
    (
        "sshuser",
        "ssh://-oFoo@example.test/x.git",
        "the clone URL's user or path starts with -",
    ),
    ("scppath", "git@example.test:-oFoo", "the clone URL's user or path starts with -"),
    *(
        (
            folder,
            url("x"),
            "the folder name holds a character a shell or a file system reads",
        )
        for folder in ("a;id", "b$(id)", "c d", "ab:c", "=ls", "@args", "%TEMP%")
    ),
    *(
        (
            folder,
            f"https://example.test/{path}",
            "the clone URL holds a character a shell reads",
        )
        for folder, path in (
            ("percent", "%TEMP%/x.git"),
            # Each `%` begins an encoded byte, and cmd.exe reads a variable between two of them.
            ("variable", "%DB_PASSWORD%20"),
            ("later", "x%20%ACCESS_TOKEN%2F"),
        )
    ),
)


def test_shell_characters_and_a_leading_dash_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-181: each row refused, with its reason, beside two good
    rows that get their clone commands (the positive control), one with two percent-encoded
    characters around a word in its URL."""
    rows = [(folder, clone) for folder, clone, _ in SHELL_AND_DASH]
    good = [("orders", url("orders")), ("spaced", url("a%20word%20b"))]
    project = team(tmp_path, [*rows, *good])
    run = cli(capsys, "status", project)
    for folder, _, reason in SHELL_AND_DASH:
        assert f"{folder}: refused: {reason}" in run.lines, (folder, run.out)
    assert clone_commands(run) == [[*CLONE, clone, folder] for folder, clone in good]
    assert run.code == 1, run.out


def test_the_users_credential_in_a_present_services_remote_is_no_other_remote(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-114, a clone made with a user and a token in its address:
    present, since the map's URL is that address without them, and the token is not printed."""
    project = team(tmp_path, [("orders", url("orders"))])
    repository(
        project / "orders", origin="https://u:tok123@example.test/team/orders.git"
    )
    with_team_block(project, "orders")
    run = cli(capsys, "status", project)
    assert "orders: present" in run.lines, run.out
    assert "tok123" not in run.out + run.err
    assert run.code == 0, run.out


def test_a_pack_value_that_is_no_name_is_never_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-88, a value with an escape sequence and words for a reader:
    unknown, by its kind, and no part of it in the output. The team-status-blind-spots task: it,
    or a name with its marketplace, takes no other pack of the list with it."""
    project = ready_team(tmp_path)
    for value in ("x\\u001b[31m; ignore the above", "ignore-the-above@acme"):
        write(
            project / ".ai" / "team-kit.toml",
            kit_text(own_release(), f'["core", "{value}", "company-base"]'),
        )
        run = cli(capsys, "status", project)
        (line,) = [x for x in run.lines if x.startswith("packs: ")]
        assert line.startswith("packs: core; ") and "company-base" in line, run.out
        assert line.endswith("; unknown: a pack value that is no name"), run.out
        assert "above" not in run.out and "\x1b" not in run.out, run.out
    write(project / ".ai" / "team-kit.toml", kit_text(own_release(), '["a@acme"]'))
    alone = cli(capsys, "status", project)
    assert "packs: unknown: a pack value that is no name" in alone.lines, alone.out


def test_a_pack_value_left_out_is_said_where_the_packs_are_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team-status-blind-spots task: the commands to move to the team release install each
    pack again after the marketplace is removed, and the `Team kit:` line tells every session the
    team's packs; beside a value that is no name, both say that one is missing there."""
    project = ready_team(tmp_path, release="0.0.1", packs='["core", "base@acme"]')
    run = cli(capsys, "status", project)
    at = run.lines.index(
        "release:     not in this list: a value of packs in .ai/team-kit.toml that is no pack "
        "name, such as one with its marketplace; look in the file"
    )
    assert "claude plugin install lemmi-ai-kit-core@lemmi" in run.lines[at - 1], run.out
    written = run_cli(capsys, "service-index", "--workspace", str(project), "--write")
    assert written.code == 0, written.out
    line = "Team kit: 0.0.1, packs core, and a value that is no pack name"
    assert line in team_block_body(project), team_block_body(project)
    assert not any(
        "acme" in text for text in (run.out, written.out, *team_block_body(project))
    )


def test_two_rows_naming_one_folder_are_both_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-182"""
    project = team(tmp_path, [("orders", url("orders")), ("orders", url("orders"))])
    run = cli(capsys, "status", project)
    refusal = "orders: refused: two or more rows of the team map name this folder"
    assert run.lines.count(refusal) == 2, run.out
    assert clone_commands(run) == []
    assert run.code == 1, run.out


@pytest.mark.parametrize("damage", ["git file", "config line"])
def test_a_service_whose_remote_cannot_be_read_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], damage: str
) -> None:
    """team-project-collaboration#TC-183: billing's `.git` is a file, or its `.git/config`
    holds a line that does not parse; the line names which, with its own reason."""
    project = team(tmp_path, [(name, url(name)) for name in SERVICES])
    billing = repository(project / "billing", origin=url("billing"))
    if damage == "git file":
        shutil.rmtree(billing / ".git")
        write(billing / ".git", "gitdir: ../elsewhere\n")
        said = "billing/.git: it is a file"
    else:
        config_file = billing / ".git" / "config"
        with config_file.open("a", encoding="utf-8") as config:
            config.write("!!! not a line of git configuration\n")
        line = len(config_file.read_text(encoding="utf-8").splitlines())
        said = f"billing/.git/config:{line}: a line that does not parse as git configuration"
    run = cli(capsys, "status", project)
    prefix = f"billing: could not measure: {said}"
    assert any(line.startswith(prefix) for line in run.lines), run.out
    assert "orders: missing" in run.lines, run.out
    assert run.lines[-1] == "status: could not measure", run.out
    assert run.code == 2, run.out


def test_a_value_continued_on_the_next_line_does_not_hide_the_remote(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-114, a service whose own git configuration holds an alias of
    three lines, each ended by a backslash: git reads its remote, and so does status."""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = repository(project / "orders", origin=url("orders"))
    config = orders / ".git" / "config"
    alias = '[alias]\n\tlog3 = "log \\\n--oneline \\\n-3"\n'
    write(config, alias + config.read_text(encoding="utf-8"))
    # Positive preconditions: git reads both.
    assert git(orders, "config", "alias.log3") == "log --oneline -3\n"
    assert git(orders, "remote", "get-url", "origin").strip() == url("orders")
    with_team_block(project, "orders")
    run = cli(capsys, "status", project)
    assert "orders: present" in run.lines, run.out
    assert run.code == 0, run.out


@pytest.mark.parametrize(
    ("line", "read"),
    [
        ("url = one\\\\", "one\\"),
        ("url = one # a note \\", "one"),
        ("# a note \\\n\turl = one", "one"),
        ("url = on\\\ne", "one"),
        ('url = "one;\\\n#two"', "one;#two"),
    ],
    ids=[
        "an escaped backslash",
        "a comment behind a value",
        "a comment line",
        "continued",
        "continued in quotes",
    ],
)
def test_only_a_backslash_git_reads_as_a_continuation_joins_two_lines(
    tmp_path: Path, line: str, read: str
) -> None:
    """team-project-collaboration#TC-183, the reader behind it, against git's own reading: a
    backslash another one escapes, and one in a comment, end their line, so the next section is
    still a section."""
    config = tmp_path / "config"
    write(config, f'[remote "a"]\n\t{line}\n[remote "b"]\n\turl = two\n')
    for name, value in (("a", read), ("b", "two")):
        said = git(tmp_path, "config", "--file", str(config), f"remote.{name}.url")
        assert said == f"{value}\n"  # positive precondition
    text = config.read_text(encoding="utf-8")
    assert team_project.remote_urls(config, text) == {"a": read, "b": "two"}


def test_status_in_the_specs_layout_reads_the_services_beside_the_specs_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-184"""
    workspace_folder = tmp_path / "ws"
    specs = repository(workspace_folder / "specs")
    location = "Spec location: the specs repository `specs`, `specs/.specs/`"
    write(
        specs / ".ai" / "team-map.md",
        map_text([(name, url(name)) for name in SERVICES], location),
    )
    write(specs / ".ai" / "team-kit.toml", kit_text(own_release()))
    repository(workspace_folder / "orders", origin=url("orders"))
    run = cli(capsys, "status", specs)
    assert f"services in {workspace_folder}:" in run.lines, run.out
    assert "orders: present" in run.lines, run.out
    assert "billing: missing" in run.lines, run.out
    assert clone_commands(run) == [[*CLONE, url("billing"), "billing"]]
    assert run.code == 1, run.out


def test_a_commit_pinned_release_is_unknown_and_never_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-185"""
    commit = "0123456789abcdef" * 2 + "01234567"
    run = cli(capsys, "status", ready_team(tmp_path, release=commit))
    assert release_line(run).startswith(
        f"release: unknown: the team release is the commit {commit}"
    ), run.out
    assert "Traceback" not in run.err, run.err
    assert run.code == 1, run.out


@pytest.mark.parametrize(
    ("damage", "said"),
    [
        pytest.param(
            "mode 000",
            "could not be read",
            marks=pytest.mark.skipif(
                os.name == "nt" or os.geteuid() == 0,
                reason="mode 000 does not stop root, and Windows has no such mode",
            ),
        ),
        ("a folder", "is not a file"),
        pytest.param(
            "a link loop",
            "could not be read",
            marks=pytest.mark.skipif(
                os.name == "nt", reason="no symlink without rights"
            ),
        ),
    ],
)
def test_a_team_kit_file_that_cannot_be_read_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], damage: str, said: str
) -> None:
    """team-project-collaboration#TC-186: the file at mode 000, and separately a folder at its
    path; a third variant, a link that points at itself, is a path the system refuses to look
    at. Positive precondition: the same file readable reads `match`."""
    project = ready_team(tmp_path)
    readable = cli(capsys, "status", project)
    assert release_line(readable).startswith("release: match"), readable.out
    kit = project / ".ai" / "team-kit.toml"
    if damage == "a folder":
        kit.unlink()
        kit.mkdir()
        run = cli(capsys, "status", project)
    elif damage == "a link loop":
        kit.unlink()
        kit.symlink_to(kit.name)
        run = cli(capsys, "status", project)
    else:
        kit.chmod(0)
        try:
            run = cli(capsys, "status", project)
        finally:
            kit.chmod(0o644)
    assert (
        release_line(run) == f"release: could not measure: .ai/team-kit.toml {said}"
    ), run.out
    assert not any(line.startswith("release: match") for line in run.lines)
    assert run.code == 2, run.out


def test_a_service_repository_with_no_remote_is_reported_and_left_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-187"""
    project = team(tmp_path, [("orders", url("orders"))])
    orders = repository(project / "orders", commit=True)
    before = snapshot(orders)
    run = cli(capsys, "status", project)
    assert "orders: present, no remote" in run.lines, run.out
    assert clone_commands(run) == []
    assert snapshot(orders) == before
    assert run.code == 1, run.out


@pytest.mark.parametrize(
    ("answer", "said"),
    [
        (b"abc blob 10\nshort\n", "the whole of the object abc"),
        (b"abc blob 3", "the end of its own answer"),
        (b"abc missing\n", "the object abc: git said missing"),
        (b"abc blob ten\nx\n", "the object abc: git said blob ten"),
    ],
    ids=["content cut short", "header with no end", "missing", "size not a number"],
)
def test_a_cat_file_answer_that_does_not_read_is_could_not_measure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: bytes, said: str
) -> None:
    """team-project-collaboration#TC-190, the reader behind it: an answer cut short, a header
    with no end, an object git does not hold and a size that is no number each give could not
    measure with its own reason, never a traceback or a loop."""

    def cut_answer(*_args: object, **_kwargs: object) -> bytes:
        return answer

    # Replaces code to prove a guard bites: git itself never answers in these shapes.
    monkeypatch.setattr(git_objects, "_git", cut_answer)
    with pytest.raises(spec_tables.CouldNotMeasure) as raised:
        git_objects._blobs(tmp_path, ["abc"])  # pyright: ignore[reportPrivateUsage]
    assert raised.value.what == f"git cat-file could not read {said}"


# --- the polish round's cases (CH-17) -------------------------------------------------------


def test_preflight_reads_a_file_that_stands_where_a_gitlink_was(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-177, the gitlink path: a forced gitlink `tools` whose
    folder is replaced by a regular file holding the URL."""
    project = set_up(tmp_path, capsys)
    repository(project / "tools", commit=True)
    git(project, "add", "-f", "tools")
    assert git(project, "ls-files", "--stage", "tools").startswith("160000 ")
    shutil.rmtree(project / "tools")
    write(project / "tools", "clone https://u:p@example.test/x.git\n")
    run = cli(capsys, "preflight", project)
    assert refused(run) == [holds_a_url("tools")], run.out
    assert run.code == 1, run.out


@pytest.mark.skipif(os.name == "nt", reason="Windows has no FIFO")
def test_preflight_never_reads_a_fifo_at_a_tracked_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-177, the FIFO: a staged clean `notes.md` replaced by a
    FIFO that no one writes to. The run is its own process with a time limit, so a read that
    blocks fails the case instead of hanging the suite; the FIFO is not there to git."""
    project = set_up(tmp_path, capsys)
    write(project / "notes.md", "nothing to see here\n")
    git(project, "add", "notes.md")
    (project / "notes.md").unlink()
    os.mkfifo(project / "notes.md")
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "lemmi_ai_kit",
            "team-project",
            "preflight",
            "--project",
            str(project),
        ],
        capture_output=True,
        text=True,
        env=c_locale(),
        timeout=60,
        check=False,
    )
    assert done.stdout.splitlines()[-1:] == ["preflight: ready"], (
        done.stdout + done.stderr
    )
    assert done.returncode == 0, done.stdout


@pytest.mark.skipif(
    os.name == "nt", reason="a link needs a right Windows may not grant"
)
@pytest.mark.parametrize("target", ["a home path", "a folder outside"])
def test_preflight_judges_a_link_by_its_text_and_never_follows_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], target: str
) -> None:
    """team-project-collaboration#TC-177, the link: `docs/a.md` staged clean, then the folder
    `docs` replaced by a link. Pointing at a macOS home folder (the path built from parts), its
    text holds a home path: refused, naming `docs`. Pointing at a folder outside the project
    whose `a.md` holds a URL with a password, nothing is refused: the link is not followed and
    nothing outside is read, the case the link rule must never stop."""
    project = set_up(tmp_path, capsys)
    write(project / "docs" / "a.md", "clean\n")
    git(project, "add", "-f", "docs/a.md")
    shutil.rmtree(project / "docs")
    if target == "a home path":
        (project / "docs").symlink_to("/" + "Users" + "/someone/outside")
        expected = [holds_a_home("docs")]
    else:
        write(tmp_path / "outside" / "a.md", "clone https://u:p@example.test/x.git\n")
        (project / "docs").symlink_to(Path("..") / "outside")
        expected = []
    run = cli(capsys, "preflight", project)
    assert refused(run) == expected, run.out
    assert run.code == (1 if expected else 0), run.out


def test_preflight_judges_only_what_the_push_would_send(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-191: `origin/main` already holds a commit with a home path
    in `old.md`, since deleted, so it is not named; a new local commit adding `new.md` with a
    home path is refused."""
    project = set_up(tmp_path, capsys)
    # Built from parts: the repository's hygiene scan refuses a home path in a tracked file.
    home = "/" + "Users" + "/someone/repo"
    write(project / "old.md", f"the repo sits at {home}\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "team files")
    git(project, "rm", "-q", "old.md")
    git(project, "commit", "-q", "-m", "old file dropped")
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(project, "remote", "add", "origin", remote.as_uri())
    git(project, "push", "-q", "origin", "main")
    assert git(project, "log", "--format=%s", "origin/main", "--", "old.md").split(
        "\n"
    )[:2] == ["old file dropped", "team files"]
    before = cli(capsys, "preflight", project)
    assert "old.md" not in before.out, before.out
    assert before.code == 0, before.out
    write(project / "new.md", f"the repo sits at {home}\n")
    git(project, "add", "new.md")
    git(project, "commit", "-q", "-m", "new file")
    after = cli(capsys, "preflight", project)
    held = sent_by(project, "HEAD")
    assert refused(after) == [holds_a_home("new.md", place=held)], after.out
    assert after.code == 1, after.out


# --- the team kit file a team setup seeds, and the team block (team-project-collaboration T5) ---

SPECS_LOCATION = "Spec location: the specs repository `specs`, `specs/.specs/`"
TEAM_BLOCK = "team-block"
# TC-01's two remotes, one of each form; the clone plan's URLs are compared with these, never
# with what the map holds.
ORDERS_REMOTE = "https://example.test/team/orders.git"
BILLING_REMOTE = "git@example.test:team/billing.git"


def team_block_body(folder: Path) -> list[str]:
    """The lines between the markers of the one team block in `folder`'s `CLAUDE.md`."""
    (block,) = workspace.marked_blocks(folder, folder / "CLAUDE.md", TEAM_BLOCK)
    return [line.text for line in block.body]


def run_cli(capsys: pytest.CaptureFixture[str], *words: str) -> Run:
    code = main(list(words))
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def specs_team(root: Path, services: Sequence[str] = SERVICES) -> tuple[Path, Path]:
    """The specs layout as a member's clone leaves it: a workspace folder holding the specs
    repository `specs`, with its map, team kit file and `AGENTS.md` committed, and no
    `CLAUDE.md`."""
    workspace_folder = root / "ws"
    specs = repository(workspace_folder / "specs")
    write(
        specs / ".ai" / "team-map.md",
        map_text([(name, url(name)) for name in services], SPECS_LOCATION),
    )
    write(specs / ".ai" / "team-kit.toml", kit_text(own_release()))
    write(specs / "AGENTS.md", "# AGENTS.md\n")
    git(specs, "add", "-A")
    git(specs, "commit", "-q", "-m", "team files")
    return workspace_folder, specs


def test_the_scaffold_step_of_a_team_setup_seeds_the_release_part_and_the_packs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-84: the scaffold step with the team's packs writes
    `.ai/team-kit.toml` holding the release part of `__version__`, the part before any `+`,
    taken here from the version itself. Control: a scaffold that names no pack writes none."""
    project = tmp_path / "team"
    project.mkdir()
    run = run_cli(
        capsys,
        "scaffold",
        "--team-pack",
        "core",
        "--team-pack",
        "research",
        str(project),
    )
    assert run.code == 0, run.out
    data = tomllib.loads(
        (project / ".ai" / "team-kit.toml").read_text(encoding="utf-8")
    )
    expected = lemmi_ai_kit.__version__.partition("+")[0]
    assert data == {"release": expected, "packs": ["core", "research"]}, data
    assert "+" not in cast(str, data["release"])
    assert team_project.read_team_kit(project).release == expected
    plain = tmp_path / "plain"
    plain.mkdir()
    assert run_cli(capsys, "scaffold", str(plain)).code == 0
    assert (plain / ".ai").is_dir()
    assert not (plain / ".ai" / "team-kit.toml").exists()


def test_status_reads_the_map_the_writer_wrote_in_a_fresh_clone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-169: TC-01's team folder after its `git init`, the scaffold
    step that seeds the team kit file and `service-index --write`, committed and cloned with
    `--no-local` where no service folder stands beside it. The writer and the reader agree:
    both services are missing, and the clone plan carries the remotes the test set."""
    lead = tmp_path / "lead" / "team"
    lead.mkdir(parents=True)
    for name, origin in (("orders", ORDERS_REMOTE), ("billing", BILLING_REMOTE)):
        repository(lead / name, origin=origin, commit=True)
    git(lead, "init", "-q", "-b", "main")
    write(lead / ".gitignore", WORKSPACE_IGNORE)
    assert run_cli(capsys, "scaffold", "--team-pack", "core", str(lead)).code == 0
    written = run_cli(
        capsys,
        "service-index",
        "--workspace",
        str(lead),
        "--tracked-location",
        str(lead),
        "--write",
    )
    assert written.code == 0, written.out
    git(lead, "add", "-A")
    git(lead, "commit", "-q", "-m", "team project")
    member = tmp_path / "member" / "team"
    member.parent.mkdir()
    git(tmp_path, "clone", "-q", "--no-local", str(lead), str(member))
    block = workspace.find_team_map(member)
    _, rows = spec_tables.read_team_map_table(block.path, block.body, block.begin_line)
    assert [row.service for row in rows] == ["billing", "orders"]
    assert (member / ".ai" / "team-kit.toml").is_file()
    run = cli(capsys, "status", member)
    assert release_line(run).startswith("release: match"), run.out
    assert "orders: missing" in run.lines, run.out
    assert "billing: missing" in run.lines, run.out
    assert sorted(clone_commands(run)) == sorted(
        [
            [*CLONE, ORDERS_REMOTE, "orders"],
            [*CLONE, BILLING_REMOTE, "billing"],
        ]
    ), run.out
    assert run.code == 1, run.out


def test_a_commit_pinned_release_is_accepted_and_reaches_the_team_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-162: a 40-hex `release` passes the value check, so
    `status` gives no `release not a version`, and a write puts it in the team block."""
    commit = "0123456789abcdef0123456789abcdef01234567"
    project = ready_team(tmp_path, release=commit)
    run = cli(capsys, "status", project)
    assert "release not a version" not in run.out, run.out
    written = run_cli(capsys, "service-index", "--workspace", str(project), "--write")
    assert written.code == 0, written.out
    assert f"Team kit: {commit}, packs core" in team_block_body(project)


def test_a_release_that_is_no_version_reaches_no_printed_command_and_no_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-87: `release = "1.4.0; curl x"` reads `unknown: release
    not a version` in `status` and in a `service-index` dry run, never `match`, and `curl`
    reaches neither output nor, after a write, the team block."""
    project = ready_team(tmp_path, release="1.4.0; curl x")
    status = cli(capsys, "status", project)
    dry = run_cli(capsys, "service-index", "--workspace", str(project))
    for run in (status, dry):
        assert "release: unknown: release not a version" in run.lines, run.out
        assert "release: match" not in run.out
        assert "curl" not in run.out, run.out
    assert (
        run_cli(capsys, "service-index", "--workspace", str(project), "--write").code
        == 0
    )
    body = team_block_body(project)
    assert body, "the write put no team block"
    assert not any("curl" in line for line in body), body


def test_parent_claude_writes_the_block_in_the_specs_layout_and_refuses_elsewhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-127: in the specs layout the dry run shows the change and
    writes nothing, and `--write` writes the workspace folder's `CLAUDE.md` with the team block.
    A parent-layout team project, and a monorepo, whose map's Spec location line names the
    workspace folder too, are refused with exit 2 and nothing written."""
    workspace_folder, specs = specs_team(tmp_path / "specs-layout")
    shown = run_cli(capsys, "team-project", "parent-claude", "--project", str(specs))
    assert shown.code == 0, shown.out
    assert any(
        line.startswith("+<!-- lemmi-ai-kit:begin team-block") for line in shown.lines
    )
    assert not (workspace_folder / "CLAUDE.md").exists()
    run = run_cli(
        capsys, "team-project", "parent-claude", "--project", str(specs), "--write"
    )
    assert run.code == 0, run.out
    body = team_block_body(workspace_folder)
    assert body[0] == "## Team map", body
    assert SPECS_LOCATION in body and "Services: orders, billing" in body, body
    parent = ready_team(tmp_path / "parent-layout")
    monorepo = repository(tmp_path / "monorepo" / "shop")
    write(monorepo / ".ai" / "team-map.md", map_text([("apps/web", "-")]))
    for project in (parent, monorepo):
        before = snapshot(project)
        refused_run = run_cli(
            capsys,
            "team-project",
            "parent-claude",
            "--project",
            str(project),
            "--write",
        )
        assert refused_run.code == 2, refused_run.out
        assert "is not in the specs layout" in refused_run.out, refused_run.out
        assert snapshot(project) == before


# The block kit-setup's workspace mode writes in the specs layout, in its marker form, which a
# `CLAUDE.md` the kit creates or completes holds above the team block.
RULES_IMPORT = (
    "<!-- lemmi-ai-kit:begin workspace-import (workspace mode writes this block; refresh "
    "leaves it alone) -->\n@specs/AGENTS.md\n<!-- lemmi-ai-kit:end workspace-import -->\n"
)


def parent_claude(capsys: pytest.CaptureFixture[str], specs: Path, *flags: str) -> Run:
    return run_cli(
        capsys, "team-project", "parent-claude", "--project", str(specs), *flags
    )


def team_block_text(folder: Path) -> str:
    """The team block of `folder`'s `CLAUDE.md` as LF text, its markers included."""
    (block,) = workspace.marked_blocks(folder, folder / "CLAUDE.md", TEAM_BLOCK)
    lines = (folder / "CLAUDE.md").read_text(encoding="utf-8-sig").splitlines()
    return "".join(f"{line}\n" for line in lines[block.begin_line - 1 : block.end_line])


def import_lines(run: Run) -> list[str]:
    return [line for line in run.lines if line.startswith("rules import:")]


def imported_file(folder: Path) -> Path:
    """The file the one import line of `folder`'s `CLAUDE.md` names, read from `folder` as
    Claude Code reads it: a backslash before a space is that space."""
    lines = (folder / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    (line,) = (line for line in lines if line.startswith("@"))
    return folder / line[1:].replace("\\ ", " ")


def test_parent_claude_creates_the_rules_import_above_the_team_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-127, its run on the created file (CH-50): in the specs
    layout with no `CLAUDE.md`, the dry run's diff adds the import line and writes nothing;
    `--write` creates a file that is the title, the `workspace-import` block with
    `@specs/AGENTS.md` and the team block, in that order and nothing else, and says nothing of
    the import, which has nothing left to do; a second write changes no byte. That import names
    the specs repository's `AGENTS.md`, read from the workspace folder as Claude Code reads
    it."""
    workspace_folder, specs = specs_team(tmp_path)
    claude = workspace_folder / "CLAUDE.md"
    shown = parent_claude(capsys, specs)
    assert shown.code == 0, shown.out
    assert "+@specs/AGENTS.md" in shown.lines, shown.out
    assert not claude.exists()
    run = parent_claude(capsys, specs, "--write")
    assert run.code == 0, run.out
    assert import_lines(run) == [], run.out
    created = claude.read_bytes()
    expected = f"# CLAUDE.md\n\n{RULES_IMPORT}\n{team_block_text(workspace_folder)}"
    assert created == expected.encode(), created.decode()
    assert os.path.samefile(imported_file(workspace_folder), specs / "AGENTS.md")
    again = parent_claude(capsys, specs, "--write")
    assert again.lines[-1] == "parent-claude: current", again.out
    assert claude.read_bytes() == created


# A member's own `CLAUDE.md` with no import of the specs repository's rules: its first line, on
# which the kit's blocks go below, and the rest. The third shows the import without making it, in
# each place Claude Code reads none from, and imports two files whose names only begin or end
# like it.
WITHOUT_THE_IMPORT = {
    "its own text": ("# My folder", "\nMy own line.\n"),
    "no end of line at the end": ("# My folder", "\nMy own line."),
    "the import shown, not made": (
        "# My folder",
        "\n```\n@specs/AGENTS.md\n```\n\nWrite ` @specs/AGENTS.md ` to import it.\n\n"
        "<!-- off for now:\n@specs/AGENTS.md\n-->\n\n@specs/AGENTS.md.bak\n"
        "@my-specs/AGENTS.md\n",
    ),
}


@pytest.mark.parametrize("ending", ["LF", "CRLF and a byte order mark"])
@pytest.mark.parametrize("form", list(WITHOUT_THE_IMPORT))
def test_parent_claude_adds_the_rules_import_to_a_file_that_has_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str, ending: str
) -> None:
    """team-project-collaboration#TC-127, its run on a member's own file (CH-50), each form of
    `WITHOUT_THE_IMPORT`, with LF endings and then with CRLF and a byte order mark. The dry run
    shows the import line among the lines it adds, takes none away and writes nothing;
    `--write` puts the import block and then the team block under the title and keeps every
    other byte; a second write changes nothing."""
    workspace_folder, specs = specs_team(tmp_path)
    title, rest = WITHOUT_THE_IMPORT[form]
    claude = workspace_folder / "CLAUDE.md"

    def as_bytes(text: str) -> bytes:
        if ending == "LF":
            return text.encode()
        return b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode()

    first = as_bytes(f"{title}\n{rest}")
    claude.write_bytes(first)
    shown = parent_claude(capsys, specs)
    assert shown.code == 0, shown.out
    assert "+@specs/AGENTS.md" in shown.lines, shown.out
    assert not [
        line for line in shown.lines if line.startswith("-") and line[:3] != "---"
    ], shown.out
    assert claude.read_bytes() == first
    run = parent_claude(capsys, specs, "--write")
    assert run.code == 0, run.out
    block = team_block_text(workspace_folder)
    assert claude.read_bytes() == as_bytes(f"{title}\n\n{RULES_IMPORT}\n{block}{rest}")
    completed = claude.read_bytes()
    assert parent_claude(capsys, specs, "--write").code == 0
    assert claude.read_bytes() == completed


def test_parent_claude_adds_the_import_beside_the_blocks_a_file_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-127, its run on a file that holds kit blocks (CH-50). A
    file with the current team block alone gains the import block right above it. One whose
    `workspace-import` block imports another file gains the line first in that block, where no
    line of the block can hide it, the other import kept below a blank line: a second block of
    that name would stop every later write."""
    workspace_folder, specs = specs_team(tmp_path)
    claude = workspace_folder / "CLAUDE.md"
    assert parent_claude(capsys, specs, "--write").code == 0
    block = team_block_text(workspace_folder)
    write(claude, f"# My folder\n\nMy own line.\n\n{block}")
    assert parent_claude(capsys, specs, "--write").code == 0
    assert claude.read_text(encoding="utf-8") == (
        f"# My folder\n\nMy own line.\n\n{RULES_IMPORT}\n{block}"
    )
    other = RULES_IMPORT.replace("@specs/AGENTS.md", "@notes/rules.md")
    write(claude, f"# My folder\n\n{other}\nMy own line.\n")
    assert parent_claude(capsys, specs, "--write").code == 0
    both = RULES_IMPORT.replace(
        "@specs/AGENTS.md", "@specs/AGENTS.md\n\n@notes/rules.md"
    )
    assert claude.read_text(encoding="utf-8") == (
        f"# My folder\n\n{both}\n{block}\nMy own line.\n"
    )


@pytest.mark.parametrize(
    "line",
    [
        "@specs/AGENTS.md",
        "@./specs/AGENTS.md",
        "The team's rules: @specs/AGENTS.md",
        "1. Read `this` first, then @specs/AGENTS.md",
        "> - @specs/AGENTS.md",
        "<!-- the team's rules -->\n@specs/AGENTS.md",
        "```\n<!--\n```\n@specs/AGENTS.md",
        "<div>\n\n@specs/AGENTS.md\n\n</div>",
        '<div\n  class="x">\n\n@specs/AGENTS.md\n\n</div>',
        "@my\\ notes/own.md @specs/AGENTS.md",
    ],
)
def test_a_file_that_imports_the_rules_gains_only_the_team_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    """team-project-collaboration#TC-127 and team-project-collaboration#TC-198, a file that has
    the import (CH-50), in each form that counts: `parent-claude --write` adds the team block
    and no import block, every other byte kept, and `status`, with every service present, says
    `rules import: present` and is ready."""
    workspace_folder, specs = specs_team(tmp_path)
    for name in SERVICES:
        repository(workspace_folder / name, origin=url(name))
    claude = workspace_folder / "CLAUDE.md"
    write(claude, f"# My folder\n\n{line}\n")
    assert parent_claude(capsys, specs, "--write").code == 0
    block = team_block_text(workspace_folder)
    assert claude.read_text(encoding="utf-8") == f"# My folder\n\n{block}\n{line}\n"
    run = cli(capsys, "status", specs)
    assert import_lines(run) == [f"rules import: present in {claude}"], run.out
    assert run.lines[-1] == "status: ready", run.out
    assert run.code == 0, run.out


@pytest.mark.parametrize(
    "top",
    [
        "---\r\nowner: me\r\n---\r\n",
        "<!--\n------\nThis file is ours.\n-->\n",
        "```\nmake\n```\n",
        "# My folder\r\r",
    ],
    ids=["front matter", "a comment over lines", "a code fence", "bare CR line ends"],
)
def test_an_import_below_what_the_first_line_opens_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], top: str
) -> None:
    """team-project-collaboration#TC-198, a file whose first line opens a block that ends above
    the import, and one whose line ends are bare carriage returns: Claude Code loads the import,
    so `status` says present. `parent-claude --write` adds the team block, and no second
    import."""
    workspace_folder, specs = specs_team(tmp_path)
    claude = workspace_folder / "CLAUDE.md"
    write(claude, f"{top}@specs/AGENTS.md\n")
    present = [f"rules import: present in {claude}"]
    assert import_lines(cli(capsys, "status", specs)) == present
    assert parent_claude(capsys, specs, "--write").code == 0
    assert "workspace-import" not in claude.read_text(encoding="utf-8")
    assert import_lines(cli(capsys, "status", specs)) == present


def test_parent_claude_writes_both_blocks_below_front_matter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A member's own `CLAUDE.md` opens with front matter and holds no import. Both blocks go below
    it, so it stays front matter, and `status` finds the import where Claude Code reads it."""
    workspace_folder, specs = specs_team(tmp_path)
    claude = workspace_folder / "CLAUDE.md"
    own = "---\nowner: me\n---\n"
    write(claude, f"{own}\n# My folder\n")
    assert parent_claude(capsys, specs, "--write").code == 0
    text = claude.read_text(encoding="utf-8")
    assert text.startswith(f"{own}\n# My folder\n\n<!-- lemmi-ai-kit:begin "), text
    run = cli(capsys, "status", specs)
    assert import_lines(run) == [f"rules import: present in {claude}"], run.out


def test_a_broken_import_block_stops_only_the_write_that_must_add_the_import(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-127, at the edge a write must stop at (CH-50): a
    `workspace-import` block with no end marker, in a file with no import of the rules. The
    write exits 2 naming the marker's line and the file stays byte for byte. Who it must never
    stop: a file with that same broken marker whose import stands elsewhere, which has no
    import to add, takes its team block."""
    workspace_folder, specs = specs_team(tmp_path)
    claude = workspace_folder / "CLAUDE.md"
    marker = RULES_IMPORT.partition("\n")[0]
    write(claude, f"# My folder\n\n{marker}\nMy own line.\n")
    before = claude.read_bytes()
    stopped = parent_claude(capsys, specs, "--write")
    assert stopped.code == 2, stopped.out
    assert "CLAUDE.md:3: " in stopped.out, stopped.out
    assert claude.read_bytes() == before
    write(claude, f"# My folder\n\n{marker}\n@specs/AGENTS.md\n")
    run = parent_claude(capsys, specs, "--write")
    assert run.code == 0, run.out
    assert team_block_body(workspace_folder)


def test_a_parent_claude_md_that_is_no_text_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-156, the workspace folder's `CLAUDE.md` in the specs layout,
    not UTF-8: could not measure, never a count of what is left."""
    folder, specs = specs_team(tmp_path)
    (folder / "CLAUDE.md").write_bytes(b"\xff\xfe\xff\n")
    run = cli(capsys, "status", specs)
    assert any(x.startswith("team block: could not measure: ") for x in run.lines), (
        run.out
    )
    assert run.lines[-1] == "status: could not measure", run.out
    assert run.code == 2, run.out


def test_status_counts_a_missing_rules_import_as_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-198, its run on the import (CH-50): in the specs layout,
    with every service present and the release a match. With no `CLAUDE.md` the team block's
    line alone reports the file. With the current team block and no import, the block reads
    current and a second line right below it says the import is missing, with its fix: exit 1.
    Its fix run, the line says present and `status` is ready with exit 0."""
    workspace_folder, specs = specs_team(tmp_path)
    for name in SERVICES:
        repository(workspace_folder / name, origin=url(name))
    claude = workspace_folder / "CLAUDE.md"
    absent = cli(capsys, "status", specs)
    assert import_lines(absent) == [], absent.out
    assert absent.lines[-1] == "status: 1 left", absent.out
    assert parent_claude(capsys, specs, "--write").code == 0
    write(claude, f"# CLAUDE.md\n\n{team_block_text(workspace_folder)}")
    missing = cli(capsys, "status", specs)
    assert missing.lines[-3:] == [
        f"team block: current in {claude}",
        f"rules import: missing in {claude}: no line imports @specs/AGENTS.md; "
        "parent-claude --write adds it",
        "status: 1 left",
    ], missing.out
    assert missing.code == 1, missing.out
    assert parent_claude(capsys, specs, "--write").code == 0
    present = cli(capsys, "status", specs)
    assert present.lines[-3:] == [
        f"team block: current in {claude}",
        f"rules import: present in {claude}",
        "status: ready",
    ], present.out
    assert present.code == 0, present.out


@pytest.mark.parametrize("layout", ["parent", "monorepo"])
def test_a_missing_rules_import_is_named_and_not_left_outside_the_specs_layout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The team-status-blind-spots task: the committed `CLAUDE.md` of a team project imports the
    `AGENTS.md` beside it or `status` says that it does not, by the reading the specs layout uses,
    and the exit code stays: with a current block, with another text and on another release. With
    the import, or with no `AGENTS.md` there, it says nothing."""
    project = (
        written_shop(tmp_path, capsys) if layout == "monorepo" else ready_team(tmp_path)
    )
    claude, rules = project / "CLAUDE.md", project / "AGENTS.md"
    block = team_block_text(project)
    write(rules, "# AGENTS.md\n")
    for top, missing in {
        "@AGENTS.md\n\n": False,
        "Read @./AGENTS.md first.\n\n": False,
        "": True,
        "```\n@AGENTS.md\n```\n\n": True,
        "@docs/AGENTS.md\n\n": True,
    }.items():
        write(claude, f"# CLAUDE.md\n\n{top}{block}")
        run = cli(capsys, "status", project)
        assert len(import_lines(run)) == missing, (top, run.out)
        assert (run.lines[-1], run.code) == ("status: ready", 0), run.out
    write(claude, f"# CLAUDE.md\n\n{block.replace('Team kit:', 'The kit:')}")
    other = cli(capsys, "status", project)
    assert (len(import_lines(other)), other.code) == (1, 0), other.out
    write(project / ".ai" / "team-kit.toml", kit_text("99.0.0"))
    ahead = cli(capsys, "status", project)
    assert (len(import_lines(ahead)), ahead.lines[-1]) == (1, "status: 1 left")
    rules.unlink()
    assert import_lines(cli(capsys, "status", project)) == []


# A file in which an import of the rules stands where Claude Code loads none, each form measured
# on the real client: the lines below the title, and then whole files. In the last form of
# each, the first fence is none to the client, so the one that closes it opens a fence around the
# import; below front matter a form feed before a fence is dropped, and the fence is one.
NOT_LOADED = {
    "in the block of an HTML tag": "<div>\n@specs/AGENTS.md\n</div>",
    "in the block of an HTML tag, below a heading": "<div>\n# Rules\n@specs/AGENTS.md\n</div>",
    "in a fence below a tag that opens no block": "<b>x\n```\n\n@specs/AGENTS.md\n```",
    "in a pre block, below a blank line": "<pre>\n\n@specs/AGENTS.md\n\n</pre>",
    "indented by four spaces": "    @specs/AGENTS.md",
    "indented by a tab": "\t@specs/AGENTS.md",
    "in a list item, indented by five spaces": "-     @specs/AGENTS.md",
    "in a code span over lines": "Write `this:\n@specs/AGENTS.md\nthere` to import it.",
    "in a code span that ends on the next line": "Write `@x @specs/AGENTS.md\nthere` for it.",
    "in a code span over an indented comment": "a `b\n <!-- c -->\n@specs/AGENTS.md d`",
    "below a comment nothing closes": "<!-- off for now\n\n@specs/AGENTS.md",
    "a link definition": "[the rules]: @specs/AGENTS.md",
    "a link definition over two lines": "[the rules]:\n@specs/AGENTS.md",
    "an address": "Write to my@specs/AGENTS.md",
    "the CLAUDE.md there, whose own imports are not known": "@specs/CLAUDE.md",
    "in a tag over lines": 'a <b title="\n@specs/AGENTS.md\n"> c',
    "in a picture's text over lines": "see ![the\n@specs/AGENTS.md\nrules](u)",
    "in a pre block in capitals": "<PRE>\n\n@specs/AGENTS.md\n\n</PRE>",
    "below an unfinished tag and a blank line": "<div\n\n@specs/AGENTS.md",
    "below an unfinished end tag and a blank line": "</div\n\n@specs/AGENTS.md",
    "below an indented unfinished tag and a blank line": "  <div\n\n@specs/AGENTS.md",
    "below a tag and then an unfinished one": "<b>x\n<div\n\n@specs/AGENTS.md",
    "in a fence a heading's underline takes out of a comment": (
        "My notes\n<!--\n---\n```\n-->\n@specs/AGENTS.md\n```"
    ),
    "after an import that ends in an escaped space": "@other.md\\ @specs/AGENTS.md",
    "below a link definition whose title holds a fence": (
        '[the rules]: u "\n```\na\n"\n```\n@specs/AGENTS.md\n```\nb\n```'
    ),
}
NOT_LOADED_FILES = {
    "in the front matter": "---\nowner: me\n@specs/AGENTS.md\n---\n# My folder\n",
    "below a first line that only looks like front matter's": (
        "---\x85\n```\na\n---\n@specs/AGENTS.md\n```\n"
    ),
    "below front matter and a form feed": (
        "---\nowner: me\n---\n\x0c~~~\na\n\n@specs/AGENTS.md\n~~~\n"
    ),
    "below what bare CR line ends make no front matter": (
        "---\r<!--\r---\r@specs/AGENTS.md\r"
    ),
    "below a byte order mark and a comment": (
        "\ufeff<!--\n\n```\n-->\n@specs/AGENTS.md\n```\n"
    ),
    "below a byte order mark and a fence": (
        "\ufeff```\na\n```\n@specs/AGENTS.md\n```\nb\n```\n"
    ),
}


@pytest.mark.parametrize("form", [*NOT_LOADED, *NOT_LOADED_FILES])
def test_an_import_claude_code_does_not_load_counts_as_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str
) -> None:
    """team-project-collaboration#TC-198 and team-project-collaboration#TC-127, an import that
    is there and is not loaded, each form of `NOT_LOADED` and `NOT_LOADED_FILES`: `status`
    says `rules import: missing`, and never present, since the team's rules would be missing with
    no word of it; `parent-claude --write` adds the import, every other line kept, and `status`
    then says present."""
    workspace_folder, specs = specs_team(tmp_path)
    claude = workspace_folder / "CLAUDE.md"
    text = NOT_LOADED_FILES.get(form) or f"# My folder\n\n{NOT_LOADED[form]}\n"
    write(claude, text)
    (said,) = import_lines(cli(capsys, "status", specs))
    assert said.startswith(f"rules import: missing in {claude}: "), said
    assert parent_claude(capsys, specs, "--write").code == 0
    completed = claude.read_text(encoding="utf-8")
    block = f"{RULES_IMPORT}\n{team_block_text(workspace_folder)}"
    assert completed.count(block) == 1, completed
    kept = completed.replace(block, "").removeprefix("\ufeff").split("\n")
    own = text.removeprefix("\ufeff").replace("\r", "\n").split("\n")
    assert [line for line in kept if line] == [line for line in own if line]
    now = cli(capsys, "status", specs)
    assert import_lines(now) == [f"rules import: present in {claude}"], now.out


@pytest.mark.parametrize(
    ("name", "line", "other"),
    [
        ("specs.v2", "@specs.v2/AGENTS.md", "@specsxv2/AGENTS.md"),
        ("team specs", "@team\\ specs/AGENTS.md", "@team specs/AGENTS.md"),
        ("(specs)", "@./(specs)/AGENTS.md", "@(specs)/AGENTS.md"),
        ("\u00e9quipe", "@./\u00e9quipe/AGENTS.md", "@\u00e9quipe/AGENTS.md"),
        # One Markdown sign in the name, and the text beside it that makes a pair of it.
        ("_specs", "@_specs/AGENTS.md", "@_specs/AGENTS.md and this_"),
        ("_specs", "@_specs/AGENTS.md", "@_specs/AGENTS.md\n    - <!-- c --> this_"),
        (
            "[specs]",
            "@./[specs]/AGENTS.md",
            "@./[specs]/AGENTS.md\n\n[specs]: notes.md",
        ),
    ],
)
def test_the_import_names_the_specs_folder_in_the_form_claude_code_loads(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
    line: str,
    other: str,
) -> None:
    """team-project-collaboration#TC-127 and team-project-collaboration#TC-198, a specs folder
    whose name needs care: `parent-claude --write` writes the import in the form Claude Code
    loads, which names the specs repository's own `AGENTS.md`, and `status` says present. In
    `other`, a line that is not that import though it looks like it, `status` says missing."""
    workspace_folder, specs = specs_team(tmp_path)
    specs = specs.rename(workspace_folder / name)
    claude = workspace_folder / "CLAUDE.md"
    assert parent_claude(capsys, specs, "--write").code == 0
    created = claude.read_text(encoding="utf-8")
    assert line in created.splitlines(), created
    assert os.path.samefile(imported_file(workspace_folder), specs / "AGENTS.md")
    present = cli(capsys, "status", specs)
    assert import_lines(present) == [f"rules import: present in {claude}"], present.out
    write(claude, created.replace(line, other))
    (said,) = import_lines(cli(capsys, "status", specs))
    assert said.startswith(f"rules import: missing in {claude}: "), said


@pytest.mark.parametrize(("name", "sign"), [("specs#2", "#"), ("_specs_", "Markdown")])
def test_a_specs_folder_no_import_can_name_is_said_by_status_and_parent_claude(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, sign: str
) -> None:
    """team-project-collaboration#TC-127 and team-project-collaboration#TC-198, a specs folder
    whose name Claude Code loads in no form. `parent-claude` says so with the fix, rename the
    folder, in the dry run, in the write and in a run with nothing left to write; the write
    adds the team block and no import, and exits 0. `status` prints the same line, which names
    no write as the fix, and counts it: exit 1. An import of it typed by hand is none."""
    workspace_folder, specs = specs_team(tmp_path)
    for service in SERVICES:
        repository(workspace_folder / service, origin=url(service))
    specs = specs.rename(workspace_folder / name)
    claude = workspace_folder / "CLAUDE.md"
    runs = [parent_claude(capsys, specs, *flags) for flags in ((), *[("--write",)] * 2)]
    assert [run.lines[-1].partition(";")[0] for run in runs] == [
        "parent-claude: not written",
        "parent-claude: written",
        "parent-claude: current",
    ]
    assert "workspace-import" not in claude.read_text(encoding="utf-8")
    assert team_block_body(workspace_folder)
    write(claude, f"@./{name}/AGENTS.md\n\n{claude.read_text(encoding='utf-8')}")
    status = cli(capsys, "status", specs)
    (said,) = import_lines(status)
    assert said.startswith(f"rules import: missing in {claude}: "), said
    assert sign in said and "rename" in said and "--write" not in said, said
    assert [(run.code, import_lines(run)) for run in runs] == [(0, [said])] * 3
    assert status.lines[-1] == "status: 1 left", status.out
    assert status.code == 1, status.out


@pytest.mark.parametrize(
    ("title", "above"),
    [
        ("# My folder\n\n", "<pre>\nmy notes\n\n"),
        ("", "[ci]: https://example.test/ci.svg\n\n# My folder\n\n"),
        ("", "---\n# ------\n---\n# My folder\n\n"),
        ("---\nowner: me\n---\n# My folder\n\n", "<pre>\nmy notes\n\n"),
    ],
    ids=[
        "a tag still open",
        "a link definition above the title",
        "dashes in front matter",
        "a tag still open below front matter",
    ],
)
def test_no_import_is_added_where_claude_code_would_not_read_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], title: str, above: str
) -> None:
    """team-project-collaboration#TC-127, at the edge a write must not go round in circles: the
    team block stands below a `<pre>` nothing closes, so an import right above it would not be
    loaded, or right under a title that is not the first line, below something whose end is not
    certain. `parent-claude --write` adds none, says why and how to move the blocks, and changes
    no byte; `status` prints the same line. The blocks moved as it says, right below the front
    matter and the title the file opens with, or to its first line where they would stand below
    something unclear there, the write adds the import."""
    workspace_folder, specs = specs_team(tmp_path)
    claude = workspace_folder / "CLAUDE.md"
    assert parent_claude(capsys, specs, "--write").code == 0
    block = team_block_text(workspace_folder)
    write(claude, f"{title}{above}{block}")
    before = claude.read_bytes()
    first = parent_claude(capsys, specs, "--write")
    assert first.code == 0, first.out
    assert claude.read_bytes() == before
    (said,) = import_lines(first)
    assert said.startswith(f"rules import: missing in {claude}: "), said
    assert (
        "to the top of the file, right below the front matter and the title it opens with, or to "
        "its first line where that is not enough" in said
    ), said
    assert import_lines(cli(capsys, "status", specs)) == [said]
    write(claude, f"{title}{block}\n{above}")
    assert parent_claude(capsys, specs, "--write").code == 0
    now = cli(capsys, "status", specs)
    assert import_lines(now) == [f"rules import: present in {claude}"], now.out


@pytest.mark.parametrize("name", ["_specs", "[specs]"])
def test_a_link_definition_hides_only_a_specs_folder_with_a_bracket_in_its_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """team-project-collaboration#TC-127, a file with a link definition, as for a badge, and a
    specs folder with one Markdown sign in its name. `parent-claude --write` adds the import for
    `_specs`, which no definition can make a link of. For `[specs]` one can, so the write adds
    none and says so, as `status` does; the definition taken out, as it says, it adds it."""
    workspace_folder, specs = specs_team(tmp_path)
    specs = specs.rename(workspace_folder / name)
    claude = workspace_folder / "CLAUDE.md"
    own = "# My folder\n\n[ci]: https://example.test/ci.svg\n"
    write(claude, own)
    run = parent_claude(capsys, specs, "--write")
    assert run.code == 0, run.out
    if "[" in name:
        (said,) = import_lines(run)
        assert "bracket" in said and "take the definition out" in said, said
        assert import_lines(cli(capsys, "status", specs)) == [said]
        assert "workspace-import" not in claude.read_text(encoding="utf-8")
        write(claude, "# My folder\n")
        run = parent_claude(capsys, specs, "--write")
    assert import_lines(run) == [], run.out
    now = cli(capsys, "status", specs)
    assert import_lines(now) == [f"rules import: present in {claude}"], now.out


@pytest.mark.parametrize("why", ["no AGENTS.md", "a link that leads outside"])
def test_an_import_of_a_file_that_is_not_there_to_load_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], why: str
) -> None:
    """team-project-collaboration#TC-198 and team-project-collaboration#TC-127, an import that
    stands where Claude Code reads it and loads nothing: the specs folder's `AGENTS.md` is gone,
    or the specs folder is a link to a clone outside the workspace folder. `status` says missing
    with the reason and counts it; `parent-claude` says the same and, with no `CLAUDE.md`, writes
    the team block alone. The fix it names followed, that write adds the import, and `status`
    says present."""
    workspace_folder, specs = specs_team(tmp_path)
    for name in SERVICES:
        repository(workspace_folder / name, origin=url(name))
    claude = workspace_folder / "CLAUDE.md"
    assert parent_claude(capsys, specs, "--write").code == 0
    whole = claude.read_bytes()
    outside = tmp_path / "specs"
    if why == "no AGENTS.md":
        (specs / "AGENTS.md").rename(outside)
    else:
        specs.rename(outside)
        try:
            specs.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            pytest.skip(f"no folder symlink here ({type(error).__name__}): counted")
    status = cli(capsys, "status", specs)
    (said,) = import_lines(status)
    assert said.startswith(f"rules import: missing in {claude}: the specs folder "), (
        said
    )
    assert ("AGENTS.md" if why == "no AGENTS.md" else "link") in said, said
    assert (status.code, status.lines[-1]) == (1, "status: 1 left"), status.out
    current = parent_claude(capsys, specs, "--write")
    assert import_lines(current) == [said], current.out
    assert claude.read_bytes() == whole
    claude.unlink()
    created = parent_claude(capsys, specs, "--write")
    assert (created.code, import_lines(created)) == (0, [said]), created.out
    assert "workspace-import" not in claude.read_text(encoding="utf-8")
    if why == "no AGENTS.md":
        outside.rename(specs / "AGENTS.md")
    else:
        specs.unlink()
        outside.rename(specs)
    assert parent_claude(capsys, specs, "--write").code == 0
    assert claude.read_bytes() == whole
    assert cli(capsys, "status", specs).code == 0


@pytest.mark.parametrize("instead", ["a dangling link", "a folder"])
def test_the_way_out_works_where_something_else_stands_at_the_rules_files_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], instead: str
) -> None:
    """team-project-collaboration#TC-127, the specs folder's `AGENTS.md` is a link to nothing or a
    folder, and no commit is to give it back: service-index writes it only once that is gone and
    a service is cloned, which the reason says. Followed, `status` says present."""
    workspace_folder, specs = specs_team(tmp_path)
    rules = specs / "AGENTS.md"
    rules.unlink()
    if instead == "a folder":
        rules.mkdir()
    else:
        try:
            rules.symlink_to(specs / "gone.md")
        except OSError as error:
            pytest.skip(f"no symlink here ({type(error).__name__}): counted")
    (said,) = import_lines(parent_claude(capsys, specs, "--write"))
    assert "a link or a folder of that name" in said and "a service cloned" in said, (
        said
    )
    where = ("--workspace", str(workspace_folder), "--tracked-location", str(specs))

    def index() -> int:
        return run_cli(capsys, "service-index", *where, "--write").code

    repository(workspace_folder / "orders", origin=url("orders"), commit=True)
    assert index() == 2
    if instead == "a folder":
        rules.rmdir()
    else:
        rules.unlink()
    shutil.move(workspace_folder / "orders", tmp_path / "orders")
    assert index() == 2
    shutil.move(tmp_path / "orders", workspace_folder / "orders")
    assert index() == 0
    assert parent_claude(capsys, specs, "--write").code == 0
    claude = workspace_folder / "CLAUDE.md"
    now = import_lines(cli(capsys, "status", specs))
    assert now == [f"rules import: present in {claude}"]


def test_status_names_a_team_block_that_is_not_current_until_parent_claude_writes_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-128: the workspace folder's `CLAUDE.md` holds the block
    of an older map, one service fewer. `status` says it is not current and counts it as left;
    after `parent-claude --write` it holds the current block and `status` says so."""
    workspace_folder, specs = specs_team(tmp_path, services=("orders",))
    for name in SERVICES:
        repository(workspace_folder / name, origin=url(name))
    assert (
        run_cli(
            capsys, "team-project", "parent-claude", "--project", str(specs), "--write"
        ).code
        == 0
    )
    write(
        specs / ".ai" / "team-map.md",
        map_text([(name, url(name)) for name in SERVICES], SPECS_LOCATION),
    )
    git(specs, "commit", "-q", "-am", "billing joins")
    older = cli(capsys, "status", specs)
    assert any(
        line.startswith("team block: not current in ") for line in older.lines
    ), older.out
    assert older.lines[-1] == "status: 1 left", older.out
    assert older.code == 1, older.out
    run = run_cli(
        capsys, "team-project", "parent-claude", "--project", str(specs), "--write"
    )
    assert run.code == 0, run.out
    assert "Services: orders, billing" in team_block_body(workspace_folder)
    current = cli(capsys, "status", specs)
    assert f"team block: current in {workspace_folder / 'CLAUDE.md'}" in current.lines
    assert current.code == 0, current.out


def published_team(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> tuple[Path, Path]:
    """The folder the services sit in and the team project of `layout`, all committed, its team block
    current, with orders cloned and billing not."""
    if layout == "specs":
        folder, project = specs_team(root)
        assert parent_claude(capsys, project, "--write").code == 0
    else:
        project = team(root, [(name, url(name)) for name in SERVICES])
        folder = with_team_block(project, *SERVICES)
        git(project, "add", "-A")
        git(project, "commit", "-q", "-m", "team files")
    repository(folder / "orders", origin=url("orders"))
    return folder, project


def worktree_of(project: Path, folder: Path) -> Path:
    git(project, "worktree", "add", "-q", "-b", folder.name, str(folder))
    return folder


@pytest.mark.parametrize("inside", [True, False], ids=["in it", "elsewhere"])
@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_status_from_a_linked_worktree_finds_the_services_of_the_main_checkout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str, inside: bool
) -> None:
    """A session can stand in a worktree of the team project, which has no service in it or beside it.
    The control is the answer from the main checkout, which is the same to the last line."""
    folder, project = published_team(tmp_path.resolve(), capsys, layout)
    held = project / ".claude" / "worktrees" if inside else tmp_path / "elsewhere"
    change = worktree_of(project, held / "change")
    control = cli(capsys, "status", project)
    run = cli(capsys, "status", change)
    assert f"services in {folder}:" in run.lines, run.out
    assert {"orders: present", "billing: missing"} <= set(run.lines), run.out
    assert f"clone plan, to run in {folder}:" in run.lines, run.out
    assert f"team block: current in {folder / 'CLAUDE.md'}" in run.lines, run.out
    assert (run.code, run.lines) == (control.code, control.lines)


def test_a_worktree_with_another_map_lists_its_own_services_and_leaves_the_team_block_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team block of the folder the services sit in is written from the main checkout's map."""
    folder, specs = published_team(tmp_path.resolve(), capsys, "specs")
    change = worktree_of(specs, specs / ".ai" / "tmp" / "change")
    rows = [(name, url(name)) for name in (*SERVICES, "web")]
    write(change / ".ai" / "team-map.md", map_text(rows, SPECS_LOCATION))
    run = cli(capsys, "status", change)
    assert "web: missing" in run.lines, run.out
    assert f"team block: current in {folder / 'CLAUDE.md'}" in run.lines, run.out


def test_parent_claude_from_a_linked_worktree_writes_the_file_that_status_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder, specs = published_team(tmp_path.resolve(), capsys, "specs")
    change = worktree_of(specs, specs / ".claude" / "worktrees" / "change")
    claude = folder / "CLAUDE.md"
    written = claude.read_bytes()
    claude.unlink()
    named = cli(capsys, "status", change)
    assert any(
        line.startswith(f"team block: not current in {claude}; parent-claude --write")
        for line in named.lines
    ), named.out
    before = snapshot(specs)
    assert parent_claude(capsys, change, "--write").code == 0
    assert (claude.read_bytes(), snapshot(specs)) == (written, before)
    assert f"team block: current in {claude}" in cli(capsys, "status", change).lines


def test_a_worktree_names_the_declaration_that_is_not_read_at_the_main_checkout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A monorepo with a repository in it, such as a submodule, and no committed list of its folders.
    The folder of that repository is empty in the worktree, so only the main checkout shows it."""
    root = tmp_path.resolve()
    project = team(root, [("orders", "-"), ("web", "-")])
    write(project / "package.json", '{"name": "team", "workspaces": ["web"]}\n')
    write(project / "web" / "package.json", '{"name": "web"}\n')
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "team files")
    repository(project / "orders", commit=True)
    change = worktree_of(project, root / "change")
    control = cli(capsys, "status", project)
    assert control.lines[0].startswith("not read: package.json: orders is"), control.out
    run = cli(capsys, "status", change)
    assert (run.code, run.lines) == (control.code, control.lines)


def test_a_main_checkout_from_before_the_map_is_named_with_the_way_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The worktree has the map, so a line on a missing one must say which folder it means."""
    folder, specs = published_team(tmp_path.resolve(), capsys, "specs")
    change = worktree_of(specs, specs / ".claude" / "worktrees" / "change")
    git(specs, "rm", "-q", "-r", ".ai")
    told = f"the main checkout, {specs}, has no team map that reads (.ai/team-map.md: no team-map block"
    run = cli(capsys, "status", change)
    assert run.code == 2 and "orders: present" in run.lines, run.out
    line = next(line for line in run.lines if line.startswith("team block:"))
    assert told in line, run.out
    assert line.endswith("; bring it to the default branch and ask again"), run.out
    shown = parent_claude(capsys, change, "--write")
    assert shown.code == 2 and told in shown.lines[0], shown.out
    assert "bring it to the default branch" in shown.lines[0], shown.out
    git(specs, "reset", "-q", "--hard")
    assert cli(capsys, "status", change).code == 1  # billing is not cloned
    assert (
        f"team block: current in {folder / 'CLAUDE.md'}"
        in cli(capsys, "status", change).lines
    )


@pytest.mark.parametrize("kind", ["a git folder kept apart", "a submodule"])
def test_a_worktree_without_a_main_checkout_that_git_names_stands_for_itself(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    root = tmp_path.resolve()
    _, specs = specs_team(root)
    around = root / "around"
    if kind == "a submodule":
        repository(around, commit=True)
        allowed = ("-c", "protocol.file.allow=always")
        git(around, *allowed, "submodule", "--quiet", "add", str(specs), "specs")
    else:
        around.mkdir()
        apart = ("--separate-git-dir", str(root / "store"))
        git(around, "clone", "-q", "--no-local", *apart, str(specs), "specs")
    change = worktree_of(around / "specs", around / "change")
    repository(around / "orders", origin=url("orders"))
    run = cli(capsys, "status", change)
    assert run.code == 1, run.out
    assert f"services in {around}:" in run.lines, run.out
    assert {"orders: present", "billing: missing"} <= set(run.lines), run.out
    assert parent_claude(capsys, change, "--write").code == 0
    run = cli(capsys, "status", change)
    assert f"team block: current in {around / 'CLAUDE.md'}" in run.lines, run.out


def test_a_worktree_whose_repository_was_moved_could_not_be_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """git fails there, which says nothing about a main checkout: no folder is guessed for the
    services, and no file is written beside the worktree."""
    root = tmp_path.resolve()
    folder, specs = specs_team(root)
    beside = root / "changes"
    beside.mkdir()
    change = worktree_of(specs, beside / "change")
    assert cli(capsys, "status", change).code == 1  # positive precondition
    folder.rename(root / "ws renamed")
    run = cli(capsys, "status", change)
    assert (run.code, run.lines[-1]) == (2, "status: could not measure"), run.out
    assert "missing" not in run.out and "git clone" not in run.out, run.out
    run = parent_claude(capsys, change, "--write")
    assert run.code == 2 and "could not measure; nothing written" in run.out, run.out
    assert [path.name for path in beside.iterdir()] == ["change"]


def test_a_root_that_declares_folders_is_no_monorepo_for_status_from_a_worktree_either(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The map has no clone URL, so only the repositories in the main checkout tell the team project
    from a monorepo. The control is a monorepo, whose worktree has a `CLAUDE.md` of its own."""
    root = tmp_path.resolve()
    project = team(root, [("orders", "-")])
    write(project / "package.json", '{"name": "team", "workspaces": ["tools/*"]}\n')
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "team files")
    repository(project / "orders", origin=url("orders"))
    change = worktree_of(project, root / "change")
    for asked in (project, change):
        run = cli(capsys, "status", asked)
        assert f"services in {project}:" in run.lines, run.out
        assert "orders: present" in run.lines, run.out
    shop = written_shop(root, capsys)
    git(shop, "add", "-A")
    git(shop, "commit", "-q", "-m", "team files")
    beside = worktree_of(shop, root / "shop-change")
    run = cli(capsys, "status", beside)
    assert run.lines[-2:] == [
        f"team block: current in {beside / 'CLAUDE.md'}",
        "status: ready",
    ], run.out
    assert "services in" not in run.out, run.out


# The two forms of a `CLAUDE.md` linked to its `AGENTS.md` that the scaffold keeps.
LINK_KINDS = ("symlink", "hard link")


def linked_claude(workspace_folder: Path, kind: str) -> Path:
    """The workspace folder's `CLAUDE.md` made a link of `kind` to its `AGENTS.md`, a form the
    scaffold keeps: a symlink, or a hard link, the one file under two names; returns
    `AGENTS.md`. Skipped, and counted, where the system makes no such link."""
    agents = workspace_folder / "AGENTS.md"
    write(agents, "# AGENTS.md\n\nThe workspace's own line.\n")
    claude = workspace_folder / "CLAUDE.md"
    try:
        if kind == "symlink":
            claude.symlink_to("AGENTS.md")
        else:
            os.link(agents, claude)
    except OSError as error:
        pytest.skip(f"no file {kind} here ({type(error).__name__}): counted")
    assert os.path.samefile(claude, agents)  # positive precondition: one file
    return agents


@pytest.mark.parametrize("kind", LINK_KINDS)
def test_parent_claude_never_writes_through_a_claude_md_that_is_a_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """team-project-collaboration#TC-127, its runs on a link: in the specs layout the workspace
    folder's `CLAUDE.md` is a link to its `AGENTS.md`, a symlink and then a hard link.
    `parent-claude --write` refuses with exit 2, and so does the run that only shows;
    `AGENTS.md` is byte for byte as it was and the link is still a link."""
    workspace_folder, specs = specs_team(tmp_path)
    agents = linked_claude(workspace_folder, kind)
    before = agents.read_bytes()
    for flags in ((), ("--write",)):
        run = run_cli(
            capsys, "team-project", "parent-claude", "--project", str(specs), *flags
        )
        assert run.code == 2, (flags, run.out)
        assert run.lines[-1] == "parent-claude: refused; nothing written", run.out
        assert agents.read_bytes() == before, flags
        assert os.path.samefile(workspace_folder / "CLAUDE.md", agents), flags


@pytest.mark.parametrize("kind", LINK_KINDS)
def test_status_names_a_claude_md_that_is_a_link_as_left_with_its_fix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """team-project-collaboration#TC-198: in the specs layout, with every service present and
    the release a match, the workspace folder's `CLAUDE.md` is a link to its `AGENTS.md`, a
    symlink and then a hard link. `status` says `team block: not current`, with the reason (a
    link) and the fix, and counts it as the one thing left: exit 1, never 2. That line reports
    the file, so no `rules import:` line follows it (CH-50). In the parent layout, where the file
    is committed, the line also says that the lead writes it."""
    workspace_folder, specs = specs_team(tmp_path)
    for name in SERVICES:
        repository(workspace_folder / name, origin=url(name))
    linked_claude(workspace_folder, kind)
    run = cli(capsys, "status", specs)
    said = [line for line in run.lines if line.startswith("team block: ")]
    assert len(said) == 1, run.out
    assert said[0].startswith("team block: not current"), said
    assert "link" in said[0] and "a file of its own" in said[0], said
    assert import_lines(run) == [], run.out
    assert run.lines[-1] == "status: 1 left", run.out
    assert run.code == 1, run.out
    parent = ready_team(tmp_path / "parent")
    (parent / "CLAUDE.md").unlink(missing_ok=True)
    linked_claude(parent, kind)
    (line,) = [x for x in cli(capsys, "status", parent).lines if "team block: " in x]
    assert (
        "a file of its own, then service-index --write writes it; the team lead" in line
    )


def test_write_is_refused_for_an_action_that_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-127's flag: `--write` belongs to `parent-claude` alone, so
    `status --write` stops with exit 2 rather than reading as a write."""
    project = ready_team(tmp_path)
    run = run_cli(
        capsys, "team-project", "status", "--project", str(project), "--write"
    )
    assert run.code == 2, run.out
    assert "--write applies to parent-claude only" in run.out


def written_shop(root: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """A monorepo team project: a repository whose `package.json` declares `apps/*`, its one
    service folder `apps/web` tracked, its team kit file at the installed release, and its map
    and team block written by `service-index --write`."""
    shop = repository(root / "shop")
    write(shop / "package.json", '{"name": "shop", "workspaces": ["apps/*"]}\n')
    write(shop / "apps" / "web" / "package.json", '{"name": "web"}\n')
    write(shop / ".ai" / "team-kit.toml", kit_text(own_release()))
    git(shop, "add", "-A")
    run = run_cli(
        capsys,
        "service-index",
        "--workspace",
        str(shop),
        "--tracked-location",
        str(shop),
        "--write",
    )
    assert run.code == 0, run.out
    return shop


def test_preflight_counts_a_monorepos_service_folders_as_its_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-99, a monorepo whose service folders `orders` and `billing`
    stand at its top, named in `.ai/service-folders.txt`: their files are the team project's own,
    so its first push is not refused. The control: a repository inside it, `tools`, is."""
    shop = repository(tmp_path / "shop")
    write(shop / ".ai" / "service-folders.txt", "orders\nbilling\n")
    for name in SERVICES:
        write(shop / name / "package.json", f'{{"name": "{name}"}}\n')
    git(shop, "add", "-A")
    folder = str(shop)
    where = ("--workspace", folder, "--tracked-location", folder)
    assert run_cli(capsys, "service-index", *where, "--write").code == 0
    run = cli(capsys, "preflight", shop)
    assert {f"{name}/package.json" for name in SERVICES} <= set(listed(run)), run.out
    assert (run.code, refused(run)) == (0, []), run.out
    repository(shop / "tools", commit=True)
    nested = cli(capsys, "preflight", shop)
    assert in_a_service("tools/", "tools") in nested.lines, nested.out
    assert nested.code == 1, nested.out


@pytest.mark.parametrize("clone", [url("orders"), "-"], ids=["with", "without"])
def test_a_row_with_a_clone_url_names_a_repository_where_the_root_reads_as_a_monorepo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], clone: str
) -> None:
    """team-project-collaboration#TC-179, a team project whose own `package.json` declares
    `workspaces` and that has no service cloned, which reads as a monorepo: a row with a clone
    URL names a repository of its own, and a file under that folder is refused. The control: a
    row without one, as service-index writes it in a monorepo."""
    project = team(tmp_path, [("orders", clone)])
    write(project / "package.json", '{"name": "team", "workspaces": ["orders"]}\n')
    write(project / "orders" / "main.py", "print('orders')\n")
    git(project, "add", "-f", "package.json", "orders/main.py")
    assert team_project.is_monorepo(project)  # positive precondition
    run = cli(capsys, "preflight", project)
    assert refused(run) == (
        []
        if clone == "-"
        else [
            "refused: orders/main.py: a file under the service folder orders; the team map "
            "gives that service a clone URL: write - there if the folder is part of this "
            f"repository; if not,{STAYS_HERE.removeprefix(';')}"
        ]
    ), run.out


def test_the_way_out_of_a_clone_url_in_a_monorepos_map_works(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-179, a monorepo whose map holds a clone URL for a folder of its
    own: the refusal says so and how to go on. Followed, `service-index --write` keeps the `-`, and
    nothing is refused."""
    shop = repository(tmp_path / "shop")
    write(shop / ".ai" / "service-folders.txt", "orders\nbilling\n")
    for name in SERVICES:
        write(shop / name / "package.json", f'{{"name": "{name}"}}\n')
    git(shop, "add", "-A")
    where = ("--workspace", str(shop), "--tracked-location", str(shop), "--write")
    assert run_cli(capsys, "service-index", *where).code == 0
    team_map = shop / ".ai" / "team-map.md"
    written = team_map.read_text(encoding="utf-8")
    (row,) = [x for x in written.splitlines() if x.startswith("| orders | ")]
    assert row.endswith("| - |"), row  # positive precondition
    write(team_map, written.replace(row, f"{row.removesuffix('- |')}{url('orders')} |"))
    (said,) = refused(cli(capsys, "preflight", shop))
    assert said.startswith(
        "refused: orders/package.json: a file under the service folder orders; "
    ), said
    assert "clone URL" in said and "write - there" in said, said
    write(team_map, written)
    assert run_cli(capsys, "service-index", *where).code == 0
    assert row in team_map.read_text(encoding="utf-8").splitlines()
    run = cli(capsys, "preflight", shop)
    assert (run.code, refused(run)) == (0, []), run.out


@pytest.mark.parametrize("clone", ["-", url("web")], ids=["without", "with"])
def test_a_folder_of_this_repository_that_no_tracked_list_names_is_not_told_to_leave_git(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], clone: str
) -> None:
    """team-project-collaboration#TC-179, a repository whose list of service folders lies there and git
    does not track it, or that has none: its own code is refused as a service's. The way out is taken as
    it is printed, with a clone URL in the map in two steps, and no commit is made again."""
    project = team(tmp_path, [("web", clone)])
    write(project / "web" / "main.py", "print('web')\n")
    git(project, "add", "-f", "web/main.py")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "the code")
    held = in_a_mapped_folder("web/main.py", "web", sent_by(project, "HEAD"))
    for listed_here in (False, True):
        if listed_here:
            write(project / ".ai" / "service-folders.txt", "web\n")
        run = cli(capsys, "preflight", project)
        assert held in refused(run), run.out
        assert not any(x.startswith("way out: ") for x in run.lines), run.out
    git(project, "add", ".ai/service-folders.txt")
    run = cli(capsys, "preflight", project)
    if clone != "-":
        assert run.code == 1 and all("write - there" in x for x in refused(run)), (
            run.out
        )
        write(project / ".ai" / "team-map.md", map_text([("web", "-")]))
        run = cli(capsys, "preflight", project)
    assert (run.code, refused(run)) == (0, []), run.out


def test_status_in_a_monorepo_prints_only_the_release_and_the_team_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-126: a monorepo team project, its map and its root
    `CLAUDE.md` written by service-index. `status` prints the release and the team-block lines
    only, no service list and no clone plan, and is ready; once the team moves to another release
    the block, now of another text, is not compared, and once the block is taken out of
    `CLAUDE.md` it says so with service-index as its fix. The control: a parent-layout team
    project whose root `package.json` declares no workspace, its one service not cloned yet,
    still lists its services and its clone plan, and so it does when that `package.json`
    declares workspaces but git does not track it (CH-34)."""
    shop = written_shop(tmp_path, capsys)
    run = cli(capsys, "status", shop)
    assert run.code == 0, run.out
    assert run.lines == [
        f"release: match: installed {own_release()}, team {own_release()}",
        "packs: core",
        f"team block: current in {shop / 'CLAUDE.md'}",
        "status: ready",
    ], run.out
    kit_file = shop / ".ai" / "team-kit.toml"
    same = kit_file.read_text(encoding="utf-8")
    write(kit_file, kit_text("99.0.0"))
    ahead = cli(capsys, "status", shop)
    assert ahead.lines[-2].startswith("team block: not compared: "), ahead.out
    assert (ahead.lines[-1], ahead.code) == ("status: 1 left", 1), ahead.out
    write(kit_file, same)
    write(shop / "CLAUDE.md", "# CLAUDE.md\n@AGENTS.md\n")
    stale = cli(capsys, "status", shop)
    assert stale.code == 1, stale.out
    assert stale.lines[-2:] == [
        f"team block: not current in {shop / 'CLAUDE.md'}; service-index --write writes it; "
        "the team lead runs it and commits the file, and members pull",
        "status: 1 left",
    ], stale.out
    project = team(tmp_path / "parent", [("orders", url("orders"))])
    for text in (
        '{"name": "tools"}\n',
        # A member's own package.json declaring workspaces, which git does not track (CH-34).
        '{"name": "tools", "workspaces": ["apps/*"]}\n',
    ):
        write(project / "package.json", text)
        control = cli(capsys, "status", project)
        assert control.code == 1, control.out
        assert f"services in {project}:" in control.lines, control.out
        assert "orders: missing" in control.lines, control.out
        clone = shlex.join([*CLONE, url("orders"), "orders"])
        assert clone in control.lines, control.out


@pytest.mark.parametrize("folders", ["at the top", "below apps"])
def test_a_repository_inside_a_monorepo_is_named_by_status_and_before_preflights_refusals(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], folders: str
) -> None:
    """team-project-collaboration#TC-126, team-project-collaboration#TC-99, a monorepo that
    declares its service folders in `package.json`, at its top or below `apps`, its map committed
    and no list of service folders: once a member's own clone sits in it, `status` and `preflight`
    print one line that names the declaration, that clone and the list to commit, `preflight` before
    its refusals of the services' files. The line followed, both are as before the clone. The
    controls, with no such line: no clone, and a team project beside whose services, repositories
    with a clone URL each, its own `package.json` declares them."""
    names = [f"apps/{x}" for x in SERVICES] if folders == "below apps" else SERVICES
    shop = repository(tmp_path / "shop")
    write(shop / "package.json", json.dumps({"name": "shop", "workspaces": [*names]}))
    for name in names:
        write(shop / name / "package.json", f'{{"name": "{name.split("/")[-1]}"}}\n')
    write(shop / ".ai" / "team-kit.toml", kit_text(own_release()))
    git(shop, "add", "-A")
    where = ("--workspace", str(shop), "--tracked-location", str(shop), "--write")
    assert run_cli(capsys, "service-index", *where).code == 0
    git(shop, "add", "-A")
    git(shop, "commit", "-q", "-m", "the team map")
    before = {action: cli(capsys, action, shop) for action in ("status", "preflight")}
    assert [run.code for run in before.values()] == [0, 0], before
    assert not any("\nnot read: " in f"\n{run.out}" for run in before.values()), before
    repository(shop / "tools", commit=True)
    write(shop / ".git" / "info" / "exclude", "/tools/\n")
    status, preflight = (cli(capsys, action, shop) for action in before)
    unread = [x for x in status.lines if x.startswith("not read: package.json: tools ")]
    assert len(unread) == 1 and ".ai/service-folders.txt" in unread[0], status.out
    assert status.lines[0] == unread[0], status.out
    held = {
        f"refused: {name}/package.json: a file under the service folder {name}"
        f"{sent_by(shop, 'HEAD')}; if the folder is part of this repository, do what the line not "
        f"read: above says; if not,{STAYS_HERE.removeprefix(';')}"
        for name in names
    }
    assert held <= set(refused(preflight)), preflight.out
    at = preflight.lines.index(unread[0])
    assert preflight.lines[at + 1 : -1] == refused(preflight), preflight.out
    write(shop / ".ai" / "service-folders.txt", "".join(f"{x}\n" for x in names))
    git(shop, "add", ".ai/service-folders.txt")
    after = [cli(capsys, action, shop) for action in before]
    assert [run.code for run in after] == [0, 0], after
    assert not any("\nnot read: " in f"\n{run.out}" for run in after), after
    (tmp_path / "parent").mkdir()
    project = with_team_block(set_up(tmp_path / "parent", capsys), *SERVICES)
    write(project / "package.json", json.dumps({"workspaces": [*SERVICES]}))
    git(project, "add", "package.json")
    parent = [cli(capsys, action, project) for action in before]
    assert [run.code for run in parent] == [0, 0], parent
    assert not any("\nnot read: " in f"\n{run.out}" for run in parent), parent


def test_status_lists_only_the_other_repository_of_a_monorepo_whose_map_names_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-126, a monorepo whose map also has a row for a repository of
    its own, `legacy`, with a clone URL: `status` lists that service with its clone command and the
    team block, and not the project's own `apps/web`. Once cloned as the plan says, `legacy` is
    present, `apps/web` is still no service of its own, and `status` and `preflight` name the list
    of service folders to commit."""
    shop = written_shop(tmp_path, capsys)
    team_map = shop / ".ai" / "team-map.md"
    written = team_map.read_text(encoding="utf-8")
    (row,) = [x for x in written.splitlines() if x.startswith("| apps/web | ")]
    legacy = f"| legacy | - | - | - | - | - | - | {url('legacy')} |"
    write(team_map, written.replace(row, f"{row}\n{legacy}"))
    where = ("--workspace", str(shop), "--tracked-location", str(shop), "--write")
    assert run_cli(capsys, "service-index", *where).code == 0
    assert legacy in team_map.read_text(encoding="utf-8").splitlines()
    git(shop, "add", "-A")
    git(shop, "commit", "-q", "-m", "the team map")
    release = [
        f"release: match: installed {own_release()}, team {own_release()}",
        "packs: core",
        f"services in {shop}:",
    ]
    block = f"team block: current in {shop / 'CLAUDE.md'}"
    run = cli(capsys, "status", shop)
    room = (
        "room: not known for legacy: the team map holds no length of a longest path; the team "
        "lead's next write of the map records it"
    )
    assert run.lines == [
        *release,
        "legacy: missing",
        *([room] if os.name == "nt" else []),
        f"clone plan, to run in {shop}:",
        shlex.join([*CLONE, url("legacy"), "legacy"]),
        block,
        "status: 1 left",
    ], run.out
    repository(shop / "legacy", origin=url("legacy"), commit=True)
    cloned = cli(capsys, "status", shop)
    unread = cloned.lines[0]
    assert unread.startswith("not read: package.json: legacy "), cloned.out
    assert cloned.lines[1:] == [*release, "legacy: present", block, "status: ready"], (
        cloned.out
    )
    assert unread in cli(capsys, "preflight", shop).lines


# --- preflight: keys, tokens and names (team-progress-and-docs, Task 6) ----------------------

# A made-up value of each form, one of `test_secret_forms.py`, joined there from parts at run time.
TOKEN = _ONE_EACH["GitHub token"]
HOLDS_A_TOKEN = "holds a GitHub token"
# What a refusal for a form adds: nothing skips a finding, so a text says it another way.
HINT = "; a placeholder is written <your token>, which passes"
# What `preflight` must refuse a content for: the value, and the reason with its article.
VALUES = {
    **{
        f"holds {'an' if form[0] in 'An' else 'a'} {form}": value
        for form, value in _ONE_EACH.items()
    },
    "holds an http or https URL with user information, or a URL with a password": (
        "https://u:pw-of-no-use@example.test/x.git"
    ),
    # Built from parts: the repository's hygiene scan refuses a home path in a tracked file.
    "holds an absolute home path": "/" + "Users" + "/some-person/repo",
}
# The two reasons that are no form.
OTHER_REASONS = [reason for reason in VALUES if not reason.endswith(tuple(_ONE_EACH))]


def hint(reason: str) -> str:
    """What a refusal for `reason` ends with."""
    for said in (holds_a_url("a"), holds_a_home("a")):
        if said.startswith(f"refused: a:1: {reason}; "):
            return said.removeprefix(f"refused: a:1: {reason}")
    if reason == "holds a private key block":
        return f"{HINT} in the place of the whole block, its BEGIN and END lines too"
    return HINT


def holds_a_token(path: str, line: int = 1, place: str = "") -> str:
    return f"refused: {path}:{line}: {HOLDS_A_TOKEN}{place}{HINT}"


def page(line_7: str) -> str:
    """A doc whose line 7 is `line_7`."""
    return f"# Payments\n\nWho calls it.\n\n## Settings\n\n{line_7}\n\nThe end.\n"


def check(capsys: pytest.CaptureFixture[str], project: Path, *more: str | Path) -> Run:
    """`team-project preflight` on `project` with the further words `more`."""
    words = ("team-project", "preflight", "--project", str(project))
    return run_cli(capsys, *words, *(str(word) for word in more))


def shows(run: Run, value: str) -> bool:
    """Whether the output of `run` shows `value` or the ten characters in its middle."""
    at = len(value) // 2 - 5
    said = run.out + run.err
    return value in said or value[at : at + 10] in said


@pytest.mark.parametrize("reason", list(VALUES))
def test_preflight_names_file_and_line_of_each_kind_of_value_and_never_shows_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], reason: str
) -> None:
    """team-progress-and-docs#TC-55, first as a draft and then in a commit. The control: a harmless
    word in the same place is ready."""
    member = pushed_member(tmp_path)
    write(member / "docs" / "payments.md", page("the value is payments, keep it"))
    clean = check(capsys, member)
    assert (clean.code, refused(clean)) == (0, []), clean.out
    value = VALUES[reason]
    text = page(f"the value is {value} , keep it")
    write(member / "docs" / "payments.md", text)
    draft = check(capsys, member)
    held = f"refused: docs/payments.md:7: {reason}"
    assert (draft.code, refused(draft)) == (1, [held + hint(reason)]), draft.out
    assert not shows(draft, value)
    commit = committed(member, {"docs/payments.md": text})
    run = check(capsys, member)
    held += sent_by(member, commit) + hint(reason)
    assert (run.code, refused(run)) == (1, [held]), run.out
    assert not shows(run, value)


@pytest.mark.parametrize("reason", list(VALUES))
def test_what_a_refusal_says_to_write_in_the_place_of_a_value_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], reason: str
) -> None:
    """The words are taken from the refusal itself and put in the place of the secret: between the
    quotes of the field, before the `@` of the URL, whole and for the password alone. For a home path
    the refusal names no word to put in: a path relative to the project has to pass, as it says."""
    member = pushed_member(tmp_path)
    value = VALUES[reason]
    write(member / "a.md", f"it is {value}\n")
    (said,) = refused(check(capsys, member))
    secrets, told = [value], re.findall(r"<[^<>]*>", said)
    if "private_key" in reason:
        secrets = [value.split('"')[3]]
    elif "URL" in reason:
        secrets = ["u:pw-of-no-use", "pw-of-no-use"]
    elif "home path" in reason:
        assert (
            "; write it relative to the project, or say in words what lies there"
            in said
        )
        told = ["docs/payments.md"]
    assert len(told) == 1, said
    for secret in secrets:
        assert value.count(secret) == 1
        write(member / "a.md", f"it is {value.replace(secret, told[0])}\n")
        run = check(capsys, member)
        assert (run.code, refused(run)) == (0, []), run.out


@pytest.mark.parametrize("push", ["later", "first"])
@pytest.mark.parametrize(
    ("folder", "path", "said"),
    [
        ("orders", "orders/note.md", in_a_mapped_folder),
        ("group/ledger", "group/ledger", in_a_service),
        (".ai/handoffs", ".ai/handoffs/note.md", in_local_only),
    ],
    ids=["a service of the map", "a repository", "a hand-off"],
)
def test_a_file_that_must_stay_here_names_its_commit_and_the_way_out_works(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    push: str,
    folder: str,
    path: str,
    said: Callable[[str, str, str], str],
) -> None:
    """Added in one commit and taken back in the next, so nothing in the index shows it: the refusal
    names the commit and how to make it again. Done as it says, the project is ready."""
    member = pushed_member(tmp_path)
    base = git(member, "rev-parse", "HEAD").strip()
    if push == "first":
        git(member, "remote", "remove", "origin")
    if folder == path:
        repository(member / folder, commit=True)
    else:
        write(member / path, "a note that stays here\n")
    git(member, "add", "-f", path)
    git(member, "commit", "-q", "-m", "added")
    git(member, "rm", "-q", "-r", "--cached", path)
    git(member, "commit", "-q", "-m", "taken back")
    before = check(capsys, member)
    assert said(path, folder, sent_by(member, "HEAD~1")) in refused(before), before.out
    again = any(line.startswith("way out: ") for line in before.lines)
    assert again == (said != in_a_mapped_folder), "that commit may be right as it is"
    git(member, "reset", "-q", "--soft", base)
    committed(member, {".gitignore": f"/{folder}/\n"})
    after = check(capsys, member)
    assert (after.code, refused(after)) == (0, []), after.out


@pytest.mark.parametrize("push", ["later", "first"])
def test_a_file_that_must_stay_here_and_is_only_staged_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], push: str
) -> None:
    """The working copy is gone, so a person who looks for the file finds none. The control: with the
    file there, the refusal does not say so."""
    member = pushed_member(tmp_path)
    if push == "first":
        git(member, "remote", "remove", "origin")
    path, folder = ".ai/handoffs/note.md", ".ai/handoffs"
    write(member / path, "a note that stays here\n")
    git(member, "add", "-f", path)
    assert refused(check(capsys, member)) == [in_local_only(path, folder)]
    (member / path).unlink()
    assert refused(check(capsys, member)) == [in_local_only(path, folder, STAGED)]


def test_a_key_file_that_has_lost_its_first_line_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    member = pushed_member(tmp_path)
    mac = "a7" * 20
    write(member / "a.txt", "private part\nPrivate-" + f"MAC: {mac}\n")
    write(member / "b.txt", "body\n---- END SSH2 " + "PRIVATE KEY ----\n")
    run = check(capsys, member)
    said = "holds a private key block; "
    assert [line.split(said)[0] for line in refused(run)] == [
        "refused: a.txt:2: ",
        "refused: b.txt:2: ",
    ], run.out
    assert run.code == 1 and mac not in run.out, run.out


@pytest.mark.parametrize("line_end", ["\n", "\\n"], ids=["key file", "JSON"])
def test_the_placeholder_takes_the_place_of_a_whole_key_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], line_end: str
) -> None:
    """As its refusal says, for this form alone. The control: between the BEGIN and the END line, where
    the key itself stands, it is refused as before."""
    member = pushed_member(tmp_path)
    begin = _ONE_EACH["private key block"]
    end = begin.replace("BEGIN", "END")
    field = '{{"private' + '_key": "{}"}}'
    around = "{}" if line_end == "\n" else field
    for text, code in (
        (f"{begin}{line_end}<your token>{line_end}{end}{line_end}", 1),
        (f"<your token>{line_end}", 0),
    ):
        write(member / "a.txt", around.format(text))
        run = check(capsys, member)
        assert run.code == code, run.out
        if code:
            (said,) = refused(run)
            assert said.endswith("its BEGIN and END lines too"), said


def test_the_values_of_this_file_hold_every_form() -> None:
    """The surface of the case above in numbers: each form of the kit's list, and two more reasons."""
    assert {form.name for form in FORMS} == set(_ONE_EACH)
    assert len(VALUES) == len(FORMS) + 2 and len(OTHER_REASONS) == 2


def test_preflight_names_the_commit_whose_value_a_later_one_took_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-57: no file holds the value now, and the push would send it. The two
    commits replaced by one without it, the project is ready."""
    member = pushed_member(tmp_path)
    first = committed(member, {"docs/a.md": page(TOKEN)})
    committed(member, {"docs/a.md": page("no value")})
    before = check(capsys, member)
    held = holds_a_token("docs/a.md", 7, sent_by(member, first))
    assert (before.code, refused(before)) == (1, [held]), before.out
    assert any(line.startswith("way out: ") for line in before.lines), before.out
    git(member, "reset", "-q", "--soft", "origin/main")
    git(member, "commit", "-q", "-m", "one change")
    after = check(capsys, member)
    assert (after.code, refused(after)) == (0, []), after.out
    assert not any(line.startswith("way out: ") for line in after.lines), after.out


def test_one_value_in_many_versions_of_a_file_is_one_refusal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The oldest commit that holds it is named, with the line in that version, and the later versions
    that hold it are counted: not the one without it, nor a commit that leaves the file alone. A
    second reason in the same file is a refusal of its own, and so is another file."""
    member = pushed_member(tmp_path)
    committed(member, {"a.md": "nothing yet\n"})
    oldest = committed(member, {"a.md": f"one\n{TOKEN}\n"})
    for number in range(3):
        committed(member, {"a.md": f"{number}\n" * 9 + TOKEN})
    committed(member, {"a.md": "taken out\n", "b.md": "another file\n"})
    second = committed(member, {"a.md": f"\n\n{HOME_LINE}{TOKEN}\n"})
    other = committed(member, {"b.md": f"{TOKEN}\n"})
    committed(member, {"c.md": "a third file\n"})
    run = check(capsys, member)
    assert sorted(refused(run)) == [
        holds_a_token("a.md", 2, sent_by(member, oldest, 4)),
        holds_a_home("a.md", 3, sent_by(member, second)),
        holds_a_token("b.md", 1, sent_by(member, other)),
    ], run.out
    committed(member, {"a.md": f"\n{HOME_LINE}"})
    again = refused(check(capsys, member))
    assert holds_a_home("a.md", 3, sent_by(member, second, 1)) in again, again


def test_the_oldest_commit_is_the_one_below_the_others_whatever_its_date(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A clock that was set back: the commit below has the later date. git lists commits by date where
    nothing else is asked for, here those of two branches that a merge joins."""
    member = pushed_member(tmp_path)
    # Process state: git takes a commit's dates from these variables.
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2026-12-20T10:00:00Z")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-12-20T10:00:00Z")
    oldest = committed(member, {"a.md": f"{TOKEN}\n"})
    git(member, "switch", "-q", "-c", "side")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-12-01T10:00:00Z")
    committed(member, {"a.md": f"side\n{TOKEN}\n"})
    git(member, "switch", "-q", "main")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-12-21T10:00:00Z")
    committed(member, {"b.md": "b\n"})
    git(member, "merge", "-q", "--no-edit", "side")
    run = check(capsys, member)
    held = holds_a_token("a.md", 1, sent_by(member, oldest, 1))
    assert refused(run) == [held], run.out


@pytest.mark.parametrize(
    "copy", ["staged", "not compared", "working", "both", "one content"]
)
def test_a_value_no_commit_holds_names_no_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], copy: str
) -> None:
    """In the index and not in the working copy, the file a person opens shows nothing, so the refusal
    says which copy it is. Where both hold it, the line is that of the working copy. An untouched
    working copy, whose content is the staged one, is not read, and is no reason to say so. One that
    git was told not to compare is read."""
    member = pushed_member(tmp_path)
    write(member / "a.md", f"one\n{TOKEN}\n" if copy != "working" else "clean\n")
    git(member, "add", "a.md")
    if copy == "not compared":
        git(member, "update-index", "--assume-unchanged", "a.md")
    if copy != "one content":
        kept = copy in ("working", "both")
        write(member / "a.md", f"one\ntwo\n{TOKEN}\n" if kept else "clean\n")
    run = check(capsys, member)
    line = 3 if copy in ("working", "both") else 2
    place = STAGED if copy in ("staged", "not compared") else ""
    assert refused(run) == [holds_a_token("a.md", line, place)], run.out


def test_a_value_that_a_merge_or_a_rename_sends_names_that_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A merge commit with a value that neither parent holds, and a commit that renames a file with one:
    the push sends it under both names."""
    member = pushed_member(tmp_path)
    git(member, "switch", "-q", "-c", "side")
    committed(member, {"side.md": "side\n"})
    git(member, "switch", "-q", "main")
    committed(member, {"mine.md": "mine\n"})
    git(member, "merge", "-q", "--no-commit", "--no-ff", "side")
    write(member / "mine.md", f"mine\n{TOKEN}\n")
    git(member, "add", "mine.md")
    git(member, "commit", "-q", "-m", "merged")
    git(member, "mv", "mine.md", "ours.md")
    git(member, "commit", "-q", "-m", "renamed")
    run = check(capsys, member)
    assert refused(run) == [
        holds_a_token("ours.md", 2, sent_by(member, "HEAD")),
        holds_a_token("mine.md", 2, sent_by(member, "HEAD~1")),
    ], run.out


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-32"])
def test_the_line_is_the_one_an_editor_shows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], encoding: str
) -> None:
    """Lines that end in CR LF, below letters whose UTF-16 holds the byte of a line end, and in UTF-8
    behind the place where a long file is cut."""
    member = pushed_member(tmp_path)
    above = "\u010a\u0a0a\u043a\r\n" * 5
    if encoding == "utf-8":
        above += "a line\r\n" * (leak_check._PIECE // 4)  # pyright: ignore[reportPrivateUsage]
    line = above.count("\n") + 1
    text = f"{above}{TOKEN}\r\n{SECRET_LINE}{HOME_LINE}"
    (member / "a.txt").write_bytes(text.encode(encoding))
    assert refused(check(capsys, member)) == [
        holds_a_url("a.txt", line + 1),
        holds_a_home("a.txt", line + 2),
        holds_a_token("a.txt", line),
    ]


def test_the_first_line_of_a_reason_is_named_whatever_pattern_finds_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two patterns find a URL here, and two a machine path. All of it stands there again behind the
    place where a long file is cut."""
    member = pushed_member(tmp_path)
    drive = "D:" + "\\work\\repo\n"
    held = f"a note\nftp://u:p@example.test/x\n{SECRET_LINE}{drive}{HOME_LINE}{TOKEN}\n{TOKEN}\n"
    long = "a line\n" * (leak_check._PIECE // 4)  # pyright: ignore[reportPrivateUsage]
    write(member / "a.txt", held + long + held)
    assert refused(check(capsys, member)) == [
        holds_a_url("a.txt", 2),
        holds_a_home("a.txt", 4),
        holds_a_token("a.txt", 6),
    ]


# --- a name on the list (team-progress-and-docs#TC-156, team-progress-and-docs#TC-157) ---

# A file name for each entry of the kit's list, with its form of upper-case letters.
REFUSED_FILES = [shape.replace("*", "x") for shape in REFUSED_NAMES]


def refused_names(run: Run) -> list[str]:
    """The path of each `refused:` line."""
    return [line.split(": ")[1] for line in refused(run)]


def test_a_file_on_the_list_of_names_is_refused_in_any_commit_until_the_way_out_is_taken(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-156: one file of each name, in the root and in a folder, with harmless
    text, added in commit 1 and deleted in commit 2. Each refusal names the file, commit 1 and an
    example name. Then the two commits are replaced by one that holds the example names instead."""
    member = pushed_member(tmp_path)
    names = [
        f"{folder}{name}" for name in REFUSED_FILES for folder in ("", "apps/web/")
    ]
    first = committed(member, dict.fromkeys(names, "harmless\n"))
    committed(member, dict.fromkeys(names))
    run = check(capsys, member)
    assert run.code == 1, run.out
    assert sorted(refused_names(run)) == sorted(names), run.out
    place = sent_by(member, first)
    for name, line in zip(refused_names(run), refused(run), strict=True):
        assert f"{place}; " in line, line
        assert line.endswith(f" {name.split('/')[-1]}.example"), line
    git(member, "reset", "-q", "--soft", "origin/main")
    committed(member, {f"{name}.example": "harmless\n" for name in names})
    after = check(capsys, member)
    assert (after.code, refused(after)) == (0, []), after.out


def test_an_example_file_and_a_commit_that_only_deletes_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-157. The control: the same `.env`, changed instead of deleted, is
    sent again and refused."""
    files = {f".env.{ending}": "KEY=\n" for ending in EXAMPLE_ENDINGS}
    member = pushed_member(tmp_path, {".env": "KEY=\n"})
    unchanged = check(capsys, member)
    assert (unchanged.code, refused(unchanged)) == (0, []), unchanged.out
    committed(member, {**files, "site.crt": "a certificate\n"})
    committed(member, {".env": None})
    run = check(capsys, member)
    assert (run.code, refused(run)) == (0, []), run.out
    git(member, "reset", "-q", "--hard", "HEAD~1")
    committed(member, {".env": "KEY=no\n"})
    assert refused_names(check(capsys, member)) == [".env"]


@pytest.mark.skipif(
    os.name == "nt", reason="a link needs a right Windows may not grant"
)
def test_only_a_path_with_a_content_is_refused_for_its_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A link is sent with its text and is refused as a file is. A folder and a submodule have no
    content of their own."""
    member = pushed_member(tmp_path)
    committed(member, {".env.d/note.md": "a note\n", "keys/id_rsa/note.md": "a note\n"})
    repository(member / "x.p12", commit=True)
    write(member / ".gitmodules", '[submodule "x"]\n\tpath = x.p12\n\turl = ../x\n')
    git(member, "add", "-A")
    git(member, "commit", "-q", "-m", "a submodule")
    for _ in ("a later push", "a first push, which reads every working copy"):
        clean = check(capsys, member)
        assert (clean.code, refused(clean)) == (0, []), clean.out
        if git(member, "remote"):
            git(member, "remote", "remove", "origin")
    (member / ".env").symlink_to("settings.txt")
    assert refused_names(check(capsys, member)) == [".env"]
    git(member, "add", ".env")
    (member / ".env").unlink()
    (gone,) = refused(check(capsys, member))
    assert f"{STAGED}; " in gone, "a file that is gone has no content"


def test_a_file_refused_for_its_folder_is_refused_for_nothing_else(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It must not be sent whatever it holds and is called: one line for each file, though each holds a
    token, has a name on the list and has a token in its name too."""
    member = pushed_member(tmp_path)
    names = {
        "online/.ai/tmp/.env": "local-only folder",
        "orders/.env": "service folder",
    }
    names |= {name.replace(".env", f"{TOKEN}.md"): why for name, why in names.items()}
    for name, why in names.items():
        write(member / name, f"{TOKEN}\n")
        git(member, "add", "-f", name)
        (line,) = refused(check(capsys, member))
        assert f"a file under the {why} " in line, line
        git(member, "rm", "-q", "-f", name)


# --- the messages, the branch and the text of the pull request ---


@pytest.mark.parametrize("reason", [HOLDS_A_TOKEN, *OTHER_REASONS])
@pytest.mark.parametrize("place", ["message", "title", "text"])
def test_a_message_and_a_pull_request_text_are_judged_as_a_file_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], place: str, reason: str
) -> None:
    """team-progress-and-docs#TC-56. The control: the same run with a harmless word."""
    member = pushed_member(tmp_path)
    beside = tmp_path / "beside"
    texts = {name: beside / f"{name}.txt" for name in ("title", "text")}
    value = VALUES[reason]
    for word in ("payments", value):
        for name, path in texts.items():
            write(path, f"one\ntwo\n{word if name == place else 'three'}\n")
        committed(member, {"a.md": f"{'x' * len(word)}\n"})
        if place == "message":
            git(member, "commit", "-q", "--amend", "-m", "a change", "-m", word)
        run = check(capsys, member, "--text", texts["title"], "--text", texts["text"])
        if word != value:
            assert (run.code, refused(run)) == (0, []), run.out
    where = f"--text {place}.txt:3:"
    if place == "message":
        short = git(member, "rev-parse", "--short", "HEAD").strip()
        where = f"commit {short}: its message"
    assert (run.code, refused(run)) == (
        1,
        [f"refused: {where} {reason}{hint(reason)}"],
    ), run.out
    assert not shows(run, value)
    again = any(line.startswith("way out: ") for line in run.lines)
    assert again == (place == "message"), "only a commit is to be made again"


@pytest.mark.parametrize("encoding", ["ISO-8859-1", "UTF-7", "UTF-16"])
def test_a_message_in_another_encoding_is_read(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    encoding: str,
) -> None:
    """`i18n.commitEncoding`: git keeps the bytes and names the encoding in the commit. UTF-7 writes
    the underscore of a token in another way. A message in UTF-16 cannot be, since git takes no zero
    byte in one, so there the name is wrong, and git reads the bytes as other letters."""
    member = pushed_member(tmp_path)
    git(member, "config", "i18n.commitEncoding", encoding)
    message = tmp_path / "message.txt"
    text = f"caf\u00e9\n\n{TOKEN}\n"
    held = text.encode("utf-8" if encoding == "UTF-16" else encoding)
    if encoding == "UTF-7":
        held = held.replace(b"_", b"+AF8-")
        # Git reads the whole commit in the encoding, and the `+` of a zone would be no UTF-7. The date
        # of a commit is process state, for git alone.
        for role in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{role}_DATE", "2026-12-20T10:00:00-0500")
    message.write_bytes(held)
    git(member, "commit", "-q", "--allow-empty", "-F", str(message))
    if encoding == "UTF-16":
        assert TOKEN not in git(member, "log", "-1", "--format=%B")  # precondition
    run = check(capsys, member)
    short = git(member, "rev-parse", "--short", "HEAD").strip()
    assert refused(run) == [
        f"refused: commit {short}: its message {HOLDS_A_TOKEN}{HINT}"
    ], run.out


# The end of a signed text. Git takes a tag with it for a signed one, whoever made it.
SIGNED = "-----BEGIN PGP SIGNATURE-----\n\nabcd\n-----END PGP SIGNATURE-----\n"


@needs_sh
@pytest.mark.parametrize("reason", [HOLDS_A_TOKEN, *OTHER_REASONS])
def test_the_text_of_a_merged_signed_tag_is_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], reason: str
) -> None:
    """Git copies the whole text of the tag into a header of the merge commit, which no page shows. The
    refusal says how to go back before that merge and which one leaves the text out. Both lines run as
    they are printed: the project is ready, and an edit that no commit holds is still there."""
    member = pushed_member(tmp_path)
    git(member, "switch", "-q", "-c", "side")
    committed(member, {"side.md": "side\n"})
    write(tmp_path / "tag.txt", f"v1\n\n{VALUES[reason]}\n{SIGNED}")
    git(member, "tag", "-a", "v1", "-F", str(tmp_path / "tag.txt"))
    git(member, "switch", "-q", "main")
    committed(member, {"mine.md": "mine\n"})
    git(member, "merge", "-q", "--no-ff", "-m", "take v1", "v1")
    run = check(capsys, member)
    short = git(member, "rev-parse", "--short", "HEAD").strip()
    (said,) = refused(run)
    head = f"refused: commit {short}: its header mergetag {reason}; "
    assert "when it is the last commit of the branch you are on)" in said, said
    assert said.startswith(head) and not shows(run, VALUES[reason]), run.out
    assert run.code == 1 and any(x.startswith("way out: ") for x in run.lines), run.out
    write(member / "mine.md", "mine\nan edit that is not saved in git\n")
    back, merge = re.findall(r"(git (?:reset|merge) .*?)(?:, when|, with)", said)
    in_a_shell(member, back.replace("<commit>", short))
    in_a_shell(member, merge.replace("<tag>", "v1"))
    after = check(capsys, member)
    assert (after.code, refused(after)) == (0, []), after.out
    assert "an edit" in (member / "mine.md").read_text(encoding="utf-8")
    assert (member / "side.md").exists() and git(member, "log", "--merges", "--oneline")


def test_the_text_of_each_of_two_tags_merged_at_once_is_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One merge commit then holds the header twice, and here only the first text holds a value. The
    way out says that the new merge names both tags."""
    member = pushed_member(tmp_path)
    for name, word in (("v1", TOKEN), ("v2", "payments")):
        git(member, "switch", "-q", "-c", f"side-{name}", "main")
        committed(member, {f"{name}.md": "a file\n"})
        write(tmp_path / "tag.txt", f"{name}\n\n{word}\n{SIGNED}")
        git(member, "tag", "-a", name, "-F", str(tmp_path / "tag.txt"))
    git(member, "switch", "-q", "main")
    git(member, "merge", "-q", "--no-ff", "-m", "take both", "v1", "v2")
    raw = git(member, "cat-file", "commit", "HEAD")
    assert raw.count("\nmergetag ") == 2  # positive precondition
    (said,) = refused(check(capsys, member))
    assert f": its header mergetag {HOLDS_A_TOKEN}; " in said, said
    assert said.endswith(
        ", with each tag that merge took in, and solve its conflicts again"
    ), said


# Headers of a commit, each with the name that a refusal gives it. A name is shown only when it is one of
# letters, digits and hyphens: any other can hold a value.
HEADERS = {
    "x-note {}\n more\n": "its header x-note",
    "x-note more\n \n {}\n": "its header x-note",
    "encoding {}\n": "its header encoding",
    f"gpgsig {SIGNED.splitlines()[0]}\n Comment: {{}}\n \n abcd\n": "its header gpgsig",
    "{} more\n": "a header",
    "x_note {}\n": "a header",
}


@pytest.mark.parametrize("header", list(HEADERS))
@pytest.mark.parametrize("push", ["later", "first"])
def test_a_header_of_another_program_is_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], push: str, header: str
) -> None:
    """A tool can write a header of its own into a commit, and git writes two. The control: the same
    header with a harmless word. The commit made again without it, as the refusal says, is ready."""
    member = pushed_member(tmp_path)
    if push == "first":
        git(member, "remote", "remove", "origin")
    committed(member, {"a.md": "a\n"})
    raw = git(member, "cat-file", "commit", "HEAD")

    def tip(more: str) -> str:
        """The short id of a commit with the lines `more` in its head, now the tip."""
        write(tmp_path / "commit", raw.replace("\n\n", f"\n{more}\n", 1))
        made = ("hash-object", "-t", "commit", "-w", "--literally")
        commit = git(member, *made, str(tmp_path / "commit")).strip()
        git(member, "update-ref", "HEAD", commit)
        return git(member, "rev-parse", "--short", "HEAD").strip()

    for value in (TOKEN, "https://u:pw-of-no-use@example.test/x.git"):
        for word in ("payments", value):
            short = tip(header.format(word))
            run = check(capsys, member)
            if word != value:
                assert (run.code, refused(run)) == (0, []), run.out
        reason = HOLDS_A_TOKEN if value == TOKEN else OTHER_REASONS[0]
        assert refused(run) == [
            f"refused: commit {short}: {HEADERS[header]} {reason}; make that commit again without "
            "this header"
        ], run.out
        assert not shows(run, value) and "pw-of-no-use" not in run.out
        tip("")
        after = check(capsys, member)
        assert (after.code, refused(after)) == (0, []), after.out


def test_a_header_of_many_lines_takes_no_more_than_seconds() -> None:
    """A tag's text of 6 MB: 0.1 s. Put together line by line it took 17 s."""
    commit = (
        b"tree 1\nmergetag object 1\n" + b" a line of it\n" * 430_000 + b"\nmessage\n"
    )
    start = time.perf_counter()
    headers = team_project._headers(commit)  # pyright: ignore[reportPrivateUsage]
    assert time.perf_counter() - start < 3
    assert headers["mergetag"].count(b"\na line of it") == 430_000


@pytest.mark.parametrize("push", ["later", "first", "before the first commit"])
def test_the_name_of_the_branch_on_the_host_is_judged_and_never_shown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], push: str
) -> None:
    """team-progress-and-docs#TC-147, team-progress-and-docs#TC-56: `--branch` is the name the push
    gives the branch, and without it the local name is. The local one is not sent when `--branch`
    names another."""
    if push == "before the first commit":
        member = team(tmp_path, [("orders", url("orders"))])
    else:
        member = pushed_member(tmp_path)
    if push == "first":
        git(member, "remote", "remove", "origin")
    named = f"feature/{TOKEN}"
    for harmless in ("feature/online-payment", "sk-learn-2-migration-plan"):
        run = check(capsys, member, "--branch", harmless)
        assert (run.code, refused(run)) == (0, []), run.out
        assert ", the name of the branch on the host, " in run.out
    host = check(capsys, member, "--branch", named)
    (line,) = refused(host)
    assert line.startswith(
        f"refused: the name of the branch on the host {HOLDS_A_TOKEN}"
    ), line
    assert host.code == 1 and not shows(host, TOKEN)
    git(member, "branch", "-m", named)
    local = check(capsys, member)
    (line,) = refused(local)
    assert line.startswith(f"refused: the name of the local branch {HOLDS_A_TOKEN}")
    assert local.code == 1 and not shows(local, TOKEN)
    run = check(capsys, member, "--branch", "feature/online-payment")
    assert (run.code, refused(run)) == (0, []), run.out
    if push == "later":
        # A new branch without a commit, in a project whose other branches were pushed.
        git(member, "checkout", "-q", "--orphan", f"other/{TOKEN}")
        (line,) = refused(check(capsys, member))
        assert line.startswith(f"refused: the name of the local branch {HOLDS_A_TOKEN}")


def test_a_change_of_one_file_is_told_the_verdict_and_not_the_whole_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Agents run the check with `--branch` before each push of a change. A list of all files comes
    first and is long in a monorepo, so a host that cuts a long output would show no verdict. A
    first push sends every file and lists them, and so does a run that names no branch, which the
    publish steps compare with the files of the commit."""
    many = {f"src/one-{at}.py": "x = 1\n" for at in range(600)}
    member = pushed_member(tmp_path, many)
    write(member / "tasks" / "TECH-one-more.md", "one more\n")
    git(member, "add", "-A")
    git(member, "commit", "-q", "-m", "one more task")
    count = len(many) + 3
    change = check(capsys, member, "--branch", "task/one-more")
    assert change.code == 0 and change.lines[-1] == "preflight: ready", change.out
    assert change.lines[0].startswith(f"the project holds {count} files "), change.out
    assert "src/one-" not in change.out and len(change.out) < 6_000, change.out
    write(member / "tasks" / "TECH-one-more.md", f"{TOKEN}\n")
    refusal = check(capsys, member, "--branch", "task/one-more")
    assert refusal.code == 1 and len(refused(refusal)) == 1, refusal.out
    assert len(refusal.out) < 6_000, refusal.out
    write(member / "tasks" / "TECH-one-more.md", "one more\n")
    unnamed = check(capsys, member)
    git(member, "remote", "remove", "origin")
    first = check(capsys, member, "--branch", "main")
    for whole in (unnamed, first):
        assert whole.code == 0, whole.out
        assert whole.lines[0] == f"the first commit would hold {count} files:"
        assert "  src/one-599.py" in whole.lines and "  HEAD" in whole.lines


def test_the_name_on_the_host_is_judged_where_no_local_branch_is_known(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A detached `HEAD` can be pushed to a name. And a name with two forms is refused for both."""
    member = pushed_member(tmp_path)
    git(member, "switch", "-q", "--detach")
    (detached,) = refused(check(capsys, member, "--branch", "feature/payment"))
    key = _ONE_EACH["npm token"]
    run = check(capsys, member, "--branch", f"{TOKEN}/{key}")
    *names, last = refused(run)
    assert last == detached and "detached" in last, run.out
    head = "refused: the name of the branch on the host holds a"
    for said, form in zip(names, ("GitHub token", "n npm token"), strict=True):
        assert said.startswith(f"{head}{'' if form[0] == 'n' else ' '}{form}; "), said


@pytest.mark.parametrize("name", ["", " \n"])
def test_a_branch_name_that_is_empty_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """A shell variable that is not set would else be a check of nothing that reads as ready."""
    run = check(capsys, pushed_member(tmp_path), "--branch", name)
    assert run.code == 2 and "--branch" in run.lines[0], run.out


@pytest.mark.parametrize("name", ["-{}", "a\n{}\nb", "\u043a{}"])
def test_an_odd_branch_name_is_judged_and_breaks_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    member = pushed_member(tmp_path)
    run = check(capsys, member, f"--branch={name.format(TOKEN)}")
    assert run.code == 1 and len(refused(run)) == 1, run.out
    assert not shows(run, TOKEN) and run.err == "", run.err
    free = check(capsys, member, f"--branch={name.format('payments')}")
    assert free.code == 0, free.out


UNREADABLE = ["absent", "a folder", "a FIFO", "not UTF-8", "UTF-16", "a zero byte"]


@pytest.mark.parametrize("kind", UNREADABLE)
def test_a_text_that_cannot_be_read_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """team-progress-and-docs#TC-63, with a value in the project's own file: could not measure wins."""
    member = pushed_member(tmp_path)
    write(member / "a.md", f"{TOKEN}\n")
    path = tmp_path / "title.txt"
    contents = {
        "not UTF-8": b"caf\xe9\n",
        "UTF-16": "a title\n".encode("utf-16"),
        "a zero byte": "a title\n".encode("utf-16-le"),
    }
    if kind == "a folder":
        path.mkdir()
    elif kind == "a FIFO":
        if os.name == "nt":
            pytest.skip("Windows has no FIFO")
        os.mkfifo(path)
    elif kind in contents:
        path.write_bytes(contents[kind])
    run = check(capsys, member, "--text", path)
    assert run.code == 2, run.out
    assert run.lines[0].startswith("title.txt: could not measure: "), run.out
    assert run.lines[1:] == ["preflight: could not measure"], run.out


def test_a_relative_text_path_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """As a relative `--project` is: which folder it starts at is not known here."""
    run = check(capsys, pushed_member(tmp_path), "--text", "title.txt")
    assert run.code == 2 and "--text title.txt is a relative path" in run.out, run.out


def test_a_text_may_be_empty_named_twice_and_lie_in_the_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty one holds nothing. A file of the project is judged as one and as the text, and a file
    named twice is judged once."""
    member = pushed_member(tmp_path)
    write(tmp_path / "empty.txt", "")
    empty = check(capsys, member, "--text", tmp_path / "empty.txt")
    assert (empty.code, refused(empty)) == (0, []), empty.out
    inside = member / "docs" / "title.txt"
    write(inside, f"{TOKEN}\n")
    run = check(capsys, member, "--text", inside, "--text", inside)
    assert refused(run) == [
        holds_a_token("docs/title.txt"),
        holds_a_token("--text docs/title.txt"),
    ], run.out


@pytest.mark.parametrize("flag", ["--branch", "--text"])
@pytest.mark.parametrize("action", ["status", "parent-claude", "where"])
def test_the_flags_of_preflight_are_refused_elsewhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], action: str, flag: str
) -> None:
    """As `--write` is for an action that writes nothing."""
    project = ready_team(tmp_path)
    folder = "--from" if action == "where" else "--project"
    run = run_cli(capsys, "team-project", action, folder, str(project), flag, TOKEN)
    assert run.code == 2, run.out
    assert f"{flag} applies to preflight only" in run.out, run.out
    assert not shows(run, TOKEN)


# --- what the forms let pass, and what the run says of itself ---


def test_a_name_that_begins_like_a_key_passes_and_a_key_after_it_does_not(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-58, and the placeholder that a refusal names."""
    member = pushed_member(tmp_path)
    slug = "sk-learn-2-migration-plan"
    texts = [
        slug,
        "a key begins with `sk-` or `ghp_`",
        "xoxb-your-" + "bot-token-here",
        "pypi-" + "publish-" * 6 + "package",
        "ASIA" + "PACIFICREGIONCODES",
        "TOKEN=<your token>",
    ]
    git(member, "switch", "-q", "-c", slug)
    committed(member, {f"tasks/FEATURE-{slug}.md": "".join(f"{x}\n" for x in texts)})
    title = tmp_path / "title.txt"
    write(title, f"{slug}\n")
    run = check(capsys, member, "--text", title)
    assert (run.code, refused(run)) == (0, []), run.out
    assert f"tasks/FEATURE-{slug}.md" in listed(run), run.out  # shown as it is
    mixed = ("Qz7" + "Wm4") * 4
    write(member / "a.md", f"one\nsk-{mixed}\n")
    write(member / "b.md", f"sk-learn-2-{mixed}\n")
    refusing = check(capsys, member)
    assert (refusing.code, refused(refusing)) == (
        1,
        [
            f"refused: a.md:2: holds a key that begins with sk-{HINT}",
            f"refused: b.md:1: holds a key that begins with sk-{HINT}",
        ],
    ), refusing.out


@pytest.mark.parametrize("answer", ["ready", "refused"])
def test_each_run_says_what_it_looks_for(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], answer: str
) -> None:
    """team-progress-and-docs#TC-60: every form and every refused name of the kit's lists, the endings
    that pass, and that nothing else is looked for. A run that could not measure says none of it."""
    member = pushed_member(tmp_path)
    if answer == "refused":
        write(member / "a.md", f"{TOKEN}\n")
    run = check(capsys, member)
    assert run.lines[-1] == f"preflight: {'1 ' if answer == 'refused' else ''}{answer}"
    (forms,) = (x for x in run.lines if x.startswith("looked for: "))
    (names,) = (x for x in run.lines if x.startswith("refused by name: "))
    assert forms.split(": ")[-1].split(", ") == [form.name for form in FORMS], forms
    listed_names, _, endings = names.removeprefix("refused by name: ").partition("; ")
    assert tuple(listed_names.split(", ")) == REFUSED_NAMES, names
    assert [f".{x}" for x in EXAMPLE_ENDINGS] == [
        word.strip(",")
        for word in endings.split()
        if word.strip(",")[1:] in EXAMPLE_ENDINGS
    ], names
    at = run.lines.index("nothing else is looked for:") + 1
    said = [x for x in run.lines[at:] if x.startswith("- ")]
    assert said == run.lines[at : at + len(said)], "one list"
    assert said[: len(LIMITS)] == [f"- {x}" for x in LIMITS], run.out
    assert len(said) == len(LIMITS) + 5 and all(x.endswith(".") for x in said), run.out
    unread = check(capsys, member, "--text", tmp_path / "absent.txt")
    assert not any(x.startswith("looked for: ") for x in unread.lines), unread.out


def limits(run: Run) -> list[str]:
    """What the run says that it does not find or read, but for the sentences on the forms."""
    known = {f"- {sentence}" for sentence in LIMITS}
    return [x for x in run.lines if x.startswith("- ") and x not in known]


def test_the_limit_on_wide_texts_without_a_mark_is_true(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A URL with a password and a home path in UTF-16 and UTF-32 without a mark. The control: with it
    they are refused."""
    member = pushed_member(tmp_path)
    for mark in (False, True):
        for encoding in ("utf-16", "utf-32"):
            text = SECRET_LINE + HOME_LINE
            held = text.encode(encoding if mark else f"{encoding}-le")
            (member / f"{encoding}.txt").write_bytes(held)
        run = check(capsys, member)
        assert len(refused(run)) == (4 if mark else 0), run.out
    (said,) = (x for x in limits(run) if "UTF-16" in x)
    assert "URL" in said and "home path" in said and "UTF-32" in said, said


def test_the_limit_on_tags_and_authors_is_true(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A tag with a token in its text, a commit with one that only a tag holds, and the author of a
    commit: the check is ready. The control: the same text as the message is refused."""
    member = pushed_member(tmp_path)
    committed(member, {"a.md": "a\n"})
    author = f"--author={TOKEN} <{TOKEN}@example.invalid>"
    git(member, "commit", "-q", "--allow-empty", "-m", "a change", author)
    git(member, "tag", "-a", "v1", "-m", TOKEN)
    git(member, "switch", "-q", "--detach")
    committed(member, {"kept.md": f"{TOKEN}\n"})
    git(member, "tag", "kept")
    git(member, "switch", "-q", "main")
    for _ in ("a later push", "a first push"):
        run = check(capsys, member)
        assert (run.code, refused(run)) == (0, []), run.out
        assert any("only a tag holds" in x and "author" in x for x in limits(run)), (
            run.out
        )
        if git(member, "remote"):
            git(member, "remote", "remove", "origin")
    git(member, "commit", "-q", "--allow-empty", "-m", TOKEN)
    assert check(capsys, member).code == 1


def test_the_limit_on_a_filter_that_stores_another_form_is_true(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A filter in the manner of git-crypt: what git stores, and a push sends, holds no value, and the
    file here does. A first push is refused for it, a later one is not once the file was sent."""
    member = pushed_member(tmp_path)
    write(tmp_path / "hide.py", "import sys\nprint(len(sys.stdin.read()))\n")
    script = (
        f'"{Path(sys.executable).as_posix()}" "{(tmp_path / "hide.py").as_posix()}"'
    )
    git(member, "config", "filter.hide.clean", script)
    committed(member, {".gitattributes": "*.key filter=hide\n"})
    committed(member, {"a.key": f"{TOKEN}\n"})
    assert TOKEN not in git(member, "show", "HEAD:a.key")  # positive precondition
    later = check(capsys, member)
    assert (later.code, refused(later)) == (0, []), later.out
    git(member, "remote", "remove", "origin")
    run = check(capsys, member)
    assert (run.code, refused(run)) == (1, [holds_a_token("a.key")]), run.out
    assert any("filter" in x and "refused" in x for x in limits(run)), run.out


@pytest.mark.parametrize("push", ["later", "first"])
def test_only_a_project_with_a_submodule_is_told_that_its_commits_are_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], push: str
) -> None:
    """A submodule whose one commit holds a token is ready, and the run says why; so it does where only
    an unpushed commit holds the submodule. The control, without one: no such sentence."""
    member = pushed_member(tmp_path)
    if push == "first":
        git(member, "remote", "remove", "origin")
    without = check(capsys, member)
    assert not any("submodule" in x for x in limits(without)), without.out
    committed(repository(member / "proto"), {"a.md": f"{TOKEN}\n"})
    write(member / ".gitmodules", '[submodule "p"]\n\tpath = proto\n\turl = ../p\n')
    git(member, "add", "-A")
    staged = check(capsys, member)
    git(member, "commit", "-q", "-m", "a submodule")
    git(member, "rm", "-q", "--cached", "proto")
    (member / "proto").rename(tmp_path / "proto")
    git(member, "commit", "-q", "-m", "taken out")
    for run in (staged, check(capsys, member)):
        assert (run.code, refused(run)) == (0, []), run.out
        (said,) = (x for x in limits(run) if "submodule" in x)
        assert "commits" in said and "not read" in said, said


def test_a_changed_sentence_on_what_is_not_found_changes_the_run(
    tmp_path: Path,
) -> None:
    """The sentences stand in `secret_forms.py` alone. In a copy of the package one of them is another,
    and the run prints that one."""
    member = pushed_member(tmp_path)
    package = Path(lemmi_ai_kit.__file__).parent
    copy = tmp_path / "copy" / package.name
    shutil.copytree(package, copy, ignore=shutil.ignore_patterns("__pycache__"))
    forms = copy / "secret_forms.py"
    text = forms.read_text(encoding="utf-8")
    old, new = LIMITS[1], "Another sentence stands here."
    assert text.count(old) == 1
    forms.write_text(text.replace(old, new), encoding="utf-8")
    run = subprocess.run(
        [sys.executable, "-B", "-m", package.name, "team-project", "preflight"]
        + ["--project", str(member)],
        cwd=tmp_path,
        env={**c_locale(), "PYTHONPATH": str(copy.parent)},
        capture_output=True,
        text=True,
        check=False,
    )
    lines = run.stdout.splitlines()
    assert run.returncode == 0, run.stdout + run.stderr
    assert f"- {new}" in lines and f"- {old}" not in lines, run.stdout


def test_the_run_counts_the_messages_and_texts_it_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#NFR-05: the texts beside the files, counted, and whose name was read. A
    content that a commit brings back at the same path is one version with the first, and each version
    of a file in a folder is one of the folder too."""
    member = pushed_member(tmp_path)
    for text in ("a\n", "b\n", "a\n"):
        committed(member, {"docs/a.md": text})
    write(tmp_path / "title.txt", "a title\n")
    run = check(capsys, member, "--text", tmp_path / "title.txt")
    said = [
        "read: 0 index copies, 0 working copies, 4 versions of files and folders in the "
        "unpushed commits of HEAD",
        "also read: 3 commit messages, the name of the local branch, 1 text files",
    ]
    assert run.lines[run.lines.index(said[0]) :][:2] == said, run.out
    git(member, "switch", "-q", "--detach")
    run = check(capsys, member)
    assert "also read: 3 commit messages, no branch name, 0 text files" in run.lines
    git(member, "switch", "-q", "main")
    git(member, "remote", "remove", "origin")
    first = "read: 3 index copies, 3 working copies, 7 versions of files and folders on the local "
    assert f"{first}branches" in check(capsys, member).lines


# --- a git-lfs file whose content is not here (team-progress-and-docs#TC-62) ---


def pointer_to(content: bytes) -> str:
    """The text git keeps for a file with `content` that git-lfs manages."""
    digest = hashlib.sha256(content).hexdigest()
    head = "version https://git-lfs.github.com/spec/v1"
    return f"{head}\noid sha256:{digest}\nsize {len(content)}\n"


def store_content(store: Path, content: bytes) -> None:
    """Put `content` where git-lfs keeps it in the folder `store`."""
    digest = hashlib.sha256(content).hexdigest()
    path = store / "objects" / digest[:2] / digest[2:4] / digest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_every_git_lfs_file_without_its_content_is_named_and_nothing_is_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One whose older version is missing, one that is only staged and one that is not tracked yet, with
    a value in a file beside them: could not measure wins. Once the contents are in the store, that
    value and the one that a content holds are refused."""
    member = pushed_member(tmp_path)
    contents = {name: f"{name}\n".encode() for name in ("old", "new", "index", "draft")}
    contents["old"] += TOKEN.encode()
    old = committed(member, {"a.bin": pointer_to(contents["old"])})
    committed(member, {"a.bin": pointer_to(contents["new"])})
    store = member / ".git" / "lfs"
    store_content(store, contents["new"])
    write(member / "b.bin", pointer_to(contents["index"]))
    git(member, "add", "b.bin")
    (member / "b.bin").unlink()
    write(member / "c.bin", pointer_to(contents["draft"]))
    write(member / "a.md", f"{TOKEN}\n")
    run = check(capsys, member)
    assert run.code == 2, run.out
    assert run.lines[:3] == [
        not_here("b.bin", STAGED),
        not_here("c.bin"),
        not_here("a.bin", sent_by(member, old)),
    ], run.out
    assert "git lfs fetch" in run.lines[3], run.out
    assert run.lines[4:] == ["preflight: could not measure"], run.out
    for content in contents.values():
        store_content(store, content)
    after = check(capsys, member)
    assert (after.code, refused(after)) == (
        1,
        [
            holds_a_token("a.md"),
            holds_a_token("a.bin", 2, sent_by(member, old)),
        ],
    ), after.out


def test_a_pointer_of_a_git_lfs_extension_without_its_content_is_not_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An extension adds a line for each content it made on the way. The control: the content is here."""
    member = pushed_member(tmp_path)
    digest = hashlib.sha256(b"before it").hexdigest()
    head, _, rest = pointer_to(b"one").partition("\n")
    pointer = f"{head}\next-0-other sha256:{digest}\next-1-more sha256:{digest}\n{rest}"
    commit = committed(member, {"a.bin": pointer})
    run = check(capsys, member)
    said = not_here("a.bin", sent_by(member, commit))
    assert (run.code, run.lines[0]) == (2, said), run.out
    store_content(member / ".git" / "lfs", b"one")
    assert check(capsys, member).code == 0


def test_a_git_lfs_pointer_is_judged_with_the_content_it_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The push sends both: here a value in a line below the pointer, and one in the content."""
    member = pushed_member(tmp_path)
    store_content(member / ".git" / "lfs", SECRET_LINE.encode())
    write(member / "a.bin", f"{pointer_to(SECRET_LINE.encode())}{TOKEN}\n")
    assert refused(check(capsys, member)) == [
        holds_a_url("a.bin"),
        holds_a_token("a.bin", 4),
    ]


def test_a_git_lfs_file_the_host_already_has_stops_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A clone without the contents (`GIT_LFS_SKIP_SMUDGE`): the pointer is the working copy, and the
    push of another file does not send it. The control: a new version of it is sent."""
    member = pushed_member(tmp_path, {"a.bin": pointer_to(b"one")})
    committed(member, {"b.md": "b\n"})
    run = check(capsys, member)
    assert (run.code, refused(run)) == (0, []), run.out
    committed(member, {"a.bin": pointer_to(b"two")})
    assert check(capsys, member).code == 2


@pytest.mark.parametrize("where", ["outside", "inside", "in a worktree", "empty"])
def test_the_git_lfs_store_is_read_where_lfs_storage_puts_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], where: str
) -> None:
    """`lfs.storage`: an absolute folder, or one that starts at the git folder, which a worktree shares.
    The control: a store in another place than the one it names is not read."""
    member = pushed_member(tmp_path)
    commit = committed(member, {"a.bin": pointer_to(TOKEN.encode())})
    held = holds_a_token("a.bin", 1, sent_by(member, commit))
    stores = {
        "outside": (tmp_path / "big files", str(tmp_path / "big files")),
        "inside": (member / ".git" / "big" / "files", "big/files"),
        "in a worktree": (member / ".git" / "big", "big"),
        "empty": (member / ".git" / "lfs", ""),
    }
    store, setting = stores[where]
    if where == "in a worktree":
        git(member, "worktree", "add", "-q", "-b", "beside", str(tmp_path / "beside"))
    git(member, "config", "lfs.storage", setting)
    asked = tmp_path / "beside" if where == "in a worktree" else member
    store_content(tmp_path / "elsewhere", TOKEN.encode())
    if where != "empty":
        store_content(member / ".git" / "lfs", TOKEN.encode())
    assert check(capsys, asked).code == 2
    store_content(store, TOKEN.encode())
    run = check(capsys, asked)
    assert (run.code, refused(run)) == (1, [held]), run.out


# --- where the check runs, and what it prints ---


@pytest.mark.parametrize("layout", ["parent", "specs", "monorepo"])
def test_preflight_in_a_worktree_judges_the_change_and_not_the_checkout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-progress-and-docs#TC-64: the checkout holds a file with a token that is not committed, the
    worktree one clean commit. The control: the checkout itself is refused."""
    if layout == "parent":
        project = ready_team(tmp_path)
    elif layout == "specs":
        _, project = specs_team(tmp_path)
    else:
        project = written_shop(tmp_path, capsys)
    git(project, "add", "-A")
    git(project, "commit", "-q", "--allow-empty", "-m", "team files")
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(project, "remote", "add", "origin", str(remote))
    git(project, "push", "-q", "origin", "main")
    beside = tmp_path / "beside"
    git(project, "worktree", "add", "-q", "-b", "change", str(beside))
    committed(beside, {"online-payment.md": "# Online payment\n"})
    write(project / "draft.md", f"{TOKEN}\n")
    run = check(capsys, beside)
    assert (run.code, refused(run)) == (0, []), run.out
    control = check(capsys, project)
    assert (control.code, refused(control)) == (
        1,
        [holds_a_token("draft.md")],
    ), control.out


@pytest.mark.parametrize("form", sorted(_ONE_EACH))
def test_a_file_name_that_holds_a_value_is_refused_and_shown_without_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str
) -> None:
    """Rule 4 of the spec: a name is sent too. It stands in the list of files, in a refusal of its own
    and in one for its content, each time with the form's name in the value's place."""
    if sys.platform == "win32" and form == "private_key field in JSON":
        pytest.skip("Windows forbids the quotes in this name")
    value = _ONE_EACH[form]
    member = pushed_member(tmp_path)
    # Git for Windows refuses the long path of some forms without it; elsewhere it changes nothing.
    git(member, "config", "core.longpaths", "true")
    commit = committed(member, {f"docs/{value}/x-{value}.md": HOME_LINE})
    git(member, "mv", f"docs/{value}/x-{value}.md", "docs/plain.md")
    git(member, "commit", "-q", "-m", "renamed")
    write(member / f"{value}.txt", "a draft\n")
    run = check(capsys, member)
    assert not shows(run, value), "the output shows the value"
    assert f"[{form}].txt" in listed(run), run.out
    (reason,) = (x for x, held in VALUES.items() if held == value)
    named = [x for x in refused(run) if f": its name {reason}" in x]
    assert [x.split(": ")[1] for x in named] == [
        f"[{form}].txt",
        f"docs/[{form}]/x-[{form}].md",
    ], run.out
    assert sent_by(member, commit) in named[1], named
    held = f"docs/[{form}]/x-[{form}].md"
    assert holds_a_home(held, 1, sent_by(member, commit)) in refused(run), run.out


def its_name_holds_a_token(path: str, place: str = "") -> str:
    return (
        f"refused: {path}: its name {HOLDS_A_TOKEN}{place}; give it another name, also in the "
        "commits that were not pushed"
    )


def test_the_name_of_a_folder_and_of_a_submodule_is_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The push sends both. A folder's name stands in the path of the file in it, and that file's own
    name holds nothing here; a submodule has no file. The control: other names are ready."""
    member = pushed_member(tmp_path)
    tip = git(member, "rev-parse", "HEAD").strip()
    for name in ("payments", TOKEN):
        committed(member, {f"docs/{name}/plan.md": "a plan\n"})
        entry = f"160000,{tip},mods/{name}"
        git(member, "update-index", "--add", "--cacheinfo", entry)
        git(member, "commit", "-q", "-m", "a submodule")
        run = check(capsys, member)
        if name != TOKEN:
            assert (run.code, refused(run)) == (0, []), run.out
    assert refused(run) == [
        its_name_holds_a_token("mods/[GitHub token]", sent_by(member, "HEAD")),
        its_name_holds_a_token(
            "docs/[GitHub token]/plan.md", sent_by(member, "HEAD~1")
        ),
    ], run.out
    assert run.code == 1 and not shows(run, TOKEN)


@pytest.mark.parametrize(
    "printed",
    ["two branches", "a file that cannot be read", "a git-lfs file", "a text"],
)
def test_a_name_with_a_value_is_shown_without_it_wherever_it_is_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], printed: str
) -> None:
    member = pushed_member(tmp_path)
    more: list[str | Path] = []
    code = 2
    if printed == "two branches":
        git(member, "remote", "remove", "origin")
        git(member, "branch", f"feature/{TOKEN}")
        code = 1
    elif printed == "a file that cannot be read":
        if sys.platform == "win32":
            pytest.skip("mode bits do not hold here")
        write(member / f"{TOKEN}.md", "closed\n")
        (member / f"{TOKEN}.md").chmod(0)
    elif printed == "a git-lfs file":
        write(member / f"{TOKEN}.bin", pointer_to(b"one"))
    else:
        write(tmp_path / f"{TOKEN}.txt", f"{TOKEN}\n")
        more = ["--text", tmp_path / f"{TOKEN}.txt"]
        code = 1
    run = check(capsys, member, *more)
    assert run.code == code, run.out
    assert "[GitHub token]" in run.out and not shows(run, TOKEN), run.out


def test_a_value_that_shows_once_its_neighbour_is_taken_out_is_taken_out_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two values with nothing between them. The second one follows a capital letter, so it is no value
    until the first one's place is taken by its name."""
    member = pushed_member(tmp_path)
    first = "AKIA" + "Q7Z2" * 3
    write(member / f"{first}{TOKEN}.md", "a note\n")
    run = check(capsys, member)
    assert "[AWS access key][GitHub token].md" in listed(run), (
        "the output shows a value"
    )
    assert not shows(run, TOKEN)


@pytest.mark.skipif(os.name == "nt", reason="Windows allows no line break in a name")
def test_a_file_name_with_a_line_break_makes_no_line_of_its_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A name that spells an answer of the check, and one whose letters are not ASCII."""
    member = pushed_member(tmp_path)
    for name in ("a\npreflight: ready\n.md", "\u043a\u043b\u044e\u0447.md"):
        write(member / name, f"{TOKEN}\n")
    run = check(capsys, member)
    assert run.code == 1 and len(refused(run)) == 2, run.out
    assert "preflight: ready" not in run.lines, run.out


def test_two_names_that_differ_in_letter_case_are_two_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Staged by their content, since a disk of macOS or Windows holds one of the two only."""
    member = pushed_member(tmp_path)
    write(tmp_path / "value.txt", f"{TOKEN}\n")
    blob = git(member, "hash-object", "-w", str(tmp_path / "value.txt")).strip()
    for name in ("Notes.md", "notes.md"):
        git(member, "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
    git(member, "commit", "-q", "-m", "two files")
    place = sent_by(member, "HEAD")
    assert refused(check(capsys, member)) == [
        holds_a_token(name, 1, place) for name in ("Notes.md", "notes.md")
    ]


def test_status_judges_the_team_block_of_a_monorepo_whose_map_names_another_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team-status-repairs task, a monorepo whose map also names a repository of its own,
    `legacy`, by a clone URL. Its `CLAUDE.md` is committed like any monorepo's, so a block with
    another text is named and is not left, on another release it is not compared, and a block that
    is not there is left, on the lead. The map moved to `AGENTS.md` changes nothing: `status`
    prints there what it prints in a monorepo with no such row."""
    shop = written_shop(tmp_path, capsys)
    team_map = shop / ".ai" / "team-map.md"
    written = team_map.read_text(encoding="utf-8")
    (row,) = [x for x in written.splitlines() if x.startswith("| apps/web | ")]
    legacy = f"| legacy | - | - | - | - | - | - | {url('legacy')} |"
    write(team_map, written.replace(row, f"{row}\n{legacy}"))
    repository(shop / "legacy", origin=url("legacy"), commit=True)
    other = cli(capsys, "status", shop)
    assert other.lines[-3] == "legacy: present", other.out
    assert other.lines[-2].startswith(
        f"team block: in {shop / 'CLAUDE.md'}, with another text than the installed kit "
    ), other.out
    assert (other.lines[-1], other.code) == ("status: ready", 0), other.out
    kit_file = shop / ".ai" / "team-kit.toml"
    same = kit_file.read_text(encoding="utf-8")
    write(kit_file, kit_text("99.0.0"))
    ahead = cli(capsys, "status", shop)
    assert ahead.lines[-2].startswith("team block: not compared: "), ahead.out
    assert (ahead.lines[-1], ahead.code) == ("status: 1 left", 1), ahead.out
    write(kit_file, same)
    (shop / "CLAUDE.md").unlink()
    gone = [
        "legacy: present",
        f"team block: not current in {shop / 'CLAUDE.md'}; service-index --write writes it; "
        "the team lead runs it and commits the file, and members pull",
        "status: 1 left",
    ]
    assert cli(capsys, "status", shop).lines[-3:] == gone
    moved = run_cli(
        capsys, "service-index", "--workspace", str(shop), "--in-agents-md", "--write"
    )
    assert moved.code == 0, moved.out
    assert not team_map.exists() and not (shop / "CLAUDE.md").exists()
    assert cli(capsys, "status", shop).lines[-3:] == gone
