"""Check a prior-art catalogue, and optionally its plan, against the verdict rules.

The catalogue format, the verdict vocabularies and the seven consistency rules are defined once,
in this skill's references/catalogue-format.md and references/verdicts.md; the constants below
repeat them for the one script that checks them.

    check_catalogue.py --stage inventory|verdicts <catalogue.md>
        [--plan <plan.md>] [--source-root <dir>] [--target-root <dir>]
        [--onboard --target-index <target-index.md>]

Every path is given whole (absolute): the printed line runs in the skill's folder, where a relative
path would name a file of the skill, so a relative path is cannot-measure.

Standard error carries the scan surface (`read:` lines). Standard output carries the result:
`cannot measure:` lines, the counts by kind, carrier, kit status, action and grade and the
have-or-better rows with a `covers:` clause and with each run mark, with --plan the counts by tier
and cost, the coverage line, the met lessons with a `covers:` clause, the plan's path citations
resolved and the count of those of a path both trees hold, with --onboard the local-item and
kit-skill counts,
`not checked:` lines, then `problems: <n>` and one line per problem as
`<file>:<line>: <row>: <rule>: <message>`.

With --plan, every path citation anywhere in the plan (`path:line` or `path:first-last`, in any
section, inside backticks or not) resolves to a file and a line under --source-root, --target-root
or the plan's own folder; one that none of them holds is a `plan citation` problem, a shortened
path above all (`scaffold.py:414-425` for `src/kitcli/scaffold.py:414-425`),
and the problem names the whole paths under the pinned roots that end in it. A line with no path
(`:115`), a line written `#L12`, `#12`, `#L12C3` or `:L12` (either case of `L`), a citation directly
inside underscores (`_docs/a.md:3_`), an absolute path and one that climbs out with `..` are
problems with or without a root. A link to a heading
(`guide.md#3-install`, a date `#2026-12-21`) and an issue reference (`owner/repo#7`) are no
citation; a bare `#12` after a path with no extension is a line, a problem, where a root holds a
file at that path (`scripts/run#12`).
When a pinned root the citation may name was not given (the source's is not needed for a text
source), an unresolved citation is `not checked`, never passed.
With two different pinned roots given, the resolved citations of a path both trees hold
(`AGENTS.md:40`), which pass when either tree has the line, are counted on the line
`plan citations of a path both trees hold: <n>`; which tree each means is not checked.

Markdown is read strictly: a line that starts with `|` and belongs to no table, a line that a
renderer would read as one more row of a table, a table whose header is a near miss of one the
checker reads, and such a table or row indented four columns (a list item's content, or code), in
a blockquote or in an HTML comment are each reported, never dropped. Fenced code and HTML
comments follow CommonMark as far as a reading that tracks no list item can: a fence counts only
where a renderer opens one and ends with the quote or list item that holds it, and a fence-like
line in an HTML block opens none. Where that reading guesses a fence's end wrong, a backstop
(`check_backstop`) names every line that reads as a table row and is neither judged above nor in a
fenced block that every reading of the list items closes.

Known limits, each of which passes with exit 0 although a renderer shows a table the checker did
not read. A catalogue written in the documented format (references/catalogue-format.md) produces
none of them; they were found only in files planted to find them:
  - a line holding only a tag, or a backtick line that opens no fence, right under a table: both
    readings end the table there, a renderer does not, so a row after it without a leading `|`
    goes unread;
  - odd HTML inside a blockquote (a tag whose quoted attribute holds `>`, a tag followed by a
    no-break space, `<source>` with text, a `> >` line inside an HTML block), then a quoted
    fence-like line: the readings pair that line with the next one and hide what lies between;
  - a line of paragraph text, then a tag-only line, then a `<pre>`, `<script>` or `<!DOCTYPE`
    start: the renderer's HTML block runs past the blank line, both readings end it there;
  - a one-column table whose delimiter row holds no `|`: the backstop looks for a delimiter row
    with a pipe. No catalogue row renders from it, since a renderer drops the cells past the
    header's one.

Exit 0 clean, 1 problems, 2 cannot measure (never a pass; it takes precedence over 1), Python
older than 3.11 included (`stopped: Python 3.11 or later is needed`, before anything is read).
Python 3.11 standard library only; starts no program; every path is an argument.
"""

from __future__ import annotations

import argparse
import datetime
import html
import io
import os
import re
import stat
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import cast

# An older interpreter stops here, before any `zip(strict=)` below fails: cannot-measure with
# the reason, never a remedy ("fix the header") that no edit of the file can satisfy.
if sys.version_info[:2] < (3, 11):  # noqa: UP036 - the stop is for interpreters below the target
    sys.stderr.write("stopped: Python 3.11 or later is needed\n")
    raise SystemExit(2)

EXIT_CLEAN = 0
EXIT_PROBLEMS = 1
EXIT_CANNOT_MEASURE = 2

STAGE_INVENTORY = "inventory"
STAGE_VERDICTS = "verdicts"

COL_ID = "Id"
COL_AREA = "Area"
COL_KIND = "Kind"
COL_CARRIER = "Carrier"
COL_PRACTICE = "Practice"
COL_SOURCE = "Source evidence"
COL_GRADE = "Grade"
COL_STATUS = "Kit status"
COL_KIT = "Kit evidence"
COL_ACTION = "Action"
COL_REASON = "Reason"
COL_TRIGGER = "Reopen trigger"
COL_LANDS = "Lands in"
CATALOGUE_COLUMNS = (
    COL_ID,
    COL_AREA,
    COL_KIND,
    COL_CARRIER,
    COL_PRACTICE,
    COL_SOURCE,
    COL_GRADE,
    COL_STATUS,
    COL_KIT,
    COL_ACTION,
    COL_REASON,
    COL_TRIGGER,
    COL_LANDS,
)
# Cells an inventory must fill; the other six are the fit cells, which it may leave empty.
INVENTORY_CELLS = (
    COL_ID,
    COL_AREA,
    COL_KIND,
    COL_CARRIER,
    COL_PRACTICE,
    COL_SOURCE,
    COL_GRADE,
)

FIELD_COLUMNS = ("Field", "Value")
SOURCE_FIELD = "Source"
SOURCE_PIN = "Source pin"
TARGET_PIN = "Target pin"
PIN_FIELDS = (SOURCE_PIN, TARGET_PIN)
SOURCE_KINDS = ("repository", "harness", "text")
KIND_TEXT = "text"

COL_NUMBER = "No."
COL_TIER = "Tier"
COL_COST = "Cost"
COL_URGENT = "Urgent"
COL_FROM = "From"
SUGGESTION_COLUMNS = (
    COL_NUMBER,
    "Suggestion",
    COL_TIER,
    COL_COST,
    COL_URGENT,
    COL_LANDS,
    COL_FROM,
)

# The plan's Lessons table (extension-plan's references/plan-format.md, section 6): a lesson the
# target has met names, in its Target cell, the line that covers the same surface.
COL_LESSON = "Lesson"
COL_LESSON_TARGET = "Target"
LESSON_COLUMNS = (COL_LESSON, COL_SOURCE, COL_LESSON_TARGET)
MET_WORD = "met"

COL_LOCAL_ITEM = "Local item"
COL_OUTCOME = "Outcome"
COL_COUNTERPART = "Kit counterpart"
COL_UPSTREAM = "Upstream"
LOCAL_COLUMNS = (COL_LOCAL_ITEM, COL_OUTCOME, COL_COUNTERPART, COL_UPSTREAM, COL_FROM)
COL_FOLDER = "Folder"
LACKING_COLUMNS = ("Kit skill", "Pack", COL_FOLDER, "Why it matters here")
SKILLS_COLUMNS = ("Skill", "Pack", COL_FOLDER, "Read")

KINDS = ("rule", "flow", "process", "concept", "approach", "practice")
CARRIERS = (
    "skill",
    "instruction-file",
    "rule-file",
    "hook",
    "command",
    "agent",
    "mcp",
    "script",
    "ci",
    "test",
    "config",
    "code",
    "doc",
    "history",
    "text",
)
KIT_STATUSES = ("have", "better", "partial", "absent", "n/a")
ACTIONS = (
    "adopt",
    "adapt",
    "measure",
    "depend",
    "recommend",
    "defer",
    "reject",
    "keep",
)
GRADE_LETTERS = ("A", "B", "C", "D", "E", "F")
GRADE_DIGITS = ("1", "2", "3", "4")
TIERS = ("1", "2", "3", "M")
COSTS = ("S", "M", "L")
URGENT_VALUES = ("yes", "no")

STATUS_HAVE = ("have", "better")
STATUS_BETTER = "better"
STATUS_NEEDS_CITATION = ("have", "better", "partial")
STATUS_ABSENT = "absent"
STATUS_NA = "n/a"
ACTION_KEEP = "keep"
ACTION_ADOPT = "adopt"
PLANNING_ACTIONS = ("adopt", "adapt", "measure", "depend", "recommend")
STRONG_EVIDENCE_ACTIONS = ("adopt", "adapt", "depend", "recommend")
STRONG_LETTERS = ("A", "B", "C", "D")
# Adopt takes a practice as it is, so discussion alone (D) does not carry it.
ADOPT_LETTERS = ("A", "B", "C")
STRONG_DIGIT = "1"
CONTRADICTED_DIGIT = "4"
CONTRADICTED_ACTIONS = ("reject", "defer", "keep")
NA_ACTIONS = ("reject", "defer")
TRIGGER_ACTIONS = ("defer", "reject")
NOT_PLANNABLE = ("reject", "defer", "keep")
CONFLICT_PREFIX = "conflict: "
CONFLICT_WORD = "conflict"
CODE_MARK = "`"
# A Reason that opens with one word and a colon (markup around the word allowed): only the
# reserved word may stand there, in any case and with any spacing after the colon. A colon
# followed by a slash or a backslash opens a URL or a path, not a label. Matched on the Reason as
# a reader sees it (`seen_text`), so a character nobody sees cannot hide the prefix.
REASON_LABEL = re.compile(
    r"[ \t*_`]*(?P<word>[A-Za-z][A-Za-z-]*)[*_`]*[ \t]*:(?![/\\])"
)
# The Reason's first word; one that starts like the reserved word but is not the label is a near
# miss (`Conflicts with ...:`, `conflict with ...`).
FIRST_WORD = re.compile(r"[ \t*_`]*(?P<word>[A-Za-z][A-Za-z-]*)")

OUTCOME_CONFLICT = "conflict"
OUTCOME_REPLACE = "replace"
OUTCOME_KEEP = "keep"
OUTCOME_MERGE = "merge"
# The order the outcome is derived in: the first that fits wins.
OUTCOMES = (OUTCOME_CONFLICT, OUTCOME_REPLACE, OUTCOME_KEEP, OUTCOME_MERGE)
OUTCOME_COUNT_ORDER = (OUTCOME_REPLACE, OUTCOME_MERGE, OUTCOME_KEEP, OUTCOME_CONFLICT)
NONE_CELL = "-"

RULE_TABLE = "table"
RULE_CELLS = "cells"
RULE_REQUIRED = "required cell"
RULE_ID = "id"
RULE_DUPLICATE = "duplicate id"
RULE_VOCABULARY = "vocabulary"
RULE_CITATION = "citation"
RULE_RESOLUTION = "resolution"
RULE_PLAN_COVERAGE = "plan coverage"
RULE_PLAN_FROM = "plan from"
RULE_PLAN_VOCABULARY = "plan vocabulary"
RULE_PLAN_DUPLICATE = "duplicate suggestion"
RULE_ONBOARD_COVERAGE = "onboard coverage"
RULE_ONBOARD_FROM = "onboard from"
RULE_ONBOARD_OUTCOME = "onboard outcome"
RULE_ONBOARD_COUNTERPART = "onboard counterpart"
RULE_ONBOARD_UPSTREAM = "onboard upstream"
RULE_LACKING = "kit skills lacking"
RULE_LESSON_COVERAGE = "lesson coverage"
RULE_PLAN_CITATION = "plan citation"

