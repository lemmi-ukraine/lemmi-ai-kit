"""CI's supply-chain policy is a test, not a comment.

`.github/workflows/ci.yaml` says in comments that it runs on `pull_request`, never
`pull_request_target`, that its token is read-only, and that its actions are pinned to
commit SHAs. On 2026-12-15 all three were broken in the workflow at once
(`pull_request_target`, `actions/checkout@v7`, `permissions: write-all`) and every test
still passed. This module makes each comment a check over the parsed workflow, adds two
rules the comments do not state (CI's `uv sync` refuses a stale `uv.lock` because it
carries `--locked`, and Dependabot keeps moving both ecosystems that are pinned), and
checks the pin shape of the sample workflow `docs/sharing-usage-with-a-team.md` gives a
team to copy. A third rule holds ci.yaml's portability report to the Python each cell
names: in a job whose matrix has a `python` key, each `uv sync` and `uv run` carries
`--python ${{ matrix.python }}` before the program, no `UV_PYTHON` or `python-version` key
appears in the workflow, and a workflow with no such job fails, because a check over
nothing proves nothing; where the key sits in `include` cells, every cell has it. A fourth
holds the report job `portability` to its shape: the job itself carries
`continue-on-error: true` and none of its steps does, and each cell differs from the gate
job `checks` in one of two things, its system or its Python (the one `.python-version`
pins), so that a red cell names its cause, unless the failed test passes alone on that system,
because a cell also runs its files side by side. A fifth holds the job `newest-python` to being a gate:
neither the job nor a step of it carries `continue-on-error` or an `if:`, because a
skipped job or step fails no run, and it runs the suite on `checks`'s system with one
other Python, which each of its uv commands names as a literal.

The rules after those hold which run ends another, how long a hang lasts and which tools a
run works with. A new push to a pull request cancels that request's older run, and no run
ever cancels one of `main`. Expressions decide that, so the check works them out for planted
runs (two of one pull request, one of another and of another workflow, two of `main`), and a
wrong condition is red here before it lands. Each `if:` is worked out the same way: it may
keep a step going after a failure, and may neither leave a step out nor start one in a
cancelled run. The job `checks` has a time limit, no longer than GitHub's own, and its suite
a shorter one. No checkout leaves the job's token behind. Each set-up step of ci.yaml reads
uv's one exact version from its `env:`, which no job or step sets again, and the package that
builds the kit has one in `pyproject.toml`, where uv's never stands, nor in a `uv.toml`.
A workflow that the clock starts also starts in each pull request that changes it or a script
of `tests/` that it runs; it passes over no failure, a hang in any of its steps ends as one,
and its set-up of uv leaves no cache for the gates.

**What a check reads.** Parsed values only: a trigger key, a permissions mapping, an
action reference and its commit, a command's words, an ecosystem name, a step's input, a
number of minutes, what an expression comes to. Of a pin's comment only the shape is read,
`# v<digits>(.<digits>)*`, the form Dependabot writes when it moves a SHA; no comment's or
document's wording is checked.

**Why a hand-written reader.** As in `test_ci_gates_documented.py`, whose step reader this
module reuses: PyYAML is not a dev dependency. The readers below understand the block
mappings and sequences these files use. Each shape outside them that has been tried fails,
with "cannot read" or as a finding: the cases of
`test_a_shape_the_policy_reader_cannot_read_fails_loudly`, and the shapes of the first list
below, because a check that cannot see its subject must fail, never pass. Each job must have `uses:` or a
`steps:` block, so steps written as a flow list, an anchor or an alias are never skipped.
One shape is known to pass unseen: the second list below.

**What it does not support yet.** Each of these is legal on GitHub and fails here loudly,
as a finding or as an error, never as a pass; whoever adds one extends the reader or the
pin rule:
- a local action or reusable workflow (`uses: ./...`) and a `docker://` image;
- a quoted `uses:` value, or a version comment without its `v` (`# 1.2.3`);
- `permissions:` written inline as a mapping (`permissions: {}`);
- a block-scalar `run:` (`run: |`, `run: >`), the step reader's own limit;
- in a job whose matrix names a `python`: a `uv` command other than `uv sync` and `uv run`,
  one behind another word (`cd x && uv run ...`), and the flag written `--python=...` or
  `-p`; and a `strategy:`, `matrix:` or `include:` written inline or as an expression;
- in the job `portability`: a matrix with a key besides `include`, and a `runs-on` that is
  an expression other than one matrix key;
- in the job `newest-python`: a Python named by an expression, a matrix included;
- an expression of another form than `_worked_out` lists, or with a name no planted run holds;
  and a `concurrency:` written inline or with a third key (`queue:`);
- in ci.yaml: an event that no planted run stands for (`schedule:`), and an `env:` of a job or
  a step that is written inline or holds a quoted name;
- in a workflow with `schedule:`: under `pull_request:` a filter other than `paths:`, and a
  path there that begins with `!`;
- an `if:` that is meant to leave a step out: the rule on conditions needs that case first.

**What it reads wrong, unseen.** The step reader (`_parse_step`) reads a step's keys at the
step's own indent and skips the lines further in, which hold a key's block (`with:`) but
also the rest of a value written across lines. So a `run:` continued on the next lines,
plain or quoted (`run: uv`, then `sync --dev` further in), is read as its first line: the
sync check never sees that `uv sync`, nor the Python check a `uv` command that starts on a
later line, and both pass. Keep each command on one line; whoever
needs another form makes the step reader refuse such lines first. `_inline`, which the other
checks read a value with, refuses them.

**Each check is fired at a planted violation.** A plant in `_PLANTS` is the live file with
one change that breaks one rule, made from the live text so that it follows the file, and
the live file is its positive control. Where no live line reaches a branch (a job that
calls a reusable workflow, a shape the reader cannot read, an allowlist entry), the test
writes its own short input. The Python check's plants, `_PYTHON_PLANTS`, are made the same
way, but each pattern is replaced everywhere it matches, so that renaming every cell's
`python` key is one plant. A check never shown to fail has not been shown to work.
"""

import json
import re
import shlex
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import NoReturn, TypeAlias

