"""The process map: the renderer of the generated part of `docs/process-map.md`.

    uv run python -B tests/process_map.py

`-B` is part of the command: the renderer imports the package, whose folder is inside the Core pack,
and bytecode written there would ship with it.

It takes no option: it reads the registry, writes the part of the page between its two markers
and prints one line. It exits 2 and changes nothing when a marker is missing or stands there
twice, when the registry has a defect, or when a drawing would be over a limit.

A repository-only helper: no user needs it. One function reads `manifest.toml` and each `SKILL.md`,
with the pages of its own `references/` that it links, into plain records; `problems` names the
defects of those records and `render` draws them. Both take plain values, so the tests hand them
made-up records and patch nothing.
"""

from __future__ import annotations

import re
import sys
import tomllib
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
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

PAGE = "docs/process-map.md"
COMMAND = "uv run python -B tests/process_map.py"

_WORKFLOW = "workflow"
_REGISTRY = "manifest.toml"
# A link of a SKILL.md to a page of its own references/ folder, with or without a heading.
_LINKED_PAGE = re.compile(r"\]\((references/[\w.-]+\.md)(?:#[\w-]*)?\)")

# The two marker lines of the page. The first one goes on with words for a person.
_BEGIN = "<!-- process-map:begin"
_END = "<!-- process-map:end -->"

# The limits of the drawings. Over one of them nothing is cut: the command stops.
_MAX_BOXES = 12
_MAX_COLUMNS = 80
_MAX_LINES = 90
# Inside a box of the text drawing: the column of the pack's name, and what is left for names
# between the two sides, each a bar and a space.
_LABEL_WIDTH = 16
_NAMES_WIDTH = _MAX_COLUMNS - _LABEL_WIDTH - 4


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
    """One skill as the map sees it: its registry row and what its own text says (`skill_text`)."""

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


def skill_text(folder: Path) -> str:
    """The text of a skill as the map reads it: its `SKILL.md` below the front matter, and each
    page of its own `references/` folder that `SKILL.md` links. A short first page may send a
    task to a longer page, and the skills a workflow runs are then named there."""
    lines = (folder / "SKILL.md").read_text(encoding="utf-8").splitlines()
    body = "\n".join(lines[below_front_matter(lines) or 0 :])
    pages = [body]
    for link in dict.fromkeys(_LINKED_PAGE.findall(body)):
        page = folder / link
        if page.is_file():
            pages.append(page.read_text(encoding="utf-8"))
    return "\n".join(pages)


def _skill(entry: SkillEntry, row: Mapping[str, object]) -> Skill:
    folder = skill_dir(entry)
    text = (folder / "SKILL.md").read_text(encoding="utf-8")
    fields, _ = parse_frontmatter(text)
    metadata = (fields or {}).get("metadata")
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
        text=skill_text(folder),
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
                f"{skill.name}: runs names {name!r}, but neither its SKILL.md nor a page "
                "of its references/ that SKILL.md links does; take it out of runs, or name "
                "it in the text"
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
    for table, row, listed in (
        ("phases", "phase", [phase.id for phase in phases]),
        ("gaps", "gap", [gap.id for gap in gaps]),
    ):
        found.extend(
            f"{row} {name}: two [[{table}]] rows have this id; keep one"
            for name, times in Counter(listed).items()
            if times > 1
        )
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


def _by_pack(skills: Sequence[Skill]) -> dict[str, list[Skill]]:
    """Packs in the order in which they first come in the registry, each with its skills."""
    packs: dict[str, list[Skill]] = {}
    for skill in skills:
        packs.setdefault(skill.pack, []).append(skill)
    return packs


def _in_phase(phase: Phase, skills: Sequence[Skill]) -> list[Skill]:
    """The skills of one phase, pack by pack."""
    here = _by_pack([skill for skill in skills if skill.phase == phase.id])
    return [skill for group in here.values() for skill in group]


