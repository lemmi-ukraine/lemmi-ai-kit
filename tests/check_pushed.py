"""A check-only pre-push hook: it judges what a push is about to publish and changes nothing.

`.githooks/pre-push` runs this as `python -B tests/check_pushed.py <remote> <address>` from the
clone being pushed from, with git's ref lines on standard input (`<local ref> <local sha>
<remote ref> <remote sha>`, one per ref). It lives in `tests/`, beside its test file, because
basedpyright skips dot-folders. It needs the dev environment for the hygiene test modules and
the kit's package it imports.

**What it reads.** For each ref line, the commits the push adds to that remote: all that the
local sha reaches, less what the remote sha and that remote's own tracking refs
(`refs/remotes/<remote>/`) reach. Another remote's refs do not count, since that remote can be
private. A push by address counts the tracking refs of the configured remotes with that
address; with none, or run by hand with no arguments, only the remote sha counts, and a line
says so. Each commit is read on its own, never as one diff of the range's two ends, because a
text that a later commit removes stays readable in the earlier one: the lines it adds (for a
merge, those no parent has), with adjacent ones joined, and its whole message.

**What it judges.** Every class with a table in the hygiene tests uses that table, scope and
allowlist included, imported and never copied:

* in files and messages: names and session ids from the clone's deny list, and credential
  shapes (`LEAK_PATTERNS` of `extract_sessions`);
* in files: home and drive paths (the three path shapes of `_FORBIDDEN`, in the files that
  `test_publication_hygiene` and `test_assets` scan), and, inside the plugin payload, session
  ids and the other shapes of `_INTERNAL_IDS` (`test_content_safety`). Elsewhere a session id
  is reported and not refused, because tests carry synthetic ones;
* in messages: session ids, source-project references (`_CONFIDENTIALITY` of
  `test_commit_message_hygiene`) and attribution, which has no table, so `_ATTRIBUTION` is
  the one pattern defined here.

**What it does not read.** Path, branch and tag names, annotated-tag messages, author names and
e-mail addresses, files git calls binary (the last line counts them), and the letters outside
ASCII of a file that is not UTF-8. Home paths in messages are left out, as the message test
leaves them out. So are paths and `_INTERNAL_IDS` in a file kind their tests do not scan
(`.sh`, `.html`, no suffix), and the other shapes of `_FORBIDDEN`, which those tests check in
CI.

**The deny list** is `info/push-deny-list` in the clone's git folder, never in the tree: one
UTF-8 entry per line. An absent list refuses; an empty one states that there are no names.
`Stream` says how a name is matched, `listed_id_hits` how a listed session id is.

**Exit status.** 0 when nothing is refused; 1 when a class not in `REPORT_ONLY` found
something (git then refuses the push); 2 when the check could not run, whatever stopped it,
because a check that cannot see its subject is not a pass.
"""

import importlib
import importlib.util
import os
import re
import subprocess
import sys
import traceback
import unicodedata
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import cast

BANNER = (
    "pre-push hygiene gate (tests/check_pushed.py): it reads the added lines and the "
    "messages of the commits about to be pushed, and changes nothing"
)
OPT_OUT = "git config --unset core.hooksPath"
BYPASS = "git push --no-verify"
CLEAN = "clean: nothing forbidden in the pushed range"
EMPTY_LIST_STATEMENT = "an empty file states that there are no names"

CLASS_NAME = "consumer name from the deny list"
CLASS_LISTED_ID = "listed session id"
CLASS_PATH = "home or drive path"
CLASS_CREDENTIAL = "credential shape"
CLASS_SESSION_ID = "session id"
CLASS_INTERNAL = "internal reference"
CLASS_SOURCE_PROJECT = "source-project reference"
CLASS_ATTRIBUTION = "attribution trailer"

# Classes that report and never refuse, until a later reading of clean pushes clears them.
# A class lands here when it refused one of the clean commits of the falsifier run (F-07,
# `.specs/push-hygiene-gate/research/base.md`); every run prints this set.
REPORT_ONLY: frozenset[str] = frozenset()

