#!/usr/bin/env python3
"""Check a release-readiness report against its grammar, derive its outcome, and gate
its export.

The contract is references/checker.md, and the report grammar it checks is
references/report-format.md. Every closed vocabulary comes from the file --vocabulary
names, else from the file the report's Release header names in its Vocabulary field (a
one-line path relative to the working directory, the project root; any other value is a
problem in the report, and the shipped file is read), else from vocabulary.json beside
this script. The checker reads the report and never writes to it; it runs no tool and
no git command, because the rows record what the commands returned.

USAGE
-----
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_release_readiness.py" --mode structure <report>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_release_readiness.py" --mode gate --export <export.json> <report>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_release_readiness.py" --mode structure --vocabulary <vocabulary.json> <report>

Structure mode checks the grammar and every structure check, and prints the derived lines
and a provisional outcome; empty follow-up decisions and a pending decision block are
allowed. Gate mode adds the gate checks (every entry decided, the decision block's roles
and versions, the Recheck complete and unchanged, the Outcome set) and, on exit 0 only,
writes the export file. Run it from the project root with paths relative to it: the
export records the report's path relative to the working directory when the report lies
under it, else as given.

Standard output carries the lines checker.md fixes. Standard error carries the scan
surface: which report and vocabulary were read, from where, and how many lines.

EXIT CODES
    0  clean; in gate mode the export is written ("nothing to export" when no entry is
       approved, and the file is still written)
    1  problems, each printed with its line number
    2  cannot measure, which is never a pass (conditions C1 to C13 in checker.md). Exit 2
       takes precedence over exit 1. In gate mode the outcome is printed only on exit 0.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from functools import partial
from pathlib import Path, PureWindowsPath
from typing import NoReturn, cast

VOCABULARY_FILE = "vocabulary.json"
ORIGIN_OPTION = "--vocabulary"
ORIGIN_HEADER = "the Release header"
ORIGIN_SHIPPED = "the file beside the script"
EXIT_CLEAN, EXIT_PROBLEMS, EXIT_CANNOT_MEASURE = 0, 1, 2
MODE_STRUCTURE, MODE_GATE = "structure", "gate"
MODES = (MODE_STRUCTURE, MODE_GATE)
EXPORT_FORMAT = 1
JSON_INDENT = 2

# --- The vocabulary file (checker.md, The vocabulary file) ----------------------------

VALUE_VOCABULARIES = ("destinations", "source_kinds", "version_markers")
# The keys the rules name, the table under The vocabulary file; "every key" is the
# shipped file's keys. A project may add keys in its copy, never remove one of these.
_NAMED = {
    "outcomes": "go go-with-actions no-go not-assessed",
    "criterion_kinds": "criterion trigger",
    "criterion_states": "met not-met unknown",
    "trigger_states": "not-fired fired unknown",
    "unknown_reasons": "pull-failed pull-short control-not-returned beyond-retention "
    "input-not-provided parameter-undefined not-on-candidate tier-not-run",
    "waiver_rules": "not-waivable undefined",
    "change_verdicts": "verified partial not-verified unknown reverted",
    "link_states": "matched weak change-without-item item-without-change",
    "late_states": "before-cut-off after-cut-off exception-confirmed unknown",
    "area_tiers": "touched reached suggested not-found",
    "area_verdicts": "exercised not-exercised unknown",
    "answers": "yes no unknown",
    "bindings": "attested recorded source-only inferred none",
    "read_statuses": "full partial short beyond-retention could-not-read not-opened",
    "result_statuses": "passed failed errored skipped cancelled not-run unknown",
    "skip_reasons": "placeholder environment known-defect quarantined out-of-scope "
    "no-reason",
    "attempt_views": "all final-only totals-only",
    "version_markers": "rev updated hash none",
    "waiver_faults": "incomplete other-candidate expired not-waivable rule-undefined "
    "wrong-approver not-separate net-not-in-place",
    "safety_states": "met not-met unknown not-applicable",
    "signal_states": "raised clear not-evaluated",
    "buckets": "before-release after-release later",
    "recheck_states": "unchanged changed read-failed not-rechecked",
    "id_prefixes": "criterion change area run waiver follow-up source",
    "partial_missing": "build flaky",
    "area_kinds": "step",
    "source_kinds": "query paste",
    "source_uses": "standard profile summary items waivers journeys",
    "control_results": "returned",
    "priorities": "blocker",
    "decisions": "approve decline",
    "recheck_choices": "continue assess-again",
}
NAMED_KEYS = tuple((name, tuple(keys.split())) for name, keys in _NAMED.items())
# Every vocabulary the grammar names: the ones above, and those read from the file alone.
VOCABULARY_NAMES = (
    *_NAMED,
    "destinations",
    "release_decisions",
    "safety_elements",
    "signals",
    "debt_types",
)

# Keys the rules name, used by name below.
UNKNOWN = "unknown"
MET, NOT_MET = "met", "not-met"
FIRED, NOT_FIRED = "fired", "not-fired"
KIND_CRITERION, KIND_TRIGGER = "criterion", "trigger"
# The Kinds the rules name; a Kind a team adds counts as an unknown criterion.
NAMED_KINDS = (KIND_CRITERION, KIND_TRIGGER)
# The states the rules name for each Kind; any other key counts as unknown.
CRITERION_STATES = (MET, NOT_MET, UNKNOWN)
TRIGGER_STATES = (NOT_FIRED, FIRED, UNKNOWN)
WAIVABLE_STATES = (NOT_MET, FIRED, UNKNOWN)
RULE_NOT_WAIVABLE, RULE_UNDEFINED = "not-waivable", "undefined"
VERIFIED, PARTIAL, NOT_VERIFIED, REVERTED = (
    "verified",
    "partial",
    "not-verified",
    "reverted",
)
MATCHED, WEAK, CHANGE_WITHOUT_ITEM = "matched", "weak", "change-without-item"
ITEM_WITHOUT_CHANGE = "item-without-change"
AFTER_CUT_OFF, EXCEPTION_CONFIRMED = "after-cut-off", "exception-confirmed"
MISSING_BUILD, MISSING_FLAKY = "build", "flaky"
STEP = "step"
TOUCHED, REACHED, SUGGESTED, NOT_FOUND = "touched", "reached", "suggested", "not-found"
EXERCISED, NOT_EXERCISED = "exercised", "not-exercised"
YES, NO = "yes", "no"
ATTESTED, RECORDED, SOURCE_ONLY, INFERRED, BINDING_NONE = (
    "attested",
    "recorded",
    "source-only",
    "inferred",
    "none",
)
BOUND = (ATTESTED, RECORDED)
FULL, PARTIAL_READ, SHORT = "full", "partial", "short"
BEYOND, COULD_NOT_READ, NOT_OPENED = "beyond-retention", "could-not-read", "not-opened"
PULL_ONLY_READS = (SHORT, BEYOND)
DOCUMENT_ONLY_READS = (PARTIAL_READ, NOT_OPENED)
NOT_RECHECKED_READS = (COULD_NOT_READ, NOT_OPENED)
# Reads that received nothing: such a run or pull is an unknown, never a failure.
NOTHING_RECEIVED_READS = (BEYOND, COULD_NOT_READ, NOT_OPENED)
PASSED, FAILED, ERRORED, SKIPPED = "passed", "failed", "errored", "skipped"
NO_REASON = "no-reason"
ATTEMPTS_ALL, ATTEMPTS_FINAL, ATTEMPTS_TOTALS = "all", "final-only", "totals-only"
# A run whose attempts are not visible: final statuses only, or totals only.
ATTEMPTS_HIDDEN = (ATTEMPTS_FINAL, ATTEMPTS_TOTALS)
KIND_QUERY, KIND_PASTE = "query", "paste"
NONE_MARKERS_KINDS = (KIND_QUERY, KIND_PASTE)
HASH_MARKER = "hash"
RETURNED = "returned"
USE_STANDARD, USE_PROFILE, USE_SUMMARY = "standard", "profile", "summary"
USE_ITEMS, USE_WAIVERS, USE_JOURNEYS = "items", "waivers", "journeys"
SINGLE_USES = (USE_PROFILE, USE_SUMMARY, USE_ITEMS, USE_WAIVERS, USE_JOURNEYS)
SAFETY_MET, SAFETY_NA = "met", "not-applicable"
RAISED, CLEAR, NOT_EVALUATED = "raised", "clear", "not-evaluated"
DETAIL_STATES = (RAISED, NOT_EVALUATED)
BEFORE_RELEASE, AFTER_RELEASE, LATER = "before-release", "after-release", "later"
BLOCKER = "blocker"
APPROVE, DECLINE = "approve", "decline"
CHANGED, READ_FAILED, NOT_RECHECKED = "changed", "read-failed", "not-rechecked"
RECHECKED_STATES = ("unchanged", CHANGED, READ_FAILED)
ASSESS_AGAIN = "assess-again"
GO, GO_WITH_ACTIONS, NO_GO, NOT_ASSESSED = (
    "go",
    "go-with-actions",
    "no-go",
    "not-assessed",
)
ID_CRITERION, ID_CHANGE, ID_AREA, ID_RUN = "criterion", "change", "area", "run"
ID_WAIVER, ID_FOLLOW_UP, ID_SOURCE = "waiver", "follow-up", "source"
# The Reasons that need no citation (The Evidence cell), each with what the row's Notes
# then name, and what each other Reason cites.
EVIDENCE_FREE_REASONS = {
    "input-not-provided": "it names the missing input",
    "parameter-undefined": "it names the undefined parameter",
    "tier-not-run": "it names the tier that has not run",
}
REASON_CITES = {
    "pull-failed": "a pull read could-not-read",
    "pull-short": "a row read short",
    "control-not-returned": "an S- row of a pull read full whose Control is other than returned",
    "beyond-retention": "a row read beyond-retention",
    "not-on-candidate": "a Runs row bound source-only, inferred or none",
}

# Words of the grammar that are no vocabulary key.
NONE_WORD = "none"
NET, RANGE = "net", "range"
SUBJECT_WORDS = (NET, "standard", "membership")
SUBJECT_STANDARD, SUBJECT_MEMBERSHIP = "standard", "membership"
ITEM_PREFIX = "item:"
NOT_COMPARED, NONE_REGISTERED = "not-compared", "none-registered"
THIS_CANDIDATE = "this-candidate"
SEPARATE = "separate"
ROLE_SEP = " + "

# --- Sections, fields and table headers (report-format.md) ----------------------------

S_RELEASE, S_OUTCOME, S_CRITERIA, S_CHANGES = (
    "Release",
    "Outcome",
    "Criteria",
    "Changes",
)
S_AREAS, S_RANGES, S_ITEMS, S_RUNS = "Areas", "Ranges", "Items", "Runs"
S_SOURCES, S_NOTES, S_WAIVERS = "Sources", "Source notes", "Waivers"
S_SAFETY, S_SIGNALS, S_NOT_CHECKED = "Safety net", "Signals", "Not checked"
S_FOLLOW_UP, S_CORRECTIONS = "Follow-up", "Corrections"
S_RECHECK, S_DECISION = "Recheck", "Decision"
SECTIONS = (
    S_RELEASE,
    S_OUTCOME,
    S_CRITERIA,
    S_CHANGES,
    S_AREAS,
    S_RANGES,
    S_ITEMS,
    S_RUNS,
    S_SOURCES,
    S_NOTES,
    S_WAIVERS,
    S_SAFETY,
    S_SIGNALS,
    S_NOT_CHECKED,
    S_FOLLOW_UP,
    S_CORRECTIONS,
    S_RECHECK,
    S_DECISION,
)
ITEM_SECTIONS = (S_NOTES, S_SAFETY, S_SIGNALS, S_NOT_CHECKED, S_CORRECTIONS)

H_CANDIDATE, H_RELEASE, H_SLUG, H_DATE = "Candidate", "Release", "Slug", "Date"
H_STANDARD, H_PINNED, H_REVISIT = "Standard", "Pinned", "Revisit"
H_CHANGED, H_PROFILE, H_JOURNEYS = "Changed since cut-off", "Profile", "Journeys"
H_CRITERIA = "Criteria declared"
H_DECLARED, H_VOCABULARY = "Follow-ups declared", "Vocabulary"
HEADER_FIELDS = (
    H_CANDIDATE,
    H_RELEASE,
    H_SLUG,
    H_DATE,
    H_STANDARD,
    H_PINNED,
    H_REVISIT,
    H_CHANGED,
    H_PROFILE,
    H_JOURNEYS,
    H_CRITERIA,
    H_DECLARED,
    H_VOCABULARY,
)
F_OUTCOME = "Outcome"
F_SUBJECT, F_GAP, F_ACTION, F_CLOSES = "Subject", "Gap", "Action", "Closes when"
F_DEBT, F_OWNER, F_DESTINATION = "Debt", "Owner", "Destination"
F_DECISION, F_NOTE, F_PRIVATE = "Decision", "Note", "Private note"
ENTRY_FIELDS = (
    F_SUBJECT,
    F_GAP,
    F_ACTION,
    F_CLOSES,
    F_DEBT,
    F_OWNER,
    F_DESTINATION,
    F_DECISION,
    F_NOTE,
    F_PRIVATE,
)
ENTRY_REQUIRED = (F_SUBJECT, F_GAP, F_ACTION, F_CLOSES, F_OWNER, F_DESTINATION)
D_ROLE, D_RECORD, D_DATE = "Role", "Record", "Date"
D_CANDIDATE, D_VERSION, D_CONDITIONS = "Candidate", "Standard version", "Conditions"
DECISION_FIELDS = (
    F_DECISION,
    D_ROLE,
    D_RECORD,
    D_DATE,
    D_CANDIDATE,
    D_VERSION,
    D_CONDITIONS,
)
R_CHECKED, R_CANDIDATE, R_CHOICE = "Checked", "Candidate", "Choice"
RECHECK_FIELDS = (R_CHECKED, R_CANDIDATE, R_CHOICE)

WAIVER_REQUIRED = (
    "Candidate",
    "Reason",
    "Condition",
    "Approver",
    "Record",
    "Date",
    "Expiry",
)
# A placeholder in one of those cells completes nothing, so it reads as empty.
PLACEHOLDERS = ("none", "-", "n/a")
ITEM_NONE, ITEM_NOT_READ, ITEM_NOT_OBTAINED = (
    "none",
    "standard not read",
    "not obtained",
)

# --- Reading the file (test-case-review's rules 1 to 8) -------------------------------

HEADING_RE = re.compile(r"^(#{1,6}) (.*)$")
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
FIELD_RE = re.compile(r"^- \*\*([^*]+?):\*\*(.*)$")
ITEM_RE = re.compile(r"^- (.*)$")
CONTINUATION_RE = re.compile(r"^(?:  |\t)")
DELIMITER_CELL_RE = re.compile(r"^[-:]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?!\d)")
# The common forms a date takes at the start of a Cut-off. Laid out as a full date (year
# first or year last with - or /, or the short form with slashes) with two digits in each of
# its month and day fields, it is a date whatever its numbers, so 2026-13-45 is refused. Any
# other numeric match is a date only when its numbers read as a month and a day, so a version
# such as 2026.12.0 and a tag such as 2026-49-1 are not; eight digits must also start with
# a year from 2000 to 2099, so a build number such as 48210915 is not; a month's name makes
# a date whatever its day.
FULL_DATE_SEPARATORS = ("-", "/")
FULL_DATE_FIELD_DIGITS = 2
YEAR_FIRST_RE = re.compile(r"^(\d{4})([-/.])(\d{1,2})\2(\d{1,2})(?!\d)")
YEAR_LAST_RE = re.compile(r"^(\d{1,2})([-/.])(\d{1,2})\2(\d{4})(?!\d)")
SHORT_SLASHED_RE = re.compile(r"^(\d{1,2})(/)(\d{1,2})/(\d{2})(?!\d)")
COMPACT_DATE_RE = re.compile(r"^20\d{2}(\d{2})(\d{2})(?![0-9A-Fa-f])")
MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
NAMED_DATE_RES = (
    re.compile(rf"^\d{{1,2}}[-/. ]+{MONTH}[-/., ]+\d{{2,4}}(?!\d)", re.IGNORECASE),
    re.compile(
        rf"^{MONTH}[-/. ]+\d{{1,2}}(?:st|nd|rd|th)?,?[-/. ]+\d{{2,4}}(?!\d)",
        re.IGNORECASE,
    ),
    re.compile(rf"^\d{{4}}[-/. ]+{MONTH}[-/. ]+\d{{1,2}}(?!\d)", re.IGNORECASE),
)
MONTHS_IN_A_YEAR, LONGEST_MONTH = 12, 31
DIGITS_RE = re.compile(r"^\d+$")
WHITESPACE_RE = re.compile(r"\s")
COUNT_RE = re.compile(r"^(\d+) of (\d+|none)$")
ATTEMPTS_RE = re.compile(r"^all, flaky (\d+)$")
COUNT_PART_RE = re.compile(r"^(\S+) (\d+)$")
NO_REASON_PART_RE = re.compile(r"^(\S+) (\d+) \(in area (\d+)\)$")
HASH_VALUE_RE = re.compile(r"^[0-9a-f]{12}$")
RULE_RE = re.compile(r"^by (.+?)(?:;\s*(separate))?$")
NUMBER = r"[1-9]\d*"
COMMENT_OPEN, COMMENT_CLOSE = "<!--", "-->"
SECTION_LEVEL, ENTRY_LEVEL = 2, 3
MAX_FENCE_INDENT = 3
SNIPPET_LENGTH = 60
BLOCK_FIELD, BLOCK_ITEM, BLOCK_STRAY, BLOCK_HEADING = (
    "field",
    "item",
    "stray",
    "heading",
)
STRAY_FENCE = "a fenced block"
HOME_PREFIX = "~"


class InvocationError(Exception):
    """The command line is wrong: cannot-measure condition C1."""


@dataclass(frozen=True)
class Vocabulary:
    """The closed vocabularies, read from the vocabulary file."""

    keys: dict[str, tuple[str, ...]]
    takes_value: dict[str, dict[str, bool]]
    actions: dict[str, str]
    pull: dict[str, bool]
    prefixes: dict[str, str]


def _entry_errors(name: str, index: int, entry: object, seen: set[str]) -> list[str]:
    if not isinstance(entry, dict):
        return [f"{name}[{index}] is not an object"]
    entry = cast("dict[str, object]", entry)
    key = entry.get("key")
    if not isinstance(key, str) or not key:
        return [f"{name}[{index}] has no string key"]
    errors: list[str] = []
    if key in seen:
        errors.append(f"{name} holds the key {key!r} twice")
    seen.add(key)
    action = entry.get("action")
    if name == "unknown_reasons" and not (isinstance(action, str) and action):
        errors.append(f"unknown_reasons {key!r}: no action that is a string, not empty")
    if name == "source_uses" and not isinstance(entry.get("pull"), bool):
        errors.append(f"source_uses {key!r}: pull is not a boolean")
    if name in VALUE_VOCABULARIES and not isinstance(entry.get("takes_value"), bool):
        errors.append(f"{name} {key!r}: takes_value is not a boolean")
    prefix = entry.get("prefix")
    if name == "id_prefixes" and not (isinstance(prefix, str) and prefix):
        errors.append(f"id_prefixes {key!r}: no string prefix")
    return errors


def load_vocabulary(path: Path) -> tuple[Vocabulary | None, list[str]]:
    """Read and validate the vocabulary file; any error is condition C3."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, [f"{path} could not be read as JSON ({exc.__class__.__name__})"]
    vocabularies = (
        cast("dict[str, object]", raw).get("vocabularies")
        if isinstance(raw, dict)
        else None
    )
    if not isinstance(vocabularies, dict):
        return None, [f"{path} has no 'vocabularies' object"]
    errors: list[str] = []
    for name in VOCABULARY_NAMES:
        entries = cast("dict[str, object]", vocabularies).get(name)
        if not isinstance(entries, list) or not entries:
            errors.append(f"the vocabulary {name!r} is missing or empty")
            continue
        entries = cast("list[object]", entries)
        seen: set[str] = set()
        for index, entry in enumerate(entries):
            errors.extend(_entry_errors(name, index, entry, seen))
    if errors:
        return None, errors
    lists: dict[str, list[dict[str, object]]] = {
        n: vocabularies[n] for n in VOCABULARY_NAMES
    }
    keys = {n: tuple(str(e["key"]) for e in lists[n]) for n in VOCABULARY_NAMES}
    missing = [
        f"{name} lacks the key {key!r}, which a rule names"
        for name, named in NAMED_KEYS
        for key in named
        if key not in keys[name]
    ]
    if missing:
        return None, missing
    return Vocabulary(
        keys=keys,
        takes_value={
            n: {str(e["key"]): bool(e["takes_value"]) for e in lists[n]}
            for n in VALUE_VOCABULARIES
        },
        actions={str(e["key"]): str(e["action"]) for e in lists["unknown_reasons"]},
        pull={str(e["key"]): bool(e["pull"]) for e in lists["source_uses"]},
        prefixes={str(e["key"]): str(e["prefix"]) for e in lists["id_prefixes"]},
    ), []


