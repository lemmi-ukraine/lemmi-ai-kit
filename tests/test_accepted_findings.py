"""The accepted-findings file in the tracked location, and `spec-check` and `brief-check` judged by it
(`--baseline`) and writing it (`--write-baseline`).

The module's own rules come first, at the function level: the judge's counts, a run's scope, a
scope that exempts kinds and a note on a stale line, the reader's refusals and the serializer's
bytes. The CLI cases follow, each on B0, the three-service
copy `tests/test_spec_check.py` makes, run in process; each carries the guard that shows the file,
and not the check, made the difference. Last, the scan that no printed command of a shipped skill
writes the file.
"""

from __future__ import annotations

import json
import os
import stat
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from itertools import takewhile
from pathlib import Path

import pytest
from test_brief_check import (
    LOOKUP_COMMAND,
    LOOKUP_FIELD,
    S3_CONTRACTS,
    S3_LOOKUP,
    S3_SCOPE,
    S3_SHOWN,
    brief_path,
    cite_in_files,
)
from test_printed_commands import (
    _is_printed_command,  # pyright: ignore[reportPrivateUsage]
    _printed_elements,  # pyright: ignore[reportPrivateUsage]
    _read,  # pyright: ignore[reportPrivateUsage]
    _walked,  # pyright: ignore[reportPrivateUsage]
)
from test_spec_check import (
    BRIEFS,
    CHILDREN,
    DESIGN,
    FINDING_RE,
    LEDGER_ROW,
    MAP_FILE,
    MAP_SHOWN,
    ORDER_PLACED,
    REPO_ROOT,
    SPEC,
    TASKS,
    TEAM_MAP_BEGIN,
    TEAM_MAP_END,
    TEAM_ROWS,
    UV_COMMAND_LINE,
    Printed,
    Run,
    _header_only,  # pyright: ignore[reportPrivateUsage]
    _lines,  # pyright: ignore[reportPrivateUsage]
    _remove_tree,  # pyright: ignore[reportPrivateUsage]
    _write_lines,  # pyright: ignore[reportPrivateUsage]
    add_ledger_row,
    appended,
    bumped,
    copy_three_service,
    could_not_measure,
    freshness_workspace,
    insert_lines,
    line_of,
    plant_line,
    plant_task_6,
    reason_text,
    remove_team_row,
    repeat_line,
    scan_line,
    spec_of,
    to_old_layout,
    to_specs_layout,
)

from lemmi_ai_kit import accepted_findings, provenance, spec_check
from lemmi_ai_kit.accepted_findings import Change, Key
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.spec_tables import CouldNotMeasure

FILE = accepted_findings.FILE_NAME
S4_SHOWN = f"{SPEC}/briefs/{BRIEFS[3]}"
LEDGER = Key("spec-check", "AGENTS.md", "row-without-folder", "ledger")
# The same finding as a run over B0 prints it: on the team map's file, which is the map file
# `.ai/team-map.md` since the table left `AGENTS.md` (team-map-on-demand-lookup). The unit
# cases key it on `AGENTS.md`, the old layout's file; any file name does for them.
MAP_LEDGER = Key("spec-check", MAP_SHOWN, "row-without-folder", "ledger")


# --- the judge's counts ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("accepted", "found", "pre_existing", "new", "stale"),
    [
        (1, 1, 1, 0, ()),
        (1, 2, 0, 2, ()),
        (2, 1, 1, 0, (Change(LEDGER, 2, 1),)),
        (0, 1, 0, 1, ()),
    ],
    ids=[
        "a-accepted-once-found-once",
        "b-found-twice",
        "c-accepted-twice",
        "d-no-entry",
    ],
)
def test_a_key_found_more_often_than_accepted_is_new_in_full(
    accepted: int,
    found: int,
    pre_existing: int,
    new: int,
    stale: tuple[Change, ...],
) -> None:
    """accepted-findings-baseline#TC-07"""
    scope = accepted_findings.spec_check_scope("AGENTS.md", None, ())
    entries = {LEDGER: accepted} if accepted else {}
    judgement = accepted_findings.judge([LEDGER] * found, scope, entries)
    assert len(judgement.pre_existing) == found
    assert sum(judgement.pre_existing) == pre_existing
    assert judgement.pre_existing.count(False) == new
    assert judgement.stale == stale


# --- a run's scope -----------------------------------------------------------------------------


def test_a_run_judges_only_its_own_checks_entries_for_the_files_it_reads() -> None:
    """accepted-findings-baseline#TC-10 (a) to (h), with a sibling folder whose name extends the
    spec's: a prefix of text is not a folder. Case (i), a real run's findings, is spec-check's."""
    with_spec = accepted_findings.spec_check_scope("AGENTS.md", SPEC, [ORDER_PLACED])
    without_spec = accepted_findings.spec_check_scope("AGENTS.md", None, ())
    on_s3 = accepted_findings.brief_check_scope(S3_SHOWN)
    drawn = ("contract-not-drawn", "C9")
    cases = {
        "a another spec's design": (
            with_spec,
            Key("spec-check", ".specs/other-spec/design.md", *drawn),
            False,
        ),
        "a sibling folder named after the spec": (
            with_spec,
            Key("spec-check", f"{SPEC}-old/design.md", *drawn),
            False,
        ),
        "b the spec's design, no --spec": (
            without_spec,
            Key("spec-check", DESIGN, *drawn),
            False,
        ),
        "c a brief-check entry, a spec-check run": (
            with_spec,
            Key("brief-check", S3_SHOWN, "no-scratch", "Write scope"),
            False,
        ),
        "d the spec's design, --spec": (
            with_spec,
            Key("spec-check", DESIGN, *drawn),
            True,
        ),
        "e a --flows document": (
            with_spec,
            Key("spec-check", ORDER_PLACED, "unknown-contract", "C9"),
            True,
        ),
        "f the team map, --spec": (with_spec, LEDGER, True),
        "f the team map, no --spec": (without_spec, LEDGER, True),
        "g the brief a brief-check run reads": (
            on_s3,
            Key("brief-check", S3_SHOWN, "no-scratch", "Write scope"),
            True,
        ),
        "h another brief": (
            on_s3,
            Key("brief-check", S4_SHOWN, "no-scratch", "Write scope"),
            False,
        ),
    }
    held = {name: scope.holds(key) for name, (scope, key, _) in cases.items()}
    assert held == {name: expected for name, (_, _, expected) in cases.items()}


# --- a scope that exempts a kind ---------------------------------------------------------------

# Two kinds of one check in the team map's file: EXEMPT is the kind a run that does not look for it
# leaves alone, OTHER is any other kind. The registry judges a kind by its text, so no check need
# declare either. In every table below `positive-` marks the planted input the rule must act on and
# `control-` an input whose outcome is the one it had before the rule.
EXEMPT = "changed-since-read"
OTHER = "repo-unmapped"
EXEMPT_ORDERS = Key("spec-check", MAP_SHOWN, EXEMPT, "orders")
OTHER_GHOST = Key("spec-check", MAP_SHOWN, OTHER, "ghost")
# The same two kinds in a file under the spec folder, the exempt kind in a file no scope below
# reads, and an entry of another check, which no `spec-check` scope holds.
EXEMPT_IN_SPEC = Key("spec-check", DESIGN, EXEMPT, "orders")
OTHER_IN_SPEC = Key("spec-check", DESIGN, OTHER, "ghost")
EXEMPT_ELSEWHERE = Key("spec-check", ".specs/other-spec/design.md", EXEMPT, "orders")
BRIEFED = Key("brief-check", S3_SHOWN, "no-scratch", "Write scope")


def team_map_scope(*exempt: str) -> accepted_findings.Scope:
    """The team map's file as a `spec-check` scope that exempts `exempt`. With none given the
    scope is built as every caller builds it today, from its three fields."""
    files = frozenset({MAP_SHOWN})
    if not exempt:
        return accepted_findings.Scope("spec-check", files)
    return accepted_findings.Scope("spec-check", files, exempt_kinds=frozenset(exempt))


# id: the files and the folders the scope reads, the kinds it exempts (None: the scope is built
# without the field), the key, and whether the scope holds it.
HOLDS: dict[
    str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...] | None, Key, bool]
] = {
    "positive-exempt-kind-in-a-file-the-scope-reads": (
        (MAP_SHOWN,),
        (),
        (EXEMPT,),
        EXEMPT_ORDERS,
        False,
    ),
    "positive-exempt-kind-in-a-folder-the-scope-reads": (
        (),
        (SPEC,),
        (EXEMPT,),
        EXEMPT_IN_SPEC,
        False,
    ),
    "control-other-kind-in-the-same-file": (
        (MAP_SHOWN,),
        (),
        (EXEMPT,),
        OTHER_GHOST,
        True,
    ),
    "control-other-kind-in-the-same-folder": (
        (),
        (SPEC,),
        (EXEMPT,),
        OTHER_IN_SPEC,
        True,
    ),
    "control-exempt-kind-when-nothing-is-exempted-in-a-file": (
        (MAP_SHOWN,),
        (),
        None,
        EXEMPT_ORDERS,
        True,
    ),
    "control-exempt-kind-when-nothing-is-exempted-in-a-folder": (
        (),
        (SPEC,),
        None,
        EXEMPT_IN_SPEC,
        True,
    ),
    "control-exempt-kind-in-a-file-the-scope-does-not-read": (
        (MAP_SHOWN,),
        (SPEC,),
        (EXEMPT,),
        EXEMPT_ELSEWHERE,
        False,
    ),
}


@pytest.mark.parametrize("case", list(HOLDS))
def test_a_scope_holds_no_key_of_a_kind_it_exempts(case: str) -> None:
    """team-map-provenance#AC-24, the mechanism: a key of an exempt kind is not held, whichever
    way its file is in the scope, by name or under a folder. The positives are the exempt kind's
    keys; each control is the rule as it was: another kind of the same file or folder, the same
    kind in a scope built without the field, and a file the scope does not read."""
    files, folders, exempt, key, held = HOLDS[case]
    if exempt is None:
        scope = accepted_findings.Scope("spec-check", frozenset(files), folders)
    else:
        scope = accepted_findings.Scope(
            "spec-check", frozenset(files), folders, exempt_kinds=frozenset(exempt)
        )
    assert scope.holds(key) is held


# id: whether the run names a spec, the key, and whether the run's scope holds it. The run that
# names a spec passes the exempt kind; the run that names none is built as it is today.
SPEC_RUNS: dict[str, tuple[bool, Key, bool]] = {
    "positive-a-run-that-names-a-spec-does-not-hold-the-exempt-kind": (
        True,
        EXEMPT_ORDERS,
        False,
    ),
    "control-a-run-that-names-a-spec-holds-the-other-kind": (True, OTHER_GHOST, True),
    "control-a-run-that-names-none-holds-the-exempt-kind": (False, EXEMPT_ORDERS, True),
    "control-a-run-that-names-none-holds-the-other-kind": (False, OTHER_GHOST, True),
}


@pytest.mark.parametrize("case", list(SPEC_RUNS))
def test_spec_check_scope_takes_the_kinds_to_exempt(case: str) -> None:
    """team-map-provenance#TC-119: the scope of a run that names a spec, built with the exempt
    kind, holds the other kind of the team map and not that one; the scope of a run that names
    none holds both."""
    names_a_spec, key, held = SPEC_RUNS[case]
    if names_a_spec:
        scope = accepted_findings.spec_check_scope(
            MAP_SHOWN, SPEC, [ORDER_PLACED], exempt_kinds=[EXEMPT]
        )
    else:
        scope = accepted_findings.spec_check_scope(MAP_SHOWN, None, ())
    assert scope.holds(key) is held


def test_a_scope_built_without_the_exempt_kinds_is_the_scope_it_was() -> None:
    """team-map-provenance#AC-24: no caller of the registry passes the exempt kinds today, so each
    keeps its scope: the scope each builds equals the one made from the three fields it had."""
    assert accepted_findings.spec_check_scope(
        MAP_SHOWN, SPEC, [ORDER_PLACED]
    ) == accepted_findings.Scope(
        "spec-check", frozenset({MAP_SHOWN, ORDER_PLACED}), (SPEC,)
    )
    assert accepted_findings.spec_check_scope(
        MAP_SHOWN, None, ()
    ) == accepted_findings.Scope("spec-check", frozenset({MAP_SHOWN}))
    assert accepted_findings.brief_check_scope(S3_SHOWN) == accepted_findings.Scope(
        "brief-check", frozenset({S3_SHOWN})
    )


