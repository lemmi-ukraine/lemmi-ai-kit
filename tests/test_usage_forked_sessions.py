"""A forked Claude Code session, counted by every usage command: `usage sweep`, `usage append`,
`usage table` and the table over a team's shared records.

A fork starts its own transcript with copies of the records of the session it was forked from,
each with a new uuid, the fork's sessionId and `forkedFrom`, which names the source session and
record. Each session is measured from its own file and the table adds sessions up, so a response
counted in both files was counted twice (the session extractor's kit-usage comment says why the
copies are left out).

WHAT KEEPS IT HONEST. Every case writes real transcripts, as Claude Code writes them, into a
session store under a temporary home, runs the real extractor (through `usage sweep`, or as a
script before `usage append`) and the real `main([...])`, and reads the printed table. Source A
makes responses a1, a2 and a3, its fork B copies a1 and a2 and makes b1; every quantity of a
response is a distinct bit times a power of ten (a1 1, a2 2, a3 4, b1 8), so a total shows which
responses it holds. Counted by hand: 4 responses, input 15, cache write 150, cache read 1,500 and
output 15,000, one plan-critic load and one Bash call; counted twice, the table read 6 responses
and output 18,000. Session ids and the model name are synthetic.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

import pytest
from test_usage_ledger import (  # the usage cases' shared fixture and builders
    _EXTRACTOR,  # pyright: ignore[reportPrivateUsage]
    _append_argv,  # pyright: ignore[reportPrivateUsage]
    _git_home,  # noqa: F401  # pyright: ignore[reportPrivateUsage, reportUnusedImport]
    _records,  # pyright: ignore[reportPrivateUsage]
    _repo,  # pyright: ignore[reportPrivateUsage]
    _run,  # pyright: ignore[reportPrivateUsage]
    _store,  # pyright: ignore[reportPrivateUsage]
    _write,  # pyright: ignore[reportPrivateUsage]
)
from test_usage_tokens import (
    _block,  # pyright: ignore[reportPrivateUsage]
    _table_rows,  # pyright: ignore[reportPrivateUsage]
)

from lemmi_ai_kit.usage_ledger import ledger_path

_SOURCE = "f0f0f0f0-0000-4000-8000-00000000000a"
_FORK = "f0f0f0f0-0000-4000-8000-00000000000b"
_DAY = "2026-12-10"
_WINDOW = ("--since", _DAY, "--until", _DAY)
_MODEL = "claude-a-1"
_SKILL = "lemmi-ai-kit-core:plan-critic"
_BITS = {"a1": 1, "a2": 2, "a3": 4, "b1": 8, "h1": 16}
_SLUG = "demo-task"
# The by-thread-and-model row of the right count: responses, output, of which thinking, fresh
# input (input and the cache writes), of which 1-hour cache write, cache read.
_RIGHT = ["main", _MODEL, "4", "15000", "0", "165", "0", "1500"]

_Row = dict[str, object]


# --- transcripts ----------------------------------------------------------------------------


def _row(session: str, uuid: str, clock: str, **body: object) -> _Row:
    return {
        "uuid": uuid,
        "sessionId": session,
        "timestamp": f"{_DAY}T{clock}Z",
        "version": "9.9.1",
        **body,
    }


def _prompt(session: str, uuid: str, clock: str, text: str) -> _Row:
    return _row(
        session,
        uuid,
        clock,
        type="user",
        message={"role": "user", "content": text},
        origin={"kind": "human"},
        turnOrigin="human",
        promptSource="sdk",
    )


def _response(
    session: str, uuid: str, clock: str, name: str, block: Mapping[str, object]
) -> _Row:
    """A record of the response `msg_<name>`, holding `block`."""
    bit = _BITS[name]
    usage = {
        "input_tokens": bit,
        "cache_creation_input_tokens": bit * 10,
        "cache_read_input_tokens": bit * 100,
        "output_tokens": bit * 1000,
    }
    message = {
        "id": f"msg_{name}",
        "role": "assistant",
        "model": _MODEL,
        "usage": usage,
        "content": [dict(block)],
    }
    return _row(session, uuid, clock, type="assistant", message=message)


def _call(call_id: str, name: str, tool_input: Mapping[str, object]) -> _Row:
    return {"type": "tool_use", "id": call_id, "name": name, "input": dict(tool_input)}


def _result(session: str, uuid: str, clock: str, call_id: str) -> _Row:
    block = {"type": "tool_result", "tool_use_id": call_id, "content": "ok"}
    return _row(
        session, uuid, clock, type="user", message={"role": "user", "content": [block]}
    )


def _source() -> tuple[list[_Row], list[_Row]]:
    """A's records up to the fork (a prompt; a1 as a text and a Skill-call record; a2 with a
    Bash call; the results), then its own (a prompt and a3)."""
    text = {"type": "text", "text": "ok"}
    shared = [
        _prompt(_SOURCE, "u1", "10:00:00", "please do the task"),
        _response(_SOURCE, "u2", "10:00:05", "a1", text),
        _response(
            _SOURCE,
            "u3",
            "10:00:06",
            "a1",
            _call("toolu_1", "Skill", {"skill": _SKILL}),
        ),
        _result(_SOURCE, "u4", "10:00:07", "toolu_1"),
        _response(
            _SOURCE,
            "u5",
            "10:00:08",
            "a2",
            _call("toolu_2", "Bash", {"command": "true"}),
        ),
        _result(_SOURCE, "u6", "10:00:09", "toolu_2"),
    ]
    own = [
        _prompt(_SOURCE, "u7", "10:10:00", "go on here"),
        _response(_SOURCE, "u8", "10:10:05", "a3", text),
    ]
    return shared, own


def _fork(shared: Sequence[_Row]) -> list[_Row]:
    """B's records: `shared` as the fork writes them, then its own prompt and b1."""
    copies = [
        {
            **row,
            "uuid": f"f-{row['uuid']}",
            "sessionId": _FORK,
            "forkedFrom": {"sessionId": _SOURCE, "messageUuid": row["uuid"]},
        }
        for row in shared
    ]
    own = [
        _prompt(_FORK, "v1", "11:00:00", "try another way"),
        _response(_FORK, "v2", "11:00:05", "b1", {"type": "text", "text": "ok"}),
    ]
    return [*copies, *own]


