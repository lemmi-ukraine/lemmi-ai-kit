"""A check-only pre-push hook: it judges what a push is about to publish and changes nothing.

`.githooks/pre-push` runs this as `python -B tests/check_pushed.py` from the root of the
clone being pushed from, with git's ref lines on standard input (`<local ref> <local sha>
<remote ref> <remote sha>`, one per ref). It lives in `tests/`, beside its test file,
because basedpyright skips dot-folders: here the strict type check of the whole suite covers
it. It uses the standard library plus the hygiene test modules and the kit's package, so it
needs the dev environment; an import that fails is exit 2 with the reason, never a traceback.

**What it reads.** For each ref line, the commits `git rev-list <local sha> --not <remote sha>
--remotes` names (without `<remote sha>` for a new ref, nothing for a deletion), so a commit
that any remote-tracking branch already holds is never judged: a stacked branch and a rebase
are both covered. Each commit is read on its own (`git log -p --cc --unified=0`), never as one
diff of the range's two ends, because a later commit that removes a text leaves it readable
in the earlier one, and that earlier commit is what the push publishes. Adjacent added lines of
a file are joined, so a name split across two lines is seen. Every message is read too.

**What it judges.** Every class that has a table in the hygiene tests uses that table, with the
test's own scope and allowlist, imported and never copied: home and drive paths from
`_FORBIDDEN` (`test_publication_hygiene` outside the asset and skill trees, `test_assets`
inside them), session ids and the other internal references from `_INTERNAL_IDS`
(`test_content_safety`: refused inside the plugin payload, and a UUID shape elsewhere is
reported, because tests carry synthetic ids), source-project references in messages from
`_CONFIDENTIALITY` (`test_commit_message_hygiene`) and credential shapes from `LEAK_PATTERNS`
(`extract_sessions`). Attribution trailers have no table, so `_ATTRIBUTION` below is the one
pattern defined here. The clone's deny list, `info/push-deny-list` in its git folder, holds the
consumer names no table can hold; it is never in the tree. An absent list refuses; an empty
file states that there are no names.

**Exit status.** 0 when nothing is refused; 1 when a class not in `REPORT_ONLY` found
something (git then refuses the push); 2 when the check could not run, because a check that
cannot see its subject is not a pass.
"""

import importlib
import importlib.util
import os
import re
import subprocess
import sys
import traceback
from collections.abc import Callable, Mapping, Sequence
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
CLASS_LISTED_ID = "listed session id in fragments"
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

# The one pattern with no table in the hygiene tests: a trailer or a line that credits a tool
# or a co-author. Every other pattern this checker applies is imported.
_ATTRIBUTION = re.compile(
    r"(?im)^[ \t]*(?:co-authored-by[ \t]*:|[^\w\s]*[ \t]*generated (?:with|by)\b[^\n]*"
    r"\b(?:claude|anthropic)\b)"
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
_OCTAL = frozenset("01234567")
_SHA_LENGTHS = (40, 64)
_ASSETS_SUFFIX = "/assets/"
_SKILLS_KEY = "skills/"

Rule = tuple[re.Pattern[str], str]
Hit = tuple[int, str]


class CannotRun(Exception):
    """Something this hook depends on could not run, so the check could not finish."""


@dataclass(frozen=True)
class Finished:
    returncode: int
    stdout: bytes
    stderr: bytes

    def brief(self, lines: int = 1) -> str:
        """The first non-empty lines of what the command printed, for a short message."""
        words = (self.stdout + self.stderr).decode("utf-8", errors="replace")
        kept = [line.strip() for line in words.splitlines() if line.strip()]
        return " | ".join(kept[:lines]) or "no output"


@dataclass(frozen=True)
class RefLine:
    local_ref: str
    local_sha: str
    remote_ref: str
    remote_sha: str


@dataclass
class AddedFile:
    """The text a commit adds to one file: runs of adjacent added lines, each with the number
    of its first line in the new file."""

    path: str
    runs: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])


