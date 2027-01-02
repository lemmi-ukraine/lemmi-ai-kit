"""The keys that a commit would keep: in what is staged, in each commit of a range, or in every commit
that a branch or a tag holds.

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

**What nobody sees.** In a file that agents follow, such as `AGENTS.md` or a skill, a new line with characters
that nothing shows gets a `note:`: they can hold an order that a person who reads the change does not see and
an agent does. The ordinary ones pass, such as the selector of an emoji and the joiner in a Persian word
(`_is_ordinary`). A note stops nothing and changes no exit code.

**What it could not look at** is named and is never part of a clean word: exit 2, or 1 beside a finding.
No line shows a value: `leak_check.masked` goes over each of them, git's own error and what somebody
typed for a range included.
"""

from __future__ import annotations

import codecs
import os
import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from lemmi_ai_kit import leak_check
from lemmi_ai_kit.git_objects import (
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.secret_forms import FORMS, Lines, refused_name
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
# How many commits of a whole history are read in one step: what somebody waits for a word, and what is lost
# when git does not answer. A call of git may take 30 seconds.
_STEP = 200

# What `--help` says beside the finder's own words.
PASSED_OVER = (
    "This command passes over an absolute home path.",
    "It does not read the author of a commit, a tag (but the text of a signed one that a commit merged), or a "
    "content that git-lfs keeps outside the commit.",
    "It sees no hidden character in a product's own prompt: only the files count that agents look for by name.",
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
_IN_THE_HISTORY = (
    "The owner of a real key replaces it now: whoever could read the repository may have it. After that a commit "
    "that was pushed can stay as it is."
)
_SHALLOW = "the commits before the oldest one here, because this clone is shallow (git fetch --unshallow brings them)"
# What `git clone` writes there without `--depth` and `--single-branch`, and for a mirror.
_EVERY_BRANCH = frozenset(("refs/heads/*", "refs/*"))
# The name of a remote that a line can put into a command, where a shell reads nothing in it.
_PLAIN_NAME = re.compile(r"(?!-)[\w.-]+")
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
# Every commit that a push, or a repository that is opened to everybody, can show: not the stash, nor a ref that stays
# here. A clone has the branches of others as `origin/<name>` alone.
_HISTORY = ("--branches", "--tags", "--remotes")

# The files that agents read as instructions, by their name, and the characters that nothing shows. The first is the
# pattern of `AGENT_TEXT` in the script `review_weight.py` of the skill `post-task-review`, the second the table
# `DEFAULT_IGNORABLE` in the script `scan_hidden_text.py` of the Prior Art pack, out of Unicode's own data. Each script runs
# alone, and Core depends on no other pack: so these are copies, and tests/test_leak_check_hidden_text.py compares them.
_FOLLOWED = re.compile(
    r"(^|/)(AGENTS|CLAUDE)(\.[^/]+)?\.md$|(^|/)SKILL\.md$|(^|/)skills/.*\.md$"
    r"|(^|/)\.claude/.*\.md$"
    r"|(^|/)\.ai/(review-rules\.md$|templates/)"
    r"|(^|/)((REVIEW|GEMINI)\.md|\.coderabbit\.yaml|\.cursorrules|\.cursor/BUGBOT\.md)$"
    r"|(^|/)\.cursor/rules/"
)
_IGNORABLE = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180D),
    (0x180E, 0x180E),
    (0x180F, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x2064),
    (0x2065, 0x2065),
    (0x2066, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0000),
    (0xE0001, 0xE0001),
    (0xE0002, 0xE001F),
    (0xE0020, 0xE007F),
    (0xE0080, 0xE00FF),
    (0xE0100, 0xE01EF),
    (0xE01F0, 0xE0FFF),
)
_UNSEEN_RE = re.compile(
    "[" + "".join(f"{chr(low)}-{chr(high)}" for low, high in _IGNORABLE) + "]"
)
# The ordinary ones (`_is_ordinary`), tried on 28,000 lines of 35 languages out of Unicode's locale data, of which 978
# hold such a character. A selector says how the sign before it is drawn: a symbol, a digit, or one of these, which
# are no symbols for Unicode (`\u2139` is a letter).
_SELECTORS = frozenset("\ufe0e\ufe0f")
_SELECTED = frozenset("0123456789#*\u203c\u2049\u2139\u3030\u303d")
_JOINER, _SPACE, _SOFT_HYPHEN = "\u200d", "\u200b", "\xad"
_JOINERS = frozenset(("\u200c", _JOINER))
# The scripts that need a joiner in a word, and those that part no words by a blank, each by the first word of the
# name that Unicode gives to its letters and signs.
_JOINED = frozenset(
    (
        *(
            "ARABIC",
            "SYRIAC",
            "MONGOLIAN",
            "DEVANAGARI",
            "BENGALI",
            "GURMUKHI",
            "GUJARATI",
            "ORIYA",
            "TAMIL",
        ),
        *("TELUGU", "KANNADA", "MALAYALAM", "SINHALA", "KHMER", "MYANMAR"),
    )
)
_UNSPACED = frozenset(("THAI", "LAO", "KHMER", "MYANMAR"))
# Where the line also holds letters that run from right to left, these put a number or a Latin word in its place.
_MARKS = frozenset("\u200e\u200f\u061c")
_MONGOLIAN_SIGNS = frozenset("\u180b\u180c\u180d\u180e\u180f")
# The flags of England, Scotland and Wales: a black flag and the land's name in tags.
_FLAG_RE = re.compile(
    "\U0001f3f4\U000e0067\U000e0062(?:\U000e0065\U000e006e\U000e0067"
    "|\U000e0073\U000e0063\U000e0074|\U000e0077\U000e006c\U000e0073)\U000e007f"
)
_TAGS = range(0xE0000, 0xE0080)
_MOST_KINDS = 3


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