def _jsonl(path: Path, rows: Sequence[_Row]) -> Path:
    return _write(path, "".join(json.dumps(row) + "\n" for row in rows))


def _project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, with_source: bool = True
) -> tuple[Path, Path]:
    """A git project that ignores `.ai/usage/`, and its session store under a temporary home
    holding B and, unless `with_source` is False, A."""
    home = tmp_path / "home"
    home.mkdir()
    # Process state the extractor reads: where its session stores are.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    project = _repo(tmp_path / "proj", ignores_usage=True)
    store = _store(home, project)
    shared, own = _source()
    if with_source:
        _jsonl(store / f"{_SOURCE}.jsonl", [*shared, *own])
    _jsonl(store / f"{_FORK}.jsonl", _fork(shared))
    return project, store


# --- reading the ledger and the table ---------------------------------------------------------


def _at(value: object, *keys: str) -> object:
    for key in keys:
        assert isinstance(value, Mapping), (key, value)
        value = cast(Mapping[str, object], value)[key]
    return value


def _main_responses(project: Path) -> dict[object, object]:
    """Each session's main-thread responses of the model, from the project's ledger."""
    return {
        _at(record, "session"): _at(
            record, "counts", "tokens", "main", _MODEL, "responses"
        )
        for record in _records(project)
    }


def _table(capsys: pytest.CaptureFixture[str], folder: Path) -> list[str]:
    code, out = _run(capsys, ["usage", "table", "--project", str(folder), *_WINDOW])
    assert code == 0, out
    return out


def _entity_rows(lines: Sequence[str]) -> list[list[str]]:
    """The rows of the Kit entities part, its header first."""
    start = lines.index("### Kit entities") + 1
    end = next(i for i in range(start, len(lines)) if lines[i].startswith("### "))
    return _table_rows(lines[start:end])


def _assert_counted_once(lines: Sequence[str]) -> None:
    """The table counts 4 responses and output 15,000, plan-critic loaded once and Skill and
    Bash called once each, on the main thread."""
    assert _block(lines, "By thread and model")[1:] == [_RIGHT]
    (plan_critic,) = [row for row in _entity_rows(lines) if row[1] == "plan-critic"]
    assert plan_critic[2] == "1"
    tools = {row[0]: row[1] for row in _block(lines, "Claude Code tools")[1:]}
    assert tools == {"Bash": "1", "Skill": "1"}


def _sweep(capsys: pytest.CaptureFixture[str], project: Path) -> list[str]:
    code, out = _run(capsys, ["usage", "sweep", "--project", str(project), *_WINDOW])
    assert code == 0, out
    return out


# --- the commands -----------------------------------------------------------------------------


def test_usage_sweep_then_table_count_what_a_fork_copied_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`usage sweep` records A with 3 responses and B with 1 (b1, not the copies of a1 and a2),
    and `usage table` counts 4 responses, output 15,000, one load and one call of each tool.
    Guard: B's transcript holds the 6 marked copies."""
    project, store = _project(tmp_path, monkeypatch)

    out = _sweep(capsys, project)
    lines = _table(capsys, project)

    fork_text = (store / f"{_FORK}.jsonl").read_text(encoding="utf-8")
    assert fork_text.count('"forkedFrom"') == 6
    assert out[0].startswith(
        "usage sweep: .: sessions found 2 (measured 2, not measured 0)"
    )
    assert _main_responses(project) == {_SOURCE: 3, _FORK: 1}
    _assert_counted_once(lines)


