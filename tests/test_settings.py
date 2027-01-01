"""The kit's settings: the reader of the two files, the command `settings`, and the closing lines.

A team sets a few things below `[settings]` in `.ai/team-kit.toml`, a person in
`~/.lemmi-ai-kit.toml`. Every project and home folder here is planted under `tmp_path`: the autouse
fixture points `HOME` and `USERPROFILE` at an empty folder, so a contributor's own file never
changes a result. The repositories are clones of a bare folder, so `origin/HEAD` names the default
branch as in any clone, with a local identity and signing off.

`NAMES`, `COPIES` and `EFFECTS` are written by hand on purpose: a new setting must show up in the
review of this file ("Adding a setting" in CONTRIBUTING.md).
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from test_kit_project import specs_team_layout

from lemmi_ai_kit import settings, team_project
from lemmi_ai_kit.cli import main

REPO_ROOT = Path(__file__).resolve().parents[1]
REVIEW_WEIGHT = "plugins/core/skills/post-task-review/scripts/review_weight.py"
HOOK = "plugins/core/hooks/nudge_learnings_drain.py"
CLOSE_STATE = REPO_ROOT / "plugins/core/skills/post-task-review/scripts/close_state.py"
PAGE = REPO_ROOT / "plugins/core/skills/kit-setup/references/settings.md"
BEGIN = "# --- kit settings: begin"
END = "# --- kit settings: end"
SLUG = "settings-check"
REPORT = f".ai/tmp/readers/{SLUG}.md"
OWED = "Owed: the full closing review"

# Every setting the reader knows, in the order of the block.
NAMES = [
    "small-tasks",
    "risk-paths",
    "locked",
    "remind-lessons",
    "remind-retrospective",
    "close-steps",
]
# Every file that holds the block, from the top of the repository. Never a `gate_*` hook.
COPIES = [
    "plugins/core/src/lemmi_ai_kit/settings.py",
    "plugins/core/skills/post-task-review/scripts/review_weight.py",
    "plugins/core/hooks/nudge_learnings_drain.py",
]


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty home folder, for this process and every script it starts (state, not code)."""
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("USERPROFILE", str(folder))
    return folder


def load(relative: str) -> ModuleType:
    """The file at `relative` loaded from its path as a module of its own, as it runs."""
    path = REPO_ROOT / relative
    name = f"settings_copy_{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, relative
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def team(project: Path, body: str) -> Path:
    return write(project / ".ai" / "team-kit.toml", body)


def person(home: Path, body: str) -> Path:
    return write(home / ".lemmi-ai-kit.toml", body)


# --- the effects: each name with two values and the call that acts on it --------------------------


def _close_reason(project: Path, team_text: str, changed: list[str]) -> tuple[Any, ...]:
    """What `review_weight.settings_at_close`, the code that acts at the close, gives."""
    team(project, team_text)
    lines, why = load(REVIEW_WEIGHT).settings_at_close(str(project), changed)
    return tuple(lines), why


def _small_tasks(project: Path, home: Path, value: str) -> tuple[Any, ...]:
    return _close_reason(project, f'[settings]\nsmall-tasks = "{value}"\n', ["a.py"])


def _risk_paths(project: Path, home: Path, value: str) -> tuple[Any, ...]:
    return _close_reason(
        project, f'[settings]\nrisk-paths = ["{value}"]\n', ["app/a.py"]
    )


def _locked(project: Path, home: Path, value: str) -> tuple[Any, ...]:
    person(home, '[settings]\nsmall-tasks = "short"\n')
    text = f'[settings]\nsmall-tasks = "reader"\nlocked = [{value}]\n'
    return _close_reason(project, text, ["a.py"])


def _at_start(project: Path, team_text: str) -> tuple[Any, ...]:
    """What the reminder hook, the code that acts at a session start, prints in a project with three
    lessons, no retrospective and no switch file."""
    team(project, team_text)
    write(
        project / ".ai" / "learnings.md",
        "".join(f"### [2026-03-01] Lesson {number}\n" for number in range(3)),
    )
    payload = json.dumps({"hook_event_name": "SessionStart", "cwd": str(project)})
    environ = {"CLAUDE_PROJECT_DIR": str(project)}
    return (load(HOOK).decide(payload.encode(), environ),)


def _remind_lessons(project: Path, home: Path, value: str) -> tuple[Any, ...]:
    return _at_start(project, f"[settings]\nremind-lessons = {value}\n")


def _remind_retrospective(project: Path, home: Path, value: str) -> tuple[Any, ...]:
    return _at_start(project, f"[settings]\nremind-retrospective = {value}\n")


def _close_steps(project: Path, home: Path, value: str) -> tuple[Any, ...]:
    team(
        project,
        f'[settings]\n\n[[settings.close-steps]]\nwhen = ["{value}"]\ndo = "Run it."\n',
    )
    return tuple(load(REVIEW_WEIGHT).project_steps(str(project), ["app/a.py"]))


Effect = Callable[[Path, Path, str], tuple[Any, ...]]
EFFECTS: list[tuple[str, str, str, Effect]] = [
    ("small-tasks", "short", "reader", _small_tasks),
    ("risk-paths", "docs", "app", _risk_paths),
    ("locked", "", '"small-tasks"', _locked),
    ("remind-lessons", "0", '"off"', _remind_lessons),
    ("remind-retrospective", "21", '"off"', _remind_retrospective),
    ("close-steps", "docs", "app", _close_steps),
]


def page_rows(text: str) -> set[str]:
    """The settings named in the first column of the page's table."""
    return {
        line.split("|")[1].strip().strip("`")
        for line in text.splitlines()
        if line.startswith("| `")
    }


def missing_places(
    names: list[str], effects: list[str], meaning: list[str], rows: set[str]
) -> list[str]:
    """Each place a name of the block lacks: its effect, its sentence (`locked` has none), its
    row on the page; and a name of `NAMES` that the block lacks."""
    found: list[str] = []
    for name in names:
        if name not in NAMES:
            found.append(f"{name}: not in NAMES of tests/test_settings.py")
        if name not in effects:
            found.append(f"{name}: no row in EFFECTS of tests/test_settings.py")
        if name != "locked" and name not in meaning:
            found.append(f"{name}: no sentence in MEANING of settings.py")
        if name not in rows:
            found.append(f"{name}: no row in the table of {PAGE.name}")
    found += [
        f"{name}: in NAMES, not in the block" for name in NAMES if name not in names
    ]
    return found


def test_every_name_has_its_effect_its_sentence_and_its_row_on_the_page() -> None:
    effects = [row[0] for row in EFFECTS]
    rows = page_rows(PAGE.read_text(encoding="utf-8"))
    assert (
        missing_places(list(settings.SETTINGS), effects, list(settings.MEANING), rows)
        == []
    )
    assert list(settings.SETTINGS) == NAMES
    assert set(settings.SETTINGS_PERSON) <= set(NAMES)


def test_a_planted_name_is_named_for_its_effect_its_sentence_and_its_row() -> None:
    effects = [row[0] for row in EFFECTS]
    rows = page_rows(PAGE.read_text(encoding="utf-8"))
    names = [*settings.SETTINGS, "no-such-setting"]
    assert missing_places(names, effects, list(settings.MEANING), rows) == [
        "no-such-setting: not in NAMES of tests/test_settings.py",
        "no-such-setting: no row in EFFECTS of tests/test_settings.py",
        "no-such-setting: no sentence in MEANING of settings.py",
        f"no-such-setting: no row in the table of {PAGE.name}",
    ]


def effect_problems(
    tmp_path: Path, home: Path, row: tuple[str, str, str, Effect]
) -> list[str]:
    """What a row of `EFFECTS` lacks: each value taken by the block, and two results that differ.
    Both projects have the same folder name, because every `Setting (<project>)` line names it: two
    folders of different names would make any two results differ."""
    name, first, second, effect = row
    found: list[str] = []
    results: list[tuple[Any, ...]] = []
    for folder, value in (("one", first), ("two", second)):
        project = tmp_path / folder / "p"
        results.append(effect(project, home, value))
        taken = load(REVIEW_WEIGHT).load_settings(str(project)).problems
        found += [f"{name} = {value}: {problem}" for problem in taken]
    if results[0] == results[1]:
        found.append(f"{name}: {first} and {second} give the same")
    return found


@pytest.mark.parametrize(("name", "first", "second", "effect"), EFFECTS)
def test_each_setting_changes_what_its_script_gives(
    tmp_path: Path, home: Path, name: str, first: str, second: str, effect: Effect
) -> None:
    assert effect_problems(tmp_path, home, (name, first, second, effect)) == []


