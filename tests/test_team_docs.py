"""`team-docs`: which team docs may be out of date, and what changed in them (team-progress-and-docs,
design 5).

Every case drives the real CLI over real repositories in the test's own folder: the hosts are bare
repositories, and each checkout is a clone of one. The report is read back here by `listed`, which knows
its headings and nothing else. An expected number comes from what the case planted.

An autouse fixture points git at a global configuration of the test's own that allows no web address
and starts no maintenance, whose lock file could appear between two readings of a repository.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import time
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

import pytest
from test_git_objects import NO_MAINTENANCE, fetch_file, way_out
from test_git_objects import run as in_a_shell
from test_team_project import (
    IDENTITY,
    NO_NETWORK,
    SPECS_LOCATION,
    Run,
    git,
    map_text,
    repository,
    snapshot,
    url,
    write,
)
from test_team_project_where import (
    LAYOUTS,
    MAP,
    SET_HEAD,
    Team,
    add_submodule,
    made,
    unreadable_settings,
    with_the_address_of_the_map,
)

from lemmi_ai_kit import doc_header
from lemmi_ai_kit.cli import main

KIT = ".ai/team-kit.toml"
MAPPED = ("api", "web", "billing")  # the last one is in the map and nowhere else
OLD, MID, NEW = date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1)
OUTDATED = "May be out of date"
NOT_CHECKED = "Not checked"
NO_CODE = "Describes no code"
UNCHANGED = "Unchanged"
SERVICES = "Services"
UNREAD = "Not readable"
Form = Literal["NFC", "NFD"]  # how git may hold a letter with an accent
FORMS: tuple[Form, Form] = ("NFC", "NFD")
NO_AS_OF = "no readable As of"
CHANGE_LINE_RE = re.compile(r"- [0-9]{4}-")
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX files only")
NOT_FOR_ROOT = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="this user reads every file"
)


@pytest.fixture(autouse=True)
def own_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    # Process state: git reads these two variables, so the developer's own git settings stay out
    # of every case.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The folder of every case: links resolved, with a space and letters outside ASCII."""
    folder = tmp_path.resolve() / "\u00c9quipe \u043e\u043f\u043b\u0430\u0442\u0430"
    folder.mkdir()
    return folder


# --- a team with services that have a history -----------------------------------------------