@dataclass
class CommitAdds:
    sha: str
    files: list[AddedFile] = field(default_factory=list[AddedFile])
    added_lines: int = 0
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
class DenyList:
    path: Path
    names: tuple[str, ...]  # normalized, one per entry
    session_ids: tuple[str, ...]  # the hex digits of the entries shaped like a UUID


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
    internal_ids: Sequence[Rule]
    payload: tuple[str, ...]
    id_suffixes: tuple[str, ...]
    confidentiality: frozenset[str]
    allowed_subjects: Mapping[str, tuple[str, ...]]
    leak_patterns: Sequence[re.Pattern[str]]
    doc_examples: frozenset[str]


@dataclass
class Reading:
    commits: list[str] = field(default_factory=list[str])
    added_lines: int = 0
    binary_files: int = 0
    findings: list[Finding] = field(default_factory=list[Finding])
    reported: list[Finding] = field(default_factory=list[Finding])


def say(message: str = "") -> None:
    """Write one line as UTF-8 whatever code page the console uses, so that a character
    it cannot show is replaced and never fails the hook."""
    sys.stdout.buffer.write(f"{message}\n".encode("utf-8", errors="replace"))
    sys.stdout.buffer.flush()


def describe(argv: Sequence[str]) -> str:
    """A command as a message names it: the tool's own name, not the path it ran from."""
    return " ".join([Path(argv[0]).stem, *argv[1:]])


def run(argv: Sequence[str], *, stdin: bytes = b"") -> Finished:
    try:
        done = subprocess.run(list(argv), input=stdin, capture_output=True, check=False)
    except OSError as error:
        raise CannotRun(f"`{describe(argv)}` could not start: {error}") from error
    return Finished(done.returncode, done.stdout, done.stderr)


def load_module(name: str) -> ModuleType:
    """Import a module the checker's tables come from. Whatever an import raises, the answer
    is the module's name and the reason, not a traceback."""
    try:
        return importlib.import_module(name)
    except Exception as error:
        raise CannotRun(
            f"the hygiene module `{name}` could not be imported "
            f"({type(error).__name__}: {error}); run `uv sync --dev` in the kit checkout"
        ) from error


def load_extractor() -> ModuleType:
    script = Path(__file__).resolve().parents[1] / _EXTRACTOR
    try:
        spec = importlib.util.spec_from_file_location("extract_sessions_pushed", script)
        if spec is None or spec.loader is None:
            raise ImportError("no loader for the file")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as error:
        raise CannotRun(
            f"the credential patterns of {_EXTRACTOR} could not be loaded "
            f"({type(error).__name__}: {error})"
        ) from error
    return module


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
    extractor = load_extractor()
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
        internal_ids=cast("Sequence[Rule]", table(safety, "_INTERNAL_IDS")),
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
    has_reason(
        tables.internal_ids, _SESSION_ID_REASON, "test_content_safety._INTERNAL_IDS"
    )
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


def normalized(text: str) -> tuple[str, list[int]]:
    """`text` lower-cased with every run of characters that are not letters or digits turned
    into one space, and for each kept character the number of the line it came from."""
    kept: list[str] = []
    lines: list[int] = []
    line = 0
    for char in text:
        if char == "\n":
            line += 1
        if char.isalnum():
            for lowered in char.lower():
                kept.append(lowered)
                lines.append(line)
        elif not kept or kept[-1] != " ":
            kept.append(" ")
            lines.append(line)
    return "".join(kept), lines


def normalize_entry(text: str) -> str:
    return " ".join(normalized(text)[0].split())


def is_uuid_shaped(text: str) -> bool:
    return (
        len(text) == 36
        and all(text[index] == "-" for index in (8, 13, 18, 23))
        and all(
            char in _HEX
            for index, char in enumerate(text)
            if index not in (8, 13, 18, 23)
        )
    )


