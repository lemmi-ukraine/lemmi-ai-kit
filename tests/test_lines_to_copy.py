"""The lines that a project set up earlier copies by hand are where the migration page says.

A project keeps its `AGENTS.md`, so a new sentence of the seeded rules file reaches it only when somebody copies the whole
line. `docs/migrating-to-1.6.0.md` names each such line by its section and by how it begins. A beginning that is gone, that
stands twice or that stands in another section sends the reader to nothing, or to the wrong line.
"""

import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_PAGE = _ROOT / "docs" / "migrating-to-1.6.0.md"
_SEEDED = _ROOT / "plugins/core/src/lemmi_ai_kit/assets/templates/AGENTS.md"
_HEADING = "### New sentences for your rules"
_ROW = re.compile(r"\| (?P<section>[^|`]+) \| `(?P<begins>[^`|]+)` \| [^|]+ \|")


def _rows(page: str) -> list[str]:
    """The rows of the page's table, without its head."""
    _, found, below = page.partition(f"\n{_HEADING}\n")
    assert found, f"the page has no heading {_HEADING!r}"
    section = re.split(r"\n#+ ", below)[0]
    return [line for line in section.splitlines() if line.startswith("|")][2:]


def _problems(page: str, seeded: str) -> list[str]:
    """What keeps a reader from finding a line that the page names."""
    homes: list[tuple[str, str]] = []
    section = ""
    for line in seeded.splitlines():
        if line.startswith("#"):
            section = line.lstrip("#").strip()
        homes.append((section, line))
    problems: list[str] = []
    rows = _rows(page)
    for row in rows:
        read = _ROW.fullmatch(row)
        if read is None:
            problems.append(f"this row names no section and beginning: {row}")
            continue
        found = [home for home, line in homes if line.startswith(read["begins"])]
        if found != [read["section"]]:
            problems.append(
                f"{read['begins']!r} stands in {found}, not once in {read['section']!r}"
            )
    return problems if rows else ["the page names no line"]


def test_each_line_to_copy_stands_once_in_the_section_that_the_page_names() -> None:
    assert not _problems(
        _PAGE.read_text(encoding="utf-8"), _SEEDED.read_text(encoding="utf-8")
    )


def test_each_file_that_the_page_links_is_there() -> None:
    """`test_doc_references.py` does not read this page. A command in a fence is no link."""
    page = re.sub(
        r"^```.*?^```", "", _PAGE.read_text(encoding="utf-8"), flags=re.M | re.S
    )
    links = re.findall(r"\]\((?!https?:)([^)#\s]+)", page)
    assert len(links) > 1, links
    assert [link for link in links if not (_PAGE.parent / link).is_file()] == []


@pytest.mark.parametrize(
    ("row", "seeded", "says"),
    [
        ("| One | `- Retry a` | x |", "### One\n- Retry a refusal.\n", ""),
        ("| One | `- Retry a` | x |", "### One\n- Retry nothing.\n", "in []"),
        (
            "| One | `- Retry a` | x |",
            "### One\n- Retry a\n- Retry a\n",
            "'One', 'One'",
        ),
        ("| One | `- Retry a` | x |", "### Two\n- Retry a\n### One\n", "in ['Two']"),
        (
            "| One | - Retry a | x |",
            "### One\n- Retry a refusal.\n",
            "this row names no",
        ),
        ("", "### One\n- Retry a refusal.\n", "the page names no line"),
    ],
    ids=["there", "gone", "twice", "elsewhere", "unread", "empty"],
)
def test_a_line_that_a_reader_would_miss_is_named(
    row: str, seeded: str, says: str
) -> None:
    page = (
        f"\n{_HEADING}\n\n| S | B | N |\n|---|---|---|\n{row}\n\n## Next\n| a | b |\n"
    )
    problems = _problems(page, seeded)
    assert len(problems) == bool(says), problems
    assert all(says in problem for problem in problems)