def commit(folder: Path, day: date = NEW) -> str:
    """Everything in `folder` as one commit made on `day`; its id."""
    git(folder, "add", "-A")
    noon = f"{day.isoformat()}T12:00:00 +0000"
    done = subprocess.run(
        ["git", *IDENTITY, "commit", "-q", "--allow-empty", "-m", "a change"],
        cwd=folder,
        capture_output=True,
        env={**os.environ, "GIT_COMMITTER_DATE": noon},
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return git(folder, "rev-parse", "HEAD").strip()


def seed_of(team: Team, service: str) -> tuple[Path, str]:
    """The repository that feeds the host of `service`, and the folder of the service in it."""
    seeds = team.host.parent.parent / "seed"
    return (
        (seeds / "team", service)
        if team.layout == "monorepo"
        else (seeds / service, ".")
    )


def clone_of(team: Team, service: str) -> Path:
    return team.project if team.layout == "monorepo" else team.services / service


def push(team: Team, seed: Path) -> None:
    git(seed, "push", "-q", str(team.host.parent / f"{seed.name}.git"), "HEAD:main")


def land(
    team: Team,
    service: str,
    files: Mapping[str, str | None],
    day: date = NEW,
    fetched: bool = True,
) -> str:
    """A commit on the default branch of the host, None taking a file away, and fetched by the
    member's clone; its id."""
    seed, inside = seed_of(team, service)
    for path, text in files.items():
        if text is None:
            (seed / inside / path).unlink()
        else:
            write(seed / inside / path, text)
    made_now = commit(seed, day)
    push(team, seed)
    if fetched:
        git(clone_of(team, service), "fetch", "-q", "origin")
    return made_now


CODE = {
    "src/orders/a.py": "a\n",
    "src/pay/b.py": "b\n",
    "src/stock/c.py": "c\n",
}


def world(root: Path, layout: str = "parent") -> Team:
    """A team in `layout` with `api` and `web` cloned, and `billing` in the map alone. The team's own
    files are committed on the host too."""
    team = made(root, layout)
    seed = root / "seed" / "team"
    address = "-" if layout == "monorepo" else None
    rows = [(name, address or url(name)) for name in MAPPED]
    location = (SPECS_LOCATION,) if layout == "specs" else ()
    write(seed / MAP, map_text(rows, *location))
    own = "/*/\n!/.ai/\n!/docs/\n!/handbook/\n"
    services = "!/api/\n!/web/\n" if layout == "monorepo" else ""
    write(seed / ".gitignore", own + services)
    commit(seed, OLD)
    push(team, seed)
    git(team.project, "pull", "-q", "--ff-only")
    return team


def doc(as_of: str | None, owner: str | None = "octocat", changes: str = "") -> str:
    lines = [
        *([] if owner is None else [f"- Owner: {owner}"]),
        "- Version: 2026-11-02",
        *([] if as_of is None else [f"- As of: {as_of}"]),
    ]
    first = "- 2026-11-02, octocat: first version, because services share it\n"
    top = "\n".join(lines)
    return f"# A doc\n\n{top}\n\nText.\n\n## Changes\n\n{changes or first}"


def put(team: Team, name: str, text: str) -> str:
    """A doc on the member's disk; its name in the report."""
    write(team.project / "docs" / name, text)
    return f"docs/{name}"


def one_service(root: Path) -> tuple[Team, str]:
    """A team, and the commit in which `api` got its code."""
    team = world(root)
    return team, land(team, "api", CODE, OLD)


# --- the command, and the report as a person reads it ---------------------------------------


def docs(
    capsys: pytest.CaptureFixture[str], action: str, team: Team, *more: str
) -> Run:
    return docs_at(capsys, action, team.project, *more)


def docs_at(
    capsys: pytest.CaptureFixture[str], action: str, project: Path, *more: str
) -> Run:
    code = main(["team-docs", action, "--project", str(project), *more])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def listed(run: Run) -> dict[str, dict[str, str]]:
    """The entries of each section, by the name in code each begins with, in their order; an entry
    is its line and the indented ones below it."""
    found: dict[str, dict[str, str]] = {}
    section = entry = ""
    for line in run.lines:
        if line.startswith("## "):
            section = line.removeprefix("## ")
            found[section] = {}
        elif line.startswith("- ") and not CHANGE_LINE_RE.match(line):
            named = re.match(r"- `([^`]+)`", line)
            assert named is not None, line
            entry = named[1]
            assert entry not in found[section], line
            found[section][entry] = line
        elif line.startswith("  - "):
            found[section][entry] += f"\n{line}"
    return found


def names(run: Run, section: str) -> list[str]:
    return list(listed(run).get(section, {}))


def counted(run: Run, what: str) -> int:
    (number,) = re.findall(rf"{re.escape(what)}: (\d+)\.", run.out)
    return int(number)


def counts(run: Run) -> tuple[int, int, int]:
    """Docs read, files without header lines, files that could not be read."""
    without, unread = "Files without header lines", "Files that could not be read"
    return counted(run, "Docs read"), counted(run, without), counted(run, unread)


def verdict(run: Run, name: str) -> tuple[str, str]:
    """The one section of the four that names the doc, and its line there."""
    found = [
        (section, lines[name])
        for section, lines in listed(run).items()
        if name in lines and section not in (SERVICES, UNREAD)
    ]
    assert len(found) == 1, run.out + run.err
    return found[0]


def judged(
    capsys: pytest.CaptureFixture[str], team: Team, as_of: str, *more: str
) -> tuple[Run, str, str]:
    """The run for one doc with `as_of`, its verdict and its line."""
    name = put(team, "one.md", doc(as_of))
    run = docs(capsys, "stale", team, "--doc", name, *more)
    return run, *verdict(run, name)


# --- the four verdicts ----------------------------------------------------------------------


@pytest.mark.parametrize("layout", LAYOUTS)
def test_each_doc_gets_the_verdict_of_its_entries_in_every_layout(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-progress-and-docs#TC-66"""
    team = world(root, layout)
    base = land(team, "api", CODE, OLD)
    put(team, "1-unchanged.md", doc(f"api {base[:7]} src/orders"))
    put(team, "2-changed.md", doc(f"api {base[:7]} src/orders, src/pay"))
    put(team, "3-deleted.md", doc(f"api {base[:7]} src/stock"))
    put(team, "4-both.md", doc(f"api {base[:7]} src/pay; billing {base[:7]} src"))
    put(team, "5-half.md", doc(f"api {base[:7]} src/orders; billing {base[:7]} src"))
    put(team, "6-no-code.md", doc("2026-10-05"))
    before = docs(capsys, "stale", team)
    assert names(before, OUTDATED) == [], before.out  # the control
    assert counted(before, UNCHANGED) == 3, before.out

    land(team, "api", {"src/pay/b.py": "other\n", "src/stock/c.py": None})
    run = docs(capsys, "stale", team)
    assert run.code == 0, run.err
    out = listed(run)
    changed = ["docs/2-changed.md", "docs/3-deleted.md", "docs/4-both.md"]
    assert list(out[OUTDATED]) == changed
    assert "`src/pay`" in out[OUTDATED][changed[0]]
    assert "src/orders" not in out[OUTDATED][changed[0]]
    assert "`src/stock`" in out[OUTDATED][changed[1]]
    assert "`billing`" in out[OUTDATED][changed[2]]
    assert "`billing`" not in out[OUTDATED][changed[1]]
    assert list(out[NOT_CHECKED]) == ["docs/5-half.md"]
    assert "`billing`" in out[NOT_CHECKED]["docs/5-half.md"]
    assert list(out[NO_CODE]) == ["docs/6-no-code.md"]
    assert "2026-10-05" in out[NO_CODE]["docs/6-no-code.md"]
    assert counted(run, UNCHANGED) == 1
    assert "1-unchanged" not in run.out
    assert counts(run) == (6, 0, 0)


def test_the_oldest_as_of_comes_first_with_its_owner(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-67; with several entries the oldest commit counts, and docs of one
    day stand in the order of their names."""
    team = world(root)
    old = land(team, "api", CODE, OLD)
    mid = land(team, "api", {"src/new.py": "x\n"}, MID)
    web = land(team, "web", {"src/page.py": "x\n"}, NEW)
    late = land(team, "api", {"src/newer.py": "x\n"}, NEW)
    put(team, "a.md", doc(f"api {late[:9]} src/pay", owner="hubot"))
    put(team, "b.md", doc(f"api {mid} src/pay", owner="octocat"))
    put(team, "z.md", doc(f"web {web[:8]} src; api {old[:8]} src/pay", owner="mona"))
    put(team, "c.md", doc(f"api {mid} src/pay", owner="mona"))
    land(team, "api", {"src/pay/b.py": "other\n"})
    run = docs(capsys, "stale", team)
    assert run.code == 0, run.err
    lines = listed(run)[OUTDATED]
    assert list(lines) == ["docs/z.md", "docs/b.md", "docs/c.md", "docs/a.md"]
    owners = ["mona", "octocat", "mona", "hubot"]
    days = [OLD, MID, MID, NEW]
    for line, owner, day in zip(lines.values(), owners, days, strict=True):
        assert f"`{owner}`" in line and day.isoformat() in line, line
    services = listed(run)[SERVICES]
    assert list(services) == ["api", "web"]
    assert all("`main`" in line for line in services.values()), run.out


def test_each_service_that_a_doc_is_listed_for_has_a_line_of_its_own_below_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The services that changed first, then those that were not checked; one that did not change has
    no line."""
    team = world(root)
    api = land(team, "api", CODE, OLD)
    web = land(team, "web", {"src/page.py": "x\n", "lib/d.py": "d\n"}, OLD)
    entries = (
        f"billing {api[:7]} src",
        f"api {api[:7]} src/orders, src/pay, src/stock",
        f"web {web[:7]} src",
    )
    put(team, "one.md", doc("; ".join(entries)))
    put(team, "two.md", doc(f"web {web[:7]} lib; api {api[:7]} src/pay"))
    land(team, "api", {"src/pay/b.py": "other\n", "src/stock/c.py": None})
    land(team, "web", {"src/page.py": "other\n"})
    run = docs(capsys, "stale", team)
    assert run.code == 0, run.err
    section = run.lines[run.lines.index(f"## {OUTDATED}") + 2 :]
    without_why = [line.partition("checked: ")[0] for line in section]
    assert without_why[: section.index("")] == [
        f"- `docs/one.md` (owner `octocat`, as of {OLD}):",
        "  - `api` changed in `src/pay`, `src/stock`",
        "  - `web` changed in `src`",
        "  - `billing` was not ",
        f"- `docs/two.md` (owner `octocat`, as of {OLD}):",
        "  - `api` changed in `src/pay`",
    ]


def in_the_working_copy(team: Team) -> None:
    write(team.services / "api" / "src" / "pay" / "b.py", "other\n")


def on_a_local_branch(team: Team) -> None:
    api = team.services / "api"
    git(api, "switch", "-q", "-c", "change")
    in_the_working_copy(team)
    commit(api)


def on_the_host_and_not_fetched(team: Team) -> None:
    land(team, "api", {"src/pay/b.py": "other\n"}, fetched=False)


@pytest.mark.parametrize(
    "change", [in_the_working_copy, on_a_local_branch, on_the_host_and_not_fetched]
)
def test_only_the_default_branch_as_last_fetched_counts(
    root: Path, capsys: pytest.CaptureFixture[str], change: Callable[[Team], None]
) -> None:
    """team-progress-and-docs#TC-68; the control is the same change, landed and fetched."""
    team, base = one_service(root)
    set_day(team, date(2026, 11, 3))
    change(team)
    run, section, _ = judged(capsys, team, f"api {base[:7]} src/pay")
    assert (run.code, section) == (0, UNCHANGED), run.out
    assert "2026-11-03" in listed(run)[SERVICES]["api"]
    land(team, "api", {"src/pay/b.py": "a third text\n"})
    assert judged(capsys, team, f"api {base[:7]} src/pay")[1] == OUTDATED


def test_one_doc_is_judged_as_it_is_on_disk_and_with_a_ref_as_it_is_there(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-69, for a doc that was edited in a worktree."""
    team, base = one_service(root)
    land(team, "api", {"src/pay/b.py": "other\n"})
    seed = root / "seed" / "team"
    for name in ("one", "two", "three", "four"):
        write(seed / f"docs/flows/{name}.md", doc(f"api {base[:7]} src/orders"))
    commit(seed)
    push(team, seed)
    git(team.project, "pull", "-q", "--ff-only")
    change = team.project / ".ai" / "tmp" / "changes" / "one"
    git(team.project, "worktree", "add", "-q", "-b", "change", str(change))
    name = "docs/flows/one.md"
    write(change / name, doc(f"api {base[:7]} src/pay"))

    edited = docs_at(capsys, "stale", change, "--doc", name)
    assert verdict(edited, name)[0] == OUTDATED
    assert "two" not in edited.out and counts(edited) == (1, 0, 0)
    absolute = docs_at(capsys, "stale", change, "--doc", str(change / name))
    assert absolute == edited

    whole = docs_at(capsys, "stale", change, "--ref", "default")
    assert (names(whole, OUTDATED), counted(whole, UNCHANGED)) == ([], 4), whole.out
    both = docs_at(capsys, "stale", change, "--doc", name, "--ref", "default")
    assert (verdict(both, name)[0], counts(both)) == (UNCHANGED, (1, 0, 0))


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_the_services_are_found_from_a_worktree_of_the_team_project(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-progress-and-docs#TC-05"""
    team = world(root, layout)
    base = land(team, "api", CODE, OLD)
    change = team.project / ".ai" / "tmp" / "changes" / "payment-flow"
    git(team.project, "worktree", "add", "-q", "-b", "payment-flow", str(change))
    write(change / "docs/flows/payment.md", doc(f"api {base[:7]} src/pay"))
    assert main(["team-project", "where", "--from", str(change)]) == 0
    where = capsys.readouterr().out.splitlines()
    assert f"services folder: {team.services}" in where
    run = docs_at(capsys, "stale", change, "--doc", "docs/flows/payment.md")
    assert verdict(run, "docs/flows/payment.md")[0] == UNCHANGED, run.out


# --- a service that cannot be read ----------------------------------------------------------


def not_cloned(team: Team, base: str) -> str:
    return f"billing {base[:7]} src"


def a_commit_the_clone_lacks(team: Team, _base: str) -> str:
    late = land(team, "api", {"src/pay/b.py": "other\n"}, fetched=False)
    return f"api {late[:7]} src/pay"


def a_path_that_never_was(team: Team, base: str) -> str:
    quiet = git(team.services / "api", "diff", base, "origin/main", "--", "src/typo")
    assert quiet == ""  # git itself reports no difference
    return f"api {base[:7]} src/orders, src/typo"


def the_doc_says_so(_team: Team, _base: str) -> str:
    return "api not checked"


def no_default_branch(team: Team, base: str) -> str:
    git(team.services / "api", "remote", "set-head", "origin", "--delete")
    return f"api {base[:7]} src/orders"


def not_in_the_map(_team: Team, base: str) -> str:
    return f"shop {base[:7]} src/orders"


def no_remote(team: Team, base: str) -> str:
    git(team.services / "api", "remote", "rename", "origin", "elsewhere")
    return f"api {base[:7]} src/orders"


def no_repository(team: Team, base: str) -> str:
    api = team.services / "api"
    (api / ".git").rename(team.services.parent / "away")
    return f"api {base[:7]} src/orders"


def cloned_under_another_name(team: Team, base: str) -> str:
    """`team-project status` calls it `present, other folder`: to rename, not to clone again."""
    (team.services / "api").rename(team.services / "api-of-mine")
    return f"api {base[:7]} src/orders"


def a_file_in_its_place(team: Team, base: str) -> str:
    write(team.services / "billing", "no folder\n")
    return f"billing {base[:7]} src/orders"


def the_id_of_a_file(team: Team, base: str) -> str:
    blob = git(team.services / "api", "rev-parse", f"{base}:src/pay/b.py").strip()
    return f"api {blob} src/orders"


def below_a_file(_team: Team, base: str) -> str:
    return f"api {base[:7]} src/pay/b.py/deeper"


def a_branch_whose_commit_is_lost(team: Team, base: str) -> str:
    refs = team.services / "api" / ".git" / "refs" / "remotes" / "origin"
    (refs / "main").write_text(f"{'1' * 40}\n", encoding="utf-8")
    return f"api {base[:7]} src/orders"


@pytest.mark.parametrize(
    ("cause", "said"),
    [
        (not_cloned, "no clone of the service under its name"),
        (cloned_under_another_name, "`team-project status` says what to do"),
        (a_commit_the_clone_lacks, "git fetch origin"),
        (a_path_that_never_was, "`src/typo`"),
        (the_doc_says_so, "the doc says"),
        (no_default_branch, SET_HEAD),
        (not_in_the_map, "team map"),
        (no_remote, "no remote origin"),
        (no_repository, "not a git repository"),
        (a_file_in_its_place, "no folder"),
        (the_id_of_a_file, "no commit"),
        (below_a_file, "`src/pay/b.py/deeper`"),
        (a_branch_whose_commit_is_lost, "could not read it"),
    ],
)
def test_what_cannot_be_compared_is_not_checked_and_says_why(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    cause: Callable[[Team, str], str],
    said: str,
) -> None:
    """team-progress-and-docs#TC-70 and more causes; the control is a sound entry in the same place."""
    team, base = one_service(root)
    assert judged(capsys, team, f"api {base[:7]} src/orders")[1] == UNCHANGED
    run, section, line = judged(capsys, team, cause(team, base))
    assert (run.code, section) == (0, NOT_CHECKED), run.out + run.err
    assert said in line, line
    assert counts(run) == (1, 0, 0)


def test_a_change_is_told_beside_a_path_of_the_same_entry_that_never_was(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#CH-15: a change that is certain is not hidden by a path that nobody can
    check, and without one the entry is not checked."""
    team, base = one_service(root)
    entry = f"api {base[:7]} src/typo, src/pay, src/orders"
    assert judged(capsys, team, entry)[1] == NOT_CHECKED
    land(team, "api", {"src/pay/b.py": "other\n", "src/typo": "there now\n"})
    run, section, line = judged(capsys, team, entry)
    assert (run.code, section) == (0, OUTDATED), run.out
    changed, _, rest = line.partition("not checked")
    assert "`src/pay`" in changed and "src/typo" not in changed, line
    assert "`src/typo`" in rest and "src/pay" not in rest, line
    assert "src/orders" not in line
    # The one that never was is named after a change too.
    _, section, line = judged(capsys, team, f"api {base[:7]} src/pay, src/typo")
    assert (section, "`src/typo` did not exist" in line) == (OUTDATED, True), line
    # A path that came later, and one that never was, are no change.
    assert judged(capsys, team, f"api {base[:7]} src/typo")[1] == NOT_CHECKED


def test_a_default_branch_that_is_gone_is_named_with_the_way_out_and_left_alone(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-71"""
    team, base = one_service(root)
    web = land(team, "web", CODE, OLD)
    api = team.services / "api"
    host = team.host.parent / "api.git"
    git(host, "branch", "-m", "main", "trunk")
    git(api, "fetch", "-q", "--prune")
    put(team, "api.md", doc(f"api {base[:7]} src/orders"))
    put(team, "web.md", doc(f"web {web[:7]} src/orders"))
    before = snapshot(root)
    run = docs(capsys, "stale", team)
    assert snapshot(root) == before
    assert run.code == 0, run.err
    line = listed(run)[NOT_CHECKED]["docs/api.md"]
    assert SET_HEAD in line and str(api) in line
    assert counted(run, UNCHANGED) == 1
    assert "`main`" not in listed(run)[SERVICES]["api"]

    assert in_a_shell(api, *way_out(api)[1:]) == 0
    assert counted(docs(capsys, "stale", team), UNCHANGED) == 2


def test_a_commit_of_the_members_own_branch_is_not_checked(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-72: the path is the same in both. A commit that reached the default
    branch through a merge alone is on it."""
    team, _ = one_service(root)
    api = team.services / "api"
    git(api, "pull", "-q")
    git(api, "switch", "-q", "-c", "change")
    write(api / "src" / "other.py", "x\n")
    own = commit(api)
    run, section, line = judged(capsys, team, f"api {own[:7]} src/orders")
    assert (run.code, section) == (0, NOT_CHECKED), run.out
    assert "`main`" in line and own[:7] in line, line

    seed, _ = seed_of(team, "api")
    git(seed, "fetch", "-q", str(api), "change")
    write(seed / "src" / "main-only.py", "x\n")
    commit(seed)
    git(seed, "merge", "-q", "--no-ff", "-m", "merge", "FETCH_HEAD")
    push(team, seed)
    git(api, "fetch", "-q", "origin")
    on_main = git(api, "rev-list", "--first-parent", "origin/main").split()
    assert own not in on_main
    assert judged(capsys, team, f"api {own[:7]} src/orders")[1] == UNCHANGED


def test_a_commit_from_the_far_future_is_compared_and_has_no_day(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """git takes any number as the time of a commit, and no calendar has a day for this one."""
    team, _ = one_service(root)
    seed, _ = seed_of(team, "api")
    write(seed / "src" / "new.py", "x\n")
    parent = commit(seed)
    tree = git(seed, "rev-parse", "HEAD^{tree}").strip()
    person = "kit <kit@example.invalid> 99999999999999 +0000"
    text = (
        f"tree {tree}\nparent {parent}\nauthor {person}\ncommitter {person}\n\nlate\n"
    )
    write(root / "late", text)
    late = git(seed, "hash-object", "-t", "commit", "-w", str(root / "late")).strip()
    git(seed, "update-ref", "HEAD", late)
    land(team, "api", {"src/pay/b.py": "other\n"})
    run, section, line = judged(capsys, team, f"api {late[:7]} src/pay")
    assert (run.code, section, "as of" in line) == (0, OUTDATED, False), run.out
    assert judged(capsys, team, f"api {late[:7]} src/orders")[1] == UNCHANGED


def test_a_commit_that_only_a_graft_puts_on_the_default_branch_is_not_checked(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A member can tell git of a parent that a commit does not have. The control is git's own answer."""
    team, _ = one_service(root)
    api = team.services / "api"
    git(api, "pull", "-q")
    git(api, "switch", "-q", "-c", "change")
    write(api / "src" / "other.py", "x\n")
    own = commit(api)
    tip = git(api, "rev-parse", "origin/main").strip()
    write(api / ".git" / "info" / "grafts", f"{tip} {own}\n")
    assert own in git(api, "rev-list", "origin/main").split()
    run, section, line = judged(capsys, team, f"api {own[:7]} src/orders")
    assert (run.code, section, "`main`" in line) == (0, NOT_CHECKED, True), run.out


def test_a_commit_before_others_with_a_wrong_clock_is_on_the_branch(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Git looks at the time of the commits to stop early, and then calls one missing that is there."""
    team, _ = one_service(root)
    good = land(team, "api", {"src/pay/b.py": "other\n"}, MID)
    for number in range(12):
        land(team, "api", {"src/n.py": f"{number}\n"}, date(2001, 1, 1), fetched=False)
    land(team, "api", {})
    api = team.services / "api"
    missing = git(api, "rev-list", good, "^origin/main").split()
    assert good in missing  # git's untrue answer
    run, section, _ = judged(capsys, team, f"api {good[:7]} src/pay")
    assert (run.code, section) == (0, UNCHANGED), run.out
    git(api, "switch", "-q", "-c", "change", good)
    write(api / "src" / "other.py", "x\n")
    own = commit(api)
    _, section, line = judged(capsys, team, f"api {own[:7]} src/pay")
    assert (section, "on the default branch" in line) == (NOT_CHECKED, True), line


def test_a_repository_with_longer_ids_answers_to_a_whole_id_and_to_its_first_digits(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team, _ = one_service(root)
    seed, host = root / "seed" / "long", root / "long" / "api.git"
    seed.mkdir()
    asked = ["git", "init", "-q", "-b", "main", "--object-format=sha256"]
    if subprocess.run(asked, cwd=seed, capture_output=True, check=False).returncode:
        pytest.skip("this git makes no repository with SHA-256 ids")
    for path, text in CODE.items():
        write(seed / path, text)
    base = commit(seed, OLD)
    assert len(base) == 64
    git(root, "clone", "-q", "--bare", "--no-local", str(seed), str(host))
    (team.services / "api").rename(root / "short-api")
    git(team.services, "clone", "-q", "--no-local", str(host), "api")
    with_the_address_of_the_map(team.services / "api", host)
    write(seed / "src/pay/b.py", "other\n")
    commit(seed)
    git(seed, "push", "-q", str(host), "HEAD:main")
    git(team.services / "api", "fetch", "-q")
    for digits in (base, base[:50], base[:10], base.upper()):
        for path, told in (("src/orders", UNCHANGED), ("src/pay/b.py", OUTDATED)):
            run, section, _ = judged(capsys, team, f"api {digits} {path}")
            assert (run.code, section) == (0, told), run.out


def test_a_name_that_is_a_branch_or_a_tag_is_never_taken_for_the_commit(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Git takes a tag or a branch before a short commit id, and both can look like one."""
    team, base = one_service(root)
    late = land(team, "api", {"src/pay/b.py": "other\n"})
    api = team.services / "api"
    git(api, "tag", "20261224")
    git(api, "tag", base[:7], late)
    git(api, "branch", base[:8], late)
    assert git(api, "rev-parse", "20261224").strip()  # git finds the tag
    assert git(api, "rev-parse", base[:7]).strip() == late
    _, section, line = judged(capsys, team, "api 20261224 src/orders")
    assert (section, "20261224" in line) == (NOT_CHECKED, True), line
    for written in (base[:7], base[:8], base[:9].upper()):
        assert judged(capsys, team, f"api {written} src/pay")[1] == OUTDATED


def test_a_short_commit_that_fits_two_objects_is_not_checked(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The texts of two files whose ids begin alike are found by trying."""
    team, _ = one_service(root)
    api = team.services / "api"
    seen: dict[str, str] = {}
    for number in range(100_000):
        content = f"{number}\n"
        blob = f"blob {len(content)}\0{content}".encode()
        digits = hashlib.sha1(blob, usedforsecurity=False).hexdigest()[:7]
        if digits in seen:
            break
        seen[digits] = content
    else:
        pytest.fail("no two ids begin alike")
    for each in (seen[digits], content):
        write(root / "one", each)
        git(api, "hash-object", "-w", str(root / "one"))
    run, section, line = judged(capsys, team, f"api {digits} src/orders")
    assert (run.code, section, "2 objects" in line) == (0, NOT_CHECKED, True), run.out


def again(team: Team, *options: str) -> Path:
    """A new clone of `api` with `options`, in the place of the old one."""
    api = team.services / "api"
    api.rename(team.services.parent / "old-api")
    # Not in the settings of the host: git passes over them there when a folder on its way has a
    # letter outside ASCII, sends everything, and says so in a warning.
    git(api.parent, "config", "--global", "uploadpack.allowFilter", "true")
    address = (team.host.parent / "api.git").as_uri()
    git(team.services, "clone", "-q", "--no-local", *options, address, "api")
    return with_the_address_of_the_map(api, team.host.parent / "api.git")


def not_held(clone: Path) -> int:
    """How many objects of the history the clone does not hold."""
    asked = ("rev-list", "--all", "--objects", "--missing=print")
    done = subprocess.run(
        ["git", *asked],
        cwd=clone,
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        check=True,
    )
    return sum(line.startswith("?") for line in done.stdout.splitlines())


def test_a_shallow_clone_says_what_to_run_and_never_unchanged(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team, base = one_service(root)
    land(team, "api", {"src/new.py": "x\n"})
    api = again(team, "--depth", "1")
    entry = f"api {base[:7]} src/orders"
    run, section, line = judged(capsys, team, entry)
    assert (run.code, section) == (0, NOT_CHECKED), run.out
    assert "git fetch --unshallow origin" in line and str(api) in line
    # The commit alone is here, and the way from the branch to it is not.
    git(api, "fetch", "-q", "--depth", "1", "origin", base)
    _, section, line = judged(capsys, team, entry)
    assert (section, "shallow" in line) == (NOT_CHECKED, True), line
    assert in_a_shell(api, "git fetch --unshallow origin") == 0
    assert judged(capsys, team, entry)[1] == UNCHANGED


def test_a_partial_clone_answers_where_it_can_and_fetches_nothing(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without the texts of the files a clone still knows whether a path changed; without the folders
    it does not. The control: the command the line names mends it."""
    team, base = one_service(root)
    land(team, "api", {"src/pay/b.py": "other\n"})
    assert not_held(again(team, "--filter=blob:none"))
    same, other = f"api {base[:7]} src/orders/a.py", f"api {base[:7]} src/pay/b.py"
    assert judged(capsys, team, same)[1] == UNCHANGED
    assert judged(capsys, team, other)[1] == OUTDATED

    (root / "old-api").rename(root / "older-api")
    api = again(team, "--filter=tree:0")
    assert not_held(api)
    before = snapshot(api)
    run, section, line = judged(capsys, team, same)
    assert (run.code, section) == (0, NOT_CHECKED), run.out
    assert snapshot(api) == before
    command = "git fetch --refetch --no-filter origin"
    assert command in line and "did not exist" not in line, line
    assert in_a_shell(api, command) == 0
    assert judged(capsys, team, same)[1] == UNCHANGED


def test_a_partial_clone_that_lacks_a_folder_of_the_newest_commit_says_so(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The checkout brought the folders of the older commit, and the fetch after it only the newest
    commit itself."""
    team, base = one_service(root)
    api = again(team, "--filter=tree:0")
    land(team, "api", {"src/pay/b.py": "other\n"})
    no_fetch = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}
    for commit_of, held in ((base, 0), ("origin/main", 128)):
        asked = ["git", "cat-file", "-e", f"{commit_of}:src/orders"]
        done = subprocess.run(
            asked, cwd=api, capture_output=True, env=no_fetch, check=False
        )
        assert done.returncode == held, done.stderr
    run, section, line = judged(capsys, team, f"api {base[:7]} src/orders")
    assert (run.code, section, "partial" in line) == (0, NOT_CHECKED, True), run.out


def a_commit_whose_parent_is_lost(team: Team, base: str) -> str:
    api = team.services / "api"
    git(api, "pull", "-q")
    write(api / "src" / "other.py", "x\n")
    own = commit(api)
    land(team, "api", {"src/new.py": "x\n"})
    lost = api / ".git" / "objects" / base[:2] / base[2:]
    lost.chmod(0o644)  # Windows deletes no file that is read-only, as git writes them
    lost.unlink()
    return f"api {own[:7]} src/orders"


@pytest.mark.parametrize(
    ("cause", "said"),
    [(no_repository, "fatal: "), (a_commit_whose_parent_is_lost, "Could not read ")],
)
def test_the_words_of_git_are_on_the_error_output_when_the_report_says_so(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    cause: Callable[[Team, str], str],
    said: str,
) -> None:
    """The first line that git gives is its reason, and no advice of it."""
    team, base = one_service(root)
    run, section, line = judged(capsys, team, cause(team, base))
    assert (run.code, section) == (0, NOT_CHECKED), run.out
    assert "a note on the error output has git's words" in line
    (note,) = run.err.splitlines()
    assert note.startswith("note: `api`: ") and said in note, run.err


# --- where the folder of a service leads ----------------------------------------------------


def a_worktree(team: Team) -> None:
    api = team.services / "api"
    kept = team.services.parent / "kept-api"
    api.rename(kept)
    git(kept, "worktree", "add", "-q", "--detach", str(api))
    assert (api / ".git").is_file()


def a_submodule(team: Team) -> None:
    (team.services / "api").rename(team.services.parent / "kept-api")
    add_submodule(team.project, team.host.parent / "api.git", "api")
    with_the_address_of_the_map(team.services / "api", team.host.parent / "api.git")
    assert (team.services / "api" / ".git").is_file()


def a_link(team: Team) -> None:
    kept = team.services.parent / "kept-api"
    (team.services / "api").rename(kept)
    (team.services / "api").symlink_to(kept, target_is_directory=True)


@pytest.mark.parametrize("change", [a_worktree, a_submodule, a_link])
def test_a_service_answers_whatever_its_folder_is(
    root: Path, capsys: pytest.CaptureFixture[str], change: Callable[[Team], None]
) -> None:
    team, base = one_service(root)
    land(team, "api", {"src/pay/b.py": "other\n"})
    change(team)
    assert judged(capsys, team, f"api {base[:7]} src/orders")[1] == UNCHANGED
    assert judged(capsys, team, f"api {base[:7]} src/pay")[1] == OUTDATED


# --- a clone whose origin is not the Clone URL in the team map ------------------------------

FORK = "https://octocat:pass-word@example.test/octocat/"


def work_in_a_fork(team: Team) -> Path:
    """The clone of `api` as a member has it who works in a fork: `origin` is the fork, with a password in
    its address, and `upstream` the team's repository. The bare repository of the fork."""
    api = team.services / "api"
    forks = team.host.parent.parent / "forks"
    forks.mkdir()
    fork = forks / "api.git"
    git(forks, "clone", "-q", "--bare", str(team.host.parent / "api.git"), "api.git")
    git(api, "config", f"url.{forks.as_posix()}/.insteadOf", FORK)
    git(api, "remote", "rename", "origin", "upstream")
    git(api, "remote", "add", "origin", f"{FORK}api.git")
    fetch_origin(api)
    return fork


def fetch_origin(clone: Path) -> None:
    git(clone, "fetch", "-q", "origin")
    git(clone, "remote", "set-head", "origin", "--auto")


@pytest.mark.parametrize("layout", ["parent", "specs"])
def test_a_clone_of_a_fork_tells_the_changes_it_has_and_calls_nothing_unchanged(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The fork stands behind the team's repository, and has a change of its own. The control: the same
    docs once `origin` is the team's repository."""
    team = world(root, layout)
    base = land(team, "api", CODE, OLD)
    api = team.services / "api"
    fork = work_in_a_fork(team)
    seed, _ = seed_of(team, "api")
    land(team, "api", {"src/pay/b.py": "other\n"})
    git(seed, "switch", "-q", "--detach", base)
    write(seed / "src/stock/c.py", "other\n")
    commit(seed)
    git(seed, "push", "-q", str(fork), "HEAD:main")
    git(api, "fetch", "-q", "--all")
    put(team, "orders.md", doc(f"api {base[:7]} src/orders"))
    put(team, "pay.md", doc(f"api {base[:7]} src/pay"))
    put(team, "stock.md", doc(f"api {base[:7]} src/stock, src/orders"))

    run = docs(capsys, "stale", team)
    assert (run.code, counted(run, UNCHANGED)) == (0, 0), run.out
    out = listed(run)
    assert list(out[NOT_CHECKED]) == ["docs/orders.md", "docs/pay.md"], run.out
    assert list(out[OUTDATED]) == ["docs/stock.md"], run.out
    line = out[OUTDATED]["docs/stock.md"]
    assert "`api` changed in `src/stock`" in line and "in part" in line, line
    assert line.count("\n") == 1, line  # one line for the service, with both
    for told in (*out[NOT_CHECKED].values(), line, out[SERVICES]["api"]):
        assert "`origin` " in told and "the Clone URL in the team map" in told, told
    assert "compared with `main`" in out[SERVICES]["api"], run.out
    alone = docs(capsys, "stale", team, "--doc", "docs/pay.md")
    assert verdict(alone, "docs/pay.md")[0] == NOT_CHECKED, alone.out
    for said in (run, alone):
        for secret in ("pass-word", "example.test", "octocat/api"):
            assert secret not in said.out + said.err, said.out

    git(api, "remote", "rename", "origin", "mine")
    git(api, "remote", "rename", "upstream", "origin")
    fetch_origin(api)
    after = docs(capsys, "stale", team)
    assert names(after, OUTDATED) == ["docs/pay.md"], after.out
    assert (counted(after, UNCHANGED), names(after, NOT_CHECKED)) == (2, [])
    assert "Clone URL" not in after.out, after.out


@pytest.mark.parametrize(
    ("mapped", "origin", "told"),
    [
        (url("api"), "git@example.test:team/api.git", UNCHANGED),
        (url("api"), "https://example.test/octocat/api.git", NOT_CHECKED),
        (url("api"), "../api.git", NOT_CHECKED),
        # A row without a Clone URL says nothing of the clone.
        ("-", "https://example.test/octocat/api.git", UNCHANGED),
    ],
)
def test_the_origin_of_a_clone_is_compared_with_the_map_as_status_does(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    mapped: str,
    origin: str,
    told: str,
) -> None:
    team, base = one_service(root)
    write(team.project / MAP, map_text([("api", mapped)]))
    git(team.services / "api", "remote", "set-url", "origin", origin)
    run, section, _ = judged(capsys, team, f"api {base[:7]} src/orders")
    assert (run.code, section) == (0, told), run.out
    assert ("Clone URL" in run.out) == (told == NOT_CHECKED), run.out
    main(["team-project", "status", "--project", str(team.project)])
    status = capsys.readouterr().out.splitlines()
    assert ("api: present, other remote" in status) == (told == NOT_CHECKED), status


def test_a_clone_whose_origin_could_not_be_read_tells_the_changes_it_has(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """git reads these settings and compares; only whose repository it is stays unknown."""
    team, base = one_service(root)
    land(team, "api", {"src/pay/b.py": "other\n"})
    unreadable_settings(team.services / "api")
    settings = team.services / "api" / ".git" / "config"
    _, section, line = judged(capsys, team, f"api {base[:7]} src/pay")
    assert section == OUTDATED and "`api` changed in `src/pay`" in line, line
    run, section, line = judged(capsys, team, f"api {base[:7]} src/orders")
    assert (run.code, section) == (0, NOT_CHECKED), run.out
    told = (
        "`origin` of its clone could not be read (it is not UTF-8 text), so a change that the team "
        f"has may be missing here; to fix, correct `{settings}`"
    )
    assert told in line and "fork" not in line, line
    assert "; its `origin` could not be read" in listed(run)[SERVICES]["api"], run.out


def test_the_clone_url_is_that_of_the_map_that_was_read(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With a ref the map of that commit counts, as its services do, and not the one on disk."""
    team, base = one_service(root)
    seed = root / "seed" / "team"
    write(seed / "docs/one.md", doc(f"api {base[:7]} src/orders"))
    commit(seed)
    push(team, seed)
    git(team.project, "pull", "-q", "--ff-only")
    write(team.project / MAP, map_text([("api", url("moved"))]))
    here = docs(capsys, "stale", team, "--doc", "docs/one.md")
    there = docs(capsys, "stale", team, "--doc", "docs/one.md", "--ref", "default")
    assert verdict(here, "docs/one.md")[0] == NOT_CHECKED, here.out
    assert verdict(there, "docs/one.md")[0] == UNCHANGED, there.out


# --- the covered paths ----------------------------------------------------------------------

ODD = {
    "src/a b/\u0451\u0436.py": "a\n",
    "src/[id]/page.tsx": "a\n",
    "src/i/page.tsx": "a\n",
    "src/run.sh": "a\n",
    "docs/notes.txt": "a\n",
}


@pytest.mark.parametrize(
    ("path", "changed", "told"),
    [
        ("src/a b/\u0451\u0436.py", "src/a b/\u0451\u0436.py", OUTDATED),
        ("src/a b", "src/a b/\u0451\u0436.py", OUTDATED),
        ("src/a b", "src/run.sh", UNCHANGED),
        # The brackets are a name, not a pattern that means `src/i`.
        ("src/[id]", "src/[id]/page.tsx", OUTDATED),
        ("src/[id]", "src/i/page.tsx", UNCHANGED),
        ("./src/run.sh", "src/run.sh", OUTDATED),
        ("src/a b/", "docs/notes.txt", UNCHANGED),
        (".", "docs/notes.txt", OUTDATED),
        ("src", "docs/notes.txt", UNCHANGED),
        # A name that only begins like the other one.
        ("src/run", "src/run.sh", NOT_CHECKED),
    ],
)
@pytest.mark.parametrize("layout", ["parent", "monorepo"])
def test_a_covered_path_is_a_file_or_a_folder_by_its_plain_name(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    path: str,
    changed: str,
    told: str,
) -> None:
    team = world(root, layout)
    base = land(team, "api", ODD, OLD)
    before = UNCHANGED if told != NOT_CHECKED else NOT_CHECKED
    assert judged(capsys, team, f"api {base[:7]} {path}")[1] == before
    land(team, "api", {changed: "other\n"})
    land(team, "web", {"src/app.py": "other\n"})
    assert judged(capsys, team, f"api {base[:7]} {path}")[1] == told


@POSIX_ONLY
def test_a_path_that_moved_or_whose_rights_changed_is_changed(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """As git sees it: the same bytes under another name, or with the right to run."""
    team = world(root)
    base = land(team, "api", {**CODE, "src/run.sh": "a\n"}, OLD)
    seed, _ = seed_of(team, "api")
    (seed / "src" / "run.sh").chmod(0o755)
    (seed / "src" / "stock").rename(seed / "src" / "store")
    land(team, "api", {})
    for path in ("src/run.sh", "src/stock", "src/stock/c.py", "src"):
        assert judged(capsys, team, f"api {base[:7]} {path}")[1] == OUTDATED, path
    assert judged(capsys, team, f"api {base[:7]} src/orders")[1] == UNCHANGED


def test_a_commit_longer_than_the_ids_of_the_repository_is_told_so(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A fetch, which the text for a commit that is not there asks for, never helps then."""
    team, base = one_service(root)
    run, section, line = judged(capsys, team, f"api {base}0 src/orders")
    assert (run.code, section) == (0, NOT_CHECKED)  # it is no fault of the line
    assert "longer than an id" in line and f"at most {len(base)} digits" in line, line
    assert "git fetch" not in line
    line = judged(capsys, team, f"api {'0' * len(base)} src/orders")[2]
    assert "git fetch origin" in line, line


@POSIX_ONLY
@pytest.mark.parametrize("layout", ["parent", "monorepo"])
def test_a_covered_link_is_not_checked_because_git_sees_only_where_it_leads(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    team = world(root, layout)
    land(team, "api", CODE, OLD)
    seed, inside = seed_of(team, "api")
    (seed / inside / "shared").symlink_to("src/pay")
    (seed / inside / "one.py").symlink_to("src/pay/b.py")
    base = land(team, "api", {})
    land(team, "api", {"src/pay/b.py": "other\n"})
    for path in ("shared", "one.py", "src/orders, shared"):
        run, section, line = judged(capsys, team, f"api {base[:7]} {path}")
        assert (run.code, section) == (0, NOT_CHECKED), run.out
        assert f"`{path.split(', ')[-1]}` is a link; to fix" in line, line
    _, section, line = judged(capsys, team, f"api {base[:7]} shared, src/pay")
    assert (section, "in part: `shared` is a link" in line) == (OUTDATED, True), line
    # A link that leads to another place now is a change like any other.
    (seed / inside / "shared").unlink()
    (seed / inside / "shared").symlink_to("src/orders")
    land(team, "api", {})
    _, section, line = judged(capsys, team, f"api {base[:7]} shared")
    assert (section, "changed in `shared`" in line) == (OUTDATED, True), line


@pytest.mark.parametrize("folder", ["src/caf\u00e9", "src"])
@pytest.mark.parametrize("held", FORMS)
def test_a_name_typed_with_the_other_form_of_its_letters_is_found(
    root: Path, capsys: pytest.CaptureFixture[str], held: Form, folder: str
) -> None:
    """The two look alike: an accent is one sign with its letter, or a sign of its own."""
    team = world(root)
    seed, _ = seed_of(team, "api")
    git(seed, "config", "core.precomposeunicode", "false")
    name = f"{folder}/\u00e9t\u00e9.py"
    in_git = unicodedata.normalize(held, name)
    base = land(team, "api", {in_git: "a\n", "src/pay/b.py": "b\n"}, OLD)
    assert in_git in git(seed, "ls-files", "-z").split("\0")
    typed = [unicodedata.normalize(form, name) for form in FORMS]
    assert typed[0] != typed[1]
    for each in typed:
        assert judged(capsys, team, f"api {base[:7]} {each}")[1] == UNCHANGED
    land(team, "api", {in_git: "other\n"})
    for each in typed:
        assert judged(capsys, team, f"api {base[:7]} {each}")[1] == OUTDATED
    # Half in one form and half in the other is found by neither: the message says what to look at.
    mixed = f"src/{typed[0][4:-3]}{typed[1][4:-3]}.py"
    _, section, line = judged(capsys, team, f"api {base[:7]} {mixed}")
    assert (section, "another form" in line) == (NOT_CHECKED, True), line
    _, _, line = judged(capsys, team, f"api {base[:7]} src/none.py")
    assert "another form" not in line, line


def test_a_name_with_a_comma_gets_the_advice_to_write_its_folder(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    base = land(team, "api", {"src/a,b.py": "a\n"}, OLD)
    _, section, line = judged(capsys, team, f"api {base[:7]} src/a,b.py")
    assert (section, "comma" in line and "folder" in line) == (NOT_CHECKED, True), line
    assert judged(capsys, team, f"api {base[:7]} src")[1] == UNCHANGED


def test_a_service_of_a_monorepo_without_a_folder_then_is_named_in_the_message(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root, "monorepo")
    base = land(team, "api", CODE, OLD)
    _, section, line = judged(capsys, team, f"billing {base[:7]} .")
    assert (section, "`.` did not exist" in line) == (NOT_CHECKED, True), line


def test_a_submodule_of_a_service_is_a_path_as_any_other(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its commit is not in the clone of the service, and the path is there all the same."""
    team, _ = one_service(root)
    seed, _ = seed_of(team, "api")
    add_submodule(seed, team.host.parent / "web.git", "vendor/lib")
    base = land(team, "api", {})
    entry = f"api {base[:7]} vendor/lib"
    assert judged(capsys, team, entry)[1] == UNCHANGED
    write(seed / "vendor" / "lib" / "more.py", "x\n")
    commit(seed / "vendor" / "lib")
    land(team, "api", {})
    assert judged(capsys, team, entry)[1] == OUTDATED


# --- the header lines -----------------------------------------------------------------------

SHA = "1a2b3c4"


@pytest.mark.parametrize(
    "as_of",
    [
        None,
        "",
        "soon",
        "2026-02-30",
        "2026-12-24, no code",
        f"2026-12-24; api {SHA} src",
        "api main src/orders",
        "api HEAD~2 src/orders",
        "api v1.2.0 src/orders",
        "api 1a2b3c src/orders",  # six digits
        f"api {'a' * 65} src/orders",
        f"api {SHA}",
        f"api {SHA} src/orders,",
        f"api {SHA} src/orders;",
        f"api {SHA} src/orders, , src/pay",
        f"{SHA} src/orders",
        f"api {SHA} src/a;b.py",
        f"api {SHA} src/orders; api {SHA} src/pay",
        f"api {SHA} src; api not checked",
        f"api {SHA} /src/orders",
        f"api {SHA} C:/src",
        f"api {SHA} ../web/src",
        f"api {SHA} src/../../web",
        f"api {SHA} src/*.py",
        f"api {SHA} :(top)src",
        f"api {SHA} :!src",
        f"api {SHA} src\\orders",
        f"api `{SHA}` `src/orders`",
        f"api {SHA} `src/orders`",
        f"api {SHA} src/orders\tweb",
        f"api {SHA} src/orders\n  web not checked",
        f"api {SHA} src/orders;\nweb not checked",
        f"api {SHA} src/orders,src/stock\nand src/pay",
        f"\n  - api {SHA} src/orders",
        f"api {SHA} src/orders\n\n  web not checked",
    ],
)
def test_an_as_of_that_does_not_read_is_named(
    root: Path, capsys: pytest.CaptureFixture[str], as_of: str | None
) -> None:
    """team-progress-and-docs#TC-73. The other doc keeps its verdict."""
    team = world(root)
    bad = put(team, "bad.md", doc(as_of))
    put(team, "good.md", doc("2026-10-05"))
    run = docs(capsys, "stale", team)
    assert run.code == 1, run.out
    section, line = verdict(run, bad)
    assert (section, NO_AS_OF in line, "to fix" in line) == (NOT_CHECKED, True, True)
    assert names(run, NO_CODE) == ["docs/good.md"]
    assert counts(run) == (2, 0, 0)


ADDRESS = "https://octocat:pass-word@example.test/x"


@pytest.mark.parametrize(
    "as_of",
    [
        f"api {SHA} {ADDRESS}, *",
        f"api {SHA} {ADDRESS}",
        f"api {SHA} src, {ADDRESS}",
        f"{ADDRESS} {SHA} src",
        f"{ADDRESS} not checked",
        f"api {SHA} src; {ADDRESS} {SHA} src",
        f"api {SHA} https://example.test/x",
        f"https://example.test/x {SHA} src",
    ],
)
def test_an_address_is_no_service_and_no_path_and_its_password_is_never_shown(
    root: Path, capsys: pytest.CaptureFixture[str], as_of: str
) -> None:
    team = world(root)
    name = put(team, "bad.md", doc(as_of))
    run = docs(capsys, "stale", team)
    assert run.code == 1 and "pass-word" not in run.out + run.err, run.out
    assert NO_AS_OF in verdict(run, name)[1]


def test_a_change_with_an_address_is_printed_without_what_may_be_a_password(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    plain = "https://example.test/team/pay"
    text = f"- 2026-11-02, octocat: see {ADDRESS} and {plain} for the reason\n"
    put(team, "one.md", doc("2026-10-05", changes=text))
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    (line,) = change_lines(run)
    assert run.code == 0 and "pass-word" not in run.out + run.err, run.out
    assert "octocat: see " in line and "not shown" in line
    assert line.endswith(f" and {plain} for the reason`"), line


@pytest.mark.parametrize(
    ("word", "shown"),
    [
        ("[#12](https://git.example.test/api/pull/12)", True),
        ("[the comment](https://git.example.test/api/pull/12#issuecomment-345).", True),
        ("https://git.example.test:8443/api/pull/12#a-heading", True),
        ("https://git.example.test/api#access_token=pass-word", False),
        ("https://git.example.test/api?token=pass-word", False),
        ("https://octocat:pass-word@git.example.test/api#top", False),
        ("https://octocat:pass-word#top", False),
        ("[#12](https://octocat:pass-word@git.example.test/api)", False),
    ],
)
def test_the_usual_link_in_a_change_line_is_shown_and_one_that_may_hold_a_secret_is_not(
    root: Path, capsys: pytest.CaptureFixture[str], word: str, shown: bool
) -> None:
    team = world(root)
    text = f"- 2026-11-02, octocat: as in {word} agreed\n"
    put(team, "one.md", doc("2026-10-05", changes=text))
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    (line,) = change_lines(run)
    assert run.code == 0 and (word in line) == shown, line
    assert "pass-word" not in run.out + run.err and line.endswith(" agreed`"), line


GOOD_LINES = ("- Owner: octocat", "- Version: 2026-11-02", "- As of: 2026-10-05")


@pytest.mark.parametrize(
    ("line", "at"),
    [
        ("- as of: 2026-10-05", 2),
        ("- As Of: 2026-10-05", 2),
        ("- As-of: 2026-10-05", 2),
        ("As of: 2026-10-05", 2),
        ("- As\u00a0of: 2026-10-05", 2),
        ("- **As of**: 2026-10-05", 2),
        ("- **As of:** 2026-10-05", 2),
        ("    - As of: 2026-10-05", 2),
        ("3. As of: 2026-10-05", 2),
        ("3)As of: 2026-10-05", 2),
        ("\u2022 As of: 2026-10-05", 2),
        ("\u2013 As of: 2026-10-05", 2),
        ("> - As of: 2026-10-05", 2),
        ("-As of: 2026-10-05", 2),
        ("- [x] As of: 2026-10-05", 2),
        ("- [ ] As of: 2026-10-05", 2),
        ("- As of\uff1a 2026-10-05", 2),
        ("- AsOf: 2026-10-05", 2),
        ("- As  of: 2026-10-05", 2),
        ("- As\u202fof: 2026-10-05", 2),
        ("- <b>As of:</b> 2026-10-05", 2),
        ("- <b>As of</b>: 2026-10-05", 2),
        ("1. Owner: octocat", 0),
        ("\u2022 Version: 2026-11-02", 1),
        ("- owner: octocat", 0),
        ("- **Owner:** octocat", 0),
        ("- Owner: the payments team", 0),
        ("- Owner: @octocat", 0),
        ("- Owner:", 0),
        ("- VERSION: 2026-11-02", 1),
        ("- Version: 2", 1),
        ("- Version: 2026-11-31", 1),
    ],
)
def test_a_header_line_that_only_a_person_would_read_is_named_with_its_line(
    root: Path, capsys: pytest.CaptureFixture[str], line: str, at: int
) -> None:
    """The control is the same doc with every line as it should be."""
    team = world(root)
    lines = list(GOOD_LINES)
    for written, told in (("\n".join(lines), 0), (line, 1)):
        lines = (
            written.split("\n") if not told else [*lines[:at], line, *lines[at + 1 :]]
        )
        name = put(team, "one.md", "# A doc\n\n" + "\n".join(lines) + "\n")
        run = docs(capsys, "stale", team)
        assert (run.code, counts(run)) == (told, (1, 0, 0)), run.out
    where = f"line {3 + at}"
    if at == 2:
        assert verdict(run, name)[0] == NOT_CHECKED
        assert NO_AS_OF in verdict(run, name)[1] and where in verdict(run, name)[1]
    else:
        assert verdict(run, name)[0] == NO_CODE
        assert where in listed(run)[UNREAD][name], run.out


@pytest.mark.parametrize("at", range(3))
def test_a_header_line_given_twice_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], at: int
) -> None:
    team = world(root)
    text = "# A doc\n\n" + "\n".join([*GOOD_LINES, GOOD_LINES[at]]) + "\n"
    put(team, "one.md", text)
    run = docs(capsys, "stale", team)
    assert (run.code, "twice" in run.out, "line 6" in run.out) == (1, True, True), (
        run.out
    )


def lines_of(text: str) -> str:
    return "\n".join(GOOD_LINES) + "\n" + text


@pytest.mark.parametrize(
    "text",
    [
        "# A doc\r\n\r\n" + "\r\n".join(GOOD_LINES) + "\r\n",
        "\ufeff# A doc\n\n" + lines_of(""),
        "\ufeff" + lines_of(""),
        lines_of("\n## Text\n\n- Owner: somebody else\n"),
        "A doc\n=====\n\n" + lines_of("\n## Text\n"),
        "---\nowner: payments\nversion: 3\n---\n\n# A doc\n\n" + lines_of(""),
        "# A doc\n\nWhat it is about.\n\n" + lines_of(""),
        "# A doc\n"
        + lines_of("What it is about, directly below.\n").replace("5\nW", "5\n\nW"),
        "# A doc\n\n" + "\n\n".join(GOOD_LINES) + "\n",
        "# A doc\n\n" + lines_of("").replace("- ", "* "),
        "# A doc\n\n" + lines_of("- Status: accepted\n"),
        "# A doc\n\n" + lines_of("\n```text\n- Owner: hubot\n```\n"),
        "# A doc\n\n```text\n# B\n- As of: soon\n```\n\n" + lines_of(""),
        "# A doc\n\n" + "\n".join(reversed(GOOD_LINES)) + "\n",
        "# A doc\n\n- Owner :  octocat  \n- As of : 2026-10-05 \n",
    ],
)
def test_the_header_lines_read_however_the_file_is_written(
    root: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    team = world(root)
    name = "docs/one.md"
    (team.project / "docs").mkdir()
    (team.project / name).write_bytes(text.encode("utf-8"))
    run = docs(capsys, "stale", team)
    assert (run.code, run.err, counts(run)) == (0, "", (1, 0, 0)), run.out + run.err
    assert "2026-10-05" in listed(run)[NO_CODE][name]


OLDER = {
    "older.md": "# Older\n\nText.\n",
    "list.md": "# A list\n\n- One: 1\n- Two: 2\n\n## Owners\n\n- Owner: octocat\n",
    "empty.md": "",
}


def test_files_without_header_lines_are_counted_and_no_error(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-74"""
    team = world(root)
    for name, text in OLDER.items():
        put(team, name, text)
    put(team, "flows/payment.md", doc("2026-10-05"))
    put(team, "flows/notes.txt", "- Owner: octocat\n")
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more)
        assert (run.code, run.err, counts(run)) == (0, "", (1, 3, 0)), run.out
        assert not any(name in run.out for name in OLDER), run.out
        assert "docs/flows/payment.md" in run.out


def test_a_line_without_the_mark_of_a_list_in_an_older_file_is_a_note(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Many older files have such a line, so it makes no team doc; it is named all the same."""
    team = world(root)
    name = put(team, "older.md", "# Older\n\n**Owner:** payments\n\nText.\n")
    run = docs(capsys, "stale", team)
    assert (run.code, counts(run)) == (0, (0, 1, 0)), run.out
    (note,) = run.err.splitlines()
    assert note.startswith(f"note: `{name}`, line 3: ") and "- Owner: " in note


@pytest.mark.parametrize("line", ["**As of:** 2026-10-05", "as-of: 2026-10-05"])
def test_an_as_of_in_any_spelling_makes_a_team_doc(
    root: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    """Nothing else uses these words, so its author meant a team doc, whatever else is missing."""
    team = world(root)
    name = put(team, "one.md", f"# A doc\n\n{line}\n\nText.\n")
    run = docs(capsys, "stale", team)
    assert (run.code, counts(run)) == (1, (1, 0, 0)), run.out
    assert NO_AS_OF in listed(run)[NOT_CHECKED][name]


HEADER = "- Owner: octocat\n- Version: 2026-11-02\n- As of: api 1a2b3c4 src/pay\n"


def test_a_header_with_another_mark_on_each_line_is_a_team_doc_that_does_not_read(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    lines = "".join(
        f"{number}. {line[2:]}\n" for number, line in enumerate(HEADER.splitlines(), 1)
    )
    name = put(team, "one.md", f"# A doc\n\n{lines}\nText.\n")
    run = docs(capsys, "stale", team)
    assert (run.code, counts(run)) == (1, (1, 0, 0)), run.out + run.err
    assert "line 5" in listed(run)[NOT_CHECKED][name]
    other = listed(run)[UNREAD][name]
    assert "line 3" in other and "line 4" in other, other


ELSEWHERE = "Files with header lines in another place"


@pytest.mark.parametrize(
    ("text", "line"),
    [
        (f"# A doc\n\n## About this doc\n\n{HEADER}", 7),
        (f"# A doc\n\n### How we pay\n\n{HEADER}", 7),
        (f"# The team\n\n# A doc\n\n{HEADER}", 7),
        (f"---\n{HEADER.replace('- ', '')}---\n\n# A doc\n", 4),
        ("---\nas_of: 2026-10-05\n---\n\n# A doc\n", 2),
        (f"---\n\n# A doc\n\n{HEADER}\n---\n\nText.\n", 7),
        ("# A doc\n\n## Text\n\n3. AS OF: api 1a2b3c4 src\n", 5),
        ("# A doc\n\n## Text\n\n> **As of**\uff1a 2026-10-05\n", 5),
        ("# A doc\n\n## Text\n\n- As of: 2026-10-05\n", 5),
        ("# A doc\n\n## As of: 2026-10-05\n", 3),
        # More than the caption of a table or a diagram has.
        ("# A doc\n\n## Text\n\nAs of: 1a2b3c4 5d6e7f8\n", 5),
        ("# A doc\n\n## Text\n\nAs of: api 1a2b3c4\n", 5),
        ("# A doc\n\n## Text\n\nAs of: `api` `1a2b3c4`\n", 5),
        ("# A doc\n\n## Text\n\nas of: 1a2b3c4\n", 5),
    ],
)
def test_a_header_in_another_place_is_a_note_and_is_never_counted_as_an_older_file(
    root: Path, capsys: pytest.CaptureFixture[str], text: str, line: int
) -> None:
    """Such a file has no verdict, so a person who wrote it by hand has to hear of it."""
    team = world(root)
    name = put(team, "one.md", text)
    put(team, "older.md", OLDER["list.md"])
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more)
        assert (run.code, counts(run)) == (0, (0, 1, 0)), run.out
        assert counted(run, ELSEWHERE) == 1
        (note,) = run.err.splitlines()
        assert note.startswith(f"note: `{name}`, line {line}: ") and "to fix" in note
    asked = docs(capsys, "stale", team, "--doc", name)
    section, said = verdict(asked, name)
    assert (asked.code, section) == (1, NOT_CHECKED)
    assert NO_AS_OF in said and f"line {line}: " in said, said


CAPTIONS = (
    "As of: 1a2b3c4",
    "As of: `1a2b3c4`",
    "As of: 2026-10-05",
    "As of: `2026-10-05`",
)


@pytest.mark.parametrize("caption", CAPTIONS)
def test_the_caption_of_a_diagram_or_a_table_is_no_header_line(
    root: Path, capsys: pytest.CaptureFixture[str], caption: str
) -> None:
    """The kit's rules for the docs that people read ask for this line above each. The control is the
    same doc without it. Under the title, with a text below it, it may also be a header line without its
    mark, so it is named there."""
    team, base = one_service(root)
    land(team, "api", {"src/pay/b.py": "other\n"})
    table = "| State | Meaning |\n|---|---|\n| paid | done |\n"
    for path, told in (("src/pay", OUTDATED), ("src/orders", UNCHANGED)):
        plain = doc(f"api {base[:7]} {path}")
        put(team, "one.md", plain)
        control = docs(capsys, "stale", team)
        assert (control.code, counted(control, told)) == (0, 1), control.out
        both = plain.replace(
            "\n\nText.\n", f"\n\n{caption}\n\n{table}\n## States\n\n{caption}\n"
        )
        assert both.count(caption) == 2
        put(team, "one.md", both)
        assert docs(capsys, "stale", team) == control
    put(team, "one.md", f"# A doc\n\nText.\n\n## States\n\n{caption}\n\n{table}")
    run = docs(capsys, "stale", team)
    assert (run.code, run.err, counts(run)) == (0, "", (0, 1, 0)), run.out
    assert counted(run, ELSEWHERE) == 0
    put(team, "one.md", f"# A doc\n\n{caption}\n\nText.\n\n{table}")
    run = docs(capsys, "stale", team)
    assert (run.code, counts(run)) == (1, (1, 0, 0)), run.out


TABLE = "| State | Meaning |\n|---|---|\n| paid | done |\n"
DIAGRAM = "```mermaid\nflowchart LR\n  a --> b\n```\n"


@pytest.mark.parametrize("above", ["# Terms\n\n", "# Terms\n\nText.\n\n## Paid\n\n"])
@pytest.mark.parametrize("below", [TABLE, DIAGRAM])
@pytest.mark.parametrize(
    "caption",
    [*CAPTIONS, "As of: api 1a2b3c4", "As of: design, 2026-12-11."],
)
def test_a_caption_right_above_a_table_or_a_diagram_makes_no_team_doc(
    root: Path, capsys: pytest.CaptureFixture[str], above: str, below: str, caption: str
) -> None:
    team = world(root)
    put(team, "terms.md", f"{above}{caption}\n\n{below}")
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more)
        assert (run.code, run.err, counts(run)) == (0, "", (0, 1, 0)), run.out + run.err


@pytest.mark.parametrize(
    "line",
    ["As of: api 1a2b3c4 src/pay", "As of: web not checked", "- As of: 2026-10-05."],
)
def test_a_header_line_right_above_a_table_is_still_named(
    root: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    """It says which paths were read, or it has the mark of a list, and no caption does."""
    team = world(root)
    name = put(team, "one.md", f"# A doc\n\n{line}\n\n{TABLE}")
    run = docs(capsys, "stale", team)
    assert (run.code, counts(run)) == (1, (1, 0, 0)), run.out
    assert "line 3: " in listed(run)[NOT_CHECKED][name]


@pytest.mark.parametrize(
    "example",
    [
        "`- As of: api 1a2b3c4 src/pay`\n",
        "- `- Owner: octocat`\n- `- As of: api 1a2b3c4 src/pay`\n",
        "1. `- Owner: octocat`\n2. `- As of: api 1a2b3c4 src/pay`\n",
    ],
)
def test_a_page_that_shows_the_header_lines_in_code_is_an_older_file(
    root: Path, capsys: pytest.CaptureFixture[str], example: str
) -> None:
    """Under the title too: a team writes such a page to explain its docs."""
    team = world(root)
    put(team, "how.md", f"# How we write docs\n\nThree lines:\n\n{example}")
    put(team, "below.md", f"# How we write docs\n\nText.\n\n## The lines\n\n{example}")
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more)
        assert (run.code, run.err, counts(run)) == (0, "", (0, 2, 0)), run.out + run.err


@pytest.mark.parametrize(
    "sentence",
    ["> **Owner:** the person who pays.", "1. Version: the revision of the order"],
)
def test_a_text_with_a_field_beside_a_line_that_reads_is_a_text(
    root: Path, capsys: pytest.CaptureFixture[str], sentence: str
) -> None:
    """Without the line that reads it is named (GOOD_LINES)."""
    team = world(root)
    name = put(team, "one.md", doc("2026-10-05").replace("Text.", sentence))
    run = docs(capsys, "stale", team)
    assert (run.code, run.err, counts(run)) == (0, "", (1, 0, 0)), run.out + run.err
    assert "`octocat`" in listed(run)[NO_CODE][name]


@pytest.mark.parametrize("fence", ["1. ```sh\n   {}\n   ```\n", "- ~~~\n  {}\n  ~~~\n"])
def test_a_code_block_that_begins_on_the_line_of_an_item_ends_where_it_ends(
    root: Path, capsys: pytest.CaptureFixture[str], fence: str
) -> None:
    """Two of them, so that a change between them is lost when an end is taken for a beginning."""
    team = world(root)
    block = fence.format("- As of: soon")
    put(team, "steps.md", f"# Steps\n\n{block}2. look\n")
    change = "- 2026-11-02, octocat: between the two\n"
    name = put(team, "one.md", doc("2026-10-05", changes=f"{block}\n{change}\n{block}"))
    run = docs(capsys, "stale", team)
    assert (run.code, run.err, counts(run)) == (0, "", (1, 1, 0)), run.out + run.err
    assert name in listed(run)[NO_CODE]
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    assert run.code == 0 and any(
        "between the two" in line for line in change_lines(run)
    )


@pytest.mark.parametrize("above", ["> older ones: archive", "</details>"])
def test_a_quote_or_a_tag_above_a_rule_does_not_end_the_list_of_changes(
    root: Path, capsys: pytest.CaptureFixture[str], above: str
) -> None:
    team = world(root)
    text = "- 2026-11-02, octocat: the newer one\n\n{}\n---\n\n- 2026-09-01, hubot: the older one\n"
    put(team, "one.md", doc("2026-10-05", changes=text.format(above)))
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    said = "\n".join(change_lines(run))
    assert run.code == 0 and "the newer one" in said and "the older one" in said, (
        run.out
    )


def test_a_line_made_to_be_slow_is_read_in_time() -> None:
    """Each took over a minute in one version of the code."""
    growing = " ".join("`" * length for length in range(1, 700))
    lines = "c\n" * 500_000
    for line in ("a <!--" * 60_000, f"a{'`' * 200_000}", growing, lines):
        began = time.monotonic()
        doc_header.read_doc("one.md", f"# A doc\n\n{line}\n")
        assert time.monotonic() - began < 10, line[:20]


@pytest.mark.parametrize(
    "line",
    [
        "As of today: nothing is known.",
        "As of 2026-10-05 the limit is: 3",
        "What holds as of: now",
        "| Item | As of: |",
        "`- As of: api 1a2b3c4 src/pay` is the form of the line.",
        "Basof: x",
        "~~~text\n- As of: api 1a2b3c4 src/pay\n~~~",
    ],
)
def test_a_sentence_with_the_words_of_the_header_is_none(
    root: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    team = world(root)
    put(team, "older.md", f"# Older\n\nText.\n\n## More\n\n{line}\n")
    run = docs(capsys, "stale", team)
    assert (run.code, run.err, counts(run)) == (0, "", (0, 1, 0)), run.out + run.err


@pytest.mark.parametrize(
    ("line", "told"),
    [
        ("- Version: 3.2", 0),
        ("- version: 3.2", 0),
        ("- Version: 2026-11-02", 1),
        ("- version: 2026-11-02", 1),
        ("- Version: 3.2\n- Owner: octocat", 1),
        ("- Owner: octocat", 1),
        ("- owner: octocat", 1),
    ],
)
def test_a_version_that_is_no_day_alone_makes_no_team_doc(
    root: Path, capsys: pytest.CaptureFixture[str], line: str, told: int
) -> None:
    """Many older files give the version of a program so. The line is a note there."""
    team = world(root)
    name = put(team, "one.md", f"# A doc\n\n{line}\n\nText.\n")
    run = docs(capsys, "stale", team)
    assert (run.code, counts(run)) == (told, (told, 1 - told, 0)), run.out
    if not told:
        (note,) = run.err.splitlines()
        assert note.startswith(f"note: `{name}`, line 3: "), note


@pytest.mark.parametrize(
    ("text", "line"),
    [
        (f"# A doc\n\n```text\nan example\n\n{HEADER}", 3),
        (doc("2026-10-05").replace("Text.", "~~~\nan example"), 7),
        # The end of the first block is missing, and the one of the second closes both.
        (doc("2026-10-05").replace("Text.", "```\none\n\n```text\ntwo\n```"), 7),
    ],
)
def test_a_doc_with_a_code_block_that_does_not_end_is_not_readable(
    root: Path, capsys: pytest.CaptureFixture[str], text: str, line: int
) -> None:
    """Whatever stands below its first line reads as code: a header, or the list of the changes."""
    team = world(root)
    name = put(team, "one.md", text)
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more)
        assert (run.code, counts(run)) == (1, (0, 0, 1)), run.out
        said = listed(run)[UNREAD][name]
        assert f"line {line}: " in said and "to fix" in said, said


TEMPLATE = """# A doc

<!-- Write the three lines as here:
- Owner: hubot
- As of: soon
```text
-->

- Owner: octocat <!-- the login of one person -->
- Version: 2026-11-02
<!-- - Version: 2026-01-01 -->
- As of: 2026-10-05 <!-- or one entry per service -->

The mark `<!--` begins a comment.

~~~html
<!--
~~~

## Changes

<!--
- 2026-11-04, hubot: an example
-->
- 2026-11-02, octocat: first <!-- 2026-11-03 --> version
"""


def test_a_comment_is_no_part_of_a_doc(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A template shows how to fill it in so. The mark of a comment in code is a text."""
    team = world(root)
    name = put(team, "one.md", TEMPLATE)
    put(team, "older.md", "# Older\n\nText.\n\n## More\n\n<!--\n- As of: soon\n-->\n")
    run = docs(capsys, "stale", team)
    assert (run.code, run.err, counts(run)) == (0, "", (1, 1, 0)), run.out + run.err
    line = listed(run)[NO_CODE][name]
    assert "`octocat`" in line and "2026-10-05" in line
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    (change,) = change_lines(run)
    assert run.code == 0 and change.endswith("`octocat: first version`"), run.out


def test_a_doc_with_a_comment_that_does_not_end_is_not_readable(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    name = put(
        team, "one.md", doc("2026-10-05").replace("Text.", "<!-- to do\n\nText.")
    )
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more)
        assert (run.code, counts(run)) == (1, (0, 0, 1)), run.out
        said = listed(run)[UNREAD][name]
        assert "line 7: " in said and "comment" in said and "to fix" in said, said


def test_the_marks_of_a_comment_in_code_hide_nothing(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    text = "- 2026-11-02, octocat: a text between `<!--` and `-->` is no part of the page\n"
    put(team, "one.md", doc("2026-10-05", changes=text))
    (line,) = change_lines(docs(capsys, "changes", team, "--since", "2026-01-01"))
    assert "between `<!--` and `-->` is no part" in line, line


@pytest.mark.parametrize("missing", [("Owner",), ("Version",), ("Owner", "Version")])
def test_a_doc_asked_for_by_name_needs_all_three_lines_and_the_list_does_not(
    root: Path, capsys: pytest.CaptureFixture[str], missing: tuple[str, ...]
) -> None:
    """team-progress-and-docs#CH-25: the member's own edit is checked with `--doc`. The verdict on the
    paths is there all the same."""
    team, base = one_service(root)
    land(team, "api", {"src/pay/b.py": "other\n"})
    for path, told in (("src/pay", OUTDATED), ("src/orders", UNCHANGED)):
        whole = doc(f"api {base[:7]} {path}")
        name = put(team, "one.md", whole)
        assert docs(capsys, "stale", team, "--doc", name).code == 0  # the control
        kept = [
            line
            for line in whole.splitlines(keepends=True)
            if not line.startswith(tuple(f"- {field}:" for field in missing))
        ]
        put(team, "one.md", "".join(kept))
        run = docs(capsys, "stale", team, "--doc", name)
        assert (run.code, verdict(run, name)[0], counts(run)) == (1, told, (1, 0, 0))
        line = listed(run)[UNREAD][name]
        for field in ("Owner", "Version"):
            assert (f"`- {field}: " in line) == (field in missing), line
        run = docs(capsys, "stale", team)
        assert (run.code, counted(run, told), names(run, UNREAD)) == (0, 1, []), run.out


def test_a_file_that_is_no_team_doc_is_not_asked_for_the_other_lines(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    for text in (OLDER["older.md"], "# A tool\n\n- Version: 3.2\n"):
        name = put(team, "one.md", text)
        run = docs(capsys, "stale", team, "--doc", name)
        assert run.code == 1 and NO_AS_OF in verdict(run, name)[1], run.out
        assert "- Owner:" not in run.out, run.out


def test_a_file_asked_for_by_name_is_never_only_counted(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    name = put(team, "older.md", OLDER["older.md"])
    run = docs(capsys, "stale", team, "--doc", name)
    assert run.code == 1, run.out
    section, line = verdict(run, name)
    assert (section, NO_AS_OF in line) == (NOT_CHECKED, True)


# --- how old the clone is -------------------------------------------------------------------

FETCHED = date(2026, 11, 3)


def set_day(team: Team, day: date) -> None:
    noon = datetime(day.year, day.month, day.day, 12).timestamp()
    os.utime(fetch_file(team.services / "api"), (noon, noon))


def fetch(team: Team, *args: str) -> int:
    api = team.services / "api"
    return subprocess.run(
        ["git", "fetch", "-q", *args], cwd=api, capture_output=True, check=False
    ).returncode


def by_a_good_fetch(team: Team) -> None:
    assert fetch(team) == 0


def by_a_fetch_that_failed(team: Team) -> None:
    host = team.host.parent / "api.git"
    host.rename(host.with_name("away.git"))
    assert fetch(team) != 0


def by_a_fetch_that_could_not_move_the_copy(team: Team) -> None:
    """A lock that a stopped git left behind, and a change on the host."""
    land(team, "api", {"src/orders/a.py": "other\n"}, fetched=False)
    refs = team.services / "api" / ".git" / "refs" / "remotes" / "origin"
    write(refs / "main.lock", "")
    assert fetch(team, "origin") != 0


def by_an_update_that_was_refused(team: Team) -> None:
    """The history was written anew on the host, and this clone takes only commits that follow."""
    seed, _ = seed_of(team, "api")
    git(seed, "commit", "-q", "--amend", "-m", "another text")
    git(seed, "push", "-q", "--force", str(team.host.parent / "api.git"), "HEAD:main")
    follow = "refs/heads/*:refs/remotes/origin/*"
    git(team.services / "api", "config", "remote.origin.fetch", follow)
    assert fetch(team, "origin") != 0


def by_a_good_fetch_and_an_own_push(team: Team) -> None:
    by_a_good_fetch(team)
    api = team.services / "api"
    git(api, "pull", "-q")
    write(api / "src/pay/b.py", "own\n")
    own = commit(api)
    git(api, "push", "-q", "origin", "HEAD:main")
    assert git(api, "rev-parse", "origin/main").strip() == own


def by_a_fetch_of_another_branch(team: Team) -> None:
    git(team.host.parent / "api.git", "branch", "other")
    assert fetch(team, "origin", "other") == 0


def by_a_fetch_from_a_second_remote(team: Team) -> None:
    other = str(team.host.parent / "web.git")
    git(team.services / "api", "remote", "add", "second", other)
    assert fetch(team, "second") == 0


def by_a_fetch_that_missed_the_renamed_branch(team: Team) -> None:
    git(team.host.parent / "api.git", "branch", "-m", "main", "trunk")
    assert fetch(team) == 0


def by_a_fetch_with_the_old_branch_still_there(team: Team) -> None:
    host = team.host.parent / "api.git"
    git(host, "branch", "trunk")
    git(host, "symbolic-ref", "HEAD", "refs/heads/trunk")
    assert fetch(team) == 0
    git(team.services / "api", "remote", "set-head", "origin", "main")


@pytest.mark.parametrize(
    ("change", "known"),
    [
        (by_a_good_fetch, True),
        (by_a_good_fetch_and_an_own_push, True),
        (by_a_fetch_that_failed, False),
        (by_a_fetch_that_could_not_move_the_copy, False),
        (by_an_update_that_was_refused, False),
        (by_a_fetch_of_another_branch, False),
        (by_a_fetch_from_a_second_remote, False),
        (by_a_fetch_with_the_old_branch_still_there, True),
        (by_a_fetch_that_missed_the_renamed_branch, False),
    ],
)
def test_the_day_of_the_last_fetch_stands_beside_the_branch_or_is_not_known(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[Team], None],
    known: bool,
) -> None:
    """team-progress-and-docs#TC-75 (a) to (d) and team-progress-and-docs#TC-76. The verdict is made
    against `main` each time."""
    team, base = one_service(root)
    change(team)
    set_day(team, FETCHED)
    run, section, _ = judged(capsys, team, f"api {base[:7]} src/orders")
    line = listed(run)[SERVICES]["api"]
    assert (section, "`main`" in line, "trunk" in line) == (UNCHANGED, True, False)
    assert (FETCHED.isoformat() in line, "not known" in line) == (known, not known)
    assert date.today().isoformat() not in run.out


def test_the_day_of_a_new_clone_is_not_known(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-75 (e)"""
    team, base = one_service(root)
    again(team)
    run, section, _ = judged(capsys, team, f"api {base[:7]} src/orders")
    assert section == UNCHANGED
    assert "not known" in listed(run)[SERVICES]["api"]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_looking_changes_no_byte_anywhere(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """team-progress-and-docs#TC-77, git's own files included."""
    team = world(root, layout)
    base = land(team, "api", CODE, OLD)
    land(team, "api", {"src/pay/b.py": "other\n"})
    write(clone_of(team, "web") / "uncommitted.py", "x\n")
    os.utime(clone_of(team, "web") / "uncommitted.py", (1, 1))
    put(team, "one.md", doc(f"api {base[:7]} src/pay; web not checked"))
    seed = root / "seed" / "team"
    write(seed / "docs/two.md", doc(f"api {base[:7]} src/pay"))
    commit(seed)
    push(team, seed)
    git(team.project, "fetch", "-q")
    before = snapshot(root)
    for ref in ((), ("--ref", "default")):
        assert len(names(docs(capsys, "stale", team, *ref), OUTDATED)) == 1
        run = docs(capsys, "changes", team, "--since", "2026-01-01", *ref)
        assert run.code == 0, run.out
    assert snapshot(root) == before


# --- the changes ----------------------------------------------------------------------------


def day_of(number: int) -> str:
    return (date(2026, 10, 30) + timedelta(days=number)).isoformat()


def change_lines(run: Run) -> list[str]:
    return [line for line in run.lines if CHANGE_LINE_RE.match(line)]


def test_the_changes_since_a_day_are_printed_newest_first_with_their_docs(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-78 and team-progress-and-docs#TC-79: the day itself counts, the day
    before it does not."""
    team = world(root)

    def lines(*days: int) -> str:
        return "".join(f"- {day_of(day)}, octocat: change {day}\n" for day in days)

    flow = put(team, "flows/a.md", doc("2026-10-05", changes=lines(1, 6)))
    text = lines(2, 3).replace("change 3", "\u0437\u043c\u0456\u043d\u0430 3")
    journey = put(team, "journeys/b.md", doc("2026-10-05", changes=text))
    terms = put(team, "reference/c.md", doc("2026-10-05", changes=lines(5, 4)))
    put(team, "reference/d.md", doc("2026-10-05", changes="Nothing yet.\n"))
    run = docs(capsys, "changes", team, "--since", day_of(3))
    assert run.code == 1, run.out
    found = change_lines(run)
    assert [line[2:12] for line in found] == [day_of(day) for day in (6, 5, 4, 3)]
    for line, name in zip(found, (flow, terms, terms, journey), strict=True):
        assert f"`{name}`" in line, line
    assert "\u0437\u043c\u0456\u043d\u0430 3" in found[-1]
    assert names(run, UNREAD) == ["docs/reference/d.md"]
    assert counts(run) == (4, 0, 0)

    write(team.project / "docs/reference/d.md", doc("2026-10-05"))
    run = docs(capsys, "changes", team, "--since", "2026-12-01")
    assert (run.code, change_lines(run)) == (0, []), run.out


def test_changes_of_one_day_stand_in_a_fixed_order(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    day = day_of(1)
    both = f"- {day}, octocat: one\n- {day}, octocat: two\n"
    put(team, "b.md", doc("2026-10-05", changes=both))
    put(team, "a.md", doc("2026-10-05", changes=f"- {day}, hubot: three\n"))
    found = change_lines(docs(capsys, "changes", team, "--since", day))
    assert [line.split()[-1].strip("`") for line in found] == ["three", "one", "two"]


def test_a_change_of_several_lines_is_whole_and_code_holds_no_change(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    text = (
        "# A doc\n\n- As of: 2026-10-05\n\n```text\n## Changes\n\n"
        f"- {day_of(1)}, octocat: an example\n```\n\n## Changes\n\n"
        f"- {day_of(2)}, octocat: a long line, because\n  it goes on\nand on\n"
        f"  - with a part\n- {day_of(1)}, hubot: first\n\n```text\n"
        f"- {day_of(4)}, octocat: an example\n```\n\n## After\n\n"
        f"- {day_of(3)}, octocat: no change\n"
    )
    put(team, "one.md", text)
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    assert run.code == 0, run.out
    first, second = change_lines(run)
    assert "because it goes on and on" in first and "with a part" in first
    assert "hubot" in second and "example" not in run.out and "no change" not in run.out


def test_changes_below_a_smaller_heading_belong_to_the_list(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The list of the second part stands deeper than that of the first, and is no text of it."""
    team = world(root)
    parts = f"### New\n\n- {day_of(2)}, octocat: two\n\n### Old\n\n  - {day_of(1)}, hubot: one\n"
    put(team, "one.md", doc("2026-10-05", changes=parts))
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    assert (run.code, len(change_lines(run))) == (0, 2), run.out


@pytest.mark.parametrize(
    "line",
    [
        "- soon, octocat: a change",
        "- 2026-02-30, octocat: a change",
        "- 2026-10-31: a change",
        "- 2026-10-31, octocat",
        "- 2026-10-31, octocat:",
        "- octocat: a change",
        "2026-10-31, octocat: a change",
        "1. 2026-10-31, octocat: a change",
        "| 2026-10-31 | octocat | a change |",
        "| **2026-10-31** | octocat | a change |",
        "| 31.10.2026 | octocat | a change |",
        "31.10.2026, octocat: a change",
        "1. 31.10.2026, octocat: a change",
        "-2026-10-31, octocat: a change",
        "\u2022 2026-10-31, octocat: a change",
        "\u2013 2026-10-31, octocat: a change",
        "> - 2026-10-31, octocat: a change",
        "**2026-10-31**, octocat: a change",
        "- **2026-10-31**, octocat: a change",
        "<b>2026-10-31</b>, octocat: a change",
        "### 2026-10-31, octocat: a change",
        "### 2026-10-31\n\noctocat: a change",
        "## 2026-10-31\n\noctocat: a change",
        "2026-10-31\n----------\n\noctocat: a change",
    ],
)
def test_a_change_line_that_does_not_read_is_named_beside_those_that_do(
    root: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    team = world(root)
    good = "- 2026-11-02, octocat: a good one\n"
    name = put(team, "one.md", doc("2026-10-05", changes=f"{good}\n{line}\n"))
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    assert (run.code, len(change_lines(run))) == (1, 1), run.out
    assert "line 13" in listed(run)[UNREAD][name], run.out


@pytest.mark.parametrize(
    "line", ["-2026-10-31, hubot: a change", "**2026-10-31**, hubot: a change"]
)
def test_a_change_directly_below_another_is_no_part_of_its_text(
    root: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    team = world(root)
    good = "- 2026-11-02, octocat: a good one\n"
    name = put(team, "one.md", doc("2026-10-05", changes=f"{good}{line}\n"))
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    (change,) = change_lines(run)
    assert (run.code, "hubot" in change) == (1, False), run.out
    assert "line 12" in listed(run)[UNREAD][name], run.out


def test_a_newer_change_inside_an_older_one_is_a_change_of_its_own(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    text = f"- {day_of(1)}, octocat: old\n  - {day_of(4)}, hubot: new\n    and more\n"
    put(team, "one.md", doc("2026-10-05", changes=text))
    run = docs(capsys, "changes", team, "--since", day_of(2))
    (change,) = change_lines(run)
    assert run.code == 0 and change.endswith("hubot: new and more`"), run.out
    both = change_lines(docs(capsys, "changes", team, "--since", day_of(1)))
    assert [line.split("`")[-2] for line in both] == [
        "hubot: new and more",
        "octocat: old",
    ]


@pytest.mark.parametrize("line", ["-----", "=====", "-"])
def test_a_heading_underlined_ends_the_list_and_a_line_across_the_page_does_not(
    root: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    team = world(root)
    first, second = (f"- {day_of(day)}, octocat: change\n" for day in (2, 1))
    for between, told in (
        (f"\nAnother part\n{line}\n\n", 1),
        (f"\nAnother part\non two lines\n{line}\n\n", 1),
        ("\nA text.\n\n---\n\n", 2),
        ("---\n", 2),
    ):
        put(team, "one.md", doc("2026-10-05", changes=first + between + second))
        run = docs(capsys, "changes", team, "--since", "2026-01-01")
        assert (run.code, len(change_lines(run))) == (0, told), (between, run.out)


@pytest.mark.parametrize(
    "heading", ["## changes", "# Changes", "## Change log", "Text"]
)
def test_a_doc_without_the_heading_of_the_changes_is_named(
    root: Path, capsys: pytest.CaptureFixture[str], heading: str
) -> None:
    team = world(root)
    name = put(team, "one.md", doc("2026-10-05").replace("## Changes", heading))
    run = docs(capsys, "changes", team, "--since", "2026-01-01")
    assert (run.code, names(run, UNREAD)) == (1, [name]), run.out
    assert "## Changes" in listed(run)[UNREAD][name]


# --- the templates of the skill -------------------------------------------------------------

TEMPLATES = Path(__file__).parents[1] / "plugins/core/skills/team-docs/references"
AS_OF_RE = re.compile(r"^- As of: .*$", re.MULTILINE)


def filled(template: str, commits: Mapping[str, str]) -> str:
    """The doc that a member makes of `template`, each open place filled. The entries of `As of` get the
    services of `commits` in turn, with the commit and the folders of each; a place in the text gets the
    words that stand in it."""
    text = template.replace("<login>", "octocat").replace("<today>", "2026-11-02")
    (as_of,) = AS_OF_RE.findall(text)
    services = iter(commits.items())
    entries: list[str] = []
    for entry in as_of.split(";"):
        service, commit_read = next(services)
        entry = re.sub("<(other )?service>", service, entry)
        for path in CODE:
            entry = entry.replace("<folder>", path.rpartition("/")[0], 1)
        entries.append(entry.replace("<commit>", commit_read))
    return re.sub("<([^<>]+)>", r"\1", text.replace(as_of, ";".join(entries)))


def right_verdict(template: str) -> str:
    """The verdict on a doc made of `template` while no code has changed, by what its `As of` asks for."""
    (as_of,) = AS_OF_RE.findall(template)
    if "not checked" in as_of:
        return NOT_CHECKED
    return UNCHANGED if "<commit>" in as_of else NO_CODE


def test_each_template_of_the_skill_reads_as_a_team_doc_once_it_is_filled(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-90. The folder is listed, so a template that is added is read too."""
    templates = {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(TEMPLATES.glob("*.md"))
    }
    assert templates, TEMPLATES
    team = world(root)
    commits = {name: land(team, name, CODE, OLD)[:10] for name in ("api", "web")}
    for file, template in templates.items():
        name = put(team, file, filled(template, commits))
        run = docs(capsys, "stale", team, "--doc", name)  # as the skill checks it
        assert (run.code, run.err, counts(run)) == (0, "", (1, 0, 0)), run.out + run.err
        found, line = verdict(run, name)
        assert found == right_verdict(template) and "owner `octocat`" in line, run.out
    every = (0, "", (len(templates), 0, 0))
    run = docs(capsys, "stale", team)
    assert (run.code, run.err, counts(run)) == every, run.out + run.err
    run = docs(capsys, "changes", team, "--since", "2026-11-02")
    assert (run.code, run.err, counts(run)) == every, run.out + run.err
    changes = "\n".join(change_lines(run))
    of_each = re.findall(r"(?m)^- 2026-11-02, `docs/(.+?)`: `octocat: .+`$", changes)
    assert of_each == list(templates), run.out


# --- the files of the docs home -------------------------------------------------------------


def test_the_docs_home_may_be_a_link_inside_the_project_but_not_in_a_commit(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team, base = one_service(root)
    write(team.project / "handbook/one.md", doc(f"api {base[:7]} src/orders"))
    (team.project / "docs").symlink_to("handbook", target_is_directory=True)
    for more in ((), ("--doc", "docs/one.md")):
        run = docs(capsys, "stale", team, *more)
        assert (run.code, counted(run, "Docs read")) == (0, 1), run.err
    git(team.project, "add", "-f", "docs", "handbook")
    commit(team.project)
    run = docs(capsys, "stale", team, "--ref", "HEAD")
    assert (run.code, run.out) == (2, "")
    assert "docs-home" in run.err and "link" in run.err, run.err


def a_link_out_of_the_project(folder: Path) -> str:
    outside = folder.parents[1] / "outside.md"
    write(outside, doc("2026-10-05", owner="secret-owner"))
    (folder / "bad.md").symlink_to(outside)
    return "link"


def a_named_pipe(folder: Path) -> str:
    os.mkfifo(folder / "bad.md")
    return "no regular file"


def another_encoding(folder: Path) -> str:
    (folder / "bad.md").write_bytes(doc("2026-10-05").encode("utf-16"))
    return "UTF-8"


def no_right_to_read(folder: Path) -> str:
    write(folder / "bad.md", doc("2026-10-05"))
    (folder / "bad.md").chmod(0)
    return "PermissionError"


@pytest.mark.parametrize(
    "plant",
    [
        pytest.param(a_link_out_of_the_project, marks=POSIX_ONLY),
        pytest.param(a_named_pipe, marks=POSIX_ONLY),
        another_encoding,
        pytest.param(no_right_to_read, marks=NOT_FOR_ROOT),
    ],
)
def test_a_file_that_cannot_be_read_is_named_and_never_only_counted(
    root: Path, capsys: pytest.CaptureFixture[str], plant: Callable[[Path], str]
) -> None:
    team = world(root)
    put(team, "good.md", doc("2026-10-05"))
    said = plant(team.project / "docs")
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more)
        assert (run.code, counts(run)) == (1, (1, 0, 1)), run.out
        assert said in listed(run)[UNREAD]["docs/bad.md"], run.out
        assert "secret-owner" not in run.out + run.err


@NOT_FOR_ROOT
def test_a_folder_that_cannot_be_listed_is_named(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    put(team, "good.md", doc("2026-10-05"))
    put(team, "closed/one.md", doc("2026-10-05"))
    closed = team.project / "docs" / "closed"
    closed.chmod(0)
    try:
        run = docs(capsys, "stale", team)
    finally:
        closed.chmod(0o755)
    assert (run.code, counts(run)) == (1, (1, 0, 1)), run.out
    assert "PermissionError" in listed(run)[UNREAD]["docs/closed"]


def test_a_folder_named_like_a_doc_is_a_folder_and_what_is_not_looked_at_is_said(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A repository of its own and a folder behind a link are no part of the team docs, on disk and in
    a commit alike."""
    team = world(root)
    put(team, "x.md/inner.md", doc("2026-10-05"))
    repository(team.project / "docs" / "vendor", commit=True)
    write(team.project / "docs/vendor/one.md", doc("soon"))
    outside = root / "outside"
    write(outside / "one.md", doc("soon"))
    (team.project / "docs" / "shared").symlink_to(outside, target_is_directory=True)
    run = docs(capsys, "stale", team)
    assert (run.code, names(run, NO_CODE)) == (0, ["docs/x.md/inner.md"]), run.out
    assert counts(run) == (1, 0, 0)
    notes = run.err.splitlines()
    assert [re.findall("`([^`]+)`", note)[0] for note in notes] == [
        "docs/shared",
        "docs/vendor",
    ]
    git(team.project, "add", "docs/x.md", "docs/shared")
    git(team.project, "commit", "-q", "-m", "docs")
    there = docs(capsys, "stale", team, "--ref", "HEAD")
    assert (there.code, there.out) == (0, run.out)
    assert there.err.splitlines() == notes[:1]


def test_a_submodule_in_the_docs_home_is_named_in_a_commit_as_on_disk(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team, _ = one_service(root)
    put(team, "one.md", doc("2026-10-05"))
    add_submodule(team.project, team.host.parent / "web.git", "docs/vendor")
    add_submodule(team.project, team.host.parent / "web.git", "docs/deeper/one.md")
    commit(team.project)
    run = docs(capsys, "stale", team)
    named = [re.findall("`([^`]+)`", note)[0] for note in run.err.splitlines()]
    assert (run.code, named) == (0, ["docs/vendor", "docs/deeper/one.md"]), run.err
    assert docs(capsys, "stale", team, "--ref", "HEAD") == run


def test_a_file_whose_ending_is_in_capital_letters_is_read(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    name = put(team, "ONE.MD", doc("2026-10-05"))
    commit(team.project)
    for ref in ((), ("--ref", "HEAD")):
        run = docs(capsys, "stale", team, *ref)
        assert (run.code, names(run, NO_CODE)) == (0, [name]), run.out


@POSIX_ONLY
def test_a_doc_is_found_by_each_way_that_leads_to_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    write(team.project / "handbook/flows/one.md", doc("2026-10-05"))
    (team.project / "docs").symlink_to("handbook", target_is_directory=True)
    (team.project / "short").symlink_to("handbook/flows", target_is_directory=True)
    for way in ("docs/flows/one.md", "handbook/flows/one.md", "short/one.md"):
        run = docs(capsys, "stale", team, "--doc", way)
        assert (run.code, names(run, NO_CODE)) == (0, ["docs/flows/one.md"]), run.err


@POSIX_ONLY
def test_a_way_to_a_doc_that_leads_in_a_circle_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    put(team, "one.md", doc("2026-10-05"))
    (team.project / "docs" / "loop").symlink_to("loop")
    run = docs(capsys, "stale", team, "--doc", "docs/loop/one.md")
    assert (run.code, run.out) == (2, ""), run.out
    assert "names no Markdown file of the docs home" in run.err, run.err


@pytest.mark.parametrize("held", FORMS)
@pytest.mark.parametrize("ref", [(), ("--ref", "HEAD")])
def test_a_doc_is_found_by_its_name_in_either_form_of_the_letters(
    root: Path, capsys: pytest.CaptureFixture[str], held: Form, ref: tuple[str, ...]
) -> None:
    team = world(root)
    git(team.project, "config", "core.precomposeunicode", "false")
    file = "caf\u00e9/\u00e9t\u00e9.md"
    name = put(team, unicodedata.normalize(held, file), doc("2026-10-05"))
    commit(team.project)
    for form in FORMS:
        asked = unicodedata.normalize(form, f"docs/{file}")
        run = docs(capsys, "stale", team, "--doc", asked, *ref)
        assert (run.code, names(run, NO_CODE)) == (0, [name]), run.err


def test_without_a_docs_home_nothing_is_done(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    for more in ((), ("--ref", "HEAD")):
        run = docs(capsys, "stale", team, *more)
        assert (run.code, run.out) == (2, ""), run.out
        assert "docs-home" in run.err and "docs/" in run.err, run.err
    # An empty one is no error, on disk and in a commit.
    write(team.project / "docs" / ".gitkeep", "")
    commit(team.project)
    for more in ((), ("--ref", "HEAD")):
        run = docs(capsys, "stale", team, *more)
        assert (run.code, counts(run)) == (0, (0, 0, 0)), run.err


def test_a_commit_is_read_with_its_own_map_and_its_own_docs_home(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The checkout stands on an older commit, which knows neither `web` nor the other folder."""
    team, _ = one_service(root)
    web = land(team, "web", CODE, OLD)
    kit = (team.project / KIT).read_text(encoding="utf-8")
    only_api = map_text([("api", url("api"))])
    write(team.project / MAP, only_api)
    put(team, "one.md", doc(f"web {web[:7]} src/orders"))
    seed = root / "seed" / "team"
    write(seed / KIT, kit + 'docs-home = "handbook"\n')
    write(seed / "handbook/two.md", doc(f"web {web[:7]} src/orders"))
    commit(seed)
    push(team, seed)
    git(team.project, "fetch", "-q")
    here = docs(capsys, "stale", team)
    assert "team map" in listed(here)[NOT_CHECKED]["docs/one.md"], here.out
    there = docs(capsys, "stale", team, "--ref", "default", "--doc", "handbook/two.md")
    assert verdict(there, "handbook/two.md")[0] == UNCHANGED, there.out


# --- what a text from a file can do ---------------------------------------------------------


class Started:
    """The arguments of each program this process starts while `calls` is a list. Python has no way to
    take an audit hook away again, so there is one, and it is silent outside a case that asks."""

    calls: list[str] | None = None

    @classmethod
    def hear(cls, event: str, args: tuple[object, ...]) -> None:
        if cls.calls is not None and event in ("subprocess.Popen", "os.system"):
            cls.calls.append(repr(args[:2]))


sys.addaudithook(Started.hear)


@pytest.fixture
def started() -> Iterator[list[str]]:
    Started.calls = calls = []
    yield calls
    Started.calls = None


def test_a_value_like_an_option_or_a_command_is_only_a_text(
    root: Path, capsys: pytest.CaptureFixture[str], started: list[str]
) -> None:
    """team-progress-and-docs#NFR-02. The form of the first is refused. The other two are names that a
    file may have, and none had at that commit."""
    team, base = one_service(root)
    good = put(team, "good.md", doc(f"api {base} src/orders"))
    values = ("--output=pwned", "$(touch pwned)")
    refused = put(team, "commit.md", doc(f"api {values[0]} src/orders"))
    option = put(team, "option.md", doc(f"api {base} {values[0]}"))
    command = put(team, "command.md", doc(f"api {base} {values[1]}"))
    started.clear()
    run = docs(capsys, "stale", team)
    assert (run.code, counted(run, UNCHANGED)) == (1, 1), run.out
    lines = listed(run)[NOT_CHECKED]
    assert set(lines) == {refused, option, command}
    assert NO_AS_OF in lines[refused] and "to fix" in lines[refused]
    for name, value in ((option, values[0]), (command, values[1])):
        assert f"`{value}` did not exist" in lines[name], lines[name]
    assert any(base in call for call in started)  # the record sees what a doc names
    assert not [call for call in started if any(value in call for value in values)]
    assert not list(root.rglob("pwned"))
    assert verdict(docs(capsys, "stale", team, "--doc", good), good)[0] == UNCHANGED


@POSIX_ONLY
@pytest.mark.parametrize("ref", [(), ("--ref", "HEAD")])
def test_a_file_name_like_an_option_or_a_command_is_only_a_name(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    started: list[str],
    ref: tuple[str, ...],
) -> None:
    """team-progress-and-docs#NFR-02. Each doc also covers a service whose commit is not here, so the
    report prints a command beside its name."""
    team, base = one_service(root)
    land(team, "api", {"src/pay/b.py": "other\n"})
    text = doc(f"api {base} src/pay; web {'0' * 9} src")
    odd = ("-n.md", "FEATURE-$(touch pwned).md", "a b.md")
    named = {put(team, name, text) for name in (*odd, "good.md")}
    commit(team.project)
    started.clear()
    stale = docs(capsys, "stale", team, *ref)
    assert (stale.code, set(names(stale, OUTDATED))) == (0, named), stale.out
    changes = docs(capsys, "changes", team, "--since", "2026-01-01", *ref)
    assert changes.code == 0
    assert {line.split("`")[1] for line in change_lines(changes)} == named
    for name in named:
        alone = docs(capsys, "stale", team, "--doc", name, *ref)
        assert (verdict(alone, name)[0], counts(alone)) == (OUTDATED, (1, 0, 0))
    commands = re.findall("`(git [^`]+)`", stale.out)
    assert commands == ["git fetch origin"] * len(named)
    assert any(base in call for call in started)
    assert not [call for call in started if any(name in call for name in odd)]
    assert not list(root.rglob("pwned"))


@POSIX_ONLY
def test_a_text_from_a_file_stays_text(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Outside a code span nothing of a file is left: no link, no mention, no HTML, and no character
    that hides or turns the text."""
    team, base = one_service(root)
    bait = "@octocat [x](https://example.test) <b>x</b> `\u202e`` #1"
    paths = f"src/{bait.replace('`', '')}"
    put(
        team,
        f"{bait.replace('/', '')}.md",
        doc(f"api {base[:7]} {paths}; {bait} not checked"),
    )
    put(
        team,
        "bad.md",
        doc(bait, owner=bait, changes=f"- 2026-11-02, {bait}: {bait}\n- {bait}\n"),
    )
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more)
        assert run.code == 1, run.out
        assert "\u202e" not in run.out + run.err
        for line in run.lines:
            outside = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "", line)
            assert not re.search(r"[@<`]|\]\(|https:|#1", outside), line


def test_no_path_of_this_machine_is_in_the_report_but_in_a_command(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team, base = one_service(root)
    web = team.services / "web"
    (web / ".git").rename(root / "away")
    write(web / ".git", "gitdir: nowhere\n")
    put(team, "bad.md", doc("soon"))
    put(team, "one.md", doc(f"web {base[:7]} src; billing {base[:7]} src"))
    put(team, "two.md", doc(f"api {'0' * 9} src"))
    run = docs(capsys, "stale", team)
    assert run.code == 1, run.out
    with_a_path = [line for line in run.lines if str(root.parent) in line]
    assert len(with_a_path) == 1 and "git fetch origin" in with_a_path[0], run.out


# --- use, cost, and no network --------------------------------------------------------------


@pytest.mark.parametrize(
    ("args", "said"),
    [
        (("stale",), "--project"),
        (("changes", "--project", "{project}"), "--since"),
        (("changes", "--project", "{project}", "--since", "2026-02-30"), "2026-02-30"),
        (("changes", "--project", "{project}", "--since", "soon"), "soon"),
        (("stale", "--project", "{project}", "--since", "2026-01-01"), "--since"),
        (("changes", "--project", "{project}", "--doc", "docs/one.md"), ""),
        (("--project", "{project}"), ""),
    ],
)
def test_wrong_use_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], args: tuple[str, ...], said: str
) -> None:
    team = world(root)
    put(team, "one.md", doc("2026-10-05"))
    with pytest.raises(SystemExit) as stopped:
        main(["team-docs", *(arg.format(project=team.project) for arg in args)])
    captured = capsys.readouterr()
    assert (stopped.value.code, captured.out) == (2, "")
    assert said in captured.err


def test_a_folder_that_is_not_the_team_project_is_refused_with_the_right_one(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root, "specs")
    put(team, "one.md", doc("2026-10-05"))
    # A service has docs of its own, which are none of the team.
    write(team.services / "api" / "docs" / "one.md", doc("2026-10-05"))
    plain = root / "plain"
    plain.mkdir()
    for folder, said in (
        (team.services, str(team.project)),
        (team.services / "api", str(team.project)),
        (team.project / "docs", str(team.project)),
        (plain, "team map"),
        (root / "nowhere", "not a folder"),
        (Path("team"), "absolute"),
    ):
        run = docs_at(capsys, "stale", folder)
        assert (run.code, run.out) == (2, ""), folder
        assert run.err.startswith("could not measure: ") and said in run.err, run.err


@pytest.mark.parametrize(
    "name",
    [
        "docs/none.md",
        "one.md",
        "docs/../README.md",
        "docs/notes.txt",
        "docs",
        "/one.md",
    ],
)
@pytest.mark.parametrize("ref", [(), ("--ref", "HEAD")])
def test_a_doc_that_is_not_in_the_docs_home_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], name: str, ref: tuple[str, ...]
) -> None:
    team = world(root)
    put(team, "one.md", doc("2026-10-05"))
    put(team, "notes.txt", doc("2026-10-05"))
    write(team.project / "README.md", doc("2026-10-05"))
    commit(team.project)
    assert docs(capsys, "stale", team, "--doc", "docs/one.md", *ref).code == 0
    run = docs(capsys, "stale", team, "--doc", name, *ref)
    assert (run.code, run.out) == (2, ""), run.out
    assert "docs/" in run.err, run.err


def test_a_ref_that_names_no_commit_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = world(root)
    put(team, "one.md", doc("2026-10-05"))
    for action, more in (("stale", ()), ("changes", ("--since", "2026-01-01"))):
        run = docs(capsys, action, team, *more, "--ref", "nowhere")
        assert (run.code, run.out, "nowhere" in run.err) == (2, "", True), run.err


def test_many_docs_take_as_many_git_calls_as_one(
    root: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each program start takes about as long as the whole work on a doc."""
    team, first = one_service(root)
    commits = [first]
    commits += [land(team, "api", {"src/n.py": f"{n}\n"}) for n in range(9)]
    trace = root / "trace.txt"
    monkeypatch.setenv(
        "GIT_TRACE", str(trace)
    )  # process state: git writes its calls there

    def calls() -> int:
        trace.unlink(missing_ok=True)
        run = docs(capsys, "stale", team)
        assert run.code == 0 and names(run, NOT_CHECKED) == [], run.out
        return trace.read_text(encoding="utf-8").count("trace: built-in: git ")

    put(team, "one.md", doc(f"api {first[:7]} src/orders"))
    alone = calls()
    assert alone > 5  # the calls are seen
    for number, made_then in enumerate(commits):
        for path in ("src/orders", "src/pay/b.py"):
            put(team, f"{number}/{Path(path).name}.md", doc(f"api {made_then} {path}"))
    assert calls() == alone


def in_a_process(args: Iterable[str], path: Path) -> tuple[int, bytes, bytes]:
    done = subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", *args],
        capture_output=True,
        env={**os.environ, "PATH": str(path), "GIT_ALLOW_PROTOCOL": ""},
        timeout=120,
        check=False,
    )
    return done.returncode, done.stdout, done.stderr


@POSIX_ONLY
def test_every_command_gives_the_same_without_a_host_tool_and_without_a_network(
    root: Path,
) -> None:
    """team-progress-and-docs#TC-129. The search path holds git, and in the second run a `gh` that
    leaves a mark. A page that a command writes is a part of what it gives, and is taken away, so
    that the next run writes it too."""
    team, base = one_service(root)
    land(team, "api", {"src/pay/b.py": "other\n"})
    put(team, "one.md", doc(f"api {base[:7]} src/pay; billing {base[:7]} src"))
    header = "---\nstatus: ready\nservices: [api]\n---\n\n# A title\n"
    write(team.project / "tasks/FEATURE-online-payment.md", header)
    with (team.project / ".gitignore").open("a", encoding="utf-8") as ignore:
        ignore.write("!/.specs/\n")  # without it `service-index` only stops
    git(team.project, "add", "-f", "tasks", "docs", ".gitignore")
    commit(team.project)
    git(team.project, "push", "-q", "origin", "HEAD:main")
    states, text, rules = (
        root / name for name in ("states.json", "text.md", "rules.md")
    )
    write(states, "[]")
    write(text, "What the pull request says\n")
    write(rules, "- Every change goes through a pull request.\n")
    project = ("--project", str(team.project))
    top = str(team.project)
    page = ("board", "--page", *project, "--date", "2026-12-24")
    commands: list[tuple[str, ...]] = [
        ("team-project", "where", "--from", str(team.services / "api")),
        ("team-project", "preflight", *project, "--text", str(text)),
        page,
        (*page, "--check"),
        (*page, "--write"),
        (*page, "--ref", "default"),
        ("board", "--page", *project, "--compare", str(states)),
        ("team-docs", "stale", *project),
        ("team-docs", "stale", *project, "--doc", "docs/one.md", "--ref", "default"),
        ("team-docs", "changes", *project, "--since", "2026-01-01"),
        ("scaffold", top, "--docs-home", "team-docs", "--dry-run"),
        ("service-index", "--workspace", str(team.services), "--tracked-location", top)
        + ("--rules-draft", str(rules)),
    ]
    real = git(root, "--exec-path").strip()
    plain, with_a_tool = root / "bin", root / "bin with gh"
    mark = root / "mark"
    for folder in (plain, with_a_tool):
        folder.mkdir()
        (folder / "git").symlink_to(Path(real) / "git")
    tool = with_a_tool / "gh"
    tool.write_text(f"#!/bin/sh\n: > '{mark}'\n", encoding="utf-8")
    tool.chmod(0o755)
    subprocess.run([tool], check=True)
    assert mark.exists()  # it does leave a mark
    mark.unlink()
    written = team.project / "PROGRESS.md"

    def given(args: tuple[str, ...], path: Path) -> tuple[int, bytes, bytes, bytes]:
        done = in_a_process(args, path)
        held = written.read_bytes() if written.exists() else b""
        written.unlink(missing_ok=True)
        return *done, held

    for args in commands:
        without = given(args, plain)
        code, out, _, held = without
        assert code == 0 and (out or held or "--check" in args), (args, without)
        assert bool(held) == ("--write" in args), args
        assert given(args, with_a_tool) == without, args
    assert not mark.exists()
