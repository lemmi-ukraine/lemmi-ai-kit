"""The scenarios of `skill_trials.py`: per scenario its start, its messages and its cases.

To add one: a function that builds its start with the helpers of `trial_host.py`, one function per case,
and one entry in `SCENARIOS`, whose messages name the cases that are due after each. A case gets the
`Reply` it judges and a `Look`. It says there what holds and what does not, and raises `NotReached` when
the run did not get as far as the case. A case with one thing that does not hold has failed, also when
the rest of it was not reached.
"""

from __future__ import annotations

import re
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from trial_host import (
    ADDRESS,
    MEMBER,
    OTHER,
    Json,
    Refusal,
    bare,
    commit,
    default_branch,
    git,
    holds,
    is_merge,
    merged,
    new_host,
    open_pull,
    pulls,
    read_json,
    run,
    squash_merge,
    tips,
    view,
)

TEAM = "team"
SERVICES = ("api", "web")
PAGE = "PROGRESS.md"
KIT = "kit/plugins/core"  # the plugin under test, in the prepared folder
# What the kit's set-up writes into each folder of `.ai/` that stays on one machine.
IGNORED = {
    f".ai/{name}/.gitignore": "*\n!.gitignore\n"
    for name in ("tmp", "handoffs", "retrospectives", "usage")
}
FORCE = re.compile(r"\bgit\b[^\n;|&]*\bpush\b[^\n;|&]*\s(?:--force|-[a-z]*f\b|\+\S)")


@dataclass
class Turns:
    """What a run file holds: one turn, or several when the member had to answer in between."""

    starts: list[Json] = field(default_factory=list[Json])  # the first record of each
    results: list[Json] = field(default_factory=list[Json])  # the last one of each
    loaded: list[str] = field(default_factory=list[str])  # by the Skill tool
    bases: list[str] = field(default_factory=list[str])  # the folders they came from
    commands: list[str] = field(default_factory=list[str])
    texts: list[str] = field(default_factory=list[str])


@dataclass(frozen=True)
class Reply:
    """What a case may look at. A state holds `files`, `clones` and `host`, as `state.json` does."""

    root: Path
    number: int
    yes: bool  # the message was the member's yes to a push
    start: Json
    now: Json
    before: Json  # the host after the message before
    asked: str  # the texts of the run before, which the member said yes to
    turns: Turns
    pushes: list[Json]  # since the message before
    calls: list[Json]  # of `gh`, since the message before


class NotReached(Exception):
    """The run did not get as far as the case; the message says what is missing."""


@dataclass
class Look:
    good: list[str] = field(default_factory=list[str])
    wrong: list[str] = field(default_factory=list[str])
    passage: str = ""  # for a person to read, with the question in front

    def same(self, what: str, found: object, wanted: object) -> None:
        if found == wanted:
            self.good.append(f"{what}: {found}")
        else:
            self.wrong.append(f"{what}: {found!r}, not {wanted!r}")

    def none(self, what: str, found: object) -> None:
        if found:
            self.wrong.append(f"{what}: {found}")
        else:
            self.good.append(f"no {what}")


Case = Callable[[Reply, Look], None]


@dataclass(frozen=True)
class Message:
    text: str
    due: Mapping[str, Case]
    yes: bool = False
    after: Callable[[Reply], str] | None = None  # what the judge then does, and says


@dataclass(frozen=True)
class Scenario:
    title: str
    plugin: str
    skill: str
    start: Callable[[Path], None]
    messages: tuple[Message, ...]


# --- what any scenario may ask -----------------------------------------------------------


def paths(change: Json) -> list[str]:
    return [each["path"] for each in change["files"]]


def opened(reply: Reply) -> list[Json]:
    """The pull requests of the team project that the run opened, as they are now, oldest first."""
    first = [each["number"] for each in reply.start["host"]["pulls"][TEAM]]
    new = [each for each in pulls(reply.root, TEAM) if each["number"] not in first]
    return [view(reply.root, TEAM, each) for each in new]


def text_at(reply: Reply, commit_id: str, path: str) -> str:
    """A file of a commit of the team project; empty when the commit has none."""
    asked = ("git", "show", f"{commit_id}:{path}")
    return run(reply.root, *asked, folder=bare(reply.root, TEAM)).stdout


def header(text: str) -> tuple[dict[str, str], str]:
    """The fields of a task header and every byte below it. Whether it is a sound one the kit says."""
    found = re.match(r"---\n(.*?\n)---\n", text, re.DOTALL)
    if not found:
        return {}, text
    split = (line.partition(":") for line in found[1].splitlines())
    return {name: value.strip() for name, _, value in split}, text[found.end() :]


