#!/usr/bin/env python3
"""Check a test-case-review report against its grammar, gate its export, hash a case
body, and check a baseline reader's reply for leaks.

The contract is references/checker.md, and the report grammar it checks is section 3 of
references/report-format.md. Every closed vocabulary comes from the file --vocabulary
names, else from the file the report's Review header names in its Vocabulary field (a
one-line path relative to the working directory, the project root; any other value is a
problem in the report, and the shipped file is read), else from vocabulary.json beside
this script. The checker reads the report and never writes to it. It needs Python 3.11
or newer.

USAGE
-----
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --mode structure <report>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --mode gate --export <export.json> <report>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --mode structure --vocabulary <vocabulary.json> <report>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --hash <file>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --hash -
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --leak-check
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --leak-check --input <file>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --leak-check --input-dir <folder>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --leak-check --input-dir <folder> --show-text
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/check_case_review.py" --locate "<location>"

Structure mode checks the grammar and prints the derived counts and a provisional
verdict; empty decisions are allowed. Gate mode adds the gate checks (every finding
decided, the Recheck complete) and, on exit 0 only, writes the export file. Run it from
the project root with paths relative to it: the export records the report's path
relative to the working directory when the report lies under it, else as given.
--hash prints the version marker both registers write, hash:<first 12 hex characters of
the SHA-256>, for a file's bytes unchanged or, given -, for the body on standard input
with a leading UTF-8 byte-order mark dropped, CRLF and CR read as LF and the trailing
newlines removed, so one body piped two ways has one marker. --leak-check reads one JSON
object from standard input or from the file --input names, or the plain text files of
the folder --input-dir names (reader-input.txt, reply.txt, cases/RC-<n>.txt and an
optional earlier-ids.txt; a file or folder made new and empty, and deleted at once: it
holds case text), and reports the signals of the cases that show in the baseline reader's
reply and not in its input. By default a hit line locates a leaking sequence or value by
its case, the part read and its word or token numbers; --show-text prints the words.
--locate takes such a location, words <first> to <last> or token <n>, and the part it
names on standard input, and prints those words, lowercased and joined by one space, or
that token, counted as the leak check counts them.

Standard output carries the lines checker.md fixes. Standard error carries the scan
surface: which report and vocabulary were read, from where, and how many lines.

EXIT CODES
    0  clean; in gate mode the export is written ("nothing to export" when no finding
       is approved, and the file is still written); with --hash, the marker is printed;
       with --leak-check, no leak was found; with --locate, the words or the token are
       printed
    1  problems, each printed with its line number; with --leak-check, a leak
    2  cannot measure, which is never a pass (conditions C1 to C12 in checker.md). Exit 2
       takes precedence over exit 1. In gate mode the verdict is printed only on exit 0.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path, PureWindowsPath
from typing import BinaryIO, NoReturn, cast

VOCABULARY_FILE = "vocabulary.json"
# Where the vocabulary came from, as the scan line on standard error names it.
ORIGIN_OPTION = "--vocabulary"
ORIGIN_HEADER = "the Review header"
ORIGIN_SHIPPED = "the file beside the script"
# --hash prints the marker exactly as both registers write it: hash:<first 12 hex>.
HASH_MARKER = "hash"
HASH_LENGTH = 12
STDIN_ARGUMENT = "-"
HOME_PREFIX = "~"
EXIT_CLEAN = 0
EXIT_PROBLEMS = 1
EXIT_CANNOT_MEASURE = 2
MODE_STRUCTURE = "structure"
MODE_GATE = "gate"
MODES = (MODE_STRUCTURE, MODE_GATE)
EXPORT_FORMAT = 1
LEAK_FORMAT = 1
# Where the leak-check input came from, as a cannot-measure line names it.
LEAK_SOURCE_STDIN = "standard input"
LEAK_SOURCE_FILE = "the input file"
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
    "baseline_states",
    "independence",
    "leak_results",
    "control_results",
    "condition_classes",
    "bands",
    "discard_reasons",
    "coverage_states",
    "partial_missing",
    "annotations",
    "case_kinds",
    "case_statuses",
    "case_reads",
    "trigger_states",
    "earlier_states",
    "house_standards",
    "change_types",
    "touches",
    "source_kinds",
    "tiers",
    "read_statuses",
    "version_markers",
    "id_prefixes",
)
VALUE_VOCABULARIES = ("destinations", "source_kinds", "version_markers")
CRITERION_SCOPES = ("coverage", "requirements", "case", "suite", "exposure")
SCOPE_CASE = "case"
SETTLED_BY_TEXT = "text"
SETTLED_BY_ROLE = "role"
SETTLED_BY_VALUES = (SETTLED_BY_TEXT, SETTLED_BY_ROLE)

# Keys the grammar gives a meaning to. The vocabulary file holds them; these names bind
# the rules to them, and a file that lacks one is broken (C3), because the rule keyed to
# it would otherwise go silent.
CRIT_COVERAGE = "coverage"
CRIT_TRACEABILITY = "traceability"
CRIT_REQUIREMENTS = "requirements"
CRIT_DUPLICATE = "duplicate"
CRIT_CONTRADICTION = "contradiction"
CRIT_CHAIN = "chain"
CRIT_PARKING = "parking"
CRIT_PLACEMENT = "placement"
CRIT_HOUSE = "house"
CRIT_EXPOSURE = "exposure"
SEVERITY_BLOCKER = "blocker"
SEVERITY_MAJOR = "major"
STEP_SEVERITIES = (SEVERITY_BLOCKER, SEVERITY_MAJOR)
FORM_QUESTION = "question"
FORM_PROPOSAL = "proposal"
FORM_ISSUE = "issue"
MATRIX_FORMS = (FORM_PROPOSAL, FORM_QUESTION)
ANCHOR_CASE = "case"
ANCHOR_UNMATCHED = "unmatched"
ANCHOR_CONDITION = "condition"
ANCHOR_SOURCE = "source"
ANCHOR_ABSENT = "absent"
ANCHOR_FIELD = "field"
ISSUE_ANCHORS = (ANCHOR_CASE, ANCHOR_SOURCE, ANCHOR_FIELD)
DEST_CASE = "case"
DEST_DISCUSSION = "discussion"
# Not a key the vocabulary must hold: it only decides inline placement in the export.
DEST_PAGE = "page"
DECISION_APPROVE = "approve"
DECISION_DECLINE = "decline"
PROV_BASELINE = "baseline"
PROV_PERSON = "person"
BASELINE_CRITERIA = (CRIT_COVERAGE, CRIT_TRACEABILITY, CRIT_REQUIREMENTS)
CHECK_UNIQUE = "unique"
CHECK_REPEATED = "repeated"
CHECK_MISSING = "missing"
CHECK_UNCHECKED = "unchecked"
STATE_UNDECIDED = "undecided"
STATE_DECLINED = "declined"
STATE_OPEN = "open"
STATE_ANSWERED = "answered"
APPROVED_STATES = (STATE_OPEN, STATE_ANSWERED)
VERDICT_NEEDS_REWORK = "needs-rework"
VERDICT_AFTER_FIXES = "ready-after-fixes"
VERDICT_UNCONFIRMED = "unconfirmed"
VERDICT_READY = "ready"
RECHECK_UNCHANGED = "unchanged"
RECHECK_CHANGED = "changed"
RECHECK_READ_FAILED = "read-failed"
RECHECK_REMOVED = "removed"
RECHECK_NOT_RECHECKED = "not-rechecked"
# A row in one of these states may differ from what the review read: an approved
# finding that cites one needs the person's Choice (G3).
RECHECK_NEEDS_CHOICE = (RECHECK_CHANGED, RECHECK_READ_FAILED, RECHECK_REMOVED)
# The states of a row read during the review, which Step 8 reads again (R15).
RECHECK_COMPARED = (RECHECK_UNCHANGED, RECHECK_CHANGED, RECHECK_READ_FAILED)
# A case read during the review may also be gone from its tool or file when the fresh
# read itself worked; a source that cannot be found stays read-failed (R15).
RECHECK_CASE_COMPARED = (*RECHECK_COMPARED, RECHECK_REMOVED)
CHOICE_CONTINUE = "continue"
CHOICE_REVIEW_AGAIN = "review-again"
BASE_BUILT = "built"
BASE_NOT_BLINDED = "not-blinded"
BASE_ALL_REJECTED = "all-rejected"
BASE_NOT_MEASURED = "not-measured"
BASE_DID_NOT_RUN = "did-not-run"
# The states that keep conditions: the condition table and the matrix belong to them.
STATES_WITH_CONDITIONS = (BASE_BUILT, BASE_NOT_BLINDED)
INDEPENDENT = "independent"
SOME_INDEPENDENCE = "some-independence"
LEAK_CLEAN = "clean"
LEAK_FOUND = "leak"
LEAK_EXPLAINED = "explained"
LEAK_NOT_RUN = "not-run"
# The Leak check keys each Baseline State takes: a built baseline is clean, or explained
# (the person ruled every hit a derivation from the reader's input); a not-blinded one
# found a leak, or could not run the check, so its baseline is not independent.
LEAKS_BY_STATE: dict[str, tuple[str, ...]] = {
    BASE_BUILT: (LEAK_CLEAN, LEAK_EXPLAINED),
    BASE_NOT_BLINDED: (LEAK_FOUND, LEAK_NOT_RUN),
}
LEAK_MISMATCH: dict[str, str] = {
    BASE_BUILT: (
        "the state built needs the leak check clean or explained, and a leak or a "
        "check not run needs the state not-blinded"
    ),
    BASE_NOT_BLINDED: (
        "the state not-blinded needs the leak check leak or not-run, and a clean or "
        "explained check needs the state built"
    ),
}
CONTROL_REPORTED = "reported"
CONTROL_MISSED = "missed"
CONTROL_NOT_RUN = "not-run"
CONTROL_NOT_REQUIRED = "not-required"
# The Control a matrix whose every row is covered takes; any other matrix takes
# not-required.
CONTROLS_WHEN_ALL_COVERED = (CONTROL_REPORTED, CONTROL_MISSED, CONTROL_NOT_RUN)
COV_COVERED = "covered"
COV_PARTIAL = "partial"
COV_NOT_COVERED = "not-covered"
COV_NOT_CHECKED = "not-checked"
# A condition sits in a partial or not-covered row when a finding lists it (R13).
COV_GAP_STATES = (COV_PARTIAL, COV_NOT_COVERED)
CASE_READ_FULL = "full"
CASE_READ_PARTIAL = "partial"
CASE_READ_UNCHANGED = "unchanged"
CASE_READ_LISTED = "listed"
CASE_READ_COULD_NOT = "could-not-read"
# A case read in one of these ways has a body behind its hash (R5) and can cover.
CASE_READS_WITH_BODY = (CASE_READ_FULL, CASE_READ_PARTIAL, CASE_READ_UNCHANGED)
CASE_READS_WITHOUT_BODY = (CASE_READ_LISTED, CASE_READ_COULD_NOT)
CASE_READS_NEEDING_NOTES = (CASE_READ_PARTIAL, CASE_READ_LISTED, CASE_READ_COULD_NOT)
# not-covered needs every active case read in full or unchanged (R7).
CASE_READS_COMPLETE = (CASE_READ_FULL, CASE_READ_UNCHANGED)
EARLIER_FIXED = "fixed"
EARLIER_PARTLY_FIXED = "partly-fixed"
EARLIER_NOT_FIXED = "not-fixed"
EARLIER_NO_LONGER = "no-longer-applicable"
EARLIER_NEEDING_EVIDENCE = (EARLIER_PARTLY_FIXED, EARLIER_NO_LONGER)
# The earlier findings a re-review carries into its own report as new findings (R16).
EARLIER_CARRIED = (EARLIER_NOT_FIXED, EARLIER_PARTLY_FIXED)
HOUSE_NONE = "none"
HOUSE_KIT = "kit"
HOUSE_TEAM = "team"
TOUCH_NONE_REGISTERED = "none-registered"
TOUCH_NOT_TOUCHED = "not-touched"
STEP_TOUCHES = ("direct", "indirect", "unknown")
KIND_TICKET = "ticket"
KIND_PAGE = "page"
KIND_FILE = "file"
KIND_PASTE = "paste"
KIND_VERBAL = "verbal"
KINDS_WITHOUT_MARKER = (KIND_PASTE, KIND_VERBAL)
# The source kinds whose version marker can be read again at Step 8.
RECHECKED_KINDS = (KIND_TICKET, KIND_PAGE, KIND_FILE)
TIER_MAIN = "main"
TIER_VERBAL = "verbal"
TIER_IMAGE = "image"
READ_FULL = "full"
READ_PARTIAL = "partial"
READ_TITLE_ONLY = "title-only"
READ_NOT_OPENED = "not-opened"
READ_COULD_NOT_READ = "could-not-read"
READ_RELAYED = "relayed"
READS_WITHOUT_MARKER = (READ_NOT_OPENED, READ_COULD_NOT_READ)
READS_NEEDING_NOTES = (READ_PARTIAL, READ_NOT_OPENED, READ_COULD_NOT_READ, READ_RELAYED)
# A source read in one of these ways holds a version marker, so Step 8 compares it.
READS_THAT_READ = (READ_FULL, READ_PARTIAL, READ_TITLE_ONLY)
MARKER_REV = "rev"
MARKER_UPDATED = "updated"
MARKER_NONE = "none"
# A case's Version read is the tool's stamp (R5), never a content hash.
CASE_MARKERS = (MARKER_REV, MARKER_UPDATED)
CLASS_STATED = "stated"
CLASS_DERIVED = "derived"
BAND_HIGH = "high"
ANNOTATION_PARKED = "parked"
ANNOTATION_BLOCKED = "blocked"
ANNOTATION_ACCEPTED = "accepted"
KIND_AUTOMATED = "automated"
STATUS_ACTIVE = "active"
TRIGGER_NONE = "none"
TRIGGER_FIRED = "fired"
TRIGGERS_NEEDING_A_FINDING = (TRIGGER_NONE, TRIGGER_FIRED)
ID_FINDING = "finding"
ID_PERSON = "person"
ID_SOURCE = "source"
ID_CASE = "case"
ID_CONDITION = "condition"
ID_DISCARD = "discard"

NAMED_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "criteria",
        (
            CRIT_COVERAGE,
            CRIT_TRACEABILITY,
            CRIT_REQUIREMENTS,
            CRIT_DUPLICATE,
            CRIT_CONTRADICTION,
            CRIT_CHAIN,
            CRIT_PARKING,
            CRIT_PLACEMENT,
            CRIT_HOUSE,
            CRIT_EXPOSURE,
        ),
    ),
    ("severities", STEP_SEVERITIES),
    ("forms", (FORM_QUESTION, FORM_PROPOSAL, FORM_ISSUE)),
    (
        "anchor_types",
        (
            ANCHOR_CASE,
            ANCHOR_UNMATCHED,
            ANCHOR_CONDITION,
            ANCHOR_SOURCE,
            ANCHOR_ABSENT,
            ANCHOR_FIELD,
        ),
    ),
    ("destinations", (DEST_CASE, DEST_DISCUSSION)),
    ("decisions", (DECISION_APPROVE, DECISION_DECLINE)),
    ("provenance", (PROV_BASELINE, PROV_PERSON)),
    ("quote_checks", (CHECK_UNIQUE, CHECK_REPEATED, CHECK_MISSING, CHECK_UNCHECKED)),
    (
        "finding_states",
        (STATE_UNDECIDED, STATE_DECLINED, STATE_OPEN, STATE_ANSWERED),
    ),
    (
        "verdicts",
        (
            VERDICT_NEEDS_REWORK,
            VERDICT_AFTER_FIXES,
            VERDICT_UNCONFIRMED,
            VERDICT_READY,
        ),
    ),
    (
        "recheck_states",
        (
            RECHECK_UNCHANGED,
            RECHECK_CHANGED,
            RECHECK_READ_FAILED,
            RECHECK_REMOVED,
            RECHECK_NOT_RECHECKED,
        ),
    ),
    ("recheck_choices", (CHOICE_CONTINUE, CHOICE_REVIEW_AGAIN)),
    (
        "baseline_states",
        (
            BASE_BUILT,
            BASE_NOT_BLINDED,
            BASE_ALL_REJECTED,
            BASE_NOT_MEASURED,
            BASE_DID_NOT_RUN,
        ),
    ),
    ("independence", (INDEPENDENT, SOME_INDEPENDENCE)),
    ("leak_results", (LEAK_CLEAN, LEAK_FOUND, LEAK_EXPLAINED, LEAK_NOT_RUN)),
    (
        "control_results",
        (CONTROL_REPORTED, CONTROL_MISSED, CONTROL_NOT_RUN, CONTROL_NOT_REQUIRED),
    ),
    ("condition_classes", (CLASS_STATED, CLASS_DERIVED)),
    ("bands", (BAND_HIGH,)),
    ("annotations", (ANNOTATION_PARKED, ANNOTATION_BLOCKED, ANNOTATION_ACCEPTED)),
    (
        "coverage_states",
        (COV_COVERED, COV_PARTIAL, COV_NOT_COVERED, COV_NOT_CHECKED),
    ),
    ("case_kinds", (KIND_AUTOMATED,)),
    ("case_statuses", (STATUS_ACTIVE,)),
    (
        "case_reads",
        (
            CASE_READ_FULL,
            CASE_READ_PARTIAL,
            CASE_READ_UNCHANGED,
            CASE_READ_LISTED,
            CASE_READ_COULD_NOT,
        ),
    ),
    ("trigger_states", (TRIGGER_NONE, TRIGGER_FIRED)),
    (
        "earlier_states",
        (EARLIER_FIXED, EARLIER_PARTLY_FIXED, EARLIER_NOT_FIXED, EARLIER_NO_LONGER),
    ),
    ("house_standards", (HOUSE_NONE, HOUSE_KIT, HOUSE_TEAM)),
    ("touches", (TOUCH_NONE_REGISTERED, TOUCH_NOT_TOUCHED, *STEP_TOUCHES)),
    ("source_kinds", (KIND_TICKET, KIND_PAGE, KIND_FILE, KIND_PASTE, KIND_VERBAL)),
    ("tiers", (TIER_MAIN, TIER_VERBAL, TIER_IMAGE)),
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
    ("version_markers", (MARKER_REV, MARKER_UPDATED, HASH_MARKER, MARKER_NONE)),
    (
        "id_prefixes",
        (ID_FINDING, ID_PERSON, ID_SOURCE, ID_CASE, ID_CONDITION, ID_DISCARD),
    ),
)

# Sections, matched on their exact heading text.
SECTION_REVIEW = "Review"
SECTION_SOURCES = "Sources"
SECTION_SOURCE_NOTES = "Source notes"
SECTION_CASES = "Cases"
SECTION_BASELINE = "Baseline"
SECTION_COVERAGE = "Coverage"
SECTION_PARKED = "Parked"
SECTION_EARLIER = "Earlier findings"
SECTION_FINDINGS = "Findings"
SECTION_NOT_CHECKED = "Not checked"
SECTION_CORRECTIONS = "Corrections"
SECTION_RECHECK = "Recheck"
SECTION_DONE_WELL = "Done well"
REQUIRED_SECTIONS = (
    SECTION_REVIEW,
    SECTION_SOURCES,
    SECTION_SOURCE_NOTES,
    SECTION_CASES,
    SECTION_BASELINE,
    SECTION_COVERAGE,
    SECTION_PARKED,
    SECTION_FINDINGS,
    SECTION_NOT_CHECKED,
    SECTION_CORRECTIONS,
)
NAMED_SECTIONS = (
    *REQUIRED_SECTIONS,
    SECTION_EARLIER,
    SECTION_RECHECK,
    SECTION_DONE_WELL,
)
SECTION_LEVEL = 2
FINDING_LEVEL = 3

F_SCOPE = "Scope"
F_DESIGNED_FROM = "Designed from"
F_SLUG = "Slug"
F_DATE = "Date"
F_ITERATION = "Iteration"
F_EARLIER_REVIEW = "Earlier review"
F_CHANGE_TYPE = "Change type"
F_CRITICAL_STEPS = "Critical steps"
F_HOUSE = "House standard"
F_STRUCTURE = "Structure"
F_DUPLICATE_SCAN = "Duplicate scan"
F_DECLARED = "Findings declared"
F_VOCABULARY = "Vocabulary"
REVIEW_FIELDS = (
    F_SCOPE,
    F_DESIGNED_FROM,
    F_SLUG,
    F_DATE,
    F_ITERATION,
    F_EARLIER_REVIEW,
    F_CHANGE_TYPE,
    F_CRITICAL_STEPS,
    F_HOUSE,
    F_STRUCTURE,
    F_DUPLICATE_SCAN,
    F_DECLARED,
    F_VOCABULARY,
)
SOURCES_HEADER = ("Id", "Reference", "Tier", "Version read", "Read", "Notes")
CASES_HEADER = (
    "Id",
    "Case",
    "Suite",
    "Kind",
    "Status",
    "Version read",
    "Hash",
    "Read",
    "Notes",
)
CONDITIONS_HEADER = (
    "Id",
    "Requirement",
    "Condition",
    "Class",
    "Technique",
    "Quote",
    "Band",
)
MATRIX_HEADER = ("Condition", "State", "Cases", "Missing", "Annotation", "Finding")
PARKED_HEADER = ("Case", "Waits on", "Trigger", "Trigger state")
EARLIER_HEADER = ("Finding", "Title", "State", "Evidence")
F_STATE = "State"
F_READER = "Reader"
F_INDEPENDENCE = "Independence"
F_WHY_NOT = "Why not"
F_LEAK_CHECK = "Leak check"
F_REQUIREMENT_IDS = "Requirement ids"
F_DISCARDED = "Discarded"
BASELINE_FIELDS = (
    F_STATE,
    F_READER,
    F_INDEPENDENCE,
    F_WHY_NOT,
    F_LEAK_CHECK,
    F_REQUIREMENT_IDS,
    F_DISCARDED,
)
BASELINE_FIELD_STATES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (F_INDEPENDENCE, (BASE_BUILT,)),
    (F_WHY_NOT, (BASE_NOT_MEASURED, BASE_DID_NOT_RUN)),
    (F_LEAK_CHECK, (BASE_BUILT, BASE_NOT_BLINDED)),
    (F_REQUIREMENT_IDS, (BASE_BUILT, BASE_NOT_BLINDED, BASE_ALL_REJECTED)),
    (F_DISCARDED, (BASE_BUILT, BASE_NOT_BLINDED, BASE_ALL_REJECTED)),
)
F_CONTROL = "Control"
COVERAGE_FIELDS = (F_CONTROL,)
NOT_MEASURED_ITEM = "not measured"
FORM_MATRIX = "matrix"
FORM_NOT_MEASURED = "not-measured"
F_CHECKED = "Checked"
F_CHOICE = "Choice"
RECHECK_FIELDS = (F_CHECKED, F_CHOICE)
NONE_ITEM = "none"

# Finding fields, in the order the grammar fixes.
FINDING_FIELDS = (
    "Case",
    "Condition",
    "Source",
    "Anchor",
    "Quote",
    "Searched",
    "Belongs",
    "Location",
    "Problem",
    "Table",
    "Reason",
    "Misses",
    "Step",
    "Rule",
    "Form",
    "Ask",
    "Proposal",
    "Addressee",
    "Destination",
    "Provenance",
    "Earlier",
    "Decision",
    "Rewrite",
    "Note",
    "Private note",
    "Answer",
)
ALWAYS_FIELDS = (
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
FIELD_EARLIER = "Earlier"
FIELD_ANSWER = "Answer"
FIELD_CASE = "Case"
FIELD_CONDITION = "Condition"
FIELD_SOURCE = "Source"
FIELD_QUOTE = "Quote"
FIELD_LOCATION = "Location"

HEADING_RE = re.compile(r"^(#{1,6}) (.*)$")
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
FIELD_RE = re.compile(r"^- \*\*([^*]+?):\*\*(.*)$")
ITEM_RE = re.compile(r"^- (.*)$")
CONTINUATION_RE = re.compile(r"^(?:  |\t)")
# "the second is a delimiter row, whose cells hold only - and :"
DELIMITER_CELL_RE = re.compile(r"^[-:]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?!\d)")
DIGITS_RE = re.compile(r"^\d+$")
ITERATION_RE = re.compile(r"[1-9]\d*")
WHITESPACE_RE = re.compile(r"\s")
HASH_VALUE_RE = re.compile(rf"{HASH_MARKER}:[0-9a-f]{{{HASH_LENGTH}}}")
NUMBER_PATTERN = r"([1-9]\d*)"
# A quote entry: <id>: "<exact text>" [before "<words>"] [after "<words>"] [<check>].
# The text holds no double-quote character, so a separator inside it never splits it.
QUOTE_ENTRY_RE = re.compile(
    r'([^\s:";]+): "([^"]+)"(?: before "([^"]+)")?(?: after "([^"]+)")? \[([^\]]*)\]'
)
COMMENT_OPEN = "<!--"
COMMENT_CLOSE = "-->"
UNKNOWN = "unknown"


class InvocationError(Exception):
    """The command line is wrong: cannot-measure condition C1."""


@dataclass(frozen=True)
class Vocabulary:
    """The closed vocabularies, read from the vocabulary file."""

    keys: dict[str, tuple[str, ...]]
    takes_value: dict[str, dict[str, bool]]
    scope: dict[str, str]
    settled_by: dict[str, str]
    anchors: dict[str, tuple[str, ...]]
    prefixes: dict[str, str]

    def has(self, name: str, key: str | None) -> bool:
        return key is not None and key in self.keys[name]

    def alone_keys(self, name: str) -> tuple[str, ...]:
        return tuple(k for k, v in self.takes_value[name].items() if not v)

    def value_keys(self, name: str) -> tuple[str, ...]:
        return tuple(k for k, v in self.takes_value[name].items() if v)


def _criteria_errors(
    key: str, entry: dict[str, object], anchor_keys: set[str] | None
) -> list[str]:
    errors: list[str] = []
    if entry.get("scope") not in CRITERION_SCOPES:
        errors.append(
            f"criteria {key!r}: scope is not coverage, requirements, case, suite or exposure"
        )
    if entry.get("settled_by") not in SETTLED_BY_VALUES:
        errors.append(f"criteria {key!r}: settled_by is neither text nor role")
    anchors = entry.get("anchors")
    valid = (
        isinstance(anchors, list)
        and bool(cast("list[object]", anchors))
        and all(isinstance(anchor, str) for anchor in cast("list[object]", anchors))
        and (
            anchor_keys is None
            or all(anchor in anchor_keys for anchor in cast("list[object]", anchors))
        )
    )
    if not valid:
        errors.append(
            f"criteria {key!r}: anchors is not a non-empty list of anchor_types keys"
        )
    return errors


def _entry_errors(
    name: str,
    index: int,
    entry: object,
    seen: set[str],
    anchor_keys: set[str] | None,
) -> list[str]:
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
    if name == "criteria":
        errors.extend(_criteria_errors(key, entry, anchor_keys))
    if name in VALUE_VOCABULARIES and not isinstance(entry.get("takes_value"), bool):
        errors.append(f"{name} {key!r}: takes_value is not a boolean")
    prefix = entry.get("prefix")
    if name == "id_prefixes" and (not isinstance(prefix, str) or not prefix):
        errors.append(f"id_prefixes {key!r}: no string prefix")
    return errors


def _anchor_keys(vocabularies: dict[str, object]) -> set[str] | None:
    """The anchor_types keys, or None when that vocabulary is itself broken (it then
    has its own error, and the criteria anchors are not judged against it)."""
    entries = vocabularies.get("anchor_types")
    if not isinstance(entries, list) or not entries:
        return None
    entries = cast("list[object]", entries)
    return {
        str(cast("dict[str, object]", entry)["key"])
        for entry in entries
        if isinstance(entry, dict)
        and isinstance(cast("dict[str, object]", entry).get("key"), str)
    }


def _vocabulary_errors(vocabularies: dict[str, object]) -> list[str]:
    errors: list[str] = []
    anchor_keys = _anchor_keys(vocabularies)
    for name in VOCABULARY_NAMES:
        entries = vocabularies.get(name)
        if not isinstance(entries, list) or not entries:
            errors.append(f"the vocabulary {name!r} is missing or empty")
            continue
        entries = cast("list[object]", entries)
        seen: set[str] = set()
        for index, entry in enumerate(entries):
            errors.extend(_entry_errors(name, index, entry, seen, anchor_keys))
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
    criteria = vocabularies["criteria"]
    scope = {str(e["key"]): str(e["scope"]) for e in criteria}
    settled_by = {str(e["key"]): str(e["settled_by"]) for e in criteria}
    anchors: dict[str, tuple[str, ...]] = {}
    for entry in criteria:
        listed = entry["anchors"]
        anchors[str(entry["key"])] = (
            tuple(str(a) for a in cast("list[object]", listed))
            if isinstance(listed, list)
            else ()
        )
    prefixes = {str(e["key"]): str(e["prefix"]) for e in vocabularies["id_prefixes"]}
    return Vocabulary(keys, takes_value, scope, settled_by, anchors, prefixes)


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
        f"{name} lacks the key {key!r}, which a rule names"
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
    fence opened on such a line belongs to the value; any other fence is one stray block.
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


def is_table_row(line: Line) -> bool:
    return not line.fence and line.text.startswith("|")


def first_table(body: list[Line]) -> list[Line]:
    rows: list[Line] = []
    for line in body:
        if is_table_row(line):
            rows.append(line)
        elif rows:
            break
    return rows


def split_table_section(body: list[Line]) -> tuple[list[Line], list[Line], list[Line]]:
    """The lines before the first table row, the table, and the lines after it."""
    before: list[Line] = []
    table: list[Line] = []
    after: list[Line] = []
    for line in body:
        if after or (table and not is_table_row(line)):
            after.append(line)
        elif table or is_table_row(line):
            table.append(line)
        else:
            before.append(line)
    return before, table, after


def split_cells(text: str) -> list[str]:
    """Cells split at every pipe not preceded by a backslash; the empty cells before the
    first pipe and after the last are dropped, each cell is trimmed, and an escaped pipe
    becomes a pipe. Contract reading: a cell of spaces only counts as empty there."""
    pieces: list[str] = []
    current: list[str] = []
    index = 0
    while index < len(text):
        if text.startswith("\\|", index):
            current.append("\\|")
            index += 2
            continue
        if text[index] == "|":
            pieces.append("".join(current))
            current = []
        else:
            current.append(text[index])
        index += 1
    pieces.append("".join(current))
    if pieces and not pieces[0].strip():
        pieces = pieces[1:]
    if pieces and not pieces[-1].strip():
        pieces = pieces[:-1]
    return [piece.strip().replace("\\|", "|") for piece in pieces]


SNIPPET_LENGTH = 60


@dataclass(frozen=True)
class Context:
    """Everything one run's checks share, passed explicitly."""

    vocabulary: Vocabulary
    collector: Collector
    gate: bool
    source_id: re.Pattern[str]
    case_id: re.Pattern[str]
    condition_id: re.Pattern[str]
    discard_entry: re.Pattern[str]
    finding_id: re.Pattern[str]
    finding_like: re.Pattern[str]
    source_lead: re.Pattern[str]
    row_lead: re.Pattern[str]
    register_ids: re.Pattern[str]

    def problem(self, line: int, where: str, what: str) -> None:
        self.collector.problem(line, where, what)


