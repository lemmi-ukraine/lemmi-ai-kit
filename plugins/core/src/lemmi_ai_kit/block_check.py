"""The kit's marked blocks in a project's `AGENTS.md` and `CLAUDE.md`, checked for `lint blocks`.

kit-setup writes each generated section between two marker comments, and its refresh replaces
what stands between them. That is safe only where the markers of a file read, from top to
bottom, as whole blocks one after another, each id once, so refresh runs this check first.

`workspace.blocks_in` stays the one reader of a block. Here it is asked for every id the file
names, the ids of workspace mode and of a newer kit included, since a refresh that replaces one
block takes with it whatever stands inside. This module adds what that reader does not say: a
second block of one id, a block that begins inside another, marker text that is no whole
marker alone on its line, which that reader skips or takes for another marker, and a git merge
conflict mark left inside a block.

It lives apart from `checks`, which `workspace` imports, so that it can use `workspace`'s
reader without an import cycle.

Nothing here writes. A file that is there and cannot be read is never a file without blocks: it
comes back in `unread`, and the caller exits 2 for it.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit import workspace
from lemmi_ai_kit.checks import LintFinding
from lemmi_ai_kit.scaffold import AGENTS_MD, CLAUDE_MD
from lemmi_ai_kit.spec_tables import (
    CouldNotMeasure,
    Document,
    SourceLine,
    read_document,
)

BLOCKS_TARGET = "blocks"
BLOCK_FILES = (AGENTS_MD, CLAUDE_MD)
# What a person takes for a marker, whole or not: a comment that opens with the kit's name and
# then `begin` or `end`, or is cut after the name; or a marker's own name with no comment opener
# before it, as on the second line of a marker cut after `<!--`. Any letter case, with or without
# blanks or the colon after the name.
_MARKER_TEXT_RE = re.compile(
    r"<!--\s*lemmi-ai-kit[\s:]*(?:begin|end|$)|lemmi-ai-kit:(?:begin|end)",
    re.IGNORECASE,
)
# A code span on one line: a run of backticks, text without one, and a run of the same length.
_CODE_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`)[^`]*(?<!`)\1(?!`)")
# The first and the last line of a conflict as git writes them: exactly seven signs, then a blank
# and a label or the end of the line. A longer run, or signs with text right after them, is not
# git's. The line between the two sides is not read, because seven equals signs also underline a
# Markdown heading.
_CONFLICT_MARK_RE = re.compile(
    rf"(?:{workspace.CONFLICT_OPEN}|{workspace.CONFLICT_CLOSE})(?: |$)"
)
_COMMENT_END = "-->"
_NOT_A_MARKER = (
    "marker text that is no whole marker: a marker stands alone on one line "
    "and names its block"
)


@dataclass(frozen=True)
class Block:
    id: str
    begin_line: int
    end_line: int


@dataclass(frozen=True)
class FileBlocks:
    """One file read: its whole blocks and what is wrong with its markers or inside a block, both
    in line order."""

    where: str
    blocks: tuple[Block, ...]
    findings: tuple[LintFinding, ...]


@dataclass(frozen=True)
class BlocksReport:
    files: tuple[FileBlocks, ...]
    absent: tuple[str, ...]
    linked: tuple[str, ...]  # the same file as one already read, by a link
    unread: tuple[CouldNotMeasure, ...]


def _whole_marker(text: str) -> str | None:
    """The id of the one marker that is all of `text`, else None.

    `workspace.MARKER_RE` alone is not enough: its note runs on to the last `-->` of the line, so
    it takes a line of two markers, or of a marker and other text, for the first marker.
    """
    marker = workspace.MARKER_RE.fullmatch(text)
    if (
        marker is None
        or text.count(_COMMENT_END) != 1
        or len(_MARKER_TEXT_RE.findall(text)) != 1
    ):
        return None
    return marker["id"]


def _marks_inside(marks: list[int], blocks: list[Block]) -> list[tuple[int, str]]:
    """The fault of each line of `marks` that stands between the two markers of a block; both
    lists are in line order, and are passed over once."""
    faults: list[tuple[int, str]] = []
    around: Block | None = None
    passed = 0
    for number in marks:
        while passed < len(blocks) and blocks[passed].begin_line < number:
            if around is None or blocks[passed].end_line > around.end_line:
                around = blocks[passed]
            passed += 1
        if around is not None and number < around.end_line:
            faults.append(
                (
                    number,
                    f"a git merge conflict mark inside the {around.id} block of lines "
                    f"{around.begin_line} to {around.end_line}",
                )
            )
    return faults


def blocks_of(document: Document, where: str) -> FileBlocks:
    """Every whole block of `document`, every finding of its markers and every git merge conflict
    mark inside a block. A finding is a note: the check is report-only.

    A conflict mark in a code fence is taken for an example, as a marker there is, so a real
    conflict between two fence lines is not named. A line that opens as a mark is named inside a
    code span that wraps, where a real conflict looks the same, and so is a block quote of seven
    levels with a blank after them.

    A line with marker text that is no whole marker, and a block whose own markers are broken,
    take no part in the checks for a second block, a block inside another or a conflict mark
    inside a block until it is fixed. The reader stops at the first fault of an id, so a run
    after the fix finds the next one.
    """
    by_id: dict[str, list[SourceLine]] = {}
    faults: list[tuple[int, str]] = []
    marks: list[int] = []
    for line in document.lines:
        if line.fenced:
            continue
        marker = _whole_marker(line.text)
        if marker is not None:
            by_id.setdefault(marker, []).append(line)
        elif _MARKER_TEXT_RE.search(_CODE_SPAN_RE.sub("", line.text)):
            faults.append((line.number, _NOT_A_MARKER))
        elif _CONFLICT_MARK_RE.match(line.text):
            marks.append(line.number)
    blocks: list[Block] = []
    for block, markers in by_id.items():
        # Only this id's lines, so a file of many ids is read once, not once per id. The block's
        # body is then meaningless and is not used, and the reader sees no conflict.
        try:
            found = workspace.blocks_in(Document(document.path, tuple(markers)), block)
        except CouldNotMeasure as broken:
            faults.append((broken.line or 1, broken.what))
            continue
        blocks += [Block(block, one.begin_line, one.end_line) for one in found]
        faults += [
            (
                again.begin_line,
                f"another {block} block: the first begins at line {found[0].begin_line}",
            )
            for again in found[1:]
        ]
    blocks.sort(key=lambda one: one.begin_line)
    outer: Block | None = None
    for block in blocks:
        if outer is not None and block.begin_line < outer.end_line:
            faults.append(
                (
                    block.begin_line,
                    f"a {block.id} block begins inside the {outer.id} block of lines "
                    f"{outer.begin_line} to {outer.end_line}",
                )
            )
        if outer is None or block.end_line > outer.end_line:
            outer = block
    faults += _marks_inside(marks, blocks)
    findings = [
        LintFinding(where, line, what, note=True) for line, what in sorted(faults)
    ]
    return FileBlocks(where, tuple(blocks), tuple(findings))


def _same_as_read(path: Path, standing: list[Path]) -> bool:
    """Whether `path` is a second name of a file already read: the two stats compared, as
    `os.path.samefile` compares them. Could not measure when the system refuses a stat, because
    its `OSError` would carry the absolute path into the report. The file not checked is `path`
    either way; the reason names the file read before it when that one is the stat that failed."""
    try:
        mine = path.stat()
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be read ({type(error).__name__})"
        ) from None
    for other in standing:
        try:
            theirs = other.stat()
        except OSError as error:
            raise CouldNotMeasure(
                path,
                None,
                f"it could not be compared with {other.name}, read before it "
                f"({type(error).__name__})",
                (path, other),
            ) from None
        if os.path.samestat(mine, theirs):
            return True
    return False


def read_blocks(root: Path) -> BlocksReport:
    """Read both files at `root`. A link is followed, as the host that loads the file does."""
    files: list[FileBlocks] = []
    absent: list[str] = []
    linked: list[str] = []
    unread: list[CouldNotMeasure] = []
    standing: list[Path] = []
    for name in BLOCK_FILES:
        path = root / name
        try:
            if not workspace.present(path):
                absent.append(name)
                continue
            if not workspace.is_file(path):
                raise CouldNotMeasure(path, None, "it is not a file that can be read")
            if _same_as_read(path, standing):
                linked.append(name)
                continue
            standing.append(path)
            files.append(blocks_of(read_document(path), name))
        except CouldNotMeasure as error:
            unread.append(error)
    return BlocksReport(tuple(files), tuple(absent), tuple(linked), tuple(unread))
