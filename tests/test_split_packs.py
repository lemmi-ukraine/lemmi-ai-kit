"""Core brings the packs that were split off from it, and works without them.

Any of them can be off or missing for a person. So the closing review and the lessons run from Core alone, a skill of such a pack
says what it needs, and a step that needs a missing pack is reported, never skipped.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from lemmi_ai_kit.manifest import PACK_PLUGIN_NAMES, load_manifest

pytestmark = pytest.mark.whole_surface

_PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
_SPLIT = ("planning", "qa", "operations", "team")
_EVERY_TASK = ("post-task-review", "task-learnings", "commit-message")


def _skill(pack: str, name: str) -> str:
    path = _PLUGINS / pack / "skills" / name / "SKILL.md"
    return path.read_text(encoding="utf-8")


def test_core_asks_claude_code_to_install_each_split_pack() -> None:
    path = _PLUGINS / "core" / ".claude-plugin" / "plugin.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert {PACK_PLUGIN_NAMES[pack] for pack in _SPLIT} <= set(
        manifest["optionalDependencies"]
    )
    # `dependencies` would make them packs that nobody can switch off while Core is on.
    assert "dependencies" not in manifest


@pytest.mark.parametrize("name", _EVERY_TASK)
def test_what_every_task_needs_runs_no_skill_of_another_pack(name: str) -> None:
    others = "|".join(s.name for s in load_manifest().skills if s.pack != "core")
    start = r"\b(?:run|invoke|use|call|start|load)s?\s+(?:the\s+)?"
    called = re.compile(rf"{start}`?/?(?:lemmi-ai-kit-[a-z-]+:)?({others})\b", re.I)
    for path in sorted((_PLUGINS / "core" / "skills" / name).rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for match in called.finditer(text):
            around = text[match.start() : match.end() + 400]
            assert "install" in around, f"{path.name}: {match[0]} and no way out"


def test_the_page_for_a_small_task_is_in_core() -> None:
    """A small change is sized, tested and closed without any other pack."""
    pages = _PLUGINS / "core" / "skills" / "post-task-review" / "references"
    assert (pages / "small-task-case.md").is_file()


@pytest.mark.parametrize("pack", _SPLIT)
def test_each_skill_of_a_split_pack_says_where_core_is(pack: str) -> None:
    for skill in load_manifest().skills:
        if skill.pack == pack:
            text = " ".join(_skill(pack, skill.name).split())
            assert "`KIT_CORE_PLUGIN_ROOT` is its installed folder" in text, skill.name


_FINDS_CORE = (
    "`claude plugin list --json`",
    "`installPath`",
    "`lemmi-ai-kit-core@lemmi`",
    "`kit-setup`",
)


@pytest.mark.parametrize("pack", _SPLIT)
def test_a_page_that_uses_cores_folder_says_where_an_installed_session_finds_it(
    pack: str,
) -> None:
    """No host fills `${KIT_CORE_PLUGIN_ROOT}`, and a Claude Code session is shown the folder of the skill it
    loads, not Core's. So the skill that uses it, or the pack's README, names where each host lists Core's
    installed folder: Claude Code's plugin list, and the path of `kit-setup` in Codex's list of skills."""
    root = _PLUGINS / pack
    for path in sorted(root.rglob("*.md")):
        if "KIT_CORE_PLUGIN_ROOT" not in path.read_text(encoding="utf-8"):
            continue
        place = path.relative_to(root).parts
        owner = root / (place[0] if len(place) == 1 else f"skills/{place[1]}/SKILL.md")
        folded = " ".join(owner.read_text(encoding="utf-8").split())
        missing = [word for word in _FINDS_CORE if word not in folded]
        assert not missing, f"{'/'.join(place)}: {owner.name} does not say {missing}"


@pytest.mark.parametrize(
    ("pack", "name"),
    [
        ("core", "plan-critic"),
        ("planning", "spec-driven-dev"),
        ("operations", "flow-mapping"),
        ("prior-art", "prior-art-review"),
    ],
)
def test_a_step_that_needs_a_missing_pack_is_reported(pack: str, name: str) -> None:
    text = " ".join(_skill(pack, name).split())
    assert "`Not run: <step>. It needs the plugin <plugin>:" in text


def test_a_script_that_starts_one_of_core_says_what_it_needs(tmp_path: Path) -> None:
    """The flow validators' self-check, installed as a host installs it: each pack in a folder of its own. Core's
    folder is an option and no variable: a command that opens with an assignment is refused by the kit's hook."""
    scripts = tmp_path / "operations" / "1.0.0" / "skills" / "flow-mapping" / "scripts"
    shipped = _PLUGINS / "operations" / "skills" / "flow-mapping" / "scripts"
    shutil.copytree(shipped, scripts)
    core = _PLUGINS / "core"

    def started(*words: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", *words],
            cwd=scripts,
            capture_output=True,
            text=True,
            check=False,
        )

    for name in ("validate_flow_map.py", "validate_register.py"):
        done = started(name, "--probe-stamps")
        assert done.returncode == 2 and "Not run: the probes." in done.stderr, name
        assert "--core-root" in done.stderr, name
    ask = (
        "import sys, flow_support as f; print(f.core_script(sys.argv[1], sys.argv[2]))"
    )
    found = started("-c", ask, str(core), "post-task-review/scripts/probe_checker.py")
    path = Path(found.stdout.strip())
    assert path.is_relative_to(core) and path.is_file()


