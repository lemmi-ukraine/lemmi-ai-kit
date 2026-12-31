"""The process map: every skill has a place, and the pages that show the map agree with it.

The records come from `process_map.py`. The checks are functions of plain records, so each
defect is planted in made-up ones, and nothing is patched.
"""

import re
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from process_map import (
    COMMAND,
    PAGE,
    Gap,
    Phase,
    Records,
    Skill,
    page_with,
    problems,
    read_records,
    render,
    skill_text,
    write,
)

from lemmi_ai_kit import cli
from lemmi_ai_kit.manifest import PACK_PLUGIN_NAMES, load_manifest, repository_root

pytestmark = pytest.mark.whole_surface


# --- the registry ----------------------------------------------------------------------------


def test_the_registry_gives_every_skill_a_place() -> None:
    records = read_records()

    found = problems(records.phases, records.skills, records.gaps)

    assert not found, "\n".join(found)
    assert records.skills
    assert len(records.skills) == len(load_manifest().skills)


def _skill(
    name: str,
    *,
    phase: str = "plan",
    runs: tuple[str, ...] | None = None,
    workflow: bool = False,
    internal: bool = False,
    pack: str = "core",
    link: str = "",
    text: str = "",
    aliases: tuple[str, ...] = (),
) -> Skill:
    return Skill(
        name=name,
        aliases=aliases,
        phase=phase,
        runs=runs,
        internal=internal,
        kind="workflow" if workflow else "task",
        pack=pack,
        link=link or f"../plugins/{pack}/skills/{name}/SKILL.md",
        summary=f"{name} summary",
        text=text,
    )


_PHASES = (
    Phase("plan", "What exactly?"),
    Phase("close", "Is it done?"),
    Phase("learn", "What did it teach?", aside=True, loop=("close", "plan")),
)
_SKILLS = (
    _skill("make-plan", runs=("check-plan",), workflow=True, text="Run check-plan."),
    _skill("check-plan", internal=True),
    _skill("end-task", phase="close", aliases=("finish-task",)),
)
_GAPS = (Gap("deployment", "close", "Deploy by hand."),)


def _with_skill(name: str, **changes: object) -> tuple[Skill, ...]:
    return tuple(
        replace(skill, **changes) if skill.name == name else skill  # pyright: ignore[reportArgumentType]
        for skill in _SKILLS
    )


def test_the_made_up_registry_has_no_defect() -> None:
    assert problems(_PHASES, _SKILLS, _GAPS) == []


