"""`usage check` (`lemmi_ai_kit.usage_check`): the gate a team's CI runs on every change to the team
folder `.ai/team-usage/`, which may only grow, by whole team files of records.

WHAT KEEPS IT HONEST. Every case drives the real command (`main(["usage", "check", ...])`) on a
real temporary repository made with the real `git`, which reads a global config of the ledger
tests' own and no system config (`_git_home`), so a developer's hooks, excludes or identity cannot
decide a case. Commit times are set through `GIT_COMMITTER_DATE` and `GIT_AUTHOR_DATE`. Team files
are planted by the test, name and lines chosen, where a case is about what the check refuses, and
are written by the build's own share (`usage append`, `usage lessons`, `usage sweep`) where it is
about what the share writes; the two members' case runs the share, the table, the check and the
close line together. Each table's first row is the check's known negative and its other rows are
known positives; each expected value is counted by hand from the case's own names, lines and
dates, never from another case's verdict. Every planted record carries the slug
`zzsent-sample-task`, so `leaks`, the share's scan of printed lines, finds any record text the
check prints; session ids are synthetic. Planted files and commits are dated from one day of the
past, so no case depends on today's month; the cases about the check's own clock read the real
UTC clock.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from test_close_state import (
    _UNCHANGED,  # pyright: ignore[reportPrivateUsage]
    _close,  # pyright: ignore[reportPrivateUsage]
)
from test_close_state import (
    _repo as _task_repository,  # pyright: ignore[reportPrivateUsage]
)
from test_usage_ledger import (  # the usage cases' shared fixture and builders
    _append_argv,  # pyright: ignore[reportPrivateUsage]
    _buffer_file,  # pyright: ignore[reportPrivateUsage]
    _entry,  # pyright: ignore[reportPrivateUsage]
    _git_home,  # noqa: F401  # pyright: ignore[reportPrivateUsage, reportUnusedImport]
    _lessons_argv,  # pyright: ignore[reportPrivateUsage]
    _one_session,  # pyright: ignore[reportPrivateUsage]
    _run,  # pyright: ignore[reportPrivateUsage]
    _store,  # pyright: ignore[reportPrivateUsage]
    _stored,  # pyright: ignore[reportPrivateUsage]
)
from test_usage_share import (
    _day,  # pyright: ignore[reportPrivateUsage]
    _repeated_across,  # pyright: ignore[reportPrivateUsage]
    leaks,
)

from lemmi_ai_kit.cli import main
from lemmi_ai_kit.usage_ledger import (
    LedgerRecord,
    entry_key,
    ledger_path,
    record_problem,
    session_record,
)
from lemmi_ai_kit.usage_team import team_file_name, temporary_name

_ZZSENT = "zzsent-sample-task"
_NO_ENTITY = {"Context": "zz-note", "Entity": "none"}
_TEAM = ".ai/team-usage"
_NOTE = "usage check: note: rule 3: "
_NOT_MEASURED = "usage check: could not measure: "
_FINDING = re.compile(
    r"usage check: rule (?P<rule>[123]): (?P<path>.+?)(?:, line (?P<line>[0-9]+))?: "
    r"(?P<what>.+)"
)
_SUMMARY = re.compile(
    r"usage check: ([0-9]+) file\(s\) added, ([0-9]+) record\(s\) read, "
    r"([0-9]+) finding\(s\)"
)
_SECOND = datetime.timedelta(seconds=1)
_MINUTE = datetime.timedelta(minutes=1)
_HOUR = datetime.timedelta(hours=1)
_HOUR_SECONDS = 3600
# The day planted files and commits are dated from: in the past, so every commit is long before
# the check's clock, and fixed, so no case depends on today's month.
_DAY = datetime.datetime(2026, 11, 16, 10, 0, 0, tzinfo=datetime.UTC)
_POSIX = pytest.mark.skipif(
    sys.platform == "win32",
    reason="a symbolic link and a FIFO are POSIX only here, as CI is",
)
_NOT_ROOT = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="a folder's mode decides the case: POSIX only, and root ignores it",
)
# Spellings of the team folder that differ from it only in letter case: in its second part, in its
# first, and by a letter that folds to an ASCII one (a file system that ignores case, as macOS's
# does by default, takes the long s for an s).
_OTHER_CASES = (".ai/Team-Usage", ".AI/team-usage", ".ai/team-uſage")
_OTHER_CASE_IDS = (
    "another-case-in-its-second-part",
    "another-case-in-its-first-part",
    "a-letter-that-folds-to-ascii",
)


# --- records and lines --------------------------------------------------------------------------


def _sid(number: int) -> str:
    """A synthetic session id."""
    return f"00000000-0000-0000-0000-{number:012d}"


def _stamp(moment: datetime.datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC).replace(microsecond=0)


def _session(
    number: int, at: datetime.datetime | str, *, day: str = "", bash: int = 1
) -> LedgerRecord:
    """A session record of the ledger's own builder, under the slug that marks record text."""
    stamp = at if isinstance(at, str) else _stamp(at)
    return session_record(
        session=_sid(number),
        slug=_ZZSENT,
        event="close",
        date=day or stamp[:10],
        at=stamp,
        measured=True,
        kit="0.0.0-test",
        cc=["9.9.9"],
        counts={"tools": {"main": {"Bash": bash}, "agent": {}, "workflow": {}}},
        not_counted={},
    )


def _lesson(
    number: int, at: str, entities: Sequence[str], *, entry_date: str = "2026-11-02"
) -> LedgerRecord:
    """A lesson record whose key is that of the synthetic entry `number`."""
    record: LedgerRecord = {
        "v": 1,
        "type": "lesson",
        "key": entry_key("2026-11-02", f"[2026-11-02] zz lesson {number}"),
        "slug": _ZZSENT,
        "entryDate": entry_date,
        "entities": list(entities),
        "derived": False,
        "at": at,
    }
    assert record_problem(record) is None
    return record


def _line(record: Mapping[str, object]) -> bytes:
    """A record as the ledger's own writer writes it, without its LF."""
    return json.dumps(
        record, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _lines(*records: Mapping[str, object]) -> bytes:
    return b"".join(_line(record) + b"\n" for record in records)


# --- repositories -------------------------------------------------------------------------------


def _git(repo: Path, *args: str, when: datetime.datetime | None = None) -> str:
    """`git <args>` in `repo`, signing off; with `when`, the commit's author and committer time.
    Returns its output, stripped; fails the case when git fails."""
    env = dict(
        os.environ
    )  # the child's own environment: the times of the commit it makes
    if when is not None:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = (
            f"@{int(when.timestamp())} +0000"
        )
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=repo,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, (args, done.stderr)
    return done.stdout.strip()


def _commit(
    repo: Path, message: str, when: datetime.datetime | None, *, stage: bool = True
) -> str:
    """Commit everything (or, without `stage`, the index as it is) at `when`; its id."""
    if stage:
        _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message, when=when)
    return _git(repo, "rev-parse", "HEAD")


def _repository(root: Path) -> Path:
    """A repository on `main` with one commit, a README, dated the day before `_DAY`."""
    repo = root / "team"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "README.md").write_bytes(b"a team repository\n")
    _commit(repo, "first", _DAY - datetime.timedelta(days=1))
    return repo


