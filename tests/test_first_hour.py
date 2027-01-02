"""What the pages of the first hour print, held against the code it is copied from.

Two things on those pages are copies. The README has one line to run before the install: it shows a `uv` that is too
old because it starts Python as the hooks do, and it stops showing that on the day the hooks start in another way. And the
FAQ has a table that leads from the words on a screen to what to do: whoever searches it for a message finds nothing
once the code says something else.

So the line is held to `script_form.FORM`, and each message of the table to a text in the file that prints it, `…`
standing for what the code fills in. What other programs say cannot be held here. Those messages stand in a list with the
program's name, so that a new row of the table says who speaks, or fails.
"""

import ast
import functools
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from script_form import FORM

_REPO_ROOT = Path(__file__).resolve().parents[1]
_FAQ = _REPO_ROOT / "docs" / "faq.md"
_HEADING = "## I see a message, or nothing happens. What do I do?"
_HOLE = "…"

_LAUNCHERS = (
    "plugins/core/hooks/hooks.json",
    "plugins/core/hooks/claude-code-hooks.json",
    "plugins/orchestration/hooks/claude-code-hooks.json",
)
_OURS: dict[str, tuple[str, ...]] = {
    "lemmi-ai-kit-…: this hook does nothing, because its script is missing.": _LAUNCHERS,
    "lemmi-ai-kit-…: this hook did nothing, because its script failed (…)": (
        "plugins/core/hooks/gate_learnings_drain.py",
        "plugins/core/hooks/gate_shell_prefix.py",
        "plugins/core/hooks/nudge_learnings_drain.py",
        "plugins/core/hooks/remind_memory_lessons.py",
        "plugins/core/hooks/remind_readme_reads.py",
        "plugins/core/hooks/reorient_after_compact.py",
        "plugins/orchestration/hooks/gate_agent_launch.py",
    ),
    "… hook: … is not usable (…)": (
        "plugins/core/hooks/gate_shell_prefix.py",
        "plugins/core/hooks/nudge_learnings_drain.py",
        "plugins/core/hooks/remind_memory_lessons.py",
        "plugins/core/hooks/remind_readme_reads.py",
        "plugins/core/hooks/reorient_after_compact.py",
    ),
    "BLOCKED: this call …, and no approved consolidation plan exists for today.": (
        "plugins/core/hooks/gate_learnings_drain.py",
    ),
    "BLOCKED: this shell call may rewrite or delete …": (
        "plugins/core/hooks/gate_learnings_drain.py",
    ),
    "Do not move the shell's working directory …": (
        "plugins/core/hooks/gate_shell_prefix.py",
    ),
    "Do not read a stored sign-in.": ("plugins/core/hooks/gate_shell_prefix.py",),
    "Do not skip a git hook.": ("plugins/core/hooks/gate_shell_prefix.py",),
    "Cannot start bundled FFF: …": ("plugins/core/src/lemmi_ai_kit/fff.py",),
    "NOT CHECKED: …": ("plugins/core/src/lemmi_ai_kit/cli.py",),
    "NOTHING TO CHECK: …": ("plugins/core/src/lemmi_ai_kit/cli.py",),
}
# Seen on 2027-01-01 and 02 with Claude Code 2.1.358 and uv 0.5.25 and 0.10.12, but for three that only a session
# shows. Those are from https://code.claude.com/docs/en/plugins/troubleshooting and /hooks.
_OF_OTHERS = {
    "uv: command not found": "a POSIX shell",
    "uv: not found": "the sh of Debian",
    "command not found: uv": "the zsh of macOS, which was not run for this",
    "The term 'uv' is not recognized": "PowerShell",
    "claude: command not found": "a POSIX shell",
    "The term 'claude' is not recognized": "PowerShell",
    "python was not found in the package registry": "uv",
    "python was not found in the cache": "uv",
    "No interpreter found for Python ~=3.11": "uv",
    "Failed to download …/cpython-…": "uv",
    "blocking because Git Bash wasn't found": "Claude Code",
    'Cannot add marketplace "lemmi": its source doesn\'t match …': "Claude Code",
    "Invalid marketplace source format": "Claude Code",
    'Plugin "lemmi-ai-kit-…" is on in project settings but isn\'t installed here': "Claude Code",
    "No marketplace by that name has been added": "Claude Code",
    "Unknown command: /lemmi-ai-kit-…": "Claude Code",
    "… is already at the latest version": "Claude Code",
    'Requires "lemmi-ai-kit-core@lemmi" …, installed …': "Claude Code",
    "Failed to connect": "Claude Code",
    "plugin:lemmi-ai-kit-core:fff": "Claude Code, its name for the search server",
}


def _rows(page: str) -> list[list[str]]:
    """The cells of each row of the table below `_HEADING`."""
    assert page.count(_HEADING) == 1, "the FAQ has no such entry, or two"
    entry = page.split(_HEADING, 1)[1].split("\n## ", 1)[0]
    rows = [line for line in entry.splitlines() if line.startswith("|")][2:]
    assert rows, "the entry holds no table"
    return [row.strip("|").split("|") for row in rows]


