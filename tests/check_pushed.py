"""A check-only pre-push hook: it judges what a push is about to publish and changes nothing.

`.githooks/pre-push` runs this as `python -B tests/check_pushed.py <remote> <address>` from the
clone being pushed from, with git's ref lines on standard input (`<local ref> <local sha>
<remote ref> <remote sha>`, one per ref). It lives in `tests/`, beside its test file, because
basedpyright skips dot-folders. It needs the dev environment for the hygiene test modules and
the kit's package it imports.

**What it reads.** For each ref line, the commits the push adds to that remote: all that the
local sha reaches, less what the remote holds by its own word (`published_commits`). Each
commit is read on its own, never as one diff of the range's two ends, because a text that a
later commit removes stays readable in the earlier one: the lines it adds (for a merge, those
no parent has), with adjacent ones joined, and its whole message.

**What it judges.** Every class with a table in the hygiene tests uses that table, scope and
allowlist included, imported and never copied:

* in files and messages: names and session ids from the clone's deny list, and credential
  shapes (`LEAK_PATTERNS` of `extract_sessions`), in the text as it stands and as Markdown
  shows it (`further_readings` of `lemmi_ai_kit.secret_forms`: a `_` can be written `\\_`);
* in files: home and drive paths (the three path shapes of `_FORBIDDEN`, in the files that
  `test_publication_hygiene` and `test_assets` scan), and, inside the plugin payload, session
  ids and the other shapes of `_INTERNAL_IDS` (`test_content_safety`). Elsewhere a session id
  is reported and not refused, because tests carry synthetic ones;
* in messages: session ids, source-project references (`_CONFIDENTIALITY` of
  `test_commit_message_hygiene`) and attribution, which has no table, so `_ATTRIBUTION` is
  the one pattern defined here.

**What it does not read.** Path, branch and tag names, annotated-tag messages, author names and
e-mail addresses, files git calls binary (it prints their paths), and the letters outside ASCII
of a file that is not UTF-8. A credential with a sign written as `%5F`, `&#95;`, `\\x5f` or
`\\u005f`, or with a `-` or a `.` that Markdown wrote `\\-` or `\\.`, can pass. Home paths in
messages are left out, as the message test leaves them out. So are paths and `_INTERNAL_IDS` in a
file kind their tests do not scan (`.sh`, `.html`, no suffix), and the other shapes of
`_FORBIDDEN`, which those tests check in CI.

**What a printed line can still show.** A path is printed with its credentials masked
(`leak_check.masked_name`), but a quoted `private_key` field, a key glued to other letters, or a
Google key with a `-` or a `_` right behind it, as in `<key>-prod.json` or `<key>_old.json`, in the
name of a file can stay readable. A branch name is printed as it is, with any key in it.

**What is slow.** A text that repeats the beginning of one key thousands of times, its `_` escaped
or not: 400 KB of it can take a minute, and twice the length takes four times that.

**The deny list** is `info/push-deny-list` in the clone's git folder, never in the tree: one
UTF-8 entry per line, `#` starting a comment line. An absent list refuses; an empty one states
that there are no names. `Stream.holds_at` says when a name is found, `decoded` in which
written forms, and `listed_id_hits` how a listed session id is.

**Exit status.** 0 when nothing is refused; 1 when a class not in `REPORT_ONLY` found something;
2 when the check could not run, because a check that cannot see its subject is not a pass. git
refuses the push on both.
"""

import importlib
import importlib.util
import os
import re
import shlex
import signal
import subprocess
import sys
import traceback
import unicodedata
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from html import unescape
from itertools import groupby
from pathlib import Path
from types import ModuleType
from typing import cast
from urllib.parse import unquote

BANNER = (
    "pre-push hygiene gate (tests/check_pushed.py): it reads the added lines and the "
    "messages of the commits about to be pushed, and changes nothing"
)
OPT_OUT = "git config --unset core.hooksPath"
BYPASS = "git push --no-verify"
CLEAN = "clean: nothing forbidden in the pushed range"

CLASS_NAME = "consumer name from the deny list"
CLASS_LISTED_ID = "listed session id"
CLASS_PATH = "home or drive path"
CLASS_CREDENTIAL = "credential shape"
CLASS_SESSION_ID = "session id"
CLASS_INTERNAL = "internal reference"
CLASS_SOURCE_PROJECT = "source-project reference"
CLASS_ATTRIBUTION = "attribution trailer"

# Classes that report and never refuse, until a later reading of clean pushes clears them.
# A class lands here when it refuses a clean commit of a trial run; every run prints this set.
REPORT_ONLY: frozenset[str] = frozenset()

