"""The checks of the coherence followup wording tests that run code or compare two copies of one fact.

Only the tests that assert something provable remain: they run a command, parse data, resolve a path or compare two shipped copies. The tests that pinned that a sentence says something, and the tests of those pins, are gone; the rule each one pinned stays in the skill or reference it read.

What each remaining test asserts:

* `test_hooks_json_registers_more_than_two_scripts`: hooks json and the Claude-only hooks file the Claude manifest names register more than two scripts between them, and the Claude-only file adds at least one
* `test_no_hook_file_names_a_count_that_hooks_json_contradicts`: no hook file names a count that the scripts registered in those two files contradict
* `test_the_count_scan_flags_the_old_sentences_and_spares_near_misses`: Planted: the three sentences as they stood are reported against three registered hooks, a count of five against four and a count of six against five. Near-misses: the words that replaced them, a right count, and counts of other things.
"""

import json
import re
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]

_HOOKS_JSON = "plugins/core/hooks/hooks.json"
_CLAUDE_MANIFEST = "plugins/core/.claude-plugin/plugin.json"


def _read(relative: str) -> str:
    """The file as text with LF line ends, so a checkout that stores CRLF reads the same."""
    return (_REPO_ROOT / relative).read_text(encoding="utf-8").replace("\r\n", "\n")


def _folded(text: str) -> str:
    """Whitespace folded and lower-cased: lines wrap, and the claims are about words."""
    return " ".join(text.split()).lower()


# ------------------------------------------------------------------ the file the docstring names


# ----------------------------------------------------------- a count of hooks that hooks.json denies

_COUNT_WORDS = {"both": 2, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_COUNTED = re.compile(
    r"\b(both|two|three|four|five|six)\s+(?:hook\s+)?(?:scripts?|hooks?)\b"
)
_HOOK_FILES = (
    "plugins/core/hooks/gate_learnings_drain.py",
    "plugins/core/hooks/gate_shell_prefix.py",
    "plugins/core/hooks/nudge_learnings_drain.py",
    "plugins/core/hooks/remind_memory_lessons.py",
    "plugins/core/hooks/remind_readme_reads.py",
    "plugins/core/hooks/reorient_after_compact.py",
    "plugins/core/README.md",
    "tests/test_hook_registration.py",
)


def _claude_only() -> str:
    """The hooks file the Claude manifest's `hooks` key names, relative to the repository root:
    Claude Code loads it beside hooks.json, and Codex never reads it."""
    named = json.loads(_read(_CLAUDE_MANIFEST))["hooks"]
    assert isinstance(named, str) and named.startswith("./"), named
    return "plugins/core/" + named.removeprefix("./")


def _scripts(relative: str) -> set[str]:
    """The distinct hook scripts one hooks file registers, by file name."""
    return set(re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/hooks/(\w+\.py)", _read(relative)))


def _registered() -> list[str]:
    """The distinct hook scripts that hooks.json and the Claude-only file register, by file name."""
    return sorted(_scripts(_HOOKS_JSON) | _scripts(_claude_only()))


# The files that hold a copy of one rule, counted in that copy's own comment and checked by
# tests/test_kit_project.py: not the registered hooks, one of which holds no copy.
_COPIES = "two skill scripts and six hooks"


def _miscounts(text: str, registered: int) -> list[str]:
    """Every count word that stands before `hook(s)` or `script(s)` and is not `registered`."""
    return [
        found[0]
        for found in _COUNTED.finditer(_folded(text).replace(_COPIES, ""))
        if _COUNT_WORDS[found[1]] != registered
    ]


def test_hooks_json_registers_more_than_two_scripts() -> None:
    registered = _registered()
    assert len(registered) >= 3, registered
    # The control that the second file is read: it adds a script hooks.json does not register.
    assert _scripts(_claude_only()) - _scripts(_HOOKS_JSON), _claude_only()
    for name in registered:
        assert (_REPO_ROOT / "plugins/core/hooks" / name).is_file(), name


def test_no_hook_file_names_a_count_that_hooks_json_contradicts() -> None:
    registered = len(_registered())
    assert len(_HOOK_FILES) == 8
    for path in _HOOK_FILES:
        assert _miscounts(_read(path), registered) == [], path


def test_the_count_scan_flags_the_old_sentences_and_spares_near_misses() -> None:
    """Planted: the three sentences as they stood are reported against three registered hooks.
    Near-misses: the words that replaced them, a right count, and counts of other things."""
    for old, found in (
        ("A test pins that for\n    both hook scripts.", "both hook scripts"),
        ("# the two scripts are each exercised", "two scripts"),
        ("Not a thing these two hooks do", "two hooks"),
        ("the two hook scripts", "two hook scripts"),
    ):
        assert _miscounts(old, 3) == [found], old
    for fine in (
        "A test pins that for each hook script.",
        "# the scripts are each exercised",
        "Not a thing these hooks do",
        "All three hooks may be offered",
        "both options and two projects",
    ):
        assert _miscounts(fine, 3) == [], fine
    # The same words are right when two scripts are registered: the scan reads the count.
    assert _miscounts("both hook scripts", 2) == []
    # The word for five is read as well: wrong against four, right against five.
    assert _miscounts("all five hooks", 4) == ["five hooks"]
    assert _miscounts("all five hooks", 5) == []
    # And the word for six: wrong against five, right against six.
    assert _miscounts("all six hooks", 5) == ["six hooks"]
    assert _miscounts("all six hooks", 6) == []


# ------------------------------------------------------------- one agreed rule for a pasted row


# --------------------------------------------------------------------- deferred annotations
