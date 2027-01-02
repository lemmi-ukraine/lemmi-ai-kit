#!/usr/bin/env python3
"""Say whether a stop is light or full, from what git and the file system report since the task began.

WHY THIS EXISTS
---------------
The post-task review runs at every completion event. A tiny change (a typo, a comment, formatting,
as the first page of `post-task-review` defines it) is none, and nothing here tells it apart: it
runs no command of this script. A stop before the task's close that changed
nothing outside `.ai/`, `.specs/` and `tasks/` (a hand-off, a gate report, a precondition stop) can
close with Step 9, a checkpoint and the close line, and leave Steps 0 to 8 for the task's close. A
light mode the session chooses for itself becomes the default, so the weight is computed here, from
the task's own start record, and a session never picks it.

USAGE
-----
At the task's start, before its first edit:

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/review_weight.py" start --slug <task slug>
        [--repo <dir> ...] [--workspace <dir> ...] [--record <file>] [--force]

At each stop, from the repository where `start` ran, with only the slug:

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/review_weight.py" check --slug <task slug>
        [--record <file>]

`start` always records the repository it runs in, plus each `--repo` (the top folder of a repository),
and writes one record per task, in the main worktree of the current repository
(`.ai/tmp/review-starts/<slug>.json`; a repository whose git folder is not named `.git`, such as a bare
repository or a submodule, needs `--record <file>`). The record holds the time, every worktree of each
repository with its HEAD, every branch and tag with its commit, every stash entry, and the entry names
of each `--workspace` folder (a folder with no commit of its own, whose top-level files `check`
compares by file time). `check` takes every scope from the record, never from the command line, and
needs the current repository to be one of the recorded ones. A record is never replaced without
`--force`, and `--force` is refused while the record shows changes since its start, or while the system
refuses to read it: a flag must not turn a full into a light.

`check` lists the offenders, one line each, then ends with one line:

    Close weight: light
    Close weight: full - <n> path(s) outside .ai/, .specs/ and tasks/ changed since <start>
    Close weight: full - could not measure: <reason>

An offender is a path outside `.ai/`, `.specs/` and `tasks/` that: git status shows in a recorded
worktree (staged, unstaged, deleted, untracked, both paths of a rename); differs between a recorded
worktree's HEAD at the start and its working tree now; differs between a branch or tag at the start
and now, or whose branch or tag is gone; was touched by a commit reachable now from any branch, tag,
stash entry or worktree HEAD that the recorded tips did not hold, or that a worktree's HEAD reflog
recorded after the start; or sits in a file marked
`assume-unchanged` (and so cannot be measured). A worktree of a recorded repository that the record
does not hold is an offender, and so is, in a recorded workspace folder, an entry that is new
(other than `.ai`, `.specs` and `tasks`), removed, or a regular file whose modification or change time
is after the start. Git-ignored files are outside the weight, but a repository in a git-ignored folder
of a recorded worktree, directly inside such a folder or directly inside a recorded workspace folder is
not: no git around it reports what it holds, so `check` looks there itself; a link to a folder counts as
that folder. When the record does not hold that repository, each of its worktrees is an offender, whoever made the change, if the repository's
stash list or its own HEAD reflog has an entry since the start, or if git status there lists, or is told
to hide, a path outside the three folders that is newer than the start (for a deleted one, the nearest
folder still there) or that is a repository itself, such as a changed submodule; one that git cannot read
could not be measured. Not seen there: a repository deeper in such a folder, in an ignored folder of
a submodule or behind a link git tracks, files that a `core.worktree` setting keeps elsewhere, a main
folder whose git folder is kept elsewhere and says `core.bare`, when only a linked worktree of it is recorded, a change
staged with no file written (`git rm --cached`), work stashed inside a submodule, a repository that was
removed, a change undone before
the check, a commit that no HEAD reflog there dates since the start, and an edit made while the file
system's clock was behind this machine's. A task that will change such a repository records it with
`--repo`. Work done in a separate clone elsewhere, an export or on another machine, a commit made only on
a detached HEAD in a worktree that was then removed, and a commit that no branch, tag, stash entry or
worktree HEAD holds when no HEAD reflog lists it since the start (reflogs expire, `git reflog expire`
empties them, a removed worktree takes its own away, and a commit dated before the start is dated so in
its reflog), is not seen: run the full review then. Commits that a fetch brings in are not the task's
work and do not count. In a commit hook `check` reads each repository's own index, so a change that the
hook itself put only in the temporary index of `git commit -a` or `git commit -- <path>` is seen after
the commit.

EXIT CODES
    0  light: nothing outside the allowed paths changed. Only this status means light.
    1  full: the offenders are listed
    2  could not measure (no record, a record that does not check out, a repository that is not in the
       record, `core.bare` set over checked-out files, bad arguments, --slug or --record given twice,
       git missing, failing or slower than 60 seconds, a git older than the options used:
       `worktree list -z` needs 2.36 and `--path-format` 2.31, any other error): the stop runs the
       full review

Python 3.11 or later, standard library only. Every path comes from git's NUL-separated output or from
the file system; git's own settings that change its output (`log.diffMerges`, `log.showRoot`,
`log.showSignature`) are overridden on the command line.
"""

from __future__ import annotations

import argparse
import errno
import json
import math
import ntpath
import os
import posixpath
import re
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Iterable, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, NoReturn, cast

GIT_SECONDS = 60
VERSION = 1
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
OBJECT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
REF_NAME = re.compile(r"refs/[^\s\x00-\x1f]+")
ALLOWED_PREFIXES = (".ai/", ".specs/", "tasks/")
ALLOWED_TOP_NAMES = frozenset({".ai", ".specs", "tasks"})
RECORD_DIR = (".ai", "tmp", "review-starts")
FUTURE_SLACK_SECONDS = 60
# Set in a hook: with one of them, git reads the same repository or index whatever folder it runs in.
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


class Unmeasured(Exception):
    """Raised when the weight cannot be measured: the caller runs the full review."""


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


# A copy of the support CLI's `SWAP_WAITS`, `_last_write` and `swap_in` (lemmi_ai_kit.whole_file),
# because a skill script imports only the standard library. tests/test_whole_file.py keeps them
# equal.
SWAP_WAITS = (0.02, 0.04, 0.08, 0.16)


def _last_write(path: str | os.PathLike[str]) -> tuple[int, int] | None:
    """The size and the time of the last write of the file at `path`; None where they cannot be
    asked, as for a file that is not there."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return info.st_size, info.st_mtime_ns


def swap_in(temporary: str | os.PathLike[str], dest: str | os.PathLike[str]) -> None:
    """Put the finished file `temporary` in the place of `dest` with `os.replace`.

    Windows refuses that while another program, an editor or a virus scanner for one, holds the
    old file open, and such a hold is often over in a moment. So a `PermissionError` is tried again
    after each pause in `SWAP_WAITS`, unless the old file was written to meanwhile: what another
    program saved stays, and the refusal is raised as it is, as it is after the last try. Any other
    error is raised at once.
    """
    before = _last_write(dest)
    for wait in SWAP_WAITS:
        try:
            os.replace(temporary, dest)
            return
        except PermissionError:
            time.sleep(wait)
            if _last_write(dest) != before:
                raise
    os.replace(temporary, dest)


def git(folder: Path, *args: str, attributes: str = "") -> bytes:
    """Run git in `folder` with prompts off; return stdout bytes, or raise Unmeasured. With `attributes`
    git reads the `.gitattributes` files of that commit, not those in the folder; before 2.41 it does not.

    `check` also reads repositories the task may not own: the options keep git from rewriting an
    index there and from starting a file-system monitor, which writes into the git folder."""
    try:
        done = subprocess.run(
            [
                find_program("git"),
                "--no-optional-locks",
                "-c",
                "core.fsmonitor=",
                *args,
            ],
            cwd=folder,
            capture_output=True,
            timeout=GIT_SECONDS,
            env={k: v for k, v in os.environ.items() if k not in PINNED}
            | {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
            | ({"GIT_ATTR_SOURCE": attributes} if attributes else {}),
            check=False,
        )
    except (FileNotFoundError, NotADirectoryError) as exc:
        # For a folder that is not there, POSIX raises the first and Windows the second.
        if folder.is_dir():
            raise Unmeasured("git is not installed") from exc
        found = "is not a folder" if folder.exists() else "is not there"
        raise Unmeasured(f"{folder} {found}") from exc
    except subprocess.TimeoutExpired as exc:
        raise Unmeasured(f"git {args[0]} ran past {GIT_SECONDS} seconds") from exc
    except OSError as exc:
        raise Unmeasured(f"git could not be started ({exc})") from exc
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise Unmeasured(
            f"git {args[0]} failed: {said[0] if said else done.returncode}"
        )
    return done.stdout


def text(raw: bytes) -> str:
    """Git's output as text. A byte that is not UTF-8 stays in it, so that a path still opens."""
    return raw.decode("utf-8", errors="surrogateescape")