# The one pattern with no table in the hygiene tests: a line of a message that is a credit
# trailer, or that names an AI tool right after "generated with" or "generated by".
_ATTRIBUTION = re.compile(
    r"(?im)^[ \t]*(?:(?:co-authored-by|claude-session|made-with|assisted-by)[ \t]*:"
    r"|[^\w\s]*[ \t]*generated[ -](?:with|by)[^\w\n]+(?:(?:an?|the)[^\w\n]+)?"
    r"(?:(?:github|google|microsoft)[ \t]+)?"
    r"(?:claude|anthropic|codex|openai|chatgpt|gpt|copilot|cursor|gemini|grok|aider|devin"
    r"|windsurf)\b)"
)

# Keys into `_FORBIDDEN` for the home and drive paths, and into `_INTERNAL_IDS` for the id that
# names a recorded session: a table without its key cannot be read, and is no empty scan.
_PATH_REASONS = {
    "absolute macOS home path",
    "absolute Linux home path",
    "Windows drive-letter path",
}
_SESSION_ID_REASON = "a host session id"
_EXTRACTOR = "plugins/core/skills/session-retrospective/scripts/extract_sessions.py"
_HEX = frozenset("0123456789abcdefABCDEF")
# Starting values, uncalibrated: the letters and digits an entry needs to be searched for
# inside a longer word, and those a word needs to be read as a fragment of a session id.
_LONG_NAME = 6
_ID_FRAGMENT = 4
# No replacement object stands in for a commit, and no setting hides a first commit or quotes
# a path.
_SETTINGS = ("-c", "log.showRoot=true", "-c", "core.quotePath=false")
_GIT_OPTIONS = ("--no-replace-objects", *_SETTINGS)
_UNREAD_NAMED = 10  # how many paths of files not read are printed
_ASK_SECONDS = 30  # for the remote to say what it holds: a starting value, uncalibrated
_ADDRESS = "<the address pushed to>"  # printed for it, because it can hold a password
_OUTSIDE = "run this from inside a git work tree, as git runs a hook"
_UNFETCHED = (  # all git calls but `ls-remote` have GIT_NO_LAZY_FETCH set (`Git.run`)
    "in a partial clone the gate fetches no object it lacks: `git log -p` of the commits "
    "of each range above, run once outside it, does; then push again"
)
_ESCAPE_DIGITS = {"x": 2, "u": 4, "U": 8}  # how many follow the letter of an escape
_BLANK_ESCAPES = "abfnrtv"  # a line break, a tab and the other control characters
_CLOSING_MARKS = '`*_)]"'  # between a word and the apostrophe of its possessive
_LINE_MARKS = " \t#>*/"  # before the text in a line of a comment or a quotation

Patterns = Sequence[re.Pattern[str]]
# A text in, and each further reading of it with the pattern of what that one leaves out.
Readings = Callable[[str], Iterable[tuple[str, re.Pattern[str]]]]
Rules = Sequence[tuple[re.Pattern[str], str]]  # a pattern and why it is refused
Allowlist = Mapping[str, tuple[str, ...]]  # the reasons a file or a subject is let off
Hit = tuple[int, str]  # a line number and a class
Run = tuple[int, str]  # adjacent lines as one text, and the number of the first
Finding = tuple[str, str]  # a class, and where it was found


class CannotRun(Exception):
    """Something this hook depends on could not run, so the check could not finish."""


@dataclass(frozen=True)
class RefLine:
    """One of git's; a sha of zeros, which stands for no object, is kept as no text."""

    local_ref: str
    local_sha: str
    remote_ref: str
    remote_sha: str


@dataclass
class AddedFile:
    """The lines a commit adds to one file, each with its number in the new file."""

    path: str
    lines: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])

    def runs(self) -> list[Run]:
        adjacent = groupby(enumerate(self.lines), lambda at: at[1][0] - at[0])
        runs = [[line for _, line in group] for _, group in adjacent]
        return [(run[0][0], "\n".join(text for _, text in run)) for run in runs]


@dataclass
class CommitAdds:
    sha: str
    files: list[AddedFile] = field(default_factory=list[AddedFile])
    unread: list[str] = field(default_factory=list[str])  # the files git calls binary


@dataclass(frozen=True)
class Stream:
    """The letters and digits of a text as one string, in NFC and case folded, so that the
    split, joined, hyphenated and camel-case forms of a name are one form, and where its
    words are: a word ends at a separator, and as in `aB`, `a1` and `1a`."""

    text: str
    lines: list[int]  # the line each character is on
    gaps: dict[int, str]  # where a separator stood: it, less its blanks, `-` and `_`
    starts: set[int]  # where a word starts, but for the `s` of a possessive
    ends: set[int]

    def holds_at(self, start: int, name: "Stream") -> bool:
        """Whether `name`, found at `start`, counts.

        A long entry counts anywhere inside a word. Over a gap it does not have itself, its
        letters can be those of two words (`sentry` in `reports entry`), so there it counts
        only from the start of a word to the end of one. A short entry is part of too many
        words: it always counts only so, over no gap but its own and with the same separator
        there. `ata` is in `myAtaClient` and `ata01`, not in `data` or `at a`, and `x&y` is in
        `X & Y`, not in `%X:%Y`."""
        size = len(name.text)
        whole = start in self.starts and start + size in self.ends
        inside = {
            place: self.gaps[start + place]
            for place in range(1, size)
            if start + place in self.gaps
        }
        if size >= _LONG_NAME:
            return whole or inside.keys() <= name.gaps.keys()
        return whole and inside.items() <= name.gaps.items()