class Git:
    def __init__(self, program: str) -> None:
        self.program = program

    def run(self, *argv: str, stdin: bytes = b"") -> Finished:
        return run([self.program, *argv], stdin=stdin)

    def ok(self, *argv: str, stdin: bytes = b"") -> bytes:
        done = self.run(*argv, stdin=stdin)
        if done.returncode != 0:
            raise CannotRun(
                f"`git {' '.join(argv[:3])}` exited {done.returncode}: {done.brief()} "
                "(run this from inside a git work tree, as git runs a hook)"
            )
        return done.stdout

    def deny_list_path(self) -> Path:
        common = Path(os.fsdecode(self.ok("rev-parse", "--git-common-dir").strip()))
        if not common.is_absolute():
            common = Path.cwd() / common
        return common.joinpath(*_DENY_LIST_PARTS)

    def range_of(self, ref: RefLine) -> list[str]:
        """The commits of one ref line, oldest first; none for a deletion."""
        if is_zero(ref.local_sha):
            return []
        argv = ["rev-list", ref.local_sha, "--not"]
        if not is_zero(ref.remote_sha):
            if (
                self.run("cat-file", "-e", f"{ref.remote_sha}^{{commit}}").returncode
                != 0
            ):
                raise CannotRun(
                    f"the remote's commit {ref.remote_sha} for {ref.remote_ref} is not in "
                    "this clone, so the pushed range cannot be worked out: run "
                    "`git fetch` and push again"
                )
            argv.append(ref.remote_sha)
        argv.append("--remotes")
        listed = self.ok(*argv).decode("ascii", errors="replace").split()
        return list(reversed(listed))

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
            "--no-ext-diff",
            "--no-textconv",
            "--no-show-signature",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--format=%x01%H",
            stdin="\n".join(shas).encode("ascii") + b"\n",
        )
        parser = LogParser()
        for line in output.decode("utf-8", errors="replace").split("\n"):
            parser.feed(line)
        return parser.finish()

    def messages_of(self, shas: Sequence[str]) -> list[tuple[str, str, str]]:
        """(sha, subject, whole message) for each commit, in the order given."""
        output = self.ok(
            "log",
            "--no-walk=unsorted",
            "--stdin",
            "-z",
            "--no-show-signature",
            "--format=%H%x00%s%x00%B",
            stdin="\n".join(shas).encode("ascii") + b"\n",
        )
        fields = output.decode("utf-8", errors="replace").split("\0")
        if fields and fields[-1] == "":
            fields.pop()
        if len(fields) != 3 * len(shas):
            raise CannotRun(
                f"git gave {len(fields)} message fields for {len(shas)} commits: a "
                "message could not be split, so the messages were not read"
            )
        return [
            (fields[index], fields[index + 1], fields[index + 2])
            for index in range(0, len(fields), 3)
        ]


_ESCAPES = {
    "a": 7,
    "b": 8,
    "t": 9,
    "n": 10,
    "v": 11,
    "f": 12,
    "r": 13,
    '"': 34,
    "\\": 92,
}


def unquote_c(text: str) -> str:
    """A path as git quotes it in a diff header: C escapes and octal bytes."""
    out = bytearray()
    index = 0
    while index < len(text):
        char = text[index]
        following = text[index + 1] if index + 1 < len(text) else ""
        if char != "\\" or not following:
            out += char.encode("utf-8")
            index += 1
        elif following in _ESCAPES:
            out.append(_ESCAPES[following])
            index += 2
        elif len(digits := text[index + 1 : index + 4]) == 3 and set(digits) <= _OCTAL:
            out.append(int(digits, 8) & 0xFF)
            index += 4
        else:
            out += b"\\"
            index += 1
    return out.decode("utf-8", errors="replace")


def header_path(target: str) -> str:
    """The path a `+++ ` header names, without its `b/`; empty for a deleted file."""
    target = target.rstrip("\t")
    if target == "/dev/null":
        return ""
    if len(target) > 1 and target[0] == target[-1] == '"':
        target = unquote_c(target[1:-1])
    return target[2:] if target[:2] in ("a/", "b/") else target