import pytest
from outside_pins import locks
from test_ci_gates_documented import (
    _KEY_VALUE,  # pyright: ignore[reportPrivateUsage]
    _PLANTED_WORKFLOW,  # pyright: ignore[reportPrivateUsage]
    _indent,  # pyright: ignore[reportPrivateUsage]
    _is_content,  # pyright: ignore[reportPrivateUsage]
    _is_dependency_sync,  # pyright: ignore[reportPrivateUsage]
    _read_steps,  # pyright: ignore[reportPrivateUsage]
    _scalar,  # pyright: ignore[reportPrivateUsage]
    _Step,  # pyright: ignore[reportPrivateUsage]
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOWS = _REPO_ROOT / ".github" / "workflows"
_CI = _WORKFLOWS / "ci.yaml"
_WEEKLY = _WORKFLOWS / "weekly.yaml"
_DEPENDABOT = _REPO_ROOT / ".github" / "dependabot.yml"
_PYPROJECT = _REPO_ROOT / "pyproject.toml"
_CORE = _REPO_ROOT / "plugins" / "core"
_SAMPLE_DOC = _REPO_ROOT / "docs" / "sharing-usage-with-a-team.md"

# A floor on the scan surface, as `_GATE_FLOOR` is one on the gates: a glob that finds no
# workflow would let every check below pass over nothing.
_WORKFLOW_FLOOR = 1

# The one grant a workflow carries without an allowlist entry, at its top level only.
_READ_ONLY = {"contents": "read"}

# A widening of the permissions, keyed by job id, or "top" for the workflow's own block:
# the permissions as `_render` writes them, and the reason the job needs them. Empty: no
# job needs more than to read the repository.
_PERMISSION_ALLOWLIST: dict[str, tuple[str, str]] = {}

# Dependabot moves the pinned actions' SHAs and the dev tools' versions in uv.lock; a pin
# nobody moves stays on a release nobody watches. uv's own version in ci.yaml's `env:` is one
# that it does not read: the comment there says when to raise it by hand.
_ECOSYSTEMS = ("github-actions", "uv")

_PIN = re.compile(
    r"^(?P<action>[\w.-]+/[\w.-]+(?:/[^@\s]+)?)@(?P<ref>[^\s#]+)"
    r"(?:[ \t]+(?P<comment>#.*))?$"
)
_SHA = re.compile(r"[0-9a-f]{40}")
_VERSION_COMMENT = re.compile(r"# v\d+(?:\.\d+)*")
_ITEM = re.compile(r"^(?P<dash> *)- +(?P<text>\S.*)$")
_YAML_FENCE = re.compile(r"^[ \t]*```yaml[ \t]*$")
_FENCE_END = re.compile(r"^[ \t]*```[ \t]*$")
_USES_LINE = re.compile(r"^[ \t]*(?:- +)?uses:[ \t]+(?P<value>\S.*?)[ \t]*$")

# A cell that names its Python in a matrix: `uv sync` or `uv run`, its own flags, then the
# matrix value, then the program. A bare `uv run` goes back to the Python `.python-version`
# pins, so the cell would test 3.11 under another name.
_HOLDS_THE_CELL_PYTHON = re.compile(
    r"^uv (?:sync|run)(?: --[\w-]+)* --python \$\{\{ matrix\.python \}\}(?: |$)"
)
# `UV_PYTHON`, or setup-uv's `python-version` input that sets it, reaches the suite's own
# nested `uv run` calls; compared case-folded, as Windows reads environment names.
_PYTHON_OVERRIDES = ("uv_python", "python-version")

# The report job and the gate job, by id: a renamed or removed job fails the report check as
# "nothing was checked", never passes it. The gates' Python is the one `.python-version` pins.
_REPORT_JOB = "portability"
_GATE_JOB = "checks"
_PINNED_PYTHON = _REPO_ROOT / ".python-version"
_MATRIX_KEY = re.compile(r"^\$\{\{ matrix\.(?P<key>[\w-]+) \}\}$")

# The gate job on the newest Python, by id, and the literal that each of its uv commands
# names, right after the command's own flags, as `_HOLDS_THE_CELL_PYTHON` asks of a cell.
_NEWEST_JOB = "newest-python"
_NAMES_A_PYTHON = re.compile(
    r"^uv (?:sync|run)(?: --[\w-]+)* --python (?P<python>\d+\.\d+)(?: |$)"
)

# The two actions whose inputs a check reads, as a `uses:` names them before its commit.
_CHECKOUT = "actions/checkout"
_SETUP_UV = "astral-sh/setup-uv"
_ONE_VERSION = re.compile(r"\d+\.\d+\.\d+")
_ENV_NAME = re.compile(r"\benv\.([\w-]+)")
_REQUIRED_UV = (
    "`required-version` stops each local run under another uv; the version CI runs on stands "
    "in the workflow's `env:`"
)

# The minutes after which GitHub ends a job on its own machines, so a longer limit is none
# (https://docs.github.com/en/actions/reference/limits).
_GITHUB_LIMIT = 360

_EXPRESSION = re.compile(r"\$\{\{(?P<body>.*?)\}\}")
# Whatever no form here holds (`<`, `[`, a comma) is a token of one character, so that
# `_worked_out` refuses it and never passes over it.
_TOKEN = re.compile(r"'(?:[^']|'')*'|&&|\|\||[!=]=|[\w.-]+|\S")
_LITERALS: dict[str, bool | None] = {"true": True, "false": False, "null": None}

# A mapping's keys, each with its inline value as written and the lines nested under it.
_Entries = dict[str, tuple[str, list[str]]]
_Permissions = dict[str, str] | str
# What a name or an expression stands for; a mapping is a context, or a part of one.
_Value: TypeAlias = "str | int | bool | None | Mapping[str, _Value]"


def _value(raw: str) -> str:
    """An inline value without its quotes or comment; empty when only a comment follows the key."""
    return "" if raw.startswith("#") else _scalar(raw)


def _mapping(lines: list[str], where: str) -> _Entries:
    """A block mapping whose keys sit at the indent of its first content line.

    A sequence written at its key's own indent (`steps:`, then `- name:` beneath it with no
    further indent) belongs to that key, as in YAML. Any other line this reader cannot place
    raises, so a key it cannot see is never silently absent.
    """
    entries: _Entries = {}
    content = [line for line in lines if _is_content(line)]
    if not content:
        return entries
    indent = _indent(content[0])
    key: str | None = None
    for line in content:
        at = _indent(line)
        text = line[at:]
        if at == indent and not text.startswith("- "):
            pair = _KEY_VALUE.match(text)
            if pair is None or pair["key"] in entries:
                raise ValueError(f"cannot read {where}: {line!r}")
            name: str = pair["key"]
            entries[name] = ((pair["value"] or "").strip(), [])
            key = name
        elif key is not None and (
            at > indent or (at == indent and not _value(entries[key][0]))
        ):
            entries[key][1].append(line)
        else:
            raise ValueError(f"cannot read {where}: {line!r}")
    return entries


def _items(lines: list[str], where: str) -> list[_Entries]:
    """A block sequence of mappings, each item read by `_mapping`."""
    items: list[list[str]] = []
    content = [line for line in lines if _is_content(line)]
    dash = _indent(content[0]) if content else 0
    for line in content:
        item = _ITEM.match(line)
        if item is not None and len(item["dash"]) == dash:
            # The item's first key moves to the column its text starts at, beside its other keys.
            items.append([" " * (len(line) - len(item["text"])) + item["text"]])
        elif items and _indent(line) > dash:
            items[-1].append(line)
        else:
            raise ValueError(f"cannot read {where}: {line!r}")
    return [_mapping(item, where) for item in items]


def _block(entries: _Entries, key: str, where: str) -> list[str]:
    """The lines under `key`, which must be a block, not an inline value."""
    if key not in entries:
        raise ValueError(f"cannot read {where}: no `{key}:`")
    raw, lines = entries[key]
    if _value(raw):
        raise ValueError(f"cannot read {where}: `{key}: {raw}`; write it as a block")
    return lines


def _permissions(raw: str, lines: list[str], where: str) -> _Permissions:
    value = _value(raw)
    if value:
        if value[0] in "{[" or lines:
            raise ValueError(f"cannot read {where}: `permissions: {raw}`")
        return value
    found: dict[str, str] = {}
    for scope, (level_raw, nested) in _mapping(lines, where).items():
        level = _value(level_raw)
        if not level or nested:
            raise ValueError(f"cannot read {where}: the `{scope}` permission")
        found[scope] = level
    if not found:
        raise ValueError(f"cannot read {where}: an empty `permissions:`")
    return found


def _render(permissions: _Permissions) -> str:
    if isinstance(permissions, str):
        return permissions
    return ", ".join(f"{scope}: {level}" for scope, level in permissions.items())


@dataclass(frozen=True)
class _Workflow:
    triggers: tuple[str, ...]
    permissions: _Permissions | None  # None: the workflow has no top-level block
    job_permissions: dict[str, _Permissions]
    job_uses: tuple[str, ...]  # a job that calls a reusable workflow
    steps: tuple[_Step, ...]


def _read_workflow(text: str, where: str) -> _Workflow:
    top = _mapping(text.splitlines(), where)
    triggers = tuple(_mapping(_block(top, "on", where), f"{where} `on:`"))
    if not triggers:
        raise ValueError(f"cannot read {where}: `on:` names no trigger")
    permissions = (
        _permissions(*top["permissions"], where) if "permissions" in top else None
    )
    job_permissions: dict[str, _Permissions] = {}
    job_uses: list[str] = []
    for job, (raw, lines) in _mapping(_block(top, "jobs", where), where).items():
        if _value(raw):
            raise ValueError(f"cannot read {where}: job `{job}: {raw}`")
        keys = _mapping(lines, f"{where} job `{job}`")
        if "permissions" in keys:
            job_permissions[job] = _permissions(
                *keys["permissions"], f"{where} job `{job}`"
            )
        if "uses" in keys:
            job_uses.append(keys["uses"][0])
        if "steps" in keys or "uses" not in keys:
            # `_read_steps` reads only a `steps:` written as a block. Any other form (a flow
            # list, an anchor, an alias) or no steps at all must fail here, or the pin and
            # sync checks would pass over steps nobody read.
            _block(keys, "steps", f"{where} job `{job}`")
    return _Workflow(
        triggers=triggers,
        permissions=permissions,
        job_permissions=job_permissions,
        job_uses=tuple(job_uses),
        steps=tuple(_read_steps(text)),
    )


def _workflow_files(folder: Path) -> list[Path]:
    files = sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")])
    if len(files) < _WORKFLOW_FLOOR:
        raise ValueError(
            f"found {len(files)} workflow file(s) under {folder}, expected at least "
            f"{_WORKFLOW_FLOOR}: a check over no file proves nothing"
        )
    return files


def _uses_values(text: str, where: str) -> list[str]:
    workflow = _read_workflow(text, where)
    steps = [step.uses for step in workflow.steps if step.uses is not None]
    return [*steps, *workflow.job_uses]


def _sync_commands(text: str, where: str) -> list[str]:
    return [
        command
        for step in _read_workflow(text, where).steps
        for command in step.commands
        if _is_dependency_sync(command)
    ]


def _pin_problem(uses: str) -> str | None:
    pin = _PIN.match(uses)
    if pin is None:
        return "is not `<owner>/<repo>[/<path>]@<commit>`"
    if _SHA.fullmatch(pin["ref"]) is None:
        return "is not pinned to a 40-character commit SHA"
    if pin["comment"] is None or _VERSION_COMMENT.fullmatch(pin["comment"]) is None:
        return "has no `# v<version>` comment after its SHA"
    return None


def _trigger_findings(where: str, text: str) -> list[str]:
    return [
        f"{where}: the trigger `{trigger}` runs a pull request's code with the base "
        "repository's token and secrets; use `pull_request`"
        for trigger in _read_workflow(text, where).triggers
        if trigger == "pull_request_target"
    ]


def _allowed(
    scope: str, permissions: _Permissions, allowlist: Mapping[str, tuple[str, str]]
) -> bool:
    entry = allowlist.get(scope)
    return entry is not None and entry[0] == _render(permissions)


def _permission_findings(
    where: str,
    text: str,
    allowlist: Mapping[str, tuple[str, str]] = _PERMISSION_ALLOWLIST,
) -> list[str]:
    workflow = _read_workflow(text, where)
    findings: list[str] = []
    if workflow.permissions is None:
        findings.append(
            f"{where}: no top-level `permissions:`, so every job gets the repository's "
            "default token; add `permissions:` with `contents: read`"
        )
    elif workflow.permissions != _READ_ONLY and not _allowed(
        "top", workflow.permissions, allowlist
    ):
        findings.append(
            f"{where}: top-level permissions `{_render(workflow.permissions)}`, where "
            "`contents: read` is the only grant without an allowlist entry"
        )
    for job, permissions in workflow.job_permissions.items():
        if not _allowed(job, permissions, allowlist):
            findings.append(
                f"{where}: job `{job}` sets permissions `{_render(permissions)}`; name the "
                "widening and its reason in _PERMISSION_ALLOWLIST, or remove it"
            )
    return findings


def _pin_findings(where: str, text: str) -> list[str]:
    return [
        f"{where}: `{uses}` {problem}; pin it as `<action>@<commit SHA> # v<version>`"
        for uses in _uses_values(text, where)
        if (problem := _pin_problem(uses)) is not None
    ]


def _sync_findings(where: str, text: str) -> list[str]:
    return [
        f"{where}: `{command}` rewrites a stale uv.lock inside the runner instead of "
        "failing; add `--locked`"
        for command in _sync_commands(text, where)
        if "--locked" not in command.split()
    ]


def _ecosystems(text: str, where: str) -> list[str]:
    updates = _block(_mapping(text.splitlines(), where), "updates", where)
    names: list[str] = []
    for item in _items(updates, where):
        if "package-ecosystem" not in item:
            raise ValueError(f"cannot read {where}: an update with no ecosystem")
        names.append(_value(item["package-ecosystem"][0]))
    return names


def _ecosystem_findings(where: str, text: str) -> list[str]:
    found = _ecosystems(text, where)
    return [
        f"{where}: no update for the `{name}` ecosystem, so its pins stay on a release "
        "nobody watches"
        for name in _ECOSYSTEMS
        if name not in found
    ]


def _matrix_cells(keys: _Entries, where: str) -> tuple[_Entries, list[_Entries]] | None:
    """A job's matrix and its `include` cells; None when the job has no matrix."""
    if "strategy" not in keys:
        return None
    strategy = _mapping(_block(keys, "strategy", where), f"{where} `strategy:`")
    if "matrix" not in strategy:
        return None
    matrix = _mapping(_block(strategy, "matrix", where), f"{where} `matrix:`")
    cells = (
        _items(_block(matrix, "include", where), f"{where} `include:`")
        if "include" in matrix
        else []
    )
    return matrix, cells


def _inline(entries: _Entries, key: str) -> str:
    """A key's inline value, or empty when the key is absent."""
    raw, below = entries.get(key, ("", []))
    if _value(raw) and below:
        raise ValueError(f"cannot read `{key}: {raw}`, which goes on in the next lines")
    return _value(raw)


def _cell_text(cell: _Entries) -> str:
    return ", ".join(f"{key}: {_inline(cell, key)}" for key in cell)


def _keys_anywhere(text: str) -> list[str]:
    """Every mapping key the file writes, at any depth, a list item's first key included."""
    keys = (
        _KEY_VALUE.match(line.lstrip(" ").removeprefix("- "))
        for line in text.splitlines()
        if _is_content(line)
    )
    return [pair["key"] for pair in keys if pair is not None]


def _uv_commands(job: list[str]) -> list[str]:
    """Every command of a job's steps that has the word `uv`, whatever stands before it."""
    return [
        command
        for step in _read_steps("\n".join(job))
        for command in step.commands
        if "uv" in command.split()
    ]


def _python_findings(where: str, text: str) -> list[str]:
    """A job whose matrix names a Python tests that Python, and no setting overrides it."""
    jobs = _mapping(_block(_mapping(text.splitlines(), where), "jobs", where), where)
    findings: list[str] = []
    checked = 0
    for job, (_, lines) in jobs.items():
        found = _matrix_cells(_mapping(lines, f"{where} job `{job}`"), where)
        if found is None:
            continue
        matrix, cells = found
        named = [cell for cell in cells if "python" in cell]
        if "python" not in matrix and not named:
            continue
        checked += 1
        if "python" not in matrix:
            findings += [
                f"{where}: job `{job}` names a Python in a matrix, but not in its cell "
                f"({_cell_text(cell)}), whose `--python` then gets no value, so that "
                "cell tests no Python it names"
                for cell in cells
                if "python" not in cell
            ]
        commands = _uv_commands(lines)
        if not any(command.split()[:2] == ["uv", "run"] for command in commands):
            findings.append(
                f"{where}: job `{job}` names a Python but runs no `uv run`, so nothing "
                "was checked"
            )
        findings += [
            f"{where}: job `{job}` runs `{command}`, which tests the Python of "
            "`.python-version`, not the cell's; put `--python ${{ matrix.python }}` "
            "right after the uv command's own flags"
            for command in commands
            if _HOLDS_THE_CELL_PYTHON.match(command) is None
        ]
    if not checked:
        findings.append(
            f"{where}: no job names its Python in a matrix, so nothing was checked"
        )
    findings += [
        f"{where}: the key `{key}` sets UV_PYTHON, which reaches the suite's own nested "
        "`uv run` calls; name the cell's Python with `--python` on each command instead"
        for key in _keys_anywhere(text)
        if key.casefold() in _PYTHON_OVERRIDES
    ]
    return findings


def _report_job_findings(where: str, text: str, pinned: str) -> list[str]:
    """The report job reports and never gates, and each cell has the gates' system or their Python.

    The flag sits on the job: on a step, the cell would show green while that step fails.
    Each cell differs from the gate job in its system or in its Python, the one `pinned`
    names, never in both and never in neither, so that a red cell names its cause.
    """
    jobs = _mapping(_block(_mapping(text.splitlines(), where), "jobs", where), where)
    missing = [job for job in (_REPORT_JOB, _GATE_JOB) if job not in jobs]
    if missing:
        return [f"{where}: no job `{job}`, so nothing was checked" for job in missing]
    report_where = f"{where} job `{_REPORT_JOB}`"
    report = _mapping(jobs[_REPORT_JOB][1], report_where)
    gate = _mapping(jobs[_GATE_JOB][1], f"{where} job `{_GATE_JOB}`")
    findings: list[str] = []
    if _inline(report, "continue-on-error").lower() != "true":
        findings.append(
            f"{where}: job `{_REPORT_JOB}` does not carry `continue-on-error: true` "
            "itself, so a red cell fails the run"
        )
    findings += [
        f"{where}: a step of job `{_REPORT_JOB}` carries `continue-on-error`, so its "
        "cell shows green while that step fails"
        for step in _items(_block(report, "steps", report_where), report_where)
        if "continue-on-error" in step
    ]
    gate_system = _inline(gate, "runs-on")
    runs_on = _inline(report, "runs-on")
    system = _MATRIX_KEY.match(runs_on)
    found = _matrix_cells(report, report_where)
    if (
        not gate_system
        or "${{" in gate_system
        or ("${{" in runs_on and system is None)
        or found is None
        or set(found[0]) != {"include"}
        or not found[1]
    ):
        raise ValueError(
            f"cannot read {report_where}: it must run on `include` cells only, its "
            f"`runs-on` a literal or one matrix key, and `{_GATE_JOB}` on a literal system"
        )
    for cell in found[1]:
        changed = [
            what
            for what, mine, gates in (
                (
                    "its system",
                    _inline(cell, system["key"]) if system else runs_on,
                    gate_system,
                ),
                ("its Python", _inline(cell, "python"), pinned),
            )
            if mine != gates
        ]
        if len(changed) != 1:
            findings.append(
                f"{where}: the cell ({_cell_text(cell)}) of job `{_REPORT_JOB}` changes "
                f"{' and '.join(changed) or 'nothing'} from `{_GATE_JOB}` "
                f"({gate_system}, Python {pinned}); a cell changes one of the two, so "
                "that a red cell names its cause"
            )
    return findings


def _newest_python_findings(where: str, text: str, pinned: str) -> list[str]:
    """The job on the newest Python gates: a test that fails only there fails the run.

    It differs from the gate job in its Python alone, so that a red run names its cause.
    """
    jobs = _mapping(_block(_mapping(text.splitlines(), where), "jobs", where), where)
    missing = [job for job in (_NEWEST_JOB, _GATE_JOB) if job not in jobs]
    if missing:
        return [f"{where}: no job `{job}`, so nothing was checked" for job in missing]
    job_where = f"{where} job `{_NEWEST_JOB}`"
    lines = jobs[_NEWEST_JOB][1]
    newest = _mapping(lines, job_where)
    gate = _mapping(jobs[_GATE_JOB][1], f"{where} job `{_GATE_JOB}`")
    steps = _items(_block(newest, "steps", job_where), job_where)
    findings = [
        f"{job_where} carries `{key}`, on the job or on a step, so a run can pass while "
        "the suite fails or is not run on that Python"
        for key in ("continue-on-error", "if")
        if any(key in holder for holder in (newest, *steps))
    ]
    system, gate_system = _inline(newest, "runs-on"), _inline(gate, "runs-on")
    if system != gate_system:
        findings.append(
            f"{job_where} runs on `{system}`, `{_GATE_JOB}` on `{gate_system}`: it changes "
            "only the Python, so that a red run names its cause"
        )
    commands = _uv_commands(lines)
    if not any(command.split()[:2] == ["uv", "run"] for command in commands):
        findings.append(f"{job_where} runs no `uv run`, so nothing was checked")
    named = [_NAMES_A_PYTHON.match(command) for command in commands]
    findings += [
        f"{job_where} runs `{command}`, which names no Python; put `--python <number>` "
        "right after the uv command's own flags"
        for command, python in zip(commands, named, strict=True)
        if python is None
    ]
    pythons = {python["python"] for python in named if python is not None}
    if len(pythons) > 1 or pinned in pythons:
        findings.append(
            f"{job_where} names Python {', '.join(sorted(pythons))}, where one Python "
            f"other than the {pinned} of `{_GATE_JOB}` is expected"
        )
    return findings


def _worked_out(
    expression: str,
    names: Mapping[str, _Value],
    status: Mapping[str, bool] | None = None,
) -> str | int | bool | None:
    """What GitHub makes of an expression, in the forms this workflow needs.

    Names, strings, `!`, `==` and `!=` between two strings, `&&`, `||` and brackets, and in an
    `if:` the status functions. `&&` and `||` give back one of their operands, and a comparison
    ignores letter case
    (https://docs.github.com/en/actions/reference/workflows-and-actions/expressions). Any other
    form raises, and so does a name that the planted run does not hold: GitHub reads a misspelt
    name as null, which would pass here for an answer. GitHub publishes cases for such readers in
    `expressions/testdata` of github.com/actions/languageservices: run them after a change here.
    """
    tokens = [*_TOKEN.findall(expression), ""]  # the empty one stands for the end

    def refuse() -> NoReturn:
        raise ValueError(f"cannot read the expression `{expression.strip()}`")

    def take(token: str) -> bool:
        if tokens[0] != token:
            return False
        tokens.pop(0)
        return True

    def either() -> _Value:
        value = both()
        while take("||"):
            other = both()
            value = value or other
        return value

    def both() -> _Value:
        value = compared()
        while take("&&"):
            other = compared()
            value = value and other
        return value

    def compared() -> _Value:
        value = operand()
        for sign, same in (("==", True), ("!=", False)):
            if take(sign):
                other = operand()
                if not (isinstance(value, str) and isinstance(other, str)):
                    refuse()
                return (value.casefold() == other.casefold()) is same
        return value

    def operand() -> _Value:
        if take("!"):
            return not operand()
        if take("("):
            value = either()
            if not take(")"):
                refuse()
            return value
        word = tokens.pop(0)
        if len(word) > 1 and word.startswith("'"):
            return word[1:-1].replace("''", "'")
        if word in _LITERALS:
            return _LITERALS[word]
        if status is not None and word in status:
            if not (take("(") and take(")")):
                refuse()
            return status[word]
        value = names
        for part in word.split("."):
            if value is None:
                return None
            if not isinstance(value, Mapping) or part not in value:
                refuse()
            value = value[part]
        return value

    value = either()
    if tokens != [""] or isinstance(value, Mapping):
        refuse()
    return value


def _bare(raw: str) -> str:
    """The expression of a key that takes one with or without its `${{ }}`."""
    whole = _EXPRESSION.fullmatch(raw)
    return raw if whole is None else whole["body"]


def _filled_in(raw: str, names: Mapping[str, _Value]) -> str:
    """A key's text with each `${{ }}` in it worked out; null leaves nothing there."""

    def text(match: re.Match[str]) -> str:
        value = _worked_out(match["body"], names)
        return "" if value is None else str(value)

    return _EXPRESSION.sub(text, raw)


@dataclass(frozen=True)
class _Run:
    what: str  # as a finding names it
    github: Mapping[str, _Value]


def _run_of(
    what: str, run_id: int, pull_request: int | None = None, workflow: str = "CI"
) -> _Run:
    """A run that a push to that pull request starts, or to `main` when none is named.

    Every pull request here comes from a branch of one name, as those of two forks can. A push to
    `main` has no pull request, and GitHub answers null for each part of what is not there.
    """
    pushed = pull_request is None
    return _Run(
        what,
        {
            "workflow": workflow,
            "run_id": str(run_id),
            "event_name": "push" if pushed else "pull_request",
            "ref": "refs/heads/main" if pushed else f"refs/pull/{pull_request}/merge",
            "head_ref": "" if pushed else "patch-1",
            "event": {"pull_request": None if pushed else {"number": pull_request}},
        },
    )


_OLDER = _run_of("the older run of a pull request", 9001, 41)
_NEWER = _run_of("the run of a pull request's newest push", 9002, 41)
_OTHER = _run_of("a run of another pull request", 9003, 42)
_SCAN = _run_of("that push's run of another workflow", 9004, 41, "Scan")
_MAIN = _run_of("a run of `main`", 9005)
_NEXT = _run_of("the run of the next push to `main`", 9006)

# The states of a run, each by the status function that answers true in it alone.
_STATES = {
    "success": "while every step passes",
    "failure": "after a step has failed",
    "cancelled": "once it is cancelled",
}


def _status(state: str) -> dict[str, bool]:
    """What each status function of an `if:` answers in a state; `always()` is true in all."""
    return {name: name == state for name in _STATES} | {"always": True}


def _job_keys(text: str, where: str) -> dict[str, _Entries]:
    """Each job's own keys, by its id."""
    jobs = _block(_mapping(text.splitlines(), where), "jobs", where)
    return {
        job: _mapping(lines, f"{where} job `{job}`")
        for job, (_, lines) in _mapping(jobs, where).items()
    }


def _job_steps(text: str, where: str) -> list[tuple[str, _Entries]]:
    """Each step of each job that has steps, with the job's id."""
    return [
        (job, step)
        for job, keys in _job_keys(text, where).items()
        if "steps" in keys
        for step in _items(_block(keys, "steps", where), f"{where} job `{job}`")
    ]


def _is_use_of(action: str, uses: str) -> bool:
    """Whether a `uses:` names the action; GitHub does not look at the letter case."""
    return uses.casefold().startswith(f"{action}@")


def _inputs_of(action: str, text: str, where: str) -> list[tuple[str, _Entries]]:
    """The `with:` keys of each step that uses the action, with the id of its job."""
    return [
        (job, _mapping(_block(step, "with", where) if "with" in step else [], where))
        for job, step in _job_steps(text, where)
        if _is_use_of(action, _inline(step, "uses"))
    ]


def _credential_findings(where: str, text: str) -> list[str]:
    return [
        f"{where}: a checkout of job `{job}` leaves the job's token to the steps after it, "
        "which run a pull request's own code; add `persist-credentials: false`"
        for job, inputs in _inputs_of(_CHECKOUT, text, where)
        if _inline(inputs, "persist-credentials").lower() != "false"
    ]


def _uv_version_findings(where: str, text: str) -> list[str]:
    """Each set-up step reads uv's one exact version from the workflow's own `env:`.

    A job or a step that sets the name again hides that version: GitHub takes the nearest one.
    The names are compared without their letter case, as a Windows machine reads them.
    """
    top = _mapping(text.splitlines(), where)
    shared = _mapping(_block(top, "env", where), where) if "env" in top else {}
    names: dict[str, _Value] = {"env": {key: _inline(shared, key) for key in shared}}
    findings: list[str] = []
    read: set[str] = set()
    for job, inputs in _inputs_of(_SETUP_UV, text, where):
        raw = _inline(inputs, "version")
        read.update(name.casefold() for name in _ENV_NAME.findall(raw))
        if "${{" not in raw or _ONE_VERSION.fullmatch(_filled_in(raw, names)) is None:
            findings.append(
                f"{where}: job `{job}` sets uv up with `version: {raw}`; read one exact "
                "version from the workflow's own `env:`, or a release of uv can turn a run "
                "red with no change here"
            )
    findings += [
        f"{where}: `{name}` of the workflow's own `env:` is set again in job `{job}`, so the "
        "job can run on another uv"
        for job, entries in (*_job_keys(text, where).items(), *_job_steps(text, where))
        if "env" in entries
        for name in _mapping(_block(entries, "env", f"{where} job `{job}`"), where)
        if name.casefold() in read
    ]
    return findings


def _builder_findings(where: str, text: str) -> list[str]:
    """What builds the kit in each sync has one exact version, and uv's is never named here."""
    project = tomllib.loads(text)
    requires: list[str] = project["build-system"]["requires"]
    findings = [
        f"{where}: `{requirement}` names no one version, and uv.lock holds none for it, so a "
        "release of it can fail a sync with no change here; write `<name>==<version>`"
        for requirement in requires
        if re.fullmatch(rf"[\w.-]+=={_ONE_VERSION.pattern}", requirement) is None
    ]
    if "required-version" in project.get("tool", {}).get("uv", {}):
        findings.append(f"{where}: {_REQUIRED_UV}")
    return findings


def _uv_toml_findings(path: Path) -> list[str]:
    """The same rule for a `uv.toml`, where there is one."""
    settings = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return [f"{path.name}: {_REQUIRED_UV}"] if "required-version" in settings else []


def _minutes(entries: _Entries, where: str) -> int:
    """`timeout-minutes` as a number; 0 when the key is absent."""
    raw = _inline(entries, "timeout-minutes") or "0"
    if not raw.isdecimal():
        raise ValueError(f"cannot read {where}: `timeout-minutes: {raw}`")
    return int(raw)


def _limit_findings(where: str, text: str) -> list[str]:
    """The gate job ends a hang by itself, and its suite, the longest step, ends first.

    A step at its limit fails under its own name. A job at its limit is cancelled, which is also
    how a run ends that a newer push replaced.
    """
    job_where = f"{where} job `{_GATE_JOB}`"
    suites = [
        step
        for job, step in _job_steps(text, where)
        if job == _GATE_JOB and "pytest" in _inline(step, "run").split()
    ]
    if not suites:
        return [f"{job_where} runs no pytest, so nothing was checked"]
    limit = _minutes(_job_keys(text, where)[_GATE_JOB], job_where)
    return [
        f"{job_where} has a limit of {limit} minutes and its suite one of {minutes} (0: "
        "none); give the job a limit and the suite a shorter one, neither above "
        f"{_GITHUB_LIMIT}, where GitHub ends the job by itself"
        for minutes in (_minutes(suite, job_where) for suite in suites)
        if not 0 < minutes < limit <= _GITHUB_LIMIT
    ]


def _asked(where: str, text: str, *runs: _Run) -> tuple[_Run, ...]:
    """The planted runs a rule works out, which have to stand for each event of `on:`.

    An event counts by its name: another branch under `push:` is not seen.
    """
    events = [run.github["event_name"] for run in runs]
    for trigger in _read_workflow(text, where).triggers:
        if trigger not in events:
            raise ValueError(
                f"cannot read {where}: `on:` holds `{trigger}`, and no planted run stands for "
                "it; plant two, as for `main`"
            )
    return runs


def _concurrency_findings(where: str, text: str) -> list[str]:
    """A new push to a pull request ends its older run, and nothing ends a run of `main`.

    A shared group alone can end a run: GitHub drops the one that waits in it when the next one
    comes, whatever `cancel-in-progress` says
    (https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency).
    So no two runs may share one but those of this workflow for one pull request.
    """
    runs = _asked(where, text, _NEWER, _SCAN, _OTHER, _MAIN, _NEXT)
    top = _mapping(text.splitlines(), where)
    keys = _mapping(_block(top, "concurrency", where), f"{where} `concurrency:`")
    if set(keys) != {"group", "cancel-in-progress"}:
        raise ValueError(f"cannot read {where}: `concurrency:` with {', '.join(keys)}")

    def group(run: _Run) -> str:
        return _filled_in(_inline(keys, "group"), {"github": run.github}).casefold()

    def cancels(run: _Run) -> bool:
        flag = _bare(_inline(keys, "cancel-in-progress"))
        return _worked_out(flag, {"github": run.github}) is True

    findings = [
        f"{where}: {one.what} and {two.what} share the group `{group(one)}`, so one can end "
        "the other"
        for one, two in combinations(runs, 2)
        if group(one) == group(two)
    ]
    if group(_OLDER) != group(_NEWER) or not cancels(_NEWER):
        findings.append(f"{where}: {_OLDER.what} goes on after a new push to it")
    if cancels(_MAIN):
        findings.append(
            f"{where}: {_MAIN.what} works out as one that cancels; only a pull request's does"
        )
    findings += [
        f"{where}: job `{job}` has a `concurrency:` of its own, which can end a job of `main`"
        for job, entries in _job_keys(text, where).items()
        if "concurrency" in entries
    ]
    return findings


def _holds(raw: str, run: _Run, state: str) -> bool:
    """Whether an `if:` is true; GitHub adds `success()` to one that asks for no status."""
    condition, status = _bare(raw), _status(state)
    asks = not status.keys().isdisjoint(_TOKEN.findall(condition))
    value = bool(_worked_out(condition, {"github": run.github}, status))
    return value and (asks or status["success"])


def _condition_findings(where: str, text: str) -> list[str]:
    """An `if:` here only keeps a step going after a failure, in a run that is not cancelled.

    One that is false for an event leaves its step or job out of that event's runs, and nothing
    turns red. One that is true in a cancelled run keeps the run going that a push replaced.
    """
    runs = _asked(where, text, _NEWER, _MAIN)
    return [
        f"{where}: in job `{job}`, `if: {_inline(entries, 'if')}` is {held} in {run.what}, "
        f"{when}; it has to be true until the run is cancelled, and false from then on"
        for job, entries in (*_job_keys(text, where).items(), *_job_steps(text, where))
        if "if" in entries
        for run in runs
        for state, when in _STATES.items()
        if (held := _holds(_inline(entries, "if"), run, state))
        is (state == "cancelled")
    ]


def _sample_uses(text: str) -> list[str]:
    """Every `uses:` value inside the document's fenced yaml blocks; no other line is read."""
    found: list[str] = []
    inside = False
    for line in text.splitlines():
        if not inside:
            inside = _YAML_FENCE.match(line) is not None
        elif _FENCE_END.match(line) is not None:
            inside = False
        elif (uses := _USES_LINE.match(line)) is not None:
            found.append(uses["value"])
    return found


def _docs_pin_findings(where: str, text: str) -> list[str]:
    values = _sample_uses(text)
    if not values:
        raise ValueError(
            f"cannot read {where}: no `uses:` line in a fenced yaml sample, and a check "
            "over no pin proves nothing"
        )
    return [
        f"{where}: the sample's `{uses}` {problem}"
        for uses in values
        if (problem := _pin_problem(uses)) is not None
    ]


def _clock_findings(where: str, text: str) -> list[str]:
    """What the clock starts is tried in the change that brings it, ends by itself, and shows when it fails.

    GitHub mails a run of the clock to whoever last changed its `cron` line, and that person can ask for failed runs
    only (https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs). A run that
    passes over a failure is green, and GitHub cancels a job at its limit, so each step fails at one of its own, and the
    job's is longer than all of them together. And its set-up of uv keeps no cache, because every later run may read one
    that a run of `main` has written
    (https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching).

    A script counts when a command names it as `tests/<name>.py`. Not seen: one started in another way, a command that
    ends with 0 whatever it found, an `if:` that leaves a job or a step out of the clock's run, a cache that another
    action keeps, a `concurrency:` by which another run ends the clock's, and a `cron` line that names no day.
    """
    top = _mapping(text.splitlines(), where)
    events = _mapping(_block(top, "on", where), f"{where} `on:`")
    if "schedule" not in events:
        return []
    # No `pull_request:` is a filter that lets nothing through; one with no filter lets each change through.
    asked: _Entries = {"paths": ("", [])}
    if "pull_request" in events:
        asked = _mapping(_block(events, "pull_request", where), where)
    lines = _block(asked, "paths", where) if "paths" in asked else []
    paths = [_value(line.strip().removeprefix("- ")) for line in lines]
    if set(asked) - {"paths"} or any(path.startswith("!") for path in paths):
        raise ValueError(
            f"cannot read {where}: `pull_request:` filters by more than plain `paths:`"
        )
    jobs, steps = _job_keys(text, where), _job_steps(text, where)
    commands = " ".join(_inline(step, "run") for _, step in steps)
    findings = [
        f"{where}: a change to `{path}` lands untried, because no pull request with it starts this workflow; name it "
        "under `pull_request:`, `paths:`"
        for path in (where, *re.findall(r"\btests/\S+\.py\b", commands))
        if "paths" in asked and path not in paths
    ]
    findings += [
        f"{where}: job `{job}` carries `continue-on-error`, on the job or on a step, so a failed run of the clock ends "
        "green"
        for job, entries in (*jobs.items(), *steps)
        if "continue-on-error" in entries
    ]
    findings += [
        f"{where}: job `{job}` has no `timeout-minutes`, so a hang goes on for GitHub's {_GITHUB_LIMIT} minutes"
        for job, entries in jobs.items()
        if not 0 < _minutes(entries, where) <= _GITHUB_LIMIT
    ]
    findings += [
        f"{where}: `{_inline(step, 'run') or _inline(step, 'uses')}` of job `{job}` has no `timeout-minutes`, so a hang "
        "there ends in a cancelled run and not in a failed one"
        for job, step in steps
        if not _minutes(step, where)
    ]
    for job, entries in jobs.items():
        together = sum(_minutes(step, where) for each, step in steps if each == job)
        if together >= _minutes(entries, where) > 0:
            findings.append(
                f"{where}: the steps of job `{job}` may take {together} minutes together and the job "
                f"{_minutes(entries, where)}, so a hang can end in a cancelled run and not in a failed one"
            )
    findings += [
        f"{where}: job `{job}` lets the set-up of uv keep a cache; a run of the clock writes it for `main`, and the "
        "gates of ci.yaml read it; add `enable-cache: false`"
        for job, inputs in _inputs_of(_SETUP_UV, text, where)
        if _inline(inputs, "enable-cache").lower() != "false"
    ]
    return findings


def _where(path: Path) -> str:
    return path.relative_to(_REPO_ROOT).as_posix()


def _live_workflows() -> list[tuple[str, str]]:
    return [
        (_where(path), path.read_text(encoding="utf-8"))
        for path in _workflow_files(_WORKFLOWS)
    ]


@dataclass(frozen=True)
class _Plant:
    surface: Path  # the live file the plant is made from
    pattern: str  # replaced once, multi-line mode
    replacement: str
    check: Callable[[str, str], list[str]]
    expected: tuple[str, ...]  # words the findings hold; none: "cannot read"


def _plant(text: str, plant: _Plant) -> str:
    planted, count = re.subn(
        plant.pattern, plant.replacement, text, count=1, flags=re.MULTILINE
    )
    assert count == 1, (
        f"the plant {plant.pattern!r} matched nothing in {_where(plant.surface)}: the live "
        "text moved, so rebuild the plant from it"
    )
    return planted


_PLANTS: dict[str, _Plant] = {
    "pull-request-target": _Plant(
        _CI,
        r"^  pull_request:$",
        "  pull_request_target:",
        _trigger_findings,
        ("ci.yaml", "pull_request_target"),
    ),
    "tag-pin": _Plant(
        _CI,
        r"(actions/checkout@)[0-9a-f]{40} # v[\d.]+",
        r"\1v7",
        _pin_findings,
        ("actions/checkout@v7", "40-character"),
    ),
    "pin-without-version-comment": _Plant(
        _CI,
        r"(actions/checkout@[0-9a-f]{40}) # v[\d.]+",
        r"\1",
        _pin_findings,
        ("actions/checkout@", "# v<version>"),
    ),
    "top-level-write-all": _Plant(
        _CI,
        r"^permissions:\n  contents: read$",
        "permissions: write-all",
        _permission_findings,
        ("ci.yaml", "write-all"),
    ),
    "job-level-write-all": _Plant(
        _CI,
        r"^(  checks:\n)(    runs-on:)",
        r"\1    permissions: write-all\n\2",
        _permission_findings,
        ("`checks`", "write-all"),
    ),
    "no-top-level-permissions": _Plant(
        _CI,
        r"^permissions:\n  contents: read\n",
        "",
        _permission_findings,
        ("ci.yaml", "no top-level `permissions:`"),
    ),
    "sync-without-locked": _Plant(
        _CI,
        r"^(\s*run: uv sync\b.*?) --locked\b",
        r"\1",
        _sync_findings,
        ("`uv sync --dev`",),
    ),
    "dependabot-without-uv": _Plant(
        _DEPENDABOT,
        r"^  - package-ecosystem: uv\n(?:(?:    .*)?\n)*",
        "",
        _ecosystem_findings,
        ("dependabot.yml", "`uv`"),
    ),
    "on-as-a-flow-list": _Plant(
        _CI,
        r"^on:\n(?:(?:  .*)?\n)*",
        "on: [push, pull_request_target]\n",
        _trigger_findings,
        (),
    ),
    "docs-sample-tag-pin": _Plant(
        _SAMPLE_DOC,
        r"(uses: actions/setup-python@)[0-9a-f]{40} # v[\d.]+",
        r"\1v7",
        _docs_pin_findings,
        ("sharing-usage-with-a-team.md", "actions/setup-python@v7"),
    ),
    "a-checkout-that-keeps-the-token": _Plant(
        _CI,
        r"^          persist-credentials: false\n",
        "",
        _credential_findings,
        ("a checkout of job `checks`", "`persist-credentials: false`"),
    ),
    "the-last-checkout-keeps-the-token": _Plant(
        _CI,
        r"(?s)\A(.*)^          persist-credentials: false\n",
        r"\1",
        _credential_findings,
        ("a checkout of job `portability`",),
    ),
    "a-checkout-in-other-letters-keeps-the-token": _Plant(
        _CI,
        r"(?s)^(      - uses: )(?i:actions/checkout)(@.*?)^          persist-credentials: false\n",
        r"\1Actions/Checkout\2",
        _credential_findings,
        ("a checkout of job `checks`",),
    ),
    "a-set-up-step-with-no-version": _Plant(
        _CI,
        r"^          version: \$\{\{ env\.UV_VERSION \}\}\n",
        "",
        _uv_version_findings,
        ("job `checks` sets uv up with `version: `",),
    ),
    "the-last-set-up-step-with-no-version": _Plant(
        _CI,
        r"(?s)\A(.*)^          version: \$\{\{ env\.UV_VERSION \}\}\n",
        r"\1",
        _uv_version_findings,
        ("job `portability` sets uv up with `version: `",),
    ),
    "a-set-up-step-with-its-own-version": _Plant(
        _CI,
        r"^(          version: )\$\{\{ env\.UV_VERSION \}\}$",
        r'\g<1>"0.14.0"',
        _uv_version_findings,
        ("job `checks` sets uv up with `version: 0.14.0`",),
    ),
    "the-newest-uv-by-name": _Plant(
        _CI,
        r"^(  UV_VERSION: ).*$",
        r"\1latest",
        _uv_version_findings,
        ("read one exact version",),
    ),
    "a-uv-before-its-release": _Plant(
        _CI,
        r"^(  UV_VERSION: ).*$",
        r'\g<1>"0.14.0rc1"',
        _uv_version_findings,
        ("read one exact version",),
    ),
    "another-uv-in-one-job": _Plant(
        _CI,
        r"^(    env:\n)",
        '\\1      UV_VERSION: "0.13.17"\n',
        _uv_version_findings,
        ("`UV_VERSION`", "is set again", "job `checks`"),
    ),
    "another-uv-in-other-letters": _Plant(
        _CI,
        r"(?s)\A(.*^    env:\n)",
        '\\1      uv_version: "0.13.17"\n',
        _uv_version_findings,
        ("`uv_version`", "is set again", "job `portability`"),
    ),
    "another-uv-under-a-quoted-name": _Plant(
        _CI,
        r"^(    env:\n)",
        '\\1      "UV_VERSION": "0.13.17"\n',
        _uv_version_findings,
        (),
    ),
    "another-uv-in-the-inline-env-of-a-step": _Plant(
        _CI,
        r"^(      - name: Install uv\n)",
        "\\1        env: {UV_VERSION: latest}\n",
        _uv_version_findings,
        (),
    ),
    "a-builder-with-no-version": _Plant(
        _PYPROJECT,
        r'^(requires = \["hatchling)==[\d.]+',
        r"\1",
        _builder_findings,
        ("pyproject.toml", "`hatchling` names no one version"),
    ),
    "a-second-builder-with-no-one-version": _Plant(
        _PYPROJECT,
        r'^(requires = \["hatchling==[\d.]+")',
        r'\1, "hatch-vcs==0.5.0.*"',
        _builder_findings,
        ("`hatch-vcs==0.5.0.*` names no one version",),
    ),
    "a-uv-version-in-pyproject": _Plant(
        _PYPROJECT,
        r"^\[build-system\]$",
        '[tool.uv]\nrequired-version = "==0.14.0"\n\n[build-system]',
        _builder_findings,
        ("pyproject.toml", "`required-version`"),
    ),
    "a-gate-job-with-no-limit": _Plant(
        _CI,
        r"^    timeout-minutes: \d+\n",
        "",
        _limit_findings,
        ("has a limit of 0 minutes",),
    ),
    "a-gate-job-with-no-suite": _Plant(
        _CI,
        r"^(        run: uv run )pytest$",
        r"\1ruff check .",
        _limit_findings,
        ("job `checks` runs no pytest, so nothing was checked",),
    ),
    "a-suite-with-no-limit": _Plant(
        _CI,
        r"^        timeout-minutes: \d+\n(        run: uv run pytest\n)",
        r"\1",
        _limit_findings,
        ("its suite one of 0",),
    ),
    "a-suite-with-as-much-time-as-its-job": _Plant(
        _CI,
        r"(?s)^(    timeout-minutes: )\d+(\n.*?^        timeout-minutes: )(\d+)$",
        r"\g<1>\3\2\3",
        _limit_findings,
        ("give the job a limit and the suite a shorter one",),
    ),
    "a-limit-with-a-fraction": _Plant(
        _CI,
        r"^(    timeout-minutes: \d+)$",
        r"\1.5",
        _limit_findings,
        (),
    ),
    "the-cancel-condition-turned-round": _Plant(
        _CI,
        r"^(  cancel-in-progress: .*) == ",
        r"\1 != ",
        _concurrency_findings,
        ("goes on after a new push", "works out as one that cancels"),
    ),
    "every-run-cancels": _Plant(
        _CI,
        r"^(  cancel-in-progress: ).*$",
        r"\1true",
        _concurrency_findings,
        ("a run of `main` works out as one that cancels",),
    ),
    "one-group-for-main": _Plant(
        _CI,
        r"^(  group: ).*$",
        r"\1${{ github.workflow }}-${{ github.ref }}",
        _concurrency_findings,
        ("a run of `main` and the run of the next push to `main` share the group",),
    ),
    "one-group-for-a-branch-name": _Plant(
        _CI,
        r"^(  group: .*)github\.event\.pull_request\.number",
        r"\1github.head_ref",
        _concurrency_findings,
        ("newest push and a run of another pull request share the group",),
    ),
    "one-group-for-two-workflows": _Plant(
        _CI,
        r"^(  group: )\$\{\{ github\.workflow \}\}-",
        r"\1",
        _concurrency_findings,
        ("newest push and that push's run of another workflow share the group",),
    ),
    "a-group-for-each-run": _Plant(
        _CI,
        r"^(  group: ).*$",
        r"\1${{ github.workflow }}-${{ github.run_id }}",
        _concurrency_findings,
        ("goes on after a new push",),
    ),
    "a-group-of-one-job": _Plant(
        _CI,
        r"^(  checks:\n    runs-on: .*\n)",
        "\\1    concurrency: suite\n",
        _concurrency_findings,
        ("job `checks` has a `concurrency:` of its own",),
    ),
    "a-queue-in-the-group": _Plant(
        _CI, r"^(concurrency:\n)", "\\1  queue: max\n", _concurrency_findings, ()
    ),
    "no-concurrency": _Plant(
        _CI, r"^concurrency:\n(?:  .*\n)+", "", _concurrency_findings, ()
    ),
    "a-group-for-an-event-with-no-planted-run": _Plant(
        _CI,
        r"^(  pull_request:\n)",
        '\\1  schedule:\n    - cron: "17 4 * * 1"\n',
        _concurrency_findings,
        (),
    ),
    "a-condition-for-an-event-with-no-planted-run": _Plant(
        _CI,
        r"^(  pull_request:\n)",
        "\\1  workflow_dispatch:\n",
        _condition_findings,
        (),
    ),
    "a-step-that-starts-in-a-cancelled-run": _Plant(
        _CI,
        r"^(        if: \$\{\{ )!cancelled\(\)",
        r"\1always()",
        _condition_findings,
        ("in job `portability`", "is True", "once it is cancelled"),
    ),
    "a-step-left-out-after-a-failure": _Plant(
        _CI,
        r"^(        if: \$\{\{ )!cancelled\(\)",
        r"\1github.event_name != ''",
        _condition_findings,
        ("is False", "after a step has failed"),
    ),
    "a-step-left-out-for-an-event": _Plant(
        _CI,
        r"^(        if: \$\{\{ !cancelled\(\))",
        r"\1 && github.event_name == 'push'",
        _condition_findings,
        ("is False in the run of a pull request's newest push, while every step",),
    ),
    "a-condition-over-two-lines": _Plant(
        _CI,
        r"^(        if: \$\{\{ !cancelled\(\) \}\})$",
        r"\1\n          && github.event_name == 'push'",
        _condition_findings,
        (),
    ),
    "a-job-left-out-for-an-event": _Plant(
        _CI,
        r"^(  checks:\n)",
        "\\1    if: github.event_name == 'pull_request'\n",
        _condition_findings,
        ("in job `checks`", "is False in a run of `main`, while every step passes"),
    ),
    "a-clock-whose-own-change-is-untried": _Plant(
        _WEEKLY,
        r"^      - \.github/workflows/weekly\.yaml\n",
        "",
        _clock_findings,
        ("a change to `.github/workflows/weekly.yaml` lands untried",),
    ),
    "a-clock-whose-script-is-untried": _Plant(
        _WEEKLY,
        r"^      - tests/outside_pins\.py\n",
        "",
        _clock_findings,
        ("a change to `tests/outside_pins.py` lands untried",),
    ),
    "a-clock-with-no-pull-request": _Plant(
        _WEEKLY,
        r"^  pull_request:\n(?:    .*\n)+",
        "",
        _clock_findings,
        ("a change to `.github/workflows/weekly.yaml` lands untried",),
    ),
    "a-clock-with-its-script-taken-out-again": _Plant(
        _WEEKLY,
        r"^(      - tests/outside_pins\.py\n)",
        '\\1      - "!tests/**"\n',
        _clock_findings,
        (),
    ),
    "a-clock-for-one-branch-only": _Plant(
        _WEEKLY,
        r"^(  pull_request:\n)",
        "\\1    branches: [release]\n",
        _clock_findings,
        (),
    ),
    "a-clock-that-hides-a-failure": _Plant(
        _WEEKLY,
        r"^(    timeout-minutes: \d+\n)",
        r"\1    continue-on-error: true\n",
        _clock_findings,
        ("job `pins` carries `continue-on-error`",),
    ),
    "a-clock-step-that-hides-a-failure": _Plant(
        _WEEKLY,
        r"^(        run: python3 .*\n)",
        r"\1        continue-on-error: true\n",
        _clock_findings,
        ("job `pins` carries `continue-on-error`",),
    ),
    "a-clock-job-with-no-limit": _Plant(
        _WEEKLY,
        r"^    timeout-minutes: \d+\n",
        "",
        _clock_findings,
        ("job `pins` has no `timeout-minutes`, so a hang goes on",),
    ),
    "a-clock-job-with-a-limit-above-githubs": _Plant(
        _WEEKLY,
        r"^(    timeout-minutes: )\d+$",
        r"\g<1>361",
        _clock_findings,
        ("job `pins` has no `timeout-minutes`, so a hang goes on",),
    ),
    "a-clock-step-with-no-limit": _Plant(
        _WEEKLY,
        r"^        timeout-minutes: \d+\n(        run: python3 )",
        r"\1",
        _clock_findings,
        ("`python3 -B tests/outside_pins.py` of job `pins` has no `timeout-minutes`",),
    ),
    "a-clock-step-of-another-action-with-no-limit": _Plant(
        _WEEKLY,
        r"^(      - uses: actions/checkout@.*\n)        timeout-minutes: \d+\n",
        r"\1",
        _clock_findings,
        ("`actions/checkout@", "of job `pins` has no `timeout-minutes`"),
    ),
    "a-clock-step-with-as-much-time-as-its-job": _Plant(
        _WEEKLY,
        r"(?s)^(    timeout-minutes: )(\d+)(\n.*?^        timeout-minutes: )\d+$",
        r"\1\2\3\2",
        _clock_findings,
        ("the steps of job `pins` may take 15 minutes together and the job 10",),
    ),
    "a-clock-that-fills-the-gates-cache": _Plant(
        _WEEKLY,
        r"^        with:\n          enable-cache: false\n",
        "",
        _clock_findings,
        ("job `install` lets the set-up of uv keep a cache",),
    ),
    "a-clock-that-may-fill-the-gates-cache": _Plant(
        _WEEKLY,
        r"^(          enable-cache: )false$",
        r"\1auto",
        _clock_findings,
        ("job `install` lets the set-up of uv keep a cache",),
    ),
}

_WORKFLOW_CHECKS: dict[str, Callable[[str, str], list[str]]] = {
    "trigger": _trigger_findings,
    "permissions": _permission_findings,
    "pins": _pin_findings,
    "locked-sync": _sync_findings,
    "credentials": _credential_findings,
    "clock": _clock_findings,
}

# The rules of one file: another workflow may need other limits, or try the newest uv on purpose.
_LIVE_CHECKS: dict[str, tuple[Path, Callable[[str, str], list[str]]]] = {
    "uv-version": (_CI, _uv_version_findings),
    "builder": (_PYPROJECT, _builder_findings),
    "time-limits": (_CI, _limit_findings),
    "concurrency": (_CI, _concurrency_findings),
    "conditions": (_CI, _condition_findings),
}


@pytest.mark.parametrize("name", list(_WORKFLOW_CHECKS))
def test_the_live_workflows_pass_each_check(name: str) -> None:
    findings = [
        finding
        for where, text in _live_workflows()
        for finding in _WORKFLOW_CHECKS[name](where, text)
    ]
    assert not findings, "\n".join(findings)


@pytest.mark.parametrize("name", list(_LIVE_CHECKS))
def test_the_live_file_passes_its_own_check(name: str) -> None:
    surface, check = _LIVE_CHECKS[name]
    findings = check(_where(surface), surface.read_text(encoding="utf-8"))
    assert not findings, "\n".join(findings)


def test_the_reader_sees_pins_and_a_sync_in_the_live_workflows() -> None:
    """The floor under the pin and sync checks: over no `uses:` and no sync, both pass blind.

    The checks of a step's inputs find their steps another way: both ways find as many.
    """
    workflows = _live_workflows()
    pins = [uses for where, text in workflows for uses in _uses_values(text, where)]
    syncs = [cmd for where, text in workflows for cmd in _sync_commands(text, where)]
    assert pins, f"read no `uses:` in {len(workflows)} workflow file(s)"
    assert syncs, f"read no `uv sync` step in {len(workflows)} workflow file(s)"
    for action in (_CHECKOUT, _SETUP_UV):
        read = [_inputs_of(action, text, where) for where, text in workflows]
        pinned = [uses for uses in pins if _is_use_of(action, uses)]
        assert sum(map(len, read)) == len(pinned) > 0, (action, read, pinned)


def test_a_clock_that_each_pull_request_starts_names_no_path() -> None:
    """With no filter under `pull_request:` every change is tried, so the rule asks for none."""
    live = _WEEKLY.read_text(encoding="utf-8")
    planted, count = re.subn(
        r"(?m)^(  pull_request:\n)(?:    .*\n)+", r"\1", live, count=1
    )
    assert count == 1
    assert _clock_findings(_where(_WEEKLY), planted) == []


@pytest.mark.whole_surface  # every lock file that git holds, and every pack's hooks
def test_each_file_that_the_weekly_run_looks_at_starts_it() -> None:
    """Without its line under `paths:` a change to one lands untried, and no red line says so.

    The page of the bundled program sends whoever updates it to the job `pins` of that pull request.
    """
    where = _where(_WEEKLY)
    top = _mapping(_WEEKLY.read_text(encoding="utf-8").splitlines(), where)
    events = _mapping(_block(top, "on", where), where)
    asked = _mapping(_block(events, "pull_request", where), where)
    patterns = [
        re.escape(_value(line.strip().removeprefix("- ")))
        .replace(r"\*\*", ".*")
        .replace(r"\*", "[^/]*")
        for line in _block(asked, "paths", where)
    ]
    looked_at = [
        *locks(_REPO_ROOT),
        *(file for file in (_CORE / "vendor").rglob("*") if file.is_file()),
        *_REPO_ROOT.glob("plugins/*/hooks/*.json"),
        _CORE / ".mcp.json",
        _REPO_ROOT / ".claude-plugin" / "marketplace.json",
    ]
    assert len(looked_at) > 10, looked_at
    assert [
        _where(file)
        for file in looked_at
        if not any(re.fullmatch(pattern, _where(file)) for pattern in patterns)
    ] == []


def test_the_installed_copy_is_used_by_the_words_that_its_users_get() -> None:
    """The file search by the words of Core's server declaration, the hooks by the line that Core's page prints.

    With other words the job would try what nobody starts, and stay green when one of the two files breaks.
    """
    steps = _read_workflow(_WEEKLY.read_text(encoding="utf-8"), _where(_WEEKLY)).steps
    lines = [
        command.partition(" && ")
        for step in steps
        for command in step.commands
        if command.startswith("CLAUDE_PLUGIN_ROOT=")
    ]
    installed = '$(echo "$HOME"/.claude/plugins/cache/lemmi/lemmi-ai-kit-core/*)'
    assert {line[0] for line in lines} == {f"CLAUDE_PLUGIN_ROOT={installed}"}
    used = [shlex.split(line[2]) for line in lines]
    declared = json.loads((_CORE / ".mcp.json").read_text(encoding="utf-8"))
    server = declared["mcpServers"]["fff"]
    page = (_CORE / "README.md").read_text(encoding="utf-8")
    printed = re.findall(r"(?m)^ *(uv run .* hook-check)$", page)
    assert used == [
        *(shlex.split(line) for line in printed),
        [server["command"], *server["args"], "--version"],
    ]
    assert len(printed) == 1


def test_dependabot_moves_every_pinned_ecosystem() -> None:
    text = _DEPENDABOT.read_text(encoding="utf-8")
    findings = _ecosystem_findings(_where(_DEPENDABOT), text)
    assert not findings, "\n".join(findings)


@pytest.mark.parametrize("name", list(_PLANTS))
def test_each_planted_violation_fails_its_check(name: str) -> None:
    plant = _PLANTS[name]
    where = _where(plant.surface)
    live = plant.surface.read_text(encoding="utf-8")
    planted = _plant(live, plant)
    assert plant.check(where, live) == [], "the live file is the positive control"
    if not plant.expected:
        with pytest.raises(ValueError, match="cannot read"):
            plant.check(where, planted)
        return
    findings = plant.check(where, planted)
    assert findings, f"{plant.check.__name__} passed the plant {name}"
    for word in plant.expected:
        assert word in "\n".join(findings), (word, findings)


def test_the_docs_sample_workflow_pins_every_action() -> None:
    """Shape only: the sample's SHAs need not equal ci.yaml's, so a Dependabot bump fails nothing."""
    text = _SAMPLE_DOC.read_text(encoding="utf-8")
    findings = _docs_pin_findings(_where(_SAMPLE_DOC), text)
    assert not findings, "\n".join(findings)


def _scan_an_empty_folder(folder: Path) -> object:
    return _workflow_files(folder)


def _scan_a_document_with_no_yaml_sample(folder: Path) -> object:
    return _docs_pin_findings("planted.md", "```bash\n- uses: actions/x@v1\n```\n")


@pytest.mark.parametrize(
    "scan",
    [_scan_an_empty_folder, _scan_a_document_with_no_yaml_sample],
    ids=["no-workflow-file", "no-yaml-sample"],
)
def test_an_empty_scan_surface_fails_rather_than_passing(
    scan: Callable[[Path], object], tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="proves nothing"):
        scan(tmp_path)


def test_the_allowlist_admits_only_the_widening_it_names() -> None:
    where = _where(_CI)
    planted = _plant(_CI.read_text(encoding="utf-8"), _PLANTS["job-level-write-all"])
    named = {"checks": ("write-all", "a planted reason")}
    assert _permission_findings(where, planted, named) == []
    for other in (
        {"checks": ("contents: write", "a planted reason")},
        {"another-job": ("write-all", "a planted reason")},
    ):
        assert _permission_findings(where, planted, other) != [], other


def test_the_reader_reads_the_gates_test_planted_workflow() -> None:
    """A known-positive: block triggers, two jobs, a sequence at its key's indent, a pin comment kept."""
    workflow = _read_workflow(_PLANTED_WORKFLOW, "planted")
    assert workflow.triggers == ("pull_request",)
    assert workflow.permissions is None
    assert [step.uses for step in workflow.steps if step.uses] == [
        "actions/checkout@abc # pinned"
    ]
    assert len(workflow.steps) == 6


_ON = "on:\n  push:\n"
_JOB = "jobs:\n  j:\n    steps:\n      - run: x\n"


@pytest.mark.parametrize(
    "workflow",
    [
        f"on: push\n{_JOB}",
        f"on:\n  - push\n{_JOB}",
        f"{_ON}permissions: {{contents: read}}\n{_JOB}",
        f"{_ON}permissions:\n  contents:\n    nested: read\n{_JOB}",
        _ON,
        f'"on":\n  push:\n{_JOB}',
        f"{_ON}jobs:\n  j:\n    steps: [{{uses: evil/action@main}}]\n",
        f"{_ON}jobs:\n  j:\n    steps: &s\n      - uses: evil/action@main\n",
        f"{_ON}x-steps: &s\n  - uses: evil/action@main\njobs:\n  j:\n    steps: *s\n",
        f"{_ON}jobs:\n  j:\n    runs-on: ubuntu-latest\n",
        # A job that calls a reusable workflow and also carries steps: its `uses:` must
        # not excuse a `steps:` in a form the step reader skips.
        f"{_ON}jobs:\n  j:\n    uses: o/r/.github/workflows/w.yml@{'0' * 40} # v1\n"
        "    steps: [{uses: evil/action@main}]\n",
    ],
    ids=[
        "on-scalar",
        "on-sequence",
        "permissions-flow-mapping",
        "permissions-nested",
        "no-jobs",
        "quoted-key",
        "steps-flow-list",
        "steps-anchor",
        "steps-alias",
        "job-without-steps-or-uses",
        "uses-with-steps-flow-list",
    ],
)
def test_a_shape_the_policy_reader_cannot_read_fails_loudly(workflow: str) -> None:
    with pytest.raises(ValueError, match="cannot read"):
        _read_workflow(workflow, "planted")


@pytest.mark.parametrize(
    ("expression", "value"),
    [
        ("'' || 'b'", "b"),
        ("'a' && 'b'", "b"),
        ("'' && 'b'", ""),
        ("'a' || '' && ''", "a"),
        ("('a' || '') && ''", ""),
        ("'PUSH' == 'push' && 'b'", "b"),
        ("'a' != 'b' && 'it''s'", "it's"),
        ("!('a' != 'b')", False),
        ("!cancelled() && github.event_name", "pull_request"),
        ("github.event.pull_request.number || github.run_id", 41),
        ("github.event.pull_request && github.ref", "refs/pull/41/merge"),
    ],
)
def test_an_expression_is_worked_out_as_github_does(
    expression: str, value: str | int | bool
) -> None:
    names: dict[str, _Value] = {"github": _NEWER.github}
    assert _worked_out(expression, names, _status("success")) == value


def test_what_an_event_does_not_have_is_null_and_leaves_no_text() -> None:
    push: dict[str, _Value] = {"github": _MAIN.github}
    assert _worked_out("github.event.pull_request.number", push) is None
    assert _filled_in("a-${{ github.event.pull_request.number }}-b", push) == "a--b"


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "'a' 'b'",
        "('a'",
        "'' == '",
        "github.event.pull_request.number < 50",
        "github.event.pull_request.number == '41'",
        "contains(github.ref, 'main')",
        "github.event_nam || 'push'",
        "secrets.TOKEN",
        "github.event",
        "cancelled",
        "github.ref }} == ${{ github.head_ref",
    ],
)
def test_an_expression_the_reader_cannot_work_out_fails_loudly(expression: str) -> None:
    with pytest.raises(ValueError, match="cannot read the expression"):
        _worked_out(expression, {"github": _NEWER.github}, _status("success"))