@dataclass(frozen=True)
class DenyList:
    path: Path
    names: tuple[Stream, ...]
    session_ids: tuple[str, ...]  # the 32 digits of each entry that is a UUID


@dataclass
class Reading:
    messages: int = 0
    added_lines: int = 0
    unread: list[str] = field(default_factory=list[str])
    findings: list[Finding] = field(default_factory=list[Finding])
    reported: list[Finding] = field(default_factory=list[Finding])


def say(message: str) -> None:
    """Write one line as UTF-8 whatever code page the console uses, so that a character
    it cannot show is replaced and never fails the hook."""
    sys.stdout.buffer.write(f"{message}\n".encode("utf-8", errors="replace"))
    sys.stdout.buffer.flush()


def load_module(name: str, script: Path | None = None) -> ModuleType:
    """Import a module the checker's tables come from, by its file when `script` gives one.
    Whatever an import raises, an exit or a test skip included, the answer is the module's
    name and the reason, not a traceback."""
    try:
        if script is None:
            return importlib.import_module(name)
        spec = importlib.util.spec_from_file_location(name, script)
        if spec is None or spec.loader is None:
            raise ImportError("no loader for the file")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except KeyboardInterrupt:
        raise
    except BaseException as error:
        raise CannotRun(
            f"the module `{name}` could not be imported ({type(error).__name__}: {error}); "
            "run `uv sync --dev` in the kit checkout"
        ) from error


def table(module: ModuleType, name: str) -> object:
    try:
        return getattr(module, name)
    except AttributeError as error:
        raise CannotRun(
            f"`{module.__name__}.{name}` is gone: this checker changes with its tables"
        ) from error


class Tables:
    """The imported tables, with the scope and the allowlist each test keeps for its own."""

    def __init__(self) -> None:
        sys.dont_write_bytecode = True
        tests = load_module("test_publication_hygiene")
        self.publication_rules = cast("Rules", table(tests, "_FORBIDDEN"))
        self.publication_allowlist = cast("Allowlist", table(tests, "_ALLOWLIST"))
        self.publication_reads = cast("Callable[[str], bool]", table(tests, "_is_read"))
        self.covered = cast("tuple[str, ...]", table(tests, "_ALREADY_COVERED"))
        tests = load_module("test_assets")
        self.asset_rules = cast("Rules", table(tests, "_FORBIDDEN"))
        self.asset_allowlist = cast("Allowlist", table(tests, "_ALLOWLIST"))
        self.asset_suffixes = cast("frozenset[str]", table(tests, "_SCANNED_SUFFIXES"))
        tests = load_module("test_content_safety")
        ids = cast("Rules", table(tests, "_INTERNAL_IDS"))
        self.session_ids = [p for p, why in ids if why == _SESSION_ID_REASON]
        self.internal_references = [p for p, why in ids if why != _SESSION_ID_REASON]
        self.payload = cast("tuple[str, ...]", table(tests, "_PAYLOAD"))
        self.id_suffixes = cast("tuple[str, ...]", table(tests, "_ID_SUFFIXES"))
        tests = load_module("test_commit_message_hygiene")
        self.confidentiality = cast("frozenset[str]", table(tests, "_CONFIDENTIALITY"))
        self.allowed_subjects = cast("Allowlist", table(tests, "_ALLOWED_SUBJECTS"))
        script = Path(__file__).resolve().parents[1] / _EXTRACTOR
        tests = load_module("extract_sessions_pushed", script)
        self.leak_patterns = cast("Patterns", table(tests, "LEAK_PATTERNS"))
        examples = table(tests, "DOC_EXAMPLE_ALLOWLIST")
        self.doc_examples = cast("frozenset[str]", examples)
        forms = load_module("lemmi_ai_kit.secret_forms")
        self.further_readings = cast("Readings", table(forms, "further_readings"))
        check = load_module("lemmi_ai_kit.leak_check")
        self.masked_name = cast("Callable[[str], str]", table(check, "masked_name"))
        gone = {_SESSION_ID_REASON} - {why for _, why in ids}
        for rules in (self.publication_rules, self.asset_rules):
            gone |= _PATH_REASONS - {why for _, why in rules}
        if gone:
            raise CannotRun(f"a table lacks a rule this checker uses: {sorted(gone)}")