# The one pattern with no table in the hygiene tests: a line of a message that credits a
# co-author or a tool, or names the session that wrote it.
_ATTRIBUTION = re.compile(
    r"(?im)^[ \t]*(?:co-authored-by[ \t]*:|claude-session[ \t]*:"
    r"|[^\w\s]*[ \t]*generated (?:with|by)\b[^\n]*"
    r"\b(?:claude|anthropic|codex|openai|chatgpt|gpt|copilot|cursor|gemini|grok|aider|devin"
    r"|windsurf)\b)"
)

# Keys into `_FORBIDDEN` for the home and drive paths, and into `_INTERNAL_IDS` for the id that
# names a recorded session. They are looked up in the imported tables, and a key that is
# gone is a table that cannot be read, never an empty scan.
_PATH_REASONS = (
    "absolute macOS home path",
    "absolute Linux home path",
    "Windows drive-letter path",
)
_SESSION_ID_REASON = "a host session id"

_DENY_LIST_PARTS = ("info", "push-deny-list")
_EXTRACTOR = Path(
    "plugins/core/skills/session-retrospective/scripts/extract_sessions.py"
)
_HEX = frozenset("0123456789abcdefABCDEF")
_SHA_LENGTHS = (40, 64)
# Starting values, uncalibrated: the letters and digits an entry needs to be searched for
# inside a longer word, and those a word needs to be read as a fragment of a session id.
_LONG_NAME = 6
_ID_FRAGMENT = 4
# No replacement object and no setting of the clone may change what git shows of a commit.
_GIT_OPTIONS = (
    "--no-replace-objects",
    "-c",
    "log.showRoot=true",
    "-c",
    "core.quotePath=false",
)
_ASSETS_SUFFIX = "/assets/"
_SKILLS_KEY = "skills/"

Rule = tuple[re.Pattern[str], str]
Hit = tuple[int, str]  # a line number and a class
Run = tuple[int, str]  # adjacent lines as one text, and the number of the first


class CannotRun(Exception):
    """Something this hook depends on could not run, so the check could not finish."""


@dataclass(frozen=True)
class RefLine:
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
        joined: list[tuple[int, list[str]]] = []
        for number, line in self.lines:
            if joined and number == joined[-1][0] + len(joined[-1][1]):
                joined[-1][1].append(line)
            else:
                joined.append((number, [line]))
        return [(first, "\n".join(lines)) for first, lines in joined]


@dataclass
class CommitAdds:
    sha: str
    files: list[AddedFile] = field(default_factory=list[AddedFile])
    binary_files: int = 0


@dataclass(frozen=True)
class Finding:
    sha: str
    path: str
    line: int
    klass: str

    @property
    def where(self) -> str:
        return f"{self.path}:{self.line}"


@dataclass(frozen=True)
class Stream:
    """The letters and digits of a text as one string, in NFC and case folded, so that the
    split, joined, hyphenated and camel-case forms of a name are one form."""

    text: str
    lines: list[int]  # the line each character is on
    gaps: set[int]  # where the text starts, ends or had anything else in between
    edges: set[int]  # a word starts or ends here: a gap, or lower before upper case

    def holds_at(self, start: int, name: "Stream") -> bool:
        """Whether `name`, found at `start`, counts. A long one always does. A short one is
        part of too many words, so it must be a word of its own, with no gap inside that the
        entry does not have: `ata` is in `myAtaClient`, not in `data` and not in `at a`."""
        size = len(name.text)
        if size >= _LONG_NAME:
            return True
        inside = {place for place in range(1, size) if start + place in self.gaps}
        return {start, start + size} <= self.edges and inside <= name.gaps


@dataclass(frozen=True)
class DenyList:
    path: Path
    names: tuple[Stream, ...]
    session_ids: tuple[str, ...]  # the 32 digits of each entry that is a UUID


@dataclass(frozen=True)
class Tables:
    """The imported tables, with the scope and the allowlist each test keeps for its own."""

    publication_rules: Sequence[Rule]
    publication_allowlist: Mapping[str, tuple[str, ...]]
    publication_reads: Callable[[str], bool]
    covered_prefixes: tuple[str, ...]
    asset_rules: Sequence[Rule]
    asset_allowlist: Mapping[str, tuple[str, ...]]
    asset_suffixes: frozenset[str]
    session_ids: Sequence[re.Pattern[str]]
    internal_references: Sequence[re.Pattern[str]]
    payload: tuple[str, ...]
    id_suffixes: tuple[str, ...]
    confidentiality: frozenset[str]
    allowed_subjects: Mapping[str, tuple[str, ...]]
    leak_patterns: Sequence[re.Pattern[str]]
    doc_examples: frozenset[str]


