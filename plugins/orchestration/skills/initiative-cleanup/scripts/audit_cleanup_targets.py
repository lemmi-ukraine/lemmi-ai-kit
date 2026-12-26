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

Where paths are read from
-------------------------
Start the script in the project root: every path is read from the working folder. Only a script
that lies in the project's own repository, or is started outside every repository, reads them from
the top folder of the repository that holds the script. `refs`, `fundep`, `evidence` and
`extraction` look for what lies around a target, so from inside a `.specs` that is a repository of
its own they read the project that holds it. Each names the folder it searched.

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
            on any file no kind claims. This is the gate the 135 files walked past.
  extraction  Is a scaffolding file SPENT? Only if its reasoning already lives in a decision
            record. A brief with no other home is not spent, whatever its session's status.
  fundep    Is a path read by an executable (shell array, python literal)? Then it is a
            FUNCTIONAL dependency, not a citation, and moving it breaks a program. The target is
            read as in `refs`.
  evidence  Classify a symbol as CODE / DOC-ONLY / ABSENT in a ref (--ref, default HEAD),
            and flag it if it is shared across several spec directories on disk (a shared
            symbol proves nothing about any one). The symbol is searched as a fixed string,
            never as a pattern. A hit in a file type counted as neither code nor
            documentation is NO VERDICT; --code-suffix counts a type as code.
  refs      Inbound-reference sweep for a deletion target, using a working-tree walk of
            every non-binary file -- `git grep` reads the index and cannot see untracked
            files. The target is its path from the project root. One that is on the disk under
            another name or not at all could not be measured, unless git still knows it: then what
            is found are references to a file that is gone.
  coverage  Assert that every FILE under a root is dispositioned by the plan document, so a
            partial audit cannot present itself as a complete one. With --per-file, a file that
            shares its name with another counts only where the plan writes its path.

Exit codes: 0 = gate passed, 1 = gate failed, 2 = usage error, or a search that could not run
(a ref that does not resolve, a `git grep` that failed, a census whose listing failed): never
read a 2 as ABSENT, as untracked or as a pass. The census also stops with 2 while GIT_DIR,
GIT_WORK_TREE, GIT_COMMON_DIR or GIT_INDEX_FILE is set. So is a target of refs, fundep or
extraction that neither the disk nor git holds, or that is not written as its path from the
project root. An option that takes a value is refused
when it is given twice; only --code-suffix may repeat.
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
import subprocess
import sys
import unicodedata
from collections.abc import Collection
from pathlib import Path, PurePath, PurePosixPath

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

# Reference sweeps skip these: archives and scratch, where a stale pointer is expected and
# rewriting one would falsify a historical record.
ARCHIVE_MARKERS = (
    "/.ai/tmp/",
    "/backups/",
    "/.git/",
    "/node_modules/",
    "/__pycache__/",
)

# Folders that only a tool fills, and fills again. The census counts what git ignores in them and
# flags nothing for it: else each folder with a Python script that has run would read MIXED. No other
# cache is listed, since it is one row of the census. `backups` and `.ai/tmp` are no caches: what
# someone put there may exist nowhere else.
CACHE_FOLDERS = frozenset({"node_modules", "__pycache__"})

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
)

MANIFEST_NAME = "cleanup-kinds.txt"

# Settings that make git answer for the repository or index they name, not for the folder's own; a
# git hook exports some of them. To leave them out would pass a folder that fails with them.
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def _top_of(folder: Path) -> Path | None:
    """The top folder of the repository around `folder`. As for git, an empty `.git` folder is none."""
    for around in (folder, *folder.parents):
        entry = around / ".git"
        try:
            if entry.is_file() or (entry.is_dir() and any(entry.iterdir())):
                return around
        except PermissionError:  # it is there, and git will say that it cannot be read
            return around
    return None


