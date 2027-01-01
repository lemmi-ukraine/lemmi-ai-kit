"""`usage check`: the gate a team's CI runs on every change to the team's shared usage records.

A team that opts in keeps its members' kit-usage records as team files under `.ai/team-usage/`
in its team repository (`usage_team`), each written whole by one run's share and never edited
after it (`usage_share`). The check makes a change that breaks this visible: it reads git alone,
writes nothing, and is the one `usage` command whose exit code is its verdict. Its rules, each
run over every changed path before the verdict is given:

- **The change.** `--project` is the absolute top folder of the team repository, and `--base` a
  commit it holds: a pull request's base branch, or the commit before a push. The change is every
  path under `.ai/team-usage/`, and the path `.ai/team-usage` itself, that differs between the
  merge base of `--base` and HEAD, and HEAD, read with renames off; a file's content is read from
  git's objects at HEAD, never from the working tree. The path itself is named because a link
  committed in the folder's place is no path under the folder. So is every path at or under a
  spelling of the folder that differs from `.ai/team-usage` only in letter case
  (`.ai/Team-Usage/...`, `.AI/team-usage/...`): git keeps it apart, but a file system that
  ignores case, as macOS's and Windows' do by default, gives members' clones one folder for both.
- **Rule 1, only additions.** Each changed path is an added file of the mode the share writes: a
  regular file that is not executable. A change of content or of mode, a deletion, a rename (seen
  as a deletion and an addition), a type change (to a link or a submodule), an addition of any
  other kind, and any change at `.ai/team-usage` itself are findings. So is each changed path of
  another letter case, whatever its kind of change, and nothing in it is read as a team file.
- **Rule 2, only team files of records.** Each added file has a team file's name, in the month
  folder its time names (`usage_team.parse_team_file_name`); a file of any other name is one
  finding, and its lines are not read. It is not empty, holds no byte-order mark, and every line
  ends with LF and is a record the ledger's gate accepts (`usage_team.team_file_lines`).
- **Rule 3, dates and identity.** Each record's dates are judged against its file's time
  (`usage_team.date_problems`): an `at` that names no real time or is after the file's time, and
  a session `date` that names no calendar day or is after the UTC day of its `at`. The file's
  time is not after the committer time of the commit that added it, and that time is not after
  this run's clock, each with `TOLERANCE_SECONDS` for clock drift. The commit that added a file
  is the first, in the range's topological order, whose change against one of its parents adds
  the file's path: the member's own commit, not a merge that brought it in. No session record of
  an added file shares its identity (`usage_team.record_identity`) with a record that is not
  equal to it anywhere in the team folder at HEAD, read from the month of the earliest added
  `at` on. A conflict among files the merge base already held is a note, never a finding: it
  predates the change.
- **Git.** Every call takes an argument list, never a shell string, and `GIT_TIMEOUT_SECONDS`;
  the objects of many files are read by one batch call. Git missing, failing or past its time
  limit, a `--base` the repository does not hold, no merge base, and an object that cannot be
  read are could not measure, never a pass. The variables that point git at another repository,
  object store, namespace or reading of a path are left out of git's environment.
- **The lines.** One `usage check: ` line per finding: the rule, the path, the line number where
  there is one, and what broke (a field name, a kind of change, a length). Then a note per
  conflict the merge base held, and one summary line: the regular files added under
  `.ai/team-usage/`, the records read in them, the findings. Could not measure is one line saying
  why. No line holds a record's text, a path outside the team folder, or git's own words, which
  can quote the repository's absolute path.
- **The exit.** 0 with no finding, also when the change touches no team path; 1 with a finding,
  once every rule has run over every changed path; 2 when it could not measure.
"""

from __future__ import annotations

import datetime
import os
import re
import stat
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from pathlib import Path

from lemmi_ai_kit.programs import find_program
from lemmi_ai_kit.usage_ledger import SESSION_TYPE, LedgerRecord
from lemmi_ai_kit.usage_team import (
    TEAM_FOLDER_RELATIVE_PATH,
    DateProblem,
    LineKind,
    TeamFileLines,
    TeamFileName,
    date_problems,
    is_temporary_name,
    parse_team_file_name,
    read_team_file,
    record_identity,
    record_month,
    records_equal,
    team_file_lines,
)