def _put(repo: Path, path: str, data: bytes) -> str:
    """Write `data` at `path`, from the repository's top; returns `path`."""
    target = repo.joinpath(*path.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return path


def _index_put(repo: Path, path: str, data: bytes) -> str:
    """Stage `data` at `path` in the index alone, its letters as given, and return `path`: in the
    working tree, a file system that ignores case would put a folder's case variant into the
    folder itself, while git records the path as it is spelled on every file system."""
    blob = repo.parent / "staged-blob"
    blob.write_bytes(data)
    obj = _git(repo, "hash-object", "-w", "--no-filters", "--", str(blob))
    _git(repo, "update-index", "--add", "--cacheinfo", f"100644,{obj},{path}")
    return path


def _named(at: datetime.datetime, suffix: str, event: str = "close") -> str:
    """The path, from the repository's top, of the team file named for `at`."""
    return f"{_TEAM}/{team_file_name(at, event, suffix)}"


def _plant(repo: Path, at: datetime.datetime, suffix: str, data: bytes) -> str:
    return _put(repo, _named(at, suffix), data)


# --- the check and what it printed --------------------------------------------------------------


def _check(
    capsys: pytest.CaptureFixture[str], repo: Path, base: str = "main"
) -> tuple[int, list[str]]:
    """`usage check` on `repo` against `base`; its lines are scanned for a record's text, the
    temporary folder's path, the home folder and the user's name."""
    code, out = _run(capsys, ["usage", "check", "--project", str(repo), "--base", base])
    assert leaks(out, folders=[repo.parent], texts=[_ZZSENT]) == [], out
    return code, out


@dataclass(frozen=True)
class _Seen:
    """A check's lines, read: each finding as (rule, path, line, what broke), the notes, and the
    summary's files added, records read and findings."""

    findings: list[tuple[int, str, int, str]]
    notes: list[str]
    summary: tuple[int, int, int]


def _seen(out: Sequence[str]) -> _Seen:
    findings: list[tuple[int, str, int, str]] = []
    notes: list[str] = []
    for line in out[:-1]:
        if line.startswith(_NOTE):
            notes.append(line)
            continue
        match = _FINDING.fullmatch(line)
        assert match is not None, out
        findings.append(
            (int(match["rule"]), match["path"], int(match["line"] or 0), match["what"])
        )
    summary = _SUMMARY.fullmatch(out[-1]) if out else None
    assert summary is not None, out
    return _Seen(findings, notes, (int(summary[1]), int(summary[2]), int(summary[3])))


@dataclass(frozen=True)
class _Expect:
    """A case's verdict, counted by hand: the exit code; each finding as (rule, path, line, a word
    of what broke); the summary's files added, records read and findings; the base to check
    against."""

    code: int
    findings: list[tuple[int, str, int, str]]
    summary: tuple[int, int, int]
    base: str = "main"


def _verdict(code: int, out: Sequence[str], expect: _Expect) -> _Seen:
    seen = _seen(out)
    assert code == expect.code, out
    assert [finding[:3] for finding in seen.findings] == [
        finding[:3] for finding in expect.findings
    ], out
    for (_, _, _, what), (_, _, _, word) in zip(
        seen.findings, expect.findings, strict=True
    ):
        assert word in what, (word, out)
    assert seen.summary == expect.summary, out
    return seen


# --- only additions -----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Base:
    """A team repository whose `main` holds two team files, each of one record, on the branch
    `change` made from it; `start` is the commit before either existed."""

    repo: Path
    first: str
    second: str
    start: str


def _base(root: Path) -> _Base:
    repo = _repository(root)
    start = _git(repo, "rev-parse", "HEAD")
    first = _plant(repo, _DAY, "0000000a", _lines(_session(1, _DAY - _MINUTE)))
    second = _plant(repo, _DAY + _MINUTE, "0000000b", _lines(_session(2, _DAY)))
    _commit(repo, "two team files", _DAY + 5 * _MINUTE)
    _git(repo, "switch", "-q", "-c", "change")
    return _Base(repo, first, second, start)


_CHANGED_AT = _DAY + 10 * _MINUTE


def _a_file_added(base: _Base) -> _Expect:
    _plant(base.repo, _DAY + 2 * _MINUTE, "0000000c", _lines(_session(3, _DAY)))
    _commit(base.repo, "a third file", _CHANGED_AT)
    return _Expect(0, [], (1, 1, 0))


def _a_digit_changed(base: _Base) -> _Expect:
    target = base.repo / base.first
    data = target.read_bytes()
    assert data.count(b'"Bash":1') == 1
    target.write_bytes(data.replace(b'"Bash":1', b'"Bash":2'))
    _commit(base.repo, "a count changed", _CHANGED_AT)
    return _Expect(1, [(1, base.first, 0, "modified")], (0, 0, 1))


def _made_executable(base: _Base) -> _Expect:
    _git(base.repo, "update-index", "--chmod=+x", "--", base.first)
    _commit(base.repo, "made executable", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, base.first, 0, "mode")], (0, 0, 1))


def _deleted(base: _Base) -> _Expect:
    _git(base.repo, "rm", "-q", "--", base.first)
    _commit(base.repo, "deleted", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, base.first, 0, "deleted")], (0, 0, 1))


def _renamed(base: _Base) -> _Expect:
    """Renamed to the name of its own time plus one second, which passes rules 2 and 3: the
    one finding is the deletion; the added name brings its one record."""
    renamed = _named(_DAY + _SECOND, "0000000a")
    _git(base.repo, "mv", "--", base.first, renamed)
    _commit(base.repo, "renamed", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, base.first, 0, "deleted")], (1, 1, 1))


def _replaced_by_a_link(base: _Base) -> _Expect:
    target = base.repo / base.second
    target.unlink()
    os.symlink("../../../README.md", target)
    _commit(base.repo, "a link in a file's place", _CHANGED_AT)
    return _Expect(1, [(1, base.second, 0, "link")], (0, 0, 1))


def _a_link_added(base: _Base) -> _Expect:
    """A link is no regular file: the summary counts no file added."""
    path = _named(_DAY + 3 * _MINUTE, "0000000d")
    os.symlink("../../../README.md", base.repo / path)
    _commit(base.repo, "a link", _CHANGED_AT)
    return _Expect(1, [(1, path, 0, "link")], (0, 0, 1))


def _a_submodule_added(base: _Base) -> _Expect:
    path = _named(_DAY + 3 * _MINUTE, "0000000e")
    commit = _git(base.repo, "rev-parse", "HEAD")
    _git(base.repo, "update-index", "--add", "--cacheinfo", f"160000,{commit},{path}")
    _commit(base.repo, "a gitlink", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, path, 0, "submodule")], (0, 0, 1))


def _a_submodule_its_gitmodules_ignores(base: _Base) -> _Expect:
    """A gitlink with a committed `.gitmodules` that sets `ignore = all` for it, which git's diff
    follows unless told never to ignore a submodule."""
    path = _named(_DAY + 3 * _MINUTE, "0000000e")
    commit = _git(base.repo, "rev-parse", "HEAD")
    modules = f'[submodule "usage"]\n\tpath = {path}\n\turl = ./usage\n\tignore = all\n'
    _put(base.repo, ".gitmodules", modules.encode("ascii"))
    _git(base.repo, "add", "--", ".gitmodules")
    _git(base.repo, "update-index", "--add", "--cacheinfo", f"160000,{commit},{path}")
    _commit(base.repo, "a gitlink its .gitmodules ignores", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, path, 0, "submodule")], (0, 0, 1))


def _an_executable_file_added(base: _Base) -> _Expect:
    """A team file of one valid record, added with its executable bit: the share writes none, so
    rule 1 finds the mode, and the file's line is still read."""
    path = _plant(base.repo, _DAY + 2 * _MINUTE, "0000000c", _lines(_session(3, _DAY)))
    _git(base.repo, "add", "--chmod=+x", "--", path)
    _commit(base.repo, "an executable file", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, path, 0, "executable")], (1, 1, 1))


def _a_link_in_the_folders_place(base: _Base) -> _Expect:
    """From the commit before the two files, a link committed at `.ai/team-usage` itself, which
    no pathspec of the folder's contents names."""
    _git(base.repo, "switch", "-q", "-c", "folder-link", base.start)
    shutil.rmtree(base.repo / ".ai", ignore_errors=True)
    (base.repo / ".ai").mkdir()
    os.symlink("..", base.repo / _TEAM)
    _commit(base.repo, "a link in the folder's place", _CHANGED_AT)
    return _Expect(1, [(1, _TEAM, 0, "link")], (0, 0, 1), base=base.start)


def _a_file_in_the_folders_place(base: _Base) -> _Expect:
    """From the commit before the two files, a regular file at `.ai/team-usage` itself: a finding,
    and no file added under the folder."""
    _git(base.repo, "switch", "-q", "-c", "folder-file", base.start)
    shutil.rmtree(base.repo / ".ai", ignore_errors=True)
    _put(base.repo, _TEAM, _THREE + b"\n")
    _commit(base.repo, "a file in the folder's place", _CHANGED_AT)
    return _Expect(1, [(1, _TEAM, 0, "folder's place")], (0, 0, 1), base=base.start)


def _the_link_in_the_folders_place_deleted(base: _Base) -> _Expect:
    """A link committed at `.ai/team-usage` itself, then deleted, checked against the commit that
    holds it: the deletion is a finding."""
    _git(base.repo, "switch", "-q", "-c", "folder-link", base.start)
    shutil.rmtree(base.repo / ".ai", ignore_errors=True)
    (base.repo / ".ai").mkdir()
    os.symlink("..", base.repo / _TEAM)
    link = _commit(base.repo, "a link in the folder's place", _CHANGED_AT)
    _git(base.repo, "rm", "-q", "--", _TEAM)
    _commit(base.repo, "the link deleted", _CHANGED_AT + _MINUTE, stage=False)
    return _Expect(1, [(1, _TEAM, 0, "deleted")], (0, 0, 1), base=link)


