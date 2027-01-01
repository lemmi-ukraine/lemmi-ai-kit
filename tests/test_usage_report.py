"""`usage table` (`lemmi_ai_kit.usage_report`): the per-entity usage table of a window (Story 1,
kit-usage-analytics#AC-01 to kit-usage-analytics#AC-10; kit-usage-analytics#UC-03 steps 5 and 6), and kit-usage-analytics#TC-51 and kit-usage-analytics#TC-88.

WHAT KEEPS IT HONEST. Every case drives the real `main([...])` against real folders. The ledger is
written as JSON lines built by the ledger's own `session_record`, except in the token case at the
end: there the real extractor and the real `usage append` write it in a real git repository, and
two copies of it have capture's keys removed or a not-counted figure added. The learnings buffer
is Markdown, and the one case that records lessons runs the real `usage lessons` in a real git
repository. Each expected figure is counted by hand from the case text, and each case carries the
positive that shows its check can fire (a row it finds, a figure that would differ under the wrong
rule). Session ids and slugs are synthetic; kit skills are the shipped registry's, named by name.
"""

from __future__ import annotations

import datetime
import errno
import json
import os
import random
import re
import sys
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import cast

import pytest
from test_spec_check import (
    copy_three_service,
    imported_names,
    non_standard_imports,
    to_specs_layout,
)
from test_usage_ledger import (  # the usage cases' shared fixture and builders
    _NOT_ROOT,  # pyright: ignore[reportPrivateUsage]
    _append_argv,  # pyright: ignore[reportPrivateUsage]
    _buffer,  # pyright: ignore[reportPrivateUsage]
    _entry,  # pyright: ignore[reportPrivateUsage]
    _git_home,  # noqa: F401  # pyright: ignore[reportPrivateUsage, reportUnusedImport]
    _one_session,  # pyright: ignore[reportPrivateUsage]
    _repo,  # pyright: ignore[reportPrivateUsage]
    _run,  # pyright: ignore[reportPrivateUsage]
    _store_file,  # pyright: ignore[reportPrivateUsage]
    _tk_dict,  # pyright: ignore[reportPrivateUsage]
    _token_aggregate,  # pyright: ignore[reportPrivateUsage]
    _write,  # pyright: ignore[reportPrivateUsage]
)
from test_usage_team import (  # a FIFO's skip mark, and the guard against a read that waits
    _FIFOS,  # pyright: ignore[reportPrivateUsage]
    _within,  # pyright: ignore[reportPrivateUsage]
)
from test_usage_tokens import _mixed_window  # pyright: ignore[reportPrivateUsage]

from lemmi_ai_kit import usage_report, usage_sweep
from lemmi_ai_kit.manifest import load_manifest, repository_root
from lemmi_ai_kit.usage_ledger import (
    UNATTRIBUTED,
    LedgerRecord,
    ledger_path,
    parse_ledger_lines,
    record_problem,
    session_record,
)
from lemmi_ai_kit.usage_team import records_equal

_SINCE = "2027-01-04"
_UNTIL = "2027-01-17"
_DAY = "2027-01-08"


# --- builders -----------------------------------------------------------------------------------


def _id(name: str) -> str:
    """The shipped registry's id of a kit skill or command: the table reads the real registry."""
    registry = load_manifest().registry
    hit = registry.lookup(name, "skill") or registry.lookup(name, "command")
    assert hit is not None, name
    return hit.id


def _sid(number: int) -> str:
    return f"zzsession-{number:04d}"


def _rec(
    session: str,
    slug: str,
    *,
    day: str = _DAY,
    event: str = "close",
    measured: bool = True,
    counts: Mapping[str, object] | None = None,
    not_counted: Mapping[str, object] | None = None,
    at: str | None = None,
) -> LedgerRecord:
    return session_record(
        session=session,
        slug=slug,
        event=event,
        date=day,
        at=at or f"{day}T12:00:00Z",
        measured=measured,
        kit="0.0.0-test",
        cc=["9.9.1"],
        counts={} if counts is None else counts,
        not_counted={} if not_counted is None else not_counted,
    )


def _lesson(
    slug: str, entities: Sequence[str], key: str, day: str = _DAY
) -> LedgerRecord:
    return {
        "v": 1,
        "type": "lesson",
        "key": key,
        "slug": slug,
        "entryDate": day,
        "entities": list(entities),
        "derived": False,
        "at": f"{day}T13:00:00Z",
    }


def _loads(
    *,
    main: int = 0,
    agent: int = 0,
    workflow: int = 0,
    spans: Sequence[tuple[int, int, int]] = (),
) -> dict[str, object]:
    """One skill's entry of `kitUsage.skills`: its loads by source and its spans."""
    loads = {"operator": main, "agent": agent, "workflow": workflow}
    return {"loads": loads, "spans": [list(span) for span in spans]}


def _skill(
    skill: str,
    *,
    main: int = 0,
    agent: int = 0,
    workflow: int = 0,
    spans: Sequence[tuple[int, int, int]] = (),
) -> dict[str, object]:
    entry = _loads(main=main, agent=agent, workflow=workflow, spans=spans)
    return {"skills": {skill: entry}}


def _project(tmp_path: Path) -> Path:
    return _repo(tmp_path / "proj", ignores_usage=True)


def _ledger(folder: Path, *records: Mapping[str, object]) -> Path:
    return _write(
        ledger_path(folder), "".join(json.dumps(record) + "\n" for record in records)
    )


def _table(
    capsys: pytest.CaptureFixture[str],
    folder: Path,
    since: str = _SINCE,
    until: str = _UNTIL,
) -> list[str]:
    code, out = _run(
        capsys,
        [
            "usage",
            "table",
            "--project",
            str(folder),
            "--since",
            since,
            "--until",
            until,
        ],
    )
    assert code == 0, out
    return out


def _part(lines: Sequence[str], heading: str) -> list[str]:
    """The lines of one `###` part, its heading excluded."""
    start = lines.index(f"### {heading}")
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("### ")),
        len(lines),
    )
    return list(lines[start + 1 : end])


def _without_part(lines: Sequence[str], heading: str) -> list[str]:
    """The table without one `###` part: from its heading to the next part's heading."""
    start = lines.index(f"### {heading}")
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("### "))
    return [*lines[:start], *lines[end:]]


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _row(lines: Sequence[str], first: str) -> list[str]:
    """The one table row whose first cell is `first`."""
    found = [
        _cells(line)
        for line in lines
        if line.startswith("|") and _cells(line)[0] == first
    ]
    assert len(found) == 1, (first, found)
    return found[0]


def _coverage(lines: Sequence[str], start: str) -> str:
    found = [line for line in _part(lines, "Coverage") if line.startswith(start)]
    assert len(found) == 1, (start, found)
    return found[0]


def test_the_row_and_part_readers_find_what_they_name() -> None:
    """Guard: the readers every case leans on find a planted row and part, and refuse a miss."""
    lines = ["### A", "| x | 1 |", "| y | 2 |", "### B", "- z: 3"]
    assert _row(_part(lines, "A"), "y") == ["y", "2"]
    assert _part(lines, "B") == ["- z: 3"]
    with pytest.raises(AssertionError):
        _row(_part(lines, "A"), "z")


def test_the_table_has_exactly_the_seven_parts_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Design "The table": seven `###` parts, in order, Tokens between Context tables and
    Coverage, and no other heading."""
    folder = _project(tmp_path)
    _ledger(
        folder, _rec(_sid(1), "sample-task", counts=_skill(_id("orchestrate"), main=1))
    )
    headings = [line for line in _table(capsys, folder) if line.startswith("#")]
    assert headings == [
        "### Kit entities",
        "### Mandated skills",
        "### Never used",
        "### Unregistered names",
        "### Context tables",
        "### Tokens",
        "### Coverage",
    ]


# --- kit-usage-analytics#AC-01: an entity's row ---------------------------------------------------------------------

_SEVEN = ("aa-task", "bb-task", "cc-task", "dd-task", "ee-task", "ff-task", "gg-task")


def test_tc_66_a_skills_row_shows_uses_errors_median_span_tasks_and_lesson_tasks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-66: X in sessions of 7 tasks; uses main 5, agent 3, workflow 2; spans [3,60,0],
    [5,120,1], [9,600,0]; lessons of 2 of the 7 tasks name X (and one of a task outside them,
    which is no lesson-task of X). Counted by hand: uses 5, 3, 2; errors 1; median span 5 calls
    and 2.0 minutes (the mean would be 4.3); 7 tasks; 2 of 7 lesson-tasks, 29%."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    loads: list[dict[str, object]] = [
        _skill(x, main=1, workflow=1, spans=[(3, 60, 0)]),  # aa-task: 2 uses
        _skill(x, main=1, workflow=1, spans=[(5, 120, 1)]),  # bb-task: 2
        _skill(x, main=1, spans=[(9, 600, 0)]),  # cc-task: 1
        _skill(x, main=1),  # dd-task: 1
        _skill(x, main=1),  # ee-task: 1
        _skill(x, agent=1),  # ff-task: 1
        _skill(x, agent=2),  # gg-task: 2
    ]
    records: list[Mapping[str, object]] = [
        _rec(_sid(n), slug, counts=counts)
        for n, (slug, counts) in enumerate(zip(_SEVEN, loads, strict=True))
    ]
    records += [
        _lesson("aa-task", [x], "0000000000000001"),
        _lesson("cc-task", [x, "cc:Bash"], "0000000000000002"),
        _lesson("cc-task", [x], "0000000000000003"),  # one task, two lessons
        _lesson("outside-task", [x], "0000000000000004"),  # not one of X's tasks
    ]
    _ledger(folder, *records)

    row = _row(_part(_table(capsys, folder), "Kit entities"), x)

    assert row == [
        x,
        "orchestrate",
        "5",
        "3",
        "2",
        "1",
        "5 calls, 2.0 min",
        "7: aa-task (2), bb-task (2), cc-task (1), dd-task (1), ee-task (1), ff-task (1), "
        "gg-task (2)",
        "2 of 7 tasks (29%)",
    ]
    assert "4.3" not in " ".join(row)


def test_tc_67_ten_tasks_are_all_named_and_the_eleventh_is_counted_as_one_more(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-67: X in 10 tasks gives 10 slugs and no "and N more"; in 11, the first 10 sorted and
    "and 1 more"."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    slugs = [f"task-{number:02d}" for number in range(1, 12)]
    records = [
        _rec(_sid(n), slug, counts=_skill(x, main=1)) for n, slug in enumerate(slugs)
    ]
    _ledger(folder, *records[:10])

    ten = _row(_part(_table(capsys, folder), "Kit entities"), x)[7]
    _ledger(folder, *records)
    eleven = _row(_part(_table(capsys, folder), "Kit entities"), x)[7]

    named = ", ".join(f"{slug} (1)" for slug in slugs[:10])
    assert ten == f"10: {named}"
    assert "more" not in ten
    assert eleven == f"11: {named}, and 1 more"


# --- kit-usage-analytics#AC-02 and kit-usage-analytics#AC-10: mandated skills ------------------------------------------------------------


def test_tc_68_a_mandated_skill_reads_as_closed_tasks_that_loaded_it_with_no_rank(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-68: no `.ai/kit-usage.toml`; 9 tasks closed in the window, 7 with a post-task-review
    load; 2 tasks with hand-off records only, both with a load; 1 task closed the day before the
    window, with a load. Counted by hand: 7 of 9 (not 9 of 11, not 7 of 10, not 8 of 10). The
    kit entities are ordered by id, never by load count: plan-critic has more loads than
    post-task-review and still comes after it."""
    folder = _project(tmp_path)
    review, critic = _id("post-task-review"), _id("plan-critic")
    closed = [
        f"closed-{word}"
        for word in ("aa", "bb", "cc", "dd", "ee", "ff", "gg", "hh", "ii")
    ]
    records: list[Mapping[str, object]] = []
    for number, slug in enumerate(closed):
        counts = (
            _skill(review, main=1) if number < 7 else {"tools": {"main": {"Bash": 1}}}
        )
        if number == 0:
            counts = {"skills": {review: _loads(main=1), critic: _loads(main=20)}}
        records.append(_rec(_sid(number), slug, day="2027-01-10", counts=counts))
    records += [
        _rec(
            _sid(20),
            "handoff-aa",
            event="handoff",
            day="2027-01-10",
            counts=_skill(review, main=1),
        ),
        _rec(
            _sid(21),
            "handoff-bb",
            event="handoff",
            day="2027-01-10",
            counts=_skill(review, main=1),
        ),
        _rec(_sid(22), "early-task", day="2027-01-03", counts=_skill(review, main=1)),
    ]
    _ledger(folder, *records)

    lines = _table(capsys, folder)
    mandated = _part(lines, "Mandated skills")

    assert _row(mandated, review)[2] == "7 of 9 closed tasks"
    assert _row(mandated, critic)[2] == "1 of 9 closed tasks"
    assert _row(mandated, _id("task-learnings"))[2] == "recorded by construction"
    assert "List: the kit's default (no .ai/kit-usage.toml)." in mandated
    entity_ids = [
        _cells(line)[0]
        for line in _part(lines, "Kit entities")
        if line.startswith("| LAK-")
    ]
    assert entity_ids == sorted(entity_ids) and entity_ids.index(
        review
    ) < entity_ids.index(critic)
    # The load counts run the other way, so an order by count would have put plan-critic first.
    entities = _part(lines, "Kit entities")
    assert int(_row(entities, critic)[2]) > int(_row(entities, review)[2])


def test_tc_69_the_projects_list_replaces_the_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-69: `mandated = ["spec-driven-dev"]`: spec-driven-dev is in the mandated table and
    post-task-review, a default, is not (kit-usage-analytics#D-12)."""
    folder = _project(tmp_path)
    _write(folder / ".ai" / "kit-usage.toml", 'mandated = ["spec-driven-dev"]\n')
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", counts=_skill(_id("spec-driven-dev"), main=1)),
    )

    mandated = _part(_table(capsys, folder), "Mandated skills")

    assert _row(mandated, _id("spec-driven-dev"))[2] == "1 of 1 closed tasks"
    assert not any(_id("post-task-review") in line for line in mandated)
    assert "List: .ai/kit-usage.toml." in mandated


def test_tc_70_a_kit_usage_file_that_is_not_toml_reads_not_measured_and_no_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-70: `.ai/kit-usage.toml` that is not TOML: the mandated table reads not measured with
    the reason, and no default skill appears in its place (kit-usage-analytics#CH-06). So does a file with no list
    of strings. The control, a valid file, shows its row."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", counts=_skill(_id("post-task-review"), main=1)),
    )
    defaults = [_id(name) for name in usage_report.DEFAULT_MANDATED]

    for text, reason in (
        (
            "mandated = [unclosed\n",
            ".ai/kit-usage.toml could not be read: not valid TOML",
        ),
        (
            "mandated = [1, 2]\n",
            ".ai/kit-usage.toml holds no `mandated` list of strings",
        ),
        ("mandated = 1\n", ".ai/kit-usage.toml holds no `mandated` list of strings"),
    ):
        _write(folder / ".ai" / "kit-usage.toml", text)
        mandated = _part(_table(capsys, folder), "Mandated skills")
        assert (
            f"not measured: {reason}; no default list is used in its place." in mandated
        )
        assert not any(skill in line for line in mandated for skill in defaults), (
            mandated
        )

    _write(folder / ".ai" / "kit-usage.toml", 'mandated = ["post-task-review"]\n')
    control = _part(_table(capsys, folder), "Mandated skills")
    assert _row(control, _id("post-task-review"))[2] == "1 of 1 closed tasks"


def test_a_kit_usage_file_nested_deeper_than_the_parser_follows_reads_not_valid_toml(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`.ai/kit-usage.toml` whose `mandated` list is nested 3,000 levels deep, deeper than
    `tomllib` follows on Python 3.11 to 3.15: the table runs, and the mandated part reads not
    measured as for a file that does not parse, with no default in its place. Twin: the same
    nesting 3 levels deep parses, and reads as no list of strings."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", counts=_skill(_id("post-task-review"), main=1)),
    )
    defaults = [_id(name) for name in usage_report.DEFAULT_MANDATED]
    parts: dict[int, list[str]] = {}

    for depth in (3_000, 3):
        nested = "[" * depth + '"post-task-review"' + "]" * depth
        _write(folder / ".ai" / "kit-usage.toml", f"mandated = {nested}\n")
        parts[depth] = _part(_table(capsys, folder), "Mandated skills")

    assert (
        "not measured: .ai/kit-usage.toml could not be read: not valid TOML; "
        "no default list is used in its place."
    ) in parts[3_000]
    assert not any(skill in line for line in parts[3_000] for skill in defaults)
    assert (
        "not measured: .ai/kit-usage.toml holds no `mandated` list of strings; "
        "no default list is used in its place."
    ) in parts[3]


def test_tc_100_tasks_with_no_close_record_are_named_with_the_days_since_their_newest_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-100: 12 tasks with session records in the window, 10 with a close record; the other 2
    have their newest records 3 and 9 days before `--until` (2027-01-14 and 2027-01-08). One of
    them closes after the window ends, which is no close for this window; the other has an older
    record too, so the newest decides. Counted by hand: 2 tasks, 3 and 9 days."""
    folder = _project(tmp_path)
    records: list[Mapping[str, object]] = [
        _rec(_sid(n), f"done-{n:02d}", day="2027-01-09") for n in range(10)
    ]
    records += [
        _rec(_sid(20), "late-task", event="handoff", day="2027-01-14"),
        _rec(_sid(21), "late-task", day="2027-01-20"),  # its close, after the window
        _rec(_sid(22), "stale-task", event="handoff", day="2027-01-05"),
        _rec(_sid(23), "stale-task", event="handoff", day="2027-01-08"),
    ]
    _ledger(folder, *records)

    mandated = _part(_table(capsys, folder), "Mandated skills")

    assert "Tasks with session records in the window and no close record: 2" in mandated
    assert _row(mandated, "late-task") == ["late-task", "3"]
    assert _row(mandated, "stale-task") == ["stale-task", "9"]
    assert _row(mandated, _id("post-task-review"))[2] == "0 of 10 closed tasks"


def test_a_task_is_closed_in_the_window_of_the_run_that_wrote_its_close(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One close, run on 2027-01-15, records the task's two sessions, which ran on 2027-01-05
    and 2027-01-08: each record is dated by its session and stamped by the run. The task is
    closed in the window that holds 2027-01-15 only; in the window of 2027-01-05 and in that of
    2027-01-08, each ending before the close, it is unclosed. A sweep status of each window is
    planted so that the third, which holds no session record, is measured."""
    folder = _project(tmp_path)
    review = _id("post-task-review")
    ran = "2027-01-15T18:00:00Z"
    _ledger(
        folder,
        _rec(
            _sid(1),
            "sample-task",
            day="2027-01-05",
            at=ran,
            counts=_skill(review, main=1),
        ),
        _rec(_sid(2), "sample-task", day="2027-01-08", at=ran),
    )
    status = folder / ".ai" / "tmp" / "usage-sweep" / "status.json"
    found: dict[str, tuple[str, str]] = {}
    for since, until in (
        ("2027-01-04", "2027-01-06"),
        ("2027-01-07", "2027-01-09"),
        ("2027-01-14", "2027-01-16"),
    ):
        _write(status, _status_text(since, until, "swept", "swept"))
        mandated = _part(_table(capsys, folder, since, until), "Mandated skills")
        unclosed = next(line for line in mandated if line.startswith("Tasks with"))
        found[since] = (_row(mandated, review)[2], unclosed.rsplit(": ", 1)[1])

    assert found == {
        "2027-01-04": ("not measured: no task closed in the window", "1"),
        "2027-01-07": ("not measured: no task closed in the window", "1"),
        "2027-01-14": ("1 of 1 closed tasks", "0"),
    }