def nul_fields(raw: bytes) -> list[str]:
    return [text(field) for field in raw.split(b"\0") if field]


def allowed(path: str) -> bool:
    return path.startswith(ALLOWED_PREFIXES)


def real(path: str | Path) -> str:
    return os.path.realpath(path)


def common_dir(folder: Path) -> str:
    """The repository's shared git folder, absolute."""
    return text(
        git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
    ).strip()


def record_path(here: Path, slug: str, record: str | None) -> Path:
    """Where the slug's record lives: under the main worktree of the repository `here` is in."""
    if record is not None:
        return Path(record).resolve()
    common = Path(common_dir(here))
    if common.name != ".git":
        raise Unmeasured(
            "this repository's git folder is not named .git (a bare repository or a "
            "submodule): pass --record <file>"
        )
    return common.parent.joinpath(*RECORD_DIR, f"{slug}.json")


class Tree:
    """One worktree as git lists it."""

    def __init__(self, path: Path, head: str | None, prunable: bool) -> None:
        self.path = path
        self.head = head
        self.prunable = prunable


def folder_id(folder: Path) -> tuple[int, int]:
    """What tells a folder from every other one, in whatever letter case its path is written."""
    info = os.stat(folder)
    return info.st_dev, info.st_ino


def holds_file(at: Path, judged: set[tuple[int, int]]) -> bool:
    """Whether a file is at `at`, or in the folder there, outside the `judged` worktrees."""
    if at.is_symlink() or not at.is_dir():
        return os.path.lexists(at)
    return folder_id(at) not in judged and any(
        holds_file(at / name, judged) for name in os.listdir(at)
    )


def refuse_files_under_bare(any_folder: Path, listed: Path, trees: list[Tree]) -> None:
    """Raise Unmeasured when files are checked out in the main folder of a repository git lists as
    bare: core.bare is set there by mistake, and git reports nothing of them. `listed`, the path in
    git's list, is that folder, also when `any_folder` is a linked worktree. Of a git folder kept
    elsewhere it is not; `any_folder`, when bare itself, always is.

    A linked worktree, one of `trees`, can be inside the folder, in the place of a name the index
    holds or below it. What it holds is judged as that worktree's, so only a file outside every
    worktree counts. A prunable worktree is judged nowhere, and its files count."""
    bare = git(any_folder, "rev-parse", "--is-bare-repository").strip() == b"true"
    place = any_folder if bare else listed
    if not os.path.lexists(place / ".git"):
        return
    # Of a repository it takes for bare, git lists files only when told where they are.
    held = nul_fields(git(place, "--work-tree=.", "ls-files", "-z"))
    ids = {folder_id(t.path) for t in trees if not t.prunable and t.path.is_dir()}
    # Python gives inode 0 where the file system has none: it tells nothing apart.
    judged = {(device, inode) for device, inode in ids if inode}
    for name in held:
        # The folders between the two, never `place` itself: a worktree around it holds every file.
        between = (place / folder for folder in Path(name).parents[:-1])
        if holds_file(place / name, judged) and judged.isdisjoint(
            map(folder_id, between)
        ):
            raise Unmeasured(f"core.bare is set over checked-out files in {place}")


def worktrees(any_folder: Path) -> list[Tree]:
    """The repository's worktrees, a bare entry left out when it holds no checked-out file; prunable
    ones are marked."""
    out: list[Tree] = []
    bare_entry: Path | None = None
    path: Path | None = None
    head: str | None = None
    prunable = False
    bare = False
    listing = text(git(any_folder, "worktree", "list", "--porcelain", "-z"))
    for line in [*listing.split("\0"), ""]:
        if line == "":
            if path is not None and bare:
                bare_entry = path
            elif path is not None:
                out.append(Tree(path, head, prunable))
            path, head, prunable, bare = None, None, False, False
        elif line.startswith("worktree "):
            path = Path(line[len("worktree ") :])
        elif line.startswith("HEAD "):
            candidate = line[len("HEAD ") :]
            ok = OBJECT_ID.fullmatch(candidate) and set(candidate) != {"0"}
            head = candidate if ok else None
        elif line == "bare":
            bare = True
        elif line.startswith("prunable"):
            prunable = True
    # Judged last: git lists it first, before the worktrees that may be inside it.
    if bare_entry is not None:
        refuse_files_under_bare(any_folder, bare_entry, out)
    return out


def refs(any_folder: Path) -> dict[str, str]:
    """Every branch and tag as name -> commit id."""
    listing = text(
        git(
            any_folder,
            "for-each-ref",
            "--format=%(objectname) %(refname)",
            "refs/heads",
            "refs/tags",
        )
    )
    out: dict[str, str] = {}
    for line in listing.splitlines():
        sha, _, name = line.partition(" ")
        out[name] = sha
    return out


def stashes(any_folder: Path) -> list[str]:
    return text(git(any_folder, "stash", "list", "--format=%H")).split()


def top_of(folder: Path) -> str:
    return text(git(folder, "rev-parse", "--show-toplevel")).strip()


