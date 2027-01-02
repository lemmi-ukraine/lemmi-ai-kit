"""The tasks template's Deviations Log section points to the overview, in both copies, and the form of
a Medium spec holds the sections that its skill lists.

A spec logs its changes after approval in its `overview.md`, so the section the tasks template
keeps under the old heading holds one link to the overview and no table. A table row there means
the old log came back.

Only the structure is read: the lines under the heading up to the next `## ` heading, whether one
of them starts a table row, and where the markdown links go. What the pointer says is not pinned.

Both copies are read: the one every project is seeded with and the kit's own.
`tests/test_execution_lanes_wording.py` holds the two byte-equal.
"""

import re
from pathlib import Path

import pytest

from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root, shipped_skill_dirs

_REPO = Path(__file__).resolve().parents[1]
_COPIES: dict[str, Path] = {
    "seeded": assets_root() / "ai" / "templates" / "tasks.md",
    "kit": _REPO / ".ai" / "templates" / "tasks.md",
}
_HEADING = "## Deviations Log"
_OVERVIEW = "overview.md"
# An inline markdown link, `[text](target)` or `[text](target "title")`. The text may run over a
# line end; the target ends at the first whitespace or closing parenthesis.
_LINK = re.compile(r"\[[^\]]*\]\((?P<target>[^)\s]*)[^)]*\)")


def _read(path: Path) -> str:
    """The file as text with LF line ends, so a checkout that stores CRLF reads the same."""
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def _under(text: str, heading: str) -> list[str]:
    """The lines under the one line that is `heading`, up to the next line that starts with `## `
    or the end of the text. A text with no such line, or with two, fails loudly."""
    lines = text.split("\n")
    at = [number for number, line in enumerate(lines) if line.rstrip() == heading]
    if len(at) != 1:
        raise AssertionError(f"{len(at)} lines are {heading!r}, not 1")
    body: list[str] = []
    for line in lines[at[0] + 1 :]:
        if line.startswith("## "):
            break
        body.append(line)
    return body


def _pointer_problems(text: str) -> list[str]:
    """Why the section is not a pointer to the overview: it holds a table row, it holds no
    markdown link or several, or its one link goes elsewhere. Empty when it is a pointer."""
    body = _under(text, _HEADING)
    rows = [line for line in body if line.lstrip().startswith("|")]
    targets = [found.group("target") for found in _LINK.finditer("\n".join(body))]
    problems: list[str] = []
    if rows:
        problems.append(f"{len(rows)} table rows")
    if len(targets) != 1:
        problems.append(f"{len(targets)} links, not 1")
    elif not targets[0].startswith(_OVERVIEW):
        problems.append(f"the link goes to {targets[0]}")
    return problems


# --- the change ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", list(_COPIES))
def test_the_deviations_log_section_of_each_copy_points_to_the_overview(
    name: str,
) -> None:
    problems = _pointer_problems(_read(_COPIES[name]))
    assert not problems, f"{name} copy of the tasks template, {_HEADING!r}: {problems}"


# --- the instruments ----------------------------------------------------------------------


def test_the_two_copies_read_are_two_files() -> None:
    assert len({path.resolve() for path in _COPIES.values()}) == 2, (
        "one file is read twice"
    )


def test_the_check_sees_a_planted_table_and_a_planted_stray_link() -> None:
    pointer = f"{_HEADING}\n\nSee [the overview]({_OVERVIEW}#log).\n"
    # The last row is indented, and is a row all the same.
    table = "| Task | Change |\n| --- | --- |\n  | 1 | a |\n"
    assert _pointer_problems(pointer) == []
    wrapped = f"{_HEADING}\n\nSee [the\noverview]({_OVERVIEW}).\n"
    assert _pointer_problems(wrapped) == []
    # The old shape: a table and no link.
    old = f"{_HEADING}\n\n{table}"
    assert _pointer_problems(old) == ["3 table rows", "0 links, not 1"]
    # A table beside the pointer is still the old log, up to the line before the next heading.
    assert _pointer_problems(f"{pointer}\n{table}## Notes\n") == ["3 table rows"]
    second = f"{pointer}\nAnd [the tasks](tasks.md).\n"
    assert _pointer_problems(second) == ["2 links, not 1"]
    elsewhere = f"{_HEADING}\n\nSee [the design](design.md).\n"
    assert _pointer_problems(elsewhere) == ["the link goes to design.md"]
    # The region: a table or a link above the heading, or under the next one, is not read.
    above = f"See [the design](design.md).\n\n{table}\n"
    below = f"\n## Notes\n\n{table}\nSee [more](more.md).\n"
    assert _pointer_problems(above + pointer + below) == []
    # A text without the heading, or with two, is no clean result.
    with pytest.raises(AssertionError):
        _pointer_problems(table)
    with pytest.raises(AssertionError):
        _pointer_problems(pointer + pointer)