@dataclass(frozen=True)
class Line:
    number: int
    text: str
    fence: int  # 0 outside a fence, else the ordinal of the fence it belongs to
    raw: str = ""  # the line as written, before its comments are removed


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    line: int


@dataclass
class Section:
    name: str
    line: int
    body: list[Line]


@dataclass(frozen=True)
class Block:
    kind: str
    line: int
    name: str
    value: str


@dataclass
class _OpenBlock:
    kind: str
    line: int
    name: str
    parts: list[str]


def read_report(path: Path) -> tuple[list[str] | None, str]:
    """Read the report as UTF-8, ignoring a byte-order mark; failure is condition C2."""
    try:
        if not path.is_file():
            return None, f"{path} is missing or is not a file"
        text = path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        return None, f"{path} could not be read ({exc.__class__.__name__})"
    except UnicodeDecodeError:
        return None, f"{path} is not UTF-8"
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines, ""


def _closes_fence(text: str, fence: tuple[str, int]) -> bool:
    """At most three spaces, the fence character as often or more, then trailing spaces."""
    body = text.rstrip(" ")
    stripped = body.lstrip(" ")
    if not stripped or len(body) - len(stripped) > MAX_FENCE_INDENT:
        return False
    return set(stripped) == {fence[0]} and len(stripped) >= fence[1]


def _strip_comments(text: str, in_comment: bool) -> tuple[str, bool]:
    pieces: list[str] = []
    position = 0
    while True:
        if in_comment:
            end = text.find(COMMENT_CLOSE, position)
            if end < 0:
                return "".join(pieces), True
            position = end + len(COMMENT_CLOSE)
            in_comment = False
        start = text.find(COMMENT_OPEN, position)
        if start < 0:
            pieces.append(text[position:])
            return "".join(pieces), False
        pieces.append(text[position:start])
        position = start + len(COMMENT_OPEN)
        in_comment = True


def scan_lines(raw_lines: list[str]) -> list[Line]:
    """Mark fenced lines and remove comments outside fences, keeping line numbers."""
    lines: list[Line] = []
    fence: tuple[str, int] | None = None
    ordinal = 0
    in_comment = False
    for number, raw in enumerate(raw_lines, start=1):
        if fence is not None:
            if _closes_fence(raw, fence):
                fence = None
            lines.append(Line(number, raw, ordinal))
            continue
        match = None if in_comment else FENCE_OPEN_RE.match(raw)
        if match is not None:
            fence = (match.group(1)[0], len(match.group(1)))
            ordinal += 1
            lines.append(Line(number, raw, ordinal))
            continue
        text, in_comment = _strip_comments(raw, in_comment)
        lines.append(Line(number, text, 0, raw))
    return lines


def heading_of(line: Line) -> Heading | None:
    """An ATX heading in the first column; fenced lines are never headings."""
    if line.fence:
        return None
    match = HEADING_RE.match(line.text)
    if match is None:
        return None
    return Heading(len(match.group(1)), match.group(2).strip(), line.number)


def split_sections(lines: list[Line]) -> list[Section]:
    """A level-2 heading opens a section; the next level-1 or level-2 heading ends it."""
    sections: list[Section] = []
    current: Section | None = None
    for line in lines:
        heading = heading_of(line)
        if heading is not None and heading.level <= SECTION_LEVEL:
            current = None
            if heading.level == SECTION_LEVEL:
                current = Section(heading.text, line.number, [])
                sections.append(current)
            continue
        if current is not None:
            current.body.append(line)
    return sections


def _close_block(open_block: _OpenBlock | None, blocks: list[Block]) -> None:
    """Blank lines at the start and the end of a value are dropped."""
    if open_block is None:
        return
    parts = list(open_block.parts)
    while parts and not parts[-1]:
        parts.pop()
    while parts and not parts[0]:
        parts.pop(0)
    blocks.append(
        Block(open_block.kind, open_block.line, open_block.name, "\n".join(parts))
    )


def _start_block(line: Line) -> _OpenBlock | Block:
    match = FIELD_RE.match(line.text)
    if match is not None:
        name, first = match.group(1).strip(), match.group(2).strip()
        return _OpenBlock(BLOCK_FIELD, line.number, name, [first])
    match = ITEM_RE.match(line.text)
    if match is not None:
        return _OpenBlock(BLOCK_ITEM, line.number, "", [match.group(1).strip()])
    kind = BLOCK_HEADING if heading_of(line) is not None else BLOCK_STRAY
    return Block(kind, line.number, "", line.text.strip())


def split_blocks(body: list[Line]) -> list[Block]:
    """Fields and list items with their continuation lines; any other line is a stray.

    A value continues on lines that are blank or indented by two spaces or a tab. A
    fence opened on such a line belongs to the value; any other fence is one stray block.
    """
    blocks: list[Block] = []
    current: _OpenBlock | None = None
    joined_fence = 0
    seen_fences: set[int] = set()
    for line in body:
        if line.fence:
            if current is not None and line.fence == joined_fence:
                current.parts.append(line.text.strip())
            elif line.fence not in seen_fences:
                seen_fences.add(line.fence)
                if current is not None and CONTINUATION_RE.match(line.text):
                    joined_fence = line.fence
                    current.parts.append(line.text.strip())
                else:
                    _close_block(current, blocks)
                    current = None
                    blocks.append(Block(BLOCK_STRAY, line.number, "", STRAY_FENCE))
            continue
        if not line.text.strip():
            if current is not None:
                current.parts.append("")
            continue
        if current is not None and CONTINUATION_RE.match(line.text):
            current.parts.append(line.text.strip())
            continue
        _close_block(current, blocks)
        started = _start_block(line)
        current = started if isinstance(started, _OpenBlock) else None
        if isinstance(started, Block):
            blocks.append(started)
    _close_block(current, blocks)
    return blocks


def as_item(block: Block) -> Block:
    """A field-shaped line read as a list item: its text is '<Name>: <value>'."""
    if block.kind != BLOCK_FIELD:
        return block
    text = f"{block.name}: {block.value}" if block.value else f"{block.name}:"
    return Block(BLOCK_ITEM, block.line, "", text)


def split_cells(text: str) -> list[str]:
    """Cells split at every pipe not preceded by a backslash; the empty cells before the
    first pipe and after the last are dropped, each cell is trimmed, and an escaped pipe
    becomes a pipe."""
    pieces = re.split(r"(?<!\\)\|", text)
    if pieces and not pieces[0].strip():
        pieces = pieces[1:]
    if pieces and not pieces[-1].strip():
        pieces = pieces[:-1]
    return [piece.strip().replace("\\|", "|") for piece in pieces]


def header_of(row: str) -> tuple[str, ...]:
    """A table's header cells, written as the grammar's Markdown header row."""
    return tuple(split_cells(row))


CRITERIA_HEADER = header_of(
    "| Id | Kind | Criterion | Waiver rule | State | Reason | Waiver | Evidence | Notes |"
)
CHANGES_HEADER = header_of(
    "| Id | Change | Item | Link | Late | Verdict | Missing | Reason | Evidence | Notes |"
)
AREAS_HEADER = header_of(
    "| Id | Area | Kind | Tier | Declared | Verdict | Reason | Changes | Evidence | Notes |"
)
RANGES_HEADER = header_of("| Repository | Base | Head | Cut-off | Changes |")
ITEMS_HEADER = header_of("| Item | Notes |")
RUNS_HEADER = header_of(
    "| Id | Run | Tier | Build | Binding | Environment | Read | Count | Results | Skips "
    "| Attempts | Notes |"
)
SOURCES_HEADER = header_of(
    "| Id | Reference | Use | Version read | Read | Count | Control | Notes |"
)
WAIVERS_HEADER = header_of(
    "| Id | Covers | Candidate | Reason | Condition | Approver | Record | Same person "
    "| Relies on net | Date | Expiry |"
)


