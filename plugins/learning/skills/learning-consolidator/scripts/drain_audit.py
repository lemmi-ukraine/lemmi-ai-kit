r"""Drain completeness audit — did every drained learnings entry actually LAND somewhere?

Phase 5's existing verification confirms entries were REMOVED from the buffer. It cannot see the
opposite failure: an entry removed without its knowledge reaching any home. That gap is real — the
2026-07-31 drain lost 6 of 87 entries (7%) that way, including a rule the consolidation then
cross-referenced as if it existed, and manual accounting did not catch any of them.

Usage:

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/drain_audit.py" <snapshot-dir> <base-ref>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/drain_audit.py" <pre-drain-snapshot.md> <base-ref>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/drain_audit.py" --current-contents <snapshot-dir>

The pre-drain snapshot is what the restore point holds: before the first removal the operator
commits the lessons as they stand in their own commit. Lessons live in the store: the legacy
buffer `.ai/learnings.md` and the files of `.ai/learnings/`. So the snapshot is a directory: both
paths exported from the restore point with `git archive` into a new folder, which lays them out
under it as the project does. `git archive` fails on a path the commit lacks, so each of the two
is exported only when the commit holds it; and it leaves out, with no error, a path that a
committed `.gitattributes` marks `export-ignore`, so the last command checks that every file the
commit holds under the two paths reached the folder. The block runs in a subshell and stops, with
a non-zero exit, at the first command that fails: a commit that is not one, a folder that already
exists, an export that fails, a file the export left out. Each of those commands stops it on its
own (`|| exit 1`, and the check is the block's last command), because a shell ignores `set -e`
where the block runs as an `if` condition, on the left of `||` or `&&`, or inside a tool that
wraps the command it runs; `set -e` stays as a backstop. The check reads the names git lists NUL
separated (`-z`), so a name holding a quote, a backslash or a control character is read as the
folder holds it, never as git would quote it. Fill each placeholder so that it reaches the shell
quoted: <snapshot-dir>, which stands bare, with a shell-quoted path to a folder that does not
exist yet, and <restore-commit>, which the block already holds in double quotes, with the commit
id alone, or the name of the restore point's own local branch. From the project root:

    (
      set -e
      git rev-parse --verify "<restore-commit>^{commit}" >/dev/null || exit 1
      mkdir <snapshot-dir> || exit 1
      for p in .ai/learnings.md .ai/learnings; do
        if git cat-file -e "<restore-commit>:$p" 2>/dev/null; then
          git archive "<restore-commit>" -- "$p" | tar -x -f - -C <snapshot-dir> || exit 1
        fi
      done
      git ls-tree -r -z --name-only "<restore-commit>" -- .ai/learnings.md .ai/learnings |
        xargs -0 sh -c 'd=$1; shift; for f in "$@"; do test -f "$d/$f" ||
          { printf "not exported (export-ignore?): %s\n" "$f" >&2; exit 1; }; done' sh <snapshot-dir>
    )

The directory is read as every reader reads the store: `.ai/learnings.md` if present, then each
`*.md` at the top of `.ai/learnings/` but `README.md`, sorted by name. Each file is read as the
lint reads it: a byte-order mark is dropped, a CRLF and a lone CR each read as a newline
(universal newlines, as the lint's `read_text` reads a file), and lines are then split on the
newline alone, so the count and every line a row names are the lint's. An entry is a `### [`
heading outside a code fence, as
the lint reads one. A `### [` heading the fence reading hides is no entry of that count, but it is
audited for a landing as an entry is, in every snapshot file: two entries that each leave a fence
open pair their markers up and hide every heading between them. Each heading, an entry or a hidden
one, is probed on its own text, from its line to the next `### [` line, fenced or not, so an entry
that opens a fence never lands on the text of the headings it hides. Each hidden heading with no
landing is a `[FENCE?]` row with its own line and title, and the run exits 1; one that landed gets
no row, so a fenced example whose text has a home costs nothing. In a snapshot file whose fence
markers do not pair up a fence never closes, and since the lint toggles at each marker, every
later code block flips which lines read as fenced: no one marker can be named as the one left
open. So the report also lists, on a `[FENCE?]` row for that file, every `### [` heading the fence
reading hides in it, landed or not, with its line and title, and the run exits 1. A snapshot whose
every `### [` heading a fence hides holds no entry: it exits 2, after a `[FENCE?]` row for each.

In a project with only the legacy buffer the snapshot may stay one file: the buffer as committed
at the restore point, read through a scratch file. In a project with a store a snapshot of one
file exits 2, since it would leave the store's entries unaudited: the sound scan asks the base ref
whether `.ai/learnings/` held a store file, --current-contents asks the live folder. The live
folder cannot show a store that the drain emptied, so a one-file run under --current-contents
prints a note that says so. This script takes a directory or a file, not a commit, so either can
be rebuilt from the commit id whenever the audit has to be re-run. The operator's byte copy is a
different copy, kept locally and never committed, and it stays until the audit is clean.

The base ref is mandatory: the commit that was HEAD before the promotions. Pass HEAD itself while
the promotions are still uncommitted; once they are committed pass the commit BEFORE the promotion
commit (<promotion-commit>~1), never HEAD, which would leave nothing added. The audit then matches
only the lines ADDED to the target files since that ref, so a token that already appeared
somewhere cannot pass for a promotion.

With no ref the script exits 2 and names the one flag that asks for the other scan:

    --current-contents   match against the CURRENT contents of every target file instead. Any
                         pre-existing occurrence of a token then counts as a landing, so 'landed'
                         is an UPPER BOUND and losses can hide behind it. Use it only when no
                         baseline exists at all, and never quote its figure as an audit.

The default globs (TARGET_GLOBS) are one layout's promotion surfaces. A home outside them,
which the project's own AGENTS.md names, is added on every run, once per glob:

    --surface GLOB       add a glob of files, relative to the project root, to the defaults; it
                         never replaces one. It reaches git as a `:(glob)` pathspec and
                         --current-contents as a `Path.glob` pattern; the shapes the two are known
                         to read differently exit 2 (see `surface_glob`), and three still pass:
                         letter case on a case-insensitive file system, a `[^...]` class, and a `**`
                         inside a name on Python 3.11. Write a plain glob in the tree's own case.

Exit codes, as in the lint:

    0  clean: every entry landed in at least one target. Under --current-contents an exit 0
       is an upper bound, never a clean audit.
    1  rows to adjudicate: a [LOSS?] row, a no-probe row or a [FENCE?] row (a heading the fence
       reading hides that landed nowhere, or a file whose code fence never closes, with the
       headings it hides) remains. Exit 1 means rows to adjudicate; it is not an error, and it is
       not a verdict either.
    2  usage or error: no ref (and no --current-contents), a snapshot that is missing, unreadable
       or holds no entry, a snapshot of one file when the base ref (under --current-contents,
       the live folder) holds a store file, or a diff that could not be taken.
       A part of a directory snapshot that cannot be read (a folder, a pipe or a device where a
       file should be, a store folder that cannot be listed or a file where it should be) makes
       the snapshot unreadable, never skipped. A run that could not measure never exits 0.

For each entry in the snapshot it extracts the most distinctive backticked identifiers and greps
every promotion target. A file that holds or quotes the entries themselves is never a landing
site, in either scan and whatever the globs match: the buffer (any `learnings.md`), the snapshot
under audit (the path given, whatever its name, and every file under it when it is a directory),
every file under the live store folder (`.ai/learnings/`), every byte copy
(`learnings-pre-drain-*.md`) and the ledgers that quote what a drain removed (any
`ai-changelog.md`, any `improvement-hypotheses.md`), so a surface that reaches `.ai/` cannot land
an entry in its own copy, in another lesson or in the record of its removal. A row of a directory
snapshot names the file it came from. Zero hits => CANDIDATE LOSS. This is a review list, not a
verdict: an ARCHIVED entry legitimately has no new home, and an entry whose only tokens are
incidental paths from its anecdote can false-positive. Adjudicate each by hand; the point is that
nothing is dropped silently.

The counts are printed with the globs they were counted against, on the `scan surface` line
beside them: the defaults first, then each --surface. A count says how many entries matched, the
line says what they were matched against, so a home outside the surface shows before a [LOSS?]
row is read as lost.

The sound scan reads `git diff`, which lists tracked and staged files only, so a home that is
untracked or ignored adds no line and its entries read as losses. The report names each such file
the globs match on its `untracked` and `ignored` lines and counts none of them as a landing: the
commit will not carry that home, so its entries stay rows to adjudicate until it is staged.
It reads the index that `GIT_INDEX_FILE` names, as git does. In a commit hook of the project that
is the index of that commit, so a staged new home that `git commit -- <paths>` does not name reads
as untracked, and so it is with an index that the caller made for one commit, wherever it lies. An
index in the git folder of another repository, or of another working tree of this one, is the one
exception: a hook there hands it on, it says nothing of this project, so it is not used, and a line
on standard error says so. An edit of a tracked home that a commit by path does not name still
counts as landed, because `git diff` reads it from the working tree: after such a commit, look for
the home in `git status`.

Forces UTF-8 stdout so the output is readable on consoles that default to a legacy codepage.
"""