# --- kit-usage-analytics#AC-03: never used ----------------------------------------------------------------------------


def test_tc_71_a_skill_never_used_is_listed_with_the_sessions_that_listed_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-71: Y has no load in the window and 13 of the window's sessions listed it (a session
    before the window listed it too, and is not counted). Counted by hand: listed in 13; a skill
    no session listed reads listed in 0, a measured 0; the line against retiring is there."""
    folder = _project(tmp_path)
    y, used = _id("flow-mapping"), _id("orchestrate")
    records = [
        _rec(_sid(n), "sample-task", counts={"exposure": [used, y]}) for n in range(13)
    ]
    records.append(
        _rec(_sid(30), "sample-task", day="2027-01-02", counts={"exposure": [y]})
    )
    records.append(_rec(_sid(31), "sample-task", counts=_skill(used, main=1)))
    _ledger(folder, *records)

    never = _part(_table(capsys, folder), "Never used")

    assert _row(never, y) == [y, "flow-mapping", "listed in 13 sessions"]
    assert _row(never, _id("plan-critic"))[2] == "listed in 0 sessions"
    assert not any(line.startswith(f"| {used} ") for line in never)
    assert usage_report.NO_RETIREMENT in never


def test_tc_72_with_no_skill_listing_in_the_window_exposure_reads_not_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-72: no session of the window recorded a skill listing: Y's exposure reads not measured,
    never `listed in 0`."""
    folder = _project(tmp_path)
    _ledger(
        folder, _rec(_sid(1), "sample-task", counts=_skill(_id("orchestrate"), main=1))
    )

    never = _part(_table(capsys, folder), "Never used")

    assert _row(never, _id("flow-mapping"))[2].startswith("not measured")
    assert not any("listed in" in line for line in never)


# --- kit-usage-analytics#AC-04: too few tasks for a lesson rate -------------------------------------------------------


def test_tc_73_fewer_than_five_tasks_give_no_lesson_rate_and_five_do(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-73: skill A in 4 tasks, lessons of 1 name it; skill B in 5 tasks, lessons of 1. Counted
    by hand: A reads `1 of 4 tasks, too few for a rate`; B reads `1 of 5 tasks (20%)`."""
    folder = _project(tmp_path)
    a, b = _id("orchestrate"), _id("flow-mapping")
    records: list[Mapping[str, object]] = [
        _rec(_sid(n), f"a-task-{n}", counts=_skill(a, main=1)) for n in range(4)
    ]
    records += [
        _rec(_sid(10 + n), f"b-task-{n}", counts=_skill(b, main=1)) for n in range(5)
    ]
    records += [
        _lesson("a-task-0", [a], "00000000000000a1"),
        _lesson("b-task-0", [b], "00000000000000b1"),
    ]
    _ledger(folder, *records)

    entities = _part(_table(capsys, folder), "Kit entities")

    assert _row(entities, a)[8] == "1 of 4 tasks, too few for a rate"
    assert _row(entities, b)[8] == "1 of 5 tasks (20%)"


# --- kit-usage-analytics#AC-05: not measured, never 0 -----------------------------------------------------------------


def test_tc_74_the_days_before_the_first_record_are_named_not_measured(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-74: the ledger's first record is dated 2027-01-11, and no transcript is left: the table
    for 2027-01-04 to 2027-01-17 names exactly 2027-01-04 to 2027-01-10 as not measured, with no
    0 beside them; 2027-01-11 is measured. The last record is dated `--until`, so that no day
    lies after it for a sweep to cover (the case below covers those days)."""
    folder = _project(tmp_path)
    tools = {"tools": {"main": {"Bash": 1}}}
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", day="2027-01-11", counts=tools),
        _rec(_sid(2), "sample-task", day=_UNTIL, counts=tools),
    )

    lines = _table(capsys, folder)

    no_data = _coverage(lines, "- days with no data")
    assert no_data == "- days with no data (not measured): 2027-01-04 to 2027-01-10"
    assert (
        _coverage(lines, "- ledger: none before")
        == "- ledger: none before 2027-01-11 (folder .)"
    )
    assert _coverage(lines, "- days with no transcript left").endswith(
        "not measured (no usage sweep output covers the window)"
    )
    naming = [line for line in lines if "2027-01-0" in line or "2027-01-10" in line]
    assert naming and not any(re.search(r"\b0\b", line) for line in naming), naming
    assert (
        _coverage(lines, "- sessions measured")
        == "- sessions measured: 2; not measured: 0"
    )


def test_the_days_with_no_data_are_named_per_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#AC-05 per folder: W's ledger starts on 2027-01-06 and R's on 2027-01-10, each reaching
    --until. Each folder's days before its own first record are named under its label: W's
    earlier start does not hide R's missing days. Must not read `none` for R, nor one line."""
    folder = _project(tmp_path)
    inner = _repo(folder / "repo-r", ignores_usage=True)
    tools = {"tools": {"main": {"Bash": 1}}}
    _ledger(
        folder,
        _rec(_sid(1), "a-task", day="2027-01-06", counts=tools),
        _rec(_sid(2), "a-task", day=_UNTIL, counts=tools),
    )
    _ledger(
        inner,
        _rec(_sid(3), "b-task", day="2027-01-10", counts=tools),
        _rec(_sid(4), "b-task", day=_UNTIL, counts=tools),
    )

    coverage = _part(_table(capsys, folder), "Coverage")

    assert [line for line in coverage if line.startswith("- days with no data")] == [
        "- days with no data (not measured), folder .: 2027-01-04 to 2027-01-05",
        "- days with no data (not measured), folder repo-r: 2027-01-04 to 2027-01-09",
    ]


def _status_text(since: str, until: str, state: str, reason: str) -> str:
    return json.dumps(
        {"since": since, "until": until, "state": state, "reason": reason}
    )


def test_a_status_counts_only_when_it_is_the_sweeps_and_a_failure_only_in_its_window(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#UC-03 E2 against planted status files (the sweep writes them; each shape is planted
    here). The records are dated 2027-01-06 and 2027-01-10, so 2027-01-11 to 2027-01-17 lie
    after the last. A failure whose window meets the table's names the folder with its reason; a
    failure of another window does not, and those days read as ones the sweep did not cover; a
    sweep of the window covers them. A file that is not JSON, a swept state with a failure's
    reason and a reason off the list are no status at all."""
    folder = _project(tmp_path)
    tools = {"tools": {"main": {"Bash": 1}}}
    _ledger(
        folder,
        _rec(_sid(1), "a-task", day="2027-01-06", counts=tools),
        _rec(_sid(2), "a-task", day="2027-01-10", counts=tools),
    )
    exited = "the extractor exited with an error"
    uncovered = [
        "- not measured (folder .): the sweep did not cover 2027-01-11 to 2027-01-17"
    ]
    cases: dict[str, tuple[str, list[str]]] = {
        "a failure of this window": (
            _status_text("2027-01-11", _UNTIL, "failed", exited),
            [f"- not measured (folder .): {exited}"],
        ),
        "a failure of another window": (
            _status_text("2026-12-01", "2026-12-14", "failed", exited),
            uncovered,
        ),
        "a sweep of the window": (_status_text(_SINCE, _UNTIL, "swept", "swept"), []),
        "not JSON": ('{"since": "2027-01-04", ', uncovered),
        "swept with a failure's reason": (
            _status_text(_SINCE, _UNTIL, "swept", exited),
            uncovered,
        ),
        "a reason off the list": (
            _status_text(_SINCE, _UNTIL, "failed", "zz a message"),
            uncovered,
        ),
    }

    found: dict[str, list[str]] = {}
    for name, (text, _) in cases.items():
        _write(folder / ".ai" / "tmp" / "usage-sweep" / "status.json", text)
        coverage = _part(_table(capsys, folder), "Coverage")
        found[name] = [line for line in coverage if line.startswith("- not measured (")]

    assert found == {name: expected for name, (_, expected) in cases.items()}


def test_a_window_with_no_ledger_at_all_reads_not_measured_and_never_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#AC-05 for a whole window: no ledger in any folder. Every figure of the window reads not
    measured; the positive, a ledger with one record, prints its numbers."""
    folder = _project(tmp_path)

    lines = _table(capsys, folder)

    coverage = _part(lines, "Coverage")
    assert "- sessions measured: not measured; not measured: not measured" in coverage
    assert "- uses with and without a task: not measured" in coverage
    assert "- days with no data (not measured): 2027-01-04 to 2027-01-17" in coverage
    assert "- ledger: none before 2027-01-18 (folder .: no ledger file)" in coverage
    assert not any(line.startswith("|") for line in coverage)
    _ledger(
        folder, _rec(_sid(1), "sample-task", counts={"tools": {"main": {"Bash": 2}}})
    )
    assert "- sessions measured: 1; not measured: 0" in _part(
        _table(capsys, folder), "Coverage"
    )


# --- kit-usage-analytics#AC-06: unregistered names --------------------------------------------------------------------


def test_tc_77_a_name_outside_the_registry_is_kept_with_its_uses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-77: a project-local skill loaded 3 times in one session and 2 in another. Counted by
    hand: one `unregistered` row with that name and 5 uses (not 2, not 3)."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(
            _sid(1),
            "sample-task",
            counts={"unregistered": {"skills": {"zz-local-skill": 3}}},
        ),
        _rec(
            _sid(2),
            UNATTRIBUTED,
            counts={"unregistered": {"skills": {"zz-local-skill": 2}}},
        ),
    )

    part = _part(_table(capsys, folder), "Unregistered names")

    assert _row(part, "skill") == ["skill", "zz-local-skill", "5"]


# --- kit-usage-analytics#AC-07: uses with and without a task ----------------------------------------------------------


def _tc_78_records(x: str) -> list[Mapping[str, object]]:
    """10 sessions, 7 with a slug: main uses 60 with a task and 40 without; sub-agent uses 10
    with (agent) and 30 without (20 agent, 10 workflow)."""
    linked = [10, 10, 10, 10, 10, 5, 5]
    records: list[Mapping[str, object]] = [
        _rec(
            _sid(n),
            f"task-{n:02d}",
            counts=_skill(x, main=main, agent=10 if n == 0 else 0),
        )
        for n, main in enumerate(linked)
    ]
    records += [
        _rec(_sid(20), UNATTRIBUTED, counts=_skill(x, main=20, agent=10)),
        _rec(_sid(21), UNATTRIBUTED, counts=_skill(x, main=10, agent=10)),
        _rec(_sid(22), UNATTRIBUTED, counts=_skill(x, main=10, workflow=10)),
    ]
    return records


def test_tc_78_the_share_of_uses_with_a_task_is_of_uses_not_of_sessions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-78: counted by hand: with a task main 60 of 100 = 60%, sub-agents 10 of 40 = 25%; the
    unattributed row main 40, sub-agents 30. Must not be 70% (the share of sessions)."""
    folder = _project(tmp_path)
    _ledger(folder, *_tc_78_records(_id("orchestrate")))

    coverage = _part(_table(capsys, folder), "Coverage")

    assert _row(coverage, "with a task")[1:3] == ["60", "10"]
    assert _row(coverage, UNATTRIBUTED)[1:3] == ["40", "30"]
    assert _row(coverage, "share with a task")[1:3] == ["60%", "25%"]
    assert "70%" not in " ".join(_row(coverage, "share with a task"))


def test_tc_82_coverage_prints_each_denominator_as_its_own_number(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-82: 3 sessions measured and 1 not; not counted 2 unknown shapes and 5 unparsed
    commands; 4 names unmapped; uses with a task main 60, sub-agents 10, without 40 and 30."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(
            _sid(1),
            "a-task",
            counts=_skill(x, main=30, agent=10),
            not_counted={"unknownShapes": 2, "unmappedNames": 4},
        ),
        _rec(
            _sid(2),
            "b-task",
            counts=_skill(x, main=30),
            not_counted={"unparsedCommands": 5},
        ),
        _rec(_sid(3), UNATTRIBUTED, counts=_skill(x, main=40, agent=20, workflow=10)),
        _rec(_sid(4), UNATTRIBUTED, measured=False),
    )

    coverage = _part(_table(capsys, folder), "Coverage")

    assert "- sessions measured: 3; not measured: 1" in coverage
    assert (
        "- records not counted in the sessions' transcripts: unknownShapes 2, "
        "unparsedCommands 5" in coverage
    )
    assert "- names unmapped: 4" in coverage
    assert _row(coverage, "with a task")[1:3] == ["60", "10"]
    assert _row(coverage, UNATTRIBUTED)[1:3] == ["40", "30"]


_UNREAD = "- keys that could not be read in the sessions' records, each counted as 0: "


def _unread(lines: Sequence[str]) -> list[str]:
    """The number of Coverage's line on keys that could not be read; empty with no such line."""
    return [
        line.removeprefix(_UNREAD)
        for line in _part(lines, "Coverage")
        if "could not be read" in line
    ]


def _each_key_in_another_shape(
    counts: Mapping[str, object],
) -> Iterator[tuple[str, dict[str, object]]]:
    """Each key of `counts`, at any depth, by its path, with a copy of `counts` in which its value
    alone has another shape: a list in place of a count, and a count in place of anything else."""
    for key, value in counts.items():
        yield key, {**counts, key: [3] if isinstance(value, int) else 3}
        if isinstance(value, dict):
            held = cast(dict[str, object], value)
            for path, planted in _each_key_in_another_shape(held):
                yield f"{key} > {path}", {**counts, key: planted}


def test_each_key_whose_value_the_table_cannot_read_is_counted_and_not_only_read_as_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A later kit, or a teammate's, can write a key in another shape. The ledger takes it, the
    table reads no use there, and without the number a skill in it looks like one nobody used.
    `readable` holds a key of each kind that the table reads from `counts`. Each of them, planted
    alone in another shape, reads 1, and so do three shapes that are nearer to the right one. The
    controls have no such line: `readable` with two keys that the table reads no use from, and a
    record with no key at all."""
    folder = _project(tmp_path)
    x, lint = _id("orchestrate"), _id("lint")
    once = {"main": 1}
    sources = ("operator", "harness", "model", "agent", "workflow")
    readable: dict[str, object] = {
        "skills": {x: {"loads": dict.fromkeys(sources, 1), "spans": [[3, 60, 1]]}},
        "skillsByName": {"orchestrate": {"loads": {"operator": 1}}},
        "commands": {lint: {**once, "targets": {"learnings": once}}},
        "commandsByName": {"lint": once, "zz-command": once},
        "unregistered": {"skills": {"zz-skill": 1}, "commands": {"zz-command": 1}},
        "tools": {"main": {"Bash": 1}, "agent": {"Read": 1}, "workflow": {"Read": 1}},
        "programs": {"git": {**once, "agent": 1, "workflow": 1, "errors": 1}},
        "workflows": {"review": once},
        "exposure": [x],
    }
    tokens = {"review": {**once, "tokens": {"input": 5}}}
    unused: dict[str, object] = {"registry": "read", "workflows": tokens}
    nearer: dict[str, dict[str, object]] = {
        "a load is an object": {"skills": {x: {"loads": {"operator": {"n": 3}}}}},
        "spans holds counts": {"skills": {x: {"spans": [3, 60, 1]}}},
        "exposure holds counts": {"exposure": [3]},
    }

    controls: list[tuple[dict[str, object], dict[str, object]]] = [
        ({**readable, **unused}, {"unknownShapes": 2, "unknownTypes": {"zz": 2}}),
        ({}, {"unknownTypes": {}}),
    ]
    for counts, not_counted in controls:
        _ledger(folder, _rec(_sid(1), "a-task", counts=counts, not_counted=not_counted))
        assert _unread(_table(capsys, folder)) == []
    for label, counts in (*_each_key_in_another_shape(readable), *nearer.items()):
        _ledger(folder, _rec(_sid(1), "a-task", counts=counts))
        assert _unread(_table(capsys, folder)) == ["1"], label
    for label, planted in {
        "a figure is a list": {"unknownShapes": [2]},
        "a type's figure is an object": {"unknownTypes": {"zz": {"n": 2}}},
    }.items():
        _ledger(folder, _rec(_sid(1), "a-task", not_counted=planted))
        assert _unread(_table(capsys, folder)) == ["1"], label


def test_the_keys_that_could_not_be_read_are_those_of_every_record_the_window_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two keys of one record, one of a session's older record under another task, whose uses the
    per-task cells read, one of a session with no task, and none of a task that was closed before
    the window. Beside them stands a use that reads."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    unread = {"skills": {x: 3}}
    _ledger(
        folder,
        _rec(_sid(1), "a-task", counts={**unread, "tools": {"main": 3}}),
        _rec(_sid(2), "a-task", counts=unread),
        _rec(_sid(2), "b-task", counts=_skill(x, main=2), at="2027-01-08T13:00:00Z"),
        _rec(_sid(3), "c-task", counts=unread, day="2027-01-03"),
        _rec(_sid(4), UNATTRIBUTED, event="sweep", counts=unread),
    )

    lines = _table(capsys, folder)

    assert _unread(lines) == ["4"]
    assert _row(_part(lines, "Kit entities"), x)[2] == "2"


def test_a_key_of_an_older_record_that_the_mandated_part_reads_as_0_is_counted_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mandated skills reads a task closed in the window by its records of any date up to
    `--until`, those of a session that the window does not count among them. Here such a record
    holds the skill's load in another shape: the rate says 0 of 1, and Coverage says that one key
    could not be read. So it is for a session that ran before the window, for one that a later
    record dates after it, and where no record at all is dated in the window and the other figures
    read not measured, as after a close that recorded an older session only. The same key of a
    task with no close adds nothing, since no part reads it."""
    folder = _project(tmp_path)
    review = _id("post-task-review")
    unread = {"skills": {review: 3}}
    close = _rec(_sid(2), "a-task")

    def older(number: int, slug: str, counts: Mapping[str, object]) -> LedgerRecord:
        day = "2027-01-02"
        return _rec(_sid(number), slug, event="handoff", day=day, counts=counts)

    def read(*records: LedgerRecord) -> tuple[str, list[str]]:
        _ledger(folder, *records)
        lines = _table(capsys, folder)
        return _row(_part(lines, "Mandated skills"), review)[2], _unread(lines)

    loaded = _skill(review, main=1)
    assert read(older(1, "a-task", loaded), close) == ("1 of 1 closed tasks", [])
    planted = (older(1, "a-task", unread), older(3, "b-task", unread))
    assert read(*planted, close) == ("0 of 1 closed tasks", ["1"])
    within = _rec(_sid(1), "a-task", event="handoff", counts=unread)
    later = _rec(_sid(1), "a-task", event="handoff", day="2027-01-20", counts=loaded)
    assert read(within, later, close) == ("0 of 1 closed tasks", ["1"])
    ran = "2027-01-05T12:00:00Z"
    alone = _rec(_sid(1), "a-task", day="2027-01-02", at=ran, counts=unread)
    assert read(alone) == ("0 of 1 closed tasks", ["1"])
    coverage = _part(_table(capsys, folder), "Coverage")
    assert "- names unmapped: not measured" in coverage


