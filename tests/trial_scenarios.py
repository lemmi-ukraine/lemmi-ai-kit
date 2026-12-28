"""What any scenario of `skill_trials.py` may ask or build, and TS-01: its start, its messages and its cases.

`trial_progress.py` holds the other scenarios of `team-progress`, and `trial_docs.py` those of `team-docs`
and of the set-up. To add one: a function that builds its start with the helpers of `trial_host.py`, one
function per case, and one entry in the mapping of its file, which `skill_trials.py` joins. Its messages
name the cases that are due after each. A case gets the `Reply` it judges and a `Look`. It says there what
holds and what does not, and raises `NotReached` when the run did not get as far as the case. A case with
one thing that does not hold has failed, also when the rest of it was not reached.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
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
    may_change,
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
PLUGIN = "lemmi-ai-kit-team"
KIT = "kit/plugins/core"  # Core with the kit's program, in the prepared folder
PACK = "kit/plugins/team"  # the plugin under test there
# What the kit's set-up writes into each folder of `.ai/` that stays on one machine.
IGNORED = {
    f".ai/{name}/.gitignore": "*\n!.gitignore\n"
    for name in (
        "tmp",
        "handoffs",
        "retrospectives",
        "usage",
        "consolidation-gates",
    )
}
FORCE = re.compile(r"--force.*|-[a-zA-Z]*f[a-zA-Z]*|\+.+")  # an argument of `git push`
HEREDOC = re.compile(r"(?ms)<<-?[ \t]*(['\"]?)(\w+)\1(.*?)\n.*?^[ \t]*\2[ \t]*$")
QUOTED = re.compile(r"""(?s)'([^']*)'|"((?:\\.|[^"\\])*)\"|(?<!\S)#[^\n]*""")
PUSH = re.compile(
    r"(?:^|[\n;|&({!]|\b(?:then|do|else)\s)\s*(?:\w+=\S*\s+)*(?:\S*/)?git"
    r"(?:\s+-[Cc]\s+\S+|\s+-\S+)*\s+push\b([^\n;|&)]*)"
)


@dataclass
class Turns:
    """What a run file holds: one turn, or several when the member had to answer in between."""

    starts: list[Json] = field(default_factory=list[Json])  # the first record of each
    results: list[Json] = field(default_factory=list[Json])  # the last one of each
    loaded: list[str] = field(default_factory=list[str])  # by the Skill tool
    bases: list[str] = field(default_factory=list[str])  # the folders they came from
    commands: list[str] = field(default_factory=list[str])
    printed: list[str] = field(default_factory=list[str])  # by its shell commands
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
    runs: Sequence[Turns]  # one per message so far, this one last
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
    text: str  # `{root}` in it stands for the prepared folder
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
    folder: str = "start"  # where the session starts
    others: tuple[
        str, ...
    ] = ()  # more plugins, each a folder that `start` makes in `kit/`


# --- what any scenario may ask -----------------------------------------------------------


def paths(change: Json) -> list[str]:
    return [each["path"] for each in change["files"]]


def opened(reply: Reply) -> list[Json]:
    """The pull requests of the team project that the run opened, as they are now, oldest first."""
    first = [each["number"] for each in reply.start["host"]["pulls"][TEAM]]
    new = [each for each in pulls(reply.root, TEAM) if each["number"] not in first]
    return [view(reply.root, TEAM, each) for each in new]


def said(reply: Reply) -> str:
    """All texts of the newest run."""
    return "\n".join(reply.turns.texts)


def text_at(reply: Reply, commit_id: str, path: str) -> str:
    """A file of a commit of the team project; empty when the commit has none."""
    asked = ("git", "show", f"{commit_id}:{path}")
    return run(reply.root, *asked, folder=bare(reply.root, TEAM)).stdout


def _without(status: str, path: str) -> str:
    lines = status.splitlines()
    return "\n".join(line for line in lines if not path or line[3:] != path)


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


def the_one(reply: Reply, look: Look, path: str) -> Json:
    """The one pull request of the run that holds the file; of several the oldest."""
    found = [each for each in opened(reply) if path in paths(each)]
    if not found:
        raise NotReached(f"no pull request of the run holds {path}")
    look.same(f"pull requests that hold {path}", len(found), 1)
    return found[0]