@pytest.mark.parametrize("name", ["validate_flow_map.py", "validate_register.py"])
def test_the_probes_run_with_a_relative_core_folder(tmp_path: Path, name: str) -> None:
    """The probes start Core's checker from a temporary folder: a relative --core-root must still find it."""
    skill = tmp_path / "operations" / "skills" / "flow-mapping"
    shutil.copytree(_PLUGINS / "operations" / "skills" / "flow-mapping", skill)
    scripts = skill / "scripts"
    checker = Path("skills") / "post-task-review"
    shutil.copytree(_PLUGINS / "core" / checker, tmp_path / "core" / checker)
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            str(scripts / name),
            "--probe-stamps",
            "--core-root",
            "core",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]


@pytest.mark.parametrize("name", ["validate_flow_map.py", "validate_register.py"])
def test_an_empty_core_folder_is_refused_and_starts_no_script_of_the_project(
    tmp_path: Path, name: str
) -> None:
    """An unset variable in the printed command gives `--core-root ""`, which as a path is the current folder:
    a project with its own `skills/post-task-review/scripts/probe_checker.py` would have that file started."""
    skill = tmp_path / "operations" / "skills" / "flow-mapping"
    shutil.copytree(_PLUGINS / "operations" / "skills" / "flow-mapping", skill)
    project, ran = tmp_path / "project", tmp_path / "ran"
    planted = project / "skills" / "post-task-review" / "scripts" / "probe_checker.py"
    planted.parent.mkdir(parents=True)
    planted.write_text(
        f"import pathlib\npathlib.Path({str(ran)!r}).touch()\n", encoding="utf-8"
    )
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            str(skill / "scripts" / name),
            "--probe-stamps",
            "--core-root",
            "",
        ],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )
    assert not ran.exists(), "the project's own probe_checker.py was started"
    assert done.returncode == 2 and "Not run: the probes." in done.stderr, done.stderr[
        -2000:
    ]


# The last release whose Core still holds the skills of the four packs. Once the kit is past it, each pack's
# range must leave it out: beside it the pack installs without a word and each moved skill is there twice.
# The release that raises the kit's version raises the ranges and the rows that name each pack's oldest Core.
_LAST_CORE_WITH_THEIR_SKILLS = "1.5.0"
_OLDEST_CORE_ROWS = (
    ("README.md", "| [{title}](plugins/{pack}/README.md) |", "Core ≥ {}"),
    (
        "plugins/core/skills/kit-setup/references/packs-and-hosts.md",
        "| `lemmi-ai-kit-{pack}` |",
        "Core {} or newer",
    ),
)
_TITLES = {
    "planning": "Planning",
    "qa": "QA",
    "operations": "Operations",
    "team": "Team",
}


