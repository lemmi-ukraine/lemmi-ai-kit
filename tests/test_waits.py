"""The kit's tests wait for what they expect, and judge no work of their own by the time on the wall.

A full computer stretches every span of time: a pause of a set length is then too short for what it waits for, and a limit
on the wall's clock calls a good reader slow. With 40 runs side by side it read 15 of 240 readings of a linear reader as
slow, and the processor's time none (`reader_timing.py`). Three kinds of place are found over the syntax tree of each
Python file in `tests/` and of each test file in a pack:

- a pause: `time.sleep` outside a loop that ends by itself, which is a `while` that reads a clock or a `for` with a
  `break` or a `return`. So a loop that waits for something with no last moment counts, and one with a deadline does not;
- an open wait: `.wait()`, `.communicate()`, `.result()`, `.join()` or `.get()` for another program or thread, with no
  `timeout`. Only the limit for each test ends it, and that says nothing of what was awaited;
- a limit on the wall's clock: an assert that compares the difference of two readings of `time.time`, `monotonic` or
  `perf_counter`. A deadline, `monotonic() < until`, is none.

The places of 2027-01-01, the day this came, stand in the tables below by file, with their number. One more in a file is
refused. One fewer is a warning with the number to write: until somebody writes it, a new one can hide under the old
number. Whether the old ones cost a red run was not counted, so none was moved.

Not seen: a pause in a program that a test writes as text; a loop that waits without a pause; `subprocess.run` without
`timeout`, of which there are more than two hundred; a span of time that a helper returns.
"""

from __future__ import annotations

import ast
import warnings
from collections.abc import Callable, Iterator, Mapping
from functools import cache
from pathlib import Path

import pytest

pytestmark = pytest.mark.whole_surface

_ROOT = Path(__file__).resolve().parents[1]
_WALL = (
    "time",
    "monotonic",
    "perf_counter",
    "time_ns",
    "monotonic_ns",
    "perf_counter_ns",
)
_WAITS = ("wait", "communicate", "result", "join", "get")
_ORDERED = (ast.Lt, ast.LtE, ast.Gt, ast.GtE)

_PAUSES = {
    "tests/run_context.py": 1,  # the second between two readings of the processors' time
    "tests/test_check_pushed.py": 1,  # the interrupt has to meet the question to the remote, which nothing shows
    "tests/test_close_state.py": 2,  # a signal into a wait that has begun; a program left behind has written by then
    "tests/test_hook_check_command.py": 1,  # a program that still runs writes again within a second
    "tests/test_mutant_run.py": 1,  # a run that nobody stops is still there a second later
    "tests/test_reader_timing.py": 1,  # the plant: a wait that must not be counted
    "tests/test_usage_share.py": 1,  # a kill at ten moments spread over a run
    "tests/test_whole_file.py": 1,  # the function itself, kept to put a Ctrl-C in front of it
}
_OPEN_WAITS = {
    "tests/test_hook_registration.py": 3,  # each call in the pool has a limit of its own
    "tests/test_service_index.py": 1,  # after a kill
    "tests/test_usage_ledger.py": 4,  # after a kill
    "tests/test_usage_share.py": 3,  # after a kill, and a driver that waits for nobody
}
# Most of these time a reader on a line made to be slow, with a limit far above a good one; some time another program,
# whose time only the wall shows.
_WALL_LIMITS = {
    "plugins/core/skills/task-learnings/scripts/test_extract_sessions.py": 3,
    "plugins/prior-art/skills/practice-inventory/scripts/test_acquire_local.py": 1,
    "tests/test_block_check.py": 1,
    "tests/test_check_pushed.py": 1,
    "tests/test_checks.py": 7,
    "tests/test_cite_check.py": 3,
    "tests/test_extractor_token_redaction.py": 3,
    "tests/test_gate_learnings_drain.py": 3,
    "tests/test_gate_shell_prefix.py": 7,
    "tests/test_handoff_clock_time_notes.py": 1,
    "tests/test_handoff_count_notes.py": 1,
    "tests/test_handoff_ledger.py": 4,
    "tests/test_handoff_ledger_agreement.py": 1,
    "tests/test_leak_check_command.py": 1,
    "tests/test_leak_check_queries.py": 1,
    "tests/test_lint_learnings_store.py": 2,
    "tests/test_mutant_run.py": 1,
    "tests/test_nudge_learnings_drain.py": 1,
    "tests/test_plan_board.py": 1,
    "tests/test_progress_page.py": 1,
    "tests/test_review_core.py": 3,
    "tests/test_review_core_test_changes.py": 1,
    "tests/test_scaffold_foreign_seeds.py": 2,
    "tests/test_scaffold_report.py": 1,
    "tests/test_secret_forms.py": 3,
    "tests/test_service_index.py": 2,
    "tests/test_shared_branch.py": 1,
    "tests/test_spec_lists.py": 1,
    "tests/test_team_docs.py": 1,
    "tests/test_team_map_lookup.py": 1,
    "tests/test_team_project.py": 1,
    "tests/test_usage_ledger.py": 2,
}