# id: the kinds the scope exempts, the run's findings, the stale entries and the pre-existing flags
# `judge` returns, over the file's entries EXEMPT_ORDERS and OTHER_GHOST, each accepted once.
JUDGES: dict[
    str, tuple[tuple[str, ...], list[Key], tuple[Change, ...], tuple[bool, ...]]
] = {
    "positive-an-entry-of-the-exempt-kind-is-not-stale": (
        (EXEMPT,),
        [],
        (Change(OTHER_GHOST, 1, 0),),
        (),
    ),
    "control-nothing-exempted-both-entries-are-stale": (
        (),
        [],
        (Change(EXEMPT_ORDERS, 1, 0), Change(OTHER_GHOST, 1, 0)),
        (),
    ),
    "positive-the-other-kind-is-still-matched-beside-the-exempt-entry": (
        (EXEMPT,),
        [OTHER_GHOST],
        (),
        (True,),
    ),
    "control-nothing-exempted-the-entry-is-stale-beside-the-match": (
        (),
        [OTHER_GHOST],
        (Change(EXEMPT_ORDERS, 1, 0),),
        (True,),
    ),
}


@pytest.mark.parametrize("case", list(JUDGES))
def test_judge_reports_no_stale_entry_of_an_exempt_kind(case: str) -> None:
    """team-map-provenance#AC-24, the mechanism: an entry of an exempt kind is no part of the
    scope, so the run neither matches it nor reports it stale; the entries of the other kind are
    judged as they were."""
    exempt, found, stale, flags = JUDGES[case]
    accepted = {EXEMPT_ORDERS: 1, OTHER_GHOST: 1}
    judgement = accepted_findings.judge(found, team_map_scope(*exempt), accepted)
    assert (judgement.stale, judgement.pre_existing) == (stale, flags)


# id: the kinds the scope exempts, the run's findings, and the merge a write makes over the file's
# entries EXEMPT_ORDERS, OTHER_GHOST and BRIEFED, each accepted once: the entries it leaves, how
# many findings it wrote, the entries of its scope it dropped, and how many it kept.
MERGES: dict[str, tuple[tuple[str, ...], list[Key], accepted_findings.Merge]] = {
    "positive-an-entry-of-the-exempt-kind-is-kept-and-counted-among-the-kept": (
        (EXEMPT,),
        [],
        accepted_findings.Merge(
            {EXEMPT_ORDERS: 1, BRIEFED: 1}, 0, (Change(OTHER_GHOST, 1, 0),), 2
        ),
    ),
    "control-nothing-exempted-the-entry-is-dropped": (
        (),
        [],
        accepted_findings.Merge(
            {BRIEFED: 1},
            0,
            (Change(EXEMPT_ORDERS, 1, 0), Change(OTHER_GHOST, 1, 0)),
            1,
        ),
    ),
    "positive-an-entry-of-the-exempt-kind-is-kept-beside-the-runs-findings": (
        (EXEMPT,),
        [OTHER_GHOST],
        accepted_findings.Merge(
            {EXEMPT_ORDERS: 1, OTHER_GHOST: 1, BRIEFED: 1}, 1, (), 2
        ),
    ),
}


@pytest.mark.parametrize("case", list(MERGES))
def test_merge_keeps_an_entry_of_an_exempt_kind_and_counts_it_among_the_kept(
    case: str,
) -> None:
    """team-map-provenance#AC-24, the mechanism: a write leaves an entry of an exempt kind as it
    was, and counts it with the entries outside its scope; with nothing exempted the same entry
    is dropped, as it was."""
    exempt, found, merged = MERGES[case]
    accepted = {EXEMPT_ORDERS: 1, OTHER_GHOST: 1, BRIEFED: 1}
    assert accepted_findings.merge(found, team_map_scope(*exempt), accepted) == merged


@pytest.mark.parametrize("case", ["positive-judge", "positive-merge"])
def test_a_finding_of_an_exempt_kind_lies_outside_the_scope_and_stops_the_run(
    case: str,
) -> None:
    """A finding a scope does not hold stops the run, so a run that exempts a kind and finds it
    anyway is not judged against entries it may not touch. Control: with nothing exempted the
    same finding is judged, or written."""
    exempting, plain = team_map_scope(EXEMPT), team_map_scope()
    if case.endswith("judge"):
        with pytest.raises(ValueError):
            accepted_findings.judge([EXEMPT_ORDERS], exempting, {})
        judgement = accepted_findings.judge([EXEMPT_ORDERS], plain, {})
        assert judgement.pre_existing == (False,)
    else:
        with pytest.raises(ValueError):
            accepted_findings.merge([EXEMPT_ORDERS], exempting, {})
        assert accepted_findings.merge([EXEMPT_ORDERS], plain, {}).written == 1


# --- a note on a stale line --------------------------------------------------------------------

EXEMPT_BILLING = Key("spec-check", MAP_SHOWN, EXEMPT, "billing")
TWO_STALE = {EXEMPT_ORDERS: 1, OTHER_GHOST: 1}
EXEMPT_STALE = f"stale: {MAP_SHOWN}: {EXEMPT}: orders (accepted 1, found 0)"
BILLING_STALE = f"stale: {MAP_SHOWN}: {EXEMPT}: billing (accepted 2, found 0)"
OTHER_STALE = f"stale: {MAP_SHOWN}: {OTHER}: ghost (accepted 1, found 0)"
# Notes as a caller gives them: the text that ends the line, its own separator included. They are
# planted, not the sentence a check prints: what a note says is that check's to say.
NOTE = "; planted note of the exempt kind"
OTHER_NOTE = "; planted note of the other kind"
NO_FILE = f"; baseline {FILE}: absent, every finding is new"


def stale_segment(count: int) -> str:
    return f"; baseline {FILE}: 0 pre-existing, {count} stale"


# id: the file's entries (None: nothing sits in the tracked location), the notes given (None: the
# call is made as every caller makes it today, without them), the lines `judged` prints for a run
# that finds nothing, and the segment that closes the scan line.
NOTES: dict[
    str,
    tuple[Mapping[Key, int] | None, Mapping[str, str] | None, tuple[str, ...], str],
] = {
    "positive-a-note-for-the-first-kind-ends-its-line": (
        TWO_STALE,
        {EXEMPT: NOTE},
        (EXEMPT_STALE + NOTE, OTHER_STALE),
        stale_segment(2),
    ),
    "positive-a-note-for-the-second-kind-ends-its-line": (
        TWO_STALE,
        {OTHER: NOTE},
        (EXEMPT_STALE, OTHER_STALE + NOTE),
        stale_segment(2),
    ),
    "positive-each-kind-ends-with-its-own-note": (
        TWO_STALE,
        {EXEMPT: NOTE, OTHER: OTHER_NOTE},
        (EXEMPT_STALE + NOTE, OTHER_STALE + OTHER_NOTE),
        stale_segment(2),
    ),
    "positive-a-note-ends-the-line-of-every-stale-entry-of-its-kind": (
        {EXEMPT_BILLING: 2, **TWO_STALE},
        {EXEMPT: NOTE},
        (BILLING_STALE + NOTE, EXEMPT_STALE + NOTE, OTHER_STALE),
        stale_segment(3),
    ),
    "control-no-note-given": (
        TWO_STALE,
        None,
        (EXEMPT_STALE, OTHER_STALE),
        stale_segment(2),
    ),
    "control-an-empty-mapping-of-notes": (
        TWO_STALE,
        {},
        (EXEMPT_STALE, OTHER_STALE),
        stale_segment(2),
    ),
    "control-a-note-for-a-kind-with-no-stale-entry": (
        TWO_STALE,
        {"no-such-kind": NOTE},
        (EXEMPT_STALE, OTHER_STALE),
        stale_segment(2),
    ),
    "control-a-note-where-no-file-sits": (None, {EXEMPT: NOTE}, (), NO_FILE),
}


@pytest.mark.parametrize("case", list(NOTES))
def test_judged_ends_the_stale_line_of_a_kind_with_the_note_for_that_kind(
    case: str,
) -> None:
    """team-map-provenance#TC-120, and #AC-23 as a mechanism: the first row is the case, two
    stale entries in one file, one of the exempt kind and one of the other, a note given for the
    first kind. A note ends the line of every stale entry of its kind and no other, adds no line,
    and leaves the segment as it is; every line without one is today's."""
    accepted, notes, lines, segment = NOTES[case]
    judgement = accepted_findings.judge([], team_map_scope(), accepted or {})
    if notes is None:
        outcome = accepted_findings.judged(FILE, accepted, judgement)
    else:
        outcome = accepted_findings.judged(FILE, accepted, judgement, notes=notes)
    assert (outcome.lines, outcome.segment, outcome.wrote) == (lines, segment, False)


# --- the reader --------------------------------------------------------------------------------

ENTRY = (
    '{"check": "spec-check", "file": "AGENTS.md", "kind": "row-without-folder", '
    '"subject": "ledger", "count": 1}'
)


def _with(*entries: str) -> bytes:
    return ('{"format": 1, "entries": [' + ", ".join(entries) + "]}\n").encode()


# One file per defect a reader must refuse, each for a reason of its own.
DEFECTS: dict[str, bytes] = {
    "a a byte that is not UTF-8": _with(
        ENTRY.replace("ledger", "led\\u00e9ger")
    ).replace(b"\\u00e9", b"\xff"),
    "b not JSON": b'{"format": 1, "entries": [}\n',
    "c a list at the top": b"[]\n",
    "d a third top-level field": b'{"format": 1, "entries": [], "note": 1}\n',
    "e format 2": b'{"format": 2, "entries": []}\n',
    "f entries not a list": b'{"format": 1, "entries": {}}\n',
    "g an entry without subject": _with(ENTRY.replace('"subject": "ledger", ', "")),
    "h an entry with a sixth field": _with(
        ENTRY.replace('"count": 1', '"count": 1, "line": 3')
    ),
    "i a count of 0": _with(ENTRY.replace('"count": 1', '"count": 0')),
    "j a count of true": _with(ENTRY.replace('"count": 1', '"count": true')),
    "k a check lint": _with(ENTRY.replace('"spec-check"', '"lint"')),
    "l an empty file": _with(ENTRY.replace('"AGENTS.md"', '""')),
    "m count named twice": _with(ENTRY.replace('"count": 1', '"count": 1, "count": 1')),
    "n two entries with one key": _with(ENTRY, ENTRY),
    "q a reason that is no text": _with(
        ENTRY.replace('"count": 1', '"count": 1, "reason": 3')
    ),
    "r an empty reason": _with(ENTRY.replace('"count": 1', '"count": 1, "reason": ""')),
    "s a reason named twice": _with(
        ENTRY.replace('"count": 1', '"count": 1, "reason": "a", "reason": "b"')
    ),
    "t a reason of two lines": _with(
        ENTRY.replace('"count": 1', '"count": 1, "reason": "a\\nb"')
    ),
    "u a reason of blanks": _with(
        ENTRY.replace('"count": 1', '"count": 1, "reason": "   "')
    ),
}


def _refusal(folder: Path, place: Path) -> CouldNotMeasure:
    with pytest.raises(CouldNotMeasure) as raised:
        accepted_findings.read(folder, place)
    return raised.value


def test_a_file_the_reader_cannot_read_is_could_not_measure_for_a_reason_of_its_own(
    tmp_path: Path,
) -> None:
    """accepted-findings-baseline#TC-15 (a) to (o), and the control (p): an entry whose kind no
    check declares is read and kept, and nothing at the path means nothing is accepted."""
    reasons: dict[str, str] = {}
    for name, data in DEFECTS.items():
        folder = tmp_path / name.split(" ", 1)[0]
        folder.mkdir()
        place = accepted_findings.place(folder)
        place.write_bytes(data)
        problem = _refusal(folder, place)
        line = problem.render(folder)
        assert line.startswith(f"{FILE}") and ": could not measure: " in line, (
            name,
            line,
        )
        reasons[name] = problem.what
    folder = tmp_path / "o"
    folder.mkdir()
    accepted_findings.place(folder).mkdir()
    reasons["o a folder"] = _refusal(folder, accepted_findings.place(folder)).what
    assert len(reasons) == 20, sorted(reasons)
    assert len(set(reasons.values())) == len(reasons), reasons
    not_json = _refusal(tmp_path / "b", accepted_findings.place(tmp_path / "b"))
    assert not_json.line == 1, "the line JSON names"
    control = tmp_path / "p"
    control.mkdir()
    assert accepted_findings.read(control, accepted_findings.place(control)) is None
    place = accepted_findings.place(control)
    place.write_bytes(_with(ENTRY.replace("row-without-folder", "no-such-kind")))
    unknown = Key("spec-check", "AGENTS.md", "no-such-kind", "ledger")
    assert accepted_findings.read(control, place) == {unknown: 1}


