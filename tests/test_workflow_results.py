"""`workflow_results.py` says what each helper of a Workflow run returned, and which left no result.

Each case plants a run's folder with a journal in the form Claude Code writes (`launched`, `started`,
`result` and `failed` rows) and starts the real script. The state to fear is a clean list over a
journal it did not understand, so every line it cannot place ends with 2, names its number and prints
no list. `check_report.py` of the session retrospective counts the same rows in another pack: one
test gives both the same journals and holds their counts equal.
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
_SCRIPT = _PLUGINS / "orchestration/skills/orchestrate/scripts/workflow_results.py"
_CHECK_REPORT = (
    _PLUGINS / "learning/skills/session-retrospective/scripts/check_report.py"
)
_Row = dict[str, object]


def _started(agent: str, label: str, step: str = "") -> _Row:
    key = step or f"v2:{agent}"
    return {
        "type": "started",
        "key": key,
        "agentId": agent,
        "label": label,
        "phase": "Read",
    }


def _result(agent: str, result: object) -> _Row:
    return {"type": "result", "key": f"v2:{agent}", "agentId": agent, "result": result}


def _failed(agent: str) -> _Row:
    return {"type": "failed", "key": f"v2:{agent}", "agentId": agent}


_LAUNCHED: _Row = {"type": "launched"}
_THREE_AND_TWO = [
    _LAUNCHED,
    _started("a1", "read the parser"),
    _started("a2", "read the writer"),
    _started("a3", "read the docs"),
    _result("a3", "No fault found.\nThree pages read."),
    _result("a1", {"verdict": "one fault", "lines": [4, 9]}),
]


def _folder(tmp_path: Path, rows: list[_Row], extra: str = "") -> Path:
    folder = tmp_path / "wf run"
    folder.mkdir()
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows) + extra
    (folder / "journal.jsonl").write_bytes(text.encode("utf-8"))
    return folder


def _run(folder: Path, *args: str) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(
        [sys.executable, "-B", "-E", str(_SCRIPT), str(folder), *args],
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def test_the_helper_without_a_result_is_named_and_the_run_ends_with_1(
    tmp_path: Path,
) -> None:
    done = _run(_folder(tmp_path, _THREE_AND_TWO))
    assert done.stdout.splitlines() == [
        'read the parser | a1 | result, 59 characters | { "verdict": "one fault", "lines": [ 4, 9 ] }',
        "read the writer | a2 | no result",
        "read the docs | a3 | result, 33 characters | No fault found.",
        "3 started, 2 returned, 1 without a result",
    ]
    assert (done.returncode, done.stderr) == (1, "")


def test_a_run_whose_helpers_all_returned_ends_with_0(tmp_path: Path) -> None:
    done = _run(_folder(tmp_path, [*_THREE_AND_TWO, _result("a2", "Done.")]))
    assert done.stdout.splitlines()[-1] == "3 started, 3 returned, 0 without a result"
    assert done.returncode == 0


def test_a_failed_row_and_a_step_done_again_are_said_and_still_end_with_1(
    tmp_path: Path,
) -> None:
    rows = [
        _started("a1", "check", "v2:same"),
        _failed("a1"),
        _started("a2", "check", "v2:same"),
        _result("a2", "Done."),
        _started("a3", "other"),
        _failed("a3"),
    ]
    done = _run(_folder(tmp_path, rows))
    assert done.stdout.splitlines()[:3] == [
        "check | a1 | no result (failed row) (another start of the same step returned one)",
        "check | a2 | result, 5 characters | Done.",
        "other | a3 | no result (failed row)",
    ]
    assert done.returncode == 1


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("{not json", "line 7 is not JSON"),
        ('{"type": "result", "agentId": "a2"', "line 7 is not JSON"),
        ("[1]", "line 7 is not an object"),
        ('{"type": "returned", "agentId": "a2"}', "line 7: a row of a kind"),
        (
            '{"type": "result", "result": "x"}',
            "line 7: a result row without its agentId",
        ),
        (
            '{"type": "result", "agentId": "a2"}',
            "line 7: a result row without its result",
        ),
        ('{"type": "result", "agentId": "zz", "result": "x"}', "never started"),
    ],
    ids=[
        "no JSON",
        "cut",
        "a list",
        "unknown kind",
        "no agent",
        "no result",
        "no start",
    ],
)
def test_a_line_it_cannot_place_ends_with_2_and_prints_no_list(
    tmp_path: Path, line: str, reason: str
) -> None:
    done = _run(_folder(tmp_path, _THREE_AND_TWO, extra=f"{line}\n"))
    assert (done.returncode, done.stdout) == (2, "")
    assert reason in done.stderr


def test_a_folder_without_a_journal_and_a_run_without_a_helper_end_with_2(
    tmp_path: Path,
) -> None:
    missing = _run(tmp_path)
    assert (missing.returncode, missing.stdout) == (2, "")
    assert "journal.jsonl" in missing.stderr
    empty = _run(_folder(tmp_path, [_LAUNCHED]))
    assert (empty.returncode, empty.stdout) == (2, "")
    assert "no helper started" in empty.stderr


def test_one_result_is_printed_whole_and_alone(tmp_path: Path) -> None:
    folder = _folder(tmp_path, _THREE_AND_TWO)
    text = _run(folder, "--result", "a3")
    assert (text.returncode, text.stdout) == (0, "No fault found.\nThree pages read.\n")
    data = _run(folder, "--result", "a1")
    assert json.loads(data.stdout) == {"verdict": "one fault", "lines": [4, 9]}
    without = _run(folder, "--result", "a2")
    assert (without.returncode, without.stdout) == (1, "")
    unknown = _run(folder, "--result", "zz")
    assert (unknown.returncode, unknown.stdout) == (2, "")


def test_a_result_cannot_break_its_row(tmp_path: Path) -> None:
    """A line separator, a terminal code and a long line stay inside one row of the list."""
    words = "\n\n\u2028\x1b[31mстрока " + "x" * 300
    done = _run(_folder(tmp_path, [_started("a1", "read"), _result("a1", words)]))
    rows = done.stdout.split("\n")
    assert len(rows) == 3 and done.returncode == 0
    assert "\x1b" not in done.stdout and "\u2028" not in done.stdout
    assert "строка" in rows[0] and rows[0].endswith("x...") and len(rows[0]) < 160


def _check_report() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_report_counts", _CHECK_REPORT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "rows",
    [
        _THREE_AND_TWO,
        [_started("a1", "x"), _started("a1", "x"), _result("a1", "y")],
        [_started("a1", "x"), _failed("a1"), _started("a2", "x"), _result("a2", "")],
    ],
    ids=["one without", "started twice", "failed, then again"],
)
def test_the_counts_are_those_of_the_retrospectives_reader(
    tmp_path: Path, rows: list[_Row]
) -> None:
    folder = _folder(tmp_path, rows)
    started, returned = _check_report()._read_journal(folder / "journal.jsonl")
    last = _run(folder).stdout.splitlines()[-1]
    assert last.startswith(f"{started} started, {returned} returned, ")
