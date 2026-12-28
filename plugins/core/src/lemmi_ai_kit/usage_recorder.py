"""Count each session after it ended, with nobody asking.

`hooks/record_session_usage.py` starts this module in the background when a Claude Code session
opens, and hands it the hook's input. It records the earlier sessions of the same project in the
usage ledger, one after the other, the oldest first: every transcript that changed after its
session's newest record. So a session is counted at the next start, a session that went on after
its record is counted again (the newer record supersedes), and a start that is stopped halfway
leaves whole records only, the rest to the next start.

- **Worktrees.** The worktrees of one repository are one project here: a start in any of them
  records the sessions of all in the ledger of the main folder (`_places`, `_stores`).
- **An open session.** The session that opens now is never counted. Another one counts as ended
  when its transcript was quiet for `QUIET_SECONDS`; one that was only quiet is counted again
  later, as above.
- **The task.** A session goes under the slugs the ledger or a hand-off names it under, else
  under `unattributed`, as in the sweep.
- **What stays.** Counts and names, as `usage_ledger.record_problem` allows. The extractor's
  output holds redacted text of a session; it is removed when the run ends.
- **Nothing is shared.** The next hand-off, close or sweep shares what the ledger holds. A share
  from here would leave a file to be committed that nobody asked for.
- **Off** with `collect = false` in `.ai/kit-usage.toml` (`collects`), read in the ledger's
  folder, in the folder the session opens in and in each worktree (`_switched_on`); in a folder
  whose project holds no `.ai/`, where git is not even started (`_kit_nearby`); and where a link
  stands in the place of what it writes (`_linked`).

It prints nothing, writes nothing while no session is due, and never fails a session's start.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import cast

from lemmi_ai_kit.checks import marks_a_project
from lemmi_ai_kit.scaffold import _SELF_IGNORING  # pyright: ignore[reportPrivateUsage]
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.usage_commands import (
    _clock,  # pyright: ignore[reportPrivateUsage]
    _read_aggregate,  # pyright: ignore[reportPrivateUsage]
    _unmeasured_candidate,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.usage_ledger import (
    _SESSION_ID_RE,  # pyright: ignore[reportPrivateUsage]
    LEDGER_RELATIVE_PATH,
    LOCK_RELATIVE_PATH,
    RECORDER_LOCK,
    SESSION_TYPE,
    UNATTRIBUTED,
    IgnoreCheck,
    IgnoreVerdict,
    LedgerRecord,
    _check_ignore_path,  # pyright: ignore[reportPrivateUsage]
    _run_git,  # pyright: ignore[reportPrivateUsage]
    append_records,
    check_ignore,
    ledger_path,
    only_recorder,
    read_ledger,
    require_regular_file,
)
from lemmi_ai_kit.usage_sweep import (
    AGGREGATE_NAME,
    Attribution,
    RunState,
    SweepPlace,
    _offers,  # pyright: ignore[reportPrivateUsage]
    _stamp,  # pyright: ignore[reportPrivateUsage]
    _Window,  # pyright: ignore[reportPrivateUsage]
    handoff_attribution,
    run_extractor,
    sweep_place,
)
from lemmi_ai_kit.workspace import GIT_ENTRY, is_link, main_worktree

QUIET_SECONDS = 600.0
RECORDER_OUTPUT = ".ai/tmp/usage-recorder/"
RECORDER_LOCK_PATH = f".ai/usage/{RECORDER_LOCK}"
LEDGER_FILES = (LEDGER_RELATIVE_PATH, LOCK_RELATIVE_PATH, RECORDER_LOCK_PATH)
COLLECT_KEY = "collect"


def collects(folder: Path) -> bool:
    """Whether the counter may work in `folder`: yes, unless its `.ai/kit-usage.toml` holds a
    `collect` that is not `true`. A file that is there and cannot be read or parsed counts as no:
    what it says is unknown, and nothing is recorded against a wish."""
    path = folder / ".ai" / "kit-usage.toml"
    try:
        require_regular_file(path)
        data = tomllib.loads(path.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        return True
    except (OSError, ValueError, RecursionError):
        return False
    return data.get(COLLECT_KEY, True) is True


def _switched_on(folder: Path) -> bool:
    """`collects` of `folder` and of its project, which can be another folder (`sweep_place`):
    the switch holds where it is written, in a worktree too, not only in the ledger's folder. A
    project that cannot be resolved counts as off, as a file that cannot be read does."""
    try:
        own = sweep_place(folder, ".")
    except CouldNotMeasure:
        return False
    return all(map(collects, dict.fromkeys((folder, own.kit, own.ledger))))


def _kit_nearby(folder: Path) -> bool:
    """Whether `folder`'s project, or the same folder in the main folder of the worktree that
    holds it, has `.ai/`, read from git's files with no git run: elsewhere the counter writes
    nothing, so git is not started there."""
    chain = (folder, *folder.parents)
    top = next((up for up in chain if marks_a_project(up / GIT_ENTRY)), None)
    main = None if top is None else main_worktree(top)
    there = (
        [folder]
        if main is None or top is None
        else [folder, main / folder.relative_to(top)]
    )
    return any((sweep_place(place, ".").ledger / ".ai").is_dir() for place in there)


def _places(folder: Path) -> list[Path]:
    """`folder` in each worktree that git lists for its repository, the main one first, because
    its ledger outlives the others; `folder` alone where git lists none, where the main one
    holds no `.ai/`, or where the way to it passes a link, which `_linked` does not look at.
    Git is asked only where `.ai/` is near (`_kit_nearby`)."""
    if not _kit_nearby(folder):
        return [folder]
    listed = ""
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        listed = _run_git(folder, "worktree", "list", "--porcelain").stdout
    said = "worktree "
    lines = [line for line in listed.splitlines() if line.startswith(said)]
    tops = [Path(line.removeprefix(said)) for line in lines]
    # A worktree can lie inside the main folder: the longest path that holds `folder` is its own.
    holding = sorted((top for top in tops if folder.is_relative_to(top)), key=str)
    if not holding:
        return [folder]
    places = [top / folder.relative_to(holding[-1]) for top in tops]
    main = places[0]
    kept = (
        main.resolve() == main
        and main.is_dir()
        and (sweep_place(main, ".").ledger / ".ai").is_dir()
    )
    return places if kept else [folder]


def _store_name(place: Path) -> str:
    """The name of `place`'s transcript folder: Claude Code names each by its path, with `-` for
    every sign but a letter or a digit."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(place))