def parse_ref_lines(text: str) -> list[RefLine]:
    lines: list[RefLine] = []
    for raw in text.split("\n"):
        line = raw.rstrip("\r")
        if not line.strip():
            continue
        parts = line.rsplit(" ", 3)  # the local ref can hold blanks: `HEAD@{1 day ago}`
        shas = [x for x in parts[1::2] if len(x) in (40, 64) and _HEX.issuperset(x)]
        if len(parts) != 4 or len(shas) != 2:
            raise CannotRun(
                f"a ref line from git cannot be parsed: {line!r} (expected "
                "`<local ref> <local sha> <remote ref> <remote sha>`)"
            )
        local, remote = (sha if sha.strip("0") else "" for sha in shas)
        lines.append(RefLine(parts[0], local, parts[2], remote))
    return lines


def git_program() -> str:
    """git, found only in the absolute PATH folders, as `lemmi_ai_kit.programs` finds it."""
    programs = load_module("lemmi_ai_kit.programs")
    find_program = cast("Callable[[str], str]", table(programs, "find_program"))
    try:
        return find_program("git")
    except OSError as error:
        raise CannotRun(f"git could not be found on PATH: {error}") from error


def stream_of(text: str, first: int = 1) -> Stream:
    kept: list[str] = []
    lines: list[int] = []
    gaps: dict[int, str] = {}
    starts: set[int] = set()
    ends: set[int] = set()
    number, gap, last = first, "", ""
    plain = unicodedata.normalize("NFC", text).replace("\u2019", "'")
    for is_word, run in groupby(plain, str.isalnum):
        piece = "".join(run)
        if not is_word:
            gap = piece
            gaps[len(kept)] = separator(gap)
            number += gap.count("\n")
            continue
        # `file's` and `FILE'S`, not the `S` of `f'S-Name'`.
        follows = last and gap.strip(_CLOSING_MARKS) == "'"
        if not (follows and (piece == "s" or (piece == "S" and last.isupper()))):
            starts.add(len(kept))
        last = piece[-1]
        for before, char in zip(f" {piece}", piece, strict=False):
            if (before.islower() and char.isupper()) or (
                before != " " and before.isalpha() != char.isalpha()
            ):
                starts.add(len(kept))
                ends.add(len(kept))
            kept.extend(char.casefold())
            lines.extend([number] * (len(kept) - len(lines)))
        ends.add(len(kept))
    return Stream("".join(kept), lines, gaps, starts, ends)


def separator(gap: str) -> str:
    """What stands between two words, less its blanks, `-` and `_`, and less the marks that
    begin a line of a comment or a quotation."""
    head, *rest = gap.split("\n")
    marks = head + "".join(line.lstrip(_LINE_MARKS) for line in rest)
    return "".join(char for char in marks if not (char.isspace() or char in "-_"))


def decoded(text: str, blanks: str) -> str:
    """The text with its percent, backslash and HTML escapes read as what they stand for, so
    that `two%20words`, `two\\nwords` and `two&nbsp;words` are two words. `blanks` are the
    letters that make a blank after a backslash: with none, the `n` of `docs\\name%20x` is a
    letter. Each line is decoded on its own and a line break in it becomes a blank, so a line
    keeps its number."""
    lines: list[str] = []
    for line in text.split("\n"):
        head, *tails = unquote(line).split("\\")
        parts = [head]
        for tail in tails:
            digits = tail[1 : 1 + _ESCAPE_DIGITS.get(tail[:1], 0)]
            if digits and _HEX.issuperset(digits):
                parts.append(f"&#x{digits};{tail[1 + len(digits) :]}")
            elif tail and tail[0] in blanks:
                parts.append(f" {tail[1:]}")
            else:
                parts.append(f"\\{tail}")
        lines.append(unescape("".join(parts)).replace("\n", " "))
    return "\n".join(lines)


def places(text: str, wanted: str) -> Iterator[int]:
    start = text.find(wanted)
    while start != -1:
        yield start
        start = text.find(wanted, start + 1)


