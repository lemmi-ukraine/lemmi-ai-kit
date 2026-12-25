"""Read a repository through git: one runner, the readers of a commit's files and the default
branch of `origin`, which several commands share.

Every call is read-only and stays on this machine: the runner takes no optional lock, looks for no
repository above the folder it is given, and never fetches, so in a partial clone an object that is
not here is an error and no download. tests/test_team_project.py scans this module for a git
command that uses the network.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from lemmi_ai_kit.programs import find_program
from lemmi_ai_kit.spec_tables import CouldNotMeasure

# The names with an underscore that other modules import. Without this list the type check calls
# those that nothing in this module calls unused.
__all__ = ("_Entry", "_GitFailed", "_blobs", "_git", "_tree_entries")

_GIT_TIMEOUT_SECONDS = 30
# What each call overrules in the settings of a repository and of this machine.
_SETTINGS = (
    "-c",
    "core.fsmonitor=false",  # it may name a program, which git starts to list the files
    "-c",
    "advice.graftFileDeprecated=false",  # it would come before git's reason for a refusal
    "-c",
    "help.autocorrect=0",  # git would take `alias.remote-a` for a transport it does not have
)
# Variables that point git at another repository or another reading of a path: the checks read
# the team project at `--project` as it is.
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

# Where git keeps its copies of the branches of `origin`, and the name of the default one.
_ORIGIN_BRANCHES = "refs/remotes/origin/"
_ORIGIN_HEAD = f"{_ORIGIN_BRANCHES}HEAD"


class _GitFailed(Exception):
    """git could not be run, or refused: `line` is the first line it gave, or the reason."""

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.line = line


def _git(project: Path, *args: str, feed: bytes = b"") -> bytes:
    """One read-only git call in the team project, `feed` on its standard input, with no
    optional lock and no search above it: git never reads a repository that holds the team
    project, and starts no program that a repository names for the list of its files. It never
    fetches: in a partial clone an object that is not local stays missing instead of being
    fetched from the promisor remote. Raises `_GitFailed` with git's first error line when it
    refuses."""
    environment = {
        key: value for key, value in os.environ.items() if key not in _REDIRECTING
    }
    environment["GIT_CEILING_DIRECTORIES"] = os.path.realpath(project.parent)
    # A push sends the real objects, never what `git replace` shows in their place.
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    environment["GIT_NO_LAZY_FETCH"] = "1"
    # A git older than 2.45 ignores the line above. This list allows only a transport named `_`:
    # git has none, and no alias key of a git that old can spell `remote-_`. An empty list would
    # allow an empty name, which the project's `alias.remote-` can define.
    environment["GIT_ALLOW_PROTOCOL"] = "_"
    try:
        done = subprocess.run(
            [find_program("git"), "--no-optional-locks", *_SETTINGS, *args],
            cwd=project,
            capture_output=True,
            input=feed,
            env=environment,
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        raise _GitFailed("git was not found") from None
    except subprocess.TimeoutExpired:
        raise _GitFailed(
            f"git {args[0]} gave no answer within {_GIT_TIMEOUT_SECONDS} s"
        ) from None
    except OSError as error:
        raise _GitFailed(f"git could not be run ({type(error).__name__})") from None
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", errors="replace").splitlines()
        first = next((line.strip() for line in said if line.strip()), "")
        raise _GitFailed(f"git {args[0]}: {first or f'exit {done.returncode}'}")
    return done.stdout


@dataclass(frozen=True)
class _Entry:
    """One index entry, as `git ls-files -s -v -z` lists it, or one of a commit's tree. `compared`
    is whether git compares its working copy with it: not when it is unmerged or marked
    `assume-unchanged` or `skip-worktree`. It is no part of what makes two entries equal."""

    mode: str
    object_id: str
    path: str
    compared: bool = field(default=True, compare=False)


def _tree_entries(project: Path, commit: str) -> frozenset[_Entry]:
    """Every file, link and gitlink in the tree of `commit`."""
    entries: set[_Entry] = set()
    for record in _git(project, "ls-tree", "-r", "-z", commit).split(b"\0"):
        if not record:
            continue
        head, _, name = record.partition(b"\t")
        mode, _, object_id = head.decode("ascii", "replace").split(" ", 2)
        entries.add(_Entry(mode, object_id, os.fsdecode(name)))
    return frozenset(entries)


def _missing(project: Path, what: str) -> CouldNotMeasure:
    return CouldNotMeasure(project, None, f"git cat-file could not read {what}")


def _blobs(project: Path, object_ids: Sequence[str]) -> dict[str, bytes]:
    """The content of each object of `object_ids`, read with one `git cat-file --batch`, which
    fetches nothing (`_git`). Could not measure, naming the object, when git does not hold it
    here, as in a partial clone, and when its answer does not read as git documents it."""
    if not object_ids:
        return {}
    out = _git(
        project,
        "cat-file",
        "--batch",
        feed="".join(f"{i}\n" for i in object_ids).encode(),
    )
    blobs: dict[str, bytes] = {}
    at = 0
    while at < len(out):
        end = out.find(b"\n", at)
        if end < 0:
            raise _missing(project, "the end of its own answer")
        fields = out[at:end].decode("ascii", "replace").split(" ")
        if len(fields) != 3 or not fields[2].isdigit():
            # `<id> missing`, or `<id> ambiguous`: git holds no such object here.
            raise _missing(
                project, f"the object {fields[0]}: git said {' '.join(fields[1:])}"
            )
        start = end + 1
        size = int(fields[2])
        if start + size > len(out):
            raise _missing(project, f"the whole of the object {fields[0]}")
        blobs[fields[0]] = out[start : start + size]
        at = start + size + 1
    return blobs


class BranchState(Enum):
    KNOWN = "known"
    NOT_KNOWN = "not known"
    NO_ORIGIN = "no remote origin"


@dataclass(frozen=True)
class DefaultBranch:
    """The default branch of the remote `origin`, as the repository knows it: its name on the host,
    or none in the two states where it is not known."""

    state: BranchState
    name: str = ""


def default_branch(repository: Path) -> DefaultBranch:
    """The default branch of `origin` as `refs/remotes/origin/HEAD` names it in the repository whose
    top folder is `repository`; it is never guessed, nor read from a repository above that folder.

    Not known when that ref is absent, as after a first push, and when it names a branch the
    repository has no copy of, as after the host renamed it: `branch_not_known` words both. A
    repository without the remote `origin`, or with settings for it and no address, is an answer of
    its own, because no command run there corrects it. While the copy of a renamed branch is still
    here, nothing shows the rename, so a caller prints the name it used. Raises `_GitFailed` when git
    cannot read the repository, and for a folder below its top one."""
    # `_git` stops the search at the parent of the path it gets, which `.` and a link do not name.
    folder = Path(os.path.realpath(repository))
    # It goes on above a path typed in other letter case, or one that holds a colon. In a folder below
    # the top one, git names the way down to it here.
    if _git(folder, "rev-parse", "--show-prefix").strip(b"\n"):
        raise _GitFailed(f"{folder} lies in a git repository and is not its top folder")
    # `git remote` alone also names a remote that has a setting, such as `prune`, and no address. In
    # a partial clone more words follow `(fetch)`.
    remotes = _git(folder, "remote", "-v").splitlines()
    if not any(
        line.startswith(b"origin\t") and b" (fetch)" in line for line in remotes
    ):
        return DefaultBranch(BranchState.NO_ORIGIN)
    # For a ref that is absent, or that names a branch which is gone, git lists nothing.
    listed = _git(folder, "for-each-ref", "--format=%(symref)", _ORIGIN_HEAD)
    named = os.fsdecode(listed.strip(b"\n"))
    if not named.startswith(_ORIGIN_BRANCHES):
        return DefaultBranch(BranchState.NOT_KNOWN)
    return DefaultBranch(BranchState.KNOWN, named.removeprefix(_ORIGIN_BRANCHES))


def branch_not_known(repository: Path) -> str:
    """What to print for `BranchState.NOT_KNOWN`, with the way out."""
    return f"the default branch of origin is not known; {way_to_the_branch(repository)}"


def way_to_the_branch(repository: Path) -> str:
    """How to make the default branch known, on one line and in the order to run it. It names the
    folder, so that nobody runs the commands in another repository. A clone that follows one branch,
    or a bare one, which follows none, fetches no other until it is told to; without `--add` git
    refuses that in a bare one. The `*` stands in double quotes, the only ones the Windows command
    prompt takes off. The fetch comes before the last command, because git sets only a branch that was
    fetched, and it names the remote, because a plain `git fetch` asks the one the current branch
    follows."""
    return (
        f"in the folder {repository} run "
        'git remote set-branches --add origin "*" (only if the clone is bare or follows one branch), '
        "then git fetch origin, then git remote set-head origin --auto"
    )
