"""The usage ledger (`lemmi_ai_kit.usage_ledger`): where it lives, when git lets it be written,
the OS lock, append-only records where the newest measured one wins, the slug rule, and the
lesson records (key, slug, written and derived entities).

WHAT KEEPS IT HONEST. Every test drives the real functions against real temporary folders and
the real `git`; the process cases (kit-usage-analytics#TC-54 to kit-usage-analytics#TC-56) start real interpreters that take the real OS
lock, and each carries a guard that fails the case when it did not test what it names (two
writers that never overlapped, a helper that never held the lock). Every refusal has a control
beside it that writes. Git's global and system config are replaced by the test's own, so a
developer's settings (an excludes file, hooks) cannot reach a run. Session ids, slugs and
registry rows are synthetic.
"""

from __future__ import annotations

import contextlib
import dataclasses
import errno
import functools
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import FrameType, ModuleType
from typing import NoReturn, cast

import pytest
from test_kit_project import (
    linked_worktree,
    refuse,
    specs_team_layout,
    team_layout,
)
from test_spec_check import _link_to  # pyright: ignore[reportPrivateUsage]

from lemmi_ai_kit import (
    __version__,
    checks,
    scaffold,
    usage_commands,
    usage_ledger,
    usage_sweep,
)
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import (
    Manifest,
    ManifestError,
    load_manifest,
    registry_from_data,
)
from lemmi_ai_kit.usage_ledger import (
    LEDGER_RELATIVE_PATH,
    LESSON_FIELDS,
    LOCK_TIMEOUT_SECONDS,
    NONE_DERIVED,
    RECORD_VERSION,
    SESSION_FIELDS,
    UNATTRIBUTED,
    AppendStatus,
    IgnoreVerdict,
    LedgerRead,
    LedgerRecord,
    RecordError,
    append_records,
    check_ignore,
    entry_key,
    ledger_path,
    lesson_entities,
    lesson_record,
    lesson_slug,
    lock_path,
    newest_session_records,
    parse_learning_entries,
    parse_ledger,
    read_ledger,
    record_problem,
    session_record,
    sessions_with_measured_record,
    slug_is_valid,
)
from lemmi_ai_kit.usage_team import kit_usage_path
from lemmi_ai_kit.workspace import kit_project

_POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32",
    reason="the case takes the lock with fcntl.flock and kills with SIGKILL, both POSIX only",
)

# Each platform's probe is defined beside its own import, so the import is bound where it is used.
if sys.platform == "win32":

    def _lock_is_free(path: Path) -> bool:
        raise NotImplementedError(f"{path}: the probe is POSIX only")

else:
    import fcntl

    def _lock_is_free(path: Path) -> bool:
        """Can this process take `path`'s lock right now? It lets go again at once."""
        fd = os.open(path, os.O_RDONLY)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            fcntl.flock(fd, fcntl.LOCK_UN)
            return True
        finally:
            os.close(fd)


_FIFOS = pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFOs are POSIX only")


class _StillWaitingError(Exception):
    """A call that went on past its time: not an `OSError` (as `TimeoutError` is), so no
    `except OSError` in the code under test swallows it."""


@contextlib.contextmanager
def _within(seconds: int) -> Generator[None]:
    """Fail the block that runs longer than `seconds`, never hang: opening a FIFO for reading
    waits for a writer for ever. Process state only, a signal handler restored after; POSIX."""

    def late(signum: int, frame: FrameType | None) -> None:
        raise _StillWaitingError(f"still waiting after {seconds} s (signal {signum})")

    previous = signal.signal(signal.SIGALRM, late)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


# --- fixtures ---------------------------------------------------------------------------------


def _write(path: Path, text: str) -> Path:
    """LF bytes, so the file is what the test wrote and not what the platform translated."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


@pytest.fixture(scope="module", autouse=True)
def _git_home(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """Point every git call, the child processes' too, at a global config of the test's own with
    an empty excludes file and no system config, as tests/test_landing_gate.py does: a
    developer's global ignore file could otherwise ignore `.ai/` and turn `trackable` green."""
    home = tmp_path_factory.mktemp("git-home")
    hooks = home / "no-hooks"
    hooks.mkdir()
    excludes = _write(home / "no-excludes", "")
    config = _write(
        home / "gitconfig",
        f"[core]\n\texcludesFile = {excludes.as_posix()}\n"
        f"\thooksPath = {hooks.as_posix()}\n"
        "[user]\n\tname = Ledger Test\n\temail = ledger@example.invalid\n"
        "[init]\n\tdefaultBranch = main\n",
    )
    with pytest.MonkeyPatch.context() as patch:
        # Process state the code reads: git's config locations.
        patch.setenv("GIT_CONFIG_GLOBAL", str(config))
        patch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        yield home