def test_a_status_function_is_read_in_a_condition_only() -> None:
    """GitHub knows these functions in an `if:` alone, so a group that calls one is refused."""
    with pytest.raises(ValueError, match="cannot read the expression"):
        _filled_in("${{ cancelled() }}", {"github": _NEWER.github})


def test_a_job_that_calls_a_reusable_workflow_is_held_to_the_pin_shape() -> None:
    """No live job calls one, so no plant reaches this branch of the pin check."""
    call = "owner/repo/.github/workflows/shared.yml@v1"
    workflow = f"{_ON}jobs:\n  call:\n    uses: {call}\n"
    findings = _pin_findings("planted", workflow)
    assert len(findings) == 1 and f"`{call}`" in findings[0], findings


@pytest.mark.parametrize(("name", "found"), [("UV_VERSION", 1), ("X", 0)])
def test_a_job_may_set_again_what_no_set_up_step_reads(name: str, found: int) -> None:
    workflow = (
        f'{_ON}env:\n  UV_VERSION: "0.14.0"\n  X: "1"\n'
        f'jobs:\n  j:\n    env:\n      {name}: "0.13.17"\n    steps:\n'
        f"      - uses: {_SETUP_UV}@{'0' * 40} # v1\n"
        "        with:\n          version: ${{ env.UV_VERSION }}\n"
    )
    findings = _uv_version_findings("planted", workflow)
    assert len(findings) == found, findings