def _a_file_under_another_case(spelling: str) -> Callable[[_Base], _Expect]:
    """A file of a team file's name under `spelling`, holding a changed copy of a held record, a
    new record and a malformed line: one finding of rule 1 naming the case, and nothing in it is
    read, so no finding of rule 2 or 3 and no record read."""

    def change(base: _Base) -> _Expect:
        name = team_file_name(_DAY + 2 * _MINUTE, "close", "0000000c")
        lines = _lines(
            _session(1, _DAY - _MINUTE, bash=99), _session(7, _DAY, bash=500)
        )
        path = _index_put(base.repo, f"{spelling}/{name}", lines + b'{"v": 1, \n')
        _commit(base.repo, "a team file under another case", _CHANGED_AT, stage=False)
        # The command prints ASCII alone, each other character as '?'.
        shown = path.encode("ascii", "replace").decode("ascii")
        return _Expect(1, [(1, shown, 0, "letter case")], (0, 0, 1))

    return change


def _a_file_at_another_case_of_the_folders_place(base: _Base) -> _Expect:
    path = _index_put(base.repo, ".ai/Team-Usage", _THREE + b"\n")
    _commit(base.repo, "a file at another case of the folder", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, path, 0, "at .ai/Team-Usage, which differs")], (0, 0, 1))


def _a_team_file_and_one_under_another_case(base: _Base) -> _Expect:
    """One commit adds a valid team file and a file under another case: the variant is the one
    finding; the team file is read and dated by that commit."""
    _index_put(base.repo, _named(_FILE_AT, "0000000c"), _THREE + b"\n")
    name = team_file_name(_FILE_AT, "close", "0000000d")
    variant = _index_put(base.repo, f"{_OTHER_CASES[0]}/{name}", _THREE + b"\n")
    _commit(base.repo, "a team file and a variant", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, variant, 0, "under .ai/Team-Usage, which")], (1, 1, 1))


def _a_file_at_a_mixed_case_of_the_folders_place(base: _Base) -> _Expect:
    """A file at `.Ai/team-usage`, its top folder's letters in mixed case: git matches a pathspec
    by its exact letters, so the change lists it only under a pathspec of that spelling."""
    path = _index_put(base.repo, ".Ai/team-usage", _THREE + b"\n")
    _commit(base.repo, "a file at a mixed case of the folder", _CHANGED_AT, stage=False)
    return _Expect(1, [(1, path, 0, "at .Ai/team-usage, which differs")], (0, 0, 1))


def _a_file_under_another_case_moved_into_the_folder(base: _Base) -> _Expect:
    """A file under `.AI/team-usage/` that the base holds, as a merge over the check would leave
    it, moved into the team folder under its own name: the variant's path is one finding of rule
    1 naming a deletion, and the file it became is read and passes."""
    name = team_file_name(_FILE_AT, "close", "0000000c")
    variant = _index_put(base.repo, f"{_OTHER_CASES[1]}/{name}", _THREE + b"\n")
    held = _commit(base.repo, "a file under another case", _CHANGED_AT, stage=False)
    # The index alone: on a file system that ignores case, the variant's working-tree path is a
    # path of the team folder.
    _git(base.repo, "update-index", "--force-remove", "--", variant)
    _index_put(base.repo, f"{_TEAM}/{name}", _THREE + b"\n")
    _commit(base.repo, "moved into the team folder", _CHANGED_AT + _MINUTE, stage=False)
    deleted = "deleted under .AI/team-usage, which differs"
    return _Expect(1, [(1, variant, 0, deleted)], (1, 1, 1), base=held)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_a_file_added, id="an-added-team-file-passes"),
        pytest.param(_a_digit_changed, id="a-digit-changed"),
        pytest.param(_made_executable, id="its-mode-made-executable"),
        pytest.param(_deleted, id="deleted"),
        pytest.param(_renamed, id="renamed-seen-as-its-deletion"),
        pytest.param(_replaced_by_a_link, id="replaced-by-a-link", marks=_POSIX),
        pytest.param(_a_link_added, id="a-link-added", marks=_POSIX),
        pytest.param(_a_submodule_added, id="a-submodule-added"),
        pytest.param(
            _a_submodule_its_gitmodules_ignores,
            id="a-submodule-added-that-gitmodules-ignores",
        ),
        pytest.param(_an_executable_file_added, id="an-executable-file-added"),
        pytest.param(
            _a_link_in_the_folders_place, id="a-link-in-the-folders-place", marks=_POSIX
        ),
        pytest.param(_a_file_in_the_folders_place, id="a-file-in-the-folders-place"),
        pytest.param(
            _the_link_in_the_folders_place_deleted,
            id="the-link-in-the-folders-place-deleted",
            marks=_POSIX,
        ),
        *(
            pytest.param(
                _a_file_under_another_case(spelling), id=f"a-file-under-{which}"
            )
            for which, spelling in zip(_OTHER_CASE_IDS, _OTHER_CASES, strict=True)
        ),
        pytest.param(
            _a_file_at_another_case_of_the_folders_place,
            id="a-file-at-another-case-of-the-folders-place",
        ),
        pytest.param(
            _a_team_file_and_one_under_another_case,
            id="a-team-file-and-one-under-another-case",
        ),
        pytest.param(
            _a_file_under_another_case_moved_into_the_folder,
            id="a-file-under-another-case-moved-into-the-folder",
        ),
        # The top folder in mixed case, under it and at the folder's place: the change lists
        # each only under a pathspec of its own spelling.
        pytest.param(
            _a_file_under_another_case(".aI/team-usage"),
            id="a-file-under-mixed-case-in-its-first-part",
        ),
        pytest.param(
            _a_file_at_a_mixed_case_of_the_folders_place,
            id="a-file-at-a-mixed-case-of-the-folders-place",
        ),
    ],
)
def test_only_an_added_regular_file_passes_and_any_other_change_is_one_finding(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[_Base], _Expect],
) -> None:
    """Rule 1 over git's kinds of change, renames off: an added file of the share's mode passes;
    a change of content or mode, a deletion, a rename, a link, a submodule (also one that a
    committed `.gitmodules` ignores), an executable file, and an entry at the folder's own path
    or its deletion are each one finding naming the path and the kind of change. So is each path
    at or under a spelling of the folder that differs only in letter case, committed with its
    letters as given, whose content is never read. The summary counts the regular files added
    under the folder."""
    base = _base(tmp_path)
    expect = change(base)

    code, out = _check(capsys, base.repo, expect.base)

    _verdict(code, out, expect)


# --- only team files of records -----------------------------------------------------------------

_FILE_AT = _DAY + 2 * _MINUTE
_VALID = _named(_FILE_AT, "0000000c")
_NAME = _VALID.rsplit("/", 1)[1]
_THREE = _line(_session(3, _DAY))
_FOUR = _line(_session(4, _DAY + _MINUTE))


def _with_name(path: str, data: bytes = _THREE + b"\n") -> Callable[[Path], str]:
    def plant(repo: Path) -> str:
        return _put(repo, path, data)

    return plant


def _home_shaped_key() -> str:
    """A `counts` key shaped as an absolute home path under the sentinel, joined from fragments so
    that no published file holds a literal home path."""
    return "/" + "home/zzsent/notes"


def _refused_counts_line() -> bytes:
    tools: dict[str, object] = {"main": {"Bash": 1}, "agent": {}, "workflow": {}}
    counts: dict[str, object] = {"tools": tools, _home_shaped_key(): 1}
    record: LedgerRecord = {**_session(3, _DAY), "counts": counts}
    assert record_problem(record) is not None
    return _line(record)


def _version_two_line() -> bytes:
    return _line({**_session(3, _DAY), "v": 2})


def _row(
    plant: Callable[[Path], str],
    line: int,
    word: str,
    summary: tuple[int, int, int],
    name: str,
) -> object:
    """A row of the table below: exit 1 with one finding of rule 2 when `word` is set."""
    return pytest.param(plant, line, word, summary, id=name)