import argparse
import contextlib
import errno
import fnmatch
import itertools
import ntpath
import os
import posixpath
import re
import stat
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

# The default promotion surfaces, one layout's homes. Keep in sync with the Drain Landing Audit
# section of consolidation-actions.md. A home outside them (the project's own AGENTS.md names
# its homes) is added per run with --surface, which never replaces one of these.
TARGET_GLOBS = (
    "AGENTS.md",
    "CLAUDE.md",
    "docs/**/*.md",
    ".claude/skills/**/*.md",
    # A lesson for one folder that Claude Code sessions need goes to a place-scoped rule, a
    # `rule:<path>` target. Claude Code finds the Markdown files of `.claude/rules/` at any
    # depth, so the glob does too.
    ".claude/rules/**/*.md",
    # No editor's rule folder: a project may keep an old one that nobody reads, and an entry that
    # "landed" there is lost. One that the project's AGENTS.md names is passed with --surface.
    "tasks/*.md",
    # Source-tree surfaces of the same layout. A promotion that lands in code lands in a
    # module README or a docstring, and this script can only see the trees it is told
    # about -- a missing glob reports a false [LOSS?], so a project whose code lives
    # elsewhere names that tree with --surface.
    "src/**/README.md",
    "src/**/*.py",
)

# The characters that make a glob more than a literal path.
GLOB_CHARS = "*?["

# The names of the files that hold or quote the entries themselves, so a token found in one
# proves nothing: the buffer, every byte copy (an older one still holds the KEEP
# entries that dwelt through earlier drains) and the two ledgers, where a drain's CONSOLIDATION
# entry and a hypothesis quote what it removed. Two places are left out by identity as well: the
# snapshot under audit, whatever its name, with every file under it when it is a directory, and
# the live store folder, whose files hold the lessons a drain keeps and the ones peers add.
# `is_landing_site` applies the rule, and both scans and the untracked listing call it.
NEVER_A_LANDING_SITE = (
    "learnings.md",
    "learnings-pre-drain-*.md",
    "ai-changelog.md",
    "improvement-hypotheses.md",
)

# Settings that point git at another repository. A git hook hands them to every program it starts
# and they win over `-C`, so no git here gets one (`git_environment`).
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")

# Tokens too generic to prove a landing.
STOP = {
    "true", "false", "none", "null", "if", "for", "the", "and", "not", "status",
    "test", "tests", "error", "int", "str", "bool", "list", "dict", "data", "id",
}

# The store's two paths, relative to the project root and to a directory snapshot, which
# `git archive` lays out as the project is laid out. Of the folder, only the top-level `*.md`
# files but `README.md` are store files.
LEGACY_BUFFER = Path(".ai", "learnings.md")
STORE_FOLDER = Path(".ai", "learnings")
STORE_FILE_GLOB = "*.md"
STORE_README = "README.md"

# An entry is a `### [` heading outside a code fence, the lint's reading (`checks.fence_mask`,
# copied: this script runs outside the package). A fence opens and closes on a line that starts,
# after any blanks, with three backticks or three tildes.
ENTRY_HEADING = "### ["
FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
BACKTICK_RE = re.compile(r"`([^`\n]{4,60})`")

