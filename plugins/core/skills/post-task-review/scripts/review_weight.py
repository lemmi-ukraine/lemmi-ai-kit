#!/usr/bin/env python3
"""Say whether a stop is light or full, from what git and the file system report since the task began.

WHY THIS EXISTS
---------------
The post-task review runs in full at every completion event. A stop that changed no shipped file
(a hand-off, a gate report, a precondition stop) can close with Step 9, a checkpoint and the close
line, and leave Steps 0 to 8 for the task's close. A light mode the session chooses for itself
becomes the default, so the weight is computed here, from the task's own start record, and a
session never picks it.

USAGE
-----
At the task's start, before its first edit:

    uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/review_weight.py" start --slug <task slug>
        [--repo <dir> ...] [--workspace <dir> ...] [--record <file>] [--force]

At each stop:

    uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/review_weight.py" check --slug <task slug>
        [--record <file>]

`start` writes one record per task, in the main worktree of the current repository
(`.ai/tmp/review-starts/<slug>.json`): the time, every worktree of each repository with its HEAD,
the tip of every branch and tag and every stash entry, and the entry names of each `--workspace`
folder (a folder with no commit of its own, whose top-level files `check` compares by file time).
`check` reads the record and takes every scope from it, never from the command line. An existing
record is never replaced without `--force`.

`check` lists the offenders, one line each, then ends with one line:

    Close weight: light
    Close weight: full - <n> path(s) outside .ai/, .specs/ and tasks/ changed since <start>
    Close weight: full - could not measure: <reason>

An offender is a path outside `.ai/`, `.specs/` and `tasks/` that git status shows in a recorded
worktree (staged, unstaged, deleted, untracked, both paths of a rename), or that a commit touched
since the start on any branch, tag, stash entry or worktree HEAD that the recorded tips did not hold
(a commit on a branch no worktree has checked out counts, and so does a renamed file's old path); a
worktree of a recorded repository the record does not hold; and, in a recorded workspace folder,
an entry that is new (other than `.ai`, `.specs` and `tasks`), removed, or a regular file whose
modification or change time is after the start. Git-ignored files are outside the weight. Work done
in a separate clone, an export or on another machine is not seen at all: run the full review then.

EXIT CODES
    0  light: nothing outside the allowed paths changed. Only this status means light.
    1  full: the offenders are listed
    2  could not measure (no record, a record that does not check out, git missing, failing or slower
       than 60 seconds, a git older than the options used: `worktree list -z` needs 2.36 and
       `--path-format` 2.31, any other error): the stop runs the full review

Standard library only. Every path comes from git's NUL-separated output or from the file system.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

GIT_SECONDS = 60
VERSION = 1
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
OBJECT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
ALLOWED_PREFIXES = (".ai/", ".specs/", "tasks/")
ALLOWED_TOP_NAMES = frozenset({".ai", ".specs", "tasks"})
RECORD_DIR = (".ai", "tmp", "review-starts")


class Unmeasured(Exception):
    """Raised when the weight cannot be measured: the caller runs the full review."""


def git(folder: Path, *args: str) -> bytes:
    """Run git in `folder` with prompts off; return stdout bytes, or raise Unmeasured."""
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=folder,
            capture_output=True,
            timeout=GIT_SECONDS,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
            check=False,
        )
    except FileNotFoundError as exc:
        raise Unmeasured("git is not installed") from exc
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
    return raw.decode("utf-8", errors="replace")


def nul_fields(raw: bytes) -> list[str]:
    return [text(field) for field in raw.split(b"\0") if field]


def allowed(path: str) -> bool:
    return path.startswith(ALLOWED_PREFIXES)


def record_path(here: Path, slug: str, record: str | None) -> Path:
    """Where the slug's record lives: under the main worktree of the repository `here` is in."""
    if record is not None:
        return Path(record).resolve()
    common = text(
        git(here, "rev-parse", "--path-format=absolute", "--git-common-dir")
    ).strip()
    return Path(common).parent.joinpath(*RECORD_DIR, f"{slug}.json")