@dataclass
class Reading:
    messages: int = 0
    added_lines: int = 0
    binary_files: int = 0
    findings: list[Finding] = field(default_factory=list[Finding])
    reported: list[Finding] = field(default_factory=list[Finding])


def say(message: str = "") -> None:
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
            f"`{module.__name__}.{name}` is gone, so the pattern table it names cannot "
            "be read: this checker must change with the tests it imports from"
        ) from error


def has_reason(rules: Sequence[Rule], reason: str, owner: str) -> None:
    if reason not in {why for _, why in rules}:
        raise CannotRun(
            f"`{owner}` no longer holds the rule `{reason}` this checker keys on"
        )


def load_tables() -> Tables:
    sys.dont_write_bytecode = True
    publication = load_module("test_publication_hygiene")
    assets = load_module("test_assets")
    safety = load_module("test_content_safety")
    messages = load_module("test_commit_message_hygiene")
    extractor = load_module(
        "extract_sessions_pushed", Path(__file__).resolve().parents[1] / _EXTRACTOR
    )
    internal_ids = cast("Sequence[Rule]", table(safety, "_INTERNAL_IDS"))
    has_reason(internal_ids, _SESSION_ID_REASON, "test_content_safety._INTERNAL_IDS")
    tables = Tables(
        publication_rules=cast("Sequence[Rule]", table(publication, "_FORBIDDEN")),
        publication_allowlist=cast(
            "Mapping[str, tuple[str, ...]]", table(publication, "_ALLOWLIST")
        ),
        publication_reads=cast("Callable[[str], bool]", table(publication, "_is_read")),
        covered_prefixes=cast(
            "tuple[str, ...]", table(publication, "_ALREADY_COVERED")
        ),
        asset_rules=cast("Sequence[Rule]", table(assets, "_FORBIDDEN")),
        asset_allowlist=cast(
            "Mapping[str, tuple[str, ...]]", table(assets, "_ALLOWLIST")
        ),
        asset_suffixes=cast("frozenset[str]", table(assets, "_SCANNED_SUFFIXES")),
        session_ids=[p for p, why in internal_ids if why == _SESSION_ID_REASON],
        internal_references=[p for p, why in internal_ids if why != _SESSION_ID_REASON],
        payload=cast("tuple[str, ...]", table(safety, "_PAYLOAD")),
        id_suffixes=cast("tuple[str, ...]", table(safety, "_ID_SUFFIXES")),
        confidentiality=cast("frozenset[str]", table(messages, "_CONFIDENTIALITY")),
        allowed_subjects=cast(
            "Mapping[str, tuple[str, ...]]", table(messages, "_ALLOWED_SUBJECTS")
        ),
        leak_patterns=cast(
            "Sequence[re.Pattern[str]]", table(extractor, "LEAK_PATTERNS")
        ),
        doc_examples=cast("frozenset[str]", table(extractor, "DOC_EXAMPLE_ALLOWLIST")),
    )
    for reason in _PATH_REASONS:
        has_reason(
            tables.publication_rules, reason, "test_publication_hygiene._FORBIDDEN"
        )
        has_reason(tables.asset_rules, reason, "test_assets._FORBIDDEN")
    if not tables.covered_prefixes or not tables.covered_prefixes[0].endswith(
        _ASSETS_SUFFIX
    ):
        raise CannotRun(
            "`test_publication_hygiene._ALREADY_COVERED` no longer starts with the "
            "assets folder, so a file's allowlist key cannot be worked out"
        )
    return tables


def is_sha(text: str) -> bool:
    return len(text) in _SHA_LENGTHS and all(char in _HEX for char in text)


def is_zero(sha: str) -> bool:
    return set(sha) == {"0"}


