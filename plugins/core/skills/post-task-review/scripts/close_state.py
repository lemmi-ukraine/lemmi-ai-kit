#!/usr/bin/env python3
"""Print the close-state line a session ends with, computed from git instead of typed.

WHY THIS EXISTS
---------------
In the 2026-11-09 to 2026-12-03 window the operator had to ask whether the work was committed, the
lessons saved or the session safe to close in 8 of 8 deep-dived sessions, and one hand-typed "ready
to close" was false: the hand-off it sat in would have had the next session redo finished work. A
line computed from the task's own paths cannot claim a commit that did not happen.

USAGE
-----
    uv run --no-project python -B "${CLAUDE_SKILL_DIR}/scripts/close_state.py" --slug <task slug> --paths <path> [<path> ...]
        [--running "<work you started that still runs>"] [--no-fetch]

`--paths` are the task's own files, relative to the repository root. The script prints one line in
the form the hand-off lint reads:

    Safe to close: yes - <notes>
    Safe to close: no - <reasons>; <notes>

It is `no` when a task path has uncommitted changes, or when the session declares work it started
that still runs (`--running`, repeatable): its own background jobs and agents, which no command here
can see. Notes, never a `no`: the commits not yet pushed, checked after a `git fetch` with prompts off
and a 30-second limit (a fetch that fails or times out says the push state is unknown), and how many
`.ai/learnings.md` entries name the slug in their Context. The operator pushes, and may keep that
buffer uncommitted, so neither is a reason to keep a session open. A file outside `--paths`, such as
another session's work in a shared checkout, is not the task's and does not count.

A path git ignores (`.specs/` and `tasks/` in this repository, by ruling) cannot be committed, and it
stays on disk when the session ends. It is named in the notes ("N task path(s) git-ignored (kept on
disk, never committed): <paths>") and does not make the line `no` by itself. Git status still runs
over it, so a staged change of an ignored path counts like any other uncommitted change.

It is `no` too while a team usage file is uncommitted: a team's sharing run writes its records as a
new file in the team repository, and a file left uncommitted never reaches the team. The script
looks for a `.ai/team-usage/` folder in the repository root, in the root's parent folder and in each
git repository directly inside either. Every file git's status lists there (untracked, changed,
staged or deleted) counts, whatever the folder's sharing setting, in the reason "N uncommitted team
usage file(s) in <folder>: <up to 3 paths>", with the folder relative to the root and the paths
relative to its repository. Git failing there, or passing its 30-second limit, is the reason "team
usage files could not be checked in <folder>", never a pass. A folder the user may not enter or
list is skipped silently, and with no team usage folder found the line is what it was before this
check.

EXIT CODES
    0  the line was printed
    2  could not measure: not a git repository, no --paths, a task path that matches nothing, git
       missing, failing or slower than its limit (nothing is printed); in a team usage folder's
       repository, git failing or passing its limit is a reason on the line instead
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

FETCH_SECONDS = 30
LEARNINGS = (".ai", "learnings.md")
TEAM_USAGE = (".ai", "team-usage")
TEAM_STATUS_SECONDS = 30


class Unmeasured(Exception):
    """Raised when git cannot answer: the line would be a guess, so nothing is printed."""


def git(root: Path, *args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    """Run git with prompts off, so a fetch that needs credentials fails instead of waiting."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
            check=False,
        )
    except FileNotFoundError as exc:
        raise Unmeasured("git is not installed") from exc