def start(args: argparse.Namespace) -> int:
    if not SLUG.fullmatch(args.slug):
        raise Unmeasured("the slug must match [a-z0-9][a-z0-9-]{0,39} in full")
    here = Path.cwd()
    target = record_path(here, args.slug, args.record)
    if target.exists() and args.force:
        try:
            existing = load(target, args.slug)
        except Unmeasured as error:
            if isinstance(error.__cause__, PermissionError):
                raise  # its changes were not checked, so --force does not replace it
            existing = None  # a record that cannot be read may be replaced
        if existing is not None and evaluate(existing, here):
            raise Unmeasured(
                f"{target} shows changes since its start, and --force would hide them: "
                "this task's stops stay full until its close runs every step"
            )
    folders = [Path(top_of(here))]
    repo_args: list[str] = args.repo or []
    for item in repo_args:
        folder = Path(item).resolve()
        if not folder.is_dir() or real(top_of(folder)) != real(folder):
            raise Unmeasured(f"--repo must be the top folder of a repository: {folder}")
        folders.append(folder)
    repos: list[dict[str, object]] = []
    shown: list[str] = []
    seen: set[str] = set()
    for folder in folders:
        common = real(common_dir(folder))
        if common in seen:
            continue
        seen.add(common)
        found = worktrees(folder)
        shown += [f"{tree.path}={tree.head}" for tree in found if not tree.prunable]
        repos.append(
            {
                "common_dir": common,
                "worktrees": [
                    {"path": str(tree.path), "head": tree.head}
                    for tree in found
                    if not tree.prunable
                ],
                "refs": refs(folder),
                "stashes": stashes(folder),
            }
        )
    workspaces: list[dict[str, object]] = []
    workspace_args: list[str] = args.workspace or []
    for item in workspace_args:
        folder = Path(item).resolve()
        if not folder.is_dir():
            raise Unmeasured(f"workspace folder is not a folder: {folder}")
        workspaces.append({"path": str(folder), "entries": sorted(os.listdir(folder))})
    now = time.time()
    record = {
        "version": VERSION,
        "slug": args.slug,
        "started": datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "started_epoch": now,
        "repos": repos,
        "workspaces": workspaces,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(
        dir=target.parent, prefix=".tmp-", suffix=".json"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream, indent=2)
            stream.write("\n")
        if args.force:
            swap_in(temporary, target)
        else:
            try:
                os.link(temporary, target)
            except FileExistsError as exc:
                raise Unmeasured(
                    f"a record for {args.slug} exists at {target}; --force replaces it"
                ) from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print(f"review_weight: start recorded at {target}")
    for line in shown:
        print(line)
    return 0


class Repo:
    """One recorded repository."""

    def __init__(
        self,
        common: str,
        trees: list[tuple[Path, str | None]],
        recorded_refs: dict[str, str],
        recorded_stashes: list[str],
    ) -> None:
        self.common = common
        self.trees = trees
        self.refs = recorded_refs
        self.stashes = recorded_stashes


class Start:
    """A validated start record."""

    def __init__(self, slug: str, started: str, epoch: float) -> None:
        self.slug = slug
        self.started = started
        self.epoch = epoch
        self.repos: list[Repo] = []
        self.workspaces: list[tuple[Path, list[str]]] = []


def _items(value: object, what: str) -> list[object]:
    if not isinstance(value, list):
        raise Unmeasured(f"the record's {what} is not a list")
    return list(value)  # pyright: ignore[reportUnknownArgumentType]


def _fields(value: object, what: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise Unmeasured(f"the record's {what} is not an object")
    fields: dict[str, object] = {}
    for key, item in value.items():  # pyright: ignore[reportUnknownVariableType]
        fields[str(key)] = item  # pyright: ignore[reportUnknownArgumentType]
    return fields


def _folder(value: object, what: str, exists: bool = True) -> Path:
    if (
        not isinstance(value, str)
        or not os.path.isabs(value)
        or (exists and not os.path.isdir(value))
    ):
        raise Unmeasured(
            f"the record's {what} is not an absolute existing folder: {value!r}"
        )
    return Path(value)


def _object_id(value: object, what: str) -> str:
    if not isinstance(value, str) or not OBJECT_ID.fullmatch(value):
        raise Unmeasured(f"the record's {what} is not an object id: {value!r}")
    return value


def load(path: Path, slug: str, *, folders_exist: bool = True) -> Start:
    """The record at `path`. With `folders_exist` off, as the size reads it, a folder the record names
    need not exist any more: another session may have removed its worktree since the start."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise Unmeasured(
            f"no start record for {slug} (run `review_weight.py start --slug {slug}`); "
            "a start run now covers later stops only"
        ) from exc
    except (OSError, ValueError) as exc:
        raise Unmeasured(f"the record {path} cannot be read ({exc})") from exc
    body = _fields(data, "top level")
    version = body.get("version")
    if isinstance(version, bool) or version != VERSION or body.get("slug") != slug:
        raise Unmeasured(
            f"the record {path} is not a version {VERSION} record for {slug}"
        )
    started, epoch = body.get("started"), body.get("started_epoch")
    if not isinstance(started, str) or isinstance(epoch, bool):
        raise Unmeasured("the record holds no start time")
    if not isinstance(epoch, (int, float)) or not math.isfinite(epoch):
        raise Unmeasured("the record's start time is not a finite number")
    if epoch > time.time() + FUTURE_SLACK_SECONDS:
        raise Unmeasured("the record's start time is in the future")
    result = Start(slug, started, float(epoch))
    for item in _items(body.get("repos"), "repos"):
        repo = _fields(item, "repo")
        common = _folder(repo.get("common_dir"), "repo folder", folders_exist)
        found: list[tuple[Path, str | None]] = []
        for entry in _items(repo.get("worktrees"), "worktrees"):
            fields = _fields(entry, "worktree")
            head = fields.get("head")
            found.append(
                (
                    _folder(fields.get("path"), "worktree", folders_exist),
                    None if head is None else _object_id(head, "worktree HEAD"),
                )
            )
        if not found:
            raise Unmeasured("the record holds a repository with no worktree")
        recorded_refs: dict[str, str] = {}
        for name, sha in _fields(repo.get("refs"), "refs").items():
            if not REF_NAME.fullmatch(name):
                raise Unmeasured(f"the record's ref name is not a ref: {name!r}")
            recorded_refs[name] = _object_id(sha, "ref commit")
        listed = [
            _object_id(sha, "stash entry")
            for sha in _items(repo.get("stashes"), "stashes")
        ]
        result.repos.append(Repo(real(common), found, recorded_refs, listed))
    for item in _items(body.get("workspaces"), "workspaces"):
        fields = _fields(item, "workspace")
        names = [
            str(name) for name in _items(fields.get("entries"), "workspace entries")
        ]
        result.workspaces.append(
            (_folder(fields.get("path"), "workspace folder", folders_exist), names)
        )
    if not result.repos:
        raise Unmeasured("the record holds no repository")
    return result


def status_paths(worktree: Path) -> list[str]:
    """Every path `git status` shows (both paths of a rename), from the NUL-separated form."""
    fields = text(
        git(
            worktree,
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
            "--ignore-submodules=none",
        )
    ).split("\0")
    out: list[str] = []
    index = 0
    while index < len(fields):
        field = fields[index]
        index += 1
        if len(field) < 4:
            continue
        out.append(field[3:])
        if field[0] in "RC" or field[1] in "RC":
            if index < len(fields):
                out.append(fields[index])
            index += 1
    return out


def diff_paths(folder: Path, *revisions: str) -> list[str]:
    """Paths that differ between two commits, or between a commit and the working tree."""
    return nul_fields(
        git(
            folder,
            "diff",
            "--name-only",
            "-z",
            "--no-renames",
            "--ignore-submodules=none",
            *revisions,
        )
    )


def hidden_paths(worktree: Path) -> list[str]:
    """Paths whose edits git is told not to show (assume-unchanged, or skip-worktree and present)."""
    out: list[str] = []
    for entry in nul_fields(git(worktree, "ls-files", "-v", "-z")):
        flag, name = entry[:1], entry[2:]
        if flag == "h" or (flag == "S" and (worktree / name).exists()):
            out.append(name)
    return out


def reflog_commits(trees: list[Tree], epoch: float) -> list[str]:
    """Commits that the HEAD reflog of each live worktree recorded since the start.

    Only HEAD reflogs are read: `git log --reflog` also reads the reflogs of remote-tracking refs,
    and a `git fetch` after the start would then turn every stop full.
    """
    since = f"--since=@{max(int(epoch) - 1, 0)}"
    seen: dict[str, None] = {}
    for tree in trees:
        if tree.prunable or tree.head is None:
            continue
        kept = ("reflog", "show", "--no-show-signature", "--format=%H", since, "HEAD")
        for sha in text(git(tree.path, *kept)).split():
            seen[sha] = None
    return list(seen)


def committed_paths(
    folder: Path, trees: list[Tree], recorded_tips: list[str], epoch: float
) -> list[str]:
    """Paths of every commit made since the start that the recorded tips did not hold.

    Two walks: the commits reachable now from a branch, tag, stash entry or worktree HEAD, and the
    commits that a worktree's HEAD reflog recorded after the start, which finds work on a branch
    that was created, committed on and deleted (a pushed one included) before this check.
    """
    common = [
        "log",
        "-z",
        "--diff-merges=separate",
        "--root",
        "--no-show-signature",
        "--name-only",
        "--no-renames",
        "--format=",
    ]
    heads = [tree.head for tree in trees if tree.head is not None]
    walks = [[*common, *heads, "--branches", "--tags", *stashes(folder)]]
    logged = reflog_commits(trees, epoch)
    if logged:  # a walk with no commit named would start from HEAD
        walks.append([*common, *logged])
    out: list[str] = []
    for walk in walks:
        out += nul_fields(git(folder, *walk, "--not", *recorded_tips))
    return out


def workspace_offenders(folder: Path, recorded: list[str], epoch: float) -> list[str]:
    out: list[str] = []
    now = set(os.listdir(folder))
    for name in sorted(now - set(recorded) - ALLOWED_TOP_NAMES):
        out.append(f"{folder}: {name} (new)")
    for name in sorted(set(recorded) - now - ALLOWED_TOP_NAMES):
        out.append(f"{folder}: {name} (removed)")
    for name in sorted(now & set(recorded)):
        info = os.lstat(folder / name)
        if stat.S_ISREG(info.st_mode) and (
            info.st_mtime > epoch or info.st_ctime > epoch
        ):
            out.append(f"{folder}: {name} (changed after the start)")
    return out


def worked_on(tree: Path, head: str | None, epoch: float) -> bool:
    """Whether a worktree shows work since the start: an entry in its HEAD reflog or in the stash list,
    which all worktrees of a repository share, or a path git status lists or is told to hide that is
    newer (a deleted one is dated by the nearest folder still there), both with the second of slack
    `reflog_commits` has. A path that was dirty before the start does not count, but a repository in the
    list does: an edit inside leaves its date."""
    stashed = ("stash", "list", "--format=%H", f"--since=@{max(int(epoch) - 1, 0)}")
    if reflog_commits([Tree(tree, head, False)], epoch) or git(tree, *stashed):
        return True
    if head is None:
        # On a branch with no commit git reads no reflog, but its file is still there.
        log = tree / text(git(tree, "rev-parse", "--git-path", "logs/HEAD")).strip()
        if log.is_file() and log.stat().st_mtime > epoch - 1:
            return True
    for name in [*status_paths(tree), *hidden_paths(tree)]:
        place = tree / name
        while not os.path.lexists(place):
            place = place.parent
        info = os.lstat(place)
        newer = max(info.st_mtime, info.st_ctime) > epoch - 1
        if not allowed(name) and (newer or os.path.lexists(tree / name / ".git")):
            return True
    return False


def unrecorded_work(record: Start) -> list[str]:
    """The worktrees that show work since the start, of each repository that sits inside a recorded
    worktree or workspace folder, that no git there reports and that the record does not hold."""
    known = {repo.common for repo in record.repos}
    judged: dict[str, bool] = {}
    listing = ("ls-files", "-z", "--others", "--ignored", "--exclude-standard")
    inside = [
        at
        for folder, _ in record.workspaces
        for at in sorted(folder.glob("*"))
        if at.name not in ALLOWED_TOP_NAMES
    ]
    for top in [path for repo in record.repos for path, _ in repo.trees]:
        ignored = nul_fields(git(top, *listing, "--directory"))
        # A link to a folder is listed without a trailing slash.
        kept = [
            top / n for n in ignored if not allowed(f"{n}/") and os.path.isdir(top / n)
        ]
        inside += [at for folder in kept for at in (folder, *sorted(folder.glob("*")))]
    for folder in [at for at in inside if os.path.lexists(at / ".git")]:
        try:
            # First, because over a broken `.git` the next call climbs to the outer repository.
            at = git(folder, "rev-parse", "--resolve-git-dir", str(folder / ".git"))
            common = real(common_dir(folder))
            if common in known:
                continue
            own = real(text(at).strip()) == common  # not a linked worktree
            for tree in worktrees(folder):
                # Git takes the main worktree's path from the git folder's: of a submodule, or
                # of a git folder kept elsewhere, that is not where the files are.
                main = real(tree.path) == common or (
                    own and real(tree.path / ".git") == common
                )
                place = real(folder) if main else str(tree.path)
                if not tree.prunable and place not in judged:
                    judged[place] = worked_on(Path(place), tree.head, record.epoch)
        except Unmeasured as exc:
            raise Unmeasured(f"{folder}: {exc}") from exc
    return [place for place, worked in judged.items() if worked]


def evaluate(record: Start, here: Path) -> list[tuple[str, str]]:
    """Every offender since the start as (line, path); empty means light."""
    if real(common_dir(here)) not in {repo.common for repo in record.repos}:
        raise Unmeasured("this repository is not one of the record's repositories")
    found: list[tuple[str, str]] = []

    def add(label: str, path: str) -> None:
        if all(seen != path for _, seen in found):  # one line per path, the first label
            found.append((f"{label}: {path}", path))

    for repo in record.repos:
        first = repo.trees[0][0]
        now = worktrees(first)
        known = {str(path) for path, _ in repo.trees}
        for tree in now:
            if str(tree.path) not in known and not tree.prunable:
                add("worktree added since the start", str(tree.path))
        for path, head in repo.trees:
            for name in status_paths(path):
                if not allowed(name):
                    add(f"changed in {path}", name)
            if head is not None:
                for name in diff_paths(path, head):
                    if not allowed(name):
                        add(f"differs from the start in {path}", name)
            for name in hidden_paths(path):
                if not allowed(name):
                    add(f"cannot be measured (hidden from git) in {path}", name)
        current = refs(first)
        for name, old in repo.refs.items():
            new = current.get(name)
            if new is None:
                add("deleted since the start", name)
            elif new != old:
                for path in diff_paths(first, old, new):
                    if not allowed(path):
                        add(f"{name} moved since the start", path)
        tips = [
            *repo.refs.values(),
            *repo.stashes,
            *[head for _, head in repo.trees if head is not None],
        ]
        for name in committed_paths(first, now, tips, record.epoch):
            if not allowed(name):
                add(f"committed since the start in {first}", name)
    for place in unrecorded_work(record):
        add("changed since the start, in a repository the record does not hold", place)
    for folder, entries in record.workspaces:
        for line in workspace_offenders(folder, entries, record.epoch):
            add("workspace", line)
    return found


def check(args: argparse.Namespace) -> int:
    if not SLUG.fullmatch(args.slug):
        raise Unmeasured("the slug must match [a-z0-9][a-z0-9-]{0,39} in full")
    here = Path.cwd()
    record = load(record_path(here, args.slug, args.record), args.slug)
    found = evaluate(record, here)
    for line, _ in found:
        print(line)
    if found:
        distinct = len({path for _, path in found})
        print(
            f"Close weight: full - {distinct} path(s) outside .ai/, .specs/ and tasks/ "
            f"changed since {record.started}"
        )
        return 1
    print("Close weight: light")
    return 0


# --- the size at the close -----------------------------------------------------------------------
# `close_state.py --finished` measures here how many lines a finished task changed outside its tests,
# so that the size stands in one place. `start` and `check` above do not use it.

SIZE_LIMIT = 300  # lines outside tests from which a task is more than a small one (effort-weights.md)
NOT_COUNTED = re.compile(
    r"^(\.ai|\.specs|tasks)/|(^|/)CHANGELOG\.md$"
    r"|(^|/)(uv|poetry|Pipfile|Cargo|composer)\.lock$"
    r"|(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|go\.sum)$",
    re.I,
)
TEST_FILE = re.compile(
    r"(^|/)(test_[^/]*|[^/]*_test)\.\w+$|(^|/)[^/]*\.(test|spec)\.\w+$"
    r"|(^|/)[^/]*Tests?\.(cs|java|kt|swift)$"
    r"|(^|/)conftest\.py$|(^|/)(fixtures?|__snapshots__|testdata)/",
)
# A test file in a test folder is tried on nothing, `conftest.py` excepted (`tried_by_name`); one outside
# such a folder still is (`reader_kind`).
TEST_FOLDER = re.compile(r"(^|/)(tests?|__tests__|spec)/")
SETTINGS_FILE = re.compile(r"\.(json|toml|ya?ml|cfg|lock)$")
# The whole line: a file written on one line holds more than its version there.
VERSION_LINE = re.compile(r'\s*"?version"?\s*[:=]\s*"?[^"\s,{}]*"?\s*(?:,\s*)?(?:#.*)?')
BINARY_PROBE = 8000  # bytes git reads for a NUL before it calls a file binary
GIVE_BASE = "give --base <commit before the work>"


class Size:
    """The lines a task changed outside its tests, and the file that holds most of them; and, for
    the fresh reader, the paths it changed."""

    def __init__(
        self,
        changed: bool,
        lines: int,
        top: str,
        top_lines: int,
        touched: bool = False,
        paths: Sequence[str] = (),
        tried: Sequence[str] = (),
        tests: bool = False,
        ignored: Sequence[str] = (),
    ) -> None:
        self.changed = changed  # a file whose lines count differs
        self.lines = lines
        self.top = top
        self.top_lines = top_lines
        self.touched = touched  # anything at all differs, tests and uncounted files too
        # Every path that differs, tests and uncounted files too; those the reader's list is
        # tried on (`reader_kinds`); whether a test or its data differs; and what git ignores in
        # the task paths, a folder as `dir/`.
        self.paths = list(paths)
        self.tried = list(tried)
        self.tests = tests
        self.ignored = list(ignored)


def counted(path: str) -> bool:
    """Whether the lines of `path` count: not a test or its data, and not `.ai/`, `.specs/`,
    `tasks/`, a changelog or a lock file. A text file and a tool in a test folder count."""
    return not TEST_FILE.search(path) and not NOT_COUNTED.search(path)


def only_version(folder: Path, base: str, tip: str | None, path: str) -> bool:
    """Whether every changed line of a settings file is a version line."""
    if not SETTINGS_FILE.search(path):
        return False
    revisions = [base] if tip is None else [base, tip]
    raw = git(  # the user's colours, external diff and text filters would change the lines
        folder,
        "diff",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "-U0",
        *revisions,
        "--",
        f":(literal){path}",
    )
    body = [
        line
        for line in text(raw).split("\n")  # splitlines() also cuts at a lone CR
        if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")
    ]
    old = [line[1:] for line in body if line[0] == "-"]
    new = [line[1:] for line in body if line[0] == "+"]
    return len(old) == len(new) > 0 and all(
        VERSION_LINE.fullmatch(line) for line in (*old, *new)
    )


def named_uncounted(folder: Path, paths: Sequence[str]) -> bool:
    """Whether no file the task paths can name ever counts, by the names alone: each a file that
    `counted` leaves out, or a folder all of whose files it leaves out (`.specs/x`, `tasks`); true
    for no path. A folder named `tests` is not one: a tool in it counts. `os.path.isdir`, because
    `Path.is_dir` raises before Python 3.14 for a path behind a folder that cannot be entered."""
    return all(
        not counted(f"{path.rstrip('/')}/x" if os.path.isdir(folder / path) else path)
        for path in paths
    )


def committed_since(folder: Path, base: str, pathspecs: list[str]) -> bool:
    """Whether a file in the pathspecs differs between `base` and HEAD: something of the task there
    is committed since the base, so the base is the task's and not one its work already left."""
    return bool(
        git(
            folder,
            "diff",
            "--name-only",
            "-z",
            "--no-renames",
            base,
            "HEAD",
            "--",
            *pathspecs,
        )
    )


def new_file_lines(folder: Path, name: str) -> int:
    """The lines of a file git does not hold yet, as `git diff --numstat` would count it: a link is
    its target, one line."""
    path = folder / name
    try:
        if path.is_symlink():
            return 1
        data = path.read_bytes()
    except OSError as exc:
        raise Unmeasured(f"{name} cannot be read: {exc.strerror}") from exc
    if b"\0" in data[:BINARY_PROBE]:
        return 0
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def ignored_paths(folder: Path, pathspecs: list[str]) -> list[str]:
    """What git ignores in the task paths: a whole ignored folder as `dir/`, so that a folder such
    as `.venv` is not listed file by file. When every task path lies deeper inside an ignored
    folder than its top, git 2.54 stops with an internal error at `--directory`; then the files are
    listed, which the task paths bound."""
    listing = ["ls-files", "-z", "--others", "--ignored", "--exclude-standard"]
    try:
        return nul_fields(git(folder, *listing, "--directory", "--", *pathspecs))
    except Unmeasured:
        return nul_fields(git(folder, *listing, "--", *pathspecs))


def measure(
    folder: Path, base: str, pathspecs: list[str], tip: str | None = None
) -> Size:
    """The counted lines (added plus removed, renames as a removal and an addition) between `base`
    and `tip`, or, without `tip`, the working tree with its untracked files that git does not
    ignore. Only the `pathspecs` are measured; none means the whole repository. A file that the change
    itself marks as binary counts its lines; one marked before, such as a generated file, counts none."""
    revisions = [base] if tip is None else [base, tip]
    asked = ("diff", "--numstat", "-z", "--no-renames", *revisions, "--", *pathspecs)
    rows = nul_fields(git(folder, *asked))
    if any(row.startswith("-") for row in rows):
        # Git shows no count for these. By the marks of the base it has one for those marked since.
        again = nul_fields(git(folder, *asked, attributes=base))
        counts = {row.split("\t", 2)[2]: row for row in again}
        rows = [
            counts.get(row.split("\t", 2)[2], row) if row.startswith("-") else row
            for row in rows
        ]
    found: dict[str, int] = {}
    paths: list[str] = []
    tried: list[str] = []
    tests = False
    for row in rows:
        added, removed, path = row.split("\t", 2)
        paths.append(path)
        if TEST_FILE.search(path):
            tests = True
            if tried_by_name(path):
                tried.append(path)
            continue
        if only_version(folder, base, tip, path):  # neither counted nor tried
            continue
        tried.append(path)
        if counted(path):
            found[path] = 0 if added == "-" else int(added) + int(removed)
    new: list[str] = []
    ignored: list[str] = []
    if tip is None:
        new = nul_fields(
            git(
                folder,
                "ls-files",
                "-z",
                "--others",
                "--exclude-standard",
                "--",
                *pathspecs,
            )
        )
        for path in new:
            if not path.endswith("/"):
                paths.append(path)
                if TEST_FILE.search(path):
                    tests = True
                if tried_by_name(path):
                    tried.append(path)
            if not counted(path):
                continue
            if path.endswith(
                "/"
            ):  # git lists a repository inside this one so, and not its files
                raise Unmeasured(
                    f"{path.rstrip('/')} is another repository: give it its own --repo"
                )
            found[path] = new_file_lines(folder, path)
        if pathspecs:  # a prompt that git ignores still counts (`reader_kinds`)
            ignored = ignored_paths(folder, pathspecs)
    top = min(found, key=lambda path: (-found[path], path), default="")
    return Size(
        bool(found),
        sum(found.values()),
        top,
        found.get(top, 0),
        bool(rows or new),
        paths,
        tried,
        tests,
        ignored,
    )


# --- who gets a second reader -------------------------------------------------------------------
# The one list of "The fresh reader" on the first page of `post-task-review`, as far as a name or the
# size shows it. What a change does outranks it there and only adds: a reader this list asks for stays
# owed, and the page asks for one that no name shows (personal data has no name at all).

READER_LINES = 100  # lines outside tests above which a small task owes a reader (effort-weights.md)
OWED_FULL = "Owed: the full closing review"
AGENT_TEXT = "text that agents follow"
STORED_DATA = "a change of already stored data"
CHECK_SETTINGS = "settings of a check"
_SCRIPT_FILE = r"\.(py|sh|bash|ps1|js|mjs|ts|rb|go|sql)$"
# The start of a path, and its folders unless one holds a test's data.
_NO_TEST_DATA = r"^(?!(.*/)?(fixtures?|__snapshots__|testdata)/)(.*/)?"
# Each kind with its pattern, in the order of the list: the first kind found is the one printed.
# A word also ends where a small letter meets a capital (`word_ends`), and starts after a dot.
READER_KINDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "sign-in or permissions",
        re.compile(
            r"(^|[/_.-])(o?auth2?|authn|authz|authenticat(e|ion|or)|authori[sz](e|ation|er)|log[-_]?in|logout"
            r"|sign[-_]?(in|up|out|on)|passwords?|passkeys?|jwt|sso|permissions?|roles?)([/_.-]|$)",
            re.I,
        ),
    ),
    ("secrets", re.compile(r"(^|/)\.env|secret|credential", re.I)),
    (
        "money",
        re.compile(
            r"(^|[/_.-])(payments?|billing|invoices?|checkout|pricing)([/_.-]|$)", re.I
        ),
    ),
    ("deletion", re.compile(r"(^|[/_-])(delete|purge)[^/]*" + _SCRIPT_FILE, re.I)),
    (
        STORED_DATA,
        re.compile(
            r"(^|/)(migrations?|alembic/versions|db/(migrate|changelog))/|(^|[/_-])migrate[^/]*"
            + _SCRIPT_FILE,
            re.I,
        ),
    ),
    (
        AGENT_TEXT,
        re.compile(
            r"(^|/)(AGENTS|CLAUDE)(\.[^/]+)?\.md$|(^|/)SKILL\.md$|(^|/)skills/.*\.md$"
            r"|(^|/)\.claude/.*\.md$"
            r"|(^|/)\.ai/(review-rules\.md$|templates/)"
            r"|(^|/)((REVIEW|GEMINI)\.md|\.coderabbit\.yaml|\.cursorrules|\.cursor/BUGBOT\.md)$"
            r"|(^|/)\.cursor/rules/"
        ),
    ),
    (
        "hooks",
        re.compile(
            r"(^|/)\.?(git)?hooks?/|(^|/)\.husky/|(^|/)(hooks\.json|\.pre-commit-config\.ya?ml)$"
            r"|(^|/)\.claude/settings[^/]*\.json$"
        ),
    ),
    (
        "pipeline and deploy",
        re.compile(
            r"^\.(github|circleci|gitlab/ci)/|(^|/)(Dockerfile[^/]*|[^/]*\.Dockerfile|docker-compose[^/]*"
            r"|compose(\.[^/]+)?\.ya?ml|cloudbuild[^/]*\.ya?ml|\.gitlab-ci\.ya?ml|azure-pipelines[^/]*\.ya?ml"
            r"|Jenkinsfile(\.[^/]+)?|serverless\.ya?ml|fly\.toml|deploy[^/]*\.(sh|bash|ps1)|[^/]*\.tf(vars)?)$"
            r"|(^|/)(deploy|infra|terraform|k8s|helm|\.?azure-pipelines)/",
            re.I,
        ),
    ),
    (
        "dependency files",
        re.compile(
            r"(^|/)(pyproject\.toml|package\.json|requirements[^/]*\.txt|requirements/[^/]*\.txt"
            r"|go\.mod|Cargo\.toml|[^/]*\.csproj|pom\.xml|(build|settings)\.gradle(\.kts)?"
            r"|composer\.json|Gemfile|Pipfile|setup\.(py|cfg))$"
            r"|(^|/)(uv|poetry|Pipfile|Cargo|composer|Gemfile|bun)\.lock$"
            r"|(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|go\.sum|bun\.lockb)$"
            r"|(^|/)(\.npmrc|pnpm-workspace\.yaml|\.yarnrc\.yml|bunfig\.toml|uv\.toml|pip\.conf|renovate\.json)$"
        ),
    ),
    # A folder's bare name is a changed path where the folder is a link or a repository of its own.
    (
        "what starts by itself",
        re.compile(
            r"(^|/)(\.mcp\.json|\.codex/config\.toml|\.(cursor|vscode)/mcp\.json|\.vscode/tasks\.json"
            r"|\.gemini/settings\.json|\.(claude|codex|cursor|gemini|vscode))$"
        ),
    ),
    (
        CHECK_SETTINGS,
        re.compile(
            _NO_TEST_DATA
            + r"(\.?pytest\.(ini|toml)|tox\.ini|\.coveragerc|(jest|vitest|playwright)[^/]*\.config\.\w+"
            r"|\.?(ruff\.toml|mypy\.ini)|tsconfig[^/]*\.json|\.eslintrc[^/]*|\.eslintignore"
            r"|eslint\.config\.\w+|\.golangci\.(ya?ml|toml|json)|\.(semgrep|gitleaks|trivy)ignore"
            r"|\.gitattributes)$"  # a mark there takes a file's lines out of every diff and of the size
        ),
    ),
)
# A test file owes nothing for itself, but its place or name can still make it a secrets file, a
# migration, a hook, a pipeline or a dependency file (`docker-compose.test.yml`,
# `requirements_test.txt`), the settings of a check (`tsconfig.spec.json`), or a prompt
# (`in_prompt_folder`). The words of sign-in, money and deletion, and the names of text that agents
# follow, are what a test checks or holds: not tried.
_KIND = dict(READER_KINDS)
TEST_KINDS: dict[str, re.Pattern[str]] = {
    "secrets": re.compile(r"(^|/)\.env", re.I),
    STORED_DATA: re.compile(
        r"(^|/)(migrations?|alembic/versions|db/(migrate|changelog))/", re.I
    ),
    "hooks": _KIND["hooks"],
    "pipeline and deploy": _KIND["pipeline and deploy"],
    "dependency files": _KIND["dependency files"],
    CHECK_SETTINGS: _KIND[CHECK_SETTINGS],
}
# A test file whose lines do not count, and it decides which tests run and what they see.
CONFTEST = re.compile(_NO_TEST_DATA + r"conftest\.py$")
# A React hook is no hook of git or of a host, and a page or a picture changes no stored data.
REACT_HOOK = re.compile(r"(^|/)use[A-Z][^/]*\.(ts|tsx|js|jsx)$")
PAGE_OR_PICTURE = re.compile(r"\.(md|rst|png|jpe?g|gif|svg|webp)$", re.I)
PROMPT_LINE = re.compile(r"\s*(?:[-*+]\s+)?(\*\*|__)?Prompt folders:(?(1)\1)(.*)")
FENCE = re.compile(r"\s*(`{3,}|~{3,})")


