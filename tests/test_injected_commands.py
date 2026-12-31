"""No skill page or command file that ships runs a shell command while it is loaded.

Claude Code replaces two forms in a skill's text before the model sees it: an exclamation mark
with a command in backticks right behind it, and a fenced block whose opening line ends in an
exclamation mark. It runs what stands in them, and where the shell is refused, or the command
fails, it drops the whole skill ("aborts the entire skill invocation",
https://code.claude.com/docs/en/skills). The guide for skill authors showed both forms as
examples and so could not be loaded in a session that may not use a shell. A code fence around an
example is no protection.

The two patterns are the client's own, read from the program of Claude Code 2.1.358 on
2026-12-31. A page below a SKILL.md is read, not rendered, so an example of either form belongs
there. The first skill that means to run a command needs an exception here, by its path.
"""

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.whole_surface

_ROOT = Path(__file__).resolve().parent.parent
_INLINE = re.compile(r"(?:(?<=\s)|^)!`([^`]+)`")
_BLOCK = re.compile(r"```!\s*\n?([\s\S]*?)\n?```")


def _live(text: str) -> list[int]:
    """The line of each command that the client would run on loading `text`."""
    return sorted(
        text.count("\n", 0, match.start()) + 1
        for form in (_INLINE, _BLOCK)
        for match in form.finditer(text)
    )


def _loaded_files() -> list[Path]:
    packs = _ROOT / "plugins"
    return sorted({*packs.rglob("SKILL.md"), *packs.glob("*/commands/**/*.md")})


def test_no_shipped_skill_or_command_file_runs_a_command_on_loading() -> None:
    files = _loaded_files()
    assert len(files) >= 50, f"only {len(files)} files read: the walk is broken"
    found = [
        f"{path.relative_to(_ROOT).as_posix()}:{line}"
        for path in files
        for line in _live(path.read_text(encoding="utf-8"))
    ]
    assert not found, (
        f"Claude Code runs a command there each time the page is loaded: {found}. Move an "
        "example into a page below the skill, or name the form in words."
    )


@pytest.mark.parametrize(
    ("text", "lines"),
    [
        ("!`git status`", [1]),
        ("# T\n\n- Branch: !`git status`\n", [3]),
        ("```yaml\n- Branch: !`git status`\n```\n", [2]),
        ("# T\n```!\ngit status\n```\n", [2]),
        ("opened with ```` ```! ```` instead\n", [1]),
        ("The `!`command`` form\n", []),
        ("KEY=!`git status`\n", []),
        ("Stop! `git status` prints it.\n", []),
    ],
)
def test_the_patterns_tell_a_live_form_from_a_named_one(
    text: str, lines: list[int]
) -> None:
    assert _live(text) == lines