@pytest.mark.parametrize(("minutes", "found"), [(360, 0), (361, 1)])
def test_a_job_limit_is_no_longer_than_githubs_own(minutes: int, found: int) -> None:
    live = _CI.read_text(encoding="utf-8")
    planted = re.sub(r"(?m)^(    timeout-minutes: )\d+$", rf"\g<1>{minutes}", live)
    findings = _limit_findings(_where(_CI), planted)
    assert len(findings) == found, findings


def test_a_uv_toml_names_no_version_of_uv(tmp_path: Path) -> None:
    """uv reads a `uv.toml` in place of `[tool.uv]`, so the rule of pyproject.toml holds there."""
    planted = tmp_path / "uv.toml"
    planted.write_text('required-version = "==0.14.0"\n', encoding="utf-8")
    assert "`required-version`" in "\n".join(_uv_toml_findings(planted))
    assert _uv_toml_findings(_PYPROJECT.with_name("uv.toml")) == []


def test_the_report_cells_test_the_python_they_name() -> None:
    findings = _python_findings(_where(_CI), _CI.read_text(encoding="utf-8"))
    assert not findings, "\n".join(findings)


# Each way a cell can lose its Python, planted in the live ci.yaml: (pattern, replacement,
# words the findings hold). Unlike `_PLANTS`, a pattern is replaced everywhere it matches,
# at least once, so that renaming every cell's `python` key is one plant.
_PORTABILITY = r"(?s)^(  portability:\n.*?"
_PYTHON_PLANTS: dict[str, tuple[str, str, str]] = {
    "run-without-python": (
        r"^(\s+run: uv run --locked) --python \$\{\{ matrix\.python \}\}( pytest -v .*)$",
        r"\1\2",
        "`uv run --locked pytest -v ",
    ),
    "sync-without-python": (
        r"^(\s+run: uv sync --dev --locked) --python \$\{\{ matrix\.python \}\}$",
        r"\1",
        "`uv sync --dev --locked`",
    ),
    "python-after-the-program": (
        r"^(\s+run: uv run --locked) (--python \$\{\{ matrix\.python \}\}) (pytest) -v .*$",
        r"\1 \3 \2",
        "pytest --python",
    ),
    "a-literal-python": (
        r"(run: uv run --locked --python )\$\{\{ matrix\.python \}\}",
        r"\g<1>3.11",
        "--python 3.11 pytest",
    ),
    "uv-python-in-the-env": (
        _PORTABILITY + r"^    env:\n)",
        '\\1      UV_PYTHON: "3.15"\n',
        "`UV_PYTHON`",
    ),
    "python-version-on-the-uv-action": (
        _PORTABILITY + r"^          enable-cache: true\n)",
        "\\1          python-version: ${{ matrix.python }}\n",
        "`python-version`",
    ),
    "no-python-key-in-any-matrix": (
        r"^(\s+)python:( .*)$",
        r"\1version:\2",
        "no job names its Python in a matrix, so nothing was checked",
    ),
    # Every `uv run` of the job goes, the suite's and the trap test's own step's.
    "no-uv-run-in-the-job": (
        r"^(\s+run:) uv run --locked --python \$\{\{ matrix\.python \}\} (pytest.*)$",
        r"\1 \2",
        "runs no `uv run`, so nothing was checked",
    ),
    "uv-pip-in-the-job": (
        r"^(\s+run:) uv sync --dev --locked (--python \$\{\{ matrix\.python \}\})$",
        r"\1 uv pip install \2 --requirement pyproject.toml",
        "runs `uv pip install --python",
    ),
    "a-word-before-uv-run": (
        r"^(\s+run:) (uv run --locked --python \$\{\{ matrix\.python \}\} pytest -v .*)$",
        r"\1 cd . && \2",
        "runs `cd . && uv run",
    ),
    "a-suffix-on-the-matrix-value": (
        r"(run: uv run --locked --python \$\{\{ matrix\.python \}\})( pytest -v )",
        r"\1t\2",
        "}}t pytest -v ",
    ),
    "a-cell-without-python": (
        r"^(\s+- os: macos-latest\n)\s+python: .*\n",
        r"\1",
        "not in its cell (os: macos-latest)",
    ),
}


