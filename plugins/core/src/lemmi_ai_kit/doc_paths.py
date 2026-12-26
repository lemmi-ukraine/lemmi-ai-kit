"""Whether the code that a team doc covers is another one today: the paths of one service, compared
between the commit in the doc's `As of` and the default branch.

`ask` takes all entries of one service, and as many git calls for many of them as for one. Nothing is
fetched and nothing is written. Three rules hold:

1. **What cannot be compared is never called unchanged.** The answer says why, and, where a command
   corrects it, which one and in which folder. git reports no difference for a path that never was, so
   the path is looked for at the commit first. git keeps only the text of a link, so a covered link is
   never unchanged. A link inside a covered folder is not seen: what it leads to may have changed.
2. **A change that is certain is told**, also beside a path of the same entry that nobody can check.
3. **The code is the default branch as the clone last fetched it**, whatever is in the working copy or on
   another branch. A commit that is not on that branch is not compared: nobody else may have it.
   A clone whose `origin` is not the Clone URL in the team map, as after a fork, or cannot be read, can
   lack a change that the team has: what it shows is told, and nothing there is unchanged.

A folder has changed when anything in it has, a right to run included, and a path that was moved or
deleted has changed. A path may be typed with its accents joined to the letters or apart: the form that
git has is found.
"""

from __future__ import annotations

import contextlib
import os
import unicodedata
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path, PurePosixPath

from lemmi_ai_kit import workspace
from lemmi_ai_kit.doc_header import COMMA_ADVICE, Covered
from lemmi_ai_kit.git_objects import (
    BranchState,
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
    branch_not_known,
    default_branch,
    last_fetch,
)
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_files import code, codes
from lemmi_ai_kit.team_project import (
    Layout,
    ServiceState,
    TeamProject,
    compared_remote,
)

_ORIGIN = "refs/remotes/origin/"
_FOLDER = "40000 "  # how git begins the entry of a folder
_LINK = "120000 "  # and that of a link


@dataclass(frozen=True)
class Answer:
    """What is known of one entry. It is unchanged when both are empty."""

    changed: tuple[str, ...] = ()  # the paths, an empty text for the whole service
    not_checked: str = ""  # why the entry, or a part of it, was not checked


@dataclass(frozen=True)
class Clone:
    """What the clone of one service answers. The texts are ready to print."""

    refused: str = ""  # why it answers nothing
    note: str = ""  # git's own words for that, which may hold a path of this machine
    branch: str = ""
    elsewhere: str = ""  # why its `origin` may be another repository than the team's
    fetched: date | None = None  # None when the day is not known
    days: Mapping[str, date] = field(default_factory=dict[str, date])  # by commit
    answers: Mapping[Covered, Answer] = field(default_factory=dict[Covered, Answer])


@dataclass(frozen=True)
class _Commits:
    """The commits that docs name, as one clone has them."""

    tip: str  # of the default branch
    ids: Mapping[str, str]  # by its first digits, each one that is on that branch
    days: Mapping[str, date]
    refused: Mapping[str, str]  # why each other one cannot be compared


def _run(command: str, folder: Path) -> str:
    return f"to fix, run {code(command)} in the folder {code(str(folder))}"


def _objects(folder: Path, names: Iterable[str]) -> dict[str, tuple[str, str]]:
    """The kind and the id of the commit or the folder that each of `names` stands for in git; none
    for a name that stands for something else, or for nothing that is held here."""
    asked = sorted(set(names))
    feed = b"".join(os.fsencode(name) + b"\n" for name in asked)
    form = "--batch-check=%(objecttype) %(objectname)"
    found: dict[str, tuple[str, str]] = {}
    answers = _git(folder, "cat-file", form, feed=feed).split(b"\n")[:-1]
    for name, answer in zip(asked, answers, strict=True):
        kind, _, object_id = answer.decode("ascii", "replace").partition(" ")
        if kind in ("commit", "tree"):
            found[name] = (kind, object_id)
    return found


