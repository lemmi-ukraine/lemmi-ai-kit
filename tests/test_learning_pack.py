"""Core works without the learning pack, and wishes for it.

The pack may be off or missing for any person, so whatever saves a lesson at the end of a task must run from Core alone.
"""

import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_CORE = _ROOT / "plugins" / "core"
_PACK = "lemmi-ai-kit-learning"
_CATALOGUE = _ROOT / ".claude-plugin" / "marketplace.json"
_READER = "skills/task-learnings/scripts/extract_sessions.py"
_ENTRY = """## Pitfalls

### [2026-01-02] A sample lesson
- **Context:** sample-task
- **Finding:** A sample finding.
- **Recommendation:** A sample recommendation.
"""


def _run(core: Path, *words: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", *words],
        cwd=core / "src",
        capture_output=True,
        encoding="utf-8",
    )


def test_core_asks_claude_code_to_install_the_pack_and_the_catalogue_has_it() -> None:
    manifest = json.loads(
        (_CORE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    catalogue = json.loads(_CATALOGUE.read_text(encoding="utf-8"))
    wished = manifest["optionalDependencies"]
    assert _PACK in wished
    assert set(wished) <= {row["name"] for row in catalogue["plugins"]}
    # `dependencies` would make the pack one that nobody can switch off while Core is on.
    assert "dependencies" not in manifest


def test_core_alone_names_the_store_counts_it_and_reads_sessions(
    tmp_path: Path,
) -> None:
    core = tmp_path / "core"
    shutil.copytree(_CORE, core, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    project = tmp_path / "project"
    (project / ".ai").mkdir(parents=True)
    root = ("--project", str(project))

    named = _run(core, "learnings-file", "--task", "sample-task", *root)
    assert named.returncode == 0, named.stderr
    place = Path(named.stdout.strip().splitlines()[-1])
    place = place if place.is_absolute() else project / place
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(_ENTRY, encoding="utf-8")

    listed = _run(core, "lint", "learnings", "--list-entries", *root)
    assert listed.returncode == 0, listed.stdout + listed.stderr
    assert "A sample lesson" in listed.stdout

    skill = core / "skills" / "task-learnings"
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    scripts = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/(skills/[\w./-]+\.py)", text)
    assert _READER in scripts
    assert [name for name in scripts if not (core / name).is_file()] == []
    reader = subprocess.run(
        [sys.executable, "-B", "-E", str(core / _READER), "--help"],
        capture_output=True,
        encoding="utf-8",
    )
    assert reader.returncode == 0, reader.stderr


# A skill's own test is shipped and printed with a line that runs it from the installed skill
# folder, where the other pack is not a sibling. The tests in it that read the other pack must
# skip there with their reason, and every other test must still pass.
_SHIPPED_CROSS_PACK_TESTS = (
    ("core", "skills/task-learnings/scripts/test_extract_sessions.py", "learning pack"),
    (
        "learning",
        "skills/session-retrospective/scripts/test_sweep_user_corrections.py",
        "Core",
    ),
)


@pytest.mark.parametrize(("pack", "test", "other"), _SHIPPED_CROSS_PACK_TESTS)
def test_a_shipped_test_that_reads_the_other_pack_passes_from_its_own_pack_alone(
    tmp_path: Path, pack: str, test: str, other: str
) -> None:
    installed = tmp_path / "cache" / "lemmi" / f"lemmi-ai-kit-{pack}" / "1.0.0"
    shutil.copytree(
        _ROOT / "plugins" / pack,
        installed,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "vendor"),
    )
    run = subprocess.run(
        [sys.executable, "-B", "-E", "-P", "-m", "pytest"]
        + ["-p", "no:cacheprovider", "-q", "-rs", str(installed / test)],
        cwd=installed,
        capture_output=True,
        encoding="utf-8",
    )
    tail = run.stdout[-3000:] + run.stderr[-2000:]
    assert run.returncode == 0, tail
    assert f"{other} is not beside" in run.stdout, tail


# The name through which each shipped test reads the other pack: a helper that skips outside a
# checkout, or a skip mark.
_CROSS_PACK_HELPER = {"core": "_learning_page", "learning": "_needs_extractor"}


def _tests_that_use(path: Path, helper: str) -> list[str]:
    """The test functions of `path` that name `helper`, in their body or as a decorator."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name.startswith("test_")
        and any(
            isinstance(name, ast.Name) and name.id == helper for name in ast.walk(node)
        )
    ]


@pytest.mark.parametrize(("pack", "test", "other"), _SHIPPED_CROSS_PACK_TESTS)
def test_in_the_checkout_the_shipped_tests_that_read_the_other_pack_run_and_pass(
    tmp_path: Path, pack: str, test: str, other: str
) -> None:
    """The skip above keys on the checkout's catalogue. Were that rule wrong, every test that reads
    the other pack would skip in the checkout too, and the suite would stay green with none run."""
    path = _ROOT / "plugins" / pack / test
    names = _tests_that_use(path, _CROSS_PACK_HELPER[pack])
    assert names, f"no test in {test} names {_CROSS_PACK_HELPER[pack]}"
    run = subprocess.run(
        [sys.executable, "-B", "-E", "-P", "-m", "pytest", "-p", "no:cacheprovider"]
        + ["-q", "--basetemp", str(tmp_path / "run")]
        + [f"{path}::{name}" for name in names],
        cwd=_ROOT,
        capture_output=True,
        encoding="utf-8",
    )
    tail = run.stdout[-3000:] + run.stderr[-2000:]
    assert run.returncode == 0, tail
    assert re.search(r"\d+ passed", run.stdout), tail
    assert not re.search(r"\d+ skipped", run.stdout), tail
    assert f"{other} is not beside" not in run.stdout, tail


# --- the line a task close surfaces when the consolidator is not there -----------------------

_TASK_LEARNINGS = _CORE / "skills" / "task-learnings" / "SKILL.md"
_NUDGE = _CORE / "hooks" / "nudge_learnings_drain.py"
_ROUTED = re.compile(r"run /([\w-]+):([\w-]+)")
_INSTALL_HINT = re.compile(r"install the plugin ([\w-]+)@lemmi\)")


def _plugin_folders() -> dict[str, Path]:
    catalogue = json.loads(_CATALOGUE.read_text(encoding="utf-8"))
    rows = cast(list[dict[str, str]], catalogue["plugins"])
    return {row["name"]: _ROOT / row["source"] for row in rows}


def _install_hint_problems(
    skill: str, hook: str, plugins: dict[str, Path]
) -> list[str]:
    """Each skill of another plugin that task-learnings routes a session to must come with the
    command that installs that plugin, the plugin the start-of-session reminder names too."""
    flat = " ".join(skill.split())
    routed = sorted(
        {pair for pair in _ROUTED.findall(flat) if pair[0] != "lemmi-ai-kit-core"}
    )
    hinted, reminded = (
        set(_INSTALL_HINT.findall(flat)),
        set(_INSTALL_HINT.findall(hook)),
    )
    problems = (
        []
        if routed
        else ["task-learnings routes to no other plugin: nothing was checked"]
    )
    for plugin, name in routed:
        if plugin not in hinted:
            problems.append(
                f"routes to {plugin}:{name} and never says how to install {plugin}"
            )
        folder = plugins.get(plugin)
        if folder is None or not (folder / "skills" / name / "SKILL.md").is_file():
            problems.append(
                f"routes to {plugin}:{name}, which no catalogued plugin ships"
            )
    if hinted != reminded:
        problems.append(f"installs {sorted(hinted)}, the reminder {sorted(reminded)}")
    return problems


def test_a_task_close_that_routes_to_the_consolidator_says_how_to_install_its_plugin() -> (
    None
):
    """Core does not look whether the pack is there, so the routed line carries its own cure."""
    skill = _TASK_LEARNINGS.read_text(encoding="utf-8")
    hook = _NUDGE.read_text(encoding="utf-8")
    assert _install_hint_problems(skill, hook, _plugin_folders()) == []


def test_a_routed_line_without_its_install_command_is_found() -> None:
    skill = _TASK_LEARNINGS.read_text(encoding="utf-8")
    hook = _NUDGE.read_text(encoding="utf-8")
    plugins = _plugin_folders()
    without = _INSTALL_HINT.sub("", " ".join(skill.split()))
    found = _install_hint_problems(without, hook, plugins)
    assert any("never says how to install" in line for line in found), found
    other = hook.replace(f"{_PACK}@lemmi", "lemmi-ai-kit-other@lemmi")
    assert any(
        "the reminder" in line for line in _install_hint_problems(skill, other, plugins)
    )
    assert "task-learnings routes to no other plugin: nothing was checked" in (
        _install_hint_problems("no route here", hook, plugins)
    )


# --- the oldest Core the pack accepts --------------------------------------------------------

# The last release whose Core has no session reader in `task-learnings`. Once the kit is past it,
# the pack's range must leave it out: beside it the pack installs without a word, and the
# retrospective stops at its first command. The release that raises the kit's version raises the
# range and the two table rows that name the pack's oldest Core.
_LAST_CORE_WITHOUT_THE_READER = "1.5.0"
_OLDEST_CORE_ROWS = (
    ("README.md", "| [Learning](plugins/learning/README.md) |", "Core ≥ {}"),
    (
        "plugins/core/skills/kit-setup/references/packs-and-hosts.md",
        f"| `{_PACK}` |",
        "Core {} or newer",
    ),
)


def _release(text: str) -> tuple[int, int, int]:
    found = re.match(r"(\d+)\.(\d+)\.(\d+)", text)
    assert found, f"no release number in {text!r}"
    return int(found[1]), int(found[2]), int(found[3])


def _oldest_core_problems(kit: str, wanted: str, rows: dict[str, str]) -> list[str]:
    """`kit` is the kit's version, `wanted` the pack's range, `rows` each table row by its file."""
    oldest, last = wanted.removeprefix(">="), _LAST_CORE_WITHOUT_THE_READER
    problems = [
        f"{name}: the Learning row does not name Core {oldest}, the pack's range: "
        f"{rows.get(name, '')!r}"
        for name, _, words in _OLDEST_CORE_ROWS
        if words.format(oldest) not in rows.get(name, "")
    ]
    if _release(kit) > _release(last) >= _release(oldest):
        problems.append(
            f"the kit is at {kit}, past {last}, whose Core has no session reader in "
            f"task-learnings, and the pack still accepts Core {wanted}: raise the range in "
            "plugins/learning/.claude-plugin/plugin.json to the kit's version, and the "
            f"Learning rows of {' and '.join(name for name, _, _ in _OLDEST_CORE_ROWS)}"
        )
    return problems


def _oldest_core_rows() -> dict[str, str]:
    rows: dict[str, str] = {}
    for name, start, _ in _OLDEST_CORE_ROWS:
        lines = (_ROOT / name).read_text(encoding="utf-8").splitlines()
        rows[name] = next((line for line in lines if line.startswith(start)), "")
    return rows


def test_once_the_kit_is_past_the_last_core_without_the_reader_the_pack_refuses_that_core() -> (
    None
):
    pyproject = (_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    kit = re.search(r'^version = "([^"]+)"', pyproject, re.MULTILINE)
    assert kit, "pyproject.toml has no version"
    manifest = json.loads(
        (_ROOT / "plugins" / "learning" / ".claude-plugin" / "plugin.json").read_text(
            encoding="utf-8"
        )
    )
    (dependency,) = cast(list[dict[str, str]], manifest["dependencies"])
    assert dependency["name"] == "lemmi-ai-kit-core"
    assert (
        _oldest_core_problems(kit[1], dependency["version"], _oldest_core_rows()) == []
    )


def test_a_range_the_release_did_not_raise_is_found() -> None:
    rows = {
        name: start + " " + words.format("1.4.0")
        for name, start, words in _OLDEST_CORE_ROWS
    }
    raised = {
        name: start + " " + words.format("1.6.0")
        for name, start, words in _OLDEST_CORE_ROWS
    }
    assert _oldest_core_problems("1.5.0", ">=1.4.0", rows) == []
    assert _oldest_core_problems("1.6.0", ">=1.6.0", raised) == []
    left = _oldest_core_problems("1.6.0", ">=1.4.0", rows)
    assert len(left) == 1 and "still accepts Core >=1.4.0" in left[0], left
    assert len(_oldest_core_problems("1.6.0", ">=1.6.0", rows)) == 2


def test_the_faq_says_an_old_deny_rule_stops_working_and_gives_one_that_works() -> None:
    """After the update a rule with the old prefix matches nothing and no message says so, so a
    skill that a person denied runs. The answer says so and gives the deny form that stops it."""
    faq = (_ROOT / "docs" / "faq.md").read_text(encoding="utf-8")
    heading = "## Where did the retrospective and the consolidation go after an update?"
    assert faq.count(heading) == 1
    answer = " ".join(faq.split(heading)[1].split("\n## ")[0].split())
    assert (
        "with the old prefix `lemmi-ai-kit-core:` matches nothing after the update"
        in answer
    )
    assert "no message says so: the skill runs" in answer
    assert "`Skill(session-retrospective)` under `deny`" in answer
