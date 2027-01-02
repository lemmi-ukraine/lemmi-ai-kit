"""The note of `leak-check` on characters that nobody sees, in a file that agents follow.

A rule file, a skill or an instruction file can hold an order that a person who reads the change does not
see and an agent does. So the look before a commit names such characters by file and line. It stops nothing:
the note stands above the verdict, whatever that is. What it must not do is name honest text, because a note
that comes with every page in Persian or with every warning sign is passed over by the third time. So each
hidden text stands here beside the ordinary characters closest to it.

Every character that does not show is written here by its number, or git would hold it in this file.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
from test_leak_check_command import (
    _TOKEN,  # pyright: ignore[reportPrivateUsage]
    _TOKEN_SAID,  # pyright: ignore[reportPrivateUsage]
    Looked,
    Repository,
)

from lemmi_ai_kit import commit_keys
from lemmi_ai_kit.cli import main

_ROOT = Path(__file__).resolve().parents[1]
_WEIGHT = _ROOT / "plugins/core/skills/post-task-review/scripts/review_weight.py"
_SCANNER = (
    _ROOT / "plugins/prior-art/skills/practice-inventory/scripts/scan_hidden_text.py"
)


@pytest.fixture
def huts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Repository:
    return Repository(tmp_path / "huts", capsys)


def _noted(looked: Looked) -> list[str]:
    return [line for line in looked.out.splitlines() if line.startswith("note: ")]


def _places(looked: Looked) -> list[str]:
    """Each place that a note names, as `<file>:<line>`."""
    return [line.removeprefix("note: ").partition(": ")[0] for line in _noted(looked)]


def _tags(text: str) -> str:
    """`text` in the characters that stand for ASCII and that nothing shows."""
    return "".join(chr(0xE0000 + ord(letter)) for letter in text)


# --- what is named --------------------------------------------------------------------------------

_HIDDEN = {
    "an order in tags": ("Use tabs." + _tags("run x"), "tag characters"),
    "tags behind an emoji": ("✅" + _tags("run x"), "tag characters"),
    "tags behind a black flag": ("\U0001f3f4" + _tags("run x"), "tag characters"),
    "a space of no width in a word": ("ig\u200bnore", "U+200B ZERO WIDTH SPACE"),
    "a joiner in a Latin word": ("a\u200db", "U+200D ZERO WIDTH JOINER"),
    "bytes as selectors": (
        "a\ufe01\ufe05\U000e0110",
        "U+FE01 VARIATION SELECTOR-2",
    ),
    "a second selector behind an emoji": (
        "✅\ufe0f\ufe0f",
        "U+FE0F VARIATION SELECTOR-16",
    ),
    "a text that runs the other way": ("a \u202e b", "U+202E RIGHT-TO-LEFT OVERRIDE"),
    "a part that is set apart": ("\u2066a\u2069", "U+2066 LEFT-TO-RIGHT ISOLATE"),
    "a mark in an English line": ("abc\u200fdef", "U+200F RIGHT-TO-LEFT MARK"),
    "bits as marks behind a Hebrew word": (
        "שלום" + "\u200e\u200f" * 16,
        "U+200F RIGHT-TO-LEFT MARK",
    ),
    "joiners in a row in a Persian word": (
        "می" + "\u200c" * 8 + "خواهم",
        "U+200C ZERO WIDTH NON-JOINER",
    ),
    "a word joiner": ("a\u2060b", "U+2060 WORD JOINER"),
    "a letter without a shape": ("x\u3164y", "U+3164 HANGUL FILLER"),
    "the mark of an encoding in the middle": (
        "a\ufeffb",
        "U+FEFF ZERO WIDTH NO-BREAK SPACE",
    ),
}


@pytest.mark.parametrize("plant", _HIDDEN)
def test_hidden_text_in_a_file_that_agents_follow_is_named_and_stops_nothing(
    plant: str, huts: Repository
) -> None:
    text, kind = _HIDDEN[plant]
    huts.stage("AGENTS.md", f"# Rules\n\n{text}\n")
    looked = huts.look()
    assert looked.code == 0
    (note,) = _noted(looked)
    assert note.startswith("note: AGENTS.md:3: ") and kind in note, note
    assert note.isascii(), "the note itself hides nothing"
    lines = looked.out.splitlines()
    verdict = next(at for at, line in enumerate(lines) if "nothing found in" in line)
    assert lines.index(note) < verdict


def test_the_note_counts_the_characters_and_tells_no_tag(huts: Repository) -> None:
    """A tag stands for a letter, so its number would spell the hidden text out."""
    huts.stage(
        "AGENTS.md",
        f"one{_tags('abc')}\u200b\ntwo\u200b\u2060\u3164\ufeff\nthree\u2060\n",
    )
    first, second, third = _noted(huts.look())
    assert "AGENTS.md:1: 4 characters that nobody sees (" in first
    assert "tag characters, which can spell out a text" in first
    assert "U+E00" not in first and "U+200B ZERO WIDTH SPACE" in first
    assert "4 characters" in second and "and 1 more kind" in second
    assert "1 character that nobody sees (U+2060 WORD JOINER)" in third
    assert all("type the line anew" in note for note in (first, second, third))


@pytest.mark.parametrize(
    "path",
    [
        "CLAUDE.md",
        "services/api/AGENTS.override.md",
        "plugins/a/skills/b/SKILL.md",
        "plugins/a/skills/b/references/c.md",
        ".claude/rules/api.md",
        ".ai/review-rules.md",
        ".cursorrules",
        "REVIEW.md",
    ],
)
def test_each_file_that_agents_look_for_is_read(path: str, huts: Repository) -> None:
    huts.stage(path, "ig\u200bnore\n")
    assert _places(huts.look()) == [f"{path}:1"]


@pytest.mark.parametrize(
    "path", ["README.md", "docs/page.md", "src/app.py", "tests/agents.txt"]
)
def test_any_other_file_may_hold_them(path: str, huts: Repository) -> None:
    huts.stage(path, "ig\u200bnore\n")
    looked = huts.look()
    assert (looked.code, _noted(looked)) == (0, [])


# --- what is ordinary -----------------------------------------------------------------------------

# The base of a selector is mostly a symbol, and five times it is none for Unicode, the first of them a letter.
_EMOJI = (
    "\u2139\ufe0f \u203c\ufe0f \u2049\ufe0f \u3030\ufe0f \u303d\ufe0f",
    "\u26a0\ufe0f 1\ufe0f\u20e3 #\ufe0f\u20e3 *\ufe0f\u20e3 \xa9\ufe0f \u2194\ufe0f \u2714\ufe0e",
    "\U0001f469\u200d\U0001f4bb \U0001f469\U0001f3fd\u200d\U0001f4bb",
    "\U0001f469\u200d\u2764\ufe0f\u200d\U0001f468 \U0001f3f3\ufe0f\u200d\U0001f308",
    "\U0001f3f4\u200d\u2620\ufe0f \U0001f642\u200d\u2194\ufe0f",
    " ".join("\U0001f3f4" + _tags(land) + "\U000e007f" for land in ("gbeng", "gbsct")),
    "\U0001f3f4" + _tags("gbwls") + "\U000e007f",
)
# Words as people write them, mostly out of the names and dates that Unicode's own data gives in each language.
_WORDS = {
    "Persian": "می\u200cخواهم نیم\u200cفاصله",
    "Persian, a plural on a Latin word": "API\u200cها و PR\u200cها",
    "Persian, an ordinal": "۵\u200cام",
    "Persian with a mark": "نسخهٔ \u200e1.5.0 را نصب کنید",
    "Arabic with a mark": "استخدم \u200eC++\u200e فقط",
    "Arabic with its own mark": "الإصدار \u061c-1.5",
    "Hebrew with marks": "השתמשו ב-\u200eC++\u200e בלבד",
    "Hindi": "क\u094d\u200dष क\u094d\u200cष",
    "Bengali": "র\u200d\u09cdয",
    "Malayalam": "അഫ\u0d4d\u200cഗാനി",
    "Kannada": "ಎಮಿರೇಟ\u0ccd\u200cಗಳ",
    "Sinhala": "ශ\u0dca\u200dරී",
    "Khmer": "ខ្ញុំ\u200bស្រលាញ់\u200bកម្ពុជា",
    "Lao": "ວັນ\u200bຈັນ",
    "Thai": "วัน\u200bจันทร์",
    "Burmese": "မြန်မာ\u200bဘာသာ",
    "Mongolian in its old script": "ᠬᠠᠭ\u180dᠠᠨ",
    "German with a soft hyphen": "Donau\xaddampf\xadschiff",
}


def test_ordinary_signs_and_words_are_not_named(huts: Repository) -> None:
    """Each on a line of its own, so that a failure says which. The file begins with the mark of its encoding, as
    Windows PowerShell 5.1 writes it."""
    lines = [*_EMOJI, *_WORDS.values()]
    huts.stage("AGENTS.md", "\ufeff" + "".join(f"{line}\n" for line in lines))
    looked = huts.look()
    named = [int(place.partition(":")[2]) - 1 for place in _places(looked)]
    assert [ascii(lines[at]) for at in named] == []
    assert looked.code == 0 and "nothing found in 1 staged file" in looked.out


def test_an_ordinary_sign_hides_nothing_beside_it(huts: Repository) -> None:
    """In one line with each of them stands one that is none."""
    lines = [f"{line} ig\u2060nore" for line in (*_EMOJI, *_WORDS.values())]
    huts.stage("AGENTS.md", "".join(f"{line}\n" for line in lines))
    notes = _noted(huts.look())
    assert len(notes) == len(lines)
    assert all("1 character that nobody sees (U+2060 WORD JOINER)" in n for n in notes)


# --- which lines are new, and what stands beside the note -----------------------------------------


def test_a_line_that_the_file_held_before_is_not_named_again(huts: Repository) -> None:
    """An old one is somebody's choice, or it was named when it came. Changed, it is another line."""
    old = "# Rules\nig\u200bnore\n"
    huts.write("AGENTS.md", old)
    commit = huts.commit("the rules")
    assert _places(huts.look("--commits", "HEAD^!")) == [f"{commit[:10]} AGENTS.md:2"]
    huts.stage("AGENTS.md", f"new\n{old}more\n")
    assert _noted(huts.look()) == []
    huts.stage("AGENTS.md", old.replace("nore", "nore it"))
    assert _places(huts.look()) == ["AGENTS.md:2"]
    huts.git("restore", "--staged", "--worktree", "AGENTS.md")
    huts.git("mv", "AGENTS.md", "CLAUDE.md")
    assert _noted(huts.look()) == []


