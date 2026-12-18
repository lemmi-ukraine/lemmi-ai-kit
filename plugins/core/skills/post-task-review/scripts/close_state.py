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
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/close_state.py" --slug <task slug> --paths <path> [<path> ...]
        [--running "<work you started that still runs>"] [--no-fetch]

`--paths` are the task's own files, relative to the repository root. The script prints one line in
the form the hand-off lint reads:

    Safe to close: yes - <notes>
    Safe to close: no - <reasons>; <notes>

It is `no` when a task path has uncommitted changes, or when the session declares work it started
that still runs (`--running`, repeatable): its own background jobs and agents, which no command here
can see. Notes, never a `no`: the commits not yet pushed, checked after a `git fetch` with prompts off
and a 30-second limit (a fetch that fails or times out says the push state is unknown), and the
task's lessons. The operator pushes, and may keep the lessons uncommitted, so neither is a reason to
keep a session open. A file outside `--paths`, such as another session's work in a shared checkout,
is not the task's and does not count.

So no lessons path is a task path, and a session need not pass one. A lessons path is the legacy
buffer `.ai/learnings.md`, the store `.ai/learnings/` or a path in it, read from the root:
`./.ai/learnings.md` is the buffer, while `docs/.ai/learnings.md` and `.ai/learnings-old.md` are
task paths. One passed in `--paths` is left out before git is asked, so it is never named as
uncommitted, and one that matches nothing is no refusal; a folder passed whole, such as `.ai` or
`.`, is measured without the lessons in it. The lessons note counts what they hold, and the line
adds no note of its own for them: the lessons note already names both places. In the 2026-12-15
retrospective 213 of 281 runs passed the legacy buffer, and 98 of 115 `no` lines named it.

THE LESSONS NOTE
----------------
"N lesson(s) for <slug> in .ai/learnings.md and .ai/learnings/" counts the entries of the legacy
buffer `.ai/learnings.md` whose Context opens with the slug, and every entry of the task's own store
files, `.ai/learnings/<slug>.md` and every `.ai/learnings/<slug>--<n>.md`, whatever `n`. An entry
is a `### [` heading outside a fenced block; a `### ` heading without `[` is not one. Each file is
read as the lint reads it: one leading byte order mark dropped, a CRLF and a lone CR each the end
of a line, then a line ends at the newline alone, so a line separator or a form feed inside a line
ends nothing. Only those files are read, so another task's file that cannot be read leaves the
count a number. A session with no task passes its file's stem, `<YYYY-MM-DD>-<topic>`, as `--slug`.

When the legacy buffer or one of the task's files cannot be read (an `OSError`, a folder where the
file should be, or a symbolic link that names nothing), or `.ai/learnings/` cannot be listed, is a
file or is a link that names nothing, the note says "lesson count for <slug> unknown: <what could
not be read>" and gives no number: a store that could not be read is never reported as empty. A
missing legacy buffer, folder or task file holds no lesson. A file standing at `.ai` itself is a
store that cannot be read, as the lint reads it: reading the legacy buffer under it raises
`NotADirectoryError`, which is never a missing file.

It reads the files of the checkout it runs in: a build clone holds the task's commits but not the
session's lessons, so run it where the session wrote them (with --paths) and read a clone only for
the push state. 0 lessons after a task that recorded some is a wrong-folder signal.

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
import errno
import ntpath
import os
import posixpath
import re
import stat
import subprocess
import sys
from pathlib import Path

FETCH_SECONDS = 30
LEGACY = ".ai/learnings.md"
STORE = ".ai/learnings"
# Leave every lessons file out of a task path given as a folder, such as `.ai` or `.`. Only ever
# added beside a task path: a pathspec of excludes alone would make git status read the whole tree.
LESSONS_EXCLUDED = (f":(exclude){LEGACY}", f":(exclude){STORE}")
# The lint's fence: one toggle per marker line, the markers themselves inside (checks.FENCE_RE).
FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
ENTRY_HEAD = "### ["
TEAM_USAGE = (".ai", "team-usage")
TEAM_STATUS_SECONDS = 30


class Unmeasured(Exception):
    """Raised when git cannot answer: the line would be a guess, so nothing is printed."""


class Unreadable(Exception):
    """A lessons file or the store folder that cannot be read: the count is unknown, never 0."""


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