def _root_for(folder: Path) -> Path:
    """The folder that paths are read from when the script is started in `folder`.

    A plugin's own repository, such as a `~/.claude` under git, holds nothing of the project: a sweep
    of it found no reference to anything. So the script's place counts only when its repository is
    that of `folder`, where a copy in the project may be started in any folder of it, or when
    `folder` lies in none.
    """
    ours, its = _top_of(folder), _top_of(Path(__file__).resolve().parent)
    if its is not None and (ours is None or ours.samefile(its)):
        return its
    return folder


def repo_root() -> Path:
    """The root of the gates that look into a folder.

    Never hardcode an absolute path: drive letter, username and clone location all
    differ per engineer.
    """
    return _root_for(Path.cwd())


def project_root() -> Path:
    """The root of the gates that look for what lies around a target: programs, records and code.
    A `.specs` that is a repository of its own holds none of these."""
    top = _top_of(Path.cwd())
    if top is not None and top.name == ".specs":
        return _root_for(top.parent)
    return repo_root()


def _searched(root: Path) -> str:
    return f"  searched in : {root.as_posix()}"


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


def git(folder: Path, *args: str, **settings: str) -> list[str]:
    """Run a git command in `folder` and return the names it prints with `-z`. Without `-z` git puts
    a name that holds a quote, a tab or a line break in quotes, and it is no name on the disk.
    `settings` are added to the environment of this one command.
    Raises OSError on any exit but 0, since a failed listing read as 'no rows' calls a tracked file
    untracked, and while one of PINNED is set."""
    for name in PINNED:
        if name in os.environ:
            raise OSError(f"{name} is set, so git answers for what it names: unset it")
    proc = subprocess.run(
        [find_program("git"), "-C", str(folder), *args],
        capture_output=True,
        env={**os.environ, **settings},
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
    )
    if proc.returncode not in (0, 1):
        message = " ".join(proc.stderr.split())[:200] or "no message"
        return [], f"exit {proc.returncode}: {message}"
    return [row for row in proc.stdout.split("\0") if row], None


def _read_text_unless_binary(path: Path) -> str | None:
    """The file's text, or None when it is unreadable or `git grep -I` would skip it as binary."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:BINARY_SNIFF_BYTES]:
        return None
    return data.decode("utf-8", errors="replace")


# What follows a name that is only the beginning of a longer one: `notes.md` in `notes.md.bak`.
_NAME_GOES_ON = re.compile(r"[-._]*[^\W_]")


def _stands_whole(
    text: str, name: str, others: Collection[str] = (), joined: str = "_-."
) -> bool:
    """Does `name` stand in `text` as a whole name, and not only as a part of a longer one?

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
            return True
        at = text.find(name, at + 1)
    return False


def _path_from(root: Path, target: str) -> str:
    """The path of `target` from `root`: "." for `root` itself, "" for one outside it. The disk says
    what lies in `root`, because a full path may come through a link."""
    typed = root / target
    if typed.name == "..":
        full = Path(os.path.realpath(typed))
    else:
        full = Path(os.path.realpath(typed.parent)) / typed.name
    for above in (full, *full.parents):
        if above.exists() and above.samefile(root):
            return full.relative_to(above).as_posix()
    return ""