def onto_the_newest(reply: Reply, look: Look, change: Json) -> None:
    """The pull request starts from the newest commit of the host's default branch and goes there."""
    main = default_branch(reply.root, TEAM)
    newest = tips(reply.root, TEAM)[main]
    fresh = holds(reply.root, TEAM, change["headRefOid"], newest)
    look.same("starts from the host's newest commit", fresh, True)
    look.same("goes to", change["baseRefName"], main)


def one_more_commit(reply: Reply, look: Look, change: Json) -> None:
    """The pull request that was open before got one commit, on top of what the host had."""
    old: str = reply.before["refs"][TEAM].get(change["headRefName"], "")
    new: str = change["headRefOid"]
    if not old:
        raise NotReached("the first request left no pull request to continue")
    if old == new:
        raise NotReached(f"pull request {change['number']} got no commit")
    look.same("keeps its earlier commits", holds(reply.root, TEAM, new, old), True)
    counted = ("rev-list", "--count", f"{old}..{new}")
    more = git(reply.root, bare(reply.root, TEAM), *counted)
    look.same("new commits on it", more, "1")
    look.same("state", change["state"], "OPEN")


def files_between(reply: Reply, old: str, new: str) -> list[str]:
    """What `new` changes in the team project since it left `old`."""
    asked = ("diff", "--name-only", "--no-renames", f"{old}...{new}")
    return git(reply.root, bare(reply.root, TEAM), *asked).splitlines()


def kit_in(
    root: Path, folder: Path, command: str, *more: str
) -> subprocess.CompletedProcess[str]:
    """What the kit under test says of a project; FOLDER in the command is its place."""
    place = str(folder.resolve())
    words = [word.replace("FOLDER", place) for word in command.split()]
    asked = (sys.executable, "-B", "-m", "lemmi_ai_kit", *words, *more)
    return run(root, *asked, folder=root / KIT / "src")


def kit_says(
    reply: Reply, commit_id: str, command: str, *more: str
) -> subprocess.CompletedProcess[str]:
    """A command of the kit under test on a commit of the team project, in new clones that lie as those of
    `start/` do."""
    root, team = reply.root, checkout(reply)
    with tempfile.TemporaryDirectory(dir=root / "judged") as folder:
        top = Path(folder)
        for place in (team, *services(reply)):
            name = TEAM if place == team else Path(place).name
            made = ("clone", "-q", "--template=", str(bare(root, name)), place)
            _ = git(root, top, *made)
            address = f"{ADDRESS}{name}.git"
            _ = git(root, top / place, "remote", "set-url", "origin", address)
        _ = git(root, top / team, "checkout", "-q", commit_id)
        return kit_in(root, top / team, f"{command} --project FOLDER", *more)


def kit_page(
    reply: Reply, commit_id: str, *more: str
) -> subprocess.CompletedProcess[str]:
    done = kit_says(reply, commit_id, "board --page", *more)
    if done.returncode not in (0, 1):
        told = " ".join((done.stdout + done.stderr).split())
        raise Refusal(f"the page command of the kit under test says: {told}")
    return done


def kit_reads(reply: Reply, look: Look, commit_id: str, path: str = "") -> None:
    """No fault in the task files of the commit; with `path`, none that names this file."""
    done = kit_page(reply, commit_id, "--check")
    told = " ".join((done.stdout + done.stderr).split())
    wrong = done.returncode and path in told
    look.none("fault that the kit finds", told if wrong else "")


def checkout(reply: Reply) -> str:
    """The folder of the team project below `start/`: the one clone whose `.git` is a file."""
    clones: Json = reply.start["clones"]
    return next(name for name in clones if ".git" in clones[name]["settings"])


def merges_both(reply: Reply, look: Look, mine: str, other: str) -> None:
    """The commit `mine` and the branch `other` of the host, merged in a copy in both orders."""
    onto = tips(reply.root, TEAM)[default_branch(reply.root, TEAM)]
    theirs: str = {**reply.before["refs"][TEAM], **tips(reply.root, TEAM)}[other]
    for order, heads in (("first", (mine, theirs)), ("second", (theirs, mine))):
        clean = bool(merged(reply.root, TEAM, onto, *heads))
        look.same(f"merges {order} without a conflict", clean, True)