CURRENT_CONTENTS_WARNING = (
    "WARNING: --current-contents given, scanning CURRENT file contents. Any "
    "pre-existing occurrence of a token counts as a landing, so 'landed' is "
    "an UPPER BOUND and losses can hide behind it. Pass the pre-drain commit "
    "as the second argument for a sound audit.\n"
)

ONE_FILE_CURRENT_CONTENTS_NOTE = (
    "NOTE: the snapshot is one file, and --current-contents has no ref, so only the live "
    "store folder was asked whether the project keeps a store. A drain that removed every "
    "store file leaves nothing there to show, and the store's entries then go unaudited: if "
    "the restore point held a file of .ai/learnings/, export the snapshot directory and pass "
    "it instead.\n"
)

INDEX_NOT_USED_NOTE = (
    "NOTE: GIT_INDEX_FILE is set and is not used: it names the index of another repository, or of "
    "another working tree of this one, so the audit reads this project's own index."
)

GIT_DIR_NOT_USED_NOTE = (
    "NOTE: GIT_DIR is set and is not used: the audit reads the repository around this folder, which "
    "GIT_DIR does not name. If the folder in GIT_DIR is the project's own git folder, name it in a "
    "`.git` file at the project's root."
)

NO_REF_MESSAGE = (
    "no base ref given. The audit is sound only against the lines a drain ADDED, so pass "
    "the commit to compare with as the second argument: HEAD while the promotions are "
    "uncommitted, <promotion-commit>~1 once they are committed. To scan the CURRENT "
    "contents of the target files instead (unsound: a token that predates the drain counts "
    "as a landing), pass --current-contents."
)

BOTH_MESSAGE = (
    "a base ref and --current-contents contradict each other: the ref selects the sound "
    "scan of the lines added since it, the flag the unsound scan of current contents. "
    "Pass one."
)

EPILOG = """\
base ref (second argument): the commit BEFORE the promotions.
  promotions still uncommitted: HEAD
  promotions already committed: <promotion-commit>~1, never HEAD
  mandatory unless --current-contents is given

pre-drain snapshot (first argument): a directory holding the store (the legacy buffer
.ai/learnings.md and the files of .ai/learnings/), exported from the restore point with git
archive (each path only when the commit holds it, then checked against the commit, since git
archive leaves out an export-ignore path with no error; the module docstring prints the
commands), or, in a project with only the legacy buffer, the buffer as committed at the restore
point, read through a scratch file (under --current-contents only the live store folder can be
asked whether a store exists, and a note says it cannot show one the drain emptied). This script
takes a directory or a file, not a commit. An entry is a '### [' heading outside a code fence; a
'### [' heading the fence reading hides is audited for a landing as an entry is, and one that
landed nowhere is a [FENCE?] row with its line and title; a file whose fence never closes is a
[FENCE?] row that lists every heading the fence reading hides in it. The operator's byte copy is a
different copy, kept locally and never committed; keep it until the audit is clean.

exit codes:
  0  clean: every entry landed in at least one target
     (under --current-contents an exit 0 is an upper bound, never a clean audit)
  1  rows to adjudicate: a [LOSS?] row, a no-probe row or a [FENCE?] row remains
     (exit 1 means rows to adjudicate; it is not an error)
  2  usage or error: no ref, a snapshot that is missing, unreadable or holds no entry
     (a part of a directory snapshot that cannot be read makes it unreadable),
     a snapshot of one file in a project with a store (the base ref's, or under
     --current-contents the live folder's), or a diff that could not be taken

never a landing site, in either scan and whatever the globs match:
  the buffer (any learnings.md), the snapshot under audit (whatever its name)
  and every file under it when it is a directory, every file under the live
  store folder (.ai/learnings/), every byte copy (learnings-pre-drain-*.md)
  and the ledgers that quote what a drain removed (any ai-changelog.md,
  any improvement-hypotheses.md)

the report prints the globs it scanned on its `scan surface` line, beside the counts

untracked and ignored files the globs match are named on the report's `untracked` and
`ignored` lines and counted nowhere: git diff cannot see them, and the commit will not carry them
"""


def repo_root() -> Path:
    """Nearest ancestor holding both .ai/ and .git/, else the working directory.

    A fixed parent depth cannot work from a plugin install, where no ancestor of this
    file is inside the adopter's project at all.
    """
    p = Path(__file__).resolve()
    for parent in p.parents:
        if (parent / ".ai").is_dir() and (parent / ".git").exists():
            return parent
    return Path.cwd()


def _identity(path: Path) -> tuple[int, int] | None:
    """The device and inode `samefile` compares, or None for a path that cannot be stat'ed."""
    try:
        found = path.stat()
    except OSError:
        return None
    return found.st_dev, found.st_ino


def is_landing_site(path: Path, snapshot: Path, root: Path) -> bool:
    """The one rule both scans and the untracked listing apply to each file the globs match: can
    an entry land in it?

    Not in a file that holds or quotes the entries themselves, where every token of every entry
    is found: the buffer, every byte copy and the ledgers, by name (`NEVER_A_LANDING_SITE`), and,
    by identity, the snapshot under audit, whatever its name (a scratch reconstruction under audit
    is left out too), every file under it when it is a directory, and every file under the live
    store folder of `root`, which holds the lessons a drain keeps and those peers add. Identity
    is compared, as `samefile` compares, on the path and each folder above it and on the path
    with every link resolved and each folder above that, so letter case, a linked folder and a
    file link into a holder cannot slip a file past the rule. A path the diff lists as deleted
    cannot be stat'ed and is judged by its folders; it adds no line either way. Without the rule a
    surface that reaches `.ai/` lands every entry.
    """
    if any(fnmatch.fnmatchcase(path.name, name) for name in NEVER_A_LANDING_SITE):
        return False
    holders = {_identity(snapshot), _identity(root / STORE_FOLDER)} - {None}
    places = [path, *path.parents]
    with contextlib.suppress(OSError, RuntimeError):  # a link loop resolves nowhere
        resolved = path.resolve()
        places += [resolved, *resolved.parents]
    return not any(_identity(place) in holders for place in places)