def make_context(vocabulary: Vocabulary, collector: Collector, gate: bool) -> Context:
    prefixes = vocabulary.prefixes
    source = re.escape(prefixes[ID_SOURCE])
    case = re.escape(prefixes[ID_CASE])
    condition = re.escape(prefixes[ID_CONDITION])
    discard = re.escape(prefixes[ID_DISCARD])
    finding = re.escape(prefixes[ID_FINDING])
    person = re.escape(prefixes[ID_PERSON])
    return Context(
        vocabulary=vocabulary,
        collector=collector,
        gate=gate,
        source_id=re.compile(f"{source}{NUMBER_PATTERN}"),
        case_id=re.compile(f"{case}{NUMBER_PATTERN}"),
        condition_id=re.compile(f"{condition}{NUMBER_PATTERN}"),
        discard_entry=re.compile(f"^({discard}{NUMBER_PATTERN}) ([^\\s:]+):(.*)$"),
        finding_id=re.compile(f"({finding}|{person}){NUMBER_PATTERN}"),
        finding_like=re.compile(f"^(?:{finding}|{person})\\d"),
        source_lead=re.compile(f"^({source}{NUMBER_PATTERN})(?!\\d)"),
        row_lead=re.compile(
            f"^({source}{NUMBER_PATTERN}|{case}{NUMBER_PATTERN})(?!\\d)"
        ),
        register_ids=re.compile(f"(?<![\\w-])((?:{case}|{source})\\d+)(?![\\w-])"),
    )


