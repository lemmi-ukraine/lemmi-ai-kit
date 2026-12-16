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
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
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
    """handoff-successor-claim#TC-05 (AC-05): the same note is run alone and beside a later one.
    The later note is named after the note's own finding, so the finding is read first."""
    root = _project(tmp_path, text=_note(_DAY, with_continue=False))
    alone = _lint(capsys, root, _FIRST)
    assert alone[0] == 1, alone
    finding = _about(alone[1])
    assert len(finding) == 1, "the fixture plants one finding, and only one"
    _write(root, _LATER, _note("2026-12-11"))

    code, lines = _lint(capsys, root, _FIRST)

    assert code == 1, lines
    named = [line for line in lines if _LATER in line]
    assert len(named) == 1 and _says_later(named[0]), lines
    assert [line for line in lines if line not in named] == alone[1]
    assert lines.index(finding[0]) < lines.index(named[0]), lines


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
@pytest.mark.parametrize("unlistable", ["a-link-to-itself", "a-file"])
def test_a_folder_that_cannot_be_listed_is_said_and_changes_no_exit(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    mode: tuple[str, ...],
    unlistable: str,
) -> None:
    """handoff-successor-claim#TC-07 (AC-07, NFR-01): `.ai/handoffs` becomes a link to
    itself, or a file, which any system makes, and the checked note lies outside it. Silence
    there would read as "no other note"."""
    checked = f"docs/{_DAY}-{_SLUG}.md"
    root = _project(tmp_path, checked)
    readable = _lint(capsys, root, checked, *mode)
    assert readable[0] == 0 and _about(readable[1], checked) == [], readable
    folder = root / _FOLDER
    folder.rmdir()
    if unlistable == "a-file":
        folder.write_text("not a folder\n", encoding="utf-8")
    else:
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


# The folders a run lists, as the interpreter's audit events report them: watched, never
# replaced. A hook stays for the life of the process, so it records only while a test has
# put a list here.
_LISTING: list[list[str]] = []


def _record_listing(event: str, args: tuple[object, ...]) -> None:
    if _LISTING and event in ("os.scandir", "os.listdir") and args:
        listed = args[0]
        if isinstance(listed, (str, os.PathLike)):
            _LISTING[-1].append(os.path.realpath(listed))


sys.addaudithook(_record_listing)


def _listings(root: Path, run: Callable[[], object]) -> int:
    """How many times `run` lists the hand-off folder of `root`."""
    seen: list[str] = []
    _LISTING.append(seen)
    try:
        run()
    finally:
        _LISTING.pop()
    return seen.count(os.path.realpath(root / _FOLDER))


@pytest.mark.parametrize("mode", _MODES)
def test_a_named_run_looks_for_the_other_notes_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: tuple[str, ...]
) -> None:
    """handoff-successor-claim#NFR-03: a named run lists the hand-off folder exactly as often
    as one look for the note's other notes does, in either mode, so it never looks twice."""
    root = _project(tmp_path)
    _write(root, _LATER, _note("2026-12-11"))
    note = root / _FIRST
    one = _listings(
        root,
        lambda: checks.same_task_notes(note.read_text(encoding="utf-8"), note, root),
    )
    assert one >= 1, "the audit hook saw no listing of the folder: it is blind"

    runs = _listings(root, lambda: _lint(capsys, root, _FIRST, *mode))

    assert runs == one


# --- the stub a receiver claims a hand-off with -------------------------------------------------

# The template prints the stub as the body of one shell command, between these two lines; the
# command that adds a reclaim line is one of its own, in backticks.
_STUB_FORM = re.compile(r"^(\([^\n]*<<'STUB'\n)(.*?\n)STUB\n", re.DOTALL | re.MULTILINE)
_RECLAIM = re.compile(r"`([^`]*printf '\\nreclaimed by [^`]*)`")
_STUB_PATH = re.compile(r"Successor stub: `([^`]+)`")
# What the claimed note's Scope names: a folder, and a file the task will create.
_SCOPE = ("src", "docs/not-yet.md")
_PLACEHOLDER = re.compile(r"<([A-Za-z][^<>\n]*)>")
# How a `'` is written in a value that stands between `'` quotes in a command.
_ESCAPED_QUOTE = "'\\''"
_SESSION_NAME = "plant receiver"
_STARTED = "2026-12-10 15:30"
_SECOND = "77777777-8888-4999-8000-111111111111"  # made up, the shape of a session id
_THIRD = "88888888-9999-4000-8111-222222222222"  # made up, the same shape

