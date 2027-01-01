"""`harmless` writes out what a terminal acts on, and changes nothing else.

Three scripts of the closing skill print text that they did not write: test ids, file names, messages of an interpreter
and of git, lines of a file. A terminal, or the host that shows the output, acts on a control character in it: a name
can clear the screen, colour what follows or begin a line of its own. Each script passes such text through `harmless`
first, a function that each holds as a copy, because a skill script is copied alone.

Here the copies are held equal, and the function is asked about every character there is. That each script uses it
where it prints is tested beside that script's other tests, in `test_mutant_run.py`, `test_review_core.py` and
`test_probe_checker.py`.
"""

import ast
import importlib.util
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

_PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
_SCRIPTS = _PLUGINS / "core" / "skills" / "post-task-review" / "scripts"
_NAME = "harmless"
_HOLDERS = ("mutant_run.py", "probe_checker.py", "review_core.py")

# The marks that turn the direction of the text behind them, by their class in the Unicode database.
_TURNING = frozenset(("LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"))

# Text that holds no such character, though `str.isprintable` is false for all but the first and the last.
_ORDINARY = {
    "Cyrillic": "\u0422\u0435\u0441\u0442_\u043d\u0430\u0437\u0432\u0438",
    "Persian, with a joiner": "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645",
    "Hindi, with a joiner": "\u0915\u094d\u200d\u0937",
    "Hebrew, with a direction mark": "\u05e9\u05dc\u05d5\u05dd\u200f!",
    "Khmer, with a break between words": "\u1797\u17b6\u179f\u17b6\u200b\u1781\u17d2\u1798\u17c2\u179a",
    "Japanese, with a wide space": "\u6771\u4eac\u3000\u5927\u962a",
    "French, with no-break spaces": "Qualit\u00e9\u00a0: 20\u202f%",
    "a family": "\U0001f468\u200d\U0001f469\u200d\U0001f467",
    "an escape in writing": r"docs\new\table.md \x1b[31m",
}


def _definition(source: str) -> str | None:
    """The function as its syntax tree, or None for a file that does not define it."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name == _NAME:
            return ast.dump(node)
    return None


def _differing(sources: dict[str, str]) -> list[str]:
    """Each file whose function is not the one of the first file."""
    found = {name: _definition(source) for name, source in sources.items()}
    first = found[_HOLDERS[0]]
    return [name for name, held in found.items() if held is None or held != first]


def _sources() -> dict[str, str]:
    return {name: (_SCRIPTS / name).read_text(encoding="utf-8") for name in _HOLDERS}


@pytest.fixture(scope="module")
def harmless() -> Callable[[str], str]:
    """The function of one script; the copies are the same."""
    path = _SCRIPTS / "probe_checker.py"
    spec = importlib.util.spec_from_file_location("probe_checker_for_harmless", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast("Callable[[str], str]", module.harmless)


@pytest.mark.whole_surface
def test_the_function_stands_in_exactly_these_scripts_and_is_the_same_in_each() -> None:
    texts = {path: path.read_text(encoding="utf-8") for path in _PLUGINS.rglob("*.py")}
    assert len(texts) > 80, (
        "the walk reads too few files to show that no other copy is there"
    )
    holding = sorted(path for path, text in texts.items() if f"def {_NAME}(" in text)
    assert holding == [_SCRIPTS / name for name in _HOLDERS]
    assert _differing(_sources()) == []


def test_a_changed_copy_is_named() -> None:
    """The check above, fired at a copy with one sign taken out, and at a script without the function."""
    sources = _sources()
    changed = sources["review_core.py"].replace(r"\x7f-\x9f", r"\x7f")
    assert changed != sources["review_core.py"]
    assert _differing(sources | {"review_core.py": changed}) == ["review_core.py"]
    assert _differing(sources | {"probe_checker.py": ""}) == ["probe_checker.py"]


def test_what_a_terminal_acts_on_is_written_out_and_no_other_character_changes(
    harmless: Callable[[str], str],
) -> None:
    """The expected characters come from the Unicode database, not from the function's own list: the controls, the
    line and paragraph separators, the lone surrogates and the marks that turn the direction of the text."""
    written = {
        char: harmless(char)
        for char in map(chr, range(sys.maxunicode + 1))
        if harmless(char) != char
    }
    assert set(written) == {
        char
        for char in map(chr, range(sys.maxunicode + 1))
        if unicodedata.category(char) in ("Cc", "Cs", "Zl", "Zp")
        or unicodedata.bidirectional(char) in _TURNING
    }
    for char, shown in written.items():
        assert shown.isascii() and shown.isprintable(), ascii(char)
        assert ast.literal_eval(f'"{shown}"') == char
    assert harmless("a\x1b[31mb\tc\nd\x9b2J") == r"a\x1b[31mb\tc\nd\x9b2J"


def test_ordinary_text_in_any_language_stays_as_it_is(
    harmless: Callable[[str], str],
) -> None:
    assert {name: harmless(text) for name, text in _ORDINARY.items()} == _ORDINARY
    texts = list(_ORDINARY.values())
    assert [text.isprintable() for text in texts] == [True, *[False] * 7, True], (
        "control: the samples show what a test by `isprintable` would change"
    )