@pytest.mark.parametrize("name", list(_PYTHON_PLANTS))
def test_a_cell_that_would_test_another_python_is_named(name: str) -> None:
    pattern, replacement, named = _PYTHON_PLANTS[name]
    where = _where(_CI)
    live = _CI.read_text(encoding="utf-8")
    planted, count = re.subn(pattern, replacement, live, flags=re.MULTILINE)
    assert count >= 1, (
        f"the plant {name} matched nothing: rebuild it from the live text"
    )
    assert _python_findings(where, live) == [], "the live file is the positive control"
    findings = _python_findings(where, planted)
    assert any(named in finding for finding in findings), (named, findings)


def _pinned() -> str:
    return _PINNED_PYTHON.read_text(encoding="utf-8").strip()


def test_the_report_job_reports_and_each_cell_changes_one_thing() -> None:
    live = _CI.read_text(encoding="utf-8")
    findings = _report_job_findings(_where(_CI), live, _pinned())
    assert not findings, "\n".join(findings)


def test_a_pin_the_cells_do_not_follow_is_named() -> None:
    """`.python-version` moved alone: every cell off the gate's system then changes two things."""
    live = _CI.read_text(encoding="utf-8")
    findings = _report_job_findings(_where(_CI), live, "3.10")
    assert findings, "a pin no cell follows passed"
    assert all("changes its system and its Python" in f for f in findings), findings


