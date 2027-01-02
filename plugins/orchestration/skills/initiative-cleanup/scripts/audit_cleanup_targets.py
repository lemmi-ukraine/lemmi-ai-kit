#!/usr/bin/env python
"""Mechanical gates for the initiative-cleanup workflow.

WHY THIS IS A SCRIPT AND NOT MORE PROSE
---------------------------------------
SKILL.md stated "partition per FILE, never per directory" four separate times, and a
2026-08-09 cleanup run violated it anyway on its first pass -- caught only by a later
self-review, not by the rule. That matches the recorded finding that prose
rules do not move the number (AGENTS.md: the cd-prefix rule was written in three places
and the first post-rule session out-violated the entire pre-rule window; what fixed it
was a hook). So the checks that decide whether a file gets deleted live here, where they
exit non-zero, instead of in a paragraph that reads as satisfied.

Every subcommand is READ-ONLY. Nothing here deletes, stages, or writes to the repo.

THE SECOND AXIS, ADDED 2026-08-19
---------------------------------
Until this revision every gate here answered ONE question: *is the work this file describes
implemented?* (SKILL.md step 4a). That question is right for a spec and structurally
unanswerable for session scaffolding -- a dispatch brief describes no code, so no symbol
exists to prove and it can never satisfy 4a. Measured on one finished
initiative's spec folder (2026-08-19): 51 briefs + 85 capture files = 136 of 157 tracked
files were unreachable by the only gate the skill had, and the run still reported success.

Two blindnesses let that pass, both reproduced before being fixed:
  * `census` partitions on git status (tracked/untracked/ignored) -- a RECOVERABILITY axis,
    not a KIND axis. Every file was tracked => all "claimed" => PASS.
  * `census`'s row key was the first two path components, so a --root that is itself two
    deep collapsed the whole initiative into ONE row, and `coverage` counted DIRECTORIES, so
    a plan naming the initiative directory dispositioned all 157 files at once.

So `kinds` adds the orthogonal axis, per FILE, and refuses to pass on an unclassified file.
The rule it encodes: **a kind alone never authorises a move.** Disposition is the conjunction
of the kind and that kind's life-ending condition. Measured counter-example -- the 25
measurement scripts in that initiative are "measurement", whose naive disposition is "archive
off-repo, it never needed to be in git", and every one of them is load-bearing: some are
invoked by a brief whose header says "DO NOT RUN THIS YET", others are the declared replay
point for an upload that has not happened.

Where paths are read from, and what is searched
-----------------------------------------------
Start the script in the project root: every path is read from the working folder. Only a copy of the
script that lies in the project's own repository reads them from the top folder of that.

What keeps a file counts in every repository around that folder and around the target, up to the
outermost: `refs`, `fundep`, `extraction` and `evidence` look there, and print each folder. What lets a
file go, which is code or a settled record, counts only in the project; a record in a worktree or a clone
inside the project counts as the project's. From inside a `.specs` that is a repository of its own, the
project is the one around it. A project of which git holds no file is no part of the repository around it.

A path in a file is followed on the disk. `./x.md` and `../x.md` are read from the file's own folder, a
path such as `tasks/x.md` from that folder and from each one around it, so in a service of a monorepo it is
the service's own. The target also counts as it was typed and in full. A bare name `x.md` counts beside the
file alone, since many files share one. A folder's bare name is a word until a slash follows: in a file below
the folder around it a slash is enough, in a file elsewhere something that the folder holds has to follow, or
anything once the folder is gone. Where the target of `refs` is a folder inside an initiative,
`<folder>/x.md` counts in a file elsewhere only where that file holds the name of the folder around the
target. Where the target is a file, its path or bare name in a line with `cd <folder>` is followed from that
folder too.
Where the target of `refs` is a file in a folder of an initiative, its path from the initiative, such as
`briefs/x.md`, counts in a file elsewhere that names the initiative: as a whole word of its text, in the same
letter case, or in its own path, as `tasks/BUG-<initiative>.md` and `.ai/handoffs/<date>-<initiative>.md` do. It
counts too behind a name in capitals or in angle brackets that stands for the folder, `S/briefs/x.md` or
`<spec folder>/briefs/x.md`, or several such names, `S/L/briefs/x.md`; so it does in a file of the same initiative,
where the plain path counts anyway. It does not where something of just that name is there: an initiative, or a
file or folder in a folder around that file. A mark glued before the path or before such a name may be no part
of it, as in `_briefs/x.md_` or `+briefs/x.md`, nor what stands before a long dash or an arrow glued there.
The path is read with such marks and without them, since a folder's name may begin with one (`_drafts/x.md`); a
file or folder around that file of the name with its marks counts as what the line means.
The plain path does not count where it leads to something else from a folder around that file. Behind such a name
it counts there too, since it is read from the folder that the name stands for. The line may still mean a copy of
the file in another `.specs` folder, a longer path of the initiative (`CI/briefs/x.md`), or another initiative's
file of that path. Where the file names that initiative too, or such a copy lies in a `.specs` around it, a line of
its own below says `[the page may mean <the other file> instead: ...]`: read the page, for no text shows which of
them is meant.
For `refs`, `<folder>/x.py` that leads to something else, which is there, does not name the target. For
`fundep` it does, since a program may be started in another folder. `../<folder>` in a file below the folder
around the target counts for both, wherever it leads, since a line above may change the folder.
A path that leads nowhere counts in four cases: `refs` counts a file's path from its initiative, as said above;
it is the target's path from `.specs`, such as `<initiative>/x.md`; a program holds the end of the target's
path behind a variable; or it is `./x.sh` in a file that names the folder of `x.sh`.
A record settles only what it names in full or by such a path; where that path leads to a file nearer to
the record, it settles that one.

The answer lists under "not searched" what it did not read: the repository that holds the script, when the
working folder and the target lie elsewhere (for a worktree it may be the main checkout), the other
worktrees of the repository and the repositories beside the searched folders, what `--within` leaves out, a
link to a folder elsewhere, and what cannot be opened. Only the last one changes the exit code: no gate but
`coverage` without --per-file passes beside a file or a folder that it could not open. It ends with 2, unless
it found something to stop for: that is 1.

A home folder under git may hold a million files. Past 100,000 files around the project the answer is
exit 2, or exit 1 with what was found until then, and `--within <folder>` names the outermost folder to
search, whatever its size.

What a pass does not prove
--------------------------
These gates read one line after the other, so a pass is no proof that nothing reads the file. They do not
see:
  * `fundep`: a path that the program puts together in a way that no line shows, such as a name that it
    takes from a list or an argument, or a folder in parts in several lines; an import by an alias (`@/x`),
    with the name on a later line, behind another statement, in `python -c` or `python -m`, through
    `importlib` or a changed search path (`sys.path`), of a folder's `__init__.py` or `index.ts`, or in a
    program without an ending; a folder's name behind a variable with nothing after it (`"$S/<name>"`), or
    bare in a program that does not name the folder around it and is no shell script, Python or YAML; and a
    program of a type that the answer does not list.
  * `refs`, in a file elsewhere: a file's bare name (`x.md`, `S/x.md`), also where the file names the
    initiative; the path of a file from its initiative (`<folder>/x.md`) where the file does not name the
    initiative, or names only a page of it (`tasks/BUG-<initiative>.md`), where that path begins with `../` or
    has a folder with a blank in its name, and where the spec folder is not called `.specs`; the rest of that
    path where the file names a deeper folder: `.specs/<initiative>/eval/`, and further down `W4/x.md`; and a
    target that is a FOLDER, behind a name that stands for the initiative's (`S/eval`) or, two or more levels
    below its initiative, by its path from there: `eval/W4` or `eval/W4/x.md` for the target
    `.specs/<initiative>/eval/W4`. Ask for each file in such a folder too. Search for the name of a file or a
    folder by hand before you delete it.
  * `refs`, in a file elsewhere: that path behind `.../`, the initiative's own name in brackets, a name that
    something there has too, or any stand-in but a name in capitals or in angle brackets (`s/`, `Spec/`, `SPEC-DIR/`,
    `{S}/`, `[S]/`, `**S**/`, `./S/`, `/<folder>/x.md`); in other letter case (`Briefs/x.md`), between `~~`, with
    a letter of a script without blanks or, behind a word, another mark than a long dash or an arrow glued before
    it, behind a line break that a JSON text writes out, with braces (`<folder>/{a,b}.md`), with a folder whose
    name holds a sign that ends a path (`br#x/`), or at the start of a file with a byte order mark; and an
    initiative that is named in a link with `%` (`caf%C3%A9`), is written in the decomposed Unicode form (NFD) or
    lies in a folder of its own below `.specs` (`.specs/2026/<initiative>`); and the path from `.specs` with a mark
    glued before it (`_<initiative>/x.md_`, `+<initiative>/x.md`), while the path with `.specs/` counts there.
  * `refs`: a path behind a variable (`"$SPEC/x.json"`) or made of parts (`os.path.join(...)`); a path or a
    bare name from the folder of a `cd` in a line above, of `pushd`, of `cd <repo>/...` or of a second `cd`
    that starts from the first; and a target that is a folder, from any `cd`. Ask `fundep` too, for programs.
    `refs` opens every type.
  * `refs` and `fundep`: a script in UTF-16. `refs` opens no file with a NUL byte near its start.
  * `refs`, `fundep` and `extraction`: a path through a link that gives the target another name; the target's
    own name in other letter case, which a Mac or Windows opens all the same (a folder before it in other case
    is found where the path leads to the target on such a disk, but not behind a variable); one without its
    ending (`[[0001-x]]`), with Markdown's `\\_` or a shell's `\\ ` for a blank; and a file by a pattern
    (`<folder>/*.sh`).
  * `refs`, `fundep` and `extraction`: what lies in `.ai/tmp`, `backups`, `.git` (a hook may run the target),
    `node_modules` or `__pycache__`. `kinds` and `coverage --per-file` leave out the last three alone, and
    name each `node_modules` and `__pycache__`.
  * `refs`, `fundep` and `extraction`: a worktree or a clone beside the project, unless a searched folder
    lies around both. The answer names them; `--within` can name a folder around them, which is then read.
  * `extraction`: what a line means. "First run briefs/x.md" holds no open word and reads as settled, so read
    each line that it prints.
`evidence` cannot tell what a code file does with the symbol: a test, a script or a comment that holds it
reads IMPLEMENTED. In a spec folder it is a sketch and reads SPEC-ONLY, also when the script is started there.

Subcommands
-----------
  census    Per-file tracked/untracked/ignored inventory of a root, plus an exhaustiveness
            assertion: every file on disk must be claimed by exactly one partition. One
            repository is asked: that of the folder that paths are read from. A root that belongs to
            another one, or is a worktree or a submodule, fails, whatever it holds: look there before
            you remove it. A repository below the root fails too, and is named, also when it holds
            no file or git ignores it. An ignored file has no history either, so its entry is flagged
            as an untracked one is; one in a node_modules or __pycache__ folder is counted as a cache
            and flags nothing. Only what lies in a .git folder is left out.
  kinds     Per-file ARTIFACT-KIND classification + completeness assertion. Exits non-zero
            on any file no kind claims. This is the gate the 135 files walked past. A link is a file
            here, whatever it leads to.
  extraction  Is a scaffolding file SPENT? Only if its reasoning already lives in a decision
            record of the project. A brief with no other home is not spent, whatever its session's
            status.
  fundep    Is a path read by an executable (shell array, python literal)? Then it is a
            FUNCTIONAL dependency, not a citation, and moving it breaks a program. The target is
            read as in `refs`. A pass says that no such line was found.
  evidence  Classify a symbol as CODE / SPEC-ONLY / DOC-ONLY / ABSENT in a ref (--ref, default HEAD),
            and flag it if it is shared across several spec directories on disk (a shared
            symbol proves nothing about any one). --spec-root names the folder that holds the specs
            (default .specs); without such a folder nobody looks for a shared symbol and a sketch
            counts as code, and the answer says so. The specs compared are those of the folder that you
            start in and of the folders around it; two of one name count as one. The specs of other
            services, and those below that folder, do not count for it: ask at the project's root and read
            the lines `docs` and `spec`, which name the committed files there, at most five of each kind.
            Search by hand for the rest and for a spec that is not committed. The symbol is searched as a
            fixed string, never as a pattern. A hit in a file type counted as neither code nor
            documentation is NO VERDICT; --code-suffix counts a type as code.
  refs      Inbound-reference sweep for a deletion target, using a working-tree walk of
            every non-binary file -- `git grep` reads the index and cannot see untracked
            files. One that is not on the disk could not be measured, unless git still knows it:
            then what is found are references to a file that is gone, and nothing found says nothing
            of a file that was renamed. A link to the target is a reference too. The lines of the clean-up
            plan that --plan names are printed as expected and not counted. The record that settles a brief is
            counted: read it, and repoint it once the brief is gone. So is a file that goes in the same
            clean-up, since the files of one initiative name each other and only a person knows which of
            them stay: Step 5.5a of the skill says how the plan writes such a row. The same holds for `fundep`.
  coverage  Assert that the plan document dispositions every folder directly under a root or, with
            --per-file, every FILE under it, so a partial audit cannot present itself as a complete
            one. Without --per-file it counts folder names only: it looks into none of the folders and
            says nothing of one that it cannot open. A name after a slash is the end of
            a path: the plan for `b/spec.md` does not cover `a/spec.md`. A bare name counts where no
            other entry has it.

Exit codes: 0 = gate passed, 1 = gate failed, 2 = usage error, or a search that could not run
(a ref that does not resolve, a `git grep` that failed, a census whose listing failed): never
read a 2 as ABSENT, as untracked or as a pass. A target of refs, fundep or extraction that neither
the disk nor git holds ends with 2, and so does one with a repository around the project that is too
large to search, unless something was found before the limit: that is 1. So does each gate that found nothing to stop
for and could not open a file or a folder that it had to read; `coverage` without --per-file reads the plan
and the names of the folders directly under the root, no more. The census also stops with 2
while GIT_DIR, GIT_WORK_TREE, GIT_COMMON_DIR or GIT_INDEX_FILE is set, as in a git hook. Every other gate
asks the repository of the folder it reads and uses none of the four. An option that takes a value is
refused when it is given twice; only --code-suffix may repeat.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import ntpath
import os
import posixpath
import re
import shlex
import stat
import subprocess
import sys
import unicodedata
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

# Extensions treated as CODE for implementation evidence. A hit in a documentation file --
# above all a README -- is documentation OF the thing, not the thing. A 2026-08-09 run
# scored 34 specs "implemented" and 14 of those hits were in README.md files. The list stays
# an allowlist on purpose: a list derived as "everything but documentation" would count data
# and generated files as code. A hit in a type on neither list (a C# file, say) is NO VERDICT
# until the caller names that type with --code-suffix.
CODE_SUFFIXES = frozenset(
    {".py", ".ts", ".tsx", ".js", ".sql", ".toml", ".yaml", ".yml"}
)
DOC_SUFFIXES = frozenset({".md", ".txt", ".rst"})

# git treats a file as binary when a NUL byte shows up in this many leading bytes; the
# reference sweeps below skip such files exactly as `git grep -I` does.
BINARY_SNIFF_BYTES = 8000

# In a program of these types `fundep` counts a folder's bare name in a line with a slash. In any other, as
# in `import { auth } from "./lib"` or a rule `auth: src/a.c`, it is a word unless the program also names the
# folder around it.
BARE_NAME_SUFFIXES = frozenset(
    {".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd", ".py", ".yaml", ".yml"}
)

# Reference sweeps skip these: archives and scratch, where a stale pointer is expected and
# rewriting one would falsify a historical record.
ARCHIVE_MARKERS = (
    "/.ai/tmp/",
    "/backups/",
    "/.git/",
    "/node_modules/",
    "/__pycache__/",
)

# What `fundep` reads as a program: by the ending, by the name, and a file without an ending that starts
# with `#!`. The answer prints both lists, because a program of another type is not opened.
PROGRAM_SUFFIXES = (
    ".sh",
    ".bash",
    ".zsh",
    ".ps1",
    ".bat",
    ".cmd",
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".mk",
    ".yaml",
    ".yml",
)
PROGRAM_NAMES = (
    "Makefile",
    "GNUmakefile",
    "makefile",
    "Dockerfile",
    "justfile",
    "package.json",
)

# The decision records that `extraction` reads when no `--records` is given.
RECORD_GLOBS = (
    "topology.md",
    "roadmap.md",
    "execution-plan.md",
    "forward-plan.md",
    "*changelog*.md",
    "*DECISION*.md",
)

# Folders that only a tool fills, and fills again. The census counts what git ignores in them and
# flags nothing for it: else each folder with a Python script that has run would read MIXED. No other
# cache is listed, since it is one row of the census. `backups` and `.ai/tmp` are no caches: what
# someone put there may exist nowhere else.
CACHE_FOLDERS = frozenset({"node_modules", "__pycache__"})

# How many files a sweep reads around the working folder, which it always reads in full. A home folder
# under git holds a million, and the gates are run once per file: 200,000 took 40 seconds. Past this
# the answer is "could not measure", never a pass, and `--within` names the folder to stop at.
FILES_AROUND = 100_000

# Files whose citation of a spec makes that spec an authority (a decision record), not a
# disposable implementation artifact. A 2026-08-09 run nearly deleted a decision
# record that CLAUDE.md names as the authority for a shipped skill's core policy.
AUTHORITY_FILES = ("CLAUDE.md", "AGENTS.md")

# ---------------------------------------------------------------------------
# THE ARTIFACT-KIND AXIS
# ---------------------------------------------------------------------------
# Each kind pairs with the condition that ENDS ITS LIFE. The disposition is the conjunction:
# a kind alone never authorises a move. `LIFE_END` text is printed next to every row so a
# plan cannot quote a kind without quoting what would have to be true to act on it.
KIND_DECISION = "decision-record"
KIND_SLICE_SPEC = "slice-spec"
KIND_SCAFFOLDING = "scaffolding"
KIND_ROLLBACK = "rollback-anchor"
KIND_INSTRUMENT = "instrument"
KIND_RESULT = "result"

LIFE_END: dict[str, str] = {
    KIND_DECISION: "NOTHING ends it. It is the durable why -- keep, always. Status transition only",
    KIND_SLICE_SPEC: (
        "step 4a: the deliverable exists in CODE (`evidence` = IMPLEMENTED) -- and no recorded "
        "Shipped specs choice keeps it (step 4b)"
    ),
    KIND_SCAFFOLDING: "the session returned AND its reasoning is in a decision record (`extraction`)",
    KIND_ROLLBACK: "the change it reverts is DEPLOYED **and** VALIDATED -- operator-confirmed",
    KIND_INSTRUMENT: "every documented invocation is spent: none future-scheduled, none open",
    KIND_RESULT: "the claim it supports is closed",
}

# Ordered, first match wins. Deliberately conservative: anything these do not name is
# UNCLASSIFIED and fails the gate. Forcing an explicit declaration is the whole point --
# a default bucket is how 135 files got a disposition nobody chose.
DEFAULT_KIND_RULES: tuple[tuple[str, str], ...] = (
    # Every doc-shaped rule is pinned to a doc EXTENSION. Measured while building this gate:
    # an unpinned `*changelog*` claimed an edit-applying script in a pending-edits folder as a
    # decision-record, hiding a script from the instrument checks. A name pattern must never
    # outrank what the file actually is.
    (KIND_DECISION, "topology.md"),
    (KIND_DECISION, "roadmap.md"),
    (KIND_DECISION, "execution-plan.md"),
    (KIND_DECISION, "forward-plan.md"),
    # The clean-up's own two files: they say what was removed, and why.
    (KIND_DECISION, "cleanup-plan.md"),
    (KIND_DECISION, "cleanup.md"),
    (KIND_DECISION, "*changelog*.md"),
    (KIND_DECISION, "*DECISION*.md"),
    (KIND_DECISION, "*-decision.md"),
    (KIND_DECISION, "*ADR*.md"),
    (KIND_DECISION, "*PDR*.md"),
    # Slice specs: the shape spec-driven-dev emits.
    (KIND_SLICE_SPEC, "requirements.md"),
    (KIND_SLICE_SPEC, "design.md"),
    (KIND_SLICE_SPEC, "tasks.md"),
    (KIND_SLICE_SPEC, "spec.md"),
    (KIND_SLICE_SPEC, "overview.md"),
    (KIND_SLICE_SPEC, "test-plan.md"),
    (KIND_SLICE_SPEC, "test-cases.md"),
    (KIND_SLICE_SPEC, "checklist.md"),
    # Session scaffolding: describes no code, so step 4a can never reach it.
    (KIND_SCAFFOLDING, "briefs/*.md"),
    (KIND_SCAFFOLDING, "*dispatch*.md"),
    (KIND_SCAFFOLDING, "*edit-sheet*.md"),
    (KIND_SCAFFOLDING, "*orchestrator-handoff*.md"),
    (KIND_SCAFFOLDING, "*pending-edits/*.md"),
    # Rollback anchors: byte captures and the manifests that pin them.
    (KIND_ROLLBACK, "*.sha256"),
    (KIND_ROLLBACK, "*.txt"),
    # Instruments: anything executable.
    (KIND_INSTRUMENT, "*.py"),
    (KIND_INSTRUMENT, "*.sh"),
    # Results: machine-readable outputs.
    (KIND_RESULT, "*.json"),
    (KIND_RESULT, "*.sql"),
    (KIND_RESULT, "*.csv"),
)

# Markers inside a file that make it PENDING regardless of kind -- its own text says its
# work has not happened. Measured: one deferred-gate brief opens
# "DO NOT RUN THIS YET ... scheduled ~2 weeks after the prompt upload" and literally invokes
# two measurement scripts by repo-root-relative path. Archiving either would have broken a
# session that has not run.
PENDING_MARKERS = (
    "DO NOT RUN THIS YET",
    "DO NOT RUN YET",
    "not yet run",
    "scheduled for",
    "after the prompt upload",
    "after deploy",
    "must be sequenced",
)

# Markers on the CITING line. A decision record that mentions a brief as still-open is not
# evidence the brief is spent -- it is evidence of the opposite, and it reads as a citation
# either way. Measured: a roadmap cited a brief as "**OPEN.** Sent to settle ... Blocks the
# gate", and a citation-counting gate scored that brief SPENT.
OPEN_STATE_MARKERS = (
    "open",
    "pending",
    "blocks",
    "blocked",
    "awaiting",
    "unresolved",
    "not yet",
    "todo",
    "still to",
    "in progress",
    "planned",
    "queued",
    "to run",
    "not done",
    "starts after",
    "next session",
)

MANIFEST_NAME = "cleanup-kinds.txt"

# Settings that make git answer for the repository or index they name, not for the folder's own, and they
# win over `-C`. A git hook hands some of them to every program it starts, so no git here gets one
# (`git_environment`): from a hook of another repository, what that one holds read as code of the project.
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


# What the system answers for a path that leads to nothing. On Windows also: a drive that is not ready, a
# name that no file can have and a link that leads nowhere.
_NOTHING = (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP)
_NOTHING_ON_WINDOWS = (21, 123, 1921)


def _mode(path: Path, *, link: bool = False) -> int:
    """The mode of what `path` leads to, or with `link` of `path` itself; 0 where nothing is there. Raises
    OSError where this user may not look. `exists`, `is_dir`, `is_file` and `is_symlink` of `Path` did so up
    to Python 3.13 and say False from 3.14 on, which would read as "it is not there"."""
    try:
        return (os.lstat(path) if link else os.stat(path)).st_mode
    except ValueError:  # a name that no file can have
        return 0
    except OSError as error:
        windows = getattr(error, "winerror", None)
        if error.errno in _NOTHING or windows in _NOTHING_ON_WINDOWS:
            return 0
        raise


def _top_of(folder: Path) -> Path | None:
    """The top folder of the repository around `folder`. As for git, an empty `.git` folder is none."""
    for around in (folder, *folder.parents):
        entry = around / ".git"
        try:
            mode = _mode(entry)
            if stat.S_ISREG(mode) or (stat.S_ISDIR(mode) and any(entry.iterdir())):
                return around
        except PermissionError:  # it is there, and git will say that it cannot be read
            return around
    return None


def _repositories_around(folder: Path) -> list[Path]:
    """The top folders of all repositories around `folder`, the innermost first."""
    tops: list[Path] = []
    for around in (folder, *folder.parents):
        if _top_of(around) == around:
            tops.append(around)
    return tops


def _is_part(folder: Path, top: Path) -> bool:
    """Does the repository `top` hold a file of `folder`, which lies in it? A home folder under git may
    hold the plugin and ignore each project below it: nothing it holds is theirs. A `.specs` is judged by
    the folder that holds it, since a project may ignore its own. No answer from git is a no: a yes lets
    more go."""
    parts = folder.relative_to(top).parts
    if ".specs" in parts:
        parts = parts[: parts.index(".specs")]
    if not parts:
        return True
    try:
        return bool(git(top, "ls-files", "-z", "--", f":(literal){'/'.join(parts)}"))
    except OSError:
        return False


def _root_for(folder: Path) -> Path:
    """The folder that paths are read from when the script is started in `folder`: `folder` itself.

    Only a copy of the script in the same repository, which may be started in any folder of it, reads
    them from the top. Another repository that holds the script, such as a `~/.claude` under git,
    holds nothing of the project.
    """
    ours, its = _top_of(folder), _top_of(Path(__file__).resolve().parent)
    if ours is None or its is None or not ours.samefile(its):
        return folder
    return its if _is_part(folder, ours) else folder


def repo_root() -> Path:
    """The root of the gates that look into a folder.

    Never hardcode an absolute path: drive letter, username and clone location all
    differ per engineer.
    """
    return _root_for(Path.cwd())


def _ways_here() -> list[Path]:
    """The working folder as the disk has it and, where it was reached through a link, as the shell
    or the `.specs` of the script's repository leads to it. A `.specs` may be a link to a folder
    elsewhere, and only such a path shows the project around it."""
    here = Path.cwd()
    ways = [here]
    shell = Path(os.environ.get("PWD", ""))
    if shell.is_absolute() and stat.S_ISDIR(_mode(shell)) and shell.samefile(here):
        ways.append(shell)
    its = _top_of(Path(__file__).resolve().parent)
    if its is not None and stat.S_ISDIR(_mode(its / ".specs")):
        linked = (its / ".specs").resolve()
        if here.is_relative_to(linked):
            ways.append(its / ".specs" / here.relative_to(linked))
    return list(dict.fromkeys(ways))


def project_root() -> Path:
    """The folder whose code and records may allow a delete. A `.specs` that is a repository of its own
    holds no code, so from there it is the project around it."""
    for way in reversed(_ways_here()):
        top = _top_of(way)
        if top is not None and top.name == ".specs":
            return _root_for(top.parent)
    return repo_root()


def _written_out(text: str) -> str:
    """`text` of a page with each control character but the tab written out: a terminal acts on one."""
    return "".join(
        f"\\x{ord(one):02x}"
        if unicodedata.category(one) == "Cc" and one != "\t"
        else one
        for one in text
    )


def _rows(label: str, rows: list[str]) -> str:
    return "\n".join(
        f"  {'' if number else label:<12}{' ' if number else ':'} {row}"
        for number, row in enumerate(rows)
    )


def _searched(*folders: Path, label: str = "") -> str:
    rows = [folder.as_posix() for folder in folders]
    if rows and not label and "GIT_DIR" in os.environ:
        rows[-1] += "; GIT_DIR is set and is not used"
    return _rows(label or "searched in", rows)


def _holder_aside(folders: Collection[Path]) -> list[str]:
    """The repository that holds this script, when it is none of the searched `folders`: with
    `~/.claude` under git its transcripts would name every target. The answer says that it was not read:
    it may also be the main checkout of the worktree that the script is started in."""
    its = _top_of(Path(__file__).resolve().parent)
    if its is None or any(_as_listed(its).is_relative_to(one) for one in folders):
        return []
    return [
        f"{_as_listed(its).as_posix()} (it holds this script, the working folder lies elsewhere)"
    ]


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


def git_environment() -> dict[str, str]:
    """This process's environment without the settings that name a repository or an index (PINNED). The
    index of a commit under way is left out too: a file is safe once the project's own index holds it."""
    return {name: value for name, value in os.environ.items() if name not in PINNED}