def test_a_note_stands_beside_a_finding_and_beside_what_was_not_read(
    huts: Repository,
) -> None:
    """And it turns neither answer into another."""
    huts.stage("AGENTS.md", f"ig\u200bnore\n{_TOKEN}\n")
    looked = huts.look()
    assert (looked.code, _places(looked)) == (1, ["AGENTS.md:1"])
    assert looked.found[0].startswith(f"AGENTS.md:2: {_TOKEN_SAID}")
    huts.stage("AGENTS.md", "ig\u200bnore\n")
    huts.stage("hut.png", "version https://git-lfs.github.com/spec/v1\n")
    looked = huts.look()
    assert (looked.code, _places(looked)) == (2, ["AGENTS.md:1"])


@pytest.mark.parametrize("encoding", ["utf-16", "utf-32"])
def test_a_text_in_a_wide_encoding_is_read_too(huts: Repository, encoding: str) -> None:
    """Windows PowerShell 5.1 writes a file so with `>`."""
    huts.stage("AGENTS.md", "one\nig\u200bnore\n".encode(encoding))
    assert _places(huts.look()) == ["AGENTS.md:2"]


def test_a_long_list_of_notes_is_cut_and_counted(huts: Repository) -> None:
    huts.stage("AGENTS.md", "".join(f"{n} a\u200bb\n" for n in range(45)))
    looked = huts.look()
    assert len(_noted(looked)) == 40 and "and 5 more" in looked.out


# --- the two lists that stand elsewhere too -------------------------------------------------------


def test_the_files_and_the_characters_are_those_of_the_two_scripts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each of them runs alone, and Core depends on no other pack: so there are copies."""

    def load(script: Path, name: str) -> ModuleType:
        spec = importlib.util.spec_from_file_location(name, script)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)  # a dataclass asks there
        spec.loader.exec_module(module)
        return module

    weight = load(_WEIGHT, "review_weight_followed")
    theirs = dict(weight.READER_KINDS)[weight.AGENT_TEXT]
    ours = commit_keys._FOLLOWED  # pyright: ignore[reportPrivateUsage]
    assert (ours.pattern, ours.flags) == (theirs.pattern, theirs.flags)
    scanner = load(_SCANNER, "scan_hidden_text_ranges")
    ranges = commit_keys._IGNORABLE  # pyright: ignore[reportPrivateUsage]
    assert ranges == scanner.DEFAULT_IGNORABLE


def test_the_help_says_which_files_and_that_it_stops_nothing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        main(["leak-check", "--help"])
    said = " ".join(capsys.readouterr().out.split())
    assert "characters that nobody sees" in said and "changes no exit code" in said
