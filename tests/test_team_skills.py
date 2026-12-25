"""The two skills for a team's tasks and docs: what a session loads of them all the time stays short.

The name, `description` and `when_to_use` of every skill stand in each session's list, whether or not the
skill is used, so the two texts together have a limit of their own here, below the one of the skill audit.
"""

from pathlib import Path

import pytest

from lemmi_ai_kit.checks import parse_frontmatter

_SKILLS = Path(__file__).resolve().parents[1] / "plugins" / "core" / "skills"
_TEAM_SKILLS = ("team-docs", "team-progress")
_LIMIT = 550


def _listed(text: str) -> int:
    """How many characters of a `SKILL.md` stand in the list of skills, its name left out."""
    fields, error = parse_frontmatter(text)
    assert fields is not None, error
    description, when = fields.get("description"), fields.get("when_to_use", "")
    assert isinstance(description, str) and description
    assert isinstance(when, str)
    return len(description) + len(when)


@pytest.mark.parametrize("skill", _TEAM_SKILLS)
def test_what_every_session_loads_of_a_team_skill_is_short(skill: str) -> None:
    text = (_SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert _listed(text) <= _LIMIT


def test_the_length_counts_both_texts() -> None:
    def skill(description: int, when: int) -> str:
        return (
            f"---\nname: x\ndescription: >\n  {'d' * description}\n"
            f"when_to_use: >\n  {'w' * when}\n---\n"
        )

    assert _listed(skill(_LIMIT, 1)) == _LIMIT + 1
    assert _listed(skill(300, 200)) == 500