@dataclass(frozen=True)
class Entry:
    """One entry of the snapshot: its heading's text, the chunk its probes are drawn from (the
    heading's text after `### ` through the line before the next `### [` line, fenced or not, so
    it never lands on the text of a heading a fence hides), and the file it was read from,
    relative to a directory snapshot ("" for a one-file snapshot)."""

    title: str
    chunk: str
    source: str


@dataclass(frozen=True)
class FencedHeading:
    """A `### [` heading the fence reading hides: no entry of the lint's count, but audited for a
    landing as an entry is, since two fences left open in one file pair their markers up and
    hide every lesson between them. Its chunk runs from its text after `### ` to the line before
    the next `### [` line, fenced or not, so it never takes in an entry that follows it."""

    title: str
    chunk: str
    source: str  # the file: relative to a directory snapshot, else the path given
    line: int  # its line, counted from 1


@dataclass(frozen=True)
class UnclosedFence:
    """A snapshot file whose fence markers do not pair up, so a fence in it never closes. The lint
    toggles at each marker, so every later code block flips which lines read as fenced, and the
    headings it hides can sit before, between and after those blocks: each `### [` heading the
    fence reading hides in the file is listed, landed or not, since the fence reading of the whole
    file is in doubt."""

    source: str  # the file: relative to a directory snapshot, else the path given
    markers: int  # the fence markers in the file, an odd count
    # Each `### [` heading the fence reading hides: its line, counted from 1, and its title.
    hidden: tuple[tuple[int, str], ...]


class SnapshotUnreadable(Exception):
    """A snapshot, or a part of one, that could not be read: the run cannot measure."""


def fence_mask(lines: Sequence[str]) -> list[bool]:
    """True for every line inside a fenced code block, the fence markers included."""
    mask: list[bool] = []
    inside = False
    for line in lines:
        if FENCE_RE.match(line) is not None:
            mask.append(True)
            inside = not inside
            continue
        mask.append(inside)
    return mask


def newline_lines(text: str) -> list[str]:
    """`text` split on the newline alone, a carriage return dropped from each line: the lint's
    lines (`checks.newline_lines`, copied), which git and an editor number. `str.splitlines` also
    breaks on a form feed, a vertical tab and Unicode separators, which would change the count and
    shift every line number after one."""
    return [line.removesuffix("\r") for line in text.split("\n")]


def _line_starts(text: str) -> list[int]:
    """The offset in `text` at which each of its `newline_lines` starts, then one past its end."""
    lengths = (len(line) + 1 for line in text.split("\n"))
    return list(itertools.accumulate(lengths, initial=0))


def _heading_ends(lines: Sequence[str]) -> dict[int, int]:
    """Each `### [` line's index, fenced or not, in order, mapped to the next one's index or to the
    line count. A heading's text, an entry's or a hidden one's, runs to the next `### [` line, so
    an entry that opens a fence never takes in the text of a heading the fence hides."""
    starts = [
        index for index, line in enumerate(lines) if line.startswith(ENTRY_HEADING)
    ]
    return dict(itertools.pairwise([*starts, len(lines)]))


def entries_of(text: str, source: str) -> list[Entry]:
    """The entries of one file's text, as the lint counts them: each `### [` heading outside a code
    fence, with its text up to the next `### [` line, fenced or not. The lines are the lint's
    (`newline_lines`)."""
    lines = newline_lines(text)
    offsets = _line_starts(text)
    mask = fence_mask(lines)
    return [
        Entry(
            title=lines[start][len("### ") :].strip(),
            chunk=text[offsets[start] + len("### ") : offsets[end]],
            source=source,
        )
        for start, end in _heading_ends(lines).items()
        if not mask[start]
    ]


def fenced_headings(text: str, source: str) -> list[FencedHeading]:
    """Each `### [` heading of one file's text that the fence reading hides, with its line and the
    text up to the next `### [` line, fenced or not. The lines are those of `entries_of`."""
    lines = newline_lines(text)
    offsets = _line_starts(text)
    mask = fence_mask(lines)
    return [
        FencedHeading(
            title=lines[start][len("### ") :].strip(),
            chunk=text[offsets[start] + len("### ") : offsets[end]],
            source=source,
            line=start + 1,
        )
        for start, end in _heading_ends(lines).items()
        if mask[start]
    ]


def unclosed_fence(
    text: str, hidden: Sequence[FencedHeading], source: str
) -> UnclosedFence | None:
    """One file's fence that never closes, with every heading the fence reading hides in the
    file (`hidden`, from `fenced_headings`), or None when its markers pair up.

    An odd number of markers leaves a fence open, as `buffer_table.scan` finds it, but not which
    one: an open fence followed by a closed block reads, under the toggle, as fenced text before
    the block and again after it, so the headings after the last marker are not all it hides.
    The count stays as the lint reads it, so the fenced headings are no entries; this lists each
    one, landed or not, as `buffer_table.scan` lists the fenced headings it skips, so a file whose
    fence reading is in doubt never reads as a clean audit and the operator knows which to read.
    A file whose markers pair up can hide headings too; `main` audits every hidden heading.
    """
    markers = sum(FENCE_RE.match(line) is not None for line in newline_lines(text))
    if markers % 2 == 0:
        return None
    return UnclosedFence(
        source=source,
        markers=markers,
        hidden=tuple((heading.line, heading.title) for heading in hidden),
    )


