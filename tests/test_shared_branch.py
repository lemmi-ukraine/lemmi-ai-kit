"""A service's freshness against its shared branch: `team-map` and `spec-check` over made-up
workspaces of real repositories, each service with a real `origin`, a bare repository in the test's
own folder (freshness-shared-branch).

Every case runs the command in process and compares the whole line it prints, or its whole output.
The words of the lines are pinned from made-up verdicts in tests/test_provenance.py; here
`l1` to `l6` spell them for one service, so a case says which of the six it expects and with which
files. `git fetch` runs through `Service.fetch`, which dates git's own record of it, so no expected
line depends on the day the suite runs.

The module imports no other test module but tests/test_team_project.py, so the older test files can
take its recorder of started programs.
"""

from __future__ import annotations

import ast
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import cast

import pytest
from test_team_project import NO_MAINTENANCE, NO_NETWORK, Run, git

from lemmi_ai_kit import (
    accepted_findings,
    git_objects,
    provenance,
    service_index,
    workspace,
)
from lemmi_ai_kit.cli import main

MAP_FILE = Path(".ai", "team-map.md")
DAY = "2026-12-11"
NOT_DATED = "day not known"


@pytest.fixture(autouse=True)
def no_ambient_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """git reads a global configuration of the test's own, which allows no web address and starts
    no maintenance, and no system one: environment variables only, process state the code reads."""
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("LC_ALL", "C")
    return config


# --- the made-up services -------------------------------------------------------------------


@dataclass(frozen=True)
class Link:
    """A symbolic link, by what it names."""

    target: str


Files = Mapping[str, "str | bytes | Link | None"]


def api(title: str) -> str:
    return f"openapi: 3.0.0\ninfo:\n  title: {title}\n  version: 1.0.0\n"


def proto(package: str) -> str:
    return f'syntax = "proto3";\npackage {package}.v1;\nservice A {{}}\n'


README = "# B\n\nText.\n\n## Routes\n\n| Method | Path |\n|---|---|\n| GET | /a |\n"
PACKAGE = '{"name": "b", "version": "1.0.0", "scripts": {"test": "jest"}}\n'
FILES: Files = {
    "openapi.yaml": api("Billing"),
    "proto/a.proto": proto("a"),
    "package.json": PACKAGE,
    "package-lock.json": "{}\n",
    "apps/ui/package.json": '{"name": "ui"}\n',
    "README.md": README,
    "AGENTS.md": "# Rules\n\nTest command: `npm test`\n",
    "dist/openapi.yaml": api("Built"),
    "src/app.ts": "export {}\n",
}
# Two edits, each of another file with a record, and the words a line names them with.
API: Files = {"openapi.yaml": api("Changed")}
PROTO: Files = {"proto/a.proto": proto("b")}
API_EDITED, PROTO_EDITED = (
    "billing/openapi.yaml (edited)",
    "billing/proto/a.proto (edited)",
)


def put(folder: Path, files: Files) -> None:
    """Write each file or link of `files` under `folder`; None takes it away."""
    for name, held in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=held is not None)
        if isinstance(held, Link):
            try:
                path.symlink_to(held.target)
            except OSError as error:
                pytest.skip(
                    f"no file links here ({type(error).__name__}): counted, never a pass"
                )
        elif held is not None:
            path.write_bytes(held if isinstance(held, bytes) else held.encode())


def committed(folder: Path, files: Files) -> None:
    put(folder, files)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "change")


@dataclass(frozen=True)
class Service:
    """The service `name` below `root`: its host, the bare repository a teammate pushes to from
    `seed`, and the member's clone in the workspace folder `ws`. Services that name one `origin`
    are clones of one host."""

    root: Path
    name: str = "billing"
    origin: str = ""

    @property
    def host(self) -> Path:
        return self.root / "host" / f"{self.origin or self.name}.git"

    @property
    def seed(self) -> Path:
        return self.root / "seed" / (self.origin or self.name)

    @property
    def ws(self) -> Path:
        return self.root / "ws"

    @property
    def clone(self) -> Path:
        return self.ws / self.name

    def push(self, files: Files, branch: str = "main") -> None:
        """A teammate's commit of `files` on the host's `branch`."""
        committed(self.seed, files)
        git(self.seed, "push", "-q", "origin", f"HEAD:{branch}")

    def fetch(self, *words: str, day: str = DAY) -> None:
        """`git fetch <words>` in the clone, from `origin` when no word is given, made on `day`."""
        git(self.clone, "fetch", "-q", *(words or ("origin",)))
        self.dated(day)

    def dated(self, day: str) -> None:
        """git's record of the last fetch, as if that fetch ran at noon of `day`."""
        noon = datetime.fromisoformat(f"{day}T12:00").timestamp()
        os.utime(self.clone / ".git" / "FETCH_HEAD", (noon, noon))

    def feature(self, files: Files, name: str = "feature/x") -> None:
        """The member's own commit of `files` on a new branch `name`."""
        git(self.clone, "switch", "-q", "-c", name)
        committed(self.clone, files)


def hosted(root: Path, files: Files = FILES, name: str = "billing") -> Service:
    """The service `name`, its host holding `files` on `main`; nobody has cloned it yet."""
    made = Service(root, name)
    made.host.mkdir(parents=True)
    git(made.host, "init", "-q", "--bare", "-b", "main")
    made.seed.mkdir(parents=True)
    git(made.seed, "init", "-q", "-b", "main")
    git(made.seed, "remote", "add", "origin", made.host.as_uri())
    made.push(files)
    return made


def cloned(made: Service, *options: str, into: Path | None = None) -> None:
    """A clone of the service's host as a member makes it, in the workspace unless `into` names
    another one."""
    folder = made.ws if into is None else into
    if not (folder / ".git").exists():
        folder.mkdir(exist_ok=True)
        git(folder, "init", "-q", "-b", "main")
    git(folder, "clone", "-q", *options, made.host.as_uri(), made.name)


def written(
    capsys: pytest.CaptureFixture[str], ws: Path, *flags: str, code: int = 0
) -> None:
    """The team lead's write of the map from the clones in `ws`."""
    where = ("--workspace", str(ws), "--tracked-location", str(ws))
    assert main(["service-index", *where, "--write", *flags]) == code
    capsys.readouterr()


def service(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    files: Files = FILES,
    *options: str,
) -> Service:
    """billing, cloned with `options` and fetched once, the map written from that clone."""
    made = hosted(root, files)
    cloned(made, *options)
    written(capsys, made.ws)
    made.fetch()
    return made


def map_from_a_colleague(
    capsys: pytest.CaptureFixture[str], made: Service, ws: str = "colleague"
) -> None:
    """The member pulls the map that a colleague wrote from a fresh clone of the shared branch."""
    theirs = made.root / ws
    cloned(made, into=theirs)
    written(capsys, theirs)
    shutil.copyfile(theirs / MAP_FILE, made.ws / MAP_FILE)


# --- what a run starts and changes -------------------------------------------------------------

ORIGIN_HEAD = "refs/remotes/origin/HEAD"
READING_GIT = frozenset(
    (
        "rev-parse",
        "for-each-ref",
        "ls-tree",
        "cat-file",
        "remote",
        "merge-base",
        "symbolic-ref",
    )
)
# What the runner overrules in a repository's settings, before the command.
OVERRULED = (
    "core.fsmonitor=false",
    "advice.graftFileDeprecated=false",
    "help.autocorrect=0",
)
# Of a command that can also write, or that `link_text` alone starts, the only forms that a run may
# start.
READING_FORMS = {
    "remote": (("-v",), ("get-url", "origin")),
    "symbolic-ref": (("-q", ORIGIN_HEAD),),
    "config": (("--type=bool", "--default", "true", "--get", "core.symlinks"),),
    "ls-files": (("-s", "-v", "-z"),),
}


@dataclass(frozen=True)
class Start:
    """A started program: its words, and the folder it ran in."""

    words: tuple[str, ...]
    folder: Path


def starts_recorded(monkeypatch: pytest.MonkeyPatch) -> list[Start]:
    """Every process started through `subprocess` from now on."""
    starts: list[Start] = []
    real = cast("Callable[..., object]", subprocess.Popen)

    def recording(*args: object, **kwargs: object) -> object:
        words = cast("list[str]", args[0] if args else kwargs.get("args"))
        folder = cast("str | Path | None", kwargs.get("cwd"))
        starts.append(Start(tuple(words), Path(folder or Path.cwd())))
        return real(*args, **kwargs)

    # Replaces code, to prove a guard bites: what a run starts is the subject. The recorder passes
    # every call through, so a run that starts a process is the real one.
    monkeypatch.setattr(subprocess, "Popen", recording)
    return starts


def command_of(start: Start) -> tuple[str, ...]:
    """The command `start` gives git and its words, after the options of the runner."""
    words = start.words[2:]
    while words[:1] == ("-c",) and words[1] in OVERRULED:
        words = words[2:]
    return words