def _repo(folder: Path, *, ignores_usage: bool) -> Path:
    """A real git repository at `folder`, with `.ai/usage/` in its `.gitignore` or not."""
    done = subprocess.run(
        ["git", "init", "-q", str(folder)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    if ignores_usage:
        _write(folder / ".gitignore", ".ai/usage/\n")
    return folder


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


_SESSION_A = "aaaaaaaa-1111-4aaa-8aaa-aaaaaaaaaaaa"
_SESSION_B = "bbbbbbbb-2222-4bbb-8bbb-bbbbbbbbbbbb"
_AT = "2026-12-11T09:30:00Z"


def _session(
    session: str = _SESSION_A,
    *,
    slug: str = "sample-task",
    measured: bool = True,
    counts: Mapping[str, object] | None = None,
) -> LedgerRecord:
    return session_record(
        session=session,
        slug=slug,
        event="close",
        date="2026-12-11",
        at=_AT,
        measured=measured,
        kit="0.0.0-test",
        cc=["9.9.9"],
        counts={} if counts is None else counts,
        not_counted={"unknownShapes": 0},
    )


def _lines(*records: Mapping[str, object]) -> str:
    return "".join(json.dumps(record) + "\n" for record in records)


def _ledger(folder: Path, text: str) -> Path:
    return _write(ledger_path(folder), text)


def _returning(
    *records: LedgerRecord,
) -> tuple[list[LedgerRead], Callable[[LedgerRead], Sequence[LedgerRecord]]]:
    """A `decide` that returns `records`, and the list of every read it was handed."""
    seen: list[LedgerRead] = []

    def decide(read: LedgerRead) -> Sequence[LedgerRecord]:
        seen.append(read)
        return list(records)

    return seen, decide


# --- path ---------------------------------------------------------------------------------------


def test_the_ledger_lives_at_ai_usage_ledger_jsonl(tmp_path: Path) -> None:
    assert LEDGER_RELATIVE_PATH == ".ai/usage/ledger.jsonl"
    assert ledger_path(tmp_path) == tmp_path / ".ai" / "usage" / "ledger.jsonl"
    assert lock_path(tmp_path) == tmp_path / ".ai" / "usage" / "ledger.jsonl.lock"
    assert RECORD_VERSION == 1


# --- the ignore check: four answers, and what append does with each ---------------------------


def test_a_repository_that_ignores_ai_usage_is_ignored_and_is_written(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)

    check = check_ignore(folder)
    outcome = append_records(folder, _returning(_session())[1])

    assert check.verdict is IgnoreVerdict.IGNORED
    assert check.allows_write
    assert outcome.status is AppendStatus.WRITTEN, outcome
    assert outcome.written == 1
    assert len(read_ledger(folder).records) == 1


def test_a_repository_that_would_track_the_ledger_is_refused_and_no_usage_folder_is_made(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=False)
    seen, decide = _returning(_session())

    check = check_ignore(folder)
    outcome = append_records(folder, decide)

    assert check.verdict is IgnoreVerdict.TRACKABLE
    assert outcome.status is AppendStatus.REFUSED_TRACKABLE, outcome
    assert outcome.written == 0
    assert not (folder / ".ai").exists()  # not even the folder: the verdict comes first
    assert seen == []
    # The reason names the line to add and the file to add it to (kit-usage-analytics#UC-02 E5).
    assert "'.ai/usage/'" in outcome.reason
    assert str(folder / ".gitignore") in outcome.reason


def test_the_refusal_names_the_ignore_file_the_scaffold_places_and_the_line_for_any_other_project(
    tmp_path: Path,
) -> None:
    """usage-folder-self-ignore#T-3: each identifier a user acts on, and no phrase."""
    folder = _repo(tmp_path / "repo", ignores_usage=False)

    check = check_ignore(folder)

    assert check.verdict is IgnoreVerdict.TRACKABLE, check
    assert ".ai/usage/.gitignore" in check.detail  # the file the kit's scaffold places
    assert "--force" in check.detail  # the run that replaces a project's own copy
    # --force also replaces the other edited managed files: the run that lists them first.
    assert "--dry-run" in check.detail
    assert "'.ai/usage/'" in check.detail  # the line, for a project not scaffolded
    assert str(folder / ".gitignore") in check.detail  # and the file it goes in


def test_an_own_usage_ignore_file_that_misses_the_lock_is_fixed_by_the_scaffold_with_force(
    tmp_path: Path,
) -> None:
    """Review 1's M1: a project's own `.ai/usage/.gitignore` that ignores the ledger but not its
    lock is refused, and the refusal's scaffold route names `--force`, because a default scaffold
    run keeps a copy the project already has and only `force` replaces it."""
    folder = _repo(tmp_path / "repo", ignores_usage=False)
    own = _write(folder / ".ai" / "usage" / ".gitignore", "ledger.jsonl\n")

    check = check_ignore(folder)

    assert check.verdict is IgnoreVerdict.TRACKABLE, check
    assert usage_ledger.LOCK_RELATIVE_PATH in check.detail
    assert "--force" in check.detail
    # A default scaffold run keeps the project's copy, so the refusal stands.
    scaffold.scaffold(folder, load_manifest())
    assert own.read_text(encoding="utf-8") == "ledger.jsonl\n"
    assert check_ignore(folder).verdict is IgnoreVerdict.TRACKABLE
    # The run the refusal names replaces it, and git then ignores the ledger and its lock.
    scaffold.scaffold(folder, load_manifest(), force=True)
    assert check_ignore(folder).verdict is IgnoreVerdict.IGNORED


def test_a_scaffolded_repository_with_no_root_ignore_file_ignores_the_ledger_and_its_lock(
    tmp_path: Path,
) -> None:
    """usage-folder-self-ignore#T-2: the scaffold's own `.ai/usage/.gitignore` is what lets the
    ledger write, end to end, where the root has no ignore file at all."""
    folder = _repo(tmp_path / "repo", ignores_usage=False)
    # The positive precondition: the same repository, before the scaffold, would track both.
    assert check_ignore(folder).verdict is IgnoreVerdict.TRACKABLE

    scaffold.scaffold(folder, load_manifest())
    check = check_ignore(folder)

    # The scaffold wrote no root ignore file.
    assert not (folder / ".gitignore").exists()
    assert check.verdict is IgnoreVerdict.IGNORED, check
    for relative in (LEDGER_RELATIVE_PATH, usage_ledger.LOCK_RELATIVE_PATH):
        ignored = _git(folder, "check-ignore", "-q", "--", relative)
        assert ignored.returncode == 0, (relative, ignored.stderr)
    assert append_records(folder, _returning(_session())[1]).written == 1
    # The ledger and its lock now exist, and git sees only the folder's own rule there.
    status = _git(folder, "status", "--porcelain", "-uall", "--", ".ai/usage")
    assert status.stdout.splitlines() == ["?? .ai/usage/.gitignore"], status.stdout


def test_a_folder_with_no_git_in_it_or_above_passes(tmp_path: Path) -> None:
    folder = tmp_path / "plain"
    folder.mkdir()
    # Guard: the base folder could sit inside a repository, which would make this another case.
    assert _git(folder, "rev-parse", "--git-dir").returncode != 0

    check = check_ignore(folder)
    outcome = append_records(folder, _returning(_session())[1])

    assert check.verdict is IgnoreVerdict.NO_GIT, check
    assert outcome.status is AppendStatus.WRITTEN, outcome


def test_a_git_file_holding_garbage_is_unknown_naming_git_exit_128(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "broken"
    _write(folder / ".git", "this is not a gitdir line\n")

    check = check_ignore(folder)
    outcome = append_records(folder, _returning(_session())[1])

    assert check.verdict is IgnoreVerdict.UNKNOWN
    assert check.detail.startswith("git exited 128"), check.detail
    assert outcome.status is AppendStatus.REFUSED_UNKNOWN_IGNORE, outcome
    assert "git exited 128" in outcome.reason
    assert not (folder / ".ai").exists()


def test_git_not_found_is_unknown_and_reads_unlike_an_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    assert (
        check_ignore(folder).verdict is IgnoreVerdict.IGNORED
    )  # the control, with git
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    # Simulates a missing tool: no `git` on PATH.
    monkeypatch.setenv("PATH", str(empty))

    check = check_ignore(folder)
    outcome = append_records(folder, _returning(_session())[1])

    assert check.verdict is IgnoreVerdict.UNKNOWN
    assert check.detail == "git was not found"
    assert "exited" not in check.detail
    assert outcome.status is AppendStatus.REFUSED_UNKNOWN_IGNORE, outcome
    assert "git was not found" in outcome.reason
    assert not (folder / ".ai").exists()


def test_dubious_ownership_is_unknown_naming_git_exit_128(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    assert check_ignore(folder).verdict is IgnoreVerdict.IGNORED  # the control
    # Git's own switch for a repository owned by someone else (process state git reads).
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")

    check = check_ignore(folder)
    outcome = append_records(folder, _returning(_session())[1])

    assert check.verdict is IgnoreVerdict.UNKNOWN
    assert check.detail.startswith("git exited 128"), check.detail
    assert outcome.status is AppendStatus.REFUSED_UNKNOWN_IGNORE
    assert not (folder / ".ai").exists()


def test_a_git_call_waits_at_most_three_seconds() -> None:
    """kit-usage-analytics#NFR-01 (R21): a git that hangs must not hold a task's close for long; each git call of the
    ignore check gives up within 3 seconds."""
    assert 0 < usage_ledger.GIT_TIMEOUT_SECONDS <= 3.0


def test_a_subfolder_of_a_repository_that_would_track_the_ledger_is_refused(
    tmp_path: Path,
) -> None:
    """kit-usage-analytics#NFR-02 (a), "or above": the `.git` sits one folder up from the folder the ledger lives in."""
    repo = _repo(tmp_path / "repo", ignores_usage=False)
    folder = repo / "sub"
    folder.mkdir()
    # Guard: no `.git` in the folder itself, so only the walk up can find the repository.
    assert not (folder / ".git").exists()

    check = check_ignore(folder)
    outcome = append_records(folder, _returning(_session())[1])

    assert check.verdict is IgnoreVerdict.TRACKABLE, check
    assert outcome.status is AppendStatus.REFUSED_TRACKABLE, outcome
    assert not (folder / ".ai").exists()
    # The control, and the advice in the reason: the line in the folder's own `.gitignore` works.
    assert str(folder / ".gitignore") in outcome.reason
    _write(folder / ".gitignore", ".ai/usage/\n")
    assert append_records(folder, _returning(_session())[1]).written == 1


def test_a_rule_that_ignores_the_ledger_but_not_its_lock_is_refused_naming_the_lock(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=False)
    _write(
        folder / ".gitignore", "*.jsonl\n"
    )  # covers ledger.jsonl, not ledger.jsonl.lock
    # Guard: git agrees the ledger alone is ignored, so only the lock can make this refusal.
    assert (
        _git(folder, "check-ignore", "-q", "--", LEDGER_RELATIVE_PATH).returncode == 0
    )
    seen, decide = _returning(_session())

    check = check_ignore(folder)
    outcome = append_records(folder, decide)

    assert check.verdict is IgnoreVerdict.TRACKABLE, check
    assert ".ai/usage/ledger.jsonl.lock" in check.detail
    assert outcome.status is AppendStatus.REFUSED_TRACKABLE, outcome
    assert ".ai/usage/ledger.jsonl.lock" in outcome.reason
    assert seen == []
    assert not (folder / ".ai").exists()  # no usage folder, so no lock file either
    # The control: a rule for both paths lets the same append through.
    _write(folder / ".gitignore", "*.jsonl\n*.lock\n")
    assert append_records(folder, decide).status is AppendStatus.WRITTEN


def test_a_path_git_already_tracks_is_told_to_untrack_not_to_add_the_line_it_has(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, _lines(_session()))
    # Tracks the file although the ignore line is there: an ignore line never untracks a file.
    assert _git(folder, "add", "-f", "--", LEDGER_RELATIVE_PATH).returncode == 0
    before = _sha(path)
    seen, decide = _returning(_session(_SESSION_B))

    check = check_ignore(folder)
    outcome = append_records(folder, decide)

    assert check.verdict is IgnoreVerdict.TRACKABLE, check
    assert f"git rm --cached {LEDGER_RELATIVE_PATH}" in check.detail
    assert "add the line" not in check.detail
    # Nor the scaffold's file: a scaffold run cannot untrack it either.
    assert ".ai/usage/.gitignore" not in check.detail
    assert outcome.status is AppendStatus.REFUSED_TRACKABLE, outcome
    assert "git rm --cached" in outcome.reason
    assert seen == []
    assert _sha(path) == before
    # The control: once the file is out of the index the same folder is ignored and written.
    assert (
        _git(folder, "rm", "--cached", "-q", "--", LEDGER_RELATIVE_PATH).returncode == 0
    )
    assert append_records(folder, decide).status is AppendStatus.WRITTEN


# --- malformed lines stop appends ---------------------------------------------------------------


def test_a_malformed_line_refuses_the_append_and_leaves_the_file_unchanged(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    good = _session()
    path = _ledger(folder, _lines(good) + "this is not json\n" + _lines(good))
    before = _sha(path)
    seen, decide = _returning(_session(_SESSION_B))

    outcome = append_records(folder, decide)

    assert outcome.status is AppendStatus.REFUSED_MALFORMED, outcome
    assert outcome.malformed_line == 2
    assert outcome.written == 0
    assert str(path) in outcome.reason
    assert "line 2" in outcome.reason
    assert _sha(path) == before
    assert seen == []  # decide is never asked
    # The control: the same ledger without the bad line takes the append.
    _ledger(folder, _lines(good, good))
    assert append_records(folder, decide).status is AppendStatus.WRITTEN


@pytest.mark.parametrize(
    "torn",
    [
        '{"v": 1, "type": "sess',  # cut mid-record: what a crash mid-write leaves
        json.dumps(_session()),  # a whole object whose newline never landed
    ],
    ids=["cut-mid-record", "whole-object-no-newline"],
)
def test_a_last_line_without_its_newline_refuses_the_append(
    tmp_path: Path, torn: str
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, _lines(_session(), _session()) + torn)
    before = _sha(path)

    outcome = append_records(folder, _returning(_session(_SESSION_B))[1])

    assert outcome.status is AppendStatus.REFUSED_MALFORMED, outcome
    assert outcome.malformed_line == 3
    assert "line 3" in outcome.reason
    assert _sha(path) == before  # never truncated, never appended to


def test_the_reader_skips_and_counts_what_it_cannot_use(tmp_path: Path) -> None:
    good = _session()
    newer_version = {**good, "v": 2}
    true_version = {**good, "v": True}  # JSON true is not the number 1
    extra_key = {**good, "message": "a sentence someone typed"}
    no_type = {key: value for key, value in good.items() if key != "type"}
    text = (
        _lines(good)
        + json.dumps(good)
        + "\r\n"  # CRLF still parses: JSON allows the trailing CR
        + "[1, 2]\n"  # JSON, but not one object
        + "\n"  # an empty line
        + _lines(newer_version, true_version, extra_key, no_type)
        + json.dumps({**good, "kit": "a b"}, ensure_ascii=False)
        + "\n"
    )
    _ledger(tmp_path, text)

    read = read_ledger(tmp_path)

    assert read.exists
    assert read.malformed_lines == (3,)  # line 4 is empty: skipped, not malformed
    assert read.unknown_version == 2
    # Line 9 holds a U+2028 in `kit`, which is no name, so it is a third unknown shape. Lines
    # split on LF only: a split there would have made two more malformed lines.
    assert read.unknown_shape == 3
    assert len(read.records) == 2
    assert read_ledger(tmp_path / "nowhere").exists is False


_BOM = chr(0xFEFF)


@pytest.mark.parametrize(
    "layout",
    ["trailing-blank-line", "blank-between-records", "whitespace-only-line"],
)
def test_a_blank_line_is_neither_a_record_nor_malformed_and_does_not_stop_appends(
    tmp_path: Path, layout: str
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    one, two = _lines(_session()), _lines(_session(_SESSION_B))
    text = {
        "trailing-blank-line": one + two + "\n",
        "blank-between-records": one + "\n" + two,
        "whitespace-only-line": one + " \t\r\n" + two,
    }[layout]
    _ledger(folder, text)

    read = read_ledger(folder)
    outcome = append_records(folder, _returning(_session(slug="other-task"))[1])

    assert read.malformed_lines == ()
    assert len(read.records) == 2  # the blank line is no record
    assert (read.unknown_version, read.unknown_shape) == (0, 0)
    assert outcome.status is AppendStatus.WRITTEN, outcome
    assert len(read_ledger(folder).records) == 3


def test_a_blank_line_keeps_the_line_numbers_of_the_malformed_lines_after_it(
    tmp_path: Path,
) -> None:
    _ledger(tmp_path, _lines(_session()) + "\n" + "not json\n" + _lines(_session()))

    assert read_ledger(tmp_path).malformed_lines == (3,)


# JSON's whitespace is a space, a tab, a carriage return and a line feed: a form feed (0x0c) and a
# vertical tab (0x0b) are not, though `bytes.strip()` strips them, so a line of one is not blank.
@pytest.mark.parametrize(
    "tail",
    [b"\x0c", b"\x0b", b" \x0c ", b"\t\x0b\r"],
    ids=[
        "form-feed",
        "vertical-tab",
        "form-feed-in-spaces",
        "vertical-tab-in-tab-and-cr",
    ],
)
def test_a_torn_last_line_of_a_form_feed_or_vertical_tab_is_malformed_and_stops_appends(
    tmp_path: Path, tail: bytes
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = ledger_path(folder)
    path.parent.mkdir(parents=True)
    path.write_bytes(_lines(_session()).encode() + tail)
    before = _sha(path)

    read = read_ledger(folder)
    outcome = append_records(folder, _returning(_session(_SESSION_B))[1])

    assert read.malformed_lines == (2,)
    assert outcome.status is AppendStatus.REFUSED_MALFORMED, outcome
    assert outcome.malformed_line == 2
    assert _sha(path) == before  # never truncated, never appended to


@pytest.mark.parametrize(
    "tail", [b"   ", b" \t\r", b"\t"], ids=["spaces", "space-tab-cr", "tab"]
)
def test_a_torn_last_line_of_only_spaces_tabs_and_carriage_returns_is_skipped(
    tmp_path: Path, tail: bytes
) -> None:
    """The control of the test above: JSON's own whitespace is still a blank line."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = ledger_path(folder)
    path.parent.mkdir(parents=True)
    path.write_bytes(_lines(_session()).encode() + tail)

    read = read_ledger(folder)
    outcome = append_records(folder, _returning(_session(_SESSION_B))[1])

    assert read.malformed_lines == ()
    assert len(read.records) == 1
    assert outcome.status is AppendStatus.WRITTEN, outcome
    assert len(read_ledger(folder).records) == 2


@pytest.mark.parametrize(
    ("blank", "malformed"),
    [(b"\x0c", (2,)), (b"\x0b", (2,)), (b"  ", ()), (b"", ())],
    ids=["form-feed", "vertical-tab", "spaces", "empty"],
)
def test_a_form_feed_or_vertical_tab_line_between_records_is_malformed_not_blank(
    blank: bytes, malformed: tuple[int, ...]
) -> None:
    one = _lines(_session()).encode()

    read = parse_ledger(one + blank + b"\n" + one)

    assert read.malformed_lines == malformed
    assert len(read.records) == 2


@pytest.mark.parametrize(
    "tail",
    ['{"v": 1, "type": "sess', json.dumps(_session())],
    ids=["cut-mid-record", "whole-object-no-newline"],
)
def test_a_torn_last_line_is_still_malformed_after_a_blank_line(
    tmp_path: Path, tail: str
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    _ledger(folder, _lines(_session()) + "\n" + tail)

    read = read_ledger(folder)
    outcome = append_records(folder, _returning(_session(_SESSION_B))[1])

    assert read.malformed_lines == (3,)
    assert outcome.status is AppendStatus.REFUSED_MALFORMED, outcome


def test_one_leading_bom_is_ignored_in_the_ledger_and_in_the_buffer(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    _ledger(folder, _BOM + _lines(_session()))
    entry = _entry(_HEADING, _NEUTRAL)

    read = read_ledger(folder)
    outcome = append_records(folder, _returning(_session(_SESSION_B))[1])
    # The buffer's first line is a `## ` heading, which a BOM in front would hide.
    from_buffer = parse_learning_entries(_BOM + "## Common Pitfalls\n\n" + entry)

    assert read.malformed_lines == ()
    assert len(read.records) == 1
    assert outcome.status is AppendStatus.WRITTEN, outcome
    assert [e.heading for e in from_buffer] == [_HEADING]
    # Only one is ignored: a second BOM is part of the first line, which is then no record.
    _ledger(folder, _BOM + _BOM + _lines(_session()))
    assert read_ledger(folder).malformed_lines == (1,)


# --- append-only versions: the newest measured record wins --------------------------------------


def test_the_newest_measured_record_wins_and_the_file_keeps_every_version(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = ledger_path(folder)
    steps = [
        _session(counts={"n": 1}),
        _session(
            counts={"n": 2}
        ),  # a later close measures the session again: supersedes
        _session(measured=False),  # its transcript was gone: never supersedes
        _session(
            slug="other-task", counts={"n": 9}
        ),  # the same session served a second task
        _session(_SESSION_B, measured=False),  # named, never measured
    ]
    sizes: list[bytes] = []
    for record in steps:
        outcome = append_records(folder, _returning(record)[1])
        assert outcome.status is AppendStatus.WRITTEN, outcome
        data = path.read_bytes()
        assert all(data.startswith(earlier) for earlier in sizes)  # append-only
        sizes.append(data)

    read = read_ledger(folder)
    rows = newest_session_records(read.records)

    assert len(read.records) == len(steps)  # every version stays in the file
    assert set(rows) == {(_SESSION_A, "sample-task"), (_SESSION_A, "other-task")}
    assert rows[(_SESSION_A, "sample-task")]["counts"] == {"n": 2}
    assert rows[(_SESSION_A, "other-task")]["counts"] == {"n": 9}
    assert sessions_with_measured_record(read.records) == {_SESSION_A}


def test_a_measured_record_after_an_unmeasured_one_is_the_row(tmp_path: Path) -> None:
    records = [_session(measured=False), _session(counts={"n": 3})]

    rows = newest_session_records(records)

    assert rows == {(_SESSION_A, "sample-task"): records[1]}


_NOT_ROOT = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="file modes decide the case: POSIX only, and root ignores them",
)


@_NOT_ROOT
def test_a_ledger_nobody_may_write_is_refused_as_io_and_left_unchanged(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, _lines(_session()))
    before = _sha(path)
    path.chmod(0o444)
    try:
        outcome = append_records(folder, _returning(_session(_SESSION_B))[1])
    finally:
        path.chmod(0o644)

    assert outcome.status is AppendStatus.REFUSED_IO, outcome
    assert str(path) in outcome.reason
    assert _sha(path) == before
    assert append_records(folder, _returning(_session(_SESSION_B))[1]).written == 1


@_NOT_ROOT
def test_a_lock_file_nobody_may_write_still_serves_as_the_lock(tmp_path: Path) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    lock = _write(lock_path(folder), "")
    lock.chmod(0o444)
    try:
        outcome = append_records(folder, _returning(_session())[1])
    finally:
        lock.chmod(0o644)

    assert outcome.status is AppendStatus.WRITTEN, outcome


# --- the slug rule ------------------------------------------------------------------------------

_FORTY = f"{'a' * 19}-{'b' * 20}"
_SLUG_TABLE: tuple[tuple[str, bool], ...] = (
    ("ab-cd", True),
    ("a1-b2-c3-d4-e5", True),
    (_FORTY, True),
    ("zzsent", False),
    ("zzsent-a-b-c-d-e", False),  # six words
    (f"{_FORTY}b", False),  # 41 characters
    ("Zzsent-Upper", False),
    ("zzsent_under", False),
)


@pytest.mark.parametrize(("slug", "valid"), _SLUG_TABLE)
def test_the_slug_rule_accepts_and_refuses_the_rows_of_tc_53(
    slug: str, valid: bool
) -> None:
    assert len(_FORTY) == 40
    assert slug_is_valid(slug) is valid


# A valid v3 hand-off, as tests/test_handoff_ledger.py builds one, with its `Task:` value swapped.
_HANDOFF_SECTIONS = """## Scope
The one slice. Not the rest.

## Durable anchors
- branch `feature/thing`

## Preconditions
- `git status --short` -> clean tree

## Verification
- `pytest -q` -> 0 failed

## Status
in-progress. The second half is not done.

## Continue
Paste into a new session: `Read the note and follow it.`
Next step: one sentence.

## Orchestrator summary
Done: one thing. Open: one thing.
"""
_WRITER = "11111111-2222-4333-8444-555555555555"


def _handoff(task: str) -> str:
    header = (
        f"Task: {task}\n"
        f"Sessions: {_WRITER}\n"
        f"Written: 2026-11-10 14:05 by {_WRITER}\n"
        "Lessons: none\n"
        "Delegation: none, because judgment is the work\n"
        "Safe to close: no - pytest still running\n"
    )
    return f"<!-- handoff-contract: v3 -->\n# Hand-off: a task\n\n{header}\n{_HANDOFF_SECTIONS}"


def _lint_accepts_task(value: str) -> bool:
    findings = checks.lint_handoff(_handoff(value), "h.md")
    return not any("'Task:'" in finding.message for finding in findings)


_COMPARED = (
    *(slug for slug, _ in _SLUG_TABLE),
    "a-b",
    "1-2-3",
    "ab--cd",
    "-ab-cd",
    "ab-cd-",
    "ab-cd-ef-gh-ij",
    "ab-cd-ef-gh-ij-kl",
    "ab.cd",
    "ab cd",
    "abé-cd",
    "ab-c١",  # an Arabic-Indic digit: `\d` would take it, the rule must not
)


def test_the_slug_rule_gives_the_hand_off_lint_verdict_on_every_row() -> None:
    assert _lint_accepts_task("example-task")  # the control: the note itself passes
    assert not _lint_accepts_task("Example")  # and the lint judges the Task line

    differing = [
        value
        for value in _COMPARED
        if slug_is_valid(value) != _lint_accepts_task(value)
    ]

    assert differing == []
    assert {slug_is_valid(value) for value in _COMPARED} == {True, False}


# --- lesson keys (kit-usage-analytics#TC-44) ------------------------------------------------------------------------

# Heading words use only letters outside a-f, so none can appear inside a hex key by chance.
_HEADING_WORDS = ("quorum", "rhythm", "glyph", "lynx", "joust")
_HEADING = f"[2026-11-02] {' '.join(_HEADING_WORDS)}"


def _entry(title: str, fields: Mapping[str, str]) -> str:
    body = "".join(f"- **{name}**: {value}\n" for name, value in fields.items())
    return f"### {title}\n{body}\n"


def _buffer(*entries: str) -> str:
    return "# Project Learnings\n\n## Common Pitfalls\n\n" + "".join(entries)


_SKILL_ROWS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("plan-critic", "LAK-S001", ()),
    ("task-learnings", "LAK-S002", ()),
    ("spec-driven-dev", "LAK-S003", ()),
    ("post-task-review", "LAK-S004", ()),
    ("alpha-skill", "LAK-S005", ("old-alpha",)),
    ("orchestrate", "LAK-S006", ("conduct",)),  # names with no hyphen: ordinary words
)
_NO_ALIASES: list[str] = []
_REGISTRY = registry_from_data(
    {
        "skills": [
            {
                "name": name,
                "id": row_id,
                "aliases": list(aliases),
                "profile": "core",
                "invocation": "user",
                "summary": f"{name} summary",
            }
            for name, row_id, aliases in _SKILL_ROWS
        ],
        "commands": [
            {"name": "zz-report", "id": "LAK-C001", "aliases": _NO_ALIASES},
            {"name": "list", "id": "LAK-C002", "aliases": _NO_ALIASES},
            {"name": "lint", "id": "LAK-C003", "aliases": _NO_ALIASES},
        ],
        "retired": [
            {
                "id": "LAK-S009",
                "name": "gone-skill",
                "kind": "skill",
                "retired": "2026-01-01",
            }
        ],
    }
)
_NEUTRAL = {"Context": "zz-note", "Finding": "nothing named", "Impact": "none at all"}


def test_tc_44_the_key_is_16_hex_digits_of_date_and_heading_only() -> None:
    first, second = parse_learning_entries(
        _buffer(
            _entry(_HEADING, {**_NEUTRAL, "Finding": "one body"}),
            _entry(_HEADING, {**_NEUTRAL, "Finding": "another body, longer"}),
        )
    )
    other_date = "2026-11-03"

    key_a = lesson_record(first, _REGISTRY, set(), _AT)["key"]
    key_b = lesson_record(second, _REGISTRY, set(), _AT)["key"]
    key_c = entry_key(other_date, first.heading)

    assert isinstance(key_a, str)
    assert re.fullmatch(r"[0-9a-f]{16}", key_a)
    assert key_a == key_b  # the body is not part of the key
    assert key_a != key_c  # the date is
    assert key_a == hashlib.sha256(f"2026-11-02\n{_HEADING}".encode()).hexdigest()[:16]
    stored = json.dumps(lesson_record(first, _REGISTRY, set(), _AT))
    assert [word for word in _HEADING_WORDS if word in stored] == []


# --- lesson entities (kit-usage-analytics#TC-47) --------------------------------------------------------------------

_TC_47: tuple[tuple[str, str, Mapping[str, str], tuple[str, ...]], ...] = (
    (
        "a-two-names",
        "[2026-11-02] zz one",
        {**_NEUTRAL, "Finding": "plan-critic missed it, then task-learnings did"},
        ("LAK-S001", "LAK-S002"),
    ),
    (
        "b-home-skill",
        "[2026-11-02] zz two",
        {**_NEUTRAL, "Home": "skill:spec-driven-dev"},
        ("LAK-S003",),
    ),
    (
        "c-verify-at-path",
        "[2026-11-02] zz three",
        {**_NEUTRAL, "Verify-at": "plugins/core/skills/post-task-review/SKILL.md"},
        ("LAK-S004",),
    ),
    (
        "c-verify-at-windows-path",
        "[2026-11-02] zz three",
        {**_NEUTRAL, "Verify-at": "plugins\\core\\skills\\post-task-review\\SKILL.md"},
        ("LAK-S004",),
    ),
    (
        "d-tool",
        "[2026-11-02] zz four",
        {**_NEUTRAL, "Finding": "the Bash call timed out"},
        ("cc:Bash",),
    ),
    ("e-no-whole-word", "[2026-11-02] task-learnings-v2", _NEUTRAL, (NONE_DERIVED,)),
    (
        "f-alias",
        "[2026-11-02] zz six",
        {**_NEUTRAL, "Impact": "old-alpha needs a fix"},
        ("LAK-S005",),
    ),
    ("g-nothing", "[2026-11-02] zz seven", _NEUTRAL, (NONE_DERIVED,)),
    (
        "retired-name-and-command",
        "[2026-11-02] gone-skill",
        {**_NEUTRAL, "Context": "zz-note: ran zz-report"},
        ("LAK-S009", "LAK-C001"),
    ),
    # Rule a: a registry id as a whole token.
    (
        "rule-a-id-token",
        "[2026-11-02] zz r1",
        {**_NEUTRAL, "Finding": "the rule sits in LAK-S004 and (LAK-C001)"},
        ("LAK-S004", "LAK-C001"),
    ),
    (
        "rule-a-near-miss-id-glued-to-more",
        "[2026-11-02] zz r2",
        {**_NEUTRAL, "Finding": "LAK-S0041 and old-LAK-S004 and LAK-S004-x"},
        (NONE_DERIVED,),
    ),
    # Rule b: a name or alias with a hyphen, as a whole word, in plain prose.
    (
        "rule-b-hyphen-name-and-alias",
        "[2026-11-02] zz r3",
        {**_NEUTRAL, "Finding": "ran post-task-review, then old-alpha"},
        ("LAK-S004", "LAK-S005"),
    ),
    (
        "rule-b-near-miss-hyphen-name-glued-to-more",
        "[2026-11-02] zz r4",
        {**_NEUTRAL, "Finding": "post-task-review-v2 and not-old-alpha"},
        (NONE_DERIVED,),
    ),
    # Rule c: a name or alias with no hyphen, only in backticks or after the CLI's name.
    (
        "rule-c-backticks",
        "[2026-11-02] zz r5",
        {**_NEUTRAL, "Finding": "`lint` failed and `conduct` helped"},
        ("LAK-C003", "LAK-S006"),
    ),
    (
        "rule-c-after-the-cli-name",
        "[2026-11-02] zz r6",
        {
            **_NEUTRAL,
            "Finding": "ran lemmi_ai_kit lint learnings, then lemmi-ai-kit list",
        },
        ("LAK-C003", "LAK-C002"),
    ),
    (
        "rule-c-near-miss-plain-prose",
        "[2026-11-02] zz r7",
        {
            **_NEUTRAL,
            "Finding": "list the entries, lint them, orchestrate the rest; conduct a review",
        },
        (NONE_DERIVED,),
    ),
    (
        "rule-c-near-miss-not-the-cli-name-and-not-the-whole-word",
        "[2026-11-02] zz r8",
        {
            **_NEUTRAL,
            "Finding": "the lemmi-ai-kit-core list, python -m lemmi_ai_kit, lint it; "
            "`listing`, `lint2` and ` lint`",
        },
        (NONE_DERIVED,),
    ),
    # Rule d: a tool as `cc:<Tool>`, in backticks, or before ` tool`, ` call` or ` calls`.
    (
        "rule-d-cc-prefix",
        "[2026-11-02] zz r9",
        {**_NEUTRAL, "Finding": "see cc:Task and cc:Bash"},
        ("cc:Task", "cc:Bash"),
    ),
    (
        "rule-d-backticks",
        "[2026-11-02] zz r10",
        {**_NEUTRAL, "Finding": "`Read` came first, then `Write`"},
        ("cc:Read", "cc:Write"),
    ),
    (
        "rule-d-tool-call-and-calls",
        "[2026-11-02] zz r11",
        {**_NEUTRAL, "Finding": "the Bash tool, a Task call and two Grep calls"},
        ("cc:Bash", "cc:Task", "cc:Grep"),
    ),
    (
        "rule-d-near-miss-task-number-and-label",
        "[2026-11-02] zz r12",
        {**_NEUTRAL, "Context": "Task 5", "Finding": "Task: split it. Task-3 too"},
        (NONE_DERIVED,),
    ),
    (
        "rule-d-near-miss-sentence-starting-with-a-tool-name",
        "[2026-11-02] zz r13",
        {**_NEUTRAL, "Finding": "Write the report. Read the file. Edit it."},
        (NONE_DERIVED,),
    ),
    (
        "rule-d-near-miss-lower-case-prose",
        "[2026-11-02] zz r14",
        {**_NEUTRAL, "Finding": "read the file, then write the task"},
        (NONE_DERIVED,),
    ),
    (
        "rule-d-near-miss-lower-case-in-the-tool-forms",
        "[2026-11-02] zz r15",
        {**_NEUTRAL, "Finding": "the read tool, a write call, `bash` and cc:bash"},
        (NONE_DERIVED,),
    ),
    (
        "rule-d-near-miss-glued-to-more",
        "[2026-11-02] zz r16",
        {
            **_NEUTRAL,
            "Finding": "Bashed it, a Bash called, `Bash2`, cc:Bashful, Bash toolkit",
        },
        (NONE_DERIVED,),
    ),
    # Rule c also takes a command or skill name and one word in backticks: the name is the first.
    (
        "rule-c-backticks-name-and-one-word",
        "[2026-11-02] zz r19",
        {**_NEUTRAL, "Finding": "`lint learnings` failed, `orchestrate build` helped"},
        ("LAK-C003", "LAK-S006"),
    ),
    (
        "rule-c-near-miss-name-as-the-second-word-or-glued-in-backticks",
        "[2026-11-02] zz r20",
        {
            **_NEUTRAL,
            "Finding": "`learnings lint` and `run list` and `linter run` and `lint2 x`",
        },
        (NONE_DERIVED,),
    ),
    # Rule d also takes a tool before ` tools` and directly before `(`.
    (
        "rule-d-tools-plural-and-paren-notation",
        "[2026-11-02] zz r21",
        {**_NEUTRAL, "Finding": "the Bash tools, then `Write(` and Edit(x)"},
        ("cc:Bash", "cc:Write", "cc:Edit"),
    ),
    (
        "rule-d-near-miss-plural-verb-and-lower-case-in-the-new-forms",
        "[2026-11-02] zz r22",
        {
            **_NEUTRAL,
            "Finding": "Writes tools, Writes( and Edits(x), write( and read tools",
        },
        (NONE_DERIVED,),
    ),
    # A `Home` name followed by punctuation is still the name, as before the length cap.
    (
        "home-skill-with-a-trailing-colon",
        "[2026-11-02] zz r23",
        {**_NEUTRAL, "Home": "skill:spec-driven-dev: step 3"},
        ("LAK-S003",),
    ),
    # Position order across the rules, the first being the cause.
    (
        "order-hyphen-name-then-backtick-name",
        "[2026-11-02] zz r17",
        {**_NEUTRAL, "Finding": "plan-critic ran `lint` and the Bash tool"},
        ("LAK-S001", "LAK-C003", "cc:Bash"),
    ),
    (
        "order-backtick-name-then-hyphen-name",
        "[2026-11-02] zz r18",
        {**_NEUTRAL, "Finding": "the Bash tool, `lint`, then plan-critic"},
        ("cc:Bash", "LAK-C003", "LAK-S001"),
    ),
    # One entity once, whatever its spellings and places.
    (
        "heading-and-finding-name-one-skill-once",
        "[2026-11-02] plan-critic",
        {
            **_NEUTRAL,
            "Finding": "plan-critic missed it; old-alpha and alpha-skill, LAK-S005",
        },
        ("LAK-S001", "LAK-S005"),
    ),
)


@pytest.mark.parametrize(
    ("title", "fields", "expected"),
    [(title, fields, expected) for _, title, fields, expected in _TC_47],
    ids=[name for name, _, _, _ in _TC_47],
)
def test_tc_47_derived_entities(
    title: str, fields: Mapping[str, str], expected: tuple[str, ...]
) -> None:
    (entry,) = parse_learning_entries(_buffer(_entry(title, fields)))

    entities, derived = lesson_entities(entry, _REGISTRY)

    assert derived is True
    assert entities == expected  # the first is the cause


_NAME_OF_64 = "zz-" + "a" * 61  # the longest item `_ENTITY_ITEM_RE` takes
_DERIVED_NAME_ROWS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("a-name-of-64-characters-is-kept", _NAME_OF_64, (_NAME_OF_64,)),
    ("a-name-of-65-is-dropped", _NAME_OF_64 + "a", (NONE_DERIVED,)),
    ("a-name-of-73-is-dropped", "zz-" + "a" * 70, (NONE_DERIVED,)),
)


@pytest.mark.parametrize(
    ("field", "shape"),
    [("Home", "skill:{}"), ("Verify-at", "plugins/core/skills/{}/SKILL.md")],
    ids=["home-skill", "verify-at-folder"],
)
@pytest.mark.parametrize(
    ("name", "expected"),
    [(name, expected) for _, name, expected in _DERIVED_NAME_ROWS],
    ids=[row_id for row_id, _, _ in _DERIVED_NAME_ROWS],
)
def test_a_derived_skill_name_longer_than_64_characters_is_dropped_not_cut_and_not_an_error(
    field: str, shape: str, name: str, expected: tuple[str, ...]
) -> None:
    (entry,) = parse_learning_entries(
        _buffer(_entry("[2026-11-02] zz r30", {**_NEUTRAL, field: shape.format(name)}))
    )

    # Raises `RecordError` when a derived item does not fit: the case is that it never does.
    record = lesson_record(entry, _REGISTRY, set(), _AT)

    assert record["entities"] == list(expected)
    assert record["derived"] is True
    assert record_problem(record) is None


def test_a_name_too_long_to_be_an_entity_costs_only_itself_in_a_lesson_that_names_others() -> (
    None
):
    too_long = "zz-" + "a" * 70
    (entry,) = parse_learning_entries(
        _buffer(
            _entry(
                "[2026-11-02] plan-critic",
                {**_NEUTRAL, "Home": f"skill:{too_long}"},
            )
        )
    )

    record = lesson_record(entry, _REGISTRY, set(), _AT)

    assert record["entities"] == ["LAK-S001"]
    # No front of the long name was taken for a name.
    assert too_long[:20] not in json.dumps(record)


def test_written_entities_are_kept_in_order_and_never_derived() -> None:
    entries = parse_learning_entries(
        _buffer(
            _entry("[2026-11-02] zz w1", {**_NEUTRAL, "Entity": "LAK-S005, `cc:Bash`"}),
            _entry("[2026-11-02] zz w2", {**_NEUTRAL, "Entity": "none"}),
            _entry(
                "[2026-11-02] plan-critic",
                {**_NEUTRAL, "Entity": "cc:Read, /srv/zz/x.py, a whole sentence"},
            ),
            _entry("[2026-11-02] plan-critic", {**_NEUTRAL, "Entity": ""}),
        )
    )

    got = [lesson_entities(entry, _REGISTRY) for entry in entries]

    assert got == [
        (("LAK-S005", "cc:Bash"), False),
        (("none",), False),
        (("cc:Read",), False),  # a path or a sentence is no entity and is not stored
        (
            ("LAK-S001",),
            True,
        ),  # an empty Entity line is no Entity: derived from the heading
    ]


def test_a_written_entity_is_stored_as_its_id_so_one_entity_has_one_spelling() -> None:
    entries = parse_learning_entries(
        _buffer(
            _entry(
                "[2026-11-02] zz s1", {**_NEUTRAL, "Entity": "old-alpha, plan-critic"}
            ),
            _entry(
                "[2026-11-02] zz s2",
                {
                    **_NEUTRAL,
                    "Entity": "zz-unlisted, `gone-skill`, zz-report, "
                    "lemmi-ai-kit-core:plan-critic, LAK-S999",
                },
            ),
            _entry(
                "[2026-11-02] zz s3",
                {
                    **_NEUTRAL,
                    "Entity": "old-alpha, alpha-skill, LAK-S005, none, cc:Bash",
                },
            ),
        )
    )

    got = [lesson_entities(entry, _REGISTRY) for entry in entries]

    assert got == [
        (("LAK-S005", "LAK-S001"), False),
        # A name the registry does not hold, and an id it does not hold, stay as written.
        (("zz-unlisted", "LAK-S009", "LAK-C001", "LAK-S001", "LAK-S999"), False),
        # Three spellings of one skill are one entity, once; `none` and `cc:<Tool>` stay.
        (("LAK-S005", "none", "cc:Bash"), False),
    ]


def test_lesson_records_hold_exactly_the_lesson_fields() -> None:
    entries = parse_learning_entries(
        _buffer(
            _entry(
                "[2026-11-04] zz e1",
                {"Context": "sample-task: a step", "Entity": "LAK-S005, cc:Bash"},
            ),
            _entry("[2026-11-05] zz e2", {"Context": "zz", "Entity": "none"}),
            _entry(
                "[2026-11-06] zz e3",
                {"Context": "zz", "Finding": "task-learnings skipped a step"},
            ),
        )
    )

    records = [
        lesson_record(entry, _REGISTRY, {"sample-task"}, _AT) for entry in entries
    ]

    assert [list(record) for record in records] == [list(LESSON_FIELDS)] * 3
    assert [record_problem(record) for record in records] == [None] * 3
    assert [(r["entities"], r["derived"]) for r in records] == [
        (["LAK-S005", "cc:Bash"], False),
        (["none"], False),
        (["LAK-S002"], True),
    ]
    assert [r["slug"] for r in records] == ["sample-task", UNATTRIBUTED, UNATTRIBUTED]
    assert [r["entryDate"] for r in records] == [
        "2026-11-04",
        "2026-11-05",
        "2026-11-06",
    ]
    assert records[0]["key"] == entry_key("2026-11-04", "[2026-11-04] zz e1")
    assert {(r["v"], r["type"], r["at"]) for r in records} == {(1, "lesson", _AT)}


_KNOWN = {"sample-task", "other-task", "third-task"}


@pytest.mark.parametrize(
    ("context", "slug"),
    [
        ("post-task-review sample-task", "sample-task"),
        ("post-task-review", UNATTRIBUTED),
        ("other-task", "other-task"),
        ("third-task sample-task", "third-task"),
        ("Sample_Task", UNATTRIBUTED),
        ("sample-task-v2", UNATTRIBUTED),  # no whole token: the slug is glued to more
        ("Sample-task", UNATTRIBUTED),
        ("sample-task: S1 planning", "sample-task"),
    ],
)
def test_a_lesson_slug_is_the_first_known_slug_shaped_token(
    context: str, slug: str
) -> None:
    assert lesson_slug(context, _KNOWN) == slug


def test_only_dated_entries_are_entries() -> None:
    text = (
        "# Project Learnings\n\n"
        "### [2026-11-01] zz orphan above every section\n- **Context**: zz\n\n"
        "## Common Pitfalls\n\n"
        "### How to use this file\n- **Context**: zz\n\n"
        "### [2026-13-45] zz impossible date\n- **Context**: zz\n\n"
        "```\n### [2026-11-01] zz fenced example\n```\n\n"
        "### [2026-11-07] zz real\n- **Context**: zz-ctx\n- **Verify-at**: a/b.md\n"
    )

    entries = parse_learning_entries(text)

    assert [(e.date, e.heading, e.context, e.verify_at) for e in entries] == [
        ("2026-11-07", "[2026-11-07] zz real", "zz-ctx", "a/b.md")
    ]


# --- records hold only the listed fields --------------------------------------------------------


def test_a_session_record_holds_exactly_the_session_fields() -> None:
    record = _session(counts={"skills": {"LAK-S001": 2}})

    assert list(record) == list(SESSION_FIELDS)
    assert record_problem(record) is None
    assert record["counts"] == {"skills": {"LAK-S001": 2}}  # copied as given


_HOSTILE: tuple[tuple[str, str], ...] = (
    ("session", "rm -rf /tmp/zz"),
    ("slug", "/srv/zz/secret-task"),
    ("slug", "Fix the login bug for Jane"),
    ("event", "close --force"),
    ("date", "yesterday at noon"),
    ("at", "2026-12-11 10:00 local"),
)


@pytest.mark.parametrize(("field", "value"), _HOSTILE)
def test_a_session_record_refuses_free_text_and_never_echoes_it(
    field: str, value: str
) -> None:
    fields = {
        "session": _SESSION_A,
        "slug": "sample-task",
        "event": "close",
        "date": "2026-12-11",
        "at": _AT,
        field: value,
    }

    with pytest.raises(RecordError) as caught:
        session_record(
            session=fields["session"],
            slug=fields["slug"],
            event=fields["event"],
            date=fields["date"],
            at=fields["at"],
            measured=True,
            kit="0.0.0",
            cc=[],
            counts={},
            not_counted={},
        )

    assert repr(field) in str(caught.value)
    assert str(len(value)) in str(caught.value)
    assert value not in str(caught.value)


def test_a_lesson_record_from_a_hostile_entry_holds_only_the_lesson_fields() -> None:
    secret = "/srv/zz/private/notes.txt"
    (entry,) = parse_learning_entries(
        _buffer(
            _entry(
                f"[2026-11-02] zz someone pasted {secret}",
                {
                    "Context": f"zz-task: the user Jane said {secret}",
                    "Finding": "`rm -rf ~/x` ran",
                    "Entity": f"{secret}, cc:Bash",
                },
            )
        )
    )

    record = lesson_record(entry, _REGISTRY, {"zz-task"}, _AT)
    stored = json.dumps(record)

    assert list(record) == list(LESSON_FIELDS)
    assert [
        text for text in (secret, "Jane", "rm -rf", "pasted") if text in stored
    ] == []


def test_append_refuses_a_record_with_an_extra_key_and_writes_nothing(
    tmp_path: Path,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, _lines(_session()))
    before = _sha(path)
    hostile: LedgerRecord = {**_session(_SESSION_B), "message": "text someone typed"}

    with pytest.raises(RecordError):
        append_records(folder, _returning(_session(_SESSION_B), hostile)[1])

    assert _sha(path) == before  # not even the good record ahead of it
    assert record_problem(hostile) is not None
    assert append_records(folder, _returning(_session(_SESSION_B))[1]).written == 1


# --- every value of a record has its field's shape (the writer's gate, not only the builders') --

_SESSION_ARGS: dict[str, object] = {
    "session": _SESSION_A,
    "slug": "sample-task",
    "event": "close",
    "date": "2026-12-11",
    "at": _AT,
    "measured": True,
    "kit": "0.0.0-test",
    "cc": ["9.9.9"],
    "counts": {},
    "notCounted": {},
}


def _build_session(field: str, value: object) -> LedgerRecord:
    """`session_record` called with one field of `_SESSION_ARGS` replaced. The casts hand it a
    value of a wrong type on purpose: what is tested is the refusal at run time."""
    args = {**_SESSION_ARGS, field: value}
    return session_record(
        session=cast(str, args["session"]),
        slug=cast(str, args["slug"]),
        event=cast(str, args["event"]),
        date=cast(str, args["date"]),
        at=cast(str, args["at"]),
        measured=cast(bool, args["measured"]),
        kit=cast(str, args["kit"]),
        cc=cast(list[str], args["cc"]),
        counts=cast(dict[str, object], args["counts"]),
        not_counted=cast(dict[str, object], args["notCounted"]),
    )


# Keys that must not reach a ledger: a drive path, a relative path with a home folder in it, and a
# sentence. The paths are built from fragments, so that this file holds no machine path of its own
# (the repository's publication scans read the source text, not the values).
_USERS = "Users"
_DRIVE_PATH_KEY = f"C:/{_USERS}/x/secret.txt"
_BACKSLASH_DRIVE_PATH_KEY = "\\".join(("c:", _USERS, "x", "secret.txt"))
_RELATIVE_PATH_KEY = f"{_USERS}/zzuser/x.md"
_SENTENCE_KEY = "john smith said the password is x"

# (id, field, value, text the reason must not quote, text the reason must hold)
_HAND_BUILT: tuple[tuple[str, str, object, str, str], ...] = (
    ("session-path", "session", "/srv/zz/session-notes", "/srv/zz", "'session'"),
    ("slug-free-text", "slug", "Fix the login bug for Jane", "Jane", "'slug'"),
    ("kit-path", "kit", "/srv/zz/kit", "/srv/zz", "'kit'"),
    ("cc-item-path", "cc", ["9.9.9", "/srv/zz/claude"], "/srv/zz", "'cc'"),
    (
        "counts-string-value",
        "counts",
        {"tools": {"main": {"Bash": "ran rm -rf /srv/zz"}}},
        "rm -rf",
        "counts: key at depth 3 under 'tools'",
    ),
    ("counts-key-of-81-characters", "counts", {"k" * 81: 1}, "kkkkk", "counts"),
    (
        "counts-key-with-a-leading-slash",
        "counts",
        {"/srv/zz/x.py": 1},
        "/srv/zz",
        "counts",
    ),
    (
        "counts-hostile-key-above-a-bad-value",
        "counts",
        {"tools": {"john-smith-said-it": {"Bash": "x"}}},
        "john-smith",
        "counts: key at depth 3 under 'tools'",
    ),
    (
        "counts-drive-path-key",
        "counts",
        {"scripts": {_DRIVE_PATH_KEY: 1}},
        "secret.txt",
        "counts: key at depth 2 under 'scripts'",
    ),
    (
        "counts-sentence-key",
        "counts",
        {"programs": {_SENTENCE_KEY: 1}},
        "password",
        "counts: key at depth 2 under 'programs'",
    ),
    (
        "notcounted-string-value",
        "notCounted",
        {"unknownTypes": {"queue": "text someone typed"}},
        "someone typed",
        "notCounted: key at depth 2 under 'unknownTypes'",
    ),
)


@pytest.mark.parametrize(
    ("field", "value", "secret", "names"),
    [row[1:] for row in _HAND_BUILT],
    ids=[row[0] for row in _HAND_BUILT],
)
def test_a_value_outside_its_fields_shape_is_refused_by_the_gate_the_builder_and_the_writer(
    tmp_path: Path, field: str, value: object, secret: str, names: str
) -> None:
    hand_built: LedgerRecord = {**_session(), field: value}
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, _lines(_session()))
    before = _sha(path)

    problem = record_problem(hand_built)
    with pytest.raises(RecordError) as built:
        _build_session(field, value)
    with pytest.raises(RecordError) as appended:
        append_records(folder, _returning(_session(_SESSION_B), hand_built)[1])

    assert problem is not None
    assert names in problem
    for reason in (problem, str(built.value), str(appended.value)):
        assert secret not in reason  # a reason says where, never what
    assert (
        _sha(path) == before
    )  # raised before the write: not even the good record ahead of it
    assert read_ledger(folder).malformed_lines == ()
    # The control: the same record with the field restored is written.
    assert append_records(folder, _returning(_session(_SESSION_B))[1]).written == 1


def _a_lesson() -> LedgerRecord:
    (entry,) = parse_learning_entries(_buffer(_entry(_HEADING, _NEUTRAL)))
    return lesson_record(entry, _REGISTRY, set(), _AT)


def _texts_of(value: object) -> list[str]:
    """Every string a hand-built value holds: the value itself, or the items of a list."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for item in cast(list[object], value) for text in _texts_of(item)]
    return []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("entities", ["/srv/zz/private/x.py"]),
        ("entities", ["a whole sentence"]),
        ("entities", ["z" * 65]),
        ("entities", [""]),
        ("key", "Z" * 16),
        ("entryDate", "yesterday"),
        ("slug", "/srv/zz/secret-task"),
        ("at", "2026-12-11 10:00 local"),
    ],
)
def test_a_lesson_value_outside_its_fields_shape_is_refused_and_nothing_is_written(
    tmp_path: Path, field: str, value: object
) -> None:
    hand_built: LedgerRecord = {**_a_lesson(), field: value}
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, _lines(_session()))
    before = _sha(path)

    problem = record_problem(hand_built)
    with pytest.raises(RecordError) as appended:
        append_records(folder, _returning(hand_built)[1])

    assert problem is not None
    assert repr(field) in problem
    assert "srv" not in problem
    # A reason says where, never what: no refused text of the row, in any reason.
    refused_texts = [text for text in _texts_of(value) if text]
    # Guard: the row holds some text to look for (the empty item is the one row with none).
    assert refused_texts or value == [""]
    for reason in (problem, str(appended.value)):
        assert [text for text in refused_texts if text in reason] == []
    assert _sha(path) == before
    assert record_problem(_a_lesson()) is None  # the control: the unchanged record fits


def test_a_lesson_record_with_a_bad_stamp_is_refused_by_the_builder() -> None:
    (entry,) = parse_learning_entries(_buffer(_entry(_HEADING, _NEUTRAL)))

    with pytest.raises(RecordError):
        lesson_record(entry, _REGISTRY, set(), "yesterday at noon")


def test_every_entity_item_a_lesson_can_hold_fits() -> None:
    items = [
        "none",
        "none (derived)",
        "cc:Bash",
        "cc:mcp__srv__tool",
        "LAK-S001",
        "zz-name",
    ]

    assert record_problem({**_a_lesson(), "entities": items}) is None


def test_a_kit_and_claude_code_version_fit_and_free_text_does_not() -> None:
    fitting = {
        **_session(),
        "kit": "1.2.3+build.5-rc_1",
        "cc": ["2.1.76", "9.9.9-beta"],
    }
    for field, value in (
        ("kit", "a b"),
        ("kit", ""),
        ("cc", ["1.0", "a b"]),
        ("cc", ["x" * 65]),
    ):
        assert record_problem({**fitting, field: value}) is not None, (field, value)

    assert record_problem(fitting) is None


# The `counts` of a session record as `kitusage-shape.md` lays it out, every key of the table
# filled in by hand (the names are synthetic): the shape a real session must be accepted in.
_USE = {"main": 3, "agent": 1, "workflow": 2, "errors": 1}
_FULL_COUNTS: dict[str, object] = {
    "registry": "read",
    "tools": {
        "main": {"Bash": 40, "Read": 12, "Skill": 3, "mcp__plugin_zz_srv__do_thing": 2},
        "agent": {"Grep": 7, "Edit": 1},
        "workflow": {"Write": 4},
    },
    "skills": {
        "LAK-S001": {
            "loads": {
                "operator": 1,
                "harness": 2,
                "model": 3,
                "agent": 1,
                "workflow": 1,
            },
            "spans": [[3, 12, 0], [1, 4, 1], [0, 0, 0]],
        },
        "LAK-S002": {"loads": {"model": 1}, "spans": [[2, 9, 0]]},
    },
    "exposure": ["LAK-S001", "LAK-S002", "LAK-S006"],
    "commands": {
        "LAK-C003": {
            **_USE,
            "targets": {
                "learnings": _USE,
                "handoffs": {"main": 1},
                "another-word": {"main": 1},
            },
        },
        "LAK-C002": {"main": 2},
    },
    "scripts": {"post-task-review/close_state.py": _USE},
    "programs": {
        "git": _USE,
        "python3.11": {"main": 5},
        "g++": {"main": 1},
        "[": {"main": 2},
    },
    "workflows": {
        "orchestrate": {"main": 1, "agent": 0, "workflow": 2},
        "unnamed": {"main": 1},
        # A Workflow kind is a phrase: a space and a `/` fit under this key.
        "2 fix rounds (code)": {"main": 1},
        "7 review PR texts/runbooks/stack": {"workflow": 2},
    },
    "unregistered": {"skills": {"zz-unlisted-skill": 2}, "commands": {"frobnicate": 1}},
}
_FULL_NOT_COUNTED: dict[str, object] = {
    "unknownShapes": 2,
    "unknownTypes": {"queue-operation": 4, "file-history-snapshot": 1},
    "unreadableLines": 1,
    "unparsedCommands": 3,
    "unmappedNames": 2,
}
# The reason is the session extractor's own phrase for a manifest that is not valid TOML, capitals
# included: the reason pattern takes upper and lower case letters, spaces and a little punctuation.
_NOT_READ_COUNTS: dict[str, object] = {
    "registry": "not read",
    "registryReason": "manifest not valid TOML",
    "tools": {"main": {"Bash": 1}},
    "skillsByName": {"zz-skill": {"loads": {"model": 1}, "spans": [[1, 2, 0]]}},
    "commandsByName": {"lint": _USE},
}


def test_a_full_realistic_counts_object_is_accepted_end_to_end(tmp_path: Path) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    full = session_record(
        session=_SESSION_A,
        slug="sample-task",
        event="close",
        date="2026-12-11",
        at=_AT,
        measured=True,
        kit="0.0.0-test",
        cc=["2.1.76"],
        counts=_FULL_COUNTS,
        not_counted=_FULL_NOT_COUNTED,
    )
    not_read = _session(_SESSION_B, counts=_NOT_READ_COUNTS)

    problems = [
        usage_ledger.counts_problem(counts)
        for counts in (_FULL_COUNTS, _NOT_READ_COUNTS)
    ]
    outcome = append_records(folder, _returning(full, not_read)[1])
    read = read_ledger(folder)

    assert problems == [None, None]
    assert usage_ledger.counts_problem(_FULL_NOT_COUNTED, "notCounted") is None
    assert record_problem(full) is None
    assert outcome.status is AppendStatus.WRITTEN, outcome
    assert [record["counts"] for record in read.records] == [
        _FULL_COUNTS,
        _NOT_READ_COUNTS,
    ]
    assert (read.unknown_shape, read.malformed_lines) == (0, ())


@pytest.mark.parametrize(
    "reason", ["manifest absent", "manifest unreadable", "manifest holds no skill rows"]
)
def test_the_registry_reasons_the_extractor_gives_in_lower_case_fit(
    reason: str,
) -> None:
    counts = {"registry": "not read", "registryReason": reason}

    assert usage_ledger.counts_problem(counts) is None


_DEEP_OK = {"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}}
_DEEP_TOO_FAR = {"a": {"b": {"c": {"d": {"e": {"f": {"g": 1}}}}}}}
_AT_THE_NODE_LIMIT = {f"k{index}": 1 for index in range(20_000)}


@pytest.mark.parametrize(
    "value",
    [
        {},
        {"a": 0, "b": 7},
        {
            "a": [],
            "b": [1, 2, 3],
            "c": [[1, 2, 3], [0, 0, 0]],
            "d": ["LAK-S001", "LAK-C003"],
        },
        {"registry": "read"},
        {"registry": "not read", "registryReason": "manifest absent"},
        {
            "registry": "not read",
            "registryReason": "manifest not valid toml; (see log), x-y",
        },
        {
            "programs": {"python3.11": 1, "g++": 1, "[": 1, "a@b#c=d": 1, "f(x),y": 1},
            "scripts": {"x/y.py": 1},
            "workflows": {"a b": 1, "x/y z": 1},
        },
        {"_x": 1, "9": 1, "[[": 1, "mcp__a-b__c": 1, "k" * 80: 1},
        _DEEP_OK,
        _AT_THE_NODE_LIMIT,
    ],
    ids=[
        "empty",
        "counts",
        "the-four-list-kinds",
        "registry-read",
        "registry-not-read-and-reason",
        "reason-with-punctuation",
        "program-and-script-names",
        "name-edges",
        "six-levels",
        "20000-values",
    ],
)
def test_counts_hold_counts_ids_names_and_spans(value: object) -> None:
    assert usage_ledger.counts_problem(value) is None


# (id, value, text the reason must not quote)
_NOT_COUNTS: tuple[tuple[str, object, str], ...] = (
    ("not-an-object", ["x"], "x"),
    ("bool-is-no-count", {"a": True}, "True"),
    ("negative", {"a": -1}, "-1"),
    ("float", {"a": 1.5}, "1.5"),
    ("none", {"a": None}, "{'a': None}"),
    ("string-under-another-key", {"a": "free text here"}, "free text"),
    ("string-in-a-list", {"a": [1, "free text here"]}, "free text"),
    ("registry-other-value", {"registry": "maybe not"}, "maybe"),
    ("registry-not-a-string", {"registry": 1}, "{'registry': 1}"),
    ("registry-nested", {"tools": {"registry": "read"}}, "read"),
    (
        "reason-starts-with-a-digit",
        {"registryReason": "1 manifest absent"},
        "1 manifest",
    ),
    ("reason-61-characters", {"registryReason": "a" * 61}, "aaaaaaaa"),
    ("reason-with-a-path", {"registryReason": "see /srv/zz/x"}, "/srv/zz"),
    ("span-of-two", {"a": [[1, 2]]}, "[1, 2]"),
    ("span-of-four", {"a": [[1, 2, 3, 4]]}, "[1, 2, 3, 4]"),
    ("span-with-a-bool", {"a": [[1, True, 0]]}, "True"),
    ("counts-and-spans-mixed", {"a": [1, [1, 2, 3]]}, "[1, 2, 3]"),
    ("id-of-two-digits", {"a": ["LAK-S01"]}, "LAK-S01"),
    ("id-of-another-letter", {"a": ["LAK-X001"]}, "LAK-X001"),
    ("empty-key", {"": 1}, "{'': 1}"),
    ("key-with-a-leading-slash", {"/srv/zz": 1}, "/srv/zz"),
    ("key-with-a-leading-space", {" lead": 1}, " lead"),
    ("key-with-a-parent-step", {"x/../y": 1}, "x/../y"),
    ("key-of-81-characters", {"k" * 81: 1}, "kkkkk"),
    ("key-with-a-forbidden-character", {"a;b": 1}, "a;b"),
    ("key-that-is-no-string", {1: 1}, "{1: 1}"),
    ("key-that-is-a-drive-path", {_DRIVE_PATH_KEY: 1}, "secret.txt"),
    ("key-that-is-a-relative-path", {_RELATIVE_PATH_KEY: 1}, "zzuser"),
    ("key-that-is-a-sentence", {_SENTENCE_KEY: 1}, "password"),
    ("nested-key-with-a-leading-slash", {"tools": {"/srv/zz": 1}}, "/srv/zz"),
    ("seven-levels", _DEEP_TOO_FAR, "{'g': 1}"),
    ("20001-values", {**_AT_THE_NODE_LIMIT, "one-more": 1}, "one-more"),
    ("20001-list-items", {"a": [0] * 20_001}, "0, 0"),
    # A refusal names the root, a depth and the top-level key, and no key below that one.
    (
        "hostile-key-at-depth-two-above-a-bad-value",
        {"tools": {"zzsecretparent": {"inner": "free text here"}}},
        "zzsecretparent",
    ),
    (
        "hostile-keys-at-depth-three-above-a-bad-list",
        {"skills": {"LAK-S001": {"zzsecretload": [1, "x"]}}},
        "zzsecretload",
    ),
    (
        "hostile-key-at-depth-two-above-a-bad-key",
        {"programs": {"zzsecretgroup": {"a;b": 1}}},
        "zzsecretgroup",
    ),
    (
        "hostile-key-at-depth-six-above-too-deep",
        {"a": {"b": {"c": {"d": {"e": {"zzsecretdeep": {"g": 1}}}}}}},
        "zzsecretdeep",
    ),
)


@pytest.mark.parametrize(
    ("value", "secret"),
    [row[1:] for row in _NOT_COUNTS],
    ids=[row[0] for row in _NOT_COUNTS],
)
def test_anything_but_counts_ids_names_and_spans_is_refused_without_quoting_it(
    value: object, secret: str
) -> None:
    problem = usage_ledger.counts_problem(value)

    assert problem is not None
    assert problem.startswith("counts")  # the key path under the root
    assert secret not in problem


def test_a_refusal_names_the_root_the_depth_and_the_top_level_key_and_no_key_below_it() -> (
    None
):
    value = {"skills": {"LAK-S001": {"loads": {"model": "x"}}}}

    problem = usage_ledger.counts_problem(value)
    other_root = usage_ledger.counts_problem(value, "notCounted")
    top_level_value = usage_ledger.counts_problem({"a": True})
    top_level_key = usage_ledger.counts_problem({"a;b": 1})

    assert problem is not None and other_root is not None
    assert problem.startswith("counts: key at depth 4 under 'skills': "), problem
    assert other_root.startswith("notCounted: key at depth 4 under 'skills': ")
    for deeper in ("LAK-S001", "loads", "model"):
        assert deeper not in problem
    # A value at the top level names its (accepted) key; a refused top-level key is never named.
    assert top_level_value is not None
    assert top_level_value.startswith("counts: key at depth 1 under 'a': ")
    assert top_level_key is not None
    assert top_level_key.startswith("counts: key at depth 1: ")
    assert "a;b" not in top_level_key


# --- which keys fit, by the key above them ------------------------------------------------------


def _under(path: Sequence[str], key: str) -> dict[str, object]:
    """`key` held by the keys of `path`, outermost first: `{path[0]: {path[1]: {key: 1}}}`, or
    `{key: 1}` for an empty path."""
    node: dict[str, object] = {key: 1}
    for parent in reversed(path):
        node = {parent: node}
    return node


# (id, a key no `counts` may hold, a key that is allowed in its place)
_PLANTED_KEYS: tuple[tuple[str, str, str], ...] = (
    ("drive-path", _DRIVE_PATH_KEY, "secret.txt"),
    ("drive-path-lower-case-with-backslashes", _BACKSLASH_DRIVE_PATH_KEY, "secret.txt"),
    ("relative-path", _RELATIVE_PATH_KEY, "x.md"),
    ("sentence", _SENTENCE_KEY, "john"),
)
# Under no key (the top), under a program-like key, deeper, and under a lint target's `targets`.
_PLACES: tuple[tuple[str, ...], ...] = (
    (),
    ("programs",),
    ("tools", "main"),
    ("commands", "LAK-C003", "targets"),
)


@pytest.mark.parametrize(
    ("bad", "control"),
    [row[1:] for row in _PLANTED_KEYS],
    ids=[row[0] for row in _PLANTED_KEYS],
)
@pytest.mark.parametrize(
    "place", _PLACES, ids=["top", "programs", "tools.main", "targets"]
)
def test_a_drive_path_a_relative_path_and_a_sentence_are_refused_as_keys_each_with_a_control(
    place: tuple[str, ...], bad: str, control: str
) -> None:
    problem = usage_ledger.counts_problem(_under(place, bad))

    assert usage_ledger.counts_problem(_under(place, control)) is None  # the control
    assert problem is not None
    assert bad not in problem


@pytest.mark.parametrize("parent", ["scripts", "workflows"])
def test_a_drive_path_is_refused_even_under_the_keys_that_may_hold_a_slash(
    parent: str,
) -> None:
    controls = {
        "scripts": "post-task-review/close_state.py",
        "workflows": "7 review PR texts/runbooks/stack",
    }

    assert usage_ledger.counts_problem(_under((parent,), controls[parent])) is None
    for bad in (_DRIVE_PATH_KEY, _BACKSLASH_DRIVE_PATH_KEY, "Z:/x"):
        assert usage_ledger.counts_problem(_under((parent,), bad)) is not None, bad
    # A colon that is no drive is a name: two letters before it, or no separator after it.
    for fine in ("ab:/x.py", "a:b.py", "mcp:x"):
        assert usage_ledger.counts_problem(_under((parent,), fine)) is None, fine


# (the keys above the key, the key, whether it fits)
_KEY_BY_PARENT: tuple[tuple[tuple[str, ...], str, bool], ...] = (
    (("programs",), "a/b", False),
    (("scripts",), "a/b", True),
    (("workflows",), "a/b", True),
    (("tools",), "a/b", False),
    ((), "a/b", False),
    (("programs",), "a b", False),
    (("scripts",), "a b", False),
    (("scripts",), "a b/c", False),
    (("workflows",), "a b", True),
    (("workflows",), "a b/c (d)", True),
    (("tools", "main"), "a b", False),
    ((), "a b", False),
    (("programs",), "ab", True),
    (("scripts",), "post-task-review/close_state.py", True),
)


@pytest.mark.parametrize(
    ("path", "key", "fits"),
    _KEY_BY_PARENT,
    ids=[
        f"{'.'.join(path) or 'top'}-{key}-{fits}" for path, key, fits in _KEY_BY_PARENT
    ],
)
def test_a_slash_fits_only_under_scripts_and_workflows_and_a_space_only_under_workflows(
    path: tuple[str, ...], key: str, fits: bool
) -> None:
    problem = usage_ledger.counts_problem(_under(path, key))

    assert (problem is None) is fits, problem


# (id, a counts object, whether it fits): a space or a `/` fits only in a key directly under the
# top-level `workflows` or `scripts`; a deeper key of that name, or a key below a kind, follows the
# strict rule.
_PHRASE_PLACES: tuple[tuple[str, dict[str, object], bool], ...] = (
    ("tools.workflows", {"tools": {"workflows": {"john smith said x": 1}}}, False),
    ("programs.scripts", {"programs": {"scripts": {"a/b.py": 1}}}, False),
    ("below-a-kind", {"workflows": {"1 build code": {"a b": 1}}}, False),
    (
        "a-kind",
        {"workflows": {"7 review PR texts/runbooks/stack": {"main": 1}}},
        True,
    ),
    ("a-script", {"scripts": {"x/y.py": {"main": 1}}}, True),
)


@pytest.mark.parametrize(
    ("value", "fits"),
    [row[1:] for row in _PHRASE_PLACES],
    ids=[row[0] for row in _PHRASE_PLACES],
)
def test_a_space_or_a_slash_fits_only_directly_under_the_top_level_workflows_or_scripts(
    value: dict[str, object], fits: bool
) -> None:
    """R21, R22: the allowance looks at the top-level key and the depth, not at the nearest key
    above, so a nested `workflows` or `scripts` lets no sentence or path through."""
    problem = usage_ledger.counts_problem(value)

    assert (problem is None) is fits, problem


# The kinds the session extractor files a Workflow run under are phrases, with spaces, parentheses
# and a `/`. The extractor in this tree does not carry its `WORKFLOW_KINDS` yet, so the kinds are
# held here as well: the test runs before and after the extractor carries them, and checks each
# kind of the extractor's own list besides, so a kind the gate refuses fails it.
_PINNED_WORKFLOW_KINDS = (
    "1 build code",
    "2 fix rounds (code)",
    "3 review code/branch",
    "4 write/edit specs",
    "5 review specs/plans",
    "6 review shipped docs",
    "7 review PR texts/runbooks/stack",
    "8 research/analysis",
)
_UNPATTERNED_WORKFLOW_KINDS = ("unclassified", "unnamed")


def _extractor_workflow_kinds() -> list[str]:
    """The kinds of the extractor's `WORKFLOW_KINDS` (pairs of a pattern and a kind), read by
    loading the extractor by path; `[]` while the extractor carries no such list."""
    spec = importlib.util.spec_from_file_location(
        "extract_sessions_for_kinds", _EXTRACTOR
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # process state: no bytecode inside the pack payload
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    pairs = cast(Sequence[tuple[str, str]], getattr(module, "WORKFLOW_KINDS", ()))
    return [kind for _, kind in pairs]


def test_every_workflow_kind_fits_under_workflows_and_a_phrase_fits_nowhere_else() -> (
    None
):
    from_extractor = _extractor_workflow_kinds()
    kinds = sorted(
        {*_PINNED_WORKFLOW_KINDS, *from_extractor, *_UNPATTERNED_WORKFLOW_KINDS}
    )
    phrases = [kind for kind in kinds if " " in kind or "/" in kind]

    refused_under_workflows = [
        kind
        for kind in kinds
        if usage_ledger.counts_problem(_under(("workflows",), kind)) is not None
    ]
    fit_under_programs = [
        kind
        for kind in phrases
        if usage_ledger.counts_problem(_under(("programs",), kind)) is None
    ]

    # Guard: the scan surface is the kinds named here and the extractor's, and most are phrases.
    assert set(kinds) >= set(_PINNED_WORKFLOW_KINDS) | set(from_extractor)
    assert set(phrases) >= set(_PINNED_WORKFLOW_KINDS), (len(kinds), len(phrases))
    assert refused_under_workflows == [], (len(kinds), len(from_extractor))
    # The check can fail: the same phrases are refused under any other key.
    assert fit_under_programs == []


def test_the_extra_keys_of_a_record_are_counted_and_never_named(tmp_path: Path) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    for base in (_session(), _a_lesson()):
        hostile: LedgerRecord = {**base, "zzsecretkey": "x", "john smith said it": 1}
        without_at = {key: value for key, value in hostile.items() if key != "at"}

        problem = record_problem(hostile)
        missing = record_problem(without_at)
        with pytest.raises(RecordError) as appended:
            append_records(folder, _returning(hostile)[1])

        assert record_problem(base) is None  # the control: the record without them fits
        assert problem is not None and missing is not None
        assert "2 key(s) not allowed" in problem
        assert "['at'] missing" in missing  # the type's own field names are said
        for reason in (problem, missing, str(appended.value)):
            assert "zzsecretkey" not in reason
            assert "john smith" not in reason


# --- decide runs under the lock -----------------------------------------------------------------


@_POSIX_ONLY
def test_decide_runs_while_the_lock_is_held(tmp_path: Path) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    free_inside: list[bool] = []

    def decide(read: LedgerRead) -> Sequence[LedgerRecord]:
        free_inside.append(_lock_is_free(lock_path(folder)))
        return [_session()]

    outcome = append_records(folder, decide)

    assert outcome.status is AppendStatus.WRITTEN
    assert free_inside == [False]
    assert _lock_is_free(lock_path(folder))  # the control: let go after the append


# --- a failure after the bytes landed ------------------------------------------------------------


def test_an_fsync_that_fails_after_the_write_is_reported_as_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    control = append_records(folder, _returning(_session())[1])

    def failing_fsync(fd: int) -> None:
        raise OSError(errno.EIO, "simulated I/O error")

    with monkeypatch.context() as patch:
        # Simulates a disk that took the write and refuses the sync: nothing else can fail
        # `fsync` on demand, and the case is the one where the records have already landed.
        patch.setattr(os, "fsync", failing_fsync)
        outcome = append_records(folder, _returning(_session(_SESSION_B))[1])

    assert control.status is AppendStatus.WRITTEN
    assert (
        "synced" not in control.reason
    )  # the control: a sync that works says nothing of it
    assert outcome.status is AppendStatus.WRITTEN, outcome
    assert outcome.written == 1
    assert "could not be synced" in outcome.reason
    assert "simulated I/O error" in outcome.reason
    assert [r["session"] for r in read_ledger(folder).records] == [
        _SESSION_A,
        _SESSION_B,
    ]


def test_a_failure_to_unlock_or_close_the_lock_does_not_hide_a_written_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    unlocked: list[int] = []
    real_close = os.close

    def failing_unlock(fd: int) -> None:
        unlocked.append(fd)
        raise OSError(errno.EBADF, "simulated unlock failure")

    def failing_close(fd: int) -> None:
        real_close(
            fd
        )  # the descriptor is really released, so nothing leaks from the test
        if fd in unlocked:  # only the lock's own descriptor: subprocess closes others
            raise OSError(errno.EIO, "simulated close failure")

    with monkeypatch.context() as patch:
        # Simulates the OS refusing to release the lock: it goes with the process either way,
        # so the append that landed must still be reported, not replaced by the error.
        patch.setattr("lemmi_ai_kit.usage_ledger._unlock", failing_unlock)
        patch.setattr(os, "close", failing_close)
        outcome = append_records(folder, _returning(_session())[1])

    assert len(unlocked) == 1  # guard: the unlock was reached, and failed
    assert outcome.status is AppendStatus.WRITTEN, outcome
    assert len(read_ledger(folder).records) == 1


# A child interpreter for the process cases. Modes: `write` appends N records once both writers
# are ready; `once` appends one record and times the call; `slow` appends one record from a
# `decide` that marks a file and then waits; `hold` takes the lock and keeps it.
_CHILD = r"""
import json
import sys
import time
from pathlib import Path

from lemmi_ai_kit.usage_ledger import append_records, session_record


def record(session, seen):
    return session_record(
        session=session, slug="lock-test", event="close", date="2026-12-11",
        at="2026-12-11T00:00:00Z", measured=True, kit="0.0.0", cc=["9.9.9"],
        counts={"seen": seen}, not_counted={},
    )


def write(folder, name, count, ready, go):
    ready.touch()
    deadline = time.monotonic() + 60
    while not go.exists():
        if time.monotonic() > deadline:
            sys.exit("no go signal")
        time.sleep(0.001)
    outcomes = []
    first = time.time()
    for index in range(count):
        session = f"{name}-{index:04d}-session"
        outcome = append_records(folder, lambda read: [record(session, len(read.records))])
        outcomes.append(outcome.status.value)
    last = time.time()
    print(json.dumps({"first": first, "last": last, "outcomes": outcomes}))


def once(folder, session):
    started = time.monotonic()
    outcome = append_records(folder, lambda read: [record(session, len(read.records))])
    seconds = time.monotonic() - started
    print(json.dumps({"status": outcome.status.value, "reason": outcome.reason,
                      "seconds": seconds}))


def slow(folder, session, marker):
    def decide(read):
        marker.touch()
        time.sleep(1.0)
        return [record(session, len(read.records))]
    print(json.dumps({"status": append_records(folder, decide).status.value}))


def hold(lock, seconds):
    import fcntl
    import os
    lock.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock, os.O_CREAT | os.O_RDONLY, 0o666)
    fcntl.flock(fd, fcntl.LOCK_EX)
    print("held", flush=True)
    time.sleep(seconds)


mode, args = sys.argv[1], sys.argv[2:]
if mode == "write":
    write(Path(args[0]), args[1], int(args[2]), Path(args[3]), Path(args[4]))
elif mode == "once":
    once(Path(args[0]), args[1])
elif mode == "slow":
    slow(Path(args[0]), args[1], Path(args[2]))
elif mode == "hold":
    hold(Path(args[0]), float(args[1]))
"""


@pytest.fixture
def child(tmp_path: Path) -> list[str]:
    """The command that starts the child interpreter, with `-B` so no bytecode is written."""
    script = _write(tmp_path / "child" / "ledger_child.py", _CHILD)
    return [sys.executable, "-B", str(script)]


def _json_line(text: str) -> dict[str, object]:
    payload: object = json.loads(text)
    assert isinstance(payload, dict), text
    return cast(dict[str, object], payload)


def _holder(child: list[str], folder: Path, seconds: float) -> subprocess.Popen[str]:
    """A child that holds the ledger lock; returns once it says it holds it."""
    holder = subprocess.Popen(
        [*child, "hold", str(lock_path(folder)), str(seconds)],
        stdout=subprocess.PIPE,
        text=True,
    )
    assert holder.stdout is not None
    assert holder.stdout.readline().strip() == "held"
    return holder


def test_decide_sees_a_record_another_writer_appended_before_it(
    tmp_path: Path, child: list[str]
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    marker = tmp_path / "inside-decide"
    other = "cccccccc-3333-4ccc-8ccc-cccccccccccc"
    slow = subprocess.Popen(
        [*child, "slow", str(folder), other, str(marker)],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 30
        while (
            not marker.exists()
        ):  # the other writer is inside its decide, holding the lock
            assert time.monotonic() < deadline, "the other writer never reached decide"
            time.sleep(0.01)
        seen, decide = _returning(_session())

        outcome = append_records(folder, decide)
    finally:
        out, _ = slow.communicate(timeout=60)

    assert _json_line(out)["status"] == "written"
    assert outcome.status is AppendStatus.WRITTEN
    assert [record["session"] for record in seen[0].records] == [other]
    sessions = [record["session"] for record in read_ledger(folder).records]
    assert sessions == [other, _SESSION_A]


# --- the process cases --------------------------------------------------------------------------


@_POSIX_ONLY
def test_tc_54_two_writers_appending_at_once_lose_and_tear_no_record(
    tmp_path: Path, child: list[str]
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    go = tmp_path / "go"
    names = ("writer1", "writer2")
    readies = [tmp_path / f"ready-{name}" for name in names]
    writers = [
        subprocess.Popen(
            [*child, "write", str(folder), name, "100", str(ready), str(go)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for name, ready in zip(names, readies, strict=True)
    ]
    try:
        deadline = time.monotonic() + 60
        while not all(ready.exists() for ready in readies):
            assert time.monotonic() < deadline, "the writers never got ready"
            time.sleep(0.01)
        go.touch()
        results = [writer.communicate(timeout=300) for writer in writers]
    finally:
        for writer in writers:
            writer.kill()
            writer.wait()

    assert [writer.returncode for writer in writers] == [0, 0], results
    logs = [_json_line(out) for out, _ in results]
    assert [log["outcomes"] for log in logs] == [["written"] * 100] * 2
    (first1, last1), (first2, last2) = (
        (cast(float, log["first"]), cast(float, log["last"])) for log in logs
    )
    # Guard: the two writers' append intervals overlap, else this was not concurrent.
    assert first1 <= last2 and first2 <= last1, logs
    raw = ledger_path(folder).read_bytes()
    assert raw.endswith(b"\n")
    lines = raw.split(b"\n")[:-1]
    assert len(lines) == 200
    assert all(isinstance(json.loads(line), dict) for line in lines)
    read = read_ledger(folder)
    assert read.malformed_lines == ()
    sessions = [record["session"] for record in read.records]
    assert len(sessions) == 200
    assert len(set(sessions)) == 200
    # Each decide read every record before its own: the read and the append were one locked step.
    seen = [
        cast(dict[str, object], record["counts"])["seen"] for record in read.records
    ]
    assert seen == list(range(200))


@_POSIX_ONLY
def test_tc_55_a_lock_held_past_the_retry_writes_nothing_and_names_the_lock(
    tmp_path: Path, child: list[str]
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    holder = _holder(child, folder, 8.0)
    try:
        done = subprocess.run(
            [*child, "once", str(folder), _SESSION_A],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    finally:
        holder.kill()
        holder.wait()

    assert done.returncode == 0, done.stderr
    result = _json_line(done.stdout)
    assert result["status"] == "refused_lock"
    assert "lock" in cast(str, result["reason"])
    assert str(lock_path(folder)) in cast(str, result["reason"])
    assert cast(float, result["seconds"]) >= LOCK_TIMEOUT_SECONDS == 5.0
    assert not ledger_path(folder).exists()


@_POSIX_ONLY
def test_tc_56_a_killed_holder_leaves_no_lock_behind(
    tmp_path: Path, child: list[str]
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    holder = _holder(child, folder, 60.0)
    try:
        # Guard: the helper holds the lock, so a non-blocking take from here fails.
        assert not _lock_is_free(lock_path(folder))
        holder.kill()  # SIGKILL on POSIX: no cleanup runs in the helper
        holder.wait(timeout=30)
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait()
    assert holder.returncode == -9

    started = time.monotonic()
    outcome = append_records(folder, _returning(_session())[1])
    seconds = time.monotonic() - started

    assert outcome.status is AppendStatus.WRITTEN, outcome
    assert seconds < 1.0, seconds


def test_entity_lines_are_read_as_lint_learnings_reads_them() -> None:
    """The lesson parser and `lint learnings` take one entry's Entity lines the same way: every
    unfenced line in order, a fenced example never, and the first line is not the only one (a
    double append keeps its second line)."""
    fenced_example = "- **Finding**: shown below\n```\n- **Entity**: LAK-S999\n```\n"
    entry = (
        "### [2026-11-02] quorum rhythm\n"
        "- **Context**: zz-note\n"
        f"{fenced_example}"
        "- **Impact**: none at all\n"
        "- **Entity**: plan-critic\n"
        "- **Entity**: task-learnings, cc:Bash\n\n"
    )
    (parsed,) = parse_learning_entries(_buffer(entry))

    entities, derived = lesson_entities(parsed, _REGISTRY)

    # Written names are stored as their ids (the second Entity line is read too).
    assert (derived, entities) == (False, ("LAK-S001", "LAK-S002", "cc:Bash"))
    only_fenced = entry.replace(
        "- **Entity**: plan-critic\n- **Entity**: task-learnings, cc:Bash\n", ""
    )
    (without_real_lines,) = parse_learning_entries(_buffer(only_fenced))
    assert (
        without_real_lines.entity == ""
    )  # the fenced example is not the entry's Entity


# --- `usage append` and `usage lessons` (kit-usage-analytics#UC-02): the commands task-learnings runs ----------------
#
# Every case below drives the real `main([...])` against a real repository and the real `git`. An
# aggregate is written by hand as small JSON in the shape of `kitusage-shape.md`;
# kit-usage-analytics#TC-87 and the token cases at the end of this file run the real extractor, on a
# synthetic store. Each expected number is counted from the case text.

_SESSION_C = "cccccccc-3333-4ccc-8ccc-cccccccccccc"
_TASK = "sample-task"
_NOT_RECORDED = "usage not recorded: "


def _entry_of(session: str, usage: Mapping[str, object] | None) -> dict[str, object]:
    """A `sessions[]` entry of an aggregate: a session id and, when it has one, its kitUsage."""
    entry: dict[str, object] = {"sessionId": session}
    if usage is not None:
        entry["kitUsage"] = dict(usage)
    return entry


def _kit_usage(
    tools: Mapping[str, int],
    *,
    versions: Sequence[str] = ("9.9.1",),
    not_counted: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """A `sessions[].kitUsage` with the keys these cases read."""
    return {
        "registry": "read",
        "ccVersions": list(versions),
        "tools": {"main": dict(tools), "agent": {}, "workflow": {}},
        "notCounted": dict(not_counted or {}),
    }


def _aggregate(
    path: Path,
    sessions: Sequence[Mapping[str, object]],
    unmeasured: Sequence[Mapping[str, object]] | None = None,
) -> Path:
    """An aggregate file. `unmeasured=None` leaves the key out, as this build's extractor does."""
    body: dict[str, object] = {"schemaVersion": 10, "sessions": list(sessions)}
    if unmeasured is not None:
        body["unmeasured"] = list(unmeasured)
    return _write(path, json.dumps(body))


def _one_session(path: Path, session: str = _SESSION_A) -> Path:
    return _aggregate(path, [_entry_of(session, _kit_usage({"Bash": 1}))])


def _append_argv(
    aggregate: Path, folder: Path, slug: str = _TASK, event: str = "close"
) -> list[str]:
    return [
        "usage",
        "append",
        "--aggregate",
        str(aggregate),
        "--project",
        str(folder),
        "--slug",
        slug,
        "--event",
        event,
    ]


def _lessons_argv(folder: Path) -> list[str]:
    return ["usage", "lessons", "--project", str(folder)]


def _run(
    capsys: pytest.CaptureFixture[str], argv: Sequence[str]
) -> tuple[int, list[str]]:
    """`main(argv)`: its exit code and the lines it printed. Nothing goes to stderr."""
    code = main(list(argv))
    captured = capsys.readouterr()
    assert captured.err == "", captured.err
    return code, captured.out.splitlines()


def _skill_id(name: str) -> str:
    """The shipped registry's id of a skill: the commands read the real registry."""
    hit = load_manifest().registry.lookup(name, "skill")
    assert hit is not None, name
    return hit.id


def _buffer_file(folder: Path, *entries: str) -> Path:
    return _write(folder / ".ai" / "learnings.md", _buffer(*entries))


def _records(folder: Path) -> tuple[LedgerRecord, ...]:
    return read_ledger(folder).records


def _text_of(record: LedgerRecord, field: str) -> str:
    value = record[field]
    assert isinstance(value, str), (field, value)
    return value


# --- kit-usage-analytics#TC-38: one record per session, the classes and the denominators ---------------------------


def test_tc_38_append_writes_a_record_per_session_and_prints_the_classes_and_denominators(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-38: sessions A and B measured, C in `unmeasured`; A holds 2 unknown shapes, 1 unmapped
    name and the Claude Code versions 9.9.1 and 9.9.2. Counted by hand: 3 records; appended 2,
    already present 0, not measured 1; records not counted 2; names unmapped 1."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    usage_a = _kit_usage(
        {"Bash": 3, "Read": 1},
        versions=("9.9.2", "9.9.1"),  # unsorted on purpose: the record's `cc` is sorted
        not_counted={"unknownShapes": 2, "unmappedNames": 1},
    )
    usage_a["unregistered"] = {"skills": {"zz-ghost": 1}}
    usage_b = _kit_usage({"Grep": 2}, versions=("9.9.2",))
    aggregate = _aggregate(
        tmp_path / "aggregate.json",
        [_entry_of(_SESSION_A, usage_a), _entry_of(_SESSION_B, usage_b)],
        unmeasured=[{"sessionId": _SESSION_C, "reason": "no transcript"}],
    )

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out == [
        "usage: appended 2, already present 0, not measured 1",
        "usage: sessions measured 2, not measured 1; records not counted 2; "
        "names unmapped 1",
    ]
    records = _records(folder)
    assert [list(record) for record in records] == [list(SESSION_FIELDS)] * 3
    assert [record["session"] for record in records] == [
        _SESSION_A,
        _SESSION_B,
        _SESSION_C,
    ]
    assert [record["measured"] for record in records] == [True, True, False]
    assert {(r["v"], r["type"], r["slug"], r["event"]) for r in records} == {
        (1, "session", _TASK, "close")
    }
    # counts are the kitUsage without ccVersions and notCounted; `cc` and `notCounted` hold those.
    assert records[0]["counts"] == {
        "registry": "read",
        "tools": {"main": {"Bash": 3, "Read": 1}, "agent": {}, "workflow": {}},
        "unregistered": {"skills": {"zz-ghost": 1}},
    }
    assert records[1]["counts"] == {
        "registry": "read",
        "tools": {"main": {"Grep": 2}, "agent": {}, "workflow": {}},
    }
    assert [record["cc"] for record in records] == [["9.9.1", "9.9.2"], ["9.9.2"], []]
    assert records[0]["notCounted"] == {"unknownShapes": 2, "unmappedNames": 1}
    assert records[1]["notCounted"] == {}
    assert (records[2]["counts"], records[2]["notCounted"]) == ({}, {})
    assert {record["kit"] for record in records} == {__version__}
    # One reading of the clock: the three records share it, and its date is its timestamp's.
    stamps = {_text_of(record, "at") for record in records}
    assert len(stamps) == 1
    (stamp,) = stamps
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", stamp), stamp
    assert {record["date"] for record in records} == {stamp[:10]}
    age = (datetime.now(UTC) - datetime.fromisoformat(stamp)).total_seconds()
    assert -5 < age < 600, age


def test_tc_38_the_not_counted_figures_are_summed_over_the_appended_sessions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-38 (kit-usage-analytics#NFR-05): records not counted is every figure of every appended session but the
    unmapped names, `unknownTypes` summed over its types. Counted by hand: A 1 + (2 + 3) + 4 + 5
    = 15, B 10, so 25; names unmapped 6 (A's)."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    heavy = {
        "unknownShapes": 1,
        "unknownTypes": {"zz-type": 2, "zz-other": 3},
        "unreadableLines": 4,
        "unparsedCommands": 5,
        "unmappedNames": 6,
    }
    aggregate = _aggregate(
        tmp_path / "aggregate.json",
        [
            _entry_of(_SESSION_A, _kit_usage({"Bash": 1}, not_counted=heavy)),
            _entry_of(
                _SESSION_B, _kit_usage({"Bash": 1}, not_counted={"unknownShapes": 10})
            ),
        ],
    )

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out == [
        "usage: appended 2, already present 0, not measured 0",
        "usage: sessions measured 2, not measured 0; records not counted 25; "
        "names unmapped 6",
    ]


def test_tc_38_a_second_run_of_one_aggregate_is_already_present_and_the_file_only_grows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#UC-02 A2, A3, kit-usage-analytics#NFR-03 b and c: the same aggregate twice leaves one row per (session, slug)
    and keeps the older records; another slug is new again; a session this run could not measure
    keeps its row; a session twice in one aggregate counts once, by its last entry."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = ledger_path(folder)
    aggregate = _aggregate(
        tmp_path / "aggregate.json",
        [
            _entry_of(_SESSION_A, _kit_usage({"Bash": 1})),
            _entry_of(_SESSION_B, _kit_usage({"Bash": 2})),
        ],
    )

    _, first = _run(capsys, _append_argv(aggregate, folder))
    before = path.read_bytes()
    _, second = _run(capsys, _append_argv(aggregate, folder))

    assert first[0] == "usage: appended 2, already present 0, not measured 0"
    assert second[0] == "usage: appended 0, already present 2, not measured 0"
    assert path.read_bytes().startswith(before)  # append-only: nothing rewritten
    assert len(_records(folder)) == 4
    assert (
        len(newest_session_records(_records(folder))) == 2
    )  # one row per (session, slug)

    _, other = _run(capsys, _append_argv(aggregate, folder, slug="other-task"))
    assert other[0] == "usage: appended 2, already present 0, not measured 0"
    assert len(newest_session_records(_records(folder))) == 4

    # A is unmeasured this time: a `measured: false` record, and A's row stays the last measured.
    lost = _aggregate(
        tmp_path / "lost.json",
        [],
        unmeasured=[{"sessionId": _SESSION_A, "reason": "no transcript"}],
    )
    _, kept = _run(capsys, _append_argv(lost, folder))
    assert kept[0] == "usage: appended 0, already present 0, not measured 1"
    rows = newest_session_records(_records(folder))
    assert rows[(_SESSION_A, _TASK)]["measured"] is True
    assert rows[(_SESSION_A, _TASK)]["counts"] != {}

    twice = _aggregate(
        tmp_path / "twice.json",
        [
            _entry_of(_SESSION_C, _kit_usage({"Bash": 1})),
            _entry_of(_SESSION_C, _kit_usage({"Bash": 5})),
        ],
    )
    before_twice = len(_records(folder))
    _, doubled = _run(capsys, _append_argv(twice, folder, slug="third-task"))
    # One session, so one record and one of each figure: the denominators count distinct sessions.
    assert doubled[0] == "usage: appended 1, already present 0, not measured 0"
    assert doubled[1].startswith("usage: sessions measured 1, not measured 0;"), doubled
    assert len(_records(folder)) == before_twice + 1
    third = newest_session_records(_records(folder))[(_SESSION_C, "third-task")]
    assert third["counts"] == {
        "registry": "read",
        "tools": {"main": {"Bash": 5}, "agent": {}, "workflow": {}},
    }


def test_tc_38_an_entry_that_cannot_become_a_record_is_counted_not_dropped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An entry with no kitUsage, one with no session id and one whose id is no session id are
    skipped and counted on a line of their own, never as 0; the usable entry is recorded."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    usage = _kit_usage({"Bash": 1})
    aggregate = _aggregate(
        tmp_path / "aggregate.json",
        [
            _entry_of(_SESSION_A, usage),
            {"sessionId": _SESSION_B},
            {"kitUsage": usage},
            _entry_of("not a session id", usage),
        ],
    )

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out[0] == "usage: appended 1, already present 0, not measured 0"
    assert out[2].startswith("usage: skipped 3 aggregate entries"), out
    assert [record["session"] for record in _records(folder)] == [_SESSION_A]
    assert "not a session id" not in "\n".join(out)

    # Only skipped entries and no unmeasured item: nothing is written and the line says why.
    nothing = _aggregate(tmp_path / "nothing.json", [{"kitUsage": usage}])
    _, refused = _run(capsys, _append_argv(nothing, folder, slug="other-task"))
    assert refused[0].startswith(_NOT_RECORDED + "the aggregate holds no session"), (
        refused
    )
    assert len(_records(folder)) == 1


def test_append_dates_each_record_by_its_sessions_own_day_and_stamps_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`usage append`, run today, of an aggregate whose session A started on 2026-12-09 and ended
    on 2026-12-10, B has only a start, on 2026-12-08, and C no time at all: A's record is dated
    2026-12-10 (its last day), B's 2026-12-08, C's the day of the run, and all three carry the
    run's `at`, one reading of the clock. Guard: the run is on neither of A's and B's days."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    usage = _kit_usage({"Bash": 1})
    aggregate = _aggregate(
        tmp_path / "aggregate.json",
        [
            {
                **_entry_of(_SESSION_A, usage),
                "startTime": "2026-12-09T23:50:00Z",
                "endTime": "2026-12-10T00:20:00Z",
            },
            {
                **_entry_of(_SESSION_B, usage),
                "startTime": "2026-12-08T10:00:00Z",
                "endTime": None,
            },
            _entry_of(_SESSION_C, usage),
        ],
    )

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert (
        code == 0 and out[0] == "usage: appended 3, already present 0, not measured 0"
    )
    records = {_text_of(record, "session"): record for record in _records(folder)}
    (stamp,) = {_text_of(record, "at") for record in records.values()}
    assert stamp[:10] not in ("2026-12-10", "2026-12-08"), stamp
    assert {session: record["date"] for session, record in records.items()} == {
        _SESSION_A: "2026-12-10",
        _SESSION_B: "2026-12-08",
        _SESSION_C: stamp[:10],
    }


def test_a_session_whose_kit_usage_pass_failed_is_counted_once_as_not_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """R21, R22: A's kit-usage pass failed, so A is in `sessions[]` with no kitUsage and in
    `unmeasured` as `unreadable`. Its `measured: false` record is its one record: appended 1, not
    measured 1, no skipped line, and two sessions in the denominators."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    aggregate = _aggregate(
        tmp_path / "aggregate.json",
        [_entry_of(_SESSION_A, None), _entry_of(_SESSION_B, _kit_usage({"Bash": 1}))],
        unmeasured=[{"sessionId": _SESSION_A, "reason": "unreadable"}],
    )

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out == [
        "usage: appended 1, already present 0, not measured 1",
        "usage: sessions measured 1, not measured 1; records not counted 0; "
        "names unmapped 0",
    ]
    assert [(r["session"], r["measured"]) for r in _records(folder)] == [
        (_SESSION_B, True),
        (_SESSION_A, False),
    ]


def test_a_relative_aggregate_is_refused_and_a_non_folder_project_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The design says every path is absolute (a skill runs the command under
    `uv --directory <plugin>/src`, where a relative path would be the plugin's `src/`): a relative
    `--aggregate` is refused with nothing written, whatever folder it would resolve against. The
    control, the same file by its absolute path, records."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    aggregate = _one_session(folder / "out" / "aggregate.json")
    # Process state the code reads: the working directory, so the relative path names a real file
    # (a mutant that resolved it against the working directory or the project would record).
    monkeypatch.chdir(folder)

    for relative in (
        Path("out") / "aggregate.json",
        Path("..") / "repo" / "out" / "aggregate.json",
    ):
        code, out = _run(capsys, _append_argv(relative, folder))
        assert code == 0
        assert out == [f"{_NOT_RECORDED}--aggregate must be an absolute path"], out
        assert not (folder / ".ai" / "usage").exists()

    code, out = _run(capsys, _append_argv(aggregate, folder))
    assert code == 0
    assert out[0] == "usage: appended 1, already present 0, not measured 0"

    plain = _write(tmp_path / "a-file", "x")
    code, refused = _run(capsys, _append_argv(tmp_path / "aggregate.json", plain))
    assert code == 0
    assert refused[0].startswith(_NOT_RECORDED + "--project is not a folder"), refused
    code, refused = _run(capsys, _lessons_argv(plain))
    assert code == 0
    assert refused[0].startswith(_NOT_RECORDED + "--project is not a folder"), refused


def test_a_relative_project_is_refused_by_both_commands_and_nothing_is_written(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A relative `--project` is refused, `.` and `..` forms included, by `usage append` and by
    `usage lessons`: the working directory is not a project the caller named. The control, the
    same folder by its absolute path, records."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    aggregate = _one_session(tmp_path / "aggregate.json")
    _buffer_file(
        folder, _entry("[2026-11-04] zz e1", {"Context": "zz", "Entity": "none"})
    )
    # Process state the code reads: the working directory, so each relative value names the folder.
    monkeypatch.chdir(folder)

    for relative in (Path("."), Path("..") / "repo"):
        for argv in (_append_argv(aggregate, relative), _lessons_argv(relative)):
            code, out = _run(capsys, argv)
            assert code == 0
            assert out == [f"{_NOT_RECORDED}--project must be an absolute path"], out
            assert not (folder / ".ai" / "usage").exists()

    for argv in (_append_argv(aggregate, folder), _lessons_argv(folder)):
        code, out = _run(capsys, argv)
        assert code == 0
        assert not out[0].startswith(_NOT_RECORDED), out
    assert len(_records(folder)) == 2


# --- kit-usage-analytics#TC-39: a usage error exits 2 and writes nothing -----------------------------------------


def test_tc_39_a_bad_event_and_a_missing_slug_exit_2_and_write_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-39: on an empty ledger, `--event merge` and then no `--slug` each exit 2 with the ledger
    byte for byte as it was; the control with valid arguments writes."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, "")
    before = _sha(path)
    aggregate = _one_session(tmp_path / "aggregate.json")

    with pytest.raises(SystemExit) as merged:
        main(_append_argv(aggregate, folder, event="merge"))
    merge_error = capsys.readouterr().err
    no_slug = [
        arg for arg in _append_argv(aggregate, folder) if arg not in ("--slug", _TASK)
    ]
    with pytest.raises(SystemExit) as missing:
        main(no_slug)
    slug_error = capsys.readouterr().err

    assert merged.value.code == 2
    assert "invalid choice: 'merge'" in merge_error, merge_error
    assert missing.value.code == 2
    assert "--slug" in slug_error, slug_error
    assert _sha(path) == before
    assert not lock_path(folder).exists()
    code, out = _run(capsys, _append_argv(aggregate, folder))  # the control
    assert code == 0
    assert out[0] == "usage: appended 1, already present 0, not measured 0"
    assert _sha(path) != before


# --- kit-usage-analytics#TC-43, kit-usage-analytics#TC-45, kit-usage-analytics#TC-46: the lessons -----------------------------------------------------------


def test_tc_43_lessons_records_each_entry_with_its_entities(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-43: E1 names an id and `cc:Bash`, E2 names `none`, E3 has no Entity line and its Finding
    names task-learnings. Counted by hand: 3 records; E1 [alpha, cc:Bash] written, E2 [none]
    written, E3 [task-learnings] derived."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    alpha = _skill_id("plan-critic")  # any registered skill: the case's `alpha`
    learner = _skill_id("task-learnings")
    context = {"Context": "zz-note"}
    _buffer_file(
        folder,
        _entry("[2026-11-04] zz e1", {**context, "Entity": f"{alpha}, cc:Bash"}),
        _entry("[2026-11-05] zz e2", {**context, "Entity": "none"}),
        _entry(
            "[2026-11-06] zz e3",
            {**context, "Finding": "task-learnings skipped a step"},
        ),
    )

    code, out = _run(capsys, _lessons_argv(folder))

    assert code == 0
    assert out == ["usage lessons: recorded 3, already recorded 0"]
    records = _records(folder)
    assert [list(record) for record in records] == [list(LESSON_FIELDS)] * 3
    assert [(r["entities"], r["derived"]) for r in records] == [
        ([alpha, "cc:Bash"], False),
        (["none"], False),
        ([learner], True),
    ]
    assert [r["entryDate"] for r in records] == [
        "2026-11-04",
        "2026-11-05",
        "2026-11-06",
    ]
    assert [r["key"] for r in records] == [
        entry_key("2026-11-04", "[2026-11-04] zz e1"),
        entry_key("2026-11-05", "[2026-11-05] zz e2"),
        entry_key("2026-11-06", "[2026-11-06] zz e3"),
    ]
    assert {(r["v"], r["type"], r["slug"]) for r in records} == {
        (1, "lesson", UNATTRIBUTED)
    }
    assert len({r["at"] for r in records}) == 1


def test_tc_45_a_recorded_entry_is_never_recorded_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-45: kit-usage-analytics#TC-43's ledger, `usage lessons` again, then on buffers with no new entry (a body
    edited, an entry drained, an empty buffer, no buffer): 0 records each time, exit 0. The
    control, a new entry, is recorded. Two entries of one key: the first is recorded."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = ledger_path(folder)
    context = {"Context": "zz-note", "Entity": "none"}
    first = _entry("[2026-11-04] zz e1", context)
    second = _entry("[2026-11-05] zz e2", context)
    third = _entry("[2026-11-06] zz e3", context)
    buffer = _buffer_file(folder, first, second, third)
    assert _run(capsys, _lessons_argv(folder))[1] == [
        "usage lessons: recorded 3, already recorded 0"
    ]
    written = _sha(path)

    _, again = _run(capsys, _lessons_argv(folder))
    assert again == ["usage lessons: recorded 0, already recorded 3"]
    assert _sha(path) == written

    # An edited body keeps its key; a drained entry stays in the ledger.
    buffer.write_text(
        _buffer(_entry("[2026-11-04] zz e1", {**context, "Finding": "edited"}), second),
        encoding="utf-8",
    )
    _, edited = _run(capsys, _lessons_argv(folder))
    assert edited == ["usage lessons: recorded 0, already recorded 2"]
    buffer.write_text(_buffer(), encoding="utf-8")
    code, drained = _run(capsys, _lessons_argv(folder))
    assert (code, drained) == (0, ["usage lessons: recorded 0, already recorded 0"])
    buffer.unlink()
    code, absent = _run(capsys, _lessons_argv(folder))
    assert (code, absent) == (0, ["usage lessons: no learnings buffer or store"])
    assert _sha(path) == written

    # The control: one new entry, and one whose key an earlier entry of the same run holds.
    buffer.write_text(
        _buffer(first, _entry("[2026-11-07] zz e4", context), third, third),
        encoding="utf-8",
    )
    _, fresh = _run(capsys, _lessons_argv(folder))
    assert fresh == ["usage lessons: recorded 1, already recorded 3"]
    assert len(_records(folder)) == 4
    buffer.write_text(
        _buffer(
            _entry("[2026-11-08] zz e5", context), _entry("[2026-11-08] zz e5", context)
        ),
        encoding="utf-8",
    )
    _, shared = _run(capsys, _lessons_argv(folder))
    assert shared == ["usage lessons: recorded 1, already recorded 1"]


def test_tc_46_a_lesson_takes_the_first_known_slug_of_its_context(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-46: a hand-off of sample-task and one of third-task, and a ledger session record of
    other-task, are the known slugs. Context (a) `post-task-review sample-task` is sample-task;
    (b) `post-task-review` has none; (c) `other-task`; (d) `third-task sample-task` is third-task;
    (e) `Sample_Task` has none."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    _write(
        folder / ".ai" / "handoffs" / "2026-12-08-sample-task.md", "Task: sample-task\n"
    )
    _write(
        folder / ".ai" / "handoffs" / "2026-12-09-third-task.md", "Task: third-task\n"
    )
    _ledger(folder, _lines(_session(slug="other-task")))
    contexts = {
        "a": "post-task-review sample-task",
        "b": "post-task-review",
        "c": "other-task",
        "d": "third-task sample-task",
        "e": "Sample_Task",
    }
    _buffer_file(
        folder,
        *(
            _entry(f"[2026-11-02] zz {name}", {"Context": context, "Entity": "none"})
            for name, context in contexts.items()
        ),
    )

    code, out = _run(capsys, _lessons_argv(folder))

    assert code == 0
    assert out == ["usage lessons: recorded 5, already recorded 0"]
    slug_of = {
        record["key"]: record["slug"]
        for record in _records(folder)
        if record["type"] == "lesson"
    }
    got = {
        name: slug_of[entry_key("2026-11-02", f"[2026-11-02] zz {name}")]
        for name in contexts
    }
    assert got == {
        "a": "sample-task",
        "b": UNATTRIBUTED,
        "c": "other-task",
        "d": "third-task",
        "e": UNATTRIBUTED,
    }


def test_a_workspace_lends_the_slugs_of_the_repositories_directly_inside_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#D-09: the hand-offs and the ledger of a folder directly inside the project that holds
    `.ai/` are known slugs; a folder without `.ai/` and one a level deeper are not. The lesson
    records go into the project's own ledger, and the other ledger is left as it was."""
    workspace = _repo(tmp_path / "workspace", ignores_usage=True)
    child = workspace / "service-a"
    _write(
        child / ".ai" / "handoffs" / "2026-12-09-child-task.md", "Task: child-task\n"
    )
    child_ledger = _ledger(child, _lines(_session(slug="child-ledger")))
    child_before = _sha(child_ledger)
    _write(
        workspace / "plain" / "handoffs" / "2026-12-09-plain-task.md",
        "Task: plain-task\n",
    )
    _write(
        workspace / "outer" / "inner" / ".ai" / "handoffs" / "2026-12-09-deep-task.md",
        "Task: deep-task\n",
    )
    contexts = {
        "a": "child-task",
        "b": "child-ledger",
        "c": "plain-task",
        "d": "deep-task",
    }
    _buffer_file(
        workspace,
        *(
            _entry(f"[2026-11-02] zz {name}", {"Context": context, "Entity": "none"})
            for name, context in contexts.items()
        ),
    )

    code, out = _run(capsys, _lessons_argv(workspace))

    assert code == 0
    assert out == ["usage lessons: recorded 4, already recorded 0"]
    slugs = {
        name: next(
            record["slug"]
            for record in _records(workspace)
            if record["key"] == entry_key("2026-11-02", f"[2026-11-02] zz {name}")
        )
        for name in contexts
    }
    assert slugs == {
        "a": "child-task",
        "b": "child-ledger",
        "c": UNATTRIBUTED,
        "d": UNATTRIBUTED,
    }
    assert _sha(child_ledger) == child_before


def test_an_unreadable_registry_prints_the_reason_and_writes_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`usage lessons` with a registry it cannot read exits 0, prints why and writes nothing; the
    control, the same buffer and the real registry, records."""
    entry = _entry("[2026-11-04] zz e1", {"Context": "zz-note", "Entity": "none"})
    control = _repo(tmp_path / "control", ignores_usage=True)
    _buffer_file(control, entry)
    assert _run(capsys, _lessons_argv(control))[1] == [
        "usage lessons: recorded 1, already recorded 0"
    ]
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    _buffer_file(folder, entry)

    def unreadable() -> Manifest:
        raise ManifestError("manifest.toml is unreadable (planted)")

    # Simulates an unreadable registry: the shipped manifest cannot be damaged in place.
    monkeypatch.setattr(usage_commands, "load_manifest", unreadable)
    code, out = _run(capsys, _lessons_argv(folder))

    assert code == 0
    assert len(out) == 1
    assert out[0].startswith(_NOT_RECORDED + "the registry could not be read"), out
    assert "planted" in out[0]
    assert not ledger_path(folder).exists()


# --- kit-usage-analytics#TC-48: what git says of the ledger decides whether anything is written ------------------


def test_tc_48_row_1_and_3_an_ignored_repository_and_a_folder_outside_git_are_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-48 rows 1 (the control: `.ai/usage/` ignored) and 3 (no `.git` in or above the folder)
    write."""
    aggregate = _one_session(tmp_path / "aggregate.json")
    ignored = _repo(tmp_path / "ignored", ignores_usage=True)
    plain = tmp_path / "plain"
    plain.mkdir()
    # Guard: the base folder could sit inside a repository, which would make this another case.
    assert _git(plain, "rev-parse", "--git-dir").returncode != 0

    for folder in (ignored, plain):
        code, out = _run(capsys, _append_argv(aggregate, folder))
        assert code == 0
        assert out[0] == "usage: appended 1, already present 0, not measured 0", out
        assert len(_records(folder)) == 1


def test_tc_48_rows_2_and_6_a_repository_that_would_track_the_ledger_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-48 row 2 (`usage append`) and row 6 (`usage lessons`) on a repository without the ignore
    line: nothing is written, the output names the line and the file to add it to, exit 0."""
    folder = _repo(tmp_path / "repo", ignores_usage=False)
    aggregate = _one_session(tmp_path / "aggregate.json")
    _buffer_file(
        folder, _entry("[2026-11-04] zz e1", {"Context": "zz", "Entity": "none"})
    )

    for argv in (_append_argv(aggregate, folder), _lessons_argv(folder)):
        code, out = _run(capsys, argv)
        text = "\n".join(out)
        assert code == 0
        assert out[0].startswith(_NOT_RECORDED), out
        assert ".ai/usage/" in text
        assert str(folder / ".gitignore") in text
        # The ledger's reason names the line and the file once: no second line repeats the hint.
        assert len(out) == 1, out
        assert text.count(str(folder / ".gitignore")) == 1, text
        assert not (folder / ".ai" / "usage").exists()
        assert "appended" not in text and "recorded 1" not in text


def test_tc_48_row_4_a_git_file_holding_garbage_names_git_exit_128(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "broken"
    _write(folder / ".git", "this is not a gitdir line\n")
    aggregate = _one_session(tmp_path / "aggregate.json")

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out[0].startswith(_NOT_RECORDED), out
    assert "git exited 128" in out[0], out
    assert not (folder / ".ai").exists()


def test_tc_48_row_5_a_missing_git_is_told_apart_from_a_git_exit_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    aggregate = _one_session(tmp_path / "aggregate.json")
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    # Simulates a missing tool: no `git` on PATH.
    monkeypatch.setenv("PATH", str(empty))

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out[0].startswith(_NOT_RECORDED), out
    assert "git was not found" in out[0], out
    assert "exited" not in out[0]
    assert not (folder / ".ai").exists()


def test_tc_48_row_7_dubious_ownership_names_git_exit_128(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    aggregate = _one_session(tmp_path / "aggregate.json")
    empty_config = _write(tmp_path / "empty-gitconfig", "")
    # Process state git reads: its own switch for a repository owned by someone else, with no
    # user or system config that could mark the folder safe (as tests/test_landing_gate.py does).
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out[0].startswith(_NOT_RECORDED), out
    assert "git exited 128" in out[0], out
    assert not (folder / ".ai").exists()


# --- kit-usage-analytics#TC-49 and kit-usage-analytics#TC-50: a malformed ledger stops the append -----------------------------------


def test_tc_49_a_non_json_line_stops_the_append_and_names_the_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-49: a ledger of 3 lines whose line 2 is not JSON: nothing written, the file's SHA-256
    unchanged, the file and line 2 printed, exit 0. The control, the same ledger without that
    line, takes the append."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    good = _session(_SESSION_B, slug="other-task")
    path = _ledger(folder, _lines(good) + "this is not json\n" + _lines(good))
    before = _sha(path)
    aggregate = _one_session(tmp_path / "aggregate.json")

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out[0].startswith(_NOT_RECORDED), out
    assert str(path) in out[0]
    assert "line 2" in out[0]
    assert _sha(path) == before
    _ledger(folder, _lines(good, good))
    _, control = _run(capsys, _append_argv(aggregate, folder))
    assert control[0] == "usage: appended 1, already present 0, not measured 0"


def test_tc_50_a_last_line_cut_mid_record_stops_the_append_and_names_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-50: what a crash mid-write leaves, the third record cut with no newline: as kit-usage-analytics#TC-49, naming
    line 3. The control, the same line completed, takes the append."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    first = _session(_SESSION_B, slug="other-task")
    last = json.dumps(_session(_SESSION_B, slug="third-task"))
    path = _ledger(folder, _lines(first, first) + last[: len(last) // 2])
    before = _sha(path)
    aggregate = _one_session(tmp_path / "aggregate.json")

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out[0].startswith(_NOT_RECORDED), out
    assert str(path) in out[0]
    assert "line 3" in out[0]
    assert _sha(path) == before
    _ledger(folder, _lines(first, first) + last + "\n")
    _, control = _run(capsys, _append_argv(aggregate, folder))
    assert control[0] == "usage: appended 1, already present 0, not measured 0"


# --- kit-usage-analytics#TC-53: the slug rule, and a refused slug is never echoed ---------------------------------

_TC_53_ACCEPTED = ("ab-cd", "a1-b2-c3-d4-e5", _FORTY)
_TC_53_REFUSED = (
    "zzsent",  # one word
    "zzsix-ab-cd-ef-gh-ij",  # six words
    f"zzlong-{'a' * 34}",  # 41 characters
    "Zzsent-Upper",  # a capital
    "zzsent_under",  # an underscore
)


def test_tc_53_an_accepted_slug_is_written_and_a_refused_one_writes_nothing_and_is_not_echoed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-53: `ab-cd`, `a1-b2-c3-d4-e5` and a 2-word slug of 40 characters are written; each of five
    refused values, each its own sentinel, writes nothing, its length appears in the output and its
    text does not; exit 0."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, "")
    aggregate = _one_session(tmp_path / "aggregate.json")
    assert len(_FORTY) == 40
    assert [len(value) for value in _TC_53_REFUSED] == [6, 20, 41, 12, 12]

    for slug in _TC_53_ACCEPTED:
        code, out = _run(capsys, _append_argv(aggregate, folder, slug=slug))
        assert code == 0
        assert out[0] == "usage: appended 1, already present 0, not measured 0", out
    assert [record["slug"] for record in _records(folder)] == list(_TC_53_ACCEPTED)
    before = _sha(path)

    for value in _TC_53_REFUSED:
        code, out = _run(capsys, _append_argv(aggregate, folder, slug=value))
        text = "\n".join(out)
        assert code == 0
        assert out[0].startswith(_NOT_RECORDED), out
        assert f"{len(value)} characters" in text, text
        assert value not in text, text
        assert _sha(path) == before


# --- kit-usage-analytics#TC-57: why usage was not recorded differs per cause --------------------------------------


def test_tc_57_a_missing_a_non_json_and_an_older_aggregate_each_say_why_and_write_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-57: `--aggregate` names a missing file, a file that is not JSON, an aggregate with no
    kitUsage (an older extractor): each prints that usage was not recorded with a reason that
    differs from the others, the ledger is unchanged, exit 0. The control writes."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, _lines(_session()))
    before = _sha(path)
    older = {"schemaVersion": 9, "sessions": [{"sessionId": _SESSION_B}]}
    rows = {
        "missing": tmp_path / "no-such-aggregate.json",
        "not json": _write(tmp_path / "not-json.json", "{ this is not json"),
        "no kitUsage": _write(tmp_path / "older.json", json.dumps(older)),
        "a folder": tmp_path,
    }
    reasons: dict[str, str] = {}

    for name, aggregate in rows.items():
        code, out = _run(capsys, _append_argv(aggregate, folder))
        assert code == 0, name
        assert len(out) == 1, out
        assert out[0].startswith(_NOT_RECORDED), out
        reasons[name] = out[0]
        assert _sha(path) == before, name

    assert len(set(reasons.values())) == 4, reasons
    assert "does not exist" in reasons["missing"]
    assert "not JSON" in reasons["not json"]
    assert "kitUsage" in reasons["no kitUsage"]
    assert "could not be read" in reasons["a folder"]
    # A JSON value that is no object holds no kitUsage either, and Python's NaN is not JSON.
    for text, said in (
        ("[]", "kitUsage"),
        ("null", "kitUsage"),
        ('{"a": NaN}', "not JSON"),
    ):
        _write(tmp_path / "odd.json", text)
        _, out = _run(capsys, _append_argv(tmp_path / "odd.json", folder))
        assert said in out[0], (text, out)
        assert _sha(path) == before
    good = _one_session(tmp_path / "good.json", _SESSION_B)
    _, control = _run(capsys, _append_argv(good, folder))
    assert control[0] == "usage: appended 1, already present 0, not measured 0"
    assert _sha(path) != before


# --- one odd session never blocks the others, and a writer's refusal is a printed reason -----------

_PLANT = "zzsent"  # a planted text: it must reach neither the output nor the ledger


def _odd_session_plants() -> dict[
    str, tuple[dict[str, object], tuple[str, str] | None]
]:
    """Each plant is a `kitUsage` the ledger's gate refuses, and the edit that puts it into the
    aggregate's text when `json.dumps` cannot write it (infinity is no JSON in Python's writer)."""
    return {
        "infinite-count": (_kit_usage({"Glob": 1}), ('"Glob": 1', '"Glob": 1e999')),
        "lone-surrogate": (_kit_usage({"Glob": 1}, versions=("\ud800",)), None),
        "free-text-key": (_kit_usage({f"{_PLANT} 'free' $text": 1}), None),
        "path-in-cc": (
            _kit_usage({"Glob": 1}, versions=(f"/{_PLANT}/home",)),
            None,
        ),
    }


def test_an_odd_session_is_skipped_counted_never_printed_and_the_others_are_recorded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A `1e999` count, a lone surrogate in `ccVersions`, a counts key of free text and a Claude
    Code version that is a path: each session is skipped and counted on the skipped line, the
    other session is recorded, exit 0, and the planted text is in no output line and no ledger
    byte. The control, the same aggregate with a clean `kitUsage`, records both."""
    good = _entry_of(_SESSION_B, _kit_usage({"Bash": 1}))
    control = _repo(tmp_path / "control", ignores_usage=True)
    clean = _write(
        tmp_path / "control.json",
        json.dumps(
            {
                "schemaVersion": 10,
                "sessions": [_entry_of(_SESSION_A, _kit_usage({"Glob": 1})), good],
            }
        ),
    )
    _, controlled = _run(capsys, _append_argv(clean, control))
    assert controlled[0] == "usage: appended 2, already present 0, not measured 0"

    for name, (odd, edit) in _odd_session_plants().items():
        folder = _repo(tmp_path / name, ignores_usage=True)
        text = json.dumps(
            {"schemaVersion": 10, "sessions": [_entry_of(_SESSION_A, odd), good]}
        )
        if edit is not None:
            assert edit[0] in text, name  # guard: the edit finds its text
            text = text.replace(*edit)
        aggregate = _write(tmp_path / f"{name}.json", text)

        code, out = _run(capsys, _append_argv(aggregate, folder))

        assert code == 0, name
        assert out[0] == "usage: appended 1, already present 0, not measured 0", (
            name,
            out,
        )
        assert out[2].startswith("usage: skipped 1 aggregate entry"), (name, out)
        assert [record["session"] for record in _records(folder)] == [_SESSION_B], name
        everything = "\n".join(out) + ledger_path(folder).read_text(encoding="utf-8")
        assert _PLANT not in everything, name


def test_an_overlong_derived_entity_is_dropped_and_both_lessons_are_recorded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A `Home: skill:<name>` of 75 characters is a derived entity longer than the ledger takes:
    the item is dropped (never raised, never a reason to lose the entry), both entries are
    recorded, exit 0, and the planted name is in no output line and no ledger byte."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    long_name = f"{_PLANT}{'x' * 69}"
    assert len(long_name) == 75
    _buffer_file(
        folder,
        _entry(
            "[2026-11-04] zz long",
            {"Context": "zz-note", "Home": f"skill:{long_name}"},
        ),
        _entry("[2026-11-05] zz fine", {"Context": "zz-note", "Entity": "none"}),
    )

    first = _run(capsys, _lessons_argv(folder))
    second = _run(capsys, _lessons_argv(folder))

    assert first[0] == 0 and second[0] == 0
    assert first[1] == ["usage lessons: recorded 2, already recorded 0"], first
    assert second[1] == ["usage lessons: recorded 0, already recorded 2"], second
    records = {record["key"]: record for record in _records(folder)}
    long_key = entry_key("2026-11-04", "[2026-11-04] zz long")
    assert set(records) == {long_key, entry_key("2026-11-05", "[2026-11-05] zz fine")}
    assert records[long_key]["entities"] == ["none (derived)"]
    everything = "\n".join(first[1] + second[1])
    assert _PLANT not in everything + ledger_path(folder).read_text(encoding="utf-8")


def _writer_raising(error: Exception) -> Callable[..., NoReturn]:
    def raiser(*_args: object) -> NoReturn:
        raise error

    return raiser


def test_a_writer_that_raises_is_a_printed_reason_for_both_commands(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Belt and braces behind the candidate gate: a `RecordError`, a `ValueError`, the
    `UnicodeEncodeError` of a lone surrogate and a `RecursionError` out of the writer each end in
    one `usage not recorded` line that names only the kind of the error (its text can hold the
    offending value), exit 0, nothing written."""
    errors: tuple[Exception, ...] = (
        RecordError(f"{_PLANT} refused"),
        ValueError(f"{_PLANT} out of range"),
        UnicodeEncodeError("utf-8", "\ud800", 0, 1, f"{_PLANT} surrogates not allowed"),
        RecursionError(f"{_PLANT} deep"),
    )
    aggregate = _one_session(tmp_path / "aggregate.json")
    for error in errors:
        folder = _repo(tmp_path / type(error).__name__, ignores_usage=True)
        _buffer_file(
            folder, _entry("[2026-11-04] zz e1", {"Context": "zz", "Entity": "none"})
        )
        # Simulates a writer that raises: the candidate gate keeps the real one from doing so, and
        # this proves the guard behind it bites.
        monkeypatch.setattr(usage_commands, "append_records", _writer_raising(error))

        for argv in (_append_argv(aggregate, folder), _lessons_argv(folder)):
            code, out = _run(capsys, argv)

            assert code == 0, (error, argv)
            assert out == [
                f"{_NOT_RECORDED}the ledger writer refused the records "
                f"({type(error).__name__})"
            ], out
            assert not ledger_path(folder).exists()


# --- an empty aggregate is not an old one ---------------------------------------------------------


def test_an_aggregate_with_no_session_says_so_and_an_older_one_keeps_its_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Schema 10 or later with an empty `sessions` list and no `unmeasured` item holds no session;
    an aggregate of an older schema, or one with sessions and no `kitUsage`, was written by an
    older extractor. Nothing is written in any of them."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, "")
    before = _sha(path)
    bare = {"sessionId": _SESSION_B}
    no_session = _NOT_RECORDED + "the aggregate holds no session"
    # (aggregate, whether it is the empty one); the older reason also begins "holds no session",
    # so each row is compared whole.
    rows: dict[str, tuple[dict[str, object], bool]] = {
        "schema 10, empty": ({"schemaVersion": 10, "sessions": []}, True),
        "schema 11, empty": ({"schemaVersion": 11, "sessions": []}, True),
        "schema 9, empty": ({"schemaVersion": 9, "sessions": []}, False),
        "no schema, empty": ({"sessions": []}, False),
        "schema 9, sessions": ({"schemaVersion": 9, "sessions": [bare]}, False),
        "schema 10, no kitUsage": ({"schemaVersion": 10, "sessions": [bare]}, False),
    }

    for name, (body, is_empty) in rows.items():
        aggregate = _write(tmp_path / "aggregate.json", json.dumps(body))
        code, out = _run(capsys, _append_argv(aggregate, folder))
        assert code == 0, name
        assert len(out) == 1 and out[0].startswith(_NOT_RECORDED), (name, out)
        if is_empty:
            assert out == [no_session], (name, out)
        else:
            assert "kitUsage" in out[0] and out[0] != no_session, (name, out)
        assert _sha(path) == before, name


# --- a source that cannot be read is skipped and counted, never named -----------------------------


def _workspace_with_a_readable_hand_off(tmp_path: Path) -> Path:
    """A workspace whose `service-a` hand-off names `child-task`, and a buffer of one entry whose
    Context names it."""
    workspace = _repo(tmp_path / "workspace", ignores_usage=True)
    _write(
        workspace / "service-a" / ".ai" / "handoffs" / "2026-12-09-child-task.md",
        "Task: child-task\n",
    )
    _buffer_file(
        workspace,
        _entry("[2026-11-02] zz a", {"Context": "child-task", "Entity": "none"}),
    )
    return workspace


def _lesson_slug_of(folder: Path, heading: str) -> object:
    key = entry_key(heading[1:11], heading)
    return next(record["slug"] for record in _records(folder) if record["key"] == key)


def test_an_unreadable_child_ledger_is_skipped_counted_and_not_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#D-09: a folder inside the workspace whose ledger cannot be read (a folder stands where the
    file belongs, which raises for any user) lends no slug, and the run goes on: one line says one
    source was skipped, with no path. The readable sibling still lends its slug. The control,
    without the broken folder, prints no such line."""
    workspace = _workspace_with_a_readable_hand_off(tmp_path)
    broken = workspace / "service-b" / ".ai" / "usage" / "ledger.jsonl"
    broken.mkdir(parents=True)

    code, out = _run(capsys, _lessons_argv(workspace))

    assert code == 0
    assert out == [
        "usage lessons: recorded 1, already recorded 0",
        "usage lessons: skipped 1 unreadable source(s)",
    ]
    assert _lesson_slug_of(workspace, "[2026-11-02] zz a") == "child-task"
    text = "\n".join(out)
    assert "service-b" not in text and str(tmp_path) not in text
    broken.rmdir()
    _buffer_file(
        workspace,
        _entry("[2026-11-02] zz a", {"Context": "child-task", "Entity": "none"}),
        _entry("[2026-11-03] zz b", {"Context": "child-task", "Entity": "none"}),
    )
    _, control = _run(capsys, _lessons_argv(workspace))
    assert control == ["usage lessons: recorded 1, already recorded 1"]


@_FIFOS
def test_a_fifo_in_a_ledgers_place_is_never_opened_and_reads_as_a_ledger_that_cannot_be_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A FIFO in a ledger's place, which opening for reading waits on for ever, takes the path a
    folder there takes. A child folder's: a lessons run with a learnings buffer skips it and
    counts one unreadable source, named nowhere, and the sibling still lends its slug. The
    project's own: a lessons run and an append each refuse with their own line for a ledger they
    cannot read, its reason "not a regular file", and the FIFO is left as it is. Twin: with a
    regular file in the FIFO's place, the same lessons run records and the same append writes.
    Guard: a run that waits fails after 20 s instead of hanging."""
    workspace = _workspace_with_a_readable_hand_off(tmp_path / "child")
    child = ledger_path(workspace / "service-b")
    child.parent.mkdir(parents=True)
    os.mkfifo(child)

    with _within(20):
        code, out = _run(capsys, _lessons_argv(workspace))

    assert code == 0
    assert out == [
        "usage lessons: recorded 1, already recorded 0",
        "usage lessons: skipped 1 unreadable source(s)",
    ]
    assert _lesson_slug_of(workspace, "[2026-11-02] zz a") == "child-task"
    assert "service-b" not in "\n".join(out) and str(tmp_path) not in "\n".join(out)

    folder = _repo(tmp_path / "own", ignores_usage=True)
    _buffer_file(
        folder, _entry("[2026-11-02] zz a", {"Context": "zz-note", "Entity": "none"})
    )
    aggregate = _one_session(tmp_path / "aggregate.json")
    own = ledger_path(folder)
    own.parent.mkdir(parents=True)
    os.mkfifo(own)
    refused = (
        f"{_NOT_RECORDED}could not read {ledger_path(folder.resolve())}: "
        f"[Errno {errno.EINVAL}] not a regular file; nothing written"
    )

    for argv in (_lessons_argv(folder), _append_argv(aggregate, folder)):
        with _within(20):
            code, out = _run(capsys, argv)
        assert (code, out) == (0, [refused]), argv[1]
    assert stat.S_ISFIFO(os.lstat(own).st_mode)

    own.unlink()
    _write(own, "")
    assert _run(capsys, _lessons_argv(folder))[1] == [
        "usage lessons: recorded 1, already recorded 0"
    ]
    appended = _run(capsys, _append_argv(aggregate, folder))[1]
    assert appended[0] == "usage: appended 1, already present 0, not measured 0"


_NO_SWEEP = "days with no transcript left: not measured (no usage sweep output covers"
# Per file a usage run reads: the run, and what it says when a FIFO stands there.
_FIFO_PLACES: dict[str, tuple[str, str]] = {
    "the aggregate": (
        "append",
        f"{_NOT_RECORDED}the aggregate file could not be read: not a regular file",
    ),
    ".ai/learnings.md": ("lessons", "usage lessons: skipped 1 unreadable source(s)"),
    ".ai/learnings/b-task.md": (
        "lessons",
        "usage lessons: skipped 1 unreadable source(s)",
    ),
    f"{LEDGER_RELATIVE_PATH}.lock": (
        "lessons",
        f"[Errno {errno.EINVAL}] not a regular file; nothing written",
    ),
    ".ai/handoffs/2026-12-01-a-task.md": (
        "sweep",
        "usage sweep: hand-offs that could not be read: 1",
    ),
    ".ai/tmp/usage-sweep/status.json": ("table", _NO_SWEEP),
    ".ai/tmp/usage-sweep/aggregate.json": ("table", _NO_SWEEP),
}


@_FIFOS
@pytest.mark.parametrize("place", list(_FIFO_PLACES))
def test_a_fifo_in_the_place_of_any_file_a_usage_run_reads_is_never_waited_on(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    place: str,
) -> None:
    """Opening a FIFO for reading waits for a writer for ever, so a run that opened one never came
    back. Each run now ends, says what it could not read, and leaves the FIFO as it is; a run with
    another source still records from that one. Control: the table does not say it with a regular
    file in each place. Guard: a run that waits fails after 20 s."""
    folder, _ = _solo(tmp_path, monkeypatch)
    _store_file(folder, "a-task.md", _entry("[2026-11-02] zz a", _NOTE))
    aggregate = tmp_path / "aggregate.json"
    run, said = _FIFO_PLACES[place]
    argv = {
        "append": _append_argv(aggregate, folder),
        "lessons": _lessons_argv(folder),
        "sweep": _sweep_argv(folder),
        "table": _table_argv(folder, *_SWEEP_TABLE),
    }[run]
    fifo = aggregate if place == "the aggregate" else folder / place
    fifo.parent.mkdir(parents=True, exist_ok=True)
    if run == "table":
        since, until = _SWEEP_WINDOW
        swept = {
            "generatedFor": {"since": since, "until": until},
            "sessions": [{"startTime": "2027-01-06T09:00:00Z"}],
        }
        status = folder.joinpath(*_STATUS_PATH)
        _ledger(folder, _lines(_session()))
        _write(status, json.dumps(_status("swept", "swept")))
        _write(status.with_name("aggregate.json"), json.dumps(swept))
        assert said not in "\n".join(_run(capsys, argv)[1])
        fifo.unlink()
    os.mkfifo(fifo)

    with _within(20):
        code, out = _run(capsys, argv)

    assert code == 0
    assert said in "\n".join(out), out
    assert stat.S_ISFIFO(os.lstat(fifo).st_mode)
    if place.startswith(".ai/learnings"):
        assert out[0] == "usage lessons: recorded 1, already recorded 0"


def test_a_folder_in_a_ledgers_place_reads_not_a_regular_file_not_the_words_for_a_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder in the project's own ledger's place is a ledger that cannot be read, its reason
    "not a regular file" as for a FIFO, never the system's words for a folder: a lessons run and
    an append each refuse with their own line and the folder is left as it is."""
    folder = _repo(tmp_path / "own", ignores_usage=True)
    _buffer_file(
        folder, _entry("[2026-11-02] zz a", {"Context": "zz-note", "Entity": "none"})
    )
    aggregate = _one_session(tmp_path / "aggregate.json")
    own = ledger_path(folder)
    own.mkdir(parents=True)
    refused = (
        f"{_NOT_RECORDED}could not read {ledger_path(folder.resolve())}: "
        f"[Errno {errno.EINVAL}] not a regular file; nothing written"
    )

    for argv in (_lessons_argv(folder), _append_argv(aggregate, folder)):
        assert _run(capsys, argv) == (0, [refused]), argv[1]
    assert own.is_dir() and not list(own.iterdir())


@pytest.mark.skipif(
    sys.platform == "win32", reason="a symbolic link needs a privilege on Windows"
)
def test_a_link_in_a_ledgers_place_to_a_regular_ledger_is_followed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A link in the project's own ledger's place to a regular file elsewhere is followed: an
    append writes its record through the link into that file, the link left a link, and a second
    append reads it there as already present and writes the record that supersedes it, as for a
    regular ledger."""
    folder = _repo(tmp_path / "own", ignores_usage=True)
    aggregate = _one_session(tmp_path / "aggregate.json")
    elsewhere = _write(tmp_path / "elsewhere.jsonl", "")
    own = ledger_path(folder)
    own.parent.mkdir(parents=True)
    own.symlink_to(elsewhere)

    first_code, first = _run(capsys, _append_argv(aggregate, folder))
    second_code, second = _run(capsys, _append_argv(aggregate, folder))

    assert (first_code, first[0]) == (
        0,
        "usage: appended 1, already present 0, not measured 0",
    )
    assert (second_code, second[0]) == (
        0,
        "usage: appended 0, already present 1, not measured 0",
    )
    assert own.is_symlink()
    assert len(elsewhere.read_text(encoding="utf-8").splitlines()) == 2


@_POSIX_ONLY
def test_an_unreadable_hand_off_is_skipped_counted_and_not_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same for one hand-off note a user cannot read (mode 0): that note lends no slug, the
    readable one still does, and the line counts one source and names no path. A user who can
    read a mode-0 file (root) cannot make this plant, so the case skips there."""
    workspace = _workspace_with_a_readable_hand_off(tmp_path)
    locked = _write(
        workspace / "service-a" / ".ai" / "handoffs" / "2026-12-10-locked-task.md",
        "Task: locked-task\n",
    )
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("this user can read a mode-0 file, so the plant is readable")

        code, out = _run(capsys, _lessons_argv(workspace))
    finally:
        locked.chmod(0o644)

    assert code == 0
    assert out == [
        "usage lessons: recorded 1, already recorded 0",
        "usage lessons: skipped 1 unreadable source(s)",
    ]
    assert _lesson_slug_of(workspace, "[2026-11-02] zz a") == "child-task"
    assert "locked-task" not in "\n".join(out) and str(tmp_path) not in "\n".join(out)


@_POSIX_ONLY
def test_a_hand_off_folder_that_cannot_be_listed_is_skipped_counted_and_not_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """R22: a hand-offs folder a user cannot list (mode 0) lends no slug and is counted as one
    unreadable source, named nowhere; the readable sibling still lends its slug. A user who can
    read a mode-0 folder (root) cannot make this plant, so the case skips there."""
    workspace = _workspace_with_a_readable_hand_off(tmp_path)
    locked = workspace / "service-b" / ".ai" / "handoffs"
    _write(locked / "2026-12-10-locked-task.md", "Task: locked-task\n")
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("this user can read a mode-0 folder, so the plant is readable")

        code, out = _run(capsys, _lessons_argv(workspace))
    finally:
        locked.chmod(0o755)

    assert code == 0
    assert out == [
        "usage lessons: recorded 1, already recorded 0",
        "usage lessons: skipped 1 unreadable source(s)",
    ]
    assert _lesson_slug_of(workspace, "[2026-11-02] zz a") == "child-task"
    text = "\n".join(out)
    assert "service-b" not in text and str(tmp_path) not in text


def test_a_hand_off_saved_with_a_byte_order_mark_lends_its_slug_to_a_lesson(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The readable hand-off above, saved with a UTF-8 byte order mark before its `Task:` line,
    lends the lesson the same slug as without the mark, as the sweep reads such a note. Guard:
    read as plain UTF-8, the marked note's first line is no `Task:` line."""
    slugs: dict[str, object] = {}
    note = Path()
    for name, mark in (("plain", ""), ("marked", _BOM)):
        workspace = _workspace_with_a_readable_hand_off(tmp_path / name)
        note = workspace / "service-a" / ".ai" / "handoffs" / "2026-12-09-child-task.md"
        _write(note, mark + note.read_text(encoding="utf-8"))

        code, out = _run(capsys, _lessons_argv(workspace))

        assert code == 0 and out == ["usage lessons: recorded 1, already recorded 0"]
        slugs[name] = _lesson_slug_of(workspace, "[2026-11-02] zz a")
    assert slugs == {"plain": "child-task", "marked": "child-task"}
    assert not note.read_text(encoding="utf-8").startswith("Task:")


# --- learnings-storage-and-sharing#T17: `usage lessons` reads the store, and counts what it cannot


def _store_file(folder: Path, name: str, *entries: str) -> Path:
    """A file of the learnings store, `<folder>/.ai/learnings/<name>`, in the legacy buffer's
    grammar: a header, one `## ` section, then `entries`."""
    return _write(folder / ".ai" / "learnings" / name, _buffer(*entries))


_NOTE = {"Context": "zz-note", "Entity": "none"}
_UNREADABLE_LINE = "usage lessons: skipped 1 unreadable source(s)"


def _keys(folder: Path) -> list[object]:
    return [record["key"] for record in _records(folder)]


def test_t17_lessons_read_the_buffer_then_each_top_level_store_file_sorted_by_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """learnings-storage-and-sharing#T17: a legacy buffer of 1 entry and a store of 3 entries in a
    default file and its part file are 4 records, in the listing's order: the buffer, then
    `alpha-task--2.md` before `alpha-task.md` (`-` sorts before `.`), each file in file order.
    Beside them, five shapes no reader counts (G-4, G-5): `README.md`'s two example headings, an
    entry in `notes.txt`, one in `sub/x.md`, a fenced `### [` heading and a `### ` heading without
    `[`. Must not be 1 (the buffer alone), 3 (the store alone) or 5 to 9 (a shape counted); the
    dates are out of listing order, so a reader that sorts entries by date fails the order."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    _buffer_file(folder, _entry("[2026-11-06] zz legacy", _NOTE))
    _store_file(folder, "alpha-task--2.md", _entry("[2026-11-05] zz part", _NOTE))
    fenced = "```markdown\n### [2026-11-20] zz fenced\n- **Context**: zz-note\n```\n\n"
    _store_file(
        folder,
        "alpha-task.md",
        _entry("[2026-11-02] zz default a", _NOTE) + fenced,
        _entry("zz no bracket", _NOTE),
        _entry("[2026-11-03] zz default b", _NOTE),
    )
    _store_file(
        folder,
        "README.md",
        _entry("[2026-11-21] zz readme a", _NOTE),
        _entry("[2026-11-22] zz readme b", _NOTE),
    )
    _store_file(folder, "notes.txt", _entry("[2026-11-23] zz notes", _NOTE))
    _store_file(folder, "sub/x.md", _entry("[2026-11-24] zz nested", _NOTE))

    code, out = _run(capsys, _lessons_argv(folder))

    assert code == 0
    assert out == ["usage lessons: recorded 4, already recorded 0"]
    assert [record["entryDate"] for record in _records(folder)] == [
        "2026-11-06",
        "2026-11-05",
        "2026-11-02",
        "2026-11-03",
    ]
    assert _keys(folder) == [
        entry_key("2026-11-06", "[2026-11-06] zz legacy"),
        entry_key("2026-11-05", "[2026-11-05] zz part"),
        entry_key("2026-11-02", "[2026-11-02] zz default a"),
        entry_key("2026-11-03", "[2026-11-03] zz default b"),
    ]


def test_t17_lessons_record_a_store_without_a_buffer_and_say_when_there_is_neither(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """learnings-storage-and-sharing#T17: with no legacy buffer, a store file of 2 entries is 2
    records. A store holding only `README.md` is a store with no entry: 0 records, never "no
    store". With neither the folder nor the buffer the run says so, exits 0 and writes nothing."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    store = _store_file(
        folder,
        "alpha-task.md",
        _entry("[2026-11-02] zz a", _NOTE),
        _entry("[2026-11-03] zz b", _NOTE),
    )

    code, out = _run(capsys, _lessons_argv(folder))

    assert (code, out) == (0, ["usage lessons: recorded 2, already recorded 0"])
    written = _sha(ledger_path(folder))
    readme = _store_file(folder, "README.md", _entry("[2026-11-04] zz example", _NOTE))
    store.unlink()
    code, only_readme = _run(capsys, _lessons_argv(folder))
    assert (code, only_readme) == (0, ["usage lessons: recorded 0, already recorded 0"])
    readme.unlink()
    readme.parent.rmdir()
    code, neither = _run(capsys, _lessons_argv(folder))
    assert (code, neither) == (0, ["usage lessons: no learnings buffer or store"])
    assert _sha(ledger_path(folder)) == written


@pytest.mark.parametrize("plant", ["a store file", "the legacy buffer"])
def test_t17_a_folder_where_a_learnings_file_belongs_is_skipped_counted_and_not_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """learnings-storage-and-sharing#T17 (G-3): a folder standing where a file of the listing
    belongs cannot be read, for any user: the other files' entries are recorded, and the line that
    counts unreadable sources counts it, naming no path. The control, the folder gone, prints no
    such line."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    if plant == "a store file":
        _buffer_file(folder, _entry("[2026-11-02] zz legacy", _NOTE))
        broken = folder / ".ai" / "learnings" / "zz-broken.md"
    else:
        _store_file(folder, "alpha-task.md", _entry("[2026-11-02] zz stored", _NOTE))
        broken = folder / ".ai" / "learnings.md"
    broken.mkdir(parents=True)

    code, out = _run(capsys, _lessons_argv(folder))

    assert code == 0
    assert out == ["usage lessons: recorded 1, already recorded 0", _UNREADABLE_LINE]
    text = "\n".join(out)
    assert "zz-broken" not in text and str(tmp_path) not in text
    broken.rmdir()
    _, control = _run(capsys, _lessons_argv(folder))
    assert control == ["usage lessons: recorded 0, already recorded 1"]


def test_t17_a_file_where_the_store_folder_belongs_is_an_unreadable_store_never_no_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """learnings-storage-and-sharing#T17 (G-3, CH-35): a file where the store folder belongs is a
    store that cannot be read, one unreadable source: beside a legacy buffer the buffer's entry is
    recorded and the store is counted; with no buffer the run counts it too, and never says there
    is no store."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    buffer = _buffer_file(folder, _entry("[2026-11-02] zz legacy", _NOTE))
    _write(
        folder / ".ai" / "learnings",
        _buffer(_entry("[2026-11-03] zz in a file", _NOTE)),
    )

    code, out = _run(capsys, _lessons_argv(folder))

    assert code == 0
    assert out == ["usage lessons: recorded 1, already recorded 0", _UNREADABLE_LINE]
    buffer.unlink()
    code, alone = _run(capsys, _lessons_argv(folder))
    assert code == 0
    assert alone == ["usage lessons: recorded 0, already recorded 0", _UNREADABLE_LINE]
    assert _keys(folder) == [entry_key("2026-11-02", "[2026-11-02] zz legacy")]


@_POSIX_ONLY
@pytest.mark.parametrize("plant", ["the store folder", "a store file"])
def test_t17_a_store_part_a_user_cannot_read_is_skipped_counted_and_not_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str
) -> None:
    """learnings-storage-and-sharing#T17 (G-3, CH-35): a store folder a user cannot list (mode 0)
    is one unreadable source, and the legacy buffer's entry is still recorded; a store file a user
    cannot read (mode 0) is one too, and its readable sibling is still recorded. No path is named.
    A user who can read a mode-0 plant (root) cannot make it, so the case skips there."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    if plant == "the store folder":
        _buffer_file(folder, _entry("[2026-11-02] zz readable", _NOTE))
        _store_file(folder, "locked-task.md", _entry("[2026-11-03] zz locked", _NOTE))
        locked, mode = folder / ".ai" / "learnings", 0o755
    else:
        _store_file(folder, "alpha-task.md", _entry("[2026-11-02] zz readable", _NOTE))
        locked = _store_file(
            folder, "locked-task.md", _entry("[2026-11-03] zz locked", _NOTE)
        )
        mode = 0o644
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("this user can read a mode-0 plant, so it is readable")

        code, out = _run(capsys, _lessons_argv(folder))
    finally:
        locked.chmod(mode)

    assert code == 0
    assert out == ["usage lessons: recorded 1, already recorded 0", _UNREADABLE_LINE]
    assert _keys(folder) == [entry_key("2026-11-02", "[2026-11-02] zz readable")]
    text = "\n".join(out)
    assert "locked-task" not in text and str(tmp_path) not in text


def test_t17_an_entry_recorded_from_the_buffer_is_already_recorded_in_a_store_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """learnings-storage-and-sharing#T17: a key is made from an entry's date and heading only, so
    an entry recorded from the legacy buffer is already recorded when the same date and heading
    stand in a store file, the buffer drained. One entry in the buffer and in a store file in the
    same run is recorded once, the buffer's copy first in the listing. The control, a new store
    entry, is recorded."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    moved = _entry("[2026-11-02] zz moved", _NOTE)
    buffer = _buffer_file(folder, moved)
    assert _run(capsys, _lessons_argv(folder))[1] == [
        "usage lessons: recorded 1, already recorded 0"
    ]
    buffer.write_text(_buffer(), encoding="utf-8")
    _store_file(
        folder,
        "alpha-task.md",
        _entry("[2026-11-02] zz moved", {"Context": "zz-other"}),
    )

    _, out = _run(capsys, _lessons_argv(folder))

    assert out == ["usage lessons: recorded 0, already recorded 1"]
    both = _entry("[2026-11-03] zz both", _NOTE)
    buffer.write_text(_buffer(both), encoding="utf-8")
    _store_file(
        folder, "alpha-task.md", moved, both, _entry("[2026-11-04] zz new", _NOTE)
    )
    _, again = _run(capsys, _lessons_argv(folder))
    assert again == ["usage lessons: recorded 2, already recorded 2"]
    assert _keys(folder) == [
        entry_key("2026-11-02", "[2026-11-02] zz moved"),
        entry_key("2026-11-03", "[2026-11-03] zz both"),
        entry_key("2026-11-04", "[2026-11-04] zz new"),
    ]


@pytest.mark.parametrize(
    ("plant", "reason"),
    [
        ("a store file", "a learnings store file is not valid UTF-8"),
        ("the legacy buffer", "the learnings buffer is not valid UTF-8"),
    ],
)
def test_t17_a_learnings_file_that_is_not_utf_8_keeps_todays_refusal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str, reason: str
) -> None:
    """learnings-storage-and-sharing#T17 (G-3: undecodable bytes keep today's handling): a file of
    the listing that is not valid UTF-8 is today's refusal, whatever the other files hold: one
    line naming which kind of file, no path, and nothing written. The control, the bytes fixed,
    records both entries."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    legacy = _buffer_file(folder, _entry("[2026-11-02] zz legacy", _NOTE))
    stored = _store_file(
        folder, "alpha-task.md", _entry("[2026-11-03] zz stored", _NOTE)
    )
    bad = stored if plant == "a store file" else legacy
    good = bad.read_bytes()
    bad.write_bytes(good + b"- **Finding**: \xff\xfe\n")

    code, out = _run(capsys, _lessons_argv(folder))

    assert (code, out) == (0, [f"{_NOT_RECORDED}{reason}"])
    assert not ledger_path(folder).exists()
    bad.write_bytes(good)
    _, control = _run(capsys, _lessons_argv(folder))
    assert control == ["usage lessons: recorded 2, already recorded 0"]


# --- the cases that could not fail: a held lock, and a not-measured record ----------------------


@_POSIX_ONLY
def test_a_lock_held_past_the_wait_is_a_printed_reason_not_a_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], child: list[str]
) -> None:
    """`usage append` while another process holds the ledger lock for 8 s: it waits the lock's
    5 s, prints the lock reason, exits 0 and leaves the ledger byte for byte as it was. A
    command that raised on the refused lock would exit 2."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    path = _ledger(folder, _lines(_session(_SESSION_B, slug="other-task")))
    before = _sha(path)
    aggregate = _one_session(tmp_path / "aggregate.json")
    holder = _holder(child, folder, 8.0)
    try:
        # Guard: the helper holds the lock, so a non-blocking take from here fails.
        assert not _lock_is_free(lock_path(folder))
        started = time.monotonic()
        code, out = _run(capsys, _append_argv(aggregate, folder))
        waited = time.monotonic() - started
    finally:
        holder.kill()
        holder.wait()

    assert code == 0
    assert len(out) == 1, out
    assert out[0].startswith(_NOT_RECORDED + "another writer held the ledger lock"), out
    assert str(lock_path(folder)) in out[0]
    assert waited >= LOCK_TIMEOUT_SECONDS
    assert _sha(path) == before


def test_a_session_with_only_a_not_measured_record_is_new_when_it_is_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A ledger holding only a `measured: false` record of (C, slug) has no row for it: a measured
    C under the same slug is appended, not already present. Then it is already present."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    _ledger(folder, _lines(_session(_SESSION_C, slug=_TASK, measured=False)))
    aggregate = _aggregate(
        tmp_path / "aggregate.json", [_entry_of(_SESSION_C, _kit_usage({"Bash": 1}))]
    )

    _, first = _run(capsys, _append_argv(aggregate, folder))

    assert first[0] == "usage: appended 1, already present 0, not measured 0"
    assert len(_records(folder)) == 2
    assert newest_session_records(_records(folder))[(_SESSION_C, _TASK)]["measured"]
    _, again = _run(capsys, _append_argv(aggregate, folder))
    assert again[0] == "usage: appended 0, already present 1, not measured 0"


# --- kit-usage-analytics#TC-87: nothing the operator typed reaches the ledger ----------------------------------------

_EXTRACTOR = (
    Path(__file__).resolve().parents[1]
    / "plugins"
    / "core"
    / "skills"
    / "task-learnings"
    / "scripts"
    / "extract_sessions.py"
)
_FIELDS_OF_TYPE: dict[str, tuple[str, ...]] = {
    "session": SESSION_FIELDS,
    "lesson": LESSON_FIELDS,
}


def _leaks(ledger_bytes: bytes, folder: Path) -> list[str]:
    """Each planted string, and each part of the temporary folder's path, that the bytes hold.
    A part of fewer than 4 characters (a short `--basetemp` such as `t`) is left out: it occurs in
    ordinary words of any record, so holding it proves nothing about a leak."""
    parts = (folder.name, folder.parent.name)
    forbidden = ("zzsent", str(folder), *(part for part in parts if len(part) >= 4))
    return [text for text in forbidden if text.encode() in ledger_bytes]


def _transcript_rows(folder: Path) -> list[dict[str, object]]:
    """A synthetic session: an operator turn, a Bash command with an argument and a path, a
    Workflow run, and the results."""
    command = f"echo done --name zzsent-arg {folder}/zzsent-user/file.txt"
    version = {"version": "9.9.1"}

    def call(
        call_id: str, name: str, tool_input: dict[str, object], at: str
    ) -> dict[str, object]:
        block = {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
        return {
            "type": "assistant",
            "message": {"content": [block]},
            "timestamp": f"2026-12-10T10:00:{at}Z",
            **version,
        }

    def result(call_id: str, at: str) -> dict[str, object]:
        block = {"type": "tool_result", "tool_use_id": call_id, "content": "ok"}
        return {
            "type": "user",
            "message": {"content": [block]},
            "timestamp": f"2026-12-10T10:00:{at}Z",
            **version,
        }

    return [
        {
            "type": "user",
            "message": {"role": "user", "content": "please do the task zzsent-message"},
            "origin": {"kind": "human"},
            "turnOrigin": "human",
            "promptSource": "sdk",
            "timestamp": "2026-12-10T10:00:00Z",
            **version,
        },
        call("t1", "Bash", {"command": command}, "10"),
        result("t1", "11"),
        call("w1", "Workflow", {"name": "zzsent-run-build"}, "20"),
        result("w1", "21"),
    ]


def test_tc_87_no_planted_string_and_no_part_of_the_temporary_path_reach_the_ledger(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-87: a synthetic store holds an operator turn with `zzsent-message`, a Bash command with
    the argument `--name zzsent-arg` and a path under this test's temporary folder, a Workflow run
    named `zzsent-run-build` and a buffer entry headed `zzsent-heading`. The real extractor, then
    `usage append`, then `usage lessons`: no `zzsent` string and no part of the temporary folder's
    path is in the ledger's bytes, each record's keys are within the field list of its type, the
    counts are not empty, and the heading's entry has a lesson record."""
    # The Workflow-run assertion (the run counted under kind `build`) lands with T7, whose
    # extractor counts Workflow runs; this build's extractor counts the call under `tools` only.
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    store = tmp_path / "store"
    _write(
        store / f"{_SESSION_A}.jsonl",
        "".join(json.dumps(row) + "\n" for row in _transcript_rows(tmp_path)),
    )
    ran = subprocess.run(
        [sys.executable, "-B", str(_EXTRACTOR), str(store), "out"],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr
    aggregate = folder / "out" / "aggregate.json"
    heading = "[2026-12-10] zzsent-heading"
    _buffer_file(
        folder, _entry(heading, {"Context": _TASK, "Finding": "zz", "Entity": "none"})
    )

    appended = _run(capsys, _append_argv(aggregate, folder))
    lessons = _run(capsys, _lessons_argv(folder))

    assert appended[0] == 0 and lessons[0] == 0
    assert appended[1][0] == "usage: appended 1, already present 0, not measured 0"
    assert lessons[1] == ["usage lessons: recorded 1, already recorded 0"]
    raw = ledger_path(folder).read_bytes()
    assert _leaks(raw, tmp_path) == []
    records = _records(folder)
    assert [record["type"] for record in records] == ["session", "lesson"]
    for record in records:
        assert set(record) <= set(_FIELDS_OF_TYPE[_text_of(record, "type")]), record
    counts = cast(dict[str, object], records[0]["counts"])
    tools = cast(dict[str, object], counts["tools"])
    assert tools["main"] == {"Bash": 1, "Workflow": 1}  # the guard: counted, not empty
    assert records[1]["key"] == entry_key("2026-12-10", heading)
    # Guard: the scan finds a planted string and planted parts of the path.
    assert _leaks(b'{"x": "zzsent-arg"}', tmp_path) == ["zzsent"]
    assert _leaks(f'{{"x": "{tmp_path.name}"}}'.encode(), tmp_path) == [tmp_path.name]
    assert str(tmp_path) in _leaks(f'{{"x": "{tmp_path}"}}'.encode(), tmp_path)
    # Guard: the plants were in the store the extractor read.
    stored = (store / f"{_SESSION_A}.jsonl").read_text(encoding="utf-8")
    assert all(
        plant in stored
        for plant in ("zzsent-message", "zzsent-arg", "zzsent-run-build", "zzsent-user")
    )


def test_a_key_may_start_with_a_dot_a_colon_or_a_dash_but_never_with_a_slash() -> None:
    """The names a shell or a model can write (`.`, `:`, `--help`, `-x`) are names, and the
    producer's own phrase for an unreadable registry (capital TOML) is a reason; a path, a home
    shorthand and a parent step are refused."""
    for name in (".", ":", "--help", "-x", ".venv-python"):
        assert usage_ledger.counts_problem({"programs": {name: {"main": 1}}}) is None, (
            name
        )
    for name in ("/x", "~", "..", "a/../b", "~/x"):
        assert (
            usage_ledger.counts_problem({"programs": {name: {"main": 1}}}) is not None
        ), name
    reason = {"registry": "not read", "registryReason": "manifest not valid TOML"}
    assert usage_ledger.counts_problem(reason) is None


# --- the ledger read through `usage table` (kit-usage-analytics#TC-40 to kit-usage-analytics#TC-42, kit-usage-analytics#TC-52) -------------------------------
#
# These cases append with the real `usage append` and read with the real `usage table`, whose
# Markdown they read by row: a tool's row in the context tables, Coverage's lines.

_WINDOW = ("--since", "2026-12-01", "--until", "2026-12-31")


def _table_argv(folder: Path, *window: str) -> list[str]:
    return ["usage", "table", "--project", str(folder), *(window or _WINDOW)]


def _md_row(lines: Sequence[str], first: str) -> list[str]:
    """The one Markdown table row whose first cell is `first`, as its cells."""
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in lines
        if line.startswith("|")
    ]
    found = [row for row in rows if row[0] == first]
    assert len(found) == 1, (first, found)
    return found[0]


# A day inside `_WINDOW`, for each record these cases append: with none of its own, `usage append`
# dates a record on the day of the run, which the window does not hold after its last day.
_DAY_IN_WINDOW = "2026-12-15T09:00:00Z"


def _bash_aggregate(path: Path, bash: int, session: str = _SESSION_A) -> Path:
    entry = {
        **_entry_of(session, _kit_usage({"Bash": bash})),
        "startTime": _DAY_IN_WINDOW,
    }
    return _aggregate(path, [entry])


def test_tc_40_a_close_after_a_handoff_supersedes_it_in_the_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-40: append A as `handoff` with Bash 2, then as `close` with Bash 5: the file holds 2
    records and the table counts A's Bash as 5, not 7 (a sum) and not 2 (the first)."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    two = _bash_aggregate(tmp_path / "two.json", 2)
    five = _bash_aggregate(tmp_path / "five.json", 5)

    _run(capsys, _append_argv(two, folder, event="handoff"))
    _run(capsys, _append_argv(five, folder, event="close"))
    code, lines = _run(capsys, _table_argv(folder))

    assert code == 0
    assert len(_records(folder)) == 2
    assert _md_row(lines, "Bash")[1] == "5"
    assert "- sessions measured: 1; not measured: 0" in lines


def test_tc_41_a_measured_false_record_supersedes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-41: A's `close` record with Bash 5, then A again with `measured: false`: the file holds
    the new record (the positive), the append prints appended 0, already present 0, not measured
    1, and the table still counts 5, with A measured."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    _run(capsys, _append_argv(_bash_aggregate(tmp_path / "five.json", 5), folder))
    gone = _aggregate(
        tmp_path / "gone.json",
        [],
        [
            {
                "sessionId": _SESSION_A,
                "reason": "no transcript",
                "startTime": _DAY_IN_WINDOW,
            }
        ],
    )

    _, appended = _run(capsys, _append_argv(gone, folder))
    _, lines = _run(capsys, _table_argv(folder))

    records = _records(folder)
    assert [record["measured"] for record in records] == [True, False]
    assert appended[0] == "usage: appended 0, already present 0, not measured 1"
    assert _md_row(lines, "Bash")[1] == "5"
    assert "- sessions measured: 1; not measured: 0" in lines


def test_tc_42_one_session_under_two_slugs_keeps_both_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-42: A appended for `sample-task`, then for `other-task`: both rows are read, neither
    supersedes the other; the session counts once in the totals (Bash 1)."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    aggregate = _bash_aggregate(tmp_path / "one.json", 1)

    _run(capsys, _append_argv(aggregate, folder, slug="sample-task"))
    _run(capsys, _append_argv(aggregate, folder, slug="other-task"))
    _, lines = _run(capsys, _table_argv(folder))

    assert set(newest_session_records(_records(folder))) == {
        (_SESSION_A, "sample-task"),
        (_SESSION_A, "other-task"),
    }
    assert _md_row(lines, "Bash")[1:] == [
        "1",
        "0",
        "0",
        "2: other-task (1), sample-task (1)",
    ]


def test_tc_52_a_record_of_an_unknown_version_is_counted_and_the_append_still_writes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-52: a record with `"v": 99`: the table skips and counts it (1 of an unknown version,
    never read as 0 uses), and `usage append` then writes, the line being one JSON object."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    future = {**_session(), "v": 99}
    _ledger(folder, _lines(future))

    _, lines = _run(capsys, _table_argv(folder))
    _, appended = _run(capsys, _append_argv(_one_session(tmp_path / "a.json"), folder))

    assert (
        "- ledger lines not counted: malformed 0, of an unknown version 1, of an unknown "
        "shape 0" in lines
    )
    assert appended[0] == "usage: appended 1, already present 0, not measured 0"
    assert len(read_ledger(folder).records) == 1


# --- `usage sweep` (kit-usage-analytics#UC-03 steps 1 to 4) ----------------------------------------------------------
#
# The sweep runs the REAL extractor as a subprocess on a synthetic store. The store lives in a
# fake home: HOME (and USERPROFILE) are set with `monkeypatch.setenv`, an input the extractor
# reads, and its folder is named by the extractor's own path encoding, loaded by path.

_S1 = "11111111-1111-4111-8111-111111111111"
_S2 = "22222222-2222-4222-8222-222222222222"
_S3 = "33333333-3333-4333-8333-333333333333"
_S4 = "44444444-4444-4444-8444-444444444444"
_S5 = "55555555-5555-4555-8555-555555555555"
_S6 = "66666666-6666-4666-8666-666666666666"
_SWEEP_WINDOW = ("2027-01-04", "2027-01-17")


@functools.cache
def _extractor() -> ModuleType:
    """The session extractor, imported by path without leaving bytecode in the payload."""
    spec = importlib.util.spec_from_file_location("extract_sessions_sweep", _EXTRACTOR)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def _store(home: Path, folder: Path) -> Path:
    """`folder`'s session store under `home`, named as the extractor names it."""
    encode = cast(Callable[[Path], str], _extractor()._encode_repo_path)
    store = home / ".claude" / "projects" / encode(folder.resolve())
    store.mkdir(parents=True, exist_ok=True)
    return store


def _stored(
    store: Path, session: str, day: str, tools: Sequence[str] = ("Bash",)
) -> None:
    """A synthetic transcript: one operator turn on `day`, then one call of each tool."""
    version = {"version": "9.9.1"}
    rows: list[dict[str, object]] = [
        {
            "type": "user",
            "message": {"role": "user", "content": "zz task"},
            "origin": {"kind": "human"},
            "turnOrigin": "human",
            "promptSource": "sdk",
            "timestamp": f"{day}T10:00:00Z",
            **version,
        }
    ]
    no_input: dict[str, object] = {}
    shell_input: dict[str, object] = {
        "command": "true"
    }  # a Bash call with no text is an unknown shape
    for number, tool in enumerate(tools):
        call = f"t{number}"
        use: dict[str, object] = {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": call,
                        "name": tool,
                        "input": shell_input if tool == "Bash" else no_input,
                    }
                ]
            },
            "timestamp": f"{day}T10:01:{number:02d}Z",
            **version,
        }
        result: dict[str, object] = {
            "type": "user",
            "message": {
                "content": [
                    {"type": "tool_result", "tool_use_id": call, "content": "ok"}
                ]
            },
            "timestamp": f"{day}T10:02:{number:02d}Z",
            **version,
        }
        rows += [use, result]
    _write(store / f"{session}.jsonl", "".join(json.dumps(row) + "\n" for row in rows))


def _handoff_note(folder: Path, name: str, task: str, sessions: Sequence[str]) -> Path:
    text = f"# Hand-off\n\nTask: {task}\nSessions: {', '.join(sessions)}\n\n## Scope\n"
    return _write(folder / ".ai" / "handoffs" / f"{name}.md", text)


@dataclass(frozen=True)
class _Workspace:
    """Workspace W with repository R inside, both ignoring `.ai/usage/`, and the fake home."""

    w: Path
    r: Path
    home: Path


def _workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Workspace:
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    w = _repo(tmp_path / "ws", ignores_usage=True)
    r = _repo(w / "repo-r", ignores_usage=True)
    return _Workspace(w, r, home)


def _sweep_argv(folder: Path, since: str = "", until: str = "") -> list[str]:
    return [
        "usage",
        "sweep",
        "--project",
        str(folder),
        "--since",
        since or _SWEEP_WINDOW[0],
        "--until",
        until or _SWEEP_WINDOW[1],
    ]


def _extracted(folder: Path, since: str, until: str) -> Path:
    """The aggregate the extractor writes of `folder` over a window, as a close reads its own. The
    one a sweep leaves behind holds dates only."""
    place = usage_sweep.sweep_place(folder, ".")
    place = dataclasses.replace(place, output=place.kit / ".ai" / "tmp" / "close")
    run = usage_sweep.run_extractor(folder, place, ("--since", since, "--until", until))
    assert run.state is usage_sweep.RunState.SWEPT, run
    return place.output / "aggregate.json"


def _rows_of(folder: Path) -> set[tuple[str, str, str]]:
    """(session, slug, event) of every record of `folder`'s ledger."""
    return {
        (_text_of(r, "session"), _text_of(r, "slug"), _text_of(r, "event"))
        for r in _records(folder)
    }


def _tc_59(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Workspace:
    """kit-usage-analytics#TC-59's workspace: S1 and S2 in W's store, S1 named by R's hand-off; S3 and S6 in R's
    store, S3 with a row in R's ledger."""
    space = _workspace(tmp_path, monkeypatch)
    w_store, r_store = _store(space.home, space.w), _store(space.home, space.r)
    _stored(w_store, _S1, "2027-01-08")
    _stored(w_store, _S2, "2027-01-09")
    _stored(r_store, _S3, "2027-01-10")
    _stored(r_store, _S6, "2027-01-11")
    _handoff_note(space.r, "2027-01-08-sample-task", "sample-task", [_S1])
    _ledger(space.r, _lines(_session(_S3, slug="third-task")))
    return space


def test_tc_59_the_sweep_records_each_stores_sessions_in_that_folders_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-59: W's ledger gains S1 under `sample-task` (R's hand-off names it) and S2 under
    `unattributed`, both event `sweep`; R's ledger gains nothing for S3 (it has a row) and S6
    under `unattributed`; W's ledger has no S6 and R's no S1. Counted by hand: W found 2,
    appended 2 (attributed 1, unattributed 1); R found 2, appended 1, covered 1."""
    space = _tc_59(tmp_path, monkeypatch)

    code, out = _run(capsys, _sweep_argv(space.w))

    assert code == 0
    assert _rows_of(space.w) == {
        (_S1, "sample-task", "sweep"),
        (_S2, UNATTRIBUTED, "sweep"),
    }
    assert _rows_of(space.r) == {
        (_S3, "third-task", "close"),
        (_S6, UNATTRIBUTED, "sweep"),
    }
    assert out == [
        "usage sweep: .: sessions found 2 (measured 2, not measured 0); appended 2 "
        "record(s) (attributed 1, unattributed 1); already covered 0; records not counted 0; "
        "names unmapped 0",
        "usage sweep: repo-r: sessions found 2 (measured 2, not measured 0); appended 1 "
        "record(s) (attributed 0, unattributed 1); already covered 1; records not counted 0; "
        "names unmapped 0",
        "usage sweep: total: folders swept 2, skipped 0, not measured 0; sessions found 4 "
        "(measured 4, not measured 0); appended 3 record(s) (attributed 1, unattributed 2); "
        "already covered 1; records not counted 0; names unmapped 0",
    ]
    (s1,) = [r for r in _records(space.w) if r["session"] == _S1]
    assert list(s1) == list(SESSION_FIELDS)
    assert (s1["measured"], s1["kit"], s1["cc"], s1["date"]) == (
        True,
        __version__,
        ["9.9.1"],
        "2027-01-08",
    )
    counts = cast(dict[str, object], s1["counts"])
    assert counts["tools"] == {"main": {"Bash": 1}, "agent": {}, "workflow": {}}
    assert "ccVersions" not in counts and "notCounted" not in counts


def test_tc_60_a_session_two_hand_offs_name_gets_a_row_per_slug(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-60: S4, in W's store, named by `sample-task` in R's hand-offs and `other-task` in W's
    own: two rows for S4 in W's ledger, appended as 2 attributed records."""
    space = _workspace(tmp_path, monkeypatch)
    _stored(_store(space.home, space.w), _S4, "2027-01-08")
    _handoff_note(space.r, "2027-01-08-sample-task", "sample-task", [_S4])
    _handoff_note(space.w, "2027-01-09-other-task", "other-task", [_S2, _S4])

    _, out = _run(capsys, _sweep_argv(space.w))

    assert _rows_of(space.w) == {
        (_S4, "sample-task", "sweep"),
        (_S4, "other-task", "sweep"),
    }
    assert "appended 2 record(s) (attributed 2, unattributed 0)" in out[0], out


def test_tc_61_a_task_value_that_is_no_slug_is_skipped_and_only_its_length_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-61: a hand-off with `Task: Zzsent_Task` (11 characters) naming S5, no other hand-off:
    S5 goes under `unattributed`; the output holds the length, never the text."""
    space = _workspace(tmp_path, monkeypatch)
    _stored(_store(space.home, space.w), _S5, "2027-01-08")
    _handoff_note(space.w, "2027-01-08-zz", "Zzsent_Task", [_S5])

    _, out = _run(capsys, _sweep_argv(space.w))

    text = "\n".join(out)
    assert _rows_of(space.w) == {(_S5, UNATTRIBUTED, "sweep")}
    assert (
        "usage sweep: hand-off Task: values that are no task slug, skipped: 1 (lengths 11)"
        in out
    )
    assert "Zzsent" not in text and "zzsent" not in text.lower()


def test_tc_62_a_folder_with_no_session_store_is_named_and_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-62: R has no session store: R is named as skipped, W is swept, and R gets no ledger."""
    space = _workspace(tmp_path, monkeypatch)
    _stored(_store(space.home, space.w), _S1, "2027-01-08")

    code, out = _run(capsys, _sweep_argv(space.w))

    assert code == 0
    assert "usage sweep: repo-r: skipped: no session store of its own" in out
    assert out[-1].startswith(
        "usage sweep: total: folders swept 1, skipped 1, not measured 0"
    )
    assert _rows_of(space.w) == {(_S1, UNATTRIBUTED, "sweep")}
    assert not ledger_path(space.r).exists()


def test_the_no_store_marker_is_the_extractors_own_refusal(tmp_path: Path) -> None:
    """The sweep tells "no store" from a failure by the extractor's refusal text: the refusal of
    `_derive_session_dir` holds `NO_STORE_MARKER`; the positive, a folder with a store, gets it."""
    derive = cast(Callable[..., Path], _extractor()._derive_session_dir)
    folder, home = tmp_path / "folder", tmp_path / "home"
    folder.mkdir()
    with pytest.raises(SystemExit) as refused:
        derive(cwd=folder, home=home)
    assert usage_sweep.NO_STORE_MARKER in str(refused.value.code)
    store = _store(home, folder)
    assert derive(cwd=folder.resolve(), home=home) == store


def test_the_sweep_runs_the_extractor_beside_its_package() -> None:
    """Decision: the plugin root holds `src/`, the package's parent, beside `skills/`, so the
    sweep's extractor is this checkout's (and an installed plugin's own)."""
    assert usage_sweep.EXTRACTOR == _EXTRACTOR
    assert usage_sweep.EXTRACTOR.is_file()


def _stand_in(tmp_path: Path, target: Path, action: str) -> Path:
    """A script that does `action` when its working folder is `target`, then (if it is still
    running) runs the real extractor with its own arguments."""
    script = (
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        f"if Path.cwd().resolve() == Path({str(target.resolve())!r}):\n"
        f"    {action}\n"
        f"sys.exit(subprocess.call([sys.executable, '-B', {str(_EXTRACTOR)!r}, *sys.argv[1:]]))\n"
    )
    return _write(tmp_path / "stand_in.py", script)


def test_tc_63_a_failing_extractor_marks_its_folder_not_measured_and_the_rest_go_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-63: the extractor exits 3 in W: W reads not measured with the reason and gets nothing;
    R is swept; exit 0."""
    space = _tc_59(tmp_path, monkeypatch)
    # Replaced to prove the guard bites: a stand-in that fails in W only.
    monkeypatch.setattr(
        usage_sweep, "EXTRACTOR", _stand_in(tmp_path, space.w, "sys.exit(3)")
    )

    code, out = _run(capsys, _sweep_argv(space.w))

    assert code == 0
    assert (
        "usage sweep: .: not measured: the extractor exited 3; nothing appended" in out
    )
    assert not ledger_path(space.w).exists()
    assert (_S6, UNATTRIBUTED, "sweep") in _rows_of(space.r)
    assert out[-1].startswith(
        "usage sweep: total: folders swept 1, skipped 0, not measured 1"
    )


def test_tc_64_an_extractor_past_its_time_marks_its_folder_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-64: the limit lowered to 1 s and the extractor sleeping 5 s in W: as kit-usage-analytics#TC-63."""
    space = _tc_59(tmp_path, monkeypatch)
    # Replaced to prove the guard bites: a lower limit and a stand-in that overruns it in W.
    monkeypatch.setattr(usage_sweep, "EXTRACTOR_TIMEOUT_SECONDS", 1.0)
    monkeypatch.setattr(
        usage_sweep, "EXTRACTOR", _stand_in(tmp_path, space.w, "time.sleep(5)")
    )

    code, out = _run(capsys, _sweep_argv(space.w))

    assert code == 0
    assert (
        "usage sweep: .: not measured: the extractor did not finish within 1 s; nothing "
        "appended" in out
    )
    assert not ledger_path(space.w).exists()
    assert (_S6, UNATTRIBUTED, "sweep") in _rows_of(space.r)


def test_tc_65_the_extractor_writes_under_the_folder_never_the_working_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-65: run from an empty working folder: the output lands under W/.ai/tmp/usage-sweep/
    and the working folder stays empty."""
    space = _workspace(tmp_path, monkeypatch)
    _stored(_store(space.home, space.w), _S1, "2027-01-08")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    _run(capsys, _sweep_argv(space.w))

    assert (space.w / ".ai" / "tmp" / "usage-sweep" / "aggregate.json").is_file()
    assert list(elsewhere.iterdir()) == []


def test_tc_97_a_close_that_lands_while_the_extractor_runs_keeps_the_session_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-97: kit-usage-analytics#TC-59's workspace; the extractor stand-in first runs `usage append` for S2 under
    `sample-task`, then the real extractor. W's ledger holds S2 under `sample-task` only, with no
    `sweep` record: the sweep re-read the ledger under the lock (kit-usage-analytics#CH-12). S1 is still swept."""
    space = _tc_59(tmp_path, monkeypatch)
    aggregate = _aggregate(
        tmp_path / "s2.json", [_entry_of(_S2, _kit_usage({"Bash": 1}))]
    )
    close = [
        sys.executable,
        "-B",
        "-m",
        "lemmi_ai_kit",
        *_append_argv(aggregate, space.w),
    ]
    # Replaced to prove the guard bites: a close lands between the extractor's start and the
    # sweep's append.
    monkeypatch.setattr(
        usage_sweep,
        "EXTRACTOR",
        _stand_in(tmp_path, space.w, f"subprocess.run({close!r}, check=True)"),
    )

    _, out = _run(capsys, _sweep_argv(space.w))

    assert [row for row in _rows_of(space.w) if row[0] == _S2] == [
        (_S2, "sample-task", "close")
    ]
    assert (_S1, "sample-task", "sweep") in _rows_of(space.w)
    assert "already covered 1" in out[0], out


def test_a_session_with_only_a_measured_false_record_is_still_swept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#UC-03 s2, kit-usage-analytics#CH-12: S1's only record is `measured: false`: the sweep appends its measured
    record; a second sweep finds it covered and appends nothing (the file is unchanged)."""
    space = _workspace(tmp_path, monkeypatch)
    _stored(_store(space.home, space.w), _S1, "2027-01-08")
    _ledger(space.w, _lines(_session(_S1, slug=UNATTRIBUTED, measured=False)))

    _, first = _run(capsys, _sweep_argv(space.w))
    before = _sha(ledger_path(space.w))
    _, second = _run(capsys, _sweep_argv(space.w))

    assert (
        "appended 1 record(s) (attributed 0, unattributed 1); already covered 0"
        in first[0]
    )
    assert (
        "appended 0 record(s) (attributed 0, unattributed 0); already covered 1"
        in second[0]
    )
    assert _sha(ledger_path(space.w)) == before


def test_tc_58_each_step_only_appends_and_the_sweeps_clearing_leaves_the_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-58: a store of A and B, a hand-off naming A, a buffer entry not yet recorded; the
    appends cover A. `append handoff`, `append close`, `usage lessons`, `usage sweep`: after each
    the file is longer and the bytes before it are its prefix (kit-usage-analytics#NFR-03 c). The sweep cleared its
    output folder of an older run (the planted transcript and aggregate are gone) and the ledger
    is still a prefix-extension (kit-usage-analytics#NFR-03 f). The sweep wrote B only."""
    space = _workspace(tmp_path, monkeypatch)
    store = _store(space.home, space.w)
    _stored(store, _SESSION_A, "2027-01-08")
    _stored(store, _SESSION_B, "2027-01-09")
    _handoff_note(space.w, "2027-01-08-sample-task", "sample-task", [_SESSION_A])
    _buffer_file(
        space.w,
        _entry("[2027-01-08] zz entry", {"Context": "sample-task", "Entity": "none"}),
    )
    old = space.w / ".ai" / "tmp" / "usage-sweep"
    _write(old / "sessions" / "old.md", "an older run\n")
    _write(old / "aggregate.json", "{}")
    aggregate = _bash_aggregate(tmp_path / "a.json", 1)
    steps = [
        _append_argv(aggregate, space.w, event="handoff"),
        _append_argv(aggregate, space.w, event="close"),
        _lessons_argv(space.w),
        _sweep_argv(space.w),
    ]
    path = ledger_path(space.w)

    for argv in steps:
        before = path.read_bytes() if path.exists() else b""
        code, _ = _run(capsys, argv)
        after = path.read_bytes()
        assert code == 0 and len(after) > len(before) and after.startswith(before), argv

    assert not (old / "sessions" / "old.md").exists()
    sweeps = [r for r in _records(space.w) if r.get("event") == "sweep"]
    assert [(r["session"], r["slug"]) for r in sweeps] == [(_SESSION_B, UNATTRIBUTED)]


def test_tc_75_days_with_no_transcript_are_named_and_counted_from_the_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-75: ledger records for 2027-01-04 to 2027-01-06; the store holds transcripts from
    2027-01-07 only. Sweep, then the table for 2027-01-04 to 2027-01-17: those three days are
    counted from the ledger (3 + 2 sessions measured) and named as days with no transcript."""
    space = _workspace(tmp_path, monkeypatch)
    store = _store(space.home, space.w)
    _stored(store, _S1, "2027-01-07")
    _stored(store, _S2, "2027-01-09")
    old = [
        session_record(
            session=session,
            slug="sample-task",
            event="close",
            date=day,
            at=f"{day}T12:00:00Z",
            measured=True,
            kit="0.0.0-test",
            cc=["9.9.1"],
            counts={"tools": {"main": {"Bash": 1}}},
            not_counted={},
        )
        for session, day in (
            (_S3, "2027-01-04"),
            (_S4, "2027-01-05"),
            (_S5, "2027-01-06"),
        )
    ]
    _ledger(space.w, _lines(*old))

    _run(capsys, _sweep_argv(space.w))
    _, lines = _run(
        capsys, _table_argv(space.w, "--since", "2027-01-04", "--until", "2027-01-17")
    )

    assert (
        "- days with no transcript left (counted from ledger records only): 2027-01-04 to "
        "2027-01-06" in lines
    )
    assert "- sessions measured: 5; not measured: 0" in lines
    # Two folders, so a line each; R has no session store, a fact and not a gap.
    assert "- days with no data (not measured), folder .: none" in lines
    assert "- days with no data (not measured), folder repo-r: none" in lines
    assert "- no session store (folder repo-r)" in lines


def test_tc_76_with_no_ledger_the_table_is_this_runs_and_names_where_the_ledger_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-76: no ledger file; the store's sessions start on 2027-01-11. Sweep, then the table for
    2027-01-04 to 2027-01-17: built from this run's records (2 sessions), Coverage states
    `ledger: none before 2027-01-11`, and 2027-01-04 to 2027-01-10 read not measured."""
    space = _workspace(tmp_path, monkeypatch)
    store = _store(space.home, space.w)
    _stored(store, _S1, "2027-01-11")
    _stored(store, _S2, "2027-01-13")
    assert not ledger_path(space.w).exists()

    _run(capsys, _sweep_argv(space.w))
    _, lines = _run(
        capsys, _table_argv(space.w, "--since", "2027-01-04", "--until", "2027-01-17")
    )

    assert "- ledger: none before 2027-01-11 (folder .)" in lines
    assert (
        "- days with no data (not measured), folder .: 2027-01-04 to 2027-01-10"
        in lines
    )
    assert "- sessions measured: 2; not measured: 0" in lines
    assert _md_row(lines, "Bash")[1] == "2"


def test_since_after_until_and_a_date_that_does_not_parse_are_usage_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Decision 1: `--since` after `--until` exits 2 and writes nothing; a date that does not
    parse is argparse's usage error (exit 2). The control, an equal pair, runs (exit 0)."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    for command in ("sweep", "table"):
        code, out = _run(
            capsys,
            [
                "usage",
                command,
                "--project",
                str(folder),
                "--since",
                "2027-01-10",
                "--until",
                "2027-01-04",
            ],
        )
        assert code == 2 and out == [
            "error: --since 2027-01-10 is after --until 2027-01-04"
        ]
        for bad in ("2027-1-4", "2027-02-30", "today"):
            with pytest.raises(SystemExit) as refused:
                main(
                    [
                        "usage",
                        command,
                        "--project",
                        str(folder),
                        "--since",
                        bad,
                        "--until",
                        "2027-01-04",
                    ]
                )
            assert refused.value.code == 2
            assert "not a calendar date" in capsys.readouterr().err
    assert not (folder / ".ai").exists()
    code, _ = _run(
        capsys, _table_argv(folder, "--since", "2027-01-04", "--until", "2027-01-04")
    )
    assert code == 0


# --- the sweep's status file and what the table makes of it (kit-usage-analytics#UC-03 E2) ---------------------------

_STATUS_PATH = (".ai", "tmp", "usage-sweep", "status.json")
_SWEEP_TABLE = ("--since", _SWEEP_WINDOW[0], "--until", _SWEEP_WINDOW[1])
_ZERO = re.compile(r"\b0\b")


def _status_of(folder: Path) -> dict[str, object]:
    return cast(
        dict[str, object],
        json.loads(folder.joinpath(*_STATUS_PATH).read_text(encoding="utf-8")),
    )


def _status(state: str, reason: str) -> dict[str, object]:
    """The status file of a sweep of `_SWEEP_WINDOW`."""
    since, until = _SWEEP_WINDOW
    return {"since": since, "until": until, "state": state, "reason": reason}


def _coverage_lines(lines: Sequence[str]) -> list[str]:
    return list(lines[lines.index("### Coverage") + 1 :])


def _solo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """One repository and the fake home of its session store, no repository inside it."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return _repo(tmp_path / "solo", ignores_usage=True), home


def _planting(
    tmp_path: Path,
    target: Path,
    aggregate: Path,
    window: tuple[str, str] | None = _SWEEP_WINDOW,
) -> Path:
    """A stand-in that, in `target`, copies `aggregate` to where the sweep reads it and exits 0.
    The copy carries the `generatedFor` window the real extractor writes back, `window`: the
    sweep's own by default; None plants `aggregate` as it is."""
    if window is not None:
        body = cast(
            dict[str, object], json.loads(aggregate.read_text(encoding="utf-8"))
        )
        body["generatedFor"] = {"since": window[0], "until": window[1]}
        aggregate = _write(
            aggregate.with_name(f"windowed-{aggregate.name}"), json.dumps(body)
        )
    action = (
        "import shutil; "
        "Path('.ai/tmp/usage-sweep').mkdir(parents=True, exist_ok=True); "
        f"shutil.copyfile({str(aggregate)!r}, '.ai/tmp/usage-sweep/aggregate.json'); "
        "sys.exit(0)"
    )
    return _stand_in(tmp_path, target, action)


def _stored_across(store: Path, session: str, first_day: str, last_day: str) -> None:
    """A synthetic transcript that starts on `first_day` and ends on `last_day`."""
    _stored(store, session, first_day)
    late = {
        "type": "assistant",
        "message": {"content": [{"type": "text", "text": "zz"}]},
        "timestamp": f"{last_day}T00:30:00Z",
        "version": "9.9.1",
    }
    with (store / f"{session}.jsonl").open("ab") as handle:
        handle.write((json.dumps(late) + "\n").encode("utf-8"))


def test_a_sweep_deletes_the_extracted_text_also_after_a_failed_extractor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody reads the text a sweep extracts, so none of it is left in either folder, whether the
    extractor finished (R) or failed after it had written some, half an aggregate too (W). R's dates
    and both status files stay. Guard: each run had written text."""
    space = _tc_59(tmp_path, monkeypatch)
    # Replaced to prove the guard bites: a stand-in that writes a digest and half an aggregate and
    # fails, in W only.
    partly = (
        "out = Path('.ai/tmp/usage-sweep'); (out / 'sessions').mkdir(parents=True); "
        "(out / 'sessions/s.md').write_text('USER: x'); "
        '(out / \'aggregate.json\').write_text(\'{"sessions": [{"title": "x\'); sys.exit(3)'
    )
    monkeypatch.setattr(usage_sweep, "EXTRACTOR", _stand_in(tmp_path, space.w, partly))
    real, written = usage_sweep.run_extractor, dict[str, int]()

    def counted(
        folder: Path, place: usage_sweep.SweepPlace, scope: Sequence[str]
    ) -> usage_sweep.ExtractorRun:
        run = real(folder, place, scope)
        written[folder.name] = len(list(place.output.rglob("*.md")))
        return run

    monkeypatch.setattr(usage_sweep, "run_extractor", counted)
    code, out = _run(capsys, _sweep_argv(space.w))

    assert code == 0 and written == {"ws": 1, "repo-r": 2}
    assert not any("extracted text" in line for line in out)
    left = {
        folder.name: sorted(p.name for p in (folder / ".ai/tmp/usage-sweep").iterdir())
        for folder in (space.w, space.r)
    }
    assert left == {"ws": ["status.json"], "repo-r": ["aggregate.json", "status.json"]}


# What a session's people said, by the place of the aggregate that quotes it.
_WORDS = {
    "title": "zz-title the guest of room 7",
    "a branch": "zz-branch",
    "typed behind a command": "zz-typed the guest of room 7 complains",
    "a question": "zz-question refund the guest of room 7?",
    "a repeated command": "grep zz-command mail.log",
    "an error": "zz-error no mail of the guest of room 7",
}


def _stored_with_words(store: Path, session: str, day: str) -> None:
    """A synthetic transcript that holds each of `_WORDS` where the extractor quotes it."""
    _stored(store, session, day)
    typed = (
        "<command-name>/desk</command-name>"
        f"<command-args>{_WORDS['typed behind a command']}</command-args>"
    )
    asked = {"questions": [{"question": _WORDS["a question"]}]}
    calls: list[tuple[str, Mapping[str, object], bool]] = [
        *[("Bash", {"command": _WORDS["a repeated command"]}, True)] * 4,
        ("AskUserQuestion", asked, False),
    ]
    rows: list[dict[str, object]] = [
        {"type": "ai-title", "aiTitle": _WORDS["title"]},
        {
            "type": "user",
            "message": {"role": "user", "content": typed},
            "gitBranch": _WORDS["a branch"],
            "timestamp": f"{day}T10:03:00Z",
        },
    ]
    for number, (name, given, failed) in enumerate(calls):
        use: dict[str, object] = {
            "type": "tool_use",
            "id": f"w{number}",
            "name": name,
            "input": given,
        }
        result: dict[str, object] = {
            "type": "tool_result",
            "tool_use_id": f"w{number}",
            "is_error": failed,
            "content": f"Exit code 1\n{_WORDS['an error']}" if failed else "yes",
        }
        for kind, block, minute in (("assistant", use, 4), ("user", result, 5)):
            rows.append(
                {
                    "type": kind,
                    "message": {"role": kind, "content": [block]},
                    "timestamp": f"{day}T10:0{minute}:{number:02d}Z",
                }
            )
    with (store / f"{session}.jsonl").open("ab") as handle:
        handle.write("".join(json.dumps(row) + "\n" for row in rows).encode("utf-8"))


def _words_in(text: str) -> list[str]:
    return [place for place, word in _WORDS.items() if word in text]


def _words_below(folder: Path) -> dict[str, list[str]]:
    """Every file below `folder` that holds one of `_WORDS`, with the places they are from."""
    texts = {
        path.relative_to(folder).as_posix(): path.read_bytes().decode(
            "utf-8", "replace"
        )
        for path in folder.rglob("*")
        if path.is_file()
    }
    return {name: words for name, text in texts.items() if (words := _words_in(text))}


def test_no_word_of_a_session_outlives_its_sweep_and_the_table_reads_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """W's and R's sessions of 2027-01-08 each hold a title, words typed behind a command, a
    question, a repeated command, an error text and a branch. After the sweep no file of the two
    folders holds one, the aggregate included, and the table prints what it prints over the whole
    aggregates, the days before the first transcript too. Guard: each whole one held all six."""
    space = _workspace(tmp_path, monkeypatch)
    (space.r / ".ai").mkdir()  # a kit project of its own, as W is
    for folder, session in ((space.w, _S1), (space.r, _S2)):
        _stored_with_words(_store(space.home, folder), session, "2027-01-08")
    real, whole = usage_sweep.run_extractor, dict[Path, str]()

    def kept(
        folder: Path, place: usage_sweep.SweepPlace, scope: Sequence[str]
    ) -> usage_sweep.ExtractorRun:
        run = real(folder, place, scope)
        aggregate = place.output / "aggregate.json"
        whole[aggregate] = aggregate.read_text(encoding="utf-8")
        return run

    monkeypatch.setattr(usage_sweep, "run_extractor", kept)
    _, out = _run(capsys, _sweep_argv(space.w))
    _, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))

    assert [_words_in(text) for text in whole.values()] == [list(_WORDS)] * 2
    assert "folders swept 2" in out[-1] and "appended 2 record(s)" in out[-1], out
    assert _words_below(space.w) == {}
    assert (
        "- days with no transcript left (counted from ledger records only): 2027-01-04 to "
        "2027-01-07" in lines
    )
    for aggregate, text in whole.items():
        assert aggregate.is_file()
        _write(aggregate, text)
    assert _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))[1] == lines


@pytest.mark.parametrize("stop", [KeyboardInterrupt, RuntimeError])
def test_a_sweep_that_is_interrupted_leaves_no_word_of_a_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop: type[BaseException]
) -> None:
    """Ctrl-C, or an error nobody foresaw, once the extractor of W has written its output."""
    space = _workspace(tmp_path, monkeypatch)
    _stored_with_words(_store(space.home, space.w), _S1, "2027-01-08")
    real, written = usage_sweep.run_extractor, list[list[str]]()

    def interrupted(
        folder: Path, place: usage_sweep.SweepPlace, scope: Sequence[str]
    ) -> usage_sweep.ExtractorRun:
        real(folder, place, scope)
        written.append(sorted(_words_below(space.w)))
        raise stop

    monkeypatch.setattr(usage_sweep, "run_extractor", interrupted)
    since, until = (date.fromisoformat(day) for day in _SWEEP_WINDOW)
    with pytest.raises(stop):
        usage_sweep.sweep_usage(project=str(space.w), since=since, until=until)

    assert len(written) == 1 and len(written[0]) == 2, (
        written
    )  # the text, the aggregate
    assert _words_below(space.w) == {}


def test_extracted_text_that_cannot_be_deleted_is_named_without_its_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """In W the text and the aggregate are held open by another program, in R the text alone."""
    space = _tc_59(tmp_path, monkeypatch)
    rename = os.replace

    def refused(*args: object, **kwargs: object) -> None:
        """What `shutil.rmtree` with ignored errors does with a file another program holds open."""

    def held(source: Path, target: Path) -> None:
        if target == space.w / ".ai/tmp/usage-sweep/aggregate.json":
            raise PermissionError(errno.EACCES, "Permission denied", str(target))
        rename(source, target)

    monkeypatch.setattr(shutil, "rmtree", refused)
    monkeypatch.setattr(os, "replace", held)
    code, out = _run(capsys, _sweep_argv(space.w))

    assert code == 0
    assert [line for line in out if "extracted text" in line] == [
        f"usage sweep: {label}: the extracted text of its sessions could not be deleted: "
        f"delete {names} in the folder's sweep output by hand"
        for label, names in (
            (".", "sessions/ and aggregate.json"),
            ("repo-r", "sessions/"),
        )
    ]
    left = sorted(p.name for p in (space.w / ".ai/tmp/usage-sweep").iterdir())
    assert left == ["aggregate.json", "sessions", "status.json"]


def test_a_link_in_place_of_the_extracted_text_is_named_and_leads_to_no_loss(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The extractor writes through a link in place of W's `sessions/`: the text lies where the
    link leads, so the sweep never calls it deleted, and a person's own file there stays."""
    space = _tc_59(tmp_path, monkeypatch)
    own = _write(tmp_path / "elsewhere" / "own.txt", "a person's own file\n")
    (space.w / ".ai/tmp/usage-sweep").mkdir(parents=True)
    _link_to(space.w / ".ai/tmp/usage-sweep/sessions", own.parent)

    _, out = _run(capsys, _sweep_argv(space.w))

    told = [line for line in out if "extracted text" in line]
    assert [line.split(": ")[1] for line in told] == ["."], out
    assert own.read_text(encoding="utf-8") == "a person's own file\n"


def test_a_failed_sweep_reads_not_measured_in_the_table_with_its_reason_never_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#UC-03 E2 (a): kit-usage-analytics#TC-63's workspace, W's ledger holding one record dated 2027-01-02, before
    the window; W's extractor exits 3. Each folder's status file says how its sweep ended. The
    table names W not measured with that reason, counts every day of the window (all after W's
    last record) not measured for W, names none of them as having no transcript left, and no
    line naming W holds a 0; R, swept, is counted (its S6: Bash 1). Guard: the scan finds a
    planted 0."""
    space = _tc_59(tmp_path, monkeypatch)
    _ledger(space.w, _lines({**_session(_S5, slug="other-task"), "date": "2027-01-02"}))
    # Replaced to prove the guard bites: a stand-in that fails in W only.
    monkeypatch.setattr(
        usage_sweep, "EXTRACTOR", _stand_in(tmp_path, space.w, "sys.exit(3)")
    )

    _run(capsys, _sweep_argv(space.w))
    code, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))

    assert code == 0
    assert _status_of(space.w) == _status(
        "failed", "the extractor exited with an error"
    )
    assert _status_of(space.r) == _status("swept", "swept")
    coverage = _coverage_lines(lines)
    assert "- not measured (folder .): the extractor exited with an error" in coverage
    assert (
        "- days with no data (not measured), folder .: 2027-01-04 to 2027-01-17"
        in coverage
    )
    assert "- days with no data (not measured), folder repo-r: none" in coverage
    assert (
        "- days with no transcript left (counted from ledger records only): none; days a "
        "folder's last sweep did not look at: 2027-01-04 to 2027-01-17" in coverage
    )
    assert _md_row(lines, "Bash")[1] == "1"
    naming = [line for line in coverage if "folder ." in line]
    assert len(naming) == 2 and not any(_ZERO.search(line) for line in naming), naming
    assert _ZERO.search("- days with no data (not measured), folder .: 0")


def test_days_after_the_last_record_are_not_measured_until_a_finished_sweep_covers_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#UC-03 E2 (b), (c): one folder whose only record is dated 2027-01-02, before the window,
    and an empty session store. With no sweep no day of the window is covered: the whole-window
    path, the days named as ones the sweep did not cover. A sweep of 2027-01-04 to 2027-01-10
    covers those days only. The control, a sweep of the whole window that found no session: the
    window is measured, with 0 sessions, a 0 that is real."""
    folder, home = _solo(tmp_path, monkeypatch)
    _ledger(folder, _lines({**_session(_S1), "date": "2027-01-02"}))
    _store(home, folder)
    table = _table_argv(folder, *_SWEEP_TABLE)

    _, unswept = _run(capsys, table)
    _run(capsys, _sweep_argv(folder, "2027-01-04", "2027-01-10"))
    _, part = _run(capsys, table)
    _, swept = _run(capsys, _sweep_argv(folder))
    _, whole = _run(capsys, table)

    assert "- sessions measured: not measured; not measured: not measured" in unswept
    assert "- days with no data (not measured): 2027-01-04 to 2027-01-17" in unswept
    assert (
        "- not measured (folder .): the sweep did not cover 2027-01-04 to 2027-01-17"
        in unswept
    )
    assert "- days with no data (not measured): 2027-01-11 to 2027-01-17" in part
    assert (
        "- not measured (folder .): the sweep did not cover 2027-01-11 to 2027-01-17"
        in part
    )
    assert swept[-1].startswith(
        "usage sweep: total: folders swept 1, skipped 0, not measured 0; sessions found 0"
    )
    assert "- sessions measured: 0; not measured: 0" in whole
    assert "- days with no data (not measured): none" in whole
    assert not [line for line in whole if line.startswith("- not measured")]
    assert "No kit skill or command was used in the window." in whole


def _window_words(lines: Sequence[str]) -> list[str]:
    """The lines of a table that say whether its window was measured: every part before
    Coverage, and Coverage's sessions and uses lines."""
    coverage = lines.index("### Coverage")
    measured = ("- sessions measured", "- uses with and without a task")
    return [
        *lines[:coverage],
        *(line for line in lines[coverage:] if line.startswith(measured)),
    ]


def test_a_failed_folder_beside_one_with_no_store_reads_not_measured_never_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No ledger anywhere; W's extractor exits 3 and R has no session store. A folder with no
    store has nothing to measure, so it measures no day: the table reads not measured for the
    whole window, prints no `No kit skill` line and no 0, in the same words as W alone (the
    control). Guard: R's status is the sweep's no-store one, and the scan finds a planted 0."""
    space = _workspace(tmp_path, monkeypatch)
    # R holds `.ai/`, a project of its own, so the sweep writes R's status in R, where this case
    # reads it; a repository with no `.ai/` inside W writes in W, its kit project.
    (space.r / ".ai").mkdir()
    # Replaced to prove the guard bites: a stand-in that fails in W only.
    monkeypatch.setattr(
        usage_sweep, "EXTRACTOR", _stand_in(tmp_path, space.w, "sys.exit(3)")
    )
    _run(capsys, _sweep_argv(space.w))
    _, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))
    (tmp_path / "control").mkdir()
    alone, _ = _solo(tmp_path / "control", monkeypatch)
    _stand_in(tmp_path, alone, "sys.exit(3)")
    _run(capsys, _sweep_argv(alone))
    _, control = _run(capsys, _table_argv(alone, *_SWEEP_TABLE))

    assert _status_of(space.r) == _status("no_store", "no session store")
    assert _status_of(space.w) == _status(
        "failed", "the extractor exited with an error"
    )
    assert "- sessions measured: not measured; not measured: not measured" in lines
    assert "- uses with and without a task: not measured" in lines
    assert "No kit skill or command was used in the window." not in lines
    words = _window_words(lines)
    assert not [line for line in words if _ZERO.search(line)], words
    assert _ZERO.search("- sessions measured: 0; not measured: 0")
    assert words == _window_words(control)


def test_a_window_where_no_folder_has_a_session_store_reads_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Neither W nor R has a session store: the sweep skips both, and with no folder left that
    could measure a day the table reads not measured for the whole window, never 0 sessions."""
    space = _workspace(tmp_path, monkeypatch)

    _, out = _run(capsys, _sweep_argv(space.w))
    _, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))

    assert out[-1].startswith(
        "usage sweep: total: folders swept 0, skipped 2, not measured 0"
    )
    assert "- sessions measured: not measured; not measured: not measured" in lines
    assert "No kit skill or command was used in the window." not in lines


def test_a_folder_with_no_store_and_a_record_of_the_window_takes_part_in_the_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """W's extractor exits 3 and W has no ledger; R has no session store, and its ledger holds one
    session record dated 2027-01-08 (Bash 1). R takes part with its own days, so the table is
    built and shows R's record; W's days read not measured under W's label, and so do R's days
    before its first record, which Coverage's `ledger: none before` line names for R too. The
    days after it, which R's finished no-store sweep covered, are not named."""
    space = _workspace(tmp_path, monkeypatch)
    bash = {"tools": {"main": {"Bash": 1}}}
    _ledger(
        space.r,
        _lines({**_session(_S5, slug="other-task", counts=bash), "date": "2027-01-08"}),
    )
    # Replaced to prove the guard bites: a stand-in that fails in W only.
    monkeypatch.setattr(
        usage_sweep, "EXTRACTOR", _stand_in(tmp_path, space.w, "sys.exit(3)")
    )

    _run(capsys, _sweep_argv(space.w))
    _, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))

    assert _status_of(space.r) == _status("no_store", "no session store")
    assert "- sessions measured: 1; not measured: 0" in lines
    assert _md_row(lines, "Bash")[1] == "1"
    assert (
        "- days with no data (not measured), folder .: 2027-01-04 to 2027-01-17"
        in lines
    )
    assert (
        "- days with no data (not measured), folder repo-r: 2027-01-04 to 2027-01-07"
        in lines
    )
    assert "- ledger: none before 2027-01-08 (folder repo-r)" in lines


def test_a_folder_with_no_store_and_a_record_before_the_window_takes_no_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same with R's one record dated 2027-01-02, before --since: R holds nothing of the
    window, so it is left out of every day as a folder with no store, and with W failed the
    whole window reads not measured, never 0."""
    space = _workspace(tmp_path, monkeypatch)
    bash = {"tools": {"main": {"Bash": 1}}}
    _ledger(
        space.r,
        _lines({**_session(_S5, slug="other-task", counts=bash), "date": "2027-01-02"}),
    )
    # Replaced to prove the guard bites: a stand-in that fails in W only.
    monkeypatch.setattr(
        usage_sweep, "EXTRACTOR", _stand_in(tmp_path, space.w, "sys.exit(3)")
    )

    _run(capsys, _sweep_argv(space.w))
    _, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))

    assert _status_of(space.r) == _status("no_store", "no session store")
    assert "- sessions measured: not measured; not measured: not measured" in lines
    assert "No kit skill or command was used in the window." not in lines


def test_a_folder_with_no_store_leaves_the_days_another_folder_measured_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """W's store holds S1 on 2027-01-08 and S2 on 2027-01-10, and R has none: the window is
    measured (2 sessions, a real `No kit skill` line); W's days before its first record read not
    measured under its label and R, with nothing to measure, has none."""
    space = _workspace(tmp_path, monkeypatch)
    store = _store(space.home, space.w)
    _stored(store, _S1, "2027-01-08")
    _stored(store, _S2, "2027-01-10")

    _run(capsys, _sweep_argv(space.w))
    _, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))

    assert "- sessions measured: 2; not measured: 0" in lines
    assert "No kit skill or command was used in the window." in lines
    assert (
        "- days with no data (not measured), folder .: 2027-01-04 to 2027-01-07"
        in lines
    )
    assert "- days with no data (not measured), folder repo-r: none" in lines
    assert "- no session store (folder repo-r)" in lines


def test_a_sweep_records_date_is_kept_within_the_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#UC-03 step 4: S1 starts on --until and ends the day after; S2 starts the day before
    --since and ends on it. S2's record is dated --since, its last day; S1 still ran after the
    window, so the sweep records nothing for it (it is never dated --until) and counts it on its
    own line. Guard: S1's own end, as the extractor gives it, is after --until."""
    space = _workspace(tmp_path, monkeypatch)
    store = _store(space.home, space.w)
    _stored_across(store, _S1, "2027-01-17", "2027-01-18")
    _stored_across(store, _S2, "2027-01-03", "2027-01-04")

    _, out = _run(capsys, _sweep_argv(space.w))

    dates = {_text_of(r, "session"): _text_of(r, "date") for r in _records(space.w)}
    assert dates == {_S2: "2027-01-04"}
    assert (
        "usage sweep: .: sessions that last past --until, left to the next window: 1"
        in out
    )
    aggregate = _extracted(space.w, *_SWEEP_WINDOW)
    sessions = cast(list[dict[str, str]], json.loads(aggregate.read_text())["sessions"])
    assert {s["sessionId"]: s["endTime"][:10] for s in sessions}[_S1] == "2027-01-18"


def test_a_session_with_no_timestamp_keeps_the_run_day_within_a_past_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A planted aggregate holds S1 with no time at all, swept over 2026-11-02 to 2026-11-08,
    days before the run: S1's own day is the run's, after --until, yet it is no session that
    ran past the window, so it is recorded, dated --until, and no session is left for later.
    Guard: the clock's day is after --until."""
    space = _workspace(tmp_path, monkeypatch)
    window = ("2026-11-02", "2026-11-08")
    planted = _aggregate(
        tmp_path / "planted.json", [_entry_of(_S1, _kit_usage({"Bash": 1}))]
    )
    # Replaced to prove the guard bites: a stand-in that plants the aggregate in W.
    monkeypatch.setattr(
        usage_sweep, "EXTRACTOR", _planting(tmp_path, space.w, planted, window)
    )

    _, out = _run(capsys, _sweep_argv(space.w, *window))

    assert _days_ago(0) > window[1]
    assert [_text_of(r, "date") for r in _records(space.w)] == [window[1]]
    assert not [line for line in out if "left to the next window" in line]


_FIRST_WEEK = ("2027-01-04", "2027-01-08")
_SECOND_WEEK = ("2027-01-09", "2027-01-15")


def test_a_session_past_the_first_sweeps_until_is_recorded_by_the_next_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """S1 runs on 2027-01-08 and 2027-01-09. The sweep of 2027-01-04 to 2027-01-08 records
    nothing for it and says that one session lasts past --until; the sweep of 2027-01-09 to
    2027-01-15 records it, dated 2027-01-09, its last day."""
    space = _workspace(tmp_path, monkeypatch)
    _stored_across(_store(space.home, space.w), _S1, "2027-01-08", "2027-01-09")

    _, first = _run(capsys, _sweep_argv(space.w, *_FIRST_WEEK))
    recorded_after_first = ledger_path(space.w).exists()
    _, second = _run(capsys, _sweep_argv(space.w, *_SECOND_WEEK))

    assert first[0].startswith("usage sweep: .: sessions found 0 "), first
    assert (
        "usage sweep: .: sessions that last past --until, left to the next window: 1"
        in first
    )
    assert not recorded_after_first
    assert second[0].startswith("usage sweep: .: sessions found 1 "), second
    assert [
        (_text_of(r, "session"), _text_of(r, "slug"), _text_of(r, "date"))
        for r in _records(space.w)
    ] == [(_S1, UNATTRIBUTED, "2027-01-09")]


def test_a_close_between_two_sweeps_dates_a_session_past_until_once_in_its_last_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """S1 runs on 2027-01-08 and 2027-01-09. After the sweep of 2027-01-04 to 2027-01-08, which
    leaves it for the next window, a close appends it from an aggregate of that week, dated
    2027-01-09; the sweep of 2027-01-09 to 2027-01-15 finds it covered. The table of the first
    week counts no Bash use, that of the second week counts S1 once, and so does the table of
    both weeks: one session, in one window."""
    space = _workspace(tmp_path, monkeypatch)
    _stored_across(_store(space.home, space.w), _S1, "2027-01-08", "2027-01-09")

    _run(capsys, _sweep_argv(space.w, *_FIRST_WEEK))
    _run(capsys, _append_argv(_extracted(space.w, *_FIRST_WEEK), space.w))
    _, second = _run(capsys, _sweep_argv(space.w, *_SECOND_WEEK))
    week = ("--since", _FIRST_WEEK[0], "--until", _FIRST_WEEK[1])
    _, first_week = _run(capsys, _table_argv(space.w, *week))
    week = ("--since", _SECOND_WEEK[0], "--until", _SECOND_WEEK[1])
    _, second_week = _run(capsys, _table_argv(space.w, *week))
    both = ("--since", _FIRST_WEEK[0], "--until", _SECOND_WEEK[1])
    _, both_weeks = _run(capsys, _table_argv(space.w, *both))

    assert [
        (_text_of(r, "session"), _text_of(r, "slug"), _text_of(r, "date"))
        for r in _records(space.w)
    ] == [(_S1, _TASK, "2027-01-09")]
    assert "already covered 1" in second[0], second
    assert not [line for line in first_week if line.startswith("| Bash ")]
    assert "- sessions measured: 1; not measured: 0" in second_week
    assert _md_row(second_week, "Bash")[1] == "1"
    assert "- sessions measured: 1; not measured: 0" in both_weeks


def test_a_session_left_for_later_is_counted_only_when_the_ledger_holds_no_record_of_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """S1 and S2 both run on 2027-01-08 and 2027-01-09; a hand-off recorded S1 on 2027-01-08.
    The sweep of 2027-01-04 to 2027-01-08 leaves both for the next window, writes nothing, and
    counts only S2 as waiting: S1 already has its record."""
    space = _workspace(tmp_path, monkeypatch)
    store = _store(space.home, space.w)
    _stored_across(store, _S1, "2027-01-08", "2027-01-09")
    _stored_across(store, _S2, "2027-01-08", "2027-01-09")
    bash = {"tools": {"main": {"Bash": 1}}}
    handoff = {**_session(_S1, counts=bash), "event": "handoff", "date": "2027-01-08"}
    path = _ledger(space.w, _lines(handoff))
    before = _sha(path)

    _, out = _run(capsys, _sweep_argv(space.w, *_FIRST_WEEK))

    assert (
        "usage sweep: .: sessions that last past --until, left to the next window: 1"
        in out
    )
    assert _sha(path) == before


def test_an_unmeasured_item_of_a_session_left_for_later_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The shape of a failed kit-usage pass: a planted aggregate holds S1 in `sessions` with no
    `kitUsage` and a last day after --until, and S1's `unmeasured` item, with no times. S1 is
    left for the next window by its entry, so its item writes no `measured: false` record
    either: nothing is written and S1 is counted as waiting."""
    space = _workspace(tmp_path, monkeypatch)
    entry = {
        "sessionId": _S1,
        "startTime": "2027-01-17T10:00:00Z",
        "endTime": "2027-01-18T00:30:00Z",
    }
    planted = _aggregate(
        tmp_path / "planted.json", [entry], [{"sessionId": _S1, "reason": "unreadable"}]
    )
    # Replaced to prove the guard bites: a stand-in that plants the aggregate in W.
    monkeypatch.setattr(usage_sweep, "EXTRACTOR", _planting(tmp_path, space.w, planted))

    _, out = _run(capsys, _sweep_argv(space.w))

    assert not ledger_path(space.w).exists()
    assert out[0].startswith("usage sweep: .: sessions found 0 "), out
    assert (
        "usage sweep: .: sessions that last past --until, left to the next window: 1"
        in out
    )


def test_a_ledger_line_nested_too_deep_to_parse_is_a_printed_reason_and_the_sweep_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """W's ledger holds one line nested a million deep, which Python's JSON parser refuses with a
    RecursionError, and W's store a session; R's store holds a session too. The sweep exits 0
    with nothing on stderr: W reads not measured with the ledger writer's reason, and R is
    swept. Guard: the line does raise RecursionError when parsed."""
    space = _workspace(tmp_path, monkeypatch)
    # R holds `.ai/`, a project of its own, so its records go to its own ledger, not W's broken
    # one; a repository with no `.ai/` inside W writes in W, its kit project.
    (space.r / ".ai").mkdir()
    _stored(_store(space.home, space.w), _S1, "2027-01-08")
    _stored(_store(space.home, space.r), _S2, "2027-01-08")
    deep = "[" * 1_000_000 + "]" * 1_000_000
    _ledger(space.w, deep + "\n")
    with pytest.raises(RecursionError):
        json.loads(deep)

    code, out = _run(capsys, _sweep_argv(space.w))

    assert code == 0
    # The ledger's parser counts the too-deep line as malformed, so nothing is written for W.
    assert any(
        line.startswith("usage sweep: .: usage not recorded: ")
        and "line 1 is not one JSON record, so nothing was written" in line
        for line in out
    ), out
    assert _rows_of(space.r) == {(_S2, UNATTRIBUTED, "sweep")}
    assert out[-1].startswith(
        "usage sweep: total: folders swept 1, skipped 0, not measured 1"
    )


def test_a_ledger_line_nested_too_deep_to_parse_is_a_malformed_line_not_a_traceback() -> (
    None
):
    """The ledger's parser reads a line nested deeper than the JSON parser reads as malformed,
    with its line number, and goes on with the lines after it (the table and `usage lessons`
    read the ledger through it too). Guard: the line does raise RecursionError."""
    deep = "[" * 1_000_000 + "]" * 1_000_000
    with pytest.raises(RecursionError):
        json.loads(deep)

    read = usage_ledger.parse_ledger(f"{deep}\n{deep}\n".encode())

    assert read.malformed_lines == (1, 2)
    assert read.records == ()


def test_a_session_whose_only_day_is_before_the_window_is_dated_since(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#UC-03 step 4, the other side: the extractor keeps no session that ends before --since, so
    a planted aggregate holds S1 with a start on 2027-01-02 and no end. Its record is dated
    --since, 2027-01-04."""
    space = _workspace(tmp_path, monkeypatch)
    entry = {
        **_entry_of(_S1, _kit_usage({"Bash": 1})),
        "startTime": "2027-01-02T10:00:00Z",
    }
    planted = _aggregate(tmp_path / "planted.json", [entry])
    # Replaced to prove the guard bites: a stand-in that plants the aggregate in W.
    monkeypatch.setattr(usage_sweep, "EXTRACTOR", _planting(tmp_path, space.w, planted))

    _run(capsys, _sweep_argv(space.w))

    assert [_text_of(r, "date") for r in _records(space.w)] == ["2027-01-04"]


def test_an_extractor_that_writes_nothing_never_lets_an_older_aggregate_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The stale-aggregate guard: W holds an older aggregate naming S5, and its extractor exits
    0 having written nothing. W reads not measured (no aggregate), its ledger gains nothing, its
    status is failed, and the table names W not measured. Guard: the older aggregate is one the
    sweep would record (it parses and holds a kitUsage)."""
    space = _workspace(tmp_path, monkeypatch)
    _stored(_store(space.home, space.w), _S1, "2027-01-08")
    older = _aggregate(
        space.w / ".ai" / "tmp" / "usage-sweep" / "aggregate.json",
        [_entry_of(_S5, _kit_usage({"Bash": 1}))],
    )
    data, _ = usage_commands._read_aggregate(older)  # pyright: ignore[reportPrivateUsage]
    assert data is not None and usage_commands._holds_kit_usage(data)  # pyright: ignore[reportPrivateUsage]
    # Replaced to prove the guard bites: a stand-in that exits 0 in W and writes nothing.
    monkeypatch.setattr(
        usage_sweep, "EXTRACTOR", _stand_in(tmp_path, space.w, "sys.exit(0)")
    )

    _, out = _run(capsys, _sweep_argv(space.w))
    _, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))

    assert (
        "usage sweep: .: not measured: the aggregate file does not exist; nothing appended"
        in out
    )
    assert not ledger_path(space.w).exists()
    assert _status_of(space.w) == _status(
        "failed", "the extractor left no usable output"
    )
    assert "- not measured (folder .): the extractor left no usable output" in lines


def test_only_the_extractors_no_store_refusal_skips_a_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The no-store guard: an extractor that raises (exit 1, a traceback, no marker) is a
    failure, never a skip; one that prints the marker is a skip whatever its non-zero exit (2
    here). Each run's status file says which."""
    space = _workspace(tmp_path, monkeypatch)
    # Replaced to prove the guard bites: stand-ins that raise, then refuse with the marker, in W.
    monkeypatch.setattr(
        usage_sweep,
        "EXTRACTOR",
        _stand_in(tmp_path, space.w, "raise RuntimeError('zz boom')"),
    )
    _, failed = _run(capsys, _sweep_argv(space.w))
    failed_status = _status_of(space.w)
    _stand_in(
        tmp_path,
        space.w,
        f"sys.stderr.write({usage_sweep.NO_STORE_MARKER!r}); sys.exit(2)",
    )
    _, skipped = _run(capsys, _sweep_argv(space.w))

    assert (
        "usage sweep: .: not measured: the extractor exited 1; nothing appended"
        in failed
    )
    assert failed_status == _status("failed", "the extractor exited with an error")
    assert "usage sweep: .: skipped: no session store of its own" in skipped
    assert _status_of(space.w) == _status("no_store", "no session store")


def test_a_hand_off_saved_with_a_byte_order_mark_keeps_its_task_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A hand-off saved with a UTF-8 byte order mark, its first line `Task: sample-task`, names
    S1: S1 is swept under that task, attributed. Guard: read as plain UTF-8, the mark hides
    the line and the note names no task."""
    space = _workspace(tmp_path, monkeypatch)
    _stored(_store(space.home, space.w), _S1, "2027-01-08")
    note = _write(
        space.w / ".ai" / "handoffs" / "2027-01-08-sample-task.md",
        f"{_BOM}Task: sample-task\nSessions: {_S1}\n\n## Scope\n",
    )

    _, out = _run(capsys, _sweep_argv(space.w))

    assert _rows_of(space.w) == {(_S1, "sample-task", "sweep")}
    assert "appended 1 record(s) (attributed 1, unattributed 0)" in out[0], out
    assert usage_sweep.read_handoff(note.read_text(encoding="utf-8")).task is None


@pytest.mark.skipif(
    sys.platform == "win32", reason="a symbolic link needs a privilege on Windows"
)
def test_a_child_folder_that_is_a_symbolic_link_is_passed_by(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A link inside W to a repository outside it that has a store and a session: the sweep and
    the table pass it by and the outside repository gets no `.ai/`. Guard: the link is a
    directory holding `.git`, what makes any other child a folder of the sweep."""
    space = _workspace(tmp_path, monkeypatch)
    outside = _repo(tmp_path / "outside", ignores_usage=True)
    _stored(_store(space.home, outside), _S2, "2027-01-08")
    _stored(_store(space.home, space.w), _S1, "2027-01-08")
    link = space.w / "zzlinkdir"
    link.symlink_to(outside, target_is_directory=True)

    _, out = _run(capsys, _sweep_argv(space.w))
    _, lines = _run(capsys, _table_argv(space.w, *_SWEEP_TABLE))

    assert not (outside / ".ai").exists()
    assert not [line for line in [*out, *lines] if "zzlinkdir" in line]
    assert usage_sweep.usage_folders(space.w) == [space.w, space.r]
    assert link.is_dir() and os.path.lexists(link / ".git")


def test_a_session_the_aggregate_names_twice_is_offered_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A planted aggregate: S1 twice in sessions[] (Bash 1, then Bash 2), S2 in sessions[] and
    in unmeasured, S3 in unmeasured only. Counted by hand: found 3 (measured 2, not measured 1),
    appended 2 (unattributed), covered 0; S1's record is its last entry's, Bash 2; S2 has no
    `measured: false` record."""
    space = _workspace(tmp_path, monkeypatch)
    planted = _aggregate(
        tmp_path / "planted.json",
        [
            _entry_of(_S1, _kit_usage({"Bash": 1})),
            _entry_of(_S1, _kit_usage({"Bash": 2})),
            _entry_of(_S2, _kit_usage({"Bash": 1})),
        ],
        [{"sessionId": _S2}, {"sessionId": _S3}],
    )
    # Replaced to prove the guard bites: a stand-in that plants the aggregate in W.
    monkeypatch.setattr(usage_sweep, "EXTRACTOR", _planting(tmp_path, space.w, planted))

    _, out = _run(capsys, _sweep_argv(space.w))

    assert out[0] == (
        "usage sweep: .: sessions found 3 (measured 2, not measured 1); appended 2 "
        "record(s) (attributed 0, unattributed 2); already covered 0; records not counted 0; "
        "names unmapped 0"
    )
    records = _records(space.w)
    assert [(r["session"], r["measured"]) for r in records] == [
        (_S1, True),
        (_S2, True),
        (_S3, False),
    ]
    counts = cast(dict[str, object], records[0]["counts"])
    assert counts["tools"] == {"main": {"Bash": 2}, "agent": {}, "workflow": {}}


@_POSIX_ONLY
def test_a_hand_offs_folder_the_sweep_cannot_list_is_counted_unreadable_and_not_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """R's hand-offs folder cannot be listed (mode 0): its note naming S1 lends no slug, so S1
    goes under `unattributed`, and the sweep says one hand-off source could not be read, naming
    no path; W's readable note still lends `other-task` to S2. A user who can read a mode-0
    folder (root) cannot make this plant, so the case skips there."""
    space = _workspace(tmp_path, monkeypatch)
    store = _store(space.home, space.w)
    _stored(store, _S1, "2027-01-08")
    _stored(store, _S2, "2027-01-09")
    _handoff_note(space.w, "2027-01-09-other-task", "other-task", [_S2])
    _handoff_note(space.r, "2027-01-08-sample-task", "sample-task", [_S1])
    locked = space.r / ".ai" / "handoffs"
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("this user can read a mode-0 folder, so the plant is readable")

        _, out = _run(capsys, _sweep_argv(space.w))
    finally:
        locked.chmod(0o755)

    assert "usage sweep: hand-offs that could not be read: 1" in out
    assert _rows_of(space.w) == {
        (_S1, UNATTRIBUTED, "sweep"),
        (_S2, "other-task", "sweep"),
    }
    text = "\n".join(out)
    assert str(tmp_path) not in text and "handoffs" not in text


def test_an_aggregate_of_another_window_is_never_read_as_the_sweeps_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two sweeps of one folder share its output folder, so one can read the other's aggregate.
    A planted aggregate of S1 whose `generatedFor` names 2027-01-01 to 2027-01-14 reads not
    measured, appends nothing and leaves a failed status; one with no window reads the same. The
    control, the same aggregate with the sweep's own window, appends S1."""
    space = _workspace(tmp_path, monkeypatch)
    planted = _aggregate(
        tmp_path / "planted.json", [_entry_of(_S1, _kit_usage({"Bash": 1}))]
    )
    cases: dict[str, tuple[str, str] | None] = {
        "another window": ("2027-01-01", "2027-01-14"),
        "no window": None,
        "this window": _SWEEP_WINDOW,
    }
    found: dict[str, tuple[str, dict[str, object], int]] = {}
    for name, window in cases.items():
        # Replaced to prove the guard bites: a stand-in that plants the aggregate in W.
        monkeypatch.setattr(
            usage_sweep, "EXTRACTOR", _planting(tmp_path, space.w, planted, window)
        )
        _, out = _run(capsys, _sweep_argv(space.w))
        found[name] = (out[0], _status_of(space.w), len(_records(space.w)))

    refused = (
        "usage sweep: .: not measured: the aggregate is of another window; nothing "
        "appended",
        _status("failed", "the extractor left no usable output"),
        0,
    )
    assert found["another window"] == refused
    assert found["no window"] == refused
    assert found["this window"][1:] == (_status("swept", "swept"), 1)


def _days_ago(days: int) -> str:
    """A UTC day counted back from the clock's: `usage append` stamps the clock's own day."""
    return (datetime.now(UTC).date() - timedelta(days=days)).isoformat()


def test_a_sweep_then_a_close_count_a_session_once_and_in_the_window_of_its_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """S1 ran two days ago, on D. The sweep of D-3 to D records it under `unattributed`; then a
    close today appends it under `sample-task` from an aggregate of its own. Both records are dated
    D: the table of D-3 to D counts S1 once, and after a sweep of D+1 to today, which finds no
    session, the table of that window is measured and counts it 0 times. Dated by the run, the
    close's record would count S1 in that second window too."""
    space = _workspace(tmp_path, monkeypatch)
    day, first, after, today = _days_ago(2), _days_ago(5), _days_ago(1), _days_ago(0)
    _stored(_store(space.home, space.w), _S1, day)
    _run(capsys, _sweep_argv(space.w, first, day))

    _, closed = _run(capsys, _append_argv(_extracted(space.w, first, day), space.w))
    _, of_day = _run(capsys, _table_argv(space.w, "--since", first, "--until", day))
    _run(capsys, _sweep_argv(space.w, after, today))
    _, next_window = _run(
        capsys, _table_argv(space.w, "--since", after, "--until", today)
    )

    assert closed[0] == "usage: appended 1, already present 0, not measured 0"
    assert {
        (_text_of(r, "session"), _text_of(r, "slug"), _text_of(r, "date"))
        for r in _records(space.w)
    } == {(_S1, UNATTRIBUTED, day), (_S1, _TASK, day)}
    assert "- sessions measured: 1; not measured: 0" in of_day
    assert _md_row(of_day, "Bash")[1] == "1"
    assert "- sessions measured: 0; not measured: 0" in next_window


def test_a_close_then_a_sweep_leave_the_window_of_the_sessions_day_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """S1 ran two days ago, on D, and its close is appended today from an aggregate that gives
    its times; the sweep of D-3 to D then finds it covered and appends nothing. The table of D-3
    to D counts S1, measured: not 0 sessions."""
    space = _workspace(tmp_path, monkeypatch)
    day, first = _days_ago(2), _days_ago(5)
    _stored(_store(space.home, space.w), _S1, day)
    entry = {
        **_entry_of(_S1, _kit_usage({"Bash": 1})),
        "startTime": f"{day}T10:00:00Z",
        "endTime": f"{day}T10:02:00Z",
    }
    _run(capsys, _append_argv(_aggregate(tmp_path / "close.json", [entry]), space.w))

    _, swept = _run(capsys, _sweep_argv(space.w, first, day))
    _, lines = _run(capsys, _table_argv(space.w, "--since", first, "--until", day))

    assert "appended 0 record(s)" in swept[0] and "already covered 1" in swept[0], swept
    assert "- sessions measured: 1; not measured: 0" in lines
    assert _md_row(lines, "Bash")[1] == "1"


def test_a_session_the_extractor_could_not_process_is_recorded_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """W's store holds S1, clean; S2, whose operator turn holds a lone surrogate, so that its
    processing raises; and S3, with one line nested a million deep. The sweep records S1 and S3
    measured (S3 with one unreadable line not counted) and S2 `measured: false` under
    `unattributed`; `usage append` of the extractor's aggregate records S2 not measured too.
    Both date S2 by its own day, 2027-01-08, which its `unmeasured` item gives as its times,
    never by the day of the run (it would be --since for the sweep and the clock's day for the
    append). Guard: the plant is in S2's transcript, and the extractor lists S2 in `unmeasured`;
    S3's line does raise RecursionError when parsed."""
    space = _workspace(tmp_path, monkeypatch)
    store = _store(space.home, space.w)
    for session in (_S1, _S2, _S3):
        _stored(store, session, "2027-01-08")
    s2 = store / f"{_S2}.jsonl"
    text = s2.read_text(encoding="utf-8")
    assert text.count('"zz task"') == 1
    _write(s2, text.replace('"zz task"', '"zz \\ud800 task"'))
    with (store / f"{_S3}.jsonl").open("a", encoding="utf-8") as handle:
        deep = "[" * 1_000_000 + "]" * 1_000_000
        handle.write(deep + "\n")
    with pytest.raises(RecursionError):  # the premise, on the Python that runs the test
        json.loads(deep)

    _run(capsys, _sweep_argv(space.w))
    aggregate = _extracted(space.w, *_SWEEP_WINDOW)
    listed = cast(list[dict[str, str]], json.loads(aggregate.read_text())["unmeasured"])
    _, appended = _run(capsys, _append_argv(aggregate, space.w))

    assert [item["sessionId"] for item in listed] == [_S2]
    rows = {
        (_text_of(r, "session"), _text_of(r, "slug"), _text_of(r, "event")): r
        for r in _records(space.w)
    }
    assert {key: r["measured"] for key, r in rows.items() if key[2] == "sweep"} == {
        (_S1, UNATTRIBUTED, "sweep"): True,
        (_S2, UNATTRIBUTED, "sweep"): False,
        (_S3, UNATTRIBUTED, "sweep"): True,
    }
    assert rows[(_S3, UNATTRIBUTED, "sweep")]["notCounted"] == {"unreadableLines": 1}
    assert appended[0] == "usage: appended 2, already present 0, not measured 1"
    assert rows[(_S2, _TASK, "close")]["measured"] is False
    assert (listed[0]["startTime"][:10], listed[0]["endTime"][:10]) == (
        "2027-01-08",
        "2027-01-08",
    )
    assert rows[(_S2, UNATTRIBUTED, "sweep")]["date"] == "2027-01-08"
    assert rows[(_S2, _TASK, "close")]["date"] == "2027-01-08"


# --- no path reaches the output of `usage sweep` or `usage table` -------------------------------

_PATH_PLANT = "zzpathplant"


def test_a_relative_project_is_refused_before_it_is_resolved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Run from a folder holding the repository `zzpathplant-rel`: `--project zzpathplant-rel`
    is refused by both commands, exit 0, the value never echoed, nothing written there. Guard:
    resolved against the working folder it is a folder the sweep would sweep."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    here = tmp_path / "here"
    target = _repo(here / f"{_PATH_PLANT}-rel", ignores_usage=True)
    monkeypatch.chdir(here)
    window = ["--project", f"{_PATH_PLANT}-rel", *_SWEEP_TABLE]

    sweep = _run(capsys, ["usage", "sweep", *window])
    table = _run(capsys, ["usage", "table", *window])

    assert sweep == (
        0,
        ["usage sweep: usage not recorded: --project must be an absolute path"],
    )
    assert table == (0, ["usage table: --project must be an absolute path"])
    assert not (target / ".ai").exists()
    assert Path(target.name).resolve() == target.resolve() and target.is_dir()


@_NOT_ROOT
def test_no_line_of_the_sweep_or_the_table_names_a_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every message that once could print a path prints the folder's label and the OS's words
    instead: a `--project` that is no folder; a project the process may not list; an aggregate,
    then a status, the sweep cannot remove (each a directory); a repository whose ledger git
    would track; a mandated-skills file and a ledger the table cannot read (each a directory).
    Everything lies under a `zzpathplant` folder, and no output line holds it. Guard: each
    message is there, and the OS error's own text does name the path."""
    base = tmp_path / f"{_PATH_PLANT}-base"
    home = base / "home"
    home.mkdir(parents=True)
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    w = _repo(base / "ws", ignores_usage=True)
    r = _repo(w / "repo-r", ignores_usage=False)
    # R holds `.ai/`, a project of its own, so its records go to its own ledger, the one git would
    # track; a repository with no `.ai/` inside W writes in W, its kit project.
    (r / ".ai").mkdir()
    _stored(_store(home, w), _S1, "2027-01-08")
    _stored(_store(home, r), _S2, "2027-01-08")
    output = w / ".ai" / "tmp" / "usage-sweep"
    (output / "aggregate.json").mkdir(parents=True)
    (w / ".ai" / "kit-usage.toml").mkdir()
    ledger_path(w).mkdir(parents=True)
    locked = _repo(base / "locked", ignores_usage=True)
    printed: list[str] = []

    printed += _run(capsys, _sweep_argv(w))[1]
    printed += _run(capsys, _table_argv(w, *_SWEEP_TABLE))[1]
    (output / "aggregate.json").rmdir()
    (output / "status.json").unlink()
    (output / "status.json").mkdir()
    printed += _run(capsys, _sweep_argv(w))[1]
    printed += _run(capsys, _sweep_argv(base / "missing"))[1]
    printed += _run(capsys, _table_argv(base / "missing", *_SWEEP_TABLE))[1]
    locked.chmod(0)
    try:
        printed += _run(capsys, _sweep_argv(locked))[1]
        printed += _run(capsys, _table_argv(locked, *_SWEEP_TABLE))[1]
    finally:
        locked.chmod(0o755)

    assert not [line for line in printed if _PATH_PLANT in line], printed
    expected = (
        "usage sweep: .: not measured: the extractor could not be run: ",
        "usage sweep: repo-r: usage not recorded: git would track .ai/usage/ledger.jsonl "
        "in repo-r",
        "not measured: .ai/kit-usage.toml could not be read: ",
        "- ledger could not be read (folder .): ",
        "usage sweep: .: sweep status not written: ",
        "usage sweep: usage not recorded: --project is not a folder",
        "usage table: not measured: --project is not a folder",
        "usage sweep: usage not recorded: Permission denied",
        "usage table: not measured: Permission denied",
    )
    missing = [
        start
        for start in expected
        if not any(line.startswith(start) for line in printed)
    ]
    assert missing == [], printed
    with pytest.raises(OSError) as raised:
        (w / ".ai" / "kit-usage.toml").read_bytes()
    assert _PATH_PLANT in str(raised.value)


# --- the hand-off reader agrees with the extractor's ----------------------------------------------

_ID_A = "aaaaaaaa-1111"
_ID_B = "bbbbbbbb-2222"
_HANDOFF_SHAPES: dict[str, str] = {
    "plain": f"# H\n\nTask: sample-task\nSessions: {_ID_A}, {_ID_B}\n\n## Scope\n",
    "spaces and a trailing comma": f"Task: sample-task\nSessions:  {_ID_A} ,{_ID_B},\n",
    "a repeated id": f"Task: sample-task\nSessions: {_ID_A}, {_ID_A}\n",
    "in a comment": f"<!-- Task: hidden-task -->\nTask: sample-task\nSessions: {_ID_A}\n",
    "a comment over lines": f"<!--\nTask: hidden-task\n-->\nSessions: {_ID_B}\n",
    "fenced": f"```\nTask: fenced-task\n```\nTask: sample-task\nSessions: {_ID_A}\n",
    "below a section": f"Sessions: {_ID_A}\n\n## Scope\n\nTask: late-task\n",
    "written twice": f"Task: a-task\nTask: b-task\nSessions: {_ID_A}\n",
    "no sessions line": "Task: sample-task\n",
    "not a slug": f"Task: Zzsent_Task\nSessions: {_ID_A}\n",
    "space separated": f"Task: sample-task\nSessions: {_ID_A} {_ID_B}\n",
    "two hundred ids": "Task: sample-task\nSessions: "
    + ", ".join(f"zzid{n:04d}-x" for n in range(200))
    + "\n",
}


def _extractors_reading(text: str) -> tuple[str | None, tuple[str, ...]]:
    """The extractor's `read_handoff_ledger` and `ledger_session_ids`, each id then split at
    whitespace: the one difference by design, since the sweep also reads space-separated ids."""
    module = _extractor()
    values = cast(Callable[[str], dict[str, str | None]], module.read_handoff_ledger)(
        text
    )
    ids = cast(Callable[[str | None], tuple[str, ...]], module.ledger_session_ids)(
        values["Sessions"]
    )
    split = tuple(dict.fromkeys(part for item in ids for part in item.split()))
    return values["Task"], split


def test_the_sweeps_hand_off_reader_agrees_with_the_extractors_on_every_shape() -> None:
    """`usage_sweep.read_handoff` and the extractor's reader give the same `Task:` value and the
    same ids on every shape of the table. Guard: a naive reader (the first `Task:` line anywhere)
    disagrees on the multi-line comment, fence, section and twice-written shapes."""
    for name, text in _HANDOFF_SHAPES.items():
        mine = usage_sweep.read_handoff(text)
        assert (mine.task, mine.sessions) == _extractors_reading(text), name
    assert (
        len(usage_sweep.read_handoff(_HANDOFF_SHAPES["two hundred ids"]).sessions)
        == 200
    )
    assert usage_sweep.read_handoff(_HANDOFF_SHAPES["space separated"]).sessions == (
        _ID_A,
        _ID_B,
    )

    def naive(text: str) -> str | None:
        return next(
            (
                line[5:].strip()
                for line in text.splitlines()
                if line.startswith("Task:")
            ),
            None,
        )

    differ = {
        name
        for name, text in _HANDOFF_SHAPES.items()
        if naive(text) != _extractors_reading(text)[0]
    }
    assert differ == {
        "a comment over lines",
        "fenced",
        "below a section",
        "written twice",
    }


# --- the token figures: `usage append` carries them unchanged, and a refused shape is counted ----
#
# These cases run the real extractor over a synthetic store, as the case above that checks what
# reaches the ledger does, and record its aggregate with the real `usage append`. Response n of the
# store carries the usage input n, cache write 10n, cache read 100n and output 1000n, so a figure
# tells which responses it sums; every expected figure is counted by hand from the rows the
# builders below write. tests/test_usage_report.py reads the same ledger through `usage table`.

_TK_DAY = "2026-12-10"
_TK_MODEL = "claude-a-1"
_TK_OTHER_MODEL = "claude-b-2"
_TK_VERSION: dict[str, object] = {"version": "9.9.1"}
_TK_TEXT: dict[str, object] = {"type": "text", "text": "zz ok"}
_TK_PLANTED = 424242  # the fourth number of a planted span: no output line or ledger byte holds it


def _tk_at(clock: str) -> str:
    return f"{_TK_DAY}T{clock}Z"


def _tk_dict(value: object) -> dict[str, object]:
    assert isinstance(value, dict), value
    return cast(dict[str, object], value)


def _tk_usage(n: int, **detail: object) -> dict[str, object]:
    """The `message.usage` of response n (input n, cache write 10n, cache read 100n, output
    1000n), then each detail key given: a split, thinking or a pricing flag."""
    return {
        "input_tokens": n,
        "cache_creation_input_tokens": 10 * n,
        "cache_read_input_tokens": 100 * n,
        "output_tokens": 1000 * n,
        **detail,
    }


def _tk_figures(responses: int, n: int) -> dict[str, int]:
    """The figures of `responses` responses whose numbers add up to n, none of which splits its
    cache write or its output: the whole cache write is `cacheWriteOther`, the whole output
    `outputOther`."""
    return {
        "responses": responses,
        "input": n,
        "cacheWriteOther": 10 * n,
        "cacheRead": 100 * n,
        "outputOther": 1000 * n,
    }


def _tk_assistant(
    clock: str,
    blocks: Sequence[Mapping[str, object]],
    message: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """An assistant record at `clock` holding `blocks`: a response when `message` gives its id,
    model and usage, else a record with neither `message.id` nor `message.usage`, no response."""
    return {
        "type": "assistant",
        "message": {"content": [dict(block) for block in blocks], **(message or {})},
        "timestamp": _tk_at(clock),
        **_TK_VERSION,
    }


def _tk_response(
    message_id: str,
    n: int,
    clock: str,
    *blocks: Mapping[str, object],
    model: str | None = _TK_MODEL,
    **detail: object,
) -> dict[str, object]:
    """Response `message_id` at `clock` of `model` (no model key when None), with the usage of
    response n and `detail`, holding `blocks` or else one text block."""
    message: dict[str, object] = {"id": message_id, "usage": _tk_usage(n, **detail)}
    if model is not None:
        message["model"] = model
    return _tk_assistant(clock, blocks or (_TK_TEXT,), message)


def _tk_call(
    call_id: str, name: str, tool_input: Mapping[str, object]
) -> dict[str, object]:
    """A tool_use block."""
    return {"type": "tool_use", "id": call_id, "name": name, "input": dict(tool_input)}


def _tk_user(clock: str, content: object, **record: object) -> dict[str, object]:
    """A user record at `clock` with `content` and the record-level keys given."""
    return {
        "type": "user",
        "message": {"role": "user", "content": content},
        "timestamp": _tk_at(clock),
        **_TK_VERSION,
        **record,
    }


def _tk_result(call_id: str, clock: str, **record: object) -> dict[str, object]:
    """The result of call `call_id`, with the record-level keys given (a Workflow run's
    `toolUseResult`)."""
    block = {"type": "tool_result", "tool_use_id": call_id, "content": "ok"}
    return _tk_user(clock, [block], **record)


def _tk_prompt(clock: str, text: str) -> dict[str, object]:
    """An operator turn: a prompt the operator typed."""
    return _tk_user(
        clock, text, origin={"kind": "human"}, turnOrigin="human", promptSource="sdk"
    )


def _tk_base_dir(clock: str, version: str) -> dict[str, object]:
    """The record that follows a skill load: it names the skill's base directory in the plugin
    cache, plugin `pack-a` at `version`."""
    path = f"/zz/.claude/plugins/cache/zz-market/pack-a/{version}/skills/plan-critic"
    text = f"Base directory for this skill: {path}\n\n# A skill"
    return _tk_user(clock, [{"type": "text", "text": text}], isMeta=True)


def _tk_write(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    _write(path, "".join(json.dumps(row) + "\n" for row in rows))


def _token_session(store: Path, session: str) -> None:
    """Session `session` in `store`, holding every token rule. The main thread: r1 (model a)
    loads plan-critic, whose first span holds r2 (model a, fast), r3 (model b, its cache write
    split 10 and 20 and 1000 of its output thinking) and a Bash call its quote leaves open; an
    operator turn ends the span; r4 (no model) loads plan-critic again, and the second span holds
    r5, which starts the Workflow run `zz-build`, and a run `zz-review`. Each load is followed by
    its base directory: plugin `pack-a` at 1.0.0, then at 2.0.0. An Agent-tool helper: h1 loads
    task-learnings, whose span holds h2 (model a) and h3 (model b). Workflow agents: f1 in the
    build run's folder, f2 in the review run's, f3 in a folder no result names. Responses r1 to
    r5 are numbers 1 to 5, h1 to h3 are 6 to 8, f1 to f3 are 9 to 11."""
    plan_critic = {"skill": "plan-critic"}
    split = {"ephemeral_5m_input_tokens": 10, "ephemeral_1h_input_tokens": 20}
    thinking = {"thinking_tokens": 1000}
    build = {"workflowName": "zz-build", "runId": "wf_r1"}
    review = {"workflowName": "zz-review", "runId": "wf_r2"}
    main_rows = [
        _tk_prompt("10:00:00", "zz please do the task"),
        _tk_response("r1", 1, "10:00:01", _tk_call("k1", "Skill", plan_critic)),
        _tk_result("k1", "10:00:01"),
        _tk_base_dir("10:00:01", "1.0.0"),
        _tk_response("r2", 2, "10:00:02", speed="fast"),
        _tk_response(
            "r3",
            3,
            "10:00:03",
            model=_TK_OTHER_MODEL,
            cache_creation=split,
            output_tokens_details=thinking,
        ),
        _tk_assistant("10:00:04", [_tk_call("c1", "Bash", {"command": "echo 'zz"})]),
        _tk_result("c1", "10:00:05"),
        _tk_prompt("10:00:10", "zz next step please"),
        _tk_response(
            "r4", 4, "10:00:11", _tk_call("k2", "Skill", plan_critic), model=None
        ),
        _tk_result("k2", "10:00:11"),
        _tk_base_dir("10:00:11", "2.0.0"),
        _tk_response(
            "r5", 5, "10:00:12", _tk_call("w1", "Workflow", {"scriptPath": "wf/a.js"})
        ),
        _tk_result("w1", "10:00:13", toolUseResult=build),
        _tk_assistant(
            "10:00:14", [_tk_call("w2", "Workflow", {"scriptPath": "wf/b.js"})]
        ),
        _tk_result("w2", "10:00:15", toolUseResult=review),
    ]
    _tk_write(store / f"{session}.jsonl", main_rows)
    helpers = store / session / "subagents"
    brief = _tk_user("10:00:20", [{"type": "text", "text": "zz do the task"}])
    learnings = _tk_call("s1", "Skill", {"skill": "task-learnings"})
    helper_rows = [
        brief,
        _tk_response("h1", 6, "10:00:21", learnings),
        _tk_result("s1", "10:00:21"),
        _tk_response("h2", 7, "10:00:22"),
        _tk_response("h3", 8, "10:00:23", model=_TK_OTHER_MODEL),
    ]
    _tk_write(helpers / "agent-h.jsonl", helper_rows)
    for run, message_id, n in (
        ("wf_r1", "f1", 9),
        ("wf_r2", "f2", 10),
        ("wf_r7", "f3", 11),
    ):
        agent_rows = [brief, _tk_response(message_id, n, "10:00:31")]
        _tk_write(helpers / "workflows" / run / "agent-w.jsonl", agent_rows)


def _one_response_session(store: Path, session: str, unreadable: int) -> None:
    """Session `session` in `store`: an operator turn, response b1 (number 12) of model b, then
    `unreadable` records whose usage cannot be read (it holds only its input), each with an id of
    its own, so that each one counts."""
    usage: dict[str, object] = {"input_tokens": 1}
    unread = [
        _tk_assistant(
            "11:00:02", [_TK_TEXT], {"id": f"u{k}", "model": _TK_MODEL, "usage": usage}
        )
        for k in range(unreadable)
    ]
    rows = [
        _tk_prompt("11:00:00", "zz a short question"),
        _tk_response("b1", 12, "11:00:01", model=_TK_OTHER_MODEL),
        *unread,
    ]
    _tk_write(store / f"{session}.jsonl", rows)


def _token_aggregate(
    folder: Path,
    *,
    unreadable: int = 0,
    third: str | None = None,
    registry: bool = True,
) -> Path:
    """The aggregate the real extractor writes of a store in `folder`: session A written by
    `_token_session`, B by `_one_response_session` with `unreadable`, and `third`, when given,
    as A is. The extractor runs in a folder of its own beside the store, so that its output,
    which it takes only as a relative path, lands in no project. With `registry` False it is a
    copy in a plugin folder that has no manifest, so it cannot read the registry and keeps the
    loads by name."""
    store = folder / "store"
    _token_session(store, _SESSION_A)
    _one_response_session(store, _SESSION_B, unreadable)
    if third is not None:
        _token_session(store, third)
    extractor = _EXTRACTOR
    if not registry:
        scripts = folder / "bare" / "plugins" / "core" / "skills" / "x" / "scripts"
        extractor = _write(scripts / _EXTRACTOR.name, _EXTRACTOR.read_text("utf-8"))
    work = folder / "extract"
    work.mkdir(parents=True)
    ran = subprocess.run(
        [sys.executable, "-B", str(extractor), str(store), "out"],
        cwd=work,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr
    return work / "out" / "aggregate.json"


def _kit_usages(aggregate: Path) -> dict[str, dict[str, object]]:
    """Each session's `kitUsage` in `aggregate`, by session id."""
    data = _tk_dict(json.loads(aggregate.read_text(encoding="utf-8")))
    entries = cast(list[dict[str, object]], data["sessions"])
    return {
        _text_of(entry, "sessionId"): _tk_dict(entry["kitUsage"]) for entry in entries
    }


def _counts_of(usage: Mapping[str, object]) -> dict[str, object]:
    """The `counts` of a session's record: its kitUsage but `ccVersions` and `notCounted`."""
    return {
        key: value
        for key, value in usage.items()
        if key not in ("ccVersions", "notCounted")
    }


# Session A's figures, counted by hand from `_token_session`'s rows.
_TK_A_TOKENS: dict[str, object] = {
    "main": {
        _TK_MODEL: _tk_figures(2, 1 + 5),  # r1 and r5
        f"{_TK_MODEL}:fast": _tk_figures(1, 2),  # r2
        _TK_OTHER_MODEL: {  # r3: its cache write 30 split 10 and 20, 1000 of its 3000 thinking
            "responses": 1,
            "input": 3,
            "cacheWrite5m": 10,
            "cacheWrite1h": 20,
            "cacheRead": 300,
            "outputThinking": 1000,
            "outputOther": 2000,
        },
        "_other": _tk_figures(1, 4),  # r4, which names no model
    },
    "agent": {
        _TK_MODEL: _tk_figures(2, 6 + 7),  # h1 and h2
        _TK_OTHER_MODEL: _tk_figures(1, 8),  # h3
    },
    "workflow": {_TK_MODEL: _tk_figures(3, 9 + 10 + 11)},  # f1, f2 and f3
}
# By skill name. plan-critic's first span holds r2 and r3 (r1 is counted before its own load
# opens the span), its second r5 (r4 likewise); its spans are [calls, seconds, errors]: the Bash
# call over 10:00:01 to 10:00:05, the two Workflow calls over 10:00:11 to 10:00:15. The helper's
# task-learnings span holds h2 and h3, over 10:00:21 to 10:00:23.
_TK_A_SKILLS: dict[str, dict[str, object]] = {
    "plan-critic": {
        "loads": {"model": 2},
        "spans": [[1, 4, 0], [2, 4, 0]],
        "spanTokens": {
            "responses": [2, 1],
            "input": [2 + 3, 5],
            "cacheWrite5m": [10, 0],
            "cacheWrite1h": [20, 0],
            "cacheWriteOther": [20, 50],
            "cacheRead": [200 + 300, 500],
            "outputThinking": [1000, 0],
            "outputOther": [2000 + 2000, 5000],
        },
    },
    "task-learnings": {
        "loads": {"agent": 1},
        "spans": [[0, 2, 0]],
        "spanTokens": {key: [n] for key, n in _tk_figures(2, 7 + 8).items()},
    },
}
_TK_A_WORKFLOWS: dict[str, object] = {
    "1 build code": {"main": 1, "tokens": _tk_figures(1, 9)},
    "3 review code/branch": {"main": 1, "tokens": _tk_figures(1, 10)},
    "unnamed": {
        "tokens": _tk_figures(1, 11)
    },  # f3's folder, which no Workflow result names
}


def _left_out(folder: Path) -> tuple[tuple[int, ...], int, int]:
    """What reading the ledger leaves out of its `records`: the numbers of its malformed lines,
    then the counts of its records of another version and of an unknown shape (one the gate
    refuses). The read keeps only the records that pass the gate, so looking at those records
    cannot show that one failed it; this does, and is `((), 0, 0)` when every line was kept."""
    read = read_ledger(folder)
    return read.malformed_lines, read.unknown_version, read.unknown_shape


def test_append_carries_every_token_figure_the_extractor_wrote_and_the_gate_accepts_each_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The real extractor over a store whose session A holds every token rule (two models, a
    response with no model, a fast one, a skill loaded twice, a helper's span, two Workflow kinds
    and a run folder no result names, two versions of one plugin) and whose session B is one
    response. `usage append --event close` writes one record per session whose `counts` is the
    session's kitUsage but `ccVersions` and `notCounted`: `tokens`, every `spanTokens`, every
    kind's `tokens` and `loadVersions` are the aggregate's, and each record passes the ledger's
    gate. Counted by hand: appended 2; records not counted 1, A's Bash call left open."""
    aggregate = _token_aggregate(tmp_path / "capture")
    usages = _kit_usages(aggregate)
    a, b = usages[_SESSION_A], usages[_SESSION_B]
    # Guard: the aggregate holds every rule, with the figures counted by hand.
    assert a["tokens"] == _TK_A_TOKENS
    assert a["skills"] == {_skill_id(name): e for name, e in _TK_A_SKILLS.items()}
    assert a["workflows"] == _TK_A_WORKFLOWS
    assert a["loadVersions"] == {"pack-a": {"1.0.0": 1, "2.0.0": 1}}
    assert b["tokens"] == {"main": {_TK_OTHER_MODEL: _tk_figures(1, 12)}}
    assert b["loadVersions"] == {}
    folder = _repo(tmp_path / "repo", ignores_usage=True)

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out == [
        "usage: appended 2, already present 0, not measured 0",
        "usage: sessions measured 2, not measured 0; records not counted 1; "
        "names unmapped 0",
    ]
    assert _left_out(folder) == ((), 0, 0)  # every line written passed the gate
    records = _records(folder)
    assert [record["session"] for record in records] == [_SESSION_A, _SESSION_B]
    for record in records:
        usage = usages[_text_of(record, "session")]
        assert record["counts"] == _counts_of(usage)
        assert record["notCounted"] == usage["notCounted"]


def test_append_carries_span_tokens_kept_by_skill_name_when_the_registry_is_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same store, run by a copy of the extractor whose plugin has no manifest: it cannot
    read the registry, so it keeps the loads by name in `skillsByName`, whose entries hold the
    spans and `spanTokens` the registry's ids hold when it is read. `usage append` writes them
    into each record's `counts` unchanged, and each record passes the ledger's gate."""
    aggregate = _token_aggregate(tmp_path / "capture", registry=False)
    usages = _kit_usages(aggregate)
    a = usages[_SESSION_A]
    # Guard: the copy did not read the registry, and A's loads are kept by name.
    assert (a["registry"], a["registryReason"]) == ("not read", "manifest absent")
    assert "skills" not in a
    assert a["skillsByName"] == _TK_A_SKILLS
    folder = _repo(tmp_path / "repo", ignores_usage=True)

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out == [
        "usage: appended 2, already present 0, not measured 0",
        "usage: sessions measured 2, not measured 0; records not counted 1; "
        "names unmapped 0",
    ]
    assert _left_out(folder) == ((), 0, 0)  # every line written passed the gate
    records = _records(folder)
    assert [record["session"] for record in records] == [_SESSION_A, _SESSION_B]
    for record in records:
        usage = usages[_text_of(record, "session")]
        assert record["counts"] == _counts_of(usage)


def test_unreadable_usage_adds_to_the_records_not_counted_that_append_prints(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same store with six more records in session B whose usage cannot be read: the
    extractor counts them as B's `unreadableUsage`, and `usage append` adds them to the records
    not counted it prints. Counted by hand: A's Bash call left open 1 + B's 6 = 7, where the
    store without the six prints 1."""
    aggregate = _token_aggregate(tmp_path / "capture", unreadable=6)
    usages = _kit_usages(aggregate)
    # Guard: the six are B's only figure left uncounted, and the open Bash call is A's.
    assert usages[_SESSION_B]["notCounted"] == {"unreadableUsage": 6}
    assert usages[_SESSION_A]["notCounted"] == {"unparsedCommands": 1}
    folder = _repo(tmp_path / "repo", ignores_usage=True)

    code, out = _run(capsys, _append_argv(aggregate, folder))

    assert code == 0
    assert out == [
        "usage: appended 2, already present 0, not measured 0",
        "usage: sessions measured 2, not measured 0; records not counted 7; "
        "names unmapped 0",
    ]
    assert [record["notCounted"] for record in _records(folder)] == [
        {"unparsedCommands": 1},
        {"unreadableUsage": 6},
    ]


def test_a_refused_span_or_model_key_costs_only_its_session_and_is_counted_never_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sessions A, B and C that the real extractor wrote (C as A is), then two shapes no
    extractor writes, planted into the aggregate: a fourth number in one of A's spans, and B's
    model key renamed `<synthetic>`. Each makes the ledger's gate refuse that session's counts,
    which fit unplanted. `usage append` writes C's record alone, counts the other two on its
    skipped line, and no output line or ledger byte holds a planted key or number. The control,
    the aggregate as the extractor wrote it, records all three with no skipped line. Counted by
    hand: appended 1, records not counted 1 (C's open Bash call); the control 3 and 2."""
    aggregate = _token_aggregate(tmp_path / "capture", third=_SESSION_C)
    data = _tk_dict(json.loads(aggregate.read_text(encoding="utf-8")))
    usages = {
        _text_of(entry, "sessionId"): _tk_dict(entry["kitUsage"])
        for entry in cast(list[dict[str, object]], data["sessions"])
    }
    skills = _tk_dict(usages[_SESSION_A]["skills"])
    spans = cast(list[list[int]], _tk_dict(skills[_skill_id("plan-critic")])["spans"])
    spans[0].append(_TK_PLANTED)
    main_tokens = _tk_dict(_tk_dict(usages[_SESSION_B]["tokens"])["main"])
    main_tokens["<synthetic>"] = main_tokens.pop(_TK_OTHER_MODEL)
    planted = _write(tmp_path / "planted.json", json.dumps(data))
    # Guard: each plant is a shape the gate refuses, where the counts as written fit.
    written = _kit_usages(aggregate)
    for session in (_SESSION_A, _SESSION_B):
        assert usage_ledger.counts_problem(_counts_of(written[session])) is None
        assert usage_ledger.counts_problem(_counts_of(usages[session])) is not None
    folder = _repo(tmp_path / "repo", ignores_usage=True)

    code, out = _run(capsys, _append_argv(planted, folder))

    assert code == 0
    assert out[:2] == [
        "usage: appended 1, already present 0, not measured 0",
        "usage: sessions measured 1, not measured 0; records not counted 1; "
        "names unmapped 0",
    ]
    assert len(out) == 3, out
    assert out[2].startswith(
        "usage: skipped 2 aggregate entries that cannot be recorded ("
    ), out
    records = _records(folder)
    assert [record["session"] for record in records] == [_SESSION_C]
    assert records[0]["counts"] == _counts_of(written[_SESSION_C])
    shown = "\n".join(out) + ledger_path(folder).read_text(encoding="utf-8")
    read = planted.read_text(encoding="utf-8")
    for plant in ("<synthetic>", "synthetic", str(_TK_PLANTED)):
        assert plant in read, plant  # guard: the plant is in what the append read
        assert plant not in shown, plant

    control = _repo(tmp_path / "control", ignores_usage=True)
    code, controlled = _run(capsys, _append_argv(aggregate, control))
    assert code == 0
    assert controlled == [
        "usage: appended 3, already present 0, not measured 0",
        "usage: sessions measured 3, not measured 0; records not counted 2; "
        "names unmapped 0",
    ]


# --- team-project-collaboration#TC-54, #TC-55 and #TC-164: a listed service records in its team
# project's ledger -----------------------------------------------------------------------------

_TEAM_TASK = "demo-task"
# The scaffold's self-ignoring `.ai/usage/.gitignore`: a star, then the file itself.
_SELF_IGNORING = "*\n!.gitignore\n"


def _entries_under(folder: Path) -> set[str]:
    """Every file and folder under `folder` outside `.git`, by relative path."""
    return {
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if ".git" not in path.relative_to(folder).parts
    }


def _team(root: Path, *, ignores_usage: bool) -> Path:
    """The parent layout (`test_kit_project.team_layout`): the team folder, whose `.gitignore`
    re-includes `.ai/`, with the scaffold's `.ai/usage/.gitignore` or none, so git ignores the
    ledger there or would track it. `orders` is listed and holds no `.ai/`."""
    team = team_layout(root)
    if ignores_usage:
        _write(team / ".ai" / "usage" / ".gitignore", _SELF_IGNORING)
    verdict = check_ignore(team).verdict
    assert verdict is (
        IgnoreVerdict.IGNORED if ignores_usage else IgnoreVerdict.TRACKABLE
    ), verdict
    return team


def test_a_listed_services_usage_is_recorded_in_the_team_projects_ledger(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-54: the parent layout, the team folder holding
    `.ai/usage/.gitignore`; `usage append --project <team>/orders`: the record lands in
    `<team>/.ai/usage/ledger.jsonl`, and nothing appears under `<team>/orders`."""
    team = _team(tmp_path / "team", ignores_usage=True)
    orders = team / "orders"
    aggregate = _one_session(tmp_path / "aggregate.json")
    before = _entries_under(orders)

    code, out = _run(capsys, _append_argv(aggregate, orders, slug=_TEAM_TASK))

    assert code == 0
    assert out == [
        "usage: appended 1, already present 0, not measured 0",
        "usage: sessions measured 1, not measured 0; records not counted 0; "
        "names unmapped 0",
    ]
    assert [(r["session"], r["slug"]) for r in _records(team)] == [
        (_SESSION_A, _TEAM_TASK)
    ]
    assert _entries_under(orders) == before
    assert not (orders / ".ai").exists()


def test_a_sweep_of_a_team_folder_records_its_services_in_the_team_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-54, its sweep runs: the layout of #TC-54, the window holding
    a session of `orders` and one of `<team>`; `usage sweep --project <team>`: both records land
    in `<team>/.ai/usage/ledger.jsonl`, the extractor's output is under
    `<team>/.ai/tmp/usage-sweep/` (`orders`' in `folders/orders/` there), no service gains `.ai/`,
    and `usage table` reads a service's status where the sweep wrote it. Then
    (team-project-collaboration#CH-27) the team opts in to sharing and `usage sweep --project
    <team>/orders` sweeps another window holding a session of `orders`: its record lands in the
    team's ledger, the team folder's own sweep status and aggregate are byte for byte as they
    were, `orders`' are in `folders/orders/` again, and the share reads the team's ledger, so it
    writes records into the team's repository. Then, with `<team>/.ai/team-map.md` not UTF-8,
    the services' kit project cannot be measured (team-project-collaboration#CH-25): each service
    is not measured, with the reason, the team folder is still swept, the command exits 0, and
    still no service gains `.ai/`."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    team = _team(tmp_path / "team", ignores_usage=True)
    orders = team / "orders"
    services = sorted(path for path in team.iterdir() if (path / ".git").exists())
    _stored(_store(home, team), _S1, "2027-01-08")
    _stored(_store(home, orders), _S2, "2027-01-09")
    # Before any run's clock, so the share's check takes its record (a session dated after its
    # record's `at` is left out of a team file).
    _stored(_store(home, orders), _S3, "2026-12-05")
    output = team / ".ai" / "tmp" / "usage-sweep"
    of_orders = output / "folders" / "orders"

    code, out = _run(capsys, _sweep_argv(team))
    _, table = _run(capsys, _table_argv(team, *_SWEEP_TABLE))

    assert code == 0, out
    assert out[-1].startswith(
        "usage sweep: total: folders swept 2, skipped 3, not measured 0"
    ), out
    assert _rows_of(team) == {
        (_S1, UNATTRIBUTED, "sweep"),
        (_S2, UNATTRIBUTED, "sweep"),
    }
    assert (output / "aggregate.json").is_file()
    assert (of_orders / "aggregate.json").is_file()
    assert [path.name for path in services if (path / ".ai").exists()] == []
    assert "- no session store (folder billing)" in table, table

    names = ("status.json", "aggregate.json")
    own = {name: (output / name).read_bytes() for name in names}
    _write(kit_usage_path(team), "share = true\n")
    code, out = _run(capsys, _sweep_argv(orders, "2026-12-01", "2026-12-10"))

    assert code == 0, out
    swept_one = "usage sweep: total: folders swept 1, skipped 0, not measured 0"
    assert any(line.startswith(swept_one) for line in out), out
    assert (_S3, UNATTRIBUTED, "sweep") in _rows_of(team)
    assert {name: (output / name).read_bytes() for name in own} == own
    assert json.loads((of_orders / "status.json").read_bytes())["since"] == "2026-12-01"
    shared = [line for line in out if re.match(r"usage share: \S+: wrote [1-9]", line)]
    assert shared, out
    assert [path.name for path in services if (path / ".ai").exists()] == []

    team_map = team / ".ai" / "team-map.md"
    data = team_map.read_bytes()
    assert data.count(b"| orders | team-orders |") == 1
    team_map.write_bytes(
        data.replace(b"| orders | team-orders |", b"| orders | team-\xff-orders |")
    )
    code, out = _run(capsys, _sweep_argv(team, "2027-01-18", "2027-01-31"))

    assert code == 0, out
    assert (
        "usage sweep: orders: not measured: its kit project could not be measured; "
        "nothing appended"
    ) in out, out
    total = "usage sweep: total: folders swept 1, skipped 0, not measured "
    assert any(line.startswith(f"{total}{len(services)}") for line in out), out
    assert [path.name for path in services if (path / ".ai").exists()] == []


@pytest.mark.parametrize(
    ("layout", "kit", "label"),
    [(team_layout, ".", ".."), (specs_team_layout, "specs", "../specs")],
    ids=["parent", "specs"],
)
def test_a_table_of_a_listed_service_names_the_project_that_holds_its_records(
    layout: Callable[[Path], Path],
    kit: str,
    label: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """team-project-collaboration#TC-54's layout and the specs layout, a session of `orders` in
    the window: `usage sweep --project <orders>` records it in the team project, and `usage table
    --project <orders>`, which reads `orders`' own ledger, first says where the records are. The
    table of the team project counts the session and has no such line. Then, with a team map the
    kit refuses, the table of `orders` says that its kit project could not be measured."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    space = layout(tmp_path / "team")
    team, orders = (space / kit).resolve(), space / "orders"
    _write(team / ".ai" / "usage" / ".gitignore", _SELF_IGNORING)
    _stored(_store(home, orders), _S2, "2027-01-09")
    swept, _ = _run(capsys, _sweep_argv(orders))
    assert swept == 0
    assert (_S2, UNATTRIBUTED, "sweep") in _rows_of(team)

    code, table = _run(capsys, _table_argv(orders, *_SWEEP_TABLE))

    assert code == 0
    assert table[:2] == [
        f"usage table: this folder's records are kept in its kit project, {label}, whose "
        "ledger is not read here: run the table with --project on that folder",
        "",
    ], table
    assert table[2].startswith("### "), table
    assert str(tmp_path.resolve()) not in "\n".join(table)
    _, of_team = _run(capsys, _table_argv(team, *_SWEEP_TABLE))
    assert of_team[0] == table[2], of_team
    assert [line for line in of_team if "kit project" in line] == []

    refuse(team / ".ai" / "team-map.md", "end marker removed")
    code, table = _run(capsys, _table_argv(orders, *_SWEEP_TABLE))

    assert code == 0
    assert table[:2] == [
        "usage table: this folder's kit project could not be measured, so its records may be "
        "in another folder's ledger",
        "",
    ], table
    assert table[2].startswith("### "), table


def test_two_folders_of_one_sweep_never_share_an_output_or_a_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-54's layout (team-project-collaboration#CH-27): a repository
    `orders/orders` inside the service `orders`, neither with `.ai/`, so both have the team
    folder as their kit project and one folder name; `usage sweep --project <team>/orders`
    sweeps `orders` into `folders/orders/` and holds the nested one back, not measured with the
    reason, and the run exits 0; no service gains `.ai/`."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are (none here).
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    team = _team(tmp_path / "team", ignores_usage=True)
    orders = team / "orders"
    nested = _repo(orders / "orders", ignores_usage=False)
    status = team / ".ai" / "tmp" / "usage-sweep" / "folders" / "orders" / "status.json"

    code, out = _run(capsys, _sweep_argv(orders))

    assert code == 0, out
    assert (
        "usage sweep: orders: not measured: its output folder is another folder's; "
        "nothing appended"
    ) in out, out
    assert json.loads(status.read_bytes())["state"] == "no_store"
    assert not (orders / ".ai").exists() and not (nested / ".ai").exists()


def test_the_sessions_of_a_repository_no_map_lists_stay_out_of_the_teams_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The layout of team-project-collaboration#TC-54 plus `private`, a member's repository in the
    team folder that the map does not list, with no `.ai/`, and `deep/private`, one nested
    deeper: the team folder is the kit project of both. The window holds a session of each and
    one of the listed `orders`. A sweep of the team folder records the session of `orders`
    alone. Then the team opts in, and a sweep, an append and a table in each of the two record
    nothing in the team's ledger, share nothing of it and name no other folder. The next sweep
    of the team folder shares the session of `orders`, the control, and none of theirs. Once
    git ignores the ledger of `private`, its session is recorded there."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    team = _team(tmp_path / "team", ignores_usage=True)
    private = _repo(team / "private", ignores_usage=False)
    deep = _repo(team / "deep" / "private", ignores_usage=False)
    for repository in (private, deep):
        assert (
            kit_project(repository) == team
        )  # guard: the rule that led to the team's files
    planted = {team / "orders": _S1, private: _S2, deep: _S3}
    for repository, session in planted.items():
        _stored(_store(home, repository), session, "2026-12-05")
    window = ("2026-12-01", "2026-12-10")
    aggregate = _one_session(tmp_path / "aggregate.json")

    days = ("--since", window[0], "--until", window[1])

    code, out = _run(capsys, _sweep_argv(team, *window))
    assert code == 0, out
    _write(kit_usage_path(team), "share = true\n")
    for folder in (private, deep):
        _, swept = _run(capsys, _sweep_argv(folder, *window))
        _, appended = _run(capsys, _append_argv(aggregate, folder, slug=_TEAM_TASK))
        _, table = _run(capsys, _table_argv(folder, *days))
        assert appended[0].startswith("usage not recorded:"), appended
        assert [line for line in (*swept, *appended) if "usage share:" in line] == []
        assert [line for line in table if "kit project" in line] == []
    assert _rows_of(team) == {(_S1, UNATTRIBUTED, "sweep")}

    code, out = _run(capsys, _sweep_argv(team, *window))
    assert code == 0, out
    shared = "".join(
        path.read_text(encoding="utf-8")
        for path in (team / ".ai" / "team-usage").rglob("*.jsonl")
    )
    assert _S1 in shared, out
    assert [s for s in (_S2, _S3, _SESSION_A) if s in shared] == []

    _write(private / ".gitignore", ".ai/\n")
    code, out = _run(capsys, _sweep_argv(private, *window))
    assert code == 0, out
    assert _rows_of(private) == {(_S2, UNATTRIBUTED, "sweep")}
    assert _rows_of(team) == {(_S1, UNATTRIBUTED, "sweep")}


@pytest.mark.parametrize("where", ["alone", "in a team folder"])
def test_a_worktrees_usage_outlives_it_in_the_main_folder_of_its_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], where: str
) -> None:
    """A linked worktree inside its repository, where Claude Code makes one: a repository alone,
    which holds an `.ai/` that git ignores, or one with none, in a team folder whose map does not
    list it. A record written in the worktree would go with `git worktree remove`, which says nothing.
    `usage append` there records in the repository's main folder; the worktree gains no `.ai/`, and
    the team's ledger no record."""
    team = _team(tmp_path / "team", ignores_usage=True)
    alone = where != "in a team folder"
    private = _repo((tmp_path if alone else team) / "private", ignores_usage=False)
    _write(private / ".gitignore", ".ai/\n.claude/\n")
    _git(private, "add", ".gitignore")
    _git(private, "commit", "-q", "-m", "ignores")
    if alone:
        (private / ".ai").mkdir()
    fix = linked_worktree(private, private / ".claude" / "worktrees" / "fix")
    aggregate = _one_session(tmp_path / "aggregate.json")

    code, out = _run(capsys, _append_argv(aggregate, fix, slug=_TEAM_TASK))

    assert (code, out[0]) == (
        0,
        "usage: appended 1, already present 0, not measured 0",
    ), out
    assert _rows_of(private) == {(_SESSION_A, _TEAM_TASK, "close")}
    assert not (fix / ".ai").exists()
    assert not (team / LEDGER_RELATIVE_PATH).exists()


@pytest.mark.parametrize("git_folder", [".git", ".bare"])
def test_a_worktree_of_a_bare_repository_keeps_its_own_usage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], git_folder: str
) -> None:
    """A bare repository in a folder that holds only its worktrees, in a team folder whose map does
    not list it. It has no main folder, whatever its git folder is called: git answers nothing
    there, so a record sent to it was written nowhere."""
    team = _team(tmp_path / "team", ignores_usage=True)
    source = _repo(tmp_path / "source", ignores_usage=False)
    _write(source / ".gitignore", ".ai/\n")
    _git(source, "add", ".gitignore")
    _git(source, "commit", "-q", "-m", "ignores")
    bare = team / "private" / git_folder
    _git(tmp_path, "clone", "-q", "--bare", "--no-local", str(source), str(bare))
    fix = linked_worktree(bare, team / "private" / "fix")
    aggregate = _one_session(tmp_path / "aggregate.json")

    code, out = _run(capsys, _append_argv(aggregate, fix, slug=_TEAM_TASK))

    assert (code, out[0]) == (
        0,
        "usage: appended 1, already present 0, not measured 0",
    ), out
    assert _rows_of(fix) == {(_SESSION_A, _TEAM_TASK, "close")}
    assert not (team / LEDGER_RELATIVE_PATH).exists()


def test_a_sweep_counts_the_records_of_a_repository_no_map_lists_in_its_own_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two sessions of a linked worktree of `private`, both in the team folder and neither in its
    map, last past the window, and the ledger of `private` holds a record of one: the sweep of the
    worktree counts only the other as waiting. Its kit project is the team folder, whose ledger
    holds neither."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    team = _team(tmp_path / "team", ignores_usage=True)
    private = _repo(team / "private", ignores_usage=False)
    _git(private, "commit", "-q", "--allow-empty", "-m", "first")
    fix = linked_worktree(private, team / "private-fix")
    for session in (_S1, _S2):
        _stored_across(_store(home, fix), session, "2027-01-08", "2027-01-09")
    bash = {"tools": {"main": {"Bash": 1}}}
    handoff = {**_session(_S1, counts=bash), "event": "handoff", "date": "2027-01-08"}
    _ledger(private, _lines(handoff))
    assert kit_project(fix) == team  # guard: not the folder of the ledger

    _, out = _run(capsys, _sweep_argv(fix, *_FIRST_WEEK))

    left = "sessions that last past --until, left to the next window: 1"
    assert f"usage sweep: .: {left}" in out, out


def test_a_team_ledger_git_would_track_is_refused_naming_the_team_project_and_the_fix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-55: the team folder without `.ai/usage/.gitignore`, whose
    `.gitignore` re-includes `.ai/`, so git would track `.ai/usage/`: exit 0, the one `usage not
    recorded` line names the team folder and the fix, `.ai/usage/.gitignore`, and nothing is
    written in the team folder's `.ai/usage/` or under `<team>/orders`."""
    team = _team(tmp_path / "team", ignores_usage=False)
    orders = team / "orders"
    aggregate = _one_session(tmp_path / "aggregate.json")
    before = _entries_under(orders)

    code, out = _run(capsys, _append_argv(aggregate, orders, slug=_TEAM_TASK))

    assert code == 0
    (line,) = out
    assert line.startswith(f"{_NOT_RECORDED}git would track "), line
    assert f"{LEDGER_RELATIVE_PATH} in {team};" in line, line
    assert ".ai/usage/.gitignore" in line, line
    assert not (team / ".ai" / "usage").exists()
    assert _entries_under(orders) == before


def test_a_listed_services_lessons_are_recorded_in_the_team_projects_ledger(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-164: the layout of #TC-54, with one entry in the team
    project's store file `demo-task.md` and a hand-off naming `demo-task`; `usage lessons
    --project <team>/orders`: the lesson record, its slug `demo-task`, lands in the team project's
    ledger, and nothing appears under `<team>/orders`."""
    team = _team(tmp_path / "team", ignores_usage=True)
    orders = team / "orders"
    _write(team / ".ai" / "handoffs" / "2026-12-21-demo-task.md", "Task: demo-task\n")
    context = {"Context": "a session in orders for demo-task", "Entity": "none"}
    _store_file(
        team, f"{_TEAM_TASK}.md", _entry("[2026-12-21] zz from orders", context)
    )
    before = _entries_under(orders)

    code, out = _run(capsys, _lessons_argv(orders))

    assert code == 0
    assert out == ["usage lessons: recorded 1, already recorded 0"]
    (record,) = _records(team)
    assert (record["type"], record["slug"], record["entryDate"]) == (
        "lesson",
        _TEAM_TASK,
        "2026-12-21",
    )
    assert record["key"] == entry_key("2026-12-21", "[2026-12-21] zz from orders")
    assert _entries_under(orders) == before


def _hashes_under(folder: Path) -> dict[str, str]:
    """Every file under `folder`, `.git` included, by relative path and SHA-256."""
    return {
        path.relative_to(folder).as_posix(): _sha(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


@_NOT_ROOT
def test_a_team_map_nobody_may_read_leaves_the_usage_commands_at_exit_0_with_the_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-171: the layout of #TC-54, a lesson in the team store, and the
    team map at mode 000. `usage append` and then `usage lessons` from `<team>/orders` each exit
    0 with one `usage not recorded:` line naming the map, and record nothing; no file under
    `<team>/orders` changes. Positive precondition, run once the map is readable again: the same
    two commands record the session and the lesson in the team project's ledger."""
    team = _team(tmp_path / "team", ignores_usage=True)
    orders = team / "orders"
    aggregate = _one_session(tmp_path / "aggregate.json")
    context = {"Context": "a session in orders for demo-task", "Entity": "none"}
    _store_file(team, f"{_TEAM_TASK}.md", _entry("[2026-12-21] zz unread", context))
    argvs = (
        _append_argv(aggregate, orders, slug=_TEAM_TASK),
        _lessons_argv(orders),
    )
    team_map = team / ".ai" / "team-map.md"
    before = _hashes_under(orders)
    mode = team_map.stat().st_mode
    team_map.chmod(0)
    try:
        refused = [_run(capsys, argv) for argv in argvs]
    finally:
        team_map.chmod(mode)

    for code, out in refused:
        assert code == 0, out
        (line,) = out
        assert line.startswith(
            f"{_NOT_RECORDED}the kit project could not be resolved: "
        ), line
        assert str(team / ".ai") in line and "team-map.md" in line, line
    assert not ledger_path(team).exists()
    assert _hashes_under(orders) == before
    recorded = [_run(capsys, argv) for argv in argvs]
    assert [(code, out[0]) for code, out in recorded] == [
        (0, "usage: appended 1, already present 0, not measured 0"),
        (0, "usage lessons: recorded 1, already recorded 0"),
    ]
    assert [record["type"] for record in _records(team)] == ["session", "lesson"]
    assert _hashes_under(orders) == before


def test_a_listed_services_usage_is_recorded_in_the_specs_repositorys_ledger(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-174, the `usage append` half: the specs layout, where
    `checks.find_project_root(<ws>/orders)` answers `orders`, so only rule 2 picks `specs`, with
    `<ws>/specs/.ai/usage/.gitignore`: the record lands in `<ws>/specs/.ai/usage/ledger.jsonl`, and
    `<ws>/orders/.ai` never exists."""
    ws = specs_team_layout(tmp_path / "team")
    orders, specs = ws / "orders", ws / "specs"
    _write(specs / ".ai" / "usage" / ".gitignore", _SELF_IGNORING)
    aggregate = _one_session(tmp_path / "aggregate.json")

    code, out = _run(capsys, _append_argv(aggregate, orders, slug=_TEAM_TASK))

    assert code == 0
    assert out[0] == "usage: appended 1, already present 0, not measured 0", out
    assert [(r["session"], r["slug"]) for r in _records(specs)] == [
        (_SESSION_A, _TEAM_TASK)
    ]
    assert not (orders / ".ai").exists()