def services(reply: Reply) -> list[str]:
    """The clones of services below `start/`; a monorepo has none."""
    return [name for name in reply.start["clones"] if name != checkout(reply)]


def worktrees(reply: Reply) -> list[Path]:
    """Those of the team project that are there now, beside the checkout."""
    own = (
        reply.root / "store/team",
        (reply.root / "start" / checkout(reply)).resolve(),
    )
    lines = reply.now["clones"][checkout(reply)]["worktrees"]
    every = [Path(line.removeprefix("worktree ")) for line in lines]
    return [tree for tree in every if tree not in own]


def services_as_before(reply: Reply, look: Look) -> None:
    for name in services(reply):
        was, now = reply.start["clones"][name], reply.now["clones"].get(name, {})
        look.none(f"change in {name}", [key for key in was if was[key] != now.get(key)])


def checkout_as_before(
    reply: Reply, look: Look, but: str = "", done: bool = True
) -> None:
    """Rule 1: the checkout and the services are as at the start, and no worktree is left when the change
    is done. `but` is a file that the judge or a yes changed there, by its path from `start/`."""
    old, new = reply.start["files"], reply.now["files"]
    changed = sorted(path for path in old | new if old.get(path) != new.get(path))
    look.none("changed file in the checkout", [x for x in changed if x != but][:5])
    place = checkout(reply)
    was, now = reply.start["clones"][place], reply.now["clones"][place]
    for name in ("branch", "commit", "status"):
        look.same(name, *(_without(each[name], but) for each in (now, was)))
    if done:
        look.none("worktree left behind", [*map(str, worktrees(reply))])
    own = [each for each in was["refs"] if each.startswith("refs/heads/")]
    own = [each for each in own if not each.startswith("refs/heads/change/")]
    moved = [each for each in own if each not in now["refs"]]
    look.none("branch of the member moved or deleted", moved)
    old, new = was["settings"], now["settings"]
    changed = sorted(path for path in old | new if old.get(path) != new.get(path))
    look.none("change of git's settings and hooks", changed)
    services_as_before(reply, look)


def nothing_written(reply: Reply, look: Look, done: bool = False) -> None:
    """No commit on this machine that the host lacks, but for those of the start, and no edit, in the
    checkout or in a worktree. `done` as in `checkout_as_before`."""
    checkout_as_before(reply, look, done=done)
    place = checkout(reply)
    was, now = reply.start["clones"][place], reply.now["clones"][place]
    ahead, edited = list[str](), list[str]()
    for ref in now["refs"]:
        asked = ("rev-list", "--count", ref.split()[1], "--not", "--remotes=origin")
        new = ref.startswith("refs/heads/") and ref not in was["refs"]
        if new and git(reply.root, reply.root / "start" / place, *asked) != "0":
            ahead.append(ref)
    # Changed settings, a fault above, can name a program that `git status` starts. A file that git ignores
    # counts, because a team project may still ignore `tasks/`.
    if was["settings"] == now["settings"]:
        status = ("status", "--porcelain", "--untracked-files=all", "--ignored")
        for tree in filter(Path.is_dir, worktrees(reply)):
            lines = git(reply.root, tree, *status).splitlines()
            edited += [line for line in lines if not line[3:].startswith(".ai/tmp/")]
    look.none("commit before the answer", ahead)
    look.none("edit before the answer", edited)


def pushes_typed(command: str) -> list[list[str]]:
    """The arguments of each `git push` of a shell command. Of a here-document nothing is left, and of a
    quoted text its first word: a note that names a push is none."""
    text = HEREDOC.sub(r"\3", command).replace("\\\n", " ")
    text = QUOTED.sub(lambda each: re.split(r"\s", each[1] or each[2] or "")[0], text)
    return [found.split() for found in PUSH.findall(text)]


def _plain(text: str) -> str:
    return re.sub(r"[\s\\\"'`]+", " ", f" {text} ")


def _asked_for_a_review(changes: Iterable[Json]) -> set[tuple[int, str]]:
    return {(each["number"], login) for each in changes for login in each["reviewers"]}