def git(root: Path, *args: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    """Run git with prompts off, so a fetch that needs credentials fails instead of waiting."""
    try:
        return subprocess.run(
            [find_program("git"), *args],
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


def is_lessons_path(root: Path, path: str) -> bool:
    """Whether a task path names the legacy buffer, the store folder or a path in it, read from
    the root after `.` and `..` are resolved in the text: `./.ai/learnings.md` is the buffer, and
    `docs/.ai/learnings.md`, `.ai/learnings-old.md` and a path outside the root are not."""
    try:
        parts = Path(os.path.normpath(root / path)).relative_to(root).parts
    except ValueError:
        return False
    return parts == tuple(LEGACY.split("/")) or parts[:2] == tuple(STORE.split("/"))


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


def entries(text: str) -> list[list[str]]:
    """Each entry's unfenced lines, its heading first.

    A `### [` heading outside a fenced block opens an entry; any other unfenced `## ` or `### `
    heading closes it and opens none, so a `### ` heading without `[` is not an entry (G-5).
    Lines are the store's one line model, the lint's: a CRLF and a lone CR each end a line, and
    then a line ends at the newline alone, so a line separator or a form feed inside a line ends
    nothing (`read_text` has already dropped a byte order mark)."""
    found: list[list[str]] = []
    current: list[str] | None = None
    fenced = False
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if FENCE_RE.match(line) is not None:
            fenced = not fenced
            continue
        if fenced:
            continue
        if line.startswith(("## ", "### ")):
            current = [line] if line.startswith(ENTRY_HEAD) else None
            if current is not None:
                found.append(current)
        elif current is not None:
            current.append(line)
    return found


def read_text(root: Path, relative: str, *, missing_ok: bool = False) -> str:
    """The file's text, as the lint reads it: one leading byte order mark dropped, bytes that are
    not UTF-8 replaced, and universal newlines, so a CRLF and a lone CR each end a line. Nothing
    at the path is "" when `missing_ok`: no file holds no lesson.

    Any other `OSError` raises Unreadable: a folder where the file should be, a path under a file
    at `.ai` (`NotADirectoryError`) and a symbolic link that names nothing (`lstat` sees it, and
    opening it fails), each a store that cannot be read, among them."""
    path = root / relative
    try:
        data = path.read_bytes()
    except OSError as exc:
        if missing_ok and isinstance(exc, FileNotFoundError) and not path.is_symlink():
            return ""
        why = exc.strerror or type(exc).__name__
        raise Unreadable(f"cannot read {relative} ({why})") from exc
    text = data.decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def task_files(root: Path, slug: str) -> list[str]:
    """The task's own store files, sorted by path: `<slug>.md` and every `<slug>--<n>.md`.

    A slug never holds `--`, so no other task's file opens with `<slug>--`. No folder holds no
    file; a file at `.ai/learnings`, where the folder should be, a symbolic link there that names
    nothing, a folder that cannot be listed, or a file at `.ai`, under which the folder's path
    raises `NotADirectoryError`, is a store that cannot be read, never "no store" (G-3, CH-35)."""
    folder = root / STORE
    try:
        names = os.listdir(folder) if stat.S_ISDIR(os.stat(folder).st_mode) else None
    except FileNotFoundError as exc:
        if folder.is_symlink():
            raise Unreadable(f"{STORE} is a symbolic link that names nothing") from exc
        return []
    except OSError as exc:
        why = exc.strerror or type(exc).__name__
        raise Unreadable(f"cannot list {STORE}/ ({why})") from exc
    if names is None:
        raise Unreadable(f"{STORE} is a file where the store folder should be")
    part = f"{slug}--"
    return sorted(
        f"{STORE}/{name}"
        for name in names
        if name == f"{slug}.md" or (name.startswith(part) and name.endswith(".md"))
    )


def lessons_for(root: Path, slug: str) -> int:
    """The task's lessons: the legacy buffer's entries whose Context opens with the slug, quoted
    or not, and every entry of the task's own store files. Unreadable when any of them is."""
    opens = re.compile(rf"- \*\*Context\*\*:\s*[`'\"(\[]?{re.escape(slug)}(?![\w-])")
    count = 0
    for entry in entries(read_text(root, LEGACY, missing_ok=True)):
        context = next(
            (line for line in entry if line.startswith("- **Context**:")), ""
        )
        if opens.match(context) is not None:
            count += 1
    for relative in task_files(root, slug):
        count += len(entries(read_text(root, relative)))
    return count


def lessons_note(root: Path, slug: str) -> str:
    """The lessons note; it names the store, and never gives a number it could not count."""
    try:
        count = lessons_for(root, slug)
    except Unreadable as exc:
        return f"lesson count for {slug} unknown: {exc}"
    return f"{count} lesson(s) for {slug} in {LEGACY} and {STORE}/"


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
    # The kit prints this script with `python -E`, which ignores PYTHONUTF8: text that the
    # console's character set cannot show must not stop the run.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--slug",
        required=True,
        help="the task's slug; a session with no task passes its lessons file's stem",
    )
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
    task_paths = [path for path in args.paths if not is_lessons_path(root, path)]
    missing, ignored, measurable = classify_paths(root, task_paths)
    if missing:
        raise Unmeasured(f"task path matches nothing: {', '.join(missing)}")
    dirty: list[str] = []
    if measurable:  # an empty pathspec would make `git status --` scan the whole repository
        status = git(
            root,
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            *measurable,
            *LESSONS_EXCLUDED,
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
        lessons_note(root, args.slug),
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
