#!/usr/bin/env python3
"""Check a requirements-review report against its grammar, and gate its export.

The contract is references/checker.md, and the report grammar it checks is
references/report-format.md. Every closed vocabulary comes from the file --vocabulary
names, else from the file the report's Review header names in its Vocabulary field (a
one-line path relative to the working directory, the project root; any other value is a
problem in the report, and the shipped file is read), else from vocabulary.json beside
this script. The checker reads the report and never writes to it.

USAGE
-----
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --mode structure <report>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --mode gate --export <export.json> <report>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --mode structure --vocabulary <vocabulary.json> <report>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_report.py" --hash <file>

Structure mode checks the grammar and prints the derived counts and a provisional
verdict; empty decisions are allowed. Gate mode adds the gate checks (every finding
decided, the source check complete) and, on exit 0 only, writes the export file. Run it
from the project root with paths relative to it: the export records the report's path
relative to the working directory when the report lies under it, else as given.
--hash prints a file's version marker as the source register writes it,
hash:<first 12 hex characters of its SHA-256>, and checks no report.

Standard output carries the lines the grammar fixes: mode, counts, probe, verdict, not
checked and problems, and in gate mode the criteria and export lines. Gate mode counts
the approved findings by severity, as the export does, under "severity (approved):".
Standard error carries the scan surface: which report and vocabulary were read, from
where, and how many lines.

EXIT CODES
    0  clean; in gate mode the export is written ("nothing to export" when no finding
       is approved, and the file is still written); with --hash, the marker is printed
    1  problems, each printed with its line number
    2  cannot measure, which is never a pass: a wrong invocation, an unreadable report
       or hashed file, a broken vocabulary file, a declared count that differs from the
       parsed one, a finding-like heading that does not parse, a repeated section, an
       export that would lose a finding, or an export file that cannot be written.
       Exit 2 takes precedence over exit 1. In gate mode the verdict is printed only on
       exit 0.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path, PureWindowsPath
from typing import NoReturn, cast

VOCABULARY_FILE = "vocabulary.json"
# Where the vocabulary came from, as the scan line on standard error names it.
ORIGIN_OPTION = "--vocabulary"
ORIGIN_HEADER = "the Review header"
ORIGIN_SHIPPED = "the file beside the script"
# --hash prints the marker exactly as the register writes it: hash:<first 12 hex>.
HASH_MARKER = "hash"
HASH_LENGTH = 12
HOME_PREFIX = "~"
EXIT_CLEAN = 0
EXIT_PROBLEMS = 1
EXIT_CANNOT_MEASURE = 2
MODE_STRUCTURE = "structure"
MODE_GATE = "gate"
MODES = (MODE_STRUCTURE, MODE_GATE)
EXPORT_FORMAT = 1
JSON_INDENT = 2

# Every vocabulary the grammar names; each must exist in the file and be non-empty.
VOCABULARY_NAMES = (
    "criteria",
    "severities",
    "forms",
    "roles",
    "anchor_types",
    "destinations",
    "decisions",
    "provenance",
    "quote_checks",
    "finding_states",
    "verdicts",
    "recheck_states",
    "recheck_choices",
    "probe_states",
    "control_results",
    "levels",
    "change_types",
    "touches",
    "next_activities",
    "source_kinds",
    "tiers",
    "read_statuses",
    "version_markers",
    "id_prefixes",
)
VALUE_VOCABULARIES = ("destinations", "source_kinds", "version_markers")
SETTLED_BY_TEXT = "text"
SETTLED_BY_ROLE = "role"
SETTLED_BY_VALUES = (SETTLED_BY_TEXT, SETTLED_BY_ROLE)

# Keys the grammar gives a meaning to. The vocabulary file holds them; these names
# bind the rules to them, and a file that lacks one is broken (C3), because the rule
# keyed to it would otherwise go silent.
CRITERION_UNAMBIGUITY = "unambiguity"
CRITERION_EXPOSURE = "exposure"
SEVERITY_BLOCKER = "blocker"
SEVERITY_MAJOR = "major"
STEP_SEVERITIES = (SEVERITY_BLOCKER, SEVERITY_MAJOR)
FORM_QUESTION = "question"
FORM_PROPOSAL = "proposal"
FORM_ISSUE = "issue"
ANCHOR_QUOTE = "quote"
ANCHOR_ABSENT = "absent"
ANCHOR_IMAGE = "image"
ANCHOR_RELAYED = "relayed"
ANCHOR_SECTION = "section"
ISSUE_ANCHORS = (ANCHOR_QUOTE, ANCHOR_SECTION)
DEST_PAGE = "page"
DEST_DISCUSSION = "discussion"
DECISION_APPROVE = "approve"
DECISION_DECLINE = "decline"
PROV_PROBE = "probe"
PROV_BOTH = "both"
PROV_PERSON = "person"
CHECK_UNIQUE = "unique"
CHECK_REPEATED = "repeated"
CHECK_MISSING = "missing"
CHECK_UNCHECKED = "unchecked"
STATE_UNDECIDED = "undecided"
STATE_DECLINED = "declined"
STATE_OPEN = "open"
STATE_ANSWERED = "answered"
APPROVED_STATES = (STATE_OPEN, STATE_ANSWERED)
VERDICT_NOT_READY = "not-ready"
VERDICT_WITH_QUESTIONS = "ready-with-questions"
VERDICT_UNCONFIRMED = "unconfirmed"
VERDICT_READY = "ready"
RECHECK_UNCHANGED = "unchanged"
RECHECK_CHANGED = "changed"
RECHECK_READ_FAILED = "read-failed"
RECHECK_NOT_RECHECKED = "not-rechecked"
# A source in one of these states may differ from what the review read: an approved
# finding that cites one needs the person's Choice (G3).
RECHECK_NEEDS_CHOICE = (RECHECK_CHANGED, RECHECK_READ_FAILED)
# The states of a row read during the review (its Read full, partial or title-only, at
# Step 1 or later), which Step 7 reads again (R10): read-failed when that fresh read
# failed or could not be attempted. Every other row, a row never read included, has no
# later version to compare and takes not-rechecked.
RECHECK_COMPARED = (RECHECK_UNCHANGED, RECHECK_CHANGED, RECHECK_READ_FAILED)
CHOICE_CONTINUE = "continue"
CHOICE_REVIEW_AGAIN = "review-again"
PROBE_MERGED = "merged"
PROBE_NO_GAPS = "no-gaps"
PROBE_NOT_BLINDED = "not-blinded"
PROBE_NOT_MEASURED = "not-measured"
PROBE_DID_NOT_RUN = "did-not-run"
CONTROL_REPORTED = "reported"
CONTROL_MISSED = "missed"
CONTROL_NOT_RUN = "not-run"
TOUCH_NONE_REGISTERED = "none-registered"
TOUCH_NOT_TOUCHED = "not-touched"
STEP_TOUCHES = ("direct", "indirect", "unknown")
KIND_TICKET = "ticket"
KIND_PAGE = "page"
KIND_FILE = "file"
KIND_PASTE = "paste"
KIND_VERBAL = "verbal"
KINDS_WITHOUT_MARKER = (KIND_PASTE, KIND_VERBAL)
# The kinds whose version marker can be read again at Step 7.
RECHECKED_KINDS = (KIND_TICKET, KIND_PAGE, KIND_FILE)
TIER_MAIN = "main"
TIER_VERBAL = "verbal"
# An image is cited inside the row of the source that holds it, never as a row (R3).
TIER_IMAGE = "image"
READ_FULL = "full"
READ_PARTIAL = "partial"
READ_TITLE_ONLY = "title-only"
READ_NOT_OPENED = "not-opened"
READ_COULD_NOT_READ = "could-not-read"
READ_RELAYED = "relayed"
READS_WITHOUT_MARKER = (READ_NOT_OPENED, READ_COULD_NOT_READ)
READS_NEEDING_NOTES = (READ_PARTIAL, READ_NOT_OPENED, READ_COULD_NOT_READ, READ_RELAYED)
# A row read in one of these ways holds a version marker (R3), so Step 7 compares it.
READS_THAT_READ = (READ_FULL, READ_PARTIAL, READ_TITLE_ONLY)
ID_FINDING = "finding"
ID_PERSON = "person"
ID_SOURCE = "source"
ID_DISCARD = "discard"

NAMED_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("criteria", (CRITERION_UNAMBIGUITY, CRITERION_EXPOSURE)),
    ("severities", STEP_SEVERITIES),
    ("forms", (FORM_QUESTION, FORM_PROPOSAL, FORM_ISSUE)),
    (
        "anchor_types",
        (ANCHOR_QUOTE, ANCHOR_ABSENT, ANCHOR_IMAGE, ANCHOR_RELAYED, ANCHOR_SECTION),
    ),
    ("destinations", (DEST_PAGE, DEST_DISCUSSION)),
    ("decisions", (DECISION_APPROVE, DECISION_DECLINE)),
    ("provenance", (PROV_PROBE, PROV_BOTH, PROV_PERSON)),
    ("quote_checks", (CHECK_UNIQUE, CHECK_REPEATED, CHECK_MISSING, CHECK_UNCHECKED)),
    (
        "finding_states",
        (STATE_UNDECIDED, STATE_DECLINED, STATE_OPEN, STATE_ANSWERED),
    ),
    (
        "verdicts",
        (VERDICT_NOT_READY, VERDICT_WITH_QUESTIONS, VERDICT_UNCONFIRMED, VERDICT_READY),
    ),
    (
        "recheck_states",
        (
            RECHECK_UNCHANGED,
            RECHECK_CHANGED,
            RECHECK_READ_FAILED,
            RECHECK_NOT_RECHECKED,
        ),
    ),
    ("recheck_choices", (CHOICE_CONTINUE, CHOICE_REVIEW_AGAIN)),
    (
        "probe_states",
        (
            PROBE_MERGED,
            PROBE_NO_GAPS,
            PROBE_NOT_BLINDED,
            PROBE_NOT_MEASURED,
            PROBE_DID_NOT_RUN,
        ),
    ),
    ("control_results", (CONTROL_REPORTED, CONTROL_MISSED, CONTROL_NOT_RUN)),
    ("touches", (TOUCH_NONE_REGISTERED, TOUCH_NOT_TOUCHED, *STEP_TOUCHES)),
    ("source_kinds", (KIND_TICKET, KIND_PAGE, KIND_FILE, KIND_PASTE, KIND_VERBAL)),
    ("tiers", (TIER_MAIN, TIER_VERBAL)),
    (
        "read_statuses",
        (
            READ_FULL,
            READ_PARTIAL,
            READ_TITLE_ONLY,
            READ_NOT_OPENED,
            READ_COULD_NOT_READ,
            READ_RELAYED,
        ),
    ),
    ("id_prefixes", (ID_FINDING, ID_PERSON, ID_SOURCE, ID_DISCARD)),
)

# Sections, matched on their exact heading text.
SECTION_REVIEW = "Review"
SECTION_SOURCES = "Sources"
SECTION_SOURCE_NOTES = "Source notes"
SECTION_PROBE = "Probe"
SECTION_FINDINGS = "Findings"
SECTION_NOT_CHECKED = "Not checked"
SECTION_CORRECTIONS = "Corrections"
SECTION_SOURCE_CHECK = "Source check"
SECTION_DONE_WELL = "Done well"
REQUIRED_SECTIONS = (
    SECTION_REVIEW,
    SECTION_SOURCES,
    SECTION_SOURCE_NOTES,
    SECTION_PROBE,
    SECTION_FINDINGS,
    SECTION_NOT_CHECKED,
    SECTION_CORRECTIONS,
)
NAMED_SECTIONS = (*REQUIRED_SECTIONS, SECTION_SOURCE_CHECK, SECTION_DONE_WELL)
SECTION_LEVEL = 2
FINDING_LEVEL = 3

F_ITEM = "Item"
F_SLUG = "Slug"
F_DATE = "Date"
F_LEVEL = "Level"
F_CHANGE_TYPE = "Change type"
F_CRITICAL_STEPS = "Critical steps"
# Required: every severity is graded against the activity the item goes to next.
F_NEXT_ACTIVITY = "Next activity"
F_DECLARED = "Findings declared"
F_VOCABULARY = "Vocabulary"
REVIEW_FIELDS = (
    F_ITEM,
    F_SLUG,
    F_DATE,
    F_LEVEL,
    F_CHANGE_TYPE,
    F_CRITICAL_STEPS,
    F_NEXT_ACTIVITY,
    F_DECLARED,
    F_VOCABULARY,
)
OPTIONAL_REVIEW_FIELDS = (F_VOCABULARY,)
SOURCES_HEADER = ("Id", "Reference", "Tier", "Version read", "Read", "Notes")
F_STATE = "State"
F_READER = "Reader"
F_WHY_NOT = "Why not"
F_PATHS = "Paths probed"
F_CONTROL = "Control"
F_DISCARDED = "Discarded"
PROBE_FIELDS = (F_STATE, F_READER, F_WHY_NOT, F_PATHS, F_CONTROL, F_DISCARDED)
PROBE_FIELD_STATES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (F_WHY_NOT, (PROBE_DID_NOT_RUN, PROBE_NOT_MEASURED)),
    (F_PATHS, (PROBE_MERGED, PROBE_NO_GAPS, PROBE_NOT_BLINDED)),
    (F_CONTROL, (PROBE_NO_GAPS,)),
    (F_DISCARDED, (PROBE_MERGED, PROBE_NO_GAPS, PROBE_NOT_BLINDED)),
)
F_CHECKED = "Checked"
F_CHOICE = "Choice"
SOURCE_CHECK_FIELDS = (F_CHECKED, F_CHOICE)
NONE_ITEM = "none"

# Finding fields, in the order the grammar fixes.
FINDING_FIELDS = (
    "Source",
    "Anchor",
    "Quote",
    "Belongs",
    "Image",
    "Problem",
    "Readings",
    "Table",
    "Reason",
    "Blocks",
    "Step",
    "Form",
    "Ask",
    "Proposal",
    "Addressee",
    "Destination",
    "Provenance",
    "Decision",
    "Rewrite",
    "Note",
    "Private note",
    "Answer",
)
ALWAYS_FIELDS = (
    "Source",
    "Anchor",
    "Problem",
    "Reason",
    "Form",
    "Ask",
    "Addressee",
    "Destination",
    "Provenance",
)
FIELD_DECISION = "Decision"
FIELD_ANSWER = "Answer"

HEADING_RE = re.compile(r"^(#{1,6}) (.*)$")
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
FIELD_RE = re.compile(r"^- \*\*([^*]+?):\*\*(.*)$")
ITEM_RE = re.compile(r"^- (.*)$")
CONTINUATION_RE = re.compile(r"^(?:  |\t)")
DELIMITER_CELL_RE = re.compile(r"^:?-+:?$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?!\d)")
DIGITS_RE = re.compile(r"^\d+$")
WHITESPACE_RE = re.compile(r"\s")
READING_RE = re.compile(r"^([A-Z]):(.*)$", re.DOTALL)
NUMBER_PATTERN = r"([1-9]\d*)"
COMMENT_OPEN = "<!--"
COMMENT_CLOSE = "-->"
FIRST_READING_LABEL = "A"
MIN_READINGS = 2
UNKNOWN = "unknown"
PROBE_UNKNOWN = "unknown: the Probe section did not give a valid State"


class InvocationError(Exception):
    """The command line is wrong: cannot-measure condition C1."""


@dataclass(frozen=True)
class Vocabulary:
    """The closed vocabularies, read from the vocabulary file."""

    keys: dict[str, tuple[str, ...]]
    takes_value: dict[str, dict[str, bool]]
    settled_by: dict[str, str]
    prefixes: dict[str, str]

    def has(self, name: str, key: str) -> bool:
        return key in self.keys[name]

    def alone_keys(self, name: str) -> tuple[str, ...]:
        return tuple(k for k, v in self.takes_value[name].items() if not v)

    def value_keys(self, name: str) -> tuple[str, ...]:
        return tuple(k for k, v in self.takes_value[name].items() if v)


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
    if name == "criteria" and entry.get("settled_by") not in SETTLED_BY_VALUES:
        errors.append(f"criteria {key!r}: settled_by is neither text nor role")
    if name in VALUE_VOCABULARIES and not isinstance(entry.get("takes_value"), bool):
        errors.append(f"{name} {key!r}: takes_value is not a boolean")
    prefix = entry.get("prefix")
    if name == "id_prefixes" and (not isinstance(prefix, str) or not prefix):
        errors.append(f"id_prefixes {key!r}: no prefix")
    return errors


def _vocabulary_errors(vocabularies: dict[str, object]) -> list[str]:
    errors: list[str] = []
    for name in VOCABULARY_NAMES:
        entries = vocabularies.get(name)
        if not isinstance(entries, list) or not entries:
            errors.append(f"the vocabulary {name!r} is missing or empty")
            continue
        entries = cast("list[object]", entries)
        seen: set[str] = set()
        for index, entry in enumerate(entries):
            errors.extend(_entry_errors(name, index, entry, seen))
    return errors


def _build_vocabulary(vocabularies: dict[str, list[dict[str, object]]]) -> Vocabulary:
    keys = {
        name: tuple(str(e["key"]) for e in vocabularies[name])
        for name in VOCABULARY_NAMES
    }
    takes_value = {
        name: {str(e["key"]): bool(e["takes_value"]) for e in vocabularies[name]}
        for name in VALUE_VOCABULARIES
    }
    settled_by = {str(e["key"]): str(e["settled_by"]) for e in vocabularies["criteria"]}
    prefixes = {str(e["key"]): str(e["prefix"]) for e in vocabularies["id_prefixes"]}
    return Vocabulary(keys, takes_value, settled_by, prefixes)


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
    vocabularies = cast("dict[str, object]", vocabularies)
    errors = _vocabulary_errors(vocabularies)
    if errors:
        return None, errors
    # No error above means every named vocabulary is a list of objects.
    vocabulary = _build_vocabulary(
        cast("dict[str, list[dict[str, object]]]", vocabularies)
    )
    missing = [
        f"{name} lacks the key {key!r}, which the grammar names"
        for name, named in NAMED_KEYS
        for key in named
        if not vocabulary.has(name, key)
    ]
    if missing:
        return None, missing
    return vocabulary, []


MAX_FENCE_INDENT = 3
BLOCK_FIELD = "field"
BLOCK_ITEM = "item"
BLOCK_STRAY = "stray"
BLOCK_HEADING = "heading"
STRAY_FENCE = "a fenced block"


@dataclass
class Collector:
    """The problems and cannot-measure conditions of one run; never module state."""

    problems: list[tuple[int, str, str]] = field(default_factory=list)
    cannot: list[str] = field(default_factory=list)

    def problem(self, line: int, where: str, what: str) -> None:
        self.problems.append((line, where, what))

    def cannot_measure(self, condition: str, what: str) -> None:
        self.cannot.append(f"{condition}: {what}")


@dataclass(frozen=True)
class Line:
    number: int
    text: str
    fence: int  # 0 outside a fence, else the ordinal of the fence it belongs to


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
    # The file line of each line of value, so a problem in one line names its own line.
    numbers: tuple[int, ...] = ()

    def line_at(self, index: int) -> int:
        """The file line of the value's line at index; the block's own line if unknown."""
        return self.numbers[index] if 0 <= index < len(self.numbers) else self.line


@dataclass
class _OpenBlock:
    kind: str
    line: int
    name: str
    parts: list[str]
    numbers: list[int]

    def add(self, number: int, text: str) -> None:
        self.parts.append(text)
        self.numbers.append(number)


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


def _fence_opening(text: str) -> tuple[str, int] | None:
    match = FENCE_OPEN_RE.match(text)
    if match is None:
        return None
    run = match.group(1)
    return run[0], len(run)


def _closes_fence(text: str, fence: tuple[str, int]) -> bool:
    """At most three spaces, the fence character as often or more, then trailing spaces."""
    body = text.rstrip(" ")
    stripped = body.lstrip(" ")
    if not stripped or len(body) - len(stripped) > MAX_FENCE_INDENT:
        return False
    char, count = fence
    return set(stripped) == {char} and len(stripped) >= count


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
        opening = None if in_comment else _fence_opening(raw)
        if opening is not None:
            fence = opening
            ordinal += 1
            lines.append(Line(number, raw, ordinal))
            continue
        text, in_comment = _strip_comments(raw, in_comment)
        lines.append(Line(number, text, 0))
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


def first_section(sections: list[Section], name: str) -> Section | None:
    return next((s for s in sections if s.name == name), None)


def _close_block(open_block: _OpenBlock | None, blocks: list[Block]) -> None:
    """Blank lines at the start and the end of a value are dropped."""
    if open_block is None:
        return
    pairs = list(zip(open_block.numbers, open_block.parts, strict=True))
    while pairs and not pairs[-1][1]:
        pairs.pop()
    while pairs and not pairs[0][1]:
        pairs.pop(0)
    blocks.append(
        Block(
            open_block.kind,
            open_block.line,
            open_block.name,
            "\n".join(part for _number, part in pairs),
            tuple(number for number, _part in pairs),
        )
    )


def _start_block(line: Line) -> _OpenBlock | Block:
    text = line.text
    match = FIELD_RE.match(text)
    if match is not None:
        name, first = match.group(1).strip(), match.group(2).strip()
        return _OpenBlock(BLOCK_FIELD, line.number, name, [first], [line.number])
    match = ITEM_RE.match(text)
    if match is not None:
        first = match.group(1).strip()
        return _OpenBlock(BLOCK_ITEM, line.number, "", [first], [line.number])
    kind = BLOCK_HEADING if heading_of(line) is not None else BLOCK_STRAY
    return Block(kind, line.number, "", text.strip())


def as_item(block: Block) -> Block:
    """A field-shaped line read as a list item: its text is '<Name>: <value>'."""
    if block.kind != BLOCK_FIELD:
        return block
    text = f"{block.name}: {block.value}" if block.value else f"{block.name}:"
    return Block(BLOCK_ITEM, block.line, "", text, block.numbers)


def split_blocks(body: list[Line]) -> list[Block]:
    """Fields and list items with their continuation lines; any other line is a stray.

    A value continues on lines that are blank or indented by two spaces or a tab. A
    fence opened on such a line belongs to the value; a fence opened in the first
    column is one stray block.
    """
    blocks: list[Block] = []
    current: _OpenBlock | None = None
    joined_fence = 0
    seen_fences: set[int] = set()
    for line in body:
        if line.fence:
            if current is not None and line.fence == joined_fence:
                current.add(line.number, line.text.strip())
            elif line.fence not in seen_fences:
                seen_fences.add(line.fence)
                if current is not None and CONTINUATION_RE.match(line.text):
                    joined_fence = line.fence
                    current.add(line.number, line.text.strip())
                else:
                    _close_block(current, blocks)
                    current = None
                    blocks.append(Block(BLOCK_STRAY, line.number, "", STRAY_FENCE))
            continue
        if not line.text.strip():
            if current is not None:
                current.add(line.number, "")
            continue
        if current is not None and CONTINUATION_RE.match(line.text):
            current.add(line.number, line.text.strip())
            continue
        _close_block(current, blocks)
        started = _start_block(line)
        current = started if isinstance(started, _OpenBlock) else None
        if isinstance(started, Block):
            blocks.append(started)
    _close_block(current, blocks)
    return blocks


SNIPPET_LENGTH = 60


@dataclass(frozen=True)
class Context:
    """Everything one run's checks share, passed explicitly."""

    vocabulary: Vocabulary
    collector: Collector
    gate: bool
    source_id: re.Pattern[str]
    source_lead: re.Pattern[str]
    discard_entry: re.Pattern[str]
    finding_id: re.Pattern[str]
    finding_like: re.Pattern[str]
    quote_entry: re.Pattern[str]

    def problem(self, line: int, where: str, what: str) -> None:
        self.collector.problem(line, where, what)