def word_ends(path: str) -> str:
    """`path` with a dash where a word ends inside a name: `AuthController` gives
    `Auth-Controller`, `SSOLogin` gives `SSO-Login`."""
    path = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", path)
    return re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1-\2", path)


def unfenced_lines(lines: Iterable[str]) -> Iterator[str]:
    """The lines outside fenced code blocks, the markers left out: a block opens at three or more
    backquotes or tildes and closes only at a marker of the same sign that is at least as long, so
    a shorter one or one of the other sign inside it is a line of the block. The reader's report is
    read by the same rule (`close_state.unfenced`)."""
    for _, line in unfenced_numbered(lines):
        yield line


def unfenced_numbered(lines: Iterable[str]) -> Iterator[tuple[int, str]]:
    """`unfenced_lines`, each line with its index in `lines`."""
    fence = ""
    for number, line in enumerate(lines):
        opened = FENCE.match(line)
        if opened is None:
            if not fence:
                yield number, line
            continue
        mark = opened[1]
        if not fence:
            fence = mark
        elif mark[0] == fence[0] and len(mark) >= len(fence):
            fence = ""


def prompt_folders(top: Path) -> list[str]:
    """The folders that the lines `Prompt folders: <folder>/, <folder>/` of the `AGENTS.md` at
    `top` name, from the top of the repository: anywhere outside a fenced code block, with a list
    marker, backquotes and a bold label allowed, several lines read together. None without the file; a file
    that is there and cannot be read cannot be measured."""
    try:
        lines = (
            (top / "AGENTS.md")
            .read_text(encoding="utf-8", errors="replace")
            .splitlines()
        )
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError as exc:
        raise Unmeasured(f"{top / 'AGENTS.md'} cannot be read: {exc.strerror}") from exc
    folders: list[str] = []
    for line in unfenced_lines(lines):
        named = PROMPT_LINE.fullmatch(line.replace("`", ""))
        if named is None:
            continue
        for each in named[2].split(","):
            folder = each.strip().removeprefix("./").strip("/")
            if folder and folder != ".":
                folders.append(folder)
    return list(dict.fromkeys(folders))