def hunk_header(header: str) -> tuple[int, int]:
    """The width of the prefix of each line, and the number of the first line in the new
    file, of a `@@ -a,b +c,d @@` header (a merge's `@@@` has one prefix column per parent)."""
    words = header.split(" ")
    plus = next((word for word in words if word.startswith("+")), "")
    try:
        first = int(plus[1:].split(",")[0])
    except ValueError as error:
        raise CannotRun(
            f"a hunk header from git cannot be parsed: {header!r}"
        ) from error
    return words[0].count("@") - 1, first


class LogParser:
    """Reads the output of `git log -p --cc --unified=0` for the lines each commit adds.

    A diff header and a hunk line cannot be told apart by their first characters alone (an
    added line `+++ x` begins like a header), so the state decides: a `diff --` line starts
    a header, the first `@@` line ends it, and in a hunk every line has the prefix column(s).
    """

    def __init__(self) -> None:
        self.commits: list[CommitAdds] = []
        self.commit: CommitAdds | None = None
        self.file: AddedFile | None = None
        self.attached = False
        self.state = "none"
        self.width = 1
        self.number = 0
        self.run_start = 0
        self.run: list[str] = []

    def end_run(self) -> None:
        if self.run and self.commit is not None and self.file is not None:
            if not self.attached:
                self.commit.files.append(self.file)
                self.attached = True
            self.file.runs.append((self.run_start, "\n".join(self.run)))
        self.run = []

    def feed(self, line: str) -> None:
        if line.startswith("\x01"):
            self.end_run()
            self.commit = CommitAdds(line[1:].strip())
            self.commits.append(self.commit)
            self.file = None
            self.state = "none"
        elif line.startswith("diff --"):
            self.end_run()
            self.file = None
            self.state = "header"
        elif self.state == "header":
            self.feed_header(line)
        elif self.state == "hunk" or line.startswith("@@"):
            self.feed_hunk(line)

    def feed_header(self, line: str) -> None:
        if line.startswith("+++ "):
            path = header_path(line[4:])
            self.file = AddedFile(path) if path else None
            self.attached = False
        elif line.startswith("Binary files ") and self.commit is not None:
            self.commit.binary_files += 1
        elif line.startswith("@@"):
            self.feed_hunk(line)

    def feed_hunk(self, line: str) -> None:
        if line.startswith("@@"):
            self.end_run()
            self.state = "hunk"
            self.width, self.number = hunk_header(line)
        elif line.startswith("\\"):
            return  # "\ No newline at end of file": it belongs to the line before it
        elif len(line) >= self.width and "-" not in line[: self.width]:
            if line[: self.width] == "+" * self.width:
                if not self.run:
                    self.run_start = self.number
                self.run.append(line[self.width :])
                if self.commit is not None:
                    self.commit.added_lines += 1
            else:
                self.end_run()
            self.number += 1
        else:
            self.end_run()  # a line the new file does not have ends a run of added lines

    def finish(self) -> list[CommitAdds]:
        self.end_run()
        return self.commits


def line_in(first: int, text: str, index: int) -> int:
    return first + text.count("\n", 0, index)


def path_hits(file: AddedFile, tables: Tables) -> list[Hit]:
    """Home and drive paths, with the scope and the allowlist of the test that owns the file."""
    covered = next(
        (p for p in tables.covered_prefixes if file.path.startswith(p)), None
    )
    if covered is not None:
        if Path(file.path).suffix not in tables.asset_suffixes:
            return []
        rest = file.path[len(covered) :]
        key = rest if covered.endswith(_ASSETS_SUFFIX) else f"{_SKILLS_KEY}{rest}"
        rules, allowed = tables.asset_rules, tables.asset_allowlist.get(key, ())
    elif tables.publication_reads(file.path):
        rules = tables.publication_rules
        allowed = tables.publication_allowlist.get(file.path, ())
    else:
        return []
    hits: list[Hit] = []
    for first, text in file.runs:
        for pattern, why in rules:
            if why in _PATH_REASONS and why not in allowed:
                hits.extend(
                    (line_in(first, text, match.start()), CLASS_PATH)
                    for match in pattern.finditer(text)
                )
    return hits


