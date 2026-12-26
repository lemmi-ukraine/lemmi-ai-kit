"""What a repository's shared branch holds, as this machine last fetched it, read through git and
never from the files on the disk.

The shared branch is the one `refs/remotes/origin/HEAD` names (`default_branch`), never a guess.
`read` lists its files once; the `Branch` it gives reads the bytes of some of them, one git run for
each question however many files it is asked about. Every call goes through `git_objects`:
read-only commands that start no program the repository's settings name, and nothing is fetched.

What git holds is not always what a checkout holds. A file that git may rewrite at checkout
(`Branch.rewritten`) and a link that cannot be followed for certain (`Branch.targets`) are told
apart here from a plain file, and a submodule by its mode, so that no caller compares them as if
git's bytes were the checkout's.

Standard library, `git_objects` and `spec_tables` only.
"""

from __future__ import annotations

import codecs
import fnmatch
import os
import posixpath
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit.git_objects import (
    BranchState,
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _Entry,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
    _tree_entries,  # pyright: ignore[reportPrivateUsage]
    branch_not_known,
    default_branch,
    last_fetch,
)
from lemmi_ai_kit.spec_tables import CouldNotMeasure

# The modes git gives a link and a submodule in a tree.
LINK, SUBMODULE = "120000", "160000"
ATTRIBUTES = ".gitattributes"

# Also said when git stops for another reason, such as a damaged store or too little time.
NOT_WHOLE = (
    "git could not read all of {branch} on this machine, as in a partial clone; "
    "nothing was fetched"
)
GIT_REFUSED = "git could not read it here ({line})"
NAME_NOT_HELD = "it holds a file name this system cannot hold"

# The attributes that make a checkout hold other bytes than git does, a line ending apart.
_REWRITES_RE = re.compile(r"(?:filter|working-tree-encoding)=.+|ident", re.DOTALL)
MACRO = "[attr]"
# What separates the words of a line for git. Any other blank, such as U+00A0, is part of a name.
_BLANKS_RE = re.compile(r"[ \t\r]+")
# An absolute path in a line git printed: up to the quote or the `: ` that ends it, for a path may
# hold blanks.
_ABSOLUTE_RE = re.compile(r"(?<![^\s'\"(=])(?:[A-Za-z]:)?[\\/](?=\S)(?:(?!: )[^'\"])*")


class NotWhole(Exception):
    """git could not read an object of the branch here; the text is the reason to print."""


@dataclass(frozen=True)
class NotKnown:
    """Why the shared branch cannot be compared, on one line, and the branch the clone stands on:
    empty for none, None when git could not say."""

    reason: str
    here: str | None


@dataclass(frozen=True)
class Branch:
    """The shared branch `name` (`origin/dev`) of the repository at `top`: the branch the clone
    stands on (empty for none), the day of the last fetch (empty when not known), and its files,
    links and submodules by path."""

    top: Path
    name: str
    here: str
    fetched: str
    files: Mapping[str, _Entry]

    def content(self, paths: Iterable[str]) -> dict[str, bytes]:
        """The bytes of each of `paths`, which are files or links of `files`; `NotWhole` when one
        is not on this machine."""
        ids = {path: self.files[path].object_id for path in paths}
        try:
            held = _blobs(self.top, sorted(set(ids.values())))
        except (CouldNotMeasure, _GitFailed):
            raise NotWhole(NOT_WHOLE.format(branch=self.name)) from None
        return {path: held[object_id] for path, object_id in ids.items()}

    def targets(self, paths: Iterable[str]) -> dict[str, str | None]:
        """The file each of `paths` stands for: itself, or the one a link names; None for a link
        this cannot follow for certain (out of the repository, to its top folder, through another
        link, to nothing). A link to a folder below the top one, which no walk enters, is left out."""
        found: dict[str, str | None] = {path: path for path in paths}
        links = [path for path in found if self.files[path].mode == LINK]
        folders = _folders_of(self.files) if links else set[str]()
        for path, data in self.content(links).items():
            named = _named_by_link(path, data)
            if named in folders:
                del found[path]
                continue
            entry = self.files.get(named)
            plain = entry is not None and entry.mode not in (LINK, SUBMODULE)
            found[path] = named if plain else None
        return found

    def rewritten(self, paths: Iterable[str]) -> set[str]:
        """Those of `paths` to which a checkout may give other bytes than git holds, by a
        `.gitattributes` on the way to them. A pattern is matched widely: a doubt counts as yes."""
        asked = {
            path: [
                rules
                for folder in _folders_to(path)
                if (rules := posixpath.join(folder, ATTRIBUTES)) in self.files
            ]
            for path in paths
        }
        held = self.content({rules for named in asked.values() for rules in named})
        rewriting = {rules: _rewriting(data) for rules, data in held.items()}
        return {
            path
            for path, named in asked.items()
            for rules in named
            if any(_may_match(one, path, rules) for one in rewriting[rules])
        }