def not_reading(starts: Iterable[Start]) -> list[Start]:
    """Those of `starts` that are not git with a command that only reads, as `git_objects` runs
    it: the ones no freshness may start."""
    return [
        start
        for start in starts
        if Path(start.words[0]).stem.lower() != "git"
        or start.words[1] != "--no-optional-locks"
        or command_of(start)[0] not in READING_GIT | READING_FORMS.keys()
        or (
            command_of(start)[0] in READING_FORMS
            and command_of(start)[1:] not in READING_FORMS[command_of(start)[0]]
        )
    ]


@pytest.mark.parametrize(
    ("words", "named"),
    [
        (("-q", ORIGIN_HEAD), False),
        ((ORIGIN_HEAD, "refs/remotes/origin/x"), True),
        (("-d", ORIGIN_HEAD), True),
        (("HEAD",), True),
    ],
    ids=["the form a run starts", "a write", "a removal", "another reading form"],
)
def test_the_guard_on_gits_commands_takes_one_form_of_symbolic_ref(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    words: tuple[str, ...],
    named: bool,
) -> None:
    """The kit's own runner starts each form, in a repository where each one succeeds."""
    git(tmp_path, "init", "-q")
    git(tmp_path, "symbolic-ref", ORIGIN_HEAD, "refs/remotes/origin/main")
    starts = starts_recorded(monkeypatch)
    git_objects._git(  # pyright: ignore[reportPrivateUsage]
        tmp_path, "symbolic-ref", *words
    )
    assert [command_of(start) for start in starts] == [("symbolic-ref", *words)]
    assert not_reading(starts) == (starts if named else [])


def entries(folder: Path) -> dict[str, tuple[int, int, int, str]]:
    """Every file, link and folder under `folder`, git's own included: its size, the time of its
    last change, its mode, and the digest of a file's bytes. A folder's time shows a file that was
    made in it and removed again."""
    found: dict[str, tuple[int, int, int, str]] = {}
    for path in sorted(folder.rglob("*")):
        held = path.lstat()
        plain = path.is_file() and not path.is_symlink()
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if plain else ""
        name = path.relative_to(folder).as_posix()
        found[name] = (held.st_size, held.st_mtime_ns, held.st_mode, digest)
    assert found, folder
    return found


# --- what the two commands say --------------------------------------------------------------


def said(capsys: pytest.CaptureFixture[str], ws: Path, name: str = "billing") -> str:
    """What `team-map --service <name>` prints after `freshness <name>: `, in a run that printed
    the service's row and exits 0."""
    ended = main(["team-map", "--workspace", str(ws), "--service", name])
    printed = capsys.readouterr()
    lines = printed.out.splitlines()
    assert (ended, printed.err) == (0, ""), printed
    assert any(line.startswith(f"| {name} |") for line in lines), printed.out
    (line,) = [line for line in lines if line.startswith("freshness ")]
    return line.removeprefix(f"freshness {name}: ")


def scanned(capsys: pytest.CaptureFixture[str], ws: Path, *flags: str) -> Run:
    """`spec-check --workspace <ws> [flags]`, which names no spec."""
    code = main(["spec-check", "--workspace", str(ws), *flags])
    printed = capsys.readouterr()
    assert printed.err == "", printed.err
    return Run(code, printed.out)


REPAIR = (
    'git remote set-branches --add origin "*" (only if the clone is bare or follows one branch), '
    "then git fetch origin, then git remote set-head origin --auto"
)
NEVER = "a submodule, or a link git's list cannot follow, which is not compared"
NOT_WHOLE = (
    "git could not read all of origin/main on this machine, as in a partial clone; "
    "nothing was fetched"
)


def clone_state(name: str = "billing") -> str:
    return (
        f"this can mean your {name} clone is at another commit than the last writer's, or holds "
        "uncommitted edits or a file git ignores there, such as a generated one"
    )


def no_default(name: str = "billing", gone: str = "") -> str:
    """`gone`: what the line calls the branch that `origin/HEAD` names and the clone has no copy
    of."""
    named = gone and (
        f": origin/HEAD names {gone}, and no remote-tracking copy of it is here, as after the host "
        "renamed or deleted it"
    )
    return (
        f"the default branch of origin is not known{named}; in the folder {name} run "
        f"{REPAIR}"
    )


def what_to_do(branch: str, name: str = "billing") -> str:
    return (
        "a colleague may have updated the row already: pull the team project, then "
        f"in {name} run git fetch origin, then git remote set-head origin --auto, and look again: "
        f"if this stays and your team works on {branch}, the row may be out of date; update it "
        f"from a clone that stands on {branch}, pulled"
    )


def l1(day: str = DAY, branch: str = "origin/main") -> str:
    return f"unchanged, also on {branch} (last fetched: {day})"


def l2(reason: str) -> str:
    return f"unchanged in your clone; shared branch not known: {reason}"


def l3(files: str, here: str = "on feature/x", day: str = DAY) -> str:
    return (
        f"only your clone differs: {files}; you are {here}; origin/main (last fetched: {day}) "
        "matches the map"
    )


def l4(files: str, here: str = "on main", name: str = "billing") -> str:
    return (
        f"only the shared branch differs: {files} on origin/main; last fetched: {DAY}; "
        f"your clone, {here}, matches the map; {what_to_do('origin/main', name)}"
    )


def l5(files: str, name: str = "billing") -> str:
    return (
        f"changed since read: {files} on origin/main; last fetched: {DAY}; "
        f"your clone, on feature/x, differs too; {what_to_do('origin/main', name)}"
    )


def l6(
    files: str,
    reason: str,
    here: str = "you are on feature/x; ",
    name: str = "billing",
) -> str:
    return (
        f"changed since read: {files}; {clone_state(name)}; {here}"
        f"shared branch not known: {reason}"
    )


# --- the pairings of the clone and the shared branch -------------------------------------------


def test_a_members_week_goes_from_line_to_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TS-01, one clone through freshness-shared-branch#TC-08,
    freshness-shared-branch#TC-01, freshness-shared-branch#TC-07, a pull,
    freshness-shared-branch#TC-04, and a pull with a write of the map, which leads back to the
    first line."""
    billing = service(tmp_path, capsys)
    assert said(capsys, billing.ws) == l1()
    billing.feature(API)
    assert said(capsys, billing.ws) == l3(API_EDITED)
    # A colleague changes the shared branch and the map; this machine fetched neither change of
    # the service, so its copy of the shared branch is behind the map.
    billing.push(PROTO)
    map_from_a_colleague(capsys, billing)
    assert said(capsys, billing.ws) == l5(PROTO_EDITED)
    billing.fetch()
    assert said(capsys, billing.ws) == l3(f"{API_EDITED}, {PROTO_EDITED}")
    git(billing.clone, "switch", "-q", "main")
    git(billing.clone, "merge", "-q", "--ff-only", "origin/main")
    assert said(capsys, billing.ws) == l1()
    billing.push(API)
    billing.fetch()
    assert said(capsys, billing.ws) == l4(API_EDITED)
    git(billing.clone, "merge", "-q", "--ff-only", "origin/main")
    written(capsys, billing.ws, "--accept", "billing")
    assert said(capsys, billing.ws) == l1()


def test_an_edit_that_is_not_committed_is_the_clones_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-02 on the clone's own `main`, then freshness-shared-branch#TC-03
    on no branch, both in a clone of depth 1."""
    billing = service(tmp_path, capsys, FILES, "--depth", "1")
    put(billing.clone, API)
    assert said(capsys, billing.ws) == l3(API_EDITED, "on main")
    git(billing.clone, "switch", "-q", "--detach")
    assert said(capsys, billing.ws) == l3(API_EDITED, "on no branch")


def test_the_files_a_line_names_are_the_shared_branchs_once_it_differs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-05: a new file, a gone one, and a new one whose folder is not
    ASCII and whose name holds a blank. Then freshness-shared-branch#TC-06: the clone edits
    another file, which the line does not name."""
    billing = service(tmp_path, capsys)
    new = {"libs/k/package.json": "{}\n", "\u0441\u0445/a b.proto": proto("c")}
    billing.push({**new, "apps/ui/package.json": None})
    billing.fetch()
    files = (
        "billing/??/a b.proto (appeared), billing/apps/ui/package.json (gone), "
        "billing/libs/k/package.json (appeared)"
    )
    assert said(capsys, billing.ws) == l4(files)
    billing.feature(API)
    assert said(capsys, billing.ws) == l5(files)


def test_the_day_in_the_line_is_the_day_of_the_last_fetch_of_that_branch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-23: no day before the first fetch, after a fetch of another
    branch, and after one from another remote whose branch has the same name.
    freshness-shared-branch#TC-09, a limit pinned on purpose: the shared branch moved and nobody
    fetched, so the line still says `unchanged`, with the day of the fetch it speaks of."""
    billing = hosted(tmp_path)
    cloned(billing)
    written(capsys, billing.ws)
    assert said(capsys, billing.ws) == l1(NOT_DATED)
    billing.fetch(day="2026-11-02")
    billing.push(API)
    assert said(capsys, billing.ws) == l1("2026-11-02")
    billing.push(FILES)
    billing.push({"src/app.ts": "export {};\n"}, branch="other")
    billing.fetch("origin", "other")
    assert said(capsys, billing.ws) == l1(NOT_DATED)
    git(billing.root, "clone", "-q", "--bare", billing.host.as_uri(), "upstream.git")
    git(billing.clone, "remote", "add", "upstream", str(tmp_path / "upstream.git"))
    billing.fetch("upstream", "main")
    assert said(capsys, billing.ws) == l1(NOT_DATED)
    billing.fetch()
    assert said(capsys, billing.ws) == l1()


