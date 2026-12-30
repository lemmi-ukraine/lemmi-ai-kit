"""Print the kit's installed packs from the host's own record, with whether each loads for this project.

One line per entry of a `lemmi-ai-kit-<pack>@<marketplace>` plugin: pack, scope, place, version and
installed folder. Place is `-` for an entry of the user, `here` when the entry's project is one of
the project folders given, and `elsewhere` for another project's. The other project's path is never
printed.

The line below runs from this skill's folder, so git is asked about the folder the session was in
(`$OLDPWD`), and every other path is absolute:

    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-fit$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/list_installed_packs.py" ~/.claude/plugins/installed_plugins.json "<marketplace>" "$(git -C "$OLDPWD" rev-parse --show-toplevel)")

Exit codes: 0 printed, also when no entry fits; 1 with a traceback when the record cannot be read;
2 wrong arguments.

The standard library only; it starts no program and writes no file. Its tests, from the kit's
repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_target_index_commands.py"
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_PREFIX = "lemmi-ai-kit-"


def main(arguments: list[str]) -> int:
    if len(arguments) < 3:
        print(
            "usage: list_installed_packs.py <installed_plugins.json> <marketplace> <project>...",
            file=sys.stderr,
        )
        return 2
    record = json.loads(Path(arguments[0]).read_text(encoding="utf-8"))
    here = {os.path.realpath(path) for path in arguments[2:]}
    for key, entries in record.get("plugins", {}).items():
        plugin, _, market = key.partition("@")
        if market != arguments[1] or not plugin.startswith(_PREFIX):
            continue
        for entry in entries:
            where = entry.get("projectPath")
            if where is None:
                place = "-"
            else:
                place = "here" if os.path.realpath(where) in here else "elsewhere"
            print(
                plugin.removeprefix(_PREFIX),
                entry.get("scope"),
                place,
                entry.get("version"),
                entry.get("installPath"),
            )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