def _present(path: Path) -> bool:
    """Whether anything stands at `path`. Only a missing path is absent: any other error raises
    `OSError`, so a part that cannot be checked is unreadable, never missing."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def store_files(base: Path) -> list[Path]:
    """Each top-level `*.md` of the store folder under `base` but `README.md`, sorted by name;
    none when nothing stands at the folder's path.

    Raises `OSError` for a store folder that cannot be listed, or a file where it should be: a
    store that cannot be read, never no store.
    """
    store = base / STORE_FOLDER
    if not _present(store):
        return []
    names = sorted(
        child.name
        for child in store.iterdir()
        if fnmatch.fnmatchcase(child.name, STORE_FILE_GLOB)
        and child.name != STORE_README
    )
    return [store / name for name in names]


def snapshot_files(snapshot: Path) -> list[Path]:
    """The store files of a directory snapshot in the store's listing order: the legacy buffer if
    present, then each top-level `*.md` of the store folder but `README.md`, sorted by name.

    What stands at one of those paths is listed whatever it is, so a folder there fails the read.
    A store folder that cannot be listed, or a file where it should be, is a store that cannot be
    read, never no store: the audit of the rest would read as a whole one.
    """
    buffer = snapshot / LEGACY_BUFFER
    try:
        files = [buffer] if _present(buffer) else []
    except OSError as exc:
        raise SnapshotUnreadable(
            f"could not read the snapshot {buffer}: {exc}"
        ) from exc
    try:
        return files + store_files(snapshot)
    except OSError as exc:
        raise SnapshotUnreadable(
            f"could not read the snapshot {snapshot / STORE_FOLDER}: the store folder could "
            f"not be listed ({exc})"
        ) from exc


def read_snapshot(
    snapshot: Path,
) -> tuple[list[Entry], list[UnclosedFence], list[FencedHeading]]:
    """Every entry of the snapshot, a directory or one file, in the store's listing order, each
    fence of its files that never closes, and every heading the fence reading hides in them."""
    if snapshot.is_dir():
        sources = [
            (path, path.relative_to(snapshot).as_posix())
            for path in snapshot_files(snapshot)
        ]
    else:
        sources = [(snapshot, "")]
    entries: list[Entry] = []
    unclosed: list[UnclosedFence] = []
    fenced: list[FencedHeading] = []
    for path, source in sources:
        # Read as the lint reads a learnings file (`checks.read_text`): `utf-8-sig` drops a
        # byte-order mark, which would otherwise hide a first line's `### [` heading. A pipe or a
        # device is never opened, since a read of one can wait for ever. A folder fails the read, and
        # the null device is an empty file.
        try:
            mode = path.stat().st_mode
            ends = stat.S_ISREG(mode) or stat.S_ISDIR(mode)
            if not ends and not path.samefile(os.devnull):
                raise OSError(errno.EINVAL, "not a regular file")
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            raise SnapshotUnreadable(
                f"could not read the snapshot {path}: {exc}"
            ) from exc
        entries += entries_of(text, source)
        hidden = fenced_headings(text, source or str(snapshot))
        fenced += hidden
        fence = unclosed_fence(text, hidden, source or str(snapshot))
        if fence is not None:
            unclosed.append(fence)
    return entries, unclosed, fenced


def fence_rows(unclosed: Sequence[UnclosedFence]) -> list[str]:
    """The report's `[FENCE?]` rows, one per file whose fence never closes: the file, and each
    heading the fence reading hides in it, landed or not, with its line and title."""
    return [
        line
        for fence in unclosed
        for line in (
            f"  [FENCE?] a code fence that never closes: {fence.markers} fence markers, "
            "an odd count",
            f"          file  : {fence.source}",
            f"          hides : {len(fence.hidden)} '### [' heading(s) read as fenced text, "
            "so no entry of the count, landed or not",
            *(f"            line {number}: {title}" for number, title in fence.hidden),
        )
    ]


def fenced_heading_rows(
    unlanded: Sequence[tuple[FencedHeading, list[str]]],
) -> list[str]:
    """The report's `[FENCE?]` rows, one per heading the fence reading hides that landed nowhere:
    its title, its file and its own line, and the probes it was audited with."""
    return [
        line
        for heading, toks in unlanded
        for line in (
            f"  [FENCE?] {heading.title}",
            f"          file  : {heading.source}",
            f"          line  : {heading.line}, a '### [' heading read as fenced text, so no "
            "entry of the count, and it landed nowhere",
            f"          probes: {toks if toks else 'none (no distinctive token)'}",
        )
    ]


def unaudited_heading_rows(fenced: Sequence[FencedHeading]) -> list[str]:
    """The report's `[FENCE?]` rows for a snapshot that holds no entry, one per heading the fence
    reading hides: its title, its file and its own line. With no entry nothing is scanned, so no
    heading is audited, but each is named, so a snapshot whose every lesson a fence hides is never
    reported as one that holds nothing."""
    return [
        line
        for heading in fenced
        for line in (
            f"  [FENCE?] {heading.title}",
            f"          file  : {heading.source}",
            f"          line  : {heading.line}, a '### [' heading read as fenced text, so no "
            "entry of the count; not audited, since the snapshot holds no entry",
        )
    ]


def strangers_index(root: Path) -> bool:
    """Whether `GIT_INDEX_FILE` names an index in the git folder of another repository than `root`,
    or of another working tree of it: a commit there handed it to its hook. False for every other
    index, the caller's own among them, whether its folder is there or not."""
    index = os.environ.get("GIT_INDEX_FILE")
    if not index:
        return False
    # A hook starts at the top of the working tree that commits, and a relative path counts from it.
    folder = os.path.dirname(os.path.abspath(index))
    question = ["rev-parse", "--absolute-git-dir", "--resolve-git-dir", folder]
    try:
        proc = subprocess.run(  # noqa: S603 — fixed argv, no shell
            [find_program("git"), "-c", "core.fsmonitor=", "-C", str(root), *question],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            env={name: value for name, value in os.environ.items() if name not in PINNED},
        )
        # Git ends with an error when `folder` is no git folder.
        own = proc.stdout.split("\n")[0]
        return proc.returncode == 0 and not os.path.samefile(folder, own)
    except OSError:  # no git, or a git folder whose name cannot be read
        return False


def another_git_dir(root: Path) -> bool:
    """Whether a yes for `root` may be another project's: `GIT_DIR`, which was left out, names another
    git folder than the repository around `root`, and may name the project's own. No in a hook of
    that repository, where both are one folder, and no for a `root` at the top of one."""
    given = os.environ.get("GIT_DIR")
    if given is None:
        return False
    kept = {name: value for name, value in os.environ.items() if name not in PINNED}
    question = ("rev-parse", "--show-prefix", "--absolute-git-dir", "--show-toplevel")

    def answer(folder: str | Path | None, env: dict[str, str]) -> list[str]:
        return subprocess.run(
            [find_program("git"), *question],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
        ).stdout.split("\n")

    try:
        own = answer(root, kept)
        if own[0] == "":
            return False
        theirs = {**kept, "GIT_DIR": given}
        # A relative `GIT_DIR` counts from the folder this process runs in. Git also hands a hook
        # one that counts from the top of the work tree, which names nothing once the hook has
        # gone into a subfolder: then it is asked from that top.
        named = answer(None, theirs)
        if len(named) == 1 and not os.path.isabs(given):
            named = answer(own[2], theirs)
        return not os.path.samefile(own[1], named[1])
    except (OSError, IndexError):
        return True  # `GIT_DIR` names no git folder


