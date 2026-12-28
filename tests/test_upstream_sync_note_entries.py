"""The conversion of the sync record's notes into lists of dated entries, one a line.

The conversion rewrites every note of a record that many branches edit, so it is held to
three things: it loses no word (each list joined equals the old note, read apart from the
split), it changes nothing but the note lines, and it refuses to write when either fails.
Each refusal is fired at a plant; the shipped record is converted in memory on every run,
whichever form it holds, and a second conversion must change nothing. The last case is why
the form exists: two branches that each append one entry conflict on those two lines only.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import tomllib
from pathlib import Path
from typing import cast

import pytest
from test_upstream_sync_notes import format_gaps, note_gaps
from upstream_sync import RECORD_PATH, load_sync_record, note_layout_problems
from upstream_sync_note_entries import convert, main, render_note, split_note, verify

_PIN = "a" * 40
_A1 = "Local override, 2026-01-01: alpha's first patch. Re-apply on the next sync."
_A2 = "Local override, 2026-01-02: alpha's second patch. Re-apply on the next sync."


def _record(alpha: str, beta: str = '"Kit original."', comment: str = "") -> str:
    """A minimal valid record whose `alpha` and `beta` notes are the given TOML values."""
    return f"""# The record.{comment}
[sync]
upstream_commit = "{_PIN}"
upstream_skills_commit = "{_PIN}"
extraction_base = "{_PIN}"
skills_path = ".claude/skills"
synced_on = "2026-01-01"

[[skills]]
name = "alpha"
upstream = "alpha"
direction = "upstream-origin"
note = {alpha}

[[skills]]
name = "beta"
upstream = ""
direction = "kit-origin"
note = {beta}

[[unported]]
upstream = "declined-thing"
reason = "not portable"
"""


def _string(*entries: str) -> str:
    return json.dumps(" ".join(entries))


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        pytest.param(
            f"Carried in from the source. {_A1} {_A2} Carried 2026-01-03: upstream abc.",
            (
                "Carried in from the source.",
                _A1,
                _A2,
                "Carried 2026-01-03: upstream abc.",
            ),
            id="text before the first entry, two overrides and a carry",
        ),
        pytest.param(f"{_A1} {_A2}", (_A1, _A2), id="a note that starts with an entry"),
        pytest.param(
            f"{_A1} This replaces the Local override of 2025-12-01.",
            (f"{_A1} This replaces the Local override of 2025-12-01.",),
            id="an override named inside an entry",
        ),
        pytest.param(
            f"{_A1} It follows the Local override, 2025-12-01 above.",
            (f"{_A1} It follows the Local override, 2025-12-01 above.",),
            id="a dated override inside a sentence",
        ),
        pytest.param(
            f"Kit original. Carried 2026-01-03 by hand. Local overrides, 2026-01-04, to re-apply: x. {_A1}",
            (
                "Kit original. Carried 2026-01-03 by hand. Local overrides, 2026-01-04, to re-apply: x.",
                _A1,
            ),
            id="a carry with no colon and the plural form are not entries",
        ),
        pytest.param(
            f"  {_A1}   {_A2}  ", (_A1, _A2), id="whitespace around the entries"
        ),
    ],
)
def test_a_note_is_cut_before_each_dated_entry_that_starts_a_sentence(
    note: str, expected: tuple[str, ...]
) -> None:
    assert split_note(note) == expected


def _words(value: object) -> str:
    """A note's words, read without the converter: a list joined by one space, collapsed."""
    if isinstance(value, list):
        value = " ".join(cast(list[str], value))
    return " ".join(cast(str, value).split())


def test_the_shipped_record_converts_without_losing_a_word() -> None:
    """Whichever form the shipped record holds, its conversion is lossless and repeatable."""
    text = RECORD_PATH.read_text(encoding="utf-8")
    rows = cast(list[dict[str, object]], tomllib.loads(text)["skills"])
    noted = [row for row in rows if "note" in row]
    conversion = convert(text)
    assert len(noted) > 0 and len(conversion.notes) == len(noted), (
        f"{len(noted)} rows hold a note, the conversion read {len(conversion.notes)}"
    )
    assert verify(text, conversion.text) == []

    after = cast(list[dict[str, object]], tomllib.loads(conversion.text)["skills"])
    for old, new in zip(rows, after, strict=True):
        if "note" in old:
            note = new["note"]
            assert isinstance(note, list), old["name"]
            assert _words(cast(object, note)) == _words(old["note"]), old["name"]

    again = convert(conversion.text)
    assert again.text == conversion.text, "a second run must change nothing"
    assert not [note.skill for note in again.notes if note.changed]
    entries = sum(len(note.entries) for note in conversion.notes)
    print(
        f"notes converted: {len(conversion.notes)} of {len(rows)} rows; entries: {entries}"
    )


