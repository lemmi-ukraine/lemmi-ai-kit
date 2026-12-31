"""Print what each helper of one Workflow run returned, and which helper left no result.

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/workflow_results.py" RUN_FOLDER [--result AGENT_ID]

RUN_FOLDER is the run's transcript folder, which the launch names: it holds `journal.jsonl`. The
script only reads it. It prints one line for each helper, in the order they started:

    <label> | <agent id> | result, <n> characters | <the start of the result's first line>
    <label> | <agent id> | no result

then the counts. "no result" is all the journal can say: it has no row for the end of a run, so only
the run's own notice tells whether such a helper still works or ended without one. "(failed row)"
stands behind it when the journal holds one, and "(another start of the same step returned one)" when
a resumed run did that step again.

--result AGENT_ID prints the whole result of that one helper and nothing else.

Exit 0: every helper has a result. Exit 1: at least one has none. Exit 2: could not measure: no
journal, no helper in it, or a line this script cannot place, named by its number. The journal is an
internal file of Claude Code (rows read as of 2.1.358, December 2026) and may change its form; the
script then ends with 2 and prints no list.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path
from typing import NamedTuple, cast

JOURNAL = "journal.jsonl"
FIRST_LINE = 100  # characters of a result's first line that a list row shows


class Helper(NamedTuple):
    label: str
    step: str


class Run(NamedTuple):
    """The helpers by agent id, in the order they started, and what the journal holds of each."""

    helpers: dict[str, Helper]
    results: dict[str, str]
    failed: set[str]


def _word(row: dict[str, object], name: str) -> str:
    value = row.get(name)
    return value if isinstance(value, str) else ""


def _whole(result: object) -> str:
    if isinstance(result, str):
        return result
    return json.dumps(result, ensure_ascii=False, indent=2)


def read_run(text: str) -> Run:
    """The run a journal's text holds; ValueError names the first line that cannot be placed."""
    run = Run({}, {}, set())
    # Not `splitlines`: a result may hold U+2028 or U+0085, which JSON leaves as they are.
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            raise ValueError(f"line {number} is not JSON") from None
        if not isinstance(row, dict):
            raise ValueError(f"line {number} is not an object")
        row = cast("dict[str, object]", row)
        kind = row.get("type")
        if kind == "launched":
            continue
        if kind not in ("started", "result", "failed"):
            raise ValueError(
                f"line {number}: a row of a kind this script does not know"
            )
        agent = _word(row, "agentId")
        if not agent:
            raise ValueError(f"line {number}: a {kind} row without its agentId")
        if kind == "started":
            helper = Helper(_word(row, "label") or "(no label)", _word(row, "key"))
            run.helpers.setdefault(agent, helper)
        elif agent not in run.helpers:
            raise ValueError(
                f"line {number}: a {kind} row of a helper that never started"
            )
        elif kind == "failed":
            run.failed.add(agent)
        elif "result" not in row:
            raise ValueError(f"line {number}: a result row without its result")
        else:
            run.results[agent] = _whole(row["result"])
    if not run.helpers:
        raise ValueError("no helper started in it")
    return run


def _shown(text: str, limit: int | None = None) -> str:
    """The text on one line, without control characters, cut at `limit`."""
    line = "".join(c if c.isprintable() else " " for c in text).strip()
    return line if limit is None or len(line) <= limit else f"{line[:limit]}..."


def _row(run: Run, agent: str) -> str:
    helper = run.helpers[agent]
    parts = [_shown(helper.label), agent]
    result = run.results.get(agent)
    if result is not None:
        # An object's first line is a lone brace, so its lines are joined first.
        words = result if result[:1] not in "{[" else " ".join(result.split())
        first = next((x for x in words.split("\n") if x.strip()), "")
        parts += [f"result, {len(result)} characters", _shown(first, FIRST_LINE)]
        return " | ".join(parts)
    state = "no result"
    if agent in run.failed:
        state += " (failed row)"
    if helper.step and any(run.helpers[o].step == helper.step for o in run.results):
        state += " (another start of the same step returned one)"
    return " | ".join([*parts, state])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print what each helper of one Workflow run returned."
    )
    parser.add_argument("folder", type=Path, help=f"the run's folder ({JOURNAL} in it)")
    parser.add_argument("--result", metavar="AGENT_ID", help="print one result whole")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    journal = cast("Path", args.folder) / JOURNAL
    try:
        run = read_run(journal.read_bytes().decode("utf-8"))
    except (OSError, ValueError) as error:
        reason = error.strerror if isinstance(error, OSError) else str(error)
        if isinstance(error, UnicodeDecodeError):
            reason = "it is not UTF-8"
        print(f"could not measure: {journal}: {reason}", file=sys.stderr)
        return 2
    wanted = cast("str | None", args.result)
    if wanted is not None:
        if wanted in run.results:
            print(run.results[wanted])
            return 0
        known = (
            "left no result" if wanted in run.helpers else "is no helper of this run"
        )
        print(f"{wanted} {known}", file=sys.stderr)
        return 1 if wanted in run.helpers else 2
    for agent in run.helpers:
        print(_row(run, agent))
    started, returned = len(run.helpers), len(run.results)
    print(
        f"{started} started, {returned} returned, {started - returned} without a result"
    )
    return 0 if started == returned else 1


if __name__ == "__main__":
    sys.exit(main())
