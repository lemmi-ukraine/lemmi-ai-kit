"""One live session per hand-off: what a named `lint handoffs FILE` says about the other notes
of the note's task, and the stub with which a receiver claims one.

handoff-successor-claim: a session can follow a note that a later one replaced, and one note can
start two sessions. So every named run, with or without `--check-digests`, names the later and
the same-day notes of the note's task, and the hand-off template holds the stub a receiver
writes first. The listing is a report: no line of it is a finding. So the run that names a later
note, the run that also fails for a finding of its own and the run that could not look are each
compared, line by line and exit by exit, with the same run before that cause existed.

Every note is written in a temporary project and read through the real CLI in process. A line
the lint prints about a note opens with that note's path, so "nothing was said" is read from
that, never from a wording, and beside the run's own summary line, so a run that printed
nothing at all cannot pass as a quiet one.
"""

import hashlib
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from lemmi_ai_kit import checks
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root

_TEMPLATE = assets_root() / "ai" / "templates" / "handoff.md"

_SLUG = "plant-task"
_WRITER = "11111111-2222-4333-8444-555555555555"  # made up in the shape of a session id
_RECEIVER = "66666666-7777-4888-9999-000000000000"  # made up, the same shape
_FOLDER = ".ai/handoffs"
_DAY = "2026-12-10"
_FIRST = f"{_FOLDER}/{_DAY}-{_SLUG}.md"
_LATER = f"{_FOLDER}/2026-12-11-{_SLUG}.md"
_SAME_DAY = f"{_FOLDER}/{_DAY}-{_SLUG}--b.md"

_DOCUMENT = "docs/a.md"
_RECORDED = b"alpha\n"
_CHANGED = b"beta\n"

_PASSED = "LINT PASSED (0 finding(s))"
_MODES = [
    pytest.param((), id="plain"),
    pytest.param(("--check-digests",), id="check-digests"),
]


def _note(
    day: str,
    *,
    label: str = "v3",
    task: str = f"Task: {_SLUG}\n",
    with_continue: bool = True,
) -> str:
    """A conforming note of the task written on `day`; it records `_DOCUMENT`'s digest, so
    the same note passes with `--check-digests` too while that document is unchanged."""
    digest = hashlib.sha256(_RECORDED).hexdigest()
    ending = (
        "## Continue\nPaste into a new session: `Read the note and follow it.`\n\n"
        if with_continue
        else ""
    )
    return (
        f"<!-- handoff-contract: {label} -->\n"
        f"# Hand-off: {_SLUG}\n\n"
        f"{task}"
        f"Sessions: {_WRITER}\n"
        f"Written: {day} 14:05 by {_WRITER}\n"
        "Lessons: none\n"
        "Delegation: none, because judgment is the work\n"
        "Safe to close: no - pytest still running\n\n"
        "## Scope\nThe one slice. Not the rest.\n\n"
        "## Durable anchors\n- branch `feature/thing`\n"
        f"- Digest: `{_DOCUMENT}` `sha256:{digest}`\n\n"
        "## Preconditions\n- `git status --short` -> clean tree\n\n"
        "## Verification\n- `pytest -q` -> 0 failed\n\n"
        "## Status\nin-progress. The second half is not done.\n\n"
        f"{ending}"
        "## Orchestrator summary\nDone: one thing. Open: one thing.\n"
    )


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _project(base: Path, checked: str = _FIRST, text: str | None = None) -> Path:
    """A project holding the document and the note `text` (else a conforming one) at `checked`."""
    root = base / "project"
    (root / _FOLDER).mkdir(parents=True)
    (root / "docs").mkdir()
    (root / _DOCUMENT).write_bytes(_RECORDED)
    _write(root, checked, _note(_DAY) if text is None else text)
    return root


def _lint(
    capsys: pytest.CaptureFixture[str], root: Path, *argv: str
) -> tuple[int, list[str]]:
    """`lint handoffs ...` on `root`: its exit code and its lines, with the summary in them."""
    code = main(["lint", "handoffs", *argv, "--project", str(root)])
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith("--- handoffs:") for line in lines), lines
    assert lines[-1].startswith("LINT "), lines
    return code, lines