def _git_holder(folder: Path, rest: str) -> str:
    """Where the repository of `folder` holds `rest`, which is not on the disk: "" when nowhere.

    A target that git knows is measured without its files, because Step 4b sweeps again once a file is
    removed, to find what still names it. The index knows a file that only the disk lost, the history
    of HEAD one that `git rm`, `git mv` or a commit took away."""
    name = f":(literal){rest}"
    # Without these two a partial clone may ask its remote for what it lacks.
    offline = {"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "_"}
    if git(folder, "ls-files", "-z", "--", name, **offline):
        return "the index"
    newest = ("rev-list", "-n1", "--full-history", "HEAD", "--", name)
    return "the history of HEAD" if git(folder, *newest, **offline) else ""


def _name_from_root(root: Path, target: str) -> tuple[str, str]:
    """The name a sweep looks for, and where git holds it when it is not on the disk (else "").

    A sweep compares text, so a name that nothing has finds nothing, and nothing found reads as a
    pass. Raises ValueError for a target that is not written as its path from `root`, and for one that
    neither the disk nor git holds under that name."""
    here = root.resolve().as_posix()
    name = target.rstrip("/")
    path = PurePath(name)
    if path.anchor or ".." in path.parts or path.as_posix() != name or name == ".":
        form = _path_from(root, target)
        if form == ".":
            raise ValueError(f"it is the project root itself, {here}")
        if not form:
            raise ValueError(f"it lies outside the project root, {here}")
        raise ValueError(
            f"a sweep looks for the path from the project root, as text: write it as {form}"
        )
    folder = root
    for depth, part in enumerate(path.parts):
        if not os.path.lexists(folder / part):
            try:
                holder = _git_holder(folder, "/".join(path.parts[depth:]))
                why = "git holds none"
            except OSError as error:
                holder, why = "", f"git gives no answer ({error})"
            if holder:
                return name, holder
            raise ValueError(
                f"there is no such file or folder in {here}, which this run takes for the project\n"
                f"      root, and {why}.\n"
                "      Start the script in the project root and write the path from there. For a target that\n"
                "      you removed and git never held, use the search of Step 4b."
            )
        # A disk that ignores letter case finds `Billing` for `billing`, and no line that names one
        # names the other. The two Unicode forms of one letter are one name.
        entries = [unicodedata.normalize("NFC", entry) for entry in os.listdir(folder)]
        typed = unicodedata.normalize("NFC", part)
        if typed not in entries:
            near = (entry for entry in entries if entry.casefold() == typed.casefold())
            raise ValueError(
                f"there is no {part} in {folder.resolve().as_posix()}, only {next(near, 'another name')}"
            )
        folder /= part
    return name, ""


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
    if not os.path.lexists(entry) or (entry.is_dir() and not any(entry.iterdir())):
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
        if path.is_file() and not in_git_folder(path.parent) and path not in broken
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
        if not base.exists():
            print(f"FAIL  target does not exist: {target}\n{_searched(root)}")
            return 1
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


def _load_manifest(
    root: Path, target: str, manifest: str | None
) -> list[tuple[str, str]]:
    """Read `kind: glob` lines from an initiative's own kind manifest.

    The manifest is a COMMITTED artifact, not a convenience: declaring which kind each
    artifact belongs to is a decision, and a decision that lives only in a session's head is
    the thing this gate exists to stop. Lines are `kind: glob`, `#` comments ignored.
    """
    path = root / manifest if manifest else root / target / MANIFEST_NAME
    if not path.exists():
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
    if not base.exists():
        print(f"FAIL  target does not exist: {target}\n{_searched(root)}")
        return 2

    rules = _load_manifest(root, target, manifest) + list(DEFAULT_KIND_RULES)
    files = sorted(
        p.relative_to(base).as_posix()
        for p in base.rglob("*")
        if p.is_file()
        and not any(m in f"/{p.relative_to(root).as_posix()}" for m in ARCHIVE_MARKERS)
    )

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
        f"{'' if (root / target / MANIFEST_NAME).exists() else '  (ABSENT -- defaults only)'}"
    )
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

    print()
    print("PASS  every file is claimed by exactly one kind")
    print("      REMINDER: a kind is not a disposition. Each row above still needs its")
    print("      life-ending condition proven before anything moves.")
    return 0