def in_prompt_folder(path: str, folders: Sequence[str]) -> bool:
    """Whether `path` lies in one of `folders`; a folder that git lists as `dir/` lies there
    when it holds one."""
    for folder in folders:
        if path.startswith(f"{folder}/") or path == folder:
            return True
        if path.endswith("/") and f"{folder}/".startswith(path):
            return True
    return False


def tried_by_name(path: str) -> bool:
    """Whether the list is tried on a changed `path`: on all but a test in a test folder, and there on
    `conftest.py` alone."""
    in_a_test_folder = TEST_FILE.search(path) and TEST_FOLDER.search(path)
    return not in_a_test_folder or CONFTEST.search(path) is not None


def reader_kind(path: str, prompts: Sequence[str] = ()) -> str | None:
    """The first kind of the list that `path` is by its name, or that its prompt folder makes it;
    None for none. A test file is tried on `TEST_KINDS` only; a test in a test folder
    (`tried_by_name`) and a version line are left out before (`measure`)."""
    if CONFTEST.search(path):  # whatever the folders above it are called
        return CHECK_SETTINGS
    split = word_ends(path)
    test = TEST_FILE.search(path) is not None
    for kind, pattern in READER_KINDS:
        if kind == "hooks" and REACT_HOOK.search(path):
            continue
        if kind == STORED_DATA and PAGE_OR_PICTURE.search(path):
            continue
        tried = TEST_KINDS.get(kind) if test else pattern
        if tried is not None and (tried.search(split) or tried.search(path)):
            return kind
        if kind == AGENT_TEXT and in_prompt_folder(path, prompts):
            return kind
    return None