def valid_date(text: str) -> date | None:
    if not DATE_RE.match(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def leading_date(text: str) -> date | None:
    match = DATE_PREFIX_RE.match(text)
    return valid_date(match.group(1)) if match else None


def could_be_month_and_day(month: int, day: int) -> bool:
    return 1 <= month <= MONTHS_IN_A_YEAR and 1 <= day <= LONGEST_MONTH


def laid_out_as_a_full_date(separator: str, one: str, two: str) -> bool:
    """Written with - or / and two digits in each of the two short fields."""
    return (
        separator in FULL_DATE_SEPARATORS
        and len(one) == FULL_DATE_FIELD_DIGITS
        and len(two) == FULL_DATE_FIELD_DIGITS
    )


def starts_with_a_date(text: str) -> bool:
    """A value that starts with a date in a common form: year first, year last, the short
    form with slashes, eight digits that start with a year from 2000 to 2099, or a month's
    name. One laid out as a full date with two-digit month and day fields is a date
    whatever its numbers, and one with a month's name whatever its day; any other is a
    date only when its numbers read as a month and a day."""
    first = YEAR_FIRST_RE.match(text)
    if first is not None:
        if laid_out_as_a_full_date(first.group(2), first.group(3), first.group(4)):
            return True
        return could_be_month_and_day(int(first.group(3)), int(first.group(4)))
    last = YEAR_LAST_RE.match(text) or SHORT_SLASHED_RE.match(text)
    if last is not None:
        if laid_out_as_a_full_date(last.group(2), last.group(1), last.group(3)):
            return True
        one, two = int(last.group(1)), int(last.group(3))
        return could_be_month_and_day(one, two) or could_be_month_and_day(two, one)
    compact = COMPACT_DATE_RE.match(text)
    if compact is not None:
        return could_be_month_and_day(int(compact.group(1)), int(compact.group(2)))
    return any(pattern.match(text) for pattern in NAMED_DATE_RES)


def reads_unknown(text: str) -> bool:
    """unknown or none in any letter case: in Base, Head and Cut-off it reads as
    unknown, and in Environment as no environment recorded."""
    return text.casefold() in (UNKNOWN, NONE_WORD)


def is_relative_path(text: str) -> bool:
    """One line, not empty, and no drive, root or home prefix in either path style."""
    return (
        bool(text)
        and "\n" not in text
        and not PureWindowsPath(text).anchor
        and not text.startswith(HOME_PREFIX)
    )


def snippet(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= SNIPPET_LENGTH else flat[: SNIPPET_LENGTH - 3] + "..."


def flatten(value: str) -> str:
    """A value's lines joined with one space, as a printed line holds it."""
    return " ".join(part for part in value.split("\n") if part)


def spaced(text: str) -> str:
    """Every run of whitespace as one space, the ends trimmed."""
    return " ".join(text.split())


def role_key(text: str) -> str:
    """A role as compared: case ignored, every run of whitespace one space."""
    return spaced(text).casefold()


def spoken(key: str) -> str:
    """A key as a printed line names it: its hyphens as spaces."""
    return key.replace("-", " ")


def entries_of(text: str, separator: str) -> list[str]:
    """A value made of entries, each trimmed, the empty ones dropped."""
    return [part.strip() for part in text.split(separator) if part.strip()]


def listed(ids: list[str]) -> str:
    """A count, with its bracketed list only when it is above zero."""
    return f"{len(ids)} ({', '.join(ids)})" if ids else "0"


# --- The parsed report ------------------------------------------------------------


@dataclass
class Ctx:
    """Everything one run's checks share, passed explicitly; never module state."""

    vocabulary: Vocabulary
    gate: bool
    ids: dict[str, re.Pattern[str]]
    entry_like: re.Pattern[str]
    label: re.Pattern[str]  # a no-test label's Record: S-<n>, label on <key>
    problems: list[tuple[int, str, str]] = field(default_factory=list)
    cannot: list[str] = field(default_factory=list)

    def problem(self, line: int, where: str, what: str) -> None:
        self.problems.append((line, where, what))

    def at(self, line: int, where: str) -> Callable[[str], None]:
        """A reporter for one row, field or entry: its line, and its id or section."""
        return partial(self.problem, line, where)

    def cannot_measure(self, condition: str, what: str) -> None:
        self.cannot.append(f"{condition}: {what}")

    def has(self, name: str, key: str) -> bool:
        return key in self.vocabulary.keys[name]

    def keys(self, name: str) -> tuple[str, ...]:
        return self.vocabulary.keys[name]

    def is_id(self, kind: str, text: str) -> bool:
        return self.ids[kind].fullmatch(text) is not None

    def kind_of(self, text: str) -> str | None:
        """The id_prefixes key of the id the text is; None when it is no id."""
        return next((k for k, p in self.ids.items() if p.fullmatch(text)), None)

    def prefix(self, kind: str) -> str:
        return self.vocabulary.prefixes[kind]


def make_ctx(vocabulary: Vocabulary, gate: bool) -> Ctx:
    ids = {
        key: re.compile(re.escape(prefix) + NUMBER)
        for key, prefix in vocabulary.prefixes.items()
    }
    entry_like = re.compile(re.escape(vocabulary.prefixes[ID_FOLLOW_UP]) + r"\d")
    label = re.compile(
        "(" + re.escape(vocabulary.prefixes[ID_SOURCE]) + NUMBER + r"), label on \S+"
    )
    return Ctx(vocabulary, gate, ids, entry_like, label)


@dataclass(frozen=True)
class Row:
    line: int
    cells: dict[str, str]

    def __getitem__(self, name: str) -> str:
        return self.cells.get(name, "")

    @property
    def id(self) -> str:
        return self.cells.get("Id", "")


@dataclass
class Table:
    present: bool = False
    line: int = 0
    has_table: bool = False
    item: str = ""  # the item the section holds in place of a table; "" when none
    rows: list[Row] = field(default_factory=list)


@dataclass
class Entry:
    id: str
    bucket: str
    priority: str
    title: str
    line: int
    fields: dict[str, Block]

    def value(self, name: str) -> str:
        block = self.fields.get(name)
        return block.value if block is not None else ""

    @property
    def subject(self) -> list[str]:
        return entries_of(self.value(F_SUBJECT), ";")


@dataclass
class Recheck:
    line: int
    fields: dict[str, Block]
    items: list[tuple[str, str, int, str]]  # id, state, line, text

    def value(self, name: str) -> str:
        block = self.fields.get(name)
        return block.value if block is not None else ""

    @property
    def candidate(self) -> str:
        return self.value(R_CANDIDATE).split(",", 1)[0].strip()

    def state_of(self, row_id: str) -> str | None:
        return next((s for i, s, _l, _t in self.items if i == row_id), None)


@dataclass
class Report:
    sections: dict[str, Section]
    header: dict[str, Block]
    tables: dict[str, Table]
    item_blocks: dict[str, list[Block]]
    entries: list[Entry]
    outcome: dict[str, Block]
    decision: dict[str, Block]
    recheck: Recheck | None
    index: dict[str, dict[str, Row]] = field(default_factory=dict)

    def h(self, name: str) -> str:
        block = self.header.get(name)
        return block.value if block is not None else ""

    def rows(self, section: str) -> list[Row]:
        return self.tables[section].rows

    def row(self, kind: str | None, row_id: str) -> Row | None:
        return self.index.get(kind or "", {}).get(row_id)

    def use_row(self, use: str) -> Row | None:
        return next((r for r in self.rows(S_SOURCES) if r["Use"] == use), None)

    def range_row(self, repository: str) -> Row | None:
        return next(
            (r for r in self.rows(S_RANGES) if r["Repository"] == repository), None
        )

    def standard_row(self) -> Row | None:
        """The Sources row the header's Standard names, when its Use is standard."""
        row = self.row(ID_SOURCE, self.h(H_STANDARD))
        return row if row is not None and row["Use"] == USE_STANDARD else None

    def item_keys(self) -> list[str]:
        return [r["Item"] for r in self.rows(S_ITEMS)]


TABLE_KINDS = (
    (ID_CRITERION, S_CRITERIA),
    (ID_CHANGE, S_CHANGES),
    (ID_AREA, S_AREAS),
    (ID_RUN, S_RUNS),
    (ID_WAIVER, S_WAIVERS),
    (ID_SOURCE, S_SOURCES),
)


def report_stray(ctx: Ctx, block: Block, where: str, expected: str) -> None:
    if block.kind == BLOCK_HEADING and ctx.entry_like.match(
        block.value.lstrip("#").strip()
    ):
        return  # already cannot-measure condition C6
    shown = f"- {block.value}" if block.kind == BLOCK_ITEM else block.value
    ctx.problem(block.line, where, f"not {expected}: {snippet(shown)}")


def parse_fields(
    ctx: Ctx, section: Section, known: tuple[str, ...], items_allowed: bool = False
) -> tuple[dict[str, Block], list[Block]]:
    """The known fields (first copy of each) and, where allowed, the list items; a
    field line with another name is an item there, and a problem elsewhere."""
    fields: dict[str, Block] = {}
    items: list[Block] = []
    where = section.name
    for block in split_blocks(section.body):
        if block.kind == BLOCK_FIELD and block.name in known:
            if block.name in fields:
                ctx.problem(
                    block.line, where, f"the field {block.name!r} appears twice"
                )
            else:
                fields[block.name] = block
        elif items_allowed and block.kind in (BLOCK_FIELD, BLOCK_ITEM):
            items.append(as_item(block))
        elif block.kind == BLOCK_FIELD:
            ctx.problem(block.line, where, f"unknown field {block.name!r}")
        else:
            expected = (
                "a field line or a list item" if items_allowed else "a field line"
            )
            report_stray(ctx, block, where, expected)
    return fields, items


def parse_items(ctx: Ctx, section: Section) -> list[Block]:
    """List items only; a field line is an item whose text is '<Name>: <value>'."""
    items: list[Block] = []
    for block in split_blocks(section.body):
        if block.kind in (BLOCK_FIELD, BLOCK_ITEM):
            items.append(as_item(block))
        else:
            report_stray(ctx, block, section.name, "a list item")
    return items


def parse_table(
    ctx: Ctx, section: Section | None, header: tuple[str, ...], items: tuple[str, ...]
) -> Table:
    """One table and nothing else, or one item the section allows in its place."""
    if section is None:
        return Table()
    table = Table(present=True, line=section.line)
    where = section.name
    lines: list[Line] = []
    for line in section.body:
        if not line.fence and line.text.startswith("|"):
            lines.append(line)
        elif lines:
            break
    if lines:
        table.has_table = True
        numbers = {line.number for line in lines}
        rest = [line for line in section.body if line.number not in numbers]
        for block in split_blocks(rest):
            report_stray(ctx, block, where, "a row of its table")
        table.rows = table_rows(ctx, lines, header, where)
        return table
    blocks = split_blocks(section.body)
    found = [b for b in blocks if b.kind == BLOCK_ITEM and b.value in items]
    shown = " or ".join(f"- {item}" for item in items)
    if not found:
        ctx.problem(
            section.line,
            where,
            f"holds neither one table nor the single item {shown}"
            if items
            else "holds no table",
        )
    for block in blocks:
        if not found or block is not found[0]:
            report_stray(
                ctx,
                block,
                where,
                "a table row" + (f" or the item {shown}" if items else ""),
            )
    table.item = found[0].value if found else ""
    return table


COMMENT_IN_ROW = (
    "the row holds <!--: a comment opened in a row hides from the checker cells that "
    "a reader still sees"
)


def table_rows(
    ctx: Ctx, lines: list[Line], header: tuple[str, ...], where: str
) -> list[Row]:
    for line in lines:
        # A comment opened in a row would show the checker other cells than a
        # reader sees, so the row is a problem whatever the cells read.
        if COMMENT_OPEN in line.raw:
            ctx.problem(line.number, where, COMMENT_IN_ROW)
    if split_cells(lines[0].text) != list(header):
        ctx.problem(
            lines[0].number, where, "the header cells are not: " + ", ".join(header)
        )
    rest = lines[1:]
    delimiter = split_cells(rest[0].text) if rest else []
    if delimiter and all(DELIMITER_CELL_RE.match(cell) for cell in delimiter):
        rest = rest[1:]
    else:
        ctx.problem(
            lines[0].number, where, "the header is not followed by a delimiter row"
        )
    rows: list[Row] = []
    for line in rest:
        cells = split_cells(line.text)
        if len(cells) != len(header):
            ctx.problem(
                line.number, where, f"a row has {len(cells)} cells, not {len(header)}"
            )
            continue
        rows.append(Row(line.number, dict(zip(header, cells, strict=True))))
    return rows


def parse_entries(ctx: Ctx, section: Section | None) -> list[Entry]:
    """The follow-up entries: a level-3 heading of four parts and its fields (R17)."""
    if section is None:
        return []
    entries: list[Entry] = []
    chunks: list[tuple[Heading, list[Line]]] = []
    for line in section.body:
        heading = heading_of(line)
        if heading is not None:
            chunks.append((heading, []))
        elif chunks:
            chunks[-1][1].append(line)
    for heading, body in chunks:
        parts = [part.strip() for part in heading.text.split("|")]
        parses = (
            heading.level == ENTRY_LEVEL
            and len(parts) == 4
            and ctx.is_id(ID_FOLLOW_UP, parts[0])
            and bool(parts[3])
        )
        if not parses:
            ctx.cannot_measure(
                "C6",
                f"line {heading.line}: the heading {snippet(heading.text)!r} is not "
                f"### {ctx.prefix(ID_FOLLOW_UP)}<n> | <bucket> | <priority> | <title>",
            )
            continue
        entry = Entry(parts[0], parts[1], parts[2], parts[3], heading.line, {})
        last = -1
        for block in split_blocks(body):
            if block.kind != BLOCK_FIELD:
                report_stray(ctx, block, entry.id, "a field line")
            elif block.name not in ENTRY_FIELDS:
                ctx.problem(block.line, entry.id, f"unknown field {block.name!r}")
            elif block.name in entry.fields:
                ctx.problem(
                    block.line, entry.id, f"the field {block.name!r} appears twice"
                )
            else:
                order = ENTRY_FIELDS.index(block.name)
                if order < last:
                    ctx.problem(
                        block.line,
                        entry.id,
                        f"the field {block.name!r} is out of order",
                    )
                last = max(last, order)
                entry.fields[block.name] = block
        entries.append(entry)
    return entries


def parse_report(ctx: Ctx, lines: list[Line]) -> Report:
    sections = split_sections(lines)
    names = [section.name for section in sections]
    if S_RELEASE not in names:
        ctx.cannot_measure("C4", "the section ## Release is missing")
    for name in SECTIONS:
        if names.count(name) > 1:
            ctx.cannot_measure(
                "C7", f"the section ## {name} appears {names.count(name)} times"
            )
        if name not in names and name not in (S_RELEASE, S_RECHECK):
            ctx.problem(0, name, "the required section is missing")
    inside = {line.number for s in sections if s.name == S_FOLLOW_UP for line in s.body}
    for line in lines:
        heading = heading_of(line)
        if (
            heading is not None
            and ctx.entry_like.match(heading.text)
            and line.number not in inside
        ):
            ctx.cannot_measure(
                "C6",
                f"line {line.number}: the entry-like heading {snippet(heading.text)!r} is "
                f"outside ## {S_FOLLOW_UP}",
            )
    found = {s.name: s for s in reversed(sections) if s.name in SECTIONS}
    header: dict[str, Block] = {}
    if S_RELEASE in found:
        header, _items = parse_fields(ctx, found[S_RELEASE], HEADER_FIELDS)
    outcome: dict[str, Block] = {}
    if S_OUTCOME in found:
        outcome, _items = parse_fields(ctx, found[S_OUTCOME], (F_OUTCOME,))
    decision: dict[str, Block] = {}
    if S_DECISION in found:
        decision, _items = parse_fields(ctx, found[S_DECISION], DECISION_FIELDS)
    recheck = None
    if S_RECHECK in found:
        # Reading the file: a field line of another name is an item here, so R20
        # reports it as an item naming no row, never R2 as an unknown field.
        fields, items = parse_fields(ctx, found[S_RECHECK], RECHECK_FIELDS, True)
        parsed: list[tuple[str, str, int, str]] = []
        for item in items:
            text = flatten(item.value)
            row_id, _colon, rest = text.partition(":")
            parsed.append(
                (row_id.strip(), rest.split(",", 1)[0].strip(), item.line, text)
            )
        recheck = Recheck(found[S_RECHECK].line, fields, parsed)
    # Changes and Areas may hold - not obtained while a range is unknown (R5, R6).
    member_items = (ITEM_NONE, ITEM_NOT_OBTAINED)
    tables = {
        S_CRITERIA: parse_table(
            ctx, found.get(S_CRITERIA), CRITERIA_HEADER, (ITEM_NOT_READ,)
        ),
        S_CHANGES: parse_table(ctx, found.get(S_CHANGES), CHANGES_HEADER, member_items),
        S_AREAS: parse_table(ctx, found.get(S_AREAS), AREAS_HEADER, member_items),
        S_RANGES: parse_table(ctx, found.get(S_RANGES), RANGES_HEADER, ()),
        S_ITEMS: parse_table(
            ctx, found.get(S_ITEMS), ITEMS_HEADER, (ITEM_NOT_OBTAINED,)
        ),
        S_RUNS: parse_table(ctx, found.get(S_RUNS), RUNS_HEADER, (ITEM_NONE,)),
        S_SOURCES: parse_table(ctx, found.get(S_SOURCES), SOURCES_HEADER, ()),
        S_WAIVERS: parse_table(ctx, found.get(S_WAIVERS), WAIVERS_HEADER, (ITEM_NONE,)),
    }
    item_blocks = {
        name: parse_items(ctx, found[name]) for name in ITEM_SECTIONS if name in found
    }
    rep = Report(
        found,
        header,
        tables,
        item_blocks,
        parse_entries(ctx, found.get(S_FOLLOW_UP)),
        outcome,
        decision,
        recheck,
    )
    for kind, name in TABLE_KINDS:
        rep.index[kind] = {}
        for row in tables[name].rows:
            rep.index[kind].setdefault(row.id, row)
    return rep


# --- Structure checks R2 to R22 ---------------------------------------------------


def check_entries(
    ctx: Ctx, line: int, where: str, label: str, text: str, separator: str
) -> list[str]:
    """A value made of entries: an empty entry, and one named twice, are problems."""
    if not text.strip():
        return []
    parts = [part.strip() for part in text.split(separator)]
    if not all(parts):
        ctx.problem(line, where, f"{label} holds an empty entry")
    kept = [part for part in parts if part]
    twice = list(dict.fromkeys(part for part in kept if kept.count(part) > 1))
    if twice and separator != ROLE_SEP:
        ctx.problem(line, where, f"{label} names {', '.join(twice)} twice")
    return kept


def check_id(ctx: Ctx, row: Row, kind: str, seen: set[str], where: str) -> None:
    if not ctx.is_id(kind, row.id):
        ctx.problem(row.line, where, f"Id {row.id!r} is not a {ctx.prefix(kind)} id")
    elif row.id in seen:
        ctx.problem(row.line, where, f"the id {row.id} is used twice")
    seen.add(row.id)


def where_of(row: Row, section: str) -> str:
    return row.id or section


def key_problem(ctx: Ctx, row: Row, where: str, cell: str, vocabulary: str) -> bool:
    """A cell that must hold a key of the vocabulary; True when it does."""
    if ctx.has(vocabulary, row[cell]):
        return True
    ctx.problem(row.line, where, f"{cell} {row[cell]!r} is not a {vocabulary} key")
    return False


def require(ctx: Ctx, row: Row, where: str, cell: str, why: str = "") -> None:
    if not row[cell]:
        ctx.problem(row.line, where, f"{cell} is empty" + (f": {why}" if why else ""))


def is_reference(ctx: Ctx, text: str) -> bool:
    """<kind>:<value> as the Sources table writes a reference: a source_kinds key, then a
    colon and a value exactly when the key takes one."""
    kind, colon, value = text.partition(":")
    takes = ctx.vocabulary.takes_value["source_kinds"].get(kind)
    if takes is None:
        return False
    return bool(colon and value) if takes else not colon


def valid_marker(ctx: Ctx, text: str) -> bool:
    """<marker>:<value> with a version_markers key that takes a value; a hash marker is
    12 lowercase hex characters."""
    marker, colon, value = text.partition(":")
    if (
        not colon
        or not value
        or not ctx.vocabulary.takes_value["version_markers"].get(marker)
    ):
        return False
    return marker != HASH_MARKER or HASH_VALUE_RE.match(value) is not None


@dataclass(frozen=True)
class Rule:
    key: str | None  # a waiver_rules key; None for a rule that names roles
    roles: tuple[str, ...]
    separate: bool


def parse_rule(ctx: Ctx, text: str) -> Rule | None:
    """A waiver_rules key, or by and roles joined by ' + ', optionally '; separate'."""
    if ctx.has("waiver_rules", text):
        return Rule(text, (), False)
    match = RULE_RE.match(text)
    if match is None:
        return None
    roles = tuple(role.strip() for role in match.group(1).split(ROLE_SEP))
    if not all(roles) or any("+" in role or ";" in role for role in roles):
        return None
    return Rule(None, roles, match.group(2) is not None)


def criterion_kind(ctx: Ctx, row: Row) -> str:
    """A row whose Kind is not one the rules name counts as a criterion (Structure checks),
    so that every row is counted once under criteria or triggers: a Kind that is not a
    key, and a Kind a team added, which is a key the rules do not read."""
    kind = row["Kind"]
    named = kind in NAMED_KINDS and ctx.has("criterion_kinds", kind)
    return kind if named else KIND_CRITERION


def criterion_state(ctx: Ctx, row: Row) -> str:
    """The State as the derivation reads it: one that is not a key for the row's Kind
    counts as unknown, and so does a key a team added, and so does any State of a Kind a
    team added, so that only met and not-fired pass."""
    trigger = row["Kind"] == KIND_TRIGGER
    states = "trigger_states" if trigger else "criterion_states"
    named = TRIGGER_STATES if trigger else CRITERION_STATES
    state = row["State"]
    valid = (
        criterion_kind(ctx, row) == row["Kind"]
        and ctx.has(states, state)
        and state in named
    )
    return state if valid else UNKNOWN


def verdict_of(ctx: Ctx, row: Row, vocabulary: str) -> str:
    """A change's or an area's Verdict; one that is not a key counts as unknown."""
    return row["Verdict"] if ctx.has(vocabulary, row["Verdict"]) else UNKNOWN


def late_of(ctx: Ctx, row: Row) -> str:
    return row["Late"] if ctx.has("late_states", row["Late"]) else UNKNOWN


def is_query(row: Row) -> bool:
    return row["Reference"].partition(":")[0] == KIND_QUERY


def is_pull(ctx: Ctx, row: Row, kind: str) -> bool | None:
    """A run is a pull; a source is one when its Use is, or when its Reference is a query,
    which returns records whatever its Use says, so its Count and Control are required;
    None for an unknown Use."""
    if kind == ID_RUN or is_query(row):
        return True
    return ctx.vocabulary.pull.get(row["Use"])


@dataclass(frozen=True)
class Count:
    received: int
    declared: int | None  # None: the tool declares no total


def parse_count(text: str) -> Count | None:
    match = COUNT_RE.match(text)
    if match is None:
        return None
    declared = None if match.group(2) == NONE_WORD else int(match.group(2))
    return Count(int(match.group(1)), declared)


def parse_results(ctx: Ctx, text: str) -> dict[str, int] | None:
    """Every result_statuses key once, in the file's order, each with its count."""
    keys = ctx.keys("result_statuses")
    parts = [COUNT_PART_RE.match(part) for part in text.split(", ")]
    if not all(parts) or [m.group(1) for m in parts if m] != list(keys):
        return None
    return {m.group(1): int(m.group(2)) for m in parts if m}


def parse_skips(ctx: Ctx, text: str) -> tuple[dict[str, int], int] | None:
    """none, or every skip_reasons key once with its count, the no-reason count
    followed by (in area <n>): the counts by key, and the in-area count."""
    keys = ctx.keys("skip_reasons")
    if text == NONE_WORD:
        return dict.fromkeys(keys, 0), 0
    counts: dict[str, int] = {}
    in_area = 0
    parts = text.split(", ")
    if len(parts) != len(keys):
        return None
    for key, part in zip(keys, parts, strict=True):
        match = (NO_REASON_PART_RE if key == NO_REASON else COUNT_PART_RE).match(part)
        if match is None or match.group(1) != key:
            return None
        counts[key] = int(match.group(2))
        if key == NO_REASON:
            in_area = int(match.group(3))
    return counts, in_area


def parse_attempts(text: str) -> tuple[str, int | None] | None:
    """all, flaky <n>; or final-only or totals-only, which give no flaky number."""
    if text in ATTEMPTS_HIDDEN:
        return text, None
    match = ATTEMPTS_RE.match(text)
    return (ATTEMPTS_ALL, int(match.group(1))) if match else None


def check_header(ctx: Ctx, rep: Report) -> None:
    """R2: each field of The Release header once, with a valid value."""
    section = rep.sections.get(S_RELEASE)
    if section is None:
        return

    def bad(name: str, why: str) -> None:
        block = rep.header.get(name)
        ctx.problem(block.line if block else section.line, S_RELEASE, f"{name} {why}")

    # Vocabulary may be left out. C4 judges Follow-ups declared, and not_checked_list says what it
    # means that a report from before Criteria declared has none.
    judged_elsewhere = (H_VOCABULARY, H_DECLARED, H_CRITERIA)
    for name in HEADER_FIELDS:
        if name not in rep.header and name not in judged_elsewhere:
            ctx.problem(section.line, S_RELEASE, f"the field {name!r} is missing")
    value = {name: rep.h(name) for name in HEADER_FIELDS if name in rep.header}
    for name in (H_CANDIDATE, H_SLUG):
        if name in value and (not value[name] or WHITESPACE_RE.search(value[name])):
            bad(name, f"{value[name]!r} is empty or holds whitespace")
    # A run whose Build is none would otherwise read as bound to the candidate.
    if value.get(H_CANDIDATE, "").casefold() == NONE_WORD:
        bad(
            H_CANDIDATE,
            f"{value[H_CANDIDATE]!r} names no build, and a run whose Build is none "
            "would read as bound to it",
        )
    if H_RELEASE in value and not value[H_RELEASE]:
        bad(H_RELEASE, "is empty")
    if H_DATE in value and valid_date(value[H_DATE]) is None:
        bad(H_DATE, f"{value[H_DATE]!r} is not a date, YYYY-MM-DD")
    for name, use, alone in (
        (H_STANDARD, USE_STANDARD, None),
        (H_PROFILE, USE_PROFILE, NONE_WORD),
        (H_JOURNEYS, USE_JOURNEYS, NONE_REGISTERED),
    ):
        if name not in value or value[name] == alone:
            continue
        row = rep.row(ID_SOURCE, value[name])
        if row is None or row["Use"] != use or not ctx.is_id(ID_SOURCE, value[name]):
            bad(name, f"{value[name]!r} names no Sources row whose Use is {use}")
    # Profile none only when the person gave no profile: a profile given is a profile row.
    profile = rep.use_row(USE_PROFILE)
    if value.get(H_PROFILE) == NONE_WORD and profile is not None:
        bad(
            H_PROFILE,
            f"is none, while {profile.id} is a Sources row whose Use is profile",
        )
    pinned = value.get(H_PINNED)
    # Contract reading: Pinned is judged as a Version read is, a hash marker's form too.
    if pinned is not None and pinned != NONE_WORD and not valid_marker(ctx, pinned):
        bad(H_PINNED, f"{pinned!r} is neither none nor <marker>:<value>")
    revisit = value.get(H_REVISIT)
    if revisit is not None and revisit != NONE_WORD and valid_date(revisit) is None:
        bad(H_REVISIT, f"{revisit!r} is neither none nor a date, YYYY-MM-DD")
    changed = value.get(H_CHANGED)
    if changed is not None and changed not in (NONE_WORD, NOT_COMPARED):
        block = rep.header[H_CHANGED]
        ids = check_entries(ctx, block.line, S_RELEASE, H_CHANGED, changed, ",")
        if not ids:
            bad(H_CHANGED, "is empty")
        for criterion in ids:
            if rep.row(ID_CRITERION, criterion) is None:
                bad(H_CHANGED, f"names {criterion!r}, which is no Criteria row")
    vocabulary = value.get(H_VOCABULARY)
    if vocabulary and not is_relative_path(vocabulary):
        bad(
            H_VOCABULARY,
            f"{snippet(vocabulary)!r} is not a path relative to the project root",
        )


def check_evidence(
    ctx: Ctx, rep: Report, row: Row, where: str, section: str, takes: tuple[str, ...]
) -> list[str]:
    """The Evidence cell: entries none twice, each a row of the report the table takes,
    net or range."""
    say = ctx.at(row.line, where)
    evidence = check_entries(ctx, row.line, where, "Evidence", row["Evidence"], ";")
    for entry in evidence:
        kind = ctx.kind_of(entry)
        token = entry if entry in (NET, RANGE) else kind
        if token not in takes:
            say(f"Evidence entry {entry!r} is not one the {section} table takes")
        elif kind is not None and rep.row(kind, entry) is None:
            say(f"Evidence names {entry}, which is no row of the report")
    return evidence


CRITERIA_TAKES = (ID_RUN, ID_SOURCE, ID_CHANGE, ID_AREA, NET, RANGE)
ROW_TAKES = (ID_RUN, ID_SOURCE)


def waiver_criterion(ctx: Ctx, rep: Report, waiver: Row) -> str | None:
    """The Criteria row a waiver's Covers names first, when it is one."""
    covers = entries_of(waiver["Covers"], ";")
    if (
        covers
        and ctx.is_id(ID_CRITERION, covers[0])
        and rep.row(ID_CRITERION, covers[0])
    ):
        return covers[0]
    return None


def check_criteria(ctx: Ctx, rep: Report) -> None:
    """R4: the Criteria table."""
    table = rep.tables[S_CRITERIA]
    standard = rep.standard_row()
    if table.item and standard is not None and standard["Read"] == FULL:
        ctx.problem(
            table.line,
            S_CRITERIA,
            "- standard not read, while the Standard row is read full",
        )
    if table.has_table and not table.rows:
        ctx.problem(table.line, S_CRITERIA, "the table has no row")
    seen: set[str] = set()
    for row in table.rows:
        where = where_of(row, S_CRITERIA)
        say = ctx.at(row.line, where)
        check_id(ctx, row, ID_CRITERION, seen, where)
        if key_problem(ctx, row, where, "Kind", "criterion_kinds"):
            states = (
                "trigger_states" if row["Kind"] == KIND_TRIGGER else "criterion_states"
            )
            key_problem(ctx, row, where, "State", states)
        require(ctx, row, where, "Criterion")
        if parse_rule(ctx, row["Waiver rule"]) is None:
            ctx.problem(
                row.line,
                where,
                f"Waiver rule {row['Waiver rule']!r} is neither a waiver_rules key nor "
                "by and roles joined by ' + ', optionally followed by '; separate'",
            )
        state, reason = row["State"], row["Reason"]
        if state == UNKNOWN:
            key_problem(ctx, row, where, "Reason", "unknown_reasons")
        elif reason:
            say("Reason is set, and the State is not unknown")
        waivers = check_entries(ctx, row.line, where, "Waiver", row["Waiver"], ",")
        if waivers and criterion_state(ctx, row) not in WAIVABLE_STATES:
            say("Waiver is set, and the State is not not-met, fired or unknown")
        for waiver_id in waivers:
            waiver = rep.row(ID_WAIVER, waiver_id)
            if waiver is None or waiver_criterion(ctx, rep, waiver) != row.id:
                say(
                    f"Waiver names {waiver_id}, which is no Waivers row whose Covers names {row.id}"
                )
        evidence = check_evidence(ctx, rep, row, where, S_CRITERIA, CRITERIA_TAKES)
        free = state == UNKNOWN and reason in EVIDENCE_FREE_REASONS
        if not evidence and not free:
            say("Evidence is empty")
        if reason in EVIDENCE_FREE_REASONS:
            require(ctx, row, where, "Notes", EVIDENCE_FREE_REASONS[reason])


def touched_areas_naming(rep: Report, change_id: str) -> list[Row]:
    return [
        area
        for area in rep.rows(S_AREAS)
        if area["Tier"] == TOUCHED and change_id in entries_of(area["Changes"], ";")
    ]


def check_reverted(ctx: Ctx, rep: Report, row: Row, where: str) -> None:
    """A reverted row cites exactly the other row of its pair, itself reverted and
    citing this row."""
    say = ctx.at(row.line, where)
    evidence = check_entries(ctx, row.line, where, "Evidence", row["Evidence"], ";")
    other = rep.row(ID_CHANGE, evidence[0]) if len(evidence) == 1 else None
    if other is None or other.id == row.id:
        say(
            "a reverted change's Evidence is exactly one CH- id: the other row of its pair"
        )
    elif other["Verdict"] != REVERTED or row.id not in entries_of(
        other["Evidence"], ";"
    ):
        say(
            f"{other.id} is not the other row of its pair: reverted and citing {row.id}"
        )


def cited_runs(ctx: Ctx, rep: Report, evidence: list[str]) -> list[Row]:
    return [
        run
        for entry in evidence
        if ctx.is_id(ID_RUN, entry) and (run := rep.row(ID_RUN, entry)) is not None
    ]


def flaky_count(run: Row) -> int | None:
    attempts = parse_attempts(run["Attempts"])
    return attempts[1] if attempts else None


def result_count(ctx: Ctx, run: Row, *statuses: str) -> int:
    """The sum of a run's Results for the statuses; 0 when its Results cannot be read."""
    results = parse_results(ctx, run["Results"]) or {}
    return sum(results.get(status, 0) for status in statuses)


def shows_flaky(ctx: Ctx, runs: list[Row]) -> bool:
    """Missing flaky's evidence among the cited runs: one that counts the case in its
    flaky number; or, when the run with the first failure shows final statuses only, that
    run with a failed or errored result beside another run on its Build that passed, the
    rerun its tool stored as another run. The counts are all the checker can read."""
    if any((flaky_count(r) or 0) >= 1 for r in runs):
        return True
    return any(
        r["Attempts"] == ATTEMPTS_FINAL
        and result_count(ctx, r, FAILED, ERRORED) > 0
        and any(
            other.id != r.id
            and other["Build"] == r["Build"]
            and result_count(ctx, other, PASSED) > 0
            for other in runs
        )
        for r in runs
    )


def check_change_item(ctx: Ctx, rep: Report, row: Row, where: str) -> None:
    """The Item cell, and the Link against the Items table."""
    say = ctx.at(row.line, where)
    keys: list[str] = []
    if row["Item"] != NONE_WORD:
        keys = check_entries(ctx, row.line, where, "Item", row["Item"], ",")
        if not keys:
            say("Item is empty: none, or the keys the change carries")
        for key in keys:
            if WHITESPACE_RE.search(key):
                say(f"the Item key {key!r} holds whitespace")
    link = row["Link"]
    if not ctx.has("link_states", link) or link == ITEM_WITHOUT_CHANGE:
        say(f"Link {link!r} is not a link_states key a change takes")
        return
    items = set(rep.item_keys())
    in_items = [key for key in keys if key in items]
    # The Changes rules (report-format.md): matched needs at least one key, each a row of
    # the Items table; weak needs at least one key.
    if link == MATCHED and (not keys or len(in_items) != len(keys)):
        say("matched needs at least one key in Item, each a row of the Items table")
    elif link == WEAK and not keys:
        say("weak needs at least one key in Item")
    elif link == CHANGE_WITHOUT_ITEM and in_items:
        say(
            "change-without-item needs none, or keys none of which is a row of the Items table"
        )


def base_or_head_unknown(row: Row) -> bool:
    """A Ranges row's Base or Head reads unknown, in any letter case."""
    return reads_unknown(row["Base"]) or reads_unknown(row["Head"])


def range_unknown(rep: Report) -> bool:
    """A Ranges row's Base or Head is unknown, so the range's members are not established:
    `- not obtained` is allowed, and no line counts them."""
    return any(base_or_head_unknown(r) for r in rep.rows(S_RANGES))


NOT_OBTAINED_WHILE_KNOWN = (
    "- not obtained, while every Ranges row's Base and Head are known"
)


def check_changes(ctx: Ctx, rep: Report) -> None:
    """R5: the Changes table and its rules across cells."""
    table = rep.tables[S_CHANGES]
    if table.item == ITEM_NONE and any(r["Changes"] != "0" for r in rep.rows(S_RANGES)):
        ctx.problem(
            table.line, S_CHANGES, "- none, while a Ranges row's Changes is not 0"
        )
    if table.item == ITEM_NOT_OBTAINED and not range_unknown(rep):
        ctx.problem(table.line, S_CHANGES, NOT_OBTAINED_WHILE_KNOWN)
    seen: set[str] = set()
    changes: set[str] = set()
    for row in table.rows:
        where = where_of(row, S_CHANGES)
        say = ctx.at(row.line, where)
        check_id(ctx, row, ID_CHANGE, seen, where)
        repository, at, revision = row["Change"].partition("@")
        range_row = rep.range_row(repository)
        if not (at and repository and revision) or WHITESPACE_RE.search(row["Change"]):
            say(f"Change {row['Change']!r} is not <repository>@<revision>")
        elif range_row is None:
            say(f"Change names the repository {repository!r}, which is no Ranges row")
        if row["Change"] in changes:
            say(f"Change {row['Change']!r} appears twice")
        changes.add(row["Change"])
        check_change_item(ctx, rep, row, where)
        late_ok = key_problem(ctx, row, where, "Late", "late_states")
        if (
            late_ok
            and range_row is not None
            and (row["Late"] == UNKNOWN) != reads_unknown(range_row["Cut-off"])
        ):
            say(f"Late is unknown exactly when the Cut-off of {repository} is unknown")
        verdict = row["Verdict"]
        key_problem(ctx, row, where, "Verdict", "change_verdicts")
        missing = check_entries(ctx, row.line, where, "Missing", row["Missing"], ",")
        if verdict == PARTIAL and not missing:
            say("Missing is empty: a partial change names what is missing")
        elif verdict != PARTIAL and missing:
            say("Missing is set, and the Verdict is not partial")
        for key in missing:
            if not ctx.has("partial_missing", key):
                say(f"Missing {key!r} is not a partial_missing key")
        reason = row["Reason"]
        if verdict == UNKNOWN:
            key_problem(ctx, row, where, "Reason", "unknown_reasons")
        elif reason:
            say("Reason is set, and the Verdict is not unknown")
        if verdict == REVERTED:
            check_reverted(ctx, rep, row, where)
        else:
            evidence = check_evidence(ctx, rep, row, where, S_CHANGES, ROW_TAKES)
            needed = verdict in (VERIFIED, PARTIAL) or (
                verdict == UNKNOWN and reason in REASON_CITES
            )
            if needed and not evidence:
                say("Evidence is empty")
            runs = cited_runs(ctx, rep, evidence)
            if MISSING_BUILD in missing and not any(
                r["Binding"] == SOURCE_ONLY for r in runs
            ):
                say("Missing holds build, and no cited RUN- is bound source-only")
            if MISSING_FLAKY in missing and not shows_flaky(ctx, runs):
                say(
                    "Missing holds flaky, and no cited RUN- reads all, flaky 1 or more, "
                    "or is final-only with a failed or errored result beside another "
                    "cited run on its Build that passed"
                )
        if (
            verdict in (PARTIAL, NOT_VERIFIED, UNKNOWN)
            or row["Late"] == EXCEPTION_CONFIRMED
        ):
            require(ctx, row, where, "Notes")
        if row["Late"] == EXCEPTION_CONFIRMED:
            # A late reverted pair can be confirmed too, so the standard's
            # exception class decides it, never the freeze alone.
            if verdict not in (VERIFIED, REVERTED):
                say("exception-confirmed needs the Verdict verified or reverted")
            for area in touched_areas_naming(rep, row.id):
                if area["Verdict"] != EXERCISED:
                    say(
                        f"exception-confirmed needs {area.id}, a touched area that names it, exercised"
                    )


def check_areas(ctx: Ctx, rep: Report) -> None:
    """R6: the Areas table."""
    table = rep.tables[S_AREAS]
    if table.item == ITEM_NONE and rep.tables[S_CHANGES].item != ITEM_NONE:
        ctx.problem(
            table.line,
            S_AREAS,
            "- none, while the Changes section does not hold - none",
        )
    if table.item == ITEM_NOT_OBTAINED and not range_unknown(rep):
        ctx.problem(table.line, S_AREAS, NOT_OBTAINED_WHILE_KNOWN)
    summary_full = any(
        s["Use"] == USE_SUMMARY and s["Read"] == FULL for s in rep.rows(S_SOURCES)
    )
    journeys = ctx.is_id(ID_SOURCE, rep.h(H_JOURNEYS))
    seen: set[str] = set()
    named: set[str] = set()
    for row in table.rows:
        where = where_of(row, S_AREAS)
        say = ctx.at(row.line, where)
        check_id(ctx, row, ID_AREA, seen, where)
        require(ctx, row, where, "Area")
        if (
            key_problem(ctx, row, where, "Kind", "area_kinds")
            and row["Kind"] == STEP
            and not journeys
        ):
            say("Kind step, while the header's Journeys is not an S- id")
        tier, verdict, reason = row["Tier"], row["Verdict"], row["Reason"]
        key_problem(ctx, row, where, "Tier", "area_tiers")
        if key_problem(ctx, row, where, "Declared", "answers"):
            if row["Declared"] == UNKNOWN and summary_full:
                say("Declared unknown, while a summary source is read full")
            if tier == NOT_FOUND and row["Declared"] != YES:
                say(f"a not-found row is declared {row['Declared']}, not yes")
            if tier == SUGGESTED and row["Declared"] == YES:
                say(
                    "a suggested row is declared yes: a declared area that no change "
                    "touches or reaches is a not-found row"
                )
        if tier in (TOUCHED, REACHED):
            key_problem(ctx, row, where, "Verdict", "area_verdicts")
        elif verdict and tier in (SUGGESTED, NOT_FOUND):
            say(f"Verdict is set for a {tier} row")
        if verdict == UNKNOWN:
            key_problem(ctx, row, where, "Reason", "unknown_reasons")
        elif reason:
            say("Reason is set, and the Verdict is not unknown")
        changes = check_entries(ctx, row.line, where, "Changes", row["Changes"], ";")
        for change in changes:
            if rep.row(ID_CHANGE, change) is None:
                say(f"Changes names {change!r}, which is no Changes row")
        if tier == NOT_FOUND and changes:
            say("Changes is set for a not-found row")
        elif tier in (TOUCHED, REACHED, SUGGESTED) and not changes:
            say(f"Changes is empty for a {tier} row")
        if tier == TOUCHED:
            named.update(changes)
        evidence = check_evidence(ctx, rep, row, where, S_AREAS, ROW_TAKES)
        needed = verdict == EXERCISED or (verdict == UNKNOWN and reason in REASON_CITES)
        if needed and not evidence:
            say("Evidence is empty")
        if tier == NOT_FOUND or verdict in (NOT_EXERCISED, UNKNOWN):
            require(ctx, row, where, "Notes")
    # Contract reading: with an item in Areas, that item's own rule stands for the changes
    # no touched area names.
    if table.has_table:
        for change in rep.rows(S_CHANGES):
            if change.id not in named:
                ctx.problem(
                    change.line,
                    where_of(change, S_CHANGES),
                    "is named in the Changes of no touched area",
                )


def check_ranges(ctx: Ctx, rep: Report) -> None:
    """R7: the Ranges table."""
    table = rep.tables[S_RANGES]
    if table.has_table and not table.rows:
        ctx.problem(table.line, S_RANGES, "the table has no row")
    seen: set[str] = set()
    for row in table.rows:
        repository = row["Repository"]
        say = ctx.at(row.line, S_RANGES)
        if not repository or WHITESPACE_RE.search(repository) or "@" in repository:
            say(f"Repository {repository!r} is empty or holds whitespace or @")
        elif repository in seen:
            say(f"Repository {repository} appears twice")
        seen.add(repository)
        for cell in ("Base", "Head", "Cut-off"):
            require(ctx, row, S_RANGES, cell)
        if starts_with_a_date(row["Cut-off"]):
            say(
                f"Cut-off {row['Cut-off']!r} starts with a date: record the cut-off revision or tag"
            )
        unknown = base_or_head_unknown(row)
        if row["Changes"] == UNKNOWN:
            if not unknown:
                say("Changes is unknown, while the Base and the Head are known")
        elif not DIGITS_RE.match(row["Changes"]):
            say(f"Changes {row['Changes']!r} is neither digits nor unknown")
        elif unknown:
            say("Changes is a number, while the Base or the Head is unknown")


def items_readable(rep: Report) -> bool:
    source = rep.use_row(USE_ITEMS)
    return source is not None and source["Read"] in (FULL, SHORT, BEYOND)


def check_items(ctx: Ctx, rep: Report) -> None:
    """R8: the Items section."""
    table = rep.tables[S_ITEMS]
    if table.has_table and not items_readable(rep):
        ctx.problem(
            table.line,
            S_ITEMS,
            "a table, while no items source is read full, short or beyond-retention",
        )
    if table.item and items_readable(rep):
        ctx.problem(
            table.line, S_ITEMS, "- not obtained, while the items source is read"
        )
    seen: set[str] = set()
    for row in table.rows:
        item = row["Item"]
        say = ctx.at(row.line, S_ITEMS)
        if not item or WHITESPACE_RE.search(item):
            say(f"Item {item!r} is empty or holds whitespace")
        elif item in seen:
            say(f"Item {item} appears twice")
        seen.add(item)


def check_read_and_count(ctx: Ctx, row: Row, where: str, pull: bool | None) -> None:
    """Reads and counts: the Read a pull or a document takes, and a pull's Count."""
    say = ctx.at(row.line, where)
    read = row["Read"]
    if not key_problem(ctx, row, where, "Read", "read_statuses") or pull is None:
        return
    if (pull and read in DOCUMENT_ONLY_READS) or (not pull and read in PULL_ONLY_READS):
        say(f"Read {read} is not one a {'pull' if pull else 'document'} takes")
    if not pull:
        if row["Count"]:
            say("Count is set for a document")
        return
    count = parse_count(row["Count"])
    if count is None:
        say(f"Count {row['Count']!r} is not <received> of <declared>")
    elif count.declared is not None and count.received > count.declared:
        say(f"Count {row['Count']}: more received than declared")
    elif (
        read == FULL and count.declared is not None and count.received != count.declared
    ):
        say(f"read full, and the count {row['Count']} is not every record declared")


# A pull with no declared total is read full only when its pages reached their end or
# the person confirmed the export whole, its Notes saying which (Reads and counts).
NO_TOTAL_NOTE = (
    "a full read with no declared total says whether its pages reached their end "
    "or the person confirmed it whole"
)


def full_without_total(row: Row) -> bool:
    """A pull read full whose Count is <received> of none."""
    count = parse_count(row["Count"])
    return row["Read"] == FULL and count is not None and count.declared is None


def check_runs(ctx: Ctx, rep: Report) -> None:
    """R9: the Runs table, its reads, counts, results, skips and attempts."""
    candidate = rep.h(H_CANDIDATE)
    seen: set[str] = set()
    runs: set[str] = set()
    for row in rep.rows(S_RUNS):
        where = where_of(row, S_RUNS)
        say = ctx.at(row.line, where)
        check_id(ctx, row, ID_RUN, seen, where)
        if not row["Run"] or WHITESPACE_RE.search(row["Run"]):
            say(f"Run {row['Run']!r} is empty or holds whitespace")
        elif row["Run"] in runs:
            say(f"Run {row['Run']} appears twice")
        runs.add(row["Run"])
        require(ctx, row, where, "Tier")
        require(ctx, row, where, "Environment")
        if not row["Build"] or WHITESPACE_RE.search(row["Build"]):
            say(f"Build {row['Build']!r} is empty or holds whitespace")
        binding = row["Binding"]
        on_candidate = row["Build"] == candidate
        if key_problem(ctx, row, where, "Binding", "bindings"):
            if binding in BOUND and not on_candidate:
                say(
                    "Binding is attested or recorded only when the Build is the Candidate"
                )
            elif binding not in BOUND and binding != BINDING_NONE and on_candidate:
                # A run whose own record contradicts its build is bound none even with
                # the candidate's Build, the contradiction named in its Notes.
                say(
                    f"Binding {binding} with the Build the Candidate: attested or "
                    "recorded, or none where the run's own record contradicts that build"
                )
        check_read_and_count(ctx, row, where, True)
        count = parse_count(row["Count"])
        results = parse_results(ctx, row["Results"])
        if results is None:
            say(
                "Results does not give every result_statuses key once, in the file's order, with its count"
            )
        elif count is not None and sum(results.values()) != count.received:
            say(
                f"Results add up to {sum(results.values())}, not to the received count {count.received}"
            )
        skipped = results[SKIPPED] if results else None
        skips = parse_skips(ctx, row["Skips"])
        if skips is None:
            say("Skips is neither none nor every skip_reasons key once with its count")
        elif row["Skips"] == NONE_WORD and skipped:
            say(f"Skips is none, and the skipped count is {skipped}")
        elif row["Skips"] != NONE_WORD:
            if skipped == 0:
                say("Skips is not none, and the skipped count is 0")
            elif skipped is not None and sum(skips[0].values()) != skipped:
                say(
                    f"Skips add up to {sum(skips[0].values())}, not to the skipped count {skipped}"
                )
            if skips[1] > skips[0][NO_REASON]:
                say("the in-area count is above the no-reason count")
        attempts = parse_attempts(row["Attempts"])
        if attempts is None:
            say(
                f"Attempts {row['Attempts']!r} is neither all, flaky <n>, final-only nor "
                "totals-only"
            )
        elif (
            attempts[1] is not None
            and results is not None
            and attempts[1] > results[FAILED] + results[ERRORED]
        ):
            say(f"flaky {attempts[1]} is above the failed and errored counts together")
        whys: list[str] = []
        if row["Read"] != FULL:
            whys.append("the Read is not full")
        elif full_without_total(row):
            whys.append(NO_TOTAL_NOTE)
        if binding == BINDING_NONE and on_candidate:
            whys.append(
                "Binding none with the Build the Candidate names the contradiction"
            )
        elif binding not in BOUND:
            whys.append("the Binding is neither attested nor recorded")
        if whys:
            require(ctx, row, where, "Notes", "; ".join(whys))


def check_sources(ctx: Ctx, rep: Report) -> None:
    """R10: the Sources table, the counts of each Use, and which rows record no version."""
    table = rep.tables[S_SOURCES]
    if table.has_table and not table.rows:
        ctx.problem(table.line, S_SOURCES, "the table has no row")
    seen: set[str] = set()
    uses: dict[str, int] = {}
    for row in table.rows:
        where = where_of(row, S_SOURCES)
        say = ctx.at(row.line, where)
        check_id(ctx, row, ID_SOURCE, seen, where)
        kind = row["Reference"].partition(":")[0]
        if not is_reference(ctx, row["Reference"]):
            say(f"Reference {snippet(row['Reference'])!r} is not <kind>:<value>")
        if key_problem(ctx, row, where, "Use", "source_uses"):
            uses[row["Use"]] = uses.get(row["Use"], 0) + 1
        version = row["Version read"]
        if (
            version in ctx.keys("version_markers")
            and not ctx.vocabulary.takes_value["version_markers"][version]
        ):
            if (
                kind not in NONE_MARKERS_KINDS
                and row["Read"] not in NOT_RECHECKED_READS
            ):
                say(
                    f"Version read {version} is only for query and paste, or when the Read is could-not-read or not-opened"
                )
        elif not valid_marker(ctx, version):
            say(f"Version read {version!r} is not <marker>:<value>")
        pull = is_pull(ctx, row, ID_SOURCE)
        check_read_and_count(ctx, row, where, pull)
        count = parse_count(row["Count"])
        if pull:
            key_problem(ctx, row, where, "Control", "control_results")
            # returned means the known item is among the records received, so a pull
            # that received none cannot have returned it.
            if row["Control"] == RETURNED and count is not None and count.received == 0:
                say(
                    "Control returned with no record received: returned means the "
                    "known item is among the records received"
                )
        elif pull is False and row["Control"]:
            say("Control is set for a document")
        if row["Read"] != FULL:
            require(ctx, row, where, "Notes", "the Read is not full")
        elif full_without_total(row):
            require(ctx, row, where, "Notes", NO_TOTAL_NOTE)
    if table.present and uses.get(USE_STANDARD, 0) != 1:
        ctx.problem(
            table.line,
            S_SOURCES,
            f"{uses.get(USE_STANDARD, 0)} rows have the Use standard: exactly one is required",
        )
    for use in SINGLE_USES:
        if uses.get(use, 0) > 1:
            ctx.problem(
                table.line,
                S_SOURCES,
                f"{uses[use]} rows have the Use {use}: at most one is allowed",
            )


def check_list_section(ctx: Ctx, rep: Report, name: str) -> list[Block]:
    """List items, at least one, with - none only alone (R11, R15)."""
    section = rep.sections.get(name)
    items = rep.item_blocks.get(name, [])
    if section is None:
        return items
    if not items:
        ctx.problem(section.line, name, "holds no list item")
    if len(items) > 1 and any(item.value == ITEM_NONE for item in items):
        ctx.problem(section.line, name, "- none is not alone")
    return items


def check_source_notes(ctx: Ctx, rep: Report) -> None:
    """R11: - none alone, or items that each start with an S- or RUN- id of the report."""
    for item in check_list_section(ctx, rep, S_NOTES):
        if item.value == ITEM_NONE:
            continue
        head = re.split(r"[^\w-]", item.value, maxsplit=1)[0]
        kind = ctx.kind_of(head)
        if kind not in (ID_SOURCE, ID_RUN) or rep.row(kind, head) is None:
            ctx.problem(
                item.line,
                S_NOTES,
                f"the item does not start with an S- or RUN- id of the report: {snippet(item.value)}",
            )


def waiver_cell(row: Row, name: str) -> str:
    """A Waivers cell as read: a placeholder in a required cell reads as empty."""
    value = row[name]
    if name in WAIVER_REQUIRED and value.casefold() in PLACEHOLDERS:
        return ""
    return value


def record_problems(ctx: Ctx, rep: Report, record: str, scope: list[str]) -> list[str]:
    """R12 on Record: a reference, or a no-test label whose S- id is a
    Sources row and whose Covers names a CH- id, since a label waives a change's row."""
    label = ctx.label.fullmatch(record)
    if label is None:
        if record and not is_reference(ctx, record):
            return [
                f"Record {snippet(record)!r} is neither a reference, <kind>:<value>, nor "
                "a no-test label, S-<n>, label on <key>"
            ]
        return []
    problems: list[str] = []
    if rep.row(ID_SOURCE, label.group(1)) is None:
        problems.append(f"Record names {label.group(1)}, which is no Sources row")
    if not any(ctx.is_id(ID_CHANGE, part) for part in scope):
        problems.append(
            "Record is a no-test label, and Covers names no CH- id: a label waives a "
            "change's row, never a whole criterion"
        )
    return problems


def waiver_form_problems(ctx: Ctx, rep: Report, row: Row) -> list[str]:
    """R12: the forms of a Waivers row's cells; an empty cell is no problem, and a
    placeholder in a required cell reads as empty."""
    problems: list[str] = []
    covers = [part.strip() for part in row["Covers"].split(";")]
    kept = [part for part in covers if part]
    if len(kept) != len(covers) or len(set(kept)) != len(kept):
        problems.append("Covers holds an empty entry or one twice")
    # R12: the form of Covers names "an EC- id of the Criteria table" and the CH- and AR-
    # ids "that criterion's Evidence cites", so a Covers that names others is a form
    # problem; such a waiver cannot be read, and is not valid.
    criterion = waiver_criterion(ctx, rep, row)
    criterion_row = rep.row(ID_CRITERION, criterion or "")
    if criterion_row is None:
        problems.append("Covers does not start with the EC- id of a Criteria row")
    else:
        cited = entries_of(criterion_row["Evidence"], ";")
        for part in kept[1:]:
            if ctx.kind_of(part) not in (ID_CHANGE, ID_AREA) or part not in cited:
                problems.append(
                    f"Covers names {part}, which is no CH- or AR- id the Evidence of {criterion} cites"
                )
    if WHITESPACE_RE.search(waiver_cell(row, "Candidate")):
        problems.append("Candidate holds whitespace")
    approver = waiver_cell(row, "Approver")
    roles = [role.strip() for role in approver.split(ROLE_SEP)]
    if approver and (not all(roles) or any("+" in r or ";" in r for r in roles)):
        problems.append("Approver is not roles joined by ' + '")
    problems.extend(record_problems(ctx, rep, waiver_cell(row, "Record"), kept[1:]))
    if not ctx.has("answers", row["Same person"]):
        problems.append(f"Same person {row['Same person']!r} is not an answers key")
    if row["Relies on net"] not in (YES, NO):
        problems.append(f"Relies on net {row['Relies on net']!r} is neither yes nor no")
    day = waiver_cell(row, "Date")
    if day and valid_date(day) is None:
        problems.append(f"Date {day!r} is not a date, YYYY-MM-DD")
    expiry = waiver_cell(row, "Expiry")
    if expiry and expiry != THIS_CANDIDATE and valid_date(expiry) is None:
        problems.append(f"Expiry {expiry!r} is neither this-candidate nor a date")
    return problems


def check_waivers(ctx: Ctx, rep: Report) -> None:
    """R12: the Waivers table, the forms of its cells only."""
    seen: set[str] = set()
    for row in rep.rows(S_WAIVERS):
        where = where_of(row, S_WAIVERS)
        check_id(ctx, row, ID_WAIVER, seen, where)
        for problem in waiver_form_problems(ctx, rep, row):
            ctx.problem(row.line, where, problem)


def check_keyed_items(
    ctx: Ctx, rep: Report, name: str, keys: str, states: str
) -> dict[str, tuple[str, str]]:
    """R13, R14: exactly one '- <key>: <state>, <detail>' item per key."""
    section = rep.sections.get(name)
    found: dict[str, tuple[str, str]] = {}
    if section is None:
        return found
    for item in rep.item_blocks.get(name, []):
        text = flatten(item.value)
        key, colon, rest = (part.strip() for part in text.partition(":"))
        state, _comma, detail = (part.strip() for part in rest.partition(","))
        if not colon or not ctx.has(keys, key):
            ctx.problem(
                item.line, name, f"{key!r} is not a {keys} key: {snippet(text)}"
            )
        elif key in found:
            ctx.problem(item.line, name, f"{key} has more than one item")
        else:
            found[key] = (state, detail)
            if not ctx.has(states, state):
                ctx.problem(item.line, name, f"{key}: {state!r} is not a {states} key")
            elif not detail and (name == S_SAFETY or state in DETAIL_STATES):
                ctx.problem(item.line, name, f"{key}: {state} needs a detail")
    for key in ctx.keys(keys):
        if key not in found:
            ctx.problem(section.line, name, f"no item for {key}")
    return found


def check_entry_values(ctx: Ctx, rep: Report) -> None:
    """R16 to R18: the headings, the fields' presence, and their values."""
    seen: set[str] = set()
    items = set(rep.item_keys())
    for entry in rep.entries:
        where, line = entry.id, entry.line
        say = ctx.at(line, where)
        if entry.id in seen:
            say(f"the id {entry.id} is used twice")
        seen.add(entry.id)
        bucket_ok = ctx.has("buckets", entry.bucket)
        if not bucket_ok:
            say(f"the bucket {entry.bucket!r} is not a buckets key")
        if not ctx.has("priorities", entry.priority):
            say(f"the priority {entry.priority!r} is not a priorities key")
        elif bucket_ok and (entry.bucket == BEFORE_RELEASE) != (
            entry.priority == BLOCKER
        ):
            say(
                "the bucket before-release goes with the priority blocker, and blocker with before-release"
            )
        for name in ENTRY_REQUIRED:
            if not entry.value(name):
                say(f"the field {name!r} is missing or empty")
        if F_DECISION not in entry.fields:
            say(
                "the field 'Decision' is missing: it is present as a line, empty until decided"
            )
        if bucket_ok and entry.bucket == LATER and not entry.value(F_DEBT):
            say("the field 'Debt' is missing or empty: a later entry types its debt")
        elif bucket_ok and entry.bucket != LATER and entry.value(F_DEBT):
            say("Debt is allowed only in a later entry")
        subject_block = entry.fields.get(F_SUBJECT)
        subject_line = subject_block.line if subject_block else line
        for part in check_entries(
            ctx, subject_line, where, F_SUBJECT, entry.value(F_SUBJECT), ";"
        ):
            kind = ctx.kind_of(part)
            known = (
                part in SUBJECT_WORDS
                or (part.startswith(ITEM_PREFIX) and part[len(ITEM_PREFIX) :] in items)
                or (
                    kind not in (None, ID_FOLLOW_UP) and rep.row(kind, part) is not None
                )
            )
            if not known:
                ctx.problem(
                    subject_line,
                    where,
                    f"the Subject entry {part!r} names no row of the report",
                )
        debt = entry.value(F_DEBT)
        if debt and not ctx.has("debt_types", debt):
            ctx.problem(
                entry.fields[F_DEBT].line,
                where,
                f"Debt {debt!r} is not a debt_types key",
            )
        destination = entry.value(F_DESTINATION)
        if destination and not valid_destination(ctx, destination):
            ctx.problem(
                entry.fields[F_DESTINATION].line,
                where,
                f"Destination {destination!r} is not <key>:<value> or a key that takes no value",
            )
        decision = entry.value(F_DECISION)
        if decision and not ctx.has("decisions", decision):
            ctx.problem(
                entry.fields[F_DECISION].line,
                where,
                f"Decision {decision!r} is not a decisions key",
            )


def valid_destination(ctx: Ctx, text: str) -> bool:
    key, colon, value = text.partition(":")
    takes = ctx.vocabulary.takes_value["destinations"].get(key)
    if takes is None:
        return False
    return bool(value) and not WHITESPACE_RE.search(value) if takes else not colon


def check_decision(ctx: Ctx, rep: Report) -> None:
    """R19: The Decision."""
    section = rep.sections.get(S_DECISION)
    if section is None:
        return
    fields = rep.decision

    def value(name: str) -> str:
        return fields[name].value if name in fields else ""

    def line(name: str) -> int:
        return fields[name].line if name in fields else section.line

    for name in DECISION_FIELDS:
        if name not in fields:
            ctx.problem(section.line, S_DECISION, f"the field {name!r} is missing")
    decision = value(F_DECISION)
    if decision and not ctx.has("release_decisions", decision):
        ctx.problem(
            line(F_DECISION),
            S_DECISION,
            f"Decision {decision!r} is not a release_decisions key",
        )
    # Contract reading: Date's form is YYYY-MM-DD whenever it is set, not only once the
    # Decision is.
    if value(D_DATE) and valid_date(value(D_DATE)) is None:
        ctx.problem(
            line(D_DATE),
            S_DECISION,
            f"Date {value(D_DATE)!r} is not a date, YYYY-MM-DD",
        )
    if decision:
        for name in (D_RECORD, D_DATE):
            if not value(name):
                ctx.problem(
                    line(name), S_DECISION, f"{name} is empty, and the Decision is set"
                )
    candidate = value(D_CANDIDATE)
    if candidate and candidate != rep.h(H_CANDIDATE):
        ctx.problem(
            line(D_CANDIDATE),
            S_DECISION,
            f"Candidate {candidate!r} is not the header's Candidate {rep.h(H_CANDIDATE)!r}",
        )
    version = value(D_VERSION)
    standard = rep.standard_row()
    if version and (standard is None or version != standard["Version read"]):
        shown = standard["Version read"] if standard is not None else "unknown"
        ctx.problem(
            line(D_VERSION),
            S_DECISION,
            f"Standard version {version!r} is not the Version read of the header's Standard row, {shown!r}",
        )


def recheck_fits(ctx: Ctx, row: Row, kind: str) -> tuple[str, ...] | None:
    """The recheck_states a row's item may take; None when its Read is not a key."""
    if not ctx.has("read_statuses", row["Read"]):
        return None
    paste = kind == ID_SOURCE and row["Reference"].partition(":")[0] == KIND_PASTE
    return (
        (NOT_RECHECKED,)
        if paste or row["Read"] in NOT_RECHECKED_READS
        else RECHECKED_STATES
    )


def check_recheck(ctx: Ctx, rep: Report) -> None:
    """R20: the Recheck, when present. Contract reading: Checked and Candidate are judged
    when set; G3 requires them set."""
    recheck = rep.recheck
    if recheck is None:
        return
    report_date = valid_date(rep.h(H_DATE))
    checked = recheck.value(R_CHECKED)
    if checked:
        day = leading_date(checked)
        if day is None:
            ctx.problem(
                recheck.fields[R_CHECKED].line,
                S_RECHECK,
                f"Checked {checked!r} does not start with a date, YYYY-MM-DD",
            )
        elif report_date is not None and day < report_date:
            ctx.problem(
                recheck.fields[R_CHECKED].line,
                S_RECHECK,
                f"Checked {day} is earlier than the report's Date {report_date}",
            )
    candidate = recheck.candidate
    if recheck.value(R_CANDIDATE) and (
        not ctx.has("recheck_states", candidate) or candidate == NOT_RECHECKED
    ):
        ctx.problem(
            recheck.fields[R_CANDIDATE].line,
            S_RECHECK,
            f"Candidate {candidate!r} is not a recheck_states key other than not-rechecked",
        )
    choice = recheck.value(R_CHOICE)
    if choice and not ctx.has("recheck_choices", choice):
        ctx.problem(
            recheck.fields[R_CHOICE].line,
            S_RECHECK,
            f"Choice {choice!r} is not a recheck_choices key",
        )
    seen: set[str] = set()
    for row_id, state, line, text in recheck.items:
        kind = ctx.kind_of(row_id)
        row = rep.row(kind, row_id) if kind in (ID_SOURCE, ID_RUN) else None
        if row is None or kind is None:
            ctx.problem(
                line,
                S_RECHECK,
                f"the item names no S- or RUN- id of the report: {snippet(text)}",
            )
            continue
        if row_id in seen:
            ctx.problem(line, S_RECHECK, f"{row_id} has more than one item")
            continue
        seen.add(row_id)
        if not ctx.has("recheck_states", state):
            ctx.problem(
                line, S_RECHECK, f"{row_id}: {state!r} is not a recheck_states key"
            )
            continue
        fits = recheck_fits(ctx, row, kind)
        if fits is not None and state not in fits:
            ctx.problem(
                line,
                S_RECHECK,
                f"{row_id} is read {row['Read']}, so its state is {' or '.join(fits)}, not {state}",
            )


# The Verdicts under which a cited CH- or AR- row is admissible evidence, and those that
# make it a gap row of a criterion (Waivers: which ones count).
ADMISSIBLE_VERDICTS = {ID_CHANGE: (VERIFIED, REVERTED), ID_AREA: (EXERCISED,)}
GAP_VERDICTS = {
    ID_CHANGE: ("change_verdicts", (PARTIAL, NOT_VERIFIED, UNKNOWN)),
    ID_AREA: ("area_verdicts", (NOT_EXERCISED, UNKNOWN)),
}
# A gap row shows a failure only through a verdict other than unknown.
FAILING_VERDICTS = {
    kind: tuple(v for v in verdicts if v != UNKNOWN)
    for kind, (_vocabulary, verdicts) in GAP_VERDICTS.items()
}
# The states a cited run must hold a passed result behind, and those it must also show
# a result per case behind.
PASSING = (MET, NOT_FIRED, VERIFIED, EXERCISED)
TRACED = (VERIFIED, EXERCISED)


def why_not_admissible(
    ctx: Ctx,
    rep: Report,
    entry: str,
    safety: dict[str, tuple[str, str]],
    judged: str,
) -> str | None:
    """Why one entry cited by a row whose state is `judged` is not admissible evidence;
    None when it is. Contract reading: an entry that names no row is its table's own
    problem (R4 to R6), not also R21's."""
    kind = ctx.kind_of(entry)
    row = rep.row(kind, entry)
    reasons: list[str] = []
    if entry == NET:
        reasons = net_faults(ctx, safety)
    elif entry == RANGE:
        reasons = range_faults(rep)
    elif row is None:
        return None
    elif kind in (ID_RUN, ID_SOURCE):
        if row["Read"] != FULL:
            reasons.append(f"read {row['Read']}")
        if kind == ID_RUN and row["Binding"] not in BOUND:
            reasons.append(f"bound {row['Binding']}")
        if kind == ID_RUN and (
            not row["Environment"] or reads_unknown(row["Environment"])
        ):
            reasons.append("no environment")
        # A run that passed nothing shows nothing that holds, and totals
        # cannot show which case reached which change or area.
        if kind == ID_RUN and judged in PASSING and result_count(ctx, row, PASSED) == 0:
            reasons.append("no passed result")
        if kind == ID_RUN and judged in TRACED and row["Attempts"] == ATTEMPTS_TOTALS:
            reasons.append(f"attempts {ATTEMPTS_TOTALS}")
        if (
            kind == ID_SOURCE
            and is_pull(ctx, row, kind) is not False
            and row["Control"] != RETURNED
        ):
            reasons.append(f"control {row['Control'] or 'not given'}")
    elif (
        kind in ADMISSIBLE_VERDICTS and row["Verdict"] not in ADMISSIBLE_VERDICTS[kind]
    ):
        reasons.append(row["Verdict"] or "no verdict")
    return f"{entry}: {', '.join(reasons)}" if reasons else None


def net_faults(ctx: Ctx, safety: dict[str, tuple[str, str]]) -> list[str]:
    """Each safety-net element neither met nor not-applicable, with its state."""
    states = {
        e: safety.get(e, ("not given", ""))[0] for e in ctx.keys("safety_elements")
    }
    return [f"{e} {s}" for e, s in states.items() if s not in (SAFETY_MET, SAFETY_NA)]


def range_faults(rep: Report) -> list[str]:
    """What keeps range from showing the freeze held: a Base, Head or Cut-off not recorded,
    no range, or a change after the cut-off. A late change outside the
    exception class fails the freeze, and one inside it not yet confirmed leaves it
    unknown, whichever row cites range."""
    reasons = [
        f"{range_row['Repository']} {cell} unknown"
        for range_row in rep.rows(S_RANGES)
        for cell in ("Base", "Head", "Cut-off")
        if not range_row[cell] or reads_unknown(range_row[cell])
    ]
    if not rep.rows(S_RANGES):
        reasons.append("no range recorded")
    reasons.extend(
        f"{c.id} {AFTER_CUT_OFF}"
        for c in rep.rows(S_CHANGES)
        if c["Late"] == AFTER_CUT_OFF
    )
    return reasons


def why_no_failure(
    ctx: Ctx,
    rep: Report,
    entry: str,
    safety: dict[str, tuple[str, str]],
    runs_cited: bool,
) -> str | None:
    """Why one citation of a not-met or fired row cannot show a failure on the candidate;
    None when it can: a run bound attested or recorded, a pull, either of them read, a
    document read full when the row cites no run, a gap row whose verdict is known, net
    with an element not-met, or range with a change after the cut-off. An unknown never
    shows a failure, a run or pull that received nothing among them, so a row resting only
    on unknowns reads unknown."""
    if entry == NET:
        failing = any(
            safety.get(e, ("", ""))[0] == NOT_MET for e in ctx.keys("safety_elements")
        )
        return None if failing else (", ".join(net_faults(ctx, safety)) or "in place")
    if entry == RANGE:
        late = any(c["Late"] == AFTER_CUT_OFF for c in rep.rows(S_CHANGES))
        return None if late else (", ".join(range_faults(rep)) or "in place")
    kind = ctx.kind_of(entry)
    row = rep.row(kind, entry)
    if row is None or kind is None:
        return None
    if kind in (ID_RUN, ID_SOURCE) and row["Read"] in NOTHING_RECEIVED_READS:
        return f"read {row['Read']}"
    if kind == ID_RUN:
        return None if row["Binding"] in BOUND else f"bound {row['Binding']}"
    if kind == ID_SOURCE:
        if is_pull(ctx, row, kind):
            return None
        # A document read in full can show the failure, but only for a row that
        # cites no run, so another build's run beside it still needs a citation.
        if runs_cited:
            return "not a pull"
        return None if row["Read"] == FULL else f"read {row['Read']}"
    if kind in FAILING_VERDICTS:
        verdict = verdict_of(ctx, row, GAP_VERDICTS[kind][0])
        return None if verdict in FAILING_VERDICTS[kind] else verdict
    return None


def failure_not_shown(
    ctx: Ctx, rep: Report, row: Row, safety: dict[str, tuple[str, str]]
) -> list[str]:
    """Each citation with why it cannot show a failure, when none of them can; empty
    otherwise. Contract reading: an entry that names no row is R4's problem, so it is left
    out here, and a run is cited only when a RUN- entry names a row."""
    cited = [
        e
        for e in entries_of(row["Evidence"], ";")
        if e in (NET, RANGE) or rep.row(ctx.kind_of(e), e) is not None
    ]
    runs_cited = any(ctx.kind_of(e) == ID_RUN for e in cited)
    whys = [(e, why_no_failure(ctx, rep, e, safety, runs_cited)) for e in cited]
    if not cited or any(why is None for _e, why in whys):
        return []
    return [f"{e}: {why}" for e, why in whys]


def check_admissible(ctx: Ctx, rep: Report, safety: dict[str, tuple[str, str]]) -> None:
    """R21: each criterion met, trigger not-fired, change verified and area exercised
    rests only on admissible evidence, and each criterion not-met and trigger fired cites
    a row that could show a failure on the candidate; one problem per row."""
    judged: list[tuple[Row, str, str, bool]] = []
    for row in rep.rows(S_CRITERIA):
        state = criterion_state(ctx, row)
        if state in (MET, NOT_FIRED):
            judged.append((row, where_of(row, S_CRITERIA), state, False))
        elif state in (NOT_MET, FIRED) and (
            off := failure_not_shown(ctx, rep, row, safety)
        ):
            # A failure needs a citation that could show
            # it on the candidate; another build's run, a document beside a run, a
            # passing row or an unknown never does.
            ctx.problem(
                row.line,
                where_of(row, S_CRITERIA),
                f"{state} needs a citation on the candidate: {'; '.join(off)}",
            )
    for section, verdict in ((S_CHANGES, VERIFIED), (S_AREAS, EXERCISED)):
        for row in rep.rows(section):
            if row["Verdict"] == verdict:
                judged.append((row, where_of(row, section), verdict, True))
    for row, where, state, needs_run in judged:
        evidence = entries_of(row["Evidence"], ";")
        parts = [
            why
            for e in evidence
            if (why := why_not_admissible(ctx, rep, e, safety, state))
        ]
        if needs_run and not any(ctx.is_id(ID_RUN, e) for e in evidence):
            parts.append("no run cited")
        if parts:
            ctx.problem(
                row.line,
                where,
                f"{state} needs admissible evidence: {'; '.join(parts)}",
            )


def cites_its_reason(ctx: Ctx, rep: Report, reason: str, entry: str) -> bool:
    kind = ctx.kind_of(entry)
    row = rep.row(kind, entry) if kind in (ID_RUN, ID_SOURCE) else None
    if row is None or kind is None:
        return False
    if reason == "pull-failed":
        return bool(is_pull(ctx, row, kind)) and row["Read"] == COULD_NOT_READ
    if reason == "pull-short":
        return row["Read"] == SHORT
    if reason == "control-not-returned":
        return (
            kind == ID_SOURCE
            and bool(is_pull(ctx, row, kind))
            and row["Read"] == FULL
            and row["Control"] != RETURNED
        )
    if reason == "beyond-retention":
        return row["Read"] == BEYOND
    return kind == ID_RUN and row["Binding"] in (SOURCE_ONLY, INFERRED, BINDING_NONE)


def check_reasons(ctx: Ctx, rep: Report) -> None:
    """R22: each unknown row cites what its Reason requires."""
    for section, cell in (
        (S_CRITERIA, "State"),
        (S_CHANGES, "Verdict"),
        (S_AREAS, "Verdict"),
    ):
        for row in rep.rows(section):
            reason = row["Reason"]
            if row[cell] != UNKNOWN or reason not in REASON_CITES:
                continue
            evidence = entries_of(row["Evidence"], ";")
            if not any(cites_its_reason(ctx, rep, reason, e) for e in evidence):
                ctx.problem(
                    row.line,
                    where_of(row, section),
                    f"the Reason {reason} cites no row it rests on: {REASON_CITES[reason]}",
                )


# --- Waivers, the outcome, R3 and R23 -------------------------------------------------


@dataclass
class WaiverInfo:
    id: str
    line: int
    criterion: str | None
    shown: str  # the criterion as printed: Covers' first entry
    scope: list[str]
    faults: list[tuple[str, str]]
    valid: bool


def computation_date(rep: Report) -> date | None:
    """The Recheck's Checked date when the section is present with a valid date, and
    otherwise the report's Date."""
    if rep.recheck is not None:
        day = leading_date(rep.recheck.value(R_CHECKED))
        if day is not None:
            return day
    return valid_date(rep.h(H_DATE))


def judge_waiver(
    ctx: Ctx,
    rep: Report,
    row: Row,
    today: date | None,
    safety: dict[str, tuple[str, str]],
) -> WaiverInfo:
    """The waiver's faults, in vocabulary order, each with its detail."""
    criterion = waiver_criterion(ctx, rep, row)
    covers = entries_of(row["Covers"], ";")
    cell = partial(waiver_cell, row)
    found: dict[str, str] = {}
    empty = [name for name in WAIVER_REQUIRED if not cell(name)]
    if empty:
        found["incomplete"] = ", ".join(empty)
    if cell("Candidate") and cell("Candidate") != rep.h(H_CANDIDATE):
        found["other-candidate"] = cell("Candidate")
    expiry = valid_date(cell("Expiry"))
    # Waivers: which ones count: with no date of the computation, no expiry is judged.
    if expiry is not None and today is not None and expiry < today:
        found["expired"] = cell("Expiry")
    criterion_row = rep.row(ID_CRITERION, criterion or "")
    if criterion_row is not None:
        # Contract reading: a criterion's rule that cannot be read counts as undefined,
        # and so does a key other than not-waivable, since it names no role.
        rule = parse_rule(ctx, criterion_row["Waiver rule"]) or Rule(
            RULE_UNDEFINED, (), False
        )
        if rule.key not in (None, RULE_NOT_WAIVABLE):
            rule = Rule(RULE_UNDEFINED, (), False)
        if rule.key == RULE_NOT_WAIVABLE:
            found["not-waivable"] = ""
        if rule.key == RULE_UNDEFINED:
            found["rule-undefined"] = ""
        approvers = {role_key(r) for r in entries_of(cell("Approver"), ROLE_SEP)}
        missing = [r for r in rule.roles if role_key(r) not in approvers]
        if cell("Approver") and missing:
            # Contract reading: the missing roles are joined by ", ".
            found["wrong-approver"] = ", ".join(missing)
        if rule.separate and row["Same person"] != NO:
            found["not-separate"] = ""
    if row["Relies on net"] == YES:
        out = [
            e
            for e in ctx.keys("safety_elements")
            if safety.get(e, ("", ""))[0] not in (SAFETY_MET, SAFETY_NA)
        ]
        if out:
            found["net-not-in-place"] = ", ".join(out)
    faults = [(key, found[key]) for key in ctx.keys("waiver_faults") if key in found]
    readable = ctx.is_id(ID_WAIVER, row.id) and not waiver_form_problems(ctx, rep, row)
    return WaiverInfo(
        row.id,
        row.line,
        criterion,
        covers[0] if covers else "",
        [c for c in covers[1:] if ctx.kind_of(c) in (ID_CHANGE, ID_AREA)],
        faults,
        readable and not faults,
    )


def gap_rows(ctx: Ctx, rep: Report, row: Row) -> list[str]:
    """The CH- rows a criterion cites that are partial, not verified or unknown, and the
    AR- rows it cites that are not exercised or unknown."""
    gaps: list[str] = []
    for entry in entries_of(row["Evidence"], ";"):
        kind = ctx.kind_of(entry)
        cited = rep.row(kind, entry)
        if cited is not None and kind in GAP_VERDICTS:
            vocabulary, verdicts = GAP_VERDICTS[kind]
            if verdict_of(ctx, cited, vocabulary) in verdicts:
                gaps.append(entry)
    return gaps


@dataclass
class Waiving:
    """What the waivers do to one Criteria row."""

    named_valid: list[str]  # valid waivers its Waiver cell names that cover it
    waived_by: list[str]  # the waivers that waive it; empty when it is not waived
    outside: list[str]  # its gap rows in the scope of no valid named scoped waiver
    unscoped: list[str]  # what it cites that no scope can name: RUN-, S-, net, range
    free: str = ""  # the Reason of an unknown row that needs no citation


def waiving(ctx: Ctx, rep: Report, row: Row, infos: dict[str, WaiverInfo]) -> Waiving:
    named = [
        w
        for w in entries_of(row["Waiver"], ",")
        if w in infos and infos[w].valid and infos[w].criterion == row.id
    ]
    state = criterion_state(ctx, row)
    if state not in WAIVABLE_STATES or not named:
        return Waiving([], [], [], [])
    whole = [w for w in named if not infos[w].scope]
    scoped = [w for w in named if infos[w].scope]
    # No scope can name a missing input, parameter or tier, so an unknown row
    # whose Reason needs no citation is waived only by a waiver of the whole criterion.
    free = (
        row["Reason"]
        if state == UNKNOWN and row["Reason"] in EVIDENCE_FREE_REASONS
        else ""
    )
    # A scoped waiver never waives a failure it does not name. A row that cites a
    # run, a source, net or range rests on evidence no scope can name, so only a waiver
    # of the whole criterion waives it.
    unscoped = [
        e
        for e in entries_of(row["Evidence"], ";")
        if ctx.kind_of(e) not in (ID_CHANGE, ID_AREA)
    ]
    scope = {s for w in scoped for s in infos[w].scope}
    gaps = gap_rows(ctx, rep, row)
    outside = [g for g in gaps if g not in scope]
    by_scope = bool(scoped) and not free and not unscoped and bool(gaps) and not outside
    # A scoped waiver named beside a whole one waives only when the rule holds for it on
    # its own, so that only a waiver that waives needs an after-release entry (R23).
    waived_by = [w for w in named if w in whole or (by_scope and w in scoped)]
    return Waiving(named, waived_by, outside, unscoped, free)


@dataclass
class Outcome:
    key: str
    detail: str
    header: list[str]
    blocking: list[str]
    unknown: list[str]
    waived: list[tuple[str, list[str]]]
    subjects: list[str]

    @property
    def line(self) -> str:
        return f"{self.key} {self.detail}"


def waived_text(waived: list[tuple[str, list[str]]]) -> str:
    return ", ".join(f"{c} by {' and '.join(ws)}" for c, ws in waived)


def derive_outcome(ctx: Ctx, rep: Report, waivings: dict[int, Waiving]) -> Outcome:
    """The deciding subjects, in their order, and the outcome's key and detail."""
    header: list[str] = []
    parts: list[str] = []
    standard = rep.standard_row()
    if standard is None or standard["Read"] != FULL:
        # Contract reading: with no valid Standard row, the header's value as written.
        shown = (
            standard.id if standard is not None else (rep.h(H_STANDARD) or NONE_WORD)
        )
        header.append(SUBJECT_STANDARD)
        parts.append(f"standard not read in full: {shown}")
    repositories = [
        r["Repository"] for r in rep.rows(S_RANGES) if base_or_head_unknown(r)
    ]
    if repositories:
        header.append(SUBJECT_MEMBERSHIP)
        parts.append("membership not established: " + ", ".join(repositories))
    blocking: list[str] = []
    unknown: list[str] = []
    waived: list[tuple[str, list[str]]] = []
    for row in rep.rows(S_CRITERIA):
        state = criterion_state(ctx, row)
        if waivings[row.line].waived_by:
            waived.append((row.id, waivings[row.line].waived_by))
        elif state in (NOT_MET, FIRED):
            blocking.append(row.id)
        elif state == UNKNOWN:
            unknown.append(row.id)
    tail = [f"waived: {waived_text(waived)}"] if waived else []
    ids_blocking, ids_unknown = ", ".join(blocking), ", ".join(unknown)
    if header:
        key = NOT_ASSESSED
        bits = parts + ([f"not met: {ids_blocking}"] if blocking else [])
        bits += ([f"unknown: {ids_unknown}"] if unknown else []) + tail
    elif blocking:
        key = NO_GO
        verb = "decides" if len(blocking) == 1 else "decide"
        bits = (
            [f"{ids_blocking} {verb}"]
            + ([f"unknown: {ids_unknown}"] if unknown else [])
            + tail
        )
    elif unknown:
        key, bits = NOT_ASSESSED, [f"{ids_unknown} unknown", *tail]
    elif waived:
        key, bits = GO_WITH_ACTIONS, tail
    else:
        key, bits = GO, ["every criterion met, no trigger fired"]
    detail = "(" + "; ".join(bits) + ")"
    return Outcome(
        key, detail, header, blocking, unknown, waived, header + blocking + unknown
    )


def check_outcome(ctx: Ctx, rep: Report, outcome: Outcome) -> None:
    """R3: the field Outcome once, and, when set, the derived outcome."""
    section = rep.sections.get(S_OUTCOME)
    if section is None:
        return
    block = rep.outcome.get(F_OUTCOME)
    if block is None:
        ctx.problem(section.line, S_OUTCOME, "the field 'Outcome' is missing")
    elif block.value and spaced(block.value) != spaced(outcome.line):
        ctx.problem(
            block.line,
            S_OUTCOME,
            f"the Outcome is not the derived outcome: {outcome.line}",
        )


def check_reconciliation(ctx: Ctx, rep: Report, outcome: Outcome) -> None:
    """R23: each deciding subject in exactly one before-release entry, each such entry
    holding exactly one, and each waiver that waives in an after-release entry."""
    section = rep.sections.get(S_FOLLOW_UP)
    line = section.line if section is not None else 0
    before = [e for e in rep.entries if e.bucket == BEFORE_RELEASE]
    for subject in outcome.subjects:
        holders = [e.id for e in before if subject in e.subject]
        if not holders:
            ctx.problem(
                line,
                S_FOLLOW_UP,
                f"{subject} decides the outcome and is in the Subject of no before-release entry",
            )
        elif len(holders) > 1:
            ctx.problem(
                line,
                S_FOLLOW_UP,
                f"{subject} decides the outcome and is in the Subject of {len(holders)} before-release entries: {', '.join(holders)}",
            )
    for entry in before:
        held = [s for s in entry.subject if s in outcome.subjects]
        if len(held) != 1:
            ctx.problem(
                entry.line,
                entry.id,
                f"a before-release entry's Subject holds {len(held)} deciding subjects, not one"
                + (f": {', '.join(held)}" if held else ""),
            )
    after = [e for e in rep.entries if e.bucket == AFTER_RELEASE]
    waivers = {w.id: w for w in rep.rows(S_WAIVERS)}
    for criterion, by in outcome.waived:
        for waiver in by:
            if not any(waiver in e.subject for e in after):
                ctx.problem(
                    waivers[waiver].line,
                    waiver,
                    f"waives {criterion} and is in the Subject of no after-release entry",
                )


# --- Gate checks and the declared-against-parsed conditions ---------------------------


def gate_checks(ctx: Ctx, rep: Report) -> None:
    """G1 to G6."""
    section = rep.sections.get(S_FOLLOW_UP)
    undecided = [e.id for e in rep.entries if not e.value(F_DECISION)]
    if undecided:
        ctx.problem(
            section.line if section else 0,
            S_FOLLOW_UP,
            f"undecided: {', '.join(undecided)}",
        )
    decision = rep.sections.get(S_DECISION)
    for name in (D_ROLE, D_CANDIDATE, D_VERSION):
        block = rep.decision.get(name)
        if block is None or not block.value:
            line = block.line if block else (decision.line if decision else 0)
            ctx.problem(line, S_DECISION, f"{name} is not set")
    recheck = rep.recheck
    if recheck is None:
        ctx.problem(0, S_RECHECK, "the section is required in gate mode")
    else:
        for name in (R_CHECKED, R_CANDIDATE):
            if not recheck.value(name):
                ctx.problem(recheck.line, S_RECHECK, f"{name} is not set")
        named = {row_id for row_id, _s, _l, _t in recheck.items}
        for row in rep.rows(S_SOURCES) + rep.rows(S_RUNS):
            if row.id not in named:
                ctx.problem(recheck.line, S_RECHECK, f"no item for {row.id}")
        states = [("the candidate", recheck.candidate)] + [
            (i, s) for i, s, _l, _t in recheck.items
        ]
        changed = [name for name, state in states if state == CHANGED]
        if changed:
            ctx.problem(
                recheck.line,
                S_RECHECK,
                f"changed: {', '.join(changed)}: read it again, update the report, and write the Recheck again",
            )
        failed = [name for name, state in states if state == READ_FAILED]
        choice = recheck.value(R_CHOICE)
        if failed and not choice:
            ctx.problem(
                recheck.line,
                S_RECHECK,
                f"Choice is not set, and read-failed: {', '.join(failed)}",
            )
        if choice == ASSESS_AGAIN:
            ctx.problem(
                recheck.fields[R_CHOICE].line,
                S_RECHECK,
                "Choice is assess-again: the person chose to read those rows again before export",
            )
    block = rep.outcome.get(F_OUTCOME)
    if block is None or not block.value:
        ctx.problem(block.line if block else 0, S_OUTCOME, "the Outcome is not set")


def check_counts(ctx: Ctx, rep: Report) -> None:
    """C4, C5, C8, C9, C12 and C13: the declared-against-parsed checks."""
    if S_RELEASE in rep.sections:
        declared = rep.h(H_DECLARED)
        if H_DECLARED not in rep.header or not DIGITS_RE.match(declared):
            shown = repr(declared) if H_DECLARED in rep.header else "missing"
            ctx.cannot_measure(
                "C4", f"Follow-ups declared is not a whole number ({shown})"
            )
        elif int(declared) != len(rep.entries):
            ctx.cannot_measure(
                "C5",
                f"Follow-ups declared is {int(declared)} and {len(rep.entries)} entries were parsed",
            )
    if H_CRITERIA in rep.header:
        declared, criteria = rep.h(H_CRITERIA), rep.tables[S_CRITERIA]
        if not DIGITS_RE.match(declared):
            ctx.cannot_measure(
                "C13", f"Criteria declared is not a whole number ({declared!r})"
            )
        elif criteria.has_table and int(declared) != len(criteria.rows):
            ctx.cannot_measure(
                "C13",
                f"Criteria declared is {int(declared)}, and the Criteria table holds "
                f"{len(criteria.rows)} rows: count again in the standard, never in the table",
            )
    ranges, changes = rep.tables[S_RANGES], rep.tables[S_CHANGES]
    if ranges.has_table and (changes.has_table or changes.item):
        for row in ranges.rows:
            if DIGITS_RE.match(row["Changes"]):
                found = sum(
                    1
                    for c in changes.rows
                    if c["Change"].partition("@")[0] == row["Repository"]
                )
                if found != int(row["Changes"]):
                    ctx.cannot_measure(
                        "C8",
                        f"the Ranges row {row['Repository']} declares {int(row['Changes'])} changes, and {found} Changes rows name it",
                    )
    source = rep.use_row(USE_ITEMS)
    count = parse_count(source["Count"]) if source is not None else None
    if source is not None and count is not None and rep.tables[S_ITEMS].has_table:
        rows = len(rep.rows(S_ITEMS))
        if rows != count.received:
            ctx.cannot_measure(
                "C9",
                f"the Items table holds {rows} rows, and {source.id} received {count.received}",
            )
    # The waiver store's rows against its pull, a no-test label being read from
    # another source; - none reads as no row.
    source = rep.use_row(USE_WAIVERS)
    count = parse_count(source["Count"]) if source is not None else None
    waivers = rep.tables[S_WAIVERS]
    if source is not None and count is not None and (waivers.has_table or waivers.item):
        stored = [
            w for w in waivers.rows if not ctx.label.fullmatch(waiver_cell(w, "Record"))
        ]
        if len(stored) != count.received:
            ctx.cannot_measure(
                "C12",
                f"the Waivers table holds {len(stored)} rows other than no-test labels, "
                f"and {source.id} received {count.received}",
            )


# --- The derived lines ----------------------------------------------------------------


def grouped(
    pairs: Iterable[tuple[str, str]], keys: Iterable[str]
) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {key: [] for key in keys}
    for row_id, key in pairs:
        if key in groups:
            groups[key].append(row_id)
    return groups


@dataclass
class Derived:
    """The derivation of one report, shared by the printed lines and the export."""

    today: date | None
    safety: dict[str, tuple[str, str]]
    signals: dict[str, tuple[str, str]]
    waivers: list[WaiverInfo]
    waivings: dict[int, Waiving]
    outcome: Outcome


def standard_line(rep: Report, today: date | None) -> str:
    row = rep.standard_row()
    if row is None:
        return "unknown: the Release header did not name a valid Standard row"
    if row["Read"] != FULL:
        return f"{row.id} not read in full ({row['Read']}): the outcome is not-assessed until it is read"
    version, pinned, revisit = row["Version read"], rep.h(H_PINNED), rep.h(H_REVISIT)
    if pinned in ("", NONE_WORD):
        pin = "no pinned version"
    else:
        pin = (
            "the profile pins it"
            if pinned == version
            else f"the profile pins {pinned}: divergence"
        )
    day = valid_date(revisit)
    if revisit in ("", NONE_WORD):
        when = "no revisit date"
    elif day is not None and today is not None and day < today:
        when = f"revisit {revisit} has passed: a finding for its owner; the standard still applies"
    else:
        when = f"revisit {revisit}"
    changed = rep.h(H_CHANGED)
    if changed == NONE_WORD:
        what = "changed since the cut-off: none"
    elif changed in ("", NOT_COMPARED):
        what = "changed since the cut-off: not compared"
    else:
        what = f"changed since the cut-off: {', '.join(entries_of(changed, ','))}, for the person's ruling"
    return f"{row.id} {version} applies; {pin}; {when}; {what}"


def unknown_groups(ctx: Ctx, rep: Report) -> dict[str, list[str]]:
    pairs = [
        (row.id, row["Reason"])
        for section, cell in (
            (S_CRITERIA, "State"),
            (S_CHANGES, "Verdict"),
            (S_AREAS, "Verdict"),
        )
        for row in rep.rows(section)
        if row[cell] == UNKNOWN
    ]
    return grouped(pairs, ctx.keys("unknown_reasons"))


# A Criteria row the derivation counts as unknown while its State cell is not unknown has
# no Reason to print it under: its State is a key a team added, a State its Kind does not
# take, or its Kind is not one the rules read: no key, or a key a team added. Such rows
# are printed on one line of their own.
STATE_NOT_READ = "state not read"
STATE_NOT_READ_ACTION = (
    "write the row met or not-met, fired or not-fired for a trigger, "
    "or unknown with its reason"
)
KIND_NOT_READ_ACTION = "write criterion or trigger in the Kind column"


def state_not_read(ctx: Ctx, rep: Report) -> tuple[list[str], str]:
    """The Criteria rows that count as unknown while their State cell is not unknown, and
    the action for them. A row whose Kind is not read is put right in its Kind, whatever
    its State says; when the line holds rows of both causes, each action names its own."""
    rows = [
        row
        for row in rep.rows(S_CRITERIA)
        if criterion_state(ctx, row) == UNKNOWN and row["State"] != UNKNOWN
    ]
    kind = [row.id for row in rows if criterion_kind(ctx, row) != row["Kind"]]
    state = [row.id for row in rows if criterion_kind(ctx, row) == row["Kind"]]
    if kind and state:
        action = (
            f"{', '.join(kind)}: {KIND_NOT_READ_ACTION}; "
            f"{', '.join(state)}: {STATE_NOT_READ_ACTION}"
        )
    else:
        action = KIND_NOT_READ_ACTION if kind else STATE_NOT_READ_ACTION
    return [row.id for row in rows], action


def item_classes(rep: Report) -> dict[str, list[str]]:
    """Each Items row with a matched change, weak only, or without a change."""
    classes: dict[str, list[str]] = {MATCHED: [], WEAK: [], NONE_WORD: []}
    changes = rep.rows(S_CHANGES)
    for key in rep.item_keys():
        links = {c["Link"] for c in changes if key in entries_of(c["Item"], ",")}
        classes[
            MATCHED if MATCHED in links else WEAK if WEAK in links else NONE_WORD
        ].append(key)
    return classes


def items_obtained(rep: Report) -> bool:
    return rep.tables[S_ITEMS].has_table


def area_verdicts(ctx: Ctx, rows: list[Row]) -> dict[str, list[str]]:
    return grouped(
        ((r.id, verdict_of(ctx, r, "area_verdicts")) for r in rows),
        ctx.keys("area_verdicts"),
    )


def verdicts_text(groups: dict[str, list[str]]) -> str:
    return ", ".join(f"{spoken(k)} {len(v)}" for k, v in groups.items())


def impact_groups(rep: Report) -> dict[str, list[str]]:
    """The impact line's lists. A declared area a change reaches through a consumer is
    kept apart from one that no change touches or reaches, the sign of a missing change;
    a suggested row is in no list, and R6 refuses one declared yes."""
    rows = [r for r in rep.rows(S_AREAS) if r["Tier"] != SUGGESTED]

    def ids(tier: str, declared: str) -> list[str]:
        return [r.id for r in rows if r["Tier"] == tier and r["Declared"] == declared]

    return {
        "declared_and_touched": ids(TOUCHED, YES),
        "touched_not_declared": ids(TOUCHED, NO),
        "declared_reached": ids(REACHED, YES),
        "declared_not_found": ids(NOT_FOUND, YES),
        "declaration_unknown": [r.id for r in rows if r["Declared"] == UNKNOWN],
    }


def uncited_gaps(ctx: Ctx, rep: Report) -> list[str]:
    """The gap rows no Criteria row cites, in report order: each change partial,
    not verified or unknown, and each touched or reached area not exercised or unknown. A
    reverted change ships nothing, and a suggested or not-found area holds no Verdict."""
    cited = {e for r in rep.rows(S_CRITERIA) for e in entries_of(r["Evidence"], ";")}
    gaps = [
        r.id
        for r in rep.rows(S_CHANGES)
        if verdict_of(ctx, r, "change_verdicts") in GAP_VERDICTS[ID_CHANGE][1]
    ] + [
        r.id
        for r in rep.rows(S_AREAS)
        if r["Tier"] in (TOUCHED, REACHED)
        and verdict_of(ctx, r, "area_verdicts") in GAP_VERDICTS[ID_AREA][1]
    ]
    return [g for g in gaps if g not in cited]


GAPS_LABEL = "gaps no criterion cites (report-only, never move the outcome)"
# While a range is unknown, no line counts its members.
NOT_ESTABLISHED = "not established (range unknown)"


@dataclass
class RunSums:
    bound: list[str]
    received: int
    declared: int | None
    no_total: list[str]
    results: dict[str, int]
    skipped: int
    no_reason: int
    in_area: int
    flaky: int
    flaky_ids: list[str]


def run_sums(ctx: Ctx, rep: Report) -> RunSums:
    """The results, skips and flaky counts summed over the runs bound to the candidate."""
    bound = [r for r in rep.rows(S_RUNS) if r["Binding"] in BOUND]
    sums = RunSums(
        [r.id for r in bound],
        0,
        0,
        [],
        dict.fromkeys(ctx.keys("result_statuses"), 0),
        0,
        0,
        0,
        0,
        [],
    )
    for run in bound:
        count = parse_count(run["Count"])
        if count is not None:
            sums.received += count.received
        if count is None or count.declared is None:
            sums.no_total.append(run.id)
        else:
            sums.declared = (sums.declared or 0) + count.declared
        results = parse_results(ctx, run["Results"]) or {}
        for key, value in results.items():
            sums.results[key] += value
        sums.skipped += results.get(SKIPPED, 0)
        skips = parse_skips(ctx, run["Skips"])
        if skips is not None:
            sums.no_reason += skips[0][NO_REASON]
            sums.in_area += skips[1]
        attempts = parse_attempts(run["Attempts"])
        if attempts is not None and attempts[1] is not None:
            sums.flaky += attempts[1]
            if attempts[1] > 0:
                sums.flaky_ids.append(run.id)
    if sums.no_total:
        sums.declared = None
    return sums


NO_BOUND_RUN = "none (no run is bound to the candidate)"


def follow_up_counts(ctx: Ctx, rep: Report) -> tuple[dict[str, int], dict[str, int]]:
    buckets = {
        b: sum(1 for e in rep.entries if e.bucket == b) for b in ctx.keys("buckets")
    }
    decisions = {
        # Contract reading: a decision that is not a key counts in none of the three.
        "undecided": sum(1 for e in rep.entries if not e.value(F_DECISION)),
        "approved": sum(1 for e in rep.entries if e.value(F_DECISION) == APPROVE),
        "declined": sum(1 for e in rep.entries if e.value(F_DECISION) == DECLINE),
    }
    return buckets, decisions


def still_decides(entry: Entry, outcome: Outcome) -> str | None:
    """The deciding subject a before-release entry holds. Contract reading: one that
    holds several, R23's problem, names them all."""
    if entry.bucket != BEFORE_RELEASE:
        return None
    held = [s for s in entry.subject if s in outcome.subjects]
    return ", ".join(held) if held else None


def decision_line(rep: Report, outcome: Outcome) -> str:
    def value(name: str) -> str:
        block = rep.decision.get(name)
        return block.value if block is not None else ""

    role = value(D_ROLE) or "role not named"
    decision = value(F_DECISION)
    if not decision:
        return f"pending ({role})"
    line = f"{decision} by {role}, record {value(D_RECORD)}, {value(D_DATE)}"
    return line + (
        f"; differs from the outcome {outcome.key}" if decision != outcome.key else ""
    )


READ_HOW = {
    PARTIAL_READ: "read in part",
    BEYOND: "beyond retention",
    COULD_NOT_READ: "could not read",
    NOT_OPENED: "not opened",
}


def read_how(row: Row) -> str:
    if row["Read"] == SHORT:
        count = parse_count(row["Count"])
        if count is not None:
            declared = NONE_WORD if count.declared is None else count.declared
            return f"short, {count.received} of {declared}"
    return READ_HOW.get(row["Read"], spoken(row["Read"]))


def not_checked_list(ctx: Ctx, rep: Report) -> list[str]:
    """The items of Not checked, the number of criteria when the header declares none, then the
    sources and runs not read in full, one item for every run whose attempts are not visible,
    and in gate mode what could not be read again."""
    items = [
        flatten(b.value)
        for b in rep.item_blocks.get(S_NOT_CHECKED, [])
        if b.value != ITEM_NONE
    ]
    if H_CRITERIA not in rep.header and rep.tables[S_CRITERIA].has_table:
        items.append(
            "the number of criteria: the header declares none, so a criterion that is missing "
            "from the table does not show"
        )
    for row in rep.rows(S_SOURCES):
        if row["Read"] != FULL:
            items.append(f"{row.id} ({row['Reference']}): {read_how(row)}")
    for row in rep.rows(S_RUNS):
        if row["Read"] != FULL:
            items.append(f"{row.id} ({row['Run']}): {read_how(row)}")
    hidden = [
        f"{row.id} ({row['Run']})"
        for row in rep.rows(S_RUNS)
        if row["Attempts"] in ATTEMPTS_HIDDEN
    ]
    if hidden:
        items.append(f"{', '.join(hidden)}: attempts not visible")
    recheck = rep.recheck
    if ctx.gate and recheck is not None:
        if recheck.candidate == READ_FAILED:
            items.append(
                f"the candidate ({rep.h(H_CANDIDATE)}): could not be read again before export"
            )
        for row, ref in [(r, r["Reference"]) for r in rep.rows(S_SOURCES)] + [
            (r, r["Run"]) for r in rep.rows(S_RUNS)
        ]:
            if recheck.state_of(row.id) == READ_FAILED:
                items.append(f"{row.id} ({ref}): could not be read again before export")
    return items


def summary_lines(ctx: Ctx, rep: Report, d: Derived, outcome_text: str) -> list[str]:
    """Every line from mode: to not checked:, in the order checker.md fixes."""
    out = [f"mode: {MODE_GATE if ctx.gate else MODE_STRUCTURE}"]
    out.append(f"candidate: {rep.h(H_CANDIDATE)}, release {rep.h(H_RELEASE)}")
    out.append(f"standard: {standard_line(rep, d.today)}")
    out.append(outcome_text)
    criteria = rep.rows(S_CRITERIA)
    if rep.tables[S_CRITERIA].item:
        out.append("criteria: none listed (standard not read)")
    else:
        crits = [r for r in criteria if criterion_kind(ctx, r) == KIND_CRITERION]
        trigs = [r for r in criteria if criterion_kind(ctx, r) == KIND_TRIGGER]
        cs = grouped(
            ((r.id, criterion_state(ctx, r)) for r in crits),
            ctx.keys("criterion_states"),
        )
        ts = grouped(
            ((r.id, criterion_state(ctx, r)) for r in trigs), ctx.keys("trigger_states")
        )
        out.append(
            f"criteria: {len(criteria)} rows; criteria {len(crits)}: met {len(cs[MET])}, not met "
            f"{len(cs[NOT_MET])}, unknown {len(cs[UNKNOWN])}; triggers {len(trigs)}: fired "
            f"{len(ts[FIRED])}, not fired {len(ts[NOT_FIRED])}, unknown {len(ts[UNKNOWN])}"
        )
    unknowns = [(k, v) for k, v in unknown_groups(ctx, rep).items() if v]
    for reason, ids in unknowns:
        out.append(
            f"unknown: {reason} {len(ids)} ({', '.join(ids)}): {ctx.vocabulary.actions[reason]}"
        )
    not_read, action = state_not_read(ctx, rep)
    if not_read:
        out.append(
            f"unknown: {STATE_NOT_READ} {len(not_read)} ({', '.join(not_read)}): {action}"
        )
    if not unknowns and not not_read:
        out.append("unknown: none")
    out.extend(waiver_lines(ctx, rep, d))
    out.extend(change_lines(ctx, rep))
    out.extend(area_lines(ctx, rep))
    out.extend(run_lines(ctx, rep))
    safety = grouped(
        ((k, d.safety[k][0]) for k in ctx.keys("safety_elements") if k in d.safety),
        ctx.keys("safety_states"),
    )
    out.append(
        f"safety net: met {len(safety[SAFETY_MET])}, not met {listed(safety[NOT_MET])}, "
        f"unknown {listed(safety[UNKNOWN])}, not applicable {listed(safety[SAFETY_NA])}"
    )
    signals = grouped(
        ((k, d.signals[k][0]) for k in ctx.keys("signals") if k in d.signals),
        ctx.keys("signal_states"),
    )
    out.append(
        f"signals (report-only, never move the outcome): raised {listed(signals[RAISED])}, "
        f"clear {len(signals[CLEAR])}, not evaluated {listed(signals[NOT_EVALUATED])}"
    )
    out.extend(f"signal: {k}: {d.signals[k][1]}" for k in signals[RAISED])
    out.append(f"{GAPS_LABEL}: {', '.join(uncited_gaps(ctx, rep)) or NONE_WORD}")
    buckets, decisions = follow_up_counts(ctx, rep)
    out.append(
        "follow-up: "
        + ", ".join(f"{b} {n}" for b, n in buckets.items())
        + "; "
        + ", ".join(f"{k} {n}" for k, n in decisions.items())
    )
    for entry in rep.entries:
        if entry.value(F_DECISION) == DECLINE:
            subject = still_decides(entry, d.outcome)
            out.append(
                f"declined: {entry.id}; {subject} still decides"
                if subject
                else f"declined: {entry.id}"
            )
    out.append(f"decision: {decision_line(rep, d.outcome)}")
    items = not_checked_list(ctx, rep)
    out.extend(f"not checked: {item}" for item in items)
    if not items:
        out.append("not checked: none")
    return out


def waiver_lines(ctx: Ctx, rep: Report, d: Derived) -> list[str]:
    out: list[str] = []
    if rep.tables[S_WAIVERS].item:
        out.append("waivers: none read")
    else:
        valid = [w.id for w in d.waivers if w.valid]
        invalid = [w.id for w in d.waivers if not w.valid]
        waived = d.outcome.waived
        shown = f"{len(waived)} ({waived_text(waived)})" if waived else "0"
        out.append(
            f"waivers: read {len(d.waivers)}; valid {listed(valid)}; not valid {listed(invalid)}; waived rows {shown}"
        )
    for info in d.waivers:
        # Contract reading: a waiver whose cells cannot be read is not valid, and has this
        # line only when it has a fault; R12 reports its cells.
        if info.faults:
            faults = "; ".join(f"{k} ({v})" if v else k for k, v in info.faults)
            out.append(f"waiver not valid: {info.id} ({info.shown}): {faults}")
    for row in rep.rows(S_CRITERIA):
        waiving = d.waivings[row.line]
        if waiving.named_valid and not waiving.waived_by:
            # A row its named waivers do not waive is unknown for a Reason no scope can
            # name, cites what no scope can name, has gap rows outside their scope, or
            # has no gap row for its scoped waivers to cover.
            if waiving.free:
                out.append(
                    f"not waived: {row.id}: unknown for {waiving.free}, so only a waiver "
                    "of the whole criterion waives it"
                )
            elif waiving.unscoped:
                out.append(
                    f"not waived: {row.id}: cites {', '.join(waiving.unscoped)}, so only "
                    "a waiver of the whole criterion waives it"
                )
            elif waiving.outside:
                ids = ", ".join(waiving.outside)
                out.append(
                    f"not waived: {row.id}: {ids} in the scope of no valid waiver"
                )
            else:
                out.append(
                    f"not waived: {row.id}: no gap row for its scoped waivers to cover"
                )
    for info in d.waivers:
        row = rep.row(ID_CRITERION, info.criterion or "")
        if (
            info.valid
            and row is not None
            and criterion_state(ctx, row) in WAIVABLE_STATES
            and info.id not in entries_of(row["Waiver"], ",")
        ):
            out.append(f"waiver not named: {info.id} ({info.criterion})")
    return out


def change_lines(ctx: Ctx, rep: Report) -> list[str]:
    if range_unknown(rep):
        return [
            f"{label}: {NOT_ESTABLISHED}"
            for label in ("changes", "late changes", "membership")
        ]
    rows = rep.rows(S_CHANGES)
    if rep.tables[S_CHANGES].item == ITEM_NONE:
        changes = "none (every range holds 0 changes)"
    else:
        per: list[str] = []
        for r in rep.rows(S_RANGES):
            n = sum(1 for c in rows if c["Change"].partition("@")[0] == r["Repository"])
            per.append(f"{r['Repository']} {n} in {r['Base']}..{r['Head']}")
        verdicts = grouped(
            ((c.id, verdict_of(ctx, c, "change_verdicts")) for c in rows),
            ctx.keys("change_verdicts"),
        )
        changes = f"{len(rows)} ({', '.join(per)}); {verdicts_text(verdicts)}"
    late = grouped(((c.id, late_of(ctx, c)) for c in rows), ctx.keys("late_states"))
    links = grouped(((c.id, c["Link"]) for c in rows), ctx.keys("link_states"))
    if items_obtained(rep):
        source = rep.use_row(USE_ITEMS)
        count = parse_count(source["Count"]) if source is not None else None
        received = count.received if count is not None else len(rep.item_keys())
        declared = (
            (NONE_WORD if count.declared is None else count.declared)
            if count
            else UNKNOWN
        )
        classes = item_classes(rep)
        items = (
            f"items {received} of {declared} ({source.id if source else NONE_WORD}): with a matched "
            f"change {len(classes[MATCHED])}, weak only {listed(classes[WEAK])}, without a change "
            f"{listed(classes[NONE_WORD])}"
        )
    else:
        items = "items not obtained: membership from one source only"
    return [
        f"changes: {changes}",
        f"late changes: after the cut-off {listed(late[AFTER_CUT_OFF])}, exception confirmed "
        f"{listed(late[EXCEPTION_CONFIRMED])}, unknown {listed(late[UNKNOWN])}",
        f"membership: matched {len(links[MATCHED])}, weak {listed(links[WEAK])}, without an item "
        f"{listed(links[CHANGE_WITHOUT_ITEM])}; {items}",
    ]


def area_lines(ctx: Ctx, rep: Report) -> list[str]:
    rows = rep.rows(S_AREAS)
    tiers = {t: [r for r in rows if r["Tier"] == t] for t in ctx.keys("area_tiers")}
    journeys = rep.h(H_JOURNEYS)
    if range_unknown(rep):
        steps = "not registered" if journeys == NONE_REGISTERED else NOT_ESTABLISHED
        return [
            f"areas: {NOT_ESTABLISHED}",
            f"impact: {NOT_ESTABLISHED}",
            f"journeys: {steps}",
        ]
    if rep.tables[S_AREAS].item == ITEM_NONE:
        areas = "none"
    else:
        areas = (
            f"touched {len(tiers[TOUCHED])} ({verdicts_text(area_verdicts(ctx, tiers[TOUCHED]))}); "
            f"reached {len(tiers[REACHED])} ({verdicts_text(area_verdicts(ctx, tiers[REACHED]))}); "
            f"suggested {len(tiers[SUGGESTED])}; declared, not found {len(tiers[NOT_FOUND])}"
        )
    impact = impact_groups(rep)
    if journeys == NONE_REGISTERED:
        steps = "not registered"
    else:
        touched = [r for r in tiers[TOUCHED] if r["Kind"] == STEP]
        reached = [r for r in tiers[REACHED] if r["Kind"] == STEP]
        steps = (
            f"{journeys}; steps touched {len(touched)} ({verdicts_text(area_verdicts(ctx, touched))}); "
            f"steps reached {len(reached)} ({verdicts_text(area_verdicts(ctx, reached))})"
        )
    return [
        f"areas: {areas}",
        f"impact: declared and touched {listed(impact['declared_and_touched'])}; touched, not "
        f"declared {listed(impact['touched_not_declared'])}; declared, reached "
        f"{listed(impact['declared_reached'])}; declared, not found "
        f"{listed(impact['declared_not_found'])}; declaration unknown "
        f"{listed(impact['declaration_unknown'])}",
        f"journeys: {steps}",
    ]


def run_lines(ctx: Ctx, rep: Report) -> list[str]:
    rows = rep.rows(S_RUNS)
    if rep.tables[S_RUNS].item:
        runs = "none read"
    else:
        b = grouped(((r.id, r["Binding"]) for r in rows), ctx.keys("bindings"))
        bound = [r.id for r in rows if r["Binding"] in BOUND]
        runs = (
            f"{len(rows)}; bound to the candidate {listed(bound)}; source-only {listed(b[SOURCE_ONLY])}; "
            f"inferred {listed(b[INFERRED])}; none {listed(b[BINDING_NONE])}"
        )
    sums = run_sums(ctx, rep)
    if not sums.bound:
        return [f"runs: {runs}"] + [
            f"{label}: {NO_BOUND_RUN}"
            for label in (
                "results on the candidate",
                "skips on the candidate",
                "flaky on the candidate",
            )
        ]
    declared = UNKNOWN if sums.declared is None else sums.declared
    # The derived lines (checker.md): "; no total from <ids>" follows "<ids> on <Candidate>".
    tail = f"; no total from {', '.join(sums.no_total)}" if sums.no_total else ""
    results = ", ".join(f"{k} {v}" for k, v in sums.results.items())
    flaky = (
        f"{sums.flaky} ({', '.join(sums.flaky_ids)})"
        if sums.flaky_ids
        else f"{sums.flaky}"
    )
    return [
        f"runs: {runs}",
        f"results on the candidate: {sums.received} of {declared} ({', '.join(sums.bound)} on "
        f"{rep.h(H_CANDIDATE)}{tail}): {results}",
        f"skips on the candidate: all {sums.skipped}; no reason {sums.no_reason}; no reason in "
        f"the affected area {sums.in_area}",
        f"flaky on the candidate: {flaky}",
    ]


# --- The export -----------------------------------------------------------------------


def null(text: str) -> str | None:
    return text if text else None


def entry_export(entry: Entry) -> dict[str, object]:
    def value(name: str) -> str | None:
        return null(entry.value(name))

    return {
        "id": entry.id,
        "priority": entry.priority,
        "title": entry.title,
        "subject": entry.subject,
        "gap": value(F_GAP),
        "action": value(F_ACTION),
        "closes_when": value(F_CLOSES),
        "debt": value(F_DEBT),
        "owner": value(F_OWNER),
        "destination": value(F_DESTINATION),
        "note": value(F_NOTE),
    }


def entry_number(entry: Entry) -> int:
    digits = re.sub(r"\D", "", entry.id)
    return int(digits) if digits else 0


def follow_up_export(
    ctx: Ctx, rep: Report
) -> tuple[list[dict[str, object]], list[str]]:
    """One object per bucket, its approved entries grouped by destination in the order the
    destinations first appear in the report; and the approved ids no group reached."""
    order = list(
        dict.fromkeys(
            e.value(F_DESTINATION) for e in rep.entries if e.value(F_DESTINATION)
        )
    )
    approved = [e for e in rep.entries if e.value(F_DECISION) == APPROVE]
    reached: set[str] = set()
    buckets: list[dict[str, object]] = []
    for bucket in ctx.keys("buckets"):
        members = [e for e in approved if e.bucket == bucket]
        groups: list[dict[str, object]] = []
        for destination in order:
            in_group = sorted(
                (e for e in members if e.value(F_DESTINATION) == destination),
                key=entry_number,
            )
            if not in_group:
                continue
            kind, colon, value = destination.partition(":")
            reached.update(e.id for e in in_group)
            groups.append(
                {
                    "destination": destination,
                    "kind": kind,
                    "value": value if colon else None,
                    "entries": [entry_export(e) for e in in_group],
                }
            )
        buckets.append({"bucket": bucket, "total": len(members), "groups": groups})
    lost = [e.id for e in approved if e.id not in reached]
    return buckets, lost


def build_export(
    ctx: Ctx, rep: Report, d: Derived, report_path: str, not_checked: list[str]
) -> tuple[dict[str, object], list[str]]:
    """The export file's content, and the approved entries it would lose (C10)."""
    outcome = d.outcome
    recheck = rep.recheck
    standard = rep.standard_row()
    pinned, revisit, changed = rep.h(H_PINNED), rep.h(H_REVISIT), rep.h(H_CHANGED)
    version = standard["Version read"] if standard is not None else None
    revisit_day = valid_date(revisit)
    criteria = rep.rows(S_CRITERIA)
    crits = [r for r in criteria if criterion_kind(ctx, r) == KIND_CRITERION]
    trigs = [r for r in criteria if criterion_kind(ctx, r) == KIND_TRIGGER]
    changes, areas = rep.rows(S_CHANGES), rep.rows(S_AREAS)
    verdicts = grouped(
        ((c.id, verdict_of(ctx, c, "change_verdicts")) for c in changes),
        ctx.keys("change_verdicts"),
    )
    late = grouped(((c.id, late_of(ctx, c)) for c in changes), ctx.keys("late_states"))
    links = grouped(((c.id, c["Link"]) for c in changes), ctx.keys("link_states"))
    classes = item_classes(rep)
    source = rep.use_row(USE_ITEMS)
    count = parse_count(source["Count"]) if source is not None else None
    # The export file (checker.md): items is null when the items were not obtained, and
    # results, skips and flaky are null when no run is bound to the candidate. While a
    # range is unknown, every count of its members is null.
    members = not range_unknown(rep)

    def made(value: object) -> object:
        return value if members else None

    items = (
        {
            "received": count.received if count else None,
            "declared": count.declared if count else None,
            "matched": made(len(classes[MATCHED])),
            "weak-only": made(len(classes[WEAK])),
            "item-without-change": made(len(classes[NONE_WORD])),
        }
        if items_obtained(rep)
        else None
    )
    tiers = {t: [r for r in areas if r["Tier"] == t] for t in ctx.keys("area_tiers")}
    sums = run_sums(ctx, rep)
    bound = bool(sums.bound)
    _buckets, decided = follow_up_counts(ctx, rep)
    follow_up, lost = follow_up_export(ctx, rep)

    def counts_of(groups: dict[str, list[str]]) -> dict[str, int]:
        return {k: len(v) for k, v in groups.items()}

    def decision(name: str) -> str | None:
        block = rep.decision.get(name)
        return null(block.value) if block is not None else None

    unknowns: list[dict[str, object]] = [
        {"reason": k, "action": ctx.vocabulary.actions[k], "rows": v}
        for k, v in unknown_groups(ctx, rep).items()
        if v
    ]
    not_read, action = state_not_read(ctx, rep)
    if not_read:
        unknowns.append({"reason": None, "action": action, "rows": not_read})
    export: dict[str, object] = {
        "format": EXPORT_FORMAT,
        "report": report_path,
        "candidate": rep.h(H_CANDIDATE),
        "release": rep.h(H_RELEASE),
        "slug": rep.h(H_SLUG),
        "date": rep.h(H_DATE),
        "recheck": {
            "checked": recheck.value(R_CHECKED) if recheck else None,
            "candidate": recheck.candidate if recheck else None,
            "choice": null(recheck.value(R_CHOICE)) if recheck else None,
            "read_failed": [
                r.id
                for r in rep.rows(S_SOURCES) + rep.rows(S_RUNS)
                if recheck is not None and recheck.state_of(r.id) == READ_FAILED
            ],
        },
        "standard": {
            "source": standard.id if standard is not None else null(rep.h(H_STANDARD)),
            "reference": standard["Reference"] if standard is not None else None,
            "version": version,
            "pinned": None if pinned in ("", NONE_WORD) else pinned,
            "divergence": pinned not in ("", NONE_WORD) and pinned != version,
            "revisit": None if revisit in ("", NONE_WORD) else revisit,
            "revisit_passed": bool(revisit_day and d.today and revisit_day < d.today),
            "changed_since_cut_off": (
                []
                if changed == NONE_WORD
                else None
                if changed in ("", NOT_COMPARED)
                else entries_of(changed, ",")
            ),
        },
        "outcome": {
            "key": outcome.key,
            "line": outcome.line,
            "header": outcome.header,
            "not_met": outcome.blocking,
            "unknown": outcome.unknown,
            "waived": [{"criterion": c, "waivers": ws} for c, ws in outcome.waived],
            "subjects": outcome.subjects,
        },
        "unknowns": unknowns,
        "waivers": [
            {
                "id": w.id,
                "covers": w.shown,
                "scope": w.scope,
                "valid": w.valid,
                "faults": [k for k, _v in w.faults],
                "named": any(
                    w.id in entries_of(r["Waiver"], ",")
                    for r in criteria
                    if r.id == w.criterion
                ),
                "waives": any(w.id in by for _c, by in outcome.waived),
            }
            for w in d.waivers
        ],
        "counts": {
            "criteria": counts_of(
                grouped(
                    ((r.id, criterion_state(ctx, r)) for r in crits),
                    ctx.keys("criterion_states"),
                )
            ),
            "triggers": counts_of(
                grouped(
                    ((r.id, criterion_state(ctx, r)) for r in trigs),
                    ctx.keys("trigger_states"),
                )
            ),
            "changes": made(counts_of(verdicts)),
            "late": made(counts_of(late)),
            "links": made(
                {k: len(v) for k, v in links.items() if k != ITEM_WITHOUT_CHANGE}
            ),
            "items": items,
            "areas": made(
                {
                    TOUCHED: counts_of(area_verdicts(ctx, tiers[TOUCHED])),
                    REACHED: counts_of(area_verdicts(ctx, tiers[REACHED])),
                    SUGGESTED: len(tiers[SUGGESTED]),
                    NOT_FOUND: len(tiers[NOT_FOUND]),
                }
            ),
            "bindings": counts_of(
                grouped(
                    ((r.id, r["Binding"]) for r in rep.rows(S_RUNS)),
                    ctx.keys("bindings"),
                )
            ),
            "results": {
                "received": sums.received,
                "declared": sums.declared,
                **sums.results,
            }
            if bound
            else None,
            "skips": {
                "all": sums.skipped,
                NO_REASON: sums.no_reason,
                "no-reason-in-area": sums.in_area,
            }
            if bound
            else None,
            "flaky": sums.flaky if bound else None,
            "safety_net": counts_of(
                grouped(
                    (
                        (k, d.safety[k][0])
                        for k in ctx.keys("safety_elements")
                        if k in d.safety
                    ),
                    ctx.keys("safety_states"),
                )
            ),
            "signals": counts_of(
                grouped(
                    (
                        (k, d.signals[k][0])
                        for k in ctx.keys("signals")
                        if k in d.signals
                    ),
                    ctx.keys("signal_states"),
                )
            ),
            "follow_up": {
                **{
                    b: sum(1 for e in rep.entries if e.bucket == b)
                    for b in ctx.keys("buckets")
                },
                "approved": decided["approved"],
                "declined": decided["declined"],
            },
        },
        "membership": made(
            {
                "changes_without_item": links[CHANGE_WITHOUT_ITEM],
                "weak": links[WEAK],
                "items_without_change": classes[NONE_WORD],
                "items_weak_only": classes[WEAK],
                "after_cut_off": late[AFTER_CUT_OFF],
                "exception_confirmed": late[EXCEPTION_CONFIRMED],
                "late_unknown": late[UNKNOWN],
            }
        ),
        "impact": made(impact_groups(rep)),
        "signals": [
            {"signal": k, "state": d.signals[k][0], "detail": null(d.signals[k][1])}
            for k in ctx.keys("signals")
            if k in d.signals
        ],
        "uncited_gaps": uncited_gaps(ctx, rep),
        "not_checked": not_checked,
        "follow_up": follow_up,
        "declined": [
            {
                "id": e.id,
                "bucket": e.bucket,
                "title": e.title,
                "still_decides": still_decides(e, outcome),
            }
            for e in rep.entries
            if e.value(F_DECISION) == DECLINE
        ],
        "decision": {
            "state": "decided" if decision(F_DECISION) else "pending",
            "decision": decision(F_DECISION),
            "role": decision(D_ROLE),
            "record": decision(D_RECORD),
            "date": decision(D_DATE),
            "candidate": decision(D_CANDIDATE),
            "standard_version": decision(D_VERSION),
            "conditions": decision(D_CONDITIONS),
            "differs_from_outcome": bool(decision(F_DECISION))
            and decision(F_DECISION) != outcome.key,
        },
        "nothing_to_export": decided["approved"] == 0,
    }
    return export, lost


# --- Running it -----------------------------------------------------------------------


def derive(ctx: Ctx, rep: Report) -> Derived:
    """Every structure check, then the waivers, the outcome and the checks on it."""
    check_header(ctx, rep)
    check_criteria(ctx, rep)
    check_changes(ctx, rep)
    check_areas(ctx, rep)
    check_ranges(ctx, rep)
    check_items(ctx, rep)
    check_runs(ctx, rep)
    check_sources(ctx, rep)
    check_source_notes(ctx, rep)
    check_waivers(ctx, rep)
    safety = check_keyed_items(ctx, rep, S_SAFETY, "safety_elements", "safety_states")
    signals = check_keyed_items(ctx, rep, S_SIGNALS, "signals", "signal_states")
    check_list_section(ctx, rep, S_NOT_CHECKED)
    check_list_section(ctx, rep, S_CORRECTIONS)
    check_entry_values(ctx, rep)
    check_decision(ctx, rep)
    check_recheck(ctx, rep)
    check_admissible(ctx, rep, safety)
    check_reasons(ctx, rep)
    today = computation_date(rep)
    waivers = [
        judge_waiver(ctx, rep, row, today, safety) for row in rep.rows(S_WAIVERS)
    ]
    infos: dict[str, WaiverInfo] = {}
    for info in waivers:
        infos.setdefault(info.id, info)
    waivings = {row.line: waiving(ctx, rep, row, infos) for row in rep.rows(S_CRITERIA)}
    outcome = derive_outcome(ctx, rep, waivings)
    check_outcome(ctx, rep, outcome)
    check_reconciliation(ctx, rep, outcome)
    if ctx.gate:
        gate_checks(ctx, rep)
    check_counts(ctx, rep)
    return Derived(today, safety, signals, waivers, waivings, outcome)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise InvocationError(message)


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the
    last value silently, so a second --export would decide, unseen, where it goes."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest, None) is not None:
            raise InvocationError(f"{option_string} is given twice")
        setattr(namespace, self.dest, values)


def names_same_file(first: Path, second: Path) -> bool:
    """True when both paths name one file, also through a link or another letter case."""
    try:
        return first.samefile(second)
    except OSError:
        return first.resolve() == second.resolve()


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = _Parser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--mode", action=_Once, help="structure or gate")
    parser.add_argument(
        "--export", action=_Once, help="gate mode: where the export JSON is written"
    )
    parser.add_argument(
        "--vocabulary",
        action=_Once,
        help="a vocabulary file used in place of the one the Release header names and of "
        "the one beside the script",
    )
    parser.add_argument("report", nargs="?", help="the report file")
    args = parser.parse_args(argv)
    if args.mode is None:
        raise InvocationError("--mode is required")
    if args.mode not in MODES:
        raise InvocationError(f"unknown mode {args.mode!r}")
    if not args.report:
        raise InvocationError("no report path")
    if args.mode == MODE_GATE and not args.export:
        raise InvocationError("--export is required in gate mode")
    if args.mode == MODE_STRUCTURE and args.export is not None:
        raise InvocationError("--export is refused in structure mode")
    if args.export and names_same_file(Path(args.export), Path(args.report)):
        raise InvocationError("--export names the report itself")
    return args


def exported_report_path(report: str) -> str:
    """The report's path as the export records it: relative to the working directory,
    with / between its parts, when the report lies under it; else the path as given."""
    try:
        inside = Path(report).resolve().relative_to(Path.cwd().resolve())
    except (OSError, RuntimeError, ValueError):
        return report
    return inside.as_posix()


def write_export(path: Path, export: dict[str, object], ctx: Ctx) -> bool:
    try:
        path.write_text(
            json.dumps(export, indent=JSON_INDENT, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    except OSError as exc:
        ctx.cannot_measure(
            "C11",
            f"the export file {path} could not be written ({exc.__class__.__name__})",
        )
        return False
    return True


NOTHING_TO_EXPORT = "nothing to export"
NOT_WRITTEN = "not written"
GATE_FAILED_OUTCOME = "outcome: none (the gate did not pass)"


def run(args: argparse.Namespace, vocabulary: Vocabulary, raw_lines: list[str]) -> int:
    ctx = make_ctx(vocabulary, args.mode == MODE_GATE)
    rep = parse_report(ctx, scan_lines(raw_lines))
    d = derive(ctx, rep)
    not_checked = not_checked_list(ctx, rep)
    export_text = NOT_WRITTEN
    if ctx.gate and not ctx.problems and not ctx.cannot:
        export, lost = build_export(
            ctx, rep, d, exported_report_path(args.report), not_checked
        )
        if lost:
            ctx.cannot_measure(
                "C10", "the export would lose the approved entries " + ", ".join(lost)
            )
        elif write_export(Path(args.export), export, ctx):
            export_text = (
                NOTHING_TO_EXPORT if export["nothing_to_export"] else args.export
            )
    passed = not ctx.problems and not ctx.cannot
    if not ctx.gate:
        outcome_text = f"outcome (provisional): {d.outcome.line}"
    else:
        outcome_text = f"outcome: {d.outcome.line}" if passed else GATE_FAILED_OUTCOME
    for condition in ctx.cannot:
        print(f"cannot measure: {condition}")
    for line in summary_lines(ctx, rep, d, outcome_text):
        print(line)
    print(f"problems: {len(ctx.problems)}")
    for number, where, what in sorted(ctx.problems, key=lambda problem: problem[0]):
        print(f"problem: line {number}: {where}: {what}")
    if ctx.gate:
        print(f"export: {export_text}")
    if ctx.cannot:
        return EXIT_CANNOT_MEASURE
    return EXIT_PROBLEMS if ctx.problems else EXIT_CLEAN


def header_vocabulary(raw_lines: list[str]) -> str | None:
    """The Vocabulary the first Release section names, read before any vocabulary is."""
    sections = [s for s in split_sections(scan_lines(raw_lines)) if s.name == S_RELEASE]
    if not sections:
        return None
    for block in split_blocks(sections[0].body):
        if block.kind == BLOCK_FIELD and block.name == H_VOCABULARY:
            return block.value
    return None


# Copies of this helper live in requirements-review's check_report.py and test-case-review's check_case_review.py: change all three, or file a task naming
# each unchanged copy, and probe the comments being copied as well as the code.
def choose_vocabulary(
    option: str | None, raw_lines: list[str] | None
) -> tuple[Path, str, str]:
    """The vocabulary file, as shown, and its origin: --vocabulary, then the Release
    header's Vocabulary (relative to the working directory) when it is a one-line
    relative path, then the shipped file. An empty Vocabulary counts as absent."""
    if option:
        return Path(option), option, ORIGIN_OPTION
    named = header_vocabulary(raw_lines) if raw_lines is not None else None
    if named and is_relative_path(named):
        return Path(named), named, ORIGIN_HEADER
    # Shown by its name alone: its full path names the machine's folders, a home folder
    # among them. A C3 line about a file that cannot be read as JSON or has no
    # 'vocabularies' object still names its full path.
    default = Path(__file__).resolve().parent / VOCABULARY_FILE
    return default, VOCABULARY_FILE, ORIGIN_SHIPPED


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
    except InvocationError as exc:
        print(f"cannot measure: C1: {exc}")
        return EXIT_CANNOT_MEASURE
    raw_lines, read_error = read_report(Path(args.report))
    vocabulary_path, shown, origin = choose_vocabulary(args.vocabulary, raw_lines)
    vocabulary, errors = load_vocabulary(vocabulary_path)
    if vocabulary is None or raw_lines is None:
        for error in errors:
            print(f"cannot measure: C3: the vocabulary from {origin}: {error}")
        if read_error:
            print(f"cannot measure: C2: {read_error}")
        print(f"mode: {args.mode}")
        if args.mode == MODE_GATE:
            print(f"export: {NOT_WRITTEN}")
        return EXIT_CANNOT_MEASURE
    print(
        f"read: {args.report}, {len(raw_lines)} lines; vocabulary: {shown}, from {origin}",
        file=sys.stderr,
    )
    return run(args, vocabulary, raw_lines)


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        cast("io.TextIOWrapper", sys.stdout).reconfigure(errors="replace")
    raise SystemExit(main())
