"""`lint plans`: the rows of an execution plan whose `Dispatch` cell says nothing the plan allows.

An execution plan (`.specs/<initiative>/execution-plan.md`) holds a session register, and its
`Dispatch` column is required with a closed vocabulary, `auto`, `headless` or `pasted`: how each
session starts. This reads every table that has the column and names each row whose cell is empty
or holds none of the three words. It is report-only for now, so a finding exits 0; a plan it could
not read, or one in which it found no such row, is no pass and exits 2.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit import spec_tables
from lemmi_ai_kit.checks import LintFinding, display_path

TARGET = "plans"
COLUMN = "Dispatch"
WORDS: tuple[str, ...] = ("auto", "headless", "pasted")
_PLAN_GLOB = ".specs/*/execution-plan.md"
# The word stands alone: `automatic` and `semi-auto` name none of the three.
_WORD_RE = re.compile(rf"(?<![\w-])(?:{'|'.join(WORDS)})(?![\w-])", re.IGNORECASE)
# A plan is another session's text, so a message quotes no more than this of a cell.
_SHOWN = 40


@dataclass(frozen=True)
class PlansReport:
    """What one run read: the findings, the rows with a `Dispatch` cell, the plans, and for each
    plan it could not judge why."""

    findings: tuple[LintFinding, ...]
    rows: int
    plans: int
    unread: tuple[str, ...]


def _quoted(cell: str) -> str:
    return repr(cell if len(cell) <= _SHOWN else cell[:_SHOWN] + "...")


def plan_findings(path: Path, where: str) -> tuple[list[LintFinding], int]:
    """The findings of one plan and how many rows it was judged by.

    Raises `spec_tables.CouldNotMeasure` for a plan that is absent or unreadable, and for one in
    which no row stands under a `Dispatch` column."""
    lines = spec_tables.without_comments(spec_tables.read_document(path))
    findings: list[LintFinding] = []
    rows = 0
    for header, *body in spec_tables.shown_tables(lines):
        names = [cell.strip("`* ") for cell in header.cells]
        if COLUMN not in names:
            continue
        at = names.index(COLUMN)
        for row in body:
            rows += 1
            cell = row.cells[at] if at < len(row.cells) else ""
            if _WORD_RE.search(cell) is not None:
                continue
            found = "is empty" if not cell else f"says {_quoted(cell)}"
            findings.append(
                LintFinding(
                    where,
                    row.line,
                    f"row {_quoted(row.cells[0])}: its '{COLUMN}' cell {found}; it takes one of "
                    + ", ".join(WORDS),
                    note=True,
                )
            )
    if not rows:
        raise spec_tables.CouldNotMeasure(
            path, None, f"it holds no row under a '{COLUMN}' column"
        )
    return findings, rows


def read_plans(root: Path, named: Path | None) -> PlansReport:
    """The report over `named`, else over every initiative's plan under `root`."""
    paths: Sequence[Path] = [named] if named else sorted(root.glob(_PLAN_GLOB))
    findings: list[LintFinding] = []
    unread: list[str] = []
    rows = 0
    if not paths:
        unread.append(f"no {_PLAN_GLOB} in the project")
    for path in paths:
        try:
            found, read = plan_findings(path, display_path(path, root))
        except spec_tables.CouldNotMeasure as error:
            unread.append(error.render(root))
            continue
        findings += found
        rows += read
    return PlansReport(tuple(findings), rows, len(paths), tuple(unread))