def _nested_file() -> bytes:
    return b"[" * 200_000 + b"]" * 200_000


def _long_count_file() -> bytes:
    limit = sys.get_int_max_str_digits()
    if limit == 0:
        pytest.skip("this interpreter converts a whole number of any length: counted")
    return _with(ENTRY.replace('"count": 1', f'"count": {"1" * (limit + 1)}'))


# Two files the JSON reader stops on with an exception of its own, not a decode error: a document
# nested far deeper than the interpreter's recursion limit, and a count of more digits than the
# interpreter converts. Built by a call, so a skip is raised inside the case that needs it.
UNFINISHED: dict[str, Callable[[], bytes]] = {
    "nested 200000 deep": _nested_file,
    "a count of too many digits": _long_count_file,
}
# Three files that no case of `DEFECTS` holds. A file of zero bytes is not JSON, and `format` is
# the whole number 1, so `true` and `1.0` are not it, although Python calls each equal to 1.
REFUSED: dict[str, bytes] = {
    "a file of zero bytes": b"",
    "a format of true": b'{"format": true, "entries": []}\n',
    "a format of 1.0": b'{"format": 1.0, "entries": []}\n',
}


@pytest.mark.parametrize("name", list(UNFINISHED))
def test_a_file_the_json_reader_cannot_finish_is_could_not_measure(
    tmp_path: Path, name: str
) -> None:
    """accepted-findings-baseline#TC-15: each file raises an exception of its own in the JSON
    reader and is could not measure naming the file, as any other file the reader refuses is, and
    quoting no value of it."""
    place = accepted_findings.place(tmp_path)
    place.write_bytes(UNFINISHED[name]())
    line = _refusal(tmp_path, place).render(tmp_path)
    assert line.startswith(f"{FILE}: could not measure: "), line
    assert "\n" not in line and "[[[" not in line and "1111" not in line, line


@pytest.mark.parametrize("name", list(REFUSED))
def test_a_file_of_zero_bytes_and_a_format_that_is_not_the_whole_number_1_are_refused(
    tmp_path: Path, name: str
) -> None:
    """accepted-findings-baseline#TC-15: the three refusals no other case holds, each could not
    measure naming the file, and the two formats for the reason that format 2 is refused for."""
    place = accepted_findings.place(tmp_path)
    place.write_bytes(REFUSED[name])
    problem = _refusal(tmp_path, place)
    line = problem.render(tmp_path)
    assert line.startswith(FILE) and ": could not measure: " in line, line
    if name != "a file of zero bytes":
        other = tmp_path / "other"
        other.mkdir()
        format_2 = accepted_findings.place(other)
        format_2.write_bytes(DEFECTS["e format 2"])
        assert problem.what == _refusal(other, format_2).what


# --- the serializer ----------------------------------------------------------------------------

ENTRIES = {
    LEDGER: 1,
    Key("spec-check", "AGENTS.md", "repo-unmapped", "pay\x1bments"): 2,
    Key("brief-check", S3_SHOWN, "path-without-repository", "lager-ö/notes.md"): 1,
    Key("brief-check", S3_SHOWN, "no-scratch", "Write scope"): 1,
}
# Design 2's form, written out: two fields at the top, one entry per line, sorted by check, file,
# kind and subject, every byte ASCII, LF line ends and one final newline.
EXPECTED = (
    "{\n"
    '  "format": 1,\n'
    '  "entries": [\n'
    f'    {{"check": "brief-check", "file": "{S3_SHOWN}", "kind": "no-scratch", '
    '"subject": "Write scope", "count": 1},\n'
    f'    {{"check": "brief-check", "file": "{S3_SHOWN}", "kind": "path-without-repository", '
    '"subject": "lager-\\u00f6/notes.md", "count": 1},\n'
    '    {"check": "spec-check", "file": "AGENTS.md", "kind": "repo-unmapped", '
    '"subject": "pay\\u001bments", "count": 2},\n'
    '    {"check": "spec-check", "file": "AGENTS.md", "kind": "row-without-folder", '
    '"subject": "ledger", "count": 1}\n'
    "  ]\n"
    "}\n"
).encode("ascii")


def test_one_set_of_entries_gives_one_byte_sequence(tmp_path: Path) -> None:
    """accepted-findings-baseline#TC-32, with a read back of the written bytes"""
    ordered = dict(sorted(ENTRIES.items()))
    backward = dict(reversed(sorted(ENTRIES.items())))
    assert list(backward) != list(ordered), "the two orders must differ"
    written = accepted_findings.serialized(backward)
    assert written == accepted_findings.serialized(ordered) == EXPECTED
    assert all(byte < 0x80 for byte in written)
    assert b"\r" not in written and written.endswith(b"}\n")
    assert (
        accepted_findings.serialized({}) == b'{\n  "format": 1,\n  "entries": []\n}\n'
    )
    place = accepted_findings.place(tmp_path)
    place.write_bytes(written)
    assert accepted_findings.read(tmp_path, place) == ENTRIES
    assert json.loads(written) == {
        "format": 1,
        "entries": [
            {
                "check": k.check,
                "file": k.file,
                "kind": k.kind,
                "subject": k.subject,
                "count": n,
            }
            for k, n in ordered.items()
        ],
    }


# --- the reason of an accepted finding ----------------------------------------------------------

WHY = "the ledger's folder comes with its first release"


def _because(key: Key, reason: str) -> Key:
    return Key(key.check, key.file, key.kind, key.subject, reason)


def test_a_reason_is_read_with_its_entry_and_written_back_as_it_was(
    tmp_path: Path,
) -> None:
    """The entry's reason, a letter beyond ASCII and a quote in it, survives a read and a write; an
    entry without one is written as before, so a file that holds no reason keeps its bytes."""
    reason = 'the folder "ledger" comes sp\u00e4ter'
    entries = {
        _because(key, reason) if key == LEDGER else key: count
        for key, count in ENTRIES.items()
    }
    data = accepted_findings.serialized(entries)
    assert data == EXPECTED.replace(
        b'"subject": "ledger", "count": 1}',
        b'"subject": "ledger", "count": 1, '
        b'"reason": "the folder \\"ledger\\" comes sp\\u00e4ter"}',
    )
    place = accepted_findings.place(tmp_path)
    place.write_bytes(data)
    held = accepted_findings.read(tmp_path, place)
    assert held is not None
    assert held == ENTRIES, "a reason is no part of the key"
    assert [key.reason for key in held if key == LEDGER] == [reason]
    assert accepted_findings.serialized(held) == data


def test_a_merge_keeps_the_reason_of_a_key_the_run_finds_again() -> None:
    """In the run's scope and outside it, also when the count changes; a key that the file does
    not hold gets none, and one that the run no longer finds goes with its reason."""
    scope = accepted_findings.spec_check_scope("AGENTS.md", None, ())
    outside = Key("brief-check", S3_SHOWN, "no-scratch", "Write scope", "agreed")
    gone = Key("spec-check", "AGENTS.md", "row-without-folder", "press", "old")
    fresh = Key("spec-check", "AGENTS.md", "repo-unmapped", "payments")
    accepted = {_because(LEDGER, WHY): 1, outside: 1, gone: 1}
    done = accepted_findings.merge([LEDGER, LEDGER, fresh], scope, accepted)
    assert {key: (key.reason, count) for key, count in done.entries.items()} == {
        LEDGER: (WHY, 2),
        outside: ("agreed", 1),
        fresh: ("", 1),
    }


def test_judge_gives_the_reason_of_each_finding_the_file_accepts() -> None:
    """One per finding handed in, in its order: empty for a finding without a reason and for one
    that is new, a key found more often than accepted included."""
    scope = accepted_findings.spec_check_scope("AGENTS.md", None, ())
    bare = Key("spec-check", "AGENTS.md", "repo-unmapped", "payments")
    accepted = {_because(LEDGER, WHY): 1, bare: 1}
    judgement = accepted_findings.judge([bare, LEDGER], scope, accepted)
    assert judgement.reasons == ("", WHY)
    twice = accepted_findings.judge([LEDGER, LEDGER], scope, accepted)
    assert (twice.pre_existing, twice.reasons) == ((False, False), ("", ""))


# --- running the checks and reading what they print ---------------------------------------------

PRE = accepted_findings.PRE_EXISTING
# The words of the two empty-input lines: no repository in the workspace, and, in a run that names
# a spec, no row in its Services table.
NO_REPOSITORY = "could not measure: the workspace holds no service repository"
NO_SERVICE = f"{DESIGN}: could not measure: the Services table lists no service"
NOT_JSON = b'{"format": 1, "entries": [\n'
TASK_6 = "### Task 6: Touch payments"


def run_cli(capsys: pytest.CaptureFixture[str], *argv: str) -> Run:
    """The CLI in process. A refusal by the parser comes back as its exit code with its message
    on stderr, so a case run before a flag exists fails on what it asserts."""
    try:
        code = main(list(argv))
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else 2
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def spec_run(
    capsys: pytest.CaptureFixture[str], ws: Path, *extra: str, spec: bool = False
) -> Run:
    """`spec-check --workspace <ws>`, with `--spec <spec>` of B0 when `spec`."""
    named = ["--spec", str(spec_of(ws))] if spec else []
    return run_cli(capsys, "spec-check", "--workspace", str(ws), *named, *extra)


def printed(line: str) -> Printed:
    match = FINDING_RE.fullmatch(line)
    assert match is not None, line
    return Printed(
        match["file"],
        int(match["line"]),
        match["severity"],
        match["kind"],
        match["subject"],
    )


def pre_existing(run: Run) -> list[Printed]:
    """The `pre-existing:` lines, each read as the finding line it carries."""
    return [
        printed(line.removeprefix(PRE)) for line in run.lines if line.startswith(PRE)
    ]


def opened_with(run: Run, word: str) -> list[str]:
    return [line for line in run.lines if line.startswith(f"{word}: ")]


def shape(found: Iterable[Printed]) -> list[tuple[str, str, str, str]]:
    return [(item.file, item.severity, item.kind, item.subject) for item in found]


def accept_printed(place: Path, run: Run, check: str) -> None:
    """Write, by hand, a file at `place` that accepts every finding line `run` printed, counted
    per key: values copied from what the run printed, never invented."""
    counts = Counter(
        (check, item.file, item.kind, item.subject) for item in run.findings
    )
    assert counts, f"the run printed no finding to accept: {run.out}"
    entries = [
        {"check": c, "file": f, "kind": k, "subject": s, "count": n}
        for (c, f, k, s), n in sorted(counts.items())
    ]
    text = json.dumps({"format": 1, "entries": entries}, indent=2) + "\n"
    place.write_text(text, encoding="utf-8", newline="\n")


def write_entries(place: Path, *keys: Key) -> None:
    """A valid file written by hand, each of `keys` accepted once."""
    entries = [
        {
            "check": k.check,
            "file": k.file,
            "kind": k.kind,
            "subject": k.subject,
            "count": 1,
        }
        for k in keys
    ]
    text = json.dumps({"format": 1, "entries": entries}, indent=2) + "\n"
    place.write_text(text, encoding="utf-8", newline="\n")


def without_repositories(ws: Path) -> None:
    """Every child's `.git` removed, the team map's rows kept: a workspace of no repository."""
    for child in CHILDREN:
        _remove_tree(ws / child / ".git")


def two_lines_above(path: Path, line: str) -> None:
    insert_lines(path, line, ["", ""])


# --- spec-check judged by the file --------------------------------------------------------------


