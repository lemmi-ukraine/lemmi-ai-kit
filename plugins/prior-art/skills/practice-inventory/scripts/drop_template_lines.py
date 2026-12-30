"""Leave the kit's own template lines out of a copied instruction file, so a team's own lines remain.

Every line outside the `lemmi-ai-kit` marked blocks that equals a line of the installed template is
dropped; the marked blocks and every other line stay. The copy is rewritten in place, and a file that
does not lie under the run's temporary folder is refused. The count goes to standard output.

All three paths are absolute, because the line below runs from this skill's folder:

    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-inventory$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/drop_template_lines.py" "<tmp>" "<tmp>/src/project/AGENTS.md" "${KIT_CORE_PLUGIN_ROOT}/src/lemmi_ai_kit/assets/templates/AGENTS.md")

Exit codes: 0 rewritten; 1 refused, or with a traceback when a file cannot be read; 2 wrong arguments.

The standard library only; it starts no program. Its tests, from the kit's repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_source_kinds_commands.py"
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def main(arguments: list[str]) -> int:
    if len(arguments) != 3:
        print("usage: drop_template_lines.py <tmp> <copy> <template>", file=sys.stderr)
        return 2
    tmp, copy, template = arguments
    if not os.path.realpath(copy).startswith(os.path.realpath(tmp) + os.sep):
        print(f"refused: {copy} is not under {tmp}", file=sys.stderr)
        return 1
    known = set(Path(template).read_text(encoding="utf-8").splitlines())
    kept: list[str] = []
    dropped, inside = 0, False
    for line in Path(copy).read_text(encoding="utf-8").splitlines():
        inside = inside or "lemmi-ai-kit:begin" in line
        if not inside and line in known:
            dropped += 1
        else:
            kept.append(line)
        inside = inside and "lemmi-ai-kit:end" not in line
    Path(copy).write_text("".join(line + "\n" for line in kept), encoding="utf-8")
    print(f"{copy}: {dropped} template lines left out, {len(kept)} kept")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
