"""The process map: what the registry and each skill say about the phases, and what is wrong there.

A repository-only helper: no user needs it. One function reads `manifest.toml` and each `SKILL.md`
into plain records; `problems` names the defects of those records. Both take and return plain
values, so the tests hand them made-up records and patch nothing.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from lemmi_ai_kit.checks import parse_frontmatter
from lemmi_ai_kit.manifest import (
    SkillEntry,
    assets_root,
    load_manifest,
    repository_root,
    skill_dir,
)
from lemmi_ai_kit.workspace import below_front_matter

_WORKFLOW = "workflow"
_REGISTRY = "manifest.toml"


@dataclass(frozen=True)
class Phase:
    """One `[[phases]]` row. `aside` takes it out of the line of arrows; `loop` names the phase
    it takes from and the phase it leads back to."""

    id: str
    question: str
    aside: bool = False
    loop: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Skill:
    """One skill as the map sees it: its registry row and what its own `SKILL.md` says."""

    name: str
    aliases: tuple[str, ...]
    phase: str
    runs: tuple[str, ...] | None
    internal: bool
    kind: str
    pack: str
    link: str
    summary: str
    text: str

    @property
    def workflow(self) -> bool:
        return self.kind == _WORKFLOW


@dataclass(frozen=True)
class Gap:
    """One `[[gaps]]` row: a step the kit does not have."""

    id: str
    phase: str
    until: str


@dataclass(frozen=True)
class Records:
    """Everything the map is made from."""

    phases: tuple[Phase, ...]
    skills: tuple[Skill, ...]
    gaps: tuple[Gap, ...]


def _string(row: Mapping[str, object], key: str) -> str:
    value = row.get(key)
    return value if isinstance(value, str) else ""


def _names(row: Mapping[str, object], key: str, label: str) -> tuple[str, ...] | None:
    """A list of names in a row; None when the row has no such key."""
    if key not in row:
        return None
    value = row[key]
    if isinstance(value, list):
        items = cast(list[object], value)
        if all(isinstance(item, str) for item in items):
            return tuple(cast(list[str], items))
    raise ValueError(f"{label}: write {key} as a list of names in {_REGISTRY}")


def _skill(entry: SkillEntry, row: Mapping[str, object]) -> Skill:
    folder = skill_dir(entry)
    text = (folder / "SKILL.md").read_text(encoding="utf-8")
    fields, _ = parse_frontmatter(text)
    metadata = (fields or {}).get("metadata")
    lines = text.splitlines()
    path = (folder / "SKILL.md").relative_to(repository_root()).as_posix()
    return Skill(
        name=entry.name,
        aliases=entry.aliases,
        phase=_string(row, "phase"),
        runs=_names(row, "runs", entry.name),
        internal=entry.invocation == "internal",
        # A skill that states no kind counts as no workflow; the skill audit reports it.
        kind=metadata.get("type", "") if isinstance(metadata, dict) else "",
        pack=entry.pack,
        link=f"../{path}",
        summary=entry.summary,
        text="\n".join(lines[below_front_matter(lines) or 0 :]),
    )


def read_records() -> Records:
    """The registry and the skills of this checkout. The loader ignores the fields that only
    the map reads, so they are read from the file again here."""
    manifest = load_manifest()
    with (assets_root() / _REGISTRY).open("rb") as handle:
        data = tomllib.load(handle)
    rows = {
        _string(row, "name"): row
        for row in cast(list[Mapping[str, object]], data.get("skills", []))
    }
    phases = tuple(
        Phase(
            id=_string(row, "id"),
            question=_string(row, "question"),
            aside=row.get("aside") is True,
            loop=_names(row, "loop", f"phase {_string(row, 'id')}"),
        )
        for row in cast(list[Mapping[str, object]], data.get("phases", []))
    )
    gaps = tuple(
        Gap(
            id=_string(row, "id"),
            phase=_string(row, "phase"),
            until=_string(row, "until"),
        )
        for row in cast(list[Mapping[str, object]], data.get("gaps", []))
    )
    skills = tuple(_skill(entry, rows[entry.name]) for entry in manifest.skills)
    return Records(phases=phases, skills=skills, gaps=gaps)


def _names_the_skill(text: str, name: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text) is not None


def _phase_problems(phases: Sequence[Phase], known: str) -> list[str]:
    ids = {phase.id for phase in phases}
    found: list[str] = []
    for phase in phases:
        if not phase.question or '"' in phase.question:
            found.append(
                f'phase {phase.id}: write question = "..." in its [[phases]] row, '
                "with no double quote in it"
            )
        if phase.loop is None:
            continue
        unknown = [name for name in phase.loop if name not in ids]
        if len(phase.loop) != 2 or unknown:
            found.append(
                f"phase {phase.id}: write loop with two phases, from and back to, "
                f"each one of: {known}"
            )
    return found


def _skill_problems(skill: Skill, skills: Mapping[str, Skill]) -> list[str]:
    """What is wrong with the `runs` of one skill."""
    if not skill.workflow:
        if skill.runs is None:
            return []
        return [f"{skill.name}: it is no workflow, so delete runs from its row"]
    if skill.runs is None:
        return [
            f"{skill.name}: it is a workflow, so write runs = [...] in its row of "
            f"{_REGISTRY}: the skills it runs, [] for none"
        ]
    found: list[str] = []
    for name in skill.runs:
        other = skills.get(name)
        if other is None:
            found.append(
                f"{skill.name}: runs names {name!r}, which is no skill; write the name "
                "of a skill or take it out"
            )
        elif other.workflow:
            found.append(
                f"{skill.name}: runs names {name!r}, a workflow, and a workflow never "
                "starts another one; take it out of runs"
            )
        elif not _names_the_skill(skill.text, name):
            found.append(
                f"{skill.name}: runs names {name!r}, but its SKILL.md does not; take it "
                "out of runs, or name it in the text"
            )
    return found


def _gap_problems(
    gap: Gap, taken: frozenset[str], ids: frozenset[str], known: str
) -> list[str]:
    label = f"gap {gap.id}"
    found: list[str] = []
    if gap.id in taken:
        found.append(
            f"{label}: a skill has this name or alias; delete the [[gaps]] row or give "
            "it another id"
        )
    if gap.phase not in ids:
        found.append(f"{label}: write phase as one of: {known}")
    if not gap.until.strip():
        found.append(f'{label}: write until = "...", what a team does until then')
    if any(mark in gap.id + gap.until for mark in "|\n\r"):
        found.append(f'{label}: write its texts on one line each, without "|"')
    return found


def problems(
    phases: Sequence[Phase], skills: Sequence[Skill], gaps: Sequence[Gap]
) -> list[str]:
    """Every defect, each with the row it is in and what to write. Empty when all is well."""
    ids = frozenset(phase.id for phase in phases)
    known = ", ".join(phase.id for phase in phases)
    by_name = {skill.name: skill for skill in skills}
    run = {name for skill in skills if skill.workflow for name in skill.runs or ()}
    found = _phase_problems(phases, known)
    for skill in skills:
        if not skill.phase:
            found.append(
                f'{skill.name}: write phase = "..." in its row of {_REGISTRY}, '
                f"one of: {known}"
            )
        elif skill.phase not in ids:
            found.append(
                f"{skill.name}: phase {skill.phase!r} is no phase; write one of: {known}"
            )
        found.extend(_skill_problems(skill, by_name))
        if skill.internal and skill.name not in run:
            found.append(
                f"{skill.name}: it is internal, so a person cannot start it; write it "
                "into runs of the workflow that runs it"
            )
    taken = frozenset(by_name).union(*(skill.aliases for skill in skills))
    for gap in gaps:
        found.extend(_gap_problems(gap, taken, ids, known))
    return found