def snippet(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= SNIPPET_LENGTH else flat[: SNIPPET_LENGTH - 3] + "..."


def one_line(text: str) -> str:
    return text.replace("\n", " ")


def flatten(value: str) -> str:
    """A value's lines joined with one space, as a printed line holds it."""
    return " ".join(part for part in value.split("\n") if part)


def step_key(text: str) -> str:
    """A step as compared: runs of whitespace, line breaks included, as one space; no case."""
    return " ".join(text.split()).casefold()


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


def report_lines_after_table(ctx: Context, lines: list[Line], where: str) -> None:
    """After a section's table, any non-blank line is a stray; a fence is one stray."""
    seen_fences: set[int] = set()
    for line in lines:
        if line.fence:
            if line.fence not in seen_fences:
                seen_fences.add(line.fence)
                ctx.problem(
                    line.number, where, f"a line after the table: {STRAY_FENCE}"
                )
            continue
        if line.text.strip():
            ctx.problem(
                line.number, where, f"a line after the table: {snippet(line.text)}"
            )


def collect_fields(
    ctx: Context,
    blocks: list[Block],
    known: tuple[str, ...],
    where: str,
    expected: str = EXPECT_FIELD,
) -> tuple[dict[str, Block], list[Block]]:
    """The known fields (first copy of each) and the list items; strays are problems.

    Where list items are expected too (the Recheck), a field-shaped line with an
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


def is_relative_path(text: str) -> bool:
    """One line, not empty, and no drive, root or home prefix in either path style."""
    return (
        bool(text)
        and "\n" not in text
        and not PureWindowsPath(text).anchor
        and not text.startswith(HOME_PREFIX)
    )


@dataclass
class ReviewHeader:
    fields: dict[str, Block]
    declared: int | None = None
    review_date: date | None = None
    iteration: int | None = None
    steps: tuple[str, ...] = ()
    # The House standard keys when the value is valid, else None (not judged).
    house: tuple[str, ...] | None = None

    def value(self, name: str) -> str | None:
        block = self.fields.get(name)
        return block.value if block is not None and block.value else None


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


def parse_house(ctx: Context, block: Block) -> tuple[str, ...] | None:
    """none; or one or both of kit and team, separated by a comma."""
    keys: list[str] = []
    valid = True
    for part in one_line(block.value).split(","):
        key = part.strip()
        if not ctx.vocabulary.has("house_standards", key):
            ctx.problem(
                block.line,
                SECTION_REVIEW,
                f"House standard {key!r} is not a house_standards key",
            )
            valid = False
        elif key in keys:
            ctx.problem(
                block.line, SECTION_REVIEW, f"House standard {key!r} appears twice"
            )
            valid = False
        else:
            keys.append(key)
    if HOUSE_NONE in keys and len(keys) > 1:
        ctx.problem(block.line, SECTION_REVIEW, "House standard none stands alone")
        valid = False
    return tuple(keys) if valid else None


def _check_review_value(
    ctx: Context, header: ReviewHeader, name: str, block: Block
) -> None:
    value = block.value
    if name == F_SLUG and WHITESPACE_RE.search(value):
        ctx.problem(block.line, SECTION_REVIEW, "Slug holds whitespace")
    elif name == F_DATE:
        header.review_date = valid_date(value)
        if header.review_date is None:
            ctx.problem(
                block.line, SECTION_REVIEW, f"Date {value!r} is not a YYYY-MM-DD date"
            )
    elif name == F_ITERATION:
        if ITERATION_RE.fullmatch(value):
            header.iteration = int(value)
        else:
            ctx.problem(
                block.line,
                SECTION_REVIEW,
                f"Iteration {value!r} is not a whole number from 1, without a leading zero",
            )
    elif name == F_CHANGE_TYPE:
        _check_change_types(ctx, block)
    elif name == F_CRITICAL_STEPS:
        header.steps = parse_critical_steps(ctx, block)
    elif name == F_HOUSE:
        header.house = parse_house(ctx, block)


def _check_earlier_review(ctx: Context, header: ReviewHeader) -> None:
    block = header.fields.get(F_EARLIER_REVIEW)
    if header.iteration is None or block is None or not block.value:
        return
    if header.iteration == 1 and block.value != NONE_ITEM:
        ctx.problem(
            block.line, SECTION_REVIEW, "Earlier review is none when Iteration is 1"
        )
    elif header.iteration > 1 and block.value == NONE_ITEM:
        ctx.problem(
            block.line,
            SECTION_REVIEW,
            "Earlier review names where the earlier review is when Iteration is 2 or "
            "more, not none",
        )


def parse_review(ctx: Context, section: Section) -> ReviewHeader:
    fields, items = collect_fields(
        ctx, split_blocks(section.body), REVIEW_FIELDS, SECTION_REVIEW
    )
    reject_items(ctx, items, SECTION_REVIEW)
    header = ReviewHeader(fields)
    for name in REVIEW_FIELDS:
        block = fields.get(name)
        if name == F_VOCABULARY:
            # An empty Vocabulary counts as absent, as every optional field does and as
            # requirements-review's checker reads it; a value that is there must be a
            # one-line relative path, and the shipped file is read when it is not.
            if block is not None and block.value and not is_relative_path(block.value):
                ctx.problem(
                    block.line,
                    SECTION_REVIEW,
                    f"Vocabulary {snippet(block.value)!r} is not a path relative to the "
                    "project root, on one line",
                )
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
            _check_review_value(ctx, header, name, block)
    _check_earlier_review(ctx, header)
    return header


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


@dataclass(frozen=True)
class CaseRow:
    id: str
    case: str
    suite: str
    kind: str
    status: str
    version: str
    hash: str
    read: str
    notes: str
    line: int


@dataclass(frozen=True)
class QuoteEntry:
    source: str
    exact: str
    before: str | None
    after: str | None
    check: str
    line: int  # the entry's own line, which a problem in it names


def parse_quote_cell(text: str, line: int) -> list[QuoteEntry] | None:
    """The quote entries of a value separated by ';', or None when it holds anything
    but entries and separators. Entries are matched by their form, so a separator
    inside the quoted text does not split an entry."""
    entries: list[QuoteEntry] = []
    position = 0
    length = len(text)
    while True:
        while position < length and text[position].isspace():
            position += 1
        match = QUOTE_ENTRY_RE.match(text, position)
        if match is None:
            return None
        entries.append(
            QuoteEntry(
                match.group(1),
                match.group(2),
                match.group(3),
                match.group(4),
                match.group(5),
                line,
            )
        )
        position = match.end()
        while position < length and text[position].isspace():
            position += 1
        if position == length:
            return entries
        if text[position] != ";":
            return None
        position += 1


def table_rows(
    ctx: Context,
    table: list[Line],
    header: tuple[str, ...],
    where: str,
    need_a_row: bool,
) -> list[tuple[list[str], int]]:
    """Check the header and delimiter rows; return each entry row with the header's
    number of cells, with its line."""
    if split_cells(table[0].text) != list(header):
        ctx.problem(
            table[0].number, where, "the header cells are not: " + ", ".join(header)
        )
    rest = table[1:]
    delimiter = split_cells(rest[0].text) if rest else []
    if delimiter and all(DELIMITER_CELL_RE.match(cell) for cell in delimiter):
        data = rest[1:]
    else:
        ctx.problem(
            table[0].number, where, "the header is not followed by a delimiter row"
        )
        data = rest
    if need_a_row and not data:
        ctx.problem(table[0].number, where, "the table has no row")
    rows: list[tuple[list[str], int]] = []
    for line in data:
        cells = split_cells(line.text)
        if len(cells) != len(header):
            ctx.problem(
                line.number, where, f"a row has {len(cells)} cells, not {len(header)}"
            )
            continue
        rows.append((cells, line.number))
    return rows


def _check_source_version(ctx: Context, row: SourceRow) -> None:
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


def _check_source_row(ctx: Context, row: SourceRow, seen: set[str]) -> None:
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
        ctx.problem(row.line, row.id, "no row has the tier image")
    if not vocabulary.has("read_statuses", row.read):
        ctx.problem(row.line, row.id, f"Read {row.read!r} is not a read_statuses key")
    _check_source_version(ctx, row)
    if row.read in READS_NEEDING_NOTES and not row.notes:
        ctx.problem(row.line, row.id, f"Notes is required when Read is {row.read}")
    flags = (row.kind == KIND_VERBAL, row.tier == TIER_VERBAL, row.read == READ_RELAYED)
    if any(flags) and not all(flags):
        ctx.problem(
            row.line,
            row.id,
            "the kind verbal, the tier verbal and the Read status relayed go together",
        )


def parse_sources(ctx: Context, section: Section) -> list[SourceRow]:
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
    for cells, number in table_rows(ctx, table, SOURCES_HEADER, SECTION_SOURCES, False):
        kind = cells[1].partition(":")[0]
        row = SourceRow(
            cells[0], cells[1], kind, cells[2], cells[3], cells[4], cells[5], number
        )
        _check_source_row(ctx, row, seen)
        rows.append(row)
    mains = [row for row in rows if row.tier == TIER_MAIN]
    if len(mains) != 1:
        ctx.problem(
            section.line,
            SECTION_SOURCES,
            f"{len(mains)} rows have the tier main, not 1",
        )
    return rows


def _check_case_hash(ctx: Context, row: CaseRow) -> None:
    valid = HASH_VALUE_RE.fullmatch(row.hash) is not None
    if not valid and row.hash != MARKER_NONE:
        ctx.problem(
            row.line,
            row.id,
            f"Hash {row.hash!r} is not '{HASH_MARKER}:' and {HASH_LENGTH} lowercase hex "
            "characters, or none",
        )
    elif row.read in CASE_READS_WITH_BODY and not valid:
        ctx.problem(
            row.line,
            row.id,
            f"Hash is '{HASH_MARKER}:' and {HASH_LENGTH} lowercase hex characters when "
            f"Read is {row.read}",
        )
    elif row.read in CASE_READS_WITHOUT_BODY and valid:
        ctx.problem(row.line, row.id, f"Hash is none when Read is {row.read}")


def _check_case_row(
    ctx: Context,
    row: CaseRow,
    seen: tuple[set[str], set[str]],
    iteration: int | None,
) -> None:
    vocabulary = ctx.vocabulary
    seen_ids, seen_cases = seen
    if not ctx.case_id.fullmatch(row.id):
        ctx.problem(row.line, SECTION_CASES, f"Id {row.id!r} is not a case id")
    elif row.id in seen_ids:
        ctx.problem(row.line, row.id, "the id appears twice")
    seen_ids.add(row.id)
    if not row.case:
        ctx.problem(row.line, row.id, "Case is empty")
    elif WHITESPACE_RE.search(row.case):
        ctx.problem(row.line, row.id, f"Case {row.case!r} holds whitespace")
    elif row.case in seen_cases:
        ctx.problem(row.line, row.id, f"the Case {row.case} appears twice")
    seen_cases.add(row.case)
    if not row.suite:
        ctx.problem(row.line, row.id, "Suite is empty")
    for value, name in (
        (row.kind, "case_kinds"),
        (row.status, "case_statuses"),
        (row.read, "case_reads"),
    ):
        if not vocabulary.has(name, value):
            label = {"case_kinds": "Kind", "case_statuses": "Status"}.get(name, "Read")
            ctx.problem(row.line, row.id, f"{label} {value!r} is not a {name} key")
    marker, colon, stamp = row.version.partition(":")
    if row.version != MARKER_NONE and (
        not colon or marker not in CASE_MARKERS or not stamp.strip()
    ):
        ctx.problem(
            row.line,
            row.id,
            f"Version read {row.version!r} is not 'rev:<value>', 'updated:<value>' or none",
        )
    _check_case_hash(ctx, row)
    # Contract reading: like R1's Earlier findings rule, this is not judged while the
    # Review header gives no valid Iteration; R2 reports that.
    if row.read == CASE_READ_UNCHANGED and iteration is not None and iteration < 2:
        ctx.problem(
            row.line,
            row.id,
            "Read unchanged is allowed only when Iteration is 2 or more",
        )
    if row.read in CASE_READS_NEEDING_NOTES and not row.notes:
        ctx.problem(row.line, row.id, f"Notes is required when Read is {row.read}")


def parse_cases(ctx: Context, section: Section, iteration: int | None) -> list[CaseRow]:
    table = first_table(section.body)
    if not table:
        ctx.problem(
            section.line,
            SECTION_CASES,
            "no table: each line of the table must begin with | in the first column",
        )
        return []
    rows: list[CaseRow] = []
    seen: tuple[set[str], set[str]] = (set(), set())
    for cells, number in table_rows(ctx, table, CASES_HEADER, SECTION_CASES, True):
        row = CaseRow(*cells, line=number)
        _check_case_row(ctx, row, seen, iteration)
        rows.append(row)
    return rows


@dataclass
class Registers:
    """The rows the findings and the tables cite, by id."""

    sources: list[SourceRow]
    cases: list[CaseRow]
    sources_by_id: dict[str, SourceRow]
    cases_by_id: dict[str, CaseRow]

    def is_parked(self, vocabulary: Vocabulary, case_id: str) -> bool:
        row = self.cases_by_id.get(case_id)
        return (
            row is not None
            and vocabulary.has("case_statuses", row.status)
            and row.status != STATUS_ACTIVE
        )

    def active_case_rows(self) -> list[CaseRow]:
        return [row for row in self.cases if row.status == STATUS_ACTIVE]


def make_registers(sources: list[SourceRow], cases: list[CaseRow]) -> Registers:
    sources_by_id: dict[str, SourceRow] = {}
    for row in sources:
        sources_by_id.setdefault(row.id, row)
    cases_by_id: dict[str, CaseRow] = {}
    for row in cases:
        cases_by_id.setdefault(row.id, row)
    return Registers(sources, cases, sources_by_id, cases_by_id)


def check_header_against_registers(
    ctx: Context, header: ReviewHeader, reg: Registers, has_sources: bool
) -> None:
    designed = header.value(F_DESIGNED_FROM)
    mains = [row for row in reg.sources if row.tier == TIER_MAIN]
    # The Sources problems (no table, not one main row) are R3's; this compares only a
    # Designed from that has one main row to equal.
    if (
        has_sources
        and designed is not None
        and len(mains) == 1
        and designed != mains[0].reference
    ):
        ctx.problem(
            header.fields[F_DESIGNED_FROM].line,
            SECTION_REVIEW,
            "Designed from differs from the Reference of the main Sources row",
        )
    structure = header.value(F_STRUCTURE)
    if structure not in (None, NONE_ITEM) and structure not in reg.sources_by_id:
        ctx.problem(
            header.fields[F_STRUCTURE].line,
            SECTION_REVIEW,
            f"Structure {structure!r} is not none or an S- id of the register",
        )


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


def check_source_notes(ctx: Context, section: Section, reg: Registers) -> None:
    for item in list_items(ctx, section):
        match = ctx.row_lead.match(item.value)
        if match is None:
            ctx.problem(
                item.line,
                SECTION_SOURCE_NOTES,
                "the item does not start with an S- or RC- id",
            )
        elif (
            match.group(1) not in reg.sources_by_id
            and match.group(1) not in reg.cases_by_id
        ):
            ctx.problem(
                item.line,
                SECTION_SOURCE_NOTES,
                f"{match.group(1)} is not a row of Sources or Cases",
            )


@dataclass
class Recheck:
    checked: str | None
    choice: str | None
    states: dict[str, str]
    line: int
    # The ids of the rows that have an item, whether or not its state is a key: G2 asks
    # whether a row has its item, and R15 alone judges the state.
    listed: set[str] = field(default_factory=set)


def _check_checked(ctx: Context, block: Block, review_date: date | None) -> None:
    match = DATE_PREFIX_RE.match(block.value)
    day = valid_date(match.group(1)) if match is not None else None
    if day is None:
        ctx.problem(
            block.line, SECTION_RECHECK, "Checked does not start with a YYYY-MM-DD date"
        )
    elif review_date is not None and day < review_date:
        ctx.problem(
            block.line, SECTION_RECHECK, "Checked is earlier than the review's Date"
        )


def source_is_compared(row: SourceRow) -> bool:
    """A ticket, page or file read during the review, which Step 8 reads again."""
    return row.kind in RECHECKED_KINDS and row.read in READS_THAT_READ


def case_is_compared(row: CaseRow) -> bool:
    """A case read during the review, which Step 8 reads again."""
    return row.read in CASE_READS_WITH_BODY


def _state_fits(
    ctx: Context, item: Block, reg: Registers, row_id: str, state: str
) -> None:
    """R15: a compared source takes unchanged, changed or read-failed, a compared case
    also removed; any other row takes not-rechecked. A row whose kind or Read is not a
    key is R3's or R5's problem."""
    vocabulary = ctx.vocabulary
    source = reg.sources_by_id.get(row_id)
    if source is not None:
        if not vocabulary.has("source_kinds", source.kind) or not vocabulary.has(
            "read_statuses", source.read
        ):
            return
        compared = source_is_compared(source)
        allowed = RECHECK_COMPARED
        what = f"a {source.kind} read {source.read}"
    else:
        case = reg.cases_by_id[row_id]
        if not vocabulary.has("case_kinds", case.kind) or not vocabulary.has(
            "case_reads", case.read
        ):
            return
        compared = case_is_compared(case)
        allowed = RECHECK_CASE_COMPARED
        what = f"a case read {case.read}"
    if compared and state not in allowed:
        takes = f"{', '.join(allowed[:-1])} or {allowed[-1]}"
        ctx.problem(
            item.line,
            SECTION_RECHECK,
            f"{row_id} is {what}, so it takes {takes}, not {state!r}",
        )
    elif not compared and state != RECHECK_NOT_RECHECKED:
        ctx.problem(
            item.line,
            SECTION_RECHECK,
            f"{row_id} is {what}, which has no later version to compare, so it takes "
            f"not-rechecked, not {state!r}",
        )


def _recheck_item(ctx: Context, item: Block, reg: Registers, result: Recheck) -> None:
    row_id, colon, rest = one_line(item.value).partition(":")
    row_id = row_id.strip()
    # "In an item, the state is the text after the colon up to the first comma."
    state = rest.split(",", 1)[0].strip()
    where = SECTION_RECHECK
    known = row_id in reg.sources_by_id or row_id in reg.cases_by_id
    if not colon or not (
        ctx.source_id.fullmatch(row_id) or ctx.case_id.fullmatch(row_id)
    ):
        ctx.problem(
            item.line,
            where,
            f"the item is not '<S- or RC- id>: <state>': {snippet(item.value)}",
        )
    elif not known:
        ctx.problem(item.line, where, f"{row_id} is not a row of Sources or Cases")
    elif row_id in result.listed:
        ctx.problem(item.line, where, f"{row_id} is listed twice")
    else:
        result.listed.add(row_id)
        if not ctx.vocabulary.has("recheck_states", state):
            ctx.problem(item.line, where, f"{state!r} is not a recheck_states key")
        else:
            _state_fits(ctx, item, reg, row_id, state)
            result.states[row_id] = state


def parse_recheck(
    ctx: Context, section: Section, review_date: date | None, reg: Registers
) -> Recheck:
    fields, items = collect_fields(
        ctx, split_blocks(section.body), RECHECK_FIELDS, SECTION_RECHECK, EXPECT_EITHER
    )
    result = Recheck(None, None, {}, section.line)
    checked = fields.get(F_CHECKED)
    # Contract reading: R15 judges a Checked that is present; whether it is set at all
    # is G2's ("A Checked that is present but not valid still counts as set for G2").
    if checked is not None and checked.value:
        result.checked = checked.value
        _check_checked(ctx, checked, review_date)
    choice = fields.get(F_CHOICE)
    if choice is not None and choice.value:
        if ctx.vocabulary.has("recheck_choices", choice.value):
            result.choice = choice.value
        else:
            ctx.problem(
                choice.line,
                SECTION_RECHECK,
                f"Choice {choice.value!r} is not a recheck_choices key",
            )
    for item in items:
        _recheck_item(ctx, item, reg, result)
    return result


def judge_table_quote(
    ctx: Context,
    quote: QuoteEntry,
    where: str,
    register: tuple[re.Pattern[str], Mapping[str, object], str],
    states: dict[str, str],
) -> None:
    """A quote entry outside a finding: its id names a row of the right register,
    repeated needs before or after, and missing is a problem in both modes unless the
    Recheck marks that row changed."""
    pattern, rows, section_name = register
    if not pattern.fullmatch(quote.source) or quote.source not in rows:
        ctx.problem(
            quote.line,
            where,
            f"the quote's id {quote.source} is not a row of {section_name}",
        )
    if not ctx.vocabulary.has("quote_checks", quote.check):
        ctx.problem(quote.line, where, f"[{quote.check}] is not a quote_checks key")
    elif quote.check == CHECK_REPEATED and quote.before is None and quote.after is None:
        ctx.problem(quote.line, where, "a repeated quote needs before or after")
    elif quote.check == CHECK_MISSING and states.get(quote.source) != RECHECK_CHANGED:
        ctx.problem(
            quote.line,
            where,
            f"the quote in {quote.source} is tagged missing, and the Recheck does not "
            f"say {quote.source} changed",
        )


@dataclass
class ConditionRow:
    id: str
    requirement: str
    condition: str
    cls: str
    technique: str
    quote: QuoteEntry | None
    band: str
    line: int


@dataclass
class Baseline:
    state: str | None
    independence: str | None
    leak: str | None
    why_not: str | None
    requirement_ids: list[str]
    discards: int
    conditions: list[ConditionRow]
    has_table: bool
    line: int

    def conditions_by_id(self) -> dict[str, ConditionRow]:
        found: dict[str, ConditionRow] = {}
        for row in self.conditions:
            found.setdefault(row.id, row)
        return found


def _check_discards(ctx: Context, block: Block) -> int:
    """Each line of Discarded, unless it is none, is one entry; return how many."""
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
        if match is None:
            ctx.problem(
                line,
                SECTION_BASELINE,
                f"a Discarded entry is not 'D-<n> <reason>: <detail>': {snippet(text)}",
            )
            continue
        discard_id, reason, detail = match.group(1), match.group(3), match.group(4)
        if discard_id in seen:
            ctx.problem(
                line, SECTION_BASELINE, f"the discard id {discard_id} appears twice"
            )
        seen.add(discard_id)
        if not ctx.vocabulary.has("discard_reasons", reason):
            ctx.problem(
                line,
                SECTION_BASELINE,
                f"the discard reason {reason!r} is not a discard_reasons key",
            )
        if not detail.strip():
            ctx.problem(
                line, SECTION_BASELINE, f"the discard {discard_id} has no detail"
            )
    return count


def _parse_requirement_ids(ctx: Context, block: Block, reg: Registers) -> list[str]:
    entries: list[str] = []
    seen: list[str] = []
    for raw in one_line(block.value).split(";"):
        entry = raw.strip()
        source_id, _space, place = entry.partition(" ")
        if not ctx.source_id.fullmatch(source_id) or not place.strip():
            ctx.problem(
                block.line,
                SECTION_BASELINE,
                f"Requirement ids entry {entry!r} is not 'S-<n> <place>'",
            )
        elif source_id not in reg.sources_by_id:
            ctx.problem(block.line, SECTION_BASELINE, f"{source_id} is not in Sources")
        if not entry:
            continue
        if step_key(entry) in seen:
            ctx.problem(
                block.line,
                SECTION_BASELINE,
                f"the Requirement ids entry {entry!r} appears twice",
            )
        seen.append(step_key(entry))
        entries.append(entry)
    return entries


def _check_baseline_presence(
    ctx: Context, state: str, present: dict[str, Block], line: int
) -> None:
    for name, states in BASELINE_FIELD_STATES:
        if state in states and name not in present:
            ctx.problem(
                line, SECTION_BASELINE, f"{name} is required when State is {state}"
            )
        elif state not in states and name in present:
            ctx.problem(
                present[name].line,
                SECTION_BASELINE,
                f"{name} is not allowed when State is {state}",
            )


def _parse_condition_row(
    ctx: Context,
    cells: list[str],
    line: int,
    context: tuple[set[str], list[str], Registers, dict[str, str]],
) -> ConditionRow:
    seen, requirement_keys, reg, states = context
    row_id, requirement, condition, cls, technique, quote_cell, band = cells
    valid_id = ctx.condition_id.fullmatch(row_id) is not None
    where = row_id if valid_id else SECTION_BASELINE
    if not valid_id:
        ctx.problem(line, SECTION_BASELINE, f"Id {row_id!r} is not a condition id")
    elif row_id in seen:
        ctx.problem(line, row_id, "the id appears twice")
    seen.add(row_id)
    if step_key(requirement) not in requirement_keys:
        ctx.problem(
            line,
            where,
            f"Requirement {requirement!r} is not an entry of Requirement ids",
        )
    if not condition:
        ctx.problem(line, where, "Condition is empty")
    if not ctx.vocabulary.has("condition_classes", cls):
        ctx.problem(line, where, f"Class {cls!r} is not a condition_classes key")
    elif cls == CLASS_DERIVED and not technique:
        ctx.problem(line, where, "Technique is required when Class is derived")
    elif cls == CLASS_STATED and technique:
        ctx.problem(line, where, "Technique is empty when Class is stated")
    entries = parse_quote_cell(quote_cell, line)
    quote: QuoteEntry | None = None
    if entries is None or len(entries) != 1:
        ctx.problem(line, where, "Quote is not exactly one quote entry from a source")
    else:
        quote = entries[0]
        register = (ctx.source_id, dict(reg.sources_by_id), SECTION_SOURCES)
        judge_table_quote(ctx, quote, where, register, states)
    if not ctx.vocabulary.has("bands", band):
        ctx.problem(line, where, f"Band {band!r} is not a bands key")
    return ConditionRow(
        row_id, requirement, condition, cls, technique, quote, band, line
    )


def _parse_condition_table(
    ctx: Context,
    table: list[Line],
    requirement_ids: list[str],
    reg: Registers,
    states: dict[str, str],
) -> list[ConditionRow]:
    requirement_keys = [step_key(entry) for entry in requirement_ids]
    seen: set[str] = set()
    context = (seen, requirement_keys, reg, states)
    return [
        _parse_condition_row(ctx, cells, number, context)
        for cells, number in table_rows(
            ctx, table, CONDITIONS_HEADER, SECTION_BASELINE, True
        )
    ]


def _baseline_fields(
    ctx: Context, info: Baseline, present: dict[str, Block], reg: Registers
) -> None:
    independence = present.get(F_INDEPENDENCE)
    if independence is not None:
        if ctx.vocabulary.has("independence", independence.value):
            info.independence = independence.value
        else:
            ctx.problem(
                independence.line,
                SECTION_BASELINE,
                f"Independence {independence.value!r} is not an independence key",
            )
    why_not = present.get(F_WHY_NOT)
    if why_not is not None:
        info.why_not = flatten(why_not.value)
    leak = present.get(F_LEAK_CHECK)
    if leak is not None:
        key = one_line(leak.value).split(",", 1)[0].strip()
        if ctx.vocabulary.has("leak_results", key):
            info.leak = key
        else:
            ctx.problem(
                leak.line,
                SECTION_BASELINE,
                f"Leak check {key!r} is not a leak_results key",
            )
    taken = LEAKS_BY_STATE.get(info.state or "")
    if taken is not None and info.leak is not None and info.leak not in taken:
        ctx.problem(
            leak.line if leak is not None else info.line,
            SECTION_BASELINE,
            LEAK_MISMATCH[info.state or ""],
        )
    # The person ruled each hit a derivation from the reader's input; the detail after the
    # key is where each hit and its derivation are written down.
    if (
        info.leak == LEAK_EXPLAINED
        and leak is not None
        and not one_line(leak.value).partition(",")[2].strip()
    ):
        ctx.problem(
            leak.line,
            SECTION_BASELINE,
            "Leak check explained needs a detail naming each hit and the derivation "
            "that explains it",
        )
    requirement = present.get(F_REQUIREMENT_IDS)
    if requirement is not None:
        info.requirement_ids = _parse_requirement_ids(ctx, requirement, reg)
    discarded = present.get(F_DISCARDED)
    if discarded is not None:
        info.discards = _check_discards(ctx, discarded)
    if info.state == BASE_ALL_REJECTED and discarded is not None and not info.discards:
        ctx.problem(
            discarded.line,
            SECTION_BASELINE,
            "the state all-rejected holds at least one D- entry in Discarded",
        )


def parse_baseline(
    ctx: Context, section: Section, reg: Registers, states: dict[str, str]
) -> Baseline:
    before, table, after = split_table_section(section.body)
    fields, items = collect_fields(
        ctx, split_blocks(before), BASELINE_FIELDS, SECTION_BASELINE
    )
    reject_items(ctx, items, SECTION_BASELINE)
    report_lines_after_table(ctx, after, SECTION_BASELINE)
    present = {name: block for name, block in fields.items() if block.value}
    info = Baseline(None, None, None, None, [], 0, [], bool(table), section.line)
    state = present.get(F_STATE)
    if state is None:
        ctx.problem(section.line, SECTION_BASELINE, "State is missing or empty")
    elif not ctx.vocabulary.has("baseline_states", state.value):
        ctx.problem(
            state.line,
            SECTION_BASELINE,
            f"State {state.value!r} is not a baseline_states key",
        )
    else:
        info.state = state.value
    if F_READER not in present:
        ctx.problem(section.line, SECTION_BASELINE, "Reader is missing or empty")
    if info.state is not None:
        _check_baseline_presence(ctx, info.state, present, section.line)
    _baseline_fields(ctx, info, present, reg)
    if info.state is not None:
        if info.state in STATES_WITH_CONDITIONS and not table:
            ctx.problem(
                section.line,
                SECTION_BASELINE,
                f"the condition table is required when State is {info.state}",
            )
        elif info.state not in STATES_WITH_CONDITIONS and table:
            ctx.problem(
                table[0].number,
                SECTION_BASELINE,
                f"no condition table is allowed when State is {info.state}",
            )
    if table:
        info.conditions = _parse_condition_table(
            ctx, table, info.requirement_ids, reg, states
        )
    return info


@dataclass
class QuoteSet:
    """What a finding quotes, by register."""

    cases: list[str]
    sources: list[str]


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
    cases: list[tuple[str, str | None]] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    sources: list[tuple[str, str]] = field(default_factory=list)
    quotes: list[QuoteEntry] = field(default_factory=list)
    location_id: str | None = None
    destinations: list[str] = field(default_factory=list)

    def value(self, name: str) -> str | None:
        """A field's value; an empty field counts as absent."""
        block = self.fields.get(name)
        return block.value if block is not None and block.value else None

    def line_of(self, name: str) -> int:
        block = self.fields.get(name)
        return block.line if block is not None else self.line

    def case_ids(self) -> list[str]:
        """The distinct ids Case cites, in order."""
        return list(dict.fromkeys(case_id for case_id, _where in self.cases))

    def cited_rows(self) -> list[str]:
        """The register ids the finding cites in Case, Source, a Quote entry or
        Location, as G2, G3 and the export flags read a citation."""
        ids = [case_id for case_id, _where in self.cases]
        ids.extend(source_id for source_id, _where in self.sources)
        ids.extend(quote.source for quote in self.quotes)
        if self.location_id is not None:
            ids.append(self.location_id)
        return list(dict.fromkeys(ids))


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
    return value if ctx.vocabulary.has(vocabulary_name, value) else None


def _by_anchor(
    anchor: str | None,
    required: tuple[str, ...],
    optional: tuple[str, ...],
    otherwise: str,
) -> tuple[str, str]:
    if anchor is None:
        return OPTIONAL, ""
    if anchor in required:
        return REQUIRED, ""
    if anchor in optional:
        return OPTIONAL, ""
    return otherwise, f"the anchor {anchor}"


def _anchor_presence(
    finding: Finding, name: str, anchor: str | None
) -> tuple[str, str]:
    """The fields the anchor decides, as the field table in report-format.md says."""
    if name == FIELD_CASE:
        return _by_anchor(
            anchor,
            (ANCHOR_CASE, ANCHOR_UNMATCHED),
            (ANCHOR_CONDITION, ANCHOR_FIELD),
            FORBIDDEN,
        )
    if name == FIELD_CONDITION:
        if anchor == ANCHOR_FIELD:
            return FORBIDDEN, f"the anchor {anchor}"
        return (REQUIRED if anchor == ANCHOR_CONDITION else OPTIONAL), ""
    if name == FIELD_SOURCE:
        required = (ANCHOR_CONDITION, ANCHOR_SOURCE, ANCHOR_ABSENT)
        return (REQUIRED if anchor in required else OPTIONAL), ""
    if name == FIELD_QUOTE:
        if anchor == ANCHOR_CONDITION:
            if finding.value(FIELD_CASE) is not None:
                return REQUIRED, ""
            return FORBIDDEN, "the anchor condition when Case is absent"
        if anchor in (ANCHOR_ABSENT, ANCHOR_FIELD):
            return FORBIDDEN, f"the anchor {anchor}"
        required = (ANCHOR_CASE, ANCHOR_UNMATCHED, ANCHOR_SOURCE)
        return (REQUIRED if anchor in required else OPTIONAL), ""
    only = {
        "Searched": ANCHOR_UNMATCHED,
        "Belongs": ANCHOR_ABSENT,
        FIELD_LOCATION: ANCHOR_FIELD,
    }
    return _by_anchor(anchor, (only[name],), (), FORBIDDEN)


def field_presence(ctx: Context, finding: Finding, name: str) -> tuple[str, str]:
    """Whether a field is required, optional or forbidden, and what decides it."""
    if name in ALWAYS_FIELDS:
        return REQUIRED, ""
    anchor = _valid(ctx, finding, "Anchor", "anchor_types")
    if name in (
        FIELD_CASE,
        FIELD_CONDITION,
        FIELD_SOURCE,
        FIELD_QUOTE,
        "Searched",
        "Belongs",
        FIELD_LOCATION,
    ):
        return _anchor_presence(finding, name, anchor)
    form = _valid(ctx, finding, "Form", "forms")
    if name == "Table":
        duplicate = finding.criterion == CRIT_DUPLICATE and form == FORM_PROPOSAL
        return (REQUIRED if duplicate else OPTIONAL), ""
    if name == "Misses":
        if not ctx.vocabulary.has("severities", finding.severity):
            return OPTIONAL, ""
        if finding.severity == SEVERITY_BLOCKER:
            return REQUIRED, ""
        return FORBIDDEN, f"the severity {finding.severity}"
    if name == "Rule":
        return (REQUIRED if finding.criterion == CRIT_HOUSE else OPTIONAL), ""
    if name == "Proposal":
        if form == FORM_PROPOSAL:
            return REQUIRED, ""
        if form == FORM_ISSUE:
            return FORBIDDEN, f"the form {form}"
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


def check_keys(ctx: Context, finding: Finding) -> None:
    for name, vocabulary_name in KEY_FIELDS:
        value = finding.value(name)
        if value is not None and not ctx.vocabulary.has(vocabulary_name, value):
            ctx.problem(
                finding.line_of(name),
                finding.id,
                f"{name} {value!r} is not a {vocabulary_name} key",
            )


def parse_case_field(ctx: Context, finding: Finding, reg: Registers) -> None:
    block = finding.fields.get(FIELD_CASE)
    if block is None or not block.value:
        return
    for raw in one_line(block.value).split(";"):
        entry = raw.strip()
        case_id, _space, where = entry.partition(" ")
        if not ctx.case_id.fullmatch(case_id):
            ctx.problem(
                block.line,
                finding.id,
                f"Case entry {entry!r} is not an RC- id with an optional place",
            )
            continue
        if case_id not in reg.cases_by_id:
            ctx.problem(block.line, finding.id, f"{case_id} is not in Cases")
        finding.cases.append((case_id, where.strip() or None))


def parse_condition_field(
    ctx: Context, finding: Finding, conditions: dict[str, ConditionRow]
) -> None:
    block = finding.fields.get(FIELD_CONDITION)
    if block is None or not block.value:
        return
    for raw in one_line(block.value).split(","):
        entry = raw.strip()
        if not ctx.condition_id.fullmatch(entry):
            ctx.problem(
                block.line, finding.id, f"Condition entry {entry!r} is not a BC- id"
            )
            continue
        if entry not in conditions:
            ctx.problem(
                block.line, finding.id, f"{entry} is not in the condition table"
            )
        if entry in finding.conditions:
            ctx.problem(block.line, finding.id, f"Condition {entry} appears twice")
            continue
        finding.conditions.append(entry)


def parse_source_field(ctx: Context, finding: Finding, reg: Registers) -> None:
    block = finding.fields.get(FIELD_SOURCE)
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
        if source_id not in reg.sources_by_id:
            ctx.problem(block.line, finding.id, f"{source_id} is not in Sources")
        finding.sources.append((source_id, location.strip()))


def _quote_id_problem(ctx: Context, finding: Finding, quote: QuoteEntry) -> str | None:
    cited_cases = {case_id for case_id, _where in finding.cases}
    cited_sources = {source_id for source_id, _where in finding.sources}
    if quote.source in cited_cases or quote.source in cited_sources:
        return None
    if ctx.case_id.fullmatch(quote.source):
        return f"the quote's case {quote.source} is not cited in Case"
    if ctx.source_id.fullmatch(quote.source):
        return f"the quote's source {quote.source} is not cited in Source"
    return f"the quote's id {quote.source} is neither an RC- nor an S- id"


def parse_quotes(ctx: Context, finding: Finding) -> None:
    block = finding.fields.get(FIELD_QUOTE)
    if block is None or not block.value:
        return
    for index, text in enumerate(block.value.split("\n")):
        line = block.line_at(index)
        if not text.strip():
            continue
        match = QUOTE_ENTRY_RE.fullmatch(text.strip())
        if match is None:
            ctx.problem(
                line,
                finding.id,
                f"a quote is not '<id>: \"<text>\" [<check>]': {snippet(text)}",
            )
            continue
        quote = QuoteEntry(*match.groups(), line=line)
        if not ctx.vocabulary.has("quote_checks", quote.check):
            ctx.problem(line, finding.id, f"[{quote.check}] is not a quote_checks key")
        problem = _quote_id_problem(ctx, finding, quote)
        if problem is not None:
            ctx.problem(line, finding.id, problem)
        if (
            quote.check == CHECK_REPEATED
            and quote.before is None
            and quote.after is None
        ):
            ctx.problem(line, finding.id, "a repeated quote needs before or after")
        finding.quotes.append(quote)


def check_searched(ctx: Context, finding: Finding, reg: Registers) -> None:
    searched = finding.value("Searched")
    if searched is None:
        return
    for match in ctx.register_ids.finditer(searched):
        row_id = match.group(1)
        if row_id not in reg.sources_by_id and row_id not in reg.cases_by_id:
            ctx.problem(
                finding.line_of("Searched"),
                finding.id,
                f"Searched names {row_id}, which is not a row of a register",
            )


def check_belongs(ctx: Context, finding: Finding) -> None:
    belongs = finding.value("Belongs")
    if belongs is None:
        return
    line = finding.line_of("Belongs")
    match = ctx.source_lead.match(belongs)
    cited = {source_id for source_id, _where in finding.sources}
    if match is None:
        ctx.problem(
            line, finding.id, "Belongs does not start with an S- id Source cites"
        )
    elif match.group(1) not in cited:
        ctx.problem(
            line,
            finding.id,
            f"Belongs starts with {match.group(1)}, which Source does not cite",
        )
    elif not belongs[match.end() :].strip(" ,;:\n"):
        ctx.problem(
            line, finding.id, "Belongs does not say where the missing statement belongs"
        )


def check_location(ctx: Context, finding: Finding) -> None:
    location = finding.value(FIELD_LOCATION)
    if location is None:
        return
    line = finding.line_of(FIELD_LOCATION)
    row_id, _space, rest = one_line(location).partition(" ")
    cited = set(finding.case_ids()) | {source_id for source_id, _ in finding.sources}
    if row_id not in cited or not rest.strip():
        ctx.problem(
            line,
            finding.id,
            "Location is not an RC- id Case cites or an S- id Source cites, a space, "
            "then the field",
        )
        return
    finding.location_id = row_id


def check_step(ctx: Context, finding: Finding, steps: tuple[str, ...]) -> None:
    step = finding.value("Step")
    if step is None:
        return
    line = finding.line_of("Step")
    if step_key(step) not in steps:
        ctx.problem(
            line,
            finding.id,
            f"Step {snippet(step)!r} is not a direct, indirect or unknown entry of "
            "Critical steps",
        )
    severity = finding.severity
    if ctx.vocabulary.has("severities", severity) and severity not in STEP_SEVERITIES:
        ctx.problem(line, finding.id, "a finding with a Step is blocker or major")


def parse_destinations(ctx: Context, finding: Finding, reg: Registers) -> None:
    block = finding.fields.get("Destination")
    if block is None or not block.value:
        return
    alone = ctx.vocabulary.alone_keys("destinations")
    with_value = ctx.vocabulary.value_keys("destinations")
    case_cells = {row.case for row in reg.cases}
    for raw in one_line(block.value).split(","):
        entry = raw.strip()
        key, colon, value = entry.partition(":")
        valid = (key in with_value and bool(value.strip())) if colon else entry in alone
        if not valid:
            ctx.problem(
                block.line,
                finding.id,
                f"Destination {entry!r} is not discussion or '<key>:<value>' with a "
                "destinations key that takes a value",
            )
        elif entry in finding.destinations:
            ctx.problem(block.line, finding.id, f"Destination {entry!r} appears twice")
        else:
            finding.destinations.append(entry)
            if key == DEST_CASE and colon and value.strip() not in case_cells:
                ctx.problem(
                    block.line,
                    finding.id,
                    f"Destination {entry!r}: {value.strip()} is not the Case of a row "
                    "of Cases",
                )


def quote_set(ctx: Context, finding: Finding) -> QuoteSet:
    cases = [q.source for q in finding.quotes if ctx.case_id.fullmatch(q.source)]
    sources = [q.source for q in finding.quotes if ctx.source_id.fullmatch(q.source)]
    return QuoteSet(list(dict.fromkeys(cases)), list(dict.fromkeys(sources)))


@dataclass(frozen=True)
class FindingKeys:
    """A finding's values that are vocabulary keys, None where a value is not one."""

    criterion: str | None
    severity: str | None
    form: str | None
    anchor: str | None
    provenance: str | None


def finding_keys(ctx: Context, finding: Finding) -> FindingKeys:
    vocabulary = ctx.vocabulary
    return FindingKeys(
        finding.criterion if vocabulary.has("criteria", finding.criterion) else None,
        finding.severity if vocabulary.has("severities", finding.severity) else None,
        _valid(ctx, finding, "Form", "forms"),
        _valid(ctx, finding, "Anchor", "anchor_types"),
        _valid(ctx, finding, "Provenance", "provenance"),
    )


def _criterion_rules(
    ctx: Context, finding: Finding, keys: FindingKeys, quoted: QuoteSet
) -> list[tuple[str, str]]:
    vocabulary = ctx.vocabulary
    problems: list[tuple[str, str]] = []
    criterion, form, anchor = keys.criterion, keys.form, keys.anchor
    if criterion is None:
        return problems
    allowed = vocabulary.anchors[criterion]
    if anchor is not None and anchor not in allowed:
        problems.append(
            (
                "Anchor",
                f"the anchor {anchor} is not one the criterion {criterion} allows "
                f"({', '.join(allowed)})",
            )
        )
    if vocabulary.settled_by[criterion] == SETTLED_BY_ROLE and form not in (
        None,
        FORM_QUESTION,
    ):
        problems.append(("Form", "a criterion a role settles takes the form question"))
    if (
        criterion == CRIT_TRACEABILITY
        and anchor == ANCHOR_UNMATCHED
        and form not in (None, FORM_QUESTION)
    ):
        problems.append(
            (
                "Form",
                "an orphan (traceability, the anchor unmatched) takes the form question",
            )
        )
    if (
        criterion == CRIT_TRACEABILITY
        and anchor == ANCHOR_CASE
        and not (quoted.cases and quoted.sources)
    ):
        problems.append(
            (
                FIELD_QUOTE,
                "a false link (traceability, the anchor case) quotes at least one case "
                "and at least one source",
            )
        )
    two_cases = criterion in (CRIT_DUPLICATE, CRIT_CONTRADICTION) or (
        criterion == CRIT_CHAIN and anchor == ANCHOR_CASE
    )
    if two_cases and len(quoted.cases) < 2:
        problems.append(
            (FIELD_QUOTE, f"a {criterion} finding quotes at least two different cases")
        )
    if criterion == CRIT_COVERAGE:
        if form is not None and form not in MATRIX_FORMS:
            problems.append(
                ("Form", "a coverage finding takes the form proposal or question")
            )
        if keys.provenance is not None and keys.provenance not in (
            PROV_BASELINE,
            PROV_PERSON,
        ):
            problems.append(
                (
                    "Provenance",
                    "a coverage finding takes the provenance baseline or person",
                )
            )
    if keys.provenance == PROV_BASELINE and criterion not in BASELINE_CRITERIA:
        problems.append(
            (
                "Provenance",
                "the provenance baseline goes with the criteria coverage, traceability "
                "and requirements only",
            )
        )
    return problems


def _citation_rules(
    ctx: Context,
    finding: Finding,
    keys: FindingKeys,
    quoted: QuoteSet,
    context: tuple[Registers, dict[str, ConditionRow]],
) -> list[tuple[str, str]]:
    reg, conditions = context
    problems: list[tuple[str, str]] = []
    case_ids = finding.case_ids()
    if (
        keys.criterion is not None
        and ctx.vocabulary.scope[keys.criterion] == SCOPE_CASE
    ):
        reviewed = [
            cid
            for cid in case_ids
            if cid in reg.cases_by_id and reg.cases_by_id[cid].kind != KIND_AUTOMATED
        ]
        if not reviewed:
            problems.append(
                (
                    FIELD_CASE,
                    "a finding under a case criterion cites in Case at least one case "
                    "that is not automated",
                )
            )
    if keys.anchor == ANCHOR_UNMATCHED and len(case_ids) != 1:
        problems.append(
            (FIELD_CASE, "with the anchor unmatched, Case names exactly one case")
        )
    if keys.anchor == ANCHOR_CONDITION:
        for case_id in case_ids:
            if case_id not in quoted.cases:
                problems.append(
                    (
                        FIELD_QUOTE,
                        f"with the anchor condition, Quote holds an entry for each case "
                        f"Case cites, and none for {case_id}",
                    )
                )
        cited = {source_id for source_id, _where in finding.sources}
        for condition_id in finding.conditions:
            row = conditions.get(condition_id)
            if (
                row is not None
                and row.quote is not None
                and row.quote.source not in cited
            ):
                problems.append(
                    (
                        FIELD_SOURCE,
                        f"with the anchor condition, Source cites {row.quote.source}, the "
                        f"source of the quote of {condition_id}",
                    )
                )
    return problems


def _exposure_rules(finding: Finding, keys: FindingKeys) -> list[tuple[str, str]]:
    problems: list[tuple[str, str]] = []
    if keys.criterion == CRIT_EXPOSURE:
        if keys.severity is not None and keys.severity != SEVERITY_MAJOR:
            # An empty name has no field, so the problem names the heading's line.
            problems.append(("", "an exposure finding has the severity major"))
        if keys.anchor is not None and keys.anchor != ANCHOR_FIELD:
            problems.append(("Anchor", "an exposure finding needs the anchor field"))
        if finding.destinations and finding.destinations != [DEST_DISCUSSION]:
            problems.append(
                ("Destination", "an exposure finding goes to discussion alone")
            )
    elif keys.anchor == ANCHOR_FIELD:
        problems.append(("Anchor", "the anchor field is for exposure findings only"))
    if (
        keys.form == FORM_ISSUE
        and keys.anchor is not None
        and keys.anchor not in ISSUE_ANCHORS
    ):
        problems.append(
            ("Form", "the form issue needs the anchor case, source or field")
        )
    return problems


def _header_rules(
    finding: Finding, keys: FindingKeys, header: ReviewHeader | None
) -> list[tuple[str, str]]:
    """Contract reading: judged only when the header gives a valid value; R2 reports a
    House standard or Structure that is missing or not valid."""
    problems: list[tuple[str, str]] = []
    if header is None:
        return problems
    if keys.criterion == CRIT_HOUSE and header.house == (HOUSE_NONE,):
        problems.append(
            ("", "the criterion house needs a House standard other than none")
        )
    if keys.criterion == CRIT_PLACEMENT and header.value(F_STRUCTURE) == NONE_ITEM:
        problems.append(
            ("", "the criterion placement needs a Structure other than none")
        )
    if (
        keys.provenance is not None
        and (keys.provenance == PROV_PERSON) != finding.is_person
    ):
        problems.append(
            (
                "Provenance",
                "the provenance person goes with a P- id, and a P- id with person",
            )
        )
    if (
        finding.value(FIELD_ANSWER)
        and finding.value(FIELD_DECISION) != DECISION_APPROVE
    ):
        problems.append((FIELD_ANSWER, "an Answer needs the decision approve"))
    return problems


def check_cross_rules(
    ctx: Context,
    finding: Finding,
    context: tuple[Registers, dict[str, ConditionRow], ReviewHeader | None],
) -> None:
    reg, conditions, header = context
    keys = finding_keys(ctx, finding)
    quoted = quote_set(ctx, finding)
    problems = _criterion_rules(ctx, finding, keys, quoted)
    problems.extend(_citation_rules(ctx, finding, keys, quoted, (reg, conditions)))
    problems.extend(_exposure_rules(finding, keys))
    problems.extend(_header_rules(finding, keys, header))
    for name, what in problems:
        ctx.problem(finding.line_of(name), finding.id, what)


def parse_findings(
    ctx: Context,
    section: Section,
    context: tuple[Registers, dict[str, ConditionRow], ReviewHeader | None],
) -> list[Finding]:
    reg, conditions, header = context
    steps = header.steps if header is not None else ()
    findings: list[Finding] = []
    seen: set[str] = set()
    for heading, body in split_findings(section):
        finding = parse_heading(ctx, heading)
        if finding is None:
            continue
        check_heading_values(ctx, finding, seen)
        collect_finding_fields(ctx, finding, body)
        check_presence(ctx, finding)
        parse_case_field(ctx, finding, reg)
        parse_condition_field(ctx, finding, conditions)
        parse_source_field(ctx, finding, reg)
        parse_quotes(ctx, finding)
        check_searched(ctx, finding, reg)
        check_belongs(ctx, finding)
        check_location(ctx, finding)
        check_keys(ctx, finding)
        check_step(ctx, finding, steps)
        parse_destinations(ctx, finding, reg)
        check_cross_rules(ctx, finding, context)
        findings.append(finding)
    return findings


@dataclass
class MatrixRow:
    condition: str
    state: str
    cases: list[QuoteEntry]
    missing: list[str]
    annotation: str | None
    annotation_key: str | None
    findings: list[str]
    line: int


@dataclass
class Coverage:
    form: str | None  # FORM_MATRIX, FORM_NOT_MEASURED, or None when it has neither
    control: str | None  # the Control key when it is valid and fits the matrix
    rows: list[MatrixRow]
    fits: bool  # the form is the one R7 requires for the Baseline and the case reads
    line: int

    def rows_by_condition(self) -> dict[str, MatrixRow]:
        found: dict[str, MatrixRow] = {}
        for row in self.rows:
            found.setdefault(row.condition, row)
        return found


def coverage_form(
    ctx: Context, section: Section
) -> tuple[str | None, dict[str, Block], list[Line]]:
    """The form the Coverage holds, its fields, and its table."""
    before, table, after = split_table_section(section.body)
    fields, items = collect_fields(
        ctx, split_blocks(before), COVERAGE_FIELDS, SECTION_COVERAGE
    )
    report_lines_after_table(ctx, after, SECTION_COVERAGE)
    if table:
        reject_items(ctx, items, SECTION_COVERAGE)
        return FORM_MATRIX, fields, table
    if len(items) == 1 and items[0].value == NOT_MEASURED_ITEM:
        for block in fields.values():
            ctx.problem(
                block.line,
                SECTION_COVERAGE,
                f"nothing but the item - {NOT_MEASURED_ITEM} is allowed here: {block.name}",
            )
        return FORM_NOT_MEASURED, {}, []
    ctx.problem(
        section.line,
        SECTION_COVERAGE,
        f"holds neither Control and the matrix nor the single item - {NOT_MEASURED_ITEM}",
    )
    return None, fields, []


def required_coverage_form(baseline: Baseline | None, reg: Registers) -> str | None:
    """The form R7 requires, or None while the Baseline gives no valid State."""
    if baseline is None or baseline.state is None:
        return None
    readable = any(row.read in CASE_READS_WITH_BODY for row in reg.active_case_rows())
    if baseline.state in STATES_WITH_CONDITIONS and readable:
        return FORM_MATRIX
    return FORM_NOT_MEASURED


def _check_matrix_cases(
    ctx: Context,
    row: MatrixRow,
    cell: str,
    context: tuple[str, Registers, dict[str, str]],
) -> list[QuoteEntry]:
    where, reg, states = context
    if row.state not in (COV_COVERED, COV_PARTIAL):
        if cell:
            ctx.problem(row.line, where, f"Cases is empty when State is {row.state}")
        return []
    if not cell:
        ctx.problem(
            row.line,
            where,
            f"Cases holds one or more case quote entries when State is {row.state}",
        )
        return []
    entries = parse_quote_cell(cell, row.line)
    if entries is None:
        ctx.problem(
            row.line,
            where,
            f"Cases holds anything but quote entries and separators: {snippet(cell)}",
        )
        return []
    register = (ctx.case_id, dict(reg.cases_by_id), SECTION_CASES)
    for quote in entries:
        judge_table_quote(ctx, quote, where, register, states)
        case = reg.cases_by_id.get(quote.source)
        if case is not None and (
            case.status != STATUS_ACTIVE or case.read not in CASE_READS_WITH_BODY
        ):
            ctx.problem(
                row.line,
                where,
                f"{quote.source} is not an active case read full, partial or unchanged",
            )
    return entries


def _check_matrix_missing(
    ctx: Context, row: MatrixRow, cell: str, where: str
) -> list[str]:
    if row.state != COV_PARTIAL:
        if cell:
            ctx.problem(row.line, where, f"Missing is empty when State is {row.state}")
        return []
    keys = [part.strip() for part in cell.split(",")] if cell else []
    if not keys:
        ctx.problem(
            row.line,
            where,
            "Missing holds one or more partial_missing keys when State is partial",
        )
    seen: list[str] = []
    for key in keys:
        if not ctx.vocabulary.has("partial_missing", key):
            ctx.problem(
                row.line, where, f"Missing {key!r} is not a partial_missing key"
            )
        elif key in seen:
            ctx.problem(row.line, where, f"Missing {key!r} appears twice")
        seen.append(key)
    return keys


ANNOTATION_FORMS = (
    "'parked: <RC- ids>', 'blocked: <the open question>' or "
    "'accepted: <the artifact's row>, <the accepting role>'"
)


def _annotation_fits(ctx: Context, key: str, colon: str, value: str) -> bool:
    """One annotations entry with a value; accepted: names the artifact's row and, after
    its last comma, the role that accepted the gap, neither part empty."""
    if not colon or not value or not ctx.vocabulary.has("annotations", key):
        return False
    if key != ANNOTATION_ACCEPTED:
        return True
    artifact_row, comma, role = value.rpartition(",")
    return bool(comma and artifact_row.strip() and role.strip())


def _check_matrix_annotation(
    ctx: Context, row: MatrixRow, cell: str, context: tuple[str, Registers]
) -> None:
    where, reg = context
    if not cell:
        return
    row.annotation = cell
    if row.state != COV_NOT_COVERED:
        ctx.problem(row.line, where, f"Annotation is empty when State is {row.state}")
        return
    key, colon, value = cell.partition(":")
    key, value = key.strip(), value.strip()
    if not _annotation_fits(ctx, key, colon, value):
        ctx.problem(
            row.line,
            where,
            f"Annotation {snippet(cell)!r} is not {ANNOTATION_FORMS}",
        )
        return
    row.annotation_key = key
    if key != ANNOTATION_PARKED:
        return
    for part in value.split(","):
        case_id = part.strip()
        if not reg.is_parked(ctx.vocabulary, case_id):
            ctx.problem(
                row.line,
                where,
                f"parked: {case_id} is not a case row with a parked Status",
            )


def _check_matrix_findings(
    ctx: Context,
    row: MatrixRow,
    cell: str,
    context: tuple[str, dict[str, Finding], dict[str, ConditionRow]],
) -> list[str]:
    where, findings, conditions = context
    if row.state not in COV_GAP_STATES:
        if cell:
            ctx.problem(row.line, where, f"Finding is empty when State is {row.state}")
        return []
    ids = [part.strip() for part in cell.split(",")] if cell else []
    if not ids:
        ctx.problem(
            row.line,
            where,
            f"Finding names one or more findings when State is {row.state}",
        )
    condition = conditions.get(row.condition)
    for finding_id in ids:
        finding = findings.get(finding_id)
        if not ctx.finding_id.fullmatch(finding_id) or finding is None:
            ctx.problem(
                row.line,
                where,
                f"Finding {finding_id!r} is not a finding of this report",
            )
            continue
        if row.condition not in finding.conditions:
            ctx.problem(
                row.line,
                where,
                f"{finding_id} does not list {row.condition} in Condition",
            )
        form = _valid(ctx, finding, "Form", "forms")
        if form is not None and form not in MATRIX_FORMS:
            ctx.problem(
                row.line,
                where,
                f"{finding_id} has the form {form}, not proposal or question",
            )
        high = condition is not None and condition.band == BAND_HIGH
        # An accepted gap's finding asks whether the acceptance still holds: minor off a
        # critical step, major on a touched one, the floor check_step holds for a Step.
        if (
            row.state == COV_NOT_COVERED
            and high
            and row.annotation_key != ANNOTATION_ACCEPTED
            and finding.severity != SEVERITY_BLOCKER
        ):
            ctx.problem(
                row.line,
                where,
                f"a not-covered row of a high band condition names only blocker findings, "
                f"and {finding_id} is {finding.severity}",
            )
    return ids


@dataclass(frozen=True)
class MatrixContext:
    reg: Registers
    states: dict[str, str]
    findings: dict[str, Finding]
    conditions: dict[str, ConditionRow]
    complete: bool  # every active case row is read full or unchanged


def _parse_matrix_row(
    ctx: Context, cells: list[str], line: int, mc: MatrixContext
) -> MatrixRow:
    condition, state, cases_cell, missing_cell, annotation_cell, finding_cell = cells
    where = condition if ctx.condition_id.fullmatch(condition) else SECTION_COVERAGE
    if not ctx.condition_id.fullmatch(condition) or condition not in mc.conditions:
        ctx.problem(
            line,
            where,
            f"Condition {condition!r} is not a BC- id of the condition table",
        )
    row = MatrixRow(condition, state, [], [], None, None, [], line)
    if not ctx.vocabulary.has("coverage_states", state):
        ctx.problem(line, where, f"State {state!r} is not a coverage_states key")
        return row
    row.cases = _check_matrix_cases(ctx, row, cases_cell, (where, mc.reg, mc.states))
    row.missing = _check_matrix_missing(ctx, row, missing_cell, where)
    _check_matrix_annotation(ctx, row, annotation_cell, (where, mc.reg))
    row.findings = _check_matrix_findings(
        ctx, row, finding_cell, (where, mc.findings, mc.conditions)
    )
    if state == COV_NOT_COVERED and not mc.complete:
        ctx.problem(
            line,
            where,
            "not-covered is allowed only while every active case row is read full or unchanged",
        )
    elif state == COV_NOT_CHECKED and mc.complete:
        ctx.problem(
            line,
            where,
            "not-checked is allowed only while an active case row is not read full or unchanged",
        )
    return row


def _check_matrix_ids(
    ctx: Context, rows: list[MatrixRow], conditions: dict[str, ConditionRow], line: int
) -> None:
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.condition] = counts.get(row.condition, 0) + 1
    for condition_id in conditions:
        if counts.get(condition_id, 0) == 0:
            ctx.problem(
                line, SECTION_COVERAGE, f"{condition_id} has no row in the matrix"
            )
        elif counts[condition_id] > 1:
            ctx.problem(
                line,
                SECTION_COVERAGE,
                f"{condition_id} appears in {counts[condition_id]} rows",
            )


