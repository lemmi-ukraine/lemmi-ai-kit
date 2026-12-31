"""The three endings of a written-down fault read the same on every page that states them.

Six pages in two packs tell a reviewer when a fault is over. A page that says it in other words lets a
fault end there that is still open on the others, so the sentence is compared whole, line breaks
aside. The comparison is also fired at a page with one changed word and at one without the sentence.
"""

import re
from pathlib import Path

import pytest

_PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
_REVIEW = _PLUGINS / "core" / "skills" / "post-task-review" / "references"
_ORCHESTRATION = _PLUGINS / "orchestration" / "skills"
_HOME = _REVIEW / "open-faults.md"
_PAGES = (
    _HOME,
    _REVIEW / "full-review.md",
    _REVIEW / "review-checklist.md",
    _REVIEW / "effort-weights.md",
    _ORCHESTRATION / "branch-diff-review" / "references" / "findings-report-format.md",
    _ORCHESTRATION / "pr-comment-resolver" / "SKILL.md",
)
_SENTENCE = re.compile(
    r"A written-down fault ends in one of three ways: "
    r"\*\*(fixed)\*\*([^;*]+); \*\*(no fault)\*\*([^;*]+); or \*\*(left)\*\*(.+? on that one fault)"
)


def _endings(text: str) -> tuple[str, ...]:
    """The three endings, each with its condition, of the one sentence that states them."""
    found = _SENTENCE.findall(" ".join(text.split()))
    assert len(found) == 1, f"{len(found)} sentences state the endings"
    return found[0]


@pytest.mark.parametrize("page", _PAGES[1:], ids=lambda page: page.name)
def test_each_page_states_the_same_three_endings(page: Path) -> None:
    home = _endings(_HOME.read_text(encoding="utf-8"))
    assert _endings(page.read_text(encoding="utf-8")) == home


def test_the_comparison_sees_a_changed_word_and_a_missing_sentence() -> None:
    text = _HOME.read_text(encoding="utf-8")
    assert _endings(text.replace("will be\nmerged", "will be merged")) == _endings(text)
    changed = text.replace("own word on that one fault", "silence on that one fault")
    assert changed != text and _endings(changed) != _endings(text)
    with pytest.raises(AssertionError, match="0 sentences"):
        _endings(text.replace("**left**", "left"))