def reader_kinds(
    size: Size, prompts: Sequence[str] = (), named: Sequence[str] = ()
) -> list[tuple[str, str]]:
    """Each kind with its path that the paths of `size` show: every changed path but a test in a test
    folder (`tried_by_name`) and a settings file that changed only its version line, counted or not; and what
    git ignores, which git cannot measure: a path that a task path (`named`) names itself, such as
    `.env` or `.claude/settings.local.json`, tried on the whole list, and a prompt. Other ignored
    files in a named folder are tried on the prompt folders only, so that `--paths .` does not owe
    a reader for every `.env` that lies there untouched."""
    found = [
        (kind, path) for path in size.tried if (kind := reader_kind(path, prompts))
    ]
    deepest = [  # git can list a folder and one inside it: the inner one says more
        path
        for path in size.ignored
        if not any(other != path and other.startswith(path) for other in size.ignored)
    ]
    whole = [path.strip("/") for path in named]
    order = [kind for kind, _ in READER_KINDS]
    for path in deepest:
        # Git lists a folder that it ignores whole as `dir/`; the kind is printed with git's name,
        # which the age of the report looks up, and found by the task paths it is or holds.
        inner = [
            each
            for each in whole
            if each == path.rstrip("/")
            or (path.endswith("/") and each.startswith(path))
        ]
        kinds = [kind for each in inner if (kind := reader_kind(each, prompts))]
        if not kinds and in_prompt_folder(path, prompts):
            kinds = [AGENT_TEXT]
        if kinds:
            found.append((min(kinds, key=order.index), path))
    return found