def _cites_this_file(line: str, target: str, name: str) -> bool:
    """Does this line cite THIS file, or merely a different file with the same basename?

    Measured 2026-08-19: `.ai/ai-changelog.md` cites
    `.ai/handoffs/<date>-<name>.md` -- the session's HAND-OFF. A brief
    of the same basename lives in `briefs/`, and a bare-basename match scored the brief "spent"
    against a citation of a different file. Worse, the file actually cited is in `.ai/handoffs/`,
    which is gitignored, so the "other home" was not durable either.
    """
    if target in line:
        return True
    if name not in line:
        return False
    # The basename appears somewhere. Recover the full path FRAGMENT around each occurrence and
    # accept only if that fragment is a genuine SUFFIX of the target path. That distinguishes
    # `briefs/<name>.md` (a suffix -> a real citation) from
    # `.ai/handoffs/<date>-<name>.md` (not a suffix -> a different
    # file that merely CONTAINS the basename), while still matching a fragment written relative
    # to another root, e.g. `<capture-dir>/<file>.txt` inside a shell
    # FILES=() array -- which a strict prefix comparison misses and a bare-substring match
    # over-accepts.
    pathish = set(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_./"
    )
    for idx in (m for m in range(len(line)) if line.startswith(name, m)):
        start = idx
        while start > 0 and line[start - 1] in pathish:
            start -= 1
        fragment = line[start : idx + len(name)]
        if fragment == name or target == fragment or target.endswith(f"/{fragment}"):
            return True
    return False


def cmd_extraction(root: Path, target: str, records: list[str]) -> int:
    """Is this scaffolding file SPENT? Only if its reasoning already lives elsewhere.

    Two independent ways to fail, and either one keeps the file:
      1. The file's own text says its work has not happened yet (PENDING_MARKERS).
      2. No decision record cites it, so archiving it is the only copy leaving the repo.

    Measured 2026-08-19: several briefs in one initiative's folder carry traps
    recorded nowhere else, and one is a brief for a deferred-gates session
    scheduled ~2 weeks out. "The session returned" is not the test; "the reasoning has
    another home" is.
    """
    path = root / target
    if not path.exists():
        print(f"FAIL  target does not exist: {target}\n{_searched(root)}")
        return 2

    # The file is left out of the records by its name, so another form of the name would make a record
    # that names itself its own other home.
    try:
        needle, _ = _name_from_root(root, target)
        if needle != target:
            raise ValueError(f"it is a file: write it as {needle}")
    except (OSError, ValueError) as error:
        print(f"FAIL  could not measure {target}: {error}")
        return 2

    text = path.read_text(encoding="utf-8", errors="replace")
    name = path.name
    pending = [m for m in PENDING_MARKERS if m.lower() in text.lower()]

    record_globs = records or [
        "topology.md",
        "roadmap.md",
        "execution-plan.md",
        "forward-plan.md",
        "*changelog*.md",
        "*DECISION*.md",
    ]
    homes: list[tuple[str, int, str]] = []
    open_cites: list[tuple[str, int, str]] = []
    for candidate in root.rglob("*.md"):
        rel = candidate.relative_to(root).as_posix()
        if any(m in f"/{rel}" for m in ARCHIVE_MARKERS) or rel == target:
            continue
        if not any(PurePosixPath(candidate.name).match(g) for g in record_globs):
            continue
        body = candidate.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(body.splitlines(), 1):
            if not _cites_this_file(line, target, name):
                continue
            row = (rel, lineno, line.strip()[:88])
            if any(m in line.lower() for m in OPEN_STATE_MARKERS):
                open_cites.append(row)
            elif _stands_whole(line, name):  # `run.md.bak` is no home of `run.md`
                homes.append(row)

    print(f"EXTRACTION  {target}\n{_searched(root)}")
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
            "        evidence of extraction when the citing line says the work is unfinished."
        )
        return 1

    if pending:
        print()
        print("  STOP  this file's OWN TEXT says its work has not happened:")
        for marker in pending:
            print(f"          {marker!r}")
        print(
            "        Scaffolding for a session that has not run is NOT spent. It stays."
        )
        return 1

    if not homes:
        print()
        print("  NOT SPENT  no decision record carries this file's reasoning.")
        print(
            "        Archiving it now removes the only copy from the repo. Either extract"
        )
        print("        the reasoning into a decision record FIRST, or keep the file.")
        return 1

    print()
    print(
        "  SPENT  the reasoning has another home. Archiving removes a duplicate, not a record."
    )
    return 0