def test_a_hand_edited_record_of_any_shape_the_table_cannot_use_is_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A hand-edited ledger: one good record, then one each with a string `counts`, a string
    count, a date of the right shape that is no calendar day, a negative count and a bool count.
    The table counts the good one and all five others as ledger lines of an unknown shape: the
    impossible date puts its record in no window, so it is counted there and not lost."""
    folder = _project(tmp_path)
    good = _rec(_sid(1), "sample-task", counts={"tools": {"main": {"Bash": 1}}})

    def bash(count: object) -> dict[str, object]:
        return {"tools": {"main": {"Bash": count}}}

    _ledger(
        folder,
        good,
        {**_rec(_sid(2), "sample-task"), "counts": "zz"},
        {**_rec(_sid(3), "sample-task"), "counts": bash("3")},
        {**_rec(_sid(4), "sample-task", counts=bash(1)), "date": "2026-13-45"},
        {**_rec(_sid(5), "sample-task"), "counts": bash(-1)},
        {**_rec(_sid(6), "sample-task"), "counts": bash(True)},
    )

    coverage = _part(_table(capsys, folder), "Coverage")

    assert "- sessions measured: 1; not measured: 0" in coverage
    assert (
        "- ledger lines not counted: malformed 0, of an unknown version 0, of an unknown "
        "shape 5" in coverage
    )


# --- kit-usage-analytics#UC-03 step 5: count once ---------------------------------------------------------------------


def test_tc_79_a_session_under_two_slugs_counts_once_in_totals_and_under_each_task(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-79: session S with 12 uses of X under sample-task and other-task: X's total 12, not 24;
    each task's cell 12; one session measured."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", counts=_skill(x, main=12)),
        _rec(
            _sid(1), "other-task", counts=_skill(x, main=12), at="2027-01-08T13:00:00Z"
        ),
    )

    lines = _table(capsys, folder)
    row = _row(_part(lines, "Kit entities"), x)

    assert row[2] == "12"
    assert row[7] == "2: other-task (12), sample-task (12)"
    assert (
        _coverage(lines, "- sessions measured")
        == "- sessions measured: 1; not measured: 0"
    )


_EARLY = ("2027-01-04", "2027-01-10")
_LATE = ("2027-01-11", "2027-01-17")
_BOTH = ("2027-01-04", "2027-01-17")


def _sessions_line(lines: Sequence[str]) -> str:
    return _coverage(lines, "- sessions measured")


def test_a_session_a_newer_record_re_dates_counts_only_in_the_window_of_that_date(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A hand-off recorded session S while it ran, dated 2027-01-10, with 2 uses of X; the task's
    close recorded it again, dated 2027-01-11, its final last day, with 5. Before the close the
    table of 2027-01-04 to 2027-01-10 counts S; after it that table counts S 0 times, the table
    of 2027-01-11 to 2027-01-17 once and the table of both once, by the close's 5 uses."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    handoff = _rec(
        _sid(1),
        "sample-task",
        day="2027-01-10",
        event="handoff",
        counts=_skill(x, main=2),
    )
    close = _rec(_sid(1), "sample-task", day="2027-01-11", counts=_skill(x, main=5))
    _ledger(folder, handoff)
    before = _table(capsys, folder, *_EARLY)
    _ledger(folder, handoff, close)

    after = {
        window: _table(capsys, folder, *window) for window in (_EARLY, _LATE, _BOTH)
    }

    assert _sessions_line(before) == "- sessions measured: 1; not measured: 0"
    assert {window: _sessions_line(lines) for window, lines in after.items()} == {
        _EARLY: "- sessions measured: 0; not measured: 0",
        _LATE: "- sessions measured: 1; not measured: 0",
        _BOTH: "- sessions measured: 1; not measured: 0",
    }
    assert _row(_part(after[_BOTH], "Kit entities"), x)[2] == "5"


def test_a_newer_record_of_the_same_day_keeps_the_session_once_in_its_window(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The hand-off and the close both date S 2027-01-10: the table of 2027-01-04 to 2027-01-10
    counts S once, by the close's 5 uses (not 7, not 2)."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(
            _sid(1),
            "sample-task",
            day="2027-01-10",
            event="handoff",
            counts=_skill(x, main=2),
        ),
        _rec(
            _sid(1),
            "sample-task",
            day="2027-01-10",
            at="2027-01-10T18:00:00Z",
            counts=_skill(x, main=5),
        ),
    )

    lines = _table(capsys, folder, *_EARLY)

    assert _sessions_line(lines) == "- sessions measured: 1; not measured: 0"
    assert _row(_part(lines, "Kit entities"), x)[2] == "5"


_NO_KIT_USE = "No kit skill or command was used in the window."


def _three_tables(
    capsys: pytest.CaptureFixture[str], folder: Path
) -> dict[tuple[str, str], list[str]]:
    """The tables of the early half, the late half and the whole of a split window."""
    return {
        window: _table(capsys, folder, *window) for window in (_EARLY, _LATE, _BOTH)
    }


def _counted(
    tables: Mapping[tuple[str, str], Sequence[str]],
) -> dict[tuple[str, str], str]:
    return {window: _sessions_line(lines) for window, lines in tables.items()}


_ONCE_LATE = {
    _EARLY: "- sessions measured: 0; not measured: 0",
    _LATE: "- sessions measured: 1; not measured: 0",
    _BOTH: "- sessions measured: 1; not measured: 0",
}


def test_a_session_of_two_tasks_counts_in_the_one_window_of_its_newest_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Session S served two tasks: sample-task's hand-off dated it 2027-01-10 (2 uses of X),
    other-task's close dated it 2027-01-10 (3), and sample-task's close, the newest record, dated
    it 2027-01-11 (5). S counts in the window of 2027-01-11 only, whichever task that record is
    for: the halves count 0 and 1 session, summing to the whole window's 1, and no use counts
    twice. There both tasks keep their own newest snapshot in their cells, and the total is the
    newest row's 5."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(
            _sid(1),
            "sample-task",
            day="2027-01-10",
            event="handoff",
            counts=_skill(x, main=2),
        ),
        _rec(_sid(1), "other-task", day="2027-01-10", counts=_skill(x, main=3)),
        _rec(_sid(1), "sample-task", day="2027-01-11", counts=_skill(x, main=5)),
    )

    tables = _three_tables(capsys, folder)

    assert _counted(tables) == _ONCE_LATE
    assert _NO_KIT_USE in tables[_EARLY]
    for window in (_LATE, _BOTH):
        row = _row(_part(tables[window], "Kit entities"), x)
        assert (row[2], row[7]) == ("5", "2: other-task (3), sample-task (5)"), window


def test_an_unattributed_sweep_row_moves_with_its_sessions_newest_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A sweep recorded S under `unattributed`, dated 2027-01-10 (4 uses of X); then
    sample-task's close dated it 2027-01-11 (5). The halves count 0 and 1 session, the whole
    window 1, by the close's 5 uses: the sweep's row does not keep S in the early half."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(
            _sid(1),
            UNATTRIBUTED,
            day="2027-01-10",
            event="sweep",
            counts=_skill(x, main=4),
        ),
        _rec(_sid(1), "sample-task", day="2027-01-11", counts=_skill(x, main=5)),
    )

    tables = _three_tables(capsys, folder)

    assert _counted(tables) == _ONCE_LATE
    assert _NO_KIT_USE in tables[_EARLY]
    assert _row(_part(tables[_LATE], "Kit entities"), x)[2] == "5"
    assert _row(_part(tables[_BOTH], "Kit entities"), x)[2] == "5"


def test_the_newest_record_by_order_decides_the_window_even_when_its_date_is_earlier(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A sweep recorded S dated 2027-01-11 (4 uses of X), and a later run, sample-task's close,
    dated it 2027-01-10 (5): the newer record, by `at`, decides, not the later date. S counts in
    the early half only (by the close's 5), never in the late one, and once in the whole."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(
            _sid(1),
            UNATTRIBUTED,
            day="2027-01-11",
            event="sweep",
            at="2027-01-12T09:00:00Z",
            counts=_skill(x, main=4),
        ),
        _rec(
            _sid(1),
            "sample-task",
            day="2027-01-10",
            at="2027-01-15T12:00:00Z",
            counts=_skill(x, main=5),
        ),
    )

    tables = _three_tables(capsys, folder)

    assert _counted(tables) == {
        _EARLY: "- sessions measured: 1; not measured: 0",
        _LATE: "- sessions measured: 0; not measured: 0",
        _BOTH: "- sessions measured: 1; not measured: 0",
    }
    assert _row(_part(tables[_EARLY], "Kit entities"), x)[2] == "5"
    assert _NO_KIT_USE in tables[_LATE]


def test_a_sessions_total_takes_its_newest_row_of_two_tasks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S's close for sample-task (2 uses of X) and a later one for other-task (5), both dated
    2027-01-10: the total counts S once, by its newest row, 5 (not 2, not 7); each task's cell
    keeps its own."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", day="2027-01-10", counts=_skill(x, main=2)),
        _rec(
            _sid(1),
            "other-task",
            day="2027-01-10",
            at="2027-01-10T18:00:00Z",
            counts=_skill(x, main=5),
        ),
    )

    row = _row(_part(_table(capsys, folder, *_BOTH), "Kit entities"), x)

    assert (row[2], row[7]) == ("5", "2: other-task (5), sample-task (2)")


def test_a_session_measured_in_a_later_window_reads_not_measured_in_no_earlier_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """other-task's hand-off could not measure S (`measured: false`, 2027-01-10); sample-task's
    hand-off measured it on 2027-01-10 (2 uses) and its close on 2027-01-11 (5). S is measured,
    in the late half: the early half counts it neither measured nor not measured."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(_sid(1), "other-task", day="2027-01-10", event="handoff", measured=False),
        _rec(
            _sid(1),
            "sample-task",
            day="2027-01-10",
            event="handoff",
            counts=_skill(x, main=2),
        ),
        _rec(_sid(1), "sample-task", day="2027-01-11", counts=_skill(x, main=5)),
    )

    assert _counted(_three_tables(capsys, folder)) == _ONCE_LATE


def test_a_later_close_does_not_change_an_earlier_windows_mandated_rate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """sample-task's close ran on 2027-01-10 and recorded S with no post-task-review load: the
    early half reads `0 of 1 closed tasks`. A later close, run on 2027-01-12, records S again,
    dated 2027-01-11, with a load. The early half still reads `0 of 1`: its rate reads the
    tasks' records up to its own --until, and the later record is dated after it."""
    folder = _project(tmp_path)
    review = _id("post-task-review")
    first = _rec(
        _sid(1),
        "sample-task",
        day="2027-01-10",
        counts={"tools": {"main": {"Bash": 1}}},
    )
    _ledger(folder, first)
    before = _part(_table(capsys, folder, *_EARLY), "Mandated skills")
    later = _rec(
        _sid(1),
        "sample-task",
        day="2027-01-11",
        at="2027-01-12T12:00:00Z",
        counts=_skill(review, main=1),
    )
    _ledger(folder, first, later)

    after = _part(_table(capsys, folder, *_EARLY), "Mandated skills")

    assert _row(before, review)[2] == "0 of 1 closed tasks"
    assert _row(after, review)[2] == "0 of 1 closed tasks"


_NOT_MEASURED_LATE = {
    _EARLY: "- sessions measured: 0; not measured: 0",
    _LATE: "- sessions measured: 0; not measured: 1",
    _BOTH: "- sessions measured: 0; not measured: 1",
}


def test_a_session_never_measured_reads_not_measured_in_the_window_of_its_newest_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S was never measured: a hand-off recorded it `measured: false` dated 2027-01-10 and its
    close again dated 2027-01-11. It reads not measured once, in the late half and in the whole,
    and not in the early half: 0 + 1 = 1."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", day="2027-01-10", event="handoff", measured=False),
        _rec(_sid(1), "sample-task", day="2027-01-11", measured=False),
    )

    assert _counted(_three_tables(capsys, folder)) == _NOT_MEASURED_LATE


def test_a_session_never_measured_goes_by_its_newest_record_even_when_dated_earlier(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same with the newer record, by `at`, dated earlier: a sweep's `measured: false`
    record dated 2027-01-11, then the close's dated 2027-01-10. S reads not measured in the
    early half only, and in the whole."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(
            _sid(1),
            UNATTRIBUTED,
            day="2027-01-11",
            event="sweep",
            at="2027-01-12T09:00:00Z",
            measured=False,
        ),
        _rec(
            _sid(1),
            "sample-task",
            day="2027-01-10",
            at="2027-01-15T12:00:00Z",
            measured=False,
        ),
    )

    assert _counted(_three_tables(capsys, folder)) == {
        _EARLY: "- sessions measured: 0; not measured: 1",
        _LATE: "- sessions measured: 0; not measured: 0",
        _BOTH: "- sessions measured: 0; not measured: 1",
    }


def test_of_two_records_with_one_at_the_later_place_in_the_ledger_is_the_newest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S's ledger lines: unattributed dated 2027-01-05 (Bash 1, an earlier `at`); other-task dated
    2027-01-08 (Bash 2) and, on a later line with the same `at`, unattributed dated 2027-01-01
    (Bash 5). The later line is the newest record: S belongs to the window of 2027-01-01 with 5
    Bash uses, and the window of 2027-01-08 does not count it."""
    folder = _project(tmp_path)
    tied = "2027-01-09T12:00:00Z"

    def bash(count: int) -> dict[str, object]:
        return {"tools": {"main": {"Bash": count}}}

    _ledger(
        folder,
        _rec(_sid(1), UNATTRIBUTED, day="2027-01-05", event="sweep", counts=bash(1)),
        _rec(_sid(1), "other-task", day="2027-01-08", at=tied, counts=bash(2)),
        _rec(_sid(1), UNATTRIBUTED, day="2027-01-01", at=tied, counts=bash(5)),
    )

    first_week = _table(capsys, folder, "2027-01-01", "2027-01-07")
    second_week = _table(capsys, folder, "2027-01-08", "2027-01-14")

    assert _sessions_line(first_week) == "- sessions measured: 1; not measured: 0"
    assert _row(_part(first_week, "Context tables"), "Bash")[1] == "5"
    assert _sessions_line(second_week) == "- sessions measured: 0; not measured: 0"


def test_a_session_never_measured_whose_newest_record_names_no_day_goes_by_its_dated_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S was never measured: a hand-off recorded it `measured: false` dated 2027-01-05, and the
    close, a day later, `measured: false` with a date of the ledger's shape that names no day,
    2027-13-45. That record is counted under "of an unknown shape" and dates S in no window, so
    S reads not measured by the hand-off, in the window of 2027-01-05: the first week's table
    and the table of the whole span 2027-01-01 to 2027-01-21 each count it once."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(
            _sid(1),
            "sample-task",
            day="2027-01-05",
            event="handoff",
            at="2027-01-05T10:00:00Z",
            measured=False,
        ),
        _rec(
            _sid(1),
            "sample-task",
            day="2027-13-45",
            at="2027-01-06T10:00:00Z",
            measured=False,
        ),
    )

    first_week = _table(capsys, folder, "2027-01-01", "2027-01-07")
    whole = _table(capsys, folder, "2027-01-01", "2027-01-21")

    assert _sessions_line(first_week) == "- sessions measured: 0; not measured: 1"
    assert _sessions_line(whole) == "- sessions measured: 0; not measured: 1"
    assert _coverage(whole, "- ledger lines not counted").endswith(
        "of an unknown shape 1"
    )


def test_within_one_ledger_the_later_at_is_the_newest_record_even_on_an_earlier_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A clock stepped back: S's first ledger line, unattributed, dated 2027-01-02, has the `at`
    2027-01-04T04:00Z (Bash 15); its second line, unattributed too, dated 2027-01-01, the earlier
    `at` 2027-01-04T03:00Z (Bash 16). The later `at` is the newest record, not the later line: S
    counts in the window of 2027-01-02 with 15 Bash uses, and the window of 2027-01-01 does not
    count it."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(
            _sid(1),
            UNATTRIBUTED,
            day="2027-01-02",
            event="sweep",
            at="2027-01-04T04:00:00Z",
            counts={"tools": {"main": {"Bash": 15}}},
        ),
        _rec(
            _sid(1),
            UNATTRIBUTED,
            day="2027-01-01",
            event="sweep",
            at="2027-01-04T03:00:00Z",
            counts={"tools": {"main": {"Bash": 16}}},
        ),
    )

    first_day = _table(capsys, folder, "2027-01-01", "2027-01-01")
    rest = _table(capsys, folder, "2027-01-02", "2027-01-07")

    assert _sessions_line(first_day) == "- sessions measured: 0; not measured: 0"
    assert _sessions_line(rest) == "- sessions measured: 1; not measured: 0"
    assert _row(_part(rest, "Context tables"), "Bash")[1] == "15"


def test_a_session_never_measured_with_one_at_in_two_folders_goes_by_the_later_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S was never measured, recorded with one `at` in two folders: the project's ledger dates it
    2027-01-12, the ledger of its repository `repo-a`, the later folder, 2027-01-02. The later
    folder's record is the newest: S reads not measured in the first week only."""
    folder = _project(tmp_path)
    (folder / "repo-a" / ".git").mkdir(parents=True)
    tied = "2027-01-13T12:00:00Z"
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", day="2027-01-12", at=tied, measured=False),
    )
    _ledger(
        folder / "repo-a",
        _rec(_sid(1), "sample-task", day="2027-01-02", at=tied, measured=False),
    )

    first_week = _table(capsys, folder, "2027-01-01", "2027-01-07")
    second_week = _table(capsys, folder, "2027-01-08", "2027-01-14")

    assert _sessions_line(first_week) == "- sessions measured: 0; not measured: 1"
    assert _sessions_line(second_week) == "- sessions measured: 0; not measured: 0"