def _check_control(
    ctx: Context, block: Block | None, rows: list[MatrixRow], line: int
) -> str | None:
    if block is None or not block.value:
        ctx.problem(line, SECTION_COVERAGE, "Control is missing or empty")
        return None
    key = one_line(block.value).split(",", 1)[0].strip()
    if not ctx.vocabulary.has("control_results", key):
        ctx.problem(
            block.line,
            SECTION_COVERAGE,
            f"Control {key!r} is not a control_results key",
        )
        return None
    all_covered = all(row.state == COV_COVERED for row in rows)
    fits = (
        key in CONTROLS_WHEN_ALL_COVERED if all_covered else key == CONTROL_NOT_REQUIRED
    )
    if not fits:
        wanted = "reported, missed or not-run" if all_covered else "not-required"
        why = (
            "every matrix row is covered"
            if all_covered
            else "a matrix row is not covered"
        )
        ctx.problem(
            block.line,
            SECTION_COVERAGE,
            f"Control {key!r} does not fit the matrix: {why}, so it is {wanted}",
        )
        return None
    return key


def parse_coverage(
    ctx: Context, section: Section, baseline: Baseline | None, mc: MatrixContext
) -> Coverage:
    form, fields, table = coverage_form(ctx, section)
    required = required_coverage_form(baseline, mc.reg)
    # Contract reading: like R1's Earlier findings rule, the form is not judged while
    # the Baseline gives no valid State; R6 reports that.
    fits = form is not None and form == required
    if form is not None and required is not None and form != required:
        wanted = (
            "Control and the matrix, because the Baseline keeps conditions and an active "
            "case was read"
            if required == FORM_MATRIX
            else f"the single item - {NOT_MEASURED_ITEM}, because the Baseline keeps no "
            "conditions or no active case was read full, partial or unchanged"
        )
        ctx.problem(section.line, SECTION_COVERAGE, f"the section holds {wanted}")
    coverage = Coverage(form, None, [], fits, section.line)
    if form != FORM_MATRIX:
        return coverage
    coverage.rows = [
        _parse_matrix_row(ctx, cells, number, mc)
        for cells, number in table_rows(
            ctx, table, MATRIX_HEADER, SECTION_COVERAGE, False
        )
    ]
    _check_matrix_ids(ctx, coverage.rows, mc.conditions, table[0].number)
    coverage.control = _check_control(
        ctx, fields.get(F_CONTROL), coverage.rows, section.line
    )
    return coverage


