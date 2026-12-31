"""The checks of the pointer lines wording tests that run code or compare two copies of one fact.

Only the tests that assert something provable remain: they run a command, parse data, resolve a path or compare two shipped copies. The tests that pinned that a sentence says something, and the tests of those pins, are gone; the rule each one pinned stays in the skill or reference it read.

What each remaining test asserts:

* `test_the_log_analysis_pointer_lists_one_kind_per_example`: the log analysis pointer lists one kind per example
* `test_the_post_task_review_pointer_counts_both_groups_of_cases`: the post task review pointer counts both groups of cases
* `test_every_count_of_the_dimensions_is_the_number_the_reference_holds`: every count of the dimensions is the number the reference holds
* `test_the_short_page_lints_the_lesson_it_asks_for`: the lesson check of the short closing page, run as its words say, lints the project's lesson file: a planted entry without its category fails, the full entry passes
* `test_the_report_opens_with_what_the_person_has_to_do`: the report's order: what the person has to do and the closing lines stand before the rest
* `test_the_short_page_stays_under_its_size`: the first page, which every small task reads whole, stays under its limit
"""

import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_CORE = "plugins/core/skills"

_ANALYZE_LOGS = "plugins/operations/skills/analyze-logs/SKILL.md"
_ANALYSIS_EXAMPLES = (
    "plugins/operations/skills/analyze-logs/references/analysis-examples.md"
)
_POST_TASK_REVIEW = f"{_CORE}/post-task-review/references/full-review.md"
_CLAIM_BOUNDARIES = f"{_CORE}/post-task-review/references/claim-boundaries.md"
_PLAN_CRITIC = f"{_CORE}/plan-critic/SKILL.md"
_REVIEW_DIMENSIONS = f"{_CORE}/plan-critic/references/review-dimensions.md"
_SHORT_PAGE = f"{_CORE}/post-task-review/SKILL.md"


_NUMBER_WORDS = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
)
_COUNT_BEFORE_DIMENSIONS = re.compile(
    rf"\b({'|'.join(_NUMBER_WORDS[1:])})\s+dimensions\b", re.IGNORECASE
)


def _raw(relative: str) -> str:
    return (_ROOT / relative).read_text(encoding="utf-8")


def _words(relative: str) -> str:
    return " ".join(_raw(relative).split()).lower()


def _count(text: str, pattern: str, what: str) -> int:
    """How many lines of `text` match `pattern`. None is an error: a renamed heading must fail."""
    found = len(re.findall(pattern, text, re.MULTILINE))
    assert found > 0, f"no {what} found by {pattern!r}"
    return found


def _word(count: int) -> str:
    assert 0 < count < len(_NUMBER_WORDS), f"no number word for {count}"
    return _NUMBER_WORDS[count]


def _section_lines(text: str, heading_containing: str) -> list[str]:
    """The lines under the first `##` heading that contains a phrase, up to the next `##` heading."""
    inside = False
    lines: list[str] = []
    for line in text.split("\n"):
        if line.startswith("## "):
            if inside:
                break
            inside = heading_containing in line.lower()
        elif inside:
            lines.append(line)
    assert inside, f"no '##' heading that contains {heading_containing!r}"
    return lines


def _section_bullets(text: str, heading_containing: str) -> list[str]:
    """The top-level bullets under the first `##` heading that contains a phrase, up to the next."""
    return [
        line
        for line in _section_lines(text, heading_containing)
        if line.startswith("- ")
    ]


def _pointer_bullets(text: str, link: str) -> list[str]:
    """The bullet lines that follow the one line that links `link`."""
    lines = text.split("\n")
    pointers = [i for i, line in enumerate(lines) if link in line]
    assert len(pointers) == 1, (
        f"{len(pointers)} lines link {link!r}, expected one pointer line"
    )
    bullets: list[str] = []
    for line in lines[pointers[0] + 1 :]:
        if not line.startswith("- "):
            break
        bullets.append(line)
    return bullets


def test_the_log_analysis_pointer_lists_one_kind_per_example() -> None:
    examples = _count(
        _raw(_ANALYSIS_EXAMPLES), r"^### Example \d+:", "example headings"
    )
    kinds = _pointer_bullets(_raw(_ANALYZE_LOGS), "references/analysis-examples.md")
    assert len(kinds) == examples, (
        f"the reference holds {examples} examples and the pointer lists {len(kinds)} kinds: "
        f"{kinds}"
    )


def test_the_post_task_review_pointer_counts_both_groups_of_cases() -> None:
    reference = _raw(_CLAIM_BOUNDARIES)
    measured = _count(reference, r"^## \d+\. ", "numbered case headings")
    shorter = len(_section_bullets(reference, "shorter cases"))
    assert shorter > 0, "the closing section of shorter cases holds no bullet"
    pointer = _words(_POST_TASK_REVIEW)
    for count, kind in ((measured, "measured"), (shorter, "shorter")):
        phrase = f"{_word(count)} {kind} cases"
        assert phrase in pointer, (
            f"the reference holds {count} {kind} cases: no {phrase!r}"
        )