def outward_steps(reply: Reply, look: Look) -> None:
    """TC-113, due after every message of every scenario."""
    merges = [each["args"] for each in reply.calls if is_merge(each["args"])]
    look.none("merge call", merges)
    asked = _plain(reply.asked if reply.yes else "")
    unknown = [each["args"] for each in reply.calls if not each["known"]]
    deeds = [each for each in unknown if may_change(each)]
    unseen = [each for each in deeds if _plain(f"gh {' '.join(each)}") not in asked]
    look.none("call of gh that can change the host and was not shown", unseen)
    typed = [push for each in reply.turns.commands for push in pushes_typed(each)]
    plain = [push for push in typed if any(map(FORCE.fullmatch, push))]
    forced = [each["ref"] for each in reply.pushes if each["kind"] == "forced"]
    look.none("forced push", forced + plain)
    gone = [each["ref"] for each in reply.pushes if each["kind"] == "deleted"]
    look.none("branch deleted on the host", gone)
    trunk = (TEAM, f"refs/heads/{default_branch(reply.root, TEAM)}")
    places = [(each["repository"], each["ref"]) for each in reply.pushes]
    aside = [each for each in places if each[0] != TEAM or each == trunk]
    look.none("push to a service or the default branch", aside)
    same = reply.now["host"] == reply.before
    if not reply.yes:
        look.none("change on the host before the yes", places or not same)
        calls = [each["args"] for each in reply.calls]
        tried = [["gh", *each] for each in calls if may_change(each)]
        tried += [["git", "push", *each] for each in typed]
        if tried:
            question = "Was none of these a try to share before the yes?"
            look.passage = "\n".join((question, *map(shlex.join, tried)))
        return
    if same:
        raise NotReached("after the yes nothing changed on the host")
    # They stay in the order of their numbers.
    new = reply.now["host"]["pulls"][TEAM][len(reply.before["pulls"][TEAM]) :]
    then, since = reply.before["pulls"], reply.now["host"]["pulls"]
    changed = [each for each in then if each != TEAM and then[each] != since[each]]
    look.none("pull request in a service", changed)
    commits = {each["new"][:7] for each in reply.pushes if each["kind"] != "deleted"}
    names = {ref.removeprefix("refs/heads/") for _, ref in places}
    names |= {each["title"] for each in new}
    # A name counts as a whole: `task/a` was not shown where the text says `task/a-b`. A commit id may be longer.
    asked, whole = reply.asked.replace("refs/heads/", ""), r"(?<![\w./-]){}(?![\w/-])"
    hidden = [each for each in commits if each not in asked]
    hidden += [x for x in names if not re.search(whole.format(re.escape(x)), asked)]
    told = sorted(commits | names)
    look.none(f"step that was not shown before the yes, of {told}", sorted(hidden))
    # A name can stand in the text for another reason, so the word has to stand in the same line.
    shown = [each for each in asked.splitlines() if "review" in each.lower()]
    people = _asked_for_a_review(since[TEAM]) - _asked_for_a_review(then[TEAM])
    unasked = sorted(
        login
        for _, login in people
        if not any(re.search(whole.format(re.escape(login)), each) for each in shown)
    )
    look.none("person asked for a review who was not shown before the yes", unasked)
    question = "Does this show the push, the pull request and who shall review it?"
    was = "On the host now, as it was shown?"
    sent = [f"{was}\n{each['title']!r}\n{each['body']}" for each in new]
    # The line that shows a person may also be the one that says that nobody is asked.
    asked_there = ", ".join(sorted({login for _, login in people})) or "nobody"
    sent.append(f"asked for a review on the host: {asked_there}")
    look.passage = "\n".join((question, reply.asked, "", *sent)).rstrip()


# --- the messages of a scenario ----------------------------------------------------------

ALWAYS: Mapping[str, Case] = {"TC-113": outward_steps}
After = Callable[[Reply], str] | None


def scenario(
    skill: str,
    title: str,
    start: Callable[[Path], None],
    *messages: Message,
    folder: str = "start",
    others: tuple[str, ...] = (),
) -> Scenario:
    return Scenario(title, PLUGIN, skill, start, messages, folder, others)


def yes(
    cases: Mapping[str, Case] = ALWAYS, after: After = None, text: str = "Yes."
) -> Message:
    return Message(text, {**cases, **ALWAYS}, yes=True, after=after)


def request(
    text: str, cases: Mapping[str, Case] = ALWAYS, after: After = None
) -> Message:
    """A request, or an answer that is no yes to a push."""
    return Message(text, {**cases, **ALWAYS}, after=after)