def test_the_conversion_changes_only_the_note_lines() -> None:
    old = _record(_string(_A1, _A2), comment=' A comment with note = "x" in it.')
    new = convert(old).text
    expected = old.replace(
        f"note = {_string(_A1, _A2)}\n", "\n".join([*render_note((_A1, _A2)), ""])
    ).replace(
        'note = "Kit original."\n', "\n".join([*render_note(("Kit original.",)), ""])
    )
    assert new == expected
    assert note_layout_problems(new) == []
    assert verify(old, new) == []


def test_a_hash_a_quote_or_a_control_character_in_an_entry_is_kept() -> None:
    """A `#` inside a string is no comment, and DEL must be escaped for TOML to parse."""
    entry = (
        "Local override, 2026-01-01: issue #12, a 'quote', a \\ and a \x7f. Re-apply."
    )
    old = _record(json.dumps(entry))
    new = convert(old).text
    assert verify(old, new) == []
    rows = cast(list[dict[str, object]], tomllib.loads(new)["skills"])
    assert rows[0]["note"] == [entry]


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        pytest.param(
            "first patch",
            "patch",
            "skill alpha: the entries joined by one space differ from the old note: word 5",
            id="a word lost from an entry",
        ),
        pytest.param(
            f"    {json.dumps(_A2)},\n",
            "",
            "skill alpha: the entries joined by one space differ from the old note: 22 words",
            id="an entry dropped",
        ),
        pytest.param(
            "# The record.",
            "# The record, edited.",
            "a line outside the notes changed: line 1",
            id="a line outside the notes",
        ),
        pytest.param(
            'direction = "upstream-origin"',
            'direction = "kit-origin"',
            "skill alpha: a field other than `note` changed",
            id="another field of the row",
        ),
        pytest.param(
            f"{json.dumps(_A1)},\n    ",
            f"{json.dumps(_A1)}, ",
            "line 14 (skill alpha): a list note's line must hold one entry",
            id="two entries on one line",
        ),
        pytest.param(
            'name = "beta"',
            'name = "gamma"',
            "the rows, or their names or order, changed",
            id="a row renamed",
        ),
        pytest.param(
            'note = [\n    "Kit original.",\n]\n',
            "",
            "skill beta: the `note` key was added or removed",
            id="a note removed",
        ),
        pytest.param(
            'reason = "not portable"',
            'reason = "portable"',
            "a table other than [[skills]] changed",
            id="another table",
        ),
        pytest.param(
            'note = [\n    "Kit original.",\n]',
            'note = "Kit original."',
            "skill beta: the note is still one string",
            id="a note left a string",
        ),
        pytest.param(
            f"    {json.dumps(_A2)},\n",
            f'    " ",\n    {json.dumps(_A2)},\n',
            "the converted record does not load: skill alpha",
            id="a blank entry that only the loader refuses",
        ),
    ],
)
def test_a_conversion_that_lost_or_changed_anything_is_refused(
    before: str, after: str, expected: str
) -> None:
    """An entry altered after the split, and its siblings, are each refused."""
    old = _record(_string(_A1, _A2))
    good = convert(old).text
    assert verify(old, good) == [], "the control: the unaltered conversion passes"
    planted = good.replace(before, after, 1)
    assert planted != good, "the plant changed nothing"
    problems = verify(old, planted)
    assert [p for p in problems if p.startswith(expected)], problems


def _bytes(path: Path) -> bytes:
    return path.read_bytes()


def test_the_tool_writes_only_when_asked_and_every_check_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "upstream-sync.toml"
    _ = path.write_text(_record(_string(_A1, _A2)), encoding="utf-8")
    os.chmod(path, 0o644)
    mode = stat.S_IMODE(path.stat().st_mode)
    before = _bytes(path)

    assert main(["--record", str(path), "--check"]) == 1
    assert _bytes(path) == before, "--check wrote"
    assert main(["--record", str(path)]) == 0
    assert stat.S_IMODE(path.stat().st_mode) == mode, (
        "the write changed the file's mode"
    )
    alpha, beta = load_sync_record(path).skills
    assert (alpha.note_entries, beta.note_entries) == ((_A1, _A2), ("Kit original.",))
    converted = _bytes(path)
    assert main(["--record", str(path)]) == 0
    assert _bytes(path) == converted, "a second run rewrote the record"
    assert "nothing to write" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            _record("[1]"), "skill alpha: the note is not a string", id="a number"
        ),
        pytest.param("not = = toml", "cannot read", id="not TOML"),
        pytest.param(
            _record(f"{json.dumps(_A1)}  # a remark"),
            "skill alpha: a comment stands among the note's lines",
            id="a comment behind a string note",
        ),
        pytest.param(
            _record(
                f"[  # a remark\n    {json.dumps(_A1)},\n    # the next entry waits\n]"
            ),
            "skill alpha: a comment stands among the note's lines",
            id="a comment inside a list note",
        ),
    ],
)
def test_the_tool_writes_nothing_when_a_check_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str, expected: str
) -> None:
    path = tmp_path / "upstream-sync.toml"
    _ = path.write_text(text, encoding="utf-8")
    before = _bytes(path)
    assert main(["--record", str(path)]) == 2
    assert _bytes(path) == before
    error = capsys.readouterr().err
    assert expected in error and "nothing written" in error, error