def classify_paths(
    root: Path, paths: list[str]
) -> tuple[list[str], list[str], list[str]]:
    """Split the task's paths into (unmatched, ignored, measurable).

    Unmatched: absent from disk and index. `git status -- <path>` prints nothing for a path that
    matches nothing, so a mistyped path read as clean and the line said yes (the cold read of
    2026-12-03 fired it). Ignored: present, and git ignores it (`.specs/` and `tasks/` here, by
    ruling): git can never commit it, so it is named in the notes, where it used to refuse the whole
    line. Measurable: every path that is not unmatched, ignored ones included, because git status
    still lists a staged change of an ignored path and never lists an untracked ignored file."""
    unmatched: list[str] = []
    ignored: list[str] = []
    measurable: list[str] = []
    for path in paths:
        if not (root / path).exists():
            if git(root, "ls-files", "--error-unmatch", "--", path).returncode != 0:
                unmatched.append(path)
            else:
                measurable.append(path)
        else:
            if git(root, "check-ignore", "-q", "--", path).returncode == 0:
                ignored.append(path)
            measurable.append(path)
    return unmatched, ignored, measurable


def lessons_for(root: Path, slug: str) -> int:
    """The `.ai/learnings.md` entries whose Context line opens with the slug, quoted or not."""
    path = root.joinpath(*LEARNINGS)
    if not path.is_file():
        return 0
    text = path.read_bytes().decode("utf-8", errors="replace")
    pattern = rf"^- \*\*Context\*\*:\s*[`'\"(\[]?{re.escape(slug)}(?![\w-])"
    return len(re.findall(pattern, text, flags=re.MULTILINE))


def push_note(root: Path, fetch: bool) -> str:
    """How many commits on HEAD no remote-tracking ref holds, as a note.

    Counted against every remote, not the upstream: a branch made from `origin/main` and pushed
    without `-u` still tracks `origin/main`, so a count ahead of the upstream called work the remote
    held "not pushed". With no remote at all the count is the whole history. A branch with no
    upstream that holds unpushed commits, or whose count fails, keeps the no-upstream words."""
    if fetch:
        try:
            done = git(root, "fetch", "--quiet", timeout=FETCH_SECONDS)
        except subprocess.TimeoutExpired:
            return "push state unknown (fetch timed out)"
        if done.returncode != 0:
            return "push state unknown (fetch failed)"
    upstream = git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    counted = git(root, "rev-list", "--count", "HEAD", "--not", "--remotes")
    unpushed = counted.stdout.strip() if counted.returncode == 0 else ""
    if upstream.returncode != 0 and unpushed != "0":
        branch = git(root, "branch", "--show-current").stdout.strip() or "HEAD"
        note = f"{branch} has no upstream, not pushed"
    elif not unpushed.isdigit():
        return "push state unknown (rev-list failed)"
    else:
        note = "pushed" if unpushed == "0" else f"{unpushed} commit(s) not pushed"
    # Every note above is read from the remote-tracking refs, so without a fetch each says so.
    return note if fetch else f"{note} (cached, not fetched)"


def team_folders(root: Path) -> list[tuple[str, Path]]:
    """Each folder near the repository that holds a `.ai/team-usage/`, as (label, folder).

    A team's sharing run writes into the team repository's `.ai/team-usage/`, which for a session
    run in this repository or in the folder directly above it is one of these: the root (label
    `.`), the root's parent folder (`..`), or a git repository directly inside either (`<name>`,
    `../<name>`), that is an entry holding a `.git`, a folder or the file a worktree has. Each look
    is `os.path.lexists`, which answers False inside a folder the user may not enter, where
    `Path.exists()` raises PermissionError on Python 3.11 to 3.13; listing a folder the user may
    enter but not list raises it too, and that folder's entries are skipped. Both are skipped
    silently, as the share skips them: no team folder was found there. The root, which its parent
    lists again, is looked at once."""
    parent = root.parent
    places = [(".", root), ("..", parent)]
    for prefix, folder in (("", root), ("../", parent)):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        places += [
            (prefix + name, folder / name)
            for name in names
            if os.path.lexists(os.path.join(folder, name, ".git"))
        ]
    found: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for label, place in places:
        if not os.path.lexists(place.joinpath(*TEAM_USAGE)):
            continue
        real = os.path.realpath(place)
        if real not in seen:
            seen.add(real)
            found.append((label, place))
    return found


