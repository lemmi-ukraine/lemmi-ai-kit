"""End to end: several members write one team map (team-project-collaboration, design C3).

Each case builds a team as one runs: bare repositories for two services, `api` and `billing`,
under `tmp_path/remotes`, the rewrite of `https://example.test/team/` to them in the test's own
global git configuration, and a lead who clones both, writes the first map with the real
`service-index --write`, commits it and publishes the team project as a bare repository of its
own. Members clone the team project and the services they work on with `git clone --no-local`,
then write, commit, push, pull, merge and rebase with the real `git`, and run the kit in process
(`main([...])`) as the instructions print it. No case contacts a remote: the rewrite sends every
service URL to its bare repository, and the configuration allows no http or https transport.

An autouse fixture points git at that configuration and turns the system one off: process state,
so no developer's git settings change what git does here.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from lemmi_ai_kit import provenance, spec_tables, workspace
from lemmi_ai_kit.cli import main

TEAM_URL = "https://example.test/team/"
SERVICES = ("api", "billing")
WORKSPACE_IGNORE = "/*/\n!/.specs/\n!/.ai/\n"
IDENTITY = (
    "-c",
    "user.name=member",
    "-c",
    "user.email=member@example.invalid",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.editor=true",
)
NO_NETWORK = '[protocol "https"]\n\tallow = never\n[protocol "http"]\n\tallow = never\n'
MAP_FILE = Path(".ai", "team-map.md")
# The two services' declared sources: api's Produces is `orders@<version>` from its OpenAPI
# file, billing's `Invoices@<version>` from its proto package.
API_FILES = {
    "pyproject.toml": '[project]\nname = "api"\nversion = "0.1.0"\n',
    "AGENTS.md": "# api\n\nTest command: uv run pytest\n",
    "openapi.yaml": "openapi: 3.0.0\ninfo:\n  title: orders\n  version: v1\npaths: {}\n",
}
BILLING_FILES = {
    "go.mod": "module example.invalid/billing\n\ngo 1.22\n",
    "Makefile": "test:\n\tgo test ./...\n",
    "AGENTS.md": "# billing\n\nRules for billing.\n",
    "proto/billing.proto": 'syntax = "proto3";\npackage billing.v1;\nservice Invoices {}\n',
}
CONFLICT_MARKS = ("<<<<<<<", ">>>>>>>")


@dataclass(frozen=True)
class Run:
    code: int
    out: str

    @property
    def lines(self) -> list[str]:
        return self.out.splitlines()


@pytest.fixture(autouse=True)
def own_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A global git configuration of the test's own that allows no http or https transport,
    the system one turned off, and none of the developer's own git variables: no repository
    named by one, and an editor that returns at once."""
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK, encoding="utf-8")
    # Process state: git reads these variables, so the developer's own git settings stay out of
    # every case, and no case writes into a repository `GIT_DIR` names.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_EDITOR", "true")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    return config


def git(
    folder: Path, *args: str, check: bool = True
) -> subprocess.CompletedProcess[str]:
    """`git <args>` in `folder`, git's own words in the C locale; with `check`, fail loudly if
    git refuses."""
    done = subprocess.run(
        ["git", *IDENTITY, *args],
        cwd=folder,
        capture_output=True,
        text=True,
        env={**os.environ, "LC_ALL": "C"},
        check=False,
        timeout=60,
    )
    if check:
        assert done.returncode == 0, (
            f"git {args[0]} in {folder}: {done.stdout}{done.stderr}"
        )
    return done


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def kit(capsys: pytest.CaptureFixture[str], *args: str) -> Run:
    """The kit's CLI in process, as a member runs it."""
    code = main(list(args))
    return Run(code, capsys.readouterr().out)


def service_index(capsys: pytest.CaptureFixture[str], ws: Path, *flags: str) -> Run:
    return kit(capsys, "service-index", "--workspace", str(ws), *flags)


def lookup(capsys: pytest.CaptureFixture[str], ws: Path) -> Run:
    return kit(capsys, "team-map", "--workspace", str(ws))


def bare(remotes: Path, name: str, files: Mapping[str, str]) -> None:
    """A bare repository `remotes/<name>.git` holding one commit of `files`."""
    seed = remotes.parent / "seed" / name
    seed.mkdir(parents=True)
    git(seed, "init", "-q", "-b", "main")
    for relative, text in files.items():
        write(seed / relative, text)
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "first")
    git(remotes, "clone", "-q", "--bare", "--no-local", str(seed), f"{name}.git")