def _commits(folder: Path, branch: str, typed: Sequence[str]) -> _Commits:
    """Looks for the commits whose ids begin with `typed`."""
    # A tag or a branch may have the name of such a beginning. This finds ids alone.
    fitting = (f"--disambiguate={digits}" for digits in typed)
    said = _git(folder, "rev-parse", "--is-shallow-repository", *fitting).split()
    shallow, held = said[0] == b"true", {each.decode("ascii") for each in said[1:]}
    objects = _objects(folder, (f"{_ORIGIN}{branch}", *held))
    if f"{_ORIGIN}{branch}" not in objects:
        raise _GitFailed(f"the clone does not hold the newest commit of {branch}")
    _, tip = objects.pop(f"{_ORIGIN}{branch}")
    commits = [name for name, (kind, _) in objects.items() if kind == "commit"]
    feed = "".join(f"{commit}\n" for commit in commits).encode()
    ahead = _git(folder, "rev-list", "--stdin", feed=f"^{tip}\n".encode() + feed)
    not_on_branch = set(ahead.decode("ascii").split()) & set(commits)
    if not_on_branch:
        # Git stops early by the time of the commits. After some that were made with a wrong clock it calls
        # an older one missing that is there, so the whole branch is asked.
        not_on_branch -= set(_git(folder, "rev-list", tip).decode("ascii").split())
    days: dict[str, date] = {}
    if commits:
        stamps = ("rev-list", "--no-walk", "--timestamp", "--stdin")
        for line in _git(folder, *stamps, feed=feed).splitlines():
            stamp, commit = line.decode("ascii").split()
            # A commit may carry any number as its time.
            with contextlib.suppress(OverflowError, OSError, ValueError):
                days[commit] = date.fromtimestamp(int(stamp))
    ids: dict[str, str] = {}
    refused: dict[str, str] = {}
    for digits in typed:
        found = [each for each in held if each.startswith(digits)]
        what = f"the commit {code(digits)} is not "
        if len(found) > 1:
            what = f"{code(digits)} fits {len(found)} objects of the clone; to fix, write more digits"
        elif found and found[0] not in commits:
            what = f"{code(digits)} is no commit; to fix, write one of the branch {code(branch)}"
        elif found and found[0] not in not_on_branch:
            ids[digits] = found[0]
            continue
        elif len(digits) > len(tip):
            what = f"{code(digits)} is longer than an id of this repository; to fix, write at most "
            what += f"{len(tip)} digits of a commit of the branch {code(branch)}"
        elif shallow:
            what += f"among those this shallow clone has of the default branch {code(branch)}; "
            what += _run("git fetch --unshallow origin", folder)
        elif found:
            what += f"on the default branch {code(branch)} as last fetched; to fix, write one that is"
        else:
            what += f"in the clone; {_run('git fetch origin', folder)}"
        refused[digits] = what
    by_digits = {
        digits: days[commit] for digits, commit in ids.items() if commit in days
    }
    return _Commits(tip, ids, by_digits, refused)


def _names_in(tree: bytes, id_length: int) -> dict[str, str]:
    """The mode and the id of each name in a folder, as git stores one: mode, blank, name, NUL, id."""
    names: dict[str, str] = {}
    at = 0
    while at < len(tree):
        end = tree.index(b"\0", at)
        mode, _, name = tree[at:end].partition(b" ")
        at = end + 1 + id_length
        names[os.fsdecode(name)] = f"{mode.decode('ascii')} {tree[end + 1 : at].hex()}"
    return names


def _forms(path: str) -> list[str]:
    """`path` as it is typed, and with its accents joined to the letters, and apart. All look the same."""
    others = (unicodedata.normalize(form, path) for form in ("NFC", "NFD"))
    return list(dict.fromkeys((path, *others)))


def _way_to(path: str) -> list[str]:
    """The folders on the way to `path`, the top one, whose name is empty, first."""
    parts = path.split("/")
    return ["/".join(parts[:count]) for count in range(len(parts))]


def _found(
    trees: Mapping[str, Mapping[str, str]], commit: str, path: str
) -> str | Mapping[str, str] | None:
    """What `commit` has at `path`, equal only for equal content; empty when nothing is there, None when
    a folder on the way is not held here, as in a partial clone."""
    if not path:
        return trees.get(f"{commit}:")
    entry = _FOLDER
    for above, name in zip(_way_to(path), path.split("/"), strict=True):
        if not entry.startswith(_FOLDER):
            return ""
        names = trees.get(f"{commit}:{above}")
        if names is None:
            return None
        entry = names.get(name, "")
    return entry