def test_the_life_of_one_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TS-01: TC-02, then TC-01, then payments' row restored, then
    TC-09, each from the tree the one before left. TC-01 is report 4.11's cheap verification."""
    ws = copy_three_service(tmp_path)
    map_file = ws / MAP_FILE
    ledger = (MAP_SHOWN, "MAJOR", "row-without-folder", "ledger")
    add_ledger_row(map_file)
    # accepted-findings-baseline#TC-02. Guard: without the flag the ledger finding sets exit 1.
    plain = spec_run(capsys, ws)
    assert (plain.code, shape(plain.findings)) == (1, [ledger]), plain.out
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out + wrote.err
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 0, judged.out + judged.err
    assert (judged.findings, shape(pre_existing(judged))) == ([], [ledger])
    assert "0 blocker(s), 0 major(s)" in judged.scan
    assert judged.scan.endswith(f"; baseline {FILE}: 1 pre-existing, 0 stale ---")
    # accepted-findings-baseline#TC-01. Guard: without the flag both are finding lines.
    remove_team_row(map_file, "payments")
    payments = (MAP_SHOWN, "MAJOR", "repo-unmapped", "payments")
    plain = spec_run(capsys, ws)
    assert (plain.code, sorted(shape(plain.findings))) == (1, [payments, ledger])
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 1, judged.out
    assert shape(pre_existing(judged)) == [ledger]
    assert shape(judged.findings) == [payments]
    assert "0 blocker(s), 1 major(s)" in judged.scan
    assert judged.scan.endswith(f"; baseline {FILE}: 1 pre-existing, 0 stale ---")
    # payments' row restored: the accepted finding alone again.
    insert_lines(map_file, LEDGER_ROW, [TEAM_ROWS["payments"]])
    judged = spec_run(capsys, ws, "--baseline")
    assert (judged.code, judged.findings) == (0, []), judged.out
    # accepted-findings-baseline#TC-09: the accepted finding fixed.
    plant_line(map_file, LEDGER_ROW, [])
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 0, judged.out
    assert opened_with(judged, "stale") == [
        f"stale: {MAP_SHOWN}: row-without-folder: ledger (accepted 1, found 0)"
    ]
    assert (judged.findings, pre_existing(judged)) == ([], [])
    assert judged.scan.endswith(f"; baseline {FILE}: 0 pre-existing, 1 stale ---")


def test_an_accepted_finding_that_moved_stays_pre_existing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-03"""
    ws = copy_three_service(tmp_path)
    map_file = ws / MAP_FILE
    add_ledger_row(map_file)
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    (written,) = wrote.findings
    two_lines_above(map_file, TEAM_MAP_BEGIN)
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 0, judged.out
    (moved,) = pre_existing(judged)
    assert moved.line == written.line + 2, (written, moved)


def test_a_duplicate_id_is_keyed_without_the_line_its_subject_carries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-04"""
    ws = copy_three_service(tmp_path)
    map_file = ws / MAP_FILE
    first, _ = repeat_line(map_file, TEAM_ROWS["billing"])
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    (written,) = wrote.findings
    assert written.subject == f"billing (first at line {first})", written
    two_lines_above(map_file, TEAM_MAP_BEGIN)
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 0, judged.out
    (moved,) = pre_existing(judged)
    assert moved.subject == f"billing (first at line {first + 2})", moved
    assert moved.subject != written.subject


def test_a_finding_whose_severity_the_run_raises_stays_pre_existing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-05"""
    ws = copy_three_service(tmp_path)
    remove_team_row(ws / MAP_FILE, "billing")
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    assert shape(wrote.findings) == [(MAP_SHOWN, "MAJOR", "repo-unmapped", "billing")]
    judged = spec_run(capsys, ws, "--baseline", spec=True)
    assert judged.code == 1, judged.out
    (raised,) = pre_existing(judged)
    assert (raised.severity, raised.kind, raised.subject) == (
        "BLOCKER",
        "repo-unmapped",
        "billing",
    )
    assert judged.findings, "the spec's own findings print as finding lines"
    assert ("repo-unmapped", "billing") not in {
        (item.kind, item.subject) for item in judged.findings
    }


def test_a_key_found_more_often_than_accepted_prints_every_finding_as_new(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-08"""
    ws = copy_three_service(tmp_path)
    spec = spec_of(ws)
    plant_task_6(spec)
    wrote = spec_run(capsys, ws, "--write-baseline", spec=True)
    assert wrote.code == 0, wrote.out
    insert_lines(
        spec / "tasks.md",
        "## Streams",
        [
            "### Task 7: Touch payments again",
            "",
            "- **Repository:** payments",
            "- **Write scope:** payments/src/, payments/.scratch/S4/ (scratch)",
            "- **Contracts:** produces none; consumes none; changes none",
            "- **Stream:** S4",
            "",
        ],
    )
    judged = spec_run(capsys, ws, "--baseline", spec=True)
    assert judged.code == 1, judged.out
    assert pre_existing(judged) == []
    repeated = [item for item in judged.findings if item.kind == "task-repo-not-node"]
    assert shape(repeated) == [(TASKS, "BLOCKER", "task-repo-not-node", "payments")] * 2
    assert repeated[0].line != repeated[1].line


# One entry per case, equal to the ledger finding in every part of the key but the one it is named
# for. The file takes part only where a run reads more than one file, so its case runs with `--spec`.
SPEC_NEAR_MISSES: dict[str, tuple[Key, bool]] = {
    "kind": (Key("spec-check", MAP_SHOWN, "repo-unmapped", "ledger"), False),
    "subject": (
        Key("spec-check", MAP_SHOWN, "row-without-folder", "payments"),
        False,
    ),
    "file": (Key("spec-check", DESIGN, "row-without-folder", "ledger"), True),
}


@pytest.mark.parametrize("part", list(SPEC_NEAR_MISSES))
def test_a_spec_check_finding_that_differs_from_an_entry_in_one_part_of_the_key_is_new(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], part: str
) -> None:
    """accepted-findings-baseline#AC-03: the kind, the subject and the file each take part in
    matching. The entry is in the run's scope, so it is printed as stale, which shows it was
    judged and not skipped. Control: the entry equal in all four parts accepts the finding, so
    only the one part made the difference."""
    near, with_spec = SPEC_NEAR_MISSES[part]
    ledger = [(MAP_SHOWN, "row-without-folder", "ledger")]
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    write_entries(ws / FILE, MAP_LEDGER)
    control = spec_run(capsys, ws, "--baseline", spec=with_spec)
    assert (control.code, control.findings) == (0, []), control.out
    assert [(i.file, i.kind, i.subject) for i in pre_existing(control)] == ledger
    write_entries(ws / FILE, near)
    judged = spec_run(capsys, ws, "--baseline", spec=with_spec)
    assert judged.code == 1, judged.out
    assert [(i.file, i.kind, i.subject) for i in judged.findings] == ledger
    assert pre_existing(judged) == []
    assert opened_with(judged, "stale") == [
        f"stale: {near.file}: {near.kind}: {near.subject} (accepted 1, found 0)"
    ]
    assert judged.scan.endswith(f"; baseline {FILE}: 0 pre-existing, 1 stale ---")


def test_every_finding_of_a_run_lies_in_its_own_scope(tmp_path: Path) -> None:
    """accepted-findings-baseline#TC-10 (i): plants put a finding on the team map, the design,
    the tasks, a brief and a `--flows` document; each of the five files holds one, which is the
    guard against an empty population."""
    ws = copy_three_service(tmp_path)
    spec = spec_of(ws)
    add_ledger_row(ws / MAP_FILE)
    repeat_line(spec / "design.md", "| orders | touched | 1 |")
    plant_task_6(spec)
    plant_line(
        spec / "briefs" / BRIEFS[2], "- Repository: billing", ["- Repository: ledger"]
    )
    flows = ws / ORDER_PLACED
    _write_lines(flows, [*_lines(flows), "", "contract: C9 v1 -> billing"])
    report = spec_check.check(ws, spec, [flows])
    scope = report.scope
    assert scope is not None, report.unmeasured
    keys = [spec_check.key_of(finding, ws) for finding in report.findings]
    assert [key for key in keys if not scope.holds(key)] == []
    files = {key.file for key in keys}
    assert {MAP_SHOWN, DESIGN, TASKS, S3_SHOWN, ORDER_PLACED} <= files, files