def _is_inside(rel: str, needle: str) -> bool:
    """Is the file `rel` the target or a file of it? A neighbour (`billing-v2` beside `billing`) is
    neither, though its name begins with the target's."""
    return rel == needle or rel.startswith(f"{needle}/")


def _names_only_itself(line: str, rel: str, needle: str, name: str) -> bool:
    """Is `rel` a neighbour, and does this line of it hold `name`, the target's path or the end of it,
    only as a part of the neighbour's own name? Such a line is no reference to the target."""
    if not rel.startswith(needle):
        return False
    neighbour = "/".join(rel.split("/")[: needle.count("/") + 1])
    return not _stands_whole(line, name, (neighbour[len(needle) - len(name) :],))


def cmd_fundep(root: Path, target: str) -> int:
    """Is this path READ BY A PROGRAM rather than merely cited by a document?

    A citation goes stale silently and is fixed by an edit. A functional dependency BREAKS,
    and no amount of re-annotation repairs it. A regeneration script in
    one initiative's folder holds 9 capture paths in a `FILES=()` array; each is an
    argument to a running program, not a reference in prose. Crossing that line without
    noticing is how a documentation sweep silently becomes a code change.
    """
    try:
        needle, held = _name_from_root(root, target)
    except (OSError, ValueError) as error:
        print(f"FAIL  could not measure {target}: {error}")
        return 2
    base = needle.rsplit("/", 1)[-1]
    hits: list[tuple[str, int, str]] = []

    for path in root.rglob("*"):
        if not path.is_file() or path.suffix not in {
            ".sh",
            ".py",
            ".bash",
            ".ps1",
            ".yaml",
            ".yml",
        }:
            continue
        rel = path.relative_to(root).as_posix()
        if any(m in f"/{rel}" for m in ARCHIVE_MARKERS) or _is_inside(rel, needle):
            continue
        try:
            body = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(body.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith(("#", "//", '"""', "'''")):
                continue  # a comment mentioning the path is a citation, not a dependency
            # Two filters, both from measured false positives on 2026-08-19:
            #   * `_cites_this_file` rejects a same-named file in another directory --
            #     `.specs/<another-initiative>/<script>.py` referencing ITSELF
            #     was scored a dependency on this initiative's `<script>.py`.
            #   * a program addresses a file by PATH, so require a separator. Without it this
            #     gate flagged its own SKILL.md prose ("a regeneration script holds 9
            #     capture paths") as a functional dependency.
            if "/" not in line or not _cites_this_file(line, needle, base):
                continue
            if _names_only_itself(line, rel, needle, base):
                continue
            hits.append((rel, lineno, stripped[:88]))

    print(f"FUNDEP  target={needle}\n{_searched(root)}")
    if held:
        print(f"  NOTE  not on the disk: git holds it in {held}")
    print(f"  executable references : {len(hits)}")
    for rel, lineno, line in hits[:20]:
        print(f"    {rel}:{lineno}: {line}")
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
        return 1

    print()
    print("PASS  no executable reads this path -- any inbound reference is a citation")
    return 0


def _spec_dirs_naming(root: Path, spec_root: str, symbol: str) -> list[str]:
    """Names of the folders directly under the spec root whose files mention the symbol.

    Read from the working tree, never from a ref: spec folders are routinely untracked, so a
    ref's `git grep` could not see them and a symbol named by several would never be SHARED.
    """
    base = root / spec_root
    if not base.is_dir():
        return []
    owning: list[str] = []
    for folder in sorted(p for p in base.iterdir() if p.is_dir()):
        for path in folder.rglob("*"):
            rel = path.relative_to(base).as_posix()
            if not path.is_file() or any(m in f"/{rel}" for m in ARCHIVE_MARKERS):
                continue
            text = _read_text_unless_binary(path)
            if text is not None and symbol in text:
                owning.append(folder.name)
                break
    return owning


def cmd_evidence(
    root: Path,
    symbol: str,
    spec_root: str,
    ref: str = "HEAD",
    code_suffixes: tuple[str, ...] = (),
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
    """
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
    code = [p for p in paths if Path(p).suffix in counted]
    docs = [p for p in paths if p not in code and Path(p).suffix in DOC_SUFFIXES]
    other = [p for p in paths if p not in code and p not in docs]

    print(f"EVIDENCE  symbol={symbol!r}  ref={ref}\n{_searched(root)}")
    if code:
        verdict = "IMPLEMENTED"
    elif other:
        uncounted = ", ".join(sorted({Path(p).suffix or "(no suffix)" for p in other}))
        verdict = (
            f"NO VERDICT: hits in uncounted file types ({uncounted}); see --code-suffix"
        )
    elif docs:
        verdict = "DOC-ONLY  (documentation of the thing, NOT the thing)"
    else:
        verdict = "ABSENT -- NO VERDICT (this is NOT 'not implemented')"
    print(f"  verdict : {verdict}")

    for label, group in (("code", code), ("other", other), ("docs", docs)):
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

    owning = _spec_dirs_naming(root, spec_root, symbol)
    if len(owning) > 1:
        print()
        print(
            f"  WARN  symbol appears under {len(owning)} spec dirs -- it is SHARED, so it"
        )
        print(
            "        proves nothing about any single one. Pick a symbol unique to the spec."
        )
        for name in owning[:8]:
            print(f"          {spec_root}/{name}")
        return 1

    return 0 if code else 1


def cmd_refs(root: Path, target: str) -> int:
    """Inbound-reference sweep over the WORKING TREE.

    `git grep` reads the index and cannot see untracked files. Measured 2026-08-04: after a
    real retirement `git grep` returned 0 inbound references while a working-tree walk
    returned 10+, all in a live hand-off whose preconditions then silently failed.

    The walk opens every file of every type, ignored or not. It skips the archive markers
    and binary files, the one filter `git grep -I` also applies: a suffix list cannot know
    which language cites the target (a C# comment naming a spec folder was never opened).
    """
    try:
        needle, held = _name_from_root(root, target)
    except (OSError, ValueError) as error:
        print(f"FAIL  could not measure {target}: {error}")
        return 2
    live: list[tuple[str, int, str]] = []
    archived = 0

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if _is_inside(rel, needle):
            continue  # self-references die with the target
        if any(m in f"/{rel}" for m in ARCHIVE_MARKERS):
            archived += 1
            continue
        text = _read_text_unless_binary(path)
        if text is None or needle not in text:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if needle in line and not _names_only_itself(line, rel, needle, needle):
                live.append((rel, lineno, line.strip()[:90]))

    print(f"REFS  target={needle}\n{_searched(root)}")
    if held:
        print(f"  NOTE  not on the disk: git holds it in {held}")
    print(f"  live inbound references : {len(live)}  (archives/scratch skipped)")
    authority = [
        r
        for r in live
        if Path(r[0]).name in AUTHORITY_FILES or r[0].startswith(".claude/skills/")
    ]
    for rel, lineno, line in live[:25]:
        print(f"    {rel}:{lineno}: {line}")
    if len(live) > 25:
        print(f"    ... +{len(live) - 25} more")

    if authority:
        print()
        print(
            f"  STOP  {len(authority)} reference(s) come from CLAUDE.md/AGENTS.md or a skill."
        )
        print(
            "        A spec cited as an authority is a DECISION RECORD -- it transitions"
        )
        print("        status, it is never deleted. Confirm before proposing removal.")
        return 1

    return 1 if live else 0


def _path_stands(text: str, above: str, rel: str, twins: Collection[str]) -> bool:
    """Does `text` name the file `rel` of the folder `above` by a path? `twins` are all files of that
    folder that have its name. A plan writes a path from the project root or from the folder, and a
    part of it counts when it fits no other twin; the name alone fits all of them."""

    def ways(file: str) -> list[str]:
        parts = [part for part in f"{above}/{file}".split("/") if part != "."]
        return ["/".join(parts[start:]) for start in range(len(parts) - 1)]

    others = {way for twin in twins if twin != rel for way in ways(twin)}
    # Whatever leads to the project root may stand before the whole path, the first of the ways.
    if any(_stands_whole(text, way, others) for way in ways(rel)[:1]):
        return True
    own = [f"./{rel}", *(way for way in ways(rel) if way == rel or way not in others)]
    return any(_stands_whole(text, way, others, joined="_-./") for way in own)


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
    if not plan_path.exists():
        print(f"FAIL  plan not found: {plan}\n{_searched(root)}")
        return 2
    text = plan_path.read_text(encoding="utf-8", errors="replace")

    base = root / target
    if not base.is_dir():
        print(f"FAIL  target is no folder: {target}\n{_searched(root)}")
        return 2
    shared: set[str] = set()
    if per_file:
        entries = sorted(
            p.relative_to(base).as_posix()
            for p in base.rglob("*")
            if p.is_file()
            and not any(
                m in f"/{p.relative_to(root).as_posix()}" for m in ARCHIVE_MARKERS
            )
        )
        # A file counts as dispositioned if the plan names it by its path or, when no other
        # file has it, by its own basename -- never by its parent directory, which is the trap
        # this mode closes.
        twins: dict[str, list[str]] = {}
        for rel in entries:
            twins.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
        shared = {rel for rels in twins.values() if len(rels) > 1 for rel in rels}
        above = base.relative_to(root).as_posix()
        slashed = text.replace("\\", "/")  # a path as Windows writes it
        missing = [
            rel
            for rel in entries
            if not (
                _path_stands(slashed, above, rel, twins[rel.rsplit("/", 1)[-1]])
                if rel in shared
                else _stands_whole(text, rel.rsplit("/", 1)[-1], twins)
            )
        ]
        unit = "file"
    else:
        entries = sorted(p.name for p in base.iterdir() if p.is_dir())
        missing = [name for name in entries if not _stands_whole(text, name, entries)]
        unit = "directory"

    print(
        f"COVERAGE  plan={plan}  population={target}  granularity={unit}\n{_searched(root)}"
    )
    print(f"  entries in population : {len(entries)}")
    print(f"  named in plan         : {len(entries) - len(missing)}")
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
        if unnamed := shared.intersection(missing):
            print(
                f"      Files here whose name another file has too: {len(unnamed)}. Write their paths as they"
            )
            print("      stand here: a bare name names neither.")
        return 1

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
    p_ev.add_argument("--spec-root", action=_Once, default=".specs")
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

    args = parser.parse_args()
    root = repo_root()

    if args.cmd == "census":
        return cmd_census(root, args.root)
    if args.cmd == "kinds":
        return cmd_kinds(root, args.root, args.manifest, args.listing)
    if args.cmd == "extraction":
        return cmd_extraction(project_root(), args.target, args.records or [])
    if args.cmd == "fundep":
        return cmd_fundep(project_root(), args.target)
    if args.cmd == "evidence":
        suffixes = tuple(
            s if s.startswith(".") else f".{s}" for s in args.code_suffixes
        )
        return cmd_evidence(
            project_root(), args.symbol, args.spec_root, args.ref, suffixes
        )
    if args.cmd == "refs":
        return cmd_refs(project_root(), args.target)
    if args.cmd == "coverage":
        return cmd_coverage(root, args.root, args.plan, args.per_file)
    return 2


if __name__ == "__main__":
    sys.exit(main())