def check_findings_and_matrix(
    ctx: Context, findings: list[Finding], coverage: Coverage | None
) -> None:
    """R13: a listed condition sits in a partial or not-covered row naming the finding;
    with - not measured, no finding has the criterion coverage."""
    if coverage is None:
        return
    if coverage.form == FORM_MATRIX:
        rows = coverage.rows_by_condition()
        for finding in findings:
            for condition_id in finding.conditions:
                row = rows.get(condition_id)
                if (
                    row is None
                    or row.state not in COV_GAP_STATES
                    or finding.id not in row.findings
                ):
                    ctx.problem(
                        finding.line_of(FIELD_CONDITION),
                        finding.id,
                        f"{condition_id} has no partial or not-covered matrix row that names {finding.id}",
                    )
    elif coverage.form == FORM_NOT_MEASURED:
        for finding in findings:
            if finding.criterion == CRIT_COVERAGE:
                ctx.problem(
                    finding.line,
                    finding.id,
                    "coverage was not measured (- not measured), so no finding has the "
                    "criterion coverage",
                )


def table_or_none(ctx: Context, section: Section) -> tuple[list[Line], bool]:
    """Exactly one table, or exactly the item - none; any other line is a stray.

    Returns the table (empty when there is none) and whether - none was found.
    """
    where = section.name
    table = first_table(section.body)
    if table:
        numbers = {line.number for line in table}
        rest = [line for line in section.body if line.number not in numbers]
        for block in split_blocks(rest):
            report_stray(ctx, block, where, "a row of its table")
        return table, False
    blocks = split_blocks(section.body)
    nones = [b for b in blocks if b.kind == BLOCK_ITEM and b.value == NONE_ITEM]
    if not nones:
        ctx.problem(
            section.line, where, "holds neither one table nor the single item - none"
        )
    for block in blocks:
        if not nones or block is not nones[0]:
            report_stray(ctx, block, where, "a table row or the item - none")
    return [], bool(nones)


@dataclass(frozen=True)
class ParkedRow:
    case: str
    trigger_state: str
    line: int


def check_parked(
    ctx: Context, section: Section, reg: Registers, findings: list[Finding]
) -> None:
    parked = [row.id for row in reg.cases if reg.is_parked(ctx.vocabulary, row.id)]
    table, is_none = table_or_none(ctx, section)
    if not parked:
        if table:
            ctx.problem(
                section.line,
                SECTION_PARKED,
                "no case row has a parked Status, so the section holds the single item - none",
            )
        return
    if not table:
        if is_none:
            ctx.problem(
                section.line,
                SECTION_PARKED,
                f"{', '.join(parked)} has a parked Status, so the section holds the table, "
                "not - none",
            )
        return
    seen: set[str] = set()
    for cells, number in table_rows(ctx, table, PARKED_HEADER, SECTION_PARKED, False):
        case, waits_on, trigger, trigger_state = cells
        if case not in parked:
            ctx.problem(
                number, SECTION_PARKED, f"{case} is not a case row with a parked Status"
            )
        elif case in seen:
            ctx.problem(number, SECTION_PARKED, f"{case} has two rows")
        seen.add(case)
        if not waits_on:
            ctx.problem(number, SECTION_PARKED, f"{case}: Waits on is empty")
        if not trigger:
            ctx.problem(number, SECTION_PARKED, f"{case}: Trigger is empty")
        if not ctx.vocabulary.has("trigger_states", trigger_state):
            ctx.problem(
                number,
                SECTION_PARKED,
                f"Trigger state {trigger_state!r} is not a trigger_states key",
            )
        elif trigger_state in TRIGGERS_NEEDING_A_FINDING and case in parked:
            cited = any(
                f.criterion == CRIT_PARKING and case in f.case_ids() for f in findings
            )
            if not cited:
                ctx.problem(
                    number,
                    SECTION_PARKED,
                    f"{case} has the trigger state {trigger_state}, so a parking finding "
                    "cites it in Case",
                )
    for case in parked:
        if case not in seen:
            ctx.problem(
                table[0].number,
                SECTION_PARKED,
                f"{case} has a parked Status and no row",
            )


@dataclass
class EarlierRow:
    id: str
    title: str
    state: str
    evidence: str
    quotes: list[QuoteEntry]
    line: int


