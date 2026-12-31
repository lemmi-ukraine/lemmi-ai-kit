"""The keys that a commit would keep: in what is staged, or in each commit of a range.

A commit keeps a key for good: the next one can take it out of the file, and it still stands in the
history that a push sends. So what a commit adds is judged before it is made, and once more before it
goes out, commit by commit and never as one net difference.

**What is judged.** For a commit to be made, the staged version of each file it changes, as git stores it,
whatever the working folder holds by now. For each commit of a range, the files as that commit leaves
them, its message, and the text of a signed tag that it merged, which git copies into the commit.
`leak_check.py` is the finder: a key or a token of a known form, a URL with a password or a user name
(some hosts take a token there), a password or a token in the query of an address. A new file counts by
its name too, such as `.env`. An absolute home path, which the finder knows as well, is no key and is
passed over here.

**What counts as new.** A key that no older version of the file held on the same lines: the history has
the others already, and an example that a project keeps on purpose would stop every later commit to its
file. The lines are all that the key takes: both of a field whose value stands on the next one, and those of
a key block down to its END line, since every key of a kind begins with the same line (`secret_forms.Lines`).
A renamed file is compared with the one it was, and a merge with each of its parents, also while it is in
progress: what the other branch holds is not new. A file that is no text has no lines to compare, so its whole
content counts each time it changes.

**What it could not look at** is named and is never part of a clean word: exit 2, or 1 beside a finding.
No line shows a value: `leak_check.masked` goes over each of them, git's own error and what somebody
typed for a range included.
"""

from __future__ import annotations