PREFIX = "usage check: "
EXIT_PASSED = 0
EXIT_FINDINGS = 1
EXIT_NOT_MEASURED = 2
# Each git call that gives no answer within this time could not measure. The largest call, the
# batch read of a team folder's last months, takes well under a second at a five-person team's
# yearly volume.
GIT_TIMEOUT_SECONDS = 10.0
# The tolerance for clock drift on the two clock comparisons: a file's time against its commit's,
# and that commit's against this run's clock. A starting value, uncalibrated. A record's `at`
# against its file's time has none: the share reads one clock for both.
TOLERANCE_SECONDS = 3600

_FOLDER = TEAM_FOLDER_RELATIVE_PATH
_INSIDE = f"{_FOLDER}/"
_TOP = _FOLDER.split("/", 1)[0]
# The change list's pathspecs: the team folder's top folder in each ASCII letter case, each matched
# by its exact letters (git's pathspecs ignore core.ignorecase), so a case variant of the team
# folder is listed too. A name that differs in any other case, such as one holding a letter that
# folds to an ASCII one, is listed under one of these and found by `_spelling`.
_TOP_SPELLINGS = tuple(
    sorted(
        "".join(letters) for letters in product(*({c.lower(), c.upper()} for c in _TOP))
    )
)
# Git's modes for a tree entry: the share writes a regular file that is not executable.
_REGULAR = "100644"
_EXECUTABLE = "100755"
_LINK = "120000"
_GITLINK = "160000"
_FILE_MODES = frozenset((_REGULAR, _EXECUTABLE))
_KINDS = {
    _REGULAR: "a file",
    _EXECUTABLE: "an executable file",
    _LINK: "a link",
    _GITLINK: "a submodule",
}
_CHANGE_WORDS = {"A": "added", "D": "deleted", "M": "modified", "T": "changed in kind"}
# Variables that point git at another repository, another object store, a namespace of refs or
# another reading of a path: the check reads the repository at `--project` as it is.
_REDIRECTING = frozenset(
    (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_NAMESPACE",
        "GIT_GLOB_PATHSPECS",
        "GIT_NOGLOB_PATHSPECS",
        "GIT_ICASE_PATHSPECS",
        "GIT_LITERAL_PATHSPECS",
    )
)
# The one failure of git whose cause the check names, by git's own English words: a repository
# owned by another user, which git refuses until it is named a safe directory.
_DUBIOUS = b"dubious ownership"
_RAW_RE = re.compile(r":([0-7]{6}) ([0-7]{6}) ([0-9a-f]+) ([0-9a-f]+) ([A-Z])[0-9]*")
_COMMIT_RE = re.compile(rb"([0-9a-f]{40,64}) ([0-9]+)")
_UNREADABLE_ANSWER = "git gave an answer the check cannot read"
_DATE_WORDS = {
    DateProblem.AT_NOT_A_TIME: "its 'at' names no real time",
    DateProblem.AT_AFTER_LIMIT: "its 'at' is after its file's time",
    DateProblem.DATE_NOT_A_DAY: "its 'date' names no calendar day",
    DateProblem.DATE_AFTER_AT: "its 'date' is after the UTC day of its 'at'",
}


@dataclass(frozen=True)
class CheckOutcome:
    """What one check prints, in order, and its exit code: `EXIT_PASSED`, `EXIT_FINDINGS` or
    `EXIT_NOT_MEASURED`."""

    lines: tuple[str, ...]
    exit_code: int


class _NotMeasured(Exception):
    """Why the check could not measure, in words that hold no path."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# --- git ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Answer:
    """One git call's exit code, its standard output, and whether git refused the repository as
    owned by another user. Git's other words are never kept."""

    code: int
    out: bytes
    dubious: bool


def _environment() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if key not in _REDIRECTING}