def _parse_earlier_row(
    ctx: Context,
    cells: list[str],
    line: int,
    context: tuple[set[str], Registers, dict[str, str]],
) -> EarlierRow | None:
    seen, reg, states = context
    finding_id, title, state, evidence = cells
    where = SECTION_EARLIER
    valid_id = ctx.finding_id.fullmatch(finding_id) is not None
    if not valid_id:
        ctx.problem(line, where, f"Finding {finding_id!r} is not an F- or P- id")
    elif finding_id in seen:
        ctx.problem(line, where, f"{finding_id} appears twice")
    seen.add(finding_id)
    if not title:
        ctx.problem(line, where, f"{finding_id}: Title is empty")
    entries = parse_quote_cell(evidence, line) if evidence else None
    if not ctx.vocabulary.has("earlier_states", state):
        ctx.problem(line, where, f"State {state!r} is not an earlier_states key")
    elif state == EARLIER_FIXED:
        if not entries:
            ctx.problem(
                line,
                where,
                f"{finding_id}: Evidence for fixed is one or more case quote entries and "
                "nothing else",
            )
        else:
            register = (ctx.case_id, dict(reg.cases_by_id), SECTION_CASES)
            for quote in entries:
                judge_table_quote(ctx, quote, where, register, states)
    elif state in EARLIER_NEEDING_EVIDENCE and not evidence:
        ctx.problem(
            line, where, f"{finding_id}: Evidence is required when State is {state}"
        )
    return (
        EarlierRow(finding_id, title, state, evidence, entries or [], line)
        if valid_id
        else None
    )


def parse_earlier(
    ctx: Context, section: Section, reg: Registers, states: dict[str, str]
) -> tuple[list[EarlierRow], bool]:
    """The rows of Earlier findings, and whether it holds a table."""
    table, _is_none = table_or_none(ctx, section)
    if not table:
        return [], False
    seen: set[str] = set()
    rows: list[EarlierRow] = []
    # Contract reading: a table means the earlier review had findings, so it holds at
    # least one row; an earlier review with none is the item - none.
    for cells, number in table_rows(ctx, table, EARLIER_HEADER, SECTION_EARLIER, True):
        row = _parse_earlier_row(ctx, cells, number, (seen, reg, states))
        if row is not None:
            rows.append(row)
    return rows, True


def check_numbering(
    ctx: Context, findings: list[Finding], earlier: list[EarlierRow]
) -> None:
    """R10: this review continues the earlier review's numbering, per prefix."""
    largest: dict[str, int] = {}
    for row in earlier:
        match = ctx.finding_id.fullmatch(row.id)
        if match is not None:
            prefix, number = match.group(1), int(match.group(2))
            largest[prefix] = max(largest.get(prefix, 0), number)
    for finding in findings:
        match = ctx.finding_id.fullmatch(finding.id)
        if match is None or match.group(1) not in largest:
            continue
        prefix = match.group(1)
        if finding.number <= largest[prefix]:
            ctx.problem(
                finding.line,
                finding.id,
                f"the id is not greater than {prefix}{largest[prefix]}, the largest "
                f"{prefix} id of Earlier findings: this review continues the numbering",
            )


def check_carried(
    ctx: Context, findings: list[Finding], earlier: list[EarlierRow], has_table: bool
) -> None:
    """R16: a finding's Earlier names one row of Earlier findings that the earlier review
    left not-fixed or partly-fixed, and every such row is named by exactly one finding of
    this report. A fixed or no-longer-applicable row is named by none: it is not raised
    again. The carried finding is a new one, judged on the current case."""
    rows = {row.id: row for row in earlier}
    carriers: dict[str, str] = {}
    for finding in findings:
        value = finding.value(FIELD_EARLIER)
        if value is None:
            continue
        line = finding.line_of(FIELD_EARLIER)
        entry = one_line(value).strip()
        if ctx.finding_id.fullmatch(entry) is None:
            what = (
                f"Earlier {snippet(value)!r} is not one F- or P- id of Earlier findings"
            )
        elif not has_table:
            what = (
                f"Earlier names {entry}, and the report has no Earlier findings table"
            )
        elif entry not in rows:
            what = f"Earlier names {entry}, which is not a row of Earlier findings"
        elif rows[entry].state not in EARLIER_CARRIED:
            what = (
                f"Earlier names {entry}, whose State is {rows[entry].state}: only a "
                "not-fixed or partly-fixed row is carried"
            )
        elif entry in carriers:
            what = (
                f"Earlier names {entry}, which {carriers[entry]} already carries: one "
                "finding carries a row"
            )
        else:
            carriers[entry] = finding.id
            continue
        ctx.problem(line, finding.id, what)
    for row in earlier:
        if row.state in EARLIER_CARRIED and row.id not in carriers:
            ctx.problem(
                row.line,
                SECTION_EARLIER,
                f"{row.id} is {row.state} and no finding names it in Earlier: carry it "
                "as a new finding",
            )


def check_missing_in_structure(
    ctx: Context, findings: list[Finding], recheck: Recheck | None
) -> None:
    """Structure mode: a quote tagged missing is fixed before the report is shown,
    unless the Recheck marks its row changed. A declined finding is never exported, and
    fixing its quote would clear the decline, so its quote is left as found."""
    states = recheck.states if recheck is not None else {}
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
                    f"the quote in {quote.source} is tagged missing, and the Recheck does "
                    f"not say {quote.source} changed: fix the quote before the report is "
                    "shown",
                )


def _check_missing_quotes(
    ctx: Context, approved: list[Finding], recheck: Recheck | None
) -> None:
    """G4."""
    states = recheck.states if recheck is not None else {}
    choice = recheck.choice if recheck is not None else None
    for finding in approved:
        for quote in finding.quotes:
            if quote.check != CHECK_MISSING:
                continue
            moved = states.get(quote.source) == RECHECK_CHANGED
            if moved and choice == CHOICE_CONTINUE:
                continue
            if moved:
                what = (
                    f"the quote in {quote.source} is missing; {quote.source} changed, "
                    "but Choice is not continue"
                )
            else:
                what = (
                    f"the quote in {quote.source} is missing, and the Recheck does not say "
                    f"{quote.source} changed: fix the quote (its decision is then cleared "
                    "and the person decides it again) or ask the person to decline it"
                )
            ctx.problem(quote.line, finding.id, what)


def gate_checks(
    ctx: Context, findings: list[Finding], reg: Registers, recheck: Recheck | None
) -> None:
    undecided = [f for f in findings if f.value(FIELD_DECISION) is None]
    if undecided:
        ids = ", ".join(f.id for f in undecided)
        ctx.problem(
            undecided[0].line_of(FIELD_DECISION), SECTION_FINDINGS, f"undecided: {ids}"
        )
    approved = [f for f in findings if f.value(FIELD_DECISION) == DECISION_APPROVE]
    if not approved:
        return
    if recheck is None:
        ctx.problem(
            0, SECTION_RECHECK, "the section is required once a finding is approved"
        )
    else:
        if recheck.checked is None:
            ctx.problem(recheck.line, SECTION_RECHECK, "Checked is not set")
        cited_cases = {
            row_id
            for f in approved
            for row_id in (
                [case_id for case_id, _ in f.cases]
                + [q.source for q in f.quotes]
                + ([f.location_id] if f.location_id else [])
            )
            if row_id in reg.cases_by_id
        }
        wanted = [row.id for row in reg.sources] + [
            row.id for row in reg.cases if row.id in cited_cases
        ]
        missing = [
            row_id for row_id in dict.fromkeys(wanted) if row_id not in recheck.listed
        ]
        if missing:
            ctx.problem(
                recheck.line, SECTION_RECHECK, "no item for " + ", ".join(missing)
            )
        moved = {
            rid
            for rid, state in recheck.states.items()
            if state in RECHECK_NEEDS_CHOICE
        }
        citing = [f.id for f in approved if any(rid in moved for rid in f.cited_rows())]
        if citing and recheck.choice is None:
            verb = "cites" if len(citing) == 1 else "cite"
            ctx.problem(
                recheck.line,
                SECTION_RECHECK,
                f"Choice is required: {', '.join(citing)} {verb} a row checked changed, "
                "read-failed or removed",
            )
        if recheck.choice == CHOICE_REVIEW_AGAIN:
            ctx.problem(
                recheck.line,
                SECTION_RECHECK,
                "Choice is review-again while a finding is approved: those rows are "
                "reviewed again before export",
            )
    _check_missing_quotes(ctx, approved, recheck)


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


def check_earlier_section(
    ctx: Context, header: ReviewHeader | None, section: Section | None
) -> None:
    """R1: Earlier findings is present exactly when Iteration is 2 or more."""
    iteration = header.iteration if header is not None else None
    if iteration is None:
        return
    if iteration >= 2 and section is None:
        ctx.problem(
            0, SECTION_EARLIER, "the section is required when Iteration is 2 or more"
        )
    elif iteration == 1 and section is not None:
        ctx.problem(
            section.line,
            SECTION_EARLIER,
            "the section is allowed only when Iteration is 2 or more",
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
            f"line {line.number}: the finding-like heading {snippet(heading.text)!r} is "
            "outside ## Findings",
        )


@dataclass
class Parsed:
    review: ReviewHeader | None
    reg: Registers
    recheck: Recheck | None
    baseline: Baseline | None
    findings: list[Finding]
    coverage: Coverage | None
    earlier: list[EarlierRow]
    not_checked: list[str]


def _parse_registers(
    ctx: Context, found: dict[str, Section | None], review: ReviewHeader | None
) -> Registers:
    sources_section = found[SECTION_SOURCES]
    sources = parse_sources(ctx, sources_section) if sources_section is not None else []
    cases_section = found[SECTION_CASES]
    iteration = review.iteration if review is not None else None
    cases = (
        parse_cases(ctx, cases_section, iteration) if cases_section is not None else []
    )
    reg = make_registers(sources, cases)
    if review is not None:
        check_header_against_registers(ctx, review, reg, sources_section is not None)
    return reg


def parse_report(ctx: Context, lines: list[Line]) -> Parsed:
    sections = split_sections(lines)
    check_sections(ctx, sections)
    check_misplaced(ctx, lines, sections)
    found = {name: first_section(sections, name) for name in NAMED_SECTIONS}
    review_section = found[SECTION_REVIEW]
    review = parse_review(ctx, review_section) if review_section is not None else None
    check_earlier_section(ctx, review, found[SECTION_EARLIER])
    reg = _parse_registers(ctx, found, review)
    review_date = review.review_date if review is not None else None
    recheck_section = found[SECTION_RECHECK]
    recheck = (
        parse_recheck(ctx, recheck_section, review_date, reg)
        if recheck_section is not None
        else None
    )
    states = recheck.states if recheck is not None else {}
    notes = found[SECTION_SOURCE_NOTES]
    if notes is not None:
        check_source_notes(ctx, notes, reg)
    baseline_section = found[SECTION_BASELINE]
    baseline = (
        parse_baseline(ctx, baseline_section, reg, states)
        if baseline_section is not None
        else None
    )
    conditions = baseline.conditions_by_id() if baseline is not None else {}
    findings_section = found[SECTION_FINDINGS]
    findings = (
        parse_findings(ctx, findings_section, (reg, conditions, review))
        if findings_section is not None
        else []
    )
    findings_by_id: dict[str, Finding] = {}
    for finding in findings:
        findings_by_id.setdefault(finding.id, finding)
    coverage_section = found[SECTION_COVERAGE]
    complete = all(row.read in CASE_READS_COMPLETE for row in reg.active_case_rows())
    mc = MatrixContext(reg, states, findings_by_id, conditions, complete)
    coverage = (
        parse_coverage(ctx, coverage_section, baseline, mc)
        if coverage_section is not None
        else None
    )
    check_findings_and_matrix(ctx, findings, coverage)
    parked_section = found[SECTION_PARKED]
    if parked_section is not None:
        check_parked(ctx, parked_section, reg, findings)
    earlier_section = found[SECTION_EARLIER]
    earlier: list[EarlierRow] = []
    has_table = False
    if earlier_section is not None:
        earlier, has_table = parse_earlier(ctx, earlier_section, reg, states)
        if has_table:
            check_numbering(ctx, findings, earlier)
    check_carried(ctx, findings, earlier, has_table)
    not_checked_section = found[SECTION_NOT_CHECKED]
    not_checked = (
        [flatten(item.value) for item in list_items(ctx, not_checked_section)]
        if not_checked_section is not None
        else []
    )
    corrections = found[SECTION_CORRECTIONS]
    if corrections is not None:
        list_items(ctx, corrections)
    if ctx.gate:
        gate_checks(ctx, findings, reg, recheck)
    else:
        check_missing_in_structure(ctx, findings, recheck)
    if review is not None and review.declared is not None:
        parsed = sum(1 for finding in findings if not finding.is_person)
        if parsed != review.declared:
            ctx.collector.cannot_measure(
                "C5",
                f"Findings declared is {review.declared} and {parsed} F- findings were parsed",
            )
    return Parsed(
        review, reg, recheck, baseline, findings, coverage, earlier, not_checked
    )


# Output text the contract fixes.
NOT_READ_SOURCE = "{id} ({reference}): could not read"
NOT_OPENED_SOURCE = "{id} ({reference}): not opened"
PARTLY_READ_CASE = "{id} ({case}): partly read"
LISTED_CASE = "{id} ({case}): listed, body not read"
NOT_READ_CASE = "{id} ({case}): could not read"
NO_CONDITION_ITEM = "{entry}: no baseline condition"
NOT_CHECKED_ROW_ITEM = "{id}: not checked: an active case is not read in full"
UNCHECKED_QUOTE_ITEM = "{id}: quote in {row} not looked for again"
READ_FAILED_ITEM = "{id} ({reference}): could not be read again before export"
BLOCKERS_DETAIL = "(blockers: {ids})"
AFTER_FIXES_DETAIL = "({count} major, no blocker)"
UNCONFIRMED_DETAIL = "(no blocker or major; not everything was checked)"
READY_DETAIL = "(no blocker or major; everything listed was checked)"
BASELINE_UNKNOWN = "unknown: the Baseline section did not give a valid State"
NOT_GIVEN = "not given"
INDEPENDENCE_NOT_GIVEN = "independence not given"
BUILT_LINE = "built ({independence}); leak check {leak}"
NOT_BLINDED_LINE = (
    "not blinded (leak check {leak}); its conditions are not independent evidence"
)
ALL_REJECTED_LINE = "every condition was rejected ({rejected} rejected)"
NOT_MEASURED_LINE = "not measured: {why}"
DID_NOT_RUN_LINE = "not built: {why}"
COVERAGE_BUILT_LINE = (
    "{c} of {m} detailed conditions covered under {k} requirement ids ({s} stated, "
    "{d} derived); partial {p}; not covered {u} (parked {x}, blocked {y}, accepted {w}); "
    "not checked {z}; rejected {r}"
)
COVERAGE_NOT_BLINDED_LINE = (
    "not measured: baseline not blinded; as information, {c} of {m} covered, partial "
    "{p}, not covered {u}, not checked {z}"
)
COVERAGE_NO_BODIES = "not measured: no case bodies read"
COVERAGE_ALL_REJECTED = "not measured: every baseline condition was rejected"
COVERAGE_READER_DID_NOT_MEASURE = "not measured: the baseline reader did not measure"
COVERAGE_NOT_BUILT = "not measured: baseline not built"
COVERAGE_DOES_NOT_FIT = (
    "unknown: the Coverage section does not fit the Baseline and the case reads"
)
NOT_MEASURED_PREFIX = "not measured"
UNKNOWN_PREFIX = "unknown"
CONTROL_NOT_APPLICABLE = "not applicable (coverage not measured)"
CONTROL_LINES = {
    CONTROL_NOT_REQUIRED: "not required (a condition is partial, not covered or not checked)",
    CONTROL_REPORTED: "all covered: trusted (the withheld case's condition came back not covered)",
    CONTROL_MISSED: "all covered: not trusted (control missed)",
    CONTROL_NOT_RUN: "all covered: not trusted (control not run)",
}
CONTROL_UNKNOWN = "unknown: the Coverage section did not give a valid Control"
CONTROL_NOT_TRUSTED_PREFIX = "all covered: not trusted"
EARLIER_UNKNOWN = "unknown: the Review header did not give a valid Iteration"
# The cases line names each Read key so; contract reading: a key a team adds is printed
# as itself, its hyphens as spaces.
CASE_READ_LABELS = {
    CASE_READ_FULL: "read in full",
    CASE_READ_PARTIAL: "partly read",
    CASE_READ_UNCHANGED: "unchanged",
    CASE_READ_LISTED: "listed only",
    CASE_READ_COULD_NOT: "could not read",
}
NOTHING_TO_EXPORT = "nothing to export"
NOT_WRITTEN = "not written"
# In gate mode the counted findings are final only once the gate passes.
GATE_FAILED_VERDICT = "verdict: none (the gate did not pass)"
SEVERITY_LABEL = "severity"
SEVERITY_APPROVED_LABEL = "severity (approved)"
PLACEMENT_INLINE = "inline"
PLACEMENT_WHOLE = "whole-item"
PLACEMENT_AGENDA = "agenda"


def spoken(key: str) -> str:
    """A key as a printed line names it: its hyphens as spaces."""
    return key.replace("-", " ")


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


def _register_items(parsed: Parsed) -> list[str]:
    items: list[str] = []
    for row in parsed.reg.sources:
        if row.read == READ_COULD_NOT_READ:
            items.append(NOT_READ_SOURCE.format(id=row.id, reference=row.reference))
        elif row.read == READ_NOT_OPENED:
            items.append(NOT_OPENED_SOURCE.format(id=row.id, reference=row.reference))
    templates = {
        CASE_READ_PARTIAL: PARTLY_READ_CASE,
        CASE_READ_LISTED: LISTED_CASE,
        CASE_READ_COULD_NOT: NOT_READ_CASE,
    }
    for row in parsed.reg.cases:
        template = templates.get(row.read)
        if template is not None:
            items.append(template.format(id=row.id, case=row.case))
    return items


def not_checked_list(parsed: Parsed, counted: list[Finding], gate: bool) -> list[str]:
    items = list(parsed.not_checked)
    items.extend(_register_items(parsed))
    baseline = parsed.baseline
    if baseline is not None and baseline.has_table:
        named = {step_key(row.requirement) for row in baseline.conditions}
        items.extend(
            NO_CONDITION_ITEM.format(entry=entry)
            for entry in baseline.requirement_ids
            if step_key(entry) not in named
        )
    if parsed.coverage is not None:
        items.extend(
            NOT_CHECKED_ROW_ITEM.format(id=row.condition)
            for row in parsed.coverage.rows
            if row.state == COV_NOT_CHECKED
        )
    for finding in counted:
        items.extend(
            UNCHECKED_QUOTE_ITEM.format(id=finding.id, row=quote.source)
            for quote in finding.quotes
            if quote.check == CHECK_UNCHECKED
        )
    if gate and parsed.recheck is not None:
        states = parsed.recheck.states
        items.extend(
            READ_FAILED_ITEM.format(id=row.id, reference=row.reference)
            for row in parsed.reg.sources
            if states.get(row.id) == RECHECK_READ_FAILED
        )
        items.extend(
            READ_FAILED_ITEM.format(id=row.id, reference=row.case)
            for row in parsed.reg.cases
            if states.get(row.id) == RECHECK_READ_FAILED
        )
    return items


def baseline_line(baseline: Baseline | None) -> str:
    if baseline is None or baseline.state is None:
        return BASELINE_UNKNOWN
    leak = baseline.leak or NOT_GIVEN
    why = baseline.why_not or NOT_GIVEN
    if baseline.state == BASE_BUILT:
        independence = (
            spoken(baseline.independence)
            if baseline.independence is not None
            else INDEPENDENCE_NOT_GIVEN
        )
        return BUILT_LINE.format(independence=independence, leak=leak)
    if baseline.state == BASE_NOT_BLINDED:
        return NOT_BLINDED_LINE.format(leak=leak)
    if baseline.state == BASE_ALL_REJECTED:
        return ALL_REJECTED_LINE.format(rejected=baseline.discards)
    if baseline.state == BASE_NOT_MEASURED:
        return NOT_MEASURED_LINE.format(why=why)
    if baseline.state == BASE_DID_NOT_RUN:
        return DID_NOT_RUN_LINE.format(why=why)
    return BASELINE_UNKNOWN


def _matrix_counts(baseline: Baseline, coverage: Coverage) -> dict[str, int]:
    states = [row.state for row in coverage.rows]
    not_covered = [row for row in coverage.rows if row.state == COV_NOT_COVERED]
    classes = [row.cls for row in baseline.conditions]
    return {
        "c": states.count(COV_COVERED),
        "m": len(baseline.conditions),
        "k": len(baseline.requirement_ids),
        "s": classes.count(CLASS_STATED),
        "d": classes.count(CLASS_DERIVED),
        "p": states.count(COV_PARTIAL),
        "u": len(not_covered),
        "x": sum(1 for row in not_covered if row.annotation_key == ANNOTATION_PARKED),
        "y": sum(1 for row in not_covered if row.annotation_key == ANNOTATION_BLOCKED),
        "w": sum(1 for row in not_covered if row.annotation_key == ANNOTATION_ACCEPTED),
        "z": states.count(COV_NOT_CHECKED),
        "r": baseline.discards,
    }