def _compare(
    folder: Path, inside: str, commits: _Commits, entries: Collection[Covered]
) -> dict[Covered, Answer]:
    """Compares each entry, whose commit is on the default branch, with the newest commit there. The
    service is the folder `inside` of the repository, or, when that is empty, the whole."""

    def full(path: str) -> str:
        return "/".join(part for part in (inside, path) if part)

    sides = {entry: (commits.ids[entry.commit], commits.tip) for entry in entries}
    ways = {
        f"{commit}:{above}"
        for entry, side in sides.items()
        for commit in side
        for path in entry.paths
        for form in _forms(full(path))
        for above in _way_to(form)
    }
    held = _objects(folder, ways)
    folders = {name: each for name, (kind, each) in held.items() if kind == "tree"}
    raw = _blobs(folder, sorted(set(folders.values())))
    read = {each: _names_in(tree, len(commits.tip) // 2) for each, tree in raw.items()}
    trees = {name: read[each] for name, each in folders.items()}
    answers: dict[Covered, Answer] = {}
    for entry, side in sides.items():
        changed: list[str] = []
        gone: list[str] = []
        why: list[str] = []
        partial: list[str] = []
        for path in entry.paths:
            pairs = [
                tuple(_found(trees, commit, form) for commit in side)
                for form in _forms(full(path))
            ]
            then, now = next((pair for pair in pairs if pair[0] != ""), ("", ""))
            if then == "":
                gone.append(path or ".")
            elif then is None or now is None:
                what = "the clone is a partial one and does not hold every folder to compare; "
                command = "git fetch --refetch --no-filter origin"
                partial = [what + _run(command, folder)]
            elif then != now:
                changed.append(path)
            elif isinstance(then, str) and then.startswith(_LINK):
                why.append(
                    f"{code(path or '.')} is a link; to fix, write the path it leads to, or take it out "
                    "when that is outside the service"
                )
        why += partial
        if gone:
            what = f"{codes(gone)} did not exist at the commit {code(entry.commit)}; to fix, write "
            what += f"a path that the service had then, and {COMMA_ADVICE}"
            if any(len(_forms(path)) > 1 for path in gone):
                what += "; the letters may be typed in another form than in git, so copy the name from there"
            why.append(what)
        answers[entry] = Answer(tuple(changed), "; ".join(why))
    return answers


def _look(folder: Path, inside: str, entries: Collection[Covered]) -> Clone:
    named = default_branch(folder)
    if named.state is BranchState.NO_ORIGIN:
        return Clone(
            "the clone has no remote origin, so there is no branch to compare with"
        )
    if named.state is BranchState.NOT_KNOWN:
        return Clone(code(branch_not_known(folder)))
    commits = _commits(folder, named.name, sorted({entry.commit for entry in entries}))
    answers = {
        entry: Answer(not_checked=commits.refused[entry.commit])
        for entry in entries
        if entry.commit in commits.refused
    }
    sound = [entry for entry in entries if entry not in answers]
    answers |= _compare(folder, inside, commits, sound)
    fetched = last_fetch(folder, named.name)
    return Clone(branch=named.name, fetched=fetched, days=commits.days, answers=answers)


def _elsewhere(folder: Path, clone: Clone, unread: CouldNotMeasure | None) -> Clone:
    """`clone`, whose `origin` is not the Clone URL in the team map, or is `unread`: a change it shows
    is one, and what looks unchanged there was not compared with the team's repository."""
    missing = "so a change that the team has may be missing here; to fix, "
    if unread is None:
        why = "is not the Clone URL in the team map"
        what = f"{why}, as after a fork, {missing}give the remote that address and run "
        what += f"{code('git fetch origin')} in the folder {code(str(folder))}, or correct the map"
    else:
        why = "could not be read"
        what = f"{why} ({unread.what}), {missing}correct {code(str(unread.path))}"
        what += "" if unread.line is None else f", line {unread.line}"
    what = f"the remote {code('origin')} of its clone {what}"
    answers = {
        entry: replace(
            answer, not_checked="; ".join(filter(None, (answer.not_checked, what)))
        )
        for entry, answer in clone.answers.items()
    }
    return replace(clone, elsewhere=f"its {code('origin')} {why}", answers=answers)


def ask(
    project: TeamProject,
    services: Mapping[str, str | None],
    service: str,
    entries: Collection[Covered],
) -> Clone:
    """What the clone of `service` answers to `entries`, each with a commit. `services` are the names in
    the team map that was read with the docs, which may be the one of another commit, each with its
    Clone URL."""
    if service not in services:
        what = "the team map does not have this service; to fix, write a name as "
        return Clone(f"{what}{code(workspace.MAP_FILE)} has it")
    folder = project.services_folder / service
    try:
        if project.layout is Layout.MONOREPO:
            return _look(project.path, PurePosixPath(service).as_posix(), entries)
        if not workspace.present(folder):
            # It can lie beside its place, in a folder of another name, which `status` finds.
            what = "there is no clone of the service under its name; "
            return Clone(f"{what}{code('team-project status')} says what to do")
        if not workspace.is_folder(folder):
            return Clone("what lies in the place of its clone is no folder")
        clone = _look(folder, "", entries)
        url = services[service]
        if clone.refused or url is None:
            return clone
        try:
            if compared_remote(folder, url) is ServiceState.PRESENT:
                return clone
        except CouldNotMeasure as problem:
            return _elsewhere(folder, clone, problem)
        return _elsewhere(folder, clone, None)
    except _GitFailed as failed:
        note = failed.line
    except CouldNotMeasure as problem:
        note = problem.what
    what = "its folder is not a git repository, or git could not read it; a note on the error output "
    return Clone(f"{what}has git's words", note=f"{code(service)}: {code(note)}")
