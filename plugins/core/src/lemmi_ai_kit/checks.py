"""Project checks the shipped skills invoke: the `.ai/` data-file lint and the skill audit.

Two upstream scripts became CLI subcommands here, per the I2 Gate B decision: ship
skill-owned scripts inside their skill, and substitute a CLI subcommand only where no
portable idiom exists. A script a skill calls *for itself* needs no substitution --
`session-retrospective` already ships its extractor and calls it through
`${CLAUDE_SKILL_DIR}`. What has no portable idiom is the CROSS-skill call: that variable
resolves to the *calling* skill's directory, so it cannot address a sibling skill's
script, and a project-relative skills path is broken by construction under plugin
distribution (the hygiene contract bans it outright). Those calls come here:

- `lint`         <- the 6 sites that called `learning-consolidator`'s `data_files_lint.py`
- `audit-skills` <- the 3 sites that called `skill-reviewer`'s `audit_skills.py`

Both are read-only, stdlib-only, and write nothing, so they are safe to run from parallel
sessions. Three portability rules hold throughout, because this code has to work on
Windows, macOS and Linux where the originals only ever ran on one:

1. **Every emitted line is ASCII.** A legacy code-page console raises on an em-dash, and
   a lint that crashes while reporting is worse than no lint.
2. **Every path printed is relative to the project root.** This output gets pasted into
   hand-offs and retrospectives, where an absolute path is portable to one machine.
3. **Nothing is anchored on `__file__`.** Installed as a plugin, this module sits in a
   package cache with no ancestor inside the adopter's project, so the working directory
   is the only sound anchor.
"""

from __future__ import annotations

import errno
import hashlib
import itertools
import os
import re
import stat
import subprocess
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum, auto
from pathlib import Path
from typing import Literal

from lemmi_ai_kit.manifest import ManifestError, Registry, load_manifest
from lemmi_ai_kit.programs import find_program
from lemmi_ai_kit.spec_tables import (
    PAGE_SUFFIXES,
    CouldNotMeasure,
    Document,
    HeadingAddresses,
    SourceLine,
    fences,
    heading_addresses,
    link_parts,
    parse_document,
    read_document,
    readable_lines,
)

# --- shared -------------------------------------------------------------------------------

# `.ai` before `.git`: it is what these checks read, and in a monorepo the checkout root
# can sit above the project that owns the `.ai/` pipeline.
PROJECT_MARKERS: tuple[str, ...] = (".ai", ".git")


def marks_a_project(path: Path) -> bool:
    """Whether `path`, a folder's `.ai` or `.git` entry, marks that folder as a project.

    `.ai` must be a folder. `.git` may also be a file: a linked worktree or a submodule
    keeps a one-line `.git` file pointing at its repository, and its root is a project
    as much as a main checkout is. Matching folders only made such a root stop with
    exit 2 once discovery stopped falling back to the start folder.
    """
    return path.is_dir() or (path.name == ".git" and path.is_file())


def find_project_root(start: Path | None = None) -> Path | None:
    """From `start` up, `start` included: the nearest folder holding `.ai/`, else the nearest
    holding `.git` (a folder, or the file of a worktree or submodule).

    `.ai/` anywhere above outranks a nearer `.git`, so a child checkout under a project that
    owns the `.ai/` pipeline reports that project. `None` when no folder holds either, and
    the caller must stop rather than pick one. This used
    to answer `start` itself, which made a plugin's own folder look like a project: under
    `uv --directory <plugin>/src` a `lint` or `audit-skills` run without `--project`
    measured that folder, and `lint all` passed over nothing; the CLI exits 2 instead.
    Every printed command still names an absolute `--project`
    (tests/test_printed_commands.py): a marker above the plugin cache, such as a home
    directory kept in git, would be found and measured instead of the project.
    """
    base = (start or Path.cwd()).resolve()
    candidates = (base, *base.parents)
    for marker in PROJECT_MARKERS:
        for candidate in candidates:
            if marks_a_project(candidate / marker):
                return candidate
    return None


class NotARegularFile(OSError):
    """A pipe, a socket or a device where a file is expected. A class of its own, because a run
    names a file it could not read by its path and the class of the error."""


def _refuse_a_pipe(path: Path) -> None:
    """Raise `NotARegularFile` for a pipe, a socket or a device at `path`, or a link to one: a read
    of one can wait for ever, and git carries a link to `/dev/stdin` into every clone. Two reads
    end at once and are left alone: a folder's fails in the system's own words, and the null
    device, which a link names to say "nothing here", is an empty file to every reader."""
    mode = os.stat(path).st_mode
    ends = stat.S_ISREG(mode) or stat.S_ISDIR(mode)
    if not ends and not os.path.samefile(path, os.devnull):
        raise NotARegularFile(errno.EINVAL, "not a regular file", str(path))


def read_text(path: Path) -> str:
    """Read a text file the way a lint must: never crash, never wait, never trip over a byte-order
    mark. A pipe or a device is not opened (`_refuse_a_pipe`).

    `utf-8-sig` strips a BOM when one is present and is a no-op when it is not. A file
    written by a Windows editor can carry one, and a BOM left in place silently breaks the
    very first line's `## heading` or `---` match. `errors="replace"` keeps a mis-encoded
    file reportable rather than fatal.
    """
    _refuse_a_pipe(path)
    return path.read_text(encoding="utf-8-sig", errors="replace")


def ascii_safe(text: str) -> str:
    """Replace non-ASCII so our own output cannot crash a legacy code-page console.

    Applied at the print boundary rather than by reconfiguring `sys.stdout`: mutating
    global stream state breaks the caller's own output capture, and the only non-ASCII we
    ever emit is quoted out of the files being checked.
    """
    return text.encode("ascii", "replace").decode("ascii")


def display_path(path: Path, root: Path) -> str:
    """POSIX-style path relative to `root`, falling back to the bare filename."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def shipped_skill_names() -> frozenset[str] | None:
    """Skill names of the packs this copy holds, or `None` when the catalog cannot be read.

    A malformed bundled manifest must not take the audit down with it: these checks are
    about the adopter's project, and the catalog only supplies context for one direction of
    the registration check. `None` and an empty set are deliberately different answers --
    "I do not know what the plugin ships" must not be read as "the plugin ships nothing",
    which would report every plugin skill in a CLAUDE.md index as a ghost listing.
    """
    try:
        return frozenset(entry.name for entry in load_manifest().skills)
    except (ManifestError, OSError):
        return None


def _catalog_plugins() -> dict[str, str]:
    """Each live skill of the kit and the plugin that ships it, held by this copy or not.
    Empty when the catalog cannot be read, so that a ghost listing stays one."""
    try:
        return {s.name: s.plugin_name for s in load_manifest().registry.skills}
    except (ManifestError, OSError):
        return {}


@dataclass(frozen=True)
class LintFinding:
    """One `.ai` lint result. A `note` is reported but never fails the run."""

    where: str
    line: int
    message: str
    note: bool = False


# --- vocabularies -------------------------------------------------------------------------
#
# These mirror the taxonomies the shipped skills document, NOT the source project's. Two
# upstream rules were deliberately dropped rather than ported, because each encodes that
# project's policy rather than anything an adopter agreed to: a hardcoded 2026 policy
# cutoff (replaced by `--since`) and a name-matched allowlist of that project's own
# historical entries.
#
# This comment used to name a third: `EXPERIMENT-REGISTERED`, "a 12th changelog type added
# by one of its decision records". That was wrong, and the way it went wrong is worth
# keeping. Upstream added the type on 2026-07-03, seventeen hours AFTER this kit was
# extracted, so the shipped table had 11 rows for a reason that had nothing to do with a
# judgement. The 2026-08-23 refresh then merged against a base four days inside the
# extraction window, where the type IS present -- so "present at base, absent in ours"
# classified an upstream ADDITION as a deliberate kit deletion and kept it deleted. This
# comment was then written to explain the 11, reasoning that the lint should enforce what
# the shipped skill teaches. It was circular: the shipped skill taught 11 because the type
# had been dropped by accident. The rule the type carries is domain-agnostic and the kit
# ships the hypotheses machinery it pairs with, so it is restored here; only its dated
# source-project template citation was stripped.
#
# `tests/test_checks.py` pins each set below to the skill that teaches it, so a refresh
# that changes a taxonomy cannot leave this file behind -- and, since W-2, also to
# upstream, so a member dropped from both sides at once can no longer pass unnoticed.

CHANGELOG_TYPES: frozenset[str] = frozenset(
    {
        "SKILL-ADDED",
        "SKILL-MODIFIED",
        "SKILL-REMOVED",
        "CONV-ADDED",
        "CONV-MODIFIED",
        "RULE-ADDED",
        "RULE-MODIFIED",
        "WORKFLOW-MODIFIED",
        "INFRA-ADDED",
        "INFRA-MODIFIED",
        "CONSOLIDATION",
        "EXPERIMENT-REGISTERED",
    }
)
CHANGELOG_REQUIRED_FIELDS: tuple[str, ...] = (
    "What",
    "Why",
    "Files",
    "Affected workflows",
)

HYPOTHESIS_CATEGORIES: frozenset[str] = frozenset(
    {
        "Consistency",
        "Speed",
        "Quality",
        "Cognitive Load",
        "Knowledge Retention",
        "Coverage",
        "Observability",
    }
)
# Shapes the hint in a message only -- never whether an entry passes. Naming the category
# the author probably meant is the difference between a fixed entry and an ignored lint.
CATEGORY_SYNONYMS: dict[str, str] = {
    "Reliability": "Quality",
    "Maintainability": "Quality",
    "Efficiency": "Speed",
    "Reusability": "Coverage",
    "Effectiveness": "Coverage",
}
HYPOTHESIS_STATUSES: tuple[str, ...] = (
    "PENDING",
    "CONFIRMED",
    "REFUTED",
    "INCONCLUSIVE",
    "SUPERSEDED",
)
# `Risk` is documented as "optional but encouraged", so it is not required here.
HYPOTHESIS_REQUIRED_FIELDS: tuple[str, ...] = (
    "Category",
    "Hypothesis",
    "Signal",
    "Status",
    "Changelog ref",
)
# A verdict is any in-vocabulary status but the open one. Derived, so a sixth status is
# counted by existing rather than by someone remembering this line.
TERMINAL_HYPOTHESIS_STATUSES: tuple[str, ...] = tuple(
    status for status in HYPOTHESIS_STATUSES if status != "PENDING"
)
# The ledger-growth NOTE fires when this many terminal verdicts are not yet covered by the
# header's `Last meta-synthesis` marker. `ai-improvement-tracker` states the same number
# to the people who read the NOTE, and `tests/test_checks.py` pins the two together.
META_SYNTHESIS_DUE_AT: int = 10

LEARNINGS_SECTIONS: dict[str, str] = {
    "Architecture Decisions": "architecture",
    "Common Pitfalls": "pitfall",
    "External Service Quirks": "external-api",
    "Performance Insights": "performance",
    "Pattern Discoveries": "pattern",
    "Convention Clarifications": "convention",
    "Interaction & Workflow Friction": "interaction",
}
LEARNINGS_REQUIRED_FIELDS: tuple[str, ...] = (
    "Context",
    "Finding",
    "Impact",
    "Category",
)

HANDOFF_REQUIRED_SECTIONS: tuple[str, ...] = (
    "Scope",
    "Durable anchors",
    "Preconditions",
    "Verification",
    "Status",
)
HANDOFF_COMMAND_SECTIONS: tuple[str, ...] = ("Preconditions", "Verification")
HANDOFF_STATUSES: tuple[str, ...] = ("in-progress", "blocked", "ready-for-review")

# Line 1 of a hand-off may carry a version label, `<!-- handoff-contract: v2 -->`, and each
# version names the sections it requires ON TOP OF `HANDOFF_REQUIRED_SECTIONS`. A file with no
# label is read as version 1 and is never skipped: a folder run that skipped unlabelled files
# would pass notes it never read.
HANDOFF_SECTIONS_BY_VERSION: dict[int, tuple[str, ...]] = {
    1: (),
    2: ("Continue", "Orchestrator summary"),
    3: ("Continue", "Orchestrator summary"),
}
_UNLABELLED_HANDOFF_VERSION = 1
# What a version asks for beyond sections: `Key: value` lines in the header block, each once. v3
# adds the six that tie a note to its task and to every session that worked on it, so the task's
# close can measure exactly those sessions and no parallel one. A version that is not a key here
# asks for no line, so an older note is judged exactly as before.
HANDOFF_LINES_BY_VERSION: dict[int, tuple[str, ...]] = {
    3: ("Task", "Sessions", "Written", "Lessons", "Delegation", "Safe to close"),
}
# A marker that is misplaced or mistyped is a finding only when it names the first version that
# asks for more than the five sections, or a later one. A marker that names v1, or no version,
# is the older kind some projects wrote of their own before the label existed: it asks for
# nothing the five do not, and failing it would fail notes that always passed.
_FIRST_VERSION_WITH_EXTRAS = min(
    version for version, extras in HANDOFF_SECTIONS_BY_VERSION.items() if extras
)
# The label is matched exactly (a trailing blank is tolerated). The second pattern is wider on
# purpose: a line 1 that was MEANT as the label, however its spacing, case or separators went
# wrong. The third finds the version such a line names: a `v` that is not glued to a letter or
# a digit, then ASCII digits, which are compared as text because `int()` refuses a run of
# thousands of them.
HANDOFF_LABEL_RE = re.compile(r"^<!-- handoff-contract: v(0|[1-9][0-9]*) -->$")
HANDOFF_LABEL_LIKE_RE = re.compile(
    r"^\s*<!--.*hand[\s_-]*off[\s_-]*contract", re.IGNORECASE
)
HANDOFF_NAMED_VERSION_RE = re.compile(r"(?<![a-z0-9])v\s*([0-9]+)", re.IGNORECASE)
# How many digits of a version a message shows: a label is untrusted text of any length.
_SHOWN_VERSION_DIGITS = 12

# --- parsing ------------------------------------------------------------------------------

DATE_HEADING_RE = re.compile(r"^## (\d{4})-(\d{2})-(\d{2})\s*$")
ANY_H2_RE = re.compile(r"^## (.+?)\s*$")
ENTRY_RE = re.compile(r"^### (.+?)\s*$")
LEARNING_TITLE_RE = re.compile(r"^\[(\d{4})-(\d{2})-(\d{2})\]\s+\S")
TYPE_TAG_RE = re.compile(r"^([A-Z][A-Z-]+):")
HYP_TAG_RE = re.compile(r"^\[([A-Z][A-Z-]+)\]")
# Both bullet shapes the skills use: `- **What:** x` and `- **Context**: x`.
FIELD_RE = re.compile(r"^- \*\*(.+?):?\*\*:?\s*(.*)$")
REF_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
# The ledger header's marker, in every shape the validator and the seed write it: inside a
# blockquote or not, the colon inside the bold or just after it. What follows the label is
# searched for the count, so a date or `none`, an em dash or a hyphen, and trailing text may
# all surround it.
META_MARKER_RE = re.compile(r"^\s*(?:>\s*)?\*\*Last meta-synthesis:?\*\*:?(.*)$")
META_COVERED_RE = re.compile(r"(\d+)\s+terminal\s+verdicts?\s+covered")
# Entries legitimately quote headings inside code spans; strip those before looking for
# splice damage, or every entry that documents the format reports itself.
INLINE_CODE_RE = re.compile(r"`[^`]*`")
# Only ENTRY-shaped headings, never a bare `###`: a `###` in prose is a false positive, and
# a lint people learn to ignore is worse than the corruption it catches.
EMBEDDED_HEADING_RE = re.compile(
    r"###\s+(?:\[\d{4}-\d{2}-\d{2}\]|\[[A-Z][A-Z-]+\]|[A-Z][A-Z-]{2,}:)"
)


FENCE_RE = re.compile(r"^\s*(?:```|~~~)")


def fence_mask(lines: Sequence[str]) -> list[bool]:
    """True for every line inside a fenced code block, the fence markers included.

    These files document their own format, so a fenced example is a date heading, an
    entry, or a field bullet -- exactly the shapes every check below looks for. Parsing
    them as real content produced three separate false-positive classes: a fenced `##`
    date split its entry (losing the fields below it), a fenced `### TYPE:` became a
    phantom entry, and fenced field bullets read as a duplicated field block. All three
    reported a *conforming* entry as broken, which is the failure mode that teaches people
    to ignore a lint.

    One definition, used by every reader of these files -- the audit's link check grew its
    own inline fence toggle first, and a second notion of "fenced" is how they drift. The
    spec readers (`spec_tables.py`) read other documents and keep their own reading, on
    purpose: a design or a brief may show a block inside a longer fence, which this toggle
    would cut in two, so there a fence closes as CommonMark closes it.
    """
    mask: list[bool] = []
    inside = False
    for line in lines:
        if FENCE_RE.match(line) is not None:
            mask.append(True)
            inside = not inside
            continue
        mask.append(inside)
    return mask


# The private name stays beside the public one: `tests/test_buffer_table.py` calls it, and
# learning-consolidator's `buffer_table.py` names it in its docstring as the definition it
# copies, so a rename would reach a test and a shipped skill script.
_fence_mask = fence_mask


def _parse_date(year: str, month: str, day: str) -> date | None:
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


@dataclass(frozen=True)
class Entry:
    """One `### ` entry: its title, its line, and the body lines beneath it."""

    title: str
    line: int
    body: tuple[str, ...]


@dataclass(frozen=True)
class Block:
    """One `## ` section and the entries filed under it."""

    heading: str
    line: int
    entries: tuple[Entry, ...]

    def heading_date(self) -> date | None:
        match = DATE_HEADING_RE.match(f"## {self.heading}")
        return _parse_date(*match.groups()) if match else None


def parse_blocks(
    text: str, *, split: Callable[[str], list[str]] = str.splitlines
) -> list[Block]:
    """Split a data file into `## ` sections, each holding its `### ` entries.

    `split` cuts the text into lines: `str.splitlines` for the data files, `newline_lines` for a
    reader that must hold to the learnings store's one line model (`usage lessons`)."""
    blocks: list[Block] = []
    heading: str | None = None
    heading_line = 0
    entries: list[Entry] = []
    title: str | None = None
    title_line = 0
    body: list[str] = []

    def close_entry() -> None:
        nonlocal title
        if title is not None:
            entries.append(Entry(title, title_line, tuple(body)))
            title = None

    def close_block() -> None:
        nonlocal heading
        close_entry()
        if heading is not None:
            blocks.append(Block(heading, heading_line, tuple(entries)))
            heading = None

    lines = split(text)
    fenced = _fence_mask(lines)
    for index, line in enumerate(lines):
        lineno = index + 1
        if fenced[index]:
            # Inside a fence this is example text, not structure -- but it is still part
            # of the entry it sits in, so it stays in the body.
            if title is not None:
                body.append(line)
            continue
        h2 = ANY_H2_RE.match(line)
        if h2:
            close_block()
            heading, heading_line, entries = h2.group(1), lineno, []
            continue
        entry = ENTRY_RE.match(line)
        if entry:
            close_entry()
            title, title_line, body = entry.group(1), lineno, []
            continue
        if title is not None:
            body.append(line)
    close_block()
    return blocks


def holds_an_entry(text: str) -> bool:
    """Whether the lint of a data file finds an entry in `text` to read: a `### ` heading below a
    `## ` one, outside a fence. One above the first `## ` is a finding (`check_orphan_entries`)."""
    return any(block.entries for block in parse_blocks(text))


def fields_of(body: tuple[str, ...]) -> dict[str, str]:
    """Map of `**Field:**` bullet name -> the first value seen for it."""
    out: dict[str, str] = {}
    for line in body:
        match = FIELD_RE.match(line.strip())
        if match is None:
            continue
        name = match.group(1).rstrip(":")
        if name not in out:
            out[name] = match.group(2)
    return out


# --- structural checks (always file-wide, never gated by --since) --------------------------
#
# Append and merge damage predates no cutoff: a grandfathered entry can be corrupted by a
# bad merge exactly as easily as a current one, so these run over every entry regardless of
# date. Only the per-entry FORMAT checks below honour `--since`.


def check_date_headings(blocks: list[Block], where: str) -> list[LintFinding]:
    """Every `## ` heading must be a real date, in strictly reverse-chronological order."""
    findings: list[LintFinding] = []
    previous: date | None = None
    for block in blocks:
        match = DATE_HEADING_RE.match(f"## {block.heading}")
        if match is None:
            findings.append(
                LintFinding(
                    where,
                    block.line,
                    f"heading '## {block.heading}' is not a YYYY-MM-DD date",
                )
            )
            continue
        current = _parse_date(*match.groups())
        if current is None:
            findings.append(
                LintFinding(
                    where,
                    block.line,
                    f"heading '## {block.heading}' is not a real calendar date",
                )
            )
            continue
        if previous is not None:
            if current > previous:
                findings.append(
                    LintFinding(
                        where,
                        block.line,
                        f"date heading {current} appears BELOW older heading {previous} "
                        "(reverse-chronological order violated)",
                    )
                )
            elif current == previous:
                findings.append(
                    LintFinding(where, block.line, f"duplicate date heading {current}")
                )
        previous = current
    return findings


def check_entry_body_integrity(
    blocks: list[Block], where: str, required_fields: tuple[str, ...]
) -> list[LintFinding]:
    """Catch the append damage the required-field checks structurally cannot see.

    Two shapes, both seen in the wild:

    1. A heading spliced INTO a field line. Two appends get unioned onto one line, so the
       second entry loses its `###` and becomes headless -- its fields are then collected
       as the *previous* entry's body, satisfying that entry's required-field check while
       the swallowed entry is invisible to every heading-based check and to the counter.
    2. A duplicated field block (double append). `fields_of` keeps only the first
       occurrence of each name, so the second block is silently ignored.
    """
    findings: list[LintFinding] = []
    for block in blocks:
        for entry in block.entries:
            counts: dict[str, int] = {}
            body_fenced = _fence_mask(entry.body)
            for offset, raw in enumerate(entry.body, start=1):
                if body_fenced[offset - 1]:
                    continue  # a fenced example of the format is not a second copy of it
                if EMBEDDED_HEADING_RE.search(INLINE_CODE_RE.sub("", raw)):
                    findings.append(
                        LintFinding(
                            where,
                            entry.line + offset,
                            f"entry '{entry.title[:50]}' has a heading spliced into a "
                            "field line -- the swallowed entry is headless (append damage)",
                        )
                    )
                match = FIELD_RE.match(raw.strip())
                if match is None:
                    continue
                name = match.group(1).rstrip(":")
                if name in required_fields:
                    counts[name] = counts.get(name, 0) + 1
            for name, seen in sorted(counts.items()):
                if seen > 1:
                    findings.append(
                        LintFinding(
                            where,
                            entry.line,
                            f"entry '{entry.title[:50]}' repeats required field "
                            f"'{name}' {seen}x (duplicate field block -- double append)",
                        )
                    )
    return findings


def check_orphan_entries(text: str, where: str) -> list[LintFinding]:
    """Entries sitting above the first `## ` heading, which no other check can see.

    `parse_blocks` files entries under headings, so an entry that precedes the first
    heading belongs to no block at all -- invisible to the required-field, taxonomy and
    date checks. The file lints clean while the entry is broken, which is the same silent
    under-reporting a byte-order mark causes, reached by a different route: a bad append,
    or a heading deleted out from over its entries.
    """
    lines = text.splitlines()
    fenced = _fence_mask(lines)
    findings: list[LintFinding] = []
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        if ANY_H2_RE.match(line) is not None:
            break
        entry = ENTRY_RE.match(line)
        if entry is not None:
            findings.append(
                LintFinding(
                    where,
                    index + 1,
                    f"entry '{entry.group(1)[:60]}' appears above the first '## ' "
                    "heading, so it is filed under no section and every heading-based "
                    "check skips it",
                )
            )
    return findings


def _in_policy(entry_date: date | None, since: date | None) -> bool:
    """Does this entry fall inside the per-entry format policy?

    With no `--since` -- the default, and the only correct one for a project that adopted
    the kit and started its files empty -- every entry is in policy. Given a cutoff, an
    entry with no parseable date is treated as OUT of policy: there is no way to tell which
    side of the line it falls on, and guessing would fail entries the adopter excluded.
    """
    if since is None:
        return True
    return entry_date is not None and entry_date >= since


# --- the drain marker ---------------------------------------------------------------------
#
# A `CONSOLIDATION` entry carries `- **Drained:** N entries`: the entries its run removed
# from the learnings buffer, 0 allowed. The cadence readers take the newest entry whose N is
# above 0 as the last drain and count an entry without the line as drained, so a ledger
# written before the marker keeps working -- and so, once a ledger has adopted the marker,
# an entry that leaves it out reads as a drain whatever its run did. The rule therefore
# starts at the ledger's own oldest marked entry. No date lives here, for the reason the
# vocabulary note gives for `--since`: a cut-off belongs to the adopter, not to the kit.

DRAIN_ENTRY_TYPE: str = "CONSOLIDATION"
DRAINED_FIELD: str = "Drained"
# A count is digits, then a space or the end: no number, a sign or a fraction is not one.
DRAINED_COUNT_RE = re.compile(r"^\d+(?:\s|$)")


def _is_drain_entry(entry: Entry) -> bool:
    tag = TYPE_TAG_RE.match(entry.title)
    return tag is not None and tag.group(1) == DRAIN_ENTRY_TYPE


def _first_drain_marker(blocks: list[Block]) -> date | None:
    """The date of the oldest `CONSOLIDATION` entry with a `Drained` line, or `None`.

    Only that type marks a ledger, because the readers look for the line nowhere else; a
    line with no count marks it too, so the typo is reported instead of switching the rule
    off. File-wide, like the hypotheses ledger's verdict count: whether a ledger has adopted
    the marker is a property of the whole file, not of the entries `--since` leaves in policy.
    """
    marked: list[date] = []
    for block in blocks:
        heading_date = block.heading_date()
        if heading_date is not None and any(
            _is_drain_entry(entry) and DRAINED_FIELD in fields_of(entry.body)
            for entry in block.entries
        ):
            marked.append(heading_date)
    return min(marked, default=None)


def _drain_marker_finding(
    entry: Entry, entry_date: date | None, marked_from: date | None, where: str
) -> LintFinding | None:
    """A `CONSOLIDATION` entry dated on or after the first marked one must state a count."""
    if (
        marked_from is None
        or entry_date is None
        or entry_date < marked_from
        or not _is_drain_entry(entry)
    ):
        return None
    value = fields_of(entry.body).get(DRAINED_FIELD)
    if value is None:
        return LintFinding(
            where,
            entry.line,
            f"entry '{entry.title[:60]}' has no '- **{DRAINED_FIELD}:** N entries' line; "
            f"this ledger marks every {DRAIN_ENTRY_TYPE} entry from {marked_from} on, and "
            "a reader counts an unmarked one as a drain",
        )
    if DRAINED_COUNT_RE.match(value.strip()) is None:
        return LintFinding(
            where,
            entry.line,
            f"entry '{entry.title[:60]}' has a '{DRAINED_FIELD}' line with no entry count "
            f"('{value[:40]}'); write '- **{DRAINED_FIELD}:** N entries' with N of 0 or more",
        )
    return None


def _counts_as_drain(drained: str | None) -> bool:
    """Whether a `CONSOLIDATION` entry's `Drained` value makes it a drain, as the cadence readers
    read it: a count above 0, or no line, or a count that cannot be read; never a count of 0."""
    if drained is None or DRAINED_COUNT_RE.match(drained.strip()) is None:
        return True
    try:
        return int(drained.split()[0]) > 0
    except ValueError:  # more digits than int() converts: a count, and not a small one
        return True


def _last_drain(blocks: list[Block]) -> date | None:
    """The date of the newest `CONSOLIDATION` entry that counts as a drain, or None.

    The reading of the drain-nudge hook's `last_drain`, made with this module's own parser: an
    entry is dated by the `## YYYY-MM-DD` heading it sits under, an entry under any other heading
    is skipped, and the newest date wins whatever order the sections are in.
    """
    drains: list[date] = []
    for block in blocks:
        day = block.heading_date()
        if day is not None and any(
            _is_drain_entry(entry)
            and _counts_as_drain(fields_of(entry.body).get(DRAINED_FIELD))
            for entry in block.entries
        ):
            drains.append(day)
    return max(drains, default=None)


# --- per-file lints -----------------------------------------------------------------------


