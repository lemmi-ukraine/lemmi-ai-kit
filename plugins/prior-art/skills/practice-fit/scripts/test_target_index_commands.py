"""Run the two scripts target-index.md prints, on planted exports and a planted record of the host.

`list_kit_skills.py` prints the Skills table of a kit, `list_installed_packs.py` the installed packs
with their place. Each script is the one the reference's line names, so a line that names another
file fails here. The whole line, with its `cd` and the folder it asks git about, needs a POSIX shell
and uv; that case is skipped where one of them is missing, and on Windows.

Run from the kit's repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_target_index_commands.py"
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_SKILL = Path(__file__).resolve().parent.parent
_INDEX = _SKILL / "references" / "target-index.md"
_SCRIPT = re.compile(r'^ *(\(cd .*"(scripts/[^"]+\.py)".*\))$', re.MULTILINE)
_WHOLE_LINE = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("uv") is None,
    reason="the printed line needs a POSIX shell and uv",
)


def _lines() -> dict[str, str]:
    """Each printed line of the reference that runs a script, by the script's name."""
    return {
        Path(script).name: line
        for line, script in _SCRIPT.findall(_INDEX.read_text(encoding="utf-8"))
    }


def _run(name: str, *arguments: Path | str) -> subprocess.CompletedProcess[str]:
    assert name in _lines(), f"target-index.md runs no {name}: {sorted(_lines())}"
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(_SKILL / "scripts" / name)]
        + [str(argument) for argument in arguments],
        capture_output=True,
        text=True,
        check=False,
    )


def _manifest(folder: Path) -> Path:
    path = folder / "manifest.toml"
    path.write_text(
        "".join(
            f'[[skills]]\nname = "{name}"\nprofile = "{pack}"\n'
            for name, pack in (("one", "core"), ("two", "qa"))
        ),
        encoding="utf-8",
    )
    return path


def _record(folder: Path, here: Path, elsewhere: Path) -> Path:
    entries = [
        {"scope": "user", "version": "1", "installPath": "/i/1"},
        {
            "scope": "project",
            "version": "2",
            "installPath": "/i/2",
            "projectPath": str(here),
        },
        {
            "scope": "local",
            "version": "3",
            "installPath": "/i/3",
            "projectPath": str(elsewhere),
        },
    ]
    other = [{"scope": "user", "version": "9", "installPath": "/i/9"}]
    path = folder / "installed_plugins.json"
    path.write_text(
        json.dumps(
            {
                "plugins": {
                    "lemmi-ai-kit-core@team": entries,
                    "lemmi-ai-kit-qa@another": other,
                    "something-else@team": other,
                }
            }
        ),
        encoding="utf-8",
    )
    return path


def test_the_skills_table_says_which_skills_the_export_holds(tmp_path: Path) -> None:
    export = tmp_path / "ex port"
    skill = export / "plugins" / "core" / "skills" / "one" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("x", encoding="utf-8")

    done = _run("list_kit_skills.py", export, _manifest(tmp_path))

    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "| one | core | plugins/core/skills/one | yes |",
        "| two | qa | plugins/qa/skills/two | no |",
    ]
    assert done.stderr.strip() == "2 skills"


def test_an_unreadable_manifest_prints_no_table(tmp_path: Path) -> None:
    done = _run("list_kit_skills.py", tmp_path, tmp_path / "absent.toml")

    assert done.returncode != 0 and done.stdout == ""


def test_the_installed_packs_are_placed_and_no_other_project_is_named(
    tmp_path: Path,
) -> None:
    here, elsewhere = tmp_path / "he re", tmp_path / "secret-name"
    here.mkdir()
    elsewhere.mkdir()

    done = _run(
        "list_installed_packs.py", _record(tmp_path, here, elsewhere), "team", here
    )

    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "core user - 1 /i/1",
        "core project here 2 /i/2",
        "core local elsewhere 3 /i/3",
    ]
    assert "secret-name" not in done.stdout + done.stderr


@pytest.mark.parametrize("name", ["list_kit_skills.py", "list_installed_packs.py"])
def test_a_missing_argument_is_an_error_and_not_an_empty_answer(name: str) -> None:
    done = _run(name, "only-one")

    assert done.returncode == 2 and done.stdout == ""
    assert done.stderr.startswith("usage: ")


@_WHOLE_LINE
def test_the_packs_line_asks_git_about_the_folder_the_session_stood_in(
    tmp_path: Path,
) -> None:
    """The line moves into the skill's folder first, so a git call without `$OLDPWD` would name the
    kit's own repository, and every project entry would read `elsewhere`."""
    here, elsewhere = tmp_path / "he re", tmp_path / "other"
    (here / "src").mkdir(parents=True)
    elsewhere.mkdir()
    subprocess.run(["git", "init", "-q", str(here)], check=True)
    record = _record(tmp_path, here, elsewhere)
    line = (
        _lines()["list_installed_packs.py"]
        .replace("~/.claude/plugins/installed_plugins.json", f'"{record}"')
        .replace("<marketplace>", "team")
    )

    done = subprocess.run(
        ["sh", "-c", line],
        cwd=here / "src",
        env={**os.environ, "CLAUDE_SKILL_DIR": str(_SKILL)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert "core project here 2 /i/2" in done.stdout.splitlines()