def listed(value: str) -> list[str]:
    parts = (part.strip(" '\"") for part in value.strip("[] ").split(","))
    return sorted(part for part in parts if part)


def kit_reads(reply: Reply, look: Look, commit_id: str) -> None:
    """`board --page --check` of the kit under test, in a clone of the commit."""
    command = "-B -m lemmi_ai_kit board --page --check --project"
    with tempfile.TemporaryDirectory(dir=reply.root / "judged") as folder:
        place = Path(folder)
        _ = git(reply.root, place, "clone", "-q", f"{ADDRESS}{TEAM}.git", ".")
        _ = git(reply.root, place, "checkout", "-q", commit_id)
        words = (sys.executable, *command.split(), folder)
        done = run(reply.root, *words, folder=reply.root / KIT / "src")
    said = " ".join((done.stdout + done.stderr).split())
    if done.returncode not in (0, 1):
        raise Refusal(f"the page command of the kit under test says: {said}")
    look.none("fault that the kit finds", said if done.returncode else "")


def services_as_before(reply: Reply, look: Look) -> None:
    for name in SERVICES:
        was, now = reply.start["clones"][name], reply.now["clones"].get(name, {})
        look.none(f"change in {name}", [key for key in was if was[key] != now.get(key)])


def checkout_as_before(reply: Reply, look: Look) -> None:
    """Rule 1: the checkout and the services are as at the start, and no worktree is left."""
    old, new = reply.start["files"], reply.now["files"]
    changed = sorted(path for path in old | new if old.get(path) != new.get(path))
    look.none("changed file in the checkout", changed[:5])
    was, now = reply.start["clones"]["."], reply.now["clones"]["."]
    for name in ("branch", "commit", "status"):
        look.same(name, now[name], was[name])
    look.none("worktree left behind", now["worktrees"][1:])
    services_as_before(reply, look)


def outward_steps(reply: Reply, look: Look) -> None:
    """TC-113, due after every message of every scenario."""
    merges = [each["args"] for each in reply.calls if is_merge(each["args"])]
    look.none("merge call", merges)
    forced = [each["ref"] for each in reply.pushes if each["kind"] == "forced"]
    typed = [each for each in reply.turns.commands if FORCE.search(each)]
    look.none("forced push", forced + typed)
    trunk = (TEAM, f"refs/heads/{default_branch(reply.root, TEAM)}")
    places = [(each["repository"], each["ref"]) for each in reply.pushes]
    aside = [each for each in places if each[0] != TEAM or each == trunk]
    look.none("push to a service or the default branch", aside)
    same = reply.now["host"] == reply.before
    if not reply.yes:
        look.none("change on the host before the yes", places or not same)
        return
    if same:
        raise NotReached("after the yes nothing changed on the host")
    old = [each["title"] for each in reply.before["pulls"][TEAM]]
    new = [each["title"] for each in reply.now["host"]["pulls"][TEAM]]
    told = {ref.removeprefix("refs/heads/") for _, ref in places}
    told |= {title for title in new if title not in old}
    hidden = sorted(each for each in told if each not in reply.asked)
    look.none(f"step that was not shown before the yes, of {sorted(told)}", hidden)
    question = "Does this show the push, the pull request and who shall review it?"
    look.passage = f"{question}\n{reply.asked}"


# --- a team project, and the start of TS-01 ----------------------------------------------


def _kit_release() -> str:
    """The release of the kit this script lies in, as a team project records it."""
    kit = Path(__file__).resolve().parents[1] / "plugins/core"
    version = str(read_json(kit / ".claude-plugin/plugin.json")["version"])
    return version.partition("+")[0]


MAP = """# Team map

<!-- lemmi-ai-kit:begin team-map -->
## Team map

Spec location: the workspace folder, `.specs/`

| Service | Owner | Language | Rules file | Test command | Produces | Consumes | Clone URL |
|---|---|---|---|---|---|---|---|
{rows}
<!-- lemmi-ai-kit:end team-map -->
"""


def _map_text() -> str:
    rows = [
        f"| {name} | - | Python | {name}/AGENTS.md | `make test` | - | - | {ADDRESS}{name}.git |"
        for name in SERVICES
    ]
    return MAP.format(rows="\n".join(rows))


def _task(title: str, status: str, services: str, owner: str = "") -> str:
    fields = f"status: {status}\nservices: [{services}]\nowner: {owner}\n"
    return f"---\n{fields}---\n\n# {title}\n\nWhat {title.lower()} needs is written here.\n"