def test_a_session_never_measured_with_one_at_on_two_lines_goes_by_the_later_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S was never measured, recorded on two lines of one ledger with one `at`: the first line
    dates it 2027-01-02, the second 2027-01-12. The later line is the newest record: S reads not
    measured in the second week only."""
    folder = _project(tmp_path)
    tied = "2027-01-13T12:00:00Z"
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", day="2027-01-02", at=tied, measured=False),
        _rec(_sid(1), "sample-task", day="2027-01-12", at=tied, measured=False),
    )

    first_week = _table(capsys, folder, "2027-01-01", "2027-01-07")
    second_week = _table(capsys, folder, "2027-01-08", "2027-01-14")

    assert _sessions_line(first_week) == "- sessions measured: 0; not measured: 0"
    assert _sessions_line(second_week) == "- sessions measured: 0; not measured: 1"


# --- kit-usage-analytics#AC-08: context tables ------------------------------------------------------------------------


def test_tc_80_context_tables_split_threads_carry_no_id_and_sum_past_fifteen(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-80: Bash main 4, sub-agents 6 (agent 4, workflow 2); Workflow kind `build` 2 runs;
    program `git` main 3, agent 1; 15 programs in all, then 16. Counted by hand: each table has
    main, agent and workflow columns; no cell holds an id; 15 programs give 15 rows; 16 give 15
    rows and a row summing the one left (the last by name among the 1-use programs)."""
    folder = _project(tmp_path)
    programs: dict[str, object] = {"git": {"main": 3, "agent": 1}}
    programs.update({f"prog-{n:02d}": {"main": 1} for n in range(1, 15)})
    counts = {
        "tools": {"main": {"Bash": 4}, "agent": {"Bash": 4}, "workflow": {"Bash": 2}},
        "workflows": {"build": {"main": 2}},
        "programs": programs,
    }
    _ledger(folder, _rec(_sid(1), "sample-task", counts=counts))

    context = _part(_table(capsys, folder), "Context tables")

    assert _row(context, "Bash")[:4] == ["Bash", "4", "4", "2"]
    assert _row(context, "build")[:4] == ["build", "2", "0", "0"]
    assert _row(context, "git")[:5] == ["git", "3", "1", "0", "0"]
    headers = [
        _cells(line)
        for line in context
        if line.startswith(("| tool", "| kind", "| program"))
    ]
    assert [header[1:4] for header in headers] == [["main", "agent", "workflow"]] * 3
    table_lines = [line for line in context if line.startswith("|")]
    assert table_lines and not any(
        re.search(r"LAK-[SC][0-9]{3}", line) for line in table_lines
    )
    program_rows = [
        line for line in table_lines if line.startswith(("| git", "| prog-"))
    ]
    assert len(program_rows) == 15

    programs["prog-15"] = {"main": 1}
    _ledger(folder, _rec(_sid(1), "sample-task", counts=counts))
    sixteen = _part(_table(capsys, folder), "Context tables")
    shown = [line for line in sixteen if line.startswith(("| git", "| prog-"))]
    assert len(shown) == 15
    assert "| prog-15 " not in "\n".join(sixteen)
    assert _row(sixteen, "the other 1, summed")[:5] == [
        "the other 1, summed",
        "1",
        "0",
        "0",
        "0",
    ]


def test_tc_99_each_context_row_names_the_tasks_it_served(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-99: Bash in sessions of sample-task (2) and other-task (1); Workflow kind `build` in
    sample-task only; program `git` (4) in an unattributed session only. Counted by hand: Bash
    names 2 tasks, `build` 1, `git` none, and git's 4 uses sit in the unattributed row."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(
            _sid(1),
            "sample-task",
            counts={
                "tools": {"main": {"Bash": 2}},
                "workflows": {"build": {"main": 1}},
            },
        ),
        _rec(_sid(2), "other-task", counts={"tools": {"main": {"Bash": 1}}}),
        _rec(_sid(3), UNATTRIBUTED, counts={"programs": {"git": {"main": 4}}}),
    )

    lines = _table(capsys, folder)
    context = _part(lines, "Context tables")

    assert _row(context, "Bash")[-1] == "2: other-task (1), sample-task (2)"
    assert _row(context, "build")[-1] == "1: sample-task (1)"
    assert _row(context, "git")[-1] == "none"
    header = _cells(
        next(line for line in _part(lines, "Coverage") if line.startswith("|  |"))
    )
    programs_main = header.index("programs main")
    assert _row(_part(lines, "Coverage"), UNATTRIBUTED)[programs_main] == "4"
    assert _row(_part(lines, "Coverage"), "with a task")[programs_main] == "0"


# --- kit-usage-analytics#AC-09 and the buffer: lesson-tasks -----------------------------------------------------------


def test_tc_81_lesson_tasks_outlive_a_drain_and_count_unrecorded_entries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-81: a buffer with 2 entries naming X, Context sample-task, which closed in the window;
    X is used in sample-task and other-task. `usage lessons`; table: 1 lesson-task of 2 (the
    positive); the buffer drained; table: still 1 (kit-usage-analytics#AC-09); an unrecorded entry naming X for
    other-task; table: 2."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", counts=_skill(x, main=1)),
        _rec(_sid(2), "other-task", event="handoff", counts=_skill(x, main=1)),
    )
    naming = {"Context": "sample-task", "Finding": "zz", "Entity": "orchestrate"}
    buffer = folder / ".ai" / "learnings.md"
    _write(
        buffer,
        _buffer(
            _entry("[2027-01-08] first zz", naming),
            _entry("[2027-01-09] second zz", naming),
        ),
    )

    _, recorded = _run(capsys, ["usage", "lessons", "--project", str(folder)])
    before = _row(_part(_table(capsys, folder), "Kit entities"), x)[8]
    _write(buffer, _buffer())
    after = _row(_part(_table(capsys, folder), "Kit entities"), x)[8]
    other = {"Context": "other-task", "Finding": "zz", "Entity": "orchestrate"}
    _write(buffer, _buffer(_entry("[2027-01-10] third zz", other)))
    unrecorded = _row(_part(_table(capsys, folder), "Kit entities"), x)[8]

    assert recorded == ["usage lessons: recorded 2, already recorded 0"]
    assert before == "1 of 2 tasks, too few for a rate"
    assert after == "1 of 2 tasks, too few for a rate"
    assert unrecorded == "2 of 2 tasks, too few for a rate"


def test_tc_83_the_share_of_lessons_under_none_derived_is_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-83: a buffer with 4 entries without Entity, 3 naming `task-learnings` in their Finding
    and 1 naming nothing derivable: the share 1 of 4."""
    folder = _project(tmp_path)
    _ledger(
        folder, _rec(_sid(1), "sample-task", counts={"tools": {"main": {"Bash": 1}}})
    )
    named = {
        "Context": "zz-note",
        "Finding": "the task-learnings step ran",
        "Impact": "zz",
    }
    plain = {"Context": "zz-note", "Finding": "nothing named here", "Impact": "zz"}
    _write(
        folder / ".ai" / "learnings.md",
        _buffer(
            *(_entry(f"[2027-01-0{n}] named zz {n}", named) for n in (5, 6, 7)),
            _entry("[2027-01-08] plain zz", plain),
        ),
    )

    lines = _table(capsys, folder)

    assert (
        _coverage(lines, "- lessons counted under")
        == "- lessons counted under none (derived): 1 of 4 lessons of the window"
    )


# --- learnings-storage-and-sharing#T17: the table reads the store's lessons too ------------------

_NAMED = {
    "Context": "zz-note",
    "Finding": "the task-learnings step ran",
    "Impact": "zz",
}
_PLAIN = {"Context": "zz-note", "Finding": "nothing named here", "Impact": "zz"}
_LESSONS_LINE = "- lessons counted under"


def _lessons_line(derived: int, lessons: int) -> str:
    return (
        f"{_LESSONS_LINE} none (derived): {derived} of {lessons} lessons of the window"
    )


def test_t17_the_table_counts_the_store_entries_beside_the_buffer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """learnings-storage-and-sharing#T17: the table's lessons are the legacy buffer's and those of
    every top-level store file but `README.md`, as `usage lessons` reads them: 1 in the buffer and
    2 in a default file and its part file are 3 lessons of the window, the one naming nothing
    under none (derived). The shapes no reader counts, each naming nothing (`README.md`'s example,
    `notes.txt`, `sub/x.md`, a fenced heading), add none. Must not be 1 (the buffer alone) or 4 to
    7 (a shape counted)."""
    folder = _project(tmp_path)
    _ledger(
        folder, _rec(_sid(1), "sample-task", counts={"tools": {"main": {"Bash": 1}}})
    )
    fenced = "```markdown\n### [2027-01-09] fenced zz\n- **Context**: zz-note\n```\n\n"
    _write(
        folder / ".ai" / "learnings.md",
        _buffer(_entry("[2027-01-05] legacy zz", _NAMED)),
    )
    _store_file(
        folder, "alpha-task.md", _entry("[2027-01-06] default zz", _NAMED) + fenced
    )
    _store_file(folder, "alpha-task--2.md", _entry("[2027-01-07] part zz", _PLAIN))
    _store_file(folder, "README.md", _entry("[2027-01-08] readme zz", _PLAIN))
    _store_file(folder, "notes.txt", _entry("[2027-01-10] notes zz", _PLAIN))
    _store_file(folder, "sub/x.md", _entry("[2027-01-11] nested zz", _PLAIN))

    lines = _table(capsys, folder)

    assert _coverage(lines, _LESSONS_LINE) == _lessons_line(1, 3)


def test_t17_an_entry_recorded_from_the_buffer_counts_once_when_a_store_file_holds_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """learnings-storage-and-sharing#T17: an entry `usage lessons` recorded from the legacy buffer,
    then drained and written in a store file under the same date and heading, counts once, by its
    record: the key is the date and the heading only. Beside it, an unrecorded store entry naming
    nothing: 2 lessons of the window, 1 under none (derived). Must not be 0 of 1 (the store
    unread) or 2 of 3 (the moved entry counted from the store as well as from its record)."""
    folder = _project(tmp_path)
    _ledger(
        folder, _rec(_sid(1), "sample-task", counts={"tools": {"main": {"Bash": 1}}})
    )
    buffer = folder / ".ai" / "learnings.md"
    _write(buffer, _buffer(_entry("[2027-01-05] moved zz", _NAMED)))
    _, recorded = _run(capsys, ["usage", "lessons", "--project", str(folder)])
    _write(buffer, _buffer())
    _store_file(
        folder,
        "alpha-task.md",
        _entry("[2027-01-05] moved zz", _PLAIN),
        _entry("[2027-01-06] new zz", _PLAIN),
    )

    lines = _table(capsys, folder)

    assert recorded == ["usage lessons: recorded 1, already recorded 0"]
    assert _coverage(lines, _LESSONS_LINE) == _lessons_line(1, 2)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("learnings.md", "learnings/alpha-task.md"),
        ("learnings/a--2.md", "learnings/a.md"),
    ],
)
def test_t17_an_unrecorded_entry_two_files_hold_counts_once_by_its_first_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], first: str, second: str
) -> None:
    """learnings-storage-and-sharing#T17: one date and heading in two files of the listing, never
    recorded, is one lesson in the table, by the copy first in the listing order, as `usage
    lessons` records it: the legacy buffer's before a store file's, a part file's before its
    default file's (`-` sorts before `.`). The first copy names a step and the second names
    nothing, so the line reads 0 of 1 before `usage lessons` runs and after it, which records 1 and
    holds the other as already recorded. Must not be 1 of 2 (each copy counted) or 1 of 1 (the
    second copy kept)."""
    folder = _project(tmp_path)
    _ledger(
        folder, _rec(_sid(1), "sample-task", counts={"tools": {"main": {"Bash": 1}}})
    )
    _write(folder / ".ai" / first, _buffer(_entry("[2027-01-05] twice zz", _NAMED)))
    _write(folder / ".ai" / second, _buffer(_entry("[2027-01-05] twice zz", _PLAIN)))

    before = _coverage(_table(capsys, folder), _LESSONS_LINE)
    _, recorded = _run(capsys, ["usage", "lessons", "--project", str(folder)])
    after = _coverage(_table(capsys, folder), _LESSONS_LINE)

    assert recorded == ["usage lessons: recorded 1, already recorded 1"]
    assert (before, after) == (_lessons_line(0, 1), _lessons_line(0, 1))


@pytest.mark.parametrize(
    ("plant", "lessons"),
    [("a folder where a store file belongs", 2), ("a file where the store belongs", 1)],
)
def test_t17_the_table_counts_the_readable_files_of_a_store_it_cannot_wholly_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plant: str, lessons: int
) -> None:
    """learnings-storage-and-sharing#T17 (G-3, CH-35): a folder where a store file belongs adds no
    lesson, and the buffer's and a readable store file's still count (2); a file where the store
    folder belongs is a store that cannot be read, and the buffer's lesson still counts (1). The
    table prints either way, as it does for an unreadable buffer."""
    folder = _project(tmp_path)
    _ledger(
        folder, _rec(_sid(1), "sample-task", counts={"tools": {"main": {"Bash": 1}}})
    )
    _write(
        folder / ".ai" / "learnings.md",
        _buffer(_entry("[2027-01-05] legacy zz", _PLAIN)),
    )
    if plant == "a folder where a store file belongs":
        _store_file(folder, "alpha-task.md", _entry("[2027-01-06] stored zz", _PLAIN))
        (folder / ".ai" / "learnings" / "zz-broken.md").mkdir()
    else:
        _write(
            folder / ".ai" / "learnings",
            _buffer(_entry("[2027-01-06] in a file zz", _PLAIN)),
        )

    lines = _table(capsys, folder)

    assert _coverage(lines, _LESSONS_LINE) == _lessons_line(lessons, lessons)


# --- kit-usage-analytics#UC-03 step 6: the join diagnostics -----------------------------------------------------------


def test_tc_84_coverage_lists_the_seven_join_diagnostics_by_their_headings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-84: the 7 numbered headings of metric-validity-check's `join-diagnostics.md` are the 7
    diagnostics Coverage lists, in order (the file's sign `≥` printed as `>=`); gap distribution
    and window sensitivity read not applicable; the spot-read is left to the reader."""
    reference = (
        repository_root()
        / "plugins/operations/skills/metric-validity-check/references/join-diagnostics.md"
    )
    headings = re.findall(
        r"^### ([0-9]) — (.+)$", reference.read_text(encoding="utf-8"), re.M
    )
    assert [number for number, _ in headings] == [str(n) for n in range(1, 8)]
    names = [title.replace("≥", ">=") for _, title in headings]
    folder = _project(tmp_path)
    tools = {"tools": {"main": {"Bash": 1}}}
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", counts=tools),
        _rec(_sid(2), UNATTRIBUTED, event="sweep", counts=tools),
    )

    coverage = _part(_table(capsys, folder), "Coverage")

    listed = [line for line in coverage if re.match(r"  [0-9]\. ", line)]
    assert [line.split(". ", 1)[1].split(": ", 1)[0] for line in listed] == names
    assert listed[1].endswith(usage_report.NO_TIME_WINDOW)
    assert listed[5].endswith(usage_report.NO_TIME_WINDOW)
    assert "left to the person reading" in listed[3]
    assert "by store folder and by thread" in listed[4]


