"""The advice `service-index` prints for a held service, taken as a person takes it: each case makes
a team with real clones, runs the command, takes the step the output names and looks at the map
afterwards."""

from __future__ import annotations

import os
import re
import shlex
import stat
from collections.abc import Callable
from pathlib import Path

import pytest
from test_service_index import (
    held_lines,
    map_of,
    si,
)
from test_shared_branch import (
    FILES,
    Service,
    git,
    map_from_a_colleague,
    put,
    said,
    service,
    written,
)

from lemmi_ai_kit import provenance, service_index
from lemmi_ai_kit.cli import main

OPENAPI = "openapi.yaml"
API = "openapi: 3.0.3\ninfo:\n  title: {}\n  version: v1\n"
ROOT = Path(__file__).parents[1]
# The pages that give the advice of the printed line in words of their own.
PAGES = (
    "plugins/core/skills/kit-setup/references/workspace-mode.md",
    "docs/working-as-a-team.md",
    "docs/adoption-guide.md",
)


@pytest.fixture(autouse=True)
def no_ambient_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """git reads no configuration of this machine's owner: environment variables only."""
    config = tmp_path / "gitconfig"
    config.write_text("[maintenance]\n\tauto = false\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


# --- a held service ---------------------------------------------------------------------------


def test_the_line_of_a_held_service_sends_a_feature_branch_to_the_lookup_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The member's clone stands on a feature branch. The line with `--accept` names a lookup
    before it, that lookup runs with the flag as printed, and the words the line waits for are the
    ones it prints. A held line that a teammate's push caused leads to the same lookup, which says other
    words there, and the accept then settles the map."""
    made = service(tmp_path, capsys)
    made.feature({OPENAPI: API.format("feature-api")})
    line = held_lines(si(capsys, made.ws))[-1]
    command, *flags = shlex.split(
        line.partition("`")[2].partition(",")[0].replace("`", "")
    )
    assert (command, flags) == ("team-map", ["with", "--service", "billing"])
    assert line.index(command) < line.index("--accept")
    assert main([command, "--workspace", str(made.ws), *flags[1:]]) == 0
    only_clone = provenance.State.ONLY_CLONE.value
    assert only_clone in capsys.readouterr().out
    assert only_clone in line
    # The other cause: the shared branch moved, and the clone stands on it.
    git(made.clone, "switch", "-q", "main")
    made.push({OPENAPI: API.format("orders-api")})
    git(made.clone, "pull", "-q", "origin", "main")
    assert held_lines(si(capsys, made.ws))[-1] == line
    assert only_clone not in said(capsys, made.ws)
    written(capsys, made.ws, *shlex.split(line[line.index("--accept") :]))
    assert held_lines(si(capsys, made.ws)) == []


def accepts(advice: str, seen: str, clone: Path, merges_into: str) -> bool:
    """Whether `advice` sends a member to `--accept` whose lookup printed `seen` and whose whole team
    merges into the branch `merges_into`. It is read as a person reads it: each condition it names is
    looked up in the lookup's line or in the clone. One that this reader does not know stops the
    case."""
    said_so = re.search(
        rf"while (?:it|that) says {provenance.State.ONLY_CLONE.value}[^.;]*?, accept nothing"
        r"(?:, unless (.+?))?(?:; else,|\. Else)",
        " ".join(advice.replace("`", "").split()),
    )
    assert said_so, advice
    if provenance.State.ONLY_CLONE.value not in seen:
        return True
    if said_so[1] is None:
        return False
    matching = re.search(r"origin/(\S+) \(last fetched: [^)]+\) matches the map", seen)
    assert matching, seen
    there = git(clone, "branch", "--show-current").strip() == merges_into
    both = f"origin/{merges_into}...HEAD"
    behind, ahead = git(clone, "rev-list", "--left-right", "--count", both).split()
    own = ahead != "0" or bool(git(clone, "status", "--porcelain"))
    other = "your whole team merges into another branch than the one it"
    holds = {
        f"{other} says matches the map": merges_into != matching[1],
        "your clone stands on that other branch": there,
        "pulled": behind == "0",
        "with no edit or commit of your own": not own,
    }
    return all(holds[one] for one in re.split(r", and |, | and ", said_so[1]))


def on_a_feature_branch(made: Service) -> None:
    made.feature({OPENAPI: API.format("feature-api")})


def not_pulled(made: Service) -> None:
    """The map on this machine is newer than the clone, which stands on `main`."""


def edited(made: Service) -> None:
    git(made.clone, "pull", "-q", "origin", "main")
    put(made.clone, {OPENAPI: API.format("edited-api")})


def not_pushed(made: Service) -> None:
    git(made.clone, "pull", "-q", "origin", "main")
    put(made.clone, {OPENAPI: API.format("unpushed-api")})
    git(made.clone, "commit", "-q", "-am", "unpushed")


def on_develop(made: Service) -> None:
    git(made.clone, "switch", "-q", "develop")


def on_develop_not_pulled(made: Service) -> None:
    on_develop(made)
    made.push({OPENAPI: API.format("later-api")}, "develop")
    made.fetch()


def on_develop_edited(made: Service) -> None:
    on_develop(made)
    put(made.clone, {OPENAPI: API.format("edited-api")})


def on_develop_not_pushed(made: Service) -> None:
    on_develop_edited(made)
    git(made.clone, "commit", "-q", "-am", "unpushed")


@pytest.mark.parametrize(
    ("merges_into", "stands", "may"),
    [
        ("main", on_a_feature_branch, False),
        ("main", not_pulled, False),
        ("main", edited, False),
        ("main", not_pushed, False),
        ("develop", on_a_feature_branch, False),
        ("develop", on_develop, True),
        ("develop", on_develop_not_pulled, False),
        ("develop", on_develop_edited, False),
        ("develop", on_develop_not_pushed, False),
    ],
)
def test_the_advice_lets_only_a_clone_that_holds_the_teams_own_branch_accept(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    merges_into: str,
    stands: Callable[[Service], None],
    may: bool,
) -> None:
    """The remote calls `main` its default, a colleague's map matches it, and the member's clone reads
    otherwise. Accepting is right only where the whole team merges into another branch and the clone
    holds that branch as the team has it: anywhere else it would put an old or a private value over
    the team's. The printed line and each page that gives the same advice say so."""
    made = service(tmp_path, capsys)
    made.push({OPENAPI: API.format("main-api")})
    map_from_a_colleague(capsys, made)
    if merges_into == "develop":
        made.push({OPENAPI: API.format("develop-api")}, "develop")
    made.fetch()
    stands(made)
    seen = said(capsys, made.ws)
    assert seen.startswith(provenance.State.ONLY_CLONE.value), seen
    line = held_lines(si(capsys, made.ws))[-1]
    pages = [(ROOT / page).read_text(encoding="utf-8") for page in PAGES]
    advised = [accepts(one, seen, made.clone, merges_into) for one in (line, *pages)]
    assert advised == [may] * 4
    if may:
        written(capsys, made.ws, *shlex.split(line[line.index("--accept") :]))
        assert "develop-api" in map_of(made.ws).read_text(encoding="utf-8")


@pytest.mark.parametrize("what", ["file", "folder"])
def test_a_file_that_cannot_be_read_is_never_called_changed_nor_offered_for_accepting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], what: str
) -> None:
    """The system refuses this member an OpenAPI document that the last write read, or the folder
    it lies in. The held lines name it as unread now, call nothing edited or gone and print no
    `--accept`. With the file readable again nothing is held and the map is the same. Skipped and
    counted where mode 000 refuses nothing: on Windows and as root."""
    made = service(
        tmp_path, capsys, {**FILES, "api/deep/openapi.yaml": API.format("x")}
    )
    before = map_of(made.ws).read_bytes()
    target = made.clone / "api"
    if what == "file":
        target = target / "deep" / OPENAPI
    mode = stat.S_IMODE(target.stat().st_mode)
    target.chmod(0)
    try:
        if os.access(target, os.R_OK):
            pytest.skip("mode 000 refuses nothing here: counted, never a pass")
        run = si(capsys, made.ws)
    finally:
        target.chmod(mode)
    held = "\n".join(held_lines(run))
    assert run.code == 2, run.out
    assert (
        f"billing/{target.relative_to(made.clone).as_posix()} ({service_index.UNREAD_NOW})"
        in held
    )
    changes = [f"({change.value})" for change in provenance.Change]
    reason = provenance.clone_state("billing")
    assert not [word for word in (*changes, "--accept", reason) if word in held], held
    again = si(capsys, made.ws, "--write")
    assert (again.code, held_lines(again)) == (0, []), again.out
    assert map_of(made.ws).read_bytes() == before


def test_an_edit_beside_an_unread_file_is_named_and_waits_for_that_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One document edited and another one unread now: both are named, each as what it is, and
    no `--accept` is printed. Once the second one can be read, the edit alone is held, with its
    `--accept`."""
    made = service(tmp_path, capsys, {**FILES, "other.openapi.yaml": API.format("x")})
    put(made.clone, {"other.openapi.yaml": API.format("y")})
    target = made.clone / OPENAPI
    mode = stat.S_IMODE(target.stat().st_mode)
    target.chmod(0)
    try:
        if os.access(target, os.R_OK):
            pytest.skip("mode 000 refuses nothing here: counted, never a pass")
        held = held_lines(si(capsys, made.ws))
    finally:
        target.chmod(mode)
    assert "billing/other.openapi.yaml (edited)" in held[0]
    assert f"billing/{OPENAPI} ({service_index.UNREAD_NOW})" in held[0]
    assert provenance.clone_state("billing") in held[0]
    assert "--accept" not in "\n".join(held)
    held = held_lines(si(capsys, made.ws))
    assert service_index.UNREAD_NOW not in held[0] and "--accept" in held[-1]