# --- the one page of a Medium task ----------------------------------------------------------
#
# `spec-driven-dev` lists the sections of a Medium spec under "Medium Tasks", in bold, and names
# the form that holds them. The two say the same, in the same order: a section that only one of
# them has is either never filled in or never asked for.

_FORMS: dict[str, Path] = {
    "seeded": assets_root() / "ai" / "templates" / "spec.md",
    "kit": _REPO / ".ai" / "templates" / "spec.md",
}
_MEDIUM = "### Medium Tasks"
_STEP = re.compile(r"^\d+\. ")
_BOLD = re.compile(r"\*\*(?P<name>[^*]+)\*\*")


def _form_sections(text: str) -> list[str]:
    return [line[3:].rstrip() for line in text.split("\n") if line.startswith("## ")]


def _listed_sections(skill: str) -> list[str]:
    """The names in bold in the bullets of the one step under "Medium Tasks" that names the form."""
    _, found, rest = skill.partition(f"\n{_MEDIUM}")
    if not found:
        raise AssertionError(f"no heading {_MEDIUM!r}")
    steps: list[list[str]] = []
    for line in rest.split("\n### ")[0].split("\n"):
        if _STEP.match(line):
            steps.append([line])
        elif steps:
            steps[-1].append(line)
    named = [step for step in steps if "`.ai/templates/spec.md`" in step[0]]
    if len(named) != 1:
        raise AssertionError(f"{len(named)} steps name the form, not 1")
    bullets = [line for line in named[0][1:] if line.lstrip().startswith("- ")]
    return [found.group("name") for line in bullets for found in _BOLD.finditer(line)]


def test_the_form_of_a_medium_spec_has_the_sections_the_skill_lists() -> None:
    skill = _read(shipped_skill_dirs()["spec-driven-dev"] / "SKILL.md")
    assert _form_sections(_read(_FORMS["seeded"])) == _listed_sections(skill)


def test_the_kits_own_medium_form_is_the_byte_twin_of_the_seeded_one() -> None:
    assert _FORMS["kit"].read_bytes() == _FORMS["seeded"].read_bytes()


def test_a_project_without_the_medium_form_gets_it_and_a_changed_one_stays(
    tmp_path: Path,
) -> None:
    form = tmp_path / ".ai" / "templates" / "spec.md"
    assert main(["scaffold", str(tmp_path)]) == 0
    assert form.read_bytes() == _FORMS["seeded"].read_bytes()
    form.write_bytes(b"# Our own page\n")
    assert main(["scaffold", str(tmp_path)]) == 0
    assert form.read_bytes() == b"# Our own page\n"


# What each form asks for, by the words it asks with. An instruction in a comment is deleted once the
# section is filled, so the words count only where they stay on the page.
_SCREEN = "\n### Elements of the Screen\n"
_ASKED: dict[str, tuple[str, ...]] = {
    "spec.md": ("The smallest version that would do", "**The way back:**", _SCREEN),
    "design.md": ("The smallest version that would do", "**The way back:**", _SCREEN),
    "overview.md": ("\nSize: ",),
}
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def _not_asked(form: str, text: str) -> list[str]:
    kept = _COMMENT.sub("", text)
    return [words for words in _ASKED[form] if words not in kept]


@pytest.mark.parametrize("form", list(_ASKED))
@pytest.mark.parametrize("copy", list(_FORMS))
def test_each_copy_of_a_form_still_asks_its_questions(form: str, copy: str) -> None:
    assert _not_asked(form, _read(_FORMS[copy].with_name(form))) == []


def test_the_look_for_a_question_does_not_count_a_comment() -> None:
    way_back = "**The way back:** {who}\n"
    row = "| {The smallest version that would do} | {Benefits} |\n"
    assert _not_asked("design.md", row + way_back + _SCREEN) == []
    hidden = f"<!-- Two rows:\n{row}-->\n{way_back}{_SCREEN}"
    assert _not_asked("design.md", hidden) == ["The smallest version that would do"]
    assert _not_asked("overview.md", "The Size: line\n") == ["\nSize: "]


def test_the_comparison_sees_a_section_that_only_one_side_has() -> None:
    skill = (
        f"# Skill\n\n{_MEDIUM} - short\n\n1. **Not a section**\n"
        "2. Start from `.ai/templates/spec.md`:\n   - **Problem** and **Risk**\n"
        "3. Next: **Neither**\n\n### Large Tasks\n\n2. - **Large**\n"
    )
    assert _listed_sections(skill) == ["Problem", "Risk"]
    assert _form_sections("# A\n\n## Problem\n\n### In\n\n## Risk\n") == [
        "Problem",
        "Risk",
    ]
    assert _form_sections("## Problem\n") != _listed_sections(skill)
    with pytest.raises(AssertionError):
        _listed_sections("# Skill\n")
    with pytest.raises(AssertionError):
        _listed_sections(skill.replace("spec.md", "other.md"))


