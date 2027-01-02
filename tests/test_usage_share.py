"""The share (`lemmi_ai_kit.usage_share`): at the end of `usage append`, `usage lessons` and `usage
sweep`, the records a team repository lacks are copied from this machine's ledgers into one new
team file there.

WHAT KEEPS IT HONEST. Every case drives the real commands (`main([...])`) or the share's own
functions against real temporary folders and the real `git`, which reads a global config of the
ledger tests' own and no system config, so a developer's excludes, hooks or identity cannot decide
a case. Records are built by the ledger's own builders, so its gate judges each, or written as
bytes where a line must take another form. Each expected value is counted by hand from the case's
own records, lines and names, never from the share's files. The clock is the real UTC clock, read
before and after a run; a case whose records are dated from the month or the day of its run runs
once more when that changed while it ran. A failed share is compared with the same run with
sharing off, at one path made again from one copy, so the run's own lines can be compared whole.
Session ids are synthetic, and the slug `zzsent-sample-task` marks record text that no printed
line and no file name may hold: `leaks` is the scan every share case hands its lines to, fired
first at planted lines, and other test modules import it.
"""

from __future__ import annotations

import contextlib
import datetime
import getpass
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_spec_check import (
    CHILDREN,
    _remove_tree,  # pyright: ignore[reportPrivateUsage]
    copy_three_service,
    git_init,
    parent_layout,
)
from test_usage_ledger import (  # the usage cases' shared fixture and builders
    _NOT_ROOT,  # pyright: ignore[reportPrivateUsage]
    _POSIX_ONLY,  # pyright: ignore[reportPrivateUsage]
    _append_argv,  # pyright: ignore[reportPrivateUsage]
    _buffer_file,  # pyright: ignore[reportPrivateUsage]
    _entry,  # pyright: ignore[reportPrivateUsage]
    _git_home,  # noqa: F401  # pyright: ignore[reportPrivateUsage, reportUnusedImport]
    _lessons_argv,  # pyright: ignore[reportPrivateUsage]
    _one_session,  # pyright: ignore[reportPrivateUsage]
    _run,  # pyright: ignore[reportPrivateUsage]
    _store,  # pyright: ignore[reportPrivateUsage]
    _stored,  # pyright: ignore[reportPrivateUsage]
    _write,  # pyright: ignore[reportPrivateUsage]
)
from test_usage_team import (  # the skip marks of FIFOs and links, and the guard against a wait
    _FIFOS,  # pyright: ignore[reportPrivateUsage]
    _LINKS,  # pyright: ignore[reportPrivateUsage]
    _within,  # pyright: ignore[reportPrivateUsage]
)

from lemmi_ai_kit.usage_commands import APPEND_EVENTS
from lemmi_ai_kit.usage_ledger import (
    LedgerRecord,
    entry_key,
    ledger_path,
    parse_ledger_lines,
    record_problem,
    session_record,
)
from lemmi_ai_kit.usage_share import (
    LESSONS_EVENT,
    SWEEP_EVENT,
    WriteOutcome,
    select_lines,
    share,
    write_team_file,
)
from lemmi_ai_kit.usage_team import (
    NOT_A_BOOLEAN,
    TEAM_EVENTS,
    kit_usage_path,
    parse_team_file_name,
    read_team_file,
    team_file_name,
    team_folder,
    temporary_name,
)

_BOM = b"\xef\xbb\xbf"
_OPTS_IN = "share = true\n"
_IGNORES_USAGE = b"/.ai/usage/\n"
_ZZSENT = "zzsent-sample-task"
_SHARE = "usage share: "
# The home folder of the person who runs this, which tests/conftest.py keeps: the run has one of its own.
_HOME = Path(os.environ.get("PERSONS_HOME") or Path.home())
_WROTE = re.compile(
    r"usage share: (?P<label>\S+): wrote (?P<count>[0-9]+) record\(s\) to "
    r"\.ai/team-usage/(?P<relative>[^,\s]+), to be committed there(?P<extras>.*)"
)
_FIGURE = re.compile(r"; ([^;:]+): ([0-9]+)")
_AT_FIELD = re.compile(rb'"(at|generatedAt)": ?"[^"]*"')
_NO_ENTITY = {"Context": "zz-note", "Entity": "none"}


# --- the scan of printed lines ------------------------------------------------------------------


def _user() -> str:
    """The OS user's name, or "" when the system cannot say."""
    try:
        return getpass.getuser()
    except (OSError, KeyError):
        return ""


def leaks(
    lines: Iterable[str], *, folders: Iterable[Path] = (), texts: Iterable[str] = ()
) -> list[str]:
    """What printed lines, or file names, hold that none may, one finding per line and kind: the
    absolute path of a folder of `folders` (as given or resolved), a home folder (the one a case
    planted or the run's, and the person's), the user's name as a word of three letters or more, or a
    record's text: each of `texts` and every `zzsent` sentinel. Empty when every line is clean."""
    paths: set[str] = set()
    for folder in (*folders, Path.home(), _HOME):
        for form in (folder, folder.resolve()):
            if len(form.parts) > 1:  # the root alone is in every path
                paths.update((str(form), form.as_posix()))
    words = [text for text in (*texts, "zzsent") if text]
    user = _user()
    name = (
        re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(user)}(?![A-Za-z0-9_-])")
        if len(user) >= 3
        else None
    )
    found: list[str] = []
    for number, line in enumerate(lines, start=1):
        if any(path in line for path in paths):
            found.append(f"line {number}: an absolute path")
        if any(word in line for word in words):
            found.append(f"line {number}: a record's text")
        if name is not None and name.search(line):
            found.append(f"line {number}: the user's name")
    return found


def test_the_scan_of_printed_lines_reports_a_planted_path_and_a_planted_record_text(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "team"
    planted = {
        "an absolute path": f"{_SHARE}.: not shared: {folder} could not be read",
        "a record's text": f"{_SHARE}.: wrote 1 record(s) of {_ZZSENT}",
    }
    if len(_HOME.parts) > 1:
        planted["an absolute path, the home folder"] = f"{_SHARE}{_HOME / 'x'}"
    user = _user()
    if len(user) >= 3:
        planted["the user's name"] = f"{_SHARE}.: wrote 1 record(s) for {user}"

    found = {kind: leaks([line], folders=[tmp_path]) for kind, line in planted.items()}

    # Each plant is reported as its kind; a home folder that holds the user's name is both.
    assert {
        kind: f"line 1: {kind.split(',')[0]}" in findings
        for kind, findings in found.items()
    } == dict.fromkeys(planted, True), found
    clean = f"{_SHARE}.: wrote 5 record(s) to .ai/team-usage/2026-12/x.jsonl"
    assert leaks([clean], folders=[tmp_path], texts=[_ZZSENT]) == []


# --- builders -----------------------------------------------------------------------------------


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC).replace(microsecond=0)