def _call(
    repository: Path,
    command: str,
    *args: str,
    config: Sequence[str] = (),
    feed: bytes | None = None,
) -> _Answer:
    """`git <command> <args>` run in `repository`, with `config` given as `-c` settings and
    `feed` on its standard input. Could not measure when git is missing, cannot be run or gives
    no answer within `GIT_TIMEOUT_SECONDS`. No file monitor starts, whatever the command: the
    repository can name any program as one."""
    settings: list[str] = []
    for setting in config:
        settings += ["-c", setting]
    try:
        argv = [
            find_program("git"),
            "--no-replace-objects",
            "-c",
            "core.fsmonitor=",
            *settings,
            command,
            *args,
        ]
        if feed is None:
            done = subprocess.run(
                argv,
                cwd=repository,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                env=_environment(),
                timeout=GIT_TIMEOUT_SECONDS,
                check=False,
            )
        else:
            done = subprocess.run(
                argv,
                cwd=repository,
                input=feed,
                capture_output=True,
                env=_environment(),
                timeout=GIT_TIMEOUT_SECONDS,
                check=False,
            )
    except FileNotFoundError:
        raise _NotMeasured("git was not found") from None
    except subprocess.TimeoutExpired:
        raise _NotMeasured(
            f"git {command} gave no answer within {GIT_TIMEOUT_SECONDS:g} s"
        ) from None
    except OSError as error:
        raise _NotMeasured(
            f"git could not be run ({error.strerror or type(error).__name__})"
        ) from None
    return _Answer(done.returncode, done.stdout, _DUBIOUS in done.stderr)


def _failed(command: str, answer: _Answer) -> _NotMeasured:
    if answer.dubious:
        return _NotMeasured(
            "git refuses the repository as owned by another user (dubious ownership); "
            "name it a safe.directory in git's config"
        )
    return _NotMeasured(f"git {command} failed (it exited {answer.code})")


def _output(
    repository: Path,
    command: str,
    *args: str,
    config: Sequence[str] = (),
    feed: bytes | None = None,
) -> bytes:
    """`_call`'s output; could not measure when git exits other than 0."""
    answer = _call(repository, command, *args, config=config, feed=feed)
    if answer.code != 0:
        raise _failed(command, answer)
    return answer.out


def _decoded(raw: bytes) -> str:
    """A path git printed, as text that encodes back to the same bytes."""
    return raw.decode("utf-8", "surrogateescape")


def _shown(path: str) -> str:
    """A path as a printed line shows it: on one line, each character that does not print
    escaped, and bytes that are no UTF-8 as their escapes."""
    text = path.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")
    return "".join(
        char if char.isprintable() else char.encode("unicode_escape").decode("ascii")
        for char in text
    )


# --- the repository, the commits and the change -------------------------------------------------


def _repository(project: str) -> Path:
    """`--project` when it is the absolute top folder of a git repository."""
    if not Path(project).is_absolute():
        raise _NotMeasured("--project must be an absolute path")
    folder = Path(project)
    try:
        # Read with stat, not `Path.is_dir`: for a path below a folder the user may not search,
        # `is_dir` raises an error that quotes the path up to Python 3.13 and answers False from
        # 3.14 on; stat raises on every version, so the answer is one.
        is_folder = stat.S_ISDIR(folder.stat().st_mode)
    except (FileNotFoundError, NotADirectoryError):
        is_folder = False
    except OSError:
        raise _NotMeasured("--project cannot be read") from None
    if not is_folder:
        raise _NotMeasured("--project is not a folder")
    answer = _call(folder, "rev-parse", "--show-toplevel")
    if answer.dubious:
        raise _failed("rev-parse", answer)
    top = os.fsdecode(answer.out.removesuffix(b"\n"))
    try:
        same = answer.code == 0 and os.path.samefile(top, folder)
    except OSError:
        same = False
    if not same:
        raise _NotMeasured("--project is not the top folder of a git repository")
    return folder