def _stores(own: Path, places: Iterable[Path], off: Iterable[Path] = ()) -> list[Path]:
    """The transcript folders of `places`, `own` among them, but those of the places `off`, which
    are switched off. A worktree that `claude --worktree` made and removed again is in no list of
    git's, so its folder is found by its name."""
    names = [_store_name(place) for place in places]
    removed = own.parent.glob(f"{names[0]}--claude-worktrees-*")
    found = dict.fromkeys([own, *(own.parent / name for name in names), *removed])
    left_out = {_store_name(place) for place in off}
    return [store for store in found if store.name not in left_out]


def _linked(folder: Path, *written: str) -> bool:
    """Whether a link stands in the place of one of the paths `written` below `folder`, or of a
    folder on the way to it. A cloned project can hold one, and what the counter writes or removes
    there would then lie elsewhere."""
    steps = (step for path in map(Path, written) for step in (path, *path.parents))
    return any(is_link(folder / step) for step in steps if step.parts)


def _with_recorder_lock(folder: Path) -> IgnoreCheck:
    """`check_ignore`, which asks about the ledger and its lock, and where git ignores both, the
    same question for the counter's own lock: a project that ignores the first two by name would
    else see `recorder.lock` as a new file."""
    verdict = check_ignore(folder)
    if verdict.verdict is IgnoreVerdict.IGNORED:
        lock = _check_ignore_path(folder, RECORDER_LOCK_PATH)
        if lock.verdict is IgnoreVerdict.TRACKABLE:
            return lock
    return verdict


def ignore_usage_folder(folder: Path) -> bool:
    """Whether git ignores the ledger, after placing the `.ai/usage/.gitignore` that the scaffold
    places, where a project set up by an older kit has none, or where git would see the counter's
    lock. An ignore file that is there is never changed."""
    verdict = _with_recorder_lock(folder)
    rule = ledger_path(folder).with_name(".gitignore")
    if verdict.verdict is IgnoreVerdict.TRACKABLE and not os.path.lexists(rule):
        rule.parent.mkdir(parents=True, exist_ok=True)
        rule.write_bytes(_SELF_IGNORING)
        verdict = check_ignore(folder)
    return verdict.allows_write


def _written_at(at: object) -> float:
    """The time of a record's `at`, 0 for one that names none."""
    with contextlib.suppress(ValueError):
        if isinstance(at, str):
            return datetime.fromisoformat(at).replace(tzinfo=UTC).timestamp()
    return 0.0


def _changed(transcript: Path) -> float:
    """When the session last wrote: its transcript, or a file under `<session>/` beside it,
    where Claude Code keeps what the session's helpers write, also after the transcript's last
    line. A link there is not followed."""
    newest = transcript.stat().st_mtime
    for top, _, files in os.walk(transcript.with_suffix("")):
        for name in files:
            with contextlib.suppress(OSError):
                written = os.stat(os.path.join(top, name), follow_symlinks=False)
                newest = max(newest, written.st_mtime)
    return newest