def _release(text: str) -> tuple[int, ...]:
    found = re.match(r"(\d+)\.(\d+)\.(\d+)", text)
    assert found, f"no release number in {text!r}"
    return tuple(int(part) for part in found.groups())


def _oldest_core_problems(
    pack: str, kit: str, wanted: str, rows: dict[str, str]
) -> list[str]:
    """`kit` is the kit's version, `wanted` the pack's range, `rows` the pack's table row by its file."""
    oldest, last = wanted.removeprefix(">="), _LAST_CORE_WITH_THEIR_SKILLS
    problems = [
        f"{name}: the row of {pack} does not name Core {oldest}, the pack's range: {rows.get(name, '')!r}"
        for name, _, words in _OLDEST_CORE_ROWS
        if words.format(oldest) not in rows.get(name, "")
    ]
    if _release(kit) > _release(last) >= _release(oldest):
        problems.append(
            f"the kit is at {kit}, past {last}, whose Core still holds the skills of {pack}, and the pack still "
            f"accepts Core {wanted}: raise the range in plugins/{pack}/.claude-plugin/plugin.json to the kit's "
            f"version, and the rows of {pack} in {' and '.join(name for name, _, _ in _OLDEST_CORE_ROWS)}"
        )
    return problems


def _rows_of(pack: str) -> dict[str, str]:
    root, rows = _PLUGINS.parent, dict[str, str]()
    for name, start, _ in _OLDEST_CORE_ROWS:
        head = start.format(title=_TITLES[pack], pack=pack)
        lines = (root / name).read_text(encoding="utf-8").splitlines()
        rows[name] = next((line for line in lines if line.startswith(head)), "")
    return rows


@pytest.mark.parametrize("pack", _SPLIT)
def test_once_the_kit_is_past_the_last_core_with_their_skills_a_split_pack_refuses_that_core(
    pack: str,
) -> None:
    pyproject = (_PLUGINS.parent / "pyproject.toml").read_text(encoding="utf-8")
    kit = re.search(r'^version = "([^"]+)"', pyproject, re.MULTILINE)
    assert kit, "pyproject.toml has no version"
    path = _PLUGINS / pack / ".claude-plugin" / "plugin.json"
    (dependency,) = json.loads(path.read_text(encoding="utf-8"))["dependencies"]
    assert dependency["name"] == "lemmi-ai-kit-core"
    assert (
        _oldest_core_problems(pack, kit[1], dependency["version"], _rows_of(pack)) == []
    )


def test_a_range_the_release_did_not_raise_is_found() -> None:
    def rows(version: str) -> dict[str, str]:
        return {
            name: f"{start} {words.format(version)}"
            for name, start, words in _OLDEST_CORE_ROWS
        }

    assert _oldest_core_problems("qa", "1.5.0", ">=1.5.0", rows("1.5.0")) == []
    assert _oldest_core_problems("qa", "1.6.0", ">=1.6.0", rows("1.6.0")) == []
    left = _oldest_core_problems("qa", "1.6.0", ">=1.5.0", rows("1.5.0"))
    assert len(left) == 1 and "still accepts Core >=1.5.0" in left[0], left
    assert len(_oldest_core_problems("qa", "1.6.0", ">=1.6.0", rows("1.5.0"))) == 2


@pytest.mark.parametrize("pack", _SPLIT)
def test_no_page_says_the_commands_root_is_in_a_split_pack(pack: str) -> None:
    """Core's code is in Core: a page that names `${CLAUDE_PLUGIN_ROOT}` uses it in a path of its own skill."""
    for skill in sorted((_PLUGINS / pack / "skills").iterdir()):
        pages = {
            str(p.relative_to(skill)): p.read_text(encoding="utf-8")
            for p in skill.rglob("*.md")
        }
        if any("${CLAUDE_PLUGIN_ROOT}/" in text for text in pages.values()):
            continue
        named = [n for n, text in pages.items() if "${CLAUDE_PLUGIN_ROOT}" in text]
        assert not named, (
            f"{skill.name}: {named} name a root that no command of the skill uses"
        )