def _about(lines: list[str], checked: str = _FIRST) -> list[str]:
    """What the run said about the note at `checked`: a finding, or a line on other notes."""
    return [line for line in lines if line.startswith(f"{checked}:")]


def _says_later(line: str) -> bool:
    return re.search(r"\blater\b", line) is not None


# --- a later note, a same-day note, and the quiet runs ------------------------------------------


@pytest.mark.parametrize("mode", _MODES)
def test_a_named_run_names_the_later_note_and_passes_as_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: tuple[str, ...]
) -> None:
    """handoff-successor-claim#TC-01a and TC-01b (AC-01, NFR-01)."""
    root = _project(tmp_path)
    alone = _lint(capsys, root, _FIRST, *mode)
    assert alone[0] == 0, alone
    _write(root, _LATER, _note("2026-12-11"))

    code, lines = _lint(capsys, root, _FIRST, *mode)

    assert code == 0, lines
    said = _about(lines)
    assert len(said) == 1, lines
    assert _LATER in said[0] and _says_later(said[0]), lines
    assert [line for line in lines if line not in said] == alone[1]
    assert lines[-1] == _PASSED


@pytest.mark.parametrize("mode", _MODES)
def test_a_same_day_note_is_named_as_such_and_never_as_later(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: tuple[str, ...]
) -> None:
    """handoff-successor-claim#TC-02 (AC-02): a file name orders days, not the notes of one day."""
    root = _project(tmp_path)
    _write(root, _SAME_DAY, _note(_DAY))

    code, lines = _lint(capsys, root, _FIRST, *mode)

    assert code == 0, lines
    said = _about(lines)
    assert len(said) == 1, lines
    assert _SAME_DAY in said[0] and "same day" in said[0], lines
    assert not _says_later(said[0]), lines


@pytest.mark.parametrize("mode", _MODES)
def test_a_named_run_with_no_other_note_says_nothing_about_notes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: tuple[str, ...]
) -> None:
    """handoff-successor-claim#TC-03 (AC-03). An earlier note of the task and a later one
    of another task are there, and neither is an answer."""
    root = _project(tmp_path)
    _write(root, f"{_FOLDER}/2026-12-09-{_SLUG}.md", _note("2026-12-09"))
    _write(
        root,
        f"{_FOLDER}/2026-12-11-{_SLUG}-two.md",
        _note("2026-12-11", task=f"Task: {_SLUG}-two\n"),
    )

    code, lines = _lint(capsys, root, _FIRST, *mode)

    assert code == 0, lines
    assert _about(lines) == [], lines
    assert lines[-1] == _PASSED


def test_a_whole_folder_run_says_nothing_about_other_notes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-successor-claim#TC-04 (AC-04): the folder holds both notes by design, so
    nothing is left to name."""
    root = _project(tmp_path)
    _write(root, _LATER, _note("2026-12-11"))

    code, lines = _lint(capsys, root)

    assert code == 0, lines
    assert any("2 file(s)" in line for line in lines), lines
    assert not any(_FIRST in line or _LATER in line for line in lines), lines
    assert lines[-1] == _PASSED


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize(
    ("checked", "task"),
    [
        pytest.param(_FIRST, "", id="no-task-line"),
        pytest.param(
            f"{_FOLDER}/{_SLUG}.md", f"Task: {_SLUG}\n", id="no-day-in-the-name"
        ),
    ],
)
def test_a_note_that_names_no_task_or_no_day_says_nothing_about_notes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    mode: tuple[str, ...],
    checked: str,
    task: str,
) -> None:
    """handoff-successor-claim#TC-12 (AC-03): a v2 note need carry neither, so there is
    nothing to compare, and a line on every run of an old note would be noise."""
    root = _project(tmp_path, checked, _note(_DAY, label="v2", task=task))
    _write(root, _LATER, _note("2026-12-11"))

    code, lines = _lint(capsys, root, checked, *mode)

    assert code == 0, lines
    assert _about(lines, checked) == [], lines
    assert lines[-1] == _PASSED


# --- the listing is a report: it changes no verdict ---------------------------------------------


def test_a_note_with_a_finding_still_fails_for_it_and_names_the_later_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-successor-claim#TC-05 (AC-05): the same note is run alone and beside a later one."""
    root = _project(tmp_path, text=_note(_DAY, with_continue=False))
    alone = _lint(capsys, root, _FIRST)
    assert alone[0] == 1, alone
    assert len(_about(alone[1])) == 1, "the fixture plants one finding, and only one"
    _write(root, _LATER, _note("2026-12-11"))

    code, lines = _lint(capsys, root, _FIRST)

    assert code == 1, lines
    named = [line for line in lines if _LATER in line]
    assert len(named) == 1 and _says_later(named[0]), lines
    assert [line for line in lines if line not in named] == alone[1]


