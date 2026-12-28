"""`settings`: every setting of the kit in one project, its value, whose it is and what it changes.

A team sets a few things for everybody below `[settings]` in `.ai/team-kit.toml`, the file that
holds `release` and `packs` already; a person, for every project on this computer, below
`[settings]` in `~/.lemmi-ai-kit.toml`. The kit's own value counts, then the team's, then the
person's, unless the team's `locked` names the setting. Every line that the reader does not know,
or whose value it does not take, is named with its file and line and does not count; one in the
team's file makes small tasks strict (`full`) until it is repaired.

The block between the lines `# --- kit settings: begin` and `# --- kit settings: end` is copied,
byte for byte, into each file that asks for a setting, because hooks and skill scripts run alone;
`tests/test_settings.py` lists the copies and compares them. Below it stand `MEANING`, the words a
person reads for each setting, and the report of the command, which writes nothing.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tomllib
from collections.abc import Iterable
from pathlib import Path
from typing import Any, NamedTuple, cast

# --- kit settings: begin (the same text in each file that has it; tests/test_settings.py)
SETTINGS = {  # each setting, and what it takes
    "small-tasks": '"short", "reader" or "full"',
    "risk-paths": "a list of paths",
    "locked": 'a list of names such as ["small-tasks"]',
}
SETTINGS_PERSON = ("small-tasks",)


class KitSettings(NamedTuple):
    """The lines that can be used, and the others in words."""

    team: dict[str, Any]
    person: dict[str, Any]
    problems: list[str]
    unsure: bool  # a line of the team's file cannot be used: its wish is not known

    def value(self, name: str, kit: Any = None) -> tuple[Any, str]:
        """The value that counts, and whose it is. `kit` is the kit's own."""
        if self.unsure and name == "small-tasks":
            return "full", "the team's file has a mistake"
        locked = self.unsure or name in self.team.get("locked", ())
        if name in self.person and not locked:
            return self.person[name], "yours"
        if name in self.team:
            return self.team[name], "the team's"
        return kit, "the kit's own"


def settings_match(path: str, pattern: str) -> bool:
    """`*` is any text; without one: that file, or all that is below that folder."""
    path = path.lower()
    pattern = pattern.strip().removeprefix("./").strip("/").lower()
    if "*" in pattern:
        parts = pattern.replace("**/", "*").split("*")
        return re.fullmatch(".*".join(map(re.escape, parts)), path, re.S) is not None
    return f"{path}/".startswith(f"{pattern}/")


def _settings_fit(name: str, value: object) -> bool:
    if name == "small-tasks":
        return value in ("short", "reader", "full")
    some = cast("list[object]", value) if isinstance(value, list) else [""]
    if name == "locked":
        return all(one in SETTINGS_PERSON for one in some)
    return all(isinstance(one, str) and one.strip("./ ") != "" for one in some)


