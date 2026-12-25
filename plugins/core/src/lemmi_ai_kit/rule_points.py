"""Which points of a draft of team rules the team does not have yet.

A point is a list item with everything below it, a paragraph or a code block, compared whole: two rules
often share a line, and one that lost a line says something else. A point keeps its place too. What it
stands below is part of it: the headings, a paragraph that ends with a colon and leads in a list, the
paragraph that ends such a list, and, for a code block, the item or paragraph before it. So the same rule below another heading is a new one,
and a new point is listed with what it stands below, also where the team has that line already.

Standard library only."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from lemmi_ai_kit.spec_tables import SourceLine

_HEADING_RE = re.compile(r"(#{1,6})(?:\s|$)")
_ITEM_RE = re.compile(r"\s*(?:[-*+]|\d{1,9}[.)])(?:\s|$)")
# Four spaces and more make a code block of a paragraph.
_CODE_INDENT = 4

Block = tuple[SourceLine, ...]


@dataclass(frozen=True)
class _Point:
    above: tuple[Block, ...]
    lines: Block

    def key(self) -> tuple[tuple[str, ...], ...]:
        """What the point says and what it stands below, blanks at a line's end ignored."""
        return tuple(
            tuple(line.text.rstrip() for line in block)
            for block in (*self.above, self.lines)
        )


@dataclass(frozen=True)
class Drafted:
    """What a draft adds to the team's rules: `lines`, whether an empty line goes before them, and
    how many of the draft's points, each counted once, the team has already."""

    lines: list[SourceLine]
    apart: bool
    held: int
    points: int


def _indent(text: str) -> int:
    return len(text) - len(text.lstrip())


def _is_item(line: SourceLine) -> bool:
    return not line.fenced and _ITEM_RE.match(line.text) is not None


def _level(line: SourceLine) -> int:
    """The level of the heading `line` is, 0 for a line that is none."""
    found = None if line.fenced else _HEADING_RE.match(line.text)
    return 0 if found is None else len(found[1])


def _runs_on(line: SourceLine) -> bool:
    """Whether `line`, right below another block, could be read as more of it."""
    return bool(line.text.strip()) and not _is_item(line) and not _level(line)


def _goes_on(block: Sequence[SourceLine], line: SourceLine) -> bool:
    """Whether `line` belongs to `block`, the lines right above it."""
    first, last = block[0], block[-1]
    if line.fenced and last.fenced:
        return True
    if first.fenced or _level(first):
        return False
    words = _runs_on(line) and not line.fenced
    if not _is_item(first):
        return words
    blank = not line.text.strip()
    further_in = _indent(line.text) > _indent(first.text)
    return (
        blank or further_in or (words and bool(last.text.strip()) and not last.fenced)
    )


def _blocks(lines: Sequence[SourceLine]) -> list[Block]:
    """The headings, items, paragraphs and code blocks of `lines`, each moved to the line's start, so
    that it stays what it is wherever it is added."""
    found: list[list[SourceLine]] = []
    block: list[SourceLine] = []
    for line in lines:
        if block and not _goes_on(block, line):
            block = []
        if not block:
            if not line.text.strip():
                continue
            found.append(block)
        block.append(line)
    return [_moved(block) for block in found]


def _moved(block: list[SourceLine]) -> Block:
    while not block[-1].text.strip():
        block.pop()
    first = block[0]
    by = _indent(first.text)
    if by >= _CODE_INDENT and not _is_item(first):
        by = 0
    return tuple(
        replace(line, text=line.text[min(by, _indent(line.text)) :]) for line in block
    )


def _points(lines: Sequence[SourceLine], every: bool = False) -> list[_Point]:
    """The points of `lines`; with `every`, each list stands below the paragraph before it, whatever
    that paragraph is."""
    points: list[_Point] = []
    headings: tuple[Block, ...] = ()
    # The paragraph that leads in the list below it, or the one that ended such a list.
    leads: tuple[Block, ...] = ()
    before: tuple[Block, ...] = ()  # what a code block belongs to
    for block in _blocks(lines):
        first = block[0]
        level = _level(first)
        if level:
            headings = (*(up for up in headings if _level(up[0]) < level), block)
            leads, before = (), headings
            continue
        if first.fenced:
            points.append(_Point(before, block))
            continue
        point = _Point((*headings, *leads) if _is_item(first) else headings, block)
        points.append(point)
        before = (*point.above, block)
        if not _is_item(first):
            leading = every or leads or block[-1].text.rstrip().endswith(":")
            leads = (block,) if leading else ()
    return points


def drafted_rules(draft: Sequence[SourceLine], team: Sequence[SourceLine]) -> Drafted:
    """The points of `draft` that the team's rules `team` do not have, each once and with what it
    stands below, in the draft's order. The team may have a point below more headings than the draft
    gives it. Empty lines are kept inside a point, and one between two."""
    known: set[tuple[tuple[str, ...], ...]] = set()
    for point in (*_points(team), *_points(team, every=True)):
        key = point.key()
        known.update(key[at:] for at in range(len(key)))
    points = {point.key(): point for point in reversed(_points(draft))}
    new = [point for key, point in points.items() if key not in known]
    chosen = {
        line.number: line
        for point in new
        for block in (*point.above, point.lines)
        for line in block
    }
    lines: list[SourceLine] = []
    for line in draft:
        listed = chosen.get(line.number)
        ended = bool(lines) and bool(lines[-1].text.strip())
        if listed is not None:
            skipped = ended and lines[-1].number < line.number - 1
            if skipped and _runs_on(listed):
                lines.append(SourceLine(line.number - 1, "", False))
            lines.append(listed)
        elif ended and not line.text.strip():
            lines.append(line)
    while lines and not lines[-1].text.strip():
        lines.pop()
    apart = bool(lines and team and team[-1].text.strip()) and _runs_on(lines[0])
    return Drafted(lines, apart, len(points) - len(new), len(points))
