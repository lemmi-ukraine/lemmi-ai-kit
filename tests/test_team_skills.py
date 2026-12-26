"""The two skills for a team's tasks and docs: what a session loads of them all the time stays short.

The name, `description` and `when_to_use` of every skill stand in each session's list, whether or not the
skill is used, so the two texts together have a limit of their own here, below the one of the skill audit.

And the loop of `team-progress` that reads pull requests, a script an agent copies, runs as it is printed.
"""

import json
import os
import re
import subprocess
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


@pytest.mark.skipif(os.name == "nt", reason="the loop is for a POSIX shell")
@pytest.mark.parametrize("shell", ["sh", "bash", "zsh"])
def test_the_loop_reads_each_pull_request_in_a_clone_that_never_made_a_change(
    tmp_path: Path, shell: str
) -> None:
    """ "Finish" runs the loop first, where `.ai/tmp/changes/` need not be there yet. It leaves the shell in
    the folder it was started in, and one address that does not read stops no other."""
    if not any(
        (Path(at) / shell).exists() for at in os.defpath.split(":") + ["/usr/bin"]
    ):
        pytest.skip(f"no {shell} here")
    text = (_SKILLS / "team-progress" / "SKILL.md").read_text(encoding="utf-8")
    (loop,) = [
        block
        for block in re.findall(r"```bash\n(.*?)```", text, re.DOTALL)
        if "gh pr view" in block
    ]
    team = tmp_path / "a team"
    team.mkdir()
    programs = tmp_path / "programs"
    programs.mkdir()
    gh = programs / "gh"
    gh.write_text(
        '#!/bin/sh\ncase "$3" in */7) echo "HTTP 404: not found" >&2; exit 1;; esac\n'
        'printf \'{"url":"%s","state":"MERGED"}\\n\' "$3"\n',
        encoding="utf-8",
    )
    gh.chmod(0o755)
    script = loop.replace("<team>", str(team)) + "\npwd\n"
    done = subprocess.run(
        [shell, "-c", script],
        cwd=tmp_path,
        env={"PATH": f"{programs}:{os.defpath}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.stderr == "", done.stderr
    first, states, folder = done.stdout.splitlines()
    assert first.rstrip().endswith("/pull/7: HTTP 404: not found"), done.stdout
    (read,) = json.loads(states)
    assert read["state"] == "MERGED" and read["url"].endswith("/pull/12"), states
    assert Path(folder).samefile(tmp_path)