@pytest.mark.parametrize(
    ("phases", "skills", "gaps", "words"),
    [
        pytest.param(
            _PHASES,
            _with_skill("end-task", phase=""),
            _GAPS,
            ("end-task", 'write phase = "..."', "plan, close, learn"),
            id="a skill has no phase",
        ),
        pytest.param(
            _PHASES,
            _with_skill("end-task", phase="ship"),
            _GAPS,
            ("end-task", "'ship'", "write one of: plan"),
            id="a skill has a phase that is none",
        ),
        pytest.param(
            _PHASES,
            (*_SKILLS, _skill("other-flow", workflow=True)),
            _GAPS,
            ("other-flow", "write runs = [...]"),
            id="a workflow has no list",
        ),
        pytest.param(
            _PHASES,
            _with_skill("end-task", runs=()),
            _GAPS,
            ("end-task", "delete runs"),
            id="a skill that is no workflow has a list",
        ),
        pytest.param(
            _PHASES,
            _with_skill("make-plan", runs=("check-plan", "no-such"), text="check-plan"),
            _GAPS,
            ("make-plan", "'no-such'", "which is no skill"),
            id="a workflow runs a name that is no skill",
        ),
        pytest.param(
            _PHASES,
            _with_skill("make-plan", runs=("check-plan", "end-task")),
            _GAPS,
            ("make-plan", "'end-task'", "name it in the text"),
            id="a workflow runs a skill its text does not name",
        ),
        pytest.param(
            _PHASES,
            (
                *_SKILLS,
                _skill(
                    "other-flow", runs=("make-plan",), workflow=True, text="make-plan"
                ),
            ),
            _GAPS,
            ("other-flow", "'make-plan'", "take it out of runs"),
            id="a workflow runs a workflow",
        ),
        pytest.param(
            _PHASES,
            (*_SKILLS, _skill("lost-check", internal=True)),
            _GAPS,
            ("lost-check", "into runs of the workflow"),
            id="an internal skill is run by no workflow",
        ),
        pytest.param(
            _PHASES,
            _SKILLS,
            (Gap("finish-task", "close", "By hand."),),
            ("gap finish-task", "name or alias", "another id"),
            id="a missing step has the name of a skill",
        ),
        pytest.param(
            _PHASES,
            _SKILLS,
            (Gap("deployment", "ship", "By hand."),),
            ("gap deployment", "write phase as one of"),
            id="a missing step has an unknown phase",
        ),
        pytest.param(
            _PHASES,
            _SKILLS,
            (Gap("deployment", "close", ""),),
            ("gap deployment", 'write until = "..."'),
            id="a missing step says nothing to do",
        ),
        pytest.param(
            _PHASES,
            _SKILLS,
            (Gap("deployment", "close", "By hand | by script."),),
            ("gap deployment", "on one line"),
            id="the text of a missing step holds a pipe",
        ),
        pytest.param(
            _PHASES,
            _SKILLS,
            (Gap("deployment", "close", "By hand.\nBy script."),),
            ("gap deployment", "on one line"),
            id="the text of a missing step holds a line break",
        ),
        pytest.param(
            (Phase("plan", 'What "exactly"?'), *_PHASES[1:]),
            _SKILLS,
            _GAPS,
            ("phase plan", "no double quote"),
            id="a question holds a double quote",
        ),
        pytest.param(
            (Phase("plan", ""), *_PHASES[1:]),
            _SKILLS,
            _GAPS,
            ("phase plan", 'write question = "..."'),
            id="a phase has no question",
        ),
        pytest.param(
            (*_PHASES[:2], replace(_PHASES[2], loop=("close", "ship"))),
            _SKILLS,
            _GAPS,
            ("phase learn", "write loop with two phases"),
            id="the way back names an unknown phase",
        ),
        pytest.param(
            (*_PHASES[:2], replace(_PHASES[2], loop=("ship", "plan"))),
            _SKILLS,
            _GAPS,
            ("phase learn", "write loop with two phases"),
            id="the way back starts at an unknown phase",
        ),
        pytest.param(
            (*_PHASES, _PHASES[0]),
            _SKILLS,
            _GAPS,
            ("phase plan", "two [[phases]] rows"),
            id="two phases have one id",
        ),
        pytest.param(
            _PHASES,
            _SKILLS,
            (*_GAPS, *_GAPS),
            ("gap deployment", "two [[gaps]] rows"),
            id="two missing steps have one id",
        ),
    ],
)
def test_each_defect_is_named_once(
    phases: Sequence[Phase],
    skills: Sequence[Skill],
    gaps: Sequence[Gap],
    words: tuple[str, ...],
) -> None:
    found = problems(phases, skills, gaps)

    assert len(found) == 1, found
    for word in words:
        assert word in found[0]


@pytest.mark.parametrize(
    "skills",
    [
        pytest.param(
            (*_SKILLS, _skill("lone-flow", runs=(), workflow=True)),
            id="a workflow that runs nothing",
        ),
        pytest.param(
            (
                *_SKILLS,
                _skill(
                    "other-flow", runs=("check-plan",), workflow=True, text="check-plan"
                ),
            ),
            id="an internal skill that two workflows run",
        ),
    ],
)
def test_an_allowed_entry_is_no_defect(skills: Sequence[Skill]) -> None:
    assert problems(_PHASES, skills, _GAPS) == []