def coverage_line(baseline: Baseline | None, coverage: Coverage | None) -> str:
    """Contract reading: no valid State decides first, then a Coverage whose form does
    not fit (R7), then the line of the Baseline State."""
    if baseline is None or baseline.state is None:
        return BASELINE_UNKNOWN
    if coverage is None or not coverage.fits:
        return COVERAGE_DOES_NOT_FIT
    state = baseline.state
    if state in STATES_WITH_CONDITIONS:
        if coverage.form != FORM_MATRIX:
            return COVERAGE_NO_BODIES
        counts = _matrix_counts(baseline, coverage)
        if state == BASE_BUILT:
            return COVERAGE_BUILT_LINE.format(**counts)
        return COVERAGE_NOT_BLINDED_LINE.format(**counts)
    lines = {
        BASE_ALL_REJECTED: COVERAGE_ALL_REJECTED,
        BASE_NOT_MEASURED: COVERAGE_READER_DID_NOT_MEASURE,
        BASE_DID_NOT_RUN: COVERAGE_NOT_BUILT,
    }
    return lines.get(state, BASELINE_UNKNOWN)


def control_line(baseline: Baseline | None, coverage: Coverage | None) -> str:
    """The control counts only for a built baseline: a not-blinded one has its coverage
    not measured, so no withheld case can make "all covered" trusted, whatever Control
    says."""
    measured = (
        baseline is not None
        and baseline.state == BASE_BUILT
        and coverage is not None
        and coverage.fits
        and coverage.form == FORM_MATRIX
    )
    if not measured or coverage is None:
        return CONTROL_NOT_APPLICABLE
    if coverage.control is None:
        return CONTROL_UNKNOWN
    return CONTROL_LINES.get(coverage.control, CONTROL_UNKNOWN)


def earlier_line(vocabulary: Vocabulary, parsed: Parsed) -> str:
    iteration = parsed.review.iteration if parsed.review is not None else None
    if iteration is None:
        return EARLIER_UNKNOWN
    if iteration == 1:
        return NONE_ITEM
    states = [row.state for row in parsed.earlier]
    counts = ", ".join(
        f"{spoken(key)} {states.count(key)}"
        for key in vocabulary.keys["earlier_states"]
    )
    return f"iteration {iteration}; {counts}"


@dataclass(frozen=True)
class Lines:
    """The derived lines that travel with the verdict, without their labels."""

    baseline: str
    coverage: str
    control: str
    not_checked: list[str]


def everything_checked(lines: Lines) -> bool:
    return not (
        lines.not_checked
        or lines.coverage.startswith((NOT_MEASURED_PREFIX, UNKNOWN_PREFIX))
        or lines.control.startswith((CONTROL_NOT_TRUSTED_PREFIX, UNKNOWN_PREFIX))
    )


def verdict_of(counted: list[Finding], lines: Lines) -> tuple[str, str, list[str]]:
    """The verdict key, its printed detail and the counted blocker ids."""
    blocking = [f.id for f in counted if f.severity == SEVERITY_BLOCKER]
    if blocking:
        return (
            VERDICT_NEEDS_REWORK,
            BLOCKERS_DETAIL.format(ids=", ".join(blocking)),
            blocking,
        )
    majors = sum(1 for f in counted if f.severity == SEVERITY_MAJOR)
    if majors:
        return VERDICT_AFTER_FIXES, AFTER_FIXES_DETAIL.format(count=majors), []
    if not everything_checked(lines):
        return VERDICT_UNCONFIRMED, UNCONFIRMED_DETAIL, []
    return VERDICT_READY, READY_DETAIL, []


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


def quote_export(quote: QuoteEntry) -> dict[str, object]:
    return {
        "source": quote.source,
        "exact": quote.exact,
        "before": quote.before,
        "after": quote.after,
        "check": quote.check,
    }


def condition_export(parsed: Parsed, condition_id: str) -> dict[str, object]:
    conditions = (
        parsed.baseline.conditions_by_id() if parsed.baseline is not None else {}
    )
    row = conditions.get(condition_id)
    out: dict[str, object] = {"id": condition_id}
    if row is not None:
        out.update(
            requirement=row.requirement,
            condition=row.condition,
            **{"class": row.cls},
            technique=row.technique or None,
            quote=quote_export(row.quote) if row.quote is not None else None,
            band=row.band,
        )
    coverage = parsed.coverage
    matrix = (
        coverage.rows_by_condition()
        if coverage is not None and coverage.form == FORM_MATRIX
        else None
    )
    found = matrix.get(condition_id) if matrix is not None else None
    if found is None:
        out.update(state=None, covering=None, missing=None, annotation=None)
    else:
        out.update(
            state=found.state,
            covering=[quote_export(q) for q in found.cases],
            missing=list(found.missing),
            annotation=found.annotation,
        )
    return out


def flags_of(
    finding: Finding, reg: Registers, states: dict[str, str]
) -> tuple[bool, bool]:
    """changed: a cited row checked changed or removed; and not_rechecked: a cited row
    whose fresh read failed, or a ticket, page or file source or a case row checked
    not-rechecked. Contract reading: a finding cites a row as G3 reads it, in Case,
    Source, a Quote entry or Location."""
    cited = finding.cited_rows()
    changed = any(
        states.get(row_id) in (RECHECK_CHANGED, RECHECK_REMOVED) for row_id in cited
    )
    not_rechecked = False
    for row_id in cited:
        state = states.get(row_id)
        if state == RECHECK_READ_FAILED:
            not_rechecked = True
        elif state == RECHECK_NOT_RECHECKED:
            source = reg.sources_by_id.get(row_id)
            if row_id in reg.cases_by_id or (
                source is not None and source.kind in RECHECKED_KINDS
            ):
                not_rechecked = True
    return changed, not_rechecked


def finding_export(
    finding: Finding,
    placement: tuple[str, int | None],
    parsed: Parsed,
    states: dict[str, str],
) -> dict[str, object]:
    value = finding.value
    changed, not_rechecked = flags_of(finding, parsed.reg, states)
    return {
        "id": finding.id,
        "criterion": finding.criterion,
        "severity": finding.severity,
        "title": finding.title,
        "form": value("Form"),
        "addressee": value("Addressee"),
        "provenance": value("Provenance"),
        "earlier": value(FIELD_EARLIER),
        "cases": [{"id": cid, "location": where} for cid, where in finding.cases],
        "conditions": [condition_export(parsed, cid) for cid in finding.conditions],
        "sources": [{"id": sid, "location": where} for sid, where in finding.sources],
        "anchor": {
            "type": value("Anchor"),
            "quotes": [quote_export(quote) for quote in finding.quotes],
            "searched": value("Searched"),
            "belongs": value("Belongs"),
            "location": value(FIELD_LOCATION),
        },
        "problem": value("Problem"),
        "table": value("Table"),
        "reason": value("Reason"),
        "misses": value("Misses"),
        "step": value("Step"),
        "rule": value("Rule"),
        "ask": value("Ask"),
        "proposal": value("Proposal"),
        "rewrite": value("Rewrite"),
        "note": value("Note"),
        "placement": placement[0],
        "inline_quote": placement[1],
        "changed": changed,
        "not_rechecked": not_rechecked,
    }


def placement_in(
    finding: Finding, destination: str, reg: Registers, states: dict[str, str]
) -> tuple[str, int | None]:
    if destination.partition(":")[0] != DEST_PAGE:
        return PLACEMENT_WHOLE, None
    on_page = {row.id for row in reg.sources if row.reference == destination}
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


def reviewed_against(parsed: Parsed, members: list[Finding]) -> list[str]:
    """The register ids the group's findings cite, with the quote and the covering
    cases of each condition they list; sources first, then cases, in register order."""
    conditions = (
        parsed.baseline.conditions_by_id() if parsed.baseline is not None else {}
    )
    matrix = parsed.coverage.rows_by_condition() if parsed.coverage is not None else {}
    cited: set[str] = set()
    for finding in members:
        cited.update(finding.cited_rows())
        for condition_id in finding.conditions:
            row = conditions.get(condition_id)
            if row is not None and row.quote is not None:
                cited.add(row.quote.source)
            covering = matrix.get(condition_id)
            if covering is not None:
                cited.update(quote.source for quote in covering.cases)
    return [row.id for row in parsed.reg.sources if row.id in cited] + [
        row.id for row in parsed.reg.cases if row.id in cited
    ]


def build_groups(
    ctx: Context, parsed: Parsed, approved: list[Finding], states: dict[str, str]
) -> tuple[list[dict[str, object]], list[dict[str, object]], set[str]]:
    """The destination groups, the agenda, and the ids of every finding they reach.

    Contract reading: checker.md names the groups case:, suite:, ticket: and page:, the
    destinations of the shipped file that take a value, and the agenda discussion, the
    one that takes none; a key a team adds groups by the same attribute, so an approved
    finding never reaches C8 for a destination the vocabulary allows.
    """
    alone = ctx.vocabulary.alone_keys("destinations")
    order: list[str] = []
    for finding in parsed.findings:
        order.extend(
            d for d in finding.destinations if d not in alone and d not in order
        )
    groups: list[dict[str, object]] = []
    reached: set[str] = set()
    for destination in order:
        members = export_order(
            ctx.vocabulary, [f for f in approved if destination in f.destinations]
        )
        if not members:
            continue
        kind, _colon, value = destination.partition(":")
        groups.append(
            {
                "destination": destination,
                "kind": kind,
                "value": value,
                "total": len(members),
                "blocking": sum(1 for f in members if f.severity == SEVERITY_BLOCKER),
                "reviewed_against": reviewed_against(parsed, members),
                "findings": [
                    finding_export(
                        f,
                        placement_in(f, destination, parsed.reg, states),
                        parsed,
                        states,
                    )
                    for f in members
                ],
            }
        )
        reached.update(f.id for f in members)
    on_agenda = [f for f in approved if any(d in alone for d in f.destinations)]
    agenda = [
        finding_export(f, (PLACEMENT_AGENDA, None), parsed, states)
        for f in export_order(ctx.vocabulary, on_agenda)
    ]
    reached.update(f.id for f in on_agenda)
    return groups, agenda, reached


def _header_value(review: ReviewHeader | None, name: str) -> str | None:
    return review.value(name) if review is not None else None