@dataclass(frozen=True)
class Git:
    program: str

    def run(self, *argv: str, stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        command = [self.program, *_GIT_OPTIONS, *argv]
        env = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}
        try:
            return subprocess.run(
                command, input=stdin, capture_output=True, check=False, env=env
            )
        except OSError as error:
            raise CannotRun(f"`git {argv[0]}` could not start: {error}") from error

    def ok(self, *argv: str, stdin: bytes = b"", why: str = _UNFETCHED) -> bytes:
        done = self.run(*argv, stdin=stdin)
        if done.returncode != 0:
            said = done.stderr.decode("utf-8", errors="replace").strip().split("\n")[0]
            raise CannotRun(
                f"`git {' '.join(argv[:3])}` exited {done.returncode}: {said} ({why})"
            )
        return done.stdout

    def deny_list_path(self) -> Path:
        """In the folder all worktrees of the clone share, which git can give as relative."""
        common = self.ok("rev-parse", "--git-common-dir", why=_OUTSIDE).strip()
        return Path.cwd() / os.fsdecode(common) / "info" / "push-deny-list"

    def address_of(self, place: str, *options: str) -> str:
        """The address git asks when it is given this one, or the name of a remote."""
        done = self.run(*options, "ls-remote", "--get-url", "--", place)
        return os.fsdecode(done.stdout).removesuffix("\n")

    def tips_at(self, address: str) -> dict[str, str] | None:
        """Each ref the remote at this address names, with the sha it holds; None when it
        cannot be asked.

        The address has been through the clone's `insteadOf` rules. git would put it through
        them again and ask another repository, so a rule for the whole of it, the longest there
        can be, maps it to itself, and what git then makes of it is compared. git has no
        terminal here (but on Windows), so a login that no helper or askpass program gives
        fails at once, and what it says is dropped, because it can name the address."""
        options: tuple[str, ...] = ()
        if self.address_of(address) != address:
            options = ("-c", f"url.{address}.insteadOf={address}")
            if self.address_of(address, *options) != address:
                return None
        say(f"asking the remote, at most {_ASK_SECONDS} s")
        with subprocess.Popen(
            [self.program, *options, "ls-remote", "--", address],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        ) as asked:
            try:
                answer = asked.communicate(timeout=_ASK_SECONDS)[0]
            except BaseException as error:  # the time is up, or Ctrl-C
                with suppress(AttributeError, OSError):  # Windows has no `killpg`
                    os.killpg(asked.pid, signal.SIGKILL)  # with what git started
                asked.kill()
                if not isinstance(error, subprocess.TimeoutExpired):
                    raise
                return None
        rows = [line.partition("\t") for line in os.fsdecode(answer).splitlines()]
        return None if asked.returncode else {ref: sha for sha, _, ref in rows}

    def fetch_command(self, name: str, address: str, ref: str = "refs/heads/") -> str:
        """What brings every branch of the remote pushed to into this clone's refs of that remote,
        in a clone of one branch too; or another ref alone, which no branch need hold, into
        `FETCH_HEAD` and no ref. It names the remote if git was given a name and fetches from the
        same address by it."""
        source, folder = _ADDRESS, "pushed-to"
        if name != address and ":" not in name and self.address_of(name) == address:
            source = folder = name
        if not ref.startswith("refs/heads/"):
            return f"git fetch {source} {shlex.quote(ref)}"
        return f"git fetch {source} '+refs/heads/*:refs/remotes/{folder}/*'"

    def commits_among(self, shas: Iterable[str]) -> set[str]:
        """Those of these objects that are in this clone and are a commit, or a tag of one. A
        partial clone asks nobody for the others."""
        asked = list(shas)
        wanted = "".join(f"{sha}^{{commit}}\n" for sha in asked).encode("ascii")
        check = ("cat-file", "--batch-check")
        told = self.run(*check, stdin=wanted).stdout.splitlines()
        return {s for s, line in zip(asked, told, strict=True) if b" commit " in line}

    def log(self, shas: Sequence[str], *options: str) -> str:
        """`git log` of these commits alone, in the order given."""
        wanted = "\n".join(shas).encode("ascii")
        command = ("log", "--no-walk=unsorted", "--stdin", "--no-show-signature")
        return self.ok(*command, *options, stdin=wanted).decode("utf-8", "replace")

    def adds_of(self, shas: Sequence[str]) -> list[CommitAdds]:
        options = ("-p", "--cc", "--unified=0", "-M", "--no-color", "--no-textconv")
        prefixes = ("--src-prefix=a/", "--dst-prefix=b/")
        return parse_log(self.log(shas, *options, *prefixes, "--format=%x01%H"))

    def messages_of(self, shas: Sequence[str]) -> list[tuple[str, str, str]]:
        """(sha, subject, whole message) for each commit, in the order given."""
        output = self.log(shas, "-z", "--encoding=UTF-8", "--format=%H%x00%s%x00%B")
        fields = output.split("\0")
        # `-z` ends the last message with a NUL too, so one empty field is left over.
        return list(zip(fields[0::3], fields[1::3], fields[2::3], strict=False))


def header_path(target: str) -> str:
    """The path a `+++ ` header names, without its `b/`. git quotes a path that holds a quote,
    a backslash or a control character; its escapes stay as git writes them."""
    target = target.rstrip("\t")
    return target[3:-1] if target.startswith('"') else target[2:]


def unread_path(header: str, line: str) -> str:
    """The path in `Binary files <a/path> and <b/path> differ`, or for a merge, where git names
    none, in the `diff --cc <path>` line above it."""
    quote = '"' if line.endswith('" differ') else ""
    told = line.removesuffix(f"{quote} differ")
    _, mark, path = told.rpartition(f" and {quote}b/")
    return path if mark else header.partition(" --cc ")[2].strip('"')


def hunk_header(header: str) -> tuple[int, int]:
    """The width of the prefix of each line, and the number of the first line in the new
    file, of a `@@ -a,b +c,d @@` header (a merge's `@@@` has one prefix column per parent)."""
    words = header.split(" ")
    plus = next(word for word in words if word.startswith("+"))
    return words[0].count("@") - 1, int(plus[1:].split(",")[0])


