"""Every full skill name in the kit's own files, `lemmi-ai-kit-<pack>:<skill>`, names the pack that ships the skill.

A name with the wrong pack finds nothing on either host. A skill that moves, or an old name that a parallel
branch brings back, fails here with its file and line.
"""

import re
import subprocess
from pathlib import Path

import pytest

from lemmi_ai_kit.manifest import load_manifest

pytestmark = pytest.mark.whole_surface

_ROOT = Path(__file__).resolve().parents[1]
# Records keep the names of their day.
_RECORDS = (
    "CHANGELOG.md",
    ".ai/",
    "docs/research/",
    "docs/migrating-",
    "docs/upstream-sync",
)
_NAME = re.compile(r"lemmi-ai-kit-([a-z-]+):([a-z][a-z-]*)")


def test_every_full_skill_name_names_the_pack_that_ships_the_skill() -> None:
    pack_of = {skill.name: skill.pack for skill in load_manifest().skills}
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md", "*.py", "*.toml", "*.json", "*.yaml", "*.yml"],
        cwd=_ROOT, capture_output=True, check=True, encoding="utf-8",
    ).stdout  # fmt: skip
    seen = 0
    wrong: list[str] = []
    for name in listed.split("\0"):
        path = _ROOT / name
        if not name or name.startswith((*_RECORDS, "tests/")) or not path.is_file():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            for pack, skill in _NAME.findall(line):
                if skill in pack_of:
                    seen += 1
                    if pack != pack_of[skill]:
                        wrong.append(
                            f"{name}:{number}: {skill} is in the pack {pack_of[skill]}, not {pack}"
                        )
    assert seen > 200, f"only {seen} names were read"
    assert not wrong, "\n".join(wrong)