import codecs
import os
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from lemmi_ai_kit import leak_check
from lemmi_ai_kit.git_objects import (
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.secret_forms import FORMS, refused_name
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.team_project import (
    _TAG_HEADER,  # pyright: ignore[reportPrivateUsage]
    _headers,  # pyright: ignore[reportPrivateUsage]
)

# The largest file that is read. The finder takes up to a fifth of a second for a megabyte of text. For one of
# a file that is no text it takes twice as long, and seven times its size in memory (measured 2026-12-30).
MOST_BYTES = 20_000_000
# How much is held in memory at once, and how many lines of a kind are printed one by one.
_AT_ONCE = 32_000_000
_MOST_LINES = 40

# What `--help` says beside the finder's own words.
PASSED_OVER = (
    "This command passes over an absolute home path.",
    "It does not read the author of a commit, a tag (but the text of a signed one that a commit merged), or a "
    "content that git-lfs keeps outside the commit.",
)
_LOOKED_FOR = (
    f"looked for: {len(FORMS)} known forms of keys and tokens, a user or a password in a URL, a password or a "
    "token in a query, names such as .env; another key, such as a plain password, is not found (--help lists all)"
)
_BEFORE_THE_COMMIT = (
    "Do not commit it: take the value out and stage the file again, or ask whether it may stand there. "
    "The owner of a real key replaces it once it was committed or shown."
)
_BEFORE_THE_PUSH = (
    "Do not push it: a later commit that takes the value out still sends the one that holds it, so that one is "
    "made again, or the person says that it may go out. The owner of a real key replaces it."
)
_TOO_LARGE = f"it has more than {MOST_BYTES // 1_000_000} MB"
_IN_CONFLICT = "its merge conflict is not solved"
_KEPT_BY_LFS = "git-lfs keeps its content outside the commit"
_NO_INDEX = "the index that GIT_INDEX_FILE names is not there; without that variable the repository's own is read"
_FIRST_COMMIT = (
    "; the first commit of a repository has none before it: write <commit>^! for it alone, and "
    "<commit>..<last> for those behind it"
)

_RAW = ("--raw", "-z", "--no-abbrev", "-M", "--ignore-submodules=none")
_GITLINK = "160000"
_NO_OBJECT = re.compile(r"0+")
# How the status of a file reads that no parent holds under this name: one letter for each parent, new,
# copied, renamed, or a link or a submodule before. Behind a C or an R stands how much is alike.
_NEW_NAME = re.compile(r"[ACRT]+[0-9]*")
_LFS_POINTER = b"version https://git-lfs"
_WIDE_MARKS = (
    codecs.BOM_UTF16_LE,
    codecs.BOM_UTF16_BE,
    codecs.BOM_UTF32_LE,
    codecs.BOM_UTF32_BE,
)
# What the command takes for a range. git reads the name of one commit as that commit with all before it.
_RANGE = re.compile(r"[^-\s]\S*\.\.\S*|\.\.\S+|[^-\s]\S*\^!")


@dataclass(frozen=True)
class Look:
    """What a look prints, and its exit code: 0 nothing found, 1 something found, 2 nothing to look at, or
    something that could not be looked at."""

    lines: tuple[str, ...]
    exit_code: int


@dataclass(frozen=True)
class _Change:
    """A file that a commit adds or changes: the object it holds then, and those of its older versions, one
    for each parent that has the file. `commit` is empty for what is staged."""

    commit: str
    path: str
    mode: str
    status: str
    new: str
    old: tuple[str, ...]

    @property
    def place(self) -> str:
        return f"{_short(self.commit)}{leak_check.masked_name(self.path)}"


def _short(commit: str) -> str:
    return f"{commit[:10]} " if commit else ""


def _count(number: int, what: str) -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"


# --- what a content holds -------------------------------------------------------------------------


@dataclass(frozen=True)
class _Content:
    """What the finder says of a content: its keys, whether it is a text, whose lines an editor shows, and
    whether it only stands for one that git-lfs keeps."""

    keys: Sequence[leak_check.Place]
    is_text: bool
    is_pointer: bool


def _judged(content: bytes) -> _Content:
    is_text = b"\0" not in content or content.startswith(_WIDE_MARKS)
    is_pointer = content.startswith(_LFS_POINTER)
    return _Content(leak_check.places(content), is_text, is_pointer)


def _new_keys(
    held: _Content, older: Iterable[_Content] = ()
) -> Iterable[tuple[int, str]]:
    """The line and the reason of each key in `held` whose lines none of the `older` contents held. In a
    content that is no text all are new, and the line is 0, since a number leads nobody to the place."""
    if not held.is_text:
        return dict.fromkeys((0, key.reason) for key in held.keys)
    known = {key.lines for each in older for key in each.keys}
    return dict.fromkeys(
        (key.line, key.reason) for key in held.keys if key.lines not in known
    )


def _name_lines(change: _Change) -> Iterator[str]:
    """What the name of a new file, or the new name of one, is refused for."""
    if not _NEW_NAME.fullmatch(change.status):
        return
    why = refused_name(change.path)
    if why is not None:
        example = leak_check.masked_name(PurePosixPath(change.path).name)
        yield (
            f"{change.place}: {why}; keep it out of the commit, or name it {example}.example when it holds "
            "nothing secret"
        )
    for reason in leak_check.name_reasons(change.path):
        yield f"{change.place}: its name {reason}; give it another name"


# --- what git lists and holds ---------------------------------------------------------------------


def _changes(out: bytes) -> dict[str, list[_Change]]:
    """The changes that `git diff-index` or `git diff-tree --stdin` lists with `_RAW`, by commit. A line on a
    merge begins with a colon for each parent and gives the mode and the object of each before its own."""
    found: dict[str, list[_Change]] = {}
    commit = ""
    words = iter(out.split(b"\0"))
    for word in words:
        if not word:
            continue
        if not word.startswith(b":"):
            commit = word.decode("ascii").strip()
            found[commit] = []
            continue
        head = word.lstrip(b":")
        parents = len(word) - len(head)
        fields = head.decode("ascii").split(" ")
        *old, new = fields[parents + 1 : -1]
        # The commit of a submodule is no older version of the file that takes its place.
        old = [
            name
            for mode, name in zip(fields[:parents], old, strict=True)
            if mode != _GITLINK and not _NO_OBJECT.fullmatch(name)
        ]
        status = fields[-1]
        path = next(words)
        if parents == 1 and status[0] in "CR":
            path = next(words)
        found.setdefault(commit, []).append(
            _Change(
                commit,
                # For git a name is bytes, and Windows would raise on those that are no UTF-8.
                path.decode("utf-8", "surrogateescape"),
                fields[parents],
                status,
                new,
                tuple(old),
            )
        )
    return found


def _staged(top: Path) -> list[list[_Change]]:
    """What is staged, compared with each parent of the commit to be made: with `HEAD`, and while a merge is in
    progress with each commit that it brings in. It is read in the index that git gave to a hook when it gave
    one: `git commit -a` and `git commit -- <path>` make a commit from an index of their own."""
    index = os.environ.get("GIT_INDEX_FILE", "")
    if index and not (top / index).is_file():
        # git takes it for an empty one. A hook that looks at another repository hands on such a name.
        raise CouldNotMeasure(top, None, _NO_INDEX)
    try:
        base = _git(top, "rev-parse", "-q", "--verify", "HEAD^{commit}")
    except _GitFailed:
        # No commit yet: all is new, compared with a tree that holds nothing.
        base = _git(top, "hash-object", "-t", "tree", "--stdin")
    asked = ("diff-index", "--cached", "--ita-invisible-in-index", *_RAW)
    return [
        _changes(_git(top, *asked, parent, "--", index=index)).get("", [])
        for parent in (base.decode("ascii").strip(), *_merged(top))
    ]


def _merged(top: Path) -> list[str]:
    """The commits that a merge in progress brings in: git keeps a file with the id of each, or of the tag that
    named it. There is none for `git merge --squash`, whose commit has one parent, and none yet while a
    `pre-merge-commit` hook runs: there what the other branch holds still counts as new."""
    name = _git(top, "rev-parse", "--git-path", "MERGE_HEAD").removesuffix(b"\n")
    try:
        held = (top / os.fsdecode(name)).read_bytes()
    except FileNotFoundError:
        return []
    except OSError as error:
        why = f"git's file MERGE_HEAD could not be read ({type(error).__name__})"
        raise CouldNotMeasure(top, None, why) from None
    return held.decode("ascii", "replace").split()


def _own(against: Sequence[Sequence[_Change]]) -> list[_Change]:
    """The files that differ from every parent, with a letter of the status and the older version for each: what
    `git diff-tree -c` lists of a merge once it is made. A file that one of them holds as it is came from there."""
    lists = [{change.path: change for change in each} for each in against]
    return [
        replace(
            change,
            status="".join(each[path].status[0] for each in lists),
            old=tuple(name for each in lists for name in each[path].old),
        )
        for path, change in lists[0].items()
        if all(path in each for each in lists)
    ]


def _contents(top: Path, ids: Iterable[str]) -> dict[str, _Content]:
    """What the finder says of each of these objects that is not too large to read. They are read some at a
    time: all versions of a long range together need not fit in memory. Could not measure when git does
    not hold one here, as in a partial clone."""
    asked = "".join(f"{name}\n" for name in dict.fromkeys(ids)).encode("ascii")
    if not asked:
        return {}
    out = _git(top, "cat-file", "--batch-check=%(objectname) %(objectsize)", feed=asked)
    groups: list[list[str]] = [[]]
    room = _AT_ONCE
    for row in out.decode("ascii", "replace").splitlines():
        name, _, said = row.partition(" ")
        if not said.isdigit():
            why = f"git does not hold the object {name} here"
            raise CouldNotMeasure(top, None, why)
        size = int(said)
        if size > MOST_BYTES:
            continue
        if size > room and groups[-1]:
            groups.append([])
            room = _AT_ONCE
        room -= size
        groups[-1].append(name)
    return {
        name: _judged(content)
        for group in groups
        for name, content in _blobs(top, group).items()
    }


# --- the report -----------------------------------------------------------------------------------


class _Report:
    """The lines on what was found, on what could not be looked at, and on what lies beside."""

    def __init__(self) -> None:
        self.found: list[str] = []
        self.unread: list[str] = []
        self.beside: list[str] = []

    def add(self, place: str, keys: Iterable[tuple[int, str]]) -> None:
        for line, reason in keys:
            where = f":{line}" if line else " (not a text file)"
            way = leak_check.way_out(reason)
            self.found.append(f"{place}{where}: {reason}{way}")

    def files(self, top: Path, changes: Sequence[_Change]) -> int:
        """Judge the files of `changes`, and say how many hold something to read."""
        files: list[_Change] = []
        for change in changes:
            if "U" in change.status:
                self.unread.append(f"{change.place}: {_IN_CONFLICT}")
            elif change.mode == _GITLINK:
                self.beside.append(
                    f"{change.place} is another repository (a submodule): the change holds only the id of a "
                    "commit there; look at that commit in its own folder"
                )
            elif not _NO_OBJECT.fullmatch(change.new):
                files.append(change)
        # A content that the file held before, under another name or with another mode, has nothing new.
        changed = [change for change in files if change.new not in change.old]
        held = _contents(top, (change.new for change in changed))
        older = (
            name
            for change in changed
            if change.new in held and held[change.new].keys
            for name in change.old
        )
        held |= _contents(top, [name for name in older if name not in held])
        for change in files:
            self.found += _name_lines(change)
            if change.new in change.old:
                continue
            if change.new not in held:
                self.unread.append(f"{change.place}: {_TOO_LARGE}")
                continue
            content = held[change.new]
            if content.is_pointer:
                self.unread.append(f"{change.place}: {_KEPT_BY_LFS}")
            before = [held[name] for name in change.old if name in held]
            self.add(change.place, _new_keys(content, before))
        return len(files)

    def look(self, read: str, way: str) -> Look:
        lines = _cut(self.found)
        lines += _cut([f"not looked at: {line}" for line in self.unread])
        lines += _cut(self.beside)
        if self.found:
            lines.append(f"{len(self.found)} found in {read}. {way}")
        elif self.unread:
            lines.append(f"no verdict: {len(self.unread)} of {read} not looked at")
        else:
            lines.append(f"nothing found in {read}")
        code = 1 if self.found else 2 if self.unread else 0
        return _look((*lines, _LOOKED_FOR), code)


def _cut(lines: Sequence[str]) -> list[str]:
    """The first `_MOST_LINES` of `lines`, and how many more there are."""
    more = len(lines) - _MOST_LINES
    return [*lines[:_MOST_LINES], *([f"and {more} more"] if more > 0 else [])]


def _look(lines: Iterable[str], code: int) -> Look:
    return Look(tuple(leak_check.masked(line) for line in lines), code)


def look(top: Path, commits: str | None = None) -> Look:
    """What is staged in the repository whose top folder is `top`, or each commit of the range `commits`,
    looked through for keys. Writes nothing, and git fetches nothing."""
    try:
        return _look_at_the_index(top) if commits is None else _look_at(top, commits)
    except _GitFailed as error:
        return _look((f"no verdict: {error.line}",), 2)
    except CouldNotMeasure as error:
        return _look((f"no verdict: {error.what}",), 2)


def _look_at_the_index(top: Path) -> Look:
    against = _staged(top)
    merging = len(against) > 1
    if not against[0] and not merging:
        why = f"nothing is staged in {top.name}: stage the files of the commit by name, then look again"
        return _look((f"no verdict: {why}",), 2)
    changes = _own(against)
    report = _Report()
    read = f"{_count(report.files(top, changes), 'staged file')} of {top.name}"
    beside: list[str] = []
    gone = sum("D" in change.status for change in changes)
    if gone:
        beside.append(f"{gone} more deleted")
    if merging:
        came = len(against[0]) - len(changes)
        beside.append(f"a merge is in progress: {came} more came with a merged commit")
    return report.look(
        f"{read} ({'; '.join(beside)})" if beside else read, _BEFORE_THE_COMMIT
    )


def _look_at(top: Path, commits: str) -> Look:
    if not _RANGE.fullmatch(commits):
        why = (
            f"'{commits}' is no range: write <from>..<to>, or <commit>^! for one commit"
        )
        return _look((f"no verdict: {why}",), 2)
    try:
        ids = _git(top, "rev-list", "--reverse", commits, "--").decode("ascii").split()
    except _GitFailed as error:
        way = _FIRST_COMMIT if "^.." in commits else ""
        return _look((f"no verdict: {error.line}{way}",), 2)
    if not ids:
        return _look((f"no verdict: no commit in {commits}",), 2)
    listed = ("diff-tree", "--stdin", "--root", "-r", "-c", "--always", *_RAW)
    changes = _changes(_git(top, *listed, feed="".join(f"{i}\n" for i in ids).encode()))
    report = _Report()
    read = report.files(top, [change for i in ids for change in changes[i]])
    for name, held in _blobs(top, ids).items():
        message = held.partition(b"\n\n")[2]
        report.add(f"{_short(name)}its message", _new_keys(_judged(message)))
        tag = _headers(held).get(_TAG_HEADER, b"")
        report.add(f"{_short(name)}its header {_TAG_HEADER}", _new_keys(_judged(tag)))
    said = f"{_count(len(ids), 'commit')} of {top.name} ({_count(read, 'version')} of files, and each message)"
    return report.look(said, _BEFORE_THE_PUSH)