def team_world(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], config: Path
) -> Path:
    """The team: the services' bare remotes and the rewrite to them, the lead's first write of
    the map in the parent layout, committed, and the team project published as
    `remotes/team.git`. Returns the remotes folder."""
    remotes = tmp_path / "remotes"
    remotes.mkdir()
    bare(remotes, "api", API_FILES)
    bare(remotes, "billing", BILLING_FILES)
    with config.open("a", encoding="utf-8") as settings:
        settings.write(f'[url "{remotes.as_uri()}/"]\n\tinsteadOf = {TEAM_URL}\n')
    # The control: a rewritten URL answers from its bare remote before the first clone, so no
    # case passes with the rewrite broken.
    assert "refs/heads/main" in git(tmp_path, "ls-remote", f"{TEAM_URL}api.git").stdout
    lead = tmp_path / "lead" / "ws"
    lead.mkdir(parents=True)
    git(lead, "init", "-q", "-b", "main")
    write(lead / ".gitignore", WORKSPACE_IGNORE)
    (lead / ".ai").mkdir()
    for name in SERVICES:
        git(lead, "clone", "-q", "--no-local", f"{TEAM_URL}{name}.git", name)
    first = service_index(capsys, lead, "--tracked-location", str(lead), "--write")
    assert first.code == 0, first.out
    git(lead, "add", "-A")
    git(lead, "commit", "-q", "-m", "team map: the lead's first write")
    git(remotes, "clone", "-q", "--bare", "--no-local", str(lead), "team.git")
    return remotes


def member(remotes: Path, name: str, services: Sequence[str]) -> Path:
    """Member `name`'s team project, cloned from the published one, with a clone of each of
    `services` inside it."""
    home = remotes.parent / name
    home.mkdir()
    git(home, "clone", "-q", "--no-local", str(remotes / "team.git"), "ws")
    ws = home / "ws"
    for service in services:
        git(ws, "clone", "-q", "--no-local", f"{TEAM_URL}{service}.git", service)
    return ws


def bump(ws: Path, service: str, version: str) -> None:
    """A commit in the member's clone of `service` that moves its interface to `version`."""
    if service == "api":
        path, old, new = (
            ws / "api" / "openapi.yaml",
            "version: v1",
            f"version: {version}",
        )
    else:
        path = ws / "billing" / "proto" / "billing.proto"
        old, new = "package billing.v1;", f"package billing.{version};"
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{old!r} in {path}"
    write(path, text.replace(old, new))
    git(ws / service, "commit", "-q", "-am", f"{service} {version}")


def status(ws: Path) -> str:
    """The team project's `git status --porcelain`: empty when a write changed nothing."""
    return git(ws, "status", "--porcelain").stdout


def produces(ws: Path) -> dict[str, tuple[str, ...]]:
    """The Produces cell of each row of the member's map file, by service."""
    block = workspace.find_team_map(ws)
    rows = spec_tables.read_team_map(block.path, block.body, block.begin_line)
    return {row.service: row.produces for row in rows}


def commit_map(ws: Path, message: str) -> None:
    git(ws, "add", "-A")
    git(ws, "commit", "-q", "-m", message)


def has_conflict_marks(path: Path) -> bool:
    return any(
        line.startswith(CONFLICT_MARKS)
        for line in path.read_text(encoding="utf-8").splitlines()
    )


def printed(run: Run, pattern: str) -> str:
    """The one command the run's could-not-measure line prints for `pattern`."""
    found = re.findall(pattern, run.out)
    assert len(found) == 1, f"{pattern!r} in: {run.out}"
    return found[0]


PUSHED_VERSION = r'`(git checkout "origin/<default branch>" -- [^`]+)`'


def run_printed(ws: Path, command: str) -> None:
    """A git command as the recovery prints it, run in the team project, whose default branch is
    `main`."""
    words = shlex.split(command.replace("<default branch>", "main"))
    assert words[0] == "git", command
    git(ws, *words[1:])