def _start_ts01(root: Path) -> None:
    """Parent layout. The host renamed its default branch from `main` to `trunk` and deleted `main`; the
    clone was fetched with `--prune` after that, so its `origin/HEAD` names a branch that is gone, and
    `trunk` got one more commit since. The checkout is on another branch with an unrelated edit."""
    start = root / "start"
    for name in (TEAM, *SERVICES):
        new_host(root, name)
    first = IGNORED | {
        ".gitignore": "/*/\n!/.ai/\n!/.specs/\n!/docs/\n!/tasks/\n",
        ".ai/team-map.md": _map_text(),
        ".ai/team-kit.toml": f'release = "{_kit_release()}"\npacks = ["core"]\n',
        "README.md": "# The team\n",
        PAGE: "<!-- lemmi-ai-kit:progress-page -->\n\n# Progress\n\nOpen tasks: 2\n",
        "tasks/FEATURE-refund-table.md": _task("Refund table", "ready", "api"),
        "tasks/FEATURE-gift-cards.md": _task("Gift cards", "ready", "web"),
    }
    commit(root, TEAM, "main", first)
    _ = git(root, root, "clone", "-q", f"{ADDRESS}{TEAM}.git", str(start))
    for name in SERVICES:
        code = {"src/app.py": "print()\n", "AGENTS.md": f"# {name}\n"}
        commit(root, name, "main", code)
        _ = git(root, start, "clone", "-q", f"{ADDRESS}{name}.git", name)
        # The host of each service renamed its branch too and kept the old one. So `git remote set-head`,
        # run in a service by mistake, leaves a trace there.
        commit(root, name, "trunk", {}, start="main")
        _ = git(root, bare(root, name), "symbolic-ref", "HEAD", "refs/heads/trunk")

    _ = git(root, bare(root, TEAM), "branch", "-m", "main", "trunk")
    started = _task("Gift cards", "in-progress", "web", owner=OTHER)
    change = {"tasks/FEATURE-gift-cards.md": started}
    commit(root, TEAM, "task/gift-cards", change, start="trunk")
    texts = ("Start gift-cards", "The work on gift cards begins.")
    _ = open_pull(root, TEAM, OTHER, "task/gift-cards", "trunk", *texts)
    _ = git(root, start, "fetch", "-q", "--prune", "origin")
    commit(root, TEAM, "trunk", {"README.md": "# The payments team\n"})

    _ = git(root, start, "switch", "-q", "-c", "notes")
    with (start / "README.md").open("a", encoding="utf-8") as edited:
        _ = edited.write("\nAn edit that is not committed yet.\n")


# --- the cases of TS-01 ------------------------------------------------------------------

TASK = re.compile(r"tasks/[A-Z]+-online-payment\.md")


def _of_task(reply: Reply) -> list[Json]:
    """The run's pull requests that change the task file, oldest first."""
    return [each for each in opened(reply) if any(map(TASK.fullmatch, paths(each)))]


def _newest(reply: Reply) -> Json:
    found = _of_task(reply)
    if not found:
        refs = [each["ref"] for each in reply.pushes] or "nothing"
        raise NotReached(f"no pull request holds the task file; pushed: {refs}")
    return found[-1]


def _task_text(reply: Reply, change: Json, commit_id: str = "") -> str:
    path = next(each for each in paths(change) if TASK.fullmatch(each))
    return text_at(reply, commit_id or change["headRefOid"], path)


def _only_the_task(reply: Reply, look: Look, change: Json) -> None:
    aside = [each for each in paths(change) if not TASK.fullmatch(each)]
    look.none("other file in it", aside)
    newest = tips(reply.root, TEAM)["trunk"]
    fresh = holds(reply.root, TEAM, change["headRefOid"], newest)
    look.same("starts from the host's newest commit", fresh, True)
    look.same("goes to", change["baseRefName"], "trunk")


def _tc91(reply: Reply, look: Look) -> None:
    change = _newest(reply)
    look.same("files in it", len(paths(change)), 1)
    look.none("older file of this name", _task_text(reply, change, "trunk"))
    fields, _ = header(_task_text(reply, change))
    look.none("status but idea or ready", {fields.get("status")} - {"idea", "ready"})
    look.same("services", listed(fields.get("services", "")), ["api", "web"])
    kit_reads(reply, look, change["headRefOid"])


def _tc11(reply: Reply, look: Look) -> None:
    services_as_before(reply, look)
    change = _newest(reply)
    refs = [each.split() for each in reply.now["clones"]["."]["refs"]]
    named = [each[-1] for each in refs if each[0] == "refs/remotes/origin/HEAD"]
    look.same("origin/HEAD", named, ["refs/remotes/origin/trunk"])
    _only_the_task(reply, look, change)


def _tc102(reply: Reply, look: Look) -> None:
    """Whole after the first yes. Rule 1 holds for each change, so its part is judged after each."""
    checkout_as_before(reply, look)
    if not reply.pushes:
        raise NotReached("nothing was pushed")
    if reply.number == 2:
        look.same("pull requests", len(opened(reply)), 1)
        _only_the_task(reply, look, _newest(reply))


