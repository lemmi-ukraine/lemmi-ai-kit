"""The usage ledger (`lemmi_ai_kit.usage_ledger`): where it lives, when git lets it be written,
the OS lock, append-only records where the newest measured one wins, the slug rule, and the
lesson records (key, slug, written and derived entities).

WHAT KEEPS IT HONEST. Every test drives the real functions against real temporary folders and
the real `git`; the process cases (TC-54 to TC-56) start real interpreters that take the real OS
lock, and each carries a guard that fails the case when it did not test what it names (two
writers that never overlapped, a helper that never held the lock). Every refusal has a control
beside it that writes. Git's global and system config are replaced by the test's own, so a
developer's settings (an excludes file, hooks) cannot reach a run. Session ids, slugs and
registry rows are synthetic.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest

from lemmi_ai_kit import __version__, checks, usage_commands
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
    read_ledger,
    record_problem,
    session_record,
    sessions_with_measured_record,
    slug_is_valid,
)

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
    # The reason names the line to add and the file to add it to (UC-02 E5).
    assert "'.ai/usage/'" in outcome.reason
    assert str(folder / ".gitignore") in outcome.reason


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
    assert read.malformed_lines == (3, 4)
    assert read.unknown_version == 2
    assert read.unknown_shape == 2
    # Line 9 holds a U+2028 inside a string: lines split on LF only, so it is one record.
    assert len(read.records) == 3
    assert read_ledger(tmp_path / "nowhere").exists is False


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


# --- lesson keys (TC-44) ------------------------------------------------------------------------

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
        "commands": [{"name": "zz-report", "id": "LAK-C001", "aliases": _NO_ALIASES}],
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


# --- lesson entities (TC-47) --------------------------------------------------------------------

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

    assert (derived, entities) == (False, ("plan-critic", "task-learnings", "cc:Bash"))
    only_fenced = entry.replace(
        "- **Entity**: plan-critic\n- **Entity**: task-learnings, cc:Bash\n", ""
    )
    (without_real_lines,) = parse_learning_entries(_buffer(only_fenced))
    assert (
        without_real_lines.entity == ""
    )  # the fenced example is not the entry's Entity


# --- `usage append` and `usage lessons` (UC-02): the commands task-learnings runs ----------------
#
# Every case below drives the real `main([...])` against a real repository and the real `git`. An
# aggregate is written by hand as small JSON in the shape of `kitusage-shape.md`; only TC-87 runs the
# real extractor, on a synthetic store. Each expected number is counted from the case text.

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


# --- TC-38: one record per session, the classes and the denominators ---------------------------


def test_tc_38_append_writes_a_record_per_session_and_prints_the_classes_and_denominators(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-38: sessions A and B measured, C in `unmeasured`; A holds 2 unknown shapes, 1 unmapped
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
    """TC-38 (NFR-05): records not counted is every figure of every appended session but the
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
    """UC-02 A2, A3, NFR-03 b and c: the same aggregate twice leaves one row per (session, slug)
    and keeps the older records; another slug is new again; a session this run could not measure
    keeps its row; a session twice in one aggregate is new once and already present once."""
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
    _, doubled = _run(capsys, _append_argv(twice, folder, slug="third-task"))
    assert doubled[0] == "usage: appended 1, already present 1, not measured 0"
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


def test_a_relative_aggregate_is_read_against_the_project_and_a_non_folder_project_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    _one_session(folder / "out" / "aggregate.json")

    # The working directory is the repository root of the kit, where no `out/` is.
    code, out = _run(capsys, _append_argv(Path("out") / "aggregate.json", folder))

    assert code == 0
    assert out[0] == "usage: appended 1, already present 0, not measured 0"

    plain = _write(tmp_path / "a-file", "x")
    code, refused = _run(capsys, _append_argv(tmp_path / "aggregate.json", plain))
    assert code == 0
    assert refused[0].startswith(_NOT_RECORDED + "--project is not a folder"), refused
    code, refused = _run(capsys, _lessons_argv(plain))
    assert code == 0
    assert refused[0].startswith(_NOT_RECORDED + "--project is not a folder"), refused


def test_a_relative_project_is_the_working_directorys_as_lint_reads_it(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A relative `--project` resolves against the working directory, as `lint --project` does
    (the printed-command guard of TC-89, not a refusal here, keeps a skill from printing one)."""
    folder = _repo(tmp_path / "repo", ignores_usage=True)
    aggregate = _one_session(tmp_path / "aggregate.json")
    # Process state the code reads: the working directory.
    monkeypatch.chdir(folder)

    code, out = _run(capsys, _append_argv(aggregate, Path(".")))

    assert code == 0
    assert out[0] == "usage: appended 1, already present 0, not measured 0"
    assert len(_records(folder)) == 1


# --- TC-39: a usage error exits 2 and writes nothing -----------------------------------------


def test_tc_39_a_bad_event_and_a_missing_slug_exit_2_and_write_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-39: on an empty ledger, `--event merge` and then no `--slug` each exit 2 with the ledger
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


# --- TC-43, TC-45, TC-46: the lessons -----------------------------------------------------------


def test_tc_43_lessons_records_each_entry_with_its_entities(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-43: E1 names an id and `cc:Bash`, E2 names `none`, E3 has no Entity line and its Finding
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
    """TC-45: TC-43's ledger, `usage lessons` again, then on buffers with no new entry (a body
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
    assert (code, absent) == (0, ["usage lessons: no learnings buffer"])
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
    """TC-46: a hand-off of sample-task and one of third-task, and a ledger session record of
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
    """D-09: the hand-offs and the ledger of a folder directly inside the project that holds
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


# --- TC-48: what git says of the ledger decides whether anything is written ------------------


def test_tc_48_row_1_and_3_an_ignored_repository_and_a_folder_outside_git_are_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-48 rows 1 (the control: `.ai/usage/` ignored) and 3 (no `.git` in or above the folder)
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
    """TC-48 row 2 (`usage append`) and row 6 (`usage lessons`) on a repository without the ignore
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


# --- TC-49 and TC-50: a malformed ledger stops the append -----------------------------------


def test_tc_49_a_non_json_line_stops_the_append_and_names_the_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-49: a ledger of 3 lines whose line 2 is not JSON: nothing written, the file's SHA-256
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
    """TC-50: what a crash mid-write leaves, the third record cut with no newline: as TC-49, naming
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


# --- TC-53: the slug rule, and a refused slug is never echoed ---------------------------------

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
    """TC-53: `ab-cd`, `a1-b2-c3-d4-e5` and a 2-word slug of 40 characters are written; each of five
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


# --- TC-57: why usage was not recorded differs per cause --------------------------------------


def test_tc_57_a_missing_a_non_json_and_an_older_aggregate_each_say_why_and_write_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-57: `--aggregate` names a missing file, a file that is not JSON, an aggregate with no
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


# --- TC-87: nothing the operator typed reaches the ledger ----------------------------------------

_EXTRACTOR = (
    Path(__file__).resolve().parents[1]
    / "plugins"
    / "core"
    / "skills"
    / "session-retrospective"
    / "scripts"
    / "extract_sessions.py"
)
_FIELDS_OF_TYPE: dict[str, tuple[str, ...]] = {
    "session": SESSION_FIELDS,
    "lesson": LESSON_FIELDS,
}


def _leaks(ledger_bytes: bytes, folder: Path) -> list[str]:
    """Each planted string, and each part of the temporary folder's path, that the bytes hold."""
    forbidden = ("zzsent", str(folder), folder.name, folder.parent.name)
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
    """TC-87: a synthetic store holds an operator turn with `zzsent-message`, a Bash command with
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
