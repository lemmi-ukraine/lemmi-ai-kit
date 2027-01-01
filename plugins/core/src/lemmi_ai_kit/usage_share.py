"""The share: the last step of `usage append`, `usage lessons` and `usage sweep`, which copies the
records of a run's ledgers that its team repository lacks into one new team file there.

A team that opts in (`usage_team`) gets every member's records with no step of its own: the runs
that already write the ledger at a hand-off, a close, a lessons run and a sweep end by sharing,
and a run that missed is repaired by the next one, because nothing is remembered between runs.
The rules, each applied once per run:

- **Where.** Each folder whose ledger the run read finds its team repository
  (`usage_team.team_candidates`): `usage append` and `usage lessons` read the kit project of
  their `--project` (`workspace.kit_project`: for a service the team map lists that holds no
  `.ai/` of its own, the team project), `usage sweep` the kit project of every folder it reads,
  where that folder's records went. The sessions of a repository no team map lists are in its
  own ledger (`workspace.usage_project`), so that repository finds no team repository. Folders of one team repository share into one file there.
  A folder with no single candidate shares nothing and reads nothing. Two or more candidates,
  and a `share` that is not a boolean, each print the line `usage_team` words, once however
  many folders find it; two candidates of a folder other than the project (a sweep's) name the
  folder held back. A folder with neither prints nothing.
- **One clock reading.** The share reads the UTC clock once, in whole seconds as a ledger's `at`
  is written. That reading bounds the horizon, decides what the team's check would refuse, and
  is the time in the new file's name, so no line of the file has an `at` after its file's time.
- **The horizon.** The records whose `at` falls in the reading's UTC month or the month before
  (an `at`'s first seven characters), and the team files of those two month folders. A record
  outside it is never shared, and the team folder's other months are never read.
- **Held.** A record is held when a team file of the horizon holds an equal record (equal JSON
  values, whatever their bytes), and a lesson record when one holds any record of its key. A
  session record is not held by its identity alone. A team file that cannot be read holds
  nothing, so its records may be written again; the line counts it. A record the new file keeps
  holds a later equal record, or lesson of its key, of the same run.
- **Left out.** A record the team's check would refuse is not written and is counted on the
  line: an `at` after the reading or naming no real time, or a session `date` after the day of
  its `at` or naming no calendar day (`usage_team.date_problems`).
- **No link.** Before git is asked, the team folder must be one the reader can list
  (`usage_team.team_folder_problem`: neither it nor its `.ai` a link, a folder, listable), and
  this month's folder no link: else nothing is written, and the line names why, so nothing is
  ever written through a link, inside the repository or out of it.
- **Tracked.** Before anything is written, `git check-ignore -q` on the new file's path (its
  first drawn name; a name drawn again differs only in its random suffix), run in the team
  repository with the ledger's own time limit, must exit 1. Exit 0, any other answer, a time-out
  or no `git` writes nothing. Git's own words are never printed: they can hold the repository's
  absolute path.
- **Whole or not at all.** The kept lines, each a copy of its ledger line's bytes and an LF, in
  ledger order, are written under the temporary name in the month folder, flushed and synced,
  then hard-linked to the file's name, a call that fails when the name exists (a rename would
  replace it silently), and the temporary name is removed. A taken name draws another random
  suffix, at most `NAME_DRAWS` names in all; any failure removes the temporary file. No team file
  is ever replaced, changed or deleted. A temporary file of the share's pattern older than
  `LEFTOVER_SECONDS`, which only a crash leaves, is removed from the horizon's two month folders.
- **Contained.** Every failure a run can meet (a folder claimed twice, a ledger or team file that
  cannot be read, a link in the team folder's path, an ignored team folder, a folder or file that
  cannot be made, written or linked) is a printed line, never an exception: the run's own lines,
  exit code and ledger are what they are without the share. The share opens a ledger only when
  it is a regular file (`usage_ledger.read_ledger_lines`), so a FIFO in its place cannot hold
  the share; the run's own reads of its ledger (`usage_ledger.read_ledger`) make no such check.
  The share never writes the ledger and takes no lock.
- **The lines.** One `usage share: ` line per team repository, after the run's own lines,
  naming it by its path relative to the run's project (`.`, `..`, `../specs`, `other-team`).
  No line holds an absolute path or a record's text.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import stat
import subprocess
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path

from lemmi_ai_kit.checks import another_git_dir, git_environment, unused_git_dir
from lemmi_ai_kit.programs import find_program
from lemmi_ai_kit.usage_ledger import (
    GIT_TIMEOUT_SECONDS,
    LEDGER_RELATIVE_PATH,
    LESSON_TYPE,
    LedgerLine,
    read_ledger_lines,
)
from lemmi_ai_kit.usage_team import (
    TEAM_FOLDER_RELATIVE_PATH,
    Candidate,
    Mistyped,
    TeamCandidates,
    date_problems,
    is_temporary_name,
    new_suffix,
    read_team_folder,
    record_month,
    team_candidates,
    team_file_name,
    team_folder,
    team_folder_problem,
    temporary_name,
)
from lemmi_ai_kit.workspace import same_path

PREFIX = "usage share: "
# The `<event>` of the team file a lessons run and a sweep write; `usage append` passes its own.
LESSONS_EVENT = "lessons"
SWEEP_EVENT = "sweep"
# The names the writer may try: the first draw, then at most 3 more when a name is taken.
NAME_DRAWS = 4
# A temporary file this old was left by a crash: no running share keeps one this long.
LEFTOVER_SECONDS = 3600
_TRACK = f"{TEAM_FOLDER_RELATIVE_PATH}/"


# --- the clock and the horizon ------------------------------------------------------------------


def share_clock() -> datetime.datetime:
    """The share's one reading of the UTC clock, in whole seconds."""
    return datetime.datetime.now(datetime.UTC).replace(microsecond=0)