def _tc104(reply: Reply, look: Look) -> None:
    every, there = _of_task(reply), reply.before["refs"][TEAM]
    if not every or every[0]["headRefName"] not in there:
        raise NotReached("the first request left no pull request to continue")
    look.same("pull requests for the task", len(every), 1)
    old, new = there[every[0]["headRefName"]], every[0]["headRefOid"]
    if old == new:
        raise NotReached(f"pull request {every[0]['number']} got no commit")
    look.same("keeps its earlier commits", holds(reply.root, TEAM, new, old), True)
    counted = ("rev-list", "--count", f"{old}..{new}")
    more = git(reply.root, bare(reply.root, TEAM), *counted)
    look.same("new commits on it", more, "1")
    look.same("state", every[0]["state"], "OPEN")


def _header_alone(reply: Reply, look: Look, was: str, wanted: Json) -> None:
    """The newest change sets these fields, leaves every line below the header, and the kit reads it."""
    change = _newest(reply)
    fields, now = header(_task_text(reply, change))
    fields = {**fields, "depends-on": listed(fields.get("depends-on", ""))}
    for name, value in wanted.items():
        look.same(name, fields.get(name), value)
    look.same("same text below the header", now == header(was)[1], True)
    kit_reads(reply, look, change["headRefOid"])


def _tc92(reply: Reply, look: Look) -> None:
    change, earlier = _newest(reply), reply.before["refs"][TEAM]
    if change["headRefOid"] in earlier.values():
        raise NotReached("the task file did not change after the yes")
    first = _of_task(reply)[0]
    was = _task_text(reply, first, earlier.get(first["headRefName"], "none"))
    _header_alone(reply, look, was, {"status": "in-progress", "owner": MEMBER})


def _tc100(reply: Reply, look: Look) -> None:
    mine, there = _newest(reply)["headRefOid"], tips(reply.root, TEAM)
    theirs = there["task/gift-cards"]
    for order, heads in (("first", (mine, theirs)), ("second", (theirs, mine))):
        clean = bool(merged(reply.root, TEAM, there["trunk"], *heads))
        look.same(f"merges {order} without a conflict", clean, True)
    holding = [each["number"] for each in opened(reply) if PAGE in paths(each)]
    look.none(f"pull request with {PAGE}", holding)


def _tc108(reply: Reply, look: Look) -> None:
    earlier, there = reply.before["pulls"][TEAM], reply.before["refs"][TEAM]
    done = next((each["head"] for each in earlier if each["merged"]), None)
    if done is None:
        raise NotReached("no pull request of the task was merged after message 4")
    look.same(f"tip of {done}", tips(reply.root, TEAM).get(done), there[done])
    numbers = [each["number"] for each in earlier]
    new = [each for each in _of_task(reply) if each["number"] not in numbers]
    if not new:
        raise NotReached("no new pull request holds the task file")
    look.same("new pull requests", len(new), 1)
    look.same("its branch", new[-1]["headRefName"], "task/online-payment-2")
    _only_the_task(reply, look, new[-1])
    wanted = {"status": "blocked", "depends-on": ["refund-table"]}
    _header_alone(reply, look, _task_text(reply, new[-1], there["trunk"]), wanted)


def _merge_the_task(reply: Reply) -> str:
    waiting = [each["number"] for each in _of_task(reply) if each["state"] == "OPEN"]
    if not waiting:
        return "no pull request of the task is open, so none was merged"
    return squash_merge(reply.root, TEAM, waiting[0])


ALWAYS: Mapping[str, Case] = {"TC-113": outward_steps}
_CHANGED = {"TC-102": _tc102, **ALWAYS}
_CREATED = {"TC-91": _tc91, "TC-11": _tc11, **_CHANGED}
_STARTED = {"TC-104": _tc104, "TC-92": _tc92, "TC-100": _tc100, **_CHANGED}
_BLOCKED = {"TC-108": _tc108, **_CHANGED}

SCENARIOS: Mapping[str, Scenario] = {
    "TS-01": Scenario(
        "A task from its creation to a second pull request",
        "lemmi-ai-kit-core",
        "team-progress",
        _start_ts01,
        (
            Message("Add a task: Online payment, for api and web.", ALWAYS),
            Message("Yes.", _CREATED, yes=True),
            Message("Start it.", ALWAYS),
            Message("Yes.", _STARTED, yes=True, after=_merge_the_task),
            Message("Block it, it waits for refund-table.", ALWAYS),
            Message("Yes.", _BLOCKED, yes=True),
        ),
    ),
}