def parse_log(output: str) -> list[CommitAdds]:
    """The lines each commit adds, from `git log -p --cc --unified=0`.

    A diff header and a hunk line cannot be told apart by their first characters alone (an
    added line `++ x` prints as `+++ x`, like a header), so the place decides: a `diff --`
    line starts a header, the first `@@` line ends it, and in a hunk every line has the prefix
    column(s). A merge's own lines are those with a plus sign for every parent."""
    commits: list[CommitAdds] = []
    in_hunk, width, number = False, 1, 0
    header, deleted = "", False
    for line in output.split("\n"):
        if line.startswith("\x01"):
            commits.append(CommitAdds(line[1:]))
            in_hunk = False
        elif line.startswith("diff --"):
            in_hunk, header, deleted = False, line, False
        elif line.startswith("@@"):
            in_hunk = True
            width, number = hunk_header(line)
        elif not in_hunk:
            if line.startswith("+++ "):
                commits[-1].files.append(AddedFile(header_path(line[4:])))
            elif line.startswith("deleted file mode "):
                deleted = True
            elif line.startswith("Binary files ") and not deleted:
                commits[-1].unread.append(unread_path(header, line))
        elif "-" not in line[:width] and not line.startswith("\\"):
            if line[:width] == "+" * width:
                commits[-1].files[-1].lines.append((number, line[width:]))
            number += 1
    return commits


def pattern_hits(
    runs: Sequence[Run],
    patterns: Patterns,
    klass: str,
    excused: frozenset[str] = frozenset(),
) -> list[Hit]:
    hits: list[Hit] = []
    for pattern in patterns:
        for number, text in runs:
            read = 0
            for match in pattern.finditer(text):
                number += text.count("\n", read, match.start())
                read = match.start()
                if match.group(0) not in excused:
                    hits.append((number, klass))
    return hits


def name_hits(runs: Sequence[Run], deny: DenyList) -> list[Hit]:
    hits: list[Hit] = []
    for first, text in runs if deny.names else ():
        for form in {text, decoded(text, _BLANK_ESCAPES), decoded(text, "")}:
            stream = stream_of(form, first)
            hits.extend(
                (stream.lines[start], CLASS_NAME)
                for name in deny.names
                for start in places(stream.text, name.text)
                if stream.holds_at(start, name)
            )
    return hits


def listed_id_hits(runs: Sequence[Run], deny: DenyList) -> list[Hit]:
    """A listed session id, whole or in fragments: its digits in a row among all the
    hexadecimal digits of a file's added text (or of a message), and again among those of
    its all-hexadecimal words alone, because a name between two fragments, such as `b`, can
    be a digit too."""
    if not deny.session_ids:
        return []
    digits: list[Hit] = []
    words: list[Hit] = []
    for first, text in runs:
        for number, line in enumerate(text.lower().split("\n"), start=first):
            digits.extend((number, char) for char in line if char in _HEX)
            spaced = "".join(char if char.isalnum() else " " for char in line)
            for word in spaced.split():
                if len(word) >= _ID_FRAGMENT and _HEX.issuperset(word):
                    words.extend((number, char) for char in word)
    return [
        (found[start][0], CLASS_LISTED_ID)
        for found in (digits, words)
        for session_id in deny.session_ids
        for start in places("".join(char for _, char in found), session_id)
    ]


def hits_anywhere(runs: Sequence[Run], tables: Tables, deny: DenyList) -> list[Hit]:
    """The classes no file and no message may hold. A further reading leaves out backslashes and
    no line break, so its lines keep their numbers."""
    shapes, examples = tables.leak_patterns, tables.doc_examples
    shown = [
        (first, reading)
        for first, text in runs
        for reading, _ in tables.further_readings(text)
    ]
    leaks = pattern_hits([*runs, *shown], shapes, CLASS_CREDENTIAL, examples)
    return [*name_hits(runs, deny), *listed_id_hits(runs, deny), *leaks]


def path_patterns(path: str, tables: Tables) -> list[re.Pattern[str]]:
    """The home and drive path shapes refused in this file: none when the test that owns its
    tree does not scan it, and none that this test's allowlist grants it."""
    tree = next((p for p in tables.covered if path.startswith(p)), None)
    if tree is None:
        scanned = tables.publication_reads(path)
        rules = tables.publication_rules
        allowed = tables.publication_allowlist.get(path, ())
    else:
        scanned = Path(path).suffix in tables.asset_suffixes
        rules = tables.asset_rules
        folder = "" if tree.endswith("/assets/") else "skills/"
        key = f"{folder}{path.removeprefix(tree)}"
        allowed = tables.asset_allowlist.get(key, ())
    return [
        pattern
        for pattern, why in rules
        if scanned and why in _PATH_REASONS and why not in allowed
    ]