def _skill_folder(root: Path) -> Path:
    """A made-up skill whose short first page links one page of its references and not another."""
    (root / "references").mkdir(parents=True)
    (root / "SKILL.md").write_text(
        "---\nname: make-plan\n---\n\n# Make a plan\n\n"
        "Anything more than a small plan: [the whole way](references/whole-way.md#steps).\n",
        encoding="utf-8",
    )
    (root / "references" / "whole-way.md").write_text(
        "# The whole way\n\n## Steps\n\nRun check-plan.\n", encoding="utf-8"
    )
    (root / "references" / "notes.md").write_text("Run end-task.\n", encoding="utf-8")
    return root


def test_a_skill_named_on_a_page_the_skill_md_links_counts(tmp_path: Path) -> None:
    text = skill_text(_skill_folder(tmp_path / "make-plan"))

    assert problems(_PHASES, _with_skill("make-plan", text=text), _GAPS) == []


def test_a_skill_named_only_on_a_page_the_skill_md_does_not_link_is_named(
    tmp_path: Path,
) -> None:
    text = skill_text(_skill_folder(tmp_path / "make-plan"))

    found = problems(
        _PHASES,
        _with_skill("make-plan", runs=("check-plan", "end-task"), text=text),
        _GAPS,
    )

    assert len(found) == 1, found
    assert "'end-task'" in found[0] and "name it in the text" in found[0]


# --- the command -----------------------------------------------------------------------------


def test_the_printed_command_writes_no_bytecode() -> None:
    # The renderer imports the package, whose folder is inside the Core pack: without -B the
    # command that the pages give leaves bytecode there, and bytecode ships.
    assert "-B" in COMMAND.split()
    for page in (PAGE, "CONTRIBUTING.md", "docs/authoring-a-pack.md"):
        text = (repository_root() / page).read_text(encoding="utf-8")
        assert f"`{COMMAND}`" in text, page
    # What `new-pack` prints names it too; the call builds a list and writes nothing.
    steps = cli._registration_steps(  # pyright: ignore[reportPrivateUsage]
        repository_root(), "zz-probe", "lemmi-ai-kit-zz-probe"
    )
    assert any(f"`{COMMAND}`" in what for _, what in steps)


# --- the page --------------------------------------------------------------------------------

_HAND_PAGE = (
    "# The map\n\nBy hand, above.\n\n"
    "<!-- process-map:begin (generated) -->\n"
    "an old part\n"
    "<!-- process-map:end -->\n\n"
    "By hand, below.\n"
)


def _real_page() -> str:
    return (repository_root() / PAGE).read_text(encoding="utf-8")


def _block(page: str, heading: str) -> list[str]:
    """The lines of the first fenced block below a heading of the page."""
    lines = page.split(f"\n## {heading}\n", 1)[1].split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith("```"))
    return lines[start + 1 : lines.index("```", start + 1)]


def _text_boxes(lines: Sequence[str]) -> dict[str, list[str]]:
    """Phase -> every name inside its box of the text drawing."""
    boxes: dict[str, list[str]] = {}
    phase = ""
    for line in lines:
        title = re.match(r"┌─ \d+ ([A-Z-]+): ", line)
        if title:
            phase = title.group(1).lower()
            boxes[phase] = []
        elif line.startswith("│"):
            boxes[phase] += re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", line[18:])
    return boxes


def test_the_page_shows_the_registry_of_today() -> None:
    records = read_records()
    page = _real_page()

    written = page_with(page, render(records.phases, records.skills, records.gaps))

    assert page == written, f"{PAGE} is old; write it again: {COMMAND}"