def lint_changelog(
    text: str, where: str, since: date | None = None
) -> list[LintFinding]:
    blocks = parse_blocks(text)
    findings = check_orphan_entries(text, where)
    findings += check_date_headings(blocks, where)
    findings += check_entry_body_integrity(blocks, where, CHANGELOG_REQUIRED_FIELDS)
    marked_from = _first_drain_marker(blocks)
    for block in blocks:
        heading_date = block.heading_date()
        for entry in block.entries:
            if not _in_policy(heading_date, since):
                continue
            tag = TYPE_TAG_RE.match(entry.title)
            if tag is None:
                findings.append(
                    LintFinding(
                        where,
                        entry.line,
                        f"entry '{entry.title[:60]}' has no 'TYPE:' prefix",
                    )
                )
            elif tag.group(1) not in CHANGELOG_TYPES:
                findings.append(
                    LintFinding(
                        where,
                        entry.line,
                        f"type '{tag.group(1)}' is not one of the "
                        f"{len(CHANGELOG_TYPES)} in the locked taxonomy",
                    )
                )
            present = fields_of(entry.body)
            for field in CHANGELOG_REQUIRED_FIELDS:
                if field not in present:
                    findings.append(
                        LintFinding(
                            where, entry.line, f"entry missing required field '{field}'"
                        )
                    )
            drained = _drain_marker_finding(entry, heading_date, marked_from, where)
            if drained is not None:
                findings.append(drained)
    return findings


_RULES_FILES = ("AGENTS.md", "CLAUDE.md")
# How far before the log's newest heading a day still gets a note. Nobody writes an entry for a
# change of last spring, and a note that comes back at every run is soon read by nobody.
_RULES_NOTE_DAYS = 28


def _history(root: Path, *args: str) -> tuple[int, str, str]:
    """Exit code, stdout and stderr of one git call in `root`, git's messages in English."""
    done = subprocess.run(
        [find_program("git"), "-c", "core.fsmonitor=", *args],
        cwd=root,
        env={**git_environment(), "LC_ALL": "C"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_GIT_TIMEOUT_SECONDS,
    )
    return done.returncode, done.stdout, done.stderr


def rules_change_notes(
    root: Path, text: str, where: str, since: date | None = None
) -> list[LintFinding]:
    """A note for each day on which a commit changed a rules file and the log has no heading.

    It names the day and the file, never the author, and it stays a note: a mended typing error
    owes no entry. The day is the author's own, as the commit records it with its time zone; a
    heading of the day the commit was made anew, by a rebase, does as well. A commit that adds the
    file is no change of the rules, and neither is the oldest commit of a shallow clone, which looks
    like one. Compared are the days from the log's first heading on, and of those the last
    `_RULES_NOTE_DAYS` before its newest one, or those from `since`."""
    days = {day for block in parse_blocks(text) if (day := block.heading_date())}
    if not days:
        return []

    def note(message: str) -> LintFinding:
        return LintFinding(where, 1, message, note=True)

    start = max(min(days), since or max(days) - timedelta(days=_RULES_NOTE_DAYS))
    try:
        code, shallow, error = _history(root, "rev-parse", "--is-shallow-repository")
        if code != 0 and "not a git repository" in error:
            return []
        if code == 0 and _history(root, "rev-parse", "-q", "--verify", "HEAD")[0] != 0:
            return []  # no commit yet
        code, log, _ = _history(
            root,
            "log",
            "--no-show-signature",
            "--no-merges",
            "--diff-filter=M",
            "--name-only",
            "--format=%x00%as %cs",
            "--",
            *_RULES_FILES,
        )
    except (OSError, subprocess.SubprocessError) as problem:
        return [note(f"not compared with git's history ({type(problem).__name__})")]
    if code != 0:
        return [note(f"not compared with git's history (git log ended with {code})")]
    missing: dict[date, set[str]] = {}
    for commit in log.split("\0")[1:]:
        dates, *paths = commit.split("\n")
        authored, committed = map(date.fromisoformat, dates.split())
        if authored >= start and not {authored, committed} & days:
            names = {path.rsplit("/", 1)[-1] for path in paths if path}
            missing.setdefault(authored, set()).update(names)
    notes = [
        note(
            f"a commit of {day} changed {' and '.join(sorted(missing[day]))}, and this log has "
            "no heading for that day"
        )
        for day in sorted(missing, reverse=True)
    ]
    if shallow.strip() == "true":
        notes.append(
            note(
                "a shallow clone: changes of the rules files older than it not compared"
            )
        )
    return notes


@dataclass(frozen=True)
class MetaSynthesisMarker:
    """The ledger header's `**Last meta-synthesis:**` line.

    `covered` is `None` when the line is there but states no count the reader can use.
    """

    line: int
    covered: int | None


def read_meta_synthesis_marker(text: str) -> MetaSynthesisMarker | None:
    """The first marker line outside a fence, or `None` when the file has no marker.

    A fenced one is example text -- these files document their own format -- so it is
    skipped by the same fence mask every other reader here uses.
    """
    lines = text.splitlines()
    fenced = _fence_mask(lines)
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        match = META_MARKER_RE.match(line)
        if match is None:
            continue
        count = META_COVERED_RE.search(match.group(1))
        return MetaSynthesisMarker(index + 1, int(count.group(1)) if count else None)
    return None


def _meta_synthesis_notes(text: str, where: str, terminal: int) -> list[LintFinding]:
    """The ledger-growth NOTE: zero or one finding, and never one that fails the run.

    `terminal` is the file-wide count of resolved entries. No marker means nothing has been
    synthesized yet, so it counts as 0 covered -- which stays silent below the threshold,
    so a ledger that never had a marker is not nagged until it has something to synthesize.
    A marker the reader cannot use, or one claiming more than the ledger holds, is reported
    rather than failed: either is a stale or mistyped line, not a broken ledger.
    """
    marker = read_meta_synthesis_marker(text)
    if marker is None:
        line, covered = 1, 0
        source = "no '**Last meta-synthesis:**' marker found"
    elif marker.covered is None:
        return [
            LintFinding(
                where,
                marker.line,
                "NOTE: meta-synthesis marker unreadable -- expected "
                "'**Last meta-synthesis:** <date|none> - N terminal verdicts covered'; "
                f"the ledger holds {terminal} terminal verdicts, so the due check "
                "did not run",
                note=True,
            )
        ]
    else:
        line, covered = marker.line, marker.covered
        source = "the header marker"
    if covered > terminal:
        return [
            LintFinding(
                where,
                line,
                f"NOTE: meta-synthesis marker covers {covered} terminal verdicts but the "
                f"ledger holds {terminal} -- the marker is ahead of the ledger (entries "
                "removed, or a wrong count); correct it so the due check means something",
                note=True,
            )
        ]
    if terminal - covered >= META_SYNTHESIS_DUE_AT:
        return [
            LintFinding(
                where,
                line,
                f"NOTE: meta-synthesis due -- {terminal} terminal verdicts, {covered} "
                f"covered ({source}); {terminal - covered} unsynthesized, due at "
                f"{META_SYNTHESIS_DUE_AT}. Run the meta-synthesis, then update the "
                "header marker",
                note=True,
            )
        ]
    return []


def lint_hypotheses(
    text: str, where: str, since: date | None = None
) -> list[LintFinding]:
    blocks = parse_blocks(text)
    findings = check_orphan_entries(text, where)
    findings += check_date_headings(blocks, where)
    findings += check_entry_body_integrity(blocks, where, HYPOTHESIS_REQUIRED_FIELDS)
    terminal = 0
    for block in blocks:
        heading_date = block.heading_date()
        for entry in block.entries:
            present = fields_of(entry.body)
            # The ledger's growth is a property of the whole file, not of the entries a
            # `--since` cutoff leaves in policy, so this runs before that cutoff.
            if present.get("Status", "").strip() in TERMINAL_HYPOTHESIS_STATUSES:
                terminal += 1
            # STRUCTURAL: an entry must not be filed under a heading older than its ref.
            ref_match = REF_DATE_RE.search(present.get("Changelog ref", ""))
            if ref_match is not None and heading_date is not None:
                ref_date = _parse_date(*ref_match.groups())
                if ref_date is not None and ref_date > heading_date:
                    findings.append(
                        LintFinding(
                            where,
                            entry.line,
                            f"entry ref-dated {ref_date} is misfiled under older heading "
                            f"{heading_date} (re-file under its own date heading)",
                        )
                    )
            if not _in_policy(heading_date, since):
                continue
            tag = HYP_TAG_RE.match(entry.title)
            if tag is None:
                findings.append(
                    LintFinding(
                        where,
                        entry.line,
                        f"entry '{entry.title[:60]}' has no '[TYPE]' tag",
                    )
                )
            elif tag.group(1) not in CHANGELOG_TYPES:
                findings.append(
                    LintFinding(
                        where,
                        entry.line,
                        f"type tag '[{tag.group(1)}]' is not one of the "
                        f"{len(CHANGELOG_TYPES)} in the locked taxonomy",
                    )
                )
            for field in HYPOTHESIS_REQUIRED_FIELDS:
                if field not in present:
                    findings.append(
                        LintFinding(
                            where, entry.line, f"entry missing required field '{field}'"
                        )
                    )
            category = present.get("Category", "").strip()
            if category:
                if "/" in category or "," in category:
                    findings.append(
                        LintFinding(
                            where,
                            entry.line,
                            f"compound category '{category}' -- exactly ONE primary "
                            "category; put the secondary angle in prose",
                        )
                    )
                elif category not in HYPOTHESIS_CATEGORIES:
                    hint = CATEGORY_SYNONYMS.get(category)
                    suffix = f" (use '{hint}')" if hint else ""
                    findings.append(
                        LintFinding(
                            where,
                            entry.line,
                            f"category '{category}' is not one of the closed "
                            f"{len(HYPOTHESIS_CATEGORIES)}{suffix}",
                        )
                    )
            status = present.get("Status", "").strip()
            if status and status not in HYPOTHESIS_STATUSES:
                findings.append(
                    LintFinding(
                        where,
                        entry.line,
                        f"status '{status[:40]}' is not exactly one of "
                        f"{list(HYPOTHESIS_STATUSES)}; partial evidence belongs in a "
                        "'Validation notes:' sub-field with Status staying PENDING",
                    )
                )
    return findings + _meta_synthesis_notes(text, where, terminal)


# The host's session-id shape: a UUID whose third group opens with a version digit and whose
# fourth opens with a variant digit. A commit id, a date and a UUID-like token with other digits
# in those two places are not that shape and draw nothing. The payload scan of the test suite
# holds the same pattern for shipped files, and a test fails when the two differ.
SESSION_ID_SHAPE_RE = re.compile(
    r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b"
)


def check_session_id_notes(blocks: Sequence[Block], where: str) -> list[LintFinding]:
    """One note per entry whose title or body holds a token shaped like a host session id.

    An intake entry is written for readers who never saw the session, and a session id names one
    machine's session and means nothing to them. Report-only: a note is printed and never fails
    the run, it changes no other finding, and it does not repeat the token it found.
    """
    return [
        LintFinding(
            where,
            entry.line,
            "NOTE: entry holds a token shaped like a host session id; generalise the entry "
            "before it is shared (reported, never a failure)",
            note=True,
        )
        for block in blocks
        for entry in block.entries
        if any(SESSION_ID_SHAPE_RE.search(line) for line in (entry.title, *entry.body))
    ]


# An id-shaped token in an Entity item: `LAK-`, one letter, digits, standing alone, with no word
# character or hyphen on either side (so `old-LAK-S999` and `LAK-S001-foo` are names, not ids).
# Any letter and either case count, so a mistyped id is reported and not taken for a skill's name.
# A search, not a full match: an id with text around it (`LAK-S999 (the cause)`, `[LAK-S999]`) is
# still an id the entry names.
ENTITY_ID_TOKEN_RE = re.compile(r"(?i)(?<![\w-])lak-[a-z][0-9]+(?![\w-])")
ENTITY_TOOL_PREFIX = "cc:"


def _registry_ids(registry: Registry) -> frozenset[str]:
    """The id of every registry row: live skills, live subcommands and retired rows."""
    return frozenset(
        row.id for row in (*registry.skills, *registry.commands, *registry.retired)
    )


def entity_values(body: tuple[str, ...]) -> list[str]:
    """The value of every `Entity` field line in an entry body, in order, fenced lines left out.

    `fields_of` keeps only the first value of a field and does not skip a fenced example, so a
    double append would hide its second `Entity` line and a fenced `- **Entity**:` example in a
    Finding would be read as the entry's own. The mask is the one `check_entry_body_integrity`
    reads the same body with.
    """
    fenced = _fence_mask(body)
    values: list[str] = []
    for line, inside in zip(body, fenced, strict=True):
        match = None if inside else FIELD_RE.match(line.strip())
        if match is not None and match.group(1).rstrip(":") == "Entity":
            values.append(match.group(2))
    return values


def _entity_problems(values: Sequence[str], known_ids: frozenset[str]) -> list[str]:
    """What is wrong with the Entity values of one entry, once each, in the order met.

    A value is a comma-separated list. Only these are problems: an empty value or an empty item,
    a `cc:` with no tool after it, an id-shaped token that no registry row holds, and one written
    in other case than the registry writes it. A name, an alias, a retired name, `none` and
    `cc:<Tool>` are all fine, and so is a bare name the registry does not list: such a skill is
    written by its name.
    """
    problems: list[str] = []
    for value in values:
        if not value.strip().strip("`").strip():
            problems.append("value is empty")
            continue
        for raw in value.split(","):
            item = raw.strip().strip("`").strip()
            tokens = ENTITY_ID_TOKEN_RE.findall(item)
            if not item:
                problems.append("list has an empty item between commas")
            elif item.lower() == ENTITY_TOOL_PREFIX:
                problems.append(f"item '{item}' names no tool, write 'cc:<Tool>'")
            for token in tokens:
                if token in known_ids:
                    continue
                if token.upper() in known_ids:
                    problems.append(
                        f"id '{token}' is not written as the registry id {token.upper()}"
                    )
                else:
                    problems.append(
                        f"id '{token}' is shaped like a kit id but no registry row holds it"
                    )
    return list(dict.fromkeys(problems))


def _registry_unreadable_reason(error: OSError | ValueError) -> str:
    """A short reason, with no path in it: `str()` of an OSError names the file by its absolute
    path, and lint output is pasted where an absolute path means one machine."""
    reason = type(error).__name__
    first_line = str(error).partition("\n")[0] if isinstance(error, ValueError) else ""
    return f"{reason}: {first_line[:80]}" if first_line else reason


def check_entity_notes(
    entries: Sequence[tuple[Entry, Sequence[str]]],
    where: str,
    registry: Registry | None,
) -> list[LintFinding]:
    """One note per entry per distinct problem in its `Entity` values, never a failure.

    `entries` pairs each entry with the values of all its unfenced `Entity` lines. A `registry` of
    `None` is read from the shipped manifest, and only when some entry has an Entity value to
    check; when it cannot be read there is ONE note saying the check did not run, and nothing
    else about Entity. A retired id is a known id.
    """
    if not entries:
        return []
    if registry is None:
        try:
            registry = load_manifest().registry
        except (ManifestError, OSError, ValueError) as error:
            return [
                LintFinding(
                    where,
                    entries[0][0].line,
                    "NOTE: Entity check did not run, registry unreadable "
                    f"({_registry_unreadable_reason(error)}); every Entity value in this "
                    "buffer is unchecked (reported, never a failure)",
                    note=True,
                )
            ]
    known_ids = _registry_ids(registry)
    return [
        LintFinding(
            where,
            entry.line,
            f"NOTE: entry '{entry.title[:60]}' Entity {problem} (reported, never a failure)",
            note=True,
        )
        for entry, values in entries
        for problem in _entity_problems(values, known_ids)
    ]


def lint_learnings(
    text: str,
    where: str,
    since: date | None = None,
    registry: Registry | None = None,
) -> list[LintFinding]:
    """Lint the intake buffer. Sections are topic names here, not dates.

    The optional `Entity` field is checked against `registry`, the shipped one when `None`, and
    reported as notes only: it adds no finding and changes no verdict.
    """
    blocks = parse_blocks(text)
    entities: list[tuple[Entry, list[str]]] = []
    findings = check_orphan_entries(text, where)
    findings += check_entry_body_integrity(blocks, where, LEARNINGS_REQUIRED_FIELDS)
    for block in blocks:
        canonical = block.heading in LEARNINGS_SECTIONS
        if not canonical:
            findings.append(
                LintFinding(
                    where,
                    block.line,
                    f"non-canonical section '## {block.heading}' tolerated until drained",
                    note=True,
                )
            )
        for entry in block.entries:
            title_match = LEARNING_TITLE_RE.match(entry.title)
            entry_date = _parse_date(*title_match.groups()[:3]) if title_match else None
            present = fields_of(entry.body)
            slug = present.get("Category", "").strip().strip("`")
            # STRUCTURAL: inside a canonical section the slug must match that section.
            if (
                canonical
                and slug
                and slug in LEARNINGS_SECTIONS.values()
                and slug != LEARNINGS_SECTIONS[block.heading]
            ):
                findings.append(
                    LintFinding(
                        where,
                        entry.line,
                        f"entry slug '{slug}' does not match its section "
                        f"'## {block.heading}' (expected "
                        f"'{LEARNINGS_SECTIONS[block.heading]}')",
                    )
                )
            if not _in_policy(entry_date, since):
                continue
            if values := entity_values(entry.body):
                entities.append((entry, values))
            if title_match is None:
                findings.append(
                    LintFinding(
                        where,
                        entry.line,
                        f"entry title '{entry.title[:60]}' is not '[YYYY-MM-DD] title'",
                    )
                )
            for field in LEARNINGS_REQUIRED_FIELDS:
                if field not in present:
                    findings.append(
                        LintFinding(
                            where, entry.line, f"entry missing required field '{field}'"
                        )
                    )
            if slug and slug not in LEARNINGS_SECTIONS.values():
                # The count is derived, never spelled out: a literal here is what breaks
                # the day a seventh category is added.
                findings.append(
                    LintFinding(
                        where,
                        entry.line,
                        f"category slug '{slug}' is not one of the canonical "
                        f"{len(LEARNINGS_SECTIONS)}",
                    )
                )
    return (
        findings
        + check_entity_notes(entities, where, registry)
        + check_session_id_notes(blocks, where)
    )


# --- the learnings store ------------------------------------------------------------------
#
# Lessons live in a store of one file per task, `.ai/learnings/<slug>.md`, beside the legacy
# buffer, `.ai/learnings.md`, which only drains now. Every reader lists the same files in one
# order: the legacy buffer when present, then every top-level `*.md` of the folder but
# `README.md`, sorted by name (so `<slug>--2.md` comes before `<slug>.md`: `-` sorts before
# `.`). An entry is a `### [` heading outside a fenced block. The hooks and the consolidator's
# scripts run outside this package and keep their own copy of that listing, and a test holds
# them all to one count. Each file is linted with the buffer's rules; the rules below the
# reader are the store's own, and each is a NOTE, because a new check is report-only first.

LEARNINGS_STORE_DIR = ".ai/learnings"
LEARNINGS_STORE_README = "README.md"
LEARNING_ENTRY_PREFIX = "### ["
LEARNINGS_PATH_MAX = 100
LEARNINGS_PARTS = range(2, 10)
LEARNINGS_SUFFIX = ".md"
LEARNINGS_PART_SEPARATOR = "--"
REPEATS_FIELD = "Repeats"
# A name that opens with a date is a session's with no task, `<YYYY-MM-DD>-<topic>`. A task's
# slug holds no date (AGENTS.md), so a dated name is always read as this form.
_DATED_NAME_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})(?:-|$)")
# A date as three of a slug's words, anywhere in it: `learnings-file --task` refuses it.
_SLUG_DATE_RE = re.compile(r"(?:^|-)[0-9]{4}-[0-9]{2}-[0-9]{2}(?:-|$)")
# An entry title's leading date and the whitespace after it: what learning-consolidator's table
# script, `buffer_table.py`, cuts from a title to key the entry. Anchored at the title's start,
# so a title of many `[` is read in linear time.
_TITLE_KEY_DATE_RE = re.compile(r"^\[\d{4}-\d{2}-\d{2}\]\s*")
# A line that tells a session to append to the legacy buffer: it names the file and holds a word
# of the `append` family. One detector, for the lint's note on a project's AGENTS.md and for the
# test that no shipped file still says it, so the two cannot disagree.
_LEGACY_BUFFER_MENTION_RE = re.compile(r"(?<![\w.-])\.ai/learnings\.md(?![\w-])")
_APPEND_WORD_RE = re.compile(r"\bappend(?:s|ed|ing)?\b", re.IGNORECASE)


def newline_lines(text: str) -> list[str]:
    """`text` split on the newline alone, a carriage return dropped from each line.

    These are the lines git and an editor number. `str.splitlines` also breaks on a form feed,
    a vertical tab and Unicode separators, which would shift every line number after one.
    """
    return [line.removesuffix("\r") for line in text.split("\n")]


def learning_entries(text: str) -> list[tuple[int, str]]:
    """Each entry of a learnings file as `(line, title)`: a `### [` heading outside a fence.

    A fenced example of the format, a `### ` heading without `[`, and a deeper or an indented
    heading are not entries. Only the listing and the counting read this; the
    lint still parses every `### ` heading and reports one whose title is not
    `[YYYY-MM-DD] title`. Read with `startswith`, which a heading of many spaces cannot slow.
    """
    lines = newline_lines(text)
    fenced = fence_mask(lines)
    return [
        (index + 1, line[len("### ") :])
        for index, line in enumerate(lines)
        if not fenced[index] and line.startswith(LEARNING_ENTRY_PREFIX)
    ]


@dataclass(frozen=True)
class LearningsStore:
    """One reading of a project's learnings store, in the order every reader lists it.

    `found` is False only when nothing stands at the legacy buffer's path nor at the folder's:
    the store is then not found, never empty. `texts` holds each file read, as `(path, text)`.
    `unreadable` holds each part that could not be read, as `(path, why)`, in the same order: a
    file whose opening raises an `OSError` (a folder where a file is expected does), and the
    folder when it cannot be listed or is not a folder (a store that cannot be read, never no
    store). A path that cannot even be looked at is such a part, never a missing one: under a file
    standing at `.ai` both paths raise `NotADirectoryError`, so both are named, and so they are when
    `.ai` is a link that points nowhere (`in_a_dead_link`). `nested` names every `*.md` below the
    folder's top level, which no reader lists. Every path is relative to the project root.
    """

    found: bool
    texts: tuple[tuple[str, str], ...]
    unreadable: tuple[tuple[str, str], ...]
    nested: tuple[str, ...]


def _store_names(
    folder: Path, blocked: str | None
) -> tuple[list[str], tuple[str, str] | None]:
    """The store files' names at the folder's top level, sorted, or why the folder cannot be
    read: `blocked` when its path cannot be looked at (`_standing`), as a listing that failed.
    A folder named `*.md` is listed: reading it is what fails."""
    if blocked is not None:
        return [], (f"{LEARNINGS_STORE_DIR}/", blocked)
    if not folder.is_dir():
        return [], (LEARNINGS_STORE_DIR, "not a folder")
    try:
        with os.scandir(folder) as found:
            names = [entry.name for entry in found]
    except OSError as error:
        return [], (f"{LEARNINGS_STORE_DIR}/", type(error).__name__)
    return sorted(
        name
        for name in names
        if name.endswith(LEARNINGS_SUFFIX) and name != LEARNINGS_STORE_README
    ), None


def _nested_store_files(folder: Path) -> tuple[str, ...]:
    """Every `*.md` below the folder's top level, a subfolder's README among them, sorted by
    path, whatever order the file system lists a folder in. A subfolder that cannot be listed is
    passed over: what this finds is only ever noted."""
    found: list[str] = []
    walk = os.walk(folder)
    next(walk, None)  # the top level holds the store files themselves
    for directory, _, files in walk:
        for name in files:
            if name.endswith(LEARNINGS_SUFFIX):
                relative = Path(directory, name).relative_to(folder).as_posix()
                found.append(f"{LEARNINGS_STORE_DIR}/{relative}")
    return tuple(sorted(found))


def _standing(path: Path) -> tuple[bool, str | None]:
    """Whether anything stands at `path`, a link that points nowhere included, and why it
    cannot be looked at when it cannot. Only a missing path is nothing: any other `OSError`,
    the `NotADirectoryError` of a path under a file among them, is something that cannot be
    read, never nothing. `Path.exists` would answer False for both."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False, None
    except OSError as error:
        return True, type(error).__name__
    return True, None


def in_a_dead_link(path: Path) -> bool:
    """Whether the folder of `path`, a missing file, is a link that points nowhere: what the project
    keeps there cannot be seen, which is not the same as missing."""
    return path.parent.is_symlink() and not os.path.exists(path.parent)


def read_learnings_store(root: Path) -> LearningsStore:
    """Read the learnings store of the project at `root`: the one listing every reader shares."""
    legacy = target_path("learnings", root)
    folder = root.joinpath(*LEARNINGS_STORE_DIR.split("/"))
    listed: list[tuple[str, Path]] = []
    unreadable: list[tuple[str, str]] = []
    texts: list[tuple[str, str]] = []
    # A legacy buffer that cannot be looked at is listed, and reading it fails the same way.
    legacy_there, _ = _standing(legacy)
    folder_there, folder_blocked = _standing(folder)
    if not legacy_there and in_a_dead_link(legacy):  # the folder `.ai`, of both
        legacy_there = folder_there = True
        folder_blocked = FileNotFoundError.__name__
    nested: tuple[str, ...] = ()
    if legacy_there:
        listed.append((_FILE_TARGETS["learnings"], legacy))
    for where, path in listed:
        try:
            texts.append((where, read_text(path)))
        except OSError as error:
            unreadable.append((where, type(error).__name__))
    if folder_there:
        names, problem = _store_names(folder, folder_blocked)
        if problem is not None:
            unreadable.append(problem)
        for name in names:
            where = f"{LEARNINGS_STORE_DIR}/{name}"
            try:
                texts.append((where, read_text(folder / name)))
            except OSError as error:
                unreadable.append((where, type(error).__name__))
        nested = _nested_store_files(folder) if problem is None else ()
    return LearningsStore(
        legacy_there or folder_there, tuple(texts), tuple(unreadable), nested
    )


def learnings_stem_problem(stem: str) -> str | None:
    """What is wrong with a store file's name without its part suffix, or None: the rule
    `learnings_file_name_problems` applies, and the one `learnings-file` holds its stem to."""
    dated = _DATED_NAME_RE.match(stem)
    if dated is not None:
        if _parse_date(*dated.groups()) is None:
            return f"the date {stem[:10]} in its name does not exist"
        topic = stem[dated.end() :]
        if _task_slug_is_valid(topic):
            return None
        return (
            f"the topic '{topic[:60]}' after its date is not a slug: 2 to 5 lowercase words "
            "or numbers joined by hyphens, at most 40 characters"
        )
    if _task_slug_is_valid(stem):
        return None
    return (
        f"'{stem[:60]}' is not a task slug (2 to 5 lowercase words or numbers joined by "
        "hyphens, at most 40 characters): name the file <slug>.md, <slug>--<2 to 9>.md, "
        "or <YYYY-MM-DD>-<topic>.md for a session with no task"
    )


def learnings_task_slug_problem(slug: str) -> str | None:
    """What is wrong with a task's slug as `learnings-file --task` takes it, or None.

    The store's name rule reads a name that opens with a date as a session's
    `<YYYY-MM-DD>-<topic>`, and a slug holds no date (AGENTS.md), so a slug that holds one as
    three of its words, at its start or inside it, is refused: its file would be a dated
    topic's, or a slug that goes stale.
    """
    if _SLUG_DATE_RE.search(slug) is not None:
        return (
            "a slug holds no date; a session with no task gives its topic with --topic, "
            "and its file is named for the day"
        )
    return learnings_stem_problem(slug)


def learnings_file_name_problems(relative: str) -> list[str]:
    """What is wrong with the name of the store file at `relative`, its path from the project
    root; empty when nothing is.

    A store file is `<slug>.md` for a task, `<YYYY-MM-DD>-<topic>.md` for a session with none,
    the date a real one, each with an optional part suffix `--2` to `--9`; the slug and the
    topic are 2 to 5 lowercase words or numbers joined by hyphens, at most 40 characters, as
    AGENTS.md defines a slug. The path is at most 100 characters. `learnings-file` makes only
    names this accepts.
    """
    problems: list[str] = []
    if len(relative) > LEARNINGS_PATH_MAX:
        problems.append(
            f"its path is {len(relative)} characters, more than the {LEARNINGS_PATH_MAX} "
            "characters a store file's path may hold"
        )
    stem = relative.rsplit("/", 1)[-1].removesuffix(LEARNINGS_SUFFIX)
    base, separator, part = stem.rpartition(LEARNINGS_PART_SEPARATOR)
    if not separator:
        base = stem
    elif part not in {str(number) for number in LEARNINGS_PARTS}:
        problems.append(f"its part suffix '--{part[:12]}' is not 2 to 9")
    stem_problem = learnings_stem_problem(base)
    if stem_problem is not None:
        problems.append(stem_problem)
    return problems


def legacy_buffer_append_lines(text: str) -> list[int]:
    """The 1-based lines of `text` that send a session's lessons to the legacy buffer.

    Such a line names the legacy buffer's path and holds a word of the `append` family; a line
    that names the path and asks for no append, as one that says the buffer is read, is not
    one. The kit's own lines that name the path keep the two apart, so this finds none in them.
    """
    return [
        number
        for number, line in enumerate(newline_lines(text), start=1)
        if _LEGACY_BUFFER_MENTION_RE.search(line) and _APPEND_WORD_RE.search(line)
    ]


def _collapsed(title: str) -> str:
    return " ".join(title.split())


def _undated_title(title: str) -> str:
    """`title` as the drain's table keys it: its leading `[YYYY-MM-DD]` and the whitespace after
    it cut, its whitespace collapsed. Only a date is cut: a bracket that holds none stays part
    of the title, as it does in the table's key. Never cut by a pattern searched along the
    title: `\\[[^\\]]*\\]` takes time in the square of a title of many `[` and no `]`.
    """
    return _collapsed(_TITLE_KEY_DATE_RE.sub("", title, count=1))


def _duplicate_title_notes(text: str, where: str) -> list[LintFinding]:
    """A note for a title two or more entries of one file share, their dates the same or not:
    the drain's table keys an entry by `<path>: <title>`, the title without its date, and
    refuses a duplicate key. The same title in two files is no finding."""
    lines_by_title: dict[str, list[int]] = {}
    for line, title in learning_entries(text):
        lines_by_title.setdefault(_undated_title(title), []).append(line)
    notes: list[LintFinding] = []
    for title, lines in lines_by_title.items():
        if len(lines) < 2:
            continue
        shown = ", ".join(str(line) for line in lines[:-1]) + f" and {lines[-1]}"
        notes.append(
            LintFinding(
                where,
                lines[1],
                f"the same title is on {len(lines)} entries of this file, at lines {shown}: "
                f"'{title[:80]}'; a title is an entry's key when the store is drained, so "
                "give each entry its own",
                note=True,
            )
        )
    return notes


def _repeats_fields(text: str) -> list[tuple[int, str]]:
    """Each `Repeats` field of a file's entries as `(the entry's line, the field's value)`."""
    lines = newline_lines(text)
    fenced = fence_mask(lines)
    entry: int | None = None
    found: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        if line.startswith(LEARNING_ENTRY_PREFIX):
            entry = index + 1
        elif line.startswith(("## ", "### ")):
            entry = None
        elif entry is not None and f"**{REPEATS_FIELD}" in line:
            match = FIELD_RE.match(line.strip())
            if match is not None and match.group(1).rstrip(":") == REPEATS_FIELD:
                found.append((entry, match.group(2)))
    return found