def _stamp(moment: datetime.datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _day(moment: datetime.datetime) -> str:
    return moment.strftime("%Y-%m-%d")


def _month(moment: datetime.datetime) -> str:
    return moment.strftime("%Y-%m")


def _month_start(moment: datetime.datetime, back: int = 0) -> datetime.datetime:
    """The first second of the UTC month `back` months before `moment`'s (after it when
    negative)."""
    months = moment.year * 12 + moment.month - 1 - back
    return datetime.datetime(months // 12, months % 12 + 1, 1, tzinfo=datetime.UTC)


_SECOND = datetime.timedelta(seconds=1)


def _repeated_across(
    unit: Callable[[datetime.datetime], str], case: Callable[[Path], None], root: Path
) -> None:
    """Run `case` in a new folder under `root`, and once more in another when the UTC clock's
    `unit` (its month or its day) changed while it ran: the case dates its records from it."""
    before = unit(_utc_now())
    try:
        case(root / "first")
    except AssertionError:
        if unit(_utc_now()) == before:
            raise
    else:
        if unit(_utc_now()) == before:
            return
    case(root / "again")


def _sid(number: int) -> str:
    """A synthetic session id."""
    return f"00000000-0000-0000-0000-{number:012d}"


def _session(
    number: int,
    at: datetime.datetime | str,
    *,
    day: str = "",
    bash: int = 1,
    measured: bool = True,
) -> LedgerRecord:
    """A session record of the ledger's own builder, under the slug that marks record text."""
    stamp = at if isinstance(at, str) else _stamp(at)
    return session_record(
        session=_sid(number),
        slug=_ZZSENT,
        event="close",
        date=day or stamp[:10],
        at=stamp,
        measured=measured,
        kit="0.0.0-test",
        cc=["9.9.9"],
        counts={"tools": {"main": {"Bash": bash}, "agent": {}, "workflow": {}}},
        not_counted={},
    )


def _lesson(number: int, at: str, entities: Sequence[str]) -> LedgerRecord:
    """A lesson record whose key is that of the synthetic entry `number`."""
    heading = f"[2026-11-02] zz lesson {number}"
    record: LedgerRecord = {
        "v": 1,
        "type": "lesson",
        "key": entry_key("2026-11-02", heading),
        "slug": _ZZSENT,
        "entryDate": "2026-11-02",
        "entities": list(entities),
        "derived": False,
        "at": at,
    }
    assert record_problem(record) is None
    return record


def _line(record: Mapping[str, object]) -> bytes:
    """A record as the ledger's own writer writes it, without its LF."""
    text = json.dumps(
        record, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    return text.encode("utf-8")


def _joined(lines: Iterable[bytes]) -> bytes:
    return b"".join(line + b"\n" for line in lines)


def _write_bytes(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _ledger(folder: Path, *lines: bytes, bom: bool = False) -> bytes:
    """Write `folder`'s ledger: `lines`, each with its LF, after a BOM when `bom`."""
    data = (_BOM if bom else b"") + _joined(lines)
    _write_bytes(ledger_path(folder), data)
    return data


def _add_to_ledger(folder: Path, line: bytes) -> bytes:
    """Append one line to `folder`'s ledger: a record no team file holds yet."""
    path = ledger_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        handle.write(line + b"\n")
    return line


def _record_lines(folder: Path) -> list[bytes]:
    """The bytes of each record line of `folder`'s ledger, by the ledger's own reader."""
    return [
        line.data for line in parse_ledger_lines(ledger_path(folder).read_bytes()).lines
    ]


def _ignore_usage(folder: Path) -> None:
    """Add `/.ai/usage/` to `<folder>/.gitignore`, so the ledger may be written there."""
    path = folder / ".gitignore"
    path.write_bytes((path.read_bytes() if path.exists() else b"") + _IGNORES_USAGE)


def _opt_in(folder: Path, text: str = _OPTS_IN) -> None:
    _write(kit_usage_path(folder), text)


def _team_repository(folder: Path) -> Path:
    """A git repository at `folder` that ignores `.ai/usage/` and opts in."""
    folder.mkdir(parents=True)
    git_init(folder)
    _ignore_usage(folder)
    _opt_in(folder)
    return folder


def _workspace(root: Path) -> Path:
    """The three-service fixture under `root` in the parent layout, opting in; the workspace and
    each service ignore `.ai/usage/`. Returns the workspace folder."""
    ws = parent_layout(copy_three_service(root))
    for folder in (ws, *(ws / name for name in CHILDREN)):
        _ignore_usage(folder)
    _opt_in(ws)
    return ws


def _team_paths(repository: Path) -> list[str]:
    """Every entry of `repository`'s team folder that is no folder, by its path under it."""
    root = team_folder(repository)
    if not root.is_dir():
        return []
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if not path.is_dir()
    )


def _team_entries(place: Path) -> set[str]:
    """Every entry that is no folder under any team folder below `place`, relative to it."""
    return {
        path.relative_to(place).as_posix()
        for path in place.rglob("*")
        if "team-usage" in path.parts and not path.is_dir()
    }


def _shared(out: Sequence[str]) -> list[str]:
    return [line for line in out if line.startswith(_SHARE)]


def _wrote(line: str) -> re.Match[str]:
    match = _WROTE.fullmatch(line)
    assert match is not None, line
    return match


def _figures(extras: str) -> dict[str, int]:
    """The figures a share line adds, by their words."""
    return {words: int(number) for words, number in _FIGURE.findall(extras)}


def _clean(lines: Iterable[str], root: Path, *more: str) -> None:
    """The scan finds nothing in the share's lines."""
    assert leaks(lines, folders=[root], texts=[_ZZSENT, *more]) == []


# --- what a run shares, byte for byte -----------------------------------------------------------


def _mixed_ledger(folder: Path, now: datetime.datetime) -> list[bytes]:
    """`folder`'s ledger: a BOM; s1; s1 again, superseding it; s2 not measured; lesson k1; s3 with
    its keys in another order and a space after each separator; then a malformed line, a line of
    version 2 and a version-1 line of unknown shape. Returns the 5 record lines as written."""
    s1 = _session(1, now - 5 * _SECOND, bash=5)
    s1_again = _session(1, now - 4 * _SECOND, bash=6)
    s2 = _session(2, now - 3 * _SECOND, measured=False)
    k1 = _lesson(1, _stamp(now - 2 * _SECOND), ["LAK-S001"])
    s3 = _session(3, now - _SECOND)
    s3_line = json.dumps(
        dict(reversed(list(s3.items()))), ensure_ascii=False, separators=(", ", ": ")
    ).encode("utf-8")
    records = [_line(s1), _line(s1_again), _line(s2), _line(k1), s3_line]
    junk = [
        b'{"v": 1, "type": "session", ',
        b'{"v": 2, "type": "session"}',
        b'{"v": 1, "type": "session", "zz": true}',
    ]
    _ledger(folder, *records, *junk, bom=True)
    return records


def test_a_run_shares_the_records_of_its_ledger_byte_for_byte_as_one_new_team_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """5 record lines of 8 (one superseded, one not measured, one lesson, one written another
    way), the BOM and the 3 lines that are no record left behind; the ledger unchanged."""
    ws = _workspace(tmp_path)
    before = _utc_now()
    records = _mixed_ledger(ws, before)
    ledger = ledger_path(ws).read_bytes()

    code, out = _run(capsys, _lessons_argv(ws))
    after = _utc_now()

    assert code == 0
    assert out[0] == "usage lessons: no learnings buffer or store"
    assert len(out) == 2, out
    match = _wrote(out[1])
    assert (match["label"], match["count"], match["extras"]) == (".", "5", "")
    relative = match["relative"]
    assert _team_paths(ws) == [relative]
    data = (team_folder(ws) / relative).read_bytes()
    assert data == _joined(records)
    assert len(data) == sum(len(line) + 1 for line in records)
    assert re.fullmatch(
        r"[0-9]{4}-[0-9]{2}/[0-9]{8}T[0-9]{6}Z-lessons-[0-9a-f]{8}\.jsonl", relative
    )
    name = parse_team_file_name(relative)
    assert name is not None
    assert (name.month, name.event) == (_month(name.at), "lessons")
    assert before <= name.at <= after
    assert ledger_path(ws).read_bytes() == ledger
    _clean(out[1:], tmp_path, _sid(1), _sid(2), _sid(3))
    _clean([relative], tmp_path, _sid(1), _sid(2), _sid(3))


# --- what is held -------------------------------------------------------------------------------


def test_a_record_is_held_by_an_equal_value_and_a_lesson_by_its_key_never_by_identity_alone() -> (
    None
):
    """Local s1 (Bash 5), s2 (Bash 7), lesson k1 (entities [A]) and lesson k2; the team holds s1
    written another way, s2's identity with Bash 70, and k1 with entities [B] at another time.
    Held: s1 and k1. Kept: s2 and k2, in ledger order."""
    now = _utc_now()
    s1 = _session(1, now - 4 * _SECOND, bash=5)
    s2 = _session(2, now - 3 * _SECOND, bash=7)
    k1 = _lesson(1, _stamp(now - 2 * _SECOND), ["LAK-S001"])
    k2 = _lesson(2, _stamp(now - _SECOND), ["LAK-S002"])
    local = parse_ledger_lines(_joined([_line(s1), _line(s2), _line(k1), _line(k2)]))
    s1_written_another_way = json.dumps(
        dict(reversed(list(s1.items()))), separators=(", ", ": ")
    ).encode("utf-8")
    s2_changed = {
        **s2,
        "counts": {"tools": {"main": {"Bash": 70}, "agent": {}, "workflow": {}}},
    }
    k1_elsewhere = {**k1, "entities": ["LAK-S002"], "at": _stamp(now - 9 * _SECOND)}
    team = read_team_file(
        _joined([s1_written_another_way, _line(s2_changed), _line(k1_elsewhere)])
    )
    assert len(team.lines) == 3

    chosen = select_lines(local.lines, [line.record for line in team.lines], now)

    assert [line.record for line in chosen.kept] == [s2, k2]
    assert chosen.left_out == 0


# --- a taken name -------------------------------------------------------------------------------

_DRAWS = ("0000000a", "0000000b", "0000000c", "0000000d", "0000000e")
# The names the writer may try, counted from the rule (the first draw, then at most 3 more), not
# read from the module, so a looser bound there fails here.
_NAMES_TRIED = 4


@pytest.mark.parametrize(
    "taken", [0, 3, 4], ids=["none-taken", "three-taken", "four-taken"]
)
def test_a_taken_name_draws_again_at_most_three_times_and_never_replaces_a_file(
    tmp_path: Path, taken: int
) -> None:
    """Five fixed draws; the folder holds the file each of the first `taken` draws names. 0: the
    first draw's name; 3: the fourth draw's; 4: no file, no temporary file, and the reason."""
    repo = _team_repository(tmp_path / "team")
    now = _utc_now()
    names = [team_file_name(now, "lessons", draw) for draw in _DRAWS]
    there = {
        name: _write_bytes(
            team_folder(repo).joinpath(*name.split("/")),
            _joined([_line(_session(90 + number, now))]),
        ).read_bytes()
        for number, name in enumerate(names[:taken])
    }
    lines = [_line(_session(1, now - _SECOND)), _line(_session(2, now))]
    _ledger(repo, *lines)

    outcome = write_team_file(repo, now, "lessons", lines, _DRAWS)

    files = {
        path: (team_folder(repo) / path).read_bytes() for path in _team_paths(repo)
    }
    assert {name: files.get(name) for name in there} == there
    if taken < _NAMES_TRIED:
        assert outcome == WriteOutcome(relative=names[taken])
        assert set(files) == {*there, names[taken]}
        assert files[names[taken]] == _joined(lines)
    else:
        assert outcome.relative == ""
        assert "taken" in outcome.reason
        assert set(files) == set(there)
        # The same draws through the share: its line gives the reason and the records waiting.
        said = share(repo, [repo], "lessons", now, _DRAWS)
        assert len(said) == 1 and said[0].startswith(f"{_SHARE}.: not shared: "), said
        assert outcome.reason in said[0] and "2 record(s) wait" in said[0], said
        assert set(_team_paths(repo)) == set(there)
        _clean(said, tmp_path, _sid(1), _sid(2))


# --- nothing remembered between runs ------------------------------------------------------------


@dataclass(frozen=True)
class _Ran:
    """One run: its exit code, its lines, its ledger's bytes and the team entries it added."""

    code: int
    out: list[str]
    ledger: bytes
    added: set[str]


def _restore(pristine: Path, place: Path) -> Path:
    """`place` made again from `pristine`: every run of a comparison has one path."""
    if place.exists():
        _remove_tree(place)
    shutil.copytree(pristine, place, symlinks=True)
    return place


def _sharing_off(place: Path) -> None:
    """Take every opt-in file out of `place` and the folders below it."""
    for path in place.rglob("kit-usage.toml"):
        path.unlink()


def _run_at(
    capsys: pytest.CaptureFixture[str],
    place: Path,
    argv: Sequence[str],
    ledger_folder: Path,
    cause: Callable[[], contextlib.AbstractContextManager[None]],
) -> _Ran:
    with cause():
        before = _team_entries(place)
        code, out = _run(capsys, argv)
        added = _team_entries(place) - before
    ledger = ledger_path(ledger_folder)
    # A cause that put something else in the ledger's place has taken it away again.
    return _Ran(code, out, ledger.read_bytes() if ledger.exists() else b"", added)


def _contained(
    capsys: pytest.CaptureFixture[str],
    pristine: Path,
    place: Path,
    argv: Sequence[str],
    ledger_folder: Path,
    cause: Callable[[], contextlib.AbstractContextManager[None]],
) -> _Ran:
    """The run `argv` at `place`, made from `pristine` each time, under `cause`: first with
    sharing off, then with it on. The run's own lines (those before any share line), its exit
    code 0 and its ledger's bytes, each `at` aside, are the same; the run with sharing off says
    nothing of a share. Returns the run with sharing on."""
    _sharing_off(_restore(pristine, place))
    off = _run_at(capsys, place, argv, ledger_folder, cause)
    _restore(pristine, place)
    on = _run_at(capsys, place, argv, ledger_folder, cause)
    own = [line for line in on.out if not line.startswith(_SHARE)]
    assert (on.code, off.code) == (0, 0)
    assert _shared(off.out) == []
    assert on.out[: len(own)] == own, on.out  # the share's lines come last
    assert own == off.out
    assert _AT_FIELD.sub(b"<clock>", on.ledger) == _AT_FIELD.sub(b"<clock>", off.ledger)
    return on


@contextlib.contextmanager
def _nothing() -> Generator[None]:
    yield


@_NOT_ROOT
def test_a_share_writes_again_what_no_readable_team_file_holds_and_nothing_when_all_is_held(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """After the byte-for-byte share: (1) nothing new; (2) its file deleted, the 5 lines again;
    (3) that file unreadable, the 5 lines again and 1 team file that could not be read."""
    place = tmp_path / "run"
    ws = _workspace(tmp_path / "build")
    records = _mixed_ledger(ws, _utc_now())
    shutil.copytree(ws, place, symlinks=True)
    first = _wrote(_run(capsys, _lessons_argv(place))[1][-1])["relative"]

    code, again = _run(capsys, _lessons_argv(place))
    unchanged = _team_paths(place)
    (team_folder(place) / first).unlink()
    _, rewritten = _run(capsys, _lessons_argv(place))

    assert code == 0
    assert _shared(again) == [f"{_SHARE}.: nothing new"]
    assert unchanged == [first]
    second = _wrote(rewritten[-1])
    assert second["count"] == "5"
    assert _team_paths(place) == [second["relative"]]
    assert (team_folder(place) / second["relative"]).read_bytes() == _joined(records)
    # (3) The newest team file unreadable: its records are written again, and counted.
    unreadable = team_folder(place) / second["relative"]
    pristine = tmp_path / "pristine"
    shutil.copytree(place, pristine, symlinks=True)

    @contextlib.contextmanager
    def locked() -> Generator[None]:
        unreadable.chmod(0)
        try:
            yield
        finally:
            unreadable.chmod(0o644)

    on = _contained(capsys, pristine, place, _lessons_argv(place), place, locked)

    third = _wrote(on.out[-1])
    assert (third["count"], _figures(third["extras"])) == (
        "5",
        {"team files that could not be read": 1},
    )
    assert on.added == {f".ai/team-usage/{third['relative']}"}
    assert (team_folder(place) / third["relative"]).read_bytes() == _joined(records)
    _clean([*again, *rewritten, *on.out], tmp_path, _sid(1), _sid(2), _sid(3))


# --- the horizon and the check's rules ----------------------------------------------------------


def test_the_share_reads_its_horizon_and_leaves_out_and_counts_what_the_check_would_refuse(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """sa (the first second of last month) and sc (now) written; sb (the last second of the month
    before) neither written nor counted; sd (after the run), se (a date after its day), sf (no
    calendar day) and sg (no real time, in this month by its first seven characters) left out
    and counted: 4."""

    def case(root: Path) -> None:
        repo = _team_repository(root / "team")
        now = _utc_now()
        last_month = _month_start(now, 1)
        day = _day(now)
        sd_at = _stamp(_month_start(now, -1) - _SECOND).replace("Z", ".999999999Z")
        records = {
            "sa": _session(1, last_month),
            "sb": _session(2, last_month - _SECOND),
            "sc": _session(3, now),
            "sd": _session(4, sd_at, day=day),
            "se": _session(5, now, day=_day(now + datetime.timedelta(days=1))),
            "sf": _session(6, now, day="2026-02-30"),
            "sg": _session(7, f"{_month(now)}-32T00:00:00Z", day=day),
        }
        lines = {name: _line(record) for name, record in records.items()}
        _ledger(repo, *lines.values())

        code, out = _run(capsys, _lessons_argv(repo))

        assert code == 0
        match = _wrote(out[-1])
        assert match["count"] == "2"
        assert _figures(match["extras"]) == {
            "records left out that the team's check would refuse": 4
        }
        written = (team_folder(repo) / match["relative"]).read_bytes()
        assert written == _joined([lines["sa"], lines["sc"]])
        _clean(out, root, *(_sid(number) for number in range(1, 8)))

    _repeated_across(_month, case, tmp_path)


@_NOT_ROOT
def test_an_unreadable_team_file_outside_the_horizon_is_neither_read_nor_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """r1 (last month) held only by a team file of last month, r0 (three months back) only by one
    of three months back, both unreadable: r1 written again, 1 team file counted, not 2."""

    def case(root: Path) -> None:
        repo = _team_repository(root / "team")
        now = _utc_now()
        middle = datetime.timedelta(days=14, hours=12)
        r1_at, r0_at = _month_start(now, 1) + middle, _month_start(now, 3) + middle
        r1, r0 = _line(_session(1, r1_at)), _line(_session(0, r0_at))
        _ledger(repo, r1, r0)
        held = [
            _write_bytes(
                team_folder(repo).joinpath(
                    *team_file_name(at, "close", suffix).split("/")
                ),
                line + b"\n",
            )
            for at, suffix, line in ((r1_at, "0000000a", r1), (r0_at, "0000000b", r0))
        ]
        for path in held:
            path.chmod(0)
        try:
            code, out = _run(capsys, _lessons_argv(repo))
        finally:
            for path in held:
                path.chmod(0o644)

        assert code == 0
        match = _wrote(out[-1])
        assert match["count"] == "1"
        assert _figures(match["extras"]) == {"team files that could not be read": 1}
        assert (team_folder(repo) / match["relative"]).read_bytes() == r1 + b"\n"
        _clean(_shared(out), root, _sid(0), _sid(1))

    _repeated_across(_month, case, tmp_path)


# --- which runs share ---------------------------------------------------------------------------


def test_each_writing_run_shares_into_a_file_named_for_its_kind(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """One record not yet shared before each run: a hand-off, a close, a lessons run and a sweep
    each write one file, named `handoff`, `close`, `lessons` and `sweep` in turn."""
    repo = _team_repository(tmp_path / "team")
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    today = _day(_utc_now())
    _stored(_store(home, repo), _sid(90), today)
    aggregate = _one_session(tmp_path / "aggregate.json", _sid(91))
    _buffer_file(repo, _entry("[2026-11-05] zz one entry", _NO_ENTITY))
    runs = [
        _append_argv(aggregate, repo, _ZZSENT, "handoff"),
        _append_argv(aggregate, repo, _ZZSENT, "close"),
        _lessons_argv(repo),
        ["usage", "sweep", "--project", str(repo), "--since", today, "--until", today],
    ]
    events: list[str] = []
    for number, argv in enumerate(runs):
        _add_to_ledger(repo, _line(_session(70 + number, _utc_now())))
        before = set(_team_paths(repo))

        code, out = _run(capsys, argv)

        added = sorted(set(_team_paths(repo)) - before)
        assert code == 0
        assert len(added) == 1, (argv, added)
        name = parse_team_file_name(added[0])
        assert name is not None
        events.append(name.event)
        (line,) = _shared(out)
        assert _wrote(line)["relative"] == added[0]
        _clean(_shared(out), tmp_path, _sid(90), _sid(91))

    assert events == ["handoff", "close", "lessons", "sweep"]


def test_a_run_shares_whatever_its_own_outcome_but_never_from_a_relative_project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An aggregate that cannot be read and a slug the rule refuses: the refusal, then the share
    writes the one record waiting. A relative `--project`, run inside the repository: the
    refusal only, and no file."""
    repo = _team_repository(tmp_path / "team")
    aggregate = _one_session(tmp_path / "aggregate.json", _sid(81))
    refused = [
        _append_argv(tmp_path / "no-such-aggregate.json", repo, _ZZSENT),
        _append_argv(aggregate, repo, "Not_A_Slug"),
    ]
    for number, argv in enumerate(refused):
        waiting = _add_to_ledger(repo, _line(_session(80 + number, _utc_now())))
        before = set(_team_paths(repo))

        code, out = _run(capsys, argv)

        added = sorted(set(_team_paths(repo)) - before)
        assert code == 0
        assert len(out) == 2 and out[0].startswith("usage not recorded: "), out
        match = _wrote(out[1])
        assert (match["count"], [match["relative"]]) == ("1", added)
        assert (team_folder(repo) / added[0]).read_bytes() == waiting + b"\n"
        _clean(_shared(out), tmp_path, _sid(80), _sid(81))
    _add_to_ledger(repo, _line(_session(89, _utc_now())))
    before = set(_team_paths(repo))
    # Process state: the run's working folder, so `.` would name the repository.
    monkeypatch.chdir(repo)
    runs = [
        _run(capsys, argv)
        for argv in (
            _append_argv(aggregate, Path("."), _ZZSENT),
            _lessons_argv(Path(".")),
        )
    ]

    assert runs == [(0, ["usage not recorded: --project must be an absolute path"])] * 2
    assert set(_team_paths(repo)) == before


def test_a_lessons_run_that_cannot_read_the_buffer_still_shares(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder in the learnings buffer's place, so reading the buffer raises an OS error: the
    run counts it as a source it could not read (the learnings store's readers skip and count
    such a part, never naming it) and records nothing, then the share writes the 2 records
    waiting."""
    repo = _team_repository(tmp_path / "team")
    now = _utc_now()
    lines = [_line(_session(1, now - _SECOND)), _line(_session(2, now))]
    _ledger(repo, *lines)
    (repo / ".ai" / "learnings.md").mkdir()

    code, out = _run(capsys, _lessons_argv(repo))

    assert code == 0
    assert out[:2] == [
        "usage lessons: recorded 0, already recorded 0",
        "usage lessons: skipped 1 unreadable source(s)",
    ], out
    assert len(out) == 3, out
    match = _wrote(out[2])
    assert match["count"] == "2"
    assert _team_paths(repo) == [match["relative"]]
    assert (team_folder(repo) / match["relative"]).read_bytes() == _joined(lines)
    _clean(_shared(out), tmp_path, _sid(1), _sid(2))


# --- a sweep over several folders ---------------------------------------------------------------


@dataclass(frozen=True)
class _Swept:
    """A sweep's workspace: its folder, the planted record line of each folder by name, and the
    sweep's printed lines and the table's."""

    ws: Path
    planted: dict[str, bytes]
    sweep: list[str]
    table: list[str]


def _sweep_workspace(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    other_team: bool,
) -> _Swept:
    """W, in the parent layout, opts in; `orders` (listed, with today's session in its store),
    `billing` (listed, no store) and `scratch-notes` (not listed, no store), and with
    `other_team` a child `other-team` that opts in itself and is not listed. Each ledger, W's
    too, holds one record no team file holds. Runs `usage sweep`, then `usage table`, for today."""
    ws = _workspace(root)
    for name in ("shipping", "payments"):
        _remove_tree(ws / name)
    notes = ws / "scratch-notes"
    notes.mkdir()
    git_init(notes)
    _ignore_usage(notes)
    folders = {".": ws, "billing": ws / "billing", "orders": ws / "orders"}
    folders["scratch-notes"] = notes
    if other_team:
        folders["other-team"] = _team_repository(ws / "other-team")
    home = root / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    now = _utc_now()
    today = _day(now)
    _stored(_store(home, ws / "orders"), _sid(50), today)
    planted = {
        name: _add_to_ledger(folder, _line(_session(60 + number, now)))
        for number, (name, folder) in enumerate(folders.items())
    }
    window = ("--project", str(ws), "--since", today, "--until", today)
    code, sweep = _run(capsys, ["usage", "sweep", *window])
    assert code == 0
    code, table = _run(capsys, ["usage", "table", *window])
    assert code == 0
    return _Swept(ws, planted, sweep, table)


def _all_team_lines(ws: Path) -> list[bytes]:
    """Every line of every team file below `ws`."""
    return [
        line
        for entry in sorted(_team_entries(ws))
        for line in (ws / entry).read_bytes().splitlines()
    ]


_UNSHARED = "- this machine's records the table counts that no team folder holds: "


def test_the_sweep_shares_every_folder_it_reads_into_that_folders_team_repository(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """One new file, in W: W's, billing's (skipped, no store) and orders' records, orders' sweep
    record too: 4 lines. scratch-notes' record in no team file, and the table's 1 unshared
    record. No file in any child."""

    def case(root: Path) -> None:
        swept = _sweep_workspace(root, monkeypatch, capsys, other_team=False)
        ws = swept.ws

        (line,) = _shared(swept.sweep)
        match = _wrote(line)
        assert (match["label"], match["count"]) == (".", "4")
        assert sorted(_team_entries(ws)) == [f".ai/team-usage/{match['relative']}"]
        expected = [*_record_lines(ws), *_record_lines(ws / "billing")]
        expected += _record_lines(ws / "orders")
        assert len(expected) == 4
        assert (team_folder(ws) / match["relative"]).read_bytes() == _joined(expected)
        assert swept.planted["scratch-notes"] not in _all_team_lines(ws)
        assert f"{_UNSHARED}1" in swept.table, swept.table
        _clean(_shared(swept.sweep), root, _sid(50))

    _repeated_across(_day, case, tmp_path)


def test_a_child_that_opts_in_itself_gets_its_own_file_and_line_from_the_sweep(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The workspace above plus `other-team`: two new files, W's 4 records and other-team's 1;
    two share lines, `.` and `other-team`; the table names both team sources and its unshared
    line once, reading 1."""

    def case(root: Path) -> None:
        swept = _sweep_workspace(root, monkeypatch, capsys, other_team=True)
        ws = swept.ws

        lines = [_wrote(line) for line in _shared(swept.sweep)]
        assert [(match["label"], match["count"]) for match in lines] == [
            (".", "4"),
            ("other-team", "1"),
        ]
        other = ws / "other-team"
        assert (team_folder(other) / lines[1]["relative"]).read_bytes() == _joined(
            [swept.planted["other-team"]]
        )
        assert sorted(_team_entries(ws)) == sorted(
            [
                f".ai/team-usage/{lines[0]['relative']}",
                f"other-team/.ai/team-usage/{lines[1]['relative']}",
            ]
        )
        sources = [
            line for line in swept.table if line.startswith("- team files (folder ")
        ]
        assert [line.split(")")[0] for line in sources] == [
            "- team files (folder .ai/team-usage",
            "- team files (folder other-team/.ai/team-usage",
        ]
        assert [line for line in swept.table if line.startswith(_UNSHARED)] == [
            f"{_UNSHARED}1"
        ]
        _clean(_shared(swept.sweep), root, _sid(50))

    _repeated_across(_day, case, tmp_path)


def _sweep_of(
    ws: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> list[str]:
    """`usage sweep` of `ws` for today with no session store anywhere: every folder skipped, so
    what the run writes is the share's alone. Its exit code 0, and its lines."""
    home = ws.parent / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are (none here).
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    today = _day(_utc_now())
    window = ["--project", str(ws), "--since", today, "--until", today]
    code, out = _run(capsys, ["usage", "sweep", *window])
    assert code == 0
    return out


def _each_folder(ws: Path) -> dict[str, Path]:
    """The folders a sweep of the workspace `ws` reads, by their label."""
    return {".": ws, **{name: ws / name for name in CHILDREN}}


def test_a_sweep_names_a_workspace_whose_share_is_no_boolean_once_relative_to_its_project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A sweep of a workspace whose `share` is the text "true", each folder holding one record:
    the workspace and each listed service find the workspace, and one line names it, as `.`,
    the sweep's project. No folder has a candidate, so nothing is written."""
    ws = _workspace(tmp_path / "build")
    _opt_in(ws, 'share = "true"\n')
    for number, folder in enumerate(_each_folder(ws).values()):
        _add_to_ledger(folder, _line(_session(number, _utc_now())))

    out = _sweep_of(ws, monkeypatch, capsys)

    assert _shared(out) == [f"{_SHARE}the folder . does not opt in: {NOT_A_BOOLEAN}"]
    assert _team_entries(ws) == set()


def test_a_sweep_holds_back_only_the_folder_two_candidates_claim_and_names_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A sweep of a workspace that opts in, whose listed `orders` opts in too, each folder
    holding one record: one line about the two candidates, naming `orders` as the folder held
    back and both candidates relative to the project, then the workspace's file, holding every
    folder's record but orders'."""
    ws = _workspace(tmp_path / "build")
    _opt_in(ws / "orders")
    planted = {
        label: _add_to_ledger(folder, _line(_session(number, _utc_now())))
        for number, (label, folder) in enumerate(_each_folder(ws).items())
    }

    out = _sweep_of(ws, monkeypatch, capsys)

    claimed, wrote = _shared(out)
    assert claimed.startswith(f"{_SHARE}nothing shared from orders: "), claimed
    assert {"orders", "."} <= set(claimed.replace(";", " ").split()), claimed
    match = _wrote(wrote)
    assert match["label"] == "."
    written = (team_folder(ws) / match["relative"]).read_bytes().splitlines()
    assert sorted(written) == sorted(
        line for label, line in planted.items() if label != "orders"
    )
    assert sorted(_team_entries(ws)) == [f".ai/team-usage/{match['relative']}"]
    _clean(_shared(out), tmp_path, *(_sid(number) for number in range(len(planted))))


def test_a_sweep_writes_once_a_record_and_a_lesson_key_two_of_its_folders_hold(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The workspace and `billing`, both shared into the workspace's team repository, each hold
    one equal session record and a lesson record of one key with other entities: the file holds
    the session record once and the workspace's lesson record, the first read, alone."""
    ws = _workspace(tmp_path / "build")
    now = _utc_now()
    session = _line(_session(1, now - 2 * _SECOND))
    first = _line(_lesson(1, _stamp(now - _SECOND), ["LAK-S001"]))
    _ledger(ws, session, first)
    _ledger(ws / "billing", session, _line(_lesson(1, _stamp(now), ["LAK-S002"])))

    out = _sweep_of(ws, monkeypatch, capsys)

    (line,) = _shared(out)
    match = _wrote(line)
    assert (match["label"], match["count"]) == (".", "2")
    written = (team_folder(ws) / match["relative"]).read_bytes()
    assert written == _joined([session, first])
    _clean(_shared(out), tmp_path, _sid(1))


# --- a failed share stays contained -------------------------------------------------------------


def _waiting_records(root: Path) -> Path:
    """A team repository with 2 records no team file holds and one new learnings entry."""
    repo = _team_repository(root)
    now = _utc_now()
    _ledger(repo, _line(_session(1, now - _SECOND)), _line(_session(2, now)))
    _buffer_file(repo, _entry("[2026-11-05] zz one entry", _NO_ENTITY))
    return repo


def _env(
    name: str, value: str
) -> Callable[[], contextlib.AbstractContextManager[None]]:
    @contextlib.contextmanager
    def cause() -> Generator[None]:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv(name, value)  # process state git reads
            yield

    return cause


def _ignored_team_folder(
    place: Path, line: bytes = b"/.ai/team-usage/\n"
) -> Callable[[], contextlib.AbstractContextManager[None]]:
    @contextlib.contextmanager
    def cause() -> Generator[None]:
        path = place / ".gitignore"
        kept = path.read_bytes()
        path.write_bytes(kept + line)
        try:
            yield
        finally:
            path.write_bytes(kept)

    return cause


def _no_git(root: Path) -> Callable[[], contextlib.AbstractContextManager[None]]:
    empty = root / "no-git-here"
    empty.mkdir(exist_ok=True)
    return _env("PATH", str(empty))


def _then_all_written(
    capsys: pytest.CaptureFixture[str], place: Path, waited: int, root: Path
) -> None:
    """One more run, the cause gone: a new file holds every record of the ledger, the `waited`
    that waited among them."""
    before = set(_team_paths(place))
    code, out = _run(capsys, _lessons_argv(place))
    added = sorted(set(_team_paths(place)) - before)
    assert code == 0
    match = _wrote(out[-1])
    records = _record_lines(place)
    assert len(records) >= waited
    assert [match["relative"]] == added
    assert (team_folder(place) / added[0]).read_bytes() == _joined(records)
    _clean(_shared(out), root, _sid(1), _sid(2))


@pytest.mark.parametrize(
    ("variant", "waiting", "words"),
    [
        ("ignored", 3, "ignores"),
        ("ignored-files", 3, "ignores"),
        ("refused", 2, "exited 128"),
        ("no-git", 2, "not found"),
    ],
)
def test_a_team_folder_git_ignores_or_git_that_cannot_answer_writes_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    variant: str,
    waiting: int,
    words: str,
) -> None:
    """(1) `.ai/team-usage/` ignored, and (2) every `*.jsonl` file ignored, which ignores the new
    file and not its folder, so git must be asked about the file: the run's own lesson goes
    through, 3 records wait. (3) Git refusing the repository's owner and (4) no `git` on `PATH`:
    the run's own append is refused too, 2 records wait. No file, the run's own lines as with
    sharing off, then all written."""
    pristine = _waiting_records(tmp_path / "pristine")
    place = tmp_path / "run"
    causes = {
        "ignored": _ignored_team_folder(place),
        "ignored-files": _ignored_team_folder(place, b"*.jsonl\n"),
        "refused": _env("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1"),
        "no-git": _no_git(tmp_path),
    }

    on = _contained(
        capsys, pristine, place, _lessons_argv(place), place, causes[variant]
    )

    assert on.added == set()
    (line,) = _shared(on.out)
    assert line.startswith(f"{_SHARE}.: not shared: "), line
    assert f"; {waiting} record(s) wait for the next run" in line, line
    assert words in line and ".ai/team-usage/" in line, line
    _clean(_shared(on.out), tmp_path, _sid(1), _sid(2))
    _then_all_written(capsys, place, waiting, tmp_path)


def _file_in_the_months_place(
    place: Path,
) -> Callable[[], contextlib.AbstractContextManager[None]]:
    @contextlib.contextmanager
    def cause() -> Generator[None]:
        path = _write_bytes(team_folder(place) / _month(_utc_now()), b"zz\n")
        try:
            yield
        finally:
            path.unlink()

    return cause


def _read_only_month(
    place: Path,
) -> Callable[[], contextlib.AbstractContextManager[None]]:
    @contextlib.contextmanager
    def cause() -> Generator[None]:
        folder = team_folder(place) / _month(_utc_now())
        folder.mkdir(parents=True)
        folder.chmod(0o555)
        try:
            yield
        finally:
            folder.chmod(0o755)

    return cause


def _unreadable_ledger(
    place: Path,
) -> Callable[[], contextlib.AbstractContextManager[None]]:
    @contextlib.contextmanager
    def cause() -> Generator[None]:
        path = ledger_path(place)
        path.chmod(0)
        try:
            yield
        finally:
            path.chmod(0o644)

    return cause


@pytest.mark.parametrize(
    ("variant", "words"),
    [
        ("file-in-the-months-place", "could not be made"),
        pytest.param("read-only-month", "could not be written", marks=_NOT_ROOT),
        pytest.param("unreadable-ledger", "could not be read", marks=_NOT_ROOT),
    ],
)
def test_a_folder_or_file_that_cannot_be_made_or_a_ledger_that_cannot_be_read_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], variant: str, words: str
) -> None:
    """(1) A regular file where this month's folder goes, (2) this month's folder read-only: 3
    records wait. (3) The ledger unreadable: the line says so. No file and no temporary file,
    the run's own lines as with sharing off, then all written."""

    def case(root: Path) -> None:
        pristine = _waiting_records(root / "pristine")
        place = root / "run"
        causes = {
            "file-in-the-months-place": _file_in_the_months_place(place),
            "read-only-month": _read_only_month(place),
            "unreadable-ledger": _unreadable_ledger(place),
        }

        on = _contained(
            capsys, pristine, place, _lessons_argv(place), place, causes[variant]
        )

        assert on.added == set()
        (line,) = _shared(on.out)
        assert line.startswith(f"{_SHARE}.: not shared: "), line
        assert words in line, line
        if variant == "unreadable-ledger":
            assert ".ai/usage/ledger.jsonl" in line and "wait" not in line, line
        else:
            assert "; 3 record(s) wait for the next run" in line, line
        _clean(_shared(on.out), root, _sid(1), _sid(2))
        _then_all_written(capsys, place, 2, root)

    _repeated_across(_month, case, tmp_path)


def _fifo_ledger(folder: Path) -> Callable[[], contextlib.AbstractContextManager[None]]:
    """A FIFO in `folder`'s ledger's place while the run lasts: opening it for reading would
    wait for a writer for ever."""

    @contextlib.contextmanager
    def cause() -> Generator[None]:
        path = ledger_path(folder)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.mkfifo(path)
        try:
            yield
        finally:
            path.unlink()

    return cause


@_FIFOS
@pytest.mark.parametrize("run", ["sweep", "lessons"])
def test_a_fifo_in_a_ledgers_place_is_never_opened_and_reads_as_a_ledger_that_cannot_be_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    run: str,
) -> None:
    """(1) A sweep of a workspace that opts in, whose listed `billing` has no session store, so
    the sweep itself never reads its ledger, and a FIFO in that ledger's place. (2) A lessons run
    with no learnings buffer, so the run itself never reads its ledger, at a repository whose
    ledger is a FIFO. Each run ends, within 20 s or it fails: the line names the ledger and says
    it could not be read, nothing is written, and the run's own lines are as with sharing off."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the sweep's extractor reads: where its session stores are (none here).
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    place = tmp_path / "run"
    if run == "sweep":
        pristine = _workspace(tmp_path / "pristine")
        _ledger(pristine, _line(_session(1, _utc_now())))
        today = _day(_utc_now())
        argv = ["usage", "sweep", "--project", str(place), "--since", today]
        argv += ["--until", today]
        fifo, name = place / "billing", "billing/.ai/usage/ledger.jsonl"
    else:
        pristine = _team_repository(tmp_path / "pristine")
        argv = _lessons_argv(place)
        fifo, name = place, ".ai/usage/ledger.jsonl"

    with _within(20):
        on = _contained(capsys, pristine, place, argv, place, _fifo_ledger(fifo))

    assert on.added == set()
    (line,) = _shared(on.out)
    assert line.startswith(f"{_SHARE}.: not shared: the ledger {name} "), line
    assert "(not a regular file)" in line and "wait" not in line, line
    _clean(_shared(on.out), tmp_path, _sid(1))


@_LINKS
def test_a_ledger_that_is_a_link_to_a_regular_file_is_followed_and_shared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A lessons run with no learnings buffer at a repository whose ledger is a link to a
    regular file outside it holding 2 records: the share reads the ledger through the link, as
    the run's own reader does, and writes both records, byte for byte. The link and its file are
    left as they were."""
    repo = _team_repository(tmp_path / "team")
    now = _utc_now()
    records = [_line(_session(1, now - _SECOND)), _line(_session(2, now))]
    elsewhere = _write_bytes(tmp_path / "elsewhere" / "ledger.jsonl", _joined(records))
    ledger = ledger_path(repo)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.symlink_to(elsewhere)

    code, out = _run(capsys, _lessons_argv(repo))

    assert code == 0
    match = _wrote(out[-1])
    assert match["count"] == "2"
    assert (team_folder(repo) / match["relative"]).read_bytes() == _joined(records)
    assert ledger.is_symlink() and elsewhere.read_bytes() == _joined(records)
    _clean(_shared(out), tmp_path, _sid(1), _sid(2))


def _outside_temporary(folder: Path, month: str) -> Path:
    """A temporary file of the share's pattern in `folder`, aged two hours: one the leftover
    sweep would remove from a month folder `month` of its own."""
    year, number = (int(part) for part in month.split("-"))
    at = datetime.datetime(year, number, 1, tzinfo=datetime.UTC)
    name = temporary_name(team_file_name(at, "close", "0000000f")).split("/")[1]
    path = _write_bytes(folder / name, b"zz\n")
    moment = time.time() - 2 * 3600
    os.utime(path, (moment, moment))
    return path


def _entries_below(folder: Path) -> list[str]:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


def _unreadable_team_file(folder: Path, month: str, target: Path) -> Path:
    """A link to `target` named as a team file of the month folder `folder` (`month`): an entry
    a read of the team folder never follows and counts among the files it could not read."""
    year, number = (int(part) for part in month.split("-"))
    at = datetime.datetime(year, number, 2, tzinfo=datetime.UTC)
    path = folder / team_file_name(at, "close", "0000000e").split("/")[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(target)
    return path


_WAITING_AND_REFUSED = (
    "; 2 record(s) wait for the next run; "
    "records left out that the team's check would refuse: 1"
)


@_LINKS
@pytest.mark.parametrize(
    ("link", "words", "end"),
    [
        (
            ".ai",
            "the team folder .ai/team-usage/ cannot be used: the .ai folder",
            _WAITING_AND_REFUSED,
        ),
        (
            "team-folder",
            "the team folder .ai/team-usage/ cannot be used: the folder",
            _WAITING_AND_REFUSED,
        ),
        (
            "month-folder",
            "the month folder .ai/team-usage/",
            f"{_WAITING_AND_REFUSED}; team files that could not be read: 1",
        ),
    ],
)
def test_a_link_in_the_team_folders_path_is_named_and_nothing_is_written_through_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], link: str, words: str, end: str
) -> None:
    """A repository with 2 records waiting and 1 its team's check would refuse (a session
    `date` after the day of its `at`), whose `.ai` folder, team folder or this month's folder is
    a link to a folder outside it, which holds a temporary file of the share's pattern aged two
    hours. Last month's folder holds a team file that cannot be read (a link): behind the link
    in the first two cases, so never read, and in the repository's own team folder in the third.
    The line names the link, the records waiting and the record left out, never git's exit
    code. It counts the file that could not be read in the third case only: in the first two,
    the folder the line names is the one entry the read could not read. Nothing appears in the
    folder linked to and nothing there is removed."""

    def case(root: Path) -> None:
        repo = _team_repository(root / "team")
        now = _utc_now()
        refused = _session(3, now, day=_day(now + datetime.timedelta(days=1)))
        _ledger(
            repo,
            _line(_session(1, now - _SECOND)),
            _line(_session(2, now)),
            _line(refused),
        )
        month, last = _month(now), _month(_month_start(now, 1))
        outside = root / "outside"
        target = _write_bytes(root / "elsewhere.jsonl", _joined([_line(refused)]))
        if link == ".ai":
            shutil.move(repo / ".ai", outside)
            (repo / ".ai").symlink_to(outside, target_is_directory=True)
            planted = _outside_temporary(outside / "team-usage" / month, month)
            _unreadable_team_file(outside / "team-usage" / last, last, target)
        elif link == "team-folder":
            outside.mkdir()
            team_folder(repo).symlink_to(outside, target_is_directory=True)
            planted = _outside_temporary(outside / month, month)
            _unreadable_team_file(outside / last, last, target)
        else:
            outside.mkdir()
            team_folder(repo).mkdir()
            (team_folder(repo) / month).symlink_to(outside, target_is_directory=True)
            planted = _outside_temporary(outside, month)
            _unreadable_team_file(team_folder(repo) / last, last, target)
        before = _entries_below(outside)

        code, out = _run(capsys, _lessons_argv(repo))

        assert code == 0
        (line,) = _shared(out)
        assert line.startswith(f"{_SHARE}.: not shared: {words}"), line
        assert "a link, which is never followed" in line, line
        assert line.endswith(end), line
        assert _entries_below(outside) == before
        assert planted.exists()
        _clean(out, root, _sid(1), _sid(2), _sid(3))

    _repeated_across(_month, case, tmp_path)


_LIMITED_DRIVER = """\
import resource
import signal
import sys

from lemmi_ai_kit.cli import main

# Process state: no file of this process may grow past the size given, and growing past it is an
# error of the write, not a signal that ends the process.
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
resource.setrlimit(resource.RLIMIT_FSIZE, (int(sys.argv[2]), hard))
sys.exit(main(["usage", "lessons", "--project", sys.argv[1]]))
"""


@_POSIX_ONLY
def test_a_team_file_that_cannot_be_written_whole_leaves_no_temporary_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A lessons run with no learnings buffer, so the run itself writes nothing, in a driver
    process whose files may not grow past half the bytes of the 2 records waiting: the share's
    temporary file is made and cannot be written whole, so it is removed, no team file appears,
    and the line says the file could not be written, with the 2 records waiting. The cause gone,
    one more run writes both."""
    repo = _team_repository(tmp_path / "team")
    now = _utc_now()
    lines = [_line(_session(1, now - _SECOND)), _line(_session(2, now))]
    _ledger(repo, *lines)
    driver = _write(tmp_path / "driver.py", _LIMITED_DRIVER)
    limit = len(_joined(lines)) // 2

    done = subprocess.run(
        [sys.executable, "-B", str(driver), str(repo), str(limit)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert (done.returncode, done.stderr) == (0, ""), done.stderr
    (line,) = _shared(done.stdout.splitlines())
    words = f"{_SHARE}.: not shared: the file could not be written ("
    assert line.startswith(words), line
    assert line.endswith("; 2 record(s) wait for the next run"), line
    assert _team_paths(repo) == []
    _clean([line], tmp_path, _sid(1), _sid(2))
    code, out = _run(capsys, _lessons_argv(repo))
    assert code == 0
    match = _wrote(out[-1])
    assert _team_paths(repo) == [match["relative"]]
    assert (team_folder(repo) / match["relative"]).read_bytes() == _joined(lines)


_FAKE_GIT = """\
#!/bin/sh
echo "fatal: refused in $PWD" >&2
exit 128
"""


@_POSIX_ONLY
def test_gits_own_words_never_reach_the_terminal_of_a_run(tmp_path: Path) -> None:
    """A `git` first on `PATH` that writes the repository's absolute path to its stderr and exits
    128, standing in for a git that refuses: a lessons run, a child process whose stdout and
    stderr are both captured, prints the share's own words with git's exit code, writes nothing,
    and leaves its stderr empty."""
    repo = _team_repository(tmp_path / "team")
    now = _utc_now()
    _ledger(repo, _line(_session(1, now - _SECOND)), _line(_session(2, now)))
    fake = _write(tmp_path / "fake-git" / "git", _FAKE_GIT)
    fake.chmod(0o755)
    driver = _write(tmp_path / "driver.py", _DRIVER)
    path = f"{fake.parent}{os.pathsep}{os.environ.get('PATH', '')}"

    done = subprocess.run(
        [sys.executable, "-B", str(driver), str(repo)],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": path},  # process state: which git the run finds
        timeout=120,
        check=False,
    )

    assert (done.returncode, done.stderr) == (0, ""), done.stderr
    (line,) = _shared(done.stdout.splitlines())
    assert line.startswith(f"{_SHARE}.: not shared: git could not say "), line
    assert "exited 128" in line and "; 2 record(s) wait for the next run" in line, line
    assert _team_paths(repo) == []
    _clean([line], tmp_path, _sid(1), _sid(2))


def _two_candidates(root: Path) -> Path:
    """A parent-layout workspace that opts in, whose listed service `orders` opts in itself and
    holds 2 records no team file holds. Returns the workspace."""
    ws = _workspace(root)
    now = _utc_now()
    _opt_in(ws / "orders")
    _ledger(ws / "orders", _line(_session(1, now - _SECOND)), _line(_session(2, now)))
    return ws


def test_two_folders_that_opt_in_share_nothing_until_one_is_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """At `orders`, with W and orders both opting in: the two-candidates line and no file, the
    run's own lines as with sharing off; once orders opts out, both records go to W."""
    pristine = _two_candidates(tmp_path / "pristine")
    place = tmp_path / "run"
    orders = place / "orders"

    on = _contained(capsys, pristine, place, _lessons_argv(orders), orders, _nothing)

    assert on.added == set()
    (line,) = _shared(on.out)
    assert line.startswith(f"{_SHARE}nothing shared: "), line
    assert {".", ".."} <= set(line.replace(";", " ").split()), line
    assert "share = true" in line
    kit_usage_path(orders).unlink()
    code, out = _run(capsys, _lessons_argv(orders))
    assert code == 0
    match = _wrote(out[-1])
    assert (match["label"], match["count"]) == ("..", "2")
    assert (team_folder(place) / match["relative"]).read_bytes() == _joined(
        _record_lines(orders)
    )
    _clean([line, *_shared(out)], tmp_path, _sid(1), _sid(2))


def test_a_share_that_is_no_boolean_is_named_and_the_records_go_to_the_candidate_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The service's `share = "true"`, a string: one line naming it, and both records written
    into the workspace."""
    ws = _two_candidates(tmp_path)
    orders = ws / "orders"
    _opt_in(orders, 'share = "true"\n')

    code, out = _run(capsys, _lessons_argv(orders))

    assert code == 0
    mistyped, written = _shared(out)
    assert mistyped.startswith(f"{_SHARE}the folder . does not opt in"), mistyped
    assert "not a boolean" in mistyped
    match = _wrote(written)
    assert (match["label"], match["count"]) == ("..", "2")
    assert (team_folder(ws) / match["relative"]).read_bytes() == _joined(
        _record_lines(orders)
    )
    _clean(_shared(out), tmp_path, _sid(1), _sid(2))


# --- leftover temporary files -------------------------------------------------------------------


def test_a_temporary_file_older_than_an_hour_is_removed_from_the_horizons_month_folders_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Removed: the share's temporary files aged 61 minutes in this month's and last month's
    folders. Left: the one aged 59 minutes, `notes.tmp` and `.notes` aged 2 hours, and the one
    aged 61 minutes in the month before last. The team file written."""

    def case(root: Path) -> None:
        repo = _team_repository(root / "team")
        now = _utc_now()
        _ledger(repo, _line(_session(1, now)))
        base = int(time.time()) - 1  # a whole second already past
        months = [_month_start(now, back) for back in (0, 1, 2)]

        def temporary(month: datetime.datetime, suffix: str) -> Path:
            relative = temporary_name(team_file_name(month, "close", suffix))
            return _write_bytes(
                team_folder(repo).joinpath(*relative.split("/")), b"zz\n"
            )

        this = team_folder(repo) / _month(months[0])
        planted = {
            "this month, 61 minutes": (temporary(months[0], "0000000a"), 61),
            "this month, 59 minutes": (temporary(months[0], "0000000b"), 59),
            "notes.tmp": (_write_bytes(this / "notes.tmp", b"zz\n"), 120),
            ".notes": (_write_bytes(this / ".notes", b"zz\n"), 120),
            "last month, 61 minutes": (temporary(months[1], "0000000c"), 61),
            "the month before last, 61 minutes": (temporary(months[2], "0000000d"), 61),
        }
        for path, minutes in planted.values():
            moment = base - minutes * 60
            os.utime(path, (moment, moment))

        code, out = _run(capsys, _lessons_argv(repo))

        assert code == 0
        left = {name for name, (path, _) in planted.items() if path.exists()}
        assert left == {
            "this month, 59 minutes",
            "notes.tmp",
            ".notes",
            "the month before last, 61 minutes",
        }
        assert _wrote(out[-1])["count"] == "1"
        _clean(_shared(out), root, _sid(1))

    _repeated_across(_month, case, tmp_path)


@_LINKS
def test_a_link_named_as_a_temporary_file_is_neither_followed_nor_removed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """This month's folder holds a link named as the share's temporary file, the link and the
    file outside the repository it points at both aged two hours: after a share, both are
    there. (A team folder, an `.ai` folder or a month folder that is a link: the case of a link
    in the team folder's path.)"""

    def case(root: Path) -> None:
        repo = _team_repository(root / "team")
        now = _utc_now()
        _ledger(repo, _line(_session(1, now)))
        target = _write_bytes(root / "outside" / "kept.tmp", b"zz\n")
        relative = temporary_name(team_file_name(now, "close", "0000000a"))
        link = team_folder(repo).joinpath(*relative.split("/"))
        link.parent.mkdir(parents=True)
        link.symlink_to(target)
        moment = time.time() - 2 * 3600
        os.utime(target, (moment, moment))
        os.utime(link, (moment, moment), follow_symlinks=False)

        code, out = _run(capsys, _lessons_argv(repo))

        assert code == 0
        assert _wrote(out[-1])["count"] == "1"
        assert link.is_symlink() and target.read_bytes() == b"zz\n"
        _clean(_shared(out), root, _sid(1))

    _repeated_across(_month, case, tmp_path)


# --- no change without opt-in -------------------------------------------------------------------

_MANDATED = 'mandated = ["post-task-review"]\n'


def _quiet_workspace(root: Path) -> Path:
    """A parent-layout workspace with two services, whose `.ai/kit-usage.toml` holds only a
    mandated list; ledgers in it and in `orders`, a learnings buffer, today's session in its
    store, and another member's team files under `.ai/team-usage/`."""
    ws = _workspace(root)
    for name in ("shipping", "payments"):
        _remove_tree(ws / name)
    _opt_in(ws, _MANDATED)
    now = _utc_now()
    _ledger(ws, _line(_session(1, now - _SECOND)))
    _ledger(ws / "orders", _line(_session(2, now - _SECOND)))
    _buffer_file(ws, _entry("[2026-11-05] zz one entry", _NO_ENTITY))
    other = team_file_name(now - _SECOND, "close", "0000000a")
    _write_bytes(
        team_folder(ws).joinpath(*other.split("/")), _joined([_line(_session(3, now))])
    )
    return ws


def _files(place: Path) -> dict[str, bytes]:
    """Every file below `place` but git's own and the team folders', each `at` and
    `generatedAt` replaced by one placeholder."""
    return {
        path.relative_to(place).as_posix(): _AT_FIELD.sub(b"<clock>", path.read_bytes())
        for path in sorted(place.rglob("*"))
        if path.is_file()
        and ".git" not in path.parts
        and "team-usage" not in path.parts
    }


def _four_runs(
    capsys: pytest.CaptureFixture[str], place: Path, aggregate: Path, today: str
) -> list[list[str]]:
    window = ("--project", str(place), "--since", today, "--until", today)
    argv = [
        _append_argv(aggregate, place, _ZZSENT),
        _lessons_argv(place),
        ["usage", "sweep", *window],
        ["usage", "table", *window],
    ]
    outs: list[list[str]] = []
    for each in argv:
        code, out = _run(capsys, each)
        assert code == 0
        outs.append(out)
    return outs


def test_with_no_folder_opting_in_another_members_team_files_change_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The workspace with and without `.ai/team-usage/`, run at one path: the same lines and
    the same files, the clock fields aside, and no share line. The twin that opts in prints one
    share line per writing run and a table naming its team source."""

    def case(root: Path) -> None:
        home = root / "home"
        home.mkdir(parents=True)
        # Process state the extractor reads: where its session stores are.
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setenv("USERPROFILE", str(home))
        pristine = _quiet_workspace(root / "pristine")
        place = root / "run"
        today = _day(_utc_now())
        _stored(_store(home, place), _sid(40), today)
        aggregate = _one_session(root / "aggregate.json", _sid(41))

        _restore(pristine, place)
        with_files = _four_runs(capsys, place, aggregate, today)
        files_with = _files(place)
        _remove_tree(team_folder(_restore(pristine, place)))
        without = _four_runs(capsys, place, aggregate, today)
        files_without = _files(place)
        _opt_in(_restore(pristine, place), _MANDATED + _OPTS_IN)
        twin = _four_runs(capsys, place, aggregate, today)

        assert with_files == without
        assert files_with == files_without
        assert [_shared(out) for out in with_files] == [[], [], [], []]
        assert [len(_shared(out)) for out in twin[:3]] == [1, 1, 1], twin
        assert any(
            line.startswith("- team files (folder .ai/team-usage)") for line in twin[3]
        )
        _clean(
            [line for out in twin for line in _shared(out)], root, _sid(40), _sid(41)
        )

    _repeated_across(_day, case, tmp_path)


# --- a kill mid-share ---------------------------------------------------------------------------

_DRIVER = """\
import sys

from lemmi_ai_kit.cli import main

sys.exit(main(["usage", "lessons", "--project", sys.argv[1]]))
"""
# Enough records that the share's write takes a measurable time.
_LARGE = 20_000


def _large_ledger(repo: Path, now: datetime.datetime) -> bytes:
    first = _session(0, now)
    lines = [_line({**first, "session": _sid(number)}) for number in range(_LARGE)]
    _ledger(repo, *lines)
    return _joined(lines)


def _start(driver: Path, repo: Path) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [sys.executable, "-B", str(driver), str(repo)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _killed_when_temporary(process: subprocess.Popen[bytes], folder: Path) -> None:
    """Kill `process` as soon as a temporary file shows in `folder`, or let it end."""
    while process.poll() is None:
        try:
            names = os.listdir(folder)
        except FileNotFoundError:
            names = []
        if any(name.endswith(".tmp") for name in names):
            process.send_signal(signal.SIGKILL)
            break
    process.wait()


@dataclass(frozen=True)
class _AfterKill:
    """What a killed share left: the team files that are not whole, and whether its temporary
    file was still there."""

    partial: list[str]
    temporary_left: bool


def _after_kill(repo: Path, whole: bytes) -> _AfterKill:
    partial = [
        path
        for path in _team_paths(repo)
        if parse_team_file_name(path) is not None
        and (team_folder(repo) / path).read_bytes() != whole
    ]
    temporary = any(path.endswith(".tmp") for path in _team_paths(repo))
    return _AfterKill(partial, temporary)


def _emptied(folder: Path) -> None:
    for path in folder.iterdir():
        path.unlink()


@_POSIX_ONLY
def test_a_share_killed_at_any_moment_leaves_no_partial_team_file(
    tmp_path: Path,
) -> None:
    """Kills as soon as the temporary file shows, and at 10 delays spread over an unkilled run,
    each into an emptied month folder: every file with a team file's name holds every line, and
    at least one kill landed while the temporary file was there. Then a later run leaves every
    record of the ledger in the team folder."""

    def case(root: Path) -> None:
        repo = _team_repository(root / "team")
        whole = _large_ledger(repo, _utc_now())
        month = team_folder(repo) / _month(_utc_now())
        month.mkdir(parents=True)
        driver = _write(root / "driver.py", _DRIVER)
        began = time.monotonic()
        _start(driver, repo).wait()
        duration = time.monotonic() - began
        assert len(_team_paths(repo)) == 1
        kills: list[_AfterKill] = []
        for _ in range(3):  # the guard's run, tried again while no kill lands in time
            _emptied(month)
            _killed_when_temporary(_start(driver, repo), month)
            kills.append(_after_kill(repo, whole))
            if kills[-1].temporary_left:
                break
        for step in range(1, 11):
            _emptied(month)
            process = _start(driver, repo)
            time.sleep(duration * step / 11)
            process.send_signal(signal.SIGKILL)
            process.wait()
            kills.append(_after_kill(repo, whole))

        assert [kill.partial for kill in kills] == [[]] * len(kills)
        assert any(kill.temporary_left for kill in kills[:3]), kills
        later = subprocess.run(
            [sys.executable, "-B", str(driver), str(repo)],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        assert later.returncode == 0, later.stderr
        _clean(_shared(later.stdout.splitlines()), root, _sid(0), _sid(_LARGE - 1))
        shared = {
            line
            for path in _team_paths(repo)
            if not path.endswith(".tmp")
            for line in (team_folder(repo) / path).read_bytes().splitlines()
        }
        assert set(whole.splitlines()) <= shared

    _repeated_across(_month, case, tmp_path)


# --- two runs at once ---------------------------------------------------------------------------

_RACE_DRIVER = """\
import sys
import time
from pathlib import Path

from lemmi_ai_kit.cli import main

repository, aggregates, go, span = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
while not go.exists():
    time.sleep(0.001)
began = time.monotonic()
for aggregate in sorted(aggregates.iterdir()):
    main(
        [
            "usage", "append", "--aggregate", str(aggregate), "--project", repository,
            "--slug", "zzsent-sample-task", "--event", "close",
        ]
    )
Path(span).write_text(f"{began} {time.monotonic()}", encoding="utf-8")
"""
# The rounds each driver runs, one new session per round.
_ROUNDS = 100
_MEASURED = "- sessions measured: "


def _race_git(repo: Path, *args: str) -> str:
    """`git <args>` in `repo`, signing off; its output, stripped. Fails the case when git fails."""
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=repo,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, (args, done.stderr)
    return done.stdout.strip()


def _racer(
    root: Path, name: str, first: int, driver: Path, repo: Path, go: Path
) -> tuple[subprocess.Popen[bytes], list[str]]:
    """A driver process waiting on `go`, with one one-session aggregate per round written for it
    beforehand; the process and the session ids it is given, in its order. Its output goes to
    `out-<name>` and `err-<name>` under `root`."""
    folder = root / f"aggregates-{name}"
    folder.mkdir()
    sessions = [_sid(number) for number in range(first, first + _ROUNDS)]
    for number, session in enumerate(sessions):
        _one_session(folder / f"{number:03d}.json", session)
    with (
        (root / f"out-{name}").open("wb") as out,
        (root / f"err-{name}").open("wb") as err,
    ):
        process = subprocess.Popen(
            [sys.executable, "-B", str(driver), str(repo), str(folder), str(go)]
            + [str(root / f"span-{name}")],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
        )
    return process, sessions


def test_two_runs_at_once_lose_no_record_leave_no_partial_file_and_pass_the_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two driver processes started on one go-file, each running 100 rounds of `usage append`
    with a new one-session aggregate per round, their running spans overlapping: each of the 200
    sessions has its record in a team file, every team file is whole and no temporary file is
    left. The team folder, committed and cloned into a checkout with no ledger, gives the table
    for today 200 sessions measured, no more, and the check passes that commit."""

    def case(root: Path) -> None:
        repo = _team_repository(root / "team")
        _race_git(repo, "add", "--", ".gitignore", ".ai/kit-usage.toml")
        _race_git(repo, "commit", "-q", "-m", "the team repository")
        start = _race_git(repo, "rev-parse", "HEAD")
        driver = _write(root / "driver.py", _RACE_DRIVER)
        go = root / "go"
        racers = [
            _racer(root, name, first, driver, repo, go)
            for name, first in (("one", 1000), ("two", 2000))
        ]
        go.write_bytes(b"")
        codes = [process.wait(timeout=600) for process, _ in racers]
        errors = [(root / f"err-{name}").read_bytes() for name in ("one", "two")]

        assert codes == [0, 0], errors
        spans = [
            [float(value) for value in (root / f"span-{name}").read_text().split()]
            for name in ("one", "two")
        ]
        assert max(began for began, _ in spans) < min(ended for _, ended in spans)
        printed = [
            line
            for name in ("one", "two")
            for line in (root / f"out-{name}").read_text(encoding="utf-8").splitlines()
        ]
        _clean(printed, root, *(session for _, given in racers for session in given))
        paths = _team_paths(repo)
        assert [path for path in paths if parse_team_file_name(path) is None] == []
        held: set[object] = set()
        lines = 0
        for path in paths:
            data = (team_folder(repo) / path).read_bytes()
            assert data.endswith(b"\n"), path
            for line in data[:-1].split(b"\n"):
                record: dict[str, object] = json.loads(line)
                assert record_problem(record) is None, path
                held.add(record["session"])
                lines += 1
        given = [session for _, sessions in racers for session in sessions]
        assert len(set(given)) == 2 * _ROUNDS
        assert set(given) <= held
        _race_git(repo, "add", "--", ".ai/team-usage")
        _race_git(repo, "commit", "-q", "-m", "the team files")
        clone = root / "clone"
        _race_git(root, "clone", "-q", "--no-local", str(repo), str(clone))
        assert not ledger_path(clone).exists()
        today = _day(_utc_now())
        window = ["--project", str(clone), "--since", today, "--until", today]

        code, table = _run(capsys, ["usage", "table", *window])

        assert code == 0
        assert [line for line in table if line.startswith(_MEASURED)] == [
            f"{_MEASURED}{2 * _ROUNDS}; not measured: 0"
        ], table
        code, checked = _run(
            capsys, ["usage", "check", "--project", str(clone), "--base", start]
        )
        assert (code, checked[-1]) == (
            0,
            f"usage check: {len(paths)} file(s) added, {lines} record(s) read, "
            "0 finding(s)",
        ), checked
        _clean(checked, root, *given)

    _repeated_across(_day, case, tmp_path)


def test_the_writing_runs_share_under_exactly_the_team_files_events() -> None:
    """Every event a writing run hands the share names a team file, and every team file's event is one a run
    writes. The team file's name refuses an event outside its own list, outside the share's handlers, so an
    event added to the runs alone would end an opted-in run in a traceback."""
    shared = {*APPEND_EVENTS, LESSONS_EVENT, SWEEP_EVENT}

    assert shared == set(TEAM_EVENTS)
