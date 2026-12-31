"""Print how large one Claude Code session's context is, read from its transcript file.

This is a meter, not a usage guard: this script never stops or advises. It reads the one file
it is given, writes nothing and starts no process; what a reading means is the reader's call.

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/context_meter.py" TRANSCRIPT [--window TOKENS]

After a first line saying what this is, it prints:
  context_tokens     input + cache creation + cache read tokens of the last main-thread
                     assistant record whose usage total is above zero (sub-agent records are
                     skipped, so a helper's larger prompt never stands for the session)
  read_from          where that size comes from. A compaction shortens the context, so an answer
                     from before the last one says nothing of the size now: the size is that of the
                     newest answer later than its record, else the one the record states. That one
                     is a floor: the record counts the messages it kept, not the system prompt, the
                     tools and what the host hands back. The next answer read 2.0 to 4.2 times the
                     stated size, 57,000 to 115,000 tokens more, after each of 217 compactions on one
                     computer, one that a forked session copied counted once (Claude Code 2.1.337 to
                     2.1.358, December 2026)
  percent_of_window  context_tokens as a percent of TOKENS, "at least" when it is that floor;
                     NOT GIVEN without TOKENS, never guessed
  growth_per_answer  how many tokens an answer added, on average over the last ten that added any; a
                     fall in size, a compaction's or another, is not counted
  answers_left       how many such answers still fit into TOKENS, "at most" when the size is that
                     floor; the host compacts before the window is full
  tool_calls         distinct tool_use ids in main-thread records (a replayed id counts once)

Exit 0 only when it measured. A file it cannot read, a line that is not a JSON object, a usage
block with absent fields, no usage record, or a compaction whose record states no size and that no
answer follows prints "NOT MEASURED: <reason>" and exits 2: no reading is not a zero reading. No
transcript text is printed, only line numbers.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple, cast

NOTICE = "context meter: a reading, not a usage guard; it never stops or advises."
NO_USAGE = "no main-thread assistant record with usage above zero (a sub-agent's file holds only sub-agent records)"
FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
COMPACTION = "compact_boundary"
FROM_ANSWER = "the newest answer"
FROM_RECORD = (
    "the last compaction record, no answer since: a floor, it leaves out the system prompt, the "
    "tools and what the host hands back; the next answer reads 2 to 4 times as much"
)
GROWTH_OVER = 10


class Reading(NamedTuple):
    """What one transcript says of the main thread. `grown` holds the last rises in size from one
    answer to the next, at most `GROWTH_OVER` of them."""

    context: int
    source: str
    grown: list[int]
    calls: int


def _object(value: object) -> dict[str, object] | None:
    """The value as a JSON object, or None when it is anything else."""
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _stated(record: dict[str, object]) -> int | None:
    """The size a compaction record states, or None when it states none."""
    size = (_object(record.get("compactMetadata")) or {}).get("postTokens")
    return size if type(size) is int and size > 0 else None


def measure(lines: Iterable[str]) -> Reading:
    """The size of the main thread's context, where it was read, its last rises from one answer to the
    next, and the distinct tool calls; ValueError when it cannot say.

    An answer counts for the context as it is now only when it is later than the last compaction
    record: behind that record the host can write old answers once more, with their old times. Times
    are compared as text, since one host writes them all in one form, and where one is missing the
    order in the file decides."""
    context: int | None = None
    compacted = 0
    stated: int | None = None
    since = ""
    grown: list[int] = []
    answers: set[str] = set()
    calls: set[str] = set()
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            record = _object(json.loads(line))
        except ValueError:
            record = None
        if record is None:
            raise ValueError(f"line {number} is not a JSON object")
        if record.get("isSidechain") is True:
            continue
        if record.get("subtype") == COMPACTION:
            context, compacted = None, number
            stated, since = _stated(record), _text(record.get("timestamp"))
            continue
        message = _object(record.get("message")) or {}
        blocks = message.get("content")
        for block in cast("list[object]", blocks) if isinstance(blocks, list) else []:
            entry = _object(block) or {}
            ident = entry.get("id")
            if entry.get("type") == "tool_use" and isinstance(ident, str):
                calls.add(ident)
        usage = _object(message.get("usage"))
        if record.get("type") == "assistant" and usage is not None:
            sizes = [usage.get(name) for name in FIELDS]
            ints = [n for n in sizes if isinstance(n, int) and not isinstance(n, bool)]
            if len(ints) != len(FIELDS):
                raise ValueError(f"line {number}: usage fields absent or not integers")
            total = sum(ints)
            time = _text(record.get("timestamp"))
            if since and time and time <= since:
                continue
            if total > 0:  # an all-zero block is a placeholder record, not a reading
                answer = _text(message.get("id")) or f"line {number}"
                if context is not None and total > context and answer not in answers:
                    grown.append(total - context)
                answers.add(answer)
                context = total
    grown = grown[-GROWTH_OVER:]
    if context is not None:
        return Reading(context, FROM_ANSWER, grown, len(calls))
    if stated is not None:
        return Reading(stated, FROM_RECORD, grown, len(calls))
    if compacted:
        raise ValueError(
            f"nothing measured since the compaction on line {compacted}: its record states no size "
            "and no answer is later"
        )
    raise ValueError(NO_USAGE)


def _growth(grown: list[int]) -> tuple[int, str]:
    """What an answer adds on average, 0 when that is not known, and the words for it."""
    if not grown:
        return 0, "NOT KNOWN (no answer added to the one before it)"
    mean = round(sum(grown) / len(grown))
    return mean, f"{mean} (mean of the last {len(grown)} rises)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=NOTICE)
    parser.add_argument("transcript", type=Path, help="a .jsonl transcript")
    parser.add_argument("--window", type=int, metavar="TOKENS", help="window size")
    args = parser.parse_args(argv)
    window = cast("int | None", args.window)
    if window is not None and window <= 0:
        parser.error("--window must be a positive number of tokens")
    print(NOTICE)
    try:
        with cast("Path", args.transcript).open(encoding="utf-8") as handle:
            reading = measure(handle)
    except (OSError, ValueError) as error:
        reason = error.strerror if isinstance(error, OSError) else str(error)
        print(f"NOT MEASURED: {reason or type(error).__name__}")
        return 2
    mean, growth = _growth(reading.grown)
    share = left = "NOT GIVEN"
    if window is not None:
        floor = reading.source == FROM_RECORD
        share = f"{'at least ' if floor else ''}{100 * reading.context / window:.1f}"
        room = max(window - reading.context, 0)
        left = (
            f"{'at most ' if floor else ''}{room // mean}" if mean > 0 else "NOT KNOWN"
        )
    print(f"context_tokens: {reading.context}")
    print(f"read_from: {reading.source}")
    print(f"percent_of_window: {share}")
    print(f"growth_per_answer: {growth}")
    print(f"answers_left: {left}")
    print(f"tool_calls: {reading.calls}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