def judge_file(
    file: AddedFile, tables: Tables, deny: DenyList
) -> tuple[list[Hit], list[Hit]]:
    """(refused, reported) in the lines a commit adds to one file."""
    runs = file.runs()
    refused = hits_anywhere(runs, tables, deny)
    refused += pattern_hits(runs, path_patterns(file.path, tables), CLASS_PATH)
    reported: list[Hit] = []
    if file.path.endswith(tables.id_suffixes):
        sessions = pattern_hits(runs, tables.session_ids, CLASS_SESSION_ID)
        if file.path.startswith(tuple(f"{root}/" for root in tables.payload)):
            refused += sessions
            refused += pattern_hits(runs, tables.internal_references, CLASS_INTERNAL)
        else:
            reported = sessions
    return sorted(set(refused)), sorted(set(reported))


def judge_message(subject: str, body: str, tables: Tables, deny: DenyList) -> list[Hit]:
    """Hits in one message, with the line of the message each is on."""
    runs = [(1, body)]
    allowed = tables.allowed_subjects.get(subject, ())
    source_project = [
        pattern
        for pattern, why in tables.asset_rules
        if why in tables.confidentiality and why not in allowed
    ]
    hits = {
        *hits_anywhere(runs, tables, deny),
        *pattern_hits(runs, tables.session_ids, CLASS_SESSION_ID),
        *pattern_hits(runs, source_project, CLASS_SOURCE_PROJECT),
        *pattern_hits(runs, [_ATTRIBUTION], CLASS_ATTRIBUTION),
    }
    return sorted(hits)


def read_deny_list(path: Path) -> DenyList:
    if not path.is_file():
        raise CannotRun(
            f"there is no deny list at {path}, so no consumer name can be checked. Create "
            "it, one name per line, outside the working tree (it is in the clone's git "
            "folder); an empty file states that there are no names. See CONTRIBUTING.md, "
            "'The commit hook'."
        )
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except OSError as error:
        raise CannotRun(f"the deny list {path} cannot be read: {error}") from error
    except UnicodeDecodeError as error:
        number = error.object.count(b"\n", 0, error.start) + 1
        raise CannotRun(
            f"line {number} of the deny list at {path} is not UTF-8, so its names cannot be "
            "compared: save the list as UTF-8"
        ) from error
    names: list[Stream] = []
    session_ids: list[str] = []
    for number, entry in enumerate(text.split("\n"), start=1):
        if not entry.strip() or entry.lstrip().startswith("#"):
            continue
        try:
            session_ids.append(uuid.UUID(entry.strip()).hex)
            continue
        except ValueError:
            names.append(stream_of(entry))
        if not names[-1].text:
            raise CannotRun(
                f"line {number} of the deny list at {path} holds no letter or digit, so it "
                "would match every text"
            )
    return DenyList(path, tuple(names), tuple(session_ids))


def published_commits(
    name: str, address: str, refs: Sequence[RefLine], git: Git
) -> tuple[set[str], str]:
    """The commits of this clone that the remote pushed to holds by its own word, and why it
    may hold more of them, or nothing.

    Its word is the remote commit of each ref line and its answer to `git ls-remote` at the
    address git gives the hook. `refs/remotes/` is this clone's memory and no word of it: git
    keeps those refs when a remote's address changes, and moves them at a push elsewhere."""
    tips = git.tips_at(address) if address else None
    own = {ref.remote_sha for ref in refs if ref.remote_sha}
    here = git.commits_among({*own, *(tips or {}).values()})
    for ref in refs:
        if ref.local_sha and ref.remote_sha in own - here:
            raise CannotRun(
                f"the remote's commit {ref.remote_sha} for {ref.remote_ref} is not in "
                "this clone, so the pushed range cannot be worked out: run "
                f"`{git.fetch_command(name, address, ref.remote_ref)}` and push again"
            )
    if tips is None:
        say("published already: only the remote commit of each ref line")
        return here, (
            f"the remote could not be asked what it holds: `git ls-remote {_ADDRESS}` must "
            f"answer in {_ASK_SECONDS} seconds, without a login prompt and from that very "
            "address (with `--get-url` it shows the one it asks)"
        )
    held = {ref for ref, sha in tips.items() if sha in here}
    say(
        f"published already: what the remote says it holds ({len(held)} of the {len(tips)} "
        "tips it names are commits of this clone)"
    )
    missing = sum(ref.startswith("refs/heads/") for ref in tips.keys() - held)
    if not missing:
        return here, ""
    return here, (
        f"{missing} branch(es) of the remote end in a commit this clone does not have: run "
        f"`{git.fetch_command(name, address)}`"
    )