# The page on the list of a change's screens holds the form of the list, and both spec forms hold it
# too, because a small fix has no spec. One of them changed alone would ask for other rows.
_LIST_PAGE = "references/screen-list.md"


def _screen_block(text: str) -> str:
    """The first list from its goal to its last line, with every placeholder in one kind of bracket."""
    _, goal, rest = text.partition("\n- **Goal:** ")
    body, last, tail = rest.partition("\n- **On no screen:** ")
    if not (goal and last):
        raise AssertionError("no list of screens from its goal to its last line")
    block = goal + body + last + tail.split("\n", 1)[0]
    return block.replace("{", "<").replace("}", ">")


@pytest.mark.parametrize("form", ["requirements.md", "spec.md"])
@pytest.mark.parametrize("copy", list(_FORMS))
def test_each_spec_form_asks_for_the_screens_as_the_page_does(
    form: str, copy: str
) -> None:
    page = _read(shipped_skill_dirs()["post-task-review"] / _LIST_PAGE)
    text = _read(_FORMS[copy].with_name(form))
    assert "\n## Screens\n" in text
    assert _screen_block(text.partition("\n## Screens\n")[2]) == _screen_block(page)
    # The comment above the list too: it holds the one line for a change that nobody sees.
    assert _under(text, "## Screens") == _under(_read(_FORMS["seeded"]), "## Screens")


def test_the_comparison_of_the_lists_sees_a_changed_column() -> None:
    page = "\n- **Goal:** <who>\n\n| # | The person |\n\n- **On no screen:** <what>\nmore\n"
    assert _screen_block(page) == _screen_block(
        page.replace("<", "{").replace(">", "}")
    )
    assert _screen_block(page) != _screen_block(page.replace("The person", "Who"))
    with pytest.raises(AssertionError):
        _screen_block("\n- **Goal:** <who>\n")


# Both spec forms show how a scenario of a refusal is written, and a writer copies what they show. A
# refusal that ends at its answer is also met by a program that refuses and leaves half of the change.
_REFUSAL = "@AC-02"


def _steps_of(text: str, tag: str) -> list[str]:
    """The first word of each step of the one scenario that `tag` stands above, in the form's fence. The tag may
    have others beside it, and a comment is no step."""
    _, fence, rest = text.partition("\n```gherkin\n")
    scenarios = [one.split("\n") for one in rest.partition("\n```")[0].split("\n  @")]
    found = [one for one in scenarios if tag in f"@{one[0]}".split()]
    if not fence or len(found) != 1:
        raise AssertionError(f"{len(found)} scenarios are tagged {tag}, not 1")
    words = [line.split()[0] for line in found[0][2:] if line.strip()]
    return [word for word in words if not word.startswith("#")]


def _goes_on_after_its_answer(steps: list[str]) -> bool:
    """Whether at least one step stands behind `Then`. How many, and whether `And` or `But`, is the writer's."""
    after = steps[steps.index("Then") + 1 :] if "Then" in steps else []
    return bool(after) and set(after) <= {"And", "But"}


@pytest.mark.parametrize("form", ["requirements.md", "spec.md"])
@pytest.mark.parametrize("copy", list(_FORMS))
def test_the_refusal_in_each_spec_form_goes_on_after_its_answer(
    form: str, copy: str
) -> None:
    steps = _steps_of(_read(_FORMS[copy].with_name(form)), _REFUSAL)
    assert _goes_on_after_its_answer(steps), steps


def test_the_look_at_a_refusal_sees_one_that_ends_at_its_answer() -> None:
    form = (
        "\n```gherkin\nFeature: a\n\n  @AC-01\n  Scenario: b\n    Given c\n    And d\n\n"
        "  @AC-02\n  Scenario: e\n    Given f\n    When g\n    Then h\n```\n"
    )
    assert _steps_of(form, _REFUSAL) == ["Given", "When", "Then"]
    assert not _goes_on_after_its_answer(_steps_of(form, _REFUSAL))
    above = form.replace("    Then h\n", "    And i\n    Then h\n")
    assert not _goes_on_after_its_answer(_steps_of(above, _REFUSAL))
    # A later writer may say more of a refusal, in `But`, with a comment or a second tag.
    more = form.replace("@AC-02", "@AC-02 @refusal").replace(
        "    Then h\n", "    Then h\n    # why\n    But i\n    And j\n"
    )
    assert _goes_on_after_its_answer(_steps_of(more, _REFUSAL))
    with pytest.raises(AssertionError):
        _steps_of(form.replace("@AC-02", "@AC-03"), _REFUSAL)