def _wrap(names: Sequence[str], width: int) -> list[str]:
    """Names with commas between them, on lines of `width`. A name is never cut."""
    lines: list[str] = []
    line = ""
    for index, name in enumerate(names):
        word = name if index == len(names) - 1 else f"{name},"
        joined = f"{line} {word}" if line else word
        if line and len(joined) > width:
            lines.append(line)
            line = word
        else:
            line = joined
    if line:
        lines.append(line)
    return lines


def _count(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def _picture(
    phases: Sequence[Phase], skills: Sequence[Skill], gaps: Sequence[Gap]
) -> list[str]:
    """The Mermaid picture: one box for each phase, the line of arrows and the way back."""
    lines = [
        "```mermaid",
        '%%{init: {"flowchart": {"wrappingWidth": 520}}}%%',
        "flowchart TB",
    ]
    for number, phase in enumerate(phases, 1):
        here = _in_phase(phase, skills)
        missing = sum(gap.phase == phase.id for gap in gaps)
        counts = _count(len(here), "skill")
        if missing:
            counts += f", {_count(missing, 'step')} missing"
        parts = (
            f"<b>{number} {phase.id.upper()}</b>",
            f"<i>{phase.question}</i>",
            ", ".join(skill.name for skill in here if skill.workflow),
            counts,
        )
        label = "<br/>".join(part for part in parts if part)
        opening, closing = ('("', '")') if phase.aside else ('["', '"]')
        lines.append(f"    {phase.id}{opening}{label}{closing}")
    in_line = [phase.id for phase in phases if not phase.aside]
    if len(in_line) > 1:
        lines.append("    " + " --> ".join(in_line))
    for phase in phases:
        if phase.loop is not None:
            start, back = phase.loop
            lines.append(f"    {start} --> {phase.id} -.-> {back}")
    return [*lines, "```"]


def _box(
    number: int, phase: Phase, here: Sequence[Skill], missing: Sequence[str]
) -> list[str]:
    title = f"┌─ {number} {phase.id.upper()}: {phase.question} "
    lines = [title + "─" * (_MAX_COLUMNS - 1 - len(title)) + "┐"]
    rows = [
        (pack, [skill.name + ("*" if skill.workflow else "") for skill in group])
        for pack, group in _by_pack(here).items()
    ]
    if missing:
        rows.append(("MISSING", list(missing)))
    for label, names in rows:
        # A longer name would run into the first skill, with no gap between them.
        if len(label) >= _LABEL_WIDTH:
            raise ValueError(
                f"the pack name {label!r} has {len(label)} letters; "
                f"the limit is {_LABEL_WIDTH - 1}: choose a shorter pack name, or raise "
                "_LABEL_WIDTH in tests/process_map.py, which widens that column in every box"
            )
        for index, part in enumerate(_wrap(names, _NAMES_WIDTH)):
            left = label if index == 0 else ""
            lines.append(f"│ {left:<{_LABEL_WIDTH}}{part:<{_NAMES_WIDTH}} │")
    return [*lines, "└" + "─" * (_MAX_COLUMNS - 2) + "┘"]


def _drawing(
    phases: Sequence[Phase], skills: Sequence[Skill], gaps: Sequence[Gap]
) -> list[str]:
    """The same as text: a box for each phase with every skill and missing step in it."""
    lines: list[str] = []
    for index, phase in enumerate(phases):
        if index:
            arrow = not phase.aside and not phases[index - 1].aside
            lines.append(" " * (_MAX_COLUMNS // 2 - 1) + "▼" if arrow else "")
        missing = [gap.id for gap in gaps if gap.phase == phase.id]
        lines.extend(_box(index + 1, phase, _in_phase(phase, skills), missing))
    return lines


def _workflows(skills: Sequence[Skill]) -> list[str]:
    """Each workflow with the skills it runs, in the order of the map."""
    flows = [skill for skill in skills if skill.workflow]
    width = max((len(skill.name) for skill in flows), default=0) + 2
    indent = width + len("─▶ ")
    lines: list[str] = []
    for skill in flows:
        parts = _wrap(skill.runs or (), _MAX_COLUMNS - indent)
        parts = parts or ["no other skill of the kit"]
        lines.append(f"{skill.name:<{width}}─▶ {parts[0]}")
        lines.extend(" " * indent + part for part in parts[1:])
    return lines


def render(
    phases: Sequence[Phase], skills: Sequence[Skill], gaps: Sequence[Gap]
) -> str:
    """The generated part of the page. Records with a defect are for `problems` to name first;
    a drawing over a limit raises ValueError, which names the limit."""
    if len(phases) > _MAX_BOXES:
        raise ValueError(
            f"the picture would have {len(phases)} boxes, and the limit is {_MAX_BOXES}"
        )
    ordered = [skill for phase in phases for skill in _in_phase(phase, skills)]
    drawing = _drawing(phases, skills, gaps)
    if len(drawing) > _MAX_LINES:
        raise ValueError(
            f"the text drawing would have {len(drawing)} lines, "
            f"and the limit is {_MAX_LINES}"
        )
    workflows = _workflows(ordered)
    for line in (*drawing, *workflows):
        if len(line) > _MAX_COLUMNS:
            # The frame signs are left out: not every console can print them.
            words = line.encode("ascii", "ignore").decode().strip()
            raise ValueError(
                f"a line of a drawing would be {len(line)} columns wide, "
                f"and the limit is {_MAX_COLUMNS}: {words}"
            )
    lines = [
        "## The picture",
        "",
        *_picture(phases, skills, gaps),
        "",
        "## The same as text, with every skill",
        "",
        "```text",
        *drawing,
        "```",
        "",
        "## The workflows",
        "",
        "```text",
        *workflows,
        "```",
        "",
        "## Every skill",
        "",
        "| Phase | Skill | Kind | Pack | What it does |",
        "|---|---|---|---|---|",
    ]
    for skill in ordered:
        summary = skill.summary.replace("|", "\\|")
        lines.append(
            f"| {skill.phase} | [{skill.name}]({skill.link}) | {skill.kind} "
            f"| {skill.pack} | {summary} |"
        )
    lines += [
        "",
        "## What the kit does not have",
        "",
        "| Phase | Missing step | What a team does until then |",
        "|---|---|---|",
    ]
    for phase in phases:
        lines.extend(
            f"| {gap.phase} | {gap.id} | {gap.until} |"
            for gap in gaps
            if gap.phase == phase.id
        )
    return "\n".join(lines) + "\n"


def page_with(page: str, part: str) -> str:
    """The page with `part` between its two marker lines, every other byte as it was."""
    lines = page.splitlines(keepends=True)
    begins = [i for i, line in enumerate(lines) if line.startswith(_BEGIN)]
    ends = [i for i, line in enumerate(lines) if line.rstrip() == _END]
    if len(begins) != 1 or len(ends) != 1 or begins[0] > ends[0]:
        raise ValueError(
            f"{PAGE}: it needs one line that begins {_BEGIN!r} and, below it, one line "
            f"{_END!r}; found {len(begins)} and {len(ends)}"
        )
    newline = "\r\n" if lines[begins[0]].endswith("\r\n") else "\n"
    between = f"\n{part}\n".replace("\n", newline)
    return "".join((*lines[: begins[0] + 1], between, *lines[ends[0] :]))


def write(page: Path, records: Records) -> int:
    """Write `records` into `page`: 0 when the page shows them now, 2 and no change when not."""
    found = problems(records.phases, records.skills, records.gaps)
    if not found:
        try:
            old = page.read_bytes().decode("utf-8")
            new = page_with(old, render(records.phases, records.skills, records.gaps))
        except (OSError, ValueError) as error:
            found = [str(error)]
        else:
            if new == old:
                print(f"{page.name} is up to date")
            else:
                page.write_bytes(new.encode("utf-8"))
                print(f"wrote {page.name}")
            return 0
    print("\n".join(found), file=sys.stderr)
    return 2


def main() -> int:
    try:
        records = read_records()
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    return write(repository_root() / PAGE, records)


if __name__ == "__main__":
    sys.exit(main())