def _repeats_target(value: str) -> tuple[str, str] | None:
    """The `<file>: <title>` a `Repeats` value names, the file as a path from the project root
    and the title with its whitespace collapsed; None when the value has no `: `."""
    text = value.strip()
    if len(text) > 1 and text.startswith("`") and text.endswith("`"):
        text = text[1:-1]
    path, separator, title = text.partition(": ")
    if not separator:
        return None
    path = path.strip().strip("`").replace("\\", "/").removeprefix("./")
    return path, _collapsed(title)


def _repeats_notes(store: LearningsStore) -> list[LintFinding]:
    """A note for a `Repeats` field that names no entry of the store: a file the store does not
    list, or a title that file does not hold. The title may be written with or without its date
    bracket. A field that names a file the run could not read is not judged."""
    titles: dict[str, set[str]] = {}
    for where, text in store.texts:
        held: set[str] = set()
        for _, title in learning_entries(text):
            full = _collapsed(title)
            held.add(full)
            held.add(_undated_title(full))
        titles[where] = held
    unread = {where for where, _ in store.unreadable}
    notes: list[LintFinding] = []
    for where, text in store.texts:
        for line, value in _repeats_fields(text):
            target = _repeats_target(value)
            if target is not None and target[0] in unread:
                continue
            if target is not None and target[1] in titles.get(target[0], set()):
                continue
            notes.append(
                LintFinding(
                    where,
                    line,
                    f"its '{REPEATS_FIELD}' field names no entry of the store "
                    f"('{value.strip()[:100]}'); write it as `<file>: <title>`, the file "
                    "a store file or the legacy buffer and the title one of its entries",
                    note=True,
                )
            )
    return notes


def _agents_md_notes(root: Path) -> list[LintFinding]:
    """A note for each line of the project's AGENTS.md that tells sessions to append to the
    legacy buffer, which no session writes to now. No AGENTS.md is no note."""
    try:
        text = read_text(root / "AGENTS.md")
    except FileNotFoundError:
        return []
    except OSError as error:
        return [
            LintFinding(
                "AGENTS.md",
                1,
                f"AGENTS.md cannot be read ({type(error).__name__}), so it is not checked "
                "for a line that still sends lessons to .ai/learnings.md",
                note=True,
            )
        ]
    return [
        LintFinding(
            "AGENTS.md",
            line,
            "still sends lessons to .ai/learnings.md, which only drains now: a lesson goes "
            "to the store, into the file under .ai/learnings/ that `learnings-file` picks",
            note=True,
        )
        for line in legacy_buffer_append_lines(text)
    ]


def _store_readme_notes(root: Path) -> list[LintFinding]:
    """A note for each `### [` heading outside a fence in the store's `README.md`: no reader
    lists the README, so a lesson written there is never counted, drained or linted. The README
    is found by its exact name among the folder's names, so a case-insensitive file system
    cannot hand over a store file named `readme.md` in its place. A README that cannot be read,
    or a folder that cannot be listed, gives no note: the README holds no lesson any reader
    counts, so nothing goes unmeasured."""
    folder = root.joinpath(*LEARNINGS_STORE_DIR.split("/"))
    where = f"{LEARNINGS_STORE_DIR}/{LEARNINGS_STORE_README}"
    try:
        if LEARNINGS_STORE_README not in os.listdir(folder):
            return []
        text = read_text(folder / LEARNINGS_STORE_README)
    except OSError:
        return []
    return [
        LintFinding(
            where,
            line,
            f"a lesson in the store's {LEARNINGS_STORE_README} is no entry: no reader lists "
            "the README, so it is never counted, drained or linted; move it to a store file "
            f"under {LEARNINGS_STORE_DIR}/, or fence it when it is an example",
            note=True,
        )
        for line, _ in learning_entries(text)
    ]


def lint_learnings_store(
    store: LearningsStore,
    root: Path,
    since: date | None = None,
    only: str | None = None,
) -> list[LintFinding]:
    """Lint every file of the store that could be read, each named on its own findings, and add
    the store's notes: a store file's name, a title twice in one file, a `Repeats` field that
    names no entry, a `*.md` below the top level, a `### [` heading outside a fence in the
    store's README, and an AGENTS.md line that still sends lessons to the legacy buffer. A part
    that could not be read is the caller's to report. With `only`, a path as the store lists it, the
    findings and notes of that file alone; its `Repeats` fields are looked up in the whole store."""
    findings: list[LintFinding] = []
    for where, text in store.texts:
        if only not in (None, where):
            continue
        if where != _FILE_TARGETS["learnings"]:
            findings += [
                LintFinding(where, 1, f"store file name: {problem}", note=True)
                for problem in learnings_file_name_problems(where)
            ]
        findings += lint_learnings(text, where, since)
        findings += _duplicate_title_notes(text, where)
    findings += [note for note in _repeats_notes(store) if only in (None, note.where)]
    if only is not None:
        return findings
    findings += [
        LintFinding(
            where,
            1,
            "a *.md below the store's top level is no store file: no reader lists it, so its "
            f"lessons are never linted, counted or drained; move it to {LEARNINGS_STORE_DIR}/",
            note=True,
        )
        for where in store.nested
    ]
    return findings + _store_readme_notes(root) + _agents_md_notes(root)


# --- hand-offs ----------------------------------------------------------------------------
#
# Unlike the other three targets this is a DIRECTORY, and it is normally gitignored:
# hand-offs are deliberately local. That is exactly why the contract exists -- an untracked
# note must be a POINTER to git, never the only copy of a fact.

BACKTICK_RE = re.compile(r"`([^`]+)`")
# A git-resolvable anchor: a SHA-ish hex run, or anything path- or branch-shaped.
GIT_ANCHOR_RE = re.compile(r"^(?:[0-9a-f]{7,40}|[^\s`]*/[^\s`]*)$")
BRACE_EXPANSION_RE = re.compile(r"[{}]")
PATH_LINE_SUFFIX_RE = re.compile(r":\d+$")
SECTION_RE = re.compile(r"^## (.+)$")


def blank_html_comments(text: str) -> str:
    """The text with every HTML comment blanked and its newlines kept, so line numbers stay true.

    A comment runs from `<!--` to the first `-->` that starts after it, so `<!-->` is not one and
    `<!---->` is; an opener with no closer after it is left as text. That is what the pattern
    `<!--.*?-->` with DOTALL reads, but the pattern scans to the end of the text again for every
    opener after the last closer, so its time grew with the square of such openers. This scan
    passes each character a bounded number of times: once no closer follows an opener, none
    follows a later one either, and the rest is kept as it is.
    """
    parts: list[str] = []
    position = 0
    while True:
        opener = text.find("<!--", position)
        if opener == -1:
            break
        closer = text.find("-->", opener + 4)
        if closer == -1:
            break
        parts.append(text[position:opener])
        parts.append("\n" * text.count("\n", opener, closer))
        position = closer + 3
    parts.append(text[position:])
    return "".join(parts)


def _handoff_sections(text: str) -> tuple[dict[str, list[tuple[int, str]]], list[str]]:
    """`({section: [(lineno, line)]}, duplicate section names)`.

    HTML comments are blanked -- they hold deliberately-bad teaching examples -- but their
    newlines are kept so reported line numbers stay true. Duplicates are returned rather
    than silently overwritten: a second `## Status` would otherwise hide the first from
    every check, the same defect `check_entry_body_integrity` catches elsewhere.
    """
    text = blank_html_comments(text)
    sections: dict[str, list[tuple[int, str]]] = {}
    duplicates: list[str] = []
    current: str | None = None
    lines = text.splitlines()
    fenced = _fence_mask(lines)
    for index, line in enumerate(lines):
        lineno = index + 1
        if fenced[index]:
            # A fenced `## Status` example must not become a phantom (or duplicate)
            # section, but it is still body text of the section it sits in.
            if current is not None and current in sections:
                sections[current].append((lineno, line))
            continue
        match = SECTION_RE.match(line)
        if match is not None:
            heading: str = match.group(1).strip()
            current = heading
            if heading in sections:
                duplicates.append(heading)
            else:
                sections[heading] = []
        elif current is not None and current in sections:
            sections[current].append((lineno, line))
    return sections, duplicates


# A citation of lines of a file has ONE grammar. `cite-check` scans a document's claims with
# it and the anchor probe below reads an anchor through it, so the two cannot disagree about
# what a citation is: a caller takes its citations from `scan_citations` or `read_citation`
# and writes no pattern of its own.


class CitationForm(Enum):
    """The nine shapes a citation is written in. Each value is the form's name.

    `PLAIN`: PATH `:` LINES, as `docs/a.md:3` and `docs/a.md:2-10`.
    `COMMIT_PINNED`: HEX `:` PATH `:` LINES.
    `WORKING_TREE`: `wt:` PATH `:` LINES.
    `PINNED_URL`: `https://github.com/` OWNER `/` REPO `/blob/` HEX `/` PATH `#L` N, with
    `-L` M after it for a range. A column after a line (`#L3C5-L4C2`) is no part of the lines, and
    neither is `?plain=1` before the `#`, which GitHub writes in a link to lines of a Markdown file.
    `MOVING_REF`: REF `:` PATH `:` LINES whose REF is neither HEX nor `wt`, or a GitHub
    `/blob/` URL of lines whose ref is not HEX. Either names lines that change when the ref
    moves.
    `BARE_LINE`: `:` LINES with no path before it.
    `OTHER_LINE_URL`: any other `http` or `https` URL that ends `#L` N, and an SSH remote that
    ends `:` LINES (`deploy@box:docs/a.md:99`): another host's line.
    `SYMBOL_ANCHOR`: PATH `:` NAME.
    `IN_EMPHASIS`: any other form directly inside underscores (`_docs/a.md:3_`), of which only the
    text is carried.

    HEX is 7 to 40 lowercase hexadecimal digits, or exactly 64, the full id of a commit in a
    repository that hashes with SHA-256. LINES is N or N, a dash and M in decimal,
    the dash a hyphen or the en dash, em dash or minus sign a word processor sets in its place.
    PATH is segments of letters, digits, `_`, `.`, `-`, `@` and `+` joined by `/` or by `\\` as
    Windows writes a path, the last ending in an extension, and it may start from a root, a share
    or a drive (`/x.md`, `\\\\host\\share\\x.md`, `C:/x.md`): a path written with backslashes is one
    path. A token that starts with `@` is an editor mention and is read without it
    (`@docs/a.md:3` is `docs/a.md:3`); an `@` inside a path or after a pin stays in it. REF is
    segments of the same letters without `@` and `+`, joined by `/` or by `\\`, then any
    revision suffixes git writes: `^` or `~` with a number or none, `@{...}` and `^{...}`
    (`HEAD^`, `HEAD~2`, `HEAD@{1}`, `main^{commit}`). A REF with a suffix is never HEX, so
    `abc1234^` is a ref that moves. NAME is an identifier.
    """

    PLAIN = "plain"
    COMMIT_PINNED = "commit-pinned"
    WORKING_TREE = "working-tree"
    PINNED_URL = "pinned URL"
    MOVING_REF = "moving ref"
    BARE_LINE = "bare line"
    OTHER_LINE_URL = "other line URL"
    SYMBOL_ANCHOR = "symbol anchor"
    IN_EMPHASIS = "in underscore emphasis"


@dataclass(frozen=True)
class Citation:
    """One citation as written: its form, its text, where it sits, and its parts.

    `start` and `end` place `text` in the scanned text, as `re.Match.span` would. A part the
    form does not carry is `None`, and `IN_EMPHASIS` carries none. `path` is carried by every other
    form but a bare line and another host's URL. `first_line` and `last_line` are carried by every
    other form but a symbol anchor, are equal for one line, and are as written: whether the file has
    those lines is never the grammar's question. `commit` is carried by the two pinned forms and `ref` by a moving ref;
    `owner` and `repo` by a GitHub URL, pinned or moving; `name` by a symbol anchor. In a
    moving URL `ref` is the first segment after `/blob/` and `path` the rest, a guess: a
    branch name that holds a `/` cannot be told from a folder.
    """

    form: CitationForm
    text: str
    start: int
    end: int
    path: str | None = None
    first_line: int | None = None
    last_line: int | None = None
    commit: str | None = None
    ref: str | None = None
    owner: str | None = None
    repo: str | None = None
    name: str | None = None


# `\w` is a letter or a digit of any script, or `_`, so a path may hold either; HEX and LINES
# are ASCII.
_HEX = r"(?:[0-9a-f]{7,40}|[0-9a-f]{64})"
# Python refuses to convert a digit run past its limit, and a document's text must never raise
# here: 18 digits keeps every line number inside 64 bits, and a longer run is not a citation.
_LINE = r"[0-9]{1,18}"
# The dash of a range: a hyphen, or what a word processor, a rendered page or a copied table sets
# in its place, an en dash, an em dash or a minus sign. A citation's text keeps the one written.
# A number written with a thousands separator (`1,234`) is not one number here: `1` is the line
# and the comma ends the citation, a limit `--help` and every task file state.
_RANGE_DASH = r"[-\u2013\u2014\u2212]"
_LINES = rf"{_LINE}(?:{_RANGE_DASH}{_LINE})?"
# The column GitHub writes after a line for a selection inside it. A run checks lines, not columns.
_COLUMN = rf"(?:C{_LINE})?"
_SEGMENT = r"[\w.@+-]+"
# An extension is a `.`, a letter, then up to nine letters or digits. No list of extensions is
# kept, which is why `Makefile:12` is no citation and `example.com:443` is one.
_EXTENSION = r"\.[^\W\d_][^\W_]{0,9}"
# Segments are joined by `/`, or by `\` as Windows writes a path: a run of backslashes is one
# joiner, so a path whose backslashes are doubled (`C:\\x\\a.md`, as Markdown source spells one)
# is still ONE path. Read with `/` alone, `C:\x\a.md:3` was a citation of `a.md:3` only, a plain
# one relative to the project root, and a path outside the project read as a file inside it.
_JOINER = r"(?:/|\\+)"
_RELATIVE_PATH = rf"(?:{_SEGMENT}{_JOINER})*[\w.@+-]*{_EXTENSION}"
# A path from a root or a drive (`/x.md`, `\x.md`, `\\host\share\x.md`, `C:/x.md`, `C:\x.md`)
# parses, so that whoever resolves it can refuse it by name; left unparsed, its tail would read
# as a relative path.
_PATH = rf"(?:[A-Za-z]:{_JOINER}|/|\\+)?{_RELATIVE_PATH}"
_REF_NAME = r"[\w.-]+"
# What git writes after a name to name another commit: `^` and `~`, each with a number or none
# (`HEAD^`, `HEAD~2`), and `@{...}` and `^{...}` (`HEAD@{1}`, `main@{yesterday}`, `main^{commit}`,
# `v1.0^{}`). The braces hold no space: a revision written with one (`HEAD@{2 days ago}`) is not
# read.
_REV_SUFFIX = r"(?:[\^@]\{[\w.+/-]*\}|[\^~][0-9]*)"
# At most this many follow a name. In `HEAD~1~1~1...:` a ref can start at each `1` and run along
# the chain to its end, so the scan of a chain of n suffixes was quadratic; with a bound each start
# costs at most this many steps, whatever starts there. No one writes a revision of 17 suffixes, and
# one that long still reads as a ref that moves, from the first `1` that has 16 after it.
_MAX_REV_SUFFIXES = 16
# Names joined as a PATH's segments are, by `/` or by backslashes, then the suffixes, and the first
# name may follow backslashes. A pin that cannot be read here is not dropped: the tail after its
# colon would read as a plain citation of the working tree, which a file there lets pass.
_REF = rf"\\*{_REF_NAME}(?:{_JOINER}{_REF_NAME})*(?:{_REV_SUFFIX}){{0,{_MAX_REV_SUFFIXES}}}"
_NAME = r"[^\W\d]\w*"
_HEX_RE = re.compile(_HEX)
_RANGE_DASH_RE = re.compile(_RANGE_DASH)
# A URL's path is joined by `/` alone: a backslash in it is no Windows path.
_URL_PATH_RE = re.compile(rf"(?:{_SEGMENT}/)*[\w.@+-]*{_EXTENSION}")

# The alternatives are tried in this order at each place, so a line citation outranks the
# symbol anchor its first two parts would also spell (`v1.x:docs/a.md:3`).
# A path holds `@` and `+`, so in a run of words joined by them (`a@a@a@...:`) a token that may
# start after each one is tried from every word and fails only at the end of the run: quadratic.
# A start right after an `@` or a `+` that has a path character before it is given up, because the
# token that began before it covers the same text. One after an `@` or a `+` that begins the token
# (a mention, a diff mark) is kept. The second look-behind is two characters wide, so a mark at
# the very start of the text has nothing before it to look at.
# A `_` is a word character, and it is Markdown's emphasis too: underscores after the lines end the
# token unless the word goes on after them. A line with no file is matched after underscores only
# when some follow it.
_CITATION_RE = re.compile(
    rf"""
    (?<![\w./\\-])              # never from inside a word, a number or a longer path
    (?<![\w.@+/\\-][@+])        # nor right after an `@` or a `+` that sits inside one
    (?!@)                       # nor from an `@`: a mention, `@docs/a.md:3`, cites `docs/a.md:3`
    (?:
        (?:
            (?![A-Za-z]:[/\\])  # one letter before `:/` or `:\` is a drive, never a REF
            (?P<pin>{_REF}) :
        )?
        (?P<path>{_PATH}) : (?P<lines>{_LINES})
      | (?P<symbol_path>{_PATH}) : (?P<name>{_NAME})
      | (?:_+ (?=:{_LINES}_))? : (?P<bare>{_LINES})
    )
    (?!_*[^\W_])
    """,
    re.VERBOSE,
)
# An underscore that may open emphasis, or that a writer escaped so that it does not: not one
# inside a word, nor one after a slash of a path.
_OPENING_UNDERSCORE_RE = re.compile(r"(?<![\w/\\])\\?_")
# Every character `_CITATION_RE` can match, and no other. The scan looks for a citation only
# inside a run of these, so a character that pattern gains must be added here too.
_TOKEN_RUN_RE = re.compile(r"[\w.@+/\\:^~{}\u2013\u2014\u2212-]+")
# An SSH remote written the scp way, `git@github.com:owner/repo.git`, is no citation of a file in
# this project: read as one it is the symbol anchor `git@github.com:owner`. It is matched before the
# scan, as a URL is, and the text it covers is not scanned. A remote that ends in a line number
# (`deploy@box:docs/a.md:99`) is another host's line, left to the reader as another host's line
# URL is and handed on as a reading task; any other remote is counted nowhere. A line number
# straight after the colon makes it a file name that holds an `@` (an image named for twice its
# size, `@2x` before its extension), which stays a plain citation. A match may start only where no
# character of its user precedes it, so a long word is read once and the scan stays linear.
_SSH_REMOTE_RE = re.compile(
    rf"""
    (?<![\w.+/\\-])             # at the start of a word, never from inside a path
    [\w.+-]+ @ [\w.-]+ :        # the user, the host
    (?!{_LINES}(?!\w))          # no line number straight after the colon
    [\w.@+/\\:-]*               # the path of the remote, to the end of the run
    """,
    re.VERBOSE,
)
# The lines a remote ends in: `:` N, or N, a dash and M. A sentence leaves a `.`, a `:` or a `-` on
# the end of the run, and emphasis a `_`, and they are no part of the lines.
_REMOTE_LINES_RE = re.compile(
    rf":(?P<first>{_LINE})(?:{_RANGE_DASH}(?P<last>{_LINE}))?\Z"
)
_REMOTE_TRAILERS = ".:-_"
# A path written with a placeholder (`<name>`) or a glob star names no file, and the part after
# the placeholder or the star surfaces as a path of its own. A tail that is only an extension
# (`from-<author>.md:3`, `2026-*.md:3`) would read as a citation of a file named `.md`, so it is
# dropped, and only it, and only after a star or a placeholder that a path character precedes:
# the marks around a real path (`**docs/a.md:3**`, `<code>docs/a.md:3`) and a dotfile
# (`**.gitignore:3**`) stay citations.
_BARE_EXTENSION_RE = re.compile(_EXTENSION)
_PATTERN_HEAD_RE = re.compile(r"[\w.@+/-](?:\*+|<[^<>\s]+>)\Z")
_PATTERN_HEAD_REACH = 200

# A URL ends at white space, at a quote or bracket that encloses it, and before the
# punctuation of the sentence around it. Brackets it opens itself stay in it (`[::1]`, `_(x)`).
_URL_CHAR = r"[^\s<>`\"|()\[\]]"
_URL_RE = re.compile(
    rf"(?<![^\W_])https?://(?:{_URL_CHAR}|\({_URL_CHAR}*\)|\[{_URL_CHAR}*\])+"
)
_URL_TRAILERS = ".,;:!?'*_}"
_GITHUB_LINES_URL_RE = re.compile(
    rf"https://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)"
    rf"/blob/(?P<pin>[^/?#]+)/(?P<path>[^?#]+)(?P<query>\?[^#]*)?"
    rf"#L(?P<first>{_LINE}){_COLUMN}(?:-L(?P<last>{_LINE}){_COLUMN})?"
)
# GitHub shows a Markdown file as a page, which has no lines, and as its source with this query.
_SOURCE_VIEW_QUERY = "?plain=1"
_LINES_FRAGMENT_RE = re.compile(
    rf"#L(?P<first>{_LINE}){_COLUMN}(?:-L?(?P<last>{_LINE}){_COLUMN})?\Z"
)


def _url_citation(url: str, start: int) -> Citation | None:
    """The citation a URL is, or `None` for one that names no lines."""
    end = start + len(url)
    github = _GITHUB_LINES_URL_RE.fullmatch(url)
    if github is not None:
        pin: str = github["pin"]
        path: str = github["path"]
        pinned = _HEX_RE.fullmatch(pin) is not None
        # A URL at a commit is read only in the exact pinned shape: with another query, or a
        # path the grammar does not read, it is left to the reader like another host's.
        if not pinned or (
            github["query"] in (None, _SOURCE_VIEW_QUERY)
            and _URL_PATH_RE.fullmatch(path) is not None
        ):
            first = int(github["first"])
            return Citation(
                CitationForm.PINNED_URL if pinned else CitationForm.MOVING_REF,
                url,
                start,
                end,
                path=path,
                first_line=first,
                last_line=int(github["last"] or first),
                commit=pin if pinned else None,
                ref=None if pinned else pin,
                owner=github["owner"],
                repo=github["repo"],
            )
    lines = _LINES_FRAGMENT_RE.search(url)
    if lines is None:
        return None
    first = int(lines["first"])
    return Citation(
        CitationForm.OTHER_LINE_URL,
        url,
        start,
        end,
        first_line=first,
        last_line=int(lines["last"] or first),
    )


def _remote_citation(remote: str, start: int) -> Citation | None:
    """The citation an SSH remote is: another host's line when it ends in lines, else `None`.

    `remote` is the text `_SSH_REMOTE_RE` matched at `start`. The citation's text is the remote
    as far as its lines, so a `.` a sentence leaves after it is not part of it.
    """
    lines = _REMOTE_LINES_RE.search(remote.rstrip(_REMOTE_TRAILERS))
    if lines is None:
        return None
    text = remote[: lines.end()]
    first = int(lines["first"])
    return Citation(
        CitationForm.OTHER_LINE_URL,
        text,
        start,
        start + len(text),
        first_line=first,
        last_line=int(lines["last"] or first),
    )


def _token_citation(match: re.Match[str]) -> Citation:
    """The citation one match of `_CITATION_RE` is."""
    text, start, end = match.group(), match.start(), match.end()
    name: str | None = match["name"]
    if name is not None:
        return Citation(
            CitationForm.SYMBOL_ANCHOR,
            text,
            start,
            end,
            path=match["symbol_path"],
            name=name,
        )
    lines: str = match["lines"] or match["bare"]
    first, *last = _RANGE_DASH_RE.split(lines)
    first_line, last_line = int(first), int(last[0] if last else first)
    path: str | None = match["path"]
    pin: str | None = match["pin"]
    if path is None:
        form = CitationForm.BARE_LINE
    elif pin is None:
        form = CitationForm.PLAIN
    elif pin == "wt":
        form = CitationForm.WORKING_TREE
    elif _HEX_RE.fullmatch(pin) is not None:
        form = CitationForm.COMMIT_PINNED
    else:
        form = CitationForm.MOVING_REF
    return Citation(
        form,
        text,
        start,
        end,
        path=path,
        first_line=first_line,
        last_line=last_line,
        commit=pin if form is CitationForm.COMMIT_PINNED else None,
        ref=pin if form is CitationForm.MOVING_REF else None,
    )


def _is_pattern_tail(text: str, match: re.Match[str]) -> bool:
    """Whether `match` is only the extension that ends a path pattern: `.md` of `<name>.md`."""
    path: str | None = match["path"]
    return (
        path is not None
        and _BARE_EXTENSION_RE.fullmatch(path) is not None
        and _PATTERN_HEAD_RE.search(
            text, max(0, match.start() - _PATTERN_HEAD_REACH), match.start()
        )
        is not None
    )


def _unless_emphasised(text: str, citation: Citation) -> Citation:
    """`citation`, or its text alone when it stands directly inside underscore emphasis in `text`.
    The underscore before it may be the name's own (`_see _config.yml:3_`), and emphasis nests, so
    no count of the marks tells: a guess could pass on another file than the one that is meant."""
    before = text[citation.start - 1 : citation.start] == "_" or (
        _OPENING_UNDERSCORE_RE.search(citation.text) is not None
    )
    if before and text.startswith("_", citation.end):
        return Citation(
            CitationForm.IN_EMPHASIS, citation.text, citation.start, citation.end
        )
    return citation