def test_a_setting_whose_check_refuses_both_values_is_named(
    tmp_path: Path, home: Path
) -> None:
    # As if the check of a new setting were missing in `_settings_fit`: both values are refused,
    # so the setting does nothing, and only the folder's name could tell the two results apart.
    row = ("small-tasks", "tiny", "huge", _small_tasks)
    takes = (
        '.ai/team-kit.toml, line 2: \'small-tasks\' takes "short", "reader" or "full"'
    )
    assert effect_problems(tmp_path, home, row) == [
        f"small-tasks = tiny: {takes}",
        f"small-tasks = huge: {takes}",
        "small-tasks: tiny and huge give the same",
    ]


# --- the copies of the block ----------------------------------------------------------------------


def block_of(text: str) -> str | None:
    """The block from its first line to its last, or None when the text has none."""
    lines = text.splitlines(keepends=True)
    starts = [n for n, line in enumerate(lines) if line.startswith(BEGIN)]
    if not starts:
        return None
    ends = [n for n, line in enumerate(lines) if line.startswith(END) and n > starts[0]]
    assert ends, "a block without its end line"
    return "".join(lines[starts[0] : ends[0] + 1])


def differing_copies(blocks: dict[str, str | None]) -> list[str]:
    """Each copy whose block is not the same as that of the first file."""
    first = blocks[COPIES[0]]
    return [path for path, block in blocks.items() if block != first]


def files_with_the_block() -> list[str]:
    listed = subprocess.run(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "plugins",
        ],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split("\0")
    found: list[str] = []
    for relative in filter(None, listed):
        path = REPO_ROOT / relative
        if path.suffix != ".py" or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if any(line.startswith(BEGIN) for line in text.splitlines()):
            found.append(relative)
    return sorted(found)


@pytest.mark.whole_surface
def test_the_block_stands_in_exactly_the_files_of_copies_and_is_the_same_in_each() -> (
    None
):
    assert files_with_the_block() == sorted(COPIES)
    assert not [path for path in COPIES if Path(path).name.startswith("gate_")]
    blocks = {
        path: block_of((REPO_ROOT / path).read_text(encoding="utf-8"))
        for path in COPIES
    }
    assert blocks[COPIES[0]] is not None
    assert differing_copies(blocks) == []


def test_a_changed_sign_in_a_copy_names_that_copy() -> None:
    blocks = {
        path: block_of((REPO_ROOT / path).read_text(encoding="utf-8"))
        for path in COPIES
    }
    first = blocks[COPIES[0]]
    assert first is not None and '"short", "reader" or "full"' in first
    blocks[COPIES[1]] = first.replace('"short", "reader"', '"short", "reeder"')
    assert differing_copies(blocks) == [COPIES[1]]


# --- the reader: which value counts ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("team_value", "person_value", "locked", "expected"),
    [
        (None, None, False, ("short", "the kit's own")),
        (None, None, True, ("short", "the kit's own")),
        ("reader", None, False, ("reader", "the team's")),
        ("reader", None, True, ("reader", "the team's")),
        (None, "full", False, ("full", "yours")),
        (None, "full", True, ("short", "the kit's own")),
        ("reader", "full", False, ("full", "yours")),
        ("reader", "short", True, ("reader", "the team's")),
    ],
)
def test_the_persons_value_counts_unless_the_team_locked_it(
    tmp_path: Path,
    home: Path,
    team_value: str | None,
    person_value: str | None,
    locked: bool,
    expected: tuple[str, str],
) -> None:
    lines = ["[settings]"]
    if team_value is not None:
        lines.append(f'small-tasks = "{team_value}"')
    if locked:
        lines.append('locked = ["small-tasks"]')
    team(tmp_path, "\n".join(lines) + "\n")
    if person_value is not None:
        person(home, f'[settings]\nsmall-tasks = "{person_value}"\n')
    found = settings.load_settings(str(tmp_path))
    assert found.problems == []
    assert found.value("small-tasks", "short") == expected


# --- the reader: a line that cannot be used -------------------------------------------------------

GOOD = 'risk-paths = ["app"]'
TAKES = 'takes "short", "reader" or "full"'
PATHS = "takes a list of paths"
NAMES_TAKEN = 'takes a list of names such as ["small-tasks"]'
LESSONS = 'takes a whole number or "off"'
DAYS = 'takes a whole number of days or "off"'
STEPS = 'takes when = ["<path>"] and do = "<one line>"'


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        (
            f'[settings]\n{GOOD}\nsmal-tasks = "short"\n',
            "line 3: 'smal-tasks' is not known here",
        ),
        (
            f"[settings]\n{GOOD}\n\n[Settings]\nx = 1\n",
            "line 4: 'Settings' is not known here",
        ),
        (
            f'[settings]\n{GOOD}\nsmall-tasks = "light"\n',
            f"line 3: 'small-tasks' {TAKES}",
        ),
        (f"[settings]\n{GOOD}\nsmall-tasks = true\n", f"line 3: 'small-tasks' {TAKES}"),
        ('[settings]\nrisk-paths = ["app", " "]\n', f"line 2: 'risk-paths' {PATHS}"),
        (
            f'[settings]\n{GOOD}\nlocked = "small-tasks"\n',
            f"line 3: 'locked' {NAMES_TAKEN}",
        ),
        (
            f'locked = ["small-tasks"]\n[settings]\n{GOOD}\n',
            "line 1: 'locked' is not known here",
        ),
        (
            f'[settings]\n{GOOD}\ndocs-home = "docs"\n',
            "line 3: 'docs-home' is not known here",
        ),
        (f"[[settings]]\n{GOOD}\n", "line 1: 'settings' is not known here"),
        (
            f'[settings]\n{GOOD}\nsmall-tasks = "short"\nsmall = 1\n',
            "line 4: 'small' is not known here",
        ),
        (
            f"[settings]\n{GOOD}\nremind-lessons = -1\n",
            f"line 3: 'remind-lessons' {LESSONS}",
        ),
        (
            f"[settings]\n{GOOD}\nremind-lessons = true\n",
            f"line 3: 'remind-lessons' {LESSONS}",
        ),
        (
            f"[settings]\n{GOOD}\nremind-lessons = 2.5\n",
            f"line 3: 'remind-lessons' {LESSONS}",
        ),
        (
            f'[settings]\n{GOOD}\nremind-retrospective = "never"\n',
            f"line 3: 'remind-retrospective' {DAYS}",
        ),
        (
            f'[settings]\n{GOOD}\n\n[[settings.close-steps]]\nwhen = ["prompts"]\n',
            f"line 4: 'close-steps' {STEPS}",
        ),
        (
            f'[settings]\n{GOOD}\n\n[[settings.close-steps]]\nwhen = "prompts"\ndo = "Run it."\n',
            f"line 4: 'close-steps' {STEPS}",
        ),
        (
            f'[settings]\n{GOOD}\n\n[[settings.close-steps]]\nwhen = ["a"]\ndo = "Two\\nlines"\n',
            f"line 4: 'close-steps' {STEPS}",
        ),
        (
            f'[settings]\n{GOOD}\n\n[[settings.close-steps]]\nwhen = ["a"]\ndo = "Run it."\nrun = "x"\n',
            "line 7: 'run' is not known here",
        ),
    ],
)
def test_a_line_of_the_teams_file_that_cannot_be_used_is_named_and_makes_small_tasks_strict(
    tmp_path: Path, home: Path, body: str, problem: str
) -> None:
    team(tmp_path, body)
    person(home, '[settings]\nsmall-tasks = "short"\n')
    found = settings.load_settings(str(tmp_path))
    assert found.problems == [f".ai/team-kit.toml, {problem}"]
    assert found.unsure
    assert found.value("small-tasks", "short") == (
        "full",
        "the team's file has a mistake",
    )
    if "risk-paths" in found.team:  # the good line beside it still counts
        assert found.value("risk-paths") == (found.team["risk-paths"], "the team's")