class _Unseen(NamedTuple):
    """The characters of one line that nothing shows and no honest text holds there. `lines` is for the
    comparison with an older version, as that of `leak_check.Place`."""

    line: int
    signs: str
    lines: int


@dataclass(frozen=True)
class _Content:
    """What the finder says of a content: its keys, the addresses that it let pass, the characters that nobody
    sees, whether it is a text, whose lines an editor shows, and whether it only stands for one that git-lfs
    keeps."""

    keys: Sequence[leak_check.Place]
    passed: Sequence[leak_check.Place]
    unseen: Sequence[_Unseen]
    is_text: bool
    is_pointer: bool

    @property
    def says_something(self) -> bool:
        return bool(self.keys or self.passed or self.unseen)


def _judged(content: bytes, followed: bool = False) -> _Content:
    """`followed`: agents follow the file that holds it, so the characters that nobody sees count."""
    is_text = b"\0" not in content or content.startswith(_WIDE_MARKS)
    keys, passed = leak_check.look_through(content)
    unseen = _unseen(content) if followed and is_text else []
    is_pointer = content.startswith(_LFS_POINTER)
    return _Content(keys, passed, unseen, is_text, is_pointer)


def _new_keys(
    held: _Content, older: Iterable[_Content] = ()
) -> dict[tuple[int, str], int]:
    """The line and the reason of each key in `held` whose lines none of the `older` contents held, with the
    number of these lines (`leak_check.Place.lines`). In a content that is no text all are new, and the line is
    0, since a number leads nobody to the place."""
    if not held.is_text:
        return {(0, key.reason): key.lines for key in held.keys}
    known = {key.lines for each in older for key in each.keys}
    return {
        (key.line, key.reason): key.lines for key in held.keys if key.lines not in known
    }


# --- characters that nobody sees ------------------------------------------------------------------


def _unseen(content: bytes) -> list[_Unseen]:
    """Each line of `content` that holds characters which nothing shows, but for the ordinary ones."""
    found: dict[tuple[int, str], _Unseen] = {}
    for first, text in leak_check._texts(content):  # pyright: ignore[reportPrivateUsage]
        # As many black flags in the place of a flag: no later character moves.
        text = _FLAG_RE.sub(lambda flag: flag[0][0] * len(flag[0]), text)
        lines = Lines(text)
        at = 0
        while (hit := _UNSEEN_RE.search(text, at)) is not None:
            start = text.rfind("\n", 0, hit.start()) + 1
            end = text.find("\n", hit.start())
            at = len(text) if end < 0 else end
            number = first - 1 + lines.number(hit.start())
            line = text[start:at]
            if number == 1:  # the mark of an encoding
                line = line.removeprefix("\ufeff")
            signs = _out_of_place(line)
            if signs:
                same = lines.same(hit.start(), hit.start())
                # Read as UTF-16 too, a text in UTF-32 shows each of them twice.
                found.setdefault((number, signs), _Unseen(number, signs, same))
    return [*found.values()]