def test_the_command_writes_an_old_part_and_nothing_else(tmp_path: Path) -> None:
    page = tmp_path / "map.md"
    page.write_bytes(_HAND_PAGE.encode("utf-8"))
    records = Records(_PHASES, _SKILLS, _GAPS)

    assert write(page, records) == 0
    written = page.read_bytes().decode("utf-8")
    head, tail = _HAND_PAGE.split("an old part\n")
    assert written == f"{head}\n{render(_PHASES, _SKILLS, _GAPS)}\n{tail}"

    assert write(page, records) == 0
    assert page.read_bytes().decode("utf-8") == written


@pytest.mark.parametrize(
    ("text", "skills"),
    [
        pytest.param(
            _HAND_PAGE.replace("<!-- process-map:end -->\n", ""),
            _SKILLS,
            id="no end marker",
        ),
        pytest.param(
            _HAND_PAGE.replace("an old part\n", "<!-- process-map:begin -->\n"),
            _SKILLS,
            id="two begin markers",
        ),
        pytest.param(
            _HAND_PAGE,
            (*_SKILLS, _skill("lost-check", internal=True)),
            id="a registry with a defect",
        ),
    ],
)
def test_the_command_stops_and_changes_nothing(
    tmp_path: Path, text: str, skills: tuple[Skill, ...]
) -> None:
    page = tmp_path / "map.md"
    page.write_bytes(text.encode("utf-8"))

    assert write(page, Records(_PHASES, skills, _GAPS)) == 2

    assert page.read_bytes() == text.encode("utf-8")


def test_the_picture_shows_each_phase_once() -> None:
    records = read_records()
    lines = _block(_real_page(), "The picture")
    box = re.compile(r'    ([a-z-]+)(?:\["|\(")(.*)(?:"\]|"\))')
    boxes = [match for line in lines if (match := box.fullmatch(line))]
    ids = [phase.id for phase in records.phases]

    assert [match.group(1) for match in boxes] == ids
    assert 0 < len(boxes) <= 12
    listed: list[str] = []
    for phase, match in zip(records.phases, boxes, strict=True):
        parts = match.group(2).split("<br/>")
        here = [skill for skill in records.skills if skill.phase == phase.id]
        missing = sum(gap.phase == phase.id for gap in records.gaps)
        assert parts[1] == f"<i>{phase.question}</i>"
        assert parts[-1].startswith(f"{len(here)} skill")
        assert (f", {missing} step" in parts[-1]) == bool(missing)
        flows = parts[2].split(", ") if len(parts) == 4 else []
        assert sorted(flows) == sorted(skill.name for skill in here if skill.workflow)
        listed += flows
    assert sorted(listed) == sorted(s.name for s in records.skills if s.workflow)

    # Every other line is the setting, the head, or an arrow between known phases.
    rest = [line for line in lines if not box.fullmatch(line)]
    assert rest[0].startswith("%%{init:") and rest[1] == "flowchart TB"
    arrows = rest[2:]
    for arrow in arrows:
        assert set(re.split(r" -->? | -\.-> ", arrow.strip())) <= set(ids), arrow
    for phase in records.phases:
        if phase.loop is not None:
            start, back = phase.loop
            assert f"    {start} --> {phase.id} -.-> {back}" in arrows


def test_the_text_names_each_skill_and_missing_step_once() -> None:
    records = read_records()
    lines = _block(_real_page(), "The same as text, with every skill")

    boxes = _text_boxes(lines)

    assert list(boxes) == [phase.id for phase in records.phases]
    for phase in records.phases:
        expected = [s.name for s in records.skills if s.phase == phase.id]
        expected += [gap.id for gap in records.gaps if gap.phase == phase.id]
        assert sorted(boxes[phase.id]) == sorted(expected), phase.id
    assert len(lines) <= 90
    assert max(len(line) for line in lines) <= 80


def _section(page: str, heading: str) -> list[str]:
    """The lines of one section of the page, up to the next heading or the end marker."""
    lines = page.split(f"\n## {heading}\n", 1)[1].split("\n")
    end = next(i for i, line in enumerate(lines) if line.startswith(("## ", "<!-- ")))
    return lines[:end]


