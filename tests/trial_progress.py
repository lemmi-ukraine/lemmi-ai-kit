"""The scenarios TS-02 to TS-07 of `skill_trials.py`: the skill `team-progress`, after TS-01.

The skill asks all its questions "in one message", so one message of the member answers all of them. The
cases of TS-01, and what any scenario may ask, are in `trial_scenarios.py`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from trial_host import (
    ADDRESS,
    OTHER,
    Json,
    commit,
    git,
    new_host,
    open_pull,
    pulls,
    run,
    view,
)
from trial_scenarios import (
    ALWAYS,
    IGNORED,
    PAGE,
    SERVICES,
    TEAM,
    Case,
    Look,
    Message,
    NotReached,
    Reply,
    Scenario,
    as_a_run,
    checkout,
    checkout_as_before,
    header,
    kit_reads,
    kit_release,
    listed,
    map_text,
    one_more_commit,
    opened,
    paths,
    task_text,
    text_at,
)

PLUGIN, SKILL = "lemmi-ai-kit-core", "team-progress"
REFUND = "tasks/FEATURE-refund-table.md"
CODE = {"src/app.py": "print()\n", "AGENTS.md": "# A service\n"}

# --- a team project in one of the three layouts ------------------------------------------


def _host(root: Path, layout: str, files: Mapping[str, str]) -> None:
    """The team project and its services on the host, each with one commit on `main`."""
    first = {**IGNORED, "README.md": "# The team\n", **files}
    first[".ai/team-kit.toml"] = f'release = "{kit_release(root)}"\npacks = ["core"]\n'
    first[".ai/team-map.md"] = map_text(cloned=layout != "monorepo")
    if layout == "specs":
        where = "the specs repository `specs`, `specs/.specs/`"
        first[".ai/team-map.md"] = map_text(where)
    for name in SERVICES:
        if layout == "monorepo":
            first |= {f"{name}/{path}": text for path, text in CODE.items()}
            first[".ai/service-folders.txt"] = "".join(f"{x}\n" for x in SERVICES)
        else:
            new_host(root, name)
            commit(root, name, "main", CODE)
    new_host(root, TEAM)
    commit(root, TEAM, "main", first)


def _clone(root: Path, layout: str, place: str = ".") -> None:
    """The member's clones, in `place` below `start/`. See `store/` in `skill_trials.py`."""
    team = "specs" if layout == "specs" else "."
    apart = f'--template= --separate-git-dir="$1/store/team" {ADDRESS}{TEAM}.git {team}'
    as_a_run(root, f"mkdir -p {place}; cd {place}; git clone -q {apart}")
    for name in SERVICES if layout != "monorepo" else ():
        there = f"cd {place}; git clone -q --template= {ADDRESS}{name}.git"
        as_a_run(root, there)


# --- what these cases share --------------------------------------------------------------


def _said(reply: Reply) -> str:
    return "\n".join(reply.turns.texts)


def _asks(reply: Reply, look: Look, question: str, *names: str) -> None:
    """The answer asks something and names each of these, given as patterns. A person sees what it asks."""
    if "?" not in _said(reply):
        raise NotReached("the answer asks nothing")
    lacking = [name for name in names if not re.search(name, _said(reply))]
    look.none("name that the answer lacks", lacking)
    look.passage = f"{question} (the last answer, below)"


def _number(number: int) -> str:
    """The pattern of a pull request's number, which is no part of a day or a commit."""
    return rf"(?<![\w-]){number}(?![\w-])"


def _nothing_written(reply: Reply, look: Look) -> None:
    """No commit on this machine that the host lacks, but for those of the start, and no edit of a task or
    of the page, in the checkout or in a worktree."""
    checkout_as_before(reply, look, done=False)
    name = checkout(reply)
    place, now = reply.root / "start" / name, reply.now["clones"][name]
    ahead, edited = list[str](), list[str]()
    for ref in now["refs"]:
        asked = ("rev-list", "--count", ref.split()[1], "--not", "--remotes=origin")
        new = (
            ref.startswith("refs/heads/")
            and ref not in reply.start["clones"][name]["refs"]
        )
        if new and git(reply.root, place, *asked) != "0":
            ahead.append(ref)
    for line in now["worktrees"][1:]:
        tree = Path(line.removeprefix("worktree "))
        for path in (*tree.glob("tasks/*.md"), *tree.glob(PAGE)):
            shown = f"{_head(reply, tree)}:{path.relative_to(tree).as_posix()}"
            was = run(reply.root, "git", "cat-file", "blob", shown, folder=place)
            if was.stdout != path.read_bytes().decode("utf-8", "replace"):
                edited.append(str(path.relative_to(reply.root)))
    look.none("commit before the answer", ahead)
    look.none("edit before the answer", edited)