def read(top: Path, shown: Path) -> Branch | NotKnown | None:
    """The shared branch of the repository whose top folder is `top`, or why it is not known; None
    without a remote `origin`, since such a repository has none. `shown` is that folder as the run
    prints it. No failure of git leaves this function: each becomes a reason."""
    here: str | None = None
    try:
        default = default_branch(top)
        if default.state is BranchState.NO_ORIGIN:
            return None
        here = _standing(top)
        if default.state is BranchState.NOT_KNOWN:
            return NotKnown(branch_not_known(top, shown), here)
        name = f"origin/{default.name}"
        try:
            entries = _tree_entries(top, f"refs/remotes/{name}")
        except _GitFailed:
            return NotKnown(NOT_WHOLE.format(branch=name), here)
        day = last_fetch(top, default.name)
    except _GitFailed as failed:
        line = without_absolute_paths(failed.line, top, shown)
        return NotKnown(GIT_REFUSED.format(line=line), here)
    except UnicodeError:
        return NotKnown(NAME_NOT_HELD, here)
    files = {entry.path: entry for entry in entries}
    return Branch(top, name, here, "" if day is None else day.isoformat(), files)


def _standing(top: Path) -> str:
    """The branch the clone at `top` stands on; empty for none, as for one with no commit yet."""
    try:
        named = _git(top, "rev-parse", "--symbolic-full-name", "HEAD")
    except _GitFailed:
        return ""
    name = os.fsdecode(named).strip("\n")
    return "" if name == "HEAD" else name.removeprefix("refs/heads/")


def without_absolute_paths(line: str, top: Path, shown: Path) -> str:
    """`line`, which git printed, with the folder `top` written as `shown`, and any other absolute
    path, such as that of a settings file git cannot read, as its last part."""
    for folder in (Path(os.path.realpath(top)), top):
        for spelled in (str(folder), folder.as_posix()):
            line = line.replace(spelled, shown.as_posix())
    return _ABSOLUTE_RE.sub(
        lambda found: re.split(r"[\\/]", found[0].rstrip("\\/"))[-1], line
    )


def _named_by_link(path: str, data: bytes) -> str:
    """The path inside the repository that the link at `path`, whose text is `data`, names; empty
    when it leads out, or may: a `..` after a name climbs from where that name leads, which a link
    can move."""
    try:
        text = os.fsdecode(data)
    except UnicodeError:
        return ""
    parts = text.split("/")
    if text.startswith("/") or ".." in parts[parts.count("..") :]:
        return ""
    named = posixpath.normpath(posixpath.join(posixpath.dirname(path), text))
    return "" if named.split("/")[0] in ("..", ".") else named


def _folders_of(files: Iterable[str]) -> set[str]:
    """Every folder that holds one of `files`, at any depth, the top folder left out."""
    folders: set[str] = set()
    for path in files:
        while (path := posixpath.dirname(path)) and path not in folders:
            folders.add(path)
    return folders


def _folders_to(path: str) -> list[str]:
    """The repository's top folder, as the empty string, and each folder on the way to `path`."""
    folders = [""]
    for part in path.split("/")[:-1]:
        folders.append(posixpath.join(folders[-1], part))
    return folders


def _rewriting(data: bytes) -> list[str]:
    """The pattern of each line of a `.gitattributes` that may rewrite a file it matches, one
    character for each byte. A macro that holds such an attribute may be given to any file, and its
    name, `[attr]<name>`, counts as a pattern that names each one (`_may_match`)."""
    patterns: list[str] = []
    for line in data.removeprefix(codecs.BOM_UTF8).decode("latin-1").split("\n"):
        line = line.partition("\0")[0].strip(" \t\r")  # git reads no line past a NUL
        if line.startswith('"'):
            # A quoted pattern may hold blanks, and git needs none after it, so whatever follows a
            # quote stands among the attributes here, which can only add a doubt.
            line = line.replace('"', '" ')
        words = _BLANKS_RE.split(line)
        if not words[0].startswith("#") and any(
            _REWRITES_RE.fullmatch(word) for word in words[1:]
        ):
            patterns.append(words[0])
    return patterns


def _may_match(pattern: str, path: str, rules: str) -> bool:
    """Whether `pattern` of the attributes file at `rules` may match `path`: byte by byte as git
    does, but wider, in any letter case, with `*` over folders too and with anything where a set in
    brackets or an escaped sign stands. A pattern in quotes counts as one that does."""
    if pattern.startswith(('"', MACRO)):
        return True
    below = path[len(rules) - len(ATTRIBUTES) :]
    # git matches a pattern with no slash with the file's name, any other with its path.
    name = below if "/" in pattern else posixpath.basename(below)
    wide = _without_sets(pattern.lstrip("/")).replace("**/", "*")
    held = name.encode("utf-8", "surrogateescape").decode("latin-1")
    return fnmatch.fnmatchcase(held.lower(), wide.lower())


def _without_sets(pattern: str) -> str:
    """`pattern` with one `*` from its first set in brackets or escaped sign to the end of the last
    one, or to its own end when a bracket stays open there."""
    first = min((at for at in map(pattern.find, "[\\") if at >= 0), default=-1)
    if first < 0:
        return pattern
    escaped = pattern.rfind("\\")
    last = max(pattern.rfind("]"), escaped + 1 if escaped >= 0 else -1)
    rest = pattern[last + 1 :]
    return f"{pattern[:first]}*{'' if last < first or '[' in rest else rest}"
