"""`board --page --compare`: the tasks of a team against the states of their pull requests.

`task_files` reads the tasks, of the default branch as last fetched, and `progress_page` runs the
command. This module reads the states file that an agent wrote and lays the comparison out. It asks no
git host: with an empty list of states it names the addresses that the agent is to read. Three rules
hold:

1. **What is not known is no verdict.** A task is compared when each of its pull requests has one
   state, `OPEN`, `MERGED` or `CLOSED`. Every other task that names one is not checked: it is named,
   and it is in neither figure. So is a task with an address that may not go to `gh`, also when the
   file holds a state for it, and one for whose address the file holds two states. A state for an
   address that no task names is said, since a renamed repository answers with a new address.
2. **The states file reads whole or not at all.** One entry of another form and nothing is compared:
   exit 2. What an agent meant with it would be a guess.
3. **The comparison is text for a pull request.** The name of a file, a status, an address and a state
   are shown as code, so nothing in it becomes a link, a mention or HTML. A task is named by its file:
   that is what a person changes, and two files may have one slug.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import cast

from lemmi_ai_kit.spec_tables import BYTE_ORDER_MARK, CouldNotMeasure
from lemmi_ai_kit.task_files import TASKS, Files, code, codes
from lemmi_ai_kit.task_header import PullRequest, Status, TeamTask, may_go_to_gh

# For each address, as `_key` spells it, every state that the states file gives it, each with the
# address as the file has it.
States = Mapping[str, Mapping[str, str]]

_OPEN = "OPEN"
_MERGED = "MERGED"
_KNOWN = frozenset((_OPEN, _MERGED, "CLOSED"))  # closed: not merged, and not open
_ENTRY = ("url", "state")
# A state is shown only as one word: another text may hold an address with a password.
_WORD_RE = re.compile(r"[A-Za-z_]{1,40}")
_GH_FORM = code("https://github.com/<owner>/<repository>/pull/<number>")

# An open pull request is at odds with these: the work is over, or it has not begun.
_NONE_OPEN: tuple[Status, ...] = ("done", "idea", "ready")
# In these a pull request is expected, so a task without one is counted.
_WORKED_ON: tuple[Status, ...] = ("in-progress", "blocked", "done")


def _key(address: str) -> str:
    """The spelling two addresses of one pull request share: the host reads an owner and a repository
    without regard to letter case. An address holds only ASCII, and a sign outside it is never made
    equal to one, as the small letter of the Kelvin sign would be."""
    return address.lower() if address.isascii() else address


# --- the states file ------------------------------------------------------------------------


def _entry(entry: object) -> tuple[str, str] | str:
    """The address and the state of one entry, or what is wrong with it."""
    if not isinstance(entry, tuple):  # `read_states` reads an object as its pairs
        return "is no object"
    pairs = cast("tuple[tuple[str, object], ...]", entry)
    texts: list[str] = []
    for name in _ENTRY:
        values = [value for key, value in pairs if key == name]
        if len(values) > 1:
            return f"has more than one `{name}`"
        if not values or not isinstance(values[0], str):
            return f"has no `{name}` that is a text"
        texts.append(values[0])
    return texts[0], texts[1]


def read_states(path: Path, project: Path) -> States:
    """The states that the file at `path` holds; could not measure, for `project`, when one part of it
    does not read."""

    def refused(what: str) -> CouldNotMeasure:
        fix = (
            "to fix, write one JSON list there that holds, for each pull request, the object that "
            "`gh pr view <address> --json url,state` prints; the list [] shows which to read"
        )
        return CouldNotMeasure(project, None, f"--compare {path} {what}; {fix}")

    if not path.is_absolute():
        what = f"--compare {path} is a relative path; every path argument is absolute"
        raise CouldNotMeasure(project, None, what)
    try:
        text = path.read_bytes().removeprefix(BYTE_ORDER_MARK).decode("utf-8")
        held: object = json.loads(text, object_pairs_hook=tuple)
    except OSError as error:
        raise refused(f"could not be read ({type(error).__name__})") from None
    except (ValueError, RecursionError) as error:  # not UTF-8 is a ValueError too
        raise refused(f"holds no JSON that can be read ({error})") from None
    if not isinstance(held, list):
        raise refused("holds no list")
    states: dict[str, dict[str, str]] = {}
    for number, each in enumerate(cast("list[object]", held), start=1):
        entry = _entry(each)
        if isinstance(entry, str):
            raise refused(f"does not read: entry {number} {entry}")
        address, state = entry
        states.setdefault(_key(address), {}).setdefault(state, address)
    return states


# --- the comparison -------------------------------------------------------------------------


def _state(pull_request: PullRequest, states: States) -> str | None:
    """The state of a pull request; None when it is not known."""
    if not pull_request.for_gh:
        return None
    given = states.get(_key(pull_request.address), {})
    return next(iter(given)) if len(given) == 1 and _KNOWN.issuperset(given) else None


def not_used(files: Files, states: States) -> list[str]:
    """What to say of the addresses in `states` that no task of `files` names, when there are any. Only
    the form that `gh` prints is shown: another may hold a password."""
    named = {
        _key(each.address)
        for task in files.tasks.values()
        for each in task.pull_requests
    }
    given = [
        next(iter(each.values())) for key, each in states.items() if key not in named
    ]
    if not given:
        return []
    shown = [code(address) for address in given if may_go_to_gh(address)]
    if hidden := len(given) - len(shown):
        shown.append(f"{hidden} not shown here, being none of the form {_GH_FORM}")
    return [
        f"no task that could be read names {', '.join(shown)}, for which the states file holds a state. "
        "A host answers with the new address of a repository that was renamed: to fix, write that "
        "address in the task, in place of the old one"
    ]


def _not_known(unknown: Iterable[PullRequest], states: States) -> list[str]:
    """Each address without a known state once: those to read, then the others, each with why its state
    is not known."""
    once: dict[tuple[bool, str], str] = {}
    for address, for_gh in sorted((each.address, each.for_gh) for each in unknown):
        # On another host two letter cases may be two pull requests.
        once.setdefault((for_gh, _key(address) if for_gh else address), address)
    to_read: list[str] = []
    others: list[str] = []
    for (for_gh, key), address in once.items():
        if not for_gh:
            others.append(f"- {code(address)}: only the form {_GH_FORM} is read")
        elif key in states:
            words = [each for each in sorted(states[key]) if _WORD_RE.fullmatch(each)]
            given = codes(words) if len(words) == len(states[key]) else "another text"
            one = codes(sorted(_KNOWN))
            others.append(f"- {code(address)}: given as {given}, not as one of {one}")
        else:
            to_read.append(f"- {code(address)}")
    lines: list[str] = []
    if to_read:
        lines += ["Addresses to read, for which no state was given:", "", *to_read, ""]
    if others:
        lines += ["Not compared:", "", *others, ""]
    return lines


def _difference(task: TeamTask, known: Mapping[str, str]) -> str:
    """Why `task` does not fit its pull requests, whose states `known` holds by address; empty when
    it does."""
    if task.status != "done" and set(known.values()) == {_MERGED}:
        return f"every pull request of it is merged: {codes(known)}"
    still_open = [address for address, state in known.items() if state == _OPEN]
    if still_open and task.status in _NONE_OPEN:
        return f"it has an open pull request: {codes(still_open)}"
    if task.status == "done" and _MERGED not in known.values():
        return f"none of its pull requests is merged: {codes(known)}"
    return ""


def render(files: Files, commit: str, states: States) -> str:
    """The tasks of `files`, which `commit` holds, against `states`: what differs, what was not
    checked, then the figures. Each task that names a pull request is named once, by its file."""
    differs: list[str] = []
    not_checked: list[str] = []
    agrees: list[str] = []
    unknown: list[PullRequest] = []
    merged = not_done = without = 0
    for name, task in files.tasks.items():
        if not task.pull_requests:
            without += task.status in _WORKED_ON
            continue
        read = {each: _state(each, states) for each in task.pull_requests}
        known = {each.address: state for each, state in read.items() if state}
        if len(known) < len(read):
            not_checked.append(name)
            unknown += [each for each, state in read.items() if not state]
            continue
        if set(known.values()) == {_MERGED}:
            merged += 1
            not_done += task.status != "done"
        if why := _difference(task, known):
            differs.append(f"- {code(name)} is {code(task.status)}, but {why}")
        else:
            agrees.append(name)
    tasks, are = ("1 task", "is") if merged == 1 else (f"{merged} tasks", "are")
    agreeing = f" ({codes(agrees)})" if agrees else ""
    lines = [
        "## Tasks and their pull requests",
        "",
        f"The tasks are those of commit {code(commit)}, the default branch of `origin` as last "
        "fetched.",
        "",
    ]
    if bad := len(files.unreadable):
        what = f"files in `{TASKS}/` that are not readable, so not compared: {bad} "
        what += f"({codes(files.unreadable)})."
        lines += [f"**This comparison is incomplete**: {what}", ""]
    lines += [f"### Differs: {len(differs)}", "", *differs, *([""] if differs else [])]
    lines += [f"### Not checked: {len(not_checked)}", ""]
    if not_checked:
        lines += [
            f"{codes(not_checked)}: the state of a pull request is not known, so none of these "
            "tasks is in the numbers below.",
            "",
            *_not_known(unknown, states),
        ]
    lines += [
        "### In numbers",
        "",
        f"- {not_done} of {tasks} whose pull requests are all merged {are} not marked done",
        "- tasks in progress, blocked or done without a linked pull request, which the first number "
        f"cannot see: {without}",
        f"- tasks that agree with their pull requests: {len(agrees)}{agreeing}",
        "",
    ]
    return "\n".join(lines)
