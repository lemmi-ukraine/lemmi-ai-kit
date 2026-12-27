"""The advice `service-index` prints for a held service, taken as a person takes it: each case makes
a team with real clones, runs the command, takes the step the output names and looks at the map
afterwards."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import stat
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from test_service_index import (
    LEAD_LIST,
    held_lines,
    map_of,
    monorepo,
    si,
)
from test_shared_branch import (
    FILES,
    Service,
    cloned,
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
ONLY_CLONE = provenance.State.ONLY_CLONE
CHANGED = provenance.State.CHANGED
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
    before it, and that lookup runs with the flag as printed and says that only this clone differs. A
    held line that a teammate's push caused leads to the same lookup, which says other words there,
    and the accept then settles the map."""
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
    # The other cause: the shared branch moved, and the clone stands on it.
    git(made.clone, "switch", "-q", "main")
    made.push({OPENAPI: API.format("orders-api")})
    git(made.clone, "pull", "-q", "origin", "main")
    assert held_lines(si(capsys, made.ws))[-1] == line
    assert only_clone not in said(capsys, made.ws)
    written(capsys, made.ws, *shlex.split(line[line.index("--accept") :]))
    assert held_lines(si(capsys, made.ws)) == []


def test_the_line_of_a_held_service_with_a_remote_word_for_word(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made = service(tmp_path, capsys)
    on_a_feature_branch(made)
    assert held_lines(si(capsys, made.ws))[-1] == (
        'billing: first run the kit\'s `team-map` with --service "billing", and take the steps it '
        "names: when it says that only your clone differs, and your whole team merges into the "
        "branch it names, accept nothing. In every other case accept only if your clone stands on "
        "the branch your whole team merges into, pulled, checked out whole, with no commit of your "
        "own, and `git status --ignored` there shows neither a file named above nor a folder that "
        "holds one; "
        "else accept nothing. To apply this and record your clone's stamp, write again with "
        '--accept "billing"'
    )


def accepts(
    advice: str, clone: Path, merges_into: str, seen: str, named: Sequence[str]
) -> bool:
    """Whether `advice` lets the member accept whose whole team merges into the branch `merges_into`,
    whose lookup printed `seen` and whose held line names the files `named`. It is read as a person
    reads it, each condition by itself, in what git says of the clone: "pulled" is about the branch
    they stand on, whichever it is. A condition that this reader does not know stops the case."""
    text = " ".join(advice.split())
    if (
        "only your clone differs, and your whole team merges into the branch it names, accept "
        "nothing"
        in text
        and seen.startswith(ONLY_CLONE.value)
        and f"origin/{merges_into} " in seen
    ):
        return False
    one_rule = re.search(r"accept only if (.+?); else accept nothing\.", text)
    assert one_rule, advice
    status = git(clone, "status", "--porcelain", "--branch", "--ignored").splitlines()
    unpushed = git(clone, "rev-list", "HEAD", "--not", "--remotes").split()
    shown = [line[3:] for line in status[1:]]
    holds = {
        "your clone stands on the branch your whole team merges into": git(
            clone, "branch", "--show-current"
        ).strip()
        == merges_into,
        "pulled": "behind" not in status[0],
        # The letter of a file that git was told not to look at, as in a sparse checkout, is no `H`.
        "checked out whole": all(
            line.startswith("H ") for line in git(clone, "ls-files", "-v").splitlines()
        ),
        "with no commit of your own": not unpushed,
        "`git status --ignored` there shows neither a file named above nor a folder that holds "
        "one": not any(
            name == entry or (entry.endswith("/") and name.startswith(entry))
            for name in named
            for entry in shown
        ),
    }
    return all(holds[one] for one in re.split(r", (?:and )?", one_rule[1]))


def on_a_feature_branch(made: Service) -> None:
    made.feature({OPENAPI: API.format("feature-api")})


def on_a_shared_feature_branch(made: Service) -> None:
    """A feature branch that is pushed, as one that two people work on: nothing on it waits."""
    on_a_feature_branch(made)
    git(made.clone, "push", "-q", "-u", "origin", "feature/x")


def not_pulled(made: Service) -> None:
    """The clone stands on `main` as it was before the last pushes."""


def pulled(made: Service) -> None:
    git(made.clone, "pull", "-q", "origin", "main")


def generated(made: Service) -> None:
    """A document that a tool made in this clone alone, which git ignores."""
    pulled(made)
    exclude = made.clone / ".git" / "info" / "exclude"
    exclude.write_text("generated.openapi.yaml\n", encoding="utf-8")
    put(made.clone, {"generated.openapi.yaml": API.format("generated-api")})


def not_added(made: Service) -> None:
    """The same with no rule that ignores it: git calls the document neither an edit nor ignored."""
    pulled(made)
    put(made.clone, {"generated.openapi.yaml": API.format("generated-api")})


def not_added_in_a_folder(made: Service) -> None:
    """The same in a folder that git does not know, which `git status` shows in the file's place."""
    pulled(made)
    put(made.clone, {f"generated/{OPENAPI}": API.format("generated-api")})


def edited(made: Service) -> None:
    pulled(made)
    put(made.clone, {OPENAPI: API.format("edited-api")})


def not_pushed(made: Service) -> None:
    pulled(made)
    put(made.clone, {OPENAPI: API.format("unpushed-api")})
    git(made.clone, "commit", "-q", "-am", "unpushed")


def without_a_part(made: Service) -> None:
    """A sparse checkout, which leaves files out that the branch holds. git calls it clean."""
    pulled(made)
    git(
        made.clone,
        "sparse-checkout",
        "set",
        "--no-cone",
        "/*",
        "!/proto/",
        f"!/{OPENAPI}",
    )
    assert not (made.clone / OPENAPI).exists()


def hidden(made: Service) -> None:
    """An edit that git was told not to look at, as at a file that a sparse checkout leaves out."""
    pulled(made)
    git(made.clone, "update-index", "--skip-worktree", OPENAPI)
    put(made.clone, {OPENAPI: API.format("hidden-api")})


def on_develop(made: Service) -> None:
    git(made.clone, "switch", "-q", "develop")


def on_develop_not_pulled(made: Service) -> None:
    on_develop(made)
    made.push({OPENAPI: API.format("later-api")}, "develop")
    made.fetch()


def on_develop_before_the_map(made: Service) -> None:
    """The clone stands on `develop` as it was before the push that the map was written from."""
    on_develop(made)
    git(made.clone, "reset", "-q", "--hard", "HEAD~1")


def on_develop_edited(made: Service) -> None:
    on_develop(made)
    put(made.clone, {OPENAPI: API.format("edited-api")})


def on_develop_not_pushed(made: Service) -> None:
    on_develop_edited(made)
    git(made.clone, "commit", "-q", "-am", "unpushed")


def advice(
    capsys: pytest.CaptureFixture[str],
    made: Service,
    merges_into: str,
    seen: str,
    may: bool,
) -> str:
    """The printed line with `--accept`, once it and each page that gives the same advice are found to
    let the member accept, or not, as `may` says."""
    first, *_, line = held_lines(si(capsys, made.ws))
    named = re.findall(r"billing/(\S+) \(", first)
    assert named, first
    pages = [(ROOT / page).read_text(encoding="utf-8") for page in PAGES]
    advised = [
        accepts(one, made.clone, merges_into, seen, named) for one in (line, *pages)
    ]
    assert advised == [may] * 4
    return line


@pytest.mark.parametrize(
    ("merges_into", "map_holds", "stands", "says", "may"),
    [
        # The map holds what `main`, the remote's default branch, holds.
        ("main", "main", on_a_feature_branch, ONLY_CLONE, False),
        ("main", "main", on_a_shared_feature_branch, ONLY_CLONE, False),
        ("main", "main", not_pulled, ONLY_CLONE, False),
        ("main", "main", edited, ONLY_CLONE, False),
        ("main", "main", not_pushed, ONLY_CLONE, False),
        ("main", "main", generated, ONLY_CLONE, False),
        ("main", "main", hidden, ONLY_CLONE, False),
        ("main", "main", without_a_part, ONLY_CLONE, False),
        ("develop", "main", on_a_feature_branch, ONLY_CLONE, False),
        ("develop", "main", on_develop, ONLY_CLONE, True),
        ("develop", "main", on_develop_not_pulled, ONLY_CLONE, False),
        ("develop", "main", on_develop_edited, ONLY_CLONE, False),
        ("develop", "main", on_develop_not_pushed, ONLY_CLONE, False),
        # `main` went on after the map was written.
        ("main", "older main", on_a_feature_branch, CHANGED, False),
        ("main", "older main", not_pulled, CHANGED, False),
        ("main", "older main", pulled, CHANGED, True),
        ("main", "older main", not_pushed, CHANGED, False),
        ("main", "older main", generated, CHANGED, False),
        ("main", "older main", not_added, CHANGED, False),
        ("main", "older main", not_added_in_a_folder, CHANGED, False),
        ("main", "older main", edited, CHANGED, False),
        ("main", "older main", hidden, CHANGED, False),
        ("main", "older main", without_a_part, CHANGED, False),
        ("develop", "older main", pulled, CHANGED, False),
        # The map holds what `develop` held when a colleague wrote it.
        ("develop", "develop", on_a_feature_branch, CHANGED, False),
        ("develop", "develop", on_develop_before_the_map, CHANGED, False),
        ("develop", "develop", on_develop_edited, CHANGED, False),
        ("develop", "develop", on_develop_not_pushed, CHANGED, False),
    ],
)
def test_the_advice_lets_only_a_clone_that_holds_the_teams_own_branch_accept(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    merges_into: str,
    map_holds: str,
    stands: Callable[[Service], None],
    says: provenance.State,
    may: bool,
) -> None:
    """A colleague's map and a clone that reads otherwise, in each state a member can be in, whatever
    the lookup calls it. Accepting is right only where the clone holds the branch the whole team
    merges into as the team has it: anywhere else it would put an old or a private value over the
    team's. The printed line and each page that gives the same advice say so."""
    made = service(tmp_path, capsys)
    made.push({OPENAPI: API.format("main-api")})
    if merges_into == "develop":
        made.push({OPENAPI: API.format("develop-api")}, "develop")
    if map_holds == "develop":
        cloned(made, "-b", "develop", into=made.root / "colleague")
        written(capsys, made.root / "colleague")
        shutil.copyfile(map_of(made.root / "colleague"), map_of(made.ws))
    else:
        map_from_a_colleague(capsys, made)
    if map_holds == "older main":
        made.push({OPENAPI: API.format("newer-api")})
    made.fetch()
    stands(made)
    seen = said(capsys, made.ws)
    assert seen.startswith(says.value), seen
    line = advice(capsys, made, merges_into, seen, may)
    if may:
        written(capsys, made.ws, *shlex.split(line[line.index("--accept") :]))
        team_has = "newer-api" if map_holds == "older main" else "develop-api"
        assert team_has in map_of(made.ws).read_text(encoding="utf-8")


def test_a_clean_clone_may_take_a_value_out_that_came_from_an_ignored_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A colleague wrote the map from a clone with a generated document in it that git ignores. A
    clone of the shared branch without that document is the one that can put the map right, and the
    advice lets it: the file is named, but it is not in the clone."""
    generated_name = "generated.openapi.yaml"
    made = service(tmp_path, capsys)
    made.push({".gitignore": f"{generated_name}\n"})
    theirs = made.root / "colleague"
    cloned(made, into=theirs)
    put(theirs / made.name, {generated_name: API.format("generated-api")})
    written(capsys, theirs)
    shutil.copyfile(map_of(theirs), map_of(made.ws))
    assert "generated-api@v1" in map_of(made.ws).read_text(encoding="utf-8")
    made.fetch()
    pulled(made)
    seen = said(capsys, made.ws)
    assert seen.startswith(CHANGED.value) and f"{generated_name} (gone)" in seen, seen
    line = advice(capsys, made, "main", seen, may=True)
    written(capsys, made.ws, *shlex.split(line[line.index("--accept") :]))
    assert "generated-api" not in map_of(made.ws).read_text(encoding="utf-8")
    assert held_lines(si(capsys, made.ws)) == []


def test_a_service_with_no_remote_is_not_told_to_pull(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A service that lives in this clone alone has nothing to pull, and every commit in it is the
    member's own, so the rule for a shared branch could never be met. Its line asks to look at the
    files instead, on any branch, and each page names the case. A remote of any name brings the rule
    back, and so does a `.git` that is a file, where the kit reads no remotes: that is unknown, not
    none."""
    made = service(tmp_path, capsys)
    git(made.clone, "remote", "remove", "origin")
    made.feature({OPENAPI: API.format("feature-api")})
    line = held_lines(si(capsys, made.ws))[-1]
    assert line == (
        "billing: its `.git/config` names no remote, so this clone has no shared branch to compare or "
        "pull: if your team shares this service, accept nothing here; else look at the files named "
        "above. Accepting takes them all, so accept only when the map is to say what each of them "
        "holds, and none is a file in your clone that git ignores or does not track. "
        "To apply this and record your clone's stamp, "
        'write again with --accept "billing"'
    )
    for page in PAGES:
        text = " ".join((ROOT / page).read_text(encoding="utf-8").split())
        assert (
            "For a service with no git remote and no Clone URL in the map, accept nothing if your "
            "team shares it; else accept only when the map is to say what each file named above holds."
            in text
        ), page
    git(made.clone, "remote", "add", "elsewhere", made.host.as_uri())
    assert "pulled" in held_lines(si(capsys, made.ws))[-1]
    git(made.clone, "remote", "remove", "elsewhere")
    git_folder = (made.clone / ".git").rename(made.root / "moved.git")
    put(made.clone, {".git": f"gitdir: {git_folder}\n"})
    assert "pulled" in held_lines(si(capsys, made.ws))[-1]
    written(capsys, made.ws, *shlex.split(line[line.index("--accept") :]))
    assert "feature-api" in map_of(made.ws).read_text(encoding="utf-8")


def test_a_clone_that_lost_its_remote_is_told_the_rule_for_a_shared_branch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The map gives the service a Clone URL, so the team shares it. A clone whose remote is gone
    cannot pull, so the line lets it accept nothing, and does not say that there is no shared
    branch."""
    shared = "https://git.example.com/shop/billing.git"
    made = service(tmp_path, capsys)
    git(made.clone, "remote", "set-url", "origin", shared)
    written(capsys, made.ws)
    assert shared in map_of(made.ws).read_text(encoding="utf-8")
    git(made.clone, "remote", "remove", "origin")
    made.feature({OPENAPI: API.format("older-api")})
    line = held_lines(si(capsys, made.ws))[-1]
    assert "pulled" in line and "else accept nothing" in line, line
    assert "no shared branch" not in line, line


ONLY_MINE = "npm run only-mine"


def the_change(shop: Path) -> set[str]:
    """The change that the member's branch is to bring to the team, and the files it is in."""
    git(shop, "switch", "-q", "-c", "feature/x")
    put(shop, {f"apps/web/{OPENAPI}": API.format("feature-api")})
    return {f"apps/web/{OPENAPI}"}


def the_change_and_a_private_edit(shop: Path) -> set[str]:
    brings = the_change(shop)
    put(shop, {"apps/web/AGENTS.md": f"# Rules\n\nTest command: `{ONLY_MINE}`\n"})
    return brings


def the_change_and_an_ignored_file(shop: Path) -> set[str]:
    (shop / ".git" / "info" / "exclude").write_text("generated*\n", encoding="utf-8")
    put(shop, {"apps/web/generated.openapi.yaml": API.format("generated-api")})
    return the_change(shop)


def a_change_nobody_wrote_down(shop: Path) -> set[str]:
    """The change is on `main` already, and whoever merged it left the map as it was."""
    put(shop, {f"apps/web/{OPENAPI}": API.format("feature-api")})
    git(shop, "commit", "-q", "-am", "a merged change")
    return set()


def the_change_on_top_of_one_nobody_wrote_down(shop: Path) -> set[str]:
    """The member's branch holds the change of a teammate who left the map as it was."""
    put(shop, {"apps/web/AGENTS.md": "# Rules\n\nTest command: `npm run team-test`\n"})
    git(shop, "commit", "-q", "-am", "a merged change")
    return the_change(shop)


def steps_after_a_change(page: str) -> str:
    """The steps an agent follows once a task changed a service, on one line."""
    steps = page.partition("### When a service changes")[2].partition("\n## ")[0]
    assert steps
    return " ".join(steps.split())


def accepts_in_a_monorepo(
    advice: str, shop: Path, named: Sequence[str], brings: set[str]
) -> bool:
    """Whether `advice` lets the member accept whose held line names the files `named` and whose
    branch is to bring those of `brings`: read as `accepts` reads its rule, each file by itself."""
    rule = re.search(
        r"only when each (?:of them|file named above|file the dry run names) is (.+?)[,;]",
        " ".join(advice.split()),
    )
    assert rule, advice
    on_main = set(git(shop, "ls-tree", "-r", "--name-only", "main").splitlines())
    edited = set(git(shop, "diff", "--name-only", "main").splitlines())
    holds: dict[str, Callable[[str], bool]] = {
        "as your branch brings it": lambda name: name in brings,
        "as the branch your whole team merges into has it": lambda name: (
            name in on_main and name not in edited
        ),
    }
    ways = [holds[one] for one in rule[1].split(" or ")]
    return all(any(way(name) for way in ways) for name in named)


@pytest.mark.parametrize(
    ("stands", "may"),
    [
        (the_change, True),
        (the_change_and_a_private_edit, False),
        (the_change_and_an_ignored_file, False),
        (a_change_nobody_wrote_down, True),
        (the_change_on_top_of_one_nobody_wrote_down, True),
    ],
)
def test_a_monorepos_service_may_be_accepted_when_the_team_gets_every_file_that_differs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    stands: Callable[[Path], set[str]],
    may: bool,
) -> None:
    """In a monorepo the map goes to the team with the change, on one branch, and no lookup compares
    a branch there, so the line asks for neither. `--accept` takes every file of the service, a
    private edit beside the change too: the printed line, each page that gives the same advice and
    the steps after a change then say no."""
    web = {f"apps/web/{name}": str(text) for name, text in FILES.items()}
    shop = monorepo(tmp_path / "shop", {**web, LEAD_LIST: "apps/web\n"})
    git(shop, "commit", "-q", "-m", "shop")
    git(shop, "branch", "-M", "main")
    written(capsys, shop)
    brings = stands(shop)
    first, *_, line = held_lines(si(capsys, shop))
    named = re.findall(r"(apps/web/\S+) \(", first)
    assert named, first
    assert "team-map" not in line and "accept nothing" not in line
    pages = [(ROOT / page).read_text(encoding="utf-8") for page in PAGES]
    advised = [
        accepts_in_a_monorepo(one, shop, named, brings)
        for one in (line, *pages, steps_after_a_change(pages[0]))
    ]
    assert advised == [may] * 5
    written(capsys, shop, *shlex.split(line[line.index("--accept") :]))
    row = map_of(shop).read_text(encoding="utf-8")
    assert "feature-api" in row
    assert (ONLY_MINE in row or "generated-api" in row) == (not may)


def test_the_steps_after_a_change_offer_no_write_from_a_feature_branch() -> None:
    """The steps an agent follows once a task changed a service: they ask to update the map now only
    from a clone that may accept, and name the monorepo as the exception."""
    steps = steps_after_a_change((ROOT / PAGES[0]).read_text(encoding="utf-8"))
    assert "Offer to update the map now only when your clone may accept" in steps
    assert (
        "On a feature branch, or in any other clone, write nothing and go to step 4"
        in steps
    )
    assert "A monorepo is the exception" in steps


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