ID_PATTERN = re.compile(r"[A-Z]\.[0-9]{2,3}")
GRADE_PATTERN = re.compile(r"([A-Z])([0-9])")
COMMIT_PATTERN = re.compile(r"[0-9a-fA-F]{7,40}")
SNAPSHOT_PATTERN = re.compile(r"snapshot:sha256:[0-9a-fA-F]{12}")
FETCHED_PATTERN = re.compile(
    r"fetched:([0-9]{4}-[0-9]{2}-[0-9]{2}) sha256:[0-9a-fA-F]{12}"
)
PATH_CITATION = re.compile(
    r"(?P<path>[^:\s][^:]*):(?P<start>[0-9]+)(?:-(?P<end>[0-9]+))?"
)
# A path citation anywhere in the plan's text, read as the kit's own citation grammar reads one
# (core's `checks.py`, `scan_citations`): PATH `:` LINES, where PATH is segments of letters, digits,
# `_`, `.`, `@`, `+` and `-` joined by `/` (a backslash parses, to be refused by name), possibly
# from a root, its last segment ending in an extension (a `.`, a letter, up to nine letters or
# digits) or holding a letter after a `/`; LINES is a line or a range, the dash a hyphen or what a
# word processor sets in its place. A token starts at no letter, digit, `_`, `.`, `/`, `\`, `@`, `+`
# or `-`, which keeps `13:45:12`, `0.3.45:59` and `3:1` from reading as citations. Underscores
# after the lines end the token unless the word goes on after them (`_see docs/a.md:3_`). A line
# with no path before it (`, :115` after a citation, `_:115_`) is read too, as one that names no
# file. What that grammar only counts, a citation directly inside underscores (`_docs/a.md:3_`,
# where the first may be the name's own), is a problem here (`plan_citations`).
PLAN_DASH = r"[-\u2010-\u2015\u2212]"
PLAN_LINES = rf"[0-9]{{1,18}}(?:{PLAN_DASH}[0-9]{{1,18}})?"
PLAN_SEGMENT = r"[\w.@+-]+"
PLAN_JOINER = r"(?:/|\\+)"
PLAN_EXTENSION = r"\.[^\W\d_][^\W_]{0,9}"
PLAN_CITATION = re.compile(
    rf"""
    (?:
        (?<![\w./\\@+-])
        (?P<path>
            {PLAN_JOINER}?
            (?:
                (?:{PLAN_SEGMENT}{PLAN_JOINER})+ (?=[\w.@+-]*[^\W\d_]) {PLAN_SEGMENT}
              | [\w.@+-]*{PLAN_EXTENSION}
            )
        )
        (?:
            :(?P<lines>{PLAN_LINES})
            # a line as a link anchor (`#L12`, `#L12-L15`, `#12`, GitHub's `#L12C3-L15C9`) or with
            # an `L` (`:L12`), in either letter case: named, not read. One that a `-` follows is
            # a heading's slug (`#3-install`, `#l1-cache`, a date `#2026-12-21`), never a line.
          | (?P<anchor>
                (?:\#[Ll]?|:[Ll]) [0-9]{{1,18}} (?:C[0-9]{{1,18}})?
                (?:{PLAN_DASH}[Ll]?[0-9]{{1,18}}(?:C[0-9]{{1,18}})?)?
                (?!-)
            )
        )
      | (?<![\w./\\@+:-]) (?:_+(?=:{PLAN_LINES}_))? :(?P<bare>{PLAN_LINES})
    )
    (?!_*[^\W_])
    """,
    re.VERBOSE,
)
PLAN_RANGE_DASH = re.compile(PLAN_DASH)
# A further line behind the lines of a citation, in a form that is not read: the end of a range that
# is no number (`414-L425`, `414-425x`), or a comma and a line (`414, 425`). One in a date, a time or
# a decimal is no line, nor is one that a word follows (`, 3 callers`), unless it is past the lines
# before it: of 46 such places in real documents all 6 of the smaller numbers were prose, and 36 of
# the 40 larger ones were lines.
PLAN_FURTHER_LINE = re.compile(
    rf"{PLAN_DASH}[Ll]?[0-9]\w*"
    rf"|,[ ]?[Ll]?(?P<line>[0-9]{{1,18}})(?:{PLAN_DASH}[Ll]?[0-9]{{1,18}})?"
    rf"(?!{PLAN_DASH}|[\w%:/]|\.[0-9])(?=(?P<word>[ ][^\W\d_])?)"
)
# A bare `#<n>` after a path whose last part has no extension is an issue or pull request
# reference (`owner/repo#7`), unless a root holds a file at that path (`scripts/run#12`); after a
# file name (`scaffold.py#12`) it is a line.
PLAN_BARE_ANCHOR = re.compile(r"\#[0-9]")
PLAN_PATH_EXTENSION = re.compile(rf"{PLAN_EXTENSION}\Z")
# A URL is blanked before the scan, so a path or a port inside one is never a citation of its own.
PLAN_URL = re.compile(r"(?<!\w)https?://[^\s<>`\"|()\[\]]+")
# The tail of a path pattern (`from-<author>.md:3`, `2026-*.md:3`) names no file: a path that is
# only an extension, right after a star or a `<name>` placeholder that a path character precedes.
PLAN_EXTENSION_ONLY = re.compile(PLAN_EXTENSION)
PLAN_PATTERN_HEAD = re.compile(r"[\w.@+/-](?:\*+|<[^<>\s]+>)\Z")
PLAN_PATTERN_REACH = 200
PLAN_FOLDER = "the plan's folder"
MAX_NAMED_FILES = 3
SKIPPED_FOLDERS = frozenset({".git"})
DRIVE_LETTER = re.compile(r"[A-Za-z]:[/\\]")
NUMBER = re.compile(r"[1-9][0-9]*")
BRANCH = re.compile(r"[A-Za-z0-9._/-]+")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SEPARATOR_CELL = re.compile(r":?-+:?")
PIPE = "|"
ESCAPED_PIPE = "\\|"
# A pipe not preceded by a backslash breaks a cell; `\|` stays inside it (a hook's `Edit\|Write`).
CELL_BREAK = re.compile(r"(?<!\\)\|")
# CommonMark line endings; U+2028, U+0085 and a form feed are not, so they stay inside a line.
LINE_ENDING = re.compile(r"\r\n|\r|\n")
# What a reader does not see in front of a `|`: format characters (zero-width spaces and joiners,
# bidirectional marks, a byte-order mark, a soft hyphen), marks with no base (variation
# selectors), controls, and the Hangul fillers; a `|` behind them still reads as a table line.
# Three sibling scripts hold sets of their own, because each asks another question and no skill's
# script imports another skill's; a change here is read against all three:
# score_rescan.py's is this one with unassigned code points (Cn) and U+2800 added, and it escapes
# them in what it prints; scan_hidden_text.py reports Default_Ignorable_Code_Point, Cf and
# controls, but no space and no other mark; acquire_local.py drops only Cf and what can split a token.
# Category Cf alone is no such set: variation selectors, U+034F, the Hangul fillers and U+2028 lie
# outside it, and unicodedata does not expose the derived property.
INVISIBLE_CATEGORIES = frozenset({"Cf", "Mn", "Me", "Cc"})
INVISIBLE_FILLERS = frozenset({"\u115f", "\u1160", "\u3164", "\uffa0"})
# A header cell is compared without its punctuation and symbols (emphasis, code marks, colons).
MARKUP_CATEGORY_CLASSES = frozenset({"P", "S"})
FENCE_OPEN = re.compile(r" {0,3}(?P<fence>`{3,}|~{3,})(?P<info>.*)")
FENCE_CLOSE = re.compile(r" {0,3}(?P<fence>`{3,}|~{3,})[ \t]*")
# An inline HTML tag in a header cell (`<b>Id</b>`, `Kit<br>status`) reads as nothing a reader sees.
INLINE_TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:[ \t][^<>]*)?/?>")
# A blockquote line: up to three spaces, then `>`.
QUOTE_START = re.compile(r" {0,3}>")
QUOTE_MARKER = ">"
# A block (a fence, a quote, an HTML block) starts at most three columns past its container's
# content; four or more is indented code.
MAX_BLOCK_INDENT = 3
# An HTML comment block (CommonMark 4.6, condition 2) runs from `<!--` to the first line holding
# `-->`, blank lines included, and renders as nothing. The end is searched from the opener's
# `--`, so `<!-->` and `<!--->` close on their own line.
COMMENT_START = re.compile(r" {0,3}<!--")
COMMENT_OPEN = "<!--"
COMMENT_END = "-->"
COMMENT_END_FROM = len("<!")
# The other HTML blocks' end conditions (CommonMark 4.6, conditions 1, 3, 4 and 5); a block of
# conditions 6 and 7 ends at a blank line. Inside any HTML block a fence-like line opens no fence.
HTML_BLOCK_ENDS = (
    (
        re.compile(r" {0,3}<(?:script|pre|style|textarea)(?:[ \t>]|$)", re.IGNORECASE),
        re.compile(r"</(?:script|pre|style|textarea)>", re.IGNORECASE),
    ),
    (re.compile(r" {0,3}<!--"), re.compile(r"-->")),
    (re.compile(r" {0,3}<\?"), re.compile(r"\?>")),
    (re.compile(r" {0,3}<!\[CDATA\["), re.compile(r"\]\]>")),
    (re.compile(r" {0,3}<![A-Za-z]"), re.compile(r">")),
)
BLANK_LINE = re.compile(r"\A[ \t]*\Z")
# The backstop (`table_shaped`, `FenceProof`, `check_backstop`): a line that starts with `|` once
# its nesting is stripped reads as a table row to a renderer or an agent, wherever it sits, when
# it holds this many unescaped `|`.
TABLE_SHAPED_PIPES = 2
# A list item's content starts at least two columns in (`- x`), so a non-blank line indented less
# ends every list item, and every fence and indented code block in one.
LIST_CONTENT_MIN = 2
# A line that may start an HTML block in some container: `<` and a letter, `/`, `!` or `?`. Wider
# than CommonMark's starts on purpose: the backstop only gives up where it sees one.
HTML_MAYBE_START = re.compile(r"<[A-Za-z/!?]")
# A list item's marker and the spaces after it: a bullet, or one to nine digits and `.` or `)`.
LIST_MARKER = re.compile(r"(?:[-+*]|[0-9]{1,9}[.)])(?:[ \t]+|$)")
# Quote markers no list item can hold: the first at most one column in, each next one right after
# the last and its one optional space (a list item's content starts two columns in at the least).
QUOTE_TIGHT = re.compile(r" ?(?:> ?)+")
# Where a line stands against an open fence.
FENCE_INSIDE = "inside"
FENCE_CLOSED = "closed"
FENCE_LEFT = "left"
# Only a space and a tab indent a line for a renderer; any other character before a `|` is named.
INDENT_CHARS = " \t"
# What nests a line in a container the checker does not read as a table's place: leading spaces
# and tabs (indented code, a list item's content) and blockquote markers.
NESTING = " \t>"
# After these, a line indented four columns opens an indented code block (it cannot interrupt a
# paragraph): an ATX heading, a thematic break (which also matches a `---` setext underline), and
# a `=` setext underline right after a line of text.
ATX_HEADING = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
THEMATIC_BREAK = re.compile(
    r" {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$"
)
SETEXT_UNDERLINE = re.compile(r" {0,3}=+[ \t]*")
# A line that starts another block ends a table; any other non-blank line is one more row.
BLOCK_START = re.compile(
    r" {0,3}(?:#{1,6}(?:[ \t]|$)|>|[-+*](?:[ \t]|$)|[0-9]{1,9}[.)](?:[ \t]|$)|`{3,}|~{3,}"
    r"|(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$)"
)
# CommonMark's HTML block starts (section 4.6, conditions 1 to 7, the 7th only for a tag alone on
# its line). A line that opens with an inline tag and goes on (`<b>x</b> | ...`) starts none, so a
# renderer shows it as one more row.
HTML_BLOCK_TAGS = (
    "address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|"
    "dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|"
    "header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|"
    "param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul"
)
HTML_BLOCK_START = re.compile(
    r" {0,3}(?:<(?:script|pre|style|textarea)(?:[ \t>]|$)|<!--|<\?|<![A-Za-z]|<!\[CDATA\["
    rf"|</?(?:{HTML_BLOCK_TAGS})(?:[ \t]|/?>|$)"
    r"|</?[A-Za-z][A-Za-z0-9-]*(?:[ \t]+[^<>]*)?/?>[ \t]*$)",
    re.IGNORECASE,
)
# A line indented this many columns opens an indented code block after a blank line, a heading
# (ATX or setext), a thematic break, a closed fence or a table (whose rows it ends, counted from
# the table's own indentation).
CODE_INDENT = 4
# A header this wide or narrower could be an expected one only when it also holds the expected
# key column (Skill, Kit skill): its other columns (Pack, Folder, Read) head inventory tables of
# other things too.
KEYED_WIDTH = 4
NESTED_IN_CODE = "indented four or more columns"
NESTED_IN_QUOTE = "in a blockquote"
NESTED_IN_COMMENT = "in an HTML comment"
# Why a nested table goes unread, and what to do, for each place a table can hide.
NESTED_WHY = {
    NESTED_IN_CODE: (
        "inside a list item a renderer shows it as a table",
        "move it to the margin, or put an example in a fenced block",
    ),
    NESTED_IN_QUOTE: (
        "a renderer shows it as a table inside the quote",
        "move it to the margin, or put an example in a fenced block",
    ),
    NESTED_IN_COMMENT: (
        "a renderer shows nothing of it",
        "move its rows into the table outside the comment, or delete them",
    ),
}
TAB_STOP = 4

CITATION_SEPARATOR = "; "
FROM_SEPARATOR = ", "
SEARCHED = "searched:"
# Coverage, not existence: a have or better row names the target's line that handles the same
# surface as the source's practice, `covers: <kit citation> <surface>`. The citation is the
# clause's first word, or runs between two backticks when its path holds a space.
COVERS = "covers:"
COVERS_NEAR_MISS = re.compile(r"[ \t*_`]*covers?[ \t]*:", re.IGNORECASE)
COVERS_EXAMPLE = "covers: <kit citation> <the surface it handles>"
# A have or better row says whether anybody ran the target's mechanism: a part of its Reason, cut
# at `;`, is `not run` or `ran: <what was run, and what it showed>`, in any case and any markup.
NOT_RUN = "not run"
RAN = "ran:"
RUN_MARK_TRIM = " \t*_`."
# What follows `ran:` where nobody ran anything: one placeholder and no more, since a command can
# begin with `<tmp>/`, or a text that says so. `none` and the like alone, since a run can show that
# "none of the hooks fired". `not run` with any reason: only a word behind it that begins none makes it
# what a run showed (`not run as root it exits 1`).
RAN_NOTHING = re.compile(
    r"<[^<>]*>\Z|(?:none|nothing|nothing was run|n/a)\Z"
    r"|not run(?![^\W_])(?!\s+[*_`]*(?!(?:because|since|yet|here|at all)\b)[^\W_])"
)
QUOTE_OPEN = 'quote:"'
QUOTE_CLOSE = '"'
MAX_QUOTE_WORDS = 25
MIN_PHRASINGS = 2

FORM_PATH = "path"
FORM_COMMIT = "commit"
FORM_ISSUE = "issue"
FORM_PR = "pr"
FORM_PARA = "para"
FORM_QUOTE = "quote"
FORM_BRANCH = "branch"
FORM_SPEC = "spec"
PREFIX_FORMS = (
    FORM_COMMIT,
    FORM_ISSUE,
    FORM_PR,
    FORM_PARA,
    FORM_QUOTE,
    FORM_BRANCH,
    FORM_SPEC,
)
# A path citation whose whole path is one of these is a misspelt prefix, not a file.
PREFIX_WORDS = frozenset(
    word for form in PREFIX_FORMS for word in (form, form + "s", form + "es")
)
SOURCE_FORMS = (FORM_PATH, FORM_COMMIT, FORM_ISSUE, FORM_PR, FORM_PARA, FORM_QUOTE)
TEXT_SOURCE_FORMS = (FORM_PARA, FORM_QUOTE)
KIT_FORMS = (FORM_PATH, FORM_PR, FORM_BRANCH, FORM_SPEC)
# A coverage clause cites code that handles the surface: an open spec only plans it.
COVERS_FORMS = (FORM_PATH, FORM_PR, FORM_BRANCH)
# Work in flight: a branch or a pull request builds code; an open spec only plans it.
IN_FLIGHT_CODE_FORMS = frozenset({FORM_BRANCH, FORM_PR})
SIDE_SOURCE = "source"
SIDE_TARGET = "target"
ROOT_OPTION = {SIDE_SOURCE: "--source-root", SIDE_TARGET: "--target-root"}


@dataclass(frozen=True)
class TableRow:
    line: int
    cells: tuple[str, ...]


@dataclass(frozen=True)
class Table:
    line: int
    header: tuple[str, ...]
    has_delimiter: bool
    rows: tuple[TableRow, ...]


@dataclass(frozen=True)
class Block:
    """A run of consecutive lines that start with `|`, and the line that ended it; for a run
    inside indented code or a blockquote, where it sits."""

    lines: tuple[tuple[int, str], ...]
    after: tuple[int, str] | None
    where: str = ""


@dataclass(frozen=True)
class Blocks:
    """The table lines of a file: their runs, the runs nested in indented code, a blockquote or
    an HTML comment, a fence or a comment never closed, and the lines whose `|` stands behind
    characters a reader does not see."""

    runs: tuple[Block, ...]
    nested: tuple[Block, ...]
    unclosed: int | None
    hidden: tuple[int, ...]
    unclosed_comment: int | None = None


@dataclass(frozen=True)
class OpenFence:
    """A fence a renderer opens, and where: `depth` blockquote markers in, then `indent` columns
    (from the line's start when depth is 0, else from after the last marker)."""

    mark: str
    depth: int
    indent: int
    line: int

    def step(self, line: str, base: int) -> str:
        """Where the line stands: inside the fence; its closing line; or past it, because the
        quote or list item holding the fence ended first (a line with fewer quote markers, or
        indented less than the fence). A script that does not track list items cannot tell a
        fence's container apart, so in doubt the fence ends: a line read too many fails closed,
        a line hidden fails open."""
        depth, rest = quote_markers(line, self.depth, base)
        if depth < self.depth:
            inner = quote_markers(line, base=base)[1].lstrip(INDENT_CHARS)
            return FENCE_CLOSED if closes_fence(inner, self.mark) else FENCE_LEFT
        text = rest if self.depth else line
        if not text.strip():
            return FENCE_INSIDE
        indent = indent_columns(text)
        closer = closes_fence(text.lstrip(INDENT_CHARS), self.mark)
        if indent < self.indent:
            return FENCE_CLOSED if closer else FENCE_LEFT
        if closer and indent - self.indent <= MAX_BLOCK_INDENT:
            return FENCE_CLOSED
        return FENCE_INSIDE


@dataclass
class NestedRuns:
    """The `|` lines of one indented-code, blockquote or HTML-comment region, outside the fences
    it holds. A fence counts only where a renderer opens one (at most three columns past the
    region's indentation, or past the line's last quote marker, and never in an HTML block), and
    it ends with its container, so a fenced example stays an example; where that guess is wrong,
    `check_backstop` names what it hides. `base` is the least indentation of an indented region's
    lines: a list item's content starts at or before it."""

    where: str
    base: int = 0
    runs: list[Block] = field(default_factory=list[Block])
    current: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])
    fence: OpenFence | None = None
    html: re.Pattern[str] | None = None

    def feed(self, number: int, line: str) -> None:
        if self.where == NESTED_IN_CODE and line.strip():
            self.base = min(self.base, indent_columns(line))
        if self.fence is not None:
            step = self.fence.step(line, self.base)
            if step == FENCE_INSIDE:
                return
            self.fence = None
            if step == FENCE_CLOSED:
                return
        content = line.lstrip(NESTING)
        in_html = self.html is not None
        if self.html is not None and self.html.search(content):
            self.html = None
        start = visible_start(content)
        if content.startswith(PIPE, start):
            self.current.append((number, content[start:]))
            return
        self.flush()
        if not in_html:
            self.open_block(number, line)

    def open_block(self, number: int, line: str) -> None:
        """The fence or HTML block the line opens, where a renderer opens one."""
        depth, rest = quote_markers(line, base=self.base)
        text = rest if depth else line
        indent = indent_columns(text)
        if indent - (0 if depth else self.base) > MAX_BLOCK_INDENT:
            return
        body = text.lstrip(INDENT_CHARS)
        mark = fence_opener(body)
        if mark is not None:
            self.fence = OpenFence(mark, depth, indent, number)
            return
        end = html_block_end(body)
        self.html = None if end is None or end.search(body) else end

    def comment_at(self, line: str) -> int | None:
        """Where an HTML comment opens on a line of indented content: `<!--` first on the line, at
        most three columns past the region's indentation, outside a fence or an HTML block. A
        renderer opens one there inside a list item, and it runs to its `-->` past the item's
        less indented lines, so the checker opens a comment region there too."""
        if self.where != NESTED_IN_CODE or self.html is not None:
            return None
        if self.fence is not None and self.fence.step(line, self.base) != FENCE_LEFT:
            return None
        body = line.lstrip(INDENT_CHARS)
        indent = indent_columns(line)
        if (
            not body.startswith(COMMENT_OPEN)
            or indent - min(self.base, indent) > MAX_BLOCK_INDENT
        ):
            return None
        return len(line) - len(body)

    def flush(self) -> None:
        if self.current:
            self.runs.append(Block(tuple(self.current), None, self.where))
            self.current = []

    def close(self) -> list[Block]:
        self.flush()
        return self.runs