def parse_ref_lines(text: str) -> list[RefLine]:
    lines: list[RefLine] = []
    for raw in text.split("\n"):
        line = raw.rstrip("\r")
        if not line.strip():
            continue
        parts = line.split(" ")
        if len(parts) != 4 or not is_sha(parts[1]) or not is_sha(parts[3]):
            raise CannotRun(
                f"a ref line from git cannot be parsed: {line!r} (expected "
                "`<local ref> <local sha> <remote ref> <remote sha>`)"
            )
        lines.append(RefLine(*parts))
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
    gaps = {0}
    edges = {0}
    number, before = first, ""
    for char in unicodedata.normalize("NFC", text):
        if char.isalnum():
            if before.islower() and char.isupper():
                edges.add(len(kept))
            folded = char.casefold()
            kept.extend(folded)
            lines.extend([number] * len(folded))
        else:
            gaps.add(len(kept))
            if char == "\n":
                number += 1
        before = char
    gaps.add(len(kept))
    return Stream("".join(kept), lines, gaps, edges | gaps)


def places(text: str, wanted: str) -> Iterator[int]:
    start = text.find(wanted)
    while start != -1:
        yield start
        start = text.find(wanted, start + 1)


class Git:
    def __init__(self, program: str) -> None:
        self.program = program

    def run(self, *argv: str, stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        command = [self.program, *_GIT_OPTIONS, *argv]
        try:
            return subprocess.run(
                command, input=stdin, capture_output=True, check=False
            )
        except OSError as error:
            raise CannotRun(f"`git {argv[0]}` could not start: {error}") from error

    def ok(self, *argv: str, stdin: bytes = b"") -> bytes:
        done = self.run(*argv, stdin=stdin)
        if done.returncode != 0:
            said = done.stderr.decode("utf-8", errors="replace").strip().split("\n")[0]
            raise CannotRun(
                f"`git {' '.join(argv[:3])}` exited {done.returncode}: {said} "
                "(run this from inside a git work tree, as git runs a hook)"
            )
        return done.stdout

    def deny_list_path(self) -> Path:
        common = Path(os.fsdecode(self.ok("rev-parse", "--git-common-dir").strip()))
        if not common.is_absolute():
            common = Path.cwd() / common
        return common.joinpath(*_DENY_LIST_PARTS)

    def remotes_pushed_to(self, name: str, address: str) -> list[str]:
        """The remotes of this clone a push goes to: the one it names, or, for a push by
        address (git then gives the address twice), each that fetches from or pushes to it."""
        remotes = os.fsdecode(self.ok("remote")).splitlines()
        if name in remotes:
            return [name]
        return [
            remote
            for remote in remotes
            if {name, address}
            & (self.addresses(remote) | self.addresses(remote, "--push"))
        ]

    def addresses(self, remote: str, *side: str) -> set[str]:
        listed = self.run("remote", "get-url", "--all", *side, remote).stdout
        return set(os.fsdecode(listed).splitlines())

    def tracked(self, remotes: Sequence[str]) -> list[str]:
        """What the tracking refs of these remotes hold. The names are compared as text: git
        would read one as a pattern."""
        listed = self.ok(
            "for-each-ref", "--format=%(objectname) %(refname)", "refs/remotes/"
        )
        rows = [line.partition(" ") for line in os.fsdecode(listed).splitlines()]
        owned = tuple(f"refs/remotes/{remote}/" for remote in remotes)
        return [sha for sha, _, ref in rows if ref.startswith(owned)]

    def is_commit(self, sha: str) -> bool:
        return self.run("cat-file", "-e", f"{sha}^{{commit}}").returncode == 0

    def range_of(self, ref: RefLine, published: Sequence[str]) -> list[str]:
        """The commits of one ref line, oldest first; none for a deletion."""
        if is_zero(ref.local_sha):
            return []
        if not self.is_commit(ref.local_sha):
            raise CannotRun(
                f"{ref.local_ref} is not a commit ({ref.local_sha}), so no added line shows "
                "what the push would publish"
            )
        without = list(published)
        if not is_zero(ref.remote_sha):
            if not self.is_commit(ref.remote_sha):
                raise CannotRun(
                    f"the remote's commit {ref.remote_sha} for {ref.remote_ref} is not in "
                    "this clone, so the pushed range cannot be worked out: run "
                    "`git fetch` and push again"
                )
            without.append(ref.remote_sha)
        wanted = "\n".join([ref.local_sha, *(f"^{sha}" for sha in without)])
        listed = self.ok(
            "rev-list", "--reverse", "--stdin", stdin=wanted.encode("ascii")
        )
        return listed.decode("ascii").split()

    def adds_of(self, shas: Sequence[str]) -> list[CommitAdds]:
        output = self.ok(
            "log",
            "--no-walk=unsorted",
            "--stdin",
            "-p",
            "--cc",
            "--unified=0",
            "--no-color",
            "-M",
            "--no-textconv",
            "--no-show-signature",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--format=%x01%H",
            stdin="\n".join(shas).encode("ascii"),
        )
        return parse_log(output.decode("utf-8", errors="replace"))

    def messages_of(self, shas: Sequence[str]) -> list[tuple[str, str, str]]:
        """(sha, subject, whole message) for each commit, in the order given."""
        output = self.ok(
            "log",
            "--no-walk=unsorted",
            "--stdin",
            "-z",
            "--no-show-signature",
            "--encoding=UTF-8",
            "--format=%H%x00%s%x00%B",
            stdin="\n".join(shas).encode("ascii"),
        )
        fields = output.decode("utf-8", errors="replace").split("\0")
        # `-z` ends the last message with a NUL too, so one empty field is left over.
        return list(zip(fields[0::3], fields[1::3], fields[2::3], strict=False))


def header_path(target: str) -> str:
    """The path a `+++ ` header names, without its `b/`. git quotes a path that holds a quote,
    a backslash or a control character; its escapes stay as git writes them."""
    target = target.rstrip("\t")
    return target[3:-1] if target.startswith('"') else target[2:]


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
    column(s). A merge's own lines are those with a plus sign for every parent.
    """
    commits: list[CommitAdds] = []
    in_hunk, width, number = False, 1, 0
    for line in output.split("\n"):
        if line.startswith("\x01"):
            commits.append(CommitAdds(line[1:]))
            in_hunk = False
        elif line.startswith("diff --"):
            in_hunk = False
        elif line.startswith("@@"):
            in_hunk = True
            width, number = hunk_header(line)
        elif not in_hunk:
            if line.startswith("+++ "):
                commits[-1].files.append(AddedFile(header_path(line[4:])))
            elif line.startswith("Binary files "):
                commits[-1].binary_files += 1
        elif "-" not in line[:width] and not line.startswith("\\"):
            if line[:width] == "+" * width:
                commits[-1].files[-1].lines.append((number, line[width:]))
            number += 1
    return commits


def pattern_hits(
    runs: Sequence[Run],
    patterns: Iterable[re.Pattern[str]],
    klass: str,
    excused: frozenset[str] = frozenset(),
) -> list[Hit]:
    return [
        (first + text.count("\n", 0, match.start()), klass)
        for pattern in patterns
        for first, text in runs
        for match in pattern.finditer(text)
        if match.group(0) not in excused
    ]


def name_hits(runs: Sequence[Run], deny: DenyList) -> list[Hit]:
    hits: list[Hit] = []
    for first, text in runs if deny.names else ():
        stream = stream_of(text, first)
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
    """The classes no file and no message may hold."""
    return [
        *name_hits(runs, deny),
        *listed_id_hits(runs, deny),
        *pattern_hits(
            runs, tables.leak_patterns, CLASS_CREDENTIAL, tables.doc_examples
        ),
    ]


def path_patterns(path: str, tables: Tables) -> list[re.Pattern[str]]:
    """The home and drive path shapes refused in this file: none when the test that owns its
    tree does not scan it, and none that this test's allowlist grants it."""
    tree = next((p for p in tables.covered_prefixes if path.startswith(p)), None)
    if tree is None:
        scanned = tables.publication_reads(path)
        rules = tables.publication_rules
        allowed = tables.publication_allowlist.get(path, ())
    else:
        scanned = Path(path).suffix in tables.asset_suffixes
        rules = tables.asset_rules
        key = path.removeprefix(tree)
        if not tree.endswith(_ASSETS_SUFFIX):
            key = f"{_SKILLS_KEY}{key}"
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
            f"folder); {EMPTY_LIST_STATEMENT}. See CONTRIBUTING.md, 'The commit hook'."
        )
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except OSError as error:
        raise CannotRun(
            f"the deny list at {path} could not be read: {error}"
        ) from error
    except UnicodeDecodeError as error:
        number = error.object.count(b"\n", 0, error.start) + 1
        raise CannotRun(
            f"line {number} of the deny list at {path} is not UTF-8, so its names cannot be "
            "compared: save the list as UTF-8"
        ) from error
    names: list[Stream] = []
    session_ids: list[str] = []
    for number, entry in enumerate(text.split("\n"), start=1):
        if not entry.strip():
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