def _commit(repository: Path, name: str, unknown: str) -> str:
    """The commit `name` names, or could not measure with `unknown` when it names none."""
    answer = _call(repository, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
    if answer.code == 1:
        raise _NotMeasured(unknown)
    if answer.code != 0:
        raise _failed("rev-parse", answer)
    return answer.out.decode("ascii", "replace").strip()


def _base(repository: Path, base: str) -> str:
    unknown = "--base names no commit the repository holds"
    # A name that begins with '-' would be read as an option; no ref name begins with one.
    if not base or base.startswith("-"):
        raise _NotMeasured(unknown)
    return _commit(repository, base, unknown)


def _merge_base(repository: Path, base: str, head: str) -> str:
    answer = _call(repository, "merge-base", base, head)
    if answer.code == 1:
        raise _NotMeasured("--base and HEAD have no merge base")
    if answer.code != 0:
        raise _failed("merge-base", answer)
    return answer.out.decode("ascii", "replace").strip()


@dataclass(frozen=True)
class _Change:
    """One changed path: git's kind of change (`A`, `D`, `M` or `T`), the modes and objects before
    and after, and the path from the repository's top."""

    status: str
    old_mode: str
    new_mode: str
    old_object: str
    new_object: str
    path: str


def _changes(repository: Path, merge_base: str, head: str) -> list[_Change]:
    """Every path at or under the team folder's top folder, in any of its ASCII spellings, that
    differs between `merge_base` and `head`, renames off, submodules never ignored. `_spelling`
    tells the team folder's paths, and its case variants', from the paths beside them."""
    out = _output(
        repository,
        "diff",
        "--raw",
        "-z",
        "--no-abbrev",
        "--no-renames",
        "--no-color",
        "--no-ext-diff",
        "--ignore-submodules=none",
        merge_base,
        head,
        "--",
        *_TOP_SPELLINGS,
    )
    tokens = out.split(b"\0")
    if tokens[-1] != b"":
        raise _NotMeasured(_UNREADABLE_ANSWER)
    tokens.pop()
    if len(tokens) % 2:
        raise _NotMeasured(_UNREADABLE_ANSWER)
    changes: list[_Change] = []
    for header, path in zip(tokens[::2], tokens[1::2], strict=True):
        match = _RAW_RE.fullmatch(header.decode("ascii", "replace"))
        if match is None or match[5] not in "ADMT":
            raise _NotMeasured(_UNREADABLE_ANSWER)
        old_mode, new_mode, old_object, new_object, status = match.groups()
        changes.append(
            _Change(status, old_mode, new_mode, old_object, new_object, _decoded(path))
        )
    return changes


def _adding_times(repository: Path, merge_base: str, head: str) -> dict[str, int]:
    """For each path the range `merge_base..head` adds under the team folder, the committer time
    of the first commit, in topological order from the oldest, whose change against one of its
    parents adds it. A merge is compared with each parent, so a path a merge alone brings in
    still has its commit. The pathspec is the folder's own spelling, which git matches by its
    exact letters: a path of another letter case is never dated, only found by rule 1."""
    out = _output(
        repository,
        "log",
        "-m",
        "--topo-order",
        "--reverse",
        "--diff-filter=A",
        "--no-renames",
        "--no-color",
        "--no-show-signature",
        "--name-only",
        "-z",
        "--format=%H %ct",
        f"{merge_base}..{head}",
        "--",
        _FOLDER,
        config=("log.follow=false", "log.diffMerges=separate"),
    )
    times: dict[str, int] = {}
    current: int | None = None
    for token in out.split(b"\0"):
        token = token.removeprefix(b"\n")
        if not token:
            continue
        commit = _COMMIT_RE.fullmatch(token)
        if commit is not None:
            current = int(commit[2])
        elif current is None or not token.startswith(_FOLDER.encode("ascii")):
            raise _NotMeasured(_UNREADABLE_ANSWER)
        else:
            times.setdefault(_decoded(token), current)
    return times


def _blobs(repository: Path, objects: Iterable[str]) -> dict[str, bytes]:
    """The bytes of each object of `objects`, read by one batch call; could not measure when one
    is missing or is no file's content."""
    wanted = list(dict.fromkeys(objects))
    if not wanted:
        return {}
    out = _output(
        repository,
        "cat-file",
        "--batch",
        feed="".join(f"{name}\n" for name in wanted).encode("ascii"),
    )
    found: dict[str, bytes] = {}
    at = 0
    for name in wanted:
        end = out.find(b"\n", at)
        header = out[at:end].split(b" ") if end >= 0 else []
        if len(header) != 3 or header[0] != name.encode("ascii"):
            raise _NotMeasured("an object of the change could not be read")
        if header[1] != b"blob" or not header[2].isdigit():
            raise _NotMeasured("an object of the change could not be read")
        start = end + 1
        stop = start + int(header[2])
        if out[stop : stop + 1] != b"\n":
            raise _NotMeasured(_UNREADABLE_ANSWER)
        found[name] = out[start:stop]
        at = stop + 1
    return found


@dataclass(frozen=True)
class _Entry:
    """A file of the team folder at HEAD: its path from the repository's top and its object."""

    path: str
    obj: str


def _team_files_at(repository: Path, head: str, first_month: str) -> list[_Entry]:
    """The files at `head` that the table reads as team files (a regular file with a team file's
    name in its month folder), in the month folders from `first_month` on. Only the folder's own
    spelling, which git matches by its exact letters: a folder of another letter case is never
    read as a team file."""
    out = _output(repository, "ls-tree", "-r", "-z", "--full-tree", head, "--", _FOLDER)
    entries: list[_Entry] = []
    for item in out.split(b"\0"):
        if not item:
            continue
        meta, tab, raw = item.partition(b"\t")
        fields = meta.decode("ascii", "replace").split(" ")
        if not tab or len(fields) != 3:
            raise _NotMeasured(_UNREADABLE_ANSWER)
        mode, kind, obj = fields
        path = _decoded(raw)
        if kind != "blob" or mode not in _FILE_MODES or not path.startswith(_INSIDE):
            continue
        name = parse_team_file_name(path.removeprefix(_INSIDE))
        if name is not None and name.month >= first_month:
            entries.append(_Entry(path, obj))
    return entries


# --- the rules ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Finding:
    """One finding: its rule (1, 2 or 3), the path from the repository's top, the 1-based line
    number (0 when it is about the whole path), and what broke, in words that hold no record
    text."""

    rule: int
    path: str
    line: int
    what: str

    def text(self) -> str:
        return f"{PREFIX}rule {self.rule}: {_place(self.path, self.line)}: {self.what}"


def _place(path: str, line: int) -> str:
    return _shown(path) + (f", line {line}" if line else "")


def _kind(mode: str) -> str:
    return _KINDS.get(mode, f"an entry of mode {mode}")


def _spelling(path: str) -> str | None:
    """The spelling of the team folder that `path` is or lies under: `.ai/team-usage` itself, or
    one that differs from it only in letter case, in either part; None for a path beside it."""
    parts = path.split("/", 2)
    if len(parts) < 2:
        return None
    folder = f"{parts[0]}/{parts[1]}"
    return folder if folder.casefold() == _FOLDER.casefold() else None


def _other_case(change: _Change, spelling: str) -> str:
    """Rule 1 on a changed path at or under `spelling`, a case variant of the team folder."""
    where = "at" if change.path == spelling else "under"
    return (
        f"{_CHANGE_WORDS[change.status]} {where} {_shown(spelling)}, which differs from "
        f"{_FOLDER} only in letter case"
    )


def _only_additions(change: _Change) -> str | None:
    """Rule 1 on one changed path: what it finds, or None for an added file of the share's
    mode."""
    if change.path == _FOLDER:
        if change.status == "D":
            return "deleted from the folder's place"
        return f"{_kind(change.new_mode)} in the folder's place"
    if change.status == "A":
        return (
            None
            if change.new_mode == _REGULAR
            else f"added as {_kind(change.new_mode)}"
        )
    if change.status == "D":
        return "deleted"
    if change.status == "T":
        return f"changed to {_kind(change.new_mode)}"
    kinds: list[str] = []
    if change.old_object != change.new_object:
        kinds.append("modified")
    if change.old_mode != change.new_mode:
        kinds.append(f"its mode changed from {change.old_mode} to {change.new_mode}")
    return ", and ".join(kinds) or "modified"


def _name_problem(relative: str) -> str:
    """Rule 2 on the path under the team folder of an added file that
    `usage_team.parse_team_file_name` refuses: why it is no team file's name in the month folder
    its time names."""
    if is_temporary_name(relative):
        return "a temporary file of the share, never to be committed"
    folder, slash, name = relative.rpartition("/")
    if not slash:
        return "not in a month folder"
    own_month = f"{name[:4]}-{name[4:6]}"
    if "/" not in folder and parse_team_file_name(f"{own_month}/{name}") is not None:
        return "in a month folder its name's time does not name"
    return "not a team file's name"


@dataclass(frozen=True)
class _Placed:
    """A record of the team folder at HEAD: its path, line, record, and whether the change added
    its file."""

    path: str
    line: int
    record: LedgerRecord
    added: bool


@dataclass(frozen=True)
class _Added:
    """An added file with a team file's name: its path, its name read, and its lines judged."""

    path: str
    name: TeamFileName
    lines: TeamFileLines

    def records(self) -> list[_Placed]:
        return [
            _Placed(self.path, verdict.number, verdict.line.record, True)
            for verdict in self.lines.lines
            if verdict.line is not None
        ]


def _line_findings(file: _Added) -> list[Finding]:
    """Rule 2 on an added team file's bytes, then rule 3 on its records' dates."""
    findings: list[Finding] = []
    if not file.lines.lines:
        findings.append(Finding(2, file.path, 0, "empty: it holds no line"))
    if file.lines.bom:
        findings.append(
            Finding(2, file.path, 0, "a byte-order mark before its first line")
        )
    for verdict in file.lines.lines:
        if verdict.kind is LineKind.OTHER_SHAPE:
            what = f"{verdict.kind.value}: {verdict.reason}"
            findings.append(Finding(2, file.path, verdict.number, what))
        elif verdict.kind is not LineKind.RECORD:
            findings.append(Finding(2, file.path, verdict.number, verdict.kind.value))
    for placed in file.records():
        findings += [
            Finding(3, file.path, placed.line, _DATE_WORDS[problem])
            for problem in date_problems(placed.record, file.name.at)
        ]
    return findings


def _clock_findings(file: _Added, committed: int | None, clock: int) -> list[Finding]:
    """Rule 3 on an added file's time: not after its commit's, which is not after `clock`, each
    within `TOLERANCE_SECONDS`."""
    if committed is None:
        raise _NotMeasured("git named no commit of the range that adds an added file")
    findings: list[Finding] = []
    late = int(file.name.at.timestamp()) - committed
    if late > TOLERANCE_SECONDS:
        findings.append(
            Finding(
                3,
                file.path,
                0,
                f"its name's time is {late} s after the committer time of the commit that "
                f"added it, more than the {TOLERANCE_SECONDS} s allowed for clock drift",
            )
        )
    ahead = committed - clock
    if ahead > TOLERANCE_SECONDS:
        findings.append(
            Finding(
                3,
                file.path,
                0,
                f"the commit that added it is dated {ahead} s after this check's clock, more "
                f"than the {TOLERANCE_SECONDS} s allowed for clock drift",
            )
        )
    return findings


def _sessions_by_identity(
    placed: Iterable[_Placed],
) -> dict[tuple[str, ...], list[_Placed]]:
    groups: dict[tuple[str, ...], list[_Placed]] = {}
    for each in placed:
        identity = record_identity(each.record)
        if each.record.get("type") == SESSION_TYPE and identity is not None:
            groups.setdefault(identity, []).append(each)
    return groups


def _first_unequal(
    record: Mapping[str, object], group: Sequence[_Placed]
) -> _Placed | None:
    return next(
        (other for other in group if not records_equal(other.record, record)), None
    )


def _identity_findings(
    groups: Mapping[tuple[str, ...], list[_Placed]],
) -> tuple[list[Finding], list[str]]:
    """Rule 3's identity rule over every session record read: a finding for each added record
    that another record of its identity is not equal to, and a note for each identity whose
    records the merge base held already disagree.

    Time linear in the records read: record equality is an equivalence, so the first record of a
    group unequal to a given one is the group's first record, or, for a record equal to that, the
    first record unequal to it. Two walks of a group, never one per record: a file of equal
    copies would make that quadratic."""
    findings: list[Finding] = []
    notes: list[str] = []
    for group in groups.values():
        if len(group) < 2:
            continue  # one record of its identity: none to disagree with
        group = sorted(group, key=lambda each: (each.path, each.line))
        first = group[0]
        unequal_to_first = _first_unequal(first.record, group)
        for each in group:
            if not each.added:
                continue
            other = (
                first
                if not records_equal(each.record, first.record)
                else unequal_to_first
            )
            if other is not None:
                findings.append(
                    Finding(
                        3,
                        each.path,
                        each.line,
                        "another record holds its identity (session, slug, event, at) and "
                        f"is not equal to it: {_place(other.path, other.line)}",
                    )
                )
        held = [each for each in group if not each.added]
        other = _first_unequal(held[0].record, held) if held else None
        if other is not None:
            notes.append(
                f"{PREFIX}note: rule 3: {_place(held[0].path, held[0].line)} and "
                f"{_place(other.path, other.line)} hold one identity (session, slug, event, "
                "at) and are not equal; the merge base held both, so it is no finding"
            )
    return findings, notes


@dataclass(frozen=True)
class _Verdict:
    findings: list[Finding]
    notes: list[str]
    files_added: int
    records_read: int


def _judge(project: str, base: str, clock: int) -> _Verdict:
    repository = _repository(project)
    head = _commit(repository, "HEAD", "HEAD names no commit")
    merge_base = _merge_base(repository, _base(repository, base), head)
    changes = _changes(repository, merge_base, head)
    findings: list[Finding] = []
    named: list[tuple[_Change, TeamFileName]] = []
    files_added = 0
    for change in changes:
        spelling = _spelling(change.path)
        if spelling is None:
            continue
        if spelling != _FOLDER:
            findings.append(Finding(1, change.path, 0, _other_case(change, spelling)))
            continue
        broken = _only_additions(change)
        if broken is not None:
            findings.append(Finding(1, change.path, 0, broken))
        if (
            change.status != "A"
            or change.new_mode not in _FILE_MODES
            or not change.path.startswith(_INSIDE)
        ):
            continue
        files_added += 1
        relative = change.path.removeprefix(_INSIDE)
        name = parse_team_file_name(relative)
        if name is None:
            findings.append(Finding(2, change.path, 0, _name_problem(relative)))
        else:
            named.append((change, name))
    contents = _blobs(repository, (change.new_object for change, _ in named))
    added = [
        _Added(change.path, name, team_file_lines(contents[change.new_object]))
        for change, name in named
    ]
    times = _adding_times(repository, merge_base, head) if added else {}
    for file in added:
        findings += _line_findings(file)
        findings += _clock_findings(file, times.get(file.path), clock)
    placed = [record for file in added for record in file.records()]
    sessions = [each for each in placed if each.record.get("type") == SESSION_TYPE]
    notes: list[str] = []
    if sessions:
        first_month = min(record_month(each.record) for each in sessions)
        known = {file.path for file in added}
        held = [
            entry
            for entry in _team_files_at(repository, head, first_month)
            if entry.path not in known
        ]
        held_contents = _blobs(repository, (entry.obj for entry in held))
        for entry in held:
            placed += [
                _Placed(entry.path, line.number, line.record, False)
                for line in read_team_file(held_contents[entry.obj]).lines
            ]
        found, notes = _identity_findings(_sessions_by_identity(placed))
        findings += found
    findings.sort(key=lambda finding: (finding.path, finding.line, finding.rule))
    records_read = sum(len(file.records()) for file in added)
    return _Verdict(findings, notes, files_added, records_read)


def check_team_change(*, project: str, base: str) -> CheckOutcome:
    """`usage check --project <project> --base <base>`: the lines to print and the exit code.

    Reads the UTC clock once, then git alone; writes nothing and never raises for what git or
    the repository holds: what it cannot measure is one line and exit code 2."""
    clock = int(datetime.datetime.now(datetime.UTC).timestamp())
    try:
        verdict = _judge(project, base, clock)
    except _NotMeasured as stop:
        return CheckOutcome(
            (f"{PREFIX}could not measure: {stop.reason}",), EXIT_NOT_MEASURED
        )
    summary = (
        f"{PREFIX}{verdict.files_added} file(s) added, {verdict.records_read} record(s) "
        f"read, {len(verdict.findings)} finding(s)"
    )
    lines = (
        *(finding.text() for finding in verdict.findings),
        *verdict.notes,
        summary,
    )
    return CheckOutcome(lines, EXIT_FINDINGS if verdict.findings else EXIT_PASSED)
