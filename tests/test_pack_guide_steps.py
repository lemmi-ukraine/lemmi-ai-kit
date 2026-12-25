"""The pack guide's registration table and the steps `new-pack` prints name the same files.

`docs/authoring-a-pack.md` section 2 lists every edit a new pack needs, and `new-pack` prints the
same list from `_registration_steps`. They are two copies of one fact and have drifted before: the
command printed six steps, the guide said seven, and the suite needed nine.

The comparison reads the files each step names, in order, and none of its wording. The guide holds
one row more than the command prints, and that row is written out here, so a step dropped from the
end of either list is a difference too.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from lemmi_ai_kit import cli

_REPO_ROOT = Path(__file__).resolve().parents[1]
_GUIDE = _REPO_ROOT / "docs" / "authoring-a-pack.md"
_PACK = "zz-probe"

# The guide's last row, which `new-pack` does not print: it applies only to a pack that ships
# Python scripts. A second such row is added here, on purpose, or printed by the command.
_NOT_PRINTED = [["pyproject.toml"]]

_ROW_RE = re.compile(r"\| (\d+) \| ([^|]+) \| .+ \|")


def _guide_rows(guide: str) -> list[list[str]]:
    """The files each row of the registration table names, the rows numbered 1, 2, 3 and on."""
    _, header, rest = guide.partition("| # | File | What to add |\n|---|---|---|\n")
    assert header, "the guide has no registration table"
    rows: list[list[str]] = []
    for line in rest.partition("\n\n")[0].splitlines():
        row = _ROW_RE.fullmatch(line)
        assert row, f"not a row of the registration table: {line}"
        assert int(row[1]) == len(rows) + 1, f"row out of number: {line}"
        rows.append(re.findall(r"`([^`]+)`", row[2].replace("<pack>", _PACK)))
    return rows


def _printed_steps() -> list[list[str]]:
    """The files each step `new-pack` prints names. The call builds a list and writes nothing."""
    steps = cli._registration_steps(  # pyright: ignore[reportPrivateUsage]
        _REPO_ROOT, _PACK, f"lemmi-ai-kit-{_PACK}"
    )
    return [where.split(" and ") for where, _ in steps]


def test_the_guide_and_the_command_list_the_same_steps() -> None:
    guide = _guide_rows(_GUIDE.read_text(encoding="utf-8"))

    assert guide == _printed_steps() + _NOT_PRINTED


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param("| 6 | `README.md` |", "| 6 | `docs/faq.md` |", id="other-file"),
        pytest.param(" and `tests/test_plugin.py` |", " |", id="one-file-of-two-gone"),
        pytest.param(
            "| 10 | `pyproject.toml` |",
            "| 10 | `CHANGELOG.md` | a line |\n| 11 | `pyproject.toml` |",
            id="extra-row",
        ),
    ],
)
def test_a_guide_changed_alone_is_seen(old: str, new: str) -> None:
    guide = _GUIDE.read_text(encoding="utf-8")
    assert guide.count(old) == 1, "the plant has no place in the guide"

    assert _guide_rows(guide.replace(old, new)) != _printed_steps() + _NOT_PRINTED


def test_a_guide_row_that_is_gone_is_seen() -> None:
    guide = _GUIDE.read_text(encoding="utf-8")
    without_row_7 = re.sub(r"(?m)^\| 7 \| .*\n", "", guide)
    assert without_row_7 != guide

    with pytest.raises(AssertionError, match="row out of number"):
        _guide_rows(without_row_7)