def published_commits(argv: Sequence[str], git: Git) -> list[str]:
    """What the remote pushed to is known to hold, from the two arguments git gives the hook;
    it prints which refs say so. The address is not printed: it can hold a password."""
    remotes = git.remotes_pushed_to(argv[0], argv[-1]) if argv else []
    commits = git.tracked(remotes)
    if remotes:
        say(
            f"published already: what the {len(commits)} tracking refs of "
            f"{', '.join(remotes)} hold (`git fetch` updates them)"
        )
    else:
        why = (
            "this clone has no remote with that address"
            if argv
            else "no remote was named"
        )
        say(f"{why}, so only the remote commit of each ref line counts as published")
    return commits


def read_range(
    refs: Sequence[RefLine], published: Sequence[str], git: Git
) -> list[str]:
    """The commits of every ref line, each once, oldest first; one range line per ref."""
    commits: dict[str, None] = {}
    for ref in refs:
        found = git.range_of(ref, published)
        if is_zero(ref.local_sha):
            say(f"range {ref.remote_ref}: deleted, nothing to read")
            continue
        before = "new" if is_zero(ref.remote_sha) else ref.remote_sha[:8]
        say(
            f"range {ref.local_ref}: {before}..{ref.local_sha[:8]} ({len(found)} commit(s))"
        )
        commits.update(dict.fromkeys(found))
    return list(commits)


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
        reading.binary_files += adds.binary_files
        for file in adds.files:
            refused, reported = judge_file(file, tables, deny)
            reading.findings.extend(
                Finding(adds.sha, file.path, *hit) for hit in refused
            )
            reading.reported.extend(
                Finding(adds.sha, file.path, *hit) for hit in reported
            )
    for sha, subject, body in messages:
        reading.messages += 1
        reading.findings.extend(
            Finding(sha, "message", line, klass)
            for line, klass in judge_message(subject, body, tables, deny)
        )
    return reading