# Each way the report job could gate, hide a failure or blur a cell's cause, planted in the
# live ci.yaml as `_PYTHON_PLANTS` are: (pattern, replacement, words the findings hold, or
# "" when the check must raise "cannot read").
_REPORT_PLANTS: dict[str, tuple[str, str, str]] = {
    "flag-moved-to-the-suite-step": (
        _PORTABILITY
        + r")^    continue-on-error: true\n(.*?^        timeout-minutes: 180\n)",
        "\\1\\2        continue-on-error: true\n",
        "does not carry `continue-on-error: true` itself",
    ),
    "flag-also-on-the-suite-step": (
        r"^(        timeout-minutes: 180\n)",
        "\\1        continue-on-error: true\n",
        "a step of job `portability` carries `continue-on-error`",
    ),
    "a-cell-changes-system-and-python": (
        r'(- os: macos-latest\n\s+python: )"[^"]*"',
        r'\1"3.10"',
        "changes its system and its Python",
    ),
    "a-cell-changes-nothing": (
        r"(- os: )windows-latest$",
        r"\1ubuntu-latest",
        "changes nothing",
    ),
    "no-report-job": (
        r"^  portability:$",
        "  report:",
        "no job `portability`, so nothing was checked",
    ),
    "runs-on-an-expression": (
        _PORTABILITY + r"^    runs-on: )\$\{\{ matrix\.os \}\}$",
        "\\1${{ fromJSON(matrix.os) }}",
        "",
    ),
}


