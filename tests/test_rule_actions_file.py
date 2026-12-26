"""This repository's `.ai/rule-actions.json`: which `uv run` commands its bytecode rule counts.

The file is read and counted by the session extractor, so each case goes through the extractor's own
loader and its own reading of a shell command, from the repository root. `python -B` writes no bytecode,
so a `uv run` of it is no breach, and only where `-B` is the interpreter's: after `-c`, `-m` or a script
it is an argument of the program, and bytecode is written.
"""

import importlib.util
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_EXTRACTOR = (
    _ROOT / "plugins/core/skills/session-retrospective/scripts/extract_sessions.py"
)
_RULE = "uv-run-without-no-bytecode"


def _load() -> ModuleType:
    """Import the extractor by path, without leaving bytecode inside the pack payload."""
    spec = importlib.util.spec_from_file_location("extract_sessions_rules", _EXTRACTOR)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


_EXTRACT = _load()


def _count(command: str) -> int:
    """How often the bytecode rule counts one Bash command run at the repository root."""
    load = cast(Callable[[Path], dict[str, Any]], _EXTRACT.load_rule_actions)
    counted = cast(Callable[..., dict[str, Any]], _EXTRACT._rule_actions)
    home = cast(Callable[[], str | None], _EXTRACT._host_home)()
    config = load(_ROOT)
    assert config["status"] == "counted", config["reason"]
    thread = {"commands": [("Bash", command, config["root"])]}
    return counted(thread, config, home)["counts"][_RULE]


@pytest.mark.parametrize(
    "command",
    [
        "uv run python -B -m lemmi_ai_kit audit-skills --fail-on major",
        "uv run python -B -m lemmi_ai_kit publish-check",
        "uv run --no-project python -B -m lemmi_ai_kit lint changelog",
        "uv run --directory plugins python3 -B review.py",
        "uv run --with pytest -- python3.11 -X utf8 -B review.py",
        "uv run python -IB review.py",
    ],
)
def test_a_python_that_writes_no_bytecode_is_no_breach(command: str) -> None:
    assert _count(command) == 0


@pytest.mark.parametrize(
    "command",
    [
        'uv run python -c "import lemmi_ai_kit"',
        "uv run python -m lemmi_ai_kit publish-check",
        "uv run pytest -q",
        "uv run python -b review.py",
        "uv run python review.py -B",
        "uv run python -m lemmi_ai_kit lint changelog -B",
        'uv run python -c "print(1)" -B',
        "uv run python -c \"print('run python -B')\"",
    ],
)
def test_bytecode_that_can_be_written_is_still_counted(command: str) -> None:
    assert _count(command) == 1