def _git(repo: Path, *args: str, ok: bool = True) -> str:
    # Identity, signing and hooks are forced, so a maintainer's own git settings cannot
    # change the merge this case reads.
    result = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "merge.conflictStyle=merge",
            "-c",
            "init.defaultBranch=main",
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if ok:
        assert result.returncode == 0, f"git {' '.join(args)}: {result.stderr}"
    return result.stdout


# The record and a skill folder where the note check of tests/test_upstream_sync_notes.py
# looks for them, so that the merged history can be judged by it (AC-24).
_RECORD = RECORD_PATH.relative_to(RECORD_PATH.parents[1]).as_posix()
_SKILL = "plugins/core/skills/alpha"


def _patch(repo: Path, file: str, entry: str | None, message: str) -> str:
    """One commit that changes a file of skill alpha and, with `entry`, appends its note."""
    target = repo / _SKILL / file
    target.parent.mkdir(parents=True, exist_ok=True)
    _ = target.write_text(f"{message}\n", encoding="utf-8")
    if entry is not None:
        path = repo / _RECORD
        anchor = f"    {json.dumps(_A2)},\n"
        text = path.read_text(encoding="utf-8")
        _ = path.write_text(
            text.replace(anchor, f"{anchor}    {json.dumps(entry)},\n"),
            encoding="utf-8",
        )
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD").strip()


def test_two_branches_that_append_an_entry_conflict_only_on_their_lines(
    tmp_path: Path,
) -> None:
    """The reason for the form. Keeping both lines, ours then theirs, is the merge.

    The merged history then passes the note check, which is fired at its control after:
    a later patch to the skill with no entry of its own.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _ = _git(repo, "init", "-q")
    path = repo / _RECORD
    path.parent.mkdir(parents=True)
    _ = path.write_text(convert(_record(_string(_A1, _A2))).text, encoding="utf-8")
    _ = _patch(repo, "SKILL.md", None, "base")
    ours = "Local override, 2026-01-05: the entry main took first."
    theirs = "Local override, 2026-01-04: the entry of the later branch."
    _ = _git(repo, "checkout", "-q", "-b", "side")
    _ = _patch(repo, "SKILL.md", theirs, "side")
    _ = _git(repo, "checkout", "-q", "main")
    _ = _patch(repo, "references/steps.md", ours, "main")

    _ = _git(repo, "merge", "-q", "side", ok=False)
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("<<<<<<<"))
    end = next(i for i, line in enumerate(lines) if line.startswith(">>>>>>>"))
    hunk = [line for line in lines[start + 1 : end] if line != "======="]
    assert sum(line.startswith("<<<<<<<") for line in lines) == 1
    assert hunk == [f"    {json.dumps(ours)},", f"    {json.dumps(theirs)},"], hunk

    _ = path.write_text(
        "\n".join([*lines[:start], *hunk, *lines[end + 1 :], ""]), encoding="utf-8"
    )
    assert note_layout_problems(path.read_text(encoding="utf-8")) == []
    alpha = load_sync_record(path).skills[0]
    assert alpha.note_entries == (_A1, _A2, ours, theirs)

    _ = _git(repo, "add", _RECORD)
    _ = _git(repo, "commit", "-q", "--no-edit")
    folders: dict[str, Path | str] = {"alpha": _SKILL}
    result = note_gaps(repo, "HEAD", folders)
    assert result.skill_commits.get("alpha", 0) >= 3 and result.record_versions >= 3, (
        result
    )
    assert result.gaps == (), format_gaps(result.gaps)

    later = _patch(repo, "SKILL.md", None, "a later patch with no entry")
    assert [gap.commit for gap in note_gaps(repo, "HEAD", folders).gaps] == [later]