@dataclass
class FenceProof:
    """The backstop's own reading of fences. It tracks no list item either, so it keeps every
    reading of the list items it cannot rule out, and counts a line as fenced only when each of
    them hides it in a fence that closes.

    A fence opened at most one column in sits at the margin, since a list item's content starts
    two or more columns in: a closer at most three columns in ends it, and nothing else does. One
    opened two or three columns in may also sit in a list item whose content starts at column 2
    or 3: it counts while no line stands left of its opener and it closes between its opener's
    column and three. One opened four or more columns in right after a blank line is a list
    item's fence or indented code: it counts while no line stands left of it and it closes at its
    own column (four or five for one at four). Where the readings part, nothing more is fenced:
    when every reading that parted is a list item's fence, up to the next non-blank line left of
    the least column such an item's content can start at, which ends them all; else to the end of
    the file. A line that may start an HTML block makes a fence-like line before its end part the
    readings for good. A fence after a list marker, or one four or more columns in right after
    paragraph text, is only ever a list item's. A fence in a blockquote counts only where no list
    item can hold it (`QUOTE_TIGHT`): it ends when a line drops one of its quote markers, and
    closes at most three columns past them."""

    fenced: set[int] = field(default_factory=set[int])
    pending: list[int] = field(default_factory=list[int])
    mark: str = ""
    opener: int = 0
    nested: bool = False
    # The open fence's quote markers; 0 for a fence outside a quote.
    quoted: int = 0
    after_blank: bool = True
    html: re.Pattern[str] | None = None
    # While the readings part inside list items: the least column the content of a list item
    # whose fence may be open can start at. 0 when they agree.
    parted_below: int = 0
    parted: bool = False

    def feed(self, number: int, line: str) -> None:
        if self.parted:
            return
        blank = not line.strip()
        indent = indent_columns(line)
        body = line.lstrip(INDENT_CHARS)
        if self.mark and self.inside(number, line, blank, indent):
            return
        if self.parted_below and (blank or indent >= self.parted_below):
            self.watch(blank, indent, body)
            return
        self.parted_below = 0
        self.outside(line, blank, indent)

    def inside(self, number: int, line: str, blank: bool, indent: int) -> bool:
        """Read a line against the open fence; False when every reading ended the fence before
        the line, which is then read outside it."""
        if self.quoted:
            return self.inside_quote(number, line)
        if blank:
            return True
        body = line.lstrip(INDENT_CHARS)
        closer = closes_fence(body, self.mark)
        if self.nested:
            return self.inside_nested(number, indent, body, closer)
        at_margin = self.opener < LIST_CONTENT_MIN
        if not at_margin and (
            indent < self.opener
            or (closer and MAX_BLOCK_INDENT < indent <= self.opener + MAX_BLOCK_INDENT)
        ):
            # A list item holding the fence may have ended, or this is its closer and not the
            # margin's: the readings part, and one of them is the margin's.
            self.parted = True
        elif closer and indent <= MAX_BLOCK_INDENT:
            self.close()
        else:
            self.pending.append(number)
        return True

    def inside_nested(self, number: int, indent: int, body: str, closer: bool) -> bool:
        if indent < LIST_CONTENT_MIN:
            self.drop()
            self.after_blank = True
            return False
        least = content_least(self.opener, marked=False)
        if closer and self.opener <= indent <= least + MAX_BLOCK_INDENT:
            self.close()
        elif indent < self.opener or (
            closer and indent <= self.opener + MAX_BLOCK_INDENT
        ):
            # A list item holding the fence may have ended, or this is the closer of only some
            # of them: the readings part, inside list items.
            self.drop()
            self.parted_below = least
            self.watch(False, indent, body)
        else:
            self.pending.append(number)
        return True

    def inside_quote(self, number: int, line: str) -> bool:
        depth, rest = quote_markers(line, self.quoted)
        if depth < self.quoted:
            # The quote ended, and the fence with it, unclosed: a fence's lines are never lazy.
            self.drop()
            self.after_blank = True
            return False
        if (
            closes_fence(rest.lstrip(INDENT_CHARS), self.mark)
            and indent_columns(rest) <= MAX_BLOCK_INDENT
        ):
            self.close()
        else:
            self.pending.append(number)
        return True

    def watch(self, blank: bool, indent: int, body: str) -> None:
        """A line while the readings part inside list items. A possible HTML block, or a
        fence-like line one of them may read at the margin, parts them for good; a fence-like
        line further in, or after a list marker, may open one more list item's fence."""
        self.after_blank = blank
        rest = after_list_markers(body)
        if HTML_MAYBE_START.match(rest):
            self.parted = True
        elif fence_opener(rest) is None:
            return
        elif rest == body and indent <= MAX_BLOCK_INDENT:
            self.parted = True
        else:
            least = content_least(indent, marked=rest != body)
            self.parted_below = min(self.parted_below, least)

    def outside(self, line: str, blank: bool, indent: int) -> None:
        was_blank, self.after_blank = self.after_blank, blank
        if blank:
            if self.html is BLANK_LINE:
                self.html = None
            return
        body = line.lstrip(INDENT_CHARS)
        quoted = indent <= MAX_BLOCK_INDENT and body.startswith(QUOTE_MARKER)
        rest = after_list_markers(body)
        mark = fence_opener(rest)
        if self.html is not None:
            if mark is not None and not quoted:
                self.parted = True
            elif self.html.search(body):
                self.html = None
            return
        if quoted:
            self.open_in_quote(line)
            return
        if HTML_MAYBE_START.match(rest):
            self.html = html_maybe_end(rest)
            return
        if mark is None:
            return
        if rest != body or (indent > MAX_BLOCK_INDENT and not was_blank):
            # A fence after a list marker, or one four or more columns in after paragraph text
            # (which may be that paragraph's text): no reading of it is the margin's.
            self.parted_below = content_least(indent, marked=rest != body)
            return
        self.mark, self.opener = mark, indent
        self.nested = indent > MAX_BLOCK_INDENT
        self.pending = []

    def open_in_quote(self, line: str) -> None:
        """The fence a quoted line opens where no list item can hold it: its quote markers at
        most one column past the margin and past each other, the fence at most one column past
        them; any other quoted fence is never proved."""
        opened = QUOTE_TIGHT.match(line)
        if opened is None:
            return
        rest = line[opened.end() :]
        mark = fence_opener(rest)
        if mark is None or rest.startswith("\t") or indent_columns(rest) > 1:
            return
        self.mark, self.quoted = mark, opened.group().count(QUOTE_MARKER)
        self.pending = []

    def close(self) -> None:
        self.fenced.update(self.pending)
        self.drop()
        self.after_blank = True

    def drop(self) -> None:
        self.mark = ""
        self.quoted = 0
        self.pending = []


@dataclass(frozen=True)
class Citation:
    form: str
    text: str
    path: str = ""
    last_line: int = 0


@dataclass(frozen=True)
class Problem:
    file: str
    line: int
    row: str
    rule: str
    message: str

    def render(self) -> str:
        return f"{self.file}:{self.line}: {self.row}: {self.rule}: {self.message}"


@dataclass
class Row:
    """One catalogue row whose cells line up with the header."""

    line: int
    cells: dict[str, str]
    source_citations: list[Citation] = field(default_factory=list[Citation])
    kit_citations: list[Citation] = field(default_factory=list[Citation])
    # The citations of the kit evidence's `covers:` clauses, also held in kit_citations.
    coverage: list[Citation] = field(default_factory=list[Citation])
    kit_errors: bool = False

    @property
    def id(self) -> str:
        return self.cells[COL_ID]

    def cell(self, column: str) -> str:
        return self.cells[column]


@dataclass
class Report:
    """What one run found; printed once, at the end."""

    cannot_measure: list[str] = field(default_factory=list[str])
    counts: list[str] = field(default_factory=list[str])
    not_checked: list[str] = field(default_factory=list[str])
    problems: list[Problem] = field(default_factory=list[Problem])
    problems_counted: bool = True
    # (file, line, where, expected header) of each nested table whose header is or could be one
    # the checker reads, so an exit-2 line can say where the table it found no copy of sits.
    nested_headers: list[tuple[str, int, str, tuple[str, ...]]] = field(
        default_factory=list[tuple[str, int, str, tuple[str, ...]]]
    )
    # (file, line, where) of each nested `Field | Value` table that holds a pin: the catalogue's
    # header check counts it with the margin's, since a reader sees it.
    nested_pins: list[tuple[str, int, str]] = field(
        default_factory=list[tuple[str, int, str]]
    )


@dataclass(frozen=True)
class Options:
    stage: str
    catalogue: str
    plan: str | None
    source_root: str | None
    target_root: str | None
    onboard: bool
    target_index: str | None


def describe(exc: BaseException) -> str:
    if isinstance(exc, OSError) and exc.strerror:
        return exc.strerror
    return str(exc) or type(exc).__name__


# ---------------------------------------------------------------------------------------------
# Reading Markdown, strictly.


