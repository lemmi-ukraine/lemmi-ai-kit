"""The generated triage table: the copied columns of Phase 3 come from the store, the decisions join on them.

A drain's triage table has one row per intake entry. Its columns that merely copy the store (the
entry's file, heading line and key, the date, the age, the entry's `Home:` and `Verify-at:` fields,
whether the entry is in a commit, how many `Repeats` records point at it) were typed by hand, and a
table of a hundred rows hides a row dropped or repeated. `scripts/buffer_table.py` of
`learning-consolidator` generates those columns from the store (the legacy buffer, then every
top-level `*.md` of `.ai/learnings/` but `README.md`, sorted by path) and joins the typed decisions
on the key `<relative path>: <title>`, which adding or removing another lesson cannot shift, so "one
row per entry" is a set difference the run reports. The reference also holds one sentence: the plan
states how many entries are not yet in a commit.

What each group asserts:

* The script, run as a subprocess from a COPY in a throwaway repository, as the harness runs it:
  one row per entry with the generated columns; the rows equal what `lint learnings
  --list-entries` prints for the same file (two instruments); `committed` for a new entry, an edit,
  a staged entry, a buffer never committed and a directory that is no repository; CRLF, a byte-order
  mark, a missing final newline and the Unicode line separators that `str.splitlines` would count;
  a fenced heading, a heading without `[` and a fence that never closes; cells with a pipe; the
  join, with a missing, an extra, a duplicate and a stale row, and a key typed with the pipe the
  table escapes; a decisions file the run cannot use, the old line-number form among them; input
  it cannot read; and that the run only reads. Nothing imports the script from its place in the
  plugin tree: an import would write bytecode into the payload, and `publish-check` refuses a
  payload that holds any.
* The store, on the spec's mixed store S10 (the legacy buffer and three store files, beside a
  `README.md` and a `notes.txt` that no reader counts): the rows in the store's order and their
  keys, a key that stays put while another lesson is added and one removed, the join on the key,
  the old key form refused, a fence that never closes in one file, the repeats column, a record
  and a decisions row that copy the dated heading, a duplicate key, one title in two files,
  `committed` and `age` judged per file, that a run over the store only reads, and a store it
  cannot read.
* Three drift guards for what the script copies from elsewhere: its action list against the table
  of Phase 2's Step 3, its fence mask against the lint's, its buffer path against the lint's.
* The wording: the reference's section, the count sentence beside the entry count (its own test),
  the pointer in SKILL.md and its cap, and the printed commands, parsed by the script's own parser
  and never naming a store file. Each check is a function over a string, so
  `test_every_check_sees_its_planted_positive` fires it at the old text and at half-edits, and
  `test_each_phrase_deleted_in_turn_is_reported` deletes every phrase of the shipped text in turn.

Every non-ASCII character in a fixture is built from `chr()`.

THE SURFACE, in numbers the tests assert: 3 files (the script, the reference, SKILL.md), 10
generated columns plus 3 decision columns, 8 committed scenarios, 8 actions, 11 shapes of an
unusable decision row, 3 set-difference classes, 6 shapes of a store the run cannot read and 2
printed commands.
"""

import argparse
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest
from script_form import FORM

from lemmi_ai_kit import checks

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SKILL_DIR = _REPO_ROOT / "plugins" / "learning" / "skills" / "learning-consolidator"
_SKILL = _SKILL_DIR / "SKILL.md"
_REFERENCE = _SKILL_DIR / "references" / "consolidation-actions.md"
_SCRIPT = _SKILL_DIR / "scripts" / "buffer_table.py"
_GUARD = _REPO_ROOT / "plugins" / "core" / "hooks" / "gate_learnings_drain.py"
_SURFACE: tuple[Path, ...] = (_SCRIPT, _REFERENCE, _SKILL)

_SKILL_NAME = "learning-consolidator SKILL.md"
_REFERENCE_NAME = "learning-consolidator references/consolidation-actions.md"

# The skill audit's cap: it passes a SKILL.md of this many lines as `wc -l` counts them.
_LINE_CAP = checks.MAX_SKILL_LINES
_TIMEOUT_SECONDS = 120

_HEADING = re.compile(r"^(#{1,6})\s+\S")
_SECTION_HEADING = "## Generated Triage Table (Phase 3)"
_PHASE_3_HEADING = "### Phase 3: Consolidation Plan"
_STEP_3_HEADING = "#### Step 3: Promotion Classification"
_POINTER_LEAD = "Before making any changes, present a consolidation plan to the user"

_GENERATED = [
    "key",
    "path",
    "line",
    "date",
    "age",
    "home",
    "anchor",
    "committed",
    "repeats",
    "title",
]
_DECIDED = ["action", "target", "rationale"]
_BUFFER = ".ai/learnings.md"
_STORE = ".ai/learnings"

# --- slicers over a string -----------------------------------------------------------------


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _view(text: str) -> str:
    """The text with every run of whitespace as one space and bold markers dropped."""
    return " ".join(text.split()).replace("**", "")


def _is_fence(line: str) -> bool:
    return line.lstrip().startswith("```")


def _section(text: str, heading: str, where: str) -> str:
    """The text under the first heading line that starts with `heading`.

    It runs to the next heading of the same or a higher level. A `#` line inside a fenced block
    is a comment of the code it holds, not a heading. A missing heading fails with the heading
    named, so a renamed section is a loud failure and never an empty match.
    """
    in_fence = False
    level = 0
    started = False
    found: list[str] = []
    for line in text.split("\n"):
        fence = _is_fence(line)
        match = None if in_fence or fence else _HEADING.match(line)
        if not started:
            if match is not None and line.startswith(heading):
                started = True
                level = len(match.group(1))
                found.append(line)
        elif match is not None and len(match.group(1)) <= level:
            break
        else:
            found.append(line)
        if fence:
            in_fence = not in_fence
    if not started:
        raise AssertionError(f"{where}: no heading starting {heading!r}")
    return "\n".join(found)


def _headings(text: str) -> list[str]:
    """Every heading line outside a fenced block, in order."""
    in_fence = False
    found: list[str] = []
    for line in text.split("\n"):
        if _is_fence(line):
            in_fence = not in_fence
        elif not in_fence and _HEADING.match(line):
            found.append(line)
    return found


def _slug(heading: str) -> str:
    """The anchor a renderer gives a heading: lower case, punctuation dropped, spaces as hyphens."""
    lowered = heading.lstrip("#").strip().lower()
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", lowered))


def _missing(view: str, facts: dict[str, str]) -> list[str]:
    """The names of the facts whose pattern is not found in `view`."""
    return [
        name
        for name, pattern in facts.items()
        if not re.search(pattern, view, re.IGNORECASE)
    ]


def _deleted(view: str, pattern: str) -> str:
    """`view` with the first match of `pattern` cut out; a pattern that matches nothing fails."""
    match = re.search(pattern, view, re.IGNORECASE)
    assert match is not None, (
        f"the pattern matches nothing, so it cannot be cut: {pattern}"
    )
    return view[: match.start()] + view[match.end() :]


def _reported(name: str, check: Callable[[str], list[str]], text: str) -> list[str]:
    """The problems of one check, a missing heading included, each led by `name`."""
    try:
        return [f"{name}: {problem}" for problem in check(text)]
    except AssertionError as error:
        return [f"{name}: {error}"]


# --- the fixtures: a buffer, a throwaway repository and a copy of the script ----------------


def _entry(
    day: str, title: str, *, home: str | None = None, anchor: str | None = None
) -> str:
    lines = [
        f"### [{day}] {title}",
        "- **Context**: where it came from",
        "- **Finding**: what was found",
        "- **Impact**: what to do",
    ]
    if home is not None:
        lines.append(f"- **Home**: {home}")
    if anchor is not None:
        lines.append(f"- **Verify-at**: {anchor}")
    return "\n".join(lines) + "\n\n"


_HEADER = "# Project Learnings\n\nA lean intake buffer.\n\n## Common Pitfalls\n\n"
_THREE = (
    _entry("2026-01-01", "First title", home="agents-rule", anchor="src/a.py::f"),
    _entry("2026-01-11", "Second title"),
    _entry("2026-01-21", "Third title", home="skill:example"),
)
_ALL = _HEADER + "".join(_THREE)
_NEW = _entry("2026-01-30", "A new entry")
_UNDATED = "### Undated title\n- **Finding**: no date in the heading\n\n"
# An entry, its heading opening with `[`, whose title holds no date: a row with no date or age.
_NOT_DATED = "### [undated] Not dated\n- **Finding**: no date in the title\n\n"


def _heading_lines(text: str) -> list[int]:
    """The 1-based line of every `### ` heading, split on the newline alone (git's lines)."""
    return [
        number
        for number, line in enumerate(text.split("\n"), start=1)
        if line.startswith("### ")
    ]


@dataclass(frozen=True)
class _Project:
    root: Path
    buffer: Path
    script: Path
    cwd: Path


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert done.returncode == 0, f"git {' '.join(args)} failed: {done.stderr}"
    return done.stdout


def _project(
    parent: Path,
    *,
    repo: bool = True,
    committed: str | None = None,
    working: str | None = None,
    stage: bool = False,
    other_commit: bool = False,
) -> _Project:
    """A project with `.ai/` and a COPY of the script outside it, both under `parent`.

    `committed` is written and committed, then `working` replaces it uncommitted (staged when
    `stage`). A `committed` of None leaves the buffer untracked; `other_commit` gives the
    repository a commit that does not hold the buffer. Text is written as given, byte for byte.
    """
    root = parent / "project"
    (root / ".ai").mkdir(parents=True)
    tool = parent / "tool"
    tool.mkdir()
    script = tool / "buffer_table.py"
    shutil.copyfile(_SCRIPT, script)
    buffer = root / ".ai" / "learnings.md"
    if repo:
        _git(root, "init", "-q")
        _git(root, "config", "user.name", "fixture")
        _git(root, "config", "user.email", "fixture@example.invalid")
        _git(root, "config", "core.autocrlf", "false")
    if other_commit:
        (root / "README.md").write_text("a readme\n", encoding="utf-8")
        _git(root, "add", "--", "README.md")
        _git(root, "commit", "-q", "-m", "a commit without the buffer")
    if committed is not None:
        buffer.write_bytes(committed.encode("utf-8"))
        if repo:
            _git(root, "add", "--", ".ai/learnings.md")
            _git(root, "commit", "-q", "-m", "the buffer")
    if working is not None:
        buffer.write_bytes(working.encode("utf-8"))
        if repo and stage:
            _git(root, "add", "--", ".ai/learnings.md")
    return _Project(root=root, buffer=buffer, script=script, cwd=parent)