_TEMPORARY = f"{_TEAM}/{temporary_name(_VALID.removeprefix(_TEAM + '/'))}"
_TEAM_FILES = [
    _row(
        _with_name(_VALID, _THREE + b"\n" + _FOUR + b"\n"),
        0,
        "",
        (1, 2, 0),
        "a-team-file-passes",
    ),
    _row(_with_name(f"{_TEAM}/2026-11/README.md"), 0, "name", (1, 0, 1), "a-readme"),
    _row(_with_name(_TEMPORARY), 0, "temporary", (1, 0, 1), "a-temporary-file"),
    _row(
        _with_name(f"{_TEAM}/2026-10/{_NAME}"),
        0,
        "month folder",
        (1, 0, 1),
        "a-month-folder-its-time-does-not-name",
    ),
    _row(
        _with_name(f"{_TEAM}/{_NAME}"),
        0,
        "month folder",
        (1, 0, 1),
        "at-the-folders-top",
    ),
    _row(
        _with_name(f"{_TEAM}/2026-11/{_NAME.replace('-close-', '-deploy-')}"),
        0,
        "name",
        (1, 0, 1),
        "an-event-outside-the-four",
    ),
    _row(
        _with_name(f"{_TEAM}/2026-11/{_NAME.replace('0000000c', '0000000C')}"),
        0,
        "name",
        (1, 0, 1),
        "uppercase-hex-digits",
    ),
    _row(_with_name(_VALID, b""), 0, "empty", (1, 0, 1), "an-empty-file"),
    _row(
        _with_name(_VALID, b"\xef\xbb\xbf" + _THREE + b"\n"),
        0,
        "byte-order mark",
        (1, 1, 1),
        "a-byte-order-mark-before-its-first-line",
    ),
    _row(
        _with_name(_VALID, _THREE + b"\n\n" + _FOUR + b"\n"),
        2,
        "blank",
        (1, 2, 1),
        "a-blank-line-between-two-records",
    ),
    _row(
        _with_name(_VALID, _THREE + b'\n{"v": 1, "type": "session", \n'),
        2,
        "JSON",
        (1, 1, 1),
        "a-malformed-line",
    ),
    _row(
        _with_name(_VALID, _THREE + b"\n" + _FOUR),
        2,
        "LF",
        (1, 1, 1),
        "a-last-line-without-its-lf",
    ),
    _row(
        _with_name(_VALID, _refused_counts_line() + b"\n"),
        1,
        "shape",
        (1, 0, 1),
        "a-counts-key-shaped-as-a-home-path",
    ),
    _row(
        _with_name(_VALID, _version_two_line() + b"\n"),
        1,
        "version",
        (1, 0, 1),
        "a-record-of-version-two",
    ),
]


@pytest.mark.parametrize(("plant", "line", "word", "summary"), _TEAM_FILES)
def test_an_added_file_must_be_a_team_file_whose_every_line_the_gate_accepts(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    plant: Callable[[Path], str],
    line: int,
    word: str,
    summary: tuple[int, int, int],
) -> None:
    """Rule 2 over an added file's name, place and lines: a file of another name is one finding
    and its lines are not read; an empty file and a byte-order mark, which no share writes, are
    each a finding of the file, and a blank, malformed or torn line and a record the gate refuses
    each a finding naming its line. No printed line holds the planted key or any record's
    text."""
    base = _base(tmp_path)
    path = plant(base.repo)
    _commit(base.repo, "an added file", _CHANGED_AT)
    findings = [(2, path, line, word)] if word else []
    expect = _Expect(1 if findings else 0, findings, summary)

    found, out = _check(capsys, base.repo)

    _verdict(found, out, expect)
    assert not any("zzsent" in printed for printed in out), out


def test_content_is_read_from_the_commit_never_from_the_working_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A valid file committed, its working-tree copy then given a malformed line: exit 0. The
    reverse, a malformed third line committed and a valid working-tree copy: exit 1 on line 3."""
    base = _base(tmp_path)
    valid = _THREE + b"\n" + _FOUR + b"\n"
    malformed = valid + b'{"v": 1, "type": "session", \n'
    target = base.repo / _put(base.repo, _VALID, valid)
    _commit(base.repo, "a valid file", _CHANGED_AT)
    target.write_bytes(malformed)

    code, out = _check(capsys, base.repo)

    _verdict(code, out, _Expect(0, [], (1, 2, 0)))
    _commit(base.repo, "a malformed line", _CHANGED_AT + _MINUTE)
    target.write_bytes(valid)

    code, out = _check(capsys, base.repo)

    _verdict(code, out, _Expect(1, [(2, _VALID, 3, "JSON")], (1, 2, 1)))


# --- dates --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Dated:
    """One added file of a dates case: its time, its records, when its commit is dated, and the
    finding it gives (rule 3, its line, a word of what broke), or none."""

    at: datetime.datetime
    records: tuple[LedgerRecord, ...]
    committed: datetime.datetime
    line: int = 0
    word: str = ""


def _at_its_files_time() -> _Dated:
    return _Dated(_FILE_AT, (_session(3, _FILE_AT),), _CHANGED_AT)


def _one_second_after() -> _Dated:
    return _Dated(_FILE_AT, (_session(3, _FILE_AT + _SECOND),), _CHANGED_AT, 1, "'at'")


def _date_on_its_ats_day() -> _Dated:
    at = _FILE_AT - _MINUTE
    return _Dated(_FILE_AT, (_session(3, at, day=at.date().isoformat()),), _CHANGED_AT)


def _date_the_day_after() -> _Dated:
    at = _FILE_AT - _MINUTE
    after = (at + datetime.timedelta(days=1)).date().isoformat()
    return _Dated(_FILE_AT, (_session(3, at, day=after),), _CHANGED_AT, 1, "'date'")


def _a_lessons_entry_date_after_its_at() -> _Dated:
    at = _FILE_AT - _MINUTE
    after = (at + datetime.timedelta(days=1)).date().isoformat()
    lesson = _lesson(1, _stamp(at), ["LAK-S001"], entry_date=after)
    return _Dated(_FILE_AT, (lesson,), _CHANGED_AT)


def _an_hour_after_its_commit() -> _Dated:
    late = datetime.timedelta(seconds=_HOUR_SECONDS)
    return _Dated(_FILE_AT, (_session(3, _DAY),), _FILE_AT - late)


def _an_hour_and_a_second_after_its_commit() -> _Dated:
    late = datetime.timedelta(seconds=_HOUR_SECONDS + 1)
    return _Dated(_FILE_AT, (_session(3, _DAY),), _FILE_AT - late, 0, "committer")


def _a_commit_ahead_of_the_clock(seconds: int, word: str) -> Callable[[], _Dated]:
    def dated() -> _Dated:
        now = _utc_now()
        at = now - _MINUTE
        records = (_session(3, at - _MINUTE),)
        return _Dated(at, records, now + datetime.timedelta(seconds=seconds), 0, word)

    return dated


def _a_date_that_is_no_day() -> _Dated:
    at = datetime.datetime(2026, 3, 2, 10, 0, 0, tzinfo=datetime.UTC)
    record = _session(3, at, day="2026-02-30")
    return _Dated(at + _MINUTE, (record,), at + 2 * _MINUTE, 1, "calendar day")


def _an_at_that_is_no_time() -> _Dated:
    at = datetime.datetime(2026, 3, 2, 10, 0, 0, tzinfo=datetime.UTC)
    lesson = _lesson(1, "2026-02-30T10:00:00Z", ["LAK-S001"])
    return _Dated(at + _MINUTE, (lesson,), at + 2 * _MINUTE, 1, "real time")


_DATES = {
    "an-at-equal-to-its-files-time-passes": _at_its_files_time,
    "an-at-one-second-after-its-files-time": _one_second_after,
    "a-date-on-its-ats-day-passes": _date_on_its_ats_day,
    "a-date-the-day-after-its-at": _date_the_day_after,
    "a-lessons-entry-date-after-its-at-passes": _a_lessons_entry_date_after_its_at,
    "a-files-time-3600-s-after-its-commit-passes": _an_hour_after_its_commit,
    "a-files-time-3601-s-after-its-commit": _an_hour_and_a_second_after_its_commit,
    "a-commit-3540-s-ahead-of-the-clock-passes": _a_commit_ahead_of_the_clock(3540, ""),
    "a-commit-3660-s-ahead-of-the-clock": _a_commit_ahead_of_the_clock(3660, "clock"),
    "a-date-that-names-no-calendar-day": _a_date_that_is_no_day,
    "an-at-that-names-no-real-time": _an_at_that_is_no_time,
}


@pytest.mark.parametrize("dated", list(_DATES.values()), ids=list(_DATES))
def test_dates_are_judged_against_the_files_time_its_commit_and_the_clock(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    dated: Callable[[], _Dated],
) -> None:
    """Rule 3's four ordered comparisons at their boundaries: a record's `at` against its file's
    time and a session `date` against its `at`'s day, with no tolerance; a file's time against
    its commit's and a commit's against the check's clock, each with one hour's. A `date` and an
    `at` of the gate's shape that name no day or time are one finding of rule 3, never exit 2."""
    base = _base(tmp_path)
    case = dated()
    path = _plant(base.repo, case.at, "0000000c", _lines(*case.records))
    _commit(base.repo, "an added file", case.committed)
    findings = [(3, path, case.line, case.word)] if case.word else []
    expect = _Expect(1 if findings else 0, findings, (1, 1, len(findings)))

    code, out = _check(capsys, base.repo)

    _verdict(code, out, expect)