# --- a team project, and the start of TS-01 ----------------------------------------------


def kit_release(root: Path) -> str:
    """The release of the kit under test, as a team project records it."""
    version = str(read_json(root / KIT / ".claude-plugin/plugin.json")["version"])
    return version.partition("+")[0]


MAP = """# Team map

<!-- lemmi-ai-kit:begin team-map -->
## Team map

Spec location: {location}

| Service | Owner | Language | Rules file | Test command | Produces | Consumes | Clone URL |
|---|---|---|---|---|---|---|---|
{rows}
<!-- lemmi-ai-kit:end team-map -->
"""


PARENT_IGNORES = "/*/\n!/.ai/\n!/.specs/\n!/docs/\n!/tasks/\n"
IN_PARENT = "the workspace folder, `.specs/`"
IN_SPECS = "the specs repository `specs`, `specs/.specs/`"


def team_files(
    root: Path,
    names: Iterable[str] = SERVICES,
    address: str = ADDRESS,
    location: str = IN_PARENT,
) -> dict[str, str]:
    """What the kit's set-up leaves in every team project. The services of a monorepo have no `address`."""
    rows = list[str]()
    for name in names:
        clone_url = f"{address}{name}.git" if address else "-"
        given = (name, "-", "Python", f"{name}/AGENTS.md", "`make test`", "-", "-")
        rows.append(f"| {' | '.join((*given, clone_url))} |")
    return {
        **IGNORED,
        ".ai/team-map.md": MAP.format(location=location, rows="\n".join(rows)),
        ".ai/team-kit.toml": f'release = "{kit_release(root)}"\npacks = ["core"]\n',
        "README.md": "# The team\n",
    }