def uncommitted_team_files(root: Path, place: Path) -> list[str] | None:
    """The files git's status lists in `place`'s team folder, or None when git cannot tell.

    Untracked files are listed one by one, and staged, changed and deleted files are listed too.
    `--no-optional-locks` keeps git from rewriting the index of a repository the task may not own.
    `-C` lets git itself fail on a folder that has gone, where a missing working directory would
    make `subprocess` raise instead. A failure or a timeout is caught here: `main` would turn a
    timeout into exit 2 with nothing printed, and cannot-measure is never a pass. The paths are
    relative to the folder's repository; git's error text, which can hold an absolute path, is
    never shown."""
    try:
        status = git(
            root,
            "-C",
            str(place),
            "--no-optional-locks",
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            "/".join(TEAM_USAGE),
            timeout=TEAM_STATUS_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return None
    if status.returncode != 0:
        return None
    return [line[3:] for line in status.stdout.splitlines() if line.strip()]


def team_reasons(root: Path) -> list[str]:
    """A reason for each team folder near the repository with a file git has not committed.

    Every such file counts, a share's leftover temporary file included, whichever run wrote it and
    whatever the folder's sharing setting: each belongs in the team repository. With no team folder
    found there is no reason, so the line is what it was before this check."""
    reasons: list[str] = []
    for label, place in team_folders(root):
        files = uncommitted_team_files(root, place)
        if files is None:
            reasons.append(f"team usage files could not be checked in {label}")
        elif files:
            shown = ", ".join(files[:3])
            reasons.append(
                f"{len(files)} uncommitted team usage file(s) in {label}: {shown}"
            )
    return reasons


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--slug", required=True, help="the task's slug")
    parser.add_argument(
        "--paths", nargs="+", required=True, help="the task's own files, repository-relative"
    )
    parser.add_argument(
        "--running",
        action="append",
        default=[],
        help="work this session started that still runs; repeat for each",
    )
    parser.add_argument("--no-fetch", action="store_true", help="skip the fetch before the push note")
    args = parser.parse_args(argv)

    try:
        return report(args)
    except (Unmeasured, subprocess.TimeoutExpired) as exc:
        print(f"close_state: could not measure: {exc}", file=sys.stderr)
        return 2


def report(args: argparse.Namespace) -> int:
    """Measure and print the line; every refusal is exit 2 with nothing on stdout."""
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise Unmeasured("not a git repository")
    root = Path(top.stdout.strip())
    missing, ignored, measurable = classify_paths(root, args.paths)
    if missing:
        raise Unmeasured(f"task path matches nothing: {', '.join(missing)}")
    dirty: list[str] = []
    if measurable:  # an empty pathspec would make `git status --` scan the whole repository
        status = git(
            root, "status", "--porcelain", "--untracked-files=all", "--", *measurable
        )
        if status.returncode != 0:
            raise Unmeasured(f"git status failed: {status.stderr.strip()}")
        dirty = [line[3:] for line in status.stdout.splitlines() if line.strip()]
    reasons: list[str] = []
    if dirty:
        shown = ", ".join(dirty[:3]) + (f" and {len(dirty) - 3} more" if len(dirty) > 3 else "")
        reasons.append(f"{len(dirty)} uncommitted task path(s): {shown}")
    reasons += [f"still running: {what}" for what in args.running]
    reasons += team_reasons(root)
    notes = [
        push_note(root, fetch=not args.no_fetch),
        f"{lessons_for(root, args.slug)} lesson(s) for {args.slug} in .ai/learnings.md",
    ]
    if ignored:
        shown = ", ".join(ignored[:3]) + (
            f" and {len(ignored) - 3} more" if len(ignored) > 3 else ""
        )
        notes.insert(
            0,
            f"{len(ignored)} task path(s) git-ignored (kept on disk, never committed): {shown}",
        )
    if reasons:
        print(f"Safe to close: no - {'; '.join(reasons)}; {'; '.join(notes)}")
    else:
        print(f"Safe to close: yes - {'; '.join(notes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