@dataclass(frozen=True)
class _Merged:
    """A member's branch that a pull request's test merge brings in: its file's time, when the
    member's commit is dated, and a word of the finding that commit's date gives, or none."""

    at: datetime.datetime
    committed: datetime.datetime
    word: str = ""


def _a_member_commit_on_time() -> _Merged:
    now = _utc_now()
    return _Merged(now - 2 * _MINUTE, now - _MINUTE)


def _a_member_commit_two_hours_before_its_file() -> _Merged:
    return _Merged(_FILE_AT, _FILE_AT - 2 * _HOUR, "committer")


def _a_member_commit_three_hours_ahead_of_the_clock() -> _Merged:
    now = _utc_now()
    return _Merged(now - _MINUTE, now + 3 * _HOUR, "clock")


_MERGED = {
    "a-member-commit-on-time-passes": _a_member_commit_on_time,
    "a-member-commit-two-hours-before-its-file": _a_member_commit_two_hours_before_its_file,
    "a-member-commit-three-hours-ahead": _a_member_commit_three_hours_ahead_of_the_clock,
}


@pytest.mark.parametrize("merged", list(_MERGED.values()), ids=list(_MERGED))
def test_an_added_file_is_dated_by_the_members_commit_not_the_test_merge(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    merged: Callable[[], _Merged],
) -> None:
    """HEAD is a pull request's test merge, as every pull-request run in CI checks out, dated by
    the check's own clock: the clock rules judge the member's own commit, the oldest in the range
    that adds the file, so its date's finding stands although the merge's date would pass."""
    base = _base(tmp_path)
    case = merged()
    path = _plant(
        base.repo, case.at, "0000000c", _lines(_session(3, case.at - _MINUTE))
    )
    _commit(base.repo, "the member's file", case.committed)
    _git(base.repo, "switch", "-q", "--detach", "main")
    _git(
        base.repo,
        "merge",
        "-q",
        "--no-ff",
        "-m",
        "a test merge",
        "change",
        when=_utc_now(),
    )
    findings = [(3, path, 0, case.word)] if case.word else []

    code, out = _check(capsys, base.repo)

    _verdict(code, out, _Expect(1 if findings else 0, findings, (1, 1, len(findings))))


def test_a_file_only_a_merge_adds_is_dated_by_the_merge_and_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A merge that brings in the member's file and adds one of its own, which neither parent
    holds: the merge, compared with each parent, is the commit that adds it, so both pass."""
    base = _base(tmp_path)
    _plant(base.repo, _FILE_AT, "0000000c", _lines(_session(3, _DAY)))
    _commit(base.repo, "the member's file", _CHANGED_AT)
    _git(base.repo, "switch", "-q", "--detach", "main")
    _git(base.repo, "merge", "-q", "--no-ff", "--no-commit", "change")
    own = _plant(base.repo, _FILE_AT + _MINUTE, "0000000d", _lines(_session(4, _DAY)))
    _git(base.repo, "add", "--", own)
    _git(
        base.repo,
        "commit",
        "-q",
        "-m",
        "a merge with a file",
        when=_CHANGED_AT + _MINUTE,
    )

    code, out = _check(capsys, base.repo)

    _verdict(code, out, _Expect(0, [], (2, 2, 0)))


# --- identity -----------------------------------------------------------------------------------

_LAST_MONTH_AT = datetime.datetime(2026, 10, 31, 23, 0, 0, tzinfo=datetime.UTC)
_THIS_MONTH_AT = datetime.datetime(2026, 11, 1, 0, 30, 0, tzinfo=datetime.UTC)


@dataclass(frozen=True)
class _Identity:
    """A case's team files: those the merge base holds and those the change adds, each as (its
    time, its suffix, its records)."""

    held: tuple[tuple[datetime.datetime, str, tuple[LedgerRecord, ...]], ...]
    added: tuple[tuple[datetime.datetime, str, tuple[LedgerRecord, ...]], ...]


def _identity_case(repo: Path, case: _Identity) -> tuple[list[str], list[str]]:
    """Commit the held files on `main` and the added ones on `change`; their paths, in order."""
    held = [
        _plant(repo, at, suffix, _lines(*records)) for at, suffix, records in case.held
    ]
    if held:
        _commit(repo, "the merge base's files", _DAY + 5 * _MINUTE)
    _git(repo, "switch", "-q", "-c", "change")
    added = [
        _plant(repo, at, suffix, _lines(*records)) for at, suffix, records in case.added
    ]
    _commit(repo, "the change's files", _CHANGED_AT)
    return held, added


_ONE = _session(1, _DAY - _MINUTE)
_ONE_RECOUNTED = _session(1, _DAY - _MINUTE, bash=2)
_LESSON = _lesson(1, _stamp(_DAY - _MINUTE), ["LAK-S001"])
_LESSON_RETOLD = _lesson(1, _stamp(_DAY), ["LAK-S002"])


def test_an_added_record_equal_to_a_held_one_is_a_racing_copy_and_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repository(tmp_path)
    _identity_case(
        repo,
        _Identity(((_DAY, "0000000a", (_ONE,)),), ((_FILE_AT, "0000000c", (_ONE,)),)),
    )

    code, out = _check(capsys, repo)

    seen = _verdict(code, out, _Expect(0, [], (1, 1, 0)))
    assert seen.notes == []


_LAST_MONTHS = _session(1, _LAST_MONTH_AT - _MINUTE)
_LAST_MONTHS_RECOUNTED = _session(1, _LAST_MONTH_AT - _MINUTE, bash=2)
_TWO_MONTHS_BEFORE = _session(
    8, datetime.datetime(2026, 9, 30, 12, 0, 0, tzinfo=datetime.UTC)
)
_THIS_MONTHS = _session(9, _THIS_MONTH_AT - _MINUTE)
# Each case: the files, and each finding as (the added file's index, the line).
_CONFLICTS = {
    "an-added-record-of-a-held-identity-with-another-count": (
        _Identity(
            ((_DAY, "0000000a", (_ONE,)),),
            ((_FILE_AT, "0000000c", (_ONE_RECOUNTED,)),),
        ),
        [(0, 1)],
    ),
    "two-added-files-holding-one-identity-with-two-counts": (
        _Identity(
            (),
            (
                (_FILE_AT, "0000000c", (_ONE,)),
                (_FILE_AT, "0000000d", (_ONE_RECOUNTED,)),
            ),
        ),
        [(0, 1), (1, 1)],
    ),
    "the-held-record-in-last-months-folder": (
        _Identity(
            ((_LAST_MONTH_AT, "0000000a", (_LAST_MONTHS,)),),
            ((_THIS_MONTH_AT, "0000000c", (_LAST_MONTHS_RECOUNTED,)),),
        ),
        [(0, 1)],
    ),
    "the-held-record-between-the-earliest-added-month-and-the-latest": (
        _Identity(
            ((_LAST_MONTH_AT, "0000000a", (_LAST_MONTHS,)),),
            (
                (
                    _THIS_MONTH_AT,
                    "0000000c",
                    (_TWO_MONTHS_BEFORE, _LAST_MONTHS_RECOUNTED, _THIS_MONTHS),
                ),
            ),
        ),
        [(0, 2)],
    ),
}


@pytest.mark.parametrize(
    ("case", "found"), list(_CONFLICTS.values()), ids=list(_CONFLICTS)
)
def test_an_added_session_record_sharing_its_identity_with_a_different_record_is_a_finding(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: _Identity,
    found: list[tuple[int, int]],
) -> None:
    """Rule 3's identity (session, slug, event, at): each added record that another record of the
    team folder at HEAD holds with other counts is a finding on its line. In the last two rows
    the held copy sits in last month's folder: the read starts at the month of the earliest
    added `at`, not at the added file's month; in the last, the added file also holds records of
    the month before last and of its own month, so the read starts at neither the latest added
    `at`'s month nor the file's."""
    repo = _repository(tmp_path)
    _, added = _identity_case(repo, case)
    findings = [(3, added[index], line, "identity") for index, line in found]
    records = sum(len(records) for _, _, records in case.added)

    code, out = _check(capsys, repo)

    _verdict(code, out, _Expect(1, findings, (len(added), records, len(findings))))


def test_a_conflict_the_merge_base_already_held_is_a_note_not_a_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two held files disagree on one identity; the change adds an unrelated session record of
    the same month: exit 0, one note naming both held lines."""
    repo = _repository(tmp_path)
    held, _ = _identity_case(
        repo,
        _Identity(
            (
                (_DAY, "0000000a", (_ONE,)),
                (_DAY + _MINUTE, "0000000b", (_ONE_RECOUNTED,)),
            ),
            ((_FILE_AT, "0000000c", (_session(6, _DAY),)),),
        ),
    )

    code, out = _check(capsys, repo)

    seen = _verdict(code, out, _Expect(0, [], (1, 1, 0)))
    assert len(seen.notes) == 1, out
    assert f"{held[0]}, line 1 and {held[1]}, line 1" in seen.notes[0], out