def _reads_the_wall(node: ast.AST) -> bool:
    """`time.monotonic()`, or `monotonic()` as `from time import monotonic` gives it. A bare `time()` is not seen."""
    asked = [part.func for part in ast.walk(node) if isinstance(part, ast.Call)]
    return any(
        (
            isinstance(name, ast.Attribute)
            and isinstance(name.value, ast.Name)
            and name.value.id == "time"
            and name.attr in _WALL
        )
        or (isinstance(name, ast.Name) and name.id in _WALL[1:])
        for name in asked
    )


def _bound(function: ast.AST) -> Iterator[tuple[set[str], ast.expr]]:
    """Each way in which a name gets its value: `a = b`, `a: float = b`, `(a := b)` and the variable of a loop."""
    for node in ast.walk(function):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                yield _names(target), node.value
        elif isinstance(node, ast.AnnAssign | ast.NamedExpr) and node.value:
            yield _names(node.target), node.value
        elif isinstance(node, ast.For | ast.comprehension):
            yield _names(node.target), node.iter


def _names(node: ast.AST) -> set[str]:
    return {part.id for part in ast.walk(node) if isinstance(part, ast.Name)}


def _pauses(tree: ast.Module) -> Iterator[int]:
    """The lines on which a pause is named. Each way up from there is asked for a loop that ends."""
    alone = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module in ("time", "asyncio")
        for alias in node.names
        if alias.name == "sleep"
    }
    named = [
        node
        for node in ast.walk(tree)
        if (isinstance(node, ast.Name) and node.id in alone)
        or (
            isinstance(node, ast.Attribute)
            and node.attr == "sleep"
            and isinstance(node.value, ast.Name)
            and node.value.id in ("time", "asyncio")
        )
    ]
    above: dict[ast.AST, ast.AST] = {}
    if named:
        above = {
            child: node
            for node in ast.walk(tree)
            for child in ast.iter_child_nodes(node)
        }
    for node in named:
        at: ast.AST = node
        while at in above and not _ends_by_itself(at := above[at]):
            if isinstance(at, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
                at = tree  # a loop outside a function says nothing of when it is called
        if at not in above:
            yield node.lineno


def _ends_by_itself(node: ast.AST) -> bool:
    if isinstance(node, ast.While):
        return _reads_the_wall(node)
    return isinstance(node, ast.For) and any(
        isinstance(part, ast.Break | ast.Return) for part in ast.walk(node)
    )


def _open_waits(tree: ast.Module) -> Iterator[int]:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        limited = any(word.arg in ("timeout", None) for word in node.keywords)
        # What `communicate` is given first is the input, and only then its limit.
        given = len(node.args) - (node.func.attr == "communicate")
        if node.func.attr in _WAITS and not limited and given <= 0:
            yield node.lineno


def _wall_limits(tree: ast.Module) -> Iterator[int]:
    """The lines of the asserts that hold a span on the wall against a limit, looked for function by function."""
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if not _reads_the_wall(function):
            continue
        bound = list(_bound(function))
        readings = {
            name for names, value in bound if _reads_the_wall(value) for name in names
        }
        spans: set[str] = set()

        def holds_a_span(
            node: ast.AST, readings: set[str] = readings, spans: set[str] = spans
        ) -> bool:
            return bool(_names(node) & spans) or any(
                isinstance(part, ast.BinOp)
                and isinstance(part.op, ast.Sub)
                and (_reads_the_wall(part) or _names(part) & readings)
                for part in ast.walk(node)
            )

        for _ in range(3):  # a span of a span: `longest = max(taken, longest)`
            spans |= {
                name for names, value in bound if holds_a_span(value) for name in names
            }
        for node in ast.walk(function):
            if isinstance(node, ast.Assert) and any(
                isinstance(part, ast.Compare)
                and any(isinstance(sign, _ORDERED) for sign in part.ops)
                and holds_a_span(part)
                for part in ast.walk(node.test)
            ):
                yield node.lineno


_KINDS: dict[
    str, tuple[Callable[[ast.Module], Iterator[int]], Mapping[str, int], str]
] = {
    "a pause": (
        _pauses,
        _PAUSES,
        "wait for what you expect, in a loop that reads a clock and ends at a time",
    ),
    "an open wait": (_open_waits, _OPEN_WAITS, "give it a `timeout`"),
    "a limit on the wall's clock": (
        _wall_limits,
        _WALL_LIMITS,
        "read `time.process_time()`, or count the reads with `CountedReads` (tests/reader_timing.py)",
    ),
}


@cache
def _trees() -> dict[str, ast.Module]:
    files = [*(_ROOT / "tests").glob("*.py"), *_ROOT.glob("plugins/**/test_*.py")]
    return {
        path.relative_to(_ROOT).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in sorted(files)
    }


def _against(
    table: Mapping[str, int], lines: Mapping[str, list[int]]
) -> tuple[list[str], dict[str, int]]:
    """Each file with more places than the table says, and the right number for each with fewer."""
    more = [
        f"{name}: {len(places)}, where the table says {table.get(name, 0)}: lines "
        + ", ".join(map(str, places))
        for name, places in lines.items()
        if len(places) > table.get(name, 0)
    ]
    now = {name: len(lines.get(name, [])) for name in table}
    return more, {name: count for name, count in now.items() if count < table[name]}


@pytest.mark.parametrize("kind", _KINDS)
def test_no_test_gains_a_place_of_this_kind(kind: str) -> None:
    find, table, way_out = _KINDS[kind]
    lines = {name: sorted(set(find(tree))) for name, tree in _trees().items()}

    more, fewer = _against(table, lines)

    assert not more, (
        f"{kind} more:\n"
        + "\n".join(more)
        + f"\nInstead: {way_out}. Where nothing else shows what the test is about, raise the number in the table "
        "of tests/test_waits.py and say why."
    )
    if fewer:
        told = f"tests/test_waits.py, {kind}: write these numbers: {fewer}"
        warnings.warn(told, stacklevel=1)


def test_one_place_more_is_told_with_its_lines_and_one_fewer_with_its_number() -> None:
    table = {"tests/test_a.py": 1, "tests/test_b.py": 2, "tests/test_gone.py": 1}

    assert _against(table, {"tests/test_a.py": [3], "tests/test_b.py": [4, 9]}) == (
        [],
        {"tests/test_gone.py": 0},
    )
    more, fewer = _against(
        {"tests/test_a.py": 1, "tests/test_b.py": 2},
        {"tests/test_a.py": [3, 8], "tests/test_b.py": [4], "tests/test_new.py": [5]},
    )
    assert more == [
        "tests/test_a.py: 2, where the table says 1: lines 3, 8",
        "tests/test_new.py: 1, where the table says 0: lines 5",
    ]
    assert fewer == {"tests/test_b.py": 1}


def test_the_search_reads_every_file_of_the_tests() -> None:
    read = _trees()

    assert len(read) > 200, len(read)
    assert "tests/test_waits.py" in read and "tests/reader_timing.py" in read
    assert sum(name.startswith("plugins/") for name in read) >= 10


_PLANTED: dict[str, tuple[str, str]] = {
    # the program text, and the one kind that it holds, or none
    "a pause": ("def test():\n    time.sleep(2)\n", "a pause"),
    "a pause by its own name": (
        "from time import sleep\ndef test():\n    sleep(2)\n",
        "a pause",
    ),
    "a wait with no last moment": (
        "def test():\n    while not made.exists():\n        time.sleep(0.1)\n",
        "a pause",
    ),
    "a pause at each of ten": (
        "def test():\n    for step in range(10):\n        time.sleep(step)\n        kill()\n",
        "a pause",
    ),
    "a function in a loop that ends": (
        "def test():\n    while time.time() < end:\n        def late():\n            time.sleep(9)\n",
        "a pause",
    ),
    "a wait with a deadline": (
        "def test():\n    while not done():\n        assert time.monotonic() < until\n"
        "        time.sleep(0.1)\n",
        "",
    ),
    "a number of tries": (
        "def test():\n    for _ in range(50):\n        if done():\n            break\n"
        "        time.sleep(0.1)\n",
        "",
    ),
    "a program with no limit": ("def test():\n    started.wait()\n", "an open wait"),
    "an input and no limit": (
        "def test():\n    started.communicate(b'x')\n",
        "an open wait",
    ),
    "a program with a limit": (
        "def test():\n    started.wait(timeout=5)\n    started.communicate(b'x', 5)\n"
        "    ', '.join(names)\n    found.get('x')\n",
        "",
    ),
    "a span against a limit": (
        "def test():\n    start = time.perf_counter()\n    read()\n"
        "    assert time.perf_counter() - start < 1\n",
        "a limit on the wall's clock",
    ),
    "a deadline by the clock's own name": (
        "from time import monotonic, sleep\ndef test():\n    while not done():\n"
        "        assert monotonic() < until\n        sleep(0.1)\n",
        "",
    ),
    "a span by the clock's own name": (
        "from time import perf_counter\ndef test():\n    start = perf_counter()\n    read()\n"
        "    assert perf_counter() - start < 1\n",
        "a limit on the wall's clock",
    ),
    "a span with a type": (
        "def test():\n    start: float = time.monotonic()\n    read()\n"
        "    took: float = time.monotonic() - start\n    assert took < 1\n",
        "a limit on the wall's clock",
    ),
    "a span out of several": (
        "def test():\n    start = time.monotonic()\n    took['a'] = time.monotonic() - start\n"
        "    assert all(each < 1 for each in took.values())\n",
        "a limit on the wall's clock",
    ),
    "a span with a name": (
        "def test():\n    start = time.monotonic()\n    read()\n"
        "    took = time.monotonic() - start\n    worst = max(took, 0)\n    assert 2 > worst\n",
        "a limit on the wall's clock",
    ),
    "the processor's time": (
        "def test():\n    start = time.process_time()\n    read()\n"
        "    took = time.process_time() - start\n    assert took < 1\n",
        "",
    ),
    "a time stamp": (
        "def test():\n    before = time.time()\n    assert before <= made.stat().st_mtime\n",
        "",
    ),
    "a difference of other numbers": (
        "def test():\n    start = time.time()\n    assert len(after) - len(before) < 3\n",
        "",
    ),
}


@pytest.mark.parametrize("name", _PLANTED)
def test_a_planted_place_is_found_as_what_it_is_and_nothing_else_is(name: str) -> None:
    text, kind = _PLANTED[name]
    tree = ast.parse(text)

    found = [each for each, (find, _, _) in _KINDS.items() if list(find(tree))]

    assert found == ([kind] if kind else [])
