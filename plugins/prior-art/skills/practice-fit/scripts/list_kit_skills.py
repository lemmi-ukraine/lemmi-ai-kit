"""Print the Skills table of a kit checkout or export, from Core's manifest and not from a folder listing.

One row per registered skill of every pack: name, pack, folder relative to the root, and `yes` when
the skill's SKILL.md is under the root, else `no` (its pack is not installed or out of scope). The
count goes to standard error, so the rows can be redirected into the target index.

Both paths are absolute, because the line below runs from this skill's folder:

    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/list_kit_skills.py" "<export>" "${TARGET_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/manifest.toml")

Exit codes: 0 printed; 1 with a traceback when the manifest cannot be read; 2 wrong arguments.

The standard library only; it starts no program and writes no file. Its tests, from the kit's
repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_target_index_commands.py"
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path


def main(arguments: list[str]) -> int:
    if len(arguments) != 2:
        print("usage: list_kit_skills.py <export> <manifest.toml>", file=sys.stderr)
        return 2
    root = Path(arguments[0])
    manifest = tomllib.loads(Path(arguments[1]).read_text(encoding="utf-8"))
    skills = manifest["skills"]
    for skill in skills:
        folder = f"plugins/{skill['profile']}/skills/{skill['name']}"
        read = "yes" if (root / folder / "SKILL.md").is_file() else "no"
        print(f"| {skill['name']} | {skill['profile']} | {folder} | {read} |")
    print(len(skills), "skills", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