def _settings_read(
    path: str, shown: str, names: Iterable[str], problems: list[str]
) -> dict[str, Any]:
    """The lines below `[settings]` that can be used; the others go into `problems`."""
    if not os.path.lexists(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as file:
            text = file.read()
        whole = tomllib.loads(text)
    except (OSError, ValueError, RecursionError) as error:
        problems.append(f"{shown}: {getattr(error, 'strerror', None) or error}")
        return {}

    def refuse(name: str, why: str) -> None:
        found = rf"[\[\s'\"]*(settings\.)?{re.escape(name)}(?![\w-])"
        lines = enumerate(text.split("\n"), 1)
        at = next((n for n, one in lines if re.match(found, one)), "?")
        problems.append(f"{shown}, line {at}: {name!r:.40} {why}")

    found = whole.pop("settings", {})
    table = (
        cast("dict[str, Any]", found) if isinstance(found, dict) else {"settings": 0}
    )
    for name in whole:
        if name not in ("release", "packs", "docs-home"):
            refuse(name, "is not known here")
    good: dict[str, Any] = {}
    for name, value in table.items():
        if name not in names:
            refuse(name, "is not known here")
        elif not _settings_fit(name, value):
            refuse(name, f"takes {SETTINGS[name]}")
        else:
            good[name] = value
    return good


def load_settings(kit_project: str) -> KitSettings:
    """Both files, read anew at each call. It does not raise for what a file holds."""
    problems: list[str] = []
    shown, own = ".ai/team-kit.toml", "~/.lemmi-ai-kit.toml"
    team = _settings_read(f"{kit_project}/{shown}", shown, SETTINGS, problems)
    unsure = bool(problems)
    person = _settings_read(os.path.expanduser(own), own, SETTINGS_PERSON, problems)
    return KitSettings(team, person, problems, unsure)


# --- kit settings: end

# What each setting changes, in the words of the column "What changes" on the page
# `plugins/core/skills/kit-setup/references/settings.md`. `locked` changes nothing by itself.
MEANING = {
    "small-tasks": (
        "what a finished small task owes: short, a second reader where the change is risky; "
        "reader, always one; full, that and the full closing review"
    ),
    "risk-paths": "a small task that touches one owes a second reader",
}
KIT_VALUES: dict[str, Any] = {"small-tasks": "short", "risk-paths": None}

# The line of `AGENTS.md` that switches the short way off for every task; it counts more than
# `small-tasks`, which acts at the close only.
SHORT_WAY_OFF = "**The short way for small tasks is off.**"
# Labelled lines of the root `AGENTS.md` that something else reads, shown only.
AGENT_LABELS = ("Test command", "Tests in CI")
CLOSE_LABELS = ("Prompt folders",)
LABEL_LINE = re.compile(
    r"\s*(?:(?:[-*+]|\d+[.)])\s+)?(\*\*|__)?(Test command|Tests in CI|Prompt folders):"
)
FENCE = re.compile(r"\s*(`{3,}|~{3,})")
GIT_SECONDS = 60
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def _whose(settings: KitSettings, name: str, whose: str) -> str:
    """The brackets behind a value: whose it is, a lock, and a person's value that does not count
    or a team's that differs."""
    team, person = settings.team.get(name), settings.person.get(name)
    if whose == "yours":
        return (
            "yours" if team in (None, person) else f"yours; the team's file says {team}"
        )
    words = whose
    if name in settings.team.get("locked", ()):
        words += ", locked"
    if person is not None and whose != "the team's file has a mistake":
        words += f"; your own, {person}, does not count"
    return words


def _short_way_off(project: Path) -> bool:
    """Whether the root `AGENTS.md` holds the line that switches the short way off, outside a code
    block."""
    return any(line.lstrip().startswith(SHORT_WAY_OFF) for line in _unfenced(project))


def _unfenced(project: Path) -> list[str]:
    """The lines of the root `AGENTS.md` outside its fenced code blocks; none when it cannot be
    read."""
    try:
        text = (project / "AGENTS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lines: list[str] = []
    fenced = False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced:
            lines.append(line)
    return lines


def _labels(project: Path) -> list[str]:
    """The labels of `LABEL_LINE` that the root `AGENTS.md` holds outside a code block, in the
    order of the label lists."""
    found = {
        match[2] for line in _unfenced(project) if (match := LABEL_LINE.match(line))
    }
    return [label for label in (*AGENT_LABELS, *CLOSE_LABELS) if label in found]


def _repository_files(project: Path) -> list[str]:
    """The files of the repository that holds `project`, from its top, as git holds or sees them;
    without git, every file below `project`, `.git` aside."""
    env = {key: value for key, value in os.environ.items() if key not in PINNED}
    try:
        top = subprocess.run(
            ["git", "-C", str(project), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            env=env,
            timeout=GIT_SECONDS,
            check=False,
        )
        if top.returncode == 0:
            listed = subprocess.run(
                [
                    "git",
                    "--no-optional-locks",
                    "-C",
                    top.stdout.strip(),
                    "ls-files",
                    "-z",
                    "--cached",
                    "--others",
                    "--exclude-standard",
                ],
                capture_output=True,
                env=env,
                timeout=GIT_SECONDS,
                check=False,
            )
            if listed.returncode == 0:
                raw = listed.stdout.decode(errors="surrogateescape")
                return [name for name in raw.split("\0") if name]
    except (OSError, subprocess.TimeoutExpired):
        pass
    found: list[str] = []
    for here, names, files in os.walk(project):
        names[:] = [name for name in names if name != ".git"]
        found += [Path(here, name).relative_to(project).as_posix() for name in files]
    return found


def _paths_shown(paths: list[str], files: list[str]) -> str:
    """Each path of `risk-paths` with the number of files it finds."""
    shown: list[str] = []
    for pattern in paths:
        count = sum(settings_match(name, pattern) for name in files)
        found = f"files: {count}" if count else "no such file in this repository"
        shown.append(f"{pattern} ({found})")
    return ", ".join(shown)


def _decided_elsewhere(project: Path) -> list[str]:
    """What other files decide, shown only: each switch file of `.ai/` and the labelled lines of
    the root `AGENTS.md`."""
    folder = project / ".ai"
    named = sorted(each.name for each in folder.glob("*-hook.json"))
    named += [name for name in ("compaction-card.json", "kit-usage.toml")]
    lines: list[str] = []
    for name in named:
        path = folder / name
        if not path.is_file():
            continue
        lines.append(f"  .ai/{name}: {_switch_state(path)}")
    labels = _labels(project)
    agents = [label for label in labels if label in AGENT_LABELS]
    if agents:
        lines.append(
            f"  AGENTS.md: {', '.join(agents)} (an agent reads these; nothing enforces them)"
        )
    if any(label in CLOSE_LABELS for label in labels):
        lines.append(
            "  AGENTS.md: Prompt folders (a finished small task that touches one owes a second "
            "reader)"
        )
    return lines


def _switch_state(path: Path) -> str:
    """`on` or `off` for a switch file of the kit's hooks; `there` for another file."""
    if path.suffix != ".json":
        return "there"
    try:
        data: object = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return "cannot be read"
    if not isinstance(data, dict):
        return "cannot be read"
    return "on" if cast("dict[str, object]", data).get("enabled") is True else "off"


def report(project: Path) -> tuple[list[str], int]:
    """The lines of the command `settings` for `project`, and its exit code: 0, or 1 when a line
    does not count. It writes nothing."""
    settings = load_settings(str(project))
    lines = [
        f"Settings of the kit in {project.name}",
        "  for everybody: .ai/team-kit.toml",
        "  only for you, in every project: ~/.lemmi-ai-kit.toml",
        "",
    ]
    if settings.problems:
        lines += [f"Does not count: {problem}" for problem in settings.problems]
        lines.append("")
    files: list[str] | None = None
    for name, meaning in MEANING.items():
        value, whose = settings.value(name, KIT_VALUES[name])
        words = _whose(settings, name, whose)
        if name == "small-tasks" and value != "full" and _short_way_off(project):
            words += (
                "; but AGENTS.md says that the short way is off, and that counts more"
            )
        if name == "risk-paths":
            if value:
                files = _repository_files(project) if files is None else files
                value = _paths_shown(cast("list[str]", value), files)
            else:
                value = "not set"
        lines += [f"{name} = {value}   ({words})", f"  {meaning}"]
    elsewhere = _decided_elsewhere(project)
    if elsewhere:
        lines += ["", "Decided elsewhere, shown only:", *elsewhere]
    lines += [
        "",
        'To change one: a line below [settings] in one of the two files, such as small-tasks = "reader".',
    ]
    return lines, 1 if settings.problems else 0