def test_a_team_file_that_cannot_be_read_gives_one_line_with_the_reason(
    tmp_path: Path, home: Path
) -> None:
    cases: dict[str, Callable[[Path], object]] = {
        "broken": lambda path: path.write_text("[settings\n", encoding="utf-8"),
        "bytes": lambda path: path.write_bytes(b'[settings]\nrisk-paths = ["\xff"]\n'),
        "folder": lambda path: path.mkdir(),
        "dead link": lambda path: path.symlink_to(path.parent / "nowhere.toml"),
    }
    for name, plant in cases.items():
        project = tmp_path / name.replace(" ", "-")
        (project / ".ai").mkdir(parents=True)
        try:
            plant(project / ".ai" / "team-kit.toml")
        except OSError:
            assert name == "dead link"  # no right to make links on this machine
            continue
        found = settings.load_settings(str(project))
        assert len(found.problems) == 1, name
        assert found.problems[0].startswith(".ai/team-kit.toml: "), found.problems
        assert len(found.problems[0]) > len(".ai/team-kit.toml: "), name
        assert found.value("small-tasks", "short") == (
            "full",
            "the team's file has a mistake",
        )


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        (
            '[settings]\nsmall-tasks = "full"\nlocked = ["small-tasks"]\n',
            "line 3: 'locked' is not known here",
        ),
        (
            '[settings]\nsmall-tasks = "full"\nrisk-paths = ["app"]\n',
            "line 3: 'risk-paths' is not known here",
        ),
        ('[settings]\nsmall-tasks = "full"\n[settings\n', None),
        (
            '[settings]\nsmall-tasks = "full"\n\n[[settings.close-steps]]\n'
            'when = ["a"]\ndo = "Run it."\n',
            "line 4: 'close-steps' is not known here",
        ),
    ],
)
def test_a_line_of_a_persons_file_that_cannot_be_used_leaves_out_only_that_line(
    tmp_path: Path, home: Path, body: str, problem: str | None
) -> None:
    team(tmp_path, '[settings]\nsmall-tasks = "reader"\n')
    person(home, body)
    found = settings.load_settings(str(tmp_path))
    assert len(found.problems) == 1
    if problem is None:
        assert found.problems[0].startswith("~/.lemmi-ai-kit.toml: ")
        assert found.value("small-tasks", "short") == ("reader", "the team's")
    else:
        assert found.problems == [f"~/.lemmi-ai-kit.toml, {problem}"]
        assert found.value("small-tasks", "short") == ("full", "yours")
    assert not found.unsure


def test_crlf_lines_are_no_problem_and_a_byte_order_mark_is_refused_as_the_teams_commands_do(
    tmp_path: Path,
) -> None:
    body = b'release = "1.6.0"\r\n\r\n[settings]\r\nsmall-tasks = "reader"\r\n'
    crlf, marked = tmp_path / "crlf", tmp_path / "marked"
    for project, data in ((crlf, body), (marked, b"\xef\xbb\xbf" + body)):
        (project / ".ai").mkdir(parents=True)
        (project / ".ai" / "team-kit.toml").write_bytes(data)
    found = settings.load_settings(str(crlf))
    assert (found.problems, found.value("small-tasks", "short")) == (
        [],
        ("reader", "the team's"),
    )
    assert team_project.read_team_kit(crlf).release == "1.6.0"
    found = settings.load_settings(str(marked))
    assert [problem.split(": ")[0] for problem in found.problems] == [
        ".ai/team-kit.toml"
    ]
    assert found.value("small-tasks", "short") == (
        "full",
        "the team's file has a mistake",
    )
    assert (
        team_project.read_team_kit(marked).release is None
    )  # the same file, refused there too


def test_a_team_file_that_is_a_link_is_refused_and_makes_small_tasks_strict(
    tmp_path: Path, home: Path
) -> None:
    target = write(tmp_path / "elsewhere.toml", '[settings]\nsmall-tasks = "short"\n')
    project = tmp_path / "project"
    (project / ".ai").mkdir(parents=True)
    try:
        (project / ".ai" / "team-kit.toml").symlink_to(target)
    except OSError:
        pytest.skip("no right to make links on this machine")
    found = settings.load_settings(str(project))
    assert found.problems == [
        ".ai/team-kit.toml: is a link; only the file itself is read"
    ]
    assert found.value("small-tasks", "short") == (
        "full",
        "the team's file has a mistake",
    )
    # A person's file may be a link, as in a folder of one's own files: it is read.
    (home / ".lemmi-ai-kit.toml").symlink_to(target)
    team(tmp_path / "plain", '[settings]\nsmall-tasks = "reader"\n')
    found = settings.load_settings(str(tmp_path / "plain"))
    assert (found.problems, found.value("small-tasks")) == ([], ("short", "yours"))


@pytest.mark.parametrize(
    ("body", "line"),
    [
        ('[settings]\nlocked = [\n  "small-tasks",\n]\nsmall-tasks = "r"\n', 5),
        ('[settings]\nlocked = [\n  "small-tasks"]\nsmall-tasks = "r"\n', 4),
        ('settings = {small-tasks = "r"}\n', 1),
        ('settings = {locked = ["small-tasks"], small-tasks = "r"}\n', 1),
        ('settings.small-tasks = "r"\n', 1),
        ('[settings]\n"small-tasks" = "r"\n', 2),
    ],
)
def test_the_line_named_is_that_of_the_key_never_a_value_in_a_list_above_it(
    tmp_path: Path, body: str, line: int
) -> None:
    team(tmp_path, body)
    found = settings.load_settings(str(tmp_path))
    assert found.problems == [f".ai/team-kit.toml, line {line}: 'small-tasks' {TAKES}"]


def test_the_teams_commands_read_the_same_values_with_and_without_the_table(
    tmp_path: Path,
) -> None:
    head = 'release = "1.6.0"\npacks = ["python"]\ndocs-home = "handbook"\n'
    plain, table = tmp_path / "plain", tmp_path / "table"
    team(plain, head)
    team(table, f'{head}\n[settings]\nsmall-tasks = "reader"\nrisk-paths = ["app"]\n')
    assert team_project.read_team_kit(table) == team_project.read_team_kit(plain)


# --- paths: a folder or a file, and `*` --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pattern", "path", "found"),
    [
        ("prompts", "prompts/a.yaml", True),
        ("prompts/", "prompts/x/b.md", True),
        ("./prompts", "prompts/a.yaml", True),
        ("prompts", "app/prompts/a.yaml", False),
        ("prompts", "prompts2/a.yaml", False),
        ("**/prompts/*.yaml", "app/prompts/a.yaml", True),
        ("**/prompts/*.yaml", "prompts/x/a.yaml", True),
        ("**/prompts/*.yaml", "prompts/a.md", False),
        ("*Token*", "Core/TokenService.cs", True),
        ("*Token*", "core/session.py", False),
        ("app/session/s.py", "APP/Session/S.py", True),
        ("ab*ba", "aba", False),
        ("a*b*c", "aXbYc", True),
        ("*a*a*", "a", False),
        ("*.yaml", ".yaml", True),
        ("**/**/*.yaml", "a/b/c.yaml", True),
    ],
)
def test_a_pattern_finds_its_file_or_folder_and_a_star_is_any_text(
    pattern: str, path: str, found: bool
) -> None:
    assert settings.settings_match(path, pattern) is found
    assert load(REVIEW_WEIGHT).settings_match(path, pattern) is found