def owed_reason(
    kinds: Sequence[tuple[str, str]], lines: int, tests_only: bool
) -> str | None:
    """Why a small task owes a reader by names and size, as the brackets of `Reader: owed (…)`
    give it: the first kind of the list with its first path, the lines from 101 on, or `only
    tests`; None when nothing on the list is there."""
    order = [kind for kind, _ in READER_KINDS]
    if kinds:
        kind, path = min(kinds, key=lambda each: (order.index(each[0]), each[1]))
        return f"{kind}: {path}"
    if lines > READER_LINES:
        return f"{lines} lines"
    return "only tests" if tests_only else None


# --- the settings of a project at the close ------------------------------------------------------
# `close_state.py --finished` asks here what the team's and the person's settings add: they only
# add to the list above, never take a reader away. See the page `references/settings.md` of the
# `kit-setup` skill.

# --- kit settings: begin (the same text in each file that has it; tests/test_settings.py)
SETTINGS = {  # each setting, and what it takes
    "small-tasks": '"short", "reader" or "full"',
    "risk-paths": "a list of paths",
    "locked": 'a list of names such as ["small-tasks"]',
    "remind-lessons": 'a whole number or "off"',
    "remind-retrospective": 'a whole number of days or "off"',
    "close-steps": 'when = ["<path>"] and do = "<one line>"',
}
SETTINGS_PERSON = ("small-tasks", "remind-lessons", "remind-retrospective")


class KitSettings(NamedTuple):
    """The lines that can be used, and the others in words."""

    team: dict[str, Any]
    person: dict[str, Any]
    problems: list[str]
    unsure: bool  # a line of the team's file cannot be used: its wish is not known

    def value(self, name: str, kit: Any = None) -> tuple[Any, str]:
        """The value that counts, and whose it is. `kit` is the kit's own."""
        if self.unsure and name == "small-tasks":
            return "full", "the team's file has a mistake"
        locked = self.unsure or name in self.team.get("locked", ())
        if name in self.person and not locked:
            return self.person[name], "yours"
        if name in self.team:
            return self.team[name], "the team's"
        return kit, "the kit's own"


def settings_match(path: str, pattern: str) -> bool:
    """`*` is any text; without one: that file, or all that is below that folder. The parts
    between the stars are looked for from the left, each once, so that no pattern can make the
    match take longer than one pass over the path."""
    path = path.lower()
    pattern = pattern.strip().removeprefix("./").strip("/").lower()
    if "*" not in pattern:
        return f"{path}/".startswith(f"{pattern}/")
    first, *middle, last = pattern.replace("**/", "*").split("*")
    end = len(path) - len(last)
    if end < len(first) or not path.startswith(first) or not path.endswith(last):
        return False
    at = len(first)
    for part in middle:
        found = path.find(part, at, end)
        if found < 0:
            return False
        at = found + len(part)
    return True


def _settings_fit(name: str, value: object) -> bool:
    if name == "small-tasks":
        return value in ("short", "reader", "full")
    if name.startswith("remind-"):
        return value == "off" or (type(value) is int and value >= 0)
    some = cast("list[object]", value) if isinstance(value, list) else [""]
    if name == "locked":
        return all(one in SETTINGS_PERSON for one in some)
    if name == "close-steps":
        return all(map(_settings_step, some))
    return all(isinstance(one, str) and one.strip("./ ") != "" for one in some)


def _settings_step(step: object) -> bool:
    fields = cast("dict[str, object]", step) if isinstance(step, dict) else {}
    do = fields.get("do")
    if not isinstance(do, str) or not do.isprintable() or not do.strip():
        return False
    return _settings_fit("risk-paths", fields.get("when"))


def _settings_read(
    path: str, shown: str, names: Iterable[str], problems: list[str], link: bool = True
) -> dict[str, Any]:
    """The lines below `[settings]` that can be used; the others go into `problems`. Only a regular
    file is read, opened without waiting, so that a named pipe or a device never holds a script;
    with `link=False` a link is refused too. The text is UTF-8 without a byte-order mark, as the
    commands of a team project read it."""
    if not os.path.lexists(path):
        return {}
    if not link and os.path.islink(path):
        problems.append(f"{shown}: is a link; only the file itself is read")
        return {}
    try:
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        with open(os.open(path, flags), "rb") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise OSError(0, "not a regular file")
            text = file.read().decode("utf-8")
        whole = tomllib.loads(text)
    except (OSError, ValueError, RecursionError) as error:
        problems.append(f"{shown}: {getattr(error, 'strerror', None) or error}")
        return {}

    def refuse(name: str, why: str) -> None:
        # The line of the key: a table's head, a key, or a key of an inline table, never a value.
        key = rf"{re.escape(name)}['\"]?\s*"
        found = (
            rf"\s*\[+\s*['\"]?(settings\.)?{key}[\].]"
            rf"|\s*['\"]?(settings\.)?{key}[=.]"
            rf"|.*[{{,]\s*['\"]?{key}[=.]"
        )
        lines = enumerate(text.split("\n"), 1)
        at = next((n for n, one in lines if re.match(found, one)), "?")
        problems.append(f"{shown}, line {at}: {name!r:.40} {why}")

    found = whole.pop("settings", {})
    table = (
        cast("dict[str, Any]", found) if isinstance(found, dict) else {"settings": 0}
    )
    for name in whole:
        if name not in ("release", "packs", "docs-home"):
            refuse(name, "is not known here")
    good: dict[str, Any] = {}
    for name, value in table.items():
        if name not in names:
            refuse(name, "is not known here")
        elif not _settings_fit(name, value):
            refuse(name, f"takes {SETTINGS[name]}")
        else:
            good[name] = value
    for step in good.get("close-steps", ()):
        for name in sorted(step.keys() - {"when", "do"}):
            refuse(name, "is not known here")
    return good


def load_settings(kit_project: str) -> KitSettings:
    """Both files, read anew at each call. It does not raise for what a file holds."""
    problems: list[str] = []
    shown, own = ".ai/team-kit.toml", "~/.lemmi-ai-kit.toml"
    # A link's target can change where git sees no change of the team's file: refused.
    team = _settings_read(f"{kit_project}/{shown}", shown, SETTINGS, problems, False)
    unsure = bool(problems)
    person = _settings_read(os.path.expanduser(own), own, SETTINGS_PERSON, problems)
    return KitSettings(team, person, problems, unsure)


# --- kit settings: end


def settings_at_close(
    kit_project: str, changed: list[str], shown_as: str = ""
) -> tuple[list[str], str]:
    """For one repository: the lines to print, and why a setting owes a reader, or "". `changed`
    holds its changed files from its top; `shown_as` goes before a path in the reason, as the
    closing lines name the repository."""
    settings = load_settings(kit_project)
    at = f"Setting ({os.path.basename(kit_project)}):"
    lines = [f"{at} does not count: {problem}" for problem in settings.problems]
    value, whose = settings.value("small-tasks", "short")
    team = settings.team.get("small-tasks", "short")
    if value == "full":
        lines.append(f"{at} small-tasks = full ({whose}). {OWED_FULL}")
    elif value != team and team != "short":
        lines.append(
            f"{at} small-tasks = {value} ({whose}; the team's file says {team})"
        )
    # Who changes the team's file can take a check away, so that file always owes a reader.
    rows = [("the team's settings", "*.ai/team-kit.toml")]
    rows += [("risk-paths", one) for one in settings.team.get("risk-paths", ())]
    for why, pattern in rows:
        for path in changed:
            if settings_match(path, pattern):
                return lines, f"{why}: {shown_as}{path}"
    return lines, "" if value == "short" else f"small-tasks = {value}, {whose}"


def project_steps(
    kit_project: str, changed: list[str], shown_as: str = ""
) -> list[str]:
    """The project's own sentences (`close-steps` of the team's file) for these files, one line
    for each step that a changed file matches. Nothing is started here. `shown_as` goes before
    the path, as the closing lines name the repository."""
    lines: list[str] = []
    for step in load_settings(kit_project).team.get("close-steps", ()):
        hit = [
            path
            for path in changed
            if any(settings_match(path, one) for one in step["when"])
        ]
        if hit:
            more = f" and {len(hit) - 1} more" if len(hit) > 1 else ""
            lines.append(
                f"Project step ({shown_as}{hit[0]}{more}): {step['do']} Say what came of it."
            )
    return lines


TEAM_FILES = ":(glob)**/.ai/team-kit.toml"