def read_lines(name: str) -> tuple[list[str] | None, str]:
    """The file's lines, split at CommonMark line endings, or None and why it could not be read."""
    try:
        data = Path(name).read_bytes()
    except OSError as exc:
        return None, describe(exc)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, "not UTF-8"
    lines = LINE_ENDING.split(text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines, ""


def split_cells(line: str) -> tuple[str, ...]:
    """The cells of a table line; `\\|` is a literal pipe inside a cell, as GitHub renders it."""
    body = line.strip()
    body = body.removeprefix("|")
    if body.endswith(PIPE) and not body.endswith(ESCAPED_PIPE):
        body = body[: -len(PIPE)]
    return tuple(
        cell.strip().replace(ESCAPED_PIPE, PIPE) for cell in CELL_BREAK.split(body)
    )


def is_delimiter(cells: tuple[str, ...]) -> bool:
    return bool(cells) and all(SEPARATOR_CELL.fullmatch(cell) for cell in cells)


def fence_opener(line: str) -> str | None:
    """The fence a line opens, or None; a backtick fence's info string holds no backtick."""
    match = FENCE_OPEN.fullmatch(line)
    if not match:
        return None
    fence = match.group("fence")
    if fence[0] == "`" and "`" in match.group("info"):
        return None
    return fence


def closes_fence(line: str, fence: str) -> bool:
    """A closing fence repeats the opener's character at least as often, and holds nothing else."""
    match = FENCE_CLOSE.fullmatch(line)
    if not match:
        return False
    closer = match.group("fence")
    return closer[0] == fence[0] and len(closer) >= len(fence)


def is_invisible(char: str) -> bool:
    return (
        char.isspace()
        or char in INVISIBLE_FILLERS
        or unicodedata.category(char) in INVISIBLE_CATEGORIES
    )


def visible_start(line: str) -> int:
    """The index of the line's first character a reader sees; the line's length for none."""
    for index, char in enumerate(line):
        if not is_invisible(char):
            return index
    return len(line)


def indent_columns(line: str) -> int:
    """The columns of the line's leading spaces and tabs (a tab runs to the next tab stop)."""
    column = 0
    for char in line:
        if char == " ":
            column += 1
        elif char == "\t":
            column += TAB_STOP - column % TAB_STOP
        else:
            break
    return column


def opens_code_after(line: str, after_text: bool) -> bool:
    """Whether a line indented four columns right after `line` opens an indented code block:
    after a blank line, a heading (ATX, or a setext underline right after a line of text) or a
    thematic break, never after paragraph text."""
    return (
        not line.strip()
        or bool(ATX_HEADING.match(line))
        or bool(THEMATIC_BREAK.match(line))
        or (after_text and bool(SETEXT_UNDERLINE.fullmatch(line)))
    )


def quote_markers(
    text: str, limit: int | None = None, base: int = 0
) -> tuple[int, str]:
    """How many blockquote markers open `text` (at most `limit`), and the text after them. Each
    marker is a `>` at most three columns past what precedes it (the first one past `base`, the
    region's indentation), with one optional space or tab after it."""
    depth, rest, allowed = 0, text, base + MAX_BLOCK_INDENT
    while limit is None or depth < limit:
        body = rest.lstrip(INDENT_CHARS)
        if indent_columns(rest) > allowed or not body.startswith(QUOTE_MARKER):
            break
        depth += 1
        rest = body[len(QUOTE_MARKER) :]
        if rest.startswith((" ", "\t")):
            rest = rest[1:]
        allowed = MAX_BLOCK_INDENT
    return depth, rest


def html_block_end(text: str) -> re.Pattern[str] | None:
    """The end condition of the HTML block the line starts (CommonMark 4.6), or None for none: a
    blank line for conditions 6 and 7."""
    if not HTML_BLOCK_START.match(text):
        return None
    for start, end in HTML_BLOCK_ENDS:
        if start.match(text):
            return end
    return BLANK_LINE


def html_maybe_end(text: str) -> re.Pattern[str] | None:
    """Where an HTML block the line may start ends: CommonMark 4.6's end condition for its first
    five kinds, searched on the line too from two characters before the start's end (from a
    comment opener's `--`), else a blank line; None when it ends on the line itself."""
    for start, end in HTML_BLOCK_ENDS:
        opened = start.match(text)
        if opened is not None:
            return None if end.search(text, opened.end() - COMMENT_END_FROM) else end
    return BLANK_LINE


def content_least(indent: int, *, marked: bool) -> int:
    """The least column the content of a list item can start at when the item holds a fence
    opened `indent` columns in: three columns left of it, and two at the least (after a list
    marker on the fence's own line, two)."""
    if marked:
        return LIST_CONTENT_MIN
    return max(LIST_CONTENT_MIN, indent - MAX_BLOCK_INDENT)


def after_list_markers(text: str) -> str:
    """The text after the list markers that open it (`- `, `1. `, `- 2) `) and their spaces."""
    rest = text
    marker = LIST_MARKER.match(rest)
    while marker is not None:
        rest = rest[marker.end() :]
        marker = LIST_MARKER.match(rest)
    return rest


def closes_comment(line: str, opened: int) -> bool:
    """Whether the comment opened at `opened` closes on its own line: `-->` searched from the
    opener's `--`, so `<!-->` and `<!--->` close."""
    return COMMENT_END in line[opened + COMMENT_END_FROM :]


def region_goes_on(region: NestedRuns, line: str, indent: int) -> bool:
    """Indented code runs while lines stay indented or blank; a blockquote while they open
    with `>`."""
    if region.where == NESTED_IN_CODE:
        return not line.strip() or indent >= CODE_INDENT
    return bool(QUOTE_START.match(line))


def table_blocks(lines: Sequence[str]) -> Blocks:
    """Runs of `|` lines outside fenced and indented code, blockquotes and HTML comments, the
    runs nested in indented code, a blockquote or an HTML comment, a fence or a comment never
    closed, and the `|` lines that start behind any character but a space or a tab: those are
    read as a reader sees them, and named.

    An indented code block opens on a line indented four columns after a blank line, a heading,
    a thematic break, a closed fence or an HTML comment, or four columns past a table's own
    indentation (which ends the table), and runs while lines stay indented or blank. Inside a
    list item the same lines are the item's content, where a renderer shows a table, so the
    caller judges the nested runs instead of skipping them. An HTML comment runs from `<!--` to
    the line holding `-->` and renders as nothing; its runs are judged the same way. A fence
    ends with the container that holds it (`OpenFence.step`), and a fence-like line inside an
    HTML block opens none. Lines this reading hides are not judged here; `check_backstop` judges
    them."""
    blocks: list[Block] = []
    nested: list[Block] = []
    hidden: list[int] = []
    current: list[tuple[int, str]] = []
    table_indent = 0
    fence: OpenFence | None = None
    html: re.Pattern[str] | None = None
    comment_line = 0
    may_open_code = True
    paragraph = False
    region: NestedRuns | None = None
    for number, line in enumerate(lines, start=1):
        after_text, paragraph = paragraph, False
        blank = not line.strip()
        if fence is not None:
            step = fence.step(line, 0)
            if step == FENCE_INSIDE:
                continue
            fence = None
            if step == FENCE_CLOSED:
                may_open_code = True
                continue
        if region is not None and region.where == NESTED_IN_COMMENT:
            region.feed(number, line)
            if COMMENT_END in line:
                nested += region.close()
                region = None
                may_open_code = True
            continue
        indent = indent_columns(line)
        if region is not None and not region_goes_on(region, line, indent):
            nested += region.close()
            region = None
        if (
            region is None
            and not blank
            and indent >= CODE_INDENT + (table_indent if current else 0)
            and (may_open_code or current)
        ):
            if current:
                blocks.append(Block(tuple(current), None))
                current = []
            region = NestedRuns(NESTED_IN_CODE, base=indent)
        comment: int | None = None
        if region is not None:
            comment = region.comment_at(line)
            if comment is None:
                region.feed(number, line)
                continue
            nested += region.close()
            region = None
        start = visible_start(line)
        if comment is None and line.startswith(PIPE, start):
            if any(char not in INDENT_CHARS for char in line[:start]):
                hidden.append(number)
            if not current:
                table_indent = indent
            current.append((number, line[start:]))
            may_open_code = True
            continue
        if current:
            blocks.append(Block(tuple(current), (number, line)))
            current = []
        in_html = html is not None
        if html is not None and html.search(line):
            html = None
        may_open_code = opens_code_after(line, after_text)
        paragraph = not (
            blank or BLOCK_START.match(line) or HTML_BLOCK_START.match(line)
        )
        if comment is None:
            opened = COMMENT_START.match(line)
            comment = opened.end() - len(COMMENT_OPEN) if opened else None
        if comment is not None:
            region, comment_line = NestedRuns(NESTED_IN_COMMENT), number
            region.feed(number, line[comment + len(COMMENT_OPEN) :])
            if closes_comment(line, comment):
                nested += region.close()
                region = None
                may_open_code = True
            continue
        if QUOTE_START.match(line):
            region = NestedRuns(NESTED_IN_QUOTE)
            region.feed(number, line)
            continue
        if in_html:
            continue
        opener = fence_opener(line)
        if opener is not None:
            fence = OpenFence(opener, 0, indent, number)
            continue
        end = html_block_end(line)
        if end is not None and not end.search(line):
            html = end
    if current:
        blocks.append(Block(tuple(current), None))
    open_comment = region is not None and region.where == NESTED_IN_COMMENT
    if region is not None:
        nested += region.close()
    return Blocks(
        tuple(blocks),
        tuple(nested),
        fence.line if fence is not None else None,
        tuple(hidden),
        comment_line if open_comment else None,
    )


def first_cell(cells: tuple[str, ...]) -> str:
    return cells[0] if cells and cells[0] else "-"


def parse_markdown(
    name: str,
    lines: Sequence[str],
    expected: Sequence[tuple[str, ...]],
    report: Report,
) -> list[Table]:
    """Every table of the file; what breaks the strict reading is reported, never dropped.

    A run of `|` lines is a table only when its second line is a delimiter row. The lines of a
    run that is not are each a problem, except a run headed by a header the checker reads, which
    the caller reports as a header with no delimiter row.
    """
    found = table_blocks(lines)
    if found.unclosed is not None:
        report.cannot_measure.append(
            f"{name}: the code fence opened at line {found.unclosed} is never closed, so no line after it is read"
        )
    if found.unclosed_comment is not None:
        report.cannot_measure.append(
            f"{name}: the HTML comment opened at line {found.unclosed_comment} is never closed "
            "(no '-->'), so no line after it is read"
        )
    for number in found.hidden:
        report.problems.append(
            Problem(
                name,
                number,
                first_cell(
                    split_cells(lines[number - 1][visible_start(lines[number - 1]) :])
                ),
                RULE_TABLE,
                "the line's '|' stands behind characters a reader does not see (a zero-width "
                "space, a joiner, a mark) or a space that is no indentation to a renderer (a "
                "no-break or ideographic space, a line separator); the checker reads it as a "
                "table line, as an agent would; delete those characters",
            )
        )
    tables: list[Table] = []
    for block in found.runs:
        first, first_text = block.lines[0]
        header = split_cells(first_text)
        rest = block.lines[1:]
        delimiter = split_cells(rest[0][1]) if rest else ()
        if not (rest and is_delimiter(delimiter)):
            rows = tuple(TableRow(n, split_cells(text)) for n, text in block.lines)
            tables.append(Table(first, header, False, rows))
            if header not in expected:
                for row in rows:
                    report.problems.append(
                        Problem(
                            name,
                            row.line,
                            first_cell(row.cells),
                            RULE_TABLE,
                            "the line starts with '|' but is in no table (no header and delimiter row "
                            "head its run of lines): a blank line, a comment or a wrapped cell cut it "
                            "off from the table above; join it to its table or remove it",
                        )
                    )
            continue
        if len(delimiter) != len(header):
            report.problems.append(
                Problem(
                    name,
                    rest[0][0],
                    "-",
                    RULE_TABLE,
                    f"the delimiter row has {len(delimiter)} cells and the header {len(header)}; "
                    "a renderer shows the block as text, not as a table",
                )
            )
        rows = tuple(TableRow(n, split_cells(text)) for n, text in rest[1:])
        tables.append(Table(first, header, True, rows))
        if block.after is not None:
            number, text = block.after
            if (
                text.strip()
                and not BLOCK_START.match(text)
                and not HTML_BLOCK_START.match(text)
            ):
                report.problems.append(
                    Problem(
                        name,
                        number,
                        "-",
                        RULE_TABLE,
                        "the line ends the table above but holds text, which a renderer reads as one "
                        "more row; start every row with '|' and leave a blank line after a table",
                    )
                )
    for block in found.nested:
        check_nested(name, block, expected, report)
    named = {problem.line for problem in report.problems if problem.file == name}
    check_backstop(name, lines, found, report, named)
    return tables


def check_nested(
    name: str, block: Block, expected: Sequence[tuple[str, ...]], report: Report
) -> None:
    """A run of `|` lines in indented code, a blockquote or an HTML comment is never read as one
    of the checker's tables; it fails closed instead. Its header, when a delimiter row follows,
    is a problem if it is or could be an expected header (a table of its own stays silent);
    without one, each line with as many cells as an expected header could be a row of that
    table, and is a problem. A `Field | Value` table holding a pin is recorded for the header
    check, never matched by width, so a two-cell example stays silent."""
    why, fix = NESTED_WHY[block.where]
    first, first_text = block.lines[0]
    header = split_cells(first_text)
    rest = block.lines[1:]
    if rest and is_delimiter(split_cells(rest[0][1])):
        if header == FIELD_COLUMNS and any(
            split_cells(text)[0] in PIN_FIELDS for _, text in rest[1:]
        ):
            report.nested_pins.append((name, first, block.where))
        exact = [e for e in expected if header == e]
        close = [e for e in expected if could_be(header, e)]
        for wanted in (exact or close)[:1]:
            how = (
                "is"
                if exact
                else f"shares {shared_columns(header, wanted)} of the {len(wanted)} columns of"
            )
            report.problems.append(
                Problem(
                    name,
                    first,
                    "-",
                    RULE_TABLE,
                    f"a table {block.where} whose header {how} the header that starts "
                    f"| {wanted[0]} | {wanted[1]} |: {why}, and the checker reads only tables at "
                    f"the margin, so its rows ({len(rest) - 1}) would go unchecked; {fix}",
                )
            )
            report.nested_headers.append((name, first, block.where, wanted))
        return
    for number, text in block.lines:
        cells = split_cells(text)
        widths = [e for e in expected if len(e) == len(cells)]
        if is_delimiter(cells) or not widths:
            continue
        report.problems.append(
            Problem(
                name,
                number,
                first_cell(cells),
                RULE_TABLE,
                f"a line {block.where} with {len(cells)} cells, as many as the header that "
                f"starts | {widths[0][0]} | {widths[0][1]} |: it could be a row of that table, "
                f"which the checker would not read; {fix}",
            )
        )


def row_text(line: str) -> str:
    """A line as a table row reads once its nesting is stripped: indentation, quote markers,
    list markers and the characters a reader does not see in front of it."""
    rest = line
    while True:
        stripped = after_list_markers(rest.lstrip(NESTING))
        stripped = stripped[visible_start(stripped) :]
        if stripped == rest:
            return rest
        rest = stripped


def table_shaped(lines: Sequence[str]) -> list[int]:
    """The lines a renderer or an agent may read as a table row, by number: one that starts with
    `|` once its nesting is stripped and holds two or more unescaped `|`; and each line of a
    table as GFM builds one, with or without its outer pipes: a delimiter row holding an
    unescaped `|`, the line right above it, and each line after it that holds one, up to the
    first that holds none or starts another block, as a renderer ends a table. A table a renderer
    shows with two or more columns has a delimiter row holding `|`; the shapes where it still
    misses one (a tag-only or non-fence backtick line under a table, a one-column table) are the
    known limits named in the module docstring: they pass with exit 0."""
    texts = [row_text(line) for line in lines]
    found: set[int] = set()
    for index, text in enumerate(texts):
        pipes = len(CELL_BREAK.findall(text))
        if text.startswith(PIPE) and pipes >= TABLE_SHAPED_PIPES:
            found.add(index + 1)
        if not pipes or not is_delimiter(split_cells(text)):
            continue
        if index and CELL_BREAK.search(texts[index - 1]):
            found.add(index)
        found.add(index + 1)
        for later in range(index + 1, len(texts)):
            denested = lines[later].lstrip(NESTING)
            if (
                not CELL_BREAK.search(texts[later])
                or BLOCK_START.match(denested)
                or HTML_BLOCK_START.match(denested)
            ):
                break
            found.add(later + 1)
    return sorted(found)


def check_backstop(
    name: str,
    lines: Sequence[str],
    found: Blocks,
    report: Report,
    named: set[int],
) -> None:
    """Whatever the reading above gets wrong about fences, list items or HTML blocks, every line
    a renderer or an agent may read as a table row (`table_shaped`) is a line of a run it judged
    (a table, a nested one, lines in no table), a line it already named, or a line `FenceProof`
    proves fenced; any other is a `table` problem naming it (exit 1)."""
    proof = FenceProof()
    for number, line in enumerate(lines, start=1):
        proof.feed(number, line)
    judged = {n for block in (*found.runs, *found.nested) for n, _ in block.lines}
    for number in table_shaped(lines):
        if number in judged or number in named or number in proof.fenced:
            continue
        line = lines[number - 1]
        pipes = len(CELL_BREAK.findall(line))
        report.problems.append(
            Problem(
                name,
                number,
                first_cell(split_cells(row_text(line))),
                RULE_TABLE,
                f"the line holds {pipes} '|' but sits in no table the checker read and in no "
                "fenced block that every reading of the file closes, so a renderer or an agent "
                "may read it as a table row nobody checks; put a table at the margin with its "
                "header and delimiter row, keep an example in a fenced block outside a quote "
                "with no line left of its opening fence, or escape the pipes as '\\|'",
            )
        )


def plain(cell: str) -> str:
    """The cell as a reader sees it: inline HTML tags dropped and entities decoded, invisible
    characters dropped, punctuation and symbols (emphasis, code marks, colons) as spaces."""
    out: list[str] = []
    for char in html.unescape(INLINE_TAG.sub(" ", cell)):
        if char.isspace():
            out.append(" ")
        elif is_invisible(char):
            continue
        elif unicodedata.category(char)[0] in MARKUP_CATEGORY_CLASSES:
            out.append(" ")
        else:
            out.append(char)
    return "".join(out)


def normalised(cells: Sequence[str]) -> tuple[str, ...]:
    """Each header cell as a reader compares it: invisible characters and markup dropped,
    spacing and case folded, so `**Id**`, `Kit status:` and `Reopen-trigger` read as their
    columns."""
    return tuple(" ".join(plain(cell).split()).casefold() for cell in cells)


def word_stems(cell: str) -> frozenset[str]:
    """A normalised cell's words, each without one trailing `s`, so a column in the plural
    (`Skills`, `Kit skills`) reads as its singular."""
    return frozenset(word.removesuffix("s") or word for word in cell.split())


def shared_columns(header: Sequence[str], expected: Sequence[str]) -> int:
    """How many of the expected columns the header holds, compared as a reader compares them: a
    column counts when its words are the expected column's, or hold them, or are part of them
    (`Status` for `Kit status`, `Kit skill` for `Skill`), in the singular or the plural
    (`Skills`), since a renamed column often only gains or drops a qualifier or an `s`."""
    given = [word_stems(cell) for cell in normalised(header)]
    held = 0
    for column in normalised(expected):
        words = word_stems(column)
        if words and any(g and (g <= words or words <= g) for g in given):
            held += 1
    return held


def could_be(header: Sequence[str], expected: Sequence[str]) -> bool:
    """A table that shares more than half of an expected table's columns could be that table.
    For the odd widths (13, 7, 5) that is at least half; a 4-column header needs 3, among them
    its key column (Skill, Kit skill), because Pack, Folder and Read head many inventory tables
    of other things (hooks, commands)."""
    if len(expected) <= KEYED_WIDTH and not shared_columns(header, expected[:1]):
        return False
    return 2 * shared_columns(header, expected) > len(expected)


def table_hint(header: Sequence[str], expected: Sequence[str], close: bool) -> str:
    """What a table that is not the expected one shows, for the exit-2 line."""
    given, wanted = normalised(header), normalised(expected)
    if given != wanted and sorted(given) == sorted(wanted):
        return "holds the same columns in another order"
    if close:
        return "is close to it"
    return f"starts with {expected[0]} but its header differs"


def find_table(
    tables: Sequence[Table],
    expected: tuple[str, ...],
    name: str,
    what: str,
    report: Report,
    known: Sequence[tuple[str, ...]] = (),
    *,
    required: bool = True,
) -> Table | None:
    """The one table with the expected header. No table that could be it is skipped: a second
    one with that header, or one whose header shares more than half of its columns
    (`could_be`), is a `table` problem naming its line (exit 1). With no table of that header at
    all, nothing can be checked: exit 2, unless the table is not `required` (a plan section that
    may say `None:`), when its near misses are still problems and the caller says what went
    unread. `known` holds the headers of the file's other tables that the same run reads, which
    are never compared with this one."""
    exact = [t for t in tables if t.header == expected]
    close = [
        t
        for t in tables
        if t.has_delimiter
        and t.header != expected
        and t.header not in known
        and could_be(t.header, expected)
    ]
    if not exact and not required:
        report_close_tables(close, expected, name, what, report)
        return None
    if not exact:
        hints = [
            f"; the table at line {t.line} {table_hint(t.header, expected, t in close)}"
            for t in tables
            if t in close or (t.header and t.header[0] == expected[0])
        ] + [
            f"; the table at line {line} is {where}, which the checker does not read"
            for file, line, where, wanted in report.nested_headers
            if file == name and wanted == expected
        ]
        report.cannot_measure.append(
            f"{name} holds no table with the {what} header (| {' | '.join(expected)} |){''.join(hints)}"
        )
        return None
    table = exact[0]
    if not table.has_delimiter:
        report.cannot_measure.append(
            f"the {what} header at line {table.line} of {name} has no delimiter row under it"
        )
        return None
    for other in exact[1:]:
        report.problems.append(
            Problem(
                name,
                other.line,
                "-",
                RULE_TABLE,
                f"a second table with the {what} header (the first is at line {table.line}); "
                "its rows are not checked: move them into the first",
            )
        )
    report_close_tables(close, expected, name, what, report)
    return table


def report_close_tables(
    close: Sequence[Table],
    expected: tuple[str, ...],
    name: str,
    what: str,
    report: Report,
) -> None:
    for other in close:
        report.problems.append(
            Problem(
                name,
                other.line,
                "-",
                RULE_TABLE,
                f"the header shares {shared_columns(other.header, expected)} of the "
                f"{len(expected)} columns of the {what} header (compared without case, spacing, "
                "markup or invisible characters; a column whose words hold the expected one's, "
                "or are part of them, counts), so its rows would go unchecked; write the "
                "header exactly, or give the table a header of its own",
            )
        )


# ---------------------------------------------------------------------------------------------
# The header: its pins and the source's kind.


def pin_is_valid(value: str) -> bool:
    if COMMIT_PATTERN.fullmatch(value) or SNAPSHOT_PATTERN.fullmatch(value):
        return True
    fetched = FETCHED_PATTERN.fullmatch(value)
    if not fetched:
        return False
    try:
        datetime.date.fromisoformat(fetched.group(1))
    except ValueError:
        return False
    return True


def check_header(tables: Sequence[Table], report: Report, file: str) -> dict[str, str]:
    """The `Field | Value` table that holds the pins; its fields, each pin checked. A pins table
    in a list item, a quote or a comment counts as a second one, since a reader sees it."""
    holders = [
        t
        for t in tables
        if t.header == FIELD_COLUMNS
        and t.has_delimiter
        and any(row.cells and row.cells[0] in PIN_FIELDS for row in t.rows)
    ]
    nested = [(line, where) for name, line, where in report.nested_pins if name == file]
    if len(holders) + len(nested) > 1:
        lines_named = ", ".join(
            [str(t.line) for t in holders]
            + [
                f"{line} ({where}, which the checker does not read)"
                for line, where in nested
            ]
        )
        report.cannot_measure.append(
            f"two Field | Value tables hold pins (lines {lines_named}); a catalogue has one header table"
        )
    elsewhere = "".join(
        f"; the Field | Value table at line {line} is {where}, which the checker does not read"
        for line, where in ([] if holders else nested[:1])
    )
    fields: dict[str, str] = {}
    seen: dict[str, int] = {}
    for row in holders[0].rows if holders else ():
        if len(row.cells) != len(FIELD_COLUMNS):
            continue
        name, value = row.cells
        if name in PIN_FIELDS and name in seen:
            report.cannot_measure.append(
                f"the header holds {name} twice (lines {seen[name]}, {row.line}), so which pin the rows cite is unknown"
            )
            continue
        seen[name] = row.line
        fields.setdefault(name, value)
    for name in PIN_FIELDS:
        value = fields.get(name, "")
        if not value:
            report.cannot_measure.append(
                f"the header's {name} is missing (a | Field | Value | table row){elsewhere}"
            )
        elif not pin_is_valid(value):
            report.cannot_measure.append(
                f"the header's {name} '{value}' is malformed (a commit of 7 to 40 hex characters, "
                "snapshot:sha256:<12 hex>, or fetched:<YYYY-MM-DD> sha256:<12 hex>)"
            )
    return fields


def source_kind(fields: dict[str, str], report: Report) -> str | None:
    kind = fields.get(SOURCE_FIELD, "").partition(":")[0].strip()
    if kind in SOURCE_KINDS:
        return kind
    report.not_checked.append(
        "which citation forms the source's kind allows (the header's Source is not "
        "'repository: ...', 'harness: ...' or 'text: ...')"
    )
    return None


# ---------------------------------------------------------------------------------------------
# Citations.


def split_citations(cell: str) -> list[str]:
    """The cell's citations, split on `; ` except inside a quote."""
    pieces: list[str] = []
    open_quote: str | None = None
    for piece in cell.split(CITATION_SEPARATOR):
        if open_quote is not None:
            open_quote += CITATION_SEPARATOR + piece
            if piece.endswith(QUOTE_CLOSE):
                pieces.append(open_quote)
                open_quote = None
            continue
        if piece.startswith(QUOTE_OPEN) and not (
            len(piece) > len(QUOTE_OPEN) and piece.endswith(QUOTE_CLOSE)
        ):
            open_quote = piece
            continue
        pieces.append(piece)
    if open_quote is not None:
        pieces.append(open_quote)
    return pieces


def path_error(path: str) -> str | None:
    if path.startswith(("/", "\\")):
        return "is absolute; cite a path relative to the root"
    if "\\" in path:
        return "uses a backslash; write the path with forward slashes"
    if ".." in path.split("/"):
        return "climbs out with '..'"
    if path.casefold() in PREFIX_WORDS:
        forms = ", ".join(f"{form}:" for form in PREFIX_FORMS)
        return f"names no file: '{path}' is a citation prefix, written lower case and singular ({forms})"
    return None


def parse_path_citation(text: str) -> tuple[Citation | None, str | None]:
    match = PATH_CITATION.fullmatch(text)
    if not match:
        return None, None
    path = match.group("path")
    error = path_error(path)
    if error:
        return None, f"'{text}' {error}"
    start = int(match.group("start"))
    end_text = match.group("end")
    end = int(end_text) if end_text else start
    if start < 1 or end < start:
        return None, f"'{text}' is not a line or a forward range of lines"
    return Citation(FORM_PATH, text, path, end), None


def parse_prefixed(text: str) -> tuple[Citation | None, str | None]:
    """A citation of a prefixed form, or (None, None) when the text has no known prefix."""
    prefix, _, value = text.partition(":")
    checks = {
        FORM_COMMIT: COMMIT_PATTERN,
        FORM_ISSUE: NUMBER,
        FORM_PR: NUMBER,
        FORM_PARA: NUMBER,
        FORM_BRANCH: BRANCH,
        FORM_SPEC: SLUG,
    }
    if text.startswith(QUOTE_OPEN):
        return parse_quote(text)
    pattern = checks.get(prefix)
    if pattern is None:
        return None, None
    if not pattern.fullmatch(value):
        return None, f"'{text}' is not a well-formed {prefix}: citation"
    return Citation(prefix, text), None


def parse_quote(text: str) -> tuple[Citation | None, str | None]:
    inner = text[len(QUOTE_OPEN) :]
    if not inner.endswith(QUOTE_CLOSE):
        return None, f"'{text}' has no closing quote mark"
    body = inner[: -len(QUOTE_CLOSE)]
    if QUOTE_CLOSE in body:
        return (
            None,
            f"'{text}' holds a quote mark inside the quote; a quote is one run of words between "
            "two marks, so an unclosed quote has swallowed the citations after it",
        )
    words = body.split()
    if not 1 <= len(words) <= MAX_QUOTE_WORDS:
        return (
            None,
            f"a quote holds {len(words)} words; it holds 1 to {MAX_QUOTE_WORDS}",
        )
    return Citation(FORM_QUOTE, text), None


def parse_citation(text: str, allowed: Sequence[str]) -> tuple[Citation | None, str]:
    if DRIVE_LETTER.match(text):
        return None, f"'{text}' names a drive letter; cite a path relative to the root"
    citation, error = parse_prefixed(text)
    if citation is None and error is None:
        citation, error = parse_path_citation(text)
    if error:
        return None, error
    if citation is None:
        return (
            None,
            f"'{text}' is not a citation of a known form ({', '.join(allowed)})",
        )
    if citation.form not in allowed:
        return (
            None,
            f"'{text}' is a {citation.form} citation, which this cell does not take ({', '.join(allowed)})",
        )
    return citation, ""


def parse_citation_cell(
    cell: str, allowed: Sequence[str]
) -> tuple[list[Citation], list[str]]:
    citations: list[Citation] = []
    errors: list[str] = []
    for piece in split_citations(cell):
        citation, error = parse_citation(piece.strip(), allowed)
        if citation is not None:
            citations.append(citation)
        else:
            errors.append(error)
    return citations, errors


def searched_phrasings(cell: str) -> list[str] | None:
    """The phrasings of a `searched:` record, or None when the cell is not one."""
    if not cell.startswith(SEARCHED):
        return None
    return [
        p.strip() for p in cell[len(SEARCHED) :].split(CITATION_SEPARATOR) if p.strip()
    ]


def run_mark(reason: str) -> str | None:
    """What a Reason says of running the target's mechanism: NOT_RUN, RAN, or None for neither.
    One that holds both is NOT_RUN: a part of it is still only read. A `ran:` that names no run is
    neither."""
    parts = [p.strip(RUN_MARK_TRIM).casefold() for p in seen_text(reason).split(";")]
    if NOT_RUN in parts:
        return NOT_RUN
    runs = [p[len(RAN) :].strip(RUN_MARK_TRIM) for p in parts if p.startswith(RAN)]
    told = any(
        any(map(str.isalnum, run)) and not RAN_NOTHING.match(run) for run in runs
    )
    return RAN if told else None


def split_coverage(body: str) -> tuple[str, str, str | None]:
    """(citation, surface, error) of a coverage clause's body: the citation is its first word, or
    the text between two backticks, so a path that holds a space can be cited."""
    if body.startswith(CODE_MARK):
        citation, mark, surface = body[len(CODE_MARK) :].partition(CODE_MARK)
        if not mark:
            return "", "", "opens a backtick and never closes it"
        return citation.strip(), surface.strip(), None
    words = body.split(None, 1)
    return words[0], (words[1].strip() if len(words) > 1 else ""), None


def parse_coverage(piece: str) -> tuple[Citation | None, str | None]:
    """The citation of a `covers:` clause, or (None, None) when the piece is not one."""
    seen = seen_text(piece)
    if not seen.startswith(COVERS):
        if COVERS_NEAR_MISS.match(seen):
            return (
                None,
                f"'{piece}' is a misspelt coverage clause: write '{COVERS_EXAMPLE}', the "
                f"prefix '{COVERS}' lower case and plural",
            )
        return None, None
    # The prefix is read as a reader sees it; the citation is taken as written, so a character
    # nobody sees inside a path stays there and fails to resolve, as in any other citation.
    body = piece.partition(":")[2].strip()
    if not body:
        return (
            None,
            f"'{piece}' names no kit citation and no surface: write '{COVERS_EXAMPLE}'",
        )
    text, surface, error = split_coverage(body)
    if error:
        return None, f"'{piece}' {error}: write '{COVERS_EXAMPLE}'"
    if text.startswith(f"{FORM_SPEC}:"):
        return (
            None,
            f"'{piece}' cites an open spec, which only plans the job and handles no surface: "
            "cite the line, branch or pull request that handles it, or the row is partial at most",
        )
    citation, error = parse_citation(text, COVERS_FORMS)
    if citation is None:
        return None, f"'{piece}': {error}"
    if not surface:
        return (
            None,
            f"'{piece}' names no surface: after the citation, write what it handles (the same "
            "files, events, inputs or outputs as the source's practice)",
        )
    return citation, None


def parse_kit_cell(cell: str) -> tuple[list[Citation], list[Citation], list[str]]:
    """(every citation, the coverage clauses' citations, errors) of a Kit evidence cell."""
    citations: list[Citation] = []
    coverage: list[Citation] = []
    errors: list[str] = []
    for piece in split_citations(cell):
        piece = piece.strip()
        citation, error = parse_coverage(piece)
        if citation is not None:
            coverage.append(citation)
        elif error is None:
            citation, error = parse_citation(piece, KIT_FORMS)
        if citation is not None:
            citations.append(citation)
        if error:
            errors.append(error)
    return citations, coverage, errors


# ---------------------------------------------------------------------------------------------
# Rows.


def vocabulary_message(column: str, value: str, vocabulary: Sequence[str]) -> str:
    return f"{column} '{value}' is not one of {', '.join(vocabulary)}"


class RowChecker:
    """Checks one catalogue's rows and collects their problems."""

    def __init__(self, file: str, stage: str, kind: str | None, report: Report) -> None:
        self.file = file
        self.stage = stage
        self.source_forms = TEXT_SOURCE_FORMS if kind == KIND_TEXT else SOURCE_FORMS
        self.report = report

    def problem(self, row: Row, rule: str, message: str) -> None:
        self.report.problems.append(
            Problem(self.file, row.line, row.id or "-", rule, message)
        )

    def check(self, table_rows: Sequence[TableRow]) -> list[Row]:
        rows: list[Row] = []
        seen: dict[str, int] = {}
        for table_row in table_rows:
            row_id = table_row.cells[0] if table_row.cells else ""
            if len(table_row.cells) != len(CATALOGUE_COLUMNS):
                message = f"the row has {len(table_row.cells)} cells, the header {len(CATALOGUE_COLUMNS)}; a literal pipe in a cell is written '\\|'"
                self.report.problems.append(
                    Problem(
                        self.file, table_row.line, row_id or "-", RULE_CELLS, message
                    )
                )
                continue
            row = Row(
                table_row.line,
                dict(zip(CATALOGUE_COLUMNS, table_row.cells, strict=True)),
            )
            self.check_id(row, seen)
            self.check_row(row)
            rows.append(row)
        return rows

    def check_id(self, row: Row, seen: dict[str, int]) -> None:
        """Report a malformed id, or one an earlier row holds, naming that row's line."""
        if not row.id:
            return
        if not ID_PATTERN.fullmatch(row.id):
            self.problem(
                row,
                RULE_ID,
                f"'{row.id}' is not an area letter, a dot and two or three digits (A.01)",
            )
        elif row.id in seen:
            self.problem(
                row,
                RULE_DUPLICATE,
                f"{row.id} is also the id of the row at line {seen[row.id]}",
            )
        seen.setdefault(row.id, row.line)

    def check_row(self, row: Row) -> None:
        for column in INVENTORY_CELLS:
            if not row.cell(column):
                self.problem(row, RULE_REQUIRED, f"{column} is empty")
        valid = self.check_vocabularies(row)
        self.check_evidence(row)
        if self.stage == STAGE_VERDICTS:
            self.check_rules(row, valid)

    def check_vocabularies(self, row: Row) -> set[str]:
        """Report each filled cell outside its vocabulary; return the columns that hold a valid value."""
        valid: set[str] = set()
        for column, vocabulary in (
            (COL_KIND, KINDS),
            (COL_CARRIER, CARRIERS),
            (COL_STATUS, KIT_STATUSES),
            (COL_ACTION, ACTIONS),
        ):
            value = row.cell(column)
            if value in vocabulary:
                valid.add(column)
            elif value:
                self.problem(
                    row, RULE_VOCABULARY, vocabulary_message(column, value, vocabulary)
                )
        grade = row.cell(COL_GRADE)
        match = GRADE_PATTERN.fullmatch(grade)
        if match and match.group(1) in GRADE_LETTERS and match.group(2) in GRADE_DIGITS:
            valid.add(COL_GRADE)
        elif grade:
            self.problem(
                row,
                RULE_VOCABULARY,
                f"Grade '{grade}' is not a letter A to F and a digit 1 to 4",
            )
        return valid

    def check_evidence(self, row: Row) -> None:
        source = row.cell(COL_SOURCE)
        if source:
            row.source_citations, errors = parse_citation_cell(
                source, self.source_forms
            )
            for error in errors:
                self.problem(row, RULE_CITATION, f"{COL_SOURCE}: {error}")
        kit = row.cell(COL_KIT)
        if not kit:
            return
        if row.cell(COL_STATUS) == STATUS_NA:
            self.problem(
                row,
                RULE_CITATION,
                f"{COL_KIT} is filled; a row of kit status n/a leaves it empty",
            )
            return
        if searched_phrasings(kit) is not None:
            return
        row.kit_citations, row.coverage, errors = parse_kit_cell(kit)
        row.kit_errors = bool(errors)
        for error in errors:
            self.problem(row, RULE_CITATION, f"{COL_KIT}: {error}")

    def check_rules(self, row: Row, valid: set[str]) -> None:
        for column in (COL_STATUS, COL_ACTION):
            if not row.cell(column):
                self.problem(row, RULE_REQUIRED, f"{column} is empty")
        if not row.cell(COL_REASON):
            self.problem(row, "rule 6", f"{COL_REASON} is empty; every row has one")
        status = row.cell(COL_STATUS) if COL_STATUS in valid else None
        action = row.cell(COL_ACTION) if COL_ACTION in valid else None
        grade = row.cell(COL_GRADE) if COL_GRADE in valid else None
        if status is not None and action is not None:
            self.rule_1_and_2(row, status, action)
        if action is not None and grade is not None:
            self.rule_3_and_4(row, action, grade)
        if status is not None:
            self.rule_5(row, status)
            self.rule_7(row, status)
        if action is not None:
            self.rule_6(row, action)

    def rule_1_and_2(self, row: Row, status: str, action: str) -> None:
        if (status in STATUS_HAVE) != (action == ACTION_KEEP):
            self.problem(
                row,
                "rule 1",
                f"kit status {status} with action {action}: have or better if and only if keep",
            )
        if status == STATUS_NA and action not in NA_ACTIONS:
            self.problem(
                row,
                "rule 2",
                f"kit status n/a allows only reject or defer, not {action}",
            )

    def rule_3_and_4(self, row: Row, action: str, grade: str) -> None:
        letter, digit = grade[0], grade[1]
        letters = ADOPT_LETTERS if action == ACTION_ADOPT else STRONG_LETTERS
        if (
            action in STRONG_EVIDENCE_ACTIONS
            and letter not in letters
            and digit != STRONG_DIGIT
        ):
            self.problem(
                row,
                "rule 3",
                f"{action} needs a source letter A to {letters[-1]} or claim digit 1, and the grade is {grade}; the action is measure",
            )
        if digit == CONTRADICTED_DIGIT and action not in CONTRADICTED_ACTIONS:
            self.problem(
                row,
                "rule 4",
                f"claim digit 4 (contradicted) allows only reject, defer or keep, not {action}",
            )

    def rule_5(self, row: Row, status: str) -> None:
        kit = row.cell(COL_KIT)
        phrasings = searched_phrasings(kit)
        if status in STATUS_NEEDS_CITATION and (not kit or phrasings is not None):
            self.problem(
                row,
                "rule 5",
                f"kit status {status} needs at least one kit citation in {COL_KIT}",
            )
        if (
            row.kit_citations
            and status in STATUS_HAVE
            and not self.rule_5_in_flight(row, status, row.kit_citations)
        ):
            self.rule_5_coverage(row, status)
        if status == STATUS_ABSENT:
            distinct = {" ".join(p.split()).casefold() for p in phrasings or []}
            if phrasings is None or len(distinct) < MIN_PHRASINGS:
                self.problem(
                    row,
                    "rule 5",
                    f"kit status absent needs '{SEARCHED} <phrasing>; <phrasing>' with at least {MIN_PHRASINGS} different phrasings; found {len(distinct)}",
                )

    def rule_5_in_flight(
        self, row: Row, status: str, citations: Sequence[Citation], what: str = ""
    ) -> bool:
        """Work in flight alone never makes better; an open spec alone never makes have; a have
        on a branch or pull request alone keeps its reopen trigger. Applied to every kit
        citation, then (`what` naming them) to the coverage clauses' citations. True when it
        reported a problem."""
        forms = {citation.form for citation in citations}
        if FORM_PATH in forms:
            return False
        rests = f"kit status {status}{what} rests only on"
        if status == STATUS_BETTER:
            self.problem(
                row,
                "rule 5",
                f"{rests} work in flight (spec:, branch:, pr:), which is capped at partial (have "
                "for a branch or pull request that does the whole job); cite the target's lines "
                "at its pin",
            )
        elif not forms & IN_FLIGHT_CODE_FORMS:
            self.problem(
                row,
                "rule 5",
                f"{rests} an open spec, which plans the job and is capped at partial",
            )
        elif not row.cell(COL_TRIGGER):
            self.problem(
                row,
                "rule 5",
                f"{rests} work in flight (branch:, pr:); write '<ref> closed unmerged' as its "
                "Reopen trigger",
            )
        else:
            return False
        return True

    def rule_5_coverage(self, row: Row, status: str) -> None:
        """Coverage, not existence: a have or better row names, in a `covers:` clause, the
        target's line that handles the same surface as the source's practice. Skipped while the
        cell holds a citation problem, so one bad cell is reported once."""
        if row.kit_errors:
            return
        if not row.coverage:
            self.problem(
                row,
                "rule 5",
                f"kit status {status} needs a coverage clause in {COL_KIT}, '{COVERS_EXAMPLE}': "
                "the target's line that handles the same files, events, inputs or outputs as the "
                "source's practice; a similar mechanism that handles another surface makes the "
                "row partial at most",
            )
            return
        self.rule_5_in_flight(row, status, row.coverage, "'s coverage")

    def rule_6(self, row: Row, action: str) -> None:
        if action in PLANNING_ACTIONS and not row.cell(COL_LANDS):
            self.problem(row, "rule 6", f"action {action} needs {COL_LANDS}")
        if action in TRIGGER_ACTIONS and not row.cell(COL_TRIGGER):
            self.problem(row, "rule 6", f"action {action} needs {COL_TRIGGER}")
        reason = row.cell(COL_REASON)
        # Only where rule 1 holds, so a wrong status or action is reported once.
        have = action == ACTION_KEEP and row.cell(COL_STATUS) in STATUS_HAVE
        if have and reason and run_mark(reason) is None:
            self.problem(
                row,
                "rule 6",
                f"the {COL_REASON} does not say whether anybody ran the target's mechanism; end "
                f"it with '; {RAN} <what was run, and what it showed>' or '; {NOT_RUN}', before a "
                "closing 'confirmed by:'",
            )

    def rule_7(self, row: Row, status: str) -> None:
        reason = seen_text(row.cell(COL_REASON))
        match = REASON_LABEL.match(reason)
        if match is None:
            first = FIRST_WORD.match(reason)
            if first and first.group("word").casefold().startswith(CONFLICT_WORD):
                self.problem(
                    row,
                    "rule 7",
                    f"the Reason opens with '{first.group('word')}', a near miss of the reserved "
                    f"prefix '{CONFLICT_PREFIX}', which would read as no conflict; write that "
                    "prefix exactly, or start the Reason with another word",
                )
            return
        word = match.group("word")
        if word.casefold() != CONFLICT_WORD:
            self.problem(
                row,
                "rule 7",
                f"the Reason opens with '{word}:', and only the reserved prefix "
                f"'{CONFLICT_PREFIX}' may open one; reword the start, or write that prefix",
            )
        elif status not in STATUS_NEEDS_CITATION:
            self.problem(
                row,
                "rule 7",
                f"a Reason that starts with '{CONFLICT_PREFIX}' marks a contradiction with a target rule, "
                f"so it needs kit status have, better or partial, not {status}",
            )
        elif row.kit_citations and not any(
            citation.form == FORM_PATH for citation in row.kit_citations
        ):
            self.problem(
                row,
                "rule 7",
                f"a Reason that starts with '{CONFLICT_PREFIX}' needs the target's rule at its pin, a "
                f"path citation in {COL_KIT}; work in flight alone (spec:, branch:, pr:) loads in "
                "nobody's sessions yet, so name the contradiction in Reason without the prefix",
            )


# ---------------------------------------------------------------------------------------------
# Counts.


def count_line(
    label: str, values: Sequence[str], vocabulary: Sequence[str], unit: str
) -> str:
    counts = Counter(values)
    parts = [f"{value}={counts[value]}" for value in vocabulary]
    other = sum(n for value, n in counts.items() if value and value not in vocabulary)
    parts += [f"other={other}", f"empty={counts['']}"]
    return f"{label}: {', '.join(parts)} (of {len(values)} {unit})"


def catalogue_counts(rows: Sequence[Row]) -> list[str]:
    def column(name: str) -> list[str]:
        return [row.cell(name) for row in rows]

    grades = column(COL_GRADE)
    letters = [
        grade[0] if GRADE_PATTERN.fullmatch(grade) else grade for grade in grades
    ]
    digits = [grade[1] if GRADE_PATTERN.fullmatch(grade) else grade for grade in grades]
    have = [row for row in rows if row.cell(COL_STATUS) in STATUS_HAVE]
    covered = [row for row in have if row.coverage]
    marks = Counter(run_mark(row.cell(COL_REASON)) for row in have)
    return [
        count_line("kind", column(COL_KIND), KINDS, "rows"),
        count_line("carrier", column(COL_CARRIER), CARRIERS, "rows"),
        count_line("kit status", column(COL_STATUS), KIT_STATUSES, "rows"),
        count_line("action", column(COL_ACTION), ACTIONS, "rows"),
        count_line("grade source", letters, GRADE_LETTERS, "rows"),
        count_line("grade claim", digits, GRADE_DIGITS, "rows"),
        f"have or better rows: {len(have)}, with a covers clause: {len(covered)}, "
        f"run: {marks[RAN]}, not run: {marks[NOT_RUN]}",
    ]


# ---------------------------------------------------------------------------------------------
# Resolving path citations against the pinned trees.


def line_count(data: bytes) -> int:
    """Lines as `wc -l` counts them, plus a last line that has no newline."""
    count = data.count(b"\n")
    if data and not data.endswith(b"\n"):
        count += 1
    return count


def folder_error(value: str) -> str | None:
    try:
        return None if Path(value).is_dir() else "is not a folder"
    except (OSError, RuntimeError) as exc:
        return f"could not be read ({describe(exc)})"


@dataclass
class Resolver:
    """Resolves the path citations of one side against its root, with cached reads."""

    root: Path
    root_real: Path
    option: str
    lines: dict[Path, int] = field(default_factory=dict[Path, int])
    listings: dict[Path, frozenset[str]] = field(
        default_factory=dict[Path, frozenset[str]]
    )

    def listing(self, folder: Path) -> frozenset[str]:
        if folder not in self.listings:
            self.listings[folder] = frozenset(os.listdir(folder))
        return self.listings[folder]

    def case_difference(self, path: str) -> str | None:
        """A component written in another case than the tree's, which git and Linux tell apart."""
        folder = self.root
        for part in PurePosixPath(path).parts:
            names = self.listing(folder)
            if part not in names:
                same = sorted(n for n in names if n.casefold() == part.casefold())
                if same:
                    return f"{path}: '{part}' is written '{same[0]}' in the tree; cite the tree's case"
                return None
            folder = folder / part
        return None

    def resolve(self, citation: Citation) -> tuple[str | None, str | None]:
        """(problem, cannot-measure reason) for one path citation; at most one is set."""
        unreadable = f"{citation.path} under {self.option} could not be"
        try:
            resolved = (self.root / citation.path).resolve()
        except (OSError, RuntimeError) as exc:
            return None, f"{unreadable} resolved ({describe(exc)})"
        if not resolved.is_relative_to(self.root_real):
            return f"{citation.path} resolves outside {self.option}", None
        try:
            mode = resolved.stat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            return f"{citation.path} is not a file under {self.option}", None
        except OSError as exc:
            return None, f"{unreadable} read ({describe(exc)})"
        if not stat.S_ISREG(mode):
            return f"{citation.path} is not a file under {self.option}", None
        try:
            case = self.case_difference(citation.path)
            if resolved not in self.lines:
                self.lines[resolved] = line_count(resolved.read_bytes())
        except OSError as exc:
            return None, f"{unreadable} read ({describe(exc)})"
        if case:
            return case, None
        lines = self.lines[resolved]
        if citation.last_line > lines:
            return (
                f"'{citation.text}': line {citation.last_line} is past the end of {citation.path} ({lines} lines)",
                None,
            )
        return None, None


def resolve_side(
    file: str, rows: Iterable[Row], side: str, root_name: str | None, report: Report
) -> None:
    option = ROOT_OPTION[side]
    pairs = [
        (row, citation)
        for row in rows
        for citation in (
            row.source_citations if side == SIDE_SOURCE else row.kit_citations
        )
        if citation.form == FORM_PATH
    ]
    if root_name is None:
        report.not_checked.append(f"{len(pairs)} {side} path citations (no {option})")
        return
    if folder_error(root_name) is not None:
        return  # reported as cannot measure when the options were read
    root = Path(root_name)
    try:
        resolver = Resolver(root, root.resolve(strict=True), option)
    except (OSError, RuntimeError) as exc:
        report.cannot_measure.append(
            f"{option} {root_name} could not be resolved ({describe(exc)})"
        )
        return
    for row, citation in pairs:
        problem, blocked = resolver.resolve(citation)
        if blocked is not None:
            report.cannot_measure.append(
                f"{file}:{row.line}: {row.id or '-'}: {blocked}"
            )
        elif problem is not None:
            report.problems.append(
                Problem(file, row.line, row.id or "-", RULE_RESOLUTION, problem)
            )


# ---------------------------------------------------------------------------------------------
# The plan.


@dataclass
class PlanResult:
    covered: set[str] = field(default_factory=set[str])
    tiers: list[str] = field(default_factory=list[str])
    costs: list[str] = field(default_factory=list[str])
    # Each suggestion number with the catalogue ids its From cell names.
    holds: dict[str, set[str]] = field(default_factory=dict[str, set[str]])


@dataclass(frozen=True)
class Plan:
    name: str
    tables: list[Table]
    holds: dict[str, set[str]]


def check_plan(
    plan_name: str,
    catalogue_name: str,
    rows: Sequence[Row],
    onboard: bool,
    report: Report,
) -> Plan | None:
    lines, reason = read_lines(plan_name)
    if lines is None:
        report.cannot_measure.append(f"{plan_name} could not be read ({reason})")
        return None
    # Only a header this run looks for is reported as one with no delimiter row; any other
    # header-only run of lines is reported line by line, like every stray line.
    looked_for = (SUGGESTION_COLUMNS, LESSON_COLUMNS) + (
        (LOCAL_COLUMNS, LACKING_COLUMNS) if onboard else ()
    )
    tables = parse_markdown(plan_name, lines, looked_for, report)
    table = find_table(
        tables, SUGGESTION_COLUMNS, plan_name, "Suggestions", report, looked_for
    )
    if table is None:
        return None
    suggestions = table.rows
    print(
        f"read: {plan_name}, {len(lines)} lines, {len(suggestions)} suggestions",
        file=sys.stderr,
    )
    actions = {row.id: row.cell(COL_ACTION) for row in rows}
    result = PlanResult()
    numbers: set[str] = set()
    for suggestion in suggestions:
        check_suggestion(plan_name, suggestion, actions, numbers, result, report)
    report.counts.append(count_line("tier", result.tiers, TIERS, "suggestions"))
    report.counts.append(count_line("cost", result.costs, COSTS, "suggestions"))
    planning = [row for row in rows if row.cell(COL_ACTION) in PLANNING_ACTIONS]
    in_plan = [row for row in planning if row.id in result.covered]
    report.counts.append(
        f"planning rows: {len(planning)}, in suggestions: {len(in_plan)}"
    )
    for row in planning:
        if row.id not in result.covered:
            message = f"a planning row ({row.cell(COL_ACTION)}) is in no suggestion's {COL_FROM} cell"
            report.problems.append(
                Problem(catalogue_name, row.line, row.id, RULE_PLAN_COVERAGE, message)
            )
    lessons = find_table(
        tables, LESSON_COLUMNS, plan_name, "Lessons", report, looked_for, required=False
    )
    if lessons is None:
        report.not_checked.append(
            f"{plan_name} holds no table with the Lessons header (| {' | '.join(LESSON_COLUMNS)} |), "
            "so no met lesson's coverage was read"
        )
    else:
        check_lessons(plan_name, lessons.rows, report)
    return Plan(plan_name, tables, result.holds)


def check_lessons(plan_name: str, lessons: Sequence[TableRow], report: Report) -> None:
    """A lesson whose Target cell opens with `met` names, in a `covers:` clause, the target's line
    that handles the same surface as the lesson; any other Target (a gap) may carry one."""
    met = 0
    covered = 0
    for number, lesson in enumerate(lessons, start=1):
        label = f"lesson {number}"
        if len(lesson.cells) != len(LESSON_COLUMNS):
            message = f"the row has {len(lesson.cells)} cells, the header {len(LESSON_COLUMNS)}; a literal pipe in a cell is written '\\|'"
            report.problems.append(
                Problem(plan_name, lesson.line, label, RULE_CELLS, message)
            )
            continue
        target = lesson.cells[LESSON_COLUMNS.index(COL_LESSON_TARGET)]
        first = FIRST_WORD.match(seen_text(target))
        if first is None or first.group("word").casefold() != MET_WORD:
            continue
        met += 1
        found: list[Citation] = []
        errors: list[str] = []
        for piece in split_citations(target):
            citation, error = parse_coverage(piece.strip())
            if citation is not None:
                found.append(citation)
            elif error:
                errors.append(error)
        if found and not errors:
            covered += 1
        if not found and not errors:
            errors.append(
                f"a met lesson needs a coverage clause in its {COL_LESSON_TARGET} cell, "
                f"'{COVERS_EXAMPLE}', copied from its catalogue row: the target's line that "
                "handles the same surface as the lesson; a mechanism that shares only a name is "
                "not met"
            )
        for error in errors:
            report.problems.append(
                Problem(plan_name, lesson.line, label, RULE_LESSON_COVERAGE, error)
            )
    report.counts.append(
        f"met lessons: {met}, with a covers clause: {covered} (of {len(lessons)} lessons)"
    )


def check_suggestion(
    plan_name: str,
    suggestion: TableRow,
    actions: dict[str, str],
    numbers: set[str],
    result: PlanResult,
    report: Report,
) -> None:
    label = first_cell(suggestion.cells)

    def problem(rule: str, message: str) -> None:
        report.problems.append(
            Problem(plan_name, suggestion.line, label, rule, message)
        )

    if len(suggestion.cells) != len(SUGGESTION_COLUMNS):
        problem(
            RULE_CELLS,
            f"the row has {len(suggestion.cells)} cells, the header {len(SUGGESTION_COLUMNS)}; a literal pipe in a cell is written '\\|'",
        )
        return
    cells: dict[str, str] = dict(zip(SUGGESTION_COLUMNS, suggestion.cells, strict=True))
    number = cells[COL_NUMBER]
    if not NUMBER.fullmatch(number):
        problem(
            RULE_PLAN_VOCABULARY,
            f"{COL_NUMBER} '{number}' is not a whole number from 1",
        )
    elif number in numbers:
        problem(RULE_PLAN_DUPLICATE, f"suggestion {number} is numbered twice")
    numbers.add(number)
    for column, vocabulary in (
        (COL_TIER, TIERS),
        (COL_COST, COSTS),
        (COL_URGENT, URGENT_VALUES),
    ):
        if cells[column] not in vocabulary:
            problem(
                RULE_PLAN_VOCABULARY,
                vocabulary_message(column, cells[column], vocabulary),
            )
    result.tiers.append(cells[COL_TIER])
    result.costs.append(cells[COL_COST])
    holds = result.holds.setdefault(number, set())
    origin = cells[COL_FROM]
    if not origin:
        problem(
            RULE_PLAN_FROM,
            f"{COL_FROM} is empty; it names catalogue ids separated by ', '",
        )
        return
    for row_id in origin.split(FROM_SEPARATOR):
        row_id = row_id.strip()
        if not ID_PATTERN.fullmatch(row_id):
            problem(
                RULE_PLAN_FROM,
                f"'{row_id}' is not a catalogue id; ids are separated by ', '",
            )
        elif row_id not in actions:
            problem(RULE_PLAN_FROM, f"{row_id} is not a catalogue id")
        elif actions[row_id] in NOT_PLANNABLE:
            problem(
                RULE_PLAN_FROM,
                f"{row_id} has action {actions[row_id]}, which no suggestion takes",
            )
        else:
            result.covered.add(row_id)
            holds.add(row_id)


# ---------------------------------------------------------------------------------------------
# The plan's path citations: each one, wherever it stands, resolves under a root, written whole.


@dataclass(frozen=True)
class PlanCitation:
    """One path citation of the plan's text: parsed, or the reason it names no line. With
    `issue_path` set it is a bare `#<n>` after a path with no extension: an issue or pull request
    reference (`owner/repo#7`) unless a root holds a file at that path, when `error` applies."""

    line: int
    text: str
    citation: Citation | None
    error: str
    issue_path: str | None = None


@dataclass
class PlanRoot:
    """A tree the plan's citations may name. A pinned tree also lists its files, read once when a
    citation first needs them, to name the whole path a shortened citation may mean."""

    resolver: Resolver
    pinned: bool
    files: list[str] | None = None

    def ending_in(self, path: str) -> list[str]:
        """The tree's files whose path ends in `path`, by whole segments."""
        if self.files is None:
            self.files = tree_files(self.resolver.root)
        tail = PurePosixPath(path).parts
        return [
            name
            for name in self.files
            if PurePosixPath(name).parts[-len(tail) :] == tail
        ]


@dataclass(frozen=True)
class PlanAnswer:
    """What one root made of one citation: a problem, a cannot-measure reason, or neither."""

    root: PlanRoot
    problem: str | None
    blocked: str | None


def tree_files(root: Path) -> list[str]:
    """Every file under `root` by its path from the root, the `.git` folder left out. A folder that
    cannot be read is passed over: the list only names candidates for a problem already found."""
    found: list[str] = []
    for folder, folders, files in os.walk(root):
        folders[:] = [name for name in folders if name not in SKIPPED_FOLDERS]
        base = PurePosixPath(Path(folder).relative_to(root).as_posix())
        found.extend((base / name).as_posix() for name in files)
    return found


def names_a_file(root: Path, path: str) -> bool:
    try:
        return (root / path).is_file()
    except (OSError, ValueError):
        return False


def either(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} or {names[-1]}"


def plan_citation(number: int, token: str, path: str, lines: str) -> PlanCitation:
    error = path_error(path)
    if error:
        return PlanCitation(number, token, None, f"'{token}' {error}")
    numbers = [int(part) for part in PLAN_RANGE_DASH.split(lines)]
    first, last = numbers[0], numbers[-1]
    if first < 1 or last < first:
        return PlanCitation(
            number, token, None, f"'{token}' is not a line or a forward range of lines"
        )
    return PlanCitation(number, token, Citation(FORM_PATH, token, path, last), "")


def plan_citations(lines: Sequence[str]) -> list[PlanCitation]:
    """Every path citation in the plan's lines, inside or outside backticks, tables and fences."""
    found: list[PlanCitation] = []
    for number, line in enumerate(lines, start=1):
        text = PLAN_URL.sub(lambda url: " " * len(url.group()), line)
        for match in PLAN_CITATION.finditer(text):
            token = match.group()
            if match.group("bare") is not None:
                token = f":{match.group('bare')}"
                error = (
                    f"'{token}' names a line and no file: write the path whole before "
                    f"every line, '<path>{token}'"
                )
                found.append(PlanCitation(number, token, None, error))
                continue
            path = match.group("path")
            reach = max(0, match.start() - PLAN_PATTERN_REACH)
            if PLAN_EXTENSION_ONLY.fullmatch(path) and PLAN_PATTERN_HEAD.search(
                text, reach, match.start()
            ):
                continue
            anchor = match.group("anchor")
            if anchor is not None:
                error = (
                    f"'{token}' writes its line in a form the checker does not read: "
                    "write it '<path>:<line>'"
                )
                numbered = PLAN_BARE_ANCHOR.match(anchor) is not None
                bare = numbered and PLAN_PATH_EXTENSION.search(path) is None
                # An issue reference names a repository, never an absolute or climbing path.
                refused = path_error(path)
                if bare and refused:
                    error = f"'{token}' {refused}"
                issue_path = path if bare and not refused else None
                found.append(PlanCitation(number, token, None, error, issue_path))
                continue
            if path.startswith("_") and text.startswith("_", match.end()):
                error = (
                    f"'{token}_' stands directly inside underscores, and the first may be the "
                    "file's own: write the citation in backticks"
                )
                found.append(PlanCitation(number, token, None, error))
                continue
            last = int(PLAN_RANGE_DASH.split(match.group("lines"))[-1])
            further = PLAN_FURTHER_LINE.match(text, match.end())
            if further and (
                not further.group("word") or int(further.group("line")) > last
            ):
                error = (
                    f"'{token}{further.group()}' writes a further line in a form the checker does "
                    "not read: a range is '<path>:<first>-<last>', and any other line a citation "
                    "of its own; if the number is no line, put the citation alone in backticks"
                )
                found.append(PlanCitation(number, token, None, error))
                continue
            found.append(plan_citation(number, token, path, match.group("lines")))
    return found


def plan_root(root: Path, option: str, *, pinned: bool) -> PlanRoot | None:
    try:
        return PlanRoot(Resolver(root, root.resolve(strict=True), option), pinned)
    except (OSError, RuntimeError):
        return None


def tree_identity(tree: PlanRoot) -> tuple[int, int] | Path:
    """Which folder a tree is, however its root was typed: a disk that ignores letter case opens
    one folder under several spellings, and the resolved path may keep the one typed. The
    resolved path where the system gives no identity."""
    folder = tree.resolver.root_real
    try:
        status = folder.stat()
    except OSError:
        return folder
    return (status.st_dev, status.st_ino) if status.st_ino else folder


def plan_roots(
    plan_name: str, kind: str | None, options: Options, report: Report
) -> tuple[list[PlanRoot], list[str]]:
    """The roots a plan citation may resolve under, and the pinned ones that were not given: a
    text source has no tree, so only the target's is needed then."""
    roots: list[PlanRoot] = []
    missing: list[str] = []
    given = (
        (ROOT_OPTION[SIDE_SOURCE], options.source_root, kind != KIND_TEXT),
        (ROOT_OPTION[SIDE_TARGET], options.target_root, True),
    )
    for option, value, needed in given:
        # A root that is no folder, or cannot be resolved, is already cannot measure.
        root = (
            None
            if value is None or folder_error(value) is not None
            else plan_root(Path(value), option, pinned=True)
        )
        if root is not None:
            roots.append(root)
        elif needed:
            missing.append(option)
    folder = Path(plan_name).parent
    own = plan_root(folder, PLAN_FOLDER, pinned=False)
    if own is None:
        report.cannot_measure.append(f"{PLAN_FOLDER}, {folder}, could not be resolved")
    else:
        roots.append(own)
    return roots, missing


def unresolved_message(citation: Citation, answers: Sequence[PlanAnswer]) -> str:
    """Why a citation that no root resolved names no line: each root that holds its file says
    why, or, with no root holding it, the whole paths it may mean, which is what a shortened
    citation needs."""
    held = [
        answer
        for answer in answers
        if answer.problem is not None
        and names_a_file(answer.root.resolver.root, citation.path)
    ]
    if held:
        return "; ".join(f"under {a.root.resolver.option}: {a.problem}" for a in held)
    places = either([answer.root.resolver.option for answer in answers])
    message = (
        f"'{citation.text}' names no file under {places}: a citation gives its path whole, "
        "from the root of the tree it cites, each time it is written"
    )
    candidates = [
        f"{name} (under {answer.root.resolver.option})"
        for answer in answers
        if answer.root.pinned
        for name in answer.root.ending_in(citation.path)
    ]
    if not candidates:
        return f"{message}; no file under the roots ends in that path"
    if len(candidates) > MAX_NAMED_FILES:
        return (
            f"{message}; {len(candidates)} files under the roots end in {citation.path}: "
            "write whole the one it means"
        )
    return f"{message}; the whole path may be {' or '.join(candidates)}"


def held_by_every_tree(path: str, trees: Sequence[PlanRoot]) -> bool:
    """Whether every pinned tree holds a file at `path`, in the case the tree writes it: a citation
    of it resolves when either tree has the line, so which tree it means is counted, never
    checked."""
    try:
        return all(
            names_a_file(tree.resolver.root, path)
            and tree.resolver.case_difference(path) is None
            for tree in trees
        )
    except OSError:
        return False


def check_plan_citations(
    plan_name: str, kind: str | None, options: Options, report: Report
) -> None:
    """Every path citation in the plan, in any section, resolves to a file and a line under a
    root: --source-root, --target-root or the plan's own folder (its run files). One that none of
    them holds is a problem, a shortened path above all, and the problem names the whole paths it
    may mean; when a pinned root it may name was not given, it is not checked, never passed."""
    lines, _ = read_lines(plan_name)
    if lines is None:
        return  # check_plan has reported the plan as unreadable
    found = plan_citations(lines)
    roots, missing = plan_roots(plan_name, kind, options, report)
    trees = [root for root in roots if root.pinned]
    resolved = 0
    shared = 0
    unchecked = 0
    issues = 0
    counted = 0
    for item in found:
        if item.issue_path is not None and not any(
            names_a_file(root.resolver.root, item.issue_path) for root in roots
        ):
            issues += 1  # an issue or pull request reference: no root holds such a file
            continue
        counted += 1
        citation = item.citation
        if citation is None:
            report.problems.append(
                Problem(plan_name, item.line, NONE_CELL, RULE_PLAN_CITATION, item.error)
            )
            continue
        answers = [PlanAnswer(root, *root.resolver.resolve(citation)) for root in roots]
        blocked = [answer.blocked for answer in answers if answer.blocked is not None]
        if any(a.problem is None and a.blocked is None for a in answers):
            resolved += 1
            in_a_tree = any(
                a.root.pinned and a.problem is None and a.blocked is None
                for a in answers
            )
            if in_a_tree and held_by_every_tree(citation.path, trees):
                shared += 1
        elif missing:
            unchecked += 1
        elif blocked:
            report.cannot_measure.append(
                f"{plan_name}:{item.line}: {NONE_CELL}: {blocked[0]}"
            )
        else:
            message = unresolved_message(citation, answers)
            report.problems.append(
                Problem(plan_name, item.line, NONE_CELL, RULE_PLAN_CITATION, message)
            )
    places = either([root.resolver.option for root in roots]) if roots else "no root"
    report.counts.append(
        f"plan path citations: {counted}, resolved: {resolved} (under {places})"
    )
    if len({tree_identity(tree) for tree in trees}) > 1:
        report.counts.append(
            f"plan citations of a path both trees hold: {shared}; which tree each means "
            "is not checked"
        )
    if unchecked:
        report.not_checked.append(
            f"{unchecked} plan path citations that resolve under no root given (no "
            f"{' and no '.join(missing)}): one of them may be that tree's"
        )
    if issues and missing:
        report.not_checked.append(
            f"{issues} '<path>#<n>' references with no extension on the path, read as issue or "
            "pull request references: one of them may be a line anchor on a file of the tree "
            f"not given (no {' and no '.join(missing)})"
        )
    report.not_checked.append(
        "in the plan, a path with neither a '/' nor an extension (Makefile:12), a URL, and the "
        "prefixed forms are not read as path citations"
    )


# ---------------------------------------------------------------------------------------------
# The onboarding view: each local item's outcome follows from its rows.


def seen_text(text: str) -> str:
    """The text as a reader sees it: characters nobody sees dropped, every kind of space (a
    no-break space, a thin space) as a space."""
    return "".join(
        " " if char.isspace() else "" if is_invisible(char) else char for char in text
    )


def reason_label(reason: str) -> str | None:
    """The word a Reason opens with before a colon, case-folded; None when it opens otherwise."""
    match = REASON_LABEL.match(seen_text(reason))
    return match.group("word").casefold() if match else None


def is_conflict(reason: str) -> bool:
    return reason_label(reason) == CONFLICT_WORD


def outcome_status(row: Row) -> str:
    """The kit status as the team has it: a row whose kit evidence holds no path citation rests
    only on work in flight (a branch, a pull request, an open spec), which is not yet the team's
    kit, so for the outcome it counts as absent."""
    status = row.cell(COL_STATUS)
    if status in STATUS_NEEDS_CITATION and not any(
        citation.form == FORM_PATH for citation in row.kit_citations
    ):
        return STATUS_ABSENT
    return status


def folder_of(cell: str) -> str:
    """A Folder cell as a path: one pair of backticks, the way prose writes a path, and a
    trailing slash dropped."""
    folder = cell.strip()
    if len(folder) > 1 and folder.startswith(CODE_MARK) and folder.endswith(CODE_MARK):
        folder = folder[1:-1].strip()
    return folder.rstrip("/")


def derive_outcome(rows: Sequence[Row]) -> str:
    """The first outcome that fits: conflict, replace, keep, then merge."""
    if any(is_conflict(row.cell(COL_REASON)) for row in rows):
        return OUTCOME_CONFLICT
    statuses = [outcome_status(row) for row in rows]
    if all(status in STATUS_HAVE for status in statuses):
        return OUTCOME_REPLACE
    if not any(status in STATUS_NEEDS_CITATION for status in statuses):
        return OUTCOME_KEEP
    return OUTCOME_MERGE


def numbers_text(numbers: Iterable[str]) -> str:
    ordered = sorted(numbers, key=lambda n: (len(n), n))
    return ", ".join(ordered) if ordered else NONE_CELL


class OnboardingChecker:
    """Checks plan section 11 against the catalogue's rows and the target index's skills."""

    def __init__(
        self, catalogue: str, rows: Sequence[Row], plan: Plan, report: Report
    ) -> None:
        self.catalogue = catalogue
        self.rows = rows
        self.by_id = {row.id: row for row in rows}
        self.plan = plan
        self.report = report
        self.places: dict[str, list[int]] = {}
        self.outcomes: Counter[str] = Counter()

    def problem(self, item: TableRow, rule: str, message: str) -> None:
        self.report.problems.append(
            Problem(self.plan.name, item.line, first_cell(item.cells), rule, message)
        )

    def check_items(self, table: Table) -> None:
        for item in table.rows:
            self.check_item(item)
        for row in self.rows:
            places = self.places.get(row.id, [])
            if not places:
                self.report.problems.append(
                    Problem(
                        self.catalogue,
                        row.line,
                        row.id,
                        RULE_ONBOARD_COVERAGE,
                        f"{row.id} is in no local item's {COL_FROM} cell; every row is in exactly one",
                    )
                )
            elif len(places) > 1:
                lines_named = ", ".join(str(n) for n in places)
                self.report.problems.append(
                    Problem(
                        self.plan.name,
                        places[1],
                        row.id,
                        RULE_ONBOARD_COVERAGE,
                        f"{row.id} is in the {COL_FROM} cells of the local items at lines {lines_named}; every row is in exactly one",
                    )
                )
        parts = ", ".join(f"{o} {self.outcomes[o]}" for o in OUTCOME_COUNT_ORDER)
        self.report.counts.append(f"local items: {len(table.rows)} ({parts})")

    def item_ids(self, item: TableRow, origin: str) -> list[str]:
        if not origin:
            # No other onboarding rule reads such an item: with no rows, every outcome is vacuous.
            self.problem(
                item,
                RULE_ONBOARD_COVERAGE,
                f"{COL_FROM} is empty; an item no row came from is not a row of this table "
                "(Method and limits lists it as not judged)",
            )
            return []
        ids: list[str] = []
        for raw in origin.split(FROM_SEPARATOR):
            row_id = raw.strip()
            if row_id not in self.by_id:
                self.problem(
                    item,
                    RULE_ONBOARD_FROM,
                    f"'{row_id}' is not a catalogue id; ids are separated by ', '",
                )
                continue
            ids.append(row_id)
            self.places.setdefault(row_id, []).append(item.line)
        return ids

    def check_item(self, item: TableRow) -> None:
        if len(item.cells) != len(LOCAL_COLUMNS):
            self.problem(
                item,
                RULE_CELLS,
                f"the row has {len(item.cells)} cells, the header {len(LOCAL_COLUMNS)}; a literal pipe in a cell is written '\\|'",
            )
            return
        cells = dict(zip(LOCAL_COLUMNS, item.cells, strict=True))
        if not cells[COL_LOCAL_ITEM]:
            self.problem(
                item,
                RULE_REQUIRED,
                f"{COL_LOCAL_ITEM} is empty; it is the item's Path in map.md",
            )
        ids = self.item_ids(item, cells[COL_FROM])
        if not ids:
            return
        rows = [self.by_id[row_id] for row_id in ids]
        derived = derive_outcome(rows)
        self.outcomes[derived] += 1
        given = cells[COL_OUTCOME]
        if given not in OUTCOMES:
            self.problem(
                item,
                RULE_ONBOARD_OUTCOME,
                f"'{given}' is not one of {', '.join(OUTCOMES)}; its rows ({', '.join(ids)}) make it {derived}",
            )
        elif given != derived:
            self.problem(
                item,
                RULE_ONBOARD_OUTCOME,
                f"the outcome is {given}, and its rows ({', '.join(ids)}) make it {derived}",
            )
        # The counterpart is judged against the derived outcome; nothing beside one outside the four.
        if given in OUTCOMES:
            self.check_counterpart(item, cells[COL_COUNTERPART], derived, rows)
        self.check_upstream(item, cells[COL_UPSTREAM], rows)

    def check_counterpart(
        self, item: TableRow, counterpart: str, derived: str, rows: Sequence[Row]
    ) -> None:
        if derived == OUTCOME_KEEP:
            if counterpart != NONE_CELL:
                self.problem(
                    item,
                    RULE_ONBOARD_COUNTERPART,
                    f"a keep item has no kit counterpart; write '{NONE_CELL}', not '{counterpart}'",
                )
            return
        cited = {
            c.text for row in rows for c in row.kit_citations if c.form == FORM_PATH
        }
        citation, _ = parse_path_citation(counterpart)
        if citation is None:
            self.problem(
                item,
                RULE_ONBOARD_COUNTERPART,
                f"a {derived} item names one kit path citation as its counterpart, and '{counterpart}' is not one",
            )
        elif counterpart not in cited:
            self.problem(
                item,
                RULE_ONBOARD_COUNTERPART,
                f"'{counterpart}' is cited by none of the item's rows; the counterpart is one of their kit path citations",
            )

    def check_upstream(
        self, item: TableRow, upstream: str, rows: Sequence[Row]
    ) -> None:
        planning = {row.id for row in rows if row.cell(COL_ACTION) in PLANNING_ACTIONS}
        derived = {n for n, ids in self.plan.holds.items() if ids & planning}
        given: set[str] = (
            set()
            if upstream == NONE_CELL
            else {part.strip() for part in upstream.split(FROM_SEPARATOR)}
        )
        if not upstream or given != derived:
            self.problem(
                item,
                RULE_ONBOARD_UPSTREAM,
                f"Upstream is '{upstream}', and the suggestions holding the item's planning rows are {numbers_text(derived)}",
            )

    def check_lacking(self, index: Table, lacking: Table, index_name: str) -> None:
        indexed: list[str] = []
        for skill in index.rows:
            if len(skill.cells) != len(SKILLS_COLUMNS) or not skill.cells[2]:
                self.report.problems.append(
                    Problem(
                        index_name,
                        skill.line,
                        first_cell(skill.cells),
                        RULE_CELLS,
                        f"a Skills row holds {len(SKILLS_COLUMNS)} cells, its {COL_FOLDER} filled",
                    )
                )
                continue
            indexed.append(folder_of(skill.cells[2]))
        paths = [
            c.path
            for row in self.rows
            for c in row.kit_citations
            if c.form == FORM_PATH
        ]
        cited = {
            f for f in indexed if any(p == f or p.startswith(f + "/") for p in paths)
        }
        uncited = set(indexed) - cited
        listed: set[str] = set()
        for entry in lacking.rows:
            if len(entry.cells) != len(LACKING_COLUMNS):
                self.problem(
                    entry,
                    RULE_CELLS,
                    f"the row has {len(entry.cells)} cells, the header {len(LACKING_COLUMNS)}; a literal pipe in a cell is written '\\|'",
                )
                continue
            folder = folder_of(entry.cells[2])
            if folder in listed:
                self.problem(
                    entry,
                    RULE_LACKING,
                    f"{folder} is listed twice; each lacking skill is one row",
                )
                continue
            listed.add(folder)
            if folder in cited:
                self.problem(
                    entry,
                    RULE_LACKING,
                    f"{folder} is listed as lacking, and a catalogue row's kit evidence cites it",
                )
            elif folder not in uncited:
                self.problem(
                    entry,
                    RULE_LACKING,
                    f"{folder} is not a {COL_FOLDER} of the target index's Skills table",
                )
        for folder in sorted(uncited - listed):
            self.report.problems.append(
                Problem(
                    self.plan.name,
                    lacking.line,
                    "-",
                    RULE_LACKING,
                    f"{folder} is an indexed skill no row cites, and the kit-skills table does not list it",
                )
            )
        self.report.counts.append(
            f"kit skills indexed: {len(set(indexed))}, cited: {len(cited)}, listed as lacking: {len(listed)}"
        )


def check_onboarding(
    catalogue: str, index_name: str, rows: Sequence[Row], plan: Plan, report: Report
) -> None:
    lines, reason = read_lines(index_name)
    index: Table | None = None
    if lines is None:
        report.cannot_measure.append(f"{index_name} could not be read ({reason})")
    else:
        tables = parse_markdown(index_name, lines, (SKILLS_COLUMNS,), report)
        index = find_table(tables, SKILLS_COLUMNS, index_name, "Skills", report)
        if index is not None:
            print(
                f"read: {index_name}, {len(lines)} lines, {len(index.rows)} skills",
                file=sys.stderr,
            )
            if not index.rows:
                # An index is written from Core's manifest, never empty: an empty table means
                # the manifest was not read, and "no skill lacking" would be a false pass.
                report.cannot_measure.append(
                    f"the Skills table at line {index.line} of {index_name} has 0 rows"
                )
                index = None
    plan_headers = (SUGGESTION_COLUMNS, LOCAL_COLUMNS, LACKING_COLUMNS)
    local = find_table(
        plan.tables, LOCAL_COLUMNS, plan.name, "local-items", report, plan_headers
    )
    lacking = find_table(
        plan.tables, LACKING_COLUMNS, plan.name, "kit-skills", report, plan_headers
    )
    if index is None or local is None or lacking is None:
        return
    checker = OnboardingChecker(catalogue, rows, plan, report)
    checker.check_items(local)
    checker.check_lacking(index, lacking, index_name)
    report.not_checked.append(
        "whether each local item is a Path of the pilot's map.md (its local-items table)"
    )


# ---------------------------------------------------------------------------------------------
# The run.


def check_options(options: Options, report: Report) -> None:
    if options.plan is not None and options.stage != STAGE_VERDICTS:
        report.cannot_measure.append(
            "--plan needs --stage verdicts: a plan is checked against verdicts"
        )
    if options.onboard:
        if options.plan is None:
            report.cannot_measure.append(
                "--onboard needs --plan: the onboarding view is section 11 of plan.md"
            )
        if options.target_index is None:
            report.cannot_measure.append(
                "--onboard needs --target-index: the kit skills come from its Skills table"
            )
        if options.stage != STAGE_VERDICTS:
            report.cannot_measure.append(
                "--onboard needs --stage verdicts: outcomes are derived from verdicts"
            )
    elif options.target_index is not None:
        report.cannot_measure.append(
            "--target-index is read only with --onboard; give both, or neither"
        )
    for option, value in (
        ("--source-root", options.source_root),
        ("--target-root", options.target_root),
    ):
        if value is not None:
            error = folder_error(value)
            if error is not None:
                report.cannot_measure.append(f"{option} {value} {error}")


def relative_paths(options: Options) -> list[str]:
    """The path arguments given relative. The printed line runs in the skill's folder, so a
    relative path would name a file there, not the run folder's."""
    given = (
        options.catalogue,
        options.plan,
        options.target_index,
        options.source_root,
        options.target_root,
    )
    return [name for name in given if name is not None and not os.path.isabs(name)]


def run(options: Options) -> Report:
    report = Report()
    relative = relative_paths(options)
    if relative:
        report.cannot_measure.append(
            f"give every path whole (absolute), since the printed line runs in the skill's "
            f"folder; given relative: {', '.join(relative)}"
        )
        report.problems_counted = False
        return report
    check_options(options, report)
    lines, reason = read_lines(options.catalogue)
    if lines is None:
        report.cannot_measure.append(
            f"{options.catalogue} could not be read ({reason})"
        )
        report.problems_counted = False
        return report
    tables = parse_markdown(options.catalogue, lines, (CATALOGUE_COLUMNS,), report)
    table = find_table(
        tables, CATALOGUE_COLUMNS, options.catalogue, "catalogue", report
    )
    row_count = len(table.rows) if table else 0
    print(
        f"read: {options.catalogue}, {len(lines)} lines, {row_count} rows",
        file=sys.stderr,
    )
    kind = source_kind(check_header(tables, report, options.catalogue), report)
    if table is None:
        report.problems_counted = False
        return report
    if not table.rows:
        report.cannot_measure.append(
            f"the catalogue table at line {table.line} has 0 rows"
        )
    rows = RowChecker(options.catalogue, options.stage, kind, report).check(table.rows)
    report.counts.extend(catalogue_counts(rows))
    if options.stage == STAGE_INVENTORY:
        report.not_checked.append("the consistency rules 1 to 7 (stage inventory)")
    resolve_side(options.catalogue, rows, SIDE_SOURCE, options.source_root, report)
    resolve_side(options.catalogue, rows, SIDE_TARGET, options.target_root, report)
    roots = [
        option
        for option, value in (
            ("--source-root", options.source_root),
            ("--target-root", options.target_root),
        )
        if value is not None
    ]
    if roots:
        verb = "is" if len(roots) == 1 else "are"
        report.not_checked.append(
            f"whether {' and '.join(roots)} {verb} at the header's pins (point each at the pin's clone or export)"
        )
    report.not_checked.append(
        "citations of the forms commit, issue, pr, para, quote, branch and spec are never resolved"
    )
    report.not_checked.append(
        "whether a cited line says what its row claims (the claim check reads it)"
    )
    if options.plan is not None and options.stage == STAGE_VERDICTS:
        plan = check_plan(
            options.plan, options.catalogue, rows, options.onboard, report
        )
        if options.onboard and plan is not None and options.target_index is not None:
            check_onboarding(
                options.catalogue, options.target_index, rows, plan, report
            )
        check_plan_citations(options.plan, kind, options, report)
    return report


def emit(options: Options, report: Report) -> int:
    print(f"stage: {options.stage}")
    for reason in report.cannot_measure:
        print(f"cannot measure: {reason}")
    for line in report.counts:
        print(line)
    for line in report.not_checked:
        print(f"not checked: {line}")
    if not report.problems_counted:
        print("problems: not counted")
        return EXIT_CANNOT_MEASURE
    ordered = sorted(
        report.problems, key=lambda p: (p.file != options.catalogue, p.file, p.line)
    )
    print(f"problems: {len(ordered)}")
    for problem in ordered:
        print(problem.render())
    if report.cannot_measure:
        return EXIT_CANNOT_MEASURE
    return EXIT_PROBLEMS if ordered else EXIT_CLEAN


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the
    last value silently, so a second --plan would decide, unseen, which plan is judged."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} is given twice")
        setattr(namespace, self.dest, values)