def test_a_default_branch_that_moved_is_repaired_by_the_two_commands_the_line_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-42: the host's default is `dev` now and both branches exist. The
    map is from `dev`, where the clone stands; git still names `origin/main`."""
    billing = service(tmp_path, capsys)
    billing.push(API, branch="dev")
    git(billing.host, "symbolic-ref", "HEAD", "refs/heads/dev")
    billing.fetch()
    git(billing.clone, "switch", "-q", "dev")
    written(capsys, billing.ws, "--accept", "billing")
    line = said(capsys, billing.ws)
    assert line == l4(API_EDITED, "on dev")
    run_printed(billing.clone, line)
    billing.dated(DAY)
    assert said(capsys, billing.ws) == l1(branch="origin/dev")


def test_a_fork_that_stands_behind_reads_as_a_branch_that_differs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-43, a limit pinned on purpose: `origin` is the member's fork,
    and the map is right for `upstream`. The line names the branch and says `if your team works
    on` it."""
    billing = service(tmp_path, capsys)
    git(tmp_path, "clone", "-q", "--bare", billing.host.as_uri(), "fork.git")
    git(billing.clone, "remote", "add", "upstream", billing.host.as_uri())
    git(billing.clone, "remote", "set-url", "origin", str(tmp_path / "fork.git"))
    billing.push(API)
    git(billing.clone, "pull", "-q", "--ff-only", "upstream", "main")
    written(capsys, billing.ws, "--accept", "billing")
    billing.fetch()
    line = said(capsys, billing.ws)
    assert line == l4(API_EDITED)
    assert "if this stays and your team works on origin/main" in line


# --- which branch, and why it is not known ------------------------------------------------------


def run_printed(folder: Path, line: str) -> None:
    """Run each git command `line` names, as written, in `folder`: a shell reads it, as it does
    for a person."""
    commands = re.findall(r"\bgit (?:remote|fetch)\b[^,;(]*", line)
    assert commands, line
    for command in commands:
        subprocess.run(command, shell=True, cwd=folder, capture_output=True, check=True)