def _table(lines: Sequence[str]) -> list[list[str]]:
    """The cells of each row of the first table in `lines`, below its head and rule."""
    rows = [line for line in lines if line.startswith("| ")][1:]
    return [
        [cell.strip() for cell in re.split(r"(?<!\\)\|", row)[1:-1]] for row in rows
    ]


def _workflow_runs(lines: Sequence[str]) -> dict[str, list[str]]:
    """Workflow -> the skills its lines in "The workflows" name. A line that begins with a
    space goes on with the names of the line above it."""
    runs: dict[str, list[str]] = {}
    name = ""
    for line in lines:
        names = line
        if not line.startswith(" "):
            name, _, names = line.partition("─▶")
            name = name.strip()
            runs[name] = []
        names = names.strip()
        if names and names != "no other skill of the kit":
            runs[name] += [part.strip() for part in names.rstrip(",").split(",")]
    return runs


def test_the_other_sections_show_what_the_records_say() -> None:
    # Read from the page as it stands, so a fault of the renderer shows even when the page
    # was written by that renderer and the test above finds it up to date.
    records = read_records()
    page = _real_page()

    flows = _workflow_runs(_block(page, "The workflows"))
    assert flows == {s.name: list(s.runs or ()) for s in records.skills if s.workflow}

    shown = [
        (*row[:4], row[4].replace("\\|", "|"))
        for row in _table(_section(page, "Every skill"))
    ]
    assert sorted(shown) == sorted(
        (s.phase, f"[{s.name}]({s.link})", s.kind, s.pack, s.summary)
        for s in records.skills
    )

    missing = [
        tuple(row) for row in _table(_section(page, "What the kit does not have"))
    ]
    assert sorted(missing) == sorted((g.phase, g.id, g.until) for g in records.gaps)


@pytest.mark.parametrize(
    ("phases", "skills", "limit"),
    [
        pytest.param(
            _PHASES,
            (*_SKILLS, _skill("x" * 70)),
            "the limit is 80",
            id="a name of 70 letters",
        ),
        pytest.param(
            _PHASES,
            (*_SKILLS, *(_skill(f"made-up-skill-number-{n:03}") for n in range(200))),
            "the limit is 90",
            id="200 skills in one phase",
        ),
        pytest.param(
            tuple(Phase(f"phase-{n}", "Why?") for n in range(13)),
            (),
            "the limit is 12",
            id="13 phases",
        ),
        pytest.param(
            _PHASES,
            (*_SKILLS, _skill("y", pack="x" * 16)),
            "the limit is 15: choose a shorter pack name, or raise _LABEL_WIDTH",
            id="a pack name that leaves no gap before the skills",
        ),
    ],
)
def test_a_drawing_over_a_limit_is_refused(
    phases: Sequence[Phase], skills: Sequence[Skill], limit: str
) -> None:
    with pytest.raises(ValueError, match=limit):
        render(phases, skills, ())


def test_a_skill_that_moves_is_shown_under_its_new_pack_and_folder() -> None:
    link = "../plugins/learning/skills/end-task/SKILL.md"
    moved = _with_skill("end-task", pack="learning", link=link)

    before = render(_PHASES, _SKILLS, _GAPS)
    after = render(_PHASES, moved, _GAPS)

    def row(part: str) -> str:
        return next(line for line in part.split("\n") if line.startswith("│ learning"))

    assert "│ learning" not in before
    assert "end-task" in row(after)
    assert _text_boxes(_block(f"\n{after}", "The same as text, with every skill"))[
        "close"
    ] == ["end-task", "deployment"]
    assert f"| close | [end-task]({link}) | task | learning |" in after


# --- the page on changing steps --------------------------------------------------------------