def _run(
    project: _Project,
    *args: str,
    with_project: bool = True,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the copied script as a subprocess, by default from another working directory.

    Git is told not to look above the parent folder, so a temporary folder that happens to sit
    inside some checkout cannot turn "no repository" into an answer about that checkout.
    """
    argv = [sys.executable, "-B", str(project.script)]
    if with_project:
        argv += ["--project", str(project.root)]
    return subprocess.run(
        [*argv, *args],
        cwd=cwd or project.cwd,
        env={**os.environ, "GIT_CEILING_DIRECTORIES": str(project.cwd)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )


def _today(project: _Project, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(project, "--today", "2026-01-31", *args)


def _output(done: subprocess.CompletedProcess[str]) -> str:
    return done.stdout + done.stderr


_CELL = re.compile(r"(?<!\\)\|")


def _table(stdout: str) -> tuple[list[str], list[dict[str, str]]]:
    """The printed table: its header cells and one dict per row, an escaped pipe read back."""
    rows = [line for line in stdout.split("\n") if line.startswith("|")]
    assert len(rows) >= 2, f"no table in the output:\n{stdout}"
    header = [cell.strip() for cell in _CELL.split(rows[0])[1:-1]]
    body: list[dict[str, str]] = []
    for row in rows[2:]:
        cells = [cell.strip().replace("\\|", "|") for cell in _CELL.split(row)[1:-1]]
        assert len(cells) == len(header), f"a row with {len(cells)} cells: {row}"
        body.append(dict(zip(header, cells, strict=True)))
    return header, body


def _rows(done: subprocess.CompletedProcess[str]) -> list[dict[str, str]]:
    return _table(done.stdout)[1]


def _inventory_pairs(path: Path) -> list[tuple[int, str]]:
    """What `lint learnings --list-entries` prints for the file: its `line<TAB>title` rows."""
    lines = checks.inventory(checks.read_text(path), _BUFFER)
    start = lines.index("--- ENTRIES ---") + 1
    pairs: list[tuple[int, str]] = []
    for line in lines[start:]:
        number, title = line.split("\t", 1)
        pairs.append((int(number), title))
    return pairs


def _decisions(path: Path, rows: Sequence[dict[str, object] | str]) -> Path:
    """A decisions file: one JSON object per line, or a raw string written as it is."""
    lines = [row if isinstance(row, str) else json.dumps(row) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _key(path: str, heading: str) -> str:
    """The key of an entry: its file, then its heading's text after `### ` and the title's date."""
    title = re.sub(r"^\[\d{4}-\d{2}-\d{2}\]\s*", "", heading.removeprefix("### "))
    return f"{path}: {title}"


def _keys_of(text: str, path: str = _BUFFER) -> list[str]:
    """The key of every `### [` heading of `text`, a file at `path` that holds no fence."""
    return [_key(path, line) for line in text.split("\n") if line.startswith("### [")]


def _decisions_for(
    text: str, *, skip: int | None = None, path: str = _BUFFER
) -> list[dict[str, object]]:
    """One typed decision per entry of `text`, none for the entry at index `skip`."""
    return _decisions_for_keys(_keys_of(text, path), skip=skip)


def _decisions_for_keys(
    keys: Sequence[str], *, skip: int | None = None
) -> list[dict[str, object]]:
    """One typed decision per key, none for the key at index `skip`."""
    actions = ["ARCHIVE", "KEEP", "PROMOTE_TO_RULE"]
    rows: list[dict[str, object]] = []
    for index, key in enumerate(keys):
        if index == skip:
            continue
        row: dict[str, object] = {"key": key, "action": actions[index % 3]}
        if actions[index % 3] == "PROMOTE_TO_RULE":
            row["target"] = "AGENTS.md"
            row["rationale"] = "universal | applies everywhere"
        rows.append(row)
    return rows


def _load(script: Path, name: str = "buffer_table_under_test") -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def script_module(tmp_path_factory: pytest.TempPathFactory) -> ModuleType:
    """The script loaded from a copy, so no bytecode lands in the plugin tree."""
    target = tmp_path_factory.mktemp("buffer-table-module") / "buffer_table.py"
    shutil.copyfile(_SCRIPT, target)
    return _load(target)


# --- the script: the columns ---------------------------------------------------------------


def test_the_script_ships_in_the_skills_scripts_folder() -> None:
    assert _SCRIPT.is_file(), f"{_SCRIPT} is not a file"
    assert _SCRIPT.parent == _SKILL_DIR / "scripts"
    assert (_SKILL_DIR / "scripts" / "drain_audit.py").is_file(), "the neighbour moved"


def test_one_row_per_entry_with_the_generated_columns(tmp_path: Path) -> None:
    text = _ALL + _NOT_DATED
    done = _today(_project(tmp_path, committed=text))
    assert done.returncode == 0, _output(done)
    header, rows = _table(done.stdout)
    assert header == _GENERATED
    lines = _heading_lines(text)
    assert len(lines) == 4
    common = {"path": _BUFFER, "committed": "yes", "repeats": "0"}
    assert rows == [
        {
            **common,
            "key": f"{_BUFFER}: First title",
            "line": str(lines[0]),
            "date": "2026-01-01",
            "age": "30",
            "home": "agents-rule",
            "anchor": "src/a.py::f",
            "title": "[2026-01-01] First title",
        },
        {
            **common,
            "key": f"{_BUFFER}: Second title",
            "line": str(lines[1]),
            "date": "2026-01-11",
            "age": "20",
            "home": "-",
            "anchor": "-",
            "title": "[2026-01-11] Second title",
        },
        {
            **common,
            "key": f"{_BUFFER}: Third title",
            "line": str(lines[2]),
            "date": "2026-01-21",
            "age": "10",
            "home": "skill:example",
            "anchor": "-",
            "title": "[2026-01-21] Third title",
        },
        {
            **common,
            "key": f"{_BUFFER}: [undated] Not dated",
            "line": str(lines[3]),
            "date": "-",
            "age": "-",
            "home": "-",
            "anchor": "-",
            "title": "[undated] Not dated",
        },
    ]
    assert "entries: 4" in done.stdout
    assert "committed: 4 yes, 0 no, 0 unknown" in done.stdout
    assert "today: 2026-01-31 (from --today)" in done.stdout


def test_the_rows_equal_what_list_entries_prints(tmp_path: Path) -> None:
    """Two instruments, one file: the table's (line, title) pairs are the inventory's. The
    undated `### ` heading is no entry (an entry is a `### [` heading outside a fence, the spec's
    G-5), so neither lists it."""
    project = _project(tmp_path, committed=_ALL + _UNDATED)
    done = _today(project)
    assert done.returncode == 0, _output(done)
    pairs = [(int(row["line"]), row["title"]) for row in _rows(done)]
    assert pairs == _inventory_pairs(project.buffer)
    assert len(pairs) == 3


@pytest.mark.parametrize(
    ("source", "expect"),
    [
        ("2026-01-01", "30"),
        ("2025-12-31", "31"),
        ("2026-01-31", "0"),
        ("2026-02-01", "-1"),
        ("2026-13-45", "-"),
    ],
)
def test_age_counts_days_from_today_and_an_impossible_date_reads_as_none(
    tmp_path: Path, source: str, expect: str
) -> None:
    done = _today(_project(tmp_path, committed=_HEADER + _entry(source, "Dated")))
    assert done.returncode == 0, _output(done)
    (row,) = _rows(done)
    assert row["age"] == expect
    assert row["date"] == (source if expect != "-" else "-")


def test_today_defaults_to_the_machine_day_and_a_bad_value_is_refused(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, committed=_HEADER + _entry("2026-01-01", "Dated"))
    before = date.today()
    done = _run(project)
    after = date.today()
    assert done.returncode == 0, _output(done)
    (row,) = _rows(done)
    day = date(2026, 1, 1)
    assert int(row["age"]) in {(before - day).days, (after - day).days}
    assert "(from the machine clock)" in done.stdout
    bad = _run(project, "--today", "2026-02-30")
    assert bad.returncode == 2, _output(bad)
    assert "Traceback" not in bad.stderr, bad.stderr


def test_both_bullet_spellings_are_read_the_first_value_wins_and_a_pipe_is_escaped(
    tmp_path: Path,
) -> None:
    text = (
        _HEADER
        + "### [2026-01-01] Spellings\n"
        + "- **Home:** first-home\n"
        + "- **Home**: second-home\n"
        + "- **Verify-at:** a|b\n\n"
        + "### [2026-01-02] Pipe | in the title\n- **Home**: x|y\n\n"
    )
    done = _today(_project(tmp_path, committed=text))
    assert done.returncode == 0, _output(done)
    rows = _rows(done)
    assert rows[0]["home"] == "first-home"
    assert rows[0]["anchor"] == "a|b"
    assert rows[1]["title"] == "[2026-01-02] Pipe | in the title"
    assert rows[1]["home"] == "x|y"
    assert "a\\|b" in done.stdout, (
        "a pipe in a cell must be escaped in the markdown table"
    )


@pytest.mark.parametrize("shape", ["lf", "crlf", "bom", "no-final-newline"])
def test_the_same_rows_whatever_the_encoding_shape_of_the_buffer(
    tmp_path: Path, shape: str
) -> None:
    """The buffer opens on an entry heading at line 1, where a byte-order mark would hide it."""
    text = "".join(_THREE)
    expected = _rows(_today(_project(tmp_path / "expected", committed=text)))
    assert [row["line"] for row in expected] == [str(n) for n in _heading_lines(text)]
    assert expected[0]["line"] == "1"
    written = {
        "lf": text,
        "crlf": text.replace("\n", "\r\n"),
        "bom": chr(0xFEFF) + text,
        "no-final-newline": text.rstrip("\n"),
    }[shape]
    done = _today(_project(tmp_path / shape, committed=written))
    assert done.returncode == 0, _output(done)
    assert _rows(done) == expected
    assert "\r" not in done.stdout


def test_unicode_line_separators_do_not_shift_a_later_line(tmp_path: Path) -> None:
    """`str.splitlines` also breaks on these, so a later entry would sit three lines early."""
    separators = chr(0x0C) + chr(0x2028) + chr(0x85)
    first = _entry("2026-01-01", "First").replace(
        "where it came from", f"where it{separators}came from"
    )
    text = _HEADER + first + _entry("2026-01-02", "Second")
    assert len(text.splitlines()) == text.count("\n") + len(separators), (
        "no separator planted"
    )
    project = _project(tmp_path, committed=text)
    done = _today(project)
    assert done.returncode == 0, _output(done)
    lines = [int(row["line"]) for row in _rows(done)]
    assert lines == _heading_lines(text)
    assert lines == [number for number, _ in _inventory_pairs(project.buffer)]


def test_the_run_only_reads(tmp_path: Path) -> None:
    """No commit, no copy, no write: the buffer, the status and the log are what they were."""
    project = _project(tmp_path, committed=_ALL, working=_ALL + _NEW)
    path = _decisions(tmp_path / "decisions.jsonl", _decisions_for(_ALL + _NEW))
    before = (
        project.buffer.read_bytes(),
        _git(project.root, "status", "--porcelain"),
        _git(project.root, "log", "--format=%H"),
        sorted(p.name for p in project.root.rglob("*") if ".git" not in p.parts),
    )
    for extra in ([], ["--decisions", str(path)]):
        done = _today(project, *extra)
        assert done.returncode == 0, _output(done)
    after = (
        project.buffer.read_bytes(),
        _git(project.root, "status", "--porcelain"),
        _git(project.root, "log", "--format=%H"),
        sorted(p.name for p in project.root.rglob("*") if ".git" not in p.parts),
    )
    assert after == before
    assert "learnings.md" in before[1], "the fixture holds no uncommitted change"


# --- the script: committed, from git blame -------------------------------------------------


@dataclass(frozen=True)
class _Scenario:
    states: list[str]
    exit_code: int
    committed: str | None
    working: str | None = None
    repo: bool = True
    stage: bool = False
    other_commit: bool = False


_SCENARIOS: dict[str, _Scenario] = {
    "committed and clean": _Scenario(["yes"] * 3, 0, committed=_ALL),
    "an appended entry is not committed": _Scenario(
        ["yes", "yes", "yes", "no"], 0, committed=_ALL, working=_ALL + _NEW
    ),
    "the blank line before a new entry does not flip the entry above it": _Scenario(
        ["yes", "yes", "yes", "no"],
        0,
        committed=_ALL.rstrip("\n") + "\n",
        working=_ALL.rstrip("\n") + "\n\n" + _NEW,
    ),
    "an edit to a committed entry makes that entry not committed": _Scenario(
        ["yes", "no", "yes"],
        0,
        committed=_ALL,
        working=_ALL.replace(
            "### [2026-01-11] Second title\n- **Context**: where it came from",
            "### [2026-01-11] Second title\n- **Context**: where it came from, edited",
        ),
    ),
    "a staged entry is not committed": _Scenario(
        ["yes", "yes", "yes", "no"], 0, committed=_ALL, working=_ALL + _NEW, stage=True
    ),
    "a buffer never committed, in a repository with a commit": _Scenario(
        ["no"] * 3, 0, committed=None, working=_ALL, other_commit=True
    ),
    "a buffer in a repository with no commit at all": _Scenario(
        ["no"] * 3, 0, committed=None, working=_ALL
    ),
    "a directory that is no repository: unknown, and never a pass": _Scenario(
        ["unknown"] * 3, 1, committed=None, working=_ALL, repo=False
    ),
}


@pytest.mark.parametrize("name", list(_SCENARIOS))
def test_committed_is_read_from_git_blame(tmp_path: Path, name: str) -> None:
    scenario = _SCENARIOS[name]
    project = _project(
        tmp_path,
        repo=scenario.repo,
        committed=scenario.committed,
        working=scenario.working,
        stage=scenario.stage,
        other_commit=scenario.other_commit,
    )
    done = _today(project)
    assert done.returncode == scenario.exit_code, _output(done)
    assert [row["committed"] for row in _rows(done)] == scenario.states
    counts = {state: scenario.states.count(state) for state in ("yes", "no", "unknown")}
    summary = f"committed: {counts['yes']} yes, {counts['no']} no, {counts['unknown']} unknown"
    assert summary in done.stdout, done.stdout


def test_a_crlf_working_tree_under_autocrlf_still_reads_as_committed(
    tmp_path: Path,
) -> None:
    """A Windows checkout writes CRLF where the commit holds LF; blame compares as git does."""
    project = _project(tmp_path, committed=_ALL)
    _git(project.root, "config", "core.autocrlf", "true")
    project.buffer.write_bytes(_ALL.replace("\n", "\r\n").encode("utf-8"))
    done = _today(project)
    assert done.returncode == 0, _output(done)
    assert [row["committed"] for row in _rows(done)] == ["yes"] * 3
    project.buffer.write_bytes((_ALL + _NEW).replace("\n", "\r\n").encode("utf-8"))
    states = [row["committed"] for row in _rows(_today(project))]
    assert states == ["yes", "yes", "yes", "no"]


# --- the script: a fence, and the lint's reading of one ------------------------------------

_FENCED = (
    _HEADER
    + "### [2026-01-01] Entry one\n"
    + "- **Finding**: shows the format:\n\n"
    + "```markdown\n"
    + "### [2026-02-02] A heading inside a fence\n"
    + "- **Home**: skill:inside-the-fence\n"
    + "```\n\n"
    + "- **Impact**: i\n\n"
    + _entry("2026-01-03", "Entry two")
)


def test_a_fenced_heading_is_listed_as_skipped_and_never_as_a_row(
    tmp_path: Path,
) -> None:
    done = _today(_project(tmp_path, committed=_FENCED))
    assert done.returncode == 0, _output(done)
    rows = _rows(done)
    assert [row["title"] for row in rows] == [
        "[2026-01-01] Entry one",
        "[2026-01-03] Entry two",
    ]
    assert rows[0]["home"] == "-", (
        "a field inside a fence is example text, not the entry's"
    )
    listed = {int(row["line"]) for row in rows}
    skipped = [number for number in _heading_lines(_FENCED) if number not in listed]
    assert len(skipped) == 1
    listed_as = f"fenced headings skipped: 1 [{_BUFFER}:{skipped[0]}]"
    assert listed_as in done.stdout, done.stdout


def test_the_table_follows_the_lints_structure_and_not_its_inventory(
    tmp_path: Path,
) -> None:
    """Three readers of one file agree: the lint's parser, the table and the inventory, which no
    longer counts a fenced heading (an entry is a `### [` heading outside a fence, the spec's
    G-5)."""
    project = _project(tmp_path, committed=_FENCED)
    done = _today(project)
    table = [int(row["line"]) for row in _rows(done)]
    parsed = [
        entry.line
        for block in checks.parse_blocks(checks.read_text(project.buffer))
        for entry in block.entries
    ]
    assert table == parsed
    inventory = [number for number, _ in _inventory_pairs(project.buffer)]
    assert inventory == table


def test_a_code_fence_that_never_closes_exits_1_and_says_what_it_hid(
    tmp_path: Path,
) -> None:
    text = (
        _HEADER
        + _entry("2026-01-01", "Before the fence")
        + "### [2026-01-02] Opens a fence\n- **Finding**: an example\n\n```text\nnever closed\n\n"
        + _entry("2026-01-03", "Hidden one")
        + _entry("2026-01-04", "Hidden two")
    )
    done = _today(_project(tmp_path, committed=text))
    assert done.returncode == 1, _output(done)
    assert [row["title"] for row in _rows(done)] == [
        "[2026-01-01] Before the fence",
        "[2026-01-02] Opens a fence",
    ]
    opened = text.split("\n").index("```text") + 1
    assert re.search(rf"never closes.*line {opened}\b", done.stdout), done.stdout
    assert "fenced headings skipped: 2" in done.stdout, done.stdout


def test_a_heading_without_a_bracket_is_no_row_and_ends_the_entry_above_it(
    tmp_path: Path,
) -> None:
    """G-5: an entry is a `### [` heading outside a fence, as the lint counts one. A `### `
    heading without `[` is listed as skipped, and a field under it is not the entry's above."""
    text = (
        _HEADER
        + _entry("2026-01-01", "Above")
        + "### Not an entry\n- **Home**: skill:under-another-heading\n\n"
        + _entry("2026-01-02", "Below")
    )
    done = _today(_project(tmp_path, committed=text))
    assert done.returncode == 0, _output(done)
    rows = _rows(done)
    assert [row["title"] for row in rows] == [
        "[2026-01-01] Above",
        "[2026-01-02] Below",
    ]
    assert rows[0]["home"] == "-", "a field under another heading is not the entry's"
    loose = text.split("\n").index("### Not an entry") + 1
    listed_as = f"headings without [ skipped: 1 [{_BUFFER}:{loose}]"
    assert listed_as in done.stdout, done.stdout
    assert "entries: 2" in done.stdout


def test_the_fence_mask_is_the_lints_on_a_corpus(script_module: ModuleType) -> None:
    lines = [
        "plain",
        "```",
        "### in a fence",
        "```",
        "~~~",
        "- **Home**: x",
        "   ```bash",
        "still inside",
        "```",
        "### outside again",
        "   ~~~",
    ]
    mask = cast(Callable[[list[str]], list[bool]], script_module.fence_mask)
    expected = checks._fence_mask(lines)  # pyright: ignore[reportPrivateUsage]
    assert mask(lines) == expected
    assert any(expected) and not all(expected), (
        "the corpus must hold both kinds of line"
    )


# --- the script: the join ------------------------------------------------------------------


def test_a_complete_join_exits_0_and_adds_the_decision_columns(tmp_path: Path) -> None:
    project = _project(tmp_path, committed=_ALL)
    # Written in reverse: the join is on the key, not on the order of the rows.
    path = _decisions(tmp_path / "decisions.jsonl", _decisions_for(_ALL)[::-1])
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 0, _output(done)
    header, rows = _table(done.stdout)
    assert header == _GENERATED + _DECIDED
    assert [(row["action"], row["target"], row["rationale"]) for row in rows] == [
        ("ARCHIVE", "-", "-"),
        ("KEEP", "-", "-"),
        ("PROMOTE_TO_RULE", "AGENTS.md", "universal | applies everywhere"),
    ]
    assert "decision rows: 3" in done.stdout


def test_without_decisions_the_table_has_no_decision_columns(tmp_path: Path) -> None:
    done = _today(_project(tmp_path, committed=_ALL))
    assert _table(done.stdout)[0] == _GENERATED
    assert "decision rows:" not in done.stdout


def _join_problems(output: str) -> dict[str, list[str]]:
    """The reported set-difference lines, by class."""
    classes = {
        "missing": "entry without a decision row",
        "extra": "decision row without an entry",
        "duplicate": "key with more than one decision row",
    }
    return {
        key: [line for line in output.split("\n") if line.startswith(label)]
        for key, label in classes.items()
    }


def test_a_missing_row_is_reported_with_the_entry_it_names(tmp_path: Path) -> None:
    project = _project(tmp_path, committed=_ALL)
    path = _decisions(tmp_path / "decisions.jsonl", _decisions_for(_ALL, skip=1))
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 1, _output(done)
    problems = _join_problems(done.stdout)
    assert len(problems["missing"]) == 1
    assert f"{_BUFFER}: Second title" in problems["missing"][0]
    assert f"line {_heading_lines(_ALL)[1]}" in problems["missing"][0]
    assert problems["extra"] == [] and problems["duplicate"] == []
    assert [row["action"] for row in _rows(done)][1] == "(no row)"


def test_an_extra_row_is_reported_with_its_line_in_the_decisions_file(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, committed=_ALL)
    rows = _decisions_for(_ALL)
    rows.append({"key": f"{_BUFFER}: No such title", "action": "ARCHIVE"})
    path = _decisions(tmp_path / "decisions.jsonl", rows)
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 1, _output(done)
    problems = _join_problems(done.stdout)
    assert len(problems["extra"]) == 1
    assert f"{_BUFFER}: No such title" in problems["extra"][0]
    assert "decisions file line 4" in problems["extra"][0]
    assert problems["missing"] == [] and problems["duplicate"] == []


def test_a_duplicate_row_is_reported_and_its_cell_says_so(tmp_path: Path) -> None:
    project = _project(tmp_path, committed=_ALL)
    rows = _decisions_for(_ALL)
    rows.append({"key": rows[1]["key"], "action": "ARCHIVE"})
    path = _decisions(tmp_path / "decisions.jsonl", rows)
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 1, _output(done)
    problems = _join_problems(done.stdout)
    assert len(problems["duplicate"]) == 1
    assert f"{rows[1]['key']}" in problems["duplicate"][0]
    assert "2 rows" in problems["duplicate"][0]
    assert "decisions file lines 2, 4" in problems["duplicate"][0]
    assert [row["action"] for row in _rows(done)][1] == "(duplicate)"
    assert problems["missing"] == [] and problems["extra"] == []


def test_all_three_classes_are_reported_in_one_run(tmp_path: Path) -> None:
    project = _project(tmp_path, committed=_ALL)
    rows = _decisions_for(_ALL, skip=0)
    rows.append({"key": f"{_BUFFER}: No such title", "action": "KEEP"})
    rows.append(dict(rows[1]))
    path = _decisions(tmp_path / "decisions.jsonl", rows)
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 1, _output(done)
    problems = _join_problems(done.stdout)
    assert [len(problems[key]) for key in ("missing", "extra", "duplicate")] == [
        1,
        1,
        1,
    ]


def test_a_decisions_file_typed_before_an_entry_was_added_above_still_joins(
    tmp_path: Path,
) -> None:
    """An entry added above shifts every line number and no key: only the new entry has no row."""
    rows = _decisions_for(_ALL)
    newer = _HEADER + _entry("2025-12-01", "Added above") + "".join(_THREE)
    project = _project(tmp_path, committed=newer)
    path = _decisions(tmp_path / "decisions.jsonl", rows)
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 1, _output(done)
    problems = _join_problems(done.stdout)
    assert len(problems["missing"]) == 1
    assert f"{_BUFFER}: Added above" in problems["missing"][0]
    assert problems["extra"] == [] and problems["duplicate"] == []
    assert _heading_lines(newer)[1:] != _heading_lines(_ALL), "no line number moved"
    assert [row["action"] for row in _rows(done)] == [
        "(no row)",
        "ARCHIVE",
        "KEEP",
        "PROMOTE_TO_RULE",
    ]


def test_an_empty_decisions_file_leaves_every_entry_without_a_row(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, committed=_ALL)
    path = tmp_path / "decisions.jsonl"
    path.write_text("\n\n", encoding="utf-8")
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 1, _output(done)
    assert len(_join_problems(done.stdout)["missing"]) == 3


def test_a_decisions_file_with_a_byte_order_mark_and_crlf_is_read(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path, committed=_ALL)
    body = "\r\n".join(json.dumps(row) for row in _decisions_for(_ALL)) + "\r\n"
    path = tmp_path / "decisions.jsonl"
    path.write_bytes((chr(0xFEFF) + body).encode("utf-8"))
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 0, _output(done)


def _printed_column(stdout: str, column: str) -> list[str]:
    """One column of the printed table as it stands, an escaped pipe left escaped."""
    rows = [line for line in stdout.split("\n") if line.startswith("|")]
    header = [cell.strip() for cell in _CELL.split(rows[0])[1:-1]]
    index = header.index(column)
    return [_CELL.split(row)[1:-1][index].strip() for row in rows[2:]]


def test_a_key_with_a_pipe_joins_when_typed_as_the_table_prints_it(
    tmp_path: Path,
) -> None:
    """The key cell escapes a pipe as `\\|`, and the decisions file takes the key "as the table
    prints it": a row typed that way joins its entry, and so does one typed with a bare pipe."""
    title = "Pipe | in the title"
    text = _HEADER + _entry("2026-01-01", title) + _entry("2026-01-02", "Plain title")
    project = _project(tmp_path, committed=text)
    first = _today(project)
    assert first.returncode == 0, _output(first)
    printed = _printed_column(first.stdout, "key")
    assert printed[0] == f"{_BUFFER}: {title.replace('|', chr(92) + '|')}", (
        "the key cell does not escape the pipe, so nothing here is typed back escaped"
    )
    for name, key in (("as printed", printed[0]), ("bare", f"{_BUFFER}: {title}")):
        rows: list[dict[str, object] | str] = [
            {"key": key, "action": "KEEP"},
            {"key": printed[1], "action": "ARCHIVE"},
        ]
        path = _decisions(tmp_path / f"{name}.jsonl", rows)
        done = _today(project, "--decisions", str(path))
        assert done.returncode == 0, f"typed {name}: {_output(done)}"
        assert [row["action"] for row in _rows(done)] == ["KEEP", "ARCHIVE"], name


_A_KEY = json.dumps(f"{_BUFFER}: First title")
_UNUSABLE: dict[str, tuple[str, str]] = {
    "not json": (f'{{"key": {_A_KEY},', "not valid JSON"),
    "not an object": ("[1, 2]", "not a JSON object"),
    "keyed by line number, the old form": (
        '{"line": 7, "action": "KEEP"}',
        "the old key form",
    ),
    "key is a number": ('{"key": 7, "action": "KEEP"}', "`key`"),
    "key is blank": ('{"key": "  ", "action": "KEEP"}', "`key`"),
    "no key": ('{"action": "KEEP"}', "`key`"),
    "no action": (f'{{"key": {_A_KEY}}}', "`action`"),
    "unknown action": (f'{{"key": {_A_KEY}, "action": "DROP"}}', "`action`"),
    "lower case action": (f'{{"key": {_A_KEY}, "action": "keep"}}', "`action`"),
    "a copied column": (
        f'{{"key": {_A_KEY}, "action": "KEEP", "date": "2026-01-01"}}',
        "`date`",
    ),
    "target is a number": (
        f'{{"key": {_A_KEY}, "action": "KEEP", "target": 3}}',
        "`target`",
    ),
}


@pytest.mark.parametrize("name", list(_UNUSABLE))
def test_a_decisions_row_the_run_cannot_use_exits_2_naming_its_line(
    tmp_path: Path, name: str
) -> None:
    raw, mentions = _UNUSABLE[name]
    project = _project(tmp_path, committed=_ALL)
    path = _decisions(
        tmp_path / "decisions.jsonl", [f'{{"key": {_A_KEY}, "action": "KEEP"}}', raw]
    )
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 2, _output(done)
    assert "decisions file line 2" in done.stdout, done.stdout
    assert mentions in done.stdout, done.stdout
    assert "| key |" not in done.stdout, "nothing is joined, so no table is printed"
    assert "Traceback" not in done.stderr, done.stderr


def test_every_unusable_row_is_listed_in_one_run(tmp_path: Path) -> None:
    project = _project(tmp_path, committed=_ALL)
    path = _decisions(
        tmp_path / "decisions.jsonl",
        [
            "not json",
            f'{{"key": {_A_KEY}, "action": "KEEP"}}',
            f'{{"key": {_A_KEY}, "action": "DROP"}}',
        ],
    )
    done = _today(project, "--decisions", str(path))
    assert done.returncode == 2, _output(done)
    assert "decisions file line 1" in done.stdout
    assert "decisions file line 3" in done.stdout
    assert "decisions file line 2" not in done.stdout


# --- the script: input it cannot read ------------------------------------------------------


def _unreadable(name: str, parent: Path) -> tuple[_Project, list[str]]:
    """A project the run cannot read in the way `name` says, and the extra arguments to run it."""
    if name == "no buffer":
        return _project(parent), []
    if name == "no entry in the buffer":
        return _project(
            parent, committed="# Project Learnings\n\n## Common Pitfalls\n"
        ), []
    if name == "a buffer that is not UTF-8":
        project = _project(parent)
        project.buffer.write_bytes(b"### [2026-01-01] Title \xff\xfe\n")
        return project, []
    if name == "a store folder holding only its README":
        project = _project(parent)
        (project.root / _STORE).mkdir()
        (project.root / _STORE / "README.md").write_text(_S10_README, encoding="utf-8")
        return project, []
    return _project(parent, committed=_ALL), [
        "--decisions",
        str(parent / "nowhere.jsonl"),
    ]


@pytest.mark.parametrize(
    "name",
    [
        "no buffer",
        "no entry in the buffer",
        "a buffer that is not UTF-8",
        "a store folder holding only its README",
        "a decisions file that is missing",
    ],
)
def test_input_the_run_cannot_read_exits_2_and_says_why(
    tmp_path: Path, name: str
) -> None:
    """A run that cannot see its subject never reports a clean table."""
    project, extra = _unreadable(name, tmp_path)
    done = _today(project, *extra)
    assert done.returncode == 2, _output(done)
    assert "ERROR" in done.stdout, _output(done)
    assert "Traceback" not in done.stderr, done.stderr
    assert "| key |" not in done.stdout


def test_a_project_directory_that_does_not_exist_exits_2(tmp_path: Path) -> None:
    project = _project(tmp_path, committed=_ALL)
    done = _run(project, "--project", str(tmp_path / "nowhere"), with_project=False)
    assert done.returncode == 2, _output(done)
    assert "ERROR" in done.stdout, _output(done)


def test_the_project_defaults_to_the_working_directory(tmp_path: Path) -> None:
    project = _project(tmp_path, committed=_ALL)
    done = _run(project, "--today", "2026-01-31", with_project=False, cwd=project.root)
    assert done.returncode == 0, _output(done)
    assert len(_rows(done)) == 3
    elsewhere = _run(project, "--today", "2026-01-31", with_project=False)
    assert elsewhere.returncode == 2, (
        "from a folder without a buffer there is nothing to read"
    )


def test_a_git_that_cannot_run_reads_as_unknown_and_exits_1(tmp_path: Path) -> None:
    """With nothing on the search path the run still lists the entries, and never says `yes`."""
    project = _project(tmp_path, committed=_ALL)
    nothing = tmp_path / "nothing-on-the-path"
    nothing.mkdir()
    done = subprocess.run(
        [sys.executable, "-B", str(project.script), "--project", str(project.root)],
        cwd=tmp_path,
        env={**os.environ, "PATH": str(nothing)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=_TIMEOUT_SECONDS,
    )
    assert done.returncode == 1, _output(done)
    assert [row["committed"] for row in _rows(done)] == ["unknown"] * 3
    assert "committed could not be read: git could not be run" in done.stdout


def test_help_names_the_options_and_exits_0(tmp_path: Path) -> None:
    done = _run(_project(tmp_path, committed=_ALL), "--help", with_project=False)
    assert done.returncode == 0, _output(done)
    for option in ("--project", "--today", "--decisions", "--rehearse"):
        assert option in done.stdout, f"{option} is not described by --help"


# --- the store: S10, the mixed store of the spec's test cases -------------------------------
#
# The legacy buffer holds 3 entries in two sections; `alpha-task.md` 4, one of them titled with
# ": " inside; `alpha-task--2.md` 1; `2026-12-01-beta-topic.md` 2, one carrying a `Repeats`
# record that names the `Gate: appends stay unmatched` entry and the same backticked identifier.
# The store's `README.md` holds 2 example headings and `notes.txt` 1 entry: no reader counts them.
# Entries: 10. Reading only the legacy buffer gives 3, only the folder 7, `notes.txt` as well 11,
# `README.md` as well 12. Every expected value below comes from this construction.

_BETA = f"{_STORE}/2026-12-01-beta-topic.md"
_PART = f"{_STORE}/alpha-task--2.md"
_ALPHA = f"{_STORE}/alpha-task.md"
_GAMMA = f"{_STORE}/gamma-task.md"
_GATE = "Gate: appends stay unmatched"
_GATE_KEY = f"{_ALPHA}: {_GATE}"
_REPEATS = f"- **Repeats**: {_GATE_KEY}"
_IDENTIFIER_FINDING = "`gate_learnings_drain.py` lets an append through"
_S10_TODAY = "2026-12-31"
_S10_README = (
    "# Learnings store\n\n"
    "One file per task. An entry looks like this:\n\n"
    "### [YYYY-MM-DD] Example title\n\n"
    "### [YYYY-MM-DD] Another example title\n"
)


@dataclass(frozen=True)
class _Lesson:
    path: str
    day: str
    title: str
    extra: tuple[str, ...] = ()
    finding: str = "what was found"
    # A `## ` section heading written just above the entry, when set.
    section: str = ""

    @property
    def key(self) -> str:
        return f"{self.path}: {self.title}"

    @property
    def text(self) -> str:
        lines = [
            f"### [{self.day}] {self.title}",
            "- **Context**: where it came from",
            f"- **Finding**: {self.finding}",
            "- **Impact**: what to do",
            *self.extra,
        ]
        return "\n".join(lines) + "\n\n"


_S10: tuple[_Lesson, ...] = (
    _Lesson(_BUFFER, "2026-11-01", "Legacy one"),
    _Lesson(_BUFFER, "2026-11-02", "Legacy two"),
    _Lesson(_BUFFER, "2026-11-03", "Legacy three", section="Patterns"),
    _Lesson(_BETA, "2026-12-01", "Beta one", (_REPEATS,), _IDENTIFIER_FINDING),
    _Lesson(_BETA, "2026-12-02", "Beta two"),
    _Lesson(_PART, "2026-12-05", "Alpha part two"),
    _Lesson(_ALPHA, "2026-12-01", "Alpha one"),
    _Lesson(_ALPHA, "2026-12-02", _GATE, finding=_IDENTIFIER_FINDING),
    _Lesson(_ALPHA, "2026-12-03", "Alpha three"),
    _Lesson(_ALPHA, "2026-12-04", "Alpha four", section="Patterns"),
)


def _s10_files(
    lessons: Sequence[_Lesson] = _S10, *, legacy_header: str = _HEADER
) -> dict[str, str]:
    """S10's files, the lessons written in order under their files' sections."""
    files: dict[str, str] = {
        f"{_STORE}/README.md": _S10_README,
        f"{_STORE}/notes.txt": _Lesson(_STORE, "2026-12-07", "Notes entry").text,
    }
    for lesson in lessons:
        if lesson.path not in files:
            first = (
                legacy_header if lesson.path == _BUFFER else "## Common Pitfalls\n\n"
            )
            files[lesson.path] = first
        if lesson.section:
            files[lesson.path] += f"## {lesson.section}\n\n"
        files[lesson.path] += lesson.text
    return files


def _write_files(root: Path, files: Mapping[str, str]) -> None:
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def _store_project(parent: Path, files: Mapping[str, str]) -> _Project:
    """A repository holding `files`, all committed, and a copy of the script beside it."""
    project = _project(parent)
    _write_files(project.root, files)
    _git(project.root, "add", "--", *files)
    _git(project.root, "commit", "-q", "-m", "the store")
    return project


def _s10_run(project: _Project, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(project, "--today", _S10_TODAY, *args)


def _heading_line(text: str, title: str) -> int:
    """The 1-based line of the heading of the entry titled `title` in `text`."""
    (number,) = [
        number
        for number, line in enumerate(text.split("\n"), start=1)
        if line.startswith("### [") and line.endswith(f"] {title}")
    ]
    return number


def _line_of(rows: Sequence[dict[str, str]], key: str) -> str:
    (line,) = [row["line"] for row in rows if row["key"] == key]
    return line


def test_the_rows_come_from_both_formats_in_the_stores_order(tmp_path: Path) -> None:
    """The legacy buffer, then the store files sorted by path, `-` before `.`, so a part file
    comes before its default file; one row per entry, keyed `<relative path>: <title>`."""
    files = _s10_files()
    done = _s10_run(_store_project(tmp_path, files))
    assert done.returncode == 0, _output(done)
    rows = _rows(done)
    assert [row["key"] for row in rows] == [lesson.key for lesson in _S10]
    assert [(row["path"], row["line"], row["title"]) for row in rows] == [
        (
            lesson.path,
            str(_heading_line(files[lesson.path], lesson.title)),
            f"[{lesson.day}] {lesson.title}",
        )
        for lesson in _S10
    ]
    assert "entries: 10" in done.stdout
    assert [row["committed"] for row in rows] == ["yes"] * 10
    assert [row["repeats"] for row in rows] == [
        "1" if lesson.key == _GATE_KEY else "0" for lesson in _S10
    ]


def test_a_key_stays_put_while_another_lesson_is_added_and_one_removed(
    tmp_path: Path,
) -> None:
    """TC-133: the keys of a first run, then an entry appended to `alpha-task.md` and the first
    entry of the beta file removed, committed. The beta file's second entry moves up a block,
    so a line-number key would move with it; its key does not."""
    project = _store_project(tmp_path, _s10_files())
    first = _rows(_s10_run(project))
    typed = _decisions_for_keys([row["key"] for row in first])
    decisions = _decisions(tmp_path / "decisions.jsonl", typed)
    added = _Lesson(_ALPHA, "2026-12-08", "Alpha added")
    removed = _S10[3]
    after = [lesson for lesson in _S10 if lesson != removed] + [added]
    changed = _s10_files(after)
    _write_files(project.root, {_ALPHA: changed[_ALPHA], _BETA: changed[_BETA]})
    _git(project.root, "commit", "-q", "-a", "-m", "one lesson added, one removed")
    done = _s10_run(project, "--decisions", str(decisions))
    assert done.returncode == 1, _output(done)
    second = _rows(done)
    assert [row["key"] for row in second] == [lesson.key for lesson in after]
    assert second[-1]["key"] == f"{_ALPHA}: Alpha added"
    assert removed.key not in {row["key"] for row in second}
    beta_two = f"{_BETA}: Beta two"
    assert _line_of(first, beta_two) != _line_of(second, beta_two), "no line moved"
    problems = _join_problems(done.stdout)
    assert [len(problems[name]) for name in ("missing", "extra", "duplicate")] == [
        1,
        1,
        0,
    ]
    assert added.key in problems["missing"][0]
    assert removed.key in problems["extra"][0]


def test_a_decisions_file_keyed_by_path_and_title_joins_every_row(
    tmp_path: Path,
) -> None:
    """TC-134: (a) one row per entry joins on all 10; (b) a row for an entry no longer in the
    store is reported."""
    project = _store_project(tmp_path, _s10_files())
    typed = _decisions_for_keys([lesson.key for lesson in _S10])
    complete = _decisions(tmp_path / "complete.jsonl", typed[::-1])
    done = _s10_run(project, "--decisions", str(complete))
    assert done.returncode == 0, _output(done)
    header, rows = _table(done.stdout)
    assert header == _GENERATED + _DECIDED
    assert {row["key"]: row["action"] for row in rows} == {
        row["key"]: row["action"] for row in typed
    }
    assert len(rows) == 10 and _GATE_KEY in {row["key"] for row in rows}
    stale = f"{_ALPHA}: A lesson no longer in the store"
    with_stale: list[dict[str, object]] = [*typed, {"key": stale, "action": "ARCHIVE"}]
    done = _s10_run(
        project,
        "--decisions",
        str(_decisions(tmp_path / "stale.jsonl", with_stale)),
    )
    assert done.returncode == 1, _output(done)
    problems = _join_problems(done.stdout)
    assert len(problems["extra"]) == 1, done.stdout
    assert stale in problems["extra"][0]
    assert "decisions file line 11" in problems["extra"][0]
    assert problems["missing"] == [] and problems["duplicate"] == []


def _rehearsed(
    project: _Project, rows: Sequence[dict[str, object] | str]
) -> subprocess.CompletedProcess[str]:
    decisions = _decisions(project.cwd / "rehearsed.jsonl", rows)
    return _s10_run(project, "--decisions", str(decisions), "--rehearse")


def _counts(stdout: str) -> dict[str, tuple[int, int, int, int]]:
    """Each file's line of a rehearsal: how many it holds, how many go, stay and are left."""
    shape = re.compile(
        r"^(\S+): holds (\d+), (\d+) go, (\d+) stay, (\d+) left", re.MULTILINE
    )
    return {
        path: (int(holds), int(go), int(stay), int(left))
        for path, holds, go, stay, left in shape.findall(stdout)
    }


def _without(text: str, titles: set[str]) -> str:
    """The real removal, by the page's rule: from an entry's heading to the next heading of
    level 2 or 3."""
    kept: list[str] = []
    dropping = False
    for line in text.split("\n"):
        if line.startswith(("## ", "### ")):
            dropping = any(line.endswith(f"] {title}") for title in titles)
        if not dropping:
            kept.append(line)
    return "\n".join(kept)


def test_what_a_rehearsal_says_is_left_is_what_the_real_removal_leaves(
    tmp_path: Path,
) -> None:
    """Every action, over all four files. The rehearsal writes nothing; then the lessons it says
    go are removed for real, and the plain table counts what is left."""
    files = _s10_files()
    project = _store_project(tmp_path, files)
    stay = {_S10[1].key, _GATE_KEY}
    actions = [
        "PROMOTE_TO_RULE",
        "PROMOTE_TO_SKILL",
        "UPDATE_SKILL",
        "PROMOTE_TO_README",
        "PROMOTE_TO_COMMENT",
        "MERGE_ENTRIES",
        "ARCHIVE",
        "ARCHIVE",
    ]
    goes = [lesson for lesson in _S10 if lesson.key not in stay]
    rows: list[dict[str, object]] = [
        *({"key": key, "action": "KEEP"} for key in stay),
        *(
            {"key": lesson.key, "action": action, "target": "AGENTS.md"}
            for lesson, action in zip(goes, actions, strict=True)
        ),
    ]
    done = _rehearsed(project, rows)
    assert done.returncode == 0, _output(done)
    assert "nothing is removed" in done.stdout
    counts = _counts(done.stdout)
    assert counts == {
        _BUFFER: (3, 2, 1, 1),
        _BETA: (2, 2, 0, 0),
        _PART: (1, 1, 0, 0),
        _ALPHA: (4, 3, 1, 1),
        "all": (10, 8, 2, 2),
    }
    for lesson in _S10:
        (line,) = [one for one in done.stdout.split("\n") if one.endswith(lesson.title)]
        assert line.split()[0] == ("stays" if lesson.key in stay else "goes"), line
    assert "a merged lesson" in done.stdout
    for path, text in files.items():
        assert (project.root / path).read_bytes() == text.encode("utf-8"), path

    titles = {lesson.title for lesson in goes}
    _write_files(
        project.root,
        {path: _without(files[path], titles) for path in counts if path != "all"},
    )
    after = _s10_run(project)
    for path, (_, _, _, left) in counts.items():
        if path != "all":
            assert f"  {path}: {left} {'entry' if left == 1 else 'entries'}" in (
                after.stdout.split("\n")
            )


def test_a_lesson_with_no_decision_stays_in_a_rehearsal_and_is_named(
    tmp_path: Path,
) -> None:
    """One written after the approval is in no row. It is not lost, so it is no failure."""
    rows = _decisions_for_keys([lesson.key for lesson in _S10], skip=9)
    done = _rehearsed(_store_project(tmp_path, _s10_files()), rows)
    assert done.returncode == 0, _output(done)
    (line,) = [one for one in done.stdout.split("\n") if one.endswith("Alpha four")]
    assert line.split()[0] == "stays" and "no decision row" in line


@pytest.mark.parametrize("case", ["fits none", "fits one twice"])
def test_a_rehearsal_fails_on_a_decision_that_fits_no_lesson_or_two(
    tmp_path: Path, case: str
) -> None:
    """It prints no count then: a number beside a problem would calm the reader falsely."""
    rows = _decisions_for_keys([lesson.key for lesson in _S10])
    key = f"{_ALPHA}: Alpha won" if case == "fits none" else _S10[0].key
    done = _rehearsed(
        _store_project(tmp_path, _s10_files()), [*rows, {"key": key, "action": "KEEP"}]
    )
    assert done.returncode == 1, _output(done)
    assert key in done.stdout
    assert _counts(done.stdout) == {} and "no count is given" in done.stdout


def test_a_key_that_fits_two_lessons_stops_a_rehearsal(tmp_path: Path) -> None:
    twin = replace(_S10[6], day="2026-12-09")
    files = _s10_files([*_S10, twin])
    done = _rehearsed(
        _store_project(tmp_path, files), [{"key": twin.key, "action": "ARCHIVE"}]
    )
    assert done.returncode == 2, _output(done)
    assert twin.key in done.stdout and _counts(done.stdout) == {}


def test_a_rehearsal_fails_on_a_file_whose_lessons_it_cannot_all_see(
    tmp_path: Path,
) -> None:
    """A fence that never closes hides the lessons below it, so no count of that file is true."""
    files = _s10_files()
    files[_PART] += "```\n" + _Lesson(_PART, "2026-12-06", "Hidden").text
    rows = _decisions_for_keys([lesson.key for lesson in _S10])
    done = _rehearsed(_store_project(tmp_path, files), rows)
    assert done.returncode == 1, _output(done)
    assert _PART in done.stdout and _counts(done.stdout) == {}


@pytest.mark.parametrize(
    ("opens", "opens_again"),
    [
        (("```text", "no end"), ("```text", "no end")),
        (("````", "```", "````"), ("```",)),
    ],
    ids=[
        "two-lessons-each-leave-a-fence-open",
        "a-fence-of-four-marks-around-one-of-three",
    ],
)
def test_a_lesson_between_two_open_fences_stops_a_rehearsal(
    tmp_path: Path, opens: tuple[str, ...], opens_again: tuple[str, ...]
) -> None:
    """The marks are even in number, so no fence counts as one that never closes, and the lessons
    between them are hidden. A removal of the first would bring them back."""
    lessons = [
        _Lesson(_BUFFER, "2026-12-01", "One", opens),
        _Lesson(_BUFFER, "2026-12-02", "Two"),
        _Lesson(_BUFFER, "2026-12-03", "Three", opens_again),
        _Lesson(_BUFFER, "2026-12-04", "Four"),
    ]
    text = _HEADER + "".join(lesson.text for lesson in lessons)
    done = _rehearsed(
        _store_project(tmp_path, {_BUFFER: text}),
        [{"key": lessons[0].key, "action": "ARCHIVE"}],
    )
    assert done.returncode == 1, _output(done)
    assert _counts(done.stdout) == {} and "no count is given" in done.stdout
    for title in ("Two", "Three"):
        assert f"{_BUFFER}:{_heading_line(text, title)}" in done.stdout, done.stdout


def test_a_rehearsal_names_an_example_heading_in_a_fence_and_counts(
    tmp_path: Path,
) -> None:
    """The form of an entry, quoted without a date, is no lesson: the run says where it stands."""
    files = _s10_files()
    files[_PART] += "```markdown\n### [YYYY-MM-DD] The title\n```\n"
    done = _rehearsed(
        _store_project(tmp_path, files),
        [{"key": lesson.key, "action": "ARCHIVE"} for lesson in _S10],
    )
    assert done.returncode == 0, _output(done)
    line = files[_PART].split("\n").index("### [YYYY-MM-DD] The title") + 1
    assert f"fenced headings skipped: 1 [{_PART}:{line}]" in done.stdout
    assert _counts(done.stdout)[_PART] == (1, 1, 0, 0)


def test_a_name_that_two_lessons_share_goes_to_neither(tmp_path: Path) -> None:
    """A title with its date written twice has a key that reads as the dated form of the other."""
    twice = _Lesson(_BUFFER, "2026-12-01", "[2026-12-01] One")
    one = _Lesson(_BUFFER, "2026-12-01", "One")
    project = _store_project(tmp_path, {_BUFFER: _HEADER + twice.text + one.text})
    done = _rehearsed(project, [{"key": twice.key, "action": "ARCHIVE"}])
    assert done.returncode == 1, _output(done)
    assert twice.key in done.stdout and _counts(done.stdout) == {}
    dated = f"{_BUFFER}: [2026-12-01] {twice.title}"
    rows: list[dict[str, object]] = [
        {"key": dated, "action": "ARCHIVE"},
        {"key": one.key, "action": "KEEP"},
    ]
    done = _rehearsed(project, rows)
    assert done.returncode == 0, _output(done)
    assert _counts(done.stdout)[_BUFFER] == (2, 1, 1, 1)


def test_a_rehearsal_names_the_other_headings_that_stay(tmp_path: Path) -> None:
    """A file with no lesson left is not empty while it holds a heading that is no lesson."""
    files = _s10_files()
    files[_PART] += "### A heading without a bracket\ntext\n"
    rows: list[dict[str, object] | str] = [
        {"key": lesson.key, "action": "ARCHIVE"} for lesson in _S10
    ]
    done = _rehearsed(_store_project(tmp_path, files), rows)
    assert done.returncode == 0, _output(done)
    assert f"{_PART}: holds 1, 1 go, 0 stay, 0 left; 1 other" in done.stdout


def test_a_rehearsal_needs_the_decisions(tmp_path: Path) -> None:
    done = _s10_run(_store_project(tmp_path, _s10_files()), "--rehearse")
    assert done.returncode == 2 and "needs --decisions" in done.stderr, _output(done)


def test_a_decisions_file_keyed_by_line_number_is_refused_as_the_old_form(
    tmp_path: Path,
) -> None:
    """TC-135: the form before the store, one `line` per entry, exits 2 and says so."""
    files = _s10_files()
    project = _store_project(tmp_path, files)
    old: list[dict[str, object]] = [
        {"line": _heading_line(files[lesson.path], lesson.title), "action": "KEEP"}
        for lesson in _S10
    ]
    done = _s10_run(
        project, "--decisions", str(_decisions(tmp_path / "decisions.jsonl", old))
    )
    assert done.returncode == 2, _output(done)
    assert "the old key form" in done.stdout, done.stdout
    assert "line number" in done.stdout, done.stdout
    assert "| key |" not in done.stdout, "nothing is joined, so no table is printed"
    assert "Traceback" not in done.stderr, done.stderr


def test_a_fence_that_never_closes_names_its_file_and_hides_no_other_files_rows(
    tmp_path: Path,
) -> None:
    """TC-136: the fence opens in `alpha-task--2.md`'s entry. `alpha-task.md` sorts after it, so
    a fence read across the files would hide its 4 rows."""
    never_closed = ("", "```text", "never closed")
    lessons = [
        replace(lesson, extra=never_closed) if lesson.path == _PART else lesson
        for lesson in _S10
    ]
    files = _s10_files(lessons)
    done = _s10_run(_store_project(tmp_path, files))
    assert done.returncode == 1, _output(done)
    opened = files[_PART].split("\n").index("```text") + 1
    named = f"code fence that never closes: {_PART}, opened at line {opened}"
    assert named in done.stdout, done.stdout
    assert [row["key"] for row in _rows(done)] == [lesson.key for lesson in _S10]


def test_the_repeats_column_counts_records_and_not_files(tmp_path: Path) -> None:
    """TC-159: both entries of the beta file repeat the gate lesson: 2, where counting the
    files that hold a record gives 1."""
    lessons = [
        replace(lesson, extra=(_REPEATS,)) if lesson.path == _BETA else lesson
        for lesson in _S10
    ]
    done = _s10_run(_store_project(tmp_path, _s10_files(lessons)))
    assert done.returncode == 0, _output(done)
    repeats = {row["key"]: row["repeats"] for row in _rows(done)}
    assert repeats[_GATE_KEY] == "2"
    assert [count for key, count in repeats.items() if key != _GATE_KEY] == ["0"] * 9


def test_a_record_or_a_row_that_keeps_the_titles_date_names_the_entry(
    tmp_path: Path,
) -> None:
    """A session may copy the heading, date and all: `<file>: [YYYY-MM-DD] <title>`. Beta one
    repeats the gate by its key and Beta two by its heading: 2, where reading the key form alone
    gives 1. A decisions row typed by the heading joins the gate's entry."""
    (gate,) = [lesson for lesson in _S10 if lesson.key == _GATE_KEY]
    dated = f"{_ALPHA}: [{gate.day}] {_GATE}"
    lessons = [
        replace(lesson, extra=(f"- **Repeats**: {dated}",))
        if lesson.key == f"{_BETA}: Beta two"
        else lesson
        for lesson in _S10
    ]
    project = _store_project(tmp_path, _s10_files(lessons))
    typed = _decisions_for_keys(
        [dated if lesson.key == _GATE_KEY else lesson.key for lesson in _S10]
    )
    done = _s10_run(
        project, "--decisions", str(_decisions(tmp_path / "decisions.jsonl", typed))
    )
    assert done.returncode == 0, _output(done)
    rows = _rows(done)
    repeats = {row["key"]: row["repeats"] for row in rows}
    assert repeats[_GATE_KEY] == "2"
    assert [count for key, count in repeats.items() if key != _GATE_KEY] == ["0"] * 9
    assert [row["action"] for row in rows] == [row["action"] for row in typed]


def test_a_duplicate_key_exits_2_naming_it_and_prints_no_table(tmp_path: Path) -> None:
    """TC-160: a second gate entry in `alpha-task.md`, on another day: one key, two entries."""
    files = _s10_files()
    files[_ALPHA] += _Lesson(_ALPHA, "2026-12-06", _GATE).text
    done = _s10_run(_store_project(tmp_path, files))
    assert done.returncode == 2, _output(done)
    assert "duplicate key" in done.stdout, done.stdout
    assert _GATE_KEY in done.stdout, done.stdout
    assert "| key |" not in done.stdout
    assert "Traceback" not in done.stderr, done.stderr


def test_one_title_in_two_files_gives_two_keys_and_no_refusal(tmp_path: Path) -> None:
    """TC-164: the gate title is also the beta file's second entry's: two keys, where a key of
    the title alone would refuse them."""
    lessons = [
        replace(lesson, title=_GATE) if lesson.key == f"{_BETA}: Beta two" else lesson
        for lesson in _S10
    ]
    done = _s10_run(_store_project(tmp_path, _s10_files(lessons)))
    assert done.returncode == 0, _output(done)
    keys = [row["key"] for row in _rows(done) if row["title"].endswith(f"] {_GATE}")]
    assert keys == [f"{_BETA}: {_GATE}", _GATE_KEY]
    assert "duplicate" not in done.stdout


def test_committed_and_age_are_judged_per_file(tmp_path: Path) -> None:
    """TC-173: an entry appended to `alpha-task.md` and a new `gamma-task.md`, neither committed.
    The legacy buffer's header carries prose, so its committed lines reach past every line of
    `alpha-task.md`: a store entry judged by the legacy buffer's lines would read as `yes`."""
    prose = "".join(f"Prose line {number} of the header.\n" for number in range(40))
    header = _HEADER.replace(
        "A lean intake buffer.\n", "A lean intake buffer.\n" + prose
    )
    files = _s10_files(legacy_header=header)
    project = _store_project(tmp_path, files)
    appended = _Lesson(_ALPHA, "2026-12-09", "Alpha appended")
    gamma = _Lesson(_GAMMA, "2026-12-10", "Gamma one")
    _write_files(
        project.root,
        {
            _ALPHA: files[_ALPHA] + appended.text,
            _GAMMA: "## Common Pitfalls\n\n" + gamma.text,
        },
    )
    alpha_lines = (files[_ALPHA] + appended.text).count("\n")
    assert files[_BUFFER].count("\n") > alpha_lines, "the header holds too little prose"
    done = _s10_run(project)
    assert done.returncode == 0, _output(done)
    rows = _rows(done)
    expected = [*_S10, appended, gamma]
    assert [row["key"] for row in rows] == [lesson.key for lesson in expected]
    assert [row["committed"] for row in rows] == ["yes"] * 10 + ["no", "no"]
    assert "committed: 10 yes, 2 no, 0 unknown" in done.stdout
    today = date.fromisoformat(_S10_TODAY)
    assert [row["age"] for row in rows] == [
        str((today - date.fromisoformat(lesson.day)).days) for lesson in expected
    ]


def test_a_run_over_the_store_only_reads(tmp_path: Path) -> None:
    """The store's half of `test_the_run_only_reads`: S10 with an entry appended to a store file
    and not committed, a `git blame` per file. Every file's bytes, the status and the log are
    what they were, with and without a decisions file."""
    files = _s10_files()
    project = _store_project(tmp_path, files)
    appended = _Lesson(_ALPHA, "2026-12-09", "Alpha appended")
    _write_files(project.root, {_ALPHA: files[_ALPHA] + appended.text})
    keys = [lesson.key for lesson in [*_S10, appended]]
    path = _decisions(tmp_path / "decisions.jsonl", _decisions_for_keys(keys))

    def state() -> tuple[dict[str, bytes], str, str]:
        tree = {
            found.relative_to(project.root).as_posix(): found.read_bytes()
            for found in sorted(project.root.rglob("*"))
            if found.is_file() and ".git" not in found.relative_to(project.root).parts
        }
        return (
            tree,
            _git(project.root, "status", "--porcelain", "--untracked-files=all"),
            _git(project.root, "log", "--format=%H"),
        )

    before = state()
    assert f" M {_ALPHA}" in before[1], "the fixture holds no uncommitted store change"
    for extra in ([], ["--decisions", str(path)]):
        done = _s10_run(project, *extra)
        assert done.returncode == 0, _output(done)
    assert state() == before


# Mode 000 does not bite under root, nor on Windows: these two shapes are then parked, not run.
_MODE_SHAPES = frozenset(
    {"a store folder that cannot be listed", "a store file that cannot be opened"}
)
# Opening a named pipe for reading waits for a writer: a run that opens one ends at the timeout.
_PIPE_SHAPES = ("a named pipe among the store files", "a named pipe as the buffer")
_UNREADABLE_STORE: tuple[str, ...] = (
    "a file where the store folder should be",
    "a store folder that cannot be listed",
    "a folder at a store file's path",
    "a folder at the legacy buffer's path",
    "a store file that cannot be opened",
    "a store file that is not UTF-8",
    *_PIPE_SHAPES,
)


def _make_unreadable(name: str, root: Path) -> str:
    """Make the committed S10 under `root` unreadable as `name` says; the path the run names."""
    store = root / _STORE
    if name == "a file where the store folder should be":
        shutil.rmtree(store)
        store.write_text("not a folder\n", encoding="utf-8")
        assert store.is_file()
        return _STORE
    if name == "a store folder that cannot be listed":
        store.chmod(0)
        with pytest.raises(PermissionError):
            list(store.iterdir())
        return f"{_STORE}/"
    if name == "a folder at a store file's path":
        (store / "held.md").mkdir()
        return f"{_STORE}/held.md"
    if name == "a folder at the legacy buffer's path":
        (root / _BUFFER).unlink()
        (root / _BUFFER).mkdir()
        return _BUFFER
    if name == "a named pipe among the store files":
        os.mkfifo(store / "pipe.md")
        return f"{_STORE}/pipe.md"
    if name == "a named pipe as the buffer":
        (root / _BUFFER).unlink()
        os.mkfifo(root / _BUFFER)
        return _BUFFER
    if name == "a store file that cannot be opened":
        (root / _ALPHA).chmod(0)
        with pytest.raises(PermissionError):
            (root / _ALPHA).read_bytes()
        return _ALPHA
    (root / _ALPHA).write_bytes(
        b"## Common Pitfalls\n\n### [2026-12-01] Title \xff\xfe\n"
    )
    return _ALPHA


def _restore_modes(root: Path) -> None:
    """Give back the modes a shape took, so the temporary folder can be removed."""
    store = root / _STORE
    if store.is_dir():
        store.chmod(0o755)
        if (root / _ALPHA).is_file():
            (root / _ALPHA).chmod(0o644)


@pytest.mark.parametrize("name", _UNREADABLE_STORE)
def test_a_store_the_run_cannot_read_exits_2_naming_the_path_and_prints_no_table(
    tmp_path: Path, name: str
) -> None:
    """G-3 and CH-35: S10's legacy buffer stays readable in every shape, so a run that skips the
    part it cannot read, or takes a file at the folder's path for no store, prints a table."""
    if name in _MODE_SHAPES and (os.name == "nt" or os.geteuid() == 0):
        pytest.skip("mode 000 does not bite here: parked, not run")
    if name in _PIPE_SHAPES and not hasattr(os, "mkfifo"):
        pytest.skip("no named pipes on this system")
    project = _store_project(tmp_path, _s10_files())
    try:
        path = _make_unreadable(name, project.root)
        done = _s10_run(project)
    finally:
        _restore_modes(project.root)
    assert done.returncode == 2, _output(done)
    assert f"cannot read the store at {path}: " in done.stdout, done.stdout
    assert "| key |" not in done.stdout, "a store it cannot read is never measured"
    assert "Traceback" not in done.stderr, done.stderr


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_named_pipe_as_the_decisions_file_is_refused_and_never_waited_on(
    tmp_path: Path,
) -> None:
    project = _store_project(tmp_path, _s10_files())
    pipe = tmp_path / "decisions.jsonl"
    os.mkfifo(pipe)
    done = _s10_run(project, "--decisions", str(pipe))
    assert done.returncode == 2, _output(done)
    assert f"could not read the decisions file {pipe}: " in done.stdout, done.stdout
    assert "not a regular file" in done.stdout, done.stdout


# --- drift guards: what the script copies from elsewhere ------------------------------------


def _step_3_actions(skill: str) -> list[str]:
    """The actions of the table under Step 3: the backticked first cell of each row."""
    section = _section(skill, _STEP_3_HEADING, _SKILL_NAME)
    return re.findall(r"^\| `([A-Z_]+)` \|", section, flags=re.MULTILINE)


def test_the_action_list_is_the_step_3_table(script_module: ModuleType) -> None:
    actions = list(cast(tuple[str, ...], script_module.ACTIONS))
    table = _step_3_actions(_text(_SKILL))
    assert len(table) == 8 and len(actions) == 8
    assert sorted(actions) == sorted(table)
    planted = _text(_SKILL).replace("| `MERGE_ENTRIES` |", "| `MERGED_ENTRIES` |")
    assert "MERGE_ENTRIES" not in _step_3_actions(planted), (
        "the reader must see a rename"
    )


def test_the_buffer_path_is_the_one_the_lint_reads(
    script_module: ModuleType, tmp_path: Path
) -> None:
    lint = checks.target_path("learnings", tmp_path).relative_to(tmp_path).as_posix()
    assert str(script_module.BUFFER) == lint == _BUFFER


# --- the wording of the reference and of SKILL.md -------------------------------------------

_SECTION_FACTS: dict[str, str] = {
    "the copied columns are generated, never typed": (
        r"\bcolumns that copy the store are generated, never typed\b"
    ),
    "a dropped or repeated row is a computed difference": (
        r"\ba row dropped or repeated by hand is a computed difference\b"
    ),
    "the script reads the store under the project root": (
        r"`buffer_table\.py` reads the store under the project root\b"
    ),
    "the store is the legacy buffer, then the top-level files but README.md, sorted by path": (
        r"\bthe legacy buffer `\.ai/learnings\.md`, then every top-level `\*\.md` file of "
        r"`\.ai/learnings/` but `README\.md`, sorted by path\b"
    ),
    "one row per entry, an entry being a `### [` heading outside a code fence": (
        r"\bprints one row per entry, an entry being a `### \[` heading outside a code fence\b"
    ),
    "key is the relative path and the title without its date": (
        r"`key` \(`<relative path>: <title>`, the title without its date\)"
    ),
    "path and line are the entry's file and its heading's line in it": (
        r"`path` and `line` \(the entry's file and its heading's line in it\)"
    ),
    "date and age come from the title and --today, which defaults to the machine's day": (
        r"`date` and `age` in days \(from the `\[YYYY-MM-DD\]` title and `--today`, "
        r"which defaults to the machine's calendar day\)"
    ),
    "home is the Home: field": r"`home` \(the `Home:` field\)",
    "anchor is the Verify-at: field": r"`anchor` \(the `Verify-at:` field\)",
    "committed, repeats and the title close the list": (
        r"`committed`, `repeats` and the title\."
    ),
    "the decisions are the only typed part": r"\bThe decisions are the only typed part\b",
    "one JSON object per line, with key, action, target and rationale": (
        r"\bone JSON object per line, holding the entry's `key` as the table prints it, an "
        r"`action` from the table of Phase 2's Step 3 and optionally a `target` and a "
        r"`rationale`"
    ),
    "no other key, a copied column is refused": (
        r"\band no other key \(a copied column in the file is refused\)"
    ),
    "the decisions join the entries on the key": (
        r"\bjoins each object to its entry on the key\b"
    ),
    "the set difference is reported both ways, in three classes": (
        r"\breports the set difference both ways: an entry with no row, a row whose key is "
        r"no entry, and a key with two rows\b"
    ),
    "adding or removing another lesson moves no key": (
        r"\bAdding or removing another lesson moves no key\b"
    ),
    "a lesson appended after the decisions were typed is an entry with no row": (
        r"\bthe new lesson shows up as an entry with no row\b"
    ),
    "a decisions file keyed by line is refused with exit 2 as the old key form": (
        r"\bA decisions file keyed by `line`, the form before the store, is refused with "
        r"exit 2 as the old key form\b"
    ),
    "two entries of one file with one title share a key, refused with exit 2": (
        r"\bTwo entries of one file with the same title share a key, so the run refuses "
        r"them with exit 2 and names the key\b"
    ),
    "one title in two files gives two keys": r"\bone title in two files gives two keys\b",
    "repeats counts the Repeats records, in any file, whose value is the entry's key": (
        r"`repeats` counts the `Repeats` records, in any file, whose value is the entry's "
        r"key\b"
    ),
    "committed yes means every non-blank line is in a commit": (
        r"`yes` when every non-blank line of the entry is in a commit\b"
    ),
    "committed is read with git blame --porcelain on the entry's own file": (
        r"`git blame --porcelain` on the entry's own file as it stands in the working tree"
    ),
    "committed no means a line is not": (
        r"`no` when one is not \(an entry not yet committed, or an edit to one\)"
    ),
    "committed unknown means git could not answer": r"`unknown` when git could not answer",
    "exit 0 is a complete table, with decisions a complete join": (
        r"\b0 is a complete table \(with `--decisions`, a complete join\)"
    ),
    "exit 1 is rows to adjudicate: a difference, an unknown, a fence that never closes": (
        r"\b1 is rows to adjudicate: a set difference, an entry whose `committed` is "
        r"`unknown`, or a code fence that never closes\b"
    ),
    "a fence that never closes hides headings in its own file, named with its path": (
        r"\bhides every heading after it in its file, which the run names with its path\b"
    ),
    "exit 2 is input the run could not read, never clean": (
        r"\b2 is input the run could not read\b.{0,420}\bnever read it as clean\b"
    ),
    "exit 2 for a store file it cannot read, a file at the folder's path, a folder it cannot list": (
        r"\ba store file that cannot be read or is not UTF-8, a file where the folder "
        r"`\.ai/learnings/` should be or a folder it cannot list\b"
    ),
    "exit 2 names the path and prints no table": (
        r"\bthe run names the path and prints no table\b"
    ),
    "a heading inside a fence is example text, not an entry": (
        r"\bA heading inside a code fence is example text, not an entry\b"
    ),
    "a `### ` heading without `[` is no entry either": (
        r"\ba `### ` heading without `\[` is no entry either\b"
    ),
    "the run lists each heading it skipped with its path and line": (
        r"\bthe run lists each one it skipped with its path and line\b"
    ),
    "the skipped count reconciles with the list-entries count of Phase 1": (
        r"\bcan be reconciled with the `--list-entries` count of Phase 1 step 0\b"
    ),
    "the command names the project root and never a store file": (
        r"\bThe command names the project root and never a store file\b"
    ),
    "like the lint, the run only reads: no commit and no copy": (
        r"\bLike `lint learnings`, the run only reads: it makes no commit and no copy\b"
    ),
    "so it does none of the steps of Operator Steps": (
        r"\bso it does none of the steps of \[\xa7 Operator Steps\]\(#operator-steps\)"
    ),
}

# The sentence that puts the count beside the entry count. It has its own facts and its own test.
_COUNT_SENTENCE = (
    r"The plan states the entry count and, beside it, how many entries are not yet in a "
    r"commit, read from the `committed` column, so deleting an entry that exists in no "
    r"commit is visible before the first removal\."
)
_COUNT_FACTS: dict[str, str] = {
    "the plan states the entry count and, beside it, the entries not yet in a commit": (
        r"\bThe plan states the entry count and, beside it, how many entries are not yet "
        r"in a commit\b"
    ),
    "the number is read from the committed column": r"\bread from the `committed` column\b",
    "so deleting an entry in no commit is visible before the first removal": (
        r"\bso deleting an entry that exists in no commit is visible before the first "
        r"removal\b"
    ),
}


def _section_view(reference: str) -> str:
    return _view(_section(reference, _SECTION_HEADING, _REFERENCE_NAME))


def _section_gaps(reference: str) -> list[str]:
    return _missing(_section_view(reference), _SECTION_FACTS)


def _count_sentence_gaps(reference: str) -> list[str]:
    view = _section_view(reference)
    gaps = _missing(view, _COUNT_FACTS)
    found = re.findall(_COUNT_SENTENCE, view)
    if len(found) != 1:
        gaps.append(f"the whole sentence appears {len(found)} times in the section")
    return gaps


def _pointer_gaps(skill: str, reference: str) -> list[str]:
    """What is wrong with the pointer in Phase 3 and the heading it names, as a list."""
    gaps: list[str] = []
    phase = _section(skill, _PHASE_3_HEADING, _SKILL_NAME)
    anchor = _slug(_SECTION_HEADING)
    links = re.findall(r"\]\(references/consolidation-actions\.md#([^)\s]+)\)", phase)
    if links.count(anchor) != 1:
        gaps.append(f"Phase 3 links {links}, not once #{anchor}")
    lines = [line for line in phase.split("\n") if f"#{anchor}" in line]
    if not lines or not lines[0].startswith(_POINTER_LEAD):
        gaps.append("the link is not on the line that opens Phase 3's plan")
    elif "triage table" not in lines[0]:
        gaps.append("the pointer line does not name the triage table")
    slugs = [_slug(heading) for heading in _headings(reference)]
    if slugs.count(anchor) != 1:
        gaps.append(f"the anchor #{anchor} names {slugs.count(anchor)} headings")
    return gaps


def test_the_reference_section_says_what_the_run_does() -> None:
    gaps = _section_gaps(_text(_REFERENCE))
    assert not gaps, f"{_REFERENCE_NAME}, {_SECTION_HEADING}, does not say: {gaps}"


def test_the_count_sentence_puts_the_uncommitted_count_beside_the_entry_count() -> None:
    reference = _text(_REFERENCE)
    gaps = _count_sentence_gaps(reference)
    assert not gaps, f"{_SECTION_HEADING} does not say: {gaps}"
    assert len(re.findall(r"The plan states the entry count", _view(reference))) == 1, (
        "the sentence appears outside its section, or twice"
    )
    assert "not yet in a commit" not in _view(_text(_SKILL)), (
        "SKILL.md has no room for it"
    )


def test_the_section_is_filed_once_as_a_level_two_heading() -> None:
    headings = _headings(_text(_REFERENCE))
    assert headings.count(_SECTION_HEADING) == 1
    assert [h for h in headings if h.startswith("## Generated")] == [_SECTION_HEADING]


def test_the_pointer_in_skill_md_resolves_to_the_section() -> None:
    gaps = _pointer_gaps(_text(_SKILL), _text(_REFERENCE))
    assert not gaps, f"{_SKILL_NAME}: {gaps}"
    assert _slug(_SECTION_HEADING) == "generated-triage-table-phase-3"


def test_skill_md_stays_within_the_line_cap() -> None:
    lines = _text(_SKILL).count("\n")
    assert lines <= _LINE_CAP, (
        f"SKILL.md has {lines} lines; the audit cap leaves {_LINE_CAP}"
    )


def _printed_commands(section: str) -> list[str]:
    """The lines of the section's fenced blocks that run the script."""
    in_fence = False
    found: list[str] = []
    for line in section.split("\n"):
        if _is_fence(line):
            in_fence = not in_fence
        elif in_fence and "buffer_table.py" in line:
            found.append(line.strip())
    return found


_PLACEHOLDERS = {
    "<absolute project root>": "/project",
    "<YYYY-MM-DD>": "2026-01-31",
    "<decisions file>": "decisions.jsonl",
}


def _filled(command: str) -> str:
    """The printed command with each placeholder filled in."""
    for placeholder, value in _PLACEHOLDERS.items():
        command = command.replace(placeholder, value)
    return command


def _argv(command: str) -> list[str]:
    """The tokens after the script, with each placeholder filled in."""
    words = shlex.split(_filled(command))
    index = next(i for i, word in enumerate(words) if word.endswith("buffer_table.py"))
    return words[index + 1 :]


def test_the_printed_commands_parse_and_never_name_the_buffer(
    script_module: ModuleType,
) -> None:
    section = _section(_text(_REFERENCE), _SECTION_HEADING, _REFERENCE_NAME)
    commands = _printed_commands(section)
    assert len(commands) == 2, commands
    parser = cast(argparse.ArgumentParser, script_module.build_parser())
    for command in commands:
        assert "learnings.md" not in command, (
            f"a printed line names the buffer: {command}"
        )
        assert ".ai/learnings/" not in command, (
            f"a printed line names a store file: {command}"
        )
        assert not re.match(r"[A-Za-z_]\w*=", command), (
            f"a leading assignment: {command}"
        )
        assert command.startswith(
            f'{FORM} "${{CLAUDE_SKILL_DIR}}/scripts/buffer_table.py"'
        )
        assert vars(parser.parse_args(_argv(command)))["project"] == "/project"
    assert (
        str(vars(parser.parse_args(_argv(commands[1])))["decisions"])
        == "decisions.jsonl"
    )
    used = {p for command in commands for p in re.findall(r"<[^>]+>", command)}
    assert used <= set(_PLACEHOLDERS), (
        f"unknown placeholders: {used - set(_PLACEHOLDERS)}"
    )
    assert ":.ai/learnings.md" not in section
    assert "cp .ai/learnings.md" not in section


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
def test_the_learnings_guard_lets_the_printed_commands_through(
    tmp_path: Path, tool: str
) -> None:
    """The guard judges a shell line by its text, so a line that names the project and never the
    buffer is not one it denies. The judge is shown to see: it flags a removal, a redirect into the
    buffer and an in-place edit, so a None for the printed lines means it looked and found none."""
    copy = tmp_path / "gate_learnings_drain.py"
    shutil.copyfile(_GUARD, copy)
    module = _load(copy, "gate_learnings_drain_for_buffer_table")
    judge = cast(Callable[[str, str], str | None], module._shell_shape)  # pyright: ignore[reportPrivateUsage]
    for positive in (
        "rm .ai/learnings.md",
        "git show 'stash@{0}:.ai/learnings.md' > .ai/learnings.md",
        "sed -i '/^### /d' .ai/learnings.md",
    ):
        assert judge(positive, tool) is not None, f"the judge missed {positive!r}"
    section = _section(_text(_REFERENCE), _SECTION_HEADING, _REFERENCE_NAME)
    commands = _printed_commands(section)
    assert len(commands) == 2
    for command in commands:
        assert judge(_filled(command), tool) is None, (
            f"the guard would block {command!r}"
        )


def test_the_surface_in_numbers() -> None:
    assert len(_SURFACE) == 3 and all(path.is_file() for path in _SURFACE)
    assert len(_GENERATED) == 10 and len(_DECIDED) == 3
    assert len(_SCENARIOS) == 8 and len(_UNUSABLE) == 11
    assert len(_UNREADABLE_STORE) == 8
    assert _MODE_SHAPES.issubset(_UNREADABLE_STORE)


# --- the checks, fired at planted text -------------------------------------------------------


def test_every_check_sees_its_planted_positive() -> None:
    """A check that is silent on the real files means something only if it speaks on bad ones."""
    reference = _text(_REFERENCE)
    skill = _text(_SKILL)
    section = _section(reference, _SECTION_HEADING, _REFERENCE_NAME)
    old = reference.replace(section, "", 1)
    assert _SECTION_HEADING not in old
    for name, check in (
        ("section facts", _section_gaps),
        ("count sentence", _count_sentence_gaps),
    ):
        assert _reported(name, check, old), (
            f"{name}: silent on the text without the section"
        )
    # A half-edit: the count sentence cut out of the section, everything else kept.
    cut = reference.replace(
        section, re.sub(_COUNT_SENTENCE, "", " ".join(section.split())), 1
    )
    assert len(_count_sentence_gaps(cut)) == len(_COUNT_FACTS) + 1
    assert _section_gaps(cut) == [], (
        "the sentence belongs to its own check, not the section's"
    )
    # The whole sentence twice: a copy elsewhere in the section cannot pass for the original.
    found = re.search(_COUNT_SENTENCE, " ".join(section.split()))
    assert found is not None
    twice = reference.replace(section, section + "\n\n" + found.group(0), 1)
    assert any("2 times" in gap for gap in _count_sentence_gaps(twice))
    # The pointer: a Phase 3 without the link, a link on another line, and a renamed heading.
    link = "(references/consolidation-actions.md#generated-triage-table-phase-3)"
    assert link in skill and _pointer_gaps(skill, reference) == []
    assert _pointer_gaps(
        skill.replace(link, "(references/consolidation-actions.md)"), reference
    )
    assert _pointer_gaps(
        skill.replace(_POINTER_LEAD, f"Note: {_POINTER_LEAD}", 1), reference
    )
    assert _pointer_gaps(
        skill.replace("the generated triage table", "the generated list", 1), reference
    )
    renamed = reference.replace(_SECTION_HEADING, "## Elsewhere (Phase 3)")
    assert _pointer_gaps(skill, renamed)


def test_each_phrase_deleted_in_turn_is_reported() -> None:
    view = _section_view(_text(_REFERENCE))
    for name, pattern in _SECTION_FACTS.items():
        assert name in _missing(_deleted(view, pattern), _SECTION_FACTS), (
            f"deleting the phrase of {name!r} went unreported"
        )
    for name, pattern in _COUNT_FACTS.items():
        assert name in _missing(_deleted(view, pattern), _COUNT_FACTS), (
            f"deleting the phrase of {name!r} went unreported"
        )
    assert len(re.findall(_COUNT_SENTENCE, _deleted(view, _COUNT_SENTENCE))) == 0