def test_a_run_neither_matches_nor_prints_an_entry_outside_its_scope(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-11"""
    ws = copy_three_service(tmp_path)
    other = Key("spec-check", ".specs/other-spec/design.md", "contract-not-drawn", "C9")
    briefed = Key("brief-check", S3_SHOWN, "no-scratch", "Write scope")
    write_entries(ws / FILE, other, briefed)
    judged = spec_run(capsys, ws, "--baseline", spec=True)
    assert judged.code == 0, judged.out
    assert not [
        line for line in judged.lines if "other-spec" in line or "no-scratch" in line
    ]
    assert judged.scan.endswith(f"; baseline {FILE}: 0 pre-existing, 0 stale ---")
    own = Key("spec-check", DESIGN, "contract-not-drawn", "C9")
    write_entries(ws / FILE, other, briefed, own)
    judged = spec_run(capsys, ws, "--baseline", spec=True)
    assert judged.code == 0, judged.out
    assert opened_with(judged, "stale") == [
        f"stale: {DESIGN}: contract-not-drawn: C9 (accepted 1, found 0)"
    ]


def test_with_no_file_every_finding_is_new(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-12"""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    plain = spec_run(capsys, ws)
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == plain.code == 1, judged.out
    assert judged.findings == plain.findings
    assert shape(judged.findings) == [
        (MAP_SHOWN, "MAJOR", "row-without-folder", "ledger")
    ]
    assert judged.scan.endswith(f"; baseline {FILE}: absent, every finding is new ---")
    assert not (ws / FILE).exists()


def test_without_either_flag_the_file_changes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-13 (a), spec-check's row"""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    before = spec_run(capsys, ws, spec=True)
    wrote = spec_run(capsys, ws, "--write-baseline", spec=True)
    assert wrote.code == 0 and (ws / FILE).is_file(), wrote.out
    after = spec_run(capsys, ws, spec=True)
    assert before.code == 1, before.out
    assert (after.code, after.out, after.err) == (before.code, before.out, before.err)


def test_a_file_that_is_not_json_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-16"""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    plain = spec_run(capsys, ws)
    assert (plain.code, len(plain.findings)) == (1, 1), plain.out
    (ws / FILE).write_bytes(NOT_JSON)
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 2, judged.out
    assert judged.lines[0].startswith(FILE) and "could not measure" in judged.lines[0]
    assert (judged.findings, pre_existing(judged)) == ([], [])
    assert opened_with(judged, "stale") == []
    assert "usage:" not in judged.err


@pytest.mark.parametrize("name", [*UNFINISHED, *REFUSED])
def test_a_file_the_reader_refuses_ends_a_run_as_could_not_measure_and_is_never_replaced(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """accepted-findings-baseline#TC-16 and #TC-26 for the five files of `UNFINISHED` and
    `REFUSED`: judged or written, the run exits 2 on the file's own could-not-measure line and
    never on the crash handler's, and the file is left as it was. A file of zero bytes is a file,
    not nothing at the path."""
    data = UNFINISHED[name]() if name in UNFINISHED else REFUSED[name]
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    (ws / FILE).write_bytes(data)
    for flag in ("--baseline", "--write-baseline"):
        run = spec_run(capsys, ws, flag)
        assert run.code == 2, (flag, run.out)
        first = run.lines[0]
        assert first.startswith(FILE) and ": could not measure: " in first, (
            flag,
            first,
        )
        assert "unexpected" not in run.out and "Traceback" not in run.err, (
            flag,
            run.err,
        )
        assert (run.findings, pre_existing(run)) == ([], []), (flag, run.out)
    assert (ws / FILE).read_bytes() == data


def test_a_file_linked_from_outside_the_workspace_is_never_opened(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-17: skipped where no symlink can be made, counted, never a
    pass."""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    outside = tmp_path / "outside"
    outside.mkdir()
    write_entries(outside / FILE, MAP_LEDGER)
    try:
        (ws / FILE).symlink_to(outside / FILE)
    except OSError as error:
        pytest.skip(
            f"no file symlinks here ({type(error).__name__}): counted, never a pass"
        )
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 2, judged.out
    assert judged.lines[0].startswith(f"{FILE}: could not measure: "), judged.lines[0]
    assert "not opened" in judged.lines[0]
    assert pre_existing(judged) == []


def _no_design(ws: Path) -> None:
    (spec_of(ws) / "design.md").unlink()


def _no_section(ws: Path) -> None:
    (spec_of(ws) / "design.md").write_text(
        "# Design\n\nNo multi-service section.\n", encoding="utf-8", newline="\n"
    )


def _nothing_to_read(ws: Path) -> None:
    for child in CHILDREN:
        _remove_tree(ws / child)
    _header_only(ws / MAP_FILE, "| Service |")


SPEC_CHECK_EXIT_2: dict[str, tuple[Callable[[Path], None], bool]] = {
    "a no design": (_no_design, True),
    "b no section": (_no_section, True),
    "d nothing read and nothing found": (_nothing_to_read, False),
}


@pytest.mark.parametrize("case", list(SPEC_CHECK_EXIT_2))
def test_a_run_that_could_not_measure_is_not_judged_by_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    """accepted-findings-baseline#TC-18 (a), (b), (d), spec-check's rows. The unreadable file is
    the guard: read first, it would have named itself."""
    ws = copy_three_service(tmp_path)
    plant, spec = SPEC_CHECK_EXIT_2[case]
    plant(ws)
    (ws / FILE).write_bytes(NOT_JSON)
    plain = spec_run(capsys, ws, spec=spec)
    judged = spec_run(capsys, ws, "--baseline", spec=spec)
    assert (plain.code, judged.code) == (2, 2), judged.out
    assert judged.lines[0] == plain.lines[0]
    assert not [line for line in judged.lines if FILE in line]


def test_a_workspace_of_no_repository_stays_could_not_measure_when_every_finding_is_accepted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-19. Guard: without the flag the run exits 1 with its
    finding lines."""
    ws = copy_three_service(tmp_path)
    without_repositories(ws)
    plain = spec_run(capsys, ws)
    assert plain.code == 1, plain.out
    assert {item.kind for item in plain.findings} == {"row-without-folder"}
    accept_printed(ws / FILE, plain, "spec-check")
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 2, judged.out
    assert judged.lines[0].startswith(NO_REPOSITORY), judged.lines[0]
    assert not [line for line in judged.lines if "row-without-folder" in line]
    rows = len(plain.findings)
    assert judged.scan.endswith(f"; baseline {FILE}: {rows} pre-existing, 0 stale ---")


def test_a_spec_of_no_service_stays_could_not_measure_when_every_finding_is_accepted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-20. Guard: without the flag the run exits 1 with its
    brief-service-unknown and graph-table-mismatch lines."""
    ws = copy_three_service(tmp_path)
    _header_only(spec_of(ws) / "design.md", "| Service |")
    plain = spec_run(capsys, ws, spec=True)
    assert plain.code == 1, plain.out
    kinds = {item.kind for item in plain.findings}
    assert {"brief-service-unknown", "graph-table-mismatch"} <= kinds, kinds
    accept_printed(ws / FILE, plain, "spec-check")
    judged = spec_run(capsys, ws, "--baseline", spec=True)
    assert judged.code == 2, judged.out
    assert judged.lines[0] == NO_SERVICE
    assert (judged.findings, pre_existing(judged)) == ([], [])


def test_a_workspace_of_no_repository_with_one_new_finding_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-19, the row with a finding the file does not accept: new
    findings are judged before the empty-input rule, so the run exits 1 and prints every finding
    as it would anywhere. Guard: a file that accepts every finding of this input ends it at exit 2
    (the case above)."""
    ws = copy_three_service(tmp_path)
    without_repositories(ws)
    plain = spec_run(capsys, ws)
    assert plain.code == 1 and len(plain.findings) >= 2, plain.out
    *accepted, new = plain.findings
    write_entries(
        ws / FILE, *(Key("spec-check", i.file, i.kind, i.subject) for i in accepted)
    )
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 1, judged.out
    assert judged.findings == [new]
    assert pre_existing(judged) == accepted
    assert not [line for line in judged.lines if "could not measure" in line]
    assert judged.scan.endswith(
        f"; baseline {FILE}: {len(accepted)} pre-existing, 0 stale ---"
    )


def test_a_run_that_ends_at_exit_2_over_an_empty_input_prints_no_stale_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-19, with an entry the run does not find: the run counts the
    entry on its scan line, and prints its one could-not-measure line and nothing else, no stale
    line among it. Guard: the next case prints the stale line of an entry like this one."""
    ws = copy_three_service(tmp_path)
    without_repositories(ws)
    plain = spec_run(capsys, ws)
    keys = [Key("spec-check", i.file, i.kind, i.subject) for i in plain.findings]
    assert keys, plain.out
    ghost = Key("spec-check", MAP_SHOWN, "row-without-folder", "ghost")
    write_entries(ws / FILE, *keys, ghost)
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 2, judged.out
    assert judged.lines[0].startswith(NO_REPOSITORY), judged.lines[0]
    assert opened_with(judged, "stale") == []
    assert (judged.findings, pre_existing(judged)) == ([], [])
    assert judged.scan.endswith(
        f"; baseline {FILE}: {len(keys)} pre-existing, 1 stale ---"
    )


def test_a_run_prints_its_pre_existing_and_its_stale_lines_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-01 and #TC-09 in one run: an accepted finding still found and
    an entry no longer found print both lines, the pre-existing one first and each above the scan
    line, and neither sets the exit code."""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    ghost = Key("spec-check", MAP_SHOWN, "row-without-folder", "ghost")
    write_entries(ws / FILE, MAP_LEDGER, ghost)
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 0, judged.out
    old = [at for at, line in enumerate(judged.lines) if line.startswith(PRE)]
    stale = [at for at, line in enumerate(judged.lines) if line.startswith("stale: ")]
    assert len(old) == len(stale) == 1, judged.out
    assert old[0] < stale[0] < judged.lines.index(judged.scan)
    assert shape(pre_existing(judged)) == [
        (MAP_SHOWN, "MAJOR", "row-without-folder", "ledger")
    ]
    assert opened_with(judged, "stale") == [
        f"stale: {MAP_SHOWN}: row-without-folder: ghost (accepted 1, found 0)"
    ]
    assert judged.scan.endswith(f"; baseline {FILE}: 1 pre-existing, 1 stale ---")


# --- spec-check writing the file -----------------------------------------------------------------


def _expected_file(team_map: str) -> bytes:
    return (
        "{\n"
        '  "format": 1,\n'
        '  "entries": [\n'
        f'    {{"check": "spec-check", "file": "{team_map}", "kind": "repo-unmapped", '
        '"subject": "payments", "count": 1},\n'
        f'    {{"check": "spec-check", "file": "{team_map}", "kind": "row-without-folder", '
        '"subject": "ledger", "count": 1}\n'
        "  ]\n"
        "}\n"
    ).encode("ascii")


# The four places the team map's table can be: the parent or the specs layout, each with the
# table in the map file `.ai/team-map.md` or, in the old layout, in `AGENTS.md`
# (team-map-on-demand-lookup). The accepted-findings file belongs in the tracked location in all
# four, never beside the map file in `.ai/`.
WRITE_LAYOUTS: dict[str, tuple[bool, bool]] = {
    "parent": (False, False),
    "specs": (True, False),
    "parent, table in AGENTS.md": (False, True),
    "specs, table in AGENTS.md": (True, True),
}


@pytest.mark.parametrize("layout", list(WRITE_LAYOUTS))
def test_a_write_holds_each_finding_of_the_run_and_a_judge_then_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """accepted-findings-baseline#TC-22 (a) the parent layout, (b) the specs layout; (c) and (d)
    the same with the table in `AGENTS.md`, the layout before the map file. The file is written
    in the tracked location, its keys name the file the table is in, and nothing is written
    beside the map file. In (c) and (d) no service's freshness can be measured, so the write
    writes nothing and exits 2 (team-map-provenance#AC-22)."""
    ws = copy_three_service(tmp_path)
    specs, old = WRITE_LAYOUTS[layout]
    if old:
        to_old_layout(ws)
    tracked = ws
    if specs:
        to_specs_layout(ws)
        tracked = ws / "specs"
    table = tracked / ("AGENTS.md" if old else MAP_FILE)
    team_map = table.relative_to(ws).as_posix()
    add_ledger_row(table)
    remove_team_row(table, "payments")
    plain = spec_run(capsys, ws)
    wrote = spec_run(capsys, ws, "--write-baseline")
    shown = FILE if tracked == ws else f"specs/{FILE}"
    if old:
        # The old layout keeps no digests, so the write says first that it could not measure
        # the freshness of each service of the table's file, prints no finding and no baseline
        # segment, writes nothing and exits 2; the judged run then finds no file, so both
        # findings are new and it exits 1 (team-map-provenance#R-15, team-map-provenance#R2-16).
        old_layout = reason_text(provenance.Reason.OLD_LAYOUT)
        services = "orders, billing, shipping, ledger"
        first = could_not_measure((services, old_layout), file=team_map)
        assert (wrote.code, wrote.lines[0], wrote.findings) == (2, first, []), wrote.out
        assert "; baseline" not in wrote.scan, wrote.out
        assert not (tracked / FILE).exists()
        assert not (tracked / MAP_FILE.parent / FILE).exists()
        judged = spec_run(capsys, ws, "--baseline")
        assert (judged.code, judged.lines[0]) == (1, first), judged.out
        assert len(plain.findings) == 2, plain.out
        assert (judged.findings, pre_existing(judged)) == (plain.findings, [])
        assert judged.scan.endswith(
            f"; baseline {shown}: absent, every finding is new ---"
        )
        return
    assert wrote.code == 0, wrote.out + wrote.err
    assert wrote.findings == plain.findings and len(plain.findings) == 2, plain.out
    assert wrote.scan.endswith(
        f"; baseline {shown} written: 2 for this run, 0 dropped, 0 kept ---"
    )
    assert (tracked / FILE).read_bytes() == _expected_file(team_map)
    assert not (tracked / MAP_FILE.parent / FILE).exists()
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 0, judged.out
    assert (len(judged.findings), len(pre_existing(judged))) == (0, 2)


def test_a_write_replaces_its_own_scope_and_keeps_every_other_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-23 (a) the write, (b) the refresh after the fix (an
    alternative flow: a scope with no finding)"""
    ws = copy_three_service(tmp_path)
    map_file = ws / MAP_FILE
    remove_team_row(map_file, "payments")
    briefed = Key("brief-check", S3_SHOWN, "no-scratch", "Write scope")
    other = Key("spec-check", ".specs/other-spec/design.md", "contract-not-drawn", "C9")
    own = Key("spec-check", DESIGN, "contract-not-drawn", "C9")
    write_entries(ws / FILE, briefed, other, MAP_LEDGER, own)
    wrote = spec_run(capsys, ws, "--write-baseline", spec=True)
    assert wrote.code == 0, wrote.out + wrote.err
    payments = Key("spec-check", MAP_SHOWN, "repo-unmapped", "payments")
    assert accepted_findings.read(ws, ws / FILE) == {briefed: 1, other: 1, payments: 1}
    # Sorted by key, as the file is: `.ai/team-map.md` before `.specs/...`.
    assert opened_with(wrote, "dropped") == [
        f"dropped: {MAP_SHOWN}: row-without-folder: ledger (accepted 1, found 0)",
        f"dropped: {DESIGN}: contract-not-drawn: C9 (accepted 1, found 0)",
    ]
    assert wrote.scan.endswith(" written: 1 for this run, 2 dropped, 2 kept ---")
    insert_lines(map_file, TEAM_MAP_END, [TEAM_ROWS["payments"]])
    refreshed = spec_run(capsys, ws, "--write-baseline", spec=True)
    assert refreshed.code == 0, refreshed.out
    assert accepted_findings.read(ws, ws / FILE) == {briefed: 1, other: 1}
    assert refreshed.scan.endswith(" written: 0 for this run, 1 dropped, 2 kept ---")


def give_reason(place: Path, subject: str, reason: str) -> None:
    """A person's edit by hand: `reason` in the one entry of `subject`."""
    data = json.loads(place.read_text(encoding="utf-8"))
    (entry,) = [entry for entry in data["entries"] if entry["subject"] == subject]
    entry["reason"] = reason
    place.write_text(json.dumps(data) + "\n", encoding="utf-8", newline="\n")


def below(run: Run, opening: str) -> str:
    """The last of the indented lines below the one line of `run` that opens with `opening`: a
    finding's note comes first."""
    (at,) = [n for n, line in enumerate(run.lines) if line.startswith(opening)]
    indented = list(takewhile(lambda line: line.startswith("  "), run.lines[at + 1 :]))
    assert indented, run.out
    return indented[-1]


def test_spec_check_prints_the_reason_below_its_finding_and_a_write_keeps_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The life of one reason: written by hand, printed by a judged run, kept by a write, and named
    once more when its finding is gone, by a judged run and by the write that drops it. The
    control is the same run without a reason: the same lines but that one."""
    ws = copy_three_service(tmp_path)
    map_file = ws / MAP_FILE
    add_ledger_row(map_file)
    assert spec_run(capsys, ws, "--write-baseline").code == 0
    plain = spec_run(capsys, ws, "--baseline")
    give_reason(ws / FILE, "ledger", WHY)
    told = f"  accepted because: {WHY}"
    judged = spec_run(capsys, ws, "--baseline")
    assert judged.code == 0, judged.out + judged.err
    assert below(judged, PRE) == told
    assert [line for line in judged.lines if line != told] == plain.lines
    assert spec_run(capsys, ws, "--write-baseline").code == 0
    assert below(spec_run(capsys, ws, "--baseline"), PRE) == told
    plant_line(map_file, LEDGER_ROW, [])
    assert below(spec_run(capsys, ws, "--baseline"), "stale: ") == told
    assert below(spec_run(capsys, ws, "--write-baseline"), "dropped: ") == told
    assert accepted_findings.read(ws, ws / FILE) == {}


SPEC_CHECK_E1: dict[str, tuple[Callable[[Path], None], bool]] = {
    "a no design": (_no_design, True),
    "b no section": (_no_section, True),
    "d no design and no file": (_no_design, False),
}


@pytest.mark.parametrize("case", list(SPEC_CHECK_E1))
def test_a_write_refused_by_the_runs_own_exit_2_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    """accepted-findings-baseline#TC-24 (a), (b), (d), spec-check's rows"""
    ws = copy_three_service(tmp_path)
    plant, with_file = SPEC_CHECK_E1[case]
    plant(ws)
    if with_file:
        write_entries(ws / FILE, MAP_LEDGER)
    recorded = (ws / FILE).read_bytes() if with_file else None
    plain = spec_run(capsys, ws, spec=True)
    wrote = spec_run(capsys, ws, "--write-baseline", spec=True)
    assert (plain.code, wrote.code) == (2, 2), wrote.out
    assert wrote.lines[0] == plain.lines[0]
    if recorded is None:
        assert not (ws / FILE).exists()
    else:
        assert (ws / FILE).read_bytes() == recorded


def test_a_write_over_a_workspace_of_no_repository_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-25. Guard: without the flag the run exits 1 with its
    finding lines."""
    ws = copy_three_service(tmp_path)
    without_repositories(ws)
    plain = spec_run(capsys, ws)
    assert (plain.code, bool(plain.findings)) == (1, True), plain.out
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 2, wrote.out
    assert wrote.lines[0].startswith(NO_REPOSITORY), wrote.lines[0]
    assert wrote.findings == []
    assert not (ws / FILE).exists()


def test_a_write_over_a_file_that_cannot_be_read_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-26"""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    (ws / FILE).write_bytes(NOT_JSON)
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 2, wrote.out
    assert (
        wrote.lines[0].startswith(f"{FILE}:") and "could not measure" in wrote.lines[0]
    )
    assert (ws / FILE).read_bytes() == NOT_JSON


def test_a_write_the_system_refuses_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-27: skipped where this process can still write a read-only
    file (a root user), counted, never a pass."""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    place = ws / FILE
    write_entries(place, Key("spec-check", MAP_SHOWN, "repo-unmapped", "payments"))
    recorded = place.read_bytes()
    place.chmod(stat.S_IREAD)
    try:
        if os.access(place, os.W_OK):
            pytest.skip("this process writes a read-only file (a root user): counted")
        wrote = spec_run(capsys, ws, "--write-baseline")
    finally:
        place.chmod(stat.S_IREAD | stat.S_IWRITE)
    assert wrote.code == 2, wrote.out
    assert wrote.lines[0].startswith(f"{FILE}: could not measure: "), wrote.lines[0]
    assert place.read_bytes() == recorded


def test_both_flags_together_are_refused_before_anything_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-28 (a), spec-check's row"""
    ws = copy_three_service(tmp_path)
    (ws / FILE).write_bytes(NOT_JSON)
    both = spec_run(capsys, ws, "--baseline", "--write-baseline")
    assert both.code == 2, both.out
    assert "not allowed with" in both.err, both.err
    assert "--baseline" in both.err and "--write-baseline" in both.err
    assert FILE not in both.out
    assert (ws / FILE).read_bytes() == NOT_JSON


def test_two_writes_of_one_run_give_one_byte_sequence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-33"""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    assert spec_run(capsys, ws, "--write-baseline").code == 0
    first = (ws / FILE).read_bytes()
    assert spec_run(capsys, ws, "--write-baseline").code == 0
    assert (ws / FILE).read_bytes() == first


def test_a_subject_holding_a_control_character_is_keyed_by_its_raw_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-41. Guard: without the flag the moved run exits 1 with the
    finding line."""
    ws = copy_three_service(tmp_path)
    spec = spec_of(ws)
    heading, bullet = plant_task_6(spec, "pay\x1bments")
    wrote = spec_run(capsys, ws, "--write-baseline", spec=True)
    assert wrote.code == 0, wrote.out
    data = (ws / FILE).read_bytes()
    assert all(byte < 0x80 for byte in data) and b"\x1b" not in data
    assert b"pay\\u001bments" in data
    two_lines_above(spec / "tasks.md", TASK_6)
    plain = spec_run(capsys, ws, spec=True)
    assert plain.code == 1 and len(plain.findings) == 1, plain.out
    judged = spec_run(capsys, ws, "--baseline", spec=True)
    assert (judged.code, judged.findings) == (0, []), judged.out
    (moved,) = pre_existing(judged)
    assert moved.line == heading + 2
    assert moved.subject == f"{TASKS}:{bullet + 2}: unprintable value", moved
    lines = _lines(spec / "tasks.md")
    at = lines.index(TASK_6)
    _write_lines(spec / "tasks.md", [*lines[:at], *lines[at + 7 :]])
    assert line_of(
        spec / "tasks.md", "## Streams"
    )  # the block is gone, the file still reads
    fixed = spec_run(capsys, ws, "--baseline", spec=True)
    assert fixed.code == 0, fixed.out
    assert opened_with(fixed, "stale") == [
        f"stale: {TASKS}: task-repo-not-node: unprintable value (accepted 1, found 0)"
    ]
    assert "\x1b" not in fixed.out + fixed.err


# --- spec-check, the file and the workspace scan's freshness ------------------------------------
# Each case builds W2 or B0 at test time, W2 with a real `service-index --write`, and makes the
# file with a real `spec-check --write-baseline` (team-map-provenance#AC-23,
# team-map-provenance#AC-24).

# team-map-provenance's STALE-NOTE: the end of the stale line of a changed-since-read entry.
STALE_NOTE = (
    "; it still accepts the next changed-since-read finding of this service until "
    "--write-baseline writes the accepted-findings file again"
)


def orders_accepted_then_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> Path:
    """W2 with orders' OpenAPI document edited and its finding written into the file by the scan
    (positive precondition: the one entry is orders' `changed-since-read`, keyed by the service),
    one more entry written by hand that no run finds, then a real `service-index --write`, after
    which orders reads unchanged."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    bumped(ws)
    place = ws / FILE
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    assert accepted_findings.read(ws, place) == {EXEMPT_ORDERS: 1}
    write_entries(place, EXEMPT_ORDERS, OTHER_GHOST)
    # Accepted: the edit changed orders' stamp, which a write follows only when it names the
    # service (team-project-collaboration design C3).
    written = ["service-index", "--workspace", str(ws), "--write", "--accept", "orders"]
    assert main(written) == 0
    capsys.readouterr()
    return ws


def test_an_accepted_changed_since_read_entry_after_the_next_write_is_stale_with_the_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-111 (team-map-provenance#AC-23): orders' entry, whose finding the
    write cleared, prints as stale and its line ends with the note that it still accepts orders'
    next finding; the other entry's stale line is today's, with nothing after it; exit 0."""
    ws = orders_accepted_then_written(tmp_path, capsys)
    run = spec_run(capsys, ws, "--baseline")
    stale = [
        f"stale: {MAP_SHOWN}: {EXEMPT}: orders (accepted 1, found 0){STALE_NOTE}",
        f"stale: {MAP_SHOWN}: {OTHER}: ghost (accepted 1, found 0)",
    ]
    segment = f"; baseline {FILE}: 0 pre-existing, 2 stale ---"
    scan = scan_line(0, 2, (2, 0, 0)).removesuffix(" ---") + segment
    tail = [provenance.BLIND_SPOT, spec_check.WORKSPACE_ONLY]
    assert (run.code, run.lines, run.err) == (0, [*stale, scan, *tail], ""), run.out


def test_a_plain_write_holds_orders_and_its_accepted_entry_stays_matched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-project-collaboration#TC-63 with an accepted-findings file (CH-33): W2 with orders'
    OpenAPI document edited and its `changed-since-read` finding accepted by the file, then a
    plain `service-index --write`, which names no service with `--accept`. The write exits 0 and
    holds orders, so the finding is still there and the file's entry still matches it: it prints
    after `pre-existing:`, no stale line names orders, exit 0. The control is TC-111's write,
    which accepts orders and leaves that entry stale."""
    ws = freshness_workspace(tmp_path, capsys, "two-service")
    bumped(ws)
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    assert accepted_findings.read(ws, ws / FILE) == {EXEMPT_ORDERS: 1}
    assert main(["service-index", "--workspace", str(ws), "--write"]) == 0
    assert "held, your clone differs" in capsys.readouterr().out
    run = spec_run(capsys, ws, "--baseline")
    assert run.code == 0, run.out
    assert [(p.kind, p.subject) for p in pre_existing(run)] == [
        (EXEMPT, "orders: orders/openapi.yaml (edited)")
    ], run.out
    assert run.findings == [], run.out
    assert not [line for line in opened_with(run, "stale") if "orders" in line], run.out


def reversioned(ws: Path, old: str, new: str) -> None:
    """team-map-provenance#P-edit once more: the one `version: <old>` of orders' OpenAPI
    document made `version: <new>`, which keeps the document well formed."""
    path = ws / "orders" / "openapi.yaml"
    text = path.read_text(encoding="utf-8")
    assert text.count(f"version: {old}") == 1, text
    changed = text.replace(f"version: {old}", f"version: {new}")
    path.write_text(changed, encoding="utf-8", newline="\n")


def test_a_stale_changed_since_read_entry_accepts_the_next_finding_until_a_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-map-provenance#TC-112 (team-map-provenance#AC-23, team-map-provenance#R-11): from
    team-map-provenance#TC-111's state, (1) orders' document edited again: its finding prints
    after `pre-existing:`, no stale line names orders, exit 0. (2) The team map and the file
    written again: the file's write drops orders' entry, and orders' next finding is new,
    exit 1."""
    ws = orders_accepted_then_written(tmp_path, capsys)
    finding = (EXEMPT, "orders: orders/openapi.yaml (edited)")
    reversioned(ws, "v2", "v3")
    again = spec_run(capsys, ws, "--baseline")
    assert again.code == 0, again.out
    assert [(p.kind, p.subject) for p in pre_existing(again)] == [finding], again.out
    assert again.findings == [], again.out
    assert not [line for line in opened_with(again, "stale") if "orders" in line]
    # Accepted, as in `orders_accepted_then_written` (team-project-collaboration design C3).
    written = ["service-index", "--workspace", str(ws), "--write", "--accept", "orders"]
    assert main(written) == 0
    capsys.readouterr()
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    dropped = f"dropped: {MAP_SHOWN}: {EXEMPT}: orders"
    assert [line for line in wrote.lines if line.startswith(dropped)], wrote.out
    reversioned(ws, "v3", "v4")
    last = spec_run(capsys, ws, "--baseline")
    assert last.code == 1, last.out
    assert [(p.kind, p.subject) for p in last.findings] == [finding], last.out
    assert pre_existing(last) == [], last.out


@pytest.mark.parametrize("option", ["--baseline", "--write-baseline"])
def test_a_run_that_names_a_spec_leaves_an_accepted_changed_since_read_entry_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], option: str
) -> None:
    """team-map-provenance#TC-113 and team-map-provenance#TC-114 (team-map-provenance#AC-24):
    B0 with the line `Test command: uv run pytest` appended to orders' `AGENTS.md`, which holds
    no such line, a part the readers take (team-map-provenance#CH-39), its finding written into
    the file by the scan (positive precondition), and one more entry for the same file written
    by hand, which no run finds. With `--spec`, `--baseline` prints one stale line, the other entry's, and no
    line holds `changed-since-read`; `--write-baseline` keeps orders' entry and drops the other,
    so the write did replace its scope. Both exit 0."""
    ws = copy_three_service(tmp_path)
    appended(ws / "orders" / "AGENTS.md", UV_COMMAND_LINE)
    place = ws / FILE
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    assert accepted_findings.read(ws, place) == {EXEMPT_ORDERS: 1}
    write_entries(place, EXEMPT_ORDERS, OTHER_GHOST)
    run = spec_run(capsys, ws, option, spec=True)
    assert run.code == 0, run.out
    ghost = f"{MAP_SHOWN}: {OTHER}: ghost (accepted 1, found 0)"
    if option == "--baseline":
        assert opened_with(run, "stale") == [f"stale: {ghost}"], run.out
        assert not [line for line in run.lines if EXEMPT in line], run.out
    else:
        assert accepted_findings.read(ws, place) == {EXEMPT_ORDERS: 1}
        assert opened_with(run, "dropped") == [f"dropped: {ghost}"], run.out