def team_file_changes(folder: Path, base: str) -> list[str]:
    """Each team's file (`.ai/team-kit.toml`) of the repository `folder` that differs from `base`,
    committed or not, taken away, or new and not ignored, from its top. Who changes one can take a
    check away, so the close looks for it whatever the task paths name. With a start record older
    than a change that others merged, that change counts too."""
    # `base` is the size's own base, never the merge base of HEAD and the default branch: for work
    # committed on the default branch and pushed, that merge base is HEAD, and a lowered value
    # would not be seen.
    found = nul_fields(
        git(folder, "diff", "--name-only", "-z", "--no-renames", base, "--", TEAM_FILES)
    )
    found += nul_fields(
        git(
            folder, "ls-files", "-z", "--others", "--exclude-standard", "--", TEAM_FILES
        )
    )
    return list(dict.fromkeys(found))


def uncommitted_team_file_changes(folder: Path) -> list[str]:
    """Each team's file of the repository `folder` that is not as committed, taken away, or new and
    not ignored, from its top: what can still be told where the base is not known."""
    options = ("--porcelain", "-z", "--no-renames", "--untracked-files=all")
    found = nul_fields(git(folder, "status", *options, "--", TEAM_FILES))
    return [entry[3:] for entry in found]


def kit_team_file_changes(project: Path) -> list[str]:
    """The team's file of a kit project that no measured place holds (a team project in its own
    repository), when it differs: uncommitted, new and not ignored, or committed since HEAD left
    the default branch, when git can tell where. Raises Unmeasured when git cannot read it."""
    shown = ".ai/team-kit.toml"
    found = nul_fields(
        git(
            project, "status", "--porcelain", "-z", "--untracked-files=all", "--", shown
        )
    )
    try:
        branch = default_branch_ref(project)
        fork = text(git(project, "merge-base", "HEAD", branch)).strip()
    except Unmeasured:
        # No known default branch, or no commit shared with it, as in a shallow clone: only what
        # is not committed can be told.
        return [shown] if found else []
    found += nul_fields(
        git(project, "diff", "--name-only", "-z", "--no-renames", fork, "--", shown)
    )
    return [shown] if found else []


def default_branch_ref(folder: Path) -> str:
    """The remote-tracking ref that `refs/remotes/origin/HEAD` names, never guessed."""
    named = text(
        git(folder, "for-each-ref", "--format=%(symref)", "refs/remotes/origin/HEAD")
    ).strip()
    if not named.startswith("refs/remotes/origin/"):
        raise Unmeasured(f"the default branch of origin is not known; {GIVE_BASE}")
    return named


def commit_of(folder: Path, word: str) -> str:
    """The commit `word` names; a word that starts with `-` would be read as an option."""
    try:
        if word.startswith("-"):
            raise Unmeasured(word)
        return text(
            git(folder, "rev-parse", "--verify", "--quiet", f"{word}^{{commit}}")
        ).strip()
    except Unmeasured as exc:
        raise Unmeasured(f"git knows no commit {word}") from exc


def main_worktree(folder: Path) -> Path | None:
    """The main worktree of the repository `folder` is in; None for a folder git does not read, a
    bare repository and a submodule, whose git folder is not named `.git`."""
    try:
        common = Path(common_dir(folder))
    except Unmeasured:
        return None
    return common.parent if common.name == ".git" else None


def record_places(folder: Path, slug: str, elsewhere: Sequence[Path]) -> list[Path]:
    """Where section 3 of effort-weights.md puts the task's start record for `folder`: the main
    worktree of its repository; else that of each folder in `elsewhere` (another repository of
    the task, where `start --repo` ran, and the kit project, where a listed service with no `.ai/`
    keeps it), there also in a folder named for this repository."""
    own = main_worktree(folder)
    names = list(dict.fromkeys(each.name for each in (folder, own) if each is not None))
    places = [] if own is None else [own.joinpath(*RECORD_DIR, f"{slug}.json")]
    for other in elsewhere:
        for top in dict.fromkeys(
            each for each in (main_worktree(other), other) if each is not None
        ):
            places.append(top.joinpath(*RECORD_DIR, f"{slug}.json"))
            places += [
                top.joinpath(*RECORD_DIR, name, f"{slug}.json") for name in names
            ]
    return list(dict.fromkeys(places))


def started_at(
    folder: Path, slug: str, elsewhere: Sequence[Path] = (), fork: str = ""
) -> str | None:
    """The HEAD of this worktree in the first start record of the task that names it, looked for
    where `record_places` says; None where no record names it. Raises Unmeasured for a record that
    is there and cannot be read, and for one that holds this repository but not this worktree (one
    added since the start) when work can be missing: `fork`, where the branch left the default
    branch, is neither a commit the record holds nor an ancestor of one, so the start it holds would
    be dropped without a word. Other folders a record names need not exist any more."""
    here = real(folder)
    common: str | None = None
    held = False
    without: Path | None = None
    for place in record_places(folder, slug, elsewhere):
        try:
            place.stat()
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            raise Unmeasured(
                f"the record {place} cannot be read ({exc.strerror})"
            ) from exc
        for repo in load(place, slug, folders_exist=False).repos:
            for path, head in repo.trees:
                if real(path) != here:
                    continue
                if head is not None:
                    return head
                held = True  # this worktree had no commit at the start
            if without is None and not held:
                common = common if common is not None else real(common_dir(folder))
                if repo.common == common and not any(
                    holds(folder, fork, each)
                    for each in {*repo.refs.values(), *(h for _, h in repo.trees if h)}
                ):
                    without = place
    if without is not None and not held:
        raise Unmeasured(
            f"the start record {without} does not hold this worktree; {GIVE_BASE}"
        )
    return None


def holds(folder: Path, older: str, newer: str) -> bool:
    """Whether `newer` holds the commit `older`; false for a commit that is gone."""
    try:
        return text(git(folder, "merge-base", older, newer)).strip() == older
    except Unmeasured:
        return False


def size_base(
    folder: Path, given: str | None, slug: str, elsewhere: Sequence[Path] = ()
) -> tuple[str, str]:
    """The commit the size is measured from, and the name of what it is compared with: `--base`;
    else where HEAD left the default branch, or the commit of the task's start record (looked for
    in `folder` and `elsewhere`, see `record_places`) when that is older on the same line (an
    ancestor), so that the task's work already on the default branch counts, and so do others'
    changes in the same paths since the start."""
    if given is not None:
        return commit_of(folder, given), "given by hand"
    branch = default_branch_ref(folder)
    fork = text(git(folder, "merge-base", "HEAD", branch)).strip()
    start = started_at(folder, slug, elsewhere, fork)
    if start is not None and start != fork:
        try:
            older = text(git(folder, "merge-base", start, fork)).strip() == start
        except (
            Unmeasured
        ):  # the recorded commit is gone, or shares no history with the branch
            older = False
        fork = start if older else fork
    return fork, branch.removeprefix("refs/remotes/")


class _Parser(argparse.ArgumentParser):
    """An argument error is a could-not-measure, not a usage exit with no weight line."""

    def error(self, message: str) -> NoReturn:
        raise Unmeasured(f"bad arguments: {message}")


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the last value
    silently, so a second --slug would weigh the stop by the record of another task."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} is given twice")
        setattr(namespace, self.dest, values)


def main(argv: list[str] | None = None) -> int:
    words = sys.argv[1:] if argv is None else argv
    command = words[0] if words else ""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    try:
        parser = _Parser(
            description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
        )
        commands = parser.add_subparsers(
            dest="command", required=True, parser_class=_Parser
        )
        for name in ("start", "check"):
            sub = commands.add_parser(name)
            sub.add_argument(
                "--slug", action=_Once, required=True, help="the task's slug"
            )
            sub.add_argument(
                "--record",
                action=_Once,
                help="the record file, where the default place does not hold",
            )
            if name == "start":
                sub.add_argument(
                    "--repo",
                    action="append",
                    help="another repository's top folder (this one is always recorded)",
                )
                sub.add_argument(
                    "--workspace",
                    action="append",
                    help="a folder with no commit of its own",
                )
                sub.add_argument(
                    "--force",
                    action="store_true",
                    help="replace a record that shows no change since its start",
                )
        args = parser.parse_args(words)
        return start(args) if args.command == "start" else check(args)
    except Unmeasured as exc:
        _refuse(command, str(exc))
    except Exception as exc:  # noqa: BLE001 - every error is a cannot-measure, never a crash
        _refuse(command, f"{type(exc).__name__}: {exc}")
    return 2


def _refuse(command: str, reason: str) -> None:
    if command == "start":
        print(f"review_weight: could not record the start: {reason}", file=sys.stderr)
    else:
        print(f"Close weight: full - could not measure: {reason}")


if __name__ == "__main__":
    sys.exit(main())
