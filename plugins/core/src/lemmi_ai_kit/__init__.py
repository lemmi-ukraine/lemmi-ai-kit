"""lemmi-ai-kit — Lemmi's shared AI configuration (Claude Code / Codex plugin) support code."""

import json
import tomllib
from pathlib import Path
from typing import Any, cast


def pyproject_fallback() -> dict[str, Any]:
    """[project] table when running uninstalled from a source tree / plugin cache."""
    path = Path(__file__).resolve().parents[2] / "pyproject.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    project = data.get("project")
    return cast(dict[str, Any], project) if isinstance(project, dict) else {}


# What a copy reports when it cannot read its own version. It is never older or newer than
# another version: a reader that meets it says it could not tell.
UNKNOWN_VERSION = "0.0.0+unknown"


def core_manifest() -> dict[str, Any]:
    """Core's Claude Code manifest, `.claude-plugin/plugin.json` two folders above this package.

    It is the one file with the kit's version that every copy holds: an install copies
    `plugins/core/` alone, with no `pyproject.toml`, and a checkout's package metadata keeps
    the number of its last `uv sync`, without the build stamp. An empty dict when the file
    cannot be read or holds no JSON object.
    """
    path = Path(__file__).resolve().parents[2] / ".claude-plugin" / "plugin.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):  # UnicodeDecodeError is a ValueError
        return {}
    return cast(dict[str, Any], data) if isinstance(data, dict) else {}


def _kit_version() -> str:
    found = core_manifest().get("version")
    return found if isinstance(found, str) and found else UNKNOWN_VERSION


__version__ = _kit_version()