def id_hits(file: AddedFile, tables: Tables) -> tuple[list[Hit], list[Hit]]:
    """(refused, reported): `_INTERNAL_IDS` refuses inside the plugin payload; elsewhere only
    the shape of a recorded session id is looked for, and it is reported."""
    if not file.path.endswith(tables.id_suffixes):
        return [], []
    in_payload = file.path.startswith(tuple(f"{root}/" for root in tables.payload))
    refused: list[Hit] = []
    reported: list[Hit] = []
    for first, text in file.runs:
        for pattern, why in tables.internal_ids:
            is_session = why == _SESSION_ID_REASON
            if not in_payload and not is_session:
                continue
            klass = CLASS_SESSION_ID if is_session else CLASS_INTERNAL
            found = [
                (line_in(first, text, m.start()), klass) for m in pattern.finditer(text)
            ]
            (refused if in_payload else reported).extend(found)
    return refused, reported


def credential_hits(file: AddedFile, tables: Tables) -> list[Hit]:
    hits: list[Hit] = []
    for first, text in file.runs:
        for pattern in tables.leak_patterns:
            hits.extend(
                (line_in(first, text, match.start()), CLASS_CREDENTIAL)
                for match in pattern.finditer(text)
                if match.group(0) not in tables.doc_examples
            )
    return hits


def name_hits(text: str, first: int, deny: DenyList) -> list[Hit]:
    """A deny-list name in `text`, read with case and separators ignored."""
    flat, lines = normalized(text)
    hits: list[Hit] = []
    for name in deny.names:
        start = flat.find(name)
        while start != -1:
            hits.append((first + lines[start], CLASS_NAME))
            start = flat.find(name, start + len(name))
    return hits


def fragment_hits(file: AddedFile, deny: DenyList) -> list[Hit]:
    """A listed session id written as fragments: the file's added text with every character
    that is not a hexadecimal digit removed holds the id's digits in a row."""
    if not deny.session_ids:
        return []
    digits: list[str] = []
    lines: list[int] = []
    for first, text in file.runs:
        line = first
        for char in text:
            if char == "\n":
                line += 1
            elif char in _HEX:
                digits.append(char.lower())
                lines.append(line)
    flat = "".join(digits)
    hits: list[Hit] = []
    for session_id in deny.session_ids:
        start = flat.find(session_id)
        if start != -1:
            hits.append((lines[start], CLASS_LISTED_ID))
    return hits


def judge_file(
    file: AddedFile, tables: Tables, deny: DenyList
) -> tuple[list[Hit], list[Hit]]:
    refused, reported = id_hits(file, tables)
    refused.extend(path_hits(file, tables))
    refused.extend(credential_hits(file, tables))
    named = [hit for first, text in file.runs for hit in name_hits(text, first, deny)]
    refused.extend(named)
    named_lines = {line for line, _ in named}
    refused.extend(
        hit for hit in fragment_hits(file, deny) if hit[0] not in named_lines
    )
    return sorted(set(refused)), sorted(set(reported))


def judge_message(subject: str, body: str, tables: Tables, deny: DenyList) -> list[Hit]:
    """Hits in one message, with the line of the message each is on."""
    hits = [
        (body.count("\n", 0, match.start()) + 1, CLASS_ATTRIBUTION)
        for match in _ATTRIBUTION.finditer(body)
    ]
    allowed = tables.allowed_subjects.get(subject, ())
    for pattern, why in tables.asset_rules:
        if why in tables.confidentiality and why not in allowed:
            hits.extend(
                (body.count("\n", 0, match.start()) + 1, CLASS_SOURCE_PROJECT)
                for match in pattern.finditer(body)
            )
    hits.extend((line + 1, klass) for line, klass in name_hits(body, 0, deny))
    return sorted(set(hits))