# What a reader of the stub takes from it: the session on the `Running:` line, then the one on
# each `reclaimed by` line, each with its id and the UTC time its line gives.
_RUNNING_LINE = re.compile(
    r"^Running: .* \((?P<id>[^()]+)\), started (?P<when>\d{4}-\d\d-\d\d \d\d:\d\d) UTC\b"
)
_RECLAIM_LINE = re.compile(
    r"^reclaimed by .* \((?P<id>[^()]+)\) at (?P<when>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)$"
)


def _template() -> str:
    return _TEMPLATE.read_text(encoding="utf-8")


def _filled(text: str, values: dict[str, str], command: bool = False) -> str:
    """`text` with every `<placeholder>` replaced; one with no value here fails the test.

    In a `command`, a value that stands between `'` quotes has each `'` of its own written
    as `_ESCAPED_QUOTE`, and every other value goes in as it is."""
    unknown = {name for name in _PLACEHOLDER.findall(text) if name not in values}
    assert not unknown, (
        f"the template has placeholders this test cannot fill: {unknown}"
    )
    if not command:
        return _PLACEHOLDER.sub(lambda match: values[match.group(1)], text)
    parts = text.split("'")
    for index in range(1, len(parts), 2):
        parts[index] = _PLACEHOLDER.sub(
            lambda match: values[match.group(1)].replace("'", _ESCAPED_QUOTE),
            parts[index],
        )
    return "'".join(_PLACEHOLDER.sub(lambda m: values[m.group(1)], p) for p in parts)


@dataclass(frozen=True)
class _Claim:
    """What the template gives a receiver, its placeholders filled: the stub's path, from the
    Continue section; the stub's text and the command that writes it, from the stub form; and
    the command that adds a reclaim line."""

    path: str
    stub: str
    command: str
    reclaim: str


def _claim(
    folder: Path, name: str = _SESSION_NAME, receiver: str = _RECEIVER
) -> _Claim:
    """The claim of the session `name` (`receiver`) on the note `_FIRST` in `folder`, the
    absolute path of the folder that holds that note, whose Scope names `_SCOPE`."""
    template = _template()
    body = checks.blank_html_comments(template)
    paths = _STUB_PATH.findall(body[body.index("\n## Continue\n") :])
    assert len(paths) == 1, (
        f"the Continue section names {len(paths)} stub paths, not one"
    )
    forms = list(_STUB_FORM.finditer(template))
    assert len(forms) == 1, f"the template holds {len(forms)} stub forms, not one"
    reclaims = _RECLAIM.findall(template)
    assert len(reclaims) == 1, f"the template holds {len(reclaims)} reclaim commands"
    path = _filled(
        paths[0],
        {
            "absolute path of the folder of this file": str(folder),
            "YYYY-MM-DD": _DAY,
            "slug": _SLUG,
            "part": "next",
        },
    )
    values = {
        "stub path": path,
        "line 1 of this template": template.splitlines()[0],
        "slug": _SLUG,
        "ids on the note's Sessions line": _WRITER,
        "your id": receiver,
        "session name": name,
        "local YYYY-MM-DD HH:MM": "2026-12-10 16:30",
        "UTC YYYY-MM-DD HH:MM": _STARTED,
        "path of the note you received": str(folder / Path(_FIRST).name),
        "each Scope path": " ".join(
            "'" + str(folder.parent.parent / part).replace("'", _ESCAPED_QUOTE) + "'"
            for part in _SCOPE
        ),
        "branch": "feature/thing",
        "commit": "abc1234",
    }
    stub = _filled(forms[0].group(2), values)
    return _Claim(
        path=path,
        stub=stub,
        command=f"{_filled(forms[0].group(1), values, command=True)}{stub}STUB\n",
        reclaim=_filled(reclaims[0], values, command=True),
    )