def scan_citations(text: str) -> list[Citation]:
    """Every citation in `text`, in the order written.

    A token is looked for anywhere, inside or outside backticks and parentheses. The character
    before it may not be a letter, a digit, `_`, `.`, `/`, `\\` or `-`, and the one after it may
    not be a letter, a digit or a `_` that the word goes on after, which is what keeps `18:03`,
    `127.0.0.1:8080` and `localhost:8080` from reading as citations, and the part of a Windows path
    after its last backslash from reading as a citation of its own. A citation with an underscore
    directly before it and one directly after it is `IN_EMPHASIS`; one before it only is the name's.
    URLs are read first and the text one covers is not scanned again, so a path or a port inside a
    URL is never a citation of its own; an SSH remote (`git@github.com:owner/repo.git`) is matched
    next and treated as a URL is, and is another host's line when it ends in lines
    (`deploy@box:docs/a.md:99`). A path
    that is only an extension and follows a star or a `<name>` placeholder that a path
    character precedes (`from-<author>.md:3`, `2026-*.md:3`) is the tail of a pattern, not a
    citation of a file named `.md`. A token never starts with `@`: an editor mention
    (`@docs/a.md:3`) cites `docs/a.md:3`, and an `@` inside a path (`node_modules/@scope/x.js:3`)
    or after a pin stays in it. Nor does one start right after an `@` or a `+` that sits inside a
    word (`a@b`, `a+b`): the token that began before it covers the same text, and trying again at
    each such mark made the scan of a long run of them quadratic.
    """
    found: list[Citation] = []

    def read_url(match: re.Match[str]) -> str:
        run = match.group()
        url = run.rstrip(_URL_TRAILERS)
        citation = _url_citation(url, match.start())
        if citation is not None:
            found.append(citation)
        return " " * len(url) + run[len(url) :]

    def read_remote(match: re.Match[str]) -> str:
        remote = match.group()
        citation = _remote_citation(remote, match.start())
        if citation is not None:
            found.append(citation)
        return " " * len(remote)

    rest = _URL_RE.sub(read_url, text)
    rest = _SSH_REMOTE_RE.sub(read_remote, rest)
    # A citation lies inside one run of the characters a token may hold, and holds a `:`. A
    # run without one is stepped over, so a long one (an embedded image) is not tried at
    # every character of it.
    for run in _TOKEN_RUN_RE.finditer(rest):
        if ":" in run.group():
            found.extend(
                _token_citation(match)
                for match in _CITATION_RE.finditer(rest, run.start(), run.end())
                if not _is_pattern_tail(rest, match)
            )
    found.sort(key=lambda citation: citation.start)
    return [_unless_emphasised(text, citation) for citation in found]


def read_citation(token: str) -> Citation | None:
    """The citation `token` is from its first character to its last, or `None`."""
    found = scan_citations(token)
    if found and (found[0].start, found[0].end) == (0, len(token)):
        return found[0]
    return None


def _anchor_probe_token(token: str) -> str:
    """Reduce an anchor to what git could actually resolve, or `''` when nothing can.

    Two real-world forms are not single git objects and must not be probed as one: a shell
    brace expansion (naming several files, none of them literal) and a citation of lines (the
    file exists, the suffix does not). A citation the grammar reads is reduced through it:
    `path:N`, `path:a-b` and `wt:path:N` to the path, and one at a commit or a ref to
    `<ref>:<path>`. Any other token, a URL among them, loses a trailing `:N` and nothing else:
    the grammar does not read a name with no extension, and `scripts/run:12` must still reach
    git as the path it names.
    """
    if BRACE_EXPANSION_RE.search(token):
        return ""
    citation = read_citation(token)
    # `owner` marks a GitHub URL, and a symbol anchor carries no line.
    if (
        citation is None
        or citation.path is None
        or citation.first_line is None
        or citation.owner is not None
    ):
        return PATH_LINE_SUFFIX_RE.sub("", token)
    pin = citation.commit or citation.ref
    return citation.path if pin is None else f"{pin}:{citation.path}"


# Resolving an anchor is one question and WHERE git holds what it names is another. A commit
# that only a backup ref holds resolves today and is pruned with the backup, so under
# `--resolve-anchors` every anchor that git reads as a commit is also sorted by who holds it.

# The refs a backup leaves behind. They live in the clone that made them and go when the
# backup is pruned, and a fresh clone has none of them: it reads the same ids as unknown.
BACKUP_REF_PREFIXES: tuple[str, ...] = ("refs/backups/", "refs/scrub-backup/")
_HEADS_PREFIX = "refs/heads/"
_REMOTES_PREFIX = "refs/remotes/"
_TAGS_PREFIX = "refs/tags/"
# A commit that older backups contain is held by every later backup as well, so the refs a
# note could name grow with each one: name this many and count the rest.
_MAX_BACKUP_REFS_NAMED = 3
_GIT_TIMEOUT_SECONDS = 10
# A full object id: 40 hex digits, or 64 in a repository that hashes with SHA-256.
_OBJECT_ID_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
# The variables `git rev-parse --local-env-vars` lists as local to one repository (which one it is,
# its objects, its index, its history), and those that choose a namespace of refs or another reading
# of a path. Git sets some of them for a hook, so a check that a hook runs judged the repository they
# name and not the folder it was given. The three that carry configuration (`GIT_CONFIG...`) are on
# git's list and are kept: a container may mark its checkout as safe with them.
_GIT_REDIRECTING = frozenset(
    (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_PREFIX",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_SHALLOW_FILE",
        "GIT_GRAFT_FILE",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_REPLACE_REF_BASE",
        "GIT_NAMESPACE",
        "GIT_GLOB_PATHSPECS",
        "GIT_NOGLOB_PATHSPECS",
        "GIT_ICASE_PATHSPECS",
        "GIT_LITERAL_PATHSPECS",
    )
)


def git_environment() -> dict[str, str]:
    """The environment a check starts git in: this process's without the variables that would have
    git read anything but the folder it runs in, and with `MSYS_NO_PATHCONV`, which stops a
    Git-for-Windows shell rewriting slashes."""
    kept = {k: v for k, v in os.environ.items() if k not in _GIT_REDIRECTING}
    return {**kept, "MSYS_NO_PATHCONV": "1"}


def unused_git_dir() -> str:
    """What a reason adds when `git_environment` left out a `GIT_DIR`: the folder it names may be the
    project's own, which cannot be told from a hook that names another repository."""
    return "; GIT_DIR is set and is not used" if "GIT_DIR" in os.environ else ""


def another_git_dir(root: Path) -> bool:
    """Whether a yes for `root` may be another project's: `GIT_DIR`, which was left out, names another
    git folder than the repository around `root`, and may name the project's own. No in a hook of
    that repository, where both are one folder, and no for a `root` at the top of one."""
    given = os.environ.get("GIT_DIR")
    if given is None:
        return False
    kept = git_environment()
    question = ("rev-parse", "--show-prefix", "--absolute-git-dir", "--show-toplevel")

    def answer(folder: str | Path | None, env: dict[str, str]) -> list[str]:
        return subprocess.run(
            [find_program("git"), *question],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            timeout=_GIT_TIMEOUT_SECONDS,
        ).stdout.split("\n")

    try:
        own = answer(root, kept)
        if own[0] == "":
            return False
        theirs = {**kept, "GIT_DIR": given}
        # A relative `GIT_DIR` counts from the folder this process runs in. Git also hands a hook
        # one that counts from the top of the work tree, which names nothing once the hook has
        # gone into a subfolder: then it is asked from that top.
        named = answer(None, theirs)
        if len(named) == 1 and not os.path.isabs(given):
            named = answer(own[2], theirs)
        return not os.path.samefile(own[1], named[1])
    except (OSError, subprocess.SubprocessError, IndexError):
        return True  # `GIT_DIR` names no git folder


class AnchorState(Enum):
    """What git says about one anchor.

    `UNRESOLVED`: git cannot find it, so it is a dead pointer or an id that only looks like one.
    `FOUND`: an object that is not a commit, a path HEAD holds, or a path on disk.
    `HELD`: a commit that HEAD, a branch, a remote-tracking branch or a tag holds.
    `BACKUP_ONLY`: a commit that only refs under a backup namespace hold.
    `UNREFERENCED`: a commit that no ref holds.
    `NOT_CHECKED`: git could not answer; `AnchorResolver.not_checked` says why.
    """

    UNRESOLVED = auto()
    FOUND = auto()
    HELD = auto()
    BACKUP_ONLY = auto()
    UNREFERENCED = auto()
    NOT_CHECKED = auto()


@dataclass(frozen=True)
class AnchorVerdict:
    """One anchor's state and, for `BACKUP_ONLY`, the backup refs that hold the commit."""

    state: AnchorState
    backup_refs: tuple[str, ...] = ()


_FOUND = AnchorVerdict(AnchorState.FOUND)
_UNRESOLVED = AnchorVerdict(AnchorState.UNRESOLVED)
_HELD = AnchorVerdict(AnchorState.HELD)
_UNREFERENCED = AnchorVerdict(AnchorState.UNREFERENCED)
_NOT_CHECKED = AnchorVerdict(AnchorState.NOT_CHECKED)


@dataclass(frozen=True)
class RefCensus:
    """How many refs each namespace held when the run asked git, as `describe` prints them, and
    what the line adds where they may be another project's (`another_git_dir`)."""

    heads: int
    remotes: int
    tags: int
    backups: int
    other: int
    unused: str = ""

    @classmethod
    def of(cls, refs: Sequence[str], unused: str = "") -> RefCensus:
        """Count full ref names by the namespace each sits under. A ref sits under one."""
        heads = sum(ref.startswith(_HEADS_PREFIX) for ref in refs)
        remotes = sum(ref.startswith(_REMOTES_PREFIX) for ref in refs)
        tags = sum(ref.startswith(_TAGS_PREFIX) for ref in refs)
        backups = sum(ref.startswith(BACKUP_REF_PREFIXES) for ref in refs)
        other = len(refs) - heads - remotes - tags - backups
        return cls(heads, remotes, tags, backups, other, unused)

    def describe(self) -> str:
        """The one line a run prints, so a reader can tell what the classes were judged against."""
        return (
            f"anchor refs seen: heads {self.heads}, remotes {self.remotes}, "
            f"tags {self.tags}, backups {self.backups}, other {self.other} "
            f"(backups: {', '.join(BACKUP_REF_PREFIXES)}){self.unused}"
        )


class _GitUnavailable(Exception):
    """Git could not answer: it did not start, it timed out, or it refused where it had to say yes."""


@dataclass(frozen=True)
class _GitAnswer:
    code: int
    out: str