def git(folder: Path, *args: str) -> list[str]:
    """Run a git command in `folder` and return the names it prints with `-z`. Without `-z` git puts
    a name that holds a quote, a tab or a line break in quotes, and it is no name on the disk.
    Raises OSError on any exit but 0, since a failed listing read as 'no rows' calls a tracked file
    untracked. No file monitor starts: the repository can name any program as one."""
    proc = subprocess.run(
        [find_program("git"), "-c", "core.fsmonitor=", "-C", str(folder), *args],
        capture_output=True,
        env=git_environment(),
    )
    if proc.returncode != 0:
        # A long text is cut at its front: git says why it stopped, and what to do, at the end.
        message = " ".join(proc.stderr.decode("utf-8", "replace").split())[-1000:]
        raise OSError(
            f"git {args[0]} in {folder}: exit {proc.returncode}: {message or 'no message'}"
        )
    return [os.fsdecode(name) for name in proc.stdout.split(b"\0") if name]


def _resolves_to_commit(root: Path, ref: str) -> bool:
    """Does `ref` name a commit? `git grep` against a ref git cannot resolve prints nothing, which
    would read as ABSENT -- the one verdict that must never come from a command that did not
    run. A leading dash is refused as an option, not a ref."""
    if not ref or ref.startswith("-"):
        return False
    proc = subprocess.run(
        [
            find_program("git"),
            "-c",
            "core.fsmonitor=",
            "-C",
            str(root),
            "rev-parse",
            "--verify",
            "--quiet",
            f"{ref}^{{commit}}",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=git_environment(),
    )
    return proc.returncode == 0


def _git_grep_files(root: Path, symbol: str, ref: str) -> tuple[list[str], str | None]:
    """(`ref:path` rows for the files of `ref` whose text holds `symbol`, why git could not search).

    The symbol is a fixed string. `-F` keeps a dot, a star or a bracket from being pattern
    syntax (a dotted symbol matched a different word, and a bracketed one made git fail), and
    `-e` keeps a symbol that begins with dashes from being read as an option. `git grep` exits 0
    on a hit and 1 on none; any other status means it did not search. `cmd_evidence` would read an
    empty list as ABSENT, the one verdict that must never come from a command that did not run,
    so the reason is returned instead.
    """
    proc = subprocess.run(
        [
            find_program("git"),
            "-c",
            "core.fsmonitor=",
            "-C",
            str(root),
            "grep",
            "-l",
            "-z",
            "-I",
            "-F",
            "-e",
            symbol,
            ref,
            "--",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=git_environment(),
    )
    if proc.returncode not in (0, 1):
        message = " ".join(proc.stderr.split())[:200] or "no message"
        return [], f"exit {proc.returncode}: {message}"
    return [row for row in proc.stdout.split("\0") if row], None


def _read_text_unless_binary(path: Path) -> str | None:
    """The file's text, or None when `git grep -I` would skip it as binary. Raises OSError."""
    with path.open("rb") as file:
        data = file.read(BINARY_SNIFF_BYTES)
        if b"\0" in data:
            return None
        data += file.read()
    return data.decode("utf-8", errors="replace")


# What follows a name that is only the beginning of a longer one: `notes.md` in `notes.md.bak`.
_NAME_GOES_ON = re.compile(r"[-._]*[^\W_]")


def _whole_places(
    text: str, name: str, others: Collection[str] = (), joined: str = "_-."
) -> Iterator[int]:
    """Where `name` stands in `text` as a whole name, and not only as a part of a longer one.

    A longer one is a word (`billing-v2` holds `billing`) or, since a name may hold a space, one of
    `others`. A path that ends in the name holds it whole, unless `joined`, the characters that tie
    what stands before to the name, has the slash too. Markdown's `_name_` holds it whole."""

    def longer(at: int, end: int) -> bool:
        before = text[max(0, at - 1) : at]
        if before == "_" == text[end : end + 1]:
            before = text[max(0, at - 3) : at].rstrip("_")[-1:]
        if before.isalnum() or (before and before in joined):
            return True
        if _NAME_GOES_ON.match(text, end):
            return True
        return any(
            text.find(other, max(0, end - len(other)), at + len(other)) >= 0
            for other in others
            if name in other and other != name
        )

    at = text.find(name)
    while at >= 0:
        if not longer(at, at + len(name)):
            yield at
        at = text.find(name, at + 1)


def _stands_whole(
    text: str, name: str, others: Collection[str] = (), joined: str = "_-."
) -> bool:
    """Does `name` stand in `text` as a whole name?"""
    return next(_whole_places(text, name, others, joined), None) is not None


# The text of a path in a line. A blank ends it too: a path through a folder with a blank in its name is
# known only by its whole text.
_PATH_CHAR = r"[^\s\"'`()<>\[\]{}|,;:=*?$%&#!@~“”„«»‘’、。，（）「」]"
_PATH_TEXT = re.compile(rf"{_PATH_CHAR}+")

# A change of folder before a command, also behind a variable or a call: `cd "$ROOT/<folder>" && bash x.sh`.
_CD = re.compile(rf"\bcd\s+[\"'`]?(?:[$~][^/&;|]*/)?({_PATH_CHAR}+)")

# A command that changes the folder, wherever it leads: `cd "$WORK"`, `cd -`, `pushd x`, `git -C x`.
_MOVES = re.compile(r"(?<![\w/-])(?i:cd|chdir|pushd|popd|set-location)(?![\w-])|\s-C\b")

# What a program writes between two parts of a path: `"billing", "x.json"` or `"billing" / "x.json"`.
_PARTS = re.compile(r"""["']\s*[,/]\s*[bfru]*["']""")

# What a program fills in, or a batch file reads as its own folder: `'%s/x' % HERE`, `%~dp0x`.
_HOLE = re.compile(r"%s|%~dp0")

# What an import names, in Python and in JavaScript.
_IMPORT = re.compile(r"\s*(?:from\s+([\w.]+)\s+)?import\s+\(?([\w.,\s]*)")
_REQUIRE = re.compile(r"""\b(?:from|import|require)\s*\(?\s*["']([^"']+)["']""")
_MODULE = re.compile(r"\.[cm]?[jt]sx?$")

# Behind one of these the beginning of a path is not in the text: `$HERE/x`, `${HERE}/x`, `$(pwd)/x`,
# `"$HERE"/x`, `HERE + "/x"`, `%HERE%\x`, `*/x`.
_BUILT = tuple("$~})\"'`%*")

# What a page sets for a folder and writes before a path from there: `S/x.md`, `<spec folder>/x.md`.
_SIGN = re.compile(r"(?<![^\W_]|/)(?:[A-Z][A-Z0-9_]*|<[^<>/]+>)/")

# What may stand before the first name of a path and be no part of it: `_briefs/x.md_`, `+briefs/x.md`, and,
# behind a word too, a long dash or an arrow. `\2`, which stands for a sign, is one of these marks.
_GLUED = re.compile(
    r"(?:[^/]*[\u2012-\u2015\u2190-\u21ff\u27f0-\u27ff\u2900-\u297f])?(?:[^\w./\\]|_)*"
)

# A name that follows the target's own and goes on as the name of another folder: `-v2/` in `billing-v2/x`.
# Only ASCII letters count, since a script without blanks sets its words right behind a path.
_ANOTHER_FOLDER = re.compile(r"[-._]?[A-Za-z0-9][\w.-]*/")


def _path_from(root: Path, target: str) -> str:
    """The path of `target` from `root`: "." for `root` itself, "" for one outside it. The disk says
    what lies in `root`, because a full path may come through a link."""
    full = _full(root / target)
    for above in (full, *full.parents):
        if above.exists() and above.samefile(root):
            return full.relative_to(above).as_posix()
    return ""


def _full(path: Path) -> Path:
    """The full path of `path` through no link but `path` itself."""
    if path.name in ("", ".."):
        return Path(os.path.realpath(path))
    return Path(os.path.realpath(path.parent)) / path.name


def _as_listed(path: Path) -> Path:
    """The full path with each name as its folder lists it. A disk that ignores letter case finds
    `Billing` for `billing`, and one letter may have two Unicode forms: no line that writes one holds
    the other."""
    full = _full(path)
    listed = Path(full.anchor)
    for part in full.parts[1:]:
        # A name that is not there, or a folder that may not be listed, stays as it was typed.
        with contextlib.suppress(OSError):
            entries = os.listdir(listed)
            if part not in entries:
                same = unicodedata.normalize("NFC", part).casefold()
                part = next(
                    entry
                    for entry in [*entries, part]
                    if unicodedata.normalize("NFC", entry).casefold() == same
                    and (listed / entry).samefile(listed / part)
                )
        listed /= part
    return listed


def _git_holder(path: Path) -> str:
    """Where git holds `path`, which is not on the disk: "" when nowhere.

    A target that git knows is measured without its files, because Step 4b sweeps again once a file is
    removed, to find what still names it. The index knows a file that only the disk lost, the history
    of HEAD one that `git rm`, `git mv` or a commit took away."""
    folder, name = _git_name(path)
    if git(folder, "ls-files", "-z", "--", name):
        return "the index"
    # Without --full-history git passes over a side branch that added the file and took it away.
    newest = ("rev-list", "-n1", "--full-history", "HEAD", "--", name)
    return "the history of HEAD" if git(folder, *newest) else ""


def _git_name(path: Path) -> tuple[Path, str]:
    """The nearest folder above `path` that is there, and `path` as git is asked for it from there."""
    folder = path.parent
    while not stat.S_ISDIR(_mode(folder)):
        folder = folder.parent
    return folder, f":(literal){path.relative_to(folder).as_posix()}"


def _was_file(path: Path) -> bool:
    """Did git hold `path`, which is not on the disk, as a file? The index says so by its name, or else the
    newest commit that changed it. A folder shows as the files in it."""
    folder, name = _git_name(path)
    found = git(folder, "ls-files", "-z", "--", name) or git(
        folder,
        *("log", "-n1", "--no-show-signature", "--no-merges", "--full-history"),
        *("--no-renames", "--format=", "--name-only", "--relative", "-z"),
        *("HEAD", "--", name),
    )
    return path.relative_to(folder).as_posix() in found


_CUT = "only a part of it: too many files"

# What the readers of a target are not looked for in; each answer says so.
_LEFT_OUT = "not what lies in .ai/tmp, backups, .git, node_modules or __pycache__"

_SHUT = "it cannot be opened"


@dataclass
class _Sweep:
    """Where and under which names the readers of a target are looked for.

    A sweep compares text, so a folder that is not read or a name that is not known finds nothing, and
    nothing found reads as a pass. So what names the target counts in each repository around the
    working folder and around the target, up to the outermost, wherever the script lies."""

    here: Path  # where paths are read from
    folders: list[Path]  # `here` and what lies in it, then the innermost first
    target: Path
    held: str  # where git holds a target that is not on the disk, else ""
    leads: list[Path]  # the target by each way that leads to it
    typed: list[str]  # names that count in every file
    names: dict[Path, list[str]]  # names that count in the files below a folder
    paths: dict[Path, list[str]]  # those from each folder above it, and in full
    project: Path  # the repository around the working folder, or that folder
    own: list[Path]  # where a record may allow a delete
    left: list[Path]  # repositories around that `--within` leaves out
    most: int | None = FILES_AROUND
    gone_file: bool = (
        False  # git says that the target, which is not on the disk, was a file
    )
    cut: str = field(default="", init=False)  # why not every file was read
    less: str = field(default="", init=False)  # the call that reads fewer files
    unread: dict[str, list[Path]] = field(default_factory=dict, init=False)  # by reason
    sure: bool = field(default=False, init=False)  # one hit can only mean this target
    called: list[str] = field(init=False)  # what a line that names the target holds
    longer: list[str] = field(init=False)  # neighbours whose name begins with its own
    ways: set[str] = field(init=False)  # `leads` as text
    led: dict[str, bool] = field(default_factory=dict, init=False)  # places looked up
    stood: dict[tuple[Path, str], bool] = field(default_factory=dict, init=False)
    links: list[Path] = field(default_factory=list, init=False)  # to the target
    short: set[str] = field(init=False)  # its path from `.specs`, unless it is one word
    inner: list[tuple[Path, str, str]] = field(init=False)  # `.specs`, initiative, path

    def __post_init__(self) -> None:
        own = self.target.name
        last = {own, *(Path(one).name for one in self.typed)} - {"", ".."}
        # As typed too: a name may hold both Unicode forms and so be neither of them.
        forms = [form for one in sorted(last) for form in (one, *_forms(Path(one)))]
        self.called = list(dict.fromkeys(forms))
        beside: list[str] = []
        with contextlib.suppress(OSError):
            beside = os.listdir(self.target.parent)
        self.longer = [one for one in beside if one.startswith(own) and one != own]
        self.ways = {_forms(one)[0] for one in (self.target, *self.leads)}
        self.short = {
            _forms(way.relative_to(top))[0]
            for way in (self.target, *self.leads)
            for top in way.parents
            if top.name == ".specs" and top != way.parent
        }
        self.inner = []
        for way in dict.fromkeys((self.target, *self.leads)):
            for top in way.parents:
                name, _, inner = _forms(way.relative_to(top))[0].partition("/")
                if top.name == ".specs" and "/" in inner:
                    self.inner.append((top, name, inner))

    def files(self) -> Iterator[Path]:
        """Each file outside the target, once. Archives and scratch are left out by the path from the
        innermost folder: the project may itself lie in a `backups`."""
        done: set[Path] = {self.target}
        around = 0
        for top in self.folders:
            for folder, below, names in os.walk(top, onerror=self._note_folder):
                at = Path(folder)
                rel = f"/{at.relative_to(top).as_posix()}/".replace("/./", "/")
                self.links += [
                    at / one for one in (*below, *names) if self._leads_in(at / one)
                ]
                below[:] = [
                    name
                    for name in below
                    if at / name not in done
                    and not any(m in f"{rel}{name}/" for m in ARCHIVE_MARKERS)
                    and not self._is_link(at / name)
                ]
                if not top.is_relative_to(self.here):
                    around += len(names)
                    if self.most is not None and around > self.most:
                        self._stop_at(top, done)
                        return
                for name in names:
                    path = at / name
                    if path != self.target and self._is_file(path):
                        yield path
            done.add(top)

    def note(self, path: Path, reason: str = _SHUT) -> None:
        """`path` was not read: the answer says so."""
        self.unread.setdefault(reason, []).append(path)

    def _note_folder(self, error: OSError) -> None:
        self.note(Path(os.fsdecode(error.filename)))

    def _is_link(self, folder: Path) -> bool:
        """Is `folder` a link, which is not followed? What lies in a searched folder is read there."""
        if not stat.S_ISLNK(_mode(folder, link=True)):
            return False
        real = Path(os.path.realpath(folder))
        if not any(real.is_relative_to(top) for top in self.folders):
            self.note(folder, "a link to a folder elsewhere")
        return True

    def _leads_in(self, path: Path) -> bool:
        """Is `path` a link to the target or to what lies in it?"""
        return (
            os.path.islink(path)  # and no error where the folder cannot be entered
            and path != self.target
            and Path(os.path.realpath(path)).is_relative_to(self.target)
        )

    def _is_file(self, path: Path) -> bool:
        try:
            return stat.S_ISREG(path.stat().st_mode)
        except FileNotFoundError:  # a link to nothing
            return False
        except OSError:
            self.note(path)
            return False

    def _stop_at(self, top: Path, done: set[Path]) -> None:
        """The search ends in `top`, which holds too many files; `done` are the folders read before."""
        for one in self.folders:
            if one not in done:
                self.note(one, _CUT if one == top else "not reached")
        whole = Path(os.path.commonpath(self.folders))
        self.cut = (
            f"{top.as_posix()}, a repository around the working folder or the target, has over"
            f" {self.most:,} more files.\n"
            f"      --within {shlex.quote(whole.as_posix())} reads them all, however long that takes."
        )
        for folder in reversed(self.folders):
            if folder in done and all(
                one.is_relative_to(folder) for one in (self.here, self.target)
            ):
                self.less = (
                    f"\n      --within {shlex.quote(folder.as_posix())} reads that folder alone:"
                    f" a reader elsewhere in {whole.as_posix()} is then not seen."
                )
                break

    def is_own(self, path: Path) -> bool:
        """Is `path` a file of the project, whose record may allow a delete?"""
        return any(path.is_relative_to(folder) for folder in self.own)

    def shown(self, path: Path) -> str:
        """`path` from the folder that paths are read from, or in full when it lies around it."""
        inside = path.is_relative_to(self.here)
        return (path.relative_to(self.here) if inside else path).as_posix()

    def names_for(self, path: Path) -> list[str]:
        """The names by which the file `path` can name the target."""
        return list(dict.fromkeys([*self.typed, *_known(self.names, path)]))

    def paths_for(self, path: Path) -> list[str]:
        """The target's path from each folder that holds the file `path` and the target. Written there
        it means the target; the same words in another folder mean what lies in that."""
        return _known(self.paths, path)

    def may_name(self, text: str) -> bool:
        """Does `text` hold a name of the target at all? Asked first, since most files do not."""
        if any(one in text for one in self.called):
            return True
        # A link writes a name with a blank or a letter that is not plain in another way.
        plain = re.fullmatch(r"[\w.~-]+", self.target.name, re.ASCII)
        return not plain and any(one in _decoded(text) for one in self.called)

    def is_named(self, line: str, path: Path, named: bool) -> bool:
        """Does this line of the file `path` name the target, or what lies in it? `named` says that the file
        names the target's folder."""
        return any(
            self.is_led(one, path, named)
            or self.is_cited(one, path)
            or any(self._is_known(name, one, path) for name in self.names_for(path))
            for one in _readings(line)
        )

    def is_run(self, line: str, path: Path, named: bool) -> bool:
        """Does this line of the program `path` read the target? `named` says that the program names the
        target's folder. No path that leads elsewhere is passed over here: a program reads it from the
        folder where it is started, which its text does not show."""
        lines = _readings(_HOLE.sub("$/", line))
        for one in dict.fromkeys([*lines, *(_PARTS.sub("/", each) for each in lines)]):
            if self.is_led(one, path, named) or self._is_built(one, path, named):
                return True
            if self.is_cited(one, path):
                return True
        if self.is_folder() and path.suffix not in BARE_NAME_SUFFIXES and not named:
            return False
        # A program addresses a file by its path, so its bare name counts here only beside a slash.
        return "/" in line and any(
            self.is_end(line, name) for name in self.names_for(path)
        )

    def is_led(self, line: str, path: Path, named: bool = False) -> bool:
        """Does a path in this line of the file `path` lead to the target on the disk?

        `./` and `../` are followed from the file's own folder. A path without them is, too, and from
        each folder around that. A file's bare name counts beside the file alone, since many files share
        one, and a folder's name is a word unless a slash and something that lies in the folder follow. A
        path to a file is followed from the folder of a `cd` in the line, too.

        A path that leads nowhere leads to the target where it is its path from `.specs`, and as `./x`
        where the file is `named` to name the target's folder."""
        moved = [
            above
            / re.sub(
                r"[\\/]{2,}", "/", one
            )  # `\\host\share` is a path of another machine
            for one in _CD.findall(line)
            for above in path.parents
        ]
        for before, way, rest in self._paths_in(line):
            if before in ("$", "~"):
                continue
            folders = [path.parent]
            if "/" in way:
                if way.split("/", 1)[0] not in ("", ".", ".."):
                    folders = list(path.parents)
            elif self.is_folder():
                # Each initiative may have a folder of that name: in a file elsewhere it is that file's own.
                near = named or not self.short or self.target.parent in path.parents
                if rest is not None and near and self._is_below(rest, path):
                    return True
                continue
            if any(self._is_it(folder, way) for folder in (*folders, *moved)):
                return True
            end = re.sub(r"^(?:\.\.?/)+", "", way)
            lost = not any(os.path.lexists(folder / way) for folder in folders)
            if lost and _forms(Path(end))[0] in self.short:
                return True
            # A program may change into the folder, and a file of that name may lie beside it too.
            aside = named and end == self.target.name and not self.is_folder()
            if aside and end != way and (lost or path.suffix not in DOC_SUFFIXES):
                return True
        return False

    def _paths_in(
        self, line: str, goes_on: re.Pattern[str] = re.compile("[-._]*[A-Za-z0-9\0]")
    ) -> Iterator[tuple[str, str, str | None]]:
        """For each path of `line` that has the target's name as a part: the character before it, the path
        up to that name, and what follows behind a slash. `goes_on` says when a name is a longer one."""
        name = self.target.name
        for one in self.longer:  # `<name> v2/x.md` holds no path to `<name>`
            if " " in one:
                line = line.replace(f"{one}/", "\1/")
        for one in self.called:  # a name may hold a blank, which a link writes `%20`
            line = line.replace(one, "\0")
        for found in _PATH_TEXT.finditer(line):
            if "\0" not in found[0]:
                continue
            # Two slashes begin a web address, which Windows takes for a folder of another machine.
            parts = re.sub("/{2,}", "/", found[0]).split("/")
            if parts[0] in ("_..", "_."):  # Markdown's `_../name_`
                parts[0] = parts[0][1:]
            for at, part in enumerate(parts):
                own = part.lstrip("_") if at == 0 else part
                if own != "\0":
                    more = own[1:]
                    if (
                        at < len(parts) - 1
                        or not own.startswith("\0")
                        or goes_on.match(more)
                        or name + more in self.longer
                    ):
                        continue
                way = "/".join([*parts[:at], name]).replace("\0", name)
                rest = "/".join(parts[at + 1 :]).replace("\0", name)
                before = line[max(0, found.start() - 1) : found.start()]
                yield before, way, rest if at < len(parts) - 1 else None

    def _is_it(self, folder: Path, text: str) -> bool:
        """Does the path `text`, read from `folder`, lead to the target?"""
        place = os.path.normpath(folder / text)
        if place not in self.led:
            led = _forms(Path(place))[0] in self.ways
            if not led and not self.held:
                with contextlib.suppress(OSError, ValueError):
                    led = os.path.samefile(place, self.target)
            self.led[place] = led
        return self.led[place]

    def _is_below(self, rest: str, path: Path) -> bool:
        """Does `<name>/<rest>` in the file `path` mean the target, a folder of that name? Not where it
        leads to something else from a folder around the file, as `<name>/invoice.py` does to code. One that
        leads nowhere does, whatever it looks like: a run may write it there later, and in a script without
        blanks the next word belongs to `<rest>`."""
        rest = rest.rstrip("/._-")
        inside = self.target / rest
        if self.target.parent not in path.parents:  # there the name alone is a word
            way = f"{self.target.name}/{rest}"
            return bool(rest) and (
                (os.path.lexists(inside) or bool(self.held))
                and not any(os.path.lexists(folder / way) for folder in path.parents)
            )
        if not rest or os.path.lexists(inside):
            return True
        # A name may stand without its ending: `<folder>/plan` for `<folder>/plan.md`.
        with contextlib.suppress(OSError):
            if any(one.startswith(inside.name) for one in os.listdir(inside.parent)):
                return True
        name = f"{self.target.name}/{rest}"
        return not any(
            os.path.lexists(folder / name)
            for folder in path.parents
            if folder != self.target.parent
        )

    def _is_built(self, line: str, path: Path, named: bool) -> bool:
        """Does this line of the program `path` hold the end of the target's path behind a variable or a
        call, or the bare name of the target, a file, that `named` or the nearest file of it explains?"""
        here = path.parent
        for before, way, rest in self._paths_in(line):
            first, _, tail = way.partition("/")
            if tail and (before in ("$", "~") or (not first and before in _BUILT)):
                if self._is_it(here, tail):
                    return True
                tail = re.sub(r"^(?:\.\.?/)+", "", tail)
                if not any(
                    one.endswith(f"/{_forms(Path(tail))[0]}") for one in self.ways
                ):
                    continue
                if self.is_folder():
                    if rest and (self.held or os.path.lexists(self.target / rest)):
                        return True
                elif named or not os.path.lexists(here / tail):
                    return True
            elif not tail and self.is_folder():
                if self._is_it(here, way):
                    return True
            elif not tail and rest is None and way != path.name:  # else it names itself
                places = (one / way for one in path.parents)
                nearest = next(filter(os.path.lexists, places), None)
                if named or (nearest and self._is_it(nearest.parent, way)):
                    return True
        return False

    def _goes_on(self, line: str, end: int) -> bool:
        """Does the target's name, which ends at `end`, go on there as the name of a neighbour or of another
        folder? `<name>-v2/plan.md` does not name `<name>`. A neighbour `<name> v2` says nothing: in
        `cp <name> v2/x` the blank, or another sign that ends a path, stands behind the target."""
        start = end - len(self.target.name)
        return bool(_ANOTHER_FOLDER.match(line, end)) or any(
            line.startswith(one, start)
            and not _NAME_GOES_ON.match(line, start + len(one))
            for one in self.longer
            if " " not in one and _PATH_TEXT.fullmatch(one, len(self.target.name))
        )

    def _is_known(self, name: str, line: str, path: Path) -> bool:
        """Does this line of the file `path` hold `name`, one of `names_for`, as a path? A folder's name
        alone is a word: it counts where it was typed, behind `./` or `../`, or before a slash."""
        if name not in line:
            return False
        if name not in self.typed and "/" not in name:
            one, whole = re.escape(name), r"(?![-._]*[^\W_])"
            if re.search(rf"(?<![\w./-])(?:\.\.?/)+{one}{whole}", line):
                return True
            if not self.is_folder():
                return bool(re.search(rf"(?<![\w./-]){one}{whole}", line))
            inside = rf"(?<![\w./-]){one}/({_PATH_CHAR}*)"
            return any(self._is_below(rest, path) for rest in re.findall(inside, line))
        places = [found.end() for found in re.finditer(re.escape(name), line)]
        return not all(self._goes_on(line, end) for end in places) and (
            not self.only_itself(line, path, name)
        )

    def is_cited(self, line: str, path: Path) -> bool:
        """Does this line of the file `path` hold a path to the target from a folder around both?"""
        line = _UPWARDS.sub("", line)
        return any(
            "/" in one
            and _is_path_in(line, one)
            and not self.only_itself(line, path, one)
            for one in self.paths_for(path)
            if one in line
        )

    def is_about(self, name: str, text: str, path: Path) -> bool:
        """Does the file `path`, which holds `text`, name the initiative `name`, there or in its own path? A task
        page and a hand-off carry it so: `<PREFIX>-<name>.md`, `<date>-<name>--<part>.md`."""
        top = next((one for one in self.folders if path.is_relative_to(one)), path)
        own = path.relative_to(top).parts
        return _stands_whole(text, name) or any(_is_called(one, name) for one in own)

    def told_in(self, text: str, path: Path) -> set[str]:
        """The path of the target, a file, from its initiative, such as `briefs/x.md`, where the file `path`
        names that initiative; else nothing. A bare name is no such path."""
        if self.is_folder():
            return set()
        return {
            inner for _, name, inner in self.inner if self.is_about(name, text, path)
        }

    def is_told(self, line: str, path: Path, told: set[str]) -> bool:
        """Does this line of the file `path` hold one of `told`, and does it lead to nothing else from the
        folders around that file? What it leads to there is what it means. So a mark glued before it may be no
        part of it, `_briefs/x.md_`, unless a folder has that name. A sign for the folder of the initiative
        may stand before it, `S/briefs/x.md` or `S/L/briefs/x.md`, unless something of just that name is
        there. Such a path is read from the folder that the sign stands for, so what lies around the file
        says nothing of it."""
        held = [
            one
            for one in path.parents
            if any(one.is_relative_to(top) for top in self.folders)
        ]
        held += [specs for specs, _, _ in self.inner]

        def behind(sign: re.Match[str]) -> str:
            name = sign[0].strip("<>/")
            real = any(self._stands_there(folder, name) for folder in held)
            return sign[0] if real else "\2"

        def unsigned(one: str) -> Iterator[str]:
            """`one` as written, and then with more of its signs taken off: `S/L/` is two, and in `S/W4/` the
            second name may be a folder of the initiative."""
            yield one
            while (less := _SIGN.sub(behind, one)) != one:
                one = less
                yield one

        def means_from(way: str, at: int) -> bool:
            signed = "\2" in way[:at]
            bare = way[at:].lstrip("/") if signed else way[at:]  # `S//briefs/x.md`
            return _forms(Path(bare))[0] in told and (
                signed
                or not any(
                    os.path.lexists(folder / one) and not self._is_it(folder, one)
                    for one in {way, bare}  # the same, where nothing was cut
                    for folder in path.parents
                )
            )

        def means(way: str) -> bool:
            # A folder's name may begin with such a mark, `_drafts/x.md`, so each place to cut is tried, but none
            # inside a word: `za—b/x.md` is no `a—b/x.md`.
            glued = len(way) - len(_GLUED.sub("", way, count=1))
            cuts = (at for at in range(glued + 1) if not way[:at][-1:].isalnum())
            return any(means_from(way, at) for at in cuts)

        return any(
            before not in ("$", "~") and means(way)
            for one in _readings(line)
            for each in unsigned(one)
            for before, way, _ in self._paths_in(each)
        )

    def _stands_there(self, folder: Path, name: str) -> bool:
        """Is something of just the name `name` in `folder`? A disk may ignore letter case. The answer is
        kept for the run: a log may ask it in each of its lines, and each look lists folders."""
        if (folder, name) not in self.stood:
            self.stood[folder, name] = os.path.lexists(
                folder / name
            ) and name in _forms(Path(_as_listed(folder / name).name))
        return self.stood[folder, name]

    def or_other(self, text: str, path: Path) -> str:
        """What to say below a line that `is_told`: the files of that path in the initiatives that the file `path`
        names, there and in the `.specs` of a folder around it, since the line may mean one of them. It stands
        on a line of its own, where no text of a page can stand."""
        tops = [specs for specs, _, _ in self.inner]
        tops += [folder / ".specs" for folder in path.parents]
        found = [
            self.shown(specs / one / inner)
            for specs in dict.fromkeys(tops)
            if os.path.isdir(specs) and os.access(specs, os.R_OK)
            for one in sorted(os.listdir(specs))
            for inner in dict.fromkeys(inner for _, _, inner in self.inner)
            if os.path.lexists(specs / one / inner)
            and not self._is_it(specs, f"{one}/{inner}")
            and self.is_about(one, text, path)
        ]
        if not found:
            return ""
        more = f" and {len(found) - 3} more" if len(found) > 3 else ""
        whose = "that initiative" if len(found) == 1 else "those initiatives"
        note = f"the page may mean {', '.join(found[:3])}{more} instead: it names {whose} too"
        return f"\n        [{note}]"

    def is_end(self, line: str, known: str) -> bool:
        """Does this line hold `known`, a path of the target, or an end of it as a path?

        A bare substring is not enough. Measured 2026-08-19: `.ai/ai-changelog.md` cites
        `.ai/handoffs/<date>-<name>.md` -- the session's HAND-OFF. A brief of the same basename lives in
        `briefs/`, and a bare-basename match scored the brief "spent" against a citation of a different
        file. Worse, the file actually cited is in `.ai/handoffs/`, which is gitignored, so the "other
        home" was not durable either.

        So the path around each occurrence of the name has to be an end of the target's path: `briefs/<name>.md`
        is one, `.ai/handoffs/<date>-<name>.md` is not. A path from another root is one too, such as
        `<capture-dir>/<file>.txt` in a shell FILES=() array."""
        name = self.target.name
        pathish = set(
            "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_./"
        )
        for found in re.finditer(re.escape(known), line):
            if not self._goes_on(line, found.end()):
                return True
        for found in re.finditer(re.escape(name), line):
            start = found.start()
            while start > 0 and line[start - 1] in pathish:
                start -= 1
            fragment = line[start : found.end()]
            cites = fragment == name or f"/{known}".endswith(f"/{fragment}")
            if cites and not self._goes_on(line, found.end()):
                return True
        return False

    def is_open(self, line: str) -> bool:
        """Does this line say that the work is not finished?"""
        return any(marker in line.lower() for marker in OPEN_STATE_MARKERS)

    def is_mentioned(self, line: str, path: Path) -> bool:
        """Does this line of the record `path` speak of the target, a file, in any form? Asked of a line that
        keeps the file, so a bare name counts in every folder."""
        return (
            any(self.is_end(line, known) for known in self.names_for(path))
            or self.is_led(line, path)
            or self.is_cited(line, path)
        )

    def is_settled(self, line: str, path: Path) -> bool:
        """Does this line of the record `path` name the target by a path that leads to it? A path is
        followed from the record's own folder first: a nearer file of that path is another brief. One
        with `./` or `../` is followed from the record's own folder alone, and settles nothing in a line
        that changes the folder."""
        for one in self.paths_for(path):
            for at in _whole_places(line, one, joined="_-./\\"):
                places = (folder / one for folder in path.parents)
                first = next(filter(os.path.exists, places), self.target)
                if os.path.samefile(first, self.target) and not _is_longer(
                    line[:at], one, path
                ):
                    return True
        return not _MOVES.search(line) and any(
            rest is None
            and way.startswith(("./", "../"))
            and self._is_it(path.parent, way)
            for _, way, rest in self._paths_in(line, _NAME_GOES_ON)
        )

    def weigh(self, line: str, path: Path) -> None:
        """Remember a hit that can only mean this target, since no call may leave it out."""
        self.sure |= any(_stands_whole(line, one) for one in self.paths_for(path))

    def only_itself(self, line: str, path: Path, name: str) -> bool:
        """Is `path` a neighbour, and does this line of it hold `name`, the target's path or the end of
        it, only as a part of the neighbour's own name?"""
        if not path.as_posix().startswith(self.target.as_posix()):
            return False
        neighbour = path.parts[len(self.target.parts) - 1]
        longer = name[: len(name) - len(self.target.name)] + neighbour
        return not _stands_whole(line, name, (longer,))

    def is_folder(self) -> bool:
        if self.held:
            return not self.gone_file and not self.target.suffix
        return stat.S_ISDIR(_mode(self.target))

    def report(self) -> str:
        halted = [
            one for why in (_CUT, "not reached") for one in self.unread.get(why, [])
        ]
        whole = [
            top
            for top in self.folders
            if top not in halted
            and (top == self.here or not top.is_relative_to(self.here))
        ]
        lines = [_searched(self.target, label="target"), _searched(*whole)]
        rows: list[str] = []
        for reason in sorted(self.unread, key=lambda one: one != _SHUT):
            paths = self.unread[reason]
            rows += [f"{self.shown(path)} ({reason})" for path in paths[:5]]
            if len(paths) > 5:
                rows.append(f"... +{len(paths) - 5} more ({reason})")
        rows += [f"{one.as_posix()} (--within leaves it out)" for one in self.left]
        rows += _holder_aside([*self.folders, *self.left])
        if rows:
            lines.append(_rows("not searched", rows))
        if self.held:
            lines.append(
                f"  NOTE  not on the disk: git holds it in {self.held}. Nothing of that name is there to delete.\n"
                "        If it was renamed, ask for its new name: this answer says nothing about that one."
            )
        return "\n".join(lines)

    def print_cut(self) -> None:
        """An answer that stands without the files that were not read still says that some were not."""
        if self.cut:
            print(f"\n  NOT ALL WAS READ: {self.cut}")

    def print_hint(self, found: list[Path], shown: int) -> None:
        """What to do when every file found lies around the project and may mean another target; the
        lines of the first `shown` were printed. After a cut there may be more, so nothing is said."""
        if (
            self.cut
            or self.sure
            or not self.target.is_relative_to(self.project)
            or any(path.is_relative_to(self.project) for path in found)
        ):
            return
        seen = set(found[:shown])
        rest = dict.fromkeys(path for path in found if path not in seen)
        if rest:
            print("\n  The other files that hold one:")
        for path in rest:
            print(f"    {self.shown(path)}")
        print()
        print(
            "  All of these files lie around the project. Open each one first: it may read this target."
        )
        print(
            "  Where all of them mean another target of that name, or belong to another checkout of this"
        )
        print("  repository, this call leaves them out:")
        print(f"  --within {shlex.quote(self.project.as_posix())}")


def _decoded(text: str) -> str:
    """`text` with each `%20` of a link read as what it stands for."""
    return re.sub(
        rb"%([0-9A-Fa-f]{2})",
        lambda found: bytes.fromhex(found[1].decode()),
        text.encode("utf-8", "replace"),
    ).decode("utf-8", "replace")


def _readings(line: str) -> list[str]:
    """`line`, as it reads when a backslash parts folders, as Windows writes a path, and as a link."""
    return list(dict.fromkeys((line, line.replace("\\", "/"), _decoded(line))))


def _imported(line: str, program: str, ending: str) -> str:
    """The files of the type `ending` that `line` of a program of the type `program` imports, as paths."""
    if program == ".py" and ending in (".py", ""):
        found = _IMPORT.match(line)
        if not found:
            return ""
        start = (found[1] or "").replace(".", "/")
        lead = f"{start}/" if start.strip("/") else start
        names = [one.split()[0] for one in found[2].split(",") if one.strip()]
        # `from a import b` may mean `a.py` or `a/b.py`. A dot before a name is the folder of the program,
        # and each further one a folder up.
        ways = [
            re.sub("^/(/*)", lambda up: "./" + "../" * len(up[1]), one)
            for one in (start, *(lead + one.replace(".", "/") for one in names))
        ]
    elif _MODULE.match(program) and (_MODULE.match(ending) or ending == ".json"):
        ways = [_MODULE.sub("", one) for one in _REQUIRE.findall(line)]
    else:
        return ""
    return " ".join(f"{one}{ending}" for one in ways)


def _is_longer(before: str, one: str, path: Path) -> bool:
    """Do the words `before` belong to the path `one` in the file `path`? `old <folder>/x.md` is no
    `<folder>/x.md` where a folder `old <folder>` holds one."""
    words = re.split(r"[\"'`()<>\[\]{}|,;:*]|[\\/]{2,}", before)[-1]
    starts = [0, *(found.end() for found in re.finditer(r"\s", words))]
    return any(
        words[start:].strip() and os.path.lexists(folder / f"{words[start:]}{one}")
        for start in starts
        for folder in path.parents
    )


def _is_called(part: str, name: str) -> bool:
    """Is `part`, a name in the path of a page, that of the initiative `name`, as a page carries it?"""
    before = r"(?:[A-Z]+-|\d{4}-\d\d-\d\d-)?"
    return bool(re.fullmatch(rf"{before}{re.escape(name)}(?:--.+)?(?:\.\w+)?", part))


def _is_in(path: Path, folder: Path) -> bool:
    return path.as_posix().startswith(f"{folder.as_posix().rstrip('/')}/")


def _known(table: dict[Path, list[str]], path: Path) -> list[str]:
    """What `table` holds for the folders around the file `path`."""
    return [one for top, names in table.items() if _is_in(path, top) for one in names]


# What leads from a file to a folder around it: `../` and `./`.
_UPWARDS = re.compile(r"(?<![\w./-])(?:\.\.?/)+|(?<=_)(?:\.\.?/)+")


def _is_path_in(line: str, path: str) -> bool:
    """Does `line` hold `path` itself, and not as the end or the beginning of another path?"""
    return _stands_whole(line, path, joined="_-./")


def _place_of(typed: str, near: list[Path], around: list[Path]) -> tuple[Path, str]:
    """The folder that `typed` is read from, and where git holds it when it is not on the disk (else
    ""). Raises ValueError when neither the disk nor git has it."""
    unknown = ""
    for folders in (near, around):
        for folder in folders:
            if os.path.lexists(folder / typed):
                return folder, ""
        for folder in folders:
            try:
                holder = _git_holder(_full(folder / typed))
            except OSError as error:
                unknown = f"\n      Git gave no answer: {error}"
                continue
            if holder:
                return folder, holder
    raise ValueError(
        "there is no such file or folder, and git holds none.\n"
        f"{_searched(*dict.fromkeys([*near, *around]))}{unknown}\n"
        "      Start the script in the project root and write the path from there. For a target that you\n"
        "      removed and git never held, use the search of Step 4b."
    )


def _folders_around(ways: list[Path]) -> list[Path]:
    """The working folder, the project and each repository around them."""
    folders = [ways[0], project_root()]
    for way in ways:
        folders += _repositories_around(way)
    return list(dict.fromkeys(_as_listed(folder.resolve()) for folder in folders))


def _limit(within: str, *held: Path) -> Path:
    """The folder that `--within` names. Raises ValueError for one that does not hold each of `held`."""
    outer = _as_listed(Path(within).resolve())
    if not stat.S_ISDIR(_mode(outer)) or not all(
        one.is_relative_to(outer) for one in held
    ):
        raise ValueError(
            f"--within {within} is no folder that holds the working folder and the target"
        )
    return outer


def _behind_a_link(lead: Path, place: Path, folders: list[Path]) -> Path:
    """The folder that the first link on the way `lead` to `place`, out of the searched `folders`, leads to:
    `.specs` may be a link, and the other initiatives lie there too."""
    for folder in reversed(lead.parents):
        if folder.is_symlink() and any(folder.is_relative_to(top) for top in folders):
            real = _as_listed(folder.resolve())
            if place.is_relative_to(real):
                return real
    return place.parent


def _checkouts_beside(
    tops: list[Path], folders: list[Path], named: list[Path]
) -> dict[str, list[Path]]:
    """Where a reader may lie that no sweep of `folders` sees, by reason: the other worktrees of the
    repositories `tops`, and the repositories beside the outermost of `folders`. The answer says of
    `named` already that they are not read. A repository whose worktrees git does not list is named itself."""
    trees: list[Path] = []
    beside: dict[str, list[Path]] = {}
    for top in tops:
        try:
            listed = "".join(git(top, "worktree", "list", "--porcelain")).split("\n")
        except OSError:
            beside.setdefault(
                "its other worktrees: git gave no list of them", []
            ).append(top)
            continue
        for row in listed:
            if row.startswith("worktree "):
                trees.append(Path(row.removeprefix("worktree ")))
    outermost = min(folders, key=lambda folder: len(folder.parts))
    clones: list[Path] = []
    with contextlib.suppress(OSError):
        clones = [
            one
            for one in sorted(outermost.parent.iterdir())
            if os.path.lexists(one / ".git")
        ]
    seen = [*folders, *named]
    for reason, found in (
        ("another worktree of the repository", trees),
        ("a repository beside the searched folders", clones),
    ):
        for one in found:
            # A worktree that is gone is no reader. One that this user may not look into may be there.
            with contextlib.suppress(PermissionError):
                if not stat.S_ISDIR(_mode(one)):
                    continue
            one = _as_listed(one.resolve())
            if not any(one.is_relative_to(folder) for folder in seen):
                beside.setdefault(reason, []).append(one)
                seen.append(one)
    return beside


def _sweep_for(target: str, within: str | None) -> _Sweep:
    """Raises ValueError for a target whose readers cannot be looked for, and says what to do."""
    typed = target.rstrip("/")
    if not typed:
        raise ValueError("it is no path of a file or folder of the project")
    ways = _ways_here()
    started, here = (_as_listed(at.resolve()) for at in (ways[0], repo_root()))
    folders = _folders_around(ways)
    start, held = _place_of(typed, list(dict.fromkeys([here, started])), folders)
    place = _as_listed(start / typed)
    if not held:
        # Raises where this user may not look at what a link leads to: no line could be compared with it.
        _mode(place)
    if place == here or place in here.parents:
        raise ValueError(
            f"{here.as_posix()} lies in it, and paths are read from there: start the script outside the target"
        )

    # The paths that lead to the target: through no link, and through each one that was taken.
    leads = [place, start / typed]
    if start == started:
        leads += [way / typed for way in ways]
    leads = [Path(os.path.normpath(lead)) for lead in leads]
    leads = [lead for lead in dict.fromkeys(leads) if _as_listed(lead) == place]
    folders += [_as_listed(top) for top in _repositories_around(place.parent)]
    if not any(place.is_relative_to(folder) for folder in folders):
        if not any(top in lead.parents for lead in leads for top in folders):
            raise ValueError(
                f"{place.as_posix()} lies in no repository and outside the working folder: start the script in a\n"
                "      folder around it"
            )
        folders += [
            _behind_a_link(lead, place, folders)
            for lead in leads
            if any(top in lead.parents for top in folders)
        ]
    most: int | None = FILES_AROUND
    left: list[Path] = []
    if within is not None:
        outer = _limit(within, started, place)
        left = [one for one in dict.fromkeys(folders) if not one.is_relative_to(outer)]
        folders = [folder for folder in folders if folder.is_relative_to(outer)]
        folders.append(outer)
        most = None
        here = here if here.is_relative_to(outer) else started

    names: dict[Path, list[str]] = {}
    paths: dict[Path, list[str]] = {}
    for lead in leads:
        passed: list[Path] = []
        for top in lead.parents:
            passed.append(_as_listed(top.resolve()))
            # A file of the project that lies behind a link lies outside the project's folder.
            for folder in passed:
                if folder == passed[-1] or not folder.is_relative_to(passed[-1]):
                    known = paths.setdefault(folder, _forms(lead))
                    known += [
                        n for n in _forms(lead.relative_to(top)) if n not in known
                    ]
            # Spec paths are also written from `.specs` and from the folder that holds it, which in a
            # monorepo is a service and no repository.
            if passed[-1] in folders or ".specs" in (
                top.name,
                lead.parts[len(top.parts)],
            ):
                for folder in passed:
                    names.setdefault(folder, []).extend(_forms(lead.relative_to(top)))
    own = project_root()
    top = _top_of(own)
    project = own if top is None or not _is_part(own, top) else top
    sweep = _Sweep(
        here=here,
        project=_as_listed(project.resolve()),
        own=[here, _as_listed(own.resolve())],
        folders=sorted(
            set(folders),
            key=lambda folder: (not folder.is_relative_to(here), -len(folder.parts)),
        ),
        target=place,
        held=held,
        gone_file=bool(held) and _was_file(_full(start / typed)),
        leads=leads,
        typed=list(dict.fromkeys([typed, *_forms(Path(typed))])),
        names=names,
        paths=paths,
        left=left,
        most=most,
    )
    tops = [one for one in (_top_of(sweep.project), _top_of(place.parent)) if one]
    holder = _top_of(Path(__file__).resolve().parent)  # the answer names it by itself
    named = [*left, *([_as_listed(holder)] if holder else [])]
    beside = _checkouts_beside(list(dict.fromkeys(tops)), sweep.folders, named)
    for reason, found in beside.items():
        for one in found:
            sweep.note(one, reason)
    return sweep


def _forms(path: Path) -> list[str]:
    """`path` in both Unicode forms: a disk may keep one of them and an editor write the other."""
    return [unicodedata.normalize(form, path.as_posix()) for form in ("NFC", "NFD")]


def _unmeasured(target: str, reason: object) -> int:
    print(f"FAIL  could not measure {target}: {reason}")
    return 2


def _shut_out(target: str, count: int) -> int:
    """The end of an answer that found nothing to stop for while `count` files or folders stayed shut."""
    print()
    return _unmeasured(
        target,
        f"{count} file(s) or folder(s) could not be opened, see above, so this is no pass.\n"
        "      Run it again as a user who may open them, or read them yourself and write that in the plan.\n"
        "      --within with the project's folder leaves out those around it.",
    )


def _partition(root: Path, target: str) -> tuple[set[str], set[str], set[str]]:
    """The (tracked, untracked, ignored) files under `target`, named from `root`."""
    others = ("ls-files", "-z", "--others", "--exclude-standard")
    return (
        set(git(root, "ls-files", "-z", "--", target)),
        set(git(root, *others, "--", target)),
        set(git(root, *others, "--ignored", "--", target)),
    )


def _holds_repository(folder: Path) -> bool:
    """Is `folder` the top of a repository? Raises OSError for a `.git` that git does not take for
    one: git passes over it and answers for the next repository up, which calls every file of the
    damaged one untracked. An empty `.git` folder holds no history, so it is no repository."""
    entry = folder / ".git"
    if not os.path.lexists(entry) or (
        stat.S_ISDIR(_mode(entry)) and not any(entry.iterdir())
    ):
        return False
    git(folder, "rev-parse", "--resolve-git-dir", ".git")
    return True


def _is_bare(folder: Path, below: list[str], names: list[str]) -> bool:
    """Is `folder`, which holds `below` and `names`, a repository without a `.git` of its own: a bare
    one, or a `.git` folder that was given another name?"""
    if "HEAD" not in names or not {"objects", "refs"}.issubset(below):
        return False
    try:
        git(folder, "rev-parse", "--resolve-git-dir", ".")
    except OSError:
        return False  # its files are counted as any others
    return True


def _is_cached(path: Path, base: Path) -> bool:
    """Does `path` lie in a cache folder below `base`?"""
    return not CACHE_FOLDERS.isdisjoint(path.relative_to(base).parts)


def _files_on_disk(root: Path, base: Path) -> tuple[set[str], list[str]]:
    """The files under `base` outside `.git`, and the repositories below it, named from `root`. Raises
    OSError for a damaged repository around `base`, for one below it and for a folder that cannot be
    read, unless these lie in a cache, and for any folder that can be listed and not entered. Raises
    ValueError for a `base` whose path does not start with `root`."""

    def in_git_folder(folder: Path) -> bool:
        return ".git" in folder.relative_to(base).parts

    def refuse(error: OSError) -> None:
        folder = Path(error.filename)
        if not in_git_folder(folder) and not _is_cached(folder, base):
            raise error

    base.relative_to(root)
    for around in (base.resolve(), *base.resolve().parents):
        if _holds_repository(around):
            break
    repositories: list[str] = []
    broken: set[Path] = set()
    # git and rglob() pass over a folder they cannot read, and from Python 3.14 on is_file() says
    # False for a file in a folder that cannot be entered: this walk looks for both.
    for folder, below, names in os.walk(base, onerror=refuse):
        here = Path(folder)
        for name in (*below, *names):
            with contextlib.suppress(FileNotFoundError):  # gone since it was listed
                (here / name).lstat()
        if in_git_folder(here):
            continue
        try:
            found = _holds_repository(here)
        except OSError:
            # A package may ship a broken `.git` among its test data, and nobody can repair that.
            if not _is_cached(here, base):
                raise
            found = False
            broken.add(here / ".git")
        if here != base and (found or _is_bare(here, below, names)):
            repositories.append(here.relative_to(root).as_posix())
    files = {
        path.relative_to(root).as_posix()
        for path in base.rglob("*")
        if (
            path.is_symlink() or path.is_file()
        )  # git holds a link, whatever it leads to
        and not in_git_folder(path.parent)
        and path not in broken
    }
    return files, sorted(repositories)


# What a repository may hold that the one around it knows nothing of.
_LOOK_THERE = (
    "look there for uncommitted, untracked and ignored files,\n"
    "      stashes, and commits that are not pushed or that no branch or tag holds."
)


def cmd_census(root: Path, target: str) -> int:
    """Per-file inventory + exhaustiveness. Directory-level checks are the trap this
    replaces: `git ls-files --error-unmatch <dir>` exits 0 if ANY file under it is
    indexed, so a mixed directory passes while an untracked file inside it is
    recoverable by nothing."""
    base = root / target
    try:
        if not _mode(base):
            print(f"FAIL  target does not exist: {target}\n{_searched(root)}")
            return 1
        for name in PINNED:
            if name in os.environ:
                raise OSError(
                    f"{name} is set, so it is not clear which repository is meant: unset it"
                )
        top, asked = (
            git(at, "rev-parse", "--show-toplevel")[0].removesuffix("\n")
            for at in (base, root)
        )
        if top != asked:
            print(
                f"FAIL  {target} belongs to {top}, a repository, worktree or submodule of its own.\n"
                f"      Nothing is counted: this run asks only the repository {asked}.\n"
                f"      Before you remove it, {_LOOK_THERE}"
            )
            inside = _path_from(Path(top), str(base))
            at, counted = top, shlex.quote(inside)
            if inside in ("", "."):
                at = target if root == Path.cwd() else base.as_posix()
                counted = "<initiative>"
            print(
                "      To count its files, run the census inside it. The brackets keep the shell where it is.\n"
                f"      (cd {shlex.quote(at)} && <command> census --root {counted})"
            )
            return 1
        tracked, untracked, ignored = _partition(root, target)
        on_disk, repositories = _files_on_disk(root, base)
    except (OSError, ValueError) as error:
        print(f"FAIL  could not measure {target}: {error}")
        return 2
    unclaimed = on_disk - tracked - untracked - ignored

    dirs: dict[str, dict[str, int]] = {}
    cached = {path for path in on_disk & ignored if _is_cached(root / path, base)}
    for path in sorted(on_disk):
        # Group ONE level below the target, never by absolute path depth. The previous key
        # was the first two path components, so a --root already two deep (an initiative
        # directory) collapsed every file under it into a single row: measured 2026-08-19,
        # `census --root .specs/<initiative>` printed ONE line for 156
        # files and called it a complete per-file inventory.
        key = f"{target}/{(root / path).relative_to(base).parts[0]}"
        row = dirs.setdefault(
            key, {"tracked": 0, "untracked": 0, "ignored": 0, "cached": 0}
        )
        if path in tracked:
            row["tracked"] += 1
        elif path in untracked:
            row["untracked"] += 1
        elif path in ignored:
            row["ignored"] += 1
            row["cached"] += path in cached

    print(f"CENSUS  {target}   ({len(dirs)} entries, {len(on_disk)} files on disk)")
    print(_searched(root))
    print()
    print(f"  {'entry':<52} {'trk':>4} {'untrk':>6} {'ign':>4}  flag")
    # An ignored file is in no commit either. Caches are ignored too, so an entry that only ignored
    # files make untracked or mixed (True below) is told apart from the others.
    fully_untracked: list[bool] = []
    mixed: list[bool] = []
    for name, row in sorted(dirs.items()):
        flag = ""
        ignored_alone = row["untracked"] == 0
        if row["untracked"] + row["ignored"] > row["cached"]:
            if row["tracked"] == 0:
                flag = "NO GIT HISTORY - deletion is permanent"
                fully_untracked.append(ignored_alone)
            elif ignored_alone:
                flag = "MIXED - its ignored files have no git history"
                mixed.append(True)
            else:
                flag = "MIXED - dir-level checks lie here"
                mixed.append(False)
        elif row["cached"] > 0 and row["tracked"] == 0:
            flag = "caches alone"
        print(
            f"  {name:<52} {row['tracked']:>4} {row['untracked']:>6} {row['ignored']:>4}  {flag}"
        )

    print()
    for label, entries in (
        ("fully untracked entries", fully_untracked),
        ("mixed entries", mixed),
    ):
        apart = f"  ({sum(entries)} by ignored files alone)" if any(entries) else ""
        print(f"  {label:<23} : {len(entries)}{apart}")
    if cached:
        print(
            f"  {'cache files, not flagged':<23} : {len(cached)}  (git ignores them, in {' or '.join(sorted(CACHE_FOLDERS))})"
        )

    if repositories:
        print()
        print(
            f"FAIL  {len(repositories)} repositor(ies) below the target. This run asks only the one around them, which\n"
            "      knows nothing of their history:"
        )
        for path in repositories[:20]:
            print(f"        {path}")
        if len(repositories) > 20:
            print(f"        ... +{len(repositories) - 20} more")
        print(f"      Before you remove one or what holds it, {_LOOK_THERE}")

    if unclaimed:
        print()
        print(
            f"FAIL  {len(unclaimed)} file(s) claimed by NO partition -- resolve before removing anything:"
        )
        for path in sorted(unclaimed)[:20]:
            print(f"        {path}")
        print(
            "      git claims no file behind a link or in another repository. A .git file in this list\n"
            "      marks a worktree or a submodule: look there for what only it holds."
        )
    if repositories or unclaimed:
        return 1

    print()
    print("PASS  every file on disk is claimed by exactly one partition")
    return 0


@dataclass
class _Listing:
    """What lies below a folder, named from it."""

    files: list[str]  # and links, whatever they lead to
    caches: list[str]  # folders that a tool fills again: their files are in no list
    unread: list[str]  # cannot be opened, so what lies there is not known

    def report(self) -> None:
        for label, names in (("left out", self.caches), ("NOT READ", self.unread)):
            why = "a cache" if names is self.caches else "it cannot be opened"
            rows = [f"{name} ({why})" for name in names[:5]]
            if len(names) > 5:
                rows.append(f"... +{len(names) - 5} more")
            if rows:
                print(_rows(label, rows))

    def print_unread(self, target: str) -> None:
        print(
            f"\nFAIL  could not measure {target}: {len(self.unread)} file(s) or folder(s) in it cannot be"
            " opened,\n      so nobody knows what lies there."
        )


def _list_below(base: Path) -> _Listing:
    """The files below `base`. A folder `.git` is git's own, and the census names the repository."""
    listing = _Listing([], [], [])

    def name(path: Path) -> str:
        return path.relative_to(base).as_posix()

    def refuse(error: OSError) -> None:
        listing.unread.append(name(Path(os.fsdecode(error.filename))))

    for folder, below, names in os.walk(base, onerror=refuse):
        at = Path(folder)
        links = [one for one in below if stat.S_ISLNK(_mode(at / one, link=True))]
        listing.caches += [name(at / one) for one in below if one in CACHE_FOLDERS]
        below[:] = [one for one in below if one not in {*links, *CACHE_FOLDERS, ".git"}]
        for one in (*names, *links):
            try:
                mode = (at / one).lstat().st_mode
            except FileNotFoundError:  # gone since it was listed
                continue
            except OSError as error:
                refuse(error)
                continue
            if stat.S_ISREG(mode) or stat.S_ISLNK(mode):
                listing.files.append(name(at / one))
    for names in (listing.files, listing.caches, listing.unread):
        names.sort()
    return listing


def _load_manifest(
    root: Path, target: str, manifest: str | None
) -> list[tuple[str, str]]:
    """Read `kind: glob` lines from an initiative's own kind manifest.

    The manifest is a COMMITTED artifact, not a convenience: declaring which kind each
    artifact belongs to is a decision, and a decision that lives only in a session's head is
    the thing this gate exists to stop. Lines are `kind: glob`, `#` comments ignored.
    """
    path = root / manifest if manifest else root / target / MANIFEST_NAME
    if not _mode(path):
        return []
    rules: list[tuple[str, str]] = []
    for lineno, raw in enumerate(
        path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
    ):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            print(f"WARN  {path.name}:{lineno}: expected `kind: glob`, got {line!r}")
            continue
        kind, glob = (part.strip() for part in line.split(":", 1))
        if kind not in LIFE_END:
            print(f"WARN  {path.name}:{lineno}: unknown kind {kind!r} -- ignored")
            continue
        rules.append((kind, glob))
    return rules


def _classify(rel: str, rules: list[tuple[str, str]]) -> str | None:
    """First matching rule wins. Match on the path relative to the target root, and also on
    the bare filename, so a rule may name either `briefs/*` or `topology.md`."""
    name = rel.rsplit("/", 1)[-1]
    for kind, glob in rules:
        if PurePosixPath(rel).match(glob) or PurePosixPath(name).match(glob):
            return kind
        # A directory-prefix rule such as `briefs/*` must also claim files nested deeper.
        if glob.endswith("/*") and (
            rel.startswith(glob[:-1]) or f"/{glob[:-1]}" in rel
        ):
            return kind
    return None


def cmd_kinds(
    root: Path, target: str, manifest: str | None, listing: bool = False
) -> int:
    """Per-FILE artifact-kind classification, with a completeness assertion.

    This is the gate whose absence let 135 of 156 files walk past a cleanup run that then
    reported success. `census` already claimed every one of them -- on the git-status axis,
    which says only whether a delete is recoverable, never whether it is warranted.
    """
    base = root / target
    if not _mode(base):
        print(f"FAIL  target does not exist: {target}\n{_searched(root)}")
        return 2

    rules = _load_manifest(root, target, manifest) + list(DEFAULT_KIND_RULES)
    below = _list_below(base)
    files = below.files

    buckets: dict[str, list[str]] = {}
    unclassified: list[str] = []
    for rel in files:
        kind = _classify(rel, rules)
        if kind is None:
            unclassified.append(rel)
        else:
            buckets.setdefault(kind, []).append(rel)

    print(f"KINDS  {target}   ({len(files)} files)\n{_searched(root)}")
    print(
        f"  manifest: {target}/{MANIFEST_NAME}"
        f"{'' if _mode(root / target / MANIFEST_NAME) else '  (ABSENT -- defaults only)'}"
    )
    below.report()
    print()
    for kind in (
        KIND_DECISION,
        KIND_SLICE_SPEC,
        KIND_SCAFFOLDING,
        KIND_ROLLBACK,
        KIND_INSTRUMENT,
        KIND_RESULT,
    ):
        rows = buckets.get(kind, [])
        print(f"  {kind:<16} {len(rows):>4}   ends when: {LIFE_END[kind]}")
        if listing:
            for rel in rows:
                print(f"        {rel}")
    print()
    print(f"  classified   : {len(files) - len(unclassified)}")
    print(f"  UNCLASSIFIED : {len(unclassified)}")

    if unclassified:
        print()
        print(f"FAIL  {len(unclassified)} file(s) claimed by NO kind. A cleanup cannot")
        print(
            f"      disposition what it has not classified -- declare each in {MANIFEST_NAME}:"
        )
        for rel in unclassified[:25]:
            print(f"        {target}/{rel}")
        if len(unclassified) > 25:
            print(f"        ... +{len(unclassified) - 25} more")
        return 1
    if below.unread:
        below.print_unread(target)
        return 2

    print()
    print("PASS  every file is claimed by exactly one kind")
    print("      REMINDER: a kind is not a disposition. Each row above still needs its")
    print("      life-ending condition proven before anything moves.")
    return 0


def _is_record(path: Path, globs: Collection[str] = RECORD_GLOBS) -> bool:
    return path.suffix == ".md" and any(
        PurePosixPath(path.name).match(glob) for glob in globs
    )


def cmd_extraction(target: str, records: list[str], within: str | None = None) -> int:
    """Is this scaffolding file SPENT? Only if its reasoning already lives elsewhere.

    Two independent ways to fail, and either one keeps the file:
      1. The file's own text says its work has not happened yet (PENDING_MARKERS).
      2. No decision record of the project cites it, so archiving it is the only copy leaving the
         repo. A record in a folder around the project counts only where it calls the work open.

    Measured 2026-08-19: several briefs in one initiative's folder carry traps
    recorded nowhere else, and one is a brief for a deferred-gates session
    scheduled ~2 weeks out. "The session returned" is not the test; "the reasoning has
    another home" is.
    """
    try:
        sweep = _sweep_for(target, within)
        if not stat.S_ISREG(_mode(sweep.target)):
            raise ValueError("it is no file on the disk")
        text = sweep.target.read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError) as error:
        return _unmeasured(target, error)
    pending = [m for m in PENDING_MARKERS if m.lower() in text.lower()]

    record_globs = records or RECORD_GLOBS
    homes: list[tuple[str, int, str]] = []
    open_cites: list[tuple[str, int, str]] = []
    for path in sweep.files():
        if not _is_record(path, record_globs):
            continue
        try:
            body = path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            return _unmeasured(target, error)
        if not sweep.may_name(body):
            continue
        for lineno, line in enumerate(body.splitlines(), 1):
            if not sweep.may_name(line) or not any(
                sweep.is_mentioned(one, path) for one in _readings(line)
            ):
                continue
            row = (sweep.shown(path), lineno, _written_out(line.strip()[:88]))
            if sweep.is_open(line):
                open_cites.append(row)
            # `briefs/run.md` in the record of another folder is that folder's own brief.
            elif sweep.is_own(path) and sweep.is_settled(line, path):
                homes.append(row)

    print(f"EXTRACTION  {target}\n{sweep.report()}")
    print(f"  records read: {', '.join(record_globs)}; {_LEFT_OUT}")
    print(f"  decision records citing it as SETTLED : {len(homes)}")
    print(f"  decision records citing it as OPEN    : {len(open_cites)}")
    for rel, lineno, line in homes[:12]:
        print(f"    settled  {rel}:{lineno}: {line}")
    if len(homes) > 12:
        print(f"    ... +{len(homes) - 12} more")
    for rel, lineno, line in open_cites[:8]:
        print(f"    OPEN     {rel}:{lineno}: {line}")

    if open_cites:
        print()
        print(
            "  STOP  a decision record still describes this work as OPEN. A citation is not"
        )
        print(
            "        evidence of extraction when the citing line says the work is unfinished.\n"
            "        A line in another checkout around the project speaks for that checkout. Once you\n"
            "        have read it, `--within` with the project's folder leaves that checkout out."
        )
        sweep.print_cut()
        return 1

    if pending:
        print()
        print("  STOP  this file's OWN TEXT says its work has not happened:")
        for marker in pending:
            print(f"          {marker!r}")
        print(
            "        Scaffolding for a session that has not run is NOT spent. It stays."
        )
        sweep.print_cut()
        return 1

    if sweep.cut:
        return _unmeasured(target, sweep.cut + sweep.less)

    if not homes:
        print()
        print("  NOT SPENT  no decision record carries this file's reasoning.")
        print(
            "        Archiving it now removes the only copy from the repo. Either extract"
        )
        print("        the reasoning into a decision record FIRST, or keep the file.")
        print(
            "        A record names it by its path from the project, or from a folder that holds"
        )
        print(
            "        the record. ./ and ../ are followed from the record's own folder, but not in a line that\n"
            "        changes the folder (`cd`, `pushd`, `git -C`). The bare name counts in a record beside the\n"
            "        file alone, and a web address or a path with backslashes in none, since the same name\n"
            "        elsewhere is another folder's file."
        )
        return 1

    if sweep.unread.get(_SHUT):
        return _shut_out(target, len(sweep.unread[_SHUT]))

    print()
    print(
        "  SPENT  the reasoning has another home. Archiving removes a duplicate, not a record."
    )
    return 0


def _script_text(path: Path) -> str:
    """The text of a file without an ending when it starts as a script does, else ""."""
    with path.open("rb") as file:
        if file.read(2) != b"#!":
            return ""
    return path.read_text(encoding="utf-8", errors="replace")


def cmd_fundep(target: str, within: str | None = None) -> int:
    """Is this path READ BY A PROGRAM rather than merely cited by a document?

    A citation goes stale silently and is fixed by an edit. A functional dependency BREAKS,
    and no amount of re-annotation repairs it. A regeneration script in
    one initiative's folder holds 9 capture paths in a `FILES=()` array; each is an
    argument to a running program, not a reference in prose. Crossing that line without
    noticing is how a documentation sweep silently becomes a code change.

    A pass says that no line was found, not that no program reads the file: a script may build the path in
    a way that no line shows, and a program of a type that the answer does not list is not opened.
    """
    try:
        sweep = _sweep_for(target, within)
    except (OSError, ValueError) as error:
        return _unmeasured(target, error)
    base = sweep.target.name
    hits: list[tuple[Path, int, str]] = []

    for path in sweep.files():
        listed = path.suffix in PROGRAM_SUFFIXES or path.name in PROGRAM_NAMES
        if path.suffix and not listed:
            continue
        try:
            body = path.read_text("utf-8", "replace") if listed else _script_text(path)
        except OSError:
            sweep.note(path)
            continue
        if sweep.target.stem not in body and not sweep.may_name(body):
            continue
        named = _stands_whole(body, sweep.target.parent.name)
        for lineno, line in enumerate(body.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith(("#", "//", '"""', "'''")):
                continue  # a comment mentioning the path is a citation, not a dependency
            # A same-named file in another directory is none: `.specs/<another-initiative>/<script>.py`
            # that names ITSELF was scored a dependency on this initiative's `<script>.py` (2026-08-19).
            modules = _imported(line, path.suffix, sweep.target.suffix)
            if not (modules and sweep.is_led(modules, path)) and (
                not sweep.may_name(line)
                or not sweep.is_run(line, path, named)
                or sweep.only_itself(line, path, base)
            ):
                continue
            hits.append((path, lineno, _written_out(stripped[:88])))
            sweep.weigh(line, path)

    print(f"FUNDEP  target={target}\n{sweep.report()}")
    print(
        f"  programs read: {' '.join((*PROGRAM_SUFFIXES, *PROGRAM_NAMES))}, and #! files\n"
        f"                 without an ending; {_LEFT_OUT}"
    )
    print(f"  executable references : {len(hits)}")
    for path, lineno, line in hits[:20]:
        print(f"    {sweep.shown(path)}:{lineno}: {line}")
    if len(hits) > 20:
        print(f"    ... +{len(hits) - 20} more")

    if hits:
        print()
        print(
            "  STOP  this path is LOAD-BEARING, not derived. Moving it edits a program's"
        )
        print(
            "        behaviour. Repoint the executable in the same commit, or do not move"
        )
        print("        the file. Do not treat these as citations to re-annotate.")
        sweep.print_cut()
        sweep.print_hint([path for path, _, _ in hits], 20)
        return 1
    if sweep.cut:
        return _unmeasured(target, sweep.cut + sweep.less)
    if sweep.unread.get(_SHUT):
        return _shut_out(target, len(sweep.unread[_SHUT]))

    print()
    print(
        "PASS  no executable was found that names this path. That is no proof that none reads it: a script\n"
        "      may build the path, and one of another type was not opened. Look into those yourself."
    )
    return 0


def _spec_dirs_naming(base: Path, symbol: str) -> tuple[list[str], list[Path]]:
    """Names of the folders directly under the spec root `base` whose files mention the symbol, and what
    could not be opened there: a spec that nobody read may name it too.

    Read from the working tree, never from a ref: spec folders are routinely untracked, so a
    ref's `git grep` could not see them and a symbol named by several would never be SHARED.
    """
    owning: list[str] = []
    unread: list[Path] = []

    def refuse(error: OSError) -> None:
        unread.append(Path(os.fsdecode(error.filename)))

    specs: list[Path] = []
    try:
        specs = sorted(path for path in base.iterdir() if stat.S_ISDIR(_mode(path)))
    except OSError as error:
        refuse(error)
    for spec in specs:
        for folder, _, names in os.walk(spec, onerror=refuse):
            at = Path(folder)
            rel = f"/{at.relative_to(base).as_posix()}/"
            if spec.name in owning or any(m in rel for m in ARCHIVE_MARKERS):
                continue
            for name in names:
                text = None
                try:
                    if stat.S_ISREG(_mode(at / name)):
                        text = _read_text_unless_binary(at / name)
                except OSError as error:
                    refuse(error)
                if text is not None and symbol in text:
                    owning.append(spec.name)
                    break
    return owning, unread


def _spec_folders(root: Path, spec_root: str) -> set[str]:
    """The names under which git holds the spec folders of the project `root`: `.specs` and `spec_root`,
    which may be typed in full, in other letter case or, from inside it, as `..`."""
    named = _as_listed(root / spec_root.replace("\\", "/"))
    tops = [_as_listed(one.resolve()) for one in (root, _top_of(root) or root)]
    inside = [
        named.relative_to(top).as_posix() for top in tops if named.is_relative_to(top)
    ]
    return {".specs", *inside} - {"."}


def cmd_evidence(
    root: Path,
    symbol: str,
    spec_root: str,
    ref: str = "HEAD",
    code_suffixes: tuple[str, ...] = (),
    within: str | None = None,
) -> int:
    """Classify implementation evidence for a symbol in `ref`.

    Two failure modes this exists to stop, both measured on 2026-08-09:
      1. An unscoped `git grep <symbol>` matches README.md and scores documentation as
         implementation (14 of 34 verdicts in one run).
      2. A symbol owned by a DIFFERENT spec matches and scores the wrong spec as shipped
         (a shared helper's symbol belongs to one spec's work, not to a second spec
         whose own header says "no code written").

    A hit in a file type on neither list is NO VERDICT, not DOC-ONLY: the gate has not seen
    what that file is. `code_suffixes` adds types to the code list for this run only. The ref
    must resolve to a commit (exit 2 otherwise), and the spec folders that decide SHARED are
    the ones on disk under `spec_root`, tracked or not. The symbol is searched as a fixed
    string, and a `git grep` that fails exits 2 too: an empty answer from a command that did
    not run is not ABSENT.

    Code counts only in the project, whose work this is, and never in a spec folder: the `openapi.yaml` of
    a spec that nobody built holds the symbol too. That a symbol is SHARED stops the delete in a folder
    around it too, which may be another checkout; `within` leaves such a folder out. A spec file that
    cannot be opened is named, since the symbol may be SHARED in it.
    """
    around = _folders_around(_ways_here())
    left: list[Path] = []
    if within is not None:
        try:
            outer = _limit(within, _as_listed(root.resolve()))
        except ValueError as error:
            print(f"FAIL  could not measure {symbol}: {error}")
            return 2
        left = [one for one in around if not one.is_relative_to(outer)]
        around = [one for one in around if one.is_relative_to(outer)]
    if not _resolves_to_commit(root, ref):
        print(f"FAIL  ref does not resolve to a commit: {ref}\n{_searched(root)}")
        return 2

    hits, failure = _git_grep_files(root, symbol, ref)
    if failure is not None:
        print(
            f"FAIL  git grep failed while searching {ref} ({failure})\n{_searched(root)}"
        )
        return 2
    paths = [h.split(":", 1)[1] for h in hits if ":" in h]

    counted = CODE_SUFFIXES | frozenset(code_suffixes)
    docs = [
        p
        for p in paths
        if Path(p).suffix in DOC_SUFFIXES and Path(p).suffix not in counted
    ]
    folders = _spec_folders(root, spec_root)
    # git names a path from `root`, which may itself lie in a spec folder, also behind a link.
    ways = _ways_here() if root == Path.cwd() else [root]
    above = [way.relative_to(_top_of(way) or way).as_posix() for way in ways]
    specs = [
        p
        for p in paths
        if p not in docs
        and any(f"/{folder}/" in f"/{one}/{p}" for folder in folders for one in above)
    ]
    code = [p for p in paths if p not in specs and Path(p).suffix in counted]
    other = [p for p in paths if p not in (*docs, *specs, *code)]

    spec_roots = [
        folder / spec_root
        for folder in around
        if stat.S_ISDIR(_mode(folder / spec_root))
    ]
    print(f"EVIDENCE  symbol={symbol!r}  ref={ref}\n{_searched(root)}")
    if spec_roots:
        print(_searched(*spec_roots, label="specs"))
    owners = [(folder, *_spec_dirs_naming(folder, symbol)) for folder in spec_roots]
    unread = [path for _, _, paths_there in owners for path in paths_there]
    aside = [f"{path.as_posix()} ({_SHUT})" for path in unread[:5]]
    if len(unread) > 5:
        aside.append(f"... +{len(unread) - 5} more ({_SHUT})")
    aside += [f"{one.as_posix()} (--within leaves it out)" for one in left]
    aside += _holder_aside([*around, *left])
    if aside:
        print(_rows("not searched", aside))
    if not spec_roots:
        print(
            f"  NOTE  there is no folder {spec_root} here, so nobody looked whether the symbol is SHARED by\n"
            "        several specs, and a sketch in it counts as code. Name the folder that holds the specs with\n"
            "        --spec-root."
        )
    if code:
        verdict = "IMPLEMENTED"
    elif other:
        uncounted = ", ".join(sorted({Path(p).suffix or "(no suffix)" for p in other}))
        verdict = (
            f"NO VERDICT: hits in uncounted file types ({uncounted}); see --code-suffix"
        )
    elif specs:
        verdict = "SPEC-ONLY  (a sketch in a spec folder, NOT the thing)"
    elif docs:
        verdict = "DOC-ONLY  (documentation of the thing, NOT the thing)"
    else:
        verdict = "ABSENT -- NO VERDICT (this is NOT 'not implemented')"
    print(f"  verdict : {verdict}")

    for label, group in (
        ("code", code),
        ("other", other),
        ("spec", specs),
        ("docs", docs),
    ):
        for path in group[:5]:
            print(f"  {label:<6}: {path}")
        if len(group) > 5:
            print(f"  {label:<6}: ... +{len(group) - 5} more")

    if not paths:
        # Measured 2026-08-09: one spec was recorded "not implemented" from an
        # ABSENT result. The spec had shipped; the probe used a guessed class name when the real
        # symbols were a settings module, an action handler and an event name. ABSENT is
        # far more often a bad guess than a missing feature, so the tool refuses to let a single
        # miss read as a negative verdict.
        print()
        print(
            "  ABSENT means the SYMBOL was not found. It does NOT mean the work is missing."
        )
        print("  Before recording any verdict:")
        print("    1. Try >=3 more symbols from the spec's OWN acceptance criteria")
        print(
            "       (class, route, settings field, migration id, event name, config module)"
        )
        print(
            "    2. Grep the spec for identifiers:  grep -oE '[a-z_]{6,}\\.py|[A-Z][A-Za-z]{6,}'"
        )
        print(
            "    3. Ask whether the deliverable ships OUTSIDE this checkout (a kit, a fork,"
        )
        print("       another repo) -- this tool can only see this working tree")
        print("  If no symbol resolves, the verdict is NO VERDICT and the spec STAYS.")

    # One spec may lie in two checkouts under one name. Two names are two specs, wherever they lie.
    owning = {name for _, names, _ in owners for name in names}
    if len(owning) > 1:
        print()
        print(
            f"  WARN  symbol appears under {len(owning)} spec dirs -- it is SHARED, so it"
        )
        print(
            "        proves nothing about any single one. Pick a symbol unique to the spec.\n"
            "        The folders below may lie in another checkout around the project: its specs count too,\n"
            "        until `--within` with the project's folder leaves that checkout out."
        )
        for path in [folder / name for folder, names, _ in owners for name in names][
            :8
        ]:
            print(f"          {path.as_posix()}")
        return 1

    if code and unread:
        return _shut_out(symbol, len(unread))
    return 0 if code else 1


def cmd_refs(target: str, within: str | None = None, plan: str | None = None) -> int:
    """Inbound-reference sweep over the WORKING TREE.

    `git grep` reads the index and cannot see untracked files. Measured 2026-08-04: after a
    real retirement `git grep` returned 0 inbound references while a working-tree walk
    returned 10+, all in a live hand-off whose preconditions then silently failed.

    The walk opens every file of every type, ignored or not. It skips the archive markers
    and binary files, the one filter `git grep -I` also applies: a suffix list cannot know
    which language cites the target (a C# comment naming a spec folder was never opened).

    A line of `plan`, the clean-up plan, which names each file that it removes, is printed and not counted.
    The record that settles a brief is counted: no word tells it from one that sends the next session there.
    """
    try:
        sweep = _sweep_for(target, within)
        own_plan = None if plan is None else _as_listed(repo_root() / plan)
        if own_plan is not None and not stat.S_ISREG(_mode(own_plan)):
            raise ValueError(f"there is no plan {plan}")
    except (OSError, ValueError) as error:
        return _unmeasured(target, error)
    live: list[tuple[Path, int, str]] = []
    expected: list[tuple[Path, int, str]] = []

    for path in sweep.files():
        try:
            text = _read_text_unless_binary(path)
        except OSError:
            sweep.note(path)
            continue
        if text is None or not sweep.may_name(text):
            continue
        named = _stands_whole(text, sweep.target.parent.name)
        told = sweep.told_in(text, path)
        other: str | None = (
            None  # asked for once: a page may name the file in many lines
        )
        for lineno, line in enumerate(text.splitlines(), 1):
            if not sweep.may_name(line):
                continue
            said = ""
            if not sweep.is_named(line, path, named):
                if not told or not sweep.is_told(line, path, told):
                    continue
                if other is None:
                    other = sweep.or_other(text, path)
                said = other
            row = (path, lineno, _written_out(line.strip()[:90]) + said)
            if path == own_plan:
                expected.append(row)
                continue
            live.append(row)
            sweep.weigh(line, path)
    live += [
        (path, 0, "a link to it: it hangs once this is gone") for path in sweep.links
    ]
    sweep.sure |= bool(sweep.links)

    print(f"REFS  target={target}\n{sweep.report()}")
    print(
        f"  live inbound references : {len(live)}  (archives, scratch and binary files skipped)"
    )
    authority = [
        path
        for path, _, _ in live
        if path.name in AUTHORITY_FILES or "/.claude/skills/" in path.as_posix()
    ]
    for path, lineno, line in live[:25]:
        print(f"    {sweep.shown(path)}:{lineno}: {line}")
    if len(live) > 25:
        print(f"    ... +{len(live) - 25} more")
    if expected:
        print(f"  expected, not counted   : {len(expected)}  (the clean-up plan)")
        for path, lineno, line in expected:
            print(f"    expected {sweep.shown(path)}:{lineno}: {line}")

    if authority:
        print()
        print(
            f"  STOP  {len(authority)} reference(s) come from CLAUDE.md/AGENTS.md or a skill."
        )
        print(
            "        A spec cited as an authority is a DECISION RECORD -- it transitions"
        )
        print("        status, it is never deleted. Confirm before proposing removal.")

    if live:
        sweep.print_cut()
        sweep.print_hint([path for path, _, _ in live], 25)
        return 1
    if sweep.cut:
        return _unmeasured(target, sweep.cut + sweep.less)
    if sweep.unread.get(_SHUT):
        return _shut_out(target, len(sweep.unread[_SHUT]))
    return 0


def _disposed(text: str, above: str, entry: str, twins: dict[str, list[str]]) -> bool:
    """Does the plan `text` name `entry`, a file or folder of the folder `above`? By its path from the
    project root or from that folder, by the end of its path where that fits no other entry, or by its
    bare name where no other entry has it (`twins` are the entries by name). A name after a slash is
    the end of a path: `old/spec.md` does not name `spec.md`."""

    def ways(one: str) -> list[str]:
        parts = [part for part in f"{above}/{one}".split("/") if part != "."]
        return ["/".join(parts[start:]) for start in range(len(parts))]

    name = entry.rsplit("/", 1)[-1]
    taken = {way for one in twins[name] if one != entry for way in ways(one)}
    others = {*taken, *twins} - {name}
    whole, *_ = ways(entry)
    # Whatever leads to the project root may stand before the whole path, but not before a name alone:
    # `.specs/orders/design.md` is no plan for the `design.md` of the folder that the run is started in.
    if whole != name and _stands_whole(text, whole, others):
        return True
    own = [way for way in ways(entry) if way not in taken]
    if entry != name:
        own.append(entry)
    return any(
        _stands_whole(text, way, others, joined="_-./") for way in (*own, f"./{entry}")
    )


def cmd_coverage(root: Path, target: str, plan: str, per_file: bool = False) -> int:
    """Assert the plan dispositions the WHOLE population.

    A 2026-08-09 run dispositioned 19 of 55 spec directories and read as a complete
    cleanup. The population came from that session's own sweep, so the directories it
    missed were exactly the ones that could have contradicted it.

    `--per-file` closes the granularity hole measured 2026-08-19: the directory mode below
    counts DIRECTORIES, so a plan containing the single string
    one initiative's spec directory dispositioned all 156 files inside it at once.
    Use --per-file whenever the target IS one initiative rather than the whole `.specs` tree.
    """
    plan_path = root / plan
    if not _mode(plan_path):
        print(f"FAIL  plan not found: {plan}\n{_searched(root)}")
        return 2
    text = plan_path.read_text(encoding="utf-8", errors="replace")

    base = root / target
    if not stat.S_ISDIR(_mode(base)):
        print(f"FAIL  target is no folder: {target}\n{_searched(root)}")
        return 2
    if per_file:
        # A file is never dispositioned by its parent directory, which is the trap this mode closes.
        listing, unit = _list_below(base), "file"
    else:
        try:
            folders = [
                p.name
                for p in base.iterdir()
                if stat.S_ISDIR(_mode(p)) and p.name != ".git"
            ]
        except OSError as error:
            print(f"FAIL  could not measure {target}: {error}")
            return 2
        listing, unit = _Listing(sorted(folders), [], []), "directory"
    entries = listing.files
    twins: dict[str, list[str]] = {}
    for entry in entries:
        twins.setdefault(entry.rsplit("/", 1)[-1], []).append(entry)
    above = base.relative_to(root).as_posix()
    slashed = text.replace("\\", "/")  # a path as Windows writes it
    missing = [
        entry for entry in entries if not _disposed(slashed, above, entry, twins)
    ]

    print(
        f"COVERAGE  plan={plan}  population={target}  granularity={unit}\n{_searched(root)}"
    )
    print(f"  entries in population : {len(entries)}")
    print(f"  named in plan         : {len(entries) - len(missing)}")
    listing.report()
    if missing:
        print()
        print(
            f"FAIL  {len(missing)} entr(ies) have NO disposition -- the plan would read as"
        )
        print("      complete while silently covering a subset:")
        for name in missing[:25]:
            print(f"        {target.rstrip('/')}/{name}")
        if len(missing) > 25:
            print(f"        ... +{len(missing) - 25} more")
        print(
            "      Write each as it stands here, or by its bare name where no other entry has that."
        )
        print(
            "      A name after a slash counts only as the end of the path that stands here."
        )
        return 1
    if listing.unread:
        listing.print_unread(target)
        return 2

    print()
    print("PASS  every entry in the population is dispositioned")
    if not per_file:
        print(
            "      NOTE: directory granularity. A plan naming only this directory would"
        )
        print(
            "      pass while covering none of its files -- re-run with --per-file for an"
        )
        print("      initiative-scoped plan.")
    return 0


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the last value
    silently, so a second --root would decide, unseen, what is judged. Some options here have a
    default, so the action remembers that it ran and does not read that from the value."""

    given = False

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if self.given:
            parser.error(f"{option_string} is given twice")
        self.given = True
        setattr(namespace, self.dest, values)


def main() -> int:
    # The kit prints this script with `python -E`, which ignores PYTHONUTF8: text that the
    # console's character set cannot show must not stop the run.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_census = sub.add_parser(
        "census", help="per-file partition + exhaustiveness assertion"
    )
    p_census.add_argument("--root", action=_Once, default=".specs")

    p_ev = sub.add_parser(
        "evidence", help="classify a symbol as CODE / DOC-ONLY / ABSENT"
    )
    p_ev.add_argument(
        "--symbol",
        action=_Once,
        required=True,
        help="text to find, searched as a fixed string: no pattern syntax, no escaping",
    )
    p_ev.add_argument(
        "--spec-root",
        action=_Once,
        default=".specs",
        help="the folder that holds the specs (default .specs): a hit in it is a sketch, never code",
    )
    p_ev.add_argument(
        "--ref",
        action=_Once,
        default="HEAD",
        help="commit-ish to search (default HEAD); pass the ref the roadmap step verified",
    )
    p_ev.add_argument(
        "--code-suffix",
        action="append",
        default=[],
        dest="code_suffixes",
        metavar="SUFFIX",
        help="count this file suffix as code, e.g. .cs (repeatable)",
    )

    p_refs = sub.add_parser("refs", help="working-tree inbound-reference sweep")
    p_refs.add_argument("--target", action=_Once, required=True)
    p_refs.add_argument(
        "--plan",
        action=_Once,
        help="the clean-up plan: its lines are listed as expected and not counted",
    )

    p_cov = sub.add_parser(
        "coverage", help="assert the plan dispositions the whole population"
    )
    p_cov.add_argument("--root", action=_Once, default=".specs")
    p_cov.add_argument("--plan", action=_Once, required=True)
    p_cov.add_argument(
        "--per-file",
        action="store_true",
        help="require every FILE to be named, not merely its directory (the 156-in-1-row trap)",
    )

    p_kinds = sub.add_parser(
        "kinds", help="per-file artifact-KIND classification + completeness assertion"
    )
    p_kinds.add_argument("--root", action=_Once, required=True)
    p_kinds.add_argument("--manifest", action=_Once, default=None)
    p_kinds.add_argument(
        "--list",
        dest="listing",
        action="store_true",
        help="print every file under its kind, so a plan can quote membership not just counts",
    )

    p_extr = sub.add_parser(
        "extraction",
        help="is a scaffolding file SPENT (its reasoning has another home)?",
    )
    p_extr.add_argument("--target", action=_Once, required=True)
    p_extr.add_argument(
        "--records",
        action=_Once,
        nargs="*",
        default=None,
        help="decision-record filename globs (default: topology/roadmap/execution-plan/...)",
    )

    p_fd = sub.add_parser(
        "fundep",
        help="is this path read by an executable (load-bearing, not a citation)?",
    )
    p_fd.add_argument("--target", action=_Once, required=True)

    for sweeping in (p_refs, p_extr, p_fd, p_ev):
        sweeping.add_argument(
            "--within",
            action=_Once,
            metavar="FOLDER",
            help="the outermost folder to search, whatever its size (default: every repository around)",
        )

    args = parser.parse_args()
    root = repo_root()
    ours, its = _top_of(Path.cwd()), _top_of(Path(__file__).resolve().parent)
    if ours and its and root != its and ours.samefile(its):
        print(
            f"NOTE  git holds no file of {root.as_posix()}, so it is read as a project of its own.\n"
            f"      To read {its.as_posix()}, start the script there."
        )

    if args.cmd == "census":
        return cmd_census(root, args.root)
    if args.cmd == "kinds":
        return cmd_kinds(root, args.root, args.manifest, args.listing)
    if args.cmd == "extraction":
        return cmd_extraction(args.target, args.records or [], args.within)
    if args.cmd == "fundep":
        return cmd_fundep(args.target, args.within)
    if args.cmd == "evidence":
        suffixes = tuple(
            s if s.startswith(".") else f".{s}" for s in args.code_suffixes
        )
        return cmd_evidence(
            project_root(),
            args.symbol,
            args.spec_root,
            args.ref,
            suffixes,
            args.within,
        )
    if args.cmd == "refs":
        return cmd_refs(args.target, args.within, args.plan)
    if args.cmd == "coverage":
        return cmd_coverage(root, args.root, args.plan, args.per_file)
    return 2


if __name__ == "__main__":
    try:
        code = main()
    except OSError as error:
        # A manifest or a plan that cannot be opened is no failed gate.
        print(f"FAIL  could not measure: {error}")
        code = 2
    sys.exit(code)