def run_checks(argv: Sequence[str]) -> int:
    if sys.stdin.isatty():
        raise CannotRun(
            "standard input is a terminal: git runs this hook with one ref line per "
            "pushed ref on standard input"
        )
    refs = parse_ref_lines(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    git = Git(git_program())
    deny = read_deny_list(git.deny_list_path())
    tables = load_tables()
    say(
        f"deny list: {len(deny.names)} name(s), {len(deny.session_ids)} session id(s) from "
        f"{deny.path}"
    )
    if not deny.names:
        say("no consumer names were given: the deny list holds none")
    say(f"report-only classes: {', '.join(sorted(REPORT_ONLY)) or 'none'}")
    commits = read_range(refs, published_commits(argv, git), git)
    reading = judge_range(commits, git, tables, deny)
    for finding in reading.reported:
        say(
            f"reported: {finding.sha[:8]} {finding.where}: {finding.klass} "
            "(outside the plugin payload, so not refused)"
        )
    refused = [f for f in reading.findings if f.klass not in REPORT_ONLY]
    for finding in reading.findings:
        label = "report-only" if finding.klass in REPORT_ONLY else "refused"
        say(f"{label}: {finding.sha[:8]} {finding.where}: {finding.klass}")
    say(
        f"read: messages {reading.messages}, added lines {reading.added_lines}, "
        f"binary files not read {reading.binary_files}"
    )
    if refused:
        say(
            f"the push is refused: {len(refused)} finding(s) in {len(commits)} commit(s). "
            "This hook changed nothing: take the text out of the commits it names (a "
            f"later commit is not enough) and push again. `{BYPASS}` skips every check."
        )
        return 1
    say(CLEAN)
    return 0


def main(argv: Sequence[str]) -> int:
    sys.dont_write_bytecode = True
    say(BANNER)
    try:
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
    sys.exit(main(sys.argv[1:]))