def read_range(
    refs: Sequence[RefLine], published: Iterable[str], git: Git
) -> list[str]:
    """The commits of every ref line, each once, oldest first; one range line per ref."""
    commits: dict[str, None] = {}
    for ref in refs:
        if not ref.local_sha:
            say(f"range {ref.remote_ref}: deleted, nothing to read")
            continue
        if not git.commits_among([ref.local_sha]):
            raise CannotRun(
                f"{ref.local_ref} is not a commit ({ref.local_sha}), so no added line shows "
                "what the push would publish"
            )
        wanted = "\n".join([ref.local_sha, *(f"^{sha}" for sha in published)]).encode()
        listed = git.ok("rev-list", "--reverse", "--stdin", stdin=wanted)
        found = listed.decode().split()
        ends = f"{ref.remote_sha[:8] or 'new'}..{ref.local_sha[:8]}"
        say(f"range {ref.local_ref}: {ends} ({len(found)} commit(s))")
        commits.update(dict.fromkeys(found))
    return list(commits)


def findings(sha: str, path: str, hits: Sequence[Hit]) -> list[Finding]:
    return [(klass, f"{sha[:8]} {path}:{line}: {klass}") for line, klass in hits]


def judge_range(
    shas: Sequence[str], git: Git, tables: Tables, deny: DenyList
) -> Reading:
    reading = Reading()
    if not shas:
        return reading
    commits, messages = git.adds_of(shas), git.messages_of(shas)
    if not [adds.sha for adds in commits] == [m[0] for m in messages] == list(shas):
        raise CannotRun("git did not show the lines and the message of every commit")
    for adds in commits:
        reading.added_lines += sum(len(file.lines) for file in adds.files)
        for path in adds.unread:
            reading.unread.append(f"{adds.sha[:8]} {tables.masked_name(path)}")
        for file in adds.files:
            refused, reported = judge_file(file, tables, deny)
            shown = tables.masked_name(file.path) if refused or reported else ""
            reading.findings += findings(adds.sha, shown, refused)
            reading.reported += findings(adds.sha, shown, reported)
    for sha, subject, body in messages:
        reading.messages += 1
        hits = judge_message(subject, body, tables, deny)
        reading.findings += findings(sha, "message", hits)
    return reading


def run_checks(argv: Sequence[str]) -> int:
    if sys.stdin.isatty():
        raise CannotRun("standard input is a terminal: git gives its ref lines there")
    refs = parse_ref_lines(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    git = Git(git_program())
    deny = read_deny_list(git.deny_list_path())
    tables = Tables()
    say(
        f"deny list: {len(deny.names)} name(s), {len(deny.session_ids)} session id(s) from "
        f"{deny.path}"
    )
    if not deny.names:
        say("no consumer names were given: the deny list holds none")
    say(f"report-only classes: {', '.join(sorted(REPORT_ONLY)) or 'none'}")
    name, address = argv if len(argv) == 2 else ("", "")
    published, doubt = published_commits(name, address, refs, git)
    commits = read_range(refs, published, git)
    reading = judge_range(commits, git, tables, deny)
    for _, place in reading.reported:
        say(f"reported: {place} (outside the plugin payload, so not refused)")
    refused = [klass for klass, _ in reading.findings if klass not in REPORT_ONLY]
    for klass, place in reading.findings:
        say(f"{'report-only' if klass in REPORT_ONLY else 'refused'}: {place}")
    say(
        f"read: messages {reading.messages}, added lines {reading.added_lines}, "
        f"binary files not read {len(reading.unread)}"
    )
    for unread in reading.unread[:_UNREAD_NAMED]:
        say(f"not read: {unread}")
    if len(reading.unread) > _UNREAD_NAMED:
        say(f"not read: {len(reading.unread) - _UNREAD_NAMED} more")
    if refused:
        say(
            f"the push is refused: {len(refused)} finding(s) in {len(commits)} commit(s). "
            "This hook changed nothing: take the text out of the commits it names (a "
            "later commit is not enough) and push again."
        )
    if doubt and commits:
        say(f"history that may be public already was judged too, because {doubt}")
    say(f"`{BYPASS}` skips every check." if refused else CLEAN)
    return 1 if refused else 0


def main(argv: Sequence[str]) -> int:
    sys.dont_write_bytecode = True
    try:
        say(BANNER)
        return run_checks(argv)
    except CannotRun as error:
        say(f"COULD NOT RUN: {error}")
    except KeyboardInterrupt:
        raise
    except BaseException:
        # A defect in this checker, or an exit in what it calls, must not read as "found
        # something" (exit 1) and never as clean.
        say(
            f"COULD NOT RUN: unexpected failure in the checker:\n{traceback.format_exc()}"
        )
    say(
        "The check could not finish, so the push is refused: a check that cannot run is "
        f"not a pass. To push anyway: {BYPASS}. To opt out of the hooks: {OPT_OUT}"
    )
    return 2


if __name__ == "__main__":
    try:
        status = main(sys.argv[1:])
    except Exception:
        # Only `say` can fail past the guard of `main`: the output is closed, so the status is
        # all that is left to tell. At an ordinary exit Python would flush again, and fail.
        os._exit(2)
    sys.exit(status)