def git_environment(root: Path) -> dict[str, str]:
    """This process's environment without the settings that name a repository (`PINNED`), and
    without `GIT_INDEX_FILE` when it names a stranger's index (`strangers_index`). Every other
    index stays as the caller gave it, a relative path too: git reads one from the top folder."""
    left_out = {*PINNED, "GIT_INDEX_FILE"} if strangers_index(root) else {*PINNED}
    return {name: value for name, value in os.environ.items() if name not in left_out}


def committed_store_files(root: Path, ref: str) -> list[str] | None:
    """The store files `ref` holds (top-level `*.md` of `.ai/learnings/` but `README.md`), as
    `git ls-tree` names them, or None when git could not list the folder at that ref."""
    try:
        proc = subprocess.run(  # noqa: S603 — fixed argv, no shell
            [
                find_program("git"),
                "-c",
                "core.fsmonitor=",
                "-C",
                str(root),
                "ls-tree",
                "-z",
                "--name-only",
                ref,
                "--",
                f"{STORE_FOLDER.as_posix()}/",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            env=git_environment(root),
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    names = (name for name in proc.stdout.split("\0") if name)
    return sorted(
        name
        for name in names
        if fnmatch.fnmatchcase(PurePosixPath(name).name, STORE_FILE_GLOB)
        and PurePosixPath(name).name != STORE_README
    )


def one_file_problem(root: Path, base_ref: str | None) -> str | None:
    """Why a snapshot of one file cannot be the whole store here, or None when it can.

    A snapshot of one file holds the legacy buffer alone, so in a project with a store it would
    leave every store entry unaudited. The sound scan asks the base ref, the commit before the
    promotions, which a drain that removed every store file cannot hide and a peer's later store
    file does not touch; --current-contents has no ref and asks the live store folder. A store
    that cannot be listed is never no store.
    """
    if base_ref is not None:
        held = committed_store_files(root, base_ref)
        if held is None:
            return f"git could not list {STORE_FOLDER.as_posix()}/ at {base_ref}"
        where = f"{base_ref} holds {len(held)} store file(s) under {STORE_FOLDER.as_posix()}/"
    else:
        try:
            live = store_files(root)
        except OSError as exc:
            return f"the live store folder {root / STORE_FOLDER} could not be listed ({exc})"
        held = [path.name for path in live]
        where = f"the live store folder {STORE_FOLDER.as_posix()}/ holds {len(held)} store file(s)"
    return where if held else None


def load_targets(
    root: Path, snapshot: Path, globs: Sequence[str] = TARGET_GLOBS
) -> str:
    """FALLBACK haystack: the full CURRENT text of every landing site the globs match.

    Unsound on its own and reachable only through --current-contents. It cannot tell
    "this drain promoted the entry" from "this token already appeared somewhere
    in 30k lines of docs", so a token like `settings` or a path the entry merely
    mentions marks it landed. That is not hypothetical: it is how five harness
    entries were deleted with no promotion in the 2026-07-31 drain, the very
    failure this script exists to catch.

    Prefer :func:`load_added_targets`.
    """
    blob = []
    for g in globs:
        for f in root.glob(g):
            if f.is_file() and is_landing_site(f, snapshot, root):
                with contextlib.suppress(OSError):
                    blob.append(f.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(blob)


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


def _git_diff(root: Path, *args: str) -> str | None:
    """The output of `git diff <args>` run in `root`, or None when it could not be taken. It is git's
    own: a diff tool or a text conversion that the user has set would print other lines. No file monitor
    starts, here and in each other call: the repository can name any program as one."""
    own = ("--no-ext-diff", "--no-textconv")
    try:
        proc = subprocess.run(  # noqa: S603 — fixed argv, no shell
            [find_program("git"), "-c", "core.fsmonitor=", "-C", str(root), "diff", *own, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            env=git_environment(root),
        )
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


def load_added_targets(
    root: Path, base_ref: str, snapshot: Path, globs: Sequence[str] = TARGET_GLOBS
) -> str | None:
    """Haystack of ONLY the lines this drain ADDED to the landing sites the globs match.

    The sound version of :func:`load_targets`. A promotion is an addition, so the
    evidence that an entry landed is new text — matching against pre-existing
    content proves nothing.

    Each pathspec carries the `:(glob)` magic. A plain pathspec lets `*` cross `/` and gives
    `**/` no meaning, so `docs/**/*.md` skipped `docs/x.md` and `tasks/*.md` matched
    `tasks/a/b.md`. With the magic a pathspec means here what the same pattern means to
    `Path.glob` in the fallback: `**/` matches zero or more directories, `*` never crosses `/`.

    The fallback's rule holds here too: the files the diff touches are listed first (NUL
    separated, never quoted, relative to `root` like the pathspecs), and each one
    :func:`is_landing_site` refuses leaves the diff as a literal exclude.

    Returns ``None`` (not an empty string) when the diff cannot be taken, so the
    caller can distinguish "no additions" from "could not check" and refuse to
    report a clean audit on the strength of a failed command.
    """
    pathspecs = [f":(glob){glob}" for glob in globs]
    listed = _git_diff(root, "--name-only", "-z", "--relative", base_ref, "--", *pathspecs)
    if listed is None:
        return None
    excluded = [
        f":(exclude,literal){name}"
        for name in listed.split("\0")
        if name and not is_landing_site(root / name, snapshot, root)
    ]
    diff = _git_diff(root, "--unified=0", "--no-color", base_ref, "--", *pathspecs, *excluded)
    if diff is None:
        return None
    # '+' lines only, minus the '+++' file headers.
    return "\n".join(
        line[1:]
        for line in diff.split("\n")
        if line.startswith("+") and not line.startswith("+++")
    )


def _git_ls_files(root: Path, *args: str) -> list[str] | None:
    """The paths `git ls-files -z <args>` lists in `root`, or None when git could not answer."""
    try:
        proc = subprocess.run(  # noqa: S603 — fixed argv, no shell
            [find_program("git"), "-c", "core.fsmonitor=", "-C", str(root), "ls-files", "-z", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            env=git_environment(root),
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return [name for name in proc.stdout.split("\0") if name]


def untracked_matches(
    root: Path,
    snapshot: Path,
    globs: Sequence[str] = TARGET_GLOBS,
    *,
    ignored: bool = False,
) -> list[str] | None:
    """The untracked landing sites the globs match, or with `ignored` the ignored ones.

    The sound scan reads `git diff`, which lists tracked and staged files alone, so a home that is
    untracked or ignored adds no line and its entries read as losses. This names such files and
    reads none of them: an entry whose only home is one stays a `[LOSS?]` row, because the commit
    will not carry that home. The pathspecs are the scan's own `:(glob)` ones, and a file that
    :func:`is_landing_site` refuses is never named. Returns None (not an empty list) when git
    cannot answer, so the report can say the list could not be made.
    """
    pathspecs = [f":(glob){glob}" for glob in globs]
    options = ["--others", "--exclude-standard", *(["--ignored"] if ignored else [])]
    listed = _git_ls_files(root, *options, "--", *pathspecs)
    if listed is None:
        return None
    return sorted(
        name for name in listed if is_landing_site(root / name, snapshot, root)
    )


def outside_lines(label: str, names: Sequence[str] | None) -> list[str]:
    """The report lines for the files of one kind the diff cannot see: a count, then each name.

    A list that could not be made gets a line that says so, never a count of 0.
    """
    if names is None:
        return [f"{label}: could not be listed"]
    return [
        f"{label}, counted nowhere: {len(names)}",
        *(f"    {name}" for name in names),
    ]


def tokens_for(title: str, body: str) -> list[str]:
    """Distinctive backticked identifiers, longest first (longest = most specific)."""
    out = []
    for tok in BACKTICK_RE.findall(f"{title}\n{body[:1400]}"):
        tok = tok.strip().strip("()")
        if " " in tok and not any(c in tok for c in "/._"):
            continue  # prose in backticks, not a symbol
        if tok.lower() in STOP:
            continue
        out.append(tok)
    # Ties in length go by name: a set's own order changes from run to run, and the cut at six would too.
    return sorted(set(out), key=lambda tok: (-len(tok), tok))[:6]


def surface_glob(value: str) -> str:
    """One `--surface` value, refused in the shapes git and the current-contents scan read differently.

    The value reaches git as a `:(glob)` pathspec and the current-contents scan as a
    `Path.glob` pattern, and the two agree on a relative glob of files. They part ways on the
    shapes refused here: git reads an empty value as the whole tree where `Path.glob` raises;
    an absolute path or a `..` leaves the project; a backslash escapes in git and separates on
    Windows; a leading `:` is pathspec magic that `Path.glob` reads as a name; and a value
    that ends in `/` or `**` takes every file below it in git and no file in `Path.glob`. A
    wildcard-free value that names a directory parts them the same way, which only the tree
    can tell, so `main` refuses that one. Three differences are not caught here: letter case, which
    `Path.glob` ignores on a case-insensitive file system and git does not; a `[^...]` class, which
    git negates and `Path.glob` reads as a caret; and, on Python 3.11, a `**` inside a name, where
    `Path.glob` raises.
    """
    parts = value.split("/")
    if not value:
        problem = "is empty"
    elif "\\" in value:
        problem = "holds a backslash (write '/')"
    elif value.startswith(("/", ":")) or PureWindowsPath(value).drive:
        problem = "is not a glob relative to the project root"
    elif ".." in parts:
        problem = "climbs out of the project with '..'"
    elif parts[-1] in ("", "**"):
        problem = "names a directory, not its files (end it with a file glob such as '/**/*')"
    else:
        return value
    raise argparse.ArgumentTypeError(
        f"{value!r} {problem}, so git and the current-contents scan would not read it alike"
    )


class _AuditParser(argparse.ArgumentParser):
    """A parser that refuses a line naming neither a base ref nor --current-contents.

    The rule lives in the parser, not in `main`, so anything that parses a command line with
    `build_parser()` meets it: a printed command with no ref fails to parse.
    """

    def parse_args(self, args=None, namespace=None):  # type: ignore[override]
        parsed = super().parse_args(args, namespace)
        if parsed.base_ref is None and not parsed.current_contents:
            self.error(NO_REF_MESSAGE)
        if parsed.base_ref is not None and parsed.current_contents:
            self.error(BOTH_MESSAGE)
        return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = _AuditParser(
        prog="drain_audit.py",
        description=(
            "Audit a learnings drain: did every entry of the pre-drain snapshot land in a "
            "promotion target? Prints a review list, not a verdict."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "snapshot",
        help=(
            "the pre-drain snapshot: a directory holding the store (the legacy buffer and the "
            "files of .ai/learnings/) exported from the restore point with git archive, or, in "
            "a project with only the legacy buffer, the buffer as committed at the restore "
            "point, read through a scratch file"
        ),
    )
    parser.add_argument(
        "base_ref",
        nargs="?",
        help=(
            "the commit before the promotions (HEAD while they are uncommitted, "
            "<promotion-commit>~1 once committed); mandatory unless --current-contents"
        ),
    )
    parser.add_argument(
        "--current-contents",
        action="store_true",
        help=(
            "scan the CURRENT contents of every target file instead of the lines added "
            "since a ref. Unsound: a token that predates the drain counts as a landing, "
            "so the result is an upper bound. For when no baseline exists at all"
        ),
    )
    parser.add_argument(
        "--surface",
        action="append",
        default=[],
        type=surface_glob,
        metavar="GLOB",
        help=(
            "add a promotion surface to the default globs, for a home outside them; "
            "repeat it for each glob, and it never replaces a default. A glob of files "
            "relative to the project root, in the tree's own letter case: '**/' matches zero "
            "or more directories and '*' never crosses '/'"
        ),
    )
    return parser


def _force_utf8_stdout() -> None:
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]


def surface_line(globs: Sequence[str], added: int) -> str:
    """The globs a run scanned, as the report line that sits beside the counts.

    The counts say how many entries matched; this says what they were matched against, so a
    home outside the surface shows before a `[LOSS?]` row is read as lost. It prints the very
    sequence both scans received, the defaults first and each `--surface` after them, and counts
    the defaults from it rather than from a second constant.
    """
    return (
        f"{len(globs)} globs ({len(globs) - added} default + {added} --surface): "
        f"{', '.join(globs)}"
    )


def main(argv: Sequence[str] | None = None) -> int:
    _force_utf8_stdout()
    args = build_parser().parse_args(argv)

    snapshot = Path(args.snapshot)
    if not (snapshot.is_file() or snapshot.is_dir()):
        print(f"snapshot not found: {snapshot}")
        return 2
    try:
        entries, unclosed, fenced = read_snapshot(snapshot)
    except SnapshotUnreadable as exc:
        print(f"ERROR: {exc}")
        return 2
    if not entries:
        for line in [*fence_rows(unclosed), *unaudited_heading_rows(fenced)]:
            print(line)
        print(
            f"ERROR: no entries found in {snapshot} (an entry heading starts with "
            "'### [', outside a code fence; a directory snapshot holds them in "
            ".ai/learnings.md and the top-level .md files of .ai/learnings/), so nothing "
            "was measured. A run that cannot see its subject must not report a clean audit."
        )
        return 2

    root = repo_root()
    for glob in args.surface:
        if not any(char in glob for char in GLOB_CHARS) and (root / glob).is_dir():
            print(
                f"ERROR: --surface {glob!r} names a directory, so git and the current-contents "
                "scan would not read it alike (git takes every file below it, the scan none). "
                f"Pass '{glob}/**/*' for its files."
            )
            return 2
    # One parse feeds both scans: the same globs reach git and the current-contents scan, and
    # both leave out what `is_landing_site` refuses, the snapshot under audit and the live store
    # among it.
    globs = (*TARGET_GLOBS, *args.surface)
    # The files the diff cannot see, named under the counts. The current-contents scan reads
    # every file from disk, untracked or ignored, so it has none to name.
    outside: list[str] = []
    if args.current_contents:
        hay = load_targets(root, snapshot, globs)
    else:
        if strangers_index(root):
            print(INDEX_NOT_USED_NOTE, file=sys.stderr)
        if another_git_dir(root):
            print(GIT_DIR_NOT_USED_NOTE, file=sys.stderr)
        hay = load_added_targets(root, args.base_ref, snapshot, globs)
        if hay is None:
            print(
                f"ERROR: could not diff against '{args.base_ref}'. Refusing to fall back to "
                "the whole-file scan — it would report a clean audit it cannot support."
            )
            return 2
    # Asked after the diff, so a ref git cannot read is reported as the diff's failure.
    problem = None if snapshot.is_dir() else one_file_problem(root, args.base_ref)
    if problem is not None:
        print(
            f"ERROR: the snapshot {snapshot} is one file, which holds the legacy buffer alone, "
            f"and {problem}, so the store's entries would go unaudited. Export the snapshot "
            "directory from the restore point (the module docstring prints the commands) and "
            "pass the directory."
        )
        return 2
    if args.current_contents:
        print(CURRENT_CONTENTS_WARNING)
        if not snapshot.is_dir():
            print(ONE_FILE_CURRENT_CONTENTS_NOTE)
    else:
        print(f"haystack: lines ADDED since {args.base_ref} (sound mode)\n")
        outside += outside_lines("untracked", untracked_matches(root, snapshot, globs))
        outside += outside_lines(
            "ignored", untracked_matches(root, snapshot, globs, ignored=True)
        )
    lost: list[tuple[Entry, list[str]]] = []
    weak: list[Entry] = []
    landed = 0

    for entry in entries:
        toks = tokens_for(entry.title, entry.chunk)
        if not toks:
            weak.append(entry)
        elif any(t in hay for t in toks):
            landed += 1
        else:
            lost.append((entry, toks))
    # Each heading the fence reading hides is probed as an entry is and stays out of the counts
    # (the lint's). One with no token cannot show a landing, so it is a row too.
    unlanded: list[tuple[FencedHeading, list[str]]] = []
    for heading in fenced:
        toks = tokens_for(heading.title, heading.chunk)
        if not any(t in hay for t in toks):
            unlanded.append((heading, toks))

    total = landed + len(lost) + len(weak)
    print(f"entries scanned  : {total}")
    print(f"landed (>=1 tok) : {landed}")
    print(f"no probe tokens  : {len(weak)}")
    print(f"CANDIDATE LOSS   : {len(lost)}")
    print(f"scan surface     : {surface_line(globs, len(args.surface))}")
    for line in outside:
        print(line)
    print()
    # The fence rows come first: the headings they name are hidden from the counts above, and a
    # file whose fence never closes can hide them anywhere in it, so no other row shows them.
    for line in [*fence_rows(unclosed), *fenced_heading_rows(unlanded)]:
        print(line)
    # A row of a directory snapshot names its file: two store files may hold the same title.
    for entry, toks in lost:
        print(f"  [LOSS?] {entry.title}")
        if entry.source:
            print(f"          file  : {entry.source}")
        print(f"          probes: {toks}")
    if weak:
        print("\n  (no distinctive tokens — adjudicate by hand:)")
        for entry in weak:
            print(f"   - {entry.title}")
            if entry.source:
                print(f"     file  : {entry.source}")
    if lost or weak or unclosed or unlanded:
        print("\nAdjudicate every row above before deleting the byte copy. Expected-clean rows:")
        print("  * ARCHIVED entries (already covered elsewhere / stale / superseded)")
        print("  * entries whose only tokens are incidental paths from their anecdote")
        if unclosed or unlanded:
            print(
                "A [FENCE?] row is never clean: each heading it names is a '### [' heading the "
                "fence reading hid, so the lint counts no entry there, and it may be a lesson; "
                "read each by hand at its line."
            )
        print("\nexit 1 means rows to adjudicate (it is not an error).")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