def test_usage_sweep_then_table_count_a_helper_a_fork_copied_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A ran a helper that made one response (h1, bit 16) and one Bash call. B's folder holds the
    helper's transcript as Claude Code copies it, byte for byte, so its records name A and carry no
    `forkedFrom`. The table counts the helper once: 1 response, output 16,000, and 1 Bash call
    beside the main thread's one."""
    project, store = _project(tmp_path, monkeypatch)
    helper = [
        _prompt(_SOURCE, "h0", "10:00:10", "do the task"),
        _response(
            _SOURCE,
            "h2",
            "10:00:11",
            "h1",
            _call("toolu_9", "Bash", {"command": "true"}),
        ),
        _result(_SOURCE, "h3", "10:00:12", "toolu_9"),
    ]
    for session in (_SOURCE, _FORK):
        _jsonl(store / session / "subagents" / "agent-h.jsonl", helper)

    _sweep(capsys, project)
    lines = _table(capsys, project)

    agent = ["agent", _MODEL, "1", "16000", "0", "176", "0", "1600"]
    assert _block(lines, "By thread and model")[1:] == [_RIGHT, agent]
    tools = {row[0]: row[1:3] for row in _block(lines, "Claude Code tools")[1:]}
    assert tools == {"Bash": ["1", "1"], "Skill": ["1", "0"]}


def test_usage_append_then_table_count_what_a_fork_copied_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The extractor run in task mode on A and B, then `usage append` under one task: A's record
    holds 3 responses and B's 1, and the table counts 4, output 15,000, and plan-critic once
    for the task."""
    project, store = _project(tmp_path, monkeypatch)
    ran = subprocess.run(
        [
            sys.executable,
            "-B",
            str(_EXTRACTOR),
            str(store),
            "out",
            "--session",
            _SOURCE,
            "--session",
            _FORK,
        ],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr
    aggregate = next((project / "out").rglob("aggregate.json"))

    code, out = _run(capsys, _append_argv(aggregate, project, slug=_SLUG))
    lines = _table(capsys, project)

    assert code == 0, out
    assert out[0] == "usage: appended 2, already present 0, not measured 0"
    assert _main_responses(project) == {_SOURCE: 3, _FORK: 1}
    _assert_counted_once(lines)
    (plan_critic,) = [row for row in _entity_rows(lines) if row[1] == "plan-critic"]
    assert plan_critic[7] == f"1: {_SLUG} (1)"


def test_the_team_table_counts_a_fork_shared_beside_its_source_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The lead's repository opts in to sharing; its own ledger holds A's record, and a team
    file holds B's record and an equal copy of A's. The table counts A once (1 equal copy) and B
    once: 4 responses and output 15,000, not 6 and 18,000."""
    project, _ = _project(tmp_path, monkeypatch)
    _sweep(capsys, project)
    lines = ledger_path(project).read_text(encoding="utf-8").splitlines()
    (source_line,) = [line for line in lines if _SOURCE in line]
    lead = _repo(tmp_path / "lead", ignores_usage=True)
    _write(lead / ".ai" / "kit-usage.toml", "share = true\n")
    _write(ledger_path(lead), source_line + "\n")
    _write(
        lead
        / ".ai"
        / "team-usage"
        / "2026-12"
        / "20261210T120000Z-close-0123abcd.jsonl",
        "".join(line + "\n" for line in lines),
    )

    table = _table(capsys, lead)

    (team,) = [line for line in table if line.startswith("- team files (folder ")]
    assert "records 2, of which equal copies counted once 1," in team
    _assert_counted_once(table)


def test_usage_sweep_measures_a_fork_whose_source_transcript_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only B is on disk: A's transcript was deleted, or never there. B is measured, not left
    out, and counts b1 alone: 1 response, input 8, cache write 80, cache read 800, output 8,000,
    no load and no call. What B copied counts in A's record when one was written, and nowhere
    when none was."""
    project, _ = _project(tmp_path, monkeypatch, with_source=False)

    out = _sweep(capsys, project)
    lines = _table(capsys, project)

    assert out[0].startswith(
        "usage sweep: .: sessions found 1 (measured 1, not measured 0)"
    )
    assert _main_responses(project) == {_FORK: 1}
    assert _block(lines, "By thread and model")[1:] == [
        ["main", _MODEL, "1", "8000", "0", "88", "0", "800"]
    ]
    assert [row for row in _entity_rows(lines) if row[1] == "plan-critic"] == []


def test_usage_sweep_measures_a_fork_whose_only_own_turn_was_typed_while_the_model_worked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Beside its copies B holds a queued message (an attachment, no user record) and b1. The
    sweep measures B: the extractor leaves out what B copied, and must not take B for a session
    with no user message."""
    project, store = _project(tmp_path, monkeypatch)
    shared, _ = _source()
    queued = _row(
        _FORK,
        "v1",
        "11:00:00",
        type="attachment",
        attachment={
            "type": "queued_command",
            "prompt": [{"type": "text", "text": "use the other file"}],
            "commandMode": "prompt",
            "origin": {"kind": "human"},
            "humanTurn": True,
        },
    )
    copies = _fork(shared)[: len(shared)]
    answer = _response(_FORK, "v2", "11:00:05", "b1", {"type": "text", "text": "ok"})
    _jsonl(store / f"{_FORK}.jsonl", [*copies, queued, answer])

    out = _sweep(capsys, project)

    assert out[0].startswith(
        "usage sweep: .: sessions found 2 (measured 2, not measured 0)"
    )
    assert _main_responses(project) == {_SOURCE: 3, _FORK: 1}
