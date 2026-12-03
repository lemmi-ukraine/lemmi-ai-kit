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
    uv run --no-project python -B close_state.py --slug <task slug> --paths <path> [<path> ...]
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

EXIT CODES
    0  the line was printed
    2  could not measure: not a git repository, git failed, or no --paths (nothing is printed)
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


def git(root: Path, *args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    """Run git with prompts off, so a fetch that needs credentials fails instead of waiting."""
    return subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        check=False,
    )


def lessons_for(root: Path, slug: str) -> int:
    """The `.ai/learnings.md` entries whose Context line starts with the slug."""
    path = root.joinpath(*LEARNINGS)
    if not path.is_file():
        return 0
    text = path.read_bytes().decode("utf-8", errors="replace")
    pattern = rf"^- \*\*Context\*\*: {re.escape(slug)}:"
    return len(re.findall(pattern, text, flags=re.MULTILINE))


def push_note(root: Path, fetch: bool) -> str:
    """How many commits the branch holds that its upstream does not, as a note."""
    if fetch:
        try:
            done = git(root, "fetch", "--quiet", timeout=FETCH_SECONDS)
        except subprocess.TimeoutExpired:
            return "push state unknown (fetch timed out)"
        if done.returncode != 0:
            return "push state unknown (fetch failed)"
    upstream = git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if upstream.returncode != 0:
        branch = git(root, "branch", "--show-current").stdout.strip() or "HEAD"
        return f"{branch} has no upstream, not pushed"
    ahead = git(root, "rev-list", "--count", "@{upstream}..HEAD").stdout.strip()
    return "pushed" if ahead in ("", "0") else f"{ahead} commit(s) not pushed"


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

    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        print("close_state: could not measure: not a git repository", file=sys.stderr)
        return 2
    root = Path(top.stdout.strip())
    status = git(root, "status", "--porcelain", "--", *args.paths)
    if status.returncode != 0:
        print(f"close_state: could not measure: git status failed: {status.stderr.strip()}",
              file=sys.stderr)
        return 2

    dirty = [line[3:] for line in status.stdout.splitlines() if line.strip()]
    reasons: list[str] = []
    if dirty:
        shown = ", ".join(dirty[:3]) + (f" and {len(dirty) - 3} more" if len(dirty) > 3 else "")
        reasons.append(f"{len(dirty)} uncommitted task path(s): {shown}")
    reasons += [f"still running: {what}" for what in args.running]
    notes = [
        push_note(root, fetch=not args.no_fetch),
        f"{lessons_for(root, args.slug)} lesson(s) for {args.slug} in .ai/learnings.md",
    ]
    if reasons:
        print(f"Safe to close: no - {'; '.join(reasons)}; {'; '.join(notes)}")
    else:
        print(f"Safe to close: yes - {'; '.join(notes)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