def test_an_added_copy_of_the_first_held_record_is_judged_against_a_later_unequal_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The merge base holds one identity three times, each in a file of its own: two equal copies,
    then one with another count. The change adds a third equal copy, equal to the first held
    record and not to the third: one finding on it citing the third, and the note for the
    conflict the merge base held, naming the first and the third. The record unequal to the
    first is the group's third, so a search for it that stops at the second finds none."""
    repo = _repository(tmp_path)
    held, added = _identity_case(
        repo,
        _Identity(
            (
                (_DAY, "0000000a", (_ONE,)),
                (_DAY + _SECOND, "0000000b", (_ONE,)),
                (_DAY + 2 * _SECOND, "0000000c", (_ONE_RECOUNTED,)),
            ),
            ((_FILE_AT, "0000000d", (_ONE,)),),
        ),
    )
    cited = f"is not equal to it: {held[2]}, line 1"

    code, out = _check(capsys, repo)

    seen = _verdict(code, out, _Expect(1, [(3, added[0], 1, cited)], (1, 1, 1)))
    assert len(seen.notes) == 1, out
    assert f"{held[0]}, line 1 and {held[2]}, line 1" in seen.notes[0], out


def test_two_equal_added_copies_are_each_judged_against_the_unequal_record_after_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One added file holds one identity three times: two equal copies, then one with another
    count. Each copy is a finding citing the third line, and the third a finding citing the
    first; the merge base held none of them, so there is no note."""
    repo = _repository(tmp_path)
    _, added = _identity_case(
        repo, _Identity((), ((_FILE_AT, "0000000c", (_ONE, _ONE, _ONE_RECOUNTED)),))
    )
    path = added[0]
    findings = [
        (3, path, 1, f"is not equal to it: {path}, line 3"),
        (3, path, 2, f"is not equal to it: {path}, line 3"),
        (3, path, 3, f"is not equal to it: {path}, line 1"),
    ]

    code, out = _check(capsys, repo)

    seen = _verdict(code, out, _Expect(1, findings, (1, 3, 3)))
    assert seen.notes == [], out


def test_an_added_lesson_of_a_held_lessons_key_is_no_identity_conflict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A held lesson and an added one of its key with other entities, beside an added session
    record so the team folder is read: exit 0, no note. Rule 3 judges session records."""
    repo = _repository(tmp_path)
    _identity_case(
        repo,
        _Identity(
            ((_DAY, "0000000a", (_LESSON,)),),
            ((_FILE_AT, "0000000c", (_session(7, _DAY), _LESSON_RETOLD)),),
        ),
    )

    code, out = _check(capsys, repo)

    seen = _verdict(code, out, _Expect(0, [], (1, 2, 0)))
    assert seen.notes == []


def test_a_folder_of_another_letter_case_at_the_base_is_never_read_as_the_team_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The base holds a file under `.ai/Team-Usage/`, as a merge over the check would leave it,
    with a record of the identity the change adds and another count: it is not read as a team
    file, so the added file passes with no note. A later commit that edits that file is one
    finding of rule 1. Both files are staged by their exact letters: on a file system that
    ignores case, `git add` would record the added file under the base's spelling."""
    repo = _repository(tmp_path)
    variant = f"{_OTHER_CASES[0]}/{team_file_name(_DAY, 'close', '0000000a')}"
    _index_put(repo, variant, _lines(_ONE_RECOUNTED))
    _commit(repo, "a file under another case", _DAY + 5 * _MINUTE, stage=False)
    _git(repo, "switch", "-q", "-c", "change")
    _index_put(repo, _named(_FILE_AT, "0000000c"), _lines(_ONE))
    _commit(repo, "a team file", _CHANGED_AT, stage=False)

    code, out = _check(capsys, repo)

    seen = _verdict(code, out, _Expect(0, [], (1, 1, 0)))
    assert seen.notes == []
    _index_put(repo, variant, _lines(_ONE))
    _commit(
        repo, "the file under another case edited", _CHANGED_AT + _MINUTE, stage=False
    )

    code, out = _check(capsys, repo)

    expect = _Expect(1, [(1, variant, 0, "modified under .ai/Team-Usage")], (1, 1, 1))
    _verdict(code, out, expect)


def test_findings_are_printed_by_path_and_line_whatever_rule_found_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The earlier added file holds an identity conflict, which the rules find last; the later
    one a malformed line, found before it. The lines come by path and line, the earlier file's
    first."""
    repo = _repository(tmp_path)
    _plant(repo, _DAY, "0000000a", _lines(_ONE))
    _commit(repo, "the merge base's file", _DAY + 5 * _MINUTE)
    _git(repo, "switch", "-q", "-c", "change")
    conflict = _plant(repo, _FILE_AT, "0000000c", _lines(_ONE_RECOUNTED))
    malformed = _plant(
        repo, _FILE_AT + _MINUTE, "0000000d", _THREE + b'\n{"v": 1, "type": \n'
    )
    _commit(repo, "two added files", _CHANGED_AT)

    code, out = _check(capsys, repo)

    expect = _Expect(
        1, [(3, conflict, 1, "identity"), (2, malformed, 2, "JSON")], (2, 2, 2)
    )
    _verdict(code, out, expect)


# --- could not measure --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Valid:
    """A team repository whose branch `change` adds one valid team file, the folder the case may
    use, and the folders a case made unsearchable, which the test makes searchable again."""

    repo: Path
    root: Path
    added: str
    locked: list[Path] = field(default_factory=list[Path])


def _valid(root: Path) -> _Valid:
    base = _base(root)
    added = _plant(base.repo, _FILE_AT, "0000000c", _lines(_session(3, _DAY)))
    _commit(base.repo, "an added file", _CHANGED_AT)
    return _Valid(base.repo, root, added)


_Broken = Callable[[_Valid, pytest.MonkeyPatch], list[str]]


def _argv(project: Path | str, base: str = "main") -> list[str]:
    return ["usage", "check", "--project", str(project), "--base", base]


def _a_relative_project(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    del monkeypatch
    return _argv(Path(valid.repo.name))


def _a_subfolder(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    del monkeypatch
    return _argv(valid.repo / ".ai")


def _below_a_folder_the_user_may_not_search(
    valid: _Valid, monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    """A `--project` whose parent folder has no permissions: even asking whether it is a folder
    fails, with an error that quotes the path."""
    del monkeypatch
    locked = valid.root / "locked"
    project = locked / "team"
    project.mkdir(parents=True)
    locked.chmod(0)
    valid.locked.append(locked)
    assert not os.access(locked, os.X_OK), "the folder's mode did not bite"
    return _argv(project)


def _no_repository(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    plain = valid.root / "plain"
    plain.mkdir()
    # Process state git reads: no repository is looked for above the case's own folder.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(valid.root))
    return _argv(plain)


def _an_unknown_base(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    del monkeypatch
    return _argv(valid.repo, "no-such-branch")


def _an_orphan_base(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A commit of the empty tree with no parent: it shares no history with HEAD."""
    del monkeypatch
    empty = valid.root / "empty"
    empty.write_bytes(b"")
    tree = _git(valid.repo, "hash-object", "-w", "-t", "tree", str(empty))
    orphan = _git(valid.repo, "commit-tree", tree, "-m", "an orphan", when=_DAY)
    return _argv(valid.repo, orphan)


