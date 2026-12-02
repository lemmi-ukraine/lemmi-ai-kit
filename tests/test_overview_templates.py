"""The tasks template's Deviations Log section points to the overview, in both copies.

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

from lemmi_ai_kit.manifest import assets_root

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
