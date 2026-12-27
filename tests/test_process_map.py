"""The process map: every skill has a place, and the pages that show the map agree with it.

The records come from `process_map.py`. The checks are functions of plain records, so each
defect is planted in made-up ones, and nothing is patched.
"""

from collections.abc import Sequence
from dataclasses import replace

import pytest
from process_map import Gap, Phase, Skill, problems, read_records

from lemmi_ai_kit.manifest import load_manifest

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
            (Phase("plan", 'What "exactly"?'), *_PHASES[1:]),
            _SKILLS,
            _GAPS,
            ("phase plan", "no double quote"),
            id="a question holds a double quote",
        ),
        pytest.param(
            (*_PHASES[:2], replace(_PHASES[2], loop=("close", "ship"))),
            _SKILLS,
            _GAPS,
            ("phase learn", "write loop with two phases"),
            id="the way back names an unknown phase",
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