def build_export(
    ctx: Context,
    report_path: str,
    parsed: Parsed,
    verdict: tuple[str, str, list[str]],
    extras: tuple[int, Lines],
) -> tuple[dict[str, object], list[str]]:
    """The export object and the ids of approved findings it would lose (C8)."""
    counted, lines = extras
    recheck = parsed.recheck
    states = recheck.states if recheck is not None else {}
    approved = [f for f in parsed.findings if finding_state(f) in APPROVED_STATES]
    groups, agenda, reached = build_groups(ctx, parsed, approved, states)
    review = parsed.review
    severities = ctx.vocabulary.keys["severities"]
    earlier_review = _header_value(review, F_EARLIER_REVIEW)
    export: dict[str, object] = {
        "format": EXPORT_FORMAT,
        "report": report_path,
        "scope": _header_value(review, F_SCOPE),
        "designed_from": _header_value(review, F_DESIGNED_FROM),
        "slug": _header_value(review, F_SLUG),
        "date": _header_value(review, F_DATE),
        "iteration": review.iteration if review is not None else None,
        "earlier_review": None
        if earlier_review in (None, NONE_ITEM)
        else earlier_review,
        "checked": recheck.checked if recheck is not None else None,
        "choice": recheck.choice if recheck is not None else None,
        "verdict": {
            "key": verdict[0],
            "blocking": verdict[2],
            "counted": counted,
            "baseline": lines.baseline,
            "coverage": lines.coverage,
            "control": lines.control,
            "not_checked": lines.not_checked,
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
                "recheck": states.get(row.id),
            }
            for row in parsed.reg.sources
        ],
        "cases": [
            {
                "id": row.id,
                "case": row.case,
                "suite": row.suite,
                "kind": row.kind,
                "status": row.status,
                "version": row.version,
                "hash": row.hash,
                "read": row.read,
                "recheck": states.get(row.id),
            }
            for row in parsed.reg.cases
        ],
        "earlier": [
            {
                "id": row.id,
                "title": row.title,
                "state": row.state,
                "evidence": row.evidence or None,
                "quotes": [quote_export(quote) for quote in row.quotes],
            }
            for row in parsed.earlier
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


def cases_line(vocabulary: Vocabulary, reg: Registers) -> str:
    reads = [row.read for row in reg.cases]
    parts = ", ".join(
        f"{CASE_READ_LABELS.get(key, spoken(key))} {reads.count(key)}"
        for key in vocabulary.keys["case_reads"]
    )
    parked = sum(1 for row in reg.cases if reg.is_parked(vocabulary, row.id))
    automated = sum(1 for row in reg.cases if row.kind == KIND_AUTOMATED)
    return f"cases: listed {len(reg.cases)}, {parts}; parked {parked}; automated {automated}"


def summary_lines(
    ctx: Context, parsed: Parsed, verdict: tuple[str, str, list[str]], lines: Lines
) -> list[str]:
    keys = ctx.vocabulary.keys
    findings = parsed.findings
    review = parsed.review
    declared = review.declared if review is not None else None
    reviewed = sum(1 for f in findings if not f.is_person)
    if not ctx.gate:
        verdict_line = f"verdict (provisional): {verdict[0]} {verdict[1]}"
    elif ctx.collector.problems or ctx.collector.cannot:
        verdict_line = GATE_FAILED_VERDICT
    else:
        verdict_line = f"verdict: {verdict[0]} {verdict[1]}"
    scan = _header_value(review, F_DUPLICATE_SCAN)
    out = [
        f"mode: {MODE_GATE if ctx.gate else MODE_STRUCTURE}",
        f"findings: declared {UNKNOWN if declared is None else declared}, parsed "
        f"{reviewed}, person {len(findings) - reviewed}",
        severity_line(ctx, findings),
        count_line(
            "state", keys["finding_states"], [finding_state(f) for f in findings]
        ),
        count_line(
            "provenance", keys["provenance"], [f.value("Provenance") for f in findings]
        ),
        cases_line(ctx.vocabulary, parsed.reg),
        f"baseline: {lines.baseline}",
        f"coverage: {lines.coverage}",
        f"control: {lines.control}",
        f"earlier: {earlier_line(ctx.vocabulary, parsed)}",
        f"duplicates: {flatten(scan) if scan is not None else NOT_GIVEN}",
        verdict_line,
    ]
    out.extend(f"not checked: {item}" for item in lines.not_checked or [NONE_ITEM])
    problems = sorted(ctx.collector.problems, key=lambda p: p[0])
    out.append(f"problems: {len(problems)}")
    out.extend(
        f"problem: line {line}: {where}: {what}" for line, where, what in problems
    )
    if ctx.gate:
        criteria = criteria_counts(ctx.vocabulary, findings)
        parts = [
            f"{k} approved {v['approved']} declined {v['declined']}"
            for k, v in criteria.items()
        ]
        out.append("criteria: " + ("; ".join(parts) if parts else NONE_ITEM))
    return out


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise InvocationError(message)


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the
    last value silently, so a second --input would decide, unseen, which file is read."""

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
        help="a vocabulary file used in place of the one the Review header names and of "
        "the one beside the script; goes with --mode only",
    )
    parser.add_argument(
        "--hash",
        dest="hash_file",
        action=_Once,
        help="print the version marker of this file, or of standard input given -",
    )
    parser.add_argument(
        "--leak-check",
        action="store_true",
        help="read one JSON object from standard input or the --input file, or the "
        "files of the --input-dir folder, and report leaking signals",
    )
    parser.add_argument(
        "--input",
        action=_Once,
        help="with --leak-check: read the JSON object from this file in place of "
        "standard input, for a body too long for a command line",
    )
    parser.add_argument(
        "--input-dir",
        action=_Once,
        help="with --leak-check: read the input from this folder's plain text files "
        "(reader-input.txt, reply.txt, cases/RC-<n>.txt, optional earlier-ids.txt)",
    )
    parser.add_argument(
        "--show-text",
        action="store_true",
        help="with --leak-check: show each leaking sequence's words and each leaking "
        "value in place of where they stand in the case",
    )
    parser.add_argument(
        "--locate",
        action=_Once,
        help="print the words or the token a leak line's location ('words <first> to "
        "<last>' or 'token <n>') points at in the part on standard input",
    )
    parser.add_argument("report", nargs="?", help="the report file")
    args = parser.parse_args(argv)
    given = [o for o in (args.input, args.input_dir) if o is not None]
    if given and not args.leak_check:
        raise InvocationError("--input and --input-dir go with --leak-check only")
    if args.show_text and not args.leak_check:
        raise InvocationError("--show-text goes with --leak-check only")
    if len(given) > 1:
        raise InvocationError("--leak-check takes --input or --input-dir, not both")
    others = (args.mode, args.export, args.vocabulary, args.report, args.locate)
    if args.leak_check:
        if args.hash_file is not None or any(o is not None for o in others):
            raise InvocationError(
                "--leak-check takes no option but --input or --input-dir and "
                "--show-text, and no report"
            )
        return args
    if args.hash_file is not None:
        if any(o is not None for o in others):
            raise InvocationError(
                "--hash takes one path or -, and no other option or report"
            )
        return args
    if args.locate is not None:
        rest = (args.mode, args.export, args.vocabulary, args.report)
        if any(o is not None for o in rest):
            raise InvocationError(
                "--locate takes one location and standard input, and no other option "
                "or report"
            )
        # The form is checked here, once; the argument is not echoed, since a part's
        # words given in its place would otherwise reach the output.
        args.location = LOCATION_RE.fullmatch(args.locate)
        if args.location is None:
            raise InvocationError(
                "--locate takes 'words <first> to <last>' or 'token <n>', each number "
                "counted from 1, as a leak line prints it after the part"
            )
        return args
    if args.vocabulary is not None and args.mode is None:
        raise InvocationError("--vocabulary goes with --mode only")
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
    lines = Lines(
        baseline_line(parsed.baseline),
        coverage_line(parsed.baseline, parsed.coverage),
        control_line(parsed.baseline, parsed.coverage),
        not_checked_list(parsed, counted, ctx.gate),
    )
    verdict = verdict_of(counted, lines)
    export_text = NOT_WRITTEN
    if ctx.gate and not collector.problems and not collector.cannot:
        report_path = exported_report_path(args.report)
        export, lost = build_export(
            ctx, report_path, parsed, verdict, (len(counted), lines)
        )
        if lost:
            collector.cannot_measure("C8", "the export would lose " + ", ".join(lost))
        elif write_export(Path(args.export), export, collector):
            export_text = (
                NOTHING_TO_EXPORT if export["nothing_to_export"] else args.export
            )
    out = summary_lines(ctx, parsed, verdict, lines)
    for condition in collector.cannot:
        print(f"cannot measure: {condition}")
    for line in out:
        print(line)
    if ctx.gate:
        print(f"export: {export_text}")
    if collector.cannot:
        return EXIT_CANNOT_MEASURE
    return EXIT_PROBLEMS if collector.problems else EXIT_CLEAN


def read_input_file(path: Path) -> bytes | None:
    """A file's bytes, or None after printing cannot-measure condition C2."""
    try:
        if not path.is_file():
            print(f"cannot measure: C2: {path} is missing or is not a file")
            return None
        return path.read_bytes()
    except OSError as exc:
        print(
            f"cannot measure: C2: {path} could not be read ({exc.__class__.__name__})"
        )
        return None


UTF8_BOM = b"\xef\xbb\xbf"


def normalised_body(data: bytes) -> bytes:
    """A case body as its marker reads it from standard input: a leading UTF-8 byte-order
    mark dropped first, then CRLF and CR as LF and the trailing newlines removed, so one
    body piped two ways has one marker."""
    data = data.removeprefix(UTF8_BOM)
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").rstrip(b"\n")


def print_hash(target: str, stdin: BinaryIO) -> int:
    """Print hash:<first 12 hex characters of the SHA-256> of a file's bytes unchanged,
    or of the normalised body on standard input for -; a pipe that holds nothing once
    its trailing newlines are gone more often means a failed read than an empty case."""
    if target == STDIN_ARGUMENT:
        data = normalised_body(stdin.read())
        if not data:
            print("cannot measure: C2: - found nothing on standard input")
            return EXIT_CANNOT_MEASURE
    else:
        found = read_input_file(Path(target))
        if found is None:
            return EXIT_CANNOT_MEASURE
        data = found
    print(f"{HASH_MARKER}:{hashlib.sha256(data).hexdigest()[:HASH_LENGTH]}")
    return EXIT_CLEAN


# The leak check's starting values, not calibrated.
SEQUENCE_WORDS = 6
TITLE_MIN_WORDS = 3
VALUE_MIN_CHARACTERS = 4
TOKEN_PUNCTUATION = ".,;:!?()[]{}\"'"
WORD_RE = re.compile(r"[^\W_]+")
DIGIT_RE = re.compile(r"\d")
# Contract reading: <n> in RC-<n> and BC-<n> is an id's number, from 1 without leading
# zeros (Ids in report-format.md).
REVIEW_ID_RE = re.compile(r"(?:RC|BC)-[1-9]\d*")
LEAK_CASE_KEYS = ("id", "title", "body")
# The --input-dir folder: plain text files in place of the JSON object's fields.
LEAK_READER_FILE = "reader-input.txt"  # reader_input
LEAK_REPLY_FILE = "reply.txt"  # baseline
LEAK_EARLIER_FILE = "earlier-ids.txt"  # earlier_ids, one per line; optional
LEAK_CASES_FOLDER = "cases"  # one file per case, named by its RC- id
CASE_FILE_RE = re.compile(r"RC-([1-9]\d*)\.txt")
# The part of a case a sequence or value line names, so the line need not show its words.
PART_TITLE = "title"
PART_BODY = "body"
# A location as a sequence or value line prints it after the part, which --locate takes:
# words <first> to <last>, or token <n>, each number counted from 1.
LOCATION_RE = re.compile(
    r"words (?P<first>[1-9]\d*) to (?P<last>[1-9]\d*)|token (?P<token>[1-9]\d*)"
)


def words_of(text: str) -> list[str]:
    """The runs of letters and digits, lowercased."""
    return [word.lower() for word in WORD_RE.findall(text)]


def tokens_of(text: str) -> list[str]:
    """The runs of non-whitespace, with the listed punctuation stripped from both ends."""
    stripped = (raw.strip(TOKEN_PUNCTUATION) for raw in text.split())
    return [token for token in stripped if token]


def print_location(location: re.Match[str], stdin: BinaryIO) -> int:
    """Print what a leak line's location points at in the part on standard input: its
    words, lowercased and joined by one space, or its token, counted by words_of and
    tokens_of as the leak check counts them. The input is read as a case file is, UTF-8
    with a leading byte-order mark dropped; on exit 2 no word of it is printed."""
    text = _decoded(stdin.read())
    if text is None:
        print("cannot measure: C2: standard input is not UTF-8")
        return EXIT_CANNOT_MEASURE
    if not text.strip():
        print("cannot measure: C2: --locate found nothing on standard input")
        return EXIT_CANNOT_MEASURE
    if location["token"] is not None:
        counted, kind = tokens_of(text), "tokens"
        first = last = int(location["token"])
    else:
        counted, kind = words_of(text), "words"
        first, last = int(location["first"]), int(location["last"])
    if first > last or last > len(counted):
        print(
            f"cannot measure: C12: {location[0]} is not in the {len(counted)} {kind} "
            "on standard input"
        )
        return EXIT_CANNOT_MEASURE
    print(" ".join(counted[first - 1 : last]))
    return EXIT_CLEAN


class ScannedText:
    """One text as the leak check reads it: its words, sequences and tokens."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.words = words_of(text)
        self.padded = " " + " ".join(self.words) + " "
        self.sequences = {
            tuple(self.words[i : i + SEQUENCE_WORDS])
            for i in range(len(self.words) - SEQUENCE_WORDS + 1)
        }
        self.token_list = tokens_of(text)
        self.tokens = set(self.token_list)

    def has_id(self, case_id: str) -> bool:
        """The id with no letter, digit, - or _ directly before or after it."""
        pattern = f"(?<![\\w-]){re.escape(case_id)}(?![\\w-])"
        return re.search(pattern, self.text) is not None

    def has_words(self, words: list[str]) -> bool:
        return f" {' '.join(words)} " in self.padded


def _case_errors(index: int, case: object) -> list[str]:
    if not isinstance(case, dict):
        return [f"cases[{index}] is not an object"]
    errors = [
        f"cases[{index}] lacks the key {key!r}"
        for key in LEAK_CASE_KEYS
        if key not in case
    ]
    if errors:
        return errors
    if not isinstance(case["id"], str) or not case["id"]:
        errors.append(f"cases[{index}]: id is not a string that is not empty")
    if not isinstance(case["title"], str):
        errors.append(f"cases[{index}]: title is not a string")
    if case["body"] is not None and not isinstance(case["body"], str):
        errors.append(f"cases[{index}]: body is neither a string nor null")
    return errors


@dataclass(frozen=True)
class LeakCase:
    id: str
    title: str
    body: str | None  # None when the body was not read

    def parts(self) -> list[tuple[str, str]]:
        """The title and the body, each with its part's name, read separately; a body
        not read is skipped."""
        title = (PART_TITLE, self.title)
        return [title] if self.body is None else [title, (PART_BODY, self.body)]


@dataclass(frozen=True)
class LeakInput:
    baseline: str
    reader_input: str
    cases: list[LeakCase]
    earlier_ids: list[str]


def _leak_input(loaded: dict[str, object]) -> LeakInput:
    """The validated object as the scan reads it; leak_input_errors checked every type."""
    raw_cases = loaded["cases"]
    cases = [
        LeakCase(
            str(cast("dict[str, object]", case)["id"]),
            str(cast("dict[str, object]", case)["title"]),
            case["body"] if isinstance(case["body"], str) else None,
        )
        for case in (
            cast("list[object]", raw_cases) if isinstance(raw_cases, list) else []
        )
        if isinstance(case, dict)
    ]
    earlier = loaded.get("earlier_ids")
    earlier_ids = (
        [str(e) for e in cast("list[object]", earlier)]
        if isinstance(earlier, list)
        else []
    )
    return LeakInput(
        str(loaded["baseline"]), str(loaded["reader_input"]), cases, earlier_ids
    )


def leak_input_errors(
    data: bytes, source: str = LEAK_SOURCE_STDIN
) -> tuple[LeakInput | None, list[str]]:
    """The leak-check input and its cannot-measure conditions (C10, then C11); source
    names where the bytes came from, standard input or the --input file."""
    try:
        loaded = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, [f"C10: {source} is not JSON"]
    if not isinstance(loaded, dict):
        return None, [f"C10: {source} is not one JSON object"]
    loaded = cast("dict[str, object]", loaded)
    errors: list[str] = []
    for key in ("format", "baseline", "reader_input", "cases"):
        if key not in loaded:
            errors.append(f"the key {key!r} is missing")
    fmt = loaded.get("format")
    if "format" in loaded and (
        isinstance(fmt, bool) or fmt != LEAK_FORMAT or not isinstance(fmt, int)
    ):
        errors.append(f"format is not {LEAK_FORMAT}")
    for key in ("baseline", "reader_input"):
        if key in loaded and not isinstance(loaded[key], str):
            errors.append(f"{key} is not a string")
    cases = loaded.get("cases")
    if "cases" in loaded and not isinstance(cases, list):
        errors.append("cases is not a list")
    elif isinstance(cases, list):
        for index, case in enumerate(cast("list[object]", cases)):
            errors.extend(_case_errors(index, case))
    earlier = loaded.get("earlier_ids")
    if "earlier_ids" in loaded and (
        not isinstance(earlier, list)
        or not all(isinstance(e, str) for e in cast("list[object]", earlier))
    ):
        errors.append("earlier_ids is not a list of strings")
    if errors:
        return None, ["C10: " + "; ".join(errors)]
    nothing: list[str] = []
    baseline = loaded["baseline"]
    if isinstance(baseline, str) and not baseline.strip():
        nothing.append("C11: baseline is empty or only whitespace")
    if loaded["cases"] == []:
        nothing.append("C11: cases is an empty list")
    return (None, nothing) if nothing else (_leak_input(loaded), [])


def _decoded(data: bytes) -> str | None:
    """A file's text as UTF-8 with a leading byte-order mark dropped; None when it is not
    UTF-8."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def _folder_case(text: str) -> LeakCase | None:
    """A case file: its first line the case's own id and its title, the rest its body,
    null when nothing follows; None when the first line holds no id."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n")
    first, _newline, rest = lines.partition("\n")
    parts = first.split(maxsplit=1)
    if not parts:
        return None
    title = parts[1].strip() if len(parts) > 1 else ""
    return LeakCase(parts[0], title, rest if rest.strip() else None)


def _folder_cases(folder: Path, errors: list[str]) -> list[LeakCase]:
    """The cases of the folder's cases/, in the order of their RC- numbers."""
    cases_dir = folder / LEAK_CASES_FOLDER
    if not cases_dir.is_dir():
        errors.append(f"{LEAK_CASES_FOLDER}/ is missing or is not a folder")
        return []
    entries = sorted(cases_dir.iterdir())
    if not entries:
        errors.append(f"{LEAK_CASES_FOLDER}/ is empty")
    numbered: list[tuple[int, LeakCase]] = []
    for path in entries:
        name = f"{LEAK_CASES_FOLDER}/{path.name}"
        match = CASE_FILE_RE.fullmatch(path.name)
        if match is None or not path.is_file():
            errors.append(f"{name} is not a file named RC-<n>.txt")
            continue
        text = _decoded(path.read_bytes())
        case = None if text is None else _folder_case(text)
        if text is None:
            errors.append(f"{name} is not UTF-8")
        elif case is None:
            errors.append(f"{name}: the first line holds no case id")
        else:
            numbered.append((int(match.group(1)), case))
    return [case for _number, case in sorted(numbered, key=lambda pair: pair[0])]


def _folder_texts(folder: Path, errors: list[str]) -> dict[str, str]:
    """reader-input.txt, reply.txt and, when present, earlier-ids.txt, as text."""
    texts: dict[str, str] = {}
    for name in (LEAK_READER_FILE, LEAK_REPLY_FILE, LEAK_EARLIER_FILE):
        path = folder / name
        if not path.is_file():
            if name != LEAK_EARLIER_FILE or path.exists():
                errors.append(f"{name} is missing or is not a file")
            continue
        text = _decoded(path.read_bytes())
        if text is None:
            errors.append(f"{name} is not UTF-8")
        else:
            texts[name] = text
    return texts


def _folder_earlier_ids(text: str, errors: list[str]) -> list[str]:
    """One earlier id per line of earlier-ids.txt, blank lines skipped."""
    found: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        earlier_id = line.strip()
        if not earlier_id:
            continue
        if len(earlier_id.split()) > 1:
            errors.append(f"{LEAK_EARLIER_FILE} line {number} holds more than one id")
        found.append(earlier_id)
    return found


def leak_folder_input(folder: Path) -> tuple[LeakInput | None, list[str]]:
    """The leak-check input from the plain text files of a folder, built as the JSON
    object's fields are, and its cannot-measure conditions (C2, C10, then C11)."""
    if not folder.is_dir():
        return None, [f"C2: {folder} is missing or is not a folder"]
    errors: list[str] = []
    try:
        texts = _folder_texts(folder, errors)
        cases = _folder_cases(folder, errors)
    except OSError as exc:
        where = exc.filename or folder
        return None, [f"C2: {where} could not be read ({exc.__class__.__name__})"]
    earlier_ids = _folder_earlier_ids(texts.get(LEAK_EARLIER_FILE, ""), errors)
    if errors:
        return None, ["C10: " + "; ".join(errors)]
    if not texts[LEAK_REPLY_FILE].strip():
        return None, [f"C11: {LEAK_REPLY_FILE} is empty or only whitespace"]
    reply, reader = texts[LEAK_REPLY_FILE], texts[LEAK_READER_FILE]
    return LeakInput(reply, reader, cases, earlier_ids), []


def sequence_line(case_id: str, words: list[str], run: list[int]) -> str:
    """One hit for leaking sequences that start at consecutive word positions, as
    --show-text prints it: the words from the first one's first word to the last one's
    last word, counted, and shown in full up to twice the sequence length, else as its
    first and last sequence's words."""
    span = words[run[0] : run[-1] + SEQUENCE_WORDS]
    shown = span
    if len(span) > 2 * SEQUENCE_WORDS:
        shown = [*span[:SEQUENCE_WORDS], "...", *span[-SEQUENCE_WORDS:]]
    return f"leak: {len(span)}-word sequence from {case_id}: {' '.join(shown)}"


def sequence_location(case_id: str, part: str, run: list[int]) -> str:
    """The same hit by default: counted, and located by its part and the numbers of its
    first and last word, counted from 1, so no word of the case reaches the output."""
    first, last = run[0] + 1, run[-1] + SEQUENCE_WORDS
    count = last - first + 1
    return (
        f"leak: {count}-word sequence from {case_id}: {part}, words {first} to {last}"
    )


def value_line(
    case_id: str, part: str, token: str, number: int, show_text: bool
) -> str:
    """One leaking value: the token itself with --show-text, else its part and its
    number among the part's tokens, counted from 1."""
    if show_text:
        return f"leak: value {token} from {case_id}"
    return f"leak: value from {case_id}: {part}, token {number}"


class LeakScan:
    """The leaking signals of one input, each distinct text reported once."""

    def __init__(
        self, baseline: ScannedText, reader: ScannedText, show_text: bool = False
    ) -> None:
        self.baseline = baseline
        self.reader = reader
        self.show_text = show_text
        self.reported: set[str] = set()
        self.lines: list[str] = []

    def report(self, text: str, line: str) -> None:
        self.reported.add(text)
        self.lines.append(line)

    def case_ids(self, cases: list[LeakCase]) -> None:
        for case in cases:
            if case.id in self.reported:
                continue
            if self.baseline.has_id(case.id) and not self.reader.has_id(case.id):
                self.report(case.id, f"leak: case id {case.id}")

    def titles(self, cases: list[LeakCase]) -> None:
        for case in cases:
            words = words_of(case.title)
            text = " ".join(words)
            if len(words) < TITLE_MIN_WORDS or text in self.reported:
                continue
            if self.baseline.has_words(words) and not self.reader.has_words(words):
                self.report(text, f"leak: title of {case.id}")

    def _new_leaking_sequence(self, words: list[str], start: int) -> bool:
        """The sequence at start shows in the reply, not in the input, and was not
        reported before; it is then marked reported."""
        gram = tuple(words[start : start + SEQUENCE_WORDS])
        text = " ".join(gram)
        if text in self.reported:
            return False
        if gram not in self.baseline.sequences or gram in self.reader.sequences:
            return False
        self.reported.add(text)
        return True

    def _sequence_hit(
        self, case_id: str, part: str, words: list[str], run: list[int]
    ) -> None:
        if self.show_text:
            self.lines.append(sequence_line(case_id, words, run))
        else:
            self.lines.append(sequence_location(case_id, part, run))

    def sequences(self, cases: list[LeakCase]) -> None:
        """Leaking sequences at consecutive word positions of one title or body are one
        hit, so one copied phrase is one line for the person to rule."""
        for case in cases:
            for part, text in case.parts():
                words = words_of(text)
                run: list[int] = []
                for start in range(len(words) - SEQUENCE_WORDS + 1):
                    if not self._new_leaking_sequence(words, start):
                        continue
                    if run and start != run[-1] + 1:
                        self._sequence_hit(case.id, part, words, run)
                        run = []
                    run.append(start)
                if run:
                    self._sequence_hit(case.id, part, words, run)

    def values(self, cases: list[LeakCase]) -> None:
        for case in cases:
            for part, text in case.parts():
                for number, token in enumerate(tokens_of(text), start=1):
                    if len(token) < VALUE_MIN_CHARACTERS or not DIGIT_RE.search(token):
                        continue
                    if token in self.reported:
                        continue
                    if (
                        token in self.baseline.tokens
                        and token not in self.reader.tokens
                    ):
                        line = value_line(case.id, part, token, number, self.show_text)
                        self.report(token, line)

    def review_ids(self) -> None:
        # Contract reading: no case orders this group, so it follows the baseline.
        for token in self.baseline.token_list:
            if not REVIEW_ID_RE.fullmatch(token) or token in self.reported:
                continue
            if token not in self.reader.tokens:
                self.report(token, f"leak: review id {token}")

    def earlier_ids(self, earlier: list[str]) -> None:
        # Contract reading: no case orders this group, so it follows earlier_ids.
        for earlier_id in earlier:
            if earlier_id in self.reported:
                continue
            if (
                earlier_id in self.baseline.tokens
                and earlier_id not in self.reader.tokens
            ):
                self.report(earlier_id, f"leak: earlier report id {earlier_id}")


def leak_given(
    stdin: BinaryIO, input_path: str | None, input_dir: str | None
) -> tuple[LeakInput | None, list[str]]:
    """The input from the --input-dir folder, the --input file or standard input, and its
    cannot-measure conditions. A --input file that cannot be read has its C2 line printed
    by read_input_file and comes back as no input and no condition."""
    if input_dir is not None:
        return leak_folder_input(Path(input_dir))
    if input_path is None:
        return leak_input_errors(stdin.read(), LEAK_SOURCE_STDIN)
    found = read_input_file(Path(input_path))
    if found is None:
        return None, []
    return leak_input_errors(found, LEAK_SOURCE_FILE)


def run_leak_check(
    stdin: BinaryIO,
    input_path: str | None = None,
    input_dir: str | None = None,
    show_text: bool = False,
) -> int:
    """Scan the reply for signals of the cases; the input comes from standard input, or
    from the --input file or the --input-dir folder when one is named, and then standard
    input is not read. A sequence or value is located in its case, or with show_text
    shown in words."""
    given, conditions = leak_given(stdin, input_path, input_dir)
    if given is None:
        for condition in conditions:
            print(f"cannot measure: {condition}")
        return EXIT_CANNOT_MEASURE
    cases = given.cases
    scan = LeakScan(
        ScannedText(given.baseline), ScannedText(given.reader_input), show_text
    )
    scan.case_ids(cases)
    scan.titles(cases)
    scan.sequences(cases)
    scan.values(cases)
    scan.review_ids()
    scan.earlier_ids(given.earlier_ids)
    titles = sum(1 for case in cases if case.title != "")
    bodies = sum(1 for case in cases if case.body is not None and case.body != "")
    print(f"leak check (partial by design): {LEAK_FOUND if scan.lines else LEAK_CLEAN}")
    for line in scan.lines:
        print(line)
    print(
        f"scanned: baseline {len(scan.baseline.words)} words; reader input "
        f"{len(scan.reader.words)} words; cases {len(cases)} (titles {titles}, bodies "
        f"{bodies}); sequences of {SEQUENCE_WORDS} words, titles of {TITLE_MIN_WORDS} "
        f"words or more, values of {VALUE_MIN_CHARACTERS} characters or more"
    )
    return EXIT_PROBLEMS if scan.lines else EXIT_CLEAN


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
            return block.value
    return None


# Copies of this helper live in requirements-review's check_report.py and release-readiness's check_release_readiness.py: change all three, or file a task naming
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


def main(argv: list[str] | None = None, stdin: BinaryIO | None = None) -> int:
    """Run the checker; stdin is standard input's bytes unless a caller passes them."""
    try:
        args = parse_args(argv)
    except InvocationError as exc:
        print(f"cannot measure: C1: {exc}")
        return EXIT_CANNOT_MEASURE
    source = stdin if stdin is not None else sys.stdin.buffer
    if args.leak_check:
        return run_leak_check(source, args.input, args.input_dir, args.show_text)
    if args.hash_file is not None:
        return print_hash(args.hash_file, source)
    if args.locate is not None:
        return print_location(args.location, source)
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