def worktrees(any_folder: Path) -> list[tuple[Path, str | None]]:
    """The repository's worktrees as (path, HEAD), skipping bare and prunable entries."""
    out: list[tuple[Path, str | None]] = []
    path: Path | None = None
    head: str | None = None
    skip = False
    for line in [
        *text(git(any_folder, "worktree", "list", "--porcelain", "-z")).split("\0"),
        "",
    ]:
        if line == "":
            if path is not None and not skip:
                out.append((path, head))
            path, head, skip = None, None, False
        elif line.startswith("worktree "):
            path = Path(line[len("worktree ") :])
        elif line.startswith("HEAD "):
            candidate = line[len("HEAD ") :]
            head = candidate if OBJECT_ID.fullmatch(candidate) else None
        elif line == "bare" or line.startswith("prunable"):
            skip = True
    return out


def tips(any_folder: Path) -> list[str]:
    """The tip of every branch and tag, and every stash entry, as object ids."""
    refs = git(
        any_folder, "for-each-ref", "--format=%(objectname)", "refs/heads", "refs/tags"
    )
    stashes = git(any_folder, "stash", "list", "--format=%H")
    return sorted(set(text(refs).split()) | set(text(stashes).split()))


def start(args: argparse.Namespace) -> int:
    if not SLUG.fullmatch(args.slug):
        raise Unmeasured("the slug must match [a-z0-9][a-z0-9-]{0,39} in full")
    here = Path.cwd()
    target = record_path(here, args.slug, args.record)
    repos: list[dict[str, object]] = []
    shown: list[str] = []
    seen: set[str] = set()
    for folder in [Path(item).resolve() for item in (args.repo or [str(here)])]:
        common = text(
            git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
        ).strip()
        if common in seen:
            continue
        seen.add(common)
        found = worktrees(folder)
        shown += [f"{path}={head}" for path, head in found]
        repos.append(
            {
                "common_dir": common,
                "worktrees": [
                    {"path": str(path), "head": head} for path, head in found
                ],
                "tips": tips(folder),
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
            os.replace(temporary, target)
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


class Start:
    """A validated start record."""

    def __init__(self, slug: str, started: str, epoch: float) -> None:
        self.slug = slug
        self.started = started
        self.epoch = epoch
        self.repos: list[tuple[Path, list[tuple[Path, str | None]], list[str]]] = []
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


def _folder(value: object, what: str) -> Path:
    if (
        not isinstance(value, str)
        or not os.path.isabs(value)
        or not os.path.isdir(value)
    ):
        raise Unmeasured(
            f"the record's {what} is not an absolute existing folder: {value!r}"
        )
    return Path(value)


def load(path: Path, slug: str) -> Start:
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
    if body.get("version") != VERSION or body.get("slug") != slug:
        raise Unmeasured(
            f"the record {path} is not a version {VERSION} record for {slug}"
        )
    started, epoch = body.get("started"), body.get("started_epoch")
    if not isinstance(started, str) or not isinstance(epoch, (int, float)):
        raise Unmeasured("the record holds no start time")
    result = Start(slug, started, float(epoch))
    for item in _items(body.get("repos"), "repos"):
        repo = _fields(item, "repo")
        _folder(repo.get("common_dir"), "repo folder")
        found: list[tuple[Path, str | None]] = []
        for entry in _items(repo.get("worktrees"), "worktrees"):
            fields = _fields(entry, "worktree")
            head = fields.get("head")
            if head is not None and not (
                isinstance(head, str) and OBJECT_ID.fullmatch(head)
            ):
                raise Unmeasured(
                    f"the record's worktree HEAD is not an object id: {head!r}"
                )
            found.append((_folder(fields.get("path"), "worktree"), head))
        if not found:
            raise Unmeasured("the record holds a repository with no worktree")
        recorded = [str(tip) for tip in _items(repo.get("tips"), "tips")]
        if not all(OBJECT_ID.fullmatch(tip) for tip in recorded):
            raise Unmeasured("the record holds a ref tip that is not an object id")
        result.repos.append((found[0][0], found, recorded))
    for item in _items(body.get("workspaces"), "workspaces"):
        fields = _fields(item, "workspace")
        names = [
            str(name) for name in _items(fields.get("entries"), "workspace entries")
        ]
        result.workspaces.append(
            (_folder(fields.get("path"), "workspace folder"), names)
        )
    if not result.repos:
        raise Unmeasured("the record holds no repository")
    return result


def status_paths(worktree: Path) -> list[str]:
    """Every path `git status` shows (both paths of a rename), from the NUL-separated form."""
    fields = text(
        git(worktree, "status", "--porcelain=v1", "-z", "--untracked-files=all")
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


def committed_paths(
    worktree: Path,
    heads: list[str],
    recorded_tips: list[str],
    recorded_heads: list[str],
) -> list[str]:
    """Paths of every commit reachable now that the recorded tips did not hold."""
    stashes = text(git(worktree, "stash", "list", "--format=%H")).split()
    command = ["log", "-z", "-m", "--name-only", "--no-renames", "--format=", *heads]
    command += [
        "--branches",
        "--tags",
        *stashes,
        "--not",
        *recorded_tips,
        *recorded_heads,
    ]
    return nul_fields(git(worktree, *command))


def workspace_offenders(folder: Path, recorded: list[str], epoch: float) -> list[str]:
    out: list[str] = []
    now = set(os.listdir(folder))
    for name in sorted(now - set(recorded) - ALLOWED_TOP_NAMES):
        out.append(f"workspace {folder}: {name} (new)")
    for name in sorted(set(recorded) - now - ALLOWED_TOP_NAMES):
        out.append(f"workspace {folder}: {name} (removed)")
    for name in sorted(now & set(recorded)):
        info = os.lstat(folder / name)
        if stat.S_ISREG(info.st_mode) and (
            info.st_mtime > epoch or info.st_ctime > epoch
        ):
            out.append(f"workspace {folder}: {name} (changed after the start)")
    return out


def check(args: argparse.Namespace) -> int:
    if not SLUG.fullmatch(args.slug):
        raise Unmeasured("the slug must match [a-z0-9][a-z0-9-]{0,39} in full")
    record = load(record_path(Path.cwd(), args.slug, args.record), args.slug)
    offenders: list[str] = []
    for first, recorded, recorded_tips in record.repos:
        now = worktrees(first)
        known = {str(path) for path, _ in recorded}
        offenders += [
            f"worktree added since the start: {path}"
            for path, _ in now
            if str(path) not in known
        ]
        for path, _ in recorded:
            offenders += [
                f"changed in {path}: {name}"
                for name in status_paths(path)
                if not allowed(name)
            ]
        heads = [head for _, head in now if head is not None]
        recorded_heads = [head for _, head in recorded if head is not None]
        offenders += [
            f"committed since the start in {first}: {name}"
            for name in committed_paths(first, heads, recorded_tips, recorded_heads)
            if not allowed(name)
        ]
    for folder, entries in record.workspaces:
        offenders += workspace_offenders(folder, entries, record.epoch)
    unique = list(dict.fromkeys(offenders))
    for line in unique:
        print(line)
    if unique:
        print(
            f"Close weight: full - {len(unique)} path(s) outside .ai/, .specs/ and tasks/ "
            f"changed since {record.started}"
        )
        return 1
    print("Close weight: light")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "check"):
        sub = commands.add_parser(name)
        sub.add_argument("--slug", required=True, help="the task's slug")
        sub.add_argument(
            "--record", help="the record file, where the default place does not hold"
        )
        if name == "start":
            sub.add_argument(
                "--repo",
                action="append",
                help="a repository to record (default: this one)",
            )
            sub.add_argument(
                "--workspace",
                action="append",
                help="a folder with no commit of its own",
            )
            sub.add_argument(
                "--force", action="store_true", help="replace an existing record"
            )
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    try:
        return start(args) if args.command == "start" else check(args)
    except Unmeasured as exc:
        _refuse(args.command, str(exc))
    except Exception as exc:  # noqa: BLE001 - every error is a cannot-measure, never a crash
        _refuse(args.command, f"{type(exc).__name__}: {exc}")
    return 2


def _refuse(command: str, reason: str) -> None:
    if command == "check":
        print(f"Close weight: full - could not measure: {reason}")
    else:
        print(f"review_weight: could not record the start: {reason}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