@pytest.mark.parametrize("name", list(_REPORT_PLANTS))
def test_a_report_job_that_could_gate_or_blur_a_cell_is_named(name: str) -> None:
    pattern, replacement, named = _REPORT_PLANTS[name]
    where = _where(_CI)
    live = _CI.read_text(encoding="utf-8")
    planted, count = re.subn(pattern, replacement, live, flags=re.MULTILINE)
    assert count >= 1, (
        f"the plant {name} matched nothing: rebuild it from the live text"
    )
    pinned = _pinned()
    assert _report_job_findings(where, live, pinned) == [], (
        "the live file is the positive control"
    )
    if not named:
        with pytest.raises(ValueError, match="cannot read"):
            _report_job_findings(where, planted, pinned)
        return
    findings = _report_job_findings(where, planted, pinned)
    assert any(named in finding for finding in findings), (named, findings)


def test_the_newest_python_is_a_gate() -> None:
    live = _CI.read_text(encoding="utf-8")
    findings = _newest_python_findings(_where(_CI), live, _pinned())
    assert not findings, "\n".join(findings)


# Each way the gate on the newest Python could stop gating, planted in the live ci.yaml as
# `_PYTHON_PLANTS` are: (pattern, replacement, words the findings hold).
_NEWEST = r"(?s)^(  newest-python:\n(?:(?!^  \S).)*?"
_NEWEST_PLANTS: dict[str, tuple[str, str, str]] = {
    "flag-on-the-job": (
        _NEWEST + r"^    runs-on: [^\n]*\n)",
        "\\1    continue-on-error: true\n",
        "carries `continue-on-error`",
    ),
    "flag-on-the-suite-step": (
        _NEWEST + r"^      - name: Tests \(pytest\)\n)",
        "\\1        continue-on-error: true\n",
        "carries `continue-on-error`",
    ),
    "a-condition-on-the-job": (
        _NEWEST + r"^    runs-on: [^\n]*\n)",
        "\\1    if: ${{ github.event_name == 'push' }}\n",
        "carries `if`",
    ),
    "a-condition-on-the-suite-step": (
        _NEWEST + r"^      - name: Tests \(pytest\)\n)",
        "\\1        if: ${{ github.event_name == 'push' }}\n",
        "carries `if`",
    ),
    "no-job": (
        r"^  newest-python:$",
        "  another-job:",
        "no job `newest-python`, so nothing was checked",
    ),
    "another-system": (
        _NEWEST + r"^    runs-on: )[^\n]*",
        r"\1macos-latest",
        "runs on `macos-latest`",
    ),
    "a-bare-uv-run": (
        r"^(\s+run: uv run --locked) --python \d+\.\d+( pytest)$",
        r"\1\2",
        "`uv run --locked pytest`, which names no Python",
    ),
    "no-uv-run": (
        r"^(\s+run:) uv run --locked --python \d+\.\d+ (pytest)$",
        r"\1 \2",
        "runs no `uv run`, so nothing was checked",
    ),
    "the-gates-python": (
        r"(--python )\d+\.\d+",
        rf"\g<1>{_pinned()}",
        f"names Python {_pinned()}, where one Python other than",
    ),
    "two-pythons": (
        r"^(\s+run: uv sync --dev --locked --python )\d+\.\d+$",
        r"\g<1>3.14",
        "names Python 3.14, ",
    ),
}


@pytest.mark.parametrize("name", list(_NEWEST_PLANTS))
def test_a_newest_python_job_that_stops_gating_is_named(name: str) -> None:
    pattern, replacement, named = _NEWEST_PLANTS[name]
    where = _where(_CI)
    live = _CI.read_text(encoding="utf-8")
    planted, count = re.subn(pattern, replacement, live, flags=re.MULTILINE)
    assert count >= 1, (
        f"the plant {name} matched nothing: rebuild it from the live text"
    )
    pinned = _pinned()
    assert _newest_python_findings(where, live, pinned) == [], (
        "the live file is the positive control"
    )
    findings = _newest_python_findings(where, planted, pinned)
    assert any(named in finding for finding in findings), (named, findings)