def read_deny_list(path: Path) -> DenyList:
    if not path.is_file():
        raise CannotRun(
            f"there is no deny list at {path}, so no consumer name can be checked. Create "
            "it, one name per line, outside the working tree (it is in the clone's git "
            f"folder); {EMPTY_LIST_STATEMENT}. See CONTRIBUTING.md, 'The commit hook'."
        )
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise CannotRun(
            f"the deny list at {path} could not be read: {error}"
        ) from error
    names: list[str] = []
    session_ids: list[str] = []
    for number, raw in enumerate(text.split("\n"), start=1):
        entry = raw.strip()
        if not entry:
            continue
        flat = normalize_entry(entry)
        if not flat:
            raise CannotRun(
                f"line {number} of the deny list at {path} holds no letter or digit, so it "
                "would match every text"
            )
        names.append(flat)
        if is_uuid_shaped(entry):
            session_ids.append(entry.replace("-", "").lower())
    return DenyList(path, tuple(names), tuple(session_ids))


def read_range(
    refs: Sequence[RefLine], git: Git, say_line: Callable[[str], None]
) -> list[str]:
    """The commits of every ref line, each once, oldest first; one range line per ref."""
    commits: dict[str, None] = {}
    for ref in refs:
        found = git.range_of(ref)
        if is_zero(ref.local_sha):
            say_line(f"range {ref.remote_ref}: deleted, nothing to read")
            continue
        before = "new" if is_zero(ref.remote_sha) else ref.remote_sha[:8]
        say_line(
            f"range {ref.local_ref}: {before}..{ref.local_sha[:8]} ({len(found)} commit(s))"
        )
        commits.update(dict.fromkeys(found))
    return list(commits)


def judge_range(
    shas: Sequence[str], git: Git, tables: Tables, deny: DenyList
) -> Reading:
    reading = Reading(commits=list(shas))
    if not shas:
        return reading
    for adds in git.adds_of(shas):
        reading.added_lines += adds.added_lines
        reading.binary_files += adds.binary_files
        for file in adds.files:
            refused, reported = judge_file(file, tables, deny)
            reading.findings.extend(
                Finding(adds.sha, file.path, *hit) for hit in refused
            )
            reading.reported.extend(
                Finding(adds.sha, file.path, *hit) for hit in reported
            )
    for sha, subject, body in git.messages_of(shas):
        reading.findings.extend(
            Finding(sha, "message", line, klass)
            for line, klass in judge_message(subject, body, tables, deny)
        )
    return reading


def run_checks() -> int:
    if sys.stdin.isatty():
        raise CannotRun(
            "standard input is a terminal: git runs this hook with one ref line per "
            "pushed ref on standard input"
        )
    refs = parse_ref_lines(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    git = Git(git_program())
    deny = read_deny_list(git.deny_list_path())
    tables = load_tables()
    if deny.names:
        say(f"deny list: {len(deny.names)} name(s) from {deny.path}")
    else:
        say(f"no consumer names were given: the deny list at {deny.path} is empty")
    say(f"report-only classes: {', '.join(sorted(REPORT_ONLY)) or 'none'}")
    commits = read_range(refs, git, say)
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
        f"read: messages {len(reading.commits)}, added lines {reading.added_lines}, "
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


def main() -> int:
    sys.dont_write_bytecode = True
    say(BANNER)
    try:
        return run_checks()
    except CannotRun as error:
        say(f"COULD NOT RUN: {error}")
    except Exception:
        # A defect in this checker must not read as "found something" (exit 1).
        say(
            f"COULD NOT RUN: unexpected failure in the checker:\n{traceback.format_exc()}"
        )
    say(
        "The check could not finish, so the push is refused: a check that cannot run is "
        f"not a pass. To push anyway: {BYPASS}. To opt out of the hooks: {OPT_OUT}"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