def due_sessions(
    stores: Iterable[Path], current: str, records: Iterable[LedgerRecord], now: float
) -> list[Path]:
    """The transcripts of the ended sessions in `stores` that changed after their session's
    newest record, measured or not, the longest quiet first; a session changes when its helpers
    write too (`_changed`). A file whose name is no session id is left out: no record can name
    it, so it would be due at every start."""
    recorded: dict[str, float] = {}
    for record in records:
        session = record.get("session")
        if record.get("type") == SESSION_TYPE and isinstance(session, str):
            at = _written_at(record.get("at"))
            recorded[session] = max(at, recorded.get(session, 0.0))
    due: list[tuple[float, Path]] = []
    for transcript in (path for store in stores for path in store.glob("*.jsonl")):
        with contextlib.suppress(OSError):
            changed = _changed(transcript)
            session = transcript.stem
            if (
                session != current
                and _SESSION_ID_RE.fullmatch(session) is not None
                and now - changed >= QUIET_SECONDS
                and changed > recorded.get(session, 0.0)
            ):
                due.append((changed, transcript))
    return [transcript for _, transcript in sorted(due)]


def _with_ledger_slugs(
    attribution: Attribution, records: Iterable[LedgerRecord]
) -> Attribution:
    """`attribution` with the task slugs the ledger already holds, so that a newer record
    supersedes the older one of the same session and slug."""
    for record in records:
        session, slug = record.get("session"), record.get("slug")
        if (
            isinstance(session, str)
            and isinstance(slug, str)
            and slug != UNATTRIBUTED
            and record.get("type") == SESSION_TYPE
        ):
            attribution.slugs.setdefault(session, set()).add(slug)
    return attribution


def _records(
    transcript: Path, folder: Path, place: SweepPlace, attribution: Attribution
) -> list[LedgerRecord]:
    """The records of one session: one per slug, or one `measured: false` record when it could
    not be measured, so that the next start does not try it again before it changes. The clock is
    read before the transcript: a line written meanwhile makes the session due again."""
    today, at = _clock()
    window = _Window(date.min, date.max, date.fromisoformat(today), at)
    session = transcript.stem
    run = run_extractor(folder, place, ("--session", session), transcript.parent)
    data = (
        _read_aggregate(place.output / AGGREGATE_NAME)[0]
        if run.state is RunState.SWEPT
        else None
    )
    offers = _offers(data, attribution, window)[0] if data is not None else []
    found = [candidate.record for offer in offers for candidate in offer.candidates]
    if found:
        return found
    failed = _unmeasured_candidate(
        {"sessionId": session}, _stamp(UNATTRIBUTED, today, window)
    )
    return [failed.record] if failed is not None else []


def record_ended(event: Mapping[str, object], now: float) -> None:
    """Record the ended sessions of the folder that the hook's input names."""
    transcript, current = event.get("transcript_path"), event.get("session_id")
    where = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd")
    if not (
        isinstance(transcript, str)
        and isinstance(current, str)
        and isinstance(where, str)
    ):
        return
    opened = Path(where).resolve()
    if not _switched_on(opened):
        return
    places = _places(opened)
    folder = places[0]
    place = sweep_place(folder, ".")
    ledger = place.ledger
    if not (ledger / ".ai").is_dir() or not collects(ledger):
        return
    if _linked(ledger, *LEDGER_FILES) or _linked(place.kit, RECORDER_OUTPUT):
        return
    place = replace(place, output=place.kit / RECORDER_OUTPUT)
    off = [other for other in places[1:] if not _switched_on(other)]
    stores = _stores(Path(transcript).parent, places, off)
    # With no session due nothing is written, not even the ignore file or the lock; what a
    # stopped run left is removed all the same.
    if not os.path.lexists(place.output) and not due_sessions(
        stores, current, read_ledger(ledger).records, now
    ):
        return
    if not ignore_usage_folder(ledger):
        return
    with only_recorder(ledger) as alone:
        if not alone:
            return
        try:
            read = read_ledger(ledger)
            # A ledger with a line that does not parse takes no record: the next close names it.
            due = due_sessions(stores, current, read.records, now)
            if not due or read.malformed_lines:
                return
            # Git must never see what the session reader writes, not even after a hard kill.
            # A new folder: a link inside the old one would lead the session reader elsewhere.
            shutil.rmtree(place.output, ignore_errors=True)
            place.output.mkdir(parents=True)
            (place.output / ".gitignore").write_bytes(b"*\n")
            folders = list(dict.fromkeys((place.kit, *places)))
            attribution = _with_ledger_slugs(handoff_attribution(folders), read.records)
            for ended in due:
                # A person who switches it off while a long first run goes on stops it here.
                if not collects(ledger):
                    break
                records = _records(ended, folder, place, attribution)
                append_records(ledger, lambda _, new=records: new)
        finally:
            # It holds redacted text of a session, also what a stopped run left.
            shutil.rmtree(place.output, ignore_errors=True)


def main() -> int:
    with contextlib.suppress(Exception):
        os.nice(10)  # not on Windows
    event: object = json.load(sys.stdin.buffer)
    if isinstance(event, dict):
        record_ended(cast(dict[str, object], event), time.time())
    return 0


if __name__ == "__main__":
    sys.exit(main())