def test_a_pattern_with_many_stars_ends_at_once_in_both_copies() -> None:
    # Run apart, so that a match that backtracks fails by the time limit instead of hanging.
    script = (
        "import importlib.util, sys\n"
        "from lemmi_ai_kit import settings\n"
        "spec = importlib.util.spec_from_file_location('copy', sys.argv[1])\n"
        "module = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(module)\n"
        "path = 'app/' + 'deep/' * 28 + 'file.txt'\n"
        "cases = [(path, '**/' * 6 + '*.yaml'), ('a' * 40, '*a' * 12 + '*b')]\n"
        "print([f(p, c) for f in (settings.settings_match, module.settings_match)"
        " for p, c in cases])\n"
    )
    done = subprocess.run(
        [sys.executable, "-B", "-c", script, str(REPO_ROOT / REVIEW_WEIGHT)],
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert (done.returncode, done.stdout) == (0, "[False, False, False, False]\n"), (
        done.stderr
    )


# --- the command ----------------------------------------------------------------------------------


def git(folder: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=folder,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def snapshot(*folders: Path) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for folder in folders:
        for here, _, files in os.walk(folder):
            for name in files:
                path = Path(here, name)
                found[str(path)] = path.read_bytes()
    return found


def command(project: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = main(["settings", "--project", str(project)])
    return code, capsys.readouterr().out


SHOP = """Settings of the kit in shop
  for everybody: .ai/team-kit.toml
  only for you, in every project: ~/.lemmi-ai-kit.toml

small-tasks = reader   (the team's, locked; your own, short, does not count)
  what a finished small task owes: short, a second reader where the change is risky; reader, always one; full, that and the full closing review
risk-paths = app/session (files: 1), **/*Token* (files: 1)   (the team's)
  a small task that touches one owes a second reader
remind-lessons = 40   (yours)
  a line at the start of a session when more lessons than this wait
remind-retrospective = not set   (the kit's own; .ai/drain-nudge-hook.json decides)
  a line at the start of a session when the last retrospective is this old, or there is none
close-steps = prompts/ (files: 3)   (the team's)
  the closing lines of a finished task show the sentence when it touches one of the paths

Decided elsewhere, shown only:
  AGENTS.md: Test command, Tests in CI (an agent reads these; nothing enforces them)

To change one: a line below [settings] in one of the two files, such as small-tasks = "reader".
"""
BARE = """Settings of the kit in bare
  for everybody: .ai/team-kit.toml
  only for you, in every project: ~/.lemmi-ai-kit.toml

small-tasks = short   (the kit's own; but AGENTS.md says that the short way is off, and that counts more)
  what a finished small task owes: short, a second reader where the change is risky; reader, always one; full, that and the full closing review
risk-paths = not set   (the kit's own)
  a small task that touches one owes a second reader
remind-lessons = not set   (the kit's own; .ai/drain-nudge-hook.json decides)
  a line at the start of a session when more lessons than this wait
remind-retrospective = not set   (the kit's own; .ai/drain-nudge-hook.json decides)
  a line at the start of a session when the last retrospective is this old, or there is none
close-steps = not set   (the kit's own)
  the closing lines of a finished task show the sentence when it touches one of the paths

Decided elsewhere, shown only:
  .ai/drain-nudge-hook.json: on

To change one: a line below [settings] in one of the two files, such as small-tasks = "reader".
"""
BROKEN = """Settings of the kit in broken
  for everybody: .ai/team-kit.toml
  only for you, in every project: ~/.lemmi-ai-kit.toml

Does not count: .ai/team-kit.toml, line 3: 'Settings' is not known here

small-tasks = full   (the team's file has a mistake)
  what a finished small task owes: short, a second reader where the change is risky; reader, always one; full, that and the full closing review
risk-paths = ap/session (no such file in this repository)   (the team's)
  a small task that touches one owes a second reader
remind-lessons = not set   (the kit's own; .ai/drain-nudge-hook.json decides)
  a line at the start of a session when more lessons than this wait
remind-retrospective = not set   (the kit's own; .ai/drain-nudge-hook.json decides)
  a line at the start of a session when the last retrospective is this old, or there is none
close-steps = not set   (the kit's own)
  the closing lines of a finished task show the sentence when it touches one of the paths

To change one: a line below [settings] in one of the two files, such as small-tasks = "reader".
"""


def test_the_command_prints_the_three_examples_and_writes_nothing(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shop, bare, broken = tmp_path / "shop", tmp_path / "bare", tmp_path / "broken"
    for folder in (shop, bare, broken):
        folder.mkdir()
        git(folder, "init", "-q")
    write(shop / "app" / "session" / "s.py", "x\n")
    write(shop / "core" / "TokenService.cs", "x\n")
    for name in ("a.yaml", "b.yaml", "x/c.md"):
        write(shop / "prompts" / name, "x\n")
    team(
        shop,
        'release = "1.6.0"\n\n[settings]\nsmall-tasks = "reader"\n'
        'risk-paths = ["app/session", "**/*Token*"]\nlocked = ["small-tasks"]\n\n'
        '[[settings.close-steps]]\nwhen = ["prompts/"]\n'
        'do = "Run the project skill review-prompts on the changed templates."\n',
    )
    write(shop / "AGENTS.md", "- Test command: uv run pytest\n- **Tests in CI:** all\n")
    write(bare / ".ai" / "drain-nudge-hook.json", '{"enabled": true}\n')
    write(
        bare / "AGENTS.md",
        "# Rules\n\n**The short way for small tasks is off.** Every task.\n",
    )
    team(
        broken,
        'release = "1.6.0"\n\n[Settings]\nsmall-tasks = "reader"\n\n[settings]\nrisk-paths = ["ap/session"]\n',
    )
    expected = {
        shop: (SHOP, '[settings]\nsmall-tasks = "short"\nremind-lessons = 40\n'),
        bare: (BARE, None),
        broken: (BROKEN, None),
    }
    for project, (text, own) in expected.items():
        if own is None:
            (home / ".lemmi-ai-kit.toml").unlink(missing_ok=True)
        else:
            person(home, own)
        before = snapshot(project, home)
        code, out = command(project, capsys)
        assert (code, out) == (1 if project == broken else 0, text)
        assert snapshot(project, home) == before


def test_a_label_in_a_code_block_is_not_shown_and_nothing_decided_elsewhere_leaves_the_part_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(
        tmp_path / "AGENTS.md",
        "```text\nTest command: make test\n```\n\nPrompt folders: prompts/\n",
    )
    _, out = command(tmp_path, capsys)
    assert out.splitlines()[-4:-2] == [
        "Decided elsewhere, shown only:",
        "  AGENTS.md: Prompt folders (a finished small task that touches one owes a second reader)",
    ]
    write(tmp_path / "AGENTS.md", "```text\nTest command: make test\n```\n")
    code, out = command(tmp_path, capsys)
    assert code == 0
    assert "Decided elsewhere" not in out


def test_in_a_listed_service_the_command_reads_its_team_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = specs_team_layout(tmp_path)
    specs, orders = ws / "specs", ws / "orders"
    team(specs, '[settings]\nsmall-tasks = "full"\n')
    code, out = command(orders, capsys)
    lines = out.splitlines()
    assert code == 0
    assert lines[:3] == [
        "Settings of the kit in specs",
        f"  kit project: {specs} (team project of service orders)",
        "  for everybody: .ai/team-kit.toml",
    ]
    assert "small-tasks = full   (the team's)" in lines
    assert not (orders / ".ai").exists()


def test_a_persons_value_that_counts_names_the_teams(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team(tmp_path, '[settings]\nsmall-tasks = "reader"\n')
    person(home, '[settings]\nsmall-tasks = "full"\n')
    _, out = command(tmp_path, capsys)
    assert (
        "small-tasks = full   (yours; the team's file says reader)" in out.splitlines()
    )


# --- the closing lines ----------------------------------------------------------------------------


def seeded(tmp_path: Path, name: str = "repo", team_text: str | None = None) -> Path:
    """A clone `name` of a bare origin whose main holds `base.txt` and `.ai/README.md`, and the
    team's file when it is given, on the branch `work`."""
    seed = tmp_path / f"{name}-seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    git(seed, "config", "user.name", "fixture")
    git(seed, "config", "user.email", "fixture@example.invalid")
    write(seed / "base.txt", "base\n")
    write(seed / ".ai" / "README.md", "kit files\n")
    if team_text is not None:
        team(seed, team_text)
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "base")
    git(tmp_path, "clone", "-q", "--bare", str(seed), f"{name}-origin.git")
    git(tmp_path, "clone", "-q", f"{name}-origin.git", name)
    root = tmp_path / name
    git(root, "config", "user.name", "fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    write(root / ".git" / "info" / "exclude", ".ai/tmp/\n")
    git(root, "switch", "-q", "-c", "work")
    return root


def lines_into(root: Path, relative: str, count: int) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.writelines(f"line {n}\n" for n in range(count))


def commit(root: Path) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "work")


def close(folder: Path, *flags: str) -> list[str]:
    """The lines of `close_state.py --finished`, the last one cut after its answer; the line on the
    list of open faults (test_close_state_faults.py) is checked to be there and left out, as are the
    lines on the checks (test_close_state_checks.py)."""
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            str(CLOSE_STATE),
            "--slug",
            SLUG,
            "--no-fetch",
            "--finished",
            *flags,
        ],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)
    lines = done.stdout.splitlines()
    assert lines[-1].startswith("Safe to close: "), done.stdout
    assert lines[-2].startswith(("Faults: ", "Project step (")), done.stdout
    lines = [line for line in lines if not line.startswith(("Faults: ", "Checks"))]
    answer = "no" if lines[-1].startswith("Safe to close: no - ") else "yes"
    return [*lines[:-1], answer]


def owed(why: str, report: str = REPORT) -> str:
    return f"Reader: owed ({why}) by a fresh agent, no report at {report}"


def changed(root: Path, kind: str) -> None:
    """One of six finished changes, from harmless to one with a spec."""
    if kind == "harmless":
        lines_into(root, "src/app.py", 2)
    elif kind == "hook":
        lines_into(root, ".githooks/pre-commit", 2)
    elif kind == "101 lines":
        lines_into(root, "src/app.py", 101)
    elif kind == "only tests":
        lines_into(root, "tests/test_app.py", 5)
    elif kind == "300 lines":
        lines_into(root, "src/app.py", 300)
    else:
        lines_into(root, "src/app.py", 2)
        write(root / ".specs" / SLUG / "spec.md", "# Spec\n")
    commit(root)


KINDS = {
    "harmless": None,
    "hook": "hooks: .githooks/pre-commit",
    "101 lines": "101 lines",
    "only tests": "only tests",
    "300 lines": "300 lines",
    "spec": None,
}


@pytest.mark.parametrize("value", ["short", "reader", "full"])
@pytest.mark.parametrize("kind", list(KINDS))
def test_small_tasks_adds_a_reader_and_the_full_review_and_never_takes_one_away(
    tmp_path: Path, kind: str, value: str
) -> None:
    root = seeded(tmp_path, team_text=f'[settings]\nsmall-tasks = "{value}"\n')
    changed(root, kind)
    found = close(root, "--paths", ".")
    size = [line for line in found if line.startswith("Size: ")]
    if kind == "spec":
        assert found == ["yes"]
        return
    kit = KINDS[kind]
    expected: list[str] = []
    if value == "full":
        expected.append(f"Setting (repo): small-tasks = full (the team's). {OWED}")
    expected += size
    why = kit or (None if value == "short" else f"small-tasks = {value}, the team's")
    if why is not None:
        expected.append(owed(why))
    expected.append("no" if why is not None else "yes")
    assert found == expected
    assert (kind == "300 lines") == bool(size)


@pytest.mark.parametrize(
    ("team_text", "own", "expected"),
    [
        (
            'small-tasks = "reader"',
            "short",
            [
                "Setting (repo): small-tasks = short (yours; the team's file says reader)",
                "yes",
            ],
        ),
        (
            'small-tasks = "full"',
            "short",
            [
                "Setting (repo): small-tasks = short (yours; the team's file says full)",
                "yes",
            ],
        ),
        (
            'small-tasks = "short"',
            "full",
            [
                f"Setting (repo): small-tasks = full (yours). {OWED}",
                owed("small-tasks = full, yours"),
                "no",
            ],
        ),
        (
            'small-tasks = "full"\nlocked = ["small-tasks"]',
            "short",
            [
                f"Setting (repo): small-tasks = full (the team's). {OWED}",
                owed("small-tasks = full, the team's"),
                "no",
            ],
        ),
    ],
)
def test_a_persons_value_that_asks_for_less_is_named_with_the_teams(
    tmp_path: Path, home: Path, team_text: str, own: str, expected: list[str]
) -> None:
    root = seeded(tmp_path, team_text=f"[settings]\n{team_text}\n")
    person(home, f'[settings]\nsmall-tasks = "{own}"\n')
    changed(root, "harmless")
    assert close(root, "--paths", ".") == expected


def test_risk_paths_owe_a_reader_after_the_kits_own_list(tmp_path: Path) -> None:
    text = '[settings]\nrisk-paths = ["app/session", "*Token*", ".githooks"]\n'
    root = seeded(tmp_path, team_text=text)
    lines_into(root, "app/session/s.py", 2)
    commit(root)
    assert close(root, "--paths", ".") == [owed("risk-paths: app/session/s.py"), "no"]
    lines_into(
        root, ".githooks/pre-commit", 2
    )  # a hook too: the kit's list comes first
    commit(root)
    assert close(root, "--paths", ".") == [owed("hooks: .githooks/pre-commit"), "no"]


def test_risk_paths_see_a_new_file_and_a_deleted_one_given_as_task_paths(
    tmp_path: Path,
) -> None:
    root = seeded(tmp_path, team_text='[settings]\nrisk-paths = ["*Token*"]\n')
    changed(root, "harmless")
    write(root / "Core" / "TokenService.cs", "x\n")  # new, git does not hold it yet
    found = close(root, "--paths", "src", "Core/TokenService.cs")
    assert found[0] == owed("risk-paths: Core/TokenService.cs")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "token")
    git(root, "push", "-q", "origin", "work:main")
    changed(root, "harmless")
    git(root, "rm", "-q", "Core/TokenService.cs")  # deleted, the removal not committed
    found = close(root, "--paths", "src", "Core/TokenService.cs")
    assert found[0] == owed("risk-paths: Core/TokenService.cs")


def test_a_change_of_the_teams_file_owes_a_reader_without_any_setting(
    tmp_path: Path,
) -> None:
    root = seeded(tmp_path)
    team(root, 'release = "1.6.0"\n')
    commit(root)
    assert close(root, "--paths", ".") == [
        owed("the team's settings: .ai/team-kit.toml"),
        "no",
    ]


def test_a_change_of_the_teams_file_outside_the_task_paths_owes_a_reader(
    tmp_path: Path,
) -> None:
    root = seeded(tmp_path, team_text='[settings]\nsmall-tasks = "full"\n')
    changed(root, "harmless")
    team(root, '[settings]\nsmall-tasks = "short"\n')  # lowered, not committed
    reader = [owed("the team's settings: .ai/team-kit.toml"), "no"]
    assert close(root, "--paths", "src") == reader
    commit(root)  # lowered on the branch since the base
    assert close(root, "--paths", "src") == reader
    git(root, "rm", "-q", ".ai/team-kit.toml")  # taken away, the removal committed
    commit(root)
    assert close(root, "--paths", "src") == reader
    other = seeded(tmp_path, "other")
    changed(other, "harmless")
    team(other, '[settings]\nsmall-tasks = "short"\n')  # new, git does not hold it yet
    assert close(other, "--paths", "src") == reader


def test_a_change_of_the_teams_file_owes_a_reader_where_the_task_paths_never_count(
    tmp_path: Path,
) -> None:
    """Task paths that name only files that never count ask git nothing for the size; the team's
    file changed beside them is still asked for."""
    root = seeded(tmp_path, team_text='[settings]\nrisk-paths = ["app/session"]\n')
    write(root / "tasks" / "FEATURE-x.md", "# Task\n")
    commit(root)
    assert close(root, "--paths", "tasks")[-1] == "yes"
    team(root, "[settings]\n")  # a path taken away, not committed
    assert close(root, "--paths", "tasks") == [
        owed("the team's settings: .ai/team-kit.toml"),
        "no",
    ]


def test_without_a_known_default_branch_a_change_of_the_teams_file_that_is_not_committed_owes_a_reader(
    tmp_path: Path,
) -> None:
    """Task paths that are only files that never count, in a repository whose `origin/HEAD` git
    does not know, as after `git init` and a first push."""
    root = seeded(tmp_path, team_text='[settings]\nrisk-paths = ["app/session"]\n')
    git(root, "remote", "set-head", "origin", "--delete")
    write(root / "CHANGELOG.md", "# Changes\n")
    commit(root)
    assert close(root, "--paths", "CHANGELOG.md") == ["yes"]
    reader = owed("the team's settings: .ai/team-kit.toml")
    team(root, "[settings]\n")  # a path taken away, not committed
    assert close(root, "--paths", "CHANGELOG.md") == [reader, "no"]
    git(root, "rm", "-q", "-f", ".ai/team-kit.toml")  # taken away, not committed
    assert close(root, "--paths", "CHANGELOG.md") == [reader, "no"]
    git(root, "restore", "--staged", "--worktree", ".ai/team-kit.toml")
    team(root / "apps" / "web", "[settings]\n")  # new, in a folder below
    assert close(root, "--paths", "CHANGELOG.md") == [
        UNREAD,  # those of the root, for the new file in the folder
        owed("the team's settings: apps/web/.ai/team-kit.toml"),
        "no",
    ]
    (root / "apps" / "web" / ".ai" / "team-kit.toml").unlink()
    team(root, "[settings]\n")
    commit(root)  # committed: not seen without a base ("Not seen" in settings.md)
    assert close(root, "--paths", "CHANGELOG.md") == ["yes"]
    found = close(root, "--paths", "CHANGELOG.md", "--base", "main")
    assert found[-2:] == [reader, "no"]


def test_a_teams_file_not_committed_counts_where_the_size_cannot_be_measured(
    tmp_path: Path,
) -> None:
    root = seeded(tmp_path, team_text='[settings]\nrisk-paths = ["app/session"]\n')
    git(root, "remote", "set-head", "origin", "--delete")
    changed(root, "harmless")
    found = close(root, "--paths", "src")
    assert found[0].startswith("Size: could not measure: "), found
    assert found[1:] == [owed("not measured"), "no"]
    passed_before(root / REPORT, root / "src" / "app.py")
    assert close(root, "--paths", "src")[-2:] == [f"Reader: pass ({REPORT})", "yes"]
    team(root, "[settings]\n")  # a path taken away after the pass, not committed
    assert close(root, "--paths", "src")[-2:] == [
        "Reader: the report is older than the last change (.ai/team-kit.toml)",
        "no",
    ]
    (root / REPORT).unlink()
    assert close(root, "--paths", "src")[-2:] == [
        owed("the team's settings: .ai/team-kit.toml"),
        "no",
    ]


def test_a_folder_given_as_a_repository_takes_no_change_of_the_repository_around_it(
    tmp_path: Path,
) -> None:
    """Git run in a folder that is no repository answers for the one around it."""
    root = seeded(tmp_path)
    team(root / "apps" / "web", "[settings]\n")  # not committed
    found = close(root, "--repo", "apps/web", "--paths", ".")
    assert found[-2].startswith("Reader: owed (not measured) by a fresh agent"), found
    assert found[-1] == "no"


@pytest.mark.parametrize("path", ["src", "CHANGELOG.md"])
def test_a_git_status_that_fails_for_the_teams_file_keeps_the_closing_line(
    tmp_path: Path, path: str
) -> None:
    """Replaced to prove the guard bites: the call that asks for the uncommitted team's file."""
    root = seeded(tmp_path)
    git(root, "remote", "set-head", "origin", "--delete")
    changed(root, "harmless")
    write(root / "CHANGELOG.md", "# Changes\n")
    commit(root)
    script = write(
        tmp_path / "failing.py",
        f"""import sys
sys.path.insert(0, {str(CLOSE_STATE.parent)!r})
import close_state, review_weight
def fail(folder):
    raise review_weight.Unmeasured("git status failed: planted")
review_weight.uncommitted_team_file_changes = fail
sys.exit(close_state.main(sys.argv[1:]))
""",
    )
    asked = ["--slug", SLUG, "--no-fetch", "--finished", "--paths", path]
    done = subprocess.run(
        [sys.executable, "-B", str(script), *asked],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)
    size, *checks, reader, faults, last = done.stdout.splitlines()
    assert size.startswith("Size: could not measure: ")
    # one on the missing checks: where nothing shows what differs, the task paths stand for the change
    assert [line[:8] for line in checks] == ["Checks: "]
    assert reader == owed("not measured")
    assert faults.startswith("Faults: no list at "), done.stdout
    assert last.startswith("Safe to close: no - "), done.stdout


def with_origin(root: Path, outside: Path) -> None:
    """Commits all of the repository `root` on `main`, pushes it to a bare origin in `outside`,
    and goes on on the branch `work`."""
    git(root, "config", "user.name", "fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "branch", "-M", "main")
    bare = outside / f"{root.name}-origin.git"
    git(outside, "init", "-q", "--bare", str(bare))
    git(root, "remote", "add", "origin", str(bare))
    git(root, "push", "-q", "origin", "main")
    git(root, "fetch", "-q", "origin")
    git(root, "remote", "set-head", "origin", "main")
    git(root, "switch", "-q", "-c", "work")


def test_a_change_of_the_team_projects_file_owes_a_reader_at_a_close_in_a_service(
    tmp_path: Path,
) -> None:
    ws = specs_team_layout(tmp_path)
    specs, orders = ws / "specs", ws / "orders"
    team(specs, '[settings]\nsmall-tasks = "full"\n')
    for root in (specs, orders):
        with_origin(root, tmp_path)
    changed(orders, "harmless")
    strict = close(orders, "--paths", "src")
    assert strict[0] == f"Setting (specs): small-tasks = full (the team's). {OWED}"
    assert strict[-1] == "no"
    reader = (
        "Reader: owed (the team's settings: specs/.ai/team-kit.toml) by a fresh agent"
    )
    team(specs, '[settings]\nsmall-tasks = "short"\n')  # lowered, not committed
    found = close(orders, "--paths", "src")
    assert (found[0].startswith(reader), found[-1]) == (True, "no"), found
    commit(specs)  # lowered on the team project's branch since its base
    found = close(orders, "--paths", "src")
    assert (found[0].startswith(reader), found[-1]) == (True, "no"), found
    git(specs, "rm", "-q", ".ai/team-kit.toml")  # taken away, the removal committed
    commit(specs)
    found = close(orders, "--paths", "src")
    assert (found[0].startswith(reader), found[-1]) == (True, "no"), found
    git(specs, "push", "-q", "origin", "work:main")  # merged: no change of this task
    git(specs, "fetch", "-q", "origin")
    assert close(orders, "--paths", "src") == ["yes"]


def test_a_mistake_in_the_teams_file_makes_small_tasks_strict_and_a_persons_only_that_line(
    tmp_path: Path, home: Path
) -> None:
    root = seeded(tmp_path, team_text='[settings]\nsmall-tasks = "light"\n')
    person(home, '[settings]\nsmall-tasks = "short"\n')
    changed(root, "harmless")
    assert close(root, "--paths", ".") == [
        f"Setting (repo): does not count: .ai/team-kit.toml, line 2: 'small-tasks' {TAKES}",
        f"Setting (repo): small-tasks = full (the team's file has a mistake). {OWED}",
        owed("small-tasks = full, the team's file has a mistake"),
        "no",
    ]
    other = seeded(tmp_path, "other", team_text='[settings]\nsmall-tasks = "reader"\n')
    person(home, '[settings]\nsmall-tasks = "short"\nrisk-paths = ["src"]\n')
    changed(other, "harmless")
    assert close(other, "--paths", ".") == [
        "Setting (other): does not count: ~/.lemmi-ai-kit.toml, line 3: 'risk-paths' is not known here",
        "Setting (other): small-tasks = short (yours; the team's file says reader)",
        "yes",
    ]


def test_two_repositories_count_a_full_from_either_and_each_path_only_in_its_own(
    tmp_path: Path,
) -> None:
    first = seeded(
        tmp_path,
        "first",
        team_text='[settings]\nsmall-tasks = "reader"\nrisk-paths = ["only"]\n',
    )
    second = seeded(tmp_path, "second", team_text='[settings]\nsmall-tasks = "full"\n')
    changed(first, "harmless")
    lines_into(second, "only/x.py", 2)
    commit(second)
    found = close(
        tmp_path, "--repo", "first", "--paths", ".", "--repo", "second", "--paths", "."
    )
    assert found == [
        f"Setting (second): small-tasks = full (the team's). {OWED}",
        owed("small-tasks = reader, the team's", f"first/{REPORT}"),
        "no",
    ]


def test_without_a_line_of_ours_the_closing_lines_are_those_without_settings(
    tmp_path: Path, home: Path
) -> None:
    plain = seeded(tmp_path, "plain")
    kept = seeded(tmp_path, "kept", team_text='release = "1.6.0"\npacks = ["python"]\n')
    person(home, "[settings]\n")
    for root in (plain, kept):
        changed(root, "hook")
    for flags in (("--finished",), ()):
        outputs: list[str] = []
        for root in (plain, kept):
            done = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(CLOSE_STATE),
                    "--slug",
                    SLUG,
                    "--no-fetch",
                    "--paths",
                    ".",
                    *flags,
                ],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            outputs.append(done.stdout.replace(root.name, "<repo>"))
        assert outputs[0] == outputs[1]
        assert "Setting" not in outputs[0]


# --- the project's own close steps ----------------------------------------------------------------


def step(when: str, do: str) -> str:
    return f'\n[[settings.close-steps]]\nwhen = ["{when}"]\ndo = "{do}"\n'


def said(where: str, do: str) -> str:
    return f"Project step ({where}): {do} Say what came of it."


REVIEW = "Run the project skill review-prompts."


def test_a_close_step_prints_its_sentence_once_for_the_files_it_matches(
    tmp_path: Path,
) -> None:
    text = f"[settings]\n{step('prompts/', REVIEW)}"
    none = seeded(tmp_path, "none", team_text=text)
    changed(none, "harmless")
    one = seeded(tmp_path, "one", team_text=text)
    lines_into(one, "prompts/a.yaml", 2)
    commit(one)
    three = seeded(tmp_path, "three", team_text=text)
    for name in ("prompts/a.yaml", "prompts/b.yaml", "prompts/x/c.md"):
        lines_into(three, name, 1)
    commit(three)
    two = seeded(
        tmp_path,
        "two",
        team_text=f"[settings]\n{step('prompts', REVIEW)}{step('*.yaml', 'Lint it.')}",
    )
    lines_into(two, "prompts/a.yaml", 2)
    commit(two)

    assert close(none, "--paths", ".") == ["yes"]
    assert close(one, "--paths", ".") == [said("prompts/a.yaml", REVIEW), "yes"]
    assert close(three, "--paths", ".") == [
        said("prompts/a.yaml and 2 more", REVIEW),
        "yes",
    ]
    assert close(two, "--paths", ".") == [
        said("prompts/a.yaml", REVIEW),
        said("prompts/a.yaml", "Lint it."),
        "yes",
    ]


def test_a_close_step_comes_right_above_the_last_line_and_changes_no_other(
    tmp_path: Path,
) -> None:
    root = seeded(
        tmp_path, team_text=f"[settings]\n{step('.githooks', 'Run the hook check.')}"
    )
    changed(root, "hook")
    assert close(root, "--paths", ".") == [
        owed("hooks: .githooks/pre-commit"),
        said(".githooks/pre-commit", "Run the hook check."),
        "no",
    ]
    spec = seeded(tmp_path, "spec", team_text=f"[settings]\n{step('src', REVIEW)}")
    changed(spec, "spec")
    assert close(spec, "--paths", ".") == [said("src/app.py", REVIEW), "yes"]


def test_a_close_step_runs_nothing_and_says_nothing_without_finished(
    tmp_path: Path,
) -> None:
    root = seeded(
        tmp_path, team_text=f"[settings]\n{step('src', 'touch made-by-a-step.txt')}"
    )
    changed(root, "harmless")
    assert close(root, "--paths", ".") == [
        said("src/app.py", "touch made-by-a-step.txt"),
        "yes",
    ]
    assert not (root / "made-by-a-step.txt").exists()
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            str(CLOSE_STATE),
            "--slug",
            SLUG,
            "--no-fetch",
            "--paths",
            ".",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    assert "Project step" not in done.stdout
    assert done.stdout.splitlines()[-1].startswith("Safe to close: ")


def test_a_close_step_of_each_repository_sees_only_its_own_files(
    tmp_path: Path,
) -> None:
    first = seeded(tmp_path, "first", team_text=f"[settings]\n{step('a', 'Do A.')}")
    second = seeded(tmp_path, "second", team_text=f"[settings]\n{step('b', 'Do B.')}")
    for root, names in ((first, ("a/x.py", "b/y.py")), (second, ("a/w.py", "b/z.py"))):
        for name in names:
            lines_into(root, name, 1)
        commit(root)
    found = close(
        tmp_path, "--repo", "first", "--paths", ".", "--repo", "second", "--paths", "."
    )
    assert found == [
        said("first/a/x.py", "Do A."),
        said("second/b/z.py", "Do B."),
        "yes",
    ]


def test_a_change_of_a_team_file_in_a_folder_below_owes_a_reader_too(
    tmp_path: Path,
) -> None:
    root = seeded(tmp_path)
    changed(root, "harmless")
    team(root / "services" / "billing", '[settings]\nsmall-tasks = "short"\n')
    commit(root)
    assert close(root, "--paths", "src") == [
        owed("the team's settings: services/billing/.ai/team-kit.toml"),
        "no",
    ]


def passed_before(report: Path, *changed_files: Path) -> None:
    """A reader's pass at `report`, written after each of `changed_files` and before now."""
    then = time.time() - 100
    for path in changed_files:
        os.utime(path, (then - 100, then - 100))
    names = ", ".join(path.name for path in changed_files)
    write(report, f"{names}: read.\nVerdict: pass\n")
    os.utime(report, (then, then))


def test_a_change_of_the_teams_file_after_the_readers_pass_makes_the_report_too_old(
    tmp_path: Path,
) -> None:
    root = seeded(tmp_path, team_text='[settings]\nsmall-tasks = "reader"\n')
    changed(root, "harmless")
    passed_before(root / REPORT, root / "src" / "app.py")
    assert close(root, "--paths", "src")[-1] == "yes"
    team(root, '[settings]\nsmall-tasks = "short"\n')  # lowered after the pass
    commit(root)
    assert close(root, "--paths", "src")[-2:] == [
        "Reader: the report is older than the last change (.ai/team-kit.toml)",
        "no",
    ]
    ws = specs_team_layout(tmp_path / "team")
    specs, orders = ws / "specs", ws / "orders"
    team(specs, '[settings]\nsmall-tasks = "reader"\n')
    for repository in (specs, orders):
        with_origin(repository, tmp_path)
    changed(orders, "harmless")
    passed_before(specs / REPORT, orders / "src" / "app.py")
    assert close(orders, "--paths", "src")[-1] == "yes"
    team(
        specs, '[settings]\nsmall-tasks = "short"\n'
    )  # lowered after the pass, not committed
    assert close(orders, "--paths", "src")[-2:] == [
        "Reader: the report is older than the last change (specs/.ai/team-kit.toml)",
        "no",
    ]


def test_task_paths_that_did_not_change_are_not_matched_by_a_path_of_the_team(
    tmp_path: Path,
) -> None:
    root = seeded(tmp_path, team_text='[settings]\nrisk-paths = ["prompts"]\n')
    write(root / "prompts" / "a.md", "a prompt\n")
    commit(root)
    git(root, "push", "-q", "origin", "work:main")
    changed(root, "harmless")
    assert close(root, "--paths", "src", "prompts") == ["yes"]
    lines_into(root, "prompts/a.md", 1)
    commit(root)
    assert close(root, "--paths", "src", "prompts") == [
        owed("risk-paths: prompts/a.md"),
        "no",
    ]


def test_a_teams_file_lowered_with_the_work_on_main_and_pushed_owes_a_reader(
    tmp_path: Path,
) -> None:
    locked = 'locked = ["small-tasks"]\n'
    root = seeded(tmp_path, team_text=f'[settings]\nsmall-tasks = "full"\n{locked}')
    git(root, "switch", "-q", "main")
    write(root / "app" / "a.py", "a = 1\n")
    commit(root)
    git(root, "push", "-q", "origin", "main")
    started = subprocess.run(
        [sys.executable, "-B", str(REPO_ROOT / REVIEW_WEIGHT), "start", "--slug", SLUG],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert started.returncode == 0, (started.stdout, started.stderr)
    # Lowered in the commit of the work itself.
    team(root, f'[settings]\nsmall-tasks = "short"\n{locked}')
    write(root / "app" / "a.py", "a = 2\n")
    commit(root)
    git(root, "push", "-q", "origin", "main")
    lines = close(root, "--paths", "app/a.py")
    assert owed("the team's settings: .ai/team-kit.toml") in lines, lines
    assert lines[-1] == "no", lines


def test_in_a_service_with_its_own_ai_folder_the_close_and_the_command_name_the_unread_settings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = specs_team_layout(tmp_path)
    specs, orders = ws / "specs", ws / "orders"
    team(specs, '[settings]\nsmall-tasks = "full"\nlocked = ["small-tasks"]\n')
    for repository in (specs, orders):
        with_origin(repository, tmp_path)
    changed(orders, "harmless")
    assert close(orders, "--paths", "src")[-1] == "no"
    (orders / ".ai").mkdir()  # the service becomes a project of its own
    assert close(orders, "--paths", "src") == [
        "Setting (orders): the settings of the team project specs do not count here, "
        "because orders has an .ai/ folder of its own",
        "yes",
    ]
    code, out = command(orders, capsys)
    assert code == 0
    assert out.splitlines()[:2] == [
        "Settings of the kit in orders",
        f"  the settings of the team project {specs} do not count here, because this "
        "project has an .ai/ folder of its own",
    ]
    team(specs, 'release = "1.6.0"\n')  # no setting there: nothing to say
    assert close(orders, "--paths", "src") == ["yes"]


def test_a_change_of_the_team_projects_file_counts_where_its_branch_shares_no_commit_with_main(
    tmp_path: Path,
) -> None:
    """`git merge-base` fails there, as in a shallow clone whose two branches moved apart."""
    ws = specs_team_layout(tmp_path)
    specs, orders = ws / "specs", ws / "orders"
    team(specs, '[settings]\nrisk-paths = ["app/session"]\n')
    for root in (specs, orders):
        with_origin(root, tmp_path)
    git(specs, "switch", "-q", "--orphan", "apart")
    git(specs, "checkout", "-q", "main", "--", ".")
    commit(specs)
    changed(orders, "harmless")
    assert close(orders, "--paths", "src") == ["yes"]
    team(specs, "[settings]\n")  # a path taken away, not committed
    found = close(orders, "--paths", "src")
    reader = "Reader: owed (the team's settings: specs/.ai/team-kit.toml) by a fresh"
    assert (found[0].startswith(reader), found[-1]) == (True, "no"), found


FULL_WEB = f"Setting (web): small-tasks = full (the team's). {OWED}"
FULL_ROOT = f"Setting (repo): small-tasks = full (the team's). {OWED}"
FULL_READER = owed("small-tasks = full, the team's")
UNREAD = (
    "Setting (web): the settings of repo do not count here, because web has an .ai/ folder of "
    "its own"
)


def one_repository(tmp_path: Path, *full: str) -> Path:
    """`seeded` with `apps/web/`, a folder with an `.ai/` of its own, and `apps/api/`, whose `.ai/`
    holds only working files; the team's file of each place in `full` says `full`."""
    root = seeded(tmp_path)
    write(root / "apps" / "web" / ".ai" / "README.md", "kit files\n")
    write(root / "apps" / "api" / ".ai" / "tasks" / "BUG-x.md", "# Task\n")
    for place in full:
        team(root / place, '[settings]\nsmall-tasks = "full"\n')
    commit(root)
    git(root, "push", "-q", "origin", "work:main")
    return root


@pytest.mark.parametrize(
    ("full", "files", "expected"),
    [
        (["apps/web"], ["apps/web/src/a.py"], [FULL_WEB, FULL_READER, "no"]),
        (["apps/web"], ["src/a.py"], ["yes"]),
        (["apps/web"], ["apps/api/a.py"], ["yes"]),
        (["."], ["apps/web/src/a.py", "apps/web/b.py"], [UNREAD, "yes"]),
        (["."], ["apps/api/a.py"], [FULL_ROOT, FULL_READER, "no"]),
        (["."], ["apps/web/a.py", "a.py"], [FULL_ROOT, UNREAD, FULL_READER, "no"]),
        (
            [".", "apps/web"],
            ["a.py", "apps/web/a.py"],
            [FULL_ROOT, UNREAD, FULL_WEB, FULL_READER, "no"],
        ),
    ],
)
def test_in_one_repository_each_file_takes_the_settings_of_its_own_kit_project(
    tmp_path: Path, full: list[str], files: list[str], expected: list[str]
) -> None:
    root = one_repository(tmp_path, *full)
    for file in files:
        lines_into(root, file, 2)
    commit(root)
    assert close(root, "--paths", ".") == expected
    if files[0].startswith("apps/web/"):  # the same from inside the folder
        assert close(root / "apps" / "web", "--paths", *files) == expected


def test_where_nothing_differs_the_task_paths_say_which_settings_count(
    tmp_path: Path,
) -> None:
    root = one_repository(tmp_path, "apps/web")
    for file in ("CHANGELOG.md", "apps/web/CHANGELOG.md"):
        write(root / file, "# Changes\n")
    commit(root)
    git(root, "push", "-q", "origin", "work:main")
    assert close(root, "--paths", "CHANGELOG.md") == ["yes"]
    strict = [FULL_WEB, FULL_READER, "no"]
    assert close(root, "--paths", "apps/web/CHANGELOG.md") == strict


def test_settings_at_the_top_that_a_folder_leaves_unread_are_named_once_and_by_their_project(
    tmp_path: Path,
) -> None:
    root = one_repository(tmp_path)
    team(root, '[settings]\nsmall-tasks = "light"\n')  # its wish is not known
    write(root / "apps" / "web" / "CHANGELOG.md", "# Changes\n")
    commit(root)
    git(root, "push", "-q", "origin", "work:main")
    # Nothing differs: the task path lies in the folder.
    assert close(root, "--paths", "apps/web/CHANGELOG.md") == [UNREAD, "yes"]
    ws = specs_team_layout(tmp_path / "team")
    specs, orders = ws / "specs", ws / "orders"
    team(specs, '[settings]\nsmall-tasks = "full"\n')
    write(orders / "apps" / "web" / ".ai" / "README.md", "kit files\n")
    for repository in (specs, orders):
        with_origin(repository, tmp_path)
    lines_into(orders, "apps/web/a.py", 2)
    commit(orders)
    assert close(orders, "--paths", "apps") == [
        "Setting (web): the settings of the team project specs do not count here, because web has "
        "an .ai/ folder of its own",
        "yes",
    ]


def test_risk_paths_of_a_folder_with_its_own_ai_start_at_the_top_of_the_repository(
    tmp_path: Path,
) -> None:
    root = one_repository(tmp_path)
    team(root / "apps" / "web", '[settings]\nrisk-paths = ["src", "apps/web/lib"]\n')
    commit(root)
    git(root, "push", "-q", "origin", "work:main")
    lines_into(root, "apps/web/src/a.py", 2)
    commit(root)
    assert close(root, "--paths", "apps/web") == ["yes"]
    lines_into(root, "apps/web/lib/a.py", 2)
    commit(root)
    assert close(root, "--paths", "apps/web") == [
        owed("risk-paths: apps/web/lib/a.py"),
        "no",
    ]


def test_in_one_repository_each_file_brings_the_close_steps_of_its_own_kit_project(
    tmp_path: Path,
) -> None:
    root = one_repository(tmp_path)
    team(root, f"[settings]\n{step('apps', 'Do the root step.')}")
    team(
        root / "apps" / "web",
        f"[settings]\n{step('src', 'Never.')}{step('apps/web/src', 'Do the web step.')}",
    )
    commit(root)
    git(root, "push", "-q", "origin", "work:main")
    lines_into(root, "apps/web/src/a.py", 2)
    commit(root)
    web = said("apps/web/src/a.py", "Do the web step.")
    assert close(root, "--paths", ".") == [UNREAD, web, "yes"]
    lines_into(root, "apps/api/src/a.py", 2)
    write(root / ".specs" / SLUG / "spec.md", "# Spec\n")  # the steps come with one too
    commit(root)
    assert close(root, "--paths", ".") == [
        said("apps/api/src/a.py", "Do the root step."),
        web,
        "yes",
    ]


def test_a_link_and_another_repository_are_no_kit_project_of_the_place_that_holds_them(
    tmp_path: Path,
) -> None:
    """Git gives a changed link and a changed submodule as a path without a slash."""
    by_kit_project = load(str(CLOSE_STATE.relative_to(REPO_ROOT))).by_kit_project
    web = tmp_path / "apps" / "web"
    write(web / ".ai" / "README.md", "kit files\n")
    assert by_kit_project(tmp_path, ["apps/web", "a.py"], []) == [
        (web, ["apps/web"]),
        (tmp_path, ["a.py"]),
    ]
    (web / ".git").mkdir()
    assert by_kit_project(tmp_path, ["apps/web"], []) == [(tmp_path, ["apps/web"])]
    (web / ".git").rmdir()
    try:
        (tmp_path / "linked").symlink_to(web, target_is_directory=True)
    except OSError:
        return  # no right to make links on this machine
    assert by_kit_project(tmp_path, ["linked"], []) == [(tmp_path, ["linked"])]


def test_a_settings_file_nested_too_deep_to_read_keeps_the_closing_line(
    tmp_path: Path,
) -> None:
    body = f"[settings]\nrisk-paths = {'[' * 100_000}\n"
    with pytest.raises(RecursionError):
        tomllib.loads(body)
    root = seeded(tmp_path, team_text=body)
    changed(root, "harmless")
    found = close(root, "--paths", "src")
    assert found[0].startswith("Setting (repo): does not count: .ai/team-kit.toml: ")
    assert found[-1] == "no"


@pytest.mark.parametrize("kind", ["harmless", "spec"])
def test_a_team_map_that_does_not_read_keeps_the_closing_line_of_a_service(
    tmp_path: Path, kind: str
) -> None:
    ws = specs_team_layout(tmp_path)
    specs, orders = ws / "specs", ws / "orders"
    with_origin(orders, tmp_path)
    changed(orders, kind)
    map_file = specs / ".ai" / "team-map.md"
    text = map_file.read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("|--"))
    write(map_file, text.replace(row, row.removesuffix("---|"), 1))  # a cell too few
    asked = ["--slug", SLUG, "--no-fetch", "--finished", "--paths", "src"]
    done = subprocess.run(
        [sys.executable, "-B", str(CLOSE_STATE), *asked],
        cwd=orders,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)
    last = done.stdout.splitlines()[-1]
    assert last.startswith("Safe to close: no - kit project unknown: "), done.stdout


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_named_pipe_in_place_of_a_settings_file_holds_neither_the_close_nor_the_command(
    tmp_path: Path, home: Path
) -> None:
    for whose, shown in (
        ("person", "~/.lemmi-ai-kit.toml"),
        ("team", ".ai/team-kit.toml"),
    ):
        root = seeded(tmp_path, whose)
        changed(root, "harmless")
        pipe = home / ".lemmi-ai-kit.toml" if whose == "person" else root / shown
        os.mkfifo(pipe)
        for asked in (
            [
                str(CLOSE_STATE),
                "--slug",
                SLUG,
                "--no-fetch",
                "--finished",
                "--paths",
                "src",
            ],
            ["-m", "lemmi_ai_kit", "settings", "--project", str(root)],
        ):
            done = subprocess.run(
                [sys.executable, "-B", *asked],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
            )
            problem = f"{shown}: not a regular file"
            assert any(line.endswith(problem) for line in done.stdout.splitlines()), (
                whose,
                asked[0],
                done.stdout,
                done.stderr,
            )
        pipe.unlink()


def test_task_paths_that_did_not_change_bring_no_close_step_with_a_spec_or_without(
    tmp_path: Path,
) -> None:
    for kind in ("spec", "harmless"):
        root = seeded(
            tmp_path, kind, team_text=f"[settings]\n{step('prompts', REVIEW)}"
        )
        write(root / "prompts" / "a.md", "a prompt\n")
        commit(root)
        git(root, "push", "-q", "origin", "work:main")
        changed(root, kind)
        assert close(root, "--paths", "src", "prompts") == ["yes"], kind