def _a_shallow_clone(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    del monkeypatch
    first = _git(valid.repo, "rev-list", "--max-parents=0", "HEAD")
    clone = valid.root / "shallow"
    _git(valid.root, "clone", "-q", "--depth", "1", valid.repo.as_uri(), str(clone))
    return _argv(clone, first)


def _no_git_on_the_path(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    empty = valid.root / "no-git-here"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))  # process state: a PATH that holds no git
    return _argv(valid.repo)


def _another_owner(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    # Process state git reads: it takes the repository for one another user owns.
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    return _argv(valid.repo)


def _an_object_removed(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    del monkeypatch
    blob = _git(valid.repo, "rev-parse", f"HEAD:{valid.added}")
    loose = valid.repo / ".git" / "objects" / blob[:2] / blob[2:]
    assert loose.is_file()
    loose.chmod(0o644)  # git writes loose objects read-only
    loose.unlink()
    return _argv(valid.repo)


def _a_tree_of_the_merge_base_removed(
    valid: _Valid, monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    """The merge base's month folder tree, which only the list of changes reads: git fails
    there, after the commits resolved."""
    del monkeypatch
    tree = _git(valid.repo, "rev-parse", f"main:{_TEAM}/2026-11")
    assert tree != _git(valid.repo, "rev-parse", f"HEAD:{_TEAM}/2026-11")
    loose = valid.repo / ".git" / "objects" / tree[:2] / tree[2:]
    loose.chmod(0o644)  # git writes loose objects read-only
    loose.unlink()
    return _argv(valid.repo)


def _git_that_hangs(valid: _Valid, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    fifo = valid.root / "trace.fifo"
    os.mkfifo(fifo)
    # Process state git reads: its trace goes to a FIFO no one reads, so its open never returns.
    monkeypatch.setenv("GIT_TRACE", str(fifo))
    return _argv(valid.repo)


_UNKNOWN_BASE = "--base names no commit"
_UNMEASURABLE = [
    pytest.param(_a_relative_project, "absolute", id="a-relative-project"),
    pytest.param(_a_subfolder, "top folder", id="a-subfolder-of-the-repository"),
    pytest.param(
        _below_a_folder_the_user_may_not_search,
        "cannot be read",
        id="a-project-below-a-folder-the-user-may-not-search",
        marks=_NOT_ROOT,
    ),
    pytest.param(_no_repository, "top folder", id="a-folder-that-is-no-repository"),
    pytest.param(_an_unknown_base, _UNKNOWN_BASE, id="an-unknown-base"),
    pytest.param(_an_orphan_base, "no merge base", id="a-base-with-no-merge-base"),
    pytest.param(_a_shallow_clone, _UNKNOWN_BASE, id="a-shallow-clone-without-it"),
    pytest.param(_no_git_on_the_path, "git was not found", id="no-git-on-the-path"),
    pytest.param(_another_owner, "another user", id="a-repository-of-another-user"),
    pytest.param(_an_object_removed, "object", id="an-added-files-object-removed"),
    pytest.param(
        _a_tree_of_the_merge_base_removed, "failed", id="git-failing-on-the-change"
    ),
    pytest.param(
        _git_that_hangs, "no answer within", id="git-past-its-time-limit", marks=_POSIX
    ),
]


@pytest.mark.parametrize(("broken", "which"), _UNMEASURABLE)
def test_what_cannot_be_measured_exits_2_with_one_line_saying_which(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    broken: _Broken,
    which: str,
) -> None:
    """Each input the check cannot measure is exit 2 and one line that says which and holds no
    path. The guard: the same repository with valid inputs exits 0 first."""
    valid = _valid(tmp_path)
    assert _check(capsys, valid.repo)[0] == 0
    try:
        argv = broken(valid, monkeypatch)

        code, out = _run(capsys, argv)

    finally:
        for folder in valid.locked:
            folder.chmod(0o755)
    assert (code, len(out)) == (2, 1), out
    assert out[0].startswith(_NOT_MEASURED) and which in out[0], out
    assert leaks(out, folders=[tmp_path], texts=[_ZZSENT]) == [], out


def test_no_base_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    valid = _valid(tmp_path)

    with pytest.raises(SystemExit) as stopped:
        main(["usage", "check", "--project", str(valid.repo)])

    captured = capsys.readouterr()
    assert (stopped.value.code, captured.out) == (2, ""), captured
    assert "--base" in captured.err.splitlines()[-1], captured.err


@pytest.mark.parametrize("variable", ["GIT_DIR", "GIT_COMMON_DIR"])
def test_the_project_is_judged_whatever_repository_the_environment_names(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
) -> None:
    """`GIT_DIR`, or `GIT_COMMON_DIR` alone, naming another repository, as a git hook's
    environment can: the check still judges `--project`, whose branch deletes a held file (exit
    1), never the other repository, whose HEAD is its `main` and which would pass with no change,
    and which holds none of the project's branches."""
    base = _base(tmp_path / "project")
    expect = _deleted(base)
    other = _repository(tmp_path / "other")
    # Process state git reads: the repository, or the refs and objects, it would otherwise use.
    monkeypatch.setenv(variable, str(other / ".git"))

    code, out = _check(capsys, base.repo)

    _verdict(code, out, expect)


@_POSIX
def test_a_name_holding_a_newline_is_one_printed_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A stray file whose name holds a newline and a tab: its finding stays one line, those
    characters escaped, so each finding is one line."""
    base = _base(tmp_path)
    _put(base.repo, f"{_TEAM}/2026-11/two\nlines\tnamed.jsonl", _THREE + b"\n")
    _commit(base.repo, "a name holding a newline", _CHANGED_AT)
    shown = f"{_TEAM}/2026-11/two\\nlines\\tnamed.jsonl"

    code, out = _check(capsys, base.repo)

    _verdict(code, out, _Expect(1, [(2, shown, 0, "name")], (1, 0, 1)))


# --- the verdict and its output -----------------------------------------------------------------


def _snapshot(repo: Path) -> tuple[dict[str, bytes], str, str]:
    """Every file of `repo` outside `.git`, its `git status`, and its refs and HEAD."""
    files = {
        path.relative_to(repo).as_posix(): path.read_bytes()
        for path in sorted(repo.rglob("*"))
        if ".git" not in path.relative_to(repo).parts and path.is_file()
    }
    status = _git(
        repo, "status", "--porcelain=v1", "--untracked-files=all", "--ignored"
    )
    refs = "\n".join(
        (
            _git(repo, "for-each-ref"),
            _git(repo, "rev-parse", "HEAD"),
            _git(repo, "symbolic-ref", "-q", "HEAD"),
        )
    )
    return files, status, refs


def _team_repository(root: Path) -> Path:
    """A repository that ignores `.ai/usage/` and opts in, both committed on `main`."""
    repo = root / "team"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    _put(repo, ".gitignore", b"/.ai/usage/\n")
    _put(repo, ".ai/kit-usage.toml", b"share = true\n")
    _commit(repo, "the team repository", None)
    return repo


def test_the_check_writes_nothing_and_runs_every_rule_before_it_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A team repository with a committed learnings buffer and no ledger. A change outside the
    team folder: exit 0 and 0 files added. A change of a held team file with a README beside it:
    exit 1 with a finding of rule 1 and one of rule 2, so both rules ran. Files, status and refs
    are as they were after each run, and still no ledger: a run that fell through to `usage
    lessons` would write one, and share."""
    repo = _team_repository(tmp_path)
    _buffer_file(repo, _entry("[2026-11-05] zz one entry", _NO_ENTITY))
    held = _plant(repo, _DAY, "0000000a", _lines(_ONE))
    _commit(repo, "a learnings buffer and a team file", _DAY + 5 * _MINUTE)
    _git(repo, "switch", "-q", "-c", "outside")
    _put(repo, "README.md", b"changed outside the team folder\n")
    _commit(repo, "outside", _CHANGED_AT)
    before = _snapshot(repo)

    code, out = _check(capsys, repo)

    _verdict(code, out, _Expect(0, [], (0, 0, 0)))
    assert _snapshot(repo) == before
    _git(repo, "switch", "-q", "-c", "both-rules", "main")
    (repo / held).write_bytes(_lines(_ONE_RECOUNTED))
    readme = _put(repo, f"{_TEAM}/2026-11/README.md", b"a note\n")
    _commit(repo, "a held file changed and a readme", _CHANGED_AT)
    before = _snapshot(repo)

    code, out = _check(capsys, repo)

    _verdict(
        code,
        out,
        _Expect(1, [(1, held, 0, "modified"), (2, readme, 0, "name")], (1, 0, 2)),
    )
    assert _snapshot(repo) == before
    assert not ledger_path(repo).exists()


# --- legitimate additions pass ------------------------------------------------------------------


def _team_paths(repo: Path) -> set[str]:
    """Every file under the team folder, by its path from the repository's top."""
    return {
        path.relative_to(repo).as_posix()
        for path in (repo / ".ai" / "team-usage").rglob("*")
        if path.is_file()
    }


def _add_to_ledger(repo: Path, record: Mapping[str, object]) -> None:
    """Append one line to `repo`'s ledger: a record no team file holds yet."""
    path = ledger_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        handle.write(_line(record) + b"\n")


def _shared_file(
    capsys: pytest.CaptureFixture[str], repo: Path, argv: Sequence[str]
) -> str:
    """Run a writing command; the one team file its share wrote, which the case commits."""
    before = _team_paths(repo)
    code, out = _run(capsys, argv)
    added = sorted(_team_paths(repo) - before)
    assert code == 0 and len(added) == 1, (out, added)
    assert leaks(out, folders=[repo.parent], texts=[_ZZSENT]) == [], out
    _git(repo, "add", "--", added[0])
    _git(repo, "commit", "-q", "-m", "the shared file")
    return added[0]


def _own_counts(repo: Path, paths: Iterable[str]) -> tuple[int, int, int]:
    """The summary that files at `paths` give with no finding, counted from their own bytes."""
    paths = list(paths)
    lines = sum((repo / path).read_bytes().count(b"\n") for path in paths)
    return len(paths), lines, 0


def test_files_the_share_wrote_at_a_hand_off_a_close_a_lessons_run_and_a_sweep_pass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Each writing run, on a branch of its own from `main` with one record not yet shared,
    writes one team file, which is committed there: the check passes each, its summary counting
    the file's own lines."""
    repo = _team_repository(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    today = _utc_now().date().isoformat()
    _stored(_store(home, repo), _sid(90), today)
    aggregate = _one_session(tmp_path / "aggregate.json", _sid(91))
    _buffer_file(repo, _entry("[2026-11-05] zz one entry", _NO_ENTITY))
    window = ["--project", str(repo), "--since", today, "--until", today]
    runs = {
        "handoff": _append_argv(aggregate, repo, _ZZSENT, "handoff"),
        "close": _append_argv(aggregate, repo, _ZZSENT, "close"),
        "lessons": _lessons_argv(repo),
        "sweep": ["usage", "sweep", *window],
    }
    for number, (event, argv) in enumerate(runs.items()):
        _git(repo, "switch", "-q", "-c", f"shared-{event}", "main")
        _add_to_ledger(repo, _session(70 + number, _utc_now()))
        shared = _shared_file(capsys, repo, argv)
        assert f"-{event}-" in shared

        code, out = _check(capsys, repo)

        _verdict(code, out, _Expect(0, [], _own_counts(repo, [shared])))


def test_two_racing_shares_equal_copies_and_the_branch_that_merges_them_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two branches, each with the file one of two shares of the same two records wrote, then a
    branch merging both: each passes, the merge with both files and 4 records."""
    repo = _team_repository(tmp_path)
    now = _utc_now()
    _add_to_ledger(repo, _session(1, now - 2 * _SECOND))
    _add_to_ledger(repo, _session(2, now - _SECOND))
    files: list[str] = []
    for branch in ("one", "two"):
        _git(repo, "switch", "-q", "-c", branch, "main")
        files.append(_shared_file(capsys, repo, _lessons_argv(repo)))
    _git(repo, "switch", "-q", "-c", "both", "one")
    _git(repo, "merge", "-q", "--no-ff", "-m", "both copies", "two")
    assert (repo / files[0]).read_bytes() == (repo / files[1]).read_bytes()

    for branch, paths in (("one", files[:1]), ("two", files[1:]), ("both", files)):
        _git(repo, "switch", "-q", branch)

        code, out = _check(capsys, repo)

        _verdict(code, out, _Expect(0, [], _own_counts(repo, paths)))


def test_only_the_branchs_own_file_is_judged_after_main_moved_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A branch forked from main; main then given a team file; the branch then given its own:
    the change is measured from the merge base, so main's file is no deletion."""
    repo = _repository(tmp_path)
    _git(repo, "branch", "mine")
    _plant(repo, _DAY, "0000000a", _lines(_session(21, _DAY - _MINUTE)))
    _commit(repo, "main's own file", _DAY + _MINUTE)
    _git(repo, "switch", "-q", "mine")
    _plant(repo, _FILE_AT, "0000000c", _lines(_session(22, _DAY)))
    _commit(repo, "the branch's file", _CHANGED_AT)

    code, out = _check(capsys, repo)

    _verdict(code, out, _Expect(0, [], (1, 1, 0)))


# --- two members through one remote -------------------------------------------------------------


def _member(remote: Path, folder: Path, first: int) -> Path:
    """A member's clone of the team repository, with a ledger of two synthetic sessions."""
    _git(remote.parent, "clone", "-q", "--no-local", str(remote), str(folder))
    now = _utc_now()
    _add_to_ledger(folder, _session(first, now - 2 * _SECOND))
    _add_to_ledger(folder, _session(first + 1, now - _SECOND))
    return folder


_MEASURED = "- sessions measured: "


def test_two_members_through_one_remote_are_each_checked_and_counted_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A's close shares its 3 sessions and passes the check on A's branch, which merges and is
    pushed. B, forked before that, shares its 3 and passes against `origin/main` after a fetch,
    only its own file judged. A's close line is unchanged once its team file is committed, and
    after B's merge and A's pull the table counts the 6 sessions once each."""

    def case(root: Path) -> None:
        seed = root / "seed"
        seed.mkdir(parents=True)
        _git(seed, "init", "-q")
        _put(seed, ".gitignore", b"/*/\n!/.specs/\n!/.ai/\n/.ai/usage/\n")
        _put(seed, ".ai/kit-usage.toml", b"share = true\n")
        _commit(seed, "the team workspace", None)
        remote = root / "team.git"
        _git(root, "clone", "-q", "--bare", "--no-local", str(seed), str(remote))
        a = _member(remote, root / "a", 1)
        b = _member(remote, root / "b", 11)
        _git(b, "switch", "-q", "-c", "b-usage")

        _git(a, "switch", "-q", "-c", "a-usage")
        aggregate_a = _one_session(root / "aggregate-a.json", _sid(3))
        shared_a = _shared_file(
            capsys, a, _append_argv(aggregate_a, a, _ZZSENT, "close")
        )
        assert "-close-" in shared_a
        code, out = _check(capsys, a)
        _verdict(code, out, _Expect(0, [], (1, 3, 0)))
        _git(a, "switch", "-q", "main")
        _git(a, "merge", "-q", "--no-ff", "-m", "A's usage", "a-usage")
        _git(a, "push", "-q", "origin", "main")

        aggregate_b = _one_session(root / "aggregate-b.json", _sid(13))
        _shared_file(capsys, b, _append_argv(aggregate_b, b, _ZZSENT, "close"))
        _git(b, "fetch", "-q", "origin")
        code, out = _check(capsys, b, "origin/main")
        _verdict(code, out, _Expect(0, [], (1, 3, 0)))

        task = _task_repository(a)
        done = _close(task)
        assert (done.returncode, done.stdout, done.stderr) == (0, _UNCHANGED, "")

        _git(b, "switch", "-q", "main")
        _git(b, "pull", "-q", "--ff-only", "origin", "main")
        _git(b, "merge", "-q", "--no-ff", "-m", "B's usage", "b-usage")
        _git(b, "push", "-q", "origin", "main")
        _git(a, "pull", "-q", "--ff-only", "origin", "main")
        today = _utc_now().date().isoformat()
        window = ["--project", str(a), "--since", today, "--until", today]
        code, table = _run(capsys, ["usage", "table", *window])
        assert code == 0
        assert [line for line in table if line.startswith(_MEASURED)] == [
            f"{_MEASURED}6; not measured: 0"
        ], table

    _repeated_across(_day, case, tmp_path)