def test_two_members_with_complete_clones_at_one_commit_change_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """team-project-collaboration#TC-80: members A and B clone the team project and every
    service at the same commits; A writes and pushes, B pulls and writes, and B's write leaves
    `git diff` empty, its dry run saying so file by file."""
    remotes = team_world(tmp_path, capsys, own_git_config)
    a = member(remotes, "A", SERVICES)
    b = member(remotes, "B", SERVICES)
    assert service_index(capsys, a, "--write").code == 0
    assert status(a) == ""
    git(a, "push", "-q", "origin", "main")
    git(b, "pull", "-q", "--no-rebase", "origin", "main")
    dry = service_index(capsys, b)
    assert dry.code == 0, dry.out
    assert dry.lines[-3:] == [
        "CLAUDE.md: no change",
        ".ai/team-map.md: no change",
        "AGENTS.md: no change",
    ], dry.out
    assert service_index(capsys, b, "--write").code == 0
    assert git(b, "diff").stdout == ""
    assert status(b) == ""


def test_a_member_whose_clone_is_behind_leaves_the_accepted_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """team-project-collaboration#TC-81 (the audit's scenario s2): B accepts `api` at
    `orders@v2` and pushes; A, whose api clone stays at `orders@v1`, pulls and writes. A's dry
    run names the value it would set back as not applied, and A's write leaves `git diff`
    empty."""
    remotes = team_world(tmp_path, capsys, own_git_config)
    a = member(remotes, "A", SERVICES)
    b = member(remotes, "B", SERVICES)
    bump(b, "api", "v2")
    held = service_index(capsys, b)
    assert (
        "api: Produces orders@v1 -> orders@v2 not applied; api/openapi.yaml:2 reads orders@v2"
        in held.lines
    ), held.out
    assert service_index(capsys, b, "--write", "--accept", "api").code == 0
    assert produces(b)["api"] == ("orders@v2",)
    commit_map(b, "team map: api at orders@v2")
    git(b, "push", "-q", "origin", "main")
    git(a, "pull", "-q", "--no-rebase", "origin", "main")
    dry = service_index(capsys, a)
    assert dry.code == 0, dry.out
    assert (
        "api: Produces orders@v2 -> orders@v1 not applied; api/openapi.yaml:2 reads orders@v1"
        in dry.lines
    ), dry.out
    assert service_index(capsys, a, "--write").code == 0
    assert git(a, "diff").stdout == ""
    assert produces(a)["api"] == ("orders@v2",)


def test_a_member_with_no_billing_clone_keeps_its_entry_for_the_next_writer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """team-project-collaboration#TC-82 (the audit's scenario s5): A has no billing clone, and
    A's write keeps billing's row and recorded entry. B then moves billing to `Invoices@v2`: B's
    dry run holds `Invoices@v1 -> Invoices@v2 not applied`, and after B's `--accept billing`
    the entry records the new value as the kit's."""
    remotes = team_world(tmp_path, capsys, own_git_config)
    a = member(remotes, "A", ("api",))
    b = member(remotes, "B", SERVICES)
    map_file = a / MAP_FILE
    recorded = provenance.read(a, map_file)
    assert recorded is not None
    assert recorded["billing"].values[provenance.PRODUCES] == ("Invoices@v1",)
    assert service_index(capsys, a, "--write").code == 0
    assert status(a) == ""
    git(a, "push", "-q", "origin", "main")
    bump(b, "billing", "v2")
    git(b, "pull", "-q", "--no-rebase", "origin", "main")
    dry = service_index(capsys, b)
    assert (
        "billing: Produces Invoices@v1 -> Invoices@v2 not applied; billing/proto/billing.proto:3 reads Invoices@v2"
        in dry.lines
    ), dry.out
    assert service_index(capsys, b, "--write", "--accept", "billing").code == 0
    after = provenance.read(b, b / MAP_FILE)
    assert after is not None
    assert after["billing"].values[provenance.PRODUCES] == ("Invoices@v2",)
    assert produces(b)["billing"] == ("Invoices@v2",)