def parse_args(argv: Sequence[str] | None) -> Options:
    parser = argparse.ArgumentParser(
        prog="check_catalogue.py",
        description="Check a prior-art catalogue, and optionally its plan, against the verdict rules.",
    )
    parser.add_argument(
        "--stage",
        action=_Once,
        required=True,
        choices=(STAGE_INVENTORY, STAGE_VERDICTS),
    )
    parser.add_argument("catalogue", help="the catalogue or area file")
    parser.add_argument(
        "--plan",
        action=_Once,
        help="plan.md, whose Suggestions table must hold every planning row and whose every "
        "path citation must resolve, written whole, under a root",
    )
    parser.add_argument(
        "--source-root",
        action=_Once,
        help="the source's tree at its pin, for resolving source path citations, the plan's too",
    )
    parser.add_argument(
        "--target-root",
        action=_Once,
        help="the target's tree at its pin, for resolving kit path citations, the plan's too",
    )
    parser.add_argument(
        "--onboard",
        action="store_true",
        help="also check the plan's onboarding view (needs --plan and --target-index)",
    )
    parser.add_argument(
        "--target-index",
        action=_Once,
        help="target-index.md, whose Skills table lists the kit skills (with --onboard)",
    )
    args = parser.parse_args(argv)
    return Options(
        stage=str(args.stage),
        catalogue=str(args.catalogue),
        plan=None if args.plan is None else str(args.plan),
        source_root=None if args.source_root is None else str(args.source_root),
        target_root=None if args.target_root is None else str(args.target_root),
        onboard=bool(args.onboard),
        target_index=None if args.target_index is None else str(args.target_index),
    )


def main(argv: Sequence[str] | None = None) -> int:
    try:
        options = parse_args(argv)
    except SystemExit as exc:  # argparse has printed the usage and the error
        return exc.code if isinstance(exc.code, int) else EXIT_CANNOT_MEASURE
    try:
        report = run(options)
    except Exception as exc:  # noqa: BLE001 - a guard never fails open: an input nobody foresaw is exit 2, never a traceback's exit 1
        print(f"stage: {options.stage}")
        print(f"cannot measure: the checker stopped on {type(exc).__name__}: {exc}")
        print("problems: not counted")
        return EXIT_CANNOT_MEASURE
    return emit(options, report)


if __name__ == "__main__":
    # A Windows console's code page cannot print every character a catalogue may hold.
    if isinstance(sys.stdout, io.TextIOWrapper):
        cast("io.TextIOWrapper", sys.stdout).reconfigure(errors="replace")
    raise SystemExit(main())