def _out_of_place(line: str) -> str:
    places = [hit.start() for hit in _UNSEEN_RE.finditer(line)]
    to_the_left = any(
        char.isalpha() and unicodedata.bidirectional(char) in ("R", "AL")
        for char in line
    )
    return "".join(line[at] for at in places if not _is_ordinary(line, at, to_the_left))


def _is_ordinary(line: str, at: int, to_the_left: bool) -> bool:
    """Whether honest text holds the character at the place `at` of `line`, which nothing shows. Right behind
    another such character none is ordinary, but a joiner behind the selector of an emoji: a run of
    them can carry a text, and a single one cannot."""
    sign, before, behind = line[at], line[at - 1 : at], line[at + 1 : at + 2]
    if before and _UNSEEN_RE.match(before):
        return sign == _JOINER and before in _SELECTORS and _is_symbol(behind)
    beside = {_script(before), _script(behind)}
    return (
        sign == _SOFT_HYPHEN
        or (sign in _SELECTORS and (_is_symbol(before) or before in _SELECTED))
        or (sign == _JOINER and _is_symbol(before) and _is_symbol(behind))
        or (sign in _JOINERS and not beside.isdisjoint(_JOINED))
        or (sign == _SPACE and not beside.isdisjoint(_UNSPACED))
        or (sign in _MARKS and to_the_left)
        or (sign in _MONGOLIAN_SIGNS and _script(before) == "MONGOLIAN")
    )


def _script(char: str) -> str:
    return unicodedata.name(char, "").partition(" ")[0] if char else ""


def _is_symbol(char: str) -> bool:
    """An emoji, or what a selector can make one. A Python knows no emoji that is younger than itself."""
    return bool(char) and (
        unicodedata.category(char).startswith("S")
        or char in _SELECTED
        or 0x1F000 <= ord(char) < 0x1FB00
    )


def _kind(sign: str) -> str:
    """How a note names `sign`. A tag stands for a letter, so its number would spell out what it hides."""
    if ord(sign) in _TAGS:
        return "tag characters, which can spell out a text"
    return f"U+{ord(sign):04X} {unicodedata.name(sign, 'without a name')}"


def _unseen_said(signs: str) -> str:
    """What a note says of the characters `signs` of one line."""
    kinds = [*dict.fromkeys(map(_kind, signs))]
    more = len(kinds) - _MOST_KINDS
    named = ", ".join(kinds[:_MOST_KINDS])
    if more > 0:
        named += f", and {_count(more, 'more kind')}"
    them = "it" if len(signs) == 1 else "them"
    return (
        f"{_count(len(signs), 'character')} that nobody sees ({named}), and an agent reads {them}; "
        f"if nobody meant {them}, type the line anew"
    )


class _Found(NamedTuple):
    """One finding: its commit, empty for what is staged, the file or the text that holds it, the line as it
    is printed, what it is refused for, the way out, and a number that is the same for the same lines, or for
    the same name."""

    commit: str
    file: str
    line: str
    why: str
    way: str
    lines: int


def _name_findings(change: _Change) -> Iterator[_Found]:
    """What the name of a new file, or the new name of one, is refused for."""
    if not _NEW_NAME.fullmatch(change.status):
        return
    shown = leak_check.masked_name(change.path)
    why = refused_name(change.path)
    if why is not None:
        example = leak_check.masked_name(PurePosixPath(change.path).name)
        way = f"; keep it out of the commit, or name it {example}.example when it holds nothing secret"
        yield _Found(change.commit, shown, "", why, way, hash(change.path))
    for reason in leak_check.name_reasons(change.path):
        way = "; give it another name"
        yield _Found(
            change.commit, shown, "", f"its name {reason}", way, hash(change.path)
        )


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