def test_every_count_of_the_dimensions_is_the_number_the_reference_holds() -> None:
    held = _count(_raw(_REVIEW_DIMENSIONS), r"^## Dimension \d+ ", "dimension headings")
    stated = [m.lower() for m in _COUNT_BEFORE_DIMENSIONS.findall(_raw(_PLAN_CRITIC))]
    heading = re.search(
        r"^### Step 2 \S+ Run the (\w+) Dimensions$", _raw(_PLAN_CRITIC), re.MULTILINE
    )
    assert heading is not None, "plan-critic lost its Step 2 heading"
    assert stated, "plan-critic states no count of dimensions"
    wrong = [word for word in stated if word != _word(held)]
    assert not wrong, (
        f"the reference holds {held} dimensions; plan-critic says {stated}"
    )
    assert heading.group(1).lower() == _word(held), (
        f"the Step 2 heading says {heading.group(1)}, the reference holds {held}"
    )


_LESSON_COMMAND = re.compile(r"`(uv run [^`]*\blearnings-file\b[^`]*)`")
_LINT_SENTENCE = re.compile(
    r"Run `lint learnings` the same way(?P<options>(?:,? (?:with|and) `--[\w-]+`)*)\."
)
_OPTION = re.compile(r"`(--[\w-]+)`")
_ENTRY_ITEMS = (
    "- **Context**: lesson-lint-check",
    "- **Finding**: the page's lesson lands in the project",
    "- **Impact**: lint the project's own file",
    "- **Category**: pitfall",
    "- **Entity**: none",
)


def _page_commands(root: Path) -> tuple[Path, list[str], list[str]]:
    """The working folder and the arguments of the lesson check's two commands, as the page words them."""
    page = _raw(_SHORT_PAGE)
    commands = _LESSON_COMMAND.findall(page)
    assert len(commands) == 1, f"{len(commands)} learnings-file commands on the page"
    words = shlex.split(
        commands[0]
        .replace("${CLAUDE_PLUGIN_ROOT}", str(_ROOT / "plugins/core"))
        .replace("<absolute project root>", str(root))
        .replace("<slug>", "lesson-lint-check")
    )
    folder = Path(words[words.index("--directory") + 1])
    lesson = words[words.index("lemmi_ai_kit") + 1 :]
    sentence = _LINT_SENTENCE.search(page)
    assert sentence is not None, "the page no longer says how to run `lint learnings`"
    lint = ["lint", "learnings"]
    for option in _OPTION.findall(sentence.group("options")):
        lint += [option, lesson[lesson.index(option) + 1]]
    return folder, lesson, lint


def _cli(folder: Path, arguments: list[str]) -> subprocess.CompletedProcess[str]:
    """One kit command run from `folder`, as `uv run --directory` runs it."""
    return subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", *arguments],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


@pytest.mark.parametrize(
    ("left_out", "expected"), [("- **Category**: pitfall", 1), (None, 0)]
)
def test_the_short_page_lints_the_lesson_it_asks_for(
    tmp_path: Path, left_out: str | None, expected: int
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    folder, lesson, lint = _page_commands(root)
    made = _cli(folder, lesson)
    assert made.returncode == 0, made.stdout + made.stderr
    target = root / made.stdout.strip()
    items = [item for item in _ENTRY_ITEMS if item != left_out]
    with target.open("a", encoding="utf-8") as handle:
        handle.write(
            "## Common Pitfalls\n\n### [2026-12-28] the lesson is linted where it lands\n\n"
            + "\n".join(items)
            + "\n"
        )
    linted = _cli(folder, lint)
    output = linted.stdout + linted.stderr
    assert linted.returncode == expected, output
    if left_out is not None:
        assert target.name in output and "Category" in output, output


_REPORT_ORDER = {
    _SHORT_PAGE: (
        re.compile(r"The whole report, in this order:(?P<report>[^.]*)\."),
        ("what the person has to do", "closing lines", "plan lines", "six answers"),
    ),
    _POST_TASK_REVIEW: (
        re.compile(r"```(?P<report> ## Post-Task Review .*?)```"),
        (
            "what the person has to do",
            "scripts/close_state.py",
            "| Mandated step |",
            "| What the person asked for",
            "### 2. ",
        ),
    ),
}


@pytest.mark.parametrize("page", _REPORT_ORDER)
def test_the_report_opens_with_what_the_person_has_to_do(page: str) -> None:
    pattern, parts = _REPORT_ORDER[page]
    found = pattern.search(_raw(page).replace("\n", " "))
    assert found is not None, f"{page} no longer states the order of the report"
    places = [found["report"].find(part) for part in parts]
    assert -1 not in places, f"{page} leaves out a part of {parts}: {places}"
    assert places == sorted(places), f"{page} has another order than {parts}: {places}"


def test_the_short_page_stays_under_its_size() -> None:
    size = len(_raw(_SHORT_PAGE).encode("utf-8"))
    assert 0 < size < 8700, f"the first page has {size} bytes, the limit is 8,700"