# --- brief-check judged by the file and writing it -----------------------------------------------

S4_SCOPE = (
    "- Write scope: shipping/src/labels/, shipping/tests/labels/, "
    "shipping/.scratch/S4/ (scratch)"
)
NO_SCRATCH = ("BLOCKER", "no-scratch", "Write scope")


def brief_run(
    capsys: pytest.CaptureFixture[str], ws: Path, name: str, *extra: str
) -> Run:
    """`brief-check <brief> --workspace <ws>` on one of B0's briefs."""
    return run_cli(
        capsys, "brief-check", str(brief_path(ws, name)), "--workspace", str(ws), *extra
    )


def no_scratch(ws: Path, name: str, scope: str) -> None:
    plant_line(brief_path(ws, name), scope, [scope.removesuffix(" (scratch)")])


def without_service(ws: Path) -> None:
    """The billing brief with no Service section: an ordinary brief, no verdict."""
    brief = brief_path(ws, BRIEFS[2])
    lines = _lines(brief)
    start = lines.index("## Service")
    end = next(at for at in range(start + 1, len(lines)) if lines[at].startswith("## "))
    _write_lines(brief, [*lines[:start], *lines[end:]])


def kinds_of(found: Iterable[Printed]) -> list[tuple[str, str, str]]:
    return [(item.severity, item.kind, item.subject) for item in found]