def _shell(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        pytest.skip(f"this system has no {name} to run the template's commands in")
    return found


def _run(shell: str, command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """`command` in `shell`, on a clock five hours east of UTC: on a runner whose clock is UTC,
    a command that wrote local time where the template prints UTC would pass unseen."""
    return subprocess.run(
        [shell, "-c", command],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "TZ": "Etc/GMT-5"},
    )


def _entries(stub: str) -> list[tuple[str, datetime]]:
    """Each session a reader of `stub` counts as a holder, in file order, with its time."""
    found: list[tuple[str, datetime]] = []
    for line in stub.splitlines():
        running = _RUNNING_LINE.match(line)
        if running:
            when = datetime.strptime(running["when"], "%Y-%m-%d %H:%M")
            found.append((running["id"], when.replace(tzinfo=UTC)))
        reclaimed = _RECLAIM_LINE.match(line)
        if reclaimed:
            when = datetime.strptime(reclaimed["when"], "%Y-%m-%dT%H:%M:%SZ")
            found.append((reclaimed["id"], when.replace(tzinfo=UTC)))
    return found


def _aged(paths: tuple[Path, ...], changed: Path | None = None, ago: int = 1) -> None:
    """Each of `paths` last changed 40 minutes ago, but `changed` `ago` minutes ago: the reclaim
    command adds its line only when no file of the task changed in the last 30 minutes."""
    now = time.time()
    for path in paths:
        then = now - (ago if path == changed else 40) * 60
        os.utime(path, (then, then))


def test_the_templates_stub_passes_the_lint_and_records_who_claimed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """handoff-successor-claim#TC-08 (AC-10, and what AC-08 has the stub record). The stub
    lies beside the note it claims, at the path that note names, so the one thing the lint says
    is that note's name. The same stub without its Continue section fails, so the pass means
    the form was read as a note of the newest version."""
    root = _project(tmp_path)
    claim = _claim(root / _FOLDER)
    shown = f"{_FOLDER}/{Path(claim.path).name}"
    _write(root, shown, claim.stub)

    code, lines = _lint(capsys, root, claim.path)

    assert code == 0, lines
    said = _about(lines, shown)
    assert len(said) == 1 and _FIRST in said[0], lines
    for recorded in (_SESSION_NAME, _RECEIVER, _STARTED):
        assert recorded in claim.stub, f"the stub does not record {recorded!r}"

    _write(root, shown, claim.stub.replace("\n## Continue\n", "\n"))
    code, lines = _lint(capsys, root, claim.path)
    assert code == 1, lines


@pytest.mark.parametrize("shell_name", ["sh", "zsh"])
def test_the_templates_claim_command_writes_the_stub_once_and_a_reclaim_keeps_it(
    tmp_path: Path, shell_name: str
) -> None:
    """handoff-successor-claim#AC-08's operation that fails if the path exists, and AC-09's
    added line, run as the template prints them: a claim that could overwrite a stub would be
    no claim. They run in a folder other than the project's root, as a session opened in a
    subfolder or a linked worktree runs them, so the path Continue gives must hold there."""
    shell = _shell(shell_name)
    root = _project(tmp_path)
    elsewhere = tmp_path / "worktree"
    elsewhere.mkdir()
    claim = _claim(root / _FOLDER)
    stub = root / _FOLDER / Path(claim.path).name

    first = _run(shell, claim.command, elsewhere)
    assert first.returncode == 0 and stub.is_file(), (
        f"the claim wrote no stub beside the note from another folder: {first.stderr}"
    )
    assert stub.read_text(encoding="utf-8") == claim.stub
    assert _run(shell, _claim(root / _FOLDER, "second").command, elsewhere).returncode
    assert stub.read_text(encoding="utf-8") == claim.stub

    unended = claim.stub.rstrip(
        "\n"
    )  # as an editor that drops the last newline leaves it
    stub.write_text(unended, encoding="utf-8")
    _aged((stub, root / _FIRST))
    assert _run(shell, claim.reclaim, elsewhere).returncode == 0
    assert stub.read_text(encoding="utf-8").startswith(f"{unended}\nreclaimed by ")
    added = stub.read_text(encoding="utf-8").removeprefix(unended)
    assert _SESSION_NAME in added and _RECEIVER in added, added
    assert added.endswith("\n") and len(added.splitlines()) == 2, added


def test_a_reader_finds_every_holder_of_a_reclaimed_stub_in_order_with_its_time(
    tmp_path: Path,
) -> None:
    """handoff-successor-claim#AC-09 (CH-03) and review rows 1, 3 and 10: a claim and two
    reclaims, as printed. RECLAIM counts the session on the `Running:` line and each one on a
    `reclaimed by` line as a holder, and a holder reading its stub again compares the time of
    each line below its own entry with its entry's: so each yields an id and a UTC time, in
    file order. The reclaims change none of the stub's own lines, which is how a reader tells
    the stub from a full note in its place. The stub's `Running:` line ends as the template's
    rule for a note whose successor already runs does, so it starts no second session."""
    sh = _shell("sh")
    root = _project(tmp_path)
    folder = root / _FOLDER
    claim = _claim(folder)
    stub = folder / Path(claim.path).name
    assert _run(sh, claim.command, root).returncode == 0
    for name, session in (("second", _SECOND), ("third", _THIRD)):
        _aged((stub, root / _FIRST))
        assert _run(sh, _claim(folder, name, session).reclaim, root).returncode == 0
    text = stub.read_text(encoding="utf-8")

    entries = _entries(text)

    assert [session for session, _ in entries] == [_RECEIVER, _SECOND, _THIRD], text
    assert entries[0][1] == datetime(2026, 12, 10, 15, 30, tzinfo=UTC)
    now = datetime.now(UTC)
    assert all(abs((now - when).total_seconds()) < 600 for _, when in entries[1:])
    kept = [line for line in text.splitlines() if not line.startswith("reclaimed by ")]
    assert "\n".join(kept).rstrip("\n") == claim.stub.rstrip("\n")
    rule = re.search(r"`(Running: [^`]+)`", _template())
    assert rule, "the template states no form for a note whose successor already runs"
    running = [line for line in text.splitlines() if line.startswith("Running: ")]
    assert running[0].rstrip(".").endswith(rule[1].rsplit("; ", 1)[-1]), running


@pytest.mark.parametrize("shell_name", ["sh", "zsh"])
def test_a_quotation_mark_in_the_path_or_the_name_is_written_as_the_stub_form_says(
    tmp_path: Path, shell_name: str
) -> None:
    """Review row 7: a `'` in a value between `'` quotes ends the quote, and the command fails
    with a syntax error before it writes. Written as the stub form says, a path and a name
    that hold both quotation marks and a `$` claim, refuse a second claim, make a reclaim print
    the files changed a moment ago and add nothing, then reclaim once they are 40 minutes old,
    and the stub and its line carry them as they are."""
    shell = _shell(shell_name)
    assert f"`{_ESCAPED_QUOTE}`" in _template(), (
        "the template does not say how to write a ' that stands between ' quotes"
    )
    base = tmp_path / 'it\'s "here" $HOME'
    try:
        base.mkdir()
    except OSError:
        pytest.skip("this system refuses a quotation mark in a folder name")
    root = _project(base)
    name = 'the team\'s "rx" $HOME'
    claim = _claim(root / _FOLDER, name)
    stub = root / _FOLDER / Path(claim.path).name

    first = _run(shell, claim.command, root)

    assert first.returncode == 0, first.stderr
    assert stub.read_text(encoding="utf-8") == claim.stub
    assert f"Running: {name} ({_RECEIVER})" in claim.stub and claim.path in claim.stub
    assert _run(shell, claim.command, root).returncode != 0
    assert stub.read_text(encoding="utf-8") == claim.stub
    scoped = root / _SCOPE[0] / "a.py"
    _write(root, f"{_SCOPE[0]}/a.py", "x = 1\n")
    held = _run(shell, claim.reclaim, root)
    assert held.returncode != 0 and str(stub) in held.stdout.splitlines(), held
    assert str(scoped) in held.stdout.splitlines(), held
    assert stub.read_text(encoding="utf-8") == claim.stub
    _aged((stub, root / _FIRST, scoped))
    assert _run(shell, claim.reclaim, root).returncode == 0
    last = stub.read_text(encoding="utf-8").splitlines()[-1]
    assert last.startswith(f"reclaimed by {name} ({_RECEIVER}) at "), last


@pytest.mark.parametrize("shell_name", ["sh", "bash", "zsh"])
def test_the_reclaim_adds_its_line_only_when_no_file_of_the_task_changed_in_30_minutes(
    tmp_path: Path, shell_name: str
) -> None:
    """handoff-successor-claim#AC-09's 30 minutes, and review rows 5, 14 and 16: the command
    RECLAIM prints looks at the stub, the note received and each path its Scope names, and in
    the same run adds its line only when none of them changed in the last 30 minutes. A
    session that lost a race, or waited at a prompt while another took the task, finds the
    stub changed a minute ago: the command prints that file and adds nothing. A file changed
    20 minutes ago stops it too. When all changed 40 minutes ago it adds the line and prints
    nothing, though one path the Scope names is not there yet."""
    shell = _shell(shell_name)
    root = _project(tmp_path)
    folder = root / _FOLDER
    claim = _claim(folder)
    stub = folder / Path(claim.path).name
    stub.write_text(claim.stub, encoding="utf-8")
    scoped = root / _SCOPE[0] / "a.py"
    _write(root, f"{_SCOPE[0]}/a.py", "x = 1\n")
    assert not (root / _SCOPE[1]).exists()
    watched = (stub, root / _FIRST, scoped)

    for ago in (1, 20):
        for path in watched:
            _aged(watched, path, ago)
            done = _run(shell, claim.reclaim, root)
            assert stub.read_text(encoding="utf-8") == claim.stub, (
                f"the reclaim added its line though {path} changed {ago} minute(s) ago"
            )
            assert done.returncode != 0, done
            assert done.stdout.splitlines() == [str(path)], done
    # Its stop ends only the command, never the shell a person or a session pasted it into.
    after = _run(shell, f"{claim.reclaim}; echo the shell goes on", root)
    assert after.stdout.splitlines()[-1:] == ["the shell goes on"], after

    _aged(watched)
    done = _run(shell, claim.reclaim, root)

    assert (done.returncode, done.stdout, done.stderr) == (0, "", ""), done
    added = stub.read_text(encoding="utf-8").removeprefix(claim.stub)
    assert added.startswith(f"\nreclaimed by {_SESSION_NAME} ({_RECEIVER}) at "), added
    assert len(added.splitlines()) == 2, added


@pytest.mark.parametrize("shell_name", ["sh", "bash", "zsh"])
def test_the_reclaim_stops_and_writes_nothing_when_there_is_no_stub_at_its_path(
    tmp_path: Path, shell_name: str
) -> None:
    """RECLAIM's first stop: a stub path that names no file, as a mistyped path or a stub not
    yet written gives. An append would create the file there and call the task this session's
    with no claim behind it, so the command says so, exits 2 and writes nothing."""
    shell = _shell(shell_name)
    root = _project(tmp_path)
    claim = _claim(root / _FOLDER)
    stub = root / _FOLDER / Path(claim.path).name
    assert not stub.exists()
    _aged((root / _FIRST,))

    done = _run(shell, claim.reclaim, root)

    assert done.returncode == 2, done
    assert "no stub at that path" in done.stderr, done
    assert done.stdout == "", done
    assert not stub.exists(), "the reclaim created a stub where there was none"


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="a folder of mode 000 decides the case: POSIX only, and root reads it anyway",
)
@pytest.mark.parametrize("shell_name", ["sh", "bash", "zsh"])
def test_the_reclaim_stops_and_adds_nothing_when_it_cannot_look_into_a_scope_folder(
    tmp_path: Path, shell_name: str
) -> None:
    """RECLAIM's second stop: a folder the Scope names holds a subfolder this user may not
    list, with a file changed a moment ago below it. Every file the command can see last
    changed 40 minutes ago, so a look that took an incomplete answer for "nothing changed"
    would add its line over a holder that is still working. The command says the look
    failed, exits 2 and leaves the stub as it was."""
    shell = _shell(shell_name)
    root = _project(tmp_path)
    claim = _claim(root / _FOLDER)
    stub = root / _FOLDER / Path(claim.path).name
    stub.write_text(claim.stub, encoding="utf-8")
    scoped = root / _SCOPE[0] / "a.py"
    _write(root, f"{_SCOPE[0]}/a.py", "x = 1\n")
    _aged((stub, root / _FIRST, scoped))
    locked = root / _SCOPE[0] / "locked"
    _write(root, f"{_SCOPE[0]}/locked/fresh.py", "y = 2\n")
    locked.chmod(0)
    try:
        with pytest.raises(PermissionError):
            os.listdir(locked)
        done = _run(shell, claim.reclaim, root)
    finally:
        locked.chmod(0o755)

    assert done.returncode == 2, done
    assert "the look failed" in done.stderr, done
    assert done.stdout == "", done
    assert stub.read_text(encoding="utf-8") == claim.stub