def test_a_changed_digest_names_the_later_note_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-successor-claim#TC-06 (AC-06): the run that fails on a changed document
    names the note as it always did, and the listing of a named run does not come on top of
    it."""
    root = _project(tmp_path)
    _write(root, _LATER, _note("2026-12-11"))
    (root / _DOCUMENT).write_bytes(_CHANGED)

    code, lines = _lint(capsys, root, _FIRST, "--check-digests")

    assert code == 1, lines
    assert len([line for line in lines if _LATER in line]) == 1, lines


@pytest.mark.parametrize("mode", _MODES)
def test_a_folder_that_cannot_be_listed_is_said_and_changes_no_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: tuple[str, ...]
) -> None:
    """handoff-successor-claim#TC-07 (AC-07, NFR-01): `.ai/handoffs` becomes a link to
    itself, and the checked note lies outside it. Silence there would read as "no other
    note"."""
    checked = f"docs/{_DAY}-{_SLUG}.md"
    root = _project(tmp_path, checked)
    readable = _lint(capsys, root, checked, *mode)
    assert readable[0] == 0 and _about(readable[1], checked) == [], readable
    folder = root / _FOLDER
    folder.rmdir()
    try:
        os.symlink(folder.name, folder)
    except (OSError, NotImplementedError):
        pytest.skip("this system refuses to make a symbolic link")

    code, lines = _lint(capsys, root, checked, *mode)

    assert code == readable[0], lines
    said = _about(lines, checked)
    assert len(said) == 1 and "could not look" in said[0], lines
    assert [line for line in lines if line not in said] == readable[1]