LAYOUTS = ["parent", "specs", "parent, table in AGENTS.md", "specs, table in AGENTS.md"]


def in_layout(ws: Path, layout: str) -> tuple[Path, str]:
    """B0 in `layout`: the folder that holds the accepted-findings file, and the prefix the paths
    printed under it carry. The specs layout moves the team map and the spec into a specs
    repository, and the file goes with them. "table in AGENTS.md" is the layout before the map
    file (team-map-on-demand-lookup): the table back in `AGENTS.md`, the file's place unchanged."""
    if layout.endswith("table in AGENTS.md"):
        to_old_layout(ws)
    if layout.startswith("parent"):
        return ws, ""
    to_specs_layout(ws)
    return ws / "specs", "specs/"


def s3_in(tracked: Path) -> Path:
    """B0's billing brief, under the folder that holds the team map in either layout."""
    return tracked / SPEC / "briefs" / BRIEFS[2]


def without_scratch(brief: Path) -> None:
    """The billing brief's Write scope with no `(scratch)` marker: one `no-scratch` finding."""
    plant_line(brief, S3_SCOPE, [S3_SCOPE.removesuffix(" (scratch)")])


def brief_run_on(
    capsys: pytest.CaptureFixture[str], ws: Path, brief: Path, *extra: str
) -> Run:
    """`brief-check <brief> --workspace <ws>` on a brief at any path."""
    return run_cli(capsys, "brief-check", str(brief), "--workspace", str(ws), *extra)


def brief_scan(run: Run) -> str:
    (scan,) = [line for line in run.lines if line.startswith("--- brief-check: ")]
    return scan


def test_a_brief_is_judged_only_by_its_own_entries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-06 (a) another brief's same finding is new, (b) the brief's
    own is pre-existing"""
    ws = copy_three_service(tmp_path)
    no_scratch(ws, BRIEFS[2], S3_SCOPE)
    no_scratch(ws, BRIEFS[3], S4_SCOPE)
    wrote = brief_run(capsys, ws, BRIEFS[2], "--write-baseline")
    assert wrote.code == 0, wrote.out + wrote.err
    other = brief_run(capsys, ws, BRIEFS[3], "--baseline")
    assert other.code == 1, other.out
    assert [(item.file, *kinds_of([item])[0]) for item in other.findings] == [
        (S4_SHOWN, *NO_SCRATCH)
    ]
    assert pre_existing(other) == []
    own = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert (own.code, own.findings) == (0, []), own.out
    assert kinds_of(pre_existing(own)) == [NO_SCRATCH]


def test_brief_check_prints_the_reason_below_its_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A control character in the reason never reaches the terminal, and a letter beyond ASCII
    prints as `?`, as in every printed line."""
    ws = copy_three_service(tmp_path)
    no_scratch(ws, BRIEFS[2], S3_SCOPE)
    assert brief_run(capsys, ws, BRIEFS[2], "--write-baseline").code == 0
    subject = NO_SCRATCH[2]
    give_reason(ws / FILE, subject, "agreed sp\u00e4ter")
    judged = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert (judged.code, judged.findings) == (0, []), judged.out + judged.err
    assert below(judged, PRE) == "  accepted because: agreed sp?ter"
    give_reason(ws / FILE, subject, "agreed\x1b[2J")
    judged = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert below(judged, PRE) == "  accepted because: unprintable value"


def test_a_lookup_bullet_naming_a_service_with_no_row_is_accepted_like_any_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-06 (b) with the team-map lookup bullet
    (team-map-on-demand-lookup#TC-59): its `lookup-service-unknown` finding is keyed by the
    service the command names, like any finding of the brief, so a person can accept it, and a
    bullet moved down two lines stays pre-existing. Guard: without the flag the brief exits 1 on
    that one finding."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, BRIEFS[2])
    ghost = f"{LOOKUP_FIELD}`{LOOKUP_COMMAND} --service ghost`"
    plant_line(brief, S3_LOOKUP, [ghost])
    unknown = ("BLOCKER", "lookup-service-unknown", "ghost")
    plain = brief_run(capsys, ws, BRIEFS[2])
    assert (plain.code, kinds_of(plain.findings)) == (1, [unknown]), plain.out
    wrote = brief_run(capsys, ws, BRIEFS[2], "--write-baseline")
    assert wrote.code == 0, wrote.out + wrote.err
    (written,) = wrote.findings
    key = Key("brief-check", S3_SHOWN, "lookup-service-unknown", "ghost")
    assert accepted_findings.read(ws, ws / FILE) == {key: 1}
    two_lines_above(brief, "## Service")
    judged = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert (judged.code, judged.findings) == (0, []), judged.out
    (moved,) = pre_existing(judged)
    assert (moved.severity, moved.kind, moved.subject) == unknown
    assert moved.line == written.line + 2, (written, moved)


BRIEF_NEAR_MISSES: dict[str, Key] = {
    "kind": Key("brief-check", S3_SHOWN, "missing-field", "Write scope"),
    "subject": Key("brief-check", S3_SHOWN, "no-scratch", "Contracts"),
}


@pytest.mark.parametrize("part", list(BRIEF_NEAR_MISSES))
def test_a_brief_check_finding_that_differs_from_an_entry_in_one_part_of_the_key_is_new(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], part: str
) -> None:
    """accepted-findings-baseline#AC-03, brief-check's row: the kind and the subject each take part
    in matching (a brief is the one file of its run). The entry is in the run's scope, so it is
    printed as stale. Control: the entry equal in all four parts accepts the finding."""
    near = BRIEF_NEAR_MISSES[part]
    ws = copy_three_service(tmp_path)
    no_scratch(ws, BRIEFS[2], S3_SCOPE)
    write_entries(ws / FILE, Key("brief-check", S3_SHOWN, *NO_SCRATCH[1:]))
    control = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert (control.code, control.findings) == (0, []), control.out
    assert kinds_of(pre_existing(control)) == [NO_SCRATCH]
    write_entries(ws / FILE, near)
    judged = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert judged.code == 1, judged.out
    assert kinds_of(judged.findings) == [NO_SCRATCH]
    assert pre_existing(judged) == []
    assert opened_with(judged, "stale") == [
        f"stale: {S3_SHOWN}: {near.kind}: {near.subject} (accepted 1, found 0)"
    ]


def test_without_either_flag_the_file_changes_no_brief_check_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-13 (b), brief-check's row"""
    ws = copy_three_service(tmp_path)
    no_scratch(ws, BRIEFS[2], S3_SCOPE)
    before = brief_run(capsys, ws, BRIEFS[2])
    wrote = brief_run(capsys, ws, BRIEFS[2], "--write-baseline")
    assert wrote.code == 0 and (ws / FILE).is_file(), wrote.out
    after = brief_run(capsys, ws, BRIEFS[2])
    assert before.code == 1, before.out
    assert (after.code, after.out, after.err) == (before.code, before.out, before.err)


def test_a_brief_with_no_verdict_is_not_judged_by_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-18 (c), brief-check's row: the unreadable file is the guard"""
    ws = copy_three_service(tmp_path)
    without_service(ws)
    (ws / FILE).write_bytes(NOT_JSON)
    plain = brief_run(capsys, ws, BRIEFS[2])
    judged = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert (plain.code, judged.code) == (2, 2), judged.out
    assert judged.lines[0] == plain.lines[0]
    assert not [line for line in judged.lines if FILE in line]


def test_a_brief_judged_by_the_file_fails_only_on_what_it_adds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-21"""
    ws = copy_three_service(tmp_path)
    no_scratch(ws, BRIEFS[2], S3_SCOPE)
    wrote = brief_run(capsys, ws, BRIEFS[2], "--write-baseline")
    assert wrote.code == 0, wrote.out
    plant_line(
        brief_path(ws, BRIEFS[2]),
        S3_CONTRACTS,
        ["- Contracts: produces C2; consumes C1@v2 (changed)"],
    )
    judged = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert judged.code == 1, judged.out
    assert [(item.file, *kinds_of([item])[0]) for item in pre_existing(judged)] == [
        (S3_SHOWN, *NO_SCRATCH)
    ]
    assert kinds_of(judged.findings) == [("BLOCKER", "unpinned-contract", "C2")]
    scan = next(line for line in judged.lines if line.startswith("--- brief-check: "))
    assert scan.startswith("--- brief-check: 1 blocker(s);"), scan
    assert scan.endswith(f"; baseline {FILE}: 1 pre-existing, 0 stale ---"), scan


def test_a_brief_write_refused_by_no_verdict_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-24 (c), brief-check's row"""
    ws = copy_three_service(tmp_path)
    without_service(ws)
    write_entries(ws / FILE, Key("brief-check", S3_SHOWN, *NO_SCRATCH[1:]))
    recorded = (ws / FILE).read_bytes()
    plain = brief_run(capsys, ws, BRIEFS[2])
    wrote = brief_run(capsys, ws, BRIEFS[2], "--write-baseline")
    assert (plain.code, wrote.code) == (2, 2), wrote.out
    assert wrote.lines[0] == plain.lines[0]
    assert (ws / FILE).read_bytes() == recorded


def test_both_flags_on_a_brief_are_refused_before_anything_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-28 (b), brief-check's row"""
    ws = copy_three_service(tmp_path)
    (ws / FILE).write_bytes(NOT_JSON)
    both = brief_run(capsys, ws, BRIEFS[2], "--baseline", "--write-baseline")
    assert both.code == 2, both.out
    assert "not allowed with" in both.err, both.err
    assert FILE not in both.out
    assert (ws / FILE).read_bytes() == NOT_JSON


@pytest.mark.parametrize("check", ["brief-check", "spec-check"])
def test_each_check_that_shares_the_two_options_prints_its_help(
    capsys: pytest.CaptureFixture[str], check: str
) -> None:
    """The help texts `--baseline` and `--write-baseline` share between brief-check and
    spec-check render in each check's `--help`, which exits 0 and names both options: a text
    argparse cannot format (a lone `%`) would end `--help` with an error. No wording is
    asserted."""
    run = run_cli(capsys, check, "--help")
    assert (run.code, run.err) == (0, ""), run.err
    assert "--baseline" in run.out and "--write-baseline" in run.out, run.out