def make_context(vocabulary: Vocabulary, collector: Collector, gate: bool) -> Context:
    prefixes = vocabulary.prefixes
    source = re.escape(prefixes[ID_SOURCE])
    finding = re.escape(prefixes[ID_FINDING])
    person = re.escape(prefixes[ID_PERSON])
    discard = re.escape(prefixes[ID_DISCARD])
    return Context(
        vocabulary=vocabulary,
        collector=collector,
        gate=gate,
        source_id=re.compile(f"{source}{NUMBER_PATTERN}"),
        source_lead=re.compile(f"^({source}{NUMBER_PATTERN})(?!\\d)"),
        discard_entry=re.compile(
            f"^({discard}{NUMBER_PATTERN}) ({source}{NUMBER_PATTERN})(?:\\s+(.*))?$"
        ),
        finding_id=re.compile(f"({finding}|{person}){NUMBER_PATTERN}"),
        finding_like=re.compile(f"^(?:{finding}|{person})\\d"),
        quote_entry=re.compile(
            f'^({source}{NUMBER_PATTERN}): "([^"]+)"'
            '(?: before "([^"]+)")?(?: after "([^"]+)")? \\[([^\\]]+)\\]$'
        ),
    )


def snippet(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= SNIPPET_LENGTH else flat[: SNIPPET_LENGTH - 3] + "..."


def one_line(text: str) -> str:
    return text.replace("\n", " ")


EXPECT_FIELD = "a field line"
EXPECT_ITEM = "a list item"
EXPECT_EITHER = "a field line or a list item"


def report_stray(ctx: Context, block: Block, where: str, expected: str) -> None:
    if block.kind == BLOCK_HEADING:
        text = block.value.lstrip("#").strip()
        if ctx.finding_like.match(text):
            return  # already cannot-measure condition C6
    shown = f"- {block.value}" if block.kind == BLOCK_ITEM else block.value
    ctx.problem(block.line, where, f"not {expected}: {snippet(shown)}")


def collect_fields(
    ctx: Context,
    blocks: list[Block],
    known: tuple[str, ...],
    where: str,
    expected: str = EXPECT_FIELD,
) -> tuple[dict[str, Block], list[Block]]:
    """The known fields (first copy of each) and the list items; strays are problems.

    Where list items are expected too (the Source check), a field-shaped line with an
    unknown name is a list item, as it is in a section of list items only.
    """
    fields: dict[str, Block] = {}
    items: list[Block] = []
    takes_items = expected == EXPECT_EITHER
    for block in blocks:
        if block.kind == BLOCK_FIELD and block.name not in known and takes_items:
            items.append(as_item(block))
        elif block.kind == BLOCK_FIELD:
            if block.name not in known:
                ctx.problem(block.line, where, f"unknown field {block.name!r}")
            elif block.name in fields:
                ctx.problem(
                    block.line, where, f"the field {block.name!r} appears twice"
                )
            else:
                fields[block.name] = block
        elif block.kind == BLOCK_ITEM:
            items.append(block)
        else:
            report_stray(ctx, block, where, expected)
    return fields, items


def reject_items(ctx: Context, items: list[Block], where: str) -> None:
    for item in items:
        report_stray(ctx, item, where, EXPECT_FIELD)


def valid_date(text: str) -> date | None:
    if not DATE_RE.match(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


@dataclass
class ReviewHeader:
    fields: dict[str, Block]
    declared: int | None
    review_date: date | None
    steps: tuple[str, ...]


@dataclass(frozen=True)
class SourceRow:
    id: str
    reference: str
    kind: str
    tier: str
    version: str
    read: str
    notes: str
    line: int


@dataclass
class ProbeInfo:
    state: str | None
    control: str | None
    why_not: str
    paths: list[str]
    discards: int
    line: int


def _check_change_types(ctx: Context, block: Block) -> None:
    seen: list[str] = []
    for part in one_line(block.value).split(","):
        key = part.strip()
        if not ctx.vocabulary.has("change_types", key):
            ctx.problem(
                block.line,
                SECTION_REVIEW,
                f"Change type {key!r} is not a change_types key",
            )
        elif key in seen:
            ctx.problem(
                block.line, SECTION_REVIEW, f"Change type {key!r} appears twice"
            )
        seen.append(key)


def step_key(text: str) -> str:
    """A step as compared: runs of whitespace, line breaks included, as one space; no case."""
    return " ".join(text.split()).casefold()


def parse_critical_steps(ctx: Context, block: Block) -> tuple[str, ...]:
    """The steps a finding's Step may name, each as step_key gives it."""
    value = one_line(block.value).strip()
    if value in (TOUCH_NONE_REGISTERED, TOUCH_NOT_TOUCHED):
        return ()
    steps: list[str] = []
    for entry in value.split(";"):
        touch, colon, step = entry.partition(":")
        touch, step = touch.strip(), step.strip()
        if not colon or touch not in STEP_TOUCHES or not step:
            ctx.problem(
                block.line,
                SECTION_REVIEW,
                f"Critical steps entry {entry.strip()!r} is not '<touch>: <step>' with "
                "the touch direct, indirect or unknown",
            )
            continue
        if step_key(step) in steps:
            ctx.problem(block.line, SECTION_REVIEW, f"the step {step!r} appears twice")
        steps.append(step_key(step))
    return tuple(steps)


def is_relative_path(text: str) -> bool:
    """One line, and no drive, root or home prefix in either path style."""
    return (
        "\n" not in text
        and not PureWindowsPath(text).anchor
        and not text.startswith(HOME_PREFIX)
    )


def _check_review_value(ctx: Context, name: str, block: Block) -> None:
    value = block.value
    if name == F_SLUG and WHITESPACE_RE.search(value):
        ctx.problem(block.line, SECTION_REVIEW, "Slug holds whitespace")
    elif name == F_DATE and valid_date(value) is None:
        ctx.problem(
            block.line, SECTION_REVIEW, f"Date {value!r} is not a YYYY-MM-DD date"
        )
    elif name == F_LEVEL and not ctx.vocabulary.has("levels", value):
        ctx.problem(block.line, SECTION_REVIEW, f"Level {value!r} is not a levels key")
    elif name == F_NEXT_ACTIVITY and not ctx.vocabulary.has("next_activities", value):
        ctx.problem(
            block.line,
            SECTION_REVIEW,
            f"Next activity {value!r} is not a next_activities key",
        )
    elif name == F_CHANGE_TYPE:
        _check_change_types(ctx, block)
    elif name == F_VOCABULARY and not is_relative_path(value):
        ctx.problem(
            block.line,
            SECTION_REVIEW,
            f"Vocabulary {snippet(value)!r} is not a path relative to the project root",
        )


def parse_review(ctx: Context, section: Section) -> ReviewHeader:
    fields, items = collect_fields(
        ctx, split_blocks(section.body), REVIEW_FIELDS, SECTION_REVIEW
    )
    reject_items(ctx, items, SECTION_REVIEW)
    header = ReviewHeader(fields, None, None, ())
    for name in REVIEW_FIELDS:
        block = fields.get(name)
        if name in OPTIONAL_REVIEW_FIELDS and (block is None or not block.value):
            continue
        if name == F_DECLARED:
            if block is None or not DIGITS_RE.match(block.value):
                found = "missing" if block is None else f"{block.value!r}"
                ctx.collector.cannot_measure(
                    "C4", f"Findings declared is not a whole number ({found})"
                )
            else:
                header.declared = int(block.value)
        elif block is None:
            ctx.problem(section.line, SECTION_REVIEW, f"the field {name} is missing")
        elif not block.value:
            ctx.problem(block.line, SECTION_REVIEW, f"the field {name} is empty")
        else:
            _check_review_value(ctx, name, block)
    date_block = fields.get(F_DATE)
    header.review_date = valid_date(date_block.value) if date_block else None
    steps_block = fields.get(F_CRITICAL_STEPS)
    if steps_block is not None and steps_block.value:
        header.steps = parse_critical_steps(ctx, steps_block)
    return header


def split_cells(text: str) -> list[str]:
    """Table cells; an escaped pipe stays inside its cell."""
    body = text.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    cells: list[str] = []
    current: list[str] = []
    index = 0
    while index < len(body):
        if body.startswith("\\|", index):
            current.append("|")
            index += 2
            continue
        if body[index] == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(body[index])
        index += 1
    cells.append("".join(current).strip())
    return cells


def first_table(body: list[Line]) -> list[Line]:
    rows: list[Line] = []
    for line in body:
        if not line.fence and line.text.startswith("|"):
            rows.append(line)
        elif rows:
            break
    return rows


def _check_version(ctx: Context, row: SourceRow) -> None:
    vocabulary = ctx.vocabulary
    if row.version in vocabulary.alone_keys("version_markers"):
        if (
            row.kind not in KINDS_WITHOUT_MARKER
            and row.read not in READS_WITHOUT_MARKER
        ):
            ctx.problem(
                row.line,
                row.id,
                f"Version read {row.version!r} is allowed only for a paste, a verbal "
                "agreement, or a source not opened or not read",
            )
        return
    marker, colon, value = row.version.partition(":")
    if (
        not colon
        or marker not in vocabulary.value_keys("version_markers")
        or not value.strip()
    ):
        ctx.problem(
            row.line, row.id, f"Version read {row.version!r} is not '<marker>:<value>'"
        )


def _valid_reference(vocabulary: Vocabulary, reference: str) -> bool:
    """'<kind>:<value>' for a kind that takes a value; the kind alone for one that does not."""
    kind, colon, value = reference.partition(":")
    if colon:
        return kind in vocabulary.value_keys("source_kinds") and bool(value.strip())
    return reference in vocabulary.alone_keys("source_kinds")


def _check_row(ctx: Context, row: SourceRow, seen: set[str]) -> None:
    vocabulary = ctx.vocabulary
    if not ctx.source_id.fullmatch(row.id):
        ctx.problem(row.line, SECTION_SOURCES, f"Id {row.id!r} is not a source id")
    elif row.id in seen:
        ctx.problem(row.line, row.id, "the id appears twice")
    seen.add(row.id)
    if not _valid_reference(vocabulary, row.reference):
        ctx.problem(
            row.line,
            row.id,
            f"Reference {row.reference!r} is not '<kind>:<value>', or a kind that "
            "takes no value written alone",
        )
    if not vocabulary.has("tiers", row.tier):
        ctx.problem(row.line, row.id, f"Tier {row.tier!r} is not a tiers key")
    elif row.tier == TIER_IMAGE:
        ctx.problem(
            row.line,
            row.id,
            "an image is never a row of its own: cite it inside the row of the source "
            "that holds it, as the Source entry 'S-1 attachment <name>'",
        )
    if not vocabulary.has("read_statuses", row.read):
        ctx.problem(row.line, row.id, f"Read {row.read!r} is not a read_statuses key")
    _check_version(ctx, row)
    if row.read in READS_NEEDING_NOTES and not row.notes:
        ctx.problem(row.line, row.id, f"Notes is required when Read is {row.read}")
    flags = (row.kind == KIND_VERBAL, row.tier == TIER_VERBAL, row.read == READ_RELAYED)
    if any(flags) and not all(flags):
        ctx.problem(
            row.line,
            row.id,
            "the kind verbal, the tier verbal and the Read status relayed go together",
        )


def _table_header(ctx: Context, table: list[Line]) -> list[Line]:
    """Check the header and delimiter rows; return the data rows."""
    if split_cells(table[0].text) != list(SOURCES_HEADER):
        ctx.problem(
            table[0].number,
            SECTION_SOURCES,
            "the header cells are not: " + ", ".join(SOURCES_HEADER),
        )
    rest = table[1:]
    if rest and all(DELIMITER_CELL_RE.match(c) for c in split_cells(rest[0].text)):
        return rest[1:]
    ctx.problem(
        table[0].number,
        SECTION_SOURCES,
        "the header is not followed by a delimiter row",
    )
    return rest


def parse_sources(
    ctx: Context, section: Section, item: Block | None
) -> list[SourceRow]:
    table = first_table(section.body)
    if not table:
        ctx.problem(
            section.line,
            SECTION_SOURCES,
            "no table: each line of the table must begin with | in the first column",
        )
        return []
    rows: list[SourceRow] = []
    seen: set[str] = set()
    for line in _table_header(ctx, table):
        cells = split_cells(line.text)
        if len(cells) != len(SOURCES_HEADER):
            ctx.problem(
                line.number, SECTION_SOURCES, f"a row has {len(cells)} cells, not 6"
            )
            continue
        kind = cells[1].partition(":")[0]
        row = SourceRow(
            cells[0],
            cells[1],
            kind,
            cells[2],
            cells[3],
            cells[4],
            cells[5],
            line.number,
        )
        _check_row(ctx, row, seen)
        rows.append(row)
    mains = [row for row in rows if row.tier == TIER_MAIN]
    if len(mains) != 1:
        ctx.problem(
            section.line,
            SECTION_SOURCES,
            f"{len(mains)} rows have the tier main, not 1",
        )
    elif item is not None and item.value and item.value != mains[0].reference:
        ctx.problem(
            item.line, SECTION_REVIEW, "Item differs from the Reference of the main row"
        )
    return rows


def list_items(ctx: Context, section: Section) -> list[Block]:
    """The list items of a list-only section, other than the single item none.

    A field-shaped line is an item here, with the text '<Name>: <value>'.
    """
    items: list[Block] = []
    for block in split_blocks(section.body):
        if block.kind in (BLOCK_ITEM, BLOCK_FIELD):
            items.append(as_item(block))
        else:
            report_stray(ctx, block, section.name, EXPECT_ITEM)
    if not items:
        ctx.problem(section.line, section.name, "holds no list item; write - none")
    nones = [item for item in items if item.value == NONE_ITEM]
    if nones and len(items) > 1:
        ctx.problem(nones[0].line, section.name, "none must be the only item")
    return [item for item in items if item.value != NONE_ITEM]


def check_source_notes(ctx: Context, section: Section, ids: set[str]) -> None:
    for item in list_items(ctx, section):
        match = ctx.source_lead.match(item.value)
        if match is None:
            ctx.problem(
                item.line,
                SECTION_SOURCE_NOTES,
                "the item does not start with a source id",
            )
        elif match.group(1) not in ids:
            ctx.problem(
                item.line, SECTION_SOURCE_NOTES, f"{match.group(1)} is not in Sources"
            )


def _check_discards(ctx: Context, block: Block, ids: set[str]) -> int:
    """Check each line of Discarded as one entry; return how many lines are not blank."""
    if block.value == NONE_ITEM:
        return 0
    seen: set[str] = set()
    count = 0
    for index, text in enumerate(block.value.split("\n")):
        if not text.strip():
            continue
        count += 1
        line = block.line_at(index)
        match = ctx.discard_entry.match(text.strip())
        if match is None or not match.group(5):
            ctx.problem(
                line,
                SECTION_PROBE,
                f"a discard is not 'D-<n> S-<n> <detail>': {snippet(text)}",
            )
            continue
        if match.group(1) in seen:
            ctx.problem(
                line, SECTION_PROBE, f"the discard id {match.group(1)} appears twice"
            )
        seen.add(match.group(1))
        if match.group(3) not in ids:
            ctx.problem(line, SECTION_PROBE, f"{match.group(3)} is not in Sources")
    return count


def _check_probe_presence(
    ctx: Context, info: ProbeInfo, present: dict[str, Block]
) -> None:
    if info.state is None:
        return
    for name, states in PROBE_FIELD_STATES:
        if info.state in states and name not in present:
            ctx.problem(
                info.line,
                SECTION_PROBE,
                f"{name} is required when State is {info.state}",
            )
        elif info.state not in states and name in present:
            ctx.problem(
                present[name].line,
                SECTION_PROBE,
                f"{name} is not allowed when State is {info.state}",
            )


def parse_probe(ctx: Context, section: Section, ids: set[str]) -> ProbeInfo:
    fields, items = collect_fields(
        ctx, split_blocks(section.body), PROBE_FIELDS, SECTION_PROBE
    )
    reject_items(ctx, items, SECTION_PROBE)
    present = {name: block for name, block in fields.items() if block.value}
    info = ProbeInfo(None, None, "", [], 0, section.line)
    state = present.get(F_STATE)
    if state is None:
        ctx.problem(section.line, SECTION_PROBE, "State is missing or empty")
    elif not ctx.vocabulary.has("probe_states", state.value):
        ctx.problem(
            state.line,
            SECTION_PROBE,
            f"State {state.value!r} is not a probe_states key",
        )
    else:
        info.state = state.value
    if F_READER not in present:
        ctx.problem(section.line, SECTION_PROBE, "Reader is missing or empty")
    _check_probe_presence(ctx, info, present)
    control = present.get(F_CONTROL)
    if control is not None:
        if ctx.vocabulary.has("control_results", control.value):
            info.control = control.value
        else:
            ctx.problem(
                control.line, SECTION_PROBE, f"Control {control.value!r} is not a key"
            )
    why_not = present.get(F_WHY_NOT)
    info.why_not = one_line(why_not.value) if why_not is not None else ""
    paths = present.get(F_PATHS)
    if paths is not None:
        parts = [part.strip() for part in one_line(paths.value).split(";")]
        if not all(parts):
            ctx.problem(paths.line, SECTION_PROBE, "Paths probed has an empty entry")
        info.paths = [part for part in parts if part]
    discarded = present.get(F_DISCARDED)
    if discarded is not None:
        info.discards = _check_discards(ctx, discarded, ids)
    return info


@dataclass(frozen=True)
class QuoteEntry:
    source: str
    exact: str
    before: str | None
    after: str | None
    check: str
    line: int  # the entry's own line, which a problem in it names


@dataclass
class Finding:
    id: str
    is_person: bool
    number: int
    criterion: str
    severity: str
    title: str | None
    line: int
    fields: dict[str, Block] = field(default_factory=dict)
    sources: list[tuple[str, str]] = field(default_factory=list)
    quotes: list[QuoteEntry] = field(default_factory=list)
    readings: list[tuple[str, str]] = field(default_factory=list)
    destinations: list[str] = field(default_factory=list)

    def value(self, name: str) -> str | None:
        """A field's value; an empty field counts as absent."""
        block = self.fields.get(name)
        return block.value if block is not None and block.value else None

    def line_of(self, name: str) -> int:
        block = self.fields.get(name)
        return block.line if block is not None else self.line


REQUIRED = "required"
OPTIONAL = "optional"
FORBIDDEN = "forbidden"
UNTITLED_PARTS = 3
TITLED_PARTS = 4
HEADING_PARTS = (UNTITLED_PARTS, TITLED_PARTS)


def split_findings(section: Section) -> list[tuple[Heading, list[Line]]]:
    """Each heading in Findings opens a finding; text before the first is ignored."""
    chunks: list[tuple[Heading, list[Line]]] = []
    for line in section.body:
        heading = heading_of(line)
        if heading is not None:
            chunks.append((heading, []))
        elif chunks:
            chunks[-1][1].append(line)
    return chunks


def parse_heading(ctx: Context, heading: Heading) -> Finding | None:
    """A finding heading, or None after recording condition C6."""
    if heading.level != FINDING_LEVEL:
        ctx.collector.cannot_measure(
            "C6",
            f"line {heading.line}: a level-{heading.level} heading inside Findings",
        )
        return None
    parts = [part.strip() for part in heading.text.split("|")]
    match = ctx.finding_id.fullmatch(parts[0])
    titled = len(parts) == TITLED_PARTS
    if len(parts) not in HEADING_PARTS or match is None or (titled and not parts[-1]):
        ctx.collector.cannot_measure(
            "C6",
            f"line {heading.line}: the heading {snippet(heading.text)!r} does not parse as "
            "'<id> | <criterion> | <severity>' with an optional ' | <title>'",
        )
        return None
    is_person = match.group(1) == ctx.vocabulary.prefixes[ID_PERSON]
    title = parts[-1] if titled else None
    return Finding(
        parts[0],
        is_person,
        int(match.group(2)),
        parts[1],
        parts[2],
        title,
        heading.line,
    )


def collect_finding_fields(ctx: Context, finding: Finding, body: list[Line]) -> None:
    last_order = -1
    for block in split_blocks(body):
        if block.kind != BLOCK_FIELD:
            report_stray(ctx, block, finding.id, EXPECT_FIELD)
        elif block.name not in FINDING_FIELDS:
            ctx.problem(block.line, finding.id, f"unknown field {block.name!r}")
        elif block.name in finding.fields:
            ctx.problem(
                block.line, finding.id, f"the field {block.name!r} appears twice"
            )
        else:
            order = FINDING_FIELDS.index(block.name)
            if order < last_order:
                ctx.problem(block.line, finding.id, f"{block.name} is out of order")
            last_order = max(last_order, order)
            finding.fields[block.name] = block


def _valid(
    ctx: Context, finding: Finding, name: str, vocabulary_name: str
) -> str | None:
    value = finding.value(name)
    return (
        value
        if value is not None and ctx.vocabulary.has(vocabulary_name, value)
        else None
    )


def _when(actual: str | None, wanted: str) -> str:
    if actual is None:
        return OPTIONAL
    return REQUIRED if actual == wanted else FORBIDDEN


def field_presence(ctx: Context, finding: Finding, name: str) -> tuple[str, str]:
    """Whether a field is required, optional or forbidden, and what decides it."""
    anchor = _valid(ctx, finding, "Anchor", "anchor_types")
    if name in ALWAYS_FIELDS:
        return REQUIRED, ""
    if name == "Quote":
        if anchor in (ANCHOR_IMAGE, ANCHOR_RELAYED):
            return OPTIONAL, ""
        return _when(anchor, ANCHOR_QUOTE), f"the anchor {anchor}"
    if name == "Belongs":
        return _when(anchor, ANCHOR_ABSENT), f"the anchor {anchor}"
    if name == "Image":
        return _when(anchor, ANCHOR_IMAGE), f"the anchor {anchor}"
    if name == "Readings":
        required = finding.criterion == CRITERION_UNAMBIGUITY
        return (REQUIRED if required else OPTIONAL), ""
    if name == "Blocks":
        severity = (
            finding.severity
            if ctx.vocabulary.has("severities", finding.severity)
            else None
        )
        return _when(severity, SEVERITY_BLOCKER), f"the severity {severity}"
    if name == "Proposal":
        form = _valid(ctx, finding, "Form", "forms")
        if form == FORM_QUESTION:
            return OPTIONAL, ""
        return _when(form, FORM_PROPOSAL), f"the form {form}"
    return OPTIONAL, ""


def check_presence(ctx: Context, finding: Finding) -> None:
    for name in FINDING_FIELDS:
        block = finding.fields.get(name)
        rule, decided_by = field_presence(ctx, finding, name)
        if rule == REQUIRED and block is None:
            ctx.problem(finding.line, finding.id, f"{name} is missing")
        elif rule == REQUIRED and block is not None and not block.value:
            ctx.problem(block.line, finding.id, f"{name} is empty")
        elif rule == FORBIDDEN and block is not None and block.value:
            ctx.problem(
                block.line, finding.id, f"{name} is not allowed with {decided_by}"
            )
    if FIELD_DECISION not in finding.fields:
        ctx.problem(finding.line, finding.id, "the Decision line is missing")


KEY_FIELDS = (
    ("Anchor", "anchor_types"),
    ("Form", "forms"),
    ("Addressee", "roles"),
    ("Provenance", "provenance"),
    (FIELD_DECISION, "decisions"),
)


def parse_source_field(ctx: Context, finding: Finding, ids: set[str]) -> None:
    block = finding.fields.get("Source")
    if block is None or not block.value:
        return
    for raw in one_line(block.value).split(";"):
        entry = raw.strip()
        source_id, _space, location = entry.partition(" ")
        if not ctx.source_id.fullmatch(source_id) or not location.strip():
            ctx.problem(
                block.line,
                finding.id,
                f"Source entry {entry!r} is not '<S-id> <where>'",
            )
            continue
        if source_id not in ids:
            ctx.problem(block.line, finding.id, f"{source_id} is not in Sources")
        finding.sources.append((source_id, location.strip()))


def parse_quotes(ctx: Context, finding: Finding) -> None:
    block = finding.fields.get("Quote")
    if block is None or not block.value:
        return
    cited = {source_id for source_id, _ in finding.sources}
    for index, text in enumerate(block.value.split("\n")):
        line = block.line_at(index)
        if not text.strip():
            continue
        match = ctx.quote_entry.match(text.strip())
        if match is None:
            ctx.problem(
                line,
                finding.id,
                f"a quote is not 'S-<n>: \"<text>\" [<check>]': {snippet(text)}",
            )
            continue
        quote = QuoteEntry(
            match.group(1),
            match.group(3),
            match.group(4),
            match.group(5),
            match.group(6),
            line,
        )
        if not ctx.vocabulary.has("quote_checks", quote.check):
            ctx.problem(line, finding.id, f"[{quote.check}] is not a quote_checks key")
        if quote.source not in cited:
            ctx.problem(
                line,
                finding.id,
                f"the quote's source {quote.source} is not cited in Source",
            )
        if (
            quote.check == CHECK_REPEATED
            and quote.before is None
            and quote.after is None
        ):
            ctx.problem(line, finding.id, "a repeated quote needs before or after")
        finding.quotes.append(quote)


def check_image(ctx: Context, finding: Finding) -> None:
    """Image starts with the S- id of the row that holds the image, cited in Source."""
    image = finding.value("Image")
    if image is None:
        return
    line = finding.line_of("Image")
    match = ctx.source_lead.match(image)
    if match is None:
        ctx.problem(
            line,
            finding.id,
            "Image does not start with the S- id of the source that holds the image",
        )
    elif match.group(1) not in {source_id for source_id, _ in finding.sources}:
        ctx.problem(
            line,
            finding.id,
            f"the image's source {match.group(1)} is not cited in Source",
        )


def parse_readings(ctx: Context, finding: Finding) -> None:
    block = finding.fields.get("Readings")
    if block is None or not block.value:
        return
    readings: list[tuple[str, str]] = []
    for index, raw in enumerate(block.value.split(";")):
        label = chr(ord(FIRST_READING_LABEL) + index)
        match = READING_RE.match(raw.strip())
        if match is None or match.group(1) != label or not match.group(2).strip():
            ctx.problem(
                block.line, finding.id, f"reading {index + 1} is not '{label}: <text>'"
            )
            return
        readings.append((label, match.group(2).strip()))
    if len(readings) < MIN_READINGS:
        ctx.problem(block.line, finding.id, "Readings needs at least A and B")
    finding.readings = readings


def check_keys(ctx: Context, finding: Finding) -> None:
    for name, vocabulary_name in KEY_FIELDS:
        value = finding.value(name)
        if value is not None and not ctx.vocabulary.has(vocabulary_name, value):
            ctx.problem(
                finding.line_of(name),
                finding.id,
                f"{name} {value!r} is not a {vocabulary_name} key",
            )


def check_step(ctx: Context, finding: Finding, steps: tuple[str, ...]) -> None:
    step = finding.value("Step")
    if step is None:
        return
    line = finding.line_of("Step")
    if step_key(step) not in steps:
        ctx.problem(
            line,
            finding.id,
            f"Step {snippet(step)!r} is not a direct, indirect or unknown entry of Critical steps",
        )
    severity = finding.severity
    if ctx.vocabulary.has("severities", severity) and severity not in STEP_SEVERITIES:
        ctx.problem(line, finding.id, "a finding with a Step is major or blocker")


def parse_destinations(ctx: Context, finding: Finding) -> None:
    block = finding.fields.get("Destination")
    if block is None or not block.value:
        return
    alone = ctx.vocabulary.alone_keys("destinations")
    with_value = ctx.vocabulary.value_keys("destinations")
    for raw in one_line(block.value).split(","):
        entry = raw.strip()
        key, colon, value = entry.partition(":")
        if colon:
            valid = (
                key in with_value and bool(value) and not WHITESPACE_RE.search(value)
            )
        else:
            valid = entry in alone
        if not valid:
            ctx.problem(
                block.line,
                finding.id,
                f"Destination {entry!r} is not discussion or '<key>:<value>' without whitespace",
            )
        elif entry in finding.destinations:
            ctx.problem(block.line, finding.id, f"Destination {entry!r} appears twice")
        else:
            finding.destinations.append(entry)


def _cites_verbal(finding: Finding, rows_by_id: dict[str, SourceRow]) -> bool:
    return any(
        source_id in rows_by_id and rows_by_id[source_id].kind == KIND_VERBAL
        for source_id, _ in finding.sources
    )


def check_cross_rules(
    ctx: Context, finding: Finding, rows_by_id: dict[str, SourceRow]
) -> None:
    vocabulary = ctx.vocabulary
    form = _valid(ctx, finding, "Form", "forms")
    anchor = _valid(ctx, finding, "Anchor", "anchor_types")
    provenance = _valid(ctx, finding, "Provenance", "provenance")
    settled_by = vocabulary.settled_by.get(finding.criterion)
    problems: list[tuple[str, str]] = []
    if settled_by == SETTLED_BY_ROLE and form is not None and form != FORM_QUESTION:
        problems.append(("Form", "a criterion a role settles takes the form question"))
    if form == FORM_ISSUE and anchor is not None and anchor not in ISSUE_ANCHORS:
        problems.append(("Form", "the form issue needs the anchor quote or section"))
    if finding.criterion == CRITERION_EXPOSURE:
        severity = finding.severity
        if vocabulary.has("severities", severity) and severity != SEVERITY_MAJOR:
            # An empty name has no field, so the problem names the heading's line.
            problems.append(("", "an exposure finding has the severity major"))
        if anchor is not None and anchor != ANCHOR_SECTION:
            problems.append(("Anchor", "an exposure finding needs the anchor section"))
        if finding.destinations and finding.destinations != [DEST_DISCUSSION]:
            problems.append(
                ("Destination", "an exposure finding goes to discussion alone")
            )
    elif anchor == ANCHOR_SECTION:
        problems.append(("Anchor", "the anchor section is for exposure findings only"))
    if anchor == ANCHOR_RELAYED and not _cites_verbal(finding, rows_by_id):
        problems.append(
            ("Source", "the anchor relayed needs a Source entry citing a verbal row")
        )
    if provenance is not None and (provenance == PROV_PERSON) != finding.is_person:
        problems.append(
            ("Provenance", "the provenance person goes with a P- id, and only there")
        )
    if (
        finding.value(FIELD_ANSWER)
        and finding.value(FIELD_DECISION) != DECISION_APPROVE
    ):
        problems.append((FIELD_ANSWER, "an Answer needs the decision approve"))
    for name, what in problems:
        ctx.problem(finding.line_of(name), finding.id, what)


def check_heading_values(ctx: Context, finding: Finding, seen: set[str]) -> None:
    if finding.id in seen:
        ctx.problem(finding.line, finding.id, "the id appears twice")
    seen.add(finding.id)
    if not ctx.vocabulary.has("criteria", finding.criterion):
        ctx.problem(
            finding.line,
            finding.id,
            f"criterion {finding.criterion!r} is not a criteria key",
        )
    if not ctx.vocabulary.has("severities", finding.severity):
        ctx.problem(
            finding.line,
            finding.id,
            f"severity {finding.severity!r} is not a severities key",
        )


def parse_findings(
    ctx: Context, section: Section, rows: list[SourceRow], steps: tuple[str, ...]
) -> list[Finding]:
    rows_by_id = {row.id: row for row in rows}
    ids = set(rows_by_id)
    findings: list[Finding] = []
    seen: set[str] = set()
    for heading, body in split_findings(section):
        finding = parse_heading(ctx, heading)
        if finding is None:
            continue
        check_heading_values(ctx, finding, seen)
        collect_finding_fields(ctx, finding, body)
        check_presence(ctx, finding)
        parse_source_field(ctx, finding, ids)
        parse_quotes(ctx, finding)
        check_image(ctx, finding)
        parse_readings(ctx, finding)
        check_keys(ctx, finding)
        check_step(ctx, finding, steps)
        parse_destinations(ctx, finding)
        check_cross_rules(ctx, finding, rows_by_id)
        findings.append(finding)
    return findings


def check_probe_agreement(
    ctx: Context, probe: ProbeInfo, findings: list[Finding]
) -> None:
    provenances = {finding.value("Provenance") for finding in findings}
    from_probe = PROV_PROBE in provenances or PROV_BOTH in provenances
    state = probe.state
    if state == PROBE_MERGED and not from_probe:
        ctx.problem(
            probe.line,
            SECTION_PROBE,
            "merged needs a finding with provenance probe or both",
        )
    elif state in (PROBE_NO_GAPS, PROBE_NOT_MEASURED, PROBE_DID_NOT_RUN) and from_probe:
        ctx.problem(
            probe.line,
            SECTION_PROBE,
            f"{state} allows no finding with provenance probe or both",
        )
    elif state == PROBE_NOT_BLINDED and PROV_BOTH in provenances:
        ctx.problem(
            probe.line,
            SECTION_PROBE,
            "not-blinded allows the provenance probe, not both",
        )


@dataclass
class SourceCheck:
    checked: str | None
    choice: str | None
    states: dict[str, str]
    line: int


def _check_checked(ctx: Context, block: Block, review_date: date | None) -> None:
    match = DATE_PREFIX_RE.match(block.value)
    day = valid_date(match.group(1)) if match is not None else None
    if day is None:
        ctx.problem(
            block.line,
            SECTION_SOURCE_CHECK,
            "Checked does not start with a YYYY-MM-DD date",
        )
    elif review_date is not None and day < review_date:
        ctx.problem(
            block.line,
            SECTION_SOURCE_CHECK,
            "Checked is earlier than the review's Date",
        )


def is_compared(row: SourceRow) -> bool:
    """A ticket, page or file read during the review, by its current Read, which Step 7
    reads again: unchanged, changed, or read-failed when the fresh read failed or could
    not be attempted."""
    return row.kind in RECHECKED_KINDS and row.read in READS_THAT_READ


def _no_later_version(row: SourceRow) -> str:
    """Why a row has no later version to compare, in words for a problem."""
    if row.kind == KIND_PASTE:
        return "a paste"
    if row.kind == KIND_VERBAL:
        return "an agreement"
    return f"never read: Read is {row.read}"


def _check_state_fits(ctx: Context, item: Block, row: SourceRow, state: str) -> None:
    """R10: a compared row takes unchanged, changed or read-failed; any other row
    takes not-rechecked. A row whose kind or Read is not a key is R3's problem."""
    vocabulary = ctx.vocabulary
    if not vocabulary.has("source_kinds", row.kind) or not vocabulary.has(
        "read_statuses", row.read
    ):
        return
    if is_compared(row) and state not in RECHECK_COMPARED:
        ctx.problem(
            item.line,
            SECTION_SOURCE_CHECK,
            f"{row.id} is a {row.kind} read {row.read}, so it takes unchanged, changed "
            f"or read-failed, not {state!r}",
        )
    elif not is_compared(row) and state != RECHECK_NOT_RECHECKED:
        ctx.problem(
            item.line,
            SECTION_SOURCE_CHECK,
            f"{row.id} has no later version to compare ({_no_later_version(row)}), so "
            f"it takes not-rechecked, not {state!r}",
        )


def _recheck_item(
    ctx: Context, item: Block, rows_by_id: dict[str, SourceRow], states: dict[str, str]
) -> None:
    source_id, colon, rest = one_line(item.value).partition(":")
    source_id = source_id.strip()
    state = rest.split(",", 1)[0].strip()
    where = SECTION_SOURCE_CHECK
    if not colon or not ctx.source_id.fullmatch(source_id):
        ctx.problem(
            item.line, where, f"the item is not 'S-<n>: <state>': {snippet(item.value)}"
        )
    elif source_id not in rows_by_id:
        ctx.problem(item.line, where, f"{source_id} is not in Sources")
    elif source_id in states:
        ctx.problem(item.line, where, f"{source_id} is listed twice")
    elif not ctx.vocabulary.has("recheck_states", state):
        ctx.problem(item.line, where, f"{state!r} is not a recheck_states key")
    else:
        _check_state_fits(ctx, item, rows_by_id[source_id], state)
        states[source_id] = state


def parse_source_check(
    ctx: Context,
    section: Section,
    review_date: date | None,
    rows_by_id: dict[str, SourceRow],
) -> SourceCheck:
    blocks = split_blocks(section.body)
    fields, items = collect_fields(
        ctx, blocks, SOURCE_CHECK_FIELDS, SECTION_SOURCE_CHECK, EXPECT_EITHER
    )
    result = SourceCheck(None, None, {}, section.line)
    checked = fields.get(F_CHECKED)
    if checked is None or not checked.value:
        ctx.problem(section.line, SECTION_SOURCE_CHECK, "Checked is missing or empty")
    else:
        result.checked = checked.value
        _check_checked(ctx, checked, review_date)
    choice = fields.get(F_CHOICE)
    if choice is not None and choice.value:
        if ctx.vocabulary.has("recheck_choices", choice.value):
            result.choice = choice.value
        else:
            ctx.problem(
                choice.line,
                SECTION_SOURCE_CHECK,
                f"Choice {choice.value!r} is not a key",
            )
    for item in items:
        _recheck_item(ctx, item, rows_by_id, result.states)
    return result


def check_missing_in_structure(
    ctx: Context, findings: list[Finding], check: SourceCheck | None
) -> None:
    """Structure mode: a quote tagged missing is fixed before the report is shown,
    unless the Source check marks its source changed. A declined finding is never
    exported, and fixing its quote would clear the decline, so its quote is left as
    found, as G4 leaves it in gate mode."""
    states = check.states if check is not None else {}
    for finding in findings:
        if finding_state(finding) == STATE_DECLINED:
            continue
        for quote in finding.quotes:
            if (
                quote.check == CHECK_MISSING
                and states.get(quote.source) != RECHECK_CHANGED
            ):
                ctx.problem(
                    quote.line,
                    finding.id,
                    f"the quote in {quote.source} is tagged missing, and the Source "
                    f"check does not say {quote.source} changed: fix the quote before "
                    "the report is shown",
                )


def _check_missing_quotes(
    ctx: Context, approved: list[Finding], check: SourceCheck
) -> None:
    for finding in approved:
        for quote in finding.quotes:
            if quote.check != CHECK_MISSING:
                continue
            moved = check.states.get(quote.source) == RECHECK_CHANGED
            if moved and check.choice == CHOICE_CONTINUE:
                continue
            if moved:
                what = (
                    f"the quote in {quote.source} is missing; {quote.source} changed, "
                    "but Choice is not continue"
                )
            else:
                what = (
                    f"the quote in {quote.source} is missing, and the Source check does "
                    f"not say {quote.source} changed: fix the quote (its decision is "
                    "then cleared and the person decides it again) or ask the person to "
                    "decline it"
                )
            ctx.problem(quote.line, finding.id, what)


def gate_checks(
    ctx: Context,
    findings: list[Finding],
    rows: list[SourceRow],
    check: SourceCheck | None,
) -> None:
    undecided = [
        finding for finding in findings if finding.value(FIELD_DECISION) is None
    ]
    if undecided:
        ids = ", ".join(finding.id for finding in undecided)
        ctx.problem(
            undecided[0].line_of(FIELD_DECISION), SECTION_FINDINGS, f"undecided: {ids}"
        )
    approved = [f for f in findings if f.value(FIELD_DECISION) == DECISION_APPROVE]
    if not approved:
        return
    if check is None:
        ctx.problem(
            0,
            SECTION_SOURCE_CHECK,
            "the section is required once a finding is approved",
        )
        return
    missing = [row.id for row in rows if row.id not in check.states]
    if missing:
        ctx.problem(
            check.line, SECTION_SOURCE_CHECK, "no item for " + ", ".join(missing)
        )
    moved = {
        sid for sid, state in check.states.items() if state in RECHECK_NEEDS_CHOICE
    }
    citing = [f.id for f in approved if any(sid in moved for sid, _ in f.sources)]
    if citing and check.choice is None:
        verb = "cites" if len(citing) == 1 else "cite"
        ctx.problem(
            check.line,
            SECTION_SOURCE_CHECK,
            f"Choice is required: {', '.join(citing)} {verb} a source checked changed "
            "or read-failed",
        )
    if check.choice == CHOICE_REVIEW_AGAIN:
        ctx.problem(
            check.line,
            SECTION_SOURCE_CHECK,
            "Choice is review-again: nothing is exported",
        )
    _check_missing_quotes(ctx, approved, check)


def check_sections(ctx: Context, sections: list[Section]) -> None:
    names = [section.name for section in sections]
    if SECTION_REVIEW not in names:
        ctx.collector.cannot_measure("C4", "the section ## Review is missing")
    for name in REQUIRED_SECTIONS:
        if name != SECTION_REVIEW and name not in names:
            ctx.problem(0, name, "the required section is missing")
    for name in NAMED_SECTIONS:
        if names.count(name) > 1:
            ctx.collector.cannot_measure(
                "C7", f"the section ## {name} appears {names.count(name)} times"
            )


def check_misplaced(ctx: Context, lines: list[Line], sections: list[Section]) -> None:
    inside = {
        line.number
        for section in sections
        if section.name == SECTION_FINDINGS
        for line in section.body
    }
    for line in lines:
        heading = heading_of(line)
        if heading is None or not ctx.finding_like.match(heading.text):
            continue
        if heading.level >= FINDING_LEVEL and line.number in inside:
            continue
        ctx.collector.cannot_measure(
            "C6",
            f"line {line.number}: the finding-like heading {snippet(heading.text)!r} is outside ## Findings",
        )


@dataclass
class Parsed:
    review: ReviewHeader | None
    rows: list[SourceRow]
    probe: ProbeInfo | None
    findings: list[Finding]
    not_checked: list[str]
    source_check: SourceCheck | None


def flatten(value: str) -> str:
    return " ".join(part for part in value.split("\n") if part)


def parse_report(ctx: Context, lines: list[Line]) -> Parsed:
    sections = split_sections(lines)
    check_sections(ctx, sections)
    check_misplaced(ctx, lines, sections)
    found = {name: first_section(sections, name) for name in NAMED_SECTIONS}
    review_section = found[SECTION_REVIEW]
    review = parse_review(ctx, review_section) if review_section is not None else None
    sources = found[SECTION_SOURCES]
    item = review.fields.get(F_ITEM) if review is not None else None
    rows = parse_sources(ctx, sources, item) if sources is not None else []
    ids = {row.id for row in rows}
    notes = found[SECTION_SOURCE_NOTES]
    if notes is not None:
        check_source_notes(ctx, notes, ids)
    probe_section = found[SECTION_PROBE]
    probe = parse_probe(ctx, probe_section, ids) if probe_section is not None else None
    findings_section = found[SECTION_FINDINGS]
    steps = review.steps if review is not None else ()
    findings = (
        parse_findings(ctx, findings_section, rows, steps) if findings_section else []
    )
    if probe is not None:
        check_probe_agreement(ctx, probe, findings)
    not_checked_section = found[SECTION_NOT_CHECKED]
    not_checked = (
        [flatten(item.value) for item in list_items(ctx, not_checked_section)]
        if not_checked_section is not None
        else []
    )
    corrections = found[SECTION_CORRECTIONS]
    if corrections is not None:
        list_items(ctx, corrections)
    check_section = found[SECTION_SOURCE_CHECK]
    review_date = review.review_date if review is not None else None
    rows_by_id = {row.id: row for row in rows}
    source_check = (
        parse_source_check(ctx, check_section, review_date, rows_by_id)
        if check_section is not None
        else None
    )
    if ctx.gate:
        gate_checks(ctx, findings, rows, source_check)
    else:
        check_missing_in_structure(ctx, findings, source_check)
    if review is not None and review.declared is not None:
        parsed = sum(1 for finding in findings if not finding.is_person)
        if parsed != review.declared:
            ctx.collector.cannot_measure(
                "C5",
                f"Findings declared is {review.declared} and {parsed} F- findings were parsed",
            )
    return Parsed(review, rows, probe, findings, not_checked, source_check)


# Output text the grammar fixes.
NOT_READ_ITEM = "{id} ({reference}): could not read"
NOT_OPENED_ITEM = "{id} ({reference}): not opened"
UNCHECKED_QUOTE_ITEM = "{id}: quote in {source} not looked for again"
READ_FAILED_ITEM = "{id} ({reference}): could not be read again before export"
BLOCKS_ONE = "({ids} blocks)"
BLOCKS_MANY = "({ids} block)"
WITH_QUESTIONS_DETAIL = "({count} counted, none blocks)"
UNCONFIRMED_DETAIL = "(no finding; see not checked)"
READY_DETAIL = "(no finding; everything listed was checked)"
# kept counts findings with provenance probe or both, not gaps: one gap can make several
# findings and several gaps can match one finding, so kept and discarded need not add up.
PROBE_MERGED_LINE = (
    "probe merged: findings it found {kept}, gaps discarded {discarded}; "
    "paths probed: {paths}"
)
PROBE_ZERO_LINE = "no gaps on the paths probed: {paths}"
PROBE_MISSED_LINE = (
    "probe zero not trusted (the planted gap was missed); paths probed: {paths}"
)
PROBE_NO_CONTROL_LINE = (
    "probe zero not trusted (control not run); paths probed: {paths}"
)
PROBE_NOT_BLINDED_LINE = (
    "probe not blinded: its gaps were checked but are not independent evidence; "
    "paths probed: {paths}"
)
PROBE_NOT_MEASURED_LINE = "probe did not measure: {why}"
PROBE_DID_NOT_RUN_LINE = "probe did not run: {why}"
NOTHING_TO_EXPORT = "nothing to export"
NOT_WRITTEN = "not written"
# In gate mode the counted findings are final only once the gate passes.
GATE_FAILED_VERDICT = "verdict: none (the gate did not pass)"
# Structure mode counts every finding by severity; gate mode counts the approved ones,
# as the export does, and its label says so.
SEVERITY_LABEL = "severity"
SEVERITY_APPROVED_LABEL = "severity (approved)"
PLACEMENT_INLINE = "inline"
PLACEMENT_WHOLE = "whole-item"
PLACEMENT_AGENDA = "agenda"


def finding_state(finding: Finding) -> str | None:
    decision = finding.value(FIELD_DECISION)
    if decision is None:
        return STATE_UNDECIDED
    if decision == DECISION_DECLINE:
        return STATE_DECLINED
    if decision == DECISION_APPROVE:
        return STATE_ANSWERED if finding.value(FIELD_ANSWER) else STATE_OPEN
    return None


def counted_findings(findings: list[Finding], gate: bool) -> list[Finding]:
    """Gate mode counts the approved findings; structure mode every one not declined."""
    if gate:
        return [f for f in findings if finding_state(f) in APPROVED_STATES]
    return [f for f in findings if finding_state(f) != STATE_DECLINED]


def not_checked_list(parsed: Parsed, counted: list[Finding], gate: bool) -> list[str]:
    items = list(parsed.not_checked)
    for row in parsed.rows:
        if row.read == READ_COULD_NOT_READ:
            items.append(NOT_READ_ITEM.format(id=row.id, reference=row.reference))
        elif row.read == READ_NOT_OPENED:
            items.append(NOT_OPENED_ITEM.format(id=row.id, reference=row.reference))
    for finding in counted:
        for quote in finding.quotes:
            if quote.check == CHECK_UNCHECKED:
                items.append(
                    UNCHECKED_QUOTE_ITEM.format(id=finding.id, source=quote.source)
                )
    if gate and parsed.source_check is not None:
        # R10 lets only a compared row (a ticket, page or file read in the review) be
        # read-failed: its fresh read failed or could not be attempted. A row with no
        # later version to compare is not-rechecked, which adds nothing here: a paste or
        # an agreement cannot be read again, and a row never read is listed above already.
        states = parsed.source_check.states
        items.extend(
            READ_FAILED_ITEM.format(id=row.id, reference=row.reference)
            for row in parsed.rows
            if states.get(row.id) == RECHECK_READ_FAILED and is_compared(row)
        )
    return items


def verdict_of(
    counted: list[Finding], not_checked: list[str]
) -> tuple[str, str, list[str]]:
    """The verdict key, its printed detail and the counted blocker ids."""
    blocking = [
        finding.id for finding in counted if finding.severity == SEVERITY_BLOCKER
    ]
    if blocking:
        template = BLOCKS_ONE if len(blocking) == 1 else BLOCKS_MANY
        return VERDICT_NOT_READY, template.format(ids=", ".join(blocking)), blocking
    if counted:
        return (
            VERDICT_WITH_QUESTIONS,
            WITH_QUESTIONS_DETAIL.format(count=len(counted)),
            [],
        )
    if not_checked:
        return VERDICT_UNCONFIRMED, UNCONFIRMED_DETAIL, []
    return VERDICT_READY, READY_DETAIL, []


def probe_line(probe: ProbeInfo | None, findings: list[Finding]) -> str:
    if probe is None or probe.state is None:
        return PROBE_UNKNOWN
    paths = "; ".join(probe.paths)
    if probe.state == PROBE_MERGED:
        kept = sum(
            1 for f in findings if f.value("Provenance") in (PROV_PROBE, PROV_BOTH)
        )
        return PROBE_MERGED_LINE.format(
            kept=kept, discarded=probe.discards, paths=paths
        )
    if probe.state == PROBE_NO_GAPS:
        if probe.control == CONTROL_REPORTED:
            return PROBE_ZERO_LINE.format(paths=paths)
        if probe.control == CONTROL_MISSED:
            return PROBE_MISSED_LINE.format(paths=paths)
        return PROBE_NO_CONTROL_LINE.format(paths=paths)
    if probe.state == PROBE_NOT_BLINDED:
        return PROBE_NOT_BLINDED_LINE.format(paths=paths)
    if probe.state == PROBE_NOT_MEASURED:
        return PROBE_NOT_MEASURED_LINE.format(why=probe.why_not)
    return PROBE_DID_NOT_RUN_LINE.format(why=probe.why_not)


def criteria_counts(
    vocabulary: Vocabulary, findings: list[Finding]
) -> dict[str, dict[str, int]]:
    """Approved and declined per criterion that has findings, in vocabulary order."""
    counts: dict[str, dict[str, int]] = {}
    for key in vocabulary.keys["criteria"]:
        having = [f for f in findings if f.criterion == key]
        if having:
            counts[key] = {
                "approved": sum(
                    1 for f in having if finding_state(f) in APPROVED_STATES
                ),
                "declined": sum(
                    1 for f in having if finding_state(f) == STATE_DECLINED
                ),
            }
    return counts


def _quote_export(quote: QuoteEntry) -> dict[str, object]:
    return {
        "source": quote.source,
        "exact": quote.exact,
        "before": quote.before,
        "after": quote.after,
        "check": quote.check,
    }


def not_confirmed(state: str | None, kind: str | None) -> bool:
    """A cited row that sets not_rechecked: one whose fresh read failed or could not be
    attempted, or a ticket, page or file never read. A paste or an agreement has no
    later version to compare, so it never sets the flag."""
    if state == RECHECK_READ_FAILED:
        return True
    return state == RECHECK_NOT_RECHECKED and kind in RECHECKED_KINDS


def finding_export(
    finding: Finding,
    placement: tuple[str, int | None],
    states: dict[str, str],
    kinds: dict[str, str],
) -> dict[str, object]:
    cited = [source_id for source_id, _ in finding.sources]
    value = finding.value
    return {
        "id": finding.id,
        "criterion": finding.criterion,
        "severity": finding.severity,
        "title": finding.title,
        "form": value("Form"),
        "addressee": value("Addressee"),
        "provenance": value("Provenance"),
        "sources": [{"id": sid, "location": where} for sid, where in finding.sources],
        "anchor": {
            "type": value("Anchor"),
            "quotes": [_quote_export(quote) for quote in finding.quotes],
            "belongs": value("Belongs"),
            "image": value("Image"),
        },
        "problem": value("Problem"),
        "readings": [
            {"label": label, "text": text} for label, text in finding.readings
        ],
        "table": value("Table"),
        "reason": value("Reason"),
        "blocks": value("Blocks"),
        "step": value("Step"),
        "ask": value("Ask"),
        "proposal": value("Proposal"),
        "rewrite": value("Rewrite"),
        "note": value("Note"),
        "placement": placement[0],
        "inline_quote": placement[1],
        "source_changed": any(states.get(sid) == RECHECK_CHANGED for sid in cited),
        "not_rechecked": any(
            not_confirmed(states.get(sid), kinds.get(sid)) for sid in cited
        ),
    }


def placement_in(
    finding: Finding, destination: str, rows: list[SourceRow], states: dict[str, str]
) -> tuple[str, int | None]:
    if destination.partition(":")[0] != DEST_PAGE:
        return PLACEMENT_WHOLE, None
    on_page = {row.id for row in rows if row.reference == destination}
    for index, quote in enumerate(finding.quotes):
        if (
            quote.source in on_page
            and quote.check == CHECK_UNIQUE
            and states.get(quote.source) == RECHECK_UNCHANGED
        ):
            return PLACEMENT_INLINE, index
    return PLACEMENT_WHOLE, None


def export_order(vocabulary: Vocabulary, findings: list[Finding]) -> list[Finding]:
    severities = vocabulary.keys["severities"]
    return sorted(
        findings, key=lambda f: (severities.index(f.severity), f.is_person, f.number)
    )


def build_groups(
    ctx: Context, parsed: Parsed, approved: list[Finding], states: dict[str, str]
) -> tuple[list[dict[str, object]], list[dict[str, object]], set[str]]:
    """The destination groups, the agenda, and the ids of every finding they reach."""
    alone = ctx.vocabulary.alone_keys("destinations")
    order: list[str] = []
    for finding in parsed.findings:
        order.extend(
            d for d in finding.destinations if d not in alone and d not in order
        )
    register = [row.id for row in parsed.rows]
    kinds = {row.id: row.kind for row in parsed.rows}
    groups: list[dict[str, object]] = []
    reached: set[str] = set()
    for destination in order:
        members = export_order(
            ctx.vocabulary, [f for f in approved if destination in f.destinations]
        )
        if not members:
            continue
        kind, _colon, value = destination.partition(":")
        cited = {sid for finding in members for sid, _ in finding.sources}
        groups.append(
            {
                "destination": destination,
                "kind": kind,
                "value": value,
                "total": len(members),
                "blocking": sum(1 for f in members if f.severity == SEVERITY_BLOCKER),
                "reviewed_against": [sid for sid in register if sid in cited],
                "findings": [
                    finding_export(
                        f,
                        placement_in(f, destination, parsed.rows, states),
                        states,
                        kinds,
                    )
                    for f in members
                ],
            }
        )
        reached.update(f.id for f in members)
    on_agenda = [f for f in approved if any(d in alone for d in f.destinations)]
    agenda = [
        finding_export(f, (PLACEMENT_AGENDA, None), states, kinds)
        for f in export_order(ctx.vocabulary, on_agenda)
    ]
    reached.update(f.id for f in on_agenda)
    return groups, agenda, reached


def build_export(
    ctx: Context,
    report_path: str,
    parsed: Parsed,
    verdict: tuple[str, str, list[str]],
    extras: tuple[int, str, list[str]],
) -> tuple[dict[str, object], list[str]]:
    """The export object and the ids of approved findings it would lose (C8)."""
    counted, probe_text, not_checked = extras
    check = parsed.source_check
    states = check.states if check is not None else {}
    approved = [f for f in parsed.findings if finding_state(f) in APPROVED_STATES]
    groups, agenda, reached = build_groups(ctx, parsed, approved, states)
    review = parsed.review
    fields = review.fields if review is not None else {}
    severities = ctx.vocabulary.keys["severities"]
    export: dict[str, object] = {
        "format": EXPORT_FORMAT,
        "report": report_path,
        "item": fields[F_ITEM].value if F_ITEM in fields else None,
        "slug": fields[F_SLUG].value if F_SLUG in fields else None,
        "date": fields[F_DATE].value if F_DATE in fields else None,
        "checked": check.checked if check is not None else None,
        "choice": check.choice if check is not None else None,
        "verdict": {
            "key": verdict[0],
            "blocking": verdict[2],
            "counted": counted,
            "probe": probe_text,
            "not_checked": not_checked,
        },
        "counts": {
            "findings": len(parsed.findings),
            "approved": len(approved),
            "declined": sum(
                1 for f in parsed.findings if finding_state(f) == STATE_DECLINED
            ),
            "severity": {
                key: sum(1 for f in approved if f.severity == key) for key in severities
            },
            "criteria": criteria_counts(ctx.vocabulary, parsed.findings),
        },
        "sources": [
            {
                "id": row.id,
                "reference": row.reference,
                "tier": row.tier,
                "version": row.version,
                "read": row.read,
                "recheck": states.get(row.id) if check is not None else None,
            }
            for row in parsed.rows
        ],
        "destinations": groups,
        "agenda": agenda,
        "nothing_to_export": not approved,
    }
    return export, [f.id for f in approved if f.id not in reached]


def count_line(label: str, keys: tuple[str, ...], values: list[str | None]) -> str:
    return f"{label}: " + ", ".join(f"{key} {values.count(key)}" for key in keys)


def severity_line(ctx: Context, findings: list[Finding]) -> str:
    """Every finding by severity in structure mode; the approved ones in gate mode."""
    keys = ctx.vocabulary.keys["severities"]
    if ctx.gate:
        approved: list[str | None] = [
            f.severity for f in findings if finding_state(f) in APPROVED_STATES
        ]
        return count_line(SEVERITY_APPROVED_LABEL, keys, approved)
    every: list[str | None] = [f.severity for f in findings]
    return count_line(SEVERITY_LABEL, keys, every)


def summary_lines(
    ctx: Context,
    parsed: Parsed,
    verdict: tuple[str, str, list[str]],
    extras: tuple[int, str, list[str]],
) -> list[str]:
    _counted, probe_text, not_checked = extras
    keys = ctx.vocabulary.keys
    findings = parsed.findings
    declared = parsed.review.declared if parsed.review is not None else None
    reviewed = sum(1 for f in findings if not f.is_person)
    if not ctx.gate:
        verdict_line = f"verdict (provisional): {verdict[0]} {verdict[1]}"
    elif ctx.collector.problems or ctx.collector.cannot:
        verdict_line = GATE_FAILED_VERDICT
    else:
        verdict_line = f"verdict: {verdict[0]} {verdict[1]}"
    lines = [
        f"mode: {MODE_GATE if ctx.gate else MODE_STRUCTURE}",
        f"findings: declared {UNKNOWN if declared is None else declared}, parsed {reviewed}, "
        f"person {len(findings) - reviewed}",
        severity_line(ctx, findings),
        count_line(
            "state", keys["finding_states"], [finding_state(f) for f in findings]
        ),
        count_line(
            "provenance", keys["provenance"], [f.value("Provenance") for f in findings]
        ),
        f"probe: {probe_text}",
        verdict_line,
    ]
    lines.extend(f"not checked: {item}" for item in not_checked or [NONE_ITEM])
    problems = sorted(ctx.collector.problems, key=lambda p: p[0])
    lines.append(f"problems: {len(problems)}")
    lines.extend(
        f"problem: line {line}: {where}: {what}" for line, where, what in problems
    )
    if ctx.gate:
        criteria = criteria_counts(ctx.vocabulary, findings)
        parts = [
            f"{k} approved {v['approved']} declined {v['declined']}"
            for k, v in criteria.items()
        ]
        lines.append("criteria: " + ("; ".join(parts) if parts else NONE_ITEM))
    return lines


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
        help="a team's own copy of vocabulary.json, used in place of the one the "
        "Review header names and of the one beside the script",
    )
    parser.add_argument(
        "--hash",
        action=_Once,
        dest="hash_file",
        help="print this file's version marker as the source register writes it, "
        "and check no report",
    )
    parser.add_argument("report", nargs="?", help="the report file")
    args = parser.parse_args(argv)
    if args.hash_file is not None:
        if args.mode or args.export or args.vocabulary or args.report:
            raise InvocationError("--hash takes no other option and no report")
        return args
    if not args.mode:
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
    with / between its parts, when the report lies under it; else the path as given.

    Run from the project root, as the skill runs it, this keeps the machine's folders,
    a home folder that names a person among them, out of a file a project may commit.
    """
    try:
        inside = Path(report).resolve().relative_to(Path.cwd().resolve())
    except (OSError, RuntimeError, ValueError):
        return report
    return inside.as_posix()


def write_export(path: Path, export: dict[str, object], collector: Collector) -> bool:
    try:
        path.write_text(
            json.dumps(export, indent=JSON_INDENT, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    except OSError as exc:
        collector.cannot_measure(
            "C9",
            f"the export file {path} could not be written ({exc.__class__.__name__})",
        )
        return False
    return True


def run(args: argparse.Namespace, vocabulary: Vocabulary, raw_lines: list[str]) -> int:
    collector = Collector()
    ctx = make_context(vocabulary, collector, args.mode == MODE_GATE)
    parsed = parse_report(ctx, scan_lines(raw_lines))
    counted = counted_findings(parsed.findings, ctx.gate)
    not_checked = not_checked_list(parsed, counted, ctx.gate)
    verdict = verdict_of(counted, not_checked)
    extras = (len(counted), probe_line(parsed.probe, parsed.findings), not_checked)
    export_text = NOT_WRITTEN
    if ctx.gate and not collector.problems and not collector.cannot:
        report_path = exported_report_path(args.report)
        export, lost = build_export(ctx, report_path, parsed, verdict, extras)
        if lost:
            collector.cannot_measure("C8", "the export would lose " + ", ".join(lost))
        elif write_export(Path(args.export), export, collector):
            export_text = (
                NOTHING_TO_EXPORT if export["nothing_to_export"] else args.export
            )
    lines = summary_lines(ctx, parsed, verdict, extras)
    for condition in collector.cannot:
        print(f"cannot measure: {condition}")
    for line in lines:
        print(line)
    if ctx.gate:
        print(f"export: {export_text}")
    if collector.cannot:
        return EXIT_CANNOT_MEASURE
    return EXIT_PROBLEMS if collector.problems else EXIT_CLEAN


def print_hash(path: Path) -> int:
    """Print hash:<first 12 hex characters of the SHA-256 of the file's bytes>."""
    try:
        if not path.is_file():
            print(f"cannot measure: C2: {path} is missing or is not a file")
            return EXIT_CANNOT_MEASURE
        data = path.read_bytes()
    except OSError as exc:
        reason = exc.__class__.__name__
        print(f"cannot measure: C2: {path} could not be read ({reason})")
        return EXIT_CANNOT_MEASURE
    print(f"{HASH_MARKER}:{hashlib.sha256(data).hexdigest()[:HASH_LENGTH]}")
    return EXIT_CLEAN


def header_vocabulary(raw_lines: list[str]) -> str | None:
    """The Vocabulary the first Review section names, read before any vocabulary is.

    Reading fields needs no vocabulary, so this runs on the same fences, comments,
    sections and blocks the checks read; parse_review judges the value later.
    """
    review = first_section(split_sections(scan_lines(raw_lines)), SECTION_REVIEW)
    if review is None:
        return None
    for block in split_blocks(review.body):
        if block.kind == BLOCK_FIELD and block.name == F_VOCABULARY:
            return block.value or None
    return None


# Copies of this helper live in test-case-review's check_case_review.py and release-readiness's check_release_readiness.py: change all three, or file a task naming
# each unchanged copy, and probe the comments being copied as well as the code.
def choose_vocabulary(
    option: str | None, raw_lines: list[str] | None
) -> tuple[Path, str, str]:
    """The vocabulary file, as shown, and its origin: --vocabulary, then the Review
    header's Vocabulary (relative to the working directory), then the shipped file.

    The header's value is judged before it is opened: one that is not a one-line
    relative path is R2's problem in the report, so the shipped file is read and the
    run goes on to report it, instead of stopping at C3 on a path the report got wrong.
    """
    if option:
        return Path(option), option, ORIGIN_OPTION
    named = header_vocabulary(raw_lines) if raw_lines is not None else None
    if named is not None and is_relative_path(named):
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
    if args.hash_file is not None:
        return print_hash(Path(args.hash_file))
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