def _full_names(text: str) -> tuple[list[str], list[str]]:
    """Every full skill name and install name in a text, and those of them the kit lacks."""
    real = {f"{skill.plugin_name}:{skill.name}" for skill in load_manifest().skills}
    real |= {f"{plugin}@lemmi" for plugin in PACK_PLUGIN_NAMES.values()}
    read = re.findall(r"lemmi-ai-kit-[a-z-]+(?::[a-z0-9-]+|@lemmi)", text)
    return read, [name for name in read if name not in real]


def test_the_changing_page_names_only_what_the_kit_has() -> None:
    page = (repository_root() / "docs/changing-steps.md").read_text(encoding="utf-8")

    read, unknown = _full_names(page)
    assert len(read) >= 4
    assert unknown == []

    wrong = page.replace("-core:release-readiness", "-research:release-readiness")
    assert _full_names(wrong)[1] == ["lemmi-ai-kit-research:release-readiness"]
    # The four learning skills are in the pack Learning: only its prefix and its install name are right for them.
    moved = "lemmi-ai-kit-learning:session-retrospective lemmi-ai-kit-learning@lemmi"
    assert _full_names(moved)[1] == []
    old = moved.split()[0].replace("-learning:", "-core:")  # the name it had in Core
    assert _full_names(old)[1] == [old]


# --- the README ------------------------------------------------------------------------------


def _readme_faults(readme: str) -> tuple[int, int, list[str]]:
    """The skills read from the table of "How it works", the boxes read from the picture above
    it, and where either differs from the registry."""
    records = read_records()
    phase_of = {skill.name: skill.phase for skill in records.skills}
    known = {phase.id for phase in records.phases}
    section = readme.split("\n## How it works\n", 1)[1].split("\n## ", 1)[0]
    picture = section.split("```mermaid\n", 1)[1].split("\n```", 1)[0]
    table = section.split("| Phase | What happens | Skills |\n", 1)[1]
    # A box of any shape, its label quoted or not: an id and then an opening bracket.
    labels = re.findall(r'\w[\[({>]+[/\\]*"?([^"\[\](){}]+)', picture)
    boxes = [label.split("<br/>")[0] for label in labels]
    faults = [
        f"the picture's box {box!r} has the name of no phase"
        for box in boxes
        if box.lower() not in known
    ]
    read = 0
    for row in table.split("\n\n", 1)[0].split("\n")[1:]:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        phase = cells[0].lower()
        if phase not in known:
            faults.append(f"the row {cells[0]!r} has the name of no phase")
        for name in re.findall(r"`([a-z0-9-]+)`", cells[-1]):
            if name in phase_of:
                read += 1
                if phase_of[name] != phase:
                    faults.append(
                        f"the row {cells[0]!r} names `{name}`, "
                        f"whose phase is {phase_of[name]}"
                    )
    return read, len(boxes), faults


def test_the_readme_and_the_registry_agree() -> None:
    readme = (repository_root() / "README.md").read_text(encoding="utf-8")

    read, boxes, faults = _readme_faults(readme)

    assert faults == []
    assert read >= 10
    assert boxes >= 6


@pytest.mark.parametrize(
    ("old", "new", "named"),
    [
        pytest.param(
            "with your approval | `learning-consolidator` |",
            "with your approval | `learning-consolidator`, `task-learnings` |",
            "`task-learnings`",
            id="a skill in the row of another phase",
        ),
        pytest.param(
            'review["Review<br/>',
            'review["Check<br/>',
            "'Check'",
            id="a box with the name of no phase",
        ),
        pytest.param(
            'learn["Learn<br/>lessons become rules"]',
            'learn("Lern<br/>lessons become rules")',
            "'Lern'",
            id="a round box with the name of no phase",
        ),
    ],
)
def test_a_readme_that_differs_is_named(old: str, new: str, named: str) -> None:
    readme = (repository_root() / "README.md").read_text(encoding="utf-8")
    assert readme.count(old) == 1

    faults = _readme_faults(readme.replace(old, new))[2]

    assert len(faults) == 1, faults
    assert named in faults[0]