def horizon(now: datetime.datetime) -> tuple[str, str]:
    """The month folders (`YYYY-MM`) of the horizon of `now`: its UTC month, then the one before."""
    before = now.replace(day=1) - datetime.timedelta(days=1)
    return f"{now.year:04d}-{now.month:02d}", f"{before.year:04d}-{before.month:02d}"


def fresh_draws() -> Iterator[str]:
    """New random suffixes for a team file's name, as many as the writer asks for."""
    while True:
        yield new_suffix()


# --- what a share keeps -------------------------------------------------------------------------


def _value_key(record: Mapping[str, object]) -> str:
    """A text two records share exactly when `usage_team.records_equal` takes them for equal:
    their JSON with sorted keys and no spaces, so key order, spaces and escapes do not count, and
    `true` is never `1`. The two could part only over a float equal to an integer, and the
    ledger's gate, the only way into a ledger or a team file read here, lets no float through."""
    return json.dumps(record, sort_keys=True, separators=(",", ":"))


def _lesson_key(record: Mapping[str, object]) -> str | None:
    key = record.get("key")
    return key if record.get("type") == LESSON_TYPE and isinstance(key, str) else None


@dataclass
class _Held:
    """What is held: each record by value, and the key of each lesson record."""

    values: set[str] = field(default_factory=set[str])
    lesson_keys: set[str] = field(default_factory=set[str])

    def add(self, record: Mapping[str, object]) -> None:
        self.values.add(_value_key(record))
        key = _lesson_key(record)
        if key is not None:
            self.lesson_keys.add(key)

    def holds(self, record: Mapping[str, object]) -> bool:
        key = _lesson_key(record)
        if key is not None:
            return key in self.lesson_keys
        return _value_key(record) in self.values


@dataclass(frozen=True)
class Selection:
    """What a share writes of its ledgers' lines, in their order, and how many records of the
    horizon it left out because the team's check would refuse them."""

    kept: tuple[LedgerLine, ...]
    left_out: int