def _spans(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def _messages(page: str) -> list[str]:
    """The code spans in the first cell of each row."""
    return [span for first, *_ in _rows(page) for span in _spans(first)]


def _strings(data: object) -> list[str]:
    if isinstance(data, str):
        return [data]
    if isinstance(data, dict):
        data = list(cast("dict[str, object]", data).values())
    if not isinstance(data, list):
        return []
    return [text for each in cast("list[object]", data) for text in _strings(each)]


@functools.cache
def _texts(file: str) -> list[str]:
    """Each text that the code of `file` can print, whole: neighbouring literals joined as Python joins them,
    `…` where an f-string fills something in, and no docstring."""
    source = (_REPO_ROOT / file).read_text(encoding="utf-8")
    if file.endswith(".json"):
        return _strings(json.loads(source))
    tree = ast.parse(source)
    unprinted = {
        id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)
    }
    return [
        "".join(
            part.value
            if isinstance(part, ast.Constant) and isinstance(part.value, str)
            else _HOLE
            for part in (node.values if isinstance(node, ast.JoinedStr) else [node])
        )
        for node in ast.walk(tree)
        if id(node) not in unprinted
        and (
            isinstance(node, ast.JoinedStr)
            or (isinstance(node, ast.Constant) and isinstance(node.value, str))
        )
    ]


def _prints(text: str, message: str) -> bool:
    """Whether `text` holds the parts of `message` between its holes, in their order, and the first one not
    behind another word: `BLOCKS NOT CHECKED: ` is no `NOT CHECKED: `."""
    first, *parts = message.split(_HOLE)
    start = re.search(r"(?<!\w)(?<!\w )" + re.escape(first), text)
    if start is None:
        return False
    at = start.end()
    for part in parts:
        found = text.find(part, at)
        if found < 0:
            return False
        at = found + len(part)
    return True


def _not_held(page: str, texts: Callable[[str], list[str]] = _texts) -> list[str]:
    """What is wrong with the table of `page`: a message that its file no longer prints, one of nobody, and an
    entry of the two lists above that no row shows."""
    shown = _messages(page)
    wrong = [
        f"{message!r}: nobody is named for it here; say which file or program prints it"
        for message in shown
        if message not in _OURS and message not in _OF_OTHERS
    ]
    wrong += [f"{m!r}: in no row" for m in (*_OURS, *_OF_OTHERS) if m not in shown]
    wrong += [
        f"{message!r}: {file} does not print it; correct the FAQ's row"
        for message, files in _OURS.items()
        for file in files
        if not any(_prints(text, message) for text in texts(file))
    ]
    return wrong


def test_each_message_of_the_faq_is_one_that_its_program_prints() -> None:
    assert _not_held(_FAQ.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("message", _OURS)
def test_a_message_that_was_reworded_on_either_side_is_found(message: str) -> None:
    """Each message in turn: another word in the code, then another word on the page."""
    page = _FAQ.read_text(encoding="utf-8")
    word = max(re.findall(r"[A-Za-z]+", message), key=len)

    def reworded(file: str) -> list[str]:
        return [text.replace(word, "otherwise") for text in _texts(file)]

    found = _not_held(page, reworded)
    assert len([each for each in found if each.startswith(repr(message))]) == len(
        _OURS[message]
    ), found
    planted = page.replace(f"`{message}`", f"`{message.replace(word, 'otherwise')}`")
    assert planted != page
    # Against what is wrong already, so that one fault elsewhere turns one test red and not each of these.
    assert len(_not_held(planted)) == len(_not_held(page)) + 2, _not_held(planted)


def test_a_row_with_no_message_names_what_one_notices_and_gives_something_to_run() -> (
    None
):
    """Where the screen says nothing there is nothing to search for: such a row stands out in bold, and its
    last cell has a command."""
    silent = [row for row in _rows(_FAQ.read_text("utf-8")) if not _spans(row[0])]
    assert silent, "no row for somebody who sees no message"
    for first, _, last in silent:
        assert first.strip().startswith("**") and _spans(last), (first, last)


def test_a_message_inside_a_longer_one_is_not_that_message() -> None:
    assert _prints("NOT CHECKED: …", "NOT CHECKED: …")
    assert _prints("{'systemMessage':'lemmi-ai-kit-core: gone", "lemmi-ai-kit-…: gone")
    assert not _prints("BLOCKS NOT CHECKED: …", "NOT CHECKED: …")


def test_a_message_in_a_docstring_alone_is_not_printed(tmp_path: Path) -> None:
    source = '"""NOT CHECKED: told"""\nwhere = 1\n'
    (tmp_path / "told.py").write_text(source, encoding="utf-8")
    says = source + 'print("NOT "\n      f"CHECKED: {where}")\n'
    (tmp_path / "says.py").write_text(says, encoding="utf-8")
    assert not any(
        _prints(text, "NOT CHECKED: …") for text in _texts(str(tmp_path / "told.py"))
    )
    assert any(
        _prints(text, "NOT CHECKED: …") for text in _texts(str(tmp_path / "says.py"))
    )


def test_the_line_to_try_before_the_install_starts_python_as_the_hooks_do() -> None:
    """The README's line, and the same one wherever the two other pages have it."""
    asked = re.sub(r"( -[A-Z])+$", "", FORM) + " -V"
    printed = {
        page.name: re.findall(r"uv [^`\n]*python[^`\n]* -V", page.read_text("utf-8"))
        for page in (
            _REPO_ROOT / "README.md",
            _FAQ,
            _FAQ.with_name("adoption-guide.md"),
        )
    }
    assert printed["README.md"], "the README has no line to try before the install"
    for name, lines in printed.items():
        assert set(lines) <= {asked}, (name, lines, asked)
