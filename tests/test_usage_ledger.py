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
from pathlib import Path
from typing import cast

import pytest

from lemmi_ai_kit import checks
from lemmi_ai_kit.manifest import registry_from_data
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