def test_the_later_note_is_named_without_being_opened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-successor-claim#TC-09 (NFR-03): names are compared, so a note nobody may
    read is named all the same."""
    root = _project(tmp_path)
    later = root / _LATER
    _write(root, _LATER, _note("2026-12-11"))
    later.chmod(0)
    try:
        if os.access(later, os.R_OK):
            pytest.skip("this system or this user reads a file whose mode is 000")
        code, lines = _lint(capsys, root, _FIRST)
    finally:
        later.chmod(0o600)

    assert code == 0, lines
    assert len([line for line in lines if _LATER in line]) == 1, lines


# --- the stub a receiver claims a hand-off with -------------------------------------------------

# The template prints the stub as the body of one shell command, between these two lines, and
# the line a reclaim adds as another command, in backticks.
_STUB_FORM = re.compile(r"^\([^\n]*<<'STUB'\n(.*?\n)STUB\n", re.DOTALL | re.MULTILINE)
_RECLAIM = re.compile(r"`(printf [^`]*reclaimed by [^`]*)`")
_STUB_PATH = re.compile(r"`(\.ai/handoffs/[^`\s]+--[^`\s]+\.md)`")
_PLACEHOLDER = re.compile(r"<([A-Za-z][^<>\n]*)>")
_SESSION_NAME = "plant receiver"
_STARTED = "2026-12-10 15:30"


def _filled(text: str, values: dict[str, str]) -> str:
    """`text` with every `<placeholder>` replaced; one with no value here fails the test."""
    unknown = {name for name in _PLACEHOLDER.findall(text) if name not in values}
    assert not unknown, (
        f"the template has placeholders this test cannot fill: {unknown}"
    )
    return _PLACEHOLDER.sub(lambda match: values[match.group(1)], text)


@dataclass(frozen=True)
class _Claim:
    """What the template gives a receiver, its placeholders filled: the stub's path, from the
    Continue section; the stub's text and the command that writes it, from the stub form; and
    the command that adds a reclaim line."""

    path: str
    stub: str
    command: str
    reclaim: str


def _claim() -> _Claim:
    template = _TEMPLATE.read_text(encoding="utf-8")
    body = checks.blank_html_comments(template)
    paths = _STUB_PATH.findall(body[body.index("\n## Continue\n") :])
    assert len(paths) == 1, (
        f"the Continue section names {len(paths)} stub paths, not one"
    )
    forms = list(_STUB_FORM.finditer(template))
    assert len(forms) == 1, f"the template holds {len(forms)} stub forms, not one"
    reclaims = _RECLAIM.findall(template)
    assert len(reclaims) == 1, f"the template holds {len(reclaims)} reclaim commands"
    path = _filled(paths[0], {"YYYY-MM-DD": _DAY, "slug": _SLUG, "part": "next"})
    values = {
        "stub path": path,
        "line 1 of this template": template.splitlines()[0],
        "slug": _SLUG,
        "ids on the note's Sessions line": _WRITER,
        "your id": _RECEIVER,
        "session name": _SESSION_NAME,
        "local YYYY-MM-DD HH:MM": "2026-12-10 16:30",
        "UTC YYYY-MM-DD HH:MM": _STARTED,
        "path of the note you received": _FIRST,
        "branch": "feature/thing",
        "commit": "abc1234",
    }
    return _Claim(
        path=path,
        stub=_filled(forms[0].group(1), values),
        command=_filled(forms[0].group(0), values),
        reclaim=_filled(reclaims[0], values),
    )


def test_the_templates_stub_passes_the_lint_and_records_who_claimed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-successor-claim#TC-08 (AC-10, and what AC-08 has the stub record). The stub
    lies beside the note it claims, at the path that note names, so the one thing the lint says
    is that note's name. The same stub without its Continue section fails, so the pass means
    the form was read as a note of the newest version."""
    root = _project(tmp_path)
    claim = _claim()
    _write(root, claim.path, claim.stub)

    code, lines = _lint(capsys, root, claim.path)

    assert code == 0, lines
    said = _about(lines, claim.path)
    assert len(said) == 1 and _FIRST in said[0], lines
    for recorded in (_SESSION_NAME, _RECEIVER, _STARTED):
        assert recorded in claim.stub, f"the stub does not record {recorded!r}"

    _write(root, claim.path, claim.stub.replace("\n## Continue\n", "\n"))
    code, lines = _lint(capsys, root, claim.path)
    assert code == 1, lines


def test_the_templates_claim_command_writes_the_stub_once_and_a_reclaim_keeps_it(
    tmp_path: Path,
) -> None:
    """handoff-successor-claim#AC-08's operation that fails if the path exists, and AC-09's
    added line, run as the template prints them: a claim that could overwrite a stub would be
    no claim."""
    sh = shutil.which("sh")
    if sh is None:
        pytest.skip("this system has no POSIX shell to run the template's commands in")
    root = _project(tmp_path)
    claim = _claim()
    stub = root / claim.path

    def run(command: str) -> int:
        return subprocess.run(
            [sh, "-c", command], cwd=root, capture_output=True, check=False
        ).returncode

    assert run(claim.command) == 0
    assert stub.read_text(encoding="utf-8") == claim.stub
    assert run(claim.command.replace(_SESSION_NAME, "a second receiver")) != 0
    assert stub.read_text(encoding="utf-8") == claim.stub

    unended = claim.stub.rstrip(
        "\n"
    )  # as an editor that drops the last newline leaves it
    _write(root, claim.path, unended)
    assert run(claim.reclaim) == 0
    assert stub.read_text(encoding="utf-8").startswith(f"{unended}\nreclaimed by ")
    added = stub.read_text(encoding="utf-8").removeprefix(unended)
    assert _SESSION_NAME in added and _RECEIVER in added, added
    assert added.endswith("\n") and len(added.splitlines()) == 2, added