def test_no_other_branch_stands_in_for_a_default_one_that_is_not_known(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-15 and the first half of freshness-shared-branch#TC-10:
    `origin/main` and `origin/master` are here and no `origin/HEAD` is.
    freshness-shared-branch#TC-17: the printed repair, run as written, gives the first line.
    freshness-shared-branch#TC-16: `origin/HEAD` names a branch that is gone. Then the second half
    of freshness-shared-branch#TC-10, with an edit in the clone."""
    billing = service(tmp_path, capsys)
    billing.push({"src/app.ts": "export {};\n"}, branch="master")
    billing.fetch()
    git(billing.clone, "remote", "set-head", "origin", "--delete")
    refs = git(billing.clone, "for-each-ref", "--format=%(refname)", "refs/remotes")
    assert refs.split() == ["refs/remotes/origin/main", "refs/remotes/origin/master"]
    line = said(capsys, billing.ws)
    assert line == l2(no_default())
    assert "also on" not in line
    run_printed(billing.clone, line)
    billing.dated(DAY)
    assert said(capsys, billing.ws) == l1()
    git(billing.clone, "update-ref", "--no-deref", "-d", "refs/remotes/origin/main")
    head = git(billing.clone, "symbolic-ref", "refs/remotes/origin/HEAD")
    assert head == "refs/remotes/origin/main\n"
    assert said(capsys, billing.ws) == l2(no_default(gone="the branch main"))
    billing.feature(API)
    assert said(capsys, billing.ws) == l6(
        API_EDITED, no_default(gone="the branch main")
    )


def test_the_gone_branch_is_the_services_own_wherever_the_lookup_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The line prints the service's folder by its name alone. A repository of that name where the
    lookup is started, whose own `origin/HEAD` names another gone branch, is never read for it."""
    billing = service(tmp_path, capsys)
    git(billing.clone, "update-ref", "--no-deref", "-d", "refs/remotes/origin/main")
    other = tmp_path / "elsewhere" / "billing"
    other.mkdir(parents=True)
    git(other, "init", "-q")
    git(other, "remote", "add", "origin", billing.host.as_uri())
    git(other, "symbolic-ref", ORIGIN_HEAD, "refs/remotes/origin/another")
    monkeypatch.chdir(other.parent)
    assert said(capsys, billing.ws) == l2(no_default(gone="the branch main"))


@pytest.mark.parametrize(
    ("name", "gone"),
    [
        ("\u0433\u0456\u043b\u043a\u0430", "a branch"),
        ("release/\u0433\u0456\u043b\u043a\u0430", "a branch"),
        ("release/v1.2", "the branch release/v1.2"),
    ],
    ids=["another script", "partly another script", "ASCII"],
)
def test_a_gone_branch_whose_name_the_lookup_cannot_print_is_not_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, gone: str
) -> None:
    """The lookup prints ASCII only, and question marks in place of a name tell nobody which
    branch it is."""
    billing = service(tmp_path, capsys)
    git(billing.clone, "symbolic-ref", ORIGIN_HEAD, f"refs/remotes/origin/{name}")
    assert said(capsys, billing.ws) == l2(no_default(gone=gone))


def test_a_submodule_cannot_be_compared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-18: the shared branch names a commit of another repository and
    holds none of its files. One in a folder that no walk enters, or that is one, is not named."""
    inner = hosted(tmp_path, {"openapi.yaml": api("Inner")}, "inner")
    billing = hosted(tmp_path)
    git(tmp_path, "config", "--global", "protocol.file.allow", "always")
    git(billing.seed, "submodule", "add", "-q", inner.host.as_uri(), "sub")
    for skipped in ("vendor/sub", "node_modules"):
        git(billing.seed, "submodule", "add", "-q", inner.host.as_uri(), skipped)
    billing.push({})
    cloned(billing, "--recurse-submodules")
    assert (billing.clone / "sub" / "openapi.yaml").is_file()
    written(capsys, billing.ws)
    assert said(capsys, billing.ws) == l2(f"billing/sub: {NEVER}")


def test_a_link_is_followed_only_where_it_leads_for_certain(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-19: the rules file is a link to a file of the repository, so an
    edit of that file is an edit of the rules file. Then a link that leads out of the repository,
    to a file the clone can read, one through a link to a folder, and one that climbs from such a
    link, whose folder may be anywhere: none is followed. Whether a `tsconfig.json` beside a
    `package.json` that is such a link counts is not known either."""
    linked: Files = {"AGENTS.md": Link("docs/rules.md"), "docs/rules.md": "x\n"}
    billing = service(tmp_path, capsys, {**FILES, **linked})
    assert said(capsys, billing.ws) == l1()
    billing.push({"docs/rules.md": "Test command: `other`\n"})
    billing.fetch()
    assert said(capsys, billing.ws) == l4("billing/AGENTS.md (edited)")
    put(billing.ws, {"shared.yaml": api("Shared")})
    leading_out = {"out/openapi.yaml": Link("../../shared.yaml")}
    through = {"way": Link("proto"), "b/b.proto": Link("../way/a.proto")}
    climbing = {"c/c.proto": Link("../way/../proto/a.proto")}
    billing.push({**leading_out, **through, **climbing})
    billing.fetch()
    git(billing.clone, "merge", "-q", "--ff-only", "origin/main")
    written(capsys, billing.ws, "--accept", "billing")
    none = "billing/b/b.proto, billing/c/c.proto, billing/out/openapi.yaml"
    assert said(capsys, billing.ws) == l2(f"{none}: {NEVER}")
    beside = {"d/package.json": Link("../way"), "d/tsconfig.json": "{}\n"}
    billing.push({**beside, "way": Link("..")})
    billing.fetch()
    none = f"{none[: none.index(', billing/out')]}, billing/d/package.json, billing/d/tsconfig.json"
    assert f"{none}, billing/out/openapi.yaml: {NEVER}" in (said(capsys, billing.ws))


def test_a_file_that_git_rewrites_at_checkout_is_not_compared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-20: a filter, another encoding and an expanded keyword, each on a
    file with a record, so the record is of other bytes than git holds. Then the attributes name
    the filter for images only: the three files are compared again, byte for byte."""
    attributes = (
        "*.png filter=up\n"
        "/openapi.yaml filter=up\n"
        "api/** working-tree-encoding=UTF-7\n"
        "**/keyword.proto ident\n"
    )
    files: Files = {
        **FILES,
        ".gitattributes": attributes,
        "api/openapi.yaml": api("Caf\u00e9").encode("utf-7"),
        "proto/keyword.proto": f"// $Id$\n{proto('k')}",
    }
    billing = service(tmp_path, capsys, files, "-c", "filter.up.smudge=tr a-z A-Z")
    rewritten = ("api/openapi.yaml", "openapi.yaml", "proto/keyword.proto")
    for name in rewritten:
        held = git(billing.clone, "cat-file", "blob", f"origin/main:{name}")
        assert (billing.clone / name).read_text(encoding="utf-8") != held, name
    named = ", ".join(f"billing/{name}" for name in rewritten)
    assert said(capsys, billing.ws) == l2(f"{named} cannot be read now")
    # In the teammate's clone too the file is now what git holds, not another encoding of it.
    plain = {"api/openapi.yaml": api("Caf\u00e9")}
    billing.push({".gitattributes": "*.png filter=up\n", **plain})
    billing.fetch()
    edited = ", ".join(f"billing/{name} (edited)" for name in rewritten)
    assert said(capsys, billing.ws) == l4(edited)


# Attributes files the shared branch gains, and the recorded files a fresh clone may then hold
# other bytes of; None stands for a pattern that counts as naming every file.
REWRITING: dict[str, tuple[Files, tuple[str, ...] | None]] = {
    "a name": (
        {".gitattributes": "openapi.yaml ident\n"},
        ("api/v1/openapi.yaml", "openapi.yaml"),
    ),
    "a path from the top": (
        {".gitattributes": "/openapi.yaml ident\n"},
        ("openapi.yaml",),
    ),
    "a name in any folder, and capitals, which some systems do not tell apart": (
        {".gitattributes": "**/OpenAPI.yaml ident\n"},
        ("api/v1/openapi.yaml", "openapi.yaml"),
    ),
    "a path from its own folder": (
        {"api/.gitattributes": "v1/*.yaml ident\n"},
        ("api/v1/openapi.yaml",),
    ),
    "one sign for each byte": (
        {".gitattributes": "??.proto ident\n"},
        ("\u00e9.proto",),
    ),
    "a quoted name": ({".gitattributes": '"openapi.yaml" ident\n'}, None),
    "a quoted name with no blank after it": (
        {".gitattributes": '"openapi.yaml"ident\n'},
        None,
    ),
    "a line that git ends at a NUL": (
        {".gitattributes": "/openapi.yaml ident\0\n"},
        ("openapi.yaml",),
    ),
    "a set in brackets": (
        {".gitattributes": "[[:alpha:]]penapi.yaml ident\n"},
        ("api/v1/openapi.yaml", "openapi.yaml"),
    ),
    "a set in the name of another file, as git lfs writes a blank": (
        {".gitattributes": "docs/My[[:space:]]Plan.psd filter=up\n"},
        (),
    ),
    "escaped signs": (
        {".gitattributes": "/open\\api\\.yaml ident\n"},
        ("openapi.yaml",),
    ),
    "a sign that is a blank elsewhere, not in git": (
        {".gitattributes": "a\u00a0b.proto ident\n"},
        ("a\u00a0b.proto",),
    ),
    "a line end that is one elsewhere, not in git": (
        {".gitattributes": "*.png -diff\u2028openapi.yaml ident\n"},
        (),
    ),
    "a blank that is a line end elsewhere": (
        {".gitattributes": "/openapi.yaml\rident\n"},
        ("openapi.yaml",),
    ),
    "a macro that holds it": (
        {".gitattributes": "[attr]made ident\nopenapi.yaml made\n"},
        None,
    ),
    "a macro that does not": (
        {".gitattributes": "[attr]made -diff\nopenapi.yaml made\n"},
        (),
    ),
    "attributes taken away": (
        {".gitattributes": "* -ident !filter -working-tree-encoding text\n"},
        (),
    ),
    "the file a link names": ({".gitattributes": "docs/* ident\n"}, ("AGENTS.md",)),
    "the link itself": ({".gitattributes": "/AGENTS.md ident\n"}, ()),
    "another file": ({".gitattributes": "*.png ident\n"}, ()),
}


def test_a_file_that_a_fresh_clone_would_hold_otherwise_is_not_compared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-20, its other half: the map was written from a clone in which git
    rewrote nothing, so the record is of git's own bytes. Then the shared branch gains attributes
    by which a checkout rewrites a recorded file: git's bytes are still the record's, a fresh
    clone's are not, and the line must not say `also on`. The controls, a rule for the link and
    one for other files, leave the answer as it was."""
    files: Files = {
        **FILES,
        "openapi.yaml": f"# $Id$\n{api('Billing')}",
        "api/v1/openapi.yaml": f"# $Id$\n{api('Inner')}",
        "\u00e9.proto": f"// $Id$\n{proto('e')}",
        "a\u00a0b.proto": f"// $Id$\n{proto('b')}",
        "docs/rules.md": "Test command: `npm test`\n",
        "AGENTS.md": Link("docs/rules.md"),
    }
    billing = service(tmp_path, capsys, files)
    assert said(capsys, billing.ws) == l1()
    first = git(billing.seed, "rev-parse", "HEAD").strip()
    for rule, (attributes, named) in REWRITING.items():
        git(billing.seed, "reset", "-q", "--hard", first)
        committed(billing.seed, attributes)
        git(billing.seed, "push", "-q", "--force", "origin", "main")
        billing.fetch()
        line = said(capsys, billing.ws)
        if named is None:
            assert line.startswith(l2("billing/")), (rule, line)
            assert "billing/openapi.yaml" in line, (rule, line)
        elif named:
            read = ", ".join(f"billing/{name}" for name in named)
            # A run whose output has no such letter prints `?` for it.
            shown = [
                text.encode("ascii", "replace")
                for text in (line, l2(f"{read} cannot be read now"))
            ]
            assert shown[0] == shown[1], (rule, line)
        else:
            assert line == l1(), (rule, line)


def test_a_very_long_attribute_pattern_is_read_at_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-20: a service's attributes file is another person's text. Taking
    128,000 open brackets apart one by one took about half a minute, and the line is one of doubt."""
    billing = service(tmp_path, capsys)
    billing.push({".gitattributes": f"{'[' * 128_000} ident\n"})
    billing.fetch()
    start = time.perf_counter()
    assert said(capsys, billing.ws).startswith(l2("billing/"))
    assert time.perf_counter() - start < 10


def without_git(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A machine with no git: the one folder `PATH` names is empty. Process state only."""
    empty = root / "no-programs"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))


def test_git_that_gives_no_answer_is_a_reason_with_no_absolute_path(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    no_ambient_git_config: Path,
) -> None:
    """freshness-shared-branch#TC-21: a folder that git takes for another owner's, by git's own
    switch for its tests; a fault in the machine's own git settings, whose file git names; and a
    machine with no git. The clone's branch is not known then either, so the line of an edit names
    none."""
    billing = service(tmp_path, capsys)
    git(tmp_path, "config", "--global", "--add", "safe.directory", str(billing.ws))
    with monkeypatch.context() as patched:
        patched.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
        line = said(capsys, billing.ws)
    fault = "fatal: detected dubious ownership in repository at 'billing'"
    refused = f"git could not read it here (git rev-parse: {fault})"
    assert line == l2(refused)
    settings = no_ambient_git_config.read_text(encoding="utf-8")
    no_ambient_git_config.write_text("[broken\n", encoding="utf-8")
    fault = "fatal: bad config line 1 in file gitconfig"
    refused = f"git could not read it here (git rev-parse: {fault})"
    assert said(capsys, billing.ws) == l2(refused)
    no_ambient_git_config.write_text(settings, encoding="utf-8")
    without_git(tmp_path, monkeypatch)
    missing = "git could not read it here (git was not found)"
    assert said(capsys, billing.ws) == l2(missing)
    put(billing.clone, API)
    assert said(capsys, billing.ws) == l6(API_EDITED, missing, here="")


def test_a_file_name_the_system_cannot_hold_is_a_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-22: the shared branch holds a `.proto` file whose name is not
    UTF-8, which Windows cannot decode. Elsewhere such a name is one like any other: there the
    case checks its own plant and is then skipped, since the reason cannot come up."""
    billing = service(tmp_path, capsys)
    blob = git(billing.seed, "rev-parse", "HEAD:proto/a.proto").strip()
    listing = f"100644 blob {blob}\tcaf\xe9.proto".encode("latin-1") + b"\0"
    made = subprocess.run(
        ["git", "mktree", "-z"],
        cwd=billing.seed,
        input=listing,
        capture_output=True,
        check=True,
    )
    tree = made.stdout.decode().strip()
    commit = git(billing.seed, "commit-tree", "-p", "HEAD", "-m", "name", tree).strip()
    git(billing.seed, "push", "-q", "origin", f"{commit}:refs/heads/main")
    billing.fetch()
    line = said(capsys, billing.ws)
    if os.name == "nt":
        assert line == l2("it holds a file name this system cannot hold")
        return
    assert line.startswith("only the shared branch differs: ")
    assert "billing/caf?.proto (appeared)" in line
    pytest.skip("this system holds a name in any bytes: counted, never a pass")


def test_what_the_map_does_not_record_is_no_change_of_the_shared_branch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-44: the last write could not read one file of billing, so nothing
    can be said of the shared branch while another file is edited. notes has no source file on
    record and none on its shared branch: the first one, which only the clone holds, is the
    clone's difference alone."""
    unreadable: Files = {**FILES, "x/openapi.yaml": b"\xff\xfe"}
    billing = hosted(tmp_path, unreadable)
    notes = hosted(tmp_path, {"notes.txt": "notes\n"}, "notes")
    cloned(billing)
    cloned(notes)
    written(capsys, billing.ws, code=2)
    billing.fetch()
    notes.fetch()
    billing.feature(API)
    reason = "the last service-index --write could not read billing/x/openapi.yaml"
    files = f"{API_EDITED}; could not read: billing/x/openapi.yaml"
    assert said(capsys, billing.ws) == l6(files, reason)
    notes.feature(API)
    assert said(capsys, notes.ws, "notes") == l3("notes/openapi.yaml (appeared)")


def test_a_default_branch_whose_name_is_not_utf_8_gives_a_line_and_no_stop(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-45: the name is written into git's own files, since no system
    call here takes it: this machine's `origin/HEAD` names `d`, a byte that is no UTF-8, and `v`."""
    billing = service(tmp_path, capsys)
    git(billing.clone, "pack-refs", "--all")
    folder = billing.clone / ".git"
    name = b"refs/remotes/origin/d\xe9v"
    # git reads this file as sorted by name, so the new line goes right before `origin/main`.
    lines = (folder / "packed-refs").read_bytes().splitlines(keepends=True)
    (at,) = [n for n, line in enumerate(lines) if b" refs/remotes/origin/main" in line]
    lines.insert(at, lines[at].split(b" ")[0] + b" " + name + b"\n")
    (folder / "packed-refs").write_bytes(b"".join(lines))
    head = folder / "refs" / "remotes" / "origin" / "HEAD"
    head.write_bytes(b"ref: " + name + b"\n")
    if os.name == "nt":
        held = l2("it holds a file name this system cannot hold")
    else:
        held = l1(NOT_DATED, "origin/d?v")
    assert said(capsys, billing.ws) == held
    assert scanned(capsys, billing.ws).code == 0


def test_a_linked_worktree_reads_the_branches_of_its_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-24: the service's folder is a worktree, on a branch of its own,
    of a clone kept elsewhere. It has no record of a fetch of its own, so the clone's gives the day."""
    billing = service(tmp_path, capsys)
    away = tmp_path / "away"
    billing.clone.rename(away)
    git(away, "worktree", "add", "-q", "-b", "wt", str(billing.clone))
    put(billing.clone, API)
    assert said(capsys, billing.ws) == l3(API_EDITED, "on wt")


# --- when the shared branch is not asked: the output of a kit without it ------------------------
#
# Each expected output below was read off a run of the kit as it was before it asked a shared
# branch, over the same folders.

TABLE = [
    "| Service | Owner | Language | Rules file | Test command | Produces | Consumes | Clone URL |",
    "|---|---|---|---|---|---|---|---|",
]


def outputs(
    capsys: pytest.CaptureFixture[str], ws: Path
) -> list[tuple[int, list[str]]]:
    """The whole table's lookup and the scan: the exit code and every printed line of each."""
    code = main(["team-map", "--workspace", str(ws)])
    printed = capsys.readouterr()
    assert printed.err == "", printed.err
    scan = scanned(capsys, ws)
    return [(code, printed.out.splitlines()), (scan.code, scan.lines)]


def looked_up(rows: list[str], *freshness: str) -> tuple[int, list[str]]:
    lines = [*TABLE, *rows, "read from .ai/team-map.md"]
    lines += [f"freshness {line}" for line in freshness]
    return 0, [*lines, provenance.BLIND_SPOT]


def scan_output(
    counts: str, repositories: int, *before: str, majors: int = 0
) -> tuple[int, list[str]]:
    """The scan's exit code and lines: `before`, the scan line, which ends with `counts`, and the
    two lines below it."""
    line = (
        f"--- spec-check: 0 blocker(s), {majors} major(s); read 0 services, 0 contracts, "
        f"0 flow messages, 0 tasks, 0 briefs, {repositories} workspace repositories; "
        f"freshness: {counts} ---"
    )
    below = [provenance.BLIND_SPOT, "spec: not given, workspace scan only"]
    return (1 if majors else 0), [*before, line, *below]


MONOREPO: Files = {
    "package.json": '{"name": "top", "workspaces": ["apps/*", "apps/*/parts/*"]}\n',
    "package-lock.json": "{}\n",
    "apps/api/package.json": '{"name": "api"}\n',
    "apps/api/openapi.yaml": api("Api"),
    "apps/web/package.json": '{"name": "web", "scripts": {"test": "jest"}}\n',
    "apps/web/openapi.yaml": api("Web"),
    "apps/web/parts/one/package.json": '{"name": "one"}\n',
}
MONOREPO_ROWS = [
    "| apps/api | - | JavaScript | - | - | - | - | - |",
    "| apps/web | - | JavaScript | - | `npm test` in apps/web | - | - | - |",
    "| apps/web/parts/one | - | JavaScript | - | - | - | - | - |",
]


def test_a_monorepo_prints_what_it_printed_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-14: one old clone while its shared branch moves three times, each
    time fetched: a change with the map's write, a new service inside another, and a change with no
    write of the map. Then a change on a feature branch of the clone with no write of the map."""
    top = hosted(tmp_path, MONOREPO, "top")
    written(capsys, top.seed)
    top.push({})
    top.ws.mkdir()
    git(top.ws, "clone", "-q", top.host.as_uri(), "top")
    calm = [
        looked_up(
            MONOREPO_ROWS,
            "apps/api: unchanged",
            "apps/web: unchanged",
            "apps/web/parts/one: unchanged",
        ),
        scan_output("3 unchanged, 0 changed since read, 0 unknown", 3),
    ]
    assert outputs(capsys, top.clone) == calm
    web = {"apps/web/openapi.yaml": api("Changed")}
    put(top.seed, web)
    written(capsys, top.seed, "--accept", "apps/web")
    top.push({})
    top.fetch()
    assert outputs(capsys, top.clone) == calm, "the shared branch moved with its map"
    top.push({"apps/web/parts/two/package.json": '{"name": "two"}\n'})
    top.fetch()
    assert outputs(capsys, top.clone) == calm, "a new service inside another"
    top.push({"apps/api/openapi.yaml": api("Changed")})
    top.fetch()
    assert outputs(capsys, top.clone) == calm, "the shared branch moved without its map"
    top.feature(web)
    files = "apps/web/openapi.yaml (edited)"
    assert outputs(capsys, top.clone) == [
        looked_up(
            MONOREPO_ROWS,
            "apps/api: unchanged",
            f"apps/web: changed since read: {files}; {clone_state('apps/web')}",
            "apps/web/parts/one: unchanged",
        ),
        scan_output(
            "2 unchanged, 1 changed since read, 0 unknown",
            3,
            f".ai/team-map.md:13: MAJOR changed-since-read: apps/web: {files}",
            f"  {clone_state('apps/web')}",
            majors=1,
        ),
    ]


def test_a_service_with_no_remote_named_origin_prints_what_it_printed_before(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """freshness-shared-branch#TC-41: billing has no remote and the only one of orders is called
    `upstream`, once while both clones agree and once while both differ. On a machine with no git
    nobody can say that billing has no `origin`, so there its shared branch is not known."""
    billing = hosted(tmp_path)
    cloned(billing)
    git(billing.clone, "remote", "remove", "origin")
    orders = hosted(tmp_path, {"openapi.yaml": api("Orders")}, "orders")
    cloned(orders, "-o", "upstream")
    written(capsys, billing.ws)
    rows = [
        "| billing | - | JavaScript | billing/AGENTS.md | `npm test` | A@v1 | - | - |",
        "| orders | - | - | - | - | - | - | - |",
    ]
    calm = outputs(capsys, billing.ws)
    assert calm == [
        looked_up(rows, "billing: unchanged", "orders: unchanged"),
        scan_output("2 unchanged, 0 changed since read, 0 unknown", 2),
    ]
    put(billing.clone, API)
    put(orders.clone, API)
    findings = [
        line
        for at, name in ((12, "billing"), (13, "orders"))
        for line in (
            f".ai/team-map.md:{at}: MAJOR changed-since-read: {name}: {name}/openapi.yaml (edited)",
            f"  {clone_state(name)}",
        )
    ]
    differ = outputs(capsys, billing.ws)
    assert differ == [
        looked_up(
            rows,
            *(
                f"{name}: changed since read: {name}/openapi.yaml (edited); {clone_state(name)}"
                for name in ("billing", "orders")
            ),
        ),
        scan_output(
            "0 unchanged, 2 changed since read, 0 unknown", 2, *findings, majors=2
        ),
    ]
    assert "shared branch" not in f"{calm} {differ}"
    put(billing.clone, {"openapi.yaml": FILES["openapi.yaml"]})
    without_git(tmp_path, monkeypatch)
    missing = "git could not read it here (git was not found)"
    assert said(capsys, billing.ws) == l2(missing)


def test_a_service_whose_clone_cannot_be_judged_is_not_asked_for_its_shared_branch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """freshness-shared-branch#TC-13: a file with a record that is a link out of the workspace, then
    a map with no record of the service. Each line is the one of a kit that asks no shared branch,
    and git starts for neither; the control, the same service before both, starts it."""
    billing = service(tmp_path, capsys)
    starts = starts_recorded(monkeypatch)
    assert said(capsys, billing.ws) == l1()
    assert starts
    put(tmp_path, {"elsewhere.yaml": api("Billing")})
    put(billing.clone, {"openapi.yaml": Link(str(tmp_path / "elsewhere.yaml"))})
    starts.clear()
    unread = "unknown: billing/openapi.yaml cannot be read now"
    assert said(capsys, billing.ws) == unread
    put(billing.clone, {"openapi.yaml": FILES["openapi.yaml"]})
    path = billing.ws / MAP_FILE
    text = path.read_text(encoding="utf-8")
    head, begin, rest = text.partition(f"{provenance.BEGIN}\n")
    assert begin and "service billing" in rest
    path.write_text(f"{head}{begin}{provenance.END}\n", encoding="utf-8")
    absent = "unknown: the provenance block has no entry for billing"
    assert said(capsys, billing.ws) == absent
    assert starts == []


# --- one rule for both sides --------------------------------------------------------------------


def judged(ws: Path) -> provenance.Judged:
    """What the lookup prints billing's line from."""
    block = workspace.find_team_map(ws)
    return service_index.verdicts(ws, block, ["billing"])["billing"]


SHARED_CHANGES: dict[str, Files] = {
    "prose": {"README.md": README.replace("Text.", "Other text.")},
    "a dependency's version": {"package.json": PACKAGE.replace("1.0.0", "2.0.0")},
    "scripts.test": {"package.json": PACKAGE.replace("jest", "vitest")},
    "line endings": {
        "openapi.yaml": api("Billing").replace("\n", "\r\n"),
        "README.md": README.replace("\n", "\r\n"),
    },
    "a code block left open": {"README.md": "```\n## Routes\n"},
    "bytes that are not UTF-8, and no JSON": {
        "README.md": b"\xff\xfe# x",
        "openapi.yaml": b"\xff\xfe",
        "package.json": "{",
    },
    "a new package.json in a new folder, and a tsconfig.json beside it and alone": {
        "libs/k/package.json": "{}\n",
        "libs/k/tsconfig.json": "{}\n",
        "libs/no/tsconfig.json": "{}\n",
    },
    "a tsconfig.json beside a link to a folder that is named package.json": {
        "y/tsconfig.json": "{}\n",
        "y/package.json": Link("../proto"),
    },
    "one in node_modules": {"node_modules/k/package.json": "{}\n"},
    "one in a dot-folder": {".k/package.json": "{}\n"},
    "a renamed .proto": {"proto/a.proto": None, "proto/b.proto": proto("a")},
    "every recorded file": {
        "openapi.yaml": api("Other"),
        "proto/a.proto": proto("other"),
        "package.json": PACKAGE.replace("jest", "other"),
        "package-lock.json": '{"other": 1}\n',
        "apps/ui/package.json": '{"devDependencies": {"typescript": "1"}}\n',
        "README.md": README.replace("/a", "/other"),
        "AGENTS.md": "Test command: `other`\n",
    },
    "a recorded file deleted": {"openapi.yaml": None},
}


def test_the_shared_branch_reads_as_a_fresh_clone_of_it_does(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-25: for each change of the shared branch, the verdict over the
    branch, which a clone that stays as it was reads through git, is the verdict the kit gives
    over the files of a fresh clone. Both states come up, so the two are not equal by being
    empty."""
    billing = service(tmp_path, capsys)
    first = git(billing.seed, "rev-parse", "HEAD").strip()
    through_git: dict[str, provenance.Verdict | None] = {}
    on_the_disk: dict[str, provenance.Verdict | None] = {}
    for at, (change, files) in enumerate(SHARED_CHANGES.items()):
        git(billing.seed, "reset", "-q", "--hard", first)
        put(billing.seed, files)
        # The dot-folder and `node_modules` too, whatever this machine's git ignores.
        git(billing.seed, "add", "-A", "-f")
        git(billing.seed, "commit", "-q", "-m", change)
        git(billing.seed, "push", "-q", "--force", "origin", "main")
        billing.fetch()
        shared = judged(billing.ws).shared
        assert shared is not None, change
        through_git[change] = shared.verdict
        fresh = tmp_path / f"fresh-{at}"
        host = billing.host.as_uri()
        git(tmp_path, "clone", "-q", host, f"{fresh.name}/billing")
        put(fresh, {MAP_FILE.as_posix(): (billing.ws / MAP_FILE).read_bytes()})
        on_the_disk[change] = judged(fresh).clone
    assert through_git == on_the_disk
    states = {verdict.state for verdict in on_the_disk.values() if verdict is not None}
    assert states == {provenance.State.UNCHANGED, provenance.State.CHANGED}


# --- the scan: findings, notes, counts and accepted findings -----------------------------------


def six_clones(
    root: Path, capsys: pytest.CaptureFixture[str], files: Files = FILES
) -> list[Service]:
    """Six services s1 to s6, clones of one host, each fetched once and the map written."""
    hosted(root, files)
    six = [Service(root, f"s{at}", "billing") for at in range(1, 7)]
    for one in six:
        cloned(one)
        one.fetch()
    written(capsys, six[0].ws)
    return six


def note(at: int, name: str, line: str) -> str:
    return f".ai/team-map.md:{at}: note: {name}: {line}"


def finding(at: int, name: str, files: str) -> str:
    return f".ai/team-map.md:{at}: MAJOR changed-since-read: {name}: {files}"


def test_the_two_commands_over_a_service_in_each_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """freshness-shared-branch#TC-31 with two services more: the first four lines, one service
    each, set no exit code, and the scan line counts and names them. Then all six lines:
    freshness-shared-branch#TC-26, freshness-shared-branch#TC-29. Neither command changes a file
    of the workspace, git's own included (freshness-shared-branch#TC-33), and both start git
    alone, with its reading commands alone, though each service holds a `Makefile`
    (freshness-shared-branch#TC-35); the control, a write of the map, starts more. Then all six at
    the first line: the scan line of a kit that asks no shared branch."""
    marker = tmp_path / "ran"
    makefile = f"test:\n\ttouch {marker.as_posix()}\n"
    six = six_clones(tmp_path, capsys, {**FILES, "Makefile": makefile})
    ws = six[0].ws
    git(six[1].clone, "remote", "set-head", "origin", "--delete")
    six[2].feature(API)
    six[3].push(API)
    six[3].fetch()
    edited = [f"{one.name}/openapi.yaml (edited)" for one in six]
    notes = [
        note(14, "s3", l3(edited[2])),
        note(15, "s4", l4(edited[3], name="s4")),
    ]
    rows = [
        f"| {one.name} | - | JavaScript | {one.name}/AGENTS.md | `npm test` | A@v1 | - | - |"
        for one in six
    ]
    first = [
        f"s1: {l1()}",
        f"s2: {l2(no_default('s2'))}",
        f"s3: {l3(edited[2])}",
        f"s4: {l4(edited[3], name='s4')}",
    ]
    one_sided = "1 only your clone differs, 1 only the shared branch differs"
    counts = f"4 unchanged, 0 changed since read, 0 unknown, {one_sided}"
    assert outputs(capsys, ws) == [
        looked_up(rows, *first, f"s5: {l1()}", f"s6: {l1()}"),
        scan_output(f"{counts}; shared branch not known: s2", 6, *notes),
    ]
    six[4].feature(PROTO)
    six[4].fetch()
    six[5].feature(PROTO)
    git(six[5].clone, "remote", "set-head", "origin", "--delete")
    both, blind = (
        l5(edited[4], "s5"),
        l6("s6/proto/a.proto (edited)", no_default("s6"), name="s6"),
    )
    findings = [
        finding(16, "s5", f"{edited[4]} on origin/main"),
        f"  {both.partition(' on origin/main; ')[2]}",
        finding(17, "s6", "s6/proto/a.proto (edited)"),
        f"  {blind.partition(' (edited); ')[2]}",
    ]
    counts = f"2 unchanged, 2 changed since read, 0 unknown, {one_sided}"
    before = entries(ws)
    with monkeypatch.context() as patched:
        starts = starts_recorded(patched)
        assert outputs(capsys, ws) == [
            looked_up(rows, *first, f"s5: {both}", f"s6: {blind}"),
            scan_output(
                f"{counts}; shared branch not known: s2, s6",
                6,
                *findings,
                *notes,
                majors=2,
            ),
        ]
        assert not_reading(starts) == [] and not marker.exists()
        assert {command_of(start)[0] for start in starts} == READING_GIT
        assert entries(ws) == before
        starts.clear()
        written(capsys, ws)
        assert not_reading(starts)
    six[3].push(FILES)
    for one in six:
        git(one.clone, "switch", "-q", "main")
        git(one.clone, "remote", "set-head", "origin", "main")
        one.fetch()
    assert outputs(capsys, ws) == [
        looked_up(rows, *(f"{one.name}: {l1()}" for one in six)),
        scan_output("6 unchanged, 0 changed since read, 0 unknown", 6),
    ]


def scan_lines(run: Run) -> list[str]:
    """What the scan printed above its scan line."""
    at = next(n for n, line in enumerate(run.lines) if line.startswith("--- "))
    return run.lines[:at]


def test_a_difference_of_one_side_is_a_note_and_no_accepted_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-27 with an edit in the clone, then freshness-shared-branch#TC-28
    with a change of the shared branch, which a write of the accepted-findings file leaves out."""
    billing = service(tmp_path, capsys)
    put(billing.clone, API)
    run = scanned(capsys, billing.ws)
    only_clone = note(12, "billing", l3(API_EDITED, "on main"))
    assert (run.code, scan_lines(run)) == (0, [only_clone])
    put(billing.clone, {"openapi.yaml": FILES["openapi.yaml"]})
    billing.push(API)
    billing.fetch()
    run = scanned(capsys, billing.ws)
    only_shared = note(12, "billing", l4(API_EDITED))
    assert (run.code, scan_lines(run)) == (0, [only_shared])
    run = scanned(capsys, billing.ws, "--write-baseline")
    assert run.code == 0 and only_shared in run.lines, run.out
    accepted = (billing.ws / accepted_findings.FILE_NAME).read_text(encoding="utf-8")
    assert "changed-since-read" not in accepted and "billing" not in accepted


def test_an_accepted_finding_is_stale_once_one_side_alone_differs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-29 and freshness-shared-branch#TC-30: a finding while both sides
    differ, accepted by the service's name alone, so it stays accepted when another file changes on
    both. freshness-shared-branch#TC-32: then the entry is stale, once while only the clone differs
    and once while only the shared branch does."""
    billing = service(tmp_path, capsys)
    billing.feature(API)
    billing.push(PROTO)
    billing.fetch()
    run = scanned(capsys, billing.ws)
    said_of_both = f"  {l5(PROTO_EDITED).partition(' on origin/main; ')[2]}"
    found = finding(12, "billing", f"{PROTO_EDITED} on origin/main")
    assert (run.code, scan_lines(run)) == (1, [found, said_of_both])
    assert scanned(capsys, billing.ws, "--write-baseline").code == 0
    committed(billing.clone, {"apps/ui/package.json": None})
    billing.push({"openapi.yaml": api("Other")})
    billing.fetch()
    run = scanned(capsys, billing.ws, "--baseline")
    found = finding(12, "billing", f"{API_EDITED}, {PROTO_EDITED} on origin/main")
    lines = [f"pre-existing: {found}", said_of_both]
    assert (run.code, scan_lines(run)) == (0, lines)
    billing.push(FILES)
    billing.fetch()
    stale = (
        "stale: .ai/team-map.md: changed-since-read: billing (accepted 1, found 0); it still "
        "accepts the next changed-since-read finding of this service until --write-baseline "
        "writes the accepted-findings file again"
    )
    run = scanned(capsys, billing.ws, "--baseline")
    files = f"billing/apps/ui/package.json (gone), {API_EDITED}"
    assert (run.code, scan_lines(run)) == (0, [note(12, "billing", l3(files)), stale])
    git(billing.clone, "switch", "-q", "main")
    billing.push(API)
    billing.fetch()
    run = scanned(capsys, billing.ws, "--baseline")
    assert (run.code, scan_lines(run)) == (
        0,
        [note(12, "billing", l4(API_EDITED)), stale],
    )


# --- nothing started, fetched or written --------------------------------------------------------

# The settings of a repository that can name a program, and the hooks a reading git could run.
PROGRAM_SETTINGS = (
    "core.fsmonitor",
    "core.pager",
    "pager.ls-tree",
    "core.sshCommand",
    "core.editor",
    "core.askPass",
    "core.alternateRefsCommand",
    "filter.planted.clean",
    "filter.planted.smudge",
    "filter.planted.process",
    "diff.planted.textconv",
    "diff.planted.command",
    "diff.external",
    "uploadpack.packObjectsHook",
    "credential.helper",
    "gpg.program",
)
HOOKS = (
    "post-index-change",
    "reference-transaction",
    "post-checkout",
    "pre-commit",
    "fsmonitor-watchman",
)


def planted_program(path: Path, marker: Path, then: str = "") -> str:
    """A program at `path` that says in `marker` that it ran; it reads nothing, so no run waits."""
    path.write_text(f'#!/bin/sh\necho ran >> "{marker}"\n{then}\n', encoding="utf-8")
    path.chmod(0o755)
    return path.as_posix()


def test_no_program_that_the_services_settings_name_is_started(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-34: a program in each setting that can name one, and in five
    hooks, in a service whose shared branch differs, so that git reads its list, its attributes
    and its files. Neither command starts one; the control, `git status`, does."""
    attributes = "*.ts filter=planted diff=planted\n*.yaml diff=planted\n"
    billing = service(tmp_path, capsys, {**FILES, ".gitattributes": attributes})
    billing.push(API)
    billing.fetch()
    marker = tmp_path / "ran"
    program = planted_program(tmp_path / "planted.sh", marker)
    for setting in PROGRAM_SETTINGS:
        git(billing.clone, "config", setting, program)
    for hook in HOOKS:
        shutil.copy(program, billing.clone / ".git" / "hooks" / hook)
    # Its time is not the one git noted, so git reads the file again, through its filter.
    os.utime(billing.clone / "src" / "app.ts", (1, 1))
    assert said(capsys, billing.ws) == l4(API_EDITED)
    assert scanned(capsys, billing.ws).code == 0
    assert not marker.exists()
    subprocess.run(["git", "status"], cwd=billing.clone, capture_output=True)
    assert marker.exists()


def monorepo(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Service:
    """A repository with three service folders and their map, cloned once, by its path, so that each
    object is a file of its own."""
    top = hosted(tmp_path, MONOREPO, "top")
    written(capsys, top.seed)
    top.push({"other/notes.md": "Notes\n"})
    top.ws.mkdir()
    git(top.ws, "clone", "-q", str(top.host), "top")
    return top


def test_no_program_that_a_monorepos_settings_name_is_started(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-34 in a monorepo, whose tracked files both commands list with
    `git ls-files`: the same programs in the settings and hooks of the one repository. The control,
    a plain `git ls-files`, starts one."""
    top = monorepo(tmp_path, capsys)
    calm = outputs(capsys, top.clone)
    assert calm[1][0] == 0, calm
    marker = tmp_path / "ran"
    program = planted_program(tmp_path / "planted.sh", marker)
    put(top.clone / ".git", {"info/attributes": "* filter=planted diff=planted\n"})
    for setting in PROGRAM_SETTINGS:
        git(top.clone, "config", setting, program)
    for hook in HOOKS:
        shutil.copy(program, top.clone / ".git" / "hooks" / hook)
    assert outputs(capsys, top.clone) == calm
    assert not marker.exists()
    subprocess.run(["git", "ls-files"], cwd=top.clone, capture_output=True)
    assert marker.exists()


def test_preflight_starts_only_the_filter_that_the_settings_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What `SECURITY.md` says of `team-project preflight`, in the monorepo of the test above with one
    file whose time is new: it starts none of the other programs, and the filter it does start."""
    top = monorepo(tmp_path, capsys)
    marker = tmp_path / "ran"
    program = planted_program(tmp_path / "planted.sh", marker)
    put(top.clone / ".git", {"info/attributes": "* filter=planted diff=planted\n"})
    filters = [name for name in PROGRAM_SETTINGS if name.startswith("filter.")]
    for setting in PROGRAM_SETTINGS:
        if setting not in filters:
            git(top.clone, "config", setting, program)
    for hook in HOOKS:
        shutil.copy(program, top.clone / ".git" / "hooks" / hook)
    os.utime(top.clone / "package.json", (1, 1))
    preflight = ["team-project", "preflight", "--project", str(top.clone)]
    assert main(preflight) == 0, capsys.readouterr().out
    assert not marker.exists()
    git(top.clone, "config", "filter.planted.clean", program)
    main(preflight)
    assert marker.exists()


def clone_of_a_part(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """A clone of a monorepo that holds a part of the folders and of the objects. Its list of tracked
    files names a folder it does not hold, which git fetches by itself. What git answers without the
    fetch depends on its version, a list or a crash, so no case compares what is printed."""
    copy = monorepo(tmp_path, capsys).clone
    git(copy, "sparse-checkout", "set", "--cone", "--sparse-index", ".ai", "apps")
    gone = git(copy, "rev-parse", "HEAD:other").strip()
    (copy / ".git" / "objects" / gone[:2] / gone[2:]).unlink()
    for setting, value in {
        "core.repositoryFormatVersion": "1",
        "extensions.partialClone": "origin",
        "remote.origin.promisor": "true",
    }.items():
        git(copy, "config", setting, value)
    return copy


def test_the_list_of_tracked_files_fetches_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-37, the fetch that `git ls-files` makes by itself, over a clone
    that holds a part of a monorepo. The fetch would start the program that a setting names; the
    control, a plain `git ls-files`, starts it."""
    copy, marker = clone_of_a_part(tmp_path, capsys), tmp_path / "ran"
    program = planted_program(tmp_path / "planted.sh", marker)
    git(copy, "config", "remote.origin.uploadpack", program)
    for command in ("team-map", "spec-check"):
        main([command, "--workspace", str(copy)])
    assert not marker.exists()
    subprocess.run(["git", "ls-files"], cwd=copy, capture_output=True)
    assert marker.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="the older git is a script")
@pytest.mark.parametrize(
    ("settings", "allowed"),
    [
        ({"remote.origin.url": "::x", "alias.remote-": "!'{program}'"}, ""),
        (
            {
                "remote.origin.vcs": "_",
                "help.autocorrect": "-1",
                "alias.remote-a": "!'{program}'",
            },
            "_",
        ),
    ],
    ids=["an-empty-name", "a-near-name"],
)
def test_with_an_older_git_the_list_starts_no_program_named_as_a_transport(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    settings: dict[str, str],
    allowed: str,
) -> None:
    """freshness-shared-branch#TC-37 with a git before 2.45, which does not know GIT_NO_LAZY_FETCH:
    the two ways of tests/test_git_objects.py in which settings name a program as the transport of
    the fetch. The control is git itself, with the list of allowed transports alone."""
    copy, marker = clone_of_a_part(tmp_path, capsys), tmp_path / "ran"
    program = planted_program(tmp_path / "planted.sh", marker)
    for setting, value in settings.items():
        git(copy, "config", setting, value.format(program=program))
    older = tmp_path / "older" / "git"
    older.parent.mkdir()
    older.write_text(
        f"#!/bin/sh\nunset GIT_NO_LAZY_FETCH\nexec '{shutil.which('git')}' \"$@\"\n",
        encoding="utf-8",
    )
    older.chmod(0o755)
    # Process state: the kit looks for git on the search path.
    monkeypatch.setenv("PATH", f"{older.parent}{os.pathsep}{os.environ['PATH']}")
    for command in ("team-map", "spec-check"):
        main([command, "--workspace", str(copy)])
    assert not marker.exists()
    subprocess.run(
        ["git", "ls-files"],
        cwd=copy,
        env={**os.environ, "GIT_ALLOW_PROTOCOL": allowed},
        capture_output=True,
    )
    assert marker.exists()


@pytest.mark.parametrize("missing", ["blob:none", "tree:0"])
def test_nothing_is_fetched_into_a_partial_clone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], missing: str
) -> None:
    """freshness-shared-branch#TC-37: a clone that holds no content of the files it does not show,
    and one that holds no list of a folder either. The shared branch moved and was fetched, so
    its new objects are at `origin` alone, which can be reached. Neither command adds an object nor
    starts the program that stands for `origin`'s side of a fetch; the control, plain
    `git cat-file`, does both."""
    billing = hosted(tmp_path)
    for setting in ("allowFilter", "allowAnySHA1InWant"):
        git(billing.host, "config", f"uploadpack.{setting}", "true")
    cloned(billing, f"--filter={missing}")
    written(capsys, billing.ws)
    billing.push(API)
    billing.fetch()
    marker = tmp_path / "ran"
    program = planted_program(
        tmp_path / "planted.sh", marker, 'exec git upload-pack "$@"'
    )
    git(billing.clone, "config", "remote.origin.uploadpack", program)
    store = billing.clone / ".git" / "objects"
    before = entries(store)
    assert said(capsys, billing.ws) == l2(NOT_WHOLE)
    assert scanned(capsys, billing.ws).code == 0
    assert entries(store) == before and not marker.exists()
    assert git(billing.clone, "cat-file", "blob", "origin/main:openapi.yaml")
    assert marker.exists() and entries(store) != before


# The provenance block of billing as the kit wrote it before it asked a shared branch.
EARLIER_RECORDS = """\
service billing
kit Language JavaScript
kit Rules file billing/AGENTS.md
kit Test command `npm test`
kit Produces A@v1
file AGENTS.md sha256:4a790fbf1723273d
file README.md sha256:e72680534181a724
file apps/ui/package.json sha256:017fedd863c0e23c
file openapi.yaml sha256:0bedd18f131c7259
file package-lock.json
file package.json sha256:80e92fcb7402b989
file proto/a.proto sha256:a7f7829dd88ec7e2
"""


def test_the_map_keeps_its_format(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """freshness-shared-branch#TC-38: a write puts down the records an earlier kit put down for the
    same files, byte for byte; read back they agree with the clone, and a second write changes
    nothing."""
    billing = service(tmp_path, capsys)
    path = billing.ws / MAP_FILE
    text = path.read_bytes()
    block = f"{provenance.BEGIN}\n{EARLIER_RECORDS}{provenance.END}\n"
    assert text.endswith(block.encode())
    assert judged(billing.ws).clone.state is provenance.State.UNCHANGED
    written(capsys, billing.ws)
    assert path.read_bytes() == text


# What starts a program from Python, by module: a name of `os` counts only when it starts one.
STARTING_MODULES = frozenset(("subprocess", "pty", "multiprocessing", "asyncio"))
STARTING_OS = re.compile(
    r"system|popen|startfile|fork(?:pty)?|(?:exec|spawn|posix_spawn).*"
)


def ways_to_start(source: str) -> list[str]:
    """Each way to start a program that `source` holds, in the order of its lines: an import of a
    module that can, a name of `os` that does, and each command word given to `_git`, the runner
    of `git_objects`, as `git <word>`."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.stmt, ast.expr)):
            continue
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [name.name for name in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            names = [f"os.{name.name}" for name in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            names = [f"{node.value.id}.{node.attr}"] if node.value.id == "os" else []
        elif isinstance(node, ast.Call) and ast.unparse(node.func).endswith("_git"):
            word = node.args[1] if len(node.args) > 1 else None
            known = isinstance(word, ast.Constant)
            found.append((node.lineno, f"git {word.value if known else '?'}"))
        for name in names:
            module, _, part = name.partition(".")
            if module in STARTING_MODULES or (
                module == "os" and STARTING_OS.fullmatch(part)
            ):
                found.append((node.lineno, name))
    return [way for _, way in sorted(found)]


def test_the_modules_of_a_freshness_start_git_through_the_one_runner() -> None:
    """freshness-shared-branch#TC-36: of the modules that judge a service, `shared_branch` and
    `link_text` give the runner of `git_objects` one reading command of their own each, and the
    others start nothing. The scan finds each way planted in a copy of the source."""
    folder = Path(provenance.__file__).parent
    source = {
        name: (folder / f"{name}.py").read_text(encoding="utf-8")
        for name in (
            "shared_branch",
            "link_text",
            "provenance",
            "spec_check",
            "git_objects",
        )
    }
    assert ways_to_start(source["shared_branch"]) == ["git rev-parse"]
    assert ways_to_start(source["link_text"]) == ["git config"]
    assert ways_to_start(source["provenance"]) == []
    assert ways_to_start(source["spec_check"]) == []
    runner, *words = ways_to_start(source["git_objects"])
    assert runner == "subprocess"
    assert {word.removeprefix("git ") for word in words} == READING_GIT
    planted = (
        "\nimport subprocess\n"
        "from os import execv\n"
        'os.system("git fetch")\n'
        '_git(top, "fetch", "origin")\n'
        "_git(top, *words)\n"
    )
    assert ways_to_start(source["shared_branch"] + planted) == [
        "git rev-parse",
        "subprocess",
        "os.execv",
        "os.system",
        "git fetch",
        "git ?",
    ]