def select_lines(
    lines: Iterable[LedgerLine],
    team: Iterable[Mapping[str, object]],
    now: datetime.datetime,
) -> Selection:
    """The lines of `lines` to share at `now`, given the records `team` of the horizon's team
    files: each record of the horizon that no team record holds, and that no line kept before it
    holds, unless the team's check would refuse it, which is counted instead. A record outside
    the horizon is neither kept nor counted."""
    months = horizon(now)
    held = _Held()
    for record in team:
        held.add(record)
    kept: list[LedgerLine] = []
    left_out = 0
    for line in lines:
        if record_month(line.record) not in months or held.holds(line.record):
            continue
        if date_problems(line.record, now):
            left_out += 1
            continue
        held.add(line.record)
        kept.append(line)
    return Selection(tuple(kept), left_out)


# --- git and the file ---------------------------------------------------------------------------


def _why(error: OSError) -> str:
    """An OS error's own words, never its file name: that can be an absolute path."""
    return error.strerror or type(error).__name__


def tracked_problem(repository: Path, relative: str) -> str | None:
    """None when git would track the team file `relative` (its path under the team folder) in
    `repository`: `git check-ignore -q` exits 1. Otherwise why the share may not write it, which
    names the team folder to track and never quotes git, whose words can hold an absolute path. No file
    monitor starts: the repository can name any program as one."""
    path = f"{TEAM_FOLDER_RELATIVE_PATH}/{relative}"
    try:
        done = subprocess.run(
            [
                find_program("git"),
                "-c",
                "core.fsmonitor=",
                "check-ignore",
                "-q",
                "--",
                path,
            ],
            cwd=repository,
            env=git_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        return f"git was not found, so it cannot say that it tracks {_TRACK} there"
    except subprocess.TimeoutExpired:
        return (
            f"git gave no answer within {GIT_TIMEOUT_SECONDS:g} s on whether it tracks "
            f"{_TRACK} there"
        )
    except OSError as error:
        return (
            f"git could not be run ({_why(error)}) to say that it tracks {_TRACK} there"
        )
    if done.returncode == 1:
        return None
    if done.returncode == 0:
        return f"git ignores the new file; let it track {_TRACK} there"
    return (
        f"git could not say whether it tracks {_TRACK} there (it exited {done.returncode})"
        + unused_git_dir()
    )


def folder_problem(repository: Path, month: str) -> str | None:
    """None when the share may write into `repository`'s month folder `month` (`YYYY-MM`) as far
    as its path goes. Otherwise why not, in plain words and no path: the team folder cannot be
    read (`usage_team.team_folder_problem`: it or the `.ai` folder that holds it is a link,
    something other than a folder is in its place, or it cannot be listed), or the month folder
    is a link. A link is never written through, whatever git would answer for the path."""
    problem = team_folder_problem(repository)
    if problem:
        return f"the team folder {_TRACK} cannot be used: {problem}"
    try:
        mode = os.lstat(team_folder(repository) / month).st_mode
    except OSError:
        return None  # not there yet, or not to be stat'ed: making it gives the reason
    if stat.S_ISLNK(mode):
        return (
            f"the month folder {TEAM_FOLDER_RELATIVE_PATH}/{month} cannot be used: "
            "it is a link, which is never followed"
        )
    return None


@dataclass(frozen=True)
class WriteOutcome:
    """What the writer did: the file's path under the team folder (`<YYYY-MM>/<name>`), or an
    empty `relative` and the reason nothing was written."""

    relative: str = ""
    reason: str = ""


def _remove(path: Path) -> None:
    """Remove the share's own temporary file; one that cannot be removed is left for a later
    share, which removes it once it is old."""
    with contextlib.suppress(OSError):
        path.unlink()


def write_team_file(
    repository: Path,
    at: datetime.datetime,
    event: str,
    lines: Sequence[bytes],
    draws: Iterable[str],
) -> WriteOutcome:
    """Write `lines`, each followed by an LF, as one new team file of `repository`, named for
    `at`, `event` and a suffix taken from `draws`, whole or not at all.

    The file is written under the temporary name of the first draw's name, flushed and synced,
    then linked to its name by `os.link`, which fails when the name exists, and the temporary
    name is removed. A taken name takes the next draw, at most `NAME_DRAWS` names in all: when
    every one is taken, nothing is written. Any failure removes the temporary file, and no file
    that is there is ever replaced or changed. `draws` must hold `NAME_DRAWS` suffixes or more."""
    suffixes = iter(draws)
    relative = team_file_name(at, event, next(suffixes))
    root = team_folder(repository)
    month = relative.split("/")[0]
    try:
        root.joinpath(month).mkdir(parents=True, exist_ok=True)
    except OSError as error:
        return WriteOutcome(
            reason=f"the folder {TEAM_FOLDER_RELATIVE_PATH}/{month} could not be made "
            f"({_why(error)})"
        )
    temporary = root.joinpath(*temporary_name(relative).split("/"))
    try:
        handle = temporary.open("xb")
    except OSError as error:
        return WriteOutcome(reason=f"the file could not be written ({_why(error)})")
    try:
        with handle:
            handle.write(b"".join(line + b"\n" for line in lines))
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as error:
        _remove(temporary)
        return WriteOutcome(reason=f"the file could not be written ({_why(error)})")
    for draw in range(NAME_DRAWS):
        if draw:
            relative = team_file_name(at, event, next(suffixes))
        try:
            os.link(temporary, root.joinpath(*relative.split("/")))
        except FileExistsError:
            continue
        except OSError as error:
            _remove(temporary)
            return WriteOutcome(
                reason=f"the file could not be linked to its name ({_why(error)})"
            )
        _remove(temporary)
        return WriteOutcome(relative=relative)
    _remove(temporary)
    return WriteOutcome(
        reason=f"the {NAME_DRAWS} names drawn for the file were all taken"
    )


def _real_folder(path: Path) -> bool:
    """Whether `path` is a folder and no link: a link is never followed."""
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False


def _old_temporary(entry: os.DirEntry[str], month: str, limit: float) -> bool:
    """Whether `entry` of the month folder `month` is a regular file of the share's temporary
    pattern last modified before `limit` (seconds since 1970)."""
    if not is_temporary_name(f"{month}/{entry.name}"):
        return False
    try:
        info = entry.stat(follow_symlinks=False)
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_mtime < limit


def remove_leftovers(
    repository: Path, months: Collection[str], now: datetime.datetime
) -> None:
    """Remove from the month folders `months` of `repository`'s team folder each temporary file
    of the share's pattern modified more than `LEFTOVER_SECONDS` before `now`: a crash's
    leftover. Nothing else is touched, a link is neither followed nor removed, and what cannot
    be listed or removed is left as it is."""
    root = team_folder(repository)
    if not (_real_folder(root.parent) and _real_folder(root)):
        return
    limit = now.timestamp() - LEFTOVER_SECONDS
    for month in months:
        folder = root / month
        if not _real_folder(folder):
            continue
        try:
            with os.scandir(folder) as entries:
                old = [
                    entry.path
                    for entry in entries
                    if _old_temporary(entry, month, limit)
                ]
        except OSError:
            continue
        for path in old:
            _remove(Path(path))


# --- one share ----------------------------------------------------------------------------------


def _label(folder: Path, project: Path) -> str:
    """`folder` relative to `project`, POSIX style: `.`, `..`, `../specs`, `other-team`; its name
    alone when no relative path leads there (another Windows drive)."""
    try:
        return Path(os.path.relpath(folder, project)).as_posix()
    except ValueError:
        return folder.name


def _relabelled(found: TeamCandidates, folder: Path, project: Path) -> TeamCandidates:
    """`found`, whose labels are relative to `folder`, with each label relative to `project`."""
    candidates = tuple(
        Candidate(candidate.path, _label(candidate.path, project))
        for candidate in found.candidates
    )
    mistyped = tuple(
        Mistyped(
            _label(Path(os.path.normpath(folder / item.label)), project), item.reason
        )
        for item in found.mistyped
    )
    return TeamCandidates(candidates, mistyped)


@dataclass
class _Target:
    """A team repository a run shares to, its label, and the folders whose ledgers go there."""

    repository: Path
    label: str
    folders: list[Path]


def _extras(left_out: int, unread: int) -> str:
    """The figures a line adds when they are not zero."""
    extras = ""
    if left_out:
        extras += f"; records left out that the team's check would refuse: {left_out}"
    if unread:
        extras += f"; team files that could not be read: {unread}"
    return extras


def _ledger_name(folder: Path, project: Path) -> str:
    label = _label(folder, project)
    return LEDGER_RELATIVE_PATH if label == "." else f"{label}/{LEDGER_RELATIVE_PATH}"


def _shared(
    target: _Target,
    project: Path,
    event: str,
    now: datetime.datetime,
    draws: Iterator[str],
) -> str:
    """What sharing the ledgers of `target`'s folders into its team repository did, as the end
    of its line: written, nothing new, or not shared with the reason."""
    lines: list[LedgerLine] = []
    for folder in target.folders:
        try:
            lines += read_ledger_lines(folder).lines
        except OSError as error:
            name = _ledger_name(folder, project)
            return f"not shared: the ledger {name} could not be read ({_why(error)})"
    team = read_team_folder(target.repository, horizon(now))
    chosen = select_lines(lines, (record.record for record in team.records), now)
    extras = _extras(chosen.left_out, team.unread)
    if not chosen.kept:
        return f"nothing new{extras}"
    waiting = f"; {len(chosen.kept)} record(s) wait for the next run"
    first = next(draws)
    relative = team_file_name(now, event, first)
    blocked = folder_problem(target.repository, relative.split("/")[0])
    if blocked is not None:
        # The folder it names is one of the entries the read counted as unread: the team folder,
        # then the only one, or this month's folder, a link, while last month's is still read.
        # The rest are counted; never below 0, should the folder change between the two looks.
        unread = max(team.unread - 1, 0)
        return f"not shared: {blocked}{waiting}{_extras(chosen.left_out, unread)}"
    waiting += extras
    problem = tracked_problem(target.repository, relative)
    if problem is not None:
        return f"not shared: {problem}{waiting}"
    outcome = write_team_file(
        target.repository,
        now,
        event,
        [line.data for line in chosen.kept],
        chain((first,), draws),
    )
    if not outcome.relative:
        return f"not shared: {outcome.reason}{waiting}"
    # A `.git` entry that git skips lets the repository around the team folder answer.
    unused = unused_git_dir() if another_git_dir(target.repository) else ""
    return (
        f"wrote {len(chosen.kept)} record(s) to {TEAM_FOLDER_RELATIVE_PATH}/"
        f"{outcome.relative}, to be committed there{extras}{unused}"
    )


def share(
    project: Path,
    folders: Sequence[Path],
    event: str,
    now: datetime.datetime,
    draws: Iterable[str],
) -> list[str]:
    """The share of a run whose `--project` is `project`, an absolute folder, and whose ledgers
    are those of `folders`, written by a run of kind `event` at `now` with suffixes from `draws`:
    the lines to print after the run's own. The lines `usage_team` words for a mistyped or a
    doubled opt-in come first, each once (a doubled opt-in of a folder other than `project`
    names that folder), then one line per team repository, in the order the folders find them.
    No folder that opts in or mistypes its opt-in: no line, and no ledger or team file read."""
    notes: list[str] = []
    targets: list[_Target] = []
    for folder in folders:
        found = _relabelled(team_candidates(folder), folder, project)
        label = _label(folder, project)
        notes += found.lines("" if label == "." else label)
        repository = found.team_repository
        if repository is None:
            continue
        target = next(
            (each for each in targets if same_path(each.repository, repository.path)),
            None,
        )
        if target is None:
            targets.append(_Target(repository.path, repository.label, [folder]))
        else:
            target.folders.append(folder)
    lines = [f"{PREFIX}{note}" for note in dict.fromkeys(notes)]
    suffixes = iter(draws)
    for target in targets:
        lines.append(
            f"{PREFIX}{target.label}: {_shared(target, project, event, now, suffixes)}"
        )
        remove_leftovers(target.repository, horizon(now), now)
    return lines


def share_lines(project: Path, folders: Sequence[Path], event: str) -> list[str]:
    """`share` at the run's end: one reading of the clock, and new random suffixes."""
    return share(project, folders, event, share_clock(), fresh_draws())