class AnchorResolver:
    """Asks git where each anchor of ONE `--resolve-anchors` run is held.

    One resolver per run, so what a run asks once it asks once: whether git can answer here at
    all, and the ref listing `census` reads. When git cannot -- it is missing or does not
    answer in time, or the project is not a checkout -- `not_checked` says why and every anchor
    reads `NOT_CHECKED`: the lint stays runnable outside a clone, and says so instead of
    reading clean. The caller that made the resolver reads `not_checked` after the run.

    A token is found if it resolves as a commit (SHA, branch, tag), if git has it as ANY object
    (a tree or blob id, an annotated tag, `<rev>:<path>`), if HEAD holds it as a path -- a
    committed file deleted from the work tree is still a good anchor -- or if it exists on
    disk; hand-offs anchor on all of those. A commit is then sorted by who holds it: HEAD or a
    ref that is not a backup ref (`HELD`), only backup refs (`BACKUP_ONLY`), or no ref at all
    (`UNREFERENCED`). Every `cat-file` probe puts the token after `--`, so a token that starts
    with a dash is an object name and never an option, and `MSYS_NO_PATHCONV` stops a
    Git-for-Windows shell rewriting slashes. That is three git calls for an anchor at most
    (four when HEAD names no commit yet): a commit costs one to read it, one to list the refs
    that contain it and, only when no ref but a backup holds it, one to ask HEAD. A run adds
    the one `rev-parse --git-dir`, and none of it happens without `--resolve-anchors`.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        self.not_checked: str | None = None
        self._checkout = False
        self._census: RefCensus | None = None

    def classify(self, token: str) -> AnchorVerdict:
        """Where git holds `token`. A token with nothing to probe is the caller's to skip."""
        if self.not_checked is not None:
            return _NOT_CHECKED
        try:
            return self._classify(token)
        except _GitUnavailable as exc:
            self.not_checked = str(exc)
            return _NOT_CHECKED

    def census(self) -> RefCensus | None:
        """The refs the repository holds, counted by namespace; listed once per run.

        `None` when git cannot answer, and then `not_checked` says why. Asking here is what
        makes a run with no anchor at all say NOT CHECKED in a folder that is not a checkout.
        """
        if self._census is None and self.not_checked is None:
            try:
                self._require_checkout()
                refs = self._lines("for-each-ref", "--format=%(refname)")
            except _GitUnavailable as exc:
                self.not_checked = str(exc)
            else:
                unused = unused_git_dir() if another_git_dir(self.root) else ""
                self._census = RefCensus.of(refs, unused)
        return self._census

    def _classify(self, token: str) -> AnchorVerdict:
        self._require_checkout()
        commit = self._commit_of(token)
        if commit is not None:
            return self._holding(commit)
        # The commit test cannot see a tree id, a blob id or `<rev>:<path>`: none of them
        # peels to a commit. `cat-file -e` asks the only question that matters -- is it there.
        if self._ask("cat-file", "-e", "--", token).code == 0:
            return _FOUND
        # HEAD is tested for real. `ls-tree` exits 0 for any path, present or not, so the old
        # probe decided nothing and only the disk did -- which is how a committed file that
        # was deleted from the work tree drew a "does not resolve" note.
        if self._ask("cat-file", "-e", "--", f"HEAD:{token}").code == 0:
            return _FOUND
        # A path that exists but is untracked still anchors a hand-off usefully.
        return _FOUND if (self.root / token).exists() else _UNRESOLVED

    def _commit_of(self, token: str) -> str | None:
        """The commit `token` names as a full object id, or `None` when it names no commit."""
        answer = self._ask("rev-parse", "--verify", "--quiet", f"{token}^{{commit}}")
        if answer.code != 0:
            return None
        commit = answer.out.strip()
        if _OBJECT_ID_RE.fullmatch(commit) is None:
            raise _GitUnavailable("git rev-parse printed no commit id")
        return commit

    def _holding(self, commit: str) -> AnchorVerdict:
        """Who holds `commit`. HEAD is no ref, so it is asked after them, and only when no ref
        but a backup holds the commit: a detached HEAD is the one holder no ref listing shows."""
        refs = self._lines(
            "for-each-ref", f"--contains={commit}", "--format=%(refname)"
        )
        backups = tuple(ref for ref in refs if ref.startswith(BACKUP_REF_PREFIXES))
        if len(backups) < len(refs) or self._head_holds(commit):
            return _HELD
        if backups:
            return AnchorVerdict(AnchorState.BACKUP_ONLY, backups)
        return _UNREFERENCED

    def _head_holds(self, commit: str) -> bool:
        code = self._ask("merge-base", "--is-ancestor", commit, "HEAD").code
        if code in (0, 1):
            return code == 0
        # Any other exit is an error. A HEAD that names no commit yet holds nothing; git
        # failing in any other way is not an answer, and a failure never reads as "no".
        if self._ask("rev-parse", "--verify", "--quiet", "HEAD").code != 0:
            return False
        raise _GitUnavailable(f"git merge-base exited {code}")

    def _require_checkout(self) -> None:
        if self._checkout:
            return
        code = self._ask("rev-parse", "--git-dir").code
        if code != 0:
            raise _GitUnavailable(
                f"this is not a git checkout (git rev-parse --git-dir exited {code})"
                f"{unused_git_dir()}"
            )
        self._checkout = True

    def _lines(self, *args: str) -> list[str]:
        answer = self._ask(*args)
        if answer.code != 0:
            raise _GitUnavailable(f"git {args[0]} exited {answer.code}")
        return [line for line in answer.out.splitlines() if line]

    def _ask(self, *args: str) -> _GitAnswer:
        """One git call in the project. What it says about a failure is fixed text: git's own
        message can carry an absolute path, and this output is pasted into hand-offs. No file monitor
        starts, here and in each other call: the project can name any program as one."""
        try:
            done = subprocess.run(
                [find_program("git"), "-c", "core.fsmonitor=", *args],
                cwd=self.root,
                capture_output=True,
                env=git_environment(),
                timeout=_GIT_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise _GitUnavailable(
                f"git did not answer within {_GIT_TIMEOUT_SECONDS} seconds"
            ) from None
        except (OSError, subprocess.SubprocessError) as exc:
            raise _GitUnavailable(
                f"git could not be started ({type(exc).__name__})"
            ) from None
        return _GitAnswer(
            done.returncode, (done.stdout or b"").decode("utf-8", "replace")
        )


def _anchor_note(token: str, verdict: AnchorVerdict) -> str | None:
    """The note an anchor earns, or `None` when git holds it where a pointer is safe."""
    match verdict.state:
        case AnchorState.UNRESOLVED:
            return (
                f"anchor {token!r} does not resolve in git -- a dead pointer, or "
                "an identifier that only looks like a SHA; confirm it"
            )
        case AnchorState.BACKUP_ONLY:
            refs = verdict.backup_refs
            named = ", ".join(refs[:_MAX_BACKUP_REFS_NAMED])
            if len(refs) > _MAX_BACKUP_REFS_NAMED:
                named += f" and {len(refs) - _MAX_BACKUP_REFS_NAMED} more"
            held_by, pruned = (
                ("a backup ref", "the backup is")
                if len(refs) == 1
                else ("backup refs", "the backups are")
            )
            return (
                f"anchor {token!r} is held only by {held_by} ({named}) -- "
                f"re-point it before {pruned} pruned"
            )
        case AnchorState.UNREFERENCED:
            return (
                f"anchor {token!r} is held by no ref -- the evidence survives only "
                "until git prunes it"
            )
        case AnchorState.FOUND | AnchorState.HELD | AnchorState.NOT_CHECKED:
            return None


def _join_wrapped_bullets(lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Fold each bullet's continuation lines into it, keeping the bullet's own line number.

    Without this, a bullet whose command is long enough to WRAP has its `-> expected` on a
    second line, which is not a bullet and so is never examined -- the checker then reports
    "entry has no expected result" against an entry that has one. That punishes line
    wrapping, which trains authors to write unreadably long lines or to ignore the linter.

    A continuation is any non-blank line that does not itself start a bullet. A blank line
    closes the bullet, so an unrelated paragraph after the list is never absorbed.
    """
    out: list[tuple[int, str]] = []
    for lineno, raw in lines:
        if raw.lstrip().startswith("- "):
            out.append((lineno, raw))
        elif not raw.strip():
            out.append((lineno, ""))  # sentinel: closes the bullet, filtered below
        elif out and out[-1][1]:
            prev_lineno, prev = out[-1]
            out[-1] = (prev_lineno, prev.rstrip() + " " + raw.strip())
    return [(lineno, s) for lineno, s in out if s.lstrip().startswith("- ")]


def _arrow_outside_code(bullet: str, spans: Sequence[re.Match[str]]) -> int:
    """Index of the first `->` that sits outside every backtick span, or -1.

    A command may legitimately contain `->` (a format string, a quoted pattern); only an
    arrow in the prose around the commands separates them from the expected result.
    """
    index = bullet.find("->")
    while index != -1:
        if not any(span.start() <= index < span.end() for span in spans):
            return index
        index = bullet.find("->", index + 1)
    return -1


def _command_spans(bullet: str) -> tuple[list[re.Match[str]], int]:
    """A bullet's commands -- its backtick spans before the arrow -- and the arrow's index.

    The arrow is the first `->` outside every span; with none (-1) every span is a
    command. The lint and the listing both read a bullet through this, so a claim that
    backticks only its result (check the log -> `ERROR` absent) is prose to both: a span
    after the arrow is the result, never the command.
    """
    spans = list(BACKTICK_RE.finditer(bullet))
    arrow = _arrow_outside_code(bullet, spans)
    if arrow == -1:
        return spans, arrow
    return [span for span in spans if span.end() <= arrow], arrow


def _version_at_least(digits: str, floor: int) -> bool:
    """Whether a run of ASCII digits names version `floor` or a later one, compared as text.

    The label patterns allow any number of digits and `int()` refuses thousands of them, so
    the run is compared by length and then by digits, leading zeros set aside: 10 is later
    than 2, and a run of zeros names no version at all.
    """
    have, want = digits.lstrip("0"), str(floor)
    return (len(have), have) >= (len(want), want)


def _declared_handoff_version(digits: str) -> int | None:
    """The table's version that an exact label's digits name, or None when it knows none."""
    for version in HANDOFF_SECTIONS_BY_VERSION:
        if str(version) == digits:
            return version
    return None


def _unknown_version_finding(where: str, digits: str, checked_as: int) -> LintFinding:
    """The finding for an exact label whose version the table does not know.

    A label is untrusted text: a version of thousands of digits is cut, with its length.
    """
    shown = digits[:_SHOWN_VERSION_DIGITS]
    size = ""
    if len(digits) > _SHOWN_VERSION_DIGITS:
        shown += "..."
        size = f"{len(digits)} digits; "
    known = ", ".join(f"v{n}" for n in sorted(HANDOFF_SECTIONS_BY_VERSION))
    return LintFinding(
        where,
        1,
        f"unknown hand-off contract version 'v{shown}' ({size}known: {known}); "
        f"checked as v{checked_as}",
    )


def _unparsed_label_names_extras(first: str) -> bool:
    """Line 1 is shaped like the label, does not parse, and names a version with extras.

    The first version the line names decides. A line that names v1, or no version, is the
    older kind of marker and is not a finding.
    """
    like = HANDOFF_LABEL_LIKE_RE.match(first)
    if like is None:
        return False
    named = HANDOFF_NAMED_VERSION_RE.search(first, like.end())
    return named is not None and _version_at_least(
        named.group(1), _FIRST_VERSION_WITH_EXTRAS
    )


def _handoff_version(text: str, where: str) -> tuple[int, list[LintFinding]]:
    """The contract version line 1 declares, and what its label gets wrong.

    No label is version 1, never a skip. Three label defects are findings, each read as
    version 1 so one slip is reported once and not as a list of missing sections: a version
    the table does not know, a line 1 shaped like the label that does not parse, and an exact
    label below line 1 outside a fence, which would otherwise be ignored in silence. The last
    two are findings only when the label names `_FIRST_VERSION_WITH_EXTRAS` or a later
    version: a marker that names v1, or no version, fails nothing the five sections do not.
    """
    lines = text.splitlines()
    findings: list[LintFinding] = []
    version = _UNLABELLED_HANDOFF_VERSION
    # `read_text` strips a byte-order mark; a caller that passes raw text gets the same.
    first = lines[0].lstrip("\ufeff").rstrip() if lines else ""
    label = HANDOFF_LABEL_RE.match(first)
    if label is not None:
        declared = _declared_handoff_version(label.group(1))
        if declared is not None:
            version = declared
        else:
            findings.append(_unknown_version_finding(where, label.group(1), version))
    elif _unparsed_label_names_extras(first):
        findings.append(
            LintFinding(
                where,
                1,
                "line 1 looks like a hand-off contract label but does not parse; write it "
                f"exactly as '<!-- handoff-contract: vN -->' (checked as v{version})",
            )
        )
    fenced = _fence_mask(lines)
    for index in range(1, len(lines)):
        below = HANDOFF_LABEL_RE.match(lines[index].rstrip())
        if (
            below is not None
            and not fenced[index]
            and _version_at_least(below.group(1), _FIRST_VERSION_WITH_EXTRAS)
        ):
            findings.append(
                LintFinding(
                    where,
                    index + 1,
                    "hand-off contract label below line 1 is ignored; it counts only "
                    "on line 1",
                )
            )
    return version, findings


NEWEST_HANDOFF_VERSION = max(HANDOFF_SECTIONS_BY_VERSION)


def handoff_version(text: str) -> int:
    """The contract version that `text` is judged by."""
    return _handoff_version(text, "")[0]


def missing_label_remark(text: str, where: str) -> str | None:
    """The remark for a note whose line 1 names no version at all, else None.

    Such a note is held to the five sections, so the same text can pass here and fail under the
    newest label: whoever names one note is told which form it was judged by. A marker of the
    older kind, or a label that already drew a finding, is a label all the same. It is no finding:
    the run over the folder, which reports the same findings for each file, does not make it."""
    lines = text.splitlines()
    first = lines[0].lstrip("\ufeff") if lines else ""
    if HANDOFF_LABEL_LIKE_RE.match(first) or _handoff_version(text, where)[1]:
        return None
    return (
        f"NOTE: {where} has no hand-off contract label on line 1, so only the five sections of "
        f"v{_UNLABELLED_HANDOFF_VERSION} were checked; the newest form is "
        f"'<!-- handoff-contract: v{NEWEST_HANDOFF_VERSION} -->'"
    )


# --- the ledger lines (`HANDOFF_LINES_BY_VERSION`) ---------------------------------------------
#
# The header block is every line above the first `## ` heading, read as `_handoff_sections` reads
# the note, so the two agree on where the sections start: comments blanked, fenced lines skipped.
# The title sits there too and is never a ledger line. A line is read with `startswith` and
# `strip`, and a value is matched whole by a pattern in which no two adjacent quantifiers can
# match the same character: these lines are another session's text, and the heading patterns
# above end in a lazy group before `\s*$`, which a line of many spaces turns quadratic.

_LEDGER_KEYS: tuple[str, ...] = tuple(
    dict.fromkeys(key for keys in HANDOFF_LINES_BY_VERSION.values() for key in keys)
)
# One slug names a task everywhere: its task file, its spec folder, its hand-offs and the `Task:`
# line. Two to five words of lowercase letters and digits, one hyphen between two words, and at
# most 40 characters, so that it stays short enough to search for and to carry in a file name.
_TASK_SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+){1,4}")
_TASK_SLUG_MAX_LENGTH = 40
_SESSION_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{7,}")
_WRITTEN_RE = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})\s+([0-9]{2}):([0-9]{2})\s+by\s+(\S+)"
)
_LESSON_DATE_RE = re.compile(r"\[([0-9]{4})-([0-9]{2})-([0-9]{2})\]")
_NONE_WORD_RE = re.compile(r"none\b", re.IGNORECASE)
_LESSONS_NOT_RUN = "not run - "
_DELEGATION_NONE = "none, because "
_SAFE_TO_CLOSE_HEADS: tuple[str, ...] = ("yes - ", "no - ")


def _ledger_lines(text: str) -> dict[str, list[tuple[int, str]]]:
    """`{key: [(lineno, value)]}` for every ledger line of the header block, every key present.

    A ledger line starts with its key and a colon; its value is the rest of the line, stripped.
    A line inside a comment or a fence, or below the first `## ` heading, is not one.
    """
    lines = blank_html_comments(text).splitlines()
    fenced = _fence_mask(lines)
    found: dict[str, list[tuple[int, str]]] = {key: [] for key in _LEDGER_KEYS}
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        if SECTION_RE.match(line) is not None:
            break
        key = next((key for key in _LEDGER_KEYS if line.startswith(f"{key}:")), None)
        if key is not None:
            found[key].append((index + 1, line[len(key) + 1 :].strip()))
    return found


def parse_handoff_ledger(text: str) -> dict[str, str | None]:
    """The ledger values of a note's header block, by key, in the order of the table.

    A value is None when its line is absent from the header block -- one inside a comment,
    inside a fence or below the first `## ` heading is absent -- and when the line is written
    there more than once, because two values are not one; the lint reports which. The version
    label is not read: this says what a note holds, and the lint decides what a version needs.
    """
    return {
        key: lines[0][1] if len(lines) == 1 else None
        for key, lines in _ledger_lines(text).items()
    }


def handoff_session_ids(sessions: str | None) -> tuple[str, ...]:
    """The ids a `Sessions:` value lists, in order and each once; empty for None.

    The ids are separated by commas and stripped, and an empty item is skipped. Whether an id
    has the shape of one is the lint's question, not this function's.
    """
    if sessions is None:
        return ()
    return tuple(
        dict.fromkeys(item.strip() for item in sessions.split(",") if item.strip())
    )


def _written_by(value: str) -> tuple[date, str] | None:
    """The day and the writer of a `Written:` value, or None when it is not
    `YYYY-MM-DD HH:MM by <id>` with a calendar date and a clock time."""
    match = _WRITTEN_RE.fullmatch(value)
    if match is None:
        return None
    year, month, day, hour, minute, writer = match.groups()
    written = _parse_date(year, month, day)
    if written is None or int(hour) > 23 or int(minute) > 59:
        return None
    return written, writer


def _lesson_titles(value: str) -> list[str] | None:
    """The titles of a `Lessons:` title list, or None when the value is not one.

    The list is split at each date bracket, so a title may hold a `;`, and the `;` between two
    titles is dropped. A title keeps its bracket and has its whitespace collapsed: the form it is
    matched in against the buffer's headings. The list opens with a bracket, each bracket is a
    calendar date, and each is followed by a title.
    """
    marks = list(_LESSON_DATE_RE.finditer(value))
    if not marks or marks[0].start() != 0:
        return None
    ends = [mark.start() for mark in marks[1:]] + [len(value)]
    titles: list[str] = []
    for mark, end in zip(marks, ends, strict=True):
        title = " ".join(value[mark.start() : end].split())
        if title.endswith(";"):
            title = title[:-1].rstrip()
        if _parse_date(*mark.groups()) is None or not title[len(mark.group(0)) :]:
            return None
        titles.append(title)
    return titles


def _lessons(value: str) -> list[str] | None:
    """The titles a `Lessons:` value names, none for `none` or `not run - <reason>`; None when
    the value has none of the three forms."""
    if value == "none":
        return []
    if value.startswith(_LESSONS_NOT_RUN):
        return [] if value[len(_LESSONS_NOT_RUN) :].strip() else None
    return _lesson_titles(value)


def _delegation_is_valid(value: str) -> bool:
    """`none, because <reason>`, or the pieces handed to sub-agents separated by `;`, none of
    them empty. A value that opens with the word `none` is read as the first form, so a bare
    `none` is a finding and never a piece of that name."""
    if _NONE_WORD_RE.match(value) is not None:
        reason = value[len(_DELEGATION_NONE) :]
        return value.startswith(_DELEGATION_NONE) and bool(reason.strip())
    return all(piece.strip() for piece in value.split(";"))


def _safe_to_close_is_valid(value: str) -> bool:
    """`yes`, `yes - <text>` or `no - <reason>`: a `no` must say what is still open."""
    return value == "yes" or any(
        value.startswith(head) and bool(value[len(head) :].strip())
        for head in _SAFE_TO_CLOSE_HEADS
    )


def _task_slug_is_valid(value: str) -> bool:
    """The value is a task's slug in shape and length.

    The pattern runs on the whole value before the length is compared, so a test that times a
    long value times the pattern itself; checking the length first would hide a slow pattern.
    """
    return (
        _TASK_SLUG_RE.fullmatch(value) is not None
        and len(value) <= _TASK_SLUG_MAX_LENGTH
    )


def _sessions_problem(value: str) -> str | None:
    """What is wrong with a `Sessions:` value, or None when every item is a session id."""
    items = [item.strip() for item in value.split(",")]
    if not any(items):
        return "lists no session id"
    for item in items:
        if not item:
            return "holds an empty item; separate the ids with one comma each"
        if _SESSION_ID_RE.fullmatch(item) is None:
            return (
                f"holds '{item[:60]}', which is not a session id: 8 or more letters, "
                "digits, '-' or '_', the first a letter or a digit"
            )
    return None


# Each line but `Sessions:` (which names the id that is wrong) as a check of its value and the
# form a finding states.
_LEDGER_FORMS: dict[str, tuple[Callable[[str], bool], str]] = {
    "Task": (
        _task_slug_is_valid,
        "the task's slug: 2 to 5 words of lowercase letters and digits joined by '-', at "
        f"most {_TASK_SLUG_MAX_LENGTH} characters, such as 'example-task'",
    ),
    "Written": (
        lambda value: _written_by(value) is not None,
        "'YYYY-MM-DD HH:MM by <session id>'",
    ),
    "Lessons": (
        lambda value: _lessons(value) is not None,
        "'none', 'not run - <reason>' or '[YYYY-MM-DD] title; [YYYY-MM-DD] title'",
    ),
    "Delegation": (
        _delegation_is_valid,
        "'none, because <reason>' or the pieces handed to sub-agents, '<piece>; <piece>'",
    ),
    "Safe to close": (
        _safe_to_close_is_valid,
        "'yes', 'yes - <text>' or 'no - <what is still running or not committed>'",
    ),
}


def _ledger_value_problem(key: str, value: str) -> str | None:
    if key == "Sessions":
        problem = _sessions_problem(value)
        return None if problem is None else f"'Sessions:' {problem}"
    check, form = _LEDGER_FORMS[key]
    if check(value):
        return None
    shown = f"it reads '{value[:60]}'" if value else "it is empty"
    return f"'{key}:' must be {form}; {shown}"


@dataclass(frozen=True)
class LessonsLedgers:
    """What a v3 note's lesson titles are checked against: the store's titles and the last drain.

    `titles` holds every `### ` heading outside a fence of every file of the learnings store
    (the legacy buffer and `.ai/learnings/`, as `read_learnings_store` lists them), whitespace
    collapsed; it is None when a part of the store cannot be read or there is no store, and
    `unreadable` then says what, in words that name the part. `last_drain` is the date of the
    changelog's newest entry that counts as a drain, or None when it records none.
    `read_lessons_ledgers` reads both from a project root.
    """

    titles: frozenset[str] | None
    last_drain: date | None
    unreadable: str = ""


def _repeated_session_notes(
    sound: Mapping[str, tuple[int, str]], where: str
) -> list[LintFinding]:
    """A note for an id `Sessions:` lists more than once: harmless to a reader, so never an error."""
    sessions = sound.get("Sessions")
    if sessions is None:
        return []
    counts: dict[str, int] = {}
    for item in sessions[1].split(","):
        counts[item.strip()] = counts.get(item.strip(), 0) + 1
    return [
        LintFinding(
            where,
            sessions[0],
            f"'Sessions:' lists '{item[:60]}' {seen} times; list each session once",
            note=True,
        )
        for item, seen in counts.items()
        if seen > 1
    ]


def _writer_findings(
    sound: Mapping[str, tuple[int, str]], where: str
) -> list[LintFinding]:
    """The writer of a note must be one of the sessions it lists."""
    written, sessions = sound.get("Written"), sound.get("Sessions")
    by = None if written is None else _written_by(written[1])
    if written is None or sessions is None or by is None:
        return []
    if by[1] in handoff_session_ids(sessions[1]):
        return []
    return [
        LintFinding(
            where,
            written[0],
            f"'Written:' names '{by[1][:60]}', which 'Sessions:' does not list; the "
            "writer's own id ends the 'Sessions:' list",
        )
    ]


def _lesson_title_findings(
    sound: Mapping[str, tuple[int, str]], where: str, ledgers: LessonsLedgers | None
) -> list[LintFinding]:
    """Each lesson title against the learnings store, strictly only for a note written after the
    drain.

    A drain removes titles from the store and the consolidator then lints every note, so a
    title missing from a note written on or before the day of the last drain, or not dated, is
    a note naming that drain. With no drain recorded nothing can have removed a title, so a
    missing one is an error whatever the date. A store that cannot be read in full is one error
    naming what could not be read, never a title reported missing.
    """
    lessons = sound.get("Lessons")
    titles = None if lessons is None else _lessons(lessons[1])
    if ledgers is None or lessons is None or not titles:
        return []
    if ledgers.titles is None:
        return [
            LintFinding(
                where,
                lessons[0],
                f"'Lessons:' names {len(titles)} title(s), but {ledgers.unreadable}, so "
                "none of them is checked",
            )
        ]
    written = sound.get("Written")
    by = None if written is None else _written_by(written[1])
    drained = ledgers.last_drain
    store = (
        f"the learnings store ({_FILE_TARGETS['learnings']}, {LEARNINGS_STORE_DIR}/)"
    )
    findings: list[LintFinding] = []
    for title in titles:
        if title in ledgers.titles:
            continue
        missing = f"'Lessons:' title '{title[:80]}' is not in {store}"
        if drained is None:
            findings.append(
                LintFinding(
                    where,
                    lessons[0],
                    f"{missing}, and no drain is recorded that could have moved it",
                )
            )
        elif by is not None and by[0] > drained:
            findings.append(
                LintFinding(
                    where,
                    lessons[0],
                    f"{missing}, and this note was written after the last drain "
                    f"({drained})",
                )
            )
        else:
            findings.append(
                LintFinding(
                    where,
                    lessons[0],
                    f"{missing}; a drain may have moved it, since this note is not "
                    f"dated after the last drain ({drained})",
                    note=True,
                )
            )
    return findings


def _ledger_findings(
    text: str, where: str, version: int, ledgers: LessonsLedgers | None
) -> list[LintFinding]:
    """What a note's ledger lines get wrong at `version`; nothing for a version without lines.

    One slip is one finding: a line that is missing, repeated or malformed is reported once,
    and a check that reads two lines -- the writer against `Sessions:`, a title against the
    buffer and the drain -- reads only lines that are themselves sound.
    """
    keys = HANDOFF_LINES_BY_VERSION.get(version, ())
    if not keys:
        return []
    found = _ledger_lines(text)
    findings: list[LintFinding] = []
    sound: dict[str, tuple[int, str]] = {}
    for key in keys:
        lines = found[key]
        if not lines:
            findings.append(
                LintFinding(
                    where,
                    1,
                    f"missing ledger line '{key}:' (line 1 declares hand-off contract "
                    f"v{version}); write it above the first '## ', outside comments and fences",
                )
            )
            continue
        if len(lines) > 1:
            findings.append(
                LintFinding(
                    where,
                    lines[1][0],
                    f"ledger line '{key}:' is written {len(lines)} times above the first "
                    "'## '; write it once",
                )
            )
            continue
        lineno, value = lines[0]
        problem = _ledger_value_problem(key, value)
        if problem is None:
            sound[key] = (lineno, value)
        else:
            findings.append(LintFinding(where, lineno, problem))
    findings += _repeated_session_notes(sound, where)
    findings += _writer_findings(sound, where)
    findings += _lesson_title_findings(sound, where, ledgers)
    return findings


# --- a count with no derivation -----------------------------------------------------------------
#
# The rules "recompute every number at the moment you write it" and "never hand-write a count you
# can derive" were written as prose, and prose is what they kept failing as. This is their seam,
# because the lint already runs whenever a hand-off is written: a line of a hand-off that states a
# count and holds no backtick span draws one NOTE. A command or a path in backticks beside the
# figure is what a derivation looks like in a hand-off, and any span on the line is enough. It is
# a NOTE and never an error, because a check that ships to every consumer starts report-only until
# its maintainers rule on blocking.
#
# A count is a number, then at most one word, then one of the nouns below. The vocabulary is
# English and closed: a count in other words is not seen, which is the safe direction for a note.
# The number is read whole, digits or digits grouped by commas, and never out of a larger token:
# not after a word character, `.`, `#`, `:`, `/`, `,` or `-`, which leaves out a date, a time, a
# version (`v3`, `1.2`), an id (`AC-07`), a line reference (`:123`) and a decimal. Three more rules
# cover what that cannot, each a false match seen when the check first ran over real notes and the
# shipped template: a label that numbers a step (`Step 8`, `pass 5`) is a position and not a
# count; a unit between the number and the noun (`5 MB file`, `36 s call`) makes it a size or a
# time; and text in angle brackets is a placeholder, an instruction to the author and not a claim
# about the work, which keeps the shipped template and stub clean. The label rule is a lookbehind
# and the rest read one line with patterns that cannot backtrack over a run of spaces or digits,
# since these lines are another session's text. `re.ASCII` keeps every digit and letter ASCII, so
# the count a message quotes is ASCII too.

_COUNT_NOUNS: tuple[str, ...] = (
    "commits?",
    "files?",
    "tests?",
    "entries",
    "entry",
    "lines?",
    "sessions?",
    "findings?",
    "rows?",
    "items?",
    "hypothes[ie]s",
    "agents?",
    "workers?",
    "passed",
    "failed",
    "skipped",
    "errors?",
    "criteria",
    "notes?",
    "calls?",
    "denials?",
    "verdicts?",
)
_COUNT_LABELS: tuple[str, ...] = (
    "step",
    "pass",
    "phase",
    "wave",
    "round",
    "stage",
    "part",
    "section",
    "version",
    # Words that number a position in ordinary hand-off prose (`Run 3 failed`, `Line 42
    # failed`), found by the follow-up's cold read; each leaves its plural noun counted.
    "run",
    "case",
    "line",
    "session",
    "attempt",
    "layer",
    "tier",
    "level",
    "item",
    "task",
    "day",
)
_COUNT_UNITS: tuple[str, ...] = (
    "s",
    "ms",
    "sec",
    "min",
    "h",
    "b",
    "kb",
    "mb",
    "gb",
    "tb",
)
_COUNT_NOT_AFTER_TOKEN = r"(?<![\w.#:/,-])"
_COUNT_NOT_AFTER_LABEL = "".join(rf"(?<!\b{label} )" for label in _COUNT_LABELS)
_COUNT_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d{1,6})"
_COUNT_NOT_A_UNIT = rf"(?!(?:{'|'.join(_COUNT_UNITS)})\b)"
_COUNT_CLAIM_RE = re.compile(
    rf"{_COUNT_NOT_AFTER_TOKEN}{_COUNT_NOT_AFTER_LABEL}{_COUNT_NUMBER}"
    rf"\s+(?:of\s+\d+\s+)?(?:{_COUNT_NOT_A_UNIT}[a-z-]+\s+)?(?:{'|'.join(_COUNT_NOUNS)})\b",
    re.IGNORECASE | re.ASCII,
)
_ANGLE_PLACEHOLDER_RE = re.compile(r"<[A-Za-z][^<>\n]*>")


def _count_notes(text: str, where: str) -> list[LintFinding]:
    """A note for each line of a hand-off that states a count and holds no backtick span.

    HTML comments are blanked with their newlines kept, so a line number stays true, and a line
    inside a code fence is skipped. A line with a span anywhere on it is skipped whole, and the
    note quotes the first count of a line that is not.
    """
    lines = blank_html_comments(text).splitlines()
    fenced = _fence_mask(lines)
    # A `Lessons:` value is learnings-buffer titles copied verbatim: a count in a title cannot
    # take a span without breaking the title match, so its author could never clear the note.
    # The `## Orchestrator summary` is plain lines with no ids and no jargon by the template,
    # restating figures the sections above anchor, so the note's remedy does not apply there.
    copied = {lineno for lineno, _ in _ledger_lines(text).get("Lessons", [])}
    copied |= {
        lineno
        for lineno, _ in _handoff_sections(text)[0].get("Orchestrator summary", [])
    }
    notes: list[LintFinding] = []
    for index, line in enumerate(lines):
        if fenced[index] or index + 1 in copied or BACKTICK_RE.search(line) is not None:
            continue
        claim = _COUNT_CLAIM_RE.search(_ANGLE_PLACEHOLDER_RE.sub(" ", line))
        if claim is None:
            continue
        counted = " ".join(claim.group(0).split())
        notes.append(
            LintFinding(
                where,
                index + 1,
                f"count without the command that derived it: {counted!r} (put the "
                "command or path beside it in backticks)",
                note=True,
            )
        )
    return notes


# --- a clock time with no derivation ------------------------------------------------------------
#
# The rule "take a clock time from `date` or a file's mtime, never from a sense of elapsed time"
# was written as prose too, and a time typed from memory is among the items most often found
# wrong in a hand-off later. So a line of a hand-off that holds a clock time and no backtick span
# draws one NOTE, asking for `date` or the file whose mtime it is beside the time; any span on the
# line is enough, as for a count. It is a NOTE and never an error, for the count note's reason.
#
# A time is `H:MM` or `HH:MM`, hours 0 to 23 and minutes 00 to 59, standing as a token of its own:
# not after a word character, `.`, `:`, `/`, `#`, `+` or `-`, and not before a word character or
# `:`. That leaves out an ISO date-time (`2026-12-10T09:28`), a time zone offset (`+01:00`), a
# path or line reference (`a:12:30`, `/12:30`), a version (`v1.12:30`), a port mapping
# (`8080:80`), a time with seconds (`12:30:45`) and a placeholder such as `06:4x`: each of the
# first six is usually pasted from a tool's output. The lines the count note leaves alone are left
# alone here (comments, fences, the `Lessons:` line, the Orchestrator summary, text in angle
# brackets), and so is every line that starts with `Written:`, in the header block or below it:
# the ledger line carries a time by the contract and its form is checked above, and a misplaced
# one already draws its ledger finding. Noting it would fire on every v3 note and teach readers
# to skip the note. The pattern has fixed-width lookarounds and no nested quantifier, so it reads
# another session's line in linear time.
_CLOCK_TIME_RE = re.compile(
    r"(?<![\w.:/#+-])(?:[01]?\d|2[0-3]):[0-5]\d(?![\w:])", re.ASCII
)
_WRITTEN_PREFIX = "Written:"


def _clock_time_notes(text: str, where: str) -> list[LintFinding]:
    """A note for each line of a hand-off that holds a clock time and no backtick span.

    The note is read as `_count_notes` reads one, with the same lines left alone and every line
    that starts with `Written:` too; it quotes the first time of a line.
    """
    lines = blank_html_comments(text).splitlines()
    fenced = _fence_mask(lines)
    copied = {lineno for lineno, _ in _ledger_lines(text).get("Lessons", [])}
    copied |= {
        lineno
        for lineno, _ in _handoff_sections(text)[0].get("Orchestrator summary", [])
    }
    notes: list[LintFinding] = []
    for index, line in enumerate(lines):
        if (
            fenced[index]
            or index + 1 in copied
            or line.startswith(_WRITTEN_PREFIX)
            or BACKTICK_RE.search(line) is not None
        ):
            continue
        clock = _CLOCK_TIME_RE.search(_ANGLE_PLACEHOLDER_RE.sub(" ", line))
        if clock is None:
            continue
        notes.append(
            LintFinding(
                where,
                index + 1,
                f"clock time without its derivation: {clock.group(0)!r} (put `date` or "
                "the file whose mtime it is beside it in backticks)",
                note=True,
            )
        )
    return notes


# --- a masked digit, and a way into a temporary folder ----------------------------------------
#
# Two more NOTEs on a line, for the count note's reason never an error. A time with an `x` for a
# digit (`14:3x`) was never read from `date` or a file, so a backtick span elsewhere on the line
# does not quiet it; only a span that holds the time itself does, since that quotes it. And a line
# that leads into the system's temporary folder or a session's `scratchpad` sends the receiver to a
# place that another session cannot rely on: it is emptied on a schedule, at a restart or with the
# session. The project's own `.ai/tmp/` is none of these. A place that a command of the note writes
# itself, behind `--basetemp` or a redirect, sends nobody anywhere, and the ledger line `Safe to
# close:` is copied as a tool prints it. Comments and fences are left alone, as above.
_MASKED_TIME_RE = re.compile(
    r"(?<![\w.:/#+-])(?:[01]?\d|2[0-3]):(?:[0-5]x|xx)(?![\w:])",
    re.ASCII | re.IGNORECASE,
)
_WRITTEN_BY_THE_COMMAND_RE = re.compile(
    r"(?:--basetemp[ =]|(?<![A-Za-z>-])>{1,2}) ?[^\s`>]+"
)
_TEMPORARY_PLACE_RE = re.compile(
    r"(?<![\w./~>-])(?:/private)?/tmp/|/var/folders/|[\\/]AppData[\\/]Local[\\/]Temp[\\/]"
    r"|\$\{?TMPDIR\b|%TE?MP%|\$env:TE?MP\b|[\\/]scratchpad[\\/]",
    re.IGNORECASE,
)


def _unreliable_line_notes(
    text: str, where: str, project: Path | None
) -> list[LintFinding]:
    """A note for each line with a masked clock time, and one for each that leads into a
    temporary folder. A path below `project` is the project's own, wherever that lies."""
    own = {str(project), project.as_posix()} if project is not None else set[str]()
    lines = blank_html_comments(text).splitlines()
    fenced = _fence_mask(lines)
    copied = {lineno for lineno, _ in _ledger_lines(text)["Safe to close"]}
    notes: list[LintFinding] = []
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        masked = _MASKED_TIME_RE.search(BACKTICK_RE.sub(" ", line))
        if masked is not None:
            notes.append(
                LintFinding(
                    where,
                    index + 1,
                    f"clock time with a masked digit: {masked.group(0)!r} (read it from "
                    "`date` or the file whose mtime it is, or leave it out)",
                    note=True,
                )
            )
        if index + 1 in copied:
            continue
        for path in own:
            line = line.replace(path, "")
        place = _TEMPORARY_PLACE_RE.search(_WRITTEN_BY_THE_COMMAND_RE.sub(" ", line))
        if place is not None:
            notes.append(
                LintFinding(
                    where,
                    index + 1,
                    f"the line leads into a temporary folder ({place.group(0)!r}), which "
                    "may be empty when this is read: copy what the receiver needs into "
                    "the task's folder and name it there",
                    note=True,
                )
            )
    return notes


# The status word is read from the first non-blank line of `## Status`, after an optional
# `**Status:**` label and the spaces after it. Read from anywhere in the section, `**Status:**
# done - shipped` passed beside a later line saying the build is not blocked. The word ends at
# the end of the line, a space, `.`, `:`, `,` or `*`, so `in-progressive` is not `in-progress`. A word
# wrapped in bold (`**ready-for-review.**`, as two research records under `docs/research/` open
# their Status) is read as the word.
_STATUS_LABEL = "**Status:**"
# Not `re.ASCII`: the found word is cut with `str.split`, which splits at any Unicode space, so
# the word's end reads the same spaces (a no-break space after an allowed word ends it).
_STATUS_WORD_RE = re.compile(
    rf"(?:{'|'.join(re.escape(status) for status in HANDOFF_STATUSES)})(?:$|[\s.:,*])"
)
# How many characters of the word it found a message quotes: a line is untrusted text.
_SHOWN_STATUS_CHARACTERS = 40


def _status_finding(body: list[tuple[int, str]], where: str) -> LintFinding | None:
    """The finding for a `## Status` body whose first non-blank line does not open with a status
    word, reported at that line (line 1 when the body has none); None when it does."""
    first = next(
        ((lineno, line.strip()) for lineno, line in body if line.strip()), None
    )
    if first is None:
        lineno, found = 1, "nothing"
    else:
        lineno, line = first
        if line.startswith(_STATUS_LABEL):
            line = line[len(_STATUS_LABEL) :].lstrip()
        line = line.removeprefix("**")
        if _STATUS_WORD_RE.match(line) is not None:
            return None
        words = line.split()
        found = (
            repr(words[0].strip("*")[:_SHOWN_STATUS_CHARACTERS]) if words else "nothing"
        )
    return LintFinding(
        where,
        lineno,
        f"'## Status' must state one of {'/'.join(HANDOFF_STATUSES)}, found {found}",
    )


# Where the hand-off template has a note say what it waits for, below the status line.
_BLOCKED_ON_RE = re.compile(r"(?:[-*+# ]|\d+[.)])*blocked on\b", re.IGNORECASE)
_LIST_ITEM_RE = re.compile(r"(?:[-*+]|\d+[.)])(?!\S)")
_HEADING_OR_LABEL_RE = re.compile(r"#{1,6}(?!\S)|\*\*")
# What the template leaves to fill in, in angle brackets; a link or an address in them is none.
_UNFILLED_RE = re.compile(r"<(?![^\s<>:@]*[:@][^\s<>]*>)[A-Za-z][^<>]*>")


def _blocked_reason(rest: str, below: Sequence[str]) -> str:
    """What a `## Status` body gives as the reason of its `blocked`: `rest`, the text behind the
    word, with the lines of `below` that Markdown joins to it, and the text of each `Blocked on:`
    line with the lines that belong to that one. To an item of a list belong the lines joined to
    it and the deeper ones, to a label or a heading all down to the next label or heading."""
    given = [rest]
    # Of the point that is read now: whether it gives the reason, whether it is an item of a list,
    # and its indentation. No line is deeper than the status line: a list right below it holds the
    # note's other points.
    counts, item, depth = True, True, float("inf")
    joined = True  # whether the line above is a line of text
    for line in below:
        text = line.strip()
        indent = len(line) - len(line.lstrip())
        asked = _BLOCKED_ON_RE.match(text)
        another = _HEADING_OR_LABEL_RE.match(text) or (
            item and (not joined or _LIST_ITEM_RE.match(text))
        )
        if asked is not None:
            counts, item, depth = True, _LIST_ITEM_RE.match(text) is not None, indent
            given.append(text[asked.end() :])
        elif text and indent <= depth and another:
            counts = False  # down to the next `Blocked on:` line
        elif counts:
            given.append(text)
        joined = bool(text)
    return " ".join(given)


def _blocked_note(body: list[tuple[int, str]], where: str) -> LintFinding | None:
    """The note for a `## Status` body that says `blocked` and gives no reason where one is looked
    for (`_blocked_reason`), so that its reader learns that the work stopped and not what would
    lift it; None for any other status.

    `_status_finding` has passed the body, so its first line with text opens with a status word.
    A NOTE for the count note's reason."""
    lines = [line.expandtabs(4) for _, line in body]
    first = next(at for at, line in enumerate(lines) if line.strip())
    status = lines[first].strip().removeprefix(_STATUS_LABEL).lstrip()
    # Any other status word stays in what is left, which then counts as a reason.
    rest = status.removeprefix("**").removeprefix("blocked")
    given = _blocked_reason(rest, lines[first + 1 :])
    if re.search(r"\w", _UNFILLED_RE.sub(" ", given)):
        return None
    return LintFinding(
        where,
        body[first][0],
        "NOTE: '## Status' says blocked with no reason behind the word or on a 'Blocked on:' "
        "line: write there what the work waits for",
        note=True,
    )


def lint_handoff(
    text: str,
    where: str,
    root: Path | None = None,
    *,
    ledgers: LessonsLedgers | None = None,
    resolver: AnchorResolver | None = None,
    project: Path | None = None,
) -> list[LintFinding]:
    """Lint ONE hand-off file. Pass `root` to resolve its anchors against git.

    Line 1 may carry a version label (`HANDOFF_SECTIONS_BY_VERSION`): the version decides
    which sections are required beyond the five, and a file with no label is held to the five.
    A label that is misplaced or mistyped is reported only when it names v2 or a later
    version, so a marker of the older kind, naming v1 or no version, never fails a note.

    A version in `HANDOFF_LINES_BY_VERSION` also needs its ledger lines, each in its form. Pass
    `ledgers` to check the lesson titles a note names against the learnings buffer; without
    them a title is judged by its form only, as without `root` no anchor is resolved.
    `lint_handoff_file` always passes them.

    A line that states a count and holds no backtick span draws a note, whatever the version
    and with no `root` needed (see "a count with no derivation" above), and so does a line that
    holds a clock time (see "a clock time with no derivation"), one whose time has a masked digit
    and one that leads into a temporary folder (see "a masked digit"), unless the path is one below
    `project`. So does a status `blocked` that gives no reason (`_blocked_note`).

    A run over several hand-offs passes one `resolver`, so git is asked once what the run asks
    once, and reads `resolver.not_checked` afterwards: a call that makes its own resolver has
    no way to tell its caller that git could not answer, and returns no note for it.
    """
    findings: list[LintFinding] = []
    sections, duplicates = _handoff_sections(text)
    version, label_findings = _handoff_version(text, where)
    findings.extend(label_findings)

    for name in HANDOFF_REQUIRED_SECTIONS:
        if name not in sections:
            findings.append(
                LintFinding(where, 1, f"missing required section '## {name}'")
            )
    for name in HANDOFF_SECTIONS_BY_VERSION[version]:
        body = sections.get(name)
        if body is None:
            findings.append(
                LintFinding(
                    where,
                    1,
                    f"missing required section '## {name}' "
                    f"(line 1 declares hand-off contract v{version})",
                )
            )
        elif not any(line.strip() for _, line in body):
            findings.append(LintFinding(where, 1, f"'## {name}' has no content"))
    findings.extend(_ledger_findings(text, where, version, ledgers))
    for name in duplicates:
        findings.append(
            LintFinding(
                where, 1, f"duplicate section '## {name}' (the second hides the first)"
            )
        )

    # Preconditions and verification must be runnable: a backticked command before its
    # '->', and the expected result after it. A prose state claim is the defect the
    # contract exists to stop -- it is exactly the unreliable brief that made hand-offs
    # need a contract -- and a claim that backticks only its result is still one.
    for name in HANDOFF_COMMAND_SECTIONS:
        bullets = _join_wrapped_bullets(sections.get(name, []))
        if name in sections and not bullets:
            findings.append(LintFinding(where, 1, f"'## {name}' has no entries"))
        for lineno, line in bullets:
            commands, _ = _command_spans(line)
            if not commands:
                findings.append(
                    LintFinding(
                        where,
                        lineno,
                        f"'## {name}' entry is prose, not a runnable command: "
                        f"{line.strip()[:60]!r}",
                    )
                )
            elif "->" not in line:
                findings.append(
                    LintFinding(
                        where,
                        lineno,
                        f"'## {name}' entry has no expected result (use '-> result'): "
                        f"{line.strip()[:60]!r}",
                    )
                )

    # Durable anchors must carry at least one git-resolvable reference. A hand-off whose
    # facts exist nowhere in git loses the work, not just the note.
    if "Durable anchors" in sections:
        anchors = [
            (lineno, token)
            for lineno, line in sections["Durable anchors"]
            for token in BACKTICK_RE.findall(line)
            if GIT_ANCHOR_RE.match(token.strip())
        ]
        if not anchors:
            findings.append(
                LintFinding(
                    where,
                    1,
                    "'## Durable anchors' has no git-resolvable reference "
                    "(branch, SHA, or path)",
                )
            )
        # Shape is not existence: `deadbee` and `does/not/exist` both match the shape, and
        # a pointer that does not resolve is the exact failure the contract prevents. But
        # this is a NOTE, deliberately -- any 7-40 char hex string is shape-identical to a
        # short SHA, so an identifier that merely looks like one would hard-fail forever,
        # and a validator whose own corpus fails trains authors to ignore it. Off by
        # default too: it shells out per anchor, so the caller opts in. Where git holds a
        # commit is judged the same way and for the same reason: a commit that only a backup
        # ref holds still resolves, so it is a note and never an error.
        if root is not None:
            asking = resolver if resolver is not None else AnchorResolver(root)
            for lineno, token in anchors:
                probe = _anchor_probe_token(token)
                if not probe:
                    continue
                message = _anchor_note(token, asking.classify(probe))
                if message is not None:
                    findings.append(LintFinding(where, lineno, message, note=True))

    if "Status" in sections:
        status = _status_finding(sections["Status"], where)
        if status is None:
            status = _blocked_note(sections["Status"], where)
        if status is not None:
            findings.append(status)
    findings.extend(_count_notes(text, where))
    findings.extend(_clock_time_notes(text, where))
    findings.extend(_unreliable_line_notes(text, where, project))
    return findings


# --- instructions: the bytes Codex loads at the root, against its budget -------------------
#
# Report-only: a file over the budget is a NOTE, never a failure, and only a
# file the check cannot read, an instruction file or the config, changes the exit, to the
# NOT CHECKED 2. Only the project's files spend the budget, and in a folder of a repository, such
# as a monorepo's service folder, those of the folders above it, up to the repository's top one,
# spend it first. Codex loads the global file whole, outside `project_doc_max_bytes`, so its
# bytes are reported on a line of their own, and a global file that cannot be read is a NOTE,
# since the verdict does not depend on it. The default budget is the caller's to pass: it is
# `service_index.SIZE_LIMIT`, and `service_index` imports this module, so importing it here would
# be circular.

INSTRUCTIONS_TARGET = "instructions"
INSTRUCTIONS_FILE = "AGENTS.md"
INSTRUCTIONS_OVERRIDE = "AGENTS.override.md"
# From this share of the budget on, a file that fits gets a NOTE: one rule more can be the one cut.
INSTRUCTIONS_NEAR_PERCENT = 95
CODEX_CONFIG = ".codex/config.toml"
CODEX_BUDGET_KEY = "project_doc_max_bytes"
CODEX_HOME_VARIABLE = "CODEX_HOME"
CONFIG_TRACKED = "tracked"
CONFIG_UNTRACKED = "untracked: this machine only"
CONFIG_UNANSWERED = "git could not answer whether it is tracked"
# A Markdown ATX heading: up to three spaces, one to six `#`, then a blank or the line's end.
_ATX_HEADING_RE = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
_SHOWN_VALUE_CHARS = 40
# What Rust's `str::trim` strips, the Unicode White_Space characters: Codex skips a global file
# that holds nothing else. `str.strip()` would also strip U+001C to U+001F, which Rust keeps.
_CODEX_WHITESPACE = (
    "\t\n\x0b\x0c\r \x85\xa0\u1680\u2000\u2001\u2002\u2003"
    "\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
)


@dataclass(frozen=True)
class InstructionsFile:
    """One instruction file Codex loads: its name as printed (relative to the project root, or
    under `$CODEX_HOME/` or `~/.codex/` for the global file, never a machine path), and its bytes
    on disk."""

    where: str
    data: bytes


@dataclass(frozen=True)
class InstructionFiles:
    """What Codex loads for a session started at the project root, as far as it could be read.

    `above` holds the files of the folders above the root (`_folders_above`), the repository's top
    folder first, which Codex reads before the root's own and out of the same budget. `found` is
    False only when nothing stands at the root's `AGENTS.override.md` or `AGENTS.md`:
    the target is then not found, as a missing data file is. `unreadable` holds the root's file and
    those above it that could not be read, as `(where, why)`: a file that cannot be measured is
    never measured as absent. `global_file` is loaded whole beside them, outside the budget, and
    `global_unreadable` is the global file that could not be read, as `(where, why)`, which
    withholds no verdict, since it spends none of the budget."""

    found: bool
    root_file: InstructionsFile | None
    global_file: InstructionsFile | None
    unreadable: tuple[tuple[str, str], ...]
    global_unreadable: tuple[str, str] | None = None
    above: tuple[InstructionsFile, ...] = ()


@dataclass(frozen=True)
class InstructionsBudget:
    """The budget the files are measured against. `configured` is True when the
    `.codex/config.toml` at `where` set it; `tracking` is how git holds that file when it is
    read, else None; `problem` is why a config that was read could not be used, the budget then
    being the default; `unreadable` is why a config that is present could not be read at all, and then no
    budget is known and the check gives no verdict."""

    size: int
    configured: bool
    tracking: str | None
    problem: str | None
    unreadable: str | None = None
    where: str = CODEX_CONFIG


def _folders_above(root: Path) -> tuple[tuple[Path, str], ...]:
    """The folders above `root` whose instruction files and configs Codex reads too, the
    repository's top folder, the nearest that holds `.git`, first, each with its path from `root`
    as printed (`../`). None when `root` is that folder, or when no folder above holds `.git`."""
    at = Path(os.path.abspath(root))
    found: list[tuple[Path, str]] = []
    while not _standing(at / ".git")[0]:
        if at.parent == at:
            return ()
        at = at.parent
        found.append((at, "../" * (len(found) + 1)))
    return tuple(reversed(found))


def _read_standing(path: Path) -> tuple[bool, bytes | None, str | None]:
    """Whether anything stands at `path`, its bytes, and why they cannot be read. A folder or a
    link that names nothing stands there (`_standing` finds it), and reading it then fails: it is
    a file that cannot be read, never an absent one. So is a pipe or a device, which is not opened."""
    there, blocked = _standing(path)
    if not there or blocked is not None:
        return there, None, blocked
    try:
        _refuse_a_pipe(path)
        return True, path.read_bytes(), None
    except OSError as error:
        return True, None, type(error).__name__


def _instructions_file(
    folder: Path, shown: str, is_global: bool
) -> tuple[bool, InstructionsFile | None, tuple[str, str] | None]:
    """The file Codex reads in `folder`, as whether one stands there, the file, and why it cannot
    be read. At the project root it is `AGENTS.override.md` whenever a file stands there, an
    empty one included, else `AGENTS.md`. In the global folder Codex takes the first of the two
    that holds more than whitespace, and none when both are blank, so this does too. A file that
    cannot be read is one wherever it stands (`_read_standing`)."""
    for name in (INSTRUCTIONS_OVERRIDE, INSTRUCTIONS_FILE):
        there, data, blocked = _read_standing(folder / name)
        if not there:
            continue
        where = f"{shown}{name}"
        if data is None:
            return True, None, (where, blocked or "OSError")
        if is_global and not data.decode("utf-8", "replace").strip(_CODEX_WHITESPACE):
            continue
        return True, InstructionsFile(where, data), None
    return False, None, None


def read_instruction_files(root: Path) -> InstructionFiles:
    """Read the instruction files Codex loads for a session started at `root`: the root's own
    file, those of the folders above it in its repository (`_folders_above`), and the global file in
    `$CODEX_HOME`, or in `~/.codex` when that variable is unset or empty. A nested folder's file is
    not read: a session at the root does not load it. The files above and the global one are looked
    for only when the root has a file of its own."""
    found, root_file, root_problem = _instructions_file(root, "", is_global=False)
    if not found:
        return InstructionFiles(False, None, None, ())
    configured = os.environ.get(CODEX_HOME_VARIABLE)
    if configured:
        home, shown = Path(configured), f"${CODEX_HOME_VARIABLE}/"
    else:
        home, shown = Path.home() / ".codex", "~/.codex/"
    _, global_file, global_problem = _instructions_file(home, shown, is_global=True)
    above = [
        _instructions_file(folder, prefix, is_global=False)
        for folder, prefix in _folders_above(root)
    ]
    problems = [problem for _, _, problem in above] + [root_problem]
    return InstructionFiles(
        True,
        root_file,
        global_file,
        tuple(problem for problem in problems if problem is not None),
        global_problem,
        tuple(file for _, file, _ in above if file is not None),
    )


def _config_tracking(root: Path) -> str:
    """Whether git tracks the project's Codex config: one `git ls-files` call, started as
    `AnchorResolver` starts git. A git that fails, cannot start or does not answer in time is
    an answer of its own, never tracked or untracked. For a work tree that only `GIT_DIR` leads to,
    the repository around it answers, or none, so an answer other than tracked names that variable
    (`unused_git_dir`), and tracked does where it may be that repository's (`another_git_dir`)."""
    try:
        done = subprocess.run(
            [
                find_program("git"),
                "-c",
                "core.fsmonitor=",
                "ls-files",
                "-z",
                "--",
                CODEX_CONFIG,
            ],
            cwd=root,
            capture_output=True,
            env=git_environment(),
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return CONFIG_UNANSWERED
    if done.returncode == 0 and done.stdout:
        return CONFIG_TRACKED + (unused_git_dir() if another_git_dir(root) else "")
    answer = CONFIG_UNTRACKED if done.returncode == 0 else CONFIG_UNANSWERED
    return f"{answer}{unused_git_dir()}"


def _config_table(data: bytes) -> tuple[dict[str, object] | None, str | None]:
    """The config's bytes parsed as TOML, or why they cannot be: not UTF-8, or not TOML. The
    parser's message names a line and a column, never a path."""
    try:
        return tomllib.loads(data.decode("utf-8")), None
    except UnicodeDecodeError:
        return None, "is not UTF-8 text"
    except tomllib.TOMLDecodeError as error:
        return None, f"does not parse as TOML ({error})"


def codex_budget(root: Path, default: int) -> InstructionsBudget:
    """The budget: `project_doc_max_bytes` from the nearest `.codex/config.toml` that sets it, the
    root's own, then those of the folders above it in its repository (`_folders_above`), else
    `default`. The first config that cannot be read or used ends the search (`_config_budget`)."""
    first: InstructionsBudget | None = None
    for folder, prefix in ((root, ""), *reversed(_folders_above(root))):
        budget = _config_budget(folder, f"{prefix}{CODEX_CONFIG}", default)
        if budget is None:
            continue
        if budget.configured or budget.problem or budget.unreadable:
            return budget
        first = first or budget
    return first or InstructionsBudget(default, False, None, None)


def _config_budget(folder: Path, where: str, default: int) -> InstructionsBudget | None:
    """The budget the `.codex/config.toml` of `folder`, printed as `where`, gives: its
    `project_doc_max_bytes`, tracked or not, else `default`; None when no such file is there. A
    config that is present but cannot be read (an `OSError`, a
    folder, a link that names nothing) is `unreadable`: its budget is unknown and may be smaller
    than the default, so no verdict may be given against it. A value of 0 is a budget
    of 0, as Codex reads it: its loader returns no project instructions at 0
    (`codex-rs/core/src/agents_md.rs`), so the whole file is past the cut. A config that
    is read but does not parse, or whose value is not an integer of 0 or more (a boolean is none,
    though Python counts it an `int`), leaves the default and says why. Codex loads a project's
    config only for a trusted project, which no file here can show, so the report says so beside a
    configured budget."""
    path = folder.joinpath(*CODEX_CONFIG.split("/"))
    there, data, blocked = _read_standing(path)
    if not there:
        return None
    if data is None:
        why = blocked or "OSError"
        return InstructionsBudget(default, False, None, None, why, where)
    tracking = _config_tracking(folder)
    table, problem = _config_table(data)
    if table is None:
        return InstructionsBudget(default, False, tracking, problem, None, where)
    value = table.get(CODEX_BUDGET_KEY)
    if value is None:
        return InstructionsBudget(default, False, tracking, None, None, where)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return InstructionsBudget(value, True, tracking, None, None, where)
    shown = repr(value)[:_SHOWN_VALUE_CHARS]
    return InstructionsBudget(
        default,
        False,
        tracking,
        f"sets {CODEX_BUDGET_KEY} to {shown}, which is not an integer of 0 or more",
        None,
        where,
    )


def instruction_headings(data: bytes) -> list[tuple[int, str]]:
    """Every `#` heading of an instruction file as `(line, text)` (a setext heading is not read),
    one inside a fenced block left out (a `#` comment in a shell example is none). Lines are
    numbered as git numbers them, on the newline alone, so they match the byte offsets
    `instructions_cut` counts."""
    lines = newline_lines(data.decode("utf-8-sig", errors="replace"))
    fenced = fence_mask(lines)
    return [
        (index + 1, line.strip())
        for index, line in enumerate(lines)
        if not fenced[index] and _ATX_HEADING_RE.match(line) is not None
    ]


def instructions_cut(data: bytes, budget: int) -> int | None:
    """The line of the root file that holds the budget's last byte, or None when it fits.

    Bytes, never characters: Codex counts the bytes on disk, a carriage return and a three-byte
    character included. The line is 1 plus the newlines before that byte, so a line whose own
    newline is the last byte is the cut line, and so is a heading whose first byte is. A budget of
    0 holds no byte: the cut is line 1, and the whole file is lost."""
    if len(data) <= budget:
        return None
    return data.count(b"\n", 0, max(budget - 1, 0)) + 1


def instructions_report(
    files: InstructionFiles, budget: InstructionsBudget
) -> tuple[list[str], list[LintFinding]]:
    """The report of instruction files read in full: its lines, then its NOTEs, each a finding
    that never fails the run. The root file is measured against what the files above it, each on a
    line of its own, leave of the budget, and the verdict is on the sum; the global file's bytes
    stand on a line of their own, outside it, since Codex loads that file whole and spends
    `project_doc_max_bytes` on project files only, and a global file that cannot be read is a NOTE
    beside the verdict. A sum that fits says how many bytes are left, with a NOTE from
    INSTRUCTIONS_NEAR_PERCENT on. Every `#` heading from the cut line on is listed, the heading on
    the cut line among them: its section is lost. At a budget of 0 the cut is
    before line 1, and every heading is listed."""
    root_file = files.root_file
    if root_file is None:
        raise ValueError("a report needs the root file read in full")
    spent = sum(len(file.data) for file in files.above)
    total = spent + len(root_file.data)
    lines = [
        f"{INSTRUCTIONS_TARGET}: {root_file.where}: {len(root_file.data)} bytes",
        *(
            f"{INSTRUCTIONS_TARGET}: {file.where}: {len(file.data)} bytes, read before it out "
            "of the same budget"
            for file in files.above
        ),
    ]
    if files.global_file is not None:
        lines.append(
            f"{INSTRUCTIONS_TARGET}: global file {files.global_file.where}: "
            f"{len(files.global_file.data)} bytes, loaded whole and not counted in "
            f"{CODEX_BUDGET_KEY}"
        )
    lines.append(_budget_line(budget))
    findings: list[LintFinding] = []
    if files.global_unreadable is not None:
        global_where, why = files.global_unreadable
        findings.append(
            LintFinding(
                global_where,
                1,
                f"NOTE: the global file {global_where} cannot be read ({why}), so its bytes "
                f"are not reported; it spends none of {CODEX_BUDGET_KEY}, so the verdict "
                "stands",
                note=True,
            )
        )
    if budget.problem is not None:
        findings.append(
            LintFinding(
                budget.where,
                1,
                f"NOTE: {budget.where} {budget.problem}, so the budget is Codex's default, "
                f"{budget.size} bytes",
                note=True,
            )
        )
    verdict = f"{INSTRUCTIONS_TARGET}: {total} of {budget.size} bytes, "
    if total <= budget.size:
        room = budget.size - total
        lines.append(f"{verdict}fits, {room} bytes left")
        if total and total * 100 >= budget.size * INSTRUCTIONS_NEAR_PERCENT:
            findings.append(
                LintFinding(
                    root_file.where,
                    1,
                    f"NOTE: {root_file.where}{' with the files above it' if spent else ''} is near "
                    f"Codex's budget: {room} bytes left, and a rule that goes past them is cut",
                    note=True,
                )
            )
        return lines, findings
    left = max(budget.size - spent, 0)
    cut_line = instructions_cut(root_file.data, left) or 1
    where = root_file.where
    if left > 0:
        ends = f"the budget ends on {where} line {cut_line}"
        gets = f"gets it only up to line {cut_line}"
        listed = "listed from there on"
    else:
        ends = f"the budget ends before {where} line {cut_line}"
        gets = (
            "gets none of it, since the files above it spend the whole budget"
            if spent
            else "gets none of it at a budget of 0"
        )
        listed = "listed"
    lines.append(f"{verdict}over by {total - budget.size}: {ends}")
    lost = [
        (line, text)
        for line, text in instruction_headings(root_file.data)
        if line >= cut_line
    ]
    lines.extend(
        f"{INSTRUCTIONS_TARGET}: cut heading: {where}:{line}: {text}"
        for line, text in lost
    )
    findings.append(
        LintFinding(
            where,
            cut_line,
            f"NOTE: {where}{' with the files above it' if spent else ''} is "
            f"{total - budget.size} bytes over Codex's budget: a session started "
            f"{'in this folder' if spent else 'at the root'} {gets}, and the {len(lost)} "
            f"heading(s) {listed} are cut",
            note=True,
        )
    )
    return lines, findings


def _budget_line(budget: InstructionsBudget) -> str:
    stated = f"{INSTRUCTIONS_TARGET}: budget {budget.size} bytes, "
    config = f"{budget.where} ({budget.tracking})"
    if budget.configured:
        return (
            f"{stated}from {config}; a project's config applies only when the project is "
            "trusted"
        )
    if budget.problem is not None:
        return f"{stated}measured against Codex's default: {config} could not be used"
    if budget.tracking is not None:
        return f"{stated}Codex's default: {config} sets no {CODEX_BUDGET_KEY}"
    return f"{stated}Codex's default"


# --- targets ------------------------------------------------------------------------------

# The public target names that `lint all` runs. `plans` is a target of the command and not here
# (`plans_lint`): it reads `.specs/`, and it is report-only. `instructions` lints no `.ai/` file: it
# measures the instruction file Codex loads at the root against its byte budget.
LINT_TARGETS: tuple[str, ...] = (
    "learnings",
    "changelog",
    "hypotheses",
    "handoffs",
    INSTRUCTIONS_TARGET,
)

_FILE_TARGETS: dict[str, str] = {
    "learnings": ".ai/learnings.md",
    "changelog": ".ai/ai-changelog.md",
    "hypotheses": ".ai/improvement-hypotheses.md",
}
_HANDOFF_DIR = ".ai/handoffs"


def target_path(target: str, root: Path) -> Path:
    """Filesystem path of a lint target inside `root`.

    Raises on an unknown name rather than defaulting. Argparse `choices` guards the CLI,
    but these are library functions: a target added to `LINT_TARGETS` without a path here
    would otherwise resolve silently to the wrong file.
    """
    if target == "handoffs":
        return root.joinpath(*_HANDOFF_DIR.split("/"))
    if target == INSTRUCTIONS_TARGET:
        # The name the target is known by; an `AGENTS.override.md` beside it is read instead
        # (`read_instruction_files`).
        return root / INSTRUCTIONS_FILE
    relative = _FILE_TARGETS.get(target)
    if relative is None:
        raise ValueError(f"unknown lint target: {target!r}")
    return root.joinpath(*relative.split("/"))


_FILE_LINTS = {
    "learnings": lint_learnings,
    "changelog": lint_changelog,
    "hypotheses": lint_hypotheses,
}


def lint_file(
    target: str, text: str, where: str, since: date | None
) -> list[LintFinding]:
    """Dispatch one of the three data files to its lint. Raises on any other target.

    The changelog's findings begin with a note that names the file read: a project also keeps
    a `CHANGELOG.md`, and a pass would else read as if it covered that one.
    """
    lint = _FILE_LINTS.get(target)
    if lint is None:
        raise ValueError(f"not a data-file lint target: {target!r}")
    findings = lint(text, where, since)
    if target == "changelog":
        only = f"this lint reads {_FILE_TARGETS[target]} only; a separate CHANGELOG.md "
        only += "is not read"
        findings.insert(0, LintFinding(where, 1, only, note=True))
    return findings


def handoff_files(root: Path) -> list[Path]:
    """Every hand-off in `.ai/handoffs/`, sorted, `README.md` excluded.

    Empty when the directory is missing: a project with no hand-offs yet is not an error.
    `README.md` is the one exception to "every `*.md`", since a directory note is not a
    hand-off.
    """
    directory = target_path("handoffs", root)
    if not directory.is_dir():
        return []
    return [
        path
        for path in sorted(directory.glob("*.md"))
        if path.name.lower() != "readme.md"
    ]


def _buffer_titles(text: str) -> frozenset[str]:
    """Every `### ` heading of a learnings file outside a fence, its whitespace collapsed.

    Read with `startswith`, not the entry pattern, which a heading of many spaces turns
    quadratic. An entry above the first `## ` counts: its title is in the file all the same. A
    heading without `[` is no entry but is kept here: a `Lessons:` title always
    opens with its date bracket, so such a heading can never match one. Lines are the store's
    one line model, the inventory's: the text as `read_text` gives it, split on the newline
    alone (`newline_lines`), so a line separator or a form feed inside a line ends nothing, and
    the titles are the ones the inventory lists.
    """
    lines = newline_lines(text)
    fenced = _fence_mask(lines)
    return frozenset(
        " ".join(line[4:].split())
        for index, line in enumerate(lines)
        if not fenced[index] and line.startswith("### ")
    )


def read_lessons_ledgers(root: Path) -> LessonsLedgers:
    """The learnings store's titles and the last drain, read from the project at `root`.

    File reads and no process started, so the default lint stays offline. The store is the one
    listing `read_learnings_store` gives; a missing legacy buffer is no finding when the store's
    folder is there. A store that cannot be read in full, or no store at all, is a finding only
    for a note that names titles; a changelog that cannot be read records no drain, which holds
    every title to the store.
    """
    store = read_learnings_store(root)
    titles: frozenset[str] | None = None
    unreadable = ""
    if not store.found:
        unreadable = (
            f"the learnings store cannot be read (no {_FILE_TARGETS['learnings']} and no "
            f"{LEARNINGS_STORE_DIR}/)"
        )
    elif store.unreadable:
        unreadable = "; ".join(
            f"{where} cannot be read ({why})" for where, why in store.unreadable
        )
    else:
        titles = frozenset[str]().union(
            *(_buffer_titles(text) for _, text in store.texts)
        )
    try:
        changelog = read_text(target_path("changelog", root))
    except OSError:
        return LessonsLedgers(titles, None, unreadable)
    return LessonsLedgers(titles, _last_drain(parse_blocks(changelog)), unreadable)


# A note whose version has a `Task:` line is named for its task, `<YYYY-MM-DD>-<slug>.md`, or
# `<YYYY-MM-DD>-<slug>--<part>.md` for a second note of the task on one day, so one search for
# the slug finds every note. A slug never holds `--`, so either name gives the slug back. Only a
# file has a name: the shipped template and stub are linted as text, under names no slug fits,
# so the rule lives here and not in `lint_handoff`. A name is cut with slices, and both patterns
# are of bounded length.
_HANDOFF_NAME_DAY_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_HANDOFF_NAME_PART_RE = re.compile(r"[a-z0-9]{1,12}")
_HANDOFF_NAME_SUFFIX = ".md"


def _handoff_name_day(name: str) -> str | None:
    """The calendar date a hand-off's file name opens with, as written, or None."""
    day = _HANDOFF_NAME_DAY_RE.match(name)
    if day is None or _parse_date(*day.groups()) is None:
        return None
    return day.group(0)


def _handoff_name_fits(name: str, slug: str) -> bool:
    """`<YYYY-MM-DD>-<slug>.md`, or `<YYYY-MM-DD>-<slug>--<part>.md` with `<part>` 1 to 12
    lowercase letters or digits."""
    day = _handoff_name_day(name)
    if day is None or not name.endswith(_HANDOFF_NAME_SUFFIX):
        return False
    rest = name[len(day) : -len(_HANDOFF_NAME_SUFFIX)]
    if rest == f"-{slug}":
        return True
    part = rest.removeprefix(f"-{slug}--")
    return part != rest and _HANDOFF_NAME_PART_RE.fullmatch(part) is not None


def _handoff_name_findings(text: str, name: str, where: str) -> list[LintFinding]:
    """A finding when a note's file name does not carry the slug of its `Task:` line.

    Only a version that asks for a `Task:` line is judged, so an older note keeps its name. A
    `Task:` line that is missing, repeated or malformed has its own finding already, and the
    name is not judged against it: one slip is one finding.
    """
    version, _ = _handoff_version(text, where)
    if "Task" not in HANDOFF_LINES_BY_VERSION.get(version, ()):
        return []
    task = _ledger_lines(text)["Task"]
    if len(task) != 1 or _ledger_value_problem("Task", task[0][1]) is not None:
        return []
    lineno, slug = task[0]
    if _handoff_name_fits(name, slug):
        return []
    day = _handoff_name_day(name) or "<YYYY-MM-DD>"
    return [
        LintFinding(
            where,
            lineno,
            f"the file name must be '{day}-{slug}.md', the date and then the slug on the "
            f"'Task:' line, or '{day}-{slug}--<part>.md' for a second note of the task that "
            "day, <part> being 1 to 12 lowercase letters or digits",
        )
    ]


def lint_handoff_file(
    path: Path,
    root: Path,
    resolve_anchors: bool = False,
    *,
    resolver: AnchorResolver | None = None,
) -> list[LintFinding]:
    """Lint ONE hand-off file, labelled by its path relative to `root`.

    The single place a file becomes findings: the directory run calls it once per file and
    `lint handoffs FILE` calls it once, so the shortcut cannot report a different truth
    than the full run does for that file. It does not skip a README -- that exclusion
    belongs to the directory walk, and naming a file is a deliberate act. It reads the
    learnings store and the changelog under `root` here too, so both runs judge a lesson
    title by the same ledgers. A note whose version asks for a `Task:` line is judged by
    its file name here as well, since only a file has one.

    `resolver` is the run's `AnchorResolver`, read only under `resolve_anchors`; see
    `lint_handoff` for why a caller that wants to know whether git answered passes one.
    """
    text = read_text(path)
    where = display_path(path, root)
    findings = lint_handoff(
        text,
        where,
        root if resolve_anchors else None,
        ledgers=read_lessons_ledgers(root),
        resolver=resolver,
        project=root,
    )
    return findings + _handoff_name_findings(text, path.name, where)


def lint_handoff_dir(
    root: Path,
    resolve_anchors: bool = False,
    *,
    resolver: AnchorResolver | None = None,
) -> tuple[list[LintFinding], int]:
    """Lint every hand-off in `.ai/handoffs/`. Returns `(findings, files scanned)`.

    A missing directory is a NO-OP, never an error: a project with no hand-offs yet must
    not fail its lint. Every `*.md` is linted -- upstream gates on an opt-in marker because
    it has pre-contract files on disk, whereas an adopter starts clean and a lint that
    silently passes everything is worse than none. `README.md` is the one exception, since
    a directory note is not a hand-off.

    A version label on line 1 chooses which sections a note needs; it never makes this walk
    skip one. The files of one directory run share one `AnchorResolver`, the caller's when
    it passes one.
    """
    findings: list[LintFinding] = []
    paths = handoff_files(root)
    if resolve_anchors and resolver is None:
        resolver = AnchorResolver(root)
    for path in paths:
        findings += lint_handoff_file(path, root, resolve_anchors, resolver=resolver)
    return findings, len(paths)


# --- hand-off document digests (`lint handoffs FILE --check-digests`) ----------------------
#
# A note records, under `## Durable anchors`, the sha256 of each document its receiver must
# read and must not change, one `- Digest: `<path>` `sha256:<hex>`` bullet each, so the
# receiver learns by one command that an input moved under it. The digest is taken over the
# bytes with every CRLF read as LF, a lone CR and a byte-order mark kept: the rule the
# scaffold applies to the hand-off template (`scaffold._same_once_lf`), because a checkout
# that converts line endings has edited nothing and one text must give one digest on every
# platform. A digest binds bytes, not meaning: an unchanged one says the document is the one
# the note was written against, never that the note is still right about it.
#
# Only a run that names one note and passes the flag reads these lines, so no note turns red
# in a run that existed before them; a directory run would report every closed note whose
# documents have since moved on. Nothing here starts a process or writes: the note and the
# regular files its lines name are read. A path that is absolute, climbs through `..` or
# holds an empty segment or a `:` is never followed, and `/` and `\` both separate segments
# on every platform, so one text names one file whichever system reads it.

DIGEST_KEY = "digest:"
DIGEST_FORM = "- Digest: `<path>` `sha256:<64 hex digits>`"
_DIGEST_VALUE_RE = re.compile(r"sha256:([0-9A-Fa-f]{64})")
_DRIVE_RE = re.compile(r"[A-Za-z]:")
_PATH_SEPARATOR_RE = re.compile(r"[/\\]")
_SHOWN_DIGEST_DIGITS = 12

DigestState = Literal["unchanged", "changed", "unmeasured"]


@dataclass(frozen=True)
class DigestLine:
    """One `Digest:` bullet of a note's Durable anchors, as written.

    Well formed when `problem` is empty: `path` is then the path as written and `value` the
    recorded digest, lowercased. Otherwise `problem` says what is wrong and `value` is empty.
    """

    line: int
    path: str
    value: str
    problem: str


@dataclass(frozen=True)
class DigestResult:
    """What the check found for one `Digest:` line. `path` is `None` when the line is not in
    the form, so no document was named."""

    where: str
    line: int
    path: str | None
    state: DigestState
    message: str


def document_digest(data: bytes) -> str:
    """The lowercase sha256 hex of `data` with every CRLF read as LF."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def format_digest_line(path: str, digest: str) -> str:
    """The `Digest:` bullet that records `digest` for `path`, in the form the check reads."""
    return f"- Digest: `{path}` `sha256:{digest.lower()}`"


def digest_path_segments(path: str) -> tuple[str, ...]:
    """The segments `path` names, with `/` and `\\` both a separator.

    Windows reads either as a separator and POSIX only `/`, so a path split on `/` alone
    names two files. The rule and the read both split here, so one text names one file on
    every platform.
    """
    return tuple(_PATH_SEPARATOR_RE.split(path))


def digest_path_problem(path: str) -> str | None:
    """Why `path` cannot name a document inside the project root, or `None` when it can.

    Judged on the text alone, over the segments `digest_path_segments` gives, so the answer
    is the same on every platform: no absolute path in POSIX, drive or UNC form, and no
    segment that is empty, is `..` or holds `:`, wherever in the path it sits. A `:` is
    what makes a drive, and on NTFS a stream name.
    """
    if not path:
        return "is empty"
    if path.startswith(("/", "\\")) or _DRIVE_RE.match(path) is not None:
        return "is absolute"
    segments = digest_path_segments(path)
    if "" in segments:
        return "holds an empty segment"
    if ".." in segments:
        return "holds a '..' segment"
    if any(":" in segment for segment in segments):
        return "holds a ':' (a drive or a stream name)"
    return None


def read_document_digest(root: Path, path: str) -> tuple[str | None, str]:
    """`(digest, "")` for the regular file `path` names under `root`, else `(None, why)`.

    A path that `digest_path_problem` refuses is never joined to `root`, whoever calls, so
    no spelling of it reaches a file outside the root. Only a regular file is opened, so a
    folder, a pipe or a device is "not a regular file" and a read never blocks; a read that
    fails is named by its error class.
    """
    problem = digest_path_problem(path)
    if problem is not None:
        return None, f"the path {problem}"
    target = root.joinpath(*digest_path_segments(path))
    try:
        if not target.exists():
            return None, "no such file"
        if not target.is_file():
            return None, "not a regular file"
        return document_digest(target.read_bytes()), ""
    except OSError as error:
        return None, type(error).__name__


def _digest_bullet(lineno: int, rest: str) -> DigestLine:
    """Read what follows a bullet's `Digest:` key: exactly two backtick spans, the path and
    the value.

    Any other count is a line not in the form, so a line that names a second document is
    never read as if it named one.
    """
    spans = [span.strip() for span in BACKTICK_RE.findall(rest)]
    if len(spans) != 2:
        return DigestLine(
            lineno,
            "",
            "",
            "a 'Digest:' line needs one path and one value, each in backticks, and nothing "
            f"else in backticks: {DIGEST_FORM}",
        )
    path, value = spans[0], spans[1]
    match = _DIGEST_VALUE_RE.fullmatch(value)
    if match is None:
        return DigestLine(
            lineno,
            path,
            "",
            "the 'Digest:' value is not 'sha256:' and 64 hexadecimal digits: "
            f"{DIGEST_FORM}",
        )
    problem = digest_path_problem(path)
    if problem is not None:
        return DigestLine(
            lineno,
            path,
            "",
            f"the 'Digest:' path `{path}` {problem}; it must be relative to the project "
            "root and stay inside it",
        )
    return DigestLine(lineno, path, match.group(1).lower(), "")


def read_digest_lines(text: str) -> tuple[DigestLine, ...]:
    """Every `Digest:` bullet of one note's `## Durable anchors`, in file order.

    A line in a code fence or an HTML comment is an example, never a recorded digest. The
    key is read in any letter case, and a bullet may wrap as a command bullet does.
    """
    sections, _ = _handoff_sections(text)
    fenced = _fence_mask(blank_html_comments(text).splitlines())
    body = [
        (lineno, line)
        for lineno, line in sections.get("Durable anchors", [])
        if not fenced[lineno - 1]
    ]
    found: list[DigestLine] = []
    for lineno, bullet in _join_wrapped_bullets(body):
        rest = bullet.lstrip()[2:].lstrip()
        if rest[: len(DIGEST_KEY)].lower() == DIGEST_KEY:
            found.append(_digest_bullet(lineno, rest[len(DIGEST_KEY) :]))
    return tuple(found)


def check_handoff_digests(
    text: str, where: str, root: Path
) -> tuple[DigestResult, ...]:
    """Recompute each `Digest:` line of one note against the files under `root`.

    One result per line, in file order. An empty tuple means the note records no digest, so
    no document was compared: the caller must not read it as a pass.
    """
    results: list[DigestResult] = []
    for entry in read_digest_lines(text):
        if entry.problem:
            results.append(
                DigestResult(where, entry.line, None, "unmeasured", entry.problem)
            )
            continue
        now, why = read_document_digest(root, entry.path)
        if now is None:
            results.append(
                DigestResult(
                    where, entry.line, entry.path, "unmeasured", f"{entry.path}: {why}"
                )
            )
        elif now == entry.value:
            results.append(
                DigestResult(where, entry.line, entry.path, "unchanged", entry.path)
            )
        else:
            results.append(
                DigestResult(
                    where,
                    entry.line,
                    entry.path,
                    "changed",
                    "document changed since this note recorded its digest: "
                    f"{entry.path} (recorded {entry.value[:_SHOWN_DIGEST_DIGITS]}, "
                    f"now {now[:_SHOWN_DIGEST_DIGITS]})",
                )
            )
    return tuple(results)


# --- the other notes of a note's task (`lint handoffs FILE`) -------------------------------
#
# On 2026-12-10 a session followed a note whose check failed on two changed digests while three
# later notes of its task existed, and nothing in the failure named them. A note can be replaced
# with no digest changed too. So every run on one named note also names the note's task's other
# notes: the slug comes from the note's `Task:` line, and a note of the task is a file in
# `.ai/handoffs/` named `<YYYY-MM-DD>-<slug>.md` or
# `<YYYY-MM-DD>-<slug>--<part>.md`, the name the lint already requires of a v3 note. Names are
# compared and no other note is opened. A name's date orders days, never two notes of one day
# (one task has held nine): notes that share a later date are listed by name, which is not the
# order they were written in, and a note of the checked note's own day is named as such and
# never as newer. A folder that is there but cannot be listed is reported as such, never as a
# folder with no newer note. Only a name that fits the form is printed, so it holds digits,
# lowercase letters, `-` and `.`, nothing a terminal acts on, and the path shown is the fixed
# folder name and the file's name, never resolved: `Path.resolve()` raises `RuntimeError` on a
# link loop on Python 3.11, and a folder that links outside the root would show a path that
# does not exist under it.

SameTaskOrder = Literal["later", "same day"]


@dataclass(frozen=True)
class SameTaskNote:
    """Another note of the checked note's task: its path relative to the project root, the
    date its name carries, and whether that date is later than the checked note's or the
    same."""

    path: str
    day: str
    order: SameTaskOrder


@dataclass(frozen=True)
class SameTaskNotes:
    """What `same_task_notes` found.

    `notes` holds the later notes, latest date first and then by name, and after them the
    notes of the checked note's own day, by name. When `problem` is set nothing was looked for:
    `slug` is empty, `notes` is empty, `scanned` is 0 and `problem` says why. `line` is the
    note's `Task:` line, else 1. `folder` is `.ai/handoffs` as shown, and `scanned` is how many
    hand-offs it holds, README excluded: the surface the search read.
    """

    slug: str
    line: int
    notes: tuple[SameTaskNote, ...]
    folder: str
    scanned: int
    problem: str


def _is_same_file(first: Path, second: Path) -> bool:
    """Whether two paths name one file; a path that cannot be read, such as a dangling link
    or a link loop, names no file the other does."""
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def _task_slug_problem(tasks: list[tuple[int, str]]) -> str:
    """Why the `Task:` lines of a header block name no one task, or "" when they name one."""
    if not tasks:
        return "the note has no 'Task:' line above its first '## ' heading"
    if len(tasks) > 1:
        return f"the note has {len(tasks)} 'Task:' lines, so it names no one task"
    if not _task_slug_is_valid(tasks[0][1]):
        return "the note's 'Task:' line does not hold a task's slug"
    return ""


def handoff_listing_problem(root: Path) -> str:
    """Why `.ai/handoffs/` of `root` cannot be listed, or "" when it can or is not there.

    `handoff_files` reads a folder it cannot list as an empty one, which would make "no newer
    note", or "no hand-off note found", out of a listing that failed. A missing folder holds no
    note, so it is no problem.
    """
    try:
        with os.scandir(target_path("handoffs", root)):
            return ""
    except FileNotFoundError:
        return ""
    except OSError as error:
        return f"{_HANDOFF_DIR}/ could not be listed ({type(error).__name__})"


def same_task_notes(text: str, path: Path, root: Path) -> SameTaskNotes:
    """The other notes in `.ai/handoffs/` of the task the note at `path` names.

    `text` is that note's text. Its slug is read from the one `Task:` line of its header
    block, whatever its version label, and its day from the date its file name opens with. A
    note dated earlier is never named, nor the note itself, nor a file whose name does not fit
    the form for the slug.
    """
    folder = _HANDOFF_DIR
    tasks = _ledger_lines(text)["Task"]
    line = tasks[0][0] if tasks else 1
    day = _handoff_name_day(path.name)
    problem = _task_slug_problem(tasks)
    if not problem and day is None:
        problem = "the note's file name does not open with a YYYY-MM-DD date"
    if not problem:
        problem = handoff_listing_problem(root)
    if problem or day is None:
        return SameTaskNotes("", line, (), folder, 0, problem)
    files = handoff_files(root)
    slug = tasks[0][1]
    later: list[SameTaskNote] = []
    same_day: list[SameTaskNote] = []
    for candidate in files:
        other = _handoff_name_day(candidate.name)
        if (
            other is None
            or other < day
            or not _handoff_name_fits(candidate.name, slug)
            or _is_same_file(candidate, path)
        ):
            continue
        shown = f"{folder}/{candidate.name}"
        if other > day:
            later.append(SameTaskNote(shown, other, "later"))
        else:
            same_day.append(SameTaskNote(shown, other, "same day"))
    later.sort(key=lambda note: note.path)
    later.sort(key=lambda note: note.day, reverse=True)
    same_day.sort(key=lambda note: note.path)
    return SameTaskNotes(slug, line, (*later, *same_day), folder, len(files), "")


# --- hand-off command listing (`lint handoffs --list-commands`) ---------------------------
#
# A LISTING, not a run mode. A hand-off's commands are another session's text, running one
# needs a shell, and the content-safety suite pins `shell=True` to a single site that is not
# this module -- so nothing below builds a process. What it gives the author is what the
# contract asks for before a hand-off ships: every command laid out with its placeholders
# visible, so each can be given a stand-in and the ones that neither write nor bill run by
# hand in the shell the receiver will use.

# A placeholder is a name right inside angle brackets: words of letters, digits, `_`, `.`
# and `-`, one space between words -- the kit spells its own `<project root>`, and section
# 9 says every placeholder gets a stand-in. A space just inside a bracket is not a name, so
# a redirect such as `sort < in.txt > out.txt` is not a placeholder.
_PLACEHOLDER_NAME = r"[A-Za-z_][A-Za-z0-9_.-]*(?: [A-Za-z0-9_.-]+)*"
HANDOFF_PLACEHOLDER_RE = re.compile(rf"<({_PLACEHOLDER_NAME})>")
_STAND_IN_NAME_RE = re.compile(_PLACEHOLDER_NAME)


@dataclass(frozen=True)
class HandoffCommand:
    """One command a hand-off asks its receiver to run, as the listing reports it.

    `command` and `expected` have the stand-ins applied; `unresolved` names the
    placeholders in the command that no stand-in filled, so the command cannot be run as
    printed. `line` is the line the bullet starts on.
    """

    line: int
    section: str
    command: str
    expected: str
    unresolved: tuple[str, ...]


def parse_stand_ins(items: Sequence[str]) -> dict[str, str]:
    """`NAME=VALUE` pairs from the command line as `{NAME: VALUE}`.

    A repeated name keeps its last value. Raises `ValueError` on a pair that could never
    fill a placeholder -- no `=`, an empty value, or a name that cannot be written
    `<NAME>` -- because a stand-in that silently fills nothing leaves a command marked
    UNRESOLVED for no visible reason.
    """
    stand_ins: dict[str, str] = {}
    for item in items:
        name, separator, value = item.partition("=")
        if not separator or not value or _STAND_IN_NAME_RE.fullmatch(name) is None:
            raise ValueError(
                "--stand-in must be NAME=VALUE with a bare placeholder name, "
                f"got {ascii(item)}"
            )
        stand_ins[name] = value
    return stand_ins


def _fill(text: str, stand_ins: Mapping[str, str]) -> str:
    return HANDOFF_PLACEHOLDER_RE.sub(
        lambda match: stand_ins.get(match.group(1), match.group(0)), text
    )


def handoff_commands(text: str, stand_ins: Mapping[str, str]) -> list[HandoffCommand]:
    """Every command in a hand-off's Preconditions and Verification, in file order.

    Read through the SAME section, bullet and command readers the lint uses, so the
    listing shows exactly the commands the lint accepts. A bullet with no backticked
    command before its arrow is prose: the lint reports it, and there is nothing in it to
    list.
    """
    sections, _ = _handoff_sections(text)
    found: list[HandoffCommand] = []
    for name in HANDOFF_COMMAND_SECTIONS:
        for lineno, bullet in _join_wrapped_bullets(sections.get(name, [])):
            commands, arrow = _command_spans(bullet)
            expected = (
                _fill(bullet[arrow + 2 :].strip(), stand_ins) if arrow != -1 else ""
            )
            for span in commands:
                raw = span.group(1).strip()
                names = HANDOFF_PLACEHOLDER_RE.findall(raw)
                unresolved = tuple(
                    dict.fromkeys(n for n in names if n not in stand_ins)
                )
                found.append(
                    HandoffCommand(
                        lineno, name, _fill(raw, stand_ins), expected, unresolved
                    )
                )
    return found


def format_handoff_commands(
    where: str, commands: Sequence[HandoffCommand]
) -> list[str]:
    """One file's listing: a header line, then one line per command.

    Each entry reads `where:line: Section: [UNRESOLVED <NAME>] `command` -> result`.
    `UNRESOLVED` leads the entry rather than trailing it, because a long command pushes a
    trailing mark off the screen and it is the one thing the reader must not miss.
    """
    unresolved = sum(1 for command in commands if command.unresolved)
    lines = [f"FILE: {where}  commands={len(commands)}  unresolved={unresolved}"]
    for command in commands:
        mark = ""
        if command.unresolved:
            names = " ".join(f"<{name}>" for name in command.unresolved)
            mark = f"UNRESOLVED {names} "
        expected = command.expected or "(no expected result stated)"
        lines.append(
            f"{where}:{command.line}: {command.section}: {mark}"
            f"`{command.command}` -> {expected}"
        )
    return lines


# --- entry inventory (`--list-entries`) ---------------------------------------------------

_LIST_ENTRY_RE = re.compile(r"^### (.*)$", re.MULTILINE)
_LIST_SECTION_RE = re.compile(r"^## (.+)$", re.MULTILINE)


def _numbered(pattern: re.Pattern[str], text: str) -> list[tuple[int, str]]:
    return [
        (text.count("\n", 0, m.start()) + 1, m.group(1)) for m in pattern.finditer(text)
    ]


def inventory(text: str, where: str) -> list[str]:
    """A learnings file's per-section counts plus every `line<TAB>title`.

    An entry is a `### [` heading outside a fenced block and a section a `## ` heading outside
    one, as `learning_entries` reads them, so a fenced example and a heading
    without `[` are neither counted nor listed. Lines are numbered on the newline alone, as git
    numbers them. The changelog and the hypotheses ledger, whose entries open with no bracket,
    are listed by `heading_inventory`.
    """
    lines = newline_lines(text)
    fenced = fence_mask(lines)
    sections = [
        (index + 1, line[len("## ") :])
        for index, line in enumerate(lines)
        if not fenced[index] and line.startswith("## ") and line[len("## ") :]
    ]
    return _inventory_lines(text, where, learning_entries(text), sections)


def heading_inventory(text: str, where: str) -> list[str]:
    """The changelog's or the hypotheses ledger's per-section counts plus every
    `line<TAB>title`: every `### ` and `## ` line, for eyeballing a file's contents."""
    return _inventory_lines(
        text, where, _numbered(_LIST_ENTRY_RE, text), _numbered(_LIST_SECTION_RE, text)
    )


def _inventory_lines(
    text: str,
    where: str,
    entries: list[tuple[int, str]],
    sections: list[tuple[int, str]],
) -> list[str]:
    lines = [
        f"FILE: {where}  lines={text.count(chr(10)) + 1}  "
        f"entries={len(entries)}  sections={len(sections)}"
    ]
    # An entry above the first section is counted in the total but belongs to no section,
    # so without this row the per-section counts silently fail to add up to it.
    orphans = sum(1 for line, _ in entries if not sections or line < sections[0][0])
    if orphans:
        lines.append(f"  (above the first section)  entries={orphans}")
    bounds = [line for line, _ in sections] + [10**9]
    for index, (line, name) in enumerate(sections):
        count = sum(
            1 for entry_line, _ in entries if line < entry_line < bounds[index + 1]
        )
        lines.append(f"  ## {name}  (line {line})  entries={count}")
    lines.append("--- ENTRIES ---")
    lines += [f"{line}\t{title}" for line, title in entries]
    return lines


# --- `audit-skills` -----------------------------------------------------------------------

SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKILL_TYPES: frozenset[str] = frozenset({"task", "reference", "review", "workflow"})
# Spec limits, not project policy: a description over the per-skill cap is rejected, and a
# description plus when_to_use over the listing cap is silently truncated in the menu.
SPEC_DESCRIPTION_MAX = 1024
LISTING_CAP = 1536
# The cap the skill-authoring skills teach: past this, detail belongs in `references/`.
MAX_SKILL_LINES = 500

# Machine-specific path shapes. The macOS and Linux home patterns are written as one
# alternation so this module's own source does not contain the literal string it bans.
PATH_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]"),
    re.compile(r"/(?:Users|home)/\w"),
    re.compile(r"projects/[a-z]--"),
)
# Lines that document the rule, and redaction or path-encoding fixtures, are the allowed
# matches. A fixture sits NEXT TO its redact/encode call, so the marker is searched in a
# window around the match rather than only on the matching line.
PATH_ALLOW_MARKERS: tuple[str, ...] = (
    "redact",
    "encode",
    "session_dir",
    "drive-letter",
    "machine-specific",
    "hardcoded",
)
PATH_ALLOW_WINDOW = 3
# How many allowed locations one NOTE names. The rest are counted, never dropped silently.
PATH_ALLOWED_LISTED = 5

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
# A path in backticks that a skill's page gives for one of the skill's own files: the path alone,
# so a command in backticks that holds one is not read.
_OWN_FILE_RE = re.compile(
    r"(?:\.{1,2}/)*(?:references|scripts|assets|templates|examples)/[\w./-]+\.\w+"
)
AUDITED_SUFFIXES: frozenset[str] = frozenset({".md", ".py", ".sh", ".txt", ".json"})

SEVERITIES: tuple[str, ...] = ("BLOCKER", "MAJOR", "MINOR", "NOTE", "INFO")

FrontmatterValue = str | dict[str, str]
Frontmatter = dict[str, FrontmatterValue]

_TOP_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(.*)$")
_NESTED_KEY_RE = re.compile(r"^\s+([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$")
_FOLD_MARKERS: frozenset[str] = frozenset({">", ">-", "|", "|-"})


@dataclass(frozen=True)
class AuditFinding:
    """One skill-audit result, at one of `SEVERITIES`."""

    severity: str
    skill: str
    message: str


def parse_frontmatter(text: str) -> tuple[Frontmatter | None, str | None]:
    """Bounded YAML-subset parse: flat keys, folded scalars, one nested level.

    Returns `(fields, error)`. An unparseable block means the body loads with EMPTY
    metadata, so `/name` still works while auto-matching dies silently. This parser does not
    see every such block: a quote that is never closed and a tab before a key at the top
    level pass here, and the host drops the whole header. `claude plugin validate` reports both.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, "no opening --- frontmatter delimiter"
    fields: Frontmatter = {}
    nested: str | None = None
    index, total = 1, len(lines)
    while index < total:
        line = lines[index]
        if line.strip() == "---":
            return fields, None
        if not line.strip() or line.lstrip().startswith("#"):
            index += 1
            continue
        top = _TOP_KEY_RE.match(line)
        if top is not None:
            key, value = top.group(1), top.group(2).strip()
            nested = None
            if value in _FOLD_MARKERS:
                folded: list[str] = []
                index += 1
                while index < total and (
                    not lines[index].strip() or lines[index].startswith((" ", "\t"))
                ):
                    if lines[index].strip() == "---":
                        break
                    folded.append(lines[index].strip())
                    index += 1
                fields[key] = " ".join(part for part in folded if part)
                continue
            if value == "":
                fields[key] = {}
                nested = key
            else:
                fields[key] = value.strip("\"'")
            index += 1
            continue
        child = _NESTED_KEY_RE.match(line)
        if child is not None and nested is not None:
            parent = fields.get(nested)
            if isinstance(parent, dict):
                parent[child.group(1)] = child.group(2).strip().strip("\"'")
        # Any other shape is tolerated: this is a bounded parser, and the model reviews
        # semantics. Only the delimiters are structural.
        index += 1
    return None, "no closing --- frontmatter delimiter"


def _text_field(fields: Frontmatter, key: str) -> str:
    value = fields.get(key)
    return value if isinstance(value, str) else ""


def has_skill_md(skill_dir: Path) -> bool:
    """Is there a `SKILL.md` with EXACTLY that name?

    `(skill_dir / "SKILL.md").exists()` is not this check: on Windows and on a default
    macOS volume it also answers True for `skill.md`, which the runtime will not load. The
    directory listing is the only case-exact test that behaves the same on all three.
    """
    try:
        return "SKILL.md" in {p.name for p in skill_dir.iterdir() if p.is_file()}
    except OSError:
        return False


def _path_findings(skill_dir: Path, name: str) -> list[AuditFinding]:
    """Machine-specific path shapes anywhere in a skill's shipped files.

    A match the marker window allows is not counted, but it is named in one NOTE: a skill
    that redacts or encodes paths carries a marker word throughout, so without the NOTE
    its zero would hide every path near one. A file reports one MAJOR, its first match the
    window does not allow, and is still read to its end, so the NOTE counts every allowed
    match and not only those above the MAJOR.
    """
    findings: list[AuditFinding] = []
    allowed: list[str] = []
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file() or path.suffix not in AUDITED_SUFFIXES:
            continue
        relative = path.relative_to(skill_dir).as_posix()
        lines = read_text(path).splitlines()
        reported = False
        for lineno, raw in enumerate(lines, start=1):
            if not any(pattern.search(raw) for pattern in PATH_PATTERNS):
                continue
            window = " ".join(
                lines[
                    max(0, lineno - 1 - PATH_ALLOW_WINDOW) : lineno + PATH_ALLOW_WINDOW
                ]
            ).lower()
            if any(marker in window for marker in PATH_ALLOW_MARKERS):
                allowed.append(f"{relative}:{lineno}")
                continue
            if reported:
                continue  # one MAJOR per file is enough signal
            reported = True
            findings.append(
                AuditFinding(
                    "MAJOR",
                    name,
                    f"hardcoded absolute path shape at {relative}:{lineno} "
                    "(machine-specific; derive it at runtime)",
                )
            )
    if allowed:
        findings.append(_allowed_paths_note(name, allowed))
    return findings


def _allowed_paths_note(name: str, allowed: list[str]) -> AuditFinding:
    """The NOTE naming the path-shaped lines the marker window allowed."""
    shown = ", ".join(allowed[:PATH_ALLOWED_LISTED])
    more = len(allowed) - PATH_ALLOWED_LISTED
    if more > 0:
        shown += f" (and {more} more)"
    return AuditFinding(
        "NOTE",
        name,
        f"{len(allowed)} path-shaped line(s) not counted, because a marker word such as "
        f"redact or encode is within {PATH_ALLOW_WINDOW} lines: {shown}; read each one, "
        "since a skill that redacts or encodes paths carries a marker word throughout",
    )


def _link_findings(skill_dir: Path, name: str, text: str) -> list[AuditFinding]:
    """Relative links in SKILL.md that point at nothing, ignoring fenced examples."""
    findings: list[AuditFinding] = []
    lines = text.splitlines()
    fenced = _fence_mask(lines)
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        for target in LINK_RE.findall(line):
            stripped = target.split("#")[0].strip()
            if not stripped or stripped.startswith(("http://", "https://", "mailto:")):
                continue
            if not (skill_dir / stripped).exists():
                findings.append(
                    AuditFinding(
                        "MAJOR", name, f"SKILL.md links to a missing file: {stripped}"
                    )
                )
    return findings


_LinkFault = Literal["no-file", "no-heading", "not-judged"]
_LINK_TITLE_RE = re.compile(r"""\s["'(].*""")


def _links_nowhere(
    page: Path, target: str, read: dict[Path, HeadingAddresses | None]
) -> _LinkFault | None:
    """What is wrong with this relative link of `page`: it leads to no file, or to a Markdown page
    without the heading after its `#`. The one place that judges a link of a page below SKILL.md.
    `not-judged` when that page could not be read, or lacks the heading and has one whose address
    each host builds in its own way; a link to a heading of `page` itself (`#x`) gets no answer.
    `read` keeps the addresses of each page that a link led to, `None` for one that gave none."""
    place = _LINK_TITLE_RE.sub("", target.strip()).strip()
    if re.match(r"[a-z][a-z0-9+.-]*:|/", place) or set(place) & set("<>{}$*"):
        return None  # an address, or a place to fill in
    path, fragment = link_parts(place)
    if not path:
        return None  # another section
    there = page.parent / path
    if not there.exists():
        return "no-file"
    if not fragment or not path.lower().endswith(PAGE_SUFFIXES):
        return None
    if there not in read:
        try:
            read[there] = heading_addresses(read_document(there))
        except CouldNotMeasure:
            read[there] = None
    addresses = read[there]
    answer = addresses.answer(fragment) if addresses else "unsure"
    if answer == "missing":
        return "no-heading"
    return "not-judged" if answer == "unsure" else None


def _page_findings(skill_dir: Path, name: str) -> list[AuditFinding]:
    """What the skill's pages name and is not there, code blocks aside: links on every page but
    SKILL.md, whose links `_link_findings` reads, and paths in backticks on every page. A command
    in backticks (`python scripts/run.py`) is not read. A path beside another skill's name, on its
    line or the one above or below, is that skill's file on the whole page and not judged; a name of
    one word counts only in backticks, behind a slash or beside the word "skill", because `test` or
    `review` is an ordinary word too. Nor is a path in a quoted block judged, which shows an example.
    Notes, because a page may show a link or a path as an example elsewhere too."""
    links: dict[_LinkFault, list[str]] = {
        "no-file": [],
        "no-heading": [],
        "not-judged": [],
    }
    read: dict[Path, HeadingAddresses | None] = {}
    paths: list[str] = []
    # A path in backticks may start at the page, the skill, the pack or the project.
    roots = (skill_dir, skill_dir.parent.parent, skill_dir.parent.parent.parent)
    others = {folder.name for folder in skill_folders(skill_dir.parent)}
    others = (others | _catalog_plugins().keys()) - {name}
    neighbour = f"(?:{'|'.join(map(re.escape, others))})"
    # Two words joined by a hyphen are a skill's name wherever they stand; none may be there.
    joined = "|".join(re.escape(other) for other in others if "-" in other) or "(?!)"
    other_skill = re.compile(
        rf"`[$@]?{neighbour}`|[/:]{neighbour}(?![\w-]|\.\w)|(?<![\w-])(?:{joined})(?![\w-])"
        rf"|(?<![\w-]){neighbour}\W{{1,4}}skills?\b|\bskills?\W{{1,4}}{neighbour}(?![\w-])"
    )
    for page in sorted(skill_dir.rglob("*.md")):
        relative = page.relative_to(skill_dir).as_posix()
        if not page.is_file() or relative.startswith(("assets/", "scripts/")):
            continue  # material to copy or to test with, whose links are for another place
        lines = read_text(page).splitlines()
        fenced = _fence_mask(lines)
        named: list[tuple[int, str]] = []
        foreign: set[str] = set()
        for number, line in enumerate(lines, start=1):
            if fenced[number - 1]:
                continue
            if relative != "SKILL.md":
                for target in LINK_RE.findall(_CODE_SPAN_RE.sub("", line)):
                    if fault := _links_nowhere(page, target, read):
                        links[fault].append(f"{relative}:{number} -> {target}")
            found = [
                p for p in _CODE_SPAN_RE.findall(line) if _OWN_FILE_RE.fullmatch(p)
            ]
            around = _CODE_SPAN_RE.sub(
                lambda span: "" if _OWN_FILE_RE.fullmatch(span[1]) else span[0],
                " ".join(lines[max(0, number - 2) : number + 1]),
            )
            if others and other_skill.search(around):
                foreign.update(found)
            elif not line.lstrip().startswith(">"):
                named += [(number, path) for path in found]
        paths += [
            f"{relative}:{number} -> {path}"
            for number, path in named
            if path not in foreign
            and not any((root / path).exists() for root in (page.parent, *roots))
        ]
    return [
        AuditFinding("NOTE", name, f"{len(found)} {what}: {', '.join(found)}")
        for found, what in (
            (links["no-file"], "link(s) below SKILL.md lead to a missing file"),
            (
                links["no-heading"],
                "link(s) below SKILL.md name a heading that is not on the page",
            ),
            (
                links["not-judged"],
                "link(s) below SKILL.md name a heading that could not be judged",
            ),
            (paths, "path(s) in backticks name no file"),
        )
        if found
    ]


_SECTION_ENDS = ("# ", "## ")


def ends_section(line: SourceLine) -> bool:
    """Whether `line` ends a `## Skills` section above it: a level-1 or level-2 heading
    outside a code block. `scaffold.skills_section` cuts by the same rule."""
    return not line.fenced and line.text.startswith(_SECTION_ENDS)


def _last_fence_shown(document: Document, first: int, last: int) -> int | None:
    """The last line of the closed code block at lines `first` to `last` that reads as another
    block's opening fence, or None for a block that shows none."""
    opening, closing = (document.lines[n - 1].text for n in (first, last))
    for line in reversed(document.lines[first : last - 1]):
        # Read on its own, so `spec_tables` stays the one place that knows a doubtful block.
        alone = parse_document(document.path, f"{opening}\n{line.text}\n{closing}")
        if not readable_lines(alone):
            return line.number
    return None


def _indentation(line: SourceLine) -> int:
    text = line.text.expandtabs(4)
    return len(text) - len(text.lstrip())


# The HTML blocks of CommonMark in which a fence line is no fence, comments apart. A block of a
# tag that holds raw text runs to the line with such a closing tag. Every other one runs to a blank
# line: it opens with a tag that starts a block, or with a whole tag of any name alone on its line,
# which does not break into a paragraph.
_RAW_HTML_TAGS = "pre|script|style|textarea"
_RAW_HTML_START_RE = re.compile(rf"\s*<(?:{_RAW_HTML_TAGS})(?=\s|>|$)", re.IGNORECASE)
_RAW_HTML_END_RE = re.compile(rf"</(?:{_RAW_HTML_TAGS})>", re.IGNORECASE)
_BLOCK_HTML_START_RE = re.compile(
    r"\s*</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|"
    r"details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|"
    r"head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|"
    r"option|p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)"
    r"(?=\s|/?>|$)",
    re.IGNORECASE,
)
_LONE_HTML_TAG_RE = re.compile(r"\s*</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>\s*")
_BLANK_LINE_RE = re.compile(r"\A\s*\Z")
_IN_HTML_BLOCK = "starts in the block of an HTML tag that ends inside it"


def _html_block_end(
    line: SourceLine, above: SourceLine | None
) -> re.Pattern[str] | None:
    """What a line has to hold to end the HTML block that `line` opens below the line `above`;
    None when `line` opens none."""
    if _RAW_HTML_START_RE.match(line.text):
        return _RAW_HTML_END_RE
    if _BLOCK_HTML_START_RE.match(line.text):
        return _BLANK_LINE_RE
    in_paragraph = (
        above is not None
        and not above.fenced
        and bool(above.text.strip())
        and not above.text.lstrip().startswith(("#", "<"))
    )
    if not in_paragraph and _LONE_HTML_TAG_RE.fullmatch(line.text):
        return _BLANK_LINE_RE
    return None


def _closes_nothing(opening: SourceLine, closing: SourceLine) -> bool:
    """Whether `closing`, a fence line to `fences`, is a line of code to Markdown. A block is closed
    only by a fence indented at most three columns past what holds the block, and that is never
    further right than `opening`."""
    return _indentation(closing) >= _indentation(opening) + 4


def _paired_otherwise(document: Document) -> dict[int, str]:
    """The closed code blocks whose two fences belong to no one block in Markdown, by opening line,
    each with its cause. `fences` pairs the fence lines alone, while Markdown ends a block with the
    list item that holds it, reads no fence in an HTML comment or in the block of an HTML tag, and
    closes none with a line indented four or more columns past the opening one. A block that is
    indented in no list item is sound with a line indented less, and is named here too: a NOTE is
    the safe side."""
    blocks = {block.open_line: block for block in fences(document)}
    found: dict[int, str] = {}
    commented = False
    html_end: re.Pattern[str] | None = None  # set in the block of an HTML tag
    above: SourceLine | None = None
    for line in document.lines:
        block = blocks.get(line.number)
        previous, above = above, line
        if block is None:
            if not line.fenced:
                starts = line.text.lstrip().startswith("<!--")
                commented = (commented or starts) and "-->" not in line.text
                if html_end is None and not commented:
                    html_end = _html_block_end(line, previous)
                if html_end is not None and html_end.search(line.text):
                    html_end = None
            continue
        rest = document.lines[line.number : block.close_line]  # its closing fence too
        if commented and any("-->" in shown.text for shown in (line, *rest)):
            found[line.number] = "starts in an HTML comment that ends inside it"
            commented = False
        elif html_end is not None and any(html_end.search(n.text) for n in rest):
            found[line.number] = _IN_HTML_BLOCK
            html_end = None
        elif any(n.text.strip() and _indentation(n) < _indentation(line) for n in rest):
            found[line.number] = "has a line indented less than its opening fence"
        elif rest and _closes_nothing(line, rest[-1]):
            found[line.number] = (
                "has a closing fence indented four or more columns past its opening one"
            )
    return found


def _doubtful_lines(document: Document) -> tuple[int, int, tuple[str, ...]] | None:
    """The first and last line of the stretch in which code cannot be told from text, with one
    cause for each doubtful code block in it: a block that never closes, a closed one that shows
    the opening fence of another block, or a closed one whose fences Markdown does not pair
    (`_paired_otherwise`). None for a file with no such block.

    The one rule for a file with such a block: a finding is made only if it holds whichever of
    the doubtful lines are code. So a name listed in this stretch is no ghost, and
    `_registration_findings` calls a skill not listed only when no item could list it.

    A fence without a language opens a block or closes one: after a missing closing fence, or an
    example that closes too early, code and text trade places at each fence, until a doubtful
    block shows it. So the stretch runs from the first doubtful block to the last. It reaches up,
    over each block that a fence without a language opens, to the nearest one opened with a
    language, and down to the next heading when a line in it may be the heading of what stands
    below. A `# ` line below the last opening fence shown is a comment in the block shown. The
    closing fence of a block that Markdown pairs otherwise may open a block there, which a line
    indented less than that fence ends, so the stretch runs on to that line. It runs to the end of
    the file below a closing fence that closes nothing (`_closes_nothing`), which opens nothing
    either, and below a block that starts in the block of an HTML tag.

    A block named as a cause can be sound: the fault may stand anywhere from the first line on,
    or above it.

    In three cases the stretch starts too low or misses a part, and a name in the code outside it
    still reads as listed: two such faults in one file that hide each other; a lost opening
    fence; and a lost closing fence above an example in a longer fence without a language that
    shows a block with one, because the way up then stops at the block shown. In the first
    case an item between the two faults reads as code too, so its skill is called not listed.

    Without a doubtful block, a name between two paired fences is an example: a skill on disk that
    only it names is not listed, and one that exists nowhere is no ghost. Of the ways in which
    Markdown pairs fences otherwise, those of `_paired_otherwise` are seen. Others are not, and
    there a listed name can pass as an example: a fence in an HTML block that opens with `<?`,
    `<![CDATA[` or `<!` and a letter, or behind a list marker, and in no list item a closing
    fence indented four to six columns below an opening one indented one to three; and there too
    a fence indented four or more, which Markdown takes for a line of code.
    """
    blocks = fences(document)
    otherwise = _paired_otherwise(document)
    causes: list[str] = []
    top = last = shown = 0
    for index, block in enumerate(blocks):
        why = "is not closed"
        end = block.close_line or len(document.lines)
        if block.close_line is not None and block.open_line in otherwise:
            why = (
                otherwise[block.open_line]
                + ", so Markdown does not pair its two fences"
            )
            closing = document.lines[end - 1]
            least = _indentation(closing)
            opening_line = document.lines[block.open_line - 1]
            if _closes_nothing(opening_line, closing):
                least = 0  # it opens nothing either: every fence below trades its role
            elif otherwise[block.open_line] == _IN_HTML_BLOCK:
                least = 0  # it may open a block that no less indented line ends
            below = (
                n
                for n in document.lines[end:]
                if n.text.strip() and _indentation(n) < least
            )
            shown = end = next((n.number - 1 for n in below), len(document.lines))
        elif block.close_line is not None:
            opening = _last_fence_shown(document, block.open_line, block.close_line)
            if opening is None:
                continue
            why = "holds another block's opening fence: its own closing fence is missing, or "
            why += "it needs a longer fence around it"
            shown = opening
        if not causes:
            top = index
        last = max(last, end)
        causes.append(f"the code block at line {block.open_line} {why}")
    if not causes:
        return None
    while top and not blocks[top].info:
        top -= 1
    first = blocks[top].open_line
    if any(n.text.startswith(_SECTION_ENDS) for n in document.lines[first - 1 : shown]):
        below = (n.number for n in document.lines[last:] if ends_section(n))
        last = next(below, len(document.lines) + 1) - 1
    return first, last, tuple(causes)


def _listed_name(line: SourceLine) -> tuple[str, str] | None:
    """The skill a list item names, as its plugin (empty for a bare name) and its name; None for
    any other line. Both listed forms are accepted, because a scaffolded index writes
    user-invocable plugin skills as `/plugin:name` and the rest as a bare name."""
    item = line.text.lstrip()
    if not item.startswith("- "):
        return None
    token = item[2:].strip().split(" ")[0].rstrip(":").strip("`").lstrip("/$@")
    # `/plugin-name:skill-name` -- the skill is the part after the colon.
    plugin, _, name = token.rpartition(":")
    return (plugin, name) if SKILL_NAME_RE.match(name) else None


def _is_skills_heading(line: SourceLine) -> bool:
    return line.text.startswith("## ") and line.text.strip().lower() == "## skills"


def has_skills_section(path: Path) -> bool:
    """Does this file hold a `## Skills` heading outside a code block?"""
    lines = parse_document(path, read_text(path)).lines
    return any(_is_skills_heading(line) for line in lines if not line.fenced)


def claude_md_skill_names(path: Path) -> set[tuple[str, str]] | None:
    """Skills listed in CLAUDE.md's `## Skills` section, each as the plugin its line names
    (empty for a bare name) and its name, or `None` if there is no CLAUDE.md. An item in a code
    block is an example, so it is left out, and so is one where code cannot be told from text
    (`_doubtful_lines`).

    Scoped structurally rather than by grepping the whole file: a content grep also matches
    files that merely *mention* a skill name.
    """
    if not path.is_file():
        return None
    names: set[tuple[str, str]] = set()
    in_section = False
    document = parse_document(path, read_text(path))
    first, last, _ = _doubtful_lines(document) or (0, 0, ())
    for line in document.lines:
        if line.fenced or first <= line.number <= last:
            continue
        if ends_section(line):
            in_section = _is_skills_heading(line)
        elif in_section and (listed := _listed_name(line)):
            names.add(listed)
    return names


def _names_an_item_could_list(document: Document) -> frozenset[str]:
    """The name of each list item below a `## Skills` line, whether either is code or not: no
    reading of the file's fences lists any other name."""
    below = itertools.dropwhile(lambda n: not _is_skills_heading(n), document.lines)
    return frozenset(listed[1] for line in below if (listed := _listed_name(line)))


def skill_folders(skills_dir: Path) -> list[Path]:
    """The folders `audit_skills` reads as skills, one per skill, sorted; `[]` when
    `skills_dir` is not a directory.

    The one walk of a skills directory: `audit-skills --fail-on` counts this list to tell
    an audit of nothing from a clean one, so a folder the audit skips is never counted.
    """
    if not skills_dir.is_dir():
        return []
    return sorted(p for p in skills_dir.iterdir() if p.is_dir())


def audit_skills(
    skills_dir: Path,
    claude_md: Path | None = None,
    shipped: frozenset[str] | None = None,
    leave_out: str | None = None,
) -> list[AuditFinding]:
    """The mechanical subset of the skill-review checklist, over a whole skills directory.

    Findings are review input, not process failures -- the caller decides whether any
    severity should change an exit code. `leave_out` names one folder that holds pages the
    skills share and is no skill.

    Two upstream checks are deliberately absent, because both encode the source project's
    policy rather than a portable rule:

    - a name allowlist for `disable-model-invocation: true`. The kit's own taxonomy
      *encourages* that flag on side-effect skills, so an allowlist would report the
      skills that follow the documented rule. What is genuinely broken -- both invocation
      flags set, so nobody can reach the skill -- stays a BLOCKER.
    - `metadata.type: reference` requiring `user-invocable: false`. The shipped taxonomy
      makes that conditional ("when invoked only by workflows"), and a reference skill a
      user may want to invoke directly is legitimate.
    """
    findings: list[AuditFinding] = []
    if not skills_dir.is_dir():
        # The directory is named in the caller's header line, not repeated here: this
        # function has no project root to make it relative to, and an absolute path in a
        # message that gets pasted into a hand-off is portable to one machine.
        return [
            AuditFinding(
                "NOTE",
                "(fleet)",
                "no skills directory, so there is nothing to audit (a project with only "
                "plugin skills is the normal case)",
            )
        ]

    on_disk: dict[str, Frontmatter] = {}
    untyped: list[str] = []
    budget = 0
    for skill_dir in skill_folders(skills_dir):
        name = skill_dir.name
        if name == leave_out:
            findings.append(AuditFinding("NOTE", name, "left out, as asked"))
            continue
        below = [
            inner.name for inner in skill_folders(skill_dir) if has_skill_md(inner)
        ]
        if below and not has_skill_md(skill_dir):
            findings.append(
                AuditFinding(
                    "MAJOR",
                    name,
                    f"a folder of skills, not a skill: {len(below)} skill(s) below it are not "
                    f"loaded from there and not audited: {', '.join(below)}. Move each one up, "
                    "or give the folder a SKILL.md of its own",
                )
            )
            continue
        if not has_skill_md(skill_dir):
            findings.append(
                AuditFinding(
                    "BLOCKER",
                    name,
                    "SKILL.md missing (the name is case-sensitive at load time)",
                )
            )
            continue
        text = read_text(skill_dir / "SKILL.md")
        # Lines are counted as `wc -l` counts them, newline characters only, so the figure
        # a finding prints is the one an author measures, and a SKILL.md of exactly the cap
        # passes. Characters are those of the text as read, with no byte-order mark and no
        # CR of a CRLF ending, so one page has one figure on every machine. Both go out
        # before the frontmatter is parsed: a page whose header is broken has a size too.
        line_count = text.count("\n")
        findings.append(
            AuditFinding(
                "INFO",
                name,
                f"SKILL.md: {line_count} lines by wc -l, {len(text)} characters",
            )
        )
        fields, error = parse_frontmatter(text)
        if fields is None:
            findings.append(
                AuditFinding(
                    "BLOCKER",
                    name,
                    f"frontmatter unparseable ({error}) -- the body loads with EMPTY "
                    "metadata, so /name works but auto-matching dies",
                )
            )
            continue
        on_disk[name] = fields

        declared = _text_field(fields, "name")
        if declared and declared != name:
            findings.append(
                AuditFinding(
                    "BLOCKER",
                    name,
                    f"frontmatter name '{declared}' does not match the directory name",
                )
            )
        if declared and (SKILL_NAME_RE.match(declared) is None or len(declared) > 64):
            findings.append(
                AuditFinding(
                    "BLOCKER",
                    name,
                    f"name '{declared}' violates the spec charset or length rules",
                )
            )

        description = _text_field(fields, "description")
        when_to_use = _text_field(fields, "when_to_use")
        if not description:
            findings.append(
                AuditFinding(
                    "MAJOR",
                    name,
                    "description missing (spec-required; auto-invocation needs it)",
                )
            )
        elif len(description) > SPEC_DESCRIPTION_MAX:
            findings.append(
                AuditFinding(
                    "MAJOR",
                    name,
                    f"description {len(description)} chars > {SPEC_DESCRIPTION_MAX} "
                    "(spec max)",
                )
            )
        if len(description) + len(when_to_use) > LISTING_CAP:
            findings.append(
                AuditFinding(
                    "MAJOR",
                    name,
                    f"description+when_to_use {len(description) + len(when_to_use)} "
                    f"chars > {LISTING_CAP} listing cap (it will be truncated)",
                )
            )
        budget += len(description) + len(when_to_use)

        model_blocked = (
            _text_field(fields, "disable-model-invocation").lower() == "true"
        )
        user_blocked = _text_field(fields, "user-invocable").lower() == "false"
        if model_blocked and user_blocked:
            findings.append(
                AuditFinding(
                    "BLOCKER",
                    name,
                    "both disable-model-invocation:true AND user-invocable:false -- "
                    "the skill is unreachable by anyone",
                )
            )

        metadata = fields.get("metadata")
        skill_type = metadata.get("type") if isinstance(metadata, dict) else None
        if not skill_type:
            untyped.append(name)
        elif skill_type not in SKILL_TYPES:
            findings.append(
                AuditFinding(
                    "MAJOR",
                    name,
                    f"metadata.type '{skill_type}' is off-vocabulary "
                    f"{sorted(SKILL_TYPES)}",
                )
            )

        if line_count > MAX_SKILL_LINES:
            findings.append(
                AuditFinding(
                    "MAJOR",
                    name,
                    f"SKILL.md has {line_count} lines by wc -l, over the "
                    f"{MAX_SKILL_LINES}-line cap -- move detail into references/",
                )
            )

        if (skill_dir / "README.md").is_file():
            findings.append(
                AuditFinding(
                    "MINOR",
                    name,
                    "README.md in the skill directory (entrypoint confusion)",
                )
            )

        findings += _path_findings(skill_dir, name)
        findings += _link_findings(skill_dir, name, text)
        findings += _page_findings(skill_dir, name)

    missing = f"metadata.type missing (taxonomy: {'|'.join(sorted(SKILL_TYPES))})"
    if len(untyped) > 1 and len(untyped) == len(on_disk):
        # The project does not use the kit's types: one choice, not a fault of each skill.
        findings.append(
            AuditFinding("NOTE", "(fleet)", f"no skill has a type: {missing}")
        )
    else:
        findings += [AuditFinding("MAJOR", name, missing) for name in untyped]
    findings += _registration_findings(claude_md, frozenset(on_disk), shipped)
    if claude_md is not None:
        # Folder names, not `on_disk`: a copy whose frontmatter does not parse holds the name too.
        findings += _kit_name_findings(
            frozenset(f.name for f in skill_folders(skills_dir) if has_skill_md(f))
        )
    findings.append(
        AuditFinding(
            "INFO",
            "(fleet)",
            f"{len(on_disk)} skills; description+when_to_use total = {budget} chars. "
            "The listing budget defaults to 1% of the context window and drops "
            "least-invoked skills first -- run /doctor to see shortened entries.",
        )
    )
    return findings


def _registration_findings(
    claude_md: Path | None, on_disk: frozenset[str], shipped: frozenset[str] | None
) -> list[AuditFinding]:
    """Drift between the skills index and what actually exists, in both directions.

    A listed name may resolve EITHER to a project-local skill directory OR to the plugin
    catalog: a scaffolded index lists both, so checking only the directory would report
    every plugin skill as a ghost. That is the substantive difference from upstream, whose
    skills all live in one directory.

    In a file with a doubtful code block each finding holds whichever of the doubtful lines are
    code (`_doubtful_lines`), and a NOTE says what is not judged.
    """
    if claude_md is None:
        return []
    listed = claude_md_skill_names(claude_md)
    if listed is None:
        return [
            AuditFinding(
                "NOTE",
                "(fleet)",
                f"no {claude_md.name} at the project root, so registration is unchecked",
            )
        ]
    findings: list[AuditFinding] = []
    document = parse_document(claude_md, read_text(claude_md))
    missing = on_disk - {name for _, name in listed}
    doubt = _doubtful_lines(document)
    if doubt is not None:
        first, last, causes = doubt
        note = (
            f"{'; '.join(causes)}. The fence at fault can be any from line {first} on, or one "
            "above it, so check the fences from the top. "
            f"No list item in lines {first} to {last} is judged"
        )
        unknown = missing & _names_an_item_could_list(document)
        if unknown:
            note += (
                ", nor is whether these skills on disk are listed, since an item names each: "
                + ", ".join(sorted(unknown))
            )
        findings.append(AuditFinding("NOTE", claude_md.name, note))
        missing -= unknown
    code = (_listed_name(line) for line in document.lines if line.fenced)
    shown = {listed[1] for listed in code if listed}
    for name in sorted(missing):
        why = "; an item in a code block names it, but is no listing"
        findings.append(
            AuditFinding(
                "MAJOR",
                name,
                f"on disk but NOT listed in {claude_md.name} '## Skills' "
                f"(registration drift{why if name in shown else ''})",
            )
        )
    # Only this direction needs the catalog, and an unknown catalog must SKIP it rather
    # than assume an empty one: every plugin skill in the index would otherwise be
    # reported as a ghost, which is a wrong answer dressed as a finding.
    if shipped is None:
        findings.append(
            AuditFinding(
                "NOTE",
                "(fleet)",
                "the plugin catalog could not be read, so listed-but-absent skills are "
                "unchecked (a name shipped by the plugin is indistinguishable from a "
                "ghost without it)",
            )
        )
        return findings
    # A native install keeps each pack in its own folder, so an installed Core never sees
    # the others, and it knows no other vendor's skills: neither is a ghost, only unchecked.
    # A kit prefix is judged: `lemmi-ai-kit` was the first plugin, the packs add a suffix.
    catalog = _catalog_plugins()
    elsewhere: set[str] = set()
    vendors: set[str] = set()
    ghosts: set[str] = set()
    for plugin, name in listed:
        if name in on_disk or name in shipped:
            continue
        if plugin and not f"{plugin}-".startswith("lemmi-ai-kit-"):
            vendors.add(f"{plugin}:{name}")
        elif name in catalog and plugin in ("", catalog[name]):
            elsewhere.add(name)
        else:
            ghosts.add(f"{plugin}:{name}".lstrip(":"))
    for names, why in (
        (elsewhere, "share a name with one in a kit pack that this copy does not hold"),
        (vendors, "name a plugin that is not one of the kit's"),
    ):
        if names:
            findings.append(
                AuditFinding(
                    "NOTE",
                    "(fleet)",
                    f"{len(names)} skill(s) listed in {claude_md.name} {why}, so whether "
                    f"they are installed is unchecked: {', '.join(sorted(names))}",
                )
            )
    for name in sorted(ghosts):
        findings.append(
            AuditFinding(
                "MAJOR",
                name,
                f"listed in {claude_md.name} but neither on disk nor shipped by the "
                "plugin (ghost listing)",
            )
        )
    return findings


def _kit_name_findings(names: frozenset[str]) -> list[AuditFinding]:
    """Project skills whose folder name a kit pack's skill also has, in one NOTE.

    Where the kit pack that ships the name is enabled, Claude Code loads both copies,
    because plugin skills are namespaced: the bare `/name` reaches the project's copy, and
    the kit's answers only under its full name. A stale copy of a kit skill therefore keeps
    the name and never receives the kit's updates, which is kit-setup's "both copies load"
    case. The whole catalog is matched, not only the packs this copy holds, because an
    installed Core cannot see which other packs are enabled; so the message puts the
    condition on the advice: without that pack the project's copy is the only one. Enabled,
    not installed: `claude plugin list` also shows a pack that is off in this project, and
    it shows nothing of a teammate's set-up. It shows nothing of Codex either, which reads
    `.agents/skills` and has a list of its own. A project may also keep a skill of its own
    under a kit name on purpose, so this is a NOTE: it never fails `--fail-on`. The caller
    runs it only for a folder with no plugin manifest beside it, a project's as a rule, but
    also a personal skill root or a pack copied without its manifest: the kit's pack folders
    hold the shipped skills themselves and reach the audit with `claude_md=None`. The kit's
    name is printed without a slash, because a person cannot type the skills that only Claude
    invokes.
    """
    catalog = _catalog_plugins()
    if not catalog:
        return [
            AuditFinding(
                "NOTE",
                "(fleet)",
                "the kit's skill catalog could not be read, so project skills that "
                "share a name with a kit skill are unchecked",
            )
        ]
    shared = sorted(names.intersection(catalog))
    if not shared:
        return []
    named = ", ".join(
        f"{name} (the kit's is {catalog[name]}:{name})" for name in shared
    )
    return [
        AuditFinding(
            "NOTE",
            "(fleet)",
            f"{len(shared)} project skill(s) share a name with a kit skill. Where the "
            "kit pack that ships it is enabled, Claude Code loads both, and the bare "
            "/name reaches the project copy, which no kit update reaches. Delete an old "
            "copy of a kit skill only where that pack is enabled for everyone who works "
            "in this project (`claude plugin list`, run at its root, must say enabled for "
            "each of them: it shows only the set-up of the person who runs it) and no "
            "edit of yours is in the copy; elsewhere it is the only copy. Where Codex uses "
            "the copy (`.agents/skills`), `codex plugin list` must say enabled for each of "
            "them too, because Claude Code's list says nothing of Codex. For a "
            "link, delete the folder it points to only if nothing else reads it (Codex, "
            "another project). A skill of your own may keep the name. Shared names: "
            + named,
        )
    ]


def worst_severity(findings: list[AuditFinding]) -> str | None:
    """The most severe severity present, ordered by `SEVERITIES`."""
    present = {finding.severity for finding in findings}
    return next((s for s in SEVERITIES if s in present), None)