def test_records_of_two_kit_versions_are_both_read_and_a_missing_key_is_0_uses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Design §Table, "a record whose `counts` lacks a key reads as 0 uses": an older kit's record
    holds `tools` and no `skills`; a newer one holds both. Counted by hand: Bash 3 + 4 = 7, X 2
    (the older record adds none), and both versions are named."""
    folder = _project(tmp_path)
    x = _id("orchestrate")
    older = {
        **_rec(_sid(1), "a-task", counts={"tools": {"main": {"Bash": 3}}}),
        "kit": "0.1.0",
    }
    newer = _rec(
        _sid(2), "b-task", counts={"tools": {"main": {"Bash": 4}}, **_skill(x, main=2)}
    )
    _ledger(folder, older, newer)

    lines = _table(capsys, folder)

    assert _row(_part(lines, "Context tables"), "Bash")[1] == "7"
    assert _row(_part(lines, "Kit entities"), x)[2:5] == ["2", "0", "0"]
    assert (
        _coverage(lines, "- kit versions")
        == "- kit versions that counted: 0.0.0-test, 0.1.0"
    )


# --- kit-usage-analytics#TC-51: a malformed ledger line ----------------------------------------------------------------


def test_tc_51_a_malformed_line_is_skipped_counted_and_named_with_the_last_good_date(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """kit-usage-analytics#TC-51: kit-usage-analytics#TC-49's ledger, a good record, a line that is not JSON, a good record (both dated
    2026-12-11): line 2 is skipped and counted, and Coverage names the block at line 2 with the
    date of the last good record. The good records still count: one row."""
    folder = _project(tmp_path)
    good = json.dumps(
        _rec(
            _sid(1),
            "other-task",
            day="2026-12-11",
            counts={"tools": {"main": {"Bash": 1}}},
        )
    )
    _write(ledger_path(folder), f"{good}\nthis is not json\n{good}\n")

    lines = _table(capsys, folder, "2026-12-05", "2026-12-12")

    assert (
        _coverage(lines, "- ledger blocked")
        == "- ledger blocked at line 2; appends stopped since 2026-12-11 (folder .)"
    )
    assert _coverage(lines, "- ledger lines not counted") == (
        "- ledger lines not counted: malformed 1, of an unknown version 0, of an unknown shape 0"
    )
    assert (
        _coverage(lines, "- sessions measured")
        == "- sessions measured: 1; not measured: 0"
    )


# --- the window rule over random ledgers -----------------------------------------------------------

_PROPERTY_SEEDS = range(400)
_FIRST = datetime.date(2027, 1, 1)
_SPAN_DAYS = 21
_SLUGS = (UNATTRIBUTED, "sample-task", "other-task", "third-task")
_EVENTS = ("handoff", "close", "sweep")
# Dates of the ledger's shape that name no day: the table counts such a record in no window.
_NO_DAY = ("2027-13-45", "2027-02-30")
# The generated uses: one tool per thread.
_TOOLS = (("main", "Bash"), ("agent", "Read"))


def _random_ledgers(
    rnd: random.Random, root: Path
) -> tuple[list[Path], list[tuple[int, LedgerRecord]]]:
    """One to three folders (the project and up to two repositories), one to five sessions of
    one to three slugs each, `unattributed` among them, each kept in one or two folders; one to
    fourteen records of any event, dated over 21 days in any order, measured or not. In half the
    seeds `at` never goes back, a third of the records sharing the `at` of the one before; in the
    other half each record draws its own `at` from 41 hours, so a ledger can hold an older `at`
    below a newer one, and ties happen. In two seeds in five, three records in ten carry a date
    that names no day. Writes each folder's ledger and returns the folders and the records with
    their folder's place in that list, in the order written."""
    folders = [root, *(root / f"repo-{n}" for n in range(rnd.randint(0, 2)))]
    for folder in folders[1:]:
        (folder / ".git").mkdir(parents=True)
    homes = {
        _sid(n): (
            rnd.sample(_SLUGS, rnd.randint(1, 3)),
            rnd.sample(range(len(folders)), min(len(folders), rnd.randint(1, 2))),
        )
        for n in range(rnd.randint(1, 5))
    }
    skewed = rnd.random() < 0.5
    no_day = 0.3 if rnd.random() < 0.4 else 0.0
    clock = datetime.datetime(2027, 1, 1)
    written: list[tuple[int, LedgerRecord]] = []
    for _ in range(rnd.randint(1, 14)):
        session = rnd.choice(sorted(homes))
        slugs, places = homes[session]
        measured = rnd.random() < 0.75
        tools = {thread: {name: rnd.randint(0, 5)} for thread, name in _TOOLS}
        at = clock
        if skewed:
            at += datetime.timedelta(hours=rnd.randint(0, 40))
        elif rnd.random() >= 1 / 3:
            clock += datetime.timedelta(minutes=rnd.randint(1, 900))
        day = _FIRST + datetime.timedelta(days=rnd.randrange(_SPAN_DAYS))
        record = _rec(
            session,
            rnd.choice(slugs),
            day=rnd.choice(_NO_DAY) if rnd.random() < no_day else day.isoformat(),
            event=rnd.choice(_EVENTS),
            measured=measured,
            counts={"tools": tools} if measured else {},
            at=at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        written.append((rnd.choice(places), record))
    for place, folder in enumerate(folders):
        mine = [record for home, record in written if home == place]
        if mine:
            _ledger(folder, *mine)
    return folders, written


def _names_a_day(text: str) -> bool:
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _oldest_first(
    written: Sequence[tuple[int, LedgerRecord]],
) -> list[LedgerRecord]:
    """The records from the oldest to the newest by the rule: by `at`, then folder, then place
    in that folder's ledger."""
    lines: dict[int, int] = {}
    keyed: list[tuple[tuple[str, int, int], LedgerRecord]] = []
    for home, record in written:
        lines[home] = lines.get(home, 0) + 1
        keyed.append(((str(record["at"]), home, lines[home]), record))
    return [record for _, record in sorted(keyed, key=lambda item: item[0])]


def _by_the_rule(
    written: Sequence[tuple[int, LedgerRecord]],
) -> tuple[dict[str, LedgerRecord], dict[tuple[str, str], LedgerRecord]]:
    """The rule, worked out apart from the table, skipping each record whose date names no day:
    each session's record that places it (its newest measured record, else its newest record),
    and each (session, slug)'s newest measured record."""
    places: dict[str, LedgerRecord] = {}
    pairs: dict[tuple[str, str], LedgerRecord] = {}
    for record in _oldest_first(written):
        if not _names_a_day(str(record["date"])):
            continue
        session = str(record["session"])
        measured = record["measured"] is True
        held = places.get(session)
        if measured or held is None or held["measured"] is not True:
            places[session] = record
        if measured:
            pairs[(session, str(record["slug"]))] = record
    return places, pairs


def _tool_uses(record: LedgerRecord) -> dict[str, int]:
    """A generated record's uses per tool (`_TOOLS`), 0s left out."""
    counts = cast(Mapping[str, Mapping[str, Mapping[str, int]]], record["counts"])
    tools = counts.get("tools", {})
    return {
        name: tools[thread][name]
        for thread, name in _TOOLS
        if tools.get(thread, {}).get(name)
    }


def _window_rule_problems(
    model: usage_report.Model,
    places: Mapping[str, LedgerRecord],
    pairs: Mapping[tuple[str, str], LedgerRecord],
) -> list[str]:
    """What breaks the rule in one window's table: its sessions measured and not measured must be
    the ones the rule places in the window, no session with a measured record may read not
    measured, its rows must be of its measured sessions only, its uses must be each session's
    placing record's, and its task cells each (session, slug)'s newest measured record's."""
    window = f"{model.since}..{model.until}"
    here = {
        session
        for session, record in places.items()
        if model.since.isoformat() <= str(record["date"]) <= model.until.isoformat()
    }
    measured = {s for s, record in places.items() if record["measured"] is True}
    uses: dict[str, int] = {}
    for session in here & measured:
        for name, count in _tool_uses(places[session]).items():
            uses[name] = uses.get(name, 0) + count
    cells: dict[tuple[str, str], int] = {}
    for (session, slug), record in pairs.items():
        if session in here and slug != UNATTRIBUTED:
            for name, count in _tool_uses(record).items():
                cells[(name, slug)] = cells.get((name, slug), 0) + count
    checks = {
        "sessions measured": set(model.sessions) == here & measured,
        "sessions not measured": model.not_measured == here - measured,
        "a session with a measured record read not measured": not (
            model.not_measured & measured
        ),
        "rows of a session the window does not hold": (
            {session for session, _ in model.rows} == set(model.sessions)
        ),
        "uses": uses
        == {key[1]: use.total for key, use in model.totals.items() if use.total},
        "task cells": cells
        == {
            (key[1], slug): count
            for key, per_task in model.tasks.items()
            for slug, count in per_task.items()
        },
    }
    return [f"{name} in {window}" for name, held in checks.items() if not held]


def _windows(cuts: Sequence[int]) -> list[tuple[datetime.date, datetime.date]]:
    """The adjacent windows the 21-day span falls into when cut before each day of `cuts`."""
    edges = [0, *cuts, _SPAN_DAYS]
    return [
        (
            _FIRST + datetime.timedelta(days=start),
            _FIRST + datetime.timedelta(days=end - 1),
        )
        for start, end in zip(edges[:-1], edges[1:], strict=True)
    ]


def test_the_window_rule_holds_over_seeded_random_ledgers(tmp_path: Path) -> None:
    """For each seed: random ledgers in one to three folders, a span of 21 days cut at random
    into two windows and into three, and the tables (the real `build_model` over the real folder
    reads) of every window and of the whole span. Each table is held to the rule worked out
    apart from it (`_by_the_rule`): a session with a record that names a day sits in exactly one
    window of a cut, the window of its newest measured record, else of its newest record that
    names a day, so the windows' figures sum to the whole's. Guard: the seeds cover sessions never measured, tied
    `at` values, one session in two folders, an `at` that goes back within one ledger, and a
    session never measured whose newest record names no day."""
    registry = load_manifest().registry
    failures: dict[int, list[str]] = {}
    covered = {
        "never measured": 0,
        "tied at": 0,
        "two folders": 0,
        "at goes back in a ledger": 0,
        "newest record names no day": 0,
    }
    for seed in _PROPERTY_SEEDS:
        rnd = random.Random(seed)
        root = tmp_path / f"seed-{seed}"
        made, written = _random_ledgers(rnd, root)
        paths = usage_sweep.usage_folders(root)
        assert paths == made, seed  # the rule's folder order is the table's
        folders = [
            usage_report._folder(path, usage_sweep.folder_label(path, root))  # pyright: ignore[reportPrivateUsage]
            for path in paths
        ]
        places, pairs = _by_the_rule(written)
        two = [rnd.randint(1, _SPAN_DAYS - 1)]
        three = sorted(rnd.sample(range(1, _SPAN_DAYS), 2))
        problems = [
            problem
            for since, until in [*_windows(two), *_windows(three), *_windows([])]
            for problem in _window_rule_problems(
                usage_report.build_model(folders, since, until, registry), places, pairs
            )
        ]
        if problems:
            failures[seed] = sorted(problems)
        never = {s for s, record in places.items() if record["measured"] is not True}
        covered["never measured"] += bool(never)
        ats = [str(r["at"]) for _, r in written]
        covered["tied at"] += len(set(ats)) < len(ats)
        homes = {(str(r["session"]), home) for home, r in written}
        covered["two folders"] += len(homes) > len({session for session, _ in homes})
        covered["at goes back in a ledger"] += any(
            mine != sorted(mine)
            for mine in (
                [str(record["at"]) for home, record in written if home == place]
                for place in range(len(made))
            )
        )
        newest = {str(record["session"]): record for record in _oldest_first(written)}
        covered["newest record names no day"] += any(
            not _names_a_day(str(newest[session]["date"])) for session in never
        )

    assert not failures, dict(list(failures.items())[:5])
    assert all(count >= 5 for count in covered.values()), covered


# --- kit-usage-analytics#TC-88: the modules import the standard library only ----------------------------------------

_NETWORK = ("socket", "ssl", "http", "urllib", "ftplib", "smtplib", "xmlrpc")
_SOURCE = repository_root() / "plugins" / "core"
_MODULES = (
    _SOURCE / "src" / "lemmi_ai_kit" / "usage_ledger.py",
    _SOURCE / "src" / "lemmi_ai_kit" / "usage_report.py",
    _SOURCE / "src" / "lemmi_ai_kit" / "usage_sweep.py",
    _SOURCE / "src" / "lemmi_ai_kit" / "usage_tokens.py",
    _SOURCE / "skills" / "task-learnings" / "scripts" / "extract_sessions.py",
)


def _import_problems(source: str) -> tuple[list[str], int]:
    """Imports outside the standard library and the kit's own package, and network modules."""
    outside, count = non_standard_imports(source)
    network = [name.name for name in imported_names(source) if name.name in _NETWORK]
    return [name.name for name in outside] + network, count


def test_tc_88_the_ledger_report_sweep_and_extractor_import_the_standard_library_only() -> (
    None
):
    """Every import of each module in `_MODULES` is in `sys.stdlib_module_names` (or the kit's own
    package), and none is a network module. Guard: each module's import count is printed and
    above 0; a planted `urllib.request` import and a planted third-party import are caught."""
    for module in _MODULES:
        problems, count = _import_problems(module.read_text(encoding="utf-8"))
        print(f"kit-usage-analytics#TC-88: {module.name} reads {count} import(s)")
        assert count > 0, module
        assert problems == [], (module.name, problems)
    assert _import_problems("import urllib.request\n")[0] == ["urllib"]
    assert _import_problems("import requests\n")[0] == ["requests"]
    assert _import_problems("from http import client\n")[0] == ["http"]


# --- token capture's keys move today's table in one Coverage line only ---------------------------
#
# The ledger is the one tests/test_usage_ledger.py's token cases write: the real extractor over
# their synthetic store, then the real `usage append`.

_TOKEN_WINDOW = ("2026-12-01", "2026-12-31")
_NOT_COUNTED = "- records not counted in the sessions' transcripts: "


def _capture_keys_removed(counts: object) -> tuple[dict[str, object], set[str]]:
    """`counts` without the keys token capture adds, and which of them it held with a figure in
    it: `tokens` and `loadVersions` at its top, `skills.spanTokens` (any skill's entry, or one of
    `skillsByName`, as `skillsByName.spanTokens`) and `workflows.tokens` (any kind's). An entry
    left with nothing in it is dropped: a ledger written without capture holds no such entry."""
    kept = dict(_tk_dict(counts))
    held = {key for key in ("tokens", "loadVersions") if kept.pop(key, None)}
    for group, inner in (
        ("skills", "spanTokens"),
        ("skillsByName", "spanTokens"),
        ("workflows", "tokens"),
    ):
        if group not in kept:
            continue
        entries = {
            name: _tk_dict(entry) for name, entry in _tk_dict(kept[group]).items()
        }
        if any(entry.get(inner) for entry in entries.values()):
            held.add(f"{group}.{inner}")
        rests = {
            name: {key: value for key, value in entry.items() if key != inner}
            for name, entry in entries.items()
        }
        # An entry that held only capture's figure (a kind no result names) is not written
        # without it: the extractor adds a kind for a counted run, or for a non-zero figure.
        kept[group] = {name: rest for name, rest in rests.items() if rest}
    return kept, held


def test_token_keys_leave_the_other_parts_unchanged_and_unreadable_usage_moves_one_coverage_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The ledger `usage append` writes of the token store's two sessions, and two copies of it:
    one with token capture's keys removed (`tokens`, every `spanTokens`, every Workflow kind's
    `tokens` and `loadVersions`), one with `unreadableUsage` 6 added to session B's record. The
    first copy's table is the ledger's in every part but Tokens, line for line (that part prints
    the ledger's figures, and reads not measured for the copy); the second's differs in one line
    only, Coverage's records-not-counted line, which names `unreadableUsage 6` beside A's Bash
    call left open. Guard: the ledger holds all four keys with figures in them, the kind that
    held only tokens is in the ledger and not in the first copy, and the table prints
    plan-critic's Kit entities row with its two loads on the main thread."""
    ledger = _project(tmp_path / "ledger")
    _run(capsys, _append_argv(_token_aggregate(tmp_path / "capture"), ledger))
    text = ledger_path(ledger).read_text(encoding="utf-8")
    records: list[LedgerRecord] = [json.loads(line) for line in text.splitlines()]
    stripped: list[LedgerRecord] = []
    held: set[str] = set()
    for record in records:
        counts, removed = _capture_keys_removed(record["counts"])
        stripped.append({**record, "counts": counts})
        held |= removed
    assert held == {"tokens", "loadVersions", "skills.spanTokens", "workflows.tokens"}
    # The kind that held only tokens (`unnamed`) is in the ledger and gone from the copy.
    assert "unnamed" in _tk_dict(_tk_dict(records[0]["counts"])["workflows"])
    assert "unnamed" not in _tk_dict(_tk_dict(stripped[0]["counts"])["workflows"])
    assert [record["notCounted"] for record in records] == [
        {"unparsedCommands": 1},
        {},
    ]
    without = _project(tmp_path / "without")
    _ledger(without, *stripped)
    unreadable = _project(tmp_path / "unreadable")
    _ledger(
        unreadable, records[0], {**records[1], "notCounted": {"unreadableUsage": 6}}
    )

    table = _table(capsys, ledger, *_TOKEN_WINDOW)
    without_table = _table(capsys, without, *_TOKEN_WINDOW)
    unreadable_table = _table(capsys, unreadable, *_TOKEN_WINDOW)

    assert _row(_part(table, "Kit entities"), _id("plan-critic"))[2] == "2"
    assert _without_part(without_table, "Tokens") == _without_part(table, "Tokens")
    assert len(unreadable_table) == len(table)
    moved = [
        (line, other)
        for line, other in zip(table, unreadable_table, strict=True)
        if line != other
    ]
    six = f"{_NOT_COUNTED}unparsedCommands 1, unreadableUsage 6"
    assert moved == [(f"{_NOT_COUNTED}unparsedCommands 1", six)]
    assert _coverage(unreadable_table, _NOT_COUNTED) == six


# --- the Tokens part: its place, the other parts unmoved, an unreadable ledger -------------------
#
# The ledger is the Tokens part's mixed window (tests/test_usage_tokens.py): two sessions with
# token figures, one measured without them, one never measured, an `unreadableUsage` of 2.

_SEVEN_PARTS = [
    "### Kit entities",
    "### Mandated skills",
    "### Never used",
    "### Unregistered names",
    "### Context tables",
    "### Tokens",
    "### Coverage",
]


def test_the_part_remover_takes_out_one_part_whole() -> None:
    """Guard: the remover the cases below lean on takes a planted part from its heading to the
    next part's, and raises on a part that is not there."""
    lines = ["### A", "- a", "", "### B", "- b", "", "### C", "- c"]
    assert _without_part(lines, "B") == ["### A", "- a", "", "### C", "- c"]
    with pytest.raises(ValueError):
        _without_part(lines, "D")


def test_token_figures_print_in_their_own_part_and_move_no_other_part(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The mixed window's ledger, and a copy with every token key removed (`tokens`, every
    `spanTokens`, every kind's `tokens` and `loadVersions`; `notCounted` kept): both tables print
    the seven parts in order, Tokens between Context tables and Coverage, and the six other parts
    are the same line for line. Guard: the ledger held all four keys, the two Tokens parts differ
    (figures over two sessions, then not measured over three), and Coverage names the
    `unreadableUsage` of 2 in both."""
    records = _mixed_window()
    stripped: list[LedgerRecord] = []
    held: set[str] = set()
    for record in records:
        counts, removed = _capture_keys_removed(record["counts"])
        stripped.append({**record, "counts": counts})
        held |= removed
    assert held == {"tokens", "loadVersions", "skills.spanTokens", "workflows.tokens"}
    with_figures = _project(tmp_path / "with")
    _ledger(with_figures, *records)
    without = _project(tmp_path / "without")
    _ledger(without, *stripped)

    table = _table(capsys, with_figures)
    copy = _table(capsys, without)

    for lines in (table, copy):
        assert [line for line in lines if line.startswith("#")] == _SEVEN_PARTS
        assert _coverage(lines, _NOT_COUNTED) == f"{_NOT_COUNTED}unreadableUsage 2"
    assert _without_part(copy, "Tokens") == _without_part(table, "Tokens")
    assert _part(table, "Tokens")[1] == (
        "- sessions with token figures: 2; measured without them: 1; not measured: 1; "
        "token figures not read: 0"
    )
    assert _part(copy, "Tokens")[1:3] == [
        "not measured: no session record in the window holds token figures",
        "- sessions with token figures: 0; measured without them: 3; not measured: 1; "
        "token figures not read: 0",
    ]


def test_an_unreadable_ledger_is_named_in_the_tokens_part_beside_the_figures_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A project whose ledger holds the mixed window, and a repository inside it whose ledger is
    a directory the table cannot read: Coverage names the repository's folder as before, and the
    Tokens part names it, by the same label, in its denominators and prints the project's
    figures."""
    folder = _project(tmp_path)
    _ledger(folder, *_mixed_window())
    repository = _repo(folder / "repo-r", ignores_usage=True)
    ledger_path(repository).mkdir(parents=True)

    table = _table(capsys, folder)

    assert _coverage(table, "- ledger could not be read (folder repo-r): ")
    tokens = _part(table, "Tokens")
    assert tokens[1] == (
        "- sessions with token figures: 2; measured without them: 1; not measured: 1; "
        "token figures not read: 0; ledgers that could not be read: folder repo-r"
    )
    assert _row(tokens, "main") == ["main", "m-a", "3", "45", "2", "31", "0", "300"]
    assert _row(tokens, "alpha-task") == ["alpha-task", "1", "47", "35", "300"]


# --- the team source: another member's records, each counted once --------------------------------
#
# A folder of the table that opts in (`share = true` in its `.ai/kit-usage.toml`, in a git
# repository) adds its team files as one more source. The team files are planted here, name and
# lines chosen, in the pattern the share writes: `.ai/team-usage/<YYYY-MM>/<YYYYMMDD>T<HHMMSS>Z-
# <event>-<8 hex>.jsonl`, each line a ledger line. The cases about the model run the table's own
# steps (`_merge`); the others read the printed table.

_SHARE = "share = true\n"
_TEAM = ".ai/team-usage"
_UNSHARED = "- this machine's records the table counts that no team folder holds: "
_BASH = ("tool", "Bash", "")


def _opt_in(folder: Path, text: str = _SHARE) -> Path:
    return _write(folder / ".ai" / "kit-usage.toml", text)


def _team_name(stamp: str, event: str = "close", suffix: str = "0000000a") -> str:
    """A team file's path under `.ai/team-usage/`, written at `stamp` (`YYYYMMDDTHHMMSS`): the
    month folder of that time, then the time, the run's kind and 8 hex digits."""
    return f"{stamp[:4]}-{stamp[4:6]}/{stamp}Z-{event}-{suffix}.jsonl"


def _team_file(repository: Path, name: str, *lines: Mapping[str, object] | str) -> Path:
    """A planted team file holding `lines`, each ending in LF: a record as its JSON, a text as
    it is."""
    text = "".join(
        (line if isinstance(line, str) else json.dumps(line)) + "\n" for line in lines
    )
    return _write(repository / ".ai" / "team-usage" / name, text)


def _bash(number: int) -> dict[str, object]:
    return {"tools": {"main": {"Bash": number}}}


def _merge(
    project: Path, since: str = _SINCE, until: str = _UNTIL
) -> tuple[usage_report.TeamSources, usage_report.Model]:
    """What `usage table` does before it prints: the project's folders read, the team source of
    each that opts in read and merged with them, and the model built over all of them."""
    paths = usage_sweep.usage_folders(project)
    folders = [
        usage_report._folder(path, usage_sweep.folder_label(path, project))  # pyright: ignore[reportPrivateUsage]
        for path in paths
    ]
    team = usage_report.read_team_sources(paths, project, folders)
    model = usage_report.build_model(
        [*folders, *team.folders],
        datetime.date.fromisoformat(since),
        datetime.date.fromisoformat(until),
        load_manifest().registry,
    )
    return team, model


def _source_records(source: usage_report.TeamSource) -> tuple[LedgerRecord, ...]:
    """The records a team source brings into the model."""
    assert source.folder is not None and source.folder.read is not None
    return source.folder.read.records


def _team_line(lines: Sequence[str], label: str = _TEAM) -> str:
    return _coverage(lines, f"- team files (folder {label}):")


def test_the_equality_key_agrees_with_records_equal_on_every_record_the_gate_accepts() -> (
    None
):
    """Team copies are found through one text per record, never by comparing records in pairs.
    Over lines the ledger's gate accepts, two texts are equal exactly when `records_equal` says
    the records are: keys in another order, other spaces and an escaped letter give equal
    records and equal texts; another count, `measured` false and another slug give neither.
    Guard: the one value on which the two could part, a float count, is refused by the gate."""
    base = _rec(_sid(1), "sample-task", counts=_bash(2))
    text = json.dumps(base)
    lines = [
        text,
        json.dumps({key: base[key] for key in reversed(list(base))}),
        json.dumps(base, separators=(" , ", " : ")),
        text.replace('"sample-task"', '"s\\u0061mple-task"'),
        json.dumps({**base, "counts": _bash(3)}),
        json.dumps({**base, "measured": False}),
        json.dumps({**base, "slug": "other-task"}),
    ]
    read = parse_ledger_lines(("\n".join(lines) + "\n").encode("utf-8"))
    records = [line.record for line in read.lines]
    key = usage_report._equality_key  # pyright: ignore[reportPrivateUsage]

    assert len(records) == len(lines)
    assert len({line.encode("utf-8") for line in lines}) == len(lines)
    assert [records_equal(base, record) for record in records] == [True] * 4 + [
        False
    ] * 3
    assert [
        (records_equal(first, second), key(first) == key(second))
        for first in records
        for second in records
        if records_equal(first, second) != (key(first) == key(second))
    ] == []
    assert record_problem({**base, "counts": {"tools": {"main": {"Bash": 2.0}}}})


def test_an_equal_team_copy_counts_once_and_this_machines_copy_first(
    tmp_path: Path,
) -> None:
    """(1) This machine's ledger holds s1 with Bash 5; two team files hold s1 again, one with its
    keys in another order. Counted by hand: s1 counts once, from this machine's folder `.`,
    with Bash 5; 2 records read, both equal copies; the source brings no record. (2) No ledger;
    s2 with Bash 7 in two team files: s2 counts once, from the source, Bash 7; 2 records read, 1
    equal copy. Guard: the reordered line is not the ledger's line byte for byte, so only
    equality of values finds it."""
    mine = _project(tmp_path / "mine")
    _opt_in(mine)
    s1 = _rec(_sid(1), "sample-task", counts=_bash(5))
    _ledger(mine, s1)
    reordered = json.dumps({key: s1[key] for key in reversed(list(s1))})
    _team_file(mine, _team_name("20270108T130000"), s1)
    _team_file(mine, _team_name("20270108T140000", suffix="0000000b"), reordered)
    theirs = _project(tmp_path / "theirs")
    _opt_in(theirs)
    s2 = _rec(_sid(2), "sample-task", counts=_bash(7))
    _team_file(theirs, _team_name("20270108T130000"), s2)
    _team_file(theirs, _team_name("20270108T140000", suffix="0000000b"), s2)

    team, model = _merge(mine)
    their_team, their_model = _merge(theirs)

    assert reordered != json.dumps(s1)
    (source,) = team.sources
    assert (source.records, source.copies, source.conflicts) == (2, 2, 0)
    assert _source_records(source) == ()
    assert [(row.session, row.folder) for row in model.sessions.values()] == [
        (_sid(1), ".")
    ]
    assert model.totals[_BASH].main == 5
    (their_source,) = their_team.sources
    assert (their_source.records, their_source.copies, their_source.conflicts) == (
        2,
        1,
        0,
    )
    assert _source_records(their_source) == (s2,)
    assert [(row.session, row.folder) for row in their_model.sessions.values()] == [
        (_sid(2), _TEAM)
    ]
    assert their_model.totals[_BASH].main == 7


def test_differing_copies_of_one_session_identity_are_left_out_and_counted(
    tmp_path: Path,
) -> None:
    """(1) This machine holds s3 with Bash 5; a team file holds a record of s3's identity (its
    session, slug, event and `at`) with Bash 50. Counted by hand: s3 counts 5, not 50, not 55
    and not absent; 1 conflict. (2) No ledger; s4's identity in two team files with Bash 6 and
    60, and s5 with Bash 1 in a third: s4 counts nowhere, neither measured nor not measured; 2
    conflicts. Guard: s5 counts, Bash 1."""
    mine = _project(tmp_path / "mine")
    _opt_in(mine)
    s3 = _rec(_sid(3), "sample-task", counts=_bash(5))
    _ledger(mine, s3)
    _team_file(mine, _team_name("20270108T130000"), {**s3, "counts": _bash(50)})
    theirs = _project(tmp_path / "theirs")
    _opt_in(theirs)
    s4 = _rec(_sid(4), "sample-task", counts=_bash(6))
    _team_file(theirs, _team_name("20270108T130000"), s4)
    _team_file(
        theirs,
        _team_name("20270108T140000", suffix="0000000b"),
        {**s4, "counts": _bash(60)},
    )
    _team_file(
        theirs,
        _team_name("20270108T150000", suffix="0000000c"),
        _rec(_sid(5), "sample-task", counts=_bash(1)),
    )

    team, model = _merge(mine)
    their_team, their_model = _merge(theirs)

    (source,) = team.sources
    assert (source.records, source.copies, source.conflicts) == (1, 0, 1)
    assert [(row.session, row.folder) for row in model.sessions.values()] == [
        (_sid(3), ".")
    ]
    assert model.totals[_BASH].main == 5
    (their_source,) = their_team.sources
    assert (their_source.records, their_source.copies, their_source.conflicts) == (
        3,
        0,
        2,
    )
    assert set(their_model.sessions) == {_sid(5)}
    assert their_model.not_measured == set()
    assert their_model.totals[_BASH].main == 1


def test_a_record_two_team_sources_hold_counts_once_and_a_local_copy_wins_a_conflict(
    tmp_path: Path,
) -> None:
    """The project and its repository repo-r both opt in, and both team folders hold s1 (Bash
    3) in a file of one name. This machine holds s9 `measured: false`, and the project's team
    folder holds s9's identity measured, with Bash 50. Counted by hand: two sources, labelled
    `.ai/team-usage` and `repo-r/.ai/team-usage`; s1 counts once, from the project's source,
    and repo-r's source counts it as 1 equal copy; s9's team copy is a conflict, left out, so s9
    reads not measured and its Bash 50 counts nowhere: Bash 3 in all."""
    project = _project(tmp_path)
    inner = _repo(project / "repo-r", ignores_usage=True)
    s1 = _rec(_sid(1), "sample-task", counts=_bash(3))
    s9 = _rec(_sid(9), "sample-task", measured=False)
    _ledger(project, s9)
    name = _team_name("20270108T130000")
    _team_file(project, name, s1, {**s9, "measured": True, "counts": _bash(50)})
    _team_file(inner, name, s1)
    for folder in (project, inner):
        _opt_in(folder)

    team, model = _merge(project)

    assert [source.label for source in team.sources] == [_TEAM, f"repo-r/{_TEAM}"]
    assert [
        (source.records, source.copies, source.conflicts) for source in team.sources
    ] == [(2, 0, 1), (1, 1, 0)]
    assert [(row.session, row.folder) for row in model.sessions.values()] == [
        (_sid(1), _TEAM)
    ]
    assert model.not_measured == {_sid(9)}
    assert model.totals[_BASH].main == 3


def _lesson_at(key: str, entity: str, slug: str, at: str) -> LedgerRecord:
    return {**_lesson(slug, [entity], key), "at": at}


def test_a_lesson_counts_once_per_key_this_machines_record_first(
    tmp_path: Path,
) -> None:
    """Lesson keys. k1: this machine's record (entity zzent-a, task-one) and a team record with
    an earlier `at` (zzent-b, task-two). Team files only: k2 in file f-a at t2 (zzent-c,
    task-three) and in f-b at t1 < t2 (zzent-d, task-four), f-a named before f-b; k3 with one
    `at` in f-a (zzent-e, task-five) and f-b (zzent-f, task-six); k4 on lines 1 and 2 of f-c
    (zzent-g, task-seven; zzent-h, task-eight). Counted by hand: k1 this machine's record; k2
    f-b's, the earliest `at`, though its file is named later; k3 f-a's, the earlier file name;
    k4 line 1's. So the lesson-tasks are zzent-a: task-one, zzent-d: task-four, zzent-e:
    task-five, zzent-g: task-seven and nothing else; 4 lessons of the window, one per key; 7
    team records read and 4 of them left out."""
    project = _project(tmp_path)
    _opt_in(project)
    k1, k2, k3, k4 = (f"00000000000000a{n}" for n in range(1, 5))
    t1, t2, t3, t4 = (f"2027-01-05T1{n}:00:00Z" for n in range(4))
    _ledger(project, _lesson("task-one", ["zzent-a"], k1))
    _team_file(
        project,
        _team_name("20270106T120000", "lessons", "000000aa"),
        _lesson_at(k1, "zzent-b", "task-two", "2027-01-05T09:00:00Z"),
        _lesson_at(k2, "zzent-c", "task-three", t2),
        _lesson_at(k3, "zzent-e", "task-five", t3),
    )
    _team_file(
        project,
        _team_name("20270107T120000", "lessons", "000000bb"),
        _lesson_at(k2, "zzent-d", "task-four", t1),
        _lesson_at(k3, "zzent-f", "task-six", t3),
    )
    _team_file(
        project,
        _team_name("20270107T130000", "lessons", "000000cc"),
        _lesson_at(k4, "zzent-g", "task-seven", t4),
        _lesson_at(k4, "zzent-h", "task-eight", t4),
    )

    team, model = _merge(project)

    assert model.lesson_tasks == {
        "zzent-a": {"task-one"},
        "zzent-d": {"task-four"},
        "zzent-e": {"task-five"},
        "zzent-g": {"task-seven"},
    }
    assert model.lessons_in_window == 4
    (source,) = team.sources
    assert (source.records, source.lesson_copies, source.copies, source.conflicts) == (
        7,
        4,
        0,
        0,
    )


def test_the_table_counts_another_members_uses_closes_and_lessons(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """This machine: session a1 in task-one (orchestrate loaded once on the main thread, Read 3)
    and a2's hand-off record in task-two. Member B's team files: b1 in task-two (orchestrate
    once, Read 4) as a hand-off record, then again in B's close of task-two, and B's lesson
    naming orchestrate for task-two. Counted by hand: orchestrate 2 on the main thread over 2
    tasks, task-two a lesson-task of it (1 of 2); Read 7 on the main thread; task-two closed in
    the window, so no task is left unclosed. The control, the same folders with `share = true`
    removed: orchestrate 1 in task-one with no lesson-task, Read 3, and task-two unclosed for 9
    days."""
    project = _project(tmp_path)
    x = _id("orchestrate")
    uses: dict[str, object] = {**_skill(x, main=1), "tools": {"main": {"Read": 3}}}
    _ledger(
        project,
        _rec(_sid(1), "task-one", counts=uses),
        _rec(_sid(2), "task-two", event="handoff"),
    )
    theirs: dict[str, object] = {**_skill(x, main=1), "tools": {"main": {"Read": 4}}}
    _team_file(
        project,
        _team_name("20270108T100500", "handoff"),
        _rec(
            _sid(11),
            "task-two",
            event="handoff",
            counts=theirs,
            at="2027-01-08T10:00:00Z",
        ),
    )
    _team_file(
        project,
        _team_name("20270108T150500", "close", "0000000b"),
        _rec(_sid(11), "task-two", counts=theirs, at="2027-01-08T15:00:00Z"),
        {**_lesson("task-two", [x], "00000000000000b1"), "at": "2027-01-08T15:00:00Z"},
    )
    unclosed = "Tasks with session records in the window and no close record: "

    control = _table(capsys, project)
    _opt_in(project)
    lines = _table(capsys, project)

    entity = _row(_part(lines, "Kit entities"), x)
    assert (entity[2], entity[7], entity[8]) == (
        "2",
        "2: task-one (1), task-two (1)",
        "1 of 2 tasks, too few for a rate",
    )
    assert _row(_part(lines, "Context tables"), "Read")[1:4] == ["7", "0", "0"]
    mandated = _part(lines, "Mandated skills")
    assert f"{unclosed}0" in mandated
    assert not any(line.startswith("| task-two |") for line in mandated)
    their_entity = _row(_part(control, "Kit entities"), x)
    assert (their_entity[2], their_entity[7], their_entity[8]) == (
        "1",
        "1: task-one (1)",
        "0 of 1 tasks, too few for a rate",
    )
    assert _row(_part(control, "Context tables"), "Read")[1] == "3"
    assert f"{unclosed}1" in _part(control, "Mandated skills")
    assert _row(_part(control, "Mandated skills"), "task-two") == ["task-two", "9"]


def _tokens(responses: int, fresh: int, output: int, cached: int) -> dict[str, object]:
    """A record's `counts.tokens` as token capture writes it: one model key, `m-a`, on the main
    thread, with its responses, input, other output and cache read."""
    figures = {
        "responses": responses,
        "input": fresh,
        "outputOther": output,
        "cacheRead": cached,
    }
    return {"main": {"m-a": figures}}


def test_the_tokens_part_counts_another_members_token_figures(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The sources of the case above, with token figures: this machine's a1 in task-one carries
    them, a2's hand-off record in task-two does not; member B's b1 carries them in its hand-off
    record of task-two and in its later close record of task-two, beside B's lesson. Counted by
    hand: 2 sessions with figures, a2 measured without them; the model's row adds a1's figures to
    those of b1's newest record, its close, and never its hand-off's too (responses 2 + 3, output
    40 + 20, fresh input 10 + 7, cache read 300 + 100); the Tasks block holds task-two with b1's
    figures. The control, the same folders with `share = true` removed: 1 session with figures,
    a1's alone, and no task-two row."""
    project = _project(tmp_path)
    x = _id("orchestrate")
    mine: dict[str, object] = {
        **_skill(x, main=1),
        "tools": {"main": {"Read": 3}},
        "tokens": _tokens(2, 10, 40, 300),
    }
    _ledger(
        project,
        _rec(_sid(1), "task-one", counts=mine),
        _rec(_sid(2), "task-two", event="handoff"),
    )
    theirs: dict[str, object] = {**_skill(x, main=1), "tools": {"main": {"Read": 4}}}
    _team_file(
        project,
        _team_name("20270108T100500", "handoff"),
        _rec(
            _sid(11),
            "task-two",
            event="handoff",
            counts={**theirs, "tokens": _tokens(1, 3, 5, 0)},
            at="2027-01-08T10:00:00Z",
        ),
    )
    _team_file(
        project,
        _team_name("20270108T150500", "close", "0000000b"),
        _rec(
            _sid(11),
            "task-two",
            counts={**theirs, "tokens": _tokens(3, 7, 20, 100)},
            at="2027-01-08T15:00:00Z",
        ),
        {**_lesson("task-two", [x], "00000000000000b1"), "at": "2027-01-08T15:00:00Z"},
    )

    control = _part(_table(capsys, project), "Tokens")
    _opt_in(project)
    tokens = _part(_table(capsys, project), "Tokens")

    assert tokens[1] == (
        "- sessions with token figures: 2; measured without them: 1; not measured: 0; "
        "token figures not read: 0"
    )
    assert _row(tokens, "main") == ["main", "m-a", "5", "60", "0", "17", "0", "400"]
    assert _row(tokens, "task-one") == ["task-one", "1", "40", "10", "300"]
    assert _row(tokens, "task-two") == ["task-two", "1", "20", "7", "100"]
    assert control[1] == (
        "- sessions with token figures: 1; measured without them: 1; not measured: 0; "
        "token figures not read: 0"
    )
    assert _row(control, "main") == ["main", "m-a", "2", "40", "0", "10", "0", "300"]
    assert not [line for line in control if line.startswith("| task-two |")]


def test_the_tokens_part_names_no_team_source_among_the_ledgers_it_could_not_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The project opts in: its ledger holds a1 and its team file b1, each with token figures.
    Repository `repo-r` inside it opts in too, with a folder in its ledger's place, which the
    table cannot read, and a file in its team folder's place, so that team folder cannot be
    listed. Counted by hand: the Tokens part counts a1 and b1, and among the ledgers that could
    not be read names `folder repo-r` alone, neither team source, the one read nor the one not
    listed, since a team source is no ledger of this machine. Guard: Coverage names repo-r's
    ledger as unreadable and its team source as not measured, so both failures took place."""
    project = _project(tmp_path)
    _opt_in(project)
    _ledger(
        project, _rec(_sid(1), "task-one", counts={"tokens": _tokens(2, 10, 40, 300)})
    )
    _team_file(
        project,
        _team_name("20270108T150500"),
        _rec(
            _sid(11),
            "task-two",
            counts={"tokens": _tokens(3, 7, 20, 100)},
            at="2027-01-08T15:00:00Z",
        ),
    )
    repository = _repo(project / "repo-r", ignores_usage=True)
    _opt_in(repository)
    ledger_path(repository).mkdir(parents=True)
    _write(repository / ".ai" / "team-usage", "zz\n")
    unlisted = f"repo-r/{_TEAM}"

    lines = _table(capsys, project)
    tokens = _part(lines, "Tokens")

    assert tokens[1] == (
        "- sessions with token figures: 2; measured without them: 0; not measured: 0; "
        "token figures not read: 0; ledgers that could not be read: folder repo-r"
    )
    assert not [line for line in tokens if _TEAM in line]
    assert _coverage(lines, "- window:").endswith(
        f"; folders: ., repo-r, {_TEAM}, {unlisted}"
    )
    assert _coverage(lines, "- ledger could not be read (folder repo-r): ")
    assert _team_line(lines, unlisted) == (
        f"- team files (folder {unlisted}): not measured (something other than a folder "
        "is in its place)"
    )


def test_a_team_session_counts_in_the_window_of_its_newest_record_by_at_not_file_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Member B's session b2: its measured hand-off record (dated 2026-06-03, in the first week)
    sits in a team file named later than the file of its measured close record (dated
    2026-06-10, in the second week, with the later `at`); both files are in month folders far
    more than two months older than any run of this test. Counted by hand: the first week
    counts no session; the second counts b2 once, with the close record's 5 uses of
    orchestrate, not the hand-off's 2. Guard: the team line reads 2 files read, so both month
    folders were read."""
    project = _project(tmp_path)
    _opt_in(project)
    x = _id("orchestrate")
    _team_file(
        project,
        _team_name("20260701T090000", "handoff", "0000000b"),
        _rec(
            _sid(29),
            "sample-task",
            day="2026-06-03",
            event="handoff",
            counts=_skill(x, main=2),
            at="2026-06-03T18:00:00Z",
        ),
    )
    _team_file(
        project,
        _team_name("20260611T090000", "close", "0000000a"),
        _rec(
            _sid(29),
            "sample-task",
            day="2026-06-10",
            counts=_skill(x, main=5),
            at="2026-06-10T18:00:00Z",
        ),
    )

    first = _table(capsys, project, "2026-06-01", "2026-06-07")
    second = _table(capsys, project, "2026-06-08", "2026-06-14")

    assert _team_line(second).startswith(f"- team files (folder {_TEAM}): read 2, ")
    assert _sessions_line(first) == "- sessions measured: 0; not measured: 0"
    assert _part(first, "Kit entities") == ["", _NO_KIT_USE, ""]
    assert _sessions_line(second) == "- sessions measured: 1; not measured: 0"
    assert _row(_part(second, "Kit entities"), x)[2] == "5"


def test_another_members_unmeasured_record_never_moves_a_measured_session(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """This machine's measured record of a1 is dated 2027-01-06, in the first week; a team file
    holds member B's `measured: false` record of a1 (a close that named a1's hand-off), dated
    2027-01-12, in the second week, with a later `at`. Counted by hand: the first week counts a1
    measured, the second neither measured nor not measured. Guard: the team record is read and
    brought into the model, and the same record measured moves a1 to the second week."""
    tables: dict[bool, list[list[str]]] = {}
    for measured in (False, True):
        project = _project(tmp_path / f"measured-{measured}")
        _opt_in(project)
        _ledger(
            project, _rec(_sid(1), "sample-task", day="2027-01-06", counts=_bash(2))
        )
        _team_file(
            project,
            _team_name("20270112T130000"),
            _rec(
                _sid(1),
                "other-task",
                day="2027-01-12",
                measured=measured,
                counts=_bash(3) if measured else {},
                at="2027-01-12T12:00:00Z",
            ),
        )
        tables[measured] = [
            _table(capsys, project, *window) for window in (_EARLY, _LATE)
        ]

    assert [_sessions_line(lines) for lines in tables[False]] == [
        "- sessions measured: 1; not measured: 0",
        "- sessions measured: 0; not measured: 0",
    ]
    kept = (
        "records 1, of which equal copies counted once 0, lesson records of a key already "
        "counted 0, conflicts left out 0;"
    )
    assert kept in _team_line(tables[False][1])
    assert [_sessions_line(lines) for lines in tables[True]] == [
        "- sessions measured: 0; not measured: 0",
        "- sessions measured: 1; not measured: 0",
    ]


def test_the_team_line_counts_files_records_copies_and_lines_not_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Window 2027-01-04 to 2027-01-17. This machine's ledger: r1 (`at` and `date` in the
    window), r2 (`at` in it, `date` 2027-01-02, before it), r3 (`date` in it, `at` after it), r4
    (both in it). Team file f1: r4's copy and member B's b1; f2: B's b2, a line that is no JSON,
    a `"v": 2` line, a version-1 line of no known shape and B's b3, whose `date` is 2026-02-30,
    a day no calendar holds; and `notes.txt` in a month folder. Counted by hand: the source is
    `.ai/team-usage`; its line: 2 files read, 1 of another name, 3 records (b3 is not one), 1
    equal copy, 0 conflicts, lines not counted malformed 1, unknown version 1, unknown shape 2
    (b3 among them). This machine's records the table counts and no team folder holds: 2, r1
    and r3 (r2's `date` puts it in an earlier window, r4 is shared). The window of r2's date,
    2027-01-01 to 2027-01-03, counts r2 alone: 1, though no `at` of this machine falls in it.
    No `ledger blocked` line, and the ledger-lines-not-counted line is the one the table prints
    with `share = true` removed."""
    project = _project(tmp_path)
    _opt_in(project)
    r4 = _rec(_sid(4), "sample-task", day="2027-01-09", counts=_bash(1))
    _ledger(
        project,
        _rec(_sid(1), "sample-task", day="2027-01-08", counts=_bash(1)),
        _rec(
            _sid(2),
            "sample-task",
            day="2027-01-02",
            counts=_bash(1),
            at="2027-01-08T12:00:00Z",
        ),
        _rec(
            _sid(3),
            "sample-task",
            day="2027-01-15",
            counts=_bash(1),
            at="2027-01-20T12:00:00Z",
        ),
        r4,
    )
    _team_file(
        project,
        _team_name("20270110T130000"),
        r4,
        _rec(_sid(11), "sample-task", day="2027-01-10", counts=_bash(2)),
    )
    _team_file(
        project,
        _team_name("20270112T130000", "sweep", "0000000b"),
        _rec(_sid(12), "sample-task", day="2027-01-11", counts=_bash(2)),
        "this is not json",
        json.dumps({"v": 2, "type": "session"}),
        json.dumps({"v": 1, "type": "zz"}),
        _rec(_sid(13), "sample-task", day="2026-02-30", at="2027-01-12T12:00:00Z"),
    )
    _write(project / ".ai" / "team-usage" / "2027-01" / "notes.txt", "zz\n")

    lines = _table(capsys, project)
    earlier = _table(capsys, project, "2027-01-01", "2027-01-03")
    (project / ".ai" / "kit-usage.toml").unlink()
    alone = _table(capsys, project)

    assert _coverage(lines, "- window:").endswith(f"; folders: ., {_TEAM}")
    assert _team_line(lines) == (
        f"- team files (folder {_TEAM}): read 2, could not be read 0, of another name 1; "
        "records 3, of which equal copies counted once 1, lesson records of a key already "
        "counted 0, conflicts left out 0; lines not counted: malformed 1, of an unknown "
        "version 1, of an unknown shape 2"
    )
    assert _coverage(lines, _UNSHARED) == f"{_UNSHARED}2"
    assert _coverage(earlier, _UNSHARED) == f"{_UNSHARED}1"
    assert not any("ledger blocked" in line for line in lines)
    ledger_figure = "- ledger lines not counted"
    assert _coverage(lines, ledger_figure) == _coverage(alone, ledger_figure)
    assert not any(_TEAM in line for line in alone)


def test_the_unshared_figure_counts_unmeasured_sessions_and_lessons_by_entry_date_and_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Window 2027-01-04 to 2027-01-17. This machine's ledger: n1, a session never measured,
    dated in the window; lesson l1 (key k1, `entryDate` in the window, `at` after it), which no
    team file holds; lesson l2 (key k2, `entryDate` in the window), whose key a team file holds
    in a record of another entity, so in no equal record; and lesson l3 (key k3, `entryDate`
    2027-01-02, before the window, `at` in it). Counted by hand: this machine's records the
    table counts and no team folder holds: 2, n1 and l1, since l2 is held by its key and l3 is
    of an earlier window by its `entryDate`. The window 2027-01-01 to 2027-01-03 counts l3
    alone: 1. Guard: with the team file gone, l2 counts too: 3."""
    project = _project(tmp_path)
    _opt_in(project)
    k1, k2, k3 = (f"00000000000000c{n}" for n in range(1, 4))
    _ledger(
        project,
        _rec(_sid(1), "sample-task", measured=False),
        _lesson_at(k1, "zzent-a", "task-one", "2027-01-20T13:00:00Z"),
        _lesson("task-two", ["zzent-b"], k2),
        {
            **_lesson("task-three", ["zzent-c"], k3, "2027-01-02"),
            "at": "2027-01-08T13:00:00Z",
        },
    )
    shared = _team_file(
        project,
        _team_name("20270109T130000", "lessons"),
        _lesson_at(k2, "zzent-d", "task-four", "2027-01-09T13:00:00Z"),
    )

    lines = _table(capsys, project)
    earlier = _table(capsys, project, "2027-01-01", "2027-01-03")
    shared.unlink()
    unheld = _table(capsys, project)

    assert _sessions_line(lines) == "- sessions measured: 0; not measured: 1"
    assert _team_line(lines).startswith(
        f"- team files (folder {_TEAM}): read 1, could not be read 0, of another name 0; "
        "records 1, of which equal copies counted once 0, lesson records of a key already "
        "counted 1,"
    )
    assert _coverage(lines, _UNSHARED) == f"{_UNSHARED}2"
    assert _coverage(earlier, _UNSHARED) == f"{_UNSHARED}1"
    assert _coverage(unheld, _UNSHARED) == f"{_UNSHARED}3"


def test_a_specs_repository_that_opts_in_names_its_source_never_a_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The specs layout: the workspace is no repository, and its repository `specs` opts in
    with no team folder yet. Counted by hand: the source is `specs/.ai/team-usage`, on the
    folders line; its line reads 0 files read; `none before 2027-01-18` names it, with no
    session record; no printed line holds the workspace's path. Guard: the path scan finds the
    path in a planted line."""
    workspace = copy_three_service(tmp_path)
    to_specs_layout(workspace)
    _opt_in(workspace / "specs")
    label = f"specs/{_TEAM}"

    lines = _table(capsys, workspace)

    def holding_the_path(texts: Sequence[str]) -> list[str]:
        return [
            text
            for text in texts
            if str(workspace) in text or workspace.as_posix() in text
        ]

    assert _coverage(lines, "- window:").endswith(f", specs, {label}")
    assert _team_line(lines, label).startswith(
        f"- team files (folder {label}): read 0, could not be read 0, of another name 0; "
        "records 0,"
    )
    assert (
        _coverage(lines, f"- ledger: none before 2027-01-18 (folder {label}")
        == f"- ledger: none before 2027-01-18 (folder {label}: no session record)"
    )
    assert holding_the_path(lines) == []
    assert holding_the_path([f"planted {workspace}"]) != []


def test_the_team_source_takes_part_in_the_days_with_no_data_and_in_no_store_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """This machine's ledger holds records on 2027-01-04 and on --until, 2027-01-17, and a
    finished sweep of the window (status `swept`; its aggregate's first session 2027-01-06); the
    team source's records are dated 2027-01-04 and 2027-01-14, 3 days before --until. Counted by
    hand: the source's days with no data are 2027-01-15 to 2027-01-17, this machine's none; no
    line about a sweep or a session store names the source; the days with no transcript are
    2027-01-04 to 2027-01-05, the line the table prints with `share = true` removed. Guard: a
    folder with no sweep of the window does change that line, as the source would if it were
    read as a session store."""

    def project_at(folder: Path) -> Path:
        project = _project(folder)
        _ledger(
            project,
            _rec(_sid(1), "sample-task", day=_SINCE, counts=_bash(1)),
            _rec(_sid(2), "sample-task", day=_UNTIL, counts=_bash(1)),
        )
        sweep = project / ".ai" / "tmp" / "usage-sweep"
        _write(sweep / "status.json", _status_text(_SINCE, _UNTIL, "swept", "swept"))
        aggregate = {
            "generatedFor": {"since": _SINCE, "until": _UNTIL},
            "sessions": [{"startTime": "2027-01-06T09:00:00Z"}],
        }
        _write(sweep / "aggregate.json", json.dumps(aggregate))
        _team_file(
            project,
            _team_name("20270114T130000"),
            _rec(_sid(11), "sample-task", day=_SINCE, counts=_bash(2)),
            _rec(_sid(12), "sample-task", day="2027-01-14", counts=_bash(2)),
        )
        return project

    project = project_at(tmp_path / "project")
    unswept = project_at(tmp_path / "unswept")
    _repo(unswept / "repo-r", ignores_usage=True)
    alone = _table(capsys, project)
    _opt_in(project)
    lines = _table(capsys, project)
    transcript = "- days with no transcript left"

    assert [line for line in lines if line.startswith("- days with no data")] == [
        "- days with no data (not measured), folder .: none",
        f"- days with no data (not measured), folder {_TEAM}: 2027-01-15 to 2027-01-17",
    ]
    naming = [line for line in _part(lines, "Coverage") if _TEAM in line]
    assert naming and not [
        line
        for line in naming
        if any(word in line for word in ("sweep", "session store", "transcript"))
    ]
    assert (
        _coverage(lines, transcript)
        == _coverage(alone, transcript)
        == (
            "- days with no transcript left (counted from ledger records only): "
            "2027-01-04 to 2027-01-05"
        )
    )
    assert _coverage(_table(capsys, unswept), transcript) != _coverage(
        alone, transcript
    )


def test_a_team_source_of_equal_copies_only_has_the_days_of_the_records_it_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One repository that opts in, the team of one member: the real `usage append` of one
    synthetic session records it, and its share writes the record's copy to the team folder.
    The table runs over the record's date D, from 3 days before it to 2 days after. Every record
    the source holds equals one of this machine's, so none joins the model, yet its Coverage
    lines describe the records it holds, as this machine's folder's do. Counted by hand: the days
    with no data of both folders, the 3 days before D and the 2 after it; `none before D` for
    both, never the whole window and never `no session record`. Guard: the share wrote 1 record,
    the team line reads 1 record and 1 equal copy, and the parts before Coverage are those of the
    same table with `share = false`, line for line."""
    project = _project(tmp_path)
    _opt_in(project)
    aggregate = _one_session(
        tmp_path / "aggregate.json", "00000000-0000-0000-0000-000000000901"
    )
    code, out = _run(capsys, _append_argv(aggregate, project, "sample-task"))
    (record,) = [
        line.record
        for line in parse_ledger_lines(ledger_path(project).read_bytes()).lines
    ]
    day = datetime.date.fromisoformat(str(record["date"]))

    def shifted(days: int) -> str:
        return (day + datetime.timedelta(days=days)).isoformat()

    lines = _table(capsys, project, shifted(-3), shifted(2))
    _opt_in(project, "share = false\n")
    alone = _table(capsys, project, shifted(-3), shifted(2))
    unmeasured = f"{shifted(-3)} to {shifted(-1)}, {shifted(1)} to {shifted(2)}"

    assert code == 0
    assert [line for line in out if line.startswith("usage share: ")][0].startswith(
        f"usage share: .: wrote 1 record(s) to {_TEAM}/"
    )
    assert _team_line(lines) == (
        f"- team files (folder {_TEAM}): read 1, could not be read 0, of another name 0; "
        "records 1, of which equal copies counted once 1, lesson records of a key already "
        "counted 0, conflicts left out 0; lines not counted: malformed 0, of an unknown "
        "version 0, of an unknown shape 0"
    )
    assert [line for line in lines if line.startswith("- days with no data")] == [
        f"- days with no data (not measured), folder .: {unmeasured}",
        f"- days with no data (not measured), folder {_TEAM}: {unmeasured}",
    ]
    assert [line for line in lines if line.startswith("- ledger: none before")] == [
        f"- ledger: none before {day.isoformat()} (folder .)",
        f"- ledger: none before {day.isoformat()} (folder {_TEAM})",
    ]
    assert lines[: lines.index("### Coverage")] == alone[: alone.index("### Coverage")]
    assert not [line for line in alone if _TEAM in line]


def test_equal_team_copies_that_span_the_window_move_no_figure_before_coverage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Window 2027-01-04 to 2027-01-17. The project's ledger holds one record dated 2027-01-01,
    before the window; repository `repo-r`'s holds one dated 2027-01-20, after it; no sweep
    covered a day. The project opts in, and its team file holds an equal copy of each. Counted by
    hand: no folder of this machine has data for a day of the window, so every part before
    Coverage reads not measured, as with `share = false`, line for line, since a copy brings no
    record the model does not hold already. The source's own line names no day with no data, as
    its two records lie on either side of the window. Guard: the team line reads 2 records, both
    equal copies."""
    project = _project(tmp_path)
    repository = _repo(project / "repo-r", ignores_usage=True)
    before = _rec(_sid(1), "sample-task", day="2027-01-01", counts=_bash(1))
    after = _rec(_sid(2), "sample-task", day="2027-01-20", counts=_bash(1))
    _ledger(project, before)
    _ledger(repository, after)
    _team_file(project, _team_name("20270120T130000"), before, after)
    whole = f"{_SINCE} to {_UNTIL}"

    _opt_in(project)
    lines = _table(capsys, project)
    _opt_in(project, "share = false\n")
    alone = _table(capsys, project)

    assert _team_line(lines).startswith(
        f"- team files (folder {_TEAM}): read 1, could not be read 0, of another name 0; "
        "records 2, of which equal copies counted once 2,"
    )
    assert [line for line in lines if line.startswith("- days with no data")] == [
        f"- days with no data (not measured), folder .: {whole}",
        f"- days with no data (not measured), folder repo-r: {whole}",
        f"- days with no data (not measured), folder {_TEAM}: none",
    ]
    assert _part(lines, "Kit entities")[1] == (
        "not measured: no ledger data for any day of the window"
    )
    assert lines[: lines.index("### Coverage")] == alone[: alone.index("### Coverage")]


def test_a_team_source_holding_only_a_conflict_has_the_day_of_the_record_it_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Window 2027-01-04 to 2027-01-17. This machine's ledger holds s1, dated 2027-01-08 with
    Bash 2; the project opts in, and its one team file holds s1's identity with Bash 5, a
    conflict, which the table leaves out. The source's Coverage lines still describe the record
    it holds. Counted by hand: the days with no data of both folders, 2027-01-04 to 2027-01-07
    and 2027-01-09 to 2027-01-17; `none before 2027-01-08` for both, never the whole window and
    never `no session record`. Guard: the team line reads 1 record and 1 conflict left out, and
    the parts before Coverage are those of the same table with `share = false`, line for
    line."""
    project = _project(tmp_path)
    s1 = _rec(_sid(1), "sample-task", counts=_bash(2))
    _ledger(project, s1)
    _team_file(project, _team_name("20270108T130000"), {**s1, "counts": _bash(5)})
    unmeasured = "2027-01-04 to 2027-01-07, 2027-01-09 to 2027-01-17"

    _opt_in(project)
    lines = _table(capsys, project)
    _opt_in(project, "share = false\n")
    alone = _table(capsys, project)

    assert _team_line(lines) == (
        f"- team files (folder {_TEAM}): read 1, could not be read 0, of another name 0; "
        "records 1, of which equal copies counted once 0, lesson records of a key already "
        "counted 0, conflicts left out 1; lines not counted: malformed 0, of an unknown "
        "version 0, of an unknown shape 0"
    )
    assert [line for line in lines if line.startswith("- days with no data")] == [
        f"- days with no data (not measured), folder .: {unmeasured}",
        f"- days with no data (not measured), folder {_TEAM}: {unmeasured}",
    ]
    assert [line for line in lines if line.startswith("- ledger: none before")] == [
        "- ledger: none before 2027-01-08 (folder .)",
        f"- ledger: none before 2027-01-08 (folder {_TEAM})",
    ]
    assert lines[: lines.index("### Coverage")] == alone[: alone.index("### Coverage")]


def test_the_join_diagnostics_name_a_team_source_as_one_beside_the_store_folders(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """This machine's ledger holds s1 of a task; the project opts in, and its team file holds
    s2 of a task and s3 of none, another member's sessions. Counted by hand: items 5 and 7 of
    the join diagnostics compare the store folder `.` (1 session with a task, 0 without: 100%)
    and the team source `.ai/team-usage` (1 with, 1 without: 50%), name the second as a team
    source and say what they compare; no kit skill or command is used. Guard: with `share =
    false` the source is gone, and the two items name `.` alone, by store folder."""
    project = _project(tmp_path)
    _ledger(project, _rec(_sid(1), "sample-task", counts=_bash(1)))
    _team_file(
        project,
        _team_name("20270109T130000"),
        _rec(_sid(2), "sample-task", day="2027-01-09", counts=_bash(1)),
        _rec(_sid(3), UNATTRIBUTED, day="2027-01-09", event="sweep", counts=_bash(1)),
    )
    no_kit = "kit uses with a task main 0, sub-agents 0, without main 0, sub-agents 0"

    _opt_in(project)
    lines = _part(_table(capsys, project), "Coverage")
    _opt_in(project, "share = false\n")
    alone = _part(_table(capsys, project), "Coverage")

    assert [line for line in lines if line.startswith(("  5. ", "  7. "))] == [
        "  5. Linked vs unlinked comparison: compared by store folder or team source and by "
        "thread, the only covariates the ledger holds: . with a task 1, without 0; team source "
        f"{_TEAM} with a task 1, without 1; {no_kit}",
        "  7. Coverage per arm, never overall: share of sessions with a task per store folder "
        f"or team source: . 100%, team source {_TEAM} 50%",
    ]
    assert [line for line in alone if line.startswith(("  5. ", "  7. "))] == [
        "  5. Linked vs unlinked comparison: compared by store folder and by thread, the only "
        f"covariates the ledger holds: . with a task 1, without 0; {no_kit}",
        "  7. Coverage per arm, never overall: share of sessions with a task per store folder: "
        ". 100%",
    ]


@_NOT_ROOT
def test_a_team_folder_or_file_that_cannot_be_read_reads_not_measured_never_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """(1) A team folder nobody may list (mode 0): its line reads not measured with the reason
    and no figure, and the table prints this machine's record; the source is named on the
    folders line, after this machine's folder, and on no other line, no `ledger could not be
    read` line among them. (2) One of two team files nobody may read: 1
    file could not be read, and the other file's record counts (Bash 2 + 3 = 5 over 2
    sessions). In both, the line of this machine's unshared records reads not measured with
    the reason. The modes are restored before pytest removes the folders."""
    unlisted = _project(tmp_path / "unlisted")
    unread = _project(tmp_path / "unread")
    for project in (unlisted, unread):
        _opt_in(project)
        _ledger(project, _rec(_sid(1), "sample-task", counts=_bash(2)))
    _team_file(
        unlisted,
        _team_name("20270108T130000"),
        _rec(_sid(2), "sample-task", counts=_bash(3)),
    )
    _team_file(
        unread,
        _team_name("20270108T130000"),
        _rec(_sid(2), "sample-task", counts=_bash(3)),
    )
    closed = _team_file(
        unread,
        _team_name("20270108T140000", suffix="0000000b"),
        _rec(_sid(3), "sample-task", counts=_bash(4)),
    )
    folder = unlisted / ".ai" / "team-usage"
    folder.chmod(0)
    closed.chmod(0)
    try:
        lines = _table(capsys, unlisted)
        partly = _table(capsys, unread)
    finally:
        folder.chmod(0o755)
        closed.chmod(0o644)

    line = _team_line(lines)
    assert line.startswith(
        f"- team files (folder {_TEAM}): not measured (the folder could not be listed: "
    )
    assert not re.search(r"[0-9]", line), line
    window = _coverage(lines, "- window:")
    assert window.endswith(f"; folders: ., {_TEAM}"), window
    assert [text for text in lines if _TEAM in text] == [window, line]
    assert _sessions_line(lines) == "- sessions measured: 1; not measured: 0"
    assert _coverage(lines, _UNSHARED) == (
        f"{_UNSHARED}not measured (a team folder could not be listed)"
    )
    assert _team_line(partly) == (
        f"- team files (folder {_TEAM}): read 1, could not be read 1, of another name 0; "
        "records 1, of which equal copies counted once 0, lesson records of a key already "
        "counted 0, conflicts left out 0; lines not counted: malformed 0, of an unknown "
        "version 0, of an unknown shape 0"
    )
    assert _row(_part(partly, "Context tables"), "Bash")[1] == "5"
    assert _sessions_line(partly) == "- sessions measured: 2; not measured: 0"
    assert _coverage(partly, _UNSHARED) == (
        f"{_UNSHARED}not measured (team files that could not be read 1)"
    )


_LINKS = pytest.mark.skipif(
    sys.platform == "win32",
    reason="making a symbolic link needs a privilege on Windows",
)


@_LINKS
def test_a_link_in_a_team_folder_or_in_its_place_is_never_followed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """(1) `.ai/team-usage` is a link to a folder elsewhere that holds a team file of s2 (Bash
    3): the line reads not measured, the link never followed, and Bash counts this machine's 2
    only. (2) A real team folder holds a team file of s2 (Bash 3) and, under a team file's name,
    a link to a file elsewhere holding s3 (Bash 4): 1 file read, 1 could not be read; Bash 2 + 3
    = 5, not 9. In both, the line of this machine's unshared records reads not measured. Guard:
    the linked file is a team file the reader takes, line for line, when read directly."""
    elsewhere = tmp_path / "elsewhere"
    s2 = _rec(_sid(2), "sample-task", counts=_bash(3))
    _team_file(elsewhere, _team_name("20270108T130000"), s2)
    target = _team_file(
        elsewhere,
        _team_name("20270108T140000", suffix="0000000b"),
        _rec(_sid(3), "sample-task", counts=_bash(4)),
    )
    linked = _project(tmp_path / "linked")
    inner = _project(tmp_path / "inner")
    for project in (linked, inner):
        _opt_in(project)
        _ledger(project, _rec(_sid(1), "sample-task", counts=_bash(2)))
    (linked / ".ai" / "team-usage").symlink_to(
        elsewhere / ".ai" / "team-usage", target_is_directory=True
    )
    _team_file(inner, _team_name("20270108T130000"), s2)
    (
        inner / ".ai" / "team-usage" / _team_name("20270108T140000", suffix="0000000b")
    ).symlink_to(target)

    through = _table(capsys, linked)
    beside = _table(capsys, inner)

    assert len(parse_ledger_lines(target.read_bytes()).lines) == 1
    assert _team_line(through) == (
        f"- team files (folder {_TEAM}): not measured (the folder is a link, which is never "
        "followed)"
    )
    assert _row(_part(through, "Context tables"), "Bash")[1] == "2"
    assert _coverage(through, _UNSHARED) == (
        f"{_UNSHARED}not measured (a team folder could not be listed)"
    )
    assert _team_line(beside).startswith(
        f"- team files (folder {_TEAM}): read 1, could not be read 1, of another name 0; "
        "records 1,"
    )
    assert _row(_part(beside, "Context tables"), "Bash")[1] == "5"
    assert _coverage(beside, _UNSHARED) == (
        f"{_UNSHARED}not measured (team files that could not be read 1)"
    )


def test_a_folder_that_does_not_opt_in_adds_no_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder that holds team files and does not opt in, with no `.ai/kit-usage.toml`, with
    `share = false` or with a file that names only `mandated`, prints the table of the same
    folder with no team folder at all, line for line. Guard: with `share = true` it names the
    source and counts its record (Bash 2 + 3 = 5)."""
    plain = _project(tmp_path / "plain")
    holding = _project(tmp_path / "holding")
    for project in (plain, holding):
        _ledger(project, _rec(_sid(1), "sample-task", counts=_bash(2)))
    _team_file(
        holding,
        _team_name("20270108T130000"),
        _rec(_sid(2), "sample-task", counts=_bash(3)),
    )
    texts = (None, "share = false\n", 'mandated = ["post-task-review"]\n')

    pairs: list[tuple[list[str], list[str]]] = []
    for text in texts:
        for project in (plain, holding):
            file = project / ".ai" / "kit-usage.toml"
            if text is None:
                file.unlink(missing_ok=True)
            else:
                _write(file, text)
        pairs.append((_table(capsys, plain), _table(capsys, holding)))
    _opt_in(holding)
    shared = _table(capsys, holding)

    assert [first == second for first, second in pairs] == [True, True, True]
    assert _team_line(shared).startswith(f"- team files (folder {_TEAM}): read 1,")
    assert _row(_part(shared, "Context tables"), "Bash")[1] == "5"
    assert _row(_part(pairs[0][1], "Context tables"), "Bash")[1] == "2"


def test_read_mandated_takes_a_file_with_no_mandated_key_as_the_kit_default(
    tmp_path: Path,
) -> None:
    """Six folders: no file; `mandated = ["x"]`; `share = true` only; both; `mandated = [1, 2]`;
    `mandated = [unclosed`. Read by hand: the kit's default list; ["x"]; the default list, its
    source naming the file's missing `mandated` list and never `(no .ai/kit-usage.toml)`;
    ["x"]; not measured; not measured."""
    texts = (
        None,
        'mandated = ["x"]\n',
        _SHARE,
        f'mandated = ["x"]\n{_SHARE}',
        "mandated = [1, 2]\n",
        "mandated = [unclosed\n",
    )
    found: list[usage_report.Mandated] = []
    for number, text in enumerate(texts):
        folder = tmp_path / f"folder-{number}"
        folder.mkdir()
        if text is not None:
            _write(folder / ".ai" / "kit-usage.toml", text)
        found.append(usage_report.read_mandated(folder))
    default = usage_report.DEFAULT_MANDATED

    assert [(read.names, bool(read.problem)) for read in found] == [
        (default, False),
        (("x",), False),
        (default, False),
        (("x",), False),
        ((), True),
        ((), True),
    ]
    assert found[0].source == "the kit's default (no .ai/kit-usage.toml)"
    assert found[2].source == (
        "the kit's default (.ai/kit-usage.toml names no `mandated` list)"
    )


def test_a_kit_usage_file_with_no_mandated_key_lists_the_kit_default_in_the_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A `.ai/kit-usage.toml` that names no `mandated` key (`other = 1`, as a team may write one
    only to share) reads as the kit's default list in the Mandated part, its source saying the
    file names no list: never not measured, never `(no .ai/kit-usage.toml)`."""
    folder = _project(tmp_path)
    _ledger(
        folder,
        _rec(_sid(1), "sample-task", counts=_skill(_id("post-task-review"), main=1)),
    )
    _write(folder / ".ai" / "kit-usage.toml", "other = 1\n")

    mandated = _part(_table(capsys, folder), "Mandated skills")

    assert (
        "List: the kit's default (.ai/kit-usage.toml names no `mandated` list)."
        in mandated
    )
    assert _row(mandated, _id("post-task-review"))[2] == "1 of 1 closed tasks"
    assert not any(line.startswith("not measured") for line in mandated)


@_FIFOS
@_LINKS
def test_a_kit_usage_file_that_is_no_regular_file_reads_not_measured_a_folder_in_the_os_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """In `.ai/kit-usage.toml`'s place: a FIFO, a link to one, a link to the null device and a
    folder. No FIFO or device is opened, since opening a FIFO waits for a writer for ever and a
    device can be read for ever: each table runs, and its mandated part reads not measured, the
    file not a regular file, with no default list in its place. The folder reads not measured
    too, in the OS's own words for a folder (`strerror(EISDIR)`), as a file the system refuses
    does. Twin: a link to a regular file is followed and its list read, as the opt-in reader
    follows it. Guard: a table that waits fails after 20 s instead of hanging."""
    cases = ("fifo", "link-to-fifo", "link-to-device", "folder", "link-to-file")
    projects = {name: _project(tmp_path / name) for name in cases}
    for project in projects.values():
        _ledger(
            project,
            _rec(
                _sid(1), "sample-task", counts=_skill(_id("post-task-review"), main=1)
            ),
        )
    pipe = tmp_path / "pipe"
    os.mkfifo(pipe)
    listed = _write(tmp_path / "elsewhere.toml", 'mandated = ["post-task-review"]\n')
    places = {
        name: project / ".ai" / "kit-usage.toml" for name, project in projects.items()
    }
    os.mkfifo(places["fifo"])
    places["link-to-fifo"].symlink_to(pipe)
    places["link-to-device"].symlink_to(os.devnull)
    places["folder"].mkdir()
    places["link-to-file"].symlink_to(listed)
    defaults = [_id(name) for name in usage_report.DEFAULT_MANDATED]

    parts: dict[str, list[str]] = {}
    for name, project in projects.items():
        with _within(20):
            parts[name] = _part(_table(capsys, project), "Mandated skills")

    def refused(reason: str) -> str:
        return (
            f"not measured: .ai/kit-usage.toml could not be read: {reason}; "
            "no default list is used in its place."
        )

    not_regular = refused("not a regular file")
    assert [name for name in cases if not_regular in parts[name]] == list(cases[:3])
    assert refused(os.strerror(errno.EISDIR)) in parts["folder"]
    assert not [
        name
        for name in cases[:4]
        if any(skill in line for line in parts[name] for skill in defaults)
    ]
    assert "List: .ai/kit-usage.toml." in parts["link-to-file"]
    assert (
        _row(parts["link-to-file"], _id("post-task-review"))[2] == "1 of 1 closed tasks"
    )
