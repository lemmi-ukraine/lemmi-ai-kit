"""What `team-project preflight` notes and does not refuse: what a colleague cannot open, and a mail
address (the team-clones task).

A note that comes too often is read by nobody, so each harmless text stands here beside the one that is
noted. A mail address is joined from parts at run time.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_team_project import check, git, pushed_member, refused, set_up, write

from lemmi_ai_kit.leak_check import (
    HOLDS_A_PATH,
    NAMES_A_HOME_FILE,
    NAMES_A_LOCAL_FILE,
    NAMES_A_MAIL,
    notes,
    reasons,
    way_out,
)

MAIL = "ada.lovelace" + "@" + "harbour.co"


@pytest.mark.parametrize(
    ("text", "note"),
    [
        ("see [the plan](../.ai/tmp/plan.md)", NAMES_A_LOCAL_FILE),
        ("the log is in `.ai\\handoffs\\2026-12-01-a.md`", NAMES_A_LOCAL_FILE),
        ("cp ~/notes/a.md docs/", NAMES_A_HOME_FILE),
        (f"ask Ada ({MAIL})", NAMES_A_MAIL),
        (f"<mailto:{MAIL}>", NAMES_A_MAIL),
    ],
)
def test_what_a_colleague_cannot_use_is_noted_with_its_line_and_refused_for_nothing(
    text: str, note: str
) -> None:
    content = f"# A page\n\n{text}\n{text}\n".encode()
    assert notes(content) == {note: 3}
    assert reasons(content) == {}


@pytest.mark.parametrize(
    "text",
    [
        "scratch work goes into `.ai/tmp/`, a hand-off into .ai/handoffs/<day>-<slug>.md",
        "the rule stands in `.ai/team-rules.md`, the plan in .ai/templates/tasks.md",
        # A program's own settings lie there on every computer.
        "add it to `~/.gitconfig` or ~/.config/tool.toml",
        "about ~5/10 of them, HEAD~1/x, a~/b",
        "git clone git@github.com:team/api.git",
        "git clone ssh://git@example.org/team/api.git",
        "npm install tool@1.2.3 @scope/name@2.0.0, ask `@octocat`",
        "a@example.com, b@mail.example.org, c@host.test, noreply@harbour.co",
        "robot@users.noreply.github.com",
    ],
)
def test_what_every_colleague_has_is_not_noted(text: str) -> None:
    assert notes(f"{text}\n".encode()) == {}


def test_the_advice_on_a_home_path_leads_to_no_other_path_of_one_computer() -> None:
    assert "~" not in way_out(HOLDS_A_PATH)


def test_preflight_prints_the_notes_and_ends_as_it_would_without_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    member = pushed_member(tmp_path)
    page = (
        f"# A page\n\nSee .ai/tmp/plan.md.\nIt came from ~/notes/a.md.\nAsk {MAIL}.\n"
    )
    write(member / "docs" / "a.md", page)
    write(member / "tasks" / "FEATURE-a.md", "# A\n\nSee .ai/tmp/plan.md.\n")
    write(member / "src.md", page)  # no text that the team shares as a task or a doc
    text = tmp_path / "text.md"
    write(text, f"Ask {MAIL}.\n")
    expected = [
        f"note: docs/a.md:3: {NAMES_A_LOCAL_FILE}",
        f"note: docs/a.md:4: {NAMES_A_HOME_FILE}",
        f"note: docs/a.md:5: {NAMES_A_MAIL}",
        f"note: tasks/FEATURE-a.md:3: {NAMES_A_LOCAL_FILE}",
    ]
    for committed in (False, True):
        if committed:
            git(member, "add", "-A")
            git(member, "commit", "-q", "-m", "a page")
        run = check(capsys, member, "--text", text)
        said = [line for line in run.lines if line.startswith("note: ")]
        assert [line.partition("; ")[0] for line in said[:4]] == expected, run.out
        assert len(said) == 5 and f"text.md:1: {NAMES_A_MAIL}" in said[4], said
        assert MAIL not in run.out
        assert (run.code, refused(run), run.lines[-1]) == (0, [], "preflight: ready")
    # The newest version counts: what was taken out since is not noted.
    write(member / "docs" / "a.md", "# A page\n")
    write(member / "tasks" / "FEATURE-a.md", "# A\n")
    git(member, "commit", "-q", "-am", "without them")
    assert "note: " not in check(capsys, member).out
    # On disk is newer than staged: a path written since is noted, one taken out since is not.
    write(member / "docs" / "b.md", "# B\n")
    write(member / "docs" / "c.md", "See .ai/tmp/plan.md.\n")
    git(member, "add", "-A")
    write(member / "docs" / "b.md", "# B\n\nSee .ai/tmp/plan.md.\n")
    write(member / "docs" / "c.md", "See the plan.\n")
    said = [x for x in check(capsys, member).lines if x.startswith("note: ")]
    assert [x.partition("; ")[0] for x in said] == [
        f"note: docs/b.md:3: {NAMES_A_LOCAL_FILE}"
    ]
    # A page that is there no more has nothing that a colleague could open.
    git(member, "add", "-A")
    git(member, "commit", "-q", "-m", "a page")
    git(member, "rm", "-q", "docs/b.md")
    git(member, "commit", "-q", "-m", "without it")
    assert "note: " not in check(capsys, member).out


def test_the_kits_own_pages_give_no_note_on_a_first_push(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = check(capsys, set_up(tmp_path, capsys))
    assert run.code == 0 and "note: " not in run.out, run.out