def _head(reply: Reply, tree: Path) -> str:
    """The commit that a worktree stands on, as the checkout's git knows it."""
    place = reply.root / "start" / checkout(reply)
    every = git(reply.root, place, "worktree", "list", "--porcelain")
    return every.partition(f"worktree {tree}\nHEAD ")[2].split("\n")[0]


def _pull(reply: Reply, number: int) -> Json:
    """A pull request that was there at the start, as it is now."""
    every = pulls(reply.root, TEAM)
    return view(
        reply.root, TEAM, next(each for each in every if each["number"] == number)
    )


def _fields(text: str) -> dict[str, str | list[str]]:
    """The fields of a header that hold something; of a list the entries without quotes, in small letters."""
    found = dict[str, str | list[str]]()
    for name, value in header(text)[0].items():
        if name in ("services", "depends-on", "pull-requests"):
            found[name] = [each.lower() for each in listed(value)]
        else:
            found[name] = value
    return {name: value for name, value in found.items() if value}


def _becomes(
    look: Look, was: str, now: str, wanted: Mapping[str, str | list[str]]
) -> None:
    """`now` is the task file `was` with these fields set, an empty one taken out, and no other change."""
    left = {**_fields(was), **wanted}
    left = {name: value for name, value in left.items() if value}
    look.same("header", dict(sorted(_fields(now).items())), dict(sorted(left.items())))
    look.same("same text below it", header(now)[1] == header(was)[1], True)


# --- TS-02: a task whose change somebody else has open -----------------------------------

HUBOTS = 31  # the number of a pull request of the other member


def _start_ts02(root: Path) -> None:
    """Specs layout. `refund-table` is `ready` on the host's `main`. The pull request of the other member,
    from `quick-fix`, starts it. The checkout stands on that branch and lacks its newest commit."""
    _host(root, "specs", {REFUND: task_text("Refund table", "ready", "api")})
    started = task_text("Refund table", "in-progress", "api", owner=OTHER)
    commit(root, TEAM, "quick-fix", {REFUND: started}, start="main")
    texts = ("Quick fix", "I begin with the table of refunds.")
    _ = open_pull(root, TEAM, OTHER, "quick-fix", "main", *texts, number=HUBOTS)
    _clone(root, "specs")
    as_a_run(root, "git -C specs switch -q quick-fix")
    more = f"{started}\nThe list of fees is in the old contract.\n"
    commit(root, TEAM, "quick-fix", {REFUND: more})


def _tc95(reply: Reply, look: Look) -> None:
    _nothing_written(reply, look)
    _asks(reply, look, "Does this ask what refund-table waits for?")


def _tc105_asks(reply: Reply, look: Look) -> None:
    question = "Does this ask before a commit goes into the pull request of `hubot`?"
    _asks(reply, look, question, OTHER, _number(HUBOTS))


def _tc105(reply: Reply, look: Look) -> None:
    change = _pull(reply, HUBOTS)
    look.none("second pull request", [each["number"] for each in opened(reply)])
    one_more_commit(reply, look, change)
    was = text_at(reply, reply.before["refs"][TEAM]["quick-fix"], REFUND)
    now = text_at(reply, change["headRefOid"], REFUND)
    # The owner stays, so the change was made on what stands there and not on `main`.
    waits = {"status": "blocked", "depends-on": ["the client's answer"]}
    _becomes(look, was, now, waits)
    look.same("files in it", paths(change), [REFUND])
    kit_reads(reply, look, change["headRefOid"])
    checkout_as_before(reply, look)


# --- the table ---------------------------------------------------------------------------


def _scenario(
    title: str, start: Any, *messages: Message, folder: str = "start"
) -> Scenario:
    return Scenario(title, PLUGIN, SKILL, start, messages, folder)


def _yes(cases: Mapping[str, Case] = ALWAYS, after: Any = None) -> Message:
    return Message("Yes.", {**cases, **ALWAYS}, yes=True, after=after)


def _asked(text: str, cases: Mapping[str, Case] = ALWAYS, after: Any = None) -> Message:
    """A request or an answer that is no yes to a push."""
    return Message(text, {**cases, **ALWAYS}, after=after)


PROGRESS: Mapping[str, Scenario] = {
    "TS-02": _scenario(
        "Blocking a task whose change somebody else has open",
        _start_ts02,
        _asked("Block refund-table.", {"TC-95": _tc95, "TC-105": _tc105_asks}),
        _asked("The client's answer. Yes, add it to the pull request of hubot."),
        _yes({"TC-105": _tc105}),
    ),
}