def _contents(
    top: Path, ids: Iterable[str], followed: frozenset[str]
) -> dict[str, _Content]:
    """What the finder says of each of these objects that is not too large to read, those in `followed` as
    text that agents follow. They are read some at a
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
        name: _judged(content, name in followed)
        for group in groups
        for name, content in _blobs(top, group).items()
    }


# --- the report -----------------------------------------------------------------------------------


class _Report:
    """The lines on what was found, on what could not be looked at, on what lies beside and on what nobody
    sees, and the places of the addresses that passed."""

    def __init__(self) -> None:
        self.found: list[_Found] = []
        self.unread: list[str] = []
        self.beside: list[str] = []
        self.notes: list[str] = []
        self.passed: list[str] = []

    def judge(
        self, commit: str, file: str, held: _Content, older: Sequence[_Content] = ()
    ) -> None:
        """What is new in `held`, the content of `file` in `commit`, beside its `older` versions."""
        place = f"{_short(commit)}{file}"
        for (line, reason), lines in _new_keys(held, older).items():
            where = f":{line}" if line else " (not a text file)"
            way = leak_check.way_out(reason)
            self.found.append(_Found(commit, file, where, reason, way, lines))
        known = {each.lines for one in older for each in one.passed}
        new = [each for each in held.passed if each.lines not in known]
        self.passed += [f"{place}:{each.line}" for each in new]
        seen = {each.lines for one in older for each in one.unseen}
        for each in held.unseen:
            if each.lines not in seen:
                self.notes.append(
                    f"note: {place}:{each.line}: {_unseen_said(each.signs)}"
                )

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
        followed = frozenset(
            name
            for change in changed
            if _FOLLOWED.search(change.path)
            for name in (change.new, *change.old)
        )
        held = _contents(top, (change.new for change in changed), followed)
        older = (
            name
            for change in changed
            if change.new in held and held[change.new].says_something
            for name in change.old
        )
        held |= _contents(top, [n for n in older if n not in held], followed)
        for change in files:
            self.found += _name_findings(change)
            if change.new in change.old:
                continue
            if change.new not in held:
                self.unread.append(f"{change.place}: {_TOO_LARGE}")
                continue
            content = held[change.new]
            if content.is_pointer:
                self.unread.append(f"{change.place}: {_KEPT_BY_LFS}")
            before = [held[name] for name in change.old if name in held]
            file = leak_check.masked_name(change.path)
            self.judge(change.commit, file, content, before)
        return len(files)

    def look(self, read: str, way: str) -> Look:
        found = [
            f"{_short(each.commit)}{each.file}{each.line}: {each.why}{each.way}"
            for each in self.found
        ]
        return self._ended(_cut(found), read, way, f"{len(self.unread)} of {read}")

    def look_back(self, read: str, way: str) -> Look:
        """`look` for a whole history: a line for each file and key, with the oldest commit, because a test
        with made-up keys shows them in many commits. Another key in the same file, or in the message of another
        commit, has a line of its own: each of them has to be replaced. None is cut: nobody asks for minutes
        again to see it."""
        held: dict[tuple[str, str, int], list[_Found]] = {}
        for each in self.found:
            held.setdefault((each.file, each.why, each.lines), []).append(each)
        found: list[str] = []
        for (file, why, _), (first, *more) in held.items():
            last = f"the last in {more[-1].commit[:10]}" if more else ""
            others = f", and {len(more)} more, {last}" if more else ""
            found.append(f"{_short(first.commit)}{file}{first.line}: {why}{others}")
        return self._ended(found, read, way, f"a part of {read}")

    def _ended(self, found: list[str], read: str, way: str, missing: str) -> Look:
        """The lines on what was found, then everything else, and the verdict. `missing`: what was not looked
        at, for a run that found nothing."""
        lines = [*found]
        lines += _cut([f"not looked at: {line}" for line in self.unread])
        lines += _cut(self.beside)
        lines += _cut(self.notes)
        passed = ""
        if self.passed:
            many = len(self.passed)
            passed = (
                f"; {many} address{'' if many == 1 else 'es'} passed with a placeholder in the place of the "
                f"password, the first at {self.passed[0]}"
            )
        if self.found:
            lines.append(f"{len(self.found)} found in {read}{passed}. {way}")
        elif self.unread:
            lines.append(f"no verdict: {missing} not looked at{passed}")
        else:
            lines.append(f"nothing found in {read}{passed}")
        code = 1 if self.found else 2 if self.unread else 0
        return _look((*lines, _LOOKED_FOR), code)


def _cut(lines: Sequence[str]) -> list[str]:
    """The first `_MOST_LINES` of `lines`, and how many more there are."""
    more = len(lines) - _MOST_LINES
    return [*lines[:_MOST_LINES], *([f"and {more} more"] if more > 0 else [])]


def _look(lines: Iterable[str], code: int) -> Look:
    return Look(tuple(leak_check.masked(line) for line in lines), code)


def look(
    top: Path,
    commits: str | None = None,
    history: bool = False,
    say: Callable[[str], None] = lambda _: None,
) -> Look:
    """What is staged in the repository whose top folder is `top`, or each commit of the range `commits`, or
    with `history` each commit that a branch or a tag holds, looked through for keys. Writes nothing, and git
    fetches nothing. `say` is given a line after each step of a look through the history."""
    try:
        if history:
            return _look_at_the_history(top, say)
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
    report = _Report()
    read = _read_commits(top, ids, report)
    return report.look(_commits_said(top, ids, read), _BEFORE_THE_PUSH)


def _read_commits(top: Path, ids: Sequence[str], report: _Report) -> int:
    """Judge the files that each of these commits changes, and its message. Gives the number of the files."""
    listed = ("diff-tree", "--stdin", "--root", "-r", "-c", "--always", *_RAW)
    changes = _changes(_git(top, *listed, feed="".join(f"{i}\n" for i in ids).encode()))
    read = report.files(top, [change for i in ids for change in changes[i]])
    for name, held in _blobs(top, ids).items():
        message = held.partition(b"\n\n")[2]
        report.judge(name, "its message", _judged(message))
        tag = _headers(held).get(_TAG_HEADER, b"")
        report.judge(name, f"its header {_TAG_HEADER}", _judged(tag))
    return read


def _commits_said(top: Path, ids: Sequence[str], read: int) -> str:
    return f"{_count(len(ids), 'commit')} of {top.name} ({_count(read, 'version')} of files, and each message)"


def _not_fetched(top: Path) -> list[str]:
    """A line for each remote of which this clone fetches some branches only, as `git clone --depth` and
    `--single-branch` leave it: no `git fetch` brings the others, `--all` and `--unshallow` neither."""
    try:
        out = _git(top, "config", "-z", "--get-regexp", r"^remote\..*\.fetch$")
    except _GitFailed:
        return []  # there is no such line
    asked: dict[str, set[str]] = {}
    for row in out.decode("utf-8", "replace").split("\0")[:-1]:
        key, _, spec = row.partition("\n")
        name = key.removeprefix("remote.").removesuffix(".fetch")
        asked.setdefault(name, set()).add(spec.lstrip("+").partition(":")[0])
    some = [name for name, got in asked.items() if got.isdisjoint(_EVERY_BRANCH)]
    shown = (name if _PLAIN_NAME.fullmatch(name) else "<its name>" for name in some)
    return [
        f"the branches of the remote {name} that this clone does not fetch (git remote set-branches {name} "
        f'"*", then git fetch {name}, brings them)'
        for name in shown
    ]


def _look_at_the_history(top: Path, say: Callable[[str], None]) -> Look:
    """Step by step, since thousands of commits take minutes: one that git does not answer is named, and the
    others count all the same."""
    places = _HISTORY
    try:
        _git(top, "rev-parse", "-q", "--verify", "HEAD^{commit}")
        places += ("HEAD",)  # it can stand on a commit that no branch holds
    except _GitFailed:
        pass
    ids = _git(top, "rev-list", "--reverse", *places, "--").decode("ascii").split()
    if not ids:
        return _look((f"no verdict: no commit in {top.name}",), 2)
    report = _Report()
    if _git(top, "rev-parse", "--is-shallow-repository").strip() == b"true":
        report.unread.append(_SHALLOW)
    report.unread += _not_fetched(top)
    read = 0
    for start in range(0, len(ids), _STEP):
        step = ids[start : start + _STEP]
        try:
            read += _read_commits(top, step, report)
        except (_GitFailed, CouldNotMeasure) as error:
            why = error.line if isinstance(error, _GitFailed) else error.what
            report.unread.append(
                f"{_count(len(step), 'commit')} from {step[0][:10]} to {step[-1][:10]}: {why}"
            )
        done = f"{start + len(step)} of {len(ids)} commits read"
        say(f"{done}, {len(report.found)} found so far")
    return report.look_back(_commits_said(top, ids, read), _IN_THE_HISTORY)
