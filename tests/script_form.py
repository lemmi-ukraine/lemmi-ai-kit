"""How the kit starts its own Python: the one place the tests read the form from.

The hooks and the file-search server start Python through uv. `uv run` reads the folder it starts
in and every folder above it: a `.venv`, a `.python-version`, a `uv.toml` and the `[tool.uv]` table
of a `pyproject.toml`. So the project a session is in could choose the program that runs the kit's
own code, and an ordinary project whose uv settings ask for another uv made the guard hooks exit 2,
which refuses every edit and shell call there. uv's documentation says that tool commands ignore
local configuration files and a folder's Python version request, and `tests/test_interpreter_traps.py`
starts both forms in front of each of those files to hold it.

- `FORM` is what every start begins with. `--python "~=3.11"` is the floor that `-P` needs, and it
  survives a shell that drops the quotes, where `>=` would become a redirect. `-B` writes no `.pyc`
  into the plugin. `-E` ignores the `PYTHON*` variables, so a `PYTHONPATH` or `PYTHONSTARTUP` set
  for the session cannot load a project's module first. `-I` is not used: it also takes the
  script's own folder off the import path, and some kit scripts import a module beside them.
- `HOOK_FLAGS` are what the hooks add: `-P` keeps the current folder off the import path, and the
  launcher is given with `-c`.
- `OLD_FORM` is the form the hooks and the server used before. The trap test keeps it as its
  control: in front of each plant it reaches it must show the plant's effect, or the test cannot
  see.
- `OLDEST_UV` is the oldest uv that runs `uv tool run ... python`; an older one looks for a package
  named `python` and exits 1.
- `server_file` is the file the search server is declared in: the one both Core manifests name.
"""

import json
import shlex
from pathlib import Path

FORM = 'uv tool run --python "~=3.11" python -B -E'
HOOK_FLAGS = "-P -c"
OLD_FORM = 'uv run --no-project --python ">=3.11" python -B'
OLDEST_UV = "0.5.26"

# Derived, never written twice: the words of the form as an argument list (the server's
# declaration is one), and the start of every hook command.
FORM_WORDS = tuple(shlex.split(FORM))
HOOK_FORM = f"{FORM} {HOOK_FLAGS}"


def server_file(core: Path) -> Path:
    """The server declaration that both manifests of the Core folder `core` name in their
    `mcpServers` key, which is the file the hosts load: one file, named by a path."""
    named: list[object] = [
        json.loads((core / folder / "plugin.json").read_text(encoding="utf-8")).get(
            "mcpServers"
        )
        for folder in (".claude-plugin", ".codex-plugin")
    ]
    assert all(isinstance(name, str) for name in named) and len(set(named)) == 1, (
        f"the Core manifests do not name one server file: {named!r}"
    )
    return core / str(named[0])