def test_a_merge_conflict_in_the_map_file_is_named_and_its_printed_recovery_works(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """team-project-collaboration#TC-83 (the audit's scenario s4): A and B accept different
    values of `api`, both push, and B's merge conflicts in the map file. The lookup names the
    conflict, and the recovery it prints, followed step by step, ends with the lookup exiting 0
    and no conflict marker in the file."""
    remotes = team_world(tmp_path, capsys, own_git_config)
    a = member(remotes, "A", SERVICES)
    b = member(remotes, "B", SERVICES)
    bump(a, "api", "v2")
    assert service_index(capsys, a, "--write", "--accept", "api").code == 0
    commit_map(a, "team map: api at orders@v2")
    git(a, "push", "-q", "origin", "main")
    bump(b, "api", "v3")
    assert service_index(capsys, b, "--write", "--accept", "api").code == 0
    commit_map(b, "team map: api at orders@v3")
    merged = git(b, "pull", "--no-rebase", "origin", "main", check=False)
    # The positive precondition: the merge stopped on the map file with markers in it.
    assert merged.returncode != 0, merged.stdout
    assert has_conflict_marks(b / MAP_FILE)
    stopped = lookup(capsys, b)
    assert stopped.code == 2, stopped.out
    assert "a git merge conflict, lines " in stopped.out
    run_printed(b, printed(stopped, PUSHED_VERSION))
    dry = service_index(capsys, b)
    assert dry.code == 0, dry.out
    assert service_index(capsys, b, "--write").code == 0
    run_printed(b, printed(stopped, r"`(git add [^`]+)`"))
    git(b, "commit", "-q", "--no-edit")
    assert lookup(capsys, b).code == 0
    assert not has_conflict_marks(b / MAP_FILE)
    assert produces(b)["api"] == ("orders@v2",)


def test_a_rebase_over_adjacent_accepted_rows_keeps_both_values_by_the_printed_recovery(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """team-project-collaboration#TC-142 (the measured rebase): A accepts a new value of `api`
    and B a new value of `billing`, two adjacent rows; both commit, A pushes first, and B's
    `git pull --rebase` stops on the map file. The printed recovery (the pushed version, the
    write with `--accept billing`, `git add`, `git rebase --continue`) ends with the lookup
    exiting 0 and the map holding A's api value and B's billing value."""
    remotes = team_world(tmp_path, capsys, own_git_config)
    a = member(remotes, "A", SERVICES)
    b = member(remotes, "B", SERVICES)
    bump(a, "api", "v2")
    assert service_index(capsys, a, "--write", "--accept", "api").code == 0
    commit_map(a, "team map: api at orders@v2")
    bump(b, "billing", "v2")
    assert service_index(capsys, b, "--write", "--accept", "billing").code == 0
    commit_map(b, "team map: billing at Invoices@v2")
    git(a, "push", "-q", "origin", "main")
    rebased = git(b, "pull", "--rebase", "origin", "main", check=False)
    # The positive precondition: B's rebase stopped on the map file.
    assert rebased.returncode != 0, rebased.stdout
    assert has_conflict_marks(b / MAP_FILE)
    stopped = lookup(capsys, b)
    assert stopped.code == 2, stopped.out
    run_printed(b, printed(stopped, PUSHED_VERSION))
    assert service_index(capsys, b, "--write", "--accept", "billing").code == 0
    run_printed(b, printed(stopped, r"`(git add [^`]+)`"))
    git(b, "rebase", "--continue")
    assert lookup(capsys, b).code == 0
    assert produces(b) == {"api": ("orders@v2",), "billing": ("Invoices@v2",)}


def owner(ws: Path, service: str) -> str | None:
    """The Owner cell of `service`'s row of the member's map file."""
    block = workspace.find_team_map(ws)
    rows = spec_tables.read_team_map(block.path, block.body, block.begin_line)
    return {row.service: row.owner for row in rows}[service]


def set_owner(ws: Path, service: str, name: str) -> None:
    """`name` in the empty Owner cell of `service`'s row, as a member writes it by hand."""
    path = ws / MAP_FILE
    text = path.read_text(encoding="utf-8")
    assert text.count(f"\n| {service} | - | ") == 1, text
    write(path, text.replace(f"\n| {service} | - | ", f"\n| {service} | {name} | "))


@pytest.mark.parametrize("way", ["merge of an own branch", "stash pop"])
def test_the_printed_recovery_keeps_the_pushed_row_whichever_side_it_stands_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path, way: str
) -> None:
    """A teammate pushed an Owner for `api`, and B holds another one: on a branch of B's own,
    merged into the updated `main`, or in a stash popped after the pull. In both the pushed
    version is the conflict's own side, not the incoming one. The recovery the lookup prints,
    followed step by step, ends with the pushed Owner in the row."""
    remotes = team_world(tmp_path, capsys, own_git_config)
    a = member(remotes, "A", SERVICES)
    b = member(remotes, "B", SERVICES)
    set_owner(a, "api", "team-pushed")
    commit_map(a, "team map: the owner of api")
    git(a, "push", "-q", "origin", "main")
    branch = way != "stash pop"
    if branch:
        git(b, "switch", "-q", "-c", "own")
    set_owner(b, "api", "team-member")
    if branch:
        commit_map(b, "team map: another owner of api")
        git(b, "switch", "-q", "main")
    else:
        git(b, "stash", "push", "-q")
    git(b, "pull", "-q", "--no-rebase", "origin", "main")
    words = ("merge", "own") if branch else ("stash", "pop")
    assert git(b, *words, check=False).returncode != 0
    assert has_conflict_marks(b / MAP_FILE)  # positive precondition
    stopped = lookup(capsys, b)
    assert stopped.code == 2, stopped.out
    run_printed(b, printed(stopped, PUSHED_VERSION))
    assert owner(b, "api") == "team-pushed"
    assert service_index(capsys, b, "--write").code == 0
    run_printed(b, printed(stopped, r"`(git add [^`]+)`"))
    assert lookup(capsys, b).code == 0
    assert owner(b, "api") == "team-pushed"


@pytest.mark.skipif(shutil.which("sh") is None, reason="no sh on this machine")
@pytest.mark.parametrize(
    "name",
    [
        *("feat$x", "x$(touch${IFS}pwned)", "a`touch${IFS}pwned`"),
        pytest.param(
            'a"b',
            marks=pytest.mark.skipif(
                os.name == "nt", reason="Windows allows no such file name"
            ),
        ),
    ],
)
def test_the_printed_recovery_works_where_a_shell_reads_the_default_branchs_name_as_more(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path, name: str
) -> None:
    """The command stands in double quotes, and a shell reads such a name there as a variable, a
    command or the end of the text. Run in a real shell as the reader fills it in, it takes the
    pushed version and starts nothing."""
    remotes = team_world(tmp_path, capsys, own_git_config)
    git(remotes / "team.git", "branch", "-m", "main", name)
    a = member(remotes, "A", SERVICES)
    b = member(remotes, "B", SERVICES)
    set_owner(a, "api", "team-pushed")
    commit_map(a, "team map: the owner of api")
    git(a, "push", "-q", "origin", f"HEAD:refs/heads/{name}")
    set_owner(b, "api", "team-member")
    commit_map(b, "team map: another owner of api")
    pulled = git(b, "pull", "-q", "--no-rebase", "origin", name, check=False)
    assert pulled.returncode != 0 and has_conflict_marks(b / MAP_FILE), pulled.stderr
    stopped = lookup(capsys, b)
    assert stopped.code == 2, stopped.out
    command = printed(stopped, r"`(git checkout [^`]+)`")
    done = subprocess.run(
        ["sh", "-c", command.replace("<default branch>", name)],
        cwd=b,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, (command, done.stderr)
    assert owner(b, "api") == "team-pushed"
    assert name not in stopped.out and not (b / "pwned").exists()


def test_the_printed_recovery_asks_the_host_first_which_branch_is_the_default_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], own_git_config: Path
) -> None:
    """The host renamed the default branch, whose old name a shell reads as more, and the member's
    clone still notes the old one and has a copy of it. `origin/HEAD` alone would bring back the map
    as it was before the rename. The two commands are printed apart: not every shell knows `&&`."""
    remotes = team_world(tmp_path, capsys, own_git_config)
    git(remotes / "team.git", "branch", "-m", "main", "feat$x")
    a = member(remotes, "A", SERVICES)
    b = member(remotes, "B", SERVICES)
    git(remotes / "team.git", "branch", "-m", "feat$x", "main")
    set_owner(a, "api", "team-pushed")
    commit_map(a, "team map: the owner of api")
    git(a, "push", "-q", "origin", "HEAD:refs/heads/main")
    set_owner(b, "api", "team-member")
    commit_map(b, "team map: another owner of api")
    git(b, "fetch", "-q", "origin")
    noted = git(b, "symbolic-ref", "refs/remotes/origin/HEAD").stdout.strip()
    assert noted == "refs/remotes/origin/feat$x"
    merged = git(b, "merge", "-q", "origin/main", check=False)
    assert merged.returncode != 0 and has_conflict_marks(b / MAP_FILE), merged.stderr

    stopped = lookup(capsys, b)

    assert stopped.code == 2, stopped.out
    commands = re.findall(r"`(git (?:remote|checkout) [^`]+)`", stopped.out)
    for command in commands:
        done = subprocess.run(
            ["sh", "-c", command],
            cwd=b,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert done.returncode == 0, (command, done.stderr)
    assert owner(b, "api") == "team-pushed", stopped.out
    assert commands == [
        "git remote set-head origin --auto",
        'git checkout "origin/HEAD" -- .ai/team-map.md',
    ]