def test_the_top_level_help_renders_every_subcommands_one_line_help(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The top-level `--help` expands each subcommand's own one-line help, which no command's
    own `--help` renders: a text argparse cannot format (a lone `%`) in one of them ends it
    with an error. It exits 0 with nothing on stderr and lists a line for each of the two
    checks. No wording is asserted."""
    run = run_cli(capsys, "--help")
    assert (run.code, run.err) == (0, ""), run.err
    lines = run.out.splitlines()
    for name in ("brief-check", "spec-check"):
        assert any(line.startswith(f"    {name} ") for line in lines), run.out


def test_a_subject_that_prints_otherwise_is_kept_and_matched_by_its_raw_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-29 (a) a non-ASCII path, (b) a path holding a control
    character, whose printed form carries a line that moves. Guard: without the flag the
    moved run of (b) exits 1 with the finding line."""
    ws = copy_three_service(tmp_path)
    brief = brief_path(ws, BRIEFS[2])
    cite_in_files(brief, "lager-ö/notes.md")
    wrote = brief_run(capsys, ws, BRIEFS[2], "--write-baseline")
    assert wrote.code == 0, wrote.out
    assert kinds_of(wrote.findings) == [
        ("BLOCKER", "path-without-repository", "lager-?/notes.md")
    ]
    data = (ws / FILE).read_bytes()
    assert all(byte < 0x80 for byte in data)
    assert b"lager-\\u00f6/notes.md" in data and b"lager-?/notes.md" not in data
    judged = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert (judged.code, judged.findings) == (0, []), judged.out
    assert kinds_of(pre_existing(judged)) == kinds_of(wrote.findings)
    # (b), on a fresh copy
    ws = copy_three_service(tmp_path / "b")
    brief = brief_path(ws, BRIEFS[2])
    line = cite_in_files(brief, "billing/src/notes\x1b[31m.md")
    wrote = brief_run(capsys, ws, BRIEFS[2], "--write-baseline")
    assert wrote.code == 0, wrote.out
    data = (ws / FILE).read_bytes()
    assert b"\\u001b" in data and b"\x1b" not in data
    two_lines_above(brief, _lines(brief)[line - 1])
    plain = brief_run(capsys, ws, BRIEFS[2])
    moved = f"{S3_SHOWN}:{line + 2}"
    assert plain.code == 1, plain.out
    assert [item.line for item in plain.findings] == [line + 2]
    judged = brief_run(capsys, ws, BRIEFS[2], "--baseline")
    assert (judged.code, judged.findings) == (0, []), judged.out
    (accepted,) = pre_existing(judged)
    assert (accepted.line, accepted.subject) == (
        line + 2,
        f"{moved}: unprintable value",
    )
    assert "\x1b" not in judged.out + judged.err


# --- brief-check and the file, in both layouts ----------------------------------------------------
# The parent layout keeps the file in the workspace folder, the specs layout in the specs
# repository; a check that took the workspace folder for the tracked location would pass the first.


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_brief_judged_by_a_file_that_cannot_be_read_is_could_not_measure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """accepted-findings-baseline#TC-16, brief-check's row, in both layouts. Guard: without the
    flag the run exits 1 with its finding line."""
    ws = copy_three_service(tmp_path)
    tracked, prefix = in_layout(ws, layout)
    brief = s3_in(tracked)
    without_scratch(brief)
    plain = brief_run_on(capsys, ws, brief)
    assert (plain.code, kinds_of(plain.findings)) == (1, [NO_SCRATCH]), plain.out
    (tracked / FILE).write_bytes(NOT_JSON)
    judged = brief_run_on(capsys, ws, brief, "--baseline")
    assert judged.code == 2, judged.out
    first = judged.lines[0]
    assert first.startswith(f"{prefix}{FILE}:") and "could not measure" in first, first
    assert (judged.findings, pre_existing(judged)) == ([], [])
    assert opened_with(judged, "stale") == []
    assert "baseline" not in brief_scan(judged)
    assert "usage:" not in judged.err


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_brief_judged_with_no_file_has_every_finding_new(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """accepted-findings-baseline#TC-12, brief-check's row, in both layouts: nothing is accepted,
    and the run writes no file. Guard: without the flag the exit and the finding are the same."""
    ws = copy_three_service(tmp_path)
    tracked, prefix = in_layout(ws, layout)
    brief = s3_in(tracked)
    without_scratch(brief)
    plain = brief_run_on(capsys, ws, brief)
    judged = brief_run_on(capsys, ws, brief, "--baseline")
    assert judged.code == plain.code == 1, judged.out
    assert kinds_of(judged.findings) == kinds_of(plain.findings) == [NO_SCRATCH]
    assert pre_existing(judged) == []
    expected = f"; baseline {prefix}{FILE}: absent, every finding is new ---"
    assert brief_scan(judged).endswith(expected)
    assert list(ws.rglob(FILE)) == []


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_brief_write_over_a_file_that_cannot_be_read_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """accepted-findings-baseline#TC-26, brief-check's row, in both layouts: exit 2, the file's
    own line, no finding, and the file as it was."""
    ws = copy_three_service(tmp_path)
    tracked, prefix = in_layout(ws, layout)
    brief = s3_in(tracked)
    without_scratch(brief)
    (tracked / FILE).write_bytes(NOT_JSON)
    wrote = brief_run_on(capsys, ws, brief, "--write-baseline")
    assert wrote.code == 2, wrote.out
    first = wrote.lines[0]
    assert first.startswith(f"{prefix}{FILE}:") and "could not measure" in first, first
    assert wrote.findings == []
    assert (tracked / FILE).read_bytes() == NOT_JSON


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_brief_write_replaces_its_own_brief_and_keeps_every_other_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """accepted-findings-baseline#TC-23, brief-check's row, in both layouts: the write replaces the
    entries of the one brief it read, and keeps another brief's, the other check's, and a twin of
    the brief's finding that differs from it in its check alone. The file is read back as plain
    fields, since a comparison of keys would hide a part the keys ignore."""
    ws = copy_three_service(tmp_path)
    tracked, prefix = in_layout(ws, layout)
    brief = s3_in(tracked)
    without_scratch(brief)
    s3 = f"{prefix}{S3_SHOWN}"
    finding = Key("brief-check", s3, *NO_SCRATCH[1:])
    kept = (
        Key("brief-check", f"{prefix}{SPEC}/briefs/{BRIEFS[3]}", *NO_SCRATCH[1:]),
        Key("spec-check", s3, *NO_SCRATCH[1:]),
        Key("spec-check", f"{prefix}{MAP_SHOWN}", "row-without-folder", "ledger"),
        Key("spec-check", f"{prefix}{DESIGN}", "contract-not-drawn", "C9"),
    )
    write_entries(
        tracked / FILE, *kept, Key("brief-check", s3, "missing-field", "Rules file")
    )
    wrote = brief_run_on(capsys, ws, brief, "--write-baseline")
    assert wrote.code == 0, wrote.out + wrote.err
    assert kinds_of(wrote.findings) == [NO_SCRATCH]
    assert opened_with(wrote, "dropped") == [
        f"dropped: {s3}: missing-field: Rules file (accepted 1, found 0)"
    ]
    assert brief_scan(wrote).endswith(
        f"; baseline {prefix}{FILE} written: 1 for this run, 1 dropped, {len(kept)} kept ---"
    )
    rows = json.loads((tracked / FILE).read_text(encoding="utf-8"))["entries"]
    written = sorted((r["check"], r["file"], r["kind"], r["subject"]) for r in rows)
    expected = sorted((k.check, k.file, k.kind, k.subject) for k in (*kept, finding))
    assert written == expected
    assert {r["count"] for r in rows} == {1}
    judged = brief_run_on(capsys, ws, brief, "--baseline")
    assert (judged.code, judged.findings) == (0, []), judged.out
    assert kinds_of(pre_existing(judged)) == [NO_SCRATCH]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_brief_entry_the_run_no_longer_finds_is_printed_as_stale(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """accepted-findings-baseline#TC-09, brief-check's row, in both layouts: an accepted finding
    the brief no longer has is printed as stale and does not set the exit code."""
    ws = copy_three_service(tmp_path)
    tracked, prefix = in_layout(ws, layout)
    s3 = f"{prefix}{S3_SHOWN}"
    write_entries(tracked / FILE, Key("brief-check", s3, *NO_SCRATCH[1:]))
    judged = brief_run_on(capsys, ws, s3_in(tracked), "--baseline")
    assert judged.code == 0, judged.out
    assert opened_with(judged, "stale") == [
        f"stale: {s3}: no-scratch: Write scope (accepted 1, found 0)"
    ]
    assert (judged.findings, pre_existing(judged)) == ([], [])
    expected = f"; baseline {prefix}{FILE}: 0 pre-existing, 1 stale ---"
    assert brief_scan(judged).endswith(expected)


# --- no shipped skill writes the file ------------------------------------------------------------

WRITE_BASELINE = "--write-baseline"
UV = 'uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit'


def printed_commands(text: str) -> list[str]:
    """Every printed command of a markdown text, as `tests/test_printed_commands.py` reads them."""
    return [
        element.text
        for element in _printed_elements(text)
        if _is_printed_command(element)
    ]


# The two texts that tell an agent to run the checks: the scan must read their commands.
RUNNERS = (
    "plugins/core/skills/plan-critic/SKILL.md",
    "plugins/orchestration/skills/orchestrate/references/multi-service-streams.md",
)


# The scan's surface, asserted in numbers. The floors sit a little below what the walk found when
# they were set (the test prints both counts under `-s`).
# They are floors and not exact counts, so deleting a skill on purpose does not turn the suite
# red, while a walk that reads a fraction of `plugins/` does. Lower one only after reading why
# the count fell.
MIN_MARKDOWN_FILES = 200
MIN_PRINTED_COMMANDS = 100


@pytest.mark.whole_surface
def test_no_printed_command_of_a_shipped_skill_writes_the_file() -> None:
    """accepted-findings-baseline#TC-30: the planted positive first; then every markdown file
    under `plugins/`, walked with no git, with the counts of files and printed commands scanned
    beside the zero and a floor under each, and the two texts that run the checks among the files
    whose commands were read."""
    plant = (
        "```bash\n"
        f'{UV} spec-check --workspace "<absolute workspace folder>" {WRITE_BASELINE}\n'
        "```\n"
    )
    planted = printed_commands(plant)
    assert [command for command in planted if WRITE_BASELINE in command] == planted
    assert len(planted) == 1
    files = sorted(_walked(REPO_ROOT / "plugins", frozenset({".md"})))
    commands = {relative: printed_commands(_read(relative)) for relative in files}
    scanned = sum(len(found) for found in commands.values())
    print(f"\nprinted commands scanned: {scanned} in {len(files)} markdown files")
    assert len(files) >= MIN_MARKDOWN_FILES and scanned >= MIN_PRINTED_COMMANDS, (
        f"the scan surface shrank: {scanned} printed commands in {len(files)} markdown files, "
        f"floors {MIN_PRINTED_COMMANDS} and {MIN_MARKDOWN_FILES}"
    )
    runs = {
        path
        for path, found in commands.items()
        if any("spec-check" in c for c in found)
    }
    assert set(RUNNERS) <= runs, (
        f"the scan missed a text that runs the checks: {sorted(runs)}"
    )
    writing = [
        f"{path}: {command}"
        for path, found in commands.items()
        for command in found
        if WRITE_BASELINE in command
    ]
    assert writing == []


def test_a_shortened_option_is_refused_and_never_writes_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """accepted-findings-baseline#TC-54: spec-check and brief-check take every option spelled
    out in full. argparse would otherwise read a prefix as the option it starts: `--write`,
    service-index's own write flag, as `--write-baseline`, which writes the file. The
    control: the full spelling writes it."""
    ws = copy_three_service(tmp_path)
    add_ledger_row(ws / MAP_FILE)
    brief = str(brief_path(ws, "S3-billing.md"))
    for argv in (
        ("spec-check", "--workspace", str(ws), "--write"),
        ("spec-check", "--workspace", str(ws), "--write-b"),
        ("spec-check", "--workspace", str(ws), "--base"),
        ("brief-check", brief, "--workspace", str(ws), "--write"),
        ("brief-check", brief, "--workspace", str(ws), "--base"),
    ):
        refused = run_cli(capsys, *argv)
        assert refused.code == 2, (argv, refused.out)
        assert "unrecognized arguments" in refused.err, (argv, refused.err)
        assert not (ws / FILE).exists(), argv
    shortened = run_cli(capsys, "spec-check", "--wo", str(ws))
    assert shortened.code == 2, shortened.out
    assert not (ws / FILE).exists()
    wrote = spec_run(capsys, ws, "--write-baseline")
    assert wrote.code == 0, wrote.out
    assert (ws / FILE).is_file()