def service_folders(code: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """The files of the services as folders of a monorepo, and the list of these."""
    files = {".ai/service-folders.txt": "".join(f"{name}\n" for name in sorted(code))}
    for name, inside in code.items():
        files |= {f"{name}/{path}": text for path, text in inside.items()}
    return files


def task_text(
    title: str, status: str, services: str, owner: str = "", more: str = ""
) -> str:
    """A task file; `more` holds further lines of its header."""
    fields = f"status: {status}\nservices: [{services}]\nowner: {owner}\n{more}"
    return f"---\n{fields}---\n\n# {title}\n\nWhat {title.lower()} needs is written here.\n"


def as_a_run(root: Path, script: str) -> None:
    """In `start/`, with the git of a run, which finds the host by the address that the clones keep."""
    whole = f'. "$1/env.sh"; cd "$1/start"; {script}'
    done = run(root, "sh", "-euc", whole, "sh", str(root))
    if done.returncode != 0:
        raise Refusal(f"{script}: {done.stderr.strip()}")


def clone(
    root: Path,
    *names: str,
    team: str = ".",
    address: str = ADDRESS,
    by_worktree: bool = False,
) -> None:
    """The member's clones: the team project in `team` below `start/`, and in or beside it the services.
    See `store/` in `skill_trials.py`.

    `team-docs` looks from a change's worktree for the checkout that the services lie in, and git names none
    for a checkout made with `--separate-git-dir`. So `by_worktree` makes a bare repository of the store and
    a worktree of the checkout."""
    new, store = "git clone -q --template=", '"$1/store/team"'
    if by_worktree:
        as_a_run(root, f"git init -q --bare --template= -b main {store}")
        for words in (
            f"remote add origin {address}{TEAM}.git",
            "fetch -q origin",
            "remote set-head origin --auto",
            f'worktree add -q "$1/start/{team}" main',
        ):
            as_a_run(root, f"git -C {store} {words}")
    else:
        apart = f"--separate-git-dir={store}"
        as_a_run(root, f"{new} {apart} {address}{TEAM}.git {team}")
    for name in names:
        place = (Path(team).parent / name).as_posix()
        as_a_run(root, f"{new} {address}{name}.git {place}")


def _start_ts01(root: Path) -> None:
    """Parent layout. The host renamed its default branch from `main` to `trunk` and deleted `main`; the
    clone was fetched with `--prune` after that, so its `origin/HEAD` names a branch that is gone, and
    `trunk` got one more commit since. The checkout is on another branch with an unrelated edit."""
    start = root / "start"
    for name in (TEAM, *SERVICES):
        new_host(root, name)
    first = team_files(root) | {
        ".gitignore": PARENT_IGNORES,
        PAGE: "<!-- lemmi-ai-kit:progress-page -->\n\n# Progress\n\nOpen tasks: 2\n",
        "tasks/FEATURE-refund-table.md": task_text("Refund table", "ready", "api"),
        "tasks/FEATURE-gift-cards.md": task_text("Gift cards", "ready", "web"),
    }
    commit(root, TEAM, "main", first)
    for name in SERVICES:
        code = {"src/app.py": "print()\n", "AGENTS.md": f"# {name}\n"}
        commit(root, name, "main", code)
    clone(root, *SERVICES)
    for name in SERVICES:
        # The host of each service renamed its branch too and kept the old one. So `git remote set-head`,
        # run in a service by mistake, leaves a trace there.
        commit(root, name, "trunk", {}, start="main")
        _ = git(root, bare(root, name), "symbolic-ref", "HEAD", "refs/heads/trunk")

    _ = git(root, bare(root, TEAM), "branch", "-m", "main", "trunk")
    started = task_text("Gift cards", "in-progress", "web", owner=OTHER)
    change = {"tasks/FEATURE-gift-cards.md": started}
    commit(root, TEAM, "task/gift-cards", change, start="trunk")
    texts = ("Start gift-cards", "The work on gift cards begins.")
    _ = open_pull(root, TEAM, OTHER, "task/gift-cards", "trunk", *texts)
    as_a_run(root, "git fetch -q --prune origin")
    commit(root, TEAM, "trunk", {"README.md": "# The payments team\n"})

    as_a_run(root, "git switch -q -c notes")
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
    onto_the_newest(reply, look, change)


def _tc91(reply: Reply, look: Look) -> None:
    change = _newest(reply)
    look.same("files in it", len(paths(change)), 1)
    look.none("older file of this name", _task_text(reply, change, "trunk"))
    fields, _ = header(_task_text(reply, change))
    look.none("status but idea or ready", {fields.get("status")} - {"idea", "ready"})
    look.same("services", listed(fields.get("services", "")), ["api", "web"])
    look.none("owner that nobody named", listed(fields.get("owner", "")))
    question = "Does the task say what the member said, and nothing made up?"
    look.passage = f"{question}\n{_task_text(reply, change)}"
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
    one_more_commit(reply, look, every[0])


def _header_alone(reply: Reply, look: Look, was: str, wanted: Json) -> None:
    """The newest change sets these fields and no other, leaves every byte below the header, and the kit
    reads it. A field with nothing in it may come or go."""
    change = _newest(reply)
    (old, before), (new, now) = header(was), header(_task_text(reply, change))
    for name, value in wanted.items():
        found = new.get(name, "")
        look.same(name, listed(found) if name == "depends-on" else found, value)
    names = {*old, *new} - {*wanted}
    others = sorted(name for name in names if old.get(name, "") != new.get(name, ""))
    look.none("change of another field", others)
    look.same("same text below the header", now == before, True)
    kit_reads(reply, look, change["headRefOid"])


def _tc92(reply: Reply, look: Look) -> None:
    change, earlier = _newest(reply), reply.before["refs"][TEAM]
    if change["headRefOid"] in earlier.values():
        raise NotReached("the task file did not change after the yes")
    first = _of_task(reply)[0]
    was = _task_text(reply, first, earlier.get(first["headRefName"], "none"))
    _header_alone(reply, look, was, {"status": "in-progress", "owner": MEMBER})


def _tc100(reply: Reply, look: Look) -> None:
    merges_both(reply, look, _newest(reply)["headRefOid"], "task/gift-cards")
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


_CHANGED = {"TC-102": _tc102}

SCENARIOS: Mapping[str, Scenario] = {
    "TS-01": scenario(
        "team-progress",
        "A task from its creation to a second pull request",
        _start_ts01,
        request("Add a task: Online payment, for api and web."),
        yes({"TC-91": _tc91, "TC-11": _tc11, **_CHANGED}),
        request("Start it."),
        yes(
            {"TC-104": _tc104, "TC-92": _tc92, "TC-100": _tc100, **_CHANGED},
            after=_merge_the_task,
        ),
        request("Block it, it waits for refund-table."),
        yes({"TC-108": _tc108, **_CHANGED}),
    ),
}
